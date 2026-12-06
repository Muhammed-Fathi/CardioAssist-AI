# URC-R2 — final operational closure

**Date:** 2026-12-01 · **Branch:** `arena/4cda2423-cardioassist-ai`
**Entry identity:** `38125a2ae845c221f6ab6a8be6dcdcbdb5a78c41` / tree `d064ec33f6ba299158195eefa02f76c03dd699de`
**Tested revision:** the commit that adds this file cannot contain its own hash; the
authoritative value is `REMOTE_HEAD` in the external completion report, read from
`origin` after the non-force push.

---

## 1. Status

```
CHECKPOINT                              = URC_R2_FINAL_OPERATIONAL_CLOSURE
ENTRY_IDENTITY                          = PASS
PREVIOUS_ACCEPTED_COMPONENTS            = PASS (F01, F02, CLI, supervisor preserved)
OCR_SCOPE_INTAKE_ENFORCEMENT            = UNCHANGED_AND_ACTIVE
OCR_SCOPE_POST_INTAKE_DISPATCH_ENFORCEMENT = PASS
OCR_SCOPE_PRE_COMPLETION_ENFORCEMENT    = PASS
OCR_SCOPE_PRECOMMIT_ENFORCEMENT         = PRESENT_NOT_INDEPENDENTLY_FALSIFIABLE
OCR_ONLY_REVOCATION_WITH_PUBLICATION_ACTIVE = PASS
UNAUTHORIZED_RESULT_PERSISTENCE          = PREVENTED
MANUAL_SOURCE_INDEPENDENCE               = PASS
FALSIFYING_DISPATCH_CONTROL              = PASS (removing the gate fails exactly control B)
FALSIFYING_COMPLETION_CONTROL            = PASS (removing gate 2b fails exactly control C2)
WINDOWS_RUNBOOK_COMMAND_PARITY           = PASS
OPERATIONAL_CONFIRMATION_FLOW            = PASS (after a real defect was fixed)
ACTIVE_OBSOLETE_COMMAND_SWEEP            = PASS
RESTRICTED_WINDOWS_IDENTITIES            = OWNER_LOCAL_ACCEPTANCE_REQUIRED
WORKER_LISTENER_VS_EXECUTION_DISTINCTION  = PASS
FIXED_PORT_HANDOVER                      = PASS (1 passed, real worker)
MERGE                                    = HOLD
```

Numbers and stage results are in §9. `NOT_RUN`, `NOT_AUTHORIZED` and
`OWNER_LOCAL_ACCEPTANCE_REQUIRED` are used deliberately wherever Arena cannot
establish a fact.

---

## 2. Entry verification

| Check | Result |
| --- | --- |
| `git rev-parse HEAD` | `38125a2ae845c221f6ab6a8be6dcdcbdb5a78c41` |
| `git rev-parse HEAD^{tree}` | `d064ec33f6ba299158195eefa02f76c03dd699de` |
| remote branch | identical to local HEAD |
| previous candidate `a934db0` | verified ancestor |
| ahead / behind | 13 / 0 |
| changed paths since `a934db0` | 10 |
| working tree | clean |

---

## 3. R2-F01 — the OCR scope is enforced at dispatch and completion

### The finding, accepted in full

URC-R1 asserted the scope was consulted **at intake only**, and tested post-intake
revocation by revoking the *publication* grant. Central's rejection is correct: those
are different authorities, and a publication grant still at `GRANTED` says nothing
about whether OCR intake is still in scope. The historical reading is superseded.

### What changed in production

Three files, minimal, reusing the established helper. No new authorization policy and
no second decision function: every boundary calls
`ocr_inference_authorization.ocr_inference_decision`.

| File | Change |
| --- | --- |
| `backend/app/term1/educational_dispatch.py` | Before the worker is contacted, `_live_ocr_scope_permitted` re-decides the scope from durable rows; a non-permitting decision raises `ocr_scope_not_authorized` with **zero worker invocations**. `database` is now a parameter; `None` fails closed for OCR provenance. |
| `backend/app/term1/actual_integration.py` | Gate 2b, immediately after the zero-write fence and before any result row can exist, plus a matching re-sample in the precommit window. New refusal code `ocr_scope_not_bound`, distinct from the publication code. |
| `backend/app/term1/assessments.py` | `finalize_educational_dispatch` passes the database handle. No new authority — every value the decision uses is read back from committed rows. |

### Provenance is read, never supplied

