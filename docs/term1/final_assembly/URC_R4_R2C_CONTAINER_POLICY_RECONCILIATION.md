# URC R4-R2C — Final Native Container Policy Reconciliation

**Checkpoint** R4-R2C (third pass) · **Branch** `arena/4cda2423-cardioassist-ai`
**Entry** `1bdffe8ce2d45851cdcc04eb40cd577f572be482` / tree `b8b0a7dcfc2ad01dab07937e2bd4528555b27ef8`
**Code commit** `b2a8258ae1d1f0803f301f4e6e5d7f36cf153a52` / tree `4f1e724c7dc3853dafda44ee53795cb8e5413eb1`

The four previous corrections are preserved. This resolves the one item left as an owner
decision, and reverses one change that should not have been made.

---

## 1. The container contradiction, judged on Windows semantics

### What the previous revision claimed

That the strict-private ops root makes every role-readable object beneath it unreachable,
and that `check_ops_root_policy.py` and `verify_role_layout.py` therefore cannot both pass.

### Why that conclusion was not supportable

It was drawn from DACL arithmetic. DACL arithmetic cannot answer this question.

Microsoft documents `SeChangeNotifyPrivilege` ("Bypass traverse checking") as determining
which accounts may "navigate an object path in the NTFS file system ... without being
checked for the Traverse Folder special access permission", while stating it "doesn't allow
the user to list the contents of a folder. It only allows the user to traverse folders to
access permitted files or subfolders." Everyone and Users hold it by default on a client
computer.

The check is made by the I/O manager during `IRP_MJ_CREATE`: the file system tests
`TOKEN_HAS_TRAVERSE_PRIVILEGE` in the access state and **skips the per-directory traverse
check entirely**. No user-mode `AccessCheck` against an intermediate directory models that
step, so no amount of DACL evaluation can settle it.

### What changed

Three authorities are now separate, where they were previously collapsed into one verdict:

| Question | Source | Reported as |
| --- | --- | --- |
| Does the ancestor's **DACL** grant it? | `ntfs_effective_access` | `EXPLICIT_TRAVERSE` |
| Does the role's **token** hold the right? | `LsaEnumerateAccountRights` | `TRAVERSE_BY_PRIVILEGE` |
| Can the role **actually open** the descendant? | native `CreateFileW` | the probe's verdict |

A missing `FILE_TRAVERSE` is no longer recorded as a failure. It is **evidence**, paired
with the privilege. Three states are distinguished:

- `NO_TRAVERSE_NO_PRIVILEGE` — neither authority permits descent: a genuine failure.
- `TRAVERSE_UNDETERMINED` — the privilege could not be read. Kept in its own `unproven`
  list, neither pass nor failure, because it leads to the **opposite** conclusion from "the
  role does not hold the right".

`token_holds_privilege` returns `None` for "not determinable", never `False`. On a host with
no local security policy it answers `None`; the caller maps the error to `None`.

### The native control

`probe_container_traversal.py`, wired into Phase A as a **mandatory** step:

- `LogonUserW` for the role's real account, via the accepted `logon_worker_token_for_inspection`.
- A duplicate at **`SecurityImpersonation`** — the accepted `AccessCheck` path uses
  `Identification`, which is correct for `AccessCheck` and insufficient for file access.
