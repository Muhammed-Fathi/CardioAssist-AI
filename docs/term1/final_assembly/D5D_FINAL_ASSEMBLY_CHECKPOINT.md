# D5-D final backend assembly — checkpoint report

**Branch:** `arena/4cda2423-cardioassist-ai` · **Base:** `a2c7987` (tree `3ab0082`)
**Revision under test:** `cc62d42` (tree `2b3b663`) — 24 commits above the base
`a2c7987`, working tree clean, pushed without force. Every number in §8 was produced on
that revision. Commits after it are documentation and guard corrections only; any commit
that touches product code supersedes those numbers and §8 must be re-run.
**Status:** `MERGE=HOLD` · `CLINICAL_USE=NOT_AUTHORIZED` · `CLINICAL_CONTENT_REVIEW=PENDING`
`OCR_OPERATIONAL_AUTHORIZATION=NOT_GRANTED` · `PATIENT_DISPLAY_B=NOT_AUTHORIZED`
`OWNER_LOCAL_EVIDENCE=UNTOUCHED` · `ORIGINAL_MODEL_EXECUTION_IN_ARENA=NOT_RUN`

This document is the §10/§11 return. Every claim below is backed by a named artefact
in the branch, and every item this Arena cannot establish is listed in §7 as an
owner-local acceptance item rather than marked PASS.

---

## 1. §3 — exact IBEE-R2 transfer

Source: `7cc7e50782b8ea90198fa4d765d3bdf761ac51f8`, tree
`c527c910ef64824adecd03dcccf5bb180bb80cff` (verified equal to the approved tree).

**Method.** Each of the ten changed paths was read with
`git cat-file -p <commit>:<path>` and written byte-for-byte, then re-hashed with
`git hash-object` and compared to the source blob. All ten matched exactly. Arena 1's
branch was **not** merged, cherry-picked or subtree-joined, and its renderer was not
rewritten.

Per-path blob identities are recorded in
[`IBEE_R2_TRANSFER_MANIFEST.md`](IBEE_R2_TRANSFER_MANIFEST.md). `engine.py` and
`constants.py` are unchanged by R2 and already byte-identical locally; they are
recorded there too, so the transfer is auditable as *complete* rather than as *one
branch's diff*.

**Retired.** `patient_b_candidate.py`, `patient_b_projection.py` and
`patient_b_grant.py`, plus their two test modules. The authoritative pair is
`term1_explanations.patient_b.build_patient_b_presentation` and
`cardioassist.term1.explanation_patient_b/v2`. No competing patient renderer remains;
`grep` for the retired names returns only the migration's table constant.

---

## 2. §4 — durable D4 provenance, genuinely integrated

**The defect that was live.** The served doctor adapter called
`trusted_educational_provenance` — the **D3** issuer. IBEE-R2's
`build_patient_b_presentation` **refuses** a D3 descriptor
(`patient_b_requires_trusted_d4_provenance`). Left alone, the doctor and the patient
would have been reading the same result under two different, inconsistent
provenances.

**The fix.** `explanation_adapter.evidence_provenance` now:

1. reads the **persisted** evidence row (it never builds or reconstructs one);
2. re-verifies it against the persisted result, assessment and activation;
3. projects it through `execution_evidence.r2_provenance_descriptor`, which itself
   refuses a row whose execution-identity fields are the builder's `""`/`0` defaults;
4. hands it to `trusted_d4_educational_provenance`, so IBEE-R2 remains the **sole**
   issuer of the genuine classification.

Every failure returns `None` — the honest answer, and what keeps the payload withheld.

**Proven** in `tests/backend/c3/test_d5_d_ibee_r2_integration.py` (8 tests):

| property | how it is proven |
| --- | --- |
| descriptor binds result / assessment / snapshot / digest / current-pointer | fields compared to the persisted rows |
| binding fingerprint matches R2's expectation | recomputed over the same five values |
| fabricated identity → nothing served | adapter returns `None` at the served boundary |
| tri-state preserved | `UNVERIFIED_UPSTREAM_PROVENANCE`, `WITHHELD_UNVERIFIED`, `values_are_fabricated is None` |
| reviewed-shaped identity reaches GENUINE | `GENUINE_EDUCATIONAL_INFERENCE`, `trusted_upstream=True`, D4 basis |
| the same descriptor satisfies Patient B | accepted by R2's `_require_d4_evidence` |
| altered evidence withholds | tampered row → `EvidenceRefused` |
| **result and mandatory evidence are atomic** | completing without a receipt raises `execution_evidence_required` and commits **zero** rows |

Legacy D4-B evidence is untouched and still authorizes only its own bounded scope; it
cannot reach the new scientific presentation because the D4 envelope is required.

