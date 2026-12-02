# Term 1 — Final Unified Synchronization and Integration Closure (§8 return)

- **Directive:** Central Engineering, 2026-12-02 — *Final Unified Synchronization and Integration Closure*.
- **Replies to dispositions:** `INTEGRATION_IMPLEMENTATION=COMPLETE_CANDIDATE`,
  `TRIGGER_INVENTORY_CORRECTION=ACCEPTED_IN_PRINCIPLE`, `C3_LINEAR_MIGRATION=RECEIVED`,
  `FINAL_SOURCE_SYNCHRONIZATION=REQUIRED` (`DELIVERED`), `WINDOWS_VERIFICATION=HOLD` (`HELD`).
- **Status:** synchronized candidate published for **independent Central Engineering review**.
  No owner execution is requested; no merge into `main` or `delivery/term1-prototype`.
- **Gate statuses:** `A2=NOT_RUN`, `A3=NOT_AUTHORIZED`, `B=NOT_AUTHORIZED`, historical admission
  `CLOSED`, C4 **not** accepted.

---

## 1. Branch, HEAD and tree

| Item | Value |
|---|---|
| Branch | `arena/4cda2423-cardioassist-ai` (base `delivery/term1-prototype` @ `070aff26`) |
| HEAD | tip of the published branch — this document ships *inside* that commit, so its own hash cannot be embedded here (it would change the hash). Resolve it exactly with `git rev-parse origin/arena/4cda2423-cardioassist-ai`; the batch handoff reports the concrete `HEAD`/tree pair for this delivery. |
| Tree | `git rev-parse 'HEAD^{tree}'` at that tip; the code content of the tip is the tree of `4d597f3` (everything after it is documentation/verifier-evidence only). |
| Published ref | `origin/arena/4cda2423-cardioassist-ai` = HEAD (fast-forward push of this branch only) |
| History op | non-fast-forward **merge commit** `26f198b` (parents `18e4762`, `981fbf9`, tree `28df9b26e61f0d53ca1fefb56a24e9c53647bd34`) — no force-push, no reset, no rewrite of either source branch |
| Migration head | `20261202_10` (single head) |

Commit chain on the branch (oldest → newest):

```
070aff26 (base, accepted C2)
  ├─ cc4782f 4d88a01 18fc9e2 584bdd2 2815a0b 18e4762   (Arena 2 C3 package)
  └─ c3c1705 f7fab33 … 981fbf9                          (Arena 1 latest A1)
26f198b  merge of the two (A1 implementation + C3 package)
5e0deaf  synchronization: ownership correction, atomic migration, failure-window proofs
9981d8c  §7 Windows verification script
4d597f3  §7 Windows preparation doc + source-identity proof in the verifier
<tip>    this §8 return (documentation only)
```

## 2. Proof both source identities are preserved

| Source | Commit | Tree | Status |
|---|---|---|---|
| Arena 1 (latest A1) | `981fbf987a73c95fc13a1dae23d6d1c045dfbd1b` | `f41c1fb0b7f7d91cce0b6a4772fae19233c5ffa1` | merged by `26f198b`; object unmodified; tree re-resolves; ancestor of HEAD |
| Arena 2 (C3 package) | `18e47628434b7159dc1f9c3030aaccf3a3e323ac` | — | first parent of `26f198b`; all of its published commits (`cc4782f`, `4d88a01`, `18fc9e2`, `584bdd2`, `2815a0b`) remain ancestors of HEAD |
| Base (accepted C2) | `070aff26aaadf58757c10b2902f655d8feae26b7` | — | ancestor, unchanged |

Reproduced by `scripts/verify_term1_integrated.py` (area 1), which *checks* rather than asserts:
the A1 object resolves to its recorded tree, is an ancestor of HEAD, and A1's own
implementation files are compared byte-for-byte with the working tree.

## 3. Changed-file inventory

