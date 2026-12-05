"""D5-C test support — build a disposable database in the CANDIDATE scope shape.

The production authorization module no longer contains any writer, not even a
test-only one: Central's finding was that a production module able to create its
own authority table is a defect regardless of how the function is named. So the
scope row is built HERE, in test support, against a disposable database, using
exactly the column set the unapplied candidate migration ``20261202_11`` will
create.

This module is import-time inert and is never imported by ``backend/app``.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

#: The prepared-stage table name, duplicated here deliberately so a change to the
#: production constant cannot silently agree with the test fixture.
SCOPE_TABLE = "a3_ocr_scope_grant"

#: The candidate DDL. Mirrors the proposed migration exactly: one singleton row,
#: every pin carried as its own column, and a CHECK-constrained state.
_SCOPE_DDL = f"""
CREATE TABLE IF NOT EXISTS {SCOPE_TABLE} (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    scope_id VARCHAR(48) NOT NULL,
    state VARCHAR(16) NOT NULL CHECK (state IN ('GRANTED','REVOKED')),
    grant_id VARCHAR(36) NOT NULL,
    grant_sha256 CHAR(64) NOT NULL,
    reviewed_commit CHAR(40) NOT NULL,
    reviewed_tree CHAR(40) NOT NULL,
    deployment_id VARCHAR(36) NOT NULL,
    revocation_epoch INTEGER NOT NULL,
    template_id VARCHAR(64) NOT NULL,
    panel_id VARCHAR(32) NOT NULL,
    panel_version VARCHAR(16) NOT NULL,
    source_kind VARCHAR(40) NOT NULL,
    created_at VARCHAR(32) NOT NULL
)
"""


def create_scope_table(session: Session) -> None:
    """Create the candidate scope table on a disposable database.

    D5-D §4: the real table is now created by the candidate migration
    ``20261202_11``, with the bounded scope expressed as CHECK constraints. A test
    that has already applied that delta therefore already has the table, and this
    helper is a no-op. It still creates the table when the delta has NOT been
    applied, so the narrow tests that only exercise the decision function keep
    working on their minimal databases.
    """
    from sqlalchemy import inspect as sa_inspect

    if sa_inspect(session.get_bind()).has_table(SCOPE_TABLE):
        return
    session.execute(text(_SCOPE_DDL))


def bind_scope(
    session: Session,
    *,
    activation: Any,
    template_id: str = "CAI-DEMO-RESTING-CARDIAC-REPORT-V1",
    panel_id: str = "da_a2_resting_v1",
    panel_version: str = "1.0.0",
    source_kind: str = "synthetic_demo_ocr_confirmed",
    scope_id: str = "EXC-TERM1-OCR-DEMO-V1",
    state: str = "GRANTED",
    **pin_overrides: Any,
) -> None:
    """Bind a scope row cross-bound to ``activation``.

    ``pin_overrides`` deliberately lets a test break ONE pin at a time
    (``reviewed_commit="b"*40`` and so on) so the cross-binding can be proven
    discriminating rather than merely exercised. The defaults copy the activation
    row exactly.
    """
    pins = {
        "grant_id": activation.grant_id,
        "grant_sha256": activation.grant_sha256,
        "reviewed_commit": activation.reviewed_commit,
        "reviewed_tree": activation.reviewed_tree,
        "deployment_id": activation.deployment_id,
        "revocation_epoch": activation.revocation_epoch,
    }
    pins.update(pin_overrides)
    session.execute(
        text(
            f"INSERT INTO {SCOPE_TABLE} (singleton, scope_id, state, grant_id, "
            "grant_sha256, reviewed_commit, reviewed_tree, deployment_id, "
            "revocation_epoch, template_id, panel_id, panel_version, source_kind, "
            "created_at) VALUES (1, :scope_id, :state, :grant_id, :grant_sha256, "
            ":reviewed_commit, :reviewed_tree, :deployment_id, :revocation_epoch, "
            ":template_id, :panel_id, :panel_version, :source_kind, :created_at) "
            "ON CONFLICT(singleton) DO UPDATE SET scope_id=:scope_id, "
            "state=:state, grant_id=:grant_id, grant_sha256=:grant_sha256, "
            "reviewed_commit=:reviewed_commit, reviewed_tree=:reviewed_tree, "
            "deployment_id=:deployment_id, "
            "revocation_epoch=:revocation_epoch, template_id=:template_id, "
            "panel_id=:panel_id, panel_version=:panel_version, "
            "source_kind=:source_kind"
        ),
        {
            "scope_id": scope_id,
            "state": state,
            "template_id": template_id,
            "panel_id": panel_id,
            "panel_version": panel_version,
            "source_kind": source_kind,
            "created_at": "2026-12-06T00:00:00Z",
            **pins,
        },
    )


def revoke_scope(session: Session) -> None:
    """Flip the singleton row to REVOKED.

    D5-D §4: the real table's consistency CHECK requires ``revoked_at`` to be set
    whenever ``state='REVOKED'``, so this sets both — the same transition the
    production ``ocr_scope_grant.revoke_grant`` performs (that one also bumps the
    epoch; here the epoch is left alone because several tests assert that a
    revocation with an UNCHANGED epoch still refuses, which is the stricter case).
    """
    session.execute(
        text(
            f"UPDATE {SCOPE_TABLE} SET state='REVOKED', "
            "revoked_at='2026-12-06T00:00:00Z' WHERE singleton=1"
        )
    )


def scope_table_present(session: Session) -> bool:
    from sqlalchemy import inspect as sa_inspect

    return sa_inspect(session.get_bind()).has_table(SCOPE_TABLE)


__all__ = [
    "SCOPE_TABLE",
    "bind_scope",
    "create_scope_table",
    "revoke_scope",
    "scope_table_present",
]


def activate_and_grant(database_url: str, *, now: str = "2026-12-05T12:00:00Z") -> dict:
    """Put a disposable database into the fully bound A3 rehearsal state.

    This is the same sequence the accepted D5-B01 fixture performs: pin the
    activation row ACTIVE, then insert a publication grant carrying EXACTLY those
    pins. Kept in one place so the D5-B and D5-C tests cannot drift apart.
    """
    import sqlite3
    import uuid
    from pathlib import Path
    from urllib.parse import urlparse

    path = Path(urlparse(database_url).path)
    db = sqlite3.connect(str(path))
    try:
        db.execute(
            "UPDATE a3_activation_state SET state='ACTIVE', grant_id=?, "
            "grant_sha256=?, reviewed_commit=?, reviewed_tree=?, deployment_id=?, "
            "revocation_epoch=1, updated_at=? WHERE singleton=1",
            (str(uuid.uuid4()), "e" * 64, "c" * 40, "d" * 40, str(uuid.uuid4()), now),
        )
        row = db.execute(
            "SELECT grant_id, grant_sha256, deployment_id, reviewed_commit, "
            "reviewed_tree, revocation_epoch FROM a3_activation_state "
            "WHERE singleton=1"
        ).fetchone()
        db.execute(
            "INSERT INTO a3_publication_grant (singleton, state, grant_id, "
            "grant_sha256, deployment_id, reviewed_commit, reviewed_tree, epoch, "
            "created_at, revoked_at) VALUES (1,'GRANTED',?,?,?,?,?,?,?,NULL)",
            (*row[:5], row[5], now),
        )
        db.commit()
    finally:
        db.close()
    return {
        "grant_id": row[0],
        "grant_sha256": row[1],
        "deployment_id": row[2],
        "reviewed_commit": row[3],
        "reviewed_tree": row[4],
        "revocation_epoch": row[5],
    }


def _sqlite_path(database_url: str):
    from pathlib import Path
    from urllib.parse import urlparse

    return Path(urlparse(database_url).path)
