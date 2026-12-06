"""R4-F01 — the restricted-execution admission path: no HMAC key, in any form.

This is the separate, explicitly reviewed path Central authorized. It does **not**
relax the historical loader: :func:`d4r1_educational_admission.admit_educational_artifact`
and its whole chain are untouched and still require the original key. This module is a
sibling that a *different account* can run, and it is the only educational entry point
that never touches the symmetric key.

The substitution, stated plainly
--------------------------------
The historical chain answers "are these bytes the approved artifact, authenticated by the
owner's key?" with ``hmac.new(key, …)``. A restricted account cannot hold that key —
holding it is signing authority — so the answer is supplied instead by a signed
statement from the process that *did* perform that verification:

* :mod:`term1_ai_worker.d4r1_custodian_attestation` runs the full historical chain with
  the key and signs the result with a **separate Ed25519 deployment key**;
* this module verifies that signature with the **public** key from an independent
  trust anchor, then does everything that does not need the key.

What is preserved, and by what
------------------------------
===================================  ==============================================
exact-byte inventory + digests       recomputed here over the captured buffers
manifest ↔ digest agreement          ``sha256(captured["manifest.json"])`` vs pin
signed-sibling agreement             every attested digest vs the captured bytes
quarantine refusal                   checked here, before any read
acceptance marker presence           checked here
trusted-root containment + reparse   ``verify_access_control`` + reparse walks
``strict_private`` on bundle + files same helper, same flags
D-047 identity + governance literals signed manifest fields, pinned
revision / tree / deployment         attestation fields, compared to the live gate
live activation re-check             same gate object, same ``assert_active``
OCR boundary preservation            untouched — dispatch and completion own it
deserializer input == captured bytes ``io.BytesIO`` over the captured model buffer
===================================  ==============================================

What is **not** preserved here, deliberately and visibly
-------------------------------------------------------
The HMAC over the manifest core and over the admission document is *not* recomputed in
this process. It cannot be. Instead the attestation names the producer key it was
verified under, and this path **requires that key id to be the pinned authority**, so a
custodian that verified under some other key produces a claim this path refuses.

Honest limit: the trust anchor is a file. An attacker who can rewrite the anchor, the
attestation and every artifact byte consistently, while holding no key at all, is outside
what this path can detect. That is a filesystem-custody question, not a cryptographic
one, and it is why the worker needs *read-only* access to the staging tree while the
anchor lives where it cannot write. This module does not claim to prove native custody;
the custodian's HMAC verification plus that ACL are what the claim rests on.

Authority: one local, educational, synthetic-input, research-only execution. Clinical use
remains unauthorized.
"""

from __future__ import annotations

import hashlib
import io
from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType
from typing import Any

from .d4r1_deployment_attestation import (
    ARTIFACT_IDENTITY_KEYS,
    TrustAnchor,
    load_trust_anchor,
    read_attestation,
    verify_attestation_for_this_execution,
    verify_bytes_against_attestation,
)

#: The complete set of fields the approved identity must carry, derived from the same
#: constant the historical admission path pins. Imported lazily inside the function so
#: that importing this module does not pull in the training stack.
_MODEL_FILENAME = "model.joblib"
_MANIFEST_FILENAME = "manifest.json"
_CALIBRATION_FILENAME = "calibration.json"
_PREPROCESSING_FILENAME = "preprocessing.json"
_SHAP_BG_FILENAME = "shap_background.json"


