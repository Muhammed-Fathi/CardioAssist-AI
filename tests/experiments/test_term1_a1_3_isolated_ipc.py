"""A1.3-F03/F04 — actual isolated synthetic IPC across a process boundary.

Spawns the TEST-ONLY isolated synthetic worker (``term1_ai_worker.synthetic_ipc_worker``)
as a separate process, completes real bounded loopback HTTP round-trips, and
independently validates what arrives on the backend side — the ACTUAL received
bytes are validated with no normalization (duplicate keys at any depth, invalid
UTF-8, non-finite constants and non-canonical encodings are refused).

Evidence classification:
* Genuinely-observed synthetic outcomes on the executed fixtures (CERTIFIED
  LIME status, 32-coalition numerics, abstentions) are asserted as observed.
* Deliberately-forced outcomes (unstable stability report injected to drive
  LIME withholding) are withholding-enforcement negative controls; they verify
  enforcement, NOT the model's natural LIME quality.

Completion/replay eligibility exercised by the in-memory ``CompletionLedger``
is test-only; the production CAS obligation (fence consume, generation
compare-and-swap, atomic exactly-once completion under the SAFE_SCOPE barrier
and ``tr_result_insert_forbidden``) remains A1.4 scope and is untouched.
"""
import http.client
import http.server
import json
import math
import os
import signal
import socket
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

import pytest

from backend.app.term1_c2.worker_client import DisabledWorkerClient, WorkerUnavailable
from term1_ai_worker import synthetic_ipc_harness as harness

REPO_ROOT = Path(__file__).resolve().parents[2]
TOKEN = 'ab' * 32
INPUTS = {'age': 52, 'sex': 1, 'cp': 3, 'trestbps': 130, 'restecg': 0}
UNITS = {'age': 'years', 'trestbps': 'mmHg'}


@pytest.fixture(scope='module')
def package(tmp_path_factory):
    root = tmp_path_factory.mktemp('a13_ipc_artifact')
    return harness.build_synthetic_development_package(root)


@pytest.fixture(scope='module')
def substitute_package(tmp_path_factory):
    """A SECOND, independently valid synthetic package, correctly HMAC-signed."""
    root = tmp_path_factory.mktemp('a13_ipc_substitute')
    return harness.build_synthetic_development_package(root, name='a13_synthetic_ipc_substitute_v1')


@pytest.fixture(scope='module')
def captured(package):
    return harness.capture_development_inventory(package.bundle_dir)


@pytest.fixture(scope='module')
def identity(package, captured):
    return harness.artifact_identity_from_capture(package.bundle_dir.name, captured)


@pytest.fixture(scope='module')
def expected_binding(package):
    """Immutable expected binding, established parent-side BEFORE any spawn."""
    return harness.authenticate_and_bind_development_capture(
        package.bundle_dir, signing_key=package.signing_key)


@pytest.fixture(scope='module')
def binding_file(tmp_path_factory, expected_binding):
    path = tmp_path_factory.mktemp('a13_binding') / 'expected_artifact_binding.json'
    path.write_bytes(harness.canonical(expected_binding))
    return path


@pytest.fixture(scope='module')
def siblings(captured):
    return harness.trusted_sibling_digests_from_capture(captured)


@pytest.fixture(scope='module')
def calibration(captured):
    return harness.trusted_calibration_from_capture(captured)


def _child_env():
    env = {'PATH': os.environ.get('PATH', ''), 'LANG': 'C.UTF-8',
           'CARDIOASSIST_AI_SYNTHETIC_IPC_TOKEN': TOKEN}
    # The real Python interpreter on Windows can refuse to start without
    # SystemRoot; preserve the Windows process essentials when present.
    for key in ('SystemRoot', 'WINDIR', 'TEMP', 'TMP', 'USERPROFILE', 'PATHEXT'):
        value = os.environ.get(key)
        if value:
            env[key] = value
    return env


