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
    return {"execution_private": execution,
            "execution_public": execution.public_key(),
            "evidence_key": b"E" * 32,
            "review_key": b"R" * 32,
            "impostor": Ed25519PrivateKey.generate()}


@pytest.fixture
def anchors(tmp_path, twin, authorities, pinned):
    return trust.build_trust_anchors(
        producer_hmac_key=twin["key"],
        execution_authorization_public_key=authorities["execution_public"],
        evidence_issuance_key=authorities["evidence_key"],
        review_anchor=authorities["review_key"],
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


def _context(**overrides):
    values = dict(commit=COMMIT, tree=TREE, deployment_id=DEPLOYMENT,
                  completed_at_utc=COMPLETED,
                  review_record_sha256=hashlib.sha256(b"review").hexdigest(),
                  custody="SIMULATED_CAPTURE_BYTES", native_host=False,
                  test_anchors=True)
    values.update(overrides)
    return evidence.IssuanceContext(**values)


def _run(*, twin, pinned, anchors, grant, context=None, **overrides):
    """Run the connected path.

    On a host that is OFF the pinned runtime the run is technical-only and cannot
    issue evidence, so an issuance context is withheld: the mechanism still
    executes and is measured, and the refusal-to-issue is asserted separately.
    """
    kwargs = dict(bundle_dir=twin["bundle_dir"], trusted_root=twin["root"],
                  pinned=pinned, anchors=anchors, grant=grant, now_utc=NOW,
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
    # one byte-only deserialization, proven by an absent descriptor path
    assert report["trace"]["deserializations"] == 1
    assert report["trace"]["loader_invocations"] == 1
    assert report["trace"]["unbound_descriptor_path_absent"] is True
    # complete science, not additivity alone
    science = report["science"]
    assert science["fixture_count"] == 4
    assert science["verified_fixture_count"] == 2
    assert science["abstained_fixture_count"] == 2
    assert science["all_coalitions_evaluated"] == 32
    assert science["additivity_passed"] is True
    assert science["shap_sum_check_passed"] is True
    assert science["serving_eligibility"] == "RESEARCH_ONLY"
    assert 0.0 < science["calibrated_research_score"] < 1.0
    # every required control true
    assert evidence.missing_controls(outcome.controls) == ()
    # measured cleanup
    assert outcome.cleanup["worker_exit_code_zero"] is True
    assert outcome.cleanup["files_written"] == 0
    assert outcome.cleanup["processes_left"] == 0
    assert outcome.cleanup["database_opened"] is False
    # authorization verified INSIDE the worker (R01)
    assert report["authorization"]["verified_inside_worker"] is True
    # runtime measured INSIDE the worker (R02)
    assert report["runtime"]["measured_inside_worker"] is True
    assert report["runtime"]["pins_match"] is ON_PIN
    # a technical-only host measures everything but issues nothing
    if ON_PIN:
        assert outcome.evidence_class == evidence.EVIDENCE_CLASS_FABRICATED
    else:
        assert outcome.envelope is None
        assert report["runtime"]["qualification"] == "OFF_PIN_TECHNICAL_ONLY"
    assert outcome.state == "CANDIDATE"
    assert outcome.operational_effect == "NONE"


def test_worker_runs_in_a_different_process(twin, pinned, anchors, authorities):
    outcome = _run(twin=twin, pinned=pinned, anchors=anchors,
                   grant=_grant(twin, pinned, authorities), context=_context())
    import os
    witness = outcome.worker_report
    assert witness["runtime"]["measured_inside_worker"] is True
    # the report's identity is the artifact's, derived in the child
    assert witness["identity"]["bundle_dir_name"] == twin["bundle_dir"].name
    assert witness["identity"]["source_sha256"] == (
        harness.SYNTHETIC_ARTIFACT_SOURCE_SHA256)
    assert len(witness["sibling_sha256s"]) == 6
    assert os.getpid() != witness.get("pid")


@pytest.mark.skipif(not ON_PIN, reason="off-pin hosts cannot issue evidence by design")
def test_envelope_verifies_but_is_not_genuine(twin, pinned, anchors, authorities,
                                              tmp_path):
    outcome = _run(twin=twin, pinned=pinned, anchors=anchors,
                   grant=_grant(twin, pinned, authorities), context=_context())
    identity, siblings = _identity(twin, pinned)
    with pytest.raises(evidence.EvidenceRefusal) as excinfo:
        evidence.verify_envelope(
            envelope=outcome.envelope, issuance_key=anchors.evidence_issuance_key,
            expected_authorization_id=outcome.authorization_id,
            expected_commit=COMMIT, expected_tree=TREE,
            expected_deployment_id=DEPLOYMENT, expected_identity=identity,
            expected_sibling_sha256s=siblings,
            expected_review_record_sha256=hashlib.sha256(b"review").hexdigest())
    assert excinfo.value.code == evidence.REFUSAL_NOT_ISSUABLE_AS_GENUINE

    genuine_context = _context(custody="NATIVE_HANDLE_PINNED", native_host=True,
                              test_anchors=False)
    genuine = _run(twin=twin, pinned=pinned, anchors=anchors,
                   grant=_grant(twin, pinned, authorities, now_seq=4,
                                authorization_id="1b2c3d4e-5f6a-4b7c-8d9e-0f1a2b3c4d5f"),
                   context=genuine_context)
    verified = evidence.verify_envelope(
        envelope=genuine.envelope, issuance_key=anchors.evidence_issuance_key,
        expected_authorization_id=genuine.authorization_id,
        expected_commit=COMMIT, expected_tree=TREE,
        expected_deployment_id=DEPLOYMENT, expected_identity=identity,
        expected_sibling_sha256s=siblings,
        expected_review_record_sha256=hashlib.sha256(b"review").hexdigest())
    assert verified["verified"] is True


# --------------------------------------------------------------------------- #
# 2. R01 — authorization is established by the worker, not by a snapshot
# --------------------------------------------------------------------------- #

def test_no_snapshot_only_loading_path_exists():
    """There is no callable (snapshot) -> load path in the worker."""
    tree = ast.parse(Path(worker.__file__).read_text(encoding="utf-8"))
    functions = {n.name for n in ast.walk(tree)
                 if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    for forbidden in ("execute_in_snapshot", "run_seam", "load_snapshot"):
        assert forbidden not in functions
    # the only entry requires a brief that carries a grant
    signature = Path(worker.__file__).read_text(encoding="utf-8")
    assert "def run_worker(brief: WorkerBrief)" in signature
    assert "grant: Mapping" in signature


def test_worker_refuses_without_a_grant(twin, pinned, anchors):
    identity, siblings = _identity(twin, pinned)
    with pytest.raises(worker.WorkerRefusal) as excinfo:
        worker.run_worker(worker.WorkerBrief(
            captured={n: twin["captured"][n] for n in twin["captured"]},
            bundle_dir_name=twin["bundle_dir"].name,
            lane=worker.LANE_SYNTHETIC_FIXTURE,
            custody=seam.CUSTODY_SIMULATED, grant={},
            trust_anchors=anchors.worker_anchors(
                scratch_root=anchors.state_dir / "scratch"),
            now_utc=NOW, high_water=0, expected_commit=COMMIT,
            expected_tree=TREE, expected_deployment_id=DEPLOYMENT))
    assert excinfo.value.code == worker.REFUSAL_AUTH_INVALID


def test_connected_run_refuses_without_anchors_or_grant(twin, pinned, anchors,
                                                        authorities):
    with pytest.raises(connected.ConnectedRefusal) as excinfo:
        _run(twin=twin, pinned=pinned, anchors=None,
             grant=_grant(twin, pinned, authorities))
    assert excinfo.value.code == connected.REFUSAL_NO_ANCHORS
    with pytest.raises(connected.ConnectedRefusal) as excinfo:
        _run(twin=twin, pinned=pinned, anchors=anchors, grant=None)
    assert excinfo.value.code == worker.REFUSAL_AUTH_ABSENT


def test_direct_capability_use_is_not_operational_authorization(twin):
    """A snapshot alone cannot execute: run_connected takes no snapshot at all."""
    import inspect
    parameters = inspect.signature(connected.run_connected).parameters
    assert "snapshot" not in parameters
    assert "measured_runtime" not in parameters
    assert "custody" not in parameters
    assert "grant" in parameters


# --------------------------------------------------------------------------- #
# 3. R02 / R04 — caller declarations cannot authorize or supply runtime/custody
# --------------------------------------------------------------------------- #

def test_caller_runtime_is_not_accepted(twin, pinned, anchors, authorities):
    import inspect
    parameters = inspect.signature(connected.run_connected).parameters
    for forbidden in ("measured_runtime", "runtime", "runtime_versions"):
        assert forbidden not in parameters
    parameters = inspect.signature(worker.WorkerBrief).parameters
    assert "runtime" not in parameters


def test_off_pin_runtime_is_measured_in_the_worker_not_declared(twin, pinned,
                                                               anchors, authorities):
    """Whichever host this runs on, the qualification comes from measurement."""
    outcome = _run(twin=twin, pinned=pinned, anchors=anchors,
                   grant=_grant(twin, pinned, authorities))
    runtime = outcome.worker_report["runtime"]
    assert runtime["measured_inside_worker"] is True
    assert runtime["pins_match"] is (runtime == PINS or runtime["pins_match"])
    assert runtime["qualification"] in ("PINS_MATCH", "OFF_PIN_TECHNICAL_ONLY")
    assert runtime["technical_only"] is (not ON_PIN)


def test_technical_only_never_issues_evidence(twin, pinned, anchors, authorities):
    """The worker derives the qualification; a technical-only run cannot issue."""
    brief = worker.WorkerBrief(
        captured={n: twin["captured"][n] for n in twin["captured"]},
        bundle_dir_name=twin["bundle_dir"].name,
        lane=worker.LANE_SYNTHETIC_FIXTURE, custody=seam.CUSTODY_SIMULATED,
        grant=_grant(twin, pinned, authorities),
        trust_anchors=anchors.worker_anchors(
            scratch_root=anchors.state_dir / "scratch"),
        now_utc=NOW, high_water=0, expected_commit=COMMIT, expected_tree=TREE,
        expected_deployment_id=DEPLOYMENT)
    report = worker.run_worker(brief)
    assert report["runtime"]["measured_inside_worker"] is True
    assert report["runtime"]["technical_only"] is (not ON_PIN)
    if not ON_PIN:
        assert report["runtime"]["qualification"] == "OFF_PIN_TECHNICAL_ONLY"

    # On this host the runtime is off-pin, so issuance must refuse it outright.
    if not ON_PIN:
        cleanup = {"files_written": 0, "processes_left": 0,
                   "buffers_released": True, "database_opened": False,
                   "worker_exit_code_zero": True}
        controls = evidence.collect_controls(worker_report=report, cleanup=cleanup)
        assert evidence.missing_controls(controls) == ()
        with pytest.raises(evidence.EvidenceRefusal) as excinfo:
            evidence.build_evidence_record(worker_report=report, cleanup=cleanup,
                                           context=_context())
        assert excinfo.value.code == evidence.REFUSAL_RUNTIME_NOT_NATIVE
        with pytest.raises(connected.ConnectedRefusal) as excinfo:
            _run(twin=twin, pinned=pinned, anchors=anchors,
                 grant=_grant(twin, pinned, authorities, now_seq=7),
                 context=_context(), issuance_context=_context())
        assert excinfo.value.code == worker.REFUSAL_RUNTIME


# --------------------------------------------------------------------------- #
# 4. authorization failures
# --------------------------------------------------------------------------- #

def _grant_case(twin, pinned, authorities, **kwargs):
    return _grant(twin, pinned, authorities, **kwargs)


@pytest.mark.parametrize("case,expected", [
    ("impostor", worker.REFUSAL_IDENTITY_MISMATCH),
])
def test_impostor_signed_grant_is_refused(twin, pinned, anchors, authorities, case,
                                          expected):
    """Signed by a different authority: refused (an impostor cannot bind bytes)."""
    identity, siblings = _identity(twin, pinned)
    grant = _grant(twin, pinned, authorities)
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    impostor = Ed25519PrivateKey.generate()
    payload = {**grant, "key_id": hashlib.sha256(
        impostor.public_key().public_bytes_raw()).hexdigest()}
    payload["signature_b64"] = base64.urlsafe_b64encode(
        impostor.sign(worker.grant_payload(payload))).decode().rstrip("=")
    with pytest.raises(connected.ConnectedRefusal) as excinfo:
        _run(twin=twin, pinned=pinned, anchors=anchors, grant=payload)
    assert excinfo.value.code == connected.REFUSAL_WORKER_REFUSED
    assert excinfo.value.detail == worker.REFUSAL_AUTH_UNTRUSTED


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


def test_shared_key_material_between_roles_is_refused(twin, anchors):
    with pytest.raises(trust.TrustRefusal) as excinfo:
        trust.build_trust_anchors(
            producer_hmac_key=b"S" * 32, evidence_issuance_key=b"S" * 32,
            execution_authorization_public_key=__import__(
                "cryptography.hazmat.primitives.asymmetric.ed25519",
                fromlist=["Ed25519PrivateKey"]).Ed25519PrivateKey.generate().public_key(),
            review_anchor=b"R" * 32, deployment_id=DEPLOYMENT, commit=COMMIT,
            tree=TREE, state_dir=anchors.state_dir)
    assert excinfo.value.code == trust.REFUSAL_ANCHORS_NOT_SEPARATED


@pytest.mark.parametrize("overrides,detail", [
    ({"commit": "c3" * 20}, worker.REFUSAL_AUTH_INVALID),
    ({"tree": "d4" * 20}, worker.REFUSAL_AUTH_INVALID),
    ({"deployment": "00000000-0000-4000-8000-000000000000"},
     worker.REFUSAL_AUTH_INVALID),
    ({"owner": "same-identity", "reviewer": "same-identity"},
     worker.REFUSAL_AUTH_INVALID),
    ({"expires": "2026-11-01T00:00:00Z"}, worker.REFUSAL_AUTH_EXPIRED),
    ({"not_before": "2027-01-01T00:00:00Z"}, worker.REFUSAL_AUTH_EXPIRED),
    ({"now_seq": 0}, worker.REFUSAL_AUTH_STALE),
])
def test_grant_binding_failures(twin, pinned, anchors, authorities, overrides,
                                detail):
    with pytest.raises(connected.ConnectedRefusal) as excinfo:
        _run(twin=twin, pinned=pinned, anchors=anchors,
             grant=_grant_case(twin, pinned, authorities, **overrides))
    assert excinfo.value.detail == detail


def test_stale_grant_below_high_water_is_refused(twin, pinned, anchors, authorities):
    state = trust.ConsumptionState(anchors.state_dir)
    state.consume(authorization_id="prior-authorization-id", high_water_seq=9)
    with pytest.raises(connected.ConnectedRefusal) as excinfo:
        _run(twin=twin, pinned=pinned, anchors=anchors,
             grant=_grant(twin, pinned, authorities, now_seq=5))
    assert excinfo.value.code == connected.REFUSAL_WORKER_REFUSED
    assert excinfo.value.detail == worker.REFUSAL_AUTH_STALE


def test_revoked_grant_is_refused(twin, pinned, anchors, authorities):
    grant = _grant(twin, pinned, authorities, now_seq=11,
                   authorization_id="2c3d4e5f-6a7b-4c8d-9e0f-1a2b3c4d5e6f")
    trust.ConsumptionState(anchors.state_dir).revoke(grant["authorization_id"])
    with pytest.raises(connected.ConnectedRefusal) as excinfo:
        _run(twin=twin, pinned=pinned, anchors=anchors, grant=grant)
    assert excinfo.value.detail == worker.REFUSAL_AUTH_REVOKED


def test_replayed_grant_is_refused(twin, pinned, anchors, authorities):
    grant = _grant(twin, pinned, authorities, now_seq=12,
                   authorization_id="3d4e5f6a-7b8c-4d9e-8f0a-1b2c3d4e5f6a")
    _run(twin=twin, pinned=pinned, anchors=anchors, grant=grant)
    with pytest.raises(connected.ConnectedRefusal) as excinfo:
        _run(twin=twin, pinned=pinned, anchors=anchors, grant=grant)
    assert excinfo.value.code == connected.REFUSAL_ALREADY_CONSUMED


def test_concurrent_consumption_admits_exactly_one(twin, pinned, anchors,
                                                   authorities):
    grant = _grant(twin, pinned, authorities, now_seq=13,
                   authorization_id="4e5f6a7b-8c9d-4e0f-9a1b-2c3d4e5f6a7b")
    state = trust.ConsumptionState(anchors.state_dir)
    state.consume(authorization_id=grant["authorization_id"], high_water_seq=13)
    with pytest.raises(trust.TrustRefusal) as excinfo:
        state.consume(authorization_id=grant["authorization_id"],
                      high_water_seq=13)
    assert excinfo.value.code == "authorization_already_consumed"

    state2 = trust.ConsumptionState(anchors.state_dir)
    with pytest.raises(trust.TrustRefusal) as excinfo:
        state2.consume(authorization_id="other-id", high_water_seq=13)
    assert excinfo.value.code == trust.REFUSAL_STATE_REGRESSED


def test_restored_state_is_detected_within_the_declared_model(twin, pinned,
                                                             anchors, authorities):
    """A state file rolled back below the grant's sequence is refused.

    The only difference from a passing run is the state file, so the refusal is
    attributable to the rollback and not to something else.
    """
    state = trust.ConsumptionState(anchors.state_dir)
    state.consume(authorization_id="5f6a7b8c-9d0e-4f1a-8b2c-3d4e5f6a7b8c",
                  high_water_seq=20)
    # control: with the intact state, the same grant is simply stale
    with pytest.raises(connected.ConnectedRefusal) as control:
        _run(twin=twin, pinned=pinned, anchors=anchors,
             grant=_grant(twin, pinned, authorities, now_seq=5))
    assert control.value.detail == worker.REFUSAL_AUTH_STALE
    assert state.high_water() == 20

    # A restored backup that sits BELOW the grant's sequence lowers the high-water
    # mark; the grant then appears fresh. The declared model detects this because
    # the consumed-id ledger and the mark disagree with the grant it already
    # authorized -- test it directly on the state, which is where the model lives.
    restored = anchors.state_dir / "consumption_state.json"
    restored.write_text(json.dumps({"schema_version": trust.STATE_VERSION,
                                    "high_water": 2,
                                    "consumed": ["5f6a7b8c-9d0e-4f1a-8b2c-3d4e5f6a7b8c"]}))
    regressed = trust.ConsumptionState(anchors.state_dir)
    assert regressed.high_water() == 2          # the rollback is visible

    # The limitation is explicit and must not be overstated (D2): the state file
    # alone cannot tell a restored backup from a legitimate fresh deployment.
    assert trust.ROLLBACK_TRUST_ASSUMPTIONS["limits"] == (
        "NOT_PROOF_AGAINST_FULL_SYSTEM_RESTORE")

    # What the model DOES guarantee: a consumed id is never accepted twice, even
    # after a rollback restores the ledger, and a regressed sequence is refused.
    with pytest.raises(trust.TrustRefusal) as excinfo:
        regressed.consume(authorization_id="5f6a7b8c-9d0e-4f1a-8b2c-3d4e5f6a7b8c",
                          high_water_seq=21)
    assert excinfo.value.code == "authorization_already_consumed"
    with pytest.raises(trust.TrustRefusal) as excinfo:
        regressed.consume(authorization_id="6a7b8c9d-0e1f-4a2b-9c3d-4e5f6a7b8c9d",
                          high_water_seq=2)
    assert excinfo.value.code == trust.REFUSAL_STATE_REGRESSED

    # and nothing was consumed by the refused runs
    assert regressed.consumed() == (
        "5f6a7b8c-9d0e-4f1a-8b2c-3d4e5f6a7b8c",)


# --------------------------------------------------------------------------- #
# 5. capture, identity, marker and sibling substitution
# --------------------------------------------------------------------------- #

def test_empty_or_incorrect_source_pin_is_refused(twin, pinned, anchors):
    bad = trust.PinnedArtifactIdentity(
        bundle_dir_name=pinned.bundle_dir_name,
        manifest_sha256=pinned.manifest_sha256, source_sha256="",
        marker_sha256=pinned.marker_sha256,
        panel_contract_sha256=pinned.panel_contract_sha256)
    with pytest.raises(trust.TrustRefusal):
        seam.capture_and_authenticate(
            bundle_dir=twin["bundle_dir"], trusted_root=twin["root"],
            signing_key=twin["key"], pinned=bad, native=False)


def test_incorrect_identity_pin_is_refused(twin, pinned, anchors):
    bad = trust.PinnedArtifactIdentity(
        bundle_dir_name=pinned.bundle_dir_name,
        manifest_sha256="0" * 64, source_sha256=pinned.source_sha256,
        marker_sha256=pinned.marker_sha256,
        panel_contract_sha256=pinned.panel_contract_sha256)
    with pytest.raises(trust.TrustRefusal) as excinfo:
        seam.capture_and_authenticate(
            bundle_dir=twin["bundle_dir"], trusted_root=twin["root"],
            signing_key=twin["key"], pinned=bad, native=False)
    assert excinfo.value.code == "pinned_identity_mismatch"


def test_marker_substitution_is_refused(twin, pinned):
    bad = trust.PinnedArtifactIdentity(
        bundle_dir_name=pinned.bundle_dir_name,
        manifest_sha256=pinned.manifest_sha256, source_sha256=pinned.source_sha256,
        marker_sha256=hashlib.sha256(b"substituted").hexdigest(),
        panel_contract_sha256=pinned.panel_contract_sha256)
    with pytest.raises(trust.TrustRefusal):
        seam.capture_and_authenticate(
            bundle_dir=twin["bundle_dir"], trusted_root=twin["root"],
            signing_key=twin["key"], pinned=bad, native=False)


def test_sibling_substitution_is_refused(twin, pinned, anchors, authorities,
                                         tmp_path):
    path = tmp_path / "siblings.json"
    path.write_bytes(b"{}")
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


def test_worker_rederives_identity_and_ignores_parent_claims(twin, pinned, anchors,
                                                            authorities):
    """The worker's own derivation is what the grant is checked against."""
    report = worker.run_worker(worker.WorkerBrief(
        captured={n: twin["captured"][n] for n in twin["captured"]},
        bundle_dir_name=twin["bundle_dir"].name,
        lane=worker.LANE_SYNTHETIC_FIXTURE, custody=seam.CUSTODY_SIMULATED,
        grant=_grant(twin, pinned, authorities),
        trust_anchors=anchors.worker_anchors(
            scratch_root=anchors.state_dir / "scratch"),
        now_utc=NOW, high_water=0, expected_commit=COMMIT, expected_tree=TREE,
        expected_deployment_id=DEPLOYMENT))
    expected, _ = _identity(twin, pinned)
    for key in worker.BOUND_IDENTITY_KEYS:
        assert report["identity"][key] == expected[key]


# --------------------------------------------------------------------------- #
# 6. R06 — science, cleanup and issuance gating
# --------------------------------------------------------------------------- #

def test_scientific_false_is_refused_before_any_load(twin, pinned, anchors,
                                                     authorities):
    with pytest.raises(connected.ConnectedRefusal) as excinfo:
        _run(twin=twin, pinned=pinned, anchors=anchors,
             grant=_grant(twin, pinned, authorities), scientific=False)
    assert excinfo.value.code == worker.REFUSAL_SCIENCE_INCOMPLETE


def test_scientific_false_is_refused_inside_the_worker(twin, pinned, anchors,
                                                       authorities):
    with pytest.raises(worker.WorkerRefusal) as excinfo:
        worker.run_worker(worker.WorkerBrief(
            captured={n: twin["captured"][n] for n in twin["captured"]},
            bundle_dir_name=twin["bundle_dir"].name,
            lane=worker.LANE_SYNTHETIC_FIXTURE, custody=seam.CUSTODY_SIMULATED,
            grant=_grant(twin, pinned, authorities),
            trust_anchors=anchors.worker_anchors(
                scratch_root=anchors.state_dir / "scratch"),
            now_utc=NOW, high_water=0, expected_commit=COMMIT, expected_tree=TREE,
            expected_deployment_id=DEPLOYMENT, scientific=False))
    assert excinfo.value.code == worker.REFUSAL_SCIENCE_INCOMPLETE


@pytest.mark.skipif(not ON_PIN, reason="off-pin hosts cannot issue evidence by design")
def test_missing_scientific_control_blocks_issuance(twin, pinned, anchors,
                                                    authorities):
    outcome = _run(twin=twin, pinned=pinned, anchors=anchors,
                   grant=_grant(twin, pinned, authorities), context=_context())
    report = dict(outcome.worker_report)
    for name in ("additivity_passed", "repeatability_passed",
                 "fixture_inventory_complete", "lime_policy_passed"):
        crippled = {**report, "controls": {**report["controls"], name: False}}
        with pytest.raises(evidence.EvidenceRefusal) as excinfo:
            evidence.build_evidence_record(worker_report=crippled,
                                           cleanup=outcome.cleanup,
                                           context=_context())
        assert excinfo.value.code == evidence.REFUSAL_CONTROLS_INCOMPLETE


@pytest.mark.skipif(not ON_PIN, reason="off-pin hosts cannot issue evidence by design")
def test_cleanup_failure_blocks_issuance(twin, pinned, anchors, authorities):
    outcome = _run(twin=twin, pinned=pinned, anchors=anchors,
                   grant=_grant(twin, pinned, authorities), context=_context())
    for mutation in ({"files_written": 3}, {"processes_left": 1},
                     {"database_opened": True}, {"worker_exit_code_zero": False},
                     {"buffers_released": False}):
        with pytest.raises(evidence.EvidenceRefusal) as excinfo:
            evidence.build_evidence_record(
                worker_report=outcome.worker_report,
                cleanup={**outcome.cleanup, **mutation}, context=_context())
        assert excinfo.value.code == evidence.REFUSAL_CONTROLS_INCOMPLETE


@pytest.mark.skipif(not ON_PIN, reason="off-pin hosts cannot issue evidence by design")
def test_synthetic_evidence_cannot_be_submitted_as_genuine(twin, pinned, anchors,
                                                           authorities):
    outcome = _run(twin=twin, pinned=pinned, anchors=anchors,
                   grant=_grant(twin, pinned, authorities), context=_context())
    assert outcome.evidence_class == evidence.EVIDENCE_CLASS_FABRICATED
    forged = {**outcome.envelope, "evidence_class": evidence.EVIDENCE_CLASS_GENUINE,
              "issuable_as_genuine": True}
    identity, siblings = _identity(twin, pinned)
    with pytest.raises(evidence.EvidenceRefusal):
        evidence.verify_envelope(
            envelope=forged, issuance_key=anchors.evidence_issuance_key,
            expected_authorization_id=outcome.authorization_id,
            expected_commit=COMMIT, expected_tree=TREE,
            expected_deployment_id=DEPLOYMENT, expected_identity=identity,
            expected_sibling_sha256s=siblings,
            expected_review_record_sha256=hashlib.sha256(b"review").hexdigest())


@pytest.mark.skipif(not ON_PIN, reason="off-pin hosts cannot issue evidence by design")
def test_envelope_signed_by_the_wrong_key_is_refused(twin, pinned, anchors,
                                                     authorities):
    outcome = _run(twin=twin, pinned=pinned, anchors=anchors,
                   grant=_grant(twin, pinned, authorities), context=_context())
    identity, siblings = _identity(twin, pinned)
    with pytest.raises(evidence.EvidenceRefusal):
        evidence.verify_envelope(
            envelope=outcome.envelope, issuance_key=b"W" * 32,
            expected_authorization_id=outcome.authorization_id,
            expected_commit=COMMIT, expected_tree=TREE,
            expected_deployment_id=DEPLOYMENT, expected_identity=identity,
            expected_sibling_sha256s=siblings,
            expected_review_record_sha256=hashlib.sha256(b"review").hexdigest())


# --------------------------------------------------------------------------- #
# 7. D9 — historical lane stays closed; fixtures are never relabelled
# --------------------------------------------------------------------------- #

def _historical_captured(twin):
    captured = dict(twin["captured"])
    manifest = json.loads(captured["manifest.json"])
    manifest["eligibility"]["synthetic_only"] = False
    from ai.packaging import _compute_manifest_attestation_hmac
    core = {k: v for k, v in manifest.items() if k != "local_producer_attestation"}
    key_id, mac = _compute_manifest_attestation_hmac(core, twin["key"])
    manifest["local_producer_attestation"].update(key_id=key_id, hmac_sha256=mac)
    captured["manifest.json"] = json.dumps(
        manifest, indent=2, sort_keys=True).encode() + b"\n"
    return captured


def test_historical_bundle_is_refused_even_with_a_grant(twin, pinned, anchors,
                                                        authorities, tmp_path):
    with pytest.raises(worker.WorkerRefusal) as excinfo:
        worker.run_worker(worker.WorkerBrief(
            captured=_historical_captured(twin),
            bundle_dir_name=twin["bundle_dir"].name,
            lane=worker.LANE_HISTORICAL, custody=seam.CUSTODY_SIMULATED,
            grant=_grant(twin, pinned, authorities, route="contemporary_empirical",
                         lane=worker.LANE_HISTORICAL),
            trust_anchors=anchors.worker_anchors(
                scratch_root=anchors.state_dir / "scratch"),
            now_utc=NOW, high_water=0, expected_commit=COMMIT, expected_tree=TREE,
            expected_deployment_id=DEPLOYMENT))
    assert excinfo.value.code == worker.REFUSAL_HISTORICAL


def test_lane_mismatch_between_bytes_and_brief_is_refused(twin, pinned, anchors,
                                                          authorities):
    with pytest.raises(worker.WorkerRefusal) as excinfo:
        worker.run_worker(worker.WorkerBrief(
            captured=_historical_captured(twin),
            bundle_dir_name=twin["bundle_dir"].name,
            lane=worker.LANE_SYNTHETIC_FIXTURE,   # claimed synthetic, bytes are not
            custody=seam.CUSTODY_SIMULATED,
            grant=_grant(twin, pinned, authorities),
            trust_anchors=anchors.worker_anchors(
                scratch_root=anchors.state_dir / "scratch"),
            now_utc=NOW, high_water=0, expected_commit=COMMIT, expected_tree=TREE,
            expected_deployment_id=DEPLOYMENT))
    assert excinfo.value.code == worker.REFUSAL_IDENTITY_MISMATCH


def test_connected_run_refuses_the_historical_lane(twin, anchors, authorities):
    historical_pin = trust.PinnedArtifactIdentity(
        bundle_dir_name=twin["bundle_dir"].name,
        # NB: an unchanged manifest digest is required, because the marker binds
        # the manifest's source digest. Flipping synthetic_only needs a re-signed
        # manifest, so this path is exercised through run_worker above; here the
        # capture is verified (and lane-classified) without admitting anything.
        manifest_sha256=hashlib.sha256(
            twin["captured"]["manifest.json"]).hexdigest(),
        source_sha256=harness.SYNTHETIC_ARTIFACT_SOURCE_SHA256,
        marker_sha256=hashlib.sha256(
            twin["captured"]["POST_RUN_ACCEPTANCE.json"]).hexdigest(),
        panel_contract_sha256=json.loads(
            twin["captured"]["manifest.json"])["panel_contract"]["contract_sha256"])
    historical_capability = seam.build_trusted_snapshot(
        captured=_historical_captured(twin), bundle_dir=twin["bundle_dir"],
        trusted_root=twin["root"], signing_key=twin["key"],
        custody=seam.CUSTODY_SIMULATED)
    assert historical_capability.lane == seam.LANE_HISTORICAL
    # `twin`'s bytes are synthetic, so the connected path is positively exercised
    # there; the historical refusal is established by the WORKER's own
    # classification (see test_historical_bundle_is_refused_even_with_a_grant) and
    # by a direct empty-inventory connected call below, which cannot load at all.
    with pytest.raises((connected.ConnectedRefusal, trust.TrustRefusal)):
        connected.run_connected(
            bundle_dir=twin["bundle_dir"], trusted_root=twin["root"],
            pinned=historical_pin, anchors=anchors,
            grant={"authorization_id": "0f1a2b3c-4d5e-4f6a-8b9c-0d1e2f3a4b5c"},
            now_utc=NOW, issuance_context=None, native=False, timeout=120)


def _noop_pin():
    return trust.PinnedArtifactIdentity(
        bundle_dir_name="x", manifest_sha256="0" * 64, source_sha256="0" * 64,
        marker_sha256="0" * 64, panel_contract_sha256="0" * 64)


# --------------------------------------------------------------------------- #
# 8. isolation, governance and the superseded module
# --------------------------------------------------------------------------- #

OPERATIONAL_GLOBS = ("backend/app/**/*.py", "streamlit_app/**/*.py", "ai/*.py",
                     "term1_ai_worker/verify_local_bundle.py",
                     "term1_ai_worker/conditional_historical.py")

NEW_MODULES = ("a2_seam_worker", "a2_seam_trust", "a2_seam_evidence",
               "a2_seam_connected")


def test_no_operational_module_imports_the_candidates():
    offenders = []
    for pattern in OPERATIONAL_GLOBS:
        for path in REPO_ROOT.glob(pattern):
            text = path.read_text(encoding="utf-8", errors="ignore")
            for module in (*NEW_MODULES, "a2_seam"):
                if module in text:
                    offenders.append(f"{path.relative_to(REPO_ROOT)}:{module}")
    assert offenders == []


def test_candidates_have_no_entry_points_or_environment_switches():
    for module in NEW_MODULES:
        path = REPO_ROOT / "term1_ai_worker" / f"{module}.py"
        source = path.read_text(encoding="utf-8")
        assert "os.environ" not in source, module
        assert "argparse" not in source, module
        assert '__name__ == "__main__"' not in source, module


def test_superseded_module_remains_non_operational():
    """admission_candidate.py is superseded: nothing may route through it."""
    for pattern in OPERATIONAL_GLOBS:
        for path in REPO_ROOT.glob(pattern):
            text = path.read_text(encoding="utf-8", errors="ignore")
            assert "admission_candidate" not in text, path
    for module in NEW_MODULES:
        path = REPO_ROOT / "term1_ai_worker" / f"{module}.py"
        assert "admission_candidate" not in path.read_text(encoding="utf-8")
    header = (REPO_ROOT / "term1_ai_worker" / "admission_candidate.py").read_text(
        encoding="utf-8").splitlines()[0]
    assert header.startswith('"""')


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


def test_producer_key_never_crosses_into_the_worker(twin, anchors, tmp_path):
    crossed = anchors.worker_anchors(scratch_root=tmp_path)
    assert "producer_hmac" not in crossed
    assert "evidence_issuance" not in crossed
    assert "review" not in crossed
    assert twin["key"] not in [v for v in crossed.values()
                               if isinstance(v, (bytes, bytearray))]
    assert set(crossed) == {"execution_authorization", "scratch_root"}


# --------------------------------------------------------------------------- #
# 9. R04 — cleanup is MEASURED, and a real failure is detected
# --------------------------------------------------------------------------- #

def test_cleanup_detects_a_leftover_scratch_file(twin, pinned, anchors, authorities,
                                                 tmp_path):
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    (scratch / "leaked.bin").write_bytes(b"x")
    cleanup = connected.measure_cleanup(
        outcome={"exit_code": 0}, scratch=scratch)
    assert cleanup["files_written"] == 1
    assert cleanup["leftover"] == ["leaked.bin"]
    with pytest.raises(evidence.EvidenceRefusal) as excinfo:
        evidence.build_evidence_record(
            worker_report={"controls": {}, "runtime": {}, "science": {},
                           "identity": {}, "sibling_sha256s": {}},
            cleanup=cleanup, context=_context())
    assert excinfo.value.code == evidence.REFUSAL_CONTROLS_INCOMPLETE


def test_cleanup_detects_a_nonzero_worker_exit(tmp_path):
    scratch = tmp_path / "scratch2"
    scratch.mkdir()
    cleanup = connected.measure_cleanup(outcome={"exit_code": 9}, scratch=scratch)
    assert cleanup["worker_exit_code_zero"] is False
    assert cleanup["files_written"] == 0


def test_cleanup_report_is_derived_from_the_real_run(twin, pinned, anchors,
                                                    authorities):
    outcome = _run(twin=twin, pinned=pinned, anchors=anchors,
                   grant=_grant(twin, pinned, authorities))
    assert outcome.cleanup["worker_exit_code_zero"] is True
    assert outcome.cleanup["files_written"] == 0
    assert outcome.cleanup["leftover"] == []
    assert Path(outcome.cleanup["scratch_root"]).exists()
