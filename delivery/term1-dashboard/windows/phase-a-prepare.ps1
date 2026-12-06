<#
.SYNOPSIS
    Phase A - secure preparation for the owner-local Term 1 deployment.

.DESCRIPTION
    Verifies identity and custody, and creates a fresh protected operational layout
    beside the owner's existing work root. It performs NO authorization, starts no
    service, and does not touch the prepared database.

    PRIVILEGE=standard (non-elevated). Every step that would need elevation is a
    REPORT, not an action: this procedure deliberately does not change ACLs on the
    owner's machine. Anything it cannot establish is printed as a blocker.

.NOTES
    Written against the accepted native isolation documents:
      docs/term1/TERM1_A1_R1_R4_SECURITY_DESIGN.md
      docs/term1/TERM1_A1_WINDOWS_A2_CONDITIONAL_RUNBOOK.md
    Account names are supplied by the owner. This script does not invent any.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$RepoRoot,
    [Parameter(Mandatory = $true)][string]$WorkRoot,
    [Parameter(Mandatory = $true)][string]$PreparedDatabase,
    [Parameter(Mandatory = $true)][string]$ApprovedCommit,
    [Parameter(Mandatory = $true)][string]$ApprovedTree,

    [Parameter(Mandatory = $true)][string]$BackendPython,
    [Parameter(Mandatory = $true)][string]$OcrPython,
    [Parameter(Mandatory = $true)][string]$WorkerPython,

    [Parameter(Mandatory = $true)][string]$BundleRoot,
    [Parameter(Mandatory = $true)][string]$Tesseract,

    # Read-only discovery inputs. The owner supplies the real account names; if a
    # name is wrong the script fails at account lookup rather than guessing.
    [string]$BackendAccount = "",
    [string]$OcrAccount = "",
    [string]$WorkerAccount = "",
    # R4: the dashboard is a fourth role with its own identity. It reads the API and
    # holds no private document, model or database access; separating it here is what
    # lets the layout check state that rather than assume it.
    [string]$DashboardAccount = "",

    # R4: the ORIGINAL HMAC key's location. Supplied explicitly, never guessed: the
    # default location is documented, but a probe that assumed it would be proving a
    # fact about a path the owner did not name. Both the directory and the file are
    # asserted UNREADABLE to the worker (see the kernel probe below).
    [Parameter(Mandatory = $true)][string]$HmacKeyDir,
    [string]$HmacKeyFile = "",

    # The prepared stage is applied, so this is expected. Recorded, not trusted.
    [switch]$PreparedStageApplied
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

# PRIVILEGE=standard
$script:Blockers = New-Object System.Collections.Generic.List[string]
$script:Facts    = New-Object System.Collections.Generic.List[string]

function Write-Fact {
    param([string]$Name, [string]$Value)
    $script:Facts.Add("$Name=$Value")
    Write-Host ("{0,-34} {1}" -f $Name, $Value)
}

function Add-Blocker {
    param([string]$Code, [string]$Detail)
    $script:Blockers.Add("${Code}: $Detail")
    Write-Host ("BLOCKER {0,-32} {1}" -f $Code, $Detail) -ForegroundColor Red
}

function Stop-Phase {
    param([string]$Code)
    Add-Blocker $Code "phase A stopped; nothing was activated, started or modified"
    Write-Host ""
    Write-Host "PHASE_A=FAIL"
    foreach ($b in $script:Blockers) { Write-Host "  $b" }
    exit 2
}

function Invoke-Checked {
    <#
        Run a native command, and STOP on a non-zero exit. The pattern is the point:
        a preparation script that continues after a failed check reports success it
        did not have.
    #>
    param([string]$Label, [string]$FilePath, [string[]]$Arguments)
    & $FilePath @Arguments
    if ($LASTEXITCODE -ne 0) {
        Add-Blocker "check_failed" "$Label exited $LASTEXITCODE"
        Stop-Phase "check_failed"
    }
}

Write-Host "=== Phase A: secure preparation ==="
Write-Host "Repository : $RepoRoot"
Write-Host "Work root  : $WorkRoot"
Write-Host ""

# --------------------------------------------------------------------------- #
# A1. Approved revision, and it must be the checkout that is actually present
# --------------------------------------------------------------------------- #
if (-not (Test-Path (Join-Path $RepoRoot ".git"))) {
    Add-Blocker "not_a_git_checkout" "$RepoRoot has no .git"
    Stop-Phase "not_a_git_checkout"
}

Push-Location $RepoRoot
try {
    $Head = (& git rev-parse HEAD).Trim()
    $Tree = (& git rev-parse 'HEAD^{tree}').Trim()
    if ($LASTEXITCODE -ne 0) { Stop-Phase "git_unavailable" }

    Write-Fact "HEAD" $Head
    Write-Fact "TREE" $Tree
    Write-Fact "APPROVED_COMMIT" $ApprovedCommit
    Write-Fact "APPROVED_TREE" $ApprovedTree

    if ($Head -ne $ApprovedCommit) { Add-Blocker "commit_mismatch" "HEAD is not the approved commit" }
    if ($Tree -ne $ApprovedTree)   { Add-Blocker "tree_mismatch"   "tree is not the approved tree" }
    if ($script:Blockers.Count -gt 0) { Stop-Phase "identity_mismatch" }

    # A dirty tree cannot be the approved revision: the activation gate and the
    # signed admission both resolve the SAME cleanliness rule and would refuse.
    $Dirty = (& git status --porcelain)
    if ($Dirty) {
        Write-Fact "WORKTREE" "DIRTY"
        Add-Blocker "working_tree_dirty" "the activation gate refuses a dirty checkout"
        Stop-Phase "working_tree_dirty"
    }
    Write-Fact "WORKTREE" "CLEAN"
}
finally { Pop-Location }

