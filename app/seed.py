"""Synthetic demo data for the review build.

Every identity here is a role label, not a person: the accounts are "مدير المركز",
"مدربة 1" and so on, and the students are "طالب 1" to "طالب 18". Phone numbers
use the 019 prefix, which no Egyptian operator is allocated, with an all-zero
subscriber block - a number that cannot exist. Emails use example.com.
"""

import argparse
import pathlib
import secrets
import sqlite3

from argon2 import PasswordHasher

from . import db
from .config import load_config
from .services import reference_code

PASSWORDER = PasswordHasher()

COURSES = [
    {
        "slug": "fullstack-web",
        "title": "تطوير الويب من الصفر",
        "category": "تقنية",
        "summary": "مسار عملي يبدأ من HTML و CSS ويوصل لبناء تطبيق كامل بـ Flask وقاعدة بيانات.",
        "description": (
            "دورة عملية بتبني فيها موقع كامل خطوة بخطوة: صفحات، تصميم متجاوب، تعامل مع "
            "قاعدة بيانات، وصلاحيات مستخدمين. كل وحدة فيها تسليم صغير بنراجعه معاك، "
            "وفي الآخر مشروع تخرج بتحطه في معرض أعمالك."
        ),
        "mode": "hybrid",
        "duration_weeks": 10,
        "hours_total": 60,
        "fee_egp": 4500,
        "start_date": "2027-01-10",
        "level": "مبتدئ",
        "instructor": "hoda",
        "instructor_name": "مدربة 1",
        "cover_image": "course-fullstack-web.webp",
        "modules": [
            ("أساسيات الويب", 8, "HTML، CSS، التصميم المتجاوب، أدوات المتصفح"),
            ("JavaScript العملي", 12, "DOM، الأحداث، الطلبات، تخزين المتصفح"),
            ("الخادم بـ Flask", 14, "المسارات، القوالب، النماذج، الجلسات"),
            ("قاعدة البيانات", 14, "الجداول، الاستعلامات، العلاقات، النسخ الاحتياطي"),
            ("مشروع التخرج", 12, "بناء ونشر مشروع كامل مع مراجعة فردية"),
        ],
        "groups": [
            ("مجموعة الأحد والثلاثاء", "hybrid", "الأحد والثلاثاء 6:00 - 9:00 م", 16),
            ("مجموعة الويك إند", "online", "الجمعة والسبت 11:00 ص - 2:00 م", 14),
        ],
    },
    {
        "slug": "data-analysis-python",
        "title": "تحليل البيانات بـ Python",
        "category": "تقنية",
        "summary": "تنضيف البيانات، تحليلها، وبناء تقارير ورسومات تشرح الأرقام بوضوح.",
        "description": (
            "من قراءة ملف Excel لبناء تحليل كامل: تنظيف البيانات، حسابات إحصائية أساسية، "
            "رسومات، وتقرير نهائي. الدورة معمولة لأي حد بيتعامل مع أرقام في شغله "
            "ومحتاج يطلع منها إجابة واضحة."
        ),
        "mode": "online",
        "duration_weeks": 8,
        "hours_total": 48,
        "fee_egp": 3800,
        "start_date": "2027-01-17",
        "level": "متوسط",
        "instructor": "hoda",
        "instructor_name": "مدربة 1",
        "cover_image": "course-data-analysis-python.webp",
        "modules": [
            ("Python للتحليل", 10, "المتغيرات، القوائم، الدوال، المكتبات"),
            ("تنظيف البيانات", 12, "القيم الناقصة، التكرار، الأنواع، الدمج"),
            ("التحليل والرسومات", 14, "تجميع، مؤشرات، رسومات توضيحية"),
            ("تقرير نهائي", 12, "بناء تقرير من صفحة واحدة يوضح النتيجة"),
        ],
        "groups": [
            ("مجموعة مسائية", "online", "الاثنين والأربع 7:00 - 9:30 م", 18),
        ],
    },
    {
        "slug": "digital-marketing",
        "title": "التسويق الرقمي للمشاريع الصغيرة",
        "category": "أعمال",
        "summary": "خطة تسويق واقعية بميزانية صغيرة: محتوى، إعلانات، وقياس النتائج.",
        "description": (
            "الدورة بتمشي معاك من تحديد العميل المناسب لحد إطلاق حملة وقياس نتيجتها. "
            "شغل عملي على مشروع حقيقي أو فكرة مشروع، مع مراجعة لكل خطة قبل التنفيذ."
        ),
        "mode": "hybrid",
        "duration_weeks": 6,
        "hours_total": 36,
        "fee_egp": 3200,
        "start_date": "2027-01-05",
        "level": "مبتدئ",
        "instructor": "salma",
        "instructor_name": "مدربة 2",
        "cover_image": "course-digital-marketing.webp",
        "modules": [
            ("العميل والرسالة", 8, "تحديد الجمهور، عرض القيمة، نبرة الكلام"),
            ("المحتوى", 10, "تقويم محتوى، كتابة منشورات، صور بسيطة"),
            ("الإعلانات والميزانية", 10, "توزيع الميزانية، الاستهداف، التجربة"),
            ("القياس", 8, "المؤشرات، التقرير الشهري، قرارات التحسين"),
        ],
        "groups": [
            ("مجموعة وسط الأسبوع", "hybrid", "الثلاثاء والخميس 6:30 - 8:30 م", 12),
            ("مجموعة الصباح", "onsite", "السبت 10:00 ص - 1:00 م", 10),
        ],
    },
    {
        "slug": "graphic-design",
        "title": "التصميم الجرافيكي العملي",
        "category": "إبداع",
        "summary": "من أساسيات التصميم لملف أعمال جاهز: هوية، سوشيال ميديا، ومطبوعات.",
        "description": (
            "بتبدأ بأساسيات التكوين واللون والخط، وبعدها مشاريع حقيقية: هوية بسيطة، "
            "حزمة منشورات، ومطبوعة. كل مشروع بيتسلّم ويتراجع، وملف الأعمال بيتبني معاك "
            "خطوة بخطوة."
        ),
        "mode": "onsite",
        "duration_weeks": 8,
        "hours_total": 44,
        "fee_egp": 3600,
        "start_date": "2027-01-12",
        "level": "مبتدئ",
        "instructor": "youssef",
        "instructor_name": "مدرب 1",
        "cover_image": "course-graphic-design.webp",
        "modules": [
            ("أساسيات التصميم", 10, "التكوين، المسافات، اللون، الخط"),
            ("أدوات العمل", 10, "برنامج التصميم، الطبقات، التصدير"),
            ("الهوية البصرية", 12, "لوجو، ألوان، دليل استخدام مختصر"),
            ("ملف الأعمال", 12, "اختيار الأعمال، عرضها، تقديمها"),
        ],
        "groups": [
            ("مجموعة النهار", "onsite", "الأحد والثلاثاء 11:00 ص - 1:30 م", 12),
        ],
    },
    {
        "slug": "spoken-english",
        "title": "الإنجليزية للمحادثة",
        "category": "لغات",
        "summary": "محادثة يومية بثقة، بمجموعات صغيرة ومستويات محددة قبل البدء.",
        "description": (
            "الدورة معمولة للمحادثة مش للقواعد بس: حوارات، مواقف شغل، ومقابلات. "
            "المستوى بيتحدد من أسئلة تحديد المستوى، وكل مجموعة على مستوى واحد "
            "عشان الكل يشارك."
        ),
        "mode": "onsite",
        "duration_weeks": 12,
        "hours_total": 36,
        "fee_egp": 2400,
        "start_date": "2027-01-08",
        "level": "تحديد مستوى",
        "instructor": "youssef",
        "instructor_name": "مدرب 1",
        "cover_image": "course-spoken-english.webp",
        "modules": [
            ("التعريف بنفسك", 8, "تقديم النفس، الأسئلة البسيطة، النطق"),
            ("مواقف يومية", 10, "مطعم، سفر، مكالمات، طلبات"),
            ("شغل ومقابلات", 10, "تقديم خبرة، إيميل قصير، مقابلة"),
            ("عرض تقديمي قصير", 8, "تحضير وتقديم 3 دقائق"),
        ],
        "groups": [
            ("مستوى مبتدئ", "onsite", "السبت والاثنين 5:00 - 6:30 م", 14),
            ("مستوى متوسط", "onsite", "السبت والاثنين 6:45 - 8:15 م", 14),
        ],
    },
    {
        "slug": "project-management",
        "title": "أساسيات إدارة المشروعات",
        "category": "أعمال",
        "summary": "خطة، جدول زمني، ومتابعة تنفيذ — بأدوات بسيطة تشتغل بيها فعلاً.",
        "description": (
            "الدورة بتبني معاك خطة مشروع كاملة: نطاق، مهام، مسؤوليات، مخاطر، ومتابعة. "
            "مناسبة للي بقى مسؤول عن تسليم شغل لفريق، أو داخل على إدارة مشروع أول مرة."
        ),
        "mode": "online",
        "duration_weeks": 7,
        "hours_total": 42,
        "fee_egp": 5200,
        "start_date": "2027-01-20",
        "level": "متوسط",
        "instructor": "salma",
        "instructor_name": "مدربة 2",
        "cover_image": "course-project-management.webp",
        "modules": [
            ("تحديد النطاق", 10, "الأهداف، المخرجات، حدود المشروع"),
            ("الجدول الزمني", 12, "المهام، التقديرات، المسار الحرج"),
            ("الفريق والتواصل", 10, "الأدوار، الاجتماعات، رفع العوائق"),
            ("المتابعة والإغلاق", 10, "المؤشرات، التقارير، الدروس المستفادة"),
        ],
        "groups": [
            ("مجموعة أونلاين مسائية", "online", "الأحد والأربع 8:00 - 10:00 م", 16),
        ],
    },
    {
        "slug": "ux-foundations",
        "title": "أساسيات تجربة المستخدم",
        "category": "تصميم UI/UX",
        "summary": "تطلع من الدورة بفهم لرحلة المستخدم وأول نموذج أولي لمشروع حقيقي.",
        "description": (
            "بتتعلم إزاي تقرأ المشكلة قبل ما ترسم أي شاشة: بحث بسيط مع مستخدمين، خرائط "
            "رحلة، ترتيب المحتوى، واختبار سريع. كل أسبوع تمرين صغير على مشروع واحد "
            "بتكمله لآخر الدورة."
        ),
        "mode": "hybrid",
        "duration_weeks": 6,
        "hours_total": 30,
        "fee_egp": 3200,
        "start_date": "2027-01-25",
        "level": "مبتدئ",
        "instructor": "youssef",
        "instructor_name": "مدرب 1",
        "cover_image": "course-ux-foundations.webp",
        "modules": [
            ("فهم المستخدم", 8, "مقابلات قصيرة، ملاحظة، كتابة المشكلة"),
            ("تنظيم المحتوى", 8, "خرائط رحلة، ترتيب الشاشات، تسمية العناصر"),
            ("النموذج الأولي", 8, "رسم سريع، تدفق، قرارات التصميم"),
            ("اختبار وتحسين", 6, "اختبار مع 3 مستخدمين وتعديل النموذج"),
        ],
        "groups": [
            ("مجموعة مسائية", "hybrid", "الأحد والثلاثاء 7:00 - 9:00 م", 14),
        ],
    },
    {
        "slug": "figma-prototyping",
        "title": "Figma والنماذج التفاعلية",
        "category": "تصميم UI/UX",
        "summary": "تبني واجهة كاملة قابلة للتجربة في Figma بمكوّنات ونظام تصميم بسيط.",
        "description": (
            "دورة عملية على Figma من أول ملف لآخر نموذج تفاعلي: شبكات، مكوّنات، "
            "متغيرات، وربط الشاشات. في الآخر بتسلّم نموذج بيتجرب بالإصبع على الموبايل."
        ),
        "mode": "online",
        "duration_weeks": 7,
        "hours_total": 36,
        "fee_egp": 3800,
        "start_date": "2027-02-08",
        "level": "متوسط",
        "instructor": "youssef",
        "instructor_name": "مدرب 1",
        "cover_image": "course-figma-prototyping.webp",
        "modules": [
            ("أساسيات Figma", 8, "الإطارات، الشبكات، الأنماط، التصدير"),
            ("المكوّنات", 10, "المكوّنات، المتغيرات، الحالات"),
            ("نظام تصميم صغير", 8, "ألوان، خطوط، مسافات، أزرار"),
            ("نموذج تفاعلي", 10, "ربط الشاشات، انتقالات، تجربة على الموبايل"),
        ],
        "groups": [
            ("مجموعة أونلاين", "online", "الاثنين والأربع 7:30 - 9:30 م", 16),
        ],
    },
    {
        "slug": "ux-portfolio",
        "title": "ملف أعمال ودراسات حالة",
        "category": "تصميم UI/UX",
        "summary": "تخرج بدراستَي حالة وملف أعمال جاهز للتقديم على شغل أو تدريب.",
        "description": (
            "الدورة بتبني ملف أعمالك من الشغل اللي عملته: اختيار المشروع، كتابة المشكلة "
            "والقرار، عرض النتيجة قبل وبعد، وتقديم الملف في مقابلة. كل أسبوع مراجعة "
            "فردية على صفحة من ملفك."
        ),
        "mode": "online",
        "duration_weeks": 6,
        "hours_total": 30,
        "fee_egp": 3600,
        "start_date": "2027-02-22",
        "level": "متوسط",
        "instructor": "salma",
        "instructor_name": "مدربة 2",
        "cover_image": "course-ux-portfolio.webp",
        "modules": [
            ("اختيار المشروع", 6, "معايير الاختيار، حجم المشروع، القصة"),
            ("كتابة دراسة الحالة", 10, "المشكلة، القرار، النتيجة، الأرقام"),
            ("بناء الملف", 8, "الصفحات، الترتيب، العرض، الملف كملف PDF"),
            ("التقديم", 6, "عرض 5 دقائق، أسئلة المقابلة، التغذية الراجعة"),
        ],
        "groups": [
            ("مجموعة أونلاين مسائية", "online", "السبت والاثنين 7:00 - 9:00 م", 12),
        ],
    },
    {
        "slug": "sql-databases",
        "title": "قواعد البيانات و SQL",
        "category": "تقنية",
        "summary": "تكتب استعلامات وتحوّل بيانات مبعترة لتقارير وقرارات.",
        "description": (
            "من أول جدول لاستعلامات مركّبة: تصميم الجداول، العلاقات، الاستعلامات، "
            "والتحسين. الدورة معمولة لأي حد بيتعامل مع بيانات في شغله ومحتاج يسألها "
            "أسئلة دقيقة."
        ),
        "mode": "online",
        "duration_weeks": 6,
        "hours_total": 32,
        "fee_egp": 3400,
        "start_date": "2027-02-01",
        "level": "متوسط",
        "instructor": "hoda",
        "instructor_name": "مدربة 1",
        "cover_image": "course-sql-databases.webp",
        "modules": [
            ("الجداول والعلاقات", 8, "تصميم الجدول، المفاتيح، العلاقات"),
            ("استعلامات أساسية", 8, "اختيار، تصفية، ترتيب، تجميع"),
            ("استعلامات مركّبة", 10, "ربط الجداول، دوال التجميع، نوافذ"),
            ("أداء وتقارير", 6, "الفهارس، تحسين الاستعلام، تقرير نهائي"),
        ],
        "groups": [
            ("مجموعة أونلاين", "online", "الأحد والثلاثاء 8:00 - 10:00 م", 16),
        ],
    },
    {
        "slug": "flutter-apps",
        "title": "تطبيقات الموبايل بـ Flutter",
        "category": "تقنية",
        "summary": "تبني تطبيق موبايل كامل بواجهة عربية وتنشره على متجر تجريبي.",
        "description": (
            "دورة عملية بتبني فيها تطبيق من أول شاشة للنشر: واجهات، تنقل، تخزين محلي، "
            "واتصال بخدمة خارجية. المشروع النهائي بيتنشر على متجر تجريبي وبيتراجع معاك."
        ),
        "mode": "hybrid",
        "duration_weeks": 9,
        "hours_total": 54,
        "fee_egp": 4800,
        "start_date": "2027-02-15",
        "level": "متوسط",
        "instructor": "hoda",
        "instructor_name": "مدربة 1",
        "cover_image": "course-flutter-apps.webp",
        "modules": [
            ("أساسيات Dart", 10, "المتغيرات، الدوال، الكلاسات"),
            ("الواجهات", 14, "الودجات، التخطيط، RTL، الثيم"),
            ("التنقل والبيانات", 16, "الشاشات، الحالة، التخزين، HTTP"),
            ("النشر", 14, "البناء، الأيقونات، المتجر التجريبي، المراجعة"),
        ],
        "groups": [
            ("مجموعة الويك إند", "hybrid", "الجمعة والسبت 12:00 - 3:00 م", 12),
        ],
    },
    {
        "slug": "small-business-accounting",
        "title": "محاسبة المشاريع الصغيرة",
        "category": "أعمال",
        "summary": "تعرف تكلفتك وربحك الشهري وتجهّز أرقامك للمحاسب في نص يوم.",
        "description": (
            "الدورة معمولة لأصحاب المشاريع الصغيرة: تسجيل الإيراد والمصروف، تكلفة "
            "الخدمة، هامش الربح، والتدفق النقدي. كله بجداول بسيطة تشتغل بيها فعلاً."
        ),
        "mode": "onsite",
        "duration_weeks": 6,
        "hours_total": 30,
        "fee_egp": 3000,
        "start_date": "2027-01-28",
        "level": "مبتدئ",
        "instructor": "salma",
        "instructor_name": "مدربة 2",
        "cover_image": "course-small-business-accounting.webp",
        "modules": [
            ("الإيراد والمصروف", 8, "تصنيف الحركة، الفواتير، المستحقات"),
            ("التكلفة والهامش", 8, "تكلفة الخدمة، هامش الربح، نقطة التعادل"),
            ("التدفق النقدي", 8, "توقعات 3 شهور، موسمية، احتياطي"),
            ("ملف للمحاسب", 6, "ترتيب المستندات، التقرير الشهري"),
        ],
        "groups": [
            ("مجموعة مسائية", "onsite", "الثلاثاء والخميس 6:00 - 8:00 م", 14),
        ],
    },
    {
        "slug": "product-photography",
        "title": "تصوير المنتجات بالموبايل",
        "category": "إبداع",
        "summary": "تخرج بمجموعة صور منتجات جاهزة للنشر بإضاءة بسيطة وموبايل.",
        "description": (
            "من غير استوديو ولا معدات غالية: إضاءة نافذة، خلفيات بسيطة، وترتيب كادر. "
            "كل أسبوع بتصوّر منتج وتتراجع الصور، وفي الآخر عندك مجموعة كاملة لعلامة "
            "واحدة."
        ),
        "mode": "onsite",
        "duration_weeks": 4,
        "hours_total": 20,
        "fee_egp": 1800,
        "start_date": "2027-02-05",
        "level": "مبتدئ",
        "instructor": "youssef",
        "instructor_name": "مدرب 1",
        "cover_image": "course-product-photography.webp",
        "modules": [
            ("الإضاءة", 6, "نافذة، عاكس، إضاءة مستمرة رخيصة"),
            ("الكادر والخلفية", 6, "ترتيب، مسافات، ألوان"),
            ("التصوير والتعديل", 8, "إعدادات الموبايل، قص، تصحيح لون"),
        ],
        "groups": [
            ("مجموعة السبت", "onsite", "السبت 11:00 ص - 2:00 م", 10),
        ],
    },
    {
        "slug": "business-english-email",
        "title": "إنجليزي الإيميلات والاجتماعات",
        "category": "لغات",
        "summary": "تكتب إيميل مهني واضح وتشارك في اجتماع إنجليزي من غير توتر.",
        "description": (
            "قوالب إيميل جاهزة، صياغة الطلب والاعتذار والمتابعة، وعبارات إدارة اجتماع. "
            "كل أسبوع كتابة قصيرة ومراجعة فردية على الصياغة."
        ),
        "mode": "online",
        "duration_weeks": 5,
        "hours_total": 25,
        "fee_egp": 2200,
        "start_date": "2027-02-12",
        "level": "متوسط",
        "instructor": "youssef",
        "instructor_name": "مدرب 1",
        "cover_image": "course-business-english-email.webp",
        "modules": [
            ("بنية الإيميل", 8, "الموضوع، الطلب، الخاتمة، النبرة"),
            ("إيميلات صعبة", 9, "متابعة، اعتذار، رفض، تصعيد"),
            ("الاجتماعات", 8, "فتح، مشاركة، تلخيص، متابعة مكتوبة"),
        ],
        "groups": [
            ("مجموعة أونلاين صباحية", "online", "السبت والاثنين 10:00 - 11:30 ص", 14),
        ],
    },
]

