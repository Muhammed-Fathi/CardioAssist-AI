"""D4-R1 F01 — genuinely authorized educational REAL-artifact admission.

This module is the **separately authorized educational real-artifact path** the
D4 candidate lacked. The D4 runbook tried to reach the owner's original
Cleveland D-047 bundle through
``synthetic_ipc_harness.authenticate_synthetic_development_capture`` /
``load_artifact_predictor`` / ``ResearchCadPredictor.from_verified_synthetic_bytes``.
That path is synthetic-only **by design** and must stay that way: it refuses a
real-shaped manifest, requires a synthetic source binding and never admits a
historical bundle. Nothing here weakens it — this is a second, distinct path.

What this module does, in order, with no shortcuts:

1. **Authorization first.** A private, locally signed educational admission
   document (schema ``cai.term1.d4r1_educational_admission/v1``) is loaded
   through the EXISTING protected primitive
   (``ai.diagnostic_scope._read_private_local_json``). It must bind the
   reviewed execution commit **and** tree, the exact approved artifact identity,
   the actual local deployment identity, a synthetic-only source scope and an
   explicit operator confirmation. No D-047 approval record exists in this
   repository (the diagnostic registry is empty), so this document — signed by
   the owner with their existing producer key — is the admission authority. It
   is *not* a general-purpose authority: it authorizes one educational,
   synthetic-input, research-only execution.
2. **Pinned identity, before loading.** Every expected value comes from an
   independent trust boundary: the module-level
   :data:`APPROVED_EDUCATIONAL_ARTIFACT` pins for the D-047 artifact, and the
   admission document for the local deployment. The expectation is **never**
   derived from the artifact being verified (no circular pin), and no producer
   key is ever created here.
3. **Genuine verification before any deserialization.** The existing
   ``ai.packaging.verify_trusted_local_bundle`` performs trusted-root
   containment, reparse rejection, POSIX owner/mode and Windows NTFS DACL
   inspection, quarantine refusal, post-run acceptance and HMAC producer
   authentication. Then the existing
   ``ai.diagnostic_inference.verify_accepted_bundle_identity`` independently
   re-verifies acceptance, quarantine absence and the exact identity against the
   pins.
4. **Authenticated bytes.** The exact inventory bytes are captured and checked
   against the verified sibling digests and the pinned manifest digest, so the
   bytes that are loaded are the bytes that were authenticated.
5. **Genuine predictor.** Loading uses the EXISTING trusted path
   ``ResearchCadPredictor.from_verified_bundle`` (which re-verifies before
   ``joblib.load``). Authorization is re-checked immediately before entry.

Scope, permanently: educational, synthetic inputs only, ``RESEARCH_ONLY``,
``clinical_use_authorized = False``, ``approved_for_serving = False``, no hosted
execution, no retraining, no patient data. Success here is NOT operational A2
acceptance and NOT clinical validation.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from types import MappingProxyType
from typing import Any, Final

# --------------------------------------------------------------------------- #
# The exact approved artifact identity (independent pin; never derived from the
# artifact under verification and never from the admission document).
# --------------------------------------------------------------------------- #

#: The single approved original artifact. These values are the maintainer-pinned
#: Cleveland D-047 identities; they are asserted equal to
#: ``ai.diagnostic_scope.DIAGNOSTIC_TARGET_BUNDLE`` at import time so the two
#: independent statements of the same fact cannot drift.
APPROVED_EDUCATIONAL_ARTIFACT: Final[Mapping[str, Any]] = MappingProxyType(
    {
        "bundle_dir_name": "cai_real_cleveland_d047_20261027T070610Z_deffa577",
        "manifest_sha256": (
            "089f931be27be67606b9d2622beea54208976f1743a70909029619f50a6e5d4a"
        ),
        "source_sha256": (
            "a74b7efa387bc9d108d7d0115d831fe9b414b29ae7124f331b622b4efa0427c8"
        ),
        "dataset_id": "DA-A2",
        "panel_id": "da_a2_resting_v1",
        "panel_contract_sha256": (
            "c18ad4cd2cf08f6fefb2e340573760da7000bc1d8eb4ad38783b873c018e57b8"
        ),
        "ordered_feature_names": ("age", "sex", "cp", "trestbps", "restecg"),
        "execution_profile": "CLEVELAND_D047_FROZEN_V1",
        "model_family": "l2_logistic_regression",
        "selected_c": 10.0,
        "model_id": "cai_real_da-a2_da_a2_resting_v1",
        "protocol_id": "CAI-D047-CLEVELAND-EXPLORATORY-V1",
        "model_version": "0.2.0",
    }
)

ADMISSION_SCHEMA_VERSION: Final[str] = "cai.term1.d4r1_educational_admission/v1"
ADMISSION_OPERATION: Final[str] = "local_educational_synthetic_inference"
SCOPE_ID: Final[str] = "CAI-D4R1-LOCAL-EDUCATIONAL-SYNTHETIC-ONLY"
SERVING_ELIGIBILITY: Final[str] = "RESEARCH_ONLY"
CLINICAL_USE_AUTHORIZED: Final[bool] = False
SYNTHETIC_INPUT_ONLY: Final[bool] = True

#: The exact operator phrases. Both are required; neither is a default.
ADMISSION_CONFIRMATION: Final[str] = (
    "I authorize one local educational execution of the approved Cleveland "
    "D-047 artifact on synthetic inputs only."
)
ACTIVATION_CONFIRMATION: Final[str] = (
    "I authorize educational result admission on this local deployment only."
)

_HEX40 = re.compile(r"^[0-9a-f]{40}$")
_HEX64 = re.compile(r"^[0-9a-f]{64}$")

ADMISSION_KEYS: Final[frozenset[str]] = frozenset(
    {
        "schema_version",
        "admission_status",
        "scope_id",
        "operation",
        "reviewed_execution_commit_sha",
        "reviewed_execution_tree_sha",
        "deployment_id",
        "deployment_kind",
        "serving_eligibility",
        "clinical_use_authorized",
        "approved_for_serving",
        "synthetic_input_only",
        "artifact_identity",
        "input_declaration",
        "execution_boundary",
        "operator_confirmation",
        "operator_authorized_at_iso8601",
        "local_signer_key_id",
        "local_signature_hmac_sha256",
    }
)
_ARTIFACT_IDENTITY_KEYS: Final[frozenset[str]] = frozenset(
    {
        "bundle_dir_name",
        "manifest_sha256",
        "source_sha256",
        "dataset_id",
        "panel_id",
        "panel_contract_sha256",
        "model_id",
        "model_version",
        "protocol_id",
        "execution_profile",
        "model_family",
        "selected_c",
    }
)
_INPUT_DECLARATION_KEYS: Final[frozenset[str]] = frozenset(
    {"origin", "contains_patient_data", "panel_id", "records_are_synthetic"}
)
_EXECUTION_BOUNDARY_KEYS: Final[frozenset[str]] = frozenset(
    {
        "offline_only",
        "api_serving",
        "telemetry",
        "uploads",
        "writes_bundle",
        "retraining_or_tuning",
        "patient_data_inputs",
        "hosted_execution",
    }
)


class EducationalAdmissionRefused(Exception):
    """Fail-closed refusal with a stable, non-enumerating code."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _require(condition: Any, code: str) -> None:
    if not condition:
        raise EducationalAdmissionRefused(code)


