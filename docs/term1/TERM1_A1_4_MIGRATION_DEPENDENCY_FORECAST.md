# Term 1 A1.4 — Migration dependency forecast vs Arena 2 C3 (readiness only)

- **Date:** 2026-12-01 (UTC) · **Branch:** `arena/86a17d3f-cardioassist-ai`
- **Status:** `FORECAST_ONLY` — authorizes nothing, reserves nothing, implements nothing
- **Source of Arena 2 state:** `arena/4cda2423-cardioassist-ai`, FETCH_HEAD `409f1401065aba19e1ed5f0a6aa6731f472d9937`
  (`docs: publish C3 readiness CP01-R1`, the only commit ahead of the accepted C2 baseline
  `070aff26aaadf58757c10b2902f655d8feae26b7`); C2 baseline tree `68d238dea2a1ad01adc1768e9f5c75029712a559`.
  This forecast reads the published CP01-R1 readiness packet only; it does not edit it, and it does
  not inspect C3 candidate code beyond the published contract/schema inventory. C3 implementation
  remains unauthorized (`READINESS_ONLY`).
- **Purpose:** give Central Engineering the A1-side facts needed to answer CP01-R1 open decision
  **CE-C3-R1-04 — order C3 migration against future A1 activation/persistence DDL**, and to
  pre-agree the linear chain and ownership boundaries before either side authors any revision.

---

## 1. Direct answer

1. **The A1 workstream as it exists today requires NO Alembic revision.** A1.1 (all rounds) and the
   A1.2 conditional architecture are pure verification code: no new tables, columns, constraints or
   triggers; no reads or writes of any database; runtime persistence is `NONE`. PR #150's path
   inventory contains no `backend/migrations/**` path (consistent with the C3 packet's CE-C3-R1-09
   observation, which the owner re-verified at `a43c063bc8cbc48cc053dcd403a66e632ead5e61`).
2. **Durable activation/publication for A3 is, under the currently leading proposal (R3), NOT an
   Alembic revision at all.** `TERM1_A1_R3_EXACT_ACTIVATION_PROPOSAL.md` §"Exact proposed state DDL
   and triggers" creates `a3_activation_state` + its guard triggers and replaces
   `tr_result_insert_forbidden` with `tr_result_insert_a3_guard` **inside the offline, explicit,
   separately authorized activation transaction** — never via `alembic upgrade`, startup, HTTP, or
   any normal application path. If CE ratifies that design, the Alembic graph is unchanged by A3.
3. **A different, explicitly unratified alternative exists** in
   `TERM1_A1_PRODUCER_EVIDENCE_AMENDMENT_PROPOSED.md` ("Publication / exact-tree issue"): a dormant,
   additive Alembic revision authored and reviewed in the *same tree* as the A2 candidate, applied
   only by the separately authorized offline A3 activation. If CE/owner select that alternative
   instead, then exactly **one** new revision is required and it must precede C3 (§3 below).
4. Therefore: **no Alembic revision is required by current A1 scope; whether A3 ever consumes a
   revision is an open CE decision between two published proposals. No revision number is reserved
   here or by the A1 workstream. `20261129_09_c3_clinical_workflow` remains provisional exactly as
   CP01-R1 states; C3 readiness is not blocked by A1 on schema grounds today.**

## 2. Current migration chain (unmodified, verified)

`20261017_01_monitoring_persistence` → `20261126_02_identity_auth` → `20261126_03_visit_invitation` →
`20261126_04_assignment_consent` → `20261126_05_enrollment_redemption` → `20261126_06_pepper_binding`
→ `20261128_07_c2_clinical_intake_inference` → `20261128_08_c2_documents_ocr` (single head).

Protected, uneditable: `01`–`08` (all of them), including the SAFE_SCOPE barrier
`tr_result_insert_forbidden` on `inference_result` (migration 07; unchanged by 08, which only
replaces the assessment-scope and attempt-insert guards and appends document/OCR triggers).

## 3. Affected tables, constraints and triggers — per scenario