def _spawn(package, *, token=TOKEN, binding_path=None, claims_path=None, load_marker_path=None,
           load_entry_marker_path=None, ready_timeout_s=30.0):
    env = _child_env()
    if token is not None:
        env['CARDIOASSIST_AI_SYNTHETIC_IPC_TOKEN'] = token
    args = [sys.executable, '-u', '-m', 'term1_ai_worker.synthetic_ipc_worker',
            '--bundle-dir', str(package.bundle_dir),
            '--trusted-root', str(package.trusted_root),
            '--key-path', str(package.key_path),
            '--expected-source-sha256', harness.SYNTHETIC_ARTIFACT_SOURCE_SHA256,
            '--expected-binding-path', str(binding_path),
            '--port', '0']
    if claims_path is not None:
        args += ['--execution-claims-path', str(claims_path)]
    if load_marker_path is not None:
        args += ['--load-marker-path', str(load_marker_path)]
    if load_entry_marker_path is not None:
        args += ['--load-entry-marker-path', str(load_entry_marker_path)]
    proc = subprocess.Popen(args, cwd=str(REPO_ROOT), env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    ready: dict[str, bytes] = {}

    def _read_ready():
        ready['line'] = proc.stdout.readline()

    reader = threading.Thread(target=_read_ready, daemon=True)
    reader.start()
    reader.join(ready_timeout_s)
    line = ready.get('line', b'')
    if reader.is_alive() or not line:
        proc.kill()
        proc.wait(timeout=5)
        raise AssertionError('worker did not emit READY within the readiness bound')
    decoded = line.decode('utf-8', errors='replace').strip()
    if not decoded.startswith('READY '):
        proc.kill()
        proc.wait(timeout=5)
        raise AssertionError(f'worker failed to start: {decoded!r}')
    return proc, int(decoded[len('READY '):])


def _request(missing=None, ids=None, **overrides):
    if missing:
        inputs = {'age': 52, 'sex': 1, 'cp': 3, 'trestbps': None, 'restecg': 0}
        units = {'age': 'years'}
        reasons = {'trestbps': 'not_measured'}
    else:
        inputs, units, reasons = INPUTS, UNITS, {}
    return harness.build_request(inputs=inputs, units=units, missing_reasons=reasons,
                                 ids=ids, **overrides)


def _teardown(proc):
    if proc.poll() is not None:
        return
    try:
        # The one-shot worker shuts itself down ~0.25s after answering;
        # give it a chance to exit naturally before signalling.
        proc.wait(timeout=2.0)
        return
    except subprocess.TimeoutExpired:
        pass
    try:
        proc.terminate()
        proc.wait(timeout=5)
    except Exception:
        proc.kill()
        proc.wait(timeout=5)


def _port_closed(port) -> bool:
    try:
        with socket.create_connection(('127.0.0.1', port), timeout=1):
            return False
    except OSError:
        return True


def _terminated_cleanly(proc):
    """Platform-specific termination semantics without weakening the check."""
    assert proc.poll() is not None, 'process must have terminated'
    if os.name == 'posix':
        assert proc.returncode == -signal.SIGKILL
    else:  # Windows: TerminateProcess yields a non-zero exit code, not a signal
        assert proc.returncode not in (0, None)


# --------------------------------------------------------------------------- #
# End-to-end across the real boundary
# --------------------------------------------------------------------------- #

def test_full_isolated_ipc_pending_review(package, binding_file, identity, siblings, calibration,
                                          tmp_path):
    marker = tmp_path / 'loader_completed.marker'
    entry_marker = tmp_path / 'loader_entered.marker'
    proc, port = _spawn(package, binding_path=binding_file,
                        load_marker_path=marker, load_entry_marker_path=entry_marker)
    try:
        request = _request()
        status, body = harness.synthetic_post(port, request, token=TOKEN, deadline_s=30.0)
        doc = json.loads(body)
        assert status == 200
        assert doc['status'] == 'PENDING_REVIEW'
        assert doc['bundle_dir_name'] == 'a13_synthetic_ipc_artifact_v1'
        # The ACTUAL received bytes are validated — nothing is normalized.
        stored = harness.validate_wire_bytes(
            request, body, sibling_sha256s=siblings,
            trusted_calibration=calibration, expected_identity=identity)
        assert stored['lime_status'] == 'CERTIFIED'
        # Positive control: BOTH test-only markers are observable on the
        # genuine successful synthetic path.
        assert json.loads(entry_marker.read_text(encoding='utf-8')) == {'loader_entered': True}
        assert json.loads(marker.read_text(encoding='utf-8')) == {'loader_completed': True}
    finally:
        _teardown(proc)
    proc.wait(timeout=10)
    assert proc.returncode == 0
    assert _port_closed(port)


def test_isolated_abstention_for_optional_missing_field(package, binding_file, identity, siblings, calibration):
    proc, port = _spawn(package, binding_path=binding_file)
    try:
        request = _request(missing={'trestbps': 'not_measured'})
        status, body = harness.synthetic_post(port, request, token=TOKEN, deadline_s=30.0)
        doc = json.loads(body)
        assert status == 200
        assert doc['status'] == 'INFERENCE_ABSTAINED'
        assert doc['reason_code'] == 'optional_panel_field_missing'
        assert 'calibrated_research_score' not in doc
        assert harness.validate_wire_bytes(
            request, body, sibling_sha256s=siblings,
            trusted_calibration=calibration, expected_identity=identity) is None
    finally:
        _teardown(proc)
    proc.wait(timeout=10)
    assert proc.returncode == 0


def test_worker_failure_shape_is_fail_closed(tmp_path):
    """If the artifact context is broken, the worker emits the failure shape."""
    fake_root = tmp_path / 'nonexistent'
    env = _child_env()
    env['CARDIOASSIST_AI_SYNTHETIC_IPC_TOKEN'] = TOKEN
    # A binding file that cannot possibly match the (missing) capture
    binding_path = tmp_path / 'expected_artifact_binding.json'
    binding_path.write_text('{}', encoding='utf-8')
    proc = subprocess.Popen(
        [sys.executable, '-u', '-m', 'term1_ai_worker.synthetic_ipc_worker',
         '--bundle-dir', str(fake_root / 'no_such_bundle'),
         '--trusted-root', str(fake_root),
         '--key-path', str(fake_root / 'no_key'),
         '--expected-source-sha256', harness.SYNTHETIC_ARTIFACT_SOURCE_SHA256,
         '--expected-binding-path', str(binding_path)],
        cwd=str(REPO_ROOT), env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    ready: dict[str, bytes] = {}

    def _read_ready():
        ready['line'] = proc.stdout.readline()

    reader = threading.Thread(target=_read_ready, daemon=True)
    reader.start()
    reader.join(10.0)
    line = ready.get('line', b'')
    assert line.startswith(b'READY ')
    port = int(line.decode()[6:])
    request = _request()
    status, body = harness.synthetic_post(port, request, token=TOKEN, deadline_s=15.0)
    doc = json.loads(body)
    assert status == 200
    assert doc['status'] == 'INFERENCE_ERROR' and doc['reason_code'] == 'worker_error'
    assert 'calibrated_research_score' not in doc
    # Failure shapes validate against caller-supplied trusted bindings with no scores
    assert harness.validate_wire_bytes(
        request, body, sibling_sha256s=harness.fabricated_sibling_digests(),
        trusted_calibration={'intercept': 1.0, 'slope': 1.0, 'input_link': 'exact_raw_log_odds',
                             'fit_scope': 'FULL_DEVELOPMENT_OOF_FINAL',
                             'development_prevalence': 0.5}) is None
    proc.wait(timeout=10)
    assert proc.returncode == 0


# --------------------------------------------------------------------------- #
# Framing, auth, caps, deadlines, termination
# --------------------------------------------------------------------------- #

def test_wrong_token_refused_before_artifact_access(package, binding_file):
    proc, port = _spawn(package, binding_path=binding_file)
    try:
        request = _request()
        status, body = harness.synthetic_post(port, request, token='cd' * 32, deadline_s=5.0)
        assert (status, json.loads(body)) == (401, {'code': 'authentication_required'})
    finally:
        _teardown(proc)


def test_wrong_path_refused(package, binding_file):
    proc, port = _spawn(package, binding_path=binding_file)
    try:
        conn = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
        conn.request('POST', '/internal/ai/v1/infer/extra', body=b'{}',
                     headers={'Authorization': 'Bearer ' + TOKEN,
                              'Content-Type': 'application/json'})
        resp = conn.getresponse()
        assert resp.status == 404 and json.loads(resp.read()) == {'code': 'not_found'}
        conn.close()
    finally:
        _teardown(proc)


def test_oversize_content_length_refused(package, binding_file):
    proc, port = _spawn(package, binding_path=binding_file)
    try:
        conn = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
        conn.putrequest('POST', '/internal/ai/v1/infer', skip_host=False)
        conn.putheader('Authorization', 'Bearer ' + TOKEN)
        conn.putheader('Content-Type', 'application/json')
        conn.putheader('Content-Length', '99999')
        conn.endheaders(b'{}')
        resp = conn.getresponse()
        assert resp.status == 413 and json.loads(resp.read()) == {'code': 'payload_too_large'}
        conn.close()
    finally:
        _teardown(proc)


def test_malformed_json_refused(package, binding_file):
    proc, port = _spawn(package, binding_path=binding_file)
    try:
        request = _request()
        body = harness.canonical(request)[:-5] + b'BROKEN'
        conn = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
        conn.request('POST', '/internal/ai/v1/infer', body=body,
                     headers={'Authorization': 'Bearer ' + TOKEN,
                              'Content-Type': 'application/json'})
        resp = conn.getresponse()
        assert resp.status == 400 and json.loads(resp.read()) == {'code': 'malformed_request'}
        conn.close()
    finally:
        _teardown(proc)


def test_truncated_body_refused(package, binding_file):
    proc, port = _spawn(package, binding_path=binding_file)
    try:
        request = _request()
        body = harness.canonical(request)
        conn = socket.create_connection(('127.0.0.1', port), timeout=10)
        conn.sendall((f'POST /internal/ai/v1/infer HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n'
                      f'Authorization: Bearer {TOKEN}\r\nContent-Type: application/json\r\n'
                      f'Content-Length: {len(body)}\r\nConnection: close\r\n\r\n').encode() + body[:40])
        conn.shutdown(socket.SHUT_WR)
        reply = conn.recv(4096)
        conn.close()
        # worker observes truncation and either answers 400 or closes; never a score
        assert (not reply) or reply.startswith(b'HTTP/1.1 400')
    finally:
        _teardown(proc)


def _fake_server(handler):
    class FakeHandler(http.server.BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def log_message(self, *args):
            pass

        def do_POST(self):
            handler(self)

        def do_GET(self):
            handler(self)

    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), FakeHandler)
    thread = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': 0.05}, daemon=True)
    thread.start()
    return server


def test_response_size_cap_refused_by_client():
    def handler(self):
        payload = b' ' * 600_000
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)
        self.close_connection = True
    server = _fake_server(handler)
    try:
        with pytest.raises(harness.SyntheticIpcError, match='content_length'):
            harness.synthetic_post(server.server_address[1], _request(), token=TOKEN, deadline_s=5.0)
    finally:
        server.shutdown()


