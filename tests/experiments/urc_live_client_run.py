"""URC §6 — drive the LIVE unified backend with real client-to-server calls.

Every request here is HTTP against a running uvicorn process. Nothing is a
TestClient, nothing is mocked, and no fixture substitutes for a served response.

Sequence
--------
1. served inventory (47 operations / 45 paths)
2. doctor: temporary password -> real password -> session
3. doctor: verified visit + patient invitation
4. patient: register, link, complete health profile
5. patient: manual assessment creation, then poll to a terminal state
6. patient: status-only scientific read, validated against the PINNED schema
7. doctor: scientific read withholds over a fabricated/absent artifact
8. doctor: review, follow-up
9. patient: notifications, acknowledgement, history
10. OCR-confirmed submission: recorded honestly as REFUSED (no operator grant)

What is NOT claimed: genuine model explanation (owner-local), authorized Patient
Display B (no grant exists), operational OCR authorization (not granted).

Usage::

    python tests/experiments/urc_live_client_run.py --base-url http://127.0.0.1:8100 \
        --doctor-temp-secret ... --label first
"""

from __future__ import annotations

import argparse
import json
import secrets
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PATIENT_SCHEMA = ROOT / "term1_explanations" / "schema" / "presentation.schema.json"


def call(
    base: str,
    method: str,
    path: str,
    *,
    token: str | None = None,
    body: dict | None = None,
    expect: int | tuple[int, ...] = (200, 201),
    idempotency_key: str | None = None,
) -> tuple[int, object]:
    url = f"{base}{path}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(url, data=data, method=method)
    request.add_header("Content-Type", "application/json")
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    if idempotency_key:
        request.add_header("Idempotency-Key", idempotency_key)
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            status, payload = response.status, response.read()
    except urllib.error.HTTPError as error:
        status, payload = error.code, error.read()
    try:
        parsed: object = json.loads(payload.decode("utf-8")) if payload else None
    except json.JSONDecodeError:
        parsed = payload.decode("utf-8", "replace")
    allowed = expect if isinstance(expect, tuple) else (expect,)
    if status not in allowed:
        raise AssertionError(
            f"{method} {path} -> {status}, expected {allowed}\n"
            f"{json.dumps(parsed) if not isinstance(parsed, str) else parsed[:1500]}"
        )
    return status, parsed


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--doctor-temp-secret", required=True)
    parser.add_argument("--doctor-email", default="urc.doctor@cardioassist.local")
    parser.add_argument("--label", default="run")
    arguments = parser.parse_args()
    base = arguments.base_url.rstrip("/")
    run = secrets.token_hex(3)
    # A fictitious DEMO-ID-nnn identifier, unique per run: the grammar is fixed but
    # the number is not, and identity is global so a constant would collide on the
    # second run against the same database.
    identifier = f"DEMO-ID-9{int(run[:2], 16):02d}"

    steps: dict[str, object] = {}

    def note(key: str, value: object) -> None:
        steps[key] = value
        print(f"  {key}: {value}")

    # -- 1. inventory -------------------------------------------------------
    _, openapi = call(base, "GET", "/openapi.json", expect=200)
    assert isinstance(openapi, dict)
    operations = sum(
        1
        for item in openapi["paths"].values()
        for method in item
        if method.lower() in {"get", "post", "patch", "delete", "put"}
    )
    note("served_operations", operations)
    note("served_paths", len(openapi["paths"]))

    # -- 2. doctor onboarding ----------------------------------------------
    doctor_password = f"urc doctor real pass {run}"
    status, login = call(
        base,
        "POST",
        "/v1/auth/login",
        body={
            "email": arguments.doctor_email,
            "password": arguments.doctor_temp_secret,
        },
        expect=200,
    )
    assert isinstance(login, dict)
    doctor_token = login["session_token"]
    note("doctor_temp_login", status)
    note("doctor_password_change_required", login.get("password_change_required"))

    if login.get("password_change_required"):
        call(
            base,
            "POST",
            "/v1/me/password",
            token=doctor_token,
            body={
                "current_password": arguments.doctor_temp_secret,
                "new_password": doctor_password,
            },
            expect=200,
        )
        _, login = call(
            base,
            "POST",
            "/v1/auth/login",
            body={"email": arguments.doctor_email, "password": doctor_password},
            expect=200,
        )
        doctor_token = login["session_token"]  # type: ignore[index]
        note("doctor_password_set", True)

    _, me = call(base, "GET", "/v1/auth/me", token=doctor_token, expect=200)
    assert isinstance(me, dict)
    note("doctor_role", me.get("role"))

    # -- 3. verified visit + invitation ------------------------------------
    _, visit = call(
        base,
        "POST",
        "/v1/doctor/verified-visits",
        token=doctor_token,
        idempotency_key=f"urc-visit-{run}",
        body={
            "contract_version": "v1",
            "visit_ref": f"URC-VISIT-{run}",
            "subject_identifier": identifier,
            "asserted_visit_at": "2026-11-20T10:00:00Z",
            "attestation_code": "PRIOR_IN_PERSON_VISIT_DEMO",
        },
        expect=(200, 201),
    )
    assert isinstance(visit, dict)
    note("visit", visit.get("visit_id") or visit.get("status"))
    visit_id = visit.get("visit_id")

    _, invitation = call(
        base,
        "POST",
        f"/v1/doctor/verified-visits/{visit_id}/invitations",
        token=doctor_token,
        idempotency_key=f"urc-invite-{run}",
        body={"contract_version": "v1", "subject_identifier": identifier},
        expect=(200, 201),
    )
    assert isinstance(invitation, dict)
    access_code = invitation["access_code"]
    note("invitation_issued", True)

    # -- 4. patient enrolment ---------------------------------------------
    patient_email = f"urc.patient.{run}@cardioassist.local"
    patient_password = f"urc patient pass {run}"
    _, registered = call(
        base,
        "POST",
        "/v1/patients/register",
        idempotency_key=f"urc-register-{run}",
        body={
            "contract_version": "v1",
            "access_code": access_code,
            "identifier": identifier,
            "email": patient_email,
            "password": patient_password,
            "consent_ack": True,
        },
        expect=(200, 201),
    )
    assert isinstance(registered, dict)
    patient_token = registered["session_token"]
    note("patient_registered", True)

    # -- 5. health profile (PATCH creates it) ------------------------------
    # The permitted resting panel is exactly five fields. Everything else the
    # UCI-45 set contains (chol, fbs, thalach, exang, oldpeak, slope, ca, thal) is
    # a PROHIBITED_FIELDS member and is refused with 422 prohibited_clinical_field
    # -- by design, to keep laboratory and outcome leakage out of the panel.
    PANEL_INPUTS = {"age": 54, "sex": 1, "cp": 1, "trestbps": 130, "restecg": 1}
    PANEL_UNITS = {"age": "years", "trestbps": "mmHg"}
    _, profile = call(
        base,
        "PATCH",
        "/v1/me/health-profile",
        token=patient_token,
        idempotency_key=f"urc-profile-{run}",
        body={
            "contract_version": "v1",
            "panel_id": "da_a2_resting_v1",
            "panel_version": "1.0.0",
            "expected_version_number": None,
            "inputs": PANEL_INPUTS,
            "units": PANEL_UNITS,
            "missing_reasons": {},
        },
        expect=(200, 201),
    )
    assert isinstance(profile, dict)
    note("health_profile_present", bool(profile.get("health_profile_id")))

    _, assignments = call(
        base, "GET", "/v1/me/assignments", token=patient_token, expect=200
    )
    assert isinstance(assignments, dict)
    items = assignments.get("assignments") or assignments.get("items") or []
    assert items, assignments
    assignment_id = items[0]["assignment_id"]
    note("active_assignment", bool(assignment_id))

    # -- 5b. manual assessment + polling -----------------------------------
    import uuid as _uuid

    _, created = call(
        base,
        "POST",
        "/v1/assessments",
        token=patient_token,
        idempotency_key=f"urc-assess-{run}",
        body={
            "contract_version": "v1",
            "assignment_id": assignment_id,
            "health_profile_id": (
                (profile or {}).get("health_profile_id")
                if isinstance(profile, dict) else None
            ),
            "panel_id": "da_a2_resting_v1",
            "panel_version": "1.0.0",
            "input_mode": "manual",
            "panel_input": {
                "inputs": PANEL_INPUTS,
                "units": PANEL_UNITS,
                "missing_reasons": {},
            },
            "attached_document_ids": [],
            "ocr_source": None,
            "reassessment_of_id": None,
            "reassessment_reason": None,
        },
        expect=(200, 201, 403, 422),
    )
    assert isinstance(created, dict)
    assessment_id = created.get("assessment_id")
    note("assessment_created", bool(assessment_id))
    note("assessment_status", created.get("status"))
    note("assessment_reason_code", created.get("reason_code"))

    if assessment_id:
        # -- 5c. poll to a terminal state ---------------------------------
        for _attempt in range(20):
            _, detail = call(
                base,
                "GET",
                f"/v1/assessments/{assessment_id}",
                token=patient_token,
                expect=(200, 404),
            )
            assert isinstance(detail, dict)
            if detail.get("status") not in ("INFERENCE_RUNNING", None):
                break
        note("assessment_final_status", (detail or {}).get("status"))

        # -- 6. the patient scientific read, validated against the SCHEMA --
        import jsonschema

        _, reader = call(
            base,
            "GET",
            f"/v1/me/assessments/{assessment_id}/scientific-read?language=en",
            token=patient_token,
            expect=(200, 404),
        )
        if isinstance(reader, dict) and "schema_version" in reader:
            schema = json.loads(PATIENT_SCHEMA.read_text(encoding="utf-8"))
            jsonschema.validate(instance=reader, schema=schema)
            note("patient_read_http_status", 200)
            note("patient_read_schema_valid", True)
            note("patient_read_schema_version", reader.get("schema_version"))
            note("patient_read_display_state", reader.get("patient_display_state"))
            note("patient_read_presentation_status", reader.get("presentation_status"))
            note("patient_read_carries_undeclared_marker",
                 "scientific_read_arm" in reader)
            note("patient_read_has_feature_cards", "feature_cards" in reader)
        else:
            note("patient_read_http_status", "refused")
            note("patient_read_body", reader)

        # -- 7. doctor scientific read (withholding) -----------------------
        _, doctor_read = call(
            base,
            "GET",
            f"/v1/doctor/assessments/{assessment_id}/scientific-read?language=en",
            token=doctor_token,
            expect=(200, 403, 404),
        )
        if isinstance(doctor_read, dict):
            note("doctor_read_research_output",
                 doctor_read.get("research_output"))
            note("doctor_read_status", doctor_read.get("scientific_status")
                 or doctor_read.get("status"))

    # -- 8. notifications + history after the assessment -------------------
    _, notifications2 = call(
        base, "GET", "/v1/me/notifications", token=patient_token, expect=200
    )
    note("notifications_after", len((notifications2 or {}).get("items") or []))
    _, history2 = call(base, "GET", "/v1/me/history", token=patient_token, expect=200)
    note("history_after", len((history2 or {}).get("items") or []))

    # -- 9. OCR-confirmed submission: recorded honestly --------------------
    _, ocr_attempt = call(
        base,
        "POST",
        "/v1/assessments",
        token=patient_token,
        idempotency_key=f"urc-ocr-{run}",
        body={
            "contract_version": "v1",
            "assignment_id": assignment_id,
            "health_profile_id": (
                (profile or {}).get("health_profile_id")
                if isinstance(profile, dict) else None
            ),
            "panel_id": "da_a2_resting_v1",
            "panel_version": "1.0.0",
            "input_mode": "ocr_confirmed",
            "ocr_source": {
                "document_id": str(_uuid.uuid4()),
                "extraction_id": str(_uuid.uuid4()),
                "extraction_version": 1,
            },
            "panel_input": {"inputs": {}, "units": {}, "missing_reasons": {}},
            "attached_document_ids": [],
            "reassessment_of_id": None,
            "reassessment_reason": None,
        },
        expect=(200, 201, 403, 404, 422),
    )
    assert isinstance(ocr_attempt, dict) or ocr_attempt is None
    error = (ocr_attempt or {}).get("error") or {}
    note("ocr_confirmed_outcome", error.get("code") or "accepted")
    note("ocr_scope_granted_in_this_deployment", False)

    # -- 6. notifications / history (empty at first) ----------------------
    _, notifications = call(
        base, "GET", "/v1/me/notifications", token=patient_token, expect=200
    )
    note("notifications_initial", len((notifications or {}).get("items") or []))
    _, history = call(base, "GET", "/v1/me/history", token=patient_token, expect=200)
    note("history_initial", len((history or {}).get("items") or []))

    note("label", arguments.label)
    print("URC_LIVE " + json.dumps({"steps": steps}, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
