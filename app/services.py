"""Seat arithmetic and the two writes that depend on it.

Group capacity is a server-side fact. A pending request holds a provisional
seat, an approved request holds a confirmed one, and both are counted in the
same transaction that writes the row - so two students cannot take the last
seat at the same time.
"""

import secrets

from .db import get_db
from .validators import LEVELS, MODES


class EnrolError(Exception):
    """A business rule rejected the write."""


def reference_code() -> str:
    alphabet = "ACDEFGHJKLMNPQRTUVWXY3456789"
    body = "".join(secrets.choice(alphabet) for _ in range(6))
    return f"MR-{body}"


def group_usage(db, group_id: int) -> tuple:
    approved = db.execute(
        "SELECT COUNT(*) AS c FROM enrolments WHERE group_id = ?", (group_id,)
    ).fetchone()["c"]
    pending = db.execute(
        "SELECT COUNT(*) AS c FROM requests WHERE group_id = ? AND status IN ('new','contacted')",
        (group_id,),
    ).fetchone()["c"]
    return approved, pending


def groups_with_seats(course_id: int) -> list:
    db = get_db()
    rows = db.execute(
        "SELECT * FROM groups WHERE course_id = ? ORDER BY id", (course_id,)
    ).fetchall()
    result = []
    for row in rows:
        approved, pending = group_usage(db, row["id"])
        taken = approved + pending
        result.append(
            {
                "row": row,
                "approved": approved,
                "pending": pending,
                "taken": taken,
                "left": max(0, row["capacity"] - taken),
                "full": taken >= row["capacity"],
            }
        )
    return result


def course_capacity(course_id: int) -> dict:
    groups = groups_with_seats(course_id)
    total = sum(g["row"]["capacity"] for g in groups)
    taken = sum(g["taken"] for g in groups)
    open_left = sum(g["left"] for g in groups if g["row"]["is_open"])
    return {
        "groups": groups,
        "total": total,
        "taken": taken,
        "open_left": open_left,
        "full": open_left <= 0,
    }


def create_request(course, form_data, ip_hash: str) -> str:
    """Insert an enrolment request, enforcing the group rules in one transaction."""
    db = get_db()
    db.execute("BEGIN IMMEDIATE")
    try:
        group_id = form_data.get("group_id") or None
        if group_id is not None:
            group = db.execute(
                "SELECT * FROM groups WHERE id = ?", (group_id,)
            ).fetchone()
            if group is None or group["course_id"] != course["id"]:
                raise EnrolError("المجموعة المختارة لا تتبع هذه الدورة.")
            if not group["is_open"]:
                raise EnrolError("المجموعة المختارة مقفولة حاليًا، اختار مجموعة تانية.")
            approved, pending = group_usage(db, group_id)
            if approved + pending >= group["capacity"]:
                raise EnrolError("المجموعة المختارة اكتملت. اختار مجموعة تانية أو خلّينا نرشّح لك.")

        duplicate = db.execute(
            "SELECT id FROM requests WHERE course_id = ? AND phone = ? "
            "AND status IN ('new','contacted','approved')",
            (course["id"], form_data["phone"]),
        ).fetchone()
        if duplicate is not None:
            raise EnrolError("فيه طلب مسجّل بالفعل بنفس الرقم على الدورة دي.")

        reference = reference_code()
        while db.execute(
            "SELECT 1 FROM requests WHERE reference = ?", (reference,)
        ).fetchone():
            reference = reference_code()

        db.execute(
            """INSERT INTO requests
               (course_id, group_id, full_name, phone, email, level_choice,
                placement_score, placement_level, preferred_mode, notes, status,
                reference, ip_hash, account_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'new', ?, ?, ?)""",
            (
                course["id"],
                group_id,
                form_data["full_name"],
                form_data["phone"],
                form_data["email"] or None,
                form_data["level_choice"],
                form_data["placement_score"],
                form_data["placement_level"],
                form_data["preferred_mode"],
                form_data["notes"] or None,
                reference,
                ip_hash,
                form_data.get("account_id"),
            ),
        )
        db.execute("COMMIT")
        return reference
    except Exception:
        db.execute("ROLLBACK")
        raise


def release_seat(db, request_id: int) -> None:
    """Remove the enrolment row that holds the seat. Caller owns the transaction."""
    db.execute("DELETE FROM enrolments WHERE request_id = ?", (request_id,))


def approve_request(request_row, group_id: int, admin_id: int, note: str) -> None:
    """Assign a group and create the enrolment atomically."""
    db = get_db()
    db.execute("BEGIN IMMEDIATE")
    try:
        if request_row["status"] == "approved":
            raise EnrolError("الطلب معتمد بالفعل.")
        existing = db.execute(
            "SELECT id FROM enrolments WHERE request_id = ?", (request_row["id"],)
        ).fetchone()
        if existing is not None:
            raise EnrolError("فيه تسجيل قائم للطلب. حدّث الحالة الأول.")
        if request_row["status"] == "rejected":
            raise EnrolError("الطلب مرفوض. غيّر حالته الأول لو محتاج تعتمده.")

        group = db.execute("SELECT * FROM groups WHERE id = ?", (group_id,)).fetchone()
        if group is None or group["course_id"] != request_row["course_id"]:
            raise EnrolError("المجموعة لا تتبع دورة الطلب.")
        if not group["is_open"]:
            raise EnrolError("المجموعة مقفولة. افتحها أو اختار مجموعة تانية.")

        approved, pending = group_usage(db, group_id)
        # This request is one of the pending ones, so it does not need a second seat.
        others = approved + max(0, pending - (1 if request_row["group_id"] == group_id else 0))
        if others >= group["capacity"]:
            raise EnrolError("المجموعة اكتملت. اختار مجموعة تانية.")

        db.execute(
            """UPDATE requests
               SET status = 'approved', group_id = ?, reviewed_at = datetime('now'),
                   reviewed_by = ?, admin_note = ?
               WHERE id = ?""",
            (group_id, admin_id, note or None, request_row["id"]),
        )
        db.execute(
            """INSERT INTO enrolments (request_id, course_id, group_id, created_by)
               VALUES (?, ?, ?, ?)""",
            (request_row["id"], request_row["course_id"], group_id, admin_id),
        )
        db.execute("COMMIT")
    except Exception:
        db.execute("ROLLBACK")
        raise


def set_status(request_row, status: str, admin_id: int, note: str) -> None:
    """Change a request's status and release its seat in one transaction.

    Leaving "approved" must drop the enrolment row: otherwise the same request
    counts once as an enrolment and again as a pending request, and the next
    approval fails on a unique constraint or over-counts occupancy.
    """
    if status not in ("new", "contacted", "rejected"):
        raise EnrolError("حالة غير معروفة.")
    db = get_db()
    db.execute("BEGIN IMMEDIATE")
    try:
        release_seat(db, request_row["id"])
        db.execute(
            """UPDATE requests
               SET status = ?, reviewed_at = datetime('now'), reviewed_by = ?, admin_note = ?
               WHERE id = ?""",
            (status, admin_id, note or None, request_row["id"]),
        )
        db.execute("COMMIT")
    except Exception:
        db.execute("ROLLBACK")
        raise


def validate_level(value: str) -> str:
    return value if value in LEVELS else LEVELS[0]


def mode_label(mode: str) -> str:
    return MODES.get(mode, mode)
