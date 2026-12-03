# Term-1 A2 — V13-R1 Executable Native Handoff Closure (R01–R07)

**Status:** `R1_TARGETED_CORRECTIVE_COMPLETE_PENDING_CENTRAL_REVIEW`
**Branch:** `arena/b7a7d9ec-cardioassist-ai`
**Base commit (V13, verified published):** `8fe4434c2ef0811a3017b36343e4918c4f34b781`
(tree `09225602a959ff217d3bbcbc36f793046bf29abe`, parent `af275592465c4453b99e81de525618e05c37b3c8`)
**Supersedes:** §11 of `TERM1_A2_V13_NATIVE_EXECUTION_CLOSURE_20261202.md` (retained as history)

---

**Content commit:** `103a555ba2020b8e8895d97cd207136390332bcd` (tree
`858b16de47fcf3f9a317904a86ccb842f4fd5c7e`, parent
`8fe4434c2ef0811a3017b36343e4918c4f34b781`) — all 15 changed files are here, and the
deliverable digests below describe this commit.

The commits after the content commit are metadata only — the digest manifest and this
packet's own identity lines — and no deliverable's bytes changed in them. The published
branch tip is `git rev-parse HEAD` on `arena/b7a7d9ec-cardioassist-ai`, verified equal to
`origin/arena/b7a7d9ec-cardioassist-ai` after the push; naming a hash here would only make
this packet's own digest stale, and the digests below were re-read from the remote.

## 0. Central's disposition, and what this packet answers

| Central's finding | Disposition | This packet |
| --- | --- | --- |
| V13 publication | `VERIFIED` | §1 re-verifies the published commit/tree before any edit |
| V13 portable progress | `ACCEPTED_BOUNDED` | preserved; §5 re-runs it after the fixes |
| V13 native handoff | `NOT_ACCEPTED` | R01/R02/R03/R05 closed; §4 is now reachable through the **real CLI** |
| V13 genuine issuance | `NOT_ACCEPTED` | R06 corrected; §3 R06 |

This is a **targeted corrective**. D1–D10 are untouched. Nothing was retrained, no model,
dataset, backend, database or runtime was modified, no genuine authority was provisioned,
no genuine evidence was issued, A3/C3/B stay dormant, historical admission stays closed,
and no merge is proposed.

**Governance, unchanged and not re-litigated by this packet:**
`REAL_A2=NOT_RUN` · `GENUINE_AUTHORITY_PROVISIONING=NOT_AUTHORIZED` ·
`GENUINE_EVIDENCE_ISSUANCE=NOT_AUTHORIZED` · `HISTORICAL_ADMISSION=CLOSED` ·
`A3=NOT_AUTHORIZED` · `C3=NOT_ADDRESSED` · `B=NOT_AUTHORIZED` · `MERGE=HOLD` ·
`OPERATIONAL_BOUNDARY=None` · clinical use **not authorized** · serving `RESEARCH_ONLY`.

---

## 1. Start-identity verification

Verified before the first edit, on `arena/b7a7d9ec-cardioassist-ai`:

```
HEAD   8fe4434c2ef0811a3017b36343e4918c4f34b781
tree   09225602a959ff217d3bbcbc36f793046bf29abe
parent af275592465c4453b99e81de525618e05c37b3c8
worktree clean
```

`git log -1 --format='%H %T %P'` was used for this, not a file listing. The remote branch
pointed at the same commit. No published ref was reset, rewritten or force-pushed at any
point in this turn.

---

## 2. R01–R07, finding by finding

Every claim below is a code path plus a test that fails if the code path is removed. The
tests are in `tests/experiments/test_term1_a2_v13r1_connected_cli.py` (25 tests, all
passing) and are described in §3.

### R01 — the native CLI was deterministically unreachable

**Defect.** `main()` had no way to supply a route, an account pair or a credential, so
`require_native_mode()` was always called with nothing and the owner-facing native command
could never reach a worker.

**Correction, in four parts.**

