"""A1 — PREPARED migration delta for future authorized A3-class publication.

NOT PART OF THE REVISION GRAPH. This file lives in ``backend/migrations/
candidates/`` and is deliberately NOT in ``backend/migrations/versions/``:
the Alembic ``ScriptDirectory`` only reads ``versions/``, so the migration
graph head remains ``20261201_09`` (the C3-shared head), ``Database.
verify_schema`` behavior is unchanged, and every currently migrated
production database keeps the byte-exact unconditional barrier
``tr_result_insert_forbidden`` (revision ``20261128_07``). This delta is the
EXACT, reviewed artifact that the future authorized publication drops into
``versions/`` — dropping it in is itself an owner-authorized act and is NOT
performed by any code, test, startup path or environment variable in this
checkpoint.

Migration ordering (Central Engineering assignment, 2026-12-02):

    20261201_09  ->  C3 20261202_10 (Arena 2)  ->  A3 20261202_11 (this delta)

``down_revision`` below therefore names ``20261202_10``, the Arena 2-owned C3
migration, which is NOT yet in this branch's operative graph. The delta stays
out-of-graph and TEST_ONLY until a separately authorized publication places
C3's ``20261202_10`` FIRST and then this delta after it; the focused tests
apply this delta's exact ``upgrade()`` code under an Alembic ``Operations``
context on disposable databases (the revision metadata is declarative there
and the graph is never touched). If this delta were ever dropped into
``versions/`` before C3's ``20261202_10`` exists, Alembic revision resolution
would fail closed — the ordering is enforced structurally, not by convention.

What the delta does when (and only when) a future authorized publication
applies it to a database:

1. Creates the empty, gated ``a3_publication_grant`` singleton (no seed row —
   an empty table means refuse). The grant row carries the FULL binding:
   grant identity (``grant_id``), grant digest (``grant_sha256``), deployment
   (``deployment_id``), reviewed source (``reviewed_commit``/``reviewed_tree``)
   and the authorized epoch (``epoch``).
2. Replaces the unconditional ``tr_result_insert_forbidden`` barrier with the
   conditional ``tr_result_insert_guard``: inserts into ``inference_result``
   are refused with the SAME public error code
   (``inference_result_publication_not_authorized``) unless BOTH
   (a) the ``a3_activation_state`` singleton is a fully pinned ``ACTIVE``
   row (grant id/sha, reviewed commit/tree, deployment id, epoch >= 1) and
   (b) a non-revoked ``GRANTED`` publication-grant row exists bound EXACTLY
   to that activation row — same grant identity, same grant digest, same
   deployment, same reviewed source and the same authorized epoch
   (``grant.epoch = activation.revocation_epoch``). Non-null grant columns
   alone are NEVER sufficient. On the seeded ``DISABLED`` activation state —
   the state every currently migrated database is in — the guard refuses
   exactly as the unconditional barrier does. The delta is inert until a
   separately authorized publication creates both pins; it grants nothing by
   itself.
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

# RESERVED revision metadata for the future authorized drop-in. Ordering is
# Central Engineering's: 20261201_09 -> C3 20261202_10 (Arena 2) -> this delta.
#
# 20261202_10 is the operative C3 shared-workflow revision on the unified
# integration branch (``backend/migrations/versions/20261202_10_c3_shared_...``)
# and does not exist on Arena 1's own branch. A3's prepared delta keeps its own
# reviewed identity, is renumbered to the reserved successor slot 20261202_11,
# and its parent is that C3 revision. It is still NOT part of the revision graph
# and still authorizes nothing; only the identifier and parent changed, not one
# line of its DDL.
revision: str = "20261202_11"
down_revision: Union[str, None] = "20261202_10"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

GRANT_TABLE = "a3_publication_grant"
EVIDENCE_TABLE = "a3_execution_evidence"
OCR_SCOPE_TABLE = "a3_ocr_scope_grant"
PATIENT_B_TABLE = "a3_patient_b_grant"
BARRIER_NAME = "tr_result_insert_forbidden"
GUARD_NAME = "tr_result_insert_guard"
EVIDENCE_UPDATE_GUARD = "tr_execution_evidence_no_update"
EVIDENCE_DELETE_GUARD = "tr_execution_evidence_no_delete"
EVIDENCE_RESULT_GUARD = "tr_execution_evidence_requires_result"

BARRIER_SQL = """CREATE TRIGGER tr_result_insert_forbidden
BEFORE INSERT ON inference_result
FOR EACH ROW
BEGIN
    SELECT RAISE(ABORT, 'inference_result_publication_not_authorized');