def test_deadline_expiry_refused():
    def handler(self):
        time.sleep(2.0)
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', '2')
        self.end_headers()
        self.wfile.write(b'{}')
        self.close_connection = True
    server = _fake_server(handler)
    try:
        with pytest.raises(harness.SyntheticIpcError, match='deadline_exceeded'):
            harness.synthetic_post(server.server_address[1], _request(), token=TOKEN, deadline_s=0.5)
    finally:
        server.shutdown()


def test_truncated_response_refused():
    def handler(self):
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', '5000')
        self.end_headers()
        self.wfile.write(b'{"partial":')
        self.close_connection = True
    server = _fake_server(handler)
    try:
        with pytest.raises(harness.SyntheticIpcError, match='truncated'):
            harness.synthetic_post(server.server_address[1], _request(), token=TOKEN, deadline_s=5.0)
    finally:
        server.shutdown()


def test_response_content_type_refused():
    def handler(self):
        payload = b'{}'
        self.send_response(200)
        self.send_header('Content-Type', 'text/plain')
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)
        self.close_connection = True
    server = _fake_server(handler)
    try:
        with pytest.raises(harness.SyntheticIpcError, match='content_type'):
            harness.synthetic_post(server.server_address[1], _request(), token=TOKEN, deadline_s=5.0)
    finally:
        server.shutdown()


