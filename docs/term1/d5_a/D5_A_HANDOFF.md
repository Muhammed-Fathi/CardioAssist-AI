# D5-A handoff — doctor scientific read, IBEE integration, manual workflow, OCR inventory

**Checkpoint:** `D5_A_DOCTOR_IBEE_MANUAL_WORKFLOW`
**Branch:** `arena/4cda2423-cardioassist-ai`
**Starting HEAD (accepted D4-R4):** `8bc409d49bfe692b541f70e98f20d593a52d2875`
(tree `741a4a53e5cc0033b424ad2805f4e2a55c5ec201`)
**D5-A content HEAD:** `9d2051f80682837cbd948dc1ddb52a86d6d98c3b`
(tree `8fb926b1a08502d3d0b4cc7b34b2bb4710aede4f`) — the commit holding all
D5-A code, tests and findings; the two documentation-only commits after it record
this handoff and its own HEAD, so the tip is necessarily later. The tip is
reported in the checkpoint reply, not here.

> **This is D5-A only. It is not D5 completion.** `MERGE=HOLD`. Every gate below
> remains as recorded; Central review is required before anything further.

---

## 1. What was built

### D5-A01 — the authorized doctor scientific read

New additive operation:

```
GET /v1/doctor/assessments/{assessment_id}/scientific-read[?language=en|ar-EG]
```

It reuses, in the existing order, **every** accepted authorization step:

1. authenticated doctor principal (`_principal` with `ROLE_DOCTOR`);
2. live assignment + patient binding (`_assessment_for_doctor`) — a wrong doctor,
   a revoked assignment or a mismatched patient all yield the **same**
   non-enumerating `assessment_not_found`;
3. applicable consent (`_require_consent`);
4. snapshot integrity (`_verify_snapshot`);
5. review-projection consistency (`_assert_review_projection`).

**Only then** is the scientific projection requested, and it comes from
`actual_integration.result_view` via the new `C3Backend.authorized_scientific_view`
port — the single existing activation-gated producer. There is **no second
result producer**, and `result_view` is explicitly *not* treated as role
authorization: it runs strictly after all five steps above.

`result_view` needs no new gate. It already enforces the durable activation row,
the pinned publication grant, the revocation epoch, the composite
assessment/attempt/snapshot binding, the terminal attempt state, the persisted
limitations vocabulary and a read-time digest recheck.

### D5-A02 — the pinned IBEE integration

Transferred **byte-identically** from `arena/7f525839-cardioassist-ai` @
`694f42b1ab7ea02b44ecae9a29e90fba7b641c85` (tree
`9055e9f824ce7badfc9e58ea88a15cc15f40edeb`). **19 files, no branch merge**,
explicit scoped `git show` per file, no subtree, no squash:

```
term1_explanations/{__init__,constants,engine,errors,knowledge_base,messages}.py
term1_explanations/{knowledge_base,message_catalog}.json
term1_explanations/schema/presentation.schema.json
term1_explanations/fixtures/{presentation_input,doctor_en,doctor_ar_eg,patient_en,patient_ar_eg}.json
term1_explanations/README.md
docs/term1/explanation_engine/{INTEGRATION_HANDOFF,README,SCIENTIFIC_CORRECTNESS_AND_LIMITATIONS}.md
tests/term1_explanations/test_engine.py
```

Verification: `git hash-object` of every path == its `694f42b1` blob sha →
**19 identical, 0 mismatched**. `pytest tests/term1_explanations/` → 24 passed.

The integration is one new thin adapter, `backend/app/term1/explanation_adapter.py`
(no algorithm; the science stays in the pinned package). It was written against
the **real persisted snapshot shape**, which is nested — `provenance.provenance_fields`
must be flattened to IBEE's per-field map — and it supplies
`panel_contract_sha256` from the server constant, because the snapshot envelope
does not carry that field. Neither fact was assumed from the IBEE fixture.

### D5-A03 / D5-A04

See `MANUAL_WORKFLOW_EVIDENCE.md` (fifteen steps with the ARENA/OWNER split) and
`OCR_INVENTORY_AND_AUTHORIZATION_PROPOSAL.md`. **No OCR file was modified and the
`ocr_inference_not_authorized` refusal is intact.**

---

## 2. Two contract findings reported to Central

Neither was worked around; both are pinned by tests so they cannot drift silently.

