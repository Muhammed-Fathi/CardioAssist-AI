# Unified release candidate — canonical handoff

**Status:** `MERGE=HOLD` · `CLINICAL_USE=NOT_AUTHORIZED` ·
`PATIENT_DISPLAY_B=NOT_AUTHORIZED` · `OCR_OPERATIONAL_AUTHORIZATION=NOT_GRANTED` ·
`OWNER_LOCAL_EVIDENCE=UNTOUCHED` · `ORIGINAL_MODEL_EXECUTION_IN_ARENA=NOT_RUN`

This is the §9 return. It states one candidate, what went into it, what actually
ran, and — in §8 — the four things that must **not** be marked PASS before the
owner's native Windows evidence exists.

---

## 1. The candidate

| | |
| --- | --- |
| Branch | `arena/4cda2423-cardioassist-ai` |
| Base | `a2c7987` (the accepted final backend assembly) |
| Previous accepted HEAD | `a870b6e6b7aef17c29ae0df157df6566d8f70c0b`, tree `e74d5a6` |

The **exact** candidate commit and tree are in §10, which is the only place they
appear. They are deliberately not repeated here: a document cannot contain its own
hash, and every earlier draft that tried produced a stale claim the moment it was
committed. §10 also names the revision the §6 numbers were produced on, which is a
different and immutable claim.

---

## 2. Component revisions

### IBEE-R2 — transferred, unchanged, not re-implemented

| | |
| --- | --- |
| Branch | `arena/7f525839-cardioassist-ai` |
| HEAD | `7cc7e50782b8ea90198fa4d765d3bdf761ac51f8` |
| Tree | `c527c910ef64824adecd03dcccf5bb180bb80cff` |

Preserved byte-for-byte in the previous phase and **not modified by this one**. The
only IBEE-adjacent change in this assembly is in Arena 2's adapter
(`backend/app/term1/patient_scientific_read.py`), never in IBEE.

### Final dashboard — transferred, then adapted

| | |
| --- | --- |
| Branch | `arena/b7a7d9ec-cardioassist-ai` |
| HEAD | `854b1c0ba716d2009b9c2a4f04ee835dfac1a0f7` |
| Tree | `80f093f0981953e192a75d5fb92e5f062a1be51e` |

---

## 3. Transfer manifest

**142 paths**, all under the three authorized roots, transferred from the pinned
revision in a single pristine commit (`af79abd`) before any adaptation:

| Root | Paths |
| --- | --- |
| `delivery/term1-dashboard/**` | 111 |
| `tests/term1_dashboard/**` | 19 |
| `docs/term1/dashboard/**` | 12 |

**Byte-for-byte verified.** The sorted `<blob> <path>` listing of the pinned
revision and of the destination index were compared; the diff was empty for all
142. The method was `git checkout <sha> -- <roots>`, so identity is structural
rather than re-derived.

Nothing outside the three roots was touched. No Arena 3 branch was modified. The
frozen `delivery/term1-shell/openapi.json` and every accepted backend file are
untouched by the transfer.

### Integration-specific modifications — 6 modified, 2 added

Re-verified against the immutable Arena 3 source
(`854b1c0ba716d2009b9c2a4f04ee835dfac1a0f7`) after the URC-R1 changes, because the
earlier count in this section was stale: 142 transferred paths, of which **136 are
still byte-for-byte identical** and 6 are modified. Two files have been added since
the transfer, so the three roots now hold 144 paths.

Modified inside the transferred dashboard tree — 4 files:

| Path | Why |
| --- | --- |
| `term1_dashboard/transport/capabilities.py` | the inventory described the older D5-D surface, in which the patient scientific read was not served |
| `term1_dashboard/transport/base.py` | the served route must be requested, not pre-emptively refused |
| `tests/term1_dashboard/test_connected_ui.py` | the route inventory test treated the historical `da7c5ea4` pin as authoritative |
| `tests/term1_dashboard/test_patient_b_consumer.py` | asserted `PENDING_D5_D` |

Modified in `tests/term1_dashboard` — 2 files:

| Path | Why |
| --- | --- |
| `tests/term1_dashboard/test_patient_science_ui.py` | asserted the default build sends nothing |
| `tests/term1_dashboard/test_transport_contract.py` | asserted `PENDING_D5_D` |

Five of those six are the honest consequence of the route existing. The sixth
(`test_patient_science_ui.py`) is the same consequence on the UI side.

Added — 2 files, neither of them a modification of transferred code:

| Path | Why |
| --- | --- |
| `delivery/term1-dashboard/scripts/worker_supervisor.py` | **new** — the worker lifecycle §7 required; nothing transferred was edited to make it work |
| `tests/term1_dashboard/test_worker_supervisor_lifecycle.py` | **new** — URC-R1 F05; pins that a zero exit is not evidence a worker served |

The transfer count above (142) and the byte-identity count (136) are both
reproducible with `git ls-tree` against the pinned revision; run them rather than
trusting this table.

Outside the dashboard tree, 2 files — both consequences of the §11a defect, and
neither of them dashboard work:

| Path | Why |
| --- | --- |
| `term1_ai_worker/d4r1_educational_worker.py` | drain the request stream before closing, so the one-shot worker can hand its fixed port to its successor (`6a47e50`) |
| `tests/experiments/test_term1_d5a_worker_port_handover.py` | **new** — pins that handover so it cannot regress silently (`9f34fb9`) |

No accepted backend file was overwritten. The worker change is additive: a
constant, a bounded drain, and no change to the one-shot claim, the token check,
the request validation, the admission path or the persistence path. The rest of
that file is byte-for-byte as delivered, deliberately — `ruff format` would
rewrite unrelated lines and it is not format-gated in this repository.

---

## 4. §4 — the response-schema correction

**The defect.** Both authoritative IBEE schemas are `additionalProperties: false`
and neither declares `scientific_read_arm`. The route appended it to **both** arms.
Every scientific and authorization boundary was correct, and a strict client still
had to reject the response.

**The correction.** The marker is removed from both arms. They remain
distinguishable by `schema_version`, which is a distinct `const` in each schema,
with the schema-pinned `patient_display_state` as a cross-check — implemented as
`arm_of()`, which is now what callers and tests read.

No schema was weakened. `additionalProperties` is untouched in both. The client
does not strip fields.

**Verification.** `tests/backend/c3/test_urc_response_schema.py`, 11 tests:

* arm A validated **against the real served endpoint**, whole body;
* arm B rendered through IBEE's established seam, whole body;
* both against the **unmodified schema file read from disk** — not a restatement;
* arm A fails schema B and arm B fails schema A, so "both validate" is not vacuous;
* re-adding the marker reproduces the rejection, so the passing tests cannot be
  passing for lack of strictness.

Arm B is explicitly labelled **contract verification on isolated test material**,
not genuine original-model evidence. It was never exercised at all before this,
so its schema compatibility had simply been unverified.

---

## 5. §5 — authorization closure

### Live assignment and consent

`get_assessment` establishes ownership and snapshot integrity. Its patient branch
filters on `patient_id` and verifies the snapshot digest; it does **not** re-check
the assignment or consent the assessment was created under. For a status-only page
that is correct. For a scientific disclosure it is not.

`_require_live_authorization` now runs inside the B gate chain, using the accepted
C2 primitives (`require_owned_assignment`, `active_consent_exists`) plus a check
that the assessment's **own** `consent_id` is still live — so a patient who
withdraws and later re-consents has not retroactively re-authorized an earlier
assessment.

**It degrades to arm A rather than refusing.** A lapsed relationship is not an
attack on the route: the patient may still legitimately see the status of their own
assessment, and erroring would make the route an oracle for which gate lapsed.

Verified by `test_urc_authorization_closure.py`, 8 tests: live control, revoked
assignment, withdrawn consent, consent replaced by a newer row, wrong role, wrong
owner (byte-identical non-enumeration preserved), and a negative control that
bypasses the gate and proves it is load-bearing rather than decorative.

### OCR scope transition

