"""Typed C3 workflow records exchanged with a future persistence adapter.

The types intentionally exclude inference scores, model diagnostics, raw OCR,
identity secrets, and other restricted internals. Result evidence is an opaque
eligibility attestation from the persistence boundary; only tests may fabricate
one, and no constructor or generator is exposed from the operational app.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Principal:
    user_id: str
    role: str
    account_status: str
    session_active: bool
    password_change_required: bool
    doctor_id: str | None = None
    doctor_active: bool = False
    patient_id: str | None = None


@dataclass(frozen=True)
class AssignmentRecord:
    assignment_id: str
    doctor_id: str
    patient_id: str
    assigned_at: str
    revoked_at: str | None
    patient_label: str


@dataclass(frozen=True)
class AssessmentRecord:
    assessment_id: str
    assignment_id: str
    patient_id: str
    snapshot_id: str
    snapshot_sha256: str
    current_generation: int
    current_result_id: str | None
    status: str
    review_state: str
    review_version: int
    current_review_id: str | None
    created_at: str
    updated_at: str


@dataclass(frozen=True)
class CurrentResultEvidence:
    """Minimal, non-public proof that a real result is current and eligible.

    The persistence adapter must derive these fields from the selected A1/C2
    parent and its reviewed result/attempt invariants. It must return ``None``
    under SAFE_SCOPE or whenever any pointer, generation, snapshot, authorization
    or integrity check fails. This type carries no scores or model internals.
    """

    result_id: str
    assessment_id: str
    snapshot_id: str
    snapshot_sha256: str
    generation: int
    current_and_verified: bool


@dataclass(frozen=True)
class SnapshotRecord:
    assessment_id: str
    snapshot_id: str
    snapshot_sha256: str
    snapshot_json: Mapping[str, Any]
    # The adapter must call C2's full immutable snapshot/binding verifier before
    # setting this flag; a digest-only read is not sufficient for doctor access.
    verified: bool


@dataclass(frozen=True)
class ReviewRecord:
    review_id: str
    assessment_id: str
    assignment_id: str
    reviewer_user_id: str
    decision: str
    reason_code: str
    rationale: str
    idempotency_key_hash: str
    recorded_at: str


@dataclass(frozen=True)
class FollowUpRecord:
    message_id: str
    assessment_id: str
    assignment_id: str
    review_id: str
    author_user_id: str
    body: str
    prescription_json: Mapping[str, Any] | None
    idempotency_key_hash: str
    created_at: str
    notification_id: str
    delivery_state: str
    notification_version: int
    read_at: str | None


@dataclass(frozen=True)
class NotificationRecord:
    notification_id: str
    recipient_user_id: str
    patient_id: str
    assessment_id: str
    review_id: str | None
    message_id: str | None
    notification_type: str
    system_event_key: str | None
    delivery_state: str
    version: int
    created_at: str
    read_at: str | None


@dataclass(frozen=True)
class DocumentRecord:
    document_id: str
    patient_id: str
    storage_key: str
    original_filename_sanitized: str
    declared_media_type: str
    byte_size: int
    content_sha256: str | None


@dataclass(frozen=True)
class DocumentBindingRecord:
    binding_id: str
    assessment_id: str
    assignment_id: str
    patient_id: str
    document_id: str
    extraction_id: str | None
    extraction_version: int | None
    document_sha256_at_bind: str
    attachment_role: str


@dataclass(frozen=True)
class DocumentAcknowledgementRecord:
    acknowledgement_id: str
    assignment_id: str
    assessment_id: str
    document_id: str
    binding_id: str
    extraction_id: str | None
    extraction_version: int | None
    actor_user_id: str
    acknowledged_at: str
    idempotency_key_hash: str


@dataclass(frozen=True)
class ExtractionEventRecord:
    event_id: str
    document_id: str
    extraction_id: str | None
    extraction_version: int | None
    event_type: str
    actor_user_id: str
    actor_role: str
    recorded_at: str


@dataclass(frozen=True)
class MessageProjection:
    message_id: str
    patient_id: str
    assignment_id: str
    assessment_id: str
    review_id: str
    body: str
    prescription_json: Mapping[str, Any] | None
    created_at: str
    notification_id: str
    delivery_state: str
    notification_version: int
    read_at: str | None


@dataclass(frozen=True)
class NotificationProjection:
    notification_id: str
    recipient_user_id: str
    patient_id: str
    assignment_id: str
    assessment_id: str
    notification_type: str
    review_id: str | None
    message_id: str | None
    system_event_key: str | None
    delivery_state: str
    version: int
    created_at: str
    read_at: str | None


@dataclass(frozen=True)
class HistoryRecord:
    """Source row plus scope fields; public projection is rebuilt by C3 code."""

    kind: str
    resource_id: str
    event_time: str
    patient_id: str
    assignment_id: str | None
    fields: Mapping[str, Any]


@dataclass(frozen=True)
class DocumentContent:
    """Verified, fully buffered DOC8 result, safe to convert to a response."""

    data: bytes
    media_type: str
    filename: str
    headers: Mapping[str, str]
