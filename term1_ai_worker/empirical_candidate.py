"""CONTEMPORARY EMPIRICAL COMPATIBILITY CANDIDATE — preparation only (V9).

This module is the *engineering preparation* of a separately authorized route for
the one exact original artifact:

    bundle      cai_real_cleveland_d047_20261027T070610Z_deffa577
    manifest    089f931be27be67606b9d2622beea54208976f1743a70909029619f50a6e5d4a
    source      a74b7efa387bc9d108d7d0115d831fe9b414b29ae7124f331b622b4efa0427c8
    panel       da_a2_resting_v1 / 1.0.0
    contract    c18ad4cd2cf08f6fefb2e340573760da7000bc1d8eb4ad38783b873c018e57b8
    model       cai_real_da-a2_da_a2_resting_v1 / 0.2.0
    protocol    CAI-D047-CLEVELAND-EXPLORATORY-V1
    profile     CLEVELAND_D047_FROZEN_V1

It prepares the route. It does not open it. Nothing in this module can execute
against the original artifact, because authorization for that artifact requires a
genuine authority this tree does not contain and must never manufacture:

* ``GENUINE_EXECUTION_AUTHORITIES`` is empty and ``register_genuine_authority``
  refuses unconditionally;
* ``authorize_empirical_execution`` requires a genuine authority, so it always
  refuses today with ``empirical_execution_unavailable``;
* the worker-side lane gate (:class:`EmpiricalLaneGate`) refuses whenever the policy
  is not ratified **or** the authorization is not genuinely signed, so a worker that
  somehow reached this route with fabricated material still cannot deserialize.

What this module is NOT
-----------------------
* It is **not** historical admission. ``HISTORICAL_ADMISSION`` stays ``CLOSED`` and
  the historical producer-evidence gate is not touched, reopened or reinterpreted.
* It does **not** relabel the artifact synthetic. The original artifact is real; the
  route is contemporary and explicitly authorized, and a passing run would say only
  that this exact artifact behaved as observed in that exact runtime.
* It does **not** prove historical producer versions. A pass reports
  ``historical_producer_versions=UNPROVEN`` and ``historical_reproducibility=UNPROVEN``
  exactly as the ratified schema requires.
* It does **not** fabricate a reviewer, a signature or an operational key. The review
  binding is shaped and verified; producing one is an owner/central act.

Reuse map (unchanged components this route composes, never replaces)
------------------------------------------------------------------
======================  =====================================================
capture / custody       ``a2_seam.capture_and_authenticate`` (native handle
                        pinning via ``windows_bundle_capture``)
production staging      ``windows_protected_staging`` incl. the V6/V7 report
                        transport and the nested source package
runtime pins            ``producer_compatibility.CANDIDATE_PINS`` /
                        ``empirical_compatibility.candidate_runtime``
warnings-strict scope   ``conditional_historical.warnings_strict_scope``
quarantine fast path    ``conditional_historical.require_quarantine_free``
manifest + marker auth  ``captured_bundle.verify_captured_bytes``
identity derivation     ``a2_seam_worker.derive_identity_from_bytes``
authorization           ``a2_seam_worker.verify_authorization`` (Ed25519 grant)
reservation             ``a2_seam_trust.ConsumptionState`` (reserve/high-water/
                        revoke/burn)
``authorization record`` ``empirical_authorization.parse_empirical_authorization_record``
evidence record/envelope ``empirical_authorization.parse_empirical_evidence_record``,
                        ``build_evidence_envelope``, ``parse_evidence_envelope``
science                ``independent_checks.verify_numerics``,
                        ``synthetic_verification`` fixture battery,
                        ``scientific_wire.project_scientific``
======================  =====================================================

Absent genuine-route components (see the decision packet)
--------------------------------------------------------
1. a genuine execution-authorization authority (Ed25519 private key) held by the
   owner, outside this repository;
2. a genuine evidence-issuance key and a genuine review anchor, provisioned by the
   independent reviewer under the ratified procedure;
3. the ratified D1-D9 policy document with its concrete values (validity interval,
   consumption-state custodian, revocation procedure, reviewer identity);
4. the owner's real producer HMAC key, which is deliberately never present here.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

#: The route name. It is deliberately NOT ``historical_artifact``: the artifact is
#: historical, the *authorization basis* is contemporary observation.
LANE_CONTEMPORARY_EMPIRICAL = "contemporary_empirical"

CANDIDATE = "A2-EMPIRICAL-COMPATIBILITY-CANDIDATE-V1"
STATE = "CANDIDATE"
OPERATIONAL_EFFECT = "NONE"

HISTORICAL_ADMISSION = "CLOSED"

#: The one exact original artifact this route is prepared for. These are the values
#: Central published for V9 and they agree with the already-committed registry in
#: ``ai/diagnostic_scope.py``; the panel digest is recomputed from the accepted panel
#: contract at import time and never taken on trust.
ORIGINAL_ARTIFACT = {
    "bundle_dir_name": "cai_real_cleveland_d047_20261027T070610Z_deffa577",
    "manifest_sha256": "089f931be27be67606b9d2622beea54208976f1743a70909029619f50a6e5d4a",
    "source_sha256": "a74b7efa387bc9d108d7d0115d831fe9b414b29ae7124f331b622b4efa0427c8",
    "panel_contract_sha256": "c18ad4cd2cf08f6fefb2e340573760da7000bc1d8eb4ad38783b873c018e57b8",
    "model_id": "cai_real_da-a2_da_a2_resting_v1",
    "model_version": "0.2.0",
    "panel_id": "da_a2_resting_v1",
    "panel_version": "1.0.0",
    "protocol_id": "CAI-D047-CLEVELAND-EXPLORATORY-V1",
    "execution_profile": "CLEVELAND_D047_FROZEN_V1",
}

#: Refusal codes. Bounded, stable and sanitized; none of them carries a path, a byte
#: or a key.
REFUSAL_POLICY_NOT_RATIFIED = "empirical_policy_not_ratified"
REFUSAL_GENUINE_AUTHORITY_ABSENT = "genuine_authority_not_provisioned"
REFUSAL_EXECUTION_UNAVAILABLE = "empirical_execution_unavailable"
REFUSAL_WRONG_LANE = "empirical_lane_mismatch"
REFUSAL_ARTIFACT_FOREIGN = "empirical_artifact_not_the_authorized_one"
REFUSAL_IDENTITY_INCOMPLETE = "empirical_identity_incomplete"
REFUSAL_PANEL_CONTRACT_DRIFT = "empirical_panel_contract_drift"


class EmpiricalCandidateRefusal(Exception):
    """A bounded refusal from the prepared route. Never a partial acceptance."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(code)
        self.code = code
        self.detail = detail


