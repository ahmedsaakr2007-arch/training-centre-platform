"""Admin and instructor dashboard.

Every route here is behind @admin_required, and every course-scoped route
re-checks that the signed-in user may touch that course (instructors see only
their own). The templates never decide access.
"""

import pathlib
import uuid
from datetime import date

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    g,
    redirect,
    render_template,
    request,
    url_for,
)

from .db import get_db, query_all, query_one
from .security import admin_required, assert_course_access, audit, course_scope
from .services import (
    EnrolError,
    approve_request,
    course_capacity,
    groups_with_seats,
    set_status,
)
from .validators import (
    LEVELS,
    MODES,
    clean_text,
    validate_mode,
    validate_name,
    validate_url,
)

bp = Blueprint("admin", __name__, url_prefix="/admin")

UPLOAD_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".txt": "text/plain",
    ".md": "text/markdown",
}


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------

def _course_or_403(course_id: int):
    course = query_one("SELECT * FROM courses WHERE id = ?", (course_id,))
    if course is None:
        abort(404)
    assert_course_access(course)
    return course


def _request_or_403(request_id: int):
    row = query_one(
        """SELECT r.*, c.title AS course_title, c.slug AS course_slug,
                  c.instructor_id, g.name AS group_name
           FROM requests r
           JOIN courses c ON c.id = r.course_id
           LEFT JOIN groups g ON g.id = r.group_id
           WHERE r.id = ?""",
        (request_id,),
    )
    if row is None:
        abort(404)
    assert_course_access(row)
    return row


def _int(value):
    text = clean_text(value, 12)
    return int(text) if text.isdigit() else None


def _cover_images():
    folder = pathlib.Path(current_app.root_path) / "static" / "img"
    if not folder.exists():
        return []
    return sorted(p.name for p in folder.glob("*.webp"))


# --------------------------------------------------------------------------
# dashboard
# --------------------------------------------------------------------------

@bp.route("/")
@admin_required()
def dashboard():
    scope_sql, scope_params = course_scope()
    courses = query_all(
        f"SELECT c.* FROM courses c WHERE {scope_sql} ORDER BY c.start_date", scope_params
    )
    cards = []
    for course in courses:
        capacity = course_capacity(course["id"])
        new_count = query_one(
            "SELECT COUNT(*) AS c FROM requests WHERE course_id = ? AND status = 'new'",
            (course["id"],),
        )["c"]
        enrolled = query_one(
            "SELECT COUNT(*) AS c FROM enrolments WHERE course_id = ?", (course["id"],)
        )["c"]
        cards.append(
            {
                "course": course,
                "capacity": capacity,
                "new_count": new_count,
                "enrolled": enrolled,
            }
        )

    notices = query_all(
        f"""SELECT r.*, c.title AS course_title
            FROM requests r JOIN courses c ON c.id = r.course_id
            WHERE r.status = 'new' AND {scope_sql}
            ORDER BY r.created_at DESC LIMIT 6""",
        scope_params,
    )
    totals = {
        "new": sum(card["new_count"] for card in cards),
        "enrolled": sum(card["enrolled"] for card in cards),
        "courses": len(cards),
        "seats": sum(card["capacity"]["total"] for card in cards),
        "left": sum(card["capacity"]["open_left"] for card in cards),
    }
    alerts = [
        card
        for card in cards
        if card["capacity"]["total"] and card["capacity"]["open_left"] <= 2
    ]
    recent = query_all(
        "SELECT * FROM audit_log ORDER BY ts DESC LIMIT 8"
        if g.admin["role"] == "admin"
        else "SELECT * FROM audit_log WHERE actor = ? ORDER BY ts DESC LIMIT 8",
        () if g.admin["role"] == "admin" else (g.admin["username"],),
    )
    return render_template(
        "admin/dashboard.html", cards=cards, notices=notices, totals=totals, alerts=alerts, recent=recent
    )


