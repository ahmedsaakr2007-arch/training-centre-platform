"""Public site: catalogue, course pages, enrolment, student lookup."""

import pathlib
import re
import time

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)

from .db import query_all, query_one
from .security import client_ip, hash_ip, rate_limit, student_session_valid
from .services import (
    EnrolError,
    course_capacity,
    create_request,
    groups_with_seats,
    reference_code,
)
from .student_accounts import current_account
from .validators import (
    LEVELS,
    MODES,
    PLACEMENT_QUESTIONS,
    clean_text,
    placement_score,
    validate_email,
    validate_mode,
    validate_lookup_phone,
    validate_name,
    validate_notes,
    validate_phone,
)

bp = Blueprint("public", __name__)


@bp.route("/credits")
def credits():
    from .credits import FONTS, ICONS, PHOTOS

    return render_template("credits.html", photos=PHOTOS, fonts=FONTS, icons=ICONS)


@bp.route("/privacy")
def privacy():
    return render_template("privacy.html")


@bp.route("/terms")
def terms():
    return render_template("terms.html")


@bp.route("/search/suggest")
def search_suggest():
    """Live suggestions for the header field: course titles only, capped and plain text."""
    from .db import query_all

    term = clean_text(request.args.get("q", ""), 60)
    if len(term) < 2:
        return jsonify({"items": []})
    rows = query_all(
        """SELECT title, slug FROM courses
           WHERE is_published = 1 AND (title LIKE ? OR summary LIKE ? OR category LIKE ?)
           ORDER BY title LIMIT 6""",
        (f"%{term}%", f"%{term}%", f"%{term}%"),
    )
    return jsonify({"items": [{"title": r["title"], "url": url_for("public.course_detail", slug=r["slug"])} for r in rows]})


@bp.route("/healthz")
def healthz():
    return "ok", 200


@bp.route("/")
def index():
    courses = query_all(
        "SELECT * FROM courses WHERE is_published = 1 ORDER BY start_date LIMIT 3"
    )
    stats = query_one(
        """SELECT
             (SELECT COUNT(*) FROM courses WHERE is_published = 1) AS courses,
             (SELECT COUNT(DISTINCT category) FROM courses WHERE is_published = 1) AS tracks,
             (SELECT COUNT(*) FROM groups WHERE is_open = 1) AS groups,
             (SELECT COUNT(DISTINCT instructor_name) FROM courses WHERE is_published = 1) AS instructors,
             (SELECT COALESCE(SUM(capacity), 0) FROM groups WHERE is_open = 1) AS seats"""
    )
    return render_template("home.html", courses=courses, stats=stats)


def _categories():
    rows = query_all(
        "SELECT DISTINCT category FROM courses WHERE is_published = 1 ORDER BY category"
    )
    return [row["category"] for row in rows]


@bp.route("/courses")
def courses():
    q = clean_text(request.args.get("q"), 60)
    category = clean_text(request.args.get("category"), 40)
    mode = clean_text(request.args.get("mode"), 10)

    sql = "SELECT * FROM courses WHERE is_published = 1"
    params: list = []
    if q:
        sql += " AND (title LIKE ? OR summary LIKE ? OR category LIKE ?)"
        params += [f"%{q}%", f"%{q}%", f"%{q}%"]
    if category in _categories():
        sql += " AND category = ?"
        params.append(category)
    if mode in MODES:
        sql += " AND mode = ?"
        params.append(mode)
    sql += " ORDER BY start_date"

    rows = query_all(sql, tuple(params))
    return render_template(
        "courses.html",
        courses=rows,
        categories=_categories(),
        q=q,
        category=category,
        mode=mode,
        total=len(rows),
    )


def _published_course(slug: str):
    course = query_one(
        "SELECT * FROM courses WHERE slug = ? AND is_published = 1", (slug,)
    )
    if course is None:
        abort(404)
    return course


@bp.route("/courses/<slug>")
def course_detail(slug):
    course = _published_course(slug)
    modules = query_all(
        "SELECT * FROM modules WHERE course_id = ? ORDER BY position", (course["id"],)
    )
    capacity = course_capacity(course["id"])
    material_count = query_one(
        "SELECT COUNT(*) AS c FROM materials WHERE course_id = ? AND is_visible = 1",
        (course["id"],),
    )["c"]
    return render_template(
        "course.html",
        course=course,
        modules=modules,
        capacity=capacity,
        material_count=material_count,
    )


