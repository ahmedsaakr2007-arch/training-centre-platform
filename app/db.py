"""SQLite access.

Every statement in this project is parameterised (placeholders), never built by
string formatting with user input. Connections are per request.
"""

import pathlib
import sqlite3

from flask import current_app, g

SCHEMA_FILE = pathlib.Path(__file__).resolve().parent / "schema.sql"


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        # A visitor trying the demo reads and writes their own copy of the
        # database; the web layer sets that copy for one request.
        path = g.get("db_path") or current_app.config["DATABASE"]
        conn = sqlite3.connect(path, timeout=15, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 5000")
        conn.execute("PRAGMA journal_mode = WAL")
        g.db = conn
    return g.db


def close_db(_exc=None) -> None:
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def init_app(app) -> None:
    app.teardown_appcontext(close_db)


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(path: str) -> None:
    pathlib.Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = connect(path)
    try:
        conn.executescript(SCHEMA_FILE.read_text(encoding="utf-8"))
        # Databases created before student accounts existed need the column added;
        # CREATE TABLE IF NOT EXISTS does not touch an existing table.
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(requests)")}
        if "account_id" not in columns:
            conn.execute("ALTER TABLE requests ADD COLUMN account_id INTEGER REFERENCES accounts (id)")
        conn.commit()
    finally:
        conn.close()


def query_all(sql: str, params=()):
    return get_db().execute(sql, params).fetchall()


def query_one(sql: str, params=()):
    return get_db().execute(sql, params).fetchone()


def execute(sql: str, params=()) -> int:
    cur = get_db().execute(sql, params)
    return cur.lastrowid
