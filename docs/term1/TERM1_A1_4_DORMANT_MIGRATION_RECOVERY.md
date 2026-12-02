# Term 1 A1.4 — dormant scaffold migration: interruption and operator recovery

- **Status:** operational note for the dormant scaffold migration `20261201_09`. It performs nothing and authorizes nothing. It exists so that a failed or interrupted migration run is never "fixed" by deleting evidence, stamping a version, or trusting a backup blindly.
- **Scope:** disposable/local databases only. No owner or production database is ever migrated, repaired or restored under this note without a separate owner-local authorization and an independent reviewer present.

## What a failed migration looks like

`20261201_09` performs exactly two writes, in order:

1. `CREATE TABLE a3_activation_state (…)` — non-transactional DDL on SQLite (alembic assumes so; a failure later in the revision does **not** roll this back).
2. `INSERT INTO a3_activation_state (…seed DISABLED row…)` — bound parameters.

If the run aborts (or the host dies) **after (1) and before (2) or before the `alembic_version` stamp**, the on-disk state is:

- `alembic_version` = `20261128_08` (stamp not advanced),
- `a3_activation_state` present, **empty**,
- everything else exactly as the predecessor left it (all clinical-chain rows intact),
- `PRAGMA integrity_check` = `ok`.

If the abort happens before (1), nothing exists and `alembic_version` = `20261128_08`.

`test_controlled_migration_failure_refuses_startup_and_documented_recovery_preserves_predecessor` in `tests/backend/c2/test_a1_4_dormant_scaffold.py` injects a real failure inside the seed `INSERT`, observes exactly this state, and exercises the recovery below. It is evidence for this note, on disposable fabricated databases only.

## Startup behavior on the incomplete state

Startup verification (`Database.verify_schema()`) refuses the state at the Alembic head check: found revision `20261128_08`, expected `("20261201_09",)` ⇒ `Alembic revision mismatch`. Startup never changes the schema, never repairs and never activates anything. Even at a fabricated `09` stamp with a missing/empty/altered scaffold row, the dormant-scaffold verification fails closed with a problem listing.

## Operator recovery — inventory first, then explicit action, never automation

1. **STOP.** No application process may start against this file. Do not let any service "recover", "repair" or "re-stamp" it automatically.
2. **Inventory** (read-only):
   - `SELECT version_num FROM alembic_version;`
   - `SELECT type, name FROM sqlite_master WHERE name LIKE '%a3_activation%';`
   - `SELECT COUNT(*) FROM a3_activation_state;`
   - `PRAGMA integrity_check;`
3. **Verify the predecessor records are untouched** (row digests of all clinical-chain tables against the last known-good inventory, if one exists). If any clinical-chain row is missing, stop — this is not the simple partial-migration case; restore from the independently verified backup per your backup procedure and escalate for independent review.
4. **Explicit operator action only, one of:**
   - **(a) Re-apply forward:** explicitly `DROP TABLE a3_activation_state;` (the *only* incomplete object — the inventory step must show it and nothing else activation-shaped), then run `alembic upgrade 20261201_09` (or `20261201_09` against your configured head) and confirm `PRAGMA integrity_check` = `ok` and startup verification passes. Predecessor rows are not touched by this path (the re-run only re-creates the scaffold and its seed).
   - **(b) Restore:** restore the **independently verified** pre-migration backup of the predecessor, then re-apply the migration through the normal chain, then re-verify. A backup restores bytes only; it never restores trust — startup verification must pass on the restored file before it is used.
   - **Never:** `alembic stamp` to paper over the mismatch; `alembic downgrade` past a refusal (it refuses by policy once any protected state exists); hand-editing rows; deleting any clinical-chain or audit record; accepting the file "because the app seems to start".
5. **Verify:** `Database.verify_schema()` passes; `a3_activation_state` carries exactly the seeded `DISABLED` singleton; `inference_result` is empty; the trigger inventory is the reviewed 29 with `tr_result_insert_forbidden` byte-exact (see the A1.4 invariant suites).
6. **Record** the incident, the inventory output, the chosen path and the post-recovery verification digest in the operator log. The aborted attempt is not "erased" from operations; it is accounted for.

## Normalized vs byte-exact trigger comparison (clarification)

Startup trigger verification compares **whitespace-normalized SQL equality** (single-spaced) for all 29 reviewed triggers. This reliably detects missing and modified definitions regardless of driver formatting, and it is deliberately not a byte-literal test because stored `sqlite_master.sql` text varies in formatting. The barrier `tr_result_insert_forbidden` is additionally pinned **byte-exact** in the A1.4 invariant suites, which must remain so downstream of any head; do not weaken either layer.

## Boundary of explicit scaffold removal (A14-R2-01 clarification)

Explicit removal of an incomplete scaffold (`DROP TABLE a3_activation_state`, path (a) above) is permissible ONLY after ALL of the following are verified, in order:

1. **Predecessor revision confirmed exactly:** `SELECT version_num FROM alembic_version` shows `20261128_08` (any other value ⇒ STOP; this is not the partial-migration case).
2. **Partial-object inventory exactly as expected:** the ONLY activation-shaped object is `a3_activation_state`; no activation views, indexes, triggers, ledgers or grants exist anywhere (`sqlite_master` scan shows nothing else matching `a3%`); no child objects on the table.
3. **Absence of meaningful scaffold state:** `SELECT COUNT(*) FROM a3_activation_state` shows ZERO rows (the seed was aborted). If the table holds ANY row — the seeded DISABLED row, DISABLED-shaped or otherwise, or anything else — or if ANY `ACTIVE`/`REVOKED`-shaped row, unexpected grant, epoch or deployment id exists, STOP. Do not drop, do not re-stamp, do not proceed with routine recovery: this is an incident, not a partial migration. Escalate for independent review with the evidence preserved.
4. **Predecessor rows preserved:** clinical-chain row digests match the pre-incident inventory (or the loss-free comparison the operator recorded). Any missing/altered predecessor row ⇒ STOP; restore from verified backup per step 4(b) instead.

Only when (1)–(4) all hold is the explicit `DROP TABLE` in path (a) permissible — and it remains an explicit, logged, operator-performed action, never startup behavior, never automation, never a "repair" performed by this verifier or by the migration runner. The tested disposable recovery procedure retained in `tests/backend/c2/test_a1_4_dormant_scaffold.py` exercises exactly this boundary on fabricated databases and remains the reference for what may and may not be dropped.

## Non-goals

No auto-repair. No version stamping. No evidence deletion. No backup-restore trust shortcut. No routine `DROP` of a scaffold that holds unexpected rows, grants or epoch/deployment state — that is an incident and requires independent review. No migration against owner/production databases without a separate authorization and independent review.
