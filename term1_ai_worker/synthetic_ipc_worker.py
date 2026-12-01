"""TEST-ONLY isolated synthetic AI worker for the A1.3 integration review.

This module exists solely so a positive synthetic inference can cross a real
process and transport boundary under explicit test control. It is NOT the
operational worker, cannot be enabled by configuration, and no operational
path imports it (``backend/app/main.py`` and ``backend/app/term1_c2/worker.py``
never reference this module). It binds 127.0.0.1 only, reads its test-only
configuration (bundle paths, test-only key path, test token) from argv and one
allowlisted environment variable, logs nothing about requests or predictions,
and serves a bounded number of requests before exiting.

Security properties, in words:

* Authentication semantics mirror the operational disabled worker (exact
  ``Bearer`` match, single ``Authorization`` header, exact
  ``Content-Type: application/json``, single bounded ``Content-Length``, no
  ``Origin``/``Transfer-Encoding``, deadline-bounded body reads).
* Requests are wire-validated with the same ``validate_request`` used in
  production; anything else is refused before any artifact is touched.
* The artifact is authenticated (A1.2 capture authentication) and loaded only
  through the real verified-byte loader; the historical D-047 artifact is
  never read.
* The response is a PROPOSED-contract document bound to the authenticated
  synthetic capture — never to the D-047 historical literals unless those
  literals are what authentication produced (they are not).
* A mandatory wall-clock watchdog forces ``os._exit(2)`` if the process
  outlives its deadline; the test is responsible for reaping it.
"""
from __future__ import annotations

import argparse
import hmac
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MAX_BODY = 16 * 1024
RESPONSE_CAP = 512 * 1024
DEADLINE_SECONDS = 25


class SyntheticIpcWorker(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False
    request_queue_size = 4

    def __init__(self, port: int, token: str, context: dict):
        if not isinstance(token, str) or len(token) != 64:
            raise ValueError('test-only token must be 64 lowercase hex chars')
        self.token = token
        self.context = dict(context)
        self.handled = 0
        super().__init__(('127.0.0.1', port), SyntheticHandler)


class SyntheticHandler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    server_version = 'CardioAssistSyntheticIpcTestWorker'

    def log_message(self, *args):
        pass  # no request data, credentials or identity in logs

    def _send_json(self, status: int, code: str):
        data = json.dumps({'code': code}, separators=(',', ':')).encode()
        self._write_json(status, data)

    def _send_bytes(self, status: int, data: bytes):
        if len(data) > RESPONSE_CAP:
            self._send_json(500, 'response_too_large')
            return
        self._write_json(status, data)

    def _write_json(self, status: int, data: bytes):
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Connection', 'close')
        self.end_headers()
        self.wfile.write(data)
        self.wfile.flush()
        self.close_connection = True

    def handle_expect_100(self):
        self._send_json(417, 'expectation_failed')
        return False

    def do_GET(self):
        self._send_json(404, 'not_found')

    def do_POST(self):
        # Authentication and framing checks precede every other operation.
        if self.path != '/internal/ai/v1/infer':
            return self._send_json(404, 'not_found')
        auth = self.headers.get_all('Authorization', [])
        if len(auth) != 1 or not auth[0].isascii() or not hmac.compare_digest(
                auth[0], 'Bearer ' + self.server.token):
            return self._send_json(401, 'authentication_required')
        if (self.headers.get_all('Origin', []) or self.headers.get_all('Transfer-Encoding', [])
                or self.headers.get_all('Content-Type', []) != ['application/json']):
            return self._send_json(400, 'malformed_request')
        lengths = self.headers.get_all('Content-Length', [])
        if len(lengths) != 1 or not lengths[0].isdigit() or len(lengths[0]) > 5:
            return self._send_json(400, 'malformed_request')
        length = int(lengths[0])
        if length > MAX_BODY:
            return self._send_json(413, 'payload_too_large')
        deadline = time.monotonic() + DEADLINE_SECONDS
        body = bytearray()
        try:
            while len(body) < length:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError
                self.connection.settimeout(remaining)
                chunk = self.rfile.read(1)
                if not chunk:
                    raise ValueError('truncated')
                body.extend(chunk)
        except (ValueError, TimeoutError, OSError):
            return self._send_json(400, 'malformed_request')
        from backend.app.term1_c2.worker import validate_request
        from backend.app.term1_c2.proposed_response import canonical
        from term1_ai_worker import synthetic_ipc_harness as harness
        try:
            request = validate_request(bytes(body))
        except ValueError:
            return self._send_json(400, 'malformed_request')
        self.server.handled += 1
        try:
            document = harness.executor_handle(
                bundle_dir=self.server.context['bundle_dir'],
                trusted_root=self.server.context['trusted_root'],
                signing_key=open(self.server.context['key_path'], 'rb').read(),
                expected_source_sha256=self.server.context['expected_source_sha256'],
                request=request)
        except Exception:
            document = harness.failure_response(request, 'INFERENCE_ERROR', 'worker_error')
        try:
            return self._send_bytes(200, canonical(document))
        finally:
            # Test-only one-shot lifecycle: shut down AFTER the response is
            # written and flushed. Unauthenticated probes never reach this
            # point and never consume the slot.
            threading.Timer(0.25, self.server.shutdown).start()


def main() -> int:
    parser = argparse.ArgumentParser(description='A1.3 test-only synthetic IPC worker')
    parser.add_argument('--bundle-dir', required=True)
    parser.add_argument('--trusted-root', required=True)
    parser.add_argument('--key-path', required=True)
    parser.add_argument('--expected-source-sha256', required=True)
    parser.add_argument('--port', type=int, default=0)
    args = parser.parse_args()
    token = os.environ.get('CARDIOASSIST_AI_SYNTHETIC_IPC_TOKEN', '')
    if len(token) != 64 or any(c not in '0123456789abcdef' for c in token):
        print('missing test-only token', flush=True)
        return 2
    watchdog = threading.Timer(DEADLINE_SECONDS + 5, lambda: os._exit(2))
    watchdog.daemon = True
    watchdog.start()
    server = SyntheticIpcWorker(args.port, token, {
        'bundle_dir': args.bundle_dir,
        'trusted_root': args.trusted_root,
        'key_path': args.key_path,
        'expected_source_sha256': args.expected_source_sha256,
    })
    print(f'READY {server.server_address[1]}', flush=True)
    try:
        server.serve_forever(poll_interval=0.05)
    finally:
        server.server_close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