def test_ambiguous_transfer_encoding_framing_refused():
    def handler(self):
        payload = b'{}'
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(payload)))
        self.send_header('Transfer-Encoding', 'chunked')
        self.end_headers()
        self.wfile.write(payload)
        self.close_connection = True
    server = _fake_server(handler)
    try:
        with pytest.raises(harness.SyntheticIpcError, match='transfer_encoding'):
            harness.synthetic_post(server.server_address[1], _request(), token=TOKEN, deadline_s=5.0)
    finally:
        server.shutdown()


def test_worker_terminated_before_response(package, binding_file):
    """Worker killed before answering: the client observes an error, never a score."""
    proc, port = _spawn(package, binding_path=binding_file)
    proc.kill()
    proc.wait(timeout=10)
    _terminated_cleanly(proc)
    with pytest.raises(harness.SyntheticIpcError):
        harness.synthetic_post(port, _request(), token=TOKEN, deadline_s=2.0)
    assert _port_closed(port)


def test_disabled_worker_refuses_unexpected_success():
    """The operational disabled client refuses a 200/redirect/extra body."""

    def handler(self):
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', '2')
        self.end_headers()
        self.wfile.write(b'{}')
        self.close_connection = True
    server = _fake_server(handler)
    try:
        client = DisabledWorkerClient(f'http://127.0.0.1:{server.server_address[1]}', TOKEN)
        with pytest.raises(WorkerUnavailable):
            client.probe(_request())
    finally:
        server.shutdown()


