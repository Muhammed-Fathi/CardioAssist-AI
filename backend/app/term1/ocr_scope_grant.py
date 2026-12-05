"""D5-D §4 — the reviewed OPERATOR procedure for the OCR scope grant.

Central approved *implementation* of the narrow ``EXC-TERM1-OCR-DEMO-V1`` scope
mechanism. This module is the operator side: it writes the prepared-stage
``a3_ocr_scope_grant`` row that :mod:`backend.app.term1.ocr_inference_authorization`
reads. It is not called by any request path, any startup path, or any test.

What it is NOT
--------------
* It is not an authorization framework. It writes one row on the existing
  prepared-stage table, cross-bound to the existing activation row, exactly as the
  accepted A3 activation procedure does (``d4r1_educational_activation``).
* It is not reachable from a public API, a caller flag or an environment variable.
  It is a function an operator runs against a database they have already decided to
  prepare.
* It imports no test support. The test suite builds its disposable scope rows
  through ``tests/backend/c3/ocr_scope_support.py``; this module is the production
  equivalent and shares no code with it. That separation is deliberate: Central's
  D5-C finding was that a production module which could create its own authority
  was a defect regardless of naming.

The five conditions a grant must satisfy
---------------------------------------
1. **Prepared stage only.** The ``a3_ocr_scope_grant`` table exists only after the
   candidate delta ``20261202_11`` is applied. On every ordinary SAFE_SCOPE
   database it is absent, the readiness check returns ``TABLE_ABSENT`` and the
   served refusal is unchanged.
2. **An ACTIVE, fully pinned activation.** The grant is bound to the activation row
   on grant id, grant digest, reviewed commit, reviewed tree, deployment and
   revocation epoch. A grant for a different revision cannot be re-pointed at a new
   one: bumping the epoch is required, which changes the grant digest.
3. **The exact bounded scope.** One template, one five-feature panel, one
   synthetic-only source kind. These are CHECK constraints on the table, so a wider
   claim cannot even be written.
4. **The exact reviewed commit and tree of the RUNNING checkout.** The operator
   procedure resolves them from git and refuses a dirty tree, reusing the accepted
   resolver. A grant naming a revision that is not checked out is refused.
5. **A matching publication grant.** OCR intake is currently only meaningful on a
   database whose scientific publication is already authorized; the OCR decision
   consults ``_read_publication_status`` first. A scope row on a database with no
   bound publication grant therefore authorizes nothing.

Revocation
----------
``revoke`` writes ``state='REVOKED'`` with an epoch bump. The decision function
re-reads the row on every call, so revocation takes effect at the next intake — no
restart, no cache. A revoke that does not bump the epoch would leave a grant whose
digest still matched an activation written for the previous epoch, so the epoch is
bumped and the row's own consistency CHECK enforces the ``revoked_at`` pair.

Governance
----------
``OCR_OPERATIONAL_AUTHORIZATION=NOT_GRANTED`` until the owner runs this procedure
against a database they have explicitly prepared. Nothing here grants anything by
existing: importing this module creates no row and changes no state.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Final

SCOPE_ID: Final[str] = "EXC-TERM1-OCR-DEMO-V1"
SCOPE_TABLE: Final[str] = "a3_ocr_scope_grant"
TEMPLATE_ID: Final[str] = "CAI-DEMO-RESTING-CARDIAC-REPORT-V1"
PANEL_ID: Final[str] = "da_a2_resting_v1"
PANEL_VERSION: Final[str] = "1.0.0"
SOURCE_KIND: Final[str] = "synthetic_demo_ocr_confirmed"

READY: Final[str] = "READY"
TABLE_ABSENT: Final[str] = "TABLE_ABSENT"
ACTIVATION_NOT_PINNED: Final[str] = "ACTIVATION_NOT_PINNED"
PUBLICATION_NOT_BOUND: Final[str] = "PUBLICATION_NOT_BOUND"
ALREADY_GRANTED: Final[str] = "ALREADY_GRANTED"
REVISION_UNAVAILABLE: Final[str] = "REVISION_UNAVAILABLE"


class ScopeGrantRefused(Exception):
    """Fail-closed refusal with a stable code."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _require(condition: Any, code: str) -> None:
    if not condition:
        raise ScopeGrantRefused(code)