Both boundaries read the **persisted** `assessment.source_kind` and the **persisted**
`assessment_document` binding. No request-supplied source label is trusted and no
document or extraction identity is invented. This is enforced by the schema, not by
convention: `tr_assessment_document_insert_guard` refuses an `OCR_SOURCE_REPORT`
binding unless a genuinely confirmed extraction exists for that document, and
`tr_assessment_pointer_update_guard` refuses any later update of `source_kind`. It is
therefore not possible to fabricate OCR provenance on a disposable database, which is
why the tests build the real chain.

### Manual independence is structural

A manual `source_kind` returns from the gate **before the scope is consulted at all**,
so a manual assessment completes exactly as it did before — control E drops the scope
table entirely and the manual path is unaffected.

### Nothing was weakened

The one-shot worker, snapshot integrity, execution evidence, the publication grant,
activation, fencing, idempotency and reconciliation are untouched. The publication
authority keeps its own refusal code and its own control (F).

---

## 4. Direct production-boundary evidence

`tests/backend/c3/test_urc_r2_ocr_boundaries.py` — **11 passed**. Each drives
`submit_assessment`, `finalize_educational_dispatch` and `complete_success`, not the
authorization helpers.

| Control | What it establishes |
| --- | --- |
| **A** | valid grants → dispatch contacts the worker, and does not fail on the OCR code |
| **B** | OCR-only revocation with publication still `GRANTED` → dispatch refuses `ocr_scope_not_authorized`, **zero worker invocations** |
| **C** | OCR-only revocation after dispatch → completion refuses |
| **C2** | a **live** attempt with only the scope revoked → completion refuses on `ocr_scope_not_bound` **and nothing else**, which is what makes C falsifiable |
| **D** | refused completion writes no result, no execution evidence and no success audit row; assessment is not `PENDING_REVIEW` |
| **E** | manual dispatch and completion unaffected with the scope revoked **and its table dropped** |
| **F** | publication revocation still refuses on its own code |
| **G1** | remove the dispatch gate → control B's scenario contacts the worker |
| **G2** | remove gate 2b → the OCR refusal disappears |
| **H** | revocation committed before completion refuses; no claim of worker cancellation |
| **I** | a dispatch that cannot read provenance fails closed rather than assuming manual |

### Falsification results, measured

* dispatch gate removed → **1 failed**, exactly `test_B_...`. All other controls pass.
* gate 2b removed → **1 failed**, exactly `test_C2_...`. All other controls pass.
* precommit OCR recheck removed → **0 failed**.

The third result is reported rather than hidden. Under SQLite's single-writer model a
revocation cannot physically land between gate 2b and `COMMIT` of the same
transaction, so the precommit layer can never be the first thing to refuse. It is
defence-in-depth matching the existing activation and publication re-samples, and it
becomes load-bearing only if the storage model ever permits a concurrent writer.
Reporting it as a passing falsifying control would be false.

### Concurrency, stated exactly

A revocation that commits **before** the completion transaction begins is visible to
it and refuses. A revocation that commits **after** a completion has already committed
does not unwrite that completion. Nothing here cancels a worker that was already
admitted; no cancellation exists and none is simulated.

---

## 5. R2-F02 — executable runbook parity

### The defect Central found, and the worse one behind it

Central saw the runbook invoking `ocr-scope` and `patient-b` without `--confirm`.
Investigating that surfaced a more serious fact: `--confirm` was only ever **read**
for `activate` and `admission`. On `ocr-scope`, `patient-b` and `revoke` the argument
was accepted by the parser and then ignored, so those three writes proceeded with **no
operator decision at all**. The URC-R1 docstring claiming every write required its
phrase was false. It is now true.

### Confirmation flow

Each grant has its **own** phrase, defined once in `scripts/term1_operate.py`, because
granting OCR scope, granting Patient Display B and revoking a grant are different
authorities and none may stand in for another. Missing or wrong → exit 2 with a
specific code (`ocr_scope_confirmation_required`, `patient_b_confirmation_required`,
`revocation_confirmation_required`).

Read-only commands (`verify-identity`, `discovery`, `activation-plan`,
`patient-b-status`) require **no** phrase. A read that demands consent teaches
operators to type the phrase without reading it. `patient-b-status` had acquired the
gate during this work and it was removed; a test now asserts the invariant in both
directions.

