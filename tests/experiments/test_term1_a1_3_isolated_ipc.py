"""A1.3-F03/F04 — actual isolated synthetic IPC across a process boundary.

Spawns the TEST-ONLY isolated synthetic worker (``term1_ai_worker.synthetic_ipc_worker``)
as a separate process, completes real bounded loopback HTTP round-trips, and
independently validates what arrives on the backend side. Every artifact is
fabricated; the operational backend and the operational disabled worker remain
exactly as reviewed and are never given a success path here.

Completion/replay eligibility exercised by the in-memory ``CompletionLedger``
is test-only; the production CAS obligation (fence consume, generation
compare-and-swap, atomic exactly-once completion under the SAFE_SCOPE barrier
and ``tr_result_insert_forbidden``) remains A1.4 scope and is untouched.
"""
import http.client
import http.server
import json
import os
import socket
import subprocess
import sys
import threading
import time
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
def captured(package):
    return harness.capture_development_inventory(package.bundle_dir)


@pytest.fixture(scope='module')
def identity(package, captured):
    return harness.artifact_identity_from_capture(package.bundle_dir.name, captured)


@pytest.fixture(scope='module')
def siblings(captured):
    return harness.trusted_sibling_digests_from_capture(captured)


@pytest.fixture(scope='module')
def calibration(captured):
    return harness.trusted_calibration_from_capture(captured)


