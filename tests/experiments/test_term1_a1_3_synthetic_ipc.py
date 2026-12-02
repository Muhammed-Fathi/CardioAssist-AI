"""A1.3 — synthetic-only integration and negative controls for the disabled IPC path.

Evidence classification (A1.3-F05):
* Genuinely-observed synthetic outcomes on the executed fixtures (CERTIFIED
  LIME status, 32-coalition numerics, abstention) are asserted as observed.
* Deliberately-forced outcomes (an unstable LIME stability report injected to
  drive withholding) are labelled withholding-enforcement negative controls;
  they verify enforcement, NOT the model's natural LIME quality.

Every artifact here is fabricated: invented assessment/attempt/snapshot UUIDs,
invented digests, an untrained synthetic predictor and test-only bindings. The
disabled worker is exercised only over loopback with test-only tokens. No
historical artifact is accessed; the backend and worker remain disabled; no
dispatch, persistence, patient-visible score or publication exists on any path
exercised here. A pass is implementation-wiring evidence only — it is not A2,
not A3, not admission, not custody of any real artifact, and not clinical
evidence.
"""
import ast
import http.client
import json
import socket
import threading
import uuid
from pathlib import Path

import pytest

from backend.app.term1_c2.proposed_response import (
    LIMITATIONS, RENAMED, BINDING_FIELDS, SIBLINGS, canonical,
    validate_synthetic_response)
from backend.app.term1_c2.worker import PANEL_HASH, validate_request
from backend.app.term1_c2.worker import DisabledWorkerServer
from backend.app.term1_c2.worker_client import DisabledWorkerClient, WorkerUnavailable
import term1_ai_worker.synthetic_ipc_harness as harness
from term1_ai_worker.independent_checks import verify_numerics

REPO_ROOT = Path(__file__).resolve().parents[2]
TOKEN = 'ab' * 32
INPUTS = {'age': 52, 'sex': 1, 'cp': 3, 'trestbps': 130, 'restecg': 0}
UNITS = {'age': 'years', 'trestbps': 'mmHg'}


@pytest.fixture(scope='module')
def predictor():
    from tests.experiments.test_term1_independent_checks import _untrained_synthetic_predictor
    return _untrained_synthetic_predictor()


@pytest.fixture(scope='module')
def trusted(predictor):
    return (harness.fabricated_sibling_digests(),
            harness.fabricated_trusted_calibration(predictor))


@pytest.fixture(scope='module')
def run(predictor):
    return harness.run_synthetic_ipc(
        predictor=predictor, inputs=INPUTS, units=UNITS, missing_reasons={})


def test_synthetic_ipc_end_to_end_pending_review(run, trusted, predictor):
    """Genuinely observed on this fixture: LIME CERTIFIED (quality met)."""
    siblings, calibration = trusted
    doc = run.doc
    assert doc['status'] == 'PENDING_REVIEW' and doc['reason_code'] is None
    assert doc['lime_status'] == 'CERTIFIED'
    assert doc['lime'] is not None and doc['lime']['scale'] == 'calibrated_log_odds'
    assert doc['lime_meta']['quality_status'] == 'ACCEPTABLE_LOCAL_APPROXIMATION'
    assert doc['limitations'] == list(LIMITATIONS)
    assert doc['sibling_sha256s'] == siblings
    assert doc['panel_contract_sha256'] == PANEL_HASH
    assert doc['model_id'] == 'cai_real_da-a2_da_a2_resting_v1'
    stored = validate_synthetic_response(
        run.request, canonical(doc),
        trusted_sibling_sha256s=siblings, trusted_calibration=calibration)
    assert stored['assessment_id'] == run.request['assessment_id']
    assert stored['lime_status'] == 'CERTIFIED'
    assert stored['calibrated_research_score'] == doc['calibrated_research_score']


