"""Server-side input validation.

Nothing the browser sends is trusted: types, lengths, allowed values and
formats are all checked here before anything is written.
"""

import re

NAME_RE = re.compile(r"^[\u0600-\u06FF\u0750-\u077FA-Za-z][\u0600-\u06FF\u0750-\u077FA-Za-z\s'\-\.]{2,59}$")
PHONE_RE = re.compile(r"^01[0125][0-9]{8}$")  # real Egyptian mobile, used at signup
PHONE_LOOKUP_RE = re.compile(r"^01[0-9]{9}$")  # lookup only: matches stored demo numbers too
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
HTMLISH_RE = re.compile(r"[<>]")
URL_RE = re.compile(r"^https://[A-Za-z0-9.\-]+\.[A-Za-z]{2,}(/[^\s<>\"']*)?$")

MODES = ("online", "onsite", "hybrid")
LEVELS = ("مبتدئ", "متوسط", "متقدم")
STATUSES = ("new", "contacted", "approved", "rejected")
MODES_AR = {"online": "أونلاين", "onsite": "حضوري", "hybrid": "أونلاين أو حضوري"}

# Placement questions. The score is computed here, on the server, from the
# option keys - a client cannot post a score of its own.
PLACEMENT_QUESTIONS = (
    {
        "key": "experience",
        "label": "خبرتك السابقة في المجال؟",
        "options": (
            ("none", "مبتدئ تمامًا", 0),
            ("some", "جرّبت شوية", 1),
            ("worked", "اشتغلت عليه قبل كده", 2),
        ),
    },
    {
        "key": "hours",
        "label": "تقدر تخصص كام ساعة في الأسبوع؟",
        "options": (
            ("low", "أقل من 3 ساعات", 0),
            ("mid", "من 3 لـ 6 ساعات", 1),
            ("high", "أكتر من 6 ساعات", 2),
        ),
    },
    {
        "key": "tools",
        "label": "تعرف تستخدم أدوات المجال الأساسية؟",
        "options": (
            ("no", "لأ", 0),
            ("some", "بعضها", 1),
            ("yes", "أيوه بثقة", 2),
        ),
    },
    {
        "key": "goal",
        "label": "هدفك من الدورة؟",
        "options": (
            ("basics", "أفهم الأساسيات", 0),
            ("job", "أشتغل شغل حقيقي", 1),
            ("grow", "أطوّر مستواي الحالي", 2),
        ),
    },
)

PLACEMENT_KEYS = {q["key"]: {opt[0] for opt in q["options"]} for q in PLACEMENT_QUESTIONS}


def clean_text(value, max_len: int) -> str:
    if value is None:
        return ""
    text = str(value).replace("\x00", " ").strip()
    text = re.sub(r"\s+", " ", text)
    return text[:max_len]


def validate_name(raw) -> tuple:
    value = clean_text(raw, 80)
    if not value:
        return "", "الاسم مطلوب."
    if HTMLISH_RE.search(value) or not NAME_RE.match(value):
        return "", "اكتب الاسم بالحروف فقط (3 حروف على الأقل)."
    return value, ""


def validate_phone(raw) -> tuple:
    value = clean_text(raw, 20).replace(" ", "").replace("-", "")
    if value.startswith("+20"):
        value = "0" + value[3:]
    elif value.startswith("0020"):
        value = "0" + value[4:]
    if not PHONE_RE.match(value):
        return "", "رقم الموبايل لازم يكون 11 رقم ويبدأ بـ 010 أو 011 أو 012 أو 015."
    return value, ""


def validate_lookup_phone(raw) -> tuple:
    """Looser than signup on purpose: a lookup has to match whatever was stored,
    including the demo build's 019 numbers, which are not real operator prefixes."""
    value = clean_text(raw, 20).replace(" ", "").replace("-", "")
    if value.startswith("+20"):
        value = "0" + value[3:]
    elif value.startswith("0020"):
        value = "0" + value[4:]
    if not PHONE_LOOKUP_RE.match(value):
        return "", "رقم الموبايل لازم يكون 11 رقم ويبدأ بـ 01."
    return value, ""


def validate_email(raw, required: bool = False) -> tuple:
    value = clean_text(raw, 120).lower()
    if not value:
        return ("", "البريد الإلكتروني مطلوب.") if required else ("", "")
    if HTMLISH_RE.search(value) or not EMAIL_RE.match(value):
        return "", "صيغة البريد الإلكتروني غير صحيحة."
    return value, ""


def validate_notes(raw) -> tuple:
    value = clean_text(raw, 400)
    if HTMLISH_RE.search(value):
        return "", "الملاحظات ما ينفعش تحتوي على رموز HTML."
    return value, ""


def validate_mode(raw) -> tuple:
    value = clean_text(raw, 20).lower()
    if value not in MODES:
        return "", "اختر نوع حضور صحيح."
    return value, ""


def validate_url(raw) -> tuple:
    value = clean_text(raw, 500)
    if not URL_RE.match(value):
        return "", "الرابط لازم يبدأ بـ https:// ويكون رابط صحيح."
    return value, ""


def placement_score(form) -> tuple:
    """Return (score, level, error). Options are looked up, never trusted."""
    total = 0
    for question in PLACEMENT_QUESTIONS:
        answer = form.get(f"q_{question['key']}", "")
        if answer not in PLACEMENT_KEYS[question["key"]]:
            return 0, "", "جاوب على كل أسئلة تحديد المستوى."
        for key, _label, points in question["options"]:
            if key == answer:
                total += points
                break
    if total <= 2:
        level = LEVELS[0]
    elif total <= 5:
        level = LEVELS[1]
    else:
        level = LEVELS[2]
    return total, level, ""
