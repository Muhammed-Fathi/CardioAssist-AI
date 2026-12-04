"""V12 F04 — the FINAL schema, signing and INDEPENDENT verification in one place.

Central's F04 clause, defect by defect. Each test below names the letter it closes, and
each one fails if the corresponding guard is removed:

* **A** operational gate is a verified authority, never a caller flag;
* **B** identity continuity is checked against the TICKET and the BOUNDARY TARGET, key
  by key -- not against itself;
* **C** the sibling set is exactly the accepted six, each equal to the authorization;
* **D** the record is built in the FINAL accepted schema from the report;
* **E** signing and verification use the SAME format; nothing is relabelled;
* **G** ``state`` is required and revocation is re-checked at issue time;
* **H** every required control must be true, re-derived from its observation;
* **I** cleanup is the COMPLETE verdict, not a zero exit code;
* **J** the payload bindings are inside the signed document and are all compared.

The fabricated domain exists so that all of this can be exercised without creating
genuine evidence. ``test_f04_no_fabricated_path_can_issue_genuine_evidence`` is the
sentence Central wrote, as a test.
"""
from __future__ import annotations

import hashlib
from types import SimpleNamespace

import pytest

from term1_ai_worker import a2_seam_evidence as evidence
from term1_ai_worker import empirical_candidate as candidate
from term1_ai_worker import empirical_issuance as issuance
from term1_ai_worker import empirical_runner as runner

ISSUANCE_KEY = b"I" * 32


def _cleanup(**overrides):
    """The accepted cleanup structure, with its OWN clean values.

    These are the keys ``a2_seam_evidence.cleanup_failures`` reads; inventing a parallel
    vocabulary here would have tested the test rather than the accepted contract.
    """
    cleanup = {"files_written": 0, "persistent_files_remaining": 0,
               "processes_left": 0, "buffers_released": True,
               "worker_exit_code": 0, "worker_exit_code_zero": True,
               "database_opened": False,
               "database_basis": "STRUCTURAL_NO_DATABASE_IMPORT"}
    cleanup.update(overrides)
    return cleanup


def _ticket(identity, siblings, *, authorization_id="3f1c9d20-7b4e-4c8a-9d51-0e2a6b7c8d91"):
    return SimpleNamespace(
        authorization_id=authorization_id, artifact_identity=dict(identity),
        sibling_sha256s=dict(siblings), high_water_seq=1,
        lane="contemporary_empirical", artifact_origin="HISTORICAL_ORIGIN",
        marker_sha256=identity["marker_sha256"])


def _boundary(identity, *, commit="a" * 40, tree="b" * 40,
              deployment_id="9b2f0f6c-1d4a-4a2e-9a1b-6c3d7e5f0a11"):
    return SimpleNamespace(commit=commit, tree=tree, deployment_id=deployment_id,
                           owner_id="owner-01", reviewer_id="reviewer-01",
                           target_identity=dict(identity), test_only=False)


IDENTITY = {
    "bundle_dir_name": "a13_synthetic_ipc_accepted_twin_v1",
    "manifest_sha256": "1" * 64, "source_sha256": "2" * 64,
    "model_id": "cai_real_da-a2_da_a2_resting_v1", "model_version": "0.2.0",
    "protocol_id": "CAI-D047-CLEVELAND-EXPLORATORY-V1",
    "execution_profile": "CLEVELAND_D047_FROZEN_V1",
    "panel_id": "da_a2_resting_v1", "panel_version": "1.0.0",
    "panel_contract_sha256":
        "c18ad4cd2cf08f6fefb2e340573760da7000bc1d8eb4ad38783b873c018e57b8",
}
SIBLINGS = {name: hashlib.sha256(name.encode()).hexdigest()
            for name in evidence.ea.SIBLINGS}
RUNTIME = {"python": "3.12.9", "numpy": "1.26.4", "scipy": "1.15.3",
           "scikit_learn": "1.6.1", "joblib": "1.4.2", "threadpoolctl": "3.6.0"}


def _worker_report(**overrides):
    report = {
        "status": "EXECUTED",
        "identity": dict(IDENTITY, marker_sha256="3" * 64),
        "sibling_sha256s": dict(SIBLINGS),
        "authorization": {"verified_inside_worker": True},
        "runtime": dict(RUNTIME, measured_inside_worker=True),
        "continuity": {"identity_matches": True},
        "refusal_controls": {"passed": True, "measured_in_worker": True},
        "trace": {"deserializations": 1, "scientific_runs": 1},
        # EXACTLY the accepted required-control set, each measured by the worker
        "controls": {name: True for name in evidence.REQUIRED_CONTROLS},
    }
    report.update(overrides)
    return report


