# Term 1 A1.4 — Migration dependency forecast vs Arena 2 C3 (readiness only) · A1.2-R2 revised

- **Date:** 2026-12-01 (UTC) · **Branch:** `arena/86a17d3f-cardioassist-ai`
- **Status:** `FORECAST_ONLY` — authorizes nothing, reserves nothing, implements nothing. **Supersedes the 2026-12-01 A1.2 publication's Scenario-N-as-default recommendation, which Central Engineering declined to accept (A1.2-R1/F07). Central Engineering has now SELECTED Scenario M′ as the architectural direction, subject to final implementation design review (A1.2-R2/F07); Scenario N′ is REJECTED.**
- **Source of Arena 2 state:** `arena/4cda2423-cardioassist-ai`, FETCH_HEAD `409f1401065aba19e1ed5f0a6aa6731f472d9937`; C3 remains `READINESS_ONLY`.
- **Verified against:** this repository's `backend/app/storage/database.py` (read for A1.2-R1/F07) and the accepted, uneditable migrations `20261017_01` … `20261128_08` (single head).

---

## 0. Why this revision exists

The A1.2 publication argued Scenario N (activation "outside Alembic") with "`alembic check` semantics unchanged despite adding `a3_activation_state` outside Alembic." Central Engineering verified `backend/app/storage/database.py` and rejected that argument: startup verification performs an **Alembic autogenerate metadata comparison (`compare_metadata`, `compare_type=True`) plus exact trigger checks plus exact primary-key checks plus Alembic head comparison against `ScriptDirectory`-derived expected heads**. Any live-database object not present in the ORM metadata is reported as an `add_table`/`add_column` difference and startup fails closed; any Alembic revision added to `versions/` changes the expected head and invalidates databases at `08`. Scenario N was **not established** and is **not adopted**; in A1.2-R2 Central Engineering has **rejected Scenario N′ outright** and **selected Scenario M′** as the architectural direction for any future migration, subject to final implementation design review. This revision records that selection and the mandatory design corrections CE directed. It does not authorize, reserve, or implement anything.

## 1. Direct answer (R2)

1. **The A1 workstream as it exists today requires NO Alembic revision.** A1.1 (all rounds) and A1.2-R1/R2 are pure verification code: no tables, columns, constraints or triggers; no database reads/writes; runtime persistence `NONE`. PR #150's path inventory contains no `backend/migrations/**` path.
2. **`alembic check` semantics are NOT unchanged in any scenario that adds `a3_activation_state` while the current startup verifier remains as written.** Established by reading `database.py`:
   - `_expected_migration_heads()` derives expected heads from the migration script directory at startup — adding any revision moves the expected head.
   - `compare_metadata(..., compare_type=True)` against `Base.metadata` (plus term1 and c2-documents metadata) reports any live object absent from metadata — including a runtime-created `a3_activation_state` in Scenario N — as a schema difference, and startup raises `RuntimeError`.
   - `_verify_c2_triggers` fails on missing/modified expected triggers (extra triggers are tolerated — see §3).
3. **Scenario selection is MADE by Central Engineering: Scenario M′** — a single linear, reviewed, **dormant activation scaffold Alembic revision BEFORE C3** — is the selected architectural direction, subject to final implementation design review and all of §3's mandatory design corrections. Scenario N′ is rejected, full stop.
4. **A dormant schema is not an activated system.** Creating a dormant `a3_activation_state` (zero rows, barrier `tr_result_insert_forbidden` untouched) authorizes nothing: no activation, no publication, no persistence, no A3. Activation remains a separate, offline, explicitly authorized transaction under a separate grant.
5. **No revision number is reserved by this document** (`20261129_09` remains provisional exactly as CP01-R1 states and is presumed wrong). No migration is authored or executed here. Final design subject to independent approval.

## 2. Current migration chain (unmodified, verified)

`20261017_01_monitoring_persistence` → `20261126_02_identity_auth` → `20261126_03_visit_invitation` → `20261126_04_assignment_consent` → `20261126_05_enrollment_redemption` → `20261126_06_pepper_binding` → `20261128_07_c2_clinical_intake_inference` → `20261128_08_c2_documents_ocr` (single head). Protected, uneditable. `tr_result_insert_forbidden` byte-exact in every non-activated database.

## 3. Scenario disposition (R2)

### Scenario N′ — "outside Alembic entirely" — REJECTED (not adopted, not recommended, not to be revived)