# --------------------------------------------------------------------------
# requests
# --------------------------------------------------------------------------

@bp.route("/requests")
@admin_required()
def requests_list():
    status = clean_text(request.args.get("status"), 12)
    course_id = _int(request.args.get("course"))
    q = clean_text(request.args.get("q"), 60)

    scope_sql, scope_params = course_scope()
    sql = f"""SELECT r.*, c.title AS course_title, g.name AS group_name
              FROM requests r JOIN courses c ON c.id = r.course_id
              LEFT JOIN groups g ON g.id = r.group_id
              WHERE {scope_sql}"""
    params = list(scope_params)
    if status in ("new", "contacted", "approved", "rejected"):
        sql += " AND r.status = ?"
        params.append(status)
    if course_id:
        sql += " AND r.course_id = ?"
        params.append(course_id)
    if q:
        sql += " AND (r.full_name LIKE ? OR r.phone LIKE ? OR r.reference LIKE ?)"
        params += [f"%{q}%", f"%{q}%", f"%{q}%"]
    sql += " ORDER BY r.created_at DESC LIMIT 200"

    rows = query_all(sql, tuple(params))
    courses = query_all(
        f"SELECT c.id, c.title FROM courses c WHERE {scope_sql} ORDER BY c.title", scope_params
    )
    return render_template(
        "admin/requests.html",
        requests=rows,
        courses=courses,
        status=status,
        course_id=course_id,
        q=q,
    )


@bp.route("/requests/<int:request_id>", methods=["GET", "POST"])
@admin_required()
def request_detail(request_id: int):
    row = _request_or_403(request_id)
    course = query_one("SELECT * FROM courses WHERE id = ?", (row["course_id"],))
    groups = groups_with_seats(course["id"])
    error = ""

    if request.method == "POST":
        action = clean_text(request.form.get("action"), 20)
        note = clean_text(request.form.get("admin_note"), 300)
        try:
            if action == "approve":
                group_id = _int(request.form.get("group_id"))
                if group_id is None:
                    raise EnrolError("اختار مجموعة قبل الاعتماد.")
                approve_request(row, group_id, g.admin["id"], note)
                audit("request_approved", row["reference"], f"group={group_id}")
                flash(f"تم اعتماد الطلب {row['reference']} وتسجيله في المجموعة.", "success")
            elif action in ("contacted", "rejected", "new"):
                set_status(row, action, g.admin["id"], note)
                audit(f"request_{action}", row["reference"], note)
                flash("تم تحديث حالة الطلب.", "success")
            else:
                raise EnrolError("إجراء غير معروف.")
        except EnrolError as exc:
            error = str(exc)
        else:
            return redirect(url_for("admin.request_detail", request_id=request_id))

    row = _request_or_403(request_id)
    groups = groups_with_seats(row["course_id"])
    return (
        render_template(
            "admin/request.html",
            request_row=row,
            course=course,
            groups=groups,
            error=error,
        ),
        400 if error else 200,
    )


# --------------------------------------------------------------------------
# courses
# --------------------------------------------------------------------------

def _course_form_values(form, existing=None):
    values = {
        "title": clean_text(form.get("title"), 90),
        "slug": clean_text(form.get("slug"), 60).lower(),
        "category": clean_text(form.get("category"), 40),
        "summary": clean_text(form.get("summary"), 160),
        "description": clean_text(form.get("description"), 1200),
        "mode": clean_text(form.get("mode"), 10),
        "duration_weeks": _int(form.get("duration_weeks")),
        "hours_total": _int(form.get("hours_total")),
        "fee_egp": _int(form.get("fee_egp")),
        "start_date": clean_text(form.get("start_date"), 10),
        "level": clean_text(form.get("level"), 20),
        "instructor_id": _int(form.get("instructor_id")),
        "instructor_name": clean_text(form.get("instructor_name"), 60),
        "cover_image": clean_text(form.get("cover_image"), 60),
        "is_published": 1 if form.get("is_published") == "on" else 0,
    }
    if existing:
        for key in ("title", "summary", "description", "instructor_name"):
            if not values[key]:
                values[key] = existing[key]
    return values


