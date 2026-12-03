"""FABRICATED EMPIRICAL FIXTURES — engineering verification material only.

Everything this module builds is **fabricated**:

* the bundle contents are synthetic records trained on synthetic data;
* the producer HMAC key is generated for the fixture;
* the three Ed25519 roles are generated per test session;
* the artifact identity is whatever the fabricated bundle actually is.

None of it is the owner's artifact, none of it is a genuine authority, and nothing it
produces can be issued as evidence. The single-purpose of the module is to let the
REAL empirical route — policy validation, role-separated anchors, signed
authorization, signed registry entry, exact-byte capture authentication, lane
derivation, worker gate, single deserialization, scientific battery — be executed
end-to-end off the original artifact.

Why a fabricated target at all
------------------------------
``empirical_candidate.ORIGINAL_ARTIFACT`` names the owner's bundle, so no fabricated
bundle can ever satisfy it. The harness therefore builds a **test-only boundary**
whose ``target_identity`` is the fabricated artifact. That boundary is refused the
moment it targets the original identity, and the production entry never consults a
test boundary, so the two can never be confused.
"""
from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

#: Fabricated deployment identity. A UUID4 by construction and by requirement.
FABRICATED_DEPLOYMENT_ID = "9b2f0f6c-1d4a-4a2e-9a1b-6c3d7e5f0a11"
FABRICATED_OWNER = "owner-fabricated-01"
FABRICATED_REVIEWER = "reviewer-fabricated-independent-01"

#: The exact six pins the empirical route requires (D8). Off-pin runs stay technical.
REQUIRED_PINS = {"python": "3.12.9", "numpy": "1.26.4", "scipy": "1.15.3",
                 "scikit_learn": "1.6.1", "joblib": "1.4.2",
                 "threadpoolctl": "3.6.0"}


@dataclass(frozen=True, slots=True)
class FabricatedRoute:
    """A complete fabricated empirical route, ready to be driven through the gates."""

    boundary: Any                      # empirical_candidate.EmpiricalTrustBoundary
    captured: Mapping[str, bytes]
    identity: Mapping[str, str]
    policy: Mapping[str, Any]
    authorization: Mapping[str, Any]
    registry: Mapping[str, Any]
    now_utc: str
    runtime: Mapping[str, str]
    keys: Mapping[str, Any]
    bundle_dir: Path

    @property
    def measured_runtime(self) -> dict[str, str]:
        """The runtime measured in THIS process, at call time."""
        return measure_runtime()

    @property
    def pins_match(self) -> bool:
        return self.measured_runtime == dict(REQUIRED_PINS)

    def worker_anchors(self, scratch_root: Path) -> dict:
        """What a worker brief would carry: public anchors plus signed documents."""
        anchors = dict(self.boundary.worker_anchors(scratch_root=scratch_root))
        anchors["empirical_policy"] = dict(self.policy)
        anchors["empirical_authorization"] = dict(self.authorization)
        anchors["empirical_registry"] = dict(self.registry)
        return anchors


def measure_runtime() -> dict[str, str]:
    """Measure the RUNNING interpreter's six versions.

    Distinct from :data:`REQUIRED_PINS`, which is the requirement. Every gate that says
    "the pins match" must be comparing this measurement, never the requirement against
    itself — otherwise an off-pin host would report ``PINS_MATCH``.
    """
    from importlib.metadata import version
    import platform
    return {
        "python": platform.python_version(),
        "numpy": version("numpy"),
        "scipy": version("scipy"),
        "scikit_learn": version("scikit-learn"),
        "joblib": version("joblib"),
        "threadpoolctl": version("threadpoolctl"),
    }


def _pins() -> dict[str, str]:
    """The pins the route requires, measured where possible.

    The *requirement* is the constant; the *measurement* must match it. On an off-pin
    interpreter this returns the constant anyway so a fabricated route can be built,
    and the run is then correctly labelled ``OFF_PIN_TECHNICAL_ONLY`` by the worker's
    own measurement — which is why no technical result is ever called native.
    """
    return dict(REQUIRED_PINS)