- `ImpersonateLoggedOnUser`, then real `CreateFileW` / `FindFirstFileW`.
- The authorized descendant (the role's own protected interpreter) must **OPEN**.
- Container **listing must be DENIED** — the right does not grant it.
- Every mutation of the protected target — read, write, append, delete, `WRITE_DAC`,
  `WRITE_OWNER` — must be **DENIED**. Traversal is never treated as authority.
- Exit `3` (`NOT_RUN`, non-Windows) is a **blocker** in Phase A, never a pass.

The decision function is driven on POSIX with stubbed Win32 results: the correct case exits
0, and each of "descendant unreachable", "listing allowed", "mutation allowed" refuses with
exit 2.

### The historical verifier and the private ops root are preserved

`ai/filesystem_security.py` is **byte-identical** to the entry revision — asserted against
git history in a control, not claimed in prose. The private ops root is preserved, so the
separately scoped alternative was **not** needed and was not taken.

---

## 2. The owner's Git installation is no longer modified

The previous revision called `Grant-RoleAccess` on the installed Git directory and
executable. An additive ACE is still an ACL modification, and that installation is not this
deployment's to change — the same rule that already protects the bundle, the key and the
historical interpreters.

Phase A now **verifies** read-and-execute for `BUILTIN\Users` via `Get-Acl` and records
`GIT_INSTALLATION_MODIFIED=NO (verified in place; no ACE applied by this phase)`. A negative
result is a blocker, `git_not_executable_by_restricted_roles`, naming the deployment-owned
copy alternative rather than silently granting. `CAI_GIT_EXECUTABLE` and the path-scoped
`safe.directory` handling are preserved unchanged.

---

## 3. Native parser check

`check-script-parses-native.ps1` parses every script with
`[System.Management.Automation.Language.Parser]::ParseFile(...)` — the engine's own entry
point — and reports line, column and message per error.

**Why it is needed, demonstrated rather than asserted.** Executed here, the independent
grammar *accepts* a duplicate hashtable key that PowerShell rejects at parse time:

```
tree-sitter parse error on duplicate key: False
=> an independent grammar CAN accept what PowerShell rejects at parse time
```

**I could not run the native check in Arena.** No .NET runtime is obtainable (apt install
requires root; the dotnet install script and every PowerShell release-binary host are
blocked or redirect to a blocked CDN), and `pythonnet` reports
`Failed to create a default .NET runtime`. Every alternative grammar is an independent
implementation and would misrepresent the evidence. So this is reported as
`OWNER_LOCAL_REQUIRED`, with the executable local control supplied.

---

## Verification

**11 controls added; 10 of them fail against the pre-correction revision.**

| Suite | Result |
| --- | --- |
| R2C controls + R2 cross-phase + windows scripts + owner-native + keys CLI + restricted worker + attestation | **314 passed** |
| `tests/backend/c3` (full) | **793 passed**, 14 skipped |
| `tests/backend/c3/test_urc_operational_commands.py` at committed state | **29 passed** |
| All 8 scripts, independent grammar | parse OK |
| Duplicate-key scan, all scripts | 0 |

**Honest limits.** No PowerShell executed here. No native Windows call executed here —
`WINDOWS_NATIVE_ACCEPTANCE=OWNER_LOCAL_REQUIRED`. The `probe_container_traversal.py`
decision logic is executed on POSIX with stubbed Win32 results; the Win32 calls themselves
are unexecuted. No kernel `AccessCheck` ran; the ACE evaluator remains supplemental.

---

## Owner commands

### Step 1 — native parser check (run first, elevated or not)

```
& "E:\CardioAssist-URC-R2C3-b2a8258\delivery\term1-dashboard\windows\check-script-parses-native.ps1" -Detailed
```

Expected: `NATIVE_PARSE=PASS files=8`, exit 0. Any `PARSE_FAILED` line gives the exact
line and column, and exit 2.

### Step 2 — Phase A (elevated)

Checkout `E:\CardioAssist-URC-R2C3-b2a8258` at
`b2a8258ae1d1f0803f301f4e6e5d7f36cf153a52` / tree `4f1e724c7dc3853dafda44ee53795cb8e5413eb1`.

```
$C = "E:\CardioAssist-URC-R2C3-b2a8258\delivery\term1-dashboard\windows\phase-a-prepare.ps1"

& $C `
    -RepoRoot                "E:\CardioAssist-URC-R2C3-b2a8258" `
    -WorkRoot                "E:\CAI-URC-Final-01" `
    -PreparedDatabase        "E:\CAI-URC-Final-01\urc.sqlite3" `
    -ExpectedDatabaseSha256  "355893F60960092DDCAA50388597E7714CE56A822A972608C1F690E280988C9C" `
    -ApprovedCommit          "b2a8258ae1d1f0803f301f4e6e5d7f36cf153a52" `
    -ApprovedTree            "4f1e724c7dc3853dafda44ee53795cb8e5413eb1" `
    -BackendPython           "E:\CardioAssist-Term1-Shell\.venv\Scripts\python.exe" `
    -OcrPython               "E:\CardioAssist-Term1-Prototype\.venv\Scripts\python.exe" `
    -WorkerPython            "E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe" `
    -BundleRoot              "E:\CAI-URC-Final-01\cai_real_cleveland_d047_20261027T070610Z_deffa577" `
    -Tesseract               "C:\Program Files\Tesseract-OCR\tesseract.exe" `
    -BackendAccount          ".\cai-backend" `
    -OcrAccount              ".\cai-ocr" `
    -WorkerAccount           ".\cai-a1-stage-worker" `
    -HmacKeyDir              "$env:LOCALAPPDATA\CardioAssistAI" `
    -HmacKeyFile             "$env:LOCALAPPDATA\CardioAssistAI\local_bundle_hmac_v1.key" `
    -PreparedStageApplied
```

Validated by the repository's own checker:

```
$ python delivery/term1-dashboard/windows/deployment_contract.py `
    --check-command phase-a-prepare.ps1 `
    --supplied "RepoRoot,WorkRoot,PreparedDatabase,ExpectedDatabaseSha256,ApprovedCommit,ApprovedTree,BackendPython,OcrPython,WorkerPython,BundleRoot,Tesseract,BackendAccount,OcrAccount,WorkerAccount,HmacKeyDir,HmacKeyFile,PreparedStageApplied" `
    --ops-root "E:\CAI-URC-Final-01" --repo-root "E:\CardioAssist-URC-R2C3-b2a8258"
COMMAND_CONTRACT=PASS supplied=17 mandatory=12
```

`-DashboardAccount` is deliberately omitted: that role is not provisioned, and its absence
is recorded as deferred rather than failed.

**Phase A prompts for the worker account password twice** — once for the kernel
effective-access probe, once for the container-traversal control. Both read it with
`getpass` into a wiped buffer. It is never written to a file, an environment variable, a log
line or the report.

**Expected outcome:** `PREPARATION_VERDICT=PASS`, `EXECUTION_READINESS=NOT_ISSUED`,
`CONTAINER_TRAVERSAL=PASS`, `TRAVERSAL_IS_NOT_AUTHORITY=ESTABLISHED`,
`GIT_INSTALLATION_MODIFIED=NO`. The ops-root conflict is **resolved**, not reported.

---

## Status

| Limit | Value |
| --- | --- |
| `WINDOWS_NATIVE_ACCEPTANCE` | `OWNER_LOCAL_REQUIRED` |
| `ORIGINAL_MODEL_MODIFIED` | `NO` |
| `ORIGINAL_KEY_REGENERATED` | `NO` |
| `OWNER_DATABASE_MODIFIED` | `NO` |
| `HISTORICAL_ACLS_MODIFIED` | `NO` |
| `CLINICAL_USE` | `NOT_AUTHORIZED` |
| `MERGE` | `HOLD` |

Publication is ordinary fast-forward. No force, no amend, no rebase.
