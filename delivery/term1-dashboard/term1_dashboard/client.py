"""The dashboard's application client: one object the screens call.

Two clearly separated modes, chosen explicitly and never switched by a fallback:

``demo``
    The standalone fabricated demonstration. Reads come from the pinned fixtures
    through :class:`term1_dashboard.transport.demo.DemoTransport`, in the same
    response shapes the served API returns. Nothing is written, ever.

``connected``
    The prepared connected educational application. Every read and every action
    goes over :class:`term1_dashboard.transport.base.HttpTransport` to a real
    D5-C deployment, and the *authenticated session* -- not a sidebar control --
    decides the role. If a request fails, the failure is returned to the screen
    as a typed error and the screen renders it. There is no code path here that
    answers a failed request from a fixture.

Why a client and not the transports directly: a page action is more than one
HTTP call. Submitting the five-field panel has to use the profile version that
was read, the review has to carry the review state and version it was shown, and
"mark this notification read" has to send the version it displayed. Those
couplings are enforced here, once, instead of in eight screens.

Nothing in this module computes a scientific value, renders explanation text, or
treats a missing scientific payload as an invitation to use a fixture.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Final

import streamlit as st

from .transport import (
    CAPABILITIES,
    AuthSession,
    HttpTransport,
    PollIncomplete,
    Refused,
    ReturnedBodyError,
    SessionExpired,
    Transport,
    TransportError,
    UnsupportedCapability,
    build_transport,
)
from .transport import contract as c
from .transport.demo import DemoTransport

MODE_DEMO: Final[str] = "demo"
MODE_CONNECTED: Final[str] = "connected"
MODES: Final[tuple[str, ...]] = (MODE_DEMO, MODE_CONNECTED)

#: Environment variable a Windows deployment sets to point the dashboard at the
#: served application. Absent means connected mode has nothing to connect to, and
#: the connect screen says so instead of guessing a host.
ENV_BASE_URL: Final[str] = "CARDIOASSIST_API_BASE_URL"

#: Roles the served application issues. Anything else is refused before a screen
#: is chosen, so an unexpected role cannot inherit a patient sidebar.
KNOWN_ROLES: Final[tuple[str, ...]] = ("patient", "doctor", "admin")


class NotConnected(TransportError):
    """Connected mode was requested without a backend to connect to."""

    def __init__(self, message: str) -> None:
        super().__init__(message, code="not_connected")


class WrongRole(TransportError):
    """The authenticated session's role may not open the requested screen."""

    def __init__(self, role: str, screen: str) -> None:
        super().__init__(
            f"the signed-in {role or 'unknown'} session cannot open {screen}",
            code="wrong_role",
        )
        self.role = role
        self.screen = screen


@dataclass
class Connection:
    """What the session knows about its own connection. No token is stored here."""

    mode: str = MODE_DEMO
    base_url: str = ""
    role: str = ""
    user_id: str = ""
    display_name: str = ""
    email: str = ""
    password_change_required: bool = False
    #: The status the backend reported for this account (``/v1/auth/me``). Empty
    #: before sign-in, never defaulted to a healthy value.
    status: str = ""
    signed_in_at: str = ""
    backend_error: str = ""
    demo_notice: str = ""
    extra: dict[str, Any] = field(default_factory=dict)

    def public(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "role": self.role,
            "user_id": self.user_id,
            "display_name": self.display_name,
            "email": self.email,
            "password_change_required": self.password_change_required,
            "status": self.status,
            "backend_error": self.backend_error,
        }


# ------------------------------------------------------------------ session glue
def _transport_slot() -> dict[str, Any]:
    """The transport and token live in one session-state slot, never in a widget."""

    return st.session_state.setdefault("_transport", {})


def _connection() -> Connection:
    existing = st.session_state.get("_connection")
    if isinstance(existing, Connection):
        return existing
    connection = Connection()
    st.session_state["_connection"] = connection
    return connection


def connection() -> Connection:
    return _connection()


def mode() -> str:
    return _connection().mode


def connected() -> bool:
    return _connection().mode == MODE_CONNECTED


def role() -> str:
    """The authenticated role in connected mode; the previewed role in demo mode.

    In connected mode this is read from the backend's own ``/v1/auth/me`` answer
    (via the login response), never from a sidebar control.
    """

    if connected():
        return _connection().role
    from . import state

    return state.role()


