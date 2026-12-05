"""Additive FastAPI routes for the isolated C3 API integration candidate.

This module is intentionally not imported by ``backend.app.main`` on the active
branch. The separate application-composition patch is the only place that
registers these routes or merges their proposed OpenAPI paths. All operations
reuse C1 session validation and transaction-scoped durable idempotency, C2's
immutable snapshot/document records, and the existing private blob store.
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from starlette.concurrency import run_in_threadpool

from ..term1 import crypto
from ..term1.api import (
    Term1Handler,
    error_response_json,
    unexpected_failure_json,
)
from ..term1.errors import ApiError
from ..term1.tx import write_transaction
from . import constants as C
from .errors import C3WorkflowError
from .pagination import CursorCodec
from .service import C3WorkflowService
from .validation import (
    parse_page,
    require_idempotency_key,
    require_uuid,
    validate_acknowledgement_body,
    validate_follow_up_body,
    validate_mark_read_body,
    validate_review_body,
)

NO_STORE = {"Cache-Control": "no-store", "Pragma": "no-cache"}
MAX_JSON_BODY_BYTES = 16_384

# Candidate operation IDs are kept separate from the accepted C1/C2 catalogue.
OP_D1 = "GET /v1/doctor/patients"
OP_D2 = "GET /v1/doctor/assignments/{assignment_id}/assessments"
OP_D3 = "POST /v1/assessments/{assessment_id}/reviews"
OP_D4 = "POST /v1/assessments/{assessment_id}/follow-up"
OP_M1 = "GET /v1/me/messages"
OP_M2 = "GET /v1/me/notifications"
OP_M3 = "POST /v1/me/notifications/{notification_id}/read"
OP_H2 = "GET /v1/me/history"
OP_H3 = "GET /v1/doctor/assignments/{assignment_id}/history"
OP_DOC8 = "GET /v1/doctor/assignments/{assignment_id}/documents/{document_id}/content"
OP_DOC9 = (
    "POST /v1/doctor/assignments/{assignment_id}/assessments/{assessment_id}/"
    "documents/{document_id}/acknowledge"
)
# D5-A01: the authorized doctor scientific read (additive; the S2 detail route is
# unchanged and still projects research_output: null).
OP_D5A1 = "GET /v1/doctor/assessments/{assessment_id}/scientific-read"


def _json_response(status: int, body: dict[str, Any]) -> JSONResponse:
    return JSONResponse(body, status_code=status, headers=dict(NO_STORE))


def _c3_error_response(error: C3WorkflowError) -> JSONResponse:
    return _json_response(
        error.status,
        {
            "contract_version": C.CONTRACT_VERSION,
            "error": {"code": error.code, "message": error.message},
        },
    )


async def _body(request: Request) -> dict[str, Any]:
    """Read and strictly parse a small JSON body before domain execution."""
    import json

    from ..main_helpers import finite_float, reject_constant, unique_object
    from .errors import fail

    content_type = (
        request.headers.get("content-type", "").partition(";")[0].strip().lower()
    )
    if content_type != "application/json":
        fail("malformed_request")
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            if int(content_length) > MAX_JSON_BODY_BYTES:
                fail("malformed_request")
        except ValueError:
            fail("malformed_request")
    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > MAX_JSON_BODY_BYTES:
            fail("malformed_request")
        chunks.append(chunk)
    raw = b"".join(chunks)
    if not raw.strip():
        fail("malformed_request")
    try:
        parsed = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=unique_object,
            parse_float=finite_float,
            parse_constant=reject_constant,
        )
    except (ValueError, UnicodeError, RecursionError):
        fail("malformed_request")
    if (
        not isinstance(parsed, dict)
        or parsed.get("contract_version") != C.CONTRACT_VERSION
    ):
        fail("malformed_request")
    return parsed


def _actor_user_id(handler: Term1Handler, request: Request, operation: str) -> str:
    """Resolve identity using C1 inside a real transaction before C3 service.

    The C3 SQL unit of work validates the same bearer token again while holding
    its own transaction, closing the gap between this identity lookup and the
    business operation. This preliminary read contains no domain-object query.
    """
    handler.settings()
    with write_transaction(handler.database) as session:
        actor = handler.authenticate(session, request, operation=operation)
        return actor.account.user_id


def _make_service(
    app: FastAPI, handler: Term1Handler, request: Request, operation: str
):
    # Import the shared-metadata C3 ORM only when an isolated C3 app is actually
    # serving a C3 request. This prevents an import from changing baseline C1/C2
    # metadata discovery during unrelated migration checks.
    from .sqlalchemy_adapter import SQLAlchemyC3Backend

    settings = handler.settings()
    bearer = handler.bearer(request)
    store = None
    if operation == OP_DOC8:
        # C2 owns the secure root and verified-byte reader. No C3 filesystem
        # path is accepted from the request or constructed from patient input.
        doc_handler = getattr(app.state, "doc", None)
        if doc_handler is None:
            from .errors import fail

            fail("internal_error")
        store = doc_handler.service().store
    backend = SQLAlchemyC3Backend(
        database=handler.database,
        clock=handler.clock,
        pepper=settings.pepper,
        bearer_token=bearer,
        operation=operation,
        document_store=store,
    )
    cursor_key = bytes.fromhex(
        crypto.hmac_hex(
            settings.pepper, "term1.c3.cursor-key.v1", b"cursor-signing-key"
        )
    )
    return C3WorkflowService(backend=backend, cursor_codec=CursorCodec(cursor_key))


def register_c3_routes(app: FastAPI, *, handler: Term1Handler) -> None:
    """Attach D1–D4, M1–M3, H2–H3 and DOC8–DOC9 to an isolated app."""

    async def _run_json(
        request: Request,
        *,
        operation: str,
        method: str,
        status: int = 200,
        path_fields: dict[str, Any] | None = None,
        body: dict[str, Any] | None = None,
        page: tuple[int, str | None] | None = None,
        idempotency_key: str | None = None,
    ) -> JSONResponse:
        try:
            user_id = await run_in_threadpool(
                _actor_user_id, handler, request, operation
            )
            service = _make_service(app, handler, request, operation)
            kwargs: dict[str, Any] = {"actor_user_id": user_id}
            if path_fields:
                kwargs.update(path_fields)
            if body is not None:
                kwargs["body"] = body
            if page is not None:
                kwargs["limit"] = str(page[0])
                kwargs["cursor"] = request.query_params.get("cursor")
            if idempotency_key is not None:
                kwargs["idempotency_key"] = idempotency_key
            result = await run_in_threadpool(getattr(service, method), **kwargs)
            return _json_response(status, result)
        except C3WorkflowError as error:
            return _c3_error_response(error)
        except ApiError as error:
            return error_response_json(error)
        except Exception as error:  # noqa: BLE001 - fixed/redacted C1 boundary
            return unexpected_failure_json(error)

    async def _run_doc8(
        request: Request, *, assignment_id: str, document_id: str
    ) -> Response:
        try:
            user_id = await run_in_threadpool(_actor_user_id, handler, request, OP_DOC8)
            service = _make_service(app, handler, request, OP_DOC8)
            content = await run_in_threadpool(
                service.get_original_document,
                actor_user_id=user_id,
                assignment_id=assignment_id,
                document_id=document_id,
            )
            return Response(
                content=content.data,
                status_code=200,
                media_type=content.media_type,
                headers=dict(content.headers),
            )
        except C3WorkflowError as error:
            return _c3_error_response(error)
        except ApiError as error:
            return error_response_json(error)
        except Exception as error:  # noqa: BLE001
            return unexpected_failure_json(error)

    @app.get("/v1/doctor/patients")
    async def d1_doctor_patients(request: Request) -> JSONResponse:
        try:
            page = parse_page(
                request.query_params.get("limit"), request.query_params.get("cursor")
            )
            return await _run_json(
                request, operation=OP_D1, method="list_doctor_patients", page=page
            )
        except C3WorkflowError as error:
            return _c3_error_response(error)
        except ApiError as error:
            return error_response_json(error)
        except Exception as error:  # noqa: BLE001 - fixed/redacted C1 boundary
            return unexpected_failure_json(error)

    @app.get("/v1/doctor/assignments/{assignment_id}/assessments")
    async def d2_review_queue(assignment_id: str, request: Request) -> JSONResponse:
        try:
            assignment_id = require_uuid(assignment_id, field="assignment_id")
            page = parse_page(
                request.query_params.get("limit"), request.query_params.get("cursor")
            )
            return await _run_json(
                request,
                operation=OP_D2,
                method="list_review_queue",
                path_fields={"assignment_id": assignment_id},
                page=page,
            )
        except C3WorkflowError as error:
            return _c3_error_response(error)
        except ApiError as error:
            return error_response_json(error)
        except Exception as error:  # noqa: BLE001 - fixed/redacted C1 boundary
            return unexpected_failure_json(error)

    @app.get("/v1/doctor/assessments/{assessment_id}/scientific-read")
    async def d5a1_scientific_read(assessment_id: str, request: Request) -> JSONResponse:
        """D5-A01 — the assigned doctor's authorized scientific read.

        Additive: reuses every existing C3 authorization step and the single
        activation-gated result producer. The C2 S2 detail route keeps its
        documented ``research_output: null`` contract unchanged.
        """
        try:
            language = request.query_params.get("language")
            return await _run_json(
                request,
                operation=OP_D5A1,
                method="get_doctor_scientific_read",
                path_fields={"assessment_id": assessment_id, "language": language},
            )
        except C3WorkflowError as error:
            return _c3_error_response(error)
        except ApiError as error:
            return error_response_json(error)
        except Exception as error:  # noqa: BLE001 - fixed/redacted C1 boundary
            return unexpected_failure_json(error)

    @app.post("/v1/assessments/{assessment_id}/reviews", status_code=201)
    async def d3_record_review(assessment_id: str, request: Request) -> JSONResponse:
        try:
            assessment_id = require_uuid(assessment_id, field="assessment_id")
            body = validate_review_body(await _body(request))
            key = require_idempotency_key(handler.idempotency_key(request))
            return await _run_json(
                request,
                operation=OP_D3,
                method="record_review",
                status=201,
                path_fields={"assessment_id": assessment_id},
                body=body,
                idempotency_key=key,
            )
        except C3WorkflowError as error:
            return _c3_error_response(error)
        except ApiError as error:
            return error_response_json(error)
        except Exception as error:  # noqa: BLE001 - fixed/redacted C1 boundary
            return unexpected_failure_json(error)

    @app.post("/v1/assessments/{assessment_id}/follow-up", status_code=201)
    async def d4_create_follow_up(assessment_id: str, request: Request) -> JSONResponse:
        try:
            assessment_id = require_uuid(assessment_id, field="assessment_id")
            body = validate_follow_up_body(await _body(request))
            key = require_idempotency_key(handler.idempotency_key(request))
            return await _run_json(
                request,
                operation=OP_D4,
                method="create_follow_up",
                status=201,
                path_fields={"assessment_id": assessment_id},
                body=body,
                idempotency_key=key,
            )
        except C3WorkflowError as error:
            return _c3_error_response(error)
        except ApiError as error:
            return error_response_json(error)
        except Exception as error:  # noqa: BLE001 - fixed/redacted C1 boundary
            return unexpected_failure_json(error)

    @app.get("/v1/me/messages")
    async def m1_messages(request: Request) -> JSONResponse:
        try:
            page = parse_page(
                request.query_params.get("limit"), request.query_params.get("cursor")
            )
            return await _run_json(
                request, operation=OP_M1, method="list_my_messages", page=page
            )
        except C3WorkflowError as error:
            return _c3_error_response(error)
        except ApiError as error:
            return error_response_json(error)
        except Exception as error:  # noqa: BLE001 - fixed/redacted C1 boundary
            return unexpected_failure_json(error)

    @app.get("/v1/me/notifications")
    async def m2_notifications(request: Request) -> JSONResponse:
        try:
            page = parse_page(
                request.query_params.get("limit"), request.query_params.get("cursor")
            )
            return await _run_json(
                request, operation=OP_M2, method="list_my_notifications", page=page
            )
        except C3WorkflowError as error:
            return _c3_error_response(error)
        except ApiError as error:
            return error_response_json(error)
        except Exception as error:  # noqa: BLE001 - fixed/redacted C1 boundary
            return unexpected_failure_json(error)

    @app.post("/v1/me/notifications/{notification_id}/read")
    async def m3_mark_read(notification_id: str, request: Request) -> JSONResponse:
        try:
            notification_id = require_uuid(notification_id, field="notification_id")
            body = validate_mark_read_body(await _body(request))
            key = require_idempotency_key(handler.idempotency_key(request))
            return await _run_json(
                request,
                operation=OP_M3,
                method="mark_notification_read",
                path_fields={"notification_id": notification_id},
                body=body,
                idempotency_key=key,
            )
        except C3WorkflowError as error:
            return _c3_error_response(error)
        except ApiError as error:
            return error_response_json(error)
        except Exception as error:  # noqa: BLE001 - fixed/redacted C1 boundary
            return unexpected_failure_json(error)

    @app.get("/v1/me/history")
    async def h2_patient_history(request: Request) -> JSONResponse:
        try:
            page = parse_page(
                request.query_params.get("limit"), request.query_params.get("cursor")
            )
            return await _run_json(
                request, operation=OP_H2, method="patient_history", page=page
            )
        except C3WorkflowError as error:
            return _c3_error_response(error)
        except ApiError as error:
            return error_response_json(error)
        except Exception as error:  # noqa: BLE001 - fixed/redacted C1 boundary
            return unexpected_failure_json(error)

    @app.get("/v1/doctor/assignments/{assignment_id}/history")
    async def h3_assignment_history(
        assignment_id: str, request: Request
    ) -> JSONResponse:
        try:
            assignment_id = require_uuid(assignment_id, field="assignment_id")
            page = parse_page(
                request.query_params.get("limit"), request.query_params.get("cursor")
            )
            return await _run_json(
                request,
                operation=OP_H3,
                method="doctor_assignment_history",
                path_fields={"assignment_id": assignment_id},
                page=page,
            )
        except C3WorkflowError as error:
            return _c3_error_response(error)
        except ApiError as error:
            return error_response_json(error)
        except Exception as error:  # noqa: BLE001 - fixed/redacted C1 boundary
            return unexpected_failure_json(error)

    @app.get("/v1/doctor/assignments/{assignment_id}/documents/{document_id}/content")
    async def doc8_download(
        assignment_id: str, document_id: str, request: Request
    ) -> Response:
        try:
            assignment_id = require_uuid(assignment_id, field="assignment_id")
            document_id = require_uuid(document_id, field="document_id")
            return await _run_doc8(
                request, assignment_id=assignment_id, document_id=document_id
            )
        except C3WorkflowError as error:
            return _c3_error_response(error)
        except ApiError as error:
            return error_response_json(error)
        except Exception as error:  # noqa: BLE001 - fixed/redacted C1 boundary
            return unexpected_failure_json(error)

    @app.post(
        "/v1/doctor/assignments/{assignment_id}/assessments/{assessment_id}/documents/{document_id}/acknowledge"
    )
    async def doc9_acknowledge(
        assignment_id: str,
        assessment_id: str,
        document_id: str,
        request: Request,
    ) -> JSONResponse:
        try:
            assignment_id = require_uuid(assignment_id, field="assignment_id")
            assessment_id = require_uuid(assessment_id, field="assessment_id")
            document_id = require_uuid(document_id, field="document_id")
            body = validate_acknowledgement_body(await _body(request))
            key = require_idempotency_key(handler.idempotency_key(request))
            return await _run_json(
                request,
                operation=OP_DOC9,
                method="acknowledge_bound_document",
                path_fields={
                    "assignment_id": assignment_id,
                    "assessment_id": assessment_id,
                    "document_id": document_id,
                },
                body=body,
                idempotency_key=key,
            )
        except C3WorkflowError as error:
            return _c3_error_response(error)
        except ApiError as error:
            return error_response_json(error)
        except Exception as error:  # noqa: BLE001 - fixed/redacted C1 boundary
            return unexpected_failure_json(error)


__all__ = [
    "OP_D1",
    "OP_D2",
    "OP_D3",
    "OP_D4",
    "OP_D5A1",
    "OP_DOC8",
    "OP_DOC9",
    "OP_H2",
    "OP_H3",
    "OP_M1",
    "OP_M2",
    "OP_M3",
    "register_c3_routes",
]
