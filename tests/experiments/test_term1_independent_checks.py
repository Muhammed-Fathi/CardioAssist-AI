"""Synthetic-only numerical checks; manually specified coefficients, no model training."""
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest
from scipy.special import expit
from sklearn.linear_model import LogisticRegression

from ai.calibration import OofLogisticCalibrator
from ai.explainability import ShapBackgroundReference, explain_clinical_instance
from ai.panels import DA_A2_RESTING_PANEL, validate_clinical_record
from ai.preprocessing import FoldSafeClinicalPreprocessor
from term1_ai_worker.independent_checks import verify_numerics


def _case(slope=-1.5, missing=False):
    panel = DA_A2_RESTING_PANEL
    # Fully synthetic fixed numbers; no fitted predictive model or real data.
    rows = np.array([[45, 0, 1, 120, 0], [65, 1, 4, 150, 2], [55, 1, 3, 130, 1]], dtype=float)
    prep = FoldSafeClinicalPreprocessor.fit(rows, panel)
    background = ShapBackgroundReference(panel.panel_id, panel.contract_sha256, prep.encoded_feature_names, prep.transform(rows))
    estimator = LogisticRegression()
    estimator.coef_ = np.array([np.linspace(-0.4, 0.6, prep.n_encoded_features)])
    estimator.intercept_ = np.array([-0.25])
    estimator.classes_ = np.array([0, 1])
    estimator.n_features_in_ = prep.n_encoded_features
    cal = OofLogisticCalibrator(model_family='l2_logistic_regression', intercept=0.2, slope=slope,
        development_prevalence=0.5, n_oof_samples=3, oof_brier_before=0.2,
        oof_brier_after=0.2, status='FITTED_OOF_MONOTONE_LOGISTIC', input_link='exact_raw_log_odds')
    payload = {'synthetic': True, 'panel_id': panel.panel_id, 'features': {'age': 52, 'sex': 1, 'cp': 2, 'trestbps': None if missing else 137, 'restecg': 1},
               'units': {'age': 'years'} if missing else {'age': 'years', 'trestbps': 'mmHg'}, 'missing_reasons': {'trestbps': 'not_measured'} if missing else {}}
    row = validate_clinical_record(payload, panel, require_synthetic=True).as_row_array()
    z = prep.transform(row)[0]
    explanation = explain_clinical_instance(model_family='l2_logistic_regression', estimator=estimator,
        preprocessor=prep, panel=panel, background=background, z_row=z, calibrator=cal,
        missing_feature_names=frozenset({'trestbps'} if missing else ()))
    raw = float(estimator.decision_function(z.reshape(1, -1))[0])
    eta = 0.2 + slope * raw
    result = SimpleNamespace(model_id='cai_real_da-a2_da_a2_resting_v1', model_version='0.2.0',
                             protocol_id='CAI-D047-CLEVELAND-EXPLORATORY-V1', model_family='l2_logistic_regression',
                             panel_id=panel.panel_id, panel_contract_sha256=panel.contract_sha256,
                             explanation=explanation, raw_model_score=float(expit(raw)), raw_model_log_odds=raw,
                             calibrated_log_odds=eta, calibrated_research_score=float(expit(eta)))
    predictor = SimpleNamespace(panel=panel, _preprocessor=prep, _shap_background=background,
        _estimator=estimator, _calibrator=cal, model_family='l2_logistic_regression', execution_profile='CLEVELAND_D047_FROZEN_V1',
        model_id='cai_real_da-a2_da_a2_resting_v1', model_version='0.2.0', protocol_id='CAI-D047-CLEVELAND-EXPLORATORY-V1')
    return predictor, payload, result


@pytest.mark.parametrize('slope,missing', [(-1.5, False), (1.2, False), (-1.5, True)])
def test_coalitions_match_real_linearshap(slope, missing):
    predictor, payload, result = _case(slope, missing)
    verdict = verify_numerics(predictor=predictor, payload=payload, result=result)
    assert verdict['coalitions_evaluated'] == 32
    assert verdict['max_abs_discrepancy'] < 1e-7


def test_non_synthetic_and_wrong_order_refused():
    predictor, payload, result = _case()
    with pytest.raises(ValueError, match='synthetic'):
        verify_numerics(predictor=predictor, payload={**payload, 'synthetic': False}, result=result)
    predictor._preprocessor = replace(predictor._preprocessor, field_transforms=tuple(reversed(predictor._preprocessor.field_transforms)))
    with pytest.raises(ValueError, match='contract'):
        verify_numerics(predictor=predictor, payload=payload, result=result)


