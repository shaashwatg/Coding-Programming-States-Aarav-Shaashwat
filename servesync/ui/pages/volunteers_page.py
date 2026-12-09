"""
Volunteers: search, review applicants, and keep records current.

Master-detail layout: the list on the left stays put while the right side
shows everything about the selected person, so coordinators never lose
their place. Each person has an initials avatar and a status tag, so the list
reads as people; the profile shows details as labeled pairs and skills as tags.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from servesync.core.i18n import mark, tr, tr_n
from servesync.models import AccessNeed, AssignmentStatus, Volunteer, VolunteerParticipation, VolunteerStatus
from servesync.services import Permission
from servesync.ui.context import AppContext
from servesync.ui.dialogs.data_dialogs import ImportDialog
from servesync.ui.dialogs.engagement_dialogs import HourReviewDialog
from servesync.ui.dialogs.volunteer_dialog import VolunteerDialog
from servesync.ui.pages.base import Page
from servesync.ui.widgets.common import (
    EnumComboBox,
    PageHeader,
    Panel,
    add_search_icon,
    confirm,
    format_date,
    format_hours,
    format_when,
    guarded,
    make_button,
    make_label,
    set_prop,
)
from servesync.ui.widgets.elements import Avatar, FactList, Tag, divider, status_tone
from servesync.ui.widgets.lists import RowList
from servesync.ui.widgets.table import PERSON, TAG, Column, RecordTable


def describe_availability(volunteer: Volunteer) -> str:
    """Availability in words, such as "Mon Evening, Sat Morning"."""
    slots = volunteer.sorted_availability()
    return ", ".join(slot.label for slot in slots) if slots else tr("Not listed yet")


def describe_participation(stats: VolunteerParticipation | None) -> str:
    """Attendance in words, or "No shifts yet" for newcomers."""
    if stats is None or (stats.shifts_attended == 0 and stats.no_shows == 0 and stats.upcoming_shifts == 0):
        return tr("No shifts yet.")
    reliability = (
        tr("showed up {reliability:.0%} of the time", reliability=stats.reliability)
        if stats.reliability is not None
        else tr("no completed shifts yet")
    )
    return tr_n(
        "{hours} over {count} shift, {reliability}, {upcoming} upcoming.",
        "{hours} over {count} shifts, {reliability}, {upcoming} upcoming.",
        stats.shifts_attended,
        hours=format_hours(stats.total_hours),
        reliability=reliability,
        upcoming=stats.upcoming_shifts,
    )


class VolunteerProfileCard(Panel):
    """Everything about one volunteer: who they are at the top, then labeled details (easy to scan)."""

    def __init__(self, *, show_notes: bool) -> None:
        super().__init__(card=True)
        self._show_notes = show_notes
        top = QHBoxLayout()
        top.setSpacing(14)
        self.avatar = Avatar("", 52)
        top.addWidget(self.avatar, 0, Qt.AlignmentFlag.AlignTop)
        who = QVBoxLayout()
        who.setSpacing(2)
        self.name = make_label("", "heading", wrap=True)
        self.status = make_label("", "muted", wrap=True)
        who.addWidget(self.name)
        who.addWidget(self.status)
        who.addStretch(1)
        top.addLayout(who, 1)
        self.tag = Tag()
        top.addWidget(self.tag, 0, Qt.AlignmentFlag.AlignTop)
        self.body.addLayout(top)
        self.body.addWidget(divider())
        self.facts = FactList(label_width=132)
        self.body.addWidget(self.facts)
        #: Buttons for this person (the Volunteers page adds Edit, Approve, Archive, Delete here).
        self.action_row = QHBoxLayout()
        self.action_row.setSpacing(8)
        self.body.addLayout(self.action_row)

    def show_volunteer(
        self,
        volunteer: Volunteer,
        stats: VolunteerParticipation | None,
        extra: list[tuple[str, str]] | None = None,
    ) -> None:
        """Fill the profile card for the selected volunteer."""
        self.avatar.set_name(volunteer.full_name)
        self.name.setText(volunteer.name_with_pronouns)
        self.tag.set_tag(volunteer.status.label, status_tone(volunteer.status))
        age = volunteer.age()
        minor = tr(" (minor; guardian contact on file)") if volunteer.is_minor() else ""
        self.status.setText(
            tr(
                "{label} volunteer since {format_date}. Age {age}{minor}.",
                label=volunteer.status.label,
                format_date=format_date(volunteer.joined_on),
                age=age,
                minor=minor,
            )
        )
        emergency = (
            f"{volunteer.emergency_contact_name}, {volunteer.display_emergency_phone}"
            if volunteer.emergency_contact_name
            else tr("None listed")
        )
        facts: list[tuple[str, str | list[str]]] = []
        if volunteer.preferred_name:
            facts.append((tr("Legal name (for safety records)"), volunteer.legal_name))
        facts += [
            (tr("Email"), volunteer.email),
            (tr("Phone"), volunteer.display_phone),
            (tr("Emergency contact"), emergency),
            (tr("Skills"), list(volunteer.sorted_skills()) or tr("None listed yet")),
            (tr("Usually free"), describe_availability(volunteer)),
            (tr("Service"), describe_participation(stats)),
        ]
        facts += list(extra or [])
        if volunteer.access_needs:
            facts.append((tr("What helps"), [need.label for need in AccessNeed if need in volunteer.access_needs]))
        if self._show_notes:
            facts.append((tr("Heard about us"), volunteer.recruitment_source.label))
            if volunteer.certifications:
                held = sorted(volunteer.certifications, key=lambda c: c.name.casefold())
                facts.append(
                    (
                        tr("Certifications"),
                        ", ".join(tr("{name} (to {day})", name=c.name, day=format_date(c.expires_on)) for c in held),
                    )
                )
            if volunteer.referred_by:
                facts.append((tr("Referred by"), volunteer.referred_by))
            if volunteer.notes:
                facts.append((tr("Notes"), volunteer.notes))
        self.facts.set_facts(facts)
        self.setAccessibleName(tr("Profile of {full_name}", full_name=volunteer.full_name))


class VolunteersPage(Page):
    """Volunteers: search, filter, approve, archive, import and edit volunteers."""

    key = "volunteers"
    title = mark("Volunteers")
    icon_name = "users"

    def __init__(self, ctx: AppContext) -> None:
        super().__init__(ctx)
        self._stats: dict[int, VolunteerParticipation] = {}
        self.layout_.addWidget(
            PageHeader(
                tr("Volunteers"),
                tr(
                    "Search everyone, approve applicants, and keep contact details "
                    "current. Double-click a person to edit their profile."
                ),
                [
                    self._review_button(),
                    make_button(
                        tr("Import…"), tooltip=tr("Add many volunteers from a CSV file"), on_click=self._import
                    ),
                ],
            )
        )
        filters = QHBoxLayout()
        filters.setSpacing(8)
        self.search_box = QLineEdit()
        self.search_box.setPlaceholderText(tr("Search by name, email, or phone"))
        self.search_box.setAccessibleName(tr("Search volunteers"))
        self.search_box.setClearButtonEnabled(True)
        add_search_icon(self.search_box)
        self.search_box.textChanged.connect(lambda _text: self.reload())
        self.status_filter: EnumComboBox[VolunteerStatus] = EnumComboBox(
            VolunteerStatus, all_label=tr("Everyone"), label=lambda status: f"{status.label}s"
        )
        self.status_filter.setAccessibleName(tr("Filter by status"))
        self.status_filter.currentIndexChanged.connect(lambda _index: self.reload())
        self.skill_filter = QComboBox()
        self.skill_filter.setAccessibleName(tr("Filter by skill"))
        self.skill_filter.currentIndexChanged.connect(lambda _index: self.reload())
        filters.addWidget(self.search_box, 2)
        filters.addWidget(self.status_filter, 1)
        filters.addWidget(self.skill_filter, 1)
        self.layout_.addLayout(filters)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        self.table: RecordTable[Volunteer] = RecordTable(
            [
                Column(
                    tr("Name"),
                    lambda v: f"{v.last_name}, {v.given_name}",
                    stretch=True,
                    kind=PERSON,
                    avatar=lambda v: v.full_name,
                    secondary=lambda v: v.email,
                ),
                Column(
                    tr("Status"),
                    lambda v: v.status.label,
                    kind=TAG,
                    tone=lambda v: status_tone(v.status),
                ),
                Column(tr("Phone"), lambda v: v.display_phone, muted=True),
                Column(
                    tr("Hours"),
                    lambda v: format_hours(self._hours(v)),
                    sort=lambda v: self._hours(v),
                    align_right=True,
                ),
            ],
            empty_message=tr("No volunteers match. Try clearing the search or filters."),
            accessible_name=tr("Volunteer list"),
            empty_icon="users",
        )
        self.table.selection_changed.connect(lambda _v: self._show_selected())
        self.table.activated.connect(lambda _v: self._edit())
        people = Panel(card=True, flush=True)
        people.body.setContentsMargins(0, 4, 0, 10)
        people.body.addWidget(self.table)
        splitter.addWidget(people)

        right = QWidget()
        right_column = QVBoxLayout(right)
        right_column.setContentsMargins(16, 0, 0, 0)
        right_column.setSpacing(16)
        self.card = VolunteerProfileCard(show_notes=True)
        right_column.addWidget(self.card)
        self.edit_button = make_button(tr("Edit profile"), on_click=self._edit, icon="pencil")
        self.approve_button = make_button(
            tr("Approve"), kind="secondary", on_click=lambda: self._change(VolunteerStatus.ACTIVE)
        )
        self.archive_button = make_button(tr("Archive"), on_click=lambda: self._change(VolunteerStatus.INACTIVE))
        self.delete_button = make_button(tr("Delete"), kind="danger", on_click=self._delete)
        for button in (self.edit_button, self.approve_button, self.archive_button, self.delete_button):
            self.card.action_row.addWidget(button)
        self.card.action_row.addStretch(1)
        self.history = Panel(tr("Recent service"), flush=True)
        self.history_list = RowList(tr("Recent service"), interactive=False, min_row=50)
        self.history.body.addWidget(self.history_list)
        #: The same history as plain text (one line per shift), for screen readers and tests.
        self.history_text = make_label("", wrap=True)
        self.history_text.hide()
        right_column.addWidget(self.history)
        right_column.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(right)
        splitter.addWidget(scroll)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([620, 440])
        self.layout_.addWidget(splitter, 1)
        self._show_selected()

    def _review_button(self) -> QPushButton:
        self.review_button = make_button(
            tr("Review logged hours"),
            tooltip=tr("Approve or decline hours volunteers reported outside scheduled shifts"),
            on_click=self._review_hours,
            icon="clock",
        )
        self.review_button.setVisible(self.ctx.session.can(Permission.RECORD_ATTENDANCE))
        return self.review_button

    @guarded
    def _review_hours(self) -> None:
        HourReviewDialog(self.ctx, self).exec()
        self.reload()

    def _hours(self, volunteer: Volunteer) -> float:
        stats = self._stats.get(volunteer.volunteer_id or 0)
        return stats.total_hours if stats else 0.0

    def apply_options(self, **options: Any) -> None:
        """Apply a filter passed by another page (for example, show applicants)."""
        status = options.get("status")
        if status:
            self.status_filter.set_value(VolunteerStatus(status))

    @guarded
    def _import(self) -> None:
        dialog = ImportDialog(self.ctx, self)
        dialog.exec()

    def refresh(self) -> None:
        """Reload the volunteers that match the filters."""
        services, session = self.ctx.services, self.ctx.session
        current_skill = self.skill_filter.currentData()
        self.skill_filter.blockSignals(True)
        self.skill_filter.clear()
        self.skill_filter.addItem(tr("Any skill"), None)
        for name in services.volunteers.skill_names():
            self.skill_filter.addItem(name, name)
        self.skill_filter.setCurrentIndex(max(self.skill_filter.findData(current_skill), 0))
        self.skill_filter.blockSignals(False)

        waiting = services.engagement.pending_count(session)
        self.review_button.setText(
            tr("Review logged hours ({count})", count=waiting) if waiting else tr("Review logged hours")
        )
        set_prop(self.review_button, "kind", "secondary" if waiting else None)
        self._stats = {p.volunteer_id: p for p in services.volunteers.participation_all(session)}
        volunteers = services.volunteers.search(
            session,
            status=self.status_filter.value(),
            search=self.search_box.text() if self.search_box else "",
            skill=self.skill_filter.currentData(),
        )
        self.table.set_records(volunteers, keep_selection=lambda v: v.volunteer_id)
        if self.table.selected() is None:
            self.table.select_first()
        self._show_selected()

    def _show_selected(self) -> None:
        volunteer = self.table.selected()
        has = volunteer is not None
        for widget in (self.card, self.history, self.edit_button):
            widget.setVisible(has)
        self.approve_button.setVisible(False)
        self.archive_button.setVisible(False)
        self.delete_button.setVisible(False)
        if volunteer is None:
            return
        stats = self._stats.get(volunteer.volunteer_id or 0)
        engagement = self.ctx.services.engagement
        extra: list[tuple[str, str]] = []
        if engagement.waiver_text().strip():
            signature = engagement.waiver_signature(self.ctx.session, volunteer.volunteer_id or 0)
            extra.append(
                (
                    tr("Waiver"),
                    tr("Signed {day}", day=format_date(signature.signed_at.date()))
                    if signature
                    else tr("Not signed yet"),
                )
            )
        self.card.show_volunteer(volunteer, stats, extra)
        status = volunteer.status
        self.approve_button.setVisible(status is not VolunteerStatus.ACTIVE)
        self.approve_button.setText(tr("Approve") if status is VolunteerStatus.APPLICANT else tr("Reactivate"))
        self.archive_button.setVisible(status is not VolunteerStatus.INACTIVE)
        self.archive_button.setText(tr("Decline") if status is VolunteerStatus.APPLICANT else tr("Archive"))
        can_delete = self.ctx.session.can(Permission.DELETE_RECORDS) and (stats is None or stats.total_hours == 0)
        self.delete_button.setVisible(can_delete)
        records = self.ctx.services.volunteers.history(self.ctx.session, volunteer.volunteer_id or 0)[:5]
        self.history_list.clear()
        if records:
            self.history_text.setText(
                "\n".join(
                    f"• {format_when(r.starts_at)}: {r.opportunity_title} ({r.assignment.status.label.lower()}"
                    + (
                        f", {format_hours(r.assignment.counted_hours)})"
                        if r.assignment.status is AssignmentStatus.ATTENDED
                        else ")"
                    )
                    for r in records
                )
            )
            for record in records:
                attended = record.assignment.status is AssignmentStatus.ATTENDED
                label = record.assignment.status.label
                self.history_list.add_row(
                    record.opportunity_title,
                    format_when(record.starts_at),
                    trailing=f"{label}, {format_hours(record.assignment.counted_hours)}" if attended else label,
                    trailing_tone=status_tone(record.assignment.status),
                )
        else:
            message = tr("No shifts yet. Use Smart Match from any shift to find them a good first fit.")
            self.history_text.setText(message)
            self.history_list.set_empty(message)
        self.history_list.fit_contents(maximum=320)

    @guarded
    def _edit(self) -> None:
        volunteer = self.table.selected()
        if volunteer is None:
            return
        dialog = VolunteerDialog(self.ctx, volunteer, self)
        if dialog.exec() and dialog.saved is not None:
            self.ctx.changed(tr("Saved {full_name}'s profile.", full_name=dialog.saved.full_name))

    @guarded
    def _change(self, status: VolunteerStatus) -> None:
        volunteer = self.table.selected()
        if volunteer is None:
            return
        if status is VolunteerStatus.ACTIVE and volunteer.status is VolunteerStatus.APPLICANT:
            title, question, button = tr("Approve volunteer"), tr("Approve {name}?"), tr("Approve")
        elif status is VolunteerStatus.ACTIVE:
            title, question, button = tr("Reactivate volunteer"), tr("Reactivate {name}?"), tr("Reactivate")
        else:
            title, question, button = tr("Archive volunteer"), tr("Archive {name}?"), tr("Archive")
        detail = (
            tr(" Their upcoming sign-ups will be cancelled so others can take those spots. Their history is kept.")
            if status is VolunteerStatus.INACTIVE and volunteer.status is VolunteerStatus.ACTIVE
            else ""
        )
        if not confirm(self, title, question.format(name=volunteer.full_name) + detail, button):
            return
        result = self.ctx.services.volunteers.change_status(self.ctx.session, volunteer.volunteer_id or 0, status)
        extra = (
            tr_n(
                " Cancelled {count} upcoming sign-up.",
                " Cancelled {count} upcoming sign-ups.",
                result.cancelled_signups,
            )
            if result.cancelled_signups
            else ""
        )
        self.ctx.changed(
            tr("{full_name} is now {label}.{extra}", full_name=volunteer.full_name, label=status.label, extra=extra)
        )

    @guarded
    def _delete(self) -> None:
        volunteer = self.table.selected()
        if volunteer is None or not confirm(
            self,
            tr("Delete volunteer"),
            tr(
                (
                    "Permanently delete {full_name}? This can't be undone. (People with "
                    "service history can only be archived.)"
                ),
                full_name=volunteer.full_name,
            ),
            tr("Delete permanently"),
        ):
            return
        self.ctx.services.volunteers.delete(self.ctx.session, volunteer.volunteer_id or 0)
        self.ctx.changed(tr("Deleted {name}.", name=volunteer.full_name))
