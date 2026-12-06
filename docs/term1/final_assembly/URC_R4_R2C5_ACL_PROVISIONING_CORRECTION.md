# URC R4-R2C-5 — Native icacls SID Syntax and Ownership Correction

**Checkpoint** R4-R2C-5 · **Branch** `arena/4cda2423-cardioassist-ai`

| Pass | Entry | Code commit |
| --- | --- | --- |
| first — SID prefix, ownership, ordering | `bff459341aabafe22e914718146c7cdc33d66fbc` / tree `fb705b5af8bea8b115f362cb08b4edc86b916142` | `379d961afdfec64a3706fe88d785c4a9f9e683dd` / tree `34eace17385595b0e7141be6cd063338f47b3ad5` |
| **second — argument separator, SID read-back, Phase C ownership (this revision)** | `1a5d6e610908a9d11403d54404ebe193b5ef1e0a` / tree `ac71b7e6164ef05e6a7795a8ae8196c5a1d8cb93` | `d5c9964e10ff32a7732c37802bec2ddd7a6d5055` / tree `e4f621a266d468748156d4f40f9d358aa87b2fdf` |

The R2C-4 pass ended with the custody descriptor finally arriving intact, and every custody
classification reading `PROTECTED`. Phase A then ran far enough to reach its first **write** to
the filesystem and stopped there:

```
OPS_ROOT E:\CAI-URC-Final-02-Private-Ops
No mapping between account names and security IDs was done.
BLOCKER ops_root_acl
PHASE_A_EXIT=2
PRESERVATION_CHECKS=PASS
```

Nothing about that is a custody defect. Reading a descriptor and writing one are different
permissions against different interfaces, and the four defects of the four previous passes were
all on the reading side. This pass is the writing side, and it is bounded to it: no architecture,
no feature, no new capability, no broad regression campaign.

`PRESERVATION_CHECKS=PASS` stands. The partially created root
`E:\CAI-URC-Final-02-Private-Ops` is **preserved and is not an accepted deployment**.

---

## F01 — A numeric SID is not an account name

**Defect.** Phase A passed bare numeric SIDs to `icacls`:

```powershell
& icacls $OpsRoot /inheritance:r /grant:r "S-1-5-18:(OI)(CI)F" "S-1-5-32-544:(OI)(CI)F" ...
& icacls $RuntimeDir /inheritance:r /grant:r "S-1-5-18:(OI)(CI)F" ...
```

`icacls` resolves **every principal that appears in an ACE argument**. With an explicit `*` the
remainder of the token is read as a security identifier; without it `icacls` performs an
*account name* lookup for the literal text `S-1-5-18`. There is no local account with that name,
so the call fails with `No mapping between account names and security IDs was done.` (Win32
1332) and no ACE is written.

**Correction.** Five sites in Phase A and one in Phase C:

```powershell
"*S-1-5-18:(OI)(CI)F"
"*S-1-5-32-544:(OI)(CI)F"
"*${OwnerSid}:(OI)(CI)F"
```

The prefix is applied to **SIDs only**. It is emphatically not applied to account names: `*` on
`COMPUTER\cai-worker` would assert that an account name is a security identifier, which fails
differently and just as hard, on the four role-grant call sites that legitimately carry names.

---

## F02 — Creating an object does not make the caller its owner

**Defect.** The script asserted strict-private custody of objects whose owner it had never set.
Run from an elevated shell — which is how the owner runs it — an object created by the process is
owned by **BUILTIN\Administrators**, not by the account that created it. The DACL comes out
exactly right and the custody assertion then fails for a reason that reads like a permissions
problem when it is an ownership one.

**Correction.** `/setowner` before the DACL, then a **read-back**:

```powershell
& icacls $Path /setowner "*${CustodianSid}"
& icacls $Path /inheritance:r /grant:r "*${CustodianSid}${Inherit}F" ...
if ((Get-Acl -LiteralPath $Path).Owner -ne $CustodianSid) { throw "acl_owner_not_custodian: ..." }
```

