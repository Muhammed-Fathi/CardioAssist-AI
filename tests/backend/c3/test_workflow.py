from __future__ import annotations

import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import pytest

from backend.app.term1_c3_doctor_workflow import constants as C
from backend.app.term1_c3_doctor_workflow.errors import C3WorkflowError
from backend.app.term1_c3_doctor_workflow.pagination import CursorCodec
from backend.app.term1_c3_doctor_workflow.service import C3WorkflowService
from backend.app.term1_c3_doctor_workflow.types import (
    AssignmentRecord,
)

from .fixtures import (
    ASSESSMENT_ID,
    ASSIGNMENT_ID,
    BINDING_ID,
    DOCTOR_ID,
    DOCTOR_USER_ID,
    DOCUMENT_ID,
    EXTRACTION_ID,
    FABRICATED_FIXTURE_LABEL,
    OTHER_DOCTOR_USER_ID,
    OTHER_PATIENT_USER_ID,
    PATIENT_ID,
    PATIENT_USER_ID,
    FixtureBackend,
    MutableClock,
    build_fixture_backend,
    insert_confirmed_binding,
    insert_manual_binding,
)

CURSOR_KEY = b"c3-test-cursor-key-material-at-least-32-bytes"


def service_for(backend: FixtureBackend, clock: MutableClock) -> C3WorkflowService:
    return C3WorkflowService(
        backend=backend,
        cursor_codec=CursorCodec(CURSOR_KEY),
        clock=clock,
    )


def review_body(
    *,
    decision: str = C.REVIEW_ACCEPTED,
    reason_code: str = "REVIEW_COMPLETE",
    rationale: str = "Doctor-authored fabricated fixture review.",
) -> dict:
    return {
        "contract_version": "v1",
        "expected_review_state": C.REVIEW_NOT_REVIEWED,
        "expected_review_version": 0,
        "decision": decision,
        "reason_code": reason_code,
        "rationale": rationale,
    }


def create_review(
    service: C3WorkflowService, *, decision: str = C.REVIEW_ACCEPTED
) -> dict:
    reason = {
        C.REVIEW_ACCEPTED: "REVIEW_COMPLETE",
        C.REVIEW_REJECTED: "OUT_OF_SCOPE",
        C.REVIEW_REASSESSMENT_REQUESTED: "INPUT_CLARIFICATION_REQUESTED",
    }[decision]
    return service.record_review(
        actor_user_id=DOCTOR_USER_ID,
        assessment_id=ASSESSMENT_ID,
        body=review_body(decision=decision, reason_code=reason),
        idempotency_key=f"review-{decision.lower()}",
    )


def follow_up_body(review_id: str, *, prescription: dict | None = None) -> dict:
    return {
        "contract_version": "v1",
        "review_id": review_id,
        "note": "Please use the fabricated report to practice completing the demo fields.",
        "prescription_json": prescription
        if prescription is not None
        else {
            "kind": C.EDUCATIONAL_DEMO_KIND,
            "items": ["PRACTICE_INPUT_COMPLETENESS", "DISCUSS_DEMO_LIMITATIONS"],
        },
    }


def raises_code(code: str, fn) -> C3WorkflowError:
    with pytest.raises(C3WorkflowError) as caught:
        fn()
    assert caught.value.code == code
    return caught.value