def test_result_hash_independently_reconstructed(run, trusted):
    siblings, _ = trusted
    # Rebuild the stored mapping inline from the wire rules (not via the harness).
    from backend.app.term1_c2.proposed_response import (
        BINDING_FIELDS as _BF, IDENTITY, RENAMED as _RN, SCORES, SIBLINGS as _SB)
    stored = {k: run.request[k] for k in _BF if k not in ('fence_token', 'worker_id')}
    stored.update({k: run.doc[k] for k in IDENTITY})
    stored.update({k: run.doc[k] for k in SCORES})
    stored.update({target: run.doc[source] for source, target in _RN.items()})
    stored['lime_status'] = run.doc['lime_status']
    stored.update({target: siblings[source] for source, target in _SB.items()})
    import hashlib
    digest = hashlib.sha256(canonical(stored)).hexdigest()
    assert digest == run.doc['result_sha256']


def test_numerical_and_shap_verification_agrees(run, predictor):
    outcome = verify_numerics(predictor=predictor, payload=run.payload, result=run.result)
    assert outcome['coalitions_evaluated'] == 32
    assert outcome['additivity_passed'] is True
    assert outcome['score_calibration_passed'] is True
    assert outcome['max_abs_discrepancy'] >= 0.0
    # The projected wire SHAP target matches the calibrated log-odds.
    assert abs(run.doc['shap']['target'] - run.doc['calibrated_log_odds']) <= 1e-9


def test_lime_withheld_when_registered_policy_unmet(predictor, trusted):
    """WITHHOLDING-ENFORCEMENT NEGATIVE CONTROL — not a quality measurement.

    A deliberately unstable stability report is injected to drive the
    registered policy's withholding path. This verifies enforcement of the
    registered LIME policy and the nullable-explanation contract; it does
    NOT measure the model's naturally observed LIME quality (which is
    CERTIFIED on this fixture — see the end-to-end test)."""
    from dataclasses import replace
    from ai.lime_explainability import LimeConfig
    from ai.lime_quality import LimeQualityPolicy
    from term1_ai_worker.scientific_wire import project_scientific
    siblings, calibration = trusted
    request = harness.build_request(inputs=INPUTS, units=UNITS, missing_reasons={})
    payload = {'synthetic': True, 'panel_id': 'da_a2_resting_v1',
               'features': dict(INPUTS), 'units': dict(UNITS), 'missing_reasons': {}}
    result = predictor.predict_research_only(
        payload, lime_config=LimeConfig(), lime_quality_policy=LimeQualityPolicy())
    unstable = replace(result, lime_stability=replace(result.lime_stability, min_pairwise_spearman=0.0))
    projection = project_scientific(unstable, predictor._calibrator)
    assert projection['lime_status'] == 'WITHHELD_QUALITY_NOT_MET'
    assert projection['lime'] is None
    doc = {key: request[key] for key in BINDING_FIELDS}
    doc.update(harness.IDENTITY)
    doc.update(projection)
    assert doc['lime_meta']['quality_status'] == 'QUALITY_NOT_MET'
    doc['sibling_sha256s'] = dict(siblings)
    doc['status'] = 'PENDING_REVIEW'
    doc['reason_code'] = None
    doc['result_sha256'] = harness.reconstructed_result_digest(request, doc, siblings)
    assert doc['lime_meta']['quality_status'] == 'QUALITY_NOT_MET'
    stored = validate_synthetic_response(
        request, canonical(doc),
        trusted_sibling_sha256s=siblings, trusted_calibration=calibration)
    assert stored['lime_status'] == 'WITHHELD_QUALITY_NOT_MET'


def test_inputs_echoed_exactly(run):
    assert run.request['inputs'] == INPUTS
    assert run.request['units'] == UNITS
    assert run.request['missing_reasons'] == {}
    for field in BINDING_FIELDS:
        assert run.doc[field] == run.request[field]


# --------------------------------------------------------------------------- #
# Negative controls — tampered responses must be refused
# --------------------------------------------------------------------------- #

def _validate(run, doc, trusted):
    siblings, calibration = trusted
    return validator_raises(run.request, doc, siblings, calibration)


def validator_raises(request, doc, siblings, calibration):
    with pytest.raises(ValueError) as exc:
        validate_synthetic_response(
            request, canonical(doc),
            trusted_sibling_sha256s=siblings, trusted_calibration=calibration)
    return exc