The existing tests covered an unconfigured dispatcher and missing evidence. Neither
covered "granted, intake happened, then revoked". `test_urc_ocr_scope_transition.py`
adds that one transition: live → revoke → refused with a **scope** refusal rather
than "no grant at all", plus a re-grant to prove nothing is cached.

### URC-R2 — the scope is enforced at three boundaries, not one

URC-R1 published `test_urc_ocr_dispatch_completion_revocation.py`, which asserted the
OCR scope was consulted **at intake only** and substituted revocation of the
*publication* grant for revocation of the OCR-specific one. Central rejected the
substitution, correctly. That file is **deleted**; its replacement is
`test_urc_r2_ocr_boundaries.py`, and the behaviour it demanded now exists:

| boundary | production entry point | enforcement |
| --- | --- | --- |
| intake | `submit_assessment` | unchanged |
| dispatch | `finalize_educational_dispatch` → `dispatch_educational_execution` | **new**: live scope re-decided before the worker is contacted |
| completion | `complete_success` gate 2b | **new**: live scope re-sampled after the zero-write fence |

Eleven tests drive those production entry points, not helpers. Six map to Central's
required controls A–H, plus a live-attempt isolation control, the fail-closed default
when provenance cannot be read, and the manual-independence control.

**Falsification, measured.** Removing the dispatch gate fails exactly control B, and
nothing else. Removing gate 2b fails exactly control C2, and nothing else. Removing
the precommit recheck fails **nothing** — under SQLite's single-writer model a
revocation cannot land between gate 2b and `COMMIT` of the same transaction. That
layer is defence-in-depth and is reported as such, not as a passing control.

**The provenance cannot be fabricated.** `tr_assessment_document_insert_guard` refuses
an `OCR_SOURCE_REPORT` binding without a genuinely confirmed extraction, and
`tr_assessment_pointer_update_guard` refuses any later update of the persisted
`source_kind`. So the tests build the assessment through the real intake service; the
schema is what makes that the only honest option.

**Manual independence is structural, not incidental.** A manual `source_kind` returns
from the gate before the scope is consulted, so a manual assessment completes exactly
as before even with the scope table dropped entirely.

---

## 6. §6 — actual backend/client integration, and what actually ran

A disposable deployment was built on a fresh SQLite database at the accepted head
with the prepared stage applied, supervised by a real `uvicorn` process. **Nothing
here is a TestClient.**

### Live HTTP run — `tests/experiments/urc_live_client_run.py`

| Step | Result |
| --- | --- |
| served inventory | **47 operations / 45 paths** |
| doctor temp → real password, then session | 200, `role=doctor` |
| verified visit + invitation + patient register | 201 |
| health profile PATCH, manual assessment, poll | `INFERENCE_UNAVAILABLE` / `real_ai_not_authorized` |
| **patient scientific read (HTTP 200)** | `schema_version ...presentation/v1`, `patient_display_state STATUS_ONLY` |
| … validated against the **unmodified** schema | **PASS** |
| … carries the undeclared marker | **False** |
| doctor scientific read | `research_output = None` (withholding) |
| OCR-confirmed submission | **403 `ocr_inference_not_authorized`** |
| history | populated |
| restart durability | assessment, read and schema validity all survive a **real process restart** |

### The dashboard's own client, against the same live backend

Driven through `HttpTransport` — the shipped client class, not a mock:

* patient session authenticates (`role=patient`), doctor session (`role=doctor`);
* assessment created through the client;
* **patient scientific read validated against the schema the dashboard itself
  ships**, in English and Egyptian Arabic (`direction=rtl`);
* the UI classifier returns `STATUS_ONLY`, `renders_science=False` — correct;
* doctor read withholds.

### What could NOT be done, and is not claimed

* **Browser screenshots.** No browser binary exists in this sandbox and the
  Playwright Chromium download host is unreachable. No screenshot is produced or
  fabricated here. The dashboard served HTTP 200 and its client was exercised
  programmatically; the visual capture remains owner-local.
* **OCR-confirmed admission.** No OCR scope is granted, so the honest outcome is
  the documented 403.
* **Genuine explanation.** Needs the real D-047 artifact.

