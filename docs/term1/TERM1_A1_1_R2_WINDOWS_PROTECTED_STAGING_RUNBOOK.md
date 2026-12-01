# Term 1 A1.1-R2 — Native Windows Two-Account NTFS Protected Staging Runbook

- **Implementation status:** `A1_1_IMPLEMENTATION=IMPLEMENTED_PENDING_CORRECTIONS_AND_NATIVE_VERIFICATION`
- **Native Windows execution in Arena:** `A1_1_NATIVE_WINDOWS_VERIFICATION=PENDING_OWNER_RUN` (`NOT_RUN` in Linux sandbox)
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
3. Selected native security pytest suite (with the 3 POSIX-only non-Windows refusal tests deselected via `-k`) passes `-W error` with **`failures == 0`, `errors == 0`, and `skipped == 0`** (any skipped `@native_win` or symlink test fails the gate).
4. Both `--validate-report-file` and PowerShell report inspection confirm on `D:\cai-a1-synth-lab\a1_1_r2_protected_staging_report.json`:
   - `overall_status == "PASS"`, `mode == "all"`, `summary == {"total_checks": 10, "passed_checks": 10, "failed_checks": 0}`
   - Both `vertical_synthetic_staging` and `integrated_synthetic_bundle_staging` `PASS` with `launched_worker_process_matched_report == true`, `worker_stage_dir_granted_mask_hex == "0x001200a9"`, `worker_stage_file_granted_mask_hex == "0x00120089"`
   - All **13** `positive_controls` `true`, all **15** `mutation_denials` `true`, `protected_object_identities_verified == true`, `expected_security_winerrors_verified == true`, `external_junction_reparse_detected == true`
   - `worker_created_suspended == true`, `worker_job_bound == true`, `worker_job_bound_before_resume == true`, `worker_descendants_cleaned_verified == true`, `active_job_processes_remaining == 0`, `open_handles_remaining == 0`, `run_root_removed_verified == true`, `source_holder_removed_verified == true`
   - All **8** named `adversarial_checks` `PASS` with `refusal_code == expected_code`
   - `joblib_deserialization_invoked == false`, `historical_admission_status == "CLOSED"`, `real_deserialization_status == "CLOSED"`, `marker_provenance_status == "SYNTHETIC_FIXTURE_ONLY_HISTORICAL_UNRESOLVED"`, and zero leaked paths, SIDs, usernames, hostnames, or secrets.
