"""CONTEMPORARY EMPIRICAL COMPATIBILITY ROUTE — ratified engineering (V10).

Owner-approved engineering implementation of D1-D10 for exactly one original
artifact:

    bundle      cai_real_cleveland_d047_20261027T070610Z_deffa577
    manifest    089f931be27be67606b9d2622beea54208976f1743a70909029619f50a6e5d4a
    source      a74b7efa387bc9d108d7d0115d831fe9b414b29ae7124f331b622b4efa0427c8
    panel       da_a2_resting_v1 / 1.0.0
    contract    c18ad4cd2cf08f6fefb2e340573760da7000bc1d8eb4ad38783b873c018e57b8
    model       cai_real_da-a2_da_a2_resting_v1 / 0.2.0
    protocol    CAI-D047-CLEVELAND-EXPLORATORY-V1
    profile     CLEVELAND_D047_FROZEN_V1

WHAT THIS MODULE IS
-------------------
The *authorization and eligibility* half of the route, implemented for real:

* D1  strict bounded offline validity (not-before / expiry, <= 24 h, one session);
* D2  validated local consumption state with the declared rollback limitation;
* D3  four separated roles, with Ed25519 trust-anchor verification — never a
      caller-supplied "verified" flag and never a caller-supplied public key;
* D4  local revocation checked before execution and before issuance;
* D5  the signed authorization binds artifact, marker, six siblings, commit, tree,
      deployment, owner, reviewer, high-water, policy digest, route and runtime;
* D6  conditional reference semantics with real nullability;
* D7  marker digest accepted only through the signed authorization, with
      ``MARKER_PROVENANCE=UNRESOLVED`` preserved;
* D8  native-only genuine evidence;
* D9  three distinct lanes with the historical lane permanently refuse-first;
* D10 authenticated lane derivation from a *signed registry entry*, never from a
      caller lane, boolean, provenance attribute or untrusted registry in the spec.

WHAT THIS MODULE IS NOT
-----------------------
It holds **no operational key material** and cannot obtain any. There is no
module-level mutable registry of authorities and, since OPR-01/F01, no
``OPERATIONAL_BOUNDARY`` global either: the installed boundary lives in
:mod:`term1_ai_worker.empirical_authority`'s private ledger and is written only by
``install_operational_boundary``, which verifies protected store files. Every
operational entry point therefore refuses with
``genuine_authority_not_provisioned`` until the owner performs the offline
provisioning procedure **and** installs the result. A test-only boundary can drive every code path in
the engineering harness and can never authorize the original artifact, because the
production entry does not consult the harness marker at all.

The actual custodian/worker execution lives in ``empirical_runner``, which reuses
the accepted V8 infrastructure. This module only decides whether execution is
permitted.

Preserved throughout:
``HISTORICAL_ADMISSION=CLOSED``, ``MARKER_PROVENANCE=UNRESOLVED``,
``HISTORICAL_PRODUCER_VERSIONS=UNPROVEN``, ``REAL_A2=NOT_RUN``.
"""
from __future__ import annotations

import base64
from dataclasses import dataclass, field
import hashlib
import hmac
import os
import time
from pathlib import Path
from typing import Any, Mapping

from term1_ai_worker.strict_json import (
    HEX, COMMIT, VERSION, StrictJsonRefusal, bounded_json_object, canonical_json,
    reject_path_like, require_ascii, require_commit, require_hex64,
    require_rfc3339_utc, require_uuid4)

CANDIDATE = "A2-EMPIRICAL-COMPATIBILITY-CANDIDATE-V2"
STATE = "CANDIDATE"
OPERATIONAL_EFFECT = "NONE"

LANE_SYNTHETIC_FIXTURE = "synthetic_fixture"
LANE_HISTORICAL = "historical_artifact"
LANE_CONTEMPORARY_EMPIRICAL = "contemporary_empirical"
LANES = (LANE_SYNTHETIC_FIXTURE, LANE_HISTORICAL, LANE_CONTEMPORARY_EMPIRICAL)

HISTORICAL_ADMISSION = "CLOSED"
MARKER_PROVENANCE = "UNRESOLVED"
HISTORICAL_PRODUCER_VERSIONS = "UNPROVEN"
HISTORICAL_REPRODUCIBILITY = "UNPROVEN"

#: The exact original artifact this route is prepared for. The panel digest and the
#: feature order are additionally recomputed from the accepted compiled panel, so a
#: silent drift between this constant and the tree is refused rather than tolerated.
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

#: The accepted five-feature order, preserved exactly (D5 / §5).
ORIGINAL_FEATURE_ORDER = ("age", "sex", "cp", "trestbps", "restecg")

#: The accepted compiled panel contract digest. Redeclared here so the identity check
#: does not import the whole panel on every call; :func:`verify_target_artifact`
#: recomputes the live value and compares, so drift is still caught.
DA_PANEL_CONTRACT_SHA256 = (
    "c18ad4cd2cf08f6fefb2e340573760da7000bc1d8eb4ad38783b873c018e57b8")

# --------------------------------------------------------------------------- #
# Refusal codes (bounded, sanitized, stable)
# --------------------------------------------------------------------------- #

REFUSAL_MALFORMED = "empirical_malformed"
REFUSAL_POLICY_NOT_RATIFIED = "empirical_policy_not_ratified"
REFUSAL_POLICY_MALFORMED = "empirical_policy_malformed"
REFUSAL_POLICY_EXPIRED = "empirical_policy_expired"
REFUSAL_POLICY_NOT_YET_VALID = "empirical_policy_not_yet_valid"
REFUSAL_POLICY_INTERVAL = "empirical_policy_interval_exceeded"
REFUSAL_POLICY_DIGEST = "empirical_policy_digest_mismatch"
REFUSAL_POLICY_CONFLICT = "empirical_policy_conflict"
REFUSAL_POLICY_UNSIGNED = "empirical_policy_unauthenticated"
REFUSAL_GENUINE_AUTHORITY_ABSENT = "genuine_authority_not_provisioned"
REFUSAL_EXECUTION_UNAVAILABLE = "empirical_execution_unavailable"
REFUSAL_WRONG_LANE = "empirical_lane_mismatch"
REFUSAL_LANE_NOT_AUTHORIZED = "empirical_lane_not_authorized"
REFUSAL_ARTIFACT_FOREIGN = "empirical_artifact_not_the_authorized_one"
REFUSAL_IDENTITY_INCOMPLETE = "empirical_identity_incomplete"
REFUSAL_PANEL_CONTRACT_DRIFT = "empirical_panel_contract_drift"
REFUSAL_ANCHOR_MISMATCH = "empirical_anchor_mismatch"
REFUSAL_ANCHOR_UNTRUSTED = "empirical_anchor_untrusted"
REFUSAL_SIGNATURE_INVALID = "empirical_signature_invalid"
REFUSAL_AUTHORIZATION_BINDING = "empirical_authorization_binding_mismatch"
REFUSAL_AUTHORIZATION_EXPIRED = "empirical_authorization_expired"
REFUSAL_AUTHORIZATION_REPLAY = "empirical_authorization_already_consumed"
REFUSAL_AUTHORIZATION_REVOKED = "empirical_authorization_revoked"
REFUSAL_HIGH_WATER = "empirical_high_water_regressed"
REFUSAL_REFERENCE = "empirical_reference_mismatch"
REFUSAL_RUNTIME_NOT_PINNED = "empirical_runtime_not_pinned"
REFUSAL_CUSTODY_NOT_NATIVE = "empirical_custody_not_native"
REFUSAL_REGISTRY_UNTRUSTED = "empirical_registry_untrusted"
REFUSAL_CAPTURE_UNAUTHENTICATED = "empirical_capture_unauthenticated"

#: The longest offline validity interval this route will accept (D1).
MAX_VALIDITY_SECONDS = 24 * 60 * 60

#: Declared, and never overclaimed (D2).
ROLLBACK_LIMITATION = "NOT_PROOF_AGAINST_FULL_SYSTEM_RESTORE"

#: Declared offline blind spot (D4).
REVOCATION_LIMITATION = "REMOTE_REVOCATION_UNKNOWN_UNTIL_MATERIALIZED_LOCALLY"

#: The only custody label that may back genuine evidence (D8).
CUSTODY_NATIVE = "NATIVE_HANDLE_PINNED"


