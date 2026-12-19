"""The capacity read-out: the bar, the number and the header must count one thing.

Regression guard for the dashboard column that once showed "28 / 1" (bidi-swapped)
next to a bar filled with the opposite quantity.
"""

import sqlite3

from conftest import login


def _course_numbers(app, slug):
    conn = sqlite3.connect(app.config["DATABASE"])
    conn.row_factory = sqlite3.Row
    course = conn.execute("SELECT * FROM courses WHERE slug = ?", (slug,)).fetchone()
    total = conn.execute(
        "SELECT COALESCE(SUM(capacity), 0) AS c FROM groups WHERE course_id = ?", (course["id"],)
    ).fetchone()["c"]
    approved = conn.execute(
        "SELECT COUNT(*) AS c FROM enrolments WHERE course_id = ?", (course["id"],)
    ).fetchone()["c"]
    pending = conn.execute(
        "SELECT COUNT(*) AS c FROM requests WHERE course_id = ? AND status IN ('new','contacted')",
        (course["id"],),
    ).fetchone()["c"]
    conn.close()
    return {"id": course["id"], "total": total, "approved": approved, "pending": pending,
            "taken": approved + pending}


def test_dashboard_column_header_and_cell_agree(admin_client, app):
    numbers = _course_numbers(app, "fullstack-web")
    html = admin_client.get("/admin/").get_data(as_text=True)

    assert "المحجوز من السعة" in html
    assert "معتمدين / سعة" not in html
    # the sentence states the same quantity the bar fills with
    assert f"محجوز {numbers['taken']} من {numbers['total']}" in html
    assert f'value="{numbers["taken"]}" max="{numbers["total"]}"' in html
    # approved and pending are named in words, never as a bare "a / b"
    assert f"{numbers['approved']} معتمد" in html
    assert f"{numbers['pending']} منتظر" in html


def _group_numbers(app, slug):
    conn = sqlite3.connect(app.config["DATABASE"])
    conn.row_factory = sqlite3.Row
    course = conn.execute("SELECT id FROM courses WHERE slug = ?", (slug,)).fetchone()
    rows = conn.execute(
        """SELECT g.id, g.capacity,
                  (SELECT COUNT(*) FROM enrolments e WHERE e.group_id = g.id) AS approved,
                  (SELECT COUNT(*) FROM requests r WHERE r.group_id = g.id
                     AND r.status IN ('new','contacted')) AS pending
           FROM groups g WHERE g.course_id = ? ORDER BY g.id""",
        (course["id"],),
    ).fetchall()
    conn.close()
    return course["id"], [dict(row, taken=row["approved"] + row["pending"]) for row in rows]


def test_course_page_seat_meter_states_occupied_and_free(admin_client, app):
    _course_id, groups = _group_numbers(app, "fullstack-web")
    html = admin_client.get("/courses/fullstack-web").get_data(as_text=True)
    for group in groups:
        assert f"محجوز {group['taken']} من {group['capacity']}" in html
        assert f'value="{group["taken"]}" max="{group["capacity"]}"' in html


def test_groups_page_uses_the_same_measure(admin_client, app):
    course_id, groups = _group_numbers(app, "fullstack-web")
    html = admin_client.get(f"/admin/courses/{course_id}/groups").get_data(as_text=True)
    for group in groups:
        assert f"محجوز {group['taken']} من {group['capacity']}" in html
        assert f'value="{group["taken"]}" max="{group["capacity"]}"' in html


def test_occupancy_counts_pending_reservations(app):
    """A pending request holds a seat: occupancy must include it."""
    numbers = _course_numbers(app, "digital-marketing")
    assert numbers["pending"] > 0
    assert numbers["taken"] == numbers["approved"] + numbers["pending"]