def base_url() -> str:
    configured = _connection().base_url or os.environ.get(ENV_BASE_URL, "")
    return configured.strip().rstrip("/")


def _set_mode(new_mode: str) -> None:
    if new_mode not in MODES:
        raise ValueError(new_mode)
    conn = _connection()
    if new_mode == conn.mode:
        return
    # Leaving connected mode drops the credential. Re-entering requires a login,
    # so a reviewer can never carry a token from one mode into another.
    _drop_transport()
    conn.mode = new_mode
    conn.role = ""
    conn.user_id = ""
    conn.display_name = ""
    conn.email = ""
    conn.password_change_required = False
    conn.status = ""
    conn.backend_error = ""


def _drop_transport() -> None:
    slot = _transport_slot()
    transport = slot.get("transport")
    if isinstance(transport, HttpTransport):
        transport.attach(None)
    slot.clear()
    st.session_state.pop("_client_cache", None)
    st.session_state.pop("_last_error", None)


def start_demo() -> None:
    _set_mode(MODE_DEMO)


def sign_out() -> None:
    """Sign out: revoke server-side when possible, then clear *all* client state."""

    slot = _transport_slot()
    transport = slot.get("transport")
    notice = ""
    if isinstance(transport, HttpTransport) and transport.session is not None:
        try:
            transport.logout()
        except TransportError as error:
            # The token is dropped regardless: a failed revoke must not leave a
            # credential alive in the browser session.
            notice = error.code
    _drop_transport()
    conn = _connection()
    conn.role = ""
    conn.user_id = ""
    conn.display_name = ""
    conn.email = ""
    conn.password_change_required = False
    conn.status = ""
    conn.backend_error = ""
    conn.signed_in_at = ""
    conn.extra = {}
    for key in (
        "connected_screen",
        "connected_assessment_id",
        "connected_selected_document",
        "connected_review_decision",
        "connected_review_rationale",
        "connected_review_reason",
        "connected_notice",
        "connected_invitation",
        "connected_visit",
        "connected_poll",
        "connected_scientific",
    ):
        st.session_state.pop(key, None)
    if notice:
        st.session_state["connected_signed_out_notice"] = notice


# ------------------------------------------------------------------ caching
def _cache() -> dict[str, Any]:
    return st.session_state.setdefault("_client_cache", {})


def _cached(key: str, producer):
    cache = _cache()
    if key not in cache:
        cache[key] = producer()
    return cache[key]


def invalidate(*prefixes: str) -> None:
    cache = _cache()
    for key in list(cache):
        if any(key == prefix or key.startswith(prefix + ":") for prefix in prefixes):
            del cache[key]


# ------------------------------------------------------------------ transport
def transport() -> Transport:
    """The transport for the current mode. Never upgrades, never falls back."""

    slot = _transport_slot()
    existing = slot.get("transport")
    if connected():
        if isinstance(existing, HttpTransport):
            return existing
        if not base_url():
            raise NotConnected(
                f"connected mode needs a backend URL: set {ENV_BASE_URL} in the environment "
                "or enter it on the connection screen"
            )
        built = build_transport("http", base_url=base_url(), enable_http=True)
        assert isinstance(built, HttpTransport)
        slot["transport"] = built
        return built
    if isinstance(existing, DemoTransport):
        return existing
    slot.clear()
    demo = build_transport("demo")
    assert isinstance(demo, DemoTransport)
    slot["transport"] = demo
    return demo


def session() -> AuthSession | None:
    current = _transport_slot().get("transport")
    if isinstance(current, HttpTransport):
        return current.session
    return None


def signed_in() -> bool:
    return session() is not None


# ------------------------------------------------------------------ sign in
def _adopt(payload: dict[str, Any], *, role_hint: str = "") -> Connection:
    conn = _connection()
    conn.role = str(payload.get("role") or role_hint or "")
    conn.user_id = str(payload.get("user_id") or "")
    conn.password_change_required = bool(payload.get("password_change_required"))
    conn.email = str(payload.get("email") or "")
    conn.status = str(payload.get("status") or "")
    conn.display_name = str(payload.get("display_name") or "")
    conn.signed_in_at = str(payload.get("expires_at") or "")
    conn.backend_error = ""
    st.session_state["_client_cache"] = {}
    return conn


