"""Request/response shapes of the served D5-B operations, and their errors.

Every constructor and validator here is transcribed from the D5-B contract
(``backend/app/term1/openapi.py`` + ``term1_c3_doctor_workflow/validation.py``
at ``c29fb30a…``). The client builds exactly these bodies and refuses to send
anything else, so a drift in the backend contract shows up as a failed request
shape test rather than as a confusing 422 in the browser.

This module contains **no** explanation logic and no scientific arithmetic.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Final

CONTRACT_VERSION: Final[str] = "v1"

PANEL_ID: Final[str] = "da_a2_resting_v1"
PANEL_VERSION: Final[str] = "1.0.0"
PANEL_FEATURES: Final[tuple[str, ...]] = ("age", "sex", "cp", "trestbps", "restecg")

SUPPORTED_LANGUAGES: Final[tuple[str, ...]] = ("en", "ar-EG")

REVIEW_DECISIONS: Final[tuple[str, ...]] = ("ACCEPTED", "REJECTED", "REASSESSMENT_REQUESTED")
#: Verbatim from ``term1_c3_doctor_workflow/constants.py::REASON_CODES_BY_DECISION``
#: at the D5-C pin ``da7c5ea4``. UI-R1 shipped invented ``DEMO_*`` tokens here;
#: the server rejects those with ``422 validation_failed``, so they are replaced
#: by the served vocabulary and cross-checked against the backend source by
#: ``tests/term1_dashboard/test_connected_contract.py``.
REASON_CODES_BY_DECISION: Final[dict[str, tuple[str, ...]]] = {
    "ACCEPTED": ("REVIEW_COMPLETE",),
    "REJECTED": ("OUT_OF_SCOPE", "UNSUPPORTED_INPUT", "DUPLICATE_OR_SUPERSEDED"),
    "REASSESSMENT_REQUESTED": (
        "INPUT_CLARIFICATION_REQUESTED",
        "DOCUMENT_CLARIFICATION_REQUESTED",
        "UPDATED_INFORMATION_REQUESTED",
    ),
}

EDUCATIONAL_DEMO_ITEMS: Final[tuple[str, ...]] = (
    "REVIEW_FABRICATED_REPORT",
    "PRACTICE_INPUT_COMPLETENESS",
    "DISCUSS_DEMO_LIMITATIONS",
    "PREPARE_DEMO_FOLLOW_UP_QUESTIONS",
)

UPLOAD_MEDIA_TYPES: Final[tuple[str, ...]] = ("application/pdf", "image/png", "image/jpeg")
UPLOAD_MAX_BYTES: Final[int] = 5 * 1024 * 1024
UPLOAD_EXTENSIONS: Final[dict[str, str]] = {
    "pdf": "application/pdf",
    "png": "image/png",
    "jpeg": "image/jpeg",
    "jpg": "image/jpeg",
}
DOCUMENT_KINDS: Final[tuple[str, ...]] = ("RESTING_CARDIAC_DEMO_REPORT", "UNRELATED_LAB_DEMO_REPORT")
FIXTURE_TEMPLATES: Final[tuple[str, ...]] = ("CAI-DEMO-RESTING-CARDIAC-REPORT-V1", "CAI-DEMO-UNRELATED-LABS-V1")

PAGE_LIMIT_DEFAULT: Final[int] = 20
PAGE_LIMIT_MAX: Final[int] = 100
CURSOR_MAX_LENGTH: Final[int] = 96

RATIONALE_MAX: Final[int] = 500
NOTE_MAX: Final[int] = 2000
PRESCRIPTION_MAX_BYTES: Final[int] = 2048
IDEMPOTENCY_KEY_MAX: Final[int] = 128

#: Assessment lifecycle states. ``INFERENCE_UNAVAILABLE`` and friends are
#: terminal for polling; only ``INFERENCE_RUNNING`` keeps a poll alive.
ASSESSMENT_STATUSES: Final[tuple[str, ...]] = (
    "DRAFT",
    "INPUT_VALIDATED",
    "INFERENCE_RUNNING",
    "INFERENCE_SUCCEEDED",
    "PENDING_REVIEW",
    "INFERENCE_ABSTAINED",
    "INFERENCE_UNAVAILABLE",
    "INFERENCE_ERROR",
)
TERMINAL_STATUSES: Final[tuple[str, ...]] = (
    "INFERENCE_SUCCEEDED",
    "PENDING_REVIEW",
    "INFERENCE_ABSTAINED",
    "INFERENCE_UNAVAILABLE",
    "INFERENCE_ERROR",
)
REVIEW_STATES: Final[tuple[str, ...]] = ("NOT_REVIEWED", "IN_REVIEW", "CHANGED", "ACCEPTED")

#: The server keeps a second review vocabulary (``NOT_REVIEWED|ACCEPTED|REJECTED|
#: REASSESSMENT_REQUESTED``). It diverges from the API's ``review_state`` enum; the
#: client keeps both named and does not unify them.
SERVER_REVIEW_DECISIONS: Final[tuple[str, ...]] = ("NOT_REVIEWED", "ACCEPTED", "REJECTED", "REASSESSMENT_REQUESTED")


class RequestShapeError(ValueError):
    """A request body would not match the served contract."""


def require_contract_version(value: Any = CONTRACT_VERSION) -> str:
    if value != CONTRACT_VERSION:
        raise RequestShapeError(f"contract_version must be {CONTRACT_VERSION!r}")
    return CONTRACT_VERSION


def require_uuid(value: Any, field_name: str) -> str:
    text = str(value or "")
    if len(text) != 36 or text.count("-") != 4:
        raise RequestShapeError(f"{field_name} must be a 36-character UUID")
    return text


def require_language(language: str) -> str:
    if language not in SUPPORTED_LANGUAGES:
        raise RequestShapeError(f"language must be one of {SUPPORTED_LANGUAGES}")
    return language


def require_page(limit: int, cursor: str | None) -> tuple[int, str | None]:
    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= PAGE_LIMIT_MAX:
        raise RequestShapeError(f"limit must be 1..{PAGE_LIMIT_MAX}")
    if cursor is not None and (not isinstance(cursor, str) or len(cursor) > CURSOR_MAX_LENGTH):
        raise RequestShapeError(f"cursor must be a string of at most {CURSOR_MAX_LENGTH} characters")
    return limit, cursor


# ------------------------------------------------------------------ auth
def login_body(email: str, password: str) -> dict[str, Any]:
    if "@" not in email or len(email) > 254:
        raise RequestShapeError("email must be a bounded address")
    if not password or len(password) > 1024:
        raise RequestShapeError("password must be 1..1024 characters")
    return {"contract_version": CONTRACT_VERSION, "email": email, "password": password}


def register_body(access_code: str, identifier: str, email: str, password: str, consent_ack: bool) -> dict[str, Any]:
    if not 32 <= len(access_code) <= 256:
        raise RequestShapeError("access_code must be 32..256 characters")
    if len(identifier) > 64:
        raise RequestShapeError("identifier is longer than 64 characters")
    if "@" not in email or len(email) > 254:
        raise RequestShapeError("email must be a bounded address")
    if not password or len(password) > 1024:
        raise RequestShapeError("password must be 1..1024 characters")
    if not isinstance(consent_ack, bool):
        raise RequestShapeError("consent_ack must be a boolean")
    return {
        "contract_version": CONTRACT_VERSION,
        "access_code": access_code,
        "identifier": identifier,
        "email": email,
        "password": password,
        "consent_ack": consent_ack,
    }


def link_body(access_code: str, identifier: str) -> dict[str, Any]:
    if not access_code:
        raise RequestShapeError("access_code is required")
    return {"contract_version": CONTRACT_VERSION, "access_code": access_code, "identifier": identifier}


#: ``constants.TEMP_PASSWORD_POLICIES`` has exactly one member at the pin.
TEMP_PASSWORD_POLICY: Final[str] = "one_time_secret"


def doctor_provision_body(email: str, display_name: str) -> dict[str, Any]:
    """The served ``POST /v1/admin/doctors`` body.

    UI-R1 omitted ``temp_password_policy``, which the served schema requires
    (``additionalProperties: false``, all three members required), so every
    provisioning request would have been a 400. The value is the single policy
    the deployment accepts, not a choice the dashboard offers.
    """
    if "@" not in email or len(email) > 254:
        raise RequestShapeError("email must be a bounded address")
    label = display_name.strip()
    if not 1 <= len(label) <= 128:
        raise RequestShapeError("display_name must be 1..128 characters")
    return {
        "contract_version": CONTRACT_VERSION,
        "email": email,
        "display_name": label,
        "temp_password_policy": TEMP_PASSWORD_POLICY,
    }


def visit_body(visit_ref: str, subject_identifier: str, asserted_visit_at: str, attestation_code: str) -> dict[str, Any]:
    if not 1 <= len(visit_ref) <= 128:
        raise RequestShapeError("visit_ref must be 1..128 characters")
    if not asserted_visit_at:
        raise RequestShapeError("asserted_visit_at is required")
    return {
        "contract_version": CONTRACT_VERSION,
        "visit_ref": visit_ref,
        "subject_identifier": subject_identifier,
        "asserted_visit_at": asserted_visit_at,
        "attestation_code": attestation_code,
    }


# ------------------------------------------------------- health profile
def profile_patch_body(
    inputs: dict[str, Any],
    units: dict[str, Any],
    missing_reasons: dict[str, Any],
    expected_version_number: int | None = None,
) -> dict[str, Any]:
    if expected_version_number is not None and (
        not isinstance(expected_version_number, int) or expected_version_number < 1
    ):
        raise RequestShapeError("expected_version_number must be null or an integer >= 1")
    return {
        "contract_version": CONTRACT_VERSION,
        "panel_id": PANEL_ID,
        "panel_version": PANEL_VERSION,
        "expected_version_number": expected_version_number,
        "inputs": inputs,
        "units": units,
        "missing_reasons": missing_reasons,
    }


# ------------------------------------------------------------ assessments
def assessment_body(
    assignment_id: str,
    health_profile_id: str,
    inputs: dict[str, Any],
    units: dict[str, Any],
    missing_reasons: dict[str, Any],
    *,
    input_mode: str = "manual",
    attached_document_ids: list[str] | None = None,
    ocr_source: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """The assessment-create body.

    The served schema is a strict XOR: ``manual`` carries ``panel_input`` and a
    null ``ocr_source``; ``ocr_confirmed`` carries an identity-only
    ``ocr_source`` and reads the five values server-side from the confirmed
    extraction. For ``ocr_confirmed`` this function therefore emits **no**
    ``panel_input`` at all — sending caller values is the substitution the
    contract forbids, and the endpoint refuses with
    ``403 ocr_inference_not_authorized`` until the narrow OCR scope is granted.
    """
    if input_mode not in ("manual", "ocr_confirmed"):
        raise RequestShapeError("input_mode must be manual or ocr_confirmed")
    if attached_document_ids is not None:  # pragma: no cover - shape only
        if len(attached_document_ids) > 5 or len(set(attached_document_ids)) != len(attached_document_ids):
            raise RequestShapeError("attached_document_ids accepts at most five unique ids")
    body: dict[str, Any] = {
        "contract_version": CONTRACT_VERSION,
        "assignment_id": require_uuid(assignment_id, "assignment_id"),
        "health_profile_id": require_uuid(health_profile_id, "health_profile_id"),
        "panel_id": PANEL_ID,
        "panel_version": PANEL_VERSION,
        "input_mode": input_mode,
    }
    if attached_document_ids:
        if len(attached_document_ids) > 5 or len(set(attached_document_ids)) != len(attached_document_ids):
            raise RequestShapeError("attached_document_ids accepts at most five unique ids")
        body["attached_document_ids"] = list(attached_document_ids)
    if input_mode == "manual":
        if ocr_source is not None:
            raise RequestShapeError("manual input must not carry ocr_source")
        body["panel_input"] = {"inputs": inputs, "units": units, "missing_reasons": missing_reasons}
    else:
        if ocr_source is None:
            raise RequestShapeError("ocr_confirmed needs the confirmed extraction identity")
        for member in ("document_id", "extraction_id", "extraction_version"):
            if member not in ocr_source:
                raise RequestShapeError(f"ocr_source.{member} is required")
        version = ocr_source["extraction_version"]
        if not isinstance(version, int) or isinstance(version, bool) or version < 1:
            raise RequestShapeError("ocr_source.extraction_version must be an integer >= 1")
        if set(ocr_source) - {"document_id", "extraction_id", "extraction_version"}:
            raise RequestShapeError("ocr_source carries identities only, never feature values")
        body["ocr_source"] = {
            "document_id": require_uuid(str(ocr_source["document_id"]), "document_id"),
            "extraction_id": require_uuid(str(ocr_source["extraction_id"]), "extraction_id"),
            "extraction_version": version,
        }
    return body


def science_read_query(language: str | None) -> dict[str, str]:
    """The scientific-read query.

    ``language=None`` omits the parameter, which the served route treats as
    "both languages from one projection" (``render_doctor_explanation_pair``).
    The connected client always asks for both: switching the UI language then
    re-selects from the same authorized response and never re-reads, so a
    language change cannot re-render server-side, let alone run inference.
    """
    if language is None:
        return {}
    return {"language": require_language(language)}


# --------------------------------------------------------------- reviews
def review_body(
    decision: str,
    reason_code: str,
    rationale: str,
    *,
    expected_review_state: str,
    expected_review_version: int,
) -> dict[str, Any]:
    if decision not in REVIEW_DECISIONS:
        raise RequestShapeError(f"decision must be one of {REVIEW_DECISIONS}")
    if reason_code not in REASON_CODES_BY_DECISION[decision]:
        raise RequestShapeError(f"reason_code {reason_code!r} is not valid for {decision}")
    if not 1 <= len(rationale) <= RATIONALE_MAX:
        raise RequestShapeError(f"rationale must be 1..{RATIONALE_MAX} characters")
    if expected_review_version not in (0, 1):
        raise RequestShapeError("expected_review_version must be 0 or 1")
    return {
        "contract_version": CONTRACT_VERSION,
        "expected_review_state": expected_review_state,
        "expected_review_version": expected_review_version,
        "decision": decision,
        "reason_code": reason_code,
        "rationale": rationale,
    }


def prescription(items: list[str]) -> dict[str, Any]:
    if not 1 <= len(items) <= 3 or len(set(items)) != len(items):
        raise RequestShapeError("prescription accepts 1..3 unique items")
    unknown = [item for item in items if item not in EDUCATIONAL_DEMO_ITEMS]
    if unknown:
        raise RequestShapeError(f"unknown educational items: {unknown}")
    return {"kind": "EDUCATIONAL_DEMO", "items": list(items)}


def follow_up_body(review_id: str, note: str, prescription_json: dict[str, Any] | None) -> dict[str, Any]:
    if not 1 <= len(note) <= NOTE_MAX:
        raise RequestShapeError(f"note must be 1..{NOTE_MAX} characters")
    if prescription_json is not None:
        encoded = len(str(prescription_json).encode("utf-8"))
        if encoded > PRESCRIPTION_MAX_BYTES:  # pragma: no cover - shape guard
            raise RequestShapeError("prescription_json is larger than 2048 bytes")
    return {
        "contract_version": CONTRACT_VERSION,
        "review_id": require_uuid(review_id, "review_id"),
        "note": note,
        "prescription_json": prescription_json,
    }


def password_body(current_password: str, new_password: str) -> dict[str, Any]:
    for value, name in ((current_password, "current_password"), (new_password, "new_password")):
        if not isinstance(value, str) or not 1 <= len(value) <= 1024:
            raise RequestShapeError(f"{name} must be 1..1024 characters")
    return {
        "contract_version": CONTRACT_VERSION,
        "current_password": current_password,
        "new_password": new_password,
    }


def confirm_body(
    extraction_id: str,
    extraction_version: int,
    confirmed_inputs: dict[str, Any],
    units: dict[str, Any],
    missing_reasons: dict[str, Any],
) -> dict[str, Any]:
    """C2 DOC7 request. Every member is explicit; the server refuses extras.

    ``confirm_fabricated_demo_inputs`` is a constant of the served contract: the
    only documents the backend accepts are its own fabricated demo templates, so
    a confirmation cannot imply a real patient's report. It is not a caller
    switch and the dashboard exposes no control to change it.
    """
    require_uuid(extraction_id, "extraction_id")
    if isinstance(extraction_version, bool) or not isinstance(extraction_version, int) or extraction_version < 1:
        raise RequestShapeError("extraction_version must be an integer >= 1")
    for mapping, name in ((confirmed_inputs, "confirmed_inputs"), (units, "units"),
                          (missing_reasons, "missing_reasons")):
        if not isinstance(mapping, dict):
            raise RequestShapeError(f"{name} must be an object")
        unknown = [key for key in mapping if key not in PANEL_FEATURES]
        if unknown:
            raise RequestShapeError(f"{name} carries unknown panel fields: {unknown}")
    return {
        "contract_version": CONTRACT_VERSION,
        "extraction_id": extraction_id,
        "extraction_version": extraction_version,
        "confirmed_inputs": dict(confirmed_inputs),
        "units": dict(units),
        "missing_reasons": dict(missing_reasons),
        "confirm_fabricated_demo_inputs": True,
    }


# --------------------------------------------------- notifications & docs
def mark_read_body(expected_version: int) -> dict[str, Any]:
    # ``validation.validate_mark_read_body`` accepts 0..2**53-1. UI-R1 capped it
    # at 2, which would have refused a legitimately re-read notification.
    if isinstance(expected_version, bool) or not isinstance(expected_version, int):
        raise RequestShapeError("expected_version must be an integer")
    if not 0 <= expected_version <= 2**53 - 1:
        raise RequestShapeError("expected_version must be 0..2**53-1")
    return {"contract_version": CONTRACT_VERSION, "expected_version": expected_version}


def acknowledge_body(binding_id: str, extraction_id: str | None, extraction_version: int | None) -> dict[str, Any]:
    if extraction_id is None and extraction_version is not None:
        raise RequestShapeError("a null extraction_id cannot carry an extraction_version")
    if extraction_version is not None and extraction_version < 1:
        raise RequestShapeError("extraction_version must be >= 1 when present")
    return {
        "contract_version": CONTRACT_VERSION,
        "binding_id": require_uuid(binding_id, "binding_id"),
        "extraction_id": extraction_id,
        "extraction_version": extraction_version,
    }


# -------------------------------------------------------------- uploads
def validate_upload(filename: str, media_type: str, size: int) -> str:
    """Return the declared media type, or refuse the upload locally.

    The dashboard checks the same three constraints the server enforces (media
    type, 5 MiB ceiling, known demo template) so the user gets a field-level
    error instead of a 413/415 round trip.
    """
    suffix = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    declared = UPLOAD_EXTENSIONS.get(suffix)
    if declared is None or media_type != declared:
        raise RequestShapeError(f"unsupported media type {media_type!r} for {filename!r}")
    if declared not in UPLOAD_MEDIA_TYPES:  # pragma: no cover - defensive
        raise RequestShapeError(f"unsupported media type {declared!r}")
    if not isinstance(size, int) or size < 0 or size > UPLOAD_MAX_BYTES:
        raise RequestShapeError(f"document must be at most {UPLOAD_MAX_BYTES} bytes (5 MiB)")
    return declared


def upload_fields(
    contract_version: str,
    document_kind: str,
    fixture_template_id: str,
) -> dict[str, str]:
    require_contract_version(contract_version)
    if document_kind not in DOCUMENT_KINDS:
        raise RequestShapeError(f"document_kind must be one of {DOCUMENT_KINDS}")
    if fixture_template_id not in FIXTURE_TEMPLATES:
        raise RequestShapeError(f"fixture_template_id must be one of {FIXTURE_TEMPLATES}")
    return {
        "contract_version": contract_version,
        "document_kind": document_kind,
        "fixture_template_id": fixture_template_id,
    }


# ------------------------------------------------------------------ polling
@dataclass(frozen=True)
class PollOutcome:
    """One step of a lifecycle poll, described without interpreting it."""

    status: str
    terminal: bool
    state: "AssessmentState | None" = None
    reason_code: str | None = None
    detail: dict[str, Any] = field(default_factory=dict)


def poll_outcome(payload: dict[str, Any]) -> PollOutcome:
    status = str(payload.get("status") or "")
    if status not in ASSESSMENT_STATUSES:
        raise RequestShapeError(f"unknown assessment status {status!r}")
    return PollOutcome(
        status=status,
        terminal=status in TERMINAL_STATUSES,
        reason_code=payload.get("reason_code"),
        detail={
            "review_state": payload.get("review_state"),
            "review_version": payload.get("review_version"),
        },
    )


__all__ = [
    "ASSESSMENT_STATUSES",
    "CONTRACT_VERSION",
    "CURSOR_MAX_LENGTH",
    "DOCUMENT_KINDS",
    "EDUCATIONAL_DEMO_ITEMS",
    "FIXTURE_TEMPLATES",
    "PAGE_LIMIT_DEFAULT",
    "PAGE_LIMIT_MAX",
    "PANEL_FEATURES",
    "PANEL_ID",
    "PANEL_VERSION",
    "PRESCRIPTION_MAX_BYTES",
    "REASON_CODES_BY_DECISION",
    "REVIEW_DECISIONS",
    "REVIEW_STATES",
    "SERVER_REVIEW_DECISIONS",
    "SUPPORTED_LANGUAGES",
    "TERMINAL_STATUSES",
    "UPLOAD_MAX_BYTES",
    "UPLOAD_MEDIA_TYPES",
    "RequestShapeError",
    "PollOutcome",
    "acknowledge_body",
    "assessment_body",
    "doctor_provision_body",
    "follow_up_body",
    "link_body",
    "login_body",
    "mark_read_body",
    "poll_outcome",
    "prescription",
    "profile_patch_body",
    "register_body",
    "require_language",
    "require_page",
    "review_body",
    "science_read_query",
    "upload_fields",
    "validate_upload",
    "visit_body",
]
