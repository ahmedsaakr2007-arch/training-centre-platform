"""Regression tests for the nine cross-test findings (F1-F9)."""

import io
import pathlib
import re
import sqlite3

import pytest

from app import create_app
from app.seed import seed
from conftest import csrf_from, login


def _db(app):
    conn = sqlite3.connect(app.config["DATABASE"])
    conn.row_factory = sqlite3.Row
    return conn


def _occupancy(app, group_id):
    conn = _db(app)
    approved = conn.execute(
        "SELECT COUNT(*) FROM enrolments WHERE group_id = ?", (group_id,)
    ).fetchone()[0]
    pending = conn.execute(
        "SELECT COUNT(*) FROM requests WHERE group_id = ? AND status IN ('new','contacted')",
        (group_id,),
    ).fetchone()[0]
    conn.close()
    return approved, pending, approved + pending


# ---------------------------------------------------------------- F1
def test_leaving_approved_releases_the_seat_and_reapproval_works(admin_client, app):
    conn = _db(app)
    request_row = conn.execute(
        "SELECT * FROM requests WHERE status = 'new' ORDER BY id LIMIT 1"
    ).fetchone()
    group = conn.execute(
        "SELECT * FROM groups WHERE course_id = ? ORDER BY id LIMIT 1", (request_row["course_id"],)
    ).fetchone()
    conn.close()

    approved0, pending0, taken0 = _occupancy(app, group["id"])

    token = csrf_from(admin_client.get(f"/admin/requests/{request_row['id']}"))
    approve = admin_client.post(
        f"/admin/requests/{request_row['id']}",
        data={"action": "approve", "group_id": group["id"], "csrf_token": token},
    )
    assert approve.status_code == 302
    approved, pending, taken = _occupancy(app, group["id"])
    assert (approved, pending) == (approved0 + 1, pending0 - 1)
    assert taken == taken0, "moving pending to approved must not change occupancy"

    # move it back to "contacted"
    token = csrf_from(admin_client.get(f"/admin/requests/{request_row['id']}"))
    back = admin_client.post(
        f"/admin/requests/{request_row['id']}",
        data={"action": "contacted", "admin_note": "نراجع المواعيد", "csrf_token": token},
    )
    assert back.status_code == 302

    conn = _db(app)
    enrolment = conn.execute(
        "SELECT COUNT(*) FROM enrolments WHERE request_id = ?", (request_row["id"],)
    ).fetchone()[0]
    status = conn.execute(
        "SELECT status FROM requests WHERE id = ?", (request_row["id"],)
    ).fetchone()[0]
    conn.close()
    assert enrolment == 0, "the enrolment row must be released with the status change"
    assert status == "contacted"
    approved, pending, taken = _occupancy(app, group["id"])
    assert (approved, pending) == (approved0, pending0)
    assert taken == taken0, "occupancy must not double-count the same request"

    # and it can be approved again, exactly once
    token = csrf_from(admin_client.get(f"/admin/requests/{request_row['id']}"))
    again = admin_client.post(
        f"/admin/requests/{request_row['id']}",
        data={"action": "approve", "group_id": group["id"], "csrf_token": token},
    )
    assert again.status_code == 302
    approved, pending, taken = _occupancy(app, group["id"])
    assert (approved, pending) == (approved0 + 1, pending0 - 1)
    assert taken == taken0