---

## 3. §5 — the patient scientific read

`GET /v1/me/assessments/{assessment_id}/scientific-read?language=en|ar-EG`
(`en` default). The body is the presentation document itself, not an envelope.

**Documented two-arm union**

| arm | condition | `scientific_read_arm` | `presentation_status` | `patient_display_state` |
| --- | --- | --- | --- | --- |
| A | default; any failure | `A_STATUS_ONLY` | `PATIENT_DISPLAY_UNAUTHORIZED` | `STATUS_ONLY` |
| B | every gate passes | `B_PATIENT_B_SCIENTIFIC_RESEARCH_PRESENTATION` | `PATIENT_B_SCIENTIFIC_RESEARCH_PRESENTATION` | `SCIENTIFIC_RESEARCH_ONLY` |

**The capability.** `patient_b_scope.PatientBScopeCapability` satisfies R2's
`PatientBAuthorization` protocol structurally. It is:

* **unforgeable** — construction needs the module-private seal; no `from_dict`, no
  factory, no deserializer;
* **bound, not blanket** — it records the exact
  `(assessment_id, snapshot_id, result_id)` triple and refuses any other, so a
  capability for one assessment cannot be replayed for another;
* **issued only inside the read boundary** — `issue_patient_b_capability` takes no
  request object, no role, no flag, and mints only from a live grant row cross-bound
  to the pinned activation **and** the running revision.

The operator grant procedure (`grant_readiness` / `apply_grant` / `revoke_grant`) is
preserved from D5-D, relocated not redesigned.

**Non-enumeration.** Wrong patient and non-existent assessment return **byte-identical**
responses (`test_another_patient_gets_the_identical_answer_as_a_missing_assessment`).
Wrong role, absent grant, revoked grant, missing evidence and altered evidence all
degrade to arm A.

**A request cannot select arm B.** `test_no_request_input_can_select_arm_b` sends every
plausible claim (`role`, `patient_display_b`, `authorized`, `scope_id`, `capability`)
and none produces arm B. A source-level guard asserts the two authorization functions
cannot grow a `role` / `authorized` / `capability` parameter.

---

## 4. §6 — doctor read preserved

Route and authorization order unchanged. The four properties Central named are
asserted in `test_d5_d_doctor_integration.py` (7 tests):

* **no execution capability** — an AST import check over
  `joblib`/`pickle`/`torch`/`sklearn`/`subprocess`, plus source checks for
  `fit(`/`predict(`/`load_model`, so a language change cannot rerun inference;
* **one projection, one descriptor** — the pair renderer builds both languages from
  one payload and one evidence descriptor, so they cannot disagree about provenance;
* **withholding is real** — payload present + no verified evidence →
  `WITHHELD_UNVERIFIED`, `explanations is None`;
* **both languages, one result** — identical `current_result_id` and
  `snapshot_sha256` across `en` and `ar-EG`.

**GENUINE is unreachable in this Arena.** IBEE pins it to the real D-047 identity
(`MODEL_ID = cai_real_da-a2_da_a2_resting_v1`,
`BUNDLE_DIR_NAME = cai_real_cleveland_d047_…`) and no original-model execution happens
here. A verified durable row over a fabricated artifact still yields
`WITHHELD_UNVERIFIED`. This is §7, item 1 — **not** a PASS.

---

## 5. §7 — connected OCR closure

`PENDING_CANDIDATE_SCOPE_NOT_BOUND` is **gone**. The rationale for it was wrong: the
candidate delta is applied by `prepare` and `Database.verify_schema` recognises the
prepared stage, so the real application starts against it. The stage had simply never
been wired.

**Journey now exercised end to end, against the served HTTP surface**, using the
production operator procedure (`ocr_scope_grant.apply_grant`) — not a hand-inserted
row:

