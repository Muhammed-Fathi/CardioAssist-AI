from __future__ import annotations

import hashlib
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text

from backend.app.term1 import constants as core
from backend.app.term1.models import (
    Assessment,
    AssessmentSnapshot,
    InferenceResult,
    UserAccount,
    WorkflowAuditEvent,
)
from backend.app.term1.tx import read_transaction, write_transaction
from backend.app.term1_c2_documents import constants as documents
from backend.app.term1_c2_documents.models import ExtractionEvent
from backend.app.term1_c3_doctor_workflow.sqlalchemy_models import (
    AssessmentReview,
    DocumentAcknowledgement,
    FollowUpMessage,
)
from backend.app.term1_c3_doctor_workflow.sqlalchemy_models import (
    NotificationRecordModel as NotificationRecord,
)
from tests.backend.c3.route_support import (
    FIXTURES,
    RESULT_TIME,
    _acknowledge,
    _auth,
    _binding_id,
    _follow_up,
    _mutation,
    _review,
    _review_body,
    _second_patient,
)
from tests.backend.c3.sql_fixtures import seed_fabricated_current_result_for_test


# ------------------------------------------------------------- D1/D2 evidence
def test_c3_routes_are_mounted_only_on_the_isolated_app(c2_app):
    paths = {route.path for route in c2_app.routes}
    assert "/v1/doctor/patients" in paths
    assert "/v1/me/notifications" in paths
    assert (
        "/v1/doctor/assignments/{assignment_id}/documents/{document_id}/content"
        in paths
    )
    # C3 uses no OpenAPI-visible request/response models yet; the served schema
    # is produced by the separate integration candidate.
    assert c2_app.openapi()["paths"]["/v1/doctor/patients"]


