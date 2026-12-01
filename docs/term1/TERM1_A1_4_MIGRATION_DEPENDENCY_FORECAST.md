# Term 1 A1.4 — Migration dependency forecast vs Arena 2 C3 (readiness only) · A1.2-R1 revised

- **Date:** 2026-12-01 (UTC) · **Branch:** `arena/86a17d3f-cardioassist-ai`
- **Status:** `FORECAST_ONLY` — authorizes nothing, reserves nothing, implements nothing. **Supersedes the 2026-12-01 A1.2 publication's Scenario-N-as-default recommendation, which Central Engineering declined to accept (A1.2-R1/F07).**
- **Source of Arena 2 state:** `arena/4cda2423-cardioassist-ai`, FETCH_HEAD `409f1401065aba19e1ed5f0a6aa6731f472d9937`; C3 remains `READINESS_ONLY`.
- **Verified against:** this repository's `backend/app/storage/database.py` (read for A1.2-R1/F07) and the accepted, uneditable migrations `20261017_01` … `20261128_08` (single head).

---

## 0. Why this revision exists

The A1.2 publication argued Scenario N (activation "outside Alembic") with "`alembic check` semantics unchanged despite adding `a3_activation_state` outside Alembic." Central Engineering verified `backend/app/storage/database.py` and rejected that argument: startup verification performs an **Alembic autogenerate metadata comparison (`compare_metadata`, `compare_type=True`) plus exact trigger checks plus exact primary-key checks plus Alembic head comparison against `ScriptDirectory`-derived expected heads**. Any live-database object not present in the ORM metadata is reported as an `add_table`/`add_column` difference and startup fails closed; any Alembic revision added to `versions/` changes the expected head and invalidates databases at `08`. Scenario N, as stated, was **not established** and is **not adopted** here. This revision replaces the recommendation with the honest comparison CE asked for.

## 1. Direct answer (revised)

1. **The A1 workstream as it exists today requires NO Alembic revision.** A1.1 (all rounds) and A1.2-R1 are pure verification code: no tables, columns, constraints or triggers; no database reads/writes; runtime persistence `NONE`. PR #150's path inventory contains no `backend/migrations/**` path.
2. **`alembic check` semantics are NOT unchanged in any scenario that adds `a3_activation_state` while the current startup verifier remains as written.** Established by reading `database.py`:
   - `_expected_migration_heads()` derives expected heads from the migration script directory at startup — adding any revision moves the expected head.
   - `compare_metadata(..., compare_type=True)` against `Base.metadata` (plus term1 and c2-documents metadata) reports any live object absent from metadata — including a runtime-created `a3_activation_state` in Scenario N — as a schema difference, and startup raises `RuntimeError`.
   - `_verify_c2_triggers` fails on missing/modified expected triggers (extra triggers are tolerated — see §3).
3. **CE's stated preference** — a single linear, reviewed, **dormant activation scaffold Alembic revision BEFORE C3**, subject to a complete integration design — is the leading candidate and is developed in §3 (Scenario M′). Scenario N remains documented for comparison (§3, Scenario N′) but is **not** the recommendation.
4. **A dormant schema is not an activated system.** Creating a dormant `a3_activation_state` (zero rows, barrier `tr_result_insert_forbidden` untouched) authorizes nothing: no activation, no publication, no persistence, no A3. Activation remains a separate, offline, explicitly authorized transaction under a separate grant.
5. **No revision number is reserved by this document** (`20261129_09` remains provisional exactly as CP01-R1 states and is presumed wrong). No migration is authored here. Final design subject to independent approval.

## 2. Current migration chain (unmodified, verified)

`20261017_01_monitoring_persistence` → `20261126_02_identity_auth` → `20261126_03_visit_invitation` → `20261126_04_assignment_consent` → `20261126_05_enrollment_redemption` → `20261126_06_pepper_binding` → `20261128_07_c2_clinical_intake_inference` → `20261128_08_c2_documents_ocr` (single head). Protected, uneditable. `tr_result_insert_forbidden` byte-exact in every non-activated database.

## 3. Scenario comparison (revised)

### Scenario N′ — "outside Alembic entirely" (comparison only; NOT adopted, NOT recommended)

