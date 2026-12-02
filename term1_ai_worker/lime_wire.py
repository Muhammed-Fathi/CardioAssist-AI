"""Proposed synthetic-only projection of existing research LIME serialization.

Not connected to an operational worker. The backend independently evaluates the
numeric evidence; this projection is not a new LIME algorithm.
"""
from backend.app.term1_c2.lime_evidence import POLICY_SHA256, POLICY_VERSION, certified, is_unassessed
from backend.app.term1_c2.worker import FIELDS


def project_lime(explanation, stability, *, target):
    value = explanation.to_dict()
    stable = stability.to_dict() if stability is not None else None
    quality = value['quality']
    if quality['policy_sha256'] != POLICY_SHA256 or quality['policy']['policy_version'] != POLICY_VERSION or (stable is not None and stable['quality_policy_sha256'] != POLICY_SHA256):
        raise ValueError('lime_policy_mismatch')
    attrs = value['attributions']
    if len(attrs) != len(FIELDS) or [a['feature_name'] for a in attrs] != list(FIELDS):
        raise ValueError('lime_feature_mismatch')
    weights = {a['feature_name']: a['lime_weight'] for a in attrs}
    fidelity_keys = ('model_prediction_at_instance', 'local_fidelity_abs_error', 'local_fidelity_relative_error',
        'neighborhood_output_weighted_sd', 'local_fidelity_error_in_neighborhood_sigma', 'weighted_r2',
        'holdout_weighted_r2', 'holdout_rows')
    surrogate_keys = ('surrogate_prediction_at_instance', 'n_effective_samples', 'design_condition_number')
    stability_keys = ('seeds', 'top_k', 'min_pairwise_spearman', 'sign_agreement_fraction', 'top_k_overlap_fraction')
    evidence = {'policy_version': POLICY_VERSION, 'policy_sha256': POLICY_SHA256,
        'num_perturbations': value['sampling']['num_perturbations'],
        'fidelity': {k:value['fidelity'][k] for k in fidelity_keys},
        'surrogate': {k:value['surrogate'][k] for k in surrogate_keys},
        'stability': ({k:stable[k] for k in stability_keys} if stable is not None else
          {'seeds': [], 'top_k': 3, 'min_pairwise_spearman': None, 'sign_agreement_fraction': None, 'top_k_overlap_fraction': None})}
    if value['scale'] != 'calibrated_log_odds':
        raise ValueError('lime_scale_mismatch')
    passed = certified(evidence, weights, target=target)
    if passed and quality['status'] == 'ACCEPTABLE_LOCAL_APPROXIMATION':
        return {'lime_status':'CERTIFIED', 'lime':{'scale':value['scale'], 'weights':weights},
                'lime_meta':{'quality_status':quality['status'], 'evidence':evidence}}
    return {'lime_status':'WITHHELD_QUALITY_NOT_MET', 'lime':None,
            'lime_meta':{'quality_status':('UNASSESSED' if is_unassessed(evidence) else 'QUALITY_NOT_MET'), 'evidence':evidence}}
