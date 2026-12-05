# D5-C — final workflow integration candidate

`CHECKPOINT=D5_C_FINAL_WORKFLOW_INTEGRATION_CANDIDATE`
Branch `arena/4cda2423-cardioassist-ai`. **MERGE=HOLD.**

## 1. The three findings Central made — confirmed and corrected

Central's inspection was correct on all three. Each is reproduced, then fixed.

### 1.1 The OCR fall-through (§4) — CONFIRMED, FIXED

```python
decision = ocr_auth.ocr_inference_decision(session)
if not ocr_auth.is_permitted(decision):
    raise api_error("ocr_inference_not_authorized")
if input_mode != constants.INPUT_MODE_MANUAL:      # <- unconditional
    raise api_error("validation_failed")
```

A permitting decision still fell to `validation_failed`. `submit_assessment` now
**branches**: manual keeps its exact behaviour; `ocr_confirmed` resolves the
confirmed extraction server-side and converges on the same normalisation.

### 1.2 The test-table authority (§5) — CONFIRMED, FIXED

`ocr_inference_decision` read `ocr_scope_test_only`, and the same production
module shipped `_bind_test_only_ocr_scope` — a writer able to create and ratify
its own authority. Authority now comes from the prepared `a3_ocr_scope_grant`
table, and **the production module contains no writer at all**. Test support lives
in `tests/backend/c3/ocr_scope_support.py`.

### 1.3 The unconditional evidence class (§7) — CONFIRMED, FIXED

The response asserted `AUTHORIZED_EDUCATIONAL_INFERENCE` and
`values_are_fabricated: False` whenever a payload was present. The class is now
derived from the descriptor actually issued.

## 2. §4 — the complete OCR candidate

Twelve-step flow implemented and proven (`test_d5_c_ocr_intake_to_inference.py`,
11 tests): authenticated patient → active assignment/consent → exact approved
fabricated report → exact confirmed extraction identity/version → **server-side
read of persisted values** → document/extraction/confirmation digest
verification → existing normalisation → immutable binding → distinct
`source_kind=synthetic_demo_ocr_confirmed` → real dispatch → exactly one result →
`PENDING_REVIEW`/`NOT_REVIEWED`.

**No caller-substituted values.** `panel_input` is ignored in OCR mode; the
caller supplies identities only. A test sends a hostile substituted
`panel_input` (age 99, etc.) and asserts the persisted snapshot contains the
confirmed values and `99` is absent.

**Request contract:** `panel_input` leaves the unconditional `required` set and is
re-added by a per-mode condition, so `manual` still requires it. In OCR mode it is
accepted but ignored — which keeps the **identical 403** for a client sending the
historical shape instead of a schema 422.

## 3. §6 — running revision binding

`result_view` now also requires the executing checkout to match the activation's
pins, reusing the worker's own `resolve_running_revision`. A new revision against
an old activation is withheld even when the two old rows agree. Limitations are
documented, not hidden: this verifies a **checkout**, not a build.

## 4. §7 — IBEE-R1 transfer and the genuine-provenance answer

**21 files transferred byte-identically** from `6ca8f60` (see
`IBEE_R1_TRANSFER_MANIFEST.md`). No merge; no rewrite of IBEE internals.

**The exact blocker, stated plainly:** IBEE-R1's
`trusted_educational_provenance` needs a D3 execution receipt. The actual D4
application execution builds one, uses it to bind the completion, and **discards
it**. Measured: `inference_result` has **40 columns and zero receipt columns**;
`backend/` has **zero** receipt references. So genuine classification is **not
reachable from a persisted result**, and the honest served answer is
`UNVERIFIED_UPSTREAM_PROVENANCE` with the scientific presentation withheld.

Reconstruction, retroactive receipt synthesis, and treating a shape-checked
receipt as proof are all refused. Full reasoning in
`IBEE_R1_PROVENANCE_COMPATIBILITY.md`.

## 5. §8 — Patient B candidate

Projection implemented (`patient_b_candidate.py`, 19 tests) from R1's schema and
bilingual fixtures: score on a zero-to-one scale, limitations, explanation, five
feature cards with **signed** direction, relative magnitude and rank,
certified-or-withheld LIME, manual/OCR provenance, actual review state, en +
ar-EG. B remains closed by an **unforgeable capability**, not a flag.

## 6. §9 — S2 correction

One enum member added: `PENDING_REVIEW`. Strictly additive: 21 properties,
`additionalProperties: false`, `research_output` still `{"type":"null"}`. The D5-B
drift tripwire flipped as designed.

## 7. §10 — connected evidence

