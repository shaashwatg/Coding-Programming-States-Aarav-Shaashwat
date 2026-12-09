"""
Versioned database schema ("migrations").

The schema version is stored in SQLite's built-in ``PRAGMA user_version``.
On start-up, every migration newer than the file's version runs once, inside
a transaction, in order. Shipping version 1.1 of ServeSync with a new column
therefore upgrades an organization's existing data file instead of deleting
it — the same technique professional frameworks (Django, Rails, Flyway) use.

Rule: a released migration is never edited. Changes go in a *new* migration,
which is why the CHECK lists below are literal snapshots rather than being
generated from the Python enums. ``tests/test_database.py`` verifies the two
stay in sync.
"""

from __future__ import annotations

import logging
import sqlite3
from dataclasses import dataclass

from servesync.config import DEFAULT_VOLUNTEER_HOUR_VALUE
from servesync.core.errors import DataStoreError
from servesync.data.database import Database, translate_sqlite_errors

logger = logging.getLogger(__name__)

_NOW = "(strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime'))"


@dataclass(frozen=True, slots=True)
class Migration:
    """One step of the schema's history: a version number, what it changes, and the SQL that does it."""

    version: int
    description: str
    sql: str


_V1_INITIAL_SCHEMA = f"""
-- ---------------------------------------------------------------- settings
CREATE TABLE app_settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
) WITHOUT ROWID;

INSERT INTO app_settings (key, value) VALUES
    ('organization_name',    'My Nonprofit'),
    ('volunteer_hour_value', '{DEFAULT_VOLUNTEER_HOUR_VALUE:.2f}'),
    ('ui_font_scale',        '1.0'),
    ('ui_theme',             'LIGHT');

-- ------------------------------------------------------------------ skills
CREATE TABLE skills (
    skill_id INTEGER PRIMARY KEY,
    name     TEXT NOT NULL COLLATE NOCASE UNIQUE
             CHECK (length(name) BETWEEN 1 AND 40)
);

-- -------------------------------------------------------------- volunteers
CREATE TABLE volunteers (
    volunteer_id            INTEGER PRIMARY KEY,
    first_name              TEXT NOT NULL CHECK (length(first_name) BETWEEN 1 AND 50),
    last_name               TEXT NOT NULL CHECK (length(last_name) BETWEEN 1 AND 50),
    email                   TEXT NOT NULL COLLATE NOCASE UNIQUE,
    phone                   TEXT NOT NULL CHECK (length(phone) = 10),
    birth_date              TEXT NOT NULL,
    joined_on               TEXT NOT NULL,
    status                  TEXT NOT NULL
                            CHECK (status IN ('APPLICANT', 'ACTIVE', 'INACTIVE')),
    recruitment_source      TEXT NOT NULL
                            CHECK (recruitment_source IN ('WEBSITE', 'REFERRAL', 'SOCIAL_MEDIA',
                                   'SCHOOL', 'COMMUNITY_EVENT', 'PARTNER_ORG', 'OTHER')),
    emergency_contact_name  TEXT NOT NULL DEFAULT '',
    emergency_contact_phone TEXT NOT NULL DEFAULT ''
                            CHECK (emergency_contact_phone = '' OR length(emergency_contact_phone) = 10),
    notes                   TEXT NOT NULL DEFAULT '',
    created_at              TEXT NOT NULL DEFAULT {_NOW},
    updated_at              TEXT NOT NULL DEFAULT {_NOW}
);
CREATE INDEX idx_volunteers_status ON volunteers (status);
CREATE INDEX idx_volunteers_name   ON volunteers (last_name COLLATE NOCASE, first_name COLLATE NOCASE);

CREATE TABLE volunteer_skills (
    volunteer_id INTEGER NOT NULL REFERENCES volunteers (volunteer_id) ON DELETE CASCADE,
    skill_id     INTEGER NOT NULL REFERENCES skills (skill_id) ON DELETE CASCADE,
    PRIMARY KEY (volunteer_id, skill_id)
) WITHOUT ROWID;
CREATE INDEX idx_volunteer_skills_skill ON volunteer_skills (skill_id);

CREATE TABLE volunteer_availability (
    volunteer_id INTEGER NOT NULL REFERENCES volunteers (volunteer_id) ON DELETE CASCADE,
    weekday      INTEGER NOT NULL CHECK (weekday BETWEEN 0 AND 6),
    day_part     TEXT NOT NULL CHECK (day_part IN ('MORNING', 'AFTERNOON', 'EVENING')),
    PRIMARY KEY (volunteer_id, weekday, day_part)
) WITHOUT ROWID;
CREATE INDEX idx_availability_slot ON volunteer_availability (weekday, day_part);

-- ----------------------------------------------------------- opportunities
CREATE TABLE opportunities (
    opportunity_id   INTEGER PRIMARY KEY,
    title            TEXT NOT NULL CHECK (length(title) BETWEEN 3 AND 80),
    description      TEXT NOT NULL CHECK (length(description) BETWEEN 1 AND 1000),
    category         TEXT NOT NULL
                     CHECK (category IN ('FOOD_SECURITY', 'EDUCATION', 'ENVIRONMENT', 'HEALTH',
                            'ANIMAL_WELFARE', 'HOUSING', 'COMMUNITY_EVENTS', 'ADMINISTRATIVE')),
    location         TEXT NOT NULL CHECK (length(location) BETWEEN 1 AND 120),
    coordinator_name TEXT NOT NULL CHECK (length(coordinator_name) BETWEEN 1 AND 80),
    min_age          INTEGER NOT NULL CHECK (min_age BETWEEN 14 AND 99),
    status           TEXT NOT NULL CHECK (status IN ('DRAFT', 'OPEN', 'CLOSED')),
    created_at       TEXT NOT NULL DEFAULT {_NOW},
    updated_at       TEXT NOT NULL DEFAULT {_NOW}
);
CREATE INDEX idx_opportunities_status ON opportunities (status);

CREATE TABLE opportunity_skills (
    opportunity_id INTEGER NOT NULL REFERENCES opportunities (opportunity_id) ON DELETE CASCADE,
    skill_id       INTEGER NOT NULL REFERENCES skills (skill_id) ON DELETE CASCADE,
    PRIMARY KEY (opportunity_id, skill_id)
) WITHOUT ROWID;

-- ------------------------------------------------------------------ shifts
CREATE TABLE shifts (
    shift_id       INTEGER PRIMARY KEY,
    opportunity_id INTEGER NOT NULL REFERENCES opportunities (opportunity_id) ON DELETE CASCADE,
    starts_at      TEXT NOT NULL,
    ends_at        TEXT NOT NULL,
    capacity       INTEGER NOT NULL CHECK (capacity BETWEEN 1 AND 500),
    notes          TEXT NOT NULL DEFAULT '',
    created_at     TEXT NOT NULL DEFAULT {_NOW},
    updated_at     TEXT NOT NULL DEFAULT {_NOW},
    CHECK (ends_at > starts_at)
);
CREATE INDEX idx_shifts_opportunity ON shifts (opportunity_id);
CREATE INDEX idx_shifts_starts_at   ON shifts (starts_at);

-- ------------------------------------------------------------- assignments
-- ON DELETE RESTRICT: service history can never be erased by deleting a
-- shift or a volunteer. Leaders archive (Inactive / Closed) instead.
CREATE TABLE assignments (
    assignment_id INTEGER PRIMARY KEY,
    shift_id      INTEGER NOT NULL REFERENCES shifts (shift_id) ON DELETE RESTRICT,
    volunteer_id  INTEGER NOT NULL REFERENCES volunteers (volunteer_id) ON DELETE RESTRICT,
    status        TEXT NOT NULL
                  CHECK (status IN ('SCHEDULED', 'ATTENDED', 'NO_SHOW', 'CANCELLED')),
    hours_served  REAL CHECK (hours_served IS NULL OR (hours_served > 0 AND hours_served <= 12)),
    signed_up_at  TEXT NOT NULL,
    updated_at    TEXT NOT NULL DEFAULT {_NOW},
    UNIQUE (shift_id, volunteer_id),
    CHECK ((status = 'ATTENDED') = (hours_served IS NOT NULL))
);
CREATE INDEX idx_assignments_volunteer ON assignments (volunteer_id);

-- ---------------------------------------------------------------- accounts
CREATE TABLE user_accounts (
    account_id         INTEGER PRIMARY KEY,
    username           TEXT NOT NULL COLLATE NOCASE UNIQUE,
    password_hash      TEXT NOT NULL,
    role               TEXT NOT NULL CHECK (role IN ('ADMIN', 'COORDINATOR', 'VOLUNTEER')),
    volunteer_id       INTEGER UNIQUE REFERENCES volunteers (volunteer_id) ON DELETE CASCADE,
    is_active          INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    failed_login_count INTEGER NOT NULL DEFAULT 0 CHECK (failed_login_count >= 0),
    locked_until       TEXT,
    last_login_at      TEXT,
    created_at         TEXT NOT NULL DEFAULT {_NOW},
    CHECK ((role = 'VOLUNTEER') = (volunteer_id IS NOT NULL))
);

-- ------------------------------------------------------------------- views
-- Reporting views keep aggregate SQL in one tested place.
CREATE VIEW shift_fill AS
SELECT s.shift_id,
       s.capacity,
       COUNT(a.assignment_id) AS filled
FROM shifts AS s
LEFT JOIN assignments AS a
       ON a.shift_id = s.shift_id AND a.status <> 'CANCELLED'
GROUP BY s.shift_id;

CREATE VIEW volunteer_participation AS
SELECT v.volunteer_id,
       v.first_name || ' ' || v.last_name                                    AS full_name,
       v.status,
       ROUND(COALESCE(SUM(CASE WHEN a.status = 'ATTENDED' THEN a.hours_served END), 0), 2)
                                                                              AS total_hours,
       COUNT(CASE WHEN a.status = 'ATTENDED'  THEN 1 END)                    AS shifts_attended,
       COUNT(CASE WHEN a.status = 'NO_SHOW'   THEN 1 END)                    AS no_shows,
       COUNT(CASE WHEN a.status = 'CANCELLED' THEN 1 END)                    AS cancellations,
       COUNT(CASE WHEN a.status = 'SCHEDULED'
                   AND s.starts_at >= strftime('%Y-%m-%dT%H:%M', 'now', 'localtime')
                  THEN 1 END)                                                 AS upcoming_shifts,
       MAX(CASE WHEN a.status = 'ATTENDED' THEN substr(s.starts_at, 1, 10) END)
                                                                              AS last_served_on
FROM volunteers AS v
LEFT JOIN assignments AS a ON a.volunteer_id = v.volunteer_id
LEFT JOIN shifts      AS s ON s.shift_id = a.shift_id
GROUP BY v.volunteer_id;
"""