Merge `26f198b` took A1's tree as the base and replaced the five C3-owned paths with the C3
package versions. Overlap set (4 paths) and resolution:

| Path | Resolution |
|---|---|
| `backend/app/term1/actual_integration.py` | **A1 owns it.** A1's `complete_success` (PENDING_REVIEW landing, `authenticated_identity`, integrity gates, `reconcile_completion`) kept verbatim; only the ownership docstring/projection commentary reconciled to the corrected directive (`5e0deaf`). |
| `tests/experiments/test_term1_actual_application_integration.py` | **A1 owns it.** Only the migration-graph test reconciled: it now asserts a single head + the reserved successor outside `versions/` (it previously asserted HEAD == `20261201_09`, which the linear C3 migration invalidates). |
| `backend/migrations/candidates/20261202_11_a3_actual_integration_candidate.py` | A1's candidate kept; parent identity reconciled to the operative C3 head; still **outside** `versions/`, unauthorized. |
| `backend/migrations/candidates/README.md` | Reconciled prose (operative head is `20261202_10` on this branch). |

Paths whose final content is *not* either source (post-merge reconciliation, `5e0deaf`, `9981d8c`,
`4d597f3`):

| Path | Why |
|---|---|
| `backend/app/term1_c3_doctor_workflow/completion.py` | C3-owned file, restored from `18e4762`; ownership prose + `COMPLETION_OWNED_TRANSITION` (+`C3_OWNED_TRANSITION` alias) updated to the corrected directive. |
| `backend/migrations/versions/20261202_10_c3_shared_workflow.py` | Restored from `18e4762`; rewritten to be atomic with the stamp (see §6). |
| `backend/migrations/env.py` | `transactional_ddl` + `transaction_per_migration` for SQLite. |
| `scripts/verify_term1_integrated.py` | Restored from `18e4762`; area 2/10 reconciled to the directive and to A1's latest evidence classes; area 1 now proves source identities. |
| `tests/backend/c3/{a1_support,test_a1_compatibility}.py` | Restored from `18e4762`; A1's latest signature + cross-bound grant fixture. |
| `tests/backend/c3/test_migration_failure_window.py` | New (§6). |
| `tests/experiments/test_term1_a1_5_integration_candidate.py` | A1-owned; inertness assertion qualified to A1's own module paths, because `main.py` legitimately composes the C3 package on the unified branch. |
| `scripts/verify_term1_unified_windows.ps1` | New (§7). |
| `docs/term1/TERM1_UNIFIED_WINDOWS_PREPARATION_20261202.md`, this return | New. |

Nothing was deleted. A1's 25 `term1_ai_worker/` paths, its integrity gates, protected loading,
latest tests and evidence classes are all present.

## 4. Conflict decisions (explicit)

1. **Directory-level `modify/delete` conflicts** (`backend/app/term1_c3_doctor_workflow/*`,
   `backend/migrations/versions/20261202_10_*`, `scripts/verify_term1_integrated.py`,
   `tests/backend/c3/*`, `docs/term1/c3_contract_freeze/*`, `backend/app/storage/schema_triggers.py`):
   A1's branch deleted them (they were never part of A1's implementation). Resolved as
   **add/add in favour of the C3 package** for the C3-owned paths, because A1 never owned them —
   this is not "old integrated code overwriting newer A1 code"; the reverse direction was
   explicitly rejected for the four A1-owned paths above.
2. **`assessment` ORM mapping**: `current_review_id` is mapped in `models.py`; pre-C3 writes are
   preserved (proven by the row-digest preservation test and the startup parity check).
3. **Trigger inventory**: one reviewed inventory (`backend/app/storage/schema_triggers.py`),
   **42** triggers, no C3 allowlist, unconditional barrier `tr_result_insert_forbidden`.
4. **`main.py` / C3 composition**: A1's `main.py` (which composes the C3 router) retained.
5. **A3 candidate uniqueness**: the candidate identity `20261202_11` stays outside `versions/`
   and is unauthorized; no graph revision references it.

