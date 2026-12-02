"""Isolated proposed IPC mapping; NOT wired to dispatch, CAS or publication.

Requires caller-supplied trusted bindings and independently authenticated sibling
hashes. This synthetic contract is pending review and is not an authorization.
"""
import hashlib
import hmac
import json
import math
import re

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
# Exact preserved research limitations; no generated or model-derived text.
LIMITATIONS = ('RESEARCH_ONLY output: not approved for clinical diagnosis, triage, treatment, or patient self-assessment.', 'Do NOT interpret calibrated_research_score as a clinically reliable individual CAD risk; formal Gate PT (P-1/P-3), external transportability validation, and clinician sign-off (P-4) remain required.', 'SHAP attributions are NEVER additive in calibrated probability units: for l2_logistic_regression they sum to calibrated_log_odds = logit(calibrated_research_score); for constrained_random_forest they sum to uncalibrated raw_model_score.', 'Outer-fold dispersion reports descriptive CV split sensitivity only—NOT validated patient-specific epistemic uncertainty or a coverage interval.', 'Target construct is cross-sectional angiographic CAD presence in a referral cohort—NEVER a 30-day or future cardiovascular event horizon.', 'Track B wearable/monitoring observations are not valid predictors for this model and are rejected.', 'LIME weights are local weighted-linear surrogate approximations of the declared model output, NOT exact Shapley values: they satisfy no efficiency/local-accuracy guarantee, may differ from SHAP in magnitude and sign, and are never causal or clinical claims. Every LIME payload carries an explicit quality status; when it is not ACCEPTABLE_LOCAL_APPROXIMATION the weights must not be relied upon at all.')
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
    _keys(shap, {'method', 'model_family', 'faithful_to_model_family', 'synthetic_placeholder',
                 'additive_on_calibrated_probability', 'linked_probability_value',
                 'scale', 'explained_quantity', 'base_value', 'attributions', 'target', 'sum_check_passed', 'max_abs_discrepancy'})
    if (shap['method'] != 'linear_shap_interventional' or shap['model_family'] != 'l2_logistic_regression'
            or shap['faithful_to_model_family'] is not True or shap['synthetic_placeholder'] is not False
            or shap['additive_on_calibrated_probability'] is not False
            or abs(_number(shap['linked_probability_value']) - cal) > 1e-9
            or shap['scale'] != 'calibrated_log_odds' or shap['explained_quantity'] != 'calibrated_log_odds'
            or shap['sum_check_passed'] is not True):
        raise ValueError('invalid_response')
    _keys(shap['attributions'], FIELDS)
    values = [_number(shap['attributions'][k]) for k in FIELDS]
    base, target, discrepancy = (_number(shap[k]) for k in ('base_value', 'target', 'max_abs_discrepancy'))
    actual = abs(base + sum(values) - target)
    if abs(target-cal_log) > 1e-9 or actual > 1e-9 or not 0 <= discrepancy <= 1e-9 or abs(discrepancy-actual) > 1e-12:
        raise ValueError('invalid_response')
    lime_meta = doc['lime_meta']
    _keys(lime_meta, {'quality_status', 'evidence'})
    if doc['lime_status'] == 'CERTIFIED':
        from .lime_evidence import certified
        lime = doc['lime']
        _keys(lime, {'scale', 'weights'})
        if (lime_meta['quality_status'] != 'ACCEPTABLE_LOCAL_APPROXIMATION'
                or lime['scale'] != 'calibrated_log_odds'
                or not certified(lime_meta['evidence'], lime['weights'], target=cal_log)):
            raise ValueError('invalid_response')
    elif doc['lime_status'] == 'WITHHELD_QUALITY_NOT_MET':
        if doc['lime'] is not None or lime_meta['quality_status'] not in ('QUALITY_NOT_MET', 'LOW_LOCAL_FIDELITY', 'UNSTABLE', 'UNVERIFIED_STABILITY', 'UNASSESSED', 'INVALID') or lime_meta['evidence'] is None:
            raise ValueError('invalid_response')
        from .lime_evidence import certified, is_unassessed
        # Validate diagnostics, but never recover or publish untrusted weights.
        certified(lime_meta['evidence'], dict.fromkeys(FIELDS, 1.0), target=cal_log)
        if is_unassessed(lime_meta['evidence']) != (lime_meta['quality_status'] == 'UNASSESSED'):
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