class EmpiricalCandidateRefusal(Exception):
    """A bounded refusal from this route. Never a partial acceptance."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(code)
        self.code = code
        self.detail = detail


# --------------------------------------------------------------------------- #
# Runtime identity
# --------------------------------------------------------------------------- #

def expected_runtime() -> dict[str, str]:
    """The exact six pins, from the accepted single pin source."""
    from term1_ai_worker.producer_compatibility import CANDIDATE_PINS
    return dict(CANDIDATE_PINS)


def measured_runtime() -> dict[str, str]:
    """Measure the running interpreter; raise when it is off-pin."""
    from term1_ai_worker.empirical_compatibility import candidate_runtime
    return candidate_runtime()


def panel_contract_digest() -> str:
    """Recompute the accepted panel contract digest from the compiled panel."""
    from ai.panels import DA_A2_RESTING_PANEL
    return DA_A2_RESTING_PANEL.contract_sha256


def original_feature_order() -> tuple[str, ...]:
    """The accepted five-feature order, from the compiled panel."""
    from ai.panels import DA_A2_RESTING_PANEL
    return tuple(DA_A2_RESTING_PANEL.feature_names)


def original_artifact_identity() -> dict[str, str]:
    """The ten identity keys in the ratified order, asserted self-consistent."""
    from term1_ai_worker.empirical_authorization import IDENTITY_KEYS
    identity = {key: ORIGINAL_ARTIFACT[key] for key in IDENTITY_KEYS}
    verify_original_artifact(identity)
    return identity


def identity_core(identity: Any) -> dict[str, str]:
    """Project an identity onto the ten ratified keys.

    The worker's derived identity additionally carries ``marker_sha256`` (it is a bound
    identity key there), while the policy documents deliberately keep the marker on its
    own field so the acceptance-marker binding stays explicit (D7). Projecting here
    means the same comparison works on both shapes without either side loosening its
    closed key set.
    """
    from term1_ai_worker.empirical_authorization import IDENTITY_KEYS
    if not isinstance(identity, Mapping):
        raise EmpiricalCandidateRefusal(REFUSAL_IDENTITY_INCOMPLETE)
    missing = [key for key in IDENTITY_KEYS if key not in identity]
    if missing:
        raise EmpiricalCandidateRefusal(REFUSAL_IDENTITY_INCOMPLETE,
                                        ",".join(missing))
    return {key: identity[key] for key in IDENTITY_KEYS}


def verify_target_artifact(*, expected_identity: Any,
                           target_identity: Any) -> None:
    """Refuse any identity that is not exactly the artifact this boundary targets.

    A single generalized check, used by every gate, so the production target and a
    fabricated test target are validated by the SAME code. The accepted compiled panel
    is re-verified on every call, because a silent panel drift would invalidate every
    downstream calibration comparison regardless of which artifact is targeted.

    ``target_identity`` comes from the trust boundary, never from the caller.
    """
    if panel_contract_digest() != DA_PANEL_CONTRACT_SHA256:
        raise EmpiricalCandidateRefusal(REFUSAL_PANEL_CONTRACT_DRIFT, "contract")
    if original_feature_order() != ORIGINAL_FEATURE_ORDER:
        raise EmpiricalCandidateRefusal(REFUSAL_PANEL_CONTRACT_DRIFT, "feature_order")
    if not isinstance(target_identity, Mapping) or not target_identity:
        raise EmpiricalCandidateRefusal(REFUSAL_IDENTITY_INCOMPLETE, "target")
    expected = identity_core(expected_identity)
    target = identity_core(target_identity)
    mismatched = sorted(key for key, value in target.items()
                        if expected.get(key) != value)
    if mismatched:
        raise EmpiricalCandidateRefusal(REFUSAL_ARTIFACT_FOREIGN,
                                        ",".join(mismatched))


def verify_original_artifact(expected_identity: Any) -> None:
    """Refuse any identity that is not exactly the authorized original artifact.

    Two independent statements must agree: the constant published for this route and
    the accepted compiled panel. Both the panel *contract digest* and the *feature
    order* are checked, because every downstream calibration comparison is defined
    against them.

    This is the PRODUCTION target check. The engineering harness uses
    :func:`verify_target_artifact` with a fabricated target from a test-only boundary;
    see :func:`provision_boundary` for the rule that keeps the two apart.
    """
    verify_target_artifact(expected_identity=expected_identity,
                           target_identity=ORIGINAL_ARTIFACT)


# --------------------------------------------------------------------------- #
# D1/D6 — the ratified policy: strict field validation, not truthiness (F01)
# --------------------------------------------------------------------------- #

#: Every field of a ratified policy document. ``reference_evidence_sha256`` is
#: conditionally nullable (D6): 64-hex under AUTHENTICATED_MATCH, ``None`` under
#: NOT_AVAILABLE. The attestation is a REQUIRED additional key — a policy that is not
#: signed is not a policy.
POLICY_KEYS: tuple[str, ...] = (
    "schema_version",
    "policy_id",
    "not_before_utc",
    "expires_at_utc",
    "consumption_state_custodian",
    "revocation_procedure",
    "owner_id",
    "reviewer_id",
    "review_anchor_sha256",
    "deployment_id",
    "reference_status",
    "reference_evidence_sha256",
)
POLICY_SCHEMA = "term1.a2.empirical-policy/v1"
POLICY_SIGNING_DOMAIN = b"cardioassist.term1.a2.empirical-policy/v1\x00"
POLICY_ATTESTATION_KEYS = frozenset(("scheme", "key_id", "signature_b64"))
POLICY_ATTESTATION_SCHEME = "ed25519-local-empirical-policy-v1"
MAX_POLICY_BYTES = 32_768

REFERENCE_NOT_AVAILABLE = "NOT_AVAILABLE"
REFERENCE_AUTHENTICATED_MATCH = "AUTHENTICATED_MATCH"
REFERENCE_STATUSES = (REFERENCE_NOT_AVAILABLE, REFERENCE_AUTHENTICATED_MATCH)


def _parse_utc(value: Any, code: str = REFUSAL_POLICY_MALFORMED) -> str:
    try:
        require_rfc3339_utc(value, code)
    except StrictJsonRefusal:
        raise EmpiricalCandidateRefusal(REFUSAL_POLICY_MALFORMED) from None
    return value


def _utc_seconds(value: str) -> int:
    """RFC 3339 UTC (literal Z) to epoch seconds.

    The validity interval must be *bounded*, so lexicographic comparison is not
    enough once arithmetic is needed; the strict format is already enforced upstream.
    """
    import calendar
    return calendar.timegm(time.strptime(value, "%Y-%m-%dT%H:%M:%SZ"))


def policy_core(policy: Mapping[str, Any]) -> dict:
    return {key: policy[key] for key in POLICY_KEYS}


def policy_payload(policy: Mapping[str, Any]) -> bytes:
    """The canonical signed bytes of a policy: every field, no attestation."""
    return POLICY_SIGNING_DOMAIN + canonical_json(policy_core(policy))


def policy_digest_of(policy: Mapping[str, Any]) -> str:
    """Digest of a validated policy — the value D5 binds into the authorization."""
    return hashlib.sha256(canonical_json(policy_core(policy))).hexdigest()


def validate_policy(policy: Any, *, now_utc: str | None = None,
                    anchor: Any = None) -> dict:
    """Strictly validate a ratified policy document (F01).

    Replaces the previous ``all(RATIFIED_POLICY.values())`` check, which was wrong in
    both directions: under D6 the legitimate ``NOT_AVAILABLE`` disposition carries
    ``reference_evidence_sha256 = None``, so a truthiness test can never accept a
    correct policy — while a looser field-permitting test would accept a broken one.

    Checks, in order: exact key set (including the attestation); schema; every
    identifier's shape and path-likeness; owner != reviewer; the validity interval's
    ORDER and BOUND (<= 24 h, D1); the reference-status/nullability coupling (D6); the
    review anchor digest; and the Ed25519 attestation when an anchor is supplied.
    """
    malformed = REFUSAL_POLICY_MALFORMED
    if not isinstance(policy, Mapping):
        raise EmpiricalCandidateRefusal(REFUSAL_POLICY_NOT_RATIFIED)
    if set(policy) != set(POLICY_KEYS) | {"attestation"}:
        # a missing or extra field is never "not ratified enough"; it is malformed
        raise EmpiricalCandidateRefusal(malformed, "fields")
    if policy["schema_version"] != POLICY_SCHEMA:
        raise EmpiricalCandidateRefusal(malformed, "schema_version")
    try:
        require_ascii(policy["policy_id"], max_length=128, refusal_code=malformed)
        reject_path_like(policy["policy_id"], malformed)
        require_ascii(policy["consumption_state_custodian"], max_length=128,
                      refusal_code=malformed)
        reject_path_like(policy["consumption_state_custodian"], malformed)
        require_ascii(policy["revocation_procedure"], max_length=128,
                      refusal_code=malformed)
        reject_path_like(policy["revocation_procedure"], malformed)
        require_ascii(policy["owner_id"], max_length=128, refusal_code=malformed)
        require_ascii(policy["reviewer_id"], max_length=128, refusal_code=malformed)
        reject_path_like(policy["owner_id"], malformed)
        reject_path_like(policy["reviewer_id"], malformed)
        require_uuid4(policy["deployment_id"], malformed)
        require_hex64(policy["review_anchor_sha256"], malformed)
    except StrictJsonRefusal:
        raise EmpiricalCandidateRefusal(malformed, "identifier") from None
    if policy["owner_id"] == policy["reviewer_id"]:
        # the reviewer must be independent of the owner (D3)
        raise EmpiricalCandidateRefusal(REFUSAL_POLICY_CONFLICT, "reviewer_is_owner")

    not_before = _parse_utc(policy["not_before_utc"])
    expires = _parse_utc(policy["expires_at_utc"])
    if not _utc_seconds(not_before) < _utc_seconds(expires):
        raise EmpiricalCandidateRefusal(REFUSAL_POLICY_INTERVAL, "ordering")
    if _utc_seconds(expires) - _utc_seconds(not_before) > MAX_VALIDITY_SECONDS:
        raise EmpiricalCandidateRefusal(REFUSAL_POLICY_INTERVAL, "too_long")
    if now_utc is not None:
        now = _parse_utc(now_utc)
        if _utc_seconds(now) < _utc_seconds(not_before):
            raise EmpiricalCandidateRefusal(REFUSAL_POLICY_NOT_YET_VALID)
        if _utc_seconds(now) >= _utc_seconds(expires):
            raise EmpiricalCandidateRefusal(REFUSAL_POLICY_EXPIRED)

    status = policy["reference_status"]
    if status not in REFERENCE_STATUSES:
        raise EmpiricalCandidateRefusal(malformed, "reference_status")
    reference = policy["reference_evidence_sha256"]
    if status == REFERENCE_NOT_AVAILABLE:
        if reference is not None:                       # D6: null, exactly
            raise EmpiricalCandidateRefusal(malformed, "reference_not_null")
    elif not isinstance(reference, str) or not HEX.fullmatch(reference):
        raise EmpiricalCandidateRefusal(malformed, "reference_absent")

    attestation = policy["attestation"]
    if not isinstance(attestation, Mapping) or set(attestation) != POLICY_ATTESTATION_KEYS:
        raise EmpiricalCandidateRefusal(REFUSAL_POLICY_UNSIGNED, "attestation")
    if attestation["scheme"] != POLICY_ATTESTATION_SCHEME:
        raise EmpiricalCandidateRefusal(REFUSAL_POLICY_UNSIGNED, "scheme")
    # The anchor-binding check lives inside ``_verify_policy_attestation`` and therefore
    # runs whether or not a caller supplies an anchor: a policy that does not name the
    # authority that attested it is malformed on its own terms.
    _verify_policy_attestation(policy, anchor)
    return dict(policy)


def _verify_policy_attestation(policy: Mapping[str, Any], anchor: Any) -> None:
    """Verify the attestation, and that it is the authority the record NAMES.

    Two obligations, in this order:

    1. ``attestation.key_id`` must equal ``review_anchor_sha256`` — the record must name
       the authority that attested it, or the field is decorative and the record could
       be paired with a different authority at verification time. This is a
       self-consistency check and runs even when no anchor is supplied.
    2. when an anchor IS supplied it must be that authority, and the signature must
       verify over the canonical payload.
    """
    attestation = policy["attestation"]
    if not hmac.compare_digest(attestation["key_id"],
                               policy["review_anchor_sha256"]):
        raise EmpiricalCandidateRefusal(REFUSAL_POLICY_UNSIGNED, "anchor_binding")
    if anchor is None:
        return
    public = _as_ed25519_public(anchor, REFUSAL_POLICY_UNSIGNED)
    if not hmac.compare_digest(
            attestation["key_id"],
            hashlib.sha256(public.public_bytes_raw()).hexdigest()):
        raise EmpiricalCandidateRefusal(REFUSAL_ANCHOR_UNTRUSTED, "policy_key_id")
    try:
        public.verify(_b64decode(attestation["signature_b64"]),
                      policy_payload(policy))
    except EmpiricalCandidateRefusal:
        raise
    except Exception:
        raise EmpiricalCandidateRefusal(REFUSAL_POLICY_UNSIGNED, "signature") from None


def sign_policy(policy: Mapping[str, Any], *, private_key: Any) -> dict:
    """Attach an Ed25519 attestation. The authority holder's act, never this module's."""
    core = {key: policy[key] for key in POLICY_KEYS}
    signature = private_key.sign(POLICY_SIGNING_DOMAIN + canonical_json(core))
    signed = dict(core)
    signed["attestation"] = {
        "scheme": POLICY_ATTESTATION_SCHEME,
        "key_id": hashlib.sha256(
            private_key.public_key().public_bytes_raw()).hexdigest(),
        "signature_b64": _b64encode(signature),
    }
    return signed


#: Operator-relevant evidence of the *declared* policy state. Populated only by
#: ``load_ratified_policy`` from a protected owner-local file, which does not exist
#: until the owner provisions it. It is reporting state, never authority: every
#: decision below takes its policy as an explicit argument.
RATIFIED_POLICY: dict[str, Any] = {}


def ratify_empirical_policy(*_args: Any, **_kwargs: Any) -> None:  # pragma: no cover
    """Refuse. Ratification is an owner/central act outside this repository."""
    raise EmpiricalCandidateRefusal(REFUSAL_POLICY_NOT_RATIFIED)


def load_ratified_policy(*, raw: bytes, anchor: Any, now_utc: str) -> dict:
    """Parse, authenticate and validate a policy document from its exact bytes.

    The real loader the operational entry uses. It never mutates ``RATIFIED_POLICY``:
    a boundary object carries the validated policy explicitly, so a process-wide
    mutable default cannot become authority.
    """
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_POLICY_BYTES:
        raise EmpiricalCandidateRefusal(REFUSAL_POLICY_MALFORMED, "bounds")
    try:
        doc = bounded_json_object(raw, max_bytes=MAX_POLICY_BYTES,
                                  refusal_code=REFUSAL_POLICY_MALFORMED)
    except StrictJsonRefusal:
        raise EmpiricalCandidateRefusal(REFUSAL_POLICY_MALFORMED) from None
    return validate_policy(doc, now_utc=now_utc, anchor=anchor)


def policy_digest(policy: Mapping[str, Any] | None = None) -> str | None:
    """Digest of the DECLARED policy, or ``None`` when none has been loaded.

    Reporting only: every authorization decision recomputes its own digest from the
    policy document it was given.
    """
    candidate = RATIFIED_POLICY if policy is None else policy
    if not candidate:
        return None
    try:
        validated = validate_policy(candidate)
    except EmpiricalCandidateRefusal:
        return None
    return policy_digest_of(validated)


def policy_ratified(policy: Mapping[str, Any] | None = None) -> bool:
    """True only when a supplied policy validates fully (F01 replacement).

    Reports the state of the *declared* policy for the runbook. It is never an
    authorization input: ``authorize_empirical_execution`` and ``empirical_lane_gate``
    both take and validate a concrete policy document.
    """
    candidate = RATIFIED_POLICY if policy is None else policy
    if not candidate:
        return False
    try:
        validate_policy(candidate)
    except EmpiricalCandidateRefusal:
        return False
    return True


# --------------------------------------------------------------------------- #
# D3/F02 — trust anchors: Ed25519 public material, verified, never assumed
# --------------------------------------------------------------------------- #

def _as_ed25519_public(value: Any, code: str = REFUSAL_ANCHOR_UNTRUSTED) -> Any:
    """Coerce 32 raw bytes (or an existing key) to Ed25519 public material."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    if isinstance(value, Ed25519PublicKey):
        return value
    if isinstance(value, (bytes, bytearray)) and len(value) == 32:
        return Ed25519PublicKey.from_public_bytes(bytes(value))
    raise EmpiricalCandidateRefusal(code, "public_key")