def _spawn(package, *, token=TOKEN):
    env = {'PATH': os.environ.get('PATH', ''), 'LANG': 'C.UTF-8',
           'CARDIOASSIST_AI_SYNTHETIC_IPC_TOKEN': token}
    proc = subprocess.Popen(
        [sys.executable, '-u', '-m', 'term1_ai_worker.synthetic_ipc_worker',
         '--bundle-dir', str(package.bundle_dir),
         '--trusted-root', str(package.trusted_root),
         '--key-path', str(package.key_path),
         '--expected-source-sha256', harness.SYNTHETIC_ARTIFACT_SOURCE_SHA256,
         '--port', '0'],
        cwd=str(REPO_ROOT), env=env,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    line = proc.stdout.readline().decode('utf-8', errors='replace').strip()
    if not line.startswith('READY '):
        proc.kill()
        raise AssertionError(f'worker failed to start: {line!r}')
    return proc, int(line[len('READY '):])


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


# --------------------------------------------------------------------------- #
# End-to-end across the real boundary
# --------------------------------------------------------------------------- #

def test_full_isolated_ipc_pending_review(package, identity, siblings, calibration):
    proc, port = _spawn(package)
    try:
        request = _request()
        status, body = harness.synthetic_post(port, request, token=TOKEN, deadline_s=30.0)
        doc = json.loads(body)
        assert status == 200
        assert doc['status'] == 'PENDING_REVIEW'
        assert doc['bundle_dir_name'] == 'a13_synthetic_ipc_artifact_v1'
        stored = harness.validate_wire_document(
            request, doc, sibling_sha256s=siblings,
            trusted_calibration=calibration, expected_identity=identity)
        assert stored['lime_status'] == 'CERTIFIED'
    finally:
        _teardown(proc)
    proc.wait(timeout=10)
    assert proc.returncode == 0
    assert _port_closed(port)


def test_isolated_abstention_for_optional_missing_field(package, identity, siblings, calibration):
    proc, port = _spawn(package)
    try:
        request = _request(missing={'trestbps': 'not_measured'})
        status, body = harness.synthetic_post(port, request, token=TOKEN, deadline_s=30.0)
        doc = json.loads(body)
        assert status == 200
        assert doc['status'] == 'INFERENCE_ABSTAINED'
        assert doc['reason_code'] == 'optional_panel_field_missing'
        assert 'calibrated_research_score' not in doc
        assert harness.validate_wire_document(
            request, doc, sibling_sha256s=siblings,
            trusted_calibration=calibration, expected_identity=identity) is None
    finally:
        _teardown(proc)
    proc.wait(timeout=10)
    assert proc.returncode == 0


def test_worker_failure_shape_is_fail_closed(tmp_path):
    """If the artifact context is broken, the worker emits the failure shape."""
    fake_root = tmp_path / 'nonexistent'
    env = {'PATH': os.environ.get('PATH', ''), 'LANG': 'C.UTF-8',
           'CARDIOASSIST_AI_SYNTHETIC_IPC_TOKEN': TOKEN}
    proc = subprocess.Popen(
        [sys.executable, '-u', '-m', 'term1_ai_worker.synthetic_ipc_worker',
         '--bundle-dir', str(fake_root / 'no_such_bundle'),
         '--trusted-root', str(fake_root),
         '--key-path', str(fake_root / 'no_key'),
         '--expected-source-sha256', harness.SYNTHETIC_ARTIFACT_SOURCE_SHA256],
        cwd=str(REPO_ROOT), env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    line = proc.stdout.readline().decode('utf-8', errors='replace').strip()
    port = int(line[len('READY '):])
    request = _request()
    status, body = harness.synthetic_post(port, request, token=TOKEN, deadline_s=15.0)
    doc = json.loads(body)
    assert status == 200
    assert doc['status'] == 'INFERENCE_ERROR' and doc['reason_code'] == 'worker_error'
    assert 'calibrated_research_score' not in doc
    # failure shapes validate against the trusted bindings with no scores
    stored = harness.validate_wire_document(
        request, doc, sibling_sha256s=harness.fabricated_sibling_digests(),
        trusted_calibration={'intercept': 1.0, 'slope': 1.0, 'input_link': 'exact_raw_log_odds',
                             'fit_scope': 'FULL_DEVELOPMENT_OOF_FINAL',
                             'development_prevalence': 0.5})
    assert stored is None
    proc.wait(timeout=10)
    assert proc.returncode == 0


# --------------------------------------------------------------------------- #
# Framing, auth, caps, deadlines, termination
# --------------------------------------------------------------------------- #

def test_wrong_token_refused_before_artifact_access(package):
    proc, port = _spawn(package)
    try:
        request = _request()
        status, body = harness.synthetic_post(port, request, token='cd' * 32, deadline_s=5.0)
        assert (status, json.loads(body)) == (401, {'code': 'authentication_required'})
    finally:
        _teardown(proc)


def test_wrong_path_refused(package):
    proc, port = _spawn(package)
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


def test_oversize_content_length_refused(package):
    proc, port = _spawn(package)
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


def test_malformed_json_refused(package):
    proc, port = _spawn(package)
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


def test_truncated_body_refused(package):
    proc, port = _spawn(package)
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


def test_worker_terminated_before_response(package):
    """Worker killed before answering: the client observes an error, never a score."""
    proc, port = _spawn(package)
    proc.kill()
    proc.wait(timeout=10)
    assert proc.returncode == -9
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


def test_response_from_different_attempt_refused_by_validator(package, identity, siblings, calibration):
    proc, port = _spawn(package)
    try:
        request = _request()
        status, body = harness.synthetic_post(port, request, token=TOKEN, deadline_s=30.0)
        assert status == 200
        other = _request()  # fresh attempt ids
        with pytest.raises(ValueError):
            harness.validate_wire_document(
                other, json.loads(body), sibling_sha256s=siblings,
                trusted_calibration=calibration, expected_identity=identity)
    finally:
        _teardown(proc)


def test_response_with_mutated_binding_refused_by_validator(package, identity, siblings, calibration):
    proc, port = _spawn(package)
    try:
        request = _request()
        status, body = harness.synthetic_post(port, request, token=TOKEN, deadline_s=30.0)
        doc = json.loads(body)
        doc['snapshot_id'] = str(__import__('uuid').uuid4())
        with pytest.raises(ValueError):
            harness.validate_wire_document(
                request, doc, sibling_sha256s=siblings,
                trusted_calibration=calibration, expected_identity=identity)
    finally:
        _teardown(proc)


def test_replayed_worker_start_has_no_state_between_runs(package):
    """Two fresh worker processes both serve identically; no replay state leaks."""
    request = _request()
    for _ in range(2):
        proc, port = _spawn(package)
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


def test_ready_line_is_the_only_output(package):
    proc, port = _spawn(package)
    try:
        pass
    finally:
        _teardown(proc)
    proc.wait(timeout=10)
    assert proc.stdout.readline() == b''
    assert proc.stderr.read() == b''