# --------------------------------------------------------------------------- #
# Runtime identity: derived from accepted components, never re-declared
# --------------------------------------------------------------------------- #

def expected_runtime() -> dict[str, str]:
    """The exact six pins this route requires, from the accepted pin source."""
    from term1_ai_worker.producer_compatibility import CANDIDATE_PINS
    return dict(CANDIDATE_PINS)


def measured_runtime() -> dict[str, str]:
    """Measure the six versions of the interpreter actually running this code.

    ``empirical_compatibility.candidate_runtime`` is the accepted measurement; it
    raises when the interpreter does not match the pins, which is the behaviour this
    route wants (an off-pin host must not proceed silently).
    """
    from term1_ai_worker.empirical_compatibility import candidate_runtime
    return candidate_runtime()


def panel_contract_digest() -> str:
    """Recompute the accepted panel contract digest from the panel itself."""
    from ai.panels import DA_A2_RESTING_PANEL
    return DA_A2_RESTING_PANEL.contract_sha256


def original_artifact_identity() -> dict[str, str]:
    """The ten identity keys in the ratified order, asserted self-consistent."""
    from term1_ai_worker.empirical_authorization import IDENTITY_KEYS
    identity = {key: ORIGINAL_ARTIFACT[key] for key in IDENTITY_KEYS}
    verify_original_artifact(identity)
    return identity


