# Prepared migration candidates (NOT in the revision graph)

Files in this directory are **prepared migration deltas**. They are
deliberately NOT in `backend/migrations/versions/`, so:

* the Alembic `ScriptDirectory` never sees them; the migration-graph head
  remains `20261201_09` (the C3-shared head);
* `backend.app.storage.database.Database.verify_schema()` behavior is
  unchanged;
* every currently migrated production database keeps the byte-exact
  unconditional publication barrier `tr_result_insert_forbidden`
  (revision `20261128_07`).

## Contents

| File | Purpose |
| --- | --- |
| `20261202_11_a3_actual_integration_candidate.py` | The exact A3-class conditional publication guard + empty gated `a3_publication_grant` singleton prepared for the future authorized publication. The grant row carries the FULL binding (grant identity, grant digest, deployment, reviewed source, authorized epoch) and the guard requires the grant to match the activation row exactly. Inert by default: on the seeded `DISABLED` activation state it refuses every `inference_result` insert with the same public code as the unconditional barrier. |

## Migration ordering (Central Engineering assignment, 2026-12-02)

```
20261201_09  ->  C3 20261202_10 (Arena 2)  ->  A3 20261202_11 (this delta)
```

`20261202_11` declares `down_revision = "20261202_10"` (the Arena 2-owned C3
migration). On the unified integration branch that revision IS the operative
graph head (`backend/migrations/versions/20261202_10_c3_shared_workflow.py`),
and this delta is still not part of the graph; on Arena 1's own branch it does
not exist yet. Either way the delta stays out-of-graph and TEST_ONLY until a separately authorized
publication places C3's `20261202_10` FIRST and then this delta after it. The
focused tests apply this delta's exact `upgrade()` code under an Alembic
`Operations` context on disposable databases (the revision metadata is
declarative there and the graph is never touched). Dropping this delta into
`versions/` before C3's `20261202_10` exists would fail Alembic revision
resolution closed — the ordering is enforced structurally.

## Drop-in procedure (future authorized publication ONLY)

1. Requires explicit owner authorization (A3-class grant + publication
   decision). None exists in this checkpoint; A3 is NOT_AUTHORIZED.
2. Requires the C3 revision `20261202_10` (Arena 2) to be in the graph FIRST
   (Central Engineering ordering above).
3. Move the file into `backend/migrations/versions/` unchanged (its
   `revision`/`down_revision` metadata is final: `20261202_11` revises
   `20261202_10`).
4. Reconcile with any parallel C3 head FIRST — shared-head reconciliation is
   ordered by Central Engineering; no divergent heads, no merges in either
   direction without that ordering.
5. Apply with the explicit operator action `python -m alembic upgrade head`
   against the target database. Startup never upgrades the database.
6. Re-run the focused actual-application integration suite and the affected
   source Windows verification procedure against the new head.

Until step 3 happens, this directory changes nothing operational. The
disabled-by-default module `backend/app/term1/actual_integration.py` refuses
at its activation gate long before any barrier question arises, and the
operational SAFE_SCOPE path is untouched.

## Governance

A3 NOT_AUTHORIZED; HISTORICAL_ADMISSION CLOSED; no operational activation,
no patient-visible scores, no merge. Nothing in this directory authorizes
anything; these files exist so the future authorized transition is an exact,
reviewed drop-in instead of a new design effort under pressure.