@pytest.mark.parametrize('field', BINDING_FIELDS)
def test_tampered_binding_field_refused(run, trusted, field):
    doc = dict(run.doc)
    value = doc[field]
    if isinstance(value, str):
        doc[field] = ('0' if value[:1] != '0' else '1') + value[1:]
    elif isinstance(value, int):
        doc[field] = value + 1
    _validate(run, doc, trusted)


@pytest.mark.parametrize('field', ('model_id', 'model_version', 'bundle_dir_name',
                                   'manifest_sha256', 'serving_eligibility',
                                   'clinical_use_authorized'))
def test_tampered_identity_refused(run, trusted, field):
    doc = dict(run.doc)
    value = doc[field]
    if type(value) is bool:
        doc[field] = not value
    else:
        doc[field] = value + 'tampered'
    _validate(run, doc, trusted)


def test_tampered_scores_refused(run, trusted):
    doc = dict(run.doc)
    doc['calibrated_research_score'] = 0.99
    _validate(run, doc, trusted)


def test_tampered_shap_attribution_refused(run, trusted):
    doc = json.loads(canonical(run.doc))
    doc['shap']['attributions']['age'] = doc['shap']['attributions']['age'] + 1e-3
    _validate(run, doc, trusted)


def test_tampered_calibration_meta_refused(run, trusted):
    doc = json.loads(canonical(run.doc))
    doc['calibration_meta']['intercept'] = doc['calibration_meta']['intercept'] + 0.5
    _validate(run, doc, trusted)


def test_tampered_sibling_digest_refused(run, trusted):
    doc = json.loads(canonical(run.doc))
    doc['sibling_sha256s']['model.joblib'] = '0' * 64
    _validate(run, doc, trusted)


def test_tampered_result_sha256_refused(run, trusted):
    doc = dict(run.doc)
    doc['result_sha256'] = '0' * 64
    _validate(run, doc, trusted)


def test_tampered_limitations_refused(run, trusted):
    doc = json.loads(canonical(run.doc))
    doc['limitations'] = list(doc['limitations'])[:-1]
    _validate(run, doc, trusted)


def test_tampered_status_refused(run, trusted):
    doc = dict(run.doc)
    doc['status'] = 'ACCEPTED'
    _validate(run, doc, trusted)


def test_extra_top_level_key_refused(run, trusted):
    doc = dict(run.doc)
    doc['diagnostic_comment'] = 'x'
    _validate(run, doc, trusted)


def test_missing_top_level_key_refused(run, trusted):
    doc = dict(run.doc)
    del doc['shap']
    _validate(run, doc, trusted)


def test_replayed_document_with_changed_binding_refused(run, trusted):
    replay = json.loads(canonical(run.doc))
    replay['generation'] = run.request['generation'] + 1
    _validate(run, replay, trusted)


# --------------------------------------------------------------------------- #
# Failure-response shapes — strict allow/deny
# --------------------------------------------------------------------------- #

def _failure_request(missing):
    if missing:
        inputs = {'age': 52, 'sex': 1, 'cp': 3, 'trestbps': None, 'restecg': 0}
        units = {'age': 'years'}
        reasons = {'trestbps': 'not_measured'}
    else:
        inputs, units, reasons = INPUTS, UNITS, {}
    return harness.build_request(inputs=inputs, units=units, missing_reasons=reasons)


@pytest.mark.parametrize('status,reason', [
    ('INFERENCE_UNAVAILABLE', 'real_ai_not_authorized'),
    ('INFERENCE_UNAVAILABLE', 'worker_unavailable'),
    ('INFERENCE_ERROR', 'worker_error'),
    ('INFERENCE_ERROR', 'artifact_integrity_failed'),
    ('INFERENCE_ERROR', 'malformed_worker_response'),
])
def test_failure_shapes_accepted(trusted, status, reason):
    siblings, calibration = trusted
    request = _failure_request(missing=False)
    doc = harness.failure_response(request, status, reason)
    assert validate_synthetic_response(
        request, canonical(doc), trusted_sibling_sha256s=siblings,
        trusted_calibration=calibration) is None


