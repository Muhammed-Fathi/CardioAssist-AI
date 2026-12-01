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
    f = evidence['fidelity']
    _shape(f, {'model_prediction_at_instance', 'local_fidelity_abs_error', 'local_fidelity_relative_error',
               'neighborhood_output_weighted_sd', 'local_fidelity_error_in_neighborhood_sigma',
               'weighted_r2', 'holdout_weighted_r2', 'holdout_rows'})
    s = evidence['surrogate']
    _shape(s, {'surrogate_prediction_at_instance', 'n_effective_samples', 'design_condition_number'})
    st = evidence['stability']
    _shape(st, {'seeds', 'top_k', 'min_pairwise_spearman', 'sign_agreement_fraction', 'top_k_overlap_fraction'})
    if st['seeds'] not in (list(SEEDS), []) or type(st['top_k']) is not int or st['top_k'] != 3:
        raise ValueError('invalid_lime_evidence')
    perturb = evidence['num_perturbations']
    rows = f['holdout_rows']
    if type(perturb) is not int or not 64 <= perturb <= 20000 or type(rows) is not int or not 0 <= rows < perturb:
        raise ValueError('invalid_lime_evidence')
    optional = {'weighted_r2', 'holdout_weighted_r2', 'neighborhood_output_weighted_sd', 'local_fidelity_error_in_neighborhood_sigma'}
    fval = {k:(None if v is None and k in optional else _number(v)) for k,v in f.items() if k != 'holdout_rows'}
    sval = {k:_number(v) for k,v in s.items()}
    stab = {k:(None if st[k] is None else _number(st[k])) for k in ('min_pairwise_spearman','sign_agreement_fraction','top_k_overlap_fraction')}
    if st['seeds'] == [] and not all(v is None for v in stab.values()):
        raise ValueError('invalid_lime_evidence')
    if (fval['holdout_weighted_r2'] is None) != (rows == 0):
        raise ValueError('invalid_lime_evidence')
    model = fval['model_prediction_at_instance']
    error = abs(model - sval['surrogate_prediction_at_instance'])
    sd = fval['neighborhood_output_weighted_sd']
    if (abs(model-_number(target)) > 1e-9 or (sd is not None and sd <= 0)
            or abs(fval['local_fidelity_abs_error']-error) > 1e-9
            or abs(fval['local_fidelity_relative_error']-error/max(1,abs(model))) > 1e-9
            or ((sd is None) != (fval['local_fidelity_error_in_neighborhood_sigma'] is None))
            or (sd is not None and abs(fval['local_fidelity_error_in_neighborhood_sigma']-error/sd) > 1e-9)
            or not 0 < sval['n_effective_samples'] <= perturb
            or sval['design_condition_number'] <= 0
            or (stab['min_pairwise_spearman'] is not None and not -1 <= stab['min_pairwise_spearman'] <= 1)
            or (stab['sign_agreement_fraction'] is not None and not 0 <= stab['sign_agreement_fraction'] <= 1)
            or (stab['top_k_overlap_fraction'] is not None and not 0 <= stab['top_k_overlap_fraction'] <= 1)
            or (fval['weighted_r2'] is not None and fval['weighted_r2'] > 1)
            or (fval['holdout_weighted_r2'] is not None and fval['holdout_weighted_r2'] > 1)):
        raise ValueError('invalid_lime_evidence')
    if any(fval[k] is None for k in optional) or any(v is None for v in stab.values()):
        return False
    return (any(values) and sval['n_effective_samples'] >= 20 and sval['design_condition_number'] <= 1e6
            and fval['local_fidelity_relative_error'] <= .25
            and fval['local_fidelity_error_in_neighborhood_sigma'] <= .25
            and fval['weighted_r2'] >= .5 and fval['holdout_weighted_r2'] >= .5
            and stab['min_pairwise_spearman'] >= .5 and stab['sign_agreement_fraction'] >= .75
            and stab['top_k_overlap_fraction'] >= .6)


def is_unassessed(evidence):
    """Call only after certified validated the closed evidence shape."""
    fidelity = evidence['fidelity']
    stability = evidence['stability']
    return (any(fidelity[k] is None for k in ('weighted_r2', 'holdout_weighted_r2',
            'neighborhood_output_weighted_sd', 'local_fidelity_error_in_neighborhood_sigma'))
            or not stability['seeds'] or any(stability[k] is None for k in
            ('min_pairwise_spearman','sign_agreement_fraction','top_k_overlap_fraction')))
