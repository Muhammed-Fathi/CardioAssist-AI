# TERM1 A1.4 Synthetic Completion/Publication Transaction Engineering — 2026-12-02

- **Status:** SYNTHETIC, disposable, test-only engineering. Not production, not evidence, not ratification.
- **Scope authorized by Central Engineering §6 (2026-12-02):** run the A1.4 verification matrix against a disposable fabricated test schema. Parallel bounded experiment; NOT implementation; NOT operationalization.
- **Actual migrated application database is UNTOUCHED and KEEPS `tr_result_insert_forbidden`.** No migration, no trigger swap, no production result-insert path exists or is proposed anywhere in this record. No real keys, no real authorization, no owner/production DB operation, no historical artifact access, no merge.
- **Reused (not duplicated):** `tests/backend/term1_c2/synthetic_a3_harness.py` (activation-side transaction: signature/binding verification, high-water monotonicity, atomic barrier swap/rollback, fence/lease/consent/assignment reauthorization inside `BEGIN IMMEDIATE`), `tests/backend/term1_c2/test_synthetic_a3.py`, `tests/backend/c2/test_a1_synthetic_activation_sql.py`.
- **New (this record):** `tests/backend/term1_c2/synthetic_publication_harness.py` + `tests/backend/term1_c2/test_a1_4_synthetic_publication.py` — a completion-side synthetic schema shaped like the C2 tables (`assessment_snapshot`, `assessment`, `inference_attempt`, `inference_result`, `workflow_audit_event`, plus `synthetic_a3_marker`), with an internal `synthetic_result_guard` trigger that refuses INSERT unless the synthetic marker is ACTIVE. The guard exists ONLY inside this disposable schema.

## Verification matrix (CE §6, 12 items)

Executed on Linux with `USERPROFILE=/tmp/fake-profile`, interpreter `/tmp/venv-review` (py3.11.2). Evidence class: **Linux synthetic** — no native Windows execution, no production corroboration. **46 passed** (`tests/backend/term1_c2/test_a1_4_synthetic_publication.py`).

| # | Item | Result | Tests |
|---|---|---|---|
| 1 | Assessment/attempt/generation/snapshot/worker/fence bindings refuse; no writes | PASS | `test_binding_mismatch_refuses_without_writes[generation=4/2,worker-y,fence-y,atm-x]`, `test_attempt_binding_mismatch_persists_nothing`, `test_wrong_snapshot_reference_refuses`, `test_wrong_snapshot_digest_refuses`, `test_wrong_panel_contract_refuses`, `test_assessment_pointer_mismatch_refuses` |
| 2 | Lease validity under the write lock; expiry refuses, no writes | PASS | `test_lease_expired_refuses`, `test_lease_valid_just_before_boundary_succeeds` |
| 3 | Live consent + assignment reauthorization inside `BEGIN IMMEDIATE` (wrong patient refused; withdrawal before/inside refused; no residue) | PASS | `test_consent_withdrawn_before_and_inside_lock_refuses`, `test_assignment_revoked_before_and_inside_lock_refuses`, `test_wrong_patient_consent_refuses`, `test_wrong_patient_assignment_refuses` |
| 4 | Exact validated scientific result identity: inventory-closed payload; digest stable; `expected_result_sha256` match/mismatch; unknown/missing keys refuse; flags `RESEARCH_ONLY`/`clinical_use_authorized=0` enforced | PASS | `test_fabricated_payload_round_trip_digest_stable`, `test_expected_result_sha256_match_succeeds`, `test_expected_result_sha256_must_match`, `test_missing_and_unknown_result_keys_refuse`, `test_non_research_eligibility_refuses`, `test_clinical_use_flag_refuses` |
| 5 | Single-use completion eligibility (attempt and assessment/snapshot pair) | PASS | `test_completion_is_single_use_for_attempt` |
| 6 | Duplicate/stale completion refusal (supersession, duplicate result id) | PASS | `test_stale_generation_after_supersession_refuses`, `test_duplicate_result_id_refuses` |
| 7 | Atomic result/attempt/assessment/audit consistency; DB-layer guard refuses direct INSERT when not ACTIVE; postcondition sweep clean | PASS | `test_success_atomic_across_all_tables`, `test_db_guard_refuses_direct_insert_when_revoked`, `test_guard_present_and_barrier_untouched`, `test_result_flags_protected_by_check_constraint` |
| 8 | Revocation-vs-publication race, both linearizations | PASS | `test_revocation_wins_when_committed_first`, `test_publication_wins_when_committed_first_then_revocation_refuses` |
| 9 | Consent/assignment-vs-publication race; post-commit withdrawal does not resurrect | PASS | `test_consent_withdrawal_between_read_and_write_loses_cleanly`, `test_assignment_revocation_between_read_and_write_loses_cleanly`, `test_consent_withdrawal_after_commit_does_not_resurrect` |
| 10 | Crash injection at each staged boundary (`after_result`, `after_assessment`, `after_attempt`, `after_audit`, `before_commit`) — full rollback, zero residue | PASS | `test_crash_at_each_boundary_rolls_back[*]` (5) |
| 11 | Commit failure/rollback — zero partial writes | PASS | `test_commit_failure_rolls_back_everything` |
| 12 | Independent row-digest reconstruction + non-mutating postcondition verification (detects result/snapshot mismatch, missing/duplicate audit, pointer corruption, malformed digests, running-attempt-without-pointer) | PASS | `test_row_digests_stable_and_rerun_refuses_after_success`, `test_postconditions_detect_result_snapshot_mismatch`, `test_postconditions_detect_missing_audit`, `test_postconditions_detect_duplicate_audit`, `test_postconditions_detect_assessment_pointer_mismatch`, `test_postcondition_empty_before_any_completion` |

