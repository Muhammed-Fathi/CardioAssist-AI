"""C2 HTTP boundary wrappers: H1a, H1b, S1, S2, S3.

Each route follows the frozen C1 pattern: an ``_impl_*`` function doing the
work (ApiError -> closed error envelope) behind a decorator wrapper that also
maps unexpected exceptions to the static ``500 internal_error`` envelope.
H1b and S1 run through ``run_idempotent`` (``target_ref="none"``) with the
C2 ``on_replay`` live-reauthorization hook; H1a/S2/S3 are plain authenticated
reads inside one ``BEGIN IMMEDIATE`` transaction (session touch included).

No route here can return a score: S1 is always status-only, S2 patient
projection is pre-``B`` status-only with ``research_output: null``, and the
doctor projection is pre-``A3`` (no result is ever read).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from . import assessments, constants, health_profile
from .api import (
    Actor,
    Term1Handler,
    _response,
    envelope,
    error_response_json,
    run_idempotent,
    unexpected_failure_json,
)
from .audit import record
from .c2_authz import (
    require_active_consent,
    require_clinical_patient,
    require_owned_assignment,
)
from .errors import ApiError, api_error
from .tx import write_transaction

_AUTHORIZATION_DENIAL_CODES = frozenset(
    {
        "admin_clinical_content_forbidden",
        "consent_required",
        "ocr_inference_not_authorized",
        "assignment_not_found",
        "assignment_already_revoked",
        "role_profile_mismatch",
        "forbidden",
    }
)


def _authorization_failure_hook(
    *,
    handler: Term1Handler,
    operation: str,
    audit_context: dict[str, str | None],
):
    """Persist metadata-only authorization-denial evidence after savepoint rollback."""
    def write(error: ApiError | None, session: Session | None = None) -> None:
        actor_user_id = audit_context.get("actor_user_id")
        if (
            error is None
            or error.code not in _AUTHORIZATION_DENIAL_CODES
            or session is None
            or actor_user_id is None
        ):
            return
        record(
            session,
            clock=handler.clock,
            event_type=constants.EVENT_AUTHORIZATION_DENIED,
            outcome=constants.OUTCOME_DENIED,
            subject_type=constants.SUBJECT_USER_ACCOUNT,
            subject_id=actor_user_id,
            actor_user_id=actor_user_id,
            code=error.code,
            payload={"operation": operation},
        )

    return write


def register_c2_routes(
    app: FastAPI,
    *,
    handler: Term1Handler,
    document_service_provider: Callable[[], Any] | None = None,
) -> None:
    # ================================================== H1a current profile
    async def _impl_health_profile_get(request: Request) -> JSONResponse:
        try:
            handler.settings()  # fail closed when operator material is unusable
            with write_transaction(handler.database) as session:
                actor = handler.authenticate(
                    session, request, operation=constants.OP_HEALTH_PROFILE_GET
                )
                result = health_profile.get_health_profile(
                    session, account=actor.account
                )
            return _response(200, envelope(**result))
        except ApiError as error:
            return error_response_json(error)

    @app.get("/v1/me/health-profile")
    async def health_profile_get(request: Request) -> JSONResponse:
        try:
            return await _impl_health_profile_get(request)
        except ApiError as error:
            return error_response_json(error)
        except Exception as error:  # noqa: BLE001 - mapped to declared 500
            return unexpected_failure_json(error)

    # ================================================== H1b patch profile
    async def _impl_health_profile_patch(request: Request) -> JSONResponse:
        try:
            body = await handler.body(request, constants.OP_HEALTH_PROFILE_PATCH)
        except ApiError as error:
            return error_response_json(error)

        audit_context: dict[str, str | None] = {"actor_user_id": None}

        def run(session: Session, actor: Actor):
            audit_context["actor_user_id"] = actor.account.user_id
            result = health_profile.patch_health_profile(
                session,
                clock=handler.clock,
                account=actor.account,
                body=body,
            )
            return result, result, False

        def on_replay(session: Session, actor: Actor) -> None:
            audit_context["actor_user_id"] = actor.account.user_id
            # Live reauthorization before any cached 2xx (checkpoint §7).
            profile = require_clinical_patient(session, account=actor.account)
            require_active_consent(session, patient_id=profile.patient_id)

        return run_idempotent(
            handler,
            request,
            operation=constants.OP_HEALTH_PROFILE_PATCH,
            target_ref="none",
            public_fields=dict(body),
            secret_fields={},
            run=run,
            status=200,
            on_replay=on_replay,
            failure_hook=_authorization_failure_hook(
                handler=handler,
                operation=constants.OP_HEALTH_PROFILE_PATCH,
                audit_context=audit_context,
            ),
        )

    @app.patch("/v1/me/health-profile")
    async def health_profile_patch(request: Request) -> JSONResponse:
        try:
            return await _impl_health_profile_patch(request)
        except ApiError as error:
            return error_response_json(error)
        except Exception as error:  # noqa: BLE001 - mapped to declared 500
            return unexpected_failure_json(error)

    # ============================================================ S1 submit
    async def _impl_assessment_create(request: Request) -> JSONResponse:
        try:
            body = await handler.body(request, constants.OP_ASSESSMENT_CREATE)
        except ApiError as error:
            return error_response_json(error)

        audit_context: dict[str, str | None] = {"actor_user_id": None}
        pending_dispatch: dict[str, str] = {}

        def run(session: Session, actor: Actor):
            audit_context["actor_user_id"] = actor.account.user_id
            result = assessments.submit_assessment(
                session,
                clock=handler.clock,
                account=actor.account,
                body=body,
                document_service_provider=document_service_provider,
                pending_dispatch=pending_dispatch,
            )
            return result, result, False

        def on_replay(session: Session, actor: Actor) -> None:
            audit_context["actor_user_id"] = actor.account.user_id
            # Consent first, then the exact assignment — the same operation-
            # specific live scope as the first execution (checkpoint §7).
            profile = require_clinical_patient(session, account=actor.account)
            require_active_consent(session, patient_id=profile.patient_id)
            require_owned_assignment(
                session,
                assignment_id=str(body.get("assignment_id")),
                patient_id=profile.patient_id,
            )

        response = run_idempotent(
            handler,
            request,
            operation=constants.OP_ASSESSMENT_CREATE,
            target_ref="none",
            public_fields=dict(body),
            secret_fields={},
            run=run,
            status=201,
            on_replay=on_replay,
            failure_hook=_authorization_failure_hook(
                handler=handler,
                operation=constants.OP_ASSESSMENT_CREATE,
                audit_context=audit_context,
            ),
        )
        # The dispatch happens HERE: strictly after the submission transaction
        # committed. The response body is unchanged either way — the assessment
        # row itself reports the durable outcome, and a refusal leaves the
        # attempt terminally unavailable with no result row.
        if pending_dispatch:
            assessments.finalize_educational_dispatch(
                handler.database,
                clock=handler.clock,
                pointer=dict(pending_dispatch),
                actor_user_id=str(audit_context["actor_user_id"] or ""),
            )
        return response

    @app.post("/v1/assessments", status_code=201)
    async def assessment_create(request: Request) -> JSONResponse:
        try:
            return await _impl_assessment_create(request)
        except ApiError as error:
            return error_response_json(error)
        except Exception as error:  # noqa: BLE001 - mapped to declared 500
            return unexpected_failure_json(error)

    # ============================================================ S2 detail
    async def _impl_assessment_get(
        assessment_id: str, request: Request
    ) -> JSONResponse:
        try:
            handler.settings()
            with write_transaction(handler.database) as session:
                actor = handler.authenticate(
                    session, request, operation=constants.OP_ASSESSMENT_GET
                )
                result = assessments.get_assessment(
                    session,
                    clock=handler.clock,
                    account=actor.account,
                    assessment_id=assessment_id,
                )
            return _response(200, envelope(**result))
        except ApiError as error:
            return error_response_json(error)

    @app.get("/v1/assessments/{assessment_id}")
    async def assessment_get(assessment_id: str, request: Request) -> JSONResponse:
        try:
            return await _impl_assessment_get(assessment_id, request)
        except ApiError as error:
            return error_response_json(error)
        except Exception as error:  # noqa: BLE001 - mapped to declared 500
            return unexpected_failure_json(error)

    # ============================================================= S3 list
    async def _impl_assessments_list(request: Request) -> JSONResponse:
        try:
            handler.settings()
            with write_transaction(handler.database) as session:
                actor = handler.authenticate(
                    session, request, operation=constants.OP_ME_ASSESSMENTS
                )
                result = assessments.list_assessments(
                    session,
                    clock=handler.clock,
                    account=actor.account,
                    limit_raw=request.query_params.get("limit"),
                    cursor_raw=request.query_params.get("cursor"),
                )
            return _response(200, envelope(**result))
        except ApiError as error:
            return error_response_json(error)

    # ================================================ S5 patient scientific read
    # D5-D §5. The patient's OWN scientific read. Additive: the C2 S2 detail route
    # above keeps its documented ``research_output: null`` contract unchanged.
    #
    # The response body is the presentation document itself (a documented union of
    # two arms), not an envelope around one. Arm A is IBEE's existing status-only
    # patient presentation and is what every patient receives by default; Arm B is
    # IBEE-R2's ``cardioassist.term1.explanation_patient_b/v2`` and requires an
    # operator-granted Patient Display B scope bound to this exact result.
    #
    # Note there is NO parameter here that could move a caller to Arm B: ``language``
    # selects a locale, nothing else. Authorization is read from durable grant rows
    # inside the read, never from the request.
    async def _impl_me_scientific_read(
        assessment_id: str, request: Request
    ) -> JSONResponse:
        try:
            handler.settings()
            operation = constants.OP_ME_SCIENTIFIC_READ
            from backend.app.term1 import patient_scientific_read

            try:
                language = patient_scientific_read.normalize_language(
                    request.query_params.get("language")
                )
            except patient_scientific_read.PatientRequestRefused:
                # A bad locale is a CLIENT error. Reporting it as
                # ``assessment_not_found`` would disguise a typo as an
                # authorization failure.
                raise api_error("validation_failed") from None
            with write_transaction(handler.database) as session:
                actor = handler.authenticate(session, request, operation=operation)
                if actor.account.role != constants.ROLE_PATIENT:
                    # Doctors read through the doctor route; admin clinical
                    # content is forbidden. Non-enumerating, like the detail route.
                    raise api_error("assessment_not_found")
                try:
                    document = patient_scientific_read.read_patient_scientific(
                        session=session,
                        account=actor.account,
                        assessment_id=assessment_id,
                        language=language,
                    )
                except patient_scientific_read.PatientReadRefused:
                    # Authorization or evidence failure: the caller must not learn
                    # which gate failed, and must not learn whether the assessment
                    # exists. Non-enumerating by construction.
                    raise api_error("assessment_not_found") from None
            return _response(200, document)
        except ApiError as error:
            return error_response_json(error)

    @app.get("/v1/me/assessments/{assessment_id}/scientific-read")
    async def me_scientific_read(assessment_id: str, request: Request) -> JSONResponse:
        try:
            return await _impl_me_scientific_read(assessment_id, request)
        except ApiError as error:
            return error_response_json(error)
        except Exception as error:  # noqa: BLE001 - mapped to declared 500
            return unexpected_failure_json(error)

    @app.get("/v1/me/assessments")
    async def assessments_list(request: Request) -> JSONResponse:
        try:
            return await _impl_assessments_list(request)
        except ApiError as error:
            return error_response_json(error)
        except Exception as error:  # noqa: BLE001 - mapped to declared 500
            return unexpected_failure_json(error)