## 5. Corrected workflow ownership (observed evidence)

The owner is the **inference completion lifecycle**, atomically, before D3:

`(1) insert result → (2) assessment → INFERENCE_SUCCEEDED → (3) attempt → SUCCEEDED →
(4) assessment → PENDING_REVIEW (review_state='NOT_REVIEWED', review_version=0,
current_review_id NULL) → (5) audit event → (6) precommit recheck`.

Observed:
- `tests/experiments/test_term1_actual_application_integration.py` — **42 passed**; the real app
  lands `PENDING_REVIEW` in the completion transaction and the ordering above is enforced by the
  actual triggers (a reordered attempt aborts).
- `tests/backend/c3/test_a1_compatibility.py` — **10 passed**; `PENDING_REVIEW` receipts are
  admitted, `INFERENCE_SUCCEEDED` remains admitted **only** as the documented compatibility
  recovery for a pre-directive completion.
- C3's independent review CAS is unchanged in authority: it still requires
  `NOT_REVIEWED`/version 0 and transitions only `review_state`/`review_version`/
  `current_review_id` (`tr_assessment_review_insert_guard`, `tr_assessment_pointer_update`
  inspected at HEAD; `PENDING_REVIEW` is admitted by the guard's `a.status = 'PENDING_REVIEW'`
  predicate and does **not** widen `review_state`). `PENDING_REVIEW ≠ reviewed`.
- `scripts/verify_term1_integrated.py` area 10 asserts on *assignments* (no review column is
  written by completion) and on the corrected order, not on prose.

## 6. Migration graph and failure-window evidence

Graph (linear, single head): `20261017_01 → … → 20261128_08 → 20261201_09 (A1 scaffold) →
20261202_10 (C3)`. `20261202_11` (A3) stays outside `versions/`, unauthorized.

Fresh upgrade of an empty database: stamp `20261202_10`, **36 tables**, **42 triggers**,
**43 indexes**, barrier present, `a3_activation_state = (1,'DISABLED',…)`, no
`a3_publication_grant`.

Failure window **closed** (mechanism in §3 of the commit message and in the revision docstring):
- `env.py`: SQLite `transactional_ddl=True` + `transaction_per_migration=True`;
- revision: no second connection, explicit `BEGIN IMMEDIATE`, no `COMMIT`, no
  `UPDATE alembic_version`; `PRAGMA foreign_keys` OFF/ON via `context.autocommit_block()`.

Proofs (`tests/backend/c3/test_migration_failure_window.py`, **5 passed**, disposable databases):

| Injected failure | Observed |
|---|---|
| broken index DDL mid-rebuild | whole upgrade rolled back: stamp stays `20261201_09`, no C3 table/trigger/index, no `current_review_id`, predecessor row intact, barrier byte-exact; revision then re-applies cleanly |
| broken trigger DDL at end of delta | same full rollback |
| forged state: C3 schema behind the parent stamp (the crash-in-commit window) | startup refuses (`revision mismatch`/missing tables) **and** the re-run refuses (`already exists`) — nothing repaired, nothing stamped |
| structural | no `sqlite3.connect(`, no `UPDATE alembic_version`, `BEGIN IMMEDIATE` + `autocommit_block` present, env has both knobs |
| inventory | after rollback + re-apply the trigger set is exactly the 42-trigger inventory, barrier included |

## 7. Observed test results and evidence classes

All Linux/POSIX (Python 3.11.2), disposable databases only. `A2=NOT_RUN`.

