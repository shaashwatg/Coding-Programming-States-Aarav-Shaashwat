"""
Report vocabulary: what a person can ask for (filters) and what they get back.

Everything here is an immutable value object. A ``Report`` is plain data, so
the same object feeds the on-screen table, the chart, the CSV file and the PDF
without any of them recomputing a number — one source of truth per figure.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from enum import Enum

from servesync.core.i18n import format_day, mark, tr
from servesync.core.validators import ErrorCollector, parse_date
from servesync.models import OpportunityCategory

#: Longest range one report may cover. Keeps a mistyped year (2062) from
#: silently producing an empty or enormous report.
MAX_RANGE_DAYS = 366 * 5


class ReportKind(Enum):
    """The reports ServeSync can produce. Each answers one leadership question."""

    VOLUNTEER_HOURS = "VOLUNTEER_HOURS"
    PROGRAM_IMPACT = "PROGRAM_IMPACT"
    SHIFT_ATTENDANCE = "SHIFT_ATTENDANCE"
    RECRUITMENT = "RECRUITMENT"
    IMPACT_SUMMARY = "IMPACT_SUMMARY"
    CERTIFICATION_EXPIRY = "CERTIFICATION_EXPIRY"
    SERVICE_RECORD = "SERVICE_RECORD"

    @property
    def label(self) -> str:
        """The report's name in the current language."""
        return tr(_KIND_TEXT[self][0])

    @property
    def question(self) -> str:
        """The question this report answers (shown under the report picker)."""
        return tr(_KIND_TEXT[self][1])

    @property
    def for_leaders(self) -> bool:
        """True for reports about the whole organization; the service record is about one person."""
        return self is not ReportKind.SERVICE_RECORD

    @property
    def uses_period(self) -> bool:
        """False for reports that always look ahead from today (the period picker is hidden)."""
        return self is not ReportKind.CERTIFICATION_EXPIRY


_KIND_TEXT: dict[ReportKind, tuple[str, str]] = {
    ReportKind.VOLUNTEER_HOURS: (
        mark("Volunteer hours"),
        mark("Who served, how much, and who might need a check-in?"),
    ),
    ReportKind.PROGRAM_IMPACT: (
        mark("Program impact"),
        mark("Which programs fill their shifts and deliver the most hours?"),
    ),
    ReportKind.SHIFT_ATTENDANCE: (
        mark("Shift attendance"),
        mark("Which shifts were full or short, and which still need attendance recorded?"),
    ),
    ReportKind.RECRUITMENT: (
        mark("Recruitment channels"),
        mark("Where do new volunteers come from, and which channels bring people who stay?"),
    ),
    ReportKind.IMPACT_SUMMARY: (
        mark("Impact summary"),
        mark("What did our volunteers achieve? One page for donors, grants, or the board."),
    ),
    ReportKind.CERTIFICATION_EXPIRY: (
        mark("Certification expiry"),
        mark("Whose certifications and waivers have run out or will soon, and which programs need them?"),
    ),
    ReportKind.SERVICE_RECORD: (
        mark("Service hours record"),
        mark("A verified list of one volunteer's service, for school, scholarships, or employers."),
    ),
}


class ReportSection(Enum):
    """Parts of a report a leader can leave out (used by the one-page Impact summary)."""

    FIGURES = "Headline figures"
    INSIGHTS = "What stands out"
    CHARTS = "Charts"
    TABLE = "Details table"

    @property
    def label(self) -> str:
        """The section's name in the current language."""
        return tr(self.value)


class DatePreset(Enum):
    """Common reporting periods, resolved against "today"."""

    LAST_30_DAYS = "Last 30 days"
    THIS_MONTH = "This month"
    LAST_MONTH = "Last month"
    LAST_90_DAYS = "Last 90 days"
    SCHOOL_YEAR = "This school year (Aug-Jul)"
    THIS_YEAR = "This calendar year"
    CUSTOM = "Custom dates"

    @property
    def label(self) -> str:
        """The period's name in the current language ("This school year")."""
        return tr(self.value)

    def resolve(self, today: date) -> tuple[date, date]:
        """Inclusive (start, end) for this preset. CUSTOM returns the last 30 days as a starting point."""
        if self is DatePreset.THIS_MONTH:
            return today.replace(day=1), today
        if self is DatePreset.LAST_MONTH:
            last_day = today.replace(day=1) - timedelta(days=1)
            return last_day.replace(day=1), last_day
        if self is DatePreset.LAST_90_DAYS:
            return today - timedelta(days=89), today
        if self is DatePreset.SCHOOL_YEAR:
            year = today.year if today.month >= 8 else today.year - 1
            return date(year, 8, 1), today
        if self is DatePreset.THIS_YEAR:
            return date(today.year, 1, 1), today
        return today - timedelta(days=29), today


