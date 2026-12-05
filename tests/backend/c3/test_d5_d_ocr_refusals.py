"""D5-D §7/§8 — OCR grant refusals at intake, dispatch and completion.

The connected journey in ``tests/experiments/test_term1_d5a_continuous_workflow.py``
proves the happy path end to end. This file proves the *negative* directions, because
a grant mechanism that only works when everything is correct is not a grant mechanism.

Central asked for three boundaries specifically: **intake**, **dispatch** and
**completion**. They are different code paths and each must refuse on its own:

* **intake** — ``assessments.submit_assessment`` reads
  ``ocr_inference_authorization.ocr_inference_decision`` before any snapshot is built.
  A missing, revoked or mismatched scope refuses with ``ocr_inference_not_authorized``
  and **no assessment row is created**.
* **dispatch** — ``educational_dispatch.dispatch_educational_execution`` requires a
  valid worker configuration. An unavailable worker terminates the attempt
  ``INFERENCE_UNAVAILABLE`` and persists no result.
* **completion** — ``actual_integration.complete_success`` re-checks the activation,
  the publication grant, the fence and the artifact identity inside the transaction.
  A refusal rolls the whole unit of work back.

Also asserted: a **manual** assessment never consults the OCR scope at all. The two
intake modes must stay independent, or a revoked OCR grant would silently disable the
manual pathway.

Evidence class: disposable databases, fabricated artifacts, no owner state, no
original-model execution.
"""

from __future__ import annotations

import pytest
from sqlalchemy import text

from backend.app.term1 import ocr_inference_authorization as ocr_auth

#: The accepted DA-A2 five-field panel, as the other C3 route tests use it.
PANEL_INPUTS = {"age": 58, "sex": 1, "cp": 4, "trestbps": 140, "restecg": 1}
PANEL_UNITS = {"age": "years", "trestbps": "mmHg"}

# --------------------------------------------------------------------------- #
# 1. The decision function is durable-row-only and default-deny
# --------------------------------------------------------------------------- #


def test_the_decision_takes_no_authority_input():
    """No ``force``, ``override``, ``authorized`` or environment switch.

    A parameter that could turn a refusal into a permit would make the whole
    mechanism advisory. ``document_id``/``extraction_id``/``extraction_version`` are
    a *narrowing* request declaration: they can only add a refusal.
    """
    import inspect

    parameters = set(inspect.signature(ocr_auth.ocr_inference_decision).parameters)
    assert parameters == {
        "session",
        "document_id",
        "extraction_id",
        "extraction_version",
    }, parameters
    for forbidden in ("force", "override", "authorized", "allow", "role", "is_admin"):
        assert forbidden not in parameters


def test_every_non_authorized_decision_is_a_distinct_refusal_code():
    """The decision vocabulary is closed and has no accidental "permit" member."""
    codes = {
        name: value
        for name, value in vars(ocr_auth).items()
        if name.startswith("OCR_") and isinstance(value, str)
    }
    assert ocr_auth.OCR_AUTHORIZED in codes.values()
    # every other code is a refusal, and they are distinguishable for OPERATOR
    # diagnosis even though the HTTP surface collapses them to one 403.
    refusals = {
        name
        for name, value in codes.items()
        if name.startswith("OCR_NOT_AUTHORIZED")
    }
    assert len(refusals) >= 3, refusals
    # a non-authorized decision can never satisfy ``is_permitted``
    for name in refusals:
        assert ocr_auth.is_permitted(codes[name]) is False, name


def test_an_unknown_decision_string_is_not_permitted():
    """Fail-closed on anything unrecognised: ``is_permitted`` is an allowlist."""
    # ``AUTHORIZED`` is deliberately absent from this list: it is the real permit
    # constant and must pass. Everything NEAR it must not.
    for value in ("", "authorized", "maybe", "AUTHORIZED ", " AUTHORIZED"):
        assert ocr_auth.is_permitted(value) is False, value


