"""
Dialogs for the engagement features (see ``servesync.services.engagement_service``):

* :class:`WaiverDialog` and :func:`ensure_waiver`: read and sign the waiver before a first sign-up.
* :class:`LogHoursDialog`: report service done outside a scheduled shift.
* :class:`FeedbackDialog`: rate a shift you served (1 to 5) and add a comment.
* :class:`HourReviewDialog`: leaders approve or decline logged hours.
* :class:`ProgramFeedbackDialog`: leaders read what volunteers said about a program.
"""

from __future__ import annotations

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QDateEdit,
    QDialog,
    QDoubleSpinBox,
    QHBoxLayout,
    QInputDialog,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from servesync.core.errors import ServeSyncError
from servesync.core.i18n import tr, tr_n
from servesync.models import (
    GROUP_MAX_SIZE,
    GROUP_MIN_SIZE,
    MAX_LOGGED_HOURS,
    HourLog,
    OpportunityStatus,
    ServiceRecord,
    ShiftFeedback,
)
from servesync.ui.context import AppContext
from servesync.ui.widgets.common import (
    format_date,
    format_hours,
    format_when,
    from_qdate,
    guarded,
    make_button,
    make_label,
    set_prop,
    show_error,
)
from servesync.ui.widgets.elements import ATTENTION, SUCCESS
from servesync.ui.widgets.forms import FormDialog
from servesync.ui.widgets.lists import RowList
from servesync.ui.widgets.table import PERSON, Column, RecordTable

# ------------------------------------------------------------------ waiver


class WaiverDialog(FormDialog):
    """The organization's waiver, signed by typing one's full name."""

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(
            tr("Volunteer waiver"),
            tr(
                "Please read the waiver, then type your full name to sign it. "
                "You sign once a year, or again if the waiver changes."
            ),
            parent,
            save_text=tr("Sign the waiver"),
        )
        self._ctx = ctx
        self._volunteer_id = ctx.session.volunteer_id or 0
        text = QTextBrowser()
        text.setPlainText(ctx.services.engagement.waiver_text())
        text.setAccessibleName(tr("Waiver text"))
        text.setMinimumHeight(180)
        text.setProperty("inset", True)
        self.add_field("waiver", tr("Waiver"), text)
        volunteer = ctx.services.volunteers.get(ctx.session, self._volunteer_id)
        self.signature = QLineEdit()
        self.signature.setAccessibleName(tr("Type your full name to sign"))
        self.signature.setPlaceholderText(volunteer.legal_name)
        self.add_field(
            "signature",
            tr("Type your full name to sign"),
            self.signature,
            tr("Typing your name has the same meaning as signing on paper."),
        )
        self.resize(640, 620)

    def submit(self) -> bool:
        """Sign the waiver with the typed name."""
        self._ctx.services.engagement.sign_waiver(self._ctx.session, self._volunteer_id, self.signature.text())
        return True


def ensure_waiver(ctx: AppContext, parent: QWidget | None) -> bool:
    """Before a volunteer signs themselves up: True if no waiver is needed or they just signed it."""
    session = ctx.session
    if session.volunteer_id is None or session.is_leader:
        return True
    if not ctx.services.engagement.needs_waiver(session, session.volunteer_id):
        return True
    if WaiverDialog(ctx, parent).exec():
        ctx.events.status_message.emit(tr("Thanks for signing the waiver."))
        return True
    return False


# -------------------------------------------------------------- logged hours