#: Ordered list of every schema change. Append new migrations; never edit old ones.
_V2_STORIES_AND_MISSION = """
-- Version 2: programs can link a story video, and the organization records
-- its mission statement for the home screen.
ALTER TABLE opportunities ADD COLUMN story_video_url TEXT NOT NULL DEFAULT ''
    CHECK (story_video_url = '' OR story_video_url LIKE 'http%');

INSERT INTO app_settings (key, value) VALUES ('mission_statement', '')
    ON CONFLICT (key) DO NOTHING;
"""

_ACCESS_CODES = "'STEP_FREE', 'SEATED', 'TRANSIT', 'QUIET', 'NO_COST', 'REMOTE'"

_V3_INCLUSION = f"""
-- The name a volunteer goes by, and pronouns they choose to share (both optional).
ALTER TABLE volunteers ADD COLUMN preferred_name TEXT NOT NULL DEFAULT ''
    CHECK (length(preferred_name) <= 50);
ALTER TABLE volunteers ADD COLUMN pronouns TEXT NOT NULL DEFAULT ''
    CHECK (length(pronouns) <= 30);

-- What a volunteer needs, and what a program offers, share one vocabulary.
CREATE TABLE volunteer_access_needs (
    volunteer_id INTEGER NOT NULL REFERENCES volunteers (volunteer_id) ON DELETE CASCADE,
    need         TEXT NOT NULL CHECK (need IN ({_ACCESS_CODES})),
    PRIMARY KEY (volunteer_id, need)
) WITHOUT ROWID;

CREATE TABLE opportunity_access_features (
    opportunity_id INTEGER NOT NULL REFERENCES opportunities (opportunity_id) ON DELETE CASCADE,
    feature        TEXT NOT NULL CHECK (feature IN ({_ACCESS_CODES})),
    PRIMARY KEY (opportunity_id, feature)
) WITHOUT ROWID;

-- Comfort settings follow the person (account), not the computer.
CREATE TABLE account_preferences (
    account_id INTEGER NOT NULL REFERENCES user_accounts (account_id) ON DELETE CASCADE,
    key        TEXT NOT NULL CHECK (length(key) BETWEEN 1 AND 40),
    value      TEXT NOT NULL CHECK (length(value) <= 40),
    PRIMARY KEY (account_id, key)
) WITHOUT ROWID;

-- Totals now show the name people go by.
DROP VIEW volunteer_participation;
CREATE VIEW volunteer_participation AS
SELECT v.volunteer_id,
       COALESCE(NULLIF(v.preferred_name, ''), v.first_name) || ' ' || v.last_name AS full_name,
       v.status,
       ROUND(COALESCE(SUM(CASE WHEN a.status = 'ATTENDED' THEN a.hours_served END), 0), 2)
                                                                              AS total_hours,
       COUNT(CASE WHEN a.status = 'ATTENDED'  THEN 1 END)                    AS shifts_attended,
       COUNT(CASE WHEN a.status = 'NO_SHOW'   THEN 1 END)                    AS no_shows,
       COUNT(CASE WHEN a.status = 'CANCELLED' THEN 1 END)                    AS cancellations,
       COUNT(CASE WHEN a.status = 'SCHEDULED'
                   AND s.starts_at >= strftime('%Y-%m-%dT%H:%M', 'now', 'localtime')
                  THEN 1 END)                                                 AS upcoming_shifts,
       MAX(CASE WHEN a.status = 'ATTENDED' THEN substr(s.starts_at, 1, 10) END)
                                                                              AS last_served_on
FROM volunteers AS v
LEFT JOIN assignments AS a ON a.volunteer_id = v.volunteer_id
LEFT JOIN shifts      AS s ON s.shift_id = a.shift_id
GROUP BY v.volunteer_id;
"""

