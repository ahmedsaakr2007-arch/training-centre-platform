# Security pass — before hand-over

Build: training-centre platform (private review build), 19 Dec 2026.
Scope: the whole app as delivered. Nothing is deployed; no real data exists in the build.

## How it was checked

1. `python -m pytest -q` — 101 automated test cases (89 test functions, some parametrised) (`tests/`), including the rules below.
2. Manual pass over every route with the dev server: unauthenticated, as instructor, as admin.
3. Static scan of the source for secrets, dynamic SQL and client-side trust.
4. Screenshot pass at 390px and 1280px, plus dark mode, checking layout and console errors.

## The checklist (12 points) and where it stands

| # | Requirement | Status | Where |
|---|---|---|---|
| 1 | Sessions expire; cookies HttpOnly + Secure + SameSite | Done | `app/security.py`, `app/config.py`. Admin/instructor: **30 min idle**, **8 h absolute**; student portal: **45 min** from the lookup. Cookies `HttpOnly`, `SameSite=Lax`, `Secure` by default in production. Idle is refreshed by each request, the absolute cap is not. All three are env-tunable (`SESSION_IDLE_MINUTES`, `SESSION_MAX_HOURS`, `STUDENT_SESSION_MINUTES`) so a tester can shorten them; tests `test_session_expires_after_idle_timeout`, `test_absolute_session_cap`, `test_idle_timeout_is_configurable`. |
| 2 | No secrets in frontend or repo; server env vars only; `.env` gitignored | Done | `SECRET_KEY` from env; app refuses to start in production without it. `.env.example` has no values. `test_no_secrets_committed` scans the tree. |
| 3 | Force HTTPS | Done at app level | `SESSION_COOKIE_SECURE=1` and HSTS sent when the request is HTTPS. TLS itself is the host/proxy's job (documented in README). |
| 4 | Passwords hashed (Argon2id or bcrypt) | Done | Argon2id via `argon2-cffi`; `test_password_hash_is_argon2`. |
| 5 | Each user sees/edits only their own data | Done | Instructors are scoped to their own courses on every route and on export (`assert_course_access`, `course_scope`); students only see their own request after reference + phone. |
| 6 | Server-side input validation | Done | `app/validators.py` for every field (type, length, allowed values, HTML rejected). Placement score computed server-side. |
| 7 | Parameterised queries only | Done | Every statement uses `?` placeholders; `test_sql_is_parameterised` fails on f-string SQL. |
| 8 | Rate limiting on login, signup, password reset | Done (login + enrolment + lookup) | Login: 5 failures per user+IP / 15 min, 20 per IP / 15 min, counter cleared on success. Enrolment: 6 per IP / hour. Student lookup: 10 per IP / 15 min. There is no signup or password-reset flow to limit. |
| 9 | Admin pages locked to admins, checked server-side | Done | `@admin_required` on every `/admin` route (including the CSV export), role checks for admin-only pages. |
| 10 | Debug off; no technical detail in errors | Done | `debug=False`, custom 400/401/403/404/413/429/500 pages, exceptions logged server-side only; `test_500_page_hides_details`. |
| 11 | Audit and update vulnerable dependencies | Partly | Pinned versions (`Flask 3.1.3`, `argon2-cffi 25.1.0`); `pip-audit` could not be run in this sandbox — recommended on their side before any deploy. |
| 12 | Test it all and report | Done | `tests/` + this file + the delivery report. |

## The three things that matter here (from the brief)

**A student cannot register into a full or wrong group.**
- Group must belong to the course (`create_request`), must be open, and `approved + pending < capacity`.
- The check runs inside `BEGIN IMMEDIATE` in the same transaction as the insert, so two people cannot take the last seat.
- Approval re-checks capacity excluding the request's own reservation (`approve_request`).
- Tests: `test_full_group_rejected`, `test_closed_group_rejected`, `test_group_from_another_course_rejected`,
  `test_approval_into_full_group_is_refused`.

**An admin route is not reachable without the role.**
- Every `/admin` route is wrapped; instructors are limited to their own courses; POSTs require a CSRF token.
- Tests: 11 routes checked unauthenticated, 3 POSTs checked unauthenticated, 5 instructor-scoping tests,
  CSRF test, idle-timeout and absolute-timeout tests.

**An export cannot hand out another course's list.**
- The CSV is built from `enrolments` filtered by `course_id`, with the course loaded and access-checked first.
- Tests: `test_export_is_scoped_to_one_course` (asserts other courses' students are absent),
  `test_instructor_cannot_open_another_course` (403 on the export), `test_export_is_audited`.

## Other hardening in the build

- CSRF token on every POST (session-bound, `hmac.compare_digest`).
- CSP (`default-src 'self'`, no inline script/style), `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy`,
  `Permissions-Policy`, `Cross-Origin-Opener-Policy`; `no-store` on admin and student pages.
- Uploads: extension whitelist + magic-byte check + 5 MB cap; stored outside the web root with random names;
  downloads only through a route that re-checks the student's approved enrolment.
- Login rotates the session (no session fixation) and uses a dummy hash for unknown users (no timing oracle).
- Generic login error message; audit log for logins, reviews, exports, uploads, course edits.
- IP addresses are stored as short salted hashes, not raw.
- Client identity comes from the socket unless a proxy boundary is configured
  (`TRUST_PROXY`/`PROXY_HOPS`), and then only from the rightmost untrusted hop; a forged
  `X-Forwarded-For` changes nothing when the boundary is off. HSTS is sent only over TLS.
  Verified by `test_forwarded_for_is_ignored_without_a_proxy_boundary`,
  `test_forwarded_for_is_honoured_only_with_the_proxy_configured`,
  `test_hsts_requires_the_proxy_boundary_and_https` and `test_hsts_absent_without_proxy_or_tls`.
- Phone numbers are masked in every list and in the CSV export (`019****0001`) via `MASK_PHONES`
  (on by default in this demo build; `MASK_PHONES=0` for real use). Validation is unchanged.
- Fonts ship with their licence: `app/static/fonts/OFL.txt` and `NOTICE.txt`, asserted by a test.

## Known limits / open items

- **No deploy yet**, so TLS, proxy headers and `SESSION_COOKIE_SECURE` are only configured, not proven in production.
- **Dependency audit** (`pip-audit`) not run here; run it on their side.
- **Backups** of the SQLite file are an operational task for whoever hosts it (documented in the README).
- **No email/SMS**, so "reset password" and notification flows don't exist yet; when they're added they need the
  same rate limits and token rules.
- **CSV only**; if they need true `.xlsx` later, that's a small addition, not a redesign.