@bp.route("/courses/<slug>/enrol", methods=["GET", "POST"])
def enrol(slug):
    course = _published_course(slug)
    capacity = course_capacity(course["id"])
    form = {}

    if request.method == "POST":
        ip = client_ip()
        if not rate_limit(
            f"enrol:{ip}",
            current_app.config["ENROL_RATE_LIMIT"],
            current_app.config["ENROL_RATE_WINDOW"],
        ):
            flash("بعتّ طلبات كتير في وقت قصير. استنى شوية وحاول تاني.", "error")
            return redirect(url_for("public.enrol", slug=slug))

        errors = {}
        full_name, err = validate_name(request.form.get("full_name"))
        if err:
            errors["full_name"] = err
        phone, err = validate_phone(request.form.get("phone"))
        if err:
            errors["phone"] = err
        email, err = validate_email(request.form.get("email"))
        if err:
            errors["email"] = err
        preferred_mode, err = validate_mode(request.form.get("preferred_mode"))
        if err:
            errors["preferred_mode"] = err
        notes, err = validate_notes(request.form.get("notes"))
        if err:
            errors["notes"] = err

        level_choice = clean_text(request.form.get("level_choice"), 20)
        if level_choice not in LEVELS:
            errors["level_choice"] = "اختار المستوى اللي تحسه فيك."

        score, level, err = placement_score(request.form)
        if err:
            errors["placement"] = err

        group_raw = clean_text(request.form.get("group_id"), 10)
        group_id = int(group_raw) if group_raw.isdigit() else None
        if group_id is not None:
            match = [g for g in capacity["groups"] if g["row"]["id"] == group_id]
            if not match:
                errors["group_id"] = "المجموعة المختارة مش موجودة في الدورة دي."
            elif match[0]["full"] or not match[0]["row"]["is_open"]:
                errors["group_id"] = "المجموعة دي اكتملت أو مقفولة. اختار مجموعة تانية."

        if request.form.get("consent") != "on":
            errors["consent"] = "لازم توافق على استخدام البيانات عشان نراجع طلبك."

        form = {
            "full_name": full_name or clean_text(request.form.get("full_name"), 80),
            "phone": phone or clean_text(request.form.get("phone"), 20),
            "email": email or clean_text(request.form.get("email"), 120),
            "notes": notes,
            "preferred_mode": preferred_mode,
            "level_choice": level_choice,
            "group_id": group_id,
        }

        if not errors:
            account = current_account()
            try:
                reference = create_request(
                    course,
                    {
                        "group_id": group_id,
                        "full_name": full_name,
                        "phone": phone,
                        "email": email,
                        "level_choice": level_choice,
                        "placement_score": score,
                        "placement_level": level,
                        "preferred_mode": preferred_mode,
                        "notes": notes,
                        "account_id": account["id"] if account else None,
                    },
                    hash_ip(client_ip()),
                )
            except EnrolError as exc:
                # The seat went while the visitor was filling the form.
                errors["group_id"] = str(exc)
            else:
                # A short-lived receipt for the browser that submitted it; the
                # request itself lives in the database, so the reference can be
                # tracked later from any device with the phone number.
                session["receipt_reference"] = reference
                session["receipt_at"] = time.time()
                session["receipt_data"] = {
                    "reference": reference,
                    "course_title": course["title"],
                    "full_name": full_name,
                    "placement_level": level,
                    "placement_score": score,
                    "group_name": next(
                        (g["row"]["name"] for g in capacity["groups"] if g["row"]["id"] == group_id),
                        None,
                    ),
                    "status": "new",
                }
                return redirect(url_for("public.enrol_done", reference=reference))

        return (
            render_template(
                "enrol.html",
                course=course,
                capacity=capacity,
                form=form,
                errors=errors,
                questions=PLACEMENT_QUESTIONS,
                levels=LEVELS,
                modes=MODES,
            ),
            400,
        )

    return render_template(
        "enrol.html",
        course=course,
        capacity=capacity,
        form=form,
        errors={},
        questions=PLACEMENT_QUESTIONS,
        levels=LEVELS,
        modes=MODES,
    )


RECEIPT_TTL = 30 * 60


