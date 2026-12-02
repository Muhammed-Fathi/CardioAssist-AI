# Term 1 — Unified C3 Integration Return (2026-12-02)

- **Status:** `INTEGRATION_CANDIDATE_BUILT` — one real unified tree, published on the integration branch only, **stopped for independent Central review**. Nothing here is merged, activated or accepted.
- **Branch:** `arena/4cda2423-cardioassist-ai` (environment-assigned integration branch; branched from `070aff26` of `delivery/term1-prototype`). `main` and `delivery/term1-prototype` are untouched.
- **Governance (frozen, unchanged):** `A2=NOT_RUN` · `A3=NOT_AUTHORIZED` · `B=NOT_AUTHORIZED` · `C4=NOT_ACCEPTED` · `G1=NOT_RATIFIED` · `G2=NOT_AUTHORIZED`. No clinical claim, no Streamlit surface, no real patient data, no signing keys, no owner-database access.
- **Evidence class:** Linux, Python 3.11.2, project virtualenv, **disposable databases only** (every database created under a temporary directory and dropped). Native Windows verification is §9 — not yet run.

---

## 1. Branch, remote HEAD and tree

| Item | Value |
|------|-------|
| Branch | `arena/4cda2423-cardioassist-ai` |
| Integration base (merge of Arena 1) | `584bdd20cb862b2387fc3911e7a1cc3890201e23` (tree `c772aad2c6cdcc45affb3eee015c5528d507906b`) |
| Return commit (this work) | `2815a0bdef8ec70d1b7efc34b6590268b2704acd` |
| Remote | `origin https://github.com/Muhammed-Fathi/CardioAssist-AI.git`, pushed `18fc9e2..2815a0b` (fast-forward, no force) |
| Recoverable history | `cc4782ff` → `4d88a01` → `18fc9e2` → `584bdd2` (merge `c3c1705`) → `2815a0b` |
| Not touched | `main`, `delivery/term1-prototype`, Arena 1's and Arena 2's published branches |

## 2. Source identities composed into the tree

| Source | Identity | What it contributed |
|--------|----------|---------------------|
| C2 accepted | `070aff26aaadf58757c10b2902f655d8feae26b7` | C1 + C2 routes, ORM, migrations `20261017_01 … 20261128_08`, SAFE_SCOPE barrier |
| Arena 1 (A1) | `c3c1705` (merged by `584bdd2`) | `20261201_09` dormant scaffold, real-app integration, protected loading seam, inference completion writer |
| Arena 2 (C3 candidate) | `18fc9e2` | C3 routes, service, SQLAlchemy adapter, audit vocabulary, schema DDL, OpenAPI candidate |
| Integration | `2815a0b` | shared ORM pointer, revision `20261202_10`, single trigger inventory, composed OpenAPI, verification entry point |

No source branch was rewritten; the merge into the integration branch is the only crossing point.

## 3. Changed-file inventory and ownership

Ownership: **[I]** integration (Central Engineering), **[A1]** Arena 1 surface reused unchanged, **[A2]** Arena 2 C3 package.