def _b64decode(value: Any) -> bytes:
    if type(value) is not str or not 1 <= len(value) <= 4096:
        raise EmpiricalCandidateRefusal(REFUSAL_MALFORMED, "signature")
    try:
        return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
    except Exception:
        raise EmpiricalCandidateRefusal(REFUSAL_MALFORMED, "signature") from None


def _b64encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def public_key_digest(public: Any) -> str:
    """sha256 of the raw Ed25519 public bytes — the anchor identity."""
    return hashlib.sha256(_as_ed25519_public(public).public_bytes_raw()).hexdigest()


#: Every trust role must be distinct and independently custodied (D3).
ROLE_PRODUCER_HMAC = "producer_hmac"
ROLE_EXECUTION_AUTHORIZATION = "execution_authorization"
ROLE_EVIDENCE_ISSUANCE = "evidence_issuance"
ROLE_REVIEW = "review"
TRUST_ROLES = (ROLE_PRODUCER_HMAC, ROLE_EXECUTION_AUTHORIZATION,
               ROLE_EVIDENCE_ISSUANCE, ROLE_REVIEW)


@dataclass(frozen=True, slots=True)
class EmpiricalTrustBoundary:
    """The independently provisioned anchors for ONE verification session.

    Constructed only through :func:`provision_boundary`, which enforces role
    separation and records whether the boundary is test-only. ``test_only=True``
    boundaries are valid for engineering verification and can never authorize the
    original artifact — the distinction is a property of the object, not a caller
    argument, and the production entry never consults a harness flag.
    """

    producer_hmac_key: bytes
    execution_authorization_public: Any
    evidence_issuance_public: Any
    review_public: Any
    deployment_id: str
    commit: str
    tree: str
    state_dir: Path
    test_only: bool
    owner_id: str
    reviewer_id: str
    target_identity: Mapping[str, str]
    #: F03: the digest of the INDEPENDENTLY established anchor commitment. Present only
    #: for an operational boundary. It is what the worker re-derives from the public
    #: keys it receives, so keys in a spec are worthless without it.
    anchor_commitment_sha256: str | None = None
    #: R6/F02: the three APPROVED role SIDs, carried so the worker can rebuild the store
    #: whose digest the commitment names. Empty strings mean "this boundary is not bound
    #: to an approved authority" -- which is exactly true of a fabricated test boundary,
    #: and is why the worker's reconstruction demands real values only for an operational
    #: leg. Defaults are empty rather than invented: a fabricated SID would be a claim.
    custodian_sid: str = ""
    reviewer_sid: str = ""
    issuer_sid: str = ""

    def role_digests(self) -> dict[str, str]:
        digests = {
            ROLE_PRODUCER_HMAC: hashlib.sha256(bytes(self.producer_hmac_key)).hexdigest(),
            ROLE_EXECUTION_AUTHORIZATION: public_key_digest(
                self.execution_authorization_public),
            ROLE_EVIDENCE_ISSUANCE: public_key_digest(self.evidence_issuance_public),
            ROLE_REVIEW: public_key_digest(self.review_public),
        }
        if len(set(digests.values())) != len(digests):
            # two roles sharing key material couples their failure domains (D3)
            raise EmpiricalCandidateRefusal(REFUSAL_ANCHOR_MISMATCH,
                                            "roles_not_separated")
        return digests

    def worker_anchors(self, *, scratch_root: Path) -> dict[str, Any]:
        """What may cross into the worker: PUBLIC material only (D3).

        The producer HMAC key and the evidence-issuance private material never cross
        the process boundary. The worker re-verifies the authorization and the registry
        entry itself against these public anchors, so neither a compromised custodian
        nor a patched parent can grant permission.
        """
        return {
            "execution_authorization_public": _as_ed25519_public(
                self.execution_authorization_public).public_bytes_raw(),
            "evidence_issuance_public": _as_ed25519_public(
                self.evidence_issuance_public).public_bytes_raw(),
            "review_public": _as_ed25519_public(self.review_public).public_bytes_raw(),
            "deployment_id": self.deployment_id,
            "commit": self.commit,
            "tree": self.tree,
            "owner_id": self.owner_id,
            "reviewer_id": self.reviewer_id,
            "test_only": self.test_only,
            "target_identity": dict(self.target_identity),
            # R6/F02: the approved role SIDs cross with the public anchors. They are part
            # of the store the worker reconstructs and therefore of the commitment digest;
            # without them an honest transport could not reproduce the approved store.
            "custodian_sid": self.custodian_sid,
            "reviewer_sid": self.reviewer_sid,
            "issuer_sid": self.issuer_sid,
            "scratch_root": str(scratch_root),
            # F03: the anchor COMMITMENT crosses the boundary, so the worker can prove
            # the keys it received are the independently established ones. It is a
            # digest: it carries no capability and cannot be used to forge anything.
            "anchor_commitment_sha256": self.anchor_commitment_sha256,
        }


def provision_boundary(*, producer_hmac_key: bytes, execution_authorization_public: Any,
                       evidence_issuance_public: Any, review_public: Any,
                       deployment_id: str, commit: str, tree: str, state_dir: Path,
                       owner_id: str, reviewer_id: str, test_only: bool,
                       target_identity: Mapping[str, str] | None = None,
                       anchor_commitment_sha256: str | None = None,
                       custodian_sid: str = "", reviewer_sid: str = "",
                       issuer_sid: str = ""
                       ) -> EmpiricalTrustBoundary:
    """Validate and freeze a boundary. Role separation is enforced here, not asserted.

    The TARGET RULE (F02/D10) is enforced here and cannot be relaxed by an argument:

    * an operational boundary (``test_only=False``) targets the original artifact and
      NOTHING else — a caller cannot point operational authority at a different bundle;
    * a test-only boundary may target a fabricated artifact, and such a boundary can
      never drive the production entry, so a fabricated target can never be reached by
      operational code.

    ``target_identity`` is therefore a *test-only* argument in practice: for the
    operational case it is ignored and replaced by the ratified constant.
    """
    if not (isinstance(producer_hmac_key, (bytes, bytearray))
            and 32 <= len(producer_hmac_key) <= 4096):
        raise EmpiricalCandidateRefusal(REFUSAL_ANCHOR_UNTRUSTED, "producer_key")
    if type(test_only) is not bool:
        raise EmpiricalCandidateRefusal(REFUSAL_MALFORMED, "test_only")
    for label, value in (("commit", commit), ("tree", tree)):
        if not (isinstance(value, str) and COMMIT.fullmatch(value)):
            raise EmpiricalCandidateRefusal(REFUSAL_MALFORMED, label)
    try:
        require_uuid4(deployment_id, REFUSAL_MALFORMED)
        require_ascii(owner_id, max_length=128, refusal_code=REFUSAL_MALFORMED)
        require_ascii(reviewer_id, max_length=128, refusal_code=REFUSAL_MALFORMED)
    except StrictJsonRefusal:
        raise EmpiricalCandidateRefusal(REFUSAL_MALFORMED, "boundary") from None
    if owner_id == reviewer_id:
        raise EmpiricalCandidateRefusal(REFUSAL_POLICY_CONFLICT, "reviewer_is_owner")
    if anchor_commitment_sha256 is not None:
        # F03: the commitment is only meaningful for operational authority, and a
        # test-only boundary carrying one would be a fabricated claim of independence.
        if test_only:
            raise EmpiricalCandidateRefusal(REFUSAL_ANCHOR_UNTRUSTED,
                                            "commitment_on_test_boundary")
        if not (isinstance(anchor_commitment_sha256, str)
                and HEX.fullmatch(anchor_commitment_sha256)):
            raise EmpiricalCandidateRefusal(REFUSAL_ANCHOR_UNTRUSTED, "commitment")
    if not test_only and anchor_commitment_sha256 is None:
        # an operational boundary WITHOUT an independent commitment is exactly the
        # caller-created trust F03 prohibits: refuse it at construction.
        raise EmpiricalCandidateRefusal(REFUSAL_ANCHOR_UNTRUSTED,
                                        "operational_boundary_without_commitment")
    # R6/F02: an OPERATIONAL boundary must name its three approved role identities.
    # ``load_boundary_with_producer_key`` takes them from the verified authority, never
    # from an argument a caller could choose, so their absence here means the boundary was
    # built by something other than the loader. A TEST boundary may leave them empty: it
    # is not bound to an approved authority and must not pretend to name one.
    role_sids = {"custodian_sid": custodian_sid, "reviewer_sid": reviewer_sid,
                 "issuer_sid": issuer_sid}
    for field, value in role_sids.items():
        if type(value) is not str:
            raise EmpiricalCandidateRefusal(REFUSAL_MALFORMED, field)
        if not test_only and not value:
            raise EmpiricalCandidateRefusal(REFUSAL_ANCHOR_UNTRUSTED,
                                            f"{field}_absent")
    if not test_only and len(set(role_sids.values())) != len(role_sids):
        # two roles on one identity is the collapse the whole contract forbids
        raise EmpiricalCandidateRefusal(REFUSAL_POLICY_CONFLICT,
                                        "role_sids_collapsed")
    if test_only:
        target = dict(target_identity) if target_identity is not None else {}
        if target == dict(ORIGINAL_ARTIFACT):
            # A test boundary must NEVER be able to target the owner's artifact, even
            # if the caller passes the real identity. Refused before it exists.
            raise EmpiricalCandidateRefusal(REFUSAL_GENUINE_AUTHORITY_ABSENT,
                                           "test_boundary_on_original")
        verify_target_artifact(expected_identity=target, target_identity=target)
    else:
        # operational authority is hard-wired to the ratified original artifact
        target = dict(ORIGINAL_ARTIFACT)
    boundary = EmpiricalTrustBoundary(
        producer_hmac_key=bytes(producer_hmac_key),
        execution_authorization_public=execution_authorization_public,
        evidence_issuance_public=evidence_issuance_public,
        review_public=review_public, deployment_id=deployment_id,
        commit=commit, tree=tree, state_dir=Path(state_dir),
        test_only=test_only, owner_id=owner_id, reviewer_id=reviewer_id,
        target_identity=target, anchor_commitment_sha256=anchor_commitment_sha256,
        custodian_sid=custodian_sid, reviewer_sid=reviewer_sid,
        issuer_sid=issuer_sid)
    boundary.role_digests()             # separation is enforced, not documented
    return boundary


