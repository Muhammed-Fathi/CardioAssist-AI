"""Typed evidence classification for the IBEE presentation boundary.

A plain JSON boolean, string, or label is never evidence that inference ran.
Absent evidence is ``UNVERIFIED_UPSTREAM_PROVENANCE``. The committed fixture
has one fixed, non-operational descriptor and a separate synthetic artifact
identity. R1 keeps its D3 receipt compatibility helper for the accepted doctor
contract. R2 adds a separate D4 descriptor path: it consumes the typed,
completion-time D4 execution provenance and exact persisted result binding
supplied by Arena 2; it does not assume a D3 receipt, reconstruct a receipt, or
create evidence from a read-time result-shaped dictionary.

This module does not load a model, execute inference, authenticate a user, or
make real clinical use possible. Real clinical use is explicitly unsupported.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
import re
from typing import Any, Mapping

from .constants import (
    FEATURE_ORDER,
    BUNDLE_DIR_NAME,
    EXECUTION_PROFILE,
    MODEL_ID,
    MODEL_VERSION,
    PANEL_CONTRACT_SHA256,
    PANEL_ID,
    PANEL_VERSION,
    RESEARCH_ONLY,
    RESULT_CONTRACT_VERSION,
    SCORE_INTERPRETATION,
    SOURCE_CONTRACT_VERSION,
    SOURCE_KINDS,
)
from .errors import ExplanationRefusal

FABRICATED_FIXTURE: str = "FABRICATED_FIXTURE"
GENUINE_EDUCATIONAL_INFERENCE: str = "GENUINE_EDUCATIONAL_INFERENCE"
REAL_CLINICAL_UNSUPPORTED: str = "REAL_CLINICAL_UNSUPPORTED"
UNVERIFIED_UPSTREAM_PROVENANCE: str = "UNVERIFIED_UPSTREAM_PROVENANCE"

_RECEIPT_SCHEMA_VERSION = "cai.term1.d3_execution_receipt/v1"
_RECEIPT_KEYS = frozenset(
    {
        "schema_version",
        "scope_id",
        "activation_commit_sha",
        "panel_id",
        "panel_contract_sha256",
        "ordered_feature_names",
        "normalized_inputs_sha256",
        "envelope_sha256",
        "record_index",
        "assessment_id",
        "attempt_id",
        "snapshot_id",
        "generation",
        "snapshot_sha256",
    }
)

# D4-R1's real path does not hand IBEE a standalone D3 receipt. The trusted
# completion boundary can instead carry this narrow, typed compatibility
# envelope alongside the persisted result read. The execution fields mirror
# ``ExecutionProvenance.as_dict()`` from Arena 2; the final two bind the
# completion-produced persisted result. This is a provenance descriptor, not a
# receipt and must be captured at completion time, never manufactured on read.
D4_PROVENANCE_SCHEMA_VERSION = "cai.term1.d4_execution_provenance/v1"
D4_EDUCATIONAL_SCOPE = "CAI-D4R1-LOCAL-EDUCATIONAL-SYNTHETIC-ONLY"
_D4_PROVENANCE_KEYS = frozenset(
    {
        "schema_version",
        "execution_id",
        "dispatched_request_sha256",
        "executed_request_sha256",
        "snapshot_sha256",
        "assessment_id",
        "attempt_id",
        "snapshot_id",
        "generation",
        "fence_token_sha256",
        "worker_id",
        "admission_scope_id",
        "admission_deployment_id",
        "reviewed_execution_commit_sha",
        "reviewed_execution_tree_sha",
        "artifact_manifest_sha256",
        "process_id",
        "projected_at_monotonic_ns",
        "result_id",
        "result_sha256",
    }
)
D4_PROVENANCE_BASIS = "trusted_D4_completion_provenance_and_persisted_result_boundary"
_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_HEX40 = re.compile(r"^[0-9a-f]{40}$")

# The seal is an issuer marker, not cryptographic authority. The genuine
# authority remains the trusted process that first calls the existing D3
# verifier and then issues this typed descriptor.
_PROVENANCE_SEAL = object()


@dataclass(frozen=True, slots=True)
class EvidenceDescriptor:
    """Typed evidence issued by this module, never a free-form caller label."""

    classification: str
    trusted_upstream: bool
    basis: str
    source_ref: str | None = None
    receipt_fingerprint: str | None = None
    execution_fingerprint: str | None = None
    binding_fingerprint: str | None = None
    _seal: object = field(default=None, init=False, repr=False, compare=False)

    def public(self) -> dict[str, Any]:
        """Return only safe status metadata, never receipt/artifact details."""
        return {
            "class": self.classification,
            "trusted_upstream": self.trusted_upstream,
            "basis": self.basis,
        }

    def _is_issued(self) -> bool:
        return self._seal is _PROVENANCE_SEAL


def _issue_descriptor(
    classification: str,
    trusted_upstream: bool,
    basis: str,
    *,
    source_ref: str | None = None,
    receipt_fingerprint: str | None = None,
    execution_fingerprint: str | None = None,
    binding_fingerprint: str | None = None,
) -> EvidenceDescriptor:
    descriptor = EvidenceDescriptor(
        classification=classification,
        trusted_upstream=trusted_upstream,
        basis=basis,
        source_ref=source_ref,
        receipt_fingerprint=receipt_fingerprint,
        execution_fingerprint=execution_fingerprint,
        binding_fingerprint=binding_fingerprint,
    )
    object.__setattr__(descriptor, "_seal", _PROVENANCE_SEAL)
    return descriptor


# This exact singleton is the only fabricated scientific evidence accepted by
# the isolated test renderer. It is not a claim that a model executed.
_FABRICATED = _issue_descriptor(
    FABRICATED_FIXTURE,
    False,
    "repository_pinned_fabricated_presentation_fixture",
    source_ref="term1_explanations/fixtures/presentation_input.json",
)


def fabricated_fixture_provenance() -> EvidenceDescriptor:
    """Return the fixed, non-operational descriptor for repository fixtures."""
    return _FABRICATED


def _canonical(value: Any) -> bytes:
    try:
        return json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError, OverflowError) as exc:
        raise ExplanationRefusal("untrusted_provenance_material") from exc


def _require(condition: bool, code: str = "untrusted_provenance_material") -> None:
    if not condition:
        raise ExplanationRefusal(code)


def _is_uuid(value: Any) -> bool:
    return isinstance(value, str) and _UUID.fullmatch(value) is not None


def _is_sha256(value: Any) -> bool:
    return isinstance(value, str) and _SHA256.fullmatch(value) is not None


def trusted_educational_provenance(
    *,
    receipt: Mapping[str, Any],
    snapshot: Mapping[str, Any],
    assessment: Mapping[str, Any],
    result: Mapping[str, Any],
) -> EvidenceDescriptor:
    """Issue genuine educational evidence after the trusted upstream boundary.

    The integration must call the existing D3 ``verify_execution_receipt`` in
    the trusted execution/result-read path before calling this function. The
    function accepts the receipt as structured material and checks its pinned
    shape, panel and assessment/snapshot bindings, plus the persisted result's
    exact D-047 identity and research-only/synthetic constraints. It does not
    accept a ``genuine=True`` argument, an evidence string, or caller-selected
    model/bundle aliases. It cannot prove process provenance by itself.
    """
    if not all(isinstance(item, Mapping) for item in (receipt, snapshot, assessment, result)):
        raise ExplanationRefusal("untrusted_provenance_material")
    if set(receipt) != _RECEIPT_KEYS:
        raise ExplanationRefusal("untrusted_provenance_material")
    _require(receipt["schema_version"] == _RECEIPT_SCHEMA_VERSION)
    _require(isinstance(receipt["scope_id"], str) and bool(receipt["scope_id"]))
    _require(isinstance(receipt["activation_commit_sha"], str) and _HEX40.fullmatch(receipt["activation_commit_sha"]) is not None)
    _require(receipt["panel_id"] == PANEL_ID)
    _require(receipt["panel_contract_sha256"] == PANEL_CONTRACT_SHA256)
    _require(receipt["ordered_feature_names"] == list(FEATURE_ORDER))
    _require(_is_sha256(receipt["normalized_inputs_sha256"]))
    _require(_is_sha256(receipt["envelope_sha256"]))
    _require(type(receipt["record_index"]) is int and receipt["record_index"] >= 0)
    _require(_is_uuid(receipt["assessment_id"]) and receipt["assessment_id"] == snapshot["assessment_id"])
    _require(_is_uuid(receipt["attempt_id"]))
    _require(_is_uuid(receipt["snapshot_id"]) and receipt["snapshot_id"] == snapshot["snapshot_id"])
    _require(type(receipt["generation"]) is int and receipt["generation"] >= 0)
    _require(_is_sha256(receipt["snapshot_sha256"]) and receipt["snapshot_sha256"] == snapshot["snapshot_sha256"])

    _require(snapshot["source_contract_version"] == SOURCE_CONTRACT_VERSION)
    _require(snapshot["source_kind"] in SOURCE_KINDS and snapshot["synthetic_demo"] is True)
    panel = snapshot["panel"]
    _require(
        isinstance(panel, Mapping)
        and panel["panel_id"] == PANEL_ID
        and panel["panel_version"] == PANEL_VERSION
        and panel["panel_contract_sha256"] == PANEL_CONTRACT_SHA256
    )
    _require(assessment["assessment_id"] == snapshot["assessment_id"])
    _require(assessment["snapshot_id"] == snapshot["snapshot_id"])
    _require(assessment["status"] in ("INFERENCE_SUCCEEDED", "PENDING_REVIEW"))
    _require(result["assessment_id"] == assessment["assessment_id"])
    _require(result["snapshot_id"] == snapshot["snapshot_id"])
    _require(_is_uuid(result["result_id"]))
    if assessment.get("current_result_id") is not None:
        _require(assessment["current_result_id"] == result["result_id"])
    _require(result["contract_version"] == RESULT_CONTRACT_VERSION)
    _require(result["panel_id"] == PANEL_ID and result["panel_version"] == PANEL_VERSION)
    _require(result["clinical_use_authorized"] is False)
    _require(result["serving_eligibility"] == RESEARCH_ONLY)
    _require(result["score_interpretation"] == SCORE_INTERPRETATION)
    _require(result["model_id"] == MODEL_ID)
    _require(result["model_version"] == MODEL_VERSION)
    _require(result["protocol_id"] == "CAI-D047-CLEVELAND-EXPLORATORY-V1")
    _require(result["execution_profile"] == EXECUTION_PROFILE)
    _require(result["bundle_dir_name"] == BUNDLE_DIR_NAME)

    fingerprint = hashlib.sha256(_canonical(dict(receipt))).hexdigest()
    return _issue_descriptor(
        GENUINE_EDUCATIONAL_INFERENCE,
        True,
        "trusted_D3_execution_receipt_and_persisted_result_boundary",
        receipt_fingerprint=fingerprint,
    )


def trusted_d4_educational_provenance(
    *,
    provenance: Mapping[str, Any],
    snapshot: Mapping[str, Any],
    assessment: Mapping[str, Any],
    result: Mapping[str, Any],
) -> EvidenceDescriptor:
    """Accept Arena 2's actual D4 completion provenance for the R2 seam.

    Arena 2's D4 worker keeps :class:`ExecutionProvenance` in the execution
    object and ``complete_educational`` persists the scientific mapping through
    the existing completion transaction. It does *not* produce the old D3
    receipt shape. This helper therefore requires a narrow D4 envelope captured
    by that trusted completion boundary, including the persisted ``result_id``
    and ``result_sha256`` after the exact result row was bound. It checks the
    envelope's exact keys and its assessment/snapshot/result bindings, but never
    creates a receipt and never derives provenance from source kind, model
    identity, a dictionary shape, or a caller label.

    The Arena 2 adapter must retain/transport this typed envelope from the
    completion path. Calling this helper with a freshly assembled read-time
    dictionary is not an authorization or provenance path; the descriptor is
    accepted only as a compatibility input after Arena 2's own D4 checks.
    """
    if not all(isinstance(item, Mapping) for item in (provenance, snapshot, assessment, result)):
        raise ExplanationRefusal("untrusted_d4_provenance")
    if set(provenance) != _D4_PROVENANCE_KEYS:
        raise ExplanationRefusal("untrusted_d4_provenance")
    required_snapshot = {
        "assessment_id", "snapshot_id", "snapshot_sha256", "panel",
        "source_contract_version", "source_kind", "synthetic_demo",
    }
    required_assessment = {
        "assessment_id", "snapshot_id", "status", "current_result_id",
    }
    required_result = {
        "contract_version", "result_id", "assessment_id", "snapshot_id",
        "panel_id", "panel_version", "serving_eligibility",
        "clinical_use_authorized", "score_interpretation", "result_sha256",
        "model_id", "model_version", "protocol_id", "execution_profile",
        "bundle_dir_name",
    }
    if not required_snapshot.issubset(snapshot):
        raise ExplanationRefusal("untrusted_d4_provenance")
    if not required_assessment.issubset(assessment):
        raise ExplanationRefusal("untrusted_d4_provenance")
    if not required_result.issubset(result):
        raise ExplanationRefusal("untrusted_d4_provenance")

    _require(provenance["schema_version"] == D4_PROVENANCE_SCHEMA_VERSION, "untrusted_d4_provenance")
    _require(_is_sha256(provenance["execution_id"]), "untrusted_d4_provenance")
    _require(_is_sha256(provenance["dispatched_request_sha256"]), "untrusted_d4_provenance")
    _require(
        provenance["dispatched_request_sha256"] == provenance["executed_request_sha256"],
        "d4_dispatch_execution_mismatch",
    )
    _require(_is_sha256(provenance["executed_request_sha256"]), "untrusted_d4_provenance")
    _require(_is_sha256(provenance["snapshot_sha256"]), "untrusted_d4_provenance")
    _require(_is_uuid(provenance["assessment_id"]), "untrusted_d4_provenance")
    _require(_is_uuid(provenance["attempt_id"]), "untrusted_d4_provenance")
    _require(_is_uuid(provenance["snapshot_id"]), "untrusted_d4_provenance")
    _require(type(provenance["generation"]) is int and provenance["generation"] >= 0, "untrusted_d4_provenance")
    _require(_is_sha256(provenance["fence_token_sha256"]), "untrusted_d4_provenance")
    for key in ("worker_id", "admission_deployment_id"):
        _require(isinstance(provenance[key], str) and bool(provenance[key]), "untrusted_d4_provenance")
    _require(provenance["admission_scope_id"] == D4_EDUCATIONAL_SCOPE, "d4_scope_mismatch")
    _require(_HEX40.fullmatch(provenance["reviewed_execution_commit_sha"]) is not None, "untrusted_d4_provenance")
    _require(_HEX40.fullmatch(provenance["reviewed_execution_tree_sha"]) is not None, "untrusted_d4_provenance")
    _require(_is_sha256(provenance["artifact_manifest_sha256"]), "untrusted_d4_provenance")
    _require(type(provenance["process_id"]) is int and provenance["process_id"] > 0, "untrusted_d4_provenance")
    _require(
        type(provenance["projected_at_monotonic_ns"]) is int
        and provenance["projected_at_monotonic_ns"] > 0,
        "untrusted_d4_provenance",
    )
    _require(_is_uuid(provenance["result_id"]), "untrusted_d4_provenance")
    _require(_is_sha256(provenance["result_sha256"]), "untrusted_d4_provenance")

    _require(provenance["assessment_id"] == snapshot["assessment_id"] == assessment["assessment_id"], "d4_assessment_binding_mismatch")
    _require(provenance["snapshot_id"] == snapshot["snapshot_id"] == assessment["snapshot_id"], "d4_snapshot_binding_mismatch")
    _require(provenance["snapshot_sha256"] == snapshot["snapshot_sha256"], "d4_snapshot_digest_mismatch")
    _require(provenance["result_id"] == result["result_id"], "d4_result_binding_mismatch")
    _require(provenance["result_sha256"] == result["result_sha256"], "d4_result_digest_mismatch")
    _require(result["assessment_id"] == assessment["assessment_id"], "d4_result_binding_mismatch")
    _require(result["snapshot_id"] == snapshot["snapshot_id"], "d4_result_binding_mismatch")
    _require(assessment["status"] in ("INFERENCE_SUCCEEDED", "PENDING_REVIEW"), "d4_result_status_mismatch")
    _require(assessment["current_result_id"] == result["result_id"], "d4_result_pointer_mismatch")
    _require(snapshot["source_contract_version"] == SOURCE_CONTRACT_VERSION, "d4_snapshot_contract_mismatch")
    _require(snapshot["source_kind"] in SOURCE_KINDS and snapshot["synthetic_demo"] is True, "d4_non_synthetic_source")
    panel = snapshot["panel"]
    _require(
        isinstance(panel, Mapping)
        and panel.get("panel_id") == PANEL_ID
        and panel.get("panel_version") == PANEL_VERSION
        and panel.get("panel_contract_sha256") == PANEL_CONTRACT_SHA256,
        "d4_panel_binding_mismatch",
    )
    _require(result["contract_version"] == RESULT_CONTRACT_VERSION, "d4_result_contract_mismatch")
    _require(result["panel_id"] == PANEL_ID and result["panel_version"] == PANEL_VERSION, "d4_result_panel_mismatch")
    _require(result["serving_eligibility"] == RESEARCH_ONLY and result["clinical_use_authorized"] is False, "d4_result_governance_mismatch")
    _require(result["score_interpretation"] == SCORE_INTERPRETATION, "d4_result_interpretation_mismatch")
    _require(result["model_id"] == MODEL_ID and result["model_version"] == MODEL_VERSION, "d4_result_identity_mismatch")
    _require(result["protocol_id"] == "CAI-D047-CLEVELAND-EXPLORATORY-V1", "d4_result_identity_mismatch")
    _require(result["execution_profile"] == EXECUTION_PROFILE and result["bundle_dir_name"] == BUNDLE_DIR_NAME, "d4_result_identity_mismatch")

    execution_fingerprint = hashlib.sha256(_canonical(dict(provenance))).hexdigest()
    binding_fingerprint = hashlib.sha256(
        _canonical(
            {
                "assessment_id": assessment["assessment_id"],
                "snapshot_id": snapshot["snapshot_id"],
                "snapshot_sha256": snapshot["snapshot_sha256"],
                "result_id": result["result_id"],
                "result_sha256": result["result_sha256"],
            }
        )
    ).hexdigest()
    return _issue_descriptor(
        GENUINE_EDUCATIONAL_INFERENCE,
        True,
        D4_PROVENANCE_BASIS,
        execution_fingerprint=execution_fingerprint,
        binding_fingerprint=binding_fingerprint,
    )


def _unverified() -> EvidenceDescriptor:
    return _issue_descriptor(
        UNVERIFIED_UPSTREAM_PROVENANCE,
        False,
        "no_trusted_upstream_provenance_supplied",
    )


def classify_provenance(value: Any) -> EvidenceDescriptor:
    """Accept only an issued descriptor; reject caller booleans/labels."""
    if value is None:
        return _unverified()
    if not isinstance(value, EvidenceDescriptor) or not value._is_issued():
        raise ExplanationRefusal("untrusted_provenance_material")
    if value is _FABRICATED:
        return value
    if (
        value.classification == GENUINE_EDUCATIONAL_INFERENCE
        and value.trusted_upstream is True
        and value.basis == "trusted_D3_execution_receipt_and_persisted_result_boundary"
        and value.source_ref is None
        and isinstance(value.receipt_fingerprint, str)
        and _SHA256.fullmatch(value.receipt_fingerprint) is not None
    ):
        return value
    if (
        value.classification == GENUINE_EDUCATIONAL_INFERENCE
        and value.trusted_upstream is True
        and value.basis == D4_PROVENANCE_BASIS
        and value.source_ref is None
        and value.receipt_fingerprint is None
        and isinstance(value.execution_fingerprint, str)
        and _SHA256.fullmatch(value.execution_fingerprint) is not None
        and isinstance(value.binding_fingerprint, str)
        and _SHA256.fullmatch(value.binding_fingerprint) is not None
    ):
        return value
    # REAL_CLINICAL_UNSUPPORTED and arbitrary/edited descriptor fields never
    # become an accepted evidence class.
    raise ExplanationRefusal("untrusted_provenance_material")


__all__ = [
    "EvidenceDescriptor",
    "FABRICATED_FIXTURE",
    "GENUINE_EDUCATIONAL_INFERENCE",
    "REAL_CLINICAL_UNSUPPORTED",
    "UNVERIFIED_UPSTREAM_PROVENANCE",
    "D4_EDUCATIONAL_SCOPE",
    "D4_PROVENANCE_BASIS",
    "D4_PROVENANCE_SCHEMA_VERSION",
    "classify_provenance",
    "fabricated_fixture_provenance",
    "trusted_d4_educational_provenance",
    "trusted_educational_provenance",
]