def test_d1_and_d2_scope_queue_and_real_result_absence(clock):
    backend = build_fixture_backend(clock, eligible=True)
    backend.state.assignments["40000000-0000-4000-8000-000000000003"] = (
        AssignmentRecord(
            assignment_id="40000000-0000-4000-8000-000000000003",
            doctor_id=DOCTOR_ID,
            patient_id="30000000-0000-4000-8000-000000000003",
            assigned_at="2026-11-29T10:00:00.000000Z",
            revoked_at="2026-11-30T10:00:00.000000Z",
            patient_label="DEMO-SUBJECT-55667788",
        )
    )
    service = service_for(backend, clock)

    patients = service.list_doctor_patients(actor_user_id=DOCTOR_USER_ID)
    assert patients["items"] == [
        {
            "assignment_id": ASSIGNMENT_ID,
            "patient_label": "DEMO-SUBJECT-A1B2C3D4",
            "active": True,
        }
    ]
    assert "patient_id" not in patients["items"][0]
    assert "email" not in str(patients)

    queue = service.list_review_queue(
        actor_user_id=DOCTOR_USER_ID,
        assignment_id=ASSIGNMENT_ID,
    )
    assert queue["items"] == [
        {
            "assessment_id": ASSESSMENT_ID,
            "assignment_id": ASSIGNMENT_ID,
            "status": "PENDING_REVIEW",
            "review_state": "NOT_REVIEWED",
            "review_version": 0,
            "created_at": "2026-12-01T09:00:00.000000Z",
        }
    ]
    assert "result_id" not in str(queue)
    assert "score" not in str(queue)

    safe_backend = build_fixture_backend(clock, eligible=False)
    safe_queue = service_for(safe_backend, clock).list_review_queue(
        actor_user_id=DOCTOR_USER_ID,
        assignment_id=ASSIGNMENT_ID,
    )
    assert safe_queue == {"contract_version": "v1", "items": [], "next_cursor": None}

    # A structurally impossible negative generation is stale; generation 0 is
    # the genuine first attempt generation of the accepted C2 schema.
    stale_backend = build_fixture_backend(clock, eligible=True)
    stale_backend.state.current_results[ASSESSMENT_ID] = replace(
        stale_backend.state.current_results[ASSESSMENT_ID], generation=-1
    )
    stale_queue = service_for(stale_backend, clock).list_review_queue(
        actor_user_id=DOCTOR_USER_ID,
        assignment_id=ASSIGNMENT_ID,
    )
    assert stale_queue["items"] == []


def test_d1_cursor_is_stable_and_actor_bound(clock):
    backend = build_fixture_backend(clock, eligible=False)
    active_second = "40000000-0000-4000-8000-000000000003"
    backend.state.assignments[active_second] = AssignmentRecord(
        assignment_id=active_second,
        doctor_id=DOCTOR_ID,
        patient_id="30000000-0000-4000-8000-000000000003",
        assigned_at="2026-11-30T09:00:00.000000Z",
        revoked_at=None,
        patient_label="DEMO-SUBJECT-55667788",
    )
    service = service_for(backend, clock)
    first = service.list_doctor_patients(actor_user_id=DOCTOR_USER_ID, limit="1")
    assert len(first["items"]) == 1
    assert first["next_cursor"]
    second = service.list_doctor_patients(
        actor_user_id=DOCTOR_USER_ID, limit="1", cursor=first["next_cursor"]
    )
    assert len(second["items"]) == 1
    assert second["next_cursor"] is None
    assert first["items"][0]["assignment_id"] != second["items"][0]["assignment_id"]
    raises_code(
        "malformed_request",
        lambda: service.list_doctor_patients(
            actor_user_id=OTHER_DOCTOR_USER_ID,
            limit="1",
            cursor=first["next_cursor"],
        ),
    )


def test_assigned_doctor_detail_verifies_snapshot_and_redacts_restricted_fields(clock):
    backend = build_fixture_backend(clock, eligible=True)
    service = service_for(backend, clock)
    detail = service.get_doctor_assessment(
        actor_user_id=DOCTOR_USER_ID, assessment_id=ASSESSMENT_ID
    )
    assert detail["review_state"] == "NOT_REVIEWED"
    assert detail["review_version"] == 0
    assert detail["research_output"] is None
    assert detail["inputs"] == {"synthetic_field": 1}
    assert "rationale" not in detail
    assert "result_id" not in detail
    assert "model_id" not in detail

    raises_code(
        "assessment_not_found",
        lambda: service.get_doctor_assessment(
            actor_user_id=OTHER_DOCTOR_USER_ID, assessment_id=ASSESSMENT_ID
        ),
    )
    backend.state.assignments[ASSIGNMENT_ID] = replace(
        backend.state.assignments[ASSIGNMENT_ID],
        revoked_at="2026-12-01T09:30:00.000000Z",
    )
    raises_code(
        "assessment_not_found",
        lambda: service.get_doctor_assessment(
            actor_user_id=DOCTOR_USER_ID, assessment_id=ASSESSMENT_ID
        ),
    )


def test_detail_fails_closed_when_snapshot_identity_or_digest_is_wrong(clock):
    backend = build_fixture_backend(clock, eligible=True)
    snapshot = backend.state.snapshots[next(iter(backend.state.snapshots))]
    backend.state.snapshots[snapshot.snapshot_id] = replace(
        snapshot, snapshot_json={**snapshot.snapshot_json, "inputs": {"private": 5}}
    )
    service = service_for(backend, clock)
    raises_code(
        "internal_error",
        lambda: service.get_doctor_assessment(
            actor_user_id=DOCTOR_USER_ID, assessment_id=ASSESSMENT_ID
        ),
    )


