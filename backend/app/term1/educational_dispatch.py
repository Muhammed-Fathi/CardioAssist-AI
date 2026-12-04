"""D4-R1 F03 — authorized educational dispatch from the application process.

This is the ONLY place the FastAPI application reaches the educational execution
boundary. It is deliberately thin and deliberately ML-free: no numpy, scipy,
sklearn or joblib import happens in this process, now or transitively. The
execution itself runs in the isolated worker process (``term1_ai_worker.
d4r1_educational_worker``) behind the existing authenticated loopback IPC
protocol.

Authorization is composed from things this process can actually verify:

* the durable activation row + publication grant (the existing double gate);
* the per-attempt dispatch binding read from the PERSISTED assessment, snapshot
  and attempt rows (never from the request body);
* the owner-local admission document and the artifact admission, which the
  worker re-verifies in its own process.

A caller-supplied predictor, identity mapping or consent boolean establishes
nothing here: the dispatch payload is three identifiers, and every value the
worker executes is re-read from the database.

Failure policy. The dispatch is best-effort in one narrow sense only: if the
worker is not running, not authorized, or refuses, the caller keeps the existing
SAFE_SCOPE behaviour (the attempt terminates ``INFERENCE_UNAVAILABLE`` exactly as
today) and **no result row is created**. There is no fallback model, no synthetic
score, and no fabricated result.
"""

from __future__ import annotations

import json
import os
import uuid
from dataclasses import dataclass
from typing import Any, Final

from . import constants

#: Environment variable carrying the worker origin. Unset = educational
#: execution is simply unavailable (default application behaviour).
ENV_WORKER_URL: Final[str] = "CARDIOASSIST_EDUCATIONAL_WORKER_URL"
ENV_WORKER_TOKEN: Final[str] = "CARDIOASSIST_EDUCATIONAL_WORKER_TOKEN"

INFER_PATH: Final[str] = "/internal/ai/v1/educational-infer"
REQUEST_TIMEOUT_SECONDS: Final[float] = 90.0
RESPONSE_CAP: Final[int] = 1024 * 1024


