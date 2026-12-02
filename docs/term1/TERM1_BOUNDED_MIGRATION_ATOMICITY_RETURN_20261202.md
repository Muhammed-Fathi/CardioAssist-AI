# Term 1 — Bounded Migration Atomicity Correction (return)

- **Directive:** Central Engineering — *Bounded Migration Atomicity Correction* (2026-12-02),
  verified HEAD `4feba45dda39552aeb5dd191628942ef530f1209`.
- **Carried statuses:** `SOURCE_SYNCHRONIZATION=VERIFIED`, `UNIFIED_INTEGRATION=COMPLETE_CANDIDATE`,
  `WORKFLOW_RECONCILIATION=VERIFIED`, `WINDOWS_VERIFICATION=HOLD`.
- **Gate statuses unchanged:** `A2=NOT_RUN`, `A3=NOT_AUTHORIZED`, `B=NOT_AUTHORIZED`, historical
  admission `CLOSED`, C4 not accepted.
- **Scope:** bounded correction only. No new design, no model change, no A2 execution, no A3/B
  authorization, no activation, no owner-database access, no merge into `main` or
  `delivery/term1-prototype`. Nothing from the synchronized implementation was removed.

---

## 1. The defect (independently confirmed, then reproduced)

`upgrade()` in `backend/migrations/versions/20261202_10_c3_shared_workflow.py` opened an explicit
`BEGIN IMMEDIATE` and ran the C3 DDL on Alembic's connection, which is correct — but its `finally`
block entered `context.autocommit_block()` to restore `PRAGMA foreign_keys=ON`.

Alembic's `autocommit_block()` **commits the surrounding migration transaction before entering the
block** (`alembic/runtime/migration.py`, `MigrationContext.autocommit_block`: `self._transaction.commit()`).
So the C3 schema delta committed *before* `run_migrations()` executed
`head_maintainer.update_to_step(step)` → `UPDATE alembic_version`. A failure or crash between the
two left a fully migrated schema behind the parent stamp.

