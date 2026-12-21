"""Admin sign-in: argon2id hashes, generic errors, rate limits, session rotation."""

import time

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from flask import (
    Blueprint,
    current_app,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from .db import get_db, query_one
from .security import audit, client_ip, hash_ip, rate_clear, rate_limit
from .validators import clean_text

bp = Blueprint("auth", __name__, url_prefix="/admin")

_hasher = PasswordHasher()
# A fixed hash to verify against when the username does not exist, so a wrong
# user and a wrong password take the same time.
_DUMMY_HASH = _hasher.hash("dummy-password-for-timing")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(stored: str, password: str) -> bool:
    try:
        return _hasher.verify(stored, password)
    except (VerifyMismatchError, InvalidHashError, ValueError):
        return False


def _safe_next(target: str) -> str:
    if target and target.startswith("/admin") and "//" not in target and "\\" not in target:
        return target
    return url_for("admin.dashboard")


@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.get("admin"):
        return redirect(url_for("admin.dashboard"))

    error = ""
    status = 200
    if request.method == "POST":
        username = clean_text(request.form.get("username"), 40).lower()
        password = request.form.get("password") or ""
        ip = client_ip()

        if not rate_limit(
            f"login-ip:{ip}",
            current_app.config["LOGIN_IP_RATE_LIMIT"],
            current_app.config["LOGIN_IP_RATE_WINDOW"],
        ):
            status = 429
            error = "محاولات كتير من نفس الجهاز. استنى 15 دقيقة وحاول تاني."
        elif not rate_limit(
            f"login-user:{username}:{ip}",
            current_app.config["LOGIN_RATE_LIMIT"],
            current_app.config["LOGIN_RATE_WINDOW"],
        ):
            status = 429
            error = "محاولات كتير. استنى 15 دقيقة وحاول تاني."
        else:
            row = query_one(
                "SELECT id, username, password_hash, role, full_name FROM admins WHERE username = ?",
                (username,),
            )
            stored = row["password_hash"] if row else _DUMMY_HASH
            ok = verify_password(stored, password)
            if not ok or row is None or len(password) < 8:
                audit("login_failed", "", f"ip={hash_ip(ip)}", actor=username)
                status = 401
                error = "بيانات الدخول غير صحيحة."
            else:
                rate_clear(f"login-user:{username}:{ip}")
                session.clear()
                session.permanent = True
                session["admin_id"] = row["id"]
                session["pwd_stamp"] = (row["password_hash"] or "")[-24:]
                session["issued_at"] = time.time()
                session["seen_at"] = time.time()
                get_db().execute(
                    "UPDATE admins SET last_login_at = datetime('now') WHERE id = ?",
                    (row["id"],),
                )
                audit("login_ok", "", f"ip={hash_ip(ip)}", actor=row["username"])
                return redirect(_safe_next(request.args.get("next", "")))

    return render_template("admin/login.html", error=error), status


@bp.route("/logout", methods=["POST"])
def logout():
    if g.get("admin"):
        audit("logout", g.admin["username"])
    session.clear()
    flash("تم تسجيل الخروج.", "info")
    return redirect(url_for("public.index"))