def test_review_state_projection_fails_closed_when_parent_and_review_disagree(clock):
    backend = build_fixture_backend(clock, eligible=True)
    service = service_for(backend, clock)
    create_review(service)
    backend.state.assessments[ASSESSMENT_ID] = replace(
        backend.state.assessments[ASSESSMENT_ID],
        review_state=C.REVIEW_NOT_REVIEWED,
        review_version=0,
        current_review_id=None,
    )
    raises_code(
        "internal_error",
        lambda: service.get_doctor_assessment(
            actor_user_id=DOCTOR_USER_ID, assessment_id=ASSESSMENT_ID
        ),
    )
    raises_code(
        "internal_error",
        lambda: service.patient_history(actor_user_id=PATIENT_USER_ID),
    )


def test_d3_review_updates_authoritative_projection_atomically_and_replays_live(clock):
    backend = build_fixture_backend(clock, eligible=True)
    service = service_for(backend, clock)
    body = review_body()
    result = service.record_review(
        actor_user_id=DOCTOR_USER_ID,
        assessment_id=ASSESSMENT_ID,
        body=body,
        idempotency_key="review-key-001",
    )
    assert result["effective_state"] == C.REVIEW_ACCEPTED
    assert result["review_version"] == 1
    assessment = backend.state.assessments[ASSESSMENT_ID]
    assert (assessment.review_state, assessment.review_version) == (
        C.REVIEW_ACCEPTED,
        1,
    )
    assert assessment.current_review_id == result["review_id"]
    assert len(backend.state.reviews) == 1
    assert len(backend.state.notifications) == 1
    notification = next(iter(backend.state.notifications.values()))
    assert notification.delivery_state == C.NOTIFICATION_DELIVERED
    assert notification.version == 1
    assert notification.system_event_key == str(
        uuid.uuid5(
            uuid.NAMESPACE_URL,
            f"term1.c3:{C.NOTIFICATION_REVIEW_RECORDED}:{PATIENT_USER_ID}:{result['review_id']}",
        )
    )
    assert notification.message_id is None
    assert len(backend.state.audit_events) == 1
    assert "rationale" not in backend.state.audit_events[0]["payload"]
    assert body["rationale"] not in str(backend.state.audit_events)

    replay = service.record_review(
        actor_user_id=DOCTOR_USER_ID,
        assessment_id=ASSESSMENT_ID,
        body=body,
        idempotency_key="review-key-001",
    )
    assert replay["idempotent_replay"] is True
    assert replay["review_id"] == result["review_id"]
    assert len(backend.state.reviews) == 1
    assert len(backend.state.notifications) == 1
    assert len(backend.state.audit_events) == 1

    changed = review_body(rationale="changed request")
    raises_code(
        "idempotency_key_conflict",
        lambda: service.record_review(
            actor_user_id=DOCTOR_USER_ID,
            assessment_id=ASSESSMENT_ID,
            body=changed,
            idempotency_key="review-key-001",
        ),
    )

    backend.state.assignments[ASSIGNMENT_ID] = replace(
        backend.state.assignments[ASSIGNMENT_ID],
        revoked_at="2026-12-01T10:00:01.000000Z",
    )
    raises_code(
        "assignment_already_revoked",
        lambda: service.record_review(
            actor_user_id=DOCTOR_USER_ID,
            assessment_id=ASSESSMENT_ID,
            body=body,
            idempotency_key="review-key-001",
        ),
    )


def test_d3_requires_active_consent_and_current_fabricated_test_proof(clock):
    backend = build_fixture_backend(clock, eligible=False)
    service = service_for(backend, clock)
    body = review_body()
    raises_code(
        "review_transition_conflict",
        lambda: service.record_review(
            actor_user_id=DOCTOR_USER_ID,
            assessment_id=ASSESSMENT_ID,
            body=body,
            idempotency_key="no-result-key",
        ),
    )
    assert not backend.state.reviews
    assert not backend.state.notifications
    assert not backend.state.audit_events

    backend = build_fixture_backend(clock, eligible=True)
    backend.state.active_consents.remove(PATIENT_ID)
    service = service_for(backend, clock)
    raises_code(
        "consent_required",
        lambda: service.record_review(
            actor_user_id=DOCTOR_USER_ID,
            assessment_id=ASSESSMENT_ID,
            body=body,
            idempotency_key="no-consent-key",
        ),
    )
    assert not backend.state.reviews
    assert FABRICATED_FIXTURE_LABEL.startswith("FABRICATED TEST FIXTURE")


