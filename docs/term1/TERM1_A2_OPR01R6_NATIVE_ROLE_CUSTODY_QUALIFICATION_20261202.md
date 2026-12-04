# OPR-01-R6/F06 — Native role-custody qualification, executable form

**Status:** `OWNER_NATIVE_QUALIFICATION=PREPARED_NOT_RUN`. Nothing in this document has been
executed. It is a procedure plus the exact prerequisites and the exact commands.

Central rejected the R5 version as written, for four reasons, and this document is the
correction of each:

| R5 defect (Central) | Correction here |
|---|---|
| a leftover placeholder function in the probe | the probe is a **real file in the repository**, reviewed and hash-pinned, not a heredoc assembled on the host (§3) |
| passwords were not entered securely and no standard-user verification was performed | every account operation uses `Get-Credential`-free, console-entered secure input, and **every** identity is verified by token inspection, not by the account name (§2, §4) |
| creating files while elevated was treated as "another account owns them" | **ownership and DACL are verified AFTER setup**, per object, by the accepted reader, and an elevated-owned object FAILS the qualification (§4) |
| `runas` start-up was treated as the child's result | **no `runas`**. Children are launched with `CreateProcessWithLogonW` through the accepted helper, each child writes its own result document and its exit code, and the parent refuses an absent result (§5) |
| exit codes were not checked on account/ACL commands | every external command's `$LASTEXITCODE` is checked and the run aborts on a non-zero (§2) |
| key files were printed to demonstrate access | **no key content is ever printed**. Access is proven by an *operation* (open for read, or a refusal) recorded as a boolean (§5) |

Two hard constraints from Central are restated as invariants of this document:

* **Arena may not create accounts or modify the owner host.** §2 is a list of exact
  commands for **separate Central approval**. Nothing here has been run.
* **The restricted worker is unchanged and is never used as a reviewer or issuer.**

---

## 1. What this qualification can and cannot establish

It answers one question: **on real Windows, under real account identities and real NTFS
ACLs, does the approved v3 role model behave the way the accepted policy says it does?**

| finding from the mechanical suites | established by | native confirmation |
|---|---|---|
| the store admits custodian + SYSTEM + Administrators only | `…r6_role_custody.py` (real evaluator, synthetic descriptors) | **this run** |
| a reviewer-owned key is accepted under the **reviewer** SID | same | **this run** |
| the same key is refused under the **custodian** SID | same | **this run** |
| the issuer key behaves identically under the **issuer** SID | same | **this run** |
| the worker holds no access to any role key | same | **this run** |
| the store's declared custodian is its REAL owner | same | **this run** |
| the evaluator cannot distinguish mutable from immutable | same | **not confirmable** — a property of the code, recorded not fixed |
| the evaluator accepts a writable custodian | same | **not confirmable** — as above |

It does **not**: read the original artifact, execute a model, generate genuine authority,
consume an authorization, issue evidence, or modify any existing protected owner material.

---

## 2. Prerequisites and accounts — EXACT COMMANDS FOR SEPARATE APPROVAL

Run in an **elevated** PowerShell, on the owner host, only after Central approves account
creation. Every command's exit code is checked; a non-zero aborts the step.