@bp.route("/enrol/done/<reference>")
def enrol_done(reference):
    """A public receipt, and nothing personal.

    The reference is unguessable, but a link can be shared, forwarded or
    screenshotted, so the unauthenticated view carries only the reference and the
    course. Details appear only for the session that created the request (a
    short-lived receipt) or through the reference-plus-phone lookup.
    """
    ref = clean_text(reference, 20).upper()
    row = query_one(
        """SELECT r.*, c.title AS course_title, c.slug, g.name AS group_name
           FROM requests r JOIN courses c ON c.id = r.course_id
           LEFT JOIN groups g ON g.id = r.group_id
           WHERE r.reference = ?""",
        (ref,),
    )
    receipt_fresh = (
        session.get("receipt_reference") == ref
        and (time.time() - session.get("receipt_at", 0)) < RECEIPT_TTL
    )
    if row is None:
        # A demo submission: nothing was stored, so the only copy is the receipt in
        # the session that submitted it. Any other browser gets a plain 404.
        data = session.get("receipt_data") or {}
        if not receipt_fresh or data.get("reference") != ref:
            abort(404)
        return render_template(
            "enrol_done.html",
            reference=ref,
            course_title=data["course_title"],
            request_row=data,
            detailed=True,
        )

    return render_template(
        "enrol_done.html",
        reference=row["reference"],
        course_title=row["course_title"],
        request_row=row,
        detailed=receipt_fresh,
    )


# --------------------------------------------------------------------------
# Student side: look up a request and see the group and shared materials
# --------------------------------------------------------------------------

REFERENCE_RE = re.compile(r"^MR-[0-9A-Z]{6}$")


@bp.route("/student", methods=["GET", "POST"])
def student_lookup():
    error = ""
    status = 200
    if request.method == "POST":
        reference = clean_text(request.form.get("reference"), 20).upper()
        phone, err = validate_lookup_phone(request.form.get("phone"))
        ip = client_ip()
        if not rate_limit(
            f"lookup:{ip}",
            current_app.config["LOOKUP_RATE_LIMIT"],
            current_app.config["LOOKUP_RATE_WINDOW"],
        ):
            status = 429
            error = "محاولات كتير. استنى ربع ساعة وحاول تاني."
        elif err or not REFERENCE_RE.match(reference):
            status = 400
            error = "رقم الطلب أو رقم الموبايل غير صحيح."
        else:
            row = query_one(
                "SELECT id FROM requests WHERE reference = ? AND phone = ?",
                (reference, phone),
            )
            if row is None:
                status = 404
                error = "مفيش طلب مطابق للبيانات دي."
            else:
                session["student_request_id"] = row["id"]
                session["student_ref"] = reference
                session["student_at"] = time.time()
                return redirect(url_for("public.student_home"))
    return render_template("student_lookup.html", error=error), status


@bp.route("/student/home")
def student_home():
    if not student_session_valid():
        session.pop("student_request_id", None)
        return redirect(url_for("public.student_lookup"))

    row = query_one(
        """SELECT r.*, c.title AS course_title, c.slug, c.start_date, c.mode,
                  g.name AS group_name, g.schedule_text, g.mode AS group_mode
           FROM requests r JOIN courses c ON c.id = r.course_id
           LEFT JOIN groups g ON g.id = r.group_id
           WHERE r.id = ?""",
        (session["student_request_id"],),
    )
    if row is None:
        session.clear()
        return redirect(url_for("public.student_lookup"))

    materials = []
    if row["status"] == "approved":
        materials = query_all(
            "SELECT * FROM materials WHERE course_id = ? AND is_visible = 1 ORDER BY created_at DESC",
            (row["course_id"],),
        )
    return render_template("student_home.html", request_row=row, materials=materials)


@bp.route("/student/materials/<int:material_id>")
def student_material(material_id):
    if not student_session_valid():
        return redirect(url_for("public.student_lookup"))
    row = query_one(
        """SELECT r.status, r.course_id, m.*
           FROM requests r, materials m
           WHERE r.id = ? AND m.id = ? AND m.course_id = r.course_id AND m.is_visible = 1""",
        (session["student_request_id"], material_id),
    )
    if row is None or row["status"] != "approved":
        abort(404)
    if row["kind"] != "file":
        abort(404)
    from .demo import upload_dir as demo_upload_dir
    upload_dir = pathlib.Path(demo_upload_dir())
    return send_from_directory(
        upload_dir, row["stored_name"], as_attachment=True, download_name=row["file_name"]
    )


@bp.route("/student/logout", methods=["POST"])
def student_logout():
    session.pop("student_request_id", None)
    session.pop("student_ref", None)
    session.pop("student_at", None)
    session.pop("receipt_reference", None)
    session.pop("receipt_at", None)
    return redirect(url_for("public.index"))