def verify_original_artifact(expected_identity: Mapping[str, Any]) -> None:
    """Refuse any identity that is not exactly the authorized original artifact.

    Two independent statements must agree: the constant published for this route and
    the accepted panel contract compiled into the tree. A silent panel-contract drift
    (same panel id, different contract bytes) is refused rather than tolerated, because
    every downstream calibration and feature-order check is defined against it.
    """
    if panel_contract_digest() != ORIGINAL_ARTIFACT["panel_contract_sha256"]:
        raise EmpiricalCandidateRefusal(REFUSAL_PANEL_CONTRACT_DRIFT)
    if not isinstance(expected_identity, Mapping):
        raise EmpiricalCandidateRefusal(REFUSAL_IDENTITY_INCOMPLETE)
    mismatched = sorted(
        key for key, value in ORIGINAL_ARTIFACT.items()
        if expected_identity.get(key) != value)
    if mismatched:
        raise EmpiricalCandidateRefusal(REFUSAL_ARTIFACT_FOREIGN,
                                        ",".join(mismatched))


# --------------------------------------------------------------------------- #
# Policy: the ratified D1-D9 values. Empty by design — ratification is not mine.
# --------------------------------------------------------------------------- #

#: A ratified policy would be exactly these keys. Every value below is deliberately
#: absent: this tree contains no ratified decision, and inventing one would silently
#: ratify a policy choice. ``ratify_empirical_policy`` is the only writer and it
#: refuses, so the mapping cannot be populated from inside this repository at all.
RATIFIED_POLICY_KEYS: tuple[str, ...] = (
    "policy_id",                 # D0  identifier of the ratified document
    "not_before_utc",            # D1  offline validity interval (inclusive)
    "expires_at_utc",            # D1  offline validity interval (exclusive)
    "consumption_state_custodian",  # D2 named custodian of the local state file
    "revocation_procedure",      # D4 how a local revocation is authorized/applied
    "owner_id",                  # D3 owner identity bound by the grant
    "reviewer_id",               # D3 independent reviewer identity
    "review_anchor_sha256",      # D3 public review-anchor digest
    "deployment_id",             # D5 deployment bound by the grant
    "reference_status",          # D6 NOT_AVAILABLE or AUTHENTICATED_MATCH
    "reference_evidence_sha256",  # D6 required iff AUTHENTICATED_MATCH
)

#: The ratified policy. It is EMPTY, and that is the point: a caller cannot supply it,
#: the module cannot mutate it, and every consumer refuses while it is empty.
RATIFIED_POLICY: dict[str, Any] = {}


def policy_ratified() -> bool:
    """True only when a ratified policy is present AND complete."""
    return (set(RATIFIED_POLICY) == set(RATIFIED_POLICY_KEYS)
            and all(RATIFIED_POLICY.values()))


def policy_digest() -> str | None:
    """A digest of the ratified policy, or ``None`` when it is not ratified."""
    if not policy_ratified():
        return None
    import hashlib

    from term1_ai_worker.strict_json import canonical_json
    return hashlib.sha256(canonical_json(dict(RATIFIED_POLICY))).hexdigest()


def ratify_empirical_policy(*_args: Any, **_kwargs: Any) -> None:  # pragma: no cover
    """Refuse. Kept as an explicit failing symbol rather than a missing one.

    Ratification is an owner/central act recorded outside this repository; a function
    that could populate ``RATIFIED_POLICY`` from inside the candidate would let the
    code being reviewed grant itself its own policy. Making the attempt fail loudly is
    safer than leaving callers to look for a flag.
    """
    raise EmpiricalCandidateRefusal(REFUSAL_POLICY_NOT_RATIFIED)


# --------------------------------------------------------------------------- #
# Authority: genuine execution authorization. Empty, and unwritable from here.
# --------------------------------------------------------------------------- #

#: Registered genuine execution authorities, keyed by the digest of their public key.
#: Empty by construction: provisioning one is a separately ratified owner act.
GENUINE_EXECUTION_AUTHORITIES: dict[str, bytes] = {}