#: OPR-01/F01: there is **no** ``OPERATIONAL_BOUNDARY`` module global any more.
#:
#: Central rejected an installer that assigned one, and correctly: a module attribute is
#: a value any caller -- or any ``monkeypatch.setattr`` -- can write, so "the boundary is
#: installed" would have been a statement the process makes about itself. The installed
#: boundary now lives in ``empirical_authority``'s private ledger, which only
#: ``install_operational_boundary`` writes, and this module can only *read* it through
#: the loader below. Deleting the global is what makes the old route unexpressible
#: rather than merely discouraged.
INSTALLED_BOUNDARY_SOURCE = "empirical_authority.install_operational_boundary"


def operational_boundary() -> EmpiricalTrustBoundary:
    """The installed operational boundary, or a refusal. F01/F02's absolute gate.

    The reader refuses in three distinct cases, and each is a fact about verified
    material rather than about an argument:

    * nothing was installed -> ``genuine_authority_not_provisioned`` / ``absent``;
    * the installed object is not an ``EmpiricalTrustBoundary`` (a stand-in that returns
      a namespace from the loader) -> ``..._/anchor_untrusted``;
    * a test-only boundary reached the ledger -> ``..._/test_only``.
    """
    from term1_ai_worker import empirical_authority as authority_module

    try:
        boundary = authority_module.installed_operational_boundary()
    except authority_module.OperationalAuthorityRefusal as refusal:
        raise EmpiricalCandidateRefusal(REFUSAL_GENUINE_AUTHORITY_ABSENT,
                                        refusal.code) from None
    if not isinstance(boundary, EmpiricalTrustBoundary):
        raise EmpiricalCandidateRefusal(REFUSAL_ANCHOR_UNTRUSTED, "boundary_type")
    if boundary.test_only:
        # a test-only boundary is a test fixture; it is not operational authority
        raise EmpiricalCandidateRefusal(REFUSAL_GENUINE_AUTHORITY_ABSENT, "test_only")
    if getattr(boundary, "anchor_commitment_sha256", None) is None:
        raise EmpiricalCandidateRefusal(REFUSAL_GENUINE_AUTHORITY_ABSENT,
                                        "anchor_commitment_absent")
    return boundary


def provision_genuine_authority(*_args: Any, **_kwargs: Any) -> None:  # pragma: no cover
    """Refuse. Genuine provisioning is an owner act, performed offline.

    Kept as an explicitly failing symbol rather than a missing one, so an attempt to
    provision from inside the candidate fails loudly instead of appearing to work.
    """
    raise EmpiricalCandidateRefusal(REFUSAL_GENUINE_AUTHORITY_ABSENT, "provisioning")


def register_genuine_authority(*_args: Any, **_kwargs: Any) -> None:  # pragma: no cover
    """Refuse, for the same reason. There is no registry to register into."""
    raise EmpiricalCandidateRefusal(REFUSAL_GENUINE_AUTHORITY_ABSENT, "registry")


def genuine_authorities_absent() -> dict[str, bool]:
    """Report whether NO operational authority is installed (F01).

    Reads the same gate the production entry reads, so a process cannot report
    "authority absent" while another code path sees an installed boundary.
    """
    from term1_ai_worker import empirical_authority as authority_module

    return {"operational_boundary":
            not authority_module.installed_operational_report()["installed"]}


def engineering_harness_active() -> bool:
    """Whether a TEST-ONLY boundary may drive the *custodian* entry.

    Only the engineering harness sets this. The production entry point never asks, so
    a test boundary cannot authorize the original artifact no matter what the
    environment says.
    """
    return os.environ.get("CARDIOASSIST_A2_ENGINEERING_HARNESS") == "1"


# --------------------------------------------------------------------------- #
# D5 — the signed execution authorization
# --------------------------------------------------------------------------- #

AUTHORIZATION_SCHEMA = "term1.a2.empirical-verification-authorization/v1"
AUTHORIZATION_DOMAIN = b"cardioassist.term1.a2.empirical-verification-authorization/v1\x00"
AUTHORIZATION_FIELDS: tuple[str, ...] = (
    "schema_version",
    "authorization_id",
    "route",
    "lane",
    "deployment_id",
    "owner_id",
    "reviewer_id",
    "issued_at_utc",
    "not_before_utc",
    "expires_at_utc",
    "high_water_seq",
    "policy_digest",
    "commit",
    "tree",
    "runtime_versions",
    "artifact_identity",
    "marker_sha256",
    "sibling_sha256s",
    "signature_b64",
)
AUTHORIZATION_ROUTE = "contemporary_empirical"
AUTHORIZATION_LANE = LANE_CONTEMPORARY_EMPIRICAL
MAX_AUTHORIZATION_BYTES = 65_536


def authorization_payload(grant: Mapping[str, Any]) -> bytes:
    """Canonical signed bytes: every field except the signature itself."""
    core = {key: grant[key] for key in AUTHORIZATION_FIELDS if key != "signature_b64"}
    core["artifact_identity"] = dict(core["artifact_identity"])
    core["sibling_sha256s"] = dict(core["sibling_sha256s"])
    core["runtime_versions"] = dict(core["runtime_versions"])
    return AUTHORIZATION_DOMAIN + canonical_json(core)


def require_grant_shape(grant: Any) -> dict:
    """Closed-field, type-checked view of an authorization. Shape only, no trust."""
    if not isinstance(grant, Mapping) or set(grant) != set(AUTHORIZATION_FIELDS):
        raise EmpiricalCandidateRefusal(REFUSAL_MALFORMED, "grant_fields")
    from term1_ai_worker.empirical_authorization import (
        IDENTITY_KEYS, SIBLINGS, VERSION_KEYS)
    malformed = REFUSAL_MALFORMED
    try:
        require_uuid4(grant["authorization_id"], malformed)
        require_uuid4(grant["deployment_id"], malformed)
        require_ascii(grant["owner_id"], max_length=128, refusal_code=malformed)
        require_ascii(grant["reviewer_id"], max_length=128, refusal_code=malformed)
        require_commit(grant["commit"], malformed)
        require_commit(grant["tree"], malformed)
        require_hex64(grant["marker_sha256"], malformed)
        require_hex64(grant["policy_digest"], malformed)
        require_rfc3339_utc(grant["issued_at_utc"], malformed)
        require_rfc3339_utc(grant["not_before_utc"], malformed)
        require_rfc3339_utc(grant["expires_at_utc"], malformed)
    except StrictJsonRefusal:
        raise EmpiricalCandidateRefusal(malformed, "grant_fields") from None
    if grant["schema_version"] != AUTHORIZATION_SCHEMA:
        raise EmpiricalCandidateRefusal(malformed, "grant_schema")
    if grant["route"] != AUTHORIZATION_ROUTE:
        raise EmpiricalCandidateRefusal(REFUSAL_WRONG_LANE, "grant_route")
    if grant["lane"] != AUTHORIZATION_LANE:
        raise EmpiricalCandidateRefusal(REFUSAL_LANE_NOT_AUTHORIZED, "grant_lane")
    if type(grant["high_water_seq"]) is not int or grant["high_water_seq"] <= 0:
        raise EmpiricalCandidateRefusal(malformed, "high_water_seq")
    identity = grant["artifact_identity"]
    if not isinstance(identity, Mapping) or set(identity) != set(IDENTITY_KEYS):
        raise EmpiricalCandidateRefusal(REFUSAL_IDENTITY_INCOMPLETE, "grant_identity")
    for key in IDENTITY_KEYS:
        if type(identity[key]) is not str or not identity[key]:
            raise EmpiricalCandidateRefusal(REFUSAL_IDENTITY_INCOMPLETE, key)
    siblings = grant["sibling_sha256s"]
    if not isinstance(siblings, Mapping) or set(siblings) != set(SIBLINGS):
        raise EmpiricalCandidateRefusal(malformed, "grant_siblings")
    for name in SIBLINGS:
        if not isinstance(siblings[name], str) or not HEX.fullmatch(siblings[name]):
            raise EmpiricalCandidateRefusal(malformed, "grant_siblings")
    runtime = grant["runtime_versions"]
    if not isinstance(runtime, Mapping) or set(runtime) != set(VERSION_KEYS):
        raise EmpiricalCandidateRefusal(malformed, "grant_runtime")
    for key in runtime:
        if not isinstance(runtime[key], str) or not VERSION.fullmatch(runtime[key]):
            raise EmpiricalCandidateRefusal(malformed, "grant_runtime")
    return dict(grant)


def verify_execution_authorization(*, grant: Any, boundary: EmpiricalTrustBoundary,
                                   policy: Mapping[str, Any], now_utc: str,
                                   measured_runtime_versions: Mapping[str, str],
                                   expected_identity: Mapping[str, Any],
                                   marker_sha256: str,
                                   sibling_sha256s: Mapping[str, str]) -> dict:
    """Verify a signed authorization against the boundary and the measured run (D5).

    Every binding is checked against an INDEPENDENTLY established value, never against
    the grant itself: the public anchor comes from the boundary object, the policy
    digest from the validated policy, the runtime from a measurement, the identity, the
    marker digest and the six sibling digests from the authenticated capture, and
    commit/tree/deployment from the boundary. Nothing here trusts a caller's
    ``verified`` flag, and the signature is checked LAST, over the exact bytes that
    were just cross-checked.
    """
    doc = require_grant_shape(grant)
    validated_policy = validate_policy(policy, now_utc=now_utc)
    if not hmac.compare_digest(doc["policy_digest"],
                               policy_digest_of(validated_policy)):
        raise EmpiricalCandidateRefusal(REFUSAL_POLICY_DIGEST)
    if (doc["commit"] != boundary.commit or doc["tree"] != boundary.tree
            or doc["deployment_id"] != boundary.deployment_id):
        raise EmpiricalCandidateRefusal(REFUSAL_AUTHORIZATION_BINDING, "code_identity")
    if (doc["owner_id"] != boundary.owner_id
            or doc["reviewer_id"] != boundary.reviewer_id):
        raise EmpiricalCandidateRefusal(REFUSAL_AUTHORIZATION_BINDING, "authority")
    if doc["reviewer_id"] == doc["owner_id"]:
        raise EmpiricalCandidateRefusal(REFUSAL_POLICY_CONFLICT, "reviewer_is_owner")
    # D1: bounded offline validity, and the interval itself is bounded
    not_before = _utc_seconds(doc["not_before_utc"])
    expires = _utc_seconds(doc["expires_at_utc"])
    if not not_before < expires or expires - not_before > MAX_VALIDITY_SECONDS:
        raise EmpiricalCandidateRefusal(REFUSAL_POLICY_INTERVAL, "grant_interval")
    now = _utc_seconds(_parse_utc(now_utc))
    if now < not_before or now < _utc_seconds(doc["issued_at_utc"]):
        raise EmpiricalCandidateRefusal(REFUSAL_AUTHORIZATION_EXPIRED, "not_yet")
    if now >= expires:
        raise EmpiricalCandidateRefusal(REFUSAL_AUTHORIZATION_EXPIRED, "expired")
    # D5: the artifact, its acceptance marker and all six siblings
    expected_core = identity_core(expected_identity)
    for key, value in expected_core.items():
        if doc["artifact_identity"].get(key) != value:
            raise EmpiricalCandidateRefusal(REFUSAL_AUTHORIZATION_BINDING, "identity")
    if not hmac.compare_digest(doc["marker_sha256"], marker_sha256):
        raise EmpiricalCandidateRefusal(REFUSAL_AUTHORIZATION_BINDING, "marker")
    if dict(doc["sibling_sha256s"]) != dict(sibling_sha256s):
        raise EmpiricalCandidateRefusal(REFUSAL_AUTHORIZATION_BINDING, "siblings")
    # D8: the REQUIRED runtime qualification is bound into the signed grant and must
    # equal the pins exactly -- an authorization for a different runtime is forged or
    # stale and refuses. The MEASURED runtime is a separate fact: a mismatch does not
    # refuse, it downgrades, because the accepted worker contract already guarantees
    # that an off-pin run executes only as ``OFF_PIN_TECHNICAL_ONLY`` and can never be
    # issued as evidence (R02/R06). Refusing here instead would make the technical path
    # unreachable without adding any security, and would tempt a later "fix" to relax
    # the pin requirement itself.
    required = expected_runtime()
    if dict(doc["runtime_versions"]) != required:
        raise EmpiricalCandidateRefusal(REFUSAL_RUNTIME_NOT_PINNED, "grant")
    measured_matches = (None if measured_runtime_versions is None
                        else dict(measured_runtime_versions) == required)
    # the SIGNATURE, against the boundary's public anchor. A missing or unusable
    # signature is a SIGNATURE refusal, not a shape refusal, so an operator can tell
    # "this grant was not signed" from "this grant is malformed".
    public = _as_ed25519_public(boundary.execution_authorization_public)
    if type(doc["signature_b64"]) is not str or not doc["signature_b64"]:
        raise EmpiricalCandidateRefusal(REFUSAL_SIGNATURE_INVALID, "absent")
    try:
        public.verify(_b64decode(doc["signature_b64"]), authorization_payload(doc))
    except EmpiricalCandidateRefusal:
        raise EmpiricalCandidateRefusal(REFUSAL_SIGNATURE_INVALID, "encoding") from None
    except Exception:
        raise EmpiricalCandidateRefusal(REFUSAL_SIGNATURE_INVALID) from None
    return {"verified": True, "authorization_id": doc["authorization_id"],
            "high_water_seq": doc["high_water_seq"], "route": doc["route"],
            "lane": doc["lane"], "policy_digest": doc["policy_digest"],
            "anchor_digest": public_key_digest(public),
            "test_only_boundary": boundary.test_only, "grant": doc,
            "required_runtime_pins": required,
            "measured_runtime_matches_pins": measured_matches}


