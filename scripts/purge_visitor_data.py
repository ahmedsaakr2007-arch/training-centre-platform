"""Delete everything a visitor submitted, keep the seeded demo and the admin's own records.

A public demo accepts whatever a stranger types, so the data it collects has to be
cleared on a schedule. This script removes only visitor submissions:

  * requests created after the seed marker (their enrolments go with them, by cascade)
  * rate-limit events older than a day

It never touches courses, groups, modules, materials, admins, audit_log, or any request
that existed when the demo was seeded.

The seed marker is written on the first run from the oldest request in the database.
If the marker is missing the script creates it and deletes nothing on that run, so a
first run can never wipe the demo.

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

    marker_path = instance / "seed-marker.txt"
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")

    oldest = conn.execute("SELECT MIN(created_at) AS t FROM requests").fetchone()["t"]
    if not marker_path.exists():
        if not oldest:
            print("no requests and no marker; nothing to do")
            return 0
        marker_path.write_text(oldest + "\n", encoding="utf-8")
        print(f"seed marker created at {oldest}; nothing deleted on this run")
        return 0

    marker = marker_path.read_text(encoding="utf-8").strip()
    rows = conn.execute(
        "SELECT id, reference, created_at FROM requests WHERE created_at > ? ORDER BY id",
        (marker,)).fetchall()
    cutoff = (dt.datetime.utcnow() - dt.timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")
    rate_rows = conn.execute("SELECT COUNT(*) AS n FROM rate_events WHERE ts < strftime('%s', ?)",
                             (cutoff,)).fetchone()["n"]

    print(f"marker {marker}: {len(rows)} visitor request(s), {rate_rows} stale rate event(s)")
    if args.dry_run:
        for row in rows:
            print(f"  would delete {row['reference']} ({row['created_at']})")
        return 0

    if rows:
        conn.executemany("DELETE FROM requests WHERE id = ?", [(r["id"],) for r in rows])
    conn.execute("DELETE FROM rate_events WHERE ts < strftime('%s', ?)", (cutoff,))
    conn.commit()
    print(f"deleted {len(rows)} visitor request(s) and {rate_rows} rate event(s)")
    for row in rows:
        print(f"  removed {row['reference']} ({row['created_at']})")
    conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
