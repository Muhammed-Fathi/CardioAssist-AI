"""Deterministic bilingual explanation transformation for the Term 1 prototype.

The engine consumes a deliberately small presentation-input mapping. It validates
its binding and scientific shapes, then emits an allowlisted doctor projection
or a status-only patient projection. It never performs authorization, inference,
model loading, persistence, network access, or translation of caller-authored
free text.
"""
from __future__ import annotations

import copy
import json
import math
import re
from collections.abc import Mapping
from typing import Any

from .constants import (
    ASSESSMENT_STATUSES,
    BUNDLE_DIR_NAME,
    CATEGORICAL_FEATURES,
    CODES,
    DIRECTION_BY_LANGUAGE,
    EXECUTION_PROFILE,
    FEATURE_ORDER,
    KNOWLEDGE_BASE_VERSION,
    LANGUAGES,
    LIME_CERTIFIED,
    LIME_QUALITY_ACCEPTED,
    LIME_WITHHELD,
    MODEL_ID,
    MODEL_VERSION,
    NUMERIC_FEATURES,
    OPTIONAL_FEATURES,
    PANEL_CONTRACT_SHA256,
    PANEL_ID,
    PANEL_VERSION,
    PROTOCOL_ID,
    PROVENANCE_BY_SOURCE_KIND,
    PROVENANCE_MANUAL,
    RESULT_CONTRACT_VERSION,
    RESULT_READY_STATUSES,
    RESEARCH_ONLY,
    REVIEW_STATES,
    SCORE_INTERPRETATION,
    SHAP_EXPLAINED_QUANTITY,
    SHAP_SCALE,
    SOURCE_CONTRACT_VERSION,
    SOURCE_KINDS,
    LIMITATIONS,
    MESSAGE_CATALOG_VERSION,
    PRESENTATION_SCHEMA_VERSION,
    MISSING_REASONS,
    UNITS,
)
from .errors import ExplanationRefusal
from .knowledge_base import get_feature
from .messages import message
from .provenance import (
    EvidenceDescriptor,
    FABRICATED_FIXTURE,
    UNVERIFIED_UPSTREAM_PROVENANCE,
    classify_provenance,
)

_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_HEX40 = re.compile(r"^[0-9a-f]{40}$")
_TINY_SHAP = 1e-8

_SNAPSHOT_REQUIRED = frozenset(
    {
        "assessment_id",
        "snapshot_id",
        "snapshot_sha256",
        "panel",
        "source_contract_version",
        "source_kind",
        "synthetic_demo",
        "inputs",
        "units",
        "missing_reasons",
        "provenance",
    }
)
_ASSESSMENT_REQUIRED = frozenset(
    {"assessment_id", "snapshot_id", "status", "reason_code", "review_state", "review_version"}
)
_RESULT_KEYS = frozenset(
    {
        "contract_version",
        "result_id",
        "assessment_id",
        "snapshot_id",
        "panel_id",
        "panel_version",
        "serving_eligibility",
        "clinical_use_authorized",
        "score_interpretation",
        "raw_model_score",
        "raw_model_log_odds",
        "calibrated_research_score",
        "calibrated_log_odds",
        "calibration_meta",
        "shap",
        "lime_status",
        "lime",
        "lime_meta",
        "fold_dispersion",
        "limitations",
        "result_sha256",
        "published_at",
        "model_id",
        "model_version",
        "protocol_id",
        "execution_profile",
        "bundle_dir_name",
    }
)
_SHAP_KEYS = frozenset(
    {
        "method",
        "model_family",
        "faithful_to_model_family",
        "synthetic_placeholder",
        "additive_on_calibrated_probability",
        "linked_probability_value",
        "scale",
        "explained_quantity",
        "base_value",
        "attributions",
        "target",
        "sum_check_passed",
        "max_abs_discrepancy",
    }
)
_CALIBRATION_KEYS = frozenset(
    {"intercept", "slope", "input_link", "fit_scope", "development_prevalence"}
)
_LIME_META_KEYS = frozenset({"quality_status", "evidence"})
_FOLD_KEYS = frozenset({"min", "max", "mean", "std"})
_ALLOWED_REASON_CODES = frozenset(
    {
        None,
        "real_ai_not_authorized",
        "authorization_withdrawn",
        "optional_panel_field_missing",
        "lease_expired",
        "worker_error",
        "malformed_worker_response",
        "artifact_integrity_failed",
    }
)
_ALLOWED_QUALITY_FIELDS = frozenset(
    {
        "schema_version",
        "policy_version",
        "policy_sha256",
        "quality_status",
        "weighted_r2",
        "holdout_weighted_r2",
        "local_fidelity_abs_error",
        "local_fidelity_relative_error",
        "local_fidelity_error_in_neighborhood_sigma",
        "neighborhood_output_weighted_sd",
        "n_effective_samples",
        "design_condition_number",
        "holdout_rows",
        "num_perturbations",
        "model_rows_scored",
        "top_k",
        "pairwise_spearman",
        "sign_agreement_fraction",
        "top_k_overlap_fraction",
        "stability_seeds",
        "warnings",
        "criteria",
        "dimensions",
    }
)


def _fail(code: str) -> None:
    raise ExplanationRefusal(code)