def test_d3_audit_failure_rolls_back_review_notification_and_replay(clock):
    backend = build_fixture_backend(clock, eligible=True)
    backend.state.fail_on_audit = True
    service = service_for(backend, clock)
    with pytest.raises(RuntimeError, match="fabricated injected audit"):
        service.record_review(
            actor_user_id=DOCTOR_USER_ID,
            assessment_id=ASSESSMENT_ID,
            body=review_body(),
            idempotency_key="rollback-key",
        )
    assert (
        backend.state.assessments[ASSESSMENT_ID].review_state == C.REVIEW_NOT_REVIEWED
    )
    assert not backend.state.reviews
    assert not backend.state.notifications
    assert not backend.state.audit_events
    assert not backend.state.replay_entries


def test_d3_same_expected_pair_race_has_one_winner(clock):
    backend = build_fixture_backend(clock, eligible=True)
    service = service_for(backend, clock)

    def run(index: int):
        try:
            return service.record_review(
                actor_user_id=DOCTOR_USER_ID,
                assessment_id=ASSESSMENT_ID,
                body=review_body(),
                idempotency_key=f"race-{index}",
            )
        except C3WorkflowError as error:
            return error.code

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(run, (1, 2)))
    assert sum(isinstance(value, dict) for value in outcomes) == 1
    assert outcomes.count("review_conflict") == 1
    assert len(backend.state.reviews) == 1
    assert len(backend.state.notifications) == 1
    assert len(backend.state.audit_events) == 1


def test_d3_permanent_row_key_blocks_same_key_after_replay_ttl(clock):
    backend = build_fixture_backend(clock, eligible=True)
    service = service_for(backend, clock)
    body = review_body()
    service.record_review(
        actor_user_id=DOCTOR_USER_ID,
        assessment_id=ASSESSMENT_ID,
        body=body,
        idempotency_key="permanent-key",
    )
    clock.advance(hours=25)
    raises_code(
        "idempotency_key_conflict",
        lambda: service.record_review(
            actor_user_id=DOCTOR_USER_ID,
            assessment_id=ASSESSMENT_ID,
            body=body,
            idempotency_key="permanent-key",
        ),
    )
    assert len(backend.state.reviews) == 1
    assert len(backend.state.notifications) == 1


def test_d4_closed_educational_follow_up_and_single_message_notification(clock):
    backend = build_fixture_backend(clock, eligible=True)
    service = service_for(backend, clock)
    review = create_review(service)
    payload = follow_up_body(review["review_id"])
    created = service.create_follow_up(
        actor_user_id=DOCTOR_USER_ID,
        assessment_id=ASSESSMENT_ID,
        body=payload,
        idempotency_key="follow-up-key-001",
    )
    assert created["review_id"] == review["review_id"]
    assert len(backend.state.follow_ups) == 1
    assert len(backend.state.notifications) == 2
    follow_up = next(iter(backend.state.follow_ups.values()))
    assert follow_up.author_user_id == DOCTOR_USER_ID
    assert follow_up.prescription_json == payload["prescription_json"]
    notice = backend.state.notifications[created["notification_id"]]
    assert notice.notification_type == C.NOTIFICATION_FOLLOW_UP_AVAILABLE
    assert notice.message_id == created["message_id"]
    assert notice.delivery_state == C.NOTIFICATION_DELIVERED
    assert notice.version == 1
    assert "dosage" not in str(follow_up.prescription_json).lower()

    replay = service.create_follow_up(
        actor_user_id=DOCTOR_USER_ID,
        assessment_id=ASSESSMENT_ID,
        body=payload,
        idempotency_key="follow-up-key-001",
    )
    assert replay["idempotent_replay"] is True
    assert replay["message_id"] == created["message_id"]

    raises_code(
        "concurrency_conflict",
        lambda: service.create_follow_up(
            actor_user_id=DOCTOR_USER_ID,
            assessment_id=ASSESSMENT_ID,
            body=payload,
            idempotency_key="different-follow-up-key",
        ),
    )


