"""The EXACT structure of the prepared A3 integration stage (F03 startup gate).

Why this module exists
----------------------
``Database.verify_schema`` enforces the accepted head: no extra tables, the
unconditional SAFE_SCOPE barrier ``tr_result_insert_forbidden``, a DISABLED
activation singleton and an empty grant table. That is correct for the accepted
head — and it means the application can NEVER start against a database that is
genuinely activated, so an authorized assessment could not be submitted at all.

D4-R1 F03 resolves this without weakening anything, by adding exactly one
bounded, exact alternative verification stage. The application recognises a
database as "at the prepared integration stage" only when ALL of the following
hold, each checked literally against the pins below:

* the ONE extra table is ``a3_publication_grant``, with the exact column
  inventory, primary key and CHECK inventory listed here;
* the barrier ``tr_result_insert_forbidden`` is ABSENT, and instead the exact
  reviewed ``tr_result_insert_guard`` is present — the conditional guard that
  refuses every insert unless a fully pinned ACTIVE activation and a matching
  non-revoked GRANTED publication grant exist in the same database;
* every other reviewed trigger is exactly the reviewed inventory (unchanged);
* ``a3_activation_state`` retains its exact reviewed structure, and its row is
  one of the two legitimate shapes: the seeded DISABLED singleton, or a fully
  pinned ACTIVE row with an epoch >= 1;
* the grant table is either empty or carries exactly one consistent row.

Nothing here is an allowlist a caller can widen: the stage is a single
constant, the pins are literal, and every check is exact. A head database
(no grant table, barrier installed) never enters this path at all, and remains
verified by the original verifier with its original error messages.

The guard is *strictly stronger* than the barrier for every database that has
no activation: with an empty grant table it aborts every insert, exactly as the
barrier does. What it additionally permits is only the case the owner must be
able to reach — a fully pinned, explicitly activated local deployment.
"""

from __future__ import annotations

from typing import Final

#: The FIRST table the prepared stage adds beyond the accepted head. Named
#: separately because the stage DETECTION and the grant-row verifier both key on
#: this exact table.
GRANT_TABLE: Final[str] = "a3_publication_grant"

#: Every table the prepared stage adds beyond the accepted head, in dependency
#: order. D5-D §2/§4/§5 extended the prepared delta from one table to four, and
#: ``verify_schema`` must tolerate exactly this set and nothing else: the whole
#: point of that check is that a prepared database is RECOGNISED rather than
#: mistaken for a production deployment, and a partial allowance would refuse a
#: correctly prepared database while loosening nothing.
#:
#: Kept here, next to :data:`GRANT_TABLE`, so the migration's own inventory and
#: the startup allowance cannot drift apart silently. A test asserts the two
#: agree with the candidate migration's literals.
PREPARED_STAGE_TABLES: Final[tuple[str, ...]] = (
    GRANT_TABLE,
    "a3_execution_evidence",
    "a3_ocr_scope_grant",
    "a3_patient_b_grant",
)

#: The activation table (present at the head too; its stage rules differ).
ACTIVATION_TABLE: Final[str] = "a3_activation_state"

#: Every trigger the prepared stage adds beyond the accepted head, exactly as the
#: delta creates it. ``STAGE_GUARD`` replaces the head barrier; the three evidence
#: guards make the durable record append-only and result-bound.
#:
#: ``verify_schema`` reports an unexpected trigger as a schema difference, so this
#: inventory has to name the stage's own triggers or a correctly prepared database
#: is refused at startup. Enumerated exactly (never "any unexpected trigger") so
#: the allowance cannot hide a trigger that the delta did not create.
PREPARED_STAGE_TRIGGERS: Final[tuple[str, ...]] = (
    "tr_execution_evidence_no_update",
    "tr_execution_evidence_no_delete",
    "tr_execution_evidence_requires_result",
)

#: The accepted head's unconditional barrier — must be ABSENT at this stage.
HEAD_BARRIER: Final[str] = "tr_result_insert_forbidden"

#: The prepared stage's conditional guard — must be PRESENT, exactly, instead.
STAGE_GUARD: Final[str] = "tr_result_insert_guard"

#: Exact column inventory of the grant table, in ordinal order:
#: ``(cid, name, declared_type, notnull, dflt_value, pk)`` — the tuples SQLite
#: reports through ``PRAGMA table_info``.
GRANT_TABLE_COLUMNS: Final[tuple[tuple[object, ...], ...]] = (
    (0, "singleton", "INTEGER", 1, None, 1),
    (1, "state", "VARCHAR(16)", 1, None, 0),
    (2, "grant_id", "VARCHAR(36)", 1, None, 0),
    (3, "grant_sha256", "VARCHAR(64)", 1, None, 0),
    (4, "deployment_id", "VARCHAR(36)", 1, None, 0),
    (5, "reviewed_commit", "VARCHAR(40)", 1, None, 0),
    (6, "reviewed_tree", "VARCHAR(40)", 1, None, 0),
    (7, "epoch", "INTEGER", 1, None, 0),
    (8, "created_at", "VARCHAR(32)", 1, None, 0),
    (9, "revoked_at", "VARCHAR(32)", 0, None, 0),
)

#: The exact reviewed CHECK constraint names the grant table must carry.
GRANT_TABLE_CHECKS: Final[frozenset[str]] = frozenset(
    {
        "ck_a3_publication_grant_singleton",
        "ck_a3_publication_grant_state",
        "ck_a3_publication_grant_epoch",
        "ck_a3_publication_grant_consistency",
    }
)

#: The exact guard SQL the prepared delta installs. Pinned here independently of
#: the delta so a modified guard cannot pass: the database must match THIS text.
GUARD_SQL: Final[str] = """CREATE TRIGGER tr_result_insert_guard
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

#: The stage's only legitimate ACTIVE-row shapes.
STAGE_ACTIVATION_STATES: Final[frozenset[str]] = frozenset({"DISABLED", "ACTIVE"})
STAGE_GRANT_STATES: Final[frozenset[str]] = frozenset({"GRANTED", "REVOKED"})


__all__ = [
    "ACTIVATION_TABLE",
    "GRANT_TABLE",
    "PREPARED_STAGE_TABLES",
    "PREPARED_STAGE_TRIGGERS",
    "GRANT_TABLE_CHECKS",
    "GRANT_TABLE_COLUMNS",
    "GUARD_SQL",
    "HEAD_BARRIER",
    "STAGE_ACTIVATION_STATES",
    "STAGE_GRANT_STATES",
    "STAGE_GUARD",
]
