-- Training-centre platform schema (SQLite).
-- All student data in the review build is synthetic.

CREATE TABLE IF NOT EXISTS admins (
    id              INTEGER PRIMARY KEY,
    username        TEXT    NOT NULL UNIQUE,
    password_hash   TEXT    NOT NULL,
    full_name       TEXT    NOT NULL,
    role            TEXT    NOT NULL CHECK (role IN ('admin', 'instructor')),
    created_at      TEXT    NOT NULL DEFAULT (datetime('now')),
    last_login_at   TEXT
);

CREATE TABLE IF NOT EXISTS accounts (
    id            INTEGER PRIMARY KEY,
    email         TEXT    NOT NULL UNIQUE,
    password_hash TEXT    NOT NULL,
    full_name     TEXT    NOT NULL,
    phone         TEXT    NOT NULL DEFAULT '',
    created_at    TEXT    NOT NULL DEFAULT (datetime('now')),
    last_login_at TEXT,
    reset_hash    TEXT,
    reset_expires TEXT
);

CREATE TABLE IF NOT EXISTS courses (
    id              INTEGER PRIMARY KEY,
    slug            TEXT    NOT NULL UNIQUE,
    title           TEXT    NOT NULL,
    category        TEXT    NOT NULL,
    summary         TEXT    NOT NULL,
    description     TEXT    NOT NULL,
    mode            TEXT    NOT NULL CHECK (mode IN ('online', 'onsite', 'hybrid')),
    duration_weeks  INTEGER NOT NULL CHECK (duration_weeks BETWEEN 1 AND 52),
    hours_total     INTEGER NOT NULL CHECK (hours_total BETWEEN 1 AND 600),
    fee_egp         INTEGER NOT NULL CHECK (fee_egp >= 0),
    start_date      TEXT    NOT NULL,
    level           TEXT    NOT NULL,
    instructor_id   INTEGER REFERENCES admins (id) ON DELETE SET NULL,
    instructor_name TEXT    NOT NULL,
    cover_image     TEXT    NOT NULL,
    is_published    INTEGER NOT NULL DEFAULT 1 CHECK (is_published IN (0, 1)),
    created_at      TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS modules (
    id          INTEGER PRIMARY KEY,
    course_id   INTEGER NOT NULL REFERENCES courses (id) ON DELETE CASCADE,
    position    INTEGER NOT NULL,
    title       TEXT    NOT NULL,
    hours       INTEGER NOT NULL CHECK (hours BETWEEN 1 AND 120),
    topics      TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS groups (
    id              INTEGER PRIMARY KEY,
    course_id       INTEGER NOT NULL REFERENCES courses (id) ON DELETE CASCADE,
    name            TEXT    NOT NULL,
    mode            TEXT    NOT NULL CHECK (mode IN ('online', 'onsite', 'hybrid')),
    schedule_text   TEXT    NOT NULL,
    capacity        INTEGER NOT NULL CHECK (capacity BETWEEN 1 AND 60),
    is_open         INTEGER NOT NULL DEFAULT 1 CHECK (is_open IN (0, 1)),
    instructor_name TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS requests (
    id                INTEGER PRIMARY KEY,
    course_id         INTEGER NOT NULL REFERENCES courses (id) ON DELETE CASCADE,
    group_id          INTEGER REFERENCES groups (id) ON DELETE SET NULL,
    full_name         TEXT    NOT NULL,
    phone             TEXT    NOT NULL,
    email             TEXT,
    level_choice      TEXT    NOT NULL,
    placement_score   INTEGER NOT NULL,
    placement_level   TEXT    NOT NULL,
    preferred_mode    TEXT    NOT NULL,
    notes             TEXT,
    status            TEXT    NOT NULL DEFAULT 'new'
                      CHECK (status IN ('new', 'contacted', 'approved', 'rejected')),
    reference         TEXT    NOT NULL UNIQUE,
    created_at        TEXT    NOT NULL DEFAULT (datetime('now')),
    reviewed_at       TEXT,
    reviewed_by       INTEGER REFERENCES admins (id) ON DELETE SET NULL,
    admin_note        TEXT,
    ip_hash           TEXT,
    account_id        INTEGER REFERENCES accounts (id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS enrolments (
    id          INTEGER PRIMARY KEY,
    request_id  INTEGER NOT NULL UNIQUE REFERENCES requests (id) ON DELETE CASCADE,
    course_id   INTEGER NOT NULL REFERENCES courses (id) ON DELETE CASCADE,
    group_id    INTEGER NOT NULL REFERENCES groups (id) ON DELETE RESTRICT,
    created_at  TEXT    NOT NULL DEFAULT (datetime('now')),
    created_by  INTEGER REFERENCES admins (id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS materials (
    id          INTEGER PRIMARY KEY,
    course_id   INTEGER NOT NULL REFERENCES courses (id) ON DELETE CASCADE,
    kind        TEXT    NOT NULL CHECK (kind IN ('link', 'file')),
    title       TEXT    NOT NULL,
    url         TEXT,
    file_name   TEXT,
    stored_name TEXT,
    mime_type   TEXT,
    byte_size   INTEGER,
    is_visible  INTEGER NOT NULL DEFAULT 1 CHECK (is_visible IN (0, 1)),
    created_at  TEXT    NOT NULL DEFAULT (datetime('now')),
    created_by  INTEGER REFERENCES admins (id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS audit_log (
    id       INTEGER PRIMARY KEY,
    actor    TEXT    NOT NULL,
    action   TEXT    NOT NULL,
    target   TEXT,
    detail   TEXT,
    ip_hash  TEXT,
    ts       TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS rate_events (
    id      INTEGER PRIMARY KEY,
    bucket  TEXT NOT NULL,
    ts      REAL NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_requests_course   ON requests (course_id, status);
CREATE INDEX IF NOT EXISTS idx_requests_created  ON requests (created_at);
CREATE INDEX IF NOT EXISTS idx_groups_course     ON groups (course_id);
CREATE INDEX IF NOT EXISTS idx_enrolments_group  ON enrolments (group_id);
CREATE INDEX IF NOT EXISTS idx_materials_course  ON materials (course_id);
CREATE INDEX IF NOT EXISTS idx_modules_course    ON modules (course_id, position);
CREATE INDEX IF NOT EXISTS idx_rate_bucket       ON rate_events (bucket, ts);
CREATE INDEX IF NOT EXISTS idx_audit_ts          ON audit_log (ts);
