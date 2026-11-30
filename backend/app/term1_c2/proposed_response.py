"""Isolated proposed IPC mapping; NOT wired to dispatch, CAS or publication.

Requires caller-supplied trusted bindings and independently authenticated sibling
hashes. This synthetic contract is pending review and is not an authorization.
"""
import hashlib
import hmac
import json
import math

from .worker import FIELDS, HEX, _reject_constant, _unique, validate_request
from .worker_client import BINDING_FIELDS, RESPONSE_CAP, assert_response_binding

SIBLINGS = {
    'model.joblib': 'model_joblib_sha256',
    'preprocessing.json': 'preprocessing_json_sha256',
    'calibration.json': 'calibration_json_sha256',
    'shap_background.json': 'shap_background_sha256',
    'evaluation_summary.json': 'evaluation_summary_sha256',
    'protocol.md': 'protocol_md_sha256',
}
IDENTITY = {
    'model_id': 'cai_real_da-a2_da_a2_resting_v1', 'model_version': '0.2.0',
    'protocol_id': 'CAI-D047-CLEVELAND-EXPLORATORY-V1',
    'execution_profile': 'CLEVELAND_D047_FROZEN_V1',
    'bundle_dir_name': 'cai_real_cleveland_d047_20261027T070610Z_deffa577',
    'manifest_sha256': '089f931be27be67606b9d2622beea54208976f1743a70909029619f50a6e5d4a',
    'source_sha256': 'a74b7efa387bc9d108d7d0115d831fe9b414b29ae7124f331b622b4efa0427c8',
    'serving_eligibility': 'RESEARCH_ONLY', 'clinical_use_authorized': False,
}
RENAMED = {'calibration_meta': 'calibration_meta_json', 'shap': 'shap_json',
           'lime': 'lime_json', 'lime_meta': 'lime_meta_json',
           'fold_dispersion': 'fold_dispersion_json', 'limitations': 'limitations_json'}
LIMITATIONS = ('Synthetic educational research only; not individual clinical risk.',
               'No clinical diagnosis, treatment recommendation or automated triage.',
               'SHAP and LIME are model explanations, not causal or clinical evidence.',
               'Fold dispersion is descriptive and not validated individual uncertainty.')
SCORES = ('raw_model_score', 'raw_model_log_odds', 'calibrated_research_score', 'calibrated_log_odds')
SUCCESS_KEYS = set(BINDING_FIELDS) | set(IDENTITY) | set(SCORES) | set(RENAMED) | {
    'status', 'reason_code', 'sibling_sha256s', 'lime_status', 'result_sha256'}
FAILURE_REASONS = {'INFERENCE_UNAVAILABLE': {'real_ai_not_authorized', 'worker_unavailable'},
                   'INFERENCE_ABSTAINED': {'optional_panel_field_missing'},
                   'INFERENCE_ERROR': {'worker_error', 'artifact_integrity_failed', 'malformed_worker_response'}}


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode('utf-8')


def _keys(obj, keys):
    if type(obj) is not dict or set(obj) != set(keys):
        raise ValueError('invalid_response')


def _number(x):
    if type(x) not in (int, float) or not math.isfinite(x):
        raise ValueError('invalid_response')
    return x


def _sigmoid(x):
    return 1 / (1 + math.exp(-x)) if x >= 0 else math.exp(x) / (1 + math.exp(x))


