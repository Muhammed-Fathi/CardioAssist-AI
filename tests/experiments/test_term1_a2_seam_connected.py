"""R01–R06 corrective lane: ONE connected authenticated-byte execution path.

Everything here uses FABRICATED artifacts and explicitly test-only signing
authorities. The fabricated accepted-inventory twin is a synthetic fixture in every
respect and is never presented as the owner's historical bundle, whose lane remains
unconditionally refused.

The positive tests execute a real spawned worker, deserialize the real captured
``model.joblib`` bytes exactly once and run the complete accepted scientific battery.
No runtime, loader, predictor or check is monkeypatched in a positive test.
"""
from __future__ import annotations

import ast
import base64
import hashlib
import hmac
import json
import sys
from pathlib import Path

import pytest

from term1_ai_worker import a2_seam as seam
from term1_ai_worker import a2_seam_connected as connected
from term1_ai_worker import a2_seam_evidence as evidence
from term1_ai_worker import a2_seam_trust as trust
from term1_ai_worker import a2_seam_worker as worker
from term1_ai_worker import empirical_authorization as ea
from term1_ai_worker import synthetic_ipc_harness as harness

REPO_ROOT = Path(__file__).resolve().parents[2]
PINS = {"python": "3.12.9", "numpy": "1.26.4", "scipy": "1.15.3",
        "scikit_learn": "1.6.1", "joblib": "1.4.2", "threadpoolctl": "3.6.0"}
ON_PIN = worker.measure_runtime() == PINS

COMMIT = "a1" * 20
TREE = "b2" * 20
DEPLOYMENT = "3f2b1c4d-5e6a-4b7c-8d9e-0f1a2b3c4d5e"
NOW = "2026-12-02T12:00:00Z"
COMPLETED = "2026-12-02T12:00:05Z"


# --------------------------------------------------------------------------- #
# fabricated artifacts and test-only authorities
# --------------------------------------------------------------------------- #

@pytest.fixture(scope="module")
def twin(tmp_path_factory):
    package = harness.build_synthetic_accepted_package(tmp_path_factory.mktemp("twin"))
    captured = harness.capture_artifact_inventory(package.bundle_dir)
    return {"package": package, "captured": captured,
            "bundle_dir": package.bundle_dir, "root": package.trusted_root,
            "key": package.signing_key}


@pytest.fixture(scope="module")
def pinned(twin):
    captured = twin["captured"]
    manifest = json.loads(captured["manifest.json"])
    return trust.PinnedArtifactIdentity(
        bundle_dir_name=twin["bundle_dir"].name,
        manifest_sha256=hashlib.sha256(captured["manifest.json"]).hexdigest(),
        source_sha256=manifest["research_authorization"]["expected_source_sha256"],
        marker_sha256=hashlib.sha256(captured["POST_RUN_ACCEPTANCE.json"]).hexdigest(),
        panel_contract_sha256=manifest["panel_contract"]["contract_sha256"])


