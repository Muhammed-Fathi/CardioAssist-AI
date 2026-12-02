"""Only fabricated outputs; no network, DB, model or authorization."""
import copy
import hashlib
import json
import pytest

from backend.app.term1_c2 import proposed_response as p
from backend.app.term1_c2.worker_client import BINDING_FIELDS
from tests.backend.term1_c2.test_disabled_worker import payload


def good_evidence():
    from backend.app.term1_c2.lime_evidence import POLICY_SHA256, POLICY_VERSION, SEEDS
    return {'policy_version':POLICY_VERSION, 'policy_sha256':POLICY_SHA256, 'num_perturbations':512,
        'fidelity':{'model_prediction_at_instance':0., 'local_fidelity_abs_error':0.,
          'local_fidelity_relative_error':0., 'neighborhood_output_weighted_sd':1.,
          'local_fidelity_error_in_neighborhood_sigma':0., 'weighted_r2':.7,
          'holdout_weighted_r2':.8, 'holdout_rows':100},
        'surrogate':{'surrogate_prediction_at_instance':0., 'n_effective_samples':100., 'design_condition_number':10.},
        'stability':{'seeds':list(SEEDS), 'top_k':3, 'min_pairwise_spearman':.8,
          'sign_agreement_fraction':.9, 'top_k_overlap_fraction':.8}}


def example():
    request = payload()
    hashes = {name: format(i + 1, '064x') for i, name in enumerate(p.SIBLINGS)}
    response = {key: request[key] for key in BINDING_FIELDS}
    response.update(p.IDENTITY)
    response.update(status='PENDING_REVIEW', reason_code=None, sibling_sha256s=hashes.copy(),
        raw_model_score=0.5, raw_model_log_odds=0., calibrated_research_score=0.5, calibrated_log_odds=0.,
        calibration_meta={'intercept': 0., 'slope': 1., 'input_link': 'exact_raw_log_odds',
                          'fit_scope': 'FULL_DEVELOPMENT_OOF_FINAL', 'development_prevalence': .5},
        shap={'method':'linear_shap_interventional','model_family':'l2_logistic_regression','faithful_to_model_family':True,
              'synthetic_placeholder':False, 'additive_on_calibrated_probability':False, 'linked_probability_value':.5,
              'scale':'calibrated_log_odds', 'explained_quantity':'calibrated_log_odds', 'base_value':0.,
              'attributions':{field: 0. for field in p.FIELDS}, 'target':0., 'sum_check_passed':True, 'max_abs_discrepancy':0.},
        lime_status='WITHHELD_QUALITY_NOT_MET', lime=None,
        lime_meta={'quality_status':'QUALITY_NOT_MET', 'evidence':good_evidence()},
        fold_dispersion={'min':0.2, 'max':0.8, 'mean':0.5, 'std':0.1}, limitations=list(p.LIMITATIONS))
    # Independent oracle intentionally spells out all canonical schema keys.
    persisted = {k: request[k] for k in ('assessment_id','attempt_id','generation','snapshot_id','snapshot_sha256',
       'schema_version','panel_id','panel_version','panel_contract_sha256','source_contract_version','source_kind')}
    persisted.update(p.IDENTITY)
    persisted.update({k:response[k] for k in p.SCORES})
    persisted.update({dest:response[src] for src,dest in p.RENAMED.items()})
    persisted['lime_status'] = response['lime_status']
    persisted.update({dst:hashes[src] for src,dst in p.SIBLINGS.items()})
    response['result_sha256'] = hashlib.sha256(json.dumps(persisted, sort_keys=True, separators=(',', ':'),
                                         ensure_ascii=False, allow_nan=False).encode()).hexdigest()
    return request, response, hashes, persisted


def validate(req, response, hashes):
    return p.validate_synthetic_response(req, json.dumps(response, allow_nan=True).encode(), trusted_sibling_sha256s=hashes, trusted_calibration=example()[1]['calibration_meta'])


def test_valid_mapping_and_digest():
    req, response, hashes, persisted = example()
    assert validate(req, response, hashes) == persisted
    assert len(persisted) == 37


@pytest.mark.parametrize('field,value', [('snapshot_id','12345678-1234-4234-8234-123456789abc'),
 ('generation',1),('fence_token','e'*64),('attempt_id','12345678-1234-4234-8234-123456789abe'),
 ('model_id','other'),('clinical_use_authorized',True),('serving_eligibility','CLINICAL'),
 ('result_sha256','a'*64),('raw_model_score',float('nan')),('patient_id','not permitted')])
def test_substitution_refused(field, value):
    req, response, hashes, _ = example()
    response[field] = value
    with pytest.raises(ValueError, match='invalid_response'):
        validate(req, response, hashes)