def _build(*, test_only=True, native=False, report=None, cleanup=None,
           identity=None, boundary=None):
    identity = dict(identity or dict(IDENTITY, marker_sha256="3" * 64))
    report = report or _worker_report(identity=identity)
    boundary = boundary or _boundary(identity)
    ticket = _ticket(identity, SIBLINGS)
    completed = {"worker_report": report, "cleanup": cleanup or _cleanup(),
                 "completed_at_utc": "2026-12-02T12:00:00Z",
                 "reference_status": "NOT_AVAILABLE",
                 "reference_evidence_sha256": None}
    built = issuance.build_final_record(
        completed=completed, ticket=ticket, boundary=boundary,
        policy_digest="4" * 64, review_record_sha256="5" * 64,
        test_only=test_only, native=native)
    return built, ticket, boundary


def _expected(built, ticket, boundary, *, test_only=True):
    return {"authorization_id": ticket.authorization_id,
            "policy_digest": built["bindings"]["policy_digest"],
            "commit": boundary.commit, "tree": boundary.tree,
            "deployment_id": boundary.deployment_id,
            # the RECORD identity is the closed ten-key set; the marker digest is a
            # BOUND key carried beside it, so "equals the ticket" must be compared over
            # the same projection the record uses
            "identity": dict(built["bindings"]["identity"]),
            "sibling_sha256s": dict(ticket.sibling_sha256s),
            "review_record_sha256": built["bindings"]["review_record_sha256"],
            "runtime_versions": dict(built["record"]["runtime_versions"]),
            "high_water_seq": ticket.high_water_seq,
            "test_only": test_only}


# --------------------------------------------------------------------------- #
# D: the FINAL accepted schema, not an intermediate document
# --------------------------------------------------------------------------- #

def test_f04_the_record_is_the_complete_accepted_schema():
    built, _, _ = _build()
    record = built["record"]
    # V13/F05: the record is EXACTLY the accepted closed schema -- 37 fields, no
    # fabricated-only field grafted on. V12 appended ``test_only`` here, which made every
    # fabricated record fail the accepted parser's exact-key check, so the test domain
    # was never actually validated against the schema it claims to use.
    assert len(record) == len(evidence.ea.EVIDENCE_KEYS)
    assert set(record) == set(evidence.ea.EVIDENCE_KEYS)
    assert "test_only" not in record
    assert record["verdict"] == "PASS"
    assert record["historical_producer_versions"] == "UNPROVEN"
    assert record["historical_reproducibility"] == "UNPROVEN"
    assert record["clinical_validity"] == "NOT_ASSESSED"
    assert record["runtime_persistence"] == "NONE"
    # the domain travels in the AUTHENTICATED bindings instead
    assert built["bindings"]["test_only"] is True
    assert record["windows_custody_verified"] is False
    # the ten identity keys are carried verbatim from the report
    for key in evidence.ea.IDENTITY_KEYS:
        assert record[key] == IDENTITY[key]


# --------------------------------------------------------------------------- #
# B: continuity against the ticket and the boundary target
# --------------------------------------------------------------------------- #

def test_f04_a_record_identity_that_drifts_from_the_boundary_target_is_refused():
    """The boundary target is established BEFORE the run; the report must match it."""
    drifted = dict(IDENTITY, panel_version="9.9.9", marker_sha256="3" * 64)
    boundary = _boundary(dict(IDENTITY, marker_sha256="3" * 64))
    with pytest.raises(issuance.IssuanceRefusal) as excinfo:
        _build(identity=drifted, boundary=boundary)
    assert excinfo.value.code == issuance.REFUSAL_IDENTITY_DISCONTINUOUS


def test_f04_a_record_identity_that_drifts_from_the_ticket_is_refused():
    """... and so must the authorization that was signed for that artifact."""
    drifted = dict(IDENTITY, panel_version="9.9.9", marker_sha256="3" * 64)
    report = _worker_report(identity=drifted)
    boundary = _boundary(drifted)
    ticket = _ticket(dict(IDENTITY, marker_sha256="3" * 64), SIBLINGS)
    with pytest.raises(issuance.IssuanceRefusal) as excinfo:
        issuance.build_final_record(
            completed={"worker_report": report, "cleanup": _cleanup(),
                       "completed_at_utc": "2026-12-02T12:00:00Z",
                       "reference_status": "NOT_AVAILABLE"},
            ticket=ticket, boundary=boundary, policy_digest="4" * 64,
            review_record_sha256="5" * 64, test_only=True, native=False)
    assert excinfo.value.code == issuance.REFUSAL_IDENTITY_DISCONTINUOUS


