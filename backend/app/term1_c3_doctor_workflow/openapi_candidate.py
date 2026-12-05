"""Proposed C3 OpenAPI composition, not served by the active application."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from .api import (
    OP_D1,
    OP_D2,
    OP_D3,
    OP_D4,
    OP_D5A1,
    OP_DOC8,
    OP_DOC9,
    OP_H2,
    OP_H3,
    OP_M1,
    OP_M2,
    OP_M3,
)

C3_OPERATIONS: tuple[tuple[str, str], ...] = tuple(
    sorted(
        (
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
                (
                    "/v1/doctor/assignments/{assignment_id}/assessments/{assessment_id}/"
                    "documents/{document_id}/acknowledge"
                ),
            ),
            # D5-A01 (additive): the authorized doctor scientific read.
            ("get", "/v1/doctor/assessments/{assessment_id}/scientific-read"),
        ),
        key=lambda item: (item[1], item[0]),
    )
)

_UUID = {"type": "string", "format": "uuid"}
_TIMESTAMP = {"type": "string", "format": "date-time"}
_CURSOR = {"type": ["string", "null"], "maxLength": 96}
_PAGE_QUERY = [
    {
        "name": "limit",
        "in": "query",
        "required": False,
        "schema": {"type": "integer", "minimum": 1, "maximum": 100, "default": 20},
    },
    {
        "name": "cursor",
        "in": "query",
        "required": False,
        "schema": {"type": "string", "maxLength": 96},
    },
]
_IDEM = {
    "name": "Idempotency-Key",
    "in": "header",
    "required": True,
    "schema": {
        "type": "string",
        "minLength": 1,
        "maxLength": 255,
        "pattern": "^[\\x21-\\x7e]+$",
    },
}


def _object(properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": required,
        "additionalProperties": False,
    }


def _envelope(properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return _object(
        {"contract_version": {"const": "v1"}, **properties},
        ["contract_version", *required],
    )


def _paged(item_schema: dict[str, Any]) -> dict[str, Any]:
    return _envelope(
        {"items": {"type": "array", "items": item_schema}, "next_cursor": _CURSOR},
        ["items", "next_cursor"],
    )


def _replayable(properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
    initial = _envelope(properties, required)
    replay = _envelope(
        {**properties, "idempotent_replay": {"const": True}},
        [*required, "idempotent_replay"],
    )
    return {"oneOf": [initial, replay]}


_MESSAGE_SCHEMA = _object(
    {
        "message_id": _UUID,
        "assessment_id": _UUID,
        "review_id": _UUID,
        "body": {"type": "string", "minLength": 1, "maxLength": 2000},
        "prescription_json": {"type": ["object", "null"]},
        "created_at": _TIMESTAMP,
        "notification_id": _UUID,
        "delivery_state": {"enum": ["PENDING", "DELIVERED", "READ"]},
        "notification_version": {"type": "integer", "minimum": 0, "maximum": 2},
        "read_at": {"type": ["string", "null"], "format": "date-time"},
    },
    [
        "message_id",
        "assessment_id",
        "review_id",
        "body",
        "prescription_json",
        "created_at",
        "notification_id",
        "delivery_state",
        "notification_version",
        "read_at",
    ],
)
_NOTIFICATION_SCHEMA = _object(
    {
        "notification_id": _UUID,
        "type": {"enum": ["FOLLOW_UP_AVAILABLE", "system_review_recorded"]},
        "message_id": {"type": ["string", "null"], "format": "uuid"},
        "delivery_state": {"enum": ["PENDING", "DELIVERED", "READ"]},
        "version": {"type": "integer", "minimum": 0, "maximum": 2},
        "created_at": _TIMESTAMP,
        "read_at": {"type": ["string", "null"], "format": "date-time"},
    },
    [
        "notification_id",
        "type",
        "message_id",
        "delivery_state",
        "version",
        "created_at",
        "read_at",
    ],
)
_HISTORY_ITEM = {
    "oneOf": [
        _object(
            {
                "kind": {"const": "ASSESSMENT"},
                "assessment_id": _UUID,
                "status": {"type": "string"},
                "review_state": {"type": "string"},
                "created_at": _TIMESTAMP,
            },
            ["kind", "assessment_id", "status", "review_state", "created_at"],
        ),
        _object(
            {
                "kind": {"const": "REVIEW"},
                "review_id": _UUID,
                "assessment_id": _UUID,
                "decision": {"type": "string"},
                "recorded_at": _TIMESTAMP,
            },
            ["kind", "review_id", "assessment_id", "decision", "recorded_at"],
        ),
        _object(
            {"kind": {"const": "MESSAGE"}, **_MESSAGE_SCHEMA["properties"]},
            ["kind", *_MESSAGE_SCHEMA["required"]],
        ),
        _object(
            {"kind": {"const": "NOTIFICATION"}, **_NOTIFICATION_SCHEMA["properties"]},
            ["kind", *_NOTIFICATION_SCHEMA["required"]],
        ),
        _object(
            {
                "kind": {"const": "ACKNOWLEDGEMENT"},
                "acknowledgement_id": _UUID,
                "assessment_id": _UUID,
                "document_id": _UUID,
                "binding_id": _UUID,
                "acknowledged_at": _TIMESTAMP,
            },
            [
                "kind",
                "acknowledgement_id",
                "assessment_id",
                "document_id",
                "binding_id",
                "acknowledged_at",
            ],
        ),
    ]
}

C3_SCHEMAS: dict[str, dict[str, Any]] = {
    "term1_c3_error": _envelope(
        {
            "error": _object(
                {"code": {"type": "string"}, "message": {"type": "string"}},
                ["code", "message"],
            )
        },
        ["error"],
    ),
    "term1_c3_d1_response": _paged(
        _object(
            {
                "assignment_id": _UUID,
                "patient_label": {
                    "type": "string",
                    "pattern": "^DEMO-SUBJECT-[A-F0-9]{8}$",
                },
                "active": {"const": True},
            },
            ["assignment_id", "patient_label", "active"],
        )
    ),
    "term1_c3_d2_response": _paged(
        _object(
            {
                "assessment_id": _UUID,
                "assignment_id": _UUID,
                "status": {"const": "PENDING_REVIEW"},
                "review_state": {"const": "NOT_REVIEWED"},
                "review_version": {"const": 0},
                "created_at": _TIMESTAMP,
            },
            [
                "assessment_id",
                "assignment_id",
                "status",
                "review_state",
                "review_version",
                "created_at",
            ],
        )
    ),
    # D5-A01: the authorized doctor scientific read. Deliberately expressed with
    # permissive inner schemas for the pass-through scientific payload and the
    # bilingual explanation documents: those are owned by
    # ``actual_integration.result_view`` and the pinned IBEE package
    # respectively, and duplicating their structure here would create a second
    # contract that could silently drift from the producers.
    "term1_c3_d5a1_response": _envelope(
        {
            "assessment_id": _UUID,
            "assignment_id": _UUID,
            "snapshot_id": _UUID,
            "snapshot_sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
            "status": {"type": "string"},
            "review_state": {"type": "string"},
            "review_version": {"type": "integer", "minimum": 0},
            "current_result_id": {"type": ["string", "null"], "format": "uuid"},
            "source_kind": {
                "enum": [
                    "synthetic_demo_patient_manual",
                    "synthetic_demo_ocr_confirmed",
                ]
            },
            "presentation_evidence_class": {
                "enum": ["AUTHORIZED_EDUCATIONAL_INFERENCE", "STATUS_ONLY"]
            },
            "values_are_fabricated": {"const": False},
            "research_output": {
                "type": ["object", "null"],
                "description": "actual_integration.result_view projected unchanged.",
            },
            "explanations": {
                "type": ["object", "null"],
                "description": "Pinned IBEE render per language ('en', 'ar-EG').",
            },
        },
        [
            "assessment_id",
            "assignment_id",
            "snapshot_id",
            "snapshot_sha256",
            "status",
            "review_state",
            "review_version",
            "current_result_id",
            "source_kind",
            "presentation_evidence_class",
            "values_are_fabricated",
            "research_output",
            "explanations",
        ],
    ),
    "term1_c3_d3_request": _envelope(
        {
            "expected_review_state": {"const": "NOT_REVIEWED"},
            "expected_review_version": {"const": 0},
            "decision": {"enum": ["ACCEPTED", "REJECTED", "REASSESSMENT_REQUESTED"]},
            "reason_code": {"type": "string", "maxLength": 64},
            "rationale": {"type": "string", "minLength": 1, "maxLength": 500},
        },
        [
            "expected_review_state",
            "expected_review_version",
            "decision",
            "reason_code",
            "rationale",
        ],
    ),
    "term1_c3_d3_response": _replayable(
        {
            "review_id": _UUID,
            "assessment_id": _UUID,
            "decision": {"enum": ["ACCEPTED", "REJECTED", "REASSESSMENT_REQUESTED"]},
            "reason_code": {"type": "string", "maxLength": 64},
            "effective_state": {
                "enum": ["ACCEPTED", "REJECTED", "REASSESSMENT_REQUESTED"]
            },
            "review_version": {"const": 1},
            # The durable assessment status after the review. It is
            # ``PENDING_REVIEW`` because the review transaction also performs the
            # schema-admitted INFERENCE_SUCCEEDED -> PENDING_REVIEW transition that
            # A1's completion deliberately leaves to C3.
            "status": {"enum": ["PENDING_REVIEW"]},
            "recorded_at": _TIMESTAMP,
        },
        [
            "review_id",
            "assessment_id",
            "decision",
            "reason_code",
            "effective_state",
            "review_version",
            "status",
            "recorded_at",
        ],
    ),
    "term1_c3_d4_request": _envelope(
        {
            "review_id": _UUID,
            "note": {"type": "string", "minLength": 1, "maxLength": 2000},
            "prescription_json": {
                "anyOf": [
                    {"type": "null"},
                    _object(
                        {
                            "kind": {"const": "EDUCATIONAL_DEMO"},
                            "items": {
                                "type": "array",
                                "minItems": 1,
                                "maxItems": 3,
                                "uniqueItems": True,
                                "items": {
                                    "enum": [
                                        "REVIEW_FABRICATED_REPORT",
                                        "PRACTICE_INPUT_COMPLETENESS",
                                        "DISCUSS_DEMO_LIMITATIONS",
                                        "PREPARE_DEMO_FOLLOW_UP_QUESTIONS",
                                    ]
                                },
                            },
                        },
                        ["kind", "items"],
                    ),
                ]
            },
        },
        ["review_id", "note", "prescription_json"],
    ),
    "term1_c3_d4_response": _replayable(
        {
            "message_id": _UUID,
            "notification_id": _UUID,
            "assessment_id": _UUID,
            "review_id": _UUID,
            "created_at": _TIMESTAMP,
        },
        ["message_id", "notification_id", "assessment_id", "review_id", "created_at"],
    ),
    "term1_c3_message": _MESSAGE_SCHEMA,
    "term1_c3_notification": _NOTIFICATION_SCHEMA,
    "term1_c3_m3_request": _envelope(
        {
            "expected_version": {
                "type": "integer",
                "minimum": 0,
                "maximum": 9007199254740991,
            }
        },
        ["expected_version"],
    ),
    "term1_c3_m3_response": _replayable(
        {
            "notification_id": _UUID,
            "delivery_state": {"const": "READ"},
            "version": {"type": "integer", "minimum": 1, "maximum": 2},
            "read_at": _TIMESTAMP,
        },
        ["notification_id", "delivery_state", "version", "read_at"],
    ),
    "term1_c3_history_item": _HISTORY_ITEM,
    "term1_c3_timeline_response": _paged(
        {"$ref": "#/components/schemas/term1_c3_history_item"}
    ),
    "term1_c3_doc9_request": _envelope(
        {
            "binding_id": _UUID,
            "extraction_id": {"type": ["string", "null"], "format": "uuid"},
            "extraction_version": {"type": ["integer", "null"], "minimum": 1},
        },
        ["binding_id", "extraction_id", "extraction_version"],
    ),
    "term1_c3_doc9_response": _replayable(
        {
            "acknowledgement_id": _UUID,
            "assignment_id": _UUID,
            "assessment_id": _UUID,
            "document_id": _UUID,
            "binding_id": _UUID,
            "extraction_id": {"type": ["string", "null"], "format": "uuid"},
            "extraction_version": {"type": ["integer", "null"]},
            "acknowledged_at": _TIMESTAMP,
        },
        [
            "acknowledgement_id",
            "assignment_id",
            "assessment_id",
            "document_id",
            "binding_id",
            "extraction_id",
            "extraction_version",
            "acknowledged_at",
        ],
    ),
}

_OPS: dict[tuple[str, str], dict[str, Any]] = {
    ("get", "/v1/doctor/assessments/{assessment_id}/scientific-read"): {
        "id": OP_D5A1,
        "summary": "Authorized doctor scientific read with bilingual explanations",
        "response": "term1_c3_d5a1_response",
    },
    ("get", "/v1/doctor/patients"): {
        "id": OP_D1,
        "summary": "List active assigned patients",
        "response": "term1_c3_d1_response",
        "page": True,
    },
    ("get", "/v1/doctor/assignments/{assignment_id}/assessments"): {
        "id": OP_D2,
        "summary": "List eligible assessments for review",
        "response": "term1_c3_d2_response",
        "page": True,
    },
    ("post", "/v1/assessments/{assessment_id}/reviews"): {
        "id": OP_D3,
        "summary": "Record one authorized assessment review",
        "request": "term1_c3_d3_request",
        "response": "term1_c3_d3_response",
        "status": "201",
        "idem": True,
    },
    ("post", "/v1/assessments/{assessment_id}/follow-up"): {
        "id": OP_D4,
        "summary": "Create one educational doctor-authored follow-up",
        "request": "term1_c3_d4_request",
        "response": "term1_c3_d4_response",
        "status": "201",
        "idem": True,
    },
    ("get", "/v1/me/messages"): {
        "id": OP_M1,
        "summary": "List the patient's own messages",
        "response": "term1_c3_timeline_response",
        "page": True,
        "item": "term1_c3_message",
    },
    ("get", "/v1/me/notifications"): {
        "id": OP_M2,
        "summary": "List the patient's own notifications",
        "response": "term1_c3_timeline_response",
        "page": True,
        "item": "term1_c3_notification",
    },
    ("post", "/v1/me/notifications/{notification_id}/read"): {
        "id": OP_M3,
        "summary": "Mark an owned notification read with version CAS",
        "request": "term1_c3_m3_request",
        "response": "term1_c3_m3_response",
        "idem": True,
    },
    ("get", "/v1/me/history"): {
        "id": OP_H2,
        "summary": "Read patient-owned longitudinal history",
        "response": "term1_c3_timeline_response",
        "page": True,
    },
    ("get", "/v1/doctor/assignments/{assignment_id}/history"): {
        "id": OP_H3,
        "summary": "Read history for one active assignment",
        "response": "term1_c3_timeline_response",
        "page": True,
    },
    ("get", "/v1/doctor/assignments/{assignment_id}/documents/{document_id}/content"): {
        "id": OP_DOC8,
        "summary": "Download an authorized bound document",
        "binary": True,
    },
    (
        "post",
        "/v1/doctor/assignments/{assignment_id}/assessments/{assessment_id}/documents/{document_id}/acknowledge",
    ): {
        "id": OP_DOC9,
        "summary": "Acknowledge an exactly bound document",
        "request": "term1_c3_doc9_request",
        "response": "term1_c3_doc9_response",
        "idem": True,
    },
}


def _path_parameters(path: str) -> list[dict[str, Any]]:
    return [
        {
            "name": segment[1:-1],
            "in": "path",
            "required": True,
            "schema": deepcopy(_UUID),
        }
        for segment in path.split("/")
        if segment.startswith("{") and segment.endswith("}")
    ]


def merge_c3_openapi(document: dict[str, Any]) -> dict[str, Any]:
    """Return a composed candidate OpenAPI document without mutating the input."""
    rendered = deepcopy(document)
    paths = rendered.setdefault("paths", {})
    schemas = rendered.setdefault("components", {}).setdefault("schemas", {})
    schemas.update(deepcopy(C3_SCHEMAS))
    for (method, path), definition in _OPS.items():
        operation: dict[str, Any] = {
            "operationId": f"{method}_{path.strip('/').replace('/', '_').replace('{', '').replace('}', '')}",
            "tags": ["term1-c3-candidate"],
            "summary": definition["summary"],
            "x-term1-stage": "C3-CANDIDATE",
            "x-op-id": definition["id"],
            "parameters": _path_parameters(path),
            "responses": {},
        }
        if definition.get("page"):
            operation["parameters"].extend(deepcopy(_PAGE_QUERY))
        if definition.get("idem"):
            operation["parameters"].append(deepcopy(_IDEM))
        if definition.get("request"):
            operation["requestBody"] = {
                "required": True,
                "content": {
                    "application/json": {
                        "schema": {
                            "$ref": f"#/components/schemas/{definition['request']}"
                        }
                    }
                },
            }
        if definition.get("binary"):
            success = {
                "description": "Verified document bytes; digest checked before response headers.",
                "content": {
                    "application/pdf": {
                        "schema": {"type": "string", "format": "binary"}
                    },
                    "image/png": {"schema": {"type": "string", "format": "binary"}},
                    "image/jpeg": {"schema": {"type": "string", "format": "binary"}},
                },
            }
        else:
            response_schema = definition["response"]
            if definition.get("item"):
                schemas[response_schema] = _paged(
                    {"$ref": f"#/components/schemas/{definition['item']}"}
                )
            success = {
                "description": "Success.",
                "content": {
                    "application/json": {
                        "schema": {"$ref": f"#/components/schemas/{response_schema}"}
                    }
                },
            }
        operation["responses"][definition.get("status", "200")] = success
        operation["responses"].update(
            {
                status: {
                    "description": "C3 candidate error.",
                    "content": {
                        "application/json": {
                            "schema": {"$ref": "#/components/schemas/term1_c3_error"}
                        }
                    },
                }
                for status in ("400", "401", "403", "404", "409", "422", "500", "503")
            }
        )
        paths.setdefault(path, {})[method] = operation
    rendered.setdefault("tags", []).append(
        {
            "name": "term1-c3-candidate",
            "description": (
                "Unratified C3 integration candidate. SAFE_SCOPE denies result "
                "publication; no AI activation, score display, or clinical claim."
            ),
        }
    )
    return rendered


__all__ = ["C3_OPERATIONS", "C3_SCHEMAS", "merge_c3_openapi"]