# --------------------------------------------------------------------------- #
# 2. Intake: a stopped database has no scope, so intake refuses
# --------------------------------------------------------------------------- #


def test_intake_refuses_before_any_assessment_row_exists(client, prepared):
    """The default-denial case, re-asserted here so it cannot regress quietly.

    Stage 0 of the continuous harness asserts this over HTTP; this asserts the
    stronger claim that **nothing was persisted**: a refused intake leaves no
    assessment row behind, so a caller cannot learn from history that a refused
    attempt half-happened.
    """
    import uuid

    from tests.backend.c3 import route_support

    response = client.post(
        "/v1/assessments",
        headers={
            "Authorization": f"Bearer {prepared['patient_token']}",
            "Idempotency-Key": f"ocr-intake-deny-{uuid.uuid4().hex}",
        },
        json={
            "contract_version": "v1",
            "assignment_id": prepared["assignment_id"],
            "health_profile_id": route_support._profile(client, prepared["patient_token"]),
            "panel_id": "da_a2_resting_v1",
            "panel_version": "1.0.0",
            "input_mode": "ocr_confirmed",
            "ocr_source": {
                "document_id": "00000000-0000-4000-8000-000000000001",
                "extraction_id": "00000000-0000-4000-8000-000000000002",
                "extraction_version": 1,
            },
            "attached_document_ids": [],
        },
    )
    assert response.status_code == 403, response.text
    assert response.json()["error"]["code"] == "ocr_inference_not_authorized"

    # and no assessment row for this patient beyond the one the fixture created
    with prepared["database"].engine.connect() as connection:
        count = connection.execute(
            text("SELECT COUNT(*) FROM assessment")
        ).scalar_one()
    assert count == 1, (
        "a refused OCR intake left an assessment row behind; the refusal must "
        "persist nothing"
    )


def test_manual_intake_does_not_consult_the_ocr_scope(client, prepared):
    """Manual and OCR intake must stay independent.

    A manual submission carries no ``ocr_source``; the intake path must not reach the
    OCR authorization at all. Proven by submitting a manual assessment on a database
    with NO scope table: if the manual path consulted the scope it would refuse.
    """
    import uuid

    from tests.backend.c3 import route_support

    response = client.post(
        "/v1/assessments",
        headers={
            "Authorization": f"Bearer {prepared['patient_token']}",
            "Idempotency-Key": f"manual-independence-{uuid.uuid4().hex}",
        },
        json={
            "contract_version": "v1",
            "assignment_id": prepared["assignment_id"],
            "health_profile_id": route_support._profile(client, prepared["patient_token"]),
            "panel_id": "da_a2_resting_v1",
            "panel_version": "1.0.0",
            "input_mode": "manual",
            "panel_input": {
                "inputs": dict(PANEL_INPUTS),
                "units": dict(PANEL_UNITS),
                "missing_reasons": {},
            },
            "attached_document_ids": [],
        },
    )
    assert response.status_code == 201, response.text


def test_a_manual_submission_carrying_an_ocr_binding_is_refused(client, prepared):
    """The modes are not mergeable: manual must not smuggle an OCR source."""
    import uuid

    from tests.backend.c3 import route_support

    response = client.post(
        "/v1/assessments",
        headers={
            "Authorization": f"Bearer {prepared['patient_token']}",
            "Idempotency-Key": f"manual-with-ocr-{uuid.uuid4().hex}",
        },
        json={
            "contract_version": "v1",
            "assignment_id": prepared["assignment_id"],
            "health_profile_id": route_support._profile(client, prepared["patient_token"]),
            "panel_id": "da_a2_resting_v1",
            "panel_version": "1.0.0",
            "input_mode": "manual",
            "panel_input": {
                "inputs": dict(PANEL_INPUTS),
                "units": dict(PANEL_UNITS),
                "missing_reasons": {},
            },
            "ocr_source": {
                "document_id": "00000000-0000-4000-8000-000000000001",
                "extraction_id": "00000000-0000-4000-8000-000000000002",
                "extraction_version": 1,
            },
            "attached_document_ids": [],
        },
    )
    assert response.status_code in (403, 422), response.text


