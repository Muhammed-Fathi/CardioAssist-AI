# Term 1 A1.1-R2 — Native Windows Two-Account NTFS Protected Staging Runbook

- **Implementation status:** `A1_1_IMPLEMENTATION=IMPLEMENTED_AND_NATIVELY_ACCEPTED_SYNTHETIC_ONLY`
- **Native Windows acceptance (2026-12-01):** `A1_1_NATIVE_SYNTHETIC_STAGING=ACCEPTED` at HEAD `cfc4a0b1c74a8aaf98187e6617879cb2d230dfba` / tree `51322b15c4f9a092246c2425ec83fb8249baaeb8`; see `docs/term1/TERM1_A1_1_R2_NATIVE_SYNTHETIC_ACCEPTANCE.md` for the durable record (192 passed, 4 deselected, 0 skipped; sanitized report SHA-256 `80bbf8c221daf827731cc565b1c29ef86f58d0d6c94e3bc65afca23f75fd45f5`). Linux-sandbox runs remain a separate evidence class and are reported separately.
- **Native failure diagnostics (F05):** `AVAILABLE` — see section 6 (owner-local, bounded, sanitized, never authorizes a PASS gate)
- **Overall gate statuses:** `A1=INCOMPLETE`, `A2=NOT_RUN`, `A3=NOT_AUTHORIZED`, `B=NOT_AUTHORIZED`
- **Historical admission & real deserialization:** `CLOSED` (`term1_ai_worker/verify_local_bundle.py` gates remain closed)
- **Historical `POST_RUN_ACCEPTANCE.json` provenance:** `UNRESOLVED` (`SYNTHETIC_FIXTURE_ONLY_HISTORICAL_UNRESOLVED`)

---

## 1. Threat Model & Explicit Boundary Exclusions

### In-Scope Adversary
- A **distinct, unprivileged local Windows worker account** (dedicated disposable test identity, e.g. `cai-a1-stage-worker`) executing in a **separate OS process** concurrently while the trusted custodian holds pinned handles over the protected NTFS staging directory and staged synthetic files.

### Trusted Computing Base (TCB) & Explicit Exclusions
- **Trusted custodian identity, process, and protected Python interpreter/source tree:** Inside the TCB. This implementation **does not** defend against a compromised or malicious custodian account or modified custodian code.
- **Local `Administrators` (`S-1-5-32-544`) and `NT AUTHORITY\SYSTEM` (`S-1-5-18`):** Inside the OS TCB and **explicitly excluded** from the adversary model. Windows administrators and `SYSTEM` hold `SeTakeOwnershipPrivilege` / `SeRestorePrivilege` and can override any NTFS DACL. No claim is made that NTFS ACLs isolate staged artifacts from `Administrators` or `SYSTEM`.
- **Accepted C2 deployment accounts (`cai-backend`, `cai-ocr`):** Strictly out of bounds. Both `term1_ai_worker.windows_protected_staging` and `scripts/verify_a1_1_windows_protected_staging.ps1` fail closed (`reserved_c2_account_prohibited`) if either account is supplied or active.
- **Historical bundles, real signing keys, clinical data, and operational deserialization:** Out of scope and closed. Every workflow fabricates synthetic fixtures and ephemeral synthetic keys only and asserts zero `joblib.load` invocations.

---

## 2. Protected-Staging & Containment Lifecycle Implemented

1. **Token & Identity Verification (`windows_stage_security.py`):**
   - Custodian inspects its own process token and logs on the restricted worker account (`LogonUserW`) in memory to inspect the actual worker primary token.
   - Fails closed if custodian SID == worker SID, if either identity matches `cai-backend`/`cai-ocr`/built-in admin/service SIDs, or if the worker token is elevated, belongs to `BUILTIN\Administrators`, has integrity RID `>= 0x3000` (High/System), or holds any of the 11 dangerous privileges (`SeTakeOwnershipPrivilege`, `SeRestorePrivilege`, `SeBackupPrivilege`, `SeSecurityPrivilege`, `SeDebugPrivilege`, `SeTcbPrivilege`, `SeCreateTokenPrivilege`, `SeAssignPrimaryTokenPrivilege`, `SeLoadDriverPrivilege`, `SeManageVolumePrivilege`, `SeRelabelPrivilege`) even when disabled.
