"""D4-R1 F03 — the authorized isolated educational executor (real-artifact path).

This is the executor the application dispatch actually calls. It differs from the
D4-B executor in exactly the ways Central required:

* it executes against an **admitted real artifact** (F01) rather than a synthetic
  fixture package;
* it takes the request from the **persisted application state** (F03 dispatch
  binding) rather than from caller-supplied inputs;
* freshness is established by **provenance** (an in-process ledger over the live
  result object) rather than by refusing numerical coincidence with the
  historical observation;
* it is reachable only from the worker process, which the FastAPI application
  reaches over the existing authenticated loopback IPC — ML dependencies never
  load inside the application process.

Everything else is unchanged on purpose: the scientific projection, the 37-key
stored contract, the SHAP scale/tolerances, the LIME quality/suppression
semantics and the execution receipt all still come from the accepted code.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Final

from term1_ai_worker.d4r1_dispatch_binding import DispatchBinding
from term1_ai_worker.d4r1_execution_provenance import (
    LEDGER,
    ExecutionProvenance,
    ProvenanceRefused,
    assert_not_historical_projection,
    canonical_request_sha256,
)

#: Educational scope, permanently pinned. Nothing here can widen it.
SCOPE_ID: Final[str] = "CAI-D4R1-LOCAL-EDUCATIONAL-SYNTHETIC-ONLY"
SERVING_ELIGIBILITY: Final[str] = "RESEARCH_ONLY"
CLINICAL_USE_AUTHORIZED: Final[bool] = False

#: The single clinical record a bounded educational dispatch executes. Fixed at
#: zero because one dispatch carries exactly one synthetic record; the value is
#: named rather than inlined so the receipt's ``record_index`` is unambiguous.
RECORD_INDEX: Final[int] = 0


class EducationalExecutionRefused(Exception):
    """Fail-closed refusal with a stable code."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _require(condition: Any, code: str) -> None:
    if not condition:
        raise EducationalExecutionRefused(code)


@dataclass(frozen=True)
class EducationalExecution:
    """One genuine execution, kept together with its provenance."""

    binding: DispatchBinding
    result: Any
    projection: Mapping[str, Any]
    envelope: Mapping[str, Any]
    provenance: ExecutionProvenance
    artifact_identity: Mapping[str, Any]
    trusted_calibration: Mapping[str, Any]
    sibling_sha256s: Mapping[str, Any]
    #: D4-R3-R1: the governance projection authenticated alongside the identity.
    #: It is carried here, not merged into ``artifact_identity``: the eleven-key
    #: identity stays the pinned surface, and the completion bridge re-renders the
    #: governance onto the wire from this field.
    #: REQUIRED, with no default: an execution that does not carry the
    #: authenticated governance cannot exist, so there is nothing to default.
    artifact_governance: Mapping[str, Any]
    #: D5-D §2: the D3 execution receipt for THIS execution, built here in the
    #: process that computed the science, from this execution's own envelope and
    #: the request it actually executed. REQUIRED and with no default: an
    #: execution that cannot produce a receipt must not exist, because a result
    #: completed from it could never carry durable verified provenance.
    receipt: Mapping[str, Any]

    @property
    def request(self) -> dict[str, Any]:
        return self.binding.request


def _require_activation(activation: Any) -> None:
    """The mandatory revision-bound durable gate (D4-R2 F01)."""
    _require(activation is not None, "activation_required")
    _require(callable(getattr(activation, "assert_active", None)),
             "activation_invalid")
    _require(getattr(activation, "is_revision_bound", False) is True,
             "activation_not_revision_bound")
    activation.assert_active()


