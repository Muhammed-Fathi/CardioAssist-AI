# URC-R1 — final bounded closure

**Date:** 2026-12-01 · **Branch:** `arena/4cda2423-cardioassist-ai`
**Branch HEAD at time of writing:** see `git log -1` — the commit that adds this file
cannot contain its own hash, so the acceptance identity is the pushed branch HEAD
Central reads from `origin`.

---

## 1. Ten-line status

```
URC_R1                     = F01 CLOSED | F02 CLOSED | F03 CLOSED | F04 CLOSED | F05 CLOSED | F06 CLOSED
F01_ARM_B_HTTP_CONTRACT    = PASS  12/12   (tests/backend/c3/test_urc_arm_b_http_contract.py)
F02_LIVE_GATE_LOAD_BEARING = PASS  11/11   (tests/backend/c3/test_urc_live_gate_load_bearing.py)
F03_OCR_REVOCATION_BOUNDARY= PASS  10/10   (tests/backend/c3/test_urc_ocr_dispatch_completion_revocation.py)
F04_OPERATIONAL_COMMANDS   = PASS  17/17   (tests/backend/c3/test_urc_operational_commands.py)
F05_SUPERVISOR_HONESTY     = PASS   4/4    (tests/term1_dashboard/test_worker_supervisor_lifecycle.py)
F06_STALE_HANDOFF_CLAIMS   = CORRECTED     (URC_RELEASE_CANDIDATE_HANDOFF.md, URC_OWNER_WINDOWS_RUNBOOK.md)
PRODUCTION_CHANGES         = 2 files, both real defects (F03 gate documented as load-bearing; F05 supervisor verdict)
ORIGINAL_MODEL_EXECUTION   = NOT_RUN (in Arena)
MERGE                      = HOLD
```

---

## 2. Scope

Six findings Central named. Each was closed by **falsifying** a claim, not by
asserting it: for F01–F03 a deliberate probe broke the mechanism and the relevant
test failed, then `backend/` was restored and verified clean. No broad development
phase, no reopened research, no dashboard redesign, no worker transport change.

---

## 3. F01 — Arm B over real HTTP

**Claim under test:** the patient scientific read, served with the publication grant
bound, returns a body that validates **in full** against IBEE's unmodified Arm B
schema.

**Method.** Real `POST /v1/auth/login` to obtain a token, real
`GET /v1/me/assessments/{id}/scientific-read` through `TestClient(c2_app)` — the
accepted composition, not a hand-assembled app and not a stub route. The schema is
read from disk at `delivery/term1-ibee/`. No mocking of the route, the response
adapter, the final HTTP response or schema validation.

**12 tests.** Both arms validate against their own schema and fail the other's, so
"both validate" is not vacuous. Re-adding the removed `scientific_read_arm` marker
reproduces the rejection, so the passes cannot be passing for lack of strictness.

**Falsification probe:** 6 failed / 6 passed. `backend/` restored; `git status
--porcelain backend/` empty.

**Evidence class — this matters.** The fixture is **contract verification on
fabricated content over a disposable deployment**. It is *not* genuine
original-model evidence. `ORIGINAL_MODEL_EXECUTION_IN_ARENA` remains `NOT_RUN`.

---

## 4. F02 — the live gate is load-bearing

**Claim under test:** an otherwise-eligible deployment is served Arm B, and breaking
**any single** live-authority condition drops it to Arm A — including a control where
removing the gate flips A→B.

**11 tests**, each breaking exactly one condition from a verified Arm B baseline:
assignment revoked, original consent withdrawn, replacement consent, scope revoked,
scope absent, evidence altered, evidence missing, plus the gate's own direct
refusals. The baseline test gates the rest: without it the others prove nothing.

**The control Central asked for.** Removing the live gate serves an otherwise
ineligible fixture — the gate is load-bearing, not decorative.

**Falsification probe:** gate removed → 4 failed, including the gate-removal control.
Restored clean.

The real evidence-immutability triggers (`execution_evidence_is_immutable`) are
proven to exist before being dropped on the **disposable** database only, so case 6
is reachable there and remains unreachable in production.

---

## 5. F03 — revocation at the real dispatch and completion boundaries

**Claim under test:** revocation is enforced where the assessment actually passes,
not only in a helper.

**Boundaries and the mechanism that enforces each:**

| Boundary | Mechanism | Where |
| --- | --- | --- |
| admission | `ocr_inference_authorization` scope check | dispatch |
| dispatch | `educational_dispatch` live-authority check | before the worker is called |
| completion | post-intake grant gate in `complete_success` | `actual_integration.py` ~818-823 |
| read | `result_view` fail-closed + revision pin | `actual_integration.py` ~449 |

**10 tests**, driven through the production entry points for a **previously admitted**
assessment — not by calling a helper directly.