2. **Fresh Protected NTFS Creation & Exclusive Population (`windows_protected_staging.py`):**
   - Verifies fixed local NTFS volume (`FILE_PERSISTENT_ACLS`) and verifies every ancestor from drive root to `workspace_parent` is free of symlinks, junctions, mount points (`FILE_ATTRIBUTE_REPARSE_POINT`), and cross-volume transitions.
   - Creates `run_root`, `custodian_private`, `trusted_stage_parent`, and custodian-only `stage_dir` fresh via `CreateDirectoryW` with explicit `SECURITY_ATTRIBUTES` carrying `D:PAI(...)` (`SE_DACL_PROTECTED` active from object birth).
   - Exclusively writes, flushes, seals (`FR` = `0x00120089`), and pins every staged file (`dwShareMode=FILE_SHARE_READ`), pins `custodian_private`, `run_root`, `trusted_stage_parent`, and seals `stage_dir` on an open handle (`FRFX` = `0x001200a9`) with continuous `FILE_SHARE_READ` pinning.
3. **Race-Free `CREATE_SUSPENDED` + Job Object Containment (`run_process_with_logon` — F01):**
   - Creates and configures a `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` Job Object (zero breakaway flags) **before** spawning the child process.
   - Spawns `python.exe -I -B` under the restricted worker via `CreateProcessWithLogonW` with **`CREATE_SUSPENDED`** so zero worker instructions execute outside the Job Object.
   - Queries `GetProcessTimes` on `pi.hProcess` (recording exact 64-bit `creation_filetime`), calls `AssignProcessToJobObject`, and verifies `ActiveProcesses >= 1` via `QueryInformationJobObject` **before** calling `ResumeThread` (requiring previous suspend count `1`).
   - Refuses execution on any Job Object creation, configuration, assignment, accounting, or `ResumeThread` failure — explicitly terminating the suspended process + job, verifying `WAIT_OBJECT_0` and `ActiveProcesses == 0`, and closing all handles. On timeout or lingering descendants, calls `TerminateJobObject` and verifies `ActiveProcesses == 0` before returning.
4. **Cross-Process Worker Probe with Positive Controls & Operation-Specific Security Error Validation (`windows_stage_worker_probe.py` — F02):**
   - Worker verifies all protected objects (`run_root`, `stage_parent`, `stage_dir`, and all staged files) exist and match Custodian's exact `(volume_serial, file_index_high, file_index_low)` MFT identities both before and after probing (bound via HMAC commitment).
   - Worker binds its exact `(worker_pid, creation_filetime)` instance to the report; Custodian rejects any PID or creation-time mismatch against the launched child process.
   - Worker first executes **13 positive controls** inside `worker_scratch_dir/positive_controls` proving file write, append, write-attributes, create-file, create-subdirectory, quarantine-marker creation, delete, rename/replace, directory move/delete, DACL modification, owner modification, hardlink creation, and NTFS mount-point junction creation/reparse detection all succeed (`winerror == 0`) when permitted.
   - Worker then executes **15 live security denial probes**, verifying exact sub-attempt counts and **operation-specific security Win32 error codes** (`5` `ERROR_ACCESS_DENIED`, `32` `ERROR_SHARING_VIOLATION` where share-locked, `1314` `ERROR_PRIVILEGE_NOT_HELD` on owner modification) while **rejecting** `ERROR_FILE_NOT_FOUND (2)`, `ERROR_PATH_NOT_FOUND (3)`, `ERROR_INVALID_PARAMETER (87)`, `ERROR_NOT_SUPPORTED (50)`, `ERROR_DIR_NOT_EMPTY (145)`, and all other inconclusive errors:
     1. `deny_write_staged_file` (`{5}`)
     2. `deny_append_staged_file` (`{5}`)
     3. `deny_write_attributes_staged_file` (`{5}`)
     4. `deny_create_extra_file` (`{5}`)
     5. `deny_create_subdirectory` (`{5}`)
     6. `deny_insert_quarantine_marker` (`{5}`)
     7. `deny_delete_staged_file` (`{5, 32}`, with `CreateFileW(DELETE)` required to be `5`)
     8. `deny_rename_staged_file` (`{5, 32}`)
     9. `deny_replace_stage_or_ancestor` (`{5, 32}`)
     10. `deny_modify_dacl` (`{5}`)
     11. `deny_modify_owner` (`{5, 1314}`)
     12. `deny_hardlink_inside_stage` (`{5}`)
     13. `deny_hardlink_external_scratch` (`{5}`)
     14. `deny_junction_or_reparse_substitution` (`{5}` + `reparse_detected_on_external_junction == true`)
     15. `deny_read_custodian_private_root` (`{5}`)