ADMINS = [
    ("admin", "مدير المركز", "admin"),
    ("hoda", "مدربة 1", "instructor"),
    ("salma", "مدربة 2", "instructor"),
    ("youssef", "مدرب 1", "instructor"),
]

STUDENTS = [
    ("طالب 1", "01900000001", "student1@example.com"),
    ("طالب 2", "01900000002", "student2@example.com"),
    ("طالب 3", "01900000003", "student3@example.com"),
    ("طالب 4", "01900000004", "student4@example.com"),
    ("طالب 5", "01900000005", "student5@example.com"),
    ("طالب 6", "01900000006", "student6@example.com"),
    ("طالب 7", "01900000007", "student7@example.com"),
    ("طالب 8", "01900000008", "student8@example.com"),
    ("طالب 9", "01900000009", "student9@example.com"),
    ("طالب 10", "01900000010", "student10@example.com"),
    ("طالب 11", "01900000011", "student11@example.com"),
    ("طالب 12", "01900000012", "student12@example.com"),
    ("طالب 13", "01900000013", "student13@example.com"),
    ("طالب 14", "01900000014", "student14@example.com"),
    ("طالب 15", "01900000015", "student15@example.com"),
    ("طالب 16", "01900000016", "student16@example.com"),
    ("طالب 17", "01900000017", "student17@example.com"),
    ("طالب 18", "01900000018", "student18@example.com"),
]