**Falsification probe.** Removing the post-intake grant gate in `complete_success`
failed exactly one test,
`test_C2_a_revoked_publication_grant_actually_REFUSES_a_completion`, and no other.
That is the signature of a load-bearing gate rather than a redundant one. Restored
from `/tmp/ai.bak`; `git status --porcelain backend/` empty.

**No implementation change was required for F03.** The enforcement was already
correct; only the tests were improved, as instructed.

**One diagnosis worth recording**, because it cost real time: `result_view` returns
`None` for *two independent* reasons — the publication grant, and
`REVISION_BOUND`, which compares the running git identity against the activation's
pinned `reviewed_commit`/`reviewed_tree`. A fixture with synthetic pins fails the
second even when the first holds. The tests pin the identity with
`monkeypatch.setattr(running_revision, "resolve_running_identity", ...)` **and** write
that same identity into the activation. This is a test-side identity pin, not a
bypass of the check.

---

## 6. F04 — executable operational mechanisms

**Claim under test:** every operational step the runbook tells the owner to perform
can actually be executed, and does what it says.

This one produced three **report-level defects**, all found by running the commands
rather than reading them.

### 6a. `python -m …apply-grant` exits 0 while doing nothing

`backend.app.term1.ocr_scope_grant` and `backend.app.term1.patient_b_scope` have **no
`__main__`**. The runbook's `python -m backend.app.term1.ocr_scope_grant apply-grant`
therefore imports the module, ignores the argument and exits **0 having written
nothing**. It reports success and grants nothing — the worst possible failure shape
for a procedure that grants authority.

Replaced with `scripts/term1_operate.py`, which calls the reviewed functions
unchanged, and the trap is called out inline in the runbook so the next reader does
not rediscover it.

### 6b. The default deployment id is not a canonical UUID

`resolve_deployment_id`'s default is `owner-local-educational-<hex16>` — 53
characters. `_activation_pinned_row` accepts a row only when `deployment_id`
round-trips as a canonical UUID. An operator accepting the default writes
`state='ACTIVE'` and then every **read** gate rejects it: completion refuses
`actual_integration_disabled`, and the grant commands report "no activation".

The D5-C runbook §3c already demands a canonical UUID `deployment_id`, so runbook and
function default disagree. The CLI now requires `CAI_DEPLOYMENT_ID` as a canonical
UUID and refuses otherwise. **The worker-module default was deliberately not
changed** — that is accepted behaviour and not this phase's call.

### 6c. Activation by environment variable established nothing durable

The runbook's §6a set `CARDIOASSIST_EDUCATIONAL_WORKER_URL`/`_TOKEN` and stopped.
Those are dispatch variables. No environment variable writes the activation row that
every gate reads. §6a now runs `activate` (which calls `apply_activation` unchanged)
and §6b covers the signed admission and admitted worker context.

### The CLI

`scripts/term1_operate.py` — `verify-identity`, `discovery`, `activation-plan`,
`activate`, `admission`, `ocr-scope`, `patient-b`, `patient-b-status`, `revoke`. Each
writing command requires its exact confirmation phrase. `patient-b` derives
`(snapshot_id, result_id)` from the database rather than inventing them, since the
grant's whole point is binding to that exact triple.

**17 tests**, run as a subprocess against freshly migrated disposable databases:
bare-invocation refusal, the confirmation requirement, the UUID requirement, the
documented inert-`-m` behaviour, durable effects read back from disk, audit lines, and
a no-secret-in-output check.

**Verified end-to-end chain** on a disposable database:

```
activate         -> ACTIVATION_STATE=ACTIVE   PUBLICATION_STATUS=GRANT_BOUND
ocr-scope        -> SCOPE_STATE=GRANTED       SCOPE_PANEL=da_a2_resting_v1/1.0.0
patient-b        -> GRANT_STATE=GRANTED       BOUND_ASSESSMENT/SNAPSHOT/RESULT from DB
patient-b-status -> READINESS=ALREADY_GRANTED CAPABILITY_LIVE=True
revoke           -> CAPABILITY_LIVE=False
```

`PUBLICATION_STATUS` is deliberately the **read gate's** verdict, not the writer's:
a writer reporting its own success proves nothing.

**A defect found by running it**: `admission` imported a `write_admission` that does
not exist and passed a decision object where individual pins are expected. Now uses
the real helpers — local signing and `write_new_private_file` at mode 0600, refusing
to overwrite an existing admission rather than destroying the record of an earlier
authorized session.

---

## 7. F05 — supervisor honesty

**Claim under test:** the supervisor's reported outcome is true.

**The defect.** It treated exit status as the verdict. The worker exits 0 both when
it completed an execution **and** when it never bound at all — the original
`python -m term1_ai_worker.d4r1_educational_worker` launcher did precisely that. An
operator reading "exited 0" would record an assessment as served that never happened.