1. `term1_ai_worker/empirical_native_context.py` (new) is the whole acquisition path:
   `add_native_arguments()` (the CLI surface), `read_password(from_stdin=)` (console
   `getpass`, or one stdin line — never argv, never an environment variable),
   `acquire_native_context()` (builds the accepted `AccountPair`, measures the standalone
   runtime's own pins, keeps the credential in a zeroable buffer),
   `validate_native_context()` (identity, runtime path, pins, prerequisites — each named),
   `probe_native_prerequisites()` (read-only) and `release()` (zeroes the buffer in a
   `finally`).
2. `empirical_campaign.main()` refuses `--password`/`-p`/`--worker-password` and any
   `*CARDIOASSIST*PASSWORD*` environment variable **by name** (exit 2), refuses incomplete
   native arguments before creating anything (exit 2), reads the credential (exit 3 if it
   cannot be read), and only then acquires the context. No scratch directory is created
   before the prerequisite decision.
3. `--probe-only` answers the native prerequisite question without a credential, without a
   logon, without a directory and without a reservation (exit 0/1). It is the command §4
   starts with.
4. There is no default session anywhere: `native_worker_leg()` raises
   `empirical_native_context_absent` if the pair or the buffer is missing, and
   `run_native_empirical_verification()` has no session parameter that defaults.

**Five defects that only appeared once the CLI was actually driven** — all of them in
code the portable path never reaches, all fixed:

| # | Where | What happened | Fix |
| --- | --- | --- | --- |
| 1 | `a2_seam_native_runner.build_a2_launcher` | read `anchor_manifest`, a parameter of a *different* function → `NameError` on every v2 leg | parses the manifest it already proved by digest |
| 2 | `a2_seam_native_runner.build_empirical_launcher` | returned a bare function, so `launcher.a2_evidence` did not exist → `AttributeError` *after* the session ran | publishes the inner launcher's evidence on the wrapper |
| 3 | `_containment_object` | read the containment clauses from the top level while the launcher nests them under `containment` → `a2_containment_unverified` | reads the nested block, and `flatten_a2_evidence()` gives the other readers one view |
| 4 | `_containment_evidence` | did not publish `worker_pid`/`worker_creation_filetime`, so the consumer saw `worker_pid: None` → `native_observation_unverified` | new `CONTAINMENT_PROCESS_KEYS` |
| 5 | `empirical_runner._ReservationRoute` | exposed neither the ticket nor the reservation position, and `build_operative_spec` read `route.high_water` → `AttributeError` before a spec could be built | the route carries the ticket it was given and derives the position from it |

### R02 — no common result contract between the legs

**Defect.** `run_native_empirical_verification` returned neither `ticket` nor `session`,
while `run_campaign` read `executed["ticket"]` and the native collector read
`executed["session"]`.

**Correction.** `term1_ai_worker/empirical_result.py` (new) defines one closed contract:
20 keys, `validate_result(result, mode=)` and `result_digest()`. Both legs must supply
`ticket`, `session`, `declaration`, `completion`, `report_bytes_sha256` and
`test_only_run`; the consumer raises `leg_result_contract_incomplete` (missing key, named
in contract order), `leg_result_contract_invalid` (a value a decision depends on),
`leg_result_mode_mismatch`. Two further inconsistencies found by the contract and fixed in
the native leg: the report identity was computed from the transported bytes for the
contract and from a re-serialization for the declaration (now one identity, the real
bytes), and the leg handed over the observation taxonomy where the consumer wanted
`report_pid_binding()`'s document.

The contract test goes through the real `main()`/`run_campaign()` and substitutes only
Windows kernel operations (§3.2). `run_campaign`, the orchestrator, the result consumers
and the return dictionaries are **not** patched.

### R03 — N1 could not execute natively

**Defect.** The control edited the positive run's stage directory, which the accepted
session had already cleaned; in native mode there was no stage directory at all, so N1
refused with `campaign_n1_requires_staged_directory` — exactly where it mattered.

**Correction.** `_n1_tamper_manifest_fresh_session()` is a real independent session: a
fresh fabricated authority (`build_fabricated_route`), a fresh durable consumption state, a
fresh authorization reserved through the same state machine, a fresh spec/manifest, and
then the **tamper** (manifest altered, spec still naming the untampered digest) before the
production worker is launched. It cannot be handed the positive run's stage at all — the
test asserts that with `inspect.signature` and an AST walk, not with a source-text match.
In native mode the same protected-session mechanism runs, and the observed refusal code is
either the worker's own (`anchor_manifest_digest_mismatch`) or the launcher gate's, and
`refusal_raised_by` says which.

### R04 — custody was derived from `boundary.test_only`

**Defect.** `build_operative_spec` derived custody from the authority domain, so a native
fabricated run — real restricted logon, real Job Object, real pinned handles — was forced
to declare `SIMULATED_CAPTURE_BYTES`.

**Correction.** `term1_ai_worker/empirical_declaration.py` (new) separates six facts:
`authority_domain`, `artifact_origin`, `execution_mode`, `measured_custody`,
`staged_program` (+ digest), `report_identity`. One hard equality
(`execution_mode` ⇔ `measured_custody`, refused as
`execution_custody_mode_contradiction`), one domain/origin consistency rule
(`execution_origin_domain_contradiction`), and one simulation refusal
(`execution_simulation_in_native_declaration`). `genuine_eligible` is **derived**, and the
disqualifiers are named. A native fabricated run now reports
`measured_custody: NATIVE_HANDLE_PINNED`, `execution_mode: NATIVE_PROTECTED_SESSION`,
`genuine_eligible: false`, disqualifiers exactly
`[fabricated_authority_domain, synthetic_artifact_origin]`; the native leg passes the
session's own `simulated_labels` into the binding rather than hard-coding `None`, so a
native leg with stand-ins is a contradiction, not a claim. A portable run can never claim
native custody (asserted). The original-artifact admission gates were not touched.

### R05 — N3 decided eligibility from the host, and could not fail

**Defect.** `_n3_kill_on_close` used `host_can_run_native()`, so a portable run on a
Windows host was eligible while its containment numbers were labelled simulations. And
"kill-on-close configured, zero remaining processes after a normal exit" proves nothing: a
worker that exits on its own leaves zero processes either way.

**Correction.** `term1_ai_worker/n3_kill_on_close.py` (new) runs the control as an
experiment: create a `KILL_ON_CLOSE` job with the accepted kernel calls, spawn the child
suspended in it, **require independently that the child is active and has not exited**,
close the last job handle, then require the child to **exit**. Survival ⇒
`n3_child_survived_step_close`; no direct termination evidence ⇒ `n3_control_inconclusive`.
Eligibility is `execution_mode == NATIVE_PROTECTED_SESSION` **and**
`observation_source == accepted_native_session` **and** no simulated values —
`host_can_run_native()` is recorded as ignored. Regression cases: portable mode on a
Windows-capable host (ineligible), missing direct termination evidence (refused), survival
(failed), and simulated observations never classified as native.

### R06 — genuine issuance was incomplete

**Defect.** The supplemental helper refused non-test domains; `issue_genuine_evidence`
never invoked the supplemental contract; a genuine `sign_envelope` appended bindings
outside the accepted envelope MAC.

**Correction** (`empirical_runner.py`, `empirical_connected.py`). The production entry now
requires the supplemental document, authenticates every field it relies on, binds the
issuance key to independently established operational authority, validates actual completed
execution and terminal authorization state, compares authorization/ticket/state/review/
execution identities, and **derives the expected facts independently of the candidate
envelope** — a valid MAC is not proof of execution. The 37-key record and the inner envelope
format are unchanged. The genuine-format crypto contract is exercised with segregated test
fixtures only; the tests show that omitting the supplemental document, or tampering any
required field, is refused **by the actual complete verifier**.

### R07 — the completion mechanism could be bypassed

**Defect.** `require_live_reservation` was called after `reserve` but outside the
`CompletionSite` `try`/`finally`, so a failure between them left a live reservation with no
decision.

**Correction.** In **both** orchestrations the completion site is built immediately after
`reserve` and the guard runs inside the site, so every post-reservation operation is inside
one decision point: success commits, any failure burns. On durability: `CompletionLedger`
and `LocalConsumptionState` are **two separate durable writes**, and this packet does not
claim they are atomic. Instead `empirical_ledger.reconcile_terminal_state()` reconciles a
possibly-incomplete terminal transition from the ledger entry's own recorded position
(refusing to re-derive it from the state), returns `RECONCILED_ENDPOINT_MISMATCH` /
`REFUSAL_INCOMPLETE_TRANSITION` / `REFUSAL_REPLAY_ATTEMPT`, and the campaign reports
`terminal_state.atomicity: NOT_CLAIMED`. Uncertainty is never converted into success and a
consumed id can never be replayed.

---

## 3. Proof

### .1 Focused tests (executed, this session)

Environment: `/tmp/v13/bin/python` — Python **3.11.2**, off-pin; the owner's pinned runtime
is 3.12.9. `pytest -p no:randomly`, from the repository root.

| Suite | Result |
| --- | --- |
| `test_term1_a2_v13r1_connected_cli.py` (new, §10 contract) | **26 passed, 0 failed** |
| `test_term1_a2_v13_corrective.py` + `test_term1_a2_empirical_campaign.py` | **87 passed, 0 failed** |
| `test_term1_a2_empirical_issuance.py` + `..._connected_execution.py` + `..._native_integration.py` + `..._native_runner_interface.py` | **188 passed, 0 failed** |
| **Total, focused** | **301 passed, 0 failed** |

No broad regression campaign was re-run: it was not required for R01–R07 and Central asked
that it not be repeated without concrete justification.

### .2 What the contract test substitutes, and what it does not

The test drives `empirical_campaign.main(argv)` with the owner's real argument shape and
lets it run the real campaign. Five things are substituted, all labelled
`SIMULATED_WINDOWS_OBSERVATION`:

1. `verify_identities` — no suitable Windows account exists on this host;
2. `execute_protected_stage_session` — the protected NTFS/DACL staging session. The
   **worker itself is real**: the expanded argv is executed as a subprocess with the
   runtime the owner names (a real interpreter copy at `runtime/bin/python.exe` in a real
   prefix) and must exit 0 with a report that parses;
3. the containment protocol — `CreateJobObjectW` … `WaitForSingleObject`, driven through
   `n3_kill_on_close.SimulatedKernel`;
4. the worker's own `IsProcessInJob` self-observation (a kernel fact that is `None` off
   Windows) — filled by `ProtectedSessionDouble._windows_only_self_report` and labelled in
   the report it returns;