_V4_REFERRALS_AND_GOALS = """
-- Who referred a volunteer (the channel alone can't say who to thank).
ALTER TABLE volunteers ADD COLUMN referred_by TEXT NOT NULL DEFAULT ''
    CHECK (length(referred_by) <= 101);

-- A personal service-hours goal: both parts or neither.
ALTER TABLE volunteers ADD COLUMN hour_goal INTEGER
    CHECK (hour_goal IS NULL OR hour_goal BETWEEN 1 AND 2000);
ALTER TABLE volunteers ADD COLUMN hour_goal_due TEXT;
"""

_V5_IMPACT_AND_CERTIFICATIONS = """
-- Results, not just hours: each program names what it measures; each shift records how much.
ALTER TABLE opportunities ADD COLUMN impact_unit TEXT NOT NULL DEFAULT ''
    CHECK (length(impact_unit) <= 40);
ALTER TABLE shifts ADD COLUMN impact_amount INTEGER
    CHECK (impact_amount IS NULL OR impact_amount BETWEEN 0 AND 1000000);

-- Certifications a volunteer holds (leaders record them) and those a program requires.
CREATE TABLE volunteer_certifications (
    volunteer_id INTEGER NOT NULL REFERENCES volunteers (volunteer_id) ON DELETE CASCADE,
    name         TEXT NOT NULL CHECK (length(name) BETWEEN 2 AND 60),
    expires_on   TEXT NOT NULL,
    PRIMARY KEY (volunteer_id, name)
) WITHOUT ROWID;

CREATE TABLE opportunity_certifications (
    opportunity_id INTEGER NOT NULL REFERENCES opportunities (opportunity_id) ON DELETE CASCADE,
    name           TEXT NOT NULL CHECK (length(name) BETWEEN 2 AND 60),
    PRIMARY KEY (opportunity_id, name)
) WITHOUT ROWID;
"""