`(Get-Acl).Owner` is a SID string, so the comparison involves no name lookup and cannot be
defeated by a localized display name. An assumed owner is the same class of defect as an ACE
that is applied and never verified, which is what the previous four passes were about.

Worth stating plainly: the accepted verifier
(`ai/filesystem_security.evaluate_descriptor_isolation`) treats
`{current_user_sid, S-1-5-18, S-1-5-32-544}` as trusted owners, **so the elevated default would
not have failed the verifier.** The ownership work here is not a workaround for a verifier
complaint. It is the difference between a phase that knows who owns what it created and one that
assumes.

---

## F03 — `(OI)(CI)` is a directory argument

**Defect.** A single argument template was used for both directories and files. `(OI)(CI)` makes
a directory's grants reach the objects created below it; on a **file** `icacls` rejects the
inheritance flags outright.

**Correction.** The inheritance flags are emitted from exactly one place and only when the caller
says the target is a container. The worker token file and the Phase C environment file — both
files — receive `:F` with no flags.

---

## F04 — Phase C used an owner SID it never defined

**Defect.** `Write-RoleEnvironmentFile` read `$OwnerSid` at line 364. Nothing in
`phase-c-launch.ps1` assigned it, and the script runs under `Set-StrictMode -Version Latest`,
where reading an undefined variable is a **terminating error**. The owner had not reached Phase C,
so this had never been hit. It would have failed at the first role's environment file, after every
preceding step had succeeded.

**Correction.** `$OwnerSid` is assigned at script scope, beside the other script-scope state, so
the helper sees it. The existing control
`test_no_deployment_script_reads_a_variable_before_assigning_it` runs over every shipped script
and passes.

---

## F05 — Provisioning must precede consumption

Phase A created the ops root, then its four standard subdirectories, then restricted the root.
Everything created in between inherited nothing useful and was owned by whoever the shell's
token said.

The order is now: **create the root → set its owner and DACL → create anything under it**. The
four subdirectories are protected objects in their own right and are provisioned at creation
rather than left to inherit an ownership that creation does not confer. The historical-deployment
guard still runs before any of it; `test_the_historical_deployments_are_never_targeted_by_an_acl_change`
pins that ordering against the new structure.

---

## Second pass — what Central's review found

The first revision of this document described the right arguments. The code did not emit
them. Central reviewed the published tree rather than the prose and found the gap in both
directions: an argument that was malformed, and a verification that was unreliable.

The first-pass sections F01–F05 stand as the account of the defect class. F06–F10 are the
corrections to *this checkpoint's own* output, and each one is a different failure of the same
kind — a control that said a thing was right without checking the thing.

---

### F06 — The grant template was missing its colon

**Defect.** `acl-provisioning.ps1` built its three grant arguments as:

```powershell
"${OwnerPrincipal}${Inherit}F"
```

with no separator. `icacls` splits an ACE argument at a **colon** into principal and
permission. Without it the entire token is one principal name, and the arguments this emitted
were:

```text
*S-1-5-18(OI)(CI)F
*S-1-5-18F
```

Neither is a SID `icacls` can resolve, so the very command this pass added to fix
`No mapping between account names and security IDs was done.` would have failed with the same
message. The defect survived a full reading because the *values* were written correctly in
every comment, in the preflight's control lines and in this document — everywhere except in the
one string the native call actually received.

**Correction.**

```powershell
"${OwnerPrincipal}:${Inherit}F"
"${SystemPrincipal}:${Inherit}F"
"${AdminsPrincipal}:${Inherit}F"
```

which expand to exactly `*S-1-5-18:(OI)(CI)F` for a directory and `*S-1-5-18:F` for a file.
Phase C's three arguments already carried the colon and were not the source of the failure.

### F07 — The control certified the defect

**Defect.** `test_inheritance_flags_are_emitted_only_for_a_directory` asserted:

```python
assert '"${OwnerPrincipal}${Inherit}F"' in library
```

That is the malformed template, quoted exactly. The control did not merely fail to detect the
missing colon; it **required** it, and would have failed a correct revision. A control that
pins a source fragment is a control that can only ever confirm what was written.

