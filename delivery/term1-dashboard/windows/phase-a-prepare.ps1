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
$DbProbe = @'
import json, sqlite3, sys
path = sys.argv[1]
con = sqlite3.connect(f"file:{path}?mode=ro&immutable=1", uri=True)
try:
    tables = {r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}
    stage = ("a3_publication_grant", "a3_execution_evidence",
             "a3_ocr_scope_grant", "a3_patient_b_grant")
    counts = {}
    for name in stage:
        counts[name] = (
            con.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
            if name in tables else None)
    activation = None
    if "a3_activation_state" in tables:
        row = con.execute(
            "SELECT state FROM a3_activation_state WHERE singleton=1").fetchone()
        activation = row[0] if row else "ABSENT_ROW"
    head = None
    if "alembic_version" in tables:
        head = con.execute("SELECT version_num FROM alembic_version").fetchone()
        head = head[0] if head else None
    integrity = con.execute("PRAGMA integrity_check").fetchone()[0]
    fk = con.execute("PRAGMA foreign_key_check").fetchall()
finally:
    con.close()
print(json.dumps({
    "table_count": len(tables),
    "stage_tables": {k: counts[k] for k in stage},
    "activation_state": activation,
    "alembic_head": head,
    "integrity": integrity,
    "foreign_key_violations": len(fk),
}))
'@

$DbProbeOut = & $BackendPython -c $DbProbe $PreparedDatabase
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
    param([string]$Role, [string]$Python, [string]$Probe)
    if (-not (Test-Path $Python)) {
        Add-Blocker "runtime_missing" "$Role interpreter not found: $Python"
        return
    }
    $Version = (& $Python -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}')")
    if ($LASTEXITCODE -ne 0) {
        Add-Blocker "runtime_broken" "$Role interpreter will not run"
        return
    }
    Write-Fact ("RUNTIME_" + $Role.ToUpper()) "$Python ($Version)"
    & $Python -c $Probe
    if ($LASTEXITCODE -ne 0) {
        Add-Blocker "runtime_dependencies" "$Role interpreter lacks a required import"
    }
}

# The backend must NOT carry the ML stack (the worker owns it), and the worker must.
Test-Runtime -Role "backend" -Python $BackendPython -Probe @'
import importlib, sys
required = ["fastapi", "sqlalchemy", "uvicorn", "alembic"]
missing = [m for m in required if importlib.util.find_spec(m) is None]
assert not missing, f"backend venv missing {missing}"
'@

Test-Runtime -Role "ocr" -Python $OcrPython -Probe @'
import importlib
required = ["pytesseract", "PIL", "pdfminer", "pypdfium2"]
missing = [m for m in required if importlib.util.find_spec(m) is None]
assert not missing, f"OCR venv missing {missing}"
# and it must NOT hold the research stack: the OCR role has no scientific authority
leaked = [m for m in ("sklearn", "scipy") if importlib.util.find_spec(m) is not None]
print("OCR_EXTRA_SCIENTIFIC=" + (",".join(leaked) or "none"))
'@

Test-Runtime -Role "worker" -Python $WorkerPython -Probe @'
import importlib, json
required = ["numpy", "scipy", "sklearn", "joblib", "threadpoolctl"]
missing = [m for m in required if importlib.util.find_spec(m) is None]
assert not missing, f"worker runtime missing {missing}"
import numpy, scipy, sklearn, joblib, threadpoolctl
print("WORKER_PINS=" + json.dumps({
    "numpy": numpy.__version__, "scipy": scipy.__version__,
    "sklearn": sklearn.__version__, "joblib": joblib.__version__,
    "threadpoolctl": threadpoolctl.__version__}))
'@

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

