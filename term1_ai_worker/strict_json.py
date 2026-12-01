"""Shared strict-JSON helpers for proposed A1 conditional evidence interfaces.

These helpers exist for the synthetic-verified, fail-closed A1.2 conditional
architecture. They are not an authorization boundary: accepting a document here
never ratifies it, never proves historical facts, and never authorizes loading,
inference, persistence or publication. Every caller must still establish trusted
custody, exact bundle identity, authentication and the separately ratified
route before any artifact bytes reach a deserializer.
"""
from __future__ import annotations

import json
import re

HEX = re.compile(r'[0-9a-f]{64}\Z')
KEY_ID16 = re.compile(r'[0-9a-f]{16}\Z')
COMMIT = re.compile(r'[0-9a-f]{40}\Z')
UUID4 = re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}\Z')
PRINTABLE_ASCII = re.compile(r'[\x20-\x7e]+\Z')
# RFC 3339 UTC with a literal Z suffix, e.g. 2026-12-01T02:48:13Z
RFC3339_UTC = re.compile(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z\Z')
BUNDLE_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{1,127}\Z')
VERSION = re.compile(r'[A-Za-z0-9][A-Za-z0-9._+!-]{0,63}\Z')


class StrictJsonRefusal(ValueError):
    """Raised when a candidate document violates a strict bound or shape."""


def unique_pairs_hook(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise StrictJsonRefusal('duplicate_json_key')
        obj[key] = value
    return obj


def reject_constant(_value):
    raise StrictJsonRefusal('nonfinite_json')


def bounded_json_object(raw, *, max_bytes, refusal_code):
    """Decode a bounded UTF-8 JSON object; reject duplicates/nonfinite/non-dict."""
    if type(raw) is not bytes or not 0 < len(raw) <= max_bytes:
        raise StrictJsonRefusal(refusal_code)
    try:
        value = json.loads(raw.decode('utf-8'),
                           object_pairs_hook=unique_pairs_hook,
                           parse_constant=reject_constant)
    except StrictJsonRefusal as exc:
        if exc.args and exc.args[0] in ('duplicate_json_key', 'nonfinite_json'):
            raise StrictJsonRefusal(refusal_code) from None
        raise StrictJsonRefusal(refusal_code) from None
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise StrictJsonRefusal(refusal_code) from None
    if type(value) is not dict:
        raise StrictJsonRefusal(refusal_code)
    return value


def canonical_json(obj):
    """Deterministic canonical serialization used for HMAC domains."""
    return json.dumps(obj, sort_keys=True, separators=(',', ':'),
                      ensure_ascii=True, allow_nan=False).encode('utf-8')


def require_closed_keys(value, expected, refusal_code):
    if type(value) is not dict or set(value) != set(expected):
        raise StrictJsonRefusal(refusal_code)
    return value


def require_exact(value, literal, refusal_code):
    if value != literal or type(value) is not type(literal):
        raise StrictJsonRefusal(refusal_code)
    return value


def require_hex64(value, refusal_code):
    if type(value) is not str or not HEX.fullmatch(value):
        raise StrictJsonRefusal(refusal_code)
    return value


def require_commit(value, refusal_code):
    if type(value) is not str or not COMMIT.fullmatch(value):
        raise StrictJsonRefusal(refusal_code)
    return value


def require_uuid4(value, refusal_code):
    if type(value) is not str or not UUID4.fullmatch(value):
        raise StrictJsonRefusal(refusal_code)
    return value


def require_ascii(value, *, max_length, refusal_code):
    if (type(value) is not str or not 1 <= len(value) <= max_length
            or not PRINTABLE_ASCII.fullmatch(value)):
        raise StrictJsonRefusal(refusal_code)
    return value


def require_rfc3339_utc(value, refusal_code):
    if type(value) is not str or not RFC3339_UTC.fullmatch(value):
        raise StrictJsonRefusal(refusal_code)
    import datetime
    try:
        datetime.datetime.strptime(value, '%Y-%m-%dT%H:%M:%SZ')
    except ValueError:
        raise StrictJsonRefusal(refusal_code) from None
    return value


def reject_path_like(value, refusal_code):
    """Reject any string that could carry a path, PEM block or credential."""
    if type(value) is not str:
        return value
    lowered = value.lower()
    for needle in ('/', '\\', '..', 'begin ', 'private key', 'password', 'authorization:'):
        if needle in lowered:
            raise StrictJsonRefusal(refusal_code)
    return value
