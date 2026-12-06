# URC-R4 — Secure Custody and Native Launch Closure

**Handoff record.** One record for R4. Everything below is either executed, inspected, or
explicitly marked as the owner's to run. Where a claim rests on source inspection rather
than execution, it says so.

| | |
| --- | --- |
| Repository | `Muhammed-Fathi/CardioAssist-AI` |
| Branch | `arena/4cda2423-cardioassist-ai` |
| R4 entry | `2aa8ba8` / tree `a53cd48` (URC-R3, accepted) |
| R4 exit (this record) | see §2 — recorded at the point of handoff, not before |
| Scope | final bounded corrective implementation. No new feature, no new research, no new endpoint. |

---

## 1. What R4 changed, and why each change is on a production path

Twenty-six paths. Each one is either (a) a new module only the restricted path can reach,
(b) a new file only the Windows procedure reads, (c) test coverage, or (d) a bounded,
justified edit to an existing production file. Group (d) is the only one that needs a
per-change argument, and it is the only part of this section that is worth reading
closely.

### 1.1 New production modules (unreachable from any existing path)

| Path | Purpose | Reached by |
| --- | --- | --- |
| `term1_ai_worker/d4r1_deployment_attestation.py` | Ed25519 sign/verify, exact 19-key document set, separate `TrustAnchor`, bounded reads | the two modules below only |
| `term1_ai_worker/d4r1_custodian_attestation.py` | owner-side issuance: runs the existing HMAC chain, then signs its result | `attest` CLI command |
| `term1_ai_worker/d4r1_restricted_admission.py` | worker-side admission with **no key in any form** | `restricted_admitted_context` only |
| `term1_ai_worker/d4r1_deployment_keys_cli.py` | `key init`, `key anchor`, `attest`, `stage`, `verify` | invoked by the owner as a module |

**Why they are new rather than a flag on the existing loader:** the existing
`from_verified_real_bytes` path calls `verify_accepted_real_artifact_bytes`, which
re-invokes `verify_trusted_local_bundle` at `ai/packaging.py:1511` and therefore needs
the key. There is no parameter that could make it not need the key. A boolean on that
function would be exactly the "caller-supplied assertion" the mandate forbids, so the
restricted path is a separate module with a separate signature and the historical path
is untouched.

### 1.2 Edits to existing production files — the complete inventory

| File | Change | Why it is necessary | Why it is bounded |
| --- | --- | --- | --- |
| `term1_ai_worker/d4r1_educational_worker.py` | **+99 lines, 0 removals** — adds `restricted_admitted_context` | the restricted role needs an entry point; the worker module is where contexts are built | purely additive; `admitted_context` and every existing symbol are byte-identical |
| `term1_ai_worker/windows_stage_security.py` | **+94 lines, 0 removals** — adds `EffectiveDenialResult` and `check_effective_access_denied_with_token` | the accepted `check_effective_access_with_token` asks "read granted, write denied?", which is the **opposite** of the requirement for key material | a new function; the accepted one is untouched, so neither question can be answered by the other's code |
| `tests/backend/c3/test_urc_owner_native_deployment_scripts.py` | one assertion tightened | it asserted `CARDIOASSIST_ALLOW_PREPARED_STAGE` appears nowhere; R4 clears a stale value, which is a different act from setting one | the test still forbids assigning it, and now checks the value is exactly two occurrences — a guard and a removal |

That is the whole production-path inventory. **No file under `ai/`, `backend/`, or
`scripts/` was modified.** No migration. No `openapi.json` change. No change to the
scientific algorithm, result shape, model parameters, research protocol or UI semantics.

### 1.3 New Windows procedure files

`delivery/term1-dashboard/windows/probes/` — eight files, all passed to Python as files
with `-I`, all refusing with a non-zero exit rather than succeeding vacuously. Plus edits
to the four `phase-*.ps1` scripts and `probe_worker_access.py`, itemised against the
mandate's defect letters in §4.

### 1.4 Test coverage

