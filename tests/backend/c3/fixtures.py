"""Test-only transactional repository for the C3 domain service.

Every assessment/result fact in this module is FABRICATED TEST FIXTURE data. The
fixture is an in-memory unit-of-work object, is never imported by the app, does
not create an ``inference_result`` row, does not invoke a result publisher, and
does not disable or bypass ``tr_result_insert_forbidden``. It exercises the
actual C3 service and transaction/replay ports without claiming A3 evidence.
"""

from __future__ import annotations

import copy
import threading
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from typing import Any

from backend.app.term1.idempotency import build_identity, user_scope
from backend.app.term1.timeutil import to_iso
from backend.app.term1_c3_doctor_workflow import constants as C3
from backend.app.term1_c3_doctor_workflow.errors import fail
from backend.app.term1_c3_doctor_workflow.idempotency import (
    ReplayHandle,
    permanent_row_idempotency_hash,
)
from backend.app.term1_c3_doctor_workflow.types import (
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
from backend.app.term1_c3_doctor_workflow.validation import canonical_json

FABRICATED_FIXTURE_LABEL = (
    "FABRICATED TEST FIXTURE — NOT A RESULT ROW OR CLINICAL EVIDENCE"
)
TEST_PEPPER = b"c3-isolated-test-pepper-material-only-2026"
BASE_TIME = datetime(2026, 12, 1, 10, 0, 0, tzinfo=UTC)

DOCTOR_USER_ID = "10000000-0000-4000-8000-000000000001"
DOCTOR_ID = "20000000-0000-4000-8000-000000000001"
OTHER_DOCTOR_USER_ID = "10000000-0000-4000-8000-000000000002"
OTHER_DOCTOR_ID = "20000000-0000-4000-8000-000000000002"
PATIENT_USER_ID = "10000000-0000-4000-8000-000000000003"
PATIENT_ID = "30000000-0000-4000-8000-000000000001"
OTHER_PATIENT_USER_ID = "10000000-0000-4000-8000-000000000004"
OTHER_PATIENT_ID = "30000000-0000-4000-8000-000000000002"
ASSIGNMENT_ID = "40000000-0000-4000-8000-000000000001"
OTHER_ASSIGNMENT_ID = "40000000-0000-4000-8000-000000000002"
ASSESSMENT_ID = "50000000-0000-4000-8000-000000000001"
OTHER_ASSESSMENT_ID = "50000000-0000-4000-8000-000000000002"
SNAPSHOT_ID = "60000000-0000-4000-8000-000000000001"
RESULT_ID = "70000000-0000-4000-8000-000000000001"
ATTEMPT_ID = "70000000-0000-4000-8000-000000000002"
DOCUMENT_ID = "80000000-0000-4000-8000-000000000001"
BINDING_ID = "90000000-0000-4000-8000-000000000001"
EXTRACTION_ID = "90000000-0000-4000-8000-000000000002"
NOTIFICATION_ID = "a0000000-0000-4000-8000-000000000001"


class MutableClock:
    def __init__(self, start: datetime = BASE_TIME) -> None:
        self.current = start

    def __call__(self) -> datetime:
        return self.current

    def advance(self, **kwargs: int) -> datetime:
        self.current += timedelta(**kwargs)
        return self.current


def fabricated_current_result_fixture(
    assessment: AssessmentRecord,
) -> CurrentResultEvidence:
    """Return a fake proof only for isolated tests; never writes a result row."""
    return CurrentResultEvidence(
        result_id=assessment.current_result_id or RESULT_ID,
        assessment_id=assessment.assessment_id,
        snapshot_id=assessment.snapshot_id,
        snapshot_sha256=assessment.snapshot_sha256,
        generation=assessment.current_generation,
        current_and_verified=True,
    )


def _snapshot_payload() -> dict[str, Any]:
    return {
        "schema_version": "fabricated-test-snapshot/v1",
        "assessment_id": ASSESSMENT_ID,
        "patient_id": PATIENT_ID,
        "assignment_id": ASSIGNMENT_ID,
        "inputs": {"synthetic_field": 1},
        "units": {},
        "missing_reasons": {},
        "attached_documents": [],
    }


def _test_snapshot_record() -> SnapshotRecord:
    import hashlib

    payload = _snapshot_payload()
    encoded = canonical_json(payload).encode("utf-8")
    return SnapshotRecord(
        assessment_id=ASSESSMENT_ID,
        snapshot_id=SNAPSHOT_ID,
        snapshot_sha256=hashlib.sha256(encoded).hexdigest(),
        snapshot_json=payload,
        verified=True,
    )


@dataclass
class ReplayEntry:
    request_fingerprint: str
    response_body: dict[str, Any]
    expires_at: datetime


@dataclass
class FixtureState:
    principals: dict[str, Principal] = field(default_factory=dict)
    patient_users: dict[str, str] = field(default_factory=dict)
    active_consents: set[str] = field(default_factory=set)
    assignments: dict[str, AssignmentRecord] = field(default_factory=dict)
    assessments: dict[str, AssessmentRecord] = field(default_factory=dict)
    current_results: dict[str, CurrentResultEvidence] = field(default_factory=dict)
    snapshots: dict[str, SnapshotRecord] = field(default_factory=dict)
    reviews: dict[str, ReviewRecord] = field(default_factory=dict)
    reviews_by_assessment: dict[str, str] = field(default_factory=dict)
    follow_ups: dict[str, FollowUpRecord] = field(default_factory=dict)
    follow_ups_by_review: dict[str, str] = field(default_factory=dict)
    notifications: dict[str, NotificationRecord] = field(default_factory=dict)
    documents: dict[str, DocumentRecord] = field(default_factory=dict)
    document_bytes: dict[str, bytes] = field(default_factory=dict)
    bindings: dict[str, DocumentBindingRecord] = field(default_factory=dict)
    acknowledgements: dict[str, DocumentAcknowledgementRecord] = field(
        default_factory=dict
    )
    extraction_events: dict[str, ExtractionEventRecord] = field(default_factory=dict)
    permanent_keys: set[tuple[str, str]] = field(default_factory=set)
    replay_entries: dict[tuple[str, str, str, str, str], ReplayEntry] = field(
        default_factory=dict
    )
    audit_events: list[dict[str, Any]] = field(default_factory=list)
    fail_on_audit: bool = False


class FixtureBackend:
    """Atomic in-memory unit of work used only by ``tests/backend/c3``."""

    def __init__(self, *, clock: MutableClock) -> None:
        self.clock = clock
        self.state = FixtureState()
        self._lock = threading.RLock()

    @contextmanager
    def transaction(self, *, write: bool) -> Iterator[FixtureUnitOfWork]:
        with self._lock:
            before = copy.deepcopy(self.state) if write else None
            unit = FixtureUnitOfWork(self.state, self.clock)
            try:
                yield unit
            except BaseException:
                if write and before is not None:
                    self.state = before
                raise


class FixtureReplayGateway:
    """Test double matching C1 identity/fingerprint/TTL behavior in memory."""

    def __init__(self, state: FixtureState, clock: MutableClock) -> None:
        self._state = state
        self._clock = clock

    def begin(
        self,
        *,
        actor_user_id: str,
        operation: str,
        target_ref: str,
        raw_key: str,
        public_fields: Mapping[str, Any],
    ) -> ReplayHandle:
        identity = build_identity(
            pepper=TEST_PEPPER,
            scope=user_scope(actor_user_id),
            operation=operation,
            target_ref=target_ref,
            raw_key=raw_key,
            public_fields=public_fields,
            public_response={},
        )
        replay_key = identity.replay_key
        row_key = (
            replay_key.replay_scope,
            replay_key.key_hash,
            replay_key.actor_binding,
            replay_key.operation,
            replay_key.target_ref,
        )
        now = self._clock()
        row = self._state.replay_entries.get(row_key)
        if row is not None and row.expires_at <= now:
            del self._state.replay_entries[row_key]
            row = None
        if row is None:
            for other_key, other in self._state.replay_entries.items():
                if (
                    other.expires_at > now
                    and other_key[:3] == row_key[:3]
                    and (other_key[3] != row_key[3] or other_key[4] != row_key[4])
                ):
                    fail("idempotency_scope_conflict")
        elif row.request_fingerprint != identity.request_fingerprint:
            fail("idempotency_key_conflict")
        material_hash = permanent_row_idempotency_hash(
            pepper=TEST_PEPPER,
            replay_scope=replay_key.replay_scope,
            existing_key_hash=replay_key.key_hash,
            actor_binding=replay_key.actor_binding,
            operation=replay_key.operation,
            target_ref=replay_key.target_ref,
        )
        replay_body = None
        if row is not None:
            replay_body = {"idempotent_replay": True, **row.response_body}
        return ReplayHandle(
            identity=identity,
            row_idempotency_hash=material_hash,
            replay_body=replay_body,
        )

    def remember(
        self,
        handle: ReplayHandle,
        *,
        status_code: int,
        public_response: Mapping[str, Any],
    ) -> None:
        del status_code  # all candidate operations in this fixture have fixed statuses
        replay_key = handle.identity.replay_key
        key = (
            replay_key.replay_scope,
            replay_key.key_hash,
            replay_key.actor_binding,
            replay_key.operation,
            replay_key.target_ref,
        )
        self._state.replay_entries[key] = ReplayEntry(
            request_fingerprint=handle.identity.request_fingerprint,
            response_body=dict(public_response),
            expires_at=self._clock() + timedelta(hours=24),
        )


class FixtureUnitOfWork:
    def __init__(self, state: FixtureState, clock: MutableClock) -> None:
        self.state = state
        self.clock = clock
        self.replays = FixtureReplayGateway(state, clock)

    def principal(self, user_id: str) -> Principal | None:
        return self.state.principals.get(user_id)

    def account_principal(self, user_id: str) -> Principal | None:
        return self.state.principals.get(user_id)

    def patient_user_id(self, patient_id: str) -> str | None:
        return self.state.patient_users.get(patient_id)

    def active_consent_exists(self, patient_id: str) -> bool:
        return patient_id in self.state.active_consents

    def assignments_for_doctor(self, doctor_id: str):
        return [
            row for row in self.state.assignments.values() if row.doctor_id == doctor_id
        ]

    def assignment(self, assignment_id: str) -> AssignmentRecord | None:
        return self.state.assignments.get(assignment_id)

    def assessments_for_assignment(self, assignment_id: str):
        return [
            row
            for row in self.state.assessments.values()
            if row.assignment_id == assignment_id
        ]

    def assessments_for_patient(self, patient_id: str):
        return [
            row
            for row in self.state.assessments.values()
            if row.patient_id == patient_id
        ]

    def assessment(self, assessment_id: str) -> AssessmentRecord | None:
        return self.state.assessments.get(assessment_id)

    def current_result_evidence(
        self, assessment_id: str
    ) -> CurrentResultEvidence | None:
        return self.state.current_results.get(assessment_id)

    def snapshot(self, assessment_id: str) -> SnapshotRecord | None:
        assessment = self.state.assessments.get(assessment_id)
        if assessment is None:
            return None
        return self.state.snapshots.get(assessment.snapshot_id)

    def review_for_assessment(self, assessment_id: str) -> ReviewRecord | None:
        review_id = self.state.reviews_by_assessment.get(assessment_id)
        return self.state.reviews.get(review_id) if review_id else None

    def review(self, review_id: str) -> ReviewRecord | None:
        return self.state.reviews.get(review_id)

    def follow_up_for_review(self, review_id: str) -> FollowUpRecord | None:
        message_id = self.state.follow_ups_by_review.get(review_id)
        return self.state.follow_ups.get(message_id) if message_id else None

    def insert_review_and_cas(
        self,
        review: ReviewRecord,
        *,
        expected_state: str,
        expected_version: int,
    ) -> AssessmentRecord | None:
        assessment = self.state.assessments.get(review.assessment_id)
        if (
            assessment is None
            or assessment.review_state != expected_state
            or assessment.review_version != expected_version
            or review.assessment_id in self.state.reviews_by_assessment
        ):
            return None
        updated = replace(
            assessment,
            review_state=review.decision,
            review_version=expected_version + 1,
            current_review_id=review.review_id,
            updated_at=review.recorded_at,
        )
        self.state.reviews[review.review_id] = review
        self.state.reviews_by_assessment[review.assessment_id] = review.review_id
        self.state.assessments[updated.assessment_id] = updated
        self.state.permanent_keys.add(
            ("assessment_review", review.idempotency_key_hash)
        )
        return updated

    def insert_follow_up(self, follow_up: FollowUpRecord) -> None:
        if follow_up.review_id in self.state.follow_ups_by_review:
            fail("concurrency_conflict")
        self.state.follow_ups[follow_up.message_id] = follow_up
        self.state.follow_ups_by_review[follow_up.review_id] = follow_up.message_id
        self.state.permanent_keys.add(
            ("follow_up_message", follow_up.idempotency_key_hash)
        )

    def insert_notification(self, notification: NotificationRecord) -> None:
        if notification.notification_id in self.state.notifications:
            fail("concurrency_conflict")
        if notification.recipient_user_id != self.state.patient_users.get(
            notification.patient_id
        ):
            fail("internal_error")
        if notification.notification_type == C3.NOTIFICATION_REVIEW_RECORDED:
            review = self.state.reviews.get(notification.review_id or "")
            assessment = self.state.assessments.get(notification.assessment_id)
            if (
                review is None
                or assessment is None
                or review.assessment_id != notification.assessment_id
                or review.assignment_id != assessment.assignment_id
                or assessment.patient_id != notification.patient_id
                or notification.message_id is not None
                or notification.system_event_key is None
            ):
                fail("internal_error")
            if any(
                n.review_id == notification.review_id
                or n.system_event_key == notification.system_event_key
                for n in self.state.notifications.values()
            ):
                fail("concurrency_conflict")
        if notification.notification_type == C3.NOTIFICATION_FOLLOW_UP_AVAILABLE:
            follow_up = self.state.follow_ups.get(notification.message_id or "")
            follow_up_assessment = (
                self.state.assessments.get(follow_up.assessment_id)
                if follow_up is not None
                else None
            )
            if (
                follow_up is None
                or follow_up_assessment is None
                or follow_up.review_id != notification.review_id
                or follow_up.assessment_id != notification.assessment_id
                or follow_up_assessment.patient_id != notification.patient_id
                or notification.system_event_key is not None
            ):
                fail("internal_error")
        self.state.notifications[notification.notification_id] = notification

    def transition_notification(
        self,
        notification_id: str,
        *,
        expected_version: int,
        new_state: str,
        read_at: str | None,
    ) -> NotificationRecord | None:
        notification = self.state.notifications.get(notification_id)
        if notification is None or notification.version != expected_version:
            return None
        allowed = {
            (C3.NOTIFICATION_PENDING, C3.NOTIFICATION_DELIVERED),
            (C3.NOTIFICATION_PENDING, C3.NOTIFICATION_READ),
            (C3.NOTIFICATION_DELIVERED, C3.NOTIFICATION_READ),
        }
        if (notification.delivery_state, new_state) not in allowed:
            return None
        updated = replace(
            notification,
            delivery_state=new_state,
            version=expected_version + 1,
            read_at=read_at if new_state == C3.NOTIFICATION_READ else None,
        )
        self.state.notifications[notification_id] = updated
        return updated

    def notification(self, notification_id: str) -> NotificationRecord | None:
        return self.state.notifications.get(notification_id)

    def messages_for_patient(self, patient_id: str):
        rows: list[MessageProjection] = []
        for message in self.state.follow_ups.values():
            assignment = self.state.assignments.get(message.assignment_id)
            if assignment is None or assignment.patient_id != patient_id:
                continue
            notification = self.state.notifications.get(message.notification_id)
            if notification is None:
                continue
            rows.append(
                MessageProjection(
                    message_id=message.message_id,
                    patient_id=patient_id,
                    assignment_id=message.assignment_id,
                    assessment_id=message.assessment_id,
                    review_id=message.review_id,
                    body=message.body,
                    prescription_json=message.prescription_json,
                    created_at=message.created_at,
                    notification_id=notification.notification_id,
                    delivery_state=notification.delivery_state,
                    notification_version=notification.version,
                    read_at=notification.read_at,
                )
            )
        return rows

    def notifications_for_patient(self, patient_id: str):
        result = []
        for notification in self.state.notifications.values():
            if notification.patient_id == patient_id:
                assignment_id = self.state.assessments[
                    notification.assessment_id
                ].assignment_id
                result.append(
                    NotificationProjection(
                        notification_id=notification.notification_id,
                        recipient_user_id=notification.recipient_user_id,
                        patient_id=notification.patient_id,
                        assignment_id=assignment_id,
                        assessment_id=notification.assessment_id,
                        notification_type=notification.notification_type,
                        review_id=notification.review_id,
                        message_id=notification.message_id,
                        system_event_key=notification.system_event_key,
                        delivery_state=notification.delivery_state,
                        version=notification.version,
                        created_at=notification.created_at,
                        read_at=notification.read_at,
                    )
                )
        return result

    def patient_history(self, patient_id: str):
        rows: list[HistoryRecord] = []
        for assessment in self.assessments_for_patient(patient_id):
            rows.append(
                HistoryRecord(
                    kind="ASSESSMENT",
                    resource_id=assessment.assessment_id,
                    event_time=assessment.created_at,
                    patient_id=patient_id,
                    assignment_id=assessment.assignment_id,
                    fields={
                        "assessment_id": assessment.assessment_id,
                        "status": assessment.status,
                        "review_state": assessment.review_state,
                        "created_at": assessment.created_at,
                        "score": "REDACTED TEST INTERNAL",
                    },
                )
            )
        for review in self.state.reviews.values():
            assessment = self.state.assessments[review.assessment_id]
            if assessment.patient_id != patient_id:
                continue
            rows.append(
                HistoryRecord(
                    kind="REVIEW",
                    resource_id=review.review_id,
                    event_time=review.recorded_at,
                    patient_id=patient_id,
                    assignment_id=review.assignment_id,
                    fields={
                        "review_id": review.review_id,
                        "assessment_id": review.assessment_id,
                        "decision": review.decision,
                        "recorded_at": review.recorded_at,
                        "rationale": review.rationale,
                    },
                )
            )
        for message in self.state.follow_ups.values():
            assignment = self.state.assignments[message.assignment_id]
            if assignment.patient_id != patient_id:
                continue
            notif = self.state.notifications[message.notification_id]
            rows.append(
                HistoryRecord(
                    kind="MESSAGE",
                    resource_id=message.message_id,
                    event_time=message.created_at,
                    patient_id=patient_id,
                    assignment_id=message.assignment_id,
                    fields={
                        "message_id": message.message_id,
                        "assessment_id": message.assessment_id,
                        "review_id": message.review_id,
                        "body": message.body,
                        "prescription_json": message.prescription_json,
                        "created_at": message.created_at,
                        "notification_id": notif.notification_id,
                        "delivery_state": notif.delivery_state,
                        "notification_version": notif.version,
                        "read_at": notif.read_at,
                        "private_diagnostic": "must not project",
                    },
                )
            )
        for notification in self.state.notifications.values():
            if notification.patient_id != patient_id:
                continue
            rows.append(
                HistoryRecord(
                    kind="NOTIFICATION",
                    resource_id=notification.notification_id,
                    event_time=notification.created_at,
                    patient_id=patient_id,
                    assignment_id=self.state.assessments[
                        notification.assessment_id
                    ].assignment_id,
                    fields={
                        "notification_id": notification.notification_id,
                        "type": notification.notification_type,
                        "review_id": notification.review_id,
                        "recipient_user_id": notification.recipient_user_id,
                        "message_id": notification.message_id,
                        "delivery_state": notification.delivery_state,
                        "version": notification.version,
                        "created_at": notification.created_at,
                        "read_at": notification.read_at,
                        "system_event_key": notification.system_event_key,
                    },
                )
            )
        return rows

    def assignment_history(self, assignment_id: str):
        assignment = self.state.assignments[assignment_id]
        rows = [
            row
            for row in self.patient_history(assignment.patient_id)
            if row.assignment_id == assignment_id
        ]
        for acknowledgement in self.state.acknowledgements.values():
            if acknowledgement.assignment_id != assignment_id:
                continue
            rows.append(
                HistoryRecord(
                    kind="ACKNOWLEDGEMENT",
                    resource_id=acknowledgement.acknowledgement_id,
                    event_time=acknowledgement.acknowledged_at,
                    patient_id=assignment.patient_id,
                    assignment_id=assignment_id,
                    fields={
                        "acknowledgement_id": acknowledgement.acknowledgement_id,
                        "assessment_id": acknowledgement.assessment_id,
                        "document_id": acknowledgement.document_id,
                        "binding_id": acknowledgement.binding_id,
                        "acknowledged_at": acknowledgement.acknowledged_at,
                    },
                )
            )
        # H3 omits notification events as standalone entries; message state is
        # already projected on the message item.
        return [row for row in rows if row.kind != "NOTIFICATION"]

    def document(self, document_id: str) -> DocumentRecord | None:
        return self.state.documents.get(document_id)

    def bindings_for_assignment_document(self, assignment_id: str, document_id: str):
        return [
            row
            for row in self.state.bindings.values()
            if row.assignment_id == assignment_id and row.document_id == document_id
        ]

    def binding(
        self,
        *,
        assignment_id: str,
        assessment_id: str,
        document_id: str,
        binding_id: str,
    ) -> DocumentBindingRecord | None:
        row = self.state.bindings.get(binding_id)
        if (
            row is None
            or row.assignment_id != assignment_id
            or row.assessment_id != assessment_id
            or row.document_id != document_id
        ):
            return None
        return row

    def read_document_content(self, storage_key: str, *, max_bytes: int) -> bytes:
        content = self.state.document_bytes[storage_key]
        if len(content) > max_bytes:
            fail("document_integrity_mismatch")
        return content

    def acknowledgement_exists(
        self, *, assignment_id: str, assessment_id: str, binding_id: str
    ) -> bool:
        return any(
            row.assignment_id == assignment_id
            and row.assessment_id == assessment_id
            and row.binding_id == binding_id
            for row in self.state.acknowledgements.values()
        )

    def insert_acknowledgement_and_event(
        self,
        acknowledgement: DocumentAcknowledgementRecord,
        event: ExtractionEventRecord,
    ) -> None:
        if acknowledgement.binding_id not in self.state.bindings:
            fail("document_not_found")
        if self.acknowledgement_exists(
            assignment_id=acknowledgement.assignment_id,
            assessment_id=acknowledgement.assessment_id,
            binding_id=acknowledgement.binding_id,
        ):
            fail("concurrency_conflict")
        if (
            event.document_id != acknowledgement.document_id
            or event.extraction_id != acknowledgement.extraction_id
            or event.extraction_version != acknowledgement.extraction_version
            or event.actor_user_id != acknowledgement.actor_user_id
            or event.event_type != C3.EVENT_DOCTOR_ACKNOWLEDGED
            or event.actor_role != C3.ROLE_DOCTOR
        ):
            fail("internal_error")
        self.state.acknowledgements[acknowledgement.acknowledgement_id] = (
            acknowledgement
        )
        self.state.extraction_events[event.event_id] = event
        self.state.permanent_keys.add(
            ("document_acknowledgement", acknowledgement.idempotency_key_hash)
        )

    def permanent_key_exists(self, entity: str, digest: str) -> bool:
        return (entity, digest) in self.state.permanent_keys

    def record_audit(
        self,
        *,
        event_type: str,
        actor_user_id: str,
        subject_type: str,
        subject_id: str,
        payload: Mapping[str, Any],
    ) -> None:
        if self.state.fail_on_audit:
            raise RuntimeError("fabricated injected audit write failure")
        forbidden = {
            "rationale",
            "note",
            "body",
            "prescription_json",
            "bytes",
            "score",
            "model",
        }
        if forbidden.intersection(payload):
            raise AssertionError("workflow audit payload must remain metadata-only")
        self.state.audit_events.append(
            {
                "event_type": event_type,
                "actor_user_id": actor_user_id,
                "subject_type": subject_type,
                "subject_id": subject_id,
                "payload": dict(payload),
            }
        )


def build_fixture_backend(
    clock: MutableClock, *, eligible: bool = True
) -> FixtureBackend:
    backend = FixtureBackend(clock=clock)
    state = backend.state
    state.principals.update(
        {
            DOCTOR_USER_ID: Principal(
                user_id=DOCTOR_USER_ID,
                role=C3.ROLE_DOCTOR,
                account_status=C3.ACCOUNT_ACTIVE,
                session_active=True,
                password_change_required=False,
                doctor_id=DOCTOR_ID,
                doctor_active=True,
            ),
            OTHER_DOCTOR_USER_ID: Principal(
                user_id=OTHER_DOCTOR_USER_ID,
                role=C3.ROLE_DOCTOR,
                account_status=C3.ACCOUNT_ACTIVE,
                session_active=True,
                password_change_required=False,
                doctor_id=OTHER_DOCTOR_ID,
                doctor_active=True,
            ),
            PATIENT_USER_ID: Principal(
                user_id=PATIENT_USER_ID,
                role=C3.ROLE_PATIENT,
                account_status=C3.ACCOUNT_ACTIVE,
                session_active=True,
                password_change_required=False,
                patient_id=PATIENT_ID,
            ),
            OTHER_PATIENT_USER_ID: Principal(
                user_id=OTHER_PATIENT_USER_ID,
                role=C3.ROLE_PATIENT,
                account_status=C3.ACCOUNT_ACTIVE,
                session_active=True,
                password_change_required=False,
                patient_id=OTHER_PATIENT_ID,
            ),
        }
    )
    state.patient_users.update(
        {PATIENT_ID: PATIENT_USER_ID, OTHER_PATIENT_ID: OTHER_PATIENT_USER_ID}
    )
    state.active_consents.update({PATIENT_ID, OTHER_PATIENT_ID})
    state.assignments.update(
        {
            ASSIGNMENT_ID: AssignmentRecord(
                assignment_id=ASSIGNMENT_ID,
                doctor_id=DOCTOR_ID,
                patient_id=PATIENT_ID,
                assigned_at=to_iso(BASE_TIME - timedelta(days=2)),
                revoked_at=None,
                patient_label="DEMO-SUBJECT-A1B2C3D4",
            ),
            OTHER_ASSIGNMENT_ID: AssignmentRecord(
                assignment_id=OTHER_ASSIGNMENT_ID,
                doctor_id=OTHER_DOCTOR_ID,
                patient_id=OTHER_PATIENT_ID,
                assigned_at=to_iso(BASE_TIME - timedelta(days=1)),
                revoked_at=None,
                patient_label="DEMO-SUBJECT-11223344",
            ),
        }
    )
    snapshot = _test_snapshot_record()
    state.snapshots[SNAPSHOT_ID] = snapshot
    assessment = AssessmentRecord(
        assessment_id=ASSESSMENT_ID,
        assignment_id=ASSIGNMENT_ID,
        patient_id=PATIENT_ID,
        snapshot_id=SNAPSHOT_ID,
        snapshot_sha256=snapshot.snapshot_sha256,
        current_generation=1,
        current_result_id=RESULT_ID if eligible else None,
        status="PENDING_REVIEW" if eligible else "INFERENCE_UNAVAILABLE",
        review_state=C3.REVIEW_NOT_REVIEWED,
        review_version=0,
        current_review_id=None,
        created_at=to_iso(BASE_TIME - timedelta(hours=1)),
        updated_at=to_iso(BASE_TIME - timedelta(hours=1)),
    )
    state.assessments[ASSESSMENT_ID] = assessment
    if eligible:
        # This object is explicitly a fabricated test fixture. It is not written
        # to SQLite/inference_result and never passes through the C2 trigger.
        state.current_results[ASSESSMENT_ID] = fabricated_current_result_fixture(
            assessment
        )
    state.assessments[OTHER_ASSESSMENT_ID] = replace(
        assessment,
        assessment_id=OTHER_ASSESSMENT_ID,
        assignment_id=OTHER_ASSIGNMENT_ID,
        patient_id=OTHER_PATIENT_ID,
        snapshot_id="60000000-0000-4000-8000-000000000002",
        current_result_id="70000000-0000-4000-8000-000000000003" if eligible else None,
        created_at=to_iso(BASE_TIME - timedelta(hours=2)),
        updated_at=to_iso(BASE_TIME - timedelta(hours=2)),
    )
    # A second patient fixture has no snapshot attached because tests exercise
    # non-enumerating assignment scope, not a second patient's clinical content.
    return backend


def insert_manual_binding(
    backend: FixtureBackend, *, binding_id: str = BINDING_ID
) -> None:
    backend.state.bindings[binding_id] = DocumentBindingRecord(
        binding_id=binding_id,
        assessment_id=ASSESSMENT_ID,
        assignment_id=ASSIGNMENT_ID,
        patient_id=PATIENT_ID,
        document_id=DOCUMENT_ID,
        extraction_id=None,
        extraction_version=None,
        document_sha256_at_bind="a" * 64,
        attachment_role="SUPPORTING_REPORT",
    )
    backend.state.documents[DOCUMENT_ID] = DocumentRecord(
        document_id=DOCUMENT_ID,
        patient_id=PATIENT_ID,
        storage_key="test-only/fabricated-report.bin",
        original_filename_sanitized="fabricated-report.pdf",
        declared_media_type="application/pdf",
        byte_size=17,
        content_sha256="a" * 64,
    )
    backend.state.document_bytes["test-only/fabricated-report.bin"] = (
        b"fabricated bytes!"
    )


def insert_confirmed_binding(backend: FixtureBackend) -> None:
    data = b"%PDF-1.4 fabricated test bytes"
    import hashlib

    digest = hashlib.sha256(data).hexdigest()
    backend.state.bindings[BINDING_ID] = DocumentBindingRecord(
        binding_id=BINDING_ID,
        assessment_id=ASSESSMENT_ID,
        assignment_id=ASSIGNMENT_ID,
        patient_id=PATIENT_ID,
        document_id=DOCUMENT_ID,
        extraction_id=EXTRACTION_ID,
        extraction_version=1,
        document_sha256_at_bind=digest,
        attachment_role="OCR_SOURCE_REPORT",
    )
    backend.state.documents[DOCUMENT_ID] = DocumentRecord(
        document_id=DOCUMENT_ID,
        patient_id=PATIENT_ID,
        storage_key="test-only/fabricated-report.pdf",
        original_filename_sanitized="fabricated-report.pdf",
        declared_media_type="application/pdf",
        byte_size=len(data),
        content_sha256=digest,
    )
    backend.state.document_bytes["test-only/fabricated-report.pdf"] = data