What actually happens under the current startup verifier, without changing it:
- Offline activation creates `a3_activation_state` + guards in the live DB. Next startup: `compare_metadata` reports `add_table a3_activation_state` (+ guard triggers are tolerated as extras, but the table is not) → **startup refuses**. The application cannot start until `verify_schema` is extended to a three-state (disabled/active/revoked) exact-object check **and** that extension is reviewed and merged.
- Implies: Scenario N is **not** "Alembic unchanged"; it relocates equivalent review surface into (i) an unreviewed-at-migration-time out-of-band DDL transaction and (ii) a mandatory core-integration verifier change. It also places schema creation on the *activation authorization* path, coupling the highest-risk transaction to unreviewed DDL semantics.
- Populated databases: activation transaction must preserve rows; recovery from a mid-activation crash is by backup restore; nothing about the current verifier or runbook covers this today.
- Verdict: feasible only with the same class of integration work Scenario M′ requires, plus a DDL-in-activation-transaction pattern this repository's append-only migration policy otherwise avoids. **Not selected. Retained for completeness only.**

### Scenario M′ — single linear dormant scaffold revision BEFORE C3 (CE-preferred; subject to complete integration design)

Illustrative only: `20261202_09_a1_activation_scaffold.py` (**number illustrative; NOT reserved**). Content limited to:
1. `a3_activation_state` (singleton CHECK(singleton=1); `state IN ('DISABLED')` at creation — zero rows at rest; deployment/grant/digest columns as proposed; monotonic `revocation_epoch DEFAULT 0`).
2. Guard triggers `tr_a3_state_no_delete`, `tr_a3_state_guard` (insert only the singleton row; no delete; monotone epoch; activation fields immutable once ACTIVE — exact semantics to be fixed in the integration design, not here).
3. **Not** `tr_result_insert_forbidden` (untouched, byte-exact), **no** swap, **no** backfill, **no** data migration.

Required integration-design decisions (all open; none taken here):

- **ORM metadata parity.** Either (i) `a3_activation_state` is added to `Base.metadata` with exact columns/constraints and mandatory models↔migration parity tests, or (ii) the table is kept raw-SQL and `verify_schema` gains an explicit, narrow, exact-object verifier for it (columns, types, CHECK, triggers) — never a silent skip or a permissive superset. compare_metadata is not optional either way: with the revision in place and the table absent from metadata, every scaffold-upgraded database fails startup (`add_table`); with the table in metadata and a pre-scaffold database, every such database fails (`remove_table`). Both fail-closed behaviors are desirable *only if deliberate* and must be designed, not stumbled into.
- **Alembic head consistency.** Adding the scaffold moves `ScriptDirectory` expected heads `08 → scaffold`; **every existing revision-08 database refuses startup until an explicit operator `alembic upgrade head`**. This is explicit, not silent, drift detection; it must be documented in the upgrade runbook, executed under change control, and the accepted revision-08 database's preservation verified by test (§3.x populated-upgrade).
- **Explicit schema-transition ownership.** The scaffold revision and the startup-verifier evolution and the trigger-inventory extension land in ONE reviewed unit under one named migration owner; 08 stays untouched; single head at all times; no parallel heads.
- **SAFE_SCOPE preservation before authorization.** `tr_result_insert_forbidden` present and byte-exact in the upgraded (dormant) database, enforced by the extended verifier as an exact-object requirement — not tolerated-extra. Scaffold downgrade refuses loudly if any `a3_activation_state` row exists or `revocation_epoch != 0`; otherwise downgrade restores the exact 08 state (drop state table + guards) and 08 verification passes again.
- **No activation caused by migration alone.** `alembic upgrade head` creates the dormant structure only; `a3_activation_state` has zero rows; no barrier swap; no authorization minted; `A3` stays unauthorized; application behavior in dormant state is byte-for-byte the 08 behavior plus the dormant table.
- **Exact candidate-tree binding.** The scaffold revision is pinned to the exact reviewed candidate commit/tree at integration review (same discipline as A1.1/A1.2); revision ID frozen only at integration; content hash-stable thereafter; changes after freeze = new review.
- **Offline authorization and atomic publication boundaries.** Activation remains a separate, offline, explicitly authorized transaction (swap barrier ↔ `tr_result_insert_a3_guard`) under a separate A3 grant — never `upgrade head`, never startup/HTTP/CLI. The scaffold only makes the dormant objects exist; the activation grant owns their semantics.
- **Populated-database upgrade preservation.** Upgrade 08→scaffold on a *restored, synthetic populated fixture* (never a real backup) must prove: C2 tables row-count identical, all expected triggers present/normalized, PKs intact, `integrity_check ok`, `foreign_key_check` clean, `alembic_version = scaffold id`. This test is mandatory in the integration design; it does not exist today.
- **Downgrade/refusal policy.** See SAFE_SCOPE above; downgrade with activation history = hard refusal + restore-backup instruction; never automatic.
- **Revocation and crash recovery.** Monotone `revocation_epoch`; activation is one `BEGIN IMMEDIATE` covering state row insert + barrier swap; crash before commit leaves dormant structure (safe); crash after commit leaves fully activated state with both objects consistent (safe); no intermediate committed state exists; recovery = backup restore + verifier, never partial repair.
- **Impact on C3's future migration.** With the scaffold in place, C3's provisional `20261129_09` is wrong in number and parent and **must be re-dated/re-parented** at integration review (`08 → 09 A1 scaffold → 10 C3`). C3 may not claim a revision ID until the scaffold ordering decision lands; both migrate as one reviewed sequence; single head; C3's D3/D4 tests may not fabricate rows to bypass `tr_result_insert_forbidden` (dormant or active).
- **How the accepted revision-08 database and the future dormant schema are verified without silent drift.** Three explicit states, each exact-object verified at startup: (i) `08` pre-scaffold — current verifier, unchanged behavior; (ii) scaffold-dormant — verifier extended to require {exact 08 inventory} ∪ {dormant state table, empty} ∪ {`tr_a3_state_guard`, `tr_a3_state_no_delete`} ∪ {`tr_result_insert_forbidden`}; (iii) activated — only under the separate A3 grant (out of scope here). Any other combination refuses. There is no "superset tolerance" for the state machine.
- **Creating a dormant schema ≠ authorizing operational activation**, and neither is an A2/A3 grant. `A2=NOT_RUN`, `A3=NOT_AUTHORIZED` unchanged by any scenario in this document.
- **`compare_metadata` limitation acknowledged**: it does not inspect triggers; trigger verification remains the explicit `_verify_c2_triggers` mechanism, extended exactly as above.
- **Final migration design subject to independent approval.** Nothing here opens or closes it.