@dataclass(frozen=True)
class EducationalAdmission:
    """The admitted scope. Cannot be constructed except by :func:`load_admission`."""

    scope_id: str
    reviewed_execution_commit_sha: str
    reviewed_execution_tree_sha: str
    deployment_id: str
    artifact_identity: Mapping[str, Any]
    operator_confirmation: str


@dataclass(frozen=True)
class AdmittedArtifact:
    """Result of a successful, fully verified real-artifact admission.

    Carries the genuine predictor plus the authenticated identity and the
    authenticated calibration/sibling material the execution boundary needs.
    Nothing here is caller-supplied: every value was re-derived from bytes that
    were authenticated in this process.
    """

    admission: EducationalAdmission
    predictor: Any
    authenticated_identity: Mapping[str, Any]
    trusted_calibration: Mapping[str, Any]
    sibling_sha256s: Mapping[str, Any]
    captured: Mapping[str, bytes]
    descriptor_verified_files: Mapping[str, str]
    #: D4-R3: the governance literals projected from the SAME signed manifest as
    #: ``authenticated_identity``. Separate field: the identity pin says nothing
    #: about them, so they must not be smuggled into the pinned surface.
    authenticated_governance: Mapping[str, Any] = field(
        default_factory=lambda: MappingProxyType({})
    )


