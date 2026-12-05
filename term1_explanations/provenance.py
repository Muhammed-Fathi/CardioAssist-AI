"""Typed evidence classification for the IBEE presentation boundary.

A plain JSON boolean, string, or label is never evidence that inference ran.
Absent evidence is ``UNVERIFIED_UPSTREAM_PROVENANCE``. The committed fixture
has one fixed, non-operational descriptor and a separate synthetic artifact
identity. A genuine educational descriptor can be issued only by the helper
that consumes the existing D3 receipt/result boundary; the helper does not
replace D3 receipt verification or authorization infrastructure.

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
) -> EvidenceDescriptor:
    descriptor = EvidenceDescriptor(
        classification=classification,
        trusted_upstream=trusted_upstream,
        basis=basis,
        source_ref=source_ref,
        receipt_fingerprint=receipt_fingerprint,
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
    _require(result["model_id"] == "cai_real_da-a2_da_a2_resting_v1")
    _require(result["model_version"] == "0.2.0")
    _require(result["protocol_id"] == "CAI-D047-CLEVELAND-EXPLORATORY-V1")
    _require(result["execution_profile"] == "CLEVELAND_D047_FROZEN_V1")
    _require(result["bundle_dir_name"] == "cai_real_cleveland_d047_20261027T070610Z_deffa577")

    fingerprint = hashlib.sha256(_canonical(dict(receipt))).hexdigest()
    return _issue_descriptor(
        GENUINE_EDUCATIONAL_INFERENCE,
        True,
        "trusted_D3_execution_receipt_and_persisted_result_boundary",
        receipt_fingerprint=fingerprint,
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
    # REAL_CLINICAL_UNSUPPORTED and arbitrary/edited descriptor fields never
    # become an accepted evidence class.
    raise ExplanationRefusal("untrusted_provenance_material")


__all__ = [
    "EvidenceDescriptor",
    "FABRICATED_FIXTURE",
    "GENUINE_EDUCATIONAL_INFERENCE",
    "REAL_CLINICAL_UNSUPPORTED",
    "UNVERIFIED_UPSTREAM_PROVENANCE",
    "classify_provenance",
    "fabricated_fixture_provenance",
    "trusted_educational_provenance",
]