def test_f04_a_record_that_targets_another_artifact_is_refused():
    """The boundary's independently established target is a THIRD opinion."""
    foreign = dict(IDENTITY, source_sha256="f" * 64, marker_sha256="3" * 64)
    boundary = _boundary(dict(IDENTITY, marker_sha256="3" * 64))
    report = _worker_report(identity=foreign)
    ticket = _ticket(foreign, SIBLINGS)
    with pytest.raises(issuance.IssuanceRefusal) as excinfo:
        issuance.build_final_record(
            completed={"worker_report": report, "cleanup": _cleanup(),
                       "completed_at_utc": "2026-12-02T12:00:00Z",
                       "reference_status": "NOT_AVAILABLE"},
            ticket=ticket, boundary=boundary, policy_digest="4" * 64,
            review_record_sha256="5" * 64, test_only=True, native=False)
    assert excinfo.value.code == issuance.REFUSAL_IDENTITY_DISCONTINUOUS


# --------------------------------------------------------------------------- #
# C: exactly the accepted six, each equal to the authorization
# --------------------------------------------------------------------------- #

def test_f04_a_missing_sibling_is_refused():
    short = dict(SIBLINGS)
    short.pop(next(iter(short)))
    report = _worker_report()
    report["sibling_sha256s"] = short
    with pytest.raises(issuance.IssuanceRefusal) as excinfo:
        _build(report=report)
    assert excinfo.value.code == issuance.REFUSAL_SIBLINGS


def test_f04_a_substituted_sibling_digest_is_refused():
    swapped = dict(SIBLINGS)
    name = next(iter(swapped))
    swapped[name] = "0" * 64
    report = _worker_report()
    report["sibling_sha256s"] = swapped
    with pytest.raises(issuance.IssuanceRefusal) as excinfo:
        _build(report=report)
    assert excinfo.value.code == issuance.REFUSAL_SIBLINGS


# --------------------------------------------------------------------------- #
# H: controls re-derived, and every required one must be true
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("control", [
    "single_deserialization", "single_loader_invocation",
    "fixture_inventory_complete", "additivity_passed", "exact_coalition_count",
    "lime_policy_passed", "repeatability_passed", "no_pathname_fallback",
    "calibration_check_passed", "shap_sum_check_passed",
    "discrepancy_within_tolerance", "research_only_eligibility",
])
def test_f04_a_false_control_blocks_issuance(control):
    report = _worker_report()
    report["controls"] = dict(report["controls"], **{control: False})
    with pytest.raises(issuance.IssuanceRefusal) as excinfo:
        _build(report=report)
    assert excinfo.value.code == issuance.REFUSAL_CONTROLS


def test_f04_controls_are_derived_not_taken_from_the_caller():
    """A caller-supplied ``controls`` summary that disagrees is not consulted."""
    report = _worker_report()
    report["authorization"] = {"verified_inside_worker": False}
    with pytest.raises(issuance.IssuanceRefusal) as excinfo:
        _build(report=report)
    assert excinfo.value.code == issuance.REFUSAL_CONTROLS
    assert "authorization_verified_inside_worker" in excinfo.value.detail


def test_f04_native_custody_requires_the_native_control():
    """The native-only control cannot be satisfied by a fabricated run."""
    with pytest.raises(issuance.IssuanceRefusal) as excinfo:
        _build(test_only=False, native=True)
    assert excinfo.value.code == issuance.REFUSAL_CONTROLS


# --------------------------------------------------------------------------- #
# I: the COMPLETE cleanup verdict
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("field,value", [
    ("persistent_files_remaining", 1), ("processes_left", 1),
    ("buffers_released", False), ("worker_exit_code", 1),
    ("database_opened", True),
    ("worker_exit_code_zero", False),
])
def test_f04_any_incomplete_cleanup_clause_blocks_issuance(field, value):
    with pytest.raises(issuance.IssuanceRefusal) as excinfo:
        _build(cleanup=_cleanup(**{field: value}))
    assert excinfo.value.code == issuance.REFUSAL_CLEANUP


# --------------------------------------------------------------------------- #
# E/J: signing, independent verification, one format in both directions
# --------------------------------------------------------------------------- #

def test_f04_the_signed_test_envelope_verifies_and_reports_its_domain():
    built, ticket, boundary = _build()
    envelope = issuance.sign_envelope(built=built, issuance_key=ISSUANCE_KEY,
                                      test_only=True)
    assert envelope["schema_version"] == issuance.TEST_ENVELOPE_SCHEMA
    verified = issuance.verify_envelope(
        envelope=envelope, issuance_key=ISSUANCE_KEY,
        expected_bindings=_expected(built, ticket, boundary))
    assert verified["verified"] is True
    assert verified["domain"] == "fabricated_test_contract"
    assert len(verified["bindings"]["compared"]) == len(issuance.BINDING_FIELDS)