def _validate_course(values, course_id=None):
    errors = []
    if len(values["title"]) < 4:
        errors.append("عنوان الدورة قصير.")
    if not values["slug"].replace("-", "").isalnum():
        errors.append("الرابط المختصر لازم يكون حروف إنجليزية وأرقام وشرطات.")
    if values["mode"] not in MODES:
        errors.append("نوع الحضور غير صحيح.")
    if not values["duration_weeks"] or not (1 <= values["duration_weeks"] <= 52):
        errors.append("عدد الأسابيع لازم يكون بين 1 و 52.")
    if not values["hours_total"] or not (1 <= values["hours_total"] <= 600):
        errors.append("عدد الساعات لازم يكون بين 1 و 600.")
    if values["fee_egp"] is None or values["fee_egp"] < 0:
        errors.append("الرسوم لازم تكون رقم صحيح.")
    try:
        date.fromisoformat(values["start_date"])
    except ValueError:
        errors.append("تاريخ البدء غير صحيح.")
    if values["level"] not in LEVELS and values["level"] != "تحديد مستوى":
        errors.append("المستوى غير صحيح.")
    if values["cover_image"] not in _cover_images():
        errors.append("اختار صورة غلاف من المتاح.")
    if not values["instructor_name"]:
        errors.append("اسم المدرب مطلوب.")
    if course_id is None:
        clash = query_one("SELECT id FROM courses WHERE slug = ?", (values["slug"],))
    else:
        clash = query_one(
            "SELECT id FROM courses WHERE slug = ? AND id <> ?", (values["slug"], course_id)
        )
    if clash:
        errors.append("الرابط المختصر مستخدم في دورة تانية.")
    return errors


@bp.route("/courses")
@admin_required()
def courses_list():
    scope_sql, scope_params = course_scope()
    rows = query_all(
        f"""SELECT c.*,
              (SELECT COUNT(*) FROM requests r WHERE r.course_id = c.id AND r.status = 'new') AS new_count,
              (SELECT COUNT(*) FROM enrolments e WHERE e.course_id = c.id) AS enrolled
            FROM courses c WHERE {scope_sql} ORDER BY c.start_date""",
        scope_params,
    )
    return render_template("admin/courses.html", courses=rows)