revoke → intake refused (`403 ocr_inference_not_authorized`) → re-grant → upload →
extract → confirm (from the extraction's own persisted fields) → persisted
`confirmed_values_sha256` → OCR-confirmed assessment → AI worker → `PENDING_REVIEW` →
doctor scientific read → review → follow-up.

**Two real harness defects found and fixed, not worked around:**

1. **The restart dropped the worker environment.** Stage 11 spawned the second app with
   only `common`+`doc_env`, so the restarted process was a *differently configured
   deployment* with no educational worker. Every post-restart assessment terminated
   `INFERENCE_UNAVAILABLE / real_ai_not_authorized`. A restart now reuses the full
   first-process environment, overriding only the port.
2. **The worker is one-shot by design** and the harness assumed otherwise. After one
   execution `EducationalWorker` schedules `server.shutdown` on a 0.25 s timer and
   refuses a second claim with `single_execution_claimed`. That is the isolation
   property, so the harness now respawns a worker per assessment on the same port.
   This is also why the runbook's §7 exists.

**Evidence labelled honestly.** `journey["ocr_evidence_kind"]` is derived from the
parser's own per-field `provenance_kind`; the accepted manifest parser emits
`OCR_EXTRACTED_UNCONFIRMED`, reported as **`PDF_TEXT_LAYER_PARSER`**, not Tesseract.
An unrecognised kind is `UNCLASSIFIED` and fails, rather than being bucketed into
either claim. No original-model execution is claimed.

**Refusals at three boundaries** (`test_d5_d_ocr_refusals.py`, 10 tests): intake
(decision takes no authority input; a refused intake persists **no** assessment row),
dispatch (absent config / malformed token / non-loopback URL each refuse with their
own code; a malformed token refuses rather than silently downgrading to SAFE_SCOPE),
and completion (missing evidence refuses the whole transaction — §4). **Manual intake
stays independent**: a manual submission succeeds with no OCR scope table present, and
a manual submission carrying an `ocr_source` is refused.

---

## 6. §8/§9 — contract and runbook

**Contract** (`test_d5_d_final_contract.py`, 12 tests):

* registered routes **==** served OpenAPI, as one set equality — both directions fail;
* the inventory count **equals** the live route count, so it cannot drift; no route is
  `UNCLASSIFIED`; exactly **two** scientific reads, both `GATED`;
* arm A validates against `presentation.schema.json`; the R2 schema pins all three
  contract discriminators; the arms are distinguishable by **value pair**, not by a
  header;
* exactly one discoverable `language` parameter (the patient route). The doctor route
  stays undeclared by an accepted decision, and a second test pins that separately so
  the patient route's declaration did not quietly change it.

**47 operations / 45 OpenAPI paths.** Adding one route perturbed **seven** independent
count guards across six files, which is the honest measure of how loosely the surface
had been pinned:

* `tests/backend/c2_core/test_c2_openapi.py` — served count, `C2_OPS`, and the frozen
  operation-id allowlist (which needed a new `"S5"` id, not just a +1);
* `tests/backend/test_openapi_http.py` — `EXPECTED_OPERATIONS`, `C2_OPERATIONS`, and
  `C3_OPERATIONS`;
* `tests/backend/c1/test_c1_contracts.py` and
  `tests/backend/c2/test_c2_scope_boundary.py` — the served-operation counts;
* `scripts/verify_term1_integrated.py` — the constants behind the `routes` area of the
  reproducible evidence, i.e. the script Central would run to check this branch.

One of those failures was **not** a stale constant. `test_openapi_http.py`'s
`C3_OPERATIONS` had been missing D5-A01's doctor scientific read since it was added; the
set equality passed only because the served set and the expected set were compared after
the same omission, while the separate count assertion was silently one short. The doctor
route is now listed and the count corrected, so the equality test is whole rather than
two-sided-blind.

`delivery/term1-shell/openapi.json` is a frozen artifact with a pinned sha1 and two tests
pinning it byte-for-byte, so it is untouched. The scripts that *walk* it are changed to
assert the invariant that actually holds — the live surface must still cover the
published 45/43 contract, and a shrink is a hard failure — so a future additive route
reports as growth instead of a false BLOCKED in the owner's Windows smoke run.

**Runbook** (`docs/term1/d5_c/OWNER_WINDOWS_FINAL_RUNBOOK.md`): §6 replaced with the
two-arm union, the arm-A verification script, the operator grant for B, and an explicit
warning not to grant B for a fabricated fixture. New §7 documents the one-shot worker
and the correct fix (restart the *worker*, not the backend). PowerShell throughout; no
POSIX heredocs.

**Defect found in the final-contract test itself:** `_registered_operations` yields
`(path, method)`, and unpacking it backwards made both equality tests vacuous. Fixed and
documented at the call site.

**Contract defect found in §5's error matrix:** the patient scientific read declared
`validation_failed` at **403**. The closed catalogue has it at **422**, and 422 is also
the correct semantic — an unusable `language` value is a client error, and reporting it
as 403 would disguise a typo as an authorization failure, which is the exact confusion
the two-arm union exists to prevent. The YAML now has a `422` block, the patient test
asserts `== 422`, the doctor test accepts `(403, 422)`, and the contract test enforces
the closed-catalogue pairing, so the original mistake is not reachable again.

---

## 7. Owner-local acceptance items — NOT marked PASS

Each of these is a precise acceptance item this Arena cannot close. None is reported as
a pass anywhere in the branch.

1. **GENUINE scientific provenance.** Requires an execution of the real D-047 artifact
   (`cai_real_da-a2_da_a2_resting_v1` / `cai_real_cleveland_d047_20261027T070610Z_deffa577`)
   so D4 persists genuine evidence and the doctor/patient reads reach
   `GENUINE_EDUCATIONAL_INFERENCE`. In Arena the integration is proven with a
   substitute identity in a disposable database; that proves the **seam**, not the
   science.
2. **Raster OCR.** Genuine Tesseract evidence requires a native binary and a rendered
   page. Arena used the PDF text-layer parser and says so. `EXTRACTION=RASTER_TESSERACT`
   is owner-only; the runbook's §5a probe decides which claim is permitted.
3. **A granted Patient Display B.** Arm B requires an operator to run
   `patient_b_scope.apply_grant`. It also requires item 1 for real content, so arm B
   with scientific values is owner-only. `PATIENT_DISPLAY_B` stays `NOT_AUTHORIZED`.
4. **The Windows run.** §9's procedure has not been executed on a Windows host. The
   commands are PowerShell and derived from the successful native D4-R4 approach, but
   "the runbook runs" is owner-local evidence.
5. **Arena 3's final reviewed dashboard package.** Not transferred, not merged. Arena 3
   (`3e69283a00a94bedfc0d8231a6dc50bb3b09e4b0`) is independently finishing R2 consumer
   compatibility; its tree could not be verified locally because fetching its branch is
   out of scope for this phase.
6. **Bilingual explanation in the continuous harness (stage 6).** `PENDING`, and now for
   a *sharper* reason than before: with R2 in place the renderer refuses the fabricated
   fixture. Rendering it would require faking evidence.

---

## 8. Verification

| suite | result |
| --- | --- |
| `tests/backend/` (full, including `c3/`) | **1779 passed, 20 skipped, 33 subtests passed, 0 failed** |
| `tests/experiments/` (full) | **1929 passed, 20 skipped, 0 failed** |
| `scripts/verify_term1_integrated.py` | **10/10 areas passed**, `routes` = 47/45/12 |
| `test_d5_d_api_inventory.py` | 17 passed |
| `test_d5_d_final_contract.py` | 12 passed |
| `test_d5_d_ibee_r2_integration.py` | 8 passed |
| `test_d5_d_doctor_integration.py` | 7 passed |
| `test_d5_d_patient_scientific_read.py` | 16 passed |
| `test_d5_d_ocr_refusals.py` | 10 passed |
| continuous harness stages | **19 stages: 18 PASS, 1 PENDING** (`6_bilingual_explanation`) |
| ruff | 924 at base → 914 |

The continuous ledger, all stages:

```
0_default_ocr_denial            PASS
1_upload_and_binding            PASS
2_assessment                    PASS
3_authorized_inference          PASS
4_durable_result                PASS
5_doctor_scientific_read        PASS
6_bilingual_explanation         PENDING   (IBEE requires the real D-047 identity)
7_review                        PASS
8_follow_up                     PASS
9_notification_inbox            PASS
10_read_acknowledgement         PASS
11_restart_durability           PASS
12_ocr_intake_candidate         PASS      (was PENDING_CANDIDATE_SCOPE_NOT_BOUND)
13_ocr_provenance               PASS      (was PENDING_CANDIDATE_SCOPE_NOT_BOUND)
14_patient_b_denial             PASS
15_evidence_class_distinct      PASS
16_withholding_is_honest        PASS
17_patient_b_authorized_read    PASS_REFUSED_WITHOUT_CAPABILITY
18_restart_durable_evidence     PASS
```

---

---

## 8a. An operational note for whoever re-runs this

`term1_ai_worker/d4r1_educational_activation.py::resolve_running_revision` refuses with
`working_tree_not_clean` unless `git status --porcelain` is empty. This is a *correct*
guard, and it has one operational consequence that is easy to misread: a full
`pytest tests/experiments/` run performed **while** the branch is being edited will fail
four module-scoped setup fixtures (`test_term1_d4r4_isolated_worker_orm.py` x2,
`test_term1_d5a_continuous_workflow.py` x2) with `EducationalActivationRefused:
working_tree_not_clean`.

That is not a regression and must not be "fixed" by relaxing the check. Commit first,
then run. Both §8 runs were executed on a clean tree.

---

## 9. What this phase did not do

No branch was merged. No force-push. No clinical use authorized. No production
migration promoted. No owner database, artifact, key, credential or evidence tree was
read, modified or re-created. No artifact identity was substituted for a real one in an
operational path. No fabricated execution was classified as genuine. Arena 1's and
Arena 3's branches were not modified. The original model was not executed.