def test_nested_mutations_and_trusted_hashes_refused():
    req, response, hashes, _ = example()
    for mutation in ('shap', 'calibration', 'lime', 'sibling', 'trusted', 'extra'):
        doc, expected = copy.deepcopy(response), copy.deepcopy(hashes)
        if mutation == 'shap': doc['shap']['attributions']['age'] = .2
        if mutation == 'calibration': doc['calibration_meta']['slope'] = float('inf')
        if mutation == 'lime': doc['lime'] = {'weights': {'age': 1}}
        if mutation == 'sibling': doc['sibling_sha256s']['model.joblib'] = 'e'*64
        if mutation == 'trusted': expected['model.joblib'] = 'e'*64
        if mutation == 'extra': doc['shap']['background_rows'] = []
        with pytest.raises(ValueError): validate(req, doc, expected)


def test_failure_schemas_reject_results_and_duplicate_keys():
    req, response, hashes, _ = example()
    for status, reasons in p.FAILURE_REASONS.items():
        minimal = {k:req[k] for k in BINDING_FIELDS}
        minimal.update(status=status, reason_code=next(iter(reasons)))
        failure_request = copy.deepcopy(req)
        if status == 'INFERENCE_ABSTAINED':
            failure_request['inputs']['trestbps'] = None
            del failure_request['units']['trestbps']
            failure_request['missing_reasons']['trestbps'] = 'not_measured'
        assert validate(failure_request, minimal, hashes) is None
        minimal['raw_model_score'] = .5
        with pytest.raises(ValueError): validate(req, minimal, hashes)
    with pytest.raises(ValueError):
        p.validate_synthetic_response(req, b'{"status":"x","status":"y"}', trusted_sibling_sha256s=hashes, trusted_calibration=example()[1]['calibration_meta'])


def test_certified_lime_and_missing_field():
    req, response, hashes, _ = example()
    response['lime_status'] = 'CERTIFIED'
    response['lime_meta'] = {'quality_status':'ACCEPTABLE_LOCAL_APPROXIMATION','evidence':good_evidence()}
    response['lime'] = {'scale':'calibrated_log_odds','weights':{f:1. for f in p.FIELDS}}
    # Recompute using independent oracle, then validate the positive branch.
    _, _, _, stored = example()
    stored.update(lime_status=response['lime_status'], lime_json=response['lime'], lime_meta_json=response['lime_meta'])
    response['result_sha256'] = hashlib.sha256(p.canonical(stored)).hexdigest()
    assert validate(req, response, hashes)['lime_status'] == 'CERTIFIED'
    req['inputs']['trestbps'] = None
    del req['units']['trestbps']
    req['missing_reasons']['trestbps'] = 'not_measured'
    with pytest.raises(ValueError): validate(req, response, hashes)


@pytest.mark.parametrize('group,field,value', [
    ('fidelity','weighted_r2',.49), ('fidelity','holdout_weighted_r2',.49),
    ('surrogate','n_effective_samples',19), ('surrogate','design_condition_number',1000001),
    ('stability','min_pairwise_spearman',.49), ('stability','sign_agreement_fraction',.74),
    ('stability','top_k_overlap_fraction',.59), ('stability','seeds',[20261026,20261026,20261028]),
    ('fidelity','local_fidelity_abs_error',float('nan'))])
def test_certification_rejects_insufficient_numerical_evidence(group, field, value):
    from backend.app.term1_c2.lime_evidence import certified
    evidence = good_evidence()
    evidence[group][field] = value
    weights = dict.fromkeys(p.FIELDS, 1.)
    try:
        assert certified(evidence, weights, target=0.) is False
    except ValueError:
        pass


def test_worker_boolean_flags_do_not_certify():
    from backend.app.term1_c2.lime_evidence import certified
    with pytest.raises(ValueError):
        certified({'fidelity_passed':True,'stability_passed':True}, dict.fromkeys(p.FIELDS,1.), target=0.)


def test_unassessed_nullable_evidence_is_withheld_but_malformed_is_refused():
    from backend.app.term1_c2.lime_evidence import certified
    evidence = good_evidence()
    evidence['fidelity']['holdout_weighted_r2'] = None
    evidence['fidelity']['holdout_rows'] = 0
    evidence['stability'] = {'seeds': [], 'top_k':3, 'min_pairwise_spearman':None,
                             'sign_agreement_fraction':None, 'top_k_overlap_fraction':None}
    assert not certified(evidence, dict.fromkeys(p.FIELDS, 1.), target=0.)
    evidence['stability']['min_pairwise_spearman'] = float('nan')
    with pytest.raises(ValueError):
        certified(evidence, dict.fromkeys(p.FIELDS, 1.), target=0.)