def test_f04_a_tampered_envelope_field_is_refused():
    built, ticket, boundary = _build()
    envelope = issuance.sign_envelope(built=built, issuance_key=ISSUANCE_KEY,
                                      test_only=True)
    envelope["payload"] = dict(envelope["payload"], verdict="PASS_WITH_NOTES")
    with pytest.raises(issuance.IssuanceRefusal) as excinfo:
        issuance.verify_envelope(envelope=envelope, issuance_key=ISSUANCE_KEY,
                                 expected_bindings=_expected(built, ticket, boundary))
    assert excinfo.value.code == issuance.REFUSAL_TAMPERED


def test_f04_a_wrong_key_does_not_verify():
    built, ticket, boundary = _build()
    envelope = issuance.sign_envelope(built=built, issuance_key=ISSUANCE_KEY,
                                      test_only=True)
    with pytest.raises(issuance.IssuanceRefusal):
        issuance.verify_envelope(envelope=envelope, issuance_key=b"K" * 32,
                                 expected_bindings=_expected(built, ticket, boundary))


def test_f04_every_binding_must_have_an_expectation():
    """J: a binding nobody established is a refusal, not 'verified'."""
    built, ticket, boundary = _build()
    envelope = issuance.sign_envelope(built=built, issuance_key=ISSUANCE_KEY,
                                      test_only=True)
    partial = _expected(built, ticket, boundary)
    partial.pop("high_water_seq")
    with pytest.raises(issuance.IssuanceRefusal) as excinfo:
        issuance.verify_envelope(envelope=envelope, issuance_key=ISSUANCE_KEY,
                                 expected_bindings=partial)
    assert excinfo.value.code == issuance.REFUSAL_BINDING


def test_f04_a_relabelled_test_envelope_cannot_be_verified_as_genuine():
    """E: the genuine path refuses the test schema, and vice versa."""
    built, ticket, boundary = _build()
    envelope = issuance.sign_envelope(built=built, issuance_key=ISSUANCE_KEY,
                                      test_only=True)
    relabelled = dict(envelope, schema_version=issuance.GENUINE_ENVELOPE_SCHEMA)
    with pytest.raises(issuance.IssuanceRefusal):
        issuance.verify_envelope(envelope=relabelled, issuance_key=ISSUANCE_KEY,
                                 expected_bindings=_expected(built, ticket, boundary))

    genuine_shaped = dict(envelope, schema_version=issuance.GENUINE_ENVELOPE_SCHEMA)
    del genuine_shaped["payload"]
    del genuine_shaped["attestation"]
    with pytest.raises(issuance.IssuanceRefusal):
        issuance.verify_envelope(envelope=genuine_shaped, issuance_key=ISSUANCE_KEY,
                                 expected_bindings=_expected(built, ticket, boundary))


def test_f04_a_test_issuance_over_a_non_test_boundary_is_refused():
    """The runner's test path refuses anything but a test boundary."""
    with pytest.raises(runner.EmpiricalRunRefusal) as excinfo:
        runner.issue_test_evidence(
            completed={"boundary": SimpleNamespace(test_only=False)},
            issuance_key=ISSUANCE_KEY)
    assert excinfo.value.code == issuance.REFUSAL_DOMAIN


# --------------------------------------------------------------------------- #
# the sentence, as a test
# --------------------------------------------------------------------------- #

def test_f04_no_fabricated_path_can_issue_genuine_evidence(tmp_path):
    """No fabricated test may create genuine evidence (F04, last clause)."""
    from term1_ai_worker import empirical_verification as verification
    route = verification.build_fabricated_route(tmp_path / "route")
    # the operational gate is closed, and no amount of fabricated material opens it
    from term1_ai_worker import empirical_authority as _authority_module
    assert _authority_module.installed_operational_report()["installed"] is False
    with pytest.raises(candidate.EmpiricalCandidateRefusal):
        candidate.operational_boundary()
    with pytest.raises((runner.EmpiricalRunRefusal,
                        candidate.EmpiricalCandidateRefusal)):
        runner.issue_genuine_evidence(
            completed={}, review=None, issuance_key=ISSUANCE_KEY,
            authorization_id="3f1c9d20-7b4e-4c8a-9d51-0e2a6b7c8d91",
            now_utc="2026-12-02T12:00:00Z", route=route, state=None)


def test_f04_genuine_issuance_without_revocation_state_is_refused():
    """G: revocation checking is not optional, and the signature now says so."""
    import inspect
    parameters = inspect.signature(runner.issue_genuine_evidence).parameters
    assert "state" in parameters
    assert parameters["state"].default is inspect.Parameter.empty
