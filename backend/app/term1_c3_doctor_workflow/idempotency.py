"""C3 adapter for the existing C1 durable idempotency implementation."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol

from sqlalchemy.orm import Session

from ..term1 import crypto
from ..term1.idempotency import (
    RequestIdentity,
    build_identity,
    precheck,
    remember,
    user_scope,
)
from ..term1.timeutil import Clock
from .validation import canonical_json


@dataclass(frozen=True)
class ReplayHandle:
    identity: RequestIdentity
    row_idempotency_hash: str
    replay_body: Mapping[str, Any] | None

    @property
    def is_replay(self) -> bool:
        return self.replay_body is not None


class ReplayGateway(Protocol):
    def begin(
        self,
        *,
        actor_user_id: str,
        operation: str,
        target_ref: str,
        raw_key: str,
        public_fields: Mapping[str, Any],
    ) -> ReplayHandle:
        """Precheck the C1 actor/operation/target identity in the live txn."""
        ...

    def remember(
        self,
        handle: ReplayHandle,
        *,
        status_code: int,
        public_response: Mapping[str, Any],
    ) -> None: ...


class C1IdempotencyGateway:
    """Thin, transaction-scoped reuse of C1's durable replay table/helpers.

    Construct one gateway for the current C1 ``Session`` and transaction. It
    neither starts nor commits a transaction; the caller must hold the existing
    ``write_transaction``/``BEGIN IMMEDIATE`` boundary across precheck, effect,
    audit, and ``remember``.
    """

    def __init__(self, *, session: Session, clock: Clock, pepper: bytes) -> None:
        if not pepper:
            raise ValueError("The C1 idempotency pepper is required.")
        self._session = session
        self._clock = clock
        self._pepper = pepper

    def begin(
        self,
        *,
        actor_user_id: str,
        operation: str,
        target_ref: str,
        raw_key: str,
        public_fields: Mapping[str, Any],
    ) -> ReplayHandle:
        identity = build_identity(
            pepper=self._pepper,
            scope=user_scope(actor_user_id),
            operation=operation,
            target_ref=target_ref,
            raw_key=raw_key,
            public_fields=public_fields,
            secret_fields={},
            secret_disclosed=False,
            public_response={},
        )
        decision = precheck(self._session, clock=self._clock, identity=identity)
        row_hash = permanent_row_idempotency_hash(
            pepper=self._pepper,
            replay_scope=identity.replay_key.replay_scope,
            existing_key_hash=identity.replay_key.key_hash,
            actor_binding=identity.replay_key.actor_binding,
            operation=identity.replay_key.operation,
            target_ref=identity.replay_key.target_ref,
        )
        return ReplayHandle(
            identity=identity,
            row_idempotency_hash=row_hash,
            replay_body=decision.body() if decision.is_replay else None,
        )

    def remember(
        self,
        handle: ReplayHandle,
        *,
        status_code: int,
        public_response: Mapping[str, Any],
    ) -> None:
        remember(
            self._session,
            clock=self._clock,
            identity=handle.identity,
            status_code=status_code,
            public_response=public_response,
            secret_disclosed=False,
        )


def permanent_row_idempotency_hash(
    *,
    pepper: bytes,
    replay_scope: str,
    existing_key_hash: str,
    actor_binding: str,
    operation: str,
    target_ref: str,
) -> str:
    """CP02-R1 permanent business-key digest candidate (no raw key stored)."""
    material = {
        "replay_scope": replay_scope,
        "existing_key_hash": existing_key_hash,
        "actor_binding": actor_binding,
        "operation": operation,
        "target_ref": target_ref,
    }
    return crypto.hmac_hex(
        pepper,
        "term1.c3.row-idempotency.v1",
        canonical_json(material).encode("utf-8"),
    )


__all__ = [
    "C1IdempotencyGateway",
    "ReplayGateway",
    "ReplayHandle",
    "permanent_row_idempotency_hash",
]