**Correction.** The control now *expands* the templates the way PowerShell would and asserts
the complete argument:

```python
assert [_expand_grant(t, "(OI)(CI)") for t in templates] == [
    f"{owner}:(OI)(CI)F", "*S-1-5-18:(OI)(CI)F", "*S-1-5-32-544:(OI)(CI)F",
]
assert [_expand_grant(t, "") for t in templates] == [
    f"{owner}:F", "*S-1-5-18:F", "*S-1-5-32-544:F",
]
```

and a second control feeds the **published** templates to that same validator and requires it
to reject them, reproducing `*S-1-5-18(OI)(CI)F` and `*S-1-5-18F` as strings that do not split
into a principal and a permission. A sweep over every `/grant:r` argument in every production
script runs the same check, so a new call site cannot reintroduce the colon defect quietly.

### F08 — A display name was compared with a numeric SID

**Defect.** The read-back after `/setowner` was:

```powershell
$ActualOwner = (Get-Acl -LiteralPath $Path).Owner
if ($ActualOwner -ne $CustodianSid) { throw "acl_owner_not_custodian" }
```

`FileSystemSecurity.Owner` is described as a SID string, but the property resolves through
account lookup and **may return an account name** — `COMPUTER\cai-backend` rather than
`S-1-5-21-…`. A name compared against a SID is false on every machine, including a correct
one, so the check would have refused a resource whose ownership was exactly right, and the
refusal would have read as a custody failure.

The comment above it asserted the opposite ("cannot be defeated by a localized display name"),
which is the worst version of this defect: a wrong claim that reads like a considered one.

**Correction.** Explicit SID extraction, in all three places:

```powershell
$ActualOwner = (Get-Acl -LiteralPath $Path).GetOwner(
    [System.Security.Principal.SecurityIdentifier]
).Value
```

`GetOwner(Type)` performs the conversion rather than handing back a cached name, so the
comparison is between two SIDs and needs no account lookup on either side. Applied in
`acl-provisioning.ps1`, `acl-preflight.ps1` and `phase-c-launch.ps1`, with a control that
requires the form and rejects a direct `.Owner`-versus-SID comparison — itself verified against
the published text.

### F09 — Phase C took ownership it did not need to take

**Defect.** The first pass removed Phase C's undefined `$OwnerSid` and then added a
`/setowner` call to the same helper. Phase C runs at **standard** privilege. `/setowner` needs
`SeRestorePrivilege` to assign an object to anyone else, so this required an escalation the
phase's own contract says it does not have — to protect a file the phase had just created, and
therefore already owned.

The narrative said Phase C *validates* ownership. The code *took* it. The two disagreed.

**Correction.** Phase C no longer calls `/setowner`. It reads the owner back as a SID and
refuses anything that is not the custodial account:

| Code | Meaning |
| --- | --- |
| `${RoleName}_env_file_acl_failed` | the grant itself returned non-zero |
| `${RoleName}_env_file_owner_failed` | the owner could not be determined at all |
| `${RoleName}_env_file_owner_not_custodian` | determined, and not this account |

The distinction matters: an environment file left behind by an earlier **elevated** attempt is
owned by `BUILTIN\Administrators`, and a standard-privilege Phase C cannot take it. It now
refuses instead of writing role secrets into an object someone else controls.

### F10 — The expected failure could end the preflight

**Defect.** The negative control is a call that is *supposed* to fail. `icacls` writes its
refusal to stderr; under `ErrorActionPreference = "Stop"` a merged `2>&1` record can terminate
the run, so the probe would die instead of reporting — losing both the exit code and the
diagnostic that make the control evidence.

**Correction.** The preference is softened for that one call and restored in a `finally`
before anything else runs:

```powershell
$PreferenceBeforeControl = $ErrorActionPreference
$ErrorActionPreference = "Continue"
try {
    $BareOutput = (& icacls $ProbeDir /grant:r "S-1-5-18:(OI)(CI)R" 2>&1 | Out-String).Trim()
    $BareExit = $LASTEXITCODE
}
finally {
    $ErrorActionPreference = $PreferenceBeforeControl
}
```