@bp.route("/courses/new", methods=["GET", "POST"])
@admin_required("admin")
def course_new():
    instructors = query_all("SELECT id, full_name FROM admins ORDER BY full_name")
    values = {
        "mode": "onsite",
        "level": LEVELS[0],
        "is_published": 1,
        "cover_image": (_cover_images() or [""])[0],
    }
    errors = []
    if request.method == "POST":
        values = _course_form_values(request.form)
        errors = _validate_course(values)
        if not errors:
            get_db().execute(
                """INSERT INTO courses
                   (slug, title, category, summary, description, mode, duration_weeks,
                    hours_total, fee_egp, start_date, level, instructor_id,
                    instructor_name, cover_image, is_published)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    values["slug"], values["title"], values["category"], values["summary"],
                    values["description"], values["mode"], values["duration_weeks"],
                    values["hours_total"], values["fee_egp"], values["start_date"],
                    values["level"], values["instructor_id"], values["instructor_name"],
                    values["cover_image"], values["is_published"],
                ),
            )
            audit("course_created", values["slug"])
            flash("تم إنشاء الدورة.", "success")
            return redirect(url_for("admin.courses_list"))

    return (
        render_template(
            "admin/course_form.html",
            values=values,
            errors=errors,
            instructors=instructors,
            images=_cover_images(),
            course=None,
            levels=LEVELS,
            modes=MODES,
        ),
        400 if errors else 200,
    )


@bp.route("/courses/<int:course_id>", methods=["GET", "POST"])
@admin_required()
def course_edit(course_id: int):
    course = _course_or_403(course_id)
    instructors = query_all("SELECT id, full_name FROM admins ORDER BY full_name")
    values = dict(course)
    errors = []
    if request.method == "POST":
        values = _course_form_values(request.form, existing=course)
        # Ownership and publishing belong to an admin. An instructor's form does
        # not render these fields, and a hand-made POST that carries them is
        # refused here rather than silently ignored.
        if g.admin["role"] != "admin":
            if "instructor_id" in request.form and _int(request.form.get("instructor_id")) != course["instructor_id"]:
                abort(403)
            if "is_published" in request.form and (
                1 if request.form.get("is_published") == "on" else 0
            ) != course["is_published"]:
                abort(403)
            values["instructor_id"] = course["instructor_id"]
            values["is_published"] = course["is_published"]
        errors = _validate_course(values, course_id=course_id)
        if not errors:
            get_db().execute(
                """UPDATE courses SET slug = ?, title = ?, category = ?, summary = ?,
                   description = ?, mode = ?, duration_weeks = ?, hours_total = ?,
                   fee_egp = ?, start_date = ?, level = ?, instructor_id = ?,
                   instructor_name = ?, cover_image = ?, is_published = ?
                   WHERE id = ?""",
                (
                    values["slug"], values["title"], values["category"], values["summary"],
                    values["description"], values["mode"], values["duration_weeks"],
                    values["hours_total"], values["fee_egp"], values["start_date"],
                    values["level"], values["instructor_id"], values["instructor_name"],
                    values["cover_image"], values["is_published"], course_id,
                ),
            )
            audit("course_updated", values["slug"])
            flash("تم حفظ التعديلات.", "success")
            return redirect(url_for("admin.course_edit", course_id=course_id))

    modules = query_all(
        "SELECT * FROM modules WHERE course_id = ? ORDER BY position", (course_id,)
    )
    return (
        render_template(
            "admin/course_form.html",
            values=values,
            errors=errors,
            instructors=instructors,
            images=_cover_images(),
            course=course,
            modules=modules,
            levels=LEVELS,
            modes=MODES,
        ),
        400 if errors else 200,
    )


@bp.route("/courses/<int:course_id>/modules", methods=["POST"])
@admin_required()
def module_add(course_id: int):
    course = _course_or_403(course_id)
    title = clean_text(request.form.get("title"), 80)
    topics = clean_text(request.form.get("topics"), 300)
    hours = _int(request.form.get("hours")) or 4
    if len(title) < 3:
        flash("عنوان الوحدة قصير.", "error")
        return redirect(url_for("admin.course_edit", course_id=course_id))
    position = query_one(
        "SELECT COALESCE(MAX(position), 0) + 1 AS p FROM modules WHERE course_id = ?",
        (course_id,),
    )["p"]
    get_db().execute(
        "INSERT INTO modules (course_id, position, title, hours, topics) VALUES (?, ?, ?, ?, ?)",
        (course_id, position, title, min(hours, 120), topics),
    )
    audit("module_added", course["slug"], title)
    flash("تمت إضافة الوحدة.", "success")
    return redirect(url_for("admin.course_edit", course_id=course_id))


@bp.route("/courses/<int:course_id>/modules/<int:module_id>/delete", methods=["POST"])
@admin_required()
def module_delete(course_id: int, module_id: int):
    course = _course_or_403(course_id)
    get_db().execute(
        "DELETE FROM modules WHERE id = ? AND course_id = ?", (module_id, course_id)
    )
    audit("module_deleted", course["slug"], str(module_id))
    flash("تم حذف الوحدة.", "info")
    return redirect(url_for("admin.course_edit", course_id=course_id))


# --------------------------------------------------------------------------
# groups
# --------------------------------------------------------------------------

@bp.route("/courses/<int:course_id>/groups", methods=["GET", "POST"])
@admin_required()
def groups(course_id: int):
    course = _course_or_403(course_id)
    error = ""
    if request.method == "POST":
        name = clean_text(request.form.get("name"), 40)
        mode, mode_err = validate_mode(request.form.get("mode"))
        schedule_text = clean_text(request.form.get("schedule_text"), 80)
        capacity = _int(request.form.get("capacity")) or 0
        instructor_name = clean_text(request.form.get("instructor_name"), 60) or course["instructor_name"]
        if len(name) < 2:
            error = "اسم المجموعة قصير."
        elif mode_err:
            error = mode_err
        elif not schedule_text:
            error = "اكتب مواعيد المجموعة."
        elif not (1 <= capacity <= 60):
            error = "السعة لازم تكون بين 1 و 60."
        else:
            get_db().execute(
                """INSERT INTO groups (course_id, name, mode, schedule_text, capacity,
                   is_open, instructor_name) VALUES (?, ?, ?, ?, ?, 1, ?)""",
                (course_id, name, mode, schedule_text, capacity, instructor_name),
            )
            audit("group_created", course["slug"], f"{name} ({capacity})")
            flash("تمت إضافة المجموعة.", "success")
            return redirect(url_for("admin.groups", course_id=course_id))

    return (
        render_template(
            "admin/groups.html",
            course=course,
            groups=groups_with_seats(course_id),
            error=error,
            modes=MODES,
        ),
        400 if error else 200,
    )


@bp.route("/courses/<int:course_id>/groups/<int:group_id>/toggle", methods=["POST"])
@admin_required()
def group_toggle(course_id: int, group_id: int):
    course = _course_or_403(course_id)
    row = query_one(
        "SELECT * FROM groups WHERE id = ? AND course_id = ?", (group_id, course_id)
    )
    if row is None:
        abort(404)
    new_value = 0 if row["is_open"] else 1
    get_db().execute("UPDATE groups SET is_open = ? WHERE id = ?", (new_value, group_id))
    audit("group_toggled", course["slug"], f"{row['name']} -> {new_value}")
    flash("تم تحديث حالة المجموعة.", "info")
    return redirect(url_for("admin.groups", course_id=course_id))


# --------------------------------------------------------------------------
# enrolments
# --------------------------------------------------------------------------

@bp.route("/courses/<int:course_id>/enrolments")
@admin_required()
def enrolments(course_id: int):
    course = _course_or_403(course_id)
    rows = query_all(
        """SELECT r.reference, r.full_name, r.phone, r.email, r.placement_level,
                  g.name AS group_name, r.created_at, e.created_at AS enrolled_at
           FROM enrolments e
           JOIN requests r ON r.id = e.request_id
           JOIN groups g ON g.id = e.group_id
           WHERE e.course_id = ?
           ORDER BY e.created_at""",
        (course_id,),
    )
    return render_template(
        "admin/enrolments.html",
        course=course,
        rows=rows,
        capacity=course_capacity(course_id),
    )


# --------------------------------------------------------------------------
# materials
# --------------------------------------------------------------------------

def _sniff(ext: str, data: bytes) -> bool:
    if ext == ".pdf":
        return data[:5] == b"%PDF-"
    if ext in (".docx", ".pptx"):
        return data[:2] == b"PK"
    try:
        data.decode("utf-8")
        return True
    except UnicodeDecodeError:
        return False


@bp.route("/courses/<int:course_id>/materials", methods=["GET", "POST"])
@admin_required()
def materials(course_id: int):
    course = _course_or_403(course_id)
    if g.get("demo") and request.method == "POST":
        flash("رفع الملفات مقفول في النسخة التجريبية.", "warning")
        return redirect(url_for("admin.materials", course_id=course_id))
    error = ""
    if request.method == "POST":
        action = clean_text(request.form.get("action"), 12)
        if action == "link":
            title = clean_text(request.form.get("title"), 90)
            url, url_err = validate_url(request.form.get("url"))
            if len(title) < 3:
                error = "عنوان الرابط قصير."
            elif url_err:
                error = url_err
            else:
                get_db().execute(
                    """INSERT INTO materials (course_id, kind, title, url, created_by)
                       VALUES (?, 'link', ?, ?, ?)""",
                    (course_id, title, url, g.admin["id"]),
                )
                audit("material_link_added", course["slug"], title)
                flash("تمت إضافة الرابط.", "success")
                return redirect(url_for("admin.materials", course_id=course_id))
        elif action == "file":
            title = clean_text(request.form.get("title"), 90)
            upload = request.files.get("file")
            if len(title) < 3:
                error = "عنوان الملخص قصير."
            elif upload is None or not upload.filename:
                error = "اختار ملف."
            else:
                ext = pathlib.Path(upload.filename).suffix.lower()
                data = upload.read(current_app.config["MAX_UPLOAD_BYTES"] + 1)
                if ext not in UPLOAD_TYPES:
                    error = "نوع الملف غير مسموح. المسموح: PDF أو DOCX أو PPTX أو TXT."
                elif len(data) > current_app.config["MAX_UPLOAD_BYTES"]:
                    error = "الملف أكبر من 5 ميجابايت."
                elif not _sniff(ext, data):
                    error = "الملف مش مطابق لنوعه أو تالف."
                else:
                    stored = f"{uuid.uuid4().hex}{ext}"
                    (pathlib.Path(current_app.config["UPLOAD_DIR"]) / stored).write_bytes(data)
                    get_db().execute(
                        """INSERT INTO materials
                           (course_id, kind, title, file_name, stored_name, mime_type,
                            byte_size, created_by)
                           VALUES (?, 'file', ?, ?, ?, ?, ?, ?)""",
                        (
                            course_id, title, pathlib.Path(upload.filename).name[:120],
                            stored, UPLOAD_TYPES[ext], len(data), g.admin["id"],
                        ),
                    )
                    audit("material_file_added", course["slug"], title)
                    flash("تم رفع الملخص.", "success")
                    return redirect(url_for("admin.materials", course_id=course_id))
        else:
            error = "إجراء غير معروف."

    rows = query_all(
        "SELECT * FROM materials WHERE course_id = ? ORDER BY created_at DESC", (course_id,)
    )
    return (
        render_template("admin/materials.html", course=course, materials=rows, error=error),
        400 if error else 200,
    )


@bp.route("/courses/<int:course_id>/materials/<int:material_id>/delete", methods=["POST"])
@admin_required()
def material_delete(course_id: int, material_id: int):
    course = _course_or_403(course_id)
    if g.get("demo"):
        flash("حذف الملفات مقفول في النسخة التجريبية.", "warning")
        return redirect(url_for("admin.materials", course_id=course_id))
    row = query_one(
        "SELECT * FROM materials WHERE id = ? AND course_id = ?", (material_id, course_id)
    )
    if row is None:
        abort(404)
    if row["kind"] == "file" and row["stored_name"]:
        target = pathlib.Path(current_app.config["UPLOAD_DIR"]) / row["stored_name"]
        if target.exists() and target.parent == pathlib.Path(current_app.config["UPLOAD_DIR"]):
            target.unlink()
    get_db().execute("DELETE FROM materials WHERE id = ?", (material_id,))
    audit("material_deleted", course["slug"], row["title"])
    flash("تم الحذف.", "info")
    return redirect(url_for("admin.materials", course_id=course_id))


# --------------------------------------------------------------------------
# audit
# --------------------------------------------------------------------------

@bp.route("/audit")
@admin_required("admin")
def audit_log():
    rows = query_all("SELECT * FROM audit_log ORDER BY ts DESC LIMIT 150")
    return render_template("admin/audit.html", rows=rows)
