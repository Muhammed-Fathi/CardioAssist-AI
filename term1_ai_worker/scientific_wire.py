"""Synthetic-only projection from existing prediction/explanation structures.

No runtime dispatch or publication. The backend independently validates the
result and trusted artifact/calibration bindings before any future activation.
"""
from backend.app.term1_c2.proposed_response import LIMITATIONS, _scientific
from backend.app.term1_c2.worker import FIELDS
from term1_ai_worker.lime_wire import project_lime


def project_scientific(result, calibrator):
    from ai.inference import MANDATORY_LIMITATIONS, LIME_PREDICTION_LIMITATION
    shap = result.explanation.to_dict()
    if (tuple(result.limitations[:len(MANDATORY_LIMITATIONS)]) != MANDATORY_LIMITATIONS
            or LIME_PREDICTION_LIMITATION not in result.limitations
            or shap['method'] != 'linear_shap_interventional' or shap['model_family'] != 'l2_logistic_regression'
            or shap['faithful_to_model_family'] is not True or shap['synthetic_placeholder'] is not False
            or shap['additive_on_calibrated_probability'] is not False
            or shap['sum_check']['tolerance'] != 1e-9):
        raise ValueError('invalid_research_explanation')
    attributions = shap['attributions']
    if [a['feature_name'] for a in attributions] != list(FIELDS):
        raise ValueError('invalid_research_explanation')
    uncertainty = result.uncertainty
    if (uncertainty['uncertainty_semantics'] != 'DESCRIPTIVE_OUTER_FOLD_DISPERSION_NOT_VALIDATED_UNCERTAINTY'
            or uncertainty['validated_epistemic_uncertainty'] is not False
            or uncertainty['validated_patient_specific_interval'] is not False):
        raise ValueError('invalid_research_dispersion')
    fold = uncertainty['fold_calibrated_score_dispersion']
    calibration = calibrator.to_json_dict()
    output = {k: getattr(result, k) for k in ('raw_model_score', 'raw_model_log_odds', 'calibrated_research_score', 'calibrated_log_odds')}
    output.update(calibration_meta={k:calibration[k] for k in ('intercept','slope','input_link','fit_scope','development_prevalence')},
        shap={'method':shap['method'], 'model_family':shap['model_family'], 'faithful_to_model_family':shap['faithful_to_model_family'],
              'synthetic_placeholder':shap['synthetic_placeholder'], 'additive_on_calibrated_probability':shap['additive_on_calibrated_probability'],
              'linked_probability_value':shap['linked_probability_value'],
              'scale':shap['scale'], 'explained_quantity':shap['explained_quantity'], 'base_value':shap['base_value'],
              'attributions':{a['feature_name']:a['shap_value'] for a in attributions}, 'target':shap['target_prediction_on_scale'],
              'sum_check_passed':shap['sum_check']['passed'], 'max_abs_discrepancy':shap['sum_check']['max_abs_discrepancy']},
        fold_dispersion={k:fold[k] for k in ('min','max','mean','std')}, limitations=list(LIMITATIONS))
    output.update(project_lime(result.lime_explanation, result.lime_stability, target=result.calibrated_log_odds))
    _scientific(output)
    return output