def login(email: str, password: str) -> Connection:
    """Sign in. The role comes from the server's answer, not from the caller."""

    client = transport()
    auth = client.login(email, password)  # type: ignore[attr-defined]
    conn = _adopt(auth.public(), role_hint=auth.role)
    conn.signed_in_at = auth.expires_at
    try:
        me = client.me()  # type: ignore[attr-defined]
    except TransportError:
        me = {}
    if me:
        conn.role = str(me.get("role") or conn.role)
        conn.display_name = str(me.get("display_name") or conn.display_name)
        conn.email = str(me.get("email") or conn.email)
        conn.password_change_required = bool(me.get("password_change_required"))
        conn.status = str(me.get("status") or conn.status)
    if conn.role not in KNOWN_ROLES:
        # Fail closed: an unrecognised role has no screens, and keeping the token
        # would let a later run try again with a session we cannot place.
        sign_out()
        raise WrongRole(conn.role, "any screen")
    st.session_state["_client_cache"] = {}
    st.session_state.pop("connected_signed_out_notice", None)
    return conn


def register_patient(*, access_code: str, identifier: str, email: str, password: str,
                     consent_ack: bool) -> dict[str, Any]:
    client = transport()
    payload = client.register_patient(  # type: ignore[attr-defined]
        access_code=access_code, identifier=identifier, email=email,
        password=password, consent_ack=consent_ack,
    )
    _adopt(payload, role_hint="patient")
    return payload


def change_password(current_password: str, new_password: str) -> dict[str, Any]:
    client = transport()
    payload = client.change_password(current_password=current_password, new_password=new_password)  # type: ignore[attr-defined]
    conn = _connection()
    conn.password_change_required = False
    # The served route revokes the other sessions and keeps this one; the token
    # is unchanged, so nothing else has to be re-authenticated.
    return payload


def refresh_session() -> Connection:
    client = transport()
    auth = client.refresh()  # type: ignore[attr-defined]
    return _adopt(auth.public(), role_hint=auth.role)


def me() -> dict[str, Any]:
    return _cached("me", lambda: transport().me())  # type: ignore[attr-defined]


# ------------------------------------------------------------------ guards
def require_role(*allowed: str) -> None:
    current = role()
    if current not in allowed:
        raise WrongRole(current, "/".join(allowed))


def require(capability: str) -> Any:
    """Refuse a screen action whose capability is not served, before any call."""

    state = transport().capability(capability)
    if not state.available:
        raise UnsupportedCapability(capability, state.reason or CAPABILITIES[capability].note)
    return state


# ------------------------------------------------------------------ enrolment / visits
def provision_doctor(email: str, display_name: str) -> dict[str, Any]:
    return transport().provision_doctor(email, display_name)  # type: ignore[attr-defined]


def link_patient(access_code: str, identifier: str) -> dict[str, Any]:
    return transport().link_patient(access_code, identifier)  # type: ignore[attr-defined]


def create_visit(*, visit_ref: str, subject_identifier: str, asserted_visit_at: str,
                 attestation_code: str) -> dict[str, Any]:
    payload = transport().create_visit(  # type: ignore[attr-defined]
        visit_ref=visit_ref, subject_identifier=subject_identifier,
        asserted_visit_at=asserted_visit_at, attestation_code=attestation_code,
    )
    st.session_state["connected_visit"] = payload
    invalidate("assignments")
    return payload


def create_invitation(visit_id: str) -> dict[str, Any]:
    payload = transport().create_invitation(visit_id)  # type: ignore[attr-defined]
    st.session_state["connected_invitation"] = payload
    return payload


# ------------------------------------------------------------------ reads
def assignments() -> dict[str, Any]:
    return _cached("assignments", lambda: transport().my_assignments())  # type: ignore[attr-defined]


def assigned_patients() -> dict[str, Any]:
    return _cached("assigned_patients", lambda: transport().assigned_patients())  # type: ignore[attr-defined]


def health_profile() -> dict[str, Any]:
    return _cached("health_profile", lambda: transport().health_profile())  # type: ignore[attr-defined]