`activation-plan` also now requires the canonical UUID. It previously fell back to
the resolver's descriptive default and rendered a deployment id that `activate` would
refuse — a preview that does not match the thing it previews, and one that showed the
non-UUID every read gate treats as unpinned.

### The runbook now

* every write command carries its exact phrase and an explicit `$LASTEXITCODE` guard
  that stops the procedure;
* activation, admission, OCR scope, Patient B and revocation are five separate
  decisions, none implied by another;
* grants are verified through the **read gate** (`_read_publication_status`) and by
  **durable readback** (`SCOPE_READBACK`, `REVOCATION_EFFECTIVE`), never by the
  writer's own success message;
* admission refuses to overwrite an existing file and its revision and ACL are read
  back;
* Patient B can only be granted after the assessment, snapshot and result exist, and
  the CLI derives the triple from the database rather than accepting it;
* the sequence is chronological — each section's prerequisites are earlier.

Seven parity tests pin this so it cannot drift: exact phrases, exit-code guards,
read-gate verification, the five-stage distinction, the exact-revision checkout, the
restricted identities, and the absence of the inert `-m` invocation.

### Executed against disposable material

Full chain run through the CLI on a freshly migrated disposable database:

```
activate    -> ACTIVATION_STATE=ACTIVE  PUBLICATION_STATUS=GRANT_BOUND
ocr-scope   -> SCOPE_STATE=GRANTED  SCOPE_ID=EXC-TERM1-OCR-DEMO-V1
               SCOPE_TEMPLATE=CAI-DEMO-RESTING-CARDIAC-REPORT-V1
               SCOPE_PANEL=da_a2_resting_v1/1.0.0
revoke      -> REVOKED=patient-b  RESULT=DONE
```

`PUBLICATION_STATUS` is the read gate's verdict, not the writer's.

### Sweep

The D5-C runbook's ad-hoc `apply_grant` scribe blocks bypassed both the confirmation
gate and the audit trail. Both are redirected to `scripts/term1_operate.py`. The inert
`python -m ... apply-grant` form now appears only as an explicit warning; a test
enforces that. Frozen historical evidence, historical reports and the frozen OpenAPI
artifact were not touched.

---

## 6. R2-F03 — native Windows identities

### The finding, accepted

A different Python interpreter is not a different Windows security identity.
`subprocess.Popen` inherits the launching account, so a supervisor started from an
owner or administrator session yields workers running as that account. That is not
the accepted isolation model and must not be reported as if it were.

### What the runbook now requires

A new **§10b** on execution identity, built from
`TERM1_A1_R1_R4_SECURITY_DESIGN.md` and
`TERM1_A1_WINDOWS_A2_CONDITIONAL_RUNBOOK.md` — the documents that are the authority
here. It adds no new policy and invents no account name or path:

* **read-only discovery** to establish the real identities (`whoami /user`,
  `whoami /groups`, `Get-LocalUser`, `icacls` on the worker interpreter and
  `run_worker.py`), with explicit stop conditions — no administrator account, no write
  access to the artefact or signing key, no shared token with the OCR account;
* **two acceptable launch mechanisms** for the provisioned worker account, with
  credentials entered interactively and never written to a file, script, environment
  variable or report;
* **verification of the child's owner** via `Win32_Process.GetOwner`, from the pid the
  supervisor printed — if the owner is your own account, `WORKER_IDENTITY=FAILED`;
* all three execution identities distinguished: backend, OCR, educational worker;
* existing native ACL and token separation, restricted artefact and signing-key
  access, and one-shot isolation all preserved;
* **cleanup** verified by enumerating remaining `run_worker.py` processes.

### The five stages are now separate

`LISTENED` is evidence that the worker announced its listener. It is **not** evidence
that an assessment executed. The runbook records five distinct stages — process
started, listener ready, execution admitted, execution completed, durable result
committed — each with what it does and does not prove. Documentation that implied
otherwise was corrected in URC-R1 and is now pinned by a test.

### What Arena verified, and what it cannot

The supervisor's verdict logic, non-zero session exit and orphan-free shutdown are
pinned by POSIX tests against a stand-in launcher
(`tests/term1_dashboard/test_worker_supervisor_lifecycle.py`, 4 passed). Those tests
prove the **verdict**. They cannot prove Windows account isolation, DACLs or the
owner's actual machine identities, and no claim to the contrary is made.

`RESTRICTED_WINDOWS_IDENTITIES = OWNER_LOCAL_ACCEPTANCE_REQUIRED`.

---