def _mapping(value: Any, code: str = "malformed_presentation_input") -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        _fail(code)
    return value


def _keys(value: Mapping[str, Any], required: frozenset[str], allowed: frozenset[str], code: str) -> None:
    if not required.issubset(value) or not set(value).issubset(allowed):
        _fail(code)


def _finite(value: Any, code: str = "nonfinite_scientific_value") -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        _fail(code)
    number = float(value)
    if not math.isfinite(number):
        # Keep non-finite refusal distinguishable from a finite range/code
        # violation while retaining one stable public code across fields.
        _fail("nonfinite_scientific_value")
    return number


def _integer(value: Any, code: str) -> int:
    if isinstance(value, bool) or type(value) is not int:
        _fail(code)
    return value


def _uuid(value: Any, code: str = "invalid_binding_reference") -> str:
    if not isinstance(value, str) or _UUID.fullmatch(value) is None:
        _fail(code)
    return value


def _sha(value: Any, code: str = "invalid_binding_reference") -> str:
    if not isinstance(value, str) or _SHA256.fullmatch(value) is None:
        _fail(code)
    return value


def _sigmoid(value: float) -> float:
    return 1.0 / (1.0 + math.exp(-value)) if value >= 0 else math.exp(value) / (1.0 + math.exp(value))


def _format_number(value: int | float) -> str:
    if type(value) is int:
        return str(value)
    if value == 0.0:
        return "0"
    return repr(float(value))


def _format_share(value: float) -> str:
    return f"{value:.12g}"


def _validate_feature_inputs(snapshot: Mapping[str, Any]) -> None:
    inputs = _mapping(snapshot["inputs"], "malformed_snapshot_inputs")
    units = _mapping(snapshot["units"], "malformed_snapshot_units")
    reasons = _mapping(snapshot["missing_reasons"], "malformed_snapshot_missingness")
    provenance = _mapping(snapshot["provenance"], "malformed_snapshot_provenance")
    if set(inputs) != set(FEATURE_ORDER):
        _fail("snapshot_feature_keys_mismatch")
    if any(not isinstance(key, str) for key in (*inputs, *units, *reasons, *provenance)):
        _fail("malformed_snapshot_keys")

    missing: set[str] = set()
    for feature in FEATURE_ORDER:
        value = inputs[feature]
        if value is None:
            if feature not in OPTIONAL_FEATURES:
                _fail("required_feature_missing")
            missing.add(feature)
            continue
        if feature in NUMERIC_FEATURES:
            numeric = _finite(value, "invalid_feature_value")
            if numeric <= 0:
                _fail("invalid_feature_value")
        else:
            if type(value) is not int or value not in CODES[feature]:
                _fail("invalid_feature_code")
    expected_units = {feature for feature in NUMERIC_FEATURES if inputs[feature] is not None}
    if set(units) != expected_units:
        _fail("snapshot_unit_keys_mismatch")
    for feature in expected_units:
        if units[feature] != UNITS[feature]:
            _fail("snapshot_unit_mismatch")
    if set(reasons) != missing:
        _fail("snapshot_missing_reason_mismatch")
    for feature, reason in reasons.items():
        if not isinstance(reason, str) or reason not in MISSING_REASONS:
            _fail("invalid_missing_reason")
    expected_provenance = set(FEATURE_ORDER) - missing
    if set(provenance) != expected_provenance:
        _fail("snapshot_provenance_keys_mismatch")
    expected_provenance_value = PROVENANCE_BY_SOURCE_KIND[snapshot["source_kind"]]
    for value in provenance.values():
        if value != expected_provenance_value:
            _fail("snapshot_provenance_mismatch")


def _validate_snapshot(value: Any) -> dict[str, Any]:
    snapshot = _mapping(value, "malformed_snapshot")
    _keys(snapshot, _SNAPSHOT_REQUIRED, _SNAPSHOT_REQUIRED, "malformed_snapshot_keys")
    _uuid(snapshot["assessment_id"])
    _uuid(snapshot["snapshot_id"])
    _sha(snapshot["snapshot_sha256"])
    panel = _mapping(snapshot["panel"], "malformed_panel_binding")
    if set(panel) != {"panel_id", "panel_version", "panel_contract_sha256"}:
        _fail("malformed_panel_binding")
    if panel["panel_id"] != PANEL_ID or panel["panel_version"] != PANEL_VERSION or panel["panel_contract_sha256"] != PANEL_CONTRACT_SHA256:
        _fail("panel_binding_mismatch")
    if snapshot["source_contract_version"] != SOURCE_CONTRACT_VERSION:
        _fail("source_contract_mismatch")
    if snapshot["source_kind"] not in SOURCE_KINDS:
        _fail("source_kind_mismatch")
    if snapshot["synthetic_demo"] is not True:
        _fail("non_synthetic_presentation_refused")
    _validate_feature_inputs(snapshot)
    return copy.deepcopy(dict(snapshot))