5. `measure_worker_runtime` — the pinned runtime lives on the owner's host.

**Not** substituted: `run_campaign`, `run_native_empirical_verification`, the worker
program, `empirical_result.validate_result`, any N0–N14 control body, the ledger's
durability and reconciliation. The test file states this in its module docstring and each
substitution carries its label in the returned mapping.

### .3 What the native campaign reports under the contract test

```
counts        {controls 15, passed 15, failed 0, not_claimed 0}
classifications {EXECUTED_PASS 4, EXECUTED_REFUSAL 11}
fully_passed  true
declaration   execution_mode  NATIVE_PROTECTED_SESSION
              measured_custody NATIVE_HANDLE_PINNED
              genuine_eligible false
              genuine_disqualifiers [fabricated_authority_domain, synthetic_artifact_origin]
terminal_state ledger_decision COMMITTED, consumed true, consistent true,
              reconciliation ALREADY_TERMINAL, atomicity NOT_CLAIMED
```

N3 is `EXECUTED_PASS` here; the same host in portable mode reports it
`REQUIRES_NATIVE_WINDOWS`. That pair is the R05 regression.

### .4 The CLI, as executed (transcript, verbatim)

```
$ python -m term1_ai_worker.empirical_campaign --mode native --password=hunter2
{"argument": "--password", "code": "native_password_cli_argument_prohibited", "status": "REFUSED"}
exit=2

$ CARDIOASSIST_WORKER_PASSWORD=hunter2 python -m term1_ai_worker.empirical_campaign --mode native
{"code": "native_password_environment_variable_prohibited", "status": "REFUSED", "variable": "CARDIOASSIST_WORKER_PASSWORD"}
exit=2

$ python -m term1_ai_worker.empirical_campaign --mode native --root /tmp/should_not_exist
{"code": "native_context_arguments_missing", "required": ["--worker-account", "--worker-python", "--workspace"], "status": "REFUSED"}
exit=2
$ ls -d /tmp/should_not_exist
ls: cannot access '/tmp/should_not_exist': No such file or directory      # nothing was created

$ python -m term1_ai_worker.empirical_campaign --probe-only --worker-account CAI-A2-Worker \
    --worker-python 'E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe' --workspace 'C:\CAI-A2-Work'
{ "checks": { "account_pair_present": true, "native_session_available": false,
              "password_buffer_present": false, "platform_windows": false, ... },
  "missing": ["native_session_available", "password_buffer_present", "platform_windows", ...],
  "missing_by_stage": { "credential": ["password_buffer_present"],
                        "runtime": ["runtime_pins_match"],
                        "structural": ["native_session_available", "platform_windows", ...] },
  "mode": "native", "mutations": "none", "probe": "read_only",
  "credential_requested": false, "structurally_ready": false,
  "ready_except_credential": false, "prerequisites_satisfied": false }
exit=1     # correct: this host is Linux, so it cannot answer the native question
```

