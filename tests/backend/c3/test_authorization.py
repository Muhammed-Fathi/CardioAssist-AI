from __future__ import annotations

from dataclasses import replace

import pytest

from backend.app.term1_c3_doctor_workflow import constants as C
from backend.app.term1_c3_doctor_workflow.errors import C3WorkflowError
from backend.app.term1_c3_doctor_workflow.pagination import CursorCodec
from backend.app.term1_c3_doctor_workflow.service import C3WorkflowService
from backend.app.term1_c3_doctor_workflow.types import Principal

from .fixtures import (
    ASSESSMENT_ID,
    ASSIGNMENT_ID,
    BINDING_ID,
    DOCTOR_USER_ID,
    DOCUMENT_ID,
    OTHER_DOCTOR_USER_ID,
    PATIENT_ID,
    PATIENT_USER_ID,
    FixtureBackend,
    MutableClock,
    build_fixture_backend,
    insert_manual_binding,
)

ADMIN_USER_ID = "10000000-0000-4000-8000-000000000099"
CURSOR_KEY = b"c3-test-cursor-key-material-at-least-32-bytes"


def service_for(backend: FixtureBackend, clock: MutableClock) -> C3WorkflowService:
    return C3WorkflowService(
        backend=backend,
        cursor_codec=CursorCodec(CURSOR_KEY),
        clock=clock,
    )


def raises_code(code: str, fn) -> None:
    with pytest.raises(C3WorkflowError) as caught:
        fn()
    assert caught.value.code == code


def test_role_session_profile_admin_and_assignment_guards(clock):
    backend = build_fixture_backend(clock, eligible=True)
    backend.state.principals[ADMIN_USER_ID] = Principal(
        user_id=ADMIN_USER_ID,
        role=C.ROLE_ADMIN,
        account_status=C.ACCOUNT_ACTIVE,
        session_active=True,
        password_change_required=False,
    )
    service = service_for(backend, clock)

    raises_code(
        "forbidden",
        lambda: service.list_doctor_patients(actor_user_id=PATIENT_USER_ID),
    )
    raises_code(
        "admin_clinical_content_forbidden",
        lambda: service.list_review_queue(
            actor_user_id=ADMIN_USER_ID, assignment_id=ASSIGNMENT_ID
        ),
    )

    backend.state.principals[DOCTOR_USER_ID] = replace(
        backend.state.principals[DOCTOR_USER_ID], session_active=False
    )
    raises_code(
        "invalid_session",
        lambda: service.list_doctor_patients(actor_user_id=DOCTOR_USER_ID),
    )
    backend.state.principals[DOCTOR_USER_ID] = replace(
        backend.state.principals[DOCTOR_USER_ID],
        session_active=True,
        doctor_active=False,
    )
    raises_code(
        "role_profile_mismatch",
        lambda: service.list_doctor_patients(actor_user_id=DOCTOR_USER_ID),
    )

    backend.state.principals[DOCTOR_USER_ID] = replace(
        backend.state.principals[DOCTOR_USER_ID], doctor_active=True
    )
    raises_code(
        "assignment_not_found",
        lambda: service.list_review_queue(
            actor_user_id=OTHER_DOCTOR_USER_ID, assignment_id=ASSIGNMENT_ID
        ),
    )


def test_assignment_and_consent_revoke_block_mutations_and_replay(clock):
    backend = build_fixture_backend(clock, eligible=True)
    service = service_for(backend, clock)
    review_body = {
        "contract_version": "v1",
        "expected_review_state": "NOT_REVIEWED",
        "expected_review_version": 0,
        "decision": "ACCEPTED",
        "reason_code": "REVIEW_COMPLETE",
        "rationale": "A bounded fabricated test rationale.",
    }
    service.record_review(
        actor_user_id=DOCTOR_USER_ID,
        assessment_id=ASSESSMENT_ID,
        body=review_body,
        idempotency_key="auth-review-replay",
    )
    backend.state.active_consents.remove(PATIENT_ID)
    raises_code(
        "consent_required",
        lambda: service.record_review(
            actor_user_id=DOCTOR_USER_ID,
            assessment_id=ASSESSMENT_ID,
            body=review_body,
            idempotency_key="auth-review-replay",
        ),
    )

    insert_manual_binding(backend)
    doc_body = {
        "contract_version": "v1",
        "binding_id": BINDING_ID,
        "extraction_id": None,
        "extraction_version": None,
    }
    # A DOC9 initial write also requires active consent, even on a manual binding.
    raises_code(
        "consent_required",
        lambda: service.acknowledge_bound_document(
            actor_user_id=DOCTOR_USER_ID,
            assignment_id=ASSIGNMENT_ID,
            assessment_id=ASSESSMENT_ID,
            document_id=DOCUMENT_ID,
            body=doc_body,
            idempotency_key="auth-doc9-no-consent",
        ),
    )
    assert not backend.state.acknowledgements

    backend.state.active_consents.add(PATIENT_ID)
    service.acknowledge_bound_document(
        actor_user_id=DOCTOR_USER_ID,
        assignment_id=ASSIGNMENT_ID,
        assessment_id=ASSESSMENT_ID,
        document_id=DOCUMENT_ID,
        body=doc_body,
        idempotency_key="auth-doc9-replay",
    )
    backend.state.active_consents.remove(PATIENT_ID)
    raises_code(
        "consent_required",
        lambda: service.acknowledge_bound_document(
            actor_user_id=DOCTOR_USER_ID,
            assignment_id=ASSIGNMENT_ID,
            assessment_id=ASSESSMENT_ID,
            document_id=DOCUMENT_ID,
            body=doc_body,
            idempotency_key="auth-doc9-replay",
        ),
    )


def test_patient_history_remains_self_owned_after_unrelated_assignment_revocation(
    clock,
):
    backend = build_fixture_backend(clock, eligible=False)
    service = service_for(backend, clock)
    backend.state.assignments[ASSIGNMENT_ID] = replace(
        backend.state.assignments[ASSIGNMENT_ID],
        revoked_at="2026-12-01T09:00:00.000000Z",
    )
    # Self-owned reads do not require an active assignment or active consent.
    backend.state.active_consents.discard(PATIENT_ID)
    assert service.patient_history(actor_user_id=PATIENT_USER_ID)["items"]
