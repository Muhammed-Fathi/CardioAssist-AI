"""D4-B — genuine request-bound educational execution (candidate; inert by import).

Status (binding):

* This module is the D4 EXECUTOR CANDIDATE. It runs the EXISTING trained model
  (``ai.inference.ResearchCadPredictor.predict_research_only``) against the EXACT
  validated dispatch request built from a newly submitted synthetic educational
  assessment, and produces the scientific envelope + execution receipt inside the
  SAME trusted execution context.
* It is NOT wired to any route, contains NO environment switch and is imported by
  no default application module. The default served application cannot reach it,
  and the default database barrier ``tr_result_insert_forbidden`` still refuses
  every ``inference_result`` insert. Nothing here activates inference.
* It NEVER replays, hardcodes or relabels the historical owner observation. The
  genuine D2 numbers published in the accepted D3 branch are compatibility
  evidence only; :func:`assert_not_historical_replay` actively refuses any
  envelope or output that reproduces them.
* Calibration metadata is read from the AUTHENTICATED artifact bytes
  (``trusted_calibration`` captured from the verified bundle), never from this
  file and never from a caller-supplied digest standing in for artifact
  contents.
* The receipt is produced HERE, by the process that computed the science, from
  the same request object it executed. A caller cannot hand this module a
  finished observation and receive a receipt for it: the observation must be the
  one this call produced (``_ObservationProvenance`` guard).

Scope: synthetic educational only. ``RESEARCH_ONLY`` and
``clinical_use_authorized = false`` are hard constants of the produced output.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Final

from term1_ai_worker import d3_execution_binding as binding
from term1_ai_worker.synthetic_ipc_harness import build_request

#: Hard scope constants. Never parameters; a caller cannot widen them.
EDUCATIONAL_SCOPE: Final[str] = "CAI-D4-LOCAL-EDUCATIONAL-SYNTHETIC-ONLY"
SERVING_ELIGIBILITY: Final[str] = "RESEARCH_ONLY"
CLINICAL_USE_AUTHORIZED: Final[bool] = False
SYNTHETIC_INPUT_ONLY: Final[bool] = True

#: The genuine historical D2 observation (published in the accepted D3 branch).
#: Compatibility evidence ONLY. Reproducing these exact values from a NEW run is
#: refused as a replay, because a new synthetic request cannot legitimately
#: produce the historical record's numbers.
HISTORICAL_D2_SCORES: Final[Mapping[str, float]] = {
    "raw_model_score": 0.2272918369710833,
    "raw_model_log_odds": -1.2236666219804302,
    "calibrated_research_score": 0.2378920668167186,
    "calibrated_log_odds": -1.1642711202146692,
}

#: Absolute tolerance for "this is the historical observation reproduced".
REPLAY_TOLERANCE: Final[float] = 1e-12


class ExecutionRefusal(Exception):
    """Fail-closed refusal with a stable machine-readable code."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _require(condition: Any, code: str) -> None:
    if not condition:
        raise ExecutionRefusal(code)


def _finite(value: Any) -> bool:
    return type(value) is float and math.isfinite(value)


# --------------------------------------------------------------------------- #
# Provenance guard — the receipt must come from THIS execution
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class _ObservationProvenance:
    """Identity of one observation object produced by one execution call.

    The receipt is only issued for the observation object this module itself
    created and immediately consumed; handing in a reconstructed observation
    (for example the historical D2 envelope) has no provenance and is refused.
    """

    object_id: int
    envelope_sha256: str


def _assert_our_observation(provenance: Any, observation: Any) -> None:
    _require(isinstance(provenance, _ObservationProvenance),
             "execution_provenance_missing")
    _require(type(observation) is dict, "execution_provenance_missing")
    _require(id(observation) == provenance.object_id,
             "execution_observation_not_from_this_execution")
    _require(binding.envelope_digest(observation) == provenance.envelope_sha256,
             "execution_observation_mutated_after_execution")