def test_reapproval_into_a_group_that_filled_up_is_refused(admin_client, app):
    conn = _db(app)
    request_row = conn.execute(
        """SELECT r.* FROM requests r JOIN courses c ON c.id = r.course_id
           WHERE c.slug = 'graphic-design' AND r.status = 'new' LIMIT 1"""
    ).fetchone()
    group = conn.execute(
        "SELECT * FROM groups WHERE course_id = ? LIMIT 1", (request_row["course_id"],)
    ).fetchone()
    conn.close()

    token = csrf_from(admin_client.get(f"/admin/requests/{request_row['id']}"))
    admin_client.post(
        f"/admin/requests/{request_row['id']}",
        data={"action": "approve", "group_id": group["id"], "csrf_token": token},
    )
    token = csrf_from(admin_client.get(f"/admin/requests/{request_row['id']}"))
    admin_client.post(
        f"/admin/requests/{request_row['id']}",
        data={"action": "contacted", "csrf_token": token},
    )

    # someone else fills the group while the request is pending again
    conn = _db(app)
    for index in range(group["capacity"] - 1):
        cur = conn.execute(
            """INSERT INTO requests (course_id, group_id, full_name, phone, level_choice,
               placement_score, placement_level, preferred_mode, status, reference)
               VALUES (?, ?, 'طالب اختبار', ?, 'مبتدئ', 0, 'مبتدئ', 'onsite', 'approved', ?)""",
            (group["course_id"], group["id"], f"01900009{index:03d}", f"MR-T{index:03d}"),
        )
        conn.execute(
            "INSERT INTO enrolments (request_id, course_id, group_id) VALUES (?, ?, ?)",
            (cur.lastrowid, group["course_id"], group["id"]),
        )
    conn.commit()
    conn.close()

    token = csrf_from(admin_client.get(f"/admin/requests/{request_row['id']}"))
    response = admin_client.post(
        f"/admin/requests/{request_row['id']}",
        data={"action": "approve", "group_id": group["id"], "csrf_token": token},
    )
    assert response.status_code == 400
    assert "اكتملت" in response.get_data(as_text=True)


# ---------------------------------------------------------------- F2 / F3
def _ip_probe(app):
    from app.security import client_ip

    app.add_url_rule("/_ip", "_ip", lambda: client_ip())
    return app


def test_forwarded_for_is_ignored_without_a_proxy_boundary(app):
    probe = _ip_probe(app)
    client = probe.test_client()
    response = client.get("/_ip", headers={"X-Forwarded-For": "1.2.3.4"})
    assert response.get_data(as_text=True) == "127.0.0.1"


def test_forwarded_for_is_honoured_only_with_the_proxy_configured(tmp_path):
    proxied = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-secret-key-for-pytest-only",
            "DATABASE": str(tmp_path / "p.db"),
            "UPLOAD_DIR": str(tmp_path / "uploads"),
            "TRUST_PROXY": True,
            "PROXY_HOPS": 1,
            "SESSION_COOKIE_SECURE": False,
        }
    )
    with proxied.app_context():
        seed(reset=True, config=proxied.config)
    probe = _ip_probe(proxied)
    client = probe.test_client()
    # one trusted hop: the rightmost entry is the client the proxy saw
    response = client.get("/_ip", headers={"X-Forwarded-For": "1.2.3.4, 5.6.7.8"})
    assert response.get_data(as_text=True) == "5.6.7.8"


def test_hsts_requires_the_proxy_boundary_and_https(tmp_path):
    proxied = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-secret-key-for-pytest-only",
            "DATABASE": str(tmp_path / "p.db"),
            "UPLOAD_DIR": str(tmp_path / "uploads"),
            "TRUST_PROXY": True,
            "PROXY_HOPS": 1,
            "SESSION_COOKIE_SECURE": False,
        }
    )
    with proxied.app_context():
        seed(reset=True, config=proxied.config)
    response = proxied.test_client().get("/", headers={"X-Forwarded-Proto": "https"})
    assert "Strict-Transport-Security" in response.headers


def test_hsts_absent_without_proxy_or_tls(app):
    response = app.test_client().get("/", headers={"X-Forwarded-Proto": "https"})
    assert "Strict-Transport-Security" not in response.headers


def test_absolute_urls_use_the_configured_scheme(tmp_path):
    configured = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-secret-key-for-pytest-only",
            "DATABASE": str(tmp_path / "b.db"),
            "UPLOAD_DIR": str(tmp_path / "uploads"),
            "PREFERRED_URL_SCHEME": "https",
            "SESSION_COOKIE_SECURE": False,
        }
    )
    with configured.app_context():
        seed(reset=True, config=configured.config)
    with configured.test_request_context("/"):
        from flask import url_for

        assert url_for("public.credits", _external=True).startswith("https://")