# (student index, course slug, group index or None, level, score, mode, status, hours ago)
REQUESTS = [
    (0, "fullstack-web", 0, "مبتدئ", 2, "hybrid", "new", 2),
    (1, "fullstack-web", 0, "متوسط", 4, "hybrid", "new", 5),
    (2, "digital-marketing", 1, "مبتدئ", 1, "onsite", "new", 7),
    (3, "spoken-english", 0, "مبتدئ", 2, "onsite", "new", 11),
    (4, "graphic-design", 0, "متوسط", 5, "onsite", "new", 20),
    (5, "project-management", 0, "متقدم", 7, "online", "new", 26),
    (6, "data-analysis-python", 0, "متوسط", 4, "online", "new", 31),
    (7, "fullstack-web", 1, "مبتدئ", 1, "online", "contacted", 40),
    (8, "digital-marketing", 0, "مبتدئ", 3, "hybrid", "contacted", 44),
    (9, "spoken-english", 1, "متوسط", 4, "onsite", "contacted", 50),
    (10, "fullstack-web", 0, "متوسط", 5, "hybrid", "approved", 72),
    (11, "fullstack-web", 1, "مبتدئ", 2, "online", "approved", 70),
    (12, "digital-marketing", 0, "مبتدئ", 2, "hybrid", "approved", 96),
    (13, "spoken-english", 0, "مبتدئ", 1, "onsite", "approved", 100),
    (14, "graphic-design", 0, "مبتدئ", 3, "onsite", "approved", 120),
    (15, "project-management", 0, "متوسط", 5, "online", "approved", 130),
    (16, "data-analysis-python", 0, "مبتدئ", 2, "online", "rejected", 140),
    (17, "spoken-english", 1, "متقدم", 6, "onsite", "rejected", 150),
]

MATERIALS = {
    "fullstack-web": [
        ("link", "تسجيل محاضرة 1 — مقدمة الويب", "https://meet.example.com/rec/web-01"),
        ("link", "تسجيل محاضرة 2 — JavaScript", "https://meet.example.com/rec/web-02"),
        ("file", "ملخص الوحدة الأولى", "summary-web-01.txt"),
    ],
    "digital-marketing": [
        ("link", "تسجيل محاضرة 1 — العميل والرسالة", "https://meet.example.com/rec/mkt-01"),
        ("file", "نموذج خطة تسويق", "summary-mkt-01.txt"),
    ],
    "data-analysis-python": [
        ("link", "تسجيل محاضرة 1 — Python للتحليل", "https://meet.example.com/rec/data-01"),
    ],
    "graphic-design": [
        ("link", "مراجعة مشروع الهوية", "https://meet.example.com/rec/design-01"),
    ],
    "spoken-english": [
        ("link", "تسجيل جلسة المحادثة 1", "https://meet.example.com/rec/eng-01"),
    ],
    "project-management": [
        ("link", "تسجيل محاضرة 1 — تحديد النطاق", "https://meet.example.com/rec/pm-01"),
    ],
}


def _write_sample_file(upload_dir: pathlib.Path, name: str, title: str) -> int:
    upload_dir.mkdir(parents=True, exist_ok=True)
    body = (
        f"{title}\n\n"
        "هذا ملف تجريبي للعرض فقط. المحتوى وهمي ومكتوب عشان تشوف شكل الملخصات\n"
        "اللي بتتشارك مع الطلاب المسجلين.\n\n"
        "- النقطة الأولى: ملخص سريع لأهم أفكار الوحدة.\n"
        "- النقطة الثانية: تمرين عملي على الجزء النظري.\n"
        "- النقطة الثالثة: تحضير للوحدة القادمة.\n"
    )
    path = upload_dir / name
    path.write_text(body, encoding="utf-8")
    return len(body.encode("utf-8"))


