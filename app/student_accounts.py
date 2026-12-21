"""Student accounts: sign up, sign in, sign out.

A visitor can read everything without an account. The account exists so a booking can be
attached to a person: sign-in is asked for at the moment of booking, and the booking form
still works without an account ("متابعة بدون حساب").

Passwords are argon2id hashes, the same hasher the staff sign-in uses. Errors are generic,
and both routes are rate limited per address.
"""

from __future__ import annotations

import re

from flask import (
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
    form = {"email": "", "full_name": "", "phone": ""}
    if request.method == "POST":
        form["email"] = clean_text(request.form.get("email"), 120).lower()
        form["full_name"] = clean_text(request.form.get("full_name"), 80)
        form["phone"] = clean_text(request.form.get("phone"), 20)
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


@bp.post("/signout")
def signout():
    session.pop("account_id", None)
    flash("خرجت من حسابك.", "ok")
    return redirect(url_for("public.index"))