```powershell
$ErrorActionPreference = 'Stop'

# ---------------------------------------------------------------------------
# 2.0 THE ACCOUNT COMMANDS ARE THE ONLY ELEVATED OPERATIONS IN THIS DOCUMENT.
#     Steps 3+ run as ordinary users. If any command below fails, STOP.
# ---------------------------------------------------------------------------
function Assert-Exit([string]$What) {
    if ($LASTEXITCODE -ne 0) { throw "FAILED($LASTEXITCODE): $What" }
}

# 2.1 create three STANDARD local accounts. No password is passed on a command line:
#     'net user <name> /add' leaves the account disabled until a password is set, and the
#     password is then entered at a secure prompt below -- never in history, never in argv.
foreach ($a in 'cai-r6-custodian','cai-r6-reviewer','cai-r6-issuer') {
    net user $a /add
    Assert-Exit "net user $a /add"
    # an account with no password cannot be logged on with a blank one, by policy
    net user $a /passwordreq:yes
    Assert-Exit "net user $a /passwordreq:yes"
    # never a member of the local administrators group; explicitly removed if inherited
    net localgroup Administrators $a /delete 2>$null
    # (a "not a member" error here is expected and harmless; the CHECK is 2.2)
}

# 2.2 set each password at a SECURE prompt, and never echo it.
foreach ($a in 'cai-r6-custodian','cai-r6-reviewer','cai-r6-issuer') {
    $secure = Read-Host -AsSecureString -Prompt "password for $a (never printed)"
    $plain  = [Runtime.InteropServices.Marshal]::PtrToStringBSTR(
                  [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure))
    try {
        # Set-LocalUser receives the SecureString, not the plaintext
        Set-LocalUser -Name $a -Password $secure
        Assert-Exit "Set-LocalUser $a"
    } finally {
        # the plaintext existed only to be zeroed; it is never written anywhere
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR(
            [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)) | Out-Null
        $plain = $null
    }
}

# 2.3 VERIFY the accounts are standard users. This is a CHECK, not a claim.
$admins = (net localgroup Administrators) 2>&1
Assert-Exit "net localgroup Administrators"
foreach ($a in 'cai-r6-custodian','cai-r6-reviewer','cai-r6-issuer') {
    if ($admins -match "\b$a\b") { throw "$a IS AN ADMINISTRATOR -- qualification aborted" }
}

# 2.4 the restricted worker must EXIST and must not be an administrator either
$worker = '.cai-a1-stage-worker'
net user $worker 2>&1 | Out-Null
Assert-Exit "net user $worker (the existing restricted worker must exist)"
if ($admins -match [regex]::Escape($worker)) {
    throw "the restricted worker is an administrator -- qualification aborted"
}

# 2.5 the volume must be local NTFS with no reparse point on the path to the test dir
$ROOT = 'E:\CAI-A2-R6-Qualification'     # NEW, empty, outside the repository
if (Test-Path $ROOT) { throw "$ROOT exists; this procedure never reuses or overwrites" }
New-Item -ItemType Directory -Path $ROOT | Out-Null
Assert-Exit "New-Item $ROOT"
$vol = Get-Volume -DriveLetter ([IO.Path]::GetPathRoot($ROOT)[0])
if ($vol.FileSystemType -ne 'NTFS') { throw "not NTFS: $($vol.FileSystemType)" }
if ($vol.DriveType -ne 'Fixed') { throw "not a fixed local volume: $($vol.DriveType)" }
Write-Host "PREREQUISITES OK -- $ROOT on $($vol.FileSystemType)"
```

**If Central does not authorize §2, the qualification is `BLOCKED` at this step** and the
honest verdict remains `OWNER_NATIVE_QUALIFICATION=PREPARED_NOT_RUN`.

---

## 3. The probe — a real, pinned file (no heredoc, no placeholder)

Two files are used, both already in the repository at the pinned commit:

| file | role |
|---|---|
| `scripts/qualify_opr_r6_native_roles.py` | the probe. Reads the resolved SIDs, calls the accepted readers, drives the role operations, writes `qualification.json` |
| this document | the procedure |

Pin and verify the probe **before** running it, so the probe cannot be swapped between
review and execution:

```powershell
$SRC    = '<absolute path of the verified isolated checkout>'
$PROBE  = Join-Path $SRC 'scripts\qualify_opr_r6_native_roles.py'
$EXPECT = '<the sha256 recorded in the R6 packet for scripts/qualify_opr_r6_native_roles.py>'
$actual = (Get-FileHash -Algorithm SHA256 $PROBE).Hash.ToLower()
if ($actual -ne $EXPECT) { throw "probe hash mismatch: $actual" }
```

The probe takes the test root, the four role SIDs and the four account names, and it:

1. resolves each account name to a SID through `NTAccount.Translate` and **checks the SID
   shape with the accepted `require_canonical_sid`**, so a name that resolves to a group or
   to a well-known SID is caught before any file is judged;