class LogHoursDialog(FormDialog):
    """Report service done outside a scheduled shift (a coordinator reviews it)."""

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(
            tr("Log hours"),
            tr(
                "Report service you did outside a scheduled shift, such as an errand or work from home. "
                "A coordinator reviews it, and approved hours count toward your total and goal."
            ),
            parent,
            save_text=tr("Send for review"),
        )
        self._ctx = ctx
        self.served_on = QDateEdit()
        self.served_on.setCalendarPopup(True)
        self.served_on.setDisplayFormat("MM/dd/yyyy")
        self.served_on.setDate(QDate.currentDate())
        self.served_on.setMaximumDate(QDate.currentDate())
        self.add_field("served_on", tr("Date served"), self.served_on)
        self.hours = QDoubleSpinBox()
        self.hours.setRange(0.25, MAX_LOGGED_HOURS)
        self.hours.setSingleStep(0.25)
        self.hours.setValue(1.0)
        self.hours.setSuffix(" h")
        self.add_field("hours", tr("Hours"), self.hours)
        self.program = QComboBox()
        self.program.addItem(tr("No particular program"), None)
        for program in ctx.services.opportunities.find_all(ctx.session):
            if program.status is not OpportunityStatus.DRAFT:
                self.program.addItem(program.title, program.opportunity_id)
        self.program.setAccessibleName(tr("Program"))
        self.add_field("opportunity_id", tr("Program (optional)"), self.program)
        self.description = QPlainTextEdit()
        self.description.setPlaceholderText(tr("For example: Picked up a donation and drove it to the pantry"))
        self.description.setFixedHeight(96)
        self.description.setAccessibleName(tr("What you did"))
        self.add_field("description", tr("What you did"), self.description)
        self.resize(600, 560)

    def submit(self) -> bool:
        """Send the self-reported hours for a leader to review."""
        self._ctx.services.engagement.log_hours(
            self._ctx.session,
            self._ctx.session.volunteer_id or 0,
            served_on=from_qdate(self.served_on.date()),
            hours=self.hours.value(),
            description=self.description.toPlainText(),
            opportunity_id=self.program.currentData(),
        )
        return True


def describe_log(log: HourLog) -> tuple[str, str]:
    """(title, details) for one logged-hours row."""
    title = log.description
    details = f"{format_date(log.served_on)}, {format_hours(log.hours)}"
    if log.opportunity_title:
        details += f", {log.opportunity_title}"
    if log.response:
        details += ". " + tr("Coordinator: {response}", response=log.response)
    return title, details


LOG_TONES = {"PENDING": ATTENTION, "APPROVED": SUCCESS, "DECLINED": "danger"}


# ------------------------------------------------------------------ feedback


class FeedbackDialog(FormDialog):
    """Rate a shift you served, from 1 (poor) to 5 (great)."""

    def __init__(self, ctx: AppContext, record: ServiceRecord, parent: QWidget | None = None) -> None:
        super().__init__(
            tr("How did it go?"),
            tr(
                "{title}, {when}. Your rating helps the coordinators make every shift better.",
                title=record.opportunity_title,
                when=format_when(record.starts_at),
            ),
            parent,
            save_text=tr("Send feedback"),
        )
        self._ctx = ctx
        self._assignment_id = record.assignment.assignment_id or 0
        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        self.rating = QButtonGroup(self)
        self.rating.setExclusive(True)
        words = (tr("Poor"), tr("Fair"), tr("Good"), tr("Very good"), tr("Great"))
        for value, word in enumerate(words, start=1):
            button = QPushButton(f"{value}  {word}")
            button.setCheckable(True)
            button.setProperty("segment", True)
            set_prop(button, "first", value == 1)
            set_prop(button, "last", value == len(words))
            button.setAccessibleName(tr("{value} out of 5, {word}", value=value, word=word))
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            self.rating.addButton(button, value)
            row.addWidget(button)
        row.addStretch(1)
        self.add_field("rating", tr("Your rating"), holder)
        self.comment = QPlainTextEdit()
        self.comment.setPlaceholderText(tr("What went well? What could be better?"))
        self.comment.setFixedHeight(110)
        self.comment.setAccessibleName(tr("Comment"))
        self.add_field("comment", tr("Comment (optional)"), self.comment)
        self.resize(640, 460)

    def submit(self) -> bool:
        """Save the star rating and comment."""
        self._ctx.services.engagement.give_feedback(
            self._ctx.session,
            self._assignment_id,
            rating=self.rating.checkedId() if self.rating.checkedId() > 0 else 0,
            comment=self.comment.toPlainText(),
        )
        return True


