# Qalam AI

Give it a topic and it writes a video script, reviews its own draft like a strict editor, and rewrites what is weak. Built with Python, FastAPI and Gemini. Writes in Hinglish, Hindi or English.

**Live demo: https://qalam-ai-aq93.onrender.com** (no account needed)

The site runs on a free server that sleeps when nobody uses it, so the first load can take a minute. If the day's free quota is used up, the [finished example](https://qalam-ai-aq93.onrender.com/s/example) still opens.

![Home page with a 3D reed pen writing on a notebook page](docs/home.jpg)

## Why a review loop

A single prompt gives a script that sounds confident and can still leave out something important. In this real run about selling chai from home, the first draft never mentioned the food licence. The review step gave honesty 6/10 and sent it back, and draft 2 added a section on FSSAI registration.

![Draft 1 with the editor's red marks beside it](docs/review.jpg)

## How it works

```mermaid
flowchart LR
    T[Topic] --> P[Plan] --> S[Script] --> R{Review}
    R -->|weak, up to 2 times| W[Rewrite] --> R
    R -->|passed| F[Title and caption]
```

- **Every step returns fixed JSON.** Pydantic models are sent to Gemini as the response schema and checked again on arrival.
- **The review can fail a draft in three ways:** any score under 7, a serious problem such as a missing safety or legal point, or a wrong length. The code counts the words, because models count badly.
- **The best draft wins, not the last one.** A rewrite can make things worse, so drafts are ranked by their reviews.
- **Busy models are expected.** Three Gemini models are tried in turn with growing waits. If Gemini stops midway, the finished draft is kept and the page says what is missing.
- **Progress is streamed.** `POST /scripts` sends one JSON line per finished step, and the 3D pen follows along.

| File | Job |
|---|---|
| `app/pipeline.py` | The steps, prompts, review rules and model fallback |
| `app/main.py` | API, streaming, limits, security headers |
| `app/db.py` | Postgres on the server, SQLite on a laptop |
| `app/static/` | The page and the three.js scene |
| `tests/` | 43 tests that never touch the real database or Gemini |

## Limits and security

- 5 scripts a day per visitor and 40 for everyone, so the free quota lasts.
- Visitors are counted by a keyed hash. IP addresses are never stored in the database.
- Scripts open only through a random link and are deleted after 30 days.
- Strict Content-Security-Policy, and all AI text is inserted as plain text, never as HTML.

The review is done by an AI too, so it catches many problems but not all of them. Check facts, prices and rules before publishing.

## Run it on your computer

Needs Python 3.13 or newer and a free [Gemini API key](https://aistudio.google.com/apikey). On Windows:

```
git clone https://github.com/ayizan04388/qalam-ai.git
cd qalam-ai
python -m venv venv
venv\Scripts\pip install -r requirements-dev.txt
copy .env.example .env
```

Put your key in `.env` as `GEMINI_API_KEY`, then:

```
venv\Scripts\python -m uvicorn app.main:app
```

Open http://127.0.0.1:8000. Run the tests with `venv\Scripts\python -m pytest -q`.

## Settings

| Name | Needed | Meaning |
|---|---|---|
| `GEMINI_API_KEY` | Yes | Key for the Gemini API |
| `DATABASE_URL` | On the server | Postgres address. Empty means a local SQLite file |
| `DAILY_SCRIPTS`, `DAILY_SCRIPTS_PER_VISITOR` | No | Daily limits, 40 and 5 by default |
| `AT_ONCE`, `KEEP_DAYS` | No | Scripts written at the same time (3) and days kept (30) |
