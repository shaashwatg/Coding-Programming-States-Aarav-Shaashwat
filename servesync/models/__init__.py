"""
Domain models — the vocabulary of the problem, independent of storage or UI.

Import from here so the rest of the program never depends on file layout::

    from servesync.models import Volunteer, Shift, AssignmentStatus
"""

from servesync.models.account import UserAccount
from servesync.models.assignment import Assignment
from servesync.models.engagement import (
    GROUP_MAX_SIZE,
    GROUP_MIN_SIZE,
    MAX_LOGGED_HOURS,
    FeedbackSummary,
    GroupSignup,
    HourLog,
    LeaderboardEntry,
    ShiftFeedback,
    WaiverSignature,
)
from servesync.models.enums import (
    AccessNeed,
    ActivityKind,
    AssignmentStatus,
    CredentialKind,
    DayPart,
    HourLogStatus,
    MessageDuration,
    NoticeKind,
    OpportunityCategory,
    OpportunityStatus,
    RecruitmentSource,
    Theme,
    UserRole,
    VolunteerStatus,
    Weekday,
)
from servesync.models.opportunity import Opportunity, Shift
from servesync.models.preferences import Appearance
from servesync.models.read_models import (
    ActivityItem,
    Announcement,
    ChangeEntry,
    DeletionRequest,
    IssuedDocument,
    Notice,
    RosterEntry,
    ServiceFact,
    ServiceRecord,
    ShiftOverview,
    VolunteerParticipation,
    WaitlistEntry,
)
from servesync.models.role import RoleOverview, ShiftRole
from servesync.models.volunteer import AvailabilitySlot, Certification, Volunteer, access_gaps

__all__ = [
    "GROUP_MAX_SIZE",
    "GROUP_MIN_SIZE",
    "MAX_LOGGED_HOURS",
    "AccessNeed",
    "ActivityItem",
    "ActivityKind",
    "Announcement",
    "Appearance",
    "Assignment",
    "AssignmentStatus",
    "AvailabilitySlot",
    "Certification",
    "ChangeEntry",
    "CredentialKind",
    "DayPart",
    "DeletionRequest",
    "FeedbackSummary",
    "GroupSignup",
    "HourLog",
    "HourLogStatus",
    "IssuedDocument",
    "LeaderboardEntry",
    "MessageDuration",
    "Notice",
    "NoticeKind",
    "Opportunity",
    "OpportunityCategory",
    "OpportunityStatus",
    "RecruitmentSource",
    "RoleOverview",
    "RosterEntry",
    "ServiceFact",
    "ServiceRecord",
    "Shift",
    "ShiftFeedback",
    "ShiftOverview",
    "ShiftRole",
    "Theme",
    "UserAccount",
    "UserRole",
    "Volunteer",
    "VolunteerParticipation",
    "VolunteerStatus",
    "WaitlistEntry",
    "WaiverSignature",
    "Weekday",
    "access_gaps",
]