1. **`IBEE_FIXTURE_NOTICE_FINDING.md`** — IBEE emits a *constant*
   `fixture_notice` ("fabricated scientific values") for every caller. A genuine
   persisted result would therefore be labelled fabricated. The API labels truth
   truthfully via `presentation_evidence_class`, derived from the persisted
   `source_kind`; the notice itself needs a versioned IBEE contract change.
2. **`IBEE_IDENTITY_PIN_FINDING.md`** — IBEE pins the **real D-047 identity**,
   including `bundle_dir_name = cai_real_cleveland_d047_20261027T070610Z_deffa577`.
   Arena's permitted fabricated real-shaped artifact matches four of five fields;
   its bundle name necessarily differs, so IBEE **correctly** refuses to explain
   that row (`result_identity_mismatch`). The identity tuple is covered by the
   persisted result digest and cannot be rewritten in place.
3. **`IBEE_PATIENT_STATUS_FINDING.md`** — IBEE validates result *presence* against
   the assessment status before dispatching on role, so its status-only patient
   projection cannot be produced for a result-ready assessment. The adapter
   refuses rather than passing a result it deliberately cannot receive.

---

## 3. Return keys

| key | value |
| --- | --- |
| `D4_ACCEPTED_SOURCE_PRESERVED` | `YES` — no D4 mechanism reopened; model loading, scientific execution, ORM registration, calibration, SHAP/LIME and completion untouched |
| `DOCTOR_AUTHORIZED_SCIENTIFIC_API` | `IMPLEMENTED_ADDITIVE` — `GET /v1/doctor/assessments/{id}/scientific-read`, all five accepted authorization steps preserved, non-enumerating |
| `IBEE_PINNED_PACKAGE_INTEGRATION` | `DONE_BYTE_IDENTICAL` — 19/19 files from `694f42b1`, no merge, thin adapter only |
| `ACTUAL_PERSISTED_RESULT_COMPATIBILITY` | `SHAPE_VERIFIED` — `result_view` keys == IBEE `_RESULT_KEYS` exactly (27/27); real nested snapshot projected correctly; genuine render **owner-only** (identity pin finding) |
| `BILINGUAL_DOCTOR_PRESENTATION` | `DONE` — `en` + `ar-EG` from one projection; identical numbers, directions, relative magnitudes, SHAP values; prose translated; language switch executes no inference |
| `MANUAL_REPORT_WORKFLOW` | `EXECUTED` — all 15 steps ARENA except step 6 inference |
| `DOCTOR_REVIEW_AND_FOLLOWUP` | `EXECUTED` — ACCEPTED / REJECTED / REASSESSMENT_REQUESTED all re-run green |
| `NOTIFICATIONS_AND_HISTORY` | `EXECUTED` — inbox, messages, read-acknowledgement with version CAS |
| `RESTART_PERSISTENCE` | `EXECUTED` — every row re-read from a fresh `Database` in the two-process harness |
| `OCR_EXTRACTION_CONFIRMATION` | `INVENTORIED` — upload→extract→draft→patient confirmation→provenance/binding all wired and constraint-enforced; **genuine engine execution is owner-only** (no `tesseract` in Arena) |
| `OCR_INFERENCE_AUTHORIZATION_PROPOSAL` | `DELIVERED` — 10-point narrow scope in `OCR_INVENTORY_AND_AUTHORIZATION_PROPOSAL.md` |
| `OCR_INFERENCE` | `NOT_AUTHORIZED` |
| `PATIENT_DISPLAY_B` | `NOT_AUTHORIZED` |
| `OWNER_LOCAL_D4_EVIDENCE_PRESERVED` | `YES` |
| `ORIGINAL_MODEL_REEXECUTION_IN_ARENA` | `NOT_RUN` |
| `MERGE` | `HOLD` |

---

## 4. Changed paths (36 files, +5,224 / −11)

**New backend**
* `backend/app/term1/explanation_adapter.py`

**Modified backend**
* `backend/app/term1_c3_doctor_workflow/{ports,service,sqlalchemy_adapter,api,openapi_candidate,errors}.py`
* `backend/app/term1/openapi.py` (canonical C3 inventory literal + comment only)

**New docs**
* `docs/term1/d5_a/{D5_A_HANDOFF,MANUAL_WORKFLOW_EVIDENCE,OCR_INVENTORY_AND_AUTHORIZATION_PROPOSAL,IBEE_FIXTURE_NOTICE_FINDING,IBEE_IDENTITY_PIN_FINDING,IBEE_PATIENT_STATUS_FINDING}.md`

