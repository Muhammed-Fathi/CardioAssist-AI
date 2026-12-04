# TERM1 A2 — V13-R4: bounded native Windows execution correction

**Status:** BOUNDED CORRECTION — owner execution still required
**Branch:** `arena/b7a7d9ec-cardioassist-ai`
**Base:** V13-R3 `b373cc0a551374595ed4120784b1b78ff2e85292` (tree `6406c61860fb549397594ed8b8bc5f0cdd61f188`)
**Date:** 2026-12-02

```
ACTUAL_NATIVE_WINDOWS_ACCEPTANCE = REQUIRES_OWNER_EXECUTION
ACTUAL_NATIVE_CAMPAIGN_ACCEPTANCE = NOT_ESTABLISHED
REAL_A2                           = NOT_RUN
MERGE                             = HOLD
```

---

## 1. What the owner's V13-R3 execution established

V13-R3 **did** work where it mattered:

| check | outcome |
| --- | --- |
| candidate HEAD / tree, clean worktree | PASS |
| previous evidence integrity (4/4 hashes, before and after) | PASS |
| read-only native readiness probe | PASS |
| six runtime pins | PASS |
| restricted worker execution | PASS |
| mandatory execution-leg evidence validation | PASS |
| execution declaration construction | PASS |
| durable authorization completion | PASS (`COMMITTED @ execution_declaration_built`, `phase_index=14`) |

The campaign then refused with `NameError` and `CAMPAIGN_EXIT_CODE=1`. The V13-R3 refusal
artifact preserved the terminal decision but published an empty code and detail, so the
failing location was lost with it.

**Verified at source:** `windows_stage_security.spawn_suspended_in_job` line 2530 read
`Path(executable or sys.executable)`, and the module does not import `sys`. That default is
the path N3 actually takes (`n3_kill_on_close.run_direct_kill_on_close` →
`security.spawn_suspended_in_job(job)`). The sanitized report did not retain a frame, so
the identification was source-backed rather than frame-backed; §3 closes that gap for
good rather than relying on inference.

---

## 2. F01 — the confirmed defect

`term1_ai_worker/windows_stage_security.py`:

* `import sys` added at module scope (the missing name). The interpreter invocation is now
  a value, `_isolated_worker_argv(exe) -> (application_name, command_line, argv)`, so the
  `-I` isolated invocation is asserted rather than assembled inline at the call site.
* `kernel32.CreateProcessW` now has **declared `argtypes`/`restype`**, following the
  module's own accepted conventions (`CreateProcessWithLogonW`, the `CreateFileW` family):
  `LPCWSTR` for immutable strings, **`LPWSTR` for `lpCommandLine`** (the API writes to it),
  `c_void_p` for the attribute/environment pointers, `POINTER(STARTUPINFOW)` /
  `POINTER(PROCESS_INFORMATION)` for the structures, `BOOL` for the return.
* handle ownership is explicit: on the ASSIGN and RESUME failure paths both handles are
  closed before raising, and on success they belong to the returned mapping, which
  `terminate_child_if_alive` closes on both the success and failure paths. A
  `CreateProcessW` that reports success but yields no usable handle pair is refused.
* `ResumeThread` returning anything other than the previous suspend count **1** is
  refused: `-1` is the API failure, and any other count means the child was not
  created-and-resumed by this protocol.

Nothing else on the N3 path changed; the accepted containment launcher
(`run_process_with_logon`) is untouched.

---

## 3. F02 — closing the production execution gap

