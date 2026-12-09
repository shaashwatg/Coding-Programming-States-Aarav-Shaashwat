"""
The shift workspace: who's coming, attendance, and Smart Match — in one place.

Buttons enable themselves only when the action makes sense (sign-ups before a
shift starts, attendance after), and each disabled button's tooltip says why,
so coordinators never hit a dead end.
"""

from __future__ import annotations

from functools import partial

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from servesync.core.i18n import tr, tr_for, tr_n
from servesync.models import (
    AssignmentStatus,
    GroupSignup,
    OpportunityStatus,
    RoleOverview,
    RosterEntry,
    Shift,
    VolunteerStatus,
)
from servesync.models.opportunity import MAX_IMPACT_AMOUNT
from servesync.services import Permission
from servesync.ui.context import AppContext
from servesync.ui.dialogs.coordination_dialogs import AnnounceDialog, save_calendar_file, save_sign_in_sheet
from servesync.ui.dialogs.engagement_dialogs import GroupDialog
from servesync.ui.dialogs.roles_dialog import RolesDialog
from servesync.ui.mail import compose, invitation_message, roster_message, thank_you_message
from servesync.ui.theme import current_palette
from servesync.ui.widgets.common import (
    clear_layout,
    confirm,
    format_hours,
    format_when,
    guarded,
    make_button,
    make_label,
    make_menu_button,
    set_prop,
)
from servesync.ui.widgets.elements import NEUTRAL, SUCCESS, status_tone
from servesync.ui.widgets.lists import RowList
from servesync.ui.widgets.table import PERSON, TAG, Column, RecordTable
from servesync.ui.widgets.visuals import FactorLegend, MatchCard

ROSTER_TAB, MATCH_TAB = 0, 1


def status_color(status: AssignmentStatus) -> str | None:
    """Color for an attendance status, always shown next to its word."""
    palette = current_palette()
    return {
        AssignmentStatus.ATTENDED: palette.success,
        AssignmentStatus.NO_SHOW: palette.danger,
        AssignmentStatus.CANCELLED: palette.text_muted,
    }.get(status)


class HoursDialog(QDialog):
    """Ask how many hours someone served (defaults to the full shift, can't exceed it)."""

    def __init__(self, name: str, shift: Shift, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("Record hours"))
        column = QVBoxLayout(self)
        column.setContentsMargins(20, 18, 20, 18)
        column.addWidget(make_label(tr("How many hours did {name} serve?", name=name), "section", wrap=True))
        column.addWidget(
            make_label(tr("The shift lasted {format_hours}.", format_hours=format_hours(shift.duration_hours)), "muted")
        )
        self.hours = QDoubleSpinBox()
        self.hours.setRange(0.25, shift.duration_hours)
        self.hours.setSingleStep(0.25)
        self.hours.setDecimals(2)
        self.hours.setSuffix(tr(" hours"))
        self.hours.setValue(shift.duration_hours)
        self.hours.setAccessibleName(tr("Hours served"))
        column.addWidget(self.hours)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        ok.setText(tr("Mark attended"))
        ok.setProperty("kind", "primary")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        column.addWidget(buttons)