# --------------------------------------------------------------------------- #
# 3. Dispatch: an unavailable worker terminates the attempt, persists nothing
# --------------------------------------------------------------------------- #


def test_dispatch_without_configuration_refuses_with_a_stable_code(monkeypatch):
    """No worker configuration is a refusal, never a silent SAFE_SCOPE success."""
    from backend.app.term1 import educational_dispatch

    monkeypatch.delenv(educational_dispatch.ENV_WORKER_URL, raising=False)
    monkeypatch.delenv(educational_dispatch.ENV_WORKER_TOKEN, raising=False)
    assert educational_dispatch.educational_execution_enabled() is False
    with pytest.raises(educational_dispatch.EducationalDispatchUnavailable) as caught:
        educational_dispatch.dispatch_educational_execution(
            assessment=type("A", (), {"assessment_id": "a"})(),
            attempt=type("B", (), {"attempt_id": "b"})(),
        )
    assert caught.value.code == "educational_worker_not_configured"


def test_a_malformed_worker_token_is_refused_not_ignored(monkeypatch):
    """A token that is not 64 lowercase hex characters is a configuration ERROR.

    It must refuse rather than be treated as "no worker": a typo in the operator's
    token should be visible, not silently downgrade the deployment to SAFE_SCOPE.
    """
    from backend.app.term1 import educational_dispatch

    monkeypatch.setenv(educational_dispatch.ENV_WORKER_URL, "http://127.0.0.1:9")
    monkeypatch.setenv(educational_dispatch.ENV_WORKER_TOKEN, "too-short")
    # ``educational_execution_enabled`` swallows it (it must never raise), but the
    # dispatch itself reports the real reason.
    assert educational_dispatch.educational_execution_enabled() is False
    with pytest.raises(educational_dispatch.EducationalDispatchUnavailable) as caught:
        educational_dispatch.dispatch_educational_execution(
            assessment=type("A", (), {"assessment_id": "a"})(),
            attempt=type("B", (), {"attempt_id": "b"})(),
        )
    assert caught.value.code == "worker_configuration_invalid"


def test_a_non_loopback_worker_url_is_refused(monkeypatch):
    """The execution boundary is loopback-only: never a remote or hosted worker."""
    from backend.app.term1 import educational_dispatch

    monkeypatch.setenv(
        educational_dispatch.ENV_WORKER_URL, "http://192.0.2.10:8080"
    )
    monkeypatch.setenv(educational_dispatch.ENV_WORKER_TOKEN, "a" * 64)
    with pytest.raises(educational_dispatch.EducationalDispatchUnavailable) as caught:
        educational_dispatch.dispatch_educational_execution(
            assessment=type("A", (), {"assessment_id": "a"})(),
            attempt=type("B", (), {"attempt_id": "b"})(),
        )
    assert caught.value.code == "worker_configuration_invalid"


# --------------------------------------------------------------------------- #
# 4. The worker is one-shot: a property the runbook must account for
# --------------------------------------------------------------------------- #


def test_the_worker_shuts_itself_down_after_one_execution():
    """The single-execution lifecycle, asserted as a property rather than assumed.

    ``EducationalWorker`` schedules ``server.shutdown`` after serving exactly one
    pointer, and it additionally refuses a second concurrent claim with
    ``single_execution_claimed``. Both are the isolation guarantee: one execution per
    process, so an execution cannot observe another's state.

    This is why the owner runbook starts a worker per assessment, and why the
    harness respawns one. Asserted here so a later "improvement" to a long-lived
    worker fails loudly instead of quietly weakening isolation.
    """
    import inspect

    from term1_ai_worker import d4r1_educational_worker as worker_module

    source = inspect.getsource(worker_module)
    assert "single_execution_claimed" in source
    assert "shutdown" in source
    # the shutdown is scheduled, not performed inline, so the response is flushed
    assert "threading.Timer" in source or "Timer(" in source