| File | Ownership | Change |
|------|-----------|--------|
| `backend/app/storage/schema_triggers.py` | **[I]** new | THE reviewed trigger inventory of the head (42), observed-trigger helper, `trigger_inventory_problems` (missing/modified/unexpected, no allowlist) |
| `backend/app/storage/database.py` | **[I]** | `_verify_c2_triggers` → `_verify_trigger_inventory`; A1 verifier reuses the same inventory (subtraction of `C3_TRIGGER_NAMES` removed); C3 metadata import kept |
| `backend/app/term1_c3_doctor_workflow/integration_patch.py` | **[A2]/[I]** | detects the integrated shape (`DATABASE_UNIFIED_ANCHOR`) and asserts it instead of re-assembling a per-verifier inventory |
| `backend/app/term1/actual_integration.py` | **[A1]** | docstring only: records that A1 is the inference completion writer (owns `INFERENCE_RUNNING → INFERENCE_SUCCEEDED`, never `PENDING_REVIEW`) |
| `backend/app/term1/models.py` | **[I]** | `Assessment.current_review_id` + unique pair + reciprocal deferred FK + two review CHECKs (ORM-write-excluded; C3 reads/writes via SQL) |
| `backend/app/term1/constants.py` | **[I]** | four C3 workflow event labels + C3 audit subject types appended |
| `backend/app/term1/openapi.py` | **[I]** | `C3_OPERATIONS` (11, literal) added to `SERVED_OPERATIONS` → 45 operations / 43 paths |
| `backend/app/main.py` | **[I]** | mounts C3 routes, composes OpenAPI after the served renderer |
| `backend/app/term1/api.py` | **[A1]** | unchanged in behaviour (existing 37-key result contract; no second protocol) |
| `backend/app/term1_c3_doctor_workflow/schema_ddl.py` | **[A2]** | single source of C3 DDL (4 tables, 4 indexes, 14 trigger definitions) |
| `backend/app/term1_c3_doctor_workflow/migration_candidate.py` | **[A2]** | renumbered to the reserved successor `20261202_11`; disposable-DB helper retained |
| `backend/migrations/versions/20261202_10_c3_shared_workflow.py` | **[I]** new | real Alembic revision, parent `20261201_09`, `_guard_preconditions` |
| `backend/migrations/candidates/20261202_11_a3_actual_integration_candidate.py` | **[A1]** moved | reserved successor parked OUTSIDE the graph |
| `backend/migrations/candidates/README.md` | **[I]** | reservation note |
| `scripts/verify_term1_integrated.py` | **[I]** new | §7 reproducible entry point (10 areas, JSON report) |
| `tests/backend/c3/test_startup_trigger_inventory.py` | **[I]** new | 30 negative/positive trigger-inventory tests |
| `tests/backend/c3/test_integrated_verification_entrypoint.py` | **[I]** new | pins the 10 areas, runs the CLI |
| `tests/backend/c3/{conftest,test_a1_compatibility,test_migration_preservation,test_orm_migration_parity}.py` | **[I]** | reconciled to revision `20261202_10`, head chain, parity counts |
| `tests/backend/c2/test_a1_4_dormant_scaffold.py` | **[I]** | 36 tests at the head; single-head and populated-chain proofs moved to `20261202_10` |
| `tests/backend/c2_core/{test_c2_schema,test_c2_openapi}.py`, `tests/backend/c2/test_c2_scope_boundary.py` | **[I]** | 42 triggers, 45 operations, version literal |
| `tests/backend/{test_persistence,test_openapi_http,test_inference_provider}.py`, `tests/backend/c1/{test_c1_contracts,test_c1_migrations}.py` | **[I]** | C3 tables/indexes, 45-operation surface, 43 paths, downgrade refusal |
| `tests/experiments/test_term1_actual_application_integration.py` | **[A1]** | reconciled to the integrated head |

No dataset, model, preprocessing, calibration, SHAP/LIME artifact was modified (nothing under `ai/`, `term1_ai_worker/` data paths, `var/`, or artifact manifests changed).

## 4. Linear migration graph

```
20261017_01 → 20261126_02 → 03 → 04 → 05 → 06 → 20261128_07 → 20261128_08
    → 20261201_09 (A1 dormant scaffold)  → 20261202_10 (C3, HEAD)
reserved: 20261202_11 (A3 candidate) — parent 20261202_10, parked in backend/migrations/candidates/, NOT in versions/
```

- `ScriptDirectory.get_heads() == ('20261202_10',)` — one head, no competing heads.
- `20261202_10` refuses a database that is not at exactly `20261201_09`, refuses if the barrier is missing/altered, refuses if any C3 table already exists, and refuses if the pointer column is already present.
- Revision 10 refuses in-place downgrade (`no supported downgrade: it introduces durable C3 clinical-workflow evidence`); downgrade evidence is produced only by an explicit disposable drop + re-stamp inside the test.
- C3 DDL exists in exactly one module; no revision carries an inline copy (asserted).

## 5. Route / OpenAPI inventory

| Group | Operations | Paths |
|-------|-----------:|------:|
| Legacy | 2 | 2 |
| C1 | 20 | 20 |
| C2 core | 5 | 5 |
| C2 documents | 7 | 7 |
| **C3** | **11** | **9** (`/documents` carries 2 of them) |
| **Served total** | **45** | **43** |

The 11 C3 operations: `GET /v1/doctor/patients`, `GET /v1/doctor/assignments/{id}/assessments`, `POST /v1/assessments/{id}/reviews`, `POST /v1/assessments/{id}/follow-up`, `GET /v1/me/messages`, `GET /v1/me/notifications`, `POST /v1/me/notifications/{id}/read`, `GET /v1/me/history`, `GET /v1/doctor/assignments/{id}/history`, `GET /v1/doctor/assignments/{id}/documents/{id}/content`, `POST /v1/doctor/assignments/{id}/assessments/{id}/documents/{id}/acknowledge`.

