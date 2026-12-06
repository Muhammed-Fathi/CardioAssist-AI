"""D4-R1 F03 — the isolated educational worker (real-artifact, loopback IPC).

The FastAPI application must never import numpy/scipy/sklearn/joblib. This worker
is a SEPARATE process that owns the ML dependencies; the application reaches it
over the same authenticated loopback protocol the accepted synthetic worker
already uses (``/internal/ai/v1/infer``, bearer token, no Origin, no
Transfer-Encoding, explicit Content-Length, single execution claim, one-shot
shutdown).

Differences from the synthetic worker, all deliberate:

* the request is validated by the SAME application wire validator, then turned
  into a :class:`DispatchBinding` **by re-reading the persisted application
  database** — the request body is only a pointer (assessment_id + attempt_id);
  inputs, units, fence token and snapshot digest all come from persisted rows;
* execution goes through the admitted real artifact (F01) and the D4-R1
  executor (F03), with the durable activation gate (F02) as the authorization;
* the response carries the scientific projection, the execution receipt, the
  execution provenance and the authenticated identity, all produced by the
  execution itself;
* the completion bridge persists the result **in this worker process**, so the
  live result object never has to cross a process boundary for provenance to
  hold; the application only ever learns the outcome.

The worker refuses to start unless an admission document authenticates and the
activation gate is ACTIVE at startup; each request re-checks the gate.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

# D4-R4 — the worker's OWN required ORM metadata.
#
# This process never imports ``backend.app.main`` or ``backend.app.term1.api``,
# so it never inherits the application's registered metadata. The shared C1/C2
# mappings it does import carry the C3 reciprocal pointer
# (``assessment.current_review_id`` -> ``assessment_review``), and SQLAlchemy
# resolves that target eagerly when the unit of work sorts tables for a flush.
# Without ``assessment_review`` registered, the completion transaction dies with
# ``NoReferencedTableError`` BEFORE any refusal gate runs; the worker's IPC error
# boundary then correctly projects it as a generic unavailability, which is all
# the owner ever saw. Registering the reviewed C3 models here is the same import
# ``backend.app.term1.api`` documents for every other composition of these
# mappings, and it becomes part of THIS process's import closure — not the
# application's.
from backend.app.term1_c3_doctor_workflow import (  # noqa: F401
    sqlalchemy_models as _worker_c3_models,
)

MAX_BODY = 64 * 1024
RESPONSE_CAP = 768 * 1024
DEADLINE_SECONDS = 60
INFER_PATH = "/internal/ai/v1/educational-infer"

#: How long the response path waits for the client's FIN before giving up and
#: closing. See :meth:`_EducationalHandler._write` for why this exists.
DRAIN_SECONDS = 2.0


class EducationalWorkerRefused(Exception):
    """Fail-closed startup/request refusal."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _require(condition: Any, code: str) -> None:
    if not condition:
        raise EducationalWorkerRefused(code)


class EducationalWorker(ThreadingHTTPServer):
    """One-shot loopback worker owning the ML dependencies."""

    daemon_threads = True
    allow_reuse_address = False
    request_queue_size = 4

    def __init__(self, port: int, token: str, context: dict[str, Any]) -> None:
        _require(isinstance(token, str) and len(token) == 64, "token_invalid")
        self.token = token
        self.context = dict(context)
        self.handled = 0
        self.execution_lock = threading.Lock()
        self.single_execution_claimed = False
        self.execution_entries = 0
        super().__init__(("127.0.0.1", port), _EducationalHandler)

    # -- the request path --------------------------------------------------- #

    def serve_execution(self, request_pointer: dict[str, Any]) -> dict[str, Any]:
        """Read persisted state, execute, persist, and return the outcome."""
        from backend.app.storage.database import Database
        from backend.app.term1.timeutil import Clock
        from backend.app.term1.tx import read_transaction, write_transaction
        from term1_ai_worker.d4r1_dispatch_binding import read_dispatch_binding
        from term1_ai_worker.d4r1_educational_completion import complete_educational
        from term1_ai_worker.d4r1_educational_executor import (
            execute_educational_from_binding,
        )

        database: Database = self.context["database"]
        clock: Clock = self.context["clock"]
        admitted = self.context["admitted"]
        activation = self.context["activation"]

        # 1. the request is ONLY a pointer; the truth comes from persisted rows
        with read_transaction(database) as session:
            binding = read_dispatch_binding(
                session,
                assessment_id=request_pointer["assessment_id"],
                attempt_id=request_pointer["attempt_id"],
            )
        _require(
            request_pointer.get("snapshot_id") == binding.request["snapshot_id"],
            "request_pointer_mismatch",
        )

        # 2. genuine execution against the admitted real artifact
        execution = execute_educational_from_binding(
            binding=binding, admitted=admitted, activation=activation
        )

        # 3. atomic persistence through the existing completion
        with write_transaction(database) as session:
            outcome = complete_educational(
                session=session, clock=clock, execution=execution,
                activation=activation,
                expected_identity=self.context["expected_identity"],
            )

        from term1_ai_worker.d4r1_educational_executor import projection_summary

        return {
            "status": outcome.get("status"),
            "result_id": outcome.get("result_id"),
            "assessment_id": outcome.get("assessment_id"),
            "attempt_id": outcome.get("attempt_id"),
            "review_state": outcome.get("review_state"),
            "result_sha256": outcome.get("result_sha256"),
            "projection": projection_summary(execution),
            "provenance": execution.provenance.as_dict(),
            "execution_id": execution.provenance.execution_id,
        }