def sign_execution_authorization(grant: Mapping[str, Any], *,
                                 private_key: Any) -> dict:
    """Sign a grant with the execution-authorization **private** key.

    Used by the offline provisioning tooling and by tests with TEST keys. This module
    holds no private key; producing a signature is the authority holder's act.
    """
    doc = {key: grant[key] for key in AUTHORIZATION_FIELDS if key != "signature_b64"}
    require_grant_shape({**doc, "signature_b64": ""})
    signed = dict(doc)
    signed["signature_b64"] = _b64encode(private_key.sign(authorization_payload(doc)))
    return signed


# --------------------------------------------------------------------------- #
# D2/D4 — protected local consumption, high-water and revocation
# --------------------------------------------------------------------------- #

class ConsumptionStateRefusal(EmpiricalCandidateRefusal):
    """A refusal from the local consumption/revocation state."""


@dataclass(slots=True)
class LocalConsumptionState:
    """Atomic reserve / complete / burn / revoke, with declared limitations.

    Reuses the ACCEPTED ``a2_seam_trust.ConsumptionState`` for the on-disk format,
    the exclusive lock and the atomicity, rather than introducing a second state
    machine; this wrapper adds the empirical refusal vocabulary and the D10 binding.

    Limitations, stated and not overclaimed:
    * ``NOT_PROOF_AGAINST_FULL_SYSTEM_RESTORE`` — a restored snapshot resurrects a
      consumed id, because there is no external witness (D2);
    * ``REMOTE_REVOCATION_UNKNOWN_UNTIL_MATERIALIZED_LOCALLY`` — a revocation applied
      elsewhere is unknown here until it is written to this file (D4).
    """

    state_dir: Path
    _state: Any = field(default=None, repr=False)

    def __post_init__(self) -> None:
        from term1_ai_worker import a2_seam_trust as trust
        if self._state is None:
            self._state = trust.ConsumptionState(Path(self.state_dir))

    # -- reads ----------------------------------------------------------- #
    def high_water(self) -> int:
        return int(self._state.high_water())

    def reserved(self) -> tuple[str, ...]:
        return tuple(self._state.reserved())

    def consumed(self) -> tuple[str, ...]:
        return tuple(self._state.consumed())

    def revoked(self) -> tuple[str, ...]:
        return tuple(self._state.revoked())

    # -- writes ---------------------------------------------------------- #
    def reserve(self, *, authorization_id: str, high_water_seq: int,
                now_utc: str | None = None) -> dict:
        """Durably RESERVE before deserialization (D2). Consumed on FIRST use.

        The high-water comparison is delegated to the accepted state machine, which
        performs it inside the exclusive lock; the pre-check here only produces the
        route's own refusal code before any file is touched.
        """
        # Order matters for the reported reason: an ALREADY-USED authorization is a
        # replay, not a high-water regression, and the two refusals must be
        # distinguishable to an operator. The authoritative comparison still happens
        # inside the accepted state machine's exclusive lock.
        if authorization_id in self.consumed() or authorization_id in self.reserved():
            raise EmpiricalCandidateRefusal(REFUSAL_AUTHORIZATION_REPLAY)
        if authorization_id in self.revoked():
            raise EmpiricalCandidateRefusal(REFUSAL_AUTHORIZATION_REVOKED)
        if self.high_water() and high_water_seq <= self.high_water():
            raise EmpiricalCandidateRefusal(REFUSAL_HIGH_WATER, str(self.high_water()))
        try:
            return self._state.reserve(authorization_id=authorization_id,
                                       high_water_seq=high_water_seq,
                                       now_utc=now_utc)
        except Exception as error:
            self._translate(error, "reserve")

    def complete(self, *, authorization_id: str, high_water_seq: int,
                 executed: bool) -> None:
        """ONE completion point: success commits, any failure BURNS the reservation."""
        try:
            self._state.complete(authorization_id=authorization_id,
                                 high_water_seq=high_water_seq, executed=executed)
        except Exception as error:
            self._translate(error, "complete")

    def revoke(self, authorization_id: str) -> None:
        self._state.revoke(authorization_id)

    def assert_not_revoked(self, *, authorization_id: str) -> None:
        """D4: re-read revocation from disk. Called before execution AND issuance."""
        try:
            self._state.assert_not_revoked(authorization_id=authorization_id)
        except Exception as error:
            self._translate(error, "revocation")

    def assert_live(self, *, authorization_id: str) -> None:
        """D2/D4: `reserve` is the consumption point; this is the pre-execution read."""
        try:
            self._state.assert_live(authorization_id=authorization_id)
        except Exception as error:
            self._translate(error, "liveness")

    @staticmethod
    def _translate(error: Exception, where: str) -> None:
        code = str(getattr(error, "code", "") or error) or where
        if code == "authorization_already_consumed":
            raise EmpiricalCandidateRefusal(REFUSAL_AUTHORIZATION_REPLAY) from None
        if code == "authorization_revoked":
            raise EmpiricalCandidateRefusal(REFUSAL_AUTHORIZATION_REVOKED) from None
        if "regressed" in code:
            raise EmpiricalCandidateRefusal(REFUSAL_HIGH_WATER) from None
        raise EmpiricalCandidateRefusal(REFUSAL_MALFORMED, where) from None

    # -- reservation artefacts the worker re-checks ---------------------- #
    def proof(self, *, authorization_id: str, high_water_seq: int) -> dict:
        """The keyed reservation receipt (T03). Only this holder can mint it."""
        try:
            return self._state.reservation_proof(
                authorization_id=authorization_id, high_water_seq=high_water_seq)
        except Exception as error:
            self._translate(error, "reservation_proof")

    def binding(self, *, proof: Mapping[str, Any], authorization_id: str,
                high_water_seq: int) -> dict:
        """The custodian's commitment to the EXACT reservation it validated (T03).

        The worker re-derives every field from the receipt it receives, so a swapped or
        replayed receipt cannot pass as this one.
        """
        material = proof.get("reservation") or {}
        import json as _json
        return {
            "authorization_id": authorization_id,
            "high_water_seq": high_water_seq,
            "receipt_mac_sha256": hashlib.sha256(
                str(proof.get("mac", "")).encode("ascii")).hexdigest(),
            "receipt_key_id": proof.get("receipt_key_id"),
            "reservation_sha256": hashlib.sha256(
                _json.dumps(material, sort_keys=True,
                            separators=(",", ":")).encode("utf-8")).hexdigest(),
            "custodian_verified_mac": True,
            "custodian_verified_live": True,
            "state_version": material.get("state_version"),
        }

    def limitations(self) -> dict[str, str]:
        return {"rollback": ROLLBACK_LIMITATION,
                "revocation": REVOCATION_LIMITATION}


# --------------------------------------------------------------------------- #
# D10 — authenticated lane derivation from a SIGNED registry entry
# --------------------------------------------------------------------------- #

REGISTRY_SCHEMA = "term1.a2.empirical-eligibility-registry/v1"
REGISTRY_DOMAIN = b"cardioassist.term1.a2.empirical-eligibility-registry/v1\x00"
REGISTRY_FIELDS: tuple[str, ...] = (
    "schema_version",
    "registry_id",
    "artifact_identity",
    "artifact_origin",
    "authorized_lane",
    "policy_digest",
    "deployment_id",
    "commit",
    "tree",
    "bundle_dir_name",
    "manifest_sha256",
    "source_sha256",
    "panel_contract_sha256",
    "signature_b64",
)
ARTIFACT_ORIGIN_HISTORICAL = "HISTORICAL_ORIGIN"
ARTIFACT_ORIGIN_SYNTHETIC = "SYNTHETIC_ORIGIN"
ARTIFACT_ORIGINS = (ARTIFACT_ORIGIN_HISTORICAL, ARTIFACT_ORIGIN_SYNTHETIC)
MAX_REGISTRY_BYTES = 32_768


def registry_payload(entry: Mapping[str, Any]) -> bytes:
    core = {key: entry[key] for key in REGISTRY_FIELDS if key != "signature_b64"}
    core["artifact_identity"] = dict(core["artifact_identity"])
    return REGISTRY_DOMAIN + canonical_json(core)


def sign_registry_entry(entry: Mapping[str, Any], *, private_key: Any) -> dict:
    """Sign an eligibility entry with the REVIEW role key (offline act)."""
    core = {key: entry[key] for key in REGISTRY_FIELDS if key != "signature_b64"}
    if set(core) != set(REGISTRY_FIELDS) - {"signature_b64"}:
        raise EmpiricalCandidateRefusal(REFUSAL_REGISTRY_UNTRUSTED, "fields")
    signed = dict(core)
    signed["signature_b64"] = _b64encode(private_key.sign(registry_payload(core)))
    return signed