def test_wrong_score_refused():
    predictor, payload, result = _case()
    result.calibrated_research_score += 0.1
    with pytest.raises(ValueError, match='disagreement'):
        verify_numerics(predictor=predictor, payload=payload, result=result)


def test_result_identity_mismatch_refused():
    predictor, payload, result = _case()
    result.model_id = 'wrong'
    with pytest.raises(ValueError, match='contract'):
        verify_numerics(predictor=predictor, payload=payload, result=result)


def test_overlapping_lineage_refused():
    predictor, payload, result = _case()
    fields = list(predictor._preprocessor.field_transforms)
    fields[1] = replace(fields[1], slice_indices=fields[0].slice_indices)
    predictor._preprocessor = replace(predictor._preprocessor, field_transforms=tuple(fields))
    with pytest.raises(ValueError, match='lineage'):
        verify_numerics(predictor=predictor, payload=payload, result=result)


def test_nonfinite_calibration_refused():
    predictor, payload, result = _case()
    predictor._calibrator = replace(predictor._calibrator, slope=float('inf'))
    with pytest.raises(ValueError, match='calibration'):
        verify_numerics(predictor=predictor, payload=payload, result=result)


def _untrained_synthetic_predictor():
    from ai.inference import ResearchCadPredictor
    from ai.training import FoldEnsembleMember
    from term1_ai_worker.synthetic_verification import verify_fixed_synthetic_fixtures
    prepared, _, _ = _case(slope=1.2)
    model = {'model_id': prepared.model_id, 'model_version': prepared.model_version,
             'protocol_id': prepared.protocol_id, 'selected_model_family': prepared.model_family,
             'execution_profile': prepared.execution_profile}
    descriptor = SimpleNamespace(panel=prepared.panel, manifest={'model': model}, verified_files={})
    member = FoldEnsembleMember(fold_index=0, model_family=prepared.model_family, preprocessor=prepared._preprocessor,
                                estimator=prepared._estimator, calibrator=prepared._calibrator)
    predictor = ResearchCadPredictor(descriptor=descriptor, preprocessor=prepared._preprocessor,
        estimator=prepared._estimator, calibrator=prepared._calibrator,
        shap_background=prepared._shap_background, fold_ensemble=(member,))
    return predictor


def test_fixed_fixtures_use_real_prediction_and_quality_verifier():
    from term1_ai_worker.synthetic_verification import verify_fixed_synthetic_fixtures
    outcome = verify_fixed_synthetic_fixtures(_untrained_synthetic_predictor())
    assert outcome['fixture_count'] == 4
    assert [item['status'] for item in outcome['fixtures']] == ['VERIFIED', 'VERIFIED', 'ABSTAINED_OPTIONAL_FIELD_MISSING', 'ABSTAINED_OPTIONAL_FIELD_MISSING']
    assert all(item['repeatable'] and item['coalitions_evaluated'] == 32 for item in outcome['fixtures'][:2])


def test_lime_failed_policy_withholds_weights(monkeypatch):
    import ai.lime_quality
    from term1_ai_worker.synthetic_verification import verify_fixed_synthetic_fixtures
    strict = ai.lime_quality.LimeQualityPolicy(min_effective_samples=1000000)
    monkeypatch.setattr(ai.lime_quality, 'LimeQualityPolicy', lambda: strict)
    outcome = verify_fixed_synthetic_fixtures(_untrained_synthetic_predictor())
    assert all(item['lime_status'] == 'WITHHELD_QUALITY_NOT_MET' for item in outcome['fixtures'][:2])


def test_verification_boundary_refuses_non_synthetic_input(monkeypatch):
    import term1_ai_worker.synthetic_verification as verification
    predictor = _untrained_synthetic_predictor()
    record = verification._fixtures()[0]
    record['synthetic'] = False
    monkeypatch.setattr(verification, '_fixtures', lambda: (record,))
    from ai.errors import ClinicalInputValidationError
    with pytest.raises(ClinicalInputValidationError):
        verification.verify_fixed_synthetic_fixtures(predictor)


def test_missing_fixtures_abstain_before_predictor(monkeypatch):
    import term1_ai_worker.synthetic_verification as verification
    predictor = _untrained_synthetic_predictor()
    missing = verification._fixtures()[2:]
    monkeypatch.setattr(verification, '_fixtures', lambda: missing)
    monkeypatch.setattr(predictor, 'predict_research_only', lambda *args, **kwargs: pytest.fail('missing input must abstain'))
    report = verification.verify_fixed_synthetic_fixtures(predictor)
    assert [item['status'] for item in report['fixtures']] == ['ABSTAINED_OPTIONAL_FIELD_MISSING'] * 2
