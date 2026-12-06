"""R4-F01 — the custodian side: authenticate with the HMAC key, then attest.

This module runs in an **owner-identity process**. It is the only part of the
educational closure that touches the original symmetric HMAC key, and it exists to
keep that true: it performs the historical verification
:mod:`term1_ai_worker.d4r1_educational_admission` performs — unchanged, through the
same functions, with the same pins — and then reduces the *result* to an Ed25519-signed
statement a restricted worker can verify with a public key alone.

Order is the guarantee, and it is the same order the accepted admission path uses:

1. load and verify the admission document (HMAC, ``strict_private`` custody);
2. revision-bound activation gate;
3. ``verify_trusted_local_bundle`` — containment, reparse, DACL, quarantine,
   post-run acceptance, producer HMAC;
4. ``verify_accepted_bundle_identity`` — the accepted D-047 identity, independently;
5. capture the exact inventory bytes and check them against the signed digests;
6. project the authenticated identity and cross-check both sources agree.

Only after all six does it sign anything. Nothing is deserialized here — this process
never calls ``joblib.load``, which is why it can run as the owner without also becoming
the execution surface.

What the attestation deliberately does not contain: the HMAC key, any derivation of it,
the artifact bytes themselves, or the deployment private key. It carries the producer
``key_id`` (a public 16-hex fingerprint) so the record shows which authority was used.

Restricted-execution counterpart: :mod:`term1_ai_worker.d4r1_restricted_runner`.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

from .d4r1_deployment_attestation import (
    ARTIFACT_IDENTITY_KEYS,
    ATTESTATION_SCHEMA_VERSION,
    DeploymentAttestationRefused,
    sign_document,
)

#: One authority, one confirmation. Distinct from the admission phrase on purpose:
#: admission authorizes an execution; this authorizes *scoping that admission to a
#: restricted identity* by signing a statement a separate account will trust.
ATTESTATION_CONFIRMATION: Final[str] = (
    "I authorize this deployment attestation for the restricted educational worker "
    "on this local deployment only."
)

_ATTESTATION_KIND: Final[str] = "deployment_attestation"


def _require(condition: Any, code: str) -> None:
    if not condition:
        raise DeploymentAttestationRefused(code)


def build_attestation_document(
    *,
    admission_path: Path,
    bundle_dir: Path,
    trusted_local_root: Path,
    signing_key: bytes,
    activation: Any,
    reviewed_commit_sha: str,
    reviewed_tree_sha: str,
    deployment_id: str,
    operator_confirmation: str,
    attested_at_iso8601: str | None = None,
) -> tuple[dict[str, Any], dict[str, bytes]]:
    """Authenticate with the HMAC key and return the unsigned attestation + bytes.

    Returns the captured bytes as well, so the caller can stage exactly those bytes
    for the restricted worker without a second, possibly-different read.
    """
    from ai.diagnostic_inference import verify_accepted_bundle_identity
    from ai.diagnostic_scope import DiagnosticScopeContext
    from ai.filesystem_security import is_reparse_or_symlink
    from ai.packaging import (
        AUTHENTICATED_IDENTITY_PROJECTION_KEYS,
        BUNDLE_ACCEPTANCE_MARKER_FILENAME,
        MANIFEST_FILENAME,
        REQUIRED_SIBLING_FILES,
        project_authenticated_identity,
        verify_trusted_local_bundle,
    )

    from .d4r1_educational_admission import (
        _ARTIFACT_IDENTITY_KEYS,
        ADMISSION_CONFIRMATION,
        ADMISSION_OPERATION,
        APPROVED_EDUCATIONAL_ARTIFACT,
        _expected_manifest_sha256,
        _require_authorized,
        load_admission,
    )

    _require(
        operator_confirmation == ATTESTATION_CONFIRMATION,
        "attestation_confirmation_required",
    )

    # --- 1. the admission document, exactly as the worker path loads it ---------
    admission = load_admission(
        Path(admission_path),
        signing_key=signing_key,
        operator_confirmation=ADMISSION_CONFIRMATION,
        expected_commit_sha=reviewed_commit_sha,
        expected_tree_sha=reviewed_tree_sha,
    )
    _require(admission.deployment_id == deployment_id, "admission_deployment_mismatch")

    # --- 2. the revision-bound activation gate ----------------------------------
    _require_authorized(activation, "activation_required")
    snapshot = activation.assert_active()

    # --- 3. the historical bundle verification (this is the custody claim) ------
    expected = APPROVED_EDUCATIONAL_ARTIFACT
    expected_manifest = _expected_manifest_sha256()
    _require(
        dict(admission.artifact_identity)
        == {key: expected[key] for key in _ARTIFACT_IDENTITY_KEYS},
        "admission_artifact_identity_mismatch",
    )

    bundle_dir = Path(bundle_dir)
    trusted_local_root = Path(trusted_local_root)
    _require(
        not is_reparse_or_symlink(bundle_dir)
        and not is_reparse_or_symlink(trusted_local_root),
        "artifact_location_unsafe",
    )
    descriptor = verify_trusted_local_bundle(
        bundle_dir, trusted_local_root=trusted_local_root, signing_key=signing_key
    )
    _require(
        descriptor.producer_authenticated is True
        and descriptor.safe_for_pickle_deserialization is True
        and descriptor.integrity_verified_only_not_authenticated is False,
        "artifact_not_authenticated",
    )

    # --- 4. the accepted D-047 identity, independently ---------------------------
    scope = DiagnosticScopeContext(
        scope_id=admission.scope_id,
        governance_pr_number=0,
        governance_baseline_commit_sha=admission.reviewed_execution_commit_sha,
        approved_implementation_commit_sha=admission.reviewed_execution_commit_sha,
        activation_merge_commit_sha=admission.reviewed_execution_commit_sha,
        governance_document_relative_path="",
        frozen_governance_document_sha256="0" * 64,
        ratified_by="OWNER_LOCAL_EDUCATIONAL_ADMISSION",
        expected_manifest_sha256=expected_manifest,
        expected_bundle_dir_name=expected["bundle_dir_name"],
        expected_source_sha256=expected["source_sha256"],
        expected_dataset_id=expected["dataset_id"],
        expected_panel_id=expected["panel_id"],
        expected_execution_profile=expected["execution_profile"],
        expected_model_family=expected["model_family"],
        expected_selected_c=expected["selected_c"],
        expected_model_id=expected["model_id"],
        expected_protocol_id=expected["protocol_id"],
        expected_model_version=expected["model_version"],
        approved_operations=(ADMISSION_OPERATION,),
    )
    verify_accepted_bundle_identity(descriptor, scope=scope)

    identity = project_authenticated_identity(
        descriptor, manifest_sha256=expected_manifest
    )
    _require(
        type(identity) is dict
        and set(identity) == set(AUTHENTICATED_IDENTITY_PROJECTION_KEYS),
        "artifact_identity_projection_invalid",
    )
    for key in ARTIFACT_IDENTITY_KEYS:
        _require(
            identity[key] == expected[key], f"artifact_identity_pin_mismatch:{key}"
        )

    # --- 5. the exact bytes, checked against the signed digests ------------------
    root = descriptor.bundle_dir
    captured: dict[str, bytes] = {}
    captured[MANIFEST_FILENAME] = (root / MANIFEST_FILENAME).read_bytes()
    _require(
        hashlib.sha256(captured[MANIFEST_FILENAME]).hexdigest() == expected_manifest,
        "artifact_manifest_digest_mismatch",
    )
    _require(
        (root / BUNDLE_ACCEPTANCE_MARKER_FILENAME).is_file(),
        "artifact_acceptance_marker_missing",
    )
    for name in REQUIRED_SIBLING_FILES:
        data = (root / name).read_bytes()
        captured[name] = data
        recorded = descriptor.verified_files.get(name)
        _require(
            type(recorded) is str and hashlib.sha256(data).hexdigest() == recorded,
            f"artifact_sibling_digest_mismatch:{name}",
        )

    # --- 6. the document --------------------------------------------------------
    admission_bytes = Path(admission_path).read_bytes()
    # ``ActivationGate.assert_active`` returns the gate's own state snapshot:
    # ``{"activation": {...}, "grant": {...}}``. The epoch lives on the activation row
    # (``revocation_epoch``), not at the top level -- reading it from the wrong place
    # produced ``attestation_epoch_missing`` on a genuinely active deployment, which
    # would have looked like a governance refusal rather than a field mistake.
    grant = snapshot.get("grant") or {}
    activated_row = snapshot.get("activation") or {}
    document: dict[str, Any] = {
        "schema_version": ATTESTATION_SCHEMA_VERSION,
        "attestation_kind": _ATTESTATION_KIND,
        "operator_confirmation": operator_confirmation,
        "reviewed_commit_sha": reviewed_commit_sha,
        "reviewed_tree_sha": reviewed_tree_sha,
        "deployment_id": deployment_id,
        "admission_scope_id": admission.scope_id,
        "activation_grant_id": str(grant.get("grant_id", "")),
        "activation_epoch": int(activated_row.get("revocation_epoch", 0)),
        "publication_grant_sha256": str(grant.get("grant_sha256", "")),
        "artifact_identity": {key: identity[key] for key in ARTIFACT_IDENTITY_KEYS},
        "artifact_file_sha256": {
            name: hashlib.sha256(data).hexdigest()
            for name, data in sorted(captured.items())
        },
        "admission_document_sha256": hashlib.sha256(admission_bytes).hexdigest(),
        # The producer key's PUBLIC fingerprint. It records which authority the
        # custody claim rests on; it reveals nothing about the key.
        "producer_key_id": hashlib.sha256(signing_key).hexdigest()[:16],
        "attested_at_iso8601": (
            attested_at_iso8601 or datetime.now(tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        ),
    }
    for field in ("activation_grant_id", "publication_grant_sha256"):
        _require(
            type(document[field]) is str and bool(document[field]),
            f"attestation_{field}_missing",
        )
    _require(document["activation_epoch"] >= 1, "attestation_epoch_missing")
    return document, captured


def issue_attestation(
    *,
    admission_path: Path,
    bundle_dir: Path,
    trusted_local_root: Path,
    signing_key: bytes,
    activation: Any,
    reviewed_commit_sha: str,
    reviewed_tree_sha: str,
    deployment_id: str,
    operator_confirmation: str,
    deployment_private_pem: bytes,
    attested_at_iso8601: str | None = None,
) -> tuple[dict[str, Any], dict[str, bytes]]:
    """Build, then SIGN, the attestation. Both halves of the handoff, one call."""
    document, captured = build_attestation_document(
        admission_path=admission_path,
        bundle_dir=bundle_dir,
        trusted_local_root=trusted_local_root,
        signing_key=signing_key,
        activation=activation,
        reviewed_commit_sha=reviewed_commit_sha,
        reviewed_tree_sha=reviewed_tree_sha,
        deployment_id=deployment_id,
        operator_confirmation=operator_confirmation,
        attested_at_iso8601=attested_at_iso8601,
    )
    return sign_document(document, private_pem=deployment_private_pem), captured


def attestation_audit_record(document: Mapping[str, Any]) -> dict[str, Any]:
    """A sanitised record for the audit log: no key material, no artifact bytes."""
    return {
        "event": "deployment_attestation_issued",
        "schema_version": document.get("schema_version"),
        "deployment_id": document.get("deployment_id"),
        "reviewed_commit_sha": document.get("reviewed_commit_sha"),
        "reviewed_tree_sha": document.get("reviewed_tree_sha"),
        "signer_key_id": document.get("signer_key_id"),
        "producer_key_id": document.get("producer_key_id"),
        "manifest_sha256": (
            document.get("artifact_identity", {}).get("manifest_sha256")
        ),
        "attested_at_iso8601": document.get("attested_at_iso8601"),
    }


__all__ = [
    "ATTESTATION_CONFIRMATION",
    "attestation_audit_record",
    "build_attestation_document",
    "issue_attestation",
]
