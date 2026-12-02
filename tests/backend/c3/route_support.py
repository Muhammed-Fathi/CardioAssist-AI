"""Shared C1/C2/C3 provisioning helpers and fixtures for isolated C3 route tests.

Every database used here is a disposable SQLite file created by the fixtures in
``tests/backend/c3/conftest.py``. All clinical predicates come from the real
C1/C2 services and routes; only the current-result row is fabricated, and only
through :mod:`tests.backend.c3.sql_fixtures`.
"""

from __future__ import annotations

import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.term1 import constants as core
from backend.app.term1_c2_documents import constants as documents
from tests.backend.c2_core.conftest import both
from tests.backend.c3.sql_fixtures import seed_fabricated_current_result_for_test

FIXTURES = (
    Path(__file__).resolve().parents[3] / "backend/app/term1_c2_documents/fixtures"
)
FULL_INPUTS = {"age": 54.0, "sex": 0, "cp": 1, "trestbps": 130.0, "restecg": 0}
FULL_UNITS = {"age": "years", "trestbps": "mmHg"}
RESULT_TIME = "2026-12-01T10:05:00.000000Z"


# --------------------------------------------------------------------- helpers
def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _mutation(token: str, key: str | None = None) -> dict[str, str]:
    return {**_auth(token), "Idempotency-Key": key or f"key-{uuid.uuid4()}"}


def _profile(client: TestClient, token: str) -> str:
    response = client.patch(
        "/v1/me/health-profile",
        headers=both(token, f"profile-{uuid.uuid4()}"),
        json={
            "contract_version": "v1",
            "panel_id": core.PANEL_ID,
            "panel_version": core.PANEL_VERSION,
            "inputs": dict(FULL_INPUTS),
            "units": dict(FULL_UNITS),
            "missing_reasons": {},
        },
    )
    assert response.status_code == 200, response.text
    return response.json()["health_profile_id"]


def _assignment_id(client: TestClient, token: str) -> str:
    response = client.get("/v1/me/assignments", headers=_auth(token))
    assert response.status_code == 200, response.text
    return response.json()["assignments"][0]["assignment_id"]


def _upload(client: TestClient, token: str) -> dict:
    report = (FIXTURES / "resting_text.pdf").read_bytes()
    response = client.post(
        "/v1/me/documents",
        headers=_mutation(token),
        data={
            "contract_version": "v1",
            "document_kind": documents.DOC_KIND_RESTING,
            "fixture_template_id": documents.TEMPLATE_RESTING,
        },
        files={"file": ("resting_text.pdf", report, "application/pdf")},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _create_assessment(
    client: TestClient,
    *,
    token: str,
    profile_id: str,
    assignment_id: str,
    document_id: str,
) -> dict:
    response = client.post(
        "/v1/assessments",
        headers=both(token, f"assessment-{uuid.uuid4()}"),
        json={
            "contract_version": "v1",
            "assignment_id": assignment_id,
            "health_profile_id": profile_id,
            "panel_id": core.PANEL_ID,
            "panel_version": core.PANEL_VERSION,
            "input_mode": core.INPUT_MODE_MANUAL,
            "panel_input": {
                "inputs": dict(FULL_INPUTS),
                "units": dict(FULL_UNITS),
                "missing_reasons": {},
            },
            "ocr_source": None,
            "attached_document_ids": [document_id],
            "reassessment_of_id": None,
            "reassessment_reason": None,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _review_body(**overrides) -> dict:
    body = {
        "contract_version": "v1",
        "expected_review_state": "NOT_REVIEWED",
        "expected_review_version": 0,
        "decision": "ACCEPTED",
        "reason_code": "REVIEW_COMPLETE",
        "rationale": "Fabricated test fixture reviewed for the isolated route test.",
    }
    body.update(overrides)
    return body


@pytest.fixture
def prepared(c2_app, client, patient):
    """One real C1/C2 patient chain with an assessment and a bound report."""
    token = patient["token"]
    profile_id = _profile(client, token)
    assignment_id = _assignment_id(client, token)
    upload = _upload(client, token)
    created = _create_assessment(
        client,
        token=token,
        profile_id=profile_id,
        assignment_id=assignment_id,
        document_id=upload["document_id"],
    )
    return {
        "patient": patient,
        "patient_token": token,
        "doctor": patient["chain"]["doctor"],
        "doctor_token": patient["chain"]["doctor"]["token"],
        "assignment_id": assignment_id,
        "assessment_id": created["assessment_id"],
        "document_id": upload["document_id"],
        "baseline_status": created["status"],
        "database": c2_app.state.database,
    }


@pytest.fixture
def reviewable(prepared):
    """The same chain plus one isolated fabricated current result."""
    seed_fabricated_current_result_for_test(
        prepared["database"],
        assessment_id=prepared["assessment_id"],
        now_iso=RESULT_TIME,
    )
    return prepared


def _review(client: TestClient, prepared, key: str, **overrides):
    return client.post(
        f"/v1/assessments/{prepared['assessment_id']}/reviews",
        headers=_mutation(prepared["doctor_token"], key),
        json=_review_body(**overrides),
    )


def _follow_up(client: TestClient, prepared, review_id: str, key: str, **overrides):
    body = {
        "contract_version": "v1",
        "review_id": review_id,
        "note": "Educational-only demonstration follow-up for the fabricated fixture.",
        "prescription_json": {
            "kind": "EDUCATIONAL_DEMO",
            "items": ["REVIEW_FABRICATED_REPORT"],
        },
    }
    body.update(overrides)
    return client.post(
        f"/v1/assessments/{prepared['assessment_id']}/follow-up",
        headers=_mutation(prepared["doctor_token"], key),
        json=body,
    )


def _binding_id(client: TestClient, prepared) -> str:
    detail = client.get(
        f"/v1/assessments/{prepared['assessment_id']}",
        headers=_auth(prepared["doctor_token"]),
    )
    assert detail.status_code == 200, detail.text
    return detail.json()["attached_documents"][0]["binding_id"]


def _acknowledge(client: TestClient, prepared, binding_id: str, key: str):
    return client.post(
        f"/v1/doctor/assignments/{prepared['assignment_id']}/assessments/"
        f"{prepared['assessment_id']}/documents/{prepared['document_id']}/acknowledge",
        headers=_mutation(prepared["doctor_token"], key),
        json={
            "contract_version": "v1",
            "binding_id": binding_id,
            "extraction_id": None,
            "extraction_version": None,
        },
    )


def _second_patient(app, client: TestClient) -> dict:
    """Provision an unrelated patient (own doctor, visit, invitation, consent)."""
    from tests.backend.c1 import factories

    chain = factories.setup_doctor_with_invitation(
        app,
        client,
        doctor_email=f"other.doctor.{uuid.uuid4().hex[:8]}@cardioassist.local",
        doctor_name="Dr Other",
        visit_ref=f"DEMO-VISIT-OTHER-{uuid.uuid4().hex[:8]}",
        identifier=factories.DEMO_ID_B,
    )
    registered = factories.register_patient(
        client,
        chain["invitation"]["access_code"],
        identifier=factories.DEMO_ID_B,
        email=f"other.patient.{uuid.uuid4().hex[:8]}@cardioassist.local",
    )
    return {
        "token": registered["session_token"],
        "patient_id": registered["patient_id"],
    }
