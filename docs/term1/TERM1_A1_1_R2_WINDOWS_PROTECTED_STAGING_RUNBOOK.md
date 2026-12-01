# Term 1 A1.1-R2 — Native Windows Two-Account NTFS Protected Staging Runbook

- **Implementation status:** `A1_1_IMPLEMENTATION=IMPLEMENTED_PENDING_OWNER_VERIFICATION`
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

## 2. Protected-Staging Lifecycle Implemented

1. **Token & Identity Verification (`windows_stage_security.py`):**
   - Custodian inspects its own process token (`GetCurrentProcess` -> `OpenProcessToken` -> `GetTokenInformation` across `TokenUser`, `TokenGroups`, `TokenPrivileges`, `TokenElevation`, `TokenIntegrityLevel`) and logs on the restricted worker account (`LogonUserW`) solely in memory to inspect the actual worker primary token.
   - Fails closed if custodian SID == worker SID, if either identity matches `cai-backend`/`cai-ocr`/built-in admin/service SIDs, or if the worker token is elevated, belongs to `BUILTIN\Administrators`, has integrity RID `>= 0x3000` (High/System), or holds any of the 11 dangerous privileges (`SeTakeOwnershipPrivilege`, `SeRestorePrivilege`, `SeBackupPrivilege`, `SeSecurityPrivilege`, `SeDebugPrivilege`, `SeTcbPrivilege`, `SeCreateTokenPrivilege`, `SeAssignPrimaryTokenPrivilege`, `SeLoadDriverPrivilege`, `SeManageVolumePrivilege`, `SeRelabelPrivilege`) even in disabled state.
2. **Fresh Protected NTFS Creation & Exclusive Population (`windows_protected_staging.py`):**
   - Verifies fixed local NTFS volume (`FILE_PERSISTENT_ACLS`) and verifies every ancestor from drive root to `workspace_parent` is free of symlinks, junctions, mount points (`FILE_ATTRIBUTE_REPARSE_POINT`), and cross-volume transitions.
   - Creates `run_root`, `custodian_private`, `trusted_stage_parent`, and `stage_dir` fresh via `CreateDirectoryW` with explicit `SECURITY_ATTRIBUTES` carrying `D:PAI(...)` (`SE_DACL_PROTECTED` active from object birth; never `mkdir` followed by `icacls`).
   - `stage_dir` is created **custodian-only** (`D:PAI(A;;FA;;;<CustodianSID>)(A;;FA;;;SY)(A;;FA;;;BA)`) so the restricted worker has zero access while files are written.
   - Each synthetic file is created exclusively (`CREATE_NEW | FILE_FLAG_OPEN_REPARSE_POINT`, `dwShareMode=0`), verified single-link/non-reparse (`nNumberOfLinks == 1`), written, flushed (`FlushFileBuffers`), sealed on the open handle to read-only worker access (`FR`, `0x00120089`) + `FILE_ATTRIBUTE_READONLY`, closed, and immediately re-pinned by Custodian with `dwShareMode=FILE_SHARE_READ` (rejecting any pre-existing writer/deleter handle and blocking subsequent write/delete/rename opens).
3. **Handle-Bound Sealing & Dual `AccessCheck`:**
   - Custodian seals `stage_dir` on an open directory handle (`D:PAI` granting worker `FRFX` = `0x001200a9` only) while maintaining continuous `FILE_SHARE_READ` handle pinning across `run_root`, `trusted_stage_parent`, `stage_dir`, and all staged files.
   - Custodian inspects handle-bound security descriptors (`GetSecurityInfo(handle, SE_FILE_OBJECT, OWNER | GROUP | DACL)`) and executes Win32 `AccessCheck` against an identification-level duplicate of the actual worker token on `trusted_stage_parent`, `stage_dir`, and every staged file, asserting exact read-only granted masks (`0x001200a9` dir, `0x00120089` file) and zero mutation bits.