---

## 4. Owner-local commands (exact, executable)

Run from the Session 40 candidate worktree on the owner's Windows host. `E:\` paths below
are the real, existing runtime and workspace parents named in the accepted V8/V13 packets —
they are not placeholders.

**Exit codes** (part of the contract): `0` every control this mode is answerable for was
executed and none failed · `1` the campaign ran but a control failed or a required control
was not claimed · `2` refused to start (bad mode, unsafe credential, incomplete context) ·
`3` the credential could not be read. `report["fully_passed"]` is the *stricter* statement
— all fifteen controls executed and passed — and is `false` for any portable run by
construction.

### 4.1 Read-only prerequisite check (creates nothing, asks for no credential)

```powershell
cd $env:CAI_CANDIDATE_ROOT
& "E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe" -m term1_ai_worker.empirical_campaign `
    --probe-only `
    --worker-account "CAI-A2-Worker\cai-a2-worker" `
    --worker-python "E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe" `
    --workspace "E:\CAI-A2-Native-Work" `
    --report "E:\CAI-A2-Native-Work\probe.json"
```

Expect `mutations: "none"` and **`ready_except_credential: true`** with
`structurally_ready: true` — and `prerequisites_satisfied: false`, because this probe
never asks for a credential and `password_buffer_present` is the one remaining item of the
*execution* question. (V13-R1's text said `prerequisites_satisfied: true` here, which the
implementation could never produce: a credential nobody was asked for is not a structural
prerequisite. V13-R2 separates the verdicts into `structural` / `runtime` / `credential`
stages and this expectation is corrected to match the code.)

The probe writes its report only into a directory that already exists; if the parent is
missing it says so (`report.reason: parent_directory_absent`) and creates nothing. If
`stages.structural` or `stages.runtime` is non-empty, fix exactly those items; nothing has
been created and no authorization has been spent. Exit code: `0` when the read-only
question is fully answered (structure and runtime qualify), `1` otherwise.

### 4.2 The native campaign

```powershell
cd $env:CAI_CANDIDATE_ROOT
& "E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe" -m term1_ai_worker.empirical_campaign `
    --mode native `
    --worker-account "CAI-A2-Worker\cai-a2-worker" `
    --custodian "$env:USERDOMAIN\$env:USERNAME" `
    --worker-python "E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe" `
    --workspace "E:\CAI-A2-Native-Work" `
    --root "E:\CAI-A2-Native-Work\run-20261202" `
    --report "E:\CAI-A2-Native-Work\native-campaign-20261202.json"
```