What actually happens under the current startup verifier, without changing it:
- Offline activation creates `a3_activation_state` + guards in the live DB. Next startup: `compare_metadata` reports `add_table a3_activation_state` (+ guard triggers are tolerated as extras, but the table is not) → **startup refuses**. The application cannot start until `verify_schema` is extended to a three-state (disabled/active/revoked) exact-object check **and** that extension is reviewed and merged.
- Implies: Scenario N is **not** "Alembic unchanged"; it relocates equivalent review surface into (i) an unreviewed-at-migration-time out-of-band DDL transaction and (ii) a mandatory core-integration verifier change, and it places schema creation on the *activation authorization* path, coupling the highest-risk transaction to unreviewed DDL semantics.
- Verdict: **rejected by Central Engineering (A1.2-R2).** Retained in this document only as the recorded reason M′ exists. Do not implement it.

### Scenario M′ — single linear dormant scaffold revision BEFORE C3 — CE-SELECTED (architectural direction; subject to final implementation design review)

Illustrative only: `20261202_09_a1_activation_scaffold.py` (**number illustrative; NOT reserved**). Content limited to:
1. `a3_activation_state` (singleton CHECK(singleton=1); `state IN ('DISABLED')` at creation — zero rows at rest; deployment/grant/digest columns as proposed; monotonic `revocation_epoch DEFAULT 0`; see the state-invariant corrections below — **the DISABLED-only CHECK must not be carried into the integration design unchanged**).
2. Guard triggers `tr_a3_state_no_delete`, `tr_a3_state_guard` (insert only the singleton row; no delete; monotone epoch; exact immutable-once-ACTIVE semantics to be fixed in the integration design, not here).
3. **Not** `tr_result_insert_forbidden` (untouched, byte-exact), **no** swap, **no** backfill, **no** data migration.

**ORM metadata parity is the RECOMMENDED ownership mode for `a3_activation_state` — NOT a raw-SQL metadata exception.** Reasons:

- The startup verifier's `compare_metadata(..., compare_type=True)` against `Base.metadata` is the only automatic table-shape enforcement that exists; keeping the table out of metadata forces a hand-rolled second verifier duplicating types/constraints/CHECKs — duplicated, drift-prone, and invisible to `alembic check` and to `alembic upgrade --sql` review.
- Parity (table in `Base.metadata`, exact columns/types/constraints, mandatory models↔migration parity tests) keeps exactly one source of truth for shape; the explicit extended trigger/state verifier (below) then covers what autogenerate cannot see (triggers, singleton contents, revocation epoch).
- A raw-SQL exception is accepted only as a narrower fallback IF the integration design review explicitly documents why parity is impossible for a specific construct (e.g. a constraint autogenerate cannot express). "Less typing" is not a reason. Any such exception requires the same exact-object review discipline — never a silent skip, never a permissive superset.

**Mandatory design corrections directed by Central Engineering (A1.2-R2) — all required BEFORE any future implementation; none taken here:**

1. **DISABLED-only CHECK cannot represent ACTIVE/REVOKED without another schema change.** The scaffold design must define the full `state` domain at creation time (e.g. `state IN ('DISABLED','ACTIVE','REVOKED')`) with exact per-state column NULLability/immutability semantics, even though only the dormant (`DISABLED`, zero rows) state is ever reachable pre-A3. A future ACTIVE/REVOKED migration is NOT acceptable as the fix; the scaffold's own CHECK is the fix site.
2. **Dormant, active and revoked invariants are distinguishable and each is exact-object verifiable:**
   - *dormant*: zero rows; `revocation_epoch = 0`; `tr_result_insert_forbidden` present and byte-exact; barrier unswapped.
   - *active*: exactly one row; `state='ACTIVE'`; deployment/grant/digest fields populated and immutable; `tr_result_insert_a3_guard` swapped in under the separate A3 grant; `tr_result_insert_forbidden` removed atomically in the same transaction; monotone epoch.
   - *revoked*: row present, `state='REVOKED'`; `tr_result_insert_forbidden` restored/swapped back atomically; `revocation_epoch` strictly greater than at activation; activation fields immutable; no path returns to DISABLED. Every transition is one `BEGIN IMMEDIATE`; no intermediate committed state.
   The verifier must have an exact case per state — no "superset tolerance", no fourth state, no NULL state.