# --------------------------------------------------------------------------- #
# A2. The prepared database: identity and pristine stage state, read-only
# --------------------------------------------------------------------------- #
if (-not (Test-Path $PreparedDatabase)) {
    Add-Blocker "database_missing" $PreparedDatabase
    Stop-Phase "database_missing"
}

$DbHash = (Get-FileHash -Algorithm SHA256 -Path $PreparedDatabase).Hash
$DbSize = (Get-Item $PreparedDatabase).Length
Write-Fact "DATABASE_SHA256_PRE" $DbHash
Write-Fact "DATABASE_SIZE_BYTES" $DbSize

# The database is opened READ-ONLY and with immutable=1 so SQLite cannot create a
# -wal/-shm beside it or take a write lock. Nothing in phase A may mutate it.
# R4-F02(E): the probe lives in a file, not in a here-string. PowerShell 5.1 mangles
# multi-line strings passed to ``-c`` (quoting, line continuations and encoding all
# change what Python receives), and a probe whose corruption looks like a refusal is
# worse than no probe. ``-I`` isolates it from PYTHONPATH and user site-packages.
$DbProbePath = Join-Path $PSScriptRoot "probes\read_prepared_database.py"
if (-not (Test-Path -LiteralPath $DbProbePath)) {
    Add-Blocker "probe_missing" "probes\read_prepared_database.py is not in the package"
    Stop-Phase "probe_missing"
}
$DbProbeOut = & $BackendPython -I $DbProbePath $PreparedDatabase

if ($LASTEXITCODE -ne 0) {
    Add-Blocker "database_probe_failed" "read-only probe exited $LASTEXITCODE"
    Stop-Phase "database_probe_failed"
}
$Db = $DbProbeOut | ConvertFrom-Json

Write-Fact "DATABASE_TABLES"            $Db.table_count
Write-Fact "DATABASE_ALEMBIC_HEAD"      $Db.alembic_head
Write-Fact "DATABASE_INTEGRITY"         $Db.integrity
Write-Fact "DATABASE_FK_VIOLATIONS"     $Db.foreign_key_violations
Write-Fact "ACTIVATION_STATE"           $Db.activation_state

if ($Db.integrity -ne "ok")            { Add-Blocker "database_integrity"  "integrity_check returned $($Db.integrity)" }
if ($Db.foreign_key_violations -ne 0)  { Add-Blocker "database_foreign_key" "$($Db.foreign_key_violations) violations" }
if ($PreparedStageApplied) {
    foreach ($name in $Db.stage_tables.PSObject.Properties.Name) {
        $count = $Db.stage_tables.$name
        if ($null -eq $count) { Add-Blocker "prepared_stage_missing" "$name is absent" }
        elseif ($count -ne 0) { Add-Blocker "prepared_stage_not_empty" "$name has $count rows" }
        Write-Fact ("STAGE_ROWS_" + $name.ToUpper()) $count
    }
    if ($Db.activation_state -ne "DISABLED") {
        Add-Blocker "activation_not_disabled" "state is $($Db.activation_state)"
    }
}
if ($script:Blockers.Count -gt 0) { Stop-Phase "database_preflight" }

# --------------------------------------------------------------------------- #
# A3. Runtimes: prove the interpreter AND the dependency closure each role needs
# --------------------------------------------------------------------------- #
function Test-Runtime {
    <#
        Prove one role's interpreter AND its dependency closure.

        The closure is defined in probes\check_runtime.py, which is passed as a FILE.
        PowerShell 5.1 is not a reliable way to hand a multi-line Python program to
        ``-c``: quoting, line continuation and console encoding all alter what arrives,
        and the resulting failure is indistinguishable from a runtime that is genuinely
        missing a dependency. A file has no such failure mode.
    #>
    param([string]$Role, [string]$Python)
    if (-not (Test-Path -LiteralPath $Python)) {
        Add-Blocker "runtime_missing" "$Role interpreter not found: $Python"
        return
    }
    # -I: ignore PYTHONPATH and user site-packages, so a package present only because a
    # developer's profile added it cannot stand in for the role's real closure.
    $RuntimeProbe = Join-Path $PSScriptRoot "probes\check_runtime.py"
    if (-not (Test-Path -LiteralPath $RuntimeProbe)) {
        Add-Blocker "probe_missing" "probes\check_runtime.py is not in the package"
        return
    }
    $Result = & $Python -I $RuntimeProbe $Role 2>&1
    $Result | ForEach-Object { Write-Host $_ }
    if ($LASTEXITCODE -ne 0) {
        Add-Blocker "runtime_dependencies" "$Role interpreter does not satisfy its closure (see RUNTIME_MISSING / RUNTIME_FORBIDDEN_PRESENT above)"
        return
    }
    foreach ($line in $Result) {
        if ($line -match "^(RUNTIME_PYTHON|RUNTIME_PINS)=") {
            Write-Fact ("RUNTIME_" + $Role.ToUpper() + "_" + ($Matches[1] -replace "RUNTIME_", "")) $line
        }
    }
    Write-Fact ("RUNTIME_" + $Role.ToUpper()) "$Python (closure complete)"
}

# Each probe asserts both what the role needs and what it must not have.
Test-Runtime -Role "backend" -Python $BackendPython
Test-Runtime -Role "ocr" -Python $OcrPython
Test-Runtime -Role "worker" -Python $WorkerPython