### Scenario N (no A1 DDL — R3 offline activation; current leading proposal)

- Schema after activation: base schema **plus** `a3_activation_state` (singleton CHECK(singleton=1);
  state `ACTIVE|REVOKED`; deployment/grant ids; grant/a2-evidence digests; commit/tree; manifest/
  source SHA-256; `allowed_sources_json`; `sibling_sha256s_json`; monotonic `revocation_epoch`;
  freshness digest/deadline; grant expiry) and triggers `tr_a3_state_no_delete`,
  `tr_a3_state_guard`, and exactly one of `tr_result_insert_a3_guard` (ACTIVE) **or** the
  byte-for-byte accepted unconditional `tr_result_insert_forbidden` (REVOKED/disabled).
- `assessment` / `inference_attempt` / `inference_result` rows: **no column or constraint changes**;
  only the single INSERT barrier on `inference_result` is swapped, transactionally, with the state
  table in the same `BEGIN IMMEDIATE`. All v1 immutability/pointer/no-delete triggers remain exact.
- 15 C2 triggers (07) + 14 document triggers / replaced guards (08) are untouched. No data
  backfill. Rollback policy: offline restore from verified backup, never auto-downgrade; populated
  DBs refuse downgrade (RB-C1 policy preserved).
- Alembic: **zero revisions**; `alembic check` semantics unchanged; startup schema verification
  gains a three-state (disabled/active/revoked) exact-object check with fail-closed startup; this is
  application code, not a migration.
- **Ordering impact on C3: none.** C3 may be authored as the next revision after 08.

### Scenario M (dormant additive A1 migration selected by CE — unratified alternative)

- Exactly one revision, e.g. `20261129_09_a1_activation_scaffold.py` (number illustrative, **not
  reserved**): creates the dormant `a3_activation_state` and its guard triggers **only**, does not
  swap `tr_result_insert_forbidden`, is never applied by upgrade paths (offline activation only).
  No other DDL. Downgrade restores exact 08 state; populated DB refuses loss.
- **Ordering impact on C3: mandatory.** Chain must become
  `08 → A1 scaffold → C3`. C3's provisional `20261129_09` is then wrong in number *and* parent and
  must be re-dated/re-parented at integration review; it may not be kept.
- One Alembic head only; the two revisions share migration ownership and must be reviewed as one
  unit; no parallel heads.

### Common to both scenarios

- No existing table is altered in place (SQLite batch rebuild concerns stay with C3's assessment
  review-state work per CE-C3-R1-03, not with A1).
- `tr_result_insert_forbidden` must remain present and byte-exact in every non-activated database
  state; neither A1 nor C3 may weaken it, and C3's D3/D4 tests may not fabricate results to bypass
  it.
- A2 evidence is **outside** the database: no DDL, no rows; `runtime_persistence=NONE`.

## 4. Proposed affected shared-integration files (both scenarios)

| File | Scenario N | Scenario M | Notes |
|---|---|---|---|
| `backend/migrations/versions/20261129_*` | none | one new dormant revision | Scenario M only; single migration owner |
| `backend/migrations/env.py` | unchanged | unchanged (offline command path, not alembic) | |
| `backend/app/term1/triggers.py` | startup verifier gains state-machine acceptance of exactly one barrier + state table | same | core integration owner, sole editor |
| `backend/app/storage/database.py` | `verify_schema` extension for the three states | same | core integration owner |
| `backend/app/term1/models.py` | none (state table read via raw SQL/state module, not ORM, or ORM parity review if added) | same | if ORM added, models/migration parity tests mandatory |
| `backend/app/main.py` | startup verification wiring | same | core integration owner |
| `backend/app/term1/assessments.py` / `c2_authz.py` / `idempotency.py` / `audit.py` | none | none | A1 does not touch dispatch/authz |
| `shared/contracts/**` | none | none | A3 contract = envelope specs + startup SQL, not OpenAPI |
| `tests/backend/c2_core/test_c2_schema.py`, `tests/backend/c1/test_c1_migrations.py` | assert state-machine acceptance alongside the barrier | assert dormant revision chain 08→A1 | never delete/weaken SAFE_SCOPE assertions |
| `tests/backend/a3/` (new) | activation-state/trigger/crash/race tests | extension of the above | owner of A3 scope — not authorized yet |

