"""Strict request and value validation for the C3 candidate operations."""

from __future__ import annotations

import json
import re
import uuid
from collections.abc import Mapping
from typing import Any

from . import constants as C
from .errors import fail

_IDEMPOTENCY_KEY_RE = re.compile(r"^[\x21-\x7e]{1,255}$")
_PATIENT_LABEL_RE = re.compile(r"^DEMO-SUBJECT-[A-F0-9]{8}$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_ALLOWED_RATIONALE_CONTROLS = frozenset({"\n", "\r", "\t"})


def canonical_json(value: Any) -> str:
    try:
        return json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
    except (TypeError, ValueError, UnicodeError, RecursionError) as error:
        raise ValueError("value is not canonical JSON") from error


def canonical_sha256(value: Any) -> str:
    import hashlib

    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def require_mapping(
    value: Any, *, allowed: set[str], required: set[str]
) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or set(value) - allowed or required - set(value):
        fail("malformed_request")
    return value


def require_uuid(value: Any, *, field: str = "id") -> str:
    if not isinstance(value, str):
        fail("malformed_request")
    try:
        parsed = uuid.UUID(value)
    except (ValueError, AttributeError, TypeError):
        fail("malformed_request")
    if str(parsed) != value:
        fail("malformed_request")
    return value


def require_idempotency_key(value: Any) -> str:
    if not isinstance(value, str) or not _IDEMPOTENCY_KEY_RE.fullmatch(value):
        fail("idempotency_key_required")
    return value


def parse_page(limit_raw: str | None, cursor_raw: str | None) -> tuple[int, str | None]:
    if limit_raw is None:
        limit = C.DEFAULT_PAGE_SIZE
    elif not isinstance(limit_raw, str) or not re.fullmatch(r"[0-9]{1,3}", limit_raw):
        fail("malformed_request")
    else:
        limit = int(limit_raw)
        if not 1 <= limit <= C.MAX_PAGE_SIZE:
            fail("malformed_request")

    if cursor_raw is not None and (
        not isinstance(cursor_raw, str)
        or not cursor_raw
        or len(cursor_raw) > C.MAX_CURSOR_LENGTH
    ):
        fail("malformed_request")
    return limit, cursor_raw


def validate_review_body(value: Any) -> dict[str, Any]:
    allowed = {
        "contract_version",
        "expected_review_state",
        "expected_review_version",
        "decision",
        "reason_code",
        "rationale",
    }
    body = require_mapping(value, allowed=allowed, required=allowed)
    if body["contract_version"] != C.CONTRACT_VERSION:
        fail("malformed_request")
    expected_state = body["expected_review_state"]
    expected_version = body["expected_review_version"]
    decision = body["decision"]
    reason_code = body["reason_code"]
    rationale = body["rationale"]
    if expected_state not in C.REVIEW_STATES:
        fail("validation_failed")
    if isinstance(expected_version, bool) or not isinstance(expected_version, int):
        fail("validation_failed")
    if not 0 <= expected_version <= 1:
        fail("validation_failed")
    if decision not in C.REVIEW_DECISIONS:
        fail("validation_failed")
    if (
        not isinstance(reason_code, str)
        or reason_code not in C.REASON_CODES_BY_DECISION[decision]
    ):
        fail("validation_failed")
    if not _bounded_text(rationale, maximum=500, allow_empty=False):
        fail("validation_failed")
    return dict(body)


def validate_follow_up_body(value: Any) -> dict[str, Any]:
    allowed = {"contract_version", "review_id", "note", "prescription_json"}
    body = require_mapping(value, allowed=allowed, required=allowed)
    if body["contract_version"] != C.CONTRACT_VERSION:
        fail("malformed_request")
    require_uuid(body["review_id"], field="review_id")
    if not _bounded_text(body["note"], maximum=2000, allow_empty=False):
        fail("validation_failed")
    prescription = body["prescription_json"]
    if prescription is not None:
        if not isinstance(prescription, Mapping) or set(prescription) != {
            "kind",
            "items",
        }:
            fail("validation_failed")
        if prescription.get("kind") != C.EDUCATIONAL_DEMO_KIND:
            fail("validation_failed")
        items = prescription.get("items")
        if not isinstance(items, list) or not 1 <= len(items) <= 3:
            fail("validation_failed")
        if any(
            not isinstance(item, str) or item not in C.EDUCATIONAL_DEMO_ITEMS
            for item in items
        ):
            fail("validation_failed")
        if len(set(items)) != len(items):
            fail("validation_failed")
        try:
            encoded = canonical_json(dict(prescription)).encode("utf-8")
        except (TypeError, ValueError, UnicodeError):
            fail("validation_failed")
        if len(encoded) > 2048:
            fail("validation_failed")
        body["prescription_json"] = {
            "kind": C.EDUCATIONAL_DEMO_KIND,
            "items": list(items),
        }
    return dict(body)


def validate_mark_read_body(value: Any) -> dict[str, Any]:
    allowed = {"contract_version", "expected_version"}
    body = require_mapping(value, allowed=allowed, required=allowed)
    if body["contract_version"] != C.CONTRACT_VERSION:
        fail("malformed_request")
    version = body["expected_version"]
    if (
        isinstance(version, bool)
        or not isinstance(version, int)
        or not 0 <= version <= 2**53 - 1
    ):
        fail("validation_failed")
    return dict(body)


def validate_acknowledgement_body(value: Any) -> dict[str, Any]:
    allowed = {"contract_version", "binding_id", "extraction_id", "extraction_version"}
    body = require_mapping(value, allowed=allowed, required=allowed)
    if body["contract_version"] != C.CONTRACT_VERSION:
        fail("malformed_request")
    require_uuid(body["binding_id"], field="binding_id")
    extraction_id = body["extraction_id"]
    extraction_version = body["extraction_version"]
    if extraction_id is None and extraction_version is None:
        pass
    elif extraction_id is None or extraction_version is None:
        fail("malformed_request")
    else:
        require_uuid(extraction_id, field="extraction_id")
        if isinstance(extraction_version, bool) or not isinstance(
            extraction_version, int
        ):
            fail("malformed_request")
        if extraction_version < 1:
            fail("malformed_request")
    return dict(body)


def is_canonical_sha256(value: Any) -> bool:
    return isinstance(value, str) and bool(_SHA256_RE.fullmatch(value))


def is_synthetic_patient_label(value: Any) -> bool:
    return isinstance(value, str) and bool(_PATIENT_LABEL_RE.fullmatch(value))


def safe_filename(value: Any) -> str:
    if not isinstance(value, str):
        return "document"
    basename = value.replace("\\", "/").split("/")[-1]
    sanitized = re.sub(r"[^A-Za-z0-9._-]", "_", basename).strip("._")
    if not sanitized:
        sanitized = "document"
    return sanitized[:128]


def _bounded_text(value: Any, *, maximum: int, allow_empty: bool) -> bool:
    if not isinstance(value, str) or len(value) > maximum:
        return False
    if not allow_empty and not value.strip():
        return False
    try:
        value.encode("utf-8", errors="strict")
    except UnicodeError:
        return False
    return not any(
        (ord(char) < 0x20 and char not in _ALLOWED_RATIONALE_CONTROLS)
        or 0x7F <= ord(char) <= 0x9F
        for char in value
    )