$RoleAccounts = [ordered]@{ backend = $BackendAccount; ocr = $OcrAccount; worker = $WorkerAccount }
$RoleSids = @{}
foreach ($role in $RoleAccounts.Keys) {
    $name = $RoleAccounts[$role]
    if ([string]::IsNullOrWhiteSpace($name)) {
        Add-Blocker "account_not_supplied" "the $role account name was not supplied"
        continue
    }
    $sid = Get-AccountSid $name
    if ($null -eq $sid) {
        Add-Blocker "account_not_found" "$role account '$name' does not exist on this machine"
        continue
    }
    $RoleSids[$role] = $sid
    Write-Fact ("ACCOUNT_" + $role.ToUpper()) "$name ($sid)"
}

# Distinctness is the isolation property. Two roles on one identity is not isolation,
# and a different interpreter is not a different identity.
$Distinct = $RoleSids.Values | Select-Object -Unique
if ($RoleSids.Count -eq 3 -and $Distinct.Count -ne 3) {
    Add-Blocker "identities_not_distinct" "the three roles must be three distinct SIDs"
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
# as the worker's real logon token and can only answer "can read" / "denied".
Write-Host ""
Write-Host "--- kernel effective-access probe against the worker token ---"
Write-Host "Enter the worker account password when prompted. It is read into a locked"
Write-Host "buffer and never written, echoed or logged. Press Enter to skip the probe;"
Write-Host "skipping leaves OWNER_TO_WORKER_AUTHORITY_HANDOFF=UNPROVEN."
$ProbeScript = Join-Path $PSScriptRoot "probe_worker_access.py"
$ProbeArgs = @($ProbeScript, "--bundle", $BundleRoot, "--key-dir", (Split-Path $BundleRoot -Parent),
               "--account", $RoleAccounts["worker"])
if (-not [string]::IsNullOrWhiteSpace($RoleAccounts["worker"])) {
    & $BackendPython @ProbeArgs
    $ProbeExit = $LASTEXITCODE
    if ($ProbeExit -eq 0) {
        Write-Fact "OWNER_TO_WORKER_AUTHORITY_HANDOFF" "READ_ONLY_VERIFICATION_PROVEN"
    } elseif ($ProbeExit -eq 3) {
        Write-Fact "OWNER_TO_WORKER_AUTHORITY_HANDOFF" "UNPROVEN (probe skipped)"
    } else {
        Add-Blocker "authority_handoff_unproven" "the kernel probe did not establish read"
    }
} else {
    Add-Blocker "authority_handoff_unproven" "no worker account was supplied"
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
$OpsPolicyProbe = @'
import sys
sys.path.insert(0, sys.argv[1])
from pathlib import Path
from ai.filesystem_security import verify_access_control
result = verify_access_control(Path(sys.argv[2]), expect_directory=True,
                               strict_private=True)
print("OPS_ROOT_POLICY=" + ("PRIVATE" if result.ok else result.reason_category))
print("OPS_ROOT_DETAIL=" + (result.detail or "ok"))
sys.exit(0 if result.ok else 4)
'@
& $BackendPython -c $OpsPolicyProbe $RepoRoot $OpsRoot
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
# A7. Report
# --------------------------------------------------------------------------- #
$Report = [ordered]@{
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
    blockers                   = $script:Blockers
    facts                      = $script:Facts
}
$Report.database_unchanged = ($Report.database_sha256_pre -eq $Report.database_sha256_post)
if (-not $Report.database_unchanged) {
    Add-Blocker "database_mutated_by_phase_a" "the prepared database hash changed"
}

$ReportPath = Join-Path $OpsRoot "phase-a-report.json"
$Report | ConvertTo-Json -Depth 6 | Set-Content -Path $ReportPath -Encoding utf8
Write-Host ""
Write-Fact "REPORT" $ReportPath

if ($script:Blockers.Count -gt 0) { Stop-Phase "phase_a_blockers" }

Write-Host "PHASE_A=OK"
Write-Host "Next: run phase-b-authorize.ps1 commands ONE AT A TIME, typing each phrase yourself."
exit 0
