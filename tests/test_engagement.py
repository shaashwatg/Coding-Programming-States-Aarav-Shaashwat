"""Logged hours, shift feedback, the waiver, confirmations, the leaderboard, and duplicating programs."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from servesync.core.errors import BusinessRuleError, PermissionDeniedError, ValidationError
from servesync.core.security import waiver_fingerprint
from servesync.models import HourLogStatus, OpportunityStatus
from servesync.services import FixedClock, Services
from servesync.services.rules import signature_matches, waiver_is_current
from tests.conftest import NOW, SATURDAY_9AM, World
from tests.factories import ADMIN, COORDINATOR, volunteer_session

WAIVER = "I understand volunteering involves some risk and I agree to follow staff instructions."


# ------------------------------------------------------------------ logged hours


def test_volunteer_logs_hours_and_a_leader_approves(services: Services, world: World) -> None:
    ana = volunteer_session(world.ana_id)
    log = services.engagement.log_hours(
        ana, world.ana_id, served_on=NOW.date() - timedelta(days=1), hours="2.5", description="Sorted donations"
    )
    assert log.status is HourLogStatus.PENDING
    assert [entry.log_id for entry in services.engagement.pending_logs(COORDINATOR)] == [log.log_id]
    assert services.engagement.approved_hours(ana, world.ana_id) == 0

    approved = services.engagement.review_log(COORDINATOR, log.log_id or 0, approve=True)
    assert approved.status is HourLogStatus.APPROVED
    assert approved.reviewed_by == "coordinator"
    assert services.engagement.approved_hours(ana, world.ana_id) == 2.5
    assert services.engagement.pending_logs(COORDINATOR) == []


def test_declining_needs_a_reason_the_volunteer_sees(services: Services, world: World) -> None:
    ana = volunteer_session(world.ana_id)
    log = services.engagement.log_hours(
        ana, world.ana_id, served_on=NOW.date(), hours=1, description="Called new volunteers"
    )
    with pytest.raises(ValidationError):
        services.engagement.review_log(COORDINATOR, log.log_id or 0, approve=False)
    declined = services.engagement.review_log(
        COORDINATOR, log.log_id or 0, approve=False, reason="Please log this under the phone bank shift."
    )
    assert declined.status is HourLogStatus.DECLINED
    assert services.engagement.hour_logs(ana, world.ana_id)[0].response.startswith("Please log")
    with pytest.raises(BusinessRuleError, match="already reviewed"):
        services.engagement.review_log(COORDINATOR, log.log_id or 0, approve=True)


@pytest.mark.parametrize(
    ("served_on", "hours", "description", "field"),
    [
        (NOW.date() + timedelta(days=1), 2, "Tomorrow", "served_on"),
        (NOW.date(), 0, "Nothing", "hours"),
        (NOW.date(), 13, "Too long", "hours"),
        (NOW.date(), 2, "   ", "description"),
    ],
)
def test_logged_hours_are_checked(
    services: Services, world: World, served_on: date, hours: float, description: str, field: str
) -> None:
    with pytest.raises(ValidationError) as caught:
        services.engagement.log_hours(
            volunteer_session(world.ana_id), world.ana_id, served_on=served_on, hours=hours, description=description
        )
    assert field in caught.value.errors


def test_volunteers_only_log_and_withdraw_their_own(services: Services, world: World) -> None:
    ana, ben = volunteer_session(world.ana_id), volunteer_session(world.ben_id)
    with pytest.raises(PermissionDeniedError):
        services.engagement.log_hours(ben, world.ana_id, served_on=NOW.date(), hours=1, description="Not mine")
    log = services.engagement.log_hours(ana, world.ana_id, served_on=NOW.date(), hours=1, description="Mine")
    with pytest.raises(PermissionDeniedError):
        services.engagement.withdraw_log(ben, log.log_id or 0)
    services.engagement.withdraw_log(ana, log.log_id or 0)
    assert services.engagement.hour_logs(ana, world.ana_id) == []


def test_hours_a_leader_enters_are_approved_at_once(services: Services, world: World) -> None:
    log = services.engagement.log_hours(
        COORDINATOR, world.ana_id, served_on=NOW.date(), hours=3, description="Drove the van"
    )
    assert log.status is HourLogStatus.APPROVED
    with pytest.raises(BusinessRuleError, match="still waiting"):
        services.engagement.withdraw_log(COORDINATOR, log.log_id or 0)


def test_approved_hours_count_toward_the_goal(services: Services, world: World) -> None:
    ana = volunteer_session(world.ana_id)
    services.volunteers.set_hour_goal(ana, world.ana_id, 10, date(2027, 6, 1))
    log = services.engagement.log_hours(ana, world.ana_id, served_on=NOW.date(), hours=4, description="Tutoring")
    progress = services.volunteers.hour_goal_progress(ana, world.ana_id)
    assert progress is not None and progress.served == 0
    services.engagement.review_log(COORDINATOR, log.log_id or 0, approve=True)
    progress = services.volunteers.hour_goal_progress(ana, world.ana_id)
    assert progress is not None and progress.served == 4


# ---------------------------------------------------------------------- feedback


def _served(services: Services, clock: FixedClock, world: World) -> int:
    signup = services.scheduling.sign_up(COORDINATOR, world.shift_id, world.ana_id)
    clock.set(SATURDAY_9AM + timedelta(hours=4))
    services.attendance.record_attendance(COORDINATOR, signup.assignment_id or 0)
    return signup.assignment_id or 0


def test_volunteers_rate_shifts_they_served(services: Services, clock: FixedClock, world: World) -> None:
    ana = volunteer_session(world.ana_id)
    assignment_id = _served(services, clock, world)
    assert [r.assignment.assignment_id for r in services.engagement.awaiting_feedback(ana, world.ana_id)] == [
        assignment_id
    ]
    services.engagement.give_feedback(ana, assignment_id, rating=5, comment="Great team!")
    assert services.engagement.awaiting_feedback(ana, world.ana_id) == []
    summary = services.engagement.feedback_summary(COORDINATOR, world.opportunity_id)
    assert (summary.count, summary.average) == (1, 5.0)
    comments = services.engagement.program_feedback(COORDINATOR, world.opportunity_id)
    assert comments[0].comment == "Great team!"

    services.engagement.give_feedback(ana, assignment_id, rating=4)  # changing your mind replaces the rating
    assert services.engagement.feedback_summary(COORDINATOR, world.opportunity_id).average == 4.0


def test_feedback_rules(services: Services, clock: FixedClock, world: World) -> None:
    signup = services.scheduling.sign_up(COORDINATOR, world.shift_id, world.ana_id)
    ana = volunteer_session(world.ana_id)
    with pytest.raises(BusinessRuleError, match="after you've served"):
        services.engagement.give_feedback(ana, signup.assignment_id or 0, rating=5)
    assignment_id = signup.assignment_id or 0
    clock.set(SATURDAY_9AM + timedelta(hours=4))
    services.attendance.record_attendance(COORDINATOR, assignment_id)
    with pytest.raises(BusinessRuleError, match="Only the volunteer"):
        services.engagement.give_feedback(volunteer_session(world.ben_id), assignment_id, rating=5)
    with pytest.raises(ValidationError):
        services.engagement.give_feedback(ana, assignment_id, rating=6)
    with pytest.raises(PermissionDeniedError):
        services.engagement.feedback_summary(ana, world.opportunity_id)


# ------------------------------------------------------------------------ waiver


def test_waiver_rules_are_pure() -> None:
    now = NOW
    assert waiver_is_current(None, "", "", now)  # no waiver in use
    assert not waiver_is_current(None, "", WAIVER, now)
    signed = now - timedelta(days=30)
    assert waiver_is_current(signed, waiver_fingerprint(WAIVER), WAIVER, now)
    assert waiver_is_current(signed, waiver_fingerprint(WAIVER), WAIVER.replace(" ", "  "), now)  # spacing only
    assert not waiver_is_current(signed, waiver_fingerprint(WAIVER), WAIVER + " New clause.", now)
    assert not waiver_is_current(now - timedelta(days=400), waiver_fingerprint(WAIVER), WAIVER, now)
    assert signature_matches("  ana   SMITH ", ["Ana Smith"])
    assert not signature_matches("Ana", ["Ana Smith"])


def test_volunteers_sign_the_waiver_before_signing_up(services: Services, world: World) -> None:
    ana = volunteer_session(world.ana_id)
    services.engagement.set_waiver_text(ADMIN, WAIVER)
    assert services.engagement.needs_waiver(ana, world.ana_id)
    with pytest.raises(BusinessRuleError, match="waiver"):
        services.scheduling.sign_up(ana, world.shift_id, world.ana_id)
    # A coordinator can still schedule someone (for example, by phone).
    services.scheduling.sign_up(COORDINATOR, world.shift_id, world.ben_id)

    volunteer = services.volunteers.get(ana, world.ana_id)
    with pytest.raises(ValidationError):
        services.engagement.sign_waiver(ana, world.ana_id, "Someone Else")
    with pytest.raises(BusinessRuleError):
        services.engagement.sign_waiver(COORDINATOR, world.ana_id, volunteer.legal_name)
    services.engagement.sign_waiver(ana, world.ana_id, volunteer.legal_name.upper())
    assert not services.engagement.needs_waiver(ana, world.ana_id)
    services.scheduling.sign_up(ana, world.shift_id, world.ana_id)

    services.engagement.set_waiver_text(ADMIN, WAIVER + " Photos may be taken.")
    assert services.engagement.needs_waiver(ana, world.ana_id)  # new wording, new signature


def test_only_admins_change_the_waiver(services: Services) -> None:
    with pytest.raises(PermissionDeniedError):
        services.engagement.set_waiver_text(COORDINATOR, WAIVER)


# ------------------------------------------------------------------ confirmations


def test_confirming_an_upcoming_sign_up(services: Services, clock: FixedClock, world: World) -> None:
    ana = volunteer_session(world.ana_id)
    signup = services.scheduling.sign_up(COORDINATOR, world.shift_id, world.ana_id)
    assignment_id = signup.assignment_id or 0
    clock.set(SATURDAY_9AM - timedelta(days=10))
    with pytest.raises(BusinessRuleError, match="7 days"):
        services.engagement.confirm_signup(ana, assignment_id)
    clock.set(SATURDAY_9AM - timedelta(days=2))
    with pytest.raises(BusinessRuleError):
        services.engagement.confirm_signup(volunteer_session(world.ben_id), assignment_id)
    assert services.engagement.confirmed([assignment_id]) == set()
    services.engagement.confirm_signup(ana, assignment_id)
    assert services.engagement.confirmed([assignment_id]) == {assignment_id}
    clock.set(SATURDAY_9AM + timedelta(minutes=5))
    with pytest.raises(BusinessRuleError, match="already started"):
        services.engagement.confirm_signup(ana, assignment_id)


# -------------------------------------------------------------------- leaderboard


def test_leaderboard_lists_only_people_who_opt_in(services: Services, world: World) -> None:
    ana, ben = volunteer_session(world.ana_id), volunteer_session(world.ben_id)
    for volunteer_id, hours in ((world.ana_id, 3), (world.ben_id, 5)):
        services.engagement.log_hours(
            COORDINATOR, volunteer_id, served_on=NOW.date(), hours=hours, description="Event setup"
        )
    assert services.engagement.leaderboard(ana) == []
    services.engagement.set_on_leaderboard(ana, world.ana_id, True)
    board = services.engagement.leaderboard(ben)
    assert [(entry.rank, entry.hours) for entry in board] == [(1, 3.0)]
    assert board[0].display_name.endswith(".")  # first name and last initial only
    services.engagement.set_on_leaderboard(ben, world.ben_id, True)
    assert [entry.volunteer_id for entry in services.engagement.leaderboard(ana)] == [world.ben_id, world.ana_id]
    services.engagement.set_on_leaderboard(ana, world.ana_id, False)
    assert not services.engagement.on_leaderboard(ana, world.ana_id)
    with pytest.raises(PermissionDeniedError):
        services.engagement.set_on_leaderboard(ben, world.ana_id, True)


# ----------------------------------------------------------------- duplicating


def test_duplicating_a_program_makes_a_draft_copy(services: Services, world: World) -> None:
    original = services.opportunities.get(COORDINATOR, world.opportunity_id)
    copy = services.opportunities.duplicate(COORDINATOR, world.opportunity_id)
    assert copy.opportunity_id != original.opportunity_id
    assert copy.status is OpportunityStatus.DRAFT
    assert copy.title == f"Copy of {original.title}"
    assert copy.required_skills == original.required_skills
    with pytest.raises(PermissionDeniedError):
        services.opportunities.duplicate(volunteer_session(world.ana_id), world.opportunity_id)


# ------------------------------------------------------------------- group sign-ups


def _group(services: Services, world: World, size: object = 3, **extra: object):  # type: ignore[no-untyped-def]
    return services.scheduling.add_group(
        COORDINATOR,
        world.shift_id,
        group_name="Lakeside High Key Club",
        contact_name="Dana Wells",
        contact_email="dana.wells@example.org",
        size=size,
        **extra,  # type: ignore[arg-type]
    )


def test_a_group_holds_spots_like_individuals(services: Services, world: World) -> None:
    before = services.opportunities.shift_overview(COORDINATOR, world.shift_id)
    group = _group(services, world, size=2)
    after = services.opportunities.shift_overview(COORDINATOR, world.shift_id)
    assert after.filled == before.filled + 2
    assert group.role_id is not None
    assert [g.group_name for g in services.scheduling.groups(COORDINATOR, world.shift_id)] == ["Lakeside High Key Club"]


def test_a_group_must_fit_the_open_spots(services: Services, world: World) -> None:
    capacity = services.opportunities.shift_overview(COORDINATOR, world.shift_id).shift.capacity
    with pytest.raises(BusinessRuleError, match="won't fit"):
        _group(services, world, size=capacity + 1)
    with pytest.raises(ValidationError) as caught:
        _group(services, world, size=1)
    assert "size" in caught.value.errors
    with pytest.raises(ValidationError):
        services.scheduling.add_group(
            COORDINATOR, world.shift_id, group_name="", contact_name="X Y", contact_email="bad", size=3
        )


def test_a_full_shift_after_a_group_turns_individuals_away(services: Services, world: World) -> None:
    overview = services.opportunities.shift_overview(COORDINATOR, world.shift_id)
    _group(services, world, size=overview.open_spots)
    assert services.opportunities.shift_overview(COORDINATOR, world.shift_id).is_full
    with pytest.raises(BusinessRuleError):
        services.scheduling.sign_up(COORDINATOR, world.shift_id, world.ana_id)


def test_cancelling_a_group_frees_its_spots_for_the_waitlist(services: Services, world: World) -> None:
    overview = services.opportunities.shift_overview(COORDINATOR, world.shift_id)
    group = _group(services, world, size=overview.open_spots)
    place = services.scheduling.join_waitlist(volunteer_session(world.ana_id), world.shift_id, world.ana_id)
    assert place == 1
    services.scheduling.cancel_group(COORDINATOR, group.group_id or 0)
    roster = services.attendance.roster(COORDINATOR, world.shift_id)
    assert world.ana_id in {entry.assignment.volunteer_id for entry in roster}
    with pytest.raises(BusinessRuleError):
        services.scheduling.cancel_group(COORDINATOR, group.group_id or 0)


def test_group_attendance_counts_toward_the_month(services: Services, clock: FixedClock, world: World) -> None:
    group = _group(services, world, size=2)
    with pytest.raises(BusinessRuleError, match="started"):
        services.scheduling.record_group_attendance(COORDINATOR, group.group_id or 0)
    clock.set(SATURDAY_9AM + timedelta(hours=4))
    before = services.dashboard.leader_summary(COORDINATOR).hours_this_month
    served = services.scheduling.record_group_attendance(COORDINATOR, group.group_id or 0, hours_each="2.5")
    assert served.total_hours == 5.0
    assert services.dashboard.leader_summary(COORDINATOR).hours_this_month == before + 5.0


def test_only_leaders_manage_groups(services: Services, world: World) -> None:
    with pytest.raises(PermissionDeniedError):
        services.scheduling.add_group(
            volunteer_session(world.ana_id),
            world.shift_id,
            group_name="Friends",
            contact_name="Ana Smith",
            contact_email="ana@example.org",
            size=2,
        )
