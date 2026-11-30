"""Dependency-free synthetic projection of registered LIME quality evidence.

This is not a model verifier or authorization. Metrics are reported by the
worker; their provenance and calculation require separate independent review.
"""
import math
from .worker import FIELDS

POLICY_SHA256 = '910e574f0a5a2abc68d0c5ccd37ff011d088ad787ba55bc2e00a4894d41f6e61'
POLICY_VERSION = 'cardioassist.ai.lime_quality_policy/v1'
SEEDS = (20261026, 20261027, 20261028)


def _shape(value, keys):
    if type(value) is not dict or set(value) != set(keys):
        raise ValueError('invalid_lime_evidence')


def _number(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError('invalid_lime_evidence')
    return float(value)


def certified(evidence, weights, *, target):
    """Validate numerical projection of existing fidelity/surrogate/stability.

    More stringent integrity checks are applied in addition to the registered
    thresholds; an unavailable metric cannot certify. Never trusts flags.
    """
    _shape(evidence, {'policy_version', 'policy_sha256', 'fidelity', 'surrogate', 'stability', 'num_perturbations'})
    if evidence['policy_version'] != POLICY_VERSION or evidence['policy_sha256'] != POLICY_SHA256:
        raise ValueError('invalid_lime_evidence')
    _shape(weights, FIELDS)
    values = [_number(weights[k]) for k in FIELDS]
    if not any(values):
        return False
    f = evidence['fidelity']
    _shape(f, {'model_prediction_at_instance', 'local_fidelity_abs_error', 'local_fidelity_relative_error',
               'neighborhood_output_weighted_sd', 'local_fidelity_error_in_neighborhood_sigma',
               'weighted_r2', 'holdout_weighted_r2', 'holdout_rows'})
    s = evidence['surrogate']
    _shape(s, {'surrogate_prediction_at_instance', 'n_effective_samples', 'design_condition_number'})
    st = evidence['stability']
    _shape(st, {'seeds', 'top_k', 'min_pairwise_spearman', 'sign_agreement_fraction', 'top_k_overlap_fraction'})
    if st['seeds'] != list(SEEDS) or type(st['top_k']) is not int or st['top_k'] != 3:
        raise ValueError('invalid_lime_evidence')
    perturb = evidence['num_perturbations']
    rows = f['holdout_rows']
    if type(perturb) is not int or not 64 <= perturb <= 20000 or type(rows) is not int or not 1 <= rows < perturb:
        raise ValueError('invalid_lime_evidence')
    fval = {k:_number(v) for k,v in f.items() if k != 'holdout_rows'}
    sval = {k:_number(v) for k,v in s.items()}
    stab = {k:_number(st[k]) for k in ('min_pairwise_spearman','sign_agreement_fraction','top_k_overlap_fraction')}
    model = fval['model_prediction_at_instance']
    error = abs(model - sval['surrogate_prediction_at_instance'])
    sd = fval['neighborhood_output_weighted_sd']
    if (abs(model-_number(target)) > 1e-9 or sd <= 0
            or abs(fval['local_fidelity_abs_error']-error) > 1e-9
            or abs(fval['local_fidelity_relative_error']-error/max(1,abs(model))) > 1e-9
            or abs(fval['local_fidelity_error_in_neighborhood_sigma']-error/sd) > 1e-9
            or not 0 < sval['n_effective_samples'] <= perturb
            or sval['design_condition_number'] <= 0
            or not -1 <= stab['min_pairwise_spearman'] <= 1
            or not 0 <= stab['sign_agreement_fraction'] <= 1
            or not 0 <= stab['top_k_overlap_fraction'] <= 1
            or fval['weighted_r2'] > 1 or fval['holdout_weighted_r2'] > 1):
        raise ValueError('invalid_lime_evidence')
    return (sval['n_effective_samples'] >= 20 and sval['design_condition_number'] <= 1e6
            and fval['local_fidelity_relative_error'] <= .25
            and fval['local_fidelity_error_in_neighborhood_sigma'] <= .25
            and fval['weighted_r2'] >= .5 and fval['holdout_weighted_r2'] >= .5
            and stab['min_pairwise_spearman'] >= .5 and stab['sign_agreement_fraction'] >= .75
            and stab['top_k_overlap_fraction'] >= .6)