class VolunteerPickerDialog(QDialog):
    """Choose a volunteer for a shift; explains right away why someone can't be chosen."""

    def __init__(self, ctx: AppContext, shift_id: int, *, walk_in: bool, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ctx = ctx
        self._shift_id = shift_id
        self._confirmed: set[int] = set()
        self._entries: list[RosterEntry] = []
        self._groups: list[GroupSignup] = []
        self._walk_in = walk_in
        self.volunteer_id: int | None = None
        self.setWindowTitle(tr("Record a walk-in") if walk_in else tr("Sign up a volunteer"))
        self.resize(560, 560)

        column = QVBoxLayout(self)
        column.setContentsMargins(20, 18, 20, 18)
        column.setSpacing(10)
        column.addWidget(make_label(self.windowTitle(), "title"))
        column.addWidget(
            make_label(
                tr("Choose someone who served without signing up first.")
                if walk_in
                else tr(
                    "Search for an active volunteer. ServeSync checks age, schedule clashes, and space as you pick."
                ),
                "subtitle",
                wrap=True,
            )
        )
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("Type a name"))
        self.search.setAccessibleName(tr("Search volunteers"))
        self.search.textChanged.connect(self._fill)
        column.addWidget(self.search)
        self.list = QListWidget()
        self.list.setAccessibleName(tr("Active volunteers"))
        self.list.currentItemChanged.connect(lambda *_: self._explain())
        self.list.itemDoubleClicked.connect(lambda *_: self._choose())
        column.addWidget(self.list, 1)
        self.verdict = make_label("", wrap=True)
        column.addWidget(self.verdict)

        buttons = QDialogButtonBox()
        self.choose_button = QPushButton(tr("Record walk-in") if walk_in else tr_for("leader", "Sign up"))
        self.choose_button.setProperty("kind", "primary")
        self.choose_button.setEnabled(False)
        buttons.addButton(self.choose_button, QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton(QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._choose)
        buttons.rejected.connect(self.reject)
        column.addWidget(buttons)

        self._volunteers = ctx.services.volunteers.search(ctx.session, status=VolunteerStatus.ACTIVE)
        self._fill()
        self.search.setFocus()

    def _fill(self) -> None:
        text = self.search.text().strip().casefold()
        self.list.clear()
        for volunteer in self._volunteers:
            if text and text not in volunteer.full_name.casefold():
                continue
            item = QListWidgetItem(f"{volunteer.full_name}  ({volunteer.email})")
            item.setData(Qt.ItemDataRole.UserRole, volunteer.volunteer_id)
            self.list.addItem(item)

    def _explain(self) -> None:
        item = self.list.currentItem()
        if item is None:
            self.verdict.setText("")
            self.choose_button.setEnabled(False)
            return
        volunteer_id = int(item.data(Qt.ItemDataRole.UserRole))
        if self._walk_in:
            self.verdict.setText("")
            self.choose_button.setEnabled(True)
            return
        reasons = self._ctx.services.scheduling.why_not_eligible(self._ctx.session, self._shift_id, volunteer_id)
        if reasons:
            self.verdict.setProperty("role", "concern")
            self.verdict.setText(tr("Can't sign up: ") + " ".join(reasons))
        else:
            self.verdict.setProperty("role", "ok")
            self.verdict.setText(tr("✓ Eligible for this shift."))
        self.verdict.style().unpolish(self.verdict)
        self.verdict.style().polish(self.verdict)
        self.choose_button.setEnabled(not reasons)

    def _choose(self) -> None:
        item = self.list.currentItem()
        if item is not None and self.choose_button.isEnabled():
            self.volunteer_id = int(item.data(Qt.ItemDataRole.UserRole))
            self.accept()


class ShiftDetailDialog(QDialog):
    """The shift workspace: roster and attendance on one tab, Smart Match on the other."""

    def __init__(
        self, ctx: AppContext, shift_id: int, *, start_tab: int = ROSTER_TAB, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self._ctx = ctx
        self._shift_id = shift_id
        self._roles: list[RoleOverview] = []
        self._role_order: dict[str, int] = {}
        self.setWindowTitle(tr("Shift"))
        self.resize(940, 700)

        column = QVBoxLayout(self)
        column.setContentsMargins(28, 24, 28, 20)
        column.setSpacing(8)
        self.title = make_label("", "title", wrap=True)
        self.when = make_label("", "subtitle", wrap=True)
        self.state = make_label("", "muted", wrap=True)
        column.addWidget(self.title)
        column.addWidget(self.when)
        fill_row = QHBoxLayout()
        self.fill = QProgressBar()
        self.fill.setAccessibleName(tr("Spots filled"))
        self.fill.setMaximumWidth(240)
        self.fill.setTextVisible(False)
        fill_row.setSpacing(12)
        fill_row.addWidget(self.fill)
        fill_row.addWidget(self.state, 1)
        column.addLayout(fill_row)
        tools = QHBoxLayout()
        tools.setContentsMargins(0, 4, 0, 4)
        tools.setSpacing(8)
        self.announce_button = make_button(tr("Announce…"), on_click=self._announce, icon="megaphone")
        self.announce_button.setToolTip(tr("Post a note for everyone signed up for this shift"))
        self.sheet_button = make_button(tr("Print sign-in sheet…"), on_click=self._sign_in_sheet, icon="printer")
        self.sheet_button.setToolTip(tr("A paper fallback, saved as a PDF"))
        self.calendar_button = make_button(tr("Add to calendar…"), on_click=self._add_to_calendar, icon="calendar-plus")
        self.email_button = make_menu_button(
            tr("Email"), tooltip=tr("Write to volunteers in your mail app"), icon="mail"
        )
        email_menu = QMenu(self.email_button)
        self.email_everyone_action = email_menu.addAction(tr("Everyone signed up…"), self._email_everyone)
        self.thank_action = email_menu.addAction(tr("Thank everyone who came…"), self._thank_attendees)
        self.email_button.setMenu(email_menu)
        for button in (self.announce_button, self.email_button, self.sheet_button, self.calendar_button):
            tools.addWidget(button)
        tools.addStretch(1)
        column.addLayout(tools)

        self.tabs = QTabWidget()
        column.addWidget(self.tabs, 1)

        # Roster tab -------------------------------------------------------
        roster_page = QWidget()
        roster_layout = QVBoxLayout(roster_page)
        roster_layout.setContentsMargins(0, 16, 0, 0)
        roster_layout.setSpacing(12)
        self.roles_summary = make_label("", "muted", wrap=True)
        self.roles_summary.setAccessibleName(tr("Roles on this shift"))
        roster_layout.addWidget(self.roles_summary)
        # Role is the first column, so the roster opens grouped by role (in the order the leader set).
        self.roster: RecordTable[RosterEntry] = RecordTable(
            [
                Column(
                    tr("Role"),
                    lambda e: e.role_display,
                    sort=lambda e: (
                        f"{self._role_order.get(e.role_name.casefold(), 99):03d} {e.volunteer_name.casefold()}"
                    ),
                ),
                Column(
                    tr("Volunteer"),
                    lambda e: e.volunteer_name,
                    sort=lambda e: f"{e.volunteer_name.split()[-1]} {e.volunteer_name}".casefold(),
                    stretch=True,
                    kind=PERSON,
                    secondary=lambda e: e.volunteer_email,
                ),
                Column(
                    tr("Status"),
                    lambda e: e.assignment.status.label,
                    kind=TAG,
                    tone=lambda e: status_tone(e.assignment.status),
                ),
                Column(
                    tr("Hours"),
                    lambda e: format_hours(e.assignment.hours_served) if e.assignment.hours_served else "",
                    sort=lambda e: e.assignment.counted_hours,
                    align_right=True,
                ),
                Column(
                    tr("Confirmed"),
                    lambda e: self._confirmation(e),
                    kind=TAG,
                    tone=lambda e: SUCCESS if e.assignment.assignment_id in self._confirmed else NEUTRAL,
                    tooltip=lambda e: tr("Volunteers confirm in the week before a shift."),
                ),
                Column(tr("Phone"), lambda e: e.display_phone, muted=True),
            ],
            empty_message=tr("Nobody has signed up yet. Use Smart Match or Sign up a volunteer to fill this shift."),
            accessible_name=tr("Roster"),
            empty_icon="users",
            edge=12,
        )
        self.roster.selection_changed.connect(lambda _record: self._update_buttons())
        roster_card = QFrame()
        roster_card.setProperty("card", True)
        roster_box = QVBoxLayout(roster_card)
        roster_box.setContentsMargins(4, 4, 4, 4)
        roster_box.addWidget(self.roster)
        roster_layout.addWidget(roster_card, 1)
        self.waitlist_label = make_label("", "muted", wrap=True)
        roster_layout.addWidget(self.waitlist_label)

        # Groups that volunteer together (a company team, a youth group), each one entry with a head count.
        groups_row = QHBoxLayout()
        groups_row.setSpacing(8)
        self.groups_label = make_label(tr("Groups"), "strong")
        groups_row.addWidget(self.groups_label)
        groups_row.addStretch(1)
        self.add_group_button = make_button(tr("Add group…"), on_click=self._add_group, icon="users")
        self.group_attended_button = make_button(tr("Group attended"), on_click=self._group_attended)
        self.cancel_group_button = make_button(tr("Cancel group"), on_click=self._cancel_group)
        for button in (self.add_group_button, self.group_attended_button, self.cancel_group_button):
            groups_row.addWidget(button)
        roster_layout.addLayout(groups_row)
        self.groups = RowList(tr("Groups"), min_row=48)
        self.groups.itemSelectionChanged.connect(self._update_group_buttons)
        roster_layout.addWidget(self.groups)

        actions = QHBoxLayout()
        self.sign_up_button = make_button(tr("Sign up a volunteer…"), kind="primary", on_click=self._sign_up)
        self.cancel_button = make_button(tr("Cancel sign-up"), on_click=self._cancel)
        self.attended_button = make_button(tr("Mark attended…"), on_click=self._attended)
        self.no_show_button = make_button(tr("Mark no-show"), on_click=self._no_show)
        self.everyone_button = make_button(tr("Check in everyone"), on_click=self._check_in_everyone)
        self.walk_in_button = make_button(tr("Record walk-in…"), on_click=self._walk_in)
        self.roles_button = make_button(tr("Edit roles…"), on_click=self._edit_roles)
        self.change_role_button = make_button(tr("Change role…"), on_click=self._change_role)
        for button in (self.sign_up_button, self.cancel_button, self.roles_button, self.change_role_button):
            actions.addWidget(button)
        actions.addStretch(1)
        for button in (self.attended_button, self.no_show_button, self.everyone_button, self.walk_in_button):
            actions.addWidget(button)
        roster_layout.addLayout(actions)

        self.impact_row = QWidget()
        impact = QHBoxLayout(self.impact_row)
        impact.setContentsMargins(0, 0, 0, 0)
        self.impact_label = make_label("")
        self.impact_amount = QSpinBox()
        self.impact_amount.setRange(0, MAX_IMPACT_AMOUNT)
        self.save_impact_button = make_button(tr("Save result"), on_click=self._save_impact)
        impact.addWidget(self.impact_label)
        impact.addWidget(self.impact_amount)
        impact.addWidget(self.save_impact_button)
        impact.addStretch(1)
        roster_layout.addWidget(self.impact_row)
        self.tabs.addTab(roster_page, tr("Roster and attendance"))

        # Smart Match tab ----------------------------------------------------
        match_page = QWidget()
        match_layout = QVBoxLayout(match_page)
        match_layout.setContentsMargins(0, 16, 0, 0)
        match_layout.setSpacing(10)
        match_layout.addWidget(
            make_label(
                tr(
                    "Smart Match ranks every eligible volunteer from 0 to 100. Each bar "
                    "shows where the points came from; point at a bar to see the numbers. "
                    "Volunteers who are too young, double-booked, or not yet approved are "
                    "never shown."
                ),
                "muted",
                wrap=True,
            )
        )
        match_layout.addWidget(FactorLegend())
        message_row = QHBoxLayout()
        self.match_message = make_label("", "muted", wrap=True)
        message_row.addWidget(self.match_message, 1)
        self.invite_button = make_button(
            tr("Invite them by email…"), kind="secondary", on_click=self._invite_matches, icon="mail"
        )
        self.invite_button.setToolTip(tr("Opens one email to these volunteers in your mail app (in Bcc)"))
        message_row.addWidget(self.invite_button)
        match_layout.addLayout(message_row)
        self._match_emails: list[str] = []
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        holder = QWidget()
        self.match_list = QVBoxLayout(holder)
        self.match_list.setSpacing(10)
        scroll.setWidget(holder)
        match_layout.addWidget(scroll, 1)
        self.tabs.addTab(match_page, tr("Smart Match"))

        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.rejected.connect(self.reject)
        column.addWidget(close)

        self._refresh()
        self.tabs.setCurrentIndex(start_tab)

    # ------------------------------------------------------------- refreshing

    def _confirmation(self, entry: RosterEntry) -> str:
        """'Confirmed' for sign-ups the volunteer confirmed; blank for anything not upcoming."""
        if entry.assignment.status is not AssignmentStatus.SCHEDULED:
            return ""
        return tr("Confirmed") if entry.assignment.assignment_id in self._confirmed else tr("Not yet")

    def _refresh(self) -> None:
        services, session = self._ctx.services, self._ctx.session
        overview = services.opportunities.shift_overview(session, self._shift_id)
        self._overview = overview
        shift = overview.shift
        now = services.clock.now()
        self._started = shift.has_started(now)
        self.title.setText(overview.opportunity_title)
        self.setWindowTitle(f"{overview.opportunity_title} - {format_when(shift.starts_at)}")
        notes = tr("  Note: {notes}", notes=shift.notes) if shift.notes else ""
        self.when.setText(
            tr("{when} at {place}.", when=format_when(shift.starts_at, shift.ends_at), place=overview.location) + notes
        )
        self.fill.setRange(0, shift.capacity)
        self.fill.setValue(min(overview.filled, shift.capacity))
        set_prop(self.fill, "complete", overview.filled >= shift.capacity)
        filled = tr("{filled} of {capacity} filled. ", filled=overview.filled, capacity=shift.capacity)
        self.fill.setAccessibleDescription(filled)
        if shift.ends_at <= now:
            self.state.setText(filled + tr("This shift is over. Record who attended and how long they served."))
        elif self._started:
            self.state.setText(filled + tr("This shift is under way. You can record attendance now."))
        else:
            self.state.setText(filled + tr_n("{count} spot open.", "{count} spots open.", overview.open_spots))
        self._roles = services.scheduling.roles(session, self._shift_id)
        self._role_order = {role.role.name.casefold(): index for index, role in enumerate(self._roles)}
        self.roles_summary.setText(
            tr(
                "Roles: {roles}",
                roles="; ".join(
                    tr(
                        "{role} {filled} of {capacity}",
                        role=role.role.display_name
                        + (tr(" (needs {skill})", skill=role.role.required_skill) if role.role.required_skill else ""),
                        filled=role.filled,
                        capacity=role.role.capacity,
                    )
                    for role in self._roles
                ),
            )
        )
        entries = services.attendance.roster(session, self._shift_id, include_cancelled=True)
        self._confirmed = services.engagement.confirmed([e.assignment.assignment_id or 0 for e in entries])
        self.roster.set_records(
            entries,
            keep_selection=lambda e: e.assignment.assignment_id,
        )
        waiting = services.scheduling.waitlist(session, self._shift_id)
        self.waitlist_label.setVisible(bool(waiting))
        self.waitlist_label.setText(
            tr_n(
                "Waitlist: {count} person ({names}). The first who qualifies gets the next open spot.",
                "Waitlist: {count} people ({names}). The first who qualifies gets the next open spot.",
                len(waiting),
                names=", ".join(entry.volunteer_name for entry in waiting),
            )
        )
        self._entries = entries
        self._refresh_groups()
        self._update_buttons()
        self._refresh_matches()
        unit = services.opportunities.get(session, shift.opportunity_id).impact_unit
        self.impact_row.setVisible(bool(unit) and self._started)
        self.impact_label.setText(tr("Result ({unit}):", unit=unit))
        self.impact_amount.setAccessibleName(tr("Result ({unit}):", unit=unit))
        self.impact_amount.setValue(shift.impact_amount or 0)

    # -------------------------------------------------------------- groups

    def _refresh_groups(self) -> None:
        groups = self._ctx.services.scheduling.groups(self._ctx.session, self._shift_id)
        self._groups = groups
        self.groups.clear()
        active = [g for g in groups if g.holds_spots]
        self.groups_label.setText(
            tr_n("Groups ({count} person)", "Groups ({count} people)", sum(g.size for g in active))
            if active
            else tr("Groups")
        )
        if not groups:
            self.groups.set_empty(tr("No groups yet. Add a company team or club that volunteers together."))
        for group in groups:
            details = tr(
                "{size} people. Contact: {name}, {email}",
                size=group.size,
                name=group.contact_name,
                email=group.contact_email,
            )
            if group.status is AssignmentStatus.ATTENDED:
                details += ". " + tr("Served {hours} in all.", hours=format_hours(group.total_hours))
            self.groups.add_row(
                group.group_name,
                details,
                icon="users",
                trailing=group.status.label,
                trailing_tone=status_tone(group.status),
                data=group.group_id,
            )
        self.groups.fit_contents(maximum=150)
        self.add_group_button.setEnabled(not self._started and not self._overview.is_full)
        self._update_group_buttons()

    def _selected_group(self) -> GroupSignup | None:
        item = self.groups.currentItem()
        if item is None or not item.isSelected():
            return None
        group_id = item.data(Qt.ItemDataRole.UserRole)
        return next((g for g in self._groups if g.group_id == group_id), None)

    def _update_group_buttons(self) -> None:
        group = self._selected_group()
        scheduled = group is not None and group.status is AssignmentStatus.SCHEDULED
        self.cancel_group_button.setEnabled(scheduled and not self._started)
        self.group_attended_button.setEnabled(scheduled and self._started)

    @guarded
    def _add_group(self) -> None:
        if GroupDialog(self._ctx, self._shift_id, self).exec():
            self._done(tr("Group added."))

    @guarded
    def _group_attended(self) -> None:
        group = self._selected_group()
        if group is not None:
            served = self._ctx.services.scheduling.record_group_attendance(self._ctx.session, group.group_id or 0)
            self._done(
                tr("{name} served {hours} in all.", name=served.group_name, hours=format_hours(served.total_hours))
            )

    @guarded
    def _cancel_group(self) -> None:
        group = self._selected_group()
        if group is not None and confirm(
            self,
            tr("Cancel this group?"),
            tr("{name}'s {size} spots will open up for others.", name=group.group_name, size=group.size),
            tr("Cancel group"),
        ):
            self._ctx.services.scheduling.cancel_group(self._ctx.session, group.group_id or 0)
            self._done(tr("Group cancelled."))

    # --------------------------------------------------------------- email

    def _mail_context(self) -> dict[str, str]:
        overview = self._overview
        return {
            "organization": self._ctx.services.settings.organization_name(),
            "program": overview.opportunity_title,
            "when": format_when(overview.shift.starts_at, overview.shift.ends_at),
        }

    def _email_everyone(self) -> None:
        emails = [e.volunteer_email for e in self._entries if e.assignment.status is AssignmentStatus.SCHEDULED]
        emails += [g.contact_email for g in self._groups if g.status is AssignmentStatus.SCHEDULED]
        subject, body = roster_message(**self._mail_context(), location=self._overview.location)
        self._ctx.events.status_message.emit(compose(emails, subject, body))

    def _thank_attendees(self) -> None:
        emails = [e.volunteer_email for e in self._entries if e.assignment.status is AssignmentStatus.ATTENDED]
        emails += [g.contact_email for g in self._groups if g.status is AssignmentStatus.ATTENDED]
        if not emails:
            self._ctx.events.status_message.emit(tr("Thank-you notes are for people marked as attended."))
            return
        subject, body = thank_you_message(**self._mail_context())
        self._ctx.events.status_message.emit(compose(emails, subject, body))

    def _invite_matches(self) -> None:
        subject, body = invitation_message(**self._mail_context(), location=self._overview.location)
        self._ctx.events.status_message.emit(compose(self._match_emails, subject, body))

    @guarded
    def _save_impact(self) -> None:
        self._ctx.services.attendance.record_impact(self._ctx.session, self._shift_id, self.impact_amount.value())
        self._done(tr("Result saved."))

    def _refresh_matches(self) -> None:
        clear_layout(self.match_list)
        self._match_emails = []
        self.invite_button.hide()
        overview = self._overview
        if self._started:
            self.match_message.setText(tr("Smart Match is for upcoming shifts. This one has already started."))
            return
        if overview.opportunity_status is not OpportunityStatus.OPEN:
            self.match_message.setText(tr("Publish this program (set it to Open) to use Smart Match."))
            return
        if overview.is_full:
            self.match_message.setText(tr("This shift is full. Nice work!"))
            return
        matches = self._ctx.services.matching.recommend_volunteers(self._ctx.session, self._shift_id, limit=8)
        self.match_message.setText(
            tr("Top {len} of the eligible volunteers.", len=len(matches))
            if matches
            else tr("No eligible volunteers are free at this time.")
        )
        self._match_emails = [match.volunteer.email for match in matches]
        self.invite_button.setVisible(bool(matches))
        for match in matches:
            volunteer = match.volunteer
            skills = ", ".join(volunteer.sorted_skills()[:4]) or tr("No skills listed yet")
            subtitle = (
                tr("As {role}. {skills}", role=match.role.role.display_name, skills=skills) if match.role else skills
            )
            self.match_list.addWidget(
                MatchCard(
                    title=volunteer.full_name,
                    subtitle=subtitle,
                    score=match.score,
                    factors=match.factors,
                    action_text=tr_for("leader", "Sign up"),
                    on_action=partial(self._sign_up_id, volunteer.volunteer_id or 0),
                    access_notes=match.access_gaps,
                )
            )
        self.match_list.addStretch(1)

    def _update_buttons(self) -> None:
        entry = self.roster.selected()
        status = entry.assignment.status if entry else None
        before, after = not self._started, self._started
        waiting = tr("Available once the shift starts.")
        self._enable(
            self.sign_up_button, before, tr("Sign-ups close when the shift starts. Use Record walk-in instead.")
        )
        self._enable(
            self.cancel_button,
            before and status is AssignmentStatus.SCHEDULED,
            tr("Select a scheduled volunteer before the shift starts."),
        )
        self._enable(
            self.attended_button, after and entry is not None, waiting if before else tr("Select a volunteer first.")
        )
        self._enable(
            self.no_show_button,
            after and status in (AssignmentStatus.SCHEDULED, AssignmentStatus.ATTENDED),
            waiting if before else tr("Select a scheduled volunteer first."),
        )
        anyone_waiting = any(e.assignment.status is AssignmentStatus.SCHEDULED for e in self.roster.records())
        self._enable(
            self.everyone_button, after and anyone_waiting, waiting if before else tr("Everyone is already checked in.")
        )
        self._enable(self.walk_in_button, after, waiting)
        self._enable(self.roles_button, before, tr("Roles are fixed once the shift starts."))
        over = self._overview.shift.ends_at <= self._ctx.services.clock.now()
        self._enable(self.announce_button, not over, tr("This shift is over."))
        self._enable(
            self.change_role_button,
            before and status is AssignmentStatus.SCHEDULED and len(self._roles) > 1,
            tr("Select a scheduled volunteer on a shift with more than one role."),
        )

    @staticmethod
    def _enable(button: QPushButton, enabled: bool, reason_when_disabled: str) -> None:
        button.setEnabled(enabled)
        button.setToolTip("" if enabled else reason_when_disabled)

    # ---------------------------------------------------------------- actions

    def _done(self, message: str) -> None:
        self._ctx.changed(message)
        self._refresh()

    @guarded
    def _sign_up(self) -> None:
        picker = VolunteerPickerDialog(self._ctx, self._shift_id, walk_in=False, parent=self)
        if picker.exec() and picker.volunteer_id is not None:
            self._sign_up_id(picker.volunteer_id)

    @guarded
    def _sign_up_id(self, volunteer_id: int) -> None:
        self._ctx.services.scheduling.sign_up(self._ctx.session, self._shift_id, volunteer_id)
        name = self._ctx.services.volunteers.get(self._ctx.session, volunteer_id).full_name
        self._done(tr("Signed up {name}.", name=name))

    @guarded
    def _announce(self) -> None:
        AnnounceDialog(self._ctx, self._overview.opportunity_title, shift_id=self._shift_id, parent=self).exec()

    @guarded
    def _sign_in_sheet(self) -> None:
        save_sign_in_sheet(self._ctx, self._shift_id, self)

    @guarded
    def _add_to_calendar(self) -> None:
        save_calendar_file(self._ctx, self._shift_id, self)

    @guarded
    def _edit_roles(self) -> None:
        if RolesDialog(self._ctx, self._shift_id, self._roles, self).exec():
            self._done(tr("Roles saved."))

    @guarded
    def _change_role(self) -> None:
        entry = self.roster.selected()
        if entry is None:
            return
        dialog = RoleChoiceDialog(self._roles, entry, self)
        if dialog.exec() and dialog.role_id is not None:
            self._ctx.services.scheduling.change_role(
                self._ctx.session, entry.assignment.assignment_id or 0, dialog.role_id
            )
            self._done(tr("Moved {volunteer_name} to a new role.", volunteer_name=entry.volunteer_name))

    @guarded
    def _cancel(self) -> None:
        entry = self.roster.selected()
        if entry is None or not confirm(
            self,
            tr("Cancel sign-up"),
            tr(
                "Cancel {volunteer_name}'s sign-up? Their spot will open for others.",
                volunteer_name=entry.volunteer_name,
            ),
            tr("Cancel sign-up"),
        ):
            return
        self._ctx.services.scheduling.cancel(self._ctx.session, entry.assignment.assignment_id or 0)
        self._done(tr("Cancelled {volunteer_name}'s sign-up.", volunteer_name=entry.volunteer_name))

    @guarded
    def _attended(self) -> None:
        entry = self.roster.selected()
        if entry is None:
            return
        dialog = HoursDialog(entry.volunteer_name, self._overview.shift, self)
        if dialog.exec():
            self._ctx.services.attendance.record_attendance(
                self._ctx.session, entry.assignment.assignment_id or 0, dialog.hours.value()
            )
            self._done(
                tr(
                    "Recorded {format_hours} for {volunteer_name}.",
                    format_hours=format_hours(dialog.hours.value()),
                    volunteer_name=entry.volunteer_name,
                )
            )

    @guarded
    def _no_show(self) -> None:
        entry = self.roster.selected()
        if entry is None:
            return
        self._ctx.services.attendance.mark_no_show(self._ctx.session, entry.assignment.assignment_id or 0)
        self._done(tr("Marked {volunteer_name} as a no-show.", volunteer_name=entry.volunteer_name))

    @guarded
    def _check_in_everyone(self) -> None:
        count = self._ctx.services.attendance.check_in_everyone(self._ctx.session, self._shift_id)
        self._done(
            tr_n(
                "Checked in {count} volunteer for the full shift.",
                "Checked in {count} volunteers for the full shift.",
                count,
            )
        )

    @guarded
    def _walk_in(self) -> None:
        picker = VolunteerPickerDialog(self._ctx, self._shift_id, walk_in=True, parent=self)
        if not picker.exec() or picker.volunteer_id is None:
            return
        name = self._ctx.services.volunteers.get(self._ctx.session, picker.volunteer_id).full_name
        dialog = HoursDialog(name, self._overview.shift, self)
        if dialog.exec():
            self._ctx.services.attendance.record_walk_in(
                self._ctx.session, self._shift_id, picker.volunteer_id, dialog.hours.value()
            )
            self._done(tr("Recorded a walk-in for {name}.", name=name))


class RoleChoiceDialog(QDialog):
    """Pick another role for someone already signed up."""

    def __init__(self, roles: list[RoleOverview], entry: RosterEntry, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.role_id: int | None = None
        self.setWindowTitle(tr("Change role"))
        column = QVBoxLayout(self)
        column.setContentsMargins(24, 24, 24, 16)
        column.setSpacing(16)
        column.addWidget(make_label(tr("Change role"), "title"))
        column.addWidget(
            make_label(tr("Choose a new role for {name}.", name=entry.volunteer_name), "subtitle", wrap=True)
        )
        self.choice = QComboBox()
        self.choice.setAccessibleName(tr("Role"))
        for role in roles:
            if role.role.role_id == entry.assignment.role_id:
                continue
            label = tr("{role} ({count} open)", role=role.role.display_name, count=role.open_spots)
            if role.role.required_skill:
                label += tr(" (needs {skill})", skill=role.role.required_skill)
            self.choice.addItem(label, role.role.role_id)
        column.addWidget(self.choice)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        ok.setText(tr("Move"))
        ok.setProperty("kind", "primary")
        buttons.accepted.connect(self._choose)
        buttons.rejected.connect(self.reject)
        column.addWidget(buttons)

    def _choose(self) -> None:
        self.role_id = self.choice.currentData()
        self.accept()


def open_shift(ctx: AppContext, shift_id: int, parent: QWidget | None, *, smart_match: bool = False) -> None:
    """Open the shift workspace (leaders only)."""
    if not ctx.session.can(Permission.RECORD_ATTENDANCE):
        return
    dialog = ShiftDetailDialog(ctx, shift_id, start_tab=MATCH_TAB if smart_match else ROSTER_TAB, parent=parent)
    dialog.exec()