# ---------------------------------------------------------------- F4
def test_course_groups_table_stacks_with_labels(client):
    html = client.get("/courses/fullstack-web").get_data(as_text=True)
    assert 'class="data-table responsive-table"' in html
    for label in ("المجموعة", "المواعيد", "الحضور", "المقاعد"):
        assert f'data-label="{label}"' in html


# ---------------------------------------------------------------- F5
def test_instructor_cannot_change_ownership_or_publishing(app):
    instructor = app.test_client()
    login(instructor, "hoda")

    conn = _db(app)
    course = conn.execute(
        "SELECT * FROM courses WHERE instructor_id = (SELECT id FROM admins WHERE username='hoda') LIMIT 1"
    ).fetchone()
    other_admin = conn.execute("SELECT id FROM admins WHERE username='salma'").fetchone()[0]
    conn.close()

    token = csrf_from(instructor.get(f"/admin/courses/{course['id']}"))
    response = instructor.post(
        f"/admin/courses/{course['id']}",
        data={
            "title": course["title"],
            "slug": course["slug"],
            "category": course["category"],
            "summary": course["summary"],
            "description": course["description"],
            "mode": course["mode"],
            "duration_weeks": course["duration_weeks"],
            "hours_total": course["hours_total"],
            "fee_egp": course["fee_egp"],
            "start_date": course["start_date"],
            "level": course["level"],
            "instructor_name": course["instructor_name"],
            "cover_image": course["cover_image"],
            "instructor_id": str(other_admin),  # attempt to hand the course over
            "csrf_token": token,
        },
    )
    assert response.status_code == 403

    conn = _db(app)
    after = conn.execute("SELECT instructor_id, is_published FROM courses WHERE id = ?", (course["id"],)).fetchone()
    conn.close()
    assert after["instructor_id"] == course["instructor_id"]


def test_instructor_can_still_edit_the_content_fields(app):
    instructor = app.test_client()
    login(instructor, "hoda")
    conn = _db(app)
    course = conn.execute(
        "SELECT * FROM courses WHERE instructor_id = (SELECT id FROM admins WHERE username='hoda') LIMIT 1"
    ).fetchone()
    conn.close()
    token = csrf_from(instructor.get(f"/admin/courses/{course['id']}"))
    response = instructor.post(
        f"/admin/courses/{course['id']}",
        data={
            "title": course["title"],
            "slug": course["slug"],
            "category": course["category"],
            "summary": course["summary"] + " (محدث)",
            "description": course["description"],
            "mode": course["mode"],
            "duration_weeks": course["duration_weeks"],
            "hours_total": course["hours_total"],
            "fee_egp": course["fee_egp"],
            "start_date": course["start_date"],
            "level": course["level"],
            "instructor_name": course["instructor_name"],
            "cover_image": course["cover_image"],
            "is_published": "on",  # unchanged in effect
            "csrf_token": token,
        },
    )
    assert response.status_code == 302


# ---------------------------------------------------------------- F6
def test_credits_page_lists_every_asset_with_licence_and_source(client):
    page = client.get("/credits")
    html = page.get_data(as_text=True)
    assert page.status_code == 200
    from app.credits import PHOTOS

    for photo in PHOTOS:
        assert photo["file"] in html
        assert photo["source"] in html
        assert photo["licence"] in html
    assert "SIL Open Font License 1.1" in html
    # an internal repository path is not something a visitor should ever see
    assert "app/static" not in html


def test_footer_links_to_the_credits_page(client):
    html = client.get("/").get_data(as_text=True)
    assert 'href="/credits"' in html


# ---------------------------------------------------------------- F7
def test_requirements_are_pinned_and_dev_file_exists():
    root = pathlib.Path(__file__).resolve().parents[1]
    runtime = (root / "requirements.txt").read_text(encoding="utf-8").splitlines()
    dev = (root / "requirements-dev.txt").read_text(encoding="utf-8").splitlines()
    runtime_pins = [line for line in runtime if line.strip() and not line.startswith("#")]
    assert runtime_pins
    for line in runtime_pins:
        assert re.fullmatch(r"[A-Za-z0-9_.\-]+==[0-9][^\s]*", line), line
    assert any(line.strip() == "-r requirements.txt" for line in dev)
    assert any(line.startswith("pytest==") for line in dev)
    for line in dev:
        line = line.strip()
        if not line or line.startswith("#") or line.startswith("-r"):
            continue
        assert re.fullmatch(r"[A-Za-z0-9_.\-]+==[0-9][^\s]*", line), line


