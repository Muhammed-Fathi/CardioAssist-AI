"""V9 — prepared contemporary empirical route refuses without genuine authority.

These tests prove the route is PREPARED and CLOSED. Nothing here loads the original
artifact, touches the owner's keys, or claims a Windows execution. Every artifact in
these tests is fabricated and every authority is generated in-test and labelled
test-only.

The three things that must hold today:

1. the route refuses at the custodian gate and at the worker gate;
2. a FABRICATED authority can never authorize the original artifact, even when the
   signatures are perfectly valid for the fabricated route;
3. the historical lane and all governance remain exactly as accepted.

They also pin the engineering that a future ratified run will reuse, so a later
"small fix" cannot quietly widen the gate.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from term1_ai_worker import a2_seam_worker as worker
from term1_ai_worker import empirical_candidate as candidate
from term1_ai_worker import a2_seam_evidence as evidence
from term1_ai_worker import empirical_authorization as ea

COMMIT = "c1" * 20
TREE = "d2" * 20


# --------------------------------------------------------------------------- #
# The prepared route is closed at BOTH gates
# --------------------------------------------------------------------------- #

def test_v9_the_original_artifact_identity_is_self_consistent():
    """The published identity and the compiled panel contract must agree."""
    identity = candidate.original_artifact_identity()
    assert set(identity) == set(ea.IDENTITY_KEYS)
    assert identity["manifest_sha256"] == (
        "089f931be27be67606b9d2622beea54208976f1743a70909029619f50a6e5d4a")
    assert identity["source_sha256"] == (
        "a74b7efa387bc9d108d7d0115d831fe9b414b29ae7124f331b622b4efa0427c8")
    assert identity["panel_contract_sha256"] == (
        "c18ad4cd2cf08f6fefb2e340573760da7000bc1d8eb4ad38783b873c018e57b8")
    # the digest in the constant is the ACCEPTED panel's own digest, recomputed
    assert candidate.panel_contract_digest() == identity["panel_contract_sha256"]
    assert identity["execution_profile"] == "CLEVELAND_D047_FROZEN_V1"
    assert identity["model_id"] == "cai_real_da-a2_da_a2_resting_v1"
    assert identity["model_version"] == "0.2.0"


def test_v9_a_foreign_or_drifted_identity_is_refused():
    """Any artifact that is not the authorized one is refused by identity."""
    good = candidate.ORIGINAL_ARTIFACT
    for key, wrong in (("manifest_sha256", "0" * 64),
                       ("source_sha256", "1" * 64),
                       ("panel_contract_sha256", "2" * 64),
                       ("model_version", "0.3.0"),
                       ("bundle_dir_name", "cai_real_something_else")):
        with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
            candidate.verify_original_artifact({**good, key: wrong})
        assert excinfo.value.code == candidate.REFUSAL_ARTIFACT_FOREIGN
        assert key in excinfo.value.detail
    # a missing identity is refused, not defaulted
    with pytest.raises(candidate.EmpiricalCandidateRefusal):
        candidate.verify_original_artifact({})


def test_v9_the_custodian_gate_refuses_today():
    """No operational authority: the gate cannot return a ticket for the real artifact.

    V10 kept every V9 refusal and made the ORDER explicit: the boundary is resolved
    first, so the production entry refuses with ``genuine_authority_not_provisioned``
    before it examines a policy, a grant or a byte of the artifact.
    """
    identity = candidate.original_artifact_identity()
    with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
        candidate.authorize_empirical_execution(
            expected_identity=identity, captured={}, grant={}, registry_entry={},
            policy={}, now_utc="2026-12-02T00:00:00Z")
    assert excinfo.value.code == candidate.REFUSAL_GENUINE_AUTHORITY_ABSENT
    assert candidate.policy_ratified() is False
    assert candidate.policy_digest() is None
    assert candidate.genuine_authorities_absent() == {"operational_boundary": True}
    from term1_ai_worker import empirical_authority as _authority_module
    assert _authority_module.installed_operational_report()["installed"] is False


def test_v9_the_policy_and_authority_cannot_be_created_from_inside_the_candidate():
    """Ratification and provisioning are owner acts, refused by this module."""
    with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
        candidate.ratify_empirical_policy(**{k: "x" for k in
                                             candidate.POLICY_KEYS})
    assert excinfo.value.code == candidate.REFUSAL_POLICY_NOT_RATIFIED
    for attempt in (candidate.register_genuine_authority,
                    candidate.provision_genuine_authority):
        with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
            attempt("key", b"k" * 32)
        assert excinfo.value.code == candidate.REFUSAL_GENUINE_AUTHORITY_ABSENT
    # V10: there is no module-level registry of authorities at all — trust lives in a
    # boundary OBJECT, and the operational one is None. Nothing can be registered here.
    from term1_ai_worker import empirical_authority as _authority_module
    assert _authority_module.installed_operational_report()["installed"] is False
    assert not hasattr(candidate, "GENUINE_EXECUTION_AUTHORITIES")
    assert not hasattr(candidate, "GENUINE_EVIDENCE_AUTHORITIES")
    assert not hasattr(candidate, "GENUINE_REVIEW_ANCHORS")
    # and the declared policy stays empty afterwards
    assert candidate.RATIFIED_POLICY == {}


# --------------------------------------------------------------------------- #
# Worker-side gate: refuses before any deserialization
# --------------------------------------------------------------------------- #

def test_v9_the_worker_gate_refuses_the_empirical_lane_today():
    """V10: the worker gate now takes ANCHORS rather than a claimed ``verified`` flag.

    The V9 property is preserved exactly — nothing fabricated can reach the lane — but
    the mechanism changed: a caller-supplied ``authorization_verified=True`` no longer
    has a parameter to occupy, because the gate verifies signatures itself.
    """
    # no boundary at all: refused before anything is examined
    with pytest.raises(worker.WorkerRefusal) as excinfo:
        candidate.empirical_lane_gate(
            lane=candidate.LANE_CONTEMPORARY_EMPIRICAL, policy=None, boundary=None,
            grant=None, registry_entry=None, now_utc="2026-12-02T00:00:00Z",
            measured_runtime_versions=candidate.expected_runtime(),
            authenticated_identity=None)
    assert excinfo.value.code == candidate.REFUSAL_ANCHOR_UNTRUSTED

    # there is no ``authorization_verified`` parameter to lie with
    import inspect
    signature = inspect.signature(candidate.empirical_lane_gate)
    assert "authorization_verified" not in signature.parameters
    assert "boundary" in signature.parameters
    assert "captured" in signature.parameters

    # the historical lane is untouched: it refuses unconditionally, with its own code
    with pytest.raises(worker.WorkerRefusal) as excinfo:
        candidate.empirical_lane_gate(
            lane=worker.LANE_HISTORICAL, policy=None, boundary=None, grant=None,
            registry_entry=None, now_utc="2026-12-02T00:00:00Z",
            measured_runtime_versions={}, authenticated_identity=None)
    assert excinfo.value.code == worker.REFUSAL_HISTORICAL

    # any other lane is a mismatch, never a silent pass
    with pytest.raises(worker.WorkerRefusal) as excinfo:
        candidate.empirical_lane_gate(
            lane=worker.LANE_SYNTHETIC_FIXTURE, policy=None, boundary=None,
            grant=None, registry_entry=None, now_utc="2026-12-02T00:00:00Z",
            measured_runtime_versions={}, authenticated_identity=None)
    assert excinfo.value.code == candidate.REFUSAL_WRONG_LANE


def test_v9_the_worker_refuses_the_empirical_lane_before_loading(tmp_path):
    """Driving the REAL worker with this lane must refuse, and must not construct.

    The capture is a real fabricated accepted-twin package, so the worker gets all the
    way past capture parsing, identity derivation and lane derivation. The refusal
    therefore comes from the LANE GATE, before any authorization or deserialization --
    which is exactly the property under test.
    """
    from term1_ai_worker import a2_seam, synthetic_ipc_harness as harness

    fixture = harness.build_synthetic_accepted_package(tmp_path / "fixture")
    captured = harness.capture_artifact_inventory(fixture.bundle_dir)
    brief = worker.WorkerBrief(
        captured=captured, bundle_dir_name=fixture.bundle_dir.name,
        lane=worker.LANE_CONTEMPORARY_EMPIRICAL,
        custody="SIMULATED_CAPTURE_BYTES", grant={}, trust_anchors={},
        now_utc="2026-01-01T00:00:00Z", high_water=0,
        expected_commit=COMMIT, expected_tree=TREE,
        expected_deployment_id="deployment")
    # The fabricated package carries ``synthetic_only`` in its manifest, so the worker
    # derives the SYNTHETIC lane and refuses the mismatch BEFORE the empirical gate.
    # That is a correct refusal, but it does not prove the gate fires, so it is only
    # half of this test.
    with pytest.raises(worker.WorkerRefusal) as excinfo:
        worker.run_worker(brief)
    assert excinfo.value.code == worker.REFUSAL_IDENTITY_MISMATCH

    # To reach the gate the derived lane must MATCH. Patch only the manifest's
    # eligibility flag (a value in the FABRICATED fixture, not in any real artifact),
    # keeping the six sibling digests and the files table valid.
    manifest = json.loads(captured["manifest.json"])
    manifest["eligibility"] = {**manifest.get("eligibility", {}),
                               "synthetic_only": False}
    tampered = dict(captured)
    tampered["manifest.json"] = json.dumps(manifest, indent=2,
                                           sort_keys=True).encode() + b"\n"
    # the files table does not cover the manifest itself, so the digests still hold
    derived = worker.derive_identity_from_bytes(tampered)

    # V9 FINDING, pinned deliberately: the worker's own byte-derived lane rule is
    # ``synthetic_fixture if synthetic_only else historical_artifact``. There is NO
    # derivation that yields ``contemporary_empirical`` from the authenticated bytes.
    # A non-synthetic artifact therefore derives the HISTORICAL lane and is refused by
    # the unconditional historical gate -- which is the correct, safe behaviour today,
    # and which means lane derivation for the empirical route is an ABSENT
    # genuine-route component, not something this preparation may invent.
    assert derived["lane"] == worker.LANE_HISTORICAL
    lane_brief = worker.WorkerBrief(
        captured=tampered, bundle_dir_name=fixture.bundle_dir.name,
        lane=worker.LANE_CONTEMPORARY_EMPIRICAL,
        custody="SIMULATED_CAPTURE_BYTES", grant={}, trust_anchors={},
        now_utc="2026-01-01T00:00:00Z", high_water=0,
        expected_commit=COMMIT, expected_tree=TREE,
        expected_deployment_id="deployment")
    with pytest.raises(worker.WorkerRefusal) as excinfo:
        worker.run_worker(lane_brief)
    # the brief declares the empirical lane but the BYTES derive the historical one, so
    # the lane-mismatch guard refuses before the empirical gate. Both guards are real;
    # this one is what a genuine route must solve (lane derivation, decision D10).
    assert excinfo.value.code == worker.REFUSAL_IDENTITY_MISMATCH
    assert a2_seam is not None


def test_v9_a_fabricated_authorization_cannot_reach_the_original_artifact():
    """Fabricated material is refused by BOTH gates, not by one of them."""
    identity = candidate.original_artifact_identity()
    with pytest.raises(candidate.EmpiricalCandidateRefusal):
        candidate.assert_fabricated_material_cannot_authorize(
            route=candidate.LANE_CONTEMPORARY_EMPIRICAL,
            authorization_verified=True,
            provenance=evidence.AuthorityProvenance.fabricated())

    class FabricatedProvenance:
        test_only = True

    with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
        candidate.assert_fabricated_material_cannot_authorize(
            route=candidate.LANE_CONTEMPORARY_EMPIRICAL,
            authorization_verified=True, provenance=FabricatedProvenance())
    assert excinfo.value.code == candidate.REFUSAL_GENUINE_AUTHORITY_ABSENT

    # and the custodian side refuses the same material for the same reason: the
    # operational boundary is absent, so no caller-supplied anchor dict is consulted
    with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
        candidate.authorize_empirical_execution(
            expected_identity=identity, grant={"fabricated": True},
            captured={"fabricated": True}, registry_entry={"fabricated": True},
            policy={"fabricated": True}, now_utc="2026-12-02T00:00:00Z")
    assert excinfo.value.code == candidate.REFUSAL_GENUINE_AUTHORITY_ABSENT
    # a caller cannot smuggle an anchor mapping in place of a boundary object
    with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
        candidate.authorize_empirical_execution(
            expected_identity=identity, grant={"fabricated": True},
            captured={"fabricated": True}, registry_entry={"fabricated": True},
            policy={"fabricated": True}, now_utc="2026-12-02T00:00:00Z",
            boundary={"anchors": "fabricated"})
    assert excinfo.value.code == candidate.REFUSAL_ANCHOR_UNTRUSTED


# --------------------------------------------------------------------------- #
# Reuse map: the accepted components are the real ones
# --------------------------------------------------------------------------- #

def test_v9_the_route_binds_the_accepted_components_not_copies():
    """Every reused piece is the accepted implementation, imported not re-typed."""
    import inspect

    from term1_ai_worker import a2_seam, a2_seam_trust, conditional_historical
    from term1_ai_worker import producer_compatibility

    # the pins come from the accepted single source
    assert candidate.expected_runtime() == dict(producer_compatibility.CANDIDATE_PINS)
    assert set(candidate.expected_runtime()) == set(ea.VERSION_KEYS)
    # the capture, the warnings scope and the quarantine fast path are the accepted ones
    assert candidate.__doc__ is not None
    assert a2_seam.capture_and_authenticate.__module__ == "term1_ai_worker.a2_seam"
    assert conditional_historical.warnings_strict_scope.__module__ == \
        "term1_ai_worker.conditional_historical"
    assert conditional_historical.require_quarantine_free.__module__ == \
        "term1_ai_worker.conditional_historical"
    assert issubclass(a2_seam_trust.TrustRefusal, Exception)
    # this module adds no loader, no parser and no crypto of its own
    source = inspect.getsource(candidate)
    for forbidden in ("import joblib", "joblib.load", "pickle.load",
                      "hmac.new", "def canonical_json", "json.loads(open"):
        assert forbidden not in source, forbidden


def test_v9_the_condition_set_is_declared_and_unobserved():
    """The future run's conditions are declared; nothing is pre-filled."""
    report = candidate.condition_report()
    assert report["policy_ratified"] is False
    assert report["historical_admission"] == "CLOSED"
    assert report["historical_producer_versions"] == "UNPROVEN"
    assert report["historical_reproducibility"] == "UNPROVEN"
    assert report["clinical_validity"] == "NOT_ASSESSED"
    assert report["operational_effect"] == "NONE"
    assert all(value is None for value in report["observations"].values())
    assert set(report["observations"]) == set(candidate.REQUIRED_EXECUTION_CONDITIONS)
    # every required condition named in the ratification draft is present
    for required in ("original_producer_hmac_authenticated",
                     "acceptance_marker_verified", "quarantine_absent",
                     "native_custody_continuous",
                     "single_exact_byte_deserialization", "warnings_strict_scope",
                     "pinned_runtime_measured", "fixed_fabricated_fixtures",
                     "independent_raw_and_calibrated_numerics",
                     "all_32_coalitions_evaluated",
                     "lime_quality_and_withholding_policy",
                     "repeatability_verified", "missingness_verified",
                     "refusal_controls_measured", "cleanup_verified",
                     "independent_review_bound"):
        assert required in report["required"], required
    assert report["structural"] == ["runtime_persistence_none"]


