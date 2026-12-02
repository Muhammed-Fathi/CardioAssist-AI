"""Bounded A1 loopback transport probe, not used by assessment submission.

Only the disabled worker's unavailable reply is accepted. No inference
response, redirect, proxy, fallback or activation mechanism exists.
"""
from __future__ import annotations

import json
import socket
import time
import urllib.parse

from .worker import MAX_BODY, TOKEN, _reject_constant, _unique, validate_request

RESPONSE_CAP = 512 * 1024
HEADER_CAP = 16 * 1024


class WorkerUnavailable(RuntimeError):
    pass


def _port(url: str) -> int:
    try:
        parts = urllib.parse.urlsplit(url)
        if (parts.scheme != 'http' or parts.hostname != '127.0.0.1' or parts.username is not None
                or parts.password is not None or parts.path not in ('', '/') or parts.query or parts.fragment
                or parts.port is None or not 1 <= parts.port <= 65535):
            raise ValueError
        return parts.port
    except (ValueError, TypeError):
        raise ValueError('invalid_worker_origin') from None


class DisabledWorkerClient:
    def __init__(self, origin: str, token: str):
        self.port = _port(origin)
        if not isinstance(token, str) or not TOKEN.fullmatch(token):
            raise ValueError('invalid_worker_token')
        self._token = token

    def probe(self, payload: dict) -> None:
        try:
            body = json.dumps(payload, separators=(',', ':'), allow_nan=False).encode('utf-8')
            if len(body) > MAX_BODY:
                raise ValueError
            validate_request(body)
        except (TypeError, ValueError, OverflowError, RecursionError):
            raise WorkerUnavailable('malformed_request') from None
        header = (f'POST /internal/ai/v1/infer HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\n'
                  f'Authorization: Bearer {self._token}\r\nContent-Type: application/json\r\n'
                  f'Content-Length: {len(body)}\r\nConnection: close\r\n\r\n').encode('ascii')
        deadline = time.monotonic() + 30.0
        try:
            with socket.create_connection(('127.0.0.1', self.port), timeout=30) as conn:
                def remaining():
                    left = deadline - time.monotonic()
                    if left <= 0:
                        raise WorkerUnavailable('deadline_exceeded')
                    conn.settimeout(left)
                pending = memoryview(header + body)
                while pending:
                    remaining()
                    count = conn.send(pending)
                    if not count:
                        raise WorkerUnavailable('worker_unavailable')
                    pending = pending[count:]
                received = bytearray()
                while b'\r\n\r\n' not in received:
                    remaining()
                    chunk = conn.recv(min(4096, HEADER_CAP + 1 - len(received)))
                    if not chunk:
                        raise WorkerUnavailable('malformed_worker_response')
                    received.extend(chunk)
                    if b'\r\n\r\n' not in received and len(received) > HEADER_CAP:
                        raise WorkerUnavailable('malformed_worker_response')
                raw_headers, data = bytes(received).split(b'\r\n\r\n', 1)
                if len(raw_headers) > HEADER_CAP:
                    raise WorkerUnavailable('malformed_worker_response')
                lines = raw_headers.decode('ascii').split('\r\n')
                # Refuse redirects, success responses and ambiguous framing.
                if lines[0].split(' ', 2)[:2] != ['HTTP/1.1', '503']:
                    raise WorkerUnavailable('malformed_worker_response')
                headers = {}
                for line in lines[1:]:
                    name, value = line.split(':', 1)
                    key = name.lower()
                    if key in headers:
                        raise WorkerUnavailable('malformed_worker_response')
                    headers[key] = value.strip()
                length = headers.get('content-length', '')
                if (not length.isascii() or not length.isdigit() or len(length) > 6
                        or int(length) > RESPONSE_CAP or 'transfer-encoding' in headers):
                    raise WorkerUnavailable('malformed_worker_response')
                count = int(length)
                if len(data) > count:
                    raise WorkerUnavailable('malformed_worker_response')
                while len(data) < count:
                    remaining()
                    chunk = conn.recv(min(65536, count - len(data)))
                    if not chunk:
                        raise WorkerUnavailable('malformed_worker_response')
                    data += chunk
            obj = json.loads(data.decode('utf-8'), object_pairs_hook=_unique, parse_constant=_reject_constant)
            if obj != {'code': 'real_ai_not_authorized'}:
                raise WorkerUnavailable('malformed_worker_response')
        except WorkerUnavailable:
            raise
        except (OSError, ValueError, UnicodeError, RecursionError):
            raise WorkerUnavailable('worker_unavailable') from None
        raise WorkerUnavailable('real_ai_not_authorized')


BINDING_FIELDS = ('assessment_id', 'attempt_id', 'snapshot_id', 'schema_version', 'generation', 'fence_token', 'worker_id',
                  'snapshot_sha256', 'panel_id', 'panel_version', 'panel_contract_sha256',
                  'source_contract_version', 'source_kind')


def assert_response_binding(request: dict, response: dict) -> None:
    """Preliminary identity echo check; never authorizes or publishes a result.

    This is not full response schema or result-digest validation, and the
    disabled client intentionally does not accept success responses.
    """
    if not isinstance(request, dict) or not isinstance(response, dict):
        raise WorkerUnavailable('identity_binding_mismatch')
    for field in BINDING_FIELDS:
        if field not in request or field not in response or type(request[field]) is not type(response[field]) or request[field] != response[field]:
            raise WorkerUnavailable('identity_binding_mismatch')
