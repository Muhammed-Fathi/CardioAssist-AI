"""A1 disabled-only loopback AI worker. It cannot load artifacts or infer.

Not connected to the backend. Successful authentication and validation still
returns unavailable. No option or environment variable can enable inference.
"""
from __future__ import annotations

import argparse
import hmac
import json
import math
import os
import re
import socket
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MAX_BODY = 16 * 1024
DEADLINE_SECONDS = 30
PANEL_HASH = "c18ad4cd2cf08f6fefb2e340573760da7000bc1d8eb4ad38783b873c018e57b8"
FIELDS = ("age", "sex", "cp", "trestbps", "restecg")
KEYS = frozenset({"assessment_id", "attempt_id", "snapshot_id", "schema_version", "generation", "fence_token", "worker_id", "snapshot_sha256", "panel_id", "panel_version", "panel_contract_sha256", "source_contract_version", "source_kind", "inputs", "units", "missing_reasons", "lime_seed"})
HEX = re.compile(r"[0-9a-f]{64}\Z")
TOKEN = re.compile(r"[0-9a-f]{64}\Z")
ALLOWED_ENV = frozenset({"PATH", "LANG", "LC_ALL", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "PATHEXT", "CARDIOASSIST_AI_IPC_TOKEN"})


def verify_sanitized_env(environ):
    if any(key.upper() not in ALLOWED_ENV for key in environ):
        raise ValueError("worker environment contains non-allowlisted variables")


def _unique(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError("duplicate key")
        result[k] = v
    return result


def _reject_constant(_):
    raise ValueError("non-finite JSON")


def validate_request(body: bytes) -> dict:
    if len(body) > MAX_BODY:
        raise ValueError("body too large")
    doc = json.loads(body.decode("utf-8"), object_pairs_hook=_unique, parse_constant=_reject_constant)
    if not isinstance(doc, dict) or set(doc) != KEYS:
        raise ValueError("request keys")
    for key in ("assessment_id", "attempt_id", "snapshot_id"):
        try:
            if not isinstance(doc[key], str) or str(uuid.UUID(doc[key])) != doc[key]:
                raise ValueError("invalid identity")
        except (ValueError, TypeError, AttributeError):
            raise ValueError("invalid identity") from None
    if (type(doc["generation"]) is not int or not 0 <= doc["generation"] <= 2**63-1
            or type(doc["lime_seed"]) is not int or not 0 <= doc["lime_seed"] < 2**32
            or not isinstance(doc["fence_token"], str) or not HEX.fullmatch(doc["fence_token"])
            or not isinstance(doc["snapshot_sha256"], str) or not HEX.fullmatch(doc["snapshot_sha256"])
            or not isinstance(doc["worker_id"], str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", doc["worker_id"])):
        raise ValueError("invalid binding")
    if (doc["schema_version"] != "term1.c2.result/v1" or doc["panel_id"] != "da_a2_resting_v1" or doc["panel_version"] != "1.0.0"
            or doc["panel_contract_sha256"] != PANEL_HASH
            or doc["source_contract_version"] != "term1.c2.intake/v1"
            or doc["source_kind"] not in ("synthetic_demo_patient_manual", "synthetic_demo_ocr_confirmed")):
        raise ValueError("contract mismatch")
    inputs, units, reasons = doc["inputs"], doc["units"], doc["missing_reasons"]
    if not all(isinstance(x, dict) for x in (inputs, units, reasons)) or set(inputs) != set(FIELDS):
        raise ValueError("invalid panel")
    if not set(units) <= {"age", "trestbps"} or not set(reasons) <= {"trestbps", "restecg"}:
        raise ValueError("invalid panel")
    for field in FIELDS:
        value = inputs[field]
        if value is None:
            if field not in ("trestbps", "restecg") or reasons.get(field) not in ("not_measured", "not_available_at_time", "unknown", "not_provided") or field in units:
                raise ValueError("invalid missing field")
            continue
        if field in reasons or isinstance(value, bool):
            raise ValueError("invalid panel value")
        if field in ("age", "trestbps"):
            if not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0 or units.get(field) != ("years" if field == "age" else "mmHg"):
                raise ValueError("invalid numeric")
        elif type(value) is not int or value not in {"sex": {0, 1}, "cp": {1, 2, 3, 4}, "restecg": {0, 1, 2}}[field]:
            raise ValueError("invalid category")
    if set(units) != {field for field in ("age", "trestbps") if inputs[field] is not None} or set(reasons) != {field for field in ("trestbps", "restecg") if inputs[field] is None}:
        raise ValueError("invalid panel metadata")
    return doc


class DisabledWorkerServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False
    request_queue_size = 8

    def __init__(self, port: int, token: str):
        if not isinstance(token, str) or not TOKEN.fullmatch(token):
            raise ValueError("token must be 32 CSPRNG bytes encoded as lowercase hex")
        self.token = token
        self.slots = threading.BoundedSemaphore(8)
        super().__init__(("127.0.0.1", port), Handler)

    def get_request(self):
        request, addr = super().get_request()
        request.settimeout(DEADLINE_SECONDS)
        return request, addr

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        # Includes request headers, not merely body reads: prevent slow-drip
        # clients from extending a connection indefinitely.
        def expire():
            try:
                request.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        watchdog = threading.Timer(DEADLINE_SECONDS, expire)
        watchdog.daemon = True
        watchdog.start()
        try:
            super().process_request_thread(request, client_address)
        finally:
            watchdog.cancel()
            self.slots.release()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "CardioAssistDisabledWorker"

    def log_message(self, *args):
        pass  # no request data, credentials or identity in logs

    def reply(self, status: int, code: str):
        data = json.dumps({"code": code}, separators=(",", ":")).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(data)
        self.close_connection = True

    def handle_expect_100(self):
        self.reply(417, "expectation_failed")
        return False

    def do_POST(self):
        if self.path != "/internal/ai/v1/infer":
            return self.reply(404, "not_found")
        auth = self.headers.get_all("Authorization", [])
        if len(auth) != 1 or not auth[0].isascii() or not hmac.compare_digest(auth[0], "Bearer " + self.server.token):
            return self.reply(401, "authentication_required")
        if (self.headers.get_all("Origin", []) or self.headers.get_all("Transfer-Encoding", [])
                or self.headers.get_all("Content-Type", []) != ["application/json"]):
            return self.reply(400, "malformed_request")
        lengths = self.headers.get_all("Content-Length", [])
        if len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,5}", lengths[0]):
            return self.reply(400, "malformed_request")
        length = int(lengths[0])
        if length > MAX_BODY:
            return self.reply(413, "payload_too_large")
        deadline = time.monotonic() + DEADLINE_SECONDS
        body = bytearray()
        try:
            while len(body) < length:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError
                self.connection.settimeout(remaining)
                b = self.rfile.read(1)
                if not b:
                    raise ValueError("truncated")
                body.extend(b)
            validate_request(bytes(body))
        except (ValueError, UnicodeError, TimeoutError, OSError, RecursionError, OverflowError):
            return self.reply(400, "malformed_request")
        return self.reply(503, "real_ai_not_authorized")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("invalid port")
    verify_sanitized_env(os.environ)
    token = os.environ.get("CARDIOASSIST_AI_IPC_TOKEN", "")
    with DisabledWorkerServer(args.port, token) as server:
        server.serve_forever()


if __name__ == "__main__":
    main()