3. **Revision-08 historical checkpoint verification is distinct from current-head application startup.** The startup verifier must NOT be relied on to re-verify a *restored revision-08 database* exactly as it verify-checks the current head. The integration design needs an explicit, named mode (or documented procedure) for "this database is a certified revision-08 historical checkpoint: verify exactly the 08 inventory (including `tr_result_insert_forbidden` byte-exact) without demanding the scaffold objects", because conflating the two forces either silent drift (accepting current-head objects in an 08 restore) or false refusal (refusing a legitimate 08 restore). Neither is acceptable. The 08 checkpoint verifier is read-only, refuses any object outside the exact 08 inventory, and is never used to admit a database to service.
4. **Exact trigger inventory per authorized state.** The trigger inventory is state-dependent and closed in each state: dormant = 08 inventory ∪ {`tr_a3_state_guard`,`tr_a3_state_no_delete`}; active = 08 core triggers minus `tr_result_insert_forbidden` plus {`tr_result_insert_a3_guard`,`tr_a3_state_guard`,`tr_a3_state_no_delete`} plus DOC triggers; revoked = 08 inventory ∪ {`tr_a3_state_guard`,`tr_a3_state_no_delete`} with the state row at `REVOKED` and epoch pinned. Extra/missing/modified triggers refuse in every state (extras are NOT generally tolerated outside this closed inventory). The full matrix is an integration-design artifact, frozen at review; not fixed in this forecast.
5. **Anti-rollback / high-water recovery.** A backup restore alone must NOT be able to resurrect a revoked authorization. The design needs a monotone high-water marker outside the restored state's control (e.g. `revocation_epoch` bound to an independently recorded high-water value — a separately protected record or append-only ledger entry — consulted by the startup verifier/A3 admission path), so that restoring an older backup yields a database whose recorded activation state (ACTIVE, epoch N) is below the independently known high-water revocation (epoch N+1) and is refused, not booted. Snapshot-restore equivalence is never an authorization-equivalence proof. Exact mechanism is an integration-design decision under independent review; this forecast fixes the requirement, not the mechanism.
6. **Populated-upgrade preservation by row digests as well as counts.** Upgrade 08→scaffold on a *restored, synthetic populated fixture* (never a real backup) must prove, before and after: per-table row **counts** AND per-table **row-content digests** (deterministic canonical hash of all rows per table, e.g. `ORDER BY` primary key → canonical serialization → SHA-256) for every C2 table, `integrity_check ok`, `foreign_key_check` clean, all expected triggers present and byte-exact for the dormant inventory, PKs intact, `alembic_version = scaffold id`. Row digests catch column-corrupting-but-count-preserving DDL damage that counts miss; counts catch wholesale loss digests would also catch but with worse diagnostics. This test is mandatory in the integration design; it does not exist today.

Required integration-design decisions (all open; none taken here):

- **ORM metadata parity** (recommended; see above) or, narrowly and with written justification, raw-SQL + exact-object verifier. Never a silent skip.
- **Alembic head consistency.** Adding the scaffold moves `ScriptDirectory` expected heads `08 → scaffold`; **every existing revision-08 database refuses startup until an explicit operator `alembic upgrade head`**. This is explicit, not silent, drift detection; it must be documented in the upgrade runbook, executed under change control, and the accepted revision-08 database's preservation verified by the populated-upgrade test above.
- **Explicit schema-transition ownership.** The scaffold revision and the startup-verifier evolution (including the exact per-state trigger inventory, state invariants and high-water check) and the trigger-inventory extension land in ONE reviewed unit under one named migration owner; 08 stays untouched; single head at all times; no parallel heads.
- **SAFE_SCOPE preservation before authorization.** `tr_result_insert_forbidden` present and byte-exact in the upgraded (dormant) database, enforced by the extended verifier as an exact-object requirement — not tolerated-extra. Scaffold downgrade refuses loudly if any `a3_activation_state` row exists or `revocation_epoch != 0`; otherwise downgrade restores the exact 08 state and 08 verification passes again.
- **No activation caused by migration alone.** `alembic upgrade head` creates the dormant structure only; `a3_activation_state` has zero rows; no barrier swap; no authorization minted; `A3` stays unauthorized; application behavior in dormant state is byte-for-byte the 08 behavior plus the dormant table.
- **Exact candidate-tree binding.** The scaffold revision is pinned to the exact reviewed candidate commit/tree at integration review; revision ID frozen only at integration; content hash-stable thereafter; changes after freeze = new review.
- **Offline authorization and atomic publication boundaries.** Activation remains a separate, offline, explicitly authorized transaction (swap barrier ↔ `tr_result_insert_a3_guard`) under a separate A3 grant — never `upgrade head`, never startup/HTTP/CLI. The scaffold only makes the dormant objects exist; the activation grant owns their semantics.
- **Downgrade/anti-rollback policy.** See corrections 3–5 above; downgrade with activation history = hard refusal + restore-backup instruction + high-water consultation; never automatic. Backup restore is never by itself a revocation rollback.
- **Revocation and crash recovery.** Monotone `revocation_epoch`; activation is one `BEGIN IMMEDIATE` covering state row insert + barrier swap; crash before commit leaves dormant structure (safe); crash after commit leaves fully activated state with both objects consistent (safe); no intermediate committed state exists; recovery = backup restore + verifier + high-water check, never partial repair and never silent re-activation.
- **Impact on C3's future migration.** With the scaffold in place, C3's provisional `20261129_09` is wrong in number and parent and **must be re-dated/re-parented** at integration review (`08 → scaffold → C3`). C3 may not claim a revision ID until the scaffold ordering decision lands; both migrate as one reviewed sequence; single head; C3's D3/D4 tests may not fabricate rows to bypass `tr_result_insert_forbidden` (dormant or active).
- **How the accepted revision-08 database and the future dormant schema are verified without silent drift.** Three explicit states, each exact-object verified at startup, plus the separate read-only 08-checkpoint verification mode (correction 3): (i) `08` pre-scaffold — current verifier, unchanged behavior; (ii) scaffold-dormant — verifier extended to require {exact 08 inventory} ∪ {dormant state table, empty} ∪ {`tr_a3_state_guard`,`tr_a3_state_no_delete`} ∪ {`tr_result_insert_forbidden`}; (iii) activated — only under the separate A3 grant (out of scope here). Any other combination refuses. There is no "superset tolerance" for the state machine.
- **Creating a dormant schema ≠ authorizing operational activation**, and neither is an A2/A3 grant. `A2=NOT_RUN`, `A3=NOT_AUTHORIZED` unchanged by any scenario in this document.
- **`compare_metadata` limitation acknowledged**: it does not inspect triggers; trigger verification remains the explicit `_verify_c2_triggers` mechanism, extended exactly as above.
- **Final migration design subject to independent approval.** Nothing here opens or closes it; a CE scenario selection is a design direction, not an implementation approval.
- **NO revision number is reserved; NO migration is authored or executed; no revision is reserved for C3 either.**

