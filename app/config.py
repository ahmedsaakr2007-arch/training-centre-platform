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
        "PERMANENT_SESSION_LIFETIME": 8 * 60 * 60,  # absolute cap, seconds
        "IDLE_TIMEOUT": 30 * 60,  # sign out after this much inactivity
        "STUDENT_SESSION_TIMEOUT": 45 * 60,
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