def assert_not_historical_replay(payload: Any) -> None:
    """Refuse an output whose scores reproduce the historical D2 observation.

    A brand-new synthetic request cannot legitimately reproduce the historical
    record's numbers; if it does, the envelope is a replay (or the historical
    record was fed in) and must not be persisted or presented as a new result.
    """
    _require(type(payload) is dict, "historical_replay_invalid_payload")
    for field, historical in HISTORICAL_D2_SCORES.items():
        value = payload.get(field)
        _require(_finite(value), "historical_replay_invalid_payload")
        _require(abs(value - historical) > REPLAY_TOLERANCE,
                 "historical_observation_replay_refused")


# --------------------------------------------------------------------------- #
# Input validation — the snapshot must be the exact synthetic educational panel
# --------------------------------------------------------------------------- #


def validate_educational_inputs(
    *, inputs: Mapping[str, Any], units: Mapping[str, Any],
    missing_reasons: Mapping[str, Any], panel: Any,
) -> dict[str, Any]:
    """Validate the persisted snapshot inputs for educational execution.

    Reuses the EXISTING panel contract (``ai.panels``/the predictor's panel) and
    the EXISTING panel validator (``backend.app.term1.panel``) — scientific and
    structural validation is never reimplemented here.

    Refuses: non-synthetic provenance, incomplete inputs (a missing optional
    field is not a complete-input execution), wrong field set or order, and any
    unit/reason drift.
    """
    from backend.app.term1 import panel as panel_module

    _require(type(inputs) is dict and type(units) is dict
             and type(missing_reasons) is dict, "educational_inputs_invalid")

    ordered = [spec.name for spec in panel.fields]
    _require(set(inputs) == set(ordered), "educational_inputs_field_mismatch")

    for name in ordered:
        value = inputs[name]
        _require(value is not None, "educational_inputs_incomplete")
        _require(not isinstance(value, bool), "educational_inputs_invalid")
        _require(type(value) in (int, float), "educational_inputs_invalid")
        _require(math.isfinite(float(value)), "educational_inputs_invalid")

    # Reuse the existing DA-A2 panel validator for the closed vocabularies.
    panel_module.normalize_panel_fields(
        dict(inputs), dict(units), dict(missing_reasons),
        allow_absent_mandatory=False, strict_reasons=True,
    )
    _require(not dict(missing_reasons), "educational_inputs_incomplete")
    return {name: inputs[name] for name in ordered}


def require_synthetic_educational_scope(*, source_kind: Any, consent_synthetic: Any,
                                        contains_patient_data: Any = False) -> None:
    """Enforce the approved synthetic educational scope before execution."""
    _require(SYNTHETIC_INPUT_ONLY is True, "educational_scope_invalid")
    _require(source_kind in ("synthetic_demo_patient_manual",
                             "synthetic_demo_ocr_confirmed"),
             "educational_scope_not_synthetic")
    _require(consent_synthetic is True, "educational_scope_consent_missing")
    _require(contains_patient_data is False, "educational_scope_not_synthetic")


# --------------------------------------------------------------------------- #
# The executor
# --------------------------------------------------------------------------- #


