"""Enrolment: validation, placement scoring, group and capacity rules."""

import sqlite3

from conftest import token

FORM = {
    "full_name": "منى عبد الحميد سالم",
    "phone": "01000000999",
    "email": "mona.s@example.com",
    "preferred_mode": "onsite",
    "level_choice": "مبتدئ",
    "notes": "أفضل المواعيد المسائية",
    "consent": "on",
    "q_experience": "none",
    "q_hours": "low",
    "q_tools": "no",
    "q_goal": "basics",
}


def _post(client, slug, **overrides):
    data = dict(FORM)
    data.update(overrides)
    data["csrf_token"] = token(client, f"/courses/{slug}/enrol")
    return client.post(f"/courses/{slug}/enrol", data=data)


def _rows(app, sql, params=()):
    conn = sqlite3.connect(app.config["DATABASE"])
    conn.row_factory = sqlite3.Row
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return rows


def test_valid_request_is_stored_and_trackable(client, app):
    """A booking a client makes has to exist afterwards, or its reference means nothing."""
    response = _post(client, "fullstack-web")
    assert response.status_code == 302
    assert "/enrol/done/MR-" in response.headers["Location"]
    reference = response.headers["Location"].rsplit("/", 1)[-1]
    rows = _rows(app, "SELECT * FROM requests WHERE phone = '01000000999'")
    assert len(rows) == 1
    assert rows[0]["reference"] == reference
    receipt = client.get(response.headers["Location"])
    assert receipt.status_code == 200
    assert reference in receipt.get_data(as_text=True)

    # the same reference and phone find it from a browser that never saw the receipt
    stranger = app.test_client()
    from conftest import csrf_from

    token = csrf_from(stranger.get("/student"))
    found = stranger.post("/student", data={"reference": reference, "phone": FORM["phone"], "csrf_token": token})
    assert found.status_code == 302
    assert found.headers["Location"].endswith("/student/home")


def test_placement_level_is_computed_server_side(client, app):
    location = _post(
        client,
        "data-analysis-python",
        q_experience="worked",
        q_hours="high",
        q_tools="yes",
        q_goal="grow",
        placement_score="0",
        placement_level="مبتدئ",
    ).headers["Location"]
    html = client.get(location).get_data(as_text=True)
    assert "متقدم" in html, "the server-side score must still show on the receipt"
    rows = _rows(app, "SELECT * FROM requests WHERE phone = '01000000999'")
    assert rows and rows[0]["placement_level"] == "متقدم", "the score the visitor sent is ignored"


def test_low_answers_give_beginner_level(client, app):
    location = _post(client, "digital-marketing").headers["Location"]
    assert "مبتدئ" in client.get(location).get_data(as_text=True)


def test_invalid_phone_rejected(client, app):
    response = _post(client, "fullstack-web", phone="12345")
    assert response.status_code == 400
    assert _rows(app, "SELECT * FROM requests WHERE full_name = ?", (FORM["full_name"],)) == []


def test_missing_consent_rejected(client, app):
    response = _post(client, "fullstack-web", consent="")
    assert response.status_code == 400
    assert _rows(app, "SELECT * FROM requests WHERE phone = '01000000999'") == []


def test_incomplete_placement_rejected(client):
    response = _post(client, "fullstack-web", q_tools="")
    assert response.status_code == 400


def test_group_from_another_course_rejected(client, app):
    other_group = _rows(app, "SELECT g.id FROM groups g JOIN courses c ON c.id = g.course_id WHERE c.slug = 'graphic-design'")[0]["id"]
    response = _post(client, "fullstack-web", group_id=str(other_group))
    assert response.status_code == 400
    assert "المجموعة" in response.get_data(as_text=True)
    assert _rows(app, "SELECT * FROM requests WHERE phone = '01000000999'") == []


def test_full_group_rejected(client, app):
    group = _rows(
        app,
        """SELECT g.id, g.capacity FROM groups g JOIN courses c ON c.id = g.course_id
           WHERE c.slug = 'graphic-design' ORDER BY g.id LIMIT 1""",
    )[0]
    conn = sqlite3.connect(app.config["DATABASE"])
    for index in range(group["capacity"]):
        conn.execute(
            """INSERT INTO requests (course_id, group_id, full_name, phone, level_choice,
               placement_score, placement_level, preferred_mode, status, reference)
               SELECT course_id, ?, 'متدرب تجريبي', ?, 'مبتدئ', 0, 'مبتدئ', 'onsite', 'new', ?
               FROM groups WHERE id = ?""",
            (group["id"], f"0101111{index:04d}", f"MR-T{index:04d}", group["id"]),
        )
    conn.commit()
    conn.close()

    response = _post(client, "graphic-design", group_id=str(group["id"]))
    assert response.status_code == 400
    assert "اكتملت" in response.get_data(as_text=True)


def test_closed_group_rejected(client, app):
    group = _rows(
        app,
        "SELECT g.id FROM groups g JOIN courses c ON c.id = g.course_id WHERE c.slug = 'project-management'",
    )[0]["id"]
    conn = sqlite3.connect(app.config["DATABASE"])
    conn.execute("UPDATE groups SET is_open = 0 WHERE id = ?", (group,))
    conn.commit()
    conn.close()
    response = _post(client, "project-management", group_id=str(group))
    assert response.status_code == 400


def test_a_second_submission_for_the_same_course_is_refused(client, app):
    """One live request per phone per course: a double tap must not book twice."""
    first = _post(client, "spoken-english")
    assert first.status_code == 302
    second = _post(client, "spoken-english")
    assert second.status_code == 400
    assert "بالفعل" in second.get_data(as_text=True)
    assert len(_rows(app, "SELECT * FROM requests WHERE phone = '01000000999'")) == 1


def test_enrolment_is_rate_limited(client, app):
    app.config["ENROL_RATE_LIMIT"] = 2
    assert _post(client, "fullstack-web", phone="01000000881").status_code == 302
    assert _post(client, "graphic-design", phone="01000000882").status_code == 302
    blocked = _post(client, "spoken-english", phone="01000000883")
    assert blocked.status_code == 302  # bounced back to the form with a flash
    assert "بعتّ طلبات كتير" in client.get("/courses/spoken-english/enrol").get_data(as_text=True)


def test_csrf_token_required(client):
    response = client.post("/courses/fullstack-web/enrol", data=FORM)
    assert response.status_code == 400


def test_success_page_shows_reference(client, app):
    response = _post(client, "fullstack-web")
    location = response.headers["Location"]
    page = client.get(location)
    assert page.status_code == 200
    assert "MR-" in page.get_data(as_text=True)