# --------------------------------------------------------------------------- #
# A13-R2-01 — independent expected artifact binding; substitution refused pre-load
# --------------------------------------------------------------------------- #

def test_substituted_valid_package_refused_before_load(
        package, substitute_package, binding_file, tmp_path):
    """A SECOND valid, correctly HMAC-signed synthetic package, spawned with the
    FIRST package's immutable expected binding, must be refused BEFORE any
    deserialization; the loader must not run."""
    marker = tmp_path / 'loader_completed.marker'
    entry_marker = tmp_path / 'loader_entered.marker'
    claims = tmp_path / 'execution_claims.txt'
    proc, port = _spawn(substitute_package, binding_path=binding_file,
                        load_marker_path=marker,
                        load_entry_marker_path=entry_marker, claims_path=claims)
    try:
        request = _request()
        status, body = harness.synthetic_post(port, request, token=TOKEN, deadline_s=30.0)
        doc = json.loads(body)
        assert status == 200
        assert doc['status'] == 'INFERENCE_ERROR' and doc['reason_code'] == 'worker_error'
        assert 'calibrated_research_score' not in doc
        # The loader was never entered for the substituted package, let alone
        # completed. The entry marker is the pre-load guarantee; the completion
        # marker alone would prove only absence of successful completion.
        assert not entry_marker.exists()
        assert not marker.exists()
        # Execution entered exactly once (the claim), but the artifact load did not happen.
        assert claims.read_text(encoding='ascii') == 'claim 1\n'
    finally:
        _teardown(proc)
    proc.wait(timeout=10)
    assert proc.returncode == 0


def test_expected_binding_mismatch_refused_in_process(package, tmp_path):
    captured = harness.capture_development_inventory(package.bundle_dir)
    harness.authenticate_synthetic_development_capture(
        captured, signing_key=package.signing_key,
        expected_manifest_sha256=harness.capture_sha256(captured, 'manifest.json'))
    binding = harness.build_expected_artifact_binding(package.bundle_dir.name, captured)
    foreign = dict(binding)
    foreign['manifest_sha256'] = 'e' * 64
    marker = tmp_path / 'loader_completed.marker'
    entry_marker = tmp_path / 'loader_entered.marker'
    with pytest.raises(ValueError, match='expected_artifact_binding_mismatch'):
        harness.executor_handle(
            bundle_dir=package.bundle_dir, trusted_root=package.trusted_root,
            signing_key=package.signing_key,
            expected_source_sha256=harness.SYNTHETIC_ARTIFACT_SOURCE_SHA256,
            request=_request(), expected_binding=foreign,
            load_marker_path=marker, load_entry_marker_path=entry_marker)
    assert not entry_marker.exists()
    assert not marker.exists()


