"""Admin authorisation: every route, roles, sessions, CSRF, rate limits."""

import re
import sqlite3
import time

import pytest

from conftest import csrf_from, login, token

ADMIN_GET_ROUTES = [
    "/admin/",
    "/admin/requests",
    "/admin/requests/1",
    "/admin/courses",
    "/admin/courses/new",
    "/admin/courses/1",
    "/admin/courses/1/groups",
    "/admin/courses/1/enrolments",
    "/admin/courses/1/materials",
    "/admin/courses/1/enrolments.csv",
    "/admin/audit",
]


@pytest.mark.parametrize("path", ADMIN_GET_ROUTES)
def test_admin_routes_require_login(client, path):
    response = client.get(path)
    assert response.status_code == 302
    assert "/admin/login" in response.headers["Location"]


@pytest.mark.parametrize(
    "path", ["/admin/requests/1", "/admin/courses/1/groups", "/admin/courses/1/materials"]
)
def test_admin_posts_require_login(client, path):
    response = client.post(path, data={"csrf_token": "x"})
    assert response.status_code in (400, 401)


def test_login_sets_session_and_reaches_dashboard(client):
    response = login(client, "admin")
    assert response.status_code == 302
    assert client.get("/admin/").status_code == 200


def test_login_wrong_password_is_generic(client):
    page = client.get("/admin/login")
    response = client.post(
        "/admin/login",
        data={"username": "admin", "password": "wrong-password", "csrf_token": csrf_from(page)},
    )
    assert response.status_code == 401
    body = response.get_data(as_text=True)
    assert "بيانات الدخول غير صحيحة" in body
    assert "Traceback" not in body


def test_login_is_rate_limited_after_five_failures(client):
    token_value = csrf_from(client.get("/admin/login"))
    statuses = []
    for _ in range(6):
        response = client.post(
            "/admin/login",
            data={"username": "hoda", "password": "nope-nope", "csrf_token": token_value},
        )
        statuses.append(response.status_code)
    assert statuses[-1] == 429
    assert statuses.count(401) == 5


def test_successful_login_clears_the_failure_counter(client, app):
    token_value = csrf_from(client.get("/admin/login"))
    for _ in range(4):
        client.post("/admin/login", data={"username": "salma", "password": "bad", "csrf_token": token_value})
    response = login(client, "salma")
    assert response.status_code == 302
    # a signed-in browser is redirected away from the login form, so the next
    # round of failures comes from a fresh client (same user, same IP bucket)
    second = app.test_client()
    token_value = csrf_from(second.get("/admin/login"))
    # a fresh failure counter is available again: five more failures, then blocked
    statuses = []
    for _ in range(6):
        statuses.append(
            second.post(
                "/admin/login",
                data={"username": "salma", "password": "bad", "csrf_token": token_value},
            ).status_code
        )
    assert statuses[:5] == [401] * 5
    assert statuses[5] == 429


def test_session_expires_after_idle_timeout(client):
    login(client, "admin")
    with client.session_transaction() as session:
        session["seen_at"] = time.time() - 60 * 60
    response = client.get("/admin/")
    assert response.status_code == 302
    assert "/admin/login" in response.headers["Location"]


def test_absolute_session_cap(client):
    login(client, "admin")
    with client.session_transaction() as session:
        session["issued_at"] = time.time() - 9 * 60 * 60
    assert client.get("/admin/").status_code == 302


def test_admin_post_requires_csrf(client):
    login(client, "admin")
    response = client.post("/admin/courses/1/groups", data={"name": "بدون توكن"})
    assert response.status_code == 400


def test_instructor_sees_only_their_courses(app):
    instructor = app.test_client()
    login(instructor, "hoda")
    html = instructor.get("/admin/courses").get_data(as_text=True)
    assert "تطوير الويب من الصفر" in html
    assert "التصميم الجرافيكي العملي" not in html


def test_instructor_cannot_open_another_course(app):
    instructor = app.test_client()
    login(instructor, "hoda")
    conn = sqlite3.connect(app.config["DATABASE"])
    other = conn.execute(
        "SELECT c.id FROM courses c JOIN admins a ON a.id = c.instructor_id WHERE a.username = 'youssef' LIMIT 1"
    ).fetchone()[0]
    conn.close()
    assert instructor.get(f"/admin/courses/{other}").status_code == 403
    assert instructor.get(f"/admin/courses/{other}/enrolments").status_code == 403
    assert instructor.get(f"/admin/courses/{other}/enrolments.csv").status_code == 403
    assert instructor.get(f"/admin/courses/{other}/groups").status_code == 403


def test_instructor_cannot_create_courses_or_read_audit(app):
    instructor = app.test_client()
    login(instructor, "hoda")
    assert instructor.get("/admin/courses/new").status_code == 403
    assert instructor.get("/admin/audit").status_code == 403


def test_instructor_cannot_open_another_courses_request(app):
    instructor = app.test_client()
    login(instructor, "youssef")
    conn = sqlite3.connect(app.config["DATABASE"])
    row = conn.execute(
        """SELECT r.id FROM requests r JOIN courses c ON c.id = r.course_id
           WHERE c.slug = 'fullstack-web' LIMIT 1"""
    ).fetchone()
    conn.close()
    assert instructor.get(f"/admin/requests/{row[0]}").status_code == 403