```
0_default_ocr_denial        PASS    (asserted over real HTTP before any scope)
1_upload_and_binding        PASS
2_assessment                PASS
3_authorized_inference      PASS
4_durable_result            PASS
5_doctor_scientific_read    PASS
6_bilingual_explanation     PENDING (pinned IBEE refuses the fabricated identity)
7_review                    PASS
8_follow_up                 PASS
9_notification_inbox        PASS
10_read_acknowledgement     PASS
11_restart_durability       PASS    (second application process, same database)
12_ocr_intake_candidate     PENDING_CANDIDATE_SCOPE_NOT_BOUND
13_ocr_provenance           PENDING_CANDIDATE_SCOPE_NOT_BOUND
14_patient_b_denial         PASS
```

Stages 12/13 are **not** PASS-ed through a skip or a fixture render: the candidate
scope table is created by an unapplied migration and must never exist in the real
process the harness starts. The authorized OCR journey is proven separately in
`test_d5_c_ocr_intake_to_inference.py`.

**Evidence-class caveat:** Arena has no Tesseract, so no genuine raster OCR ran,
and no original model executed. Neither is claimed.

## 8. Defects found and fixed while integrating

1. `_verify_attached_document_bindings` digested the confirmation envelope with
   `sha256_hex` over canonical **bytes** → `AttributeError`. Unreachable before OCR
   intake existed; any confirmed extraction would have 500'd.
2. `explanation_adapter.project_assessment` read `reason_code` unconditionally
   (C3 record lacks it) — D5-A-R3, already committed.
3. `non_synthetic_source_refused` missing from the C3 catalogue → bare 500 on the
   served read — D5-A-R2, already committed.
4. The C1 operation-count guard was stale at 45 since `812601f` — D5-A fix.
5. **§6 broke two accepted suites, and I had mis-recorded it as pre-existing.**
   `test_term1_actual_application_integration.py` activates its disposable
   database with literal pins `ACTIVATION_COMMIT="a"*40` / `"b"*40`. Once the read
   boundary required the running checkout to *be* the reviewed revision, those
   three tests refused — correctly. They are **not** pre-existing failures and my
   earlier note claiming otherwise was wrong; `git bisect` traced them to
   `827f0c5`. Fixed honestly rather than by weakening the gate: the fixture now
   pins the reviewed commit/tree to **this checkout's real `(HEAD, HEAD^{tree})`**
   and pins the resolver to the same value, which is exactly the seam the accepted
   `test_d5_a_r1_read_boundary.py` already uses, and which is what a real
   activation row actually names. The resolver itself is untouched and still
   refuses a dirty tree. Suite: 42 passed.

## 9. Tests

| suite | result |
| --- | --- |
| `tests/backend/c1 tests/backend/c2 tests/backend/c2_core` | **867 passed, 20 skipped** |
| `tests/backend/c3` | 197+ passed |
| `tests/term1_explanations` | 41 passed |
| `test_d5_c_ocr_intake_to_inference.py` | 11 passed |
| `test_d5_c_patient_b_candidate.py` | 19 passed |
| `test_d5_a_r1_read_boundary.py` | 19+ passed |
| `test_term1_actual_application_integration.py` | 42 passed |
| `test_term1_d4_atomic_persistence.py` | 14 passed |
| `test_integrated_verification_entrypoint.py` | 4 passed |
| continuous harness | 2 passed (15 stages) |
| **combined c1+c2+c2_core+c3+term1_explanations** | **937 passed, 20 skipped** |

## 10. Documents

```
docs/term1/d5_c/HANDOFF.md                          this document
docs/term1/d5_c/FINAL_API_HANDOFF.md                Arena 3 inventory
docs/term1/d5_c/OCR_SCOPE_GRANT.md                  §5 prepared grant
docs/term1/d5_c/RUNNING_REVISION_BINDING.md         §6 + limitations
docs/term1/d5_c/IBEE_R1_PROVENANCE_COMPATIBILITY.md §7 exact answer
docs/term1/d5_c/IBEE_R1_TRANSFER_MANIFEST.md        §7 path-level provenance
docs/term1/d5_c/OWNER_WINDOWS_FINAL_RUNBOOK.md      §11 owner procedure
```

## 11. Waiting on Central

1. Ratify `EXC-TERM1-OCR-DEMO-V1`; approve `a3_ocr_scope_grant`.
2. Decide the D3-receipt question in §7 — without it, genuine classification stays
   unreachable, by evidence rather than by choice.
3. Run the owner Windows runbook for genuine execution evidence.
4. Decide whether signed build attestation is required beyond checkout binding.
5. `MERGE=HOLD`.