| Evidence class | Selection | Result |
|---|---|---|
| unified full tree | `pytest tests -q` | **4629 passed, 39 skipped, 30 subtests passed, 0 failed** (1776 s) |
| backend regression | `pytest tests/backend -q` | **1574 passed, 19 skipped, 0 failed** (818 s) |
| integrated C3 | `tests/backend/c3` | **130 passed, 5 skipped** |
| migration preservation | `test_migration_preservation.py` | **7 passed** |
| migration failure window | `test_migration_failure_window.py` | **5 passed** |
| A1 ACTUAL-APP completion | `tests/experiments/test_term1_actual_application_integration.py` | **42 passed** |
| A1 protected loading / A2 classifier | `tests/experiments/test_term1_protected_loading_seam.py` | **22 passed** |
| A1 admission checkpoint | `tests/experiments/test_term1_admission_checkpoint.py` | **15 passed** |
| A1.5 candidate | `tests/experiments/test_term1_a1_5_integration_candidate.py` | **18 passed** |
| integrated verifier | `scripts/verify_term1_integrated.py` | **10/10 areas PASS** |

Evidence classes are kept distinct: the 1569-test baseline was reused only for suites the merge
did not touch; the selections above were re-run because the merge and the directive did touch
them. Environment integrity is part of the evidence: the A1 admission suite fails without the
reviewed pins (`threadpoolctl 3.6.0`, `numpy 1.26.4`, …) and the research re-serialization suites
need `openpyxl==3.1.5`/`et-xmlfile==2.0.0`; both are pinned in reviewed requirement files and were
installed into the disposable venv, and the failure was a genuine environment refusal
(`runtime_pin_mismatch`), not a code defect. The 35 errors previously seen in
`tests/experiments/test_research_evidence.py` / `test_rh04_report_assembly.py` were this missing
optional reader and are green once it is present — they reproduce identically at `18e4762` and
`981fbf9` before the fix, so they are pre-existing environment gaps, not merge regressions.

## 8. Integrated verification result

`scripts/verify_term1_integrated.py` → **10/10 areas PASS** (report
`/tmp/integrated2.json`, re-run at the final HEAD for the committed return):

sources, migration, preservation, parity, triggers, barrier, startup, routes (45 operations /
43 paths / 11 C3 operations / 37-key result contract), contracts, workflow. Every area executes
pytest selections; no area is a code-reading-only claim.

## 9. One consolidated Windows procedure (§7)

See `docs/term1/TERM1_UNIFIED_WINDOWS_PREPARATION_20261202.md`. Single command:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/verify_term1_unified_windows.ps1 `
    -ExpectedSha <HEAD from §1> -ExpectedTree <tree from §1>
```

Identity gate → disposable venv with the exact A1 pins → `scripts/verify_sources.py` → six
JUnit-isolated selections → `verify_term1_integrated.py --json` (must be 10/10) → `git diff --check`
+ clean tree. Skips are reported per selection, never asserted equal to Linux. Failures retain
everything and mutate nothing. **Not requested for execution** (`WINDOWS_VERIFICATION=HOLD`).

## 10. Genuine remaining dependencies

1. **A2 (`NOT_RUN`)** — protected-loading/A2 readiness classification has Linux evidence only;
   native execution is a separate evidence class.
2. **A3 (`NOT_AUTHORIZED`)** — `20261202_11` (grant schema + cross-binding guards) remains a
   candidate outside `versions/`; promoting it needs fresh authorization and the A1 grant guard.
3. **B (`NOT_AUTHORIZED`)** — patient-visible serving, doctor-workflow activation and any
   operational use stay closed; `PENDING_REVIEW` is not a patient-visible release.
4. **C4** — not accepted; nothing here claims it.
5. **Windows verification (`HOLD`)** — procedure ready, no execution requested.
6. **Historical admission (`CLOSED`)** — real-bundle deserialization remains refused by
   `term1_ai_worker/verify_local_bundle.py`; the historical `POST_RUN_ACCEPTANCE.json` provenance
   remains `UNRESOLVED`.
7. **Migration crash window** — a process crash *inside the commit phase* is detectable and
   refuses, but recovery is operator-driven by design (no auto-repair), so a real deployment must
   schedule an explicit recovery runbook review before any owner-database migration.
