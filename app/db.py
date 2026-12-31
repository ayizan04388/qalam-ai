import json
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app import config

DB_PATH = Path(__file__).resolve().parent.parent / "qalam.db"
_pool = None


class Postgres:
    """SQLite jaisa istemal: `?` wali queries dono jagah chalti hain."""

    def __init__(self, conn):
        self.conn = conn

    def execute(self, sql, params=()):
        return self.conn.execute(sql.replace("?", "%s"), params)


def _get_pool():
    global _pool
    if _pool is None:
        from psycopg.rows import dict_row
        from psycopg_pool import ConnectionPool

        _pool = ConnectionPool(
            config.DATABASE_URL,
            min_size=0,  # khaali samay mein database so sake
            max_size=5,
            max_idle=60,
            check=ConnectionPool.check_connection,
            kwargs={"row_factory": dict_row},
            open=True,
        )
    return _pool


def close():
    global _pool
    if _pool:
        _pool.close()
        _pool = None


@contextmanager
def get_db():
    if config.DATABASE_URL:
        with _get_pool().connection() as conn:  # commit ya rollback khud hota hai
            yield Postgres(conn)
        return
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def day(days_ago: int = 0) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days_ago)).strftime("%Y-%m-%d")


def init_db():
    with get_db() as db:
        db.execute(
            """CREATE TABLE IF NOT EXISTS scripts (
                id TEXT PRIMARY KEY,
                topic TEXT NOT NULL,
                steps TEXT NOT NULL,
                day TEXT NOT NULL
            )"""
        )
        db.execute(
            """CREATE TABLE IF NOT EXISTS usage_counts (
                day TEXT NOT NULL,
                name TEXT NOT NULL,
                total INTEGER NOT NULL,
                PRIMARY KEY (day, name)
            )"""
        )


# ---------- roz ki ginti ----------
def count_up(name: str) -> int:
    """Aaj ki ginti ek badhata hai aur nayi ginti lautata hai."""
    with get_db() as db:
        row = db.execute(
            """INSERT INTO usage_counts (day, name, total) VALUES (?, ?, 1)
            ON CONFLICT (day, name) DO UPDATE SET total = usage_counts.total + 1
            RETURNING total""",
            (day(), name),
        ).fetchone()
    return row["total"]


def count_down(name: str):
    with get_db() as db:
        db.execute(
            "UPDATE usage_counts SET total = total - 1 WHERE day = ? AND name = ? AND total > 0",
            (day(), name),
        )


def count_today(name: str) -> int:
    with get_db() as db:
        row = db.execute(
            "SELECT total FROM usage_counts WHERE day = ? AND name = ?", (day(), name)
        ).fetchone()
    return row["total"] if row else 0


# ---------- bani hui scripts ----------
def save_script(topic: str, steps: list[dict]) -> str:
    script_id = secrets.token_urlsafe(12)  # andaza lagana namumkin
    with get_db() as db:
        db.execute("DELETE FROM scripts WHERE day < ?", (day(config.KEEP_DAYS),))
        db.execute("DELETE FROM usage_counts WHERE day < ?", (day(2),))
        db.execute(
            "INSERT INTO scripts (id, topic, steps, day) VALUES (?, ?, ?, ?)",
            (script_id, topic, json.dumps(steps, ensure_ascii=False), day()),
        )
    return script_id


def load_script(script_id: str) -> dict | None:
    with get_db() as db:
        row = db.execute(
            "SELECT topic, steps, day FROM scripts WHERE id = ?", (script_id,)
        ).fetchone()
    return {"topic": row["topic"], "day": row["day"], "steps": json.loads(row["steps"])} if row else None
