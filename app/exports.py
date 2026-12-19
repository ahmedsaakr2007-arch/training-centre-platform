"""CSV export of a course's enrolment list."""

import csv
import io

from flask import Blueprint, Response, abort, current_app

from .db import query_all, query_one
from .security import admin_required, audit, assert_course_access

bp = Blueprint("exports", __name__, url_prefix="/admin")

HEADERS = (
    "كود الطلب",
    "الاسم",
    "الموبايل",
    "البريد",
    "المستوى",
    "المجموعة",
    "نوع الحضور",
    "الحالة",
    "تاريخ التسجيل",
)


def _mask(phone: str) -> str:
    """Demo build: the export carries masked numbers, like every other list."""
    if not phone:
        return ""
    if not current_app.config.get("MASK_PHONES", True):
        return phone
    return f"{phone[:3]}****{phone[-4:]}" if len(phone) > 7 else "*" * len(phone)


@bp.route("/courses/<int:course_id>/enrolments.csv")
@admin_required()
def enrolments_csv(course_id: int):
    course = query_one("SELECT * FROM courses WHERE id = ?", (course_id,))
    if course is None:
        abort(404)
    assert_course_access(course)

    rows = query_all(
        """SELECT r.reference, r.full_name, r.phone, r.email, r.placement_level,
                  g.name AS group_name, g.mode AS group_mode, r.status, r.created_at
           FROM enrolments e
           JOIN requests r ON r.id = e.request_id
           JOIN groups g ON g.id = e.group_id
           WHERE e.course_id = ?
           ORDER BY e.created_at""",
        (course_id,),
    )

    buffer = io.StringIO()
    buffer.write("\ufeff")  # BOM so Excel opens Arabic correctly
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(HEADERS)
    for row in rows:
        writer.writerow(
            [
                row["reference"],
                row["full_name"],
                _mask(row["phone"]),
                row["email"] or "",
                row["placement_level"],
                row["group_name"],
                {"online": "أونلاين", "onsite": "حضوري", "hybrid": "هجين"}.get(
                    row["group_mode"], row["group_mode"]
                ),
                {"approved": "معتمد", "new": "جديد", "contacted": "تم التواصل", "rejected": "مرفوض"}.get(
                    row["status"], row["status"]
                ),
                row["created_at"],
            ]
        )

    audit("export_enrolments", course["slug"], f"rows={len(rows)}")
    filename = f"enrolments-{course['slug']}-{course['id']}.csv"
    return Response(
        buffer.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )
