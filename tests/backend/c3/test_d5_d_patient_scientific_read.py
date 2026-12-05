"""D5-D §5 — the served patient scientific read: the two-arm union, over HTTP.

What these tests are for
------------------------
Central's §5 acceptance is not "a route exists". It is that the route serves the
**status-only presentation by default**, serves the **R2 scientific presentation only**
when a separately granted scope and verified durable evidence both hold, and cannot be
talked into arm B by anything the caller sends.

Evidence class: every row here is a disposable application-generated row, or the
explicitly fabricated C3 seed (``tests/backend/c3/sql_fixtures.py``). The original
model is never executed. Where the R2 arm is exercised, the result carries the
reviewed identity only inside this disposable database, to prove the seam carries it —
never to claim a real execution.

What is deliberately NOT asserted as PASS
-----------------------------------------
Arm B on a deployment without a Patient B grant is unreachable *by design*, so most
tests here assert the **default denial**. The grant path is exercised against a
disposable prepared-stage table, which proves the mechanism, not that a real operator
granted anything.
"""

from __future__ import annotations

import json
import uuid

import pytest
from sqlalchemy import text

from backend.app.term1 import patient_b_scope, patient_scientific_read

# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #


def _read(client, token, assessment_id, **params):
    return client.get(
        f"/v1/me/assessments/{assessment_id}/scientific-read",
        headers={"Authorization": f"Bearer {token}"},
        params=params,
    )


def _serialized(document) -> str:
    return json.dumps(document, sort_keys=True)