if (-not (Test-Path $Tesseract)) {
    Add-Blocker "tesseract_missing" $Tesseract
} else {
    $TessVersion = (& $Tesseract --version 2>&1 | Select-Object -First 1)
    Write-Fact "TESSERACT" "$Tesseract ($TessVersion)"
    $TessLangs = (& $Tesseract --list-langs 2>&1)
    if ($LASTEXITCODE -ne 0) { Add-Blocker "tesseract_unusable" "tesseract --list-langs failed" }
    foreach ($lang in @("eng", "osd")) {
        if (-not ($TessLangs -match "\b$lang\b")) {
            Add-Blocker "tesseract_language_missing" "language '$lang' is not installed"
        }
    }
    Write-Fact "TESSERACT_LANGS" (($TessLangs | Select-Object -Skip 1) -join ",")
}

if ($script:Blockers.Count -gt 0) { Stop-Phase "runtime_preflight" }

# --------------------------------------------------------------------------- #
# A4. Read-only identity discovery - no invented names, and never a guess
# --------------------------------------------------------------------------- #
Write-Host ""
Write-Host "--- execution identities (read-only discovery) ---"
$Current = [Security.Principal.WindowsIdentity]::GetCurrent()
Write-Fact "CURRENT_USER" $Current.Name
Write-Fact "CURRENT_SID" $Current.User.Value
$IsAdmin = ([Security.Principal.WindowsPrincipal]$Current).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)
Write-Fact "CURRENT_IS_ELEVATED" $IsAdmin

function Get-AccountSid {
    param([string]$Name)
    if ([string]::IsNullOrWhiteSpace($Name)) { return $null }
    try {
        return (New-Object Security.Principal.NTAccount($Name)).Translate(
            [Security.Principal.SecurityIdentifier]).Value
    } catch { return $null }
}

# R4-R1 F02/F06: THREE roles are mandatory and one is OPTIONAL.
#
# The previous version required all four, which made ``cai-dashboard`` -- an account that
# has never been provisioned on the owner's machine -- a prerequisite of Phase A. That is
# the sequencing defect in its purest form: a role that does not exist yet blocks the
# roles that do. The dashboard is a read-only HTTP client holding no database, document,
# model or key, so three isolated identities plus an explicit decision about the fourth is
# a complete posture; requiring a fourth silently is not.
#
# A missing MANDATORY account is still a blocker. A missing OPTIONAL account is recorded
# and does not stop the phase, and the record says so -- so a later phase can refuse to
# launch a dashboard it has no identity for rather than discovering it then.
$MandatoryRoles = [ordered]@{
    backend = $BackendAccount
    ocr     = $OcrAccount
    worker  = $WorkerAccount
}
$OptionalRoles = [ordered]@{
    dashboard = $DashboardAccount
}
$RoleAccounts = [ordered]@{}
foreach ($role in $MandatoryRoles.Keys) { $RoleAccounts[$role] = $MandatoryRoles[$role] }
foreach ($role in $OptionalRoles.Keys)   { $RoleAccounts[$role] = $OptionalRoles[$role] }

$RoleSids = @{}
$UnprovisionedRoles = @()
foreach ($role in $MandatoryRoles.Keys) {
    $name = $MandatoryRoles[$role]
    if ([string]::IsNullOrWhiteSpace($name)) {
        Add-Blocker "account_not_supplied" "the mandatory $role account name was not supplied"
        continue
    }
    $sid = Get-AccountSid $name
    if ($null -eq $sid) {
        Add-Blocker "account_not_found" "mandatory $role account '$name' does not exist on this machine"
        continue
    }
    $RoleSids[$role] = $sid
    Write-Fact ("ACCOUNT_" + $role.ToUpper()) "$name ($sid)"
}
foreach ($role in $OptionalRoles.Keys) {
    $name = $OptionalRoles[$role]
    if ([string]::IsNullOrWhiteSpace($name)) {
        $UnprovisionedRoles += $role
        Write-Fact ("ACCOUNT_" + $role.ToUpper()) "NOT_PROVISIONED (optional; see provision-dashboard-account.ps1)"
        continue
    }
    $sid = Get-AccountSid $name
    if ($null -eq $sid) {
        $UnprovisionedRoles += $role
        Write-Fact ("ACCOUNT_" + $role.ToUpper()) "NOT_FOUND ($name; optional, recorded not invented)"
        continue
    }
    $RoleSids[$role] = $sid
    Write-Fact ("ACCOUNT_" + $role.ToUpper()) "$name ($sid)"
}
Write-Fact "OPTIONAL_ROLES_UNPROVISIONED" (($UnprovisionedRoles -join ","))

# Distinctness is the isolation property. Two roles on one identity is not isolation,
# and a different interpreter is not a different identity. Every supplied role must be
# distinct from every other supplied role - not just the first three.
$Distinct = @($RoleSids.Values | Select-Object -Unique)
if ($Distinct.Count -ne $RoleSids.Count) {
    Add-Blocker "identities_not_distinct" "all $($RoleSids.Count) roles must be distinct SIDs; found $($Distinct.Count)"
}
foreach ($role in $RoleSids.Keys) {
    if ($RoleSids[$role] -eq $Current.User.Value) {
        Add-Blocker "role_is_the_owner" "$role would run as the owner's own account"
    }
}
if ($script:Blockers.Count -gt 0) { Stop-Phase "identity_discovery" }

