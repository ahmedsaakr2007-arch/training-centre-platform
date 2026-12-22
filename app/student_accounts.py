"""Student accounts: sign up, sign in, sign out.

A visitor can read everything without an account. The account exists so a booking can be
attached to a person: sign-in is asked for at the moment of booking, and the booking form
still works without an account ("متابعة بدون حساب").

Passwords are argon2id hashes, the same hasher the staff sign-in uses. Errors are generic,
and both routes are rate limited per address.
"""

from __future__ import annotations

import hashlib
import re
import secrets
from datetime import datetime, timedelta

from flask import (
    current_app,
    Blueprint,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from .auth import hash_password, verify_password
from .db import get_db, query_one
from .security import client_ip, rate_limit
from .validators import clean_text

bp = Blueprint("account", __name__, url_prefix="/account")

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")


def current_account():
    """The signed-in student, or None. Cached on g for the request."""
    if "account" in g:
        return g.account
    g.account = None
    account_id = session.get("account_id")
    if account_id:
        g.account = query_one(
            "SELECT id, email, full_name, phone FROM accounts WHERE id = ?", (account_id,)
        )
    return g.account


def _with_mount(target: str) -> str:
    """Keep the review build's path prefix when a bare path was passed as ?next."""
    root = request.script_root or ""
    if root and not target.startswith(root + "/") and target != root:
        return root + target
    return target


def _safe_next(target: str, fallback: str) -> str:
    """Only allow a same-site path, never a full URL or a protocol-relative one."""
    if target and target.startswith("/") and not target.startswith("//") and "\\" not in target:
        return _with_mount(target)
    return fallback


@bp.route("/signin", methods=["GET", "POST"])
def signin():
    nxt = _safe_next(request.values.get("next", ""), url_for("public.index"))
    if current_account():
        return redirect(nxt)

    error = ""
    status = 200
    email = ""
    if request.method == "POST":
        email = clean_text(request.form.get("email"), 120).lower()
        password = request.form.get("password") or ""
        if not rate_limit(f"signin:{client_ip()}", 8, 15 * 60) or not rate_limit(
            f"signin-email:{email}", 8, 15 * 60
        ):
            # per address and per account: slow guessing from many addresses still
            # runs into the account counter
            error = "محاولات كتير. استنى ربع ساعة وحاول تاني."
            status = 429
        else:
            row = query_one("SELECT * FROM accounts WHERE email = ?", (email,))
            if row is None or not verify_password(row["password_hash"], password):
                error = "البريد أو كلمة السر مش صح."
                status = 401
            else:
                session.clear()
                session["account_id"] = row["id"]
                return redirect(nxt)
    return render_template("account/signin.html", error=error, email=email, next_url=nxt), status


@bp.route("/signup", methods=["GET", "POST"])
def signup():
    nxt = _safe_next(request.values.get("next", ""), url_for("public.index"))
    if current_account():
        return redirect(nxt)

    errors: dict[str, str] = {}
    form = {"email": "", "full_name": "", "phone": "", "consent": False}
    if request.method == "POST":
        form["email"] = clean_text(request.form.get("email"), 120).lower()
        form["full_name"] = clean_text(request.form.get("full_name"), 80)
        form["phone"] = clean_text(request.form.get("phone"), 20)
        form["consent"] = request.form.get("consent") == "1"
        password = request.form.get("password") or ""
        confirm = request.form.get("password_again") or ""

        if not EMAIL_RE.match(form["email"]):
            errors["email"] = "اكتب بريد إلكتروني صحيح."
        if len(form["full_name"]) < 3:
            errors["full_name"] = "اكتب اسمك."
        if len(password) < 8:
            errors["password"] = "كلمة السر 8 حروف على الأقل."
        elif password != confirm:
            errors["password_again"] = "كلمتين السر مش متطابقين."
        if not rate_limit(f"signup:{client_ip()}", 5, 60 * 60):
            errors["form"] = "محاولات كتير. استنى شوية وحاول تاني."

        if not errors:
            db = get_db()
            if query_one("SELECT id FROM accounts WHERE email = ?", (form["email"],)):
                errors["email"] = "فيه حساب بالبريد ده بالفعل. سجّل دخول."
            else:
                db.execute(
                    "INSERT INTO accounts (email, password_hash, full_name, phone) VALUES (?, ?, ?, ?)",
                    (form["email"], hash_password(password), form["full_name"], form["phone"]),
                )
                row = query_one("SELECT id FROM accounts WHERE email = ?", (form["email"],))
                session.clear()
                session["account_id"] = row["id"]
                flash("اتعمل حسابك. كمّل حجزك.", "ok")
                return redirect(nxt)

    return render_template("account/signup.html", errors=errors, form=form, next_url=nxt), (
        400 if errors else 200
    )


@bp.route("/forgot", methods=["GET", "POST"])
def forgot():
    """Ask for a reset link. The answer is the same either way, so the page cannot be
    used to learn which addresses have an account."""
    if not current_app.config.get("PASSWORD_RESET_ONLINE", True):
        return render_template("account/forgot.html", sent=False, link="", email="", online=False)
    sent = False
    link = ""
    if request.method == "POST":
        email = clean_text(request.form.get("email"), 120).lower()
        if not rate_limit(f"forgot:{client_ip()}", 5, 60 * 60):
            return render_template("account/forgot.html", sent=True, link="", email=email), 429
        row = query_one("SELECT id FROM accounts WHERE email = ?", (email,))
        if row is not None:
            token = secrets.token_urlsafe(32)
            expires = datetime.utcnow() + timedelta(minutes=45)
            get_db().execute(
                "UPDATE accounts SET reset_hash = ?, reset_expires = ? WHERE id = ?",
                (hashlib.sha256(token.encode()).hexdigest(), expires.isoformat(timespec="seconds"), row["id"]),
            )
            link = url_for("account.reset", token=token, _external=True)
        sent = True
    return render_template("account/forgot.html", sent=sent, link=link, email="")


@bp.route("/reset/<token>", methods=["GET", "POST"])
def reset(token):
    digest = hashlib.sha256(token.encode()).hexdigest()
    row = query_one("SELECT id, reset_expires FROM accounts WHERE reset_hash = ?", (digest,))
    if row is None or not row["reset_expires"] or row["reset_expires"] < datetime.utcnow().isoformat(timespec="seconds"):
        return render_template("account/reset.html", invalid=True, token=token), 400
    errors = {}
    if request.method == "POST":
        password = request.form.get("password") or ""
        confirm = request.form.get("password_again") or ""
        if len(password) < 8:
            errors["password"] = "كلمة السر 8 حروف على الأقل."
        elif password != confirm:
            errors["password_again"] = "كلمتين السر مش متطابقتين."
        if not errors:
            get_db().execute(
                "UPDATE accounts SET password_hash = ?, reset_hash = NULL, reset_expires = NULL WHERE id = ?",
                (hash_password(password), row["id"]),
            )
            session.clear()
            session["account_id"] = row["id"]
            flash("كلمة السر اتغيرت. أنت داخل بحسابك.", "ok")
            return redirect(url_for("public.index"))
    return render_template("account/reset.html", invalid=False, token=token, errors=errors)


@bp.post("/signout")
def signout():
    session.pop("account_id", None)
    flash("خرجت من حسابك.", "ok")
    return redirect(url_for("public.index"))