`tests/experiments/test_term1_a2_v13r4_n3_production.py` — **23 tests** that call the
**production** functions and substitute only the Win32 layer (a fake `kernel32`/`advapi32`
injected through the module's own `_STAGE_WIN32_CACHE`). The functions under test are never
replaced:

| requirement | test |
| --- | --- |
| default executable resolution through `sys.executable` | `test_default_executable_resolution_uses_sys_exe` (+ `test_the_module_imports_sys_and_the_default_path_is_provable`) |
| explicit executable resolution | `test_explicit_executable_is_used_verbatim` |
| isolated interpreter invocation | `test_isolated_interpreter_invocation_is_exact` |
| suspended child creation | `test_the_child_is_created_suspended_and_no_window_and_unicode_env` |
| job assignment before resume | `test_job_assignment_precedes_resume` (call ORDER, taken from the fake kernel's log) |
| production handle management | `test_the_returned_handles_are_the_callers_to_close`, `test_assign_failure_*`, `test_resume_failure_*` |
| failure cleanup | the three failure-path tests: child terminated with 126, **both** handles closed, never resumed |
| refusal when the child is not active before closing | `test_n3_refuses_when_the_child_is_not_active_before_the_close` (`child_not_active_before_close`) |
| refusal when the child survives job closure | `test_n3_refuses_when_the_child_survives_the_job_close` (`n3_child_survived_step_close`) |
| the passing path | `test_n3_reports_direct_evidence_when_the_child_dies_at_the_close` (job handle closed *before* the exit was measured) |
| Win32 binding conventions | `test_create_process_binding_matches_the_accepted_conventions`, `test_handle_widths_are_the_wintypes_handles` |

A fake kernel cannot prove kernel behaviour; it proves that the production code makes the
calls the accepted protocol requires, in the right order, with the right arguments and the
right cleanup — which is exactly the defect class F01 was.

---

## 4. Static analysis — all reachable native modules, and Windows-only branches

**Tool:** `tools/undefined_names.py` — a scope-aware undefined-name analyzer built on
`ast` + `builtins` only.

**No new runtime dependency.** `pyflakes` (or any linter) would be a new dependency on a
security-critical tree, and the accepted `requirements`/runtime pins are part of what the
owner's host was verified against. The analyzer is ~230 lines of pure stdlib, and every
approximation is in the safe direction (lambda and comprehension scopes are merged into
the enclosing function; a name bound anywhere in a scope counts as bound there), so it can
under-report but **cannot invent** a defect. It is exercised by
`tests/experiments/test_term1_a2_v13r4_static_analysis.py` (**27 tests**): the whole
campaign-reachable set is clean, the whole `term1_ai_worker/` tree is clean, and the
analyzer is shown to detect a planted defect of the owner's exact shape (so a green gate
is not a no-op).

**Findings, and their disposition:**

| # | location | finding | disposition |
| --- | --- | --- | --- |
| 1 | `windows_stage_security.py:2530` `spawn_suspended_in_job` | `sys` not imported; the N3 default path | **DEFECT — fixed** (§2). This is Central's F01 and the owner's `NameError`. |
| 2 | `empirical_authority.py:492`, `independent_checks.py:72`, `windows_protected_staging.py:269` | reported, then disproved | **NOT DEFECTS.** All three are nested/lambda comprehension scopes whose targets the first (pre-correction) analyzer did not merge. Recorded here because the first pass reported them and a silent disappearance would be indistinguishable from a real fix. |

Final state: **0 findings** across all **46** production modules in `term1_ai_worker/`, and
0 across the 22 modules a native campaign can reach. The Windows-only branches are
included: `windows_protected_staging.py`, `windows_stage_security.py`,
`windows_stage_worker_probe.py`, `a2_seam.py`, `a2_seam_trust.py`,
`a2_seam_evidence.py`, `a2_test_only_entry.py` and the campaign chain above them. The
static check is **not** a substitute for running on Windows: it proves no *undefined name*
remains, not that a kernel call succeeds.

---

## 5. F03 — actionable, sanitized diagnostics

The V13-R3 refusal reported `exception=NameError, code="", detail=""`. The report now
carries (all bounded, all sanitized):

| field | content |
| --- | --- |
| `refusal.diagnostic` | a **stable** code from a closed table — `refusal_name_error`, `refusal_missing_module`, `refusal_import_error`, `refusal_attribute_error`, `refusal_type_error`, `refusal_key_error`, `refusal_index_error`, `refusal_value_error`, `refusal_os_error`, `refusal_permission_error`, `refusal_file_not_found`, `refusal_memory_error`, `refusal_recursion_error`, fallback `refusal_unexpected_exception` |
| `refusal.exception` | the exception type |
| `refusal.detail` | the refusal code/detail, reduced to `[A-Za-z0-9_:,.=[]/-]` ≤ 120 chars; for a `NameError`, **`undefined_name:<identifier>`** |
| `missing_identifier` | the same identifier at the top level, because that is the field an operator greps |
| `refusal.location` | `{module, line, function}` — the innermost **repository-relative** frame |
| `refusal.location_code` | `refusal_source_location_identified` / `refusal_source_location_unavailable` — a missing location is a named state, not a blank |
| `current_control` | `{key, description}` — the control that was running, recorded by the one tracker every control passes through |
| `last_completed_control` | `{key, classification, passed, detail}` |
| `worker_execution_observed`, `mandatory_evidence_validated` | unchanged facts, from the ledger |

Never published: raw traceback text (`traceback_published: false`), frame locals or
globals, `str(error)` (a message can quote the value that caused the failure), absolute
paths, passwords, keys, protected artifacts, reservation secrets. A frame outside the
repository is reduced to `<external>`; a frame inside it is a relative module path.

Verified example (the owner's failure, reproduced in a production module):

```json
{"code": "", "detail": "undefined_name:undefined_identifier_xyz",
 "diagnostic": "refusal_name_error", "exception": "NameError",
 "location": {"function": "boom", "line": 2,
              "module": "term1_ai_worker/windows_stage_security.py"},
 "location_code": "refusal_source_location_identified",
 "traceback_published": false}
```

Secret exclusion is asserted, not asserted-by-comment:
`test_the_report_never_publishes_values_paths_secrets_or_tracebacks` plants a secret and a
`C:\Users\...\key.pem` path in the failing message and requires both to be absent from the
whole artifact.

---

## 6. F04 — execution-leg versus campaign semantics

The V13-R3 `COMMITTED @ execution_declaration_built` was **correct**, and is *not* the
V13-R2 premature-declaration defect: the mandatory evidence had validated
(`evidence_validated: true`) before the decision. What failed afterwards was a *later
campaign control*. Both statements are now first-class in every refusal report:

```json
"claims": {"worker_execution": true,
           "mandatory_execution_leg_evidence": true,
           "terminal_authorization_disposition": "COMMITTED",
           "overall_campaign_acceptance": false},
"leg_outcome": "EXECUTION_LEG_COMPLETED",
"campaign_outcome": "CAMPAIGN_REFUSED"
```

* a completed execution leg can coexist with a failed later control — and says so;
* a refusal is never exit 0 (`test_an_unexpected_control_failure_still_cannot_become_exit_zero`);
* an existing `COMMITTED` entry is **read, never rewritten** (asserted);
* a previous campaign root or report is **never touched** by a refused run (asserted);
* `campaign_accepted` remains a separate fact, written by whoever accepts a campaign and
  never by the completion point.

---

## 7. Focused verification (Linux — contract evidence only)

| suite | result |
| --- | --- |
| `test_term1_a2_v13r4_n3_production.py` (new, production N3) | **23 passed** |
| `test_term1_a2_v13r4_static_analysis.py` (new) | **27 passed** |
| `test_term1_a2_v13r4_refusal_diagnostics.py` (new) | **12 passed** |
| `test_term1_a2_v13r1_connected_cli.py` (regression) | **49 passed** |
| campaign / connected-execution / issuance / native-runner / seam-connected / protected-staging | **362 passed, 5 skipped** |

No unrelated full regression was run. Linux results are contract evidence; the Windows
kernel facts in the first suite come from the labelled substitute described in §3, so none
of this is native acceptance evidence.

### Portable preservation campaign (the actual CLI)

Run through `empirical_campaign.main(["--mode", "portable", ...])`, artifact preserved as
`docs/term1/evidence/TERM1_A2_V13R4_CAMPAIGN_PORTABLE_20261202.json`:

```
PORTABLE_EXIT_CODE = 0
counts             = {controls: 15, passed: 14, failed: 0, not_claimed: 1}
N3                 = REQUIRES_NATIVE_WINDOWS / not_claimed
fully_passed       = false              (stricter statement: all fifteen, portable never)
no_required_control_failed = true
report sha256      = 3874B5488D2469428AF6717F1AC6CF4A093EC2DF83F4F36567F3F4AAEA3D6058
report bytes       = 13989
```

N3 stays unclaimed in portable mode, by design and by the declaration gate.

---

## 8. Changed paths

Production (2):

* `term1_ai_worker/windows_stage_security.py` — F01 (`import sys`; `CreateProcessW`
  argtypes/restype; `_isolated_worker_argv`; explicit handle ownership; suspend-count and
  handle-pair checks)
* `term1_ai_worker/empirical_campaign.py` — F03 (`DIAGNOSTIC_CODES`, `_relative_source_module`,
  `_innermost_repository_frame`, rewritten `_sanitized_detail`, `missing_identifier`,
  `CONTROL_CONTEXT`, `_begin_control`/`_end_control`/`_tracked`), F04 (`claims`,
  `leg_outcome`, `campaign_outcome`)

Tests (3, new):

* `tests/experiments/test_term1_a2_v13r4_n3_production.py`
* `tests/experiments/test_term1_a2_v13r4_static_analysis.py`
* `tests/experiments/test_term1_a2_v13r4_refusal_diagnostics.py`

Tooling (1, new, stdlib only):

* `tools/undefined_names.py`

Evidence (2, new):

* `docs/term1/evidence/TERM1_A2_V13R4_CAMPAIGN_PORTABLE_20261202.json`
* `docs/term1/evidence/TERM1_A2_V13R4_CAMPAIGN_PORTABLE_SUMMARY_20261202.json`

Documentation (1, new): this packet.

---

## 9. Governance

Arena 1, Arena 2, `main`, the accepted V8 security invariants, the original model, the
dataset, the backend, the database and all previous evidence are untouched. No runtime
rebuild, no credential reset, no account recreation, no original-artifact execution, no
genuine authority provisioning, no genuine evidence issuance, no A3/B/C3 activation, no
merge. The previous campaign roots (`E:\CAI-A2-Native-Work\run-v13r3-cb86dcbbe032` and its
report) were not modified, renamed or re-read for execution; the report's own hash is
carried forward in §1 exactly as Central published it.

---

## 10. The owner command (fresh external campaign root)

Same proven bootstrap, same standalone interpreter, same restricted account. Only the root
and the report are new.

```powershell
Set-Location -LiteralPath "<the V13-R4 candidate worktree>"
$Runtime = "E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe"   # unchanged
$Repo    = (Get-Location).Path
$Root    = "E:\CAI-A2-Native-Work\v13r4-20261202a"                  # FRESH root
$Report  = "E:\CAI-A2-Native-Work\v13r4-native-campaign-20261202a.json"

# 1. read-only readiness: creates nothing, asks for no credential
& $Runtime -I -B -c "import sys; sys.path.insert(0,sys.argv.pop(1)); from term1_ai_worker.empirical_campaign import main; raise SystemExit(main())" $Repo --probe-only --worker-account ".\cai-a1-stage-worker" --worker-python $Runtime --workspace "E:\CAI-A2-Native-Work"

# 2. the fabricated native campaign
& $Runtime -I -B -c "import sys; sys.path.insert(0,sys.argv.pop(1)); from term1_ai_worker.empirical_campaign import main; raise SystemExit(main())" $Repo --mode native --worker-account ".\cai-a1-stage-worker" --custodian "$env:USERDOMAIN\$env:USERNAME" --worker-python $Runtime --workspace "E:\CAI-A2-Native-Work" --root $Root --report $Report

# 3. keep the artifact whatever the exit code
Write-Host "CAMPAIGN_EXIT_CODE=$LASTEXITCODE"
if (Test-Path -LiteralPath $Report) { Get-FileHash -LiteralPath $Report -Algorithm SHA256 }
```

The credential is typed at the non-echoing `getpass` prompt (never argv, never the
environment; both are refused by name). A failed campaign has BURNED its authorization by
design: re-run with a **new** `--root`.

### What the success report must contain

* `counts.not_claimed == 0`, `fully_passed == true`;
* `controls[N3].classification == "EXECUTED_PASS"` with
  `detail.direct_termination_evidence: true` and `detail.child_active_before_close: true`;
* `execution.native_observations.observation_classes` with `created_suspended`,
  `job_bound_before_resume`, `descendants_terminated_verified`,
  `active_job_processes_remaining` all `OBSERVED_HERE`, no `SIMULATED_SUBSTITUTE`;
* `declaration.measured_custody == "NATIVE_HANDLE_PINNED"`, `genuine_eligible == false`
  with disqualifiers exactly `["fabricated_authority_domain", "synthetic_artifact_origin"]`;
* `completion.decision == "COMMITTED"`, `executor_ran: true`, `evidence_validated: true`;
* `terminal_state.ledger_decision == "COMMITTED"`, `consistent: true`.

### What a refusal report means now

`status: "REFUSED"`, `claim: "NOT_A_CLAIM"`, `evidence_decisive: false`, plus
`refusal.diagnostic`, `missing_identifier`, `refusal.location.module/line`,
`current_control`, `last_completed_control` and the four separated `claims`. It is a
diagnostic artifact, never evidence of a run — and it is now actionable without a
traceback, which is the whole point of F03.

```
ACTUAL_NATIVE_WINDOWS_ACCEPTANCE = REQUIRES_OWNER_EXECUTION
ACTUAL_NATIVE_CAMPAIGN_ACCEPTANCE = NOT_ESTABLISHED
REAL_A2 = NOT_RUN
MERGE   = HOLD
```