def test_reassessment_requested_has_accurate_state_and_allows_bounded_follow_up(clock):
    backend = build_fixture_backend(clock, eligible=True)
    service = service_for(backend, clock)
    review = create_review(service, decision=C.REVIEW_REASSESSMENT_REQUESTED)
    assessment = backend.state.assessments[ASSESSMENT_ID]
    assert assessment.review_state == C.REVIEW_REASSESSMENT_REQUESTED
    assert assessment.review_version == 1
    detail = service.get_doctor_assessment(
        actor_user_id=DOCTOR_USER_ID, assessment_id=ASSESSMENT_ID
    )
    assert detail["review_state"] == C.REVIEW_REASSESSMENT_REQUESTED
    follow_up = service.create_follow_up(
        actor_user_id=DOCTOR_USER_ID,
        assessment_id=ASSESSMENT_ID,
        body=follow_up_body(review["review_id"]),
        idempotency_key="reassessment-follow-up",
    )
    assert follow_up["review_id"] == review["review_id"]
    assert len(backend.state.follow_ups) == 1


def test_d4_rejects_rejected_review_missing_current_result_and_non_demo_content(clock):
    backend = build_fixture_backend(clock, eligible=True)
    service = service_for(backend, clock)
    rejected = create_review(service, decision=C.REVIEW_REJECTED)
    raises_code(
        "review_transition_conflict",
        lambda: service.create_follow_up(
            actor_user_id=DOCTOR_USER_ID,
            assessment_id=ASSESSMENT_ID,
            body=follow_up_body(rejected["review_id"]),
            idempotency_key="reject-follow-up",
        ),
    )

    backend = build_fixture_backend(clock, eligible=True)
    service = service_for(backend, clock)
    accepted = create_review(service)
    del backend.state.current_results[ASSESSMENT_ID]
    raises_code(
        "review_transition_conflict",
        lambda: service.create_follow_up(
            actor_user_id=DOCTOR_USER_ID,
            assessment_id=ASSESSMENT_ID,
            body=follow_up_body(accepted["review_id"]),
            idempotency_key="missing-proof-follow-up",
        ),
    )
    bad = follow_up_body(
        accepted["review_id"],
        prescription={"kind": "PRESCRIPTION", "items": ["take medication twice daily"]},
    )
    raises_code(
        "validation_failed",
        lambda: service.create_follow_up(
            actor_user_id=DOCTOR_USER_ID,
            assessment_id=ASSESSMENT_ID,
            body=bad,
            idempotency_key="bad-prescription",
        ),
    )


def test_d4_atomic_rollback_and_race(clock):
    backend = build_fixture_backend(clock, eligible=True)
    service = service_for(backend, clock)
    review = create_review(service)
    backend.state.fail_on_audit = True
    with pytest.raises(RuntimeError, match="fabricated injected audit"):
        service.create_follow_up(
            actor_user_id=DOCTOR_USER_ID,
            assessment_id=ASSESSMENT_ID,
            body=follow_up_body(review["review_id"]),
            idempotency_key="follow-up-rollback",
        )
    assert not backend.state.follow_ups
    assert len(backend.state.notifications) == 1  # the earlier D3 system notice only
    assert len(backend.state.audit_events) == 1

    backend.state.fail_on_audit = False
    body = follow_up_body(review["review_id"])

    def run(index: int):
        try:
            return service.create_follow_up(
                actor_user_id=DOCTOR_USER_ID,
                assessment_id=ASSESSMENT_ID,
                body=body,
                idempotency_key=f"follow-up-race-{index}",
            )
        except C3WorkflowError as error:
            return error.code

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(run, (1, 2)))
    assert sum(isinstance(value, dict) for value in outcomes) == 1
    assert outcomes.count("concurrency_conflict") == 1
    assert len(backend.state.follow_ups) == 1
    assert len(backend.state.notifications) == 2


