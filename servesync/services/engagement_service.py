"""
Engagement between and after shifts: features nonprofits rely on in tools like
Bloomerang Volunteer, Galaxy Digital, Better Impact and Track It Forward.

* **Logged hours**: volunteers report service done outside a scheduled shift
  (an errand, a phone bank from home); a leader approves it or declines it
  with a reason. Approved hours count toward the volunteer's total and goal.
* **Shift feedback**: after serving, volunteers rate the shift 1 to 5 and can
  add a comment; leaders see each program's average and the comments.
* **Liability waiver**: the organization can require volunteers to sign its
  waiver (by typing their name) before they sign up; it renews yearly or when
  the wording changes.
* **Shift confirmations**: volunteers confirm "I'm still coming" in the week
  before a shift; rosters show who has confirmed.
* **Leaderboard**: the month's top volunteers, for those who opt in.
"""

from __future__ import annotations

import calendar
import logging
from datetime import date, timedelta

from servesync.core.errors import BusinessRuleError, ValidationError
from servesync.core.i18n import tr
from servesync.core.security import waiver_fingerprint
from servesync.core.validators import clean_text
from servesync.models import (
    AssignmentStatus,
    FeedbackSummary,
    HourLog,
    HourLogStatus,
    LeaderboardEntry,
    ServiceRecord,
    ShiftFeedback,
    WaiverSignature,
)
from servesync.services.base import Service
from servesync.services.rules import (
    CONFIRM_WINDOW_DAYS,
    FEEDBACK_WINDOW_DAYS,
    signature_matches,
    waiver_is_current,
)
from servesync.services.session import Permission, Session

logger = logging.getLogger(__name__)