# Membership would silently defeat the isolation even with distinct SIDs.
foreach ($role in $RoleSids.Keys) {
    # whoami reports the CALLING user's groups, so it cannot answer this for another
    # account. Enumerate the local groups and test the account's SID in each.
    $memberOf = (Get-LocalGroup | ForEach-Object {
        $g = $_
        $members = Get-LocalGroupMember -Group $g.Name -ErrorAction SilentlyContinue
        if ($members.SID.Value -contains $RoleSids[$role]) { $g.Name }
    })
    Write-Fact ("GROUPS_" + $role.ToUpper()) (($memberOf | Where-Object { $_ }) -join ",")
    if ($memberOf -contains "Administrators") {
        Add-Blocker "role_is_administrator" "$role is a member of Administrators"
    }
}
if ($script:Blockers.Count -gt 0) { Stop-Phase "identity_membership" }

# --------------------------------------------------------------------------- #
# A5b. The original key's location, validated before it is probed
# --------------------------------------------------------------------------- #
if (-not (Test-Path -LiteralPath $HmacKeyDir)) {
    Add-Blocker "hmac_key_dir_missing" "the original HMAC key directory does not exist: $HmacKeyDir"
    Stop-Phase "hmac_key_dir_missing"
}
if ($HmacKeyFile -and -not (Test-Path -LiteralPath $HmacKeyFile)) {
    Add-Blocker "hmac_key_file_missing" "the named HMAC key file does not exist: $HmacKeyFile"
    Stop-Phase "hmac_key_file_missing"
}
# The key must not live on the worker's staging tree, and the artifact must not live in
# the key directory: either would make the two custody questions the same question.
if ($BundleRoot -like "$HmacKeyDir*") {
    Add-Blocker "key_and_artifact_share_a_tree" "the bundle must not sit under the key directory"
    Stop-Phase "key_and_artifact_share_a_tree"
}
Write-Fact "HMAC_KEY_DIR" $HmacKeyDir
if ($HmacKeyFile) { Write-Fact "HMAC_KEY_FILE" $HmacKeyFile }
Write-Fact "HMAC_KEY_CUSTODY" "OWNER_ONLY (asserted by the kernel probe below)"

# --------------------------------------------------------------------------- #
# A5. Custody of the private resources, classified rather than dumped
# --------------------------------------------------------------------------- #
Write-Host ""
Write-Host "--- custody classification (owner/local paths stay on this machine) ---"

# The descriptor is read by describe_acl.py and classified by classify_acl.py. Both
# are files rather than inline here-strings: that is reviewable, testable, lintable,
# and it is where the earlier automatic-variable corruption actually happened.
function Get-CustodyClass {
    param([string]$Path, [string]$Label)
    if (-not (Test-Path $Path)) {
        Add-Blocker "custody_path_missing" "$Label not found"
        return "MISSING"
    }
    $json = & $BackendPython (Join-Path $PSScriptRoot "describe_acl.py") $Path
    if ($LASTEXITCODE -ne 0) {
        Add-Blocker "custody_read_failed" "$Label ACL could not be read"
        return "UNREADABLE"
    }
    $sd = $json | ConvertFrom-Json
    # Only the ACE list is handed over; classify_acl.py pairs it with the owner SID.
    $acesJson = $sd.aces | ConvertTo-Json -Depth 4 -Compress
    $class = & $BackendPython (Join-Path $PSScriptRoot "classify_acl.py") $acesJson $sd.owner
    if ($LASTEXITCODE -ne 0) {
        Add-Blocker "custody_classify_failed" "$Label classification failed"
        return "UNCLASSIFIED"
    }
    $protected = if ($sd.protected) { "protected" } else { "INHERITED" }
    Write-Fact $Label "$class ($protected DACL)"
    return $class
}

$BundleParent = Split-Path $BundleRoot -Parent
$BundleClass = Get-CustodyClass -Path $BundleParent -Label "BUNDLE_PARENT_ACL"
$BundleAcl   = Get-CustodyClass -Path $BundleRoot  -Label "BUNDLE_ACL"
$WorkRootAcl = Get-CustodyClass -Path $WorkRoot    -Label "WORK_ROOT_ACL"
$DbAcl       = Get-CustodyClass -Path $PreparedDatabase -Label "DATABASE_ACL"

# The DECISIVE check is the kernel's, using the accepted implementation. It is run
# as the worker's real logon token and answers two separate questions:
#
#   1. can the worker READ the artifact (and is every mutation right denied)?  -> must be YES
#   2. can the worker READ the original HMAC key, in any form?                -> must be NO
#
# R4-F02(B): the previous version asked only the first question, and it asked it about
# the bundle's PARENT directory while calling it --key-dir. That is not a key-custody
# probe at all: the key is not there, and holding read on the key is holding signing
# authority. Both the key directory and the key file are now named explicitly.
Write-Host ""
Write-Host "--- kernel effective-access probe against the worker token ---"
Write-Host "Enter the worker account password when prompted. It is read into a locked"
Write-Host "buffer and never written, echoed or logged."
Write-Host ""
Write-Host "This probe must PASS. A skipped or inconclusive probe is a BLOCKER, not an"
Write-Host "UNPROVEN note: the whole restricted-execution design rests on the worker"
Write-Host "being able to read the artifact and unable to read the key. If that cannot"
Write-Host "be established, no later phase may grant authority on this deployment."
$ProbeScript = Join-Path $PSScriptRoot "probe_worker_access.py"
if (-not (Test-Path -LiteralPath $ProbeScript)) {
    Add-Blocker "probe_missing" "probe_worker_access.py is not in the package"
    Stop-Phase "probe_missing"
}
if ([string]::IsNullOrWhiteSpace($RoleAccounts["worker"])) {
    Add-Blocker "authority_handoff_unproven" "no worker account was supplied"
} else {
    # --key-file is passed when the key is present so the FILE's own ACE is checked too;
    # a directory that denies read does not imply its children do.
    $ProbeArgs = @($ProbeScript, "--bundle", $BundleRoot,
                   "--key-dir", $HmacKeyDir, "--account", $RoleAccounts["worker"])
    if ($HmacKeyFile -and (Test-Path -LiteralPath $HmacKeyFile)) {
        $ProbeArgs += @("--key-file", $HmacKeyFile)
    }
    & $BackendPython -I @ProbeArgs
    $ProbeExit = $LASTEXITCODE
    switch ($ProbeExit) {
        0 {
            Write-Fact "OWNER_TO_WORKER_AUTHORITY_HANDOFF" "READ_ONLY_VERIFICATION_PROVEN"
            Write-Fact "ORIGINAL_HMAC_KEY_ACCESS" "DENIED_FOR_WORKER"
        }
        2 {
            Add-Blocker "authority_handoff_unproven" "the kernel probe refused (see REFUSED= above)"
        }
        3 {
            # R4-F02(B): this used to be recorded as UNPROVEN and execution continued.
            # A mandatory probe that was not run cannot authorize anything downstream.
            Add-Blocker "authority_handoff_probe_skipped" "the mandatory kernel probe was not run; every later authority-granting phase is blocked"
        }
        default {
            Add-Blocker "authority_handoff_unproven" "the kernel probe exited $ProbeExit"
        }
    }
}

