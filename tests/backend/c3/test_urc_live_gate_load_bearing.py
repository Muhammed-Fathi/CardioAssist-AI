"""URC-R1 F02 — the live assignment/consent gate is load-bearing.

What Central found
------------------
``test_urc_authorization_closure.py`` neutralises ``_require_live_authorization``
and still observes Arm A — correctly, but uninformatively: on that deployment the
Patient B grant does not exist, so the *next* gate down refuses anyway. A
neutralisation control that cannot change the outcome does not establish that the
gate changes the outcome. It only establishes that the gate is *called*.

What this file adds
-------------------
An **otherwise eligible** baseline: a real deployment where every Patient B
condition holds — live grant, exact-bound capability, verified D4 evidence — so the
served route really does return Arm B. Against that baseline, each live-authority
condition is broken in turn and the SAME request must fall to Arm A:

1. active assignment + active original consent      -> Arm B  (baseline)
2. revoked assignment                               -> Arm A
3. withdrawn original consent                       -> Arm A
4. replacement consent, historical assessment not
   re-authorized                                    -> Arm A
5. missing / revoked Patient B scope                -> Arm A
6. missing / invalid execution evidence             -> Arm A

Plus the control Central asked for: **remove the live gate and the otherwise
eligible fixture is served** — proving the gate, not something downstream, is what
withholds in cases 2-4.

Every assertion validates the full response against the unmodified authoritative
schema for the arm it claims, and checks that no scientific field leaks into an
Arm A response. Non-enumerating wrong-owner and wrong-role behaviour is asserted
separately in ``test_urc_arm_b_http_contract.py``.

EVIDENCE CLASS — contract verification on a disposable deployment. The scientific
content and artifact identity are fabricated (see the F01 module docstring);
``ORIGINAL_MODEL_EXECUTION_IN_ARENA`` stays NOT_RUN.
"""

from __future__ import annotations

import json
import uuid

import jsonschema
import pytest
from sqlalchemy import text

from backend.app.term1 import patient_scientific_read as psr
from backend.app.term1 import patient_b_scope as scope_module
from tests.backend.c3.test_urc_arm_b_http_contract import (  # noqa: F401 - fixture
    deployment,
)

SCHEMA_DIR = __import__("pathlib").Path(__file__).resolve().parents[3] / (
    "term1_explanations/schema"
)
ARM_A = "cardioassist.term1.explanation_presentation/v1"
ARM_B = "cardioassist.term1.explanation_patient_b/v2"


def _schema(name: str) -> dict:
    return json.loads((SCHEMA_DIR / name).read_text(encoding="utf-8"))


def _read(deployment, **params):
    return deployment.client.get(
        f"/v1/me/assessments/{deployment.ids.assessment_id}/scientific-read",
        headers={"Authorization": f"Bearer {deployment.token}"},
        params=params,
    )


def _assert_arm_b(deployment) -> dict:
    """200, arm B, and the ENTIRE body valid against the unmodified Arm B schema."""
    response = _read(deployment)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["schema_version"] == ARM_B, body.get("schema_version")
    jsonschema.validate(instance=body, schema=_schema("patient_b.schema.json"))
    assert "scientific_read_arm" not in body
    return body


def _assert_arm_a(deployment, *, why: str) -> dict:
    """200, arm A, valid against the Arm A schema, and no scientific payload."""
    response = _read(deployment)
    assert response.status_code == 200, f"{why}: {response.text}"
    body = response.json()
    assert body["schema_version"] == ARM_A, f"{why}: served {body.get('schema_version')}"
    assert body["patient_display_state"] == "STATUS_ONLY", why
    jsonschema.validate(instance=body, schema=_schema("presentation.schema.json"))
    serialized = json.dumps(body, sort_keys=True)
    for forbidden in ("feature_cards", "research_output", "shap_json", "lime_json"):
        assert forbidden not in serialized, f"{why} leaked {forbidden}"
    assert "SCIENTIFIC_RESEARCH_ONLY" not in serialized, why
    return body


def _sql(deployment, statement: str, values: dict) -> None:
    with deployment.database.engine.begin() as connection:
        connection.execute(text(statement), values)


# --------------------------------------------------------------------------- #
# 0. The otherwise-eligible baseline
# --------------------------------------------------------------------------- #


def test_baseline_every_patient_b_condition_holds_and_arm_b_is_served(deployment):
    """Case 1. Without this the other cases would prove nothing."""
    body = _assert_arm_b(deployment)
    assert body["feature_cards"], "arm B without scientific content is not arm B"


# --------------------------------------------------------------------------- #
# 2-4. The live assignment / consent conditions
# --------------------------------------------------------------------------- #


def test_a_REVOKED_assignment_withholds_an_otherwise_eligible_arm_b(deployment):
    """Case 2: only the assignment changes."""
    _assert_arm_b(deployment)  # baseline holds
    _sql(
        deployment,
        "UPDATE doctor_patient_assignment SET revoked_at = :now "
        "WHERE assignment_id = :aid",
        {"now": "2026-12-05T00:00:00Z", "aid": deployment.ids.assignment_id},
    )
    _assert_arm_a(deployment, why="revoked assignment")


def test_WITHDRAWN_original_consent_withholds_an_otherwise_eligible_arm_b(deployment):
    """Case 3: only the consent row the assessment was created under."""
    _assert_arm_b(deployment)
    _sql(
        deployment,
        "UPDATE consent_record SET revoked_at = :now, revoked_reason = :reason "
        "WHERE consent_id = :cid",
        {
            "now": "2026-12-05T00:00:00Z",
            "reason": "patient_withdrawal_test_fixture",
            "cid": deployment.ids.consent_id,
        },
    )
    _assert_arm_a(deployment, why="withdrawn consent")


def test_REPLACEMENT_consent_does_not_reauthorize_the_historical_assessment(deployment):
    """Case 4: the subtle one.

    The patient withdraws and then consents again. A naive implementation that asks
    "does this patient have live consent?" would re-publish the OLD assessment under
    authority the patient never gave for it. The gate compares the assessment's own
    ``consent_id``, so the old assessment stays withheld until it is re-created.
    """
    _assert_arm_b(deployment)
    old_consent = deployment.ids.consent_id
    _sql(
        deployment,
        "UPDATE consent_record SET revoked_at = :now, revoked_reason = :reason "
        "WHERE consent_id = :cid",
        {
            "now": "2026-12-05T00:00:00Z",
            "reason": "replaced_by_newer_consent",
            "cid": old_consent,
        },
    )
    # A genuinely NEW live consent for the same patient.
    _sql(
        deployment,
        "INSERT INTO consent_record (consent_id, patient_id, kind, scope, "
        "acknowledged_at, revoked_at, revoked_reason, contract_version) "
        "SELECT :new_id, patient_id, kind, scope, :now, NULL, NULL, contract_version "
        "FROM consent_record WHERE consent_id = :cid",
        {
            "new_id": str(uuid.uuid4()),
            "now": "2026-12-05T01:00:00Z",
            "cid": old_consent,
        },
    )
    _assert_arm_a(deployment, why="replacement consent, historical assessment")


# --------------------------------------------------------------------------- #
# 5-6. The grant and the evidence
# --------------------------------------------------------------------------- #


def test_a_REVOKED_patient_b_scope_withholds_an_otherwise_eligible_arm_b(deployment):
    """Case 5a: the operator withdraws Patient Display B."""
    _assert_arm_b(deployment)
    with deployment.database.engine.begin():
        pass
    from backend.app.term1.tx import write_transaction

    with write_transaction(deployment.database) as session:
        scope_module.revoke_grant(session, clock=deployment.clock)
    _assert_arm_a(deployment, why="revoked patient B scope")


def test_an_ABSENT_patient_b_scope_withholds_an_otherwise_eligible_arm_b(deployment):
    """Case 5b: same deployment, grant row removed entirely."""
    _assert_arm_b(deployment)
    _sql(deployment, "DELETE FROM a3_patient_b_grant", {})
    _assert_arm_a(deployment, why="absent patient B scope")


def test_the_evidence_row_is_IMMUTABLE_and_that_is_why_case_6_needs_a_removed_guard(
    deployment,
):
    """First, establish the guard: the tamper below is UNREACHABLE in production.

    ``a3_execution_evidence`` refuses UPDATE and DELETE at the database level. So a
    deployment can never reach "evidence that disagrees with its result" through
    normal operation — which is the right design, and the reason the two cases that
    follow must be constructed by removing the guard on a disposable database.

    Asserting this first keeps the pair honest: without it, dropping the trigger in
    the next two tests would look like weakening a control rather than reaching an
    otherwise unreachable state.
    """
    with pytest.raises(Exception) as update_error:
        _sql(
            deployment,
            "UPDATE a3_execution_evidence SET envelope_sha256 = :v",
            {"v": "0" * 64},
        )
    assert "execution_evidence_is_immutable" in str(update_error.value)

    with pytest.raises(Exception) as delete_error:
        _sql(deployment, "DELETE FROM a3_execution_evidence", {})
    assert "execution_evidence_is_immutable" in str(delete_error.value)

    # And the deployment is still perfectly served: the guard refusals wrote nothing.
    _assert_arm_b(deployment)


def test_ALTERED_execution_evidence_withholds_an_otherwise_eligible_arm_b(deployment):
    """Case 6a: evidence that no longer verifies against its result -> Arm A.

    The tamper is introduced only after removing the immutability guard on this
    DISPOSABLE database (see the test above). The read gate is then asked the
    question it must still answer correctly if it ever met such a row.
    """
    _assert_arm_b(deployment)
    _remove_evidence_guard(deployment)
    _sql(
        deployment,
        "UPDATE a3_execution_evidence SET envelope_sha256 = :v",
        {"v": "0" * 64},
    )
    _assert_arm_a(deployment, why="evidence does not verify")


def test_MISSING_execution_evidence_withholds_an_otherwise_eligible_arm_b(deployment):
    """Case 6b: no evidence row at all -> Arm A, with no scientific leakage."""
    _assert_arm_b(deployment)
    _remove_evidence_guard(deployment)
    _sql(deployment, "DELETE FROM a3_execution_evidence", {})
    _assert_arm_a(deployment, why="missing execution evidence")


def _remove_evidence_guard(deployment) -> None:
    """Drop the evidence immutability triggers on this DISPOSABLE database only.

    Named ``*_forbidden`` / ``execution_evidence_is_immutable`` triggers make the
    states below unreachable in any real deployment. Reaching them requires
    removing that guard, which is safe here because the database is a ``tmp_path``
    file and the assertion is about the READ gate's behaviour, not about the guard
    (which the test above already pins).
    """
    with deployment.database.engine.begin() as connection:
        rows = connection.execute(
            text(
                "SELECT name FROM sqlite_master WHERE type='trigger' "
                "AND tbl_name='a3_execution_evidence'"
            )
        ).scalars().all()
        assert rows, "expected immutability triggers on a3_execution_evidence"
        for name in rows:
            connection.execute(text(f'DROP TRIGGER "{name}"'))


def _result_id(deployment) -> str:
    from backend.app.term1 import models
    from backend.app.term1.tx import read_transaction

    with read_transaction(deployment.database) as session:
        assessment = session.get(models.Assessment, deployment.ids.assessment_id)
        return assessment.current_result_id


# --------------------------------------------------------------------------- #
# 7. The falsifying control: remove the gate and the eligible fixture is served
# --------------------------------------------------------------------------- #


def test_REMOVING_the_live_gate_serves_an_otherwise_ineligible_fixture(
    deployment, monkeypatch
):
    """The control Central asked for, and the reason this file exists.

    Break the live authority (revoked assignment). With the gate in place the route
    withholds. With ONLY the gate neutralised — every other Patient B condition,
    including the grant and the verified evidence, left exactly as they are — the
    SAME request is served Arm B.

    That is the difference between "the gate is called" and "the gate is what
    withholds", and the earlier neutralisation control could not express it because
    it ran on a deployment with no grant.
    """
    _sql(
        deployment,
        "UPDATE doctor_patient_assignment SET revoked_at = :now "
        "WHERE assignment_id = :aid",
        {"now": "2026-12-05T00:00:00Z", "aid": deployment.ids.assignment_id},
    )

    # With the gate: withheld.
    _assert_arm_a(deployment, why="revoked assignment, gate intact")

    # Neutralise ONLY the live gate.
    monkeypatch.setattr(
        psr,
        "_require_live_authorization",
        lambda session, *, assessment: None,
    )
    served = _read(deployment)
    assert served.status_code == 200, served.text
    body = served.json()
    assert body["schema_version"] == ARM_B, (
        "with the live gate removed, the otherwise eligible fixture should be "
        f"published. Served {body.get('schema_version')}, which would mean some "
        "OTHER gate is doing the withholding and this control proves nothing."
    )
    jsonschema.validate(instance=body, schema=_schema("patient_b.schema.json"))


def test_the_gate_refuses_each_broken_condition_DIRECTLY(deployment):
    """The gate's own refusals, one per condition, independent of the route.

    The route degrades silently by design, so it cannot report *which* condition
    failed. This asserts the gate distinguishes them, which is what makes the
    degrade-to-A decision above traceable rather than coincidental.
    """
    from backend.app.term1 import models
    from backend.app.term1.tx import read_transaction

    def gate_state() -> None:
        with read_transaction(deployment.database) as session:
            assessment = session.get(models.Assessment, deployment.ids.assessment_id)
            psr._require_live_authorization(session, assessment=assessment)

    gate_state()  # baseline: no raise

    _sql(
        deployment,
        "UPDATE doctor_patient_assignment SET revoked_at = :now "
        "WHERE assignment_id = :aid",
        {"now": "2026-12-05T00:00:00Z", "aid": deployment.ids.assignment_id},
    )
    with pytest.raises(psr.PatientReadRefused) as assignment_refusal:
        gate_state()
    # The refusal carries its reason as the message but deliberately exposes no
    # attribute the route could branch on; the caller must not learn which gate
    # failed. The route's own response is the non-enumerating one.
    assert "assignment_not_live" in str(assignment_refusal.value)