Exactly one assignment of `"Continue"` exists in the file, a control pins it to the negative
control's scope, and real provisioning keeps `Stop`. The positive control is **not** softened;
it is wrapped instead, so an unexpected terminating error becomes a recorded FAIL with its
message rather than a crash. A third outcome is now distinguished:
`bare_numeric_sid_not_executed` means `icacls` never ran, which is not the same as `icacls`
refusing.

---

## One place for the commands

The provisioning commands moved into `acl-provisioning.ps1`, a dot-sourced library alongside the
existing `role-credentials.ps1`. Nothing about the deployment's shape changed: the same three
native arguments, from the same SID, at the same seven Phase A call sites plus the four
subdirectories.

The reason is the preflight. A preflight that re-implements the commands proves that *a* set of
commands works; it does not prove that *the* commands work. `phase-a-prepare.ps1` and
`acl-preflight.ps1` now both dot-source the same file and call the same function, and the
library takes the custodian SID as a **parameter** so it has no dependency on a caller's scope.

The library **throws** on every failure, with its code in the message:

| Code | Meaning |
| --- | --- |
| `acl_custodian_sid_invalid` | the custodian is not a SID |
| `acl_target_missing` | `icacls` would have *created* the object rather than refuse |
| `acl_setowner_failed` | `/setowner` returned non-zero |
| `acl_grant_failed` | `/inheritance:r /grant:r` returned non-zero |
| `acl_owner_not_custodian` | the read-back disagrees with the custodian |

A function that reports failure by return value can be called and the value discarded, and the
phase then continues with a resource nobody secured. Each throw lands in the phase's blockers as
`acl_provisioning_failed` **plus** the site's own blocker (`ops_root_acl`, `runtime_acl`,
`token_acl`, `database_dir_acl`, `source_copy_acl`, `ops_subdir_acl`), so the report says both
what went wrong and where. `acl_library_missing` is checked before the dot-source: a missing
file is a warning in PowerShell, not an error, and every call would then fail as an unknown
command — after the ops root had already been created.

---

## The preflight

`acl-preflight.ps1` is standalone, read-only with respect to the deployment, and safe to run at
any time — including right now, after the failed attempt, without consuming the fresh deployment
identity the next attempt needs.

```
powershell -NoProfile -ExecutionPolicy Bypass `
    -File "E:\CardioAssist-URC-R2C5-d5c9964\delivery\term1-dashboard\windows\acl-preflight.ps1"