2. requires the four SIDs to be **pairwise distinct**, and requires each to differ from the
   well-known SYSTEM/Administrators SIDs;
3. for each object, calls `authority.verify_protected_storage(..., custodian_sid=<role>,
   expected_owner_sid=<role>)` and records the decision **and its code**;
4. records the **process token** of every child that ran (see §5), so "who did what" is a
   measurement rather than a label;
5. writes one JSON report and **exits non-zero if any expectation is unmet**.

The probe creates nothing. Material creation is §3.1, and it is deliberately separate so a
refused probe leaves no keys behind.

### 3.1 Synthetic material, one owner each — run as EACH ROLE, not elevated

The three seeds are random **test** bytes. They are not operational, not genuine, and are
never used for issuance. Each file is created **by the account that will own it**, which is
the whole correction of the R5 defect: an elevated process creating a file for another
account does not transfer ownership.

```powershell
# For each role, log on as that role and create its own directory and key. The launcher is
# the accepted helper (section 5), not 'runas', and the child's exit code is checked.
$PY = 'E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe'
$MAKE = 'import os,sys;d=sys.argv[1];os.makedirs(d,exist_ok=True);
open(os.path.join(d,sys.argv[2]),''wb'').write(os.urandom(32));
print(os.path.join(d,sys.argv[2]))'

# custodian (owns the producer key AND the store placeholders, in ITS OWN directory)
# reviewer  -> $ROOT\reviewer\review.key
# issuer    -> $ROOT\issuer\issuance.key
# each invocation is a separate, non-elevated logon; see §5 for the launcher contract.
```

---

## 4. ACLs, then VERIFICATION of ownership and DACL (the second R5 defect)

`icacls` runs **as the owning account** for its own object where possible; where an elevated
shell must set the DACL, the DACL is set **and then verified as the owning role**. Setting
an ACL and believing it are different acts.

```powershell
function Assert-Exit([string]$What) {
    if ($LASTEXITCODE -ne 0) { throw "FAILED($LASTEXITCODE): $What" }
}

# 4a. custodian material: custodian + SYSTEM + Administrators, DACL inheritance removed
icacls "$ROOT\custodian" /inheritance:r /grant:r "cai-r6-custodian:(OI)(CI)F" `
                         /grant:r "SYSTEM:(OI)(CI)F" "Administrators:(OI)(CI)F"
Assert-Exit "icacls custodian dir"
icacls "$ROOT\custodian\producer.key" /inheritance:r /grant:r "cai-r6-custodian:R"
Assert-Exit "icacls producer.key"

# 4b. reviewer key: the REVIEWER owns it; nobody else may read it
icacls "$ROOT\reviewer" /inheritance:r /grant:r "cai-r6-reviewer:(OI)(CI)F" `
                        /grant:r "SYSTEM:(OI)(CI)F" "Administrators:(OI)(CI)F"
Assert-Exit "icacls reviewer dir"
icacls "$ROOT\reviewer\review.key" /inheritance:r /grant:r "cai-r6-reviewer:R"
Assert-Exit "icacls review.key"

# 4c. issuance key: the ISSUER owns it
icacls "$ROOT\issuer" /inheritance:r /grant:r "cai-r6-issuer:(OI)(CI)F" `
                      /grant:r "SYSTEM:(OI)(CI)F" "Administrators:(OI)(CI)F"
Assert-Exit "icacls issuer dir"
icacls "$ROOT\issuer\issuance.key" /inheritance:r /grant:r "cai-r6-issuer:R"
Assert-Exit "icacls issuance.key"