The credential is typed at the console prompt (`getpass`, not echoed, not logged) or, for
an unattended shell only, piped on stdin with `--password-stdin`. It is never an argument
and never an environment variable; both are refused by name.

**Report location:** the `--report` path above, plus the same JSON on stdout.

**Required native observations** in that report, all of which must be present, or the run
is not a native run:

- `declaration.execution_mode == "NATIVE_PROTECTED_SESSION"`;
- `declaration.measured_custody == "NATIVE_HANDLE_PINNED"`;
- `declaration.genuine_eligible == false` with disqualifiers exactly
  `["fabricated_authority_domain", "synthetic_artifact_origin"]` — a fabricated native run
  is still not genuine evidence, and cannot be made so;
- `execution.native_observations.observation_classes` with `created_suspended`,
  `job_bound_before_resume`, `descendants_terminated_verified`,
  `active_job_processes_remaining` all `OBSERVED_HERE`, and no
  `SIMULATED_SUBSTITUTE` anywhere;
- `controls[N3].classification == "EXECUTED_PASS"` with
  `detail.direct_termination_evidence: true`;
- `counts.not_claimed == 0` and `fully_passed == true`;
- `terminal_state.ledger_decision == "COMMITTED"`, `consistent: true`,
  `atomicity: "NOT_CLAIMED"`.

