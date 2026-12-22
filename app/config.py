"""Application configuration.

Every value that could be secret comes from the environment. Nothing sensitive
is stored in this repository: see .env.example for what a deployment sets.
"""

import os
import pathlib
import secrets

BASE_DIR = pathlib.Path(__file__).resolve().parent.parent


def _bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def load_config() -> dict:
    env = os.environ.get("APP_ENV", "development").strip().lower()

    secret = os.environ.get("SECRET_KEY", "").strip()
    if not secret:
        if env == "production":
            raise RuntimeError(
                "SECRET_KEY is not set. Set it in the environment (see .env.example); "
                "the app refuses to start in production without it."
            )
        # Development only: an ephemeral key, so sessions reset on restart.
        secret = secrets.token_hex(32)

    instance_dir = pathlib.Path(os.environ.get("INSTANCE_DIR", str(BASE_DIR / "instance")))
    upload_dir = pathlib.Path(os.environ.get("UPLOAD_DIR", str(instance_dir / "uploads")))

    return {
        "ENV_NAME": env,
        "SECRET_KEY": secret,
        "DATABASE": os.environ.get("DATABASE_PATH", str(instance_dir / "app.db")),
        "UPLOAD_DIR": str(upload_dir),
        # Sessions: signed, HttpOnly, SameSite=Lax, Secure on HTTPS.
        "SESSION_COOKIE_NAME": "tc_session",
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "SESSION_COOKIE_SECURE": _bool("SESSION_COOKIE_SECURE", env == "production"),
        # Sessions, in seconds. The defaults are the shipped policy; the env vars
        # exist so a tester can shorten them instead of waiting half an hour.
        "PERMANENT_SESSION_LIFETIME": int(os.environ.get("SESSION_MAX_HOURS", "8")) * 60 * 60,
        "IDLE_TIMEOUT": int(os.environ.get("SESSION_IDLE_MINUTES", "30")) * 60,
        "STUDENT_SESSION_TIMEOUT": int(os.environ.get("STUDENT_SESSION_MINUTES", "45")) * 60,
        # Demo build: mask phone numbers in lists and exports.
        "MASK_PHONES": _bool("MASK_PHONES", True),
        # No mail service on the free host, so the reset link cannot be delivered.
        # Where this is off, the sign-in page hides "forgot password" and the reset
        # route explains that recovery is by contacting the centre.
        "PASSWORD_RESET_ONLINE": _bool("PASSWORD_RESET_ONLINE", True),
        # Behind a reverse proxy: only then is X-Forwarded-* believed, and only
        # for the configured number of trusted hops.
        "TRUST_PROXY": _bool("TRUST_PROXY", False),
        "PROXY_HOPS": int(os.environ.get("PROXY_HOPS", "1")),
        # Absolute links (e.g. anything built with _external=True) come from here,
        # never from the scheme the request happened to arrive with.
        "BASE_URL": os.environ.get("BASE_URL", "").rstrip("/"),
        "PREFERRED_URL_SCHEME": "https" if env == "production" else "http",
        # Uploads: hard request cap plus a per-file cap checked after parsing.
        "MAX_CONTENT_LENGTH": 6 * 1024 * 1024,
        "MAX_UPLOAD_BYTES": 5 * 1024 * 1024,
        # Rate limits (count / window seconds)
        "LOGIN_RATE_LIMIT": 5,
        "LOGIN_RATE_WINDOW": 15 * 60,
        "LOGIN_IP_RATE_LIMIT": 20,
        "LOGIN_IP_RATE_WINDOW": 15 * 60,
        "ENROL_RATE_LIMIT": 6,
        "ENROL_RATE_WINDOW": 60 * 60,
        "LOOKUP_RATE_LIMIT": 10,
        "LOOKUP_RATE_WINDOW": 15 * 60,
        "TESTING": False,
        "PROPAGATE_EXCEPTIONS": False,
    }
