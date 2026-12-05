"""Capability inventory: what the client may call, and what is still missing.

The dashboard never guesses whether an endpoint exists. Each capability below
is a statement about the **D5-B served surface** (the 46 operations over 44
paths of ``backend/app/term1/openapi.py``) plus the D5-C work that Arena 2 is
completing independently. The three states are:

``SERVED``
    The route exists in the D5-B OpenAPI document and the client has a request
    shape for it.
``PENDING_D5C``
    The capability is part of UI-R1's scope but **no route exists yet**. The
    client renders an explicit "not available" state and never fakes it.
``BLOCKED_BY_SCOPE``
    The route exists but SAFE_SCOPE refuses it today (for example
    ``input_mode: ocr_confirmed`` → 403, or the follow-up/review operations
    that stay BLOCKED-AI). The client may send the request and must render the
    server's refusal, but must not present the outcome as available.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Final


@dataclass(frozen=True)
class Capability:
    """One client capability and the exact server-side facts behind it."""

    key: str
    label: str
    state: str
    method: str | None
    path: str | None
    note: str
    d5c_dependency: str | None = None

    @property
    def available(self) -> bool:
        return self.state == "SERVED"


SERVED: Final[str] = "SERVED"
PENDING_D5C: Final[str] = "PENDING_D5C"
BLOCKED_BY_SCOPE: Final[str] = "BLOCKED_BY_SCOPE"

CAPABILITY_ORDER: Final[tuple[str, ...]] = (
    "auth.login",
    "auth.me",
    "auth.logout",
    "auth.refresh",
    "auth.password",
    "auth.sessions",
    "patients.register",
    "patients.link",
    "doctor.provisioning",
    "visits.create",
    "visits.invitations",
    "assignments.mine",
    "assignments.doctor_patients",
    "health_profile.read",
    "health_profile.patch",
    "documents.upload",
    "documents.list",
    "documents.read",
    "documents.content",
    "documents.extract",
    "documents.confirm",
    "documents.acknowledge",
    "assessments.create_manual",
    "assessments.create_ocr",
    "assessments.list",
    "assessments.read",
    "assessments.poll",
    "doctor.scientific_read",
    "doctor.review",
    "doctor.follow_up",
    "notifications.list",
    "notifications.read",
    "messages.list",
    "history.patient",
    "history.doctor",
    "patient_b.display",
    "patient.scientific_disclosure",
    "ocr.to_inference",
)

CAPABILITIES: Final[dict[str, Capability]] = {
    cap.key: cap
    for cap in (
        Capability("auth.login", "Sign in", SERVED, "POST", "/v1/auth/login", "Issues a one-time session token."),
        Capability("auth.me", "Session profile", SERVED, "GET", "/v1/auth/me", "Never returns a token."),
        Capability("auth.logout", "Sign out", SERVED, "POST", "/v1/auth/logout", "Empty body accepted."),
        Capability("auth.refresh", "Rotate session", SERVED, "POST", "/v1/auth/refresh", "Revokes the presented session."),
        Capability("auth.password", "Change password", SERVED, "POST", "/v1/me/password", "Revokes other sessions."),
        Capability("auth.sessions", "List / revoke sessions", SERVED, "GET", "/v1/me/sessions", "Caller's own sessions only."),
        Capability("patients.register", "Patient enrolment", SERVED, "POST", "/v1/patients/register", "Needs a live invitation code."),
        Capability("patients.link", "Attach an existing patient", SERVED, "POST", "/v1/patients/link", "Doctor-initiated."),
        Capability(
            "doctor.provisioning",
            "Doctor provisioning",
            SERVED,
            "POST",
            "/v1/admin/doctors",
            "Admin-only; issues a one-time temp_secret.",
        ),
        Capability("visits.create", "Verified visit", SERVED, "POST", "/v1/doctor/verified-visits", "Doctor-attested."),
        Capability(
            "visits.invitations",
            "Visit invitation",
            SERVED,
            "POST",
            "/v1/doctor/verified-visits/{visit_id}/invitations",
            "The access code is emitted exactly once.",
        ),
        Capability("assignments.mine", "My assignments", SERVED, "GET", "/v1/me/assignments", "Patient only."),
        Capability("assignments.doctor_patients", "Assigned patients", SERVED, "GET", "/v1/doctor/patients", "Active assignments only."),
        Capability("health_profile.read", "Read health profile", SERVED, "GET", "/v1/me/health-profile", "Active version."),
        Capability("health_profile.patch", "Update health profile", SERVED, "PATCH", "/v1/me/health-profile", "Version-checked merge."),
        Capability(
            "documents.upload",
            "Upload a demo report",
            SERVED,
            "POST",
            "/v1/me/documents",
            "pdf/png/jpeg, at most 5 MiB, fabricated demo templates only.",
        ),
        Capability("documents.list", "List documents", SERVED, "GET", "/v1/me/documents", "Cursor-paginated."),
        Capability("documents.read", "Read document metadata", SERVED, "GET", "/v1/me/documents/{document_id}", "Owned documents."),
        Capability("documents.content", "Read original document bytes", SERVED, "GET", "/v1/me/documents/{document_id}/content", "Digest-checked."),
        Capability(
            "documents.extract",
            "OCR / text extraction",
            PENDING_D5C,
            None,
            None,
            "SAFE_SCOPE serves no extraction runner for the dashboard yet.",
            "D5-C extraction authorization",
        ),
        Capability(
            "documents.confirm",
            "Confirm extracted values",
            PENDING_D5C,
            None,
            None,
            "Confirmation is only meaningful once extraction is authorized.",
            "D5-C extraction + confirmation",
        ),
        Capability("documents.acknowledge", "Acknowledge a bound document", SERVED, "POST", "/v1/doctor/assignments/{assignment_id}/assessments/{assessment_id}/documents/{document_id}/acknowledge", "Doctor-side, D5-B candidate."),
        Capability(
            "assessments.create_manual",
            "Create a manual assessment",
            SERVED,
            "POST",
            "/v1/assessments",
            "Always terminates at INFERENCE_UNAVAILABLE (real AI not authorized).",
        ),
        Capability(
            "assessments.create_ocr",
            "Create an OCR-confirmed assessment",
            BLOCKED_BY_SCOPE,
            "POST",
            "/v1/assessments",
            "input_mode=ocr_confirmed is refused with 403 ocr_inference_not_authorized.",
            "D5-C OCR-to-inference authorization",
        ),
        Capability("assessments.list", "My assessments", SERVED, "GET", "/v1/me/assessments", "Status-only."),
        Capability("assessments.read", "Assessment detail", SERVED, "GET", "/v1/assessments/{assessment_id}", "Role-projected."),
        Capability("assessments.poll", "Lifecycle polling", SERVED, "GET", "/v1/assessments/{assessment_id}", "Terminal states end the poll."),
        Capability(
            "doctor.scientific_read",
            "Doctor scientific read",
            SERVED,
            "GET",
            "/v1/doctor/assessments/{assessment_id}/scientific-read",
            "D5-A01 candidate route; returns the authorized bilingual presentation.",
        ),
        Capability(
            "doctor.review",
            "Record a review",
            BLOCKED_BY_SCOPE,
            "POST",
            "/v1/assessments/{assessment_id}/reviews",
            "Route served, AI/result publication still BLOCKED-AI.",
        ),
        Capability(
            "doctor.follow_up",
            "Educational follow-up",
            BLOCKED_BY_SCOPE,
            "POST",
            "/v1/assessments/{assessment_id}/follow-up",
            "Route served, delivery still BLOCKED-AI.",
        ),
        Capability("notifications.list", "Notifications", SERVED, "GET", "/v1/me/notifications", "PENDING|DELIVERED|READ."),
        Capability(
            "notifications.read",
            "Mark notification read",
            SERVED,
            "POST",
            "/v1/me/notifications/{notification_id}/read",
            "Version CAS; idempotent replay returns the same body.",
        ),
        Capability("messages.list", "Messages", SERVED, "GET", "/v1/me/messages", "Includes the educational prescription."),
        Capability("history.patient", "Patient history", SERVED, "GET", "/v1/me/history", "Cursor-paginated timeline."),
        Capability("history.doctor", "Assignment history", SERVED, "GET", "/v1/doctor/assignments/{assignment_id}/history", "Assignment-scoped."),
        Capability(
            "patient_b.display",
            "Patient Display B",
            PENDING_D5C,
            None,
            None,
            "IBEE proposes the contract, but no route is served and activation is PATIENT_DISPLAY_B_NOT_AUTHORIZED.",
            "Patient Display B authorization (Central decision, not a client switch)",
        ),
        Capability(
            "patient.scientific_disclosure",
            "Patient scientific disclosure",
            PENDING_D5C,
            None,
            None,
            "The patient projection stays STATUS_ONLY; no route discloses a score to a patient.",
            "Central authorization of patient-facing science",
        ),
        Capability(
            "ocr.to_inference",
            "OCR-confirmed input into inference",
            PENDING_D5C,
            None,
            None,
            "Manual input is the only served input mode for inference.",
            "D5-C OCR-to-inference ratification",
        ),
    )
}

#: Exactly what UI-R1 cannot finish without D5-C (or a Central decision).
D5C_DEPENDENCIES: Final[tuple[tuple[str, str], ...]] = (
    ("documents.extract", "A served extraction/OCR route for the dashboard's uploads."),
    ("documents.confirm", "A served patient-confirmation route for extracted values."),
    ("assessments.create_ocr", "Authorization for input_mode=ocr_confirmed (today: 403)."),
    ("ocr.to_inference", "Ratified OCR-to-inference path with its receipt and provenance."),
    ("patient_b.display", "Central authorization of Patient Display B and a served read route."),
    ("patient.scientific_disclosure", "Central decision enabling any patient-facing scientific text."),
)


def describe_capabilities() -> list[dict[str, str]]:
    """Rows for the reviewer evidence screen."""
    return [
        {
            "capability": key,
            "method": CAPABILITIES[key].method or "—",
            "path": CAPABILITIES[key].path or "—",
            "state": CAPABILITIES[key].state,
            "d5c_dependency": CAPABILITIES[key].d5c_dependency or "—",
        }
        for key in CAPABILITY_ORDER
    ]


__all__ = [
    "BLOCKED_BY_SCOPE",
    "CAPABILITIES",
    "CAPABILITY_ORDER",
    "Capability",
    "D5C_DEPENDENCIES",
    "PENDING_D5C",
    "SERVED",
    "describe_capabilities",
]