def _scientific(doc):
    for name in SCORES:
        _number(doc[name])
    raw, raw_log, cal, cal_log = (doc[x] for x in SCORES)
    if not (0 < raw < 1 and 0 < cal < 1 and abs(_sigmoid(raw_log)-raw) <= 1e-9 and abs(_sigmoid(cal_log)-cal) <= 1e-9):
        raise ValueError('invalid_response')
    meta = doc['calibration_meta']
    _keys(meta, {'intercept', 'slope', 'input_link', 'fit_scope', 'development_prevalence'})
    for x in ('intercept', 'slope', 'development_prevalence'):
        _number(meta[x])
    if (meta['input_link'] != 'exact_raw_log_odds' or meta['fit_scope'] != 'FULL_DEVELOPMENT_OOF_FINAL'
            or not 0 < meta['development_prevalence'] < 1
            or abs(meta['intercept'] + meta['slope'] * raw_log - cal_log) > 1e-9):
        raise ValueError('invalid_response')
    shap = doc['shap']
    _keys(shap, {'scale', 'explained_quantity', 'base_value', 'attributions', 'target', 'sum_check_passed', 'max_abs_discrepancy'})
    if (shap['scale'] != 'calibrated_log_odds' or shap['explained_quantity'] != 'calibrated_log_odds'
            or shap['sum_check_passed'] is not True):
        raise ValueError('invalid_response')
    _keys(shap['attributions'], FIELDS)
    values = [_number(shap['attributions'][k]) for k in FIELDS]
    base, target, discrepancy = (_number(shap[k]) for k in ('base_value', 'target', 'max_abs_discrepancy'))
    actual = abs(base + sum(values) - target)
    if abs(target-cal_log) > 1e-9 or actual > 1e-9 or not 0 <= discrepancy <= 1e-9 or abs(discrepancy-actual) > 1e-12:
        raise ValueError('invalid_response')
    lime_meta = doc['lime_meta']
    _keys(lime_meta, {'quality_status', 'fidelity_passed', 'stability_passed'})
    if type(lime_meta['fidelity_passed']) is not bool or type(lime_meta['stability_passed']) is not bool:
        raise ValueError('invalid_response')
    if doc['lime_status'] == 'CERTIFIED':
        if lime_meta != {'quality_status': 'ACCEPTABLE_LOCAL_APPROXIMATION', 'fidelity_passed': True, 'stability_passed': True}:
            raise ValueError('invalid_response')
        lime = doc['lime']
        _keys(lime, {'scale', 'weights'})
        if lime['scale'] != 'calibrated_log_odds':
            raise ValueError('invalid_response')
        _keys(lime['weights'], FIELDS)
        for value in lime['weights'].values():
            _number(value)
    elif doc['lime_status'] == 'WITHHELD_QUALITY_NOT_MET':
        if doc['lime'] is not None or lime_meta['quality_status'] != 'QUALITY_NOT_MET' or (lime_meta['fidelity_passed'] and lime_meta['stability_passed']):
            raise ValueError('invalid_response')
    else:
        raise ValueError('invalid_response')
    fold = doc['fold_dispersion']
    _keys(fold, {'min', 'max', 'mean', 'std'})
    for value in fold.values():
        _number(value)
    if not 0 <= fold['min'] <= fold['mean'] <= fold['max'] <= 1 or not 0 <= fold['std'] <= 0.5:
        raise ValueError('invalid_response')
    limits = doc['limitations']
    if limits != list(LIMITATIONS):
        raise ValueError('invalid_response')


def validate_synthetic_response(request, response_bytes, *, trusted_sibling_sha256s, trusted_calibration):
    """Validate proposed wire response and map result fields; never authorize.

    request must originate from a locally verified stored snapshot and live CAS
    state; this pure function cannot check DB snapshot, consent, lease or replay.
    Caller must recheck all those atomically at completion if ever authorized.
    """
    try:
        validated_request = validate_request(canonical(request))
        if type(response_bytes) is not bytes or len(response_bytes) > RESPONSE_CAP:
            raise ValueError('invalid_response')
        doc = json.loads(response_bytes.decode('utf-8'), object_pairs_hook=_unique, parse_constant=_reject_constant)
        if type(doc) is not dict:
            raise ValueError('invalid_response')
        assert_response_binding(validated_request, doc)
        status = doc.get('status')
        if status in FAILURE_REASONS:
            _keys(doc, set(BINDING_FIELDS) | {'status', 'reason_code'})
            if doc['reason_code'] not in FAILURE_REASONS[status]:
                raise ValueError('invalid_response')
            if status == 'INFERENCE_ABSTAINED' and not validated_request['missing_reasons']:
                raise ValueError('invalid_response')
            return None
        _keys(doc, SUCCESS_KEYS)
        if validated_request['missing_reasons']:
            raise ValueError('invalid_response')
        if status != 'PENDING_REVIEW' or doc['reason_code'] is not None:
            raise ValueError('invalid_response')
        for field, expected in IDENTITY.items():
            if type(doc[field]) is not type(expected) or doc[field] != expected:
                raise ValueError('invalid_response')
        _keys(trusted_sibling_sha256s, SIBLINGS)
        _keys(doc['sibling_sha256s'], SIBLINGS)
        for field, expected in trusted_sibling_sha256s.items():
            if type(expected) is not str or not HEX.fullmatch(expected) or doc['sibling_sha256s'][field] != expected:
                raise ValueError('invalid_response')
        _scientific(doc)
        _keys(trusted_calibration, {'intercept', 'slope', 'input_link', 'fit_scope', 'development_prevalence'})
        if any(type(doc['calibration_meta'][key]) is not type(value) or doc['calibration_meta'][key] != value
               for key, value in trusted_calibration.items()):
            raise ValueError('invalid_response')
        stored = {key: validated_request[key] for key in BINDING_FIELDS if key not in ('fence_token', 'worker_id')}
        stored.update({key: doc[key] for key in IDENTITY})
        stored.update({key: doc[key] for key in SCORES})
        stored.update({target: doc[source] for source, target in RENAMED.items()})
        stored['lime_status'] = doc['lime_status']
        stored.update({target: trusted_sibling_sha256s[source] for source, target in SIBLINGS.items()})
        digest = hashlib.sha256(canonical(stored)).hexdigest()
        if type(doc['result_sha256']) is not str or not HEX.fullmatch(doc['result_sha256']) or not hmac.compare_digest(doc['result_sha256'], digest):
            raise ValueError('invalid_response')
        return stored
    except (ValueError, TypeError, KeyError, UnicodeError, OverflowError, RecursionError, RuntimeError):
        raise ValueError('invalid_response') from None