def verify_registry_entry(*, entry: Any, boundary: EmpiricalTrustBoundary,
                          policy: Mapping[str, Any], now_utc: str,
                          measured_runtime_versions: Mapping[str, str]) -> dict:
    """Authenticate a signed eligibility entry and bind it to this exact run (D10).

    The entry is signed by the REVIEW role — an independent authority, not the owner
    and not the executing custodian. It must carry the exact artifact identity, the
    policy digest, the deployment/code identity and the empirical lane, and its
    signature must verify against the boundary's review anchor, which is provisioned
    independently of the *execution* authorization anchor. An entry carried in the
    spec, or signed by the wrong role, or naming a different artifact or policy,
    refuses here.
    """
    malformed = REFUSAL_MALFORMED
    if not isinstance(entry, Mapping) or set(entry) != set(REGISTRY_FIELDS):
        raise EmpiricalCandidateRefusal(REFUSAL_REGISTRY_UNTRUSTED, "fields")
    if entry["schema_version"] != REGISTRY_SCHEMA:
        raise EmpiricalCandidateRefusal(REFUSAL_REGISTRY_UNTRUSTED, "schema")
    from term1_ai_worker.empirical_authorization import IDENTITY_KEYS
    identity = entry["artifact_identity"]
    if not isinstance(identity, Mapping) or set(identity) != set(IDENTITY_KEYS):
        raise EmpiricalCandidateRefusal(REFUSAL_REGISTRY_UNTRUSTED, "identity")
    verify_target_artifact(expected_identity=identity,
                           target_identity=boundary.target_identity)
    # D9: this artifact's ORIGIN is historical. That is a provenance fact, and it is
    # deliberately NOT the basis for execution eligibility — see the return value.
    if entry["artifact_origin"] != ARTIFACT_ORIGIN_HISTORICAL:
        raise EmpiricalCandidateRefusal(REFUSAL_REGISTRY_UNTRUSTED, "origin")
    if entry["authorized_lane"] != LANE_CONTEMPORARY_EMPIRICAL:
        raise EmpiricalCandidateRefusal(REFUSAL_LANE_NOT_AUTHORIZED)
    validated_policy = validate_policy(policy, now_utc=now_utc)
    if not hmac.compare_digest(entry["policy_digest"],
                               policy_digest_of(validated_policy)):
        raise EmpiricalCandidateRefusal(REFUSAL_POLICY_DIGEST, "registry")
    if (entry["deployment_id"] != boundary.deployment_id
            or entry["commit"] != boundary.commit
            or entry["tree"] != boundary.tree):
        raise EmpiricalCandidateRefusal(REFUSAL_AUTHORIZATION_BINDING, "registry")
    if (entry["bundle_dir_name"] != identity["bundle_dir_name"]
            or entry["manifest_sha256"] != identity["manifest_sha256"]
            or entry["source_sha256"] != identity["source_sha256"]
            or entry["panel_contract_sha256"] != identity["panel_contract_sha256"]):
        raise EmpiricalCandidateRefusal(REFUSAL_REGISTRY_UNTRUSTED, "identity_binding")
    try:
        require_ascii(entry["registry_id"], max_length=128, refusal_code=malformed)
        require_uuid4(entry["deployment_id"], malformed)
        require_commit(entry["commit"], malformed)
        require_commit(entry["tree"], malformed)
        require_hex64(entry["policy_digest"], malformed)
        require_hex64(entry["manifest_sha256"], malformed)
        require_hex64(entry["source_sha256"], malformed)
        require_hex64(entry["panel_contract_sha256"], malformed)
    except StrictJsonRefusal:
        raise EmpiricalCandidateRefusal(REFUSAL_REGISTRY_UNTRUSTED, "shape") from None
    public = _as_ed25519_public(boundary.review_public, REFUSAL_REGISTRY_UNTRUSTED)
    if type(entry["signature_b64"]) is not str or not entry["signature_b64"]:
        # unsigned: the entry carries no attestation at all
        raise EmpiricalCandidateRefusal(REFUSAL_REGISTRY_UNTRUSTED, "unsigned")
    try:
        public.verify(_b64decode(entry["signature_b64"]), registry_payload(entry))
    except EmpiricalCandidateRefusal:
        raise EmpiricalCandidateRefusal(REFUSAL_REGISTRY_UNTRUSTED,
                                        "signature_encoding") from None
    except Exception:
        raise EmpiricalCandidateRefusal(REFUSAL_REGISTRY_UNTRUSTED, "signature") from None
    return {
        # D9/D10: eligibility to RUN empirically, derived from authenticated material.
        # The artifact ORIGIN stays historical — origin and execution basis are two
        # different facts and neither is inferred from the other.
        "lane": LANE_CONTEMPORARY_EMPIRICAL,
        "artifact_origin": ARTIFACT_ORIGIN_HISTORICAL,
        "provenance": "HISTORICAL_ORIGIN",
        "derived_from": "SIGNED_REGISTRY_ENTRY_PLUS_SIGNED_AUTHORIZATION",
        "registry_id": entry["registry_id"],
        "policy_digest": entry["policy_digest"],
        "review_anchor_digest": public_key_digest(public),
        "lane_derived_from_authenticated_material": True,
        "provenance_relabelled": False,
    }


def derive_executable_lane(*, authenticated_identity: Any, registry_entry: Any,
                           boundary: EmpiricalTrustBoundary,
                           policy: Mapping[str, Any], now_utc: str,
                           measured_runtime_versions: Mapping[str, str],
                           caller_lane: str | None = None) -> dict:
    """D10: derive the executable lane from AUTHENTICATED material only.

    The lane is NOT taken from ``caller_lane``; it is derived from the authenticated
    artifact identity plus the signed registry entry plus the validated policy. A
    caller proposing a different lane is refused rather than overridden, so the
    decision can never be moved into the parent process by argument.
    """
    # artifact identity first: a foreign artifact learns nothing about authorization
    verify_target_artifact(expected_identity=authenticated_identity,
                           target_identity=boundary.target_identity)
    derived = verify_registry_entry(
        entry=registry_entry, boundary=boundary, policy=policy, now_utc=now_utc,
        measured_runtime_versions=measured_runtime_versions)
    if caller_lane is not None and caller_lane != derived["lane"]:
        raise EmpiricalCandidateRefusal(REFUSAL_WRONG_LANE, f"caller={caller_lane}")
    return derived


# --------------------------------------------------------------------------- #
# D6 — reference comparison
# --------------------------------------------------------------------------- #

def evaluate_reference(*, policy: Mapping[str, Any],
                       comparison: Mapping[str, Any] | None) -> dict:
    """Evaluate the reference disposition without fabricating anything (D6).

    ``NOT_AVAILABLE`` requires the record's reference digest to be null and refuses an
    unrequested "match" claim. ``AUTHENTICATED_MATCH`` requires the policy's expected
    digest AND a comparison that actually matched it. A ``NOT_AVAILABLE`` policy can
    never be talked into a match, and a required digest can never be dodged by
    declaring it unavailable — the disposition is fixed by the signed policy.
    """
    status = policy["reference_status"]
    expected = policy["reference_evidence_sha256"]
    if status == REFERENCE_NOT_AVAILABLE:
        if comparison is not None:
            # a comparison offered where none is required is a fabrication attempt
            raise EmpiricalCandidateRefusal(REFUSAL_REFERENCE, "unexpected_comparison")
        return {"reference_status": REFERENCE_NOT_AVAILABLE,
                "reference_evidence_sha256": None, "comparison_performed": False,
                "requirement_bypassed": False}
    if not isinstance(comparison, Mapping):
        raise EmpiricalCandidateRefusal(REFUSAL_REFERENCE, "comparison_absent")
    digest = comparison.get("reference_evidence_sha256")
    if not isinstance(digest, str) or not HEX.fullmatch(digest):
        raise EmpiricalCandidateRefusal(REFUSAL_REFERENCE, "digest_absent")
    if not hmac.compare_digest(digest, expected):
        raise EmpiricalCandidateRefusal(REFUSAL_REFERENCE, "digest_mismatch")
    if comparison.get("matched") is not True:
        raise EmpiricalCandidateRefusal(REFUSAL_REFERENCE, "not_matched")
    return {"reference_status": REFERENCE_AUTHENTICATED_MATCH,
            "reference_evidence_sha256": expected, "comparison_performed": True,
            "requirement_bypassed": False}


# --------------------------------------------------------------------------- #
# The custodian entry: authorize one exact verification attempt
# --------------------------------------------------------------------------- #

@dataclass(frozen=True, slots=True)
class EmpiricalExecutionTicket:
    """Evidence that the custodian may proceed. Only ``authorize`` mints one."""

    lane: str
    artifact_origin: str
    artifact_identity: Mapping[str, str]
    marker_sha256: str
    sibling_sha256s: Mapping[str, str]
    policy_digest: str
    authorization_id: str
    high_water_seq: int
    runtime: Mapping[str, str]
    registry_id: str
    test_boundary: bool
    runtime_pinned: bool
    #: R2/R04 — the custody the AUTHORIZATION was granted under (D8). It travels with the
    #: ticket so the spec, the worker report, the continuity snapshot and the execution
    #: declaration all describe the SAME custody instead of each re-deriving one from
    #: ``boundary.test_only``. Defaulted to the empty string so an older caller that does
    #: not carry it is not silently granted a custody class it never established.
    custody: str = ""


def authenticate_capture(*, captured: Any,
                         boundary: EmpiricalTrustBoundary) -> tuple[str, dict]:
    """Authenticate captured bytes with the ACCEPTED verifier; no re-implementation.

    Uses ``captured_bundle.verify_captured_bytes`` (producer HMAC, marker bindings,
    complete closed inventory, all six sibling digests, strict JSON) and the accepted
    quarantine fast path. Returns the marker digest and the six sibling digests, which
    the authorization is then checked against.
    """
    from term1_ai_worker import captured_bundle
    from term1_ai_worker.conditional_historical import Refusal, require_quarantine_free
    from term1_ai_worker.empirical_authorization import SIBLINGS

    try:
        require_quarantine_free(captured)
    except Refusal as refusal:
        raise EmpiricalCandidateRefusal(REFUSAL_MALFORMED, refusal.code) from None
    if type(captured) is not dict or set(captured) != captured_bundle.INVENTORY:
        raise EmpiricalCandidateRefusal(REFUSAL_MALFORMED, "capture_inventory")
    import json as _json
    try:
        manifest = _json.loads(captured[captured_bundle.MANIFEST].decode("utf-8"))
        marker_doc = _json.loads(captured[captured_bundle.MARKER].decode("utf-8"))
        declared = manifest["research_authorization"]["expected_source_sha256"]
        # the bundle name is a marker fact, exactly as ``verify_captured_bytes`` reads it
        declared_bundle = marker_doc["bundle_dir_name"]
    except Exception:
        raise EmpiricalCandidateRefusal(REFUSAL_MALFORMED, "manifest") from None
    target = dict(boundary.target_identity)
    if declared != target["source_sha256"]:
        # cheap and decisive: the *bytes* say which artifact this is
        raise EmpiricalCandidateRefusal(REFUSAL_ARTIFACT_FOREIGN, "source")
    if declared_bundle != target["bundle_dir_name"]:
        raise EmpiricalCandidateRefusal(REFUSAL_ARTIFACT_FOREIGN, "bundle")
    try:
        captured_bundle.verify_captured_bytes(
            captured, bundle_name=declared_bundle,
            expected_manifest_sha256=target["manifest_sha256"],
            expected_source_sha256=declared,
            signing_key=boundary.producer_hmac_key)
    except Exception:
        raise EmpiricalCandidateRefusal(REFUSAL_CAPTURE_UNAUTHENTICATED,
                                        "producer_hmac") from None
    marker = hashlib.sha256(captured[captured_bundle.MARKER]).hexdigest()
    siblings = {name: hashlib.sha256(captured[name]).hexdigest()
                for name in SIBLINGS}
    return marker, siblings