# ---------------------------------------------------------------- F8
def test_readme_test_count_matches_the_suite():
    root = pathlib.Path(__file__).resolve().parents[1]
    readme = (root / "README.md").read_text(encoding="utf-8")
    count = len([p for p in (root / "tests").glob("test_*.py") for line in p.read_text(encoding="utf-8").splitlines() if line.startswith("def test_")])
    match = re.search(r"(\d+)\s+(?:دالة\s+)?اختبار", readme)
    assert match, "README must state the number of tests"
    assert int(match.group(1)) == count, f"README says {match.group(1)}, suite has {count}"


# ---------------------------------------------------------------- F9
def test_seeded_references_are_unguessable(app):
    conn = _db(app)
    refs = [row[0] for row in conn.execute("SELECT reference FROM requests")]
    conn.close()
    assert refs
    assert len(set(refs)) == len(refs), "references must be unique"
    for ref in refs:
        assert re.fullmatch(r"MR-[ACDEFGHJKLMNPQRTUVWXY3456789]{6}", ref), ref
    # no sequential pattern: consecutive rows must not be adjacent numbers
    assert not any(ref[3:].isdigit() for ref in refs)


def _enrol(client, slug="fullstack-web", phone="01000000999"):
    from conftest import token as csrf_of

    data = {
        "full_name": "سلمى عبد الله",
        "phone": phone,
        "email": "student99@example.com",
        "preferred_mode": "onsite",
        "level_choice": "مبتدئ",
        "notes": "ملاحظة",
        "consent": "on",
        "q_experience": "none",
        "q_hours": "low",
        "q_tools": "no",
        "q_goal": "basics",
        "csrf_token": csrf_of(client, f"/courses/{slug}/enrol"),
    }
    response = client.post(f"/courses/{slug}/enrol", data=data)
    assert response.status_code == 302
    return response.headers["Location"]


def test_a_forwarded_receipt_link_reveals_no_personal_data(app):
    """The request is stored now, but the receipt URL is still not a way to read it.

    Anyone holding the link sees the reference and the course; the name, the phone
    and the email come only to the browser that submitted it, or through the
    reference-plus-phone lookup.
    """
    enroller = app.test_client()
    location = _enrol(enroller)

    conn = _db(app)
    stored = conn.execute("SELECT * FROM requests WHERE phone = '01000000999'").fetchone()
    conn.close()
    assert stored is not None, "a booking has to be stored to be trackable"

    stranger = app.test_client()  # no session, no receipt
    response = stranger.get(location)
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    for secret in ("سلمى عبد الله", "01000000999", "student99@example.com"):
        assert secret not in html, f"receipt leaked {secret!r}"
    assert location.rsplit("/", 1)[-1] in html


def test_the_enrolling_session_sees_its_own_details(app):
    enroller = app.test_client()
    location = _enrol(enroller)
    response = enroller.get(location)
    assert response.headers.get("Cache-Control") == "no-store"
    html = response.get_data(as_text=True)
    assert "سلمى عبد الله" in html
    assert "طلب جديد" in html


def test_reference_plus_phone_returns_the_details_of_a_real_booking(app):
    """Seeded rows and a client's own booking both answer to the right phone, and only that."""
    conn = _db(app)
    seeded = conn.execute("SELECT reference, phone FROM requests ORDER BY id LIMIT 1").fetchone()
    conn.close()

    stranger = app.test_client()
    token = csrf_from(stranger.get("/student"))
    ok = stranger.post(
        "/student", data={"reference": seeded["reference"], "phone": seeded["phone"], "csrf_token": token}
    )
    assert ok.status_code == 302

    other = app.test_client()
    token = csrf_from(other.get("/student"))
    bad = other.post(
        "/student", data={"reference": seeded["reference"], "phone": "01000000998", "csrf_token": token}
    )
    assert bad.status_code == 404

    demo = app.test_client()
    location = _enrol(demo)
    demo_ref = location.rsplit("/", 1)[-1]
    token = csrf_from(demo.get("/student"))
    wrong = demo.post("/student", data={"reference": demo_ref, "phone": "01000000998", "csrf_token": token})
    assert wrong.status_code == 404, "the phone number is the second half of the key"

    token = csrf_from(demo.get("/student"))
    found = demo.post("/student", data={"reference": demo_ref, "phone": "01000000999", "csrf_token": token})
    assert found.status_code == 302, "a real booking must be findable by its own reference and phone"
    assert found.headers["Location"].endswith("/student/home")