def _validate_assessment(value: Any, snapshot: Mapping[str, Any]) -> dict[str, Any]:
    assessment = _mapping(value, "malformed_assessment")
    allowed = _ASSESSMENT_REQUIRED | {"current_result_id"}
    _keys(assessment, _ASSESSMENT_REQUIRED, allowed, "malformed_assessment_keys")
    _uuid(assessment["assessment_id"])
    _uuid(assessment["snapshot_id"])
    if assessment["assessment_id"] != snapshot["assessment_id"] or assessment["snapshot_id"] != snapshot["snapshot_id"]:
        _fail("assessment_snapshot_binding_mismatch")
    if assessment["status"] not in ASSESSMENT_STATUSES:
        _fail("invalid_assessment_status")
    if assessment["reason_code"] not in _ALLOWED_REASON_CODES:
        _fail("invalid_reason_code")
    if assessment["review_state"] not in REVIEW_STATES:
        _fail("invalid_review_state")
    version = _integer(assessment["review_version"], "invalid_review_version")
    if version < 0:
        _fail("invalid_review_version")
    current = assessment.get("current_result_id")
    if current is not None:
        _uuid(current)
    return copy.deepcopy(dict(assessment))


def _validate_calibration(value: Any, result: Mapping[str, Any], raw_log_odds: float, calibrated_log_odds: float) -> dict[str, Any]:
    calibration = _mapping(value, "malformed_calibration")
    if set(calibration) != _CALIBRATION_KEYS:
        _fail("malformed_calibration")
    for key in ("intercept", "slope", "development_prevalence"):
        _finite(calibration[key], "invalid_calibration")
    if calibration["input_link"] != "exact_raw_log_odds" or calibration["fit_scope"] != "FULL_DEVELOPMENT_OOF_FINAL":
        _fail("calibration_contract_mismatch")
    if not 0 < float(calibration["development_prevalence"]) < 1:
        _fail("invalid_calibration")
    if abs(float(calibration["intercept"]) + float(calibration["slope"]) * raw_log_odds - calibrated_log_odds) > 1e-9:
        _fail("calibration_identity_mismatch")
    return copy.deepcopy(dict(calibration))


def _validate_shap(value: Any, calibrated_score: float, calibrated_log_odds: float) -> dict[str, Any]:
    shap = _mapping(value, "malformed_shap")
    if set(shap) != _SHAP_KEYS:
        _fail("malformed_shap")
    if shap["method"] != "linear_shap_interventional" or shap["model_family"] != "l2_logistic_regression":
        _fail("shap_contract_mismatch")
    if shap["faithful_to_model_family"] is not True or shap["synthetic_placeholder"] is not False:
        _fail("shap_attestation_invalid")
    if shap["additive_on_calibrated_probability"] is not False:
        _fail("shap_scale_mismatch")
    if shap["scale"] != SHAP_SCALE or shap["explained_quantity"] != SHAP_EXPLAINED_QUANTITY:
        _fail("shap_scale_mismatch")
    if shap["sum_check_passed"] is not True:
        _fail("shap_sum_check_failed")
    linked = _finite(shap["linked_probability_value"], "invalid_shap_value")
    if abs(linked - calibrated_score) > 1e-9:
        _fail("shap_probability_link_mismatch")
    base = _finite(shap["base_value"], "invalid_shap_value")
    # ``target`` is the numeric prediction on the declared SHAP scale. The
    # scale name is carried by ``explained_quantity``/``scale`` above.
    target = _finite(shap["target"], "invalid_shap_value")
    discrepancy = _finite(shap["max_abs_discrepancy"], "invalid_shap_value")
    if abs(target - calibrated_log_odds) > 1e-9 or discrepancy < 0 or discrepancy > 1e-9:
        _fail("shap_target_mismatch")
    attributions = _mapping(shap["attributions"], "malformed_shap_attributions")
    if set(attributions) != set(FEATURE_ORDER):
        _fail("shap_feature_keys_mismatch")
    values = [_finite(attributions[feature], "invalid_shap_value") for feature in FEATURE_ORDER]
    actual = abs(base + sum(values) - target)
    if actual > 1e-9 or abs(actual - discrepancy) > 1e-12:
        _fail("shap_additivity_mismatch")
    result = copy.deepcopy(dict(shap))
    result["attributions"] = {feature: attributions[feature] for feature in FEATURE_ORDER}
    return result


def _json_safe(value: Any) -> Any:
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            _fail("nonfinite_lime_evidence")
        return value
    if isinstance(value, Mapping):
        if any(not isinstance(key, str) for key in value):
            _fail("malformed_lime_evidence")
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    _fail("malformed_lime_evidence")


def _project_quality_evidence(value: Mapping[str, Any]) -> dict[str, Any]:
    evidence = {}
    for key, item in value.items():
        if key in _ALLOWED_QUALITY_FIELDS:
            evidence[key] = _json_safe(item)
    return evidence