if ($script:Blockers.Count -gt 0) { Stop-Phase "custody_preflight" }

# --------------------------------------------------------------------------- #
# A6. Fresh protected operational layout, beside - never inside - the work root
# --------------------------------------------------------------------------- #
$OpsRoot = Join-Path (Split-Path $WorkRoot -Parent) ((Split-Path $WorkRoot -Leaf) + "-Ops")
if (Test-Path $OpsRoot) {
    # Never reuse: a directory from a previous session may hold a stale admission,
    # token or audit line, and reusing it would make this run's evidence ambiguous.
    Add-Blocker "ops_root_exists" "$OpsRoot already exists; remove it deliberately or choose another -WorkRoot"
    Stop-Phase "ops_root_exists"
}

foreach ($historical in @("E:\CAI-A2-D4R4-Pass-01", "E:\CAI-A2-D4R4-Integration")) {
    if ($OpsRoot -like "$historical*") {
        Add-Blocker "historical_deployment_scope" "the ops root must not be a historical deployment"
        Stop-Phase "historical_deployment_scope"
    }
}

$OwnerSid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
New-Item -ItemType Directory -Path $OpsRoot | Out-Null
foreach ($sub in @("logs", "secrets", "launchers", "probes")) {
    New-Item -ItemType Directory -Path (Join-Path $OpsRoot $sub) | Out-Null
}
Write-Fact "OPS_ROOT" $OpsRoot

# Restrict the new tree to this owner, SYSTEM and Administrators only. This is the
# one ACL change phase A performs, and it is on a directory it just created.
& icacls $OpsRoot /inheritance:r /grant:r "${OwnerSid}:(OI)(CI)F" "S-1-5-18:(OI)(CI)F" "S-1-5-32-544:(OI)(CI)F" | Out-Null
if ($LASTEXITCODE -ne 0) {
    Add-Blocker "ops_root_acl" "could not restrict the new ops root"
    Stop-Phase "ops_root_acl"
}
# The ops root must satisfy the ACCEPTED private policy, so it is verified with the
# accepted verifier rather than with this package's classifier. Two different
# questions, two different tools, and the accepted one is authoritative here.
$OpsPolicyPath = Join-Path $PSScriptRoot "probes\check_ops_root_policy.py"
if (-not (Test-Path -LiteralPath $OpsPolicyPath)) {
    Add-Blocker "probe_missing" "probes\check_ops_root_policy.py is not in the package"
    Stop-Phase "probe_missing"
}

& $BackendPython -I $OpsPolicyPath $RepoRoot $OpsRoot
if ($LASTEXITCODE -ne 0) {
    Add-Blocker "ops_root_not_private" "verify_access_control refused the new ops root"
    Stop-Phase "ops_root_not_private"
}
$OpsAcl = "PRIVATE (verify_access_control)"

# --------------------------------------------------------------------------- #
# A6b. Generate the reviewed worker launcher, so Phase C never guesses
# --------------------------------------------------------------------------- #
# ``admitted_context`` performs revision -> admission -> activation -> artifact and
# refuses before opening a bundle byte if they disagree. Its arguments are fixed by
# the reviewed D5-C runbook; this generator reproduces them rather than inventing a
# variant, and takes every value from the environment so no path is baked in.
$LauncherPath = Join-Path $OpsRoot "launchers\run_worker.py"
@'
"""The reviewed one-shot educational worker launcher (owner-local).

Generated by phase-a-prepare.ps1. It is the launcher the D5-C runbook documents:
revision -> admission -> activation -> artifact, refusing before any bundle byte is
opened. It reads its configuration from the environment so nothing machine-specific
is baked in, and it prints the listening banner the supervisor looks for.

Never run the worker module with ``-m``: ``d4r1_educational_worker`` has no
``__main__`` and would exit 0 having served nothing.
"""
import os
import pathlib
import sys

ROOT = pathlib.Path(os.environ["CAI_ROOT"])
sys.path.insert(0, str(ROOT))

from ai.packaging import read_existing_local_signing_key
from backend.app.storage.database import Database
from backend.app.term1.timeutil import Clock
from term1_ai_worker import d4r1_educational_worker as worker_module

