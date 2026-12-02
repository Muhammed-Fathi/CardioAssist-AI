"""Actor/filter-bound opaque cursors following the CP02-R1 candidate format."""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
import struct
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, TypeVar

from ..term1.timeutil import from_iso
from . import constants as C
from .errors import fail
from .validation import canonical_json

_CURSOR_RE = re.compile(r"^v1\.([A-Za-z0-9_-]{34})\.([A-Za-z0-9_-]{16})$")
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_T = TypeVar("_T")


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _unb64url(text: str) -> bytes:
    raw = base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    if _b64url(raw) != text:
        fail("malformed_request")
    return raw


def _timestamp_us(value: str) -> int:
    moment = from_iso(value).astimezone(UTC)
    delta = moment - _EPOCH
    micros = (delta.days * 86400 + delta.seconds) * 1_000_000 + delta.microseconds
    if not -(2**63) <= micros < 2**63:
        fail("malformed_request")
    return micros


def _timestamp_iso(micros: int) -> str:
    try:
        moment = _EPOCH + timedelta(microseconds=micros)
    except OverflowError:
        fail("malformed_request")
    return moment.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _canonical_uuid_bytes(value: str) -> bytes:
    try:
        parsed = uuid.UUID(value)
    except (ValueError, AttributeError, TypeError):
        fail("malformed_request")
    if str(parsed) != value:
        fail("malformed_request")
    return parsed.bytes


def _mac_input(
    endpoint: str, actor_binding: str, filters: Any, payload: bytes
) -> bytes:
    return b"\x00".join(
        (
            b"term1.c3.cursor.v1",
            endpoint.encode("utf-8"),
            actor_binding.encode("utf-8"),
            canonical_json(filters).encode("utf-8"),
            payload,
        )
    )


@dataclass(frozen=True)
class CursorPosition:
    event_time: str
    kind_rank: int
    resource_id: str

    @property
    def order_key(self) -> tuple[int, int, str]:
        return (-_timestamp_us(self.event_time), self.kind_rank, self.resource_id)


class CursorCodec:
    """Sign and verify fixed-width cursors without leaking actor/filter scope.

    The `key` must be derived from configured operator key material by the
    future shared integration; it is never generated or persisted here.
    """

    def __init__(self, key: bytes) -> None:
        if not isinstance(key, bytes) or len(key) < 32:
            raise ValueError("C3 cursor key must contain at least 32 bytes.")
        self._key = key

    def encode(
        self,
        *,
        endpoint: str,
        actor_binding: str,
        filters: Any,
        event_time: str,
        kind_rank: int,
        resource_id: str,
    ) -> str:
        if not 0 <= kind_rank <= 255:
            raise ValueError("Cursor kind rank must fit in one byte.")
        payload = struct.pack(
            ">qB16s",
            _timestamp_us(event_time),
            kind_rank,
            _canonical_uuid_bytes(resource_id),
        )
        signature = hmac.new(
            self._key,
            _mac_input(endpoint, actor_binding, filters, payload),
            hashlib.sha256,
        ).digest()[:12]
        token = f"v1.{_b64url(payload)}.{_b64url(signature)}"
        if len(token) > C.MAX_CURSOR_LENGTH:
            raise ValueError("Encoded C3 cursor exceeds the candidate limit.")
        return token

    def decode(
        self,
        token: str,
        *,
        endpoint: str,
        actor_binding: str,
        filters: Any,
    ) -> CursorPosition:
        if not isinstance(token, str) or len(token) > C.MAX_CURSOR_LENGTH:
            fail("malformed_request")
        match = _CURSOR_RE.fullmatch(token)
        if match is None:
            fail("malformed_request")
        payload = _unb64url(match.group(1))
        signature = _unb64url(match.group(2))
        if len(payload) != 25 or len(signature) != 12:
            fail("malformed_request")
        expected = hmac.new(
            self._key,
            _mac_input(endpoint, actor_binding, filters, payload),
            hashlib.sha256,
        ).digest()[:12]
        if not hmac.compare_digest(signature, expected):
            fail("malformed_request")
        timestamp_us, rank, resource_bytes = struct.unpack(">qB16s", payload)
        resource_id = str(uuid.UUID(bytes=resource_bytes))
        return CursorPosition(
            event_time=_timestamp_iso(timestamp_us),
            kind_rank=rank,
            resource_id=resource_id,
        )


def sort_key(
    *, event_time: str, kind_rank: int, resource_id: str
) -> tuple[int, int, str]:
    """Candidate order: timestamp DESC, kind rank ASC, UUID ASC."""
    return (-_timestamp_us(event_time), kind_rank, resource_id)


def page_rows(
    rows: Iterable[_T],
    *,
    limit: int,
    cursor: CursorPosition | None,
    event_time_of,
    kind_rank_of,
    resource_id_of,
) -> tuple[list[_T], _T | None]:
    """Return a stable page and the last row only when another page exists."""
    ordered = sorted(
        rows,
        key=lambda row: sort_key(
            event_time=event_time_of(row),
            kind_rank=kind_rank_of(row),
            resource_id=resource_id_of(row),
        ),
    )
    if cursor is not None:
        last_key = cursor.order_key
        ordered = [
            row
            for row in ordered
            if sort_key(
                event_time=event_time_of(row),
                kind_rank=kind_rank_of(row),
                resource_id=resource_id_of(row),
            )
            > last_key
        ]
    has_more = len(ordered) > limit
    visible = ordered[:limit]
    next_row = visible[-1] if has_more and visible else None
    return visible, next_row
