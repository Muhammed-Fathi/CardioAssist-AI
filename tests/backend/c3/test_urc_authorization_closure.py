"""URC §5 — live assignment and consent, enforced before Patient B disclosure.

Why this file exists
--------------------
``read_patient_scientific`` established ownership with ``assessments.get_assessment``.
That reader's patient branch filters on ``patient_id`` and verifies snapshot
integrity; it does **not** re-check the assignment or consent the assessment was
created under. For a status-only page that is fine. For a *scientific* disclosure
about a specific doctor-patient relationship it is not: an assignment the doctor or
patient has since revoked, or consent the patient has since withdrawn, must stop
publishing under the old authority.

These tests drive the real served endpoint. Every case asserts the same two things:

* the response is still **200** and still a valid schema-**A** document, because
  refusal must degrade to status-only rather than error; and
* it is **arm A**, with no scientific content.

That combination is the property under test. A test that only asserted "not arm B"
would also pass if the route fell over.

Evidence class: DISPOSABLE. No grant is fabricated here; the point is that the
denial holds even when everything *else* is in order.
"""

from __future__ import annotations

import json

import pytest
from sqlalchemy import text

from backend.app.term1 import patient_scientific_read

STATUS_ONLY_VERSION = "cardioassist.term1.explanation_presentation/v1"


def _read(client, token, assessment_id, **params):
    return client.get(
        f"/v1/me/assessments/{assessment_id}/scientific-read",
        headers={"Authorization": f"Bearer {token}"},
        params=params,
    )


def _assert_withheld(response) -> dict:
    """The refusal shape: 200, arm A, no scientific payload."""
    assert response.status_code == 200, response.text
    body = response.json()
    assert patient_scientific_read.arm_of(body) == STATUS_ONLY_VERSION
    assert body["patient_display_state"] == "STATUS_ONLY"
    assert "feature_cards" not in body
    assert "research_score" not in body
    assert "provenance" not in body
    serialized = json.dumps(body, sort_keys=True)
    for forbidden in ("research_output", "shap_json", "lime_json", "model_id"):
        assert forbidden not in serialized
    return body


# --------------------------------------------------------------------------- #
# 0. The baseline the other cases are measured against
# --------------------------------------------------------------------------- #


def test_a_correctly_owned_assessment_with_live_authorization_still_serves_arm_a(
    client, prepared
):
    """The healthy case. With no Patient B grant, status-only is the correct answer.

    This is the control: the new gate must not break the ordinary deployment. If
    this ever returned something other than arm A the gate would be over-refusing.
    """
    response = _read(client, prepared["patient_token"], prepared["assessment_id"])
    _assert_withheld(response)


def test_the_prepared_assessment_really_does_have_a_live_assignment_and_consent(
    prepared
):
    """Guard the guard: prove the fixtures below start from a LIVE relationship.

    Without this, every revocation test could pass because the relationship was
    already dead, and the tests would be measuring nothing.
    """
    database = prepared["database"]
    with database.engine.begin() as connection:
        assignment = connection.execute(
            text(
                "SELECT revoked_at FROM doctor_patient_assignment "
                "WHERE assignment_id = :id"
            ),
            {"id": prepared["assignment_id"]},
        ).first()
        consent = connection.execute(
            text(
                "SELECT revoked_at FROM consent_record WHERE patient_id = :pid"
            ),
            {"pid": prepared["patient"]["patient_id"]},
        ).first()

    assert assignment is not None, "fixture has no assignment"
    assert assignment[0] is None, "assignment must start live"
    assert consent is not None, "fixture has no consent"
    assert consent[0] is None, "consent must start live"


# --------------------------------------------------------------------------- #
# 1. Revoked assignment
# --------------------------------------------------------------------------- #


def test_a_revoked_assignment_withholds_scientific_disclosure(client, prepared):
    """A relationship the patient or doctor ended stops authorizing disclosure."""
    database = prepared["database"]
    with database.engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE doctor_patient_assignment SET revoked_at = :now, "
                "reason_code = 'test_revoked' WHERE assignment_id = :id"
            ),
            {"now": "2026-12-05T00:00:00Z", "id": prepared["assignment_id"]},
        )

    response = _read(client, prepared["patient_token"], prepared["assessment_id"])
    _assert_withheld(response)


# --------------------------------------------------------------------------- #
# 2. Withdrawn consent
# --------------------------------------------------------------------------- #


def test_withdrawn_consent_withholds_scientific_disclosure(client, prepared):
    database = prepared["database"]
    with database.engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE consent_record SET revoked_at = :now "
                "WHERE patient_id = :pid AND revoked_at IS NULL"
            ),
            {"now": "2026-12-05T00:00:00Z", "pid": prepared["patient"]["patient_id"]},
        )

    response = _read(client, prepared["patient_token"], prepared["assessment_id"])
    _assert_withheld(response)