A1.2 adds **no** file in any of these rows; it is confined to `term1_ai_worker/` + `tests/experiments/` + `docs/term1/`.

## 5. Recommended linear migration order (both worlds, future)

```
01 monitoring ─ 02 identity_auth ─ 03 visit_invitation ─ 04 assignment_consent ─
05 enrollment_redemption ─ 06 pepper_binding ─ 07 c2_clinical_intake_inference ─
08 c2_documents_ocr ─┬─ Scenario N: ── 09 C3 (only with separate C3 grant+CE ordering decision)
                     └─ Scenario M: ── 09 A1 scaffold (dormant; never auto-applied) ── 10 C3
```

Then, only under a separate A3 grant, the offline activation transaction swaps the barrier in place
without touching the Alembic graph (both scenarios). C4/C5 remain downstream and unproposed here.

## 6. Exact ownership boundaries (aligned with CP01-R1 §8)

- **Arena 1 / A1 owner:** `ai/`, `term1_ai_worker/`, A1 docs/tests, any *future* A1 activation
  mechanism (R3 offline command or the Scenario M scaffold) under a separate A3/CE decision. A1 does
  not own C3 paths and must not create/reserve revisions today.
- **Arena 2 / C3:** `backend/app/term1_c3/`, `shared/contracts/term1/` (new C3 modules),
  `tests/backend/c3/`, DOC8/DOC9 narrow extensions, and (after the ordering decision) the single C3
  revision. C3 does not own A1 paths and must not edit `ai/`, `term1_ai_worker/`, or migrations 01–08.
- **Single migration owner (named by CE):** the one C3 revision, or (Scenario M) the A1 scaffold
  **and** C3 revisions as one reviewed unit; owns ORM/migration parity, populated-upgrade preservation
  and downgrade restoration.
- **Single core integration owner (named by CE):** `main.py`, `term1/models.py`, `constants.py`,
  `errors.py`, `audit.py`, `openapi.py`, `triggers.py`, `assessments.py`, `c2_authz.py`,
  `idempotency.py`, `storage/database.py`, `migrations/env.py`, error/operation inventories — the
  shared seams both sides will touch; serialized edits only, after re-fetching both heads.
- **Central Engineering:** selects Scenario N vs M (resolves CE-C3-R1-04), names the migration owner
  and integrator, freezes revision IDs at integration time. This forecast expresses a recommendation,
  not a decision.

## 7. Recommendation (for CE decision; not executed)

Adopt **Scenario N** (R3 offline activation, no Alembic revision) as the default ordering decision:
it keeps migration history append-only, preserves "no automatic migration during A1/A2", satisfies
the SAFE_SCOPE exact-tree constraint for the A2/A3 boundary, and unblocks C3 at `09` without waiting
on A3. Scenario M remains viable but strictly ordered and strictly dormant; if selected, C3 slips
behind it by construction. Either way:

1. C3 may proceed to contract/schema freeze documentation only, per CP01-R1;
2. no revision is authored or reserved by either side before the CE ordering decision;
3. at integration, both exact heads are re-fetched, ancestry-verified and inventoried before any
   numbering or parent assignment; a second Alembic head is a hard stop;
4. neither side weakens `tr_result_insert_forbidden`, the C2 trigger inventory, or the pre-C3
   34-operation allowlist;
5. A2 remains `NOT_RUN`; A3 and B remain unauthorized; C3 remains `READINESS_ONLY`.

## 8. Explicit non-actions of this forecast

No migration files created; no revision IDs allocated (`20261129_09` referenced, not reserved); no
C3 code/contract/test paths touched or inspected beyond the published CP01-R1 packet and the
accepted 01–08 chain; no A1 implementation beyond the A1.2 commit it accompanies; no merge, no
activation, no publication path opened.