def review_queue(assignment_id: str) -> dict[str, Any]:
    return _cached(
        f"review_queue:{assignment_id}",
        lambda: transport().review_queue(assignment_id),  # type: ignore[attr-defined]
    )


def documents() -> dict[str, Any]:
    return _cached("documents", lambda: transport().list_documents())  # type: ignore[attr-defined]


def read_document(document_id: str) -> dict[str, Any]:
    return _cached(f"document:{document_id}", lambda: transport().read_document(document_id))  # type: ignore[attr-defined]


def document_bytes(document_id: str) -> tuple[bytes, str]:
    return _cached(f"document_bytes:{document_id}", lambda: transport().document_content(document_id))  # type: ignore[attr-defined]


def extraction(document_id: str) -> dict[str, Any]:
    return _cached(f"extraction:{document_id}", lambda: transport().read_extraction(document_id))  # type: ignore[attr-defined]


def assessments() -> dict[str, Any]:
    return _cached("assessments", lambda: transport().list_assessments())  # type: ignore[attr-defined]


def assessment(assessment_id: str) -> dict[str, Any]:
    return _cached(
        f"assessment:{assessment_id}",
        lambda: transport().read_assessment(assessment_id).payload,  # type: ignore[attr-defined]
    )


def notifications() -> dict[str, Any]:
    return _cached("notifications", lambda: transport().list_notifications())  # type: ignore[attr-defined]


def messages() -> dict[str, Any]:
    return _cached("messages", lambda: transport().list_messages())  # type: ignore[attr-defined]


def history() -> dict[str, Any]:
    return _cached("history", lambda: transport().patient_history())  # type: ignore[attr-defined]


def doctor_history(assignment_id: str) -> dict[str, Any]:
    return _cached(f"doctor_history:{assignment_id}", lambda: transport().doctor_history(assignment_id))  # type: ignore[attr-defined]


def scientific_read(assessment_id: str) -> dict[str, Any]:
    """The authorized doctor scientific read, fetched once per assessment.

    Both languages are requested in a single call. The UI language is then a
    render-time choice among the returned explanations, so changing the language
    issues no request at all -- and therefore cannot re-render server-side, let
    alone run inference.
    """

    def fetch() -> dict[str, Any]:
        client = transport()
        demo = isinstance(client, DemoTransport)
        if demo:
            return client.scientific_read_shape(assessment_id)
        return client.scientific_read(assessment_id, None)  # type: ignore[call-arg]

    return _cached(f"scientific:{assessment_id}", fetch)


def patient_scientific_read(assessment_id: str, language: str,
                            route_available: bool = False) -> Any:
    """Fetch the patient scientific read — **no** cache, **no** fallback.

    Central's route is pending, so today this raises ``UnsupportedCapability``
    before any request leaves the process. When the route lands it returns the
    served document *unchanged* (including a non-object body) for
    ``views.patient_science.classify`` to judge. Nothing here decides whether a
    patient may see science, and nothing is cached: a refusal must be re-asked,
    never remembered as an answer.
    """

    client = transport()
    if isinstance(client, DemoTransport):
        raise UnsupportedCapability(
            "patient.scientific_read",
            "the standalone demonstration has no served patient read",
        )
    try:
        return client.patient_scientific_read(  # type: ignore[attr-defined]
            assessment_id, language, route_available=route_available,
        )
    except ReturnedBodyError:
        raise


def ocr_source(document_id: str, extraction_id: str, extraction_version: int) -> dict[str, Any]:
    """The identity-only ``ocr_source`` member of the OCR-confirmed create body.

    The served schema carries identities and **no feature values**, so no caller
    can substitute panel inputs: the backend re-reads and re-verifies every
    value from durable rows. Keeping the shape here (rather than inline in the
    view) is what makes "we never send values instead of identities" testable.
    """

    return {
        "document_id": c.require_uuid(document_id, "document_id"),
        "extraction_id": c.require_uuid(extraction_id, "extraction_id"),
        "extraction_version": int(extraction_version),
    }