def execute_educational_from_binding(
    *,
    binding: DispatchBinding,
    admitted: Any,
    activation: Any,
    lime_config: Any = None,
    lime_quality_policy: Any = None,
) -> EducationalExecution:
    """Execute the dispatched request against the admitted artifact.

    No artifact loading happens here: F01 already authenticated and loaded the
    artifact, and this function re-checks the activation gate before use. A
    caller cannot pass a different predictor — the predictor comes from the
    admitted artifact object, which cannot be constructed without a full
    verification.
    """
    from term1_ai_worker.d4r1_educational_admission import AdmittedArtifact

    _require(type(admitted) is AdmittedArtifact, "admitted_artifact_required")
    _require(type(binding) is DispatchBinding, "dispatch_binding_required")

    predictor = admitted.predictor
    _require(predictor is not None, "artifact_predictor_unavailable")

    # authorization: re-read the durable gate immediately before execution.
    # D4-R2 F01: mandatory and revision-bound — there is no unauthenticated path
    # through this function.
    _require_activation(activation)

    # the record is EXACTLY the persisted, immutable snapshot's record
    _require(binding.inputs == binding.request["inputs"], "binding_inputs_inconsistent")
    _require(binding.missing_reasons == binding.request["missing_reasons"],
             "binding_missing_reasons_inconsistent")

    payload = {
        "synthetic": True,
        "panel_id": binding.request["panel_id"],
        "features": dict(binding.inputs),
        "units": dict(binding.units),
        "missing_reasons": dict(binding.missing_reasons),
    }
    from ai.lime_explainability import LimeConfig
    from ai.lime_quality import LimeQualityPolicy
    from ai.panels import validate_clinical_record

    validated = validate_clinical_record(
        payload, predictor.panel, require_synthetic=True
    )
    _require(not validated.missing_fields_with_reason,
             "educational_optional_field_missing")

    result = predictor.predict_research_only(
        payload,
        lime_config=lime_config or LimeConfig(),
        lime_quality_policy=lime_quality_policy or LimeQualityPolicy(),
    )

    from term1_ai_worker.scientific_wire import project_scientific

    projection = project_scientific(result, predictor._calibrator)

    # structural (not numerical) admissibility + provenance observation
    assert_not_historical_projection(projection)
    executed_request = _executed_request(binding, projection)
    provenance = LEDGER.observe(
        result=result,
        projection=projection,
        dispatched_request=binding.request,
        executed_request=executed_request,
        admission=admitted.admission,
        artifact_manifest_sha256=admitted.authenticated_identity["manifest_sha256"],
    )

    envelope = _build_envelope(
        binding=binding, admitted=admitted, projection=projection,
        provenance=provenance,
    )

    # D5-D §2: build the D3 execution receipt HERE, in the process that computed
    # the science, from THIS execution's envelope and the request it executed.
    # The binding module's own consumer-side verifier then proves the chain
    # before the receipt is allowed to leave this function, so a receipt can
    # never be paired with an envelope or request it does not describe.
    from term1_ai_worker.d3_execution_binding import (
        build_execution_receipt,
        verify_execution_receipt,
    )

    receipt = build_execution_receipt(
        observation=envelope,
        record_index=RECORD_INDEX,
        dispatch_request=binding.request,
    )
    verify_execution_receipt(
        receipt,
        observation=envelope,
        dispatch_request=binding.request,
        record_index=RECORD_INDEX,
    )

    # authorization: a revocation mid-execution must not yield a usable result
    _require_activation(activation)

    return EducationalExecution(
        binding=binding,
        result=result,
        projection=projection,
        envelope=envelope,
        provenance=provenance,
        artifact_identity=admitted.authenticated_identity,
        trusted_calibration=admitted.trusted_calibration,
        sibling_sha256s=admitted.sibling_sha256s,
        artifact_governance=_required_governance(admitted),
        receipt=receipt,
    )


def _required_governance(admitted: Any) -> Any:
    """The authenticated governance carried from the admitted artifact.

    D4-R3-R1: the completion bridge renders ``serving_eligibility`` and
    ``clinical_use_authorized`` onto the wire, and those values exist ONLY in the
    admitted artifact's governance projection. Dropping them here is what broke
    the genuine completion path, so an artifact without them refuses at the
    execution boundary instead of failing later inside the bridge.
    """
    governance = getattr(admitted, "authenticated_governance", None)
    _require(
        isinstance(governance, Mapping) and bool(governance),
        "artifact_governance_unavailable",
    )
    for key in ("serving_eligibility", "clinical_use_authorized"):
        _require(key in governance, f"artifact_governance_missing:{key}")
    return governance


def _executed_request(
    binding: DispatchBinding, projection: Mapping[str, Any]
) -> dict[str, Any]:
    """The request this process actually executed (rebuilt from the binding).

    Rebuilt rather than reused so a mutated ``binding.request`` after dispatch
    is detected: the digest must still equal the dispatch digest recorded in
    provenance.
    """
    executed = dict(binding.request)
    _require(canonical_request_sha256(executed) == binding.request_sha256(),
             "executed_request_differs_from_binding")
    return executed