### Worker lifecycle

The worker is one-shot by design and that isolation is **unchanged**. But there is
no subprocess call anywhere in the dashboard package, so a second assessment would
find no worker and get `real_ai_not_authorized` — the undisclosed manual
intervention §7 rules out.

`scripts/worker_supervisor.py` runs the **existing, unmodified** worker module as a
child process and starts a fresh one each time the previous exits. The worker's own
source is untouched: the supervisor passes it the same interpreter and script the
runbook already names, and adds nothing to the worker's environment except the
inherited `CAI_WORKER_PORT`.

#### 7a. A zero exit is not evidence that a worker served

URC-R1 F05 found the supervisor treating exit status as the verdict. It is not one.
The worker exits 0 both when it completed an execution **and** when it never bound
at all — the original `python -m term1_ai_worker.d4r1_educational_worker` launcher
did exactly that, because the module has no `__main__`: it imported, ignored the
arguments and exited 0 having served nothing. An operator reading "exited 0" would
record an assessment as served that never happened.

The supervisor now requires the child's `worker listening on` banner before counting
a generation as served, and prints `exited <code> LISTENED` or
`exited <code> NEVER_LISTENED`, with a `FAILURE:` line to stderr in the second case.
A session in which nothing listened exits non-zero.

Two further properties are now pinned: the child gets its own process group, so
Ctrl-C stops it in order rather than orphaning a process holding the port and the
token; and the shutdown path is verified, not assumed.

`tests/term1_dashboard/test_worker_supervisor_lifecycle.py` pins all of it — 4 tests
against a stand-in launcher, because the supervisor's own contract is the subject.
The real worker's port handover is separately pinned by
`test_term1_d5a_worker_port_handover.py` against the real class. It grants nothing;
the backend still requires its URL and 64-hex token.

---

## 7. §7 — owner-local entry points

`docs/term1/final_assembly/URC_OWNER_WINDOWS_RUNBOOK.md`, 19 sections: read-only
discovery, exact checkout, a new isolated database, the prepared stage, then
**three separate typed confirmations** (educational activation, bounded OCR,
Patient Display B), backend startup, OCR worker, supervised educational worker,
dashboard startup, manual and OCR verification, bilingual verification, doctor
workflow, restart, clean shutdown.

PowerShell throughout. Where a machine-specific path is unknown the runbook gives a
**read-only discovery command** rather than a guessed default — notably `py -0p`
for the interpreter.

**Not executed in Arena, and it does not claim to be.**

---

## 8. Owner-local acceptance items — NOT marked PASS

1. **Genuine original-model execution on the unified candidate.** Needs the real
   D-047 artifact and an actual run. Arena proved the seam over a substitute
   identity in a disposable database.
2. **Genuine Tesseract raster OCR.** Needs a rendered page and the native binary.
   Arena used the PDF text layer and says so.
3. **Authorized real educational patient scientific display.** Needs 1, plus an
   operator grant of `patient_b_scope`. A served route with a grant over a
   fabricated artifact still correctly answers status-only.
4. **Full native Windows acceptance.** The runbook has never run on Windows.

Also outstanding: Arena 3's package is transferred and adapted, but its own
reviewed-state claims are Central's to reconcile; and harness stage
`6_bilingual_explanation` remains `PENDING` because R2 makes the renderer refuse
the fabricated fixture — rendering it would mean faking evidence.

One item moved the other way and is worth stating plainly, because it was
previously reported as infrastructure noise. The continuous harness failure
described in §11a was a **product defect in the one-shot worker**, not leaked
test state. It is fixed (`6a47e50`) and pinned (`9f34fb9`). It would have broken
the *second* assessment of the owner's Windows session. It is the only item in
this document that was once judged benign and turned out not to be.

---

## 9. React and Flutter — the shared contract

`docs/term1/dashboard/PATIENT_B_SCIENTIFIC_CONSUMER.md` is the forward pointer for
both clients. Three things in it matter more after §4:

1. **Validate the whole response against the pinned schema.** Both schemas are
   `additionalProperties: false`. Do not strip or ignore unknown fields — a body
   carrying one is a backend contract violation and should be surfaced, not
   quietly cleaned. That is precisely how the `scientific_read_arm` defect stayed
   invisible.
2. **Identify the arm from `schema_version`**, with `patient_display_state` as the
   cross-check. There is no marker and there will not be one.
3. **A served route is not an authorization.** Status-only is the correct default
   answer, not an error state. Do not treat route presence as permission to show
   science, and do not treat status-only as a failure to retry.

---

## 10. Exact revision, and where the numbers come from

The candidate HEAD and tree are the branch tip at publication. Because a document
cannot contain its own hash, the authority is the remote ref, and the handoff
records the **revision under test** instead:

```
tested revision : recorded per §6 run; any later commit that touches product code
                  supersedes §6 and requires a re-run
remote authority: refs/heads/arena/4cda2423-cardioassist-ai
```

Commands that reproduce it:

```bash
git fetch origin
git rev-parse origin/arena/4cda2423-cardioassist-ai
git rev-parse origin/arena/4cda2423-cardioassist-ai^{tree}
git status --porcelain          # must be empty before any test run
```

---

## 11. Test evidence

Every number below was produced on a **clean tree**. The harness refuses a dirty
one with `working_tree_not_clean`, by design — a run from uncommitted state cannot
be reproduced from a commit.

| Suite | Result |
| --- | --- |
| `tests/term1_explanations/` + `tests/backend/c3/` | **406 passed, 6 skipped** |
| `tests/term1_dashboard/` | **399 passed** |
| `scripts/verify_term1_integrated.py` | **10/10 areas passed**, routes 47/45/12 |
| `test_urc_response_schema.py` | 11 passed |
| `test_urc_authorization_closure.py` | 8 passed |
| `test_urc_ocr_scope_transition.py` | 4 passed |
| continuous harness `test_term1_d5a_continuous_workflow.py` | **2 passed** — 18 stages `PASS`, 1 `PENDING` |
| new `test_term1_d5a_worker_port_handover.py` | 1 passed (fails at generation 2 against the unfixed worker) |
| `test_term1_d4r1_application_workflow.py`, `test_term1_d4r4_isolated_worker_orm.py` | 36 passed together with the two above |
| live HTTP client run | see §6 |

Per §8 of the instruction, the full backend and experiments suites were **not**
re-run; only directly affected suites were.

### 11a. The harness failure was a real defect, and it is fixed

The harness failed for a long time with

```
AssertionError: child never reported (exit=1)
OSError: [Errno 98] Address already in use
```

The first explanation offered here was **leaked worker processes from earlier
runs**. That explanation was wrong. The orphans were real, but clearing every one
of them (and confirming `ss -ltnp` showed nothing) did not change the outcome. The
failure reproduced on a clean machine.

The actual cause is in the worker's response path, not in its dispatch. The
educational worker is one-shot and binds with `allow_reuse_address = False`, so
the **second** assessment needs a **new process on the same port** — the
application reads its worker origin from an environment variable fixed at start.
A port cannot be rebound while a connection on it is in `TIME_WAIT`, and
`SO_REUSEADDR` does not rescue a `TIME_WAIT` from a *completed* connection. The
worker closed its side first, so it always owned the `TIME_WAIT` and the
successor always died in its constructor. Measured on one fixed port, 8 successive
generations of the real worker:

| | generations that bound |
| --- | --- |
| closing first (as delivered) | **1 of 8** — generation 2 could not bind |
| draining the request stream first (fix) | **8 of 8** |

The fix is `6a47e50`: drain the request stream before closing, bounded by
`DRAIN_SECONDS`, falling through to a normal close so a slow client cannot wedge
the worker. The isolation properties are untouched — still one socket per
execution, still one execution per process, still a refusal rather than a retry.

This mattered beyond the harness. Section 7's supervisor restarts the worker on a
fixed port between assessments, so the same defect would have made the **second
assessment of the owner's Windows session fail** — the exact undisclosed manual
intervention the runbook must not depend on. Verified through the supervisor
against the real worker, four generations, each driven by a real request:

| | supervisor outcome |
| --- | --- |
| with the fix | 4/4 generations `exited 0 LISTENED` |
| without it | generation 1 `exited 0 LISTENED`, generations 2–4 `exited 1` (`Address already in use`) |

An earlier version of this table recorded `exited 0` alone as the success column.
That was too weak a claim, and URC-R1 F05 corrected it: the worker also exits 0
when it never bound at all, so the supervisor now requires the listening banner
before counting a generation as served and reports `NEVER_LISTENED` otherwise
(§7a). The two columns above now differ in the verb as well as the code, and the
distinction is the one that matters.

`test_term1_d5a_worker_port_handover.py` pins this. It is deliberately falsifying:
it was first written with a fresh port per generation, which passed against the
unfixed worker and therefore proved nothing; it now shares one port and fails at
generation 2 without the fix.

The harness report itself:

```
0_default_ocr_denial            PASS      10_read_acknowledgement        PASS
1_upload_and_binding            PASS      11_restart_durability         PASS
2_assessment                    PASS      12_ocr_intake_candidate       PASS
3_authorized_inference          PASS      13_ocr_provenance             PASS
4_durable_result                PASS      14_patient_b_denial           PASS
5_doctor_scientific_read        PASS      15_evidence_class_distinct    PASS
6_bilingual_explanation         PENDING   16_withholding_is_honest      PASS
7_review                        PASS      17_patient_b_authorized_read  PASS_REFUSED_WITHOUT_CAPABILITY
8_follow_up                     PASS      18_restart_durable_evidence   PASS
9_notification_inbox            PASS
```

`6_bilingual_explanation` stays `PENDING` for the reason given in §8: R2's
renderer refuses the fabricated fixture, and rendering a substituted document
would be presenting derived material as genuine output. `17` is
`PASS_REFUSED_WITHOUT_CAPABILITY` because Patient Display B is not authorized;
the harness treats an honest refusal as the pass condition, not as a skip.

---

## 12. Current authorization state

```
PATIENT_DISPLAY_B             = NOT_AUTHORIZED
OCR_OPERATIONAL_AUTHORIZATION = NOT_GRANTED
CLINICAL_USE                  = NOT_AUTHORIZED
MERGE                         = HOLD
OWNER_LOCAL_EVIDENCE          = UNTOUCHED
ORIGINAL_MODEL_EXECUTION      = NOT_RUN (in Arena)
```

The patient scientific read is **SERVED**. That is route existence and nothing
more. The four facts stay separate and the code, the tests and the dashboard
inventory all say so explicitly.

---

## 13. Known limitations

* **Policy decision, not a defect.** `C3_OPERATIONS` gained one route, which
  perturbed seven count guards in six files. Each is now updated *with* a
  set-identity or composition assertion rather than a bare `+1`, so the next
  addition fails loudly instead of silently shifting a number.
* **The frozen OpenAPI artifact stays frozen.** `delivery/term1-shell/openapi.json`
  is pinned at 45/43 with a sha1 two tests enforce. It is **historical**; the live
  surface is 47/45. Scripts that walk it now assert the live surface *covers* it,
  with a shrink as a hard failure.
* **Inherited lint debt.** `ruff check delivery/term1-dashboard/` reports 63 issues
  in the transferred package. These predate integration and are not introduced
  here; the seven files this phase changed are individually clean.
* **`streamlit`/`pandas`/`altair` were installed** into the development venv during
  this work. 185 dashboard tests import streamlit and cannot run without them.
* **No browser capture** — see §6.
* **Arena 3's own review state** is not reconciled here; only its source is.

---

## 14. What this phase did not do

No branch was merged. No force-push. No clinical use authorized. No production
migration promoted. No owner database, artifact, key, credential or evidence tree
was read, modified or re-created. No artifact identity was substituted for a real
one in an operational path. No fabricated execution was classified as genuine. No
Arena 1 or Arena 3 branch was modified. The original model was not executed. No new
model or LLM was created.

The candidate is ready for the owner's native Windows acceptance. It is not
clinically usable.