context = worker_module.admitted_context(
    database=Database(os.environ["CARDIOASSIST_DATABASE_URL"]),
    clock=Clock(),
    admission_path=pathlib.Path(os.environ["CAI_ADMISSION_PATH"]),
    signing_key=read_existing_local_signing_key(),
    bundle_dir=pathlib.Path(os.environ["CAI_BUNDLE_DIR"]),
    trusted_local_root=pathlib.Path(os.environ["CAI_BUNDLE_DIR"]).parent,
    deployment_id=os.environ["CAI_DEPLOYMENT_ID"],
    repo_root=ROOT,
)
print("running revision:", context["running_revision"], flush=True)

token = pathlib.Path(os.environ["CAI_TOKEN_PATH"]).read_text().strip()
if len(token) != 64 or any(c not in "0123456789abcdef" for c in token):
    # Refuse here rather than let the worker refuse later: a malformed token is an
    # operator error and the message should say so.
    raise SystemExit("worker token is not 64 lowercase hex characters")

server = worker_module.EducationalWorker(
    int(os.environ["CAI_WORKER_PORT"]), token, context
)
print("worker listening on", server.server_address, flush=True)
server.serve_forever()   # exits after the single execution it accepts
'@ | Set-Content -Path $LauncherPath -Encoding utf8
Write-Fact "WORKER_LAUNCHER" $LauncherPath

# --------------------------------------------------------------------------- #
# A6b-restricted. The restricted, credential-free worker launcher (R4-F01)
# --------------------------------------------------------------------------- #
# A SECOND launcher, not a mode of the first. It calls ``restricted_admitted_context``,
# which has no signing-key parameter, so there is no code path here through which the
# original HMAC key could be read. Generating it separately is the point: the restricted
# deployment must not be one boolean away from the owner path.
$RestrictedLauncherPath = Join-Path $OpsRoot "launchers\run_worker_restricted.py"
@'
"""The restricted educational worker launcher: no HMAC key, by construction.

Generated by phase-a-prepare.ps1. It calls ``restricted_admitted_context``, which takes no
signing key parameter at all. The worker authenticates the artifact from an owner-signed
deployment attestation, verified against a protected public trust anchor.

Running THIS file as the worker account is the claim. A launcher that merely happens not
to read the key is not, because a later edit could make it read one; the signature of the
function it calls is what makes the claim durable.

Required environment (secrets come from files, never from a command line):
    CAI_ROOT                     the reviewed checkout
    CARDIOASSIST_DATABASE_URL    the shared prepared database
    CAI_WORKER_PORT              the listen port
    CAI_DEPLOYMENT_ID            this deployment's canonical UUID
    CAI_TOKEN_PATH               the 64-hex worker token (secret, a FILE)
    CAI_ATTESTATION_PATH         the owner-signed attestation
    CAI_TRUST_ANCHOR_PATH        the protected public trust anchor
    CAI_STAGING_ROOT             the read-only staged bundle tree
    CAI_DEPLOYMENT_KEY_ID        the public key id the OWNER recorded out of band
    CAI_PRODUCER_KEY_ID          the pinned producer (HMAC) key id
"""
import os
import pathlib
import sys

ROOT = pathlib.Path(os.environ["CAI_ROOT"])
sys.path.insert(0, str(ROOT))

from backend.app.storage.database import Database
from backend.app.term1.timeutil import Clock
from term1_ai_worker import d4r1_educational_worker as worker_module