Adjacent suites re-executed after the change (same environment): full `tests/backend/term1_c2/` **95 passed** (+30 subtests); `tests/backend/c2/` **275 passed, 14 skipped** (incl. 36 A14-R2-01 dormant-scaffold tests, unmodified behavior); `tests/backend/c2/test_a1_synthetic_activation_sql.py` 1 passed; `test_a1_4_revision08_invariants.py`, `test_persistence.py`, `c1/test_c1_migrations.py` passed previously in this cycle (46). No test was weakened; no assertion removed; no count inflation claimed.

## What this does NOT prove / production seams still requiring ratification

1. The disposable schema is **not** the migrated DB. The real DB's `inference_result` remains insert-forbidden by `tr_result_insert_forbidden` and STAYS that way; a production publication seam would require revision `20261201_09`-class reviewed migration + explicit owner authorization + A3-class activation — none of which is granted.
2. `synthetic_a3_marker` is a test double with linearized SQLite semantics; production activation needs the physical-witness mechanism of the A3 design (owner ceremony, witnesses, monotonic high-water on rollback-resistant storage) — not modeled here.
3. Exact validated scientific result identity is defined here against the fabricated `term1.c2.result/v1` shape; production wiring to the actual result envelope, its signatures and its key authority is A1.5/A3-class design work, unratified.
4. Row-digest reconstruction uses `hashlib.sha256(canonical(row_tuples))`; production would pin its own digest/domain separation under a reviewed design; the algorithm choice is not a production commitment.
5. Commit-failure injection simulates failure at the transaction layer only; production resource-cleanup (Job Objects / handles) and the full-ML protected-custody integration are CA-ADR/A1.5 items, unratified.
6. No clinical claim is made or implied. `RESEARCH_ONLY`, `clinical_use_authorized=0` remain hard constants.

**Bottom line:** the completion-side transaction discipline (binding, reauthorization, single-use, atomicity, crash/rollback, independent verification) is demonstrably coherent on a disposable synthetic fabric. NOTHING here authorizes, enables or evidences any production publication, migration, activation, or clinical use.