**Transferred IBEE (byte-identical)**
* `term1_explanations/` (16 files), `docs/term1/explanation_engine/` (3)

**Tests**
* new `tests/backend/c3/test_d5_a_scientific_read.py`
* extended `tests/experiments/test_term1_d4r4_isolated_worker_orm.py`
* count-only updates: `tests/backend/c2_core/test_c2_openapi.py`,
  `tests/backend/c3/test_openapi_candidate.py`, `tests/backend/test_inference_provider.py`
* transferred `tests/term1_explanations/test_engine.py`

All 11 deleted lines are comments or operation-count assertions. **No logic was
removed anywhere.**

**Frozen contracts untouched:** `git diff 8bc409d -- delivery/ shared/` is empty;
`delivery/term1-shell/openapi.json` sha1 still `553b4a405c8914029768835760852d75b9060017`;
`term1_assessment_get_response.schema.json` still pins `research_output: {"type":"null"}`.
The pre-existing S2 schema drift was **avoided entirely** by adding a new path
rather than amending the accepted contract.

---

## 5. Test commands and actual outcomes

```
pytest tests/backend/c3/test_d5_a_scientific_read.py tests/term1_explanations/ -q
  → 38 passed, 1 skipped

pytest tests/experiments/test_term1_d4r4_isolated_worker_orm.py -q
  → 3 passed          (two-process app + worker, real loopback IPC)

pytest tests/backend/c3/ tests/backend/c2_core/ tests/backend/test_inference_provider.py -q
  → 265 passed, 6 skipped

pytest tests/backend/c3/test_integrated_verification_entrypoint.py -q
  → 4 passed          (the repository's own verification runner)

ruff check <every D5-A-authored file>
  → All checks passed
```

The single skip is by design: the fabricated C3 seed is not activation-gated, so
the real-result compatibility assertion lives in the two-process harness instead.

`ML_LOADED=[]` — importing the composed app loads no `torch`, `shap` or `sklearn`.

---

## 6. Blockers

1. **IBEE identity pin** — the full genuine render needs
   `bundle_dir_name = cai_real_cleveland_d047_20261027T070610Z_deffa577`, which
   only the owner's bundle provides. Not a defect; a boundary.
2. **IBEE `fixture_notice`** — needs a versioned IBEE contract change for a
   non-forgeable `evidence_class` input. Central/Arena 1 coordination.
3. **S2 schema drift** — pre-existing, still unread. Avoided, not fixed. It needs
   Central arbitration whenever the S2 contract is next opened.
4. **No `tesseract` in Arena** — genuine OCR execution is owner-only.

---

## 7. Next owner-local procedure

**Do not** revoke the current activation, reset the DB, regenerate credentials,
reinstall runtimes or retrain. Nothing in D5-A requires any of that.

1. Pull this branch to the owner machine; confirm clean worktree.
2. Start the app and the isolated worker exactly as in the accepted D4-R4
   runbook; confirm `ML_LOADED` is non-empty **only** inside the worker.
3. **§5d re-read (the decisive step).** Using the existing genuine assessment
   `b1f7db44-9c0d-4b19-bf4c-4137c019bb85` and authentication as its assigned
   doctor, call:

   ```
   GET /v1/doctor/assessments/b1f7db44-9c0d-4b19-bf4c-4137c019bb85/scientific-read
   ```

   Expect a `200` whose `research_output` reproduces the accepted D4-R4 values
   (`raw=0.2756502807137591`, `calibrated=0.28518073166567376`, SHAP
   `age 0.42936397077363136 / sex −1.1156166739435063 / cp −1.0534182746166287 /
   trestbps 0.3754317396011244 / restecg 0.9642882821869329`, base
   `−0.5189556577047992`, LIME `CERTIFIED`) and whose `explanations.en` /
   `explanations["ar-EG"]` render from that same projection.
4. **Record** the exact five identity fields from `research_output`. They must
   equal IBEE's pin; if any differs, stop and report — that is a real defect.
5. Confirm the corresponding **S2 detail route is unchanged**: it must still
   return `research_output: null` for the same assessment.
6. Confirm the patient view still withholds everything: request the patient's own
   assessment and assert no score, SHAP, LIME, digest or model identity appears.
7. Repeat step 3 across a **process restart** and confirm byte-identical output.
8. Report back with: the five identity values, both language documents, the S2
   null confirmation, the patient withheld-shape confirmation, and the restart
   comparison. No re-training and no activation change are required or permitted.

---

**MERGE=HOLD. Awaiting Central review.**
