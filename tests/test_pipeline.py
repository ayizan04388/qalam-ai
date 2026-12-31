import json
from types import SimpleNamespace

import httpx2
import pytest
from google.genai import errors
from pydantic import ValidationError

from app import pipeline
from app.pipeline import PipelineError, Request, run

PLAN = {"audience": "a", "angle": "b", "key_points": ["1", "2", "3"]}
POST = {"title": "t", "caption": "c", "hashtags": ["#a"]}


def script(hook, words=130):
    section = {"heading": "h", "voiceover": "shabd " * (words - 2), "visual": "x"}
    return {"hook": hook, "sections": [section], "call_to_action": "c"}


def review(score, *must_fix, suggestions=()):
    names = ("hook", "clarity", "usefulness", "honesty")
    return {**dict.fromkeys(names, score), "must_fix": list(must_fix), "suggestions": list(suggestions)}


def busy(code=503):
    return errors.APIError(code, {"error": {"message": "x"}})


class FakeGemini:
    """Pehle se likhe jawab ek-ek karke deta hai; asli Gemini kabhi nahi chhuta."""

    def __init__(self, *answers):
        self.answers, self.prompts, self.used = list(answers), [], []
        self.models = self

    def generate_content(self, model, contents, config):
        self.prompts.append(contents)
        self.used.append(model)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        text = answer if isinstance(answer, str) else json.dumps(answer)
        return SimpleNamespace(text=text)


@pytest.fixture(autouse=True)
def no_wait(monkeypatch):
    monkeypatch.setattr(pipeline.time, "sleep", lambda _: None)


def go(*answers, topic="chai ka business"):
    gemini = FakeGemini(*answers)
    steps = list(run(gemini, Request(topic=topic)))
    assert gemini.answers == []  # har jawab istemal hua
    return [name for name, _ in steps], dict(steps), gemini


def test_good_script_is_not_rewritten():
    names, result, _ = go(PLAN, script("one"), review(8), POST)
    assert names == ["plan", "script", "review", "final", "post"]
    assert result["final"].hook == "one"


def test_weak_script_is_rewritten_with_the_problems():
    names, result, gemini = go(
        PLAN, script("one"), review(5, suggestions=["hook is dull"]), script("two"), review(8), POST
    )
    assert names == ["plan", "script", "review", "rewrite", "review", "final", "post"]
    assert "hook is dull" in gemini.prompts[3]
    assert result["final"].hook == "two"


def test_one_low_score_is_enough_to_rewrite():
    names, _, _ = go(
        PLAN, script("one"), {**review(9), "honesty": 4}, script("two"), review(8), POST
    )
    assert "rewrite" in names


def test_serious_problem_is_fixed_even_with_good_scores():
    names, result, gemini = go(
        PLAN, script("one"), review(9, "FSSAI licence is missing"), script("two"), review(8), POST
    )
    assert "FSSAI licence is missing" in gemini.prompts[3]
    assert result["final"].hook == "two"  # number kam, par galti nahi


@pytest.mark.parametrize("words,advice", [(70, "longer"), (300, "shorter")])
def test_wrong_length_is_rewritten(words, advice):
    names, _, gemini = go(PLAN, script("one", words), review(9), script("two"), review(8), POST)
    assert "rewrite" in names
    assert f"It has {words} spoken words" in gemini.prompts[3] and advice in gemini.prompts[3]


def test_rewrites_stop_and_the_best_script_wins():
    names, result, gemini = go(
        PLAN, script("one"), review(4), script("two"), review(6), script("three"), review(3), POST
    )
    assert names.count("rewrite") == 2
    assert result["final"].hook == "two"
    assert '"hook":"two"' in gemini.prompts[-1]  # post bhi usi script se bana


def test_busy_or_broken_answers_are_tried_again():
    names, _, _ = go(busy(429), PLAN, "{adhoora", script("one"), review(8), busy(), POST)
    assert names[-1] == "post"


def test_out_of_range_score_is_not_accepted():
    names, _, _ = go(PLAN, script("one"), review(11), review(8), POST)
    assert names.count("review") == 1


def test_busy_model_is_swapped_for_the_next_one():
    _, _, gemini = go(busy(), busy(404), PLAN, script("one"), review(8), POST)
    assert gemini.used[:4] == [*pipeline.MODELS, pipeline.MODELS[0]]


def test_gives_up_when_every_model_stays_busy():
    gemini = FakeGemini(*[busy()] * pipeline.TRIES, PLAN)
    with pytest.raises(PipelineError):
        list(run(gemini, Request(topic="chai")))
    assert len(gemini.prompts) == pipeline.TRIES


def test_finished_script_is_kept_when_the_rewrite_fails():
    down = [busy()] * pipeline.TRIES
    names, result, _ = go(PLAN, script("one"), review(5), *down, POST)
    assert names == ["plan", "script", "review", "notice", "final", "post"]
    assert result["final"].hook == "one" and "last edit" in result["notice"].message


def test_unreviewed_script_says_so():
    down = [busy()] * pipeline.TRIES
    names, result, _ = go(PLAN, script("one"), *down, POST)
    assert "review" not in names and "not reviewed" in result["notice"].message


def test_bad_key_is_not_retried():
    gemini = FakeGemini(busy(400), PLAN)
    with pytest.raises(PipelineError):
        list(run(gemini, Request(topic="chai")))
    assert len(gemini.prompts) == 1


@pytest.mark.parametrize("bad", [
    {"topic": "ab"}, {"topic": "x" * 201},
    {"topic": "chai", "format": "film"}, {"topic": "chai", "language": "French"},
])
def test_bad_requests_are_refused(bad):
    with pytest.raises(ValidationError):
        Request(**bad)


def test_dropped_connection_is_tried_again():
    names, _, gemini = go(httpx2.ReadTimeout("slow"), PLAN, script("one"), review(8), POST)
    assert names[-1] == "post"
    assert gemini.used[0] != gemini.used[1]  # doosra model poocha gaya


def test_script_survives_when_title_step_fails():
    names, result, _ = go(PLAN, script("one"), review(8), *[busy()] * pipeline.TRIES)
    assert names == ["plan", "script", "review", "final", "notice"]
    assert result["final"].hook == "one"


def test_gives_up_when_a_step_takes_too_long(monkeypatch):
    clock = iter(range(0, 1000, 30))
    monkeypatch.setattr(pipeline.time, "monotonic", lambda: next(clock))
    gemini = FakeGemini(*[busy()] * 6)
    with pytest.raises(PipelineError):
        list(run(gemini, Request(topic="chai")))
    assert len(gemini.used) == 2