```

The preflight does not verify a revision, so it can be run from either checkout; Phase A
verifies the one it runs from, so the Phase A command below names `d5c9964` explicitly.

Optional: `-Python "E:\CardioAssist-Term1-Shell\.venv\Scripts\python.exe"` to choose the
interpreter for the verifier (any Python 3.9+ that can import the repository works), and
`-KeepResources` to leave the probe tree on disk.

Everything it touches lives under a fresh GUID-named directory in `%TEMP%`, and the tree is
deleted on success. It reads no account, no subscription, no source database, no bundle, no HMAC
key and no existing ops root. An existing probe root is **refused**, never reused.

| Probe | What it establishes |
| --- | --- |
| `bare_numeric_sid_rejected` | `icacls … "S-1-5-18:(OI)(CI)R"` returns **non-zero** |
| `bare_numeric_sid_not_executed` | `icacls` did not run at all — not the same refusal |
| `asterisk_numeric_sid_accepted` | `icacls … "*S-1-5-18:(OI)(CI)R"` returns zero |
| `provision_directory` | the library provisions a directory with `(OI)(CI)` |
| `directory_owner_is_custodian` | the owner read back is the caller's SID |
| `directory_dacl_accepted_verifier` | `probes\check_ops_root_policy.py` → `OPS_ROOT_POLICY=PRIVATE` |
| `provision_file` | the library provisions a file with no inheritance flags |
| `file_owner_is_custodian` | the file's owner read back is the caller's SID |
| `file_has_no_inheritance_flags` | every ACE on the file has `None/None` |
| `file_dacl_classified_protected` | `describe_acl.py` → `classify_acl.py` → `PROTECTED` |
| `non_sid_custodian_refused` | a non-SID custodian is refused, with its code |
| `missing_target_refused` | a path that does not exist is refused, never created |

The first row is the one that matters. A positive control that would have passed anyway proves
nothing; the preflight issues the **bare** form and requires it to fail, which is how the
correction is shown to rest on how `icacls` actually parses principals rather than on how it is
assumed to.

Output ends with:

```
ACL_PREFLIGHT_RESULT=PASS | FAIL | REFUSED
ACL_PREFLIGHT_EXIT=0 | 1 | 2
```

Exit 0 means every probe passed. Exit 1 means at least one did not, and the tree is left in place
with its path printed. Exit 2 means a precondition was missing — reported, not assumed.

The DACL is judged by the **accepted verifier** for the directory and by the accepted descriptor
reader plus classifier for the file, not by this script's own opinion. Native exit codes are
checked after every `icacls` call.

---

## Focused controls

`test_urc_r4_r2c5_acl_provisioning_syntax.py` — **26 passed**. Five properties, one per
requirement:

| Property | Control |
| --- | --- |
| numeric SID formatting | every `icacls` principal that resolves to a numeric SID is starred; no principal that does not is |
| argument composition | every `/grant:r` argument in every production script **expands** to `principal:flags permission`; the published templates are fed to the same validator and rejected |
| file versus directory | `(OI)(CI)` is decided in one place, from `-Container`; the token and env-file sites are files |
| explicit ownership | `/setowner` precedes the DACL; the read-back is a SID comparison, not a name comparison; every refusal names its resource |
| fully qualified names | role grants carry `${Account}` verbatim and are never starred; nothing rewrites an account |
| non-zero native exit | both library `icacls` calls are followed by an exit-code check; the preflight's verdict is computed from recorded failures; the softened scope is one call and is restored in a `finally` |

Plus the preflight's own blast radius: it references no `E:\` path, no account name, no database
and no existing ops root; it dot-sources the same library Phase A does; and Phase A never
depends on it.

Three existing controls were **updated**, not weakened, because the construct they pinned moved:

| Control | Change |
| --- | --- |
| `test_the_historical_deployments_are_never_targeted_by_an_acl_change` | the guard must precede the ACL library load, since that is now where an ACL change becomes reachable |
| `test_membership_is_established_before_the_phase_decides` | the same ordering, anchored on the first `Set-PrivateResourceAcl -Path $OpsRoot` |
| `test_every_helper_a_phase_calls_is_defined_somewhere_it_loads` | `Get-Acl` added to the framework set: Phase C reads the owner back off the file it created |
| `test_every_script_refuses_to_continue_after_a_failure` | `Stop-Preflight` added to the guard names; it prints the failure and ends the run with a non-zero code |

**Rejection demonstrated against the published tree.** The validators were run over the
actual bytes of `1a5d6e6`, not over a paraphrase:

```
F01  '*S-1-5-18(OI)(CI)F'  matches principal:permission = False
     '*S-1-5-18F'          matches principal:permission = False
F02  acl-provisioning.ps1  GetOwner(SID)=False -> control fails
     acl-preflight.ps1     GetOwner(SID)=False -> control fails
     phase-c-launch.ps1    GetOwner(SID)=False, direct .Owner-vs-SID=True -> control fails
