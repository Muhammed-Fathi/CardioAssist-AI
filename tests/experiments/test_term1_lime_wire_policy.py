"""Synthetic parity against the preserved registered research quality policy."""
import copy
from types import SimpleNamespace
import pytest
from ai.lime_quality import LimeQualityEvidence, LimeQualityPolicy, assess_lime_quality_from_evidence
from backend.app.term1_c2.lime_evidence import POLICY_SHA256, certified
from tests.backend.term1_c2.test_proposed_response import good_evidence


def ai_verdict(doc):
    f, s, st = doc['fidelity'], doc['surrogate'], doc['stability']
    evidence = LimeQualityEvidence(n_features=5, num_perturbations=doc['num_perturbations'],
        explained_quantity='calibrated_log_odds', scale='calibrated_log_odds', reference_scheme='synthetic',
        model_prediction_at_instance=f['model_prediction_at_instance'],
        surrogate_prediction_at_instance=s['surrogate_prediction_at_instance'],
        local_fidelity_abs_error=f['local_fidelity_abs_error'], local_fidelity_relative_error=f['local_fidelity_relative_error'],
        neighborhood_output_weighted_sd=f['neighborhood_output_weighted_sd'],
        local_fidelity_error_in_neighborhood_sigma=f['local_fidelity_error_in_neighborhood_sigma'],
        weighted_r2=f['weighted_r2'], holdout_weighted_r2=f['holdout_weighted_r2'], holdout_rows=f['holdout_rows'],
        n_effective_samples=s['n_effective_samples'], design_condition_number=s['design_condition_number'],
        max_abs_lime_weight=1., all_weights_finite=True, attribution_count=5)
    stability = SimpleNamespace(**st, stability_assessment='STABLE_WITHIN_REGISTERED_TOLERANCE',
        mean_pairwise_spearman=st['min_pairwise_spearman'])
    return assess_lime_quality_from_evidence(evidence, policy=LimeQualityPolicy(), stability=stability).is_reliable_for_interpretation


@pytest.mark.parametrize('group,field,value', [
    ('fidelity','weighted_r2',.49), ('fidelity','holdout_weighted_r2',.49),
    ('surrogate','n_effective_samples',19.), ('surrogate','design_condition_number',1000001.),
    ('stability','min_pairwise_spearman',.49), ('stability','sign_agreement_fraction',.74),
    ('stability','top_k_overlap_fraction',.59), ('fidelity','weighted_r2',.5),
    ('surrogate','design_condition_number',1000000.)])
def test_default_registered_policy_parity(group, field, value):
    doc = good_evidence()
    assert LimeQualityPolicy().policy_sha256 == POLICY_SHA256
    doc[group][field] = value
    weights = dict.fromkeys(('age','sex','cp','trestbps','restecg'), 1.)
    assert certified(doc, weights, target=0.) == ai_verdict(doc)


def test_fidelity_errors_and_forged_flags():
    doc = good_evidence()
    doc['surrogate']['surrogate_prediction_at_instance'] = .3
    doc['fidelity'].update(local_fidelity_abs_error=.3, local_fidelity_relative_error=.3,
                           local_fidelity_error_in_neighborhood_sigma=.3)
    weights = dict.fromkeys(('age','sex','cp','trestbps','restecg'), 1.)
    assert not certified(doc, weights, target=0.)
    assert not ai_verdict(doc)
    tampered = copy.deepcopy(doc)
    tampered['fidelity']['local_fidelity_relative_error'] = 0.
    with pytest.raises(ValueError): certified(tampered, weights, target=0.)
    doc['fidelity_passed'] = True
    with pytest.raises(ValueError): certified(doc, weights, target=0.)


def test_actual_synthetic_lime_serialization_projects_and_rechecks():
    from tests.experiments.test_term1_independent_checks import _untrained_synthetic_predictor
    from term1_ai_worker.synthetic_verification import _fixtures
    from term1_ai_worker.lime_wire import project_lime
    from ai.lime_explainability import LimeConfig
    predictor = _untrained_synthetic_predictor()
    result = predictor.predict_research_only(_fixtures()[0], lime_config=LimeConfig(), lime_quality_policy=LimeQualityPolicy())
    wire = project_lime(result.lime_explanation, result.lime_stability, target=result.calibrated_log_odds)
    assert wire['lime_status'] == 'CERTIFIED'
    assert certified(wire['lime_meta']['evidence'], wire['lime']['weights'], target=result.calibrated_log_odds)
    assert ai_verdict(wire['lime_meta']['evidence'])


def test_actual_prediction_scientific_projection():
    from tests.experiments.test_term1_independent_checks import _untrained_synthetic_predictor
    from term1_ai_worker.synthetic_verification import _fixtures
    from term1_ai_worker.scientific_wire import project_scientific
    from backend.app.term1_c2.proposed_response import _scientific
    from ai.lime_explainability import LimeConfig
    predictor = _untrained_synthetic_predictor()
    result = predictor.predict_research_only(_fixtures()[0], lime_config=LimeConfig(), lime_quality_policy=LimeQualityPolicy())
    projected = project_scientific(result, predictor._calibrator)
    _scientific(projected)
    assert projected['shap']['target'] == result.calibrated_log_odds
    assert projected['fold_dispersion']['mean'] == result.uncertainty['fold_calibrated_score_dispersion']['mean']
    assert projected['lime_status'] == 'CERTIFIED'
