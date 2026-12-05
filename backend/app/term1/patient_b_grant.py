"""D5-D §5 — the reviewed OPERATOR procedure for the Patient Display B grant.

Mirrors :mod:`backend.app.term1.ocr_scope_grant` deliberately: one prepared-stage
table, one operator-written row, cross-bound to the activation on every pin, plus
the running revision. No new authorization framework, no public route, no caller
flag, no environment variable.

Default is denial. On every ordinary database ``a3_patient_b_grant`` does not
exist, so :func:`backend.app.term1.patient_b_projection.patient_b_authorization`
returns ``None`` and the served patient read stays ``STATUS_ONLY``.

This module is imported by nothing on a request path. It imports no test support;
the test suite builds its disposable grant rows directly.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Final

SCOPE_ID: Final[str] = "EXC-TERM1-PATIENT-B-DISPLAY-V1"
SCOPE_TABLE: Final[str] = "a3_patient_b_grant"

READY: Final[str] = "READY"
TABLE_ABSENT: Final[str] = "TABLE_ABSENT"
ACTIVATION_NOT_PINNED: Final[str] = "ACTIVATION_NOT_PINNED"
ALREADY_GRANTED: Final[str] = "ALREADY_GRANTED"
REVISION_UNAVAILABLE: Final[str] = "REVISION_UNAVAILABLE"


class PatientBGrantRefused(Exception):
    """Fail-closed refusal with a stable code."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _require(condition: Any, code: str) -> None:
    if not condition:
        raise PatientBGrantRefused(code)


def grant_readiness(session: Any) -> str:
    """Read-only: is this database in a state where a grant could be written?"""
    from sqlalchemy import inspect as sa_inspect
    from sqlalchemy import text

    from backend.app.term1 import actual_integration

    if not sa_inspect(session.get_bind()).has_table(SCOPE_TABLE):
        return TABLE_ABSENT
    if actual_integration._activation_pinned_row(session) is None:
        return ACTIVATION_NOT_PINNED
    existing = session.execute(
        text(f"SELECT state FROM {SCOPE_TABLE} WHERE singleton = 1")
    ).first()
    if existing is not None and existing[0] == "GRANTED":
        return ALREADY_GRANTED
    return READY


def apply_grant(
    session: Any, *, clock: Any, audit_path: Path | None = None
) -> dict[str, Any]:
    """Write the Patient Display B grant for THIS checkout.

    Must run inside the caller's write transaction. Refuses unless the table
    exists, the activation is fully pinned, and the reviewed revision named by the
    grant is the revision actually checked out.
    """
    from sqlalchemy import text

    from backend.app.term1 import actual_integration, running_revision

    status = grant_readiness(session)
    _require(status == READY, status)
    activation = actual_integration._activation_pinned_row(session)
    _require(activation is not None, ACTIVATION_NOT_PINNED)
    identity = running_revision.resolve_running_identity()
    _require(identity is not None, REVISION_UNAVAILABLE)
    commit, tree = identity
    _require(
        commit == activation.reviewed_commit and tree == activation.reviewed_tree,
        REVISION_UNAVAILABLE,
    )

    now = clock.now_iso()
    session.execute(
        text(
            f"INSERT INTO {SCOPE_TABLE} (singleton, scope_id, state, grant_id, "
            "grant_sha256, reviewed_commit, reviewed_tree, deployment_id, "
            "revocation_epoch, created_at, revoked_at) VALUES (1, :scope_id, "
            "'GRANTED', :grant_id, :grant_sha256, :commit, :tree, :deployment, "
            ":epoch, :created_at, NULL)"
        ),
        {
            "scope_id": SCOPE_ID,
            "grant_id": activation.grant_id,
            "grant_sha256": activation.grant_sha256,
            "commit": commit,
            "tree": tree,
            "deployment": activation.deployment_id,
            "epoch": activation.revocation_epoch,
            "created_at": now,
        },
    )
    record = {
        "action": "patient_b_granted",
        "scope_id": SCOPE_ID,
        "reviewed_commit": commit,
        "reviewed_tree": tree,
        "deployment_id": activation.deployment_id,
        "grant_sha256": activation.grant_sha256,
        "revocation_epoch": activation.revocation_epoch,
        "created_at": now,
    }
    if audit_path is not None:
        _append_audit(audit_path, record)
    return record


def revoke_grant(
    session: Any, *, clock: Any, audit_path: Path | None = None
) -> dict[str, Any]:
    """Revoke Patient Display B. Effective at the next read; no restart needed."""
    from sqlalchemy import text

    _require(
        session.execute(text(f"SELECT COUNT(*) FROM {SCOPE_TABLE}")).scalar_one() != 0,
        "no_grant_to_revoke",
    )
    now = clock.now_iso()
    session.execute(
        text(
            f"UPDATE {SCOPE_TABLE} SET state='REVOKED', revoked_at=:now "
            "WHERE singleton = 1"
        ),
        {"now": now},
    )
    record = {"action": "patient_b_revoked", "scope_id": SCOPE_ID, "revoked_at": now}
    if audit_path is not None:
        _append_audit(audit_path, record)
    return record


def _append_audit(path: Path, record: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, sort_keys=True) + "\n")


__all__ = [
    "ACTIVATION_NOT_PINNED",
    "ALREADY_GRANTED",
    "READY",
    "REVISION_UNAVAILABLE",
    "SCOPE_ID",
    "SCOPE_TABLE",
    "TABLE_ABSENT",
    "PatientBGrantRefused",
    "apply_grant",
    "grant_readiness",
    "revoke_grant",
]