F04  phase-c-launch.ps1    invokes /setowner = True
REJECTION_DEMONSTRATED=YES
```

**Results.** The nine directly affected suites: **329 passed, 10 skipped**. All ten `*.ps1`
files parse under the real PowerShell grammar. The skips are Windows-only tests and skip at
the entry revision too. Only the focused affected controls were run, per the mandate.

`COMMAND_CONTRACT=PASS supplied=19 mandatory=12` for the Phase A command below.

No full regression campaign was run.

---

## Preserved

Nothing was deleted, renamed or rewritten outside the four files this correction touches.

- `E:\CAI-URC-Final-02-Private\urc.sqlite3` — the verified private source, SHA256
  `355893F60960092DDCAA50388597E7714CE56A822A972608C1F690E280988C9C`. Untouched.
- `E:\CAI-URC-Final-02-Private-Ops` — the partially created root from the failed attempt.
  **Preserved. Not deleted, not overwritten, not reused, and not an accepted deployment.**
- The original database, the original model, the HMAC key, the local accounts and their
  passwords, the historical deployment ACLs and the installed Git ACLs. `ORIGINAL_MODEL_MODIFIED=NO`,
  `ORIGINAL_DATABASE_MODIFIED=NO`, `ACCOUNT_PASSWORDS_MODIFIED=NO`, `HISTORICAL_ACLS_MODIFIED=NO`.

No Windows-wide user right, group policy or historical ACL was modified. No mandatory isolation
control was disabled. The worker-access probe resource, the negative control and every custody
assertion are unchanged.

---

## Next Phase A attempt

Phase A derives its ops root from the work root:

```powershell
$OpsRoot = Join-Path (Split-Path $WorkRoot -Parent) ((Split-Path $WorkRoot -Leaf) + "-Ops")
```

so a fresh deployment identity means a fresh **work root**. Leave `E:\CAI-URC-Final-02-Private`
and `E:\CAI-URC-Final-02-Private-Ops` exactly as they are.

```powershell
# 1. Fresh identity. Copy the verified source; do not move it.
New-Item -ItemType Directory -Path "E:\CAI-URC-Final-03-Private" | Out-Null
Copy-Item "E:\CAI-URC-Final-02-Private\urc.sqlite3" "E:\CAI-URC-Final-03-Private\urc.sqlite3"

# 2. The copy must hash to the same artifact Phase A will check.
(Get-FileHash "E:\CAI-URC-Final-03-Private\urc.sqlite3" -Algorithm SHA256).Hash
# expect 355893F60960092DDCAA50388597E7714CE56A822A972608C1F690E280988C9C
```

```powershell
$C = "E:\CardioAssist-URC-R2C5-d5c9964\delivery\term1-dashboard\windows\phase-a-prepare.ps1"

& $C `
    -RepoRoot                "E:\CardioAssist-URC-R2C5-d5c9964" `
    -WorkRoot                "E:\CAI-URC-Final-03-Private" `
    -PreparedDatabase        "E:\CAI-URC-Final-03-Private\urc.sqlite3" `
    -ExpectedDatabaseSha256  "355893F60960092DDCAA50388597E7714CE56A822A972608C1F690E280988C9C" `
    -ApprovedCommit          "d5c9964e10ff32a7732c37802bec2ddd7a6d5055" `
    -ApprovedTree            "e4f621a266d468748156d4f40f9d358aa87b2fdf" `
    -BackendPython           "E:\CardioAssist-Term1-Shell\.venv\Scripts\python.exe" `
    -OcrPython               "E:\CardioAssist-Term1-Prototype\.venv\Scripts\python.exe" `
    -WorkerPython            "E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe" `
    -BundleRoot              "E:\CardioAssist_AI_GitHub_Starter\data\experiments\cai_real_cleveland_d047_20261027T070610Z_deffa577" `
    -Tesseract               "C:\Program Files\Tesseract-OCR\tesseract.exe" `
    -BackendAccount          "$env:COMPUTERNAME\cai-backend" `
    -OcrAccount              "$env:COMPUTERNAME\cai-ocr" `
    -WorkerAccount           "$env:COMPUTERNAME\cai-a1-stage-worker" `
    -HmacKeyDir              "$env:LOCALAPPDATA\CardioAssistAI" `
    -HmacKeyFile             "$env:LOCALAPPDATA\CardioAssistAI\local_bundle_hmac_v1.key" `
    -PreparedStageApplied
```

The account identities are **fully qualified**: `$env:COMPUTERNAME\name`, never `.\name`.
Phase A passes each one to `icacls` exactly as supplied — it neither qualifies nor stars them.

`-BundleRoot` is the previously authenticated original artifact, as corrected in R2C-4.