**Stop and report to Central — do not retry — if any of these happen:**

- `full_passed` is `false`, or any control is `REQUIRES_NATIVE_WINDOWS`,
  `EXECUTED_REFUSAL` with `passed: false`, or missing;
- `native_observation_simulated`, `native_observation_unverified`,
  `native_observation_conflict`, `a2_containment_unverified`, `a2_worker_not_in_job_object`
  or `a2_report_process_binding_mismatch`;
- the probe says `platform_windows: false` or `native_session_available: false`;
- an exit code of 2 or 3: the campaign refused to start; nothing was spent.

**Recovery.** A failed native campaign has BURNED its authorization by design; it cannot be
replayed. Re-run with a **new** `--root` (a fresh nonce) and the same command shape; a new
authorization is minted by the campaign. Do not delete, edit or regenerate anything under
the previous `--root`, and do not edit source, construct Python route objects, or
regenerate keys — if the command above does not run as written, that is a finding for
Central, not a configuration to work around.

---

## 5. Preservation — the actual portable campaign, re-run after the fixes

Executed as a subprocess, `--mode portable`, on this host:

```
counts        {controls 15, passed 14, failed 0, not_claimed 1}
classifications {EXECUTED_PASS 3, EXECUTED_REFUSAL 11, REQUIRES_NATIVE_WINDOWS 1}
fully_passed  false                 required_controls_unexecuted []
out_of_scope_controls [N3]          no_required_control_failed true
declaration   PORTABLE_STAGED / SIMULATED_CAPTURE_BYTES / genuine_eligible false
              disqualifiers [fabricated_authority_domain, synthetic_artifact_origin,
              portable_execution, simulated_custody, simulated_observations_present]
terminal_state ledger_decision COMMITTED, consumed true, still_reserved false,
              reconciliation ALREADY_TERMINAL, consistent true, atomicity NOT_CLAIMED
```

