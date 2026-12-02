"""Closed C3 candidate vocabularies from CP02-R1.

These values are implementation candidates, not served-contract ratification.
Do not add them to shared C1/C2 constants or error catalogues until Central
Engineering approves the corresponding contract/schema delta.
"""

from __future__ import annotations

from typing import Final

CONTRACT_VERSION: Final = "v1"

ROLE_ADMIN: Final = "admin"
ROLE_DOCTOR: Final = "doctor"
ROLE_PATIENT: Final = "patient"
ACCOUNT_ACTIVE: Final = "ACTIVE"

# --- result/review handoff with Arena 1's actual integration ----------------
# A1's successful completion lands at ``INFERENCE_SUCCEEDED``; the review CAS
# owns the schema-admitted ``INFERENCE_SUCCEEDED`` -> ``PENDING_REVIEW``
# transition, so both statuses are durable "genuine result available" states.
ASSESSMENT_INFERENCE_SUCCEEDED: Final = "INFERENCE_SUCCEEDED"
ASSESSMENT_PENDING_REVIEW: Final = "PENDING_REVIEW"
DURABLE_RESULT_STATUSES: Final[tuple[str, ...]] = (
    ASSESSMENT_INFERENCE_SUCCEEDED,
    ASSESSMENT_PENDING_REVIEW,
)

REVIEW_NOT_REVIEWED: Final = "NOT_REVIEWED"
REVIEW_ACCEPTED: Final = "ACCEPTED"
REVIEW_REJECTED: Final = "REJECTED"
REVIEW_REASSESSMENT_REQUESTED: Final = "REASSESSMENT_REQUESTED"
REVIEW_STATES: Final[tuple[str, ...]] = (
    REVIEW_NOT_REVIEWED,
    REVIEW_ACCEPTED,
    REVIEW_REJECTED,
    REVIEW_REASSESSMENT_REQUESTED,
)
REVIEW_DECISIONS: Final[tuple[str, ...]] = (
    REVIEW_ACCEPTED,
    REVIEW_REJECTED,
    REVIEW_REASSESSMENT_REQUESTED,
)

REASON_CODES_BY_DECISION: Final[dict[str, frozenset[str]]] = {
    REVIEW_ACCEPTED: frozenset({"REVIEW_COMPLETE"}),
    REVIEW_REJECTED: frozenset(
        {"OUT_OF_SCOPE", "UNSUPPORTED_INPUT", "DUPLICATE_OR_SUPERSEDED"}
    ),
    REVIEW_REASSESSMENT_REQUESTED: frozenset(
        {
            "INPUT_CLARIFICATION_REQUESTED",
            "DOCUMENT_CLARIFICATION_REQUESTED",
            "UPDATED_INFORMATION_REQUESTED",
        }
    ),
}

EDUCATIONAL_DEMO_KIND: Final = "EDUCATIONAL_DEMO"
EDUCATIONAL_DEMO_ITEMS: Final[frozenset[str]] = frozenset(
    {
        "REVIEW_FABRICATED_REPORT",
        "PRACTICE_INPUT_COMPLETENESS",
        "DISCUSS_DEMO_LIMITATIONS",
        "PREPARE_DEMO_FOLLOW_UP_QUESTIONS",
    }
)

NOTIFICATION_PENDING: Final = "PENDING"
NOTIFICATION_DELIVERED: Final = "DELIVERED"
NOTIFICATION_READ: Final = "READ"
NOTIFICATION_STATES: Final[tuple[str, ...]] = (
    NOTIFICATION_PENDING,
    NOTIFICATION_DELIVERED,
    NOTIFICATION_READ,
)
NOTIFICATION_REVIEW_RECORDED: Final = "system_review_recorded"
NOTIFICATION_FOLLOW_UP_AVAILABLE: Final = "FOLLOW_UP_AVAILABLE"

EVENT_DOCTOR_ACKNOWLEDGED: Final = "DOCTOR_ACKNOWLEDGED"

# Stable rank candidates recommended by CP02-R1 for merged history cursors.
CURSOR_RANKS: Final[dict[str, int]] = {
    "ASSIGNMENT": 5,
    "ASSESSMENT": 10,
    "REVIEW": 20,
    "MESSAGE": 30,
    "NOTIFICATION": 40,
    "ACKNOWLEDGEMENT": 50,
}

MAX_PAGE_SIZE: Final = 100
DEFAULT_PAGE_SIZE: Final = 20
MAX_CURSOR_LENGTH: Final = 96
MAX_DOCUMENT_BYTES: Final = 5 * 1024 * 1024
ALLOWED_DOCUMENT_MEDIA_TYPES: Final[frozenset[str]] = frozenset(
    {"application/pdf", "image/png", "image/jpeg"}
)

# Proposed audit labels. They are metadata-only and need merging into the
# shared, closed C1 audit vocabulary before any route can write them.
AUDIT_REVIEW_RECORDED: Final = "C3_REVIEW_RECORDED"
AUDIT_FOLLOW_UP_CREATED: Final = "C3_FOLLOW_UP_CREATED"
AUDIT_NOTIFICATION_READ: Final = "C3_NOTIFICATION_READ"
AUDIT_DOCUMENT_ACKNOWLEDGED: Final = "C3_DOCUMENT_ACKNOWLEDGED"
