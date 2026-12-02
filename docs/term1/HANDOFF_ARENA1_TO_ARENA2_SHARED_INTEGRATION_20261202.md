# Arena 1 → Arena 2 shared-integration handoff (2026-12-02)

**From:** Arena 1 (`arena/7f525839-cardioassist-ai`, actual application integration + protected loader preparation)
**To:** Arena 2 (`arena/4cda2423-cardioassist-ai`, integrated shared application composition / C3) via Central Engineering
**Accepted C3 compatibility reference:** `18fc9e285a037aeb9f3c9939b0944798cff909bd` ("feat(c3): close A1 compatibility — owed review transition, single digest, reconciled verifiers")
**Binding:** this is an explicit handoff of shared-file changes for Central Engineering coordination. Arena 1 did NOT modify Arena 2's branch or the integration branch, and merges nothing in either direction.

## 1. Migration ordering (Central Engineering assignment)

```
20261201_09  ->  C3 20261202_10 (Arena 2)  ->  future A3 20261202_11 (Arena 1 prepared delta)
```

- Arena 1's prepared A3 delta was **renamed** `20261202_10` → `20261202_11` under this ordering: `backend/migrations/candidates/20261202_11_a3_actual_integration_candidate.py`.
- The delta declares `down_revision = "20261202_10"` (Arena 2's C3 migration). That revision does NOT exist in Arena 1's operative graph; the delta stays OUTSIDE the revision graph and unauthorized. A premature drop-in fails Alembic revision resolution closed — the ordering is structural.
- Arena 1's graph head remains `20261201_09`; nothing under `backend/migrations/versions/` references either candidate revision (asserted in the suite).
- Arena 2 owns: the C3 migration `20261202_10`, startup schema verification, served-contract reconciliation, and the integrated shared application composition.

## 2. Shared-file changes Arena 1 made (beyond its own package)

| Shared path | Change | Coordination note |
|---|---|---|
| `backend/app/term1/constants.py` | Added `EVENT_INFERENCE_RESULT_PUBLISHED`, `RESULT_LIMITATIONS` (7), `RESULT_STORED_KEYS` (37-key frozenset) | Single source of truth for the §5.3 inventory; Arena 2's `assert_single_digest_protocol` pins against `RESULT_STORED_KEYS` — no change needed, it reads the same constants |
| `backend/app/term1/actual_integration.py` | Completion lifecycle now lands `PENDING_REVIEW` / `NOT_REVIEWED` / version 0 (see §3); new integrity gates; new refusal codes `publication_grant_not_bound` (403), `artifact_identity_not_bound` (503); read-only `reconcile_completion` | Arena 2's `completion.admit_completion` accepts the receipt unchanged (READY path) |
| `backend/migrations/candidates/` | Delta renamed + grant table extended (deployment/reviewed-source/epoch columns) + cross-binding guard | Arena 2's C3 migration must land FIRST in any future authorized publication |
| `docs/term1/TERM1_CONSOLIDATED_DELIVERY_20261202.md` | §6 coordination updated; §11 lifecycle/integrity; §12 A2 preparation | — |

No other shared path was modified. Arena 1 did not touch: `backend/app/term1/triggers.py`, `models.py`, `inference_lifecycle.py`, `c2_api.py`, `assessments.py`, `main.py`, `backend/app/term1_c3_doctor_workflow/` (Arena 2's package), or any migration under `versions/`.

## 3. Completion lifecycle landing (Central Engineering reassignment)

Central Engineering (2026-12-02 directive) assigns the `INFERENCE_SUCCEEDED → PENDING_REVIEW` transition to the **inference completion lifecycle** (`actual_integration.complete_success`), NOT to the doctor's review transaction. Consequences for Arena 2:

- A successful completion persists the assessment at `PENDING_REVIEW` with `review_state='NOT_REVIEWED'`, `review_version=0` — exactly the state Arena 2's D2 review queue and D3 `record_review` CAS consume.
- Arena 2's `completion.py` docstring text ("A1 ... deliberately stops at `INFERENCE_SUCCEEDED`"; "C3 is the result reader: it owns ... the `INFERENCE_SUCCEEDED` → `PENDING_REVIEW` transition") PREDATES this reassignment. **No Arena 2 CODE change is needed for compatibility**: `admit_completion` accepts exactly `INFERENCE_SUCCEEDED` and `PENDING_REVIEW`, and `pointer_state("PENDING_REVIEW") == "READY"`. The docstring reconciliation at integration time is owned by Arena 2 / Central Engineering.
- The mandatory in-transaction write order (proven by the trigger conditions): result insert → assessment `INFERENCE_RUNNING → INFERENCE_SUCCEEDED` → attempt `SUCCEEDED` → assessment `INFERENCE_SUCCEEDED → PENDING_REVIEW` → audit → precommit recheck. `INFERENCE_SUCCEEDED` remains an admitted intermediate state inside the transaction only.

## 4. Completion receipt contract (frozen; Arena 2's `receipt_from` accepts it)

`complete_success` returns the identity-only receipt:

| Field | Value |
|---|---|
| `contract_version` | `"v1"` (= Arena 2's `COMPLETION_CONTRACT_VERSION`) |
| `assessment_id`, `attempt_id` | exact persisted identifiers |
| `result_id` | the persisted result row id (also `assessment.current_result_id`) |
| `result_sha256` | the canonical 37-key §5.3 digest (single digest protocol — `assert_single_digest_protocol` passes against Arena 1's `_stored_digest_view` + `canonical_public`) |
| `status` | `PENDING_REVIEW` (in `DURABLE_RESULT_STATUSES`) |
| additive | `review_state` (`NOT_REVIEWED`), `review_version` (0), `created_at`, `updated_at` — identity/administrative fields only |

The receipt carries NO field of Arena 2's `FORBIDDEN_RECEIPT_FIELDS` (no scientific value, no second digest). This is asserted by `test_completion_receipt_matches_c3_frozen_contract` with the contract constants pinned verbatim from `18fc9e28`.

## 5. What Arena 1 does NOT claim

- No A2 execution, no A3, no B, no activation, no merge, no patient-visible scores.
- The production publication barrier (`tr_result_insert_forbidden`, revision `20261128_07`) is UNCHANGED and operative on every currently migrated database.
- `HISTORICAL_ADMISSION` CLOSED; historical producer versions UNPROVEN; the owner's historical artifact and real key were never touched.
- Arena 1's positive-path evidence is TEST_ONLY on disposable databases with fabricated trained development artifacts (ACTUAL-APP + SYNTHETIC-FABRIC + REAL-IPC classes; no mocked-runtime in the real-app suite).

## 6. Verification anchors (observed, Linux, Python 3.11.2, rebuilt `/tmp/venv-t1`)

| Suite | Result |
|---|---|
| `tests/experiments/test_term1_actual_application_integration.py` | 42 passed |
| `tests/experiments/test_term1_protected_loading_seam.py` | 22 passed |
| Combined four-suite run (real-app + seam + contemporary + A1.5) | 99 passed |
| Approved trio (TX fabric 133 + A1.5 18 + contemporary 17) | 168 passed |

Exact remote HEAD/tree of the Arena 1 delivery tip are recorded in the final delivery report (a document cannot contain its own commit sha).