#: Registered genuine evidence-issuance keys, keyed by key-id.
GENUINE_EVIDENCE_AUTHORITIES: dict[str, bytes] = {}

#: Registered genuine review anchors, keyed by key-id.
GENUINE_REVIEW_ANCHORS: dict[str, bytes] = {}


def register_genuine_authority(*_args: Any, **_kwargs: Any) -> None:  # pragma: no cover
    """Refuse. Genuine authority provisioning is not authorized in this tree."""
    raise EmpiricalCandidateRefusal(REFUSAL_GENUINE_AUTHORITY_ABSENT)


def genuine_authorities_absent() -> dict[str, bool]:
    """Report, without exposing material, that no genuine authority exists."""
    return {"execution": not GENUINE_EXECUTION_AUTHORITIES,
            "evidence": not GENUINE_EVIDENCE_AUTHORITIES,
            "review": not GENUINE_REVIEW_ANCHORS}


def assert_fabricated_material_cannot_authorize(*, route: str,
                                                authorization_verified: bool,
                                                provenance: Any) -> None:
    """A fabricated authority may never authorize the original artifact (V9 §6).

    Called by the worker-side gate and by the custodian before any staging. Both
    conditions are independent: the provenance must be a genuinely registered root
    (which today is impossible) and the authorization must have verified.
    """
    if route != LANE_CONTEMPORARY_EMPIRICAL:
        raise EmpiricalCandidateRefusal(REFUSAL_WRONG_LANE)
    if provenance is None or getattr(provenance, "test_only", True) is not False:
        raise EmpiricalCandidateRefusal(REFUSAL_GENUINE_AUTHORITY_ABSENT)
    if authorization_verified is not True:
        raise EmpiricalCandidateRefusal(REFUSAL_GENUINE_AUTHORITY_ABSENT)


# --------------------------------------------------------------------------- #
# Custodian-side gate: the single decision point before any byte is staged
# --------------------------------------------------------------------------- #

@dataclass(frozen=True, slots=True)
class EmpiricalExecutionTicket:
    """Evidence that the custodian may proceed. Only ``authorize`` mints one.

    The ticket carries no key material. It records *which* independent statements were
    established, so a downstream stage can refuse a ticket it did not get from here.
    """

    lane: str
    artifact_identity: Mapping[str, str]
    policy_digest: str
    authorization_id: str
    high_water_seq: int
    runtime: Mapping[str, str]


def authorize_empirical_execution(*, expected_identity: Mapping[str, Any],
                                  grant: Mapping[str, Any] | None = None,
                                  anchors: Any = None) -> EmpiricalExecutionTicket:
    """Custodian-side gate for the original artifact. Refuses in this tree.

    The order is deliberate: the artifact is checked first (so a caller learns nothing
    about authority when it asked about the wrong artifact), then the policy, then the
    genuine authority, then the grant. Every one of those is a real requirement that a
    ratified future run must satisfy; today the policy and the authority are absent, so
    the refusal is deterministic and is not a placeholder.

    ``grant``/``anchors`` are accepted so that the *shape* of a future call is fixed and
    testable; no caller can make this return by supplying fabricated ones.
    """
    verify_original_artifact(expected_identity)
    if not policy_ratified():
        raise EmpiricalCandidateRefusal(REFUSAL_POLICY_NOT_RATIFIED)
    if genuine_authorities_absent()["execution"]:      # pragma: no cover - unreachable
        raise EmpiricalCandidateRefusal(REFUSAL_GENUINE_AUTHORITY_ABSENT)
    raise EmpiricalCandidateRefusal(REFUSAL_EXECUTION_UNAVAILABLE)  # pragma: no cover


# --------------------------------------------------------------------------- #
# Worker-side gate: refuses before any deserialization can occur
# --------------------------------------------------------------------------- #