### Scenario M vs N scorecard (for the CE decision)

| Criterion | N′ outside-Alembic | M′ dormant scaffold |
|---|---|---|
| Append-only migration history preserved | violated (out-of-band DDL) | preserved |
| Startup verifier evolution required | yes, equally | yes, equally |
| Populated-DB upgrade path | untested, no natural home | designed upgrade + test |
| Drift detection | silent until activation (fail at worst time) | loud at upgrade time (08 refuses new code) |
| C3 ordering friction | hidden until late | explicit re-parenting of C3 revision |
| Atomicity of activation | DDL inside activation transaction | structure pre-created; activation only swaps barrier |
| Reviewability | poor (DDL rides the grant) | good (structure reviewed as code, activation separately) |
| Fit with repo policy (migrations only, never at startup) | poor | good |

## 4. Affected tables/triggers/files

Unchanged from the A1.2 publication except where this revision supersedes it: no A1 table changes; `tr_result_insert_forbidden` untouched in all scenarios pre-A3; C2 trigger sets (07 core + 08 replacements + DOC triggers) must remain exactly present; `backend/app/storage/database.py` verifier evolution + `backend/app/term1/triggers.py` (exact inventory extension) + `backend/app/term1/models.py` or raw-SQL state module + migration file are the integration-design surface, owned by the single named migration owner + core integration owner; **A1.2-R1 touches none of these**.

## 5. Recommended linear migration order (future, post-approval)

```
01 … 08 (accepted, protected) → 09 A1 dormant activation scaffold (dormant; explicit operator upgrade; zero rows) → 10 C3 (re-dated/re-parented provisional 09)
```
Then, only under a separate A3 grant, the offline activation transaction performs the barrier swap without touching the Alembic graph. C4/C5 downstream and unproposed here.

## 6. Ownership boundaries

Unchanged: A1 owns `ai/`, `term1_ai_worker/`, A1 docs/tests; C3 owns its own paths; single migration owner for scaffold+C3 as one reviewed sequence; single core integration owner for shared seams; Central Engineering selects the scenario and freezes revision IDs at integration. This forecast expresses analysis, not a decision.

## 7. Explicit non-actions of this forecast

No migration files created; no revision IDs allocated or reserved; no C3 code/contract/test paths touched beyond the published CP01-R1 packet; no startup-verifier edits; no models edits; no A1 implementation beyond the A1.2-R1 commits; no merge, no activation, no publication path opened, no A2/A3 consequence.

## 8. Open CE decisions this forecast depends on

1. Scenario selection (N′ vs M′) — CE prefers M′ subject to the complete integration design; this document recommends **M′ or a direct rejection of both**; it does not recommend N′.
2. ORM-metadata vs raw-SQL ownership of `a3_activation_state` in the verifier.
3. Named migration owner + core integration owner for the scaffold/verifier/tests unit.
4. C3 revision re-dating/parenting at integration.
5. Populated-database upgrade verification scope (synthetic fixture restore procedure).
6. Whether the accepted revision-08 database receives the explicit scaffold upgrade at all before C3, or the scaffold ships with C3 as one reviewed integration.
