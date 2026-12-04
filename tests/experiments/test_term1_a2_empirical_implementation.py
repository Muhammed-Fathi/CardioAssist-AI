"""V10 — the empirical route's authorization, execution and evidence, for real.

These tests exercise the IMPLEMENTED mechanism, not a preparation document:

* F01 — strict, field-specific policy validation with real conditional nullability;
* F02 — real Ed25519 trust-anchor binding, verified inside the worker;
* F03 — the bounded empirical verification eligibility gate;
* F04 — custodian entry, worker-side authorization, exact-byte construction, the
  accepted scientific battery, measured cleanup, intermediate evidence, independent
  review and independent verification.

Everything here uses FABRICATED material: fabricated bundles, fabricated keys, a
test-only boundary whose target is the fabricated artifact. Nothing loads the owner's
artifact, provisions an authority or issues genuine evidence — and several tests exist
precisely to prove those refusals.

The V9 module is kept unchanged next to this one for the historical record of what was
CLOSED before the implementation; these tests are what V10 adds.
"""
from __future__ import annotations

import pytest

from term1_ai_worker import a2_seam_worker as worker
from term1_ai_worker import empirical_candidate as candidate
from term1_ai_worker import empirical_runner as runner
from term1_ai_worker import empirical_verification as verification


# --------------------------------------------------------------------------- #
# F01 — strict policy validation
# --------------------------------------------------------------------------- #

def _policy(**overrides):
    """A valid fabricated policy, from a real route."""
    route = _route()
    policy = dict(route.policy)
    policy.update(overrides)
    return policy


_ROUTE_CACHE: list = []


def _route(tmp_path=None):
    """One fabricated route per module, built lazily."""
    if not _ROUTE_CACHE:
        import tempfile
        from pathlib import Path
        root = Path(tmp_path) if tmp_path is not None else Path(
            tempfile.mkdtemp(prefix="cai-v10-"))
        _ROUTE_CACHE.append(verification.build_fabricated_route(root))
    return _ROUTE_CACHE[0]


@pytest.fixture(scope="module", autouse=True)
def _harness_env():
    import os
    previous = os.environ.get("CARDIOASSIST_A2_ENGINEERING_HARNESS")
    os.environ["CARDIOASSIST_A2_ENGINEERING_HARNESS"] = "1"
    yield
    if previous is None:
        os.environ.pop("CARDIOASSIST_A2_ENGINEERING_HARNESS", None)
    else:
        os.environ["CARDIOASSIST_A2_ENGINEERING_HARNESS"] = previous


def test_f01_not_available_with_a_null_reference_is_valid():
    """The exact case the old ``all(values())`` test could never accept."""
    route = _route()
    policy = dict(route.policy)
    assert policy["reference_status"] == "NOT_AVAILABLE"
    assert policy["reference_evidence_sha256"] is None
    validated = candidate.validate_policy(
        policy, now_utc=route.now_utc, anchor=route.boundary.review_public)
    assert validated["reference_status"] == "NOT_AVAILABLE"
    # and the truthiness helper agrees, because it now delegates to the same check
    assert candidate.policy_ratified(policy) is True


def test_f01_not_available_must_carry_exactly_none():
    route = _route()
    for bad in ("3" * 64, "", 0, False):
        policy = {**route.policy, "reference_evidence_sha256": bad}
        with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
            candidate.validate_policy(policy, now_utc=route.now_utc)
        assert excinfo.value.code == candidate.REFUSAL_POLICY_MALFORMED


def test_f01_authenticated_match_requires_a_real_digest():
    route = _route()
    for bad in (None, "short", "Z" * 64):
        policy = {**route.policy, "reference_status": "AUTHENTICATED_MATCH",
                  "reference_evidence_sha256": bad}
        with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
            candidate.validate_policy(policy, now_utc=route.now_utc)
        assert excinfo.value.code == candidate.REFUSAL_POLICY_MALFORMED


def test_f01_a_missing_or_extra_field_is_malformed_not_unratified():
    route = _route()
    for mutation in (lambda p: p.pop("revocation_procedure"),
                     lambda p: p.update({"extra": 1}),
                     lambda p: p.pop("attestation")):
        policy = dict(route.policy)
        mutation(policy)
        with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
            candidate.validate_policy(policy, now_utc=route.now_utc)
        assert excinfo.value.code in (
            candidate.REFUSAL_POLICY_MALFORMED, candidate.REFUSAL_POLICY_UNSIGNED)


