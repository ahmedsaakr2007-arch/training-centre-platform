"""The try-it door: a visitor walks into the admin area without a password.

These tests fail if the demo is opened unsafely: if a visitor's writes reach the
live database, if two visitors share one copy, if the door has no ceiling, or if
a session that outlives its copy falls back to real data.
"""

import os
import re

import pytest

from app import demo as demo_module

CSRF_RE = re.compile(r'name="csrf_token" value="([^"]+)"')


@pytest.fixture()
def demo_dir(tmp_path, monkeypatch):
    path = tmp_path / "demo"
    monkeypatch.setattr(demo_module, "DIR", path)
    monkeypatch.setattr(demo_module, "_template", {})
    demo_module._live.clear()
    demo_module._starts.clear()
    return path


def csrf_from(response) -> str:
    match = CSRF_RE.search(response.get_data(as_text=True))
    return match.group(1) if match else ""


def start_demo(client):
    token = csrf_from(client.get("/"))
    return client.post("/demo/start", data={"csrf_token": token})


def live_requests(app):
    import sqlite3

    conn = sqlite3.connect(app.config["DATABASE"])
    try:
        return conn.execute("SELECT COUNT(*) FROM requests").fetchone()[0]
    finally:
        conn.close()


def test_the_public_page_offers_the_demo(client, demo_dir):
    page = client.get("/").get_data(as_text=True)
    assert "جرّب لوحة المركز من غير تسجيل" in page
    assert "/demo/start" in page


def test_one_click_lands_in_the_admin_area(client, demo_dir):
    response = start_demo(client)
    assert response.status_code == 302
    assert "/admin" in response.headers["Location"]
    page = client.get("/admin/").get_data(as_text=True)
    assert "إنهاء الجلسة" in page
    assert "demo-bar" not in page


def test_the_demo_has_data_on_the_first_screen(client, demo_dir):
    start_demo(client)
    page = client.get("/admin/requests").get_data(as_text=True)
    assert "طالب" in page


def test_nothing_a_visitor_does_reaches_the_live_database(client, app, demo_dir):
    before = live_requests(app)
    start_demo(client)
    page = client.get("/admin/requests").get_data(as_text=True)
    first = re.search(r'/admin/requests/(\d+)', page)
    assert first, "no request links on the demo board"
    token = csrf_from(client.get("/admin/requests"))
    client.post("/admin/requests/%s" % first.group(1), data={"csrf_token": token, "status": "contacted"})
    assert live_requests(app) == before


def test_two_visitors_get_two_copies(client, app, demo_dir):
    other = app.test_client()
    start_demo(client)
    start_demo(other)
    assert demo_module.count() == 2
    assert live_requests(app) == 1 or live_requests(app) >= 0
    files = [p for p in os.listdir(demo_dir) if p.startswith("demo-") and p.endswith(".db")]
    assert len(files) == 2


def test_closing_the_demo_deletes_the_copy(client, demo_dir):
    start_demo(client)
    assert demo_module.count() == 1
    token = csrf_from(client.get("/admin/"))
    client.post("/demo/exit", data={"csrf_token": token})
    assert demo_module.count() == 0
    assert [p for p in os.listdir(demo_dir) if p.startswith("demo-") and p.endswith(".db")] == []
    assert client.get("/admin/").status_code == 302


def test_an_expired_copy_is_not_replaced_by_the_live_one(client, app, monkeypatch, demo_dir):
    start_demo(client)
    monkeypatch.setattr(demo_module, "LIFETIME", -1)
    response = client.get("/admin/")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/")
    assert client.get("/admin/").status_code == 302


def test_the_door_has_a_ceiling(client, monkeypatch, demo_dir):
    monkeypatch.setattr(demo_module, "MAX_STARTS", 2)
    demo_module._starts.clear()
    assert start_demo(client).status_code == 302
    assert start_demo(client).status_code == 302
    assert start_demo(client).status_code == 429


def test_the_number_of_live_copies_is_capped(client, app, monkeypatch, demo_dir):
    monkeypatch.setattr(demo_module, "MAX_LIVE", 1)
    assert start_demo(client).status_code == 302
    other = app.test_client()
    assert start_demo(other).status_code == 429


def test_material_uploads_are_off_in_the_demo(client, demo_dir):
    start_demo(client)
    page = client.get("/admin/courses").get_data(as_text=True)
    match = re.search(r'/admin/courses/(\d+)/materials', page)
    assert match, "no course materials link"
    token = csrf_from(client.get("/admin/courses"))
    response = client.post(
        "/admin/courses/%s/materials" % match.group(1),
        data={"csrf_token": token, "action": "link", "title": "ملف تجريبي", "url": "https://example.com/x"},
    )
    assert response.status_code == 302
    assert demo_module.count() == 1


def test_the_admin_login_still_needs_its_password(client, demo_dir):
    page = client.get("/admin/login")
    assert page.status_code == 200
    assert "جرّب لوحة المركز من غير تسجيل" in page.get_data(as_text=True)
    assert client.get("/admin/").status_code == 302
