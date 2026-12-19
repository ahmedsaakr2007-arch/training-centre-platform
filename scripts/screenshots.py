"""Capture the review screenshots and check the 390px layout.

Usage: python scripts/screenshots.py http://127.0.0.1:5000 /downloads/shots
Runs against a live server; the caller starts and stops it.
"""

import json
import pathlib
import sqlite3
import sys

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:5000"
OUT = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else "/downloads/shots")
DB = pathlib.Path(__file__).resolve().parent.parent / "instance" / "app.db"
OUT.mkdir(parents=True, exist_ok=True)

creds = {}
for line in (DB.parent / "demo-credentials.txt").read_text(encoding="utf-8").splitlines():
    if " / " in line:
        user, pwd = line.split(" / ", 1)
        creds[user.strip()] = pwd.strip()

conn = sqlite3.connect(DB)
conn.row_factory = sqlite3.Row
reference = conn.execute(
    "SELECT reference, phone FROM requests WHERE status = 'approved' ORDER BY id LIMIT 1"
).fetchone()
new_reference = conn.execute(
    "SELECT reference FROM requests WHERE status = 'new' ORDER BY id LIMIT 1"
).fetchone()
conn.close()

results = []


def shoot(page, name, url, width=390, height=844, full=True):
    page.set_viewport_size({"width": width, "height": height})
    page.goto(BASE + url, wait_until="networkidle")
    page.evaluate("() => window.scrollTo(0, document.body.scrollHeight)")
    page.wait_for_timeout(400)
    page.evaluate("() => window.scrollTo(0, 0)")
    try:
        page.wait_for_function("() => Array.from(document.images).every(i => i.complete)", timeout=4000)
    except Exception:
        pass
    page.wait_for_timeout(150)
    overflow = page.evaluate(
        "() => Math.max(document.documentElement.scrollWidth, document.body.scrollWidth) - window.innerWidth"
    )
    if overflow > 0:
        offenders = page.evaluate(
            """() => Array.from(document.querySelectorAll('body *'))
                 .filter(el => el.getBoundingClientRect().right > window.innerWidth + 1)
                 .slice(0, 6)
                 .map(el => el.tagName.toLowerCase() + '.' + (el.className || '') + ' right=' + Math.round(el.getBoundingClientRect().right))"""
        )
        print("   offenders:", offenders)
    broken = page.evaluate(
        "() => Array.from(document.images).filter(i => !i.complete || i.naturalWidth === 0).map(i => i.src)"
    )
    title = page.title()
    path = OUT / f"{name}-{width}.png"
    page.screenshot(path=str(path), full_page=full)
    results.append(
        {
            "name": name,
            "url": url,
            "width": width,
            "title": title,
            "overflow_px": overflow,
            "broken_images": broken,
            "file": str(path),
        }
    )
    print(f"{name:<26} {width:>4}px overflow={overflow:<4} broken={len(broken)} {title[:40]}")


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    ctx = browser.new_context(locale="ar-EG", viewport={"width": 390, "height": 844})
    page = ctx.new_page()
    errors = []
    page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
    page.on("pageerror", lambda exc: errors.append(str(exc)))

    shoot(page, "01-home", "/")
    shoot(page, "02-courses", "/courses")
    shoot(page, "03-course", "/courses/fullstack-web")
    shoot(page, "04-enrol", "/courses/digital-marketing/enrol")
    shoot(page, "05-enrol-done", f"/enrol/done/{reference['reference']}")
    shoot(page, "06-student-lookup", "/student")

    # student portal (needs the lookup POST)
    page.goto(BASE + "/student", wait_until="networkidle")
    page.fill("#reference", reference["reference"])
    page.fill("#phone", reference["phone"])
    page.click("button[type=submit]")
    page.wait_for_load_state("networkidle")
    shoot(page, "07-student-home", "/student/home")

    # admin login
    shoot(page, "08-admin-login", "/admin/login")
    page.goto(BASE + "/admin/login", wait_until="networkidle")
    page.fill("#username", "admin")
    page.fill("#password", creds["admin"])
    page.click("button[type=submit]")
    page.wait_for_load_state("networkidle")
    shoot(page, "09-admin-dashboard", "/admin/")
    shoot(page, "10-admin-requests", "/admin/requests")
    shoot(page, "11-admin-request", f"/admin/requests/{1}")
    shoot(page, "12-admin-courses", "/admin/courses")
    shoot(page, "13-admin-groups", "/admin/courses/1/groups")
    shoot(page, "14-admin-enrolments", "/admin/courses/1/enrolments")
    shoot(page, "15-admin-materials", "/admin/courses/1/materials")
    shoot(page, "16-admin-audit", "/admin/audit")

    # desktop views for the layout review
    page.set_viewport_size({"width": 1280, "height": 900})
    for name, url in [
        ("20-home-desktop", "/"),
        ("21-courses-desktop", "/courses"),
        ("22-course-desktop", "/courses/fullstack-web"),
        ("23-dashboard-desktop", "/admin/"),
        ("24-request-desktop", "/admin/requests/1"),
    ]:
        page.goto(BASE + url, wait_until="networkidle")
        path = OUT / f"{name}.png"
        page.screenshot(path=str(path), full_page=True)
        results.append({"name": name, "url": url, "width": 1280, "file": str(path)})
        print(f"{name:<26} 1280px")

    # dark mode spot check
    ctx2 = browser.new_context(locale="ar-EG", viewport={"width": 390, "height": 844}, color_scheme="dark")
    dark = ctx2.new_page()
    shoot(dark, "30-home-dark", "/")
    shoot(dark, "31-course-dark", "/courses/fullstack-web")

    print("\nconsole errors:", errors[:10] if errors else "none")
    (OUT / "report.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    browser.close()