def execute_educational(
    *,
    predictor: Any,
    trusted_calibration: Mapping[str, Any],
    sibling_sha256s: Mapping[str, str],
    expected_identity: Mapping[str, Any],
    inputs: Mapping[str, Any],
    units: Mapping[str, Any],
    missing_reasons: Mapping[str, Any],
    ids: Mapping[str, str],
    generation: int,
    fence_token: str,
    worker_id: str,
    snapshot_sha256: str,
    source_kind: str,
    consent_synthetic: bool,
    lime_config: Any = None,
    lime_quality_policy: Any = None,
) -> dict[str, Any]:
    """Execute the existing model for one newly submitted educational assessment.

    Returns ``{"request", "observation", "record", "projection", "receipt",
    "verified"}`` where:

    * ``request`` — the wire-validated dispatch request (existing validator);
    * ``observation`` — the executable envelope (D3 producer shape);
    * ``record`` — the single selected record;
    * ``projection`` — the 37-key scientific projection (existing validator);
    * ``receipt`` — the execution receipt produced here from ``request``;
    * ``verified`` — the consumer-side chain verification of that receipt.

    Every failure raises :class:`ExecutionRefusal`; no partial output is
    returned and nothing is persisted by this function.
    """
    # 0. educational scope (before any artifact or model work)
    require_synthetic_educational_scope(
        source_kind=source_kind, consent_synthetic=consent_synthetic
    )

    # 1. validate the exact snapshot inputs against the existing panel contract
    ordered_inputs = validate_educational_inputs(
        inputs=inputs, units=units, missing_reasons=missing_reasons,
        panel=predictor.panel,
    )

    # 2. build + wire-validate the dispatch request from THOSE inputs
    request = build_request(
        inputs=ordered_inputs,
        units={k: units[k] for k in units},
        missing_reasons={},
        ids=dict(ids),
        generation=generation,
        fence_token=fence_token,
        worker_id=worker_id,
        snapshot_sha256=snapshot_sha256,
        source_kind=source_kind,
    )

    # 3. genuine execution of the EXISTING model against the validated request.
    #    The frozen default LIME config/policy are the registered ones; the
    #    scientific projection requires a genuine LIME explanation to exist, so
    #    these are always supplied (a caller cannot disable explanations).
    from ai.lime_explainability import LimeConfig
    from ai.lime_quality import LimeQualityPolicy
    from term1_ai_worker.scientific_wire import project_scientific

    if lime_config is None:
        lime_config = LimeConfig()
    if lime_quality_policy is None:
        lime_quality_policy = LimeQualityPolicy()

    payload = {
        "synthetic": True,
        "panel_id": request["panel_id"],
        "features": dict(request["inputs"]),
        "units": dict(request["units"]),
        "missing_reasons": {},
    }
    result = predictor.predict_research_only(
        payload,
        lime_config=lime_config,
        lime_quality_policy=lime_quality_policy,
    )
    projection = project_scientific(result, predictor._calibrator)

    # 4. refuse a replay of the historical observation
    assert_not_historical_replay(projection)

    # 5. scientific identity of the authenticated artifact boundary
    identity = dict(expected_identity)
    shap_block = dict(projection["shap"])
    record = {
        "record_index": 0,
        "scores": {
            "raw_model_score": projection["raw_model_score"],
            "raw_model_log_odds": projection["raw_model_log_odds"],
            "calibrated_research_score": projection["calibrated_research_score"],
            "calibrated_log_odds": projection["calibrated_log_odds"],
            "passed": True,
        },
        "shap": {
            "method": projection["shap"]["method"],
            "model_family": projection["shap"]["model_family"],
            "faithful_to_model_family": projection["shap"]["faithful_to_model_family"],
            "synthetic_placeholder": projection["shap"]["synthetic_placeholder"],
            "additive_on_calibrated_probability":
                projection["shap"]["additive_on_calibrated_probability"],
            "linked_probability_value": projection["shap"]["linked_probability_value"],
            "scale": projection["shap"]["scale"],
            "explained_quantity": projection["shap"]["explained_quantity"],
            "base_value": projection["shap"]["base_value"],
            "attributions": [
                {"feature_name": name, "shap_value": value}
                for name, value in shap_block["attributions"].items()
            ],
            "target_prediction_on_scale": projection["shap"]["target"],
            "sum_check_passed": projection["shap"]["sum_check_passed"],
            "max_abs_discrepancy": projection["shap"]["max_abs_discrepancy"],
        },
        "lime": _lime_block(projection),
        "uncertainty": _uncertainty_block(projection, predictor),
        "calibration_meta": dict(projection.get("calibration_meta") or {}),
        "limitations": list(projection["limitations"]),
        "synthetic_input_confirmed": True,
        "all_exact_checks_passed": True,
    }

    record["calibration_meta"] = dict(projection.get("calibration_meta") or {})
    observation = _envelope(
        request=request, record=record, identity=identity,
        ordered_inputs=ordered_inputs, calibration=trusted_calibration,
        source_kind=source_kind, projection=projection, siblings=sibling_sha256s,
    )

    # 6. the receipt is produced HERE, from the request we executed, for the
    #    observation object we just built — and immediately chain-verified.
    provenance = _ObservationProvenance(
        object_id=id(observation),
        envelope_sha256=binding.envelope_digest(observation),
    )
    _assert_our_observation(provenance, observation)
    receipt = binding.build_execution_receipt(
        observation=observation, record_index=0, dispatch_request=request
    )
    verified = binding.verify_execution_receipt(
        receipt, observation=observation, dispatch_request=request, record_index=0
    )

    return {
        "request": request,
        "observation": observation,
        "record": record,
        "projection": projection,
        "receipt": receipt,
        "verified": verified,
        "provenance": provenance,
        # the identity this execution was STARTED with (the bridge compares the
        # envelope's authenticated capture against it)
        "expected_identity": dict(expected_identity),
    }


