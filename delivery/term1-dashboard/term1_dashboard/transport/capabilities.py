"""Capability inventory: what the client may call, and what is still missing.

The dashboard never guesses whether an endpoint exists. Each capability below is
a statement about the **unified served surface**: the 47 operations over 45 paths
composed by ``backend/app/term1/openapi.py`` on the unified release candidate
(2 legacy + 20 C1 + 13 C2 + 12 C3), cross-checked by
``tests/term1_dashboard/test_connected_contract.py`` and
``tests/backend/c3/test_d5_d_final_contract.py``.

Four facts stay separate, and conflating them is the mistake this inventory exists
to prevent:

1. **Route existence** — is the operation in the served OpenAPI document?
2. **Operational OCR authorization** — has an operator granted the bounded OCR
   scope on this deployment? (``ocr.to_inference``, ``assessments.create_ocr``)
3. **Operational Patient B authorization** — has an operator granted
   ``patient_b_scope``? (``patient_b.display``, ``patient.scientific_disclosure``)
4. **Genuine result evidence** — did a real model execution produce the result?
   Owner-local; never a client question.

The patient scientific read is now **SERVED** (fact 1). That is the *only* one of
the four the route's existence settles. A served route answers status-only unless
facts 2-4 and a live assignment/consent all hold, and the client validates every
answer against the pinned IBEE schema before rendering anything.

Two corrections to the UI-R1 inventory are recorded here rather than quietly
applied, because both changed what a screen may honestly offer:

* ``documents.extract`` and ``documents.confirm`` **are served** (C2 DOC5/DOC6/
  DOC7). UI-R1 marked them ``PENDING_D5C`` and showed them as unavailable; that
  understated the backend. They are now ``SERVED``, and the screen renders the
  template/refusal states the route really returns.
* what is genuinely missing is the *next* step: ``assessments.create_ocr``
  (``input_mode="ocr_confirmed"``) is refused at the time of writing with
  ``403 ocr_inference_not_authorized``, so the OCR values cannot reach inference.

The states are:

``SERVED``
    The route exists in the served OpenAPI document and the client has a request
    shape for it. This says nothing about authorization or evidence.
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
#: Retained for the historical record and for the isolated mock (``mock_d5c``),
#: which still models the older inventory. The unified backend no longer produces
#: this state for the patient scientific read: that route is SERVED.
PENDING_D5_D: Final[str] = "PENDING_D5_D"
BLOCKED_BY_SCOPE: Final[str] = "BLOCKED_BY_SCOPE"
#: A route is served but the deployment refuses it *now*; the client must send
#: the request and render the refusal. Distinct from ``BLOCKED_BY_SCOPE`` (the
#: capability exists but the scope has not been granted for any caller).
REFUSED_BY_DEPLOYMENT: Final[str] = "REFUSED_BY_DEPLOYMENT"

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
    "documents.extraction",
    "documents.confirm",
    "documents.acknowledge",
    "assessments.create_manual",
    "assessments.create_ocr",
    "assessments.list",
    "assessments.read",
    "assessments.poll",
    "doctor.review_queue",
    "doctor.scientific_read",
    "doctor.review",
    "doctor.follow_up",
    "patient.scientific_read",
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
            SERVED,
            "POST",
            "/v1/me/documents/{document_id}/extract",
            "Runs the bounded demo-template extractor; an unsupported template is a truthful refusal, not an error.",
        ),
        Capability(
            "documents.extraction",
            "Read the current extraction",
            SERVED,
            "GET",
            "/v1/me/documents/{document_id}/extraction",
            "Read-only projection of the latest extraction and its per-field parse states.",
        ),
        Capability(
            "documents.confirm",
            "Confirm extracted values",
            SERVED,
            "POST",
            "/v1/me/documents/{document_id}/confirm",
            "Patient confirmation of the extracted five-field draft; issues the confirmed_values_sha256.",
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
            "input_mode=ocr_confirmed is refused with 403 ocr_inference_not_authorized; the client may send it and must render the refusal.",
            "D5-C OCR-to-inference authorization",
        ),
        Capability("assessments.list", "My assessments", SERVED, "GET", "/v1/me/assessments", "Status-only."),
        Capability("assessments.read", "Assessment detail", SERVED, "GET", "/v1/assessments/{assessment_id}", "Role-projected."),
        Capability("assessments.poll", "Lifecycle polling", SERVED, "GET", "/v1/assessments/{assessment_id}", "Terminal states end the poll."),
        Capability(
            "doctor.review_queue",
            "Review queue",
            SERVED,
            "GET",
            "/v1/doctor/assignments/{assignment_id}/assessments",
            "D2 — assessments of one assignment that reached a reviewable state.",
        ),
        Capability(
            "doctor.scientific_read",
            "Doctor scientific read",
            SERVED,
            "GET",
            "/v1/doctor/assessments/{assessment_id}/scientific-read",
            "D5-A01 additive route; withholds with 200 + research_output=null when activation, grant, revision or result are missing.",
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
            "patient.scientific_read",
            "Patient scientific read (IBEE-R2 Patient B)",
            SERVED,
            "GET",
            "/v1/me/assessments/{assessment_id}/scientific-read",
            "ROUTE EXISTS on the unified candidate (D5-D §5). Route existence is not "
            "authorization: the route answers the status-only presentation unless an "
            "operator granted patient_b_scope AND the assignment and consent are still "
            "live AND verified durable evidence exists. Every answer is validated "
            "against the pinned IBEE schema, and both authoritative schemas are "
            "additionalProperties:false.",
            None,
        ),
        Capability(
            "patient.scientific_disclosure",
            "Patient scientific disclosure",
            BLOCKED_BY_SCOPE,
            None,
            None,
            "SEPARATE from route existence. The route is served, but real scientific "
            "disclosure requires an operator-granted Patient B scope plus genuine "
            "durable evidence from a real model execution -- owner-local, and NOT "
            "granted in this build. Until then every answer is status-only.",
            "An operator grant of patient_b_scope on a deployment with genuine evidence",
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

#: Exactly what the connected client still cannot offer. Each entry names the
#: owner (Arena 2 / Center 3 / Central) whose change would unblock it, so the
#: dashboard states a dependency instead of imitating a feature.
D5C_DEPENDENCIES: Final[tuple[tuple[str, str], ...]] = (
    (
        "assessments.create_ocr",
        "SAFE_SCOPE grant for input_mode=ocr_confirmed; today 403 ocr_inference_not_authorized (Arena 2, EXC-TERM1-OCR-DEMO-V1).",
    ),
    (
        "ocr.to_inference",
        "The ratified OCR-to-inference path, its receipt and its provenance (Arena 2).",
    ),
    (
        "doctor.scientific_read / scientific_presentation",
        "A D4 execution that persists the D3 receipt; until then every result is UNVERIFIED_UPSTREAM_PROVENANCE and the presentation is withheld (Arena 2, D5-D).",
    ),
    (
        "patient_b.display",
        "Central authorization of Patient Display B and a served read route; the design study is not a route (Central).",
    ),
    (
        "patient.scientific_disclosure",
        "A Central decision enabling any patient-facing scientific text; the patient projection stays STATUS_ONLY (Central).",
    ),
    (
        "patient.scientific_read",
        "D5-D must serve GET /v1/me/assessments/{assessment_id}/scientific-read and answer with a validated "
        "IBEE-R2 patient document; Central authorized the shape, the pinned inventory has no route, so the "
        "client sends nothing (Arena 2 final assembly, D5-D).",
    ),
    (
        "notifications.delivery",
        "Doctor→patient delivery beyond the local notification row is BLOCKED-AI; only in-app reads are served (Center 3 / Arena 2).",
    ),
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
    "REFUSED_BY_DEPLOYMENT",
    "CAPABILITIES",
    "CAPABILITY_ORDER",
    "Capability",
    "D5C_DEPENDENCIES",
    "PENDING_D5C",
    "SERVED",
    "describe_capabilities",
]
