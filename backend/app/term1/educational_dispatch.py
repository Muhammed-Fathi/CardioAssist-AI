"""D4-R1 F03 — authorized educational dispatch from the application process.

This is the ONLY place the FastAPI application reaches the educational execution
boundary. It is deliberately thin and deliberately ML-free: no numpy, scipy,
sklearn or joblib import happens in this process, now or transitively. The
execution itself runs in the isolated worker process (``term1_ai_worker.
d4r1_educational_worker``) behind the existing authenticated loopback IPC
protocol.

Authorization is composed from things this process can actually verify:

* the durable activation row + publication grant (the existing double gate);
* for an OCR-sourced assessment, the applicable LIVE OCR scope, re-decided from
  durable rows immediately before the worker is contacted (URC-R2 F01);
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


def _live_ocr_scope_permitted(database: Any, assessment_id: str) -> bool | None:
    """Re-decide the OCR scope now, from durable rows only.

    Returns ``True`` when the assessment is OCR-sourced and its live scope is
    permitting, ``False`` when it is OCR-sourced and the scope no longer is, and
    ``None`` when the provenance could not be established (no database handle, no
    row, an unknown source kind). The caller refuses on anything but ``True``.

    The decision reuses :func:`ocr_inference_authorization.ocr_inference_decision`
    -- one authorization helper, not a second parallel policy. The document and
    extraction identity it is given come from the PERSISTED ``assessment_document``
    binding written by the intake transaction, never from the request, so a caller
    cannot name a permissive binding at dispatch time.
    """
    if database is None:
        return None
    from . import constants

    source_kind = _source_kind(database, assessment_id)
    if source_kind == constants.SOURCE_KIND_MANUAL:
        # Manual provenance is independent of the OCR scope by construction.
        return True
    if source_kind != constants.SOURCE_KIND_OCR_CONFIRMED:
        return None
    return _ocr_binding_is_live(database, assessment_id)


def _ocr_binding_is_live(database: Any, assessment_id: str) -> bool:
    """The persisted OCR binding still satisfies the live scope."""
    from sqlalchemy import select

    from ..term1_c2_documents.models import AssessmentDocument
    from . import ocr_inference_authorization
    from .tx import read_transaction

    with read_transaction(database) as session:
        binding = session.execute(
            select(
                AssessmentDocument.extraction_id,
                AssessmentDocument.extraction_version,
            ).where(
                AssessmentDocument.assessment_id == assessment_id,
                AssessmentDocument.attachment_role
                == "OCR_SOURCE_REPORT",
            )
        ).first()
        if binding is None:
            # An OCR-sourced assessment with no OCR binding is not a manual
            # assessment; it is unbound provenance, which fails closed.
            return False
        decision = ocr_inference_authorization.ocr_inference_decision(
            session,
            document_id=None,
            extraction_id=binding[0],
            extraction_version=binding[1],
        )
        return ocr_inference_authorization.is_permitted(decision)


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


def _source_kind(database: Any, assessment_id: str) -> str | None:
    """The PERSISTED source kind of this assessment, read from the database.

    Deliberately a fresh read rather than a value carried in from the request: the
    dispatch pointer is three identifiers, and provenance must come from the row
    the intake transaction committed. ``None`` means the assessment is gone, which
    the caller treats as a refusal.
    """
    from sqlalchemy import select

    from .models import Assessment
    from .tx import read_transaction

    with read_transaction(database) as session:
        row = session.execute(
            select(Assessment.source_kind).where(
                Assessment.assessment_id == assessment_id
            )
        ).scalar_one_or_none()
    return row


def dispatch_educational_execution(
    *, assessment: Any, attempt: Any, database: Any = None
) -> DispatchOutcome:
    """Ask the isolated worker to execute and persist this attempt.

    Raises :class:`EducationalDispatchUnavailable` with a stable code on every
    failure path. Never returns a partial or invented outcome.

    **URC-R2 F01 — the live OCR scope is re-decided before any dispatch.** For an
    OCR-sourced assessment the applicable OCR scope is consulted HERE, immediately
    before the worker is contacted, from durable rows only. A scope revoked between
    intake and dispatch therefore refuses with zero worker invocations. The
    pre-intake decision does not carry: it is re-sampled, never remembered.

    A manual assessment is never gated on the OCR scope — its admission is the
    publication authority alone, as before. ``database`` is required to perform the
    OCR re-check; when it is absent the provenance cannot be established and an
    OCR-sourced dispatch refuses rather than assuming manual.
    """
    configuration = worker_configuration()
    if configuration is None:
        raise EducationalDispatchUnavailable("educational_worker_not_configured")
    url, token = configuration

    # URC-R2 F01: the live OCR scope is part of dispatch authorization.
    if _live_ocr_scope_permitted(database, assessment.assessment_id) is not True:
        raise EducationalDispatchUnavailable("ocr_scope_not_authorized")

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