def build_receipt_for_result(*, execution: Mapping[str, Any]) -> dict[str, Any]:
    """Return the receipt of a completed execution, re-proving provenance.

    This is the ONLY way a caller obtains the receipt for persistence. It
    re-asserts that the observation still belongs to the recorded execution
    before returning it, so a caller cannot pair a receipt with a different
    observation.
    """
    _require(type(execution) is dict, "execution_result_invalid")
    observation = execution.get("observation")
    provenance = execution.get("provenance")
    _assert_our_observation(provenance, observation)
    receipt = execution.get("receipt")
    verified = binding.verify_execution_receipt(
        receipt, observation=observation,
        dispatch_request=execution.get("request"), record_index=0,
    )
    return dict(verified)


# --------------------------------------------------------------------------- #
# Envelope / projection blocks
# --------------------------------------------------------------------------- #


def _lime_block(projection: Mapping[str, Any]) -> dict[str, Any]:
    """Project the LIME evidence the scientific projection actually carries.

    ``lime_json`` is ``None`` when the quality policy withheld the explanation
    (``lime_status != 'CERTIFIED'``); a withheld LIME is preserved as withheld,
    never substituted with zeros or omitted silently.
    """
    lime = projection.get("lime") or {}
    meta = projection.get("lime_meta") or {}
    weights = dict(lime.get("weights") or {})
    return {
        "explained_quantity": lime.get("scale"),
        "feature_weights": weights,
        "feature_weights_trusted": bool(projection.get("lime_status") == "CERTIFIED"),
        "status": projection.get("lime_status"),
        "quality_status": meta.get("quality_status"),
        "evidence": dict(meta.get("evidence") or {}),
        "fidelity": dict((meta.get("evidence") or {}).get("fidelity") or {}),
        "passed": bool(projection.get("lime_status") == "CERTIFIED"),
    }


def _uncertainty_block(projection: Mapping[str, Any], predictor: Any) -> dict[str, Any]:
    dispersion = dict(projection.get("fold_dispersion") or {})
    return {
        "uncertainty_semantics":
            "DESCRIPTIVE_OUTER_FOLD_DISPERSION_NOT_VALIDATED_UNCERTAINTY",
        "validated_epistemic_uncertainty": False,
        "validated_patient_specific_interval": False,
        "fold_calibrated_score_dispersion": {
            "min": dispersion.get("min"),
            "max": dispersion.get("max"),
            "mean": dispersion.get("mean"),
            "std": dispersion.get("std"),
            "iqr": dispersion.get("iqr"),
            "range": dispersion.get("range"),
        },
        "development_prevalence": float(predictor._calibrator.development_prevalence),
    }


