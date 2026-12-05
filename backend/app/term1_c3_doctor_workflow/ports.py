"""Persistence boundary required by the C3 domain service.

The production SQL adapter is intentionally owned by Central Engineering: it
must bind these operations to the selected A1 parent, the approved C3 schema,
C1's transaction/auth/audit/idempotency services, and C2's immutable document
records. The test-only adapter lives under ``tests/backend/c3`` and is never
imported by the application.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from contextlib import AbstractContextManager
from typing import Any, Protocol

from .idempotency import ReplayGateway
from .types import (
    AssessmentRecord,
    AssignmentRecord,
    CurrentResultEvidence,
    DocumentAcknowledgementRecord,
    DocumentBindingRecord,
    DocumentRecord,
    ExtractionEventRecord,
    FollowUpRecord,
    HistoryRecord,
    MessageProjection,
    NotificationProjection,
    NotificationRecord,
    Principal,
    ReviewRecord,
    SnapshotRecord,
)


class C3UnitOfWork(Protocol):
    """One transaction. Mutations, audit, and replay must commit or roll back together."""

    @property
    def replays(self) -> ReplayGateway: ...

    def principal(self, user_id: str) -> Principal | None:
        """Bearer-bound assertion: ``None`` unless the request session is theirs."""
        ...

    def account_principal(self, user_id: str) -> Principal | None:
        """Durable account/profile projection for a recipient, never a session claim."""
        ...

    def patient_user_id(self, patient_id: str) -> str | None: ...

    def active_consent_exists(self, patient_id: str) -> bool: ...

    def assignments_for_doctor(self, doctor_id: str) -> Iterable[AssignmentRecord]: ...

    def assignment(self, assignment_id: str) -> AssignmentRecord | None: ...

    def assessments_for_assignment(
        self, assignment_id: str
    ) -> Iterable[AssessmentRecord]: ...

    def assessments_for_patient(
        self, patient_id: str
    ) -> Iterable[AssessmentRecord]: ...

    def assessment(self, assessment_id: str) -> AssessmentRecord | None: ...

    def current_result_evidence(
        self, assessment_id: str
    ) -> CurrentResultEvidence | None: ...

    def authorized_scientific_view(self, assessment_id: str) -> dict | None:
        """D5-A01: the EXISTING activation-gated scientific projection.

        Delegates to ``backend.app.term1.actual_integration.result_view`` — the
        single result producer — and returns ``None`` on every refusal path. It
        is NOT authorization: the caller must already have passed the doctor,
        assignment, consent and snapshot checks.
        """
        ...

    def snapshot(self, assessment_id: str) -> SnapshotRecord | None: ...

    def review_for_assessment(self, assessment_id: str) -> ReviewRecord | None: ...

    def review(self, review_id: str) -> ReviewRecord | None: ...

    def follow_up_for_review(self, review_id: str) -> FollowUpRecord | None: ...

    def insert_review_and_cas(
        self,
        review: ReviewRecord,
        *,
        expected_state: str,
        expected_version: int,
    ) -> AssessmentRecord | None: ...

    def insert_follow_up(self, follow_up: FollowUpRecord) -> None: ...

    def insert_notification(self, notification: NotificationRecord) -> None: ...

    def transition_notification(
        self,
        notification_id: str,
        *,
        expected_version: int,
        new_state: str,
        read_at: str | None,
    ) -> NotificationRecord | None: ...

    def notification(self, notification_id: str) -> NotificationRecord | None: ...

    def messages_for_patient(self, patient_id: str) -> Iterable[MessageProjection]: ...

    def notifications_for_patient(
        self, patient_id: str
    ) -> Iterable[NotificationProjection]: ...

    def patient_history(self, patient_id: str) -> Iterable[HistoryRecord]: ...

    def assignment_history(self, assignment_id: str) -> Iterable[HistoryRecord]: ...

    def document(self, document_id: str) -> DocumentRecord | None: ...

    def bindings_for_assignment_document(
        self, assignment_id: str, document_id: str
    ) -> Iterable[DocumentBindingRecord]: ...

    def binding(
        self,
        *,
        assignment_id: str,
        assessment_id: str,
        document_id: str,
        binding_id: str,
    ) -> DocumentBindingRecord | None: ...

    def read_document_content(self, storage_key: str, *, max_bytes: int) -> bytes:
        """Read with an enforced storage-level cap; never buffer above ``max_bytes``."""
        ...

    def acknowledgement_exists(
        self, *, assignment_id: str, assessment_id: str, binding_id: str
    ) -> bool: ...

    def insert_acknowledgement_and_event(
        self,
        acknowledgement: DocumentAcknowledgementRecord,
        event: ExtractionEventRecord,
    ) -> None: ...

    def permanent_key_exists(self, entity: str, digest: str) -> bool: ...

    def record_audit(
        self,
        *,
        event_type: str,
        actor_user_id: str,
        subject_type: str,
        subject_id: str,
        payload: Mapping[str, Any],
    ) -> None: ...


class C3Backend(Protocol):
    def transaction(self, *, write: bool) -> AbstractContextManager[C3UnitOfWork]:
        """Read uses the existing read txn; write uses BEGIN IMMEDIATE."""
        ...
