"""Local-only numerical cross-checks; never outputs background rows.

This module is intended for the isolated research environment, not web imports.
No bundle loading or runtime publication is performed here.
"""
from __future__ import annotations

import math
import numpy as np

from backend.app.term1_c2.coalition_oracle import permutation_shapley

FEATURES = ("age", "sex", "cp", "trestbps", "restecg")
TOLERANCE = 1e-7  # Same bound as existing diagnostic SHAP sum check.


def _sigmoid(x: float) -> float:
    if not math.isfinite(x):
        raise ValueError("non-finite log odds")
    if x >= 0:
        return 1.0 / (1.0 + math.exp(-x))
    ex = math.exp(x)
    return ex / (1.0 + ex)


def verify_numerics(*, predictor, payload, result) -> dict:
    """Verify one synthetic result against model-evaluated coalitions.

    The background is used only in memory, in encoded space. Each raw feature's
    complete encoded slice is replaced together, including missing indicators;
    the unchanged fitted preprocessor is used to encode the instance. This is
    mathematically equivalent to preprocessing each hybrid raw row because its
    field transforms are independent. No SHAP value is used to create a coalition.
    """
    from ai.panels import DA_A2_RESTING_PANEL, validate_clinical_record

    if not isinstance(payload, dict) or payload.get("synthetic") is not True:
        raise ValueError("verification requires explicitly synthetic inputs")
    panel = predictor.panel
    prep = predictor._preprocessor
    bg = predictor._shap_background
    estimator = predictor._estimator
    calibrator = predictor._calibrator
    if (predictor.model_id != "cai_real_da-a2_da_a2_resting_v1"
            or predictor.model_version != "0.2.0"
            or predictor.protocol_id != "CAI-D047-CLEVELAND-EXPLORATORY-V1"
            or result.model_id != predictor.model_id
            or result.model_version != predictor.model_version
            or result.protocol_id != predictor.protocol_id
            or result.model_family != "l2_logistic_regression"
            or result.panel_id != panel.panel_id
            or result.panel_contract_sha256 != panel.contract_sha256
            or bg.panel_id != panel.panel_id
            or bg.panel_contract_sha256 != panel.contract_sha256
            or panel.panel_id != DA_A2_RESTING_PANEL.panel_id
            or panel.contract_sha256 != DA_A2_RESTING_PANEL.contract_sha256
            or tuple(panel.feature_names) != FEATURES
            or tuple(prep.raw_feature_names) != FEATURES
            or tuple(bg.encoded_feature_names) != tuple(prep.encoded_feature_names)
            or predictor.model_family != "l2_logistic_regression"
            or predictor.execution_profile != "CLEVELAND_D047_FROZEN_V1"
            or calibrator.model_family != "l2_logistic_regression"
            or calibrator.input_link != "exact_raw_log_odds"):
        raise ValueError("model or feature contract mismatch")
    fields = tuple(prep.field_transforms)
    slices = tuple(tuple(f.slice_indices) for f in fields)
    indices = tuple(index for group in slices for index in group)
    if (tuple(f.name for f in fields) != FEATURES
            or sorted(indices) != list(range(prep.n_encoded_features))
            or any(not group for group in slices)
            or any(tuple(prep.encoded_feature_names[index] for index in field.slice_indices) != tuple(field.encoded_columns)
                   or any(not name.startswith(field.name + "__") for name in field.encoded_columns)
                   for field in fields)):
        raise ValueError("encoded feature lineage mismatch")
    record = validate_clinical_record(payload, panel, require_synthetic=True)
    encoded = np.asarray(prep.transform(record.as_row_array()), dtype=np.float64)
    background = np.asarray(bg.background_matrix, dtype=np.float64)
    if (encoded.shape != (1, prep.n_encoded_features) or background.ndim != 2
            or background.shape[0] == 0 or background.shape[1] != prep.n_encoded_features
            or not np.isfinite(encoded).all() or not np.isfinite(background).all()):
        raise ValueError("invalid encoded vectors")
    slope, intercept = float(calibrator.slope), float(calibrator.intercept)
    if not math.isfinite(slope) or not math.isfinite(intercept):
        raise ValueError("invalid calibration")
    coalition_values = []
    for mask in range(32):
        hybrid = background.copy()
        for i, indices in enumerate(slices):
            if mask & (1 << i):
                hybrid[:, list(indices)] = encoded[0, list(indices)]
        logits = np.asarray(estimator.decision_function(hybrid), dtype=np.float64)
        if logits.shape != (len(hybrid),) or not np.isfinite(logits).all():
            raise ValueError("invalid model output")
        with np.errstate(over="ignore", invalid="ignore"):
            calibrated = intercept + slope * logits
        if not np.isfinite(calibrated).all():
            raise ValueError("non-finite calibration output")
        coalition_values.append(math.fsum(float(x) / len(calibrated) for x in calibrated))
    base, target, attribution = permutation_shapley(coalition_values, feature_count=5)
    explanation = result.explanation
    if (explanation.scale != "calibrated_log_odds" or explanation.explained_quantity != "calibrated_log_odds"
            or tuple(item.feature_name for item in explanation.attributions) != FEATURES
            or explanation.sum_check_passed is not True):
        raise ValueError("invalid explanation binding")
    raw = float(estimator.decision_function(encoded)[0])
    expected_cal = intercept + slope * raw
    actual = (float(explanation.base_value), float(explanation.target_prediction_on_scale),
              *(float(item.shap_value) for item in explanation.attributions),
              float(result.raw_model_score), float(result.raw_model_log_odds),
              float(result.calibrated_research_score), float(result.calibrated_log_odds))
    expected = (base, target, *attribution, _sigmoid(raw), raw, _sigmoid(expected_cal), expected_cal)
    if (not all(math.isfinite(x) for x in (*actual, *expected))
            or any(abs(a-b) > (1e-9 if i in (7, 8, 9) else TOLERANCE)
                   for i, (a, b) in enumerate(zip(actual, expected)))
            or abs(base + math.fsum(attribution) - target) > TOLERANCE
            or abs(actual[0] + math.fsum(actual[2:7]) - actual[1]) > TOLERANCE):
        raise ValueError("independent model or SHAP disagreement")
    return {"coalitions_evaluated": 32, "feature_count": 5,
            "max_abs_discrepancy": max(abs(a-b) for a, b in zip(actual, expected)),
            "additivity_passed": True, "score_calibration_passed": True}