@pytest.fixture(scope="module")
def authorities():
    """Four SEPARATE test-only authorities. No real key is provisioned."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    execution = Ed25519PrivateKey.generate()
    review = Ed25519PrivateKey.generate()
    return {"execution_private": execution,
            "execution_public": execution.public_key(),
            "evidence_key": b"E" * 32,
            "review_private": review,
            "review_public": review.public_key(),
            "impostor": Ed25519PrivateKey.generate()}


@pytest.fixture
def anchors(tmp_path, twin, authorities, pinned):
    return trust.build_trust_anchors(
        producer_hmac_key=twin["key"],
        execution_authorization_public_key=authorities["execution_public"],
        evidence_issuance_key=authorities["evidence_key"],
        review_anchor=authorities["review_public"].public_bytes_raw(),
        deployment_id=DEPLOYMENT, commit=COMMIT, tree=TREE,
        state_dir=tmp_path / "state")


def _identity(twin, pinned):
    manifest = json.loads(twin["captured"]["manifest.json"])
    capability = seam.build_trusted_snapshot(
        captured=twin["captured"], bundle_dir=twin["bundle_dir"],
        trusted_root=twin["root"], signing_key=twin["key"],
        custody=seam.CUSTODY_SIMULATED)
    return dict(capability.identity), dict(capability.sibling_sha256s)


def _grant(twin, pinned, authorities, *, route="synthetic_verification", lane=None,
           now_seq=3, owner="owner-fabricated-01", reviewer="reviewer-independent-01",
           commit=COMMIT, tree=TREE, deployment=DEPLOYMENT,
           issued="2026-12-01T00:00:00Z", not_before="2026-12-01T00:00:00Z",
           expires="2027-01-01T00:00:00Z", identity=None, siblings=None,
           authorization_id="9a7b6c5d-4e3f-4a2b-9c8d-7e6f5a4b3c2d"):
    identity_, siblings_ = _identity(twin, pinned)
    payload = {
        "schema_version": worker.AUTHORIZATION_SCHEMA,
        "authorization_id": authorization_id,
        "route": route,
        "commit": commit, "tree": tree, "deployment_id": deployment,
        "owner_id": owner, "reviewer_id": reviewer,
        "issued_at_utc": issued, "not_before_utc": not_before,
        "expires_at_utc": expires,
        "high_water_seq": now_seq,
        "lane": lane if lane is not None else worker.LANE_SYNTHETIC_FIXTURE,
        "identity": dict(identity_ if identity is None else identity),
        "sibling_sha256s": dict(siblings_ if siblings is None else siblings),
        "key_id": hashlib.sha256(
            authorities["execution_public"].public_bytes_raw()).hexdigest(),
        "signature_b64": "",
    }
    signature = authorities["execution_private"].sign(worker.grant_payload(payload))
    payload["signature_b64"] = base64.urlsafe_b64encode(signature).decode().rstrip("=")
    return payload


def _review_provenance(authorities):
    return _provenance(
        review_anchor=authorities["review_public"].public_bytes_raw())


def _provenance(*, native=False, review_anchor=b"R" * 32):
    """A FABRICATED-ROOT provenance. There is no flag that could make it genuine."""
    return evidence.AuthorityProvenance.fabricated(
        host_is_native_windows=native, review_anchor=review_anchor)


def _context(*, provenance=None, review=None, **overrides):
    values = dict(commit=COMMIT, tree=TREE, deployment_id=DEPLOYMENT,
                  completed_at_utc=COMPLETED,
                  provenance=provenance or _provenance(),
                  review_record=review)
    values.update(overrides)
    return evidence.IssuanceContext(**values)


def _review(twin, pinned, authorities, *, custody=None, reviewer="reviewer-01",
            owner="owner-01", commit=COMMIT, tree=TREE, deployment=DEPLOYMENT,
            identity=None, siblings=None, marker=None):
    identity_, siblings_ = _identity(twin, pinned)
    payload = {
        "schema_version": evidence.REVIEW_SCHEMA,
        "reviewer_id": reviewer, "owner_id": owner,
        "commit": commit, "tree": tree, "deployment_id": deployment,
        "identity": dict(identity_ if identity is None else identity),
        "sibling_sha256s": dict(siblings_ if siblings is None else siblings),
        "marker_sha256": marker if marker is not None else identity_["marker_sha256"],
        "custody": custody or seam.CUSTODY_SIMULATED,
        "record_digest": hashlib.sha256(b"reviewed").hexdigest(),
        "reviewed_at_utc": "2026-12-02T12:00:04Z",
        "key_id": hashlib.sha256(
            authorities["review_public"].public_bytes_raw()).hexdigest(),
        "signature_b64": "",
    }
    signature = authorities["review_private"].sign(evidence.review_payload(payload))
    payload["signature_b64"] = base64.urlsafe_b64encode(signature).decode().rstrip("=")
    return payload



def _report(twin, pinned, *, pins_match=True, technical_only=False, **control_overrides):
    """A SYNTHETIC worker report used to exercise ISSUANCE LOGIC on any host.

    This is explicitly not a claim that a native run happened: it exists so the
    issuance rules (domain separation, control gating, review binding) can be
    verified without Python 3.12.9. End-to-end worker issuance is still pinned-only.
    """
    identity, siblings = _identity(twin, pinned)
    science = {"fixture_count": 4, "verified_fixture_count": 2,
               "abstained_fixture_count": 2, "other_fixture_count": 0,
               "repeatable": True, "all_coalitions_evaluated": 32,
               "max_abs_discrepancy": 1e-16, "additivity_passed": True,
               "score_calibration_passed": True, "calibrated_research_score": 0.5,
               "shap_sum_check_passed": True, "lime_status": "CERTIFIED",
               "lime_withheld": False, "serving_eligibility": "RESEARCH_ONLY",
               "clinical_use_authorized": False, "approved_for_serving": False}
    controls = {
        "single_deserialization": True, "single_loader_invocation": True,
        "no_pathname_fallback": True, "fixture_inventory_complete": True,
        "repeatability_passed": True, "exact_coalition_count": True,
        "additivity_passed": True, "calibration_check_passed": True,
        "shap_sum_check_passed": True, "lime_policy_passed": True,
        "research_only_eligibility": True, "discrepancy_within_tolerance": True,
        "scientific_requested": True,
    }
    controls.update(control_overrides)
    return {
        "identity": identity, "sibling_sha256s": siblings, "science": science,
        "controls": controls,
        "authorization": {"verified_inside_worker": True,
                          "authorization_id": "9a7b6c5d-4e3f-4a2b-9c8d-7e6f5a4b3c2d"},
        "runtime": {**PINS, "pins_match": pins_match,
                    "technical_only": technical_only,
                    "measured_inside_worker": True},
        "continuity": {"identity_matches": True},
        "refusal_controls": {"passed": True, "measured_in_worker": True,
                             "observed": {"duplicate_refused": True}},
        "trace": {"deserializations": 1, "loader_invocations": 1},
    }


CLEAN_OK = {"files_written": 0, "leftover": [], "processes_left": 0,
            "worker_exit_code": 0, "worker_exit_code_zero": True,
            "buffers_released": True, "database_opened": False,
            "database_basis": "STRUCTURAL_NO_DATABASE_IMPORT"}


def _binding(anchors, proof):
    """T03: the custodian-authenticated reservation commitment for direct briefs."""
    state = trust.ConsumptionState(anchors.state_dir)
    return state.reservation_binding(
        proof=proof, authorization_id=proof["reservation"]["authorization_id"],
        high_water_seq=proof["reservation"]["high_water_seq"])


def _run(*, twin, pinned, anchors, grant, context=None, **overrides):
    """Run the connected path.

    On a host that is OFF the pinned runtime the run is technical-only and cannot
    issue evidence, so an issuance context is withheld: the mechanism still
    executes and is measured, and the refusal-to-issue is asserted separately.
    """
    kwargs = dict(bundle_dir=twin["bundle_dir"], trusted_root=twin["root"],
                  pinned=pinned, anchors=anchors, grant=grant,
                  issuance_context=context if ON_PIN else None,
                  native=False, scientific=True)
    kwargs.update(overrides)
    return connected.run_connected(**kwargs)

# --------------------------------------------------------------------------- #
# 1. the complete positive path
# --------------------------------------------------------------------------- #

def test_complete_connected_path_end_to_end(twin, pinned, anchors, authorities):
    outcome = _run(twin=twin, pinned=pinned, anchors=anchors,
                   grant=_grant(twin, pinned, authorities))
    assert outcome.status == "EXECUTED"
    assert outcome.lane == worker.LANE_SYNTHETIC_FIXTURE
    assert outcome.custody == seam.CUSTODY_SIMULATED

    report = outcome.worker_report
    assert report["trace"]["deserializations"] == 1
    assert report["trace"]["loader_invocations"] == 1
    assert report["trace"]["unbound_descriptor_path_absent"] is True
    science = report["science"]
    assert science["fixture_count"] == 4
    assert science["verified_fixture_count"] == 2
    assert science["abstained_fixture_count"] == 2
    assert science["all_coalitions_evaluated"] == 32
    assert science["additivity_passed"] is True
    assert science["shap_sum_check_passed"] is True
    assert science["serving_eligibility"] == "RESEARCH_ONLY"
    assert 0.0 < science["calibrated_research_score"] < 1.0
    assert evidence.missing_controls(outcome.controls) == ()
    assert report["authorization"]["verified_inside_worker"] is True
    assert report["runtime"]["measured_inside_worker"] is True
    assert report["runtime"]["pins_match"] is ON_PIN

    # C05: measured, not fixed
    assert outcome.cleanup["worker_exit_code_zero"] is True
    assert outcome.cleanup["files_written"] == 0
    assert outcome.cleanup["processes_left"] == 0
    assert outcome.cleanup["database_opened"] is False
    assert outcome.cleanup["database_basis"] == "STRUCTURAL_NO_DATABASE_IMPORT"
    assert "database_opened" in outcome.cleanup["structural"]
    assert report["continuity"]["identity_matches"] is True
    assert report["refusal_controls"]["passed"] is True

    # C02/C03: a fabricated run issues a domain-separated FABRICATED envelope
    if ON_PIN:
        assert outcome.envelope is not None
        assert outcome.envelope["domain"] == evidence.FABRICATED_DOMAIN
        assert outcome.envelope["payload"]["issuable_as_genuine"] is False
        assert outcome.envelope["payload"]["record"][
            "windows_custody_verified"] is False
    else:
        assert outcome.envelope is None
        assert report["runtime"]["qualification"] == "OFF_PIN_TECHNICAL_ONLY"
    assert outcome.state == "CANDIDATE"
    assert outcome.operational_effect == "NONE"


def test_worker_runs_in_a_different_process(twin, pinned, anchors, authorities):
    import os
    outcome = _run(twin=twin, pinned=pinned, anchors=anchors,
                   grant=_grant(twin, pinned, authorities))
    witness = outcome.worker_report
    assert witness["runtime"]["measured_inside_worker"] is True
    assert witness["identity"]["bundle_dir_name"] == twin["bundle_dir"].name
    assert witness["identity"]["source_sha256"] == (
        harness.SYNTHETIC_ARTIFACT_SOURCE_SHA256)
    assert len(witness["sibling_sha256s"]) == 6
    assert witness["continuity"]["worker_pid"] != os.getpid()


# --------------------------------------------------------------------------- #
# 2. C01 — real concurrency, durable reservation, no bypass
# --------------------------------------------------------------------------- #

def _reserve_in_child(state_dir, auth_id, seq, barrier, results):
    """Child process: race to reserve the same authorization id."""
    from term1_ai_worker import a2_seam_trust as t
    barrier.wait()
    try:
        t.ConsumptionState(state_dir).reserve(authorization_id=auth_id,
                                              high_water_seq=seq)
        results.put(("RESERVED", auth_id))
    except t.TrustRefusal as refusal:
        results.put(("REFUSED", refusal.code))
    except Exception as error:                      # noqa: BLE001
        results.put(("ERROR", type(error).__name__))


def test_actual_competing_processes_reserve_at_most_once(anchors):
    """C01: real processes, not sequential calls. At most one reservation."""
    import multiprocessing as mp

    context = mp.get_context("spawn")
    rivals = 8
    barrier = context.Barrier(rivals)
    results = context.Queue()
    auth_id = "c1a1b2c3-d4e5-4f60-8a1b-2c3d4e5f6a7b"
    processes = [context.Process(
        target=_reserve_in_child,
        args=(str(anchors.state_dir), auth_id, 5, barrier, results))
        for _ in range(rivals)]
    for process in processes:
        process.start()
    for process in processes:
        process.join(120)

    outcomes = []
    while not results.empty():
        outcomes.append(results.get())
    assert len(outcomes) == rivals, outcomes
    granted = [o for o in outcomes if o[0] == "RESERVED"]
    refused = [o for o in outcomes if o[0] == "REFUSED"]
    assert len(granted) == 1, outcomes
    assert len(refused) == rivals - 1, outcomes
    assert all(o[1] == "authorization_already_consumed" for o in refused), outcomes


def test_no_execution_without_a_prior_durable_reservation(twin, pinned, anchors,
                                                          authorities):
    """C01: the reservation exists on disk BEFORE the worker is spawned."""
    seen = {}
    original = connected._spawn_worker

    def spy(brief, *, timeout):
        state = trust.ConsumptionState(anchors.state_dir)
        seen["reserved_at_spawn"] = state.reserved()
        return original(brief, timeout=timeout)

    connected._spawn_worker = spy
    try:
        grant = _grant(twin, pinned, authorities, now_seq=21)
        _run(twin=twin, pinned=pinned, anchors=anchors, grant=grant)
    finally:
        connected._spawn_worker = original
    assert seen["reserved_at_spawn"] == (grant["authorization_id"],), seen


def test_failed_execution_burns_the_grant_and_never_restores_it(twin, pinned,
                                                                anchors, authorities):
    """C01: a refused/crashed run spends the grant permanently."""
    grant = _grant(twin, pinned, authorities, now_seq=22)
    state = trust.ConsumptionState(anchors.state_dir)
    original = connected._spawn_worker

    def crash(brief, *, timeout):
        raise RuntimeError("worker crashed")

    connected._spawn_worker = crash
    try:
        with pytest.raises(RuntimeError):
            _run(twin=twin, pinned=pinned, anchors=anchors, grant=grant)
    finally:
        connected._spawn_worker = original
    assert grant["authorization_id"] in state.consumed()
    assert grant["authorization_id"] not in state.reserved()
    # and it cannot be used again
    with pytest.raises(connected.ConnectedRefusal) as excinfo:
        _run(twin=twin, pinned=pinned, anchors=anchors, grant=grant)
    assert excinfo.value.code == connected.REFUSAL_ALREADY_CONSUMED


def test_worker_refusal_burns_the_reservation(twin, pinned, anchors, authorities):
    grant = _grant(twin, pinned, authorities, now_seq=23, commit="9f" * 20)
    with pytest.raises(connected.ConnectedRefusal):
        _run(twin=twin, pinned=pinned, anchors=anchors, grant=grant)
    assert grant["authorization_id"] in trust.ConsumptionState(
        anchors.state_dir).consumed()


def test_revocation_during_execution_blocks_consumption(twin, pinned, anchors,
                                                        authorities):
    """C01: revocation rechecked at the execution boundary."""
    grant = _grant(twin, pinned, authorities, now_seq=24)
    original = connected._spawn_worker

    def revoke_then_run(brief, *, timeout):
        trust.ConsumptionState(anchors.state_dir).revoke(
            grant["authorization_id"])
        return original(brief, timeout=timeout)

    connected._spawn_worker = revoke_then_run
    try:
        with pytest.raises(connected.ConnectedRefusal) as excinfo:
            _run(twin=twin, pinned=pinned, anchors=anchors, grant=grant)
    finally:
        connected._spawn_worker = original
    assert excinfo.value.code == worker.REFUSAL_AUTH_REVOKED
    assert grant["authorization_id"] not in trust.ConsumptionState(
        anchors.state_dir).reserved()


def test_commit_without_reservation_is_refused(anchors):
    state = trust.ConsumptionState(anchors.state_dir)
    with pytest.raises(trust.TrustRefusal) as excinfo:
        state.commit(authorization_id="deadbeef-0000-4000-8000-000000000001",
                     high_water_seq=30)
    assert excinfo.value.code == "authorization_not_reserved"


def test_caller_timestamp_cannot_authorize(twin, pinned, anchors, authorities):
    """C01: no caller-supplied 'now'. Time comes from the trusted clock."""
    import inspect
    assert "now_utc" not in inspect.signature(connected.run_connected).parameters
    outcome = _run(twin=twin, pinned=pinned, anchors=anchors,
                   grant=_grant(twin, pinned, authorities, now_seq=25),
                   clock=lambda: __import__("datetime").datetime(
                       2026, 12, 2, 12, 0, 0,
                       tzinfo=__import__("datetime").timezone.utc))
    assert outcome.status == "EXECUTED"


def test_trusted_clock_rejects_regression_and_naive_time():
    from datetime import datetime, timezone
    assert trust.trusted_now(
        clock=lambda: datetime(2026, 12, 2, 12, 0, 0, tzinfo=timezone.utc)) == (
        "2026-12-02T12:00:00Z")
    with pytest.raises(trust.TrustRefusal):
        trust.trusted_now(clock=lambda: datetime(2026, 12, 2, 12, 0, 0))
    with pytest.raises(trust.TrustRefusal) as excinfo:
        trust.trusted_now(clock=lambda: datetime(2020, 1, 1, tzinfo=timezone.utc),
                          not_before="2026-12-02T12:00:00Z")
    assert excinfo.value.code == "trusted_time_regressed"
    for bad in ("2026-12-02T12:00:00", "2026-12-02 12:00:00Z", "2026-12-02T12:00Z"):
        with pytest.raises(trust.TrustRefusal):
            trust.parse_utc(bad)


def test_restored_state_is_detected_and_limitation_is_declared(anchors):
    state = trust.ConsumptionState(anchors.state_dir)
    state.consume(authorization_id="5f6a7b8c-9d0e-4f1a-8b2c-3d4e5f6a7b8c",
                  high_water_seq=20)
    assert state.high_water() == 20
    assert trust.ROLLBACK_TRUST_ASSUMPTIONS["limits"] == (
        "NOT_PROOF_AGAINST_FULL_SYSTEM_RESTORE")
    restored = anchors.state_dir / "consumption_state.json"
    # B03: the state file also carries the custodian-only reservation authority, so a
    # faithfully restored file keeps it. A restore that DROPS it is malformed and
    # refuses outright -- the rollback limitation is declared, not hidden.
    authority = trust.ConsumptionState(anchors.state_dir).authority_key().hex()
    restored.write_text(json.dumps({"schema_version": trust.STATE_VERSION,
                                    "high_water": 2, "consumed": [],
                                    "reserved": [],
                                    "reservation_authority_hex": authority}))
    regressed = trust.ConsumptionState(anchors.state_dir)
    assert regressed.high_water() == 2
    with pytest.raises(trust.TrustRefusal) as excinfo:
        regressed.consume(authorization_id="6a7b8c9d-0e1f-4a2b-9c3d-4e5f6a7b8c9d",
                          high_water_seq=2)
    assert excinfo.value.code == trust.REFUSAL_STATE_REGRESSED


# --------------------------------------------------------------------------- #
# 3. C02 — fabricated evidence can never become genuine
# --------------------------------------------------------------------------- #

def test_fabricated_run_issues_a_domain_separated_envelope(twin, pinned, anchors,
                                                           authorities):
    envelope = evidence.issue_envelope(
        worker_report=_report(twin, pinned), cleanup=CLEAN_OK,
        context=_context(), provenance=_provenance(),
        custody=seam.CUSTODY_SIMULATED,
        issuance_key=anchors.evidence_issuance_key,
        authorization_id="9a7b6c5d-4e3f-4a2b-9c8d-7e6f5a4b3c2d")
    assert envelope["domain"] == evidence.FABRICATED_DOMAIN
    assert envelope["payload"]["evidence_class"] == (
        evidence.EVIDENCE_CLASS_FABRICATED)
    assert envelope["payload"]["issuable_as_genuine"] is False
    assert envelope["payload"]["record"]["windows_custody_verified"] is False
    assert envelope["payload"]["review"] is None


def test_unsigned_label_substitution_is_refused(twin, pinned, anchors, authorities):
    """C02: editing the label breaks the signature (the label is signed)."""
    outcome = _FakeOutcome(twin, pinned, anchors)
    identity, siblings = _identity(twin, pinned)
    forged = json.loads(json.dumps(outcome.envelope))
    forged["domain"] = evidence.GENUINE_DOMAIN
    forged["payload"]["domain"] = evidence.GENUINE_DOMAIN
    forged["payload"]["evidence_class"] = evidence.EVIDENCE_CLASS_GENUINE
    forged["payload"]["issuable_as_genuine"] = True
    with pytest.raises(evidence.EvidenceRefusal) as excinfo:
        evidence.verify_envelope(
            envelope=forged, issuance_key=anchors.evidence_issuance_key,
            expected_authorization_id=outcome.authorization_id,
            expected_commit=COMMIT, expected_tree=TREE,
            expected_deployment_id=DEPLOYMENT, expected_identity=identity,
            expected_sibling_sha256s=siblings)
    assert excinfo.value.code == evidence.REFUSAL_ENVELOPE_TAMPERED


def test_recomputed_digest_does_not_help_a_relabelled_envelope(twin, pinned,
                                                               anchors, authorities):
    """C02: even with the payload digest recomputed, the HMAC fails."""
    outcome = _FakeOutcome(twin, pinned, anchors)
    identity, siblings = _identity(twin, pinned)
    forged = json.loads(json.dumps(outcome.envelope))
    forged["payload"]["record"]["windows_custody_verified"] = True
    forged["payload"]["record_digest"] = evidence._digest(forged["payload"]["record"])
    forged["domain"] = evidence.GENUINE_DOMAIN
    forged["payload"]["domain"] = evidence.GENUINE_DOMAIN
    with pytest.raises(evidence.EvidenceRefusal):
        evidence.verify_envelope(
            envelope=forged, issuance_key=anchors.evidence_issuance_key,
            expected_authorization_id=outcome.authorization_id,
            expected_commit=COMMIT, expected_tree=TREE,
            expected_deployment_id=DEPLOYMENT, expected_identity=identity,
            expected_sibling_sha256s=siblings)


def test_fabricated_envelope_is_refused_for_genuine_use(twin, pinned, anchors,
                                                        authorities):
    outcome = _FakeOutcome(twin, pinned, anchors)
    identity, siblings = _identity(twin, pinned)
    with pytest.raises(evidence.EvidenceRefusal) as excinfo:
        evidence.verify_envelope(
            envelope=outcome.envelope, issuance_key=anchors.evidence_issuance_key,
            expected_authorization_id=outcome.authorization_id,
            expected_commit=COMMIT, expected_tree=TREE,
            expected_deployment_id=DEPLOYMENT, expected_identity=identity,
            expected_sibling_sha256s=siblings)
    assert excinfo.value.code == evidence.REFUSAL_NOT_ISSUABLE_AS_GENUINE


def test_classification_is_derived_not_declared():
    """C02: no caller field can promote a run; provenance decides."""
    import dataclasses
    fields = {f.name for f in dataclasses.fields(evidence.IssuanceContext)}
    for forbidden in ("native_host", "test_anchors", "custody", "evidence_class"):
        assert forbidden not in fields
    # A fabricated root with a native host and native custody is STILL fabricated.
    assert evidence.classify(provenance=_provenance(native=True),
                             custody=seam.CUSTODY_NATIVE)["domain"] == (
        evidence.FABRICATED_DOMAIN)
    # No caller can construct a genuine root, with or without flags.
    with pytest.raises(evidence.EvidenceRefusal):
        evidence.AuthorityProvenance(
            authority_root=evidence.AUTHORITY_ROOT_GENUINE,
            host_is_native_windows=True)
    with pytest.raises(evidence.EvidenceRefusal) as excinfo:
        evidence.AuthorityProvenance.genuine(root_digest="0" * 64,
                                             host_is_native_windows=True,
                                             review_anchor=b"k" * 32)
    assert excinfo.value.code == evidence.REFUSAL_GENUINE_ISSUANCE_CLOSED


@pytest.mark.skipif(not ON_PIN, reason="off-pin hosts cannot issue evidence by design")
class _FakeOutcome:
    """Issuance inputs assembled from the SYNTHETIC report (no native claim)."""

    def __init__(self, twin, pinned, anchors):
        self.authorization_id = "9a7b6c5d-4e3f-4a2b-9c8d-7e6f5a4b3c2d"
        self.cleanup = dict(CLEAN_OK)
        self.worker_report = _report(twin, pinned)
        self.envelope = evidence.issue_envelope(
            worker_report=self.worker_report, cleanup=CLEAN_OK,
            context=_context(), provenance=_provenance(),
            custody=seam.CUSTODY_SIMULATED,
            issuance_key=anchors.evidence_issuance_key,
            authorization_id=self.authorization_id)


def test_genuine_issuance_remains_closed(twin, pinned, anchors, authorities):
    """C02/C03: even a fully ratified-looking context cannot issue genuine today."""
    outcome = _FakeOutcome(twin, pinned, anchors)
    # Even with native-looking inputs, a fabricated root issues FABRICATED
    # evidence -- it cannot become genuine, it simply never reaches that domain.
    provenance = _provenance(native=True,
                             review_anchor=authorities["review_public"].public_bytes_raw())
    review = _review(twin, pinned, authorities, custody=seam.CUSTODY_NATIVE)
    envelope = evidence.issue_envelope(
        worker_report=outcome.worker_report, cleanup=outcome.cleanup,
        context=_context(provenance=provenance, review=review),
        provenance=provenance, custody=seam.CUSTODY_NATIVE,
        issuance_key=anchors.evidence_issuance_key,
        authorization_id=outcome.authorization_id, review_record=review)
    assert envelope["domain"] == evidence.FABRICATED_DOMAIN
    assert envelope["payload"]["issuable_as_genuine"] is False
    # and the genuine factory itself is closed
    with pytest.raises(evidence.EvidenceRefusal):
        evidence.AuthorityProvenance.genuine(
            root_digest="0" * 64, host_is_native_windows=True,
            review_anchor=authorities["review_public"].public_bytes_raw())


def test_the_genuine_classification_branch_is_wired_but_still_unissuable(
        twin, pinned, anchors, authorities, monkeypatch):
    """The genuine branch is unreachable in production -- so test its WIRING here.

    The registry is temporarily given a throwaway digest: enough to mint a genuine
    provenance and prove the classification is correct, and then to prove that
    ``issue_envelope`` STILL refuses genuine issuance. No real root is registered,
    no key is provisioned, and the registry is restored.
    """
    # R2/F01: each process re-establishes the operational boundary, so a REGISTERED
    # root may already exist here and the assertion below must not demand a pristine
    # process. What is asserted is that this test registered nothing and that the
    # registry it found is the one it left.
    original = evidence._GENUINE_ROOTS
    try:
        monkeypatch.setattr(evidence, "_GENUINE_ROOTS", frozenset({"f" * 64}))
        genuine = evidence.AuthorityProvenance.genuine(
            root_digest="f" * 64, host_is_native_windows=True,
            review_anchor=authorities["review_public"].public_bytes_raw())
        assert genuine.authority_root == evidence.AUTHORITY_ROOT_GENUINE
        assert genuine.test_only is False
        # classification needs a genuine root AND a native host AND native custody
        assert genuine.evidence_domain(custody=seam.CUSTODY_NATIVE) == \
            evidence.GENUINE_DOMAIN
        assert genuine.evidence_domain(custody=seam.CUSTODY_SIMULATED) == \
            evidence.FABRICATED_DOMAIN

        # and even then, issuance is CLOSED: a classification is not a licence
        outcome = _FakeOutcome(twin, pinned, anchors)
        review = _review(twin, pinned, authorities, custody=seam.CUSTODY_NATIVE)
        # (1) the native-only control is required IN ADDITION to the usual set, and
        #     ``collect_controls`` records it conservatively as False because the
        #     unprivileged worker cannot verify handle pinning -- so a fabricated
        #     report cannot satisfy the genuine control set even with a genuine root.
        outcome = _FakeOutcome(twin, pinned, anchors)
        review = _review(twin, pinned, authorities, custody=seam.CUSTODY_NATIVE)
        with pytest.raises(evidence.EvidenceRefusal) as excinfo:
            evidence.issue_envelope(
                worker_report=outcome.worker_report, cleanup=outcome.cleanup,
                context=_context(provenance=genuine, review=review),
                provenance=genuine, custody=seam.CUSTODY_NATIVE,
                issuance_key=anchors.evidence_issuance_key,
                authorization_id=outcome.authorization_id,
                review_record=review)
        assert excinfo.value.code.startswith("evidence_controls_incomplete")
        assert "windows_custody_verified" in excinfo.value.code

        # (2) independently of the controls, issuance into the genuine domain is
        #     unconditionally refused: a classification is not a licence.
        monkeypatch.setattr(
            evidence, "build_evidence_record",
            lambda **_: ({"schema_version": "x"}, {
                "domain": evidence.GENUINE_DOMAIN,
                "evidence_class": evidence.EVIDENCE_CLASS_GENUINE,
                "issuable_as_genuine": True,
                "derived_from": {}}))
        with pytest.raises(evidence.EvidenceRefusal) as excinfo:
            evidence.issue_envelope(
                worker_report=outcome.worker_report, cleanup=outcome.cleanup,
                context=_context(provenance=genuine, review=review),
                provenance=genuine, custody=seam.CUSTODY_NATIVE,
                issuance_key=anchors.evidence_issuance_key,
                authorization_id=outcome.authorization_id,
                review_record=review)
        assert excinfo.value.code == "genuine_issuance_authority_not_provisioned"
    finally:
        evidence._GENUINE_ROOTS = original
    assert evidence._GENUINE_ROOTS == original
    assert "f" * 64 not in evidence._GENUINE_ROOTS


def test_fabricated_provenance_cannot_be_laundered_into_the_genuine_domain():
    """§3: no constructor surface turns a fabricated authority into a genuine one.

    Covered surfaces: direct construction, a caller-supplied ratification flag, the
    public construction token (now removed), ``dataclasses.replace`` (which copies
    the private seal), and a forged seal object.
    """
    import dataclasses

    fabricated = evidence.AuthorityProvenance.fabricated(
        host_is_native_windows=True)
    assert fabricated.test_only is True
    assert fabricated.evidence_domain(custody=seam.CUSTODY_NATIVE) == \
        evidence.FABRICATED_DOMAIN

    # no reusable public construction token exists
    assert not hasattr(evidence.AuthorityProvenance, "CONSTRUCTION_TOKEN")
    assert not hasattr(evidence.AuthorityProvenance, "_AUTHORITY_SEAL")

    # direct construction refuses
    with pytest.raises(evidence.EvidenceRefusal) as excinfo:
        evidence.AuthorityProvenance(authority_root=evidence.AUTHORITY_ROOT_GENUINE,
                                     host_is_native_windows=True)
    assert excinfo.value.code == "authority_provenance_not_constructible"

    # a ratification FLAG refuses (it is not a field at all)
    with pytest.raises(TypeError):
        evidence.AuthorityProvenance.fabricated(test_only=False)

    # replace(), which copies the private seal along with the root, refuses
    with pytest.raises(evidence.EvidenceRefusal):
        dataclasses.replace(fabricated,
                            authority_root=evidence.AUTHORITY_ROOT_GENUINE)

    # a forged seal refuses
    with pytest.raises(evidence.EvidenceRefusal):
        evidence.AuthorityProvenance(authority_root=evidence.AUTHORITY_ROOT_GENUINE,
                                     host_is_native_windows=True, _seal=object())

    # and the genuine factory stays closed for a digest that was never registered.
    # R2/F01 changed the PREMISE here, not the conclusion: a process that established
    # the operational boundary has registered its own verified root, so the registry is
    # not assumed empty -- the digest named below is simply not in it.
    assert "a" * 64 not in evidence._GENUINE_ROOTS
    with pytest.raises(evidence.EvidenceRefusal) as excinfo:
        evidence.AuthorityProvenance.genuine(
            root_digest="a" * 64, host_is_native_windows=True,
            review_anchor=b"k" * 32)
    assert excinfo.value.code == "genuine_issuance_authority_not_provisioned"


# --------------------------------------------------------------------------- #
# 4. C03 — the strict parser is never weakened; fabricated path is separate
# --------------------------------------------------------------------------- #

def test_accepted_parser_would_reject_a_fabricated_record(twin, pinned, anchors,
                                                          authorities):
    """The genuine schema still demands native custody: not falsified, bypassed."""
    outcome = _FakeOutcome(twin, pinned, anchors)
    record = outcome.envelope["payload"]["record"]
    assert record["windows_custody_verified"] is False
    with pytest.raises(ea.EmpiricalEvidenceRefusal):
        ea.parse_empirical_evidence_record(ea.canonical_json(record))
    # the accepted schema itself is unchanged
    assert ea.EVIDENCE_SCHEMA_VERSION == "term1.a2.empirical-evidence/v1"


# --------------------------------------------------------------------------- #
# 5. C04 — the review record is really verified
# --------------------------------------------------------------------------- #

def test_signed_review_verifies(twin, pinned, anchors, authorities):
    review = _review(twin, pinned, authorities)
    provenance = _provenance()
    identity, siblings = _identity(twin, pinned)
    provenance = _provenance(review_anchor=authorities["review_public"].public_bytes_raw())
    verified = evidence.verify_review_record(
        review=review, provenance=provenance, context=_context(),
        worker_report={"identity": identity, "sibling_sha256s": siblings},
        custody=seam.CUSTODY_SIMULATED)
    assert verified["resolved"] is True
    assert verified["reviewer_id"] != verified["owner_id"]


def test_review_by_the_owner_is_refused(twin, pinned, anchors, authorities):
    review = _review(twin, pinned, authorities, reviewer="same-identity",
                     owner="same-identity")
    with pytest.raises(evidence.EvidenceRefusal) as excinfo:
        evidence.verify_review_record(
            review=review, provenance=_review_provenance(authorities),
            context=_context(),
            worker_report={"identity": _identity(twin, pinned)[0],
                           "sibling_sha256s": _identity(twin, pinned)[1]},
            custody=seam.CUSTODY_SIMULATED)
    assert excinfo.value.code == evidence.REFUSAL_REVIEW_CONFLICT


@pytest.mark.parametrize("mutation,expected", [
    ("wrong_commit", evidence.REFUSAL_REVIEW_CONFLICT),
    ("wrong_sibling", evidence.REFUSAL_REVIEW_CONFLICT),
    ("wrong_marker", evidence.REFUSAL_REVIEW_CONFLICT),
    ("wrong_custody", evidence.REFUSAL_REVIEW_CONFLICT),
])
def test_review_binding_failures(twin, pinned, anchors, authorities, mutation,
                                 expected):
    kwargs = {"commit": "ff" * 20} if mutation == "wrong_commit" else {}
    if mutation == "wrong_sibling":
        _, siblings = _identity(twin, pinned)
        kwargs = {"siblings": {**siblings, "model.joblib": "0" * 64}}
    if mutation == "wrong_marker":
        kwargs = {"marker": "0" * 64}
    if mutation == "wrong_custody":
        kwargs = {"custody": "NATIVE_HANDLE_PINNED"}
    review = _review(twin, pinned, authorities, **kwargs)
    with pytest.raises(evidence.EvidenceRefusal) as excinfo:
        evidence.verify_review_record(
            review=review, provenance=_review_provenance(authorities),
            context=_context(),
            worker_report={"identity": _identity(twin, pinned)[0],
                           "sibling_sha256s": _identity(twin, pinned)[1]},
            custody=seam.CUSTODY_SIMULATED)
    assert excinfo.value.code == expected


def test_review_signed_by_an_untrusted_key_is_refused(twin, pinned, anchors,
                                                      authorities):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    impostor = Ed25519PrivateKey.generate()
    review = _review(twin, pinned, {**authorities, "review_private": impostor,
                                    "review_public": impostor.public_key()})
    identity, siblings = _identity(twin, pinned)
    with pytest.raises(evidence.EvidenceRefusal) as excinfo:
        evidence.verify_review_record(
            review=review, provenance=_review_provenance(authorities),
            context=_context(),
            worker_report={"identity": identity, "sibling_sha256s": siblings},
            custody=seam.CUSTODY_SIMULATED)
    assert excinfo.value.code == evidence.REFUSAL_REVIEW_ANCHOR_ABSENT


def test_review_anchor_is_used_and_required(twin, pinned):
    """No review anchor configured means genuine review is impossible."""
    provenance = _provenance(review_anchor=None)
    with pytest.raises(evidence.EvidenceRefusal) as excinfo:
        evidence.verify_review_record(
            review={}, provenance=provenance, context=_context(),
            worker_report={"identity": {}, "sibling_sha256s": {}},
            custody=seam.CUSTODY_SIMULATED)
    assert excinfo.value.code == evidence.REFUSAL_REVIEW_MALFORMED


# --------------------------------------------------------------------------- #
# 6. C05 — controls are measured; missing ones block issuance
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("control", [
    "additivity_passed", "repeatability_passed", "fixture_inventory_complete",
    "lime_policy_passed", "exact_coalition_count", "calibration_check_passed",
])
def test_any_missing_control_blocks_issuance(twin, pinned, anchors, authorities,
                                             control):
    report = dict(_report(twin, pinned))
    crippled = {**report, "controls": {**report["controls"], control: False}}
    with pytest.raises(evidence.EvidenceRefusal) as excinfo:
        evidence.issue_envelope(
            worker_report=crippled, cleanup=CLEAN_OK,
            context=_context(), provenance=_provenance(),
            custody=seam.CUSTODY_SIMULATED,
            issuance_key=anchors.evidence_issuance_key,
            authorization_id="9a7b6c5d-4e3f-4a2b-9c8d-7e6f5a4b3c2d")
    assert excinfo.value.code.startswith(evidence.REFUSAL_CONTROLS_INCOMPLETE)


def test_cleanup_claims_are_measured_not_fixed(twin, pinned, anchors, authorities,
                                               tmp_path):
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    (scratch / "leaked.bin").write_bytes(b"x")
    cleanup = connected.measure_cleanup(outcome={"exit_code": 0}, scratch=scratch)
    assert cleanup["files_written"] == 1
    assert cleanup["leftover"] == ["leaked.bin"]
    assert cleanup["database_basis"] == "STRUCTURAL_NO_DATABASE_IMPORT"
    assert "database_opened" in cleanup["structural"]
    assert "processes_left" in cleanup["measured"]
    bad = connected.measure_cleanup(outcome={"exit_code": 9}, scratch=scratch)
    assert bad["worker_exit_code_zero"] is False
    assert bad["buffers_released"] is True     # exited, but cleanup still failed
    with pytest.raises(evidence.EvidenceRefusal):
        evidence.build_evidence_record(
            worker_report={"controls": {}, "runtime": {}, "science": {},
                           "identity": {}, "sibling_sha256s": {}},
            context=_context(), provenance=_provenance(),
            custody=seam.CUSTODY_SIMULATED, cleanup=cleanup)


def test_refusal_controls_come_from_the_worker_not_a_literal(twin, pinned, anchors,
                                                             authorities):
    outcome = _run(twin=twin, pinned=pinned, anchors=anchors,
                   grant=_grant(twin, pinned, authorities))
    refusal = outcome.worker_report["refusal_controls"]
    assert refusal["measured_in_worker"] is True
    assert refusal["passed"] is True
    assert refusal["observed"]["duplicate_refused"] is True


# --------------------------------------------------------------------------- #
# 7. authorization failures at the connected boundary
# --------------------------------------------------------------------------- #

def test_connected_refuses_without_anchors_or_grant(twin, pinned, anchors,
                                                    authorities):
    with pytest.raises(connected.ConnectedRefusal) as excinfo:
        _run(twin=twin, pinned=pinned, anchors=None,
             grant=_grant(twin, pinned, authorities))
    assert excinfo.value.code == connected.REFUSAL_NO_ANCHORS
    with pytest.raises(connected.ConnectedRefusal) as excinfo:
        _run(twin=twin, pinned=pinned, anchors=anchors, grant=None)
    assert excinfo.value.code == worker.REFUSAL_AUTH_ABSENT


def test_substituted_trust_anchor_is_refused(twin, pinned, anchors, authorities):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    substituted = trust.build_trust_anchors(
        producer_hmac_key=twin["key"],
        execution_authorization_public_key=Ed25519PrivateKey.generate().public_key(),
        evidence_issuance_key=b"E" * 32, review_anchor=b"R" * 32,
        deployment_id=DEPLOYMENT, commit=COMMIT, tree=TREE,
        state_dir=anchors.state_dir)
    with pytest.raises(connected.ConnectedRefusal) as excinfo:
        _run(twin=twin, pinned=pinned, anchors=substituted,
             grant=_grant(twin, pinned, authorities))
    assert excinfo.value.detail == worker.REFUSAL_AUTH_UNTRUSTED


def test_impostor_signed_grant_is_refused(twin, pinned, anchors, authorities):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    impostor = Ed25519PrivateKey.generate()
    grant = _grant(twin, pinned, authorities)
    payload = {**grant, "key_id": hashlib.sha256(
        impostor.public_key().public_bytes_raw()).hexdigest()}
    payload["signature_b64"] = base64.urlsafe_b64encode(
        impostor.sign(worker.grant_payload(payload))).decode().rstrip("=")
    with pytest.raises(connected.ConnectedRefusal) as excinfo:
        _run(twin=twin, pinned=pinned, anchors=anchors, grant=payload)
    assert excinfo.value.detail == worker.REFUSAL_AUTH_UNTRUSTED


def test_shared_key_material_between_roles_is_refused(anchors):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    with pytest.raises(trust.TrustRefusal) as excinfo:
        trust.build_trust_anchors(
            producer_hmac_key=b"S" * 32, evidence_issuance_key=b"S" * 32,
            execution_authorization_public_key=Ed25519PrivateKey.generate().public_key(),
            review_anchor=b"R" * 32, deployment_id=DEPLOYMENT, commit=COMMIT,
            tree=TREE, state_dir=anchors.state_dir)
    assert excinfo.value.code == trust.REFUSAL_ANCHORS_NOT_SEPARATED


@pytest.mark.parametrize("overrides,detail", [
    ({"commit": "c3" * 20}, worker.REFUSAL_AUTH_INVALID),
    ({"tree": "d4" * 20}, worker.REFUSAL_AUTH_INVALID),
    ({"deployment": "00000000-0000-4000-8000-000000000000"},
     worker.REFUSAL_AUTH_INVALID),
    ({"owner": "same", "reviewer": "same"}, worker.REFUSAL_AUTH_INVALID),
    ({"expires": "2026-11-01T00:00:00Z"}, worker.REFUSAL_AUTH_EXPIRED),
    ({"not_before": "2027-01-01T00:00:00Z"}, worker.REFUSAL_AUTH_EXPIRED),
])
def test_grant_binding_failures(twin, pinned, anchors, authorities, overrides,
                                detail):
    with pytest.raises(connected.ConnectedRefusal) as excinfo:
        _run(twin=twin, pinned=pinned, anchors=anchors,
             grant=_grant(twin, pinned, authorities, **overrides))
    assert excinfo.value.detail == detail


def test_replayed_grant_is_refused(twin, pinned, anchors, authorities):
    grant = _grant(twin, pinned, authorities, now_seq=41,
                   authorization_id="7b8c9d0e-1f2a-4b3c-9d4e-5f6a7b8c9d0e")
    _run(twin=twin, pinned=pinned, anchors=anchors, grant=grant)
    with pytest.raises(connected.ConnectedRefusal) as excinfo:
        _run(twin=twin, pinned=pinned, anchors=anchors, grant=grant)
    assert excinfo.value.code == connected.REFUSAL_ALREADY_CONSUMED


def test_revoked_grant_is_refused_before_execution(twin, pinned, anchors,
                                                   authorities):
    grant = _grant(twin, pinned, authorities, now_seq=42,
                   authorization_id="8c9d0e1f-2a3b-4c4d-8e5f-6a7b8c9d0e1f")
    trust.ConsumptionState(anchors.state_dir).revoke(grant["authorization_id"])
    with pytest.raises(connected.ConnectedRefusal) as excinfo:
        _run(twin=twin, pinned=pinned, anchors=anchors, grant=grant)
    assert excinfo.value.code == worker.REFUSAL_AUTH_REVOKED


def test_stale_grant_is_refused(twin, pinned, anchors, authorities):
    """A grant below the durable high-water mark never reaches the worker."""
    trust.ConsumptionState(anchors.state_dir).consume(
        authorization_id="prior-id", high_water_seq=9)
    with pytest.raises(connected.ConnectedRefusal) as excinfo:
        _run(twin=twin, pinned=pinned, anchors=anchors,
             grant=_grant(twin, pinned, authorities, now_seq=5))
    # Refused at the RESERVATION (state) boundary -- stronger than letting it
    # reach the worker and be rejected there.
    assert excinfo.value.code == worker.REFUSAL_AUTH_STALE
    assert excinfo.value.detail == trust.REFUSAL_STATE_REGRESSED


def test_t03_the_connected_custodian_authenticates_before_the_worker_exists(
        twin, pinned, anchors, authorities, monkeypatch):
    """T03: the connected lane must too -- MAC authenticated, reservation proven live.

    Both refusals happen BEFORE ``_spawn_worker``, so a forged receipt or a
    reservation that is not live can never reach an unprivileged child.
    """
    spawned = []

    def must_not_spawn(brief, *, timeout):
        spawned.append(brief)
        raise AssertionError("the worker must not be spawned for an unauthenticated grant")

    monkeypatch.setattr(connected, "_spawn_worker", must_not_spawn)

    original_verify = trust.ConsumptionState.verify_reservation_proof

    # 1. a receipt whose MAC does not authenticate is refused before launch
    def forged_verify(proof, **kwargs):
        result = original_verify(proof, **kwargs)
        return {**result, "receipt_authenticated": False}

    monkeypatch.setattr(trust.ConsumptionState, "verify_reservation_proof",
                        staticmethod(forged_verify))
    with pytest.raises(connected.ConnectedRefusal) as excinfo:
        _run(twin=twin, pinned=pinned, anchors=anchors,
             grant=_grant(twin, pinned, authorities, now_seq=41))
    assert excinfo.value.detail == "reservation_not_authenticated"
    assert spawned == []

    monkeypatch.setattr(trust.ConsumptionState, "verify_reservation_proof",
                        staticmethod(original_verify))

    # 2. a reservation that is not live in the durable state is refused before launch
    monkeypatch.setattr(trust.ConsumptionState, "reserved",
                        lambda self: ())
    with pytest.raises(connected.ConnectedRefusal) as excinfo:
        _run(twin=twin, pinned=pinned, anchors=anchors,
             grant=_grant(twin, pinned, authorities, now_seq=42,
                          authorization_id="7c3a5e1d-2b4f-4a6c-8d0e-1f2a3b4c5d6e"))
    assert excinfo.value.detail == "reservation_not_live"
    assert spawned == []


# --------------------------------------------------------------------------- #
# 8. identity, pin and sibling substitution
# --------------------------------------------------------------------------- #

def test_sibling_substitution_is_refused(twin, pinned, anchors, authorities):
    with pytest.raises(worker.WorkerRefusal) as excinfo:
        worker.run_worker(worker.WorkerBrief(
            captured={**{n: twin["captured"][n] for n in twin["captured"]},
                      "calibration.json": b"{}"},
            bundle_dir_name=twin["bundle_dir"].name,
            lane=worker.LANE_SYNTHETIC_FIXTURE, custody=seam.CUSTODY_SIMULATED,
            grant=_grant(twin, pinned, authorities),
            trust_anchors=anchors.worker_anchors(
                scratch_root=anchors.state_dir / "scratch"),
            now_utc=NOW, high_water=0, expected_commit=COMMIT,
            expected_tree=TREE, expected_deployment_id=DEPLOYMENT))
    assert excinfo.value.code == worker.REFUSAL_SIBLING_MISMATCH


def test_empty_or_incorrect_pin_is_refused(twin, pinned):
    for bad in (
            trust.PinnedArtifactIdentity(
                bundle_dir_name=pinned.bundle_dir_name,
                manifest_sha256=pinned.manifest_sha256, source_sha256="",
                marker_sha256=pinned.marker_sha256,
                panel_contract_sha256=pinned.panel_contract_sha256),
            trust.PinnedArtifactIdentity(
                bundle_dir_name=pinned.bundle_dir_name, manifest_sha256="0" * 64,
                source_sha256=pinned.source_sha256,
                marker_sha256=pinned.marker_sha256,
                panel_contract_sha256=pinned.panel_contract_sha256),
            trust.PinnedArtifactIdentity(
                bundle_dir_name=pinned.bundle_dir_name,
                manifest_sha256=pinned.manifest_sha256,
                source_sha256=pinned.source_sha256,
                marker_sha256=hashlib.sha256(b"substituted").hexdigest(),
                panel_contract_sha256=pinned.panel_contract_sha256)):
        with pytest.raises(trust.TrustRefusal):
            seam.capture_and_authenticate(
                bundle_dir=twin["bundle_dir"], trusted_root=twin["root"],
                signing_key=twin["key"], pinned=bad, native=False)


def test_worker_rederives_identity_and_ignores_parent_claims(twin, pinned, anchors,
                                                            authorities):
    grant = _grant(twin, pinned, authorities)
    proof = trust.ConsumptionState(anchors.state_dir).reserve(
        authorization_id=grant["authorization_id"],
        high_water_seq=grant["high_water_seq"])
    report = worker.run_worker(worker.WorkerBrief(
        captured={n: twin["captured"][n] for n in twin["captured"]},
        bundle_dir_name=twin["bundle_dir"].name,
        lane=worker.LANE_SYNTHETIC_FIXTURE, custody=seam.CUSTODY_SIMULATED,
        grant=grant, trust_anchors=anchors.worker_anchors(
            scratch_root=anchors.state_dir / "scratch"),
        now_utc=NOW, high_water=0, expected_commit=COMMIT, expected_tree=TREE,
        expected_deployment_id=DEPLOYMENT, reservation_proof=proof,
        reservation_binding=_binding(anchors, proof)))
    expected, siblings = _identity(twin, pinned)
    for key in worker.BOUND_IDENTITY_KEYS:
        assert report["identity"][key] == expected[key]
    assert dict(report["sibling_sha256s"]) == siblings
    assert report["continuity"]["identity_matches"] is True


# --------------------------------------------------------------------------- #
# 9. R06 / D9 — science gating and the closed historical lane
# --------------------------------------------------------------------------- #

def test_scientific_false_is_refused_before_any_load(twin, pinned, anchors,
                                                    authorities):
    with pytest.raises(connected.ConnectedRefusal) as excinfo:
        _run(twin=twin, pinned=pinned, anchors=anchors,
             grant=_grant(twin, pinned, authorities), scientific=False)
    assert excinfo.value.code == worker.REFUSAL_SCIENCE_INCOMPLETE


def test_scientific_false_is_refused_inside_the_worker(twin, pinned, anchors,
                                                       authorities):
    grant = _grant(twin, pinned, authorities)
    proof = trust.ConsumptionState(anchors.state_dir).reserve(
        authorization_id=grant["authorization_id"],
        high_water_seq=grant["high_water_seq"])
    with pytest.raises(worker.WorkerRefusal) as excinfo:
        worker.run_worker(worker.WorkerBrief(
            captured={n: twin["captured"][n] for n in twin["captured"]},
            bundle_dir_name=twin["bundle_dir"].name,
            lane=worker.LANE_SYNTHETIC_FIXTURE, custody=seam.CUSTODY_SIMULATED,
            grant=grant, trust_anchors=anchors.worker_anchors(
                scratch_root=anchors.state_dir / "scratch"),
            now_utc=NOW, high_water=0, expected_commit=COMMIT, expected_tree=TREE,
            expected_deployment_id=DEPLOYMENT, scientific=False,
            reservation_proof=proof,
            reservation_binding=_binding(anchors, proof)))
    assert excinfo.value.code == worker.REFUSAL_SCIENCE_INCOMPLETE


def test_historical_bundle_is_refused_even_with_a_grant(twin, pinned, anchors,
                                                        authorities):
    captured = dict(twin["captured"])
    manifest = json.loads(captured["manifest.json"])
    manifest["eligibility"]["synthetic_only"] = False
    from ai.packaging import _compute_manifest_attestation_hmac
    core = {k: v for k, v in manifest.items() if k != "local_producer_attestation"}
    key_id, mac = _compute_manifest_attestation_hmac(core, twin["key"])
    manifest["local_producer_attestation"].update(key_id=key_id, hmac_sha256=mac)
    captured["manifest.json"] = json.dumps(
        manifest, indent=2, sort_keys=True).encode() + b"\n"
    with pytest.raises(worker.WorkerRefusal) as excinfo:
        worker.run_worker(worker.WorkerBrief(
            captured=captured, bundle_dir_name=twin["bundle_dir"].name,
            lane=worker.LANE_HISTORICAL, custody=seam.CUSTODY_SIMULATED,
            grant=_grant(twin, pinned, authorities,
                         route="contemporary_empirical",
                         lane=worker.LANE_HISTORICAL),
            trust_anchors=anchors.worker_anchors(
                scratch_root=anchors.state_dir / "scratch"),
            now_utc=NOW, high_water=0, expected_commit=COMMIT, expected_tree=TREE,
            expected_deployment_id=DEPLOYMENT))
    assert excinfo.value.code == worker.REFUSAL_HISTORICAL


def test_lane_mismatch_between_bytes_and_brief_is_refused(twin, pinned, anchors,
                                                          authorities):
    captured = dict(twin["captured"])
    manifest = json.loads(captured["manifest.json"])
    manifest["eligibility"]["synthetic_only"] = False
    from ai.packaging import _compute_manifest_attestation_hmac
    core = {k: v for k, v in manifest.items() if k != "local_producer_attestation"}
    key_id, mac = _compute_manifest_attestation_hmac(core, twin["key"])
    manifest["local_producer_attestation"].update(key_id=key_id, hmac_sha256=mac)
    captured["manifest.json"] = json.dumps(
        manifest, indent=2, sort_keys=True).encode() + b"\n"
    with pytest.raises(worker.WorkerRefusal) as excinfo:
        worker.run_worker(worker.WorkerBrief(
            captured=captured, bundle_dir_name=twin["bundle_dir"].name,
            lane=worker.LANE_SYNTHETIC_FIXTURE, custody=seam.CUSTODY_SIMULATED,
            grant=_grant(twin, pinned, authorities),
            trust_anchors=anchors.worker_anchors(
                scratch_root=anchors.state_dir / "scratch"),
            now_utc=NOW, high_water=0, expected_commit=COMMIT, expected_tree=TREE,
            expected_deployment_id=DEPLOYMENT))
    assert excinfo.value.code == worker.REFUSAL_IDENTITY_MISMATCH


# --------------------------------------------------------------------------- #
# 10. isolation and governance
# --------------------------------------------------------------------------- #

OPERATIONAL_GLOBS = ("backend/app/**/*.py", "streamlit_app/**/*.py", "ai/*.py",
                     "term1_ai_worker/verify_local_bundle.py",
                     "term1_ai_worker/conditional_historical.py")
NEW_MODULES = ("a2_seam_worker", "a2_seam_trust", "a2_seam_evidence",
               "a2_seam_connected", "a2_seam_native_runner")


def test_no_operational_module_imports_the_candidates():
    offenders = []
    for pattern in OPERATIONAL_GLOBS:
        for path in REPO_ROOT.glob(pattern):
            text = path.read_text(encoding="utf-8", errors="ignore")
            for module in NEW_MODULES:
                if module in text:
                    offenders.append(f"{path.relative_to(REPO_ROOT)}:{module}")
    assert offenders == []


def test_candidates_have_no_entry_points_or_environment_switches():
    for module in ("a2_seam_worker", "a2_seam_trust", "a2_seam_evidence",
                   "a2_seam_connected"):
        source = (REPO_ROOT / "term1_ai_worker" / f"{module}.py").read_text(
            encoding="utf-8")
        assert "os.environ" not in source, module
        assert "argparse" not in source, module
        assert '__name__ == "__main__"' not in source, module


def test_producer_key_never_crosses_into_the_worker(twin, anchors, tmp_path):
    crossed = anchors.worker_anchors(scratch_root=tmp_path)
    assert set(crossed) == {"execution_authorization", "scratch_root"}
    assert twin["key"] not in [v for v in crossed.values()
                               if isinstance(v, (bytes, bytearray))]


def test_governance_is_unchanged_and_frozen():
    assert dict(seam.GOVERNANCE_CONSTANTS) == {
        "historical_admission": "CLOSED", "historical_provenance": "UNRESOLVED",
        "marker_provenance": "UNRESOLVED",
        "historical_producer_versions": "UNPROVEN",
        "historical_reproducibility": "UNPROVEN",
        "legacy_evidence_issuance": "CLOSED", "a2_state": "NOT_RUN",
        "a3_state": "NOT_AUTHORIZED", "b_state": "NOT_AUTHORIZED",
        "clinical_use_authorized": False,
        "serving_eligibility": "RESEARCH_ONLY"}
    assert connected.STATE == "CANDIDATE"
    assert connected.OPERATIONAL_EFFECT == "NONE"


# --------------------------------------------------------------------------- #
# 11. C06 — the consolidated native runner is executable, not prose
# --------------------------------------------------------------------------- #

def test_native_runner_exists_and_refuses_off_windows(tmp_path):
    """The runner is real code; on a non-Windows host it refuses honestly."""
    from term1_ai_worker import a2_seam_native_runner as runner
    assert runner.RUNNER_ID == runner.RUNNER_ID.upper().replace(" ", "-")
    assert runner.RUNNER_ID.startswith("A2-SEAM-NATIVE-FABRICATED-RUNNER-V")
    assert runner.STATE == "CANDIDATE"
    assert runner.OPERATIONAL_EFFECT == "NONE"
    assert runner.HISTORICAL_GATE == "CLOSED"
    result = runner.main(["--workspace", str(tmp_path),
                          "--custodian", "D\\custodian",
                          "--worker-account", "D\\worker",
                          "--python", sys.executable])
    assert result == 2               # windows_required, nothing executed


def _fake_runner_tokens(pair, password_buffer):
    """Test double for the Windows logon/token chain: handles only, no OS calls."""

    class Tokens:
        custodian, worker, worker_handle = object(), object(), object()
        worker_python = pair.python_exe

        @staticmethod
        def report():
            return {"custodian_sid": "S-1-5-21-test-custodian",
                    "worker_sid": "S-1-5-21-test-worker",
                    "worker_handle": "test-handle"}

    return Tokens()


def test_native_runner_reuses_accepted_components():
    """No parallel isolation framework: the accepted modules are the ones used.

    Structural on PURPOSE: this asserts which modules the runner RESOLVES, which a
    behavioural test on a non-Windows host cannot reach (the accepted capture
    refuses ``windows_required`` before staging is ever entered). The behavioural
    routing of the staging call is covered by
    ``test_full_orchestration_contract_with_os_test_doubles``.
    """
    import ast
    from term1_ai_worker import a2_seam_native_runner as runner

    source = (REPO_ROOT / "term1_ai_worker" /
              "a2_seam_native_runner.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported = {n.module for n in ast.walk(tree)
                if isinstance(n, ast.ImportFrom) and n.module
                and n.module.startswith("term1_ai_worker")}
    assert "term1_ai_worker.windows_protected_staging" in imported
    assert "term1_ai_worker.windows_stage_security" in imported

    # the accepted boundary module really does expose what the runner calls
    import term1_ai_worker.windows_protected_staging as staging
    import term1_ai_worker.windows_stage_security as security
    for name in ("execute_protected_stage_session",
                 "_build_worker_launcher",
                 "_resolve_worker_python_executable"):
        assert callable(getattr(staging, name)), name
    for name in ("inspect_current_process_token",
                 "logon_worker_token_for_inspection",
                 "inspect_token_handle", "close_win32_handle",
                 "evaluate_custodian_and_worker_tokens"):
        assert callable(getattr(security, name)), name

    # and it builds no containment of its own
    for invented in ("CreateJobObject", "SetTokenInformation",
                     "AssignProcessToJobObject"):
        assert invented not in source, invented


def test_native_runner_worker_spec_carries_no_producer_key(twin, pinned, anchors,
                                                           authorities, tmp_path):
    """The spec that crosses to the unprivileged worker carries bytes, not keys.

    Exercised through the real codec: whatever ``serialize_spec`` emits is what the
    worker receives, so the assertion is made on the serialized form.
    """
    from term1_ai_worker import a2_seam_native_runner as runner
    spec = {
        "captured": dict(twin["captured"]),
        "bundle_dir_name": twin["bundle_dir"].name,
        "lane": seam.LANE_SYNTHETIC_FIXTURE,
        "custody": seam.CUSTODY_SIMULATED,
        "grant": _grant(twin, pinned, authorities),
        "trust_anchors": {
            "execution_authorization":
                authorities["execution_public"].public_bytes_raw(),
            "scratch_root": str(tmp_path / "scratch")},
        "reservation_proof": {"authorization_id": "x" * 64},
        "reservation_binding": {
            "authorization_id": "x" * 64, "high_water_seq": 1,
            "receipt_mac_sha256": "b" * 64, "receipt_key_id": "c" * 16,
            "reservation_sha256": "d" * 64, "custodian_verified_mac": True,
            "custodian_verified_live": True, "state_version": "1"},
        "now_utc": NOW, "high_water": 0,
        "expected_commit": COMMIT, "expected_tree": TREE,
        "expected_deployment_id": DEPLOYMENT, "scientific": True,
        "candidate_source_sha256": hashlib.sha256(
            (REPO_ROOT / "term1_ai_worker" /
             "a2_seam_native_runner.py").read_bytes()).hexdigest(),
        "candidate_source_sha256s": {"candidate_source/__main__.py":
                                     "a" * 64},
    }
    blob = runner.serialize_spec(spec)
    decoded = runner.deserialize_spec(blob)

    # the captured bytes survive the crossing exactly
    assert decoded["captured"] == twin["captured"]
    # the execution PUBLIC key travels (the worker must verify with it)...
    assert decoded["trust_anchors"]["execution_authorization"] == \
        authorities["execution_public"].public_bytes_raw()
    # ...and no producer/issuance/review SECRET does
    assert twin["key"].hex().encode() not in blob
    assert twin["key"] not in blob
    for secret in (b"producer_hmac_key", b"evidence_issuance_key",
                   b"review_private"):
        assert secret not in blob, secret
    # the anchors are a closed set: nothing else rides along
    assert set(decoded["trust_anchors"]) == {"execution_authorization",
                                             "scratch_root"}


def test_native_runner_fixture_builder_insists_on_fabricated(tmp_path):
    """The fabricated fixture is the accepted harness's, and it is synthetic-only."""
    from term1_ai_worker import a2_seam_native_runner as runner
    import term1_ai_worker.synthetic_ipc_harness as harness
    fixture = harness.build_synthetic_accepted_package(tmp_path / "fixture")
    captured = harness.capture_artifact_inventory(fixture.bundle_dir)
    manifest = json.loads(captured["manifest.json"])
    assert manifest["eligibility"]["synthetic_only"] is True
    assert manifest["model"]["model_id"] == "cai_real_da-a2_da_a2_resting_v1"
    # the runner refuses a package that is not marked fabricated
    with pytest.raises(runner.NativeRunnerRefusal) as excinfo:
        runner._require_fabricated_manifest({"eligibility": {"synthetic_only": False}})
    assert excinfo.value.code == "fixture_not_fabricated"