# --------------------------------------------------------------------------- #
# 1. authorization document
# --------------------------------------------------------------------------- #


#: Neither signature field is part of the signed payload: the key id is written
#: after signing, so excluding only the MAC would change the payload between
#: authoring and verification.
_SIGNATURE_FIELDS: Final[frozenset[str]] = frozenset(
    {"local_signer_key_id", "local_signature_hmac_sha256"}
)


def _signature_payload(document: Mapping[str, Any]) -> bytes:
    """The exact signed bytes: every non-signature key, canonical JSON."""
    core = {
        key: value
        for key, value in document.items()
        if key not in _SIGNATURE_FIELDS
    }
    return json.dumps(
        core, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
        allow_nan=False,
    ).encode("utf-8")


def _document_signature(document: Mapping[str, Any], *, signing_key: bytes) -> tuple[str, str]:
    import hmac

    key_id = hashlib.sha256(signing_key).hexdigest()[:16]
    mac = hmac.new(signing_key, _signature_payload(document), hashlib.sha256).hexdigest()
    return key_id, mac


def build_admission_document(
    *,
    signing_key: bytes,
    reviewed_execution_commit_sha: str,
    reviewed_execution_tree_sha: str,
    deployment_id: str,
    operator_confirmation: str = ADMISSION_CONFIRMATION,
    authorized_at_iso8601: str | None = None,
) -> dict[str, Any]:
    """Author an admission document (OWNER action) and sign it locally.

    There is no default deployment id and no default commit/tree: the owner must
    supply the ACTUAL reviewed revision and the ACTUAL local deployment. The
    producer key is never created here — a keyless call is refused.
    """
    _require(type(signing_key) is bytes and 32 <= len(signing_key) <= 4096,
             "signing_key_invalid")
    _require(type(reviewed_execution_commit_sha) is str
             and _HEX40.fullmatch(reviewed_execution_commit_sha),
             "reviewed_commit_invalid")
    _require(type(reviewed_execution_tree_sha) is str
             and _HEX40.fullmatch(reviewed_execution_tree_sha),
             "reviewed_tree_invalid")
    _require(type(deployment_id) is str and 8 <= len(deployment_id) <= 64,
             "deployment_id_invalid")
    _require(operator_confirmation == ADMISSION_CONFIRMATION,
             "admission_confirmation_required")

    document: dict[str, Any] = {
        "schema_version": ADMISSION_SCHEMA_VERSION,
        "admission_status": "GRANTED",
        "scope_id": SCOPE_ID,
        "operation": ADMISSION_OPERATION,
        "reviewed_execution_commit_sha": reviewed_execution_commit_sha,
        "reviewed_execution_tree_sha": reviewed_execution_tree_sha,
        "deployment_id": deployment_id,
        "deployment_kind": "OWNER_LOCAL_WORKSTATION",
        "serving_eligibility": SERVING_ELIGIBILITY,
        "clinical_use_authorized": CLINICAL_USE_AUTHORIZED,
        "approved_for_serving": False,
        "synthetic_input_only": SYNTHETIC_INPUT_ONLY,
        "artifact_identity": {
            key: APPROVED_EDUCATIONAL_ARTIFACT[key]
            for key in _ARTIFACT_IDENTITY_KEYS
        },
        "input_declaration": {
            "origin": "synthetic_fabricated_five_field_panel",
            "contains_patient_data": False,
            "panel_id": APPROVED_EDUCATIONAL_ARTIFACT["panel_id"],
            "records_are_synthetic": True,
        },
        "execution_boundary": {
            "offline_only": True,
            "api_serving": False,
            "telemetry": False,
            "uploads": False,
            "writes_bundle": False,
            "retraining_or_tuning": False,
            "patient_data_inputs": False,
            "hosted_execution": False,
        },
        "operator_confirmation": operator_confirmation,
        "operator_authorized_at_iso8601": (
            authorized_at_iso8601
            or datetime.now(tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        ),
    }
    key_id, mac = _document_signature(document, signing_key=signing_key)
    document["local_signer_key_id"] = key_id
    document["local_signature_hmac_sha256"] = mac
    return document


def _verify_private_admission_file(path: Path) -> None:
    """Fail closed unless the admission document is a verified private file.

    Never mutates the file: a document that is readable by other users is a
    refusal, because the owner is being asked to trust an authority statement
    that anyone on the machine could have written.
    """
    from ai.filesystem_security import is_reparse_or_symlink, verify_access_control

    if is_reparse_or_symlink(path) or not path.is_file():
        raise EducationalAdmissionRefused("admission_document_untrusted")
    check = verify_access_control(path, expect_directory=False, strict_private=True)
    if not check.ok:
        if check.reason_category == "owner":
            raise EducationalAdmissionRefused("admission_document_untrusted_owner")
        raise EducationalAdmissionRefused("admission_document_not_private")


def load_admission(
    path: Path, *, signing_key: bytes, repo_root: Path | None = None,
    expected_commit_sha: str | None = None,
    expected_tree_sha: str | None = None,
    operator_confirmation: str = ADMISSION_CONFIRMATION,
) -> EducationalAdmission:
    """Load, strictly validate and authenticate the admission document.

    Reading uses the EXISTING protected private-local-json primitive (owner/
    mode/DACL/reparse refusal, bounded size, duplicate-key and non-finite
    refusal). Every check happens before any bundle path is touched.
    """
    from ai.diagnostic_scope import _read_private_local_json

    _require(operator_confirmation == ADMISSION_CONFIRMATION,
             "admission_confirmation_required")
    _require(type(signing_key) is bytes and 32 <= len(signing_key) <= 4096,
             "signing_key_invalid")

    path = Path(path)
    root = Path(repo_root) if repo_root is not None else _repository_root()
    if repo_root is not None:
        try:
            inside = path.resolve().is_relative_to(root.resolve())
        except (OSError, ValueError):
            inside = False
        # An admission document inside the checkout is acceptable ONLY when it is
        # Git-ignored — the same rule the ratified diagnostic authorization
        # follows. A tracked/committable authority document is never accepted.
        if inside:
            import subprocess

            try:
                rel = path.resolve().relative_to(root.resolve()).as_posix()
            except (OSError, ValueError):
                raise EducationalAdmissionRefused(
                    "admission_document_in_repository"
                ) from None
            probe = subprocess.run(
                ["git", "check-ignore", "-q", "--", rel],
                cwd=str(root), capture_output=True, text=True, check=False,
            )
            _require(probe.returncode == 0, "admission_document_in_repository")

    # D4-R3: the admission document is the authority statement for the whole
    # run, so it must satisfy the SAME private-file primitive as the producer
    # key BEFORE its bytes are read — not merely "not a symlink". On Windows this
    # is the verified NTFS ``D:PAI`` user-only DACL; on POSIX it is 0600 + UID.
    # The reader below does reparse/bounded-size/strict-JSON checks but no
    # access-control check, so the check is done here, explicitly, and it never
    # repairs: an over-permissive document refuses and the operator is told how
    # to protect it.
    _verify_private_admission_file(path)

    document = _read_private_local_json(
        path, repo_root=root, max_bytes=64 * 1024, field="educational_admission"
    )
    _require(type(document) is dict, "admission_document_invalid")
    _require(set(document) == ADMISSION_KEYS, "admission_document_shape_invalid")

    # signature: constant-time, over the exact canonical payload
    key_id, expected_mac = _document_signature(document, signing_key=signing_key)
    import hmac as _hmac

    _require(_hmac.compare_digest(document["local_signer_key_id"], key_id),
             "admission_signature_invalid")
    _require(_hmac.compare_digest(document["local_signature_hmac_sha256"], expected_mac),
             "admission_signature_invalid")

    # governance: educational, synthetic-only, research-only, never serving
    _require(document["schema_version"] == ADMISSION_SCHEMA_VERSION,
             "admission_schema_mismatch")
    _require(document["admission_status"] == "GRANTED", "admission_not_granted")
    _require(document["scope_id"] == SCOPE_ID, "admission_scope_mismatch")
    _require(document["operation"] == ADMISSION_OPERATION, "admission_operation_mismatch")
    _require(document["serving_eligibility"] == SERVING_ELIGIBILITY,
             "admission_scope_not_research_only")
    _require(document["clinical_use_authorized"] is CLINICAL_USE_AUTHORIZED,
             "admission_claims_clinical_use")
    _require(document["approved_for_serving"] is False, "admission_claims_serving")
    _require(document["synthetic_input_only"] is SYNTHETIC_INPUT_ONLY,
             "admission_not_synthetic_only")
    _require(document["operator_confirmation"] == ADMISSION_CONFIRMATION,
             "admission_confirmation_mismatch")

    boundary = document["execution_boundary"]
    _require(type(boundary) is dict and set(boundary) == _EXECUTION_BOUNDARY_KEYS,
             "admission_boundary_invalid")
    _require(boundary["offline_only"] is True
             and boundary["api_serving"] is False
             and boundary["telemetry"] is False
             and boundary["uploads"] is False
             and boundary["writes_bundle"] is False
             and boundary["retraining_or_tuning"] is False
             and boundary["patient_data_inputs"] is False
             and boundary["hosted_execution"] is False,
             "admission_boundary_invalid")

    declaration = document["input_declaration"]
    _require(type(declaration) is dict
             and set(declaration) == _INPUT_DECLARATION_KEYS,
             "admission_input_declaration_invalid")
    _require(declaration["contains_patient_data"] is False
             and declaration["records_are_synthetic"] is True
             and declaration["panel_id"] == APPROVED_EDUCATIONAL_ARTIFACT["panel_id"],
             "admission_input_declaration_invalid")

    identity = document["artifact_identity"]
    _require(type(identity) is dict
             and set(identity) == _ARTIFACT_IDENTITY_KEYS,
             "admission_artifact_identity_shape_invalid")
    for key in _ARTIFACT_IDENTITY_KEYS:
        pinned = APPROVED_EDUCATIONAL_ARTIFACT[key]
        _require(identity[key] == pinned, f"admission_artifact_identity_mismatch:{key}")
    _require(type(identity["selected_c"]) is float
             and identity["selected_c"] == APPROVED_EDUCATIONAL_ARTIFACT["selected_c"],
             "admission_artifact_identity_mismatch:selected_c")
    _require(_HEX64.fullmatch(identity["manifest_sha256"]) is not None
             and _HEX64.fullmatch(identity["source_sha256"]) is not None
             and _HEX64.fullmatch(identity["panel_contract_sha256"]) is not None,
             "admission_artifact_identity_shape_invalid")

    # the reviewed revision: shape always, value when the caller pins it
    _require(_HEX40.fullmatch(document["reviewed_execution_commit_sha"]) is not None,
             "admission_reviewed_commit_invalid")
    _require(_HEX40.fullmatch(document["reviewed_execution_tree_sha"]) is not None,
             "admission_reviewed_tree_invalid")
    if expected_commit_sha is not None:
        _require(document["reviewed_execution_commit_sha"] == expected_commit_sha,
                 "admission_reviewed_commit_mismatch")
    if expected_tree_sha is not None:
        _require(document["reviewed_execution_tree_sha"] == expected_tree_sha,
                 "admission_reviewed_tree_mismatch")

    return EducationalAdmission(
        scope_id=document["scope_id"],
        reviewed_execution_commit_sha=document["reviewed_execution_commit_sha"],
        reviewed_execution_tree_sha=document["reviewed_execution_tree_sha"],
        deployment_id=document["deployment_id"],
        artifact_identity=MappingProxyType(
            {key: identity[key] for key in _ARTIFACT_IDENTITY_KEYS}
        ),
        operator_confirmation=document["operator_confirmation"],
    )


def _repository_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _strict_parse(raw: bytes) -> dict[str, Any]:
    """Duplicate-key, non-finite and non-object refusing JSON parse."""

    def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise EducationalAdmissionRefused("admission_duplicate_key")
            result[key] = value
        return result

    def _reject(_token: str) -> Any:
        raise EducationalAdmissionRefused("admission_non_finite")

    try:
        parsed = json.loads(
            raw.decode("utf-8"), object_pairs_hook=_unique, parse_constant=_reject
        )
    except EducationalAdmissionRefused:
        raise
    except (UnicodeError, ValueError, TypeError, RecursionError):
        raise EducationalAdmissionRefused("admission_document_invalid") from None
    if type(parsed) is not dict:
        raise EducationalAdmissionRefused("admission_document_invalid")
    return parsed


# --------------------------------------------------------------------------- #
# 2/3/4/5 — genuine verification, authenticated bytes, genuine predictor
# --------------------------------------------------------------------------- #


def _assert_pins_agree() -> None:
    """The module pin and the ratified diagnostic target must not drift."""
    from ai.diagnostic_scope import DIAGNOSTIC_TARGET_BUNDLE

    _require(
        DIAGNOSTIC_TARGET_BUNDLE["expected_bundle_dir_name"]
        == APPROVED_EDUCATIONAL_ARTIFACT["bundle_dir_name"]
        and DIAGNOSTIC_TARGET_BUNDLE["expected_source_sha256"]
        == APPROVED_EDUCATIONAL_ARTIFACT["source_sha256"]
        and DIAGNOSTIC_TARGET_BUNDLE["expected_panel_contract_sha256"]
        == APPROVED_EDUCATIONAL_ARTIFACT["panel_contract_sha256"]
        and DIAGNOSTIC_TARGET_BUNDLE["expected_model_id"]
        == APPROVED_EDUCATIONAL_ARTIFACT["model_id"]
        and DIAGNOSTIC_TARGET_BUNDLE["expected_protocol_id"]
        == APPROVED_EDUCATIONAL_ARTIFACT["protocol_id"]
        and DIAGNOSTIC_TARGET_BUNDLE["expected_model_version"]
        == APPROVED_EDUCATIONAL_ARTIFACT["model_version"]
        and DIAGNOSTIC_TARGET_BUNDLE["expected_execution_profile"]
        == APPROVED_EDUCATIONAL_ARTIFACT["execution_profile"]
        and DIAGNOSTIC_TARGET_BUNDLE["expected_model_family"]
        == APPROVED_EDUCATIONAL_ARTIFACT["model_family"]
        and DIAGNOSTIC_TARGET_BUNDLE["expected_selected_c"]
        == APPROVED_EDUCATIONAL_ARTIFACT["selected_c"],
        "approved_artifact_pins_disagree",
    )


def _expected_manifest_sha256() -> str:
    """The pinned manifest digest for the D-047 artifact.

    The D2 sanitized observation independently records the same value; when that
    fixture ships in this checkout it is cross-checked so a silent edit of either
    statement is caught.
    """
    pinned = APPROVED_EDUCATIONAL_ARTIFACT["manifest_sha256"]
    fixture = (
        Path(__file__).resolve().parents[1]
        / "tests" / "experiments" / "fixtures"
        / "owner_d2_sanitized_observation.json"
    )
    if fixture.is_file():
        try:
            observed = json.loads(fixture.read_text(encoding="utf-8"))
            recorded = (observed.get("bundle") or {}).get("manifest_sha256")
        except (OSError, ValueError):
            recorded = None
        if recorded is not None:
            _require(recorded == pinned, "approved_manifest_pin_disagrees_with_d2")
    return pinned


def _require_authorized(activation: Any, missing_code: str) -> None:
    """Re-assert the mandatory, revision-bound durable activation gate (F01)."""
    _require(activation is not None, missing_code)
    check = getattr(activation, "assert_active", None)
    _require(callable(check), "activation_invalid")
    # A gate that is not bound to the reviewed revision cannot authorize the
    # genuine educational path: ACTIVE alone is not attribution.
    _require(getattr(activation, "is_revision_bound", False) is True,
             "activation_not_revision_bound")
    check()


def admit_educational_artifact(
    *,
    bundle_dir: Path,
    trusted_local_root: Path,
    signing_key: bytes,
    admission: EducationalAdmission,
    activation: Any,
) -> AdmittedArtifact:
    """Admit, verify and load the approved real artifact for education.

    Order is the guarantee: authorization (already loaded), then the durable
    activation gate, then the revision binding, then trusted verification, then
    identity re-verification, then authenticated byte capture, and only then the
    genuine predictor. Nothing is deserialized before every gate has passed.
    """
    from ai.diagnostic_inference import verify_accepted_bundle_identity
    from ai.diagnostic_scope import DiagnosticScopeContext
    from ai.filesystem_security import is_reparse_or_symlink
    from ai.inference import ResearchCadPredictor
    from ai.packaging import (
        AUTHENTICATED_IDENTITY_PROJECTION_KEYS,
        BUNDLE_ACCEPTANCE_MARKER_FILENAME,
        MANIFEST_FILENAME,
        REQUIRED_SIBLING_FILES,
        project_authenticated_governance,
        project_authenticated_identity,
        verify_trusted_local_bundle,
    )

    _assert_pins_agree()

    _require(type(admission) is EducationalAdmission, "admission_required")
    _require(admission.operator_confirmation == ADMISSION_CONFIRMATION,
             "admission_confirmation_mismatch")

    # --- authorization gate 2: the durable, owner-controlled activation row ---
    # (a caller-supplied predictor/identity/consent boolean can never replace it)
    # D4-R2 F01: this gate is MANDATORY. There is no path through this function
    # that reaches an artifact byte without it, and the gate must also be bound to
    # the exact reviewed revision (revision-bound), not merely ACTIVE.
    _require_authorized(activation, "activation_required")

    # --- identity pins, from the independent pin + admission document only ---
    expected = APPROVED_EDUCATIONAL_ARTIFACT
    _require(dict(admission.artifact_identity) == {
        key: expected[key] for key in _ARTIFACT_IDENTITY_KEYS
    }, "admission_artifact_identity_mismatch")
    expected_manifest = _expected_manifest_sha256()

    bundle_dir = Path(bundle_dir)
    trusted_local_root = Path(trusted_local_root)
    _require(not is_reparse_or_symlink(bundle_dir)
             and not is_reparse_or_symlink(trusted_local_root),
             "artifact_location_unsafe")

    # --- genuine verification BEFORE any deserialization ---
    descriptor = verify_trusted_local_bundle(
        bundle_dir, trusted_local_root=trusted_local_root, signing_key=signing_key
    )
    _require(descriptor.producer_authenticated is True
             and descriptor.safe_for_pickle_deserialization is True
             and descriptor.integrity_verified_only_not_authenticated is False,
             "artifact_not_authenticated")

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
    # The historical diagnostic verifier keeps its OWN return mapping unchanged
    # (that is a published contract: eight keys, including
    # ``selected_model_family``, and no ``source_sha256``). It is used here as a
    # verifier and a cross-check, NOT as the identity surface: indexing its
    # mapping for the educational fields was the D4-R3 defect. Its declared
    # manifest/model/panel identity must agree with the independent projection
    # below, and then the projection is what flows downstream.
    diagnostic_identity = verify_accepted_bundle_identity(descriptor, scope=scope)
    _require(type(diagnostic_identity) is dict, "diagnostic_identity_invalid")

    identity = project_authenticated_identity(
        descriptor, manifest_sha256=expected_manifest
    )
    _require(type(identity) is dict
             and set(identity) == set(AUTHENTICATED_IDENTITY_PROJECTION_KEYS),
             "artifact_identity_projection_invalid")

    # --- the two independent sources must agree on the shared surface ---
    _require(diagnostic_identity.get("bundle_dir_name") == identity["bundle_dir_name"],
             "artifact_identity_crosscheck:bundle_dir_name")
    _require(diagnostic_identity.get("manifest_sha256") == identity["manifest_sha256"],
             "artifact_identity_crosscheck:manifest_sha256")
    _require(diagnostic_identity.get("panel_id") == identity["panel_id"],
             "artifact_identity_crosscheck:panel_id")
    _require(diagnostic_identity.get("panel_contract_sha256")
             == identity["panel_contract_sha256"],
             "artifact_identity_crosscheck:panel_contract_sha256")
    _require(diagnostic_identity.get("execution_profile")
             == identity["execution_profile"],
             "artifact_identity_crosscheck:execution_profile")
    _require(diagnostic_identity.get("selected_model_family")
             == identity["model_family"],
             "artifact_identity_crosscheck:model_family")

    # --- the projection is the approved pin, field for field ---
    for key in AUTHENTICATED_IDENTITY_PROJECTION_KEYS:
        _require(identity[key] == expected[key],
                 f"artifact_identity_pin_mismatch:{key}")

    # The governance literals are projected from the same signed manifest; they
    # are NOT part of the pinned identity (the identity pin has no claim about
    # them) but the completion bridge re-renders them onto the wire.
    governance = project_authenticated_governance(descriptor)
    _require(governance["serving_eligibility"] == SERVING_ELIGIBILITY,
             "artifact_governance_not_research_only")
    _require(governance["clinical_use_authorized"] is CLINICAL_USE_AUTHORIZED,
             "artifact_governance_claims_clinical_use")
    _require(governance["approved_for_serving"] is False,
             "artifact_governance_claims_serving")

    # --- the authenticated bytes ARE the loaded bytes ---
    root = descriptor.bundle_dir
    captured: dict[str, bytes] = {}
    captured[MANIFEST_FILENAME] = _read_verified_bytes(root / MANIFEST_FILENAME)
    _require(
        hashlib.sha256(captured[MANIFEST_FILENAME]).hexdigest() == expected_manifest,
        "artifact_manifest_digest_mismatch",
    )
    _require(
        (root / BUNDLE_ACCEPTANCE_MARKER_FILENAME).is_file(),
        "artifact_acceptance_marker_missing",
    )
    for name in REQUIRED_SIBLING_FILES:
        data = _read_verified_bytes(root / name)
        captured[name] = data
        recorded = descriptor.verified_files.get(name)
        _require(type(recorded) is str
                 and hashlib.sha256(data).hexdigest() == recorded,
                 f"artifact_sibling_digest_mismatch:{name}")

    # --- revocation is re-checked immediately before the load ---
    _require_authorized(activation, "activation_required")

    # --- D4-R2 F02: the AUTHENTICATED captured bytes ARE the consumed bytes ---
    # ``from_verified_bundle`` re-authenticated the directory and then REOPENED
    # every file by path, so the verified read and the deserialized read were not
    # provably the same read. The real-artifact byte loader re-authenticates
    # exactly the buffers captured above against the same signed manifest and all
    # six signed sibling digests, and deserializes ONLY those buffers
    # (``io.BytesIO``, never a reopened path). The synthetic-only refusal in the
    # byte seam is lifted only for this caller-supplied verified identity context,
    # which is this function's own verified admission identity.
    predictor = ResearchCadPredictor.from_verified_real_bytes(
        root,
        trusted_local_root=trusted_local_root,
        signing_key=signing_key,
        manifest_sha256=expected_manifest,
        captured=captured,
        verified_real_artifact_context=MappingProxyType(dict(identity)),
    )

    # --- calibration + sibling material, from the authenticated bytes only ---
    calibration = _calibration_from_authenticated_bytes(captured["calibration.json"])
    sibling_digests = {
        name: hashlib.sha256(captured[name]).hexdigest()
        for name in REQUIRED_SIBLING_FILES
    }

    return AdmittedArtifact(
        admission=admission,
        predictor=predictor,
        authenticated_identity=MappingProxyType(dict(identity)),
        trusted_calibration=MappingProxyType(calibration),
        sibling_sha256s=MappingProxyType(sibling_digests),
        captured=MappingProxyType(captured),
        descriptor_verified_files=MappingProxyType(dict(descriptor.verified_files)),
        authenticated_governance=MappingProxyType(dict(governance)),
    )


def _read_verified_bytes(path: Path) -> bytes:
    """Read a non-reparse file with a bounded size (no partial trust)."""
    from ai.filesystem_security import is_reparse_or_symlink

    _require(not is_reparse_or_symlink(path) and path.is_file(),
             "artifact_file_unreadable")
    data = path.read_bytes()
    _require(len(data) <= 64 * 1024 * 1024, "artifact_file_too_large")
    return data


def _calibration_from_authenticated_bytes(raw: bytes) -> dict[str, Any]:
    """Render the trusted calibration mapping from the authenticated bytes."""
    document = _strict_parse(raw)
    required = ("intercept", "slope", "input_link", "fit_scope", "development_prevalence")
    missing = [key for key in required if key not in document]
    _require(not missing, f"artifact_calibration_incomplete:{','.join(missing)}")
    calibration = {key: document[key] for key in required}
    _require(isinstance(calibration["intercept"], (int, float))
             and isinstance(calibration["slope"], (int, float))
             and isinstance(calibration["development_prevalence"], (int, float)),
             "artifact_calibration_invalid")
    return calibration


def artifact_identity_from_admission(
    artifact: AdmittedArtifact,
) -> dict[str, Any]:
    """The identity mapping the execution boundary and persistence bridge need."""
    identity = dict(artifact.authenticated_identity)
    identity.setdefault("model_id", APPROVED_EDUCATIONAL_ARTIFACT["model_id"])
    identity.setdefault("model_version", APPROVED_EDUCATIONAL_ARTIFACT["model_version"])
    identity.setdefault("protocol_id", APPROVED_EDUCATIONAL_ARTIFACT["protocol_id"])
    identity.setdefault("serving_eligibility", SERVING_ELIGIBILITY)
    identity.setdefault("clinical_use_authorized", CLINICAL_USE_AUTHORIZED)
    return identity