5. **Integrated Synthetic Bundle Workflow & Safe Cleanup:**
   - Connects `WindowsBundleCapture`, `verify_captured_bytes`, and `verify_source_and_stage` over a fabricated 8-file D-047-shaped synthetic accepted bundle (`MOCK_SYNTHETIC` + ephemeral synthetic HMAC key) with zero `joblib.load` invocations.
   - Custodian re-verifies unchanged SHA-256 digests, MFT file indices, `link_count == 1`, and handle-bound SDs on every pinned handle, closes all handles, removes temporary trees without following junctions/symlinks, and reseals any locked surviving path to custodian-only (`D:PAI`) on cleanup fault.

---

## 3. Owner-Local Windows Prerequisites & One-Time Disposable Test Account Setup

Run on an isolated local Windows 10/11 NTFS workstation with Windows Developer Mode enabled (so symlink refusal tests in `test_term1_windows_custody.py` execute rather than skip):
1. Use a **machine-wide** Python 3.11/3.12 installation (e.g. `C:\Program Files\Python312\python.exe`, **not** a per-user `%USERPROFILE%\AppData\Local\Programs\Python` install) to create `.venv-ai-worker` from `research/experiments/requirements.txt` (do **not** install `openpyxl` in `.venv-ai-worker`).
2. Ensure the Windows `seclogon` ("Secondary Logon") service is not disabled (`StartupType` Manual or Automatic).
3. Create a dedicated local NTFS parent folder **outside the repository and outside `%USERPROFILE%`** and a **dedicated disposable local standard user** (`cai-a1-stage-worker`) from an elevated PowerShell prompt once before switching back to your non-admin custodian prompt:

```powershell
# One-time setup in an elevated PowerShell prompt (NEVER touch cai-backend or cai-ocr):
sc.exe config seclogon start= demand | Out-Null
New-Item -ItemType Directory -Path 'D:\cai-a1-synth-lab' -Force | Out-Null
icacls 'D:\cai-a1-synth-lab' /inheritance:r /grant:r "*S-1-5-18:(OI)(CI)F" "*S-1-5-32-544:(OI)(CI)F" "${env:USERDOMAIN}\${env:USERNAME}:(OI)(CI)M" "*S-1-5-32-545:(RX)"

$WorkerPw = Read-Host -AsSecureString 'Enter strong disposable password for local standard user cai-a1-stage-worker'
New-LocalUser -Name 'cai-a1-stage-worker' -Password $WorkerPw -AccountNeverExpires:$false -UserMayNotChangePassword:$true -Description 'Disposable non-admin A1.1-R2 synthetic staging probe user'
Add-LocalGroupMember -Group 'Users' -Member 'cai-a1-stage-worker'
if ((Get-LocalGroupMember -SID 'S-1-5-32-544').SID.Value -contains (Get-LocalUser -Name 'cai-a1-stage-worker').SID.Value) {
    throw 'ABORT: cai-a1-stage-worker must NOT be a member of Administrators'
}
```

---

## 4. Owner-Local Native Execution Commands (Non-Admin Custodian Console)

Open a **normal non-elevated PowerShell 5.1+ prompt** logged in as the custodian user (distinct from `cai-a1-stage-worker`), `cd` to the clean repository root at the exact reviewed commit/tree, ensure no stale output report exists at `D:\cai-a1-synth-lab\a1_1_r2_protected_staging_report.json`, and run:

```powershell
# Optional passwordless preflight (verifies machine-wide Python, NTFS + reparse-free ancestors, C2 exclusion, and fresh report path):
.\.venv-ai-worker\Scripts\python.exe -m term1_ai_worker.windows_protected_staging `
    --preflight-only `
    --workspace-parent 'D:\cai-a1-synth-lab' `
    --worker-account '.\cai-a1-stage-worker' `
    --report-out 'D:\cai-a1-synth-lab\a1_1_r2_protected_staging_report.json'

# Full native verification wrapper (commit/tree check, preflight, 0-skip native pytest gate, interactive 2-account run, full report validation):
powershell -ExecutionPolicy Bypass -File scripts/verify_a1_1_windows_protected_staging.ps1 `
    -ExpectedSha <REVIEWED_40_HEX_COMMIT_SHA> `
    -ExpectedTree <REVIEWED_40_HEX_TREE_SHA> `
    -WorkspaceParent 'D:\cai-a1-synth-lab' `
    -WorkerAccount '.\cai-a1-stage-worker'
```

When prompted on the console, enter the disposable worker password interactively. It is never passed on any command line or environment variable, never logged or persisted, and zeroed in memory immediately after `LogonUserW` / `CreateProcessWithLogonW`.

### Optional Post-Verification Teardown of Disposable Test User
```powershell
Remove-LocalUser -Name 'cai-a1-stage-worker'
```

---

## 5. Exact Pass / Fail Criteria