def test_expected_binding_required_in_process(package, tmp_path):
    with pytest.raises(ValueError, match='expected_artifact_binding_required'):
        harness.executor_handle(
            bundle_dir=package.bundle_dir, trusted_root=package.trusted_root,
            signing_key=package.signing_key,
            expected_source_sha256=harness.SYNTHETIC_ARTIFACT_SOURCE_SHA256,
            request=_request())


def test_expected_binding_must_match_capture_exactly(package):
    binding = harness.authenticate_and_bind_development_capture(
        package.bundle_dir, signing_key=package.signing_key)
    captured = harness.capture_development_inventory(package.bundle_dir)
    rebuilt = harness.build_expected_artifact_binding(package.bundle_dir.name, captured)
    assert binding == rebuilt
    # Substitution of any single digest changes the comparison.
    for key in ('manifest_sha256', 'source_sha256', 'bundle_dir_name',
                'model_id', 'model_version', 'protocol_id', 'execution_profile',
                'panel_id', 'panel_version', 'panel_contract_sha256'):
        tampered = dict(binding)
        tampered[key] = ('f' * 64) if key.endswith('sha256') else 'substituted'
        assert tampered != rebuilt


# --------------------------------------------------------------------------- #
# A13-R2-02 — raw received bytes; no normalization before strict parsing
# --------------------------------------------------------------------------- #

def _raw_pending(package, binding_file, request):
    proc, port = _spawn(package, binding_path=binding_file)
    try:
        status, body = harness.synthetic_post(port, request, token=TOKEN, deadline_s=30.0)
    finally:
        _teardown(proc)
    proc.wait(timeout=10)
    return status, body


def test_transported_result_matches_verified_artifact_numerics(
        package, binding_file, identity, siblings, calibration):
    """Independent numerical comparison of the ACTUAL transported result against
    the verified synthetic artifact and the request payload."""
    import math
    import numpy as np
    from ai.panels import DA_A2_RESTING_PANEL, validate_clinical_record

    request = _request()
    status, body = _raw_pending(package, binding_file, request)
    assert status == 200
    doc = json.loads(body)
    assert doc['status'] == 'PENDING_REVIEW'

    captured = harness.capture_development_inventory(package.bundle_dir)
    manifest_sha = harness.capture_sha256(captured, 'manifest.json')
    predictor = harness.load_artifact_predictor(
        package.bundle_dir, captured, signing_key=package.signing_key,
        trusted_root=package.trusted_root, manifest_sha256=manifest_sha)

    payload = {'synthetic': True, 'panel_id': DA_A2_RESTING_PANEL.panel_id,
               'features': dict(request['inputs']), 'units': dict(request['units']),
               'missing_reasons': dict(request['missing_reasons'])}
    record = validate_clinical_record(payload, predictor.panel, require_synthetic=True)
    encoded = np.asarray(predictor._preprocessor.transform(record.as_row_array()),
                         dtype=np.float64)
    estimator = predictor._estimator
    calibrator = predictor._calibrator
    raw_log_odds = float(estimator.decision_function(encoded)[0])
    calibrated_log_odds = float(calibrator.intercept) + float(calibrator.slope) * raw_log_odds
    probability = 1.0 / (1.0 + math.exp(-calibrated_log_odds))

    assert doc['raw_model_log_odds'] == pytest.approx(raw_log_odds, rel=0, abs=1e-9)
    assert doc['calibrated_log_odds'] == pytest.approx(calibrated_log_odds, rel=0, abs=1e-9)
    assert doc['calibrated_research_score'] == pytest.approx(probability, rel=0, abs=1e-9)
    assert doc['shap']['base_value'] + sum(doc['shap']['attributions'].values()) \
        == pytest.approx(doc['shap']['target'], rel=0, abs=1e-9)
    assert doc['shap']['target'] == pytest.approx(calibrated_log_odds, rel=0, abs=1e-9)