def test_v9_the_offline_validity_interval_is_not_silently_chosen():
    """D1 is a decision, not a default: no interval exists to read."""
    assert "not_before_utc" in candidate.POLICY_KEYS
    assert "expires_at_utc" in candidate.POLICY_KEYS
    # V10 chose the bound explicitly rather than leaving it to chance
    assert candidate.MAX_VALIDITY_SECONDS == 24 * 60 * 60
    assert "not_before_utc" not in candidate.RATIFIED_POLICY
    assert "expires_at_utc" not in candidate.RATIFIED_POLICY
    # and the accepted schema is the one a future record must satisfy
    assert ea.AUTH_SCHEMA_VERSION == "term1.a2.empirical-authorization/v1"
    assert ea.EVIDENCE_SCHEMA_VERSION == "term1.a2.empirical-evidence/v1"
    assert ea.CANDIDATE_PINS == candidate.expected_runtime()
    # the proposed grant wording exists as a document, not as an issued grant
    draft = (Path(__file__).resolve().parents[2]
             / "docs/term1/TERM1_A1_EMPIRICAL_RATIFICATION_DRAFT.md")
    text = draft.read_text(encoding="utf-8")
    assert "NOT GRANTED" in text
    assert "AUTHORIZE-TERM1-A2-EMPIRICAL-COMPATIBILITY-V1" in text


def test_v9_the_historical_gate_and_governance_are_unchanged():
    """Nothing in this preparation opens the historical route."""
    from term1_ai_worker import a2_seam as seam
    governance = dict(seam.GOVERNANCE_CONSTANTS)
    assert governance["historical_admission"] == "CLOSED"
    assert governance["historical_provenance"] == "UNRESOLVED"
    assert governance["historical_producer_versions"] == "UNPROVEN"
    assert governance["historical_reproducibility"] == "UNPROVEN"
    assert governance["legacy_evidence_issuance"] == "CLOSED"
    assert governance["a2_state"] == "NOT_RUN"
    assert governance["a3_state"] == "NOT_AUTHORIZED"
    assert governance["b_state"] == "NOT_AUTHORIZED"
    assert governance["clinical_use_authorized"] is False
    assert governance["serving_eligibility"] == "RESEARCH_ONLY"
    assert candidate.HISTORICAL_ADMISSION == "CLOSED"

    # the historical lane still refuses inside the worker, before any interpretation
    assert worker.REFUSAL_HISTORICAL == "historical_loading_not_ratified"
    # and historical evidence issuance remains an unconditional refusing stub
    with pytest.raises(ea.EmpiricalEvidenceRefusal) as excinfo:
        ea.build_empirical_evidence_record()
    assert excinfo.value.code == "historical_evidence_issuance_closed"


def test_v9_a_ratified_policy_would_need_every_key_and_still_refuse_execution():
    """Even a complete-looking policy does not unlock the route by itself."""
    # simulate a complete-looking policy in a COPY: the module's registry is untouched
    complete = {key: "value" for key in candidate.POLICY_KEYS}
    complete["reference_evidence_sha256"] = "3" * 64
    complete["attestation"] = {"scheme": candidate.POLICY_ATTESTATION_SCHEME,
                               "key_id": "0" * 64, "signature_b64": "AAAA"}
    # V10: a complete-looking dict is now REJECTED FIELD BY FIELD rather than accepted
    # by truthiness, which is the F01 correction
    with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
        candidate.validate_policy(complete, now_utc="2026-12-02T00:00:00Z")
    assert excinfo.value.code == candidate.REFUSAL_POLICY_MALFORMED
    # and the module's own policy is still not ratified
    assert candidate.policy_ratified() is False