def authorize_empirical_execution(*, expected_identity: Any, captured: Any,
                                  grant: Any, registry_entry: Any, policy: Any,
                                  now_utc: str,
                                  boundary: EmpiricalTrustBoundary | None = None,
                                  measured_runtime_versions: Mapping[str, str] | None = None,
                                  custody: str = "") -> EmpiricalExecutionTicket:
    """The single custodian decision point before any byte is staged (F04, D5, D10).

    Accepts a caller-supplied ``boundary`` ONLY so the engineering harness can exercise
    this real code path with fabricated anchors, and only if it is **test-only**
    (OPR-01/F04). When ``boundary`` is omitted the INSTALLED operational boundary is
    used, and if none was installed the production entry refuses here with
    ``genuine_authority_not_provisioned`` — it never reaches the artifact, never stages
    a byte and never deserializes. A caller-supplied non-test boundary is refused by
    name: presenting an object is not establishing authority.

    Order is deliberate: artifact → boundary → policy → runtime → custody → capture →
    authorization → registry. A foreign artifact therefore learns nothing about
    authority, and an off-pin or non-native run learns nothing about the artifact.
    """
    # 1. the boundary (OPR-01/F04). Two cases, and no third:
    #
    #    (a) ``boundary is None`` -> the INSTALLED operational boundary. This is the
    #        production path, and it refuses before touching the artifact if nothing
    #        was installed.
    #    (b) a TEST-ONLY boundary, supplied by the engineering harness. A caller may
    #        hand this function a fixture; it may not hand it authority. V13 accepted
    #        any ``EmpiricalTrustBoundary`` here, so ``isinstance`` plus
    #        ``test_only=False`` was all that stood between a caller and operational
    #        authorization -- the caller asserted its own trust and the check agreed.
    #
    #    A non-test-only boundary passed by a caller is now refused BY NAME, whatever it
    #    looks like. The existence of a function here that accepts an object is not
    #    evidence that the object was verified, so the only operational boundary this
    #    function will use is the one the ledger returns.
    if boundary is None:
        boundary = operational_boundary()
    elif not isinstance(boundary, EmpiricalTrustBoundary):
        raise EmpiricalCandidateRefusal(REFUSAL_ANCHOR_UNTRUSTED, "boundary_type")
    elif not boundary.test_only:
        raise EmpiricalCandidateRefusal(REFUSAL_ANCHOR_UNTRUSTED,
                                        "caller_supplied_operational_boundary")
    elif not engineering_harness_active():
        raise EmpiricalCandidateRefusal(REFUSAL_GENUINE_AUTHORITY_ABSENT,
                                        "test_boundary")
    if not boundary.test_only:
        # ... and the object returned by the ledger is re-checked here, so a regression
        # in ``operational_boundary`` cannot quietly widen this gate
        if boundary is not operational_boundary():
            raise EmpiricalCandidateRefusal(REFUSAL_ANCHOR_UNTRUSTED,
                                            "unverified_boundary_substitution")
        if getattr(boundary, "anchor_commitment_sha256", None) is None:
            raise EmpiricalCandidateRefusal(REFUSAL_ANCHOR_UNTRUSTED,
                                            "anchor_commitment_absent")
    # 2. the artifact, against the boundary's TARGET (never against the caller's claim)
    verify_target_artifact(expected_identity=expected_identity,
                           target_identity=boundary.target_identity)
    # 3. the ratified policy, authenticated against the boundary's review anchor
    validated_policy = validate_policy(policy, now_utc=now_utc,
                                       anchor=boundary.review_public)
    # 4. the measured runtime (D8). Off-pin does not refuse; it downgrades the run to
    # technical-only, which the worker independently re-measures and which the evidence
    # layer refuses to issue.
    runtime = dict(measured_runtime_versions or {})
    pinned = runtime == expected_runtime()
    # 5. custody (D8): genuine evidence only from native custody
    if not boundary.test_only and custody != CUSTODY_NATIVE:
        raise EmpiricalCandidateRefusal(REFUSAL_CUSTODY_NOT_NATIVE, custody or "absent")
    # 6. the exact captured bytes: identity + marker + six siblings, producer HMAC
    marker_sha256, siblings = authenticate_capture(captured=captured,
                                                   boundary=boundary)
    # 7. the signed authorization, bound to all of the above
    verified = verify_execution_authorization(
        grant=grant, boundary=boundary, policy=validated_policy, now_utc=now_utc,
        measured_runtime_versions=runtime, expected_identity=expected_identity,
        marker_sha256=marker_sha256, sibling_sha256s=siblings)
    # 8. D10: authenticated lane derivation from the signed registry entry
    derived = derive_executable_lane(
        authenticated_identity=expected_identity, registry_entry=registry_entry,
        boundary=boundary, policy=validated_policy, now_utc=now_utc,
        measured_runtime_versions=runtime)
    return EmpiricalExecutionTicket(
        lane=derived["lane"], artifact_origin=derived["artifact_origin"],
        artifact_identity=identity_core(expected_identity), marker_sha256=marker_sha256,
        sibling_sha256s=dict(siblings), policy_digest=verified["policy_digest"],
        authorization_id=verified["authorization_id"],
        high_water_seq=verified["high_water_seq"], runtime=runtime,
        registry_id=derived["registry_id"], test_boundary=boundary.test_only,
        runtime_pinned=pinned, custody=str(custody or ""))


# --------------------------------------------------------------------------- #
# The worker entry: re-verify independently, then derive, then allow construction
# --------------------------------------------------------------------------- #

#: Document keys the custodian may place in the worker's ``trust_anchors``. These are
#: PUBLIC material and signed documents only — no private key, no capability.
ANCHOR_PUBLIC_KEYS: tuple[str, ...] = (
    "execution_authorization_public", "evidence_issuance_public", "review_public",
    "deployment_id", "commit", "tree", "owner_id", "reviewer_id",
    # R6/F02: the APPROVED role identities, part of the closed anchor set the worker
    # reconstructs. ``worker_anchors_from_mapping`` requires them and refuses an absent
    # one by name; nothing here is a capability.
    "custodian_sid", "reviewer_sid", "issuer_sid",
    "test_only", "target_identity",
)
ANCHOR_DOCUMENT_KEYS: tuple[str, ...] = (
    "empirical_policy", "empirical_authorization", "empirical_registry",
)


@dataclass(frozen=True, slots=True)
class WorkerEmpiricalAnchors:
    """The worker's OWN view of the trust boundary: public material only (D3).

    A custodian's :class:`EmpiricalTrustBoundary` cannot cross a process boundary —
    it holds private material. The worker therefore rebuilds the public half from
    ``worker_anchors()`` and re-verifies every signature itself. Nothing here is a
    capability: possession of these bytes grants no permission without a valid
    signature over the exact documents and the exact measured run.
    """

    execution_authorization_public: Any
    evidence_issuance_public: Any
    review_public: Any
    deployment_id: str
    commit: str
    tree: str
    owner_id: str
    reviewer_id: str
    test_only: bool
    target_identity: Mapping[str, str]
    producer_hmac_key: bytes = b""      # never present in the worker
    #: R6/F02: the approved role identities the worker received, carried so the store it
    #: reconstructs is the same document the commitment digests.
    custodian_sid: str = ""
    reviewer_sid: str = ""
    issuer_sid: str = ""

    def role_digests(self) -> dict[str, str]:
        digests = {
            ROLE_EXECUTION_AUTHORIZATION: public_key_digest(
                self.execution_authorization_public),
            ROLE_EVIDENCE_ISSUANCE: public_key_digest(self.evidence_issuance_public),
            ROLE_REVIEW: public_key_digest(self.review_public),
        }
        if len(set(digests.values())) != len(digests):
            raise EmpiricalCandidateRefusal(REFUSAL_ANCHOR_MISMATCH,
                                            "roles_not_separated")
        return digests


BOUNDARY_VIEWS = (EmpiricalTrustBoundary, WorkerEmpiricalAnchors)


def worker_anchors_from_mapping(anchors: Any) -> WorkerEmpiricalAnchors:
    """Reconstruct the public half of the boundary in the worker. Strict key set."""
    if not isinstance(anchors, Mapping):
        raise EmpiricalCandidateRefusal(REFUSAL_ANCHOR_UNTRUSTED, "anchors")
    missing = [key for key in (*ANCHOR_PUBLIC_KEYS, *ANCHOR_DOCUMENT_KEYS)
               if key not in anchors]
    if missing:
        # no partial trust: an absent anchor is a refusal, never a default
        raise EmpiricalCandidateRefusal(REFUSAL_ANCHOR_UNTRUSTED,
                                        ",".join(sorted(missing)))
    if type(anchors["test_only"]) is not bool:
        raise EmpiricalCandidateRefusal(REFUSAL_ANCHOR_UNTRUSTED, "test_only")
    # R6/F02: the role SIDs are validated HERE, before the store is reconstructed, so a
    # non-canonical value is refused by name rather than surfacing later as a digest
    # mismatch that names nothing. An operational leg requires all three; a test leg may
    # carry none (a fabricated boundary is not bound to an approved authority).
    for field in ("custodian_sid", "reviewer_sid", "issuer_sid"):
        value = anchors[field]
        if type(value) is not str:
            raise EmpiricalCandidateRefusal(REFUSAL_ANCHOR_UNTRUSTED, field)
        if not anchors["test_only"]:
            if not value:
                raise EmpiricalCandidateRefusal(REFUSAL_ANCHOR_UNTRUSTED,
                                                f"{field}_absent")
            from term1_ai_worker import empirical_authority as _authority
            try:
                _authority.require_canonical_sid(
                    value, code="operational_role_sids_invalid", field=field)
            except Exception:                        # noqa: BLE001 - normalized
                raise EmpiricalCandidateRefusal(REFUSAL_ANCHOR_UNTRUSTED,
                                                field) from None
    for label in ("commit", "tree"):
        if not isinstance(anchors[label], str) or not COMMIT.fullmatch(anchors[label]):
            raise EmpiricalCandidateRefusal(REFUSAL_ANCHOR_UNTRUSTED, label)
    try:
        require_uuid4(anchors["deployment_id"], REFUSAL_ANCHOR_UNTRUSTED)
        require_ascii(anchors["owner_id"], max_length=128,
                      refusal_code=REFUSAL_ANCHOR_UNTRUSTED)
        require_ascii(anchors["reviewer_id"], max_length=128,
                      refusal_code=REFUSAL_ANCHOR_UNTRUSTED)
    except StrictJsonRefusal:
        raise EmpiricalCandidateRefusal(REFUSAL_ANCHOR_UNTRUSTED, "shape") from None
    view = WorkerEmpiricalAnchors(
        execution_authorization_public=anchors["execution_authorization_public"],
        evidence_issuance_public=anchors["evidence_issuance_public"],
        review_public=anchors["review_public"],
        deployment_id=anchors["deployment_id"], commit=anchors["commit"],
        tree=anchors["tree"], owner_id=anchors["owner_id"],
        reviewer_id=anchors["reviewer_id"], test_only=anchors["test_only"],
        target_identity=dict(anchors["target_identity"]),
        custodian_sid=anchors["custodian_sid"], reviewer_sid=anchors["reviewer_sid"],
        issuer_sid=anchors["issuer_sid"])
    if type(view.test_only) is not bool:
        raise EmpiricalCandidateRefusal(REFUSAL_ANCHOR_UNTRUSTED, "test_only")
    if view.test_only and dict(view.target_identity) == dict(ORIGINAL_ARTIFACT):
        raise EmpiricalCandidateRefusal(REFUSAL_GENUINE_AUTHORITY_ABSENT,
                                        "test_boundary_on_original")
    view.role_digests()
    return view


def empirical_documents_present(anchors: Any) -> bool:
    """Whether a worker spec carries ANY empirical document. Presence is not trust."""
    if not isinstance(anchors, Mapping):
        return False
    return any(key in anchors for key in ANCHOR_DOCUMENT_KEYS)