def _validate_lime(result: Mapping[str, Any]) -> tuple[str, Any, dict[str, Any]]:
    status = result["lime_status"]
    if status not in (LIME_CERTIFIED, LIME_WITHHELD):
        _fail("invalid_lime_status")
    meta = _mapping(result["lime_meta"], "malformed_lime_meta")
    if set(meta) != _LIME_META_KEYS:
        _fail("malformed_lime_meta")
    quality_status = meta["quality_status"]
    evidence = _mapping(meta["evidence"], "malformed_lime_evidence")
    if status == LIME_CERTIFIED:
        if quality_status != LIME_QUALITY_ACCEPTED:
            _fail("lime_certification_mismatch")
        lime = _mapping(result["lime"], "malformed_lime")
        if set(lime) != {"scale", "weights"} or lime["scale"] != SHAP_SCALE:
            _fail("malformed_lime")
        weights = _mapping(lime["weights"], "malformed_lime_weights")
        if set(weights) != set(FEATURE_ORDER):
            _fail("lime_feature_keys_mismatch")
        normalized_weights = {feature: _finite(weights[feature], "invalid_lime_weight") for feature in FEATURE_ORDER}
        return status, {"scale": SHAP_SCALE, "weights": normalized_weights}, {
            "quality_status": quality_status,
            "evidence": _project_quality_evidence(evidence),
        }
    if result["lime"] is not None:
        _fail("withheld_lime_weights_present")
    if quality_status == LIME_QUALITY_ACCEPTED:
        _fail("lime_certification_mismatch")
    return status, None, {
        "quality_status": quality_status,
        "evidence": _project_quality_evidence(evidence),
    }


def _validate_fold(value: Any) -> dict[str, float]:
    fold = _mapping(value, "malformed_fold_dispersion")
    if set(fold) != _FOLD_KEYS:
        _fail("malformed_fold_dispersion")
    normalized = {key: _finite(fold[key], "invalid_fold_dispersion") for key in _FOLD_KEYS}
    if not (0 <= normalized["min"] <= normalized["mean"] <= normalized["max"] <= 1 and 0 <= normalized["std"] <= 0.5):
        _fail("invalid_fold_dispersion")
    return {key: normalized[key] for key in ("min", "max", "mean", "std")}


def _production_identity() -> dict[str, str]:
    return {
        "model_id": MODEL_ID,
        "model_version": MODEL_VERSION,
        "protocol_id": PROTOCOL_ID,
        "execution_profile": EXECUTION_PROFILE,
        "bundle_dir_name": BUNDLE_DIR_NAME,
    }


def _validate_result(
    value: Any,
    snapshot: Mapping[str, Any],
    assessment: Mapping[str, Any],
    *,
    expected_identity: Mapping[str, str],
) -> dict[str, Any]:
    result = _mapping(value, "malformed_scientific_result")
    if set(result) != _RESULT_KEYS:
        _fail("malformed_scientific_result")
    if result["contract_version"] != RESULT_CONTRACT_VERSION:
        _fail("result_contract_mismatch")
    _uuid(result["result_id"])
    _uuid(result["assessment_id"])
    _uuid(result["snapshot_id"])
    if result["assessment_id"] != assessment["assessment_id"] or result["snapshot_id"] != snapshot["snapshot_id"]:
        _fail("result_snapshot_binding_mismatch")
    if assessment.get("current_result_id") is not None and assessment["current_result_id"] != result["result_id"]:
        _fail("result_pointer_mismatch")
    if result["panel_id"] != PANEL_ID or result["panel_version"] != PANEL_VERSION:
        _fail("result_panel_mismatch")
    if result["serving_eligibility"] != RESEARCH_ONLY or result["clinical_use_authorized"] is not False:
        _fail("result_governance_mismatch")
    if result["score_interpretation"] != SCORE_INTERPRETATION:
        _fail("result_interpretation_mismatch")
    scores = {}
    for key in ("raw_model_score", "raw_model_log_odds", "calibrated_research_score", "calibrated_log_odds"):
        scores[key] = _finite(result[key], "invalid_scientific_score")
    if not 0 < scores["raw_model_score"] < 1 or not 0 < scores["calibrated_research_score"] < 1:
        _fail("invalid_scientific_score")
    if abs(_sigmoid(scores["raw_model_log_odds"]) - scores["raw_model_score"]) > 1e-9 or abs(_sigmoid(scores["calibrated_log_odds"]) - scores["calibrated_research_score"]) > 1e-9:
        _fail("score_identity_mismatch")
    calibration = _validate_calibration(result["calibration_meta"], result, scores["raw_model_log_odds"], scores["calibrated_log_odds"])
    shap = _validate_shap(result["shap"], scores["calibrated_research_score"], scores["calibrated_log_odds"])
    lime_status, lime, lime_meta = _validate_lime(result)
    fold = _validate_fold(result["fold_dispersion"])
    if result["limitations"] != list(LIMITATIONS):
        _fail("limitations_mismatch")
    _sha(result["result_sha256"])
    if not isinstance(result["published_at"], str) or not result["published_at"]:
        _fail("invalid_result_timestamp")
    for key, expected in expected_identity.items():
        if result[key] != expected:
            _fail("result_identity_mismatch")
    normalized = copy.deepcopy(dict(result))
    normalized["calibration_meta"] = calibration
    normalized["shap"] = shap
    normalized["lime_status"] = lime_status
    normalized["lime"] = lime
    normalized["lime_meta"] = lime_meta
    normalized["fold_dispersion"] = fold
    for key, value_ in scores.items():
        normalized[key] = value_
    return normalized