DIR_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{1,127}\Z')


def _expected_identity_shape(expected_identity):
    """Shape check for caller-supplied expected identity boundaries.

    Never relaxes the operational historical boundary: the operational validator
    pins the exact IDENTITY literals. This check exists so a caller may supply
    an isolated expected-identity boundary derived from an independently
    authenticated artifact (for example the A1.3 synthetic actual-artifact
    integration boundary). It enforces only structural invariants and the two
    literals that are never negotiable; every other field is compared exactly
    against the caller's boundary.
    """
    if type(expected_identity) is not dict or set(expected_identity) != set(IDENTITY):
        raise ValueError('invalid_expected_identity')
    if expected_identity['serving_eligibility'] != IDENTITY['serving_eligibility']:
        raise ValueError('invalid_expected_identity')  # RESEARCH_ONLY only, ever
    if expected_identity['clinical_use_authorized'] is not False:
        raise ValueError('invalid_expected_identity')  # False only, ever
    for field in ('model_id', 'model_version', 'protocol_id', 'execution_profile',
                  'bundle_dir_name', 'manifest_sha256', 'source_sha256'):
        if type(expected_identity[field]) is not str or not expected_identity[field]:
            raise ValueError('invalid_expected_identity')
    for field in ('manifest_sha256', 'source_sha256'):
        if not HEX.fullmatch(expected_identity[field]):
            raise ValueError('invalid_expected_identity')
    if DIR_NAME.fullmatch(expected_identity['bundle_dir_name']) is None:
        raise ValueError('invalid_expected_identity')
    return expected_identity


def validate_synthetic_response(request, response_bytes, *, trusted_sibling_sha256s, trusted_calibration):
    """Validate proposed wire response and map result fields; never authorize.

    request must originate from a locally verified stored snapshot and live CAS
    state; this pure function cannot check DB snapshot, consent, lease or replay.
    Caller must recheck all those atomically at completion if ever authorized.

    Operational historical boundary: pins the exact IDENTITY literals (D-047
    0.2.0 / CAI-D047-CLEVELAND-EXPLORATORY-V1). Callers proving artifact EVIDENCE
    for any other artifact must use validate_synthetic_response_against_expected_identity
    with a boundary derived from an independently authenticated capture — never
    by weakening this validator.
    """
    return _validate(request, response_bytes,
                     trusted_sibling_sha256s=trusted_sibling_sha256s,
                     trusted_calibration=trusted_calibration,
                     expected_identity=IDENTITY)


def validate_synthetic_response_against_expected_identity(request, response_bytes, *, trusted_sibling_sha256s,
                                                          trusted_calibration, expected_identity):
    """Isolated expected-identity boundary for actual artifact integration.

    Identical validation semantics to the operational validator, except the
    expected artifact identity (bundle name, manifest/source digests, model
    id/version, protocol, execution profile) is caller-supplied and strict-shaped
    via _expected_identity_shape. The caller is responsible for deriving every
    value from an independently authenticated capture; this function neither
    loads nor authenticates anything by itself.
    """
    _expected_identity_shape(expected_identity)
    return _validate(request, response_bytes,
                     trusted_sibling_sha256s=trusted_sibling_sha256s,
                     trusted_calibration=trusted_calibration,
                     expected_identity=expected_identity)


def _reject_nonfinite(obj):
    if isinstance(obj, float):
        if not math.isfinite(obj):
            raise ValueError('invalid_response')
        return
    if isinstance(obj, dict):
        for value in obj.values():
            _reject_nonfinite(value)
        return
    if isinstance(obj, list):
        for value in obj:
            _reject_nonfinite(value)


def _validate(request, response_bytes, *, trusted_sibling_sha256s, trusted_calibration, expected_identity):
    try:
        validated_request = validate_request(canonical(request))
        if type(response_bytes) is not bytes or len(response_bytes) > RESPONSE_CAP:
            raise ValueError('invalid_response')
        doc = json.loads(response_bytes.decode('utf-8'), object_pairs_hook=_unique, parse_constant=_reject_constant)
        if type(doc) is not dict:
            raise ValueError('invalid_response')
        _reject_nonfinite(doc)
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
        for field, expected in expected_identity.items():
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
        stored.update({key: doc[key] for key in IDENTITY})  # keys identical across boundaries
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
