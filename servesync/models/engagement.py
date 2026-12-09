"""
Records that keep volunteers engaged between and after shifts.

* :class:`HourLog`: service done outside a scheduled shift, reported by the
  volunteer and approved (or declined, with a reason) by a leader.
* :class:`ShiftFeedback`: how a shift went, rated 1 to 5 by the volunteer.
* :class:`WaiverSignature`: the organization's waiver, signed by typing one's name.
* :class:`LeaderboardEntry`, :class:`FeedbackSummary`: read-only summaries.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

from servesync.core.i18n import tr
from servesync.core.validators import (
    ErrorCollector,
    clean_email,
    clean_name,
    clean_phone,
    clean_text,
    parse_date,
    parse_hours,
    parse_int,
)
from servesync.models.enums import AssignmentStatus, HourLogStatus

#: Longest off-shift service one log can claim (a full day).
MAX_LOGGED_HOURS = 12.0


@dataclass(slots=True)
class HourLog:
    """Hours a volunteer served on their own (outside a scheduled shift), waiting for or holding a leader's approval."""

    volunteer_id: int
    served_on: date
    hours: float
    description: str
    submitted_at: datetime
    opportunity_id: int | None = None
    status: HourLogStatus = HourLogStatus.PENDING
    log_id: int | None = None
    reviewed_by: str | None = None
    reviewed_at: datetime | None = None
    response: str = ""
    #: Filled in when read back, for display.
    volunteer_name: str = ""
    opportunity_title: str = ""

    def __post_init__(self) -> None:
        errors = ErrorCollector()
        self.served_on = errors.check("served_on", parse_date, self.served_on, tr("Date served"))
        self.hours = errors.check("hours", parse_hours, self.hours, tr("Hours"), maximum=MAX_LOGGED_HOURS)
        self.description = errors.check("description", clean_text, self.description, tr("What you did"), max_length=300)
        self.response = errors.check(
            "response", clean_text, self.response, tr("Reason"), max_length=300, required=False
        )
        if (
            isinstance(self.served_on, date)
            and isinstance(self.submitted_at, datetime)
            and self.served_on > self.submitted_at.date()
        ):
            errors.add("served_on", tr("You can only log service that has already happened."))
        errors.raise_if_any()


@dataclass(frozen=True, slots=True)
class ShiftFeedback:
    """A volunteer's 1–5 star rating and optional comment about a shift they attended."""

    assignment_id: int
    rating: int
    comment: str
    submitted_at: datetime
    #: Filled in when read back, for display.
    volunteer_name: str = ""
    opportunity_title: str = ""
    shift_starts_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class FeedbackSummary:
    """Average rating for one program (or the whole organization)."""

    count: int
    average: float

    @property
    def has_ratings(self) -> bool:
        """True when at least one person has rated, so screens never show an average of nothing."""
        return self.count > 0


@dataclass(frozen=True, slots=True)
class WaiverSignature:
    """Proof that a volunteer signed a waiver: the name they typed and when."""

    volunteer_id: int
    signed_name: str
    signed_at: datetime
    waiver_hash: str


@dataclass(frozen=True, slots=True)
class LeaderboardEntry:
    """One row of the hours leaderboard; shows only a first name and last initial for privacy."""

    rank: int
    volunteer_id: int
    display_name: str  # first name and last initial only
    hours: float


#: Smallest and largest group that can sign up as one entry.
GROUP_MIN_SIZE, GROUP_MAX_SIZE = 2, 50


@dataclass(slots=True)
class GroupSignup:
    """A group that volunteers together, signed up as one entry with a head count."""

    shift_id: int
    group_name: str
    contact_name: str
    contact_email: str
    size: int
    signed_up_at: datetime
    contact_phone: str = ""
    role_id: int | None = None
    status: AssignmentStatus = AssignmentStatus.SCHEDULED
    hours_each: float | None = None
    group_id: int | None = None

    def __post_init__(self) -> None:
        errors = ErrorCollector()
        self.group_name = errors.check("group_name", clean_text, self.group_name, tr("Group name"), max_length=80)
        self.contact_name = errors.check("contact_name", clean_name, self.contact_name, tr("Contact person"))
        self.contact_email = errors.check("contact_email", clean_email, self.contact_email)
        self.contact_phone = errors.check(
            "contact_phone", clean_phone, self.contact_phone, tr("Contact phone"), required=False
        )
        self.size = errors.check(
            "size", parse_int, self.size, tr("Group size"), minimum=GROUP_MIN_SIZE, maximum=GROUP_MAX_SIZE
        )
        errors.raise_if_any()

    @property
    def holds_spots(self) -> bool:
        """True while the group's reservation still counts against the shift's capacity."""
        return self.status is not AssignmentStatus.CANCELLED

    @property
    def total_hours(self) -> float:
        """Hours the whole group served (only once attendance is recorded)."""
        if self.status is not AssignmentStatus.ATTENDED or self.hours_each is None:
            return 0.0
        return round(self.size * self.hours_each, 2)