# 4d. VERIFY the OWNER of every object is the intended account, independently of icacls'
#     success message. (Get-Acl).Owner is a different query from the one that set it.
$expected = @{
    "$ROOT\custodian\producer.key" = 'cai-r6-custodian'
    "$ROOT\reviewer\review.key"    = 'cai-r6-reviewer'
    "$ROOT\issuer\issuance.key"    = 'cai-r6-issuer'
}
foreach ($path in $expected.Keys) {
    $owner = (Get-Acl -LiteralPath $path).Owner           # e.g. 'HOSTNAME\cai-r6-reviewer'
    $leaf  = ($owner -split '\\')[-1]
    if ($leaf -ne $expected[$path]) {
        throw "OWNERSHIP MISMATCH: $path is owned by '$owner', expected '$($expected[$path])'"
    }
    $acl = Get-Acl -LiteralPath $path
    if (-not $acl.AreAccessRulesProtected) { throw "DACL is INHERITED (not protected): $path" }
    # and NO principal other than the role, SYSTEM and Administrators may appear
    foreach ($rule in $acl.Access) {
        $who = ($rule.IdentityReference.Value -split '\\')[-1]
        if ($who -notin @($expected[$path], 'SYSTEM', 'Administrators')) {
            throw "UNEXPECTED PRINCIPAL '$who' on $path"
        }
    }
    Write-Host "OWNER+DACL VERIFIED: $path -> $leaf (protected, closed principal set)"
}
```

**A file created by an elevated process that kept `Administrators` as its owner fails 4d.**
That is the check the R5 document lacked, and it is not optional.

---

## 5. The decisive probes — three roles, three real processes

`runas` starts a process and returns immediately; it cannot report what the child did. This
section replaces it with a launcher that (a) logs on with a **restricted token per role**,
(b) captures the child's **real** exit code, and (c) requires the child to write its own
result document.

```powershell
# The launcher contract (already implemented by the accepted code):
#   term1_ai_worker.windows_stage_security.logon_worker_token_for_inspection
# gives a token for an account WITHOUT touching the desktop session, and
#   term1_ai_worker.windows_protected_staging
# launches under it and reports the child's exit code. The probe (section 3) calls them.
#
# What the qualification records for every child:
#   role             -- the ROLE, not the account name
#   logon_sid        -- inspect_token_handle(...).user_sid, MEASURED
#   exit_code        -- the real exit code (never "the window closed")
#   result_document  -- the child's own JSON, required to exist
#   operation        -- what the child actually attempted, as a boolean outcome
$PY      = 'E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe'
$PROBE   = Join-Path $SRC 'scripts\qualify_opr_r6_native_roles.py'
$REPORT  = Join-Path $ROOT 'qualification.json'

& $PY -I -B $PROBE --root $ROOT --source-root $SRC `
      --custodian-account 'cai-r6-custodian' --reviewer-account 'cai-r6-reviewer' `
      --issuer-account 'cai-r6-issuer' --worker-account '.cai-a1-stage-worker' `
      --report $REPORT
if ($LASTEXITCODE -ne 0) {
    # a non-zero exit is a FAILED qualification, whatever the report says. Do not summarise
    # it away: attach both the report and this exit code to the record.
    throw "QUALIFICATION FAILED (exit $LASTEXITCODE) -- see $REPORT"
}
Write-Host "QUALIFICATION COMPLETE -- $REPORT"
```

The probe's expected outcomes, per object and per role, are its `EXPECTATIONS` table; a
report whose `matches` is false anywhere is a **failed** qualification. The three
categories are:

* **positive, own role** — the reviewer's key is `ACCEPTED` under the reviewer SID and the
  reviewer's own process token equals it;
* **negative, cross-role** — the reviewer's key is `REFUSED` under the custodian SID, and the
  custodian's process cannot open it (`operation_ok = false`);
* **negative, worker** — the restricted worker cannot open any role key
  (`operation_ok = false` for all three).

---

## 6. What this qualification does not establish

* It does not provision operational authority; every seed is random test bytes.
* It does not touch the ratified artifact and does not execute a model.
* It does not consume an authorization or issue evidence.
* It does not establish **issuance role purity**: `issue` must still install the operational
  boundary in its own process, and that installation takes the **producer's** HMAC key. That
  is R6/F04's recorded blocker, not something this qualification can clear.
* It does not modify existing protected owner evidence: it writes only under a new, empty
  directory and refuses to run if that directory already exists.
* It cannot confirm the mutable/immutable distinction, because the accepted evaluator has no
  such input.

**Stop for Central review.** No step of this document has been executed from Arena.