def test_patient_inbox_read_cas_monotonicity_and_self_scope(clock):
    backend = build_fixture_backend(clock, eligible=True)
    service = service_for(backend, clock)
    review = create_review(service)
    follow_up = service.create_follow_up(
        actor_user_id=DOCTOR_USER_ID,
        assessment_id=ASSESSMENT_ID,
        body=follow_up_body(review["review_id"]),
        idempotency_key="inbox-follow-up",
    )
    # Patient inbox/history remains self-owned without active assignment/consent.
    backend.state.active_consents.discard(PATIENT_ID)
    backend.state.assignments[ASSIGNMENT_ID] = replace(
        backend.state.assignments[ASSIGNMENT_ID],
        revoked_at="2026-12-01T10:10:00.000000Z",
    )
    messages = service.list_my_messages(actor_user_id=PATIENT_USER_ID)
    notifications = service.list_my_notifications(actor_user_id=PATIENT_USER_ID)
    assert len(messages["items"]) == 1
    assert messages["items"][0]["message_id"] == follow_up["message_id"]
    assert len(notifications["items"]) == 2
    assert "system_event_key" not in str(notifications)
    assert service.list_my_messages(actor_user_id=OTHER_PATIENT_USER_ID)["items"] == []

    notification_id = follow_up["notification_id"]
    original_notification = backend.state.notifications[notification_id]
    backend.state.notifications[notification_id] = replace(
        original_notification,
        delivery_state=C.NOTIFICATION_READ,
        version=2,
        read_at="2026-12-01T09:59:59.000000Z",
    )
    raises_code(
        "internal_error",
        lambda: service.list_my_notifications(actor_user_id=PATIENT_USER_ID),
    )
    backend.state.notifications[notification_id] = original_notification
    first = service.mark_notification_read(
        actor_user_id=PATIENT_USER_ID,
        notification_id=notification_id,
        body={"contract_version": "v1", "expected_version": 1},
        idempotency_key="mark-read-key",
    )
    assert first["delivery_state"] == C.NOTIFICATION_READ
    assert first["version"] == 2
    original_read_at = first["read_at"]

    replay = service.mark_notification_read(
        actor_user_id=PATIENT_USER_ID,
        notification_id=notification_id,
        body={"contract_version": "v1", "expected_version": 1},
        idempotency_key="mark-read-key",
    )
    assert replay["idempotent_replay"] is True
    assert replay["read_at"] == original_read_at

    repeated = service.mark_notification_read(
        actor_user_id=PATIENT_USER_ID,
        notification_id=notification_id,
        body={"contract_version": "v1", "expected_version": 2},
        idempotency_key="mark-read-new-key",
    )
    assert repeated["version"] == 2
    assert repeated["read_at"] == original_read_at
    raises_code(
        "version_conflict",
        lambda: service.mark_notification_read(
            actor_user_id=PATIENT_USER_ID,
            notification_id=notification_id,
            body={"contract_version": "v1", "expected_version": 1},
            idempotency_key="stale-read-key",
        ),
    )
    raises_code(
        "not_found",
        lambda: service.mark_notification_read(
            actor_user_id=OTHER_PATIENT_USER_ID,
            notification_id=notification_id,
            body={"contract_version": "v1", "expected_version": 1},
            idempotency_key="other-patient-key",
        ),
    )


def test_patient_and_assignment_history_are_redacted_and_scoped(clock):
    backend = build_fixture_backend(clock, eligible=True)
    insert_confirmed_binding(backend)
    service = service_for(backend, clock)
    review = create_review(service)
    service.create_follow_up(
        actor_user_id=DOCTOR_USER_ID,
        assessment_id=ASSESSMENT_ID,
        body=follow_up_body(review["review_id"]),
        idempotency_key="history-follow-up",
    )
    service.acknowledge_bound_document(
        actor_user_id=DOCTOR_USER_ID,
        assignment_id=ASSIGNMENT_ID,
        assessment_id=ASSESSMENT_ID,
        document_id=DOCUMENT_ID,
        body={
            "contract_version": "v1",
            "binding_id": BINDING_ID,
            "extraction_id": EXTRACTION_ID,
            "extraction_version": 1,
        },
        idempotency_key="history-ack",
    )

    patient_items = service.patient_history(actor_user_id=PATIENT_USER_ID)["items"]
    kinds = {item["kind"] for item in patient_items}
    assert {"ASSESSMENT", "REVIEW", "MESSAGE", "NOTIFICATION"}.issubset(kinds)
    assert "ACKNOWLEDGEMENT" not in kinds
    assert "rationale" not in str(patient_items)
    assert "private_diagnostic" not in str(patient_items)
    assert "system_event_key" not in str(patient_items)
    assert "score" not in str(patient_items)

    doctor_items = service.doctor_assignment_history(
        actor_user_id=DOCTOR_USER_ID, assignment_id=ASSIGNMENT_ID
    )["items"]
    assert "ACKNOWLEDGEMENT" in {item["kind"] for item in doctor_items}
    assert "rationale" not in str(doctor_items)
    assert all("patient_id" not in item for item in doctor_items)

    # Patient self-history survives assignment revocation; doctor history does not.
    backend.state.assignments[ASSIGNMENT_ID] = replace(
        backend.state.assignments[ASSIGNMENT_ID],
        revoked_at="2026-12-01T10:20:00.000000Z",
    )
    assert service.patient_history(actor_user_id=PATIENT_USER_ID)["items"]
    raises_code(
        "assignment_not_found",
        lambda: service.doctor_assignment_history(
            actor_user_id=DOCTOR_USER_ID, assignment_id=ASSIGNMENT_ID
        ),
    )
    raises_code(
        "assignment_not_found",
        lambda: service.doctor_assignment_history(
            actor_user_id=OTHER_DOCTOR_USER_ID, assignment_id=ASSIGNMENT_ID
        ),
    )