def grant_readiness(session: Any) -> str:
    """Whether the database is in a state where a grant could be written.

    Read-only. Returns a status rather than raising, because the caller is an
    operator deciding whether to proceed and needs to see *why* not.
    """
    from sqlalchemy import inspect as sa_inspect

    from backend.app.term1 import actual_integration

    if not sa_inspect(session.get_bind()).has_table(SCOPE_TABLE):
        return TABLE_ABSENT
    activation = actual_integration._activation_pinned_row(session)
    if activation is None:
        return ACTIVATION_NOT_PINNED
    if actual_integration._read_publication_status(
        session, activation
    ) != actual_integration.READ_GRANT_BOUND:
        return PUBLICATION_NOT_BOUND
    from sqlalchemy import text

    existing = session.execute(
        text(f"SELECT state FROM {SCOPE_TABLE} WHERE singleton = 1")
    ).first()
    if existing is not None and existing[0] == "GRANTED":
        return ALREADY_GRANTED
    return READY


def apply_grant(
    session: Any,
    *,
    clock: Any,
    repo_root: Path | None = None,
    audit_path: Path | None = None,
) -> dict[str, Any]:
    """Write the prepared OCR scope grant for THIS checkout.

    Must be called inside the caller's write transaction. Refuses unless every one
    of the five conditions above holds. Writes exactly one row and appends an audit
    line when ``audit_path`` is given.
    """
    from sqlalchemy import text

    from backend.app.term1 import actual_integration, running_revision

    status = grant_readiness(session)
    _require(status in (READY, ALREADY_GRANTED), status)
    _require(status != ALREADY_GRANTED, ALREADY_GRANTED)

    activation = actual_integration._activation_pinned_row(session)
    _require(activation is not None, ACTIVATION_NOT_PINNED)

    # Condition 4: the reviewed revision named by the grant is the revision that is
    # actually checked out. Resolved from git; a dirty tree is refused.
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
            "revocation_epoch, template_id, panel_id, panel_version, source_kind, "
            "created_at, revoked_at) "
            "VALUES (1, :scope_id, 'GRANTED', :grant_id, :grant_sha256, :commit, "
            ":tree, :deployment, :epoch, :template, :panel, :panel_version, "
            ":source_kind, :created_at, NULL)"
        ),
        {
            "scope_id": SCOPE_ID,
            "grant_id": activation.grant_id,
            "grant_sha256": activation.grant_sha256,
            "commit": commit,
            "tree": tree,
            "deployment": activation.deployment_id,
            "epoch": activation.revocation_epoch,
            "template": TEMPLATE_ID,
            "panel": PANEL_ID,
            "panel_version": PANEL_VERSION,
            "source_kind": SOURCE_KIND,
            "created_at": now,
        },
    )
    record = {
        "action": "ocr_scope_granted",
        "scope_id": SCOPE_ID,
        "reviewed_commit": commit,
        "reviewed_tree": tree,
        "deployment_id": activation.deployment_id,
        "grant_sha256": activation.grant_sha256,
        "revocation_epoch": activation.revocation_epoch,
        "template_id": TEMPLATE_ID,
        "panel_id": PANEL_ID,
        "created_at": now,
    }
    if audit_path is not None:
        _append_audit(audit_path, record)
    return record


def revoke_grant(
    session: Any, *, clock: Any, audit_path: Path | None = None
) -> dict[str, Any]:
    """Revoke the scope. Takes effect at the next intake; no restart needed."""
    from sqlalchemy import text

    _require(
        session.execute(
            text(f"SELECT COUNT(*) FROM {SCOPE_TABLE}")
        ).scalar_one() != 0,
        "no_scope_to_revoke",
    )
    now = clock.now_iso()
    row = session.execute(
        text(
            f"SELECT revocation_epoch FROM {SCOPE_TABLE} WHERE singleton = 1"
        )
    ).first()
    next_epoch = int(row[0]) + 1
    session.execute(
        text(
            f"UPDATE {SCOPE_TABLE} SET state='REVOKED', revoked_at=:now, "
            "revocation_epoch=:epoch WHERE singleton = 1"
        ),
        {"now": now, "epoch": next_epoch},
    )
    record = {
        "action": "ocr_scope_revoked",
        "scope_id": SCOPE_ID,
        "revocation_epoch": next_epoch,
        "revoked_at": now,
    }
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
    "PANEL_ID",
    "PANEL_VERSION",
    "PUBLICATION_NOT_BOUND",
    "READY",
    "REVISION_UNAVAILABLE",
    "SCOPE_ID",
    "SCOPE_TABLE",
    "SOURCE_KIND",
    "TABLE_ABSENT",
    "TEMPLATE_ID",
    "ScopeGrantRefused",
    "apply_grant",
    "grant_readiness",
    "revoke_grant",
]