def test_f01_the_validity_interval_is_ordered_and_bounded():
    route = _route()
    # not-before after expiry
    with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
        candidate.validate_policy(
            {**route.policy, "not_before_utc": "2026-12-02T23:00:00Z",
             "expires_at_utc": "2026-12-02T01:00:00Z"}, now_utc=route.now_utc)
    assert excinfo.value.code == candidate.REFUSAL_POLICY_INTERVAL
    # longer than 24 h
    with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
        candidate.validate_policy(
            {**route.policy, "not_before_utc": "2026-12-01T00:00:00Z",
             "expires_at_utc": "2026-12-02T23:59:59Z"}, now_utc=route.now_utc)
    assert excinfo.value.code == candidate.REFUSAL_POLICY_INTERVAL
    assert candidate.MAX_VALIDITY_SECONDS == 24 * 60 * 60


def test_f01_expiry_and_not_yet_valid_are_distinguished():
    route = _route()
    with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
        candidate.validate_policy(route.policy, now_utc="2027-01-01T00:00:00Z")
    assert excinfo.value.code == candidate.REFUSAL_POLICY_EXPIRED
    with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
        candidate.validate_policy(route.policy, now_utc="2026-11-01T00:00:00Z")
    assert excinfo.value.code == candidate.REFUSAL_POLICY_NOT_YET_VALID


def test_f01_the_reviewer_cannot_be_the_owner():
    route = _route()
    with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
        candidate.validate_policy(
            {**route.policy, "reviewer_id": route.policy["owner_id"]},
            now_utc=route.now_utc)
    assert excinfo.value.code == candidate.REFUSAL_POLICY_CONFLICT


def test_f01_the_policy_attestation_is_required_and_verified():
    route = _route()
    unsigned = {key: value for key, value in route.policy.items()
                if key != "attestation"}
    with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
        candidate.validate_policy(unsigned, now_utc=route.now_utc)
    assert excinfo.value.code == candidate.REFUSAL_POLICY_MALFORMED
    # a signature over different bytes does not verify
    tampered = {**route.policy, "expires_at_utc": "2026-12-02T23:00:00Z"}
    with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
        candidate.validate_policy(tampered, now_utc=route.now_utc,
                                  anchor=route.boundary.review_public)
    assert excinfo.value.code == candidate.REFUSAL_POLICY_UNSIGNED
    # a foreign anchor cannot attest it
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
        candidate.validate_policy(route.policy, now_utc=route.now_utc,
                                  anchor=Ed25519PrivateKey.generate().public_key())
    assert excinfo.value.code == candidate.REFUSAL_ANCHOR_UNTRUSTED