Native verification passes **only** if all of the following hold simultaneously:
1. `scripts/verify_a1_1_windows_protected_staging.ps1` exits `0` with clean `git status --porcelain --untracked-files=all` before and after execution, and refuses any pre-existing stale output report.
2. Preflight passes (machine-wide worker-accessible Python interpreter, fixed local NTFS volume, reparse-free ancestors, non-admin disposable worker, `seclogon` enabled).
3. Selected native security pytest suite (with exactly the 4 POSIX-only non-Windows refusal tests deselected via `-k`: `test_non_windows_entrypoints_fail_closed`, `test_non_windows_session_refuses_without_opening_paths`, `test_non_windows_refuses`, `test_f05_diagnostic_cli_fails_closed_without_windows`) passes `-W error` with **`failures == 0`, `errors == 0`, and `skipped == 0`** (any skipped `@native_win` or symlink test fails the gate).
4. Both `--validate-report-file` and PowerShell report inspection confirm on `D:\cai-a1-synth-lab\a1_1_r2_protected_staging_report.json`:
   - `overall_status == "PASS"`, `mode == "all"`, `summary == {"total_checks": 10, "passed_checks": 10, "failed_checks": 0}`
   - Both `vertical_synthetic_staging` and `integrated_synthetic_bundle_staging` `PASS` with `launched_worker_process_matched_report == true`, `worker_stage_dir_granted_mask_hex == "0x001200a9"`, `worker_stage_file_granted_mask_hex == "0x00120089"`
   - All **13** `positive_controls` `true`, all **15** `mutation_denials` `true`, `protected_object_identities_verified == true`, `expected_security_winerrors_verified == true`, `external_junction_reparse_detected == true`
   - `worker_created_suspended == true`, `worker_job_bound == true`, `worker_job_bound_before_resume == true`, `worker_descendants_cleaned_verified == true`, `active_job_processes_remaining == 0`, `open_handles_remaining == 0`, `run_root_removed_verified == true`, `source_holder_removed_verified == true`
   - All **8** named `adversarial_checks` `PASS` with `refusal_code == expected_code`
   - `joblib_deserialization_invoked == false`, `historical_admission_status == "CLOSED"`, `real_deserialization_status == "CLOSED"`, `marker_provenance_status == "SYNTHETIC_FIXTURE_ONLY_HISTORICAL_UNRESOLVED"`, and zero leaked paths, SIDs, usernames, hostnames, or secrets.

---

## 6. Owner-Local Native Diagnostic Procedure (F05)

This section is the executable procedure for isolating a native `FAIL_CLOSED` (for example the `worker_process_nonzero_exit` refusal observed on the live two-account run) on the **existing** owner environment. It does **not** create, recreate, or modify any account, lab directory, interpreter, or checkout, and it never relaxes any DACL, Job Object, positive-control, identity-verification, or cleanup guarantee.

**Reused environment (do not recreate):**
- Checkout: `E:\CardioAssist-A1-Windows-4d1b7a8` (clean tree at the reviewed commit)
- Workspace parent: `E:\CardioAssist-A1-R2-Lab` (fixed local NTFS volume, outside the checkout and outside `%USERPROFILE%`)
- Worker interpreter: `C:\Program Files\CardioAssist-A1-Python3129\python.exe` (official Python 3.12.9 embeddable, machine-wide)
- Worker account: `.\cai-a1-stage-worker` (disposable, non-admin; never `cai-backend` / `cai-ocr`)
- Custodian: the interactive non-admin custodian session that ran the failing verification

**What the diagnostic path is and is not:**
- It launches the **real** restricted worker (`CreateProcessWithLogonW`, `CREATE_SUSPENDED`, Job Object containment) against the same **synthetic vertical fixture** used by the normal run, with a worker-side `diagnostic_stop_after` stop stage, or with the full probe for `report_validation`.
- Every diagnostic output is marked `diagnostic_only: true`, uses a distinct schema version, is **refused** by `verify_expected_pass_report`, is **never** written to `--report-out`, and therefore **never authorizes loading and never satisfies a PASS gate**.
- Worker-generated failure reports are treated as untrusted input: they are read with a bounded byte cap, validated against a strict schema (nonce and process-instance commitment binding, allowlisted codes/stages/items, bounded numeric winerrors), and never printed verbatim. Only allowlisted identifiers are emitted.
- Diagnostics are captured in memory **before** disposable-tree cleanup and attached to the refusal with verified containment and cleanup status. Cleanup guarantees are identical to the normal path; no directory is retained.
- Diagnostic stdout contains no worker exception text, no paths, no SIDs, no usernames, no hostnames, no passwords, no environment contents, and no artifact bytes. The printed JSON is run through `assert_sanitized_report` before emission.
- A diagnostic failure is evidence of *where* the run failed, never a reason to skip, waive, or downgrade the full gate.