def create_ocr_assessment(*, assignment_id: str, health_profile_id: str,
                          document_id: str, extraction_id: str,
                          extraction_version: int) -> dict[str, Any]:
    """Submit the confirmed extraction as ``input_mode="ocr_confirmed"``.

    ``panel_input`` is deliberately **not** sent: the served schema says it is
    accepted-but-ignored for this mode, and sending caller values would be the
    exact substitution the contract forbids. The OCR provenance is never
    relabelled manual — the mode is part of the body.
    """

    source = ocr_source(document_id, extraction_id, extraction_version)
    body = c.assessment_body(
        assignment_id,
        health_profile_id,
        inputs={},
        units={},
        missing_reasons={},
        input_mode="ocr_confirmed",
        ocr_source=source,
    )
    client = transport()
    self_cap = CAPABILITIES["assessments.create_ocr"]
    if not self_cap.available and self_cap.state != "BLOCKED_BY_SCOPE":
        raise UnsupportedCapability("assessments.create_ocr", self_cap.note)
    payload = client.create_assessment_with_body(  # type: ignore[attr-defined]
        key="assessments.create_ocr", body=body,
        idempotency=idempotency_key("assessment", assignment_id,
                                    json.dumps(body, sort_keys=True)),
    )
    invalidate("assessments", "history")
    st.session_state["connected_assessment_id"] = payload.get("assessment_id")
    return payload


# ------------------------------------------------------------------ writes
def patch_health_profile(*, inputs: dict[str, Any], units: dict[str, Any],
                         missing_reasons: dict[str, Any], version: int) -> dict[str, Any]:
    payload = transport().patch_health_profile(  # type: ignore[attr-defined]
        inputs=inputs, units=units, missing_reasons=missing_reasons,
        expected_version_number=version,
    )
    invalidate("health_profile", "me")
    return payload


def upload_document(*, filename: str, content: bytes, media_type: str,
                    document_kind: str, fixture_template_id: str) -> dict[str, Any]:
    payload = transport().upload_document(  # type: ignore[attr-defined]
        filename=filename, content=content, media_type=media_type,
        document_kind=document_kind, fixture_template_id=fixture_template_id,
    )
    invalidate("documents", "history")
    st.session_state["connected_selected_document"] = payload.get("document_id")
    return payload


def extract_document(document_id: str) -> dict[str, Any]:
    payload = transport().extract_document(document_id)  # type: ignore[attr-defined]
    invalidate(f"extraction:{document_id}", f"document:{document_id}", "documents")
    return payload


def confirm_document(document_id: str, *, extraction_id: str, extraction_version: int,
                     inputs: dict[str, Any], units: dict[str, Any],
                     missing_reasons: dict[str, Any]) -> dict[str, Any]:
    payload = transport().confirm_document(  # type: ignore[attr-defined]
        document_id, extraction_id=extraction_id, extraction_version=extraction_version,
        confirmed_inputs=inputs, units=units, missing_reasons=missing_reasons,
    )
    invalidate(f"extraction:{document_id}", f"document:{document_id}", "documents")
    return payload


def create_assessment(*, assignment_id: str, health_profile_id: str) -> dict[str, Any]:
    """Submit the five-field panel as the served manual assessment.

    The inputs are the *stored* profile's inputs, re-read here rather than taken
    from a widget: the panel screen edits the profile (H1b) and the submission
    pins the profile version that was accepted. A manual assessment never sends
    ``ocr_confirmed`` -- that mode is refused by scope, and the screen says so.
    """

    profile = health_profile()
    if profile.get("health_profile_id") != health_profile_id:
        invalidate("health_profile")
        profile = health_profile()
    payload = transport().create_assessment(  # type: ignore[attr-defined]
        assignment_id=assignment_id,
        health_profile_id=profile["health_profile_id"],
        inputs=profile["inputs"],
        units=profile["units"],
        missing_reasons=profile["missing_reasons"],
        input_mode="manual",
    )
    invalidate("assessments", "history")
    st.session_state["connected_assessment_id"] = payload.get("assessment_id")
    return payload