### Scenario M′ vs N′ scorecard (for the record)

| Criterion | N′ outside-Alembic (REJECTED) | M′ dormant scaffold (CE-SELECTED) |
|---|---|---|
| Append-only migration history preserved | violated (out-of-band DDL) | preserved |
| Startup verifier evolution required | yes, equally | yes, equally |
| Populated-DB upgrade path | untested, no natural home | designed upgrade + row-digest test |
| Drift detection | silent until activation (fail at worst time) | loud at upgrade time (08 refuses new code) |
| C3 ordering friction | hidden until late | explicit re-parenting of C3 revision |
| Atomicity of activation | DDL inside activation transaction | structure pre-created; activation only swaps barrier |
| Reviewability | poor (DDL rides the grant) | good (structure reviewed as code, activation separately) |
| Fit with repo policy (migrations only, never at startup) | poor | good |

## 4. Affected tables/triggers/files

Unchanged from the A1.2 publication except where this revision supersedes it: no A1 table changes; `tr_result_insert_forbidden` untouched in all scenarios pre-A3; C2 trigger sets (07 core + 08 replacements + DOC triggers) must remain exactly present; `backend/app/storage/database.py` verifier evolution + `backend/app/term1/triggers.py` (exact inventory extension) + `backend/app/term1/models.py` (recommended ORM parity) + migration file are the integration-design surface, owned by the single named migration owner + core integration owner; **A1.2 touches none of these**.

## 5. Recommended linear migration order (future, post-approval)

```
01 … 08 (accepted, protected) → scaffold revision (dormant; explicit operator upgrade; zero rows) → C3 revision (re-dated/re-parented provisional 09)
```
Then, only under a separate A3 grant, the offline activation transaction performs the barrier swap without touching the Alembic graph. C4/C5 downstream and unproposed here.

## 6. Ownership boundaries

Unchanged: A1 owns `ai/`, `term1_ai_worker/`, A1 docs/tests; C3 owns its own paths; single migration owner for scaffold+C3 as one reviewed sequence; single core integration owner for shared seams; Central Engineering selected M′ (A1.2-R2) and freezes revision IDs at integration. This forecast expresses analysis plus the recorded CE selection, not an implementation approval.

## 7. Explicit non-actions of this forecast

No migration files created; no revision IDs allocated or reserved; no C3 code/contract/test paths touched beyond the published CP01-R1 packet; no startup-verifier edits; no models edits; no A1 implementation beyond the A1.2-R2 commits; no merge, no activation, no publication path opened, no A2/A3 consequence.

## 8. Open CE decisions this forecast depends on

1. ~~Scenario selection (N′ vs M′)~~ — **SELECTED: M′**, subject to final implementation design review (A1.2-R2). N′ rejected.
2. ~~ORM-metadata vs raw-SQL ownership~~ — **recommended: ORM metadata parity** (with a narrow written-justification escape hatch only); raw-SQL-only is not the recommendation. Final decision at integration review.
3. Named migration owner + core integration owner for the scaffold/verifier/tests unit.
4. C3 revision re-dating/parenting at integration.
5. Populated-database upgrade verification scope (synthetic fixture restore procedure; row digests + counts as directed).
6. Whether the accepted revision-08 database receives the explicit scaffold upgrade at all before C3, or the scaffold ships with C3 as one reviewed integration; and the design of the 08-checkpoint verification mode (correction 3).
7. The anti-rollback high-water mechanism (correction 5) and the exact per-state trigger inventory matrix (correction 4) — integration-design artifacts frozen at review.