def empirical_lane_gate(*, lane: str, policy: Mapping[str, Any] | None = None,
                        authorization_verified: bool = False,
                        provenance: Any = None) -> dict:
    """The worker's last gate on this route. Refuses unless everything is genuine.

    This runs *inside* the restricted worker, after the staged source authenticated and
    after the worker re-derived the identity from the bytes, and *before* the predictor
    is constructed. It therefore protects against a custodian that was compromised or
    patched: the worker needs no trust in the caller to refuse.

    The historical lane is left exactly as it was — it refuses unconditionally, before
    this gate is even consulted.
    """
    from term1_ai_worker.a2_seam_worker import (
        LANE_CONTEMPORARY_EMPIRICAL as WORKER_EMPIRICAL,
        LANE_HISTORICAL, REFUSAL_HISTORICAL, WorkerRefusal)

    if lane == LANE_HISTORICAL:
        raise WorkerRefusal(REFUSAL_HISTORICAL)
    if lane != WORKER_EMPIRICAL:
        raise WorkerRefusal(REFUSAL_WRONG_LANE)
    if not isinstance(policy, Mapping) or set(policy) != set(RATIFIED_POLICY_KEYS):
        raise WorkerRefusal(REFUSAL_POLICY_NOT_RATIFIED)
    if provenance is None or getattr(provenance, "test_only", True) is not False:
        raise WorkerRefusal(REFUSAL_GENUINE_AUTHORITY_ABSENT)
    if authorization_verified is not True:
        raise WorkerRefusal(REFUSAL_GENUINE_AUTHORITY_ABSENT)
    return {"lane": WORKER_EMPIRICAL, "policy_digest": policy_digest(),
            "gate": "empirical_lane_gate", "admitted": True}


# --------------------------------------------------------------------------- #
# Conditions a future run must satisfy — declared, not evaluated, no verdict here
# --------------------------------------------------------------------------- #

#: Every condition the ratified procedure requires before evidence may be issued.
#: A future run reports each one from a MEASUREMENT; nothing here may pre-fill them.
REQUIRED_EXECUTION_CONDITIONS: tuple[str, ...] = (
    "original_producer_hmac_authenticated",     # captured_bundle HMAC over manifest
    "acceptance_marker_verified",               # marker schema + bindings
    "quarantine_absent",                        # sentinel fast path
    "artifact_identity_exact",                  # ten keys + six siblings
    "six_sibling_digests_exact",
    "native_custody_continuous",                # NATIVE_HANDLE_PINNED
    "single_exact_byte_deserialization",        # one load, from pinned bytes
    "warnings_strict_scope",                    # InconsistentVersionWarning is an error
    "pinned_runtime_measured",                  # the exact six pins
    "fixed_fabricated_fixtures",                # 4: 2 verified, 2 abstained
    "independent_raw_and_calibrated_numerics",
    "all_32_coalitions_evaluated",
    "lime_quality_and_withholding_policy",
    "repeatability_verified",
    "missingness_verified",
    "refusal_controls_measured",
    "cleanup_verified",
    "runtime_persistence_none",
    "independent_review_bound",                 # signed reviewer record
)

#: Conditions that are STRUCTURAL claims rather than measurements. They are reported
#: separately and never counted as measurements of the host.
STRUCTURAL_CONDITIONS: tuple[str, ...] = ("runtime_persistence_none",)


def condition_report() -> dict:
    """The declared condition set. Every value is ``None`` (not yet observed)."""
    return {
        "candidate": CANDIDATE,
        "state": STATE,
        "lane": LANE_CONTEMPORARY_EMPIRICAL,
        "artifact": dict(ORIGINAL_ARTIFACT),
        "required": list(REQUIRED_EXECUTION_CONDITIONS),
        "structural": list(STRUCTURAL_CONDITIONS),
        "observations": {name: None for name in REQUIRED_EXECUTION_CONDITIONS},
        "policy_ratified": policy_ratified(),
        "genuine_authorities": genuine_authorities_absent(),
        "historical_admission": HISTORICAL_ADMISSION,
        "historical_producer_versions": "UNPROVEN",
        "historical_reproducibility": "UNPROVEN",
        "clinical_validity": "NOT_ASSESSED",
        "operational_effect": OPERATIONAL_EFFECT,
    }