Validated by the repository's own checker, not by inspection:

```
$ python delivery/term1-dashboard/windows/deployment_contract.py `
    --check-command phase-a-prepare.ps1 `
    --supplied "RepoRoot,WorkRoot,PreparedDatabase,ExpectedDatabaseSha256,ApprovedCommit,ApprovedTree,BackendPython,OcrPython,WorkerPython,BundleRoot,Tesseract,BackendAccount,OcrAccount,WorkerAccount,DashboardAccount,DashboardPython,HmacKeyDir,HmacKeyFile,PreparedStageApplied"
COMMAND_CONTRACT=PASS supplied=19 mandatory=12
```

**Run the preflight first.** `acl-preflight.ps1` takes under a minute and answers, before Phase A
creates anything, the exact question the failed run could not: does this shell's `icacls` accept
the arguments this script emits, and does the resulting object end up owned by this account.

Expected Phase A output at the previous failure point:

```
OPS_ROOT E:\CAI-URC-Final-03-Private-Ops
```

Provisioning is silent on success — the library returns a line and the phase discards it, because
a phase that prints a per-resource "secured" line invites reading the print as the evidence. What
to look for is the **absence** of `BLOCKER acl_provisioning_failed` and of `BLOCKER ops_root_acl`,
`ops_subdir_acl`, `runtime_acl`, `token_acl`, `database_dir_acl` and `source_copy_acl` in the
verdict. If one appears, its blocker text carries the library's causal code and the resource
label, and no custody claim is made after it.

---

## Status

| Limit | Value |
| --- | --- |
| `WINDOWS_NATIVE_CUSTODY_CLASSIFICATION` | `PASS_OWNER_REPORTED` |
| `WINDOWS_NATIVE_ACL_PROVISIONING` | `OWNER_LOCAL_REQUIRED` |
| `WINDOWS_NATIVE_ACCEPTANCE` | `OWNER_LOCAL_REQUIRED` |
| `ACL_SID_ARGUMENT_FORM` | `ASTERISK` (SIDs only; account names never prefixed) |
| `ACL_ARGUMENT_SEPARATOR` | `COLON` (`principal:flags permission`, checked expanded) |
| `ACL_OWNER_READBACK` | `GetOwner(SecurityIdentifier).Value` (never the `.Owner` name) |
| `PHASE_C_OWNERSHIP` | `VALIDATED` (no `/setowner`; standard privilege) |
| `ACL_PREFLIGHT_ERROR_SCOPE` | `NEGATIVE_CONTROL_ONLY` (restored in `finally`) |
| `ACL_OWNER_SOURCE` | `EXPLICIT_SETOWNER_READ_BACK` (never assumed) |
| `ACL_INHERITANCE_FLAGS` | `DIRECTORY_ONLY` (from `-Container`) |
| `ACL_PROVISIONING_SITES` | `7` call sites in Phase A (10 objects), `1` in Phase C |
| `ACL_PROVISIONING_LOCATION` | `acl-provisioning.ps1` (shared by Phase A and the preflight) |
| `ACL_PREFLIGHT` | `acl-preflight.ps1` — disposable resources, accepted verifier |
| `ORIGINAL_MODEL_MODIFIED` | `NO` |
| `ORIGINAL_DATABASE_MODIFIED` | `NO` |
| `PRESERVED_SOURCE_DATABASE_MODIFIED` | `NO` |
| `FAILED_OPS_ROOT_REUSED` | `NO` — `E:\CAI-URC-Final-02-Private-Ops` preserved |
| `ORIGINAL_KEY_REGENERATED` | `NO` |
| `ACCOUNT_PASSWORDS_MODIFIED` | `NO` |
| `HISTORICAL_ACLS_MODIFIED` | `NO` |
| `CLINICAL_USE` | `NOT_AUTHORIZED` |
| `MERGE` | `HOLD` |

Publication is ordinary fast-forward. No force, no amend, no rebase of published history. This
checkpoint stops for Central review. The next step is the preflight and then the Phase A attempt
on the owner's host — not further engineering.