_V6_ROLES_WAITLIST_CREDENTIALS = """
-- Roles within a shift (Registration x2, Water station x6), each with its own capacity and an
-- optional skill. An empty name is the shift's general role, shown as "General" in either language.
-- A shift's capacity is always the sum of its roles' capacities (kept by the service layer).
CREATE TABLE shift_roles (
    role_id        INTEGER PRIMARY KEY,
    shift_id       INTEGER NOT NULL REFERENCES shifts (shift_id) ON DELETE CASCADE,
    name           TEXT NOT NULL COLLATE NOCASE CHECK (length(name) <= 40),
    capacity       INTEGER NOT NULL CHECK (capacity BETWEEN 1 AND 500),
    required_skill TEXT NOT NULL DEFAULT '' CHECK (length(required_skill) <= 40),
    position       INTEGER NOT NULL DEFAULT 0 CHECK (position >= 0),
    UNIQUE (shift_id, name)
);
CREATE INDEX idx_shift_roles_shift ON shift_roles (shift_id);

-- Every existing shift gets one general role holding its whole capacity.
INSERT INTO shift_roles (shift_id, name, capacity) SELECT shift_id, '', capacity FROM shifts;

-- Each sign-up fills one role of its shift.
ALTER TABLE assignments ADD COLUMN role_id INTEGER REFERENCES shift_roles (role_id) ON DELETE RESTRICT;
UPDATE assignments
SET role_id = (SELECT r.role_id FROM shift_roles AS r WHERE r.shift_id = assignments.shift_id);
CREATE INDEX idx_assignments_role ON assignments (role_id);

-- A sign-up's role must belong to the same shift (defense in depth behind the service rules).
CREATE TRIGGER assignment_role_same_shift_insert BEFORE INSERT ON assignments
WHEN NEW.role_id IS NOT NULL
 AND (SELECT shift_id FROM shift_roles WHERE role_id = NEW.role_id) IS NOT NEW.shift_id
BEGIN SELECT RAISE(ABORT, 'CHECK constraint failed: role belongs to another shift'); END;
CREATE TRIGGER assignment_role_same_shift_update BEFORE UPDATE OF role_id, shift_id ON assignments
WHEN NEW.role_id IS NOT NULL
 AND (SELECT shift_id FROM shift_roles WHERE role_id = NEW.role_id) IS NOT NEW.shift_id
BEGIN SELECT RAISE(ABORT, 'CHECK constraint failed: role belongs to another shift'); END;

-- Waitlist for full shifts: oldest first. An entry is removed when the person is signed up or leaves.
CREATE TABLE waitlist (
    entry_id     INTEGER PRIMARY KEY,
    shift_id     INTEGER NOT NULL REFERENCES shifts (shift_id) ON DELETE CASCADE,
    volunteer_id INTEGER NOT NULL REFERENCES volunteers (volunteer_id) ON DELETE CASCADE,
    joined_at    TEXT NOT NULL,
    UNIQUE (shift_id, volunteer_id)
);
CREATE INDEX idx_waitlist_shift ON waitlist (shift_id, joined_at);

-- Messages for a volunteer's Home page. The wording is built when shown, in their language.
CREATE TABLE notices (
    notice_id    INTEGER PRIMARY KEY,
    volunteer_id INTEGER NOT NULL REFERENCES volunteers (volunteer_id) ON DELETE CASCADE,
    kind         TEXT NOT NULL CHECK (kind IN ('WAITLIST_PROMOTED')),
    shift_id     INTEGER REFERENCES shifts (shift_id) ON DELETE CASCADE,
    created_at   TEXT NOT NULL,
    dismissed    INTEGER NOT NULL DEFAULT 0 CHECK (dismissed IN (0, 1))
);
CREATE INDEX idx_notices_volunteer ON notices (volunteer_id, dismissed);

-- Certifications and waivers: what kind of document, and when it was issued.
ALTER TABLE volunteer_certifications ADD COLUMN kind TEXT NOT NULL DEFAULT 'CERTIFICATION'
    CHECK (kind IN ('CERTIFICATION', 'WAIVER'));
ALTER TABLE volunteer_certifications ADD COLUMN issued_on TEXT
    CHECK (issued_on IS NULL OR issued_on <= expires_on);
"""