**General rules:**
1. Prefer the focused **vertical** workflow first (all `--diagnostic-stage` runs use the vertical synthetic fixture; `integrated_synthetic_bundle_staging` is not diagnosable in isolation).
2. Run stages in the order below; the first failing stage is the isolation point. Do not proceed to later stages past an unexplained earlier failure.
3. Type the worker password at the interactive prompt (or pipe via `--password-stdin` from a scripted harness). Never pass it as `--password`, never set a `CARDIOASSIST*PASSWORD*` environment variable — both are refused with exit code `2`.
4. `--diagnostic-stage` **refuses `--report-out`** with exit code `2` and `code == "diagnostic_report_out_prohibited"`. Do not attempt to persist diagnostic output as a verification report.
5. Exit codes: `0` = `DIAGNOSTIC_PASS`, `1` = `DIAGNOSTIC_FAIL` or `FAIL_CLOSED`, `2` = invocation refusal (prohibited report path, prohibited password source, invalid stage).
6. Do not weaken anything to make a stage pass. A `DIAGNOSTIC_FAIL` is a bug report against this checkout, not a reason to touch DACLs, the worker spec, or the account.

**Invocation template** (run from the checkout as the custodian, one stage at a time; replace `<STAGE>`):

```powershell
cd E:\CardioAssist-A1-Windows-4d1b7a8
.\.venv-ai-worker\Scripts\python.exe -m term1_ai_worker.windows_protected_staging `
    --diagnostic-stage <STAGE> `
    --workspace-parent 'E:\CardioAssist-A1-R2-Lab' `
    --worker-account '.\cai-a1-stage-worker' `
    --worker-python 'C:\Program Files\CardioAssist-A1-Python3129\python.exe'
```

Preflight (`--preflight-only`) runs automatically before each stage; a preflight failure prints `FAIL_CLOSED` with the preflight refusal code and exits `1` before any worker is launched.

**Reading the sanitized output:** every stage prints a single JSON object. On `DIAGNOSTIC_FAIL` it contains `code` (allowlisted machine code), `diagnostics` with the subset of `workflow`, `stage`, `worker_exit_code`, `worker_report_state` (`absent` | `malformed` | `substituted` | `valid` | `present_but_invalid`), `failure_code` (allowlisted worker failure code), `failing_item` (allowlisted control/probe name), `failing_stage` implied by `stage`, `process_instance_bound`, `containment` (created-suspended / Job Object bound / before-resume / descendants-terminated / remaining counts), and `cleanup` (`pinned_handles_closed`, `open_handles_remaining`, `disposable_tree_removed_verified`, `cleanup_ok`), plus `winerrors` (bounded numeric Win32 codes). It never contains free-form worker text.

### 6.1 Stage isolation order and commands

| # | Stage (`--diagnostic-stage`) | Isolates | Worker stop point |
|---|---|---|---|
| 1 | `interpreter_startup` | Restricted-account interpreter startup: can `.\cai-a1-stage-worker` start `C:\Program Files\CardioAssist-A1-Python3129\python.exe -I -B` and read the probe spec at all? | stops at `script_spec_access` checkpoint |
| 2 | `token_containment` | Worker logon, token inspection, distinctness, least-privilege checks, CREATE_SUSPENDED launch, Job Object bind, resume | stops at `token_inspection` checkpoint |
| 3 | `script_spec_access` | Protected probe script and spec accessibility under the worker identity (pinned handles, staged bytes, `FILE_SHARE_READ`) | stops at `script_spec_access` checkpoint |
| 4 | `effective_access` | Live kernel `AccessCheck` on staged objects from the worker token (read-only expected) | stops at `effective_access` checkpoint |
| 5 | `permitted_reads` | Permitted staged-file reads + SHA-256 verification under `FILE_SHARE_READ` pinning | stops at `permitted_reads` checkpoint |
| 6 | `positive_controls` | All 13 positive controls in `worker_scratch_dir` (write/append/create/delete/rename/DACL/owner/hardlink/junction controls must all succeed) | stops at `positive_controls` checkpoint |
| 7 | `denial_probes` | All 15 prohibited-operation denial probes with operation-specific Win32 codes (`5`, `32`, `1314`) | stops at `denial_probes` checkpoint |
| 8 | `report_validation` | Worker report creation and custodian-side strict validation: bounds, schema, nonce + process-instance commitment, PID match, SID commitments, full report invariants | full probe, custodian-side validation only |

Run each in order:

```powershell
.\.venv-ai-worker\Scripts\python.exe -m term1_ai_worker.windows_protected_staging --diagnostic-stage interpreter_startup --workspace-parent 'E:\CardioAssist-A1-R2-Lab' --worker-account '.\cai-a1-stage-worker' --worker-python 'C:\Program Files\CardioAssist-A1-Python3129\python.exe'
.\.venv-ai-worker\Scripts\python.exe -m term1_ai_worker.windows_protected_staging --diagnostic-stage token_containment --workspace-parent 'E:\CardioAssist-A1-R2-Lab' --worker-account '.\cai-a1-stage-worker' --worker-python 'C:\Program Files\CardioAssist-A1-Python3129\python.exe'
.\.venv-ai-worker\Scripts\python.exe -m term1_ai_worker.windows_protected_staging --diagnostic-stage script_spec_access --workspace-parent 'E:\CardioAssist-A1-R2-Lab' --worker-account '.\cai-a1-stage-worker' --worker-python 'C:\Program Files\CardioAssist-A1-Python3129\python.exe'
.\.venv-ai-worker\Scripts\python.exe -m term1_ai_worker.windows_protected_staging --diagnostic-stage effective_access --workspace-parent 'E:\CardioAssist-A1-R2-Lab' --worker-account '.\cai-a1-stage-worker' --worker-python 'C:\Program Files\CardioAssist-A1-Python3129\python.exe'
.\.venv-ai-worker\Scripts\python.exe -m term1_ai_worker.windows_protected_staging --diagnostic-stage permitted_reads --workspace-parent 'E:\CardioAssist-A1-R2-Lab' --worker-account '.\cai-a1-stage-worker' --worker-python 'C:\Program Files\CardioAssist-A1-Python3129\python.exe'
.\.venv-ai-worker\Scripts\python.exe -m term1_ai_worker.windows_protected_staging --diagnostic-stage positive_controls --workspace-parent 'E:\CardioAssist-A1-R2-Lab' --worker-account '.\cai-a1-stage-worker' --worker-python 'C:\Program Files\CardioAssist-A1-Python3129\python.exe'
.\.venv-ai-worker\Scripts\python.exe -m term1_ai_worker.windows_protected_staging --diagnostic-stage denial_probes --workspace-parent 'E:\CardioAssist-A1-R2-Lab' --worker-account '.\cai-a1-stage-worker' --worker-python 'C:\Program Files\CardioAssist-A1-Python3129\python.exe'
.\.venv-ai-worker\Scripts\python.exe -m term1_ai_worker.windows_protected_staging --diagnostic-stage report_validation --workspace-parent 'E:\CardioAssist-A1-R2-Lab' --worker-account '.\cai-a1-stage-worker' --worker-python 'C:\Program Files\CardioAssist-A1-Python3129\python.exe'
```

### 6.2 Expected sanitized outputs per stage

A **passing** stage prints (exit `0`; field order may differ):

```json
{
  "diagnostic_only": true,
  "overall_status": "DIAGNOSTIC_PASS",
  "schema_version": "<diagnostic-schema>",
  "stage": "<stage-name>",
  "workflow": "diagnostic_<stage-name>",
  "worker_report_state": "valid",
  "containment": { "active_job_processes_remaining": 0, "cleanup_ok": true, "...": "..." }
}
```

`report_validation` on success additionally carries `"worker_report_validation": "PASS"`.

A **failing** stage prints (exit `1`):

```json
{
  "code": "<allowlisted_code>",
  "diagnostic_only": true,
  "diagnostics": {
    "cleanup": { "cleanup_ok": true, "disposable_tree_removed_verified": true, "open_handles_remaining": 0 },
    "containment": { "active_job_processes_remaining": 0, "job_bound": true, "verified": true },
    "failing_item": "<allowlisted control or probe name, when applicable>",
    "failure_code": "<allowlisted worker failure code, when applicable>",
    "stage": "<allowlisted stage label>",
    "worker_exit_code": 1,
    "worker_report_state": "absent|malformed|substituted|valid|present_but_invalid",
    "workflow": "diagnostic_<stage-name>"
  },
  "overall_status": "DIAGNOSTIC_FAIL",
  "schema_version": "<diagnostic-schema>",
  "stage": "<stage-name>",
  "winerrors": [ 5 ]
}
```

`winerrors` is omitted when no numeric Win32 code was captured. `failing_item` is omitted unless a specific positive control or denial probe failed. A preflight refusal prints `{"overall_status": "FAIL_CLOSED", "code": "<preflight_code>", ...}` and performs no worker launch.

### 6.3 Isolation matrix for the observed `worker_process_nonzero_exit` symptom