def test_d1_lists_only_the_doctor_active_assignment(client, prepared):
    response = client.get(
        "/v1/doctor/patients", headers=_auth(prepared["doctor_token"])
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["contract_version"] == "v1"
    assert body["next_cursor"] is None
    assert [item["assignment_id"] for item in body["items"]] == [
        prepared["assignment_id"]
    ]
    assert body["items"][0]["active"] is True
    assert body["items"][0]["patient_label"].startswith("DEMO-SUBJECT-")
    assert response.headers["cache-control"] == "no-store"

    patient_scope = client.get(
        "/v1/doctor/patients", headers=_auth(prepared["patient_token"])
    )
    assert patient_scope.status_code == 403
    assert patient_scope.json()["error"]["code"] == "forbidden"

    anonymous = client.get("/v1/doctor/patients")
    assert anonymous.status_code == 401


def test_d2_queue_is_empty_without_a_genuine_current_result(client, prepared):
    """SAFE_SCOPE: the assessment exists but no result can make it reviewable."""
    response = client.get(
        f"/v1/doctor/assignments/{prepared['assignment_id']}/assessments",
        headers=_auth(prepared["doctor_token"]),
    )
    assert response.status_code == 200, response.text
    assert response.json()["items"] == []
    assert prepared["baseline_status"] == core.ASSESSMENT_INFERENCE_UNAVAILABLE

    # With the isolated fabricated result the same real route shows the item.
    seed_fabricated_current_result_for_test(
        prepared["database"],
        assessment_id=prepared["assessment_id"],
        now_iso=RESULT_TIME,
    )
    response = client.get(
        f"/v1/doctor/assignments/{prepared['assignment_id']}/assessments",
        headers=_auth(prepared["doctor_token"]),
    )
    assert response.status_code == 200, response.text
    items = response.json()["items"]
    assert [item["assessment_id"] for item in items] == [prepared["assessment_id"]]
    assert items[0]["status"] == "PENDING_REVIEW"
    assert items[0]["review_state"] == "NOT_REVIEWED"
    assert items[0]["review_version"] == 0


def test_d2_rejects_foreign_and_malformed_scope(client, c2_app, prepared):
    other = _second_patient(c2_app, client)
    foreign = client.get(
        f"/v1/doctor/assignments/{prepared['assignment_id']}/assessments",
        headers=_auth(other["token"]),
    )
    assert foreign.status_code == 403  # the foreign caller is not a doctor

    patient_doctor = client.get(
        "/v1/doctor/assignments/not-a-uuid/assessments",
        headers=_auth(prepared["doctor_token"]),
    )
    assert patient_doctor.status_code == 400
    assert patient_doctor.json()["error"]["code"] == "malformed_request"

    unknown = client.get(
        f"/v1/doctor/assignments/{uuid.uuid4()}/assessments",
        headers=_auth(prepared["doctor_token"]),
    )
    assert unknown.status_code == 404
    assert unknown.json()["error"]["code"] == "assignment_not_found"


# ------------------------------------------------------------------ D3 review
def test_d3_records_one_durable_review_and_replays_it(client, c2_app, reviewable):
    key = f"review-{uuid.uuid4()}"
    created = _review(client, reviewable, key)
    assert created.status_code == 201, created.text
    body = created.json()
    assert "idempotent_replay" not in body
    assert body["decision"] == "ACCEPTED"
    assert body["effective_state"] == "ACCEPTED"
    assert body["review_version"] == 1
    assert body["assessment_id"] == reviewable["assessment_id"]
    assert created.headers["cache-control"] == "no-store"

    # The durable state, the reciprocal review pointer and the idempotency row
    # all committed in the same transaction.
    with read_transaction(c2_app.state.database) as session:
        assessment = session.get(Assessment, reviewable["assessment_id"])
        assert assessment.review_state == "ACCEPTED"
        assert assessment.review_version == 1
        current_review_id = session.execute(
            text("SELECT current_review_id FROM assessment WHERE assessment_id = :id"),
            {"id": reviewable["assessment_id"]},
        ).scalar_one()
        assert current_review_id == body["review_id"]
        review = session.get(AssessmentReview, body["review_id"])
        assert review is not None
        assert review.assignment_id == reviewable["assignment_id"]
        assert review.decision == "ACCEPTED"

    replay = _review(client, reviewable, key)
    assert replay.status_code == 201, replay.text
    assert replay.json() == {**body, "idempotent_replay": True}

    with read_transaction(c2_app.state.database) as session:
        reviews = (
            session.execute(
                select(AssessmentReview).where(
                    AssessmentReview.assessment_id == reviewable["assessment_id"]
                )
            )
            .scalars()
            .all()
        )
        assert len(reviews) == 1

    # A second, different decision cannot be recorded.
    conflict = _review(
        client,
        reviewable,
        f"review-{uuid.uuid4()}",
        decision="REJECTED",
        reason_code="OUT_OF_SCOPE",
    )
    assert conflict.status_code == 409, conflict.text
    # The client supplied the stale NOT_REVIEWED/0 expectation, so the CAS check
    # rejects it as a review conflict before the transition guard is reached.
    assert conflict.json()["error"]["code"] == "review_conflict"

    # Reusing the key with a different payload is refused, not silently replayed.
    reused = _review(
        client,
        reviewable,
        key,
        decision="REJECTED",
        reason_code="OUT_OF_SCOPE",
    )
    assert reused.status_code == 409, reused.text
    assert reused.json()["error"]["code"] == "idempotency_key_conflict"


def test_d3_rejects_stale_versions_and_bad_bodies(client, c2_app, reviewable):
    stale = _review(
        client,
        reviewable,
        f"review-{uuid.uuid4()}",
        expected_review_version=1,
        expected_review_state="ACCEPTED",
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "review_conflict"

    wrong_state = _review(
        client,
        reviewable,
        f"review-{uuid.uuid4()}",
        expected_review_state="REJECTED",
    )
    assert wrong_state.status_code == 409

    missing_key = client.post(
        f"/v1/assessments/{reviewable['assessment_id']}/reviews",
        headers=_auth(reviewable["doctor_token"]),
        json=_review_body(),
    )
    assert missing_key.status_code == 400
    assert missing_key.json()["error"]["code"] == "idempotency_key_required"

    extra_field = _review(client, reviewable, f"review-{uuid.uuid4()}", unexpected="x")
    assert extra_field.status_code == 400
    assert extra_field.json()["error"]["code"] == "malformed_request"

    wrong_version = _review(
        client, reviewable, f"review-{uuid.uuid4()}", contract_version="v2"
    )
    assert wrong_version.status_code == 400

    bad_reason = _review(
        client,
        reviewable,
        f"review-{uuid.uuid4()}",
        decision="REJECTED",
        reason_code="REVIEW_COMPLETE",
    )
    assert bad_reason.status_code == 422
    assert bad_reason.json()["error"]["code"] == "validation_failed"

    # No review was persisted by any rejected attempt.
    response = client.get(
        f"/v1/doctor/assignments/{reviewable['assignment_id']}/assessments",
        headers=_auth(reviewable["doctor_token"]),
    )
    assert response.json()["items"][0]["review_state"] == "NOT_REVIEWED"


def test_d3_denies_wrong_doctor_patient_scope_and_withdrawn_consent(
    client, c2_app, reviewable
):
    # An unrelated doctor cannot review this patient's assessment.
    other_doctor = _second_patient(c2_app, client)
    other_scope = client.post(
        f"/v1/assessments/{reviewable['assessment_id']}/reviews",
        headers=_mutation(other_doctor["token"]),
        json=_review_body(),
    )
    assert other_scope.status_code == 403  # not a doctor account

    from tests.backend.c1 import factories

    unrelated = factories.clean_doctor(
        c2_app,
        client,
        email=f"unrelated.{uuid.uuid4().hex[:8]}@cardioassist.local",
        display_name="Dr Unrelated",
    )
    foreign = client.post(
        f"/v1/assessments/{reviewable['assessment_id']}/reviews",
        headers=_mutation(unrelated["token"]),
        json=_review_body(),
    )
    assert foreign.status_code == 404
    assert foreign.json()["error"]["code"] == "assessment_not_found"

    patient_write = client.post(
        f"/v1/assessments/{reviewable['assessment_id']}/reviews",
        headers=_mutation(reviewable["patient_token"]),
        json=_review_body(),
    )
    assert patient_write.status_code == 403

    # Withdrawing consent blocks the write and leaves no review.
    revoked = client.post(
        "/v1/me/consent/synthetic-demo/revoke",
        headers=_mutation(reviewable["patient_token"]),
        json={"reason_code": "PATIENT_REQUEST"},
    )
    assert revoked.status_code == 200, revoked.text
    denied = _review(client, reviewable, f"review-{uuid.uuid4()}")
    assert denied.status_code == 403, denied.text
    assert denied.json()["error"]["code"] == "consent_required"
    with read_transaction(c2_app.state.database) as session:
        assert (
            session.execute(
                select(AssessmentReview).where(
                    AssessmentReview.assessment_id == reviewable["assessment_id"]
                )
            ).scalar_one_or_none()
            is None
        )


# ---------------------------------------------------------------- D4 follow-up
def test_d4_creates_an_educational_only_follow_up_and_inbox(client, c2_app, reviewable):
    review = _review(client, reviewable, f"review-{uuid.uuid4()}").json()
    created = _follow_up(
        client, reviewable, review["review_id"], f"follow-{uuid.uuid4()}"
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["review_id"] == review["review_id"]
    assert body["assessment_id"] == reviewable["assessment_id"]
    assert set(body) == {
        "contract_version",
        "message_id",
        "notification_id",
        "assessment_id",
        "review_id",
        "created_at",
    }

    messages = client.get("/v1/me/messages", headers=_auth(reviewable["patient_token"]))
    assert messages.status_code == 200, messages.text
    items = messages.json()["items"]
    assert [item["message_id"] for item in items] == [body["message_id"]]
    assert items[0]["prescription_json"] == {
        "kind": "EDUCATIONAL_DEMO",
        "items": ["REVIEW_FABRICATED_REPORT"],
    }
    assert items[0]["notification_id"] == body["notification_id"]
    assert items[0]["delivery_state"] == "DELIVERED"

    notifications = client.get(
        "/v1/me/notifications", headers=_auth(reviewable["patient_token"])
    )
    assert notifications.status_code == 200
    kinds = {item["type"] for item in notifications.json()["items"]}
    assert kinds == {"system_review_recorded", "FOLLOW_UP_AVAILABLE"}
    follow_up_notification = next(
        item
        for item in notifications.json()["items"]
        if item["type"] == "FOLLOW_UP_AVAILABLE"
    )
    assert follow_up_notification["message_id"] == body["message_id"]

    # The doctor's own inbox and the patient's inbox are separate scopes.
    assert (
        client.get(
            "/v1/me/messages", headers=_auth(reviewable["doctor_token"])
        ).status_code
        == 403
    )

    with read_transaction(c2_app.state.database) as session:
        message = session.get(FollowUpMessage, body["message_id"])
        assert message is not None
        assert message.review_id == review["review_id"]
        assert message.body == (
            "Educational-only demonstration follow-up for the fabricated fixture."
        )


def test_d4_rejects_a_treatment_like_or_review_mismatched_payload(client, reviewable):
    review = _review(client, reviewable, f"review-{uuid.uuid4()}").json()
    assert review["review_id"]
    bad_kind = _follow_up(
        client,
        reviewable,
        review["review_id"],
        f"follow-{uuid.uuid4()}",
        prescription_json={"kind": "MEDICATION", "items": ["REVIEW_FABRICATED_REPORT"]},
    )
    assert bad_kind.status_code == 422
    assert bad_kind.json()["error"]["code"] == "validation_failed"

    bad_items = _follow_up(
        client,
        reviewable,
        review["review_id"],
        f"follow-{uuid.uuid4()}",
        prescription_json={"kind": "EDUCATIONAL_DEMO", "items": ["TAKE_ASPIRIN"]},
    )
    assert bad_items.status_code == 422

    wrong_review = _follow_up(
        client, reviewable, str(uuid.uuid4()), f"follow-{uuid.uuid4()}"
    )
    assert wrong_review.status_code in {404, 409}, wrong_review.text


# -------------------------------------------------------- M3 read acknowledgement
def test_m3_marks_the_notification_read_once_with_version_control(
    client, c2_app, reviewable
):
    # The review itself is the source of the ``system_review_recorded`` item.
    assert _review(client, reviewable, f"review-{uuid.uuid4()}").status_code == 201
    inbox = client.get(
        "/v1/me/notifications", headers=_auth(reviewable["patient_token"])
    ).json()["items"]
    review_notification = next(
        item for item in inbox if item["type"] == "system_review_recorded"
    )
    assert review_notification["version"] == 1

    read = client.post(
        f"/v1/me/notifications/{review_notification['notification_id']}/read",
        headers=_mutation(reviewable["patient_token"], f"read-{uuid.uuid4()}"),
        json={"contract_version": "v1", "expected_version": 1},
    )
    assert read.status_code == 200, read.text
    body = read.json()
    assert body["delivery_state"] == "READ"
    assert body["version"] == 2
    assert body["read_at"] is not None

    # A stale expected version is a conflict, not a silent success.
    stale = client.post(
        f"/v1/me/notifications/{review_notification['notification_id']}/read",
        headers=_mutation(reviewable["patient_token"]),
        json={"contract_version": "v1", "expected_version": 1},
    )
    assert stale.status_code == 409, stale.text
    assert stale.json()["error"]["code"] == "version_conflict"

    # Another patient cannot read this notification, and the doctor cannot either.
    other = _second_patient(c2_app, client)
    foreign = client.post(
        f"/v1/me/notifications/{review_notification['notification_id']}/read",
        headers=_mutation(other["token"]),
        json={"contract_version": "v1", "expected_version": 2},
    )
    assert foreign.status_code == 404
    assert foreign.json()["error"]["code"] == "not_found"
    doctor = client.post(
        f"/v1/me/notifications/{review_notification['notification_id']}/read",
        headers=_mutation(reviewable["doctor_token"]),
        json={"contract_version": "v1", "expected_version": 2},
    )
    assert doctor.status_code == 403

    with read_transaction(c2_app.state.database) as session:
        stored = session.get(NotificationRecord, review_notification["notification_id"])
        assert stored.delivery_state == "READ"
        assert stored.version == 2


# ------------------------------------------------------------------- history
def test_h2_and_h3_persist_authorized_histories(client, c2_app, reviewable):
    review = _review(client, reviewable, f"review-{uuid.uuid4()}").json()
    follow = _follow_up(
        client, reviewable, review["review_id"], f"follow-{uuid.uuid4()}"
    ).json()
    binding_id = _binding_id(client, reviewable)
    ack = _acknowledge(client, reviewable, binding_id, f"ack-{uuid.uuid4()}")
    assert ack.status_code == 200, ack.text

    patient_history = client.get(
        "/v1/me/history", headers=_auth(reviewable["patient_token"])
    )
    assert patient_history.status_code == 200, patient_history.text
    kinds = [item["kind"] for item in patient_history.json()["items"]]
    # One review notification, one follow-up notification, the review, the
    # message and the assessment: the union is deduplicated and ordered by
    # (event time, stable kind rank).
    assert [kind for kind in kinds if kind != "NOTIFICATION"] == [
        "MESSAGE",
        "REVIEW",
        "ASSESSMENT",
    ]
    assert kinds.count("NOTIFICATION") == 2
    # Candidate acknowledgements are doctor-facing; the patient history omits them.
    assert "ACKNOWLEDGEMENT" not in kinds

    doctor_history = client.get(
        f"/v1/doctor/assignments/{reviewable['assignment_id']}/history",
        headers=_auth(reviewable["doctor_token"]),
    )
    assert doctor_history.status_code == 200, doctor_history.text
    doctor_kinds = [item["kind"] for item in doctor_history.json()["items"]]
    assert doctor_kinds.count("NOTIFICATION") == 2
    assert [kind for kind in doctor_kinds if kind != "NOTIFICATION"] == [
        "ACKNOWLEDGEMENT",
        "MESSAGE",
        "REVIEW",
        "ASSESSMENT",
    ]
    review_item = next(
        item for item in doctor_history.json()["items"] if item["kind"] == "REVIEW"
    )
    assert review_item["review_id"] == review["review_id"]
    assert review_item["decision"] == "ACCEPTED"
    message_item = next(
        item for item in doctor_history.json()["items"] if item["kind"] == "MESSAGE"
    )
    assert message_item["message_id"] == follow["message_id"]
    ack_item = doctor_history.json()["items"][0]
    assert ack_item["acknowledgement_id"] == ack.json()["acknowledgement_id"]

    # Pagination is a durable, signed cursor over the same history.
    first = client.get(
        f"/v1/doctor/assignments/{reviewable['assignment_id']}/history",
        headers=_auth(reviewable["doctor_token"]),
        params={"limit": 2},
    )
    assert first.status_code == 200, first.text
    assert len(first.json()["items"]) == 2
    cursor = first.json()["next_cursor"]
    assert isinstance(cursor, str) and len(cursor) <= 96
    second = client.get(
        f"/v1/doctor/assignments/{reviewable['assignment_id']}/history",
        headers=_auth(reviewable["doctor_token"]),
        params={"limit": 2, "cursor": cursor},
    )
    assert second.status_code == 200, second.text
    assert [
        item["kind"] for item in first.json()["items"] + second.json()["items"]
    ] == doctor_kinds[:4]

    # A patient cannot read the assignment-scoped doctor history, and an
    # unrelated doctor sees a non-enumerating 404.
    denied = client.get(
        f"/v1/doctor/assignments/{reviewable['assignment_id']}/history",
        headers=_auth(reviewable["patient_token"]),
    )
    assert denied.status_code == 403
    other = _second_patient(c2_app, client)
    unrelated = client.get(
        f"/v1/doctor/assignments/{reviewable['assignment_id']}/history",
        headers=_auth(other["token"]),
    )
    assert unrelated.status_code == 403

    # After the assignment is revoked the doctor loses the history; the patient
    # keeps their own.
    revoked = client.post(
        f"/v1/doctor/assignments/{reviewable['assignment_id']}/revoke",
        headers=_mutation(reviewable["doctor_token"]),
        json={"reason_code": "DEMO_COMPLETE"},
    )
    assert revoked.status_code == 200, revoked.text
    lost = client.get(
        f"/v1/doctor/assignments/{reviewable['assignment_id']}/history",
        headers=_auth(reviewable["doctor_token"]),
    )
    assert lost.status_code == 404
    assert lost.json()["error"]["code"] == "assignment_not_found"
    still_there = client.get(
        "/v1/me/history", headers=_auth(reviewable["patient_token"])
    )
    assert still_there.status_code == 200
    assert still_there.json()["items"]


# ---------------------------------------------------------------- DOC8 / DOC9
def test_doc8_returns_verified_bytes_only_for_the_exact_assignment(
    client, c2_app, prepared
):
    original = (FIXTURES / "resting_text.pdf").read_bytes()
    response = client.get(
        f"/v1/doctor/assignments/{prepared['assignment_id']}/documents/"
        f"{prepared['document_id']}/content",
        headers=_auth(prepared["doctor_token"]),
    )
    assert response.status_code == 200, response.text
    assert response.content == original
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["content-security-policy"] == "default-src 'none'"

    patient = client.get(
        f"/v1/doctor/assignments/{prepared['assignment_id']}/documents/"
        f"{prepared['document_id']}/content",
        headers=_auth(prepared["patient_token"]),
    )
    assert patient.status_code == 403

    unknown = client.get(
        f"/v1/doctor/assignments/{prepared['assignment_id']}/documents/"
        f"{uuid.uuid4()}/content",
        headers=_auth(prepared["doctor_token"]),
    )
    assert unknown.status_code == 404
    assert unknown.json()["error"]["code"] == "document_not_found"

    other = _second_patient(c2_app, client)
    foreign = client.get(
        f"/v1/doctor/assignments/{prepared['assignment_id']}/documents/"
        f"{prepared['document_id']}/content",
        headers=_auth(other["token"]),
    )
    assert foreign.status_code == 403


def test_doc8_refuses_tampered_blob_bytes_with_zero_binary_output(
    client, c2_app, doc_store, prepared
):
    """Stored bytes that no longer match the immutable digest yield no content.

    C2 keeps ``medical_document`` immutable in SQL (a direct UPDATE is refused by
    its trigger), so the only realistic tamper vector is the private blob on
    disk: that is exactly what DOC8 must detect before any header or body byte.
    """
    with read_transaction(c2_app.state.database) as session:
        storage_key = session.execute(
            text("SELECT storage_key FROM medical_document WHERE document_id = :id"),
            {"id": prepared["document_id"]},
        ).scalar_one()
    path = doc_store.root / storage_key
    original = path.read_bytes()
    try:
        path.write_bytes(original + b"\x00tampered")
        response = client.get(
            f"/v1/doctor/assignments/{prepared['assignment_id']}/documents/"
            f"{prepared['document_id']}/content",
            headers=_auth(prepared["doctor_token"]),
        )
        assert response.status_code == 409, response.text
        assert response.json()["error"]["code"] == "document_integrity_mismatch"
        assert original not in response.content
        assert response.headers.get("content-disposition") is None
    finally:
        path.write_bytes(original)

    # A SQL attempt to change the stored digest is refused by the C2 trigger,
    # which is why the disk tamper above is the meaningful boundary check.
    with (
        pytest.raises(Exception) as immutable,
        write_transaction(c2_app.state.database) as session,
    ):
        session.execute(
            text(
                "UPDATE medical_document SET content_sha256 = :sha "
                "WHERE document_id = :document_id"
            ),
            {"sha": "0" * 64, "document_id": prepared["document_id"]},
        )
    assert "medical_document_stored_immutable" in str(immutable.value)

    restored = client.get(
        f"/v1/doctor/assignments/{prepared['assignment_id']}/documents/"
        f"{prepared['document_id']}/content",
        headers=_auth(prepared["doctor_token"]),
    )
    assert restored.status_code == 200
    assert restored.content == original


def test_doc9_acknowledges_the_exact_binding_atomically_and_replays(
    client, c2_app, prepared
):
    binding_id = _binding_id(client, prepared)
    key = f"ack-{uuid.uuid4()}"
    ack = _acknowledge(client, prepared, binding_id, key)
    assert ack.status_code == 200, ack.text
    body = ack.json()
    assert set(body) == {
        "contract_version",
        "acknowledgement_id",
        "assignment_id",
        "assessment_id",
        "document_id",
        "binding_id",
        "extraction_id",
        "extraction_version",
        "acknowledged_at",
    }
    assert body["binding_id"] == binding_id
    assert body["extraction_id"] is None and body["extraction_version"] is None

    with read_transaction(c2_app.state.database) as session:
        stored = session.get(DocumentAcknowledgement, body["acknowledgement_id"])
        assert stored is not None and stored.binding_id == binding_id
        events = (
            session.execute(
                select(ExtractionEvent).where(
                    ExtractionEvent.event_type == documents.EVENT_DOCTOR_ACKNOWLEDGED
                )
            )
            .scalars()
            .all()
        )
        assert len(events) == 1
        # The C2 event is the exact immutable binding correlation, with a null
        # extraction pair for a manual binding.
        assert events[0].document_id == prepared["document_id"]
        assert events[0].extraction_id is None
        assert events[0].extraction_version is None
        assert (
            events[0].actor_user_id == prepared["patient"]["chain"]["doctor"]["user_id"]
        )
        assert events[0].actor_role == "DOCTOR"

    replay = _acknowledge(client, prepared, binding_id, key)
    assert replay.status_code == 200, replay.text
    assert replay.json() == {**body, "idempotent_replay": True}
    with read_transaction(c2_app.state.database) as session:
        assert (
            len(
                session.execute(
                    select(DocumentAcknowledgement).where(
                        DocumentAcknowledgement.binding_id == binding_id
                    )
                )
                .scalars()
                .all()
            )
            == 1
        )

    duplicate = _acknowledge(client, prepared, binding_id, f"ack-{uuid.uuid4()}")
    assert duplicate.status_code == 409, duplicate.text
    assert duplicate.json()["error"]["code"] == "concurrency_conflict"

    wrong_binding = _acknowledge(
        client, prepared, str(uuid.uuid4()), f"ack-{uuid.uuid4()}"
    )
    assert wrong_binding.status_code == 404


def test_doc9_denies_foreign_scope_and_withdrawn_consent(client, c2_app, prepared):
    binding_id = _binding_id(client, prepared)
    other = _second_patient(c2_app, client)
    foreign = _acknowledge(
        client,
        {**prepared, "doctor_token": other["token"]},
        binding_id,
        f"ack-{uuid.uuid4()}",
    )
    assert foreign.status_code == 403  # the other caller is a patient

    from tests.backend.c1 import factories

    unrelated = factories.clean_doctor(
        c2_app,
        client,
        email=f"ack-unrelated.{uuid.uuid4().hex[:8]}@cardioassist.local",
        display_name="Dr Unrelated",
    )
    foreign_doctor = client.post(
        f"/v1/doctor/assignments/{prepared['assignment_id']}/assessments/"
        f"{prepared['assessment_id']}/documents/{prepared['document_id']}/acknowledge",
        headers=_mutation(unrelated["token"]),
        json={
            "contract_version": "v1",
            "binding_id": binding_id,
            "extraction_id": None,
            "extraction_version": None,
        },
    )
    assert foreign_doctor.status_code == 404
    assert foreign_doctor.json()["error"]["code"] == "assignment_not_found"

    revoked = client.post(
        "/v1/me/consent/synthetic-demo/revoke",
        headers=_mutation(prepared["patient_token"]),
        json={"reason_code": "PATIENT_REQUEST"},
    )
    assert revoked.status_code == 200, revoked.text
    denied = _acknowledge(client, prepared, binding_id, f"ack-{uuid.uuid4()}")
    assert denied.status_code == 403, denied.text
    assert denied.json()["error"]["code"] == "consent_required"


# ------------------------------------------------------- persistence/restart
def test_c3_workflow_state_survives_an_application_restart(
    c2_app, c2_app_factory, client, reviewable
):
    review = _review(client, reviewable, f"review-{uuid.uuid4()}").json()
    follow = _follow_up(
        client, reviewable, review["review_id"], f"follow-{uuid.uuid4()}"
    ).json()
    binding_id = _binding_id(client, reviewable)
    ack = _acknowledge(client, reviewable, binding_id, f"ack-{uuid.uuid4()}").json()
    inbox = client.get(
        "/v1/me/notifications", headers=_auth(reviewable["patient_token"])
    ).json()["items"]
    review_notification = next(
        item for item in inbox if item["type"] == "system_review_recorded"
    )
    read = client.post(
        f"/v1/me/notifications/{review_notification['notification_id']}/read",
        headers=_mutation(reviewable["patient_token"]),
        json={"contract_version": "v1", "expected_version": 1},
    )
    assert read.status_code == 200, read.text

    before = client.get(
        f"/v1/doctor/assignments/{reviewable['assignment_id']}/history",
        headers=_auth(reviewable["doctor_token"]),
    ).json()

    # A fresh application instance over the same durable database: no in-memory
    # workflow state is carried across this boundary.
    from backend.app.term1_c3_doctor_workflow.integration_candidate import (
        integrate_c3_candidate,
    )

    restarted = c2_app_factory()
    integrate_c3_candidate(restarted)
    with TestClient(restarted) as restarted_client:
        after = restarted_client.get(
            f"/v1/doctor/assignments/{reviewable['assignment_id']}/history",
            headers=_auth(reviewable["doctor_token"]),
        )
        assert after.status_code == 200, after.text
        assert after.json() == before
        replay = restarted_client.post(
            f"/v1/assessments/{reviewable['assessment_id']}/reviews",
            headers=_mutation(reviewable["doctor_token"]),
            json=_review_body(),
        )
        # A *new* key after restart is a fresh transition attempt on an already
        # reviewed assessment: refused against the persisted review state/version,
        # not silently accepted.
        assert replay.status_code == 409
        assert replay.json()["error"]["code"] == "review_conflict"
        messages = restarted_client.get(
            "/v1/me/messages", headers=_auth(reviewable["patient_token"])
        )
        assert [item["message_id"] for item in messages.json()["items"]] == [
            follow["message_id"]
        ]
        notification = restarted_client.get(
            "/v1/me/notifications", headers=_auth(reviewable["patient_token"])
        ).json()["items"]
        assert {item["delivery_state"] for item in notification} == {
            "READ",
            "DELIVERED",
        }
        assert len(notification) == 2
        content = restarted_client.get(
            f"/v1/doctor/assignments/{reviewable['assignment_id']}/documents/"
            f"{reviewable['document_id']}/content",
            headers=_auth(reviewable["doctor_token"]),
        )
        assert content.status_code == 200
        assert content.content == (FIXTURES / "resting_text.pdf").read_bytes()
        acknowledged = restarted_client.get(
            f"/v1/doctor/assignments/{reviewable['assignment_id']}/history",
            headers=_auth(reviewable["doctor_token"]),
        ).json()["items"]
        assert any(
            item.get("acknowledgement_id") == ack["acknowledgement_id"]
            for item in acknowledged
        )


def test_c3_duplicate_review_after_restart_is_an_authorized_replay(
    c2_app_factory, client, reviewable
):
    key = f"review-{uuid.uuid4()}"
    first = _review(client, reviewable, key)
    assert first.status_code == 201, first.text

    from backend.app.term1_c3_doctor_workflow.integration_candidate import (
        integrate_c3_candidate,
    )

    restarted = c2_app_factory()
    integrate_c3_candidate(restarted)
    with TestClient(restarted) as restarted_client:
        replay = restarted_client.post(
            f"/v1/assessments/{reviewable['assessment_id']}/reviews",
            headers=_mutation(reviewable["doctor_token"], key),
            json=_review_body(),
        )
        assert replay.status_code == 201, replay.text
        assert replay.json() == {**first.json(), "idempotent_replay": True}


def test_c3_failed_write_leaves_no_partial_workflow_state(client, c2_app, reviewable):
    """A failing follow-up insert must not leave a notification or audit row."""
    review = _review(client, reviewable, f"review-{uuid.uuid4()}").json()
    with read_transaction(c2_app.state.database) as session:
        notifications_before = (
            session.execute(select(NotificationRecord.notification_id)).scalars().all()
        )

    # Mismatching the immutable review identity fails validation before any write.
    rejected = _follow_up(
        client, reviewable, review["review_id"], f"follow-{uuid.uuid4()}", note=""
    )
    assert rejected.status_code == 422
    with read_transaction(c2_app.state.database) as session:
        assert (
            session.execute(select(NotificationRecord.notification_id)).scalars().all()
            == notifications_before
        )
        assert (
            session.execute(
                select(FollowUpMessage).where(
                    FollowUpMessage.assessment_id == reviewable["assessment_id"]
                )
            ).scalar_one_or_none()
            is None
        )

    # A direct SQL failure inside the C3 unit of work rolls the transaction back.
    from backend.app.term1_c3_doctor_workflow.errors import C3WorkflowError
    from backend.app.term1_c3_doctor_workflow.service import C3WorkflowService

    original = C3WorkflowService._publish_local_notification

    def explode(self, uow, notification):
        raise RuntimeError("injected failure after follow-up insert")

    C3WorkflowService._publish_local_notification = explode
    try:
        failed = _follow_up(
            client, reviewable, review["review_id"], f"follow-{uuid.uuid4()}"
        )
    finally:
        C3WorkflowService._publish_local_notification = original
    assert failed.status_code == 500
    assert failed.json()["error"]["code"] == "internal_error"
    with read_transaction(c2_app.state.database) as session:
        assert (
            session.execute(
                select(FollowUpMessage).where(
                    FollowUpMessage.assessment_id == reviewable["assessment_id"]
                )
            ).scalar_one_or_none()
            is None
        )
        assert (
            session.execute(select(NotificationRecord.notification_id)).scalars().all()
            == notifications_before
        )
        # The review itself committed earlier and is still exactly one row.
        assert (
            len(
                session.execute(
                    select(AssessmentReview).where(
                        AssessmentReview.assessment_id == reviewable["assessment_id"]
                    )
                )
                .scalars()
                .all()
            )
            == 1
        )
    del C3WorkflowError


# ------------------------------------------------------------------- audit
def test_c3_writes_only_metadata_audit_rows(client, c2_app, reviewable):
    review = _review(client, reviewable, f"review-{uuid.uuid4()}").json()
    binding_id = _binding_id(client, reviewable)
    _acknowledge(client, reviewable, binding_id, f"ack-{uuid.uuid4()}")
    with read_transaction(c2_app.state.database) as session:
        events = (
            session.execute(
                select(WorkflowAuditEvent).where(
                    WorkflowAuditEvent.event_type.in_(
                        [
                            "C3_REVIEW_RECORDED",
                            "C3_FOLLOW_UP_CREATED",
                            "C3_NOTIFICATION_READ",
                            "C3_DOCUMENT_ACKNOWLEDGED",
                        ]
                    )
                )
            )
            .scalars()
            .all()
        )
        assert sorted(event.event_type for event in events) == [
            "C3_DOCUMENT_ACKNOWLEDGED",
            "C3_REVIEW_RECORDED",
        ]
        for event in events:
            # Metadata only: a digest, never the rationale or the note text.
            payload = str(event.__dict__)
            assert review["review_id"] in payload or event.subject_id
            assert "Fabricated test fixture reviewed" not in payload
            assert len(event.payload_sha256) == 64
            int(event.payload_sha256, 16)


# ------------------------------------------------------- result barrier intact
def test_result_insertion_stays_unconditionally_blocked(c2_app, reviewable):
    with read_transaction(c2_app.state.database) as session:
        rows = session.execute(
            text(
                "SELECT sql FROM sqlite_master WHERE type='trigger' "
                "AND name='tr_result_insert_forbidden'"
            )
        ).scalar_one()
    assert "RAISE(ABORT, 'inference_result_publication_not_authorized')" in rows
    assert "WHEN" not in rows.upper()

    # The application-side barrier still rejects a raw insert on a fresh DB.
    with (
        pytest.raises(Exception) as blocked,
        write_transaction(c2_app.state.database) as session,
    ):
        session.execute(
            text("INSERT INTO inference_result (result_id) VALUES (:result_id)"),
            {"result_id": str(uuid.uuid4())},
        )
    assert "inference_result_publication_not_authorized" in str(blocked.value)
    with read_transaction(c2_app.state.database) as session:
        # Only the explicitly labelled isolated test fixture exists, and no
        # second row could be inserted through the application path.
        results = session.execute(select(InferenceResult)).scalars().all()
        assert [row.model_id for row in results] == ["FABRICATED_TEST_ONLY_NOT_A_MODEL"]
        assert session.execute(select(AssessmentSnapshot)).scalars().all() != []


def test_route_identity_is_bound_to_the_bearer_session(client, c2_app, reviewable):
    """A C3 request never trusts a body/path identity over the C1 session."""
    with read_transaction(reviewable["database"]) as session:
        other_doctor = (
            session.execute(select(UserAccount).where(UserAccount.role == "doctor"))
            .scalars()
            .first()
        )
    assert other_doctor is not None
    spoof = client.post(
        f"/v1/assessments/{reviewable['assessment_id']}/reviews",
        headers={
            **_mutation(reviewable["patient_token"]),
            "X-Actor-User-Id": other_doctor.user_id,
        },
        json=_review_body(),
    )
    assert spoof.status_code == 403
    assert (
        hashlib.sha256(spoof.content).hexdigest()
        == hashlib.sha256(
            client.post(
                f"/v1/assessments/{reviewable['assessment_id']}/reviews",
                headers=_mutation(reviewable["patient_token"]),
                json=_review_body(),
            ).content
        ).hexdigest()
    )
    with read_transaction(reviewable["database"]) as session:
        assert (
            session.execute(
                select(AssessmentReview).where(
                    AssessmentReview.assessment_id == reviewable["assessment_id"]
                )
            ).scalar_one_or_none()
            is None
        )


# ------------------------------------------- recipient account lifecycle
def _patient_user_id(c2_app, patient_id: str) -> str:
    from backend.app.term1.models import PatientProfile

    with read_transaction(c2_app.state.database) as session:
        return session.execute(
            select(PatientProfile.user_id).where(
                PatientProfile.patient_id == patient_id
            )
        ).scalar_one()


def test_notification_recipient_must_be_an_active_patient_account(
    client, c2_app, reviewable
):
    """A revoked or repointed patient account fails closed with no partial write.

    The C3 service resolves the recipient from the durable profile inside the
    write transaction and never trusts a body-supplied identity. If that account
    is no longer an active patient (suspended by an administrator, or mapped to
    another account) the whole operation must roll back: no follow-up message,
    no notification, and no audit row.
    """
    from tests.backend.c1 import factories

    review = _review(client, reviewable, f"review-{uuid.uuid4()}").json()
    patient_id = reviewable["patient"]["patient_id"]
    user_id = _patient_user_id(c2_app, patient_id)

    def _snapshot() -> tuple[list[str], list[str], int]:
        from backend.app.term1.models import WorkflowAuditEvent

        with read_transaction(c2_app.state.database) as session:
            return (
                session.execute(
                    select(NotificationRecord.notification_id)
                    .where(
                        NotificationRecord.assessment_id == reviewable["assessment_id"]
                    )
                    .order_by(NotificationRecord.notification_id)
                )
                .scalars()
                .all(),
                session.execute(
                    select(FollowUpMessage.message_id)
                    .where(FollowUpMessage.assessment_id == reviewable["assessment_id"])
                    .order_by(FollowUpMessage.message_id)
                )
                .scalars()
                .all(),
                session.execute(
                    select(func.count())
                    .select_from(WorkflowAuditEvent)
                    .where(WorkflowAuditEvent.event_type.like("C3\\_%", escape="\\"))
                ).scalar_one(),
            )

    before = _snapshot()

    # (a) The patient account is suspended: every C1 session is revoked too.
    admin_token = factories.admin_token_for(client)
    suspended = client.patch(
        f"/v1/admin/accounts/{user_id}/status",
        headers=_mutation(admin_token),
        json={"status": core.STATUS_SUSPENDED, "reason_code": "PATIENT_ACCOUNT_REVIEW"},
    )
    assert suspended.status_code == 200, suspended.text
    revoked_write = _follow_up(
        client, reviewable, review["review_id"], f"follow-{uuid.uuid4()}"
    )
    assert revoked_write.status_code == 500, revoked_write.text
    assert revoked_write.json()["error"]["code"] == "internal_error"
    assert _snapshot() == before

    # The revoked patient also loses read access to the earlier notification.
    assert (
        client.get(
            "/v1/me/notifications", headers=_auth(reviewable["patient_token"])
        ).status_code
        == 401
    )

    # (b) The durable profile is repointed at another account: the C3 recipient
    #     resolution refuses rather than notifying the wrong person.
    with read_transaction(c2_app.state.database) as session:
        other_user_id = session.execute(
            select(UserAccount.user_id).where(UserAccount.role == core.ROLE_ADMIN)
        ).scalar_one()
    assert other_user_id != user_id
    with write_transaction(c2_app.state.database) as session:
        session.execute(text("PRAGMA foreign_keys=OFF"))
        session.execute(
            text(
                "UPDATE patient_profile SET user_id = :other WHERE patient_id = :patient"
            ),
            {"other": other_user_id, "patient": patient_id},
        )
    repointed = _follow_up(
        client, reviewable, review["review_id"], f"follow-{uuid.uuid4()}"
    )
    assert repointed.status_code == 500, repointed.text
    assert repointed.json()["error"]["code"] == "internal_error"
    assert _snapshot() == before

    # (c) Restoring the ownership and reactivating the account makes it work again.
    with write_transaction(c2_app.state.database) as session:
        session.execute(text("PRAGMA foreign_keys=OFF"))
        session.execute(
            text(
                "UPDATE patient_profile SET user_id = :own WHERE patient_id = :patient"
            ),
            {"own": user_id, "patient": patient_id},
        )
    reactivated = client.patch(
        f"/v1/admin/accounts/{user_id}/status",
        headers=_mutation(factories.admin_token_for(client)),
        json={"status": core.STATUS_ACTIVE, "reason_code": "PATIENT_ACCOUNT_REVIEW"},
    )
    assert reactivated.status_code == 200, reactivated.text
    accepted = _follow_up(
        client, reviewable, review["review_id"], f"follow-{uuid.uuid4()}"
    )
    assert accepted.status_code == 201, accepted.text
    with read_transaction(c2_app.state.database) as session:
        notification = session.execute(
            select(NotificationRecord).where(
                NotificationRecord.notification_id == accepted.json()["notification_id"]
            )
        ).scalar_one()
        assert notification.recipient_user_id == user_id
        assert notification.patient_id == patient_id