def test_lookup_stays_rate_limited(client, app):
    app.config["LOOKUP_RATE_LIMIT"] = 1
    token = csrf_from(client.get("/student"))
    client.post("/student", data={"reference": "MR-AAAAAA", "phone": "01900000001", "csrf_token": token})
    second = client.post(
        "/student", data={"reference": "MR-AAAAAA", "phone": "01900000001", "csrf_token": token}
    )
    assert second.status_code == 429


# ---------------------------------------------------------------- F10
SIGNUP_FULL = {
    "full_name": "منى عبد الرحمن",
    "email": "mona@example.com",
    "phone": "01000000001",
    "password": "correct horse battery",
    "password_again": "correct horse battery",
    "consent": "1",
}


def test_forgot_password_sends_a_link_that_resets_the_password(client, app):
    token = csrf_from(client.get("/account/signup"))
    created = client.post("/account/signup", data={**SIGNUP_FULL, "csrf_token": token})
    assert created.status_code == 302
    client.post("/account/signout", data={"csrf_token": csrf_from(client.get("/student"))})

    page = client.get("/account/forgot")
    token = csrf_from(page)
    answer = client.post("/account/forgot", data={"email": SIGNUP_FULL["email"], "csrf_token": token})
    assert answer.status_code == 200, "the forgot form must not 500"
    match = re.search(r"/account/reset/[A-Za-z0-9_\-]+", answer.get_data(as_text=True))
    assert match, "the demo build has no mailer, so the reset link is shown on the page"

    reset_page = client.get(match.group(0))
    assert reset_page.status_code == 200
    done = client.post(
        match.group(0),
        data={
            "password": "brand new password",
            "password_again": "brand new password",
            "csrf_token": csrf_from(reset_page),
        },
    )
    assert done.status_code == 302

    # a reset signs you in, so step back out before proving the new password works
    client.post("/account/signout", data={"csrf_token": csrf_from(client.get("/student"))})
    signin_page = client.get("/account/signin")
    signed = client.post(
        "/account/signin",
        data={
            "email": SIGNUP_FULL["email"],
            "password": "brand new password",
            "csrf_token": csrf_from(signin_page),
        },
    )
    assert signed.status_code == 302, "the new password must work after a reset"


def test_forgot_password_answers_the_same_for_an_unknown_address(client, app):
    token = csrf_from(client.get("/account/forgot"))
    answer = client.post("/account/forgot", data={"email": "nobody@example.com", "csrf_token": token})
    assert answer.status_code == 200
    assert "/account/reset/" not in answer.get_data(as_text=True)


def test_lookup_rejects_a_bad_reference_and_phone_format(client, app):
    token = csrf_from(client.get("/student"))
    bad_reference = client.post(
        "/student", data={"reference": "0000", "phone": "01000000001", "csrf_token": token}
    )
    assert bad_reference.status_code == 400
    bad_phone = client.post(
        "/student", data={"reference": "MR-AAAAAA", "phone": "abc", "csrf_token": token}
    )
    assert bad_phone.status_code == 400
    assert "غير صحيح" in bad_phone.get_data(as_text=True)


def test_lookup_finds_a_seeded_request_by_reference_and_phone(client, app):
    conn = sqlite3.connect(app.config["DATABASE"])
    reference, phone = conn.execute("SELECT reference, phone FROM requests LIMIT 1").fetchone()
    conn.close()
    token = csrf_from(client.get("/student"))
    found = client.post("/student", data={"reference": reference, "phone": phone, "csrf_token": token})
    assert found.status_code == 302
    assert found.headers["Location"].endswith("/student/home")
