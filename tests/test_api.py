import json
import re

import pytest
from fastapi.testclient import TestClient

from app import config, db, main
from tests.test_pipeline import PLAN, POST, FakeGemini, busy, no_wait, review, script  # noqa: F401

GOOD = (PLAN, script("one"), review(8), POST)


@pytest.fixture(autouse=True)
def clean(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    db.init_db()
    with db.get_db() as conn:
        conn.execute("DELETE FROM scripts")
        conn.execute("DELETE FROM usage_counts")
    yield
    db.close()


@pytest.fixture
def web():
    with TestClient(main.app) as client:
        yield client


def make(web, monkeypatch, *answers, **body):
    monkeypatch.setattr(main, "client", FakeGemini(*answers))
    response = web.post("/scripts", json={"topic": "chai ka business", **body})
    return response, [json.loads(x) for x in response.text.splitlines() if response.is_success]


def test_steps_arrive_and_script_can_be_shared(web, monkeypatch):
    _, steps = make(web, monkeypatch, *GOOD)
    assert [s["step"] for s in steps] == ["plan", "script", "review", "final", "post", "done"]
    assert steps[2]["data"]["passed"] is True
    assert steps[3]["data"]["words"] >= 105

    saved = web.get(f"/scripts/{steps[-1]['data']['id']}").json()
    assert saved["topic"] == "chai ka business"
    assert saved["steps"] == steps[:-1]


def test_hindi_text_is_saved_as_is(web, monkeypatch):
    _, steps = make(web, monkeypatch, PLAN, script("चाय"), review(8), POST, topic="चाय का काम")
    saved = web.get(f"/scripts/{steps[-1]['data']['id']}").json()
    assert saved["topic"] == "चाय का काम"
    assert saved["steps"][1]["data"]["hook"] == "चाय"


@pytest.mark.parametrize(
    "body", [{"topic": "ab"}, {"topic": "      "}, {"topic": "x" * 201}, {"format": "film"}, {"language": "French"}]
)
def test_bad_input_is_refused_and_not_counted(web, monkeypatch, body):
    response, _ = make(web, monkeypatch, **body)
    assert response.status_code == 422
    assert web.get("/left").json()["left"] == config.DAILY_SCRIPTS_PER_VISITOR


def test_visitor_limit(web, monkeypatch):
    monkeypatch.setattr(config, "DAILY_SCRIPTS_PER_VISITOR", 1)
    make(web, monkeypatch, *GOOD)
    assert web.get("/left").json()["left"] == 0
    response, _ = make(web, monkeypatch, *GOOD)
    assert response.status_code == 429
    assert main.client.prompts == []  # Gemini tak baat pahunchi hi nahi


def test_everyone_limit(web, monkeypatch):
    monkeypatch.setattr(config, "DAILY_SCRIPTS", 0)
    response, _ = make(web, monkeypatch, *GOOD)
    assert response.status_code == 503
    assert main.client.prompts == []


def test_failure_is_told_and_try_is_given_back(web, monkeypatch):
    _, steps = make(web, monkeypatch, busy(401))
    assert [s["step"] for s in steps] == ["error"]
    assert web.get("/left").json()["left"] == config.DAILY_SCRIPTS_PER_VISITOR


def test_unexpected_error_hides_details_and_frees_the_slot(web, monkeypatch):
    for _ in range(config.AT_ONCE + 1):
        _, steps = make(web, monkeypatch, RuntimeError("secret detail"))
        assert steps[-1]["step"] == "error"
        assert "secret" not in steps[-1]["data"]["message"]
        assert "Many people" not in steps[-1]["data"]["message"]


def test_too_many_at_once(web, monkeypatch):
    for _ in range(config.AT_ONCE):
        main.slots.acquire()
    try:
        _, steps = make(web, monkeypatch, *GOOD)
    finally:
        for _ in range(config.AT_ONCE):
            main.slots.release()
    assert [s["step"] for s in steps] == ["error"]
    assert web.get("/left").json()["left"] == config.DAILY_SCRIPTS_PER_VISITOR
    assert db.count_today("scripts") == 0


def test_failing_on_purpose_does_not_give_endless_tries(web, monkeypatch):
    codes = [make(web, monkeypatch, busy(401))[0].status_code for _ in range(config.DAILY_SCRIPTS_PER_VISITOR + 3)]
    assert codes == [200] * (config.DAILY_SCRIPTS_PER_VISITOR + 2) + [429]


def test_huge_or_unsized_body_is_refused(web):
    assert web.post("/scripts", content=b"x" * 10_001).status_code == 413
    assert web.post("/scripts", content=iter([b"{}"])).status_code == 411


def test_visitor_identity(monkeypatch):
    def who(ip, header=None):
        scope = {"type": "http", "client": (ip, 1), "headers": [(b"cf-connecting-ip", header.encode())] if header else []}
        return main.visitor(main.WebRequest(scope))

    assert who("1.2.3.4") != who("1.2.3.5")
    assert who("2001:db8:1:1::5") == who("2001:db8:1:1:ffff::9") != who("2001:db8:1:2::5")
    assert who("1.2.3.4", "9.9.9.9") == who("1.2.3.4")  # laptop par header par bharosa nahi
    monkeypatch.setattr(config, "ON_RENDER", True)
    assert who("10.0.0.1", "9.9.9.9") == who("10.0.0.2", "9.9.9.9")


def test_slot_is_freed_when_visitor_leaves_midway(monkeypatch):
    monkeypatch.setattr(main, "client", FakeGemini(*GOOD))
    free = main.slots._value
    stream = main.produce(main.Request(topic="chai ka business"), "visitor:x")
    next(stream)
    assert main.slots._value == free - 1
    stream.close()
    assert main.slots._value == free


def test_ip_address_is_never_saved(web, monkeypatch):
    make(web, monkeypatch, *GOOD)
    with db.get_db() as conn:
        names = [r["name"] for r in conn.execute("SELECT name FROM usage_counts").fetchall()]
    assert len(names) == 2
    assert not any("testclient" in n for n in names)


def test_old_scripts_are_deleted(web, monkeypatch):
    old = db.save_script("purani", [])
    with db.get_db() as conn:
        conn.execute("UPDATE scripts SET day = ?", (db.day(config.KEEP_DAYS + 1),))
    db.save_script("nayi", [])
    assert web.get(f"/scripts/{old}").status_code == 404


def test_unknown_script(web):
    assert web.get("/scripts/nahi-hai").status_code == 404
    assert web.get("/scripts/' OR 1=1 --").status_code == 404


def test_security_headers(web):
    h = web.get("/health").headers
    assert h["X-Content-Type-Options"] == "nosniff"
    assert h["X-Frame-Options"] == "DENY"


def test_page_and_its_files_load(web):
    for path in ("/", "/s/koi-bhi-id"):
        page = web.get(path)
        assert page.status_code == 200
        assert "script-src 'self'" in page.headers["Content-Security-Policy"]
    files = re.findall(r'(?:href|src)="(/static/[^"]+)"', page.text)
    assert len(files) >= 4
    for path in files:
        assert web.get(path).status_code == 200


def test_files_outside_static_are_not_served(web):
    for path in ("/static/../main.py", "/static/%2e%2e/config.py", "/.env", "/static/..%2f..%2f.env"):
        assert web.get(path).status_code == 404
