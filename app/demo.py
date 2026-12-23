"""The "try it" door: a visitor's own throwaway copy of the centre.

Nothing here reads or writes the live database. The first visitor builds one
seeded template (the same synthetic data `python -m app.seed` makes: role
labels, numbers that cannot exist, example.com addresses), and every visitor
after that gets a fresh copy of it. What they do inside - review a request,
move it into a group, edit a course - happens to their copy and to nobody
else's records, and the copy is deleted when they close the demo or it expires.
"""
import os
import pathlib
import secrets
import shutil
import threading
import time

from flask import (Blueprint, current_app, flash, g, redirect, render_template,
                   session, url_for)

from . import db, seed
from .security import client_ip

DIR = pathlib.Path(os.environ.get("TC_DEMO_DIR") or "/tmp/tc-demo")
LIFETIME = int(os.environ.get("TC_DEMO_MINUTES", "120")) * 60
MAX_LIVE = int(os.environ.get("TC_DEMO_MAX", "40"))
MAX_STARTS = int(os.environ.get("TC_DEMO_STARTS", "10"))
START_WINDOW = 3600

bp = Blueprint("demo", __name__)

_lock = threading.Lock()
_live = {}      # token -> (path, admin_id, created_at)
_starts = {}    # client address -> [start times]
_template = {}  # "path" -> the seeded template database


def upload_dir():
    """Where a demo request reads material files from."""
    return g.get("upload_dir") or current_app.config["UPLOAD_DIR"]


def _sweep(now):
    for token, (path, _admin_id, created) in list(_live.items()):
        if now - created > LIFETIME:
            _live.pop(token, None)
            try:
                os.remove(path)
            except OSError:
                pass
    try:
        for name in os.listdir(DIR):
            full = DIR / name
            try:
                if full.is_file() and name.startswith("demo-") and now - full.stat().st_mtime > LIFETIME + 600:
                    os.remove(full)
            except OSError:
                pass
    except OSError:
        pass


def _allowed(addr, now):
    with _lock:
        hits = [t for t in _starts.get(addr, ()) if now - t < START_WINDOW]
        if len(hits) >= MAX_STARTS:
            _starts[addr] = hits
            return False
        hits.append(now)
        _starts[addr] = hits
        if len(_starts) > 500:
            for key in [k for k, v in _starts.items() if not v or now - v[-1] > START_WINDOW]:
                _starts.pop(key, None)
        return True


def _template_path():
    with _lock:
        existing = _template.get("path")
        if existing and os.path.exists(existing):
            return existing
        DIR.mkdir(parents=True, exist_ok=True)
        uploads = DIR / "uploads"
        uploads.mkdir(exist_ok=True)
        path = DIR / "template.db"
        if path.exists():
            path.unlink()
        seed.seed(reset=True, config={"DATABASE": str(path), "UPLOAD_DIR": str(uploads)})
        _template["path"] = str(path)
        return str(path)


def start(addr):
    """Build one visitor their copy. Returns (token, admin_id) or None."""
    now = time.time()
    with _lock:
        _sweep(now)
        if len(_live) >= MAX_LIVE:
            return None
    if not _allowed(addr, now):
        return None
    template = _template_path()
    token = secrets.token_urlsafe(18)
    path = DIR / ("demo-%s.db" % token)
    shutil.copyfile(template, path)
    conn = db.connect(str(path))
    try:
        row = conn.execute("SELECT id FROM admins WHERE username = 'admin'").fetchone()
        admin_id = row["id"] if row else 1
    finally:
        conn.close()
    with _lock:
        _live[token] = (str(path), admin_id, now)
    return token, admin_id


def path(token):
    with _lock:
        entry = _live.get(token)
    if not entry:
        return None
    file_path, _admin_id, created = entry
    if time.time() - created > LIFETIME or not os.path.exists(file_path):
        return None
    return file_path


def admin_id(token):
    with _lock:
        entry = _live.get(token)
    return entry[1] if entry else None


def stop(token):
    with _lock:
        entry = _live.pop(token, None)
    if entry:
        try:
            os.remove(entry[0])
        except OSError:
            pass


def count():
    with _lock:
        return len(_live)


def load():
    """Point a demo visitor at their own copy, before anything reads the database."""
    g.demo = False
    token = session.get("demo")
    if not token:
        return None
    file_path = path(token)
    if not file_path:
        session.clear()
        flash("خلصت الجلسة التجريبية. تقدر تبدأ واحدة جديدة من الموقع.", "warning")
        return redirect(url_for("public.index"))
    g.db_path = file_path
    g.upload_dir = str(DIR / "uploads")
    g.demo = True
    return None


@bp.post("/demo/start")
def start_view():
    """Walk a stranger straight into the admin area. No signup, no password."""
    made = start(client_ip())
    if not made:
        return render_template("demo_busy.html"), 429
    token, admin = made
    session.clear()
    session.permanent = True
    session["demo"] = token
    session["admin_id"] = admin
    session["issued_at"] = time.time()
    session["seen_at"] = time.time()
    session["csrf"] = secrets.token_urlsafe(32)
    return redirect(url_for("admin.dashboard"))


@bp.post("/demo/exit")
def exit_view():
    stop(session.get("demo"))
    session.clear()
    flash("قفلت النسخة التجريبية.", "info")
    return redirect(url_for("public.index"))
