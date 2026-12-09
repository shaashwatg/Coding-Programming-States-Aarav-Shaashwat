"""
Persistence for logged hours, shift feedback, waiver signatures, shift
confirmations, and leaderboard opt-ins (see ``servesync.models.engagement``).
"""

from __future__ import annotations

import sqlite3
from datetime import date, datetime

from servesync.core.errors import RecordNotFoundError
from servesync.core.i18n import mark
from servesync.data.converters import date_from_db, date_to_db, datetime_from_db, datetime_to_db
from servesync.data.repositories.base import Repository
from servesync.data.repositories.volunteer_repository import display_name_sql
from servesync.models import (
    AssignmentStatus,
    FeedbackSummary,
    GroupSignup,
    HourLog,
    HourLogStatus,
    LeaderboardEntry,
    ShiftFeedback,
    WaiverSignature,
)


class EngagementRepository(Repository):
    # ------------------------------------------------------------ hour logs

    """
    Volunteer engagement records: self-reported hours, shift feedback, waiver signatures, attendance
    confirmations, leaderboard opt-ins and group sign-ups.
    """

    _LOG_SELECT = f"""
        SELECT h.*, {display_name_sql("v")} AS volunteer_name, COALESCE(o.title, '') AS opportunity_title
        FROM hour_logs AS h
        JOIN volunteers AS v ON v.volunteer_id = h.volunteer_id
        LEFT JOIN opportunities AS o ON o.opportunity_id = h.opportunity_id
    """

    def add_log(self, log: HourLog) -> HourLog:
        """Save a volunteer's self-reported hours, waiting for a leader's review."""
        self._require_new(log.log_id, "hour log")
        cursor = self._db.execute(
            """
            INSERT INTO hour_logs (volunteer_id, opportunity_id, served_on, hours, description, status,
                                   submitted_at, reviewed_by, reviewed_at, response)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                log.volunteer_id,
                log.opportunity_id,
                date_to_db(log.served_on),
                log.hours,
                log.description,
                log.status.value,
                datetime_to_db(log.submitted_at),
                log.reviewed_by,
                datetime_to_db(log.reviewed_at) if log.reviewed_at else None,
                log.response,
            ),
        )
        return self.get_log(int(cursor.lastrowid or 0))

    def get_log(self, log_id: int) -> HourLog:
        """One self-reported hours entry by ID; raises RecordNotFoundError if it doesn't exist."""
        row = self._db.query_one(f"{self._LOG_SELECT} WHERE h.log_id = ?", (log_id,))
        if row is None:
            raise RecordNotFoundError(mark("Hour log"), log_id)
        return self._to_log(row)

    def review_log(self, log_id: int, status: HourLogStatus, reviewed_by: str, at: datetime, response: str) -> None:
        """Record a leader's decision on self-reported hours, who made it, when, and any reply."""
        self._db.execute(
            "UPDATE hour_logs SET status = ?, reviewed_by = ?, reviewed_at = ?, response = ? WHERE log_id = ?",
            (status.value, reviewed_by, datetime_to_db(at), response, log_id),
        )

    def delete_log(self, log_id: int) -> None:
        """Remove a self-reported hours entry (only allowed while it's still pending)."""
        self._db.execute("DELETE FROM hour_logs WHERE log_id = ?", (log_id,))

    def logs_for(self, volunteer_id: int) -> list[HourLog]:
        """A volunteer's self-reported hours, newest first."""
        rows = self._db.query_all(
            f"{self._LOG_SELECT} WHERE h.volunteer_id = ? ORDER BY h.served_on DESC, h.log_id DESC", (volunteer_id,)
        )
        return [self._to_log(row) for row in rows]

    def logs_with_status(self, status: HourLogStatus) -> list[HourLog]:
        """Every self-reported hours entry in one status (for example, all waiting for review)."""
        rows = self._db.query_all(
            f"{self._LOG_SELECT} WHERE h.status = ? ORDER BY h.submitted_at, h.log_id", (status.value,)
        )
        return [self._to_log(row) for row in rows]

    def approved_hours(self, volunteer_id: int, *, start: date | None = None, end: date | None = None) -> float:
        """Total approved self-reported hours for a volunteer, optionally within a date range."""
        sql = "SELECT ROUND(COALESCE(SUM(hours), 0), 2) FROM hour_logs WHERE volunteer_id = ? AND status = 'APPROVED'"
        params: list[object] = [volunteer_id]
        if start is not None:
            sql += " AND served_on >= ?"
            params.append(date_to_db(start))
        if end is not None:
            sql += " AND served_on <= ?"
            params.append(date_to_db(end))
        return float(self._db.query_value(sql, tuple(params), default=0.0) or 0.0)

    @staticmethod
    def _to_log(row: sqlite3.Row) -> HourLog:
        return HourLog(
            log_id=row["log_id"],
            volunteer_id=row["volunteer_id"],
            opportunity_id=row["opportunity_id"],
            served_on=date_from_db(row["served_on"]),
            hours=row["hours"],
            description=row["description"],
            status=HourLogStatus(row["status"]),
            submitted_at=datetime_from_db(row["submitted_at"]),
            reviewed_by=row["reviewed_by"],
            reviewed_at=datetime_from_db(row["reviewed_at"]) if row["reviewed_at"] else None,
            response=row["response"],
            volunteer_name=row["volunteer_name"],
            opportunity_title=row["opportunity_title"],
        )

    # -------------------------------------------------------------- feedback

    _FEEDBACK_SELECT = f"""
        SELECT f.*, {display_name_sql("v")} AS volunteer_name, o.title AS opportunity_title,
               s.starts_at AS shift_starts_at
        FROM shift_feedback AS f
        JOIN assignments AS a ON a.assignment_id = f.assignment_id
        JOIN volunteers AS v ON v.volunteer_id = a.volunteer_id
        JOIN shifts AS s ON s.shift_id = a.shift_id
        JOIN opportunities AS o ON o.opportunity_id = s.opportunity_id
    """

    def save_feedback(self, assignment_id: int, rating: int, comment: str, at: datetime) -> None:
        """Save or replace a volunteer's rating and comment for a shift they attended."""
        self._db.execute(
            """
            INSERT INTO shift_feedback (assignment_id, rating, comment, submitted_at) VALUES (?, ?, ?, ?)
            ON CONFLICT (assignment_id) DO UPDATE SET rating = excluded.rating, comment = excluded.comment,
                submitted_at = excluded.submitted_at
            """,
            (assignment_id, rating, comment, datetime_to_db(at)),
        )

    def feedback_for_assignment(self, assignment_id: int) -> ShiftFeedback | None:
        """The feedback left for one sign-up, if any."""
        row = self._db.query_one(f"{self._FEEDBACK_SELECT} WHERE f.assignment_id = ?", (assignment_id,))
        return self._to_feedback(row) if row else None

    def feedback_for_program(self, opportunity_id: int) -> list[ShiftFeedback]:
        """All feedback for a program's shifts, newest first."""
        rows = self._db.query_all(
            f"{self._FEEDBACK_SELECT} WHERE o.opportunity_id = ? ORDER BY f.submitted_at DESC", (opportunity_id,)
        )
        return [self._to_feedback(row) for row in rows]

    def feedback_summary(self, opportunity_id: int | None = None) -> FeedbackSummary:
        """Number of ratings and their average, for one program or the whole organization."""
        sql = """
            SELECT COUNT(*) AS n, COALESCE(AVG(f.rating), 0) AS average
            FROM shift_feedback AS f
            JOIN assignments AS a ON a.assignment_id = f.assignment_id
            JOIN shifts AS s ON s.shift_id = a.shift_id
        """
        params: tuple[object, ...] = ()
        if opportunity_id is not None:
            sql += " WHERE s.opportunity_id = ?"
            params = (opportunity_id,)
        row = self._db.query_one(sql, params)
        return FeedbackSummary(count=int(row["n"]) if row else 0, average=float(row["average"]) if row else 0.0)

    def assignments_awaiting_feedback(self, volunteer_id: int, *, since: datetime) -> list[int]:
        """Attended sign-ups (most recent first) the volunteer hasn't rated yet."""
        rows = self._db.query_all(
            """
            SELECT a.assignment_id
            FROM assignments AS a
            JOIN shifts AS s ON s.shift_id = a.shift_id
            LEFT JOIN shift_feedback AS f ON f.assignment_id = a.assignment_id
            WHERE a.volunteer_id = ? AND a.status = ? AND f.assignment_id IS NULL AND s.starts_at >= ?
            ORDER BY s.starts_at DESC
            """,
            (volunteer_id, AssignmentStatus.ATTENDED.value, datetime_to_db(since)),
        )
        return [row["assignment_id"] for row in rows]

    @staticmethod
    def _to_feedback(row: sqlite3.Row) -> ShiftFeedback:
        return ShiftFeedback(
            assignment_id=row["assignment_id"],
            rating=row["rating"],
            comment=row["comment"],
            submitted_at=datetime_from_db(row["submitted_at"]),
            volunteer_name=row["volunteer_name"],
            opportunity_title=row["opportunity_title"],
            shift_starts_at=datetime_from_db(row["shift_starts_at"]),
        )

    # ---------------------------------------------------------------- waivers

    def add_signature(self, volunteer_id: int, signed_name: str, at: datetime, waiver_hash: str) -> None:
        """Record that a volunteer signed the waiver; the hash ties the signature to the exact text they agreed to."""
        self._db.execute(
            "INSERT INTO waiver_signatures (volunteer_id, signed_name, signed_at, waiver_hash) VALUES (?, ?, ?, ?)",
            (volunteer_id, signed_name, datetime_to_db(at), waiver_hash),
        )

    def latest_signature(self, volunteer_id: int) -> WaiverSignature | None:
        """The most recent waiver signature for a volunteer, if they have signed."""
        row = self._db.query_one(
            """
            SELECT volunteer_id, signed_name, signed_at, waiver_hash FROM waiver_signatures
            WHERE volunteer_id = ? ORDER BY signed_at DESC, signature_id DESC LIMIT 1
            """,
            (volunteer_id,),
        )
        if row is None:
            return None
        return WaiverSignature(
            volunteer_id=row["volunteer_id"],
            signed_name=row["signed_name"],
            signed_at=datetime_from_db(row["signed_at"]),
            waiver_hash=row["waiver_hash"],
        )

    # ---------------------------------------------------------- confirmations

    def confirm(self, assignment_id: int, at: datetime) -> None:
        """Record that a volunteer confirmed they'll come to a shift."""
        self._db.execute(
            "INSERT OR REPLACE INTO shift_confirmations (assignment_id, confirmed_at) VALUES (?, ?)",
            (assignment_id, datetime_to_db(at)),
        )

    def confirmed_ids(self, assignment_ids: list[int]) -> set[int]:
        """Which of the given sign-ups have been confirmed, as a set for quick lookups."""
        if not assignment_ids:
            return set()
        marks = ", ".join("?" for _ in assignment_ids)
        rows = self._db.query_all(
            f"SELECT assignment_id FROM shift_confirmations WHERE assignment_id IN ({marks})",
            tuple(assignment_ids),
        )
        return {row["assignment_id"] for row in rows}

    # ------------------------------------------------------------ leaderboard

    def set_leaderboard(self, volunteer_id: int, show: bool) -> None:
        """Opt a volunteer in or out of the public hours leaderboard (they are out unless they choose)."""
        if show:
            self._db.execute("INSERT OR IGNORE INTO leaderboard_optins (volunteer_id) VALUES (?)", (volunteer_id,))
        else:
            self._db.execute("DELETE FROM leaderboard_optins WHERE volunteer_id = ?", (volunteer_id,))

    def on_leaderboard(self, volunteer_id: int) -> bool:
        """True if the volunteer chose to appear on the leaderboard."""
        return self._exists("leaderboard_optins", "volunteer_id", volunteer_id)

    def leaderboard(self, *, start: date, end: date, limit: int) -> list[LeaderboardEntry]:
        """Opted-in active volunteers ranked by hours served (shifts plus approved logs) in the period."""
        rows = self._db.query_all(
            """
            WITH served AS (
                SELECT a.volunteer_id, a.hours_served AS hours
                FROM assignments AS a JOIN shifts AS s ON s.shift_id = a.shift_id
                WHERE a.status = 'ATTENDED' AND date(s.starts_at) BETWEEN ? AND ?
                UNION ALL
                SELECT volunteer_id, hours FROM hour_logs
                WHERE status = 'APPROVED' AND served_on BETWEEN ? AND ?
            )
            SELECT v.volunteer_id,
                   COALESCE(NULLIF(v.preferred_name, ''), v.first_name) || ' ' || substr(v.last_name, 1, 1) || '.'
                       AS display_name,
                   ROUND(SUM(served.hours), 2) AS hours
            FROM served
            JOIN leaderboard_optins AS l ON l.volunteer_id = served.volunteer_id
            JOIN volunteers AS v ON v.volunteer_id = served.volunteer_id
            WHERE v.status = 'ACTIVE'
            GROUP BY v.volunteer_id
            HAVING SUM(served.hours) > 0
            ORDER BY hours DESC, display_name
            LIMIT ?
            """,
            (date_to_db(start), date_to_db(end), date_to_db(start), date_to_db(end), limit),
        )
        return [
            LeaderboardEntry(
                rank=index + 1, volunteer_id=row["volunteer_id"], display_name=row["display_name"], hours=row["hours"]
            )
            for index, row in enumerate(rows)
        ]

    # ------------------------------------------------------------------ groups

    def add_group(self, group: GroupSignup) -> GroupSignup:
        """Save a group's reservation of several spots on one shift."""
        self._require_new(group.group_id, "group sign-up")
        cursor = self._db.execute(
            """
            INSERT INTO group_signups (shift_id, role_id, group_name, contact_name, contact_email, contact_phone,
                                       size, status, hours_each, signed_up_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                group.shift_id,
                group.role_id,
                group.group_name,
                group.contact_name,
                group.contact_email,
                group.contact_phone,
                group.size,
                group.status.value,
                group.hours_each,
                datetime_to_db(group.signed_up_at),
            ),
        )
        return self.get_group(int(cursor.lastrowid or 0))

    def get_group(self, group_id: int) -> GroupSignup:
        """One group sign-up by ID; raises RecordNotFoundError if it doesn't exist."""
        row = self._db.query_one("SELECT * FROM group_signups WHERE group_id = ?", (group_id,))
        if row is None:
            raise RecordNotFoundError(mark("Group sign-up"), group_id)
        return self._to_group(row)

    def groups_for_shift(self, shift_id: int) -> list[GroupSignup]:
        """Every group reserving spots on a shift."""
        rows = self._db.query_all(
            "SELECT * FROM group_signups WHERE shift_id = ? ORDER BY status = 'CANCELLED', group_name COLLATE NOCASE",
            (shift_id,),
        )
        return [self._to_group(row) for row in rows]

    def set_group_status(self, group_id: int, status: AssignmentStatus, hours_each: float | None) -> None:
        """Record a group's attendance outcome and the hours each member served."""
        self._db.execute(
            "UPDATE group_signups SET status = ?, hours_each = ? WHERE group_id = ?",
            (status.value, hours_each, group_id),
        )

    def group_hours(self, *, start: date, end: date) -> float:
        """Hours served by groups whose shifts fall in the period (people times hours each)."""
        value = self._db.query_value(
            """
            SELECT COALESCE(SUM(g.size * g.hours_each), 0) FROM group_signups AS g
            JOIN shifts AS s ON s.shift_id = g.shift_id
            WHERE g.status = 'ATTENDED' AND date(s.starts_at) BETWEEN ? AND ?
            """,
            (date_to_db(start), date_to_db(end)),
            default=0.0,
        )
        return round(float(value or 0.0), 2)

    @staticmethod
    def _to_group(row: sqlite3.Row) -> GroupSignup:
        return GroupSignup(
            group_id=row["group_id"],
            shift_id=row["shift_id"],
            role_id=row["role_id"],
            group_name=row["group_name"],
            contact_name=row["contact_name"],
            contact_email=row["contact_email"],
            contact_phone=row["contact_phone"],
            size=row["size"],
            status=AssignmentStatus(row["status"]),
            hours_each=row["hours_each"],
            signed_up_at=datetime_from_db(row["signed_up_at"]),
        )