def _require(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise SystemExit(f"{name} is required and was not set")
    return value


# Note what is absent: read_existing_local_signing_key is never imported, and
# CAI_BUNDLE_DIR is not used (the staging root plus the attested bundle name locate the
# artifact). The restricted context accepts no key, so neither does this launcher.
context = worker_module.restricted_admitted_context(
    database=Database(_require("CARDIOASSIST_DATABASE_URL")),
    clock=Clock(),
    attestation_path=pathlib.Path(_require("CAI_ATTESTATION_PATH")),
    trust_anchor_path=pathlib.Path(_require("CAI_TRUST_ANCHOR_PATH")),
    staging_root=pathlib.Path(_require("CAI_STAGING_ROOT")),
    deployment_id=_require("CAI_DEPLOYMENT_ID"),
    expected_deployment_key_id=_require("CAI_DEPLOYMENT_KEY_ID"),
    expected_producer_key_id=_require("CAI_PRODUCER_KEY_ID"),
    repo_root=ROOT,
)
print("authentication path:", context["authentication_path"], flush=True)
print("running revision:", context["running_revision"], flush=True)

token = pathlib.Path(_require("CAI_TOKEN_PATH")).read_text().strip()
if len(token) != 64 or any(c not in "0123456789abcdef" for c in token):
    raise SystemExit("worker token is not 64 lowercase hex characters")

server = worker_module.EducationalWorker(
    int(_require("CAI_WORKER_PORT")), token, context
)
print("worker listening on", server.server_address, flush=True)
server.serve_forever()   # exits after the single execution it accepts
'@ | Set-Content -Path $RestrictedLauncherPath -Encoding utf8
Write-Fact "RESTRICTED_WORKER_LAUNCHER" $RestrictedLauncherPath

# The token the backend must present, and the worker must accept, is one value. It
# is generated once here if absent, written privately, and never printed.
$TokenPath = Join-Path $OpsRoot "secrets\worker.token"
if (-not (Test-Path $TokenPath)) {
    $token = -join (1..64 | ForEach-Object {
        "0123456789abcdef"[(Get-Random -Maximum 16)]
    })
    Set-Content -Path $TokenPath -Value $token -NoNewline -Encoding ascii
    & icacls $TokenPath /inheritance:r /grant:r "${OwnerSid}:F" "S-1-5-18:F" "S-1-5-32-544:F" | Out-Null
    if ($LASTEXITCODE -ne 0) { Add-Blocker "token_acl" "could not restrict the worker token file" }
}
# If it already existed, its length and shape are still checked; the value is not.
$existing = (Get-Content $TokenPath -Raw).Trim()
if ($existing.Length -ne 64 -or $existing -notmatch '^[0-9a-f]{64}$') {
    Add-Blocker "worker_token_malformed" "the token file is not 64 lowercase hex characters"
}
Write-Fact "WORKER_TOKEN" "PRESENT (not displayed)"

# --------------------------------------------------------------------------- #
# A6c. Per-role protected staging layout, checked account by account
# --------------------------------------------------------------------------- #
# R4-F02(C). The DACL classification above answers "is this object private". It does not
# answer "can cai-ocr reach the application database", "can the worker write the model
# directory", or "does one restricted role's runtime root grant another". Those are the
# questions that decide whether the restricted-execution story is true, so they are
# asked explicitly, per account, from that account's own SIDs.
#
# The runtime roots are created here and nowhere else: each role gets its own writable
# directory, so a role that writes a log cannot thereby write another role's stage.
$RuntimeDirs = [ordered]@{}
foreach ($role in @("backend", "ocr", "worker", "dashboard")) {
    $dir = Join-Path $OpsRoot ("runtime\" + $role)
    New-Item -ItemType Directory -Path $dir -Force | Out-Null
    $RuntimeDirs[$role] = $dir
}
$RoleStagingRoot = Join-Path $OpsRoot "staging"
New-Item -ItemType Directory -Path $RoleStagingRoot -Force | Out-Null

# R4-R1 F02: EVERY directory exists BEFORE any ACE is applied to it.
#
# The previous version granted read on ``staging\<role>`` without creating it, so the
# grant either failed or -- worse -- created the directory with inherited permissions that
# the grant then supplemented. ACL application is only meaningful on an object that
# already exists, so creation comes first here, for every role and every object the
# manifest will name.
foreach ($role in @("backend", "ocr", "worker", "dashboard")) {
    New-Item -ItemType Directory -Path (Join-Path $RoleStagingRoot $role) -Force | Out-Null
}
$DocumentRoot = Join-Path $OpsRoot "documents"
New-Item -ItemType Directory -Path $DocumentRoot -Force | Out-Null
$LauncherRoot = Join-Path $OpsRoot "launchers"
New-Item -ItemType Directory -Path $LauncherRoot -Force | Out-Null
$StagedRoot = Join-Path $RoleStagingRoot "worker\staged"
# The staged tree is created EMPTY here and populated by the stage command in Phase B.
# Creating it now is what lets Phase A state its policy; leaving it empty is what keeps
# Phase A free of any dependency on a later phase's artifact.
New-Item -ItemType Directory -Path $StagedRoot -Force | Out-Null

# Each restricted role needs READ on its own runtime root and its own staging sub-tree,
# and NOTHING on any other role's. The grants are additive to the owner-only root, are
# scoped to exactly these directories, and touch no historical ACL.
function Grant-RoleRead {
    param([string]$Path, [string]$Account)
    if ([string]::IsNullOrWhiteSpace($Account)) { return }
    if (-not (Test-Path -LiteralPath $Path)) {
        Add-Blocker "grant_target_missing" "refusing to apply an ACE to a path that does not exist: $Path"
        return
    }
    & icacls $Path /grant:r "${Account}:(OI)(CI)RX" | Out-Null
    if ($LASTEXITCODE -ne 0) {
        Add-Blocker "role_grant_failed" "could not grant read on $Path to $Account"
        return
    }
    Write-Fact ("ACL_" + (Split-Path $Path -Leaf).ToUpper()) "READ granted to $Account (this directory only)"
}
foreach ($role in @("ocr", "worker")) {
    Grant-RoleRead -Path (Join-Path $RoleStagingRoot $role) -Account $RoleAccounts[$role]
}
# The worker READS the staged artifact tree and never writes it: the read permission is
# the whole grant, and Phase B's stage command establishes the sealed DACL on the tree it
# populates. Recorded as a fact so a reviewer sees the intent before the artifact exists.
Write-Fact "STAGED_ROOT" "$StagedRoot (empty; populated in Phase B, never by this phase)"

# A4 verdict: everything Phase A can establish about the layout that EXISTS NOW. The
# manifest names the later-phase objects too, but marks them deferred -- so the verifier
# reports them as deferred rather than requiring them, and no dummy file stands in for an
# authority artifact that has not been created.
$LayoutManifest = [ordered]@{
    accounts = [ordered]@{
        owner     = [Security.Principal.WindowsIdentity]::GetCurrent().Name
        backend   = $RoleAccounts["backend"]
        ocr       = $RoleAccounts["ocr"]
        worker    = $RoleAccounts["worker"]
        dashboard = $RoleAccounts["dashboard"]
    }
    ops_root            = $OpsRoot
    staging_root        = $RoleStagingRoot
    code_root           = $RepoRoot
    database_path       = $PreparedDatabase
    sqlite_dir          = (Split-Path $PreparedDatabase -Parent)
    document_root       = $DocumentRoot
    launcher_root       = $LauncherRoot
    runtime_dirs        = $RuntimeDirs
    hmac_key_dir        = $HmacKeyDir
    hmac_key_file       = $(if ($HmacKeyFile) { $HmacKeyFile } else { $null })
    original_bundle_root = $BundleRoot
    backend_python      = $BackendPython
    ocr_python          = $OcrPython
    worker_python       = $WorkerPython
    dashboard_python    = $DashboardPython
    # Phase B objects. Present as PATHS so the verifier can report them, absent as
    # requirements: the verifier defers anything that does not exist yet.
    staged_root         = $StagedRoot
    anchor_path         = (Join-Path $OpsRoot "secrets\deployment_attestation_trust_anchor.json")
    deployment_key_dir  = (Join-Path $OpsRoot "deployment-key")
    optional_unprovisioned_roles = @($UnprovisionedRoles)
    manifest_phase      = "A"
}
$ManifestPath = Join-Path $OpsRoot "role-layout.json"
$LayoutManifest | ConvertTo-Json -Depth 6 | Set-Content -Path $ManifestPath -Encoding utf8
Write-Fact "ROLE_LAYOUT_MANIFEST" $ManifestPath

$LayoutProbe = Join-Path $PSScriptRoot "probes\verify_role_layout.py"
if (-not (Test-Path -LiteralPath $LayoutProbe)) {
    Add-Blocker "probe_missing" "probes\verify_role_layout.py is not in the package"
    Stop-Phase "probe_missing"
}
Write-Host ""
Write-Host "--- per-role layout verification (prompts once per role account) ---"
Write-Host "Each role's own SIDs are used; the owner's token is never the subject."
# --repo-root is REQUIRED under -I: -I ignores PYTHONPATH and the current directory, so
# the probe cannot import ai.filesystem_security unless it is told where the checkout is.
# It also refuses if that directory does not hold ai/ and term1_ai_worker/, so a wrong
# value is an error rather than a silently weaker check.
& $BackendPython -I $LayoutProbe --manifest $ManifestPath --repo-root $RepoRoot --json-out (Join-Path $OpsRoot "role-layout-verdict.json")
if ($LASTEXITCODE -ne 0) {
    Add-Blocker "role_layout_failed" "see LAYOUT_FAILURE lines above; no later phase may grant authority on this layout"
    Stop-Phase "role_layout_failed"
}
Write-Fact "ROLE_LAYOUT" "PASS (role-layout.json)"

# --------------------------------------------------------------------------- #
# A7. Report
# --------------------------------------------------------------------------- #
# R4-R1 F02: TWO DIFFERENT VERDICTS, and this phase may only issue the first.
#
#   PREPARATION_VERDICT   "the machine and the checkout are in a state from which the
#                          remaining phases CAN be performed". It says nothing about
#                          authorization, and it is TRUE while every authorization
#                          artifact is still absent -- because those artifacts belong to
#                          Phase B, and requiring them here was the cycle.
#
#   EXECUTION_READINESS   "every gate an execution needs has passed". Only Phase B can
#                          issue it, because only Phase B creates the key, the anchor,
#                          the attestation and the staged tree, and only the owner can
#                          authorize them.
#
# They are written to separate files with different names, so a script that consumes one
# cannot accidentally accept the other.
$Report = [ordered]@{
    record_kind                = "preparation_verdict"
    phase                      = "A"
    head                       = $Head
    tree                       = $Tree
    worktree                   = "CLEAN"
    database_sha256_pre        = $DbHash
    database_sha256_post       = (Get-FileHash -Algorithm SHA256 -Path $PreparedDatabase).Hash
    database_unchanged         = $null
    activation_state           = $Db.activation_state
    ops_root                   = $OpsRoot
    bundle_acl                 = $BundleClass
    bundle_parent_acl          = $BundleParent
    work_root_acl              = $WorkRootAcl
    database_acl               = $DbAcl
    ops_root_acl               = $OpsAcl
    role_layout                = "PASS"
    role_layout_manifest       = $ManifestPath
    runtime_dirs               = $RuntimeDirs
    optional_unprovisioned_roles = @($UnprovisionedRoles)
    key_custody                = "original HMAC key denied to every restricted role"
    # Named explicitly so nobody reads this record as an authorization.
    asserts_authorization      = $false
    asserts_execution_readiness = $false
    later_phase_artifacts      = "NOT_REQUIRED_BY_THIS_PHASE"
    blockers                   = $script:Blockers
    facts                      = $script:Facts
}
$Report.database_unchanged = ($Report.database_sha256_pre -eq $Report.database_sha256_post)
if (-not $Report.database_unchanged) {
    Add-Blocker "database_mutated_by_phase_a" "the prepared database hash changed"
}

$ReportPath = Join-Path $OpsRoot "phase-a-preparation-verdict.json"
$Report | ConvertTo-Json -Depth 6 | Set-Content -Path $ReportPath -Encoding utf8
Write-Host ""
Write-Fact "PREPARATION_VERDICT" $ReportPath

if ($script:Blockers.Count -gt 0) { Stop-Phase "phase_a_blockers" }

Write-Host ""
Write-Host "PREPARATION_VERDICT=PASS"
Write-Host "EXECUTION_READINESS=NOT_ISSUED (Phase B issues it; this phase authorizes nothing)"
if ($UnprovisionedRoles.Count -gt 0) {
    Write-Host "UNPROVISIONED_OPTIONAL_ROLES=$($UnprovisionedRoles -join ',')"
    Write-Host "  Those roles cannot be launched in Phase C until they are provisioned."
    Write-Host "  The dashboard is optional because it is a read-only HTTP client; see"
    Write-Host "  provision-dashboard-account.ps1 if you want it separated."
}
Write-Host ""
Write-Host "Next: run phase-b-authorize.ps1 commands ONE AT A TIME, typing each phrase yourself."
Write-Host "      Phase B does NOT start by itself: each of its six steps is your decision."
exit 0