## 7. Central's two residual decisions

**Deployment identifier.** `resolve_deployment_id`'s historical default is preserved
unchanged, per Central. The unified procedure supplies and enforces an explicit
canonical UUID at every write: `activate`, `admission`, `ocr-scope` and `patient-b`
all refuse without `CAI_DEPLOYMENT_ID`, and `activation-plan` no longer previews a
non-UUID. The same `deployment_id` reaches activation, the publication grant, the
signed admission, the worker environment and every subsequent grant, and the runbook
reads it back from the persisted rows rather than from the shell.

**Obsolete module commands.** Swept. The active unified runbook and the D5-C runbook
no longer instruct the inert form; it appears only inside explicit "do not use"
warnings. No frozen historical evidence, historical report or the frozen OpenAPI
artifact was rewritten.

---

## 8. Preserved from earlier findings

F01 (Arm B contract) and F02 (load-bearing gate) were **not reopened**; their tests
and the load-bearing authorization controls pass unchanged. The operational CLI, the
dashboard package and the supervisor's fixed-port handover correction are preserved.
No new model, LLM, research protocol, interface redesign or retraining. No change to
Arena 1 or Arena 3. `E:\CAI-A2-D4R4-Pass-01` and `E:\CAI-A2-D4R4-Integration` were not
read, migrated, revoked or reused.

---

## 9. Focused verification

| Suite | Result |
| --- | --- |
| R2 OCR boundaries (new) | **11 passed** |
| Operational CLI, incl. documented command forms | **27 passed** |
| F01 Arm B contract regression | **12 passed** |
| F02 live-gate regression | **11 passed** |
| Response-schema contract | **10 passed** |
| Worker supervisor lifecycle | **4 passed** |
| F01+F02+R2+CLI+supervisor together | **75 passed** |
| `tests/backend/c3` (affected C3) | **415 passed, 6 skipped** |
| Continuous workflow harness | **2 passed** |
| Real-worker fixed-port handover | **1 passed** |
| Integrated verifier | **10/10 areas passed** |

The integrated verifier's ten areas — sources, migration, preservation, parity,
triggers, barrier, startup, routes, contracts, workflow — all pass at this revision.

`PASS_REFUSED_WITHOUT_CAPABILITY` is distinct from a successful authorized disclosure
throughout. No genuine scientific evidence is claimed from fabricated fixtures.

No unrelated suites were rerun to inflate a count.

---

## 10. Remaining owner-local acceptance items

`NOT_RUN` in Arena, with the executable procedure in the runbook:

| Item | Where |
| --- | --- |
| Genuine original-model execution | owner's Windows host, §11 during a real assessment |
| Native Tesseract raster OCR | §1c and §14; Arena has no native binary |
| Authorized real Patient B display | §8, after the exact triple exists |
| Windows account isolation and DACLs | §10b.1–10b.4 |
| Browser visual capture | owner's browser; no browser binary in Arena |
| Full Windows acceptance | the whole runbook |

```
ORIGINAL_MODEL_EXECUTION_IN_ARENA = NOT_RUN
GENUINE_NATIVE_RASTER_OCR_IN_ARENA = NOT_RUN (no native Tesseract binary)
WINDOWS_NATIVE_ACCEPTANCE         = NOT_RUN (owner-local)
OCR_OPERATIONAL_AUTHORIZATION     = NOT_GRANTED
PATIENT_DISPLAY_B                 = NOT_AUTHORIZED
CLINICAL_USE                      = NOT_AUTHORIZED
OWNER_LOCAL_EVIDENCE              = UNTOUCHED
```

---

## 11. Honest limitations

* **The precommit OCR recheck is not independently falsifiable here.** Measured, not
  assumed; see §4.
* **No enforcement lives in the worker.** The gate is in the application process, which
  is the only place the worker is dispatched from. A worker modified to accept a
  hand-built request would bypass it — outside this boundary and outside this phase.
* **`tests/experiments/test_term1_d5a_continuous_workflow.py` is a durable-state
  harness**, not a live end-to-end run with a real worker and real model.
* **The fabricated 37-key payload is still fabricated.** Every control here is
  authorization-boundary verification.
* **Windows isolation is documented, not demonstrated** from Arena. That is what
  §10b exists for.
* **`ruff` is not a gate in this repository** (no configuration). Files this phase
  created are clean; pre-existing lint debt was not churned.

---

`MERGE=HOLD`. Stopping for Central review.