def resolve_worker_lane(*, derived_lane: str, declared_lane: str,
                        anchors: Any) -> str:
    """D10: resolve the lane from the AUTHENTICATED bytes and the documents present.

    * bytes that say ``synthetic_only`` are the synthetic lane, regardless of argument;
    * non-synthetic bytes are the HISTORICAL lane unless the spec carries a complete
      empirical document set, in which case the empirical lane is *attempted* and
      :func:`empirical_worker_gate` must authenticate it or refuse.

    The provenance of the bytes is never changed here: a historical artifact resolved
    onto the empirical lane still reports ``HISTORICAL_ORIGIN``. This function only
    decides WHICH gate runs; it never admits anything.
    """
    if derived_lane == LANE_SYNTHETIC_FIXTURE:
        return LANE_SYNTHETIC_FIXTURE
    if empirical_documents_present(anchors):
        return LANE_CONTEMPORARY_EMPIRICAL
    return LANE_HISTORICAL


def empirical_worker_gate(*, brief: Any, identity: Mapping[str, Any],
                          siblings: Mapping[str, str], seal: str,
                          derived_lane: str,
                          already_resolved: bool = False) -> dict:
    """The restricted worker's whole empirical admission step (F02/F04, D3, D10).

    Runs INSIDE the worker, after the staged source authenticated and the identity, the
    marker digest and the six sibling digests were re-derived from those bytes, and
    BEFORE anything is constructed or deserialized.

    The worker takes nothing on trust from the custodian: it rebuilds the public
    anchors, re-verifies the policy attestation, the authorization signature and the
    review-role registry signature, and re-checks every binding against its OWN
    measurements. A patched parent cannot get this process to load, because the parent
    cannot forge signatures it does not hold.

    Returns ``{"token": VerifiedExecution, "gate": {...}, "lane": ...}``. The token is
    the ACCEPTED single-use token type, bound to the same seal as the synthetic lane,
    so there is exactly one execution path.
    """
    from term1_ai_worker.a2_seam_worker import (
        REFUSAL_HISTORICAL, VerifiedExecution, WorkerRefusal)

    anchors = brief.trust_anchors
    if not already_resolved and derived_lane != LANE_CONTEMPORARY_EMPIRICAL:
        # The BYTES alone can only say "non-synthetic", which is the historical lane;
        # the historical lane refuses unconditionally. Reaching the empirical lane
        # requires the caller to have resolved it through ``resolve_worker_lane`` (D10)
        # AND this gate to authenticate everything below -- which it always does.
        raise WorkerRefusal(REFUSAL_HISTORICAL)
    try:
        view = worker_anchors_from_mapping(anchors)
        if view.test_only and not engineering_harness_active():
            raise EmpiricalCandidateRefusal(REFUSAL_GENUINE_AUTHORITY_ABSENT,
                                            "test_boundary")
        validated_policy = validate_policy(anchors["empirical_policy"],
                                          now_utc=brief.now_utc,
                                          anchor=view.review_public)
        verified = verify_execution_authorization(
            grant=anchors["empirical_authorization"], boundary=view,
            policy=validated_policy, now_utc=brief.now_utc,
            measured_runtime_versions=measured_runtime_versions(brief),
            expected_identity=identity, marker_sha256=identity["marker_sha256"],
            sibling_sha256s=siblings)
        derived = derive_executable_lane(
            authenticated_identity=identity,
            registry_entry=anchors["empirical_registry"], boundary=view,
            policy=validated_policy, now_utc=brief.now_utc,
            measured_runtime_versions=measured_runtime_versions(brief),
            caller_lane=brief.lane)
    except EmpiricalCandidateRefusal as refusal:
        raise WorkerRefusal(refusal.code) from None
    grant = verified["grant"]
    token = VerifiedExecution(
        authorization_id=verified["authorization_id"],
        grant_digest=hashlib.sha256(authorization_payload(grant)).hexdigest(),
        high_water_seq=verified["high_water_seq"], route=verified["route"],
        lane=verified["lane"], seal=seal, owner_id=grant["owner_id"],
        reviewer_id=grant["reviewer_id"], key_id=verified["anchor_digest"])
    return {"token": token, "lane": derived["lane"], "derived": derived,
            "verified": verified,
            "gate": {"gate": "empirical_worker_gate", "admitted": True,
                     "lane": derived["lane"],
                     "artifact_origin": derived["artifact_origin"],
                     "provenance": derived["provenance"],
                     "policy_digest": derived["policy_digest"],
                     "registry_id": derived["registry_id"],
                     "lane_derived_from_authenticated_material": True,
                     "test_boundary": view.test_only}}


#: The worker's measured runtime, taken from the SAME pins the runner enforces. The
#: worker measures it itself (``a2_seam_worker.measure_runtime``) in the accepted path;
#: here it is re-read from the environment measurement so both agree by construction.
def measured_runtime_versions(brief: Any) -> dict[str, str]:
    """Measure the runtime in this process. Off-pin is reported, not assumed."""
    from term1_ai_worker.a2_seam_worker import measure_runtime
    return dict(measure_runtime())


def measure_capture_digests(captured: Any) -> tuple[str, dict[str, str]]:
    """Marker digest + six sibling digests, measured from the captured bytes.

    Shared by the worker gate and the eligibility gate so both compare the authorization
    against a MEASUREMENT of the same bytes rather than against each other.
    """
    import hashlib as _hashlib
    from term1_ai_worker.empirical_authorization import SIBLINGS
    if type(captured) is not dict or not captured:
        raise EmpiricalCandidateRefusal(REFUSAL_MALFORMED, "capture")
    from term1_ai_worker.captured_bundle import MARKER
    if MARKER not in captured or any(name not in captured for name in SIBLINGS):
        raise EmpiricalCandidateRefusal(REFUSAL_MALFORMED, "capture_inventory")
    marker = _hashlib.sha256(captured[MARKER]).hexdigest()
    siblings = {name: _hashlib.sha256(captured[name]).hexdigest()
                for name in SIBLINGS}
    return marker, siblings


def assert_fabricated_material_cannot_authorize(*, route: str,
                                                authorization_verified: bool,
                                                provenance: Any) -> None:
    """Negative control: fabricated material is refused, whatever the caller claims.

    Named so the property is testable in one line. The caller's
    ``authorization_verified=True`` and a ``provenance`` object are both deliberately
    ignored as authority: authority comes from an INSTALLED operational boundary, and
    the installation can only be produced by verifying protected files.
    """
    del route, authorization_verified, provenance        # never authority
    operational_boundary()        # refuses unless a verified install happened
    raise EmpiricalCandidateRefusal(REFUSAL_GENUINE_AUTHORITY_ABSENT, "unreachable")

def empirical_lane_gate(*, lane: str, policy: Any, boundary: Any, grant: Any,
                        registry_entry: Any, now_utc: str,
                        measured_runtime_versions: Mapping[str, str],
                        authenticated_identity: Any, captured: Any = None,
                        marker_sha256: str | None = None,
                        sibling_sha256s: Mapping[str, str] | None = None,
                        caller_lane: str | None = None) -> dict:
    """The restricted worker's own gate (F02, D3, D10).

    Runs INSIDE the worker, after the staged source authenticated and the identity,
    marker digest and six sibling digests were re-derived from those bytes, and BEFORE
    anything is constructed. The worker needs nothing from the custodian except public
    anchors and the documents: it verifies both signatures itself, so a compromised or
    patched custodian cannot grant itself permission.

    The marker digest and the six sibling digests are the worker's OWN measurements,
    taken from the verified staged bytes it was given (``captured``) — never values
    copied out of the grant. Supplying them explicitly is allowed only when the caller
    already measured them from those same bytes.
    """
    from term1_ai_worker.a2_seam_worker import (
        LANE_HISTORICAL as WORKER_LANE_HISTORICAL, REFUSAL_HISTORICAL, WorkerRefusal)

    if lane == WORKER_LANE_HISTORICAL:
        # unchanged: unconditional, before authorization and before interpretation
        raise WorkerRefusal(REFUSAL_HISTORICAL)
    if lane != LANE_CONTEMPORARY_EMPIRICAL:
        raise WorkerRefusal(REFUSAL_WRONG_LANE)
    if not isinstance(boundary, EmpiricalTrustBoundary):
        raise WorkerRefusal(REFUSAL_ANCHOR_UNTRUSTED)
    if boundary.test_only and not engineering_harness_active():
        raise WorkerRefusal(REFUSAL_GENUINE_AUTHORITY_ABSENT)
    if marker_sha256 is None or sibling_sha256s is None:
        # measured HERE, from the bytes, when the caller did not supply its own
        try:
            measured = measure_capture_digests(captured)
        except EmpiricalCandidateRefusal as refusal:
            raise WorkerRefusal(refusal.code) from None
        marker_sha256 = marker_sha256 if marker_sha256 is not None else measured[0]
        sibling_sha256s = (sibling_sha256s if sibling_sha256s is not None
                          else measured[1])
    validated_policy = validate_policy(policy, now_utc=now_utc,
                                       anchor=boundary.review_public)
    verify_execution_authorization(
        grant=grant, boundary=boundary, policy=validated_policy, now_utc=now_utc,
        measured_runtime_versions=measured_runtime_versions,
        expected_identity=authenticated_identity, marker_sha256=marker_sha256,
        sibling_sha256s=sibling_sha256s)
    derived = derive_executable_lane(
        authenticated_identity=authenticated_identity, registry_entry=registry_entry,
        boundary=boundary, policy=validated_policy, now_utc=now_utc,
        measured_runtime_versions=measured_runtime_versions,
        caller_lane=caller_lane)
    return {"lane": derived["lane"], "artifact_origin": derived["artifact_origin"],
            "provenance": derived["provenance"], "gate": "empirical_lane_gate",
            "admitted": True, "policy_digest": derived["policy_digest"],
            "registry_id": derived["registry_id"],
            "lane_derived_from_authenticated_material": True,
            "test_boundary": boundary.test_only}


# --------------------------------------------------------------------------- #
# Declared condition set (contract kept from V9, used by the runbook and runner)
# --------------------------------------------------------------------------- #

REQUIRED_EXECUTION_CONDITIONS: tuple[str, ...] = (
    "original_producer_hmac_authenticated",
    "acceptance_marker_verified",
    "quarantine_absent",
    "artifact_identity_exact",
    "six_sibling_digests_exact",
    "native_custody_continuous",
    "single_exact_byte_deserialization",
    "warnings_strict_scope",
    "pinned_runtime_measured",
    "fixed_fabricated_fixtures",
    "independent_raw_and_calibrated_numerics",
    "all_32_coalitions_evaluated",
    "lime_quality_and_withholding_policy",
    "repeatability_verified",
    "missingness_verified",
    "refusal_controls_measured",
    "cleanup_verified",
    "runtime_persistence_none",
    "independent_review_bound",
)
STRUCTURAL_CONDITIONS: tuple[str, ...] = ("runtime_persistence_none",)


def condition_report() -> dict:
    """The declared condition set. Every observation is ``None`` — none has occurred."""
    return {
        "candidate": CANDIDATE, "state": STATE,
        "lane": LANE_CONTEMPORARY_EMPIRICAL,
        "artifact": dict(ORIGINAL_ARTIFACT),
        "required": list(REQUIRED_EXECUTION_CONDITIONS),
        "structural": list(STRUCTURAL_CONDITIONS),
        "observations": {name: None for name in REQUIRED_EXECUTION_CONDITIONS},
        "policy_ratified": policy_ratified(),
        "genuine_authorities": genuine_authorities_absent(),
        "historical_admission": HISTORICAL_ADMISSION,
        "marker_provenance": MARKER_PROVENANCE,
        "historical_producer_versions": HISTORICAL_PRODUCER_VERSIONS,
        "historical_reproducibility": HISTORICAL_REPRODUCIBILITY,
        "clinical_validity": "NOT_ASSESSED",
        "operational_effect": OPERATIONAL_EFFECT,
        "limitations": {"rollback": ROLLBACK_LIMITATION,
                        "revocation": REVOCATION_LIMITATION},
    }