def test_raw_bytes_duplicate_top_level_key_refused(
        package, binding_file, identity, siblings, calibration):
    request = _request()
    status, body = _raw_pending(package, binding_file, request)
    assert status == 200
    assert body.endswith(b'}')
    dup = body[:-1] + b',"status":"PENDING_REVIEW"}'  # status already present
    with pytest.raises(ValueError):
        harness.validate_wire_bytes(request, dup, sibling_sha256s=siblings,
                                    trusted_calibration=calibration,
                                    expected_identity=identity)


def test_raw_bytes_duplicate_nested_key_refused(
        package, binding_file, identity, siblings, calibration):
    import re
    request = _request()
    status, body = _raw_pending(package, binding_file, request)
    assert status == 200
    match = re.search(rb'"model\.joblib":"([0-9a-f]{64})"', body)
    assert match is not None
    digest = match.group(1)
    nested_dup = body.replace(
        match.group(0),
        b'"model.joblib":"' + digest + b'","model.joblib":"' + digest + b'"', 1)
    with pytest.raises(ValueError):
        harness.validate_wire_bytes(request, nested_dup, sibling_sha256s=siblings,
                                    trusted_calibration=calibration,
                                    expected_identity=identity)


def test_raw_bytes_invalid_utf8_refused(identity, siblings, calibration):
    raw = b'{"status":"INFERENCE_ABSTAINED",\xff\xfe'
    with pytest.raises(ValueError):
        harness.validate_wire_bytes(_request(), raw, sibling_sha256s=siblings,
                                    trusted_calibration=calibration,
                                    expected_identity=identity)


def test_raw_bytes_nonfinite_refused(
        package, binding_file, identity, siblings, calibration):
    request = _request()
    status, body = _raw_pending(package, binding_file, request)
    assert status == 200
    import re
    nonfinite, count = re.subn(rb'"calibrated_log_odds":[-0-9.e]+',
                               rb'"calibrated_log_odds":1e999', body)
    assert count == 1
    # json parses 1e999 to inf; the strict non-finite guard must refuse it
    with pytest.raises(ValueError):
        harness.validate_wire_bytes(request, nonfinite, sibling_sha256s=siblings,
                                    trusted_calibration=calibration,
                                    expected_identity=identity)


def test_raw_bytes_nan_constant_refused(identity, siblings, calibration):
    raw = b'{"status":"INFERENCE_ERROR","reason_code":"worker_error","x":NaN}'
    with pytest.raises(ValueError):
        harness.validate_wire_bytes(_request(), raw, sibling_sha256s=siblings,
                                    trusted_calibration=calibration,
                                    expected_identity=identity)


def test_raw_bytes_wrong_identity_recomputed_hash_refused(
        package, binding_file, identity, siblings, calibration):
    request = _request()
    status, body = _raw_pending(package, binding_file, request)
    assert status == 200
    doc = json.loads(body)
    doc['model_version'] = '9.9.9-forged'
    doc['result_sha256'] = harness.reconstructed_result_digest(request, doc, siblings)
    forged = harness.canonical(doc)
    with pytest.raises(ValueError):
        harness.validate_wire_bytes(request, forged, sibling_sha256s=siblings,
                                    trusted_calibration=calibration,
                                    expected_identity=identity)


# --------------------------------------------------------------------------- #
# A13-R2-03 — bounded single-execution claim; genuine concurrent control
# --------------------------------------------------------------------------- #

def test_concurrent_requests_exactly_one_executes(package, binding_file, tmp_path):
    claims = tmp_path / 'execution_claims.txt'
    proc, port = _spawn(package, binding_path=binding_file, claims_path=claims)
    barrier = threading.Barrier(3)
    results: dict[int, tuple[int, bytes]] = {}

    def _fire(index):
        request = _request()
        barrier.wait(timeout=10)
        results[index] = harness.synthetic_post(port, request, token=TOKEN, deadline_s=30.0)

    threads = [threading.Thread(target=_fire, args=(i,)) for i in range(2)]
    try:
        for thread in threads:
            thread.start()
        barrier.wait(timeout=10)
        for thread in threads:
            thread.join(timeout=35)
        assert len(results) == 2
        statuses = sorted(status for status, _ in results.values())
        assert statuses == [200, 409]
        for status, body in results.values():
            if status == 409:
                assert json.loads(body) == {'code': 'single_execution_claimed'}
            else:
                assert json.loads(body)['status'] == 'PENDING_REVIEW'
        assert claims.read_text(encoding='ascii') == 'claim 1\n'
    finally:
        _teardown(proc)
    proc.wait(timeout=10)
    assert proc.returncode == 0
    assert _port_closed(port)