4. **Cross-Process Restricted Worker Probe (`windows_stage_worker_probe.py`):**
   - Custodian launches an isolated `python.exe -I -B` child process under the restricted worker identity via `CreateProcessWithLogonW`, bound to a kill-on-close Win32 Job Object (`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`), with scrubbed environment variables and `cwd` outside the stage.
   - Inside the live worker process, the probe inspects its own live process token, verifies handle-bound SDs and live `AccessCheck` against its own token, reads all permitted staged files (verifying exact SHA-256 digests, sizes, single-link counts, and non-reparse attributes), and executes **15 live adversarial mutation probes**, confirming every single attempt is denied by the NTFS kernel:
     1. `deny_write_staged_file` (`GENERIC_WRITE` / `FILE_WRITE_DATA`)
     2. `deny_append_staged_file` (`FILE_APPEND_DATA`)
     3. `deny_write_attributes_staged_file` (`FILE_WRITE_ATTRIBUTES`)
     4. `deny_create_extra_file` (`CREATE_NEW` inside `stage_dir`)
     5. `deny_create_subdirectory` (`CreateDirectoryW` inside `stage_dir`)
     6. `deny_insert_quarantine_marker` (attempting to plant `QUARANTINED_DO_NOT_TRUST.json` in `stage_dir`)
     7. `deny_delete_staged_file` (`DeleteFileW` and `CreateFileW(DELETE)`)
     8. `deny_rename_staged_file` (`MoveFileExW` inside and out of `stage_dir`)
     9. `deny_replace_stage_or_ancestor` (`MoveFileExW` / `RemoveDirectoryW` on `stage_dir` and `trusted_stage_parent`)
     10. `deny_modify_dacl` (`WRITE_DAC` / `SetSecurityInfo`)
     11. `deny_modify_owner` (`WRITE_OWNER` / `LookupPrivilegeValueW` takeover check)
     12. `deny_hardlink_inside_stage` (`CreateHardLinkW` inside `stage_dir`)
     13. `deny_hardlink_external_scratch` (`CreateHardLinkW` from `worker_scratch_dir` to a staged file)
     14. `deny_junction_or_reparse_substitution` (`FSCTL_SET_REPARSE_POINT` on `stage_dir`, junction overwrite onto `stage_dir`, and `FILE_ATTRIBUTE_REPARSE_POINT` detection on an external worker-scratch junction)
     15. `deny_read_custodian_private_root` (`custodian_private` directory & secret probe read denial)
5. **Integrated Synthetic Bundle Workflow (`WindowsBundleCapture` + `verify_captured_bytes` + `verify_source_and_stage`):**
   - Builds a fabricated synthetic 8-file D-047-shaped accepted bundle with an ephemeral random 32-byte synthetic HMAC key inside a custodian-only source tree (`MOCK_SYNTHETIC` only).
   - Captures and authenticates the 8 source files via `WindowsBundleCapture.capture_and_verify` (`verify_captured_bytes`), copies exact verified bytes into a fresh protected NTFS stage, runs the full cross-process restricted worker probe while `joblib.load` is blocked by runtime guard, and verifies `verify_source_and_stage` both before and after worker execution.
   - `POST_RUN_ACCEPTANCE.json` unsigned digest is bound strictly to the synthetic fixture (`MARKER_PROVENANCE_STATUS="SYNTHETIC_FIXTURE_ONLY_HISTORICAL_UNRESOLVED"`).
6. **Custodian Post-Worker Verification & Safe Cleanup:**
   - Custodian re-reads every pinned handle from offset 0, re-verifies SHA-256 digests, `(volume_serial, file_index_high, file_index_low)`, `nNumberOfLinks == 1`, directory inventory, and handle-bound security descriptors, closes all handles in `finally`, removes disposable trees without following junctions/symlinks (`safe_remove_disposable_tree`), and reseals any locked surviving path to custodian-only (`D:PAI` revoking worker ACEs) on cleanup fault.

---

## 3. Owner-Local Windows Prerequisites & One-Time Disposable Test Account Setup

Run on an isolated local Windows 10/11 NTFS workstation:
1. Ensure a **machine-wide** Python 3.11/3.12 installation (e.g. `C:\Program Files\Python312\python.exe`, readable by `BUILTIN\Users`) is used to create `.venv-ai-worker` from `research/experiments/requirements.txt` (do **not** install `openpyxl` in `.venv-ai-worker`).
2. Ensure the Windows `seclogon` ("Secondary Logon") service is not disabled (`StartupType` Manual or Automatic) so `CreateProcessWithLogonW` can launch the cross-process worker.
3. Create a dedicated local NTFS parent folder **outside the repository and outside `%USERPROFILE%`** (so the non-admin worker can traverse to the disposable run directory) and a **dedicated disposable local standard user** (`cai-a1-stage-worker`) from an elevated PowerShell prompt once before switching back to your non-admin custodian prompt:

```powershell
# One-time setup in an elevated PowerShell prompt (NEVER touch cai-backend or cai-ocr):
New-Item -ItemType Directory -Path 'D:\cai-a1-synth-lab' -Force | Out-Null
icacls 'D:\cai-a1-synth-lab' /inheritance:r /grant:r "*S-1-5-18:(OI)(CI)F" "*S-1-5-32-544:(OI)(CI)F" "${env:USERDOMAIN}\${env:USERNAME}:(OI)(CI)M" "*S-1-5-32-545:(RX)"

$WorkerPw = Read-Host -AsSecureString 'Enter strong disposable password for local standard user cai-a1-stage-worker'
New-LocalUser -Name 'cai-a1-stage-worker' -Password $WorkerPw -AccountNeverExpires:$false -UserMayNotChangePassword:$true -Description 'Disposable non-admin A1.1-R2 synthetic staging probe user'
Add-LocalGroupMember -Group 'Users' -Member 'cai-a1-stage-worker'
# Verify NOT in Administrators:
if ((Get-LocalGroupMember -Group 'Administrators').SID -contains (Get-LocalUser -Name 'cai-a1-stage-worker').SID) {
    throw 'ABORT: cai-a1-stage-worker must NOT be a member of Administrators'
}
```

---

## 4. Owner-Local Native Execution Commands (Non-Admin Custodian Console)

Open a **normal non-elevated PowerShell 5.1+ prompt** logged in as the custodian user (distinct from `cai-a1-stage-worker`), `cd` to the clean repository root at the exact reviewed commit/tree, and run:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/verify_a1_1_windows_protected_staging.ps1 `
    -ExpectedSha <REVIEWED_40_HEX_COMMIT_SHA> `
    -ExpectedTree <REVIEWED_40_HEX_TREE_SHA> `
    -WorkspaceParent 'D:\cai-a1-synth-lab' `
    -WorkerAccount '.\cai-a1-stage-worker'
```

When prompted on the console (`Password for restricted disposable worker '.\cai-a1-stage-worker':`), enter the disposable worker password interactively. It is read without echo, never passed on any command line or environment variable, never logged or written to disk, and zeroed in memory immediately after `LogonUserW` and `CreateProcessWithLogonW`.

### Optional Post-Verification Teardown of Disposable Test User
```powershell
# Optional cleanup in elevated PowerShell after collecting sanitized report:
Remove-LocalUser -Name 'cai-a1-stage-worker'
Remove-Item -LiteralPath 'D:\cai-a1-synth-lab\a1_1_r2_protected_staging_report.json' -Force -ErrorAction SilentlyContinue
```

---

## 5. Exact Pass / Fail Criteria

Native verification passes **only** if all of the following hold simultaneously:
1. `scripts/verify_a1_1_windows_protected_staging.ps1` exits `0` with clean `git status --porcelain --untracked-files=all` before and after execution.
2. Native `pytest -q -rs -W error` passes with **zero** failed tests and **zero** skipped `@native_win` tests (only `test_non_windows_entrypoints_fail_closed` is expected to skip on Windows).
3. Sanitized JSON report `D:\cai-a1-synth-lab\a1_1_r2_protected_staging_report.json` (`schema_version == "cardioassist.a1_1_r2.protected_staging_report/v1"`) records:
   - `overall_status == "PASS"`
   - `summary == {"total_checks": 10, "passed_checks": 10, "failed_checks": 0}` (`vertical_synthetic_staging` PASS + `integrated_synthetic_bundle_staging` PASS + all 8 `adversarial_checks` PASS)
   - `worker_stage_dir_granted_mask_hex == "0x001200a9"` and `worker_stage_file_granted_mask_hex == "0x00120089"`
   - All 15 `worker_probe.mutation_denials` entries `true` and `external_junction_reparse_detected == true`
   - `open_handles_remaining == 0`, `run_root_removed_verified == true`, `source_holder_removed_verified == true`
   - `joblib_deserialization_invoked == false`, `historical_admission_status == "CLOSED"`, `real_deserialization_status == "CLOSED"`, `marker_provenance_status == "SYNTHETIC_FIXTURE_ONLY_HISTORICAL_UNRESOLVED"`
   - Zero local filesystem paths, domain SIDs, usernames, hostnames, or secrets in the report.