| Suite | Tests | What it covers |
| --- | --- | --- |
| `test_urc_r4_attestation_controls.py` | 36 | the crypto: signature, anchor substitution, replay, byte digests, identity pins |
| `test_urc_r4_deployment_keys_cli.py` | 21 | the CLI: phrase gating, no-overwrite, stage/verify refusal paths, role separation |
| `test_urc_r4_restricted_worker.py` | 13 | the entry point: no key parameter, ordering, end-to-end on an activated DB |
| `test_urc_r4_owner_worker_handoff.py` | 7 | both paths over one artifact, agreeing on identity, governance and prediction |
| `test_urc_r4_windows_scripts.py` | 39 | the script set, defect by defect |
| **total** | **116** | |

---

## 2. Verification, stated precisely

### 2.1 Executed in Arena

| Check | Result |
| --- | --- |
| `tests/backend/c3` | **567 passed, 10 skipped** |
| — of which R3 baseline | 451 |
| — of which new in R4 | 116 |
| continuous workflow harness + port handover | 30 passed |
| `scripts/verify_term1_integrated.py` | **10/10 areas passed** |
| PowerShell parse (tree-sitter grammar) | all four scripts OK |
| `ruff check` on every new and edited file | clean (6 pre-existing findings in `windows_stage_security.py` are unchanged and verified present at R4 entry) |

The 10 skips are pre-existing and platform-gated; none is an R4 test.

**On the count.** 567 − 451 = 116, exactly the number of R4 tests, and no other suite
moved. Thousands of unrelated tests were not re-run to inflate this.

### 2.2 Mutations applied to confirm the assertions are load-bearing

A test that cannot fail is not evidence. Each of these was applied, observed to kill a
test, and reverted:

| Mutation | Killed by |
| --- | --- |
| skip `verify_bytes_against_attestation` | the two tampered-byte controls |
| accept any `producer_key_id` | `test_a_substituted_producer_key_refuses` |
| use `anchor.key_id` instead of the caller's pin | `test_a_wholly_replaced_anchor_is_refused_by_the_callers_pin` |
| remove the Ed25519 verify call | 7 signature controls |
| ignore the identity pin loop | `test_a_substituted_identity_field_is_refused_even_with_the_right_manifest` |
| skip `verify_accepted_bundle_identity` in the custodian | `test_the_custodian_propagates_a_scope_refusal` |
| drop the anchor pin in `restricted_admitted_context` | `test_a_mismatched_anchor_pin_refuses_before_touching_the_artifact` |
| restore the `UNPROVEN` exit-3 outcome | 2 F02(B) controls |
| reintroduce a multi-line `python -c` | 1 F02(E) control |

Two mutations survived on the first attempt. Both survivals were real: a check was
genuinely untested because the fixture already satisfied it. The dual tests above were
written because of that, not to make a number go up. A third apparent survival was my own
patch failing to apply, which is also worth recording: a mutation that does not apply
proves nothing, and must be verified as applied.

### 2.3 One defect the tests found in my own code

The custodian read the activation epoch from the top level of the gate's snapshot.
`ActivationGate.assert_active` returns `{"activation": {...}, "grant": {...}}` and the
epoch lives on the activation row as `revocation_epoch`. On a genuinely active
deployment this produced `attestation_epoch_missing` — a field mistake that would have
presented to the owner as a governance refusal. Fixed, and the condition it came from
(the snapshot shape) is now asserted.

### 2.4 NOT executed in Arena, and therefore unproven

* every native Windows check: the kernel `AccessCheck` probes, real account isolation,
  the DACLs, effective access for each role;
* genuine execution of the original Cleveland artifact;
* native Tesseract OCR;
* dashboard rendering;
* `phase-c-launch.ps1` applying a real role identity via `CreateProcessWithLogonW`.

```
WINDOWS_NATIVE_ACCEPTANCE = OWNER_LOCAL_REQUIRED
GENUINE_ORIGINAL_MODEL_IN_ARENA = NOT_RUN
```

No claim in this record rests on POSIX simulation of a Windows security property.

---

## 3. F01 — the custody design, and its honest limits

### 3.1 The problem, precisely

The HMAC key has exactly three uses in the closure, all in `d4r1_educational_admission.py`:

1. `load_admission` — HMAC over the admission document (`:248`, `:411`);
2. `verify_trusted_local_bundle` — manifest HMAC (`:648`, recomputed at
   `ai/packaging.py:1536-1543`);
3. `verify_accepted_real_artifact_bytes` — called by
   `ResearchCadPredictor.from_verified_real_bytes` (`ai/inference.py:359`), which
   re-runs (2) at load time (`ai/packaging.py:1511-1513`).

So the requirement is inherent to the **existing genuine byte loader**, not to the
admission document alone. The `strict_private` Allow set is
`{caller SID, S-1-5-18, S-1-5-32-544}` and the caller's identity is the worker's own, so
a worker running as itself can never pass. That is the confirmation that an asymmetric
path is the only route, and it is why no ACL was relaxed.

### 3.2 What was built

```
HMAC key  --(owner process only)-->  authenticates artifact
                                         |
                                         v
Ed25519 private key (owner process only) --> signs the attestation
                                         |
                                         v
Ed25519 PUBLIC key in a separate protected trust anchor (worker may read)
                                         |
                                         v
worker: verify signature -> verify revision/tree/deployment -> verify byte digests
        -> deserialize exactly those buffers via io.BytesIO
```

The document set is exact (19 keys) and its scheme
(`ed25519-deployment-attestation-v1`) is deliberately distinct from the producer scheme
(`hmac-sha256-local-producer-v1`) so the two authorities are never confusable in a
document or a log.

### 3.3 What the worker's path preserves

Byte digests recomputed over captured buffers; manifest ↔ digest agreement; signed
sibling agreement; quarantine refused before any read; acceptance marker required;
trusted-root containment and reparse walks; `strict_private` on the bundle and every
file; D-047 identity pins; governance literals; revision, tree and deployment bound to
the live gate; the same `ActivationGate.assert_active`; deserializer input equal to the
captured bytes.

### 3.4 What it does not preserve, and does not claim to

* **The manifest HMAC is not recomputed in the worker.** It cannot be. The worker
  requires the attestation to name the pinned producer key id, so an attestation issued
  after verifying under a different key is refused — but the HMAC check itself happens on
  the owner's side, and that is a different shape of evidence.
* **A signature is not custody.** Ed25519 proves a key holder made a statement. It does
  not prove owner custody, filesystem protection, or producer compatibility.
* **The anchor is a file.** An attacker who can rewrite the anchor, the attestation and
  every artifact byte consistently, holding no key, is outside what this path detects.
  That is why the worker needs read-only staging and the anchor must live where it cannot
  write. It is a filesystem control, not a cryptographic one.
* **The worker is an existing trusted completion writer** to the shared database. The
  database is not protected against arbitrary behaviour by that writer. Acknowledging
  this is part of the design.

### 3.5 Constraints honoured

| Constraint | How |
| --- | --- |
| original HMAC key stays in owner custody | the restricted context has no `signing_key` parameter; a code-only scan asserts the module's executable body never mentions it |
| do not weaken `strict_private` | the bundle and root are still checked with the same helper and the same flags; only the *key file* is out of the worker's reach |
| do not run the worker as owner/Administrator/SYSTEM | the launch path requires a distinct account and the scripts refuse an owner-owned process |
| no automatic key creation | generation is reachable only from `cmd_key_init`, behind the exact phrase, and refuses to overwrite |
| no custom cryptography | Ed25519 from `cryptography` 50.0.2, already pinned in `backend/requirements-ocr-worker.txt:22` |
| public key needs an independent anchor | separate file, and the *caller* pins the key id from its own record; passing `anchor.key_id` back to the anchor is asserted against |
| no caller-supplied identity/hash/bool/assertion | the entry point's signature is asserted to contain none of them; the falsifying controls reach the mechanism through an internal helper whose parameters are *requirements*, not defaults |
| no indirect key dependency | `attest` runs in the owner's process; the worker's process never imports the key reader, asserted structurally and behaviourally |

---

## 4. F02 — the six defects, and what closed each