def test_failure_abstained_accepted_only_with_missing(trusted):
    siblings, calibration = trusted
    request = _failure_request(missing=True)
    doc = harness.failure_response(request, 'INFERENCE_ABSTAINED',
                                   'optional_panel_field_missing')
    assert validate_synthetic_response(
        request, canonical(doc), trusted_sibling_sha256s=siblings,
        trusted_calibration=calibration) is None
    request = _failure_request(missing=False)
    doc = harness.failure_response(request, 'INFERENCE_ABSTAINED',
                                   'optional_panel_field_missing')
    with pytest.raises(ValueError):
        validate_synthetic_response(
            request, canonical(doc), trusted_sibling_sha256s=siblings,
            trusted_calibration=calibration)


def test_failure_shape_extra_key_refused(trusted):
    siblings, calibration = trusted
    request = _failure_request(missing=False)
    doc = harness.failure_response(request, 'INFERENCE_UNAVAILABLE', 'worker_unavailable')
    doc['note'] = 'x'
    with pytest.raises(ValueError):
        validate_synthetic_response(
            request, canonical(doc), trusted_sibling_sha256s=siblings,
            trusted_calibration=calibration)


def test_failure_shape_unknown_reason_refused(trusted):
    siblings, calibration = trusted
    request = _failure_request(missing=False)
    doc = harness.failure_response(request, 'INFERENCE_UNAVAILABLE', 'oops')
    with pytest.raises(ValueError):
        validate_synthetic_response(
            request, canonical(doc), trusted_sibling_sha256s=siblings,
            trusted_calibration=calibration)


# --------------------------------------------------------------------------- #
# Request schema refusal — exact, closed, duplicate-free
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize('patch', [
    {'schema_version': 'term1.c2.result/v2'},
    {'panel_contract_sha256': '0' * 64},
    {'panel_id': 'wrong_panel'},
    {'source_kind': 'clinical_production'},
    {'source_contract_version': 'term1.c2.intake/v2'},
    {'generation': 2 ** 63},
    {'lime_seed': 2 ** 32},
])
def test_request_contract_refused(patch):
    doc = {'assessment_id': str(uuid.uuid4()), 'attempt_id': str(uuid.uuid4()),
           'snapshot_id': str(uuid.uuid4()), 'schema_version': 'term1.c2.result/v1',
           'generation': 1, 'fence_token': 'f' * 64, 'worker_id': 'w',
           'snapshot_sha256': 'e' * 64, 'panel_id': 'da_a2_resting_v1',
           'panel_version': '1.0.0', 'panel_contract_sha256': PANEL_HASH,
           'source_contract_version': 'term1.c2.intake/v1',
           'source_kind': 'synthetic_demo_patient_manual',
           'inputs': INPUTS, 'units': UNITS, 'missing_reasons': {},
           'lime_seed': 20261026}
    doc.update(patch)
    with pytest.raises(ValueError):
        validate_request(canonical(doc))


def test_request_duplicate_key_refused():
    raw = b'{"assessment_id": "%s", "assessment_id": "%s"}' % (uuid.uuid4().bytes.hex().encode(), uuid.uuid4().bytes.hex().encode())
    with pytest.raises(ValueError):
        validate_request(raw)


# --------------------------------------------------------------------------- #
# Live loopback — the disabled worker refuses everything, deterministically
# --------------------------------------------------------------------------- #

@pytest.fixture
def server():
    srv = DisabledWorkerServer(0, TOKEN)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield srv
    srv.shutdown()
    srv.server_close()
    thread.join(timeout=5)


def _payload():
    return {'assessment_id': str(uuid.uuid4()), 'attempt_id': str(uuid.uuid4()),
            'snapshot_id': str(uuid.uuid4()), 'schema_version': 'term1.c2.result/v1',
            'generation': 1, 'fence_token': 'f' * 64, 'worker_id': 'w',
            'snapshot_sha256': 'e' * 64, 'panel_id': 'da_a2_resting_v1',
            'panel_version': '1.0.0', 'panel_contract_sha256': PANEL_HASH,
            'source_contract_version': 'term1.c2.intake/v1',
            'source_kind': 'synthetic_demo_patient_manual',
            'inputs': INPUTS, 'units': UNITS, 'missing_reasons': {},
            'lime_seed': 20261026}