def test_doc8_returns_only_bound_verified_bytes_and_fails_before_response(clock):
    backend = build_fixture_backend(clock, eligible=True)
    insert_confirmed_binding(backend)
    service = service_for(backend, clock)
    content = service.get_original_document(
        actor_user_id=DOCTOR_USER_ID,
        assignment_id=ASSIGNMENT_ID,
        document_id=DOCUMENT_ID,
    )
    assert (
        content.data == backend.state.document_bytes["test-only/fabricated-report.pdf"]
    )
    assert content.media_type == "application/pdf"
    assert content.headers["Cache-Control"] == "no-store"
    assert content.headers["X-Content-Type-Options"] == "nosniff"
    assert "fabricated-report.pdf" in content.headers["Content-Disposition"]

    raises_code(
        "assignment_not_found",
        lambda: service.get_original_document(
            actor_user_id=OTHER_DOCTOR_USER_ID,
            assignment_id=ASSIGNMENT_ID,
            document_id=DOCUMENT_ID,
        ),
    )
    raises_code(
        "document_not_found",
        lambda: service.get_original_document(
            actor_user_id=DOCTOR_USER_ID,
            assignment_id=ASSIGNMENT_ID,
            document_id="80000000-0000-4000-8000-000000000099",
        ),
    )

    backend.state.document_bytes["test-only/fabricated-report.pdf"] += b"tampered"
    raises_code(
        "document_integrity_mismatch",
        lambda: service.get_original_document(
            actor_user_id=DOCTOR_USER_ID,
            assignment_id=ASSIGNMENT_ID,
            document_id=DOCUMENT_ID,
        ),
    )


def test_doc8_storage_read_is_bounded_before_content_is_returned(clock):
    backend = build_fixture_backend(clock, eligible=True)
    insert_manual_binding(backend)
    storage_key = "test-only/fabricated-report.pdf"
    backend.state.document_bytes[storage_key] = b"x" * (C.MAX_DOCUMENT_BYTES + 1)
    service = service_for(backend, clock)
    raises_code(
        "document_integrity_mismatch",
        lambda: service.get_original_document(
            actor_user_id=DOCTOR_USER_ID,
            assignment_id=ASSIGNMENT_ID,
            document_id=DOCUMENT_ID,
        ),
    )


def test_doc8_rejects_any_binding_digest_mismatch(clock):
    backend = build_fixture_backend(clock, eligible=True)
    insert_confirmed_binding(backend)
    second_binding = "90000000-0000-4000-8000-000000000003"
    backend.state.bindings[second_binding] = replace(
        backend.state.bindings[BINDING_ID],
        binding_id=second_binding,
        document_sha256_at_bind="f" * 64,
    )
    service = service_for(backend, clock)
    raises_code(
        "document_integrity_mismatch",
        lambda: service.get_original_document(
            actor_user_id=DOCTOR_USER_ID,
            assignment_id=ASSIGNMENT_ID,
            document_id=DOCUMENT_ID,
        ),
    )


def test_doc9_acknowledgement_binds_exact_manual_or_extraction_pair(clock):
    backend = build_fixture_backend(clock, eligible=True)
    insert_manual_binding(backend)
    service = service_for(backend, clock)
    response = service.acknowledge_bound_document(
        actor_user_id=DOCTOR_USER_ID,
        assignment_id=ASSIGNMENT_ID,
        assessment_id=ASSESSMENT_ID,
        document_id=DOCUMENT_ID,
        body={
            "contract_version": "v1",
            "binding_id": BINDING_ID,
            "extraction_id": None,
            "extraction_version": None,
        },
        idempotency_key="manual-doc-ack",
    )
    assert response["extraction_id"] is None
    assert response["extraction_version"] is None
    assert len(backend.state.acknowledgements) == 1
    event = next(iter(backend.state.extraction_events.values()))
    ack = next(iter(backend.state.acknowledgements.values()))
    assert event.event_type == C.EVENT_DOCTOR_ACKNOWLEDGED
    assert event.actor_role == C.ROLE_DOCTOR
    assert event.actor_user_id == ack.actor_user_id == DOCTOR_USER_ID
    assert event.document_id == ack.document_id == DOCUMENT_ID
    assert event.extraction_id is None and event.extraction_version is None

    replay = service.acknowledge_bound_document(
        actor_user_id=DOCTOR_USER_ID,
        assignment_id=ASSIGNMENT_ID,
        assessment_id=ASSESSMENT_ID,
        document_id=DOCUMENT_ID,
        body={
            "contract_version": "v1",
            "binding_id": BINDING_ID,
            "extraction_id": None,
            "extraction_version": None,
        },
        idempotency_key="manual-doc-ack",
    )
    assert replay["idempotent_replay"] is True
    assert len(backend.state.acknowledgements) == 1
    raises_code(
        "concurrency_conflict",
        lambda: service.acknowledge_bound_document(
            actor_user_id=DOCTOR_USER_ID,
            assignment_id=ASSIGNMENT_ID,
            assessment_id=ASSESSMENT_ID,
            document_id=DOCUMENT_ID,
            body={
                "contract_version": "v1",
                "binding_id": BINDING_ID,
                "extraction_id": None,
                "extraction_version": None,
            },
            idempotency_key="different-doc-ack",
        ),
    )


