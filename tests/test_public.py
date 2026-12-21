"""Public pages: rendering, RTL, demo notice, no hotlinked assets."""

import re


def test_home_renders_rtl_and_no_demo_notice(client):
    """The site reads as a real centre; the demo truth lives in the data, not the chrome."""
    page = client.get("/")
    html = page.get_data(as_text=True)
    assert page.status_code == 200
    assert 'lang="ar"' in html and 'dir="rtl"' in html
    assert "نسخة تجريبية" not in html
    assert "demo-strip" not in html
    # the enrolment form still says plainly what happens to a submission
    enrol = client.get("/courses/fullstack-web/enrol").get_data(as_text=True)
    assert "مش بيتحفظ" in enrol


def test_all_images_are_local(client):
    for path in ("/", "/courses", "/courses/fullstack-web"):
        html = client.get(path).get_data(as_text=True)
        sources = re.findall(r'<img[^>]+src="([^"]+)"', html)
        assert sources, f"no images on {path}"
        for src in sources:
            assert src.startswith("/static/img/"), src


def test_catalogue_lists_published_courses(client):
    html = client.get("/courses").get_data(as_text=True)
    assert "تطوير الويب من الصفر" in html
    assert "التسويق الرقمي" in html


def test_catalogue_filter_by_category(client):
    html = client.get("/courses?category=لغات").get_data(as_text=True)
    assert "الإنجليزية للمحادثة" in html
    assert "التصميم الجرافيكي العملي" not in html


def test_course_detail_shows_modules_and_seats(client):
    html = client.get("/courses/fullstack-web").get_data(as_text=True)
    assert "أساسيات الويب" in html
    assert "فاضل" in html


def test_unpublished_course_is_hidden(client, app):
    import sqlite3

    conn = sqlite3.connect(app.config["DATABASE"])
    conn.execute("UPDATE courses SET is_published = 0 WHERE slug = 'spoken-english'")
    conn.commit()
    conn.close()
    assert client.get("/courses/spoken-english").status_code == 404
    assert "الإنجليزية للمحادثة" not in client.get("/courses").get_data(as_text=True)


def test_unknown_course_404(client):
    page = client.get("/courses/does-not-exist")
    assert page.status_code == 404
    assert "Traceback" not in page.get_data(as_text=True)


def test_healthz(client):
    assert client.get("/healthz").data == b"ok"


def test_nothing_repeats_on_the_home_page(client):
    """A standing rule: no image, no visual block, appears twice on one page."""
    import re as _re

    html = client.get("/").get_data(as_text=True)
    srcs = _re.findall(r'<img[^>]+src="([^"]+)"', html)
    assert srcs, "the home page should show photographs"
    assert len(srcs) == len(set(srcs)), f"a photograph repeats: {srcs}"
    # the hero used to repeat the four numbers that the strip below already shows
    assert "stat-row" not in html