def _apply_scope_table(database) -> None:
    """Create the prepared-stage grant table on a DISPOSABLE database.

    Mirrors the candidate delta's DDL. This is the test-side equivalent of an operator
    applying the prepared candidate; it grants nothing by itself — a row must still be
    written, cross-bound to a pinned activation, which these tests do not fabricate
    when they are checking default denial.
    """
    with database.engine.begin() as connection:
        connection.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS a3_patient_b_grant (
                    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
                    scope_id TEXT NOT NULL,
                    state TEXT NOT NULL,
                    grant_id TEXT NOT NULL,
                    grant_sha256 TEXT NOT NULL,
                    reviewed_commit TEXT NOT NULL,
                    reviewed_tree TEXT NOT NULL,
                    deployment_id TEXT NOT NULL,
                    revocation_epoch INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    revoked_at TEXT
                )
                """
            )
        )


# --------------------------------------------------------------------------- #
# 1. The default: status-only, and nothing doctor-side
# --------------------------------------------------------------------------- #


def test_the_patient_read_serves_the_status_only_arm_by_default(client, prepared):
    """The 200 that matters most: an ordinary deployment answers arm A.

    A probe must be able to distinguish "route absent" from "route refusing", so this
    asserts a 200 with a real document — not a 404.
    """
    response = _read(client, prepared["patient_token"], prepared["assessment_id"])
    assert response.status_code == 200, response.text
    body = response.json()

    # Arm membership is judged by the discriminators the schema declares. The
    # former bespoke ``scientific_read_arm`` marker is gone: both authoritative
    # schemas are additionalProperties:false, so injecting it made the served body
    # unvalidatable by a strict client even though every boundary was correct.
    assert patient_scientific_read.arm_of(body) == patient_scientific_read.ARM_STATUS_ONLY
    assert "scientific_read_arm" not in _serialized(body)
    # Both arms are IBEE documents and both carry these two fields, so the honest
    # assertion is on their VALUES, not on the keys. Arm A says exactly what the
    # governance state is: Patient Display B is not authorized for this read.
    assert body["presentation_status"] == "PATIENT_DISPLAY_UNAUTHORIZED"
    assert body["patient_display_state"] == "STATUS_ONLY"
    # and the R2 arm's own markers must be absent
    assert body.get("schema_version") != (
        "cardioassist.term1.explanation_patient_b/v2"
    )
    assert body["presentation_status"] != "PATIENT_B_SCIENTIFIC_RESEARCH_PRESENTATION"


def test_the_status_only_arm_carries_no_doctor_payload(client, prepared):
    """Neither arm may leak the doctor projection or internal identifiers."""
    response = _read(client, prepared["patient_token"], prepared["assessment_id"])
    assert response.status_code == 200
    serialized = _serialized(response.json())
    for forbidden in (
        "research_output",
        "shap_json",
        "lime_json",
        "attempt_id",
        "worker_id",
        "fence_token",
        "model_id",
        "manifest_sha256",
        "bundle_dir_name",
        "calibrated_log_odds",
    ):
        assert forbidden not in serialized, forbidden


def test_the_default_arm_is_reachable_in_both_languages(client, prepared):
    """``en`` and ``ar-EG`` both serve, and ``ar-EG`` is right-to-left."""
    english = _read(
        client, prepared["patient_token"], prepared["assessment_id"], language="en"
    )
    arabic = _read(
        client, prepared["patient_token"], prepared["assessment_id"], language="ar-EG"
    )
    assert english.status_code == 200, english.text
    assert arabic.status_code == 200, arabic.text
    assert english.json()["language"] == "en"
    assert arabic.json()["language"] == "ar-EG"
    assert arabic.json()["direction"] == "rtl"
    assert english.json()["direction"] == "ltr"


def test_an_unsupported_language_is_refused_not_coerced(client, prepared):
    """A bogus locale must not silently fall back to English."""
    response = _read(
        client, prepared["patient_token"], prepared["assessment_id"], language="fr"
    )
    # 422 is the contract: ``validation_failed`` is catalogued at 422, and a bad
    # locale must not be reported as 404 ``assessment_not_found`` (which would
    # disguise a typo as an authorization failure).
    assert response.status_code == 422, response.text
    assert "scientific_read_arm" not in _serialized(response.json())


# --------------------------------------------------------------------------- #
# 2. Non-enumeration and role refusal
# --------------------------------------------------------------------------- #


def test_a_doctor_token_is_refused(client, prepared):
    """Only a patient may call the patient route."""
    response = _read(client, prepared["doctor_token"], prepared["assessment_id"])
    assert response.status_code in (403, 404), response.text
    assert "scientific_read_arm" not in _serialized(response.json())


def test_another_patient_gets_the_identical_answer_as_a_missing_assessment(
    client, prepared
):
    """The whole non-enumeration property, in one assertion pair.

    A second patient probing the first patient's assessment must receive byte-for-byte
    the same response as for an id that does not exist. If they differed, the route
    would be an existence oracle.
    """
    from tests.backend.c1 import factories

    # A second, fully independent patient chain on the same database. Reusing the
    # accepted C1/C2 factory keeps the construction identical to every other test.
    chain = factories.setup_doctor_with_invitation(
        client.app,
        client,
        doctor_email=f"other.doctor.{uuid.uuid4().hex[:8]}@cardioassist.local",
        doctor_name="Dr Other",
        visit_ref=f"DEMO-VISIT-OP-{uuid.uuid4().hex[:8]}",
        identifier=factories.DEMO_ID_B,
    )
    registered = factories.register_patient(
        client,
        chain["invitation"]["access_code"],
        identifier=factories.DEMO_ID_B,
        email=f"other.patient.{uuid.uuid4().hex[:8]}@cardioassist.local",
    )
    other_token = registered["session_token"]

    foreign = _read(client, other_token, prepared["assessment_id"])
    missing = _read(client, other_token, str(uuid.uuid4()))

    assert foreign.status_code == missing.status_code
    assert foreign.json() == missing.json()
    assert foreign.status_code in (403, 404)
    assert "scientific_read_arm" not in _serialized(foreign.json())


# --------------------------------------------------------------------------- #
# 3. The capability: unforgeable, exact-bound, and unmintable without a grant
# --------------------------------------------------------------------------- #


def test_the_capability_cannot_be_constructed_directly():
    """No public constructor. A caller cannot assert its own authorization."""
    with pytest.raises(TypeError):
        patient_b_scope.PatientBScopeCapability(
            object(),
            scope_id=patient_b_scope.SCOPE_ID,
            binding=("a", "s", "r"),
        )


def test_a_capability_refuses_a_different_binding():
    """Even a genuine capability is bound to ONE triple.

    Issued for patient A's assessment, it must refuse patient B's — the assertion is
    not a blanket "B is enabled" flag.
    """
    # Mint through the module-private seal, which only this test may do. That is
    # the point: no other holder exists, so a caller cannot fabricate one.
    minted = patient_b_scope.PatientBScopeCapability(
        patient_b_scope._SEAL,  # noqa: SLF001 - the test is the only other holder
        scope_id=patient_b_scope.SCOPE_ID,
        binding=("a1", "s1", "r1"),
    )
    # the exact binding passes
    assert minted.assert_patient_b_scope(
        assessment_id="a1", snapshot_id="s1", result_id="r1"
    ) is None
    # any other triple refuses
    for triple in (
        ("a2", "s1", "r1"),
        ("a1", "s2", "r1"),
        ("a1", "s1", "r2"),
    ):
        with pytest.raises(patient_b_scope.PatientBScopeRefused):
            minted.assert_patient_b_scope(
                assessment_id=triple[0], snapshot_id=triple[1], result_id=triple[2]
            )


def test_no_capability_is_issued_on_a_database_without_the_grant_table(c2_app):
    """Default denial at the mechanism, not just at the route."""
    from backend.app.term1.tx import read_transaction

    database = c2_app.state.database
    with read_transaction(database) as session:
        issued = patient_b_scope.issue_patient_b_capability(
            session, assessment_id="a", snapshot_id="s", result_id="r"
        )
    assert issued is None


def test_a_present_but_empty_grant_table_issues_nothing(c2_app, client, prepared):
    """The table existing is not the grant. A row must exist AND be live."""
    database = c2_app.state.database
    _apply_scope_table(database)
    from backend.app.term1.tx import read_transaction

    with read_transaction(database) as session:
        issued = patient_b_scope.issue_patient_b_capability(
            session,
            assessment_id=prepared["assessment_id"],
            snapshot_id="s",
            result_id="r",
        )
    assert issued is None

    # and the route still serves arm A -- judged by the discriminators the
    # authoritative schema actually declares, not by a bespoke marker.
    response = _read(client, prepared["patient_token"], prepared["assessment_id"])
    if response.status_code == 200:
        assert patient_scientific_read.arm_of(response.json()) == (
            patient_scientific_read.ARM_STATUS_ONLY
        )


def test_a_revoked_grant_row_issues_nothing(c2_app, prepared):
    """Revocation is effective at the next read."""
    database = c2_app.state.database
    _apply_scope_table(database)
    with database.engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO a3_patient_b_grant (singleton, scope_id, state, grant_id, "
                "grant_sha256, reviewed_commit, reviewed_tree, deployment_id, "
                "revocation_epoch, created_at, revoked_at) VALUES (1, :scope, 'REVOKED', "
                "'g', 'h', 'c', 't', 'd', 1, '2026-01-01T00:00:00Z', "
                "'2026-01-02T00:00:00Z')"
            ),
            {"scope": patient_b_scope.SCOPE_ID},
        )
    from backend.app.term1.tx import read_transaction

    with read_transaction(database) as session:
        issued = patient_b_scope.issue_patient_b_capability(
            session, assessment_id="a", snapshot_id="s", result_id="r"
        )
    assert issued is None


def test_a_granted_row_that_disagrees_with_the_activation_issues_nothing(
    c2_app, prepared
):
    """A non-null ``grant_id`` alone is never sufficient.

    The row must agree with the activation on every pin. Here the table exists and the
    row says GRANTED, but no activation is pinned on this disposable database, so the
    cross-binding fails — which is the correct, fail-closed outcome.
    """
    database = c2_app.state.database
    _apply_scope_table(database)
    with database.engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO a3_patient_b_grant (singleton, scope_id, state, grant_id, "
                "grant_sha256, reviewed_commit, reviewed_tree, deployment_id, "
                "revocation_epoch, created_at, revoked_at) VALUES (1, :scope, 'GRANTED', "
                "'g', 'h', 'c', 't', 'd', 1, '2026-01-01T00:00:00Z', NULL)"
            ),
            {"scope": patient_b_scope.SCOPE_ID},
        )
    from backend.app.term1.tx import read_transaction

    with read_transaction(database) as session:
        issued = patient_b_scope.issue_patient_b_capability(
            session, assessment_id="a", snapshot_id="s", result_id="r"
        )
    assert issued is None


# --------------------------------------------------------------------------- #
# 4. The request cannot select arm B
# --------------------------------------------------------------------------- #


def test_no_request_input_can_select_arm_b(client, prepared):
    """The parameter surface is closed.


    Every plausible "please give me B" request input is sent. Whatever the route does,
    it must not return arm B — because none of these reaches the authorization decision.
    """
    # Seeded with the plain read; every entry here is a RESPONSE body, never a
    # request parameter dict. (An earlier version seeded a parameter mapping, which
    # was invisible while the arm check only asked for a missing key, and became a
    # failure once arm membership was judged from the schema's discriminators.)
    attempts = []
    for params in (
        {"role": "admin"},
        {"patient_display_b": "true"},
        {"authorized": "true"},
        {"scope_id": patient_b_scope.SCOPE_ID},
        {"capability": "granted"},
        {"language": "en", "patient_display_b": "1"},
    ):
        response = _read(
            client, prepared["patient_token"], prepared["assessment_id"], **params
        )
        attempts.append(response.json() if response.status_code == 200 else {})

    plain = _read(client, prepared["patient_token"], prepared["assessment_id"])
    assert plain.status_code == 200, plain.text
    attempts.append(plain.json())

    for body in attempts:
        if body:
            assert (
                patient_scientific_read.arm_of(body)
                != patient_scientific_read.ARM_PATIENT_B
            ), body


def test_the_authorization_functions_take_no_request_or_flag():
    """The wiring cannot accept authority from a caller.

    A source-level guard: ``issue_patient_b_capability`` and
    ``read_patient_scientific`` must not grow a ``role``, ``authorized`` or
    ``capability`` parameter, which is how a request-supplied claim would enter.
    """
    import inspect

    for function in (
        patient_b_scope.issue_patient_b_capability,
        patient_scientific_read.read_patient_scientific,
    ):
        parameters = set(inspect.signature(function).parameters)
        for forbidden in (
            "role",
            "authorized",
            "authorization",
            "capability",
            "patient_display_b",
            "is_admin",
            "scope_id",
        ):
            assert forbidden not in parameters, (function.__name__, forbidden)


# --------------------------------------------------------------------------- #
# 5. The leakage guard on the wiring side
# --------------------------------------------------------------------------- #


def test_the_leakage_guard_catches_a_doctor_payload():
    """Prove the guard is live, not merely present.

    A wiring bug that put ``research_output`` into a patient document would be caught
    here rather than shipped.
    """
    with pytest.raises(patient_scientific_read.PatientLeakageRefused):
        patient_scientific_read._assert_no_private_leakage(  # noqa: SLF001
            {"feature_cards": [{"research_output": {"score": 1}}]}
        )
    with pytest.raises(patient_scientific_read.PatientLeakageRefused):
        patient_scientific_read._assert_no_private_leakage(  # noqa: SLF001
            {"attempt_id": "x"}
        )
    # and it passes a clean document
    patient_scientific_read._assert_no_private_leakage(  # noqa: SLF001
        {"schema_version": "v", "feature_cards": [{"feature_id": "age"}]}
    )


def test_the_guard_walks_nested_structures():
    """Depth must not hide a leak."""
    with pytest.raises(patient_scientific_read.PatientLeakageRefused):
        patient_scientific_read._assert_no_private_leakage(  # noqa: SLF001
            {"a": [{"b": {"c": [{"model_id": "m"}]}}]}
        )