def test_loopback_worker_refuses_inference(server):
    client = DisabledWorkerClient(f'http://127.0.0.1:{server.server_address[1]}', TOKEN)
    with pytest.raises(WorkerUnavailable) as exc:
        client.probe(_payload())
    assert str(exc.value) == 'real_ai_not_authorized'


def test_loopback_replay_refused_identically(server):
    client = DisabledWorkerClient(f'http://127.0.0.1:{server.server_address[1]}', TOKEN)
    payload = _payload()
    for _ in range(2):
        with pytest.raises(WorkerUnavailable) as exc:
            client.probe(payload)
        assert str(exc.value) == 'real_ai_not_authorized'


def _raw_post(port, path, headers, body=b'{}'):
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
    conn.putrequest('POST', path, skip_host=True)
    for name, value in headers:
        conn.putheader(name, value)
    conn.endheaders(body)
    resp = conn.getresponse()
    raw = resp.read()
    conn.close()
    return resp.status, raw


def test_loopback_wrong_path_refused(server):
    port = server.server_address[1]
    headers = [('Authorization', 'Bearer ' + TOKEN), ('Content-Type', 'application/json'),
               ('Content-Length', '2')]
    status, raw = _raw_post(port, '/internal/ai/v1/infer/extra', headers, b'{}')
    assert status == 404 and json.loads(raw) == {'code': 'not_found'}


def test_loopback_wrong_token_refused(server):
    port = server.server_address[1]
    headers = [('Authorization', 'Bearer ' + 'cd' * 32), ('Content-Type', 'application/json'),
               ('Content-Length', '2')]
    status, raw = _raw_post(port, '/internal/ai/v1/infer', headers, b'{}')
    assert status == 401 and json.loads(raw) == {'code': 'authentication_required'}


def test_loopback_oversized_content_length_refused(server):
    port = server.server_address[1]
    headers = [('Authorization', 'Bearer ' + TOKEN), ('Content-Type', 'application/json'),
               ('Content-Length', '99999')]
    status, raw = _raw_post(port, '/internal/ai/v1/infer', headers, b'{}')
    assert status == 413 and json.loads(raw) == {'code': 'payload_too_large'}


# --------------------------------------------------------------------------- #
# Static guarantees — the operational backend remains disabled
# --------------------------------------------------------------------------- #

def test_harness_import_roots_stay_inert():
    """Coarse static guard: no dispatch/persistence/network roots.

    This AST check is a coarse guard, NOT transitive process or filesystem
    isolation evidence. Isolation is established by test-only entrypoints
    and by nothing importing the harness on an operational path."""
    forbidden = ('backend.app.main', 'backend.app.term1', 'backend.app.term1_c2_documents',
                 'sqlite3', 'requests', 'httpx', 'grpc', 'subprocess', 'pickle', 'os',
                 'shutil')
    source = (REPO_ROOT / 'term1_ai_worker' / 'synthetic_ipc_harness.py').read_text(encoding='utf-8')
    tree = ast.parse(source)
    for node in ast.walk(tree):
        module = None
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or '']
        else:
            continue
        for name in names:
            for bad in forbidden:
                assert not (name == bad or name.startswith(bad + '.')), (name, bad)


def test_disabled_worker_has_no_success_path():
    source = (REPO_ROOT / 'backend' / 'app' / 'term1_c2' / 'worker.py').read_text(encoding='utf-8')
    assert source.count('real_ai_not_authorized') == 1
    assert 'PENDING_REVIEW' not in source
    main_source = (REPO_ROOT / 'backend' / 'app' / 'main.py').read_text(encoding='utf-8')
    assert 'term1_c2.worker' not in main_source


def test_verify_local_bundle_gates_unchanged():
    source = (REPO_ROOT / 'term1_ai_worker' / 'verify_local_bundle.py').read_text(encoding='utf-8')
    assert "Refusal('producer_compatibility_unproven')" in source
    assert "Refusal('deserialization_custody_unproven')" in source
    assert "Refusal('verified_byte_loader_not_implemented')" in source
    assert 'conditional_historical' not in source