# --------------------------------------------------------------------------- #
# Replay, duplicates, fences — test-only bounded guard; production CAS is A1.4
# --------------------------------------------------------------------------- #

def test_exact_same_response_replay_refused_by_ledger():
    request = _request()
    ledger = harness.CompletionLedger()
    first = ledger.consume(request)
    assert first['completion'] == 'CONSUMED'
    with pytest.raises(harness.SyntheticIpcError, match='duplicate_completion'):
        ledger.consume(request)


def test_different_generation_same_fence_refused_by_ledger():
    request = _request()
    ledger = harness.CompletionLedger()
    ledger.consume(request)
    replay = _request(ids={'assessment_id': request['assessment_id'],
                           'attempt_id': request['attempt_id'],
                           'snapshot_id': request['snapshot_id']},
                      generation=request['generation'] + 1)
    with pytest.raises(harness.SyntheticIpcError, match='completion_fence_mismatch'):
        ledger.consume(replay)


def test_response_from_different_attempt_refused_by_validator(package, binding_file, identity, siblings, calibration):
    status, body = _raw_pending(package, binding_file, _request())
    assert status == 200
    other = _request()  # fresh attempt ids
    with pytest.raises(ValueError):
        harness.validate_wire_bytes(other, body, sibling_sha256s=siblings,
                                    trusted_calibration=calibration,
                                    expected_identity=identity)


def test_response_with_mutated_binding_refused_by_validator(package, binding_file, identity, siblings, calibration):
    request = _request()
    status, body = _raw_pending(package, binding_file, request)
    assert status == 200
    doc = json.loads(body)
    doc['snapshot_id'] = str(uuid.uuid4())
    with pytest.raises(ValueError):
        harness.validate_wire_bytes(request, harness.canonical(doc), sibling_sha256s=siblings,
                                    trusted_calibration=calibration,
                                    expected_identity=identity)


def test_replayed_worker_start_has_no_state_between_runs(package, binding_file):
    """Two fresh worker processes both serve identically; no replay state leaks."""
    request = _request()
    for _ in range(2):
        proc, port = _spawn(package, binding_path=binding_file)
        try:
            status, body = harness.synthetic_post(port, request, token=TOKEN, deadline_s=30.0)
            assert status == 200 and json.loads(body)['status'] == 'PENDING_REVIEW'
        finally:
            _teardown(proc)
        proc.wait(timeout=10)
        assert proc.returncode == 0


# --------------------------------------------------------------------------- #
# Static guarantees — operational surfaces remain inert
# --------------------------------------------------------------------------- #

def test_operational_worker_and_backend_do_not_reference_test_only_modules():
    for rel in ('backend/app/term1_c2/worker.py', 'backend/app/main.py',
                'backend/app/term1_c2/worker_client.py'):
        source = (REPO_ROOT / rel).read_text(encoding='utf-8')
        assert 'synthetic_ipc_worker' not in source
        assert 'synthetic_ipc_harness' not in source
    worker_source = (REPO_ROOT / 'backend' / 'app' / 'term1_c2' / 'worker.py').read_text(encoding='utf-8')
    assert 'PENDING_REVIEW' not in worker_source
    assert worker_source.count('real_ai_not_authorized') == 1


def test_ready_line_is_the_only_output(package, binding_file):
    proc, port = _spawn(package, binding_path=binding_file)
    try:
        pass
    finally:
        _teardown(proc)
    proc.wait(timeout=10)
    assert proc.stdout.readline() == b''
    assert proc.stderr.read() == b''
