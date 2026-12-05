"""Transport interface, typed errors, and the prepared-but-inert HTTP client.

Design rules enforced here and tested in
``tests/term1_dashboard/test_transport_contract.py``:

* one interface (:class:`Transport`) so no view ever picks a transport ad hoc;
* ``demo`` is the default and it is *read-only* for every mutating operation;
* ``http`` is never the default, refuses to construct without a base URL, and
  raises :class:`TransportError` on every failure -- it never returns fixture
  data as a fallback;
* no token is written to disk, printed, or logged; the session object keeps it
  in memory only and its ``repr``/``str`` are redacted.
"""
from __future__ import annotations

import hashlib
import json
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable, Final

from . import capabilities as caps
from . import contract as c

DEFAULT_TIMEOUT_SECONDS: Final[float] = 10.0
MAX_POLL_ATTEMPTS: Final[int] = 40


# ------------------------------------------------------------------ errors
class TransportError(RuntimeError):
    """Base class for every transport failure the UI must render explicitly."""

    def __init__(self, message: str, *, code: str = "transport_error", status: int | None = None,
                 details: Any = None) -> None:
        super().__init__(message)
        self.code = code
        self.status = status
        self.details = details


class DemoReadOnly(TransportError):
    """The demo transport refuses writes: the screens stay demonstration-only."""

    def __init__(self, operation: str) -> None:
        super().__init__(f"the demo transport does not perform {operation}", code="demo_read_only")


class Refused(TransportError):
    """The deployment refuses a served operation (403/404 with a fixed code).

    404 is used deliberately by the backend as a non-enumerating answer, so the
    UI renders the code and never guesses what the object might have been.
    """

    def __init__(self, message: str, *, code: str, status: int, details: Any = None) -> None:
        super().__init__(message, code=code, status=status, details=details)


class PreparedOnly(TransportError):
    """The HTTP transport is configured but the operation is not served yet."""

    def __init__(self, operation: str, reason: str) -> None:
        super().__init__(f"{operation} is prepared but not available: {reason}", code="prepared_only")


class UnsupportedCapability(TransportError):
    """The capability has no route at all (explicit unsupported state)."""

    def __init__(self, key: str, reason: str) -> None:
        super().__init__(f"{key} is not available: {reason}", code="unsupported_capability")
        self.capability = key


class SessionExpired(TransportError):
    """401: the caller must sign in again. Never retried automatically."""

    def __init__(self, message: str = "the session expired; sign in again") -> None:
        super().__init__(message, code="session_expired", status=401)


class InvalidRequest(TransportError):
    """422/400 with field details: rendered as validation errors, never retried."""

    def __init__(self, message: str, *, status: int, details: Any = None) -> None:
        super().__init__(message, code="invalid_request", status=status, details=details)


class Conflict(TransportError):
    """409: review version CAS or idempotency conflict."""

    def __init__(self, message: str, *, details: Any = None) -> None:
        super().__init__(message, code="conflict", status=409, details=details)


class ReturnedBodyError(TransportError):
    """A 2xx body the client could not parse. The caller decides what it means."""

    def __init__(self, message: str) -> None:
        super().__init__(message, code="malformed_json")


class PollIncomplete(TransportError):
    """The bounded poll ran out while the backend still reported a live status.

    This is not an outage and must not be reported as one: the last served state
    is returned with ``terminal=False`` so the screen can say "still running".
    """

    def __init__(self, state: "AssessmentState", attempts: int) -> None:
        super().__init__(
            f"assessment {state.assessment_id} is still {state.status} after {attempts} polls",
            code="poll_incomplete",
        )
        self.state = state
        self.attempts = attempts


class UpstreamUnavailable(TransportError):
    """5xx / timeout / connection failure: rendered as unavailable, never faked."""

    def __init__(self, message: str, *, status: int | None = None) -> None:
        super().__init__(message, code="upstream_unavailable", status=status)


# ------------------------------------------------------------------ session
@dataclass
class AuthSession:
    """An in-memory session. The token never reaches disk, a URL or a log line."""

    user_id: str
    role: str
    token: str = field(repr=False)
    expires_at: str = ""
    profile_id: str | None = None
    password_change_required: bool = False
    session_id: str | None = None

    def __str__(self) -> str:  # pragma: no cover - trivial
        return f"AuthSession(role={self.role}, user_id={self.user_id}, token=<redacted>)"

    def public(self) -> dict[str, Any]:
        return {
            "user_id": self.user_id,
            "role": self.role,
            "profile_id": self.profile_id,
            "expires_at": self.expires_at,
            "password_change_required": self.password_change_required,
            "session_id": self.session_id,
        }