def test_logout_ends_the_session(client):
    login(client, "admin")
    page = client.get("/admin/")
    token_value = csrf_from(page)
    client.post("/admin/logout", data={"csrf_token": token_value})
    assert client.get("/admin/").status_code == 302


def test_approve_assigns_group_and_creates_enrolment(client, app):
    login(client, "admin")
    conn = sqlite3.connect(app.config["DATABASE"])
    conn.row_factory = sqlite3.Row
    request_row = conn.execute(
        "SELECT * FROM requests WHERE status = 'new' ORDER BY id LIMIT 1"
    ).fetchone()
    group = conn.execute(
        "SELECT * FROM groups WHERE course_id = ? ORDER BY id LIMIT 1", (request_row["course_id"],)
    ).fetchone()
    conn.close()

    token_value = csrf_from(client.get(f"/admin/requests/{request_row['id']}"))
    response = client.post(
        f"/admin/requests/{request_row['id']}",
        data={"action": "approve", "group_id": group["id"], "admin_note": "تم", "csrf_token": token_value},
    )
    assert response.status_code == 302

    conn = sqlite3.connect(app.config["DATABASE"])
    row = conn.execute(
        "SELECT status, group_id FROM requests WHERE id = ?", (request_row["id"],)
    ).fetchone()
    enrolment = conn.execute(
        "SELECT COUNT(*) FROM enrolments WHERE request_id = ?", (request_row["id"],)
    ).fetchone()[0]
    conn.close()
    assert row[0] == "approved"
    assert row[1] == group["id"]
    assert enrolment == 1


def test_approval_into_full_group_is_refused(client, app):
    login(client, "admin")
    conn = sqlite3.connect(app.config["DATABASE"])
    conn.row_factory = sqlite3.Row
    group = conn.execute(
        """SELECT g.* FROM groups g JOIN courses c ON c.id = g.course_id
           WHERE c.slug = 'graphic-design' LIMIT 1"""
    ).fetchone()
    request_row = conn.execute(
        """SELECT r.* FROM requests r JOIN courses c ON c.id = r.course_id
           WHERE c.slug = 'graphic-design' AND r.status = 'new' LIMIT 1"""
    ).fetchone()
    for index in range(group["capacity"]):
        cur = conn.execute(
            """INSERT INTO requests (course_id, group_id, full_name, phone, level_choice,
               placement_score, placement_level, preferred_mode, status, reference)
               VALUES (?, ?, 'متدرب تجريبي', ?, 'مبتدئ', 0, 'مبتدئ', 'onsite', 'approved', ?)""",
            (group["course_id"], group["id"], f"0102222{index:04d}", f"MR-F{index:04d}"),
        )
        conn.execute(
            "INSERT INTO enrolments (request_id, course_id, group_id) VALUES (?, ?, ?)",
            (cur.lastrowid, group["course_id"], group["id"]),
        )
    conn.commit()
    conn.close()

    token_value = csrf_from(client.get(f"/admin/requests/{request_row['id']}"))
    response = client.post(
        f"/admin/requests/{request_row['id']}",
        data={"action": "approve", "group_id": group["id"], "csrf_token": token_value},
    )
    assert response.status_code == 400
    assert "اكتملت" in response.get_data(as_text=True)


def test_export_is_scoped_to_one_course(admin_client, app):
    conn = sqlite3.connect(app.config["DATABASE"])
    conn.row_factory = sqlite3.Row
    course = conn.execute("SELECT * FROM courses WHERE slug = 'fullstack-web'").fetchone()
    other_names = [
        row[0]
        for row in conn.execute(
            """SELECT r.full_name FROM enrolments e JOIN requests r ON r.id = e.request_id
               WHERE e.course_id <> ?""",
            (course["id"],),
        ).fetchall()
    ]
    own_names = [
        row[0]
        for row in conn.execute(
            """SELECT r.full_name FROM enrolments e JOIN requests r ON r.id = e.request_id
               WHERE e.course_id = ?""",
            (course["id"],),
        ).fetchall()
    ]
    conn.close()

    response = admin_client.get(f"/admin/courses/{course['id']}/enrolments.csv")
    assert response.status_code == 200
    assert response.headers["Content-Type"].startswith("text/csv")
    assert "attachment" in response.headers["Content-Disposition"]
    body = response.get_data(as_text=True)
    assert body.startswith("\ufeff")
    assert "كود الطلب" in body
    for name in own_names:
        assert name in body
    for name in other_names:
        assert name not in body


def test_export_is_audited(admin_client, app):
    conn = sqlite3.connect(app.config["DATABASE"])
    course_id = conn.execute("SELECT id FROM courses LIMIT 1").fetchone()[0]
    conn.close()
    admin_client.get(f"/admin/courses/{course_id}/enrolments.csv")
    conn = sqlite3.connect(app.config["DATABASE"])
    count = conn.execute(
        "SELECT COUNT(*) FROM audit_log WHERE action = 'export_enrolments'"
    ).fetchone()[0]
    conn.close()
    assert count >= 1


def test_password_hash_is_argon2(app):
    conn = sqlite3.connect(app.config["DATABASE"])
    hashes = [row[0] for row in conn.execute("SELECT password_hash FROM admins")]
    conn.close()
    assert hashes
    for value in hashes:
        assert value.startswith("$argon2id$")
    assert all(len(value) > 40 for value in hashes)