END;"""

# D5-D §2: the evidence row is immutable once written, and it may only name a
# result that exists. Both are enforced by trigger rather than by convention
# because the whole value of the evidence is that it cannot be edited later.
EVIDENCE_IMMUTABILITY_SQL = (
    f"""CREATE TRIGGER {EVIDENCE_UPDATE_GUARD}
BEFORE UPDATE ON {EVIDENCE_TABLE}
FOR EACH ROW
BEGIN
    SELECT RAISE(ABORT, 'execution_evidence_is_immutable');
END;""",
    f"""CREATE TRIGGER {EVIDENCE_DELETE_GUARD}
BEFORE DELETE ON {EVIDENCE_TABLE}
FOR EACH ROW
BEGIN
    SELECT RAISE(ABORT, 'execution_evidence_is_immutable');
END;""",
    # Evidence for a result that does not exist would be an orphan assertion:
    # it would describe an execution whose scientific result cannot be
    # identified. Deferred-free: the completion inserts the result first.
    f"""CREATE TRIGGER {EVIDENCE_RESULT_GUARD}
BEFORE INSERT ON {EVIDENCE_TABLE}
FOR EACH ROW
WHEN NOT EXISTS (
        SELECT 1 FROM inference_result r WHERE r.result_id = NEW.result_id
    )
BEGIN
    SELECT RAISE(ABORT, 'execution_evidence_requires_result');