class ProgramFeedbackDialog(QDialog):
    """What volunteers said about one program: the average rating and each comment."""

    def __init__(self, ctx: AppContext, opportunity_id: int, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("Volunteer feedback"))
        column = QVBoxLayout(self)
        column.setContentsMargins(28, 24, 28, 20)
        column.setSpacing(10)
        column.addWidget(make_label(tr("Volunteer feedback: {title}", title=title), "title", wrap=True))
        summary = ctx.services.engagement.feedback_summary(ctx.session, opportunity_id)
        column.addWidget(make_label(describe_rating(summary.count, summary.average), "muted", wrap=True))
        self.list = RowList(tr("Volunteer feedback"), interactive=False)
        entries: list[ShiftFeedback] = ctx.services.engagement.program_feedback(ctx.session, opportunity_id)
        if not entries:
            self.list.set_empty(tr("No ratings yet. Volunteers are asked after each shift they serve."))
        for entry in entries:
            when = format_when(entry.shift_starts_at) if entry.shift_starts_at else ""
            self.list.add_row(
                entry.comment or tr("(No comment)"),
                f"{entry.volunteer_name}, {when}",
                avatar=entry.volunteer_name,
                trailing=tr("{rating} of 5", rating=entry.rating),
                trailing_tone=SUCCESS if entry.rating >= 4 else (ATTENTION if entry.rating == 3 else "danger"),
            )
        column.addWidget(self.list, 1)
        close = make_button(tr("Close"), on_click=self.accept)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(close)
        column.addLayout(row)
        self.resize(760, 600)


def describe_rating(count: int, average: float) -> str:
    """Ratings in words, such as "4.6 out of 5 from 12 ratings", or "No ratings yet" when there are none."""
    if count == 0:
        return tr("No ratings yet.")
    return tr_n(
        "Rated {average:.1f} out of 5 by {count} volunteer.",
        "Rated {average:.1f} out of 5 by {count} volunteers.",
        count,
        average=average,
    )


# ------------------------------------------------------------- hour review


class HourReviewDialog(QDialog):
    """Leaders approve logged hours, or decline them with a reason."""

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ctx = ctx
        self.setWindowTitle(tr("Review logged hours"))
        column = QVBoxLayout(self)
        column.setContentsMargins(28, 24, 28, 20)
        column.setSpacing(10)
        column.addWidget(make_label(tr("Review logged hours"), "title"))
        column.addWidget(
            make_label(
                tr(
                    "Volunteers reported this service outside scheduled shifts. Approved hours count "
                    "toward their totals; if you decline, say why so they know what to fix."
                ),
                "muted",
                wrap=True,
            )
        )
        self.table: RecordTable[HourLog] = RecordTable(
            [
                Column(
                    tr("Volunteer"),
                    lambda log: log.volunteer_name,
                    kind=PERSON,
                    secondary=lambda log: format_date(log.served_on),
                    sort=lambda log: log.volunteer_name.casefold(),
                ),
                Column(
                    tr("What they did"),
                    lambda log: log.description,
                    stretch=True,
                    secondary=lambda log: log.opportunity_title,
                    tooltip=lambda log: log.description,
                ),
                Column(tr("Hours"), lambda log: format_hours(log.hours), sort=lambda log: log.hours, align_right=True),
            ],
            empty_message=tr("Nothing to review. Logged hours will appear here."),
            accessible_name=tr("Logged hours waiting for review"),
            empty_icon="circle-check",
            edge=12,
        )
        self.table.setMinimumHeight(300)
        self.table.selection_changed.connect(lambda _log: self._update_buttons())
        column.addWidget(self.table, 1)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.approve_button = make_button(tr("Approve"), kind="primary", on_click=self._approve, icon="check")
        self.decline_button = make_button(tr("Decline…"), on_click=self._decline)
        row.addWidget(self.approve_button)
        row.addWidget(self.decline_button)
        row.addStretch(1)
        row.addWidget(make_button(tr("Close"), on_click=self.accept))
        column.addLayout(row)
        self.resize(860, 560)
        self.reload()

    def reload(self) -> None:
        """Show the self-reported hours waiting for review, keeping the current selection."""
        self.table.set_records(
            self._ctx.services.engagement.pending_logs(self._ctx.session), keep_selection=lambda log: log.log_id
        )
        if self.table.selected() is None:
            self.table.select_first()
        self._update_buttons()

    def _update_buttons(self) -> None:
        has = self.table.selected() is not None
        self.approve_button.setEnabled(has)
        self.decline_button.setEnabled(has)

    @guarded
    def _approve(self) -> None:
        log = self.table.selected()
        if log is None:
            return
        self._ctx.services.engagement.review_log(self._ctx.session, log.log_id or 0, approve=True)
        self._ctx.changed(tr("Approved {hours} for {name}.", hours=format_hours(log.hours), name=log.volunteer_name))
        self.reload()

    def _decline(self) -> None:
        log = self.table.selected()
        if log is None:
            return
        reason, ok = QInputDialog.getText(
            self,
            tr("Decline logged hours"),
            tr("Why are you declining {name}'s hours? They will see this.", name=log.volunteer_name),
        )
        if not ok:
            return
        try:
            self._ctx.services.engagement.review_log(self._ctx.session, log.log_id or 0, approve=False, reason=reason)
        except ServeSyncError as error:
            show_error(self, error)
            return
        self._ctx.changed(tr("Declined. {name} will see your reason.", name=log.volunteer_name))
        self.reload()