_V7_ANNOUNCEMENTS_AND_CHECK_OUT = """
-- A leader's note to everyone signed up for one program or one shift (exactly one of the two).
CREATE TABLE announcements (
    announcement_id INTEGER PRIMARY KEY,
    opportunity_id  INTEGER REFERENCES opportunities (opportunity_id) ON DELETE CASCADE,
    shift_id        INTEGER REFERENCES shifts (shift_id) ON DELETE CASCADE,
    body            TEXT NOT NULL CHECK (length(body) BETWEEN 1 AND 500),
    posted_by       TEXT NOT NULL CHECK (length(posted_by) BETWEEN 1 AND 80),
    posted_at       TEXT NOT NULL,
    CHECK ((opportunity_id IS NULL) <> (shift_id IS NULL))
);
CREATE INDEX idx_announcements_opportunity ON announcements (opportunity_id);
CREATE INDEX idx_announcements_shift ON announcements (shift_id);

-- The kiosk records arrival and departure times; hours are worked out from them.
ALTER TABLE assignments ADD COLUMN checked_in_at TEXT;
ALTER TABLE assignments ADD COLUMN checked_out_at TEXT
    CHECK (checked_out_at IS NULL OR (checked_in_at IS NOT NULL AND checked_out_at >= checked_in_at));
"""