**The fix**, in `delivery/term1-dashboard/scripts/worker_supervisor.py` only. The
worker's own source is untouched: same interpreter, same script, nothing added to its
environment except the inherited `CAI_WORKER_PORT`.

* requires the child's `worker listening on` banner before counting a generation as
  served — the only positive evidence available;
* prints `exited <code> LISTENED` or `exited <code> NEVER_LISTENED`, with a
  `FAILURE:` line to stderr in the second case;
* exits non-zero when no generation ever listened;
* gives the child its own process group and stops it in order on interrupt, so
  Ctrl-C cannot orphan a process holding the port and the token.

**4 tests.** Measured: a serving launcher reports `LISTENED` ×4 and exits 0; an inert
launcher that exits 0 reports `NEVER_LISTENED` ×2 and exits 1; a missing script
refuses before starting anything; and an interrupted supervisor leaves no live child.

**Not a redesign of worker transport.** The one-shot contract, the fixed port, the
token check and the request path are unchanged.

---

## 8. F06 — stale handoff claims

Three claims were wrong and one was stale, all corrected in
`URC_RELEASE_CANDIDATE_HANDOFF.md`.

1. **The transfer manifest was stale and mis-shaped.** It counted
   `scripts/worker_supervisor.py` "inside the transferred tree". It was never
   transferred — it was *added*. Re-verified against the immutable Arena 3 source
   (`854b1c0ba716d2009b9c2a4f04ee835dfac1a0f7`): **142 transferred paths, 136 still
   byte-for-byte identical, 6 modified, plus 2 added, 144 today.** Each modified file
   now carries its reason.

2. **"Three successive PIDs, each exiting 0"** was the weak claim F05 replaced. §7a
   now states what the supervisor actually proves and why exit status alone is not
   evidence.

3. **The port-handover table's success column** read `exited 0`. It now reads
   `exited 0 LISTENED`, so the two columns differ in the verb and not only in the
   code.

4. **The runbook's checkout verified a branch, not a revision.** A branch name is not
   an acceptance identity. §2 now detaches at the approved commit and *asserts* both
   the commit and the tree, then re-verifies with `verify-identity`, which resolves
   the same pair using the function the activation decision uses.

---

## 9. Verification actually run

| Suite | Result |
| --- | --- |
| F01–F06 focused (6 files) | **65 passed** |
| `tests/backend/c3` + `tests/term1_dashboard` | **808 passed, 6 skipped** |
| `tests/experiments/test_term1_d5a_worker_port_handover.py` (real worker) | **1 passed** |
| F01+F02+F03 alone, after the revert of cosmetic edits | **33 passed** |

Lint: no ruff configuration exists in this repository, so `ruff` is not a gate here.
The files this phase **created** are ruff-clean and formatted; the pre-existing
F01–F03 test files carry unused imports from their own rewrites, which were left
alone deliberately rather than churn verified deliverables for cosmetics.

No scratch files remain in the repository. `git status --porcelain` is clean.

---

## 10. What is NOT claimed

```
PATIENT_DISPLAY_B             = NOT_AUTHORIZED
OCR_OPERATIONAL_AUTHORIZATION = NOT_GRANTED
CLINICAL_USE                  = NOT_AUTHORIZED
OWNER_LOCAL_EVIDENCE          = UNTOUCHED
ORIGINAL_MODEL_EXECUTION      = NOT_RUN (in Arena)
NATIVE_TESSERACT_OCR          = NOT_RUN
AUTHORIZED_REAL_PATIENT_B     = NOT_RUN
WINDOWS_ACCEPTANCE            = NOT_RUN (owner-local)
BROWSER_CAPTURE               = NOT_PRODUCED (no browser binary in this sandbox)
MERGE                         = HOLD
```

* F01/F04 fixtures are **contract verification on fabricated content over disposable
  deployments**, not original-model evidence.
* No genuine model was executed, no native Tesseract raster OCR was run, and no real
  Patient B display was authorized.
* No real owner-local scopes were granted in Arena.
* The frozen `delivery/term1-shell/openapi.json` was not regenerated.
* No owner database, artifact, key, credential or evidence tree was read, modified or
  re-created. Arena 1 and Arena 3 are unmodified.
* The signed model artifact was not replaced with anything.

---

## 11. Two items for Central's judgement

Both are report-level; neither was changed without authorization.

1. **`resolve_deployment_id`'s default disagrees with the runbook.** The runbook
   requires a canonical UUID; the function's default is not one. The CLI now enforces
   the runbook's rule. The function default itself is untouched — deciding whether it
   should change is Central's call, not this phase's.

2. **The inert `-m …apply-grant` form may exist in other documents.** It was found
   and removed from `URC_OWNER_WINDOWS_RUNBOOK.md`. Any other procedure carrying it
   grants nothing while reporting success, and should be swept.

---

`MERGE=HOLD`. Stopping here for Central review.
