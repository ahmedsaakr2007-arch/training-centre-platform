# Design notes — what was studied, what was borrowed, what was not

Build: training-centre platform, 19 Dec 2026.
Rule from the brief: find strong real examples in this vertical for layout and wording, do not copy assets or branding.

## What was studied (live pages, 19 Dec 2026)

1. **أكاديمية الحوكمة — جدول الدورات القادمة** (governanceacademy.sa/ar/TrainingProgram/Upcoming_Online)
   Course cards with city, start and end dates, time window, total hours, price and an instalment badge; the page
   opens with "برامج معتمدة بمواعيد محدّدة ومقاعد محدودة — اختر الموعد الذي يناسبك وسجّل مباشرة".
2. **الأكاديمية الدولية للتدريب والتنمية (IATD) — جدول الدورات القادمة** (iatdegy.com/lectures)
   A table of upcoming groups: course, branch, address, price, start date, and a booking button; a short
   explanation of what the table shows; a fallback line for when no date is open near you
   ("سجّل بياناتك في استمارة التسجيل وسيتواصل معك فريق الأكاديمية").
3. **مركز خبراء التقنية — الدورات المتاحة** (tecenters.com/courses)
   Date ranges grouped per run ("24–28 يناير 2027 · في الخبر"), duration and hours in a compact meta line,
   "التفاصيل" and "سجل" per row, plus an empty-state that offers to notify you when a date opens.
4. **NCVE / Monarch / Real Estate Training Academy — enrolment pages** (English)
   The "pick your course → see dates → enrol online" pattern, and a single-page form with numbered steps.

## What was borrowed (patterns only)

- **Course card fields** as the industry presents them: duration, hours, start date, fee, attendance mode —
  shown on the card, not hidden in the detail page.
- **"مقاعد محدودة" as a concrete number**, not a slogan: every group shows seats left, computed server-side.
- **A schedule-by-group table** on the course page (name, days and times, mode, seats), which is how these
  centres present their intakes.
- **Enrolment as a short, numbered form** (details → level → group → confirm), ending in a reference number.
- **Wording** close to the vertical's own: "سجّل طلبك", "متابعة طلبي", "المركز بيراجع الطلب ويأكد المجموعة",
  "فاضل X مقعد". Written fresh; no sentence was copied.
- **An empty state that offers an alternative** when no group is open (here: "رشّحوا لي مجموعة").

## What was deliberately not copied

- No logos, icons, colours, illustrations, fonts, photos or code from those sites. Our palette
  (terracotta `#7a2e28`, deep teal `#1d5a4f`, warm sand `#faf6f0`) is not theirs.
- No copied marketing claims, no testimonials, no "معتمد" / accreditation badges — this is a demo tenant and
  inventing accreditation would be a false claim.
- No prices or schedules modelled on a real centre's published data; the demo data is invented.

## Design decisions in the build

- **Mobile first at 390px**: single column, 44px minimum tap targets, sticky enrolment bar on the course page,
  tables that turn into labelled cards on small screens.
- **RTL from the ground up**: `dir="rtl"`, logical properties (`margin-inline`, `inset-inline`), Arabic font
  (IBM Plex Sans Arabic, OFL) served locally, Arabic month names and numbers formatted for Arabic reading.
- **Contrast in light and dark**: a `prefers-color-scheme: dark` palette, both checked in screenshots.
- **No client-side trust**: the UI shows what the server computed (seats, level, status). No score, price,
  capacity or role is read from the DOM.
- **Honest data, quiet chrome**: no banner announces the build as a trial. The seed carries the truth instead:
  identities are role labels, phone numbers use an unallocated prefix, emails are example.com, and every photo is
  openly licensed and listed in CREDITS.

## Before the public deploy

- **Admin login lockout**: the login is rate limited per address and per username-plus-address, but there is no
  per-account lockout with a cool-off. Add one before the site takes real traffic, and decide how the owner
  recovers a locked account (a time-based cool-off is the simple answer).
- **Photo swaps to confirm with the owner**: the Figma course uses sketched wireframes rather than a Figma screen,
  and the SQL course uses SQL code rather than a table view. Both honestly show the subject; swap only on request.
- **Bookings are stored, not thrown away**: the enrolment route writes the request to the database in one
  transaction (group rules, one live request per phone per course) and hands back an unguessable reference. The
  reference plus the phone number finds it from any device, which is what the tracking page promises. A forwarded
  receipt link still shows only the reference and the course; the name, phone and email come from the lookup.
- **No online password reset on the public build**: the free host has no mail service, so there is nothing to
  deliver a reset link with. `PASSWORD_RESET_ONLINE=0` in that deployment's WSGI file turns the flow off: the
  sign-in page says to call the centre instead, and the forgot page explains the same thing and never prints a
  link. The review build keeps the printed link (`PASSWORD_RESET_ONLINE` defaults to on) as a demo aid only.
  Turning it on for real needs a mail provider and a token that is never shown on screen.
- **Review path is obscurity, not access control**: the review build is protected by an unguessable path and
  noindex. It holds demo rows only. If real student data ever lands there, it needs real authentication.