class _EducationalHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "CardioAssistEducationalIpcWorker"

    def log_message(self, *args: Any) -> None:
        pass  # no request data, credentials or identity in logs

    def _send_json(self, status: int, code: str) -> None:
        self._write(200 if status == 200 else status,
                    json.dumps({"code": code}, separators=(",", ":")).encode())

    def _write(self, status: int, data: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(data)
        self.wfile.flush()
        # Drain until the CLIENT closes first. This is not politeness: whoever
        # sends the first FIN owns the TIME_WAIT, and a TIME_WAIT on this side
        # makes the SAME port unbindable for the next worker. ``allow_reuse_address``
        # is deliberately False (a fresh socket per execution is the isolation
        # property), and SO_REUSEADDR cannot rebind over a TIME_WAIT from a
        # completed connection anyway, so nothing else can rescue the rebind.
        #
        # The worker is ONE-SHOT: ``serve_forever`` returns 0.25 s after this
        # response, so on a fixed port the previous process must be able to hand
        # the port to its successor. Measured on this box: closing first survived
        # 2 of 8 successive restarts; draining first survived 8 of 8. The delay
        # is therefore the difference between "successive assessments work" and
        # "the second assessment cannot start".
        try:
            self.connection.settimeout(DRAIN_SECONDS)
            while self.connection.recv(4096):
                pass
        except (TimeoutError, OSError):
            # The client did not hang up in time. Close anyway: a slow client
            # must never wedge the worker, and a rare TIME_WAIT is no worse than
            # the pre-existing behaviour.
            pass
        self.close_connection = True

    def handle_expect_100(self) -> bool:
        self._send_json(417, "expectation_failed")
        return False

    def do_GET(self) -> None:
        self._send_json(404, "not_found")

    def _read_body(self, length: int) -> bytes:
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
                    raise ValueError("truncated")
                body.extend(chunk)
        except (ValueError, TimeoutError, OSError):
            raise EducationalWorkerRefused("malformed_request") from None
        return bytes(body)

    def do_POST(self) -> None:
        if self.path != INFER_PATH:
            self._send_json(404, "not_found")
            return
        auth = self.headers.get_all("Authorization", [])
        if len(auth) != 1 or not auth[0].isascii() or not hmac.compare_digest(
            auth[0], "Bearer " + self.server.token
        ):
            self._send_json(401, "authentication_required")
            return
        if (
            self.headers.get_all("Origin", [])
            or self.headers.get_all("Transfer-Encoding", [])
            or self.headers.get_all("Content-Type", []) != ["application/json"]
        ):
            self._send_json(400, "malformed_request")
            return
        lengths = self.headers.get_all("Content-Length", [])
        if len(lengths) != 1 or not lengths[0].isdigit() or len(lengths[0]) > 5:
            self._send_json(400, "malformed_request")
            return
        length = int(lengths[0])
        if length > MAX_BODY:
            self._send_json(413, "payload_too_large")
            return
        try:
            body = self._read_body(length)
        except EducationalWorkerRefused:
            self._send_json(400, "malformed_request")
            return
        try:
            pointer = json.loads(body.decode("utf-8"))
        except (UnicodeError, ValueError):
            self._send_json(400, "malformed_request")
            return
        if type(pointer) is not dict or set(pointer) != {
            "assessment_id", "attempt_id", "snapshot_id"
        }:
            self._send_json(400, "malformed_request")
            return

        with self.server.execution_lock:
            if self.server.single_execution_claimed:
                self._send_json(409, "single_execution_claimed")
                return
            self.server.single_execution_claimed = True
            self.server.execution_entries += 1

        try:
            outcome = self.server.serve_execution(pointer)
        except EducationalWorkerRefused as error:
            self._send_json(503, getattr(error, "code", "refused"))
        except Exception as error:  # noqa: BLE001 - never leak internals across the IPC
            import logging

            logging.getLogger("cardioassist.d4r1.worker").warning(
                "educational execution failed: %s: %s",
                type(error).__name__, error,
            )
            self._send_json(503, "educational_execution_failed")
        else:
            data = json.dumps(outcome, sort_keys=True, separators=(",", ":")).encode()
            if len(data) > RESPONSE_CAP:
                self._send_json(500, "response_too_large")
            else:
                self._write(200, data)
        finally:
            threading.Timer(0.25, self.server.shutdown).start()


def resolve_running_revision(repo_root: Path) -> tuple[str, str]:
    """Resolve the EXACT clean running revision (D4-R2 F01).

    Deliberately NOT a second mechanism: this delegates to the same resolver the
    activation decision uses (``d4r1_educational_activation.resolve_running_revision``),
    so the revision the worker runs on, the revision the durable grant was minted
    for, and the revision the signed admission names are resolved by one function
    with one cleanliness rule. A dirty or unreadable checkout refuses here, before
    any admission or artifact access.
    """
    from term1_ai_worker.d4r1_educational_activation import (
        resolve_running_revision as _activation_resolver,
    )

    return _activation_resolver(Path(repo_root))


def admitted_context(
    *, database: Any, clock: Any, admission_path: Path, signing_key: bytes,
    bundle_dir: Path, trusted_local_root: Path, deployment_id: str | None,
    expected_identity: dict[str, Any] | None = None,
    repo_root: Path | None = None,
) -> dict[str, Any]:
    """Build the worker context: revision -> admission -> activation -> artifact.

    D4-R2 F01: the exact running revision is resolved first and is then bound to
    everything downstream. The signed admission must carry that commit/tree, the
    durable activation row must carry the same commit/tree and deployment, and
    the recovered grant identity must recompute from those persisted values. Any
    disagreement refuses BEFORE the artifact is opened, so an unauthorized or
    misattributed worker never touches bundle bytes.
    """
    from term1_ai_worker.d4r1_educational_activation import (
        ActivationGate,
        resolve_deployment_id,
    )
    from term1_ai_worker.d4r1_educational_admission import (
        ADMISSION_CONFIRMATION,
        admit_educational_artifact,
        load_admission,
    )

    # No caller-supplied identity can substitute for the local one: when the
    # caller does not name a deployment, the reviewed resolver supplies it.
    if deployment_id is None:
        deployment_id = resolve_deployment_id()

    running_commit, running_tree = resolve_running_revision(
        Path(repo_root) if repo_root is not None else _repository_root()
    )

    admission = load_admission(
        admission_path, signing_key=signing_key,
        operator_confirmation=ADMISSION_CONFIRMATION,
        expected_commit_sha=running_commit,
        expected_tree_sha=running_tree,
    )
    gate = ActivationGate(
        database=database, deployment_id=deployment_id,
        reviewed_commit_sha=running_commit, reviewed_tree_sha=running_tree,
    )
    # admission deployment == activation deployment == running deployment
    if admission.deployment_id != deployment_id:
        from term1_ai_worker.d4r1_educational_admission import (
            EducationalAdmissionRefused,
        )

        raise EducationalAdmissionRefused("admission_deployment_mismatch")
    # the revision-bound gate re-checks state, epoch, deployment and recomputes
    # the grant identity from the persisted values
    snapshot = gate.assert_active()
    admitted = admit_educational_artifact(
        bundle_dir=bundle_dir, trusted_local_root=trusted_local_root,
        signing_key=signing_key, admission=admission, activation=gate,
    )
    return {
        "database": database,
        "clock": clock,
        "admitted": admitted,
        "activation": gate,
        "expected_identity": expected_identity,
        "running_revision": {
            "commit_sha": running_commit,
            "tree_sha": running_tree,
            "deployment_id": deployment_id,
            "grant_id": snapshot["grant"]["grant_id"],
        },
    }


def restricted_admitted_context(
    *,
    database: Any,
    clock: Any,
    attestation_path: Path,
    trust_anchor_path: Path,
    staging_root: Path,
    deployment_id: str | None,
    expected_deployment_key_id: str,
    expected_producer_key_id: str,
    # The OWNER account's SID, so the staging boundary can be evaluated as "custodian:
    # this account; reader: me". It is not an identity claim about the bytes and cannot
    # widen what is admitted -- a wrong value simply fails the custody policy.
    custodian_sid: str,
    bundle_name: str | None = None,
    expected_identity: dict[str, Any] | None = None,
    repo_root: Path | None = None,
) -> dict[str, Any]:
    """Build the worker context WITHOUT the original HMAC key (R4-F01).

    The sibling of :func:`admitted_context`. Same return shape, same downstream
    consumers, same revision -> activation -> artifact ordering. The only difference is
    where artifact authentication comes from: a signed deployment attestation verified
    against a public key, instead of an HMAC recomputed with a key this account cannot
    and must not have.

    There is no ``signing_key`` parameter, and no argument through which a caller can
    supply an identity, a digest, or a claim of prior verification. Every value is
    either read from this process's own gates or recomputed from the bytes on disk.
    """
    from term1_ai_worker.d4r1_deployment_attestation import (
        load_trust_anchor,
        read_attestation,
    )
    from term1_ai_worker.d4r1_educational_activation import (
        ActivationGate,
        resolve_deployment_id,
    )
    from term1_ai_worker.d4r1_restricted_admission import (
        RestrictedAdmissionRefused,
        admit_from_attestation,
    )

    if deployment_id is None:
        deployment_id = resolve_deployment_id()

    running_commit, running_tree = resolve_running_revision(
        Path(repo_root) if repo_root is not None else _repository_root()
    )

    # The anchor is a separate protected file. It is read here only to confirm that the
    # key this process is willing to trust is the one the file carries; the loader reads
    # it again and verifies against the CALLER's pin, not the file's own claim.
    anchor = load_trust_anchor(Path(trust_anchor_path))
    if anchor.key_id != expected_deployment_key_id:
        raise RestrictedAdmissionRefused("trust_anchor_pin_mismatch")

    if bundle_name is None:
        # Used ONLY to locate the directory. The loader re-derives the identity from the
        # verified attestation and refuses any disagreement, so a bad name here cannot
        # widen what is admitted.
        document = read_attestation(Path(attestation_path))
        bundle_name = str(
            (document.get("artifact_identity") or {}).get("bundle_dir_name", "")
        )
        if not bundle_name or "/" in bundle_name or "\\" in bundle_name:
            raise RestrictedAdmissionRefused("attested_bundle_name_invalid")

    gate = ActivationGate(
        database=database,
        deployment_id=deployment_id,
        reviewed_commit_sha=running_commit,
        reviewed_tree_sha=running_tree,
    )
    snapshot = gate.assert_active()

    admitted = admit_from_attestation(
        attestation_path=Path(attestation_path),
        trust_anchor_path=Path(trust_anchor_path),
        bundle_dir=Path(staging_root) / bundle_name,
        trusted_local_root=Path(staging_root),
        activation=gate,
        deployment_id=deployment_id,
        expected_producer_key_id=expected_producer_key_id,
        expected_deployment_key_id=expected_deployment_key_id,
        custodian_sid=custodian_sid,
    )
    return {
        "database": database,
        "clock": clock,
        "admitted": admitted,
        "activation": gate,
        "expected_identity": expected_identity,
        "running_revision": {
            "commit_sha": running_commit,
            "tree_sha": running_tree,
            "deployment_id": deployment_id,
            "grant_id": snapshot["grant"]["grant_id"],
        },
        "authentication_path": "deployment_attestation",
    }


def _repository_root() -> Path:
    return Path(__file__).resolve().parents[1]


def request_sha256(payload: dict[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


__all__ = [
    "INFER_PATH",
    "EducationalWorker",
    "EducationalWorkerRefused",
    "admitted_context",
    "request_sha256",
    "resolve_running_revision",
    "restricted_admitted_context",
]