def _validate_presentation_input_with_identity(
    value: Any,
    *,
    expected_identity: Mapping[str, str],
) -> dict[str, Any]:
    """Validate the full doctor scientific input against one exact identity."""
    source = _mapping(value, "malformed_presentation_input")
    if set(source) != {"snapshot", "assessment", "result"}:
        _fail("malformed_presentation_input")
    snapshot = _validate_snapshot(source["snapshot"])
    assessment = _validate_assessment(source["assessment"], snapshot)
    result_value = source["result"]
    result = None if result_value is None else _validate_result(
        result_value,
        snapshot,
        assessment,
        expected_identity=expected_identity,
    )
    if result is not None and assessment["status"] not in RESULT_READY_STATUSES:
        _fail("result_status_mismatch")
    if result is not None and any(snapshot["inputs"][feature] is None for feature in OPTIONAL_FEATURES):
        _fail("result_present_with_incomplete_input")
    if result is None and assessment["status"] in RESULT_READY_STATUSES:
        _fail("result_missing_for_ready_assessment")
    return {"snapshot": snapshot, "assessment": assessment, "result": result}


def validate_presentation_input(value: Any) -> dict[str, Any]:
    """Validate a production presentation input against the exact D-047 identity.

    The input is intentionally not the entire backend snapshot/result object;
    an integration adapter must project only these allowlisted fields before
    calling this function. A caller-supplied authorization flag is not part of
    this contract and is rejected as an unknown key.
    """
    return _validate_presentation_input_with_identity(
        value, expected_identity=_production_identity()
    )


def _validate_patient_input(value: Any) -> dict[str, Any]:
    """Validate only the snapshot/assessment needed for status-only patient UI.

    ``result`` is optional and deliberately opaque here. If an older caller
    includes it for envelope compatibility, it is not read or validated. This
    is what prevents patient rendering from requiring or accessing doctor-only
    scientific payload content.
    """
    source = _mapping(value, "malformed_presentation_input")
    if not {"snapshot", "assessment"}.issubset(source) or not set(source).issubset(
        {"snapshot", "assessment", "result"}
    ):
        _fail("malformed_presentation_input")
    snapshot = _validate_snapshot(source["snapshot"])
    assessment = _validate_assessment(source["assessment"], snapshot)
    return {"snapshot": snapshot, "assessment": assessment, "result": None}


def _base(language: str, role: str) -> dict[str, Any]:
    if language not in LANGUAGES:
        _fail("unsupported_language")
    if role not in ("patient", "doctor"):
        _fail("unsupported_presentation_role")
    return {
        "schema_version": PRESENTATION_SCHEMA_VERSION,
        "language": language,
        "direction": DIRECTION_BY_LANGUAGE[language],
        "knowledge_base_version": KNOWLEDGE_BASE_VERSION,
        "message_catalog_version": MESSAGE_CATALOG_VERSION,
        "role": role,
    }


def _source_projection(snapshot: Mapping[str, Any], language: str) -> dict[str, Any]:
    kind = snapshot["source_kind"]
    if kind == "synthetic_demo_patient_manual":
        source_mode = "manual"
        text = message("source_manual", language)
    else:
        source_mode = "ocr_confirmed"
        text = message("source_ocr", language)
    return {
        "kind": kind,
        "mode": source_mode,
        "synthetic_demo": True,
        "text": text,
        "ocr_is_not_clinician_verified": kind == "synthetic_demo_ocr_confirmed",
    }


def _review_projection(assessment: Mapping[str, Any], language: str) -> dict[str, Any]:
    state = assessment["review_state"]
    return {
        "state": state,
        "version": assessment["review_version"],
        "text": message(f"review_{state}", language),
    }


def _status_key(assessment: Mapping[str, Any]) -> str:
    status = assessment["status"]
    if status == "INFERENCE_ABSTAINED":
        return "status_abstained"
    if status == "INFERENCE_UNAVAILABLE":
        return "status_unavailable"
    if status == "INFERENCE_ERROR":
        return "status_error"
    if status == "INFERENCE_RUNNING":
        return "status_inference_running"
    if status == "DRAFT":
        return "status_draft"
    if status == "INPUT_VALIDATED":
        return "status_input_validated"
    if status in RESULT_READY_STATUSES:
        return "status_pending_review"
    return "status_pending"


def _input_display(feature_id: str, raw: Any, language: str, reason: str | None, provenance: str | None) -> dict[str, Any]:
    spec = get_feature(feature_id)
    measurement = spec["measurement"]
    unit = measurement["unit"]
    if raw is None:
        return {
            "state": "missing",
            "raw": None,
            "display": message("source_missing", language, reason=reason),
            "unit": unit,
            "missing_reason": reason,
            "provenance": None,
        }
    if feature_id in CATEGORICAL_FEATURES:
        label = next(item["label"][language] for item in measurement["codebook"] if item["code"] == raw)
        display = label
    else:
        display = _format_number(raw)
    return {
        "state": "present",
        "raw": raw,
        "display": display,
        "unit": unit,
        "missing_reason": None,
        "provenance": provenance,
    }