| Symptom in output | Meaning | Next step |
|---|---|---|
| `interpreter_startup` stage: `DIAGNOSTIC_FAIL`, `worker_report_state: absent`, no `failure_code`, `worker_exit_code != 0` | Worker interpreter never produced a report (startup crash, blocked machine-wide interpreter, `-I -B` isolated import failure, or unreadable probe script) | Verify `C:\Program Files\CardioAssist-A1-Python3129\python.exe` launches as the worker from a user shell; check ACL read/execute for `cai-a1-stage-worker` on that path and its ancestors; do **not** switch to a per-user interpreter |
| `interpreter_startup`: `DIAGNOSTIC_FAIL`, `failure_code: invalid_spec_nonce` | Interpreter started; spec binding failed before first checkpoint | Report a checkout defect with the commit/tree; do not edit the spec writer |
| `token_containment`: `DIAGNOSTIC_FAIL`, `failure_code: worker_token_policy_failed` (or `worker_logon_failed`) | Logon succeeded but the live token failed distinctness / least-privilege inspection, or logon itself failed | Re-check worker group membership (`Users` only, no `Administrators`), dangerous privileges, integrity level; never add privileges to "fix" this |
| `token_containment`: `FAIL_CLOSED`, `code: worker_launch_containment*` / `job_object_*` / `assign_process_*` | CREATE_SUSPENDED launch, Job Object creation/assignment, or resume verification failed | Check `seclogon` service state; ensure no AppLocker/WDAC policy blocks the interpreter for the worker; capture `winerrors` from output |
| `script_spec_access`: `DIAGNOSTIC_FAIL`, `failure_code: worker_permitted_read_verification_failed` style codes or stage `script_spec_access` | Worker could not read the staged probe script/spec or its pinned identity mismatched | Inspect staged-file ACLs and pinning; check for base AV/EDR interference with CREATE_SUSPENDED processes |
| `effective_access`: `DIAGNOSTIC_FAIL`, `failure_code: worker_effective_access_verification_failed` | Kernel `AccessCheck` did not grant expected read-only rights to the worker token | Inspect SDDL of staged objects from the custodian side; check for deny ACEs or group-membership surprises; do not edit DACLs outside the implementation |
| `permitted_reads`: `DIAGNOSTIC_FAIL`, `failure_code: worker_permitted_read_verification_failed` | Read bytes or digest mismatch under pinning | Check for antivirus/ransomware-rollback interference; verify file system is NTFS; re-stage |
| `positive_controls`: `DIAGNOSTIC_FAIL`, `failing_item: <name>`, `failure_code: worker_positive_control_failed` | A control that must succeed as the worker failed (write/create/delete/DACL/owner/hardlink/junction in scratch dir) | Check worker's write access to its `worker_scratch_dir`, free disk space, and Developer Mode / junction policy; `winerrors` shows the OS code |
| `denial_probes`: `DIAGNOSTIC_FAIL`, `failing_item: <probe>`, `failure_code: worker_denial_probe_not_denied` | A prohibited operation was unexpectedly permitted, or the observed Win32 code was outside the operation-specific allowlist | Treat as a security regression; preserve the output JSON (sanitized) and the commit/tree; **do not** weaken any denial probe |
| `report_validation`: `DIAGNOSTIC_FAIL`, `code: worker_probe_reported_failure` (or `present_but_invalid`) | Worker ran but its report failed strict custodian validation (bounds/schema/nonce/commitment/PID/identity commitments) | Diff `worker_report_state`; `substituted` means nonce/PID/commitment binding failed; `malformed` means bytes/schema failed; both are defects, not ACL problems |
| Any stage: `worker_report_state: absent` **with** stage got past the worker stage | Report file missing after worker exit | Check report-path writability of the stage parent for the worker, disk quota, and cleanup race; capture `winerrors` |

`substituted` at any stage means the report did not bind to this run's nonce and `(worker_pid, creation_filetime)` commitment — treat as a stale or foreign report, never as a pass. `malformed` means strict schema/bounds rejection. Neither is ever accepted by the normal PASS gate.

### 6.4 After diagnosis

1. If all applicable stages return `DIAGNOSTIC_PASS`, the defect is **not** reproducible at the component level; rerun the full native wrapper (`scripts/verify_a1_1_windows_protected_staging.ps1`) and capture its output. Any still-`FAIL_CLOSED` full run with all diagnostics passing indicates a defect in the aggregate path — report it with the exact `HEAD`/`^{tree}` and both outputs.
2. If any stage fails, report: the exact `HEAD` and `^{tree}`, the failing stage, the allowlisted `code` / `failure_code` / `failing_item`, `worker_report_state`, `winerrors`, and `containment`/`cleanup` blocks, plus the Windows build and Python build. Never paste console dumps containing paths, SIDs, usernames, or passwords; the sanitized JSON is sufficient by construction.
3. No diagnostic result authorizes operational deserialization, real bundle admission, `A2`, `A3`, or `B` work. `A1=INCOMPLETE`, `A2=NOT_RUN`, `A3=NOT_AUTHORIZED`, `B=NOT_AUTHORIZED` remain in effect until the full gate passes natively and is accepted by the owner.