The served literal `openapi.SERVED_OPERATIONS` is asserted equal to the C3 contract candidate's `C3_OPERATIONS` and to the HTTP-served document; the 37-key stored result contract (`RESULT_STORED_KEYS`) is unchanged — no second protocol.

## 6. Reproducible commands and observed results

All commands from the repository root, inside `.venv`.

| Command | Observed |
|---------|----------|
| `python -m pytest tests/backend -q` | **1569 passed, 19 skipped, 30 subtests passed** in 748 s (exit 0) |
| `python -m pytest tests/backend/c3 -q` | **121 passed, 5 skipped** |
| `python -m pytest tests/backend/c3/test_startup_trigger_inventory.py -q` | **30 passed** |
| `python -m pytest tests/backend/c2/test_a1_4_dormant_scaffold.py -q` | **36 passed** |
| `python -m pytest tests/backend/c2_core/test_c2_schema.py -q` | passed (42 triggers, head literal) |
| `python -m pytest tests/backend/test_persistence.py -q` | **24 passed** |
| `python -m pytest tests/backend/test_openapi_http.py tests/backend/test_inference_provider.py tests/backend/c1 -q` | passed (45 ops / 43 paths / 35 provider tests / C1 contracts) |
| `python scripts/verify_term1_integrated.py --json /tmp/integrated.json` | **10/10 areas passed** |
| `ruff check backend/app/storage/schema_triggers.py backend/app/term1_c3_doctor_workflow tests/backend/c3 scripts/verify_term1_integrated.py` | clean |

`scripts/verify_term1_integrated.py` areas and what each executes:

| # | Area | Evidence |
|---|------|----------|
| 1 | sources | branch, HEAD, tree, the three source SHAs, tracked-tree status |
| 2 | migration | single head, parent `20261201_09`, linear chain, reserved successor outside `versions/`, fresh `head` upgrade, integrity + FK check, scaffold `DISABLED` |
| 3 | preservation | populated `20261128_08` → `head`: only `a3_activation_state` + 4 C3 tables added, per-table row digests unchanged |
| 4 | parity | `verify_schema()` on the genuine head; C3 tables mapped by the shared ORM; 4 C3 indexes; 42 triggers; dormant singleton intact |
| 5 | triggers | 42 reviewed triggers; missing / modified / unexpected each refuse startup |
| 6 | barrier | barrier installed and byte-exact vs. the frozen C2 definition; no `tr_result_insert_guard`; a fabricated `inference_result` insert is refused at runtime by `inference_result_publication_not_authorized` and nothing is persisted |
| 7 | startup | mismatched revision stamp refuses; a missing C3 table refuses; genuine head starts clean |
| 8 | routes | 45 operations / 43 paths / 11 C3, served == candidate contract, 37 keys; executes `test_openapi_http` (valid document, every `$ref` resolves) and `test_openapi_candidate` |
| 9 | contracts | review, document-ack, follow-up, messages, notifications, notification read, history, doctor history/patients/assessments/document content served; executes `c3/test_workflow`, `test_routes_database`, `test_validation_pagination`, `test_authorization` (52 passed); patient surface status-only |
| 10 | workflow | completion writer never writes `PENDING_REVIEW`; pointer trigger requires a matching review row and one `0 → 1` version step; executes the demonstration workflow (`A1 completion → C3 review CAS → PENDING_REVIEW`, 3 passed) plus the real-inference provider suite (35 passed) |

Fabricated payload vs. real inference: the workflow tests persist a **fabricated** 37-key result to exercise durability; `tests/backend/test_inference_provider.py` exercises the configured provider. Neither is C4 acceptance evidence and the script claims none.

## 7. Trigger negative evidence (observed)

Every case below ran on a disposable head database, then startup verification was run and the database re-fingerprinted.