class EngagementService(Service):
    # -------------------------------------------------------------- logged hours

    """Volunteer engagement: self-reported hours, shift feedback, waivers, confirmations and the opt-in leaderboard."""

    def log_hours(
        self,
        session: Session,
        volunteer_id: int,
        *,
        served_on: object,
        hours: object,
        description: str,
        opportunity_id: int | None = None,
    ) -> HourLog:
        """
        Report service done outside a scheduled shift. A volunteer's own report waits for a
        leader's review; one entered by a leader is approved at once.
        """
        session.require_self_or(Permission.RECORD_ATTENDANCE, volunteer_id)
        self._store.volunteers.get(volunteer_id)  # must exist
        now = self._clock.now()
        by_leader = session.can(Permission.RECORD_ATTENDANCE) and not session.is_self(volunteer_id)
        log = HourLog(
            volunteer_id=volunteer_id,
            served_on=served_on,  # type: ignore[arg-type]  # validated by HourLog
            hours=hours,  # type: ignore[arg-type]
            description=description,
            opportunity_id=opportunity_id,
            submitted_at=now,
            status=HourLogStatus.APPROVED if by_leader else HourLogStatus.PENDING,
            reviewed_by=session.username if by_leader else None,
            reviewed_at=now if by_leader else None,
        )
        with self._store.transaction():
            saved = self._store.engagement.add_log(log)
            self._log(session.username, "ADDED", "VOLUNTEER", volunteer_id, saved.volunteer_name, "hour_log")
        logger.info("Hour log #%s added for volunteer #%s", saved.log_id, volunteer_id)
        return saved

    def hour_logs(self, session: Session, volunteer_id: int) -> list[HourLog]:
        """A volunteer's self-reported hours; volunteers see only their own."""
        session.require_self_or(Permission.MANAGE_VOLUNTEERS, volunteer_id)
        return self._store.engagement.logs_for(volunteer_id)

    def withdraw_log(self, session: Session, log_id: int) -> None:
        """Take back a report that hasn't been reviewed yet."""
        log = self._store.engagement.get_log(log_id)
        session.require_self_or(Permission.RECORD_ATTENDANCE, log.volunteer_id)
        if log.status is not HourLogStatus.PENDING:
            raise BusinessRuleError(tr("Only hours that are still waiting for review can be withdrawn."))
        self._store.engagement.delete_log(log_id)

    def pending_logs(self, session: Session) -> list[HourLog]:
        """Self-reported hours waiting for a leader's review."""
        session.require(Permission.RECORD_ATTENDANCE)
        return self._store.engagement.logs_with_status(HourLogStatus.PENDING)

    def pending_count(self, session: Session) -> int:
        """
        How many self-reported hours wait for review (zero for people who can't review them), for the
        sidebar badge.
        """
        return len(self.pending_logs(session)) if session.can(Permission.RECORD_ATTENDANCE) else 0

    def review_log(self, session: Session, log_id: int, *, approve: bool, reason: str = "") -> HourLog:
        """Approve logged hours, or decline them with a reason the volunteer will see."""
        session.require(Permission.RECORD_ATTENDANCE)
        log = self._store.engagement.get_log(log_id)
        if log.status is not HourLogStatus.PENDING:
            raise BusinessRuleError(tr("These hours were already reviewed."))
        if session.is_self(log.volunteer_id):
            raise BusinessRuleError(tr("Someone else needs to review your own hours."))
        response = clean_text(reason, tr("Reason"), max_length=300, required=False)
        if not approve and not response:
            raise ValidationError({"reason": tr("Say why, so the volunteer knows what to fix.")})
        status = HourLogStatus.APPROVED if approve else HourLogStatus.DECLINED
        with self._store.transaction():
            self._store.engagement.review_log(log_id, status, session.username, self._clock.now(), response)
            self._log(
                session.username,
                "STATUS",
                "VOLUNTEER",
                log.volunteer_id,
                log.volunteer_name,
                f"hour_log>{status.value}",
            )
        return self._store.engagement.get_log(log_id)

    def approved_hours(self, session: Session, volunteer_id: int, *, start: date | None = None) -> float:
        """Approved self-reported hours for a volunteer, optionally since a date."""
        session.require_self_or(Permission.VIEW_REPORTS, volunteer_id)
        return self._store.engagement.approved_hours(volunteer_id, start=start)

    # ----------------------------------------------------------------- feedback

    def awaiting_feedback(self, session: Session, volunteer_id: int) -> list[ServiceRecord]:
        """Shifts this volunteer served recently and hasn't rated yet, newest first."""
        session.require_self_or(Permission.MANAGE_VOLUNTEERS, volunteer_id)
        since = self._clock.now() - timedelta(days=FEEDBACK_WINDOW_DAYS)
        waiting = set(self._store.engagement.assignments_awaiting_feedback(volunteer_id, since=since))
        return [r for r in self._store.assignments.history(volunteer_id) if r.assignment.assignment_id in waiting]

    def give_feedback(self, session: Session, assignment_id: int, *, rating: int, comment: str = "") -> None:
        """Save a volunteer's 1–5 star rating and comment for a shift they attended."""
        signup = self._store.assignments.get(assignment_id)
        if not session.is_self(signup.volunteer_id):
            raise BusinessRuleError(tr("Only the volunteer who served a shift can rate it."))
        if signup.status is not AssignmentStatus.ATTENDED:
            raise BusinessRuleError(tr("You can rate a shift after you've served it."))
        if not isinstance(rating, int) or not 1 <= rating <= 5:
            raise ValidationError({"rating": tr("Choose a rating from 1 to 5.")})
        cleaned = clean_text(comment, tr("Comment"), max_length=500, required=False, multiline=True)
        self._store.engagement.save_feedback(assignment_id, rating, cleaned, self._clock.now())

    def program_feedback(self, session: Session, opportunity_id: int) -> list[ShiftFeedback]:
        """All feedback for a program (leaders only)."""
        session.require(Permission.VIEW_REPORTS)
        return self._store.engagement.feedback_for_program(opportunity_id)

    def feedback_summary(self, session: Session, opportunity_id: int | None = None) -> FeedbackSummary:
        """Number of ratings and their average, for one program or the whole organization (leaders only)."""
        session.require(Permission.VIEW_REPORTS)
        return self._store.engagement.feedback_summary(opportunity_id)

    # ------------------------------------------------------------------ waiver

    def waiver_text(self) -> str:
        """The waiver volunteers sign."""
        return self._store.settings.waiver_text()

    def set_waiver_text(self, session: Session, text: str) -> str:
        """Change the waiver text (administrators only); people sign the new text the next time it's required."""
        session.require(Permission.MANAGE_SETTINGS)
        with self._store.transaction():
            saved = self._store.settings.set_waiver_text(text)
            self._log(session.username, "CHANGED", "SETTINGS", None, tr("Volunteer waiver"), "waiver")
        return saved

    def waiver_signature(self, session: Session, volunteer_id: int) -> WaiverSignature | None:
        """The volunteer's signature if it still covers the current waiver, else None."""
        session.require_self_or(Permission.MANAGE_VOLUNTEERS, volunteer_id)
        signature = self._store.engagement.latest_signature(volunteer_id)
        text = self.waiver_text()
        if signature is None or not waiver_is_current(
            signature.signed_at, signature.waiver_hash, text, self._clock.now()
        ):
            return None
        return signature

    def needs_waiver(self, session: Session, volunteer_id: int) -> bool:
        """True when the organization has a waiver this volunteer still needs to sign."""
        return bool(self.waiver_text().strip()) and self.waiver_signature(session, volunteer_id) is None

    def sign_waiver(self, session: Session, volunteer_id: int, typed_name: str) -> WaiverSignature:
        """Sign the waiver by typing one's full name (only the volunteer can sign for themselves)."""
        if not session.is_self(volunteer_id):
            raise BusinessRuleError(tr("Volunteers sign the waiver themselves."))
        text = self.waiver_text()
        if not text.strip():
            raise BusinessRuleError(tr("This organization doesn't use a waiver."))
        volunteer = self._store.volunteers.get(volunteer_id)
        typed = " ".join(str(typed_name).split())
        if not signature_matches(typed, (volunteer.full_name, volunteer.legal_name)):
            raise ValidationError(
                {
                    "signature": tr(
                        "Type your full name exactly as it appears on your profile: {name}.", name=volunteer.legal_name
                    )
                }
            )
        now = self._clock.now()
        with self._store.transaction():
            self._store.engagement.add_signature(volunteer_id, typed, now, waiver_fingerprint(text))
            self._log(session.username, "ADDED", "VOLUNTEER", volunteer_id, volunteer.full_name, "waiver")
        return WaiverSignature(volunteer_id, typed, now, waiver_fingerprint(text))

    # ----------------------------------------------------------- confirmations

    def confirm_signup(self, session: Session, assignment_id: int) -> None:
        """'I'm still coming': confirm an upcoming sign-up in the week before it."""
        signup = self._store.assignments.get(assignment_id)
        if not session.is_self(signup.volunteer_id):
            raise BusinessRuleError(tr("Volunteers confirm their own sign-ups."))
        if signup.status is not AssignmentStatus.SCHEDULED:
            raise BusinessRuleError(tr("Only upcoming sign-ups can be confirmed."))
        shift = self._store.shifts.get(signup.shift_id)
        now = self._clock.now()
        if shift.has_started(now):
            raise BusinessRuleError(tr("This shift has already started."))
        if shift.starts_at - now > timedelta(days=CONFIRM_WINDOW_DAYS):
            raise BusinessRuleError(
                tr("You can confirm in the {days} days before the shift.", days=CONFIRM_WINDOW_DAYS)
            )
        self._store.engagement.confirm(assignment_id, now)

    def confirmed(self, assignment_ids: list[int]) -> set[int]:
        """Which of these sign-ups have been confirmed (shown on rosters; not personal data)."""
        return self._store.engagement.confirmed_ids(assignment_ids)

    # -------------------------------------------------------------- leaderboard

    def set_on_leaderboard(self, session: Session, volunteer_id: int, show: bool) -> None:
        """Opt a volunteer in or out of the hours leaderboard; only they or a leader can change it."""
        session.require_self_or(Permission.MANAGE_VOLUNTEERS, volunteer_id)
        self._store.engagement.set_leaderboard(volunteer_id, show)

    def on_leaderboard(self, session: Session, volunteer_id: int) -> bool:
        """True if the volunteer chose to appear on the leaderboard."""
        session.require_self_or(Permission.MANAGE_VOLUNTEERS, volunteer_id)
        return self._store.engagement.on_leaderboard(volunteer_id)

    def leaderboard(self, session: Session, *, limit: int = 5) -> list[LeaderboardEntry]:
        """This month's top volunteers among those who chose to be shown (first name and initial only)."""
        del session  # everyone signed in may see it: it only lists people who opted in
        today = self._clock.now().date()
        start = today.replace(day=1)
        end = today.replace(day=calendar.monthrange(today.year, today.month)[1])
        return self._store.engagement.leaderboard(start=start, end=end, limit=limit)