def _contribution_projection(
    feature_id: str,
    value: float,
    language: str,
    relative: float,
    rank: int | None,
    tie_group: int | None,
) -> dict[str, Any]:
    if value > 0:
        direction = "positive"
        if abs(value) < _TINY_SHAP:
            text = message("shap_tiny_positive", language)
        else:
            text = message("shap_positive", language)
    elif value < 0:
        direction = "negative"
        if abs(value) < _TINY_SHAP:
            text = message("shap_tiny_negative", language)
        else:
            text = message("shap_negative", language)
    else:
        direction = "neutral"
        text = message("shap_zero", language)
    if value == 0:
        strength = "zero"
        strength_text = message("relative_strength_zero", language)
    elif abs(value) < _TINY_SHAP:
        strength = "very_small"
        strength_text = message(
            "relative_strength", language, share=_format_share(relative), rank=rank
        )
    else:
        strength = "nonzero"
        strength_text = message(
            "relative_strength", language, share=_format_share(relative), rank=rank
        )
    return {
        "shap_value": value,
        "absolute_shap_value": abs(value),
        "scale": SHAP_SCALE,
        "direction": direction,
        "direction_text": text,
        "relative_magnitude": relative,
        "relative_magnitude_definition": "abs(shap_value) / sum(abs(shap_value) for all five panel features)",
        "strength": strength,
        "rank_among_nonzero_contributions": rank,
        "tie_group": tie_group,
        "strength_text": strength_text,
        "reference": message("shap_reference", language, scale=SHAP_SCALE),
    }


def _feature_cards(
    snapshot: Mapping[str, Any],
    shap: Mapping[str, Any] | None,
    language: str,
) -> list[dict[str, Any]]:
    inputs = snapshot["inputs"]
    reasons = snapshot["missing_reasons"]
    provenance = snapshot["provenance"]
    if shap is None:
        values: dict[str, float] = {}
        relative: dict[str, float] = {}
        ranks: dict[str, int | None] = {feature: None for feature in FEATURE_ORDER}
        ties: dict[str, int | None] = {feature: None for feature in FEATURE_ORDER}
    else:
        values = {feature: float(shap["attributions"][feature]) for feature in FEATURE_ORDER}
        total = sum(abs(value) for value in values.values())
        relative = {feature: (abs(values[feature]) / total if total else 0.0) for feature in FEATURE_ORDER}
        ordered = sorted(
            (feature for feature in FEATURE_ORDER if values[feature] != 0),
            key=lambda feature: (-abs(values[feature]), FEATURE_ORDER.index(feature)),
        )
        ranks = {feature: (ordered.index(feature) + 1 if feature in ordered else None) for feature in FEATURE_ORDER}
        ties = {}
        group = 0
        previous: float | None = None
        for feature in ordered:
            magnitude = abs(values[feature])
            if previous is None or magnitude != previous:
                group += 1
                previous = magnitude
            ties[feature] = group
        for feature in FEATURE_ORDER:
            ties.setdefault(feature, None)
    cards: list[dict[str, Any]] = []
    for feature_id in FEATURE_ORDER:
        spec = get_feature(feature_id)
        raw = inputs[feature_id]
        submitted = _input_display(feature_id, raw, language, reasons.get(feature_id), provenance.get(feature_id))
        if shap is None:
            contribution = None
            contribution_text = message("feature_missing", language) if raw is None else message("status_unavailable", language)
        else:
            contribution = _contribution_projection(
                feature_id, values[feature_id], language, relative[feature_id], ranks[feature_id], ties[feature_id]
            )
            contribution_text = contribution["direction_text"]
        cards.append(
            {
                "feature_id": feature_id,
                "label": spec["label"][language],
                "what_this_feature_means": spec["plain_language"][language],
                "submitted_value": submitted,
                "general_medical_relevance": spec["medical_relevance"][language],
                "heart_relationship": spec["heart_relationship"][language],
                "model_contribution": contribution,
                "model_contribution_text": contribution_text,
                "limitations": spec["limitations"][language],
                "knowledge_references": copy.deepcopy(spec["references"]),
            }
        )
    return cards


def _overall(shap: Mapping[str, Any], language: str) -> dict[str, Any]:
    values = {feature: float(shap["attributions"][feature]) for feature in FEATURE_ORDER}
    ordered = sorted(
        (feature for feature in FEATURE_ORDER if values[feature] != 0),
        key=lambda feature: (-abs(values[feature]), FEATURE_ORDER.index(feature)),
    )
    contributors = []
    for feature in ordered[:3]:
        contributors.append(
            {
                "feature_id": feature,
                "shap_value": values[feature],
                "direction": "positive" if values[feature] > 0 else "negative",
                "rank": ordered.index(feature) + 1,
            }
        )
    if not contributors:
        text = message("overall_none", language)
    else:
        names = ", ".join(
            f"{get_feature(item['feature_id'])['label'][language]} ({'+' if item['shap_value'] > 0 else ''}{_format_number(item['shap_value'])})"
            for item in contributors
        )
        text = message("overall_top", language, contributors=names)
    return {
        "text": text,
        "contributors": contributors,
        "selection_rule": "Up to three highest absolute non-zero SHAP contributions; ties preserve authoritative panel order.",
    }


def _lime_projection(result: Mapping[str, Any], language: str) -> dict[str, Any]:
    status = result["lime_status"]
    if status == LIME_CERTIFIED:
        weights = result["lime"]["weights"]
        return {
            "availability": LIME_CERTIFIED,
            "scale": SHAP_SCALE,
            "weights": [
                {"feature_id": feature, "weight": weights[feature]}
                for feature in FEATURE_ORDER
            ],
            "quality": copy.deepcopy(result["lime_meta"]),
            "text": message("lime_certified", language),
        }
    return {
        "availability": LIME_WITHHELD,
        "quality": copy.deepcopy(result["lime_meta"]),
        "text": message("lime_withheld", language),
    }