_V8_ISSUED_DOCUMENTS = """
-- Every service-hours record and milestone certificate saved as a PDF gets a short code,
-- so a school or employer can ask the organization to confirm it is genuine.
CREATE TABLE issued_documents (
    code         TEXT PRIMARY KEY CHECK (length(code) = 8),
    kind         TEXT NOT NULL CHECK (kind IN ('SERVICE_RECORD', 'MILESTONE')),
    volunteer_id INTEGER NOT NULL REFERENCES volunteers (volunteer_id) ON DELETE CASCADE,
    period_start TEXT,
    period_end   TEXT,
    hours        REAL NOT NULL CHECK (hours >= 0),
    milestone    INTEGER CHECK (milestone IS NULL OR milestone IN (25, 50, 100)),
    issued_at    TEXT NOT NULL,
    issued_by    TEXT NOT NULL CHECK (length(issued_by) BETWEEN 1 AND 80),
    CHECK ((kind = 'MILESTONE') = (milestone IS NOT NULL))
) WITHOUT ROWID;
CREATE INDEX idx_issued_documents_volunteer ON issued_documents (volunteer_id);
"""

_V9_CHANGE_LOG_AND_PRIVACY = """
-- Who changed what, and when. Stored as codes (action, record type, field names), so the
-- history reads in either language. Rows are only ever added.
CREATE TABLE change_log (
    change_id  INTEGER PRIMARY KEY,
    changed_at TEXT NOT NULL,
    changed_by TEXT NOT NULL CHECK (length(changed_by) BETWEEN 1 AND 80),
    action     TEXT NOT NULL CHECK (action IN ('ADDED', 'CHANGED', 'REMOVED', 'STATUS', 'IMPORTED',
                                               'RESTORED', 'ANONYMIZED', 'REQUESTED')),
    entity     TEXT NOT NULL CHECK (entity IN ('VOLUNTEER', 'PROGRAM', 'SHIFT', 'SIGN_UP', 'ACCOUNT',
                                               'SETTINGS', 'DATA')),
    entity_id  INTEGER,
    label      TEXT NOT NULL DEFAULT '' CHECK (length(label) <= 160),
    details    TEXT NOT NULL DEFAULT '' CHECK (length(details) <= 500)
);
CREATE INDEX idx_change_log_time ON change_log (changed_at);

-- A volunteer's request to have their personal details removed.
CREATE TABLE deletion_requests (
    request_id   INTEGER PRIMARY KEY,
    volunteer_id INTEGER NOT NULL REFERENCES volunteers (volunteer_id) ON DELETE CASCADE,
    requested_at TEXT NOT NULL,
    reason       TEXT NOT NULL DEFAULT '' CHECK (length(reason) <= 500),
    status       TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'COMPLETED', 'DECLINED')),
    handled_by   TEXT,
    handled_at   TEXT,
    response     TEXT NOT NULL DEFAULT '' CHECK (length(response) <= 500)
);
CREATE UNIQUE INDEX idx_one_open_request ON deletion_requests (volunteer_id) WHERE status = 'PENDING';
"""