class ValueKind(Enum):
    """How a column's values are displayed (stored values stay raw numbers)."""

    TEXT = "text"
    COUNT = "count"
    HOURS = "hours"
    PERCENT = "percent"  # stored 0-100
    MONEY = "money"
    DATE = "date"

    @property
    def is_numeric(self) -> bool:
        """True for values that can be added up, charted and right-aligned."""
        return self in (ValueKind.COUNT, ValueKind.HOURS, ValueKind.PERCENT, ValueKind.MONEY)


def format_value(kind: ValueKind, value: object) -> str:
    """Human-readable text for one cell. ``None`` (no data) shows as an en dash."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "–"
    if kind is ValueKind.COUNT and isinstance(value, (int, float)):
        return f"{value:,.0f}"
    if kind is ValueKind.HOURS and isinstance(value, (int, float)):
        return f"{value:,.1f}" if value % 1 else f"{value:,.0f}"
    if kind is ValueKind.PERCENT and isinstance(value, (int, float)):
        return f"{value:.0f}%"
    if kind is ValueKind.MONEY and isinstance(value, (int, float)):
        return f"${value:,.0f}" if abs(value) >= 1000 else f"${value:,.2f}"
    if kind is ValueKind.DATE and isinstance(value, (date, datetime)):
        return format_day(value)
    return str(value)


@dataclass(frozen=True, slots=True)
class ReportColumn:
    """One column of a report table: its key, English label, and kind of value (text, count, hours, money...)."""

    key: str
    label: str  # English; shown through ``title`` in the current language
    kind: ValueKind = ValueKind.TEXT
    #: Hidden columns can be switched on in the report's column chooser.
    shown_by_default: bool = True

    @property
    def title(self) -> str:
        """The column heading in the current language."""
        return tr(self.label)


@dataclass(frozen=True, slots=True)
class ReportFilters:
    """
    What the person asked for. Validated on creation:

    * Syntactic — dates parse (``MM/DD/YYYY`` text is accepted too).
    * Semantic — start is not after end; the range is at most five years;
      a service record names a volunteer.
    """

    start: date
    end: date
    opportunity_id: int | None = None
    category: OpportunityCategory | None = None
    include_inactive: bool = False
    volunteer_id: int | None = None  # SERVICE_RECORD only

    def __post_init__(self) -> None:
        errors = ErrorCollector()
        start = errors.check("start", parse_date, self.start, tr("Start date"))
        end = errors.check("end", parse_date, self.end, tr("End date"))
        if isinstance(start, date) and isinstance(end, date):
            if start > end:
                errors.add("end", tr("End date must be on or after the start date."))
            elif (end - start).days > MAX_RANGE_DAYS:
                errors.add("end", tr("Choose a range of five years or less."))
        errors.raise_if_any()
        object.__setattr__(self, "start", start)
        object.__setattr__(self, "end", end)

    @property
    def days(self) -> int:
        """Number of days in the period, counting both ends."""
        return (self.end - self.start).days + 1

    def describe(self) -> str:
        """The period written out for headings and exports, such as "Oct 1, 2026 – Oct 31, 2026"."""
        return f"{format_value(ValueKind.DATE, self.start)} – {format_value(ValueKind.DATE, self.end)}"


@dataclass(frozen=True, slots=True)
class Figure:
    """One headline number at the top of a report."""

    label: str
    value: str
    note: str = ""


@dataclass(frozen=True, slots=True)
class ChartSeries:
    """One bar or line series, already in display order."""

    title: str
    labels: tuple[str, ...]
    values: tuple[float, ...]
    kind: ValueKind
    #: "bar" for comparing categories, "line" for change over time.
    style: str = "bar"

    @property
    def is_empty(self) -> bool:
        """True when there's nothing to chart (no values, or all zero), so the screen shows a message instead."""
        return not self.values or all(value == 0 for value in self.values)


@dataclass(frozen=True, slots=True)
class Report:
    """A finished report: figures, insights, chart series and table rows, ready to show, export or print."""

    kind: ReportKind
    title: str
    filters: ReportFilters
    columns: tuple[ReportColumn, ...]
    rows: tuple[dict[str, object], ...]
    figures: tuple[Figure, ...]
    insights: tuple[str, ...]
    charts: tuple[ChartSeries, ...]
    generated_at: datetime
    organization_name: str
    #: Extra lines printed under the title (who the report is about, filters in use).
    context: tuple[str, ...] = field(default=())

    @property
    def is_empty(self) -> bool:
        """True when no rows matched the filters."""
        return not self.rows

    def column(self, key: str) -> ReportColumn:
        """The column with this key; raises KeyError if the report has none."""
        for column in self.columns:
            if column.key == key:
                return column
        raise KeyError(key)