---

## 7. F06 — Native Security-Descriptor Correction (format-aware handling)

**Defect (confirmed by F05 native evidence):** the live two-account vertical run failed closed with `worker_process_nonzero_exit`, `failure_code: worker_make_self_relative_failed`, `winerrors: [1361]` (`ERROR_BAD_DESCRIPTOR_FORMAT`), stage `effective_access_verification`. The worker called `GetSecurityInfo` (which returns self-relative descriptors) and then passed the result unconditionally to `MakeSelfRelativeSD`, which accepts only absolute descriptors. The size-query call's error was never inspected and the descriptor format was never checked.

Microsoft contract references:
- Absolute vs self-relative formats and the `SE_SELF_RELATIVE` flag via `GetSecurityDescriptorControl`: absolute-and-self-relative-security-descriptors
- `MakeSelfRelativeSD` accepts an absolute descriptor and reports `ERROR_INSUFFICIENT_BUFFER` (122) on the sizing call: securitybaseapi/nf-securitybaseapi-makeselfrelativesd

**Correction (both `term1_ai_worker/windows_stage_worker_probe.py` and `term1_ai_worker/windows_stage_security.py`):**
1. The source format is decided from the actual `SE_SELF_RELATIVE` control flag returned by `GetSecurityDescriptorControl` — never assumed.
2. Already self-relative descriptors are copied byte-exactly (`GetSecurityDescriptorLength` bounded to 64 KiB) and validated — `MakeSelfRelativeSD` is **not** called, so 1361 can no longer occur on this path.
3. Absolute descriptors go through the documented two-step conversion: `MakeSelfRelativeSD(sd, NULL, &len)` must fail with **exactly** `ERROR_INSUFFICIENT_BUFFER` (122) and a nonzero bounded size; any other error (including 1361) fails closed before any conversion is attempted. The conversion call must succeed and report a consistent byte count.
4. The exact bytes handed to `AccessCheck` are validated on a fresh Python-owned buffer: `IsValidSecurityDescriptor`, `SE_SELF_RELATIVE` + `SE_DACL_PRESENT` re-check, and non-null DACL via `GetSecurityDescriptorDacl`. Owner SID allowlist, group SID validity, DACL presence, non-null DACL and the `SE_DACL_PROTECTED` protection invariant are all enforced (worker additionally rejects an invalid/null GROUP SID).
5. `LocalFree(sd_ptr)` happens after the copy and strictly before any `AccessCheck` consumes the bytes; copied bytes are Python-owned and outlive the source pointer. Descriptor memory ownership is therefore explicit across `LocalFree` and `AccessCheck`.
6. The custodian-side `inspect_handle_security_descriptor` had the related defect of copying bytes when the sizing result was zero without proving the source was self-relative; it now uses the same validated helper.

**Regression coverage (`tests/experiments/test_term1_windows_protected_staging.py`):** already-self-relative copy path (no conversion calls), absolute two-step conversion, sizing-call error 1361 and other unexpected errors fail closed before conversion, zero/excessive descriptor length, invalid/inconsistent/lossy descriptors, null/absent DACL on the copy, group-SID validation, copied-bytes-outlive-`LocalFree` lifetime, actual `AccessCheck` results and expected granted masks, and a `@native_win` roundtrip over real Win32 APIs (including root-cause confirmation that `MakeSelfRelativeSD` on a self-relative descriptor returns 1361). Native Windows coverage exercises real security-descriptor APIs; Linux runs the same logic against scripted fakes.

**Selected native pytest count:** F06 left `test_f05_diagnostic_cli_fails_closed_without_windows` (POSIX-only, `non-Windows refusal check only`) collected on Windows and therefore skipped, failing the wrapper's zero-skip gate. F07 deselects it explicitly in `scripts/verify_a1_1_windows_protected_staging.ps1`; the test itself is retained and still runs on Linux. **Expected selected native pytest result: `192 passed`, `4 deselected`, `0 skipped`, `0 failed`, `0 errors`.** Gate statuses unchanged: `A1=INCOMPLETE`, `A2=NOT_RUN`, `A3=NOT_AUTHORIZED`, `B=NOT_AUTHORIZED`.