@dataclass
class AssessmentState:
    """A read-only assessment projection (whatever role produced it)."""

    assessment_id: str
    status: str
    review_state: str | None = None
    review_version: int | None = None
    reason_code: str | None = None
    payload: dict[str, Any] = field(default_factory=dict)

    @property
    def terminal(self) -> bool:
        return self.status in c.TERMINAL_STATUSES


@dataclass
class CapabilityState:
    """The explicit answer to "can this screen do that?"."""

    key: str
    state: str
    reason: str = ""
    method: str | None = None
    path: str | None = None

    @property
    def available(self) -> bool:
        return self.state == caps.SERVED


# ------------------------------------------------------------ idempotency
def idempotency_key(operation: str, *parts: object, nonce: str = "") -> str:
    """A deterministic, content-derived Idempotency-Key.

    Deterministic on purpose: retrying *the same* logical action reuses the same
    key (so the server can replay instead of duplicating), while adding a nonce
    produces a new one for a genuinely new action.
    """
    material = json.dumps([operation, *[str(part) for part in parts], nonce], sort_keys=True)
    return hashlib.sha256(material.encode("utf-8")).hexdigest()[:64]


# ---------------------------------------------------------------- interface
class Transport:
    """The complete client surface. Every method names its capability key."""

    kind: Final[str] = "abstract"

    # -- capability reporting ------------------------------------------------
    def capability(self, key: str) -> CapabilityState:  # pragma: no cover - overridden
        raise NotImplementedError

    def capabilities(self) -> list[dict[str, str]]:
        return caps.describe_capabilities()

    # -- auth ---------------------------------------------------------------
    def login(self, email: str, password: str) -> AuthSession:  # pragma: no cover
        raise NotImplementedError

    def me(self) -> dict[str, Any]:  # pragma: no cover
        raise NotImplementedError

    def logout(self) -> None:  # pragma: no cover
        raise NotImplementedError

    def refresh(self) -> AuthSession:  # pragma: no cover
        raise NotImplementedError

    # -- enrolment / assignments -------------------------------------------
    def register_patient(self, **kwargs: Any) -> dict[str, Any]:  # pragma: no cover
        raise NotImplementedError

    def link_patient(self, access_code: str, identifier: str) -> dict[str, Any]:  # pragma: no cover
        raise NotImplementedError

    def provision_doctor(self, email: str, display_name: str) -> dict[str, Any]:  # pragma: no cover
        raise NotImplementedError

    def create_visit(self, **kwargs: Any) -> dict[str, Any]:  # pragma: no cover
        raise NotImplementedError

    def create_invitation(self, visit_id: str) -> dict[str, Any]:  # pragma: no cover
        raise NotImplementedError

    def my_assignments(self) -> dict[str, Any]:  # pragma: no cover
        raise NotImplementedError

    def assigned_patients(self) -> dict[str, Any]:  # pragma: no cover
        raise NotImplementedError

    # -- health profile -----------------------------------------------------
    def health_profile(self) -> dict[str, Any]:  # pragma: no cover
        raise NotImplementedError

    def patch_health_profile(self, **kwargs: Any) -> dict[str, Any]:  # pragma: no cover
        raise NotImplementedError

    # -- documents ----------------------------------------------------------
    def upload_document(self, **kwargs: Any) -> dict[str, Any]:  # pragma: no cover
        raise NotImplementedError

    def list_documents(self, limit: int = c.PAGE_LIMIT_DEFAULT, cursor: str | None = None) -> dict[str, Any]:  # pragma: no cover
        raise NotImplementedError

    def read_document(self, document_id: str) -> dict[str, Any]:  # pragma: no cover
        raise NotImplementedError

    def document_content(self, document_id: str) -> tuple[bytes, str]:  # pragma: no cover
        raise NotImplementedError

    def extract_document(self, document_id: str) -> dict[str, Any]:  # pragma: no cover
        raise NotImplementedError

    def read_extraction(self, document_id: str) -> dict[str, Any]:  # pragma: no cover
        raise NotImplementedError

    def confirm_document(self, document_id: str, **kwargs: Any) -> dict[str, Any]:  # pragma: no cover
        raise NotImplementedError

    def acknowledge_document(self, **kwargs: Any) -> dict[str, Any]:  # pragma: no cover
        raise NotImplementedError

    # -- assessments --------------------------------------------------------
    def create_assessment(self, **kwargs: Any) -> dict[str, Any]:  # pragma: no cover
        raise NotImplementedError

    def create_assessment_with_body(self, **kwargs: Any) -> dict[str, Any]:  # pragma: no cover
        raise NotImplementedError

    def list_assessments(self, limit: int = c.PAGE_LIMIT_DEFAULT, cursor: str | None = None) -> dict[str, Any]:  # pragma: no cover
        raise NotImplementedError

    def read_assessment(self, assessment_id: str) -> AssessmentState:  # pragma: no cover
        raise NotImplementedError

    def poll_assessment(
        self,
        assessment_id: str,
        *,
        sleep: Callable[[float], None] = time.sleep,
        interval: float = 1.0,
        max_attempts: int = MAX_POLL_ATTEMPTS,
    ) -> AssessmentState:  # pragma: no cover
        raise NotImplementedError

    def review_queue(self, assignment_id: str, limit: int = c.PAGE_LIMIT_DEFAULT,
                     cursor: str | None = None) -> dict[str, Any]:  # pragma: no cover
        raise NotImplementedError

    def scientific_read(self, assessment_id: str, language: str) -> dict[str, Any]:  # pragma: no cover
        raise NotImplementedError

    def patient_scientific_read(self, assessment_id: str, language: str,
                                route_available: bool = False) -> Any:  # pragma: no cover
        raise NotImplementedError

    # -- doctor workflow ----------------------------------------------------
    def record_review(self, assessment_id: str, **kwargs: Any) -> dict[str, Any]:  # pragma: no cover
        raise NotImplementedError

    def create_follow_up(self, assessment_id: str, **kwargs: Any) -> dict[str, Any]:  # pragma: no cover
        raise NotImplementedError

    # -- notifications / messages / history --------------------------------
    def list_notifications(self, limit: int = c.PAGE_LIMIT_DEFAULT, cursor: str | None = None) -> dict[str, Any]:  # pragma: no cover
        raise NotImplementedError

    def mark_notification_read(self, notification_id: str, expected_version: int) -> dict[str, Any]:  # pragma: no cover
        raise NotImplementedError

    def list_messages(self, limit: int = c.PAGE_LIMIT_DEFAULT, cursor: str | None = None) -> dict[str, Any]:  # pragma: no cover
        raise NotImplementedError

    def patient_history(self, limit: int = c.PAGE_LIMIT_DEFAULT, cursor: str | None = None) -> dict[str, Any]:  # pragma: no cover
        raise NotImplementedError

    def doctor_history(self, assignment_id: str, limit: int = c.PAGE_LIMIT_DEFAULT, cursor: str | None = None) -> dict[str, Any]:  # pragma: no cover
        raise NotImplementedError

    # -- explicitly pending D5-C -------------------------------------------
    def patient_b_display(self, language: str) -> dict[str, Any]:
        capability = self.capability("patient_b.display")
        raise UnsupportedCapability("patient_b.display", capability.reason)


