"""A1 — dormant activation-state scaffold (additive; activation-incapable).

Revision ID: 20261201_09
Revises: 20261128_08
Create Date: 2026-12-01

This revision installs the minimal linear successor to the accepted C2
revision ``20261128_08``: a singleton ``a3_activation_state`` carrying the
*vocabulary* for the planned A1 activation architecture
(``DISABLED``/``ACTIVE``/``REVOKED``) in which ONLY ``DISABLED`` is reachable —
the missing trust element for any other state (a ratified Ed25519 grant and a
fresh external high-water witness) cannot exist yet, and no endpoint, startup
path or environment variable can put the system into it.

Strictly out of scope (deliberately):

* NO operational trigger swap. ``tr_result_insert_forbidden`` remains the exact,
  unconditional barrier and is byte-exact and untouched.
* NO activation capability: no grant, no marker, no endpoint, no startup logic,
  no publication path, no persistence of results.
* NO readers or mutators in this checkpoint: ``a3_activation_state`` is
  written exactly once here (the seeded ``DISABLED`` row) and never by any
  other code path in the repository.

The schema grants nothing. ``DISABLED`` means inference is not authorized —
exactly as at revision 08.

Structural vocabulary vs operational reachability (A14-R1-02). The reviewed
DDL below structurally admits exactly the ``DISABLED``/``ACTIVE``/``REVOKED``
vocabulary and one per-state consistency rule; it does NOT and cannot make
``ACTIVE``/``REVOKED``-shaped rows structurally unrepresentable, and this
migration deliberately installs no mutation barrier because no mutation path
may exist at this checkpoint. The enforcement is operational and fail-closed:
(a) no application code path reads or writes ``a3_activation_state`` — the
only writers are this migration's seed and no reader exists in the repository;
(b) startup schema verification fails closed on any row other than the
untampered seeded ``DISABLED`` singleton; (c) no endpoint, startup logic,
environment variable, flag or configuration value can move the state; and
(d) every other failure mode of the scaffold refuses startup without repair.
``ACTIVE``/``REVOKED`` are therefore not reachable through any reviewed
path; they are not structurally impossible, and no statement in this file or
elsewhere in the repository may be read as a database-level impossibility
claim. Establishing any such property would require a separately reviewed
dormant-only mutation barrier and its own review; none is installed here.

Downgrade is all-or-nothing and is permitted only
on a disposable database whose clinical-chain tables hold no persisted rows
(the legacy ``20261017_01`` monitoring base tables legally survive any
downgrade to base and do not block this step) and whose scaffold row is the
untampered seeded ``DISABLED`` seed; it refuses BEFORE any DDL otherwise.
This revision never deletes audit evidence and never restores trust from any
older backup.

Separately, a failed or interrupted execution of this migration leaves a
partial state (table created, seed aborted, ``alembic_version`` not advanced).
Startup refuses that state. The operator recovery procedure is documented in
``docs/term1/TERM1_A1_4_DORMANT_MIGRATION_RECOVERY.md`` and is always
inventory-then-explicit-operator-action; nothing is auto-repaired.
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "20261201_09"
down_revision: Union[str, None] = "20261128_08"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

DDL_NAME = "a3_activation_state"
SEEDED_SINGLETON = (
    1,
    "DISABLED",
    None,  # grant_id
    None,  # grant_sha256
    0,     # revocation_epoch
    None,  # reviewed_commit
    None,  # reviewed_tree
    None,  # deployment_id
    "1970-01-01T00:00:00Z",
    "1970-01-01T00:00:00Z",
)

CHECK_SINGLETON = "ck_a3_activation_state_singleton"
CHECK_STATE = "ck_a3_activation_state_state"
CHECK_EPOCH = "ck_a3_activation_state_epoch"
CHECK_CONSISTENCY = "ck_a3_activation_state_consistency"


def upgrade() -> None:
    op.create_table(
        "a3_activation_state",
        sa.Column("singleton", sa.Integer, primary_key=True),
        sa.Column("state", sa.String(8), nullable=False),
        sa.Column("grant_id", sa.String(36), nullable=True),
        sa.Column("grant_sha256", sa.String(64), nullable=True),
        sa.Column("revocation_epoch", sa.Integer, nullable=False, server_default="0"),
        sa.Column("reviewed_commit", sa.String(40), nullable=True),
        sa.Column("reviewed_tree", sa.String(40), nullable=True),
        sa.Column("deployment_id", sa.String(36), nullable=True),
        sa.Column("created_at", sa.String(32), nullable=False),
        sa.Column("updated_at", sa.String(32), nullable=False),
        sa.CheckConstraint("singleton = 1", name=CHECK_SINGLETON),
        sa.CheckConstraint("state IN ('DISABLED','ACTIVE','REVOKED')", name=CHECK_STATE),
        sa.CheckConstraint("revocation_epoch >= 0", name=CHECK_EPOCH),
        sa.CheckConstraint(
            "(state = 'DISABLED' AND grant_id IS NULL AND grant_sha256 IS NULL "
            " AND reviewed_commit IS NULL AND reviewed_tree IS NULL "
            " AND deployment_id IS NULL AND revocation_epoch = 0)"
            " OR "
            "(state IN ('ACTIVE','REVOKED') AND grant_id IS NOT NULL "
            " AND grant_sha256 IS NOT NULL AND reviewed_commit IS NOT NULL "
            " AND reviewed_tree IS NOT NULL AND deployment_id IS NOT NULL)",
            name=CHECK_CONSISTENCY),
    )
    op.execute(
        sa.text(
            "INSERT INTO a3_activation_state (singleton, state, grant_id, "
            "grant_sha256, revocation_epoch, reviewed_commit, reviewed_tree, "
            "deployment_id, created_at, updated_at) "
            "VALUES (:singleton, :state, :grant_id, :grant_sha256, "
            ":revocation_epoch, :reviewed_commit, :reviewed_tree, "
            ":deployment_id, :created_at, :updated_at)"
        ).bindparams(
            singleton=SEEDED_SINGLETON[0], state=SEEDED_SINGLETON[1],
            grant_id=SEEDED_SINGLETON[2], grant_sha256=SEEDED_SINGLETON[3],
            revocation_epoch=SEEDED_SINGLETON[4], reviewed_commit=SEEDED_SINGLETON[5],
            reviewed_tree=SEEDED_SINGLETON[6], deployment_id=SEEDED_SINGLETON[7],
            created_at=SEEDED_SINGLETON[8], updated_at=SEEDED_SINGLETON[9])
    )


def downgrade() -> None:
    # Refusal policy (narrow, RB-C1-consistent): downgrade is all-or-nothing
    # and refuses BEFORE any DDL unless the database is pristine — no rows
    # anywhere — and the scaffold row is the untampered seed. Any persisted
    # state, a non-seed scaffold row, or offline rendering refuses.
    if op.get_context().as_sql:
        raise RuntimeError(
            "A1 dormant-scaffold downgrade requires online verification of a "
            "disposable database."
        )
    connection = op.get_bind()
    row = connection.execute(sa.text(
        "SELECT singleton, state, grant_id, grant_sha256, revocation_epoch, "
        "reviewed_commit, reviewed_tree, deployment_id, created_at, updated_at "
        "FROM a3_activation_state"
    )).fetchall()
    if (len(row) != 1 or tuple(row[0]) != SEEDED_SINGLETON):
        raise RuntimeError(
            "A1 dormant-scaffold downgrade refused: the activation scaffold row "
            "is not the untampered seeded DISABLED row. This path never "
            "deletes audit evidence and never restores trust from an older "
            "backup; in-place downgrade is supported only on disposable "
            "databases that were never activated."
        )
    # Refuse on any persisted clinical-chain row (RB-C1: all-or-nothing,
    # refusal happens before any DDL). The legacy 20261017_01 monitoring base
    # tables (monitoring_observation, monitoring_metric, audit_event) are not
    # part of revisions 02-09 and legally survive a downgrade to base, so they
    # do not block this step. a3_activation_state is checked above;
    # alembic_version is expected.
    legacy_base_tables = ("monitoring_observation", "monitoring_metric", "audit_event")
    protected = tuple(set(legacy_base_tables) | {"alembic_version", "a3_activation_state"})
    quoted = ", ".join("'" + t_ + "'" for t_ in protected)
    for (table,) in connection.execute(sa.text(
        "SELECT name FROM sqlite_master WHERE type='table' "
        f"AND name NOT LIKE 'sqlite_%' AND name NOT IN ({quoted})"
    )).fetchall():
        if connection.execute(sa.text(f'SELECT 1 FROM "{table}" LIMIT 1')).first() is not None:
            raise RuntimeError(
                "A1 dormant-scaffold downgrade refused: persisted state is present. "
                "Use an independently verified backup for operational rollback; "
                "in-place downgrade is supported only on disposable databases."
            )
    op.drop_table("a3_activation_state")
