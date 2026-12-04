"""D4-R1 — a FABRICATED real-shaped artifact for the real-artifact admission branch.

Why this exists
---------------
The owner's original Cleveland D-047 bundle is not accessible here, and the
real-provenance packaging gate (Gate PT, P-3) is closed, so an Arena-side test
cannot and must not claim to exercise the genuine artifact. What it CAN do —
and must do, per Central — is exercise the **admission branch structurally**: the
same code path, the same checks, the same refusal points, against an artifact
whose identity is deliberately NOT the approved one.

So this fixture builds a genuinely trained synthetic model package, then
*fabricates* the real-shaped manifest fields (``synthetic_only: false``,
``execution_mode: INTERNAL_EXPLORATORY_RESEARCH``, a D-047
``research_authorization`` block, a post-run acceptance marker) and re-signs it
with a **test-only** key.

Every test using this fixture is labelled ``FABRICATED-REAL-SHAPED`` and asserts
one of two things:

* the educational admission REFUSES it, because its identity is not the approved
  pin (:data:`term1_ai_worker.d4r1_educational_admission.APPROVED_EDUCATIONAL_ARTIFACT`);
* or, when a test deliberately overrides the pin to this fixture's identity, the
  branch performs its checks in the right ORDER (authorization -> verification ->
  authenticated bytes -> load) and refuses at the right point on tampering.

The fixture never claims to be the owner's artifact and never becomes one. The
genuine original-artifact execution stays PENDING_OWNER_LOCAL_RUN.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

#: This fixture's own, deliberately different identity. It must never equal the
#: approved Cleveland D-047 pins; a test asserts that.
FABRICATED_BUNDLE_NAME = "fabricated_real_shaped_d4r1_v1"
FABRICATED_SOURCE_SHA256 = "e" * 64
FABRICATED_DEPLOYMENT_ID = "owner-local-educational-fabricated-test"

_MANIFEST_KEYS_WITH_ATTESTATION = (
    "local_producer_attestation",
)


@dataclass(frozen=True)
class FabricatedRealArtifact:
    """Paths and the test-only key for the fabricated real-shaped package."""

    bundle_dir: Path
    trusted_root: Path
    signing_key: bytes
    manifest_sha256: str
    source_sha256: str
    identity: dict[str, Any]


def build_fabricated_real_artifact(
    root: Path, *, name: str = FABRICATED_BUNDLE_NAME,
) -> FabricatedRealArtifact:
    """Train a synthetic model, then re-shape its manifest as real-provenance.

    The trained model, panel, calibration and SHAP background are genuine (a real
    fit), so the execution branch runs real science. Only the *provenance
    declaration* is fabricated, which is exactly the axis under test.
    """
    from ai.packaging import (
        _compute_manifest_attestation_hmac,
        write_bundle_acceptance_marker,
    )
    from term1_ai_worker import synthetic_ipc_harness as harness

    package = harness._train_package(
        Path(root), name, accepted=False
    )
    bundle_dir = Path(package.bundle_dir)
    signing_key = package.signing_key

    manifest_path = bundle_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    # 1. declare real-provenance (the fabricated axis)
    manifest["eligibility"] = {
        "approved_for_serving": False,
        "clinical_use_authorized": False,
        "execution_mode": "INTERNAL_EXPLORATORY_RESEARCH",
        "serving_eligibility": "RESEARCH_ONLY",
        "synthetic_only": False,
    }
    # 2. a D-047-SHAPED authorization record (same shape and field set the
    #    verifier requires). Every human-facing string says FABRICATED, and the
    #    pinned digests are zeros: this is a structural stand-in, never a claim.
    manifest["research_authorization"] = {
        "expected_source_sha256": FABRICATED_SOURCE_SHA256,
        "dataset_id": "DA-A2",
        "panel_id": "da_a2_resting_v1",
        "governance_decision_id": "D-047",
        "experiment_type": "INTERNAL_EXPLORATORY_NOT_SUPERVISOR_APPROVED",
        "authorized_by": "FABRICATED TEST FIXTURE - NOT A HUMAN SIGNATURE",
        "signature_attestation": "FABRICATED TEST FIXTURE - Gate PT (P-3) CLOSED",
        "pinned_commit_sha": "0" * 40,
        "protocol_sha256": "0" * 64,
        "plan_sha256": "0" * 64,
    }
    # 4. re-sign the modified manifest with the test-only key
    core = {
        key: value
        for key, value in manifest.items()
        if key != "local_producer_attestation"
    }
    key_id, mac = _compute_manifest_attestation_hmac(core, signing_key)
    manifest["local_producer_attestation"]["key_id"] = key_id
    manifest["local_producer_attestation"]["hmac_sha256"] = mac
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    # 5. record post-run acceptance (the marker binds the fabricated source)
    write_bundle_acceptance_marker(
        bundle_dir,
        expected_source_sha256=FABRICATED_SOURCE_SHA256,
        accepted_by="FABRICATED TEST FIXTURE - NOT A HUMAN SIGNATURE",
        detail="D4-R1 structural test of the educational real-artifact branch.",
    )

    manifest_bytes = manifest_path.read_bytes()
    manifest_sha = hashlib.sha256(manifest_bytes).hexdigest()
    model = manifest["model"]
    panel = manifest["panel_contract"]
    identity = {
        "bundle_dir_name": bundle_dir.name,
        "manifest_sha256": manifest_sha,
        "source_sha256": FABRICATED_SOURCE_SHA256,
        "dataset_id": "DA-A2",
        "panel_id": panel["panel_id"],
        "panel_version": panel["panel_version"],
        "panel_contract_sha256": panel["contract_sha256"],
        "ordered_feature_names": tuple(panel["ordered_feature_names"]),
        "execution_profile": model["execution_profile"],
        "model_family": model["selected_model_family"],
        "selected_c": float(model["selected_hyperparameters"]["C"]),
        "model_id": model["model_id"],
        "model_version": model["model_version"],
        "protocol_id": model["protocol_id"],
        "serving_eligibility": "RESEARCH_ONLY",
        "clinical_use_authorized": False,
    }
    return FabricatedRealArtifact(
        bundle_dir=bundle_dir,
        trusted_root=Path(package.trusted_root),
        signing_key=signing_key,
        manifest_sha256=manifest_sha,
        source_sha256=FABRICATED_SOURCE_SHA256,
        identity=identity,
    )


def assert_not_the_approved_artifact(identity: dict[str, Any]) -> None:
    """The whole point: this fixture must never be mistaken for the real one."""
    from term1_ai_worker.d4r1_educational_admission import APPROVED_EDUCATIONAL_ARTIFACT

    assert identity["bundle_dir_name"] != APPROVED_EDUCATIONAL_ARTIFACT["bundle_dir_name"]
    assert identity["manifest_sha256"] != APPROVED_EDUCATIONAL_ARTIFACT["manifest_sha256"]
    assert identity["source_sha256"] != APPROVED_EDUCATIONAL_ARTIFACT["source_sha256"]


__all__ = [
    "FABRICATED_BUNDLE_NAME",
    "FABRICATED_DEPLOYMENT_ID",
    "FABRICATED_SOURCE_SHA256",
    "FabricatedRealArtifact",
    "assert_not_the_approved_artifact",
    "build_fabricated_real_artifact",
]
