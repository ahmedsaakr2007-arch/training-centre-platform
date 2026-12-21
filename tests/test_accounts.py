"""Student accounts: sign up, sign in, sign out, and the booking gate."""

from conftest import csrf_from

SIGNUP = {
    "full_name": "منى عبد الرحمن",
    "email": "mona@example.com",
    "phone": "01000000001",
    "password": "correct horse battery",
    "password_again": "correct horse battery",
    "consent": "1",
}


def _post(client, path, data):
    token = csrf_from(client.get("/student"))
    return client.post(path, data={**data, "csrf_token": token}, follow_redirects=False)


def _signout(client):
    return client.post("/account/signout", data={"csrf_token": csrf_from(client.get("/student"))})


def test_signup_creates_account_and_signs_in(client):
    response = _post(client, "/account/signup?next=/courses", SIGNUP)
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/courses")
    page = client.get("/account/signin")
    # already signed in, so the sign-in page sends the visitor on rather than asking again
    assert page.status_code == 302


def test_signup_rejects_short_password(client):
    bad = {**SIGNUP, "password": "short", "password_again": "short"}
    response = _post(client, "/account/signup", bad)
    assert response.status_code == 400
    assert "8 حروف" in response.get_data(as_text=True)


def test_signup_rejects_duplicate_email(client):
    _post(client, "/account/signup", SIGNUP)
    _signout(client)
    second = {**SIGNUP, "phone": "01000000002"}
    response = _post(client, "/account/signup", second)
    assert response.status_code == 400
    assert "بالفعل" in response.get_data(as_text=True)


def test_signin_wrong_password_is_generic(client):
    _post(client, "/account/signup", SIGNUP)
    _signout(client)
    response = _post(
        client, "/account/signin", {"email": "mona@example.com", "password": "wrong password"}
    )
    assert response.status_code == 401
    body = response.get_data(as_text=True)
    assert "مش صح" in body
    assert "مش موجود" not in body


def test_signin_and_signout_round_trip(client):
    _post(client, "/account/signup", SIGNUP)
    _signout(client)
    response = _post(
        client,
        "/account/signin?next=/courses",
        {"email": "mona@example.com", "password": SIGNUP["password"]},
    )
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/courses")


def test_next_cannot_leave_the_site(client):
    for hostile in ("//evil.example", "https://evil.example", "/\\evil.example"):
        response = _post(
            client,
            "/account/signin",
            {"email": "nobody@example.com", "password": "whatever", "next": hostile},
        )
        page = client.get(f"/account/signin?next={hostile}")
        assert "evil.example" not in page.get_data(as_text=True).split('name="next"')[0]
        assert response.status_code in (200, 401)


def test_course_cta_asks_for_signin_first(client, app):
    import sqlite3

    conn = sqlite3.connect(app.config["DATABASE"])
    slug = conn.execute("SELECT slug FROM courses LIMIT 1").fetchone()[0]
    conn.close()
    body = client.get(f"/courses/{slug}").get_data(as_text=True)
    assert "/account/signin" in body
    assert "كمّل من غير حساب" in body


def test_enrolment_form_still_open_without_an_account(client, app):
    import sqlite3

    conn = sqlite3.connect(app.config["DATABASE"])
    slug = conn.execute("SELECT slug FROM courses LIMIT 1").fetchone()[0]
    conn.close()
    page = client.get(f"/courses/{slug}/enrol")
    assert page.status_code == 200
    assert 'name="full_name"' in page.get_data(as_text=True)


def test_course_page_never_prints_a_role_label_as_a_name(client, app):
    import sqlite3

    conn = sqlite3.connect(app.config["DATABASE"])
    row = conn.execute(
        "SELECT c.slug, i.full_name FROM courses c JOIN instructors i ON i.id = c.instructor_id LIMIT 1"
    ).fetchone() if conn.execute("SELECT name FROM sqlite_master WHERE name='instructors'").fetchone() else None
    if row is None:
        row = conn.execute("SELECT slug, NULL FROM courses LIMIT 1").fetchone()
    conn.close()
    body = client.get(f"/courses/{row[0]}").get_data(as_text=True)
    assert "مدربة 1" not in body
    assert "الفريق المسؤول" not in body


def test_signin_throttles_per_account_not_only_per_address(client):
    """Guessing one address from many networks must still run into a limit."""
    _post(client, "/account/signup", SIGNUP)
    _signout(client)
    blocked = False
    for _ in range(12):
        response = _post(
            client, "/account/signin", {"email": "mona@example.com", "password": "wrong-password"}
        )
        if response.status_code == 429:
            blocked = True
            break
    assert blocked, "sign-in never throttled for a repeated account"