# --------------------------------------------------------- http transport
class HttpTransport(Transport):
    """Prepared HTTP client over the D5-B contract. Inert by default.

    * constructing it without a base URL raises :class:`PreparedOnly`, so the
      app can never accidentally start in "real backend" mode;
    * ``self.enabled`` must be set explicitly (the app only does that after a
      Central approval) before any request is attempted;
    * only operations that are ``SERVED`` in :mod:`capabilities` can be called;
      everything else raises :class:`UnsupportedCapability` or
      :class:`PreparedOnly` with the exact D5-C reason.
    """

    kind: Final[str] = "http"

    def __init__(
        self,
        base_url: str | None,
        *,
        enabled: bool = False,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        opener: Callable[[urllib.request.Request, float], Any] | None = None,
        session: AuthSession | None = None,
    ) -> None:
        if not base_url:
            raise PreparedOnly(
                "http transport",
                "no base URL is configured; real-backend mode is not the default before Central approval",
            )
        parsed = urllib.parse.urlparse(base_url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise PreparedOnly("http transport", f"base URL {base_url!r} is not an absolute http(s) URL")
        self.base_url = base_url.rstrip("/")
        self.enabled = enabled
        self.timeout = timeout
        self.session = session
        self._opener = opener or self._default_opener
        self.calls: list[dict[str, Any]] = []

    # -- plumbing -----------------------------------------------------------
    @staticmethod
    def _default_opener(request: urllib.request.Request, timeout: float) -> Any:
        return urllib.request.urlopen(request, timeout=timeout)  # noqa: S310 - configured absolute URL

    def capability(self, key: str) -> CapabilityState:
        cap = caps.CAPABILITIES[key]
        if not self.enabled:
            return CapabilityState(key, "PREPARED", "the HTTP transport is not enabled in this build", cap.method, cap.path)
        return CapabilityState(key, cap.state, cap.note, cap.method, cap.path)

    def _require(self, key: str, *, skip_pending: bool = False) -> caps.Capability:
        cap = caps.CAPABILITIES[key]
        if not self.enabled:
            raise PreparedOnly(key, "the HTTP transport is not enabled in this build")
        if cap.state in (caps.PENDING_D5C, caps.PENDING_D5_D) and not skip_pending:
            # Both mean "send nothing yet". They differ only in owner: D5-C is
            # the older pin's gap, D5-D is Central-authorized-but-not-yet-served.
            raise UnsupportedCapability(key, cap.d5c_dependency or cap.note)
        if cap.method is None or cap.path is None:  # pragma: no cover - inventory guard
            raise UnsupportedCapability(key, "no route is served for this capability")
        return cap

    def attach(self, session: AuthSession | None) -> None:
        self.session = session

    def _url(self, path: str, query: dict[str, str] | None = None) -> str:
        url = f"{self.base_url}{path}"
        if query:
            url = f"{url}?{urllib.parse.urlencode(query)}"
        return url

    def _call(
        self,
        key: str,
        method: str,
        path: str,
        *,
        body: dict[str, Any] | None = None,
        query: dict[str, str] | None = None,
        idempotency: str | None = None,
        binary: bool = False,
        expected: tuple[int, ...] = (200, 201),
        body_tolerant: bool = False,
        skip_pending: bool = False,
    ) -> Any:
        """One HTTP call, mapped onto typed failures.

        ``body_tolerant=True`` returns the decoded body whatever its JSON type
        (a list, a string, ``null``) and reports an unparseable body as a
        ``ReturnedBodyError`` instead of an outage. The patient scientific read
        needs this: "the document is not an object" is a *refusal the screen
        must explain*, not a transport failure, so the consumer — not the
        transport — decides.
        """

        cap = self._require(key, skip_pending=skip_pending)
        headers = {"Accept": "application/json", "X-Contract-Version": c.CONTRACT_VERSION}
        data: bytes | None = None
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if idempotency:
            headers["Idempotency-Key"] = idempotency[:c.IDEMPOTENCY_KEY_MAX]
        if self.session is not None:
            headers["Authorization"] = f"Bearer {self.session.token}"
        request = urllib.request.Request(
            self._url(path, query), data=data, headers=headers, method=method.upper()
        )
        self.calls.append({"capability": key, "method": cap.method, "path": path})
        started = time.monotonic()
        try:
            with self._opener(request, self.timeout) as response:  # type: ignore[union-attr]
                status = getattr(response, "status", 200)
                raw = response.read()
                content_type = ""
                if hasattr(response, "headers") and response.headers is not None:
                    content_type = response.headers.get("Content-Type", "")
        except urllib.error.HTTPError as exc:  # pragma: no cover - exercised via the mock server
            raise self._error_from(exc.code, exc.read()) from None
        except (urllib.error.URLError, socket.timeout, TimeoutError) as exc:
            raise UpstreamUnavailable(f"{key} could not reach the backend: {exc}") from None
        finally:
            self.calls[-1]["elapsed_ms"] = round((time.monotonic() - started) * 1000, 1)
        if status not in expected:  # pragma: no cover - defensive
            raise UpstreamUnavailable(f"{key} returned an unexpected status {status}", status=status)
        if binary:
            return raw, content_type
        if not raw:
            return {} if not body_tolerant else None
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            if body_tolerant:
                raise ReturnedBodyError(f"{key} returned a body that is not JSON") from exc
            raise UpstreamUnavailable(f"{key} returned a non-JSON body") from exc

    @staticmethod
    def _error_from(status: int, raw: bytes) -> TransportError:
        """Map a server error envelope to a typed error. Non-enumerating messages."""
        code = "http_error"
        message = "the request was refused"
        details = None
        try:
            envelope = json.loads(raw.decode("utf-8"))
            error = envelope.get("error") or {}
            code = str(error.get("code") or code)
            message = str(error.get("message") or message)
            details = error.get("details")
        except (UnicodeDecodeError, json.JSONDecodeError, AttributeError):
            pass
        if status == 401:
            return SessionExpired(f"the session expired ({code}); sign in again")
        if status in (400, 422):
            return InvalidRequest(message, status=status, details=details)
        if status == 409:
            return Conflict(message, details=details)
        if status in (403, 404):
            # 404 is used deliberately by the backend as a non-enumerating answer.
            return Refused(message, code=code, status=status, details=details)
        if status == 413:
            return InvalidRequest("the document is larger than the 5 MiB limit", status=status, details=details)
        if status == 415:
            return InvalidRequest("the document media type is not accepted", status=status, details=details)
        if status == 429:
            return TransportError("too many attempts; wait and try again", code=code, status=status)
        return UpstreamUnavailable(f"the backend is unavailable ({code})", status=status)

    # -- auth ---------------------------------------------------------------
    def login(self, email: str, password: str) -> AuthSession:
        body = c.login_body(email, password)
        payload = self._call("auth.login", "post", "/v1/auth/login", body=body)
        session = AuthSession(
            user_id=str(payload.get("user_id") or ""),
            role=str(payload.get("role") or ""),
            token=str(payload.get("session_token") or ""),
            expires_at=str(payload.get("expires_at") or ""),
            profile_id=payload.get("profile_id"),
            password_change_required=bool(payload.get("password_change_required")),
            session_id=payload.get("session_id"),
        )
        self.session = session
        return session

    def me(self) -> dict[str, Any]:
        return self._call("auth.me", "get", "/v1/auth/me")

    def logout(self) -> None:
        try:
            self._call("auth.logout", "post", "/v1/auth/logout", body={"contract_version": c.CONTRACT_VERSION})
        finally:
            # The token is dropped even if the revoke call failed: keeping it
            # would let the UI retry with a credential the user asked to discard.
            self.session = None

    def change_password(self, *, current_password: str, new_password: str) -> dict[str, Any]:
        body = c.password_body(current_password, new_password)
        return self._call("auth.password", "post", "/v1/me/password", body=body)

    def refresh(self) -> AuthSession:
        payload = self._call("auth.refresh", "post", "/v1/auth/refresh",
                             body={"contract_version": c.CONTRACT_VERSION})
        self.session = AuthSession(
            user_id=str(payload.get("user_id") or ""),
            role=str(payload.get("role") or ""),
            token=str(payload.get("session_token") or ""),
            expires_at=str(payload.get("expires_at") or ""),
            profile_id=payload.get("profile_id"),
        )
        return self.session

    # -- enrolment ----------------------------------------------------------
    def register_patient(self, *, access_code: str, identifier: str, email: str, password: str,
                         consent_ack: bool) -> dict[str, Any]:
        body = c.register_body(access_code, identifier, email, password, consent_ack)
        payload = self._call("patients.register", "post", "/v1/patients/register", body=body,
                             idempotency=idempotency_key("register", access_code, identifier, email))
        if payload.get("session_token"):
            self.session = AuthSession(
                user_id=str(payload.get("user_id") or ""),
                role="patient",
                token=str(payload["session_token"]),
                expires_at=str(payload.get("expires_at") or ""),
            )
        return payload

    def link_patient(self, access_code: str, identifier: str) -> dict[str, Any]:
        body = c.link_body(access_code, identifier)
        return self._call("patients.link", "post", "/v1/patients/link", body=body,
                          idempotency=idempotency_key("link", access_code, identifier))

    def provision_doctor(self, email: str, display_name: str) -> dict[str, Any]:
        body = c.doctor_provision_body(email, display_name)
        return self._call("doctor.provisioning", "post", "/v1/admin/doctors", body=body,
                          idempotency=idempotency_key("provision", email))

    def create_visit(self, *, visit_ref: str, subject_identifier: str, asserted_visit_at: str,
                     attestation_code: str) -> dict[str, Any]:
        body = c.visit_body(visit_ref, subject_identifier, asserted_visit_at, attestation_code)
        return self._call("visits.create", "post", "/v1/doctor/verified-visits", body=body,
                          idempotency=idempotency_key("visit", visit_ref))

    def create_invitation(self, visit_id: str) -> dict[str, Any]:
        path = f"/v1/doctor/verified-visits/{c.require_uuid(visit_id, 'visit_id')}/invitations"
        return self._call("visits.invitations", "post", path, body={"contract_version": c.CONTRACT_VERSION},
                          idempotency=idempotency_key("invitation", visit_id))

    def my_assignments(self) -> dict[str, Any]:
        return self._call("assignments.mine", "get", "/v1/me/assignments")

    def assigned_patients(self) -> dict[str, Any]:
        return self._call("assignments.doctor_patients", "get", "/v1/doctor/patients")

    # -- health profile -----------------------------------------------------
    def health_profile(self) -> dict[str, Any]:
        return self._call("health_profile.read", "get", "/v1/me/health-profile")

    def patch_health_profile(self, *, inputs: dict[str, Any], units: dict[str, Any],
                             missing_reasons: dict[str, Any],
                             expected_version_number: int | None = None) -> dict[str, Any]:
        body = c.profile_patch_body(inputs, units, missing_reasons, expected_version_number)
        return self._call("health_profile.patch", "patch", "/v1/me/health-profile", body=body,
                          idempotency=idempotency_key("profile", expected_version_number, json.dumps(inputs, sort_keys=True)))

    # -- documents ----------------------------------------------------------
    def upload_document(self, *, filename: str, content: bytes, media_type: str,
                        document_kind: str = "RESTING_CARDIAC_DEMO_REPORT",
                        fixture_template_id: str = "CAI-DEMO-RESTING-CARDIAC-REPORT-V1") -> dict[str, Any]:
        declared = c.validate_upload(filename, media_type, len(content))
        fields = c.upload_fields(c.CONTRACT_VERSION, document_kind, fixture_template_id)
        boundary = "----cardioassist-dashboard-boundary"
        parts: list[bytes] = []
        for name, value in fields.items():
            parts.append(
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n".encode()
            )
        parts.append(
            (
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{filename}\"\r\n"
                f"Content-Type: {declared}\r\n\r\n"
            ).encode()
            + content
            + b"\r\n"
        )
        parts.append(f"--{boundary}--\r\n".encode())
        self._require("documents.upload")
        if self.session is None:
            raise SessionExpired()
        request = urllib.request.Request(
            self._url("/v1/me/documents"),
            data=b"".join(parts),
            headers={
                "Content-Type": f"multipart/form-data; boundary={boundary}",
                "Authorization": f"Bearer {self.session.token}",
                "Idempotency-Key": idempotency_key("upload", filename, len(content), hashlib.sha256(content).hexdigest()),
            },
            method="POST",
        )
        try:
            with self._opener(request, self.timeout) as response:  # type: ignore[union-attr]
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:  # pragma: no cover - via mock server
            raise self._error_from(exc.code, exc.read()) from None
        except (urllib.error.URLError, socket.timeout, TimeoutError) as exc:
            raise UpstreamUnavailable(f"documents.upload could not reach the backend: {exc}") from None

    def list_documents(self, limit: int = c.PAGE_LIMIT_DEFAULT, cursor: str | None = None) -> dict[str, Any]:
        limit, cursor = c.require_page(limit, cursor)
        query = {"limit": str(limit)}
        if cursor:
            query["cursor"] = cursor
        return self._call("documents.list", "get", "/v1/me/documents", query=query)

    def read_document(self, document_id: str) -> dict[str, Any]:
        path = f"/v1/me/documents/{c.require_uuid(document_id, 'document_id')}"
        return self._call("documents.read", "get", path)

    def document_content(self, document_id: str) -> tuple[bytes, str]:
        path = f"/v1/me/documents/{c.require_uuid(document_id, 'document_id')}/content"
        return self._call("documents.content", "get", path, binary=True)

    def extract_document(self, document_id: str) -> dict[str, Any]:
        # DOC5 takes an empty JSON object (``_expect_empty_json``), not a missing
        # body, and is idempotent per document.
        path = f"/v1/me/documents/{c.require_uuid(document_id, 'document_id')}/extract"
        return self._call("documents.extract", "post", path,
                          body={"contract_version": c.CONTRACT_VERSION},
                          idempotency=idempotency_key("extract", document_id))

    def read_extraction(self, document_id: str) -> dict[str, Any]:
        path = f"/v1/me/documents/{c.require_uuid(document_id, 'document_id')}/extraction"
        return self._call("documents.extraction", "get", path)

    def confirm_document(self, document_id: str, *, extraction_id: str, extraction_version: int,
                         confirmed_inputs: dict[str, Any], units: dict[str, Any],
                         missing_reasons: dict[str, Any]) -> dict[str, Any]:
        body = c.confirm_body(extraction_id, extraction_version, confirmed_inputs, units, missing_reasons)
        path = f"/v1/me/documents/{c.require_uuid(document_id, 'document_id')}/confirm"
        return self._call("documents.confirm", "post", path, body=body,
                          idempotency=idempotency_key("confirm", document_id, extraction_id,
                                                      extraction_version))

    def acknowledge_document(self, *, assignment_id: str, assessment_id: str, document_id: str,
                             binding_id: str, extraction_id: str | None = None,
                             extraction_version: int | None = None) -> dict[str, Any]:
        body = c.acknowledge_body(binding_id, extraction_id, extraction_version)
        path = (
            f"/v1/doctor/assignments/{c.require_uuid(assignment_id, 'assignment_id')}"
            f"/assessments/{c.require_uuid(assessment_id, 'assessment_id')}"
            f"/documents/{c.require_uuid(document_id, 'document_id')}/acknowledge"
        )
        return self._call("documents.acknowledge", "post", path, body=body,
                          idempotency=idempotency_key("acknowledge", binding_id, extraction_id or ""))

    # -- assessments --------------------------------------------------------
    def create_assessment(self, *, assignment_id: str, health_profile_id: str, inputs: dict[str, Any],
                          units: dict[str, Any], missing_reasons: dict[str, Any],
                          input_mode: str = "manual",
                          attached_document_ids: list[str] | None = None) -> dict[str, Any]:
        key = "assessments.create_manual" if input_mode == "manual" else "assessments.create_ocr"
        self._require(key)
        body = c.assessment_body(assignment_id, health_profile_id, inputs, units, missing_reasons,
                                 input_mode=input_mode, attached_document_ids=attached_document_ids)
        return self._call(key, "post", "/v1/assessments", body=body,
                          idempotency=idempotency_key("assessment", assignment_id, json.dumps(body, sort_keys=True)))

    def create_assessment_with_body(self, *, key: str, body: dict[str, Any],
                                    idempotency: str | None = None) -> dict[str, Any]:
        """POST /v1/assessments with a body the caller already shaped.

        Used by the OCR-confirmed path, whose body is a strict XOR the generic
        ``create_assessment`` signature cannot express (it must carry
        ``ocr_source`` and no ``panel_input``).
        """

        return self._call(key, "post", "/v1/assessments", body=body, idempotency=idempotency)

    def review_queue(self, assignment_id: str, limit: int = c.PAGE_LIMIT_DEFAULT,
                     cursor: str | None = None) -> dict[str, Any]:
        """D2 — the assigned doctor's reviewable assessments for one assignment."""
        path = f"/v1/doctor/assignments/{c.require_uuid(assignment_id, 'assignment_id')}/assessments"
        return self._paged("doctor.review_queue", path, limit, cursor)

    def list_assessments(self, limit: int = c.PAGE_LIMIT_DEFAULT, cursor: str | None = None) -> dict[str, Any]:
        limit, cursor = c.require_page(limit, cursor)
        query = {"limit": str(limit)}
        if cursor:
            query["cursor"] = cursor
        return self._call("assessments.list", "get", "/v1/me/assessments", query=query)

    def read_assessment(self, assessment_id: str) -> AssessmentState:
        path = f"/v1/assessments/{c.require_uuid(assessment_id, 'assessment_id')}"
        payload = self._call("assessments.read", "get", path)
        return AssessmentState(
            assessment_id=str(payload.get("assessment_id") or assessment_id),
            status=str(payload.get("status") or ""),
            review_state=payload.get("review_state"),
            review_version=payload.get("review_version"),
            reason_code=payload.get("reason_code"),
            payload=payload,
        )

    def poll_assessment(self, assessment_id: str, *, sleep: Callable[[float], None] = time.sleep,
                        interval: float = 1.0, max_attempts: int = MAX_POLL_ATTEMPTS) -> AssessmentState:
        """Poll until a terminal lifecycle state. Never invents a terminal state."""
        state = self.read_assessment(assessment_id)
        attempts = 1
        while state.status == "INFERENCE_RUNNING" and attempts < max_attempts:
            sleep(interval)
            state = self.read_assessment(assessment_id)
            attempts += 1
        if not state.terminal:
            raise PollIncomplete(state, attempts)
        return state

    def scientific_read(self, assessment_id: str, language: str) -> dict[str, Any]:
        path = f"/v1/doctor/assessments/{c.require_uuid(assessment_id, 'assessment_id')}/scientific-read"
        return self._call("doctor.scientific_read", "get", path, query=c.science_read_query(language))

    def patient_scientific_read(self, assessment_id: str, language: str,
                                route_available: bool = False) -> Any:
        """``GET /v1/me/assessments/{id}/scientific-read`` — PENDING, not served.

        Central authorized this route for implementation preparation; the pinned
        D5-D inventory does not yet contain it, so the capability is
        ``PENDING_D5_D`` and ``_require`` raises ``PreparedOnly`` before any
        request is made. When the route lands, remove the capability's pending
        state and this method answers with the served document unchanged —
        including a non-dict body, which the consumer then refuses explicitly
        rather than the transport coercing it.
        """

        path = f"/v1/me/assessments/{c.require_uuid(assessment_id, 'assessment_id')}/scientific-read"
        if route_available:
            # An isolated harness (or a deployment whose backend has landed the
            # route) declares the endpoint present. This is not an authorization:
            # the served document still decides, and everything unrecognized is
            # rendered as a refusal.
            return self._call("patient.scientific_read", "get", path,
                              query=c.science_read_query(language), body_tolerant=True,
                              skip_pending=True)
        # The default build: no route in the pinned inventory, so nothing is sent.
        return self._call("patient.scientific_read", "get", path,
                          query=c.science_read_query(language), body_tolerant=True)

    # -- doctor workflow ----------------------------------------------------
    def record_review(self, assessment_id: str, *, decision: str, reason_code: str, rationale: str,
                      expected_review_state: str, expected_review_version: int) -> dict[str, Any]:
        self._require("doctor.review")
        body = c.review_body(decision, reason_code, rationale,
                             expected_review_state=expected_review_state,
                             expected_review_version=expected_review_version)
        path = f"/v1/assessments/{c.require_uuid(assessment_id, 'assessment_id')}/reviews"
        return self._call("doctor.review", "post", path, body=body,
                          idempotency=idempotency_key("review", assessment_id, expected_review_version, decision))

    def create_follow_up(self, assessment_id: str, *, review_id: str, note: str,
                         prescription_json: dict[str, Any] | None) -> dict[str, Any]:
        self._require("doctor.follow_up")
        body = c.follow_up_body(review_id, note, prescription_json)
        path = f"/v1/assessments/{c.require_uuid(assessment_id, 'assessment_id')}/follow-up"
        return self._call("doctor.follow_up", "post", path, body=body,
                          idempotency=idempotency_key("follow_up", review_id, note[:64]))

    # -- notifications / messages / history --------------------------------
    def _paged(self, key: str, path: str, limit: int, cursor: str | None) -> dict[str, Any]:
        limit, cursor = c.require_page(limit, cursor)
        query = {"limit": str(limit)}
        if cursor:
            query["cursor"] = cursor
        return self._call(key, "get", path, query=query)

    def list_notifications(self, limit: int = c.PAGE_LIMIT_DEFAULT, cursor: str | None = None) -> dict[str, Any]:
        return self._paged("notifications.list", "/v1/me/notifications", limit, cursor)

    def mark_notification_read(self, notification_id: str, expected_version: int) -> dict[str, Any]:
        body = c.mark_read_body(expected_version)
        path = f"/v1/me/notifications/{c.require_uuid(notification_id, 'notification_id')}/read"
        return self._call("notifications.read", "post", path, body=body,
                          idempotency=idempotency_key("read", notification_id, expected_version))

    def list_messages(self, limit: int = c.PAGE_LIMIT_DEFAULT, cursor: str | None = None) -> dict[str, Any]:
        return self._paged("messages.list", "/v1/me/messages", limit, cursor)

    def patient_history(self, limit: int = c.PAGE_LIMIT_DEFAULT, cursor: str | None = None) -> dict[str, Any]:
        return self._paged("history.patient", "/v1/me/history", limit, cursor)

    def doctor_history(self, assignment_id: str, limit: int = c.PAGE_LIMIT_DEFAULT,
                       cursor: str | None = None) -> dict[str, Any]:
        path = f"/v1/doctor/assignments/{c.require_uuid(assignment_id, 'assignment_id')}/history"
        return self._paged("history.doctor", path, limit, cursor)


# ---------------------------------------------------------------- factory
def build_transport(kind: str = "demo", *, base_url: str | None = None, enable_http: bool = False,
                    timeout: float = DEFAULT_TIMEOUT_SECONDS) -> Transport:
    """Build a transport. ``demo`` is the default and the only one that just works.

    ``kind="http"`` requires an explicit base URL **and** ``enable_http=True``;
    anything else keeps the client on the pinned fixtures. There is no
    automatic upgrade and no fallback in either direction.
    """
    if kind == "demo":
        from .demo import DemoTransport  # local import: demo depends on the fixture package

        return DemoTransport()
    if kind == "http":
        if not enable_http:
            raise PreparedOnly("http transport", "real-backend mode requires explicit enablement")
        return HttpTransport(base_url, enabled=True, timeout=timeout)
    raise ValueError(f"unknown transport kind: {kind!r}")


__all__ = [
    "AssessmentState",
    "AuthSession",
    "CapabilityState",
    "Conflict",
    "DEFAULT_TIMEOUT_SECONDS",
    "DemoReadOnly",
    "DemoTransport",
    "HttpTransport",
    "InvalidRequest",
    "MAX_POLL_ATTEMPTS",
    "PreparedOnly",
    "Refused",
    "SessionExpired",
    "Transport",
    "TransportError",
    "UnsupportedCapability",
    "UpstreamUnavailable",
    "build_transport",
    "idempotency_key",
]
