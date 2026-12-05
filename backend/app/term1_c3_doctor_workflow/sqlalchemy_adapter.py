"""C1/C2-bound SQLAlchemy adapter for the isolated C3 integration candidate.

The adapter never creates an inference result, changes assessment status, or
calls a model/provider. It can only observe a current result after the selected
C1/C2 database invariants and canonical result digest verify. Under the local
revision-08 SAFE_SCOPE schema that proof is absent, so D2 stays empty and D3/D4
fail closed.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from typing import Any

from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from ..storage.database import Database
from ..term1 import constants as C1
from ..term1 import crypto, sessions
from ..term1.audit import payload_digest
from ..term1.errors import ApiError
from ..term1.models import (
    Assessment,
    AssessmentSnapshot,
    ConsentRecord,
    DoctorPatientAssignment,
    DoctorProfile,
    InferenceAttempt,
    InferenceResult,
    PatientIdentity,
    PatientProfile,
    UserAccount,
    WorkflowAuditEvent,
)
from ..term1.timeutil import Clock
from ..term1.tx import read_transaction, write_transaction
from ..term1_c2_documents.models import (
    AssessmentDocument,
    ExtractionEvent,
    MedicalDocument,
)
from ..term1_c2_documents.storage import IntegrityError as DocumentIntegrityError
from ..term1_c2_documents.storage import PrivateDocStore, StorageError
from . import constants as C
from . import constants as C3
from .errors import fail
from .idempotency import C1IdempotencyGateway
from .ports import C3Backend, C3UnitOfWork
from .sqlalchemy_models import (
    AssessmentReview,
    DocumentAcknowledgement,
    FollowUpMessage,
    NotificationRecordModel,
)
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
from .validation import canonical_json

_RESULT_DIGEST_FIELDS: tuple[tuple[str, str], ...] = (
    ("assessment_id", "assessment_id"),
    ("attempt_id", "attempt_id"),
    ("generation", "generation"),
    ("snapshot_id", "snapshot_id"),
    ("snapshot_sha256", "snapshot_sha256"),
    ("schema_version", "schema_version"),
    ("panel_id", "panel_id"),
    ("panel_version", "panel_version"),
    ("panel_contract_sha256", "panel_contract_sha256"),
    ("source_contract_version", "source_contract_version"),
    ("source_kind", "source_kind"),
    ("model_id", "model_id"),
    ("model_version", "model_version"),
    ("protocol_id", "protocol_id"),
    ("execution_profile", "execution_profile"),
    ("bundle_dir_name", "bundle_dir_name"),
    ("manifest_sha256", "manifest_sha256"),
    ("source_sha256", "source_sha256"),
    ("model_joblib_sha256", "model_joblib_sha256"),
    ("preprocessing_json_sha256", "preprocessing_json_sha256"),
    ("calibration_json_sha256", "calibration_json_sha256"),
    ("shap_background_sha256", "shap_background_sha256"),
    ("evaluation_summary_sha256", "evaluation_summary_sha256"),
    ("protocol_md_sha256", "protocol_md_sha256"),
    ("serving_eligibility", "serving_eligibility"),
    ("clinical_use_authorized", "clinical_use_authorized"),
    ("raw_model_score", "raw_model_score"),
    ("raw_model_log_odds", "raw_model_log_odds"),
    ("calibrated_research_score", "calibrated_research_score"),
    ("calibrated_log_odds", "calibrated_log_odds"),
    ("calibration_meta_json", "calibration_meta_json"),
    ("shap_json", "shap_json"),
    ("lime_status", "lime_status"),
    ("lime_json", "lime_json"),
    ("lime_meta_json", "lime_meta_json"),
    ("fold_dispersion_json", "fold_dispersion_json"),
    ("limitations_json", "limitations_json"),
)


def result_digest_fields() -> tuple[str, ...]:
    """The exact stored-result key inventory, in A1's order.

    This is the single digest protocol: A1 writes it
    (``term1.constants.RESULT_STORED_KEYS``, 37 keys), C3 reads it with the same
    canonical encoding. Exposed so the interface can be proven identical rather
    than assumed.
    """
    return tuple(key for key, _attr in _RESULT_DIGEST_FIELDS)


def result_digest(result: InferenceResult) -> str:
    """C2 §5.3 canonical digest over every stored result binding/value field."""
    document = {key: getattr(result, attr) for key, attr in _RESULT_DIGEST_FIELDS}
    encoded = json.dumps(
        document,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class SQLAlchemyC3Backend(C3Backend):
    """Request-scoped adapter over the existing C1/C2 database and blob store."""

    def __init__(
        self,
        *,
        database: Database,
        clock: Clock,
        pepper: bytes,
        bearer_token: str,
        operation: str,
        document_store: PrivateDocStore | None = None,
    ) -> None:
        if not bearer_token:
            raise ValueError("A live C1 bearer token is required for C3 routes.")
        self.database = database
        self.clock = clock
        self.pepper = pepper
        self.bearer_token = bearer_token
        self.operation = operation
        self.document_store = document_store

    @contextmanager
    def transaction(self, *, write: bool) -> Iterator[SQLAlchemyC3UnitOfWork]:
        context = write_transaction if write else read_transaction
        with context(self.database) as session:
            yield SQLAlchemyC3UnitOfWork(
                session=session,
                clock=self.clock,
                pepper=self.pepper,
                bearer_token=self.bearer_token,
                operation=self.operation,
                document_store=self.document_store,
                write=write,
            )


class SQLAlchemyC3UnitOfWork(C3UnitOfWork):
    """A transaction-scoped implementation of the C3 persistence port."""

    def __init__(
        self,
        *,
        session: Session,
        clock: Clock,
        pepper: bytes,
        bearer_token: str,
        operation: str,
        document_store: PrivateDocStore | None,
        write: bool,
    ) -> None:
        self.session = session
        self.clock = clock
        self.pepper = pepper
        self.bearer_token = bearer_token
        self.operation = operation
        self.document_store = document_store
        self.write = write
        self._replays: C1IdempotencyGateway | None = None

    @property
    def replays(self) -> C1IdempotencyGateway:
        if self._replays is None:
            self._replays = C1IdempotencyGateway(
                session=self.session, clock=self.clock, pepper=self.pepper
            )
        return self._replays

    def principal(self, user_id: str) -> Principal | None:
        # A request-bound assertion: the bearer session must belong to
        # ``user_id``. Other accounts are resolved by ``account_principal`` so a
        # doctor request can name the patient recipient without impersonating it.
        row, account = sessions.authenticate(
            self.session,
            clock=self.clock,
            token=self.bearer_token,
            touch=self.write,
        )
        if account.user_id != user_id:
            return None

        doctor = self.session.execute(
            select(DoctorProfile).where(DoctorProfile.user_id == user_id)
        ).scalar_one_or_none()
        patient = self.session.execute(
            select(PatientProfile).where(PatientProfile.user_id == user_id)
        ).scalar_one_or_none()
        return Principal(
            user_id=account.user_id,
            role=account.role,
            account_status=account.status,
            session_active=(row.revoked_at is None),
            password_change_required=bool(account.password_change_required),
            doctor_id=doctor.doctor_id if doctor is not None else None,
            doctor_active=bool(doctor.active) if doctor is not None else False,
            patient_id=patient.patient_id if patient is not None else None,
        )

    def account_principal(self, user_id: str) -> Principal | None:
        account = self.session.get(UserAccount, user_id)
        if account is None:
            return None
        doctor = self.session.execute(
            select(DoctorProfile).where(DoctorProfile.user_id == user_id)
        ).scalar_one_or_none()
        patient = self.session.execute(
            select(PatientProfile).where(PatientProfile.user_id == user_id)
        ).scalar_one_or_none()
        return Principal(
            user_id=account.user_id,
            role=account.role,
            account_status=account.status,
            # This projection asserts nothing about a live session; callers use
            # it only to bind a durable recipient profile.
            session_active=False,
            password_change_required=bool(account.password_change_required),
            doctor_id=doctor.doctor_id if doctor is not None else None,
            doctor_active=bool(doctor.active) if doctor is not None else False,
            patient_id=patient.patient_id if patient is not None else None,
        )

    def patient_user_id(self, patient_id: str) -> str | None:
        return self.session.execute(
            select(PatientProfile.user_id).where(
                PatientProfile.patient_id == patient_id
            )
        ).scalar_one_or_none()

    def active_consent_exists(self, patient_id: str) -> bool:
        return (
            self.session.execute(
                select(ConsentRecord.consent_id)
                .where(
                    ConsentRecord.patient_id == patient_id,
                    ConsentRecord.kind == C1.CONSENT_KIND_SYNTHETIC_DEMO,
                    ConsentRecord.scope == C1.CONSENT_SCOPE_PATIENT_WIDE,
                    ConsentRecord.contract_version == C1.CONSENT_CONTRACT_VERSION,
                    ConsentRecord.revoked_at.is_(None),
                )
                .limit(1)
            ).first()
            is not None
        )

    def assignments_for_doctor(self, doctor_id: str):
        rows = self.session.execute(
            select(DoctorPatientAssignment, PatientIdentity.subject_label)
            .join(
                PatientProfile,
                PatientProfile.patient_id == DoctorPatientAssignment.patient_id,
            )
            .join(
                PatientIdentity,
                PatientIdentity.identity_id == PatientProfile.patient_identity_id,
            )
            .where(DoctorPatientAssignment.doctor_id == doctor_id)
        ).all()
        return [self._assignment(row, label) for row, label in rows]

    def assignment(self, assignment_id: str) -> AssignmentRecord | None:
        row = self.session.get(DoctorPatientAssignment, assignment_id)
        if row is None:
            return None
        label = self.session.execute(
            select(PatientIdentity.subject_label)
            .join(
                PatientProfile,
                PatientProfile.patient_identity_id == PatientIdentity.identity_id,
            )
            .where(PatientProfile.patient_id == row.patient_id)
        ).scalar_one_or_none()
        if label is None:
            return None
        return self._assignment(row, label)

    @staticmethod
    def _assignment(row: DoctorPatientAssignment, label: str) -> AssignmentRecord:
        return AssignmentRecord(
            assignment_id=row.assignment_id,
            doctor_id=row.doctor_id,
            patient_id=row.patient_id,
            assigned_at=row.assigned_at,
            revoked_at=row.revoked_at,
            patient_label=label,
        )

    def assessments_for_assignment(self, assignment_id: str):
        rows = (
            self.session.execute(
                select(Assessment)
                .where(Assessment.assignment_id == assignment_id)
                .order_by(Assessment.created_at.desc(), Assessment.assessment_id.desc())
            )
            .scalars()
            .all()
        )
        return [self._assessment_record(row) for row in rows]

    def assessments_for_patient(self, patient_id: str):
        rows = (
            self.session.execute(
                select(Assessment)
                .where(Assessment.patient_id == patient_id)
                .order_by(Assessment.created_at.desc(), Assessment.assessment_id.desc())
            )
            .scalars()
            .all()
        )
        return [self._assessment_record(row) for row in rows]

    def assessment(self, assessment_id: str) -> AssessmentRecord | None:
        row = self.session.get(Assessment, assessment_id)
        return self._assessment_record(row) if row is not None else None

    def _assessment_record(self, row: Assessment) -> AssessmentRecord:
        current_review_id = self.session.execute(
            text("SELECT current_review_id FROM assessment WHERE assessment_id = :id"),
            {"id": row.assessment_id},
        ).scalar_one_or_none()
        return AssessmentRecord(
            assessment_id=row.assessment_id,
            assignment_id=row.assignment_id,
            patient_id=row.patient_id,
            snapshot_id=row.snapshot_id,
            snapshot_sha256=self.session.execute(
                select(AssessmentSnapshot.snapshot_sha256).where(
                    AssessmentSnapshot.snapshot_id == row.snapshot_id
                )
            ).scalar_one_or_none()
            or "",
            current_generation=row.current_generation,
            current_result_id=row.current_result_id,
            status=row.status,
            review_state=row.review_state,
            review_version=row.review_version,
            current_review_id=current_review_id,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    def current_result_evidence(
        self, assessment_id: str
    ) -> CurrentResultEvidence | None:
        assessment = self.session.get(Assessment, assessment_id)
        if (
            assessment is None
            # Genuine current-result proof exists in both durable
            # post-completion states: A1 lands at INFERENCE_SUCCEEDED and the
            # review CAS owns the schema-admitted move to PENDING_REVIEW.
            or assessment.status not in C.DURABLE_RESULT_STATUSES
            or assessment.current_result_id is None
        ):
            return None
        result = self.session.get(InferenceResult, assessment.current_result_id)
        if result is None:
            return None
        attempt = self.session.get(InferenceAttempt, result.attempt_id)
        snapshot = self.session.get(AssessmentSnapshot, assessment.snapshot_id)
        assignment = self.session.get(DoctorPatientAssignment, assessment.assignment_id)
        consent = self.session.get(ConsentRecord, assessment.consent_id)
        if any(value is None for value in (attempt, snapshot, assignment, consent)):
            return None
        try:
            verified_snapshot = self._verified_snapshot(assessment)
            canonical_result = result_digest(result)
        except (TypeError, ValueError, UnicodeError, RecursionError):
            return None
        valid = bool(
            verified_snapshot
            and hmac.compare_digest(canonical_result, result.result_sha256)
            and assessment.current_result_id == result.result_id
            and result.assessment_id == assessment.assessment_id
            and result.snapshot_id == assessment.snapshot_id
            and result.snapshot_sha256 == snapshot.snapshot_sha256
            and result.generation == assessment.current_generation
            and result.schema_version == "term1.c2.result/v1"
            and result.panel_id == assessment.panel_id
            and result.panel_version == assessment.panel_version
            and result.panel_contract_sha256 == snapshot.panel_contract_sha256
            and result.source_contract_version == assessment.source_contract_version
            and result.source_kind == assessment.source_kind
            and result.serving_eligibility == "RESEARCH_ONLY"
            and result.clinical_use_authorized is False
            and attempt.attempt_id == result.attempt_id
            and attempt.assessment_id == assessment.assessment_id
            and attempt.generation == assessment.current_generation
            and attempt.state == C1.ATTEMPT_STATE_SUCCEEDED
            and attempt.completed_at is not None
            and assignment.assignment_id == assessment.assignment_id
            and assignment.patient_id == assessment.patient_id
            and assignment.revoked_at is None
            and consent.consent_id == assessment.consent_id
            and consent.patient_id == assessment.patient_id
            and consent.revoked_at is None
            and consent.kind == C1.CONSENT_KIND_SYNTHETIC_DEMO
            and consent.scope == C1.CONSENT_SCOPE_PATIENT_WIDE
            and consent.contract_version == C1.CONSENT_CONTRACT_VERSION
        )
        if not valid:
            return None
        return CurrentResultEvidence(
            result_id=result.result_id,
            assessment_id=result.assessment_id,
            snapshot_id=result.snapshot_id,
            snapshot_sha256=result.snapshot_sha256,
            generation=result.generation,
            current_and_verified=True,
        )

    def _verified_snapshot(self, assessment: Assessment) -> bool:
        # Reuse C2's complete envelope, profile, attachment and digest verifier;
        # a digest-only check is insufficient for any doctor review eligibility.
        from ..term1.assessments import _verify_snapshot_integrity

        try:
            _verify_snapshot_integrity(self.session, assessment)
        except ApiError:
            return False
        return True

    def authorized_scientific_view(self, assessment_id: str) -> dict | None:
        """D5-A01: delegate to the ONE existing result producer.

        ``actual_integration.result_view`` already enforces the durable
        activation row, the pinned grant set, the revocation epoch, the
        assessment/attempt/snapshot composite binding, the terminal attempt
        state, the persisted limitations vocabulary and a read-time digest
        recheck. This method adds NO second producer and NO second gate: it
        resolves the same ORM row and hands it to that function.

        It is deliberately NOT an authorization check. By the time this is
        called, :class:`C3WorkflowService` has already established the
        authenticated doctor role, the live assignment, the patient binding and
        the verified snapshot. ``None`` means "no authorized scientific view",
        which the caller projects as an absent payload, never as a refusal code
        that would enumerate.
        """
        from backend.app.term1 import actual_integration

        assessment = self.session.get(Assessment, assessment_id)
        if assessment is None or assessment.assessment_id != assessment_id:
            return None
        return actual_integration.result_view(self.session, assessment=assessment)

    def snapshot(self, assessment_id: str) -> SnapshotRecord | None:
        assessment = self.session.get(Assessment, assessment_id)
        if assessment is None:
            return None
        from ..term1.assessments import _verify_snapshot_integrity

        snapshot = _verify_snapshot_integrity(self.session, assessment)
        return SnapshotRecord(
            assessment_id=assessment.assessment_id,
            snapshot_id=snapshot.snapshot_id,
            snapshot_sha256=snapshot.snapshot_sha256,
            snapshot_json=dict(snapshot.snapshot_json),
            verified=True,
        )

    def review_for_assessment(self, assessment_id: str) -> ReviewRecord | None:
        row = self.session.execute(
            select(AssessmentReview).where(
                AssessmentReview.assessment_id == assessment_id
            )
        ).scalar_one_or_none()
        return self._review(row) if row is not None else None

    def review(self, review_id: str) -> ReviewRecord | None:
        row = self.session.get(AssessmentReview, review_id)
        return self._review(row) if row is not None else None

    @staticmethod
    def _review(row: AssessmentReview) -> ReviewRecord:
        return ReviewRecord(
            review_id=row.review_id,
            assessment_id=row.assessment_id,
            assignment_id=row.assignment_id,
            reviewer_user_id=row.reviewer_user_id,
            decision=row.decision,
            reason_code=row.reason_code,
            rationale=row.rationale,
            idempotency_key_hash=row.idempotency_key_hash,
            recorded_at=row.recorded_at,
        )

    def follow_up_for_review(self, review_id: str) -> FollowUpRecord | None:
        row = self.session.execute(
            select(FollowUpMessage).where(FollowUpMessage.review_id == review_id)
        ).scalar_one_or_none()
        if row is None:
            return None
        notification = self.session.execute(
            select(NotificationRecordModel).where(
                NotificationRecordModel.message_id == row.message_id
            )
        ).scalar_one_or_none()
        if notification is None:
            return None
        return FollowUpRecord(
            message_id=row.message_id,
            assessment_id=row.assessment_id,
            assignment_id=row.assignment_id,
            review_id=row.review_id,
            author_user_id=row.author_user_id,
            body=row.body,
            prescription_json=row.prescription_json,
            idempotency_key_hash=row.idempotency_key_hash,
            created_at=row.created_at,
            notification_id=notification.notification_id,
            delivery_state=notification.delivery_state,
            notification_version=notification.version,
            read_at=notification.read_at,
        )

    def insert_review_and_cas(
        self,
        review: ReviewRecord,
        *,
        expected_state: str,
        expected_version: int,
    ) -> AssessmentRecord | None:
        # --- the frozen workflow's owed transition -------------------------
        # A1's completion lands at INFERENCE_SUCCEEDED and deliberately stops
        # there: C3 owns the schema-admitted INFERENCE_SUCCEEDED ->
        # PENDING_REVIEW move, and ``tr_assessment_review_insert_guard`` only
        # admits a review once the assessment is PENDING_REVIEW. The move is
        # part of this same review transaction, so a failed review insert,
        # CAS or notification rolls it back with everything else. It is a
        # compare-and-set on the exact expected pointer, never a blind update.
        transitioned = self.session.execute(
            text(
                "UPDATE assessment SET status = :new_status, updated_at = :updated_at "
                "WHERE assessment_id = :assessment_id "
                "AND status = :old_status AND current_result_id IS NOT NULL "
                "AND active_attempt_id IS NULL "
                "AND review_state = :expected_state AND review_version = :expected_version "
                "AND current_review_id IS NULL"
            ),
            {
                "new_status": C.ASSESSMENT_PENDING_REVIEW,
                "old_status": C.ASSESSMENT_INFERENCE_SUCCEEDED,
                "updated_at": review.recorded_at,
                "assessment_id": review.assessment_id,
                "expected_state": expected_state,
                "expected_version": expected_version,
            },
        )
        if transitioned.rowcount not in (0, 1):
            fail("internal_error")
        self.session.add(
            AssessmentReview(
                review_id=review.review_id,
                assessment_id=review.assessment_id,
                assignment_id=review.assignment_id,
                reviewer_user_id=review.reviewer_user_id,
                decision=review.decision,
                reason_code=review.reason_code,
                rationale=review.rationale,
                idempotency_key_hash=review.idempotency_key_hash,
                recorded_at=review.recorded_at,
            )
        )
        self.session.flush()
        result = self.session.execute(
            text(
                "UPDATE assessment "
                "SET review_state = :new_state, review_version = review_version + 1, "
                "current_review_id = :review_id, updated_at = :updated_at "
                "WHERE assessment_id = :assessment_id "
                "AND review_state = :expected_state AND review_version = :expected_version "
                "AND current_review_id IS NULL"
            ),
            {
                "new_state": review.decision,
                "review_id": review.review_id,
                "updated_at": review.recorded_at,
                "assessment_id": review.assessment_id,
                "expected_state": expected_state,
                "expected_version": expected_version,
            },
        )
        if result.rowcount != 1:
            return None
        return self.assessment(review.assessment_id)

    def insert_follow_up(self, follow_up: FollowUpRecord) -> None:
        self.session.add(
            FollowUpMessage(
                message_id=follow_up.message_id,
                assessment_id=follow_up.assessment_id,
                assignment_id=follow_up.assignment_id,
                review_id=follow_up.review_id,
                author_user_id=follow_up.author_user_id,
                body=follow_up.body,
                prescription_json=(
                    dict(follow_up.prescription_json)
                    if follow_up.prescription_json is not None
                    else None
                ),
                idempotency_key_hash=follow_up.idempotency_key_hash,
                created_at=follow_up.created_at,
            )
        )
        self.session.flush()

    def insert_notification(self, notification: NotificationRecord) -> None:
        source_ref = notification.message_id or notification.review_id
        if source_ref is None:
            raise ValueError("C3 notification source is required.")
        identity = {
            "notification_type": notification.notification_type,
            "recipient_user_id": notification.recipient_user_id,
            "source_id": source_ref,
        }
        notification_hash = crypto.hmac_hex(
            self.pepper,
            "term1.c3.notification-idempotency.v1",
            canonical_json(identity).encode("utf-8"),
        )
        self.session.add(
            NotificationRecordModel(
                notification_id=notification.notification_id,
                recipient_user_id=notification.recipient_user_id,
                patient_id=notification.patient_id,
                assessment_id=notification.assessment_id,
                review_id=notification.review_id,
                message_id=notification.message_id,
                notification_type=notification.notification_type,
                system_event_key=notification.system_event_key,
                idempotency_key_hash=notification_hash,
                delivery_state=notification.delivery_state,
                version=notification.version,
                created_at=notification.created_at,
                read_at=notification.read_at,
            )
        )
        self.session.flush()

    def transition_notification(
        self,
        notification_id: str,
        *,
        expected_version: int,
        new_state: str,
        read_at: str | None,
    ) -> NotificationRecord | None:
        valid_edge = (
            new_state == C3.NOTIFICATION_DELIVERED
            and expected_version == 0
            and read_at is None
        ) or (
            new_state == C3.NOTIFICATION_READ
            and expected_version in (0, 1)
            and read_at is not None
        )
        if not valid_edge:
            return None
        result = self.session.execute(
            update(NotificationRecordModel)
            .where(
                NotificationRecordModel.notification_id == notification_id,
                NotificationRecordModel.version == expected_version,
                NotificationRecordModel.delivery_state.in_(
                    (C3.NOTIFICATION_PENDING, C3.NOTIFICATION_DELIVERED)
                ),
            )
            .values(
                delivery_state=new_state,
                version=expected_version + 1,
                read_at=read_at,
            )
        )
        if result.rowcount != 1:
            return None
        self.session.flush()
        return self.notification(notification_id)

    def notification(self, notification_id: str) -> NotificationRecord | None:
        row = self.session.get(NotificationRecordModel, notification_id)
        return self._notification(row) if row is not None else None

    def messages_for_patient(self, patient_id: str):
        rows = self.session.execute(
            select(FollowUpMessage, NotificationRecordModel)
            .join(
                NotificationRecordModel,
                NotificationRecordModel.message_id == FollowUpMessage.message_id,
            )
            .join(Assessment, Assessment.assessment_id == FollowUpMessage.assessment_id)
            .where(
                Assessment.patient_id == patient_id,
                NotificationRecordModel.patient_id == patient_id,
            )
        ).all()
        return [
            self._message(message, notification, patient_id)
            for message, notification in rows
        ]

    def notifications_for_patient(self, patient_id: str):
        rows = (
            self.session.execute(
                select(NotificationRecordModel).where(
                    NotificationRecordModel.patient_id == patient_id
                )
            )
            .scalars()
            .all()
        )
        return [self._notification_projection(row) for row in rows]

    def patient_history(self, patient_id: str):
        result: list[HistoryRecord] = []
        assessments = (
            self.session.execute(
                select(Assessment).where(Assessment.patient_id == patient_id)
            )
            .scalars()
            .all()
        )
        for assessment in assessments:
            result.append(
                HistoryRecord(
                    kind="ASSESSMENT",
                    resource_id=assessment.assessment_id,
                    event_time=assessment.created_at,
                    patient_id=assessment.patient_id,
                    assignment_id=assessment.assignment_id,
                    fields={
                        "assessment_id": assessment.assessment_id,
                        "status": assessment.status,
                        "review_state": assessment.review_state,
                        "created_at": assessment.created_at,
                    },
                )
            )
        reviews = self.session.execute(
            select(AssessmentReview, Assessment.patient_id)
            .join(
                Assessment, Assessment.assessment_id == AssessmentReview.assessment_id
            )
            .where(Assessment.patient_id == patient_id)
        ).all()
        for review, owner_patient_id in reviews:
            result.append(
                HistoryRecord(
                    kind="REVIEW",
                    resource_id=review.review_id,
                    event_time=review.recorded_at,
                    patient_id=owner_patient_id,
                    assignment_id=review.assignment_id,
                    fields={
                        "review_id": review.review_id,
                        "assessment_id": review.assessment_id,
                        "decision": review.decision,
                        "recorded_at": review.recorded_at,
                    },
                )
            )
        result.extend(self._history_messages(patient_id=patient_id))
        result.extend(self._history_notifications(patient_id=patient_id))
        return result

    def assignment_history(self, assignment_id: str):
        result: list[HistoryRecord] = []
        assessments = (
            self.session.execute(
                select(Assessment).where(Assessment.assignment_id == assignment_id)
            )
            .scalars()
            .all()
        )
        patient_by_assessment = {
            row.assessment_id: row.patient_id for row in assessments
        }
        for assessment in assessments:
            result.append(
                HistoryRecord(
                    kind="ASSESSMENT",
                    resource_id=assessment.assessment_id,
                    event_time=assessment.created_at,
                    patient_id=assessment.patient_id,
                    assignment_id=assessment.assignment_id,
                    fields={
                        "assessment_id": assessment.assessment_id,
                        "status": assessment.status,
                        "review_state": assessment.review_state,
                        "created_at": assessment.created_at,
                    },
                )
            )
        reviews = (
            self.session.execute(
                select(AssessmentReview).where(
                    AssessmentReview.assignment_id == assignment_id
                )
            )
            .scalars()
            .all()
        )
        for review in reviews:
            patient_id = patient_by_assessment.get(review.assessment_id)
            if patient_id is None:
                continue
            result.append(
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
                    },
                )
            )
        result.extend(self._history_messages(assignment_id=assignment_id))
        result.extend(self._history_notifications(assignment_id=assignment_id))
        acknowledgements = (
            self.session.execute(
                select(DocumentAcknowledgement).where(
                    DocumentAcknowledgement.assignment_id == assignment_id
                )
            )
            .scalars()
            .all()
        )
        for acknowledgement in acknowledgements:
            patient_id = patient_by_assessment.get(acknowledgement.assessment_id)
            if patient_id is None:
                continue
            result.append(
                HistoryRecord(
                    kind="ACKNOWLEDGEMENT",
                    resource_id=acknowledgement.acknowledgement_id,
                    event_time=acknowledgement.acknowledged_at,
                    patient_id=patient_id,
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
        return result

    def _history_messages(
        self, *, patient_id: str | None = None, assignment_id: str | None = None
    ) -> list[HistoryRecord]:
        query = (
            select(FollowUpMessage, Assessment.patient_id, NotificationRecordModel)
            .join(Assessment, Assessment.assessment_id == FollowUpMessage.assessment_id)
            .join(
                NotificationRecordModel,
                NotificationRecordModel.message_id == FollowUpMessage.message_id,
            )
        )
        if patient_id is not None:
            query = query.where(Assessment.patient_id == patient_id)
        if assignment_id is not None:
            query = query.where(FollowUpMessage.assignment_id == assignment_id)
        rows = self.session.execute(query).all()
        return [
            self._message_history(message, owner_id, notification)
            for message, owner_id, notification in rows
        ]

    def _history_notifications(
        self, *, patient_id: str | None = None, assignment_id: str | None = None
    ) -> list[HistoryRecord]:
        query = select(
            NotificationRecordModel, Assessment.patient_id, Assessment.assignment_id
        ).join(
            Assessment,
            Assessment.assessment_id == NotificationRecordModel.assessment_id,
        )
        if patient_id is not None:
            query = query.where(NotificationRecordModel.patient_id == patient_id)
        if assignment_id is not None:
            query = query.where(Assessment.assignment_id == assignment_id)
        rows = self.session.execute(query).all()
        return [
            self._notification_history(row, owner_id, owner_assignment_id)
            for row, owner_id, owner_assignment_id in rows
        ]

    def document(self, document_id: str) -> DocumentRecord | None:
        row = self.session.get(MedicalDocument, document_id)
        if row is None:
            return None
        return DocumentRecord(
            document_id=row.document_id,
            patient_id=row.patient_id,
            storage_key=row.storage_key,
            original_filename_sanitized=row.original_filename_sanitized,
            declared_media_type=row.declared_media_type,
            byte_size=row.byte_size,
            content_sha256=row.content_sha256,
        )

    def bindings_for_assignment_document(self, assignment_id: str, document_id: str):
        rows = self.session.execute(
            select(AssessmentDocument, Assessment)
            .join(
                Assessment, Assessment.assessment_id == AssessmentDocument.assessment_id
            )
            .where(
                Assessment.assignment_id == assignment_id,
                AssessmentDocument.document_id == document_id,
            )
        ).all()
        return [self._binding(binding, assessment) for binding, assessment in rows]

    def binding(
        self,
        *,
        assignment_id: str,
        assessment_id: str,
        document_id: str,
        binding_id: str,
    ) -> DocumentBindingRecord | None:
        row = self.session.execute(
            select(AssessmentDocument, Assessment)
            .join(
                Assessment, Assessment.assessment_id == AssessmentDocument.assessment_id
            )
            .where(
                Assessment.assignment_id == assignment_id,
                Assessment.assessment_id == assessment_id,
                AssessmentDocument.document_id == document_id,
                AssessmentDocument.binding_id == binding_id,
            )
        ).one_or_none()
        return self._binding(*row) if row is not None else None

    @staticmethod
    def _binding(
        binding: AssessmentDocument, assessment: Assessment
    ) -> DocumentBindingRecord:
        return DocumentBindingRecord(
            binding_id=binding.binding_id,
            assessment_id=binding.assessment_id,
            assignment_id=assessment.assignment_id,
            patient_id=binding.patient_id,
            document_id=binding.document_id,
            extraction_id=binding.extraction_id,
            extraction_version=binding.extraction_version,
            document_sha256_at_bind=binding.document_sha256_at_bind,
            attachment_role=binding.attachment_role,
        )

    def read_document_content(self, storage_key: str, *, max_bytes: int) -> bytes:
        if self.document_store is None:
            raise StorageError("C3 DOC8 has no configured private document store.")
        row = self.session.execute(
            select(MedicalDocument).where(MedicalDocument.storage_key == storage_key)
        ).scalar_one_or_none()
        if row is None or row.byte_size > max_bytes or row.content_sha256 is None:
            fail("document_integrity_mismatch")
        try:
            return self.document_store.read_verified(
                storage_key,
                expected_sha256=row.content_sha256,
                expected_size=row.byte_size,
            )
        except (DocumentIntegrityError, StorageError):
            fail("document_integrity_mismatch")

    def acknowledgement_exists(
        self, *, assignment_id: str, assessment_id: str, binding_id: str
    ) -> bool:
        return (
            self.session.execute(
                select(DocumentAcknowledgement.acknowledgement_id).where(
                    DocumentAcknowledgement.assignment_id == assignment_id,
                    DocumentAcknowledgement.assessment_id == assessment_id,
                    DocumentAcknowledgement.binding_id == binding_id,
                )
            ).first()
            is not None
        )

    def insert_acknowledgement_and_event(
        self,
        acknowledgement: DocumentAcknowledgementRecord,
        event: ExtractionEventRecord,
    ) -> None:
        # CP02-R1's acknowledgement-first order satisfies the C3 event guard;
        # the acknowledgement -> event FK is deferred until commit.
        self.session.add(
            DocumentAcknowledgement(
                acknowledgement_id=acknowledgement.acknowledgement_id,
                assignment_id=acknowledgement.assignment_id,
                assessment_id=acknowledgement.assessment_id,
                document_id=acknowledgement.document_id,
                binding_id=acknowledgement.binding_id,
                extraction_id=acknowledgement.extraction_id,
                extraction_version=acknowledgement.extraction_version,
                extraction_event_id=event.event_id,
                actor_user_id=acknowledgement.actor_user_id,
                acknowledged_at=acknowledgement.acknowledged_at,
                idempotency_key_hash=acknowledgement.idempotency_key_hash,
            )
        )
        self.session.flush()
        self.session.add(
            ExtractionEvent(
                event_id=event.event_id,
                document_id=event.document_id,
                extraction_id=event.extraction_id,
                extraction_version=event.extraction_version,
                event_type=event.event_type,
                actor_user_id=event.actor_user_id,
                actor_role="DOCTOR",
                field_diffs_json={},
                recorded_at=event.recorded_at,
            )
        )
        self.session.flush()

    def permanent_key_exists(self, entity: str, digest: str) -> bool:
        model = {
            "assessment_review": AssessmentReview,
            "follow_up_message": FollowUpMessage,
            "document_acknowledgement": DocumentAcknowledgement,
        }.get(entity)
        if model is None:
            raise ValueError("Unknown C3 permanent-key entity.")
        return (
            self.session.execute(
                select(model.idempotency_key_hash).where(
                    model.idempotency_key_hash == digest
                )
            ).first()
            is not None
        )

    def record_audit(
        self,
        *,
        event_type: str,
        actor_user_id: str,
        subject_type: str,
        subject_id: str,
        payload: Mapping[str, Any],
    ) -> None:
        # These closed C3 values are added to the shared C1 allowlist only in
        # the separate application-integration patch. The row uses C1's audit
        # digest function and commits with the business/idempotency effects.
        self.session.add(
            WorkflowAuditEvent(
                audit_id=str(uuid.uuid4()),
                event_type=event_type,
                actor_user_id=actor_user_id,
                subject_type=subject_type,
                subject_id=subject_id,
                request_id=None,
                code=None,
                outcome=C1.OUTCOME_SUCCESS,
                payload_sha256=payload_digest(payload),
                recorded_at=self.clock.now_iso(),
            )
        )

    @staticmethod
    def _notification(row: NotificationRecordModel) -> NotificationRecord:
        return NotificationRecord(
            notification_id=row.notification_id,
            recipient_user_id=row.recipient_user_id,
            patient_id=row.patient_id,
            assessment_id=row.assessment_id,
            review_id=row.review_id,
            message_id=row.message_id,
            notification_type=row.notification_type,
            system_event_key=row.system_event_key,
            delivery_state=row.delivery_state,
            version=row.version,
            created_at=row.created_at,
            read_at=row.read_at,
        )

    def _notification_projection(
        self, row: NotificationRecordModel
    ) -> NotificationProjection:
        assessment = self.session.get(Assessment, row.assessment_id)
        if assessment is None:
            raise ValueError("Notification assessment is missing.")
        return NotificationProjection(
            notification_id=row.notification_id,
            recipient_user_id=row.recipient_user_id,
            patient_id=row.patient_id,
            assignment_id=assessment.assignment_id,
            assessment_id=row.assessment_id,
            notification_type=row.notification_type,
            review_id=row.review_id,
            message_id=row.message_id,
            system_event_key=row.system_event_key,
            delivery_state=row.delivery_state,
            version=row.version,
            created_at=row.created_at,
            read_at=row.read_at,
        )

    def _message(
        self,
        row: FollowUpMessage,
        notification: NotificationRecordModel,
        patient_id: str,
    ) -> MessageProjection:
        return MessageProjection(
            message_id=row.message_id,
            patient_id=patient_id,
            assignment_id=row.assignment_id,
            assessment_id=row.assessment_id,
            review_id=row.review_id,
            body=row.body,
            prescription_json=row.prescription_json,
            created_at=row.created_at,
            notification_id=notification.notification_id,
            delivery_state=notification.delivery_state,
            notification_version=notification.version,
            read_at=notification.read_at,
        )

    def _message_history(
        self,
        row: FollowUpMessage,
        patient_id: str,
        notification: NotificationRecordModel,
    ) -> HistoryRecord:
        return HistoryRecord(
            kind="MESSAGE",
            resource_id=row.message_id,
            event_time=row.created_at,
            patient_id=patient_id,
            assignment_id=row.assignment_id,
            fields={
                "message_id": row.message_id,
                "assessment_id": row.assessment_id,
                "review_id": row.review_id,
                "body": row.body,
                "prescription_json": row.prescription_json,
                "created_at": row.created_at,
                "notification_id": notification.notification_id,
                "delivery_state": notification.delivery_state,
                "notification_version": notification.version,
                "read_at": notification.read_at,
            },
        )

    @staticmethod
    def _notification_history(
        row: NotificationRecordModel,
        patient_id: str,
        assignment_id: str,
    ) -> HistoryRecord:
        return HistoryRecord(
            kind="NOTIFICATION",
            resource_id=row.notification_id,
            event_time=row.created_at,
            patient_id=patient_id,
            assignment_id=assignment_id,
            fields={
                "notification_id": row.notification_id,
                "type": row.notification_type,
                "message_id": row.message_id,
                "delivery_state": row.delivery_state,
                "version": row.version,
                "created_at": row.created_at,
                "read_at": row.read_at,
                "review_id": row.review_id,
                "recipient_user_id": row.recipient_user_id,
                "system_event_key": row.system_event_key,
            },
        )


__all__ = ["SQLAlchemyC3Backend", "SQLAlchemyC3UnitOfWork", "result_digest"]
