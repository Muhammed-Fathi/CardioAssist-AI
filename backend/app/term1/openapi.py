"""Deterministic composition of the single served OpenAPI document.

``shared/contracts/openapi.yaml`` remains byte-for-byte unchanged, keeps its two
legacy operations, and stays the legacy contract of record. The served document
at ``/openapi.json`` is composed here from the C1 contract source modules under
``shared/contracts/term1/`` (``paths-auth.yaml``, ``paths-admin.yaml``,
``paths-enrollment.yaml``, ``paths-patient.yaml``) together with the
operation-specific JSON Schemas under ``shared/contracts/term1/schemas/``.

Composition is canonical: every served C1/C2 operation, its authenticated /
idempotent flags, and its request / response schema references are derived from
the modular YAML source — not re-declared in code — so the served contract
cannot drift from the contract source without a test failure.

``Authorization`` and ``Idempotency-Key`` are declared as ``in: header``
parameters — never as body fields.

One intentional difference from the legacy-only document: Starlette/FastAPI adds
a ``422`` validation response to the generated paths. The legacy two operations
therefore declare ``422`` here too, so the served contract states the same
status catalogue the handlers already implement. The legacy *file* is untouched.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

from . import constants

TERM1_DIR = Path(__file__).resolve().parents[3] / "shared" / "contracts" / "term1"

LEGACY_OPERATIONS: tuple[tuple[str, str], ...] = (
    ("post", "/v1/predictions/cad-tabular"),
    ("post", "/v1/monitoring/observations"),
)


def _load_modules(pattern: str) -> list[dict[str, Any]]:
    """Load every contract module matching ``pattern`` as machine-readable YAML."""
    modules = []
    for path in sorted(TERM1_DIR.glob(pattern)):
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        assert isinstance(data, dict), f"{path.name} is not a YAML mapping"
        assert "operations" in data, f"{path.name} has no operations inventory"
        modules.append(data)
    return modules


def _load_path_modules() -> list[dict[str, Any]]:
    """Load every C1 ``paths-*.yaml`` contract module (frozen C1 source)."""
    return _load_modules("paths-*.yaml")


def _load_c2_path_modules() -> list[dict[str, Any]]:
    """Load the integrated C2 contract modules (assessment and documents).

    The shared boundary composes every ``c2-paths-*.yaml`` module without
    duplicating operation inventories in application code.
    """
    return _load_modules("c2-paths-*.yaml")


def _collect_operations(modules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    ops: list[dict[str, Any]] = []
    for data in modules:
        for op in data["operations"]:
            assert isinstance(op["method"], str), op
            assert isinstance(op["path"], str), op
            assert isinstance(op["authenticated"], bool), op
            assert isinstance(op["idempotent"], bool), op
            ops.append(op)
    ops.sort(key=lambda op: (op["path"], op["method"].lower()))
    return ops


def _contract_operations() -> list[dict[str, Any]]:
    """Return every declared C1 operation in deterministic (path, method) order."""
    return _collect_operations(_load_path_modules())


def _c2_operations() -> list[dict[str, Any]]:
    """Return every declared C2 operation in deterministic (path, method) order."""
    return _collect_operations(_load_c2_path_modules())


# Canonical C1 operation inventory, derived from the modular YAML source.
# Each entry is (method, path), matching the order used by the served document.
C1_OPERATIONS: tuple[tuple[str, str], ...] = tuple(
    (op["method"].lower(), op["path"]) for op in _contract_operations()
)

# Canonical C2 operation inventory (five core assessment operations plus the
# seven integrated Track 2 document/OCR operations).
C2_OPERATIONS: tuple[tuple[str, str], ...] = tuple(
    (op["method"].lower(), op["path"]) for op in _c2_operations()
)

# Canonical C3 operation inventory: the eleven reviewed doctor-workflow
# operations plus the single D5-A01 additive doctor scientific read. Kept as a
# literal here rather than imported from the C3 candidate,
# because that module imports ``term1.api`` (which imports this module) - a
# module-level import would be a cycle. ``tests/backend/c3`` asserts the two
# inventories are identical, so they cannot drift silently.
C3_OPERATIONS: tuple[tuple[str, str], ...] = (
    ("get", "/v1/doctor/patients"),
    ("get", "/v1/doctor/assignments/{assignment_id}/assessments"),
    ("post", "/v1/assessments/{assessment_id}/reviews"),
    ("post", "/v1/assessments/{assessment_id}/follow-up"),
    ("get", "/v1/me/messages"),
    ("get", "/v1/me/notifications"),
    ("post", "/v1/me/notifications/{notification_id}/read"),
    ("get", "/v1/me/history"),
    ("get", "/v1/doctor/assignments/{assignment_id}/history"),
    (
        "get",
        "/v1/doctor/assignments/{assignment_id}/documents/{document_id}/content",
    ),
    (
        "post",
        "/v1/doctor/assignments/{assignment_id}/assessments/{assessment_id}"
        "/documents/{document_id}/acknowledge",
    ),
    # D5-A01 (additive): the authorized doctor scientific read. It opens no new
    # scientific producer — it reads ``actual_integration.result_view`` through
    # the accepted activation gate — and exposes no patient display.
    ("get", "/v1/doctor/assessments/{assessment_id}/scientific-read"),
)


# Every served method/path, as an explicit allowlist (GET and PATCH are separate
# operations). No additional operation may be served. On the unified candidate
# this is the 34 accepted C1/C2 operations plus the twelve C3 operations.
SERVED_OPERATIONS: tuple[tuple[str, str], ...] = tuple(
    sorted(
        LEGACY_OPERATIONS + C1_OPERATIONS + C2_OPERATIONS + C3_OPERATIONS,
        key=lambda item: (item[1], item[0]),
    )
)

# Per-operation header requirements, derived from the YAML flags.
AUTHENTICATED_C1: frozenset[str] = frozenset(
    path for op in _contract_operations() if op["authenticated"] for path in {op["path"]}
)
IDEMPOTENT_C1: frozenset[str] = frozenset(
    path for op in _contract_operations() if op["idempotent"] for path in {op["path"]}
)
AUTHENTICATED_C2: frozenset[str] = frozenset(
    path for op in _c2_operations() if op["authenticated"] for path in {op["path"]}
)
IDEMPOTENT_C2: frozenset[str] = frozenset(
    path for op in _c2_operations() if op["idempotent"] for path in {op["path"]}
)

# Union helpers used by the API layer for header requirements.
AUTHENTICATED_PATHS: frozenset[str] = AUTHENTICATED_C1 | AUTHENTICATED_C2
IDEMPOTENT_PATHS: frozenset[str] = IDEMPOTENT_C1 | IDEMPOTENT_C2


# ---------------------------------------------------------------------------
# Operation -> JSON Schema mapping (operation-specific request / response).
# Derived from the modular YAML source bindings; keys are (method, path).
# ---------------------------------------------------------------------------


def _schema_filename(operation_id: str, kind: str) -> str:
    return f"term1_{operation_id.lower()}_{kind}.schema.json"


def _build_op_schemas() -> dict[tuple[str, str], dict[str, str | None]]:
    """Build the request/response schema binding from each YAML operation.

    Falls back to the conventional ``term1_<opid>_<kind>.schema.json`` name when
    a YAML binding is omitted, so the map always covers every C1 and C2
    operation.
    """
    mapping: dict[tuple[str, str], dict[str, str | None]] = {}
    for op in _contract_operations() + _c2_operations():
        key = (op["method"].lower(), op["path"])
        op_id = op["id"]
        request = op.get("request", {}) or {}
        responses = op.get("responses", []) or []
        success_entry = next(
            (r for r in responses if str(r.get("status", "")).startswith("2")), {}
        )
        mapping[key] = {
            "request": request.get("request_schema")
            or (_schema_filename(op_id, "request") if request.get("body") == "required" else None),
            "response": success_entry.get("response_schema")
            or (None if op.get("binary") else _schema_filename(op_id, "response")),
        }
    return mapping


OP_SCHEMAS: dict[tuple[str, str], dict[str, str | None]] = _build_op_schemas()

# Sanity check: every declared C1 and C2 operation has a schema binding.
assert set(OP_SCHEMAS) == {
    (op["method"].lower(), op["path"])
    for op in _contract_operations() + _c2_operations()
}, "OP_SCHEMAS does not cover every C1/C2 operation"

def _load_c1_schemas() -> dict[str, dict[str, Any]]:
    """Load every operation-specific C1 JSON Schema from disk."""
    schemas: dict[str, dict[str, Any]] = {}
    for path in sorted((TERM1_DIR / "schemas").glob("*.json")):
        document = json.loads(path.read_text(encoding="utf-8"))
        schemas[path.name] = document
    return schemas


C1_SCHEMAS: dict[str, dict[str, Any]] = _load_c1_schemas()


def _c1_registry() -> Registry:
    """Reference registry resolving every C1 schema's $ref to term1_common."""
    resources = []
    for name, document in C1_SCHEMAS.items():
        resource = Resource.from_contents(document, default_specification=DRAFT202012)
        resources.append((document["$id"], resource))
        resources.append(((TERM1_DIR / "schemas" / name).as_uri(), resource))
    return Registry().with_resources(resources)