# ------------------------------------------------------------------- groups


class GroupDialog(FormDialog):
    """Sign up a group that volunteers together (a company team, a youth group, a club)."""

    def __init__(self, ctx: AppContext, shift_id: int, parent: QWidget | None = None) -> None:
        overview = ctx.services.opportunities.shift_overview(ctx.session, shift_id)
        super().__init__(
            tr("Add a group"),
            tr(
                "For a team that volunteers together. The group holds one spot per person; "
                "{count} spots are open on this shift.",
                count=overview.open_spots,
            ),
            parent,
            save_text=tr("Add group"),
        )
        self._ctx = ctx
        self._shift_id = shift_id
        self.group_name = QLineEdit()
        self.group_name.setPlaceholderText(tr("For example: Lakeside High Key Club"))
        self.add_field("group_name", tr("Group name"), self.group_name)
        self.group_size = QSpinBox()
        self.group_size.setRange(GROUP_MIN_SIZE, GROUP_MAX_SIZE)
        self.group_size.setValue(min(max(overview.open_spots, GROUP_MIN_SIZE), 5))
        self.add_field("size", tr("Number of people"), self.group_size, tr("Including the contact person."))
        self.role = QComboBox()
        self.role.addItem(tr("Any role with room"), None)
        roles = ctx.services.scheduling.roles(ctx.session, shift_id)
        if len(roles) > 1:
            for role in roles:
                self.role.addItem(
                    tr("{role} ({count} open)", role=role.role.display_name, count=role.open_spots), role.role.role_id
                )
            self.add_field("role_id", tr("Role"), self.role)
        self.contact_name = QLineEdit()
        self.add_field("contact_name", tr("Contact person"), self.contact_name)
        self.contact_email = QLineEdit()
        self.add_field("contact_email", tr("Contact email"), self.contact_email)
        self.contact_phone = QLineEdit()
        self.add_field("contact_phone", tr("Contact phone (optional)"), self.contact_phone)
        self.resize(600, 660)

    def submit(self) -> bool:
        """Reserve spots on the shift for the group."""
        self._ctx.services.scheduling.add_group(
            self._ctx.session,
            self._shift_id,
            group_name=self.group_name.text(),
            contact_name=self.contact_name.text(),
            contact_email=self.contact_email.text(),
            contact_phone=self.contact_phone.text(),
            size=self.group_size.value(),
            role_id=self.role.currentData(),
        )
        return True
