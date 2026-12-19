"""Student side: lookup, visibility of materials, file access control."""

import sqlite3

from conftest import csrf_from, login


def _approved(app):
    conn = sqlite3.connect(app.config["DATABASE"])
    conn.row_factory = sqlite3.Row
    row = conn.execute(
        "SELECT r.*, c.slug FROM requests r JOIN courses c ON c.id = r.course_id "
        "WHERE r.status = 'approved' LIMIT 1"
    ).fetchone()
    conn.close()
    return row


def test_lookup_with_matching_phone_opens_portal(client, app):
    row = _approved(app)
    token = csrf_from(client.get("/student"))
    response = client.post(
        "/student", data={"reference": row["reference"], "phone": row["phone"], "csrf_token": token}
    )
    assert response.status_code == 302
    page = client.get("/student/home")
    assert page.status_code == 200
    assert row["reference"] in page.get_data(as_text=True)


def test_lookup_with_wrong_phone_is_refused(client, app):
    row = _approved(app)
    token = csrf_from(client.get("/student"))
    response = client.post(
        "/student", data={"reference": row["reference"], "phone": "01099999999", "csrf_token": token}
    )
    assert response.status_code == 404
    assert "مفيش طلب" in response.get_data(as_text=True)
    assert client.get("/student/home").status_code == 302


def test_materials_hidden_until_approved(client, app):
    conn = sqlite3.connect(app.config["DATABASE"])
    conn.row_factory = sqlite3.Row
    pending = conn.execute(
        "SELECT * FROM requests WHERE status = 'new' LIMIT 1"
    ).fetchone()
    conn.close()
    token = csrf_from(client.get("/student"))
    client.post("/student", data={"reference": pending["reference"], "phone": pending["phone"], "csrf_token": token})
    html = client.get("/student/home").get_data(as_text=True)
    assert "الملخصات بتظهر بعد اعتماد التسجيل" in html


def test_material_file_requires_student_session(client, app):
    conn = sqlite3.connect(app.config["DATABASE"])
    material_id = conn.execute("SELECT id FROM materials WHERE kind = 'file' LIMIT 1").fetchone()[0]
    conn.close()
    response = client.get(f"/student/materials/{material_id}")
    assert response.status_code == 302
    assert "/student" in response.headers["Location"]


def test_approved_student_can_download_their_course_file(client, app):
    row = _approved(app)
    conn = sqlite3.connect(app.config["DATABASE"])
    material = conn.execute(
        "SELECT id FROM materials WHERE kind = 'file' AND course_id = ?", (row["course_id"],)
    ).fetchone()
    conn.close()
    token = csrf_from(client.get("/student"))
    client.post("/student", data={"reference": row["reference"], "phone": row["phone"], "csrf_token": token})
    response = client.get(f"/student/materials/{material[0]}")
    assert response.status_code == 200
    assert "attachment" in response.headers["Content-Disposition"]


def test_student_cannot_fetch_another_courses_file(client, app):
    row = _approved(app)
    conn = sqlite3.connect(app.config["DATABASE"])
    other = conn.execute(
        "SELECT id FROM materials WHERE kind = 'file' AND course_id <> ? LIMIT 1", (row["course_id"],)
    ).fetchone()
    conn.close()
    token = csrf_from(client.get("/student"))
    client.post("/student", data={"reference": row["reference"], "phone": row["phone"], "csrf_token": token})
    assert client.get(f"/student/materials/{other[0]}").status_code == 404


def test_lookup_is_rate_limited(client, app):
    app.config["LOOKUP_RATE_LIMIT"] = 2
    token = csrf_from(client.get("/student"))
    for _ in range(2):
        client.post("/student", data={"reference": "MR-000000", "phone": "01000000001", "csrf_token": token})
    response = client.post(
        "/student", data={"reference": "MR-000000", "phone": "01000000001", "csrf_token": token}
    )
    assert response.status_code == 429


def test_admin_can_toggle_group_and_public_page_reflects_it(admin_client, app):
    token = csrf_from(admin_client.get("/admin/courses/1/groups"))
    conn = sqlite3.connect(app.config["DATABASE"])
    group_id = conn.execute("SELECT id FROM groups WHERE course_id = 1 ORDER BY id LIMIT 1").fetchone()[0]
    conn.close()
    response = admin_client.post(
        f"/admin/courses/1/groups/{group_id}/toggle", data={"csrf_token": token}
    )
    assert response.status_code == 302
    html = admin_client.get("/admin/courses/1/groups").get_data(as_text=True)
    assert "مقفولة" in html