| Tampering | Refusal text (observed) |
|-----------|-------------------------|
| Drop each of the 13 additive C3 triggers (13 cases) | `Database trigger verification failed (expected triggers missing: <name>)` |
| Drop `tr_result_insert_forbidden` / `tr_assessment_pointer_update` / `tr_assessment_scope_insert` / `tr_attempt_insert_guard` | `expected triggers missing: <name>` |
| Drop a DOC trigger | `expected triggers missing: <name>` |
| Recreate a required trigger with one altered token (barrier, pointer, 3 C3 triggers) | `trigger modified: <name>` |
| Add `tr_synthetic_unreviewed` | `unexpected triggers: tr_synthetic_unreviewed` |
| Replace the barrier with a conditional `tr_result_insert_guard` | `expected triggers missing: tr_result_insert_forbidden` **and** `unexpected triggers: tr_result_insert_guard` |
| `trigger_inventory_problems` on a triple-tampered map | exactly 3 problems: one missing, one modified, one unexpected |
| `inspect.signature(trigger_inventory_problems)` | `('actual',)` — no allowlist parameter can widen the expectation |

In every refusal the `sqlite_master` fingerprint and the `alembic_version` stamp were byte-identical before and after: startup never repairs, never stamps, never activates.

## 8. Predecessor and restart evidence

- **Predecessor rows:** a populated `20261128_08` database (account, doctor profile, identity, patient profile, health profile) upgraded to `head` kept every predecessor table and every row digest identical; the only new tables are `a3_activation_state` and the four C3 tables. The same property is proven in `tests/backend/c2/test_a1_4_dormant_scaffold.py` (chain populated at the head, 4 C3 tables empty) and in `tests/backend/c3/test_migration_preservation.py` (predecessor rows preserved across `09 → 10`).
- **Restart:** re-running the graph on a populated head database is a no-op (no drift, no re-created objects); `Database.verify_schema()` succeeds on restart; `alembic_version == ('20261202_10',)`, `PRAGMA integrity_check = ok`, `PRAGMA foreign_key_check` empty.
- **Fail-closed:** a `/`-stamped mismatch (`20261201_09` with a C3 schema) refuses with `revision mismatch`; a dropped C3 table refuses with `missing required tables`; a half-migrated database (`09` DDL without seed row) refuses without repair, and the documented operator recovery (explicit drop + re-apply) preserves all predecessor rows.

## 9. Consolidated Windows verification selection (owner environment, not yet run)

One selection, to be run on native Windows Python 3.12 after checking out `2815a0b` (clean tree):

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -r backend/requirements.txt -r backend/requirements-dev.txt
.\.venv\Scripts\python -m pip check
.\.venv\Scripts\python scripts/verify_sources.py
.\.venv\Scripts\python -m pytest tests/backend -q
.\.venv\Scripts\python -m pytest tests/backend/c3 -q
.\.venv\Scripts\python scripts/verify_term1_integrated.py --json "$env:LOCALAPPDATA\term1-integrated.json"
.\.venv\Scripts\python -m ruff check backend/app/storage/schema_triggers.py backend/app/term1_c3_doctor_workflow tests/backend/c3 scripts/verify_term1_integrated.py
```

Expected on Windows: the same counts as §6 (`tests/backend` 1569 passed / 19 skipped; `tests/backend/c3` 121 passed / 5 skipped; integrated 10/10). Do not delete local files on failure; retain the worktree and the JSON report.

## 10. Remaining dependencies and open items

1. **Independent Central review** of this branch. Nothing is merged anywhere; `main` and `delivery/term1-prototype` remain untouched.
2. **Native Windows evidence** (§9) — the only evidence class still missing for this return.
3. **A1 completion-writer coordination (§4):** the writer stays Arena 1's. Integration did not duplicate it and did not activate it; the handoff point is documented in `actual_integration.complete_success`. Any change to `INFERENCE_RUNNING → INFERENCE_SUCCEEDED` must come from Arena 1.
4. **Shared interface dependency (recorded):** the shared `Assessment` ORM mapping now declares `current_review_id`, so the write path must never emit that column before the C3 revision is applied (C3 reads/writes it via SQL only). Consequence: a populated-chain preservation test cannot create its chain with ORM writes at the predecessor; row preservation at the predecessor is proven by digest comparison in `tests/backend/c3/test_migration_preservation.py`.
5. **Reserved successor `20261202_11`** (A3) stays outside the graph; it may be dropped in only by the authorized publication, never in parallel with a divergent head.
6. **Not authorized, not claimed:** A3 activation, B patient display, Streamlit surface, C4 acceptance, real patient data, real signing keys, owner-database mutation. The activation row remains the seeded `DISABLED` singleton on every database this work created.