C1_REGISTRY: Registry = _c1_registry()


def c1_request_validator(schema_name: str) -> Draft202012Validator:
    """A validator for a C1 request schema, resolving its $defs refs locally."""
    return Draft202012Validator(
        C1_SCHEMAS[schema_name],
        registry=C1_REGISTRY,
        format_checker=Draft202012Validator.FORMAT_CHECKER,
    )


def c1_response_validator(schema_name: str) -> Draft202012Validator:
    """A validator for a C1 response schema, resolving its $defs refs locally."""
    return Draft202012Validator(
        C1_SCHEMAS[schema_name],
        registry=C1_REGISTRY,
        format_checker=Draft202012Validator.FORMAT_CHECKER,
    )


def _operation_object(
    method: str,
    path: str,
    contract_version: str,
    authenticated: bool,
    idempotent: bool,
) -> dict[str, Any]:
    op = next(
        (o for o in _contract_operations()
         if o["method"].lower() == method and o["path"] == path),
        None,
    )
    stage = "C1"
    if op is None:
        op = next(
            o for o in _c2_operations()
            if o["method"].lower() == method and o["path"] == path
        )
        stage = "C2"
    operation_id = op["id"]
    request = op.get("request", {}) or {}
    body_presence = str(request.get("body", "absent")).lower()
    request_schema = request.get("request_schema")
    response_schema = op.get("responses", [{}])[0].get("response_schema")

    operation: dict[str, Any] = {
        "operationId": f"{method}_{path.strip('/').replace('/', '_').replace('{', '').replace('}', '')}",
        "tags": [f"term1-{stage.lower()}"],
        "summary": op.get("summary") or f"{stage} {method.upper()} {path}",
        "x-term1-stage": stage,
        "x-op-id": operation_id,
    }
    parameters: list[dict[str, Any]] = []
    for segment in path.split("/"):
        if segment.startswith("{") and segment.endswith("}"):
            parameters.append(
                {
                    "name": segment[1:-1],
                    "in": "path",
                    "required": True,
                    "schema": {"type": "string", "minLength": 1, "maxLength": 64},
                }
            )
    for query in op.get("query_parameters", []) or []:
        entry: dict[str, Any] = {
            "name": query["name"],
            "in": "query",
            "required": bool(query.get("required", False)),
            "schema": query.get("schema", {"type": "string"}),
        }
        if query.get("description"):
            entry["description"] = query["description"]
        parameters.append(entry)
    for name, query in (request.get("query", {}) or {}).items():
        if "min" in query or "max" in query:
            schema: dict[str, Any] = {"type": "integer"}
            if "min" in query:
                schema["minimum"] = query["min"]
            if "max" in query:
                schema["maximum"] = query["max"]
            if "default" in query:
                schema["default"] = query["default"]
        else:
            schema = {"type": query.get("type", "string")}
        parameters.append({
            "name": name,
            "in": "query",
            "required": not bool(query.get("optional", False)),
            "schema": schema,
        })
    if authenticated:
        parameters.append(
            {
                "name": "Authorization",
                "in": "header",
                "required": True,
                "description": "Bearer session token issued by POST /v1/auth/login.",
                "schema": {"type": "string", "pattern": "^Bearer [A-Za-z0-9_-]{43}$"},
            }
        )
    if idempotent:
        parameters.append(
            {
                "name": "Idempotency-Key",
                "in": "header",
                "required": True,
                "description": (
                    "Client-supplied replay key, scoped to the authenticated actor, "
                    "the operation and the target resource (24 h TTL)."
                ),
                "schema": {"type": "string", "minLength": 1, "maxLength": 255},
            }
        )
    operation["parameters"] = sorted(parameters, key=lambda item: (item["in"], item["name"]))

    # Bearer security requirement for authenticated operations (reconciled
    # header-based bearer definition, not a body field).
    if authenticated:
        operation["security"] = [{"bearerAuth": []}]

    # Request body presence, encoding and schema come from the module. DOC1 is
    # multipart with three closed text fields and one bounded binary file part;
    # JSON S1/DOC7 bodies reference their committed JSON Schemas.
    if op.get("content_type") == "multipart/form-data":
        form_fields = request.get("form_fields", {})
        properties = {
            name: copy.deepcopy(spec) for name, spec in form_fields.items()
        }
        file_part = request.get("file_part", "file")
        properties[file_part] = {"type": "string", "format": "binary"}
        operation["requestBody"] = {
            "required": True,
            "content": {
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "required": [*form_fields, file_part],
                        "additionalProperties": False,
                        "properties": properties,
                    }
                }
            },
            "x-raw-body-cap-bytes": request.get("raw_body_cap_bytes"),
            "x-file-cap-bytes": request.get("file_cap_bytes"),
        }
    elif body_presence == "required" and request_schema:
        operation["requestBody"] = {
            "required": True,
            "content": {
                "application/json": {
                    "schema": {"$ref": f"#/components/schemas/{request_schema}"}
                }
            },
        }
    elif body_presence == "optional" and request_schema:
        operation["requestBody"] = {
            "required": False,
            "content": {
                "application/json": {
                    "schema": {"$ref": f"#/components/schemas/{request_schema}"}
                }
            },
        }

    # Success status and schema come from the first (2xx) response declared in YAML.
    responses = op.get("responses", []) or []
    success_entry = next((r for r in responses if str(r.get("status", "")).startswith("2")), None)
    success_status = str(success_entry.get("status", "200")) if success_entry else "200"
    if op.get("binary"):
        success_content = {
            media_type: {"schema": {"type": "string", "format": "binary"}}
            for media_type in success_entry.get("media_types", [])
        }
    else:
        success_content = {
            "application/json": {
                "schema": {
                    "$ref": f"#/components/schemas/{success_entry.get('response_schema') or response_schema or 'term1_error.schema.json'}"
                }
            }
        }
    operation["responses"] = {
        success_status: {
            "description": success_entry.get("description", "Success."),
            "content": success_content,
        }
    }
    # Error statuses come from the remaining (non-2xx) responses declared in YAML.
    # The closed-catalogue codes each status may carry are carried across from the
    # contract source as the `x-error-codes` vendor extension, so the served
    # document, the conformance tests and errors.yaml cannot drift apart.
    for entry in responses:
        status = str(entry.get("status", ""))
        if status.startswith("2"):
            continue
        served: dict[str, Any] = {
            "description": entry.get("description", "C1 error."),
            "content": {
                "application/json": {
                    "schema": {
                        "$ref": f"#/components/schemas/{entry.get('response_schema') or 'term1_error.schema.json'}"
                    }
                }
            },
        }
        error_codes = [str(code) for code in entry.get("codes", []) or []]
        if error_codes:
            served["x-error-codes"] = error_codes
        operation["responses"][status] = served
    return operation


