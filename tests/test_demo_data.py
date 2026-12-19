"""Demo-data hygiene: no invented brand, impossible phone numbers, masked lists, font licence."""

import re
import sqlite3
import time

from conftest import csrf_from, login

BRAND = "مِعيار"


def test_no_invented_brand_anywhere(client, app):
    pages = ["/", "/courses", "/courses/fullstack-web", "/student", "/admin/login"]
    for path in pages:
        html = client.get(path).get_data(as_text=True)
        assert BRAND not in html, f"invented brand on {path}"
        assert "مركز تدريب" in html or path == "/student"
    login(client, "admin")
    for path in ["/admin/", "/admin/requests", "/admin/courses"]:
        assert BRAND not in client.get(path).get_data(as_text=True)


def test_source_tree_has_no_invented_brand():
    import pathlib

    root = pathlib.Path(__file__).resolve().parents[1]
    for path in list(root.glob("*.md")) + list((root / "app").rglob("*.py")) + list((root / "app/templates").rglob("*.html")):
        text = path.read_text(encoding="utf-8")
        assert BRAND not in text, f"invented brand in {path}"


def test_seeded_phones_use_an_unallocated_prefix(app):
    conn = sqlite3.connect(app.config["DATABASE"])
    phones = [row[0] for row in conn.execute("SELECT phone FROM requests")]
    conn.close()
    assert phones
    for phone in phones:
        assert phone.startswith("019"), phone
        assert phone[3:] == phone[3:].zfill(8)


def test_phone_is_masked_in_admin_lists_and_export(admin_client, app):
    conn = sqlite3.connect(app.config["DATABASE"])
    row = conn.execute("SELECT phone, reference FROM requests ORDER BY id LIMIT 1").fetchone()
    conn.close()
    masked = "\u2066" + f"{row[0][:3]}****{row[0][-4:]}" + "\u2069"  # isolate keeps it LTR

    html = admin_client.get("/admin/requests").get_data(as_text=True)
    assert masked in html
    assert row[0] not in html

    export = admin_client.get("/admin/courses/1/enrolments.csv").get_data(as_text=True)
    assert "****" in export
    assert "01900000001" not in export


def test_phone_masking_can_be_switched_off(app):
    app.config["MASK_PHONES"] = False
    client = app.test_client()
    login(client, "admin")
    conn = sqlite3.connect(app.config["DATABASE"])
    phone = conn.execute("SELECT phone FROM requests ORDER BY id LIMIT 1").fetchone()[0]
    conn.close()
    html = client.get("/admin/requests").get_data(as_text=True)
    assert "\u2066" + phone + "\u2069" in html


def test_student_names_are_role_labels(app):
    conn = sqlite3.connect(app.config["DATABASE"])
    names = [row[0] for row in conn.execute("SELECT DISTINCT full_name FROM requests")]
    conn.close()
    assert names
    for name in names:
        assert re.fullmatch(r"طالب \d+", name), name


def test_font_licence_ships_with_the_font():
    import pathlib

    fonts = pathlib.Path(__file__).resolve().parents[1] / "app" / "static" / "fonts"
    licence = (fonts / "OFL.txt").read_text(encoding="utf-8")
    notice = (fonts / "NOTICE.txt").read_text(encoding="utf-8")
    assert "SIL OPEN FONT LICENSE Version 1.1" in licence
    assert "Copyright © 2017 IBM Corp." in licence
    assert "OFL.txt" in notice
    for name in ("IBMPlexSansArabic-Regular.ttf", "IBMPlexSansArabic-Bold.ttf"):
        assert (fonts / name).exists()
        assert name in notice


def test_idle_timeout_is_configurable(app):
    app.config["IDLE_TIMEOUT"] = 60
    client = app.test_client()
    login(client, "admin")
    with client.session_transaction() as session:
        session["seen_at"] = time.time() - 61
    assert client.get("/admin/").status_code == 302


def test_student_lookup_accepts_demo_numbers(client, app):
    conn = sqlite3.connect(app.config["DATABASE"])
    row = conn.execute("SELECT reference, phone FROM requests LIMIT 1").fetchone()
    conn.close()
    token = csrf_from(client.get("/student"))
    response = client.post(
        "/student", data={"reference": row[0], "phone": row[1], "csrf_token": token}
    )
    assert response.status_code == 302