def _scientific_projection(result: Mapping[str, Any], cards: list[dict[str, Any]], language: str) -> dict[str, Any]:
    calibrated = result["calibrated_research_score"]
    shap = result["shap"]
    attribution_data = []
    for card in cards:
        contribution = card["model_contribution"]
        attribution_data.append(
            {
                "feature_id": card["feature_id"],
                "value": contribution["shap_value"],
                "absolute_value": contribution["absolute_shap_value"],
                "relative_magnitude": contribution["relative_magnitude"],
                "direction": contribution["direction"],
                "rank": contribution["rank_among_nonzero_contributions"],
            }
        )
    return {
        "research_score": {
            "value": calibrated,
            "scale": {"name": "zero_to_one", "minimum": 0, "maximum": 1},
            "interpretation": SCORE_INTERPRETATION,
            "text": message("score_explanation", language, value=_format_number(calibrated)),
            "doctor_note": message("score_doctor_note", language),
        },
        "raw_model_score": result["raw_model_score"],
        "raw_model_log_odds": result["raw_model_log_odds"],
        "calibrated_log_odds": result["calibrated_log_odds"],
        "calibration": {
            "metadata": copy.deepcopy(result["calibration_meta"]),
            "identity": "calibrated_log_odds = intercept + slope * raw_model_log_odds",
        },
        "shap": {
            "scale": SHAP_SCALE,
            "explained_quantity": SHAP_EXPLAINED_QUANTITY,
            "reference_text": message("shap_reference", language, scale=SHAP_SCALE),
            "base_value": shap["base_value"],
            "target": shap["target"],
            "sum_check_passed": True,
            "max_abs_discrepancy": shap["max_abs_discrepancy"],
            "attributions": attribution_data,
            "visualization": {
                "measure": "absolute_shap_l1_share",
                "definition": "abs(shap_value) / sum(abs(shap_value) for all five panel features)",
                "zero_total_behavior": "all relative magnitudes are zero and no feature is ranked",
            },
        },
        "lime": _lime_projection(result, language),
        "fold_dispersion": {
            **copy.deepcopy(result["fold_dispersion"]),
            "text": message("fold_dispersion", language),
        },
        "limitations": list(LIMITATIONS),
        "model_identity": {
            "model_id": result["model_id"],
            "model_version": result["model_version"],
            "protocol_id": result["protocol_id"],
            "execution_profile": result["execution_profile"],
            "bundle_dir_name": result["bundle_dir_name"],
        },
    }


def _binding_projection(
    source: Mapping[str, Any], result: Mapping[str, Any] | None, role: str
) -> dict[str, Any]:
    # The shared envelope keeps the binding key for Arena 3 compatibility, but
    # patient status-only output intentionally contains no assessment, result,
    # snapshot, or digest identifiers. Doctor binding remains an opaque
    # presentation reference after the upstream authorized read.
    if role == "patient":
        return {}
    snapshot = source["snapshot"]
    binding = {
        "assessment_id": snapshot["assessment_id"],
        "snapshot_id": snapshot["snapshot_id"],
        "snapshot_sha256": snapshot["snapshot_sha256"],
    }
    if result is not None:
        binding.update({"result_id": result["result_id"], "result_sha256": result["result_sha256"]})
    return binding


def _evidence_notice(evidence: EvidenceDescriptor, language: str) -> str:
    if evidence.classification == "FABRICATED_FIXTURE":
        return message("evidence_fabricated", language)
    if evidence.classification == "GENUINE_EDUCATIONAL_INFERENCE":
        return message("evidence_genuine", language)
    return message("evidence_unverified", language)


def _common(
    source: Mapping[str, Any],
    language: str,
    role: str,
    result: Mapping[str, Any] | None,
    evidence: EvidenceDescriptor,
) -> dict[str, Any]:
    assessment = source["assessment"]
    document = _base(language, role)
    document.update(
        {
            "assessment": {
                "status": assessment["status"],
                "reason_code": assessment["reason_code"],
                "review": _review_projection(assessment, language),
            },
            "binding": _binding_projection(source, result, role),
            "source": _source_projection(source["snapshot"], language),
            # Kept as the existing envelope key for dashboard compatibility;
            # its content is now evidence-class aware rather than unconditional.
            "fixture_notice": _evidence_notice(evidence, language),
            "content_review_notice": message("content_review", language),
        }
    )
    return document


def _with_evidence(status: dict[str, Any], evidence: EvidenceDescriptor) -> dict[str, Any]:
    result = dict(status)
    result["evidence_classification"] = evidence.public()
    return result