def _c1_components() -> dict[str, Any]:
    """Component schemas for the composed document: every inline C1 schema
    (operation-specific request/response schemas plus the shared error
    envelope). All are fully inline ($defs-free) so each reference resolves
    inside the served OpenAPI document."""
    return dict(C1_SCHEMAS)


def compose_openapi(contracts) -> Any:
    """Return a callable producing the composed served document.

    C1 paths and their schemas are composed from the modular YAML source under
    ``shared/contracts/term1/``; the legacy bundled document supplies the two
    legacy operations.
    """
    legacy_renderer = contracts.bundled_openapi

    def render() -> dict[str, Any]:
        document = legacy_renderer()
        paths = document.setdefault("paths", {})
        for _method, path in LEGACY_OPERATIONS:
            operation = paths[path]["post"]
            operation.setdefault("responses", {})
            # The served catalogue states 422 for every operation (see module docstring).
            operation["responses"].setdefault(
                "422",
                {
                    "description": "Optional-null / validation response (M1a.2).",
                    "content": {
                        "application/json": {
                            "schema": {
                                "$ref": "#/components/schemas/common.schema.json#/$defs/ErrorResponse"
                            }
                        }
                    },
                },
            )
        for op in _contract_operations() + _c2_operations():
            method = op["method"].lower()
            path = op["path"]
            paths.setdefault(path, {})[method] = _operation_object(
                method,
                path,
                "v1",
                op["authenticated"],
                op["idempotent"],
            )

        schemas = document.setdefault("components", {}).setdefault("schemas", {})
        schemas.update(_c1_components())
        # Reconciled bearer-security definition: Authorization is a header, never
        # a body field. Declared once and referenced by authenticated operations.
        components = document.setdefault("components", {})
        components.setdefault(
            "securitySchemes",
            {},
        )["bearerAuth"] = {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "session",
            "description": "Bearer session token issued by POST /v1/auth/login.",
        }
        document["security"] = [{"bearerAuth": []}]
        document.setdefault("tags", []).append(
            {
                "name": "term1-c1",
                "description": (
                    "Term 1 C1 — authentication, verified enrollment and durable "
                    "identity workflows. Synthetic demo data only; patient score "
                    "display remains NOT AUTHORIZED (Decision B pending)."
                ),
            }
        )
        if C2_OPERATIONS:
            document.setdefault("tags", []).append(
                {
                    "name": "term1-c2",
                    "description": (
                    "Term 1 C2 — clinical intake, canonical assessment "
                    "snapshots, fabricated document intake and genuine local OCR. "
                    "SAFE_SCOPE: zero artifact access, zero inference dispatch, "
                    "zero result rows, zero mock fallback, no patient scores, "
                    "and no OCR-to-inference path (A1/A2/A3/B pending)."
                    ),
                }
            )
        return document

    return render