| | Defect | Closure | Where |
| --- | --- | --- | --- |
| **A** | `phase-c-launch.ps1` started backend and OCR with plain `Start-Process`, i.e. as the owner, then asserted ownership afterwards | the launch documents why a post-hoc assertion is not isolation; the owner-identity refusal is kept; a separate restricted launcher and `-RestrictedWorker` path exist | §7 of the package README, `phase-c-launch.ps1` |
| **B** | exit 3 proceeded as `UNPROVEN`; `--key-dir` was the bundle parent, not a key-custody probe | exit 3 is a **blocker** that stops the phase; the probe asserts the worker is **denied** read on the key directory *and* the key file, and still requires read on the artifact | `phase-a-prepare.ps1`, `probe_worker_access.py`, `windows_stage_security.py` |
| **C** | no per-role layout verification; no proof the worker cannot reach the key; SQLite sidecars unconsidered | `probes/verify_role_layout.py` checks every role against every object from that role's own SIDs, including the key, the database directory (sidecars governed by the directory), code, runtime roots and documents; acknowledges the trusted completion writer; `/inheritance:r` on the new root only; historical deployments guarded; distinctness covers all four roles | `probes/verify_role_layout.py`, `probes/windows_account.py`, `phase-a-prepare.ps1` A6c |
| **D** | worker branch missing `CAI_BUNDLE_DIR`, `CAI_TOKEN_PATH`, handoff inputs; backend did not receive the worker URL/token before startup | both launchers' full environment is set; the backend gets the URL and token **before** `Start-Process`; stale variables cleared; the runtime probe requires `cryptography` in the **worker** closure and forbids the ML stack where it must be absent; OCR contract (`--config`, `--port`) asserted | `phase-a-prepare.ps1` A3/A6b, `phase-c-launch.ps1`, `probes/check_runtime.py` |
| **E** | multi-line `python -c` under PowerShell 5.1; `icacls` SID/inheritance unchecked; splatting | every `python -c` replaced by a file under `probes/` run with `-I`; grants asserted to carry inheritance flags; no drive-wide change; no bare `-m` for a module without `__main__` | all four phases, `probes/*` |
| **F** | Phase B accepted a merely *present* Phase A report | Phase B validates phase, blockers, layout verdict, database hash, ops root, age, and the owner-approved revision pair; Phase D reads counts from the real schema columns and keeps browser-only observations VISUAL | `phase-b-authorize.ps1`, `phase-d-accept.ps1`, `probes/read_durable_counts.py` |

**A note on (A), stated plainly.** The documents, the probes and the launchers are
corrected and tested as constructs. What is **not** done in Arena is the actual
`CreateProcessWithLogonW` launch under a real role identity, because there is no Windows
here. That remains `OWNER_LOCAL_REQUIRED`, and this record does not claim otherwise.

---

## 5. The first command, with expected outcomes

Run in a standard, non-elevated PowerShell, in the **R4** checkout. Every argument below
is real; replace only the two SHAs and the account name if your machine differs.

```powershell
cd E:\CardioAssist-URC-R4
.\delivery\term1-dashboard\windows\phase-a-prepare.ps1 `
    -RepoRoot            "E:\CardioAssist-URC-R4" `
    -WorkRoot            "E:\CAI-URC-Final-01" `
    -PreparedDatabase    "E:\CAI-URC-Final-01\urc.sqlite3" `
    -ApprovedCommit      "<the R4 commit SHA from §2>" `
    -ApprovedTree        "<the R4 tree SHA from §2>" `
    -BackendPython       "E:\CardioAssist-Term1-Shell\.venv\Scripts\python.exe" `
    -OcrPython           "E:\CardioAssist-Term1-Prototype\.venv\Scripts\python.exe" `
    -WorkerPython        "E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe" `
    -BundleRoot          "E:\CardioAssist_AI_GitHub_Starter\data\experiments\cai_real_cleveland_d047_20261027T070610Z_deffa577" `
    -Tesseract           "C:\Program Files\Tesseract-OCR\tesseract.exe" `
    -BackendAccount      ".\cai-backend" `
    -OcrAccount          ".\cai-ocr" `
    -WorkerAccount       ".\cai-a1-stage-worker" `
    -DashboardAccount    ".\cai-dashboard" `
    -HmacKeyDir          "$env:LOCALAPPDATA\CardioAssistAI" `
    -HmacKeyFile         "$env:LOCALAPPDATA\CardioAssistAI\local_bundle_hmac_v1.key" `
    -PreparedStageApplied