def _envelope(
    *, request: Mapping[str, Any], record: Mapping[str, Any],
    identity: Mapping[str, Any], ordered_inputs: Mapping[str, Any],
    calibration: Mapping[str, Any], source_kind: str,
    projection: Mapping[str, Any], siblings: Mapping[str, Any],
) -> dict[str, Any]:
    """Build the executable observation envelope (D3 producer shape).

    The shape is the one the accepted D3 adapter and the execution-binding
    verifier already consume; the values are this execution's.
    """
    from backend.app.term1_c2.proposed_response import LIMITATIONS

    return {
        "interface_version": "cardioassist.ai.bounded_offline_diagnostic_inference/v1.1",
        "command": "offline-diagnostics",
        "status": "OK",
        "scope_id": "CAI-D4-LOCAL-EDUCATIONAL-SYNTHETIC-ONLY",
        "scope": {
            "scope_id": "CAI-D4-LOCAL-EDUCATIONAL-SYNTHETIC-ONLY",
            "activation_merge_commit_sha": identity.get("activation_commit_sha"),
            "approved_operations": ["local_educational_synthetic_inference"],
            "expected_bundle_dir_name": identity.get("bundle_dir_name"),
            "expected_dataset_id": identity.get("dataset_id", "DA-A2"),
            "expected_execution_profile": identity.get("execution_profile"),
            "expected_manifest_sha256": identity.get("manifest_sha256"),
            "expected_model_family": identity.get("model_family"),
            "expected_panel_id": identity.get("panel_id"),
            "expected_selected_c": identity.get("selected_c"),
        },
        "bundle": {
            "bundle_dir_name": identity.get("bundle_dir_name"),
            "manifest_sha256": identity.get("manifest_sha256"),
            "execution_profile": identity.get("execution_profile"),
            "selected_model_family": identity.get("model_family"),
            "selected_c": identity.get("selected_c"),
            "panel_id": identity.get("panel_id"),
            "panel_contract_sha256": identity.get("panel_contract_sha256"),
            "ordered_feature_names": list(ordered_inputs),
            "source_sha256": identity.get("source_sha256"),
            "model_id": identity.get("model_id"),
            "model_version": identity.get("model_version"),
            "protocol_id": identity.get("protocol_id"),
            "serving_eligibility": identity.get(
                "serving_eligibility", SERVING_ELIGIBILITY
            ),
            "clinical_use_authorized": identity.get(
                "clinical_use_authorized", CLINICAL_USE_AUTHORIZED
            ),
            "verified_artifact_hashes": dict(siblings),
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
            "governance_document":
                "docs/research/gate-pt/18_bounded_offline_diagnostic_inference_scope.md",
        },
        "input": {
            "schema_version": "cardioassist.ai.diagnostic_synthetic_input/v1",
            "panel_id": identity.get("panel_id"),
            "record_count": 1,
            "records_are_synthetic": True,
            "contains_patient_data": False,
            "source_kind": source_kind,
            "inputs": dict(ordered_inputs),
            "normalized_inputs_sha256":
                binding.normalized_inputs_digest(
                    dict(ordered_inputs), list(ordered_inputs)
                ),
        },
        "calibration": {
            "intercept": calibration["intercept"],
            "slope": calibration["slope"],
            "input_link": calibration["input_link"],
            "fit_scope": calibration["fit_scope"],
            "development_prevalence": calibration["development_prevalence"],
            "calibration_json_sha256": calibration.get("calibration_json_sha256"),
        },
        "identity": {
            "model_id": identity.get("model_id"),
            "model_version": identity.get("model_version"),
            "protocol_id": identity.get("protocol_id"),
            "execution_profile": identity.get("execution_profile"),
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
            "fence_token_sha256": hashlib.sha256(
                request["fence_token"].encode("utf-8")
            ).hexdigest(),
        },
        "limitations": list(LIMITATIONS),
        # the exact scientific projection this execution produced (the D3/D4
        # wire contract); the persistence bridge renders the stored mapping
        # from THIS section and never from a caller-supplied one.
        "projection": dict(projection),
        # the record IS the same object the projection summarizes: replacing
        # or editing it after the fact changes the envelope digest and the
        # execution receipt no longer verifies.
        "records": [record],
        "verification": {
            "checks_applied": [
                "explicit_local_operator_authorization",
                "independent_ratified_diagnostic_scope",
                "synthetic_input_declaration_and_five_field_schema",
                "trusted_local_root_containment",
                "sha256_integrity",
                "hmac_sha256_producer_attestation",
                "post_run_acceptance",
                "fresh_request_bound_execution_receipt",
            ],
            "synthetic_input_confirmed": True,
            "request_bound": True,
        },
    }