class RestrictedAdmissionRefused(Exception):
    """Fail-closed refusal on the restricted path. The code is the diagnosis."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _require(condition: Any, code: str) -> None:
    if not condition:
        raise RestrictedAdmissionRefused(code)


# --------------------------------------------------------------------------- #
# The authority entry point. It takes NO identity, digest, boolean or assertion.
# --------------------------------------------------------------------------- #


def admit_from_attestation(
    *,
    attestation_path: Path,
    trust_anchor_path: Path,
    bundle_dir: Path,
    trusted_local_root: Path,
    activation: Any,
    deployment_id: str,
    expected_producer_key_id: str,
    expected_deployment_key_id: str,
) -> Any:
    """Admit the approved artifact from a verified attestation. Never touches the key.

    Every value this trusts is either read from the caller's *own* independent pin
    (``expected_deployment_key_id``, ``expected_producer_key_id``, ``activation``,
    ``deployment_id``) or recomputed from the bytes on disk. There is no parameter that
    can substitute an identity, a digest, or a claim of prior verification — that shape
    is the whole point of the R4 mandate, and it is enforced by this signature.
    """
    from .d4r1_educational_admission import (
        APPROVED_EDUCATIONAL_ARTIFACT,
        _expected_manifest_sha256,
    )

    return _load_attested_artifact(
        attestation_path=attestation_path,
        trust_anchor_path=trust_anchor_path,
        bundle_dir=bundle_dir,
        trusted_local_root=trusted_local_root,
        activation=activation,
        deployment_id=deployment_id,
        expected_producer_key_id=expected_producer_key_id,
        expected_deployment_key_id=expected_deployment_key_id,
        expected_identity=APPROVED_EDUCATIONAL_ARTIFACT,
        expected_manifest_sha256=_expected_manifest_sha256(),
        expected_scope_id="CAI-D4R1-LOCAL-EDUCATIONAL-SYNTHETIC-ONLY",
        artifacts=None,
    )


def _load_attested_artifact(
    *,
    attestation_path: Path,
    trust_anchor_path: Path,
    bundle_dir: Path,
    trusted_local_root: Path,
    activation: Any,
    deployment_id: str,
    expected_producer_key_id: str,
    expected_deployment_key_id: str,
    expected_identity: Mapping[str, Any],
    expected_manifest_sha256: str,
    expected_scope_id: str,
    artifacts: Mapping[str, bytes] | None = None,
) -> Any:
    """The loader proper. ``expected_*`` are requirements, never defaults.

    This is an internal helper: its parameters are the *production* pins supplied by
    :func:`admit_from_attestation`. The falsifying controls call it directly with a
    synthetic fixture's own identity so that the mechanism can be exercised end to end
    without pretending a synthetic package is the real artifact. A synthetic identity
    supplied here is refused by every check the real one passes, so the call cannot
    manufacture authority it does not have — and no production code path reaches this
    function with anything but the pinned constants.
    """
    from ai.inference import ResearchCadPredictor
    from ai.packaging import (
        ATTESTATION_SCHEME,
        BUNDLE_ACCEPTANCE_MARKER_FILENAME,
        BUNDLE_QUARANTINE_MARKER_FILENAME,
        CALIBRATION_FILENAME,
        MANIFEST_FILENAME,
        MODEL_FILENAME,
        PREPROCESSING_FILENAME,
        REQUIRED_SIBLING_FILES,
        SHAP_BG_FILENAME,
        VerifiedBundleDescriptor,
        _authenticated_json,
        project_authenticated_governance,
    )
    from ai.panels import get_panel_contract

    from .d4r1_educational_admission import (
        CLINICAL_USE_AUTHORIZED,
        SERVING_ELIGIBILITY,
        AdmittedArtifact,
        _calibration_from_authenticated_bytes,
        _require_authorized,
    )

    # --- 1. the activation gate, re-asserted here (bit-for-bit the same gate) ----
    _require_authorized(activation, "activation_required")

    bundle_dir = Path(bundle_dir)
    trusted_local_root = Path(trusted_local_root)

    # --- 2. the trust anchor: an independent authority, not the attestation's own -
    anchor: TrustAnchor = load_trust_anchor(trust_anchor_path)
    document = read_attestation(attestation_path)
    verified = verify_attestation_for_this_execution(
        document,
        trust_anchor=anchor,
        # The caller's independent pin, NOT ``anchor.key_id``. Passing the anchor's own
        # claim back to it would verify a document against whatever key signed it, which
        # is precisely the confusion a separate anchor exists to prevent.
        expected_key_id=expected_deployment_key_id,
        reviewed_commit_sha=activation.reviewed_commit_sha,
        reviewed_tree_sha=activation.reviewed_tree_sha,
        deployment_id=deployment_id,
    )

    # The producer authority must be the pinned one. This is what keeps the HMAC chain
    # load-bearing even though it runs in another process: a custodian that verified
    # under a different key describes that key here, and the claim is refused.
    _require(
        verified["producer_key_id"] == expected_producer_key_id,
        "attested_producer_key_not_the_pinned_authority",
    )

    # --- 3. the artifact must be the approved one -------------------------------
    identity = dict(verified["artifact_identity"])
    _require(set(identity) == set(ARTIFACT_IDENTITY_KEYS), "attested_identity_shape")
    for key in ARTIFACT_IDENTITY_KEYS:
        _require(key in expected_identity, f"expected_identity_incomplete:{key}")
        _require(
            identity[key] == expected_identity[key],
            f"attested_identity_pin_mismatch:{key}",
        )
    _require(
        identity["manifest_sha256"] == expected_manifest_sha256,
        "attested_manifest_is_not_the_approved_one",
    )
    _require(
        verified["admission_scope_id"] == expected_scope_id, "attested_scope_mismatch"
    )

    # --- 4. the bytes, and the custody of their container -----------------------
    from ai.filesystem_security import (
        has_reparse_between,
        is_reparse_or_symlink,
        is_strictly_within_directory,
    )

    _require(
        not is_reparse_or_symlink(bundle_dir)
        and not is_reparse_or_symlink(trusted_local_root),
        "artifact_location_unsafe",
    )
    _require(
        is_strictly_within_directory(bundle_dir, trusted_local_root),
        "untrusted_bundle_location",
    )
    _require(
        not has_reparse_between(bundle_dir, trusted_local_root),
        "bundle_symlink_prohibited",
    )
    # Quarantine is refused before anything is read, exactly as the historical path
    # does it. The acceptance marker must be present.
    _require(
        not (bundle_dir / BUNDLE_QUARANTINE_MARKER_FILENAME).exists(),
        "bundle_quarantined_not_accepted",
    )
    _require(
        (bundle_dir / BUNDLE_ACCEPTANCE_MARKER_FILENAME).is_file(),
        "artifact_acceptance_marker_missing",
    )

    # Access control that does NOT need the key: the trusted root, the bundle and every
    # file must still satisfy strict_private. This is the check that refuses when an
    # unprivileged account tries to run the historical path, and it is preserved here
    # for the artifact — only the *key file* is out of this process's reach.
    _require(
        _is_strict_private(trusted_local_root, directory=True),
        "insecure_trusted_root_permissions",
    )
    _require(
        _is_strict_private(bundle_dir, directory=True), "insecure_bundle_permissions"
    )
    for name in (MANIFEST_FILENAME, *REQUIRED_SIBLING_FILES):
        _require(
            _is_strict_private(bundle_dir / name, directory=False),
            f"insecure_bundle_file_permissions:{name}",
        )

    captured = read_and_capture_bundle(bundle_dir, artifacts=artifacts)

    # --- 5. the digests must match the attestation, on THESE buffers -------------
    verify_bytes_against_attestation(captured, verified=verified)
    _require(
        hashlib.sha256(captured[MANIFEST_FILENAME]).hexdigest()
        == expected_manifest_sha256,
        "captured_manifest_mismatch",
    )

    # --- 6. parse the authenticated bytes; build the same trusted surfaces -------
    manifest = _authenticated_json(captured[MANIFEST_FILENAME])
    _require(type(manifest) is dict, "captured_manifest_invalid")
    eligibility = manifest.get("eligibility") or {}
    research_authorization = manifest.get("research_authorization")
    _require(
        eligibility.get("synthetic_only") is False
        and eligibility.get("execution_mode") == "INTERNAL_EXPLORATORY_RESEARCH"
        and eligibility.get("serving_eligibility") == SERVING_ELIGIBILITY
        and eligibility.get("approved_for_serving") is False
        and eligibility.get("clinical_use_authorized") is CLINICAL_USE_AUTHORIZED
        and type(research_authorization) is dict
        and research_authorization.get("governance_decision_id") == "D-047",
        "attested_manifest_governance_invalid",
    )
    # The manifest's own producer block must still be present and of the expected
    # scheme. This path cannot verify its HMAC (and says so); a manifest from which the
    # block was stripped is nevertheless not the approved manifest.
    producer = manifest.get("local_producer_attestation") or {}
    _require(
        producer.get("scheme") == ATTESTATION_SCHEME,
        "attested_manifest_producer_block_invalid",
    )

    panel_block = manifest.get("panel_contract")
    _require(isinstance(panel_block, Mapping), "attested_manifest_panel_missing")
    panel = get_panel_contract(str(panel_block.get("panel_id", "")))
    _require(
        panel_block.get("contract_sha256") == panel.contract_sha256
        and tuple(panel_block.get("ordered_feature_names", ())) == panel.feature_names,
        "attested_panel_contract_mismatch",
    )

    verified_files = {
        name: hashlib.sha256(captured[name]).hexdigest()
        for name in REQUIRED_SIBLING_FILES
    }
    descriptor = VerifiedBundleDescriptor(
        bundle_dir=bundle_dir,
        manifest=manifest,
        panel=panel,
        verified_files=verified_files,
        serving_eligibility=SERVING_ELIGIBILITY,
        approved_for_serving=False,
        clinical_use_authorized=CLINICAL_USE_AUTHORIZED,
        integrity_verified_only_not_authenticated=False,
        producer_authenticated=True,
        safe_for_pickle_deserialization=True,
    )
    governance = project_authenticated_governance(descriptor)
    _require(
        governance["serving_eligibility"] == SERVING_ELIGIBILITY,
        "artifact_governance_not_research_only",
    )
    _require(
        governance["clinical_use_authorized"] is CLINICAL_USE_AUTHORIZED,
        "artifact_governance_claims_clinical_use",
    )
    _require(
        governance["approved_for_serving"] is False,
        "artifact_governance_claims_serving",
    )

    # --- 7. deserialize ONLY the captured buffers -------------------------------
    # ``io.BytesIO`` over the exact bytes whose digests were just compared. No path is
    # reopened and no key is consulted.
    predictor = ResearchCadPredictor._construct_from_sources(
        descriptor,
        lambda: _authenticated_json(captured[PREPROCESSING_FILENAME]),
        lambda: _authenticated_json(captured[CALIBRATION_FILENAME]),
        lambda: _authenticated_json(captured[SHAP_BG_FILENAME]),
        lambda: io.BytesIO(captured[MODEL_FILENAME]),
    )

    calibration = _calibration_from_authenticated_bytes(captured[CALIBRATION_FILENAME])

    # --- 8. authorization re-checked after the load ------------------------------
    _require_authorized(activation, "activation_required")

    return AdmittedArtifact(
        admission=_RestrictedAdmissionDocument(
            reviewed_execution_commit_sha=verified["reviewed_commit_sha"],
            reviewed_execution_tree_sha=verified["reviewed_tree_sha"],
            deployment_id=verified["deployment_id"],
            scope_id=verified["admission_scope_id"],
            signer_key_id=verified["signer_key_id"],
        ),
        predictor=predictor,
        authenticated_identity=_identity_surface(identity),
        trusted_calibration=calibration,
        sibling_sha256s=verified_files,
        captured=captured,
        descriptor_verified_files=verified_files,
        authenticated_governance=governance,
    )


def read_and_capture_bundle(
    bundle_dir: Path, *, artifacts: Mapping[str, bytes] | None = None
) -> dict[str, bytes]:
    """Capture the exact inventory bytes. ``artifacts`` overrides the disk read.

    The override exists for the falsifying controls (and only for them): a test that
    proves a modified byte is refused must present modified bytes to the *same* code
    path that would otherwise read them from disk.
    """
    from ai.packaging import MANIFEST_FILENAME, REQUIRED_SIBLING_FILES

    names = (MANIFEST_FILENAME, *REQUIRED_SIBLING_FILES)
    if artifacts is not None:
        _require(set(artifacts) == set(names), "captured_inventory_invalid")
        for name, data in artifacts.items():
            _require(type(data) is bytes, f"captured_not_bytes:{name}")
            _require(len(data) <= 64 * 1024 * 1024, f"captured_too_large:{name}")
        return dict(artifacts)

    from ai.filesystem_security import is_reparse_or_symlink

    captured: dict[str, bytes] = {}
    for name in names:
        path = Path(bundle_dir) / name
        _require(
            not is_reparse_or_symlink(path) and path.is_file(),
            f"artifact_file_unreadable:{name}",
        )
        data = path.read_bytes()
        _require(len(data) <= 64 * 1024 * 1024, f"artifact_file_too_large:{name}")
        captured[name] = data
    return captured


def _is_strict_private(path: Path, *, directory: bool) -> bool:
    from ai.filesystem_security import verify_access_control

    return verify_access_control(
        path, expect_directory=directory, strict_private=True
    ).ok


def _identity_surface(identity: Mapping[str, Any]) -> Mapping[str, Any]:
    """The read-only identity mapping the executor and persistence bridge consume."""
    return MappingProxyType({key: identity[key] for key in ARTIFACT_IDENTITY_KEYS})


class _RestrictedAdmissionDocument:
    """The admission surface downstream code reads.

    The historical path returns a full ``EducationalAdmission`` parsed from the signed
    HMAC document. This path has no such document in the worker: the attestation is the
    authority, and this object exposes exactly the attributes the executor, the
    provenance ledger and the completion bridge consume — all copied from the *verified*
    attestation, never from an argument.
    """

    __slots__ = (
        "deployment_id",
        "reviewed_execution_commit_sha",
        "reviewed_execution_tree_sha",
        "scope_id",
        "signer_key_id",
    )

    def __init__(
        self,
        *,
        reviewed_execution_commit_sha: str,
        reviewed_execution_tree_sha: str,
        deployment_id: str,
        scope_id: str,
        signer_key_id: str,
    ) -> None:
        self.reviewed_execution_commit_sha = reviewed_execution_commit_sha
        self.reviewed_execution_tree_sha = reviewed_execution_tree_sha
        self.deployment_id = deployment_id
        self.scope_id = scope_id
        self.signer_key_id = signer_key_id


__all__ = [
    "RestrictedAdmissionRefused",
    "admit_from_attestation",
    "read_and_capture_bundle",
]