def _build_envelope(
    *,
    binding: DispatchBinding,
    admitted: Any,
    projection: Mapping[str, Any],
    provenance: ExecutionProvenance,
) -> dict[str, Any]:
    """The executable observation envelope for THIS execution."""
    from backend.app.term1_c2.proposed_response import LIMITATIONS
    from term1_ai_worker.d3_execution_binding import normalized_inputs_digest

    request = binding.request
    identity = admitted.authenticated_identity
    record = _record_from_projection(projection)

    return {
        "interface_version": (
            "cardioassist.ai.bounded_offline_diagnostic_inference/v1.1"
        ),
        "command": "offline-diagnostics",
        "status": "OK",
        "scope_id": SCOPE_ID,
        "scope": {
            "scope_id": SCOPE_ID,
            "activation_merge_commit_sha": admitted.admission.reviewed_execution_commit_sha,
            "deployment_id": admitted.admission.deployment_id,
            "approved_operations": ["local_educational_synthetic_inference"],
            "expected_bundle_dir_name": identity["bundle_dir_name"],
            "expected_dataset_id": "DA-A2",
            "expected_execution_profile": identity["execution_profile"],
            "expected_manifest_sha256": identity["manifest_sha256"],
            "expected_model_id": identity["model_id"],
            "expected_model_version": identity["model_version"],
            "expected_model_family": "l2_logistic_regression",
            "expected_panel_id": request["panel_id"],
            "expected_selected_c": 10.0,
        },
        "bundle": {
            "bundle_dir_name": identity["bundle_dir_name"],
            "manifest_sha256": identity["manifest_sha256"],
            "source_sha256": identity["source_sha256"],
            "model_id": identity["model_id"],
            "model_version": identity["model_version"],
            "protocol_id": identity["protocol_id"],
            "execution_profile": identity["execution_profile"],
            "selected_model_family": "l2_logistic_regression",
            "selected_c": 10.0,
            "panel_id": request["panel_id"],
            "panel_contract_sha256": request["panel_contract_sha256"],
            "ordered_feature_names": ["age", "sex", "cp", "trestbps", "restecg"],
            "serving_eligibility": SERVING_ELIGIBILITY,
            "clinical_use_authorized": CLINICAL_USE_AUTHORIZED,
            "verified_artifact_hashes": dict(admitted.sibling_sha256s),
            "producer_authenticated": True,
            "post_run_acceptance_verified": True,
            "quarantine_marker_absent": True,
        },
        "governance": {
            "approved_for_serving": False,
            "clinical_use_authorized": CLINICAL_USE_AUTHORIZED,
            "serving_eligibility": SERVING_ELIGIBILITY,
            "supervisor_signoff_claimed": False,
            "gate_pt_p1": "PENDING",
            "gate_pt_p3": "CLOSED",
        },
        "input": {
            "schema_version": "cardioassist.ai.diagnostic_synthetic_input/v1",
            "panel_id": request["panel_id"],
            "record_count": 1,
            "records_are_synthetic": True,
            "contains_patient_data": False,
            "source_kind": request["source_kind"],
            "inputs": dict(binding.inputs),
            "normalized_inputs_sha256": normalized_inputs_digest(
                dict(binding.inputs), ["age", "sex", "cp", "trestbps", "restecg"]
            ),
        },
        "calibration": dict(admitted.trusted_calibration),
        "identity": {
            "model_id": identity["model_id"],
            "model_version": identity["model_version"],
            "protocol_id": identity["protocol_id"],
            "execution_profile": identity["execution_profile"],
        },
        "binding": {
            "assessment_id": request["assessment_id"],
            "attempt_id": request["attempt_id"],
            "snapshot_id": request["snapshot_id"],
            "generation": request["generation"],
            "snapshot_sha256": request["snapshot_sha256"],
            "schema_version": request["schema_version"],
            "panel_id": request["panel_id"],
            "panel_version": request["panel_version"],
            "panel_contract_sha256": request["panel_contract_sha256"],
            "source_contract_version": request["source_contract_version"],
            "source_kind": request["source_kind"],
            "worker_id": request["worker_id"],
            "fence_token_sha256": provenance.fence_token_sha256,
            "dispatched_request_sha256": provenance.dispatched_request_sha256,
        },
        "limitations": list(LIMITATIONS),
        "projection": dict(projection),
        "records": [record],
        "provenance": provenance.as_dict(),
        "verification": {
            "checks_applied": [
                "explicit_owner_educational_admission",
                "durable_activation_gate",
                "approved_real_artifact_identity_pins",
                "trusted_local_containment_and_acl",
                "hmac_sha256_producer_attestation",
                "post_run_acceptance",
                "quarantine_marker_absent",
                "authenticated_byte_capture",
                "persisted_dispatch_binding",
                "in_process_execution_provenance",
            ],
            "synthetic_input_confirmed": True,
            "request_bound": True,
        },
    }


