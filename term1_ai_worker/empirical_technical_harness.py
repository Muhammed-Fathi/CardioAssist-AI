"""EXECUTABLE TECHNICAL HARNESS — the complete reachable empirical path.

Run it::

    CARDIOASSIST_A2_ENGINEERING_HARNESS=1 python -m \
        term1_ai_worker.empirical_technical_harness

What it does, with FABRICATED material only:

1. builds a fabricated empirical route (fabricated bundle, fabricated keys, test-only
   boundary whose target is the fabricated artifact);
2. runs the **complete positive technical path** — policy attestation, signed
   authorization, signed review-role registry entry, custodian gate, durable
   reservation, worker-side independent re-verification, D10 lane derivation, exactly
   one deserialization, the accepted scientific battery (four fixed fixtures, all 32
   SHAP coalitions, LIME certification/withholding, repeatability, calibration,
   numerics), measured cleanup, intermediate evidence record, independent review,
   signed envelope, independent verification;
3. runs the **focused negative controls** — policy tampering, foreign anchors, invalid
   signatures, wrong route, expiry, replay, revocation, digest substitution, off-pin
   runtime, missing review;
4. demonstrates that the production entry REFUSES the actual original artifact
   identity because no operational authority is provisioned, without touching the
   owner's bundle;
5. demonstrates that fabricated evidence can never be accepted as genuine.

It never touches the owner's artifact, never provisions anything, never claims a
native Windows observation, and writes only a sanitized report.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping

HARNESS = "TERM1-A2-EMPIRICAL-TECHNICAL-HARNESS-V1"

#: Every claim this harness is allowed to make about its own run.
CLAIM_TECHNICAL_ONLY = "TECHNICAL_ONLY_FABRICATED"
CLAIM_NATIVE = "NATIVE"


@dataclass(slots=True)
class HarnessOutcome:
    """One executed control: what was attempted and what was observed."""

    name: str
    kind: str                       # POSITIVE | NEGATIVE | ISOLATION
    passed: bool
    observed: str
    detail: Mapping[str, Any] = field(default_factory=dict)

    def summary(self) -> dict[str, Any]:
        return {"name": self.name, "kind": self.kind, "passed": self.passed,
                "observed": self.observed, "detail": dict(self.detail)}


def _expect(name: str, kind: str, action: Callable[[], Any], *,
            expect_code: str | None = None,
            accept: tuple[str, ...] = (),
            ) -> HarnessOutcome:
    """Run one control, requiring a specific refusal code or an accepted outcome."""
    try:
        value = action()
    except Exception as error:                     # noqa: BLE001 - normalized
        code = str(getattr(error, "code", "") or type(error).__name__)
        if expect_code is not None and code in (expect_code, *accept):
            return HarnessOutcome(name, kind, True, code)
        return HarnessOutcome(name, kind, False, f"unexpected:{code}")
    if expect_code is not None:
        return HarnessOutcome(name, kind, False, f"not_refused:{type(value).__name__}")
    return HarnessOutcome(name, kind, True, "accepted")


# --------------------------------------------------------------------------- #
# Positive path
# --------------------------------------------------------------------------- #

def _positive_path(root: Path) -> tuple[list[HarnessOutcome], dict[str, Any]]:
    from term1_ai_worker import empirical_candidate as candidate
    from term1_ai_worker import empirical_runner as runner
    from term1_ai_worker import empirical_verification as verification
    from ai.diagnostic_scope import evaluate_empirical_verification_eligibility

    outcomes: list[HarnessOutcome] = []
    route = verification.build_fabricated_route(root / "positive")

    def _build() -> str:
        return "built"

    outcomes.append(_expect("fabricated_route_builds_with_separated_roles",
                            "POSITIVE", _build))
    outcomes.append(HarnessOutcome(
        "four_trust_roles_are_distinct", "POSITIVE",
        passed=len(set(route.boundary.role_digests().values())) == 4,
        observed=f"{len(set(route.boundary.role_digests().values()))} roles"))

    def _policy() -> str:
        candidate.validate_policy(route.policy, now_utc=route.now_utc,
                                  anchor=route.boundary.review_public)
        return "valid"

    outcomes.append(_expect("policy_attestation_verifies", "POSITIVE", _policy))

    def _authorization() -> str:
        candidate.verify_execution_authorization(
            grant=route.authorization, boundary=route.boundary, policy=route.policy,
            now_utc=route.now_utc,
            measured_runtime_versions=route.measured_runtime,
            expected_identity=route.identity,
            marker_sha256=route.identity["marker_sha256"],
            sibling_sha256s=candidate.authenticate_capture(
                captured=route.captured, boundary=route.boundary)[1])
        return "verified"

    outcomes.append(_expect("authorization_signature_and_bindings_verify",
                            "POSITIVE", _authorization))

    def _eligibility() -> Any:
        return evaluate_empirical_verification_eligibility(
            lane=route.boundary and "contemporary_empirical",
            expected_identity=route.identity, policy=route.policy,
            authorization=route.authorization, registry_entry=route.registry,
            boundary=route.boundary, now_utc=route.now_utc, captured=route.captured)

    eligibility = None
    try:
        eligibility = _eligibility()
        outcomes.append(HarnessOutcome(
            "bounded_empirical_verification_eligibility", "POSITIVE",
            passed=eligibility.verification_eligible
            and not eligibility.clinical_use_authorized
            and not eligibility.serving_eligible
            and not eligibility.a3_authorized,
            observed=eligibility.status,
            detail={"operation": eligibility.operation,
                    "runtime": eligibility.runtime_qualification,
                    "refusals": list(eligibility.refusals)}))
    except Exception as error:                      # noqa: BLE001
        outcomes.append(HarnessOutcome(
            "bounded_empirical_verification_eligibility", "POSITIVE", False,
            str(getattr(error, "code", type(error).__name__))))

    # ---- the complete run: custodian -> worker -> science -> evidence -------
    state = candidate.LocalConsumptionState(state_dir=root / "positive" / "state")
    scratch = root / "positive" / "scratch"
    try:
        result = runner.run_empirical_verification(
            route=route, state=state, custody=runner.custody_class(),
            scratch_root=scratch)
    except Exception as error:                      # noqa: BLE001
        outcomes.append(HarnessOutcome(
            "complete_positive_technical_run", "POSITIVE", False,
            f"refused:{getattr(error, 'code', type(error).__name__)}"))
        return outcomes, {"run": None}

    summary = result.summary()
    science = summary["science"]
    checks = [
        ("lane_derived_from_authenticated_material",
         summary["lane"] == "contemporary_empirical"),
        ("artifact_origin_preserved_historical",
         summary["artifact_origin"] == "HISTORICAL_ORIGIN"),
        ("single_deserialization", summary["deserializations"] == 1),
        ("four_fixed_fixtures", science["fixture_count"] == 4
         and science["verified_fixture_count"] == 2
         and science["abstained_fixture_count"] == 2),
        ("all_32_shap_coalitions", science["coalitions_evaluated"] == 32),
        ("numerics_within_tolerance",
         isinstance(science["max_abs_discrepancy"], float)
         and science["max_abs_discrepancy"] <= 1e-9),
        ("additivity_passed", science["additivity_passed"] is True),
        ("calibration_check_passed", science["score_calibration_passed"] is True),
        ("shap_sum_check_passed", science["shap_sum_check_passed"] is True),
        ("lime_certified_or_withheld",
         science["lime_status"] in ("CERTIFIED", "WITHHELD_QUALITY_NOT_MET")),
        ("repeatability_passed", science["repeatable"] is True),
        ("research_only_eligibility",
         science["serving_eligibility"] == "RESEARCH_ONLY"
         and science["clinical_use_authorized"] is False),
        ("authorization_consumed_once",
         result.authorization_id in state.consumed()),
        # V11 F05: the review is a SEPARATE phase, so the harness performs it here,
        # with the fabricated reviewer key, over the completed intermediate record --
        # and then verifies it independently. ``summary["review_verified"]`` is False
        # by design because the EXECUTION phase no longer signs a review.
        ("review_verified_independently",
         _review_phase_verifies(route=route, result=result)),
        ("independent_verification_passed",
         result.verification.get("verified") is True),
    ]
    for name, passed in checks:
        outcomes.append(HarnessOutcome(name, "POSITIVE", bool(passed),
                                       "observed" if passed else "not observed"))

    # ---- the intermediate record can never be issued as genuine evidence ---
    # This is the strongest single statement the technical path can make: the record a
    # fabricated run produces is REFUSED by the genuine ``term1.a2.empirical-evidence/v1``
    # parser, so a technical run cannot be relabelled into genuine evidence by signing
    # it. The refusal is the accepted parser's own, not a new check.
    outcomes.append(_expect(
        "intermediate_evidence_record_refused_as_v1_evidence", "ISOLATION",
        lambda: runner.build_signed_envelope(
            route=route, record=result.evidence,
            authorization_id=result.authorization_id),
        expect_code="empirical_evidence_malformed",
        accept=("empirical_evidence_conflict",)))

    details = {
        "run": summary,
        "eligibility": eligibility.identity() if eligibility is not None else None,
        "cleanup_verified": result.cleanup_verified,
        "cleanup_failures": list(result.cleanup_failures),
        "cleanup_observations": {
            "measured": list(result.cleanup.get("measured_observations") or ()),
            "structural": list(result.cleanup.get("structural_claims") or ()),
            "native_job_observation": result.cleanup.get("observations", {}).get(
                "active_job_processes_remaining"),
        },
    }
    return outcomes, details


# --------------------------------------------------------------------------- #
# Focused negative controls
# --------------------------------------------------------------------------- #

def _negative_controls(root: Path) -> list[HarnessOutcome]:
    from term1_ai_worker import empirical_candidate as candidate
    from term1_ai_worker import empirical_runner as runner
    from term1_ai_worker import empirical_verification as verification

    outcomes: list[HarnessOutcome] = []
    route = verification.build_fabricated_route(root / "negative")
    own_marker, own_siblings = candidate.authenticate_capture(
        captured=route.captured, boundary=route.boundary)

    def _authorize(policy=None, grant=None, registry=None, boundary=None,
                   runtime=None, now=None, captured=None):
        return candidate.authorize_empirical_execution(
            expected_identity=route.identity, captured=captured or route.captured,
            grant=grant or route.authorization, registry_entry=registry
            or route.registry, policy=policy or route.policy,
            now_utc=now or route.now_utc, boundary=boundary or route.boundary,
            measured_runtime_versions=runtime or route.measured_runtime,
            custody=runner.custody_class())

    # 1. policy field tampering
    tampered = dict(route.policy)
    tampered["reference_status"] = "AUTHENTICATED_MATCH"
    tampered["reference_evidence_sha256"] = None
    outcomes.append(_expect(
        "policy_tampering_refused", "NEGATIVE",
        lambda: candidate.validate_policy(tampered, now_utc=route.now_utc,
                                         anchor=route.boundary.review_public),
        expect_code=candidate.REFUSAL_POLICY_MALFORMED))

    # 2. a policy whose reference digest was changed after signing
    tampered = {**route.policy, "reference_status": "AUTHENTICATED_MATCH",
                "reference_evidence_sha256": hashlib.sha256(b"x").hexdigest()}
    outcomes.append(_expect(
        "policy_signature_covers_reference_fields", "NEGATIVE",
        lambda: candidate.validate_policy(tampered, now_utc=route.now_utc,
                                         anchor=route.boundary.review_public),
        expect_code=candidate.REFUSAL_POLICY_UNSIGNED,
        accept=(candidate.REFUSAL_POLICY_MALFORMED,)))

    # 3. foreign review anchor: a different key claims to attest the same policy
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    foreign = Ed25519PrivateKey.generate()
    outcomes.append(_expect(
        "foreign_policy_anchor_refused", "NEGATIVE",
        lambda: candidate.validate_policy(route.policy, now_utc=route.now_utc,
                                         anchor=foreign.public_key()),
        expect_code=candidate.REFUSAL_ANCHOR_UNTRUSTED,
        accept=(candidate.REFUSAL_POLICY_UNSIGNED,)))

    # 4. a test-only boundary cannot target the owner's artifact
    outcomes.append(_expect(
        "test_boundary_cannot_target_original_artifact", "NEGATIVE",
        lambda: candidate.provision_boundary(
            producer_hmac_key=route.boundary.producer_hmac_key,
            execution_authorization_public=route.boundary.execution_authorization_public,
            evidence_issuance_public=route.boundary.evidence_issuance_public,
            review_public=route.boundary.review_public,
            deployment_id=route.boundary.deployment_id,
            commit=route.boundary.commit, tree=route.boundary.tree,
            state_dir=root / "negative" / "state2", owner_id=route.boundary.owner_id,
            reviewer_id=route.boundary.reviewer_id, test_only=True,
            target_identity=candidate.ORIGINAL_ARTIFACT),
        expect_code=candidate.REFUSAL_GENUINE_AUTHORITY_ABSENT))

    # 5. invalid execution-authorization signature
    tampered_grant = dict(route.authorization)
    tampered_grant["signature_b64"] = tampered_grant["signature_b64"][:-4] + "AAA"
    outcomes.append(_expect(
        "invalid_authorization_signature_refused", "NEGATIVE",
        lambda: _authorize(grant=tampered_grant),
        expect_code=candidate.REFUSAL_SIGNATURE_INVALID,
        accept=(candidate.REFUSAL_MALFORMED,)))

    # 6. wrong route
    wrong_route = dict(route.authorization)
    wrong_route["route"] = "synthetic_verification"
    outcomes.append(_expect(
        "wrong_route_refused", "NEGATIVE",
        lambda: _authorize(grant=wrong_route),
        expect_code=candidate.REFUSAL_WRONG_LANE))

    # 7. wrong lane
    wrong_lane = dict(route.authorization)
    wrong_lane["lane"] = "synthetic_fixture"
    outcomes.append(_expect(
        "wrong_lane_refused", "NEGATIVE",
        lambda: _authorize(grant=wrong_lane),
        expect_code=candidate.REFUSAL_LANE_NOT_AUTHORIZED))

    # 8. expiry
    outcomes.append(_expect(
        "expired_authorization_refused", "NEGATIVE",
        lambda: _authorize(now="2026-12-09T00:00:00Z"),
        expect_code=candidate.REFUSAL_POLICY_EXPIRED,
        accept=(candidate.REFUSAL_AUTHORIZATION_EXPIRED,)))

    # 9. digest substitution: a different marker/sibling set
    substituted = dict(own_siblings)
    substituted["model.joblib"] = "0" * 64
    outcomes.append(_expect(
        "sibling_digest_substitution_refused", "NEGATIVE",
        lambda: candidate.verify_execution_authorization(
            grant=route.authorization, boundary=route.boundary, policy=route.policy,
            now_utc=route.now_utc, measured_runtime_versions=route.measured_runtime,
            expected_identity=route.identity, marker_sha256=own_marker,
            sibling_sha256s=substituted),
        expect_code=candidate.REFUSAL_AUTHORIZATION_BINDING))

    # 10. registry signed by the wrong role
    wrong_role_entry = _resign_registry(route=route,
                                       key=route.keys["execution"])
    outcomes.append(_expect(
        "registry_signed_by_wrong_role_refused", "NEGATIVE",
        lambda: _authorize(registry=wrong_role_entry),
        expect_code=candidate.REFUSAL_REGISTRY_UNTRUSTED))

    # 11. registry naming a different artifact (fabricated -> foreign)
    foreign_entry = _resign_registry(
        route=route, key=route.keys["review"],
        identity={**route.identity, "manifest_sha256": "0" * 64})
    outcomes.append(_expect(
        "registry_naming_foreign_artifact_refused", "NEGATIVE",
        lambda: _authorize(registry=foreign_entry),
        expect_code=candidate.REFUSAL_ARTIFACT_FOREIGN,
        accept=(candidate.REFUSAL_REGISTRY_UNTRUSTED,)))

    # 12. registry naming a non-empirical lane
    non_empirical = _resign_registry(route=route, key=route.keys["review"],
                                     overrides={"authorized_lane":
                                                candidate.LANE_HISTORICAL})
    outcomes.append(_expect(
        "registry_non_empirical_lane_refused", "NEGATIVE",
        lambda: _authorize(registry=non_empirical),
        expect_code=candidate.REFUSAL_LANE_NOT_AUTHORIZED))

    # 13. an untrusted registry carried in the spec (no signature at all)
    outcomes.append(_expect(
        "spec_carried_untrusted_registry_refused", "NEGATIVE",
        lambda: _authorize(registry={**route.registry, "signature_b64": ""}),
        expect_code=candidate.REFUSAL_REGISTRY_UNTRUSTED,
        accept=(candidate.REFUSAL_MALFORMED,)))

    # 14. replay: the same authorization twice
    state = candidate.LocalConsumptionState(state_dir=root / "negative" / "state")
    scratch = root / "negative" / "scratch"
    runner.run_empirical_verification(route=route, state=state,
                                     custody=runner.custody_class(),
                                     scratch_root=scratch)
    outcomes.append(_expect(
        "authorization_replay_refused", "NEGATIVE",
        lambda: runner.run_empirical_verification(
            route=route, state=state, custody=runner.custody_class(),
            scratch_root=scratch),
        expect_code=candidate.REFUSAL_AUTHORIZATION_REPLAY))

    # 15. revocation before execution
    route2 = verification.build_fabricated_route(root / "negative2")
    state2 = candidate.LocalConsumptionState(state_dir=root / "negative2" / "state")
    state2.revoke(route2.authorization["authorization_id"])
    outcomes.append(_expect(
        "revoked_authorization_refused", "NEGATIVE",
        lambda: runner.run_empirical_verification(
            route=route2, state=state2, custody=runner.custody_class(),
            scratch_root=root / "negative2" / "scratch"),
        expect_code=candidate.REFUSAL_AUTHORIZATION_REVOKED))

    # 16. missing review
    missing_review = _verify_without_review(route=route2)
    outcomes.append(missing_review)

    # 17. off-pin runtime cannot become evidence. Two separate facts, both required:
    #     (a) this host's runtime is measurably off-pin and the route SAYS so;
    #     (b) the accepted evidence layer REFUSES the run.
    # The observed refusal reason is recorded exactly as produced — on a non-Windows
    # host the missing native Job-Object observation fails first, which is its own
    # honest refusal and is never reordered or faked to make this control look tidier.
    outcomes.append(HarnessOutcome(
        "off_pin_runtime_declared_by_route", "NEGATIVE",
        passed=(route2.measured_runtime != dict(verification.REQUIRED_PINS)),
        observed=("runtime_off_pin" if route2.measured_runtime
                  != dict(verification.REQUIRED_PINS) else "pins_match"),
        detail={"measured": dict(route2.measured_runtime),
                "required": dict(verification.REQUIRED_PINS)}))
    observed_refusal = ""
    try:
        _evidence_with_off_pin_runtime(root=root, route=route2)
    except Exception as error:                      # noqa: BLE001
        observed_refusal = str(getattr(error, "code", type(error).__name__))
    outcomes.append(HarnessOutcome(
        "off_pin_or_unmeasured_run_cannot_be_issued", "NEGATIVE",
        passed=bool(observed_refusal),
        observed=observed_refusal or "not_refused",
        detail={"refusal_is_from_accepted_evidence_layer": True,
                "note": ("the first unsatisfied genuine-evidence gate wins; on a "
                         "non-Windows host that is the unavailable native Job-Object "
                         "observation, not the pin")}))

    # 17b. genuine issuance is closed even for a perfectly valid fabricated run
    outcomes.append(_expect(
        "genuine_issuance_closed_for_fabricated_run", "NEGATIVE",
        lambda: _force_genuine(route=route2, runtime=route2.measured_runtime),
        expect_code="genuine_authority_not_provisioned"))

    # 18. a fabricated authority object is not authority
    outcomes.append(_expect(
        "fabricated_authority_object_refused", "NEGATIVE",
        lambda: candidate.assert_fabricated_material_cannot_authorize(
            route=candidate.LANE_CONTEMPORARY_EMPIRICAL,
            authorization_verified=True, provenance=None),
        expect_code=candidate.REFUSAL_GENUINE_AUTHORITY_ABSENT))

    return outcomes


def _resign_registry(*, route: Any, key: Any,
                     identity: Mapping[str, Any] | None = None,
                     overrides: Mapping[str, Any] | None = None) -> dict:
    """Rebuild a registry entry with specific tampering, signed by ``key``."""
    from term1_ai_worker import empirical_candidate as candidate
    core = {field: route.registry[field]
            for field in candidate.REGISTRY_FIELDS if field != "signature_b64"}
    core["artifact_identity"] = candidate.identity_core(identity or route.identity)
    core.update(dict(overrides or {}))
    return candidate.sign_registry_entry(core, private_key=key)


def _verify_without_review(*, route: Any) -> HarnessOutcome:
    """A completed run with no independent review must not verify."""
    from term1_ai_worker import a2_seam_evidence as evidence_mod
    from term1_ai_worker import empirical_runner as runner
    provenance = evidence_mod.AuthorityProvenance.fabricated(
        host_is_native_windows=False, review_anchor=route.boundary.review_public)
    context = evidence_mod.IssuanceContext(
        commit=route.boundary.commit, tree=route.boundary.tree,
        deployment_id=route.boundary.deployment_id, completed_at_utc=route.now_utc,
        provenance=provenance, review_record=None)
    try:
        evidence_mod.verify_review_record(
            review=None, provenance=provenance, context=context,
            worker_report={"identity": dict(route.identity),
                           "sibling_sha256s": {}},
            custody=runner.CUSTODY_SIMULATED)
        return HarnessOutcome("missing_review_refused", "NEGATIVE", False,
                              "not_refused")
    except Exception as error:                      # noqa: BLE001
        return HarnessOutcome("missing_review_refused", "NEGATIVE", True,
                              str(getattr(error, "code", type(error).__name__)))


def _evidence_with_off_pin_runtime(*, root: Path, route: Any) -> Any:
    """Try to build genuine-class evidence from an explicitly off-pin runtime block.

    Uses the ACCEPTED evidence builder with a fabricated provenance and an off-pin
    runtime report, so the refusal comes from the accepted ``evidence_runtime_not_native``
    gate rather than from a rule invented here.
    """
    import copy
    from term1_ai_worker import a2_seam_evidence as evidence_mod
    from term1_ai_worker import empirical_runner as runner
    from term1_ai_worker import empirical_verification as verification

    clean = verification.build_fabricated_route(root / "offpin")
    run = runner.run_empirical_verification(
        route=clean, state=_state(root / "offpin"), custody=runner.custody_class(),
        scratch_root=root / "offpin" / "scratch", compute_evidence=False)
    report = copy.deepcopy(dict(run.worker_report))
    report["runtime"] = {**dict(report.get("runtime") or {}),
                         "pins_match": False, "technical_only": True,
                         "qualification": "OFF_PIN_TECHNICAL_ONLY"}
    provenance = evidence_mod.AuthorityProvenance.fabricated(
        host_is_native_windows=False, review_anchor=clean.boundary.review_public)
    context = evidence_mod.IssuanceContext(
        commit=clean.boundary.commit, tree=clean.boundary.tree,
        deployment_id=clean.boundary.deployment_id, completed_at_utc=clean.now_utc,
        provenance=provenance, review_record=None)
    return evidence_mod.build_evidence_record(
        worker_report=report, cleanup=run.cleanup, context=context,
        provenance=provenance, custody=runner.CUSTODY_SIMULATED)


def _review_phase_verifies(*, route: Any, result: Any) -> bool:
    """Phase 2, executed as its OWN phase, in the FABRICATED domain (F05).

    Two distinct facts, and the harness must not blur them:

    * the review **mechanism** verifies here -- the fabricated reviewer signs the exact
      intermediate record phase 1 emitted, and the signature verifies against the
      provisioned review anchor. That is what this control proves;
    * the **genuine-graded** review phase refuses this record, because a run on this
      host is ``OFF_PIN_TECHNICAL_ONLY``. That refusal is a separate, explicit control
      (:func:`_genuine_review_refused`), not a silent downgrade.
    """
    import hashlib

    from term1_ai_worker import a2_seam_evidence as evidence
    from term1_ai_worker import empirical_runner as runner

    record = result.evidence
    if record is None:
        return False
    review = runner.sign_review(
        reviewer_key=route.keys["review"], reviewer_id=route.boundary.reviewer_id,
        owner_id=route.boundary.owner_id, commit=route.boundary.commit,
        tree=route.boundary.tree, deployment_id=route.boundary.deployment_id,
        identity=result.worker_report["identity"],
        sibling_sha256s=result.worker_report["sibling_sha256s"],
        marker_sha256=result.worker_report["identity"]["marker_sha256"],
        custody=runner.CUSTODY_SIMULATED,
        record_digest=hashlib.sha256(
            evidence.ea.canonical_json(record)).hexdigest(),
        reviewed_at_utc=route.now_utc)
    verified = evidence.verify_review_record(
        review=review,
        provenance=evidence.AuthorityProvenance.fabricated(
            host_is_native_windows=True,
            review_anchor=route.boundary.review_public),
        context=evidence.IssuanceContext(
            commit=route.boundary.commit, tree=route.boundary.tree,
            deployment_id=route.boundary.deployment_id,
            completed_at_utc=route.now_utc,
            provenance=evidence.AuthorityProvenance.fabricated()),
        worker_report={"identity": result.worker_report["identity"],
                       "sibling_sha256s": result.worker_report["sibling_sha256s"]},
        custody=runner.CUSTODY_SIMULATED)
    return verified.get("resolved") is True


def _genuine_review_refused(*, route: Any, result: Any) -> bool:
    """A technical-only record is refused by the GENUINE review phase (F05)."""
    from term1_ai_worker import empirical_runner as runner

    if result.evidence is None:
        return False
    try:
        runner.review_completed_run(
            route=route, record=result.evidence,
            reviewer_key=route.keys["review"], reviewed_at_utc=route.now_utc)
    except runner.EmpiricalRunRefusal as refusal:
        return refusal.code == runner.NOT_ISSUED_TECHNICAL_ONLY
    return False


def _force_genuine(*, route: Any, runtime: Mapping[str, str]) -> Any:
    """Attempt a genuine qualification with a request that cannot be honored."""
    from term1_ai_worker import empirical_candidate as candidate
    from term1_ai_worker import empirical_runner as runner
    provenance = candidate.operational_boundary()       # refuses: no authority
    _ = provenance
    return runner.issue_genuine_evidence(
        completed={}, review=None, issuance_key=b"h" * 32,
        authorization_id="3f1c9d20-7b4e-4c8a-9d51-0e2a6b7c8d91",
        now_utc=runtime.get("now_utc", "2026-12-02T00:00:00Z"), route=route)


# --------------------------------------------------------------------------- #
# Isolation: the production entry and the original artifact
# --------------------------------------------------------------------------- #

def _isolation_controls(root: Path) -> list[HarnessOutcome]:
    from term1_ai_worker import empirical_candidate as candidate
    from term1_ai_worker import empirical_runner as runner
    from term1_ai_worker import empirical_verification as verification

    outcomes: list[HarnessOutcome] = []

    def _production_entry():
        # the ORIGINAL identity, the OPERATIONAL boundary (absent), no test boundary
        return candidate.authorize_empirical_execution(
            expected_identity=candidate.original_artifact_identity(),
            captured={}, grant={}, registry_entry={}, policy={},
            now_utc="2026-12-02T00:00:00Z")

    outcomes.append(_expect(
        "production_entry_refuses_without_operational_authority", "ISOLATION",
        _production_entry,
        expect_code=candidate.REFUSAL_GENUINE_AUTHORITY_ABSENT,
        accept=(candidate.REFUSAL_POLICY_MALFORMED,
                candidate.REFUSAL_MALFORMED, candidate.REFUSAL_CAPTURE_UNAUTHENTICATED,
                candidate.REFUSAL_POLICY_NOT_RATIFIED)))

    def _technical_record_is_refused_by_the_genuine_review():
        review_root = root / "isolation-review"
        review_route = verification.build_fabricated_route(review_root)
        run = runner.run_empirical_verification(
            route=review_route, state=_state(review_root),
            custody=runner.custody_class(),
            scratch_root=review_root / "scratch")
        if not _genuine_review_refused(route=review_route, result=run):
            raise _Refusal("genuine_review_accepted_technical_record")

    outcomes.append(_expect(
        "technical_record_refused_by_genuine_review_phase", "ISOLATION",
        _technical_record_is_refused_by_the_genuine_review))

    outcomes.append(_expect(
        "genuine_evidence_issuance_refused", "ISOLATION",
        lambda: runner.issue_genuine_evidence(
            completed={}, review=None, issuance_key=b"h" * 32,
            authorization_id="3f1c9d20-7b4e-4c8a-9d51-0e2a6b7c8d91",
            now_utc="2026-12-02T00:00:00Z"),
        expect_code="genuine_authority_not_provisioned"))

    outcomes.append(_expect(
        "owner_bundle_never_touched", "ISOLATION",
        lambda: _assert_owner_bundle_absent(), expect_code="owner_bundle_absent"))

    fabricated = _fabricated_evidence_can_never_be_genuine(root)
    outcomes.append(fabricated)
    return outcomes


def _assert_owner_bundle_absent() -> None:
    """The owner's bundle is a Windows owner-local path; it must not exist here."""
    candidates = [
        Path("E:/CAI-A2-Standalone-Runtime-4d8710b54e78"),
        Path("/mnt/e/CAI-A2-Standalone-Runtime-4d8710b54e78"),
        Path.home() / "CAI-A2-Standalone-Runtime-4d8710b54e78",
    ]
    present = [str(path) for path in candidates if path.exists()]
    if present:
        raise RuntimeError("owner_bundle_present:" + ",".join(present))
    raise _Refusal("owner_bundle_absent")


