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
from servesync.core.validators import ErrorCollector, clean_text, parse_date, parse_hours
from servesync.models.enums import HourLogStatus

#: Longest off-shift service one log can claim (a full day).
MAX_LOGGED_HOURS = 12.0


@dataclass(slots=True)
class HourLog:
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
        return self.count > 0


@dataclass(frozen=True, slots=True)
class WaiverSignature:
    volunteer_id: int
    signed_name: str
    signed_at: datetime
    waiver_hash: str


@dataclass(frozen=True, slots=True)
class LeaderboardEntry:
    rank: int
    volunteer_id: int
    display_name: str  # first name and last initial only
    hours: float