def _record_from_projection(projection: Mapping[str, Any]) -> dict[str, Any]:
    shap = dict(projection["shap"])
    return {
        "record_index": 0,
        "scores": {
            "raw_model_score": projection["raw_model_score"],
            "raw_model_log_odds": projection["raw_model_log_odds"],
            "calibrated_research_score": projection["calibrated_research_score"],
            "calibrated_log_odds": projection["calibrated_log_odds"],
            "passed": True,
        },
        "shap": {
            "method": shap["method"],
            "model_family": shap["model_family"],
            "faithful_to_model_family": shap["faithful_to_model_family"],
            "synthetic_placeholder": shap["synthetic_placeholder"],
            "additive_on_calibrated_probability":
                shap["additive_on_calibrated_probability"],
            "linked_probability_value": shap["linked_probability_value"],
            "scale": shap["scale"],
            "explained_quantity": shap["explained_quantity"],
            "base_value": shap["base_value"],
            "attributions": [
                {"feature_name": name, "shap_value": value}
                for name, value in shap["attributions"].items()
            ],
            "target_prediction_on_scale": shap["target"],
            "sum_check_passed": shap["sum_check_passed"],
            "max_abs_discrepancy": shap["max_abs_discrepancy"],
        },
        "lime": {
            "status": projection["lime_status"],
            "explained_quantity": (projection.get("lime") or {}).get("scale"),
            "feature_weights": dict((projection.get("lime") or {}).get("weights") or {}),
            "quality_status": (projection.get("lime_meta") or {}).get("quality_status"),
            "evidence": dict((projection.get("lime_meta") or {}).get("evidence") or {}),
        },
        "uncertainty": {
            "fold_calibrated_score_dispersion": dict(projection["fold_dispersion"]),
        },
        "calibration_meta": dict(projection["calibration_meta"]),
        "limitations": list(projection["limitations"]),
    }


def assert_finite_scores(projection: Mapping[str, Any]) -> None:
    """A persisted result must never carry a NaN/Inf score."""
    for key in ("raw_model_score", "raw_model_log_odds",
                "calibrated_research_score", "calibrated_log_odds"):
        value = projection.get(key)
        _require(isinstance(value, (int, float)) and math.isfinite(value),
                 f"non_finite_score:{key}")
        _require(0.0 <= projection["raw_model_score"] <= 1.0
                 and 0.0 <= projection["calibrated_research_score"] <= 1.0,
                 "score_out_of_range")


def projection_summary(execution: EducationalExecution) -> dict[str, Any]:
    """Compact, non-sensitive summary for the worker's response and logs."""
    projection = execution.projection
    return {
        "raw_model_score": projection["raw_model_score"],
        "raw_model_log_odds": projection["raw_model_log_odds"],
        "calibrated_research_score": projection["calibrated_research_score"],
        "calibrated_log_odds": projection["calibrated_log_odds"],
        "shap_sum_check_passed": projection["shap"]["sum_check_passed"],
        "shap_max_abs_discrepancy": projection["shap"]["max_abs_discrepancy"],
        "lime_status": projection["lime_status"],
        "serving_eligibility": SERVING_ELIGIBILITY,
        "clinical_use_authorized": CLINICAL_USE_AUTHORIZED,
        "execution_id": execution.provenance.execution_id,
    }


def envelope_digest(envelope: Mapping[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(
            dict(envelope), sort_keys=True, separators=(",", ":"),
            ensure_ascii=True, allow_nan=False,
        ).encode("utf-8")
    ).hexdigest()


__all__ = [
    "CLINICAL_USE_AUTHORIZED",
    "SCOPE_ID",
    "SERVING_ELIGIBILITY",
    "EducationalExecution",
    "EducationalExecutionRefused",
    "ProvenanceRefused",
    "assert_finite_scores",
    "envelope_digest",
    "execute_educational_from_binding",
    "projection_summary",
]