```

**Prompts, in order.** The worker account password (kernel probe, never echoed, never
stored); then once per role account for the layout verification (four prompts).

**Exit 0 requires all of these to be on screen:**

```
WORKTREE                           CLEAN
DATABASE_SHA256_PRE                355893F6...988C9C
ACTIVATION_STATE                   DISABLED
WORKER_PINS                        {"cryptography": "...", "joblib": "...", "numpy": "1.26.4", ...}
ACCOUNT_WORKER                     .\cai-a1-stage-worker (S-1-5-...)
ACCOUNT_DASHBOARD                  .\cai-dashboard (S-1-5-...)
HMAC_KEY_DIR                       C:\Users\<you>\AppData\Local\CardioAssistAI
OWNER_TO_WORKER_AUTHORITY_HANDOFF  READ_ONLY_VERIFICATION_PROVEN
ORIGINAL_HMAC_KEY_ACCESS           DENIED_FOR_WORKER
ROLE_LAYOUT                        PASS (role-layout.json)
RUNTIME_WORKER                     ... (closure complete)
RESTRICTED_WORKER_LAUNCHER         C:\...\CAI-URC-Final-01-Ops\launchers\run_worker_restricted.py
DATABASE_UNCHANGED                 true
PHASE_A=OK
```

**Two outcomes that stop you, and both are correct:**

* `RUNTIME_MISSING=cryptography` for the worker — the restricted path verifies Ed25519 in
  the worker's **own** process. Install `cryptography` into that runtime. Do **not**
  point the worker at the backend venv: that would give the worker the backend's
  dependency set, which the runtime probe explicitly forbids for other roles and would
  invert.
* `role_layout_failed` with `LAYOUT_FAILURE=<role>_denied_hmac_key_*:...` — the key is
  reachable from a restricted account. Fix the key's ACL, not the check.

Then follow §5b of the package README for the six R4 steps (key init, anchor, attest,
stage, verify, launch).

---

## 6. What the owner still has to establish

Ordered, and each one blocks the next.

1. That `phase-a-prepare.ps1` exits 0 on the real machine, with the facts in §5.
2. That the kernel probe genuinely returns `DENIED` for the key and read-only for the
   artifact, under the real `cai-a1-stage-worker` token.
3. That the per-role layout passes with the real accounts.
4. That `attest` succeeds against the real Cleveland artifact with the real key — this is
   the first point at which the genuine artifact is admitted by the new path, and it runs
   entirely in the owner's process.
5. That `verify` and then the restricted launch work under the real worker account.
6. That a genuine execution on synthetic educational inputs produces a durable result.
7. OCR authorization, then genuine raster OCR.
8. Patient Display A, then separately-granted B.
9. Dashboard and doctor workflow.
10. Durable result, restart and cleanup.

Until 1–6 are recorded on the owner's machine, the acceptance state is:

```
SECURE_CUSTODY_CLOSURE  = OWNER_LOCAL_REQUIRED
NATIVE_LAUNCH_CLOSURE   = OWNER_LOCAL_REQUIRED
```

No script in this package approves activation, admission, OCR scope or Patient B, and no
script creates the deployment signing key. Those four grants and that one key remain the
owner's own decisions, each behind a phrase typed by hand.

---

## 7. Boundaries preserved

Cleveland D-047 artifact bytes and scientific behaviour; research governance and the
clinical-use refusal; the original HMAC key and authenticated bytes; exact-byte
deserialization; activation and publication authority; OCR intake/dispatch/completion
gates; durable execution evidence; IBEE explanations and patient display contracts;
C1/C2/C3 workflows; one-shot worker lifecycle; dashboard functionality; frozen historical
OpenAPI and evidence; Arena 1 and Arena 3 branches.

The owner database was never opened for writing, migrated, stamped, recreated or
activated. No historical deployment, artifact or key ACL was changed. No drive-wide ACL
change was made. No phrase appears in any script. No token appears on a command line or
in a report.
