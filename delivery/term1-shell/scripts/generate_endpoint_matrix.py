"""Generate API_ENDPOINT_MATRIX.md from the served OpenAPI document.

The matrix is derived from ``delivery/term1-shell/openapi.json`` (the document the
backend actually serves at ``/openapi.json``) plus an explicit, hand-reviewed
table of the facts the document does not carry: authorized role, execution
availability in this package, and the observable status transitions.

Nothing here invents an operation: any path/operation in the document that has no
classified entry fails generation, and any classified entry that the document no
longer serves fails generation too. That keeps the matrix and the contract from
drifting apart.

    python delivery/term1-shell/scripts/generate_endpoint_matrix.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

DELIVERY = Path(__file__).resolve().parents[1]
DOCUMENT = DELIVERY / "openapi.json"
OUTPUT = DELIVERY / "API_ENDPOINT_MATRIX.md"

METHODS = ("get", "post", "put", "patch", "delete")

# role, availability, purpose, transitions
# availability values:
#   LIVE        - works end to end against this package's demo backend
#   LIVE-EMPTY  - works, returns the documented empty state on a new database
#   FIXTURE     - needs a development fixture; cannot reach the state genuinely
#   BLOCKED-AI  - structurally present, requires real-model authority to complete
#   BLOCKED-OP  - requires an operator subsystem not part of this package
SPEC: dict[tuple[str, str], dict[str, str]] = {
    ("post", "/v1/auth/login"): {
        "role": "public",
        "availability": "LIVE",
        "purpose": "Email + password login; issues a one-time session token.",
        "transitions": "none (session created)",
    },
    ("post", "/v1/auth/logout"): {
        "role": "authenticated",
        "availability": "LIVE",
        "purpose": "Revoke the presented session.",
        "transitions": "session -> revoked",
    },
    ("get", "/v1/auth/me"): {
        "role": "authenticated",
        "availability": "LIVE",
        "purpose": "Caller profile (never a token, verifier or hash).",
        "transitions": "none",
    },
    ("post", "/v1/auth/refresh"): {
        "role": "authenticated",
        "availability": "LIVE",
        "purpose": "Atomically rotate the presented session.",
        "transitions": "session -> rotated",
    },
    ("post", "/v1/me/password"): {
        "role": "authenticated",
        "availability": "LIVE",
        "purpose": "Change password; revokes every other session.",
        "transitions": "password_change_required -> false; other sessions revoked",
    },
    ("get", "/v1/me/sessions"): {
        "role": "authenticated",
        "availability": "LIVE",
        "purpose": "List the caller's own sessions.",
        "transitions": "none",
    },
    ("delete", "/v1/me/sessions/{session_id}"): {
        "role": "authenticated",
        "availability": "LIVE",
        "purpose": "Revoke one own session (cross-account id -> 404).",
        "transitions": "session -> revoked",
    },
    ("post", "/v1/admin/doctors"): {
        "role": "admin",
        "availability": "LIVE",
        "purpose": "Provision a doctor; returns a one-time temp_secret.",
        "transitions": "doctor account created; password_change_required=true",
    },
    ("patch", "/v1/admin/accounts/{user_id}/status"): {
        "role": "admin",
        "availability": "LIVE",
        "purpose": "Enable/disable an account; last-admin protection applies.",
        "transitions": "account active <-> disabled",
    },
    ("post", "/v1/doctor/verified-visits"): {
        "role": "doctor",
        "availability": "LIVE",
        "purpose": "Attest a prior in-person visit for one synthetic identifier.",
        "transitions": "visit created (attested)",
    },
    ("get", "/v1/doctor/verified-visits/{visit_id}"): {
        "role": "doctor (owner)",
        "availability": "LIVE",
        "purpose": "Read one verified visit.",
        "transitions": "none",
    },
    ("post", "/v1/doctor/verified-visits/{visit_id}/invitations"): {
        "role": "doctor (owner)",
        "availability": "LIVE",
        "purpose": "Issue a single-use patient invitation; access_code shown once.",
        "transitions": "invitation -> live",
    },
    ("get", "/v1/doctor/invitations/{invitation_id}"): {
        "role": "doctor (owner)",
        "availability": "LIVE",
        "purpose": "Read one invitation (never re-shows the code).",
        "transitions": "none",
    },
    ("post", "/v1/doctor/invitations/{invitation_id}/revoke"): {
        "role": "doctor (owner)",
        "availability": "LIVE",
        "purpose": "Revoke an invitation.",
        "transitions": "invitation -> revoked",
    },
    ("post", "/v1/patients/register"): {
        "role": "public (invitation code)",
        "availability": "LIVE",
        "purpose": "Anonymous atomic registration against a live invitation.",
        "transitions": "invitation -> consumed; patient account + assignment created",
    },
    ("post", "/v1/patients/link"): {
        "role": "patient",
        "availability": "LIVE",
        "purpose": "Attach an existing patient to another inviting doctor.",
        "transitions": "new assignment for the patient",
    },
    ("get", "/v1/me/assignments"): {
        "role": "patient",
        "availability": "LIVE",
        "purpose": "List the caller's active assignments (doctor label only).",
        "transitions": "none",
    },
    ("post", "/v1/doctor/assignments/{assignment_id}/revoke"): {
        "role": "doctor (owner)",
        "availability": "LIVE",
        "purpose": "Doctor revokes its own assignment.",
        "transitions": "assignment -> revoked",
    },
    ("post", "/v1/me/assignments/{assignment_id}/revoke"): {
        "role": "patient",
        "availability": "LIVE",
        "purpose": "Patient revokes one own assignment.",
        "transitions": "assignment -> revoked",
    },
    ("post", "/v1/me/consent/synthetic-demo/revoke"): {
        "role": "patient",
        "availability": "LIVE",
        "purpose": "Withdraw synthetic-demo consent.",
        "transitions": "consent -> revoked (gates further clinical writes)",
    },
    ("get", "/v1/me/health-profile"): {
        "role": "patient",
        "availability": "LIVE-EMPTY",
        "purpose": "Read the active immutable profile version.",
        "transitions": "none",
    },
    ("patch", "/v1/me/health-profile"): {
        "role": "patient",
        "availability": "LIVE",
        "purpose": "Manual-only merge into the active profile (superseding version).",
        "transitions": "version n -> n+1 (DRAFT -> COMPLETE when all fields present)",
    },
    ("post", "/v1/assessments"): {
        "role": "patient",
        "availability": "LIVE-NO-SCORE",
        "purpose": "Submit an immutable assessment snapshot from the active profile.",
        "transitions": "assessment created -> INFERENCE_UNAVAILABLE (real_ai_not_authorized)",
    },
    ("get", "/v1/me/assessments"): {
        "role": "patient",
        "availability": "LIVE-EMPTY",
        "purpose": "Cursor-paginated status-only list of own assessments.",
        "transitions": "none",
    },
    ("get", "/v1/assessments/{assessment_id}"): {
        "role": "patient (own) / doctor (assigned)",
        "availability": "LIVE",
        "purpose": "Role-projected assessment detail.",
        "transitions": "none",
    },
    ("post", "/v1/assessments/{assessment_id}/reviews"): {
        "role": "doctor (assigned)",
        "availability": "BLOCKED-AI",
        "purpose": "Record one authorized review decision (CAS on review state).",
        "transitions": "NOT_REVIEWED -> ACCEPTED/REJECTED/REASSESSMENT_REQUESTED "
                       "(requires a durable result row)",
    },
    ("post", "/v1/assessments/{assessment_id}/follow-up"): {
        "role": "doctor (assigned)",
        "availability": "BLOCKED-AI",
        "purpose": "Create one educational, non-prescriptive follow-up after a review.",
        "transitions": "assessment -> follow-up recorded",
    },
    ("get", "/v1/doctor/patients"): {
        "role": "doctor",
        "availability": "LIVE",
        "purpose": "List active assigned patients.",
        "transitions": "none",
    },
    ("get", "/v1/doctor/assignments/{assignment_id}/assessments"): {
        "role": "doctor (assigned)",
        "availability": "LIVE",
        "purpose": "List assessments eligible for review on one assignment.",
        "transitions": "none",
    },
    ("get", "/v1/doctor/assignments/{assignment_id}/history"): {
        "role": "doctor (assigned)",
        "availability": "LIVE",
        "purpose": "Longitudinal history for one active assignment.",
        "transitions": "none",
    },
    ("post", "/v1/doctor/assignments/{assignment_id}/assessments/{assessment_id}/documents/{document_id}/acknowledge"): {
        "role": "doctor (assigned)",
        "availability": "BLOCKED-OP",
        "purpose": "Acknowledge an exactly bound document.",
        "transitions": "document -> acknowledged",
    },
    ("get", "/v1/doctor/assignments/{assignment_id}/documents/{document_id}/content"): {
        "role": "doctor (assigned)",
        "availability": "BLOCKED-OP",
        "purpose": "Download an authorized bound document.",
        "transitions": "none",
    },
    ("get", "/v1/me/history"): {
        "role": "patient",
        "availability": "LIVE-EMPTY",
        "purpose": "Own longitudinal history.",
        "transitions": "none",
    },
    ("get", "/v1/me/notifications"): {
        "role": "patient",
        "availability": "LIVE-EMPTY",
        "purpose": "Own notifications.",
        "transitions": "none",
    },
    ("post", "/v1/me/notifications/{notification_id}/read"): {
        "role": "patient",
        "availability": "BLOCKED-AI",
        "purpose": "Mark an own notification read with version CAS.",
        "transitions": "notification unread -> read (no notification is produced "
                       "without a completed review)",
    },
    ("get", "/v1/me/messages"): {
        "role": "patient",
        "availability": "LIVE-EMPTY",
        "purpose": "Own messages from doctors.",
        "transitions": "none",
    },
    ("get", "/v1/me/documents"): {
        "role": "patient",
        "availability": "LIVE-EMPTY",
        "purpose": "Cursor-paginated list of own documents.",
        "transitions": "none",
    },
    ("post", "/v1/me/documents"): {
        "role": "patient",
        "availability": "BLOCKED-OP",
        "purpose": "Upload a fabricated demo document (multipart).",
        "transitions": "document -> PENDING_SCAN",
    },
    ("get", "/v1/me/documents/{document_id}"): {
        "role": "patient",
        "availability": "BLOCKED-OP",
        "purpose": "Read one owned document's metadata.",
        "transitions": "none",
    },
    ("post", "/v1/me/documents/{document_id}/extract"): {
        "role": "patient",
        "availability": "BLOCKED-OP",
        "purpose": "Run local extraction (PDF text / raster OCR) into a new version.",
        "transitions": "PENDING_SCAN -> EXTRACTED",
    },
    ("get", "/v1/me/documents/{document_id}/extraction"): {
        "role": "patient",
        "availability": "BLOCKED-OP",
        "purpose": "Read the latest extraction version.",
        "transitions": "none",
    },
    ("post", "/v1/me/documents/{document_id}/confirm"): {
        "role": "patient",
        "availability": "BLOCKED-OP",
        "purpose": "Patient confirms extracted values (optional edits).",
        "transitions": "EXTRACTED -> CONFIRMED",
    },
    ("get", "/v1/me/documents/{document_id}/content"): {
        "role": "patient",
        "availability": "BLOCKED-OP",
        "purpose": "Download the verified document bytes.",
        "transitions": "none",
    },
    ("post", "/v1/monitoring/observations"): {
        "role": "public",
        "availability": "LIVE",
        "purpose": "Legacy monitoring write path (patient-entered values).",
        "transitions": "observation stored",
    },
    ("post", "/v1/predictions/cad-tabular"): {
        "role": "public",
        "availability": "LIVE",
        "purpose": "Legacy cross-sectional prediction (MOCK_SYNTHETIC provider).",
        "transitions": "none",
    },
}

AVAILABILITY_NOTE = {
    "LIVE": "works end to end",
    "LIVE-EMPTY": "works; documented empty state on a new database",
    "LIVE-NO-SCORE": "works and is fully verified, but by design produces no score",
    "BLOCKED-AI": "cannot proceed at all without real-model authority",
    "BLOCKED-OP": "requires the operator OCR worker subsystem",
}


def body_summary(operation: dict, schemas: dict) -> str:
    body = operation.get("requestBody", {}).get("content", {})
    if not body:
        return "-"
    for media, spec in body.items():
        schema = spec.get("schema", {})
        ref = schema.get("$ref", "")
        name = ref.split("/")[-1] if ref else json.dumps(schema)[:60]
        return f"{media}: `{name}`" if name else media
    return "-"


def response_summary(operation: dict) -> str:
    parts = []
    for code in sorted(operation.get("responses", {})):
        op = operation["responses"][code]
        codes = op.get("x-error-codes") or []
        parts.append(f"{code} ({', '.join(codes)})" if codes else code)
    return "<br>".join(parts)


def main() -> int:
    document = json.loads(DOCUMENT.read_text(encoding="utf-8"))
    schemas = document.get("components", {}).get("schemas", {})

    served: list[tuple[str, str]] = [
        (method, path)
        for path, item in document["paths"].items()
        for method in item
        if method in METHODS
    ]
    unclassified = [entry for entry in served if entry not in SPEC]
    stale = [entry for entry in SPEC if entry not in served]
    if unclassified or stale:
        print(f"unclassified served operations: {unclassified}", file=sys.stderr)
        print(f"classified operations not served: {stale}", file=sys.stderr)
        return 1

    lines = [
        "# API endpoint matrix - Term 1 shell delivery",
        "",
        "Generated from the document the backend actually serves at `GET /openapi.json`",
        "(`delivery/term1-shell/openapi.json`) by",
        "`scripts/generate_endpoint_matrix.py`. Regenerate after any contract change;",
        "generation fails if an operation is served but unclassified, or classified but",
        "no longer served.",
        "",
        f"- Operations: **{len(served)}**",
        f"- Paths: **{len(document['paths'])}**",
        f"- Contract title: {document['info']['title']}",
        "",
        "`GET /openapi.json` requires no authentication. Every request body is",
        "`application/json` unless the row says otherwise; `Authorization: Bearer <token>`",
        "is required wherever the role is not `public`. `Idempotency-Key` is required",
        "exactly when the served document declares the header for that operation",
        "(column **Headers**), and a replay with the same key and same body returns the",
        "stored response instead of repeating the effect.",
        "",
        "## Availability legend",
        "",
        "| Tag | Meaning |",
        "| --- | --- |",
    ]
    lines += [f"| `{tag}` | {text} |" for tag, text in AVAILABILITY_NOTE.items()]
    lines += [
        "",
        "`LIVE-NO-SCORE` and `BLOCKED-AI` are both consequences of the deliberate AI",
        "barrier, not defects. See `LIMITATIONS_AND_PENDING_AI.md`.",
        "",
        "### Header caveat (served-document quirk)",
        "",
        "Some operations show `-` in **Headers** because the served document does not",
        "declare the `Authorization` parameter for them (they are mounted by a later",
        "route wrapper). They still require a bearer token: an unauthenticated call",
        "returns `401 authentication_required` (a missing or malformed header) or",
        "`401 invalid_session` (a token that is unknown, expired or revoked), and a",
        "malformed path id is `400 malformed_request`. The rule for clients is simple — **send",
        "`Authorization: Bearer <token>` on every `/v1` call except `POST /v1/auth/login`",
        "and `POST /v1/patients/register`.** Treat the Headers column as authoritative",
        "for `Idempotency-Key` only.",
        "",
        "**Important:** `POST /v1/assessments` is `LIVE-NO-SCORE` — it returns `201` and",
        "persists the snapshot, then reports `status: INFERENCE_UNAVAILABLE`,",
        "`reason_code: real_ai_not_authorized`. The review, follow-up and",
        "notification-read operations are `BLOCKED-AI`: they cannot complete while no",
        "result row can exist.",
        "",
        "## Operations",
        "",
        "| # | Method | Path | Role | Headers | Availability | Purpose |",
        "| - | --- | --- | --- | --- | --- | --- |",
    ]

    ordered = sorted(served, key=lambda item: (item[1], item[0]))
    for index, (method, path) in enumerate(ordered, start=1):
        operation = document["paths"][path][method]
        spec = SPEC[(method, path)]
        headers = [p["name"] for p in operation.get("parameters", []) if p.get("in") == "header"]
        headers_text = ", ".join(f"`{h}`" for h in headers) or "-"
        lines.append(
            f"| {index} | `{method.upper()}` | `{path}` | {spec['role']} | {headers_text} | "
            f"`{spec['availability']}` | {spec['purpose']} |"
        )

    lines += [
        "",
        "## Error codes and status transitions",
        "",
        "| Method | Path | Request body | Responses (status -> error codes) | Status transitions |",
        "| --- | --- | --- | --- | --- |",
    ]
    for method, path in ordered:
        operation = document["paths"][path][method]
        lines.append(
            f"| `{method.upper()}` | `{path}` | {body_summary(operation, schemas)} | "
            f"{response_summary(operation)} | {SPEC[(method, path)]['transitions']} |"
        )

    lines += [
        "",
        "Error codes are the served document's own `x-error-codes` values for each",
        "status. Error bodies have the shape",
        "`{\"contract_version\": \"v1\", \"error\": {\"code\": \"...\", \"message\": \"...\"}}`",
        "(see `REACT_INTEGRATION.md` for handling rules).",
        "",
        "## Operations by availability",
        "",
    ]
    for tag in ("LIVE", "LIVE-EMPTY", "LIVE-NO-SCORE", "BLOCKED-AI", "BLOCKED-OP"):
        members = sorted(p for (m, p) in served if SPEC[(m, p)]["availability"] == tag)
        lines.append(f"### `{tag}` ({len(members)})")
        lines.append("")
        if tag == "LIVE":
            lines.append("Verified end to end by `scripts/http_smoke_test.py`:")
        elif tag == "LIVE-EMPTY":
            lines.append("Verified by the smoke test; the content is empty on a fresh database:")
        elif tag == "LIVE-NO-SCORE":
            lines.append(
                "Verified by the smoke test: the submission is accepted and persisted, "
                "and the response explicitly reports that no score was produced:"
            )
        elif tag == "BLOCKED-AI":
            lines.append(
                "Reachable and validated, but cannot be completed without real-model "
                "authority. Do not build UI that implies these succeed:"
            )
        else:
            lines.append(
                "Need the operator OCR worker (`backend/app/term1_c2_documents/"
                "WINDOWS_OCR_WORKER_RUNBOOK.md`). Without it the service fails closed "
                "with `worker_unavailable`:"
            )
        lines.append("")
        lines += [f"- `{p}`" for p in members]
        lines.append("")

    OUTPUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {OUTPUT.relative_to(DELIVERY.parents[1])}: {len(served)} operations documented")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
