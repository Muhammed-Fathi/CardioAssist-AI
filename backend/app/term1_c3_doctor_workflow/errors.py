"""Private C3 candidate errors; shared error-catalogue integration is pending."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

_ERROR_MAP: Final[dict[str, tuple[int, str]]] = {
    "malformed_request": (400, "The request is not acceptable."),
    "idempotency_key_required": (400, "Supply exactly one Idempotency-Key header."),
    "authentication_required": (401, "Provide a bearer session token."),
    "invalid_session": (401, "The session is not valid."),
    "forbidden": (403, "The authenticated account may not perform this operation."),
    "admin_clinical_content_forbidden": (
        403,
        "Administrators cannot access clinical workflow content.",
    ),
    "password_change_required": (
        403,
        "This account must change its temporary password before other operations.",
    ),
    "consent_required": (
        403,
        "Active synthetic-demo consent is required for this operation.",
    ),
    "not_found": (404, "The resource was not found."),
    "assignment_not_found": (404, "The assignment was not found."),
    "assessment_not_found": (404, "The assessment was not found."),
    "document_not_found": (404, "The document was not found."),
    "review_conflict": (409, "The assessment review state changed concurrently."),
    "review_transition_conflict": (
        409,
        "The requested review transition is not permitted.",
    ),
    "version_conflict": (409, "The notification version changed concurrently."),
    "idempotency_key_conflict": (
        409,
        "The Idempotency-Key was reused with a different request.",
    ),
    "idempotency_scope_conflict": (
        409,
        "The Idempotency-Key was already used for a different operation or target.",
    ),
    "concurrency_conflict": (409, "A conflicting workflow action already exists."),
    "extraction_version_conflict": (
        409,
        "The submitted extraction pair does not match the immutable document binding.",
    ),
    "document_integrity_mismatch": (
        409,
        "The stored document digest does not match its immutable binding.",
    ),
    "assignment_already_revoked": (409, "The assignment is no longer active."),
    "role_profile_mismatch": (409, "The account role and profile are inconsistent."),
    "validation_failed": (422, "The request failed semantic validation."),
    # D5-A01: an unsupported presentation language is a semantic validation
    # failure, not an internal error. Only the two pinned languages exist.
    "unsupported_language": (422, "The requested language is not supported."),
    # D5-A02: the pinned IBEE package refuses input it cannot verify. Surfaced as
    # a validation failure so a refusal is never a 500 and never leaks internals.
    "explanation_unavailable": (
        422,
        "A verified explanation could not be produced for this assessment.",
    ),
    # D5-A02: only the synthetic-demo educational family may reach the scientific
    # presentation boundary. Refuse anything else as a fixed validation failure.
    "non_synthetic_source_refused": (
        422,
        "The assessment source cannot be presented through this interface.",
    ),
    "internal_error": (500, "The service could not complete the request."),
}


@dataclass(eq=False)
class C3WorkflowError(Exception):
    """Static, non-enumerating error used until the shared catalogue is amended."""

    code: str

    def __post_init__(self) -> None:
        if self.code not in _ERROR_MAP:
            raise ValueError(f"Unknown C3 candidate error code: {self.code}")
        Exception.__init__(self, self.message)

    @property
    def status(self) -> int:
        return _ERROR_MAP[self.code][0]

    @property
    def message(self) -> str:
        return _ERROR_MAP[self.code][1]

    def envelope(self) -> dict[str, str]:
        return {"code": self.code, "message": self.message}


def fail(code: str) -> None:
    raise C3WorkflowError(code)
