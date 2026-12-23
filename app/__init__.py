"""Application factory, template filters and error pages."""

import mimetypes
import os
import re
import pathlib
from datetime import date, datetime

from flask import Flask, g, render_template, request, session
from werkzeug.middleware.proxy_fix import ProxyFix

from . import db
from .config import load_config
from .security import init_security

AR_MONTHS = (
    "يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو",
    "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر",
)


def create_app(overrides: dict | None = None) -> Flask:
    app = Flask(__name__)
    config = load_config()
    if overrides:
        config.update(overrides)
    app.config.update(config)

    os.makedirs(app.config["UPLOAD_DIR"], exist_ok=True)
    os.makedirs(pathlib.Path(app.config["DATABASE"]).parent, exist_ok=True)

    # Some hosts ship without these in their mime table; be explicit.
    mimetypes.add_type("image/webp", ".webp")
    mimetypes.add_type("font/ttf", ".ttf")

    if app.config.get("TRUST_PROXY"):
        hops = max(1, int(app.config.get("PROXY_HOPS", 1)))
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=hops, x_proto=hops, x_host=hops)

    db.init_app(app)
    from . import demo
    app.before_request(demo.load)
    init_security(app)

    from .admin import bp as admin_bp
    from .demo import bp as demo_bp
    from .auth import bp as auth_bp
    from .exports import bp as export_bp
    from .public import bp as public_bp
    from .student_accounts import bp as account_bp

    app.register_blueprint(public_bp)
    app.register_blueprint(demo_bp)
    app.register_blueprint(account_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(export_bp)

    _register_filters(app)
    _register_errors(app)
    _register_context(app)

    with app.app_context():
        db.init_db(app.config["DATABASE"])

    return app


def _parse_date(value):
    if not value:
        return None
    if isinstance(value, (date, datetime)):
        return value if isinstance(value, date) else value.date()
    text = str(value)[:10]
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        return None


def _is_role_label(name: str | None) -> bool:
    """Seed instructors are roles ("مدربة 1"), not people. Never show one as a name."""
    return bool(name) and re.fullmatch(r"\s*(مدرب|مدربة|مدرس|مدرسة)\s*\d+\s*", name) is not None


def _register_context(app: Flask) -> None:
    app.jinja_env.globals["is_role_label"] = _is_role_label

    @app.context_processor
    def inject_demo():
        return {"demo_active": bool(session.get("demo"))}

    @app.context_processor
    def inject_globals():
        count = 0
        admin = g.get("admin")
        if admin is not None:
            try:
                if admin["role"] == "admin":
                    row = db.query_one("SELECT COUNT(*) AS c FROM requests WHERE status = 'new'")
                else:
                    row = db.query_one(
                        """SELECT COUNT(*) AS c FROM requests r
                           JOIN courses c ON c.id = r.course_id
                           WHERE r.status = 'new' AND c.instructor_id = ?""",
                        (admin["id"],),
                    )
                count = row["c"] if row else 0
            except Exception:  # pragma: no cover - a badge must never break a page
                count = 0
        from .student_accounts import current_account

        return {"admin_new_count": count, "student_account": current_account()}


def _register_filters(app: Flask) -> None:
    @app.template_filter("money")
    def money(value):
        try:
            return f"{int(value):,}".replace(",", ",")
        except (TypeError, ValueError):
            return "0"

    @app.template_filter("mask_phone")
    def mask_phone(value):
        """Mask a phone number and isolate it as LTR text.

        The asterisks are bidi-neutral, so without the isolate characters an RTL
        paragraph renders 019****0001 as 0001****019. U+2066/U+2069 keep the run
        together in any direction.
        """
        if not value:
            return ""
        text = str(value)
        if app.config.get("MASK_PHONES", True):
            text = "*" * len(text) if len(text) <= 7 else f"{text[:3]}****{text[-4:]}"
        return "\u2066" + text + "\u2069"

    @app.template_filter("date_ar")
    def date_ar(value):
        parsed = _parse_date(value)
        if not parsed:
            return ""
        return f"{parsed.day} {AR_MONTHS[parsed.month - 1]} {parsed.year}"

    @app.template_filter("datetime_ar")
    def datetime_ar(value):
        if not value:
            return ""
        try:
            parsed = datetime.fromisoformat(str(value))
        except ValueError:
            return ""
        return f"{parsed.day} {AR_MONTHS[parsed.month - 1]} {parsed.year} - {parsed.strftime('%H:%M')}"

    @app.template_filter("since")
    def since(value):
        if not value:
            return ""
        try:
            parsed = datetime.fromisoformat(str(value))
        except ValueError:
            return ""
        delta = datetime.utcnow() - parsed
        minutes = int(delta.total_seconds() // 60)
        if minutes < 1:
            return "الآن"
        if minutes < 60:
            return f"منذ {minutes} دقيقة"
        hours = minutes // 60
        if hours < 24:
            return f"منذ {hours} ساعة"
        days = hours // 24
        if days == 1:
            return "منذ يوم"
        if days < 30:
            return f"منذ {days} يوم"
        return f"منذ {days // 30} شهر"

    @app.template_filter("mode_ar")
    def mode_ar(value):
        from .validators import MODES_AR

        return MODES_AR.get(value, value)

    @app.template_filter("action_ar")
    def action_ar(value):
        return {
            "login_ok": "دخول ناجح",
            "login_failed": "محاولة دخول فاشلة",
            "logout": "خروج",
            "request_approved": "اعتماد طلب",
            "request_contacted": "تحديث: تم التواصل",
            "request_rejected": "رفض طلب",
            "request_new": "إرجاع الطلب لجديد",
            "course_created": "إنشاء دورة",
            "course_updated": "تعديل دورة",
            "module_added": "إضافة وحدة",
            "module_deleted": "حذف وحدة",
            "group_created": "إضافة مجموعة",
            "group_toggled": "فتح/قفل مجموعة",
            "material_link_added": "إضافة رابط محاضرة",
            "material_file_added": "رفع ملخص",
            "material_deleted": "حذف ملخص",
            "export_enrolments": "تصدير كشف تسجيل",
            "seed_demo_data": "تحميل بيانات العرض",
        }.get(value, value)

    @app.template_filter("status_ar")
    def status_ar(value):
        return {
            "new": "طلب جديد",
            "contacted": "تم التواصل",
            "approved": "معتمد",
            "rejected": "مرفوض",
        }.get(value, value)


def _register_errors(app: Flask) -> None:
    messages = {
        400: ("الطلب غير صالح", "الصفحة أو البيانات المرسلة غير صحيحة. رجّع خطوة وحاول تاني."),
        401: ("محتاج تسجيل دخول", "الجلسة انتهت أو مفيش صلاحية للصفحة دي."),
        403: ("مش مسموح", "الحساب الحالي مالوش صلاحية على الصفحة دي."),
        404: ("الصفحة مش موجودة", "الرابط غلط أو الصفحة اتشالت."),
        413: ("الملف كبير", "حجم الملف أكبر من المسموح. أقصى حجم 5 ميجابايت."),
        429: ("محاولات كتير", "جرّبت أكتر من المسموح في وقت قصير. استنى شوية وحاول تاني."),
        500: ("حصل خطأ", "في مشكلة مؤقتة عندنا. جرّب تاني بعد شوية."),
    }

    def handler(error):
        code = getattr(error, "code", 500)
        title, body = messages.get(code, messages[500])
        return render_template("error.html", code=code, title=title, body=body), code

    for code in messages:
        app.register_error_handler(code, handler)

    @app.errorhandler(Exception)
    def unhandled(error):  # pragma: no cover - exercised by the 500 test
        app.logger.exception("Unhandled error on %s", request.path)
        return handler(type("E", (), {"code": 500})())