END;""",
)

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
        SELECT 1 FROM a3_publication_grant g
        JOIN a3_activation_state a ON a.singleton = 1
        WHERE g.singleton = 1 AND g.state = 'GRANTED'
          AND g.revoked_at IS NULL
          AND g.grant_id = a.grant_id
          AND g.grant_sha256 = a.grant_sha256
          AND g.deployment_id = a.deployment_id
          AND g.reviewed_commit = a.reviewed_commit
          AND g.reviewed_tree = a.reviewed_tree
          AND g.epoch = a.revocation_epoch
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
        sa.Column("deployment_id", sa.String(36), nullable=False),
        sa.Column("reviewed_commit", sa.String(40), nullable=False),
        sa.Column("reviewed_tree", sa.String(40), nullable=False),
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
    # D5-D §2: the durable execution-evidence record. Separate from
    # ``inference_result`` so the accepted 40-column scientific result contract is
    # untouched, and bound to it by ``result_id`` + ``result_sha256`` so a row can
    # never describe a different result. Empty by default; evidence exists only if
    # an authorized completion wrote it.
    op.create_table(
        EVIDENCE_TABLE,
        sa.Column("result_id", sa.String(36), primary_key=True),
        sa.Column("result_sha256", sa.String(64), nullable=False),
        sa.Column("assessment_id", sa.String(36), nullable=False),
        sa.Column("attempt_id", sa.String(36), nullable=False),
        sa.Column("snapshot_id", sa.String(36), nullable=False),
        sa.Column("generation", sa.Integer, nullable=False),
        sa.Column("snapshot_sha256", sa.String(64), nullable=False),
        sa.Column("execution_id", sa.String(64), nullable=False),
        sa.Column("dispatched_request_sha256", sa.String(64), nullable=False),
        # D5-D §3: the rest of IBEE-R2's typed D4 descriptor. The R2 helper
        # requires the exact key set of ExecutionProvenance.as_dict() plus the
        # completion-bound result identity, so every field is retained durably.
        sa.Column("executed_request_sha256", sa.String(64), nullable=False),
        sa.Column("fence_token_sha256", sa.String(64), nullable=False),
        sa.Column("worker_id", sa.String(64), nullable=False),
        sa.Column("admission_scope_id", sa.String(64), nullable=False),
        sa.Column("admission_deployment_id", sa.String(64), nullable=False),
        sa.Column("artifact_manifest_sha256", sa.String(64), nullable=False),
        sa.Column("process_id", sa.Integer, nullable=False),
        sa.Column("projected_at_monotonic_ns", sa.Integer, nullable=False),
        sa.Column("normalized_inputs_sha256", sa.String(64), nullable=False),
        sa.Column("envelope_sha256", sa.String(64), nullable=False),
        sa.Column("record_index", sa.Integer, nullable=False),
        sa.Column("scope_id", sa.String(64), nullable=False),
        sa.Column("activation_commit_sha", sa.String(40), nullable=False),
        sa.Column("reviewed_commit", sa.String(40), nullable=False),
        sa.Column("reviewed_tree", sa.String(40), nullable=False),
        sa.Column("deployment_id", sa.String(64), nullable=False),
        sa.Column("publication_grant_id", sa.String(36), nullable=False),
        sa.Column("publication_grant_sha256", sa.String(64), nullable=False),
        sa.Column("bundle_dir_name", sa.String(128), nullable=False),
        sa.Column("manifest_sha256", sa.String(64), nullable=False),
        sa.Column("source_sha256", sa.String(64), nullable=False),
        sa.Column("model_id", sa.String(128), nullable=False),
        sa.Column("model_version", sa.String(32), nullable=False),
        sa.Column("protocol_id", sa.String(128), nullable=False),
        sa.Column("execution_profile", sa.String(128), nullable=False),
        sa.Column("receipt_json", sa.Text, nullable=False),
        sa.Column("receipt_sha256", sa.String(64), nullable=False),
        sa.Column("evidence_sha256", sa.String(64), nullable=False),
        sa.Column("schema_version", sa.String(48), nullable=False),
        sa.Column("created_at", sa.String(32), nullable=False),
        sa.ForeignKeyConstraint(
            ["result_id"], ["inference_result.result_id"],
            name="fk_execution_evidence_result", ondelete="RESTRICT",
        ),
        sa.CheckConstraint("generation >= 0", name="ck_execution_evidence_generation"),
        sa.CheckConstraint("record_index >= 0", name="ck_execution_evidence_record"),
        sa.UniqueConstraint("attempt_id", name="ux_execution_evidence_attempt"),
    )
    for statement in EVIDENCE_IMMUTABILITY_SQL:
        op.execute(sa.text(statement))
    # D5-D §5: the prepared Patient Display B grant. Separate from the OCR scope
    # because they authorize DIFFERENT things — an OCR scope says "OCR-sourced
    # intake is allowed", this says "a patient may see a scientific projection".
    # Conflating them would let one grant imply the other.
    op.create_table(
        PATIENT_B_TABLE,
        sa.Column("singleton", sa.Integer, primary_key=True),
        sa.Column("scope_id", sa.String(48), nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("grant_id", sa.String(36), nullable=False),
        sa.Column("grant_sha256", sa.String(64), nullable=False),
        sa.Column("reviewed_commit", sa.String(40), nullable=False),
        sa.Column("reviewed_tree", sa.String(40), nullable=False),
        sa.Column("deployment_id", sa.String(36), nullable=False),
        sa.Column("revocation_epoch", sa.Integer, nullable=False),
        sa.Column("created_at", sa.String(32), nullable=False),
        sa.Column("revoked_at", sa.String(32), nullable=True),
        sa.CheckConstraint("singleton = 1", name="ck_a3_patient_b_singleton"),
        sa.CheckConstraint(
            "state IN ('GRANTED','REVOKED')", name="ck_a3_patient_b_state"
        ),
        sa.CheckConstraint(
            "scope_id = 'EXC-TERM1-PATIENT-B-DISPLAY-V1'",
            name="ck_a3_patient_b_scope",
        ),
        sa.CheckConstraint(
            "(state = 'GRANTED' AND revoked_at IS NULL) "
            "OR (state = 'REVOKED' AND revoked_at IS NOT NULL)",
            name="ck_a3_patient_b_consistency",
        ),
    )
    # D5-D §4: the prepared OCR scope grant. Central APPROVED IMPLEMENTATION of
    # the proposed narrow EXC-TERM1-OCR-DEMO-V1 mechanism — this is implementation
    # approval, not owner operational ratification, so the table is created EMPTY
    # and no code path can seed it. An absent row means the served
    # 403 ocr_inference_not_authorized is unchanged.
    op.create_table(
        OCR_SCOPE_TABLE,
        sa.Column("singleton", sa.Integer, primary_key=True),
        sa.Column("scope_id", sa.String(48), nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("grant_id", sa.String(36), nullable=False),
        sa.Column("grant_sha256", sa.String(64), nullable=False),
        sa.Column("reviewed_commit", sa.String(40), nullable=False),
        sa.Column("reviewed_tree", sa.String(40), nullable=False),
        sa.Column("deployment_id", sa.String(36), nullable=False),
        sa.Column("revocation_epoch", sa.Integer, nullable=False),
        sa.Column("template_id", sa.String(64), nullable=False),
        sa.Column("panel_id", sa.String(32), nullable=False),
        sa.Column("panel_version", sa.String(16), nullable=False),
        sa.Column("source_kind", sa.String(40), nullable=False),
        sa.Column("created_at", sa.String(32), nullable=False),
        sa.Column("revoked_at", sa.String(32), nullable=True),
        sa.CheckConstraint("singleton = 1", name="ck_a3_ocr_scope_singleton"),
        sa.CheckConstraint(
            "state IN ('GRANTED','REVOKED')", name="ck_a3_ocr_scope_state"
        ),
        sa.CheckConstraint(
            "revocation_epoch >= 1", name="ck_a3_ocr_scope_epoch"
        ),
        # The bounded scope is a CONSTRAINT, not a convention: a row claiming any
        # other template, panel or source cannot be written at all.
        sa.CheckConstraint(
            "template_id = 'CAI-DEMO-RESTING-CARDIAC-REPORT-V1'",
            name="ck_a3_ocr_scope_template",
        ),
        sa.CheckConstraint(
            "panel_id = 'da_a2_resting_v1' AND panel_version = '1.0.0'",
            name="ck_a3_ocr_scope_panel",
        ),
        sa.CheckConstraint(
            "source_kind = 'synthetic_demo_ocr_confirmed'",
            name="ck_a3_ocr_scope_source_kind",
        ),
        sa.CheckConstraint(
            "(state = 'GRANTED' AND revoked_at IS NULL) "
            "OR (state = 'REVOKED' AND revoked_at IS NOT NULL)",
            name="ck_a3_ocr_scope_consistency",
        ),
    )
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
    # D5-D §2: evidence is audit material. Downgrade refuses — BEFORE any DDL —
    # if any evidence row exists, because dropping the table would destroy the
    # only durable proof that a result was genuinely executed. A disposable
    # database that never completed an authorized assessment has zero rows.
    evidence_rows = connection.execute(
        sa.text(f"SELECT COUNT(*) FROM {EVIDENCE_TABLE}")
    ).scalar_one()
    if evidence_rows != 0:
        raise RuntimeError(
            "Prepared A3 actual-integration delta downgrade refused: execution "
            "evidence rows exist. This path never deletes audit evidence; "
            "in-place downgrade is supported only on disposable databases that "
            "never completed an authorized assessment."
        )
    ocr_rows = connection.execute(
        sa.text(f"SELECT COUNT(*) FROM {OCR_SCOPE_TABLE}")
    ).scalar_one()
    if ocr_rows != 0:
        raise RuntimeError(
            "Prepared A3 actual-integration delta downgrade refused: OCR scope "
            "grant rows exist. In-place downgrade is supported only on disposable "
            "databases that never carried a grant."
        )
    db_rows = connection.execute(
        sa.text(f"SELECT COUNT(*) FROM {PATIENT_B_TABLE}")
    ).scalar_one()
    if db_rows != 0:
        raise RuntimeError(
            "Prepared A3 actual-integration delta downgrade refused: Patient "
            "Display B grant rows exist."
        )
    op.drop_table(PATIENT_B_TABLE)
    op.drop_table(OCR_SCOPE_TABLE)
    for name in (EVIDENCE_UPDATE_GUARD, EVIDENCE_DELETE_GUARD, EVIDENCE_RESULT_GUARD):
        op.execute(sa.text(f"DROP TRIGGER IF EXISTS {name}"))
    op.drop_table(EVIDENCE_TABLE)
    op.execute(sa.text(f"DROP TRIGGER IF EXISTS {GUARD_NAME}"))
    op.execute(sa.text(BARRIER_SQL))
    op.drop_table(GRANT_TABLE)