def test_f01_the_policy_names_the_anchor_that_attests_it():
    """A decorative anchor field would let the record be paired with any authority."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    route = _route()
    other = candidate.public_key_digest(
        Ed25519PrivateKey.generate().public_key())
    policy = {**route.policy, "review_anchor_sha256": other}
    with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
        candidate.validate_policy(policy, now_utc=route.now_utc)
    assert excinfo.value.code == candidate.REFUSAL_POLICY_UNSIGNED


def test_f01_the_policy_digest_is_recomputed_not_declared():
    route = _route()
    digest = candidate.policy_digest_of(route.policy)
    assert digest == candidate.policy_digest_of(dict(route.policy))
    with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
        candidate.verify_execution_authorization(
            grant={**route.authorization, "policy_digest": "0" * 64},
            boundary=route.boundary, policy=route.policy, now_utc=route.now_utc,
            measured_runtime_versions=route.measured_runtime,
            expected_identity=route.identity,
            marker_sha256=route.identity["marker_sha256"],
            sibling_sha256s=candidate.authenticate_capture(
                captured=route.captured, boundary=route.boundary)[1])
    assert excinfo.value.code in (candidate.REFUSAL_SIGNATURE_INVALID,
                                  candidate.REFUSAL_POLICY_DIGEST)


# --------------------------------------------------------------------------- #
# F02/D3 — trust anchors are real, separated and independently verified
# --------------------------------------------------------------------------- #

def test_f02_the_four_roles_use_distinct_key_material():
    route = _route()
    digests = route.boundary.role_digests()
    assert set(digests) == set(candidate.TRUST_ROLES)
    assert len(set(digests.values())) == 4


def test_f02_role_reuse_is_refused_at_provisioning():
    route = _route()
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    shared = Ed25519PrivateKey.generate()
    with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
        candidate.provision_boundary(
            producer_hmac_key=route.boundary.producer_hmac_key,
            execution_authorization_public=shared.public_key(),
            evidence_issuance_public=shared.public_key(),
            review_public=route.boundary.review_public,
            deployment_id=route.boundary.deployment_id,
            commit=route.boundary.commit, tree=route.boundary.tree,
            state_dir=route.boundary.state_dir, owner_id=route.boundary.owner_id,
            reviewer_id=route.boundary.reviewer_id, test_only=True,
            target_identity=route.identity)
    assert excinfo.value.code == candidate.REFUSAL_ANCHOR_MISMATCH


def test_f02_no_operational_authority_exists_and_none_can_be_created():
    # OPR-01/F01: the global is gone; the question is now asked of the ledger.
    from term1_ai_worker import empirical_authority as authority_module
    assert authority_module.installed_operational_report()["installed"] is False
    assert candidate.genuine_authorities_absent() == {"operational_boundary": True}
    for attempt in (candidate.provision_genuine_authority,
                    candidate.register_genuine_authority,
                    candidate.ratify_empirical_policy):
        with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
            attempt("anything", b"k" * 32)
        assert excinfo.value.code in (candidate.REFUSAL_GENUINE_AUTHORITY_ABSENT,
                                      candidate.REFUSAL_POLICY_NOT_RATIFIED)
    assert candidate.RATIFIED_POLICY == {}


def test_f02_a_test_boundary_cannot_target_the_original_artifact():
    route = _route()
    with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
        candidate.provision_boundary(
            producer_hmac_key=route.boundary.producer_hmac_key,
            execution_authorization_public=route.boundary.execution_authorization_public,
            evidence_issuance_public=route.boundary.evidence_issuance_public,
            review_public=route.boundary.review_public,
            deployment_id=route.boundary.deployment_id,
            commit=route.boundary.commit, tree=route.boundary.tree,
            state_dir=route.boundary.state_dir, owner_id=route.boundary.owner_id,
            reviewer_id=route.boundary.reviewer_id, test_only=True,
            target_identity=candidate.ORIGINAL_ARTIFACT)
    assert excinfo.value.code == candidate.REFUSAL_GENUINE_AUTHORITY_ABSENT


def test_f02_an_operational_boundary_is_hard_wired_to_the_original_artifact():
    """Even a caller that passes a different target cannot retarget operational trust."""
    route = _route()
    boundary = candidate.provision_boundary(
        producer_hmac_key=route.boundary.producer_hmac_key,
        execution_authorization_public=route.boundary.execution_authorization_public,
        evidence_issuance_public=route.boundary.evidence_issuance_public,
        review_public=route.boundary.review_public,
        deployment_id=route.boundary.deployment_id, commit=route.boundary.commit,
        tree=route.boundary.tree, state_dir=route.boundary.state_dir,
        owner_id=route.boundary.owner_id, reviewer_id=route.boundary.reviewer_id,
        test_only=False, target_identity=route.identity,
        # V11 F03: an operational boundary now requires an INDEPENDENTLY established
        # anchor commitment. Without one the construction itself refuses (see
        # test_term1_a2_empirical_native_integration.py), so the only way to build one
        # here is to present a commitment -- which is what an owner's loader does.
        anchor_commitment_sha256="f" * 64,
        # R6/F02: and it names its three approved role identities, which come from the
        # verified authority in production and never from a caller argument.
        custodian_sid="S-1-5-21-1111111111-1111111111-1111111111-1001",
        reviewer_sid="S-1-5-21-2222222222-2222222222-2222222222-1002",
        issuer_sid="S-1-5-21-3333333333-3333333333-3333333333-1003")
    assert dict(boundary.target_identity) == dict(candidate.ORIGINAL_ARTIFACT)


def test_f02_an_operational_boundary_without_a_commitment_is_refused():
    """V11 F03: caller-supplied public material alone is not operational trust."""
    route = _route()
    with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
        candidate.provision_boundary(
            producer_hmac_key=route.boundary.producer_hmac_key,
            execution_authorization_public=(
                route.boundary.execution_authorization_public),
            evidence_issuance_public=route.boundary.evidence_issuance_public,
            review_public=route.boundary.review_public,
            deployment_id=route.boundary.deployment_id, commit=route.boundary.commit,
            tree=route.boundary.tree, state_dir=route.boundary.state_dir,
            owner_id=route.boundary.owner_id, reviewer_id=route.boundary.reviewer_id,
            test_only=False, target_identity=route.identity)
    assert excinfo.value.code == candidate.REFUSAL_ANCHOR_UNTRUSTED


def test_f02_the_worker_rebuilds_the_boundary_from_public_material_only():
    route = _route()
    anchors = dict(route.boundary.worker_anchors(
        scratch_root=route.boundary.state_dir))
    anchors["empirical_policy"] = dict(route.policy)
    anchors["empirical_authorization"] = dict(route.authorization)
    anchors["empirical_registry"] = dict(route.registry)
    view = candidate.worker_anchors_from_mapping(anchors)
    # public only: no producer HMAC key, no private material of any kind
    assert view.producer_hmac_key == b""
    assert not hasattr(view, "keys")
    assert candidate.REQUIRED_EXECUTION_CONDITIONS
    # an incomplete anchor set is refused rather than defaulted
    for missing in ("review_public", "execution_authorization_public",
                    "test_only", "target_identity"):
        partial = {key: value for key, value in anchors.items() if key != missing}
        with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
            candidate.worker_anchors_from_mapping(partial)
        assert excinfo.value.code == candidate.REFUSAL_ANCHOR_UNTRUSTED


def test_f02_a_caller_verified_flag_is_never_authority():
    with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
        candidate.assert_fabricated_material_cannot_authorize(
            route=candidate.LANE_CONTEMPORARY_EMPIRICAL,
            authorization_verified=True, provenance=None)
    assert excinfo.value.code == candidate.REFUSAL_GENUINE_AUTHORITY_ABSENT


# --------------------------------------------------------------------------- #
# F03 — bounded eligibility, never clinical, never A3
# --------------------------------------------------------------------------- #

def test_f03_the_eligibility_gate_grants_verification_and_nothing_else():
    from ai.diagnostic_scope import evaluate_empirical_verification_eligibility
    route = _route()
    eligibility = evaluate_empirical_verification_eligibility(
        lane=candidate.LANE_CONTEMPORARY_EMPIRICAL,
        expected_identity=route.identity, policy=route.policy,
        authorization=route.authorization, registry_entry=route.registry,
        boundary=route.boundary, now_utc=route.now_utc, captured=route.captured)
    assert eligibility.verification_eligible is True
    assert eligibility.status == "VERIFICATION_ELIGIBLE"
    assert eligibility.operation == (
        "bounded_offline_contemporary_empirical_verification")
    assert eligibility.clinical_use_authorized is False
    assert eligibility.serving_eligible is False
    assert eligibility.a3_authorized is False
    assert eligibility.inference_scope_activated is False
    # the artifact's ORIGIN stays historical; only the execution basis is empirical
    assert eligibility.artifact_origin == "HISTORICAL_ORIGIN"
    assert eligibility.provenance == "HISTORICAL_ORIGIN"
    assert eligibility.route_derived_from_authenticated_material is True


def test_f03_the_ratified_inference_scope_is_untouched():
    """F03 must not widen the trusted registry or the allowed-operation set."""
    from ai import diagnostic_scope as scope
    assert scope.DIAGNOSTIC_ALLOWED_OPERATIONS == (
        "offline_synthetic_input_diagnostic_inference",)
    # the ratified record is unchanged; this route does not read from it
    record = scope.RATIFIED_DIAGNOSTIC_INFERENCE_SCOPES[scope.DIAGNOSTIC_SCOPE_ID]
    assert record["approved_operations"] == scope.DIAGNOSTIC_ALLOWED_OPERATIONS
    assert (scope.DIAGNOSTIC_EMPIRICAL_VERIFICATION_OPERATION
            not in scope.DIAGNOSTIC_ALLOWED_OPERATIONS)
    assert (scope.DIAGNOSTIC_EMPIRICAL_VERIFICATION_OPERATION
            not in scope.CLINICAL_AND_SERVING_OPERATIONS)


def test_f03_a_foreign_artifact_is_not_verification_eligible():
    from ai.diagnostic_scope import evaluate_empirical_verification_eligibility
    route = _route()
    with pytest.raises(scope_error()) as excinfo:
        evaluate_empirical_verification_eligibility(
            lane=candidate.LANE_CONTEMPORARY_EMPIRICAL,
            expected_identity={**route.identity, "manifest_sha256": "0" * 64},
            policy=route.policy, authorization=route.authorization,
            registry_entry=route.registry, boundary=route.boundary,
            now_utc=route.now_utc, captured=route.captured)
    assert "empirical" in str(excinfo.value)


def scope_error():
    from ai.diagnostic_scope import DiagnosticScopeError
    return DiagnosticScopeError


def test_f03_a_non_empirical_lane_is_not_evaluated_here():
    from ai.diagnostic_scope import (
        DiagnosticScopeError, evaluate_empirical_verification_eligibility)
    route = _route()
    with pytest.raises(DiagnosticScopeError):
        evaluate_empirical_verification_eligibility(
            lane=candidate.LANE_HISTORICAL, expected_identity=route.identity,
            policy=route.policy, authorization=route.authorization,
            registry_entry=route.registry, boundary=route.boundary,
            now_utc=route.now_utc, captured=route.captured)


# --------------------------------------------------------------------------- #
# D10 — lane derivation from authenticated material
# --------------------------------------------------------------------------- #

def test_d10_the_lane_comes_from_the_signed_registry_not_the_caller():
    route = _route()
    derived = candidate.derive_executable_lane(
        authenticated_identity=route.identity, registry_entry=route.registry,
        boundary=route.boundary, policy=route.policy, now_utc=route.now_utc,
        measured_runtime_versions=route.measured_runtime)
    assert derived["lane"] == candidate.LANE_CONTEMPORARY_EMPIRICAL
    assert derived["lane_derived_from_authenticated_material"] is True
    assert derived["derived_from"] == (
        "SIGNED_REGISTRY_ENTRY_PLUS_SIGNED_AUTHORIZATION")
    # a caller proposing another lane is refused, never overridden
    with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
        candidate.derive_executable_lane(
            authenticated_identity=route.identity, registry_entry=route.registry,
            boundary=route.boundary, policy=route.policy, now_utc=route.now_utc,
            measured_runtime_versions=route.measured_runtime,
            caller_lane=candidate.LANE_SYNTHETIC_FIXTURE)
    assert excinfo.value.code == candidate.REFUSAL_WRONG_LANE


def test_d10_a_spec_carried_registry_is_refused():
    route = _route()
    for unsigned in ({**route.registry, "signature_b64": ""},
                     {**route.registry, "signature_b64": "not-a-signature"}):
        with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
            candidate.derive_executable_lane(
                authenticated_identity=route.identity, registry_entry=unsigned,
                boundary=route.boundary, policy=route.policy, now_utc=route.now_utc,
                measured_runtime_versions=route.measured_runtime)
        assert excinfo.value.code == candidate.REFUSAL_REGISTRY_UNTRUSTED


def test_d10_the_worker_resolves_the_lane_but_the_gate_still_authenticates():
    route = _route()
    anchors = dict(route.boundary.worker_anchors(
        scratch_root=route.boundary.state_dir))
    assert candidate.empirical_documents_present(anchors) is False
    anchors["empirical_policy"] = dict(route.policy)
    anchors["empirical_authorization"] = dict(route.authorization)
    anchors["empirical_registry"] = dict(route.registry)
    assert candidate.empirical_documents_present(anchors) is True
    resolved = candidate.resolve_worker_lane(
        derived_lane=candidate.LANE_HISTORICAL,
        declared_lane=candidate.LANE_CONTEMPORARY_EMPIRICAL, anchors=anchors)
    assert resolved == candidate.LANE_CONTEMPORARY_EMPIRICAL
    # synthetic bytes stay synthetic whatever the documents claim
    assert candidate.resolve_worker_lane(
        derived_lane=candidate.LANE_SYNTHETIC_FIXTURE,
        declared_lane=candidate.LANE_CONTEMPORARY_EMPIRICAL,
        anchors=anchors) == candidate.LANE_SYNTHETIC_FIXTURE
    # and a registry signed by the wrong role refuses even with everything present
    bad = dict(anchors)
    bad["empirical_registry"] = candidate.sign_registry_entry(
        {key: route.registry[key] for key in candidate.REGISTRY_FIELDS
         if key != "signature_b64"}, private_key=route.keys["execution"])
    with pytest.raises(worker.WorkerRefusal) as excinfo:
        candidate.empirical_worker_gate(
            brief=_brief(route, bad), identity=route.identity,
            siblings=candidate.authenticate_capture(
                captured=route.captured, boundary=route.boundary)[1],
            seal="s" * 64, derived_lane=candidate.LANE_HISTORICAL,
            already_resolved=True)
    assert excinfo.value.code == candidate.REFUSAL_REGISTRY_UNTRUSTED


def _brief(route, anchors):
    return worker.WorkerBrief(
        captured=route.captured, bundle_dir_name=route.identity["bundle_dir_name"],
        lane=candidate.LANE_CONTEMPORARY_EMPIRICAL,
        custody=runner.custody_class(), grant=dict(route.authorization),
        trust_anchors=anchors, now_utc=route.now_utc,
        high_water=route.authorization["high_water_seq"],
        expected_commit=route.boundary.commit, expected_tree=route.boundary.tree,
        expected_deployment_id=route.boundary.deployment_id)


# --------------------------------------------------------------------------- #
# F04 — the complete executable path
# --------------------------------------------------------------------------- #

_POSITIVE_RESULT: list = []


def _positive_root():
    import tempfile
    from pathlib import Path
    if not _POSITIVE_RESULT:
        root = Path(tempfile.mkdtemp(prefix="cai-v10-positive-"))
        route = _route()
        state = candidate.LocalConsumptionState(state_dir=root / "state")
        result = runner.run_empirical_verification(
            route=route, state=state, custody=runner.custody_class(),
            scratch_root=root / "scratch")
        _POSITIVE_RESULT.append((root, route, state, result))
    return _POSITIVE_RESULT[0]


def test_f04_the_complete_positive_technical_path_executes():
    _, route, state, result = _positive_root()
    assert result.worker_report["status"] == "EXECUTED"
    assert result.lane == candidate.LANE_CONTEMPORARY_EMPIRICAL
    assert result.artifact_origin == "HISTORICAL_ORIGIN"
    assert result.custody == runner.custody_class()
    # a single deserialization of the exact authenticated bytes
    trace = result.worker_report["trace"]
    assert trace["deserializations"] == 1
    assert trace["loader_invocations"] == 1
    # the authorization is spent exactly once
    assert result.authorization_id in state.consumed()
    # every worker control is true; the worker itself refuses otherwise
    assert all(result.worker_report["controls"].values())


def test_f04_the_accepted_scientific_battery_actually_ran():
    _, _, _, result = _positive_root()
    science = result.worker_report["science"]
    assert science["fixture_count"] == 4
    assert science["verified_fixture_count"] == 2
    assert science["abstained_fixture_count"] == 2
    assert science["other_fixture_count"] == 0
    assert science["all_coalitions_evaluated"] == 32
    assert science["additivity_passed"] is True
    assert science["score_calibration_passed"] is True
    assert science["shap_sum_check_passed"] is True
    assert science["max_abs_discrepancy"] <= 1e-9
    assert science["repeatable"] is True
    assert science["lime_status"] in ("CERTIFIED", "WITHHELD_QUALITY_NOT_MET")
    # research-only, never clinical
    assert science["serving_eligibility"] == "RESEARCH_ONLY"
    assert science["clinical_use_authorized"] is False
    assert science["approved_for_serving"] is False


def test_f04_cleanup_is_measured_and_the_native_observation_is_not_claimed():
    _, _, _, result = _positive_root()
    cleanup = result.cleanup
    assert cleanup["files_written"] == 0
    assert cleanup["persistent_files_remaining"] == 0
    assert cleanup["worker_exit_code_zero"] is True
    # structural claim stays labelled
    assert "database_opened" in cleanup["structural_claims"]
    assert cleanup["database_opened"] is False
    # the native Job-Object observation is NOT available off Windows and is not faked
    job = cleanup["observations"]["active_job_processes_remaining"]
    if runner.custody_class() != runner.CUSTODY_NATIVE:
        assert job is None
        assert result.cleanup_verified is False
        assert "processes_left" in result.cleanup_failures


def test_f04_evidence_is_built_from_observations_and_is_fabricated_domain():
    _, _, _, result = _positive_root()
    record = result.evidence
    assert record["lane"] == candidate.LANE_CONTEMPORARY_EMPIRICAL
    assert record["artifact_origin"] == "HISTORICAL_ORIGIN"
    assert record["marker_provenance"] == "UNRESOLVED"
    assert record["historical_producer_versions"] == "UNPROVEN"
    assert record["historical_reproducibility"] == "UNPROVEN"
    assert record["clinical_validity"] == "NOT_ASSESSED"
    assert record["observations"]["deserializations"] == 1
    # the domain is the FABRICATED one — never the genuine evidence domain
    assert result.evidence_domain == "term1.a2.fabricated-test-evidence/v1"


def test_f04_the_review_is_a_separate_phase_and_is_not_claimed_here():
    """V11 F05: the execution phase signs no review, so it claims none.

    ``review_verified`` used to be True because the runner signed the review itself
    with a key it held. That is precisely the coupling F05 removed: the review is
    phase 2, performed by the reviewer. The execution phase now reports honestly that
    it did not perform it.
    """
    _, _, _, result = _positive_root()
    assert result.review_verified is False
    assert result.verification["review_performed"] is False
    assert result.verification["review_phase"] == \
        "SEPARATE_PHASE_2_NOT_EXECUTED_HERE"
    # what phase 1 CAN verify about itself it does verify
    assert result.verification["verified_here"] is True
    assert result.verification["checks"]["single_deserialization"] is True
    # and the intermediate record -- the thing a reviewer signs -- was produced
    assert result.verification["intermediate_record_built"] is True
    assert result.verification["verified"] is True
    assert result.verification["failures"] == []
    checks = result.verification["checks"]
    for name in ("authorization_consumed", "single_deserialization",
                 "cleanup_measured"):
        assert checks[name] is True, name
    # the review-specific checks are no longer claimed HERE -- they moved to phase 2
    for name in ("review_binds_completed_record", "review_signature_verified"):
        assert name not in checks


def test_f04_replay_of_the_same_authorization_is_refused():
    _, route, state, _ = _positive_root()
    with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
        runner.run_empirical_verification(
            route=route, state=state, custody=runner.custody_class())
    assert excinfo.value.code == candidate.REFUSAL_AUTHORIZATION_REPLAY


def test_f04_a_revoked_authorization_is_refused_before_execution():
    import tempfile
    from pathlib import Path
    root = Path(tempfile.mkdtemp(prefix="cai-v10-revoke-"))
    route = verification.build_fabricated_route(root)
    state = candidate.LocalConsumptionState(state_dir=root / "state")
    state.revoke(route.authorization["authorization_id"])
    with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
        runner.run_empirical_verification(
            route=route, state=state, custody=runner.custody_class(),
            scratch_root=root / "scratch")
    assert excinfo.value.code == candidate.REFUSAL_AUTHORIZATION_REVOKED


def test_f04_a_failed_run_burns_the_reservation():
    """A crash after reservation must never leave the grant reusable (D2)."""
    import tempfile
    from pathlib import Path
    root = Path(tempfile.mkdtemp(prefix="cai-v10-burn-"))
    route = verification.build_fabricated_route(root)
    state = candidate.LocalConsumptionState(state_dir=root / "state")

    def boom(**_kwargs):
        raise RuntimeError("simulated crash after reservation")

    original = runner.run_worker_leg
    try:
        runner.run_worker_leg = boom
        with pytest.raises(RuntimeError):
            runner.run_empirical_verification(
                route=route, state=state, custody=runner.custody_class(),
                scratch_root=root / "scratch")
    finally:
        runner.run_worker_leg = original
    # the authorization is now spent (burned), and a retry is refused
    assert route.authorization["authorization_id"] in state.consumed()
    with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
        runner.run_empirical_verification(
            route=route, state=state, custody=runner.custody_class())
    assert excinfo.value.code == candidate.REFUSAL_AUTHORIZATION_REPLAY


# --------------------------------------------------------------------------- #
# D6 — reference disposition
# --------------------------------------------------------------------------- #

def test_d6_not_available_cannot_be_upgraded_to_a_match():
    route = _route()
    with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
        candidate.evaluate_reference(
            policy=route.policy,
            comparison={"reference_evidence_sha256": "4" * 64, "matched": True})
    assert excinfo.value.code == candidate.REFUSAL_REFERENCE
    outcome = candidate.evaluate_reference(policy=route.policy, comparison=None)
    assert outcome["reference_status"] == "NOT_AVAILABLE"
    assert outcome["reference_evidence_sha256"] is None
    assert outcome["requirement_bypassed"] is False


def test_d6_authenticated_match_requires_an_actual_match():
    route = _route()
    policy = candidate.sign_policy(
        {**{key: route.policy[key] for key in candidate.POLICY_KEYS},
         "reference_status": "AUTHENTICATED_MATCH",
         "reference_evidence_sha256": "5" * 64},
        private_key=route.keys["review"])
    with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
        candidate.evaluate_reference(policy=policy, comparison=None)
    assert excinfo.value.code == candidate.REFUSAL_REFERENCE
    with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
        candidate.evaluate_reference(
            policy=policy,
            comparison={"reference_evidence_sha256": "6" * 64, "matched": True})
    assert excinfo.value.code == candidate.REFUSAL_REFERENCE
    outcome = candidate.evaluate_reference(
        policy=policy,
        comparison={"reference_evidence_sha256": "5" * 64, "matched": True})
    assert outcome["comparison_performed"] is True


# --------------------------------------------------------------------------- #
# Isolation: nothing genuine can be produced here
# --------------------------------------------------------------------------- #

def test_isolation_genuine_issuance_is_closed():
    """V11 F05: the mechanism is complete; the OPERATIONAL GATE still refuses.

    The refusal is now raised by the gate rather than by a stub, which is the
    difference between "not implemented" and "implemented and not authorized".
    """
    with pytest.raises((runner.EmpiricalRunRefusal,
                        candidate.EmpiricalCandidateRefusal)) as excinfo:
        runner.issue_genuine_evidence(
            completed={}, review=None, issuance_key=b"k" * 32,
            authorization_id="3f1c9d20-7b4e-4c8a-9d51-0e2a6b7c8d91",
            now_utc="2026-12-02T00:00:00Z", state=None, route=None)
    assert "genuine_authority_not_provisioned" in excinfo.value.code


def test_isolation_the_production_entry_refuses_the_original_identity():
    with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
        candidate.authorize_empirical_execution(
            expected_identity=candidate.original_artifact_identity(),
            captured={}, grant={}, registry_entry={}, policy={},
            now_utc="2026-12-02T00:00:00Z")
    assert excinfo.value.code == candidate.REFUSAL_GENUINE_AUTHORITY_ABSENT
    # and the original identity itself is still the published one
    identity = candidate.original_artifact_identity()
    assert identity["manifest_sha256"] == (
        "089f931be27be67606b9d2622beea54208976f1743a70909029619f50a6e5d4a")
    assert identity["panel_contract_sha256"] == (
        "c18ad4cd2cf08f6fefb2e340573760da7000bc1d8eb4ad38783b873c018e57b8")


def test_isolation_fabricated_evidence_is_refused_as_v1_evidence():
    """The strongest isolation statement: the technical record cannot be issued."""
    _, route, _, result = _positive_root()
    with pytest.raises(Exception) as excinfo:
        runner.build_signed_envelope(
            route=route, record=result.evidence,
            authorization_id=result.authorization_id)
    code = str(getattr(excinfo.value, "code", ""))
    assert "empirical_evidence" in code


def test_isolation_governance_constants_are_frozen():
    report = candidate.condition_report()
    assert report["historical_admission"] == "CLOSED"
    assert report["marker_provenance"] == "UNRESOLVED"
    assert report["historical_producer_versions"] == "UNPROVEN"
    assert report["historical_reproducibility"] == "UNPROVEN"
    assert report["clinical_validity"] == "NOT_ASSESSED"
    assert report["operational_effect"] == "NONE"
    assert report["policy_ratified"] is False
    assert all(value is None for value in report["observations"].values())
    assert report["limitations"]["rollback"] == (
        "NOT_PROOF_AGAINST_FULL_SYSTEM_RESTORE")


def test_isolation_the_historical_lane_still_refuses_first():
    route = _route()
    with pytest.raises(worker.WorkerRefusal) as excinfo:
        candidate.empirical_lane_gate(
            lane=worker.LANE_HISTORICAL, policy=route.policy,
            boundary=route.boundary, grant=route.authorization,
            registry_entry=route.registry, now_utc=route.now_utc,
            measured_runtime_versions=route.measured_runtime,
            authenticated_identity=route.identity, captured=route.captured)
    # the historical lane refuses FIRST, before any authorization is examined
    assert excinfo.value.code == worker.REFUSAL_HISTORICAL


def test_isolation_no_operational_key_material_is_present():
    """A structural check: this module cannot hold or load a private key."""
    import inspect
    source = inspect.getsource(candidate)
    for forbidden in ("private_bytes", "joblib.load", "pickle.loads",
                      "open(", "requests.", "urllib."):
        assert forbidden not in source, forbidden
    assert candidate.MAX_VALIDITY_SECONDS == 86400