def seed(reset: bool = True, config: dict | None = None) -> dict:
    config = config or load_config()
    path = config["DATABASE"]
    upload_dir = pathlib.Path(config["UPLOAD_DIR"])
    db.init_db(path)

    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        if reset:
            # Explicit statements, no dynamic SQL.
            conn.execute("DELETE FROM enrolments")
            conn.execute("DELETE FROM requests")
            conn.execute("DELETE FROM materials")
            conn.execute("DELETE FROM modules")
            conn.execute("DELETE FROM groups")
            conn.execute("DELETE FROM courses")
            conn.execute("DELETE FROM audit_log")
            conn.execute("DELETE FROM rate_events")
            conn.execute("DELETE FROM admins")

        credentials = {}
        admin_ids = {}
        for username, full_name, role in ADMINS:
            password = secrets.token_urlsafe(9) + "aA1"
            credentials[username] = password
            cur = conn.execute(
                """INSERT INTO admins (username, password_hash, full_name, role)
                   VALUES (?, ?, ?, ?)""",
                (username, PASSWORDER.hash(password), full_name, role),
            )
            admin_ids[username] = cur.lastrowid

        course_ids = {}
        for course in COURSES:
            cur = conn.execute(
                """INSERT INTO courses
                   (slug, title, category, summary, description, mode, duration_weeks,
                    hours_total, fee_egp, start_date, level, instructor_id,
                    instructor_name, cover_image, is_published)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)""",
                (
                    course["slug"], course["title"], course["category"], course["summary"],
                    course["description"], course["mode"], course["duration_weeks"],
                    course["hours_total"], course["fee_egp"], course["start_date"],
                    course["level"], admin_ids[course["instructor"]],
                    course["instructor_name"], course["cover_image"],
                ),
            )
            course_ids[course["slug"]] = cur.lastrowid
            for position, (title, hours, topics) in enumerate(course["modules"], start=1):
                conn.execute(
                    """INSERT INTO modules (course_id, position, title, hours, topics)
                       VALUES (?, ?, ?, ?, ?)""",
                    (cur.lastrowid, position, title, hours, topics),
                )
            for name, mode, schedule, capacity in course["groups"]:
                conn.execute(
                    """INSERT INTO groups (course_id, name, mode, schedule_text, capacity,
                       is_open, instructor_name) VALUES (?, ?, ?, ?, ?, 1, ?)""",
                    (cur.lastrowid, name, mode, schedule, capacity, course["instructor_name"]),
                )

        for slug, items in MATERIALS.items():
            course_id = course_ids[slug]
            for kind, title, value in items:
                if kind == "link":
                    conn.execute(
                        """INSERT INTO materials (course_id, kind, title, url, created_by)
                           VALUES (?, 'link', ?, ?, ?)""",
                        (course_id, title, value, admin_ids["admin"]),
                    )
                else:
                    size = _write_sample_file(upload_dir, value, title)
                    conn.execute(
                        """INSERT INTO materials
                           (course_id, kind, title, file_name, stored_name, mime_type,
                            byte_size, created_by)
                           VALUES (?, 'file', ?, ?, ?, 'text/plain', ?, ?)""",
                        (course_id, title, value, value, size, admin_ids["admin"]),
                    )

        for idx, (student_idx, slug, group_idx, level, score, mode, status, hours) in enumerate(REQUESTS):
            name, phone, email = STUDENTS[student_idx]
            course_id = course_ids[slug]
            group_row = conn.execute(
                "SELECT id FROM groups WHERE course_id = ? ORDER BY id", (course_id,)
            ).fetchall()
            group_id = group_row[group_idx]["id"] if group_idx is not None and group_idx < len(group_row) else None
            reference = reference_code()  # unguessable, like a real request
            cur = conn.execute(
                """INSERT INTO requests
                   (course_id, group_id, full_name, phone, email, level_choice,
                    placement_score, placement_level, preferred_mode, notes, status,
                    reference, created_at, reviewed_at, reviewed_by, admin_note)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                           datetime('now', ?), ?, ?, ?)""",
                (
                    course_id, group_id, name, phone, email, level, score, level, mode,
                    "مهتم أبدأ في أقرب مجموعة." if status == "new" else None,
                    status, reference, f"-{hours} hours",
                    None if status == "new" else f"-{max(hours - 2, 0)} hours",
                    None if status == "new" else admin_ids["admin"],
                    "تم التواصل على الواتساب." if status == "contacted" else None,
                ),
            )
            if status == "approved" and group_id is not None:
                conn.execute(
                    """INSERT INTO enrolments (request_id, course_id, group_id, created_by,
                       created_at) VALUES (?, ?, ?, ?, datetime('now', ?))""",
                    (cur.lastrowid, course_id, group_id, admin_ids["admin"], f"-{max(hours - 3, 0)} hours"),
                )

        conn.execute(
            "INSERT INTO audit_log (actor, action, target, detail, ts) VALUES (?, ?, ?, ?, datetime('now', '-1 day'))",
            ("admin", "seed_demo_data", "الكل", "بيانات عرض تجريبية", ),
        )
        conn.commit()
    finally:
        conn.close()

    creds_path = pathlib.Path(path).parent / "demo-credentials.txt"
    creds_path.write_text(
        "Demo logins (synthetic build - change or remove before any real use)\n"
        + "\n".join(f"{user} / {pwd}" for user, pwd in credentials.items())
        + "\n",
        encoding="utf-8",
    )
    return credentials


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed synthetic demo data")
    parser.add_argument("--keep", action="store_true", help="do not wipe existing rows")
    args = parser.parse_args()
    creds = seed(reset=not args.keep)
    print("Seeded. Demo logins:")
    for user, pwd in creds.items():
        print(f"  {user} / {pwd}")


if __name__ == "__main__":
    main()
