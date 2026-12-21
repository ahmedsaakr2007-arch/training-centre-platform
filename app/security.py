"""Sessions, CSRF, rate limiting and response hardening.

The browser is never trusted: every check here runs on the server for every
request, and the templates only reflect the outcome.
"""

import hashlib
import hmac
import pathlib
import secrets
import time
from functools import wraps

from flask import abort, current_app, flash, g, redirect, request, session, url_for

from .db import get_db


# --------------------------------------------------------------------------
# small helpers
# --------------------------------------------------------------------------

def hash_ip(ip: str) -> str:
    """Store a short, non-reversible fingerprint instead of the raw address."""
    salt = current_app.config["SECRET_KEY"][:16]
    return hashlib.sha256(f"{salt}|{ip}".encode("utf-8")).hexdigest()[:16]


def client_ip() -> str:
    """The address rate limits and the audit log are keyed on.

    Forwarding headers are believed only when a trusted proxy boundary is
    configured (TRUST_PROXY), and then ProxyFix has already replaced
    request.remote_addr with the rightmost untrusted hop. Without that boundary a
    client can send any X-Forwarded-For it likes and nothing changes.
    """
    return request.remote_addr or "0.0.0.0"


CLEANUP_INTERVAL = 24 * 60 * 60


def housekeeping() -> None:
    """Delete dead rate-limit rows once a day.

    Free hosts have no cron, and a scheduled task is a paid feature on this one, so the
    app clears its own table the first time it is used after the interval has passed.
    It costs one stat() call on the hot path, and the rows it removes are bucket keys
    and timestamps past the window they could affect.
    """
    db_path = pathlib.Path(current_app.config["DATABASE"])
    marker = db_path.parent / "last-cleanup.txt"
    now = time.time()
    try:
        if marker.exists() and now - marker.stat().st_mtime < CLEANUP_INTERVAL:
            return
    except OSError:
        return
    try:
        db = get_db()
        db.execute("DELETE FROM rate_events WHERE ts < ?", (now - CLEANUP_INTERVAL,))
        db.commit()
        marker.write_text(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)), encoding="utf-8")
    except Exception:  # a cleanup failure must never break a request
        current_app.logger.warning("rate_events cleanup failed", exc_info=True)


def rate_limit(bucket: str, limit: int, window: int) -> bool:
    """Record one event and return False when the limit is already used up."""
    housekeeping()
    db = get_db()
    now = time.time()
    db.execute("DELETE FROM rate_events WHERE ts < ?", (now - max(window, 3600) * 2,))
    row = db.execute(
        "SELECT COUNT(*) AS c FROM rate_events WHERE bucket = ? AND ts > ?",
        (bucket, now - window),
    ).fetchone()
    if row["c"] >= limit:
        return False
    db.execute("INSERT INTO rate_events (bucket, ts) VALUES (?, ?)", (bucket, now))
    return True


def rate_clear(bucket: str) -> None:
    """Drop the history for a bucket (used after a successful sign-in)."""
    get_db().execute("DELETE FROM rate_events WHERE bucket = ?", (bucket,))


def audit(action: str, target: str = "", detail: str = "", actor: str | None = None) -> None:
    """Record an administrative action. Sign-in events pass the actor explicitly,
    because the session is only created after the check succeeds."""
    if actor is None:
        actor = g.get("admin")["username"] if g.get("admin") else "public"
    get_db().execute(
        "INSERT INTO audit_log (actor, action, target, detail, ip_hash) VALUES (?, ?, ?, ?, ?)",
        (actor, action, target, detail, hash_ip(client_ip())),
    )


# --------------------------------------------------------------------------
# CSRF
# --------------------------------------------------------------------------

def csrf_token() -> str:
    token = session.get("csrf")
    if not token:
        token = secrets.token_urlsafe(32)
        session["csrf"] = token
    return token


def _check_csrf() -> None:
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        sent = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token", "")
        stored = session.get("csrf", "")
        if not stored or not sent or not hmac.compare_digest(str(sent), str(stored)):
            abort(400)


# --------------------------------------------------------------------------
# session lifetime + current admin
# --------------------------------------------------------------------------

def _load_admin() -> None:
    g.admin = None
    admin_id = session.get("admin_id")
    if not admin_id:
        return
    row = get_db().execute(
        "SELECT id, username, full_name, role, password_hash FROM admins WHERE id = ?", (admin_id,)
    ).fetchone()
    if row is None:
        session.clear()
        return
    # a session dies with the password it was opened with
    stamp = session.get("pwd_stamp")
    if stamp is not None and stamp != (row["password_hash"] or "")[-24:]:
        session.clear()
        flash("كلمة السر اتغيرت. سجّل الدخول من جديد.", "warning")
        return redirect(url_for("auth.login"))
    g.admin = row


def _enforce_session() -> None:
    if not session.get("admin_id"):
        return
    now = time.time()
    issued = session.get("issued_at", 0)
    seen = session.get("seen_at", 0)
    absolute = current_app.config["PERMANENT_SESSION_LIFETIME"]
    idle = current_app.config["IDLE_TIMEOUT"]
    if now - issued > absolute or now - seen > idle:
        session.clear()
        flash("انتهت الجلسة. سجّل الدخول من جديد.", "warning")
        return redirect(url_for("auth.login"))
    session["seen_at"] = now


def student_session_valid() -> bool:
    """A looked-up student keeps a short server-side session of their own."""
    stamp = session.get("student_at", 0)
    return bool(session.get("student_ref")) and (time.time() - stamp) < current_app.config["STUDENT_SESSION_TIMEOUT"]


# --------------------------------------------------------------------------
# access control
# --------------------------------------------------------------------------

def admin_required(*roles):
    allowed = roles or ("admin", "instructor")

    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            if g.get("admin") is None:
                if request.method == "GET":
                    return redirect(url_for("auth.login", next=request.path))
                abort(401)
            if g.admin["role"] not in allowed:
                abort(403)
            return view(*args, **kwargs)

        return wrapper

    return decorator


def course_scope() -> tuple:
    """Return (sql_fragment, params) limiting courses to what this admin may see.

    Admins see everything; an instructor sees only the courses assigned to them.
    """
    if g.admin["role"] == "admin":
        return "1 = 1", ()
    return "c.instructor_id = ?", (g.admin["id"],)


def assert_course_access(course):
    """403 when an instructor reaches for a course that is not theirs."""
    if g.admin["role"] == "admin":
        return
    if course is None or course["instructor_id"] != g.admin["id"]:
        abort(403)


# --------------------------------------------------------------------------
# wiring
# --------------------------------------------------------------------------

def _set_headers(response):
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
        "font-src 'self'; connect-src 'self'; form-action 'self'; frame-ancestors 'none'; "
        "base-uri 'none'; object-src 'none'",
    )
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    response.headers.setdefault("Permissions-Policy", "geolocation=(), camera=(), microphone=()")
    response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    if request.is_secure:
        response.headers.setdefault(
            "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
        )
    # Admin, student portal and the enrolment receipt are per-person pages: never
    # cached by a browser or a shared proxy, on either variant of the receipt.
    if request.path.startswith(("/admin", "/student", "/enrol/done")):
        response.headers["Cache-Control"] = "no-store"
    return response


def init_security(app) -> None:
    app.before_request(_load_admin)
    app.before_request(_enforce_session)
    app.before_request(_check_csrf)
    app.after_request(_set_headers)
    app.jinja_env.globals["csrf_token"] = csrf_token
