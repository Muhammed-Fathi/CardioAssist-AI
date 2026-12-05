"""Executable C3 doctor/patient workflow domain service.

The service is intentionally persistence-agnostic. A Central Engineering-owned
adapter must bind ``C3Backend``/``C3UnitOfWork`` to the accepted C1/C2 database,
``BEGIN IMMEDIATE``, C1 replay/audit, C2 immutable document bindings and the
approved C3 schema. No API registrar imports this package yet, so this code
cannot expose an unapproved served contract or make a review transition against
the C2 SAFE_SCOPE database.
"""

from __future__ import annotations

import hashlib
import uuid
from collections.abc import Callable, Iterable, Mapping
from datetime import UTC, datetime
from typing import Any

from ..term1.timeutil import Clock, from_iso, to_iso, utc_now
from . import constants as C
from .errors import C3WorkflowError, fail
from .pagination import CursorCodec, CursorPosition, page_rows
from .ports import C3Backend, C3UnitOfWork
from .types import (
    AssessmentRecord,
    AssignmentRecord,
    CurrentResultEvidence,
    DocumentAcknowledgementRecord,
    DocumentContent,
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
from .validation import (
    canonical_sha256,
    is_canonical_sha256,
    is_synthetic_patient_label,
    parse_page,
    require_idempotency_key,
    require_uuid,
    safe_filename,
    validate_acknowledgement_body,
    validate_follow_up_body,
    validate_mark_read_body,
    validate_review_body,
)

# --------------------------------------------------------------------------- D5-A01/A02
# The scientific-read response assembly lives outside the class so it is pure and
# directly testable. It performs NO authorization: it is only ever reached after
# ``get_doctor_scientific_read`` has completed every existing check.
_ADAPTER_LANGUAGES = ("en", "ar-EG")


def _explanation_refusal_types() -> tuple[type[BaseException], ...]:
    """The pinned engine's refusal type plus the adapter's own.

    Imported lazily so the C3 workflow module does not import the pinned
    explanation package at import time.
    """
    from backend.app.term1.explanation_adapter import AdapterRefused
    from term1_explanations.errors import ExplanationRefusal

    return (AdapterRefused, ExplanationRefusal)


_EXPLANATION_REFUSALS: tuple[type[BaseException], ...] = _explanation_refusal_types()


def _evidence_fields(
    scientific: dict[str, Any] | None,
    *,
    session: Any = None,
    assessment: Any = None,
    snapshot: Any = None,
) -> dict[str, Any]:
    """Evidence labelling derived from the ACTUAL issued descriptor.

    Central's §7 requirement: "a synthetic input source alone does not establish
    whether a result is fabricated test science or genuine original-model
    inference." So this never infers from `scientific is not None`.

    D5-D §2 made the execution receipt durable, so the adapter can now issue a
    descriptor — but only when a PERSISTED evidence row re-verifies against the
    persisted rows it binds. When no evidence row exists (a result persisted
    before the mechanism, or a database whose completion never wrote one) the
    descriptor is ``None``, IBEE classifies ``UNVERIFIED_UPSTREAM_PROVENANCE``,
    and this function reports exactly that. The label never outruns the evidence.
    """
    from term1_explanations.provenance import classify_provenance

    if scientific is None:
        return {
            "presentation_evidence_class": "STATUS_ONLY",
            "evidence_is_trusted_upstream": False,
            "evidence_basis": "no_scientific_payload",
            # Nothing is rendered, so nothing is asserted about fabrication.
            "values_are_fabricated": None,
            "scientific_presentation": "WITHHELD_NO_RESULT",
        }

    from backend.app.term1 import explanation_adapter

    descriptor = classify_provenance(
        explanation_adapter.evidence_provenance(
            session=session, assessment=assessment, snapshot=snapshot,
            result=scientific,
        )
    )
    fabricated = descriptor.classification == "FABRICATED_FIXTURE"
    genuine = descriptor.classification == "GENUINE_EDUCATIONAL_INFERENCE"
    return {
        "presentation_evidence_class": descriptor.classification,
        "evidence_is_trusted_upstream": descriptor.trusted_upstream,
        "evidence_basis": descriptor.basis,
        # True only when the evidence SAYS fabricated; None when unknown. Never a
        # bare False, which would assert "this is real science".
        "values_are_fabricated": True if fabricated else (False if genuine else None),
        "scientific_presentation": (
            "PRESENTED_FABRICATED" if fabricated
            else ("PRESENTED_GENUINE" if genuine else "WITHHELD_UNVERIFIED")
        ),
    }


def _scientific_payload(
    assessment: Any,
    snapshot: Any,
    scientific: dict[str, Any] | None,
    *,
    language: str | None,
    session: Any = None,
) -> dict[str, Any]:
    """Assemble the doctor scientific-read response.

    ``research_output`` carries ``actual_integration.result_view`` unchanged when
    a real authorized result exists, and is ``None`` otherwise. The scientific
    payload is never synthesized, partially filled or fabricated here.
    """
    from backend.app.term1 import explanation_adapter

    source_kind = snapshot.snapshot_json["source_kind"]
    if not str(source_kind).startswith("synthetic_demo_"):
        # Only the synthetic-demo educational family may cross this boundary.
        fail("non_synthetic_source_refused")

    payload: dict[str, Any] = {
        "contract_version": C.CONTRACT_VERSION,
        "assessment_id": assessment.assessment_id,
        "assignment_id": assessment.assignment_id,
        "snapshot_id": assessment.snapshot_id,
        # The snapshot digest lives on the SNAPSHOT row, not on the assessment.
        # ``assessment.snapshot_sha256`` does not exist and raised AttributeError,
        # which the route turned into a 500 internal_error. Reading it from
        # ``snapshot`` (already verified above by ``_verify_snapshot``, which does
        # compare the two rows' ids) is both correct and the value the caller is
        # entitled to.
        "snapshot_sha256": snapshot.snapshot_sha256,
        "status": assessment.status,
        "review_state": assessment.review_state,
        "review_version": assessment.review_version,
        "current_result_id": assessment.current_result_id,
        "source_kind": source_kind,
        # D5-C §7: evidence class is DERIVED FROM ACTUAL EVIDENCE, never from the
        # mere presence of a scientific payload.
        #
        # The previous derivation asserted AUTHORIZED_EDUCATIONAL_INFERENCE and
        # values_are_fabricated=False whenever ``scientific is not None``. That is
        # an unconditional assumption: a synthetic *input* source says nothing
        # about whether a model executed, and the D4 application execution does
        # not persist the D3 receipt that alone could establish it (see
        # docs/term1/d5_c/IBEE_R1_PROVENANCE_COMPATIBILITY.md).
        #
        # Now the descriptor comes from IBEE's own classifier over the evidence
        # actually issued, so the label cannot outrun the evidence. With no
        # verifiable upstream provenance this reports UNVERIFIED, and the
        # scientific presentation is withheld below rather than asserted.
        **_evidence_fields(
            scientific, session=session, assessment=assessment, snapshot=snapshot
        ),
        "research_output": scientific,
        "explanations": None,
    }
    if scientific is None:
        return payload

    # When the evidence is not established, the scientific PRESENTATION is
    # withheld even though ``research_output`` is populated: the caller gets the
    # facts but no rendered scientific narrative that would imply verified
    # execution. IBEE refuses to render in this case anyway; catching it here
    # keeps the response shape honest instead of relying on a refusal.
    if payload["scientific_presentation"] == "WITHHELD_UNVERIFIED":
        payload["explanations"] = None
        return payload

    if language is None:
        payload["explanations"] = explanation_adapter.render_doctor_explanation_pair(
            assessment=assessment, snapshot=snapshot, result=scientific,
            session=session,
        )
    else:
        payload["explanations"] = {
            language: explanation_adapter.render_doctor_explanation(
                assessment=assessment,
                snapshot=snapshot,
                result=scientific,
                language=language,
                session=session,
            )
        }
    return payload

class C3WorkflowService:
    """Candidate implementation for D1-D4, M1-M3, H2-H3 and DOC8-DOC9."""

    def __init__(
        self,
        *,
        backend: C3Backend,
        cursor_codec: CursorCodec,
        clock: Clock | Callable[[], datetime] | None = None,
    ) -> None:
        self._backend = backend
        self._cursor_codec = cursor_codec
        self._clock = clock or utc_now

    # ------------------------------------------------------------------ D1
    def list_doctor_patients(
        self,
        *,
        actor_user_id: str,
        limit: str | None = None,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        limit_value, cursor_value = parse_page(limit, cursor)
        with self._backend.transaction(write=False) as uow:
            actor = self._principal(uow, actor_user_id, C.ROLE_DOCTOR)
            rows = [
                row
                for row in uow.assignments_for_doctor(self._doctor_id(actor))
                if row.doctor_id == actor.doctor_id and row.revoked_at is None
            ]
            for row in rows:
                if not is_synthetic_patient_label(row.patient_label):
                    fail("internal_error")
            items, next_token = self._page(
                rows,
                limit=limit_value,
                cursor=cursor_value,
                endpoint="/v1/doctor/patients",
                actor_binding=self._doctor_binding(actor),
                filters={},
                event_time=lambda row: row.assigned_at,
                kind_rank=lambda _row: C.CURSOR_RANKS["ASSIGNMENT"],
                resource_id=lambda row: row.assignment_id,
            )
            return {
                "contract_version": C.CONTRACT_VERSION,
                "items": [
                    {
                        "assignment_id": row.assignment_id,
                        "patient_label": row.patient_label,
                        "active": True,
                    }
                    for row in items
                ],
                "next_cursor": next_token,
            }

    # ------------------------------------------------------------------ D2
    def list_review_queue(
        self,
        *,
        actor_user_id: str,
        assignment_id: str,
        limit: str | None = None,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        assignment_id = require_uuid(assignment_id, field="assignment_id")
        limit_value, cursor_value = parse_page(limit, cursor)
        with self._backend.transaction(write=False) as uow:
            actor = self._principal(uow, actor_user_id, C.ROLE_DOCTOR)
            assignment = self._owned_assignment(uow, actor, assignment_id, replay=False)
            eligible: list[AssessmentRecord] = []
            for assessment in uow.assessments_for_assignment(assignment.assignment_id):
                if (
                    assessment.assignment_id != assignment.assignment_id
                    or assessment.patient_id != assignment.patient_id
                ):
                    continue
                review = uow.review_for_assessment(assessment.assessment_id)
                self._assert_review_projection(assessment, review)
                proof = uow.current_result_evidence(assessment.assessment_id)
                if self._eligible_for_review(assessment, proof):
                    self._verify_snapshot(
                        assessment, uow.snapshot(assessment.assessment_id)
                    )
                    eligible.append(assessment)
            items, next_token = self._page(
                eligible,
                limit=limit_value,
                cursor=cursor_value,
                endpoint="/v1/doctor/assignments/{assignment_id}/assessments",
                actor_binding=self._doctor_binding(actor),
                filters={"assignment_id": assignment.assignment_id},
                event_time=lambda row: row.created_at,
                kind_rank=lambda _row: C.CURSOR_RANKS["ASSESSMENT"],
                resource_id=lambda row: row.assessment_id,
            )
            return {
                "contract_version": C.CONTRACT_VERSION,
                "items": [
                    {
                        "assessment_id": row.assessment_id,
                        "assignment_id": row.assignment_id,
                        "status": row.status,
                        "review_state": row.review_state,
                        "review_version": row.review_version,
                        "created_at": row.created_at,
                    }
                    for row in items
                ],
                "next_cursor": next_token,
            }

    def get_doctor_assessment(
        self, *, actor_user_id: str, assessment_id: str
    ) -> dict[str, Any]:
        """Assigned-doctor detail helper; central routing reuses the existing S2 path."""
        assessment_id = require_uuid(assessment_id, field="assessment_id")
        with self._backend.transaction(write=False) as uow:
            actor = self._principal(uow, actor_user_id, C.ROLE_DOCTOR)
            assessment, _assignment = self._assessment_for_doctor(
                uow, actor, assessment_id, replay=False
            )
            snapshot = uow.snapshot(assessment.assessment_id)
            self._verify_snapshot(assessment, snapshot)
            review = uow.review_for_assessment(assessment.assessment_id)
            self._assert_review_projection(assessment, review)
            document = snapshot.snapshot_json
            return {
                "contract_version": C.CONTRACT_VERSION,
                "assessment_id": assessment.assessment_id,
                "assignment_id": assessment.assignment_id,
                "snapshot_id": assessment.snapshot_id,
                "snapshot_sha256": snapshot.snapshot_sha256,
                "status": assessment.status,
                "review_state": assessment.review_state,
                "review_version": assessment.review_version,
                "inputs": document["inputs"],
                "units": document["units"],
                "missing_reasons": document["missing_reasons"],
                "attached_documents": document["attached_documents"],
                "research_output": None,
                "created_at": assessment.created_at,
                "updated_at": assessment.updated_at,
            }

    # ------------------------------------------------------------------ D5-A01
    def get_doctor_scientific_read(
        self,
        *,
        actor_user_id: str,
        assessment_id: str,
        language: str | None = None,
    ) -> dict[str, Any]:
        """D5-A01/D5-A02 — the authorized doctor scientific read.

        Every authorization step is the EXISTING one, in the existing order:

        1. authenticated doctor principal (``_principal`` with ROLE_DOCTOR);
        2. the assessment is the doctor's own, through the live assignment
           (``_assessment_for_doctor`` — non-enumerating ``assessment_not_found``
           for a wrong doctor, a revoked assignment or a mismatched patient);
        3. the applicable consent policy (``_require_consent``);
        4. snapshot integrity (``_verify_snapshot``);
        5. review-projection consistency (``_assert_review_projection``).

        Only then is the scientific projection requested, and it comes from
        ``actual_integration.result_view`` through the backend port — the single
        activation-gated result producer. ``result_view`` is NOT treated as role
        authorization; it runs strictly after all of the above.

        The bilingual presentation is produced by the pinned IBEE package through
        the thin adapter, from the SAME persisted projection. Language selection
        cannot execute inference: this method has no executor, and the adapter is
        a pure transformation.
        """
        assessment_id = require_uuid(assessment_id, field="assessment_id")
        if language is not None:
            requested = language.strip()
            if requested not in _ADAPTER_LANGUAGES:
                fail("unsupported_language")
        else:
            requested = None

        with self._backend.transaction(write=False) as uow:
            actor = self._principal(uow, actor_user_id, C.ROLE_DOCTOR)
            assessment, _assignment = self._assessment_for_doctor(
                uow, actor, assessment_id, replay=False
            )
            self._require_consent(uow, assessment.patient_id)
            snapshot = uow.snapshot(assessment.assessment_id)
            self._verify_snapshot(assessment, snapshot)
            review = uow.review_for_assessment(assessment.assessment_id)
            self._assert_review_projection(assessment, review)

            # the ONE scientific producer, after every authorization step above
            scientific = uow.authorized_scientific_view(assessment.assessment_id)
            # D5-D §2: the evidence descriptor is read from the durable evidence
            # row INSIDE the same read transaction as the result it describes, so
            # the two cannot be sampled from different states.
            #
            # The payload MUST be assembled inside this block too: the unit of
            # work closes its connection on exit, so passing its session out
            # means every later query raises ResourceClosedError -- which the
            # route turns into a 500. And the assembly belongs here anyway, on
            # the same consistent read.
            try:
                return _scientific_payload(
                    assessment, snapshot, scientific, language=requested,
                    session=getattr(uow, "session", None),
                )
            except _EXPLANATION_REFUSALS as _refused:
                # IBEE or the adapter declined to produce a verified explanation.
                # The refusal is surfaced as a fixed, non-enumerating validation
                # failure: it never becomes a 500 and never carries the internal
                # reason, and the already-authorized scientific projection is NOT
                # returned partially in its place.
                fail("explanation_unavailable")

    # ------------------------------------------------------------------ D3
    def record_review(
        self,
        *,
        actor_user_id: str,
        assessment_id: str,
        body: Any,
        idempotency_key: str,
    ) -> dict[str, Any]:
        assessment_id = require_uuid(assessment_id, field="assessment_id")
        request = validate_review_body(body)
        raw_key = require_idempotency_key(idempotency_key)
        public_fields = {"assessment_id": assessment_id, **request}
        with self._backend.transaction(write=True) as uow:
            actor = self._principal(uow, actor_user_id, C.ROLE_DOCTOR)
            handle = uow.replays.begin(
                actor_user_id=actor.user_id,
                operation="C3_D3_REVIEW",
                target_ref=assessment_id,
                raw_key=raw_key,
                public_fields=public_fields,
            )
            if handle.is_replay:
                self._reauthorize_review_replay(uow, actor, assessment_id)
                return dict(handle.replay_body or {})
            self._assert_unused_permanent_key(
                uow, "assessment_review", handle.row_idempotency_hash
            )
            assessment, assignment = self._assessment_for_doctor(
                uow, actor, assessment_id, replay=False
            )
            self._require_consent(uow, assignment.patient_id)
            current_review = uow.review_for_assessment(assessment.assessment_id)
            self._assert_review_projection(assessment, current_review)
            if (
                request["expected_review_state"] != assessment.review_state
                or request["expected_review_version"] != assessment.review_version
            ):
                fail("review_conflict")
            if (
                assessment.review_state != C.REVIEW_NOT_REVIEWED
                or assessment.review_version != 0
                or current_review is not None
                or assessment.current_review_id is not None
                or not self._eligible_for_review(
                    assessment,
                    uow.current_result_evidence(assessment.assessment_id),
                )
            ):
                fail("review_transition_conflict")
            self._verify_snapshot(assessment, uow.snapshot(assessment.assessment_id))

            review = ReviewRecord(
                review_id=str(uuid.uuid4()),
                assessment_id=assessment.assessment_id,
                assignment_id=assignment.assignment_id,
                reviewer_user_id=actor.user_id,
                decision=request["decision"],
                reason_code=request["reason_code"],
                rationale=request["rationale"],
                idempotency_key_hash=handle.row_idempotency_hash,
                recorded_at=self._now_iso(),
            )
            updated_assessment = uow.insert_review_and_cas(
                review,
                expected_state=request["expected_review_state"],
                expected_version=request["expected_review_version"],
            )
            if updated_assessment is None:
                fail("review_conflict")
            saved_review = uow.review_for_assessment(assessment.assessment_id)
            self._assert_review_projection(updated_assessment, saved_review)
            if (
                updated_assessment.review_state != review.decision
                or updated_assessment.review_version != 1
                or updated_assessment.current_review_id != review.review_id
            ):
                fail("internal_error")

            recipient_user_id = self._patient_user_id(uow, assignment.patient_id)
            notification = NotificationRecord(
                notification_id=str(uuid.uuid4()),
                recipient_user_id=recipient_user_id,
                patient_id=assignment.patient_id,
                assessment_id=assessment.assessment_id,
                review_id=review.review_id,
                message_id=None,
                notification_type=C.NOTIFICATION_REVIEW_RECORDED,
                system_event_key=self._system_event_key(
                    C.NOTIFICATION_REVIEW_RECORDED,
                    recipient_user_id,
                    review.review_id,
                ),
                delivery_state=C.NOTIFICATION_PENDING,
                version=0,
                created_at=review.recorded_at,
                read_at=None,
            )
            self._publish_local_notification(uow, notification)
            response = {
                "contract_version": C.CONTRACT_VERSION,
                "review_id": review.review_id,
                "assessment_id": assessment.assessment_id,
                "decision": review.decision,
                "reason_code": review.reason_code,
                "effective_state": review.decision,
                "review_version": 1,
                "status": updated_assessment.status,
                "recorded_at": review.recorded_at,
            }
            uow.record_audit(
                event_type=C.AUDIT_REVIEW_RECORDED,
                actor_user_id=actor.user_id,
                subject_type="ASSESSMENT",
                subject_id=assessment.assessment_id,
                payload={
                    "assignment_id": assignment.assignment_id,
                    "review_id": review.review_id,
                    "decision": review.decision,
                    "reason_code": review.reason_code,
                    "review_version": 1,
                },
            )
            uow.replays.remember(handle, status_code=201, public_response=response)
            return response

    # ------------------------------------------------------------------ D4
    def create_follow_up(
        self,
        *,
        actor_user_id: str,
        assessment_id: str,
        body: Any,
        idempotency_key: str,
    ) -> dict[str, Any]:
        assessment_id = require_uuid(assessment_id, field="assessment_id")
        request = validate_follow_up_body(body)
        raw_key = require_idempotency_key(idempotency_key)
        review_id = request["review_id"]
        public_fields = {
            "assessment_id": assessment_id,
            **request,
        }
        with self._backend.transaction(write=True) as uow:
            actor = self._principal(uow, actor_user_id, C.ROLE_DOCTOR)
            handle = uow.replays.begin(
                actor_user_id=actor.user_id,
                operation="C3_D4_FOLLOW_UP",
                target_ref=review_id,
                raw_key=raw_key,
                public_fields=public_fields,
            )
            if handle.is_replay:
                self._reauthorize_follow_up_replay(uow, actor, assessment_id, review_id)
                return dict(handle.replay_body or {})
            self._assert_unused_permanent_key(
                uow, "follow_up_message", handle.row_idempotency_hash
            )
            assessment, assignment = self._assessment_for_doctor(
                uow, actor, assessment_id, replay=False
            )
            self._require_consent(uow, assignment.patient_id)
            review = uow.review(review_id)
            if (
                review is None
                or review.assessment_id != assessment.assessment_id
                or review.assignment_id != assignment.assignment_id
                or review.reviewer_user_id != actor.user_id
                or assessment.current_review_id != review.review_id
                or assessment.review_state != review.decision
            ):
                fail("assessment_not_found")
            if review.decision not in {
                C.REVIEW_ACCEPTED,
                C.REVIEW_REASSESSMENT_REQUESTED,
            }:
                fail("review_transition_conflict")
            if not self._eligible_current_result(
                assessment, uow.current_result_evidence(assessment.assessment_id)
            ):
                fail("review_transition_conflict")
            self._verify_snapshot(assessment, uow.snapshot(assessment.assessment_id))
            if uow.follow_up_for_review(review.review_id) is not None:
                fail("concurrency_conflict")

            created_at = self._now_iso()
            message_id = str(uuid.uuid4())
            notification_id = str(uuid.uuid4())
            follow_up = FollowUpRecord(
                message_id=message_id,
                assessment_id=assessment.assessment_id,
                assignment_id=assignment.assignment_id,
                review_id=review.review_id,
                author_user_id=actor.user_id,
                body=request["note"],
                prescription_json=request["prescription_json"],
                idempotency_key_hash=handle.row_idempotency_hash,
                created_at=created_at,
                notification_id=notification_id,
                delivery_state=C.NOTIFICATION_PENDING,
                notification_version=0,
                read_at=None,
            )
            notification = NotificationRecord(
                notification_id=notification_id,
                recipient_user_id=self._patient_user_id(uow, assignment.patient_id),
                patient_id=assignment.patient_id,
                assessment_id=assessment.assessment_id,
                review_id=review.review_id,
                message_id=message_id,
                notification_type=C.NOTIFICATION_FOLLOW_UP_AVAILABLE,
                system_event_key=None,
                delivery_state=C.NOTIFICATION_PENDING,
                version=0,
                created_at=created_at,
                read_at=None,
            )
            uow.insert_follow_up(follow_up)
            self._publish_local_notification(uow, notification)
            response = {
                "contract_version": C.CONTRACT_VERSION,
                "message_id": message_id,
                "notification_id": notification_id,
                "assessment_id": assessment.assessment_id,
                "review_id": review.review_id,
                "created_at": created_at,
            }
            uow.record_audit(
                event_type=C.AUDIT_FOLLOW_UP_CREATED,
                actor_user_id=actor.user_id,
                subject_type="FOLLOW_UP_MESSAGE",
                subject_id=message_id,
                payload={
                    "assignment_id": assignment.assignment_id,
                    "assessment_id": assessment.assessment_id,
                    "review_id": review.review_id,
                    "notification_id": notification_id,
                },
            )
            uow.replays.remember(handle, status_code=201, public_response=response)
            return response

    # ------------------------------------------------------------------ M1
    def list_my_messages(
        self,
        *,
        actor_user_id: str,
        limit: str | None = None,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        limit_value, cursor_value = parse_page(limit, cursor)
        with self._backend.transaction(write=False) as uow:
            actor = self._principal(uow, actor_user_id, C.ROLE_PATIENT)
            patient_id = self._patient_id(actor)
            records = [
                row
                for row in uow.messages_for_patient(patient_id)
                if row.patient_id == patient_id
            ]
            items, next_token = self._page(
                records,
                limit=limit_value,
                cursor=cursor_value,
                endpoint="/v1/me/messages",
                actor_binding=self._patient_binding(actor),
                filters={},
                event_time=lambda row: row.created_at,
                kind_rank=lambda _row: C.CURSOR_RANKS["MESSAGE"],
                resource_id=lambda row: row.message_id,
            )
            return {
                "contract_version": C.CONTRACT_VERSION,
                "items": [self._message_projection(row) for row in items],
                "next_cursor": next_token,
            }

    # ------------------------------------------------------------------ M2
    def list_my_notifications(
        self,
        *,
        actor_user_id: str,
        limit: str | None = None,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        limit_value, cursor_value = parse_page(limit, cursor)
        with self._backend.transaction(write=False) as uow:
            actor = self._principal(uow, actor_user_id, C.ROLE_PATIENT)
            patient_id = self._patient_id(actor)
            records = [
                row
                for row in uow.notifications_for_patient(patient_id)
                if row.patient_id == patient_id
                and row.recipient_user_id == actor.user_id
            ]
            items, next_token = self._page(
                records,
                limit=limit_value,
                cursor=cursor_value,
                endpoint="/v1/me/notifications",
                actor_binding=self._patient_binding(actor),
                filters={},
                event_time=lambda row: row.created_at,
                kind_rank=lambda _row: C.CURSOR_RANKS["NOTIFICATION"],
                resource_id=lambda row: row.notification_id,
            )
            return {
                "contract_version": C.CONTRACT_VERSION,
                "items": [self._notification_projection(row) for row in items],
                "next_cursor": next_token,
            }

    # ------------------------------------------------------------------ M3
    def mark_notification_read(
        self,
        *,
        actor_user_id: str,
        notification_id: str,
        body: Any,
        idempotency_key: str,
    ) -> dict[str, Any]:
        notification_id = require_uuid(notification_id, field="notification_id")
        request = validate_mark_read_body(body)
        raw_key = require_idempotency_key(idempotency_key)
        public_fields = {"notification_id": notification_id, **request}
        with self._backend.transaction(write=True) as uow:
            actor = self._principal(uow, actor_user_id, C.ROLE_PATIENT)
            patient_id = self._patient_id(actor)
            handle = uow.replays.begin(
                actor_user_id=actor.user_id,
                operation="C3_M3_NOTIFICATION_READ",
                target_ref=notification_id,
                raw_key=raw_key,
                public_fields=public_fields,
            )
            if handle.is_replay:
                self._owned_notification(uow, actor, patient_id, notification_id)
                return dict(handle.replay_body or {})
            notification = self._owned_notification(
                uow, actor, patient_id, notification_id
            )
            self._check_notification_version_pair(notification)
            expected_version = request["expected_version"]
            if notification.version != expected_version:
                fail("version_conflict")
            did_transition = False
            if notification.delivery_state == C.NOTIFICATION_READ:
                # Terminal read is idempotent at the exact current version.
                updated = notification
            elif notification.delivery_state in {
                C.NOTIFICATION_PENDING,
                C.NOTIFICATION_DELIVERED,
            }:
                read_at = self._now_iso()
                updated = uow.transition_notification(
                    notification_id,
                    expected_version=expected_version,
                    new_state=C.NOTIFICATION_READ,
                    read_at=read_at,
                )
                if updated is None:
                    fail("version_conflict")
                if (
                    updated.notification_id != notification.notification_id
                    or updated.recipient_user_id != notification.recipient_user_id
                    or updated.patient_id != notification.patient_id
                    or updated.assessment_id != notification.assessment_id
                    or updated.review_id != notification.review_id
                    or updated.message_id != notification.message_id
                    or updated.notification_type != notification.notification_type
                    or updated.system_event_key != notification.system_event_key
                    or updated.created_at != notification.created_at
                    or updated.delivery_state != C.NOTIFICATION_READ
                    or updated.version != expected_version + 1
                    or updated.read_at != read_at
                ):
                    fail("internal_error")
                self._check_notification_version_pair(updated)
                did_transition = True
            else:
                fail("internal_error")
            response = {
                "contract_version": C.CONTRACT_VERSION,
                "notification_id": updated.notification_id,
                "delivery_state": updated.delivery_state,
                "version": updated.version,
                "read_at": updated.read_at,
            }
            if did_transition:
                uow.record_audit(
                    event_type=C.AUDIT_NOTIFICATION_READ,
                    actor_user_id=actor.user_id,
                    subject_type="NOTIFICATION",
                    subject_id=notification_id,
                    payload={
                        "version": updated.version,
                        "delivery_state": updated.delivery_state,
                    },
                )
            uow.replays.remember(handle, status_code=200, public_response=response)
            return response

    # ------------------------------------------------------------------ H2
    def patient_history(
        self,
        *,
        actor_user_id: str,
        limit: str | None = None,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        limit_value, cursor_value = parse_page(limit, cursor)
        with self._backend.transaction(write=False) as uow:
            actor = self._principal(uow, actor_user_id, C.ROLE_PATIENT)
            patient_id = self._patient_id(actor)
            assessments = {
                row.assessment_id: row
                for row in uow.assessments_for_patient(patient_id)
                if row.patient_id == patient_id
            }
            for assessment in assessments.values():
                self._assert_review_projection(
                    assessment, uow.review_for_assessment(assessment.assessment_id)
                )
            rows = [
                row
                for row in uow.patient_history(patient_id)
                if row.patient_id == patient_id
            ]
            self._validate_history_rows(rows, expected_assignment=None)
            self._verify_review_history(uow, rows, assessments)
            items, next_token = self._page(
                rows,
                limit=limit_value,
                cursor=cursor_value,
                endpoint="/v1/me/history",
                actor_binding=self._patient_binding(actor),
                filters={},
                event_time=lambda row: row.event_time,
                kind_rank=lambda row: self._history_rank(row.kind),
                resource_id=lambda row: row.resource_id,
            )
            return {
                "contract_version": C.CONTRACT_VERSION,
                "items": [
                    self._history_projection(row, include_acknowledgements=False)
                    for row in items
                ],
                "next_cursor": next_token,
            }

    # ------------------------------------------------------------------ H3
    def doctor_assignment_history(
        self,
        *,
        actor_user_id: str,
        assignment_id: str,
        limit: str | None = None,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        assignment_id = require_uuid(assignment_id, field="assignment_id")
        limit_value, cursor_value = parse_page(limit, cursor)
        with self._backend.transaction(write=False) as uow:
            actor = self._principal(uow, actor_user_id, C.ROLE_DOCTOR)
            assignment = self._owned_assignment(uow, actor, assignment_id, replay=False)
            assessments = {
                row.assessment_id: row
                for row in uow.assessments_for_assignment(assignment.assignment_id)
                if row.assignment_id == assignment.assignment_id
                and row.patient_id == assignment.patient_id
            }
            for assessment in assessments.values():
                self._assert_review_projection(
                    assessment, uow.review_for_assessment(assessment.assessment_id)
                )
            rows = [
                row
                for row in uow.assignment_history(assignment.assignment_id)
                if row.assignment_id == assignment.assignment_id
                and row.patient_id == assignment.patient_id
            ]
            self._validate_history_rows(
                rows, expected_assignment=assignment.assignment_id
            )
            self._verify_review_history(uow, rows, assessments)
            items, next_token = self._page(
                rows,
                limit=limit_value,
                cursor=cursor_value,
                endpoint="/v1/doctor/assignments/{assignment_id}/history",
                actor_binding=self._doctor_binding(actor),
                filters={"assignment_id": assignment.assignment_id},
                event_time=lambda row: row.event_time,
                kind_rank=lambda row: self._history_rank(row.kind),
                resource_id=lambda row: row.resource_id,
            )
            return {
                "contract_version": C.CONTRACT_VERSION,
                "items": [
                    self._history_projection(row, include_acknowledgements=True)
                    for row in items
                ],
                "next_cursor": next_token,
            }

    # ---------------------------------------------------------------- DOC8
    def get_original_document(
        self,
        *,
        actor_user_id: str,
        assignment_id: str,
        document_id: str,
    ) -> DocumentContent:
        assignment_id = require_uuid(assignment_id, field="assignment_id")
        document_id = require_uuid(document_id, field="document_id")
        with self._backend.transaction(write=False) as uow:
            actor = self._principal(uow, actor_user_id, C.ROLE_DOCTOR)
            assignment = self._owned_assignment(uow, actor, assignment_id, replay=False)
            bindings = list(
                uow.bindings_for_assignment_document(
                    assignment.assignment_id, document_id
                )
            )
            if not bindings:
                fail("document_not_found")
            if any(
                binding.assignment_id != assignment.assignment_id
                or binding.patient_id != assignment.patient_id
                or binding.document_id != document_id
                for binding in bindings
            ):
                fail("document_not_found")
            for binding in bindings:
                bound_assessment = uow.assessment(binding.assessment_id)
                if (
                    bound_assessment is None
                    or bound_assessment.assignment_id != assignment.assignment_id
                    or bound_assessment.patient_id != assignment.patient_id
                ):
                    fail("document_not_found")
            document = uow.document(document_id)
            if (
                document is None
                or document.document_id != document_id
                or document.patient_id != assignment.patient_id
            ):
                fail("document_not_found")
            if document.declared_media_type not in C.ALLOWED_DOCUMENT_MEDIA_TYPES:
                fail("document_integrity_mismatch")
            if (
                document.byte_size < 0
                or document.byte_size > C.MAX_DOCUMENT_BYTES
                or not is_canonical_sha256(document.content_sha256)
            ):
                fail("document_integrity_mismatch")
            if any(
                not is_canonical_sha256(binding.document_sha256_at_bind)
                or binding.document_sha256_at_bind != document.content_sha256
                for binding in bindings
            ):
                fail("document_integrity_mismatch")
            data = uow.read_document_content(
                document.storage_key, max_bytes=C.MAX_DOCUMENT_BYTES
            )
            if (
                not isinstance(data, bytes)
                or len(data) != document.byte_size
                or len(data) > C.MAX_DOCUMENT_BYTES
                or hashlib.sha256(data).hexdigest() != document.content_sha256
            ):
                fail("document_integrity_mismatch")
            filename = safe_filename(document.original_filename_sanitized)
            return DocumentContent(
                data=data,
                media_type=document.declared_media_type,
                filename=filename,
                headers={
                    "Cache-Control": "no-store",
                    "Pragma": "no-cache",
                    "X-Content-Type-Options": "nosniff",
                    "Content-Security-Policy": "default-src 'none'",
                    "Content-Disposition": f'attachment; filename="{filename}"',
                },
            )

    # ---------------------------------------------------------------- DOC9
    def acknowledge_bound_document(
        self,
        *,
        actor_user_id: str,
        assignment_id: str,
        assessment_id: str,
        document_id: str,
        body: Any,
        idempotency_key: str,
    ) -> dict[str, Any]:
        assignment_id = require_uuid(assignment_id, field="assignment_id")
        assessment_id = require_uuid(assessment_id, field="assessment_id")
        document_id = require_uuid(document_id, field="document_id")
        request = validate_acknowledgement_body(body)
        raw_key = require_idempotency_key(idempotency_key)
        binding_id = request["binding_id"]
        public_fields = {
            "assignment_id": assignment_id,
            "assessment_id": assessment_id,
            "document_id": document_id,
            **request,
        }
        with self._backend.transaction(write=True) as uow:
            actor = self._principal(uow, actor_user_id, C.ROLE_DOCTOR)
            handle = uow.replays.begin(
                actor_user_id=actor.user_id,
                operation="C3_DOC9_ACKNOWLEDGE",
                target_ref=binding_id,
                raw_key=raw_key,
                public_fields=public_fields,
            )
            if handle.is_replay:
                self._reauthorize_ack_replay(
                    uow,
                    actor,
                    assignment_id,
                    assessment_id,
                    document_id,
                    binding_id,
                    request["extraction_id"],
                    request["extraction_version"],
                )
                return dict(handle.replay_body or {})
            self._assert_unused_permanent_key(
                uow, "document_acknowledgement", handle.row_idempotency_hash
            )
            assignment = self._owned_assignment(uow, actor, assignment_id, replay=False)
            self._require_consent(uow, assignment.patient_id)
            assessment = uow.assessment(assessment_id)
            if (
                assessment is None
                or assessment.assessment_id != assessment_id
                or assessment.assignment_id != assignment.assignment_id
                or assessment.patient_id != assignment.patient_id
            ):
                fail("assessment_not_found")
            binding = uow.binding(
                assignment_id=assignment.assignment_id,
                assessment_id=assessment.assessment_id,
                document_id=document_id,
                binding_id=binding_id,
            )
            if (
                binding is None
                or binding.binding_id != binding_id
                or binding.assignment_id != assignment.assignment_id
                or binding.assessment_id != assessment.assessment_id
                or binding.document_id != document_id
                or binding.patient_id != assignment.patient_id
            ):
                fail("document_not_found")
            if (
                request["extraction_id"] != binding.extraction_id
                or request["extraction_version"] != binding.extraction_version
            ):
                fail("extraction_version_conflict")
            if uow.acknowledgement_exists(
                assignment_id=assignment.assignment_id,
                assessment_id=assessment.assessment_id,
                binding_id=binding.binding_id,
            ):
                fail("concurrency_conflict")
            now = self._now_iso()
            acknowledgement = DocumentAcknowledgementRecord(
                acknowledgement_id=str(uuid.uuid4()),
                assignment_id=assignment.assignment_id,
                assessment_id=assessment.assessment_id,
                document_id=document_id,
                binding_id=binding.binding_id,
                extraction_id=binding.extraction_id,
                extraction_version=binding.extraction_version,
                actor_user_id=actor.user_id,
                acknowledged_at=now,
                idempotency_key_hash=handle.row_idempotency_hash,
            )
            event = ExtractionEventRecord(
                event_id=str(uuid.uuid4()),
                document_id=document_id,
                extraction_id=binding.extraction_id,
                extraction_version=binding.extraction_version,
                event_type=C.EVENT_DOCTOR_ACKNOWLEDGED,
                actor_user_id=actor.user_id,
                actor_role=C.ROLE_DOCTOR,
                recorded_at=now,
            )
            # Adapter must write the immutable C3 row and exact C2 event in this
            # same unit of work; any FK/event/audit failure aborts the request.
            uow.insert_acknowledgement_and_event(acknowledgement, event)
            response = {
                "contract_version": C.CONTRACT_VERSION,
                "acknowledgement_id": acknowledgement.acknowledgement_id,
                "assignment_id": assignment.assignment_id,
                "assessment_id": assessment.assessment_id,
                "document_id": document_id,
                "binding_id": binding.binding_id,
                "extraction_id": binding.extraction_id,
                "extraction_version": binding.extraction_version,
                "acknowledged_at": now,
            }
            uow.record_audit(
                event_type=C.AUDIT_DOCUMENT_ACKNOWLEDGED,
                actor_user_id=actor.user_id,
                subject_type="DOCUMENT_BINDING",
                subject_id=binding.binding_id,
                payload={
                    "assignment_id": assignment.assignment_id,
                    "assessment_id": assessment.assessment_id,
                    "document_id": document_id,
                    "binding_id": binding.binding_id,
                    "acknowledgement_id": acknowledgement.acknowledgement_id,
                },
            )
            uow.replays.remember(handle, status_code=200, public_response=response)
            return response

    # ------------------------------------------------------- shared helpers
    def _principal(
        self, uow: C3UnitOfWork, user_id: str, required_role: str
    ) -> Principal:
        principal = uow.principal(user_id)
        if principal is None:
            fail("authentication_required")
        if principal.user_id != user_id:
            fail("internal_error")
        if not principal.session_active or principal.account_status != C.ACCOUNT_ACTIVE:
            fail("invalid_session")
        if principal.password_change_required:
            fail("password_change_required")
        if principal.role == C.ROLE_ADMIN:
            fail("admin_clinical_content_forbidden")
        if principal.role != required_role:
            fail("forbidden")
        if required_role == C.ROLE_DOCTOR and (
            principal.doctor_id is None or not principal.doctor_active
        ):
            fail("role_profile_mismatch")
        if required_role == C.ROLE_PATIENT and principal.patient_id is None:
            fail("role_profile_mismatch")
        return principal

    @staticmethod
    def _doctor_id(actor: Principal) -> str:
        if actor.doctor_id is None:
            fail("role_profile_mismatch")
        return actor.doctor_id

    @staticmethod
    def _patient_id(actor: Principal) -> str:
        if actor.patient_id is None:
            fail("role_profile_mismatch")
        return actor.patient_id

    @staticmethod
    def _doctor_binding(actor: Principal) -> str:
        return f"doctor:{actor.user_id}"

    @staticmethod
    def _patient_binding(actor: Principal) -> str:
        return f"patient:{actor.user_id}"

    def _owned_assignment(
        self,
        uow: C3UnitOfWork,
        actor: Principal,
        assignment_id: str,
        *,
        replay: bool,
    ) -> AssignmentRecord:
        assignment = uow.assignment(assignment_id)
        if (
            assignment is None
            or assignment.assignment_id != assignment_id
            or assignment.doctor_id != actor.doctor_id
        ):
            fail("assignment_not_found")
        if assignment.revoked_at is not None:
            fail("assignment_already_revoked" if replay else "assignment_not_found")
        return assignment

    def _assessment_for_doctor(
        self,
        uow: C3UnitOfWork,
        actor: Principal,
        assessment_id: str,
        *,
        replay: bool,
    ) -> tuple[AssessmentRecord, AssignmentRecord]:
        assessment = uow.assessment(assessment_id)
        if assessment is None or assessment.assessment_id != assessment_id:
            fail("assessment_not_found")
        assignment = uow.assignment(assessment.assignment_id)
        if (
            assignment is None
            or assignment.assignment_id != assessment.assignment_id
            or assignment.doctor_id != actor.doctor_id
            or assignment.patient_id != assessment.patient_id
        ):
            fail("assessment_not_found")
        if assignment.revoked_at is not None:
            fail("assignment_already_revoked" if replay else "assessment_not_found")
        return assessment, assignment

    def _require_consent(self, uow: C3UnitOfWork, patient_id: str) -> None:
        if not uow.active_consent_exists(patient_id):
            fail("consent_required")

    def _eligible_for_review(
        self,
        assessment: AssessmentRecord,
        proof: CurrentResultEvidence | None,
    ) -> bool:
        """Genuine current result in either durable post-completion state.

        ``INFERENCE_SUCCEEDED`` is A1's completion landing state: the review
        CAS owns the schema-admitted ``INFERENCE_SUCCEEDED`` -> ``PENDING_REVIEW``
        transition, so an assessment is reviewable *before* that transition
        exists. ``PENDING_REVIEW`` means the transition already happened. No
        other status is reviewable.
        """
        return (
            assessment.status in C.DURABLE_RESULT_STATUSES
            and assessment.review_state == C.REVIEW_NOT_REVIEWED
            and assessment.review_version == 0
            and assessment.current_review_id is None
            and assessment.current_result_id is not None
            and self._eligible_current_result(assessment, proof)
        )

    @staticmethod
    def _eligible_current_result(
        assessment: AssessmentRecord,
        proof: CurrentResultEvidence | None,
    ) -> bool:
        if (
            assessment.status not in C.DURABLE_RESULT_STATUSES
            or proof is None
            or proof.current_and_verified is not True
            or isinstance(assessment.current_generation, bool)
            or not isinstance(assessment.current_generation, int)
            # The accepted C2 schema admits ``current_generation >= 0`` and the
            # first RL-01 attempt runs at generation 0, so C3 must accept 0.
            # A negative value is structurally impossible and still refuses.
            or assessment.current_generation < 0
            or isinstance(proof.generation, bool)
            or not isinstance(proof.generation, int)
        ):
            return False
        try:
            require_uuid(assessment.assessment_id)
            require_uuid(assessment.current_result_id)
            require_uuid(proof.result_id)
            require_uuid(proof.assessment_id)
            require_uuid(assessment.snapshot_id)
            require_uuid(proof.snapshot_id)
        except C3WorkflowError:
            return False
        return bool(
            proof.result_id == assessment.current_result_id
            and proof.assessment_id == assessment.assessment_id
            and proof.snapshot_id == assessment.snapshot_id
            # The proof's snapshot digest must be a canonical SHA-256. The old
            # comparison here was ``proof.snapshot_sha256 ==
            # assessment.snapshot_sha256``: a column that does not exist, so the
            # line raised NameError whenever the earlier conjuncts passed (it was
            # invisible only because they usually short-circuit first). The digest
            # itself is DERIVED by the persistence adapter from the same persisted
            # snapshot row and reports ``current_and_verified`` only when that
            # binding holds, so the local duty is to reject a malformed digest,
            # not to re-derive an absent attribute.
            and is_canonical_sha256(proof.snapshot_sha256)
            and proof.generation == assessment.current_generation
        )

    def _assert_review_projection(
        self, assessment: AssessmentRecord, review: ReviewRecord | None
    ) -> None:
        if (
            assessment.review_state not in C.REVIEW_STATES
            or isinstance(assessment.review_version, bool)
            or not isinstance(assessment.review_version, int)
        ):
            fail("internal_error")
        if assessment.review_state == C.REVIEW_NOT_REVIEWED:
            if (
                assessment.review_version != 0
                or assessment.current_review_id is not None
                or review is not None
            ):
                fail("internal_error")
            return
        if (
            assessment.review_version != 1
            or assessment.current_review_id is None
            or review is None
            or review.review_id != assessment.current_review_id
            or review.assessment_id != assessment.assessment_id
            or review.assignment_id != assessment.assignment_id
            or review.decision != assessment.review_state
        ):
            fail("internal_error")

    def _verify_snapshot(
        self, assessment: AssessmentRecord, snapshot: SnapshotRecord | None
    ) -> None:
        if (
            snapshot is None
            or not snapshot.verified
            or snapshot.assessment_id != assessment.assessment_id
            or snapshot.snapshot_id != assessment.snapshot_id
            or not is_canonical_sha256(snapshot.snapshot_sha256)
        ):
            fail("internal_error")
        try:
            if canonical_sha256(snapshot.snapshot_json) != snapshot.snapshot_sha256:
                fail("internal_error")
            for key in ("inputs", "units", "missing_reasons", "attached_documents"):
                if key not in snapshot.snapshot_json:
                    fail("internal_error")
        except (TypeError, ValueError, UnicodeError, RecursionError):
            fail("internal_error")

    def _assert_unused_permanent_key(
        self, uow: C3UnitOfWork, entity: str, digest: str
    ) -> None:
        if uow.permanent_key_exists(entity, digest):
            fail("idempotency_key_conflict")

    def _reauthorize_review_replay(
        self, uow: C3UnitOfWork, actor: Principal, assessment_id: str
    ) -> None:
        _assessment, assignment = self._assessment_for_doctor(
            uow, actor, assessment_id, replay=True
        )
        self._require_consent(uow, assignment.patient_id)

    def _reauthorize_follow_up_replay(
        self,
        uow: C3UnitOfWork,
        actor: Principal,
        assessment_id: str,
        review_id: str,
    ) -> None:
        assessment, assignment = self._assessment_for_doctor(
            uow, actor, assessment_id, replay=True
        )
        self._require_consent(uow, assignment.patient_id)
        review = uow.review(review_id)
        if (
            review is None
            or review.assessment_id != assessment.assessment_id
            or review.assignment_id != assignment.assignment_id
            or review.reviewer_user_id != actor.user_id
        ):
            fail("assessment_not_found")

    def _reauthorize_ack_replay(
        self,
        uow: C3UnitOfWork,
        actor: Principal,
        assignment_id: str,
        assessment_id: str,
        document_id: str,
        binding_id: str,
        extraction_id: str | None,
        extraction_version: int | None,
    ) -> None:
        assignment = self._owned_assignment(uow, actor, assignment_id, replay=True)
        self._require_consent(uow, assignment.patient_id)
        assessment = uow.assessment(assessment_id)
        if (
            assessment is None
            or assessment.assessment_id != assessment_id
            or assessment.assignment_id != assignment.assignment_id
            or assessment.patient_id != assignment.patient_id
        ):
            fail("assessment_not_found")
        binding = uow.binding(
            assignment_id=assignment.assignment_id,
            assessment_id=assessment_id,
            document_id=document_id,
            binding_id=binding_id,
        )
        if (
            binding is None
            or binding.binding_id != binding_id
            or binding.assignment_id != assignment.assignment_id
            or binding.assessment_id != assessment.assessment_id
            or binding.document_id != document_id
            or binding.patient_id != assignment.patient_id
        ):
            fail("document_not_found")
        if (
            binding.extraction_id != extraction_id
            or binding.extraction_version != extraction_version
        ):
            fail("extraction_version_conflict")

    def _owned_notification(
        self,
        uow: C3UnitOfWork,
        actor: Principal,
        patient_id: str,
        notification_id: str,
    ) -> NotificationRecord:
        notification = uow.notification(notification_id)
        if (
            notification is None
            or notification.notification_id != notification_id
            or notification.recipient_user_id != actor.user_id
            or notification.patient_id != patient_id
        ):
            fail("not_found")
        self._validate_notification_source(
            notification.notification_type,
            notification.recipient_user_id,
            notification.review_id,
            notification.message_id,
            notification.system_event_key,
        )
        return notification

    @staticmethod
    def _check_notification_version_pair(notification: NotificationRecord) -> None:
        C3WorkflowService._validate_notification_state(
            notification.delivery_state,
            notification.version,
            notification.created_at,
            notification.read_at,
        )

    @staticmethod
    def _validate_notification_state(
        delivery_state: str,
        version: int,
        created_at: str,
        read_at: str | None,
    ) -> None:
        valid_pairs = {
            (C.NOTIFICATION_PENDING, 0),
            (C.NOTIFICATION_DELIVERED, 1),
            (C.NOTIFICATION_READ, 1),
            (C.NOTIFICATION_READ, 2),
        }
        if (
            isinstance(version, bool)
            or not isinstance(version, int)
            or (delivery_state, version) not in valid_pairs
        ):
            fail("internal_error")
        if (delivery_state == C.NOTIFICATION_READ) != (read_at is not None):
            fail("internal_error")
        try:
            created_time = from_iso(created_at)
            read_time = from_iso(read_at) if read_at is not None else None
        except (TypeError, ValueError):
            fail("internal_error")
        if read_time is not None and read_time < created_time:
            fail("internal_error")

    def _publish_local_notification(
        self, uow: C3UnitOfWork, notification: NotificationRecord
    ) -> None:
        self._validate_notification_source(
            notification.notification_type,
            notification.recipient_user_id,
            notification.review_id,
            notification.message_id,
            notification.system_event_key,
        )
        uow.insert_notification(notification)
        delivered = uow.transition_notification(
            notification.notification_id,
            expected_version=0,
            new_state=C.NOTIFICATION_DELIVERED,
            read_at=None,
        )
        if (
            delivered is None
            or delivered.notification_id != notification.notification_id
            or delivered.recipient_user_id != notification.recipient_user_id
            or delivered.patient_id != notification.patient_id
            or delivered.assessment_id != notification.assessment_id
            or delivered.review_id != notification.review_id
            or delivered.message_id != notification.message_id
            or delivered.notification_type != notification.notification_type
            or delivered.system_event_key != notification.system_event_key
            or delivered.created_at != notification.created_at
            or delivered.delivery_state != C.NOTIFICATION_DELIVERED
            or delivered.version != 1
            or delivered.read_at is not None
        ):
            fail("internal_error")

    @staticmethod
    def _patient_user_id(uow: C3UnitOfWork, patient_id: str) -> str:
        # Resolve from the existing profile inside the write transaction; never
        # accept a recipient account ID from a request body.
        user_id = uow.patient_user_id(patient_id)
        recipient = uow.account_principal(user_id) if user_id is not None else None
        if (
            recipient is None
            or recipient.user_id != user_id
            or recipient.role != C.ROLE_PATIENT
            or recipient.account_status != C.ACCOUNT_ACTIVE
            or recipient.patient_id != patient_id
        ):
            fail("internal_error")
        assert user_id is not None
        return user_id

    def _message_projection(self, row: MessageProjection) -> dict[str, Any]:
        if not isinstance(row.body, str) or not 1 <= len(row.body) <= 2000:
            fail("internal_error")
        self._validate_notification_state(
            row.delivery_state,
            row.notification_version,
            row.created_at,
            row.read_at,
        )
        if row.prescription_json is not None:
            # Keep stored content within the closed demo vocabulary on reads too.
            self._validate_stored_prescription(row.prescription_json)
        return {
            "message_id": row.message_id,
            "assessment_id": row.assessment_id,
            "review_id": row.review_id,
            "body": row.body,
            "prescription_json": row.prescription_json,
            "created_at": row.created_at,
            "notification_id": row.notification_id,
            "delivery_state": row.delivery_state,
            "notification_version": row.notification_version,
            "read_at": row.read_at,
        }

    def _notification_projection(self, row: NotificationProjection) -> dict[str, Any]:
        self._validate_notification_source(
            row.notification_type,
            row.recipient_user_id,
            row.review_id,
            row.message_id,
            row.system_event_key,
        )
        notification = NotificationRecord(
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
        self._check_notification_version_pair(notification)
        return {
            "notification_id": row.notification_id,
            "type": row.notification_type,
            "message_id": row.message_id,
            "delivery_state": row.delivery_state,
            "version": row.version,
            "created_at": row.created_at,
            "read_at": row.read_at,
        }

    def _validate_notification_source(
        self,
        notification_type: str,
        recipient_user_id: str,
        review_id: str | None,
        message_id: str | None,
        system_event_key: str | None,
    ) -> None:
        try:
            require_uuid(recipient_user_id, field="recipient_user_id")
            require_uuid(review_id, field="review_id")
            if message_id is not None:
                require_uuid(message_id, field="message_id")
        except C3WorkflowError:
            fail("internal_error")
        if notification_type == C.NOTIFICATION_FOLLOW_UP_AVAILABLE:
            if message_id is None or system_event_key is not None:
                fail("internal_error")
            return
        if (
            notification_type != C.NOTIFICATION_REVIEW_RECORDED
            or message_id is not None
        ):
            fail("internal_error")
        expected_key = self._system_event_key(
            notification_type, recipient_user_id, review_id
        )
        if system_event_key != expected_key:
            fail("internal_error")

    @staticmethod
    def _validate_stored_prescription(value: Mapping[str, Any]) -> None:
        if (
            not isinstance(value, Mapping)
            or set(value) != {"kind", "items"}
            or value.get("kind") != C.EDUCATIONAL_DEMO_KIND
        ):
            fail("internal_error")
        items = value.get("items")
        if (
            not isinstance(items, list)
            or not 1 <= len(items) <= 3
            or any(item not in C.EDUCATIONAL_DEMO_ITEMS for item in items)
            or len(set(items)) != len(items)
        ):
            fail("internal_error")

    def _validate_history_rows(
        self,
        rows: Iterable[HistoryRecord],
        *,
        expected_assignment: str | None,
    ) -> None:
        for row in rows:
            if (
                expected_assignment is not None
                and row.assignment_id != expected_assignment
            ):
                fail("internal_error")
            if row.kind not in C.CURSOR_RANKS or row.kind == "ASSIGNMENT":
                fail("internal_error")
            if not isinstance(row.resource_id, str) or not isinstance(
                row.fields, Mapping
            ):
                fail("internal_error")
            try:
                require_uuid(row.resource_id)
                from_iso(row.event_time)
            except (C3WorkflowError, ValueError, TypeError, OverflowError):
                fail("internal_error")
            identity_fields = {
                "ASSESSMENT": ("assessment_id", "created_at"),
                "REVIEW": ("review_id", "recorded_at"),
                "MESSAGE": ("message_id", "created_at"),
                "NOTIFICATION": ("notification_id", "created_at"),
                "ACKNOWLEDGEMENT": ("acknowledgement_id", "acknowledged_at"),
            }
            if row.kind not in identity_fields:
                fail("internal_error")
            id_field, time_field = identity_fields[row.kind]
            if (
                row.fields.get(id_field) != row.resource_id
                or row.fields.get(time_field) != row.event_time
            ):
                fail("internal_error")

    def _verify_review_history(
        self,
        uow: C3UnitOfWork,
        rows: Iterable[HistoryRecord],
        assessments: Mapping[str, AssessmentRecord],
    ) -> None:
        """Keep H2/H3 review-state items consistent with the authoritative parent."""
        rows = tuple(rows)
        assessment_items = [row for row in rows if row.kind == "ASSESSMENT"]
        if len(assessment_items) != len(assessments) or {
            row.resource_id for row in assessment_items
        } != set(assessments):
            fail("internal_error")
        expected_reviews: dict[str, ReviewRecord] = {}
        for assessment in assessments.values():
            review = uow.review_for_assessment(assessment.assessment_id)
            if review is not None:
                expected_reviews[review.review_id] = review
        review_items = [row for row in rows if row.kind == "REVIEW"]
        if len(review_items) != len(expected_reviews) or {
            row.resource_id for row in review_items
        } != set(expected_reviews):
            fail("internal_error")
        for row in assessment_items:
            assessment = assessments[row.resource_id]
            fields = row.fields
            if (
                fields.get("assessment_id") != assessment.assessment_id
                or fields.get("status") != assessment.status
                or fields.get("review_state") != assessment.review_state
                or fields.get("created_at") != assessment.created_at
                or row.assignment_id != assessment.assignment_id
                or row.patient_id != assessment.patient_id
            ):
                fail("internal_error")

        for row in rows:
            if row.kind != "REVIEW":
                continue
            review = expected_reviews.get(row.resource_id)
            assessment = (
                assessments.get(review.assessment_id) if review is not None else None
            )
            fields = row.fields
            if (
                review is None
                or assessment is None
                or review.review_id != row.resource_id
                or review.assignment_id != row.assignment_id
                or row.patient_id != assessment.patient_id
                or review.assessment_id != assessment.assessment_id
                or fields.get("review_id") != review.review_id
                or fields.get("assessment_id") != assessment.assessment_id
                or fields.get("decision") != review.decision
                or fields.get("recorded_at") != review.recorded_at
                or assessment.current_review_id != review.review_id
            ):
                fail("internal_error")
            self._assert_review_projection(assessment, review)

    @staticmethod
    def _history_rank(kind: str) -> int:
        try:
            return C.CURSOR_RANKS[kind]
        except KeyError:
            fail("internal_error")

    def _history_projection(
        self, row: HistoryRecord, *, include_acknowledgements: bool
    ) -> dict[str, Any]:
        fields = row.fields
        if row.kind == "ASSESSMENT":
            self._require_fields(
                fields, {"assessment_id", "status", "review_state", "created_at"}
            )
            return {
                "kind": "ASSESSMENT",
                "assessment_id": fields["assessment_id"],
                "status": fields["status"],
                "review_state": fields["review_state"],
                "created_at": fields["created_at"],
            }
        if row.kind == "REVIEW":
            self._require_fields(
                fields, {"review_id", "assessment_id", "decision", "recorded_at"}
            )
            return {
                "kind": "REVIEW",
                "review_id": fields["review_id"],
                "assessment_id": fields["assessment_id"],
                "decision": fields["decision"],
                "recorded_at": fields["recorded_at"],
            }
        if row.kind == "MESSAGE":
            required = {
                "message_id",
                "assessment_id",
                "review_id",
                "body",
                "prescription_json",
                "created_at",
                "notification_id",
                "delivery_state",
                "notification_version",
                "read_at",
            }
            self._require_fields(fields, required)
            self._validate_notification_state(
                fields["delivery_state"],
                fields["notification_version"],
                fields["created_at"],
                fields["read_at"],
            )
            if fields["prescription_json"] is not None:
                self._validate_stored_prescription(fields["prescription_json"])
            return {
                "kind": "MESSAGE",
                **{key: fields[key] for key in required},
            }
        if row.kind == "NOTIFICATION":
            required = {
                "notification_id",
                "type",
                "message_id",
                "delivery_state",
                "version",
                "created_at",
                "read_at",
                "review_id",
                "recipient_user_id",
                "system_event_key",
            }
            self._require_fields(fields, required)
            self._validate_notification_source(
                fields["type"],
                fields["recipient_user_id"],
                fields["review_id"],
                fields["message_id"],
                fields["system_event_key"],
            )
            self._validate_notification_state(
                fields["delivery_state"],
                fields["version"],
                fields["created_at"],
                fields["read_at"],
            )
            public_fields = required - {
                "review_id",
                "recipient_user_id",
                "system_event_key",
            }
            return {
                "kind": "NOTIFICATION",
                **{key: fields[key] for key in public_fields},
            }
        if row.kind == "ACKNOWLEDGEMENT" and include_acknowledgements:
            required = {
                "acknowledgement_id",
                "assessment_id",
                "document_id",
                "binding_id",
                "acknowledged_at",
            }
            self._require_fields(fields, required)
            return {
                "kind": "ACKNOWLEDGEMENT",
                **{key: fields[key] for key in required},
            }
        fail("internal_error")

    @staticmethod
    def _require_fields(fields: Mapping[str, Any], required: set[str]) -> None:
        if required - set(fields):
            fail("internal_error")

    def _page(
        self,
        rows: Iterable[Any],
        *,
        limit: int,
        cursor: str | None,
        endpoint: str,
        actor_binding: str,
        filters: Mapping[str, Any],
        event_time: Callable[[Any], str],
        kind_rank: Callable[[Any], int],
        resource_id: Callable[[Any], str],
    ) -> tuple[list[Any], str | None]:
        position: CursorPosition | None = None
        if cursor is not None:
            position = self._cursor_codec.decode(
                cursor,
                endpoint=endpoint,
                actor_binding=actor_binding,
                filters=filters,
            )
        page, next_row = page_rows(
            rows,
            limit=limit,
            cursor=position,
            event_time_of=event_time,
            kind_rank_of=kind_rank,
            resource_id_of=resource_id,
        )
        next_token = None
        if next_row is not None:
            next_token = self._cursor_codec.encode(
                endpoint=endpoint,
                actor_binding=actor_binding,
                filters=filters,
                event_time=event_time(next_row),
                kind_rank=kind_rank(next_row),
                resource_id=resource_id(next_row),
            )
        return page, next_token

    @staticmethod
    def _system_event_key(
        notification_type: str, recipient_user_id: str, source_id: str
    ) -> str:
        seed = f"term1.c3:{notification_type}:{recipient_user_id}:{source_id}"
        return str(uuid.uuid5(uuid.NAMESPACE_URL, seed))

    def _now_iso(self) -> str:
        if isinstance(self._clock, Clock):
            return self._clock.now_iso()
        moment = self._clock()
        if not isinstance(moment, datetime) or moment.tzinfo is None:
            fail("internal_error")
        return to_iso(moment.astimezone(UTC))
