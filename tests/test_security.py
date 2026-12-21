"""Security checks that belong to the build: headers, error hygiene, uploads, secrets."""

import io
import pathlib
import re
import sqlite3

from conftest import csrf_from, login

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_security_headers(client):
    response = client.get("/")
    assert "default-src 'self'" in response.headers["Content-Security-Policy"]
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "same-origin"


def test_admin_pages_are_not_cached(client):
    login(client, "admin")
    response = client.get("/admin/")
    assert response.headers.get("Cache-Control") == "no-store"


def test_500_page_hides_details(app):
    @app.route("/boom")
    def boom():
        raise RuntimeError("internal detail that must not leak")

    app.config["PROPAGATE_EXCEPTIONS"] = False
    response = app.test_client().get("/boom")
    body = response.get_data(as_text=True)
    assert response.status_code == 500
    assert "internal detail that must not leak" not in body
    assert "Traceback" not in body


def test_upload_rejects_wrong_type(admin_client):
    token = csrf_from(admin_client.get("/admin/courses/1/materials"))
    response = admin_client.post(
        "/admin/courses/1/materials",
        data={
            "action": "file",
            "title": "ملف ضار",
            "file": (io.BytesIO(b"<?php echo 1; ?>"), "shell.php"),
            "csrf_token": token,
        },
        content_type="multipart/form-data",
    )
    assert response.status_code == 400
    assert "غير مسموح" in response.get_data(as_text=True)


def test_upload_rejects_disguised_file(admin_client):
    token = csrf_from(admin_client.get("/admin/courses/1/materials"))
    response = admin_client.post(
        "/admin/courses/1/materials",
        data={
            "action": "file",
            "title": "ملف متنكر",
            "file": (io.BytesIO(b"<?php echo 1; ?>"), "summary.pdf"),
            "csrf_token": token,
        },
        content_type="multipart/form-data",
    )
    assert response.status_code == 400


def test_upload_accepts_real_pdf(admin_client, app):
    token = csrf_from(admin_client.get("/admin/courses/1/materials"))
    response = admin_client.post(
        "/admin/courses/1/materials",
        data={
            "action": "file",
            "title": "ملخص تجريبي",
            "file": (io.BytesIO(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n1 0 obj\n<<>>\nendobj\n"), "summary.pdf"),
            "csrf_token": token,
        },
        content_type="multipart/form-data",
    )
    assert response.status_code == 302
    conn = sqlite3.connect(app.config["DATABASE"])
    row = conn.execute("SELECT kind, mime_type FROM materials WHERE title = 'ملخص تجريبي'").fetchone()
    conn.close()
    assert row == ("file", "application/pdf")


def test_link_material_requires_https(admin_client):
    token = csrf_from(admin_client.get("/admin/courses/1/materials"))
    response = admin_client.post(
        "/admin/courses/1/materials",
        data={"action": "link", "title": "رابط", "url": "javascript:alert(1)", "csrf_token": token},
    )
    assert response.status_code == 400


def test_no_secrets_committed():
    forbidden = [
        re.compile(r"SECRET_KEY\s*=\s*['\"][0-9a-fA-F]{16,}"),
        re.compile(r"password\s*=\s*['\"][^'\"]{8,}['\"]", re.IGNORECASE),
    ]
    allowed_files = {"config.py", "auth.py", "seed.py", "conftest.py", ".env.example"}
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        if any(part in {".git", "instance", "__pycache__", ".pytest_cache"} for part in path.parts):
            continue
        if path.suffix not in {".py", ".md", ".txt", ".html", ".js", ".css", ".sql", ".yml", ".example", ""}:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for pattern in forbidden:
            for match in pattern.finditer(text):
                assert path.name in allowed_files, f"possible secret in {path}: {match.group(0)[:40]}"


def test_sql_is_parameterised():
    pattern = re.compile(r"\.execute\(\s*f['\"]")
    for path in (ROOT / "app").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert not pattern.search(text), f"f-string SQL in {path}"


def test_gitignore_covers_local_state():
    text = (ROOT / ".gitignore").read_text(encoding="utf-8")
    for entry in ("instance/", ".env", "*.db"):
        assert entry in text


def test_login_page_is_noindex(client):
    html = client.get("/admin/login").get_data(as_text=True)
    assert "noindex" in html


def test_session_dies_when_the_password_changes(admin_client, app):
    """A stolen session must not outlive a credential change."""
    import sqlite3

    from app.auth import hash_password

    assert admin_client.get("/admin/").status_code == 200
    conn = sqlite3.connect(app.config["DATABASE"])
    conn.execute("UPDATE admins SET password_hash = ? WHERE username = 'admin'", (hash_password("a-brand-new-one"),))
    conn.commit()
    conn.close()
    response = admin_client.get("/admin/", follow_redirects=False)
    assert response.status_code == 302
    assert "/admin/login" in response.headers["Location"]