def build_patient_presentation(
    value: Any,
    *,
    language: str = "en",
    provenance: EvidenceDescriptor | None = None,
) -> dict[str, Any]:
    """Build the explicit status-only patient projection.

    B is not authorized in this checkpoint. The snapshot and assessment are
    sufficient; any optional ``result`` member is deliberately not accessed or
    validated. Even a caller that supplies scientific content receives no
    patient score, SHAP, LIME, raw value, model identity, result identifier, or
    internal provenance field.
    """
    if language not in LANGUAGES:
        _fail("unsupported_language")
    evidence = classify_provenance(provenance)
    source = _validate_patient_input(value)
    document = _common(source, language, "patient", None, evidence)
    assessment = source["assessment"]
    status = {
        "code": "patient_display_unauthorized",
        "text": message("patient_unauthorized", language),
        "assessment_status": assessment["status"],
    }
    if assessment["status"] not in RESULT_READY_STATUSES:
        status["inference_text"] = message(_status_key(assessment), language)
    document.update(
        {
            "presentation_status": "PATIENT_DISPLAY_UNAUTHORIZED",
            "patient_display_state": "STATUS_ONLY",
            "status": _with_evidence(status, evidence),
            "feature_explanations": [],
            "overall_explanation": None,
            "scientific": None,
            "result_binding": None,
            "notices": [message("patient_unauthorized", language), message("content_review", language)],
        }
    )
    return document


def _render_doctor_source(
    source: Mapping[str, Any],
    *,
    language: str,
    evidence: EvidenceDescriptor,
) -> dict[str, Any]:
    result = source["result"]
    assessment = source["assessment"]
    if result is not None and evidence.classification == UNVERIFIED_UPSTREAM_PROVENANCE:
        # A valid-looking result without an issued upstream descriptor is not
        # silently treated as either a model execution or a fixture. Keep the
        # doctor envelope compatible, but withhold every scientific payload and
        # result binding until the trusted integration boundary supplies proof.
        document = _common(source, language, "doctor", None, evidence)
        document.update(
            {
                "presentation_status": "SCIENTIFIC_RESULT_UNAVAILABLE",
                "status": _with_evidence(
                    {
                        "code": "provenance_unverified",
                        "text": message("status_provenance_unverified", language),
                    },
                    evidence,
                ),
                "feature_explanations": _feature_cards(source["snapshot"], None, language),
                "overall_explanation": None,
                "scientific": None,
                "result_binding": None,
                "notices": [message("status_provenance_unverified", language), message("content_review", language)],
            }
        )
        return document
    document = _common(source, language, "doctor", result, evidence)
    if result is None:
        cards = _feature_cards(source["snapshot"], None, language)
        document.update(
            {
                "presentation_status": "SCIENTIFIC_RESULT_UNAVAILABLE",
                "status": _with_evidence(
                    {
                        "code": _status_key(assessment),
                        "text": message(_status_key(assessment), language),
                    },
                    evidence,
                ),
                "feature_explanations": cards,
                "overall_explanation": None,
                "scientific": None,
                "result_binding": None,
                "notices": [message(_status_key(assessment), language), message("content_review", language)],
            }
        )
        return document
    cards = _feature_cards(source["snapshot"], result["shap"], language)
    document.update(
        {
            "presentation_status": "SCIENTIFIC_EXPLANATION_READY_FOR_DOCTOR_REVIEW",
            "status": _with_evidence(
                {"code": "scientific_explanation_ready", "text": message("doctor_ready", language)},
                evidence,
            ),
            "feature_explanations": cards,
            "overall_explanation": _overall(result["shap"], language),
            "scientific": _scientific_projection(result, cards, language),
            "result_binding": {
                "result_id": result["result_id"],
                "result_sha256": result["result_sha256"],
                "snapshot_id": result["snapshot_id"],
                "contract_version": result["contract_version"],
            },
            "notices": [message("doctor_ready", language), message("content_review", language)],
        }
    )
    return document


def build_doctor_presentation(
    value: Any,
    *,
    language: str = "en",
    provenance: EvidenceDescriptor | None = None,
) -> dict[str, Any]:
    """Build the production-identity doctor projection.

    Upstream database/authentication/activation checks are an integration
    dependency. This function preserves the exact original D-047 identity and
    cannot turn a caller assertion into authorization. Use the isolated
    ``term1_explanations.testing`` helper for synthetic presentation fixtures.
    """
    if language not in LANGUAGES:
        _fail("unsupported_language")
    evidence = classify_provenance(provenance)
    source = validate_presentation_input(value)
    if evidence.classification == FABRICATED_FIXTURE:
        # Fabricated values use the isolated testing identity and cannot be
        # relabelled as a production D-047 educational execution.
        _fail("provenance_identity_mismatch")
    return _render_doctor_source(source, language=language, evidence=evidence)


def render_explanation(
    value: Any,
    *,
    role: str,
    language: str = "en",
    provenance: EvidenceDescriptor | None = None,
) -> dict[str, Any]:
    """Dispatch to the explicit patient or doctor projection."""
    if role == "patient":
        return build_patient_presentation(value, language=language, provenance=provenance)
    if role == "doctor":
        return build_doctor_presentation(value, language=language, provenance=provenance)
    _fail("unsupported_presentation_role")


def canonical_json(value: Any) -> bytes:
    """Canonical JSON bytes for deterministic snapshots and fixture checks."""
    try:
        return json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError, OverflowError) as exc:
        raise ExplanationRefusal("nonfinite_presentation_output") from exc


__all__ = [
    "build_doctor_presentation",
    "build_patient_presentation",
    "canonical_json",
    "render_explanation",
    "validate_presentation_input",
]