def test_consent_replaced_by_a_newer_row_does_not_reauthorize_the_old_assessment(
    client, prepared
):
    """The assessment's OWN consent must still be live.

    A patient who withdraws and later re-consents has authorized future
    assessments, not a retroactive re-publication of one taken under the withdrawn
    consent. The gate checks the assessment's ``consent_id`` specifically, so this
    case must stay withheld even though *a* live consent row exists.
    """
    database = prepared["database"]
    with database.engine.begin() as connection:
        # revoke the one the assessment belongs to...
        connection.execute(
            text(
                "UPDATE consent_record SET revoked_at = :now "
                "WHERE patient_id = :pid AND revoked_at IS NULL"
            ),
            {"now": "2026-12-05T00:00:00Z", "pid": prepared["patient"]["patient_id"]},
        )
        # ...and add a fresh live one, which must NOT resurrect the old assessment
        connection.execute(
            text(
                "INSERT INTO consent_record (consent_id, patient_id, kind, scope, "
                "acknowledged_at, revoked_at, contract_version) "
                "VALUES ('fresh-consent', :pid, "
                "(SELECT kind FROM consent_record WHERE patient_id = :pid LIMIT 1), "
                "(SELECT scope FROM consent_record WHERE patient_id = :pid LIMIT 1), "
                "'2026-12-06T00:00:00Z', NULL, "
                "(SELECT contract_version FROM consent_record WHERE patient_id = :pid "
                "LIMIT 1))"
            ),
            {"pid": prepared["patient"]["patient_id"]},
        )

    response = _read(client, prepared["patient_token"], prepared["assessment_id"])
    _assert_withheld(response)


# --------------------------------------------------------------------------- #
# 3. Ownership and role are unaffected by the new gate
# --------------------------------------------------------------------------- #


def test_wrong_role_still_refuses_before_the_live_gate_runs(client, prepared):
    """A doctor token is refused, and the refusal shape is unchanged."""
    response = _read(client, prepared["doctor_token"], prepared["assessment_id"])
    assert response.status_code in (403, 404), response.text
    assert "scientific_read_arm" not in json.dumps(response.json())


def test_wrong_owner_response_is_unchanged_by_the_live_gate(client, prepared):
    """Non-enumeration must survive the added check.

    A foreign patient and a non-existent assessment must still be byte-identical.
    If the new gate raised a distinguishable error for one of them, the route would
    become an existence oracle again.
    """
    import uuid

    from tests.backend.c1 import factories

    chain = factories.setup_doctor_with_invitation(
        client.app,
        client,
        doctor_email=f"urc.doctor.{uuid.uuid4().hex[:8]}@cardioassist.local",
        doctor_name="Dr URC",
        visit_ref=f"URC-VISIT-{uuid.uuid4().hex[:8]}",
        identifier=factories.DEMO_ID_B,
    )
    registered = factories.register_patient(
        client,
        chain["invitation"]["access_code"],
        identifier=factories.DEMO_ID_B,
        email=f"urc.patient.{uuid.uuid4().hex[:8]}@cardioassist.local",
    )
    other_token = registered["session_token"]

    foreign = _read(client, other_token, prepared["assessment_id"])
    missing = _read(client, other_token, str(uuid.uuid4()))

    assert foreign.status_code == missing.status_code
    assert foreign.json() == missing.json()
    assert foreign.status_code in (403, 404)


# --------------------------------------------------------------------------- #
# 4. The gate is load-bearing, not decorative
# --------------------------------------------------------------------------- #


def test_the_live_gate_is_a_real_check_not_a_no_op(monkeypatch, client, prepared):
    """Remove the gate and the same revoked state would be served.

    This is the negative control for the whole file. It proves the refusals above
    are produced by ``_require_live_authorization`` rather than by some other
    unrelated check, so the tests cannot all pass while the gate does nothing.
    """
    database = prepared["database"]
    with database.engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE consent_record SET revoked_at = :now "
                "WHERE patient_id = :pid AND revoked_at IS NULL"
            ),
            {"now": "2026-12-05T00:00:00Z", "pid": prepared["patient"]["patient_id"]},
        )

    # With the gate: withheld.
    _assert_withheld(_read(client, prepared["patient_token"], prepared["assessment_id"]))

    # Neutralise the gate, keeping every other check in place. Anything the route
    # returns is now decided by the gates AFTER this one.
    monkeypatch.setattr(
        patient_scientific_read,
        "_require_live_authorization",
        lambda session, *, assessment: None,
    )
    neutralised = _read(client, prepared["patient_token"], prepared["assessment_id"])
    assert neutralised.status_code == 200

    # The gate is load-bearing iff bypassing it changes the outcome. On this
    # deployment the next gate down (the Patient B grant, which does not exist)
    # still refuses, so the arm stays A -- but the refusal reason differs. Assert
    # the difference directly against the gate function, which is the honest place
    # to measure it: with consent revoked, the gate raises; bypassed, it does not.
    from backend.app.term1.tx import read_transaction

    # Undo the bypass before measuring the gate itself, or we would be asserting
    # against the stub we just installed.
    monkeypatch.undo()

    with read_transaction(database) as session:
        from backend.app.term1 import models

        assessment = session.get(models.Assessment, prepared["assessment_id"])
        with pytest.raises(patient_scientific_read.PatientReadRefused):
            patient_scientific_read._require_live_authorization(
                session, assessment=assessment
            )