class _Refusal(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _fabricated_evidence_can_never_be_genuine(root: Path) -> HarnessOutcome:
    """A fabricated run's evidence is refused as genuine, by domain and by gate."""
    from term1_ai_worker import empirical_runner as runner
    from term1_ai_worker import empirical_verification as verification
    route = verification.build_fabricated_route(root / "isolation")
    run = runner.run_empirical_verification(
        route=route, state=_state(root / "isolation"),
        custody=runner.custody_class(),
        scratch_root=root / "isolation" / "scratch")
    domain = run.evidence_domain
    fabricated_is_not_genuine = domain == "term1.a2.fabricated-test-evidence/v1"
    refused = False
    try:
        runner.issue_genuine_evidence(
            completed={"intermediate_record": run.evidence,
                       "native_observations": {}, "cleanup": run.cleanup},
            review=None, issuance_key=b"h" * 32,
            authorization_id=run.authorization_id, now_utc=route.now_utc,
            route=route)
    except Exception:                               # noqa: BLE001
        refused = True
    return HarnessOutcome(
        "fabricated_evidence_is_not_genuine", "ISOLATION",
        passed=(fabricated_is_not_genuine and refused and run.technical_only),
        observed=f"domain={domain},genuine_refused={refused}",
        detail={"domain": domain, "technical_only": run.technical_only})


def _state(root: Path) -> Any:
    from term1_ai_worker import empirical_candidate as candidate
    return candidate.LocalConsumptionState(state_dir=root / "state")


# --------------------------------------------------------------------------- #
# Report
# --------------------------------------------------------------------------- #

def run_technical_harness(*, root: Path | None = None,
                          claim: str = CLAIM_TECHNICAL_ONLY) -> dict:
    """Run every control and return a sanitized, path-free report."""
    import os
    if claim not in (CLAIM_TECHNICAL_ONLY,):
        # This harness can only ever claim a technical fabrication run.
        claim = CLAIM_TECHNICAL_ONLY
    root = Path(root) if root is not None else Path(tempfile.mkdtemp(
        prefix="cai-empirical-harness-"))
    root.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("CARDIOASSIST_A2_ENGINEERING_HARNESS", "1")

    positive, details = _positive_path(root)
    negative = _negative_controls(root)
    isolation = _isolation_controls(root)
    outcomes = [*positive, *negative, *isolation]

    from term1_ai_worker import empirical_runner as runner
    custody = runner.custody_class()
    passed = sum(1 for outcome in outcomes if outcome.passed)
    failed = [outcome.summary() for outcome in outcomes if not outcome.passed]
    return {
        "harness": HARNESS,
        "claim": claim,
        "host": {"platform": sys.platform, "custody": custody,
                 "native": sys.platform == "win32"},
        "qualification": ("OFF_PIN_TECHNICAL_ONLY"
                          if not details.get("run", {}).get(
                              "qualification") == "NATIVE_GENUINE"
                          else "NATIVE_GENUINE"),
        "counts": {"total": len(outcomes), "passed": passed,
                   "failed": len(outcomes) - passed},
        "outcomes": [outcome.summary() for outcome in outcomes],
        "failures": failed,
        "positive_path": details,
        "governance": {
            "REAL_A2": "NOT_RUN",
            "GENUINE_AUTHORITY_PROVISIONING": "NOT_AUTHORIZED",
            "GENUINE_EVIDENCE_ISSUANCE": "NOT_AUTHORIZED",
            "HISTORICAL_ADMISSION": "CLOSED",
            "MARKER_PROVENANCE": "UNRESOLVED",
            "A3": "NOT_AUTHORIZED",
            "B": "NOT_AUTHORIZED",
            "clinical_use_authorized": False,
        },
        "not_claimed": [
            "native Windows execution",
            "genuine authority provisioning",
            "genuine evidence issuance",
            "any observation of the owner's original artifact",
            "clinical validity or serving eligibility",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the fabricated technical harness for the empirical lane.")
    parser.add_argument("--report", type=Path, default=None,
                        help="Write the sanitized JSON report here.")
    args = parser.parse_args(argv)
    report = run_technical_harness()
    text = json.dumps(report, indent=2, sort_keys=True, default=str)
    if args.report is not None:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0 if not report["failures"] else 1


if __name__ == "__main__":                              # pragma: no cover
    raise SystemExit(main())
