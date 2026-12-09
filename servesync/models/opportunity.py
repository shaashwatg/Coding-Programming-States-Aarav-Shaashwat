"""
Service opportunities (programs/events) and the shifts that staff them.

An *opportunity* describes the work ("Weekend Food Pantry Distribution");
a *shift* is one dated time block for it with a volunteer capacity. Splitting
them avoids repeating the description, location and coordinator on every
date — a textbook normalization decision we can explain to judges.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from servesync.config import MAX_SHIFT_CAPACITY, MAX_SHIFT_HOURS, MINIMUM_VOLUNTEER_AGE
from servesync.core.i18n import tr
from servesync.core.validators import (
    ErrorCollector,
    clean_text,
    clean_url,
    parse_datetime,
    parse_enum,
    parse_int,
)
from servesync.models._common import clean_skill_set, validate_optional_id, validate_reference_id
from servesync.models.enums import AccessNeed, DayPart, OpportunityCategory, OpportunityStatus, Weekday
from servesync.models.volunteer import clean_access_needs, clean_certification_names

MIN_SHIFT_MINUTES = 15
MAX_IMPACT_AMOUNT = 1_000_000


@dataclass(slots=True)
class Opportunity:
    """A volunteer program, project, or event run by the organization."""

    title: str
    description: str
    category: OpportunityCategory
    location: str
    coordinator_name: str
    min_age: int = MINIMUM_VOLUNTEER_AGE
    status: OpportunityStatus = OpportunityStatus.DRAFT
    required_skills: frozenset[str] = frozenset()
    story_video_url: str = ""  # optional link to a video story; opened only when clicked
    access_features: frozenset[AccessNeed] = frozenset()  # supports this program offers
    impact_unit: str = ""  # what one shift's result is counted in, e.g. "meals served"
    required_certifications: frozenset[str] = frozenset()  # a hard rule, unlike skills, which only guide matching
    opportunity_id: int | None = None

    def __post_init__(self) -> None:
        errors = ErrorCollector()
        self.title = errors.check("title", clean_text, self.title, tr("Title"), max_length=80)
        if isinstance(self.title, str) and 0 < len(self.title) < 3:
            errors.add("title", tr("Title must be at least 3 characters."))
        self.description = errors.check(
            "description", clean_text, self.description, tr("Description"), max_length=1000, multiline=True
        )
        if isinstance(self.description, str) and 0 < len(self.description) < 10:
            errors.add(
                "description", tr("Description should be at least 10 characters so volunteers know what to expect.")
            )
        self.category = errors.check("category", parse_enum, self.category, OpportunityCategory, tr("Category"))
        self.location = errors.check("location", clean_text, self.location, tr("Location"), max_length=120)
        self.coordinator_name = errors.check(
            "coordinator_name", clean_text, self.coordinator_name, tr("Coordinator name"), max_length=80
        )
        # Semantic: an opportunity may raise the organization's minimum age
        # (e.g. 18+ for driving) but never lower it.
        self.min_age = errors.check(
            "min_age", parse_int, self.min_age, tr("Minimum age"), minimum=MINIMUM_VOLUNTEER_AGE, maximum=99
        )
        self.status = errors.check("status", parse_enum, self.status, OpportunityStatus, tr("Opportunity status"))
        self.required_skills = errors.check(
            "required_skills", clean_skill_set, self.required_skills, tr("Required skills")
        )
        self.story_video_url = errors.check("story_video_url", clean_url, self.story_video_url, tr("Story video link"))
        self.access_features = errors.check(
            "access_features", clean_access_needs, self.access_features, tr("Access features")
        )
        self.impact_unit = errors.check(
            "impact_unit", clean_text, self.impact_unit, tr("What this program measures"), max_length=40, required=False
        )
        self.required_certifications = errors.check(
            "required_certifications", clean_certification_names, self.required_certifications
        )
        self.opportunity_id = errors.check(
            "opportunity_id", validate_optional_id, self.opportunity_id, tr("Opportunity ID")
        )
        errors.raise_if_any()


@dataclass(slots=True)
class Shift:
    """One scheduled time block for an opportunity, with a volunteer capacity."""

    opportunity_id: int
    starts_at: datetime
    ends_at: datetime
    capacity: int
    notes: str = ""  # e.g. "Wear closed-toe shoes"
    impact_amount: int | None = None  # the shift's result, in its program's impact_unit
    shift_id: int | None = None

    def __post_init__(self) -> None:
        errors = ErrorCollector()
        self.opportunity_id = errors.check(
            "opportunity_id", validate_reference_id, self.opportunity_id, tr("Opportunity")
        )
        self.starts_at = errors.check("starts_at", parse_datetime, self.starts_at, tr("Start time"))
        self.ends_at = errors.check("ends_at", parse_datetime, self.ends_at, tr("End time"))
        self.capacity = errors.check(
            "capacity", parse_int, self.capacity, tr("Volunteers needed"), minimum=1, maximum=MAX_SHIFT_CAPACITY
        )
        self.notes = errors.check(
            "notes", clean_text, self.notes, tr("Shift notes"), max_length=300, required=False, multiline=True
        )
        self.shift_id = errors.check("shift_id", validate_optional_id, self.shift_id, tr("Shift ID"))

        # Cross-field semantic checks.
        if isinstance(self.starts_at, datetime) and isinstance(self.ends_at, datetime):
            length = self.ends_at - self.starts_at
            if length <= timedelta(0):
                errors.add("ends_at", tr("End time must be after the start time."))
            elif length < timedelta(minutes=MIN_SHIFT_MINUTES):
                errors.add(
                    "ends_at",
                    tr("A shift must last at least {MIN_SHIFT_MINUTES} minutes.", MIN_SHIFT_MINUTES=MIN_SHIFT_MINUTES),
                )
            elif length > timedelta(hours=MAX_SHIFT_HOURS):
                errors.add(
                    "ends_at",
                    tr(
                        ("A shift cannot be longer than {MAX_SHIFT_HOURS} hours. Check AM/PM on the end time."),
                        MAX_SHIFT_HOURS=MAX_SHIFT_HOURS,
                    ),
                )
        errors.raise_if_any()

    @property
    def duration_hours(self) -> float:
        """Length of the shift in hours (two decimal places); attendance can never record more than this."""
        return round((self.ends_at - self.starts_at).total_seconds() / 3600, 2)

    @property
    def weekday(self) -> Weekday:
        """The weekday the shift starts on, matched against volunteers' availability."""
        return Weekday(self.starts_at.weekday())

    @property
    def day_part(self) -> DayPart:
        """Morning, afternoon or evening, from the start time; used by Smart Match's availability score."""
        return DayPart.from_hour(self.starts_at.hour)

    def overlaps(self, starts_at: datetime, ends_at: datetime) -> bool:
        """True if this shift shares any time with the given interval (touching ends do not count)."""
        return self.starts_at < ends_at and starts_at < self.ends_at

    def has_started(self, now: datetime | None = None) -> bool:
        """True once the start time has passed: sign-ups close and attendance opens."""
        return self.starts_at <= (now or datetime.now())
