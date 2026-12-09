"""
Leader home page: the dashboard.

Laid out for scanning, top to bottom:
1. Mission statement (why we're here)
2. Impact strip (four live numbers; the ones that need action carry an amber bar)
3. "Happening next" featured event (one spotlight, never a carousel)
4. What needs action this week (shifts with a spot meter, applicants, expiring
   certifications), plus the live activity feed
5. A calm callout panel at the bottom (no pop-ups)

With **Simplified layout** on, the activity feed and callout are hidden, so
the page shows only what needs action.
"""

from __future__ import annotations

from PySide6.QtWidgets import QGridLayout

from servesync.core.i18n import format_long_day, mark, tr
from servesync.models import ShiftOverview
from servesync.ui.context import AppContext
from servesync.ui.dialogs.coordination_dialogs import RemindersDialog
from servesync.ui.dialogs.kiosk_dialog import KioskDialog
from servesync.ui.dialogs.shift_detail import open_shift
from servesync.ui.pages.base import Page
from servesync.ui.theme import current_appearance
from servesync.ui.widgets.common import (
    ImpactStrip,
    PageHeader,
    Panel,
    format_date,
    format_hours,
    format_money,
    format_when,
    guarded,
    make_button,
    make_label,
)
from servesync.ui.widgets.elements import ATTENTION
from servesync.ui.widgets.lists import RowList
from servesync.ui.widgets.table import METER, Column, RecordTable
from servesync.ui.widgets.visuals import ActivityFeed, Callout, FeaturedBanner