_V10_ENGAGEMENT = """
-- Service done outside a scheduled shift (an off-site errand, a phone bank from home),
-- reported by the volunteer and approved or declined by a leader.
CREATE TABLE hour_logs (
    log_id         INTEGER PRIMARY KEY,
    volunteer_id   INTEGER NOT NULL REFERENCES volunteers (volunteer_id) ON DELETE CASCADE,
    opportunity_id INTEGER REFERENCES opportunities (opportunity_id) ON DELETE SET NULL,
    served_on      TEXT NOT NULL,
    hours          REAL NOT NULL CHECK (hours > 0 AND hours <= 24),
    description    TEXT NOT NULL CHECK (length(description) BETWEEN 1 AND 300),
    status         TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'APPROVED', 'DECLINED')),
    submitted_at   TEXT NOT NULL,
    reviewed_by    TEXT,
    reviewed_at    TEXT,
    response       TEXT NOT NULL DEFAULT '' CHECK (length(response) <= 300)
);
CREATE INDEX idx_hour_logs_volunteer ON hour_logs (volunteer_id);
CREATE INDEX idx_hour_logs_status ON hour_logs (status);

-- How a shift went, from the volunteer who served it (one rating per sign-up).
CREATE TABLE shift_feedback (
    assignment_id INTEGER PRIMARY KEY REFERENCES assignments (assignment_id) ON DELETE CASCADE,
    rating        INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comment       TEXT NOT NULL DEFAULT '' CHECK (length(comment) <= 500),
    submitted_at  TEXT NOT NULL
);

-- The organization's liability waiver, signed by typing one's full name (renewed yearly).
CREATE TABLE waiver_signatures (
    signature_id INTEGER PRIMARY KEY,
    volunteer_id INTEGER NOT NULL REFERENCES volunteers (volunteer_id) ON DELETE CASCADE,
    signed_name  TEXT NOT NULL CHECK (length(signed_name) BETWEEN 2 AND 120),
    signed_at    TEXT NOT NULL,
    waiver_hash  TEXT NOT NULL CHECK (length(waiver_hash) = 16)
);
CREATE INDEX idx_waiver_signatures_volunteer ON waiver_signatures (volunteer_id, signed_at);

-- "I'm still coming": a volunteer's confirmation of an upcoming sign-up.
CREATE TABLE shift_confirmations (
    assignment_id INTEGER PRIMARY KEY REFERENCES assignments (assignment_id) ON DELETE CASCADE,
    confirmed_at  TEXT NOT NULL
);

-- Volunteers who chose to appear on the monthly leaderboard (nobody appears unless they opt in).
CREATE TABLE leaderboard_optins (
    volunteer_id INTEGER PRIMARY KEY REFERENCES volunteers (volunteer_id) ON DELETE CASCADE
);
"""

