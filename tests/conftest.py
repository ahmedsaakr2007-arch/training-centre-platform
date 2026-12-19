"""Shared pytest fixtures: a throwaway database, a seeded app, a signed-in client."""

import pathlib
import re
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import create_app  # noqa: E402
from app.seed import seed  # noqa: E402

CSRF_RE = re.compile(r'name="csrf_token" value="([^"]+)"')


@pytest.fixture()
def app(tmp_path):
    application = create_app(
        {
            "TESTING": True,
            "PROPAGATE_EXCEPTIONS": False,
            "SECRET_KEY": "test-secret-key-for-pytest-only",
            "DATABASE": str(tmp_path / "test.db"),
            "UPLOAD_DIR": str(tmp_path / "uploads"),
            "SESSION_COOKIE_SECURE": False,
            "ENROL_RATE_LIMIT": 100,
            "ENROL_RATE_WINDOW": 3600,
            "LOOKUP_RATE_LIMIT": 100,
            "LOGIN_IP_RATE_LIMIT": 200,
            "LOGIN_RATE_LIMIT": 5,
            "LOGIN_RATE_WINDOW": 900,
        }
    )
    with application.app_context():
        application.config["DEMO_CREDS"] = seed(reset=True, config=application.config)
    return application


@pytest.fixture()
def client(app):
    return app.test_client()


def csrf_from(response) -> str:
    match = CSRF_RE.search(response.get_data(as_text=True))
    return match.group(1) if match else ""


def login(client, username="admin", password=None):
    app = client.application
    password = password or app.config["DEMO_CREDS"][username]
    page = client.get("/admin/login")
    token = csrf_from(page)
    return client.post(
        "/admin/login",
        data={"username": username, "password": password, "csrf_token": token},
        follow_redirects=False,
    )


def token(client, path="/courses"):
    return csrf_from(client.get(path))


@pytest.fixture()
def admin_client(client):
    login(client, "admin")
    return client
