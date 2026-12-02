"""A1 — PREPARED migration delta for future authorized A3-class publication.

NOT PART OF THE REVISION GRAPH. This file lives in ``backend/migrations/
candidates/`` and is deliberately NOT in ``backend/migrations/versions/``:
the Alembic ``ScriptDirectory`` only reads ``versions/``, so the migration
graph head remains ``20261201_09`` (the C3-shared head), ``Database.
verify_schema`` behavior is unchanged, and every currently migrated
production database keeps the byte-exact unconditional barrier
``tr_result_insert_forbidden`` (revision ``20261128_07``). This delta is the
EXACT, reviewed artifact that the future authorized publication drops into
``versions/`` (rename-free: the revision metadata below is final) — dropping
it in is itself an owner-authorized act and is NOT performed by any code,
test, startup path or environment variable in this checkpoint.

What the delta does when (and only when) a future authorized publication
applies it to a database:

1. Creates the empty, gated ``a3_publication_grant`` singleton (no seed row —
   an empty table means refuse).
2. Replaces the unconditional ``tr_result_insert_forbidden`` barrier with the
   conditional ``tr_result_insert_guard``: inserts into ``inference_result``
   are refused with the SAME public error code
   (``inference_result_publication_not_authorized``) unless BOTH
   (a) the ``a3_activation_state`` singleton is a fully pinned ``ACTIVE``
   row (grant id/sha, reviewed commit/tree, deployment id, epoch >= 1) and
   (b) a non-revoked ``GRANTED`` publication-grant row exists.
   On the seeded ``DISABLED`` activation state — the state every currently
   migrated database is in — the guard refuses exactly as the unconditional
   barrier does. The delta is inert until a separately authorized publication
   creates both pins; it grants nothing by itself.
3. Leaves ``tr_result_no_update`` and ``tr_result_no_delete`` untouched.

Downgrade is all-or-nothing and refuses BEFORE any DDL unless the database is
a disposable whose grant table is empty and whose activation row is the
untampered seeded ``DISABLED`` row (the same pristine-disposable policy as
revision ``20261201_09``). It never deletes audit evidence and never restores
trust from any older backup.

Governance: A3 NOT_AUTHORIZED; HISTORICAL_ADMISSION CLOSED; no operational
activation, no patient-visible scores, no merge. This file authorizes nothing.
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# RESERVED revision metadata for the future authorized drop-in.
#
# 20261202_10 is now taken by the operative C3 shared-workflow revision on the
# integration branch (``backend/migrations/versions/20261202_10_c3_shared_...``).
# A3's prepared delta keeps its own reviewed identity but is renumbered to the
# reserved successor slot 20261202_11, whose parent is that C3 revision. It is
# still NOT part of the revision graph and still authorizes nothing; only the
# identifier and parent changed, not one line of its DDL.
revision: str = "20261202_11"
down_revision: Union[str, None] = "20261202_10"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

GRANT_TABLE = "a3_publication_grant"
BARRIER_NAME = "tr_result_insert_forbidden"
GUARD_NAME = "tr_result_insert_guard"

BARRIER_SQL = """CREATE TRIGGER tr_result_insert_forbidden
BEFORE INSERT ON inference_result
FOR EACH ROW
BEGIN
    SELECT RAISE(ABORT, 'inference_result_publication_not_authorized');
END;"""

GUARD_SQL = """CREATE TRIGGER tr_result_insert_guard
BEFORE INSERT ON inference_result
FOR EACH ROW
WHEN NOT EXISTS (
        SELECT 1 FROM a3_activation_state
        WHERE singleton = 1 AND state = 'ACTIVE'
          AND grant_id IS NOT NULL AND grant_sha256 IS NOT NULL
          AND reviewed_commit IS NOT NULL AND reviewed_tree IS NOT NULL
          AND deployment_id IS NOT NULL AND revocation_epoch >= 1
    )
    OR NOT EXISTS (
        SELECT 1 FROM a3_publication_grant
        WHERE singleton = 1 AND state = 'GRANTED'
          AND grant_sha256 IS NOT NULL AND revoked_at IS NULL
    )
BEGIN
    SELECT RAISE(ABORT, 'inference_result_publication_not_authorized');
END;"""


def upgrade() -> None:
    op.create_table(
        GRANT_TABLE,
        sa.Column("singleton", sa.Integer, primary_key=True),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("grant_id", sa.String(36), nullable=False),
        sa.Column("grant_sha256", sa.String(64), nullable=False),
        sa.Column("epoch", sa.Integer, nullable=False),
        sa.Column("created_at", sa.String(32), nullable=False),
        sa.Column("revoked_at", sa.String(32), nullable=True),
        sa.CheckConstraint("singleton = 1", name="ck_a3_publication_grant_singleton"),
        sa.CheckConstraint(
            "state IN ('GRANTED','REVOKED')", name="ck_a3_publication_grant_state"
        ),
        sa.CheckConstraint("epoch >= 1", name="ck_a3_publication_grant_epoch"),
        sa.CheckConstraint(
            "(state = 'GRANTED' AND revoked_at IS NULL) "
            "OR (state = 'REVOKED' AND revoked_at IS NOT NULL)",
            name="ck_a3_publication_grant_consistency",
        ),
    )
    # No seed row: an empty grant table means refuse.
    op.execute(sa.text(f"DROP TRIGGER IF EXISTS {BARRIER_NAME}"))
    op.execute(sa.text(GUARD_SQL))


def downgrade() -> None:
    # Same pristine-disposable refusal policy as revision 20261201_09: refuse
    # BEFORE any DDL unless the database is disposable-clean.
    if op.get_context().as_sql:
        raise RuntimeError(
            "The prepared A3 actual-integration delta downgrade requires "
            "online verification of a disposable database."
        )
    connection = op.get_bind()
    grant_rows = connection.execute(
        sa.text(f"SELECT COUNT(*) FROM {GRANT_TABLE}")
    ).scalar_one()
    if grant_rows != 0:
        raise RuntimeError(
            "Prepared A3 actual-integration delta downgrade refused: the "
            "publication grant table is not empty. This path never deletes "
            "audit evidence and never restores trust from an older backup; "
            "in-place downgrade is supported only on disposable databases."
        )
    activation = connection.execute(
        sa.text(
            "SELECT singleton, state, grant_id, grant_sha256, revocation_epoch, "
            "reviewed_commit, reviewed_tree, deployment_id, created_at, updated_at "
            "FROM a3_activation_state"
        )
    ).fetchall()
    if (
        len(activation) != 1
        or tuple(activation[0])
        != (
            1,
            "DISABLED",
            None,
            None,
            0,
            None,
            None,
            None,
            "1970-01-01T00:00:00Z",
            "1970-01-01T00:00:00Z",
        )
    ):
        raise RuntimeError(
            "Prepared A3 actual-integration delta downgrade refused: the "
            "activation scaffold row is not the untampered seeded DISABLED row."
        )
    op.execute(sa.text(f"DROP TRIGGER IF EXISTS {GUARD_NAME}"))
    op.execute(sa.text(BARRIER_SQL))
    op.drop_table(GRANT_TABLE)