class DashboardPage(Page):
    """Leader dashboard: key figures, the next event, shifts that need people, applicants and recent activity."""

    key = "dashboard"
    title = mark("Dashboard")
    icon_name = "layout-dashboard"

    def __init__(self, ctx: AppContext) -> None:
        super().__init__(ctx, scrollable=True)
        self.header = PageHeader(
            tr("Dashboard"),
            "",
            [
                make_button(tr("Tomorrow's reminders"), on_click=self._open_reminders, icon="bell"),
                make_button(tr("Open check-in kiosk"), on_click=self._open_kiosk, icon="clipboard-check"),
            ],
        )
        self.layout_.addWidget(self.header)
        self.mission = make_label("", "mission", wrap=True)
        self.layout_.addWidget(self.mission)

        self.strip = ImpactStrip(4, ["users", "user-plus", "calendar-clock", "clock"])
        self.layout_.addWidget(self.strip)

        self.banner = FeaturedBanner()
        self.layout_.addWidget(self.banner)

        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(16)
        needs = Panel(
            tr("Shifts that need people this week"),
            flush=True,
            subtitle=tr("Double-click a shift to see its best matches."),
        )
        self.needs: RecordTable[ShiftOverview] = RecordTable(
            [
                Column(
                    tr("When"),
                    lambda o: format_when(o.shift.starts_at, o.shift.ends_at),
                    sort=lambda o: o.shift.starts_at,
                ),
                Column(tr("Program"), lambda o: o.opportunity_title, stretch=True, strong=True),
                Column(
                    tr("Open spots"),
                    lambda o: tr("{filled} of {capacity}", filled=o.open_spots, capacity=o.shift.capacity),
                    sort=lambda o: o.open_spots,
                    kind=METER,
                    meter=lambda o: (o.shift.capacity - o.open_spots, o.shift.capacity),
                    tooltip=lambda o: tr(
                        "{filled} of {capacity} filled",
                        filled=o.shift.capacity - o.open_spots,
                        capacity=o.shift.capacity,
                    ),
                ),
            ],
            empty_message=tr("Every shift this week is full. Nothing to do here."),
            accessible_name=tr("Shifts that need people this week"),
            empty_icon="calendar-check",
        )
        self.needs.setMinimumHeight(280)
        self.needs.activated.connect(lambda overview: self._open(overview, smart=True))
        needs.body.addWidget(self.needs)
        grid.addWidget(needs, 0, 0, 2, 1)

        applicants = Panel(tr("Applicants waiting for review"), flush=True)
        applicants.add_action(
            make_button(tr("Review applicants"), kind="link", on_click=lambda: ctx.go("volunteers", status="APPLICANT"))
        )
        self.applicants = RowList(tr("Applicants waiting for review"), interactive=False, title_weight=500)
        applicants.body.addWidget(self.applicants)
        grid.addWidget(applicants, 0, 1)

        activity = Panel(tr("Recent activity"), flush=True)
        self.activity_panel = activity
        self.feed = ActivityFeed()
        self.feed.setMinimumHeight(240)
        activity.body.addWidget(self.feed)
        grid.addWidget(activity, 1, 1)
        expiring = Panel(tr("Certifications and waivers expiring in the next 30 days"), flush=True)
        expiring.add_action(
            make_button(
                tr("Open the expiry report"),
                kind="link",
                on_click=lambda: ctx.go("reports", kind="CERTIFICATION_EXPIRY"),
            )
        )
        self.expiring = RowList(tr("Certifications and waivers expiring in the next 30 days"), interactive=False)
        expiring.body.addWidget(self.expiring)
        grid.addWidget(expiring, 2, 0, 1, 2)
        grid.setColumnStretch(0, 3)
        grid.setColumnStretch(1, 2)
        self.layout_.addLayout(grid)

        self.callout = Callout("megaphone")
        self.callout.set_action(make_button(tr("See volunteers"), on_click=lambda: ctx.go("volunteers")))
        self.layout_.addWidget(self.callout)
        self.layout_.addStretch(1)

    def refresh(self) -> None:
        """Reload every panel from the services."""
        services, session = self.ctx.services, self.ctx.session
        simple = current_appearance().simplified
        self.activity_panel.setVisible(not simple)
        self.callout.setVisible(not simple)
        summary = services.dashboard.leader_summary(session)
        now = services.clock.now()
        self.header.set_title(summary.organization_name)
        self.header.set_instructions(
            tr("Today is {day}. Here's what needs your attention.", day=format_long_day(now.date()))
        )
        mission = services.settings.mission_statement()
        self.mission.setText(tr("Our mission: {mission}", mission=mission) if mission else "")
        self.mission.setVisible(bool(mission))

        applicants = len(summary.applicants)
        self.strip.set_figures(
            [
                (f"{summary.active_volunteers}", tr("active volunteers"), False),
                (f"{applicants}", tr("applicants to review"), applicants > 0),
                (f"{summary.open_spots}", tr("open spots in the next 7 days"), summary.open_spots > 0),
                (
                    format_hours(summary.hours_this_month),
                    tr("served this month, worth {format_money}", format_money=format_money(summary.value_this_month)),
                    False,
                ),
            ]
        )

        featured = services.dashboard.featured_event(session)
        self.banner.setVisible(featured is not None)
        if featured is not None:
            overview = featured.overview
            self.banner.show_event(
                overview,
                featured.opportunity.description,
                services.opportunities.photo(session, overview.shift.opportunity_id),
            )
            self.banner.set_actions(
                [
                    make_button(
                        tr("Find volunteers"),
                        kind="secondary",
                        on_click=lambda: self._open(overview, smart=True),
                        icon="user-round-check",
                    ),
                    make_button(tr("Open roster"), on_click=lambda: self._open(overview, smart=False)),
                ]
            )

        self.needs.set_records(list(summary.understaffed))
        self.applicants.clear()
        if not summary.applicants:
            self.applicants.set_empty(tr("No one is waiting. New applicants will appear here."))
        for volunteer in summary.applicants:
            self.applicants.add_row(
                volunteer.full_name,
                tr("Applied {date}", date=format_date(volunteer.joined_on)),
                avatar=volunteer.full_name,
                text=tr("{name} (applied {date})", name=volunteer.full_name, date=format_date(volunteer.joined_on)),
            )
        self.applicants.fit_contents(maximum=300)
        self.feed.set_items(services.dashboard.activity_feed(session, limit=8), now)
        self.expiring.clear()
        if not summary.expiring:
            self.expiring.set_empty(tr("Nothing runs out in the next 30 days."))
        for volunteer, credential in summary.expiring:
            self.expiring.add_row(
                f"{volunteer.full_name}: {credential.name}",
                credential.kind.label,
                icon="shield-check",
                tone=ATTENTION,
                trailing=tr("Expires {date}", date=format_date(credential.expires_on)),
                text=tr(
                    "{name}: {item} ({kind}), expires {date}",
                    name=volunteer.full_name,
                    item=credential.name,
                    kind=credential.kind.label.lower(),
                    date=format_date(credential.expires_on),
                ),
            )
        self.expiring.fit_contents(maximum=232)

        insight = services.dashboard.recruitment_insight(session)
        if insight is not None:
            self.callout.set_text(
                tr("Grow your volunteer team"),
                tr(
                    (
                        "{label} brought in {share:.0%} of your {total} volunteers, more than "
                        "any other channel. Ask your most reliable volunteers to invite a "
                        "friend, and record how each new person heard about you."
                    ),
                    label=insight.top_source.label,
                    share=insight.share,
                    total=insight.total,
                ),
            )

    @guarded
    def _open_reminders(self) -> None:
        RemindersDialog(self.ctx, self).exec()

    @guarded
    def _open_kiosk(self) -> None:
        kiosk = KioskDialog(self.ctx, self)
        kiosk.showFullScreen()
        kiosk.exec()
        self.ctx.changed()

    @guarded
    def _open(self, overview: ShiftOverview, *, smart: bool) -> None:
        open_shift(self.ctx, overview.shift.shift_id or 0, self, smart_match=smart)
        self.reload()