# ---------------------------------------------------------------------------
# Error catalogue (closed, 63 codes: 37 C1 + 26 additive C2) — kept consistent
# with backend/app/term1/errors.py::ERROR_CATALOGUE and
# shared/contracts/term1/errors.yaml.
# ---------------------------------------------------------------------------

ERROR_CODES: dict[str, list[str]] = {
    "400": ["malformed_request", "idempotency_key_required"],
    "401": [
        "invalid_credentials",
        "authentication_required",
        "invalid_session",
        "invalid_invitation",
    ],
    "403": [
        "forbidden",
        "password_change_required",
        "identity_key_change_unsupported",
        "admin_clinical_content_forbidden",
        "consent_required",
        "ocr_inference_not_authorized",
    ],
    "404": [
        "not_found",
        "account_not_found",
        "visit_not_found",
        "invitation_not_found",
        "assignment_not_found",
        "consent_not_found",
        "health_profile_not_found",
        "assessment_not_found",
        "document_not_found",
        "extraction_not_found",
    ],
    "409": [
        "account_registration_unavailable",
        "account_status_conflict",
        "last_administrator_protected",
        "role_profile_mismatch",
        "identity_key_material_mismatch",
        "identity_key_replacement_unsupported",
        "invitation_already_active",
        "invitation_attempts_exhausted",
        "subject_identity_conflict",
        "assignment_already_revoked",
        "idempotency_key_conflict",
        "idempotency_scope_conflict",
        "secret_not_redisclosable",
        "concurrency_conflict",
        "health_profile_superseded",
        "document_not_confirmed",
        "document_integrity_mismatch",
        "document_limit_reached",
        "extraction_already_confirmed",
        "extraction_version_conflict",
        "stale_attempt_fenced",
    ],
    "413": ["payload_too_large"],
    "415": ["unsupported_media_type"],
    "422": [
        "validation_failed",
        "password_policy_violation",
        "password_unchanged",
        "ocr_source_not_acceptable",
        "invalid_attestation",
        "invalid_demo_identifier",
        "active_pdf_content_rejected",
        "health_profile_incomplete",
        "invalid_document_content",
        "invalid_panel_input",
        "missing_mandatory_attachment",
        "missing_reason_mismatch",
        "prohibited_clinical_field",
        "provenance_relabeling_forbidden",
        "unsupported_template_for_intake",
    ],
    "429": ["rate_limited"],
    "500": ["internal_error"],
    "503": ["identity_key_configuration_error", "worker_unavailable"],
}

# Expose per-operation request schema filename (or None) for runtime validation
# in backend/app/term1/api.py (C1-R01 runtime enforcement).
OP_REQUEST_SCHEMA: dict[tuple[str, str], str | None] = {
    key: value["request"] for key, value in OP_SCHEMAS.items()
}