class EducationalDispatchUnavailable(RuntimeError):
    """Raised when educational execution cannot be reached or is refused."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class DispatchOutcome:
    """What the worker reported, as the application observed it."""

    result_id: str
    status: str
    review_state: str
    result_sha256: str
    execution_id: str
    projection: dict[str, Any]


def worker_configuration() -> tuple[str, str] | None:
    """``(url, token)`` when the operator configured a worker, else ``None``."""
    url = (os.environ.get(ENV_WORKER_URL) or "").strip()
    token = (os.environ.get(ENV_WORKER_TOKEN) or "").strip()
    if not url or not token:
        return None
    if len(token) != 64 or any(c not in "0123456789abcdef" for c in token):
        raise EducationalDispatchUnavailable("worker_configuration_invalid")
    if not url.startswith("http://127.0.0.1:"):
        # loopback only: never a remote or hosted execution boundary
        raise EducationalDispatchUnavailable("worker_configuration_invalid")
    return url, token


def educational_execution_enabled() -> bool:
    """Cheap predicate used by the assessment service; never raises."""
    try:
        return worker_configuration() is not None
    except EducationalDispatchUnavailable:
        return False


def build_dispatch_pointer(
    *, assessment: Any, attempt: Any
) -> dict[str, str]:
    """The three identifiers the worker needs; nothing else crosses the IPC."""
    return {
        "assessment_id": assessment.assessment_id,
        "attempt_id": attempt.attempt_id,
        "snapshot_id": assessment.snapshot_id,
    }


def _post(url: str, token: str, payload: bytes) -> tuple[int, bytes]:
    """Bounded loopback POST (mirrors the accepted synthetic client discipline)."""
    import http.client
    from urllib.parse import urlsplit

    parts = urlsplit(url)
    host = parts.hostname or ""
    port = parts.port or 0
    if host not in ("127.0.0.1", "::1") or not port:
        raise EducationalDispatchUnavailable("worker_configuration_invalid")
    connection = http.client.HTTPConnection(host, port, timeout=REQUEST_TIMEOUT_SECONDS)
    try:
        connection.putrequest("POST", INFER_PATH, skip_host=False, skip_accept_encoding=True)
        connection.putheader("Authorization", "Bearer " + token)
        connection.putheader("Content-Type", "application/json")
        connection.putheader("Content-Length", str(len(payload)))
        connection.endheaders()
        connection.send(payload)
        response = connection.getresponse()
        body = response.read(RESPONSE_CAP + 1)
        if len(body) > RESPONSE_CAP:
            raise EducationalDispatchUnavailable("worker_response_too_large")
        return response.status, body
    except EducationalDispatchUnavailable:
        raise
    except (http.client.HTTPException, OSError, ValueError) as error:
        # A worker that is not listening, refuses the connection, hangs up
        # mid-body or times out is a REFUSAL, not an application fault. The
        # caller must fall back to the pre-existing SAFE_SCOPE termination, so
        # this never becomes a 500 and never becomes a partial result.
        raise EducationalDispatchUnavailable(
            f"educational_worker_unreachable:{type(error).__name__}"
        ) from error
    finally:
        connection.close()


def dispatch_educational_execution(
    *, assessment: Any, attempt: Any
) -> DispatchOutcome:
    """Ask the isolated worker to execute and persist this attempt.

    Raises :class:`EducationalDispatchUnavailable` with a stable code on every
    failure path. Never returns a partial or invented outcome.
    """
    configuration = worker_configuration()
    if configuration is None:
        raise EducationalDispatchUnavailable("educational_worker_not_configured")
    url, token = configuration

    pointer = build_dispatch_pointer(assessment=assessment, attempt=attempt)
    payload = json.dumps(pointer, sort_keys=True, separators=(",", ":")).encode("utf-8")

    status, body = _post(url, token, payload)
    if status != 200:
        code = "educational_worker_refused"
        try:
            parsed = json.loads(body.decode("utf-8"))
            if isinstance(parsed, dict) and isinstance(parsed.get("code"), str):
                code = parsed["code"]
        except (UnicodeError, ValueError):
            pass
        raise EducationalDispatchUnavailable(code)

    try:
        outcome = json.loads(body.decode("utf-8"))
    except (UnicodeError, ValueError):
        raise EducationalDispatchUnavailable("educational_worker_response_invalid") from None
    if type(outcome) is not dict or outcome.get("assessment_id") != pointer["assessment_id"]:
        raise EducationalDispatchUnavailable("educational_worker_response_invalid")
    if outcome.get("attempt_id") != pointer["attempt_id"]:
        raise EducationalDispatchUnavailable("educational_worker_response_invalid")
    status_value = outcome.get("status")
    if status_value != constants.ASSESSMENT_PENDING_REVIEW:
        raise EducationalDispatchUnavailable("educational_worker_response_invalid")
    result_id = outcome.get("result_id")
    try:
        if not isinstance(result_id, str) or str(uuid.UUID(result_id)) != result_id:
            raise ValueError
    except (ValueError, TypeError, AttributeError):
        raise EducationalDispatchUnavailable("educational_worker_response_invalid") from None

    projection = outcome.get("projection")
    if type(projection) is not dict:
        raise EducationalDispatchUnavailable("educational_worker_response_invalid")

    return DispatchOutcome(
        result_id=result_id,
        status=status_value,
        review_state=str(outcome.get("review_state")),
        result_sha256=str(outcome.get("result_sha256")),
        execution_id=str(outcome.get("execution_id")),
        projection=projection,
    )


__all__ = [
    "ENV_WORKER_TOKEN",
    "ENV_WORKER_URL",
    "INFER_PATH",
    "DispatchOutcome",
    "EducationalDispatchUnavailable",
    "build_dispatch_pointer",
    "dispatch_educational_execution",
    "educational_execution_enabled",
    "worker_configuration",
]