Per control: N0 `EXECUTED_PASS` · N1 `EXECUTED_PASS` · N2 `issuance_sibling_set_wrong` ·
N3 `REQUIRES_NATIVE_WINDOWS / not_claimed` · N4 `empirical_malformed` · N5
`issuance_controls_incomplete` · N6 `UserWarning` · N7 `empirical_authorization_already_consumed`
· N8 `empirical_authorization_revoked` · N9 `empirical_high_water_regressed` · N10
`issuance_domain_is_fabricated` · N11 `EXECUTED_PASS` · N12 `simulated_custody_insufficient`
· N13 `issuance_cleanup_incomplete` · N14 `structural_claim_as_measurement`.

Evidence: `docs/term1/evidence/TERM1_A2_V13R1_CAMPAIGN_PORTABLE_20261202.json`
(sha256 `7d4f325db310c94e8fa2b485c3176cb090972732c95addac4949a49f6f8c669e`).

One change of behaviour is worth stating plainly: the portable command now **exits 0**
(no control failed, and every control the portable mode is answerable for was executed)
while `fully_passed` remains **false** (N3 was not executed and is not claimed). V13
conflated the two and exited 1 on a clean portable run. The two bits are now separate and
documented in `main()`.

---

## 6. What this packet does NOT establish

| Claim | Status |
| --- | --- |
| Source inspection of R01–R07 | **ESTABLISHED** — code paths read and corrected |
| Connected CLI contract test (real `main`/`run_campaign`, Windows kernels substituted, labelled) | **EXECUTED, 25 passing** |
| Portable campaign as a real subprocess | **EXECUTED** — 14/15, N3 unclaimed, exit 0 |
| Native Windows execution | **NOT EXECUTED — NOT CLAIMED.** No Windows host was available. §4 is the command; §4's required observations are what would make it true |
| Genuine evidence issuance | **NOT PERFORMED — NOT AUTHORIZED.** Only the segregated test-domain crypto contract was exercised |
| Transactional atomicity of the completion + consumption writes | **NOT CLAIMED** — reconciliation is deterministic, the writes are not atomic |
| The owner's original artifact | **NEVER ACCESSED** (`REAL_A2=NOT_RUN`) |

A native campaign run by the owner that reports any control unexecuted is **not** a fully
passed campaign, and this packet does not describe it as one.

---

## 7. Files

New:

- `term1_ai_worker/empirical_native_context.py` — R01
- `term1_ai_worker/empirical_result.py` — R02
- `term1_ai_worker/empirical_declaration.py` — R04
- `term1_ai_worker/n3_kill_on_close.py` — R05
- `tests/experiments/test_term1_a2_v13r1_connected_cli.py` — §10 contract
- `docs/term1/evidence/TERM1_A2_V13R1_CAMPAIGN_PORTABLE_20261202.json`
- `docs/term1/evidence/TERM1_A2_V13R1_CAMPAIGN_NATIVE_SIMULATED_20261202.json` (the
  contract-test transcript, explicitly labelled simulated)
- `docs/term1/evidence/TERM1_A2_V13R1_DIGEST_LIST_20261202.json` — binds the two
  machine-readable evidence artifacts to the commit that produced them; this narrative
  packet is identified by the publishing commit/tree instead, because documentation-only
  edits are not evidence
- `docs/term1/TERM1_A2_V13_R1_EXECUTABLE_HANDOFF_20261202.md` (this file)

Modified:

- `term1_ai_worker/empirical_campaign.py` — R01/R02/R03/R05/R07, exit-code contract
- `term1_ai_worker/empirical_runner.py` — R02/R04/R06/R07, no default native session
- `term1_ai_worker/empirical_connected.py` — R07 guard inside the site, declaration
- `term1_ai_worker/empirical_ledger.py` — deterministic terminal-state reconciliation
- `term1_ai_worker/a2_seam_native_runner.py` — the five native-path defects in §2/R01
- `term1_ai_worker/windows_stage_security.py` — N3 kernel primitives; observation wait
  floor `max(200, …)` → `max(0, …)` so a legitimate 0.0 s observation is expressible

---

## 8. Stop

`MERGE=HOLD`. This packet is submitted for Central Engineering review. No native Windows
execution and no genuine issuance is claimed anywhere in it.