def test_doc9_rejects_pair_mismatch_and_reauthorizes_replay(clock):
    backend = build_fixture_backend(clock, eligible=True)
    insert_confirmed_binding(backend)
    service = service_for(backend, clock)
    body = {
        "contract_version": "v1",
        "binding_id": BINDING_ID,
        "extraction_id": EXTRACTION_ID,
        "extraction_version": 2,
    }
    raises_code(
        "extraction_version_conflict",
        lambda: service.acknowledge_bound_document(
            actor_user_id=DOCTOR_USER_ID,
            assignment_id=ASSIGNMENT_ID,
            assessment_id=ASSESSMENT_ID,
            document_id=DOCUMENT_ID,
            body=body,
            idempotency_key="wrong-extraction-pair",
        ),
    )
    assert not backend.state.acknowledgements

    correct = {**body, "extraction_version": 1}
    service.acknowledge_bound_document(
        actor_user_id=DOCTOR_USER_ID,
        assignment_id=ASSIGNMENT_ID,
        assessment_id=ASSESSMENT_ID,
        document_id=DOCUMENT_ID,
        body=correct,
        idempotency_key="replay-doc-ack",
    )
    backend.state.assignments[ASSIGNMENT_ID] = replace(
        backend.state.assignments[ASSIGNMENT_ID],
        revoked_at="2026-12-01T10:30:00.000000Z",
    )
    raises_code(
        "assignment_already_revoked",
        lambda: service.acknowledge_bound_document(
            actor_user_id=DOCTOR_USER_ID,
            assignment_id=ASSIGNMENT_ID,
            assessment_id=ASSESSMENT_ID,
            document_id=DOCUMENT_ID,
            body=correct,
            idempotency_key="replay-doc-ack",
        ),
    )


def test_doc9_event_acknowledgement_audit_and_replay_roll_back_together(clock):
    backend = build_fixture_backend(clock, eligible=True)
    insert_manual_binding(backend)
    backend.state.fail_on_audit = True
    service = service_for(backend, clock)
    with pytest.raises(RuntimeError, match="fabricated injected audit"):
        service.acknowledge_bound_document(
            actor_user_id=DOCTOR_USER_ID,
            assignment_id=ASSIGNMENT_ID,
            assessment_id=ASSESSMENT_ID,
            document_id=DOCUMENT_ID,
            body={
                "contract_version": "v1",
                "binding_id": BINDING_ID,
                "extraction_id": None,
                "extraction_version": None,
            },
            idempotency_key="doc9-rollback-key",
        )
    assert not backend.state.acknowledgements
    assert not backend.state.extraction_events
    assert not backend.state.audit_events
    assert not backend.state.replay_entries


def test_request_validation_rejects_doc9_note_and_nonclosed_prescription(clock):
    backend = build_fixture_backend(clock, eligible=True)
    insert_manual_binding(backend)
    service = service_for(backend, clock)
    with_note = {
        "contract_version": "v1",
        "binding_id": BINDING_ID,
        "extraction_id": None,
        "extraction_version": None,
        "note": "not approved",
    }
    raises_code(
        "malformed_request",
        lambda: service.acknowledge_bound_document(
            actor_user_id=DOCTOR_USER_ID,
            assignment_id=ASSIGNMENT_ID,
            assessment_id=ASSESSMENT_ID,
            document_id=DOCUMENT_ID,
            body=with_note,
            idempotency_key="doc9-extra-note",
        ),
    )
    assert not backend.state.acknowledgements