_V11_GROUPS = """
-- A group that volunteers together (a company team, a youth group, a club), signed up
-- as one entry with a head count. Its people hold spots like individual sign-ups do.
CREATE TABLE group_signups (
    group_id      INTEGER PRIMARY KEY,
    shift_id      INTEGER NOT NULL REFERENCES shifts (shift_id) ON DELETE CASCADE,
    role_id       INTEGER REFERENCES shift_roles (role_id) ON DELETE SET NULL,
    group_name    TEXT NOT NULL CHECK (length(group_name) BETWEEN 1 AND 80),
    contact_name  TEXT NOT NULL CHECK (length(contact_name) BETWEEN 1 AND 80),
    contact_email TEXT NOT NULL,
    contact_phone TEXT NOT NULL DEFAULT '',
    size          INTEGER NOT NULL CHECK (size BETWEEN 2 AND 50),
    status        TEXT NOT NULL DEFAULT 'SCHEDULED' CHECK (status IN ('SCHEDULED', 'ATTENDED', 'CANCELLED')),
    hours_each    REAL CHECK (hours_each IS NULL OR (hours_each > 0 AND hours_each <= 24)),
    signed_up_at  TEXT NOT NULL
);
CREATE INDEX idx_group_signups_shift ON group_signups (shift_id);

-- Spots held now count group members as well as individual sign-ups.
DROP VIEW shift_fill;
CREATE VIEW shift_fill AS
SELECT s.shift_id,
       s.capacity,
       (SELECT COUNT(*) FROM assignments AS a WHERE a.shift_id = s.shift_id AND a.status <> 'CANCELLED')
     + (SELECT COALESCE(SUM(g.size), 0) FROM group_signups AS g
        WHERE g.shift_id = s.shift_id AND g.status <> 'CANCELLED') AS filled
FROM shifts AS s;
"""

MIGRATIONS: tuple[Migration, ...] = (
    Migration(1, "Initial schema", _V1_INITIAL_SCHEMA),
    Migration(2, "Program story videos and mission statement", _V2_STORIES_AND_MISSION),
    Migration(3, "Preferred names, pronouns, access needs, and per-person preferences", _V3_INCLUSION),
    Migration(4, "Who referred each volunteer, and personal hour goals", _V4_REFERRALS_AND_GOALS),
    Migration(5, "Program results and required certifications", _V5_IMPACT_AND_CERTIFICATIONS),
    Migration(6, "Shift roles, waitlists, notices, and certification types", _V6_ROLES_WAITLIST_CREDENTIALS),
    Migration(7, "Announcements, and kiosk check-in and check-out times", _V7_ANNOUNCEMENTS_AND_CHECK_OUT),
    Migration(8, "Verification codes for service records and certificates", _V8_ISSUED_DOCUMENTS),
    Migration(9, "Change history and privacy requests", _V9_CHANGE_LOG_AND_PRIVACY),
    Migration(10, "Logged hours, shift feedback, waivers, confirmations, and the leaderboard", _V10_ENGAGEMENT),
    Migration(11, "Group sign-ups", _V11_GROUPS),
)

LATEST_VERSION: int = MIGRATIONS[-1].version


def current_version(db: Database) -> int:
    """The schema version this file is at (SQLite's user_version; 0 for a brand-new file)."""
    return int(db.query_value("PRAGMA user_version", default=0))


def apply_migrations(db: Database) -> list[int]:
    """
    Bring the database up to :data:`LATEST_VERSION`.

    Returns the versions applied (empty if already current). Refuses to open a
    file created by a *newer* ServeSync, which protects that data from damage.
    """
    if db.in_transaction:
        raise RuntimeError("apply_migrations() must not run inside a transaction.")

    version = current_version(db)
    if version > LATEST_VERSION:
        raise DataStoreError(
            "This data file was created by a newer version of ServeSync. Please update the app to open it."
        )

    connection = db.connect()
    applied: list[int] = []
    for migration in MIGRATIONS:
        if migration.version <= version:
            continue
        # The version bump lives inside the same transaction as the schema
        # change, so a migration is either fully applied or not at all.
        script = f"BEGIN IMMEDIATE;\n{migration.sql}\nPRAGMA user_version = {migration.version};\nCOMMIT;"
        try:
            with translate_sqlite_errors():
                connection.executescript(script)
        except DataStoreError as exc:
            if connection.in_transaction:
                try:
                    connection.execute("ROLLBACK")
                except sqlite3.Error:  # pragma: no cover
                    logger.exception("Rollback after failed migration also failed")
            raise DataStoreError(
                f"Could not upgrade the data file (step {migration.version}: {migration.description})."
            ) from exc
        logger.info("Applied migration %d: %s", migration.version, migration.description)
        applied.append(migration.version)
    return applied
