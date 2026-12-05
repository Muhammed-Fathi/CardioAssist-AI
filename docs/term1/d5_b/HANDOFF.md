# D5-B — preparation checkpoint handoff

`CHECKPOINT=D5_B_OCR_PREPARATION_AND_READ_BOUNDARY`
Branch `arena/4cda2423-cardioassist-ai`. **MERGE=HOLD.**

Standing gates, all unchanged: `A3=NOT_AUTHORIZED`, `B=NOT_AUTHORIZED`,
`OCR_INFERENCE=NOT_AUTHORIZED`, `PATIENT_DISPLAY_B=NOT_AUTHORIZED`,
`ORIGINAL_MODEL_EXECUTION_IN_ARENA=NOT_RUN`.

---

## 1. What this checkpoint delivered

| item | state |
| --- | --- |
| D5-B01 OCR-to-inference candidate | **built**, disabled, 11 tests |
| §5 OCR boundary | default refusal **intact and proven**; grant change proposed, not applied |
| D5-B02 source-chain verification | **verified**, 7 tests |
| D5-B03 owner runbook | **written**, explicitly NOT RUN (no Tesseract in Arena) |
| D5-A-R1 read policy | **implemented**, 13 tests |
| §9 continuous harness | **11/11 stages reached**, restart proven |
| §10 S2 status enum | **measured and pinned**, correction proposed, NOT applied |

## 2. Three real defects found and fixed

All three were found by the continuous harness exercising the served routes for
the first time — none was visible to the isolated unit tests.

1. **`non_synthetic_source_refused` was absent from the C3 error catalogue.**
   `C3WorkflowError.__post_init__` raises `ValueError` for an unknown code, which
   escapes every `except C3WorkflowError`, so the served scientific-read returned a
   bare **500**. Registered; added a catalogue-integrity test that scans every
   `fail()`/`C3WorkflowError()` code in the package.
2. **`explanation_adapter.project_assessment` read `assessment.reason_code`
   unconditionally.** The C2 ORM row has that column; the C3 `AssessmentRecord`
   dataclass does not, so every real C3 scientific read raised `AttributeError`.
   Now projected with a default, keeping the key present because IBEE validates
   the key SET.
3. **The C1 operation-count guard was stale at 45.** `812601f` registered the
   additive scientific-read in the mirror and updated the C3 guards but not C1, so
   `tests/backend/c1/test_c1_contracts.py` had been failing since D5-A. Corrected
   to 46 (2 legacy + 20 C1 + 12 C2 + 12 C3 over 44 paths).

Item 3 is a D5-A publication defect and should be noted against the D5-A
acceptance record.

## 3. D5-A-R1 — the read boundary

`result_view` served whenever `_activation_active` was true; it never consulted
the publication grant, which was only called from the **write** path. Corrected
with a fail-closed `_read_publication_status` returning
`READ_GRANT_BOUND` / `READ_GRANT_UNBOUND` / `READ_GRANT_TABLES_ABSENT`; only
`READ_GRANT_BOUND` serves. Verified discriminating: three tests fail against the
old gate.

**The running-revision gap is documented, not papered over.** Deployment and
reviewed commit/tree are bound and re-read per call; reuse of an old
revision-bound grant under a new revision is prevented. But the repository has
**no runtime-revision self-report** — nothing asserts that the executing code is
the reviewed revision. Adding one means either a caller-supplied assertion or a
trusted-build attestation; both are outside a read-boundary correction. Proposed
for Central rather than implemented.

## 4. §9 continuous harness — the evidence

One patient's case driven through the real HTTP surface of a real application
process, with the isolated OCR worker and the educational worker as separate
processes, then a **second** application process against the same database.

```
1_upload_and_binding        PASS
2_assessment                PASS
3_authorized_inference      PASS
4_durable_result            PASS
5_doctor_scientific_read    PASS_READ_ONLY
6_bilingual_explanation     PENDING
7_review                    PASS
8_follow_up                 PASS
9_notification_inbox        PASS
10_read_acknowledgement     PASS
11_restart_durability       PASS
```

**Stage 5 is `PASS_READ_ONLY`, not `PASS`, and stage 6 is `PENDING` — deliberately.**
Authorization, the binding and the scientific projection all succeed; the pinned
IBEE package then declines to render, because it pins the real D-047 bundle
identity and this run used the fabricated artifact. Neither stage is bought with a
skip or a separate fixture render.

**Evidence-class caveat, stated plainly:** the harness runs the genuine unmodified
worker core with its real environment allowlist, but Arena has no Tesseract, so the
uploaded fixture is validated through its PDF text layer. **No genuine raster OCR
occurs and none is claimed.** That evidence remains the owner-local runbook.

## 5. Documents

```
docs/term1/d5_b/OCR_AUTHORIZATION_SCOPE.md          proposed EXC-TERM1-OCR-DEMO-V1
docs/term1/d5_b/REVISION_BOUND_READ_POLICY.md       D5-A-R1 policy + the honest gap
docs/term1/d5_b/GENUINE_OCR_OWNER_RUNBOOK.md        D5-B03, OWNER RUN, not executed
docs/term1/d5_b/S2_CONTRACT_CORRECTION_PROPOSAL.md  §10, proposed not applied
```

## 6. Test results

| command | result |
| --- | --- |
| `pytest tests/backend/c2/ tests/backend/c2_core/ tests/backend/c3/` | **542 passed, 20 skipped** |
| `pytest tests/backend/c1/` | **312 passed** |
| `pytest tests/experiments/test_term1_d5a_continuous_workflow.py` | **2 passed** (11/11 stages) |
| `pytest tests/experiments/test_term1_d4r4_isolated_worker_orm.py` | 3 passed |
| D5-B01 + D5-B02 + a1 disabled | **19 passed** |

No regressions. Nothing was reset, amended, rebased or force-pushed.

## 7. Waiting on Central / owner

1. **Ratify** `EXC-TERM1-OCR-DEMO-V1` (`OCR_AUTHORIZATION_SCOPE.md` §2).
2. **Approve** the `a3_ocr_scope_grant` addition (§3) — the only production delta
   needed to make the gate ratifiable.
3. **Run** the D5-B03 runbook owner-locally for genuine OCR evidence.
4. **Decide** the S2 enum amendment and its contract revision.
5. **Decide** whether runtime-revision attestation is required.
6. `MERGE=HOLD` remains in force.
