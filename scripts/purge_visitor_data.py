"""Clear what the demo still writes: rate-limit events older than a day.

The public enrolment form no longer stores anything a visitor types. The only row a
submission can leave behind is the rate limiter's bucket key and timestamp, which holds
no name, phone, email or notes, and which is only useful for the window it covers.

So this script does one thing: it deletes rate_events older than 24 hours, and it reports
how many requests the database holds so a human can see that the admin queue is only the
seeded demo. It never deletes a request, a course, a group, a material, an admin or an
audit row.

    python scripts/purge_visitor_data.py [--dry-run]
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import pathlib
import sqlite3
import sys

BASE_DIR = pathlib.Path(__file__).resolve().parent.parent


def _instance_dir() -> pathlib.Path:
    raw = os.environ.get("INSTANCE_DIR")
    return pathlib.Path(raw) if raw else BASE_DIR / "instance"


def _load_env_file(instance: pathlib.Path) -> None:
    """Read settings when the caller did not export them: a cron task has no shell."""
    env_file = instance.parent / ".env.local"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="report what would go, delete nothing")
    args = parser.parse_args()

    instance = _instance_dir()
    _load_env_file(instance)
    db_path = os.environ.get("DATABASE_PATH") or str(instance / "app.db")
    if not pathlib.Path(db_path).exists():
        print(f"no database at {db_path}; nothing to do")
        return 0

    cutoff = (dt.datetime.utcnow() - dt.timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")
    conn = sqlite3.connect(db_path)
    try:
        stale = conn.execute(
            "SELECT COUNT(*) AS n FROM rate_events WHERE ts < strftime('%s', ?)", (cutoff,)
        ).fetchone()[0]
        requests_total = conn.execute("SELECT COUNT(*) FROM requests").fetchone()[0]
        print(f"rate events older than {cutoff}: {stale}; requests in the database: {requests_total}")
        if args.dry_run:
            return 0
        conn.execute("DELETE FROM rate_events WHERE ts < strftime('%s', ?)", (cutoff,))
        conn.commit()
        print(f"deleted {stale} rate event(s); requests untouched at {requests_total}")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