def build_fabricated_route(root: Path, *, now_utc: str = "2026-12-02T12:00:00Z",
                           lane: str = "contemporary_empirical",
                           reference: str = "NOT_AVAILABLE",
                           high_water_seq: int = 1,
                           commit: str | None = None,
                           tree: str | None = None,
                           deployment_id: str = FABRICATED_DEPLOYMENT_ID,
                           with_policy=True, with_authorization=True,
                           with_registry=True) -> FabricatedRoute:
    """Fabricate one complete empirical route over a fabricated accepted bundle.

    The bundle comes from the accepted fabricated harness, so its marker, producer
    HMAC and six siblings are internally consistent and ``verify_captured_bytes``
    accepts it for real. Every key is generated here and never leaves the test.
    """
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    from term1_ai_worker import a2_seam_worker as worker
    from term1_ai_worker import empirical_candidate as candidate
    from term1_ai_worker import synthetic_ipc_harness as harness

    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    package = harness.build_synthetic_accepted_package(root / "fixture")
    captured = harness.capture_artifact_inventory(package.bundle_dir)
    # The empirical lane is only reachable from NON-synthetic eligibility, so the
    # fabricated manifest declares it and is re-signed with the fixture's own producer
    # key. The BYTES stay fabricated synthetic records: this changes the declared
    # eligibility of a fixture, never the origin of a real artifact.
    captured = _as_non_synthetic(captured=captured, signing_key=package.signing_key)
    derived = worker.derive_identity_from_bytes(captured)
    identity = {**derived["identity"], "bundle_dir_name": package.bundle_dir.name}

    commit = commit or os.environ.get("CARDIOASSIST_A2_TEST_COMMIT") or ("a1" * 20)
    tree = tree or os.environ.get("CARDIOASSIST_A2_TEST_TREE") or ("b2" * 20)

    # four SEPARATE roles, each its own key material (D3)
    producer_hmac_key = bytes(package.signing_key)
    execution_key = Ed25519PrivateKey.generate()
    evidence_key = Ed25519PrivateKey.generate()
    review_key = Ed25519PrivateKey.generate()

    boundary = candidate.provision_boundary(
        producer_hmac_key=producer_hmac_key,
        execution_authorization_public=execution_key.public_key(),
        evidence_issuance_public=evidence_key.public_key(),
        review_public=review_key.public_key(),
        deployment_id=deployment_id, commit=commit, tree=tree,
        state_dir=root / "state", owner_id=FABRICATED_OWNER,
        reviewer_id=FABRICATED_REVIEWER, test_only=True,
        target_identity=identity)

    reference_digest = (hashlib.sha256(b"fabricated-reference-evidence").hexdigest()
                        if reference == "AUTHENTICATED_MATCH" else None)
    policy = candidate.sign_policy({
        "schema_version": candidate.POLICY_SCHEMA,
        "policy_id": "fabricated-empirical-policy-01",
        "not_before_utc": "2026-12-02T00:00:00Z",
        "expires_at_utc": "2026-12-02T23:59:59Z",
        "consumption_state_custodian": "owner-local-custodian-fabricated",
        "revocation_procedure": "local-revocation-list-v1",
        "owner_id": FABRICATED_OWNER,
        "reviewer_id": FABRICATED_REVIEWER,
        "review_anchor_sha256": candidate.public_key_digest(review_key.public_key()),
        "deployment_id": deployment_id,
        "reference_status": reference,
        "reference_evidence_sha256": reference_digest,
    }, private_key=review_key)

    marker_sha256, siblings = candidate.authenticate_capture(
        captured=captured, boundary=boundary)

    if with_authorization:
        authorization = candidate.sign_execution_authorization({
            "schema_version": candidate.AUTHORIZATION_SCHEMA,
            "authorization_id": "3f1c9d20-7b4e-4c8a-9d51-0e2a6b7c8d91",
            "route": candidate.AUTHORIZATION_ROUTE,
            "lane": lane,
            "deployment_id": deployment_id, "owner_id": FABRICATED_OWNER,
            "reviewer_id": FABRICATED_REVIEWER,
            "issued_at_utc": "2026-12-02T00:00:00Z",
            "not_before_utc": "2026-12-02T00:00:00Z",
            "expires_at_utc": "2026-12-02T23:59:59Z",
            "high_water_seq": high_water_seq,
            "policy_digest": candidate.policy_digest_of(policy),
            "commit": commit, "tree": tree,
            "runtime_versions": _pins(),
            "artifact_identity": candidate.identity_core(identity),
            "marker_sha256": marker_sha256,
            "sibling_sha256s": dict(siblings),
        }, private_key=execution_key)
    else:
        authorization = {}

    if with_registry:
        registry = candidate.sign_registry_entry({
            "schema_version": candidate.REGISTRY_SCHEMA,
            "registry_id": "fabricated-eligibility-entry-01",
            "artifact_identity": candidate.identity_core(identity),
            "artifact_origin": candidate.ARTIFACT_ORIGIN_HISTORICAL,
            "authorized_lane": candidate.LANE_CONTEMPORARY_EMPIRICAL,
            "policy_digest": candidate.policy_digest_of(policy),
            "deployment_id": deployment_id, "commit": commit, "tree": tree,
            "bundle_dir_name": identity["bundle_dir_name"],
            "manifest_sha256": identity["manifest_sha256"],
            "source_sha256": identity["source_sha256"],
            "panel_contract_sha256": identity["panel_contract_sha256"],
        }, private_key=review_key)
    else:
        registry = {}

    return FabricatedRoute(
        boundary=boundary, captured=captured, identity=identity, policy=policy,
        authorization=authorization, registry=registry, now_utc=now_utc,
        runtime=_pins(),
        keys={"execution": execution_key, "evidence": evidence_key,
              "review": review_key, "producer_hmac": producer_hmac_key},
        bundle_dir=package.bundle_dir)


def _as_non_synthetic(*, captured: Mapping[str, bytes],
                      signing_key: bytes) -> dict[str, bytes]:
    """Re-declare a fabricated manifest's eligibility and re-sign it.

    ``synthetic_only`` is the flag the worker's byte-derived lane rule reads. To reach
    the empirical lane the fixture must declare non-synthetic eligibility, and the
    manifest must stay internally consistent, so the producer HMAC is recomputed with
    the fixture's own key. This is a property of a FABRICATED fixture only.
    """
    from ai.packaging import _compute_manifest_attestation_hmac

    tampered = dict(captured)
    manifest = json.loads(captured["manifest.json"])
    manifest["eligibility"] = {**manifest.get("eligibility", {}),
                               "synthetic_only": False,
                               "execution_mode": "INTERNAL_EXPLORATORY_RESEARCH"}
    core = {key: value for key, value in manifest.items()
            if key != "local_producer_attestation"}
    key_id, mac = _compute_manifest_attestation_hmac(core, signing_key)
    manifest["local_producer_attestation"]["key_id"] = key_id
    manifest["local_producer_attestation"]["hmac_sha256"] = mac
    tampered["manifest.json"] = json.dumps(
        manifest, indent=2, sort_keys=True).encode() + b"\n"
    return tampered


def fabricated_identity(root: Path) -> dict[str, str]:
    """The fabricated artifact identity alone (for negative-control tests)."""
    return build_fabricated_route(root).identity