def poll_assessment(assessment_id: str, *, interval: float = 1.0,
                    max_attempts: int = 8) -> dict[str, Any]:
    """Poll the served detail route until it reports a terminal state.

    One poll per click up to ``max_attempts``, with a sleep between attempts, so
    a reviewer watches the lifecycle progress rather than a frozen spinner. The
    result is never invented: if the server still reports a non-terminal state,
    the screen says "still running".
    """

    client = transport()
    try:
        state = client.poll_assessment(assessment_id, interval=interval, max_attempts=max_attempts)
    except PollIncomplete as outcome:
        # The bounded poll ran out. The served state is returned unchanged and the
        # screen says "still running"; nothing is assumed and nothing is retried.
        state = outcome.state
    invalidate(f"assessment:{assessment_id}", "assessments", "review_queue", "history")
    return state.payload | {"_poll_status": state.status, "_poll_terminal": state.terminal}


def record_review(*, assessment_id: str, decision: str, reason_code: str, rationale: str,
                  expected_review_state: str, expected_review_version: int) -> dict[str, Any]:
    payload = transport().record_review(  # type: ignore[attr-defined]
        assessment_id, decision=decision, reason_code=reason_code, rationale=rationale,
        expected_review_state=expected_review_state,
        expected_review_version=expected_review_version,
    )
    invalidate(f"assessment:{assessment_id}", "review_queue", "assessments", "history",
               "notifications", "messages")
    return payload


def create_follow_up(*, assessment_id: str, review_id: str, note: str,
                     prescription_items: list[str]) -> dict[str, Any]:
    prescription = c.prescription(prescription_items) if prescription_items else None
    payload = transport().create_follow_up(  # type: ignore[attr-defined]
        assessment_id, review_id=review_id, note=note, prescription_json=prescription,
    )
    invalidate("messages", "notifications", "history")
    return payload


def mark_notification_read(notification_id: str, expected_version: int) -> dict[str, Any]:
    payload = transport().mark_notification_read(notification_id, expected_version)  # type: ignore[attr-defined]
    invalidate("notifications")
    return payload


# ------------------------------------------------------------------ capabilities
def capability_rows() -> list[dict[str, str]]:
    client = transport()
    rows = []
    for key in CAPABILITIES:
        state = client.capability(key)
        rows.append(
            {
                "capability": key,
                "state": state.state,
                "reason": state.reason,
                "method": state.method or "—",
                "path": state.path or "—",
            }
        )
    return rows


def describe_error(error: BaseException) -> dict[str, Any]:
    """A stable, non-enumerating description of a failed action, for the screen."""

    if isinstance(error, UnsupportedCapability):
        return {"code": "unsupported_capability", "capability": getattr(error, "capability", ""),
                "status": None, "details": None, "message": str(error)}
    if isinstance(error, SessionExpired):
        return {"code": "session_expired", "status": 401, "details": None, "message": str(error)}
    if isinstance(error, TransportError):
        return {"code": error.code, "status": error.status, "details": error.details,
                "message": str(error)}
    return {"code": "unexpected_error", "status": None, "details": None,
            "message": "the action could not be completed"}


def record_error(error: BaseException) -> dict[str, Any]:
    described = describe_error(error)
    st.session_state["_last_error"] = described
    return described


def last_error() -> dict[str, Any] | None:
    return st.session_state.get("_last_error")


def clear_error() -> None:
    st.session_state.pop("_last_error", None)


__all__ = [
    "Connection",
    "ENV_BASE_URL",
    "KNOWN_ROLES",
    "MODE_CONNECTED",
    "MODE_DEMO",
    "MODES",
    "NotConnected",
    "Refused",
    "WrongRole",
    "assessment",
    "assigned_patients",
    "assignments",
    "assessments",
    "base_url",
    "capability_rows",
    "change_password",
    "clear_error",
    "confirm_document",
    "connected",
    "connection",
    "create_assessment",
    "create_follow_up",
    "create_invitation",
    "create_visit",
    "describe_error",
    "document_bytes",
    "documents",
    "doctor_history",
    "extract_document",
    "extraction",
    "health_profile",
    "history",
    "invalidate",
    "last_error",
    "link_patient",
    "login",
    "mark_notification_read",
    "me",
    "messages",
    "mode",
    "notifications",
    "patch_health_profile",
    "poll_assessment",
    "provision_doctor",
    "read_document",
    "record_error",
    "record_review",
    "refresh_session",
    "register_patient",
    "require",
    "require_role",
    "review_queue",
    "role",
    "scientific_read",
    "session",
    "sign_out",
    "signed_in",
    "start_demo",
    "transport",
    "upload_document",
]
