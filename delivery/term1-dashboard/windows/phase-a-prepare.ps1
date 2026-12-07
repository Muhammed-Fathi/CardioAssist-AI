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
    # F03: MANDATORY. The pristine prepared-database check cannot be optional: a phase
    # that will copy the database must first prove the source is the approved artifact,
    # and "the hash matched when someone last looked" is not that proof. There is no
    # default, because defaulting it to "skip" is how an optional gate becomes no gate.
    [Parameter(Mandatory = $true)][string]$ExpectedDatabaseSha256,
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
    # Optional: the dashboard's own interpreter. Absent when the role is not provisioned,
    # which is the owner's current state. Declared so reading it is not a StrictMode error.
    [string]$DashboardPython = "",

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

function Invoke-ScopedGit {
    <#
        R2C item 4: revision verification that works regardless of which account owns
        the checkout.

        Windows Git refuses a repository owned by a different account ("detected dubious
        ownership"), and every revision check in this deployment is exposed to that: the
        candidate is downloaded by the owner, this script may be elevated under a
        different administrative account, and the protected copy is read later by three
        restricted roles. Trust is therefore granted PER INVOCATION and PER PATH, with
        ``-c safe.directory=<this repository>``. A machine-wide ``safe.directory=*`` would
        switch the protection off for every repository on the machine -- including ones
        this deployment never selected -- so it is never used.

        ``GIT_OPTIONAL_LOCKS=0`` covers the other failure: a read-only checkout makes
        ``status`` fail on an index refresh it does not need. ``GIT_TERMINAL_PROMPT=0``
        keeps a credential prompt from hanging a non-interactive run.
    #>
    param(
        [Parameter(Mandatory = $true)][string] $Repository,
        [Parameter(Mandatory = $true)][string[]] $Arguments
    )

    $scoped = @("-c", ("safe.directory=" + $Repository), "-C", $Repository) + $Arguments
    $previousLocks = $env:GIT_OPTIONAL_LOCKS
    $previousPrompt = $env:GIT_TERMINAL_PROMPT
    $previousCeiling = $env:GIT_CEILING_DIRECTORIES
    $env:GIT_OPTIONAL_LOCKS = "0"
    $env:GIT_TERMINAL_PROMPT = "0"
    # Never walk above the checkout: a stray repository in a parent directory must not be
    # discovered and reported as this one.
    $env:GIT_CEILING_DIRECTORIES = Split-Path -Parent $Repository
    try {
        $output = & git @scoped 2>&1
        $code = $LASTEXITCODE
    } finally {
        $env:GIT_OPTIONAL_LOCKS = $previousLocks
        $env:GIT_TERMINAL_PROMPT = $previousPrompt
        $env:GIT_CEILING_DIRECTORIES = $previousCeiling
    }
    if ($code -ne 0) {
        throw ("git_failed: {0} exited {1}: {2}" -f ($Arguments -join " "), $code, ($output -join "; "))
    }
    return (($output | ForEach-Object { "$_" }) -join "`n").Trim()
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

# --------------------------------------------------------------------------- #
# A0. The canonical layout -- resolved FIRST, before anything uses it.
#
# R4-R2 F01 (second correction): $ProbeRoot and $Canonical were REFERENCED at the resource
# creation and manifest steps, but ASSIGNED in the probe section that runs after them.
# Under Set-StrictMode -Version Latest that is a deterministic execution blocker -- every
# run of Phase A on Windows would have stopped at the first $ProbeRoot with
# "The variable '$ProbeRoot' cannot be retrieved because it has not been set".
#
# It was introduced by moving the probe block to fix the probe-before-provisioning order:
# the assignments travelled with the block they were written for, leaving their consumers
# upstream. So the ordering rule this phase now follows is stated as a sequence, and a test
# asserts assignment-before-use for every variable that crosses a section boundary:
#
#   1. resolve the layout            (this block)
#   2. create the protected resources
#   3. apply permissions
#   4. build the manifest from the paths created in 2
#   5. run the probes, which examine what 2-4 produced
#   6. issue the verdict
# --------------------------------------------------------------------------- #
$OpsRoot = Join-Path (Split-Path $WorkRoot -Parent) ((Split-Path $WorkRoot -Leaf) + "-Ops")
$Canonical = & $BackendPython -I (Join-Path $PSScriptRoot "deployment_contract.py") `
    --print-layout --ops-root $OpsRoot --repo-root $RepoRoot | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or $null -eq $Canonical) {
    Add-Blocker "layout_contract_unavailable" "deployment_contract.py did not return a layout"
    Stop-Phase "layout_contract_unavailable"
}
$ProbeRoot = $Canonical.probe_root
Write-Fact "LAYOUT_CONTRACT" "resolved from deployment_contract.py (one derivation for the phase)"
Write-Fact "PROBE_ROOT" $ProbeRoot

# --------------------------------------------------------------------------- #
# Git for the RESTRICTED roles: resolved here, as the owner, and recorded.
# --------------------------------------------------------------------------- #
# The three restricted roles run with a SANITIZED PATH -- %SystemRoot%\system32;%SystemRoot%
# -- and Git for Windows installs git.exe under its own tree, not into system32. The
# revision readers shell out to Git, so under the restricted account every revision read
# would fail with FileNotFoundError, and a path-scoped safe.directory cannot help: trust is
# irrelevant when the executable cannot be found.
#
# It is resolved ONCE, here, by an account that can see it, and then RECORDED. Phase C
# puts this one directory on each role's PATH and names the executable explicitly. The
# alternative -- widening the restricted PATH -- would have put an arbitrary set of tools
# in front of the worker to fix a single dependency.
$GitCommand = Get-Command git -CommandType Application -ErrorAction SilentlyContinue |
    Select-Object -First 1
if ($null -eq $GitCommand) {
    Add-Blocker "git_unavailable" "git is not on this machine's PATH; the revision readers cannot run under any role"
    $GitExecutable = ""
    $GitDirectory  = ""
} else {
    $GitExecutable = $GitCommand.Source
    $GitDirectory  = Split-Path -Parent $GitExecutable
    Write-Fact "GIT_EXECUTABLE" $GitExecutable
    Write-Fact "GIT_DIRECTORY" $GitDirectory
    # The restricted roles must be able to EXECUTE it. Recorded as a fact so a reviewer can
    # see which binary the later phases will run rather than inferring it from a PATH.
    try {
        $gitAcl = Get-Acl -LiteralPath $GitExecutable
        Write-Fact "GIT_ACL_OWNER" $gitAcl.Owner
    } catch {
        Write-Fact "GIT_ACL_OWNER" "UNREADABLE"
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

try {
    $Head = (Invoke-ScopedGit -Repository $RepoRoot -Arguments @("rev-parse", "HEAD"))
    $Tree = (Invoke-ScopedGit -Repository $RepoRoot -Arguments @("rev-parse", "HEAD^{tree}"))

    Write-Fact "HEAD" $Head
    Write-Fact "TREE" $Tree
    Write-Fact "APPROVED_COMMIT" $ApprovedCommit
    Write-Fact "APPROVED_TREE" $ApprovedTree

    if ($Head -ne $ApprovedCommit) { Add-Blocker "commit_mismatch" "HEAD is not the approved commit" }
    if ($Tree -ne $ApprovedTree)   { Add-Blocker "tree_mismatch"   "tree is not the approved tree" }
    if ($script:Blockers.Count -gt 0) { Stop-Phase "identity_mismatch" }

    # A dirty tree cannot be the approved revision: the activation gate and the
    # signed admission both resolve the SAME cleanliness rule and would refuse.
    $Dirty = (Invoke-ScopedGit -Repository $RepoRoot -Arguments @("status", "--porcelain"))
    if ($Dirty) {
        Write-Fact "WORKTREE" "DIRTY"
        Add-Blocker "working_tree_dirty" "the activation gate refuses a dirty checkout"
        Stop-Phase "working_tree_dirty"
    }
    Write-Fact "WORKTREE" "CLEAN"
}
catch [System.Management.Automation.RuntimeException] {
    # Invoke-ScopedGit throws when git itself is unavailable or refuses the repository.
    Stop-Phase "git_unavailable"
}

# --------------------------------------------------------------------------- #
# A2. The prepared database: identity and pristine stage state, read-only
# --------------------------------------------------------------------------- #
if (-not (Test-Path $PreparedDatabase)) {
    Add-Blocker "database_missing" $PreparedDatabase
    Stop-Phase "database_missing"
}

$DbHash = (Get-FileHash -Algorithm SHA256 -Path $PreparedDatabase).Hash
# The approved value is compared case-insensitively because a hash is a hex string, not a
# token: Get-FileHash emits uppercase and an owner may paste either case. The comparison
# itself is exact.
$ExpectedDatabaseSha256 = $ExpectedDatabaseSha256.Trim().ToUpperInvariant()
if ($DbHash -ne $ExpectedDatabaseSha256) {
    Add-Blocker "prepared_database_not_pristine" ("the prepared database is not the approved artifact: expected {0}, found {1}" -f $ExpectedDatabaseSha256, $DbHash)
    Stop-Phase "prepared_database_not_pristine"
}
Write-Fact "PREPARED_DATABASE_PRISTINE" "$DbHash (matches the approved value)"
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

# --------------------------------------------------------------------------- #
# A5a. Local group membership, read defensively
# --------------------------------------------------------------------------- #
# R2C-4 native membership correction. The previous one-liner was
#
#     $members = Get-LocalGroupMember -Group $g.Name -ErrorAction SilentlyContinue
#     if ($members.SID.Value -contains $RoleSids[$role]) { $g.Name }
#
# and it stopped the owner's run at the first group with NO members:
#
#     PropertyNotFoundStrict: The property 'SID' cannot be found on this object.
#
# Under Set-StrictMode -Version Latest, $members is $null for an empty group, so reading
# .SID threw. Two further defects of the same shape had not surfaced yet, because the run
# never got past the first one:
#
#   * -ErrorAction SilentlyContinue made an enumeration FAILURE indistinguishable from an
#     empty group, so "the query was denied" was recorded as "not a member". That is the
#     dangerous direction: it would quietly clear a role that IS an administrator.
#   * "Administrators" is a LOCALIZED display name. On any non-English Windows the
#     containment test never matches and the administrator blocker never fires.
#
# Three outcomes must therefore stay distinct:
#
#   empty group         -> Ok = $true,  Sids = @()    (a real answer: nobody is in it)
#   members             -> Ok = $true,  Sids = @(...) (every member's SID)
#   query could not run -> Ok = $false                (UNKNOWN, never "nobody")
#
# A member whose own SID cannot be read collapses the answer to unknown too: a partial list
# that happens to omit the role is precisely the false negative this correction removes.
function Get-GroupMemberSids {
    param([Parameter(Mandatory = $true)][string]$GroupName)

    $result = [pscustomobject]@{ Ok = $false; Sids = @(); Error = $null }
    try {
        # @() materializes the result, so an empty group is an EMPTY ARRAY and never $null.
        $members = @(Get-LocalGroupMember -Group $GroupName -ErrorAction Stop)
    }
    catch {
        $result.Error = $_.Exception.Message
        return $result
    }
    $sids = New-Object System.Collections.Generic.List[string]
    foreach ($member in $members) {
        # Explicit, per-member extraction -- a singleton collection and a multiple-member
        # collection take the same path, so neither shape is special-cased.
        $value = $null
        try { $value = $member.SID.Value } catch { $value = $null }
        if ([string]::IsNullOrWhiteSpace($value)) {
            $result.Error = "a member of '$GroupName' has no readable SID"
            return $result
        }
        $sids.Add($value)
    }
    $result.Ok = $true
    $result.Sids = $sids.ToArray()
    return $result
}

# The built-in Administrators group keeps this SID on every locale. Its display name does
# not, which is why the name was never a safe identity for it.
$AdministratorsSid = "S-1-5-32-544"

# Membership would silently defeat the isolation even with distinct SIDs.
try {
    $LocalGroups = @(Get-LocalGroup -ErrorAction Stop)
}
catch {
    $LocalGroups = @()
    Add-Blocker "local_group_enumeration_failed" ("could not enumerate local groups: " + $_.Exception.Message)
}
if ($LocalGroups.Count -eq 0 -and $script:Blockers.Count -eq 0) {
    Add-Blocker "local_group_enumeration_empty" "no local groups were returned, so membership cannot be established"
}

foreach ($role in $RoleSids.Keys) {
    # whoami reports the CALLING user's groups, so it cannot answer this for another
    # account. Enumerate the local groups and test the account's SID in each.
    $roleSid = $RoleSids[$role]
    $memberOf = New-Object System.Collections.Generic.List[string]
    $unreadable = New-Object System.Collections.Generic.List[string]
    $isAdministrator = $false

    foreach ($group in $LocalGroups) {
        $groupSid = $null
        try { $groupSid = $group.SID.Value } catch { $groupSid = $null }
        if ([string]::IsNullOrWhiteSpace($groupSid)) {
            $unreadable.Add($group.Name + " (group SID unreadable)")
            continue
        }

        $membership = Get-GroupMemberSids -GroupName $group.Name
        if (-not $membership.Ok) {
            # Unknown, not "absent". Fail closed instead of clearing the role.
            $unreadable.Add($group.Name + " [" + $groupSid + "]: " + $membership.Error)
            continue
        }
        if ($membership.Sids -contains $roleSid) {
            $memberOf.Add($group.Name + " [" + $groupSid + "]")
            if ($groupSid -eq $AdministratorsSid) { $isAdministrator = $true }
        }
    }

    Write-Fact ("GROUPS_" + $role.ToUpper()) ($memberOf -join ",")
    if ($unreadable.Count -gt 0) {
        Add-Blocker "group_membership_unreadable" ($role + ": membership of " + $unreadable.Count + " local group(s) could not be read: " + ($unreadable -join "; "))
    }
    if ($isAdministrator) {
        Add-Blocker "role_is_administrator" ($role + " is a member of the built-in Administrators group " + $AdministratorsSid)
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
    if (-not (Test-Path -LiteralPath $Path)) {
        Add-Blocker "custody_path_missing" "$Label not found"
        return "MISSING"
    }
    $DescribeScript = Join-Path $PSScriptRoot "describe_acl.py"
    $ClassifyScript = Join-Path $PSScriptRoot "classify_acl.py"

    $json = & $BackendPython -I $DescribeScript $Path
    if ($LASTEXITCODE -ne 0) {
        # The reader's own code, not a generic phrase: "could not be read" hid whether the
        # path was wrong, the descriptor was malformed, or a SID would not convert.
        $reason = ($json | Out-String).Trim()
        Add-Blocker "custody_read_failed" "$Label ACL could not be read: $reason"
        return "UNREADABLE"
    }
    $DescriptorJson = ($json | Out-String).Trim()

    # R2C-4 custody transport correction. The descriptor is piped in WHOLE, on stdin, as
    # UTF-8. It used to go on the command line -- and only $sd.aces was sent at all, so
    # classify_acl.py received an ACE collection where it expected the descriptor:
    #
    #   * several ACEs  -> a JSON array; list.get() does not exist; every classification
    #                      failed, which is what the owner observed on all four resources;
    #   * ONE ACE       -> ConvertTo-Json emits a bare object, parsing succeeded, "aces"
    #                      was absent, the empty ACE list classified as PROTECTED, and a
    #                      resource nobody had examined was reported private;
    #   * no ACEs       -> the same silent PROTECTED.
    #
    # PowerShell 5.1 also re-quotes arguments passed to a native command, so raw JSON was
    # never intact by the time Python saw it. Nothing about the descriptor touches the
    # command line any more, and the three collection shapes are one code path.
    # No encoding is forced. describe_acl.py emits SIDs, integers and booleans, so the
    # document is pure ASCII by construction -- and ASCII is encoded identically by
    # PowerShell 5.1's default ($OutputEncoding = ASCII) and by PowerShell 7's (UTF-8).
    # Touching $OutputEncoding here would change how every later native call in this
    # script is fed, to buy nothing.
    $ClassifyOutput = $DescriptorJson | & $BackendPython -I $ClassifyScript 2>&1
    $ClassifyExit = $LASTEXITCODE

    $Class = ($ClassifyOutput | Out-String).Trim()
    if ($ClassifyExit -ne 0) {
        # The classifier names the cause. Swallowing it behind "classification failed" is
        # how a null DACL and a truncated descriptor looked like the same problem.
        Add-Blocker "custody_classify_failed" "$Label classification refused: $Class"
        return "UNCLASSIFIED"
    }

    $sd = $DescriptorJson | ConvertFrom-Json
    $protected = if ($sd.protected) { "protected" } else { "INHERITED" }
    Write-Fact $Label ("$Class ($protected DACL; dacl_present=$($sd.dacl_present); dacl_is_null=$($sd.dacl_is_null); aces=$(@($sd.aces).Count))")
    return $Class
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
# The kernel effective-access probe runs LATER, after the layout has been provisioned.
#
# It has to: it asks the kernel whether the worker can read the disposable probe resource
# and cannot read the original key, and neither the resource nor its ACE exists yet at this
# point in the phase. Running it here would have refused with "path missing" and been
# recorded as a probe failure rather than as the ordering bug it was.
Write-Host "PROBE_ORDER=deferred_until_after_provisioning"

if ($script:Blockers.Count -gt 0) { Stop-Phase "custody_preflight" }

# --------------------------------------------------------------------------- #
# A6. Fresh protected operational layout, beside - never inside - the work root
# --------------------------------------------------------------------------- #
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

# --------------------------------------------------------------------------- #
# A3. Provisioning a private resource: owner first, then an explicit DACL
# --------------------------------------------------------------------------- #
# The commands live in acl-provisioning.ps1 so that acl-preflight.ps1 exercises THE SAME
# ones rather than a copy. That file documents the three native details -- the asterisk on
# a numeric SID, elevated creation defaulting the owner to BUILTIN\Administrators, and the
# file/directory argument difference.
$AclLibrary = Join-Path $PSScriptRoot "acl-provisioning.ps1"
if (-not (Test-Path -LiteralPath $AclLibrary)) {
    Add-Blocker "acl_library_missing" "acl-provisioning.ps1 is not in the package"
    Stop-Phase "acl_library_missing"
}
. $AclLibrary

New-Item -ItemType Directory -Path $OpsRoot | Out-Null
Write-Fact "OPS_ROOT" $OpsRoot

# Restrict the new root BEFORE anything is created beneath it, so the children are born
# with the private DACL instead of inheriting a broad one and relying on a later
# propagation pass to clean them up.
try {
    Set-PrivateResourceAcl -Path $OpsRoot -Label "OPS_ROOT" -CustodianSid $OwnerSid -Container | Out-Null
}
catch {
    Add-Blocker "acl_provisioning_failed" "$_"
    Add-Blocker "ops_root_acl" "could not restrict the new ops root"
    Stop-Phase "ops_root_acl"
}
foreach ($sub in @("logs", "secrets", "launchers", "probes")) {
    $SubPath = Join-Path $OpsRoot $sub
    New-Item -ItemType Directory -Path $SubPath | Out-Null
    # These are protected resources: an elevated process creates them owned by
    # BUILTIN\Administrators unless the owner is set. The DACL would inherit correctly;
    # the OWNER would not.
    try {
        Set-PrivateResourceAcl -Path $SubPath -Label ("OPS_" + $sub.ToUpper()) -CustodianSid $OwnerSid -Container | Out-Null
    }
    catch {
        Add-Blocker "acl_provisioning_failed" "$_"
        Add-Blocker "ops_subdir_acl" "could not secure $SubPath"
    }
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
    CAI_CUSTODIAN_SID            the OWNER account's SID, which the staged tree's custody
                                 policy names as custodian. REQUIRED: the builder takes it
                                 keyword-only, and Phase C sets it. Omitting it here was
                                 an actual defect -- the launcher raised TypeError under
                                 the restricted account with output going to a log file.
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
    # The custodian SID is a FACT ABOUT AN ACCOUNT, not a claim about the bytes: a wrong
    # value simply fails the custody policy and admits nothing. It is passed explicitly
    # because the builder requires it -- see deployment_contract.unsupplied_parameters,
    # which is what caught its absence.
    custodian_sid=_require("CAI_CUSTODIAN_SID"),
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
#
# F02: these are NEW PROTECTED COPIES, not inherited directories.
#
# The defect F02 names is that a runtime under a parent share inherits a broad-group
# write allowance, and adding a direct RX or RW ACE for the role does not REMOVE that
# allowance -- so the directory is role-restricted in the manifest and writable by
# BUILTIN\Users in the kernel. The correction is not a stronger ACE on the old
# directory (that would mean rewriting a historical ACL, which is forbidden). It is to
# create the runtime INSIDE the already-private ops root, with inheritance disabled at
# creation, so the resulting DACL is composed here and contains no broad-group entry.
#
# Each role also gets its own TEMP. A protected runtime is decorative if the process
# still writes ``%TEMP%`` to a machine-wide directory that another role can write.
$RuntimeDirs = [ordered]@{}
$RoleTempDirs = [ordered]@{}
foreach ($role in @("backend", "ocr", "worker", "dashboard")) {
    $dir = Join-Path $OpsRoot ("runtime\" + $role)
    New-Item -ItemType Directory -Path $dir -Force | Out-Null
    # /inheritance:r plus the three custodial trustee grants: the DACL on this new
    # directory is exactly what is written here, so nothing inherited survives into it.
    try {
        Set-PrivateResourceAcl -Path $dir -Label ("RUNTIME_" + $role.ToUpper()) -CustodianSid $OwnerSid -Container | Out-Null
    }
    catch {
        Add-Blocker "acl_provisioning_failed" "$_"
        Add-Blocker "runtime_acl" "could not sever inheritance on $dir"
    }
    $RuntimeDirs[$role] = $dir

    $tmp = Join-Path $dir "tmp"
    New-Item -ItemType Directory -Path $tmp -Force | Out-Null
    try {
        Set-PrivateResourceAcl -Path $tmp -Label ("RUNTIME_TMP_" + $role.ToUpper()) -CustodianSid $OwnerSid -Container | Out-Null
    }
    catch {
        Add-Blocker "acl_provisioning_failed" "$_"
        Add-Blocker "runtime_acl" "could not sever inheritance on $tmp"
    }
    $RoleTempDirs[$role] = $tmp
}
Write-Fact "ROLE_RUNTIME_COPIES" "NEW under $OpsRoot (inheritance severed; no broad-group ACE)"
Write-Fact "ROLE_TEMP_DIRS" "NEW per role (TEMP/TMP are pointed here, not at %TEMP%)"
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

# The worker token is created BEFORE the grants, because one of the rows grants read on
# it. Creating it after the grant was how "grant a path that does not exist" happened.
$TokenPath = Join-Path $OpsRoot "secrets\worker.token"
if (-not (Test-Path -LiteralPath $TokenPath)) {
    $token = -join (1..64 | ForEach-Object {
        "0123456789abcdef"[(Get-Random -Maximum 16)]
    })
    Set-Content -Path $TokenPath -Value $token -NoNewline -Encoding ascii
    # A FILE: no (OI)(CI) -- icacls rejects inheritance flags on a file, and the
    # previous revision correctly omitted them. Ownership is set and read back here too.
    try {
        Set-PrivateResourceAcl -Path $TokenPath -Label "WORKER_TOKEN" -CustodianSid $OwnerSid | Out-Null
    }
    catch {
        Add-Blocker "acl_provisioning_failed" "$_"
        Add-Blocker "token_acl" "could not restrict the worker token file"
    }
}
$existingToken = (Get-Content $TokenPath -Raw).Trim()
if ($existingToken.Length -ne 64 -or $existingToken -notmatch '^[0-9a-f]{64}$') {
    Add-Blocker "worker_token_malformed" "the token file is not 64 lowercase hex characters"
}
Write-Fact "WORKER_TOKEN" "PRESENT (not displayed)"

# --------------------------------------------------------------------------- #
# The PROVISIONING GRANTS, from the shared contract.
#
# R4-R2 F02. The previous version created the directories, made the ops root
# owner-private, and granted RX on two staging sub-trees. That is not the access matrix the
# verifier requires, so the verifier could only report a failure -- and the operator's
# reasonable response to that failure would have been to loosen the verifier. A verifier
# must follow correct provisioning, not substitute for it.
#
# Every grant below is a row of deployment_contract.ACCESS_MATRIX. The same table is what
# verify_role_layout.py checks, so the two cannot describe different deployments. The
# script prints the table it applied, so a reviewer compares two lists rather than
# reconstructing permissions from a sequence of icacls calls.
# --------------------------------------------------------------------------- #

function Grant-RoleAccess {
    <#
        Grant one role one access MODE on one object.

        ADDITIVE and scoped: it never removes an ACE, never recurses into another role's
        tree, and never touches a historical deployment. The mode determines the icacls
        rights string, so the same four-mode vocabulary the verifier checks is the
        vocabulary used to provision -- rather than a second, looser list of rights.
    #>
    param([string]$Path, [string]$Account, [string]$Mode, [string]$Label)

    if ([string]::IsNullOrWhiteSpace($Account)) {
        # An absent optional identity is recorded, not granted. This is the dashboard on
        # the owner's machine: never provisioned, so never a prerequisite.
        Write-Fact ("GRANT_" + $Label.ToUpper()) "SKIPPED (no account supplied)"
        return
    }
    if (-not (Test-Path -LiteralPath $Path)) {
        Add-Blocker "grant_target_missing" "refusing to apply an ACE to a path that does not exist: $Path"
        return
    }
    # (OI)(CI) only applies to directories; on a file the inheritance flags are rejected.
    $isDirectory = (Get-Item -LiteralPath $Path).PSIsContainer
    $inherit = ""
    if ($isDirectory) { $inherit = "(OI)(CI)" }

    switch ($Mode) {
        "NO_ACCESS" {
            # Denial is a real ACE, not an absence. An absence inherits whatever an
            # ancestor grants, so "we did not grant it" is not the same as "it is denied".
            #
            # F02: this used to write (RX). Denying read and traverse does NOT deny
            # mutation -- an inherited Modify ACE still lets the holder create, replace
            # and delete inside the tree, and a read-only assertion reports the row as
            # denied while that is true. The mask below is the full protected-rights
            # bit set, so the denial covers write, append, delete, delete-child,
            # write-attributes, WRITE_DAC and WRITE_OWNER as well as read and execute.
            & icacls $Path /deny "${Account}:${inherit}(0x001F01FF)" | Out-Null
            if ($LASTEXITCODE -ne 0) { Add-Blocker "role_grant_failed" "could not deny $Mode on $Path to $Account" }
        }
        "READ_ONLY" {
            & icacls $Path /grant:r "${Account}:${inherit}RX" | Out-Null
            if ($LASTEXITCODE -ne 0) { Add-Blocker "role_grant_failed" "could not grant $Mode on $Path to $Account" }
        }
        "READ_WRITE" {
            # RX + write/append/EA/attributes, with DELETE_CHILD only for directories.
            # Do not grant DELETE, WRITE_DAC or WRITE_OWNER on this object.
            # DELETE_CHILD permits cleanup of children (including SQLite sidecars);
            # this is not a claim that every child is undeletable.
            $rights = if ($isDirectory) { "(0x001201FF)" } else { "(0x001201BF)" }
            & icacls $Path /grant:r "${Account}:${inherit}${rights}" | Out-Null
            if ($LASTEXITCODE -ne 0) { Add-Blocker "role_grant_failed" "could not grant $Mode on $Path to $Account" }
        }
        "PROTECTED_EXECUTABLE" {
            & icacls $Path /grant:r "${Account}:${inherit}RX" | Out-Null
            if ($LASTEXITCODE -ne 0) { Add-Blocker "role_grant_failed" "could not grant $Mode on $Path to $Account" }
        }
        default {
            Add-Blocker "grant_mode_unknown" "the contract names a mode this script cannot provision: $Mode"
        }
    }
    Write-Fact ("GRANT_" + $Label.ToUpper()) "$Mode -> $Account ($Path)"
}

# The disposable probe resource exists and is READ_ONLY to the worker, NO_ACCESS to the
# others. It is populated from a disposable source: a small file, never a copy of the
# owner's artifact, and never anything the deployment later depends on.
if (-not (Test-Path -LiteralPath $StagedRoot)) { New-Item -ItemType Directory -Path $StagedRoot -Force | Out-Null }
New-Item -ItemType Directory -Path $ProbeRoot -Force | Out-Null
$ProbePayload = Join-Path $ProbeRoot "probe-payload.txt"
if (-not (Test-Path -LiteralPath $ProbePayload)) {
    # Content is irrelevant and deliberately not derived from the artifact: the probe asks
    # whether this account can OPEN this object, not what is inside it.
    Set-Content -LiteralPath $ProbePayload -Value "disposable effective-access probe resource" -Encoding ascii
}
Write-Fact "PROBE_RESOURCE" "$ProbeRoot (disposable; not the owner's artifact)"

# --------------------------------------------------------------------------- #
# The TRAVERSAL probe's negative control: a SEPARATE resource, denied by construction
# --------------------------------------------------------------------------- #
# R2C-4 final binding. $ProbePayload above is INSIDE $ProbeRoot, and $ProbeRoot is granted
# READ_ONLY to the worker -- deliberately, because the worker-access probe must read it.
# So the worker can open that payload, and using it as --denied made the traversal probe
# demand TARGET_READ denial on the one file this phase exists to prove the worker CAN
# read. Deterministic contradiction: no correct deployment could satisfy it, and the
# failure looked like a permission defect rather than a composition defect.
#
# A negative control must therefore be a DIFFERENT object in a DIFFERENT subtree, with no
# ancestor that grants the worker anything. $ProbePayload is preserved exactly as it was:
# nothing about the worker-access probe changes.
#
# The parent below is a new child of the private ops root, which was restricted to
# owner / SYSTEM / Administrators with /inheritance:r. This phase does not rely on that
# inheritance either: it writes an explicit NO_ACCESS ACE for every restricted role,
# because -- as NO_ACCESS states elsewhere in this script -- "we did not grant it" is not
# "it is denied".
$NegativeControlRoot = Join-Path $OpsRoot "negative-control"
New-Item -ItemType Directory -Path $NegativeControlRoot -Force | Out-Null
$NegativeControl = Join-Path $NegativeControlRoot "denied-control.txt"
if (-not (Test-Path -LiteralPath $NegativeControl)) {
    # Content is irrelevant, and must not be derived from anything the deployment trusts.
    Set-Content -LiteralPath $NegativeControl -Value "disposable negative-control resource" -Encoding ascii
}
Write-Fact "NEGATIVE_CONTROL_RESOURCE" "$NegativeControl (disposable; no restricted-role access)"

# --- documents: backend READ_WRITE, OCR READ_ONLY, worker and dashboard denied -------
# OCR reads the document store and never writes it: the reviewed OCR worker scans a
# document and returns text. The previous verifier required READ_WRITE here, which the
# reviewed worker neither needs nor should hold.
Grant-RoleAccess -Path $DocumentRoot -Account $RoleAccounts["backend"] -Mode "READ_WRITE" -Label "DOCUMENTS_BACKEND"
Grant-RoleAccess -Path $DocumentRoot -Account $RoleAccounts["ocr"] -Mode "READ_ONLY" -Label "DOCUMENTS_OCR"
Grant-RoleAccess -Path $DocumentRoot -Account $RoleAccounts["worker"] -Mode "NO_ACCESS" -Label "DOCUMENTS_WORKER"
Grant-RoleAccess -Path $DocumentRoot -Account $RoleAccounts["dashboard"] -Mode "NO_ACCESS" -Label "DOCUMENTS_DASHBOARD"

# --- staging: each role reads its own sub-tree, denied every other --------------------
foreach ($role in @("ocr", "worker")) {
    Grant-RoleAccess -Path (Join-Path $RoleStagingRoot $role) -Account $RoleAccounts[$role] -Mode "READ_ONLY" -Label ("STAGING_" + $role.ToUpper())
}
foreach ($role in @("backend", "dashboard")) {
    Grant-RoleAccess -Path (Join-Path $RoleStagingRoot $role) -Account $RoleAccounts[$role] -Mode "NO_ACCESS" -Label ("STAGING_" + $role.ToUpper())
}
# The probe resource: the worker reads it, nobody else touches it.
Grant-RoleAccess -Path $ProbeRoot -Account $RoleAccounts["worker"] -Mode "READ_ONLY" -Label "PROBE_WORKER"
foreach ($role in @("backend", "ocr", "dashboard")) {
    Grant-RoleAccess -Path $ProbeRoot -Account $RoleAccounts[$role] -Mode "NO_ACCESS" -Label ("PROBE_" + $role.ToUpper())
}

# The negative control: NO restricted role may reach it, so the traversal probe's TARGET_*
# assertions are asking about a resource whose denial is independent of the probe payload's
# read-only grant. Every role is named, not just the one under test -- a control that only
# denies the worker would be a control shaped around the caller.
foreach ($role in @("backend", "ocr", "worker", "dashboard")) {
    Grant-RoleAccess -Path $NegativeControlRoot -Account $RoleAccounts[$role] -Mode "NO_ACCESS" -Label ("NEGATIVE_CONTROL_" + $role.ToUpper())
}

# --- per-role runtime: each role writes its OWN, denied every other ------------------
foreach ($role in @("backend", "ocr", "worker", "dashboard")) {
    $own = $RuntimeDirs[$role]
    Grant-RoleAccess -Path $own -Account $RoleAccounts[$role] -Mode "READ_WRITE" -Label ("RUNTIME_" + $role.ToUpper())
    # tmp was independently protected with inheritance disabled.
    $ownTemp = $RoleTempDirs[$role]
    Grant-RoleAccess -Path $ownTemp -Account $RoleAccounts[$role] -Mode "READ_WRITE" -Label ("RUNTIME_TMP_" + $role.ToUpper())
    foreach ($other in @("backend", "ocr", "worker", "dashboard")) {
        if ($other -eq $role) { continue }
        Grant-RoleAccess -Path $own -Account $RoleAccounts[$other] -Mode "NO_ACCESS" -Label ("RUNTIME_" + $role.ToUpper() + "_DENY_" + $other.ToUpper())
        Grant-RoleAccess -Path $ownTemp -Account $RoleAccounts[$other] -Mode "NO_ACCESS" -Label ("RUNTIME_TMP_" + $role.ToUpper() + "_DENY_" + $other.ToUpper())
    }
}

# --- protected RUNTIME COPIES: applied AFTER construction ---------------------------
#
# R2C-2 F02. This block used to run HERE, before the trees existed. Every branch of it
# tested for the destination first, so on a first run each one hit
# ``runtime_copy_missing`` and provisioned nothing -- and the phase then continued, built
# the trees, and reported on a layout whose executable ACLs had never been written.
#
# An ACE can only be applied to an object that exists, so the grants now sit after
# section A6c-2, which builds and executes each protected runtime. They are still
# applied before the manifest is written and before the kernel probe reads the result.
# --- launchers: executable by the roles that run them, mutable by nobody else --------
# NOT owner-only: a launcher the worker cannot execute cannot start the worker, and
# requiring both would be unsatisfiable.
foreach ($role in @("backend", "ocr", "worker")) {
    Grant-RoleAccess -Path $LauncherRoot -Account $RoleAccounts[$role] -Mode "PROTECTED_EXECUTABLE" -Label ("LAUNCHERS_" + $role.ToUpper())
}
Grant-RoleAccess -Path $LauncherRoot -Account $RoleAccounts["dashboard"] -Mode "NO_ACCESS" -Label "LAUNCHERS_DASHBOARD"

# --- the database: a byte-identical COPY in a directory this deployment owns ---------
#
# F02. The previous version ACLed the owner's database file and its directory in place.
# That is exactly the object the task forbids touching: `E:\CAI-URC-Final-01\urc.sqlite3`
# is the accepted prepared database, it must keep its SHA256, and this phase must not
# migrate, recreate, overwrite or activate it. It also could not have worked: SQLite
# creates -wal/-shm/-journal beside the file with names unknown in advance, so the
# DIRECTORY carries the requirement, and the owner's directory is not ours to restrict.
#
# So the deployment copies the file into the private ops root and works on the copy. The
# copy's directory can be restricted because this deployment created it, and the copy's
# hash is COMPARED to the original's -- so "unchanged" is measured on the file the owner
# cares about rather than asserted about the copy.
$DeploymentDbDir = Join-Path $OpsRoot "database"
New-Item -ItemType Directory -Path $DeploymentDbDir -Force | Out-Null
try {
    Set-PrivateResourceAcl -Path $DeploymentDbDir -Label "DEPLOYMENT_DATABASE_DIR" -CustodianSid $OwnerSid -Container | Out-Null
}
catch {
    Add-Blocker "acl_provisioning_failed" "$_"
    Add-Blocker "database_dir_acl" "could not sever inheritance on the deployment database directory"
}

$DeploymentDb = Join-Path $DeploymentDbDir "urc.sqlite3"
# Copy ONLY when the copy is absent: a subsequent run must not overwrite a database the
# deployment has since legitimately written to. A hash mismatch on an existing copy is
# reported, never repaired by copying over it.
if (-not (Test-Path -LiteralPath $DeploymentDb)) {
    Copy-Item -LiteralPath $PreparedDatabase -Destination $DeploymentDb -Force
    Write-Fact "DEPLOYMENT_DATABASE_COPY" "$DeploymentDb (byte copy of the prepared database)"
} else {
    Write-Fact "DEPLOYMENT_DATABASE_COPY" "$DeploymentDb (already present; not overwritten)"
}
$OriginalDbHashAtCopy = (Get-FileHash -Algorithm SHA256 -LiteralPath $PreparedDatabase).Hash
$CopyDbHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $DeploymentDb).Hash
Write-Fact "ORIGINAL_PREPARED_DATABASE" "$PreparedDatabase SHA256=$OriginalDbHashAtCopy"
Write-Fact "ORIGINAL_DATABASE_UNCHANGED" "SHA256 compared after this phase; the original is opened read-only to hash it"
if ($OriginalDbHashAtCopy -ne $ExpectedDatabaseSha256) {
    # The hash was already enforced above; this catches a change DURING the phase, which
    # is the only remaining way the source could stop being the approved artifact.
    Add-Blocker "prepared_database_changed_during_phase" "the prepared database hash changed while Phase A ran: expected $ExpectedDatabaseSha256, found $OriginalDbHashAtCopy"
}
Write-Host ""
Write-Host "The deployment database is a COPY. The original is never opened for writing:"
Write-Host "  original   : $PreparedDatabase"
Write-Host "  deployment : $DeploymentDb"
Write-Host "SQLite sidecars are created beside the COPY, inside the restricted directory."

foreach ($role in @("backend", "worker")) {
    Grant-RoleAccess -Path $DeploymentDbDir -Account $RoleAccounts[$role] -Mode "READ_WRITE" -Label ("DATABASE_DIR_" + $role.ToUpper())
    Grant-RoleAccess -Path $DeploymentDb -Account $RoleAccounts[$role] -Mode "READ_WRITE" -Label ("DATABASE_FILE_" + $role.ToUpper())
}
foreach ($role in @("ocr", "dashboard")) {
    Grant-RoleAccess -Path $DeploymentDbDir -Account $RoleAccounts[$role] -Mode "NO_ACCESS" -Label ("DATABASE_DIR_" + $role.ToUpper())
    Grant-RoleAccess -Path $DeploymentDb -Account $RoleAccounts[$role] -Mode "NO_ACCESS" -Label ("DATABASE_FILE_" + $role.ToUpper())
}

# --- the worker token: the two holders read it, nobody else -------------------------
foreach ($role in @("backend", "worker")) {
    Grant-RoleAccess -Path $TokenPath -Account $RoleAccounts[$role] -Mode "READ_ONLY" -Label ("TOKEN_" + $role.ToUpper())
}
foreach ($role in @("ocr", "dashboard")) {
    Grant-RoleAccess -Path $TokenPath -Account $RoleAccounts[$role] -Mode "NO_ACCESS" -Label ("TOKEN_" + $role.ToUpper())
}

# --- code: a PROTECTED COPY of the reviewed checkout, executable, never mutable -------
#
# F02. The previous version granted PROTECTED_EXECUTABLE on $RepoRoot -- the owner's
# clone -- and on the live interpreter binaries. That is an in-place ACL edit of
# resources this deployment does not own, which is exactly what the standing instruction
# forbids, and it is also unsatisfiable: the clone sits under a parent whose inherited
# ACEs include a broad-group write allowance, and ADDING a role ACE does not remove it.
# The verifier would then be forced to choose between reporting a permanent failure and
# relaxing its expectation -- and a verifier must follow correct provisioning, not
# substitute for it.
#
# So the deployment provisions its OWN copy. It is made from the verified commit into
# the private ops root, so it inherits nothing broad, and the restricted roles execute
# THAT. The owner's clone and the live interpreters keep their ACLs untouched; the copy
# is what satisfies the row, and no historical object is rewritten.
$SourceCheckout = $Canonical.source_checkout
if (Test-Path -LiteralPath $SourceCheckout) {
    # Never reuse a copy from a previous run: its DACL was composed for that run and it may
    # hold a different commit.
    Remove-Item -LiteralPath $SourceCheckout -Recurse -Force
}
New-Item -ItemType Directory -Path $SourceCheckout -Force | Out-Null
try {
    Set-PrivateResourceAcl -Path $SourceCheckout -Label "PROTECTED_SOURCE_CHECKOUT" -CustodianSid $OwnerSid -Container | Out-Null
}
catch {
    Add-Blocker "acl_provisioning_failed" "$_"
    Add-Blocker "source_copy_acl" "could not sever inheritance on the code copy"
}

# R2B item 1: a REAL Git checkout, not an archive.
#
# ``git archive`` was the previous implementation and it produced a tree the revision
# verifier cannot read. ``resolve_running_revision`` (activation) and ``_git_identity``
# (key CLI) both run ``git rev-parse``/``git status`` inside the source root; an archive
# has no ``.git``, so every command the owner authorizes would refuse with
# ``revision_unavailable`` -- after the authorization, under the restricted account.
# It also could not PROVE the copy was the reviewed revision, which is the property the
# protected-copy argument depends on.
#
# A cloned repository fixes both. It is cloned from the owner's checkout over ``file://``
# rather than from the network, so the copy is made from bytes the owner already has and
# the operation is local and repeatable. ``--no-hardlinks`` makes it independent: a hard
# linked clone would share objects with the owner's clone, so the DACL on the protected
# copy would not actually confine access to those bytes.
#
# The owner's checkout is only READ. ``--no-local`` is deliberately NOT used: it would
# re-pack the source and can write into it.
& git clone --no-hardlinks --quiet --no-checkout ("file:///" + ($RepoRoot -replace '\\', '/')) $SourceCheckout 2>&1 | Out-Host
if ($LASTEXITCODE -ne 0) {
    Add-Blocker "source_clone_failed" "git clone of $RepoRoot into $SourceCheckout failed"
    Stop-Phase "source_clone_failed"
}
Push-Location $SourceCheckout
try {
    # Detach onto the exact reviewed commit. A branch checkout would follow the branch and
    # could land somewhere else on a later fetch; a detached HEAD names one commit.
    & git checkout --quiet --detach $Head 2>&1 | Out-Host
    if ($LASTEXITCODE -ne 0) {
        Add-Blocker "source_checkout_failed" "the protected copy could not check out $Head"
        Stop-Phase "source_checkout_failed"
    }
} finally { Pop-Location }

# VERIFY the copy's identity with the SAME commands the later phases use. This is the
# check that makes "protected source" mean the reviewed source rather than "a tree that
# was made from something".
# Read through the scoped helper: the copy is made here but is EXECUTED later by
# restricted roles, and the ownership question is the same one Phase C faces.
try {
    $CopyHead = (Invoke-ScopedGit -Repository $SourceCheckout -Arguments @("rev-parse", "HEAD"))
    $CopyTree = (Invoke-ScopedGit -Repository $SourceCheckout -Arguments @("rev-parse", "HEAD^{tree}"))
    $CopyDirty = (Invoke-ScopedGit -Repository $SourceCheckout -Arguments @("status", "--porcelain"))
} catch {
    Add-Blocker "source_revision_unreadable" "the protected copy's revision could not be read: $_"
    $CopyHead = ""; $CopyTree = ""; $CopyDirty = ""
}
if ($CopyHead -ne $Head) {
    Add-Blocker "protected_source_head_mismatch" "the protected copy is at $CopyHead, not the reviewed $Head"
}
if ($CopyTree -ne $Tree) {
    Add-Blocker "protected_source_tree_mismatch" "the protected copy's tree is $CopyTree, not the reviewed $Tree"
}
if ($CopyDirty) {
    # A clone checked out onto a commit is clean unless something wrote to it. A dirty
    # protected copy fails ``resolve_running_revision`` with ``working_tree_not_clean``,
    # so this is checked here rather than discovered at activation.
    Add-Blocker "protected_source_dirty" "the protected copy is not clean: $CopyDirty"
}
Write-Fact "PROTECTED_SOURCE" "$SourceCheckout (git clone of $RepoRoot, detached at $CopyHead)"
Write-Fact "PROTECTED_SOURCE_REVISION" "head=$CopyHead tree=$CopyTree clean=$(if ($CopyDirty) { 'NO' } else { 'YES' })"
Write-Fact "PROTECTED_SOURCE_HAS_GIT" "$(Test-Path -LiteralPath (Join-Path $SourceCheckout '.git'))"

# Record the identity for the later phases, so they consume a recorded fact instead of
# re-deriving one. Phase B and Phase C compare their own revision against THIS file.
$ProtectedSourceRecord = $Canonical.source_revision_record
[ordered]@{
    record_kind     = "protected_source"
    source_checkout = $SourceCheckout
    source_origin   = $RepoRoot
    head            = $CopyHead
    tree            = $CopyTree
    clean           = $(if ($CopyDirty) { $false } else { $true })
    method          = "git clone --no-hardlinks from the owner's checkout; detached at the reviewed commit"
    original_modified = $false
} | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $ProtectedSourceRecord -Encoding utf8
Write-Fact "PROTECTED_SOURCE_RECORD" $ProtectedSourceRecord
Write-Fact "SOURCE_CHECKOUT_ORIGINAL" "$RepoRoot (read only; ACLs unchanged by this phase)"

foreach ($role in @("backend", "ocr", "worker", "dashboard")) {
    Grant-RoleAccess -Path $SourceCheckout -Account $RoleAccounts[$role] -Mode "PROTECTED_EXECUTABLE" -Label ("CODE_" + $role.ToUpper())
}
# The interpreters are read from the shared runtimes, whose ACLs are historical and are
# NOT modified. PROTECTED_EXECUTABLE requires "execute and no mutation" on the object the
# manifest names, so the interpreter each role runs is the one INSIDE the protected copy
# where that is true, and the historical interpreter is recorded as an input pin instead
# of being re-ACLed.
# R2B item 2: the HISTORICAL interpreters are INPUTS. They are read to build the
# protected copies and are then recorded as untouched; they are never what a role runs.
foreach ($pair in @(@("backend", $BackendPython), @("ocr", $OcrPython), @("worker", $WorkerPython))) {
    Write-Fact ("PYTHON_INPUT_" + $pair[0].ToUpper()) "$($pair[1]) (historical runtime; read only, ACLs NOT modified)"
}

# --------------------------------------------------------------------------- #
# A6c-2. Protected RUNTIME copies: an interpreter per role, built and RUN
# --------------------------------------------------------------------------- #
# Creating ``runtime\<role>`` establishes a writable DIRECTORY. It does not establish
# that an interpreter or its package closure exists inside it, and until now the manifest
# named the historical ``BackendPython``/``OcrPython``/``WorkerPython`` -- so the
# protected layout was arranged around runtimes the deployment did not own.
#
# ``probes\build_protected_runtime.py`` builds one per role and then executes it. The
# construction is the part that is easy to get wrong: a Windows venv is a LAUNCHER that
# resolves its base through ``pyvenv.cfg``, so copying a launcher without rewriting
# ``home`` produces a "protected" interpreter that runs the historical one. The probe
# rewrites ``home`` to the protected base and refuses unless the destination's own
# ``sys.prefix`` resolves inside the destination.
$ProtectedPython = [ordered]@{}
$RuntimeBuilder = Join-Path $PSScriptRoot "probes\build_protected_runtime.py"
if (-not (Test-Path -LiteralPath $RuntimeBuilder)) {
    Add-Blocker "probe_missing" "probes\build_protected_runtime.py is not in the package"
    Stop-Phase "probe_missing"
}
$RuntimePlan = @(
    @{ Role = "backend"; Source = $BackendPython; Expect = "3.11.9"
       Require = @("fastapi", "sqlalchemy", "uvicorn", "alembic", "httpx", "pydantic", "pypdfium2")
       # The backend environment contains scikit-learn 1.6.1. Presence confers no
       # authority; the import boundary attests that the application process never reaches
       # it. See the comment above.
       Forbid  = @() },
    @{ Role = "ocr"; Source = $OcrPython; Expect = "3.11.9"
       Require = @("pytesseract", "PIL", "pdfminer", "pypdfium2")
       # Deliberately NOT forbidding sklearn/scipy/cryptography. The owner's OCR
       # environment contains cryptography 50.0.2, and refusing the copy over it would
       # either block a correct environment or force someone to "fix" it by weakening this
       # list. What the OCR role must not DO is import them, and that is attested from the
       # source tree by --attest-import-boundary.
       Forbid  = @() },
    @{ Role = "worker"; Source = $WorkerPython; Expect = "3.12.9"
       Require = @("numpy", "scipy", "sklearn", "joblib", "threadpoolctl", "cryptography")
       Forbid  = @() }
)
foreach ($plan in $RuntimePlan) {
    $role = $plan.Role
    $destination = $Canonical.runtime_copies.$role
    Write-Host ""
    Write-Host "--- protected runtime: $role ---"
    # --attest-import-boundary points the builder at the source tree whose first-party
    # imports define this role's authority boundary. The boundary is a property of the
    # CODE, not of site-packages: the backend's historical interpreter contains
    # scikit-learn 1.6.1 and the OCR one contains cryptography 50.0.2, and neither role
    # imports either. Refusing on presence would have blocked a correct environment while
    # leaving the real question unasked.
    $buildArgs = @($RuntimeBuilder, "--role", $role, "--source", $plan.Source,
                   "--destination", $destination, "--expect-version", $plan.Expect,
                   "--attest-import-boundary", $SourceCheckout)
    foreach ($module in $plan.Require) { $buildArgs += @("--require", $module) }
    # --forbid is a CALLER'S refinement (do not ship the full ML stack into the OCR tree),
    # and it is kept only where it is a genuine selection requirement rather than a
    # boundary claim.
    foreach ($module in $plan.Forbid)  { $buildArgs += @("--forbid", $module) }
    & $BackendPython -I @buildArgs
    if ($LASTEXITCODE -ne 0) {
        Add-Blocker "protected_runtime_failed" "$role protected runtime could not be built and verified (see PROTECTED_RUNTIME_REFUSED above)"
        continue
    }
    # The builder verifies and records its actual interpreter, including standalone
    # Python at the runtime root rather than Scripts/python.exe.
    try {
        $runtimeRecord = Get-Content -LiteralPath (Join-Path $destination "protected-runtime.json") -Raw -Encoding UTF8 | ConvertFrom-Json
        $recordPython = [IO.Path]::GetFullPath([string]$runtimeRecord.python)
        $allowedPython = @(
            (Join-Path $destination "Scripts\python.exe"),
            (Join-Path $destination "python.exe")
        )
        if ($runtimeRecord.record_kind -ne "protected_runtime" -or
            $runtimeRecord.role -ne $role -or
            $runtimeRecord.source_modified -ne $false -or
            [IO.Path]::GetFullPath([string]$runtimeRecord.destination) -ne [IO.Path]::GetFullPath($destination) -or
            [IO.Path]::GetFullPath([string]$runtimeRecord.source_python) -ne [IO.Path]::GetFullPath($plan.Source) -or
            $recordPython -notin $allowedPython -or
            [IO.Path]::GetFullPath([string]$runtimeRecord.executable) -ne $recordPython -or
            -not (Test-Path -LiteralPath $recordPython -PathType Leaf)) {
            throw "runtime_record_identity_mismatch"
        }
        $ProtectedPython[$role] = $recordPython
        Write-Fact ("PROTECTED_PYTHON_" + $role.ToUpper()) $ProtectedPython[$role]
    } catch {
        Add-Blocker "protected_runtime_record_invalid" "$role : $($_.Exception.Message)"
    }
}

if ($script:Blockers.Count -gt 0) { Stop-Phase "protected_runtime_preflight" }

# --- the GIT installation: CHECKED, never modified -----------------------------------
#
# R2C-3 item 2. The previous revision called Grant-RoleAccess on the installed Git
# directory and executable. An additive ACE is still an ACL modification, and the owner's
# Git installation is not this deployment's to change -- the same rule that already
# protects the bundle, the key and the historical interpreters.
#
# The question is not "can we make it work" but "does it already work". Git for Windows
# installs under %ProgramFiles%, whose default DACL gives BUILTIN\Users read-and-execute,
# and every restricted role is a member of Users. So the check comes first, and only a
# negative result triggers the separately scoped alternative: a deployment-owned copy,
# built and verified like the interpreters.
#
# The probe records what it found rather than asserting what it expected.
if ($GitExecutable) {
    $gitDirectoryAcl = Get-Acl -LiteralPath $GitDirectory
    $gitFileAcl = Get-Acl -LiteralPath $GitExecutable
    $usersOnDirectory = @($gitDirectoryAcl.Access | Where-Object {
        $_.IdentityReference.Value -match 'BUILTIN\\Users|Everyone' -and
        $_.AccessControlType -eq 'Allow' -and
        ($_.FileSystemRights -match 'ReadAndExecute|Read|FullControl')
    })
    $usersOnFile = @($gitFileAcl.Access | Where-Object {
        $_.IdentityReference.Value -match 'BUILTIN\\Users|Everyone' -and
        $_.AccessControlType -eq 'Allow' -and
        ($_.FileSystemRights -match 'ReadAndExecute|Read|FullControl')
    })
    Write-Fact "GIT_DIRECTORY_READ_EXECUTE_FOR_USERS" $(if ($usersOnDirectory.Count) { "YES" } else { "NO" })
    Write-Fact "GIT_EXECUTABLE_READ_EXECUTE_FOR_USERS" $(if ($usersOnFile.Count) { "YES" } else { "NO" })
    Write-Fact "GIT_INSTALLATION_MODIFIED" "NO (verified in place; no ACE applied by this phase)"
    if (-not $usersOnDirectory.Count -or -not $usersOnFile.Count) {
        # NOT an ACE this phase applies. The alternative is a deployment-owned copy, which
        # is its own change to the layout and is left to a separately scoped decision.
        Add-Blocker "git_not_executable_by_restricted_roles" (
            "the installed Git at $GitExecutable does not grant read-and-execute to " +
            "BUILTIN\Users; a deployment-owned copy is required and is not created here")
    }
}

# --- protected RUNTIME COPIES: execute-and-read for the owning role, mutation for nobody
#
# Applied HERE, after A6c-2 built and executed each tree below. Order is the point:
# a grant on a tree the builder has not created is a grant on nothing.
#
# R2C item 2. These trees are the interpreters the roles actually run, and they had NO
# ACEs at all: the grants above cover `runtime\<role>`, which is the WRITABLE directory,
# not `runtimes\<role>`, which is the executable one. So the role could not execute the
# interpreter it was told to launch, while the layout check reported a protected runtime.
#
# The two trees are deliberately separate and must stay separate:
#   runtime\<role>   WRITABLE   logs, temp, anything the role writes
#   runtimes\<role>  EXECUTE    the interpreter and package closure, writable by nobody
# One directory cannot be both -- a role that can write the interpreter it runs can change
# what it executes, which is the whole thing PROTECTED_EXECUTABLE exists to prevent.
foreach ($role in @("backend", "ocr", "worker")) {
    $copy = $Canonical.runtime_copies.$role
    if (-not $copy -or -not (Test-Path -LiteralPath $copy)) {
        Add-Blocker "runtime_copy_missing" "$role protected runtime tree is absent: $copy"
        continue
    }
    Grant-RoleAccess -Path $copy -Account $RoleAccounts[$role] -Mode "PROTECTED_EXECUTABLE" -Label ("PROTECTED_RUNTIME_" + $role.ToUpper())
    foreach ($other in @("backend", "ocr", "worker", "dashboard")) {
        if ($other -eq $role) { continue }
        Grant-RoleAccess -Path $copy -Account $RoleAccounts[$other] -Mode "NO_ACCESS" -Label ("PROTECTED_RUNTIME_" + $role.ToUpper() + "_DENY_" + $other.ToUpper())
    }
    # The interpreter file itself is checked separately from its directory: a directory
    # that denies mutation does not imply its children do.
    $copyPython = $ProtectedPython[$role]
    if ($copyPython -and (Test-Path -LiteralPath $copyPython)) {
        Grant-RoleAccess -Path $copyPython -Account $RoleAccounts[$role] -Mode "PROTECTED_EXECUTABLE" -Label ("PROTECTED_RUNTIME_PYTHON_" + $role.ToUpper())
        # The TREES contain other roles' entries; every non-owner is denied.
        foreach ($other in @("backend", "ocr", "worker", "dashboard")) {
            if ($other -eq $role) { continue }
            Grant-RoleAccess -Path $copyPython -Account $RoleAccounts[$other] -Mode "NO_ACCESS" -Label ("PROTECTED_RUNTIME_PYTHON_" + $role.ToUpper() + "_DENY_" + $other.ToUpper())
        }
    } else {
        Add-Blocker "runtime_copy_python_missing" "$role interpreter is not inside its protected tree: $copyPython"
    }
}


# --- DELIBERATELY ABSENT: the original artifact, the original key, the deployment key
# Every restricted role is denied these. A DENY ACE is written rather than relying on
# absence, because absence inherits. The original artifact's own ACLs are NOT modified:
# these denials are on objects this deployment owns, and the artifact is protected by
# being outside this tree entirely.
Write-Fact "ORIGINAL_ARTIFACT_ACLS" "NOT MODIFIED (owner custody; worker denied in the matrix)"
Write-Fact "ORIGINAL_HMAC_KEY_GRANT" "NONE (no restricted role holds any right on it)"
# The worker READS the staged artifact tree and never writes it: the read permission is
# the whole grant, and Phase B's stage command establishes the sealed DACL on the tree it
# populates. Recorded as a fact so a reviewer sees the intent before the artifact exists.
Write-Fact "STAGED_ROOT" "$StagedRoot (empty; populated in Phase B, never by this phase)"

# A4 verdict: everything Phase A can establish about the layout that EXISTS NOW. The
# manifest names the later-phase objects too, but marks them deferred -- so the verifier
# reports them as deferred rather than requiring them, and no dummy file stands in for an
# authority artifact that has not been created.
# Ask the shared contract where everything is. A path computed here is a path the
# verifier will check; a path computed by hand is a second opinion.
# $Canonical was resolved once, at the top, and is used here unchanged: one derivation for
# the probe resource, the manifest and the grants.

$LayoutManifest = [ordered]@{
    accounts = [ordered]@{
        owner     = [Security.Principal.WindowsIdentity]::GetCurrent().Name
        backend   = $RoleAccounts["backend"]
        ocr       = $RoleAccounts["ocr"]
        worker    = $RoleAccounts["worker"]
        dashboard = $RoleAccounts["dashboard"]
    }
    # R4-R2: every path is derived from deployment_contract.Layout, so this manifest and
    # the verifier's expectations describe ONE layout. The previous manifest and the
    # verifier each spelled the paths out separately, which is how the staged root came to
    # mean two different directories in Phase B and Phase C.
    ops_root            = $OpsRoot
    staging_root        = $Canonical.staging_root
    probe_root          = $Canonical.probe_root
    # F02: the manifest names the objects the RESTRICTED ROLES use -- the protected
    # copies -- because those are what the verifier must evaluate. The owner's live
    # clone and prepared database are recorded separately as unmodified inputs, so a
    # reviewer can see both the object that was protected and the object that was left
    # exactly as it was.
    code_root           = $SourceCheckout
    database_path       = $DeploymentDb
    sqlite_dir          = $DeploymentDbDir
    document_root       = $Canonical.document_root
    launcher_root       = $Canonical.launcher_root
    runtime_dirs        = $RuntimeDirs
    role_temp_dirs      = $RoleTempDirs
    # R2C item 2 / R2C-2 F01: the EXECUTABLE trees, distinct from the writable ones
    # above. The verifier must evaluate these, because they are what the roles launch.
    #
    # This is a DIRECTORY map: one protected interpreter tree per role. It deliberately
    # does NOT also carry the interpreter FILE paths -- those are `protected_python`
    # below. The previous revision put both under this one name, which made the same
    # hashtable literal declare `runtime_copies` twice; in PowerShell a duplicate key in
    # a hashtable literal is a PARSE-TIME error, so the phase could not run at all.
    runtime_copies      = $(if ($ProtectedPython.Count) {
        $t = [ordered]@{}
        foreach ($r in @("backend", "ocr", "worker")) { $t[$r] = $Canonical.runtime_copies.$r }
        $t
    } else { $null })
    worker_token        = $Canonical.worker_token
    hmac_key_dir        = $HmacKeyDir
    hmac_key_file       = $(if ($HmacKeyFile) { $HmacKeyFile } else { $null })
    original_bundle_root = $BundleRoot
    # Inputs this phase READ but did not re-ACL. Named so "we did not touch it" is a
    # record rather than an omission.
    owner_repo_root          = $RepoRoot
    owner_prepared_database  = $PreparedDatabase
    owner_database_sha256    = $ExpectedDatabaseSha256
    # The historical interpreters, read to build the copies and left exactly as found.
    historical_backend_python = $BackendPython
    historical_ocr_python     = $OcrPython
    historical_worker_python  = $WorkerPython
    # The protected source identity, so the later phases compare against a RECORDED value
    # rather than re-deriving one from a working tree that may have changed.
    # R2C-2: the Git the restricted roles will invoke. Resolved by the owner, recorded, and
    # consumed by Phase C -- never re-derived under an account that cannot see it.
    git_executable            = $(if ($GitExecutable) { $GitExecutable } else { $null })
    git_directory             = $(if ($GitDirectory) { $GitDirectory } else { $null })
    protected_source          = $SourceCheckout
    protected_source_head     = $CopyHead
    protected_source_tree     = $CopyTree
    protected_source_record   = $Canonical.source_revision_record
    # The operational database is the COPY; the owner's database is the preserved source.
    operational_database      = $DeploymentDb
    preserved_source_database = $PreparedDatabase
    # R2B item 2: the manifest names the PROTECTED interpreters -- the ones the roles
    # actually run -- not the historical inputs they were built from. The historical
    # paths are recorded separately below as read-only inputs.
    backend_python      = $ProtectedPython["backend"]
    ocr_python          = $ProtectedPython["ocr"]
    worker_python       = $ProtectedPython["worker"]
    # R2C-2 F01: the interpreter PATHS, as their own key. `runtime_copies` above is the
    # TREE each interpreter lives in; this is the file inside it. Two different objects,
    # two different permissions (the tree must be traversable, the file executable), and
    # therefore two different names -- never one literal declaring the same key twice.
    protected_python    = $(if ($ProtectedPython.Count) { @{} + $ProtectedPython } else { $null })
    # The dashboard interpreter is OPTIONAL, exactly like the dashboard account: on the
    # owner's machine there is no fourth role, so there is no fourth python. Emitting a
    # null here is correct and the verifier reports it as NOT_NAMED rather than failing --
    # which is why this must not be a variable that was never assigned. Under
    # Set-StrictMode, reading an undeclared $DashboardPython would stop the phase.
    dashboard_python    = $(if ($DashboardPython) { $DashboardPython } else { $null })
    # Phase B objects. Present as PATHS so the verifier can report them, absent as
    # requirements: the verifier defers anything that does not exist yet.
    staged_root         = $Canonical.staged_root
    anchor_path         = $Canonical.anchor
    deployment_key_dir  = $Canonical.deployment_key_dir
    optional_unprovisioned_roles = @($UnprovisionedRoles)
    manifest_phase      = "A"
}
$ManifestPath = Join-Path $OpsRoot "role-layout.json"
$LayoutManifest | ConvertTo-Json -Depth 6 | Set-Content -Path $ManifestPath -Encoding utf8
Write-Fact "ROLE_LAYOUT_MANIFEST" $ManifestPath

# --------------------------------------------------------------------------- #
# The kernel effective-access probe, AFTER provisioning.
#
# R4-R2 F01: this is the decisive check, and it now asks the right questions of the right
# objects. It runs here because it needs the layout to exist:
#
#   * the worker CAN read the disposable probe resource (READ_ONLY, and no mutation right);
#   * the worker CANNOT read the ORIGINAL bundle or the ORIGINAL HMAC key.
#
# The previous version ran before any directory existed and pointed --bundle at the
# owner's artifact, so it simultaneously required the worker to read the original bundle
# and required access the verifier then declared forbidden. Both ends are now rows of
# deployment_contract.ACCESS_MATRIX, so a layout satisfying the probe satisfies the
# verifier by construction.
# --------------------------------------------------------------------------- #
Write-Host ""
Write-Host "--- kernel effective-access probe against the worker token ---"
Write-Host "Enter the worker account password when prompted. It is read into a locked"
Write-Host "buffer and never written, echoed or logged."
Write-Host ""
# $OpsRoot, $Canonical and $ProbeRoot were resolved at the TOP of this script, before any
# use. They are NOT resolved here: by this point the resources exist and the manifest has
# been built FROM them, so re-resolving would be a second derivation of paths the phase has
# already acted on.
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
    # R4-R2 F01: --bundle is the DISPOSABLE probe resource, NOT $BundleRoot.
    #
    # The previous version passed the ORIGINAL owner-private artifact here, which required
    # the worker to hold read on it -- while verify_role_layout.py simultaneously required
    # NO_ACCESS on that same path for that same worker. The two requirements were mutually
    # incompatible, so the procedure could never pass. The probe's job is "the worker can
    # read a protected read-only resource and cannot mutate it". The original artifact is
    # not that resource: every restricted role must be denied it, and its ACLs are not
    # this deployment's to change.
    #
    # --key-file is passed when the key is present so the FILE's own ACE is checked too;
    # a directory that denies read does not imply its children do.
    # Keep the resolved account for ACL operations. The accepted parser permits an
    # unqualified local name, but not a Unicode machine qualifier. Use that form
    # only if the named local account has the already resolved worker SID.
    $WorkerProbeAccount = $RoleAccounts["worker"]
    $LocalWorker = Get-LocalUser -Name "cai-a1-stage-worker" -ErrorAction SilentlyContinue
    if ($null -ne $LocalWorker -and $LocalWorker.SID.Value -eq $RoleSids["worker"]) {
        $WorkerProbeAccount = $LocalWorker.Name
    }
    $ProbeArgs = @($ProbeScript, "--bundle", $ProbeRoot,
                   "--key-dir", $HmacKeyDir, "--account", $WorkerProbeAccount,
                   "--expected-sid", $RoleSids["worker"])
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
# A6e. NATIVE container-traversal control (R2C-3 item 1)
# --------------------------------------------------------------------------- #
# The layout verifier classifies DACLs. It cannot decide whether a role can actually
# descend through the strict-private ops root, because Windows decides that in the I/O
# manager during IRP_MJ_CREATE using SeChangeNotifyPrivilege -- not by an AccessCheck on
# each intermediate directory. So the question is put to Windows directly, under the
# role's real token, against real resources.
#
# It is a MANDATORY control, and skipping it is a blocker: "we could not tell" must never
# read as "it works".
$TraversalProbe = Join-Path $PSScriptRoot "probe_container_traversal.py"
if (-not (Test-Path -LiteralPath $TraversalProbe)) {
    Add-Blocker "probe_missing" "probe_container_traversal.py is not in the package"
    Stop-Phase "probe_missing"
}
if ([string]::IsNullOrWhiteSpace($RoleAccounts["worker"])) {
    Add-Blocker "container_traversal_unproven" "no worker account was supplied"
} else {
    Write-Host ""
    Write-Host "--- native container-traversal control (as the worker account) ---"
    Write-Host "This opens real descendant handles under the restricted token. It does NOT"
    Write-Host "modify any ACL, and traversal is never treated as authority to read or"
    Write-Host "mutate a protected target: every mutation below is required to FAIL."
    # The REACHABLE resource is the worker's own protected runtime interpreter: an object
    # the role must be able to run, beneath the same private root, with no ACE of its own
    # on any ancestor.
    #
    # R2C-4 item 1: the DENIED target was $Canonical.deployment_key_dir, which belongs to
    # PHASE B and does not exist during Phase A -- so the probe refused with
    # resource_absent before it tested anything. A negative control must be a resource that
    # EXISTS and that this phase is entitled to test.
    #
    # R2C-4 final binding: the first correction then used $ProbePayload, which was wrong
    # for a subtler reason. That file lives inside $ProbeRoot, which grants the worker
    # READ_ONLY so the worker-access probe can read it -- so the probe was told to require
    # a denial on the one resource it must be able to read. The two probes were pointed at
    # each other's resources.
    #
    # The negative control is now $NegativeControl: a separate disposable file under its own
    # subtree of the private ops root, with an explicit NO_ACCESS ACE for every restricted
    # role and no ancestor that grants the worker anything. The reachable target and the
    # denied target are two objects, in two subtrees, with independently written DACLs --
    # and the SAME worker account is the subject of both halves.
    $TraversalArgs = @(
        $TraversalProbe,
        "--role", "worker",
        "--account", $WorkerProbeAccount,
        "--expected-sid", $RoleSids["worker"],
        "--container", $OpsRoot,
        "--deny-listing", $OpsRoot,
        "--reachable", $ProtectedPython["worker"],
        "--denied", $NegativeControl,
        "--json-out", (Join-Path $OpsRoot "container-traversal-verdict.json")
    )
    & $BackendPython -I @TraversalArgs
    switch ($LASTEXITCODE) {
        0 {
            # R2C-4 item 4: the claim names the account it was made about. A run against
            # the worker says nothing about the backend, the OCR role or the dashboard, and
            # must not be recorded as though it did.
            Write-Fact "CONTAINER_TRAVERSAL" "PASS for the WORKER account only (single-account control)"
            Write-Fact "NATIVE_ISOLATION_ACCEPTANCE" "NOT_CLAIMED (worker-only; each role needs its own run)"
        }
        3 {
            Add-Blocker "container_traversal_skipped" "the mandatory native control was not run"
        }
        default {
            Add-Blocker "container_traversal_failed" "see DESCENDANT_* / TARGET_* / INCONCLUSIVE lines above"
        }
    }
}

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
    git_executable             = $(if ($GitExecutable) { $GitExecutable } else { $null })
    git_directory              = $(if ($GitDirectory) { $GitDirectory } else { $null })
    bundle_acl                 = $BundleClass
    bundle_parent_acl          = $BundleParent
    work_root_acl              = $WorkRootAcl
    database_acl               = $DbAcl
    ops_root_acl               = $OpsAcl
    role_layout                = "PASS"
    role_layout_manifest       = $ManifestPath
    runtime_dirs               = $RuntimeDirs
    # --- R2B item 3: the authoritative operational-resource record ------------- #
    # Phase B and Phase C consume these strings. They are validated against
    # deployment_contract.PREPARATION_RESOURCE_KEYS before this file is written, so a
    # key a later phase needs cannot be absent from what this phase produced.
    protected_source           = $SourceCheckout
    protected_source_head      = $CopyHead
    protected_source_tree      = $CopyTree
    protected_source_record    = $Canonical.source_revision_record
    backend_python             = $ProtectedPython["backend"]
    ocr_python                 = $ProtectedPython["ocr"]
    worker_python              = $ProtectedPython["worker"]
    operational_database       = $DeploymentDb
    preserved_source_database  = $PreparedDatabase
    # Phase B compares the preserved source against this. Absent, the preserved-mode check
    # would be asked to verify against an empty expected hash -- and "no expected hash"
    # must never read as "unchanged".
    owner_database_sha256      = $ExpectedDatabaseSha256
    # The protected interpreter per role, as recorded by the builder. Phase B carries these
    # forward; a later phase reading a role's runtime must not have to guess which of the
    # two trees on disk is the protected one.
    runtime_copies             = $(if ($ProtectedPython.Count) { @{} + $ProtectedPython } else { $null })
    role_temp_dirs             = $RoleTempDirs
    launcher_root              = $Canonical.launcher_root
    staging_root               = $Canonical.staging_root
    staged_root                = $Canonical.staged_root
    worker_token               = $Canonical.worker_token
    deployment_key_dir         = $Canonical.deployment_key_dir
    anchor_path                = $Canonical.anchor
    attestation_path           = $Canonical.attestation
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
# R2B item 3: a record that a later phase cannot consume is not a preparation verdict.
# Checked here, where the phase can still refuse, rather than discovered at Phase C.
$Report | ConvertTo-Json -Depth 8 | Set-Content -Path $ReportPath -Encoding utf8
& $BackendPython -I (Join-Path $PSScriptRoot "deployment_contract.py") --preparation $ReportPath --ops-root $OpsRoot --repo-root $RepoRoot
if ($LASTEXITCODE -ne 0) {
    Add-Blocker "preparation_record_incomplete" "the verdict does not name every resource a later phase consumes (see PREPARATION_MISSING_KEY above)"
}
# And every resource that must EXIST by the end of Phase A must actually exist. A recorded
# path that is absent is worse than an absent key: it reads as provisioned.
foreach ($name in @("protected_source", "backend_python", "ocr_python", "worker_python",
                    "operational_database", "launcher_root", "staging_root", "staged_root",
                    "worker_token")) {
    $value = $Report[$name]
    if (-not $value) { continue }
    if (-not (Test-Path -LiteralPath $value)) {
        Add-Blocker ("resource_missing_" + $name) "the verdict names $name=$value but it does not exist"
    }
}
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