Reproduced on a disposable database before the fix, with the same injection the new evidence uses
(Alembic's `HeadMaintainer._update_version` raises before its UPDATE):

| | Committed schema objects beyond the parent stamp |
|---|---|
| old shape (`autocommit_block` in the revision) | **21+** C3 tables/indexes/triggers committed, stamp `20261201_09` |
| corrected shape | **0** — everything rolled back, stamp `20261201_09` |

## 2. The correction (bounded, no new design)

1. **The revision no longer commits anything.** `upgrade()` issues `BEGIN IMMEDIATE`, runs the
   precondition guards and the reviewed DDL, and returns. It issues **no** `COMMIT`, **no**
   `ROLLBACK`, **no** `autocommit_block()`, **no** statement-level `PRAGMA`, and **no**
   `alembic_version` write. Alembic's single per-revision commit therefore carries the DDL, the
   verification statements *and* the stamp — one transaction, in every outcome.
2. **Foreign-key enforcement moved to the transaction-safe boundary that owns it** — `env.py`:
   `_foreign_keys_off(connection)` sets `PRAGMA foreign_keys=OFF` **before** any revision
   transaction exists, and in a `finally` it ends any surviving revision transaction, restores
   `PRAGMA foreign_keys=ON`, and commits — on the success path and the failure path alike. It hands
   the connection back out of a transaction, in the same state it received it.
3. **Externally supplied connections** (`config.attributes["connection"]`) are still supported, but
   only at a transaction boundary. A connection that arrives already inside a transaction is
   **refused with a clear error** rather than committed or rolled back behind the caller's back:
   inside such a transaction Alembic would run without a per-revision transaction, so the DDL and
   the stamp could not be one commit. The caller's transaction is left exactly as it was.
4. **Preceding migration behaviour preserved:** the A1 scaffold (`20261201_09`), the C2 revisions and
   every earlier revision still upgrade identically; the graph, 42-trigger inventory, barrier,
   preservation semantics and all fail-closed guards are untouched.
5. **Nothing is auto-stamped, auto-repaired or auto-accepted.** The startup guard and the
   refusal-on-already-present-C3-objects behaviour are unchanged.

## 3. Direct evidence (real injected failure at the revision-stamp UPDATE)

`tests/backend/c3/test_migration_failure_window.py` now has **8 tests**: the five original
failure-window proofs are preserved unchanged, plus:

- `test_injected_failure_at_the_alembic_stamp_rolls_back_the_whole_delta` — the injection hits
  Alembic's real `_update_version` (asserted: exactly one call) **after** the C3 DDL has executed.
  Observed:
  - parent revision unchanged (`20261201_09`);
  - predecessor rows intact (`user_account` count 1) and **every** predecessor schema object
    identical (`sqlite_master` signature compared, `assessment` DDL compared);
  - **no** C3 table, index, column or trigger survives (all four C3 tables absent;
    `current_review_id` absent; the four C3 indexes absent; trigger set identical to the parent's);
  - the unconditional publication barrier `tr_result_insert_forbidden` is present and byte-exact;
  - a subsequent clean `upgrade head` succeeds and lands exactly the reviewed state:
    stamp `20261202_10`, C3 tables and pointer present, 42 triggers, `integrity_check = ok`,
    `foreign_key_check` empty.
- `test_the_stamp_failure_restores_foreign_keys_on_the_migration_connection` — the same injection
  over an **externally supplied** connection: `PRAGMA foreign_keys = 1` is restored, the DBAPI
  connection is left out of a transaction, the database is byte-for-byte unchanged, and the success
  path over the same connection shape also leaves FK enforcement ON at a boundary.
- `test_a_supplied_connection_inside_a_transaction_is_refused` — refusal, caller's transaction
  untouched, nothing written, then a normal upgrade succeeds.

The structural test was tightened accordingly: with every docstring stripped from the AST, the
revision must contain no `autocommit_block`, no `COMMIT`/`ROLLBACK`, and no
`PRAGMA foreign_keys`; `env.py` must contain the boundary (`_foreign_keys_off`) plus
`transactional_ddl` and `transaction_per_migration`.

## 4. Windows procedure correction

`scripts/verify_term1_unified_windows.ps1` keeps everything it had (exact HEAD/tree gate, clean-tree
gate, unique run folder, JUnit XML per selection, `integrated.json`, skip counts reported and never
asserted, nothing cleaned up on failure) and adds:

- **`-PythonPath <path>` reuses the established owner environment.** No venv is created, nothing is
  installed, nothing is overwritten. Only `pip check` runs, then the same strict preflight.
- **One strict dependency preflight for both modes**: Python 3.11/3.12, the exact reviewed pins
  (`numpy 1.26.4`, `scipy 1.15.3`, `scikit-learn 1.6.1`, `joblib 1.4.2`, `threadpoolctl 3.6.0`),
  and importability of `pytest`/`sqlalchemy`/`alembic`/`fastapi`/`httpx`/the numeric stack. Every
  failed item is reported and the run stops before any database is touched.
- Validation performed here: the embedded preflight was extracted and executed verbatim — it passes
  on the reviewed Linux environment and fails (exit 1) on an interpreter lacking the pins.
- `docs/term1/TERM1_UNIFIED_WINDOWS_PREPARATION_20261202.md` updated: reuse-first procedure,
  disposable venv only as the alternative, and the preflight failure row.

**No owner execution is requested** (`WINDOWS_VERIFICATION=HOLD`).

## 5. Observed results (focused, Linux, disposable databases)

| Selection | Result |
|---|---|
| `tests/backend/c3/test_migration_failure_window.py` | **8 passed** (incl. the stamp-update injection) |
| `tests/backend/c3/test_migration_preservation.py` | **7 passed** |
| `tests/backend/c3` (full) | **133 passed, 5 skipped** |
| `tests/backend/c3` + `c2/test_a1_4_dormant_scaffold.py` + `c2/test_c2_migration_08.py` + `c1/test_c1_migrations.py` | **195 passed, 5 skipped** |
| startup-integrity selection (`c1/test_c1_migrations.py`, `c3/test_startup_trigger_inventory.py`, `c2/test_a1_4_dormant_scaffold.py`, `c3/test_migration_preservation.py`) | **73 passed** |
| `tests/backend` (affected-regression) | **1576 passed, 19 skipped, 0 failed** |
| `scripts/verify_term1_integrated.py` | **10/10 areas PASS** (its migration area now runs preservation + failure-window) |

The previous **4629 passed / 39 skipped** full-tree run remains historical evidence at
`4feba45` (tree `f7fd2693…`); it was not repeated.

## 6. Changed files in this correction

| File | Change |
|---|---|
| `backend/migrations/versions/20261202_10_c3_shared_workflow.py` | `upgrade()` no longer uses `autocommit_block()` or any pragma; single transaction owned by Alembic; docstring states the premature-commit window and its closure |
| `backend/migrations/env.py` | `_foreign_keys_off()` boundary (OFF before, ON after, both paths, connection returned at a boundary); refuses an externally supplied connection inside a transaction; comment corrected (the revision's old "BEGIN/COMMIT pair" claim removed) |
| `tests/backend/c3/test_migration_failure_window.py` | +3 tests (stamp-UPDATE injection, external-connection FK restoration, in-transaction refusal); structural assertions tightened; the five original tests unchanged |
| `scripts/verify_term1_integrated.py` | migration area: executes preservation + failure-window suites, asserts no `autocommit_block` in the executable revision source and the `env.py` FK boundary |
| `scripts/verify_term1_unified_windows.ps1` | `-PythonPath` reuse mode + shared strict preflight |
| `docs/term1/TERM1_UNIFIED_WINDOWS_PREPARATION_20261202.md` | reuse-first procedure, alternative disposable path, preflight failure row |
| `docs/term1/TERM1_BOUNDED_MIGRATION_ATOMICITY_RETURN_20261202.md` | this return |

## 7. Remaining dependencies (unchanged)

A2 `NOT_RUN`; A3 `20261202_11` unauthorized and outside `versions/`; B unauthorized; C4 not
accepted; historical admission `CLOSED`; Windows verification `HOLD`. The only residual migration
window is a process crash **inside** the single commit phase — detected and refused by the startup
guard, with explicitly operator-driven recovery (no auto-repair), as previously reviewed.
