<#
.SYNOPSIS
    Read-only preflight for the native ownership and DACL commands Phase A runs.

.DESCRIPTION
    Phase A failed on the owner's machine at the first ops-root ACL with

        No mapping between account names and security IDs was done.

    because icacls was handed a bare numeric SID. This script proves the correction on a
    machine before Phase A reaches a real deployment root, and it is the ONLY way to prove
    it without running Phase A: it executes the same function, from the same file, against
    resources it creates for the purpose.

    What it does NOT do
    -------------------
    It does not touch, read or modify any existing deployment resource. Everything it
    creates lives under a fresh GUID-named directory in %TEMP% and is deleted on success.
    It reads no account, no subscription, no bundle and no database. It is safe to run at
    any time, including after a failed Phase A, and it does not consume the fresh
    deployment identity the next Phase A attempt needs.

    How the result is judged
    ------------------------
    Not by this script's own opinion. Ownership is read back through Get-Acl, and the DACL
    is decided by the ACCEPTED verifier -- probes\check_ops_root_policy.py for the
    directory, describe_acl.py + classify_acl.py for the file -- which is the same code
    that judged the owner's four custody classifications.

    Native exit codes are checked after every icacls call. A probe that cannot tell a
    failure from a success is not a probe.

.EXAMPLE
    powershell -NoProfile -ExecutionPolicy Bypass -File acl-preflight.ps1

.EXAMPLE
    powershell -NoProfile -ExecutionPolicy Bypass -File acl-preflight.ps1 `
        -Python "E:\CardioAssist-Term1-Shell\.venv\Scripts\python.exe"

.NOTES
    PRIVILEGE=standard. Run it the way the owner runs Phase A, elevated or not: the point
    is to see what that context produces, and the ownership read-back reports which one it
    was.
#>

[CmdletBinding()]
param(
    # The interpreter used for the accepted verifier. Any Python 3.9+ with the repository
    # importable works; the backend venv is the natural default on the owner's machine.
    [string]$Python = "python",

    # Leave the probe tree on disk for inspection. It is removed on success otherwise.
    [switch]$KeepResources
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$script:Failures = New-Object System.Collections.ArrayList
$script:Probes = 0

$ProbeRoot = ""
$ProbeDir = ""
$ProbeFile = ""
$CustodianSid = ""
$CustodianName = ""
# windows -> term1-dashboard -> delivery -> repository root. check_ops_root_policy.py
# inserts this on sys.path to import ai.filesystem_security, so being one level short
# would fail the verifier for a reason that has nothing to do with the DACL.
$RepoRoot = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))
$AclLibrary = Join-Path $PSScriptRoot "acl-provisioning.ps1"
$Verifier = Join-Path $PSScriptRoot "probes\check_ops_root_policy.py"
$DescribeScript = Join-Path $PSScriptRoot "describe_acl.py"
$ClassifyScript = Join-Path $PSScriptRoot "classify_acl.py"

function Add-ProbeFailure {
    param([string]$Code, [string]$Detail)
    $script:Probes = $script:Probes + 1
    [void]$script:Failures.Add("FAIL $Code :: $Detail")
    Write-Host "FAIL $Code :: $Detail"
}

function Add-ProbePass {
    param([string]$Code, [string]$Detail)
    $script:Probes = $script:Probes + 1
    Write-Host "PASS $Code :: $Detail"
}

function Stop-Preflight {
    param([string]$Code, [string]$Detail)
    Write-Host "ACL_PREFLIGHT_RESULT=REFUSED"
    Write-Host "ACL_PREFLIGHT_REFUSAL=$Code"
    Write-Host "ACL_PREFLIGHT_DETAIL=$Detail"
    Write-Host "ACL_PREFLIGHT_EXIT=2"
    exit 2
}

# --------------------------------------------------------------------------- #
# P0. Preconditions
# --------------------------------------------------------------------------- #
if ($PSVersionTable.PSVersion.Major -lt 5) {
    Stop-Preflight "windows_powershell_5_required" "found PowerShell $($PSVersionTable.PSVersion)"
}
if (-not (Test-Path -LiteralPath $AclLibrary)) {
    Stop-Preflight "acl_library_missing" "acl-provisioning.ps1 is not beside this script"
}
foreach ($required in @($Verifier, $DescribeScript, $ClassifyScript)) {
    if (-not (Test-Path -LiteralPath $required)) {
        Stop-Preflight "verifier_missing" "required file not found: $required"
    }
}

. $AclLibrary

$CustodianSid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$CustodianName = [Security.Principal.WindowsIdentity]::GetCurrent().Name

$ProbeRoot = Join-Path $env:TEMP ("cai-acl-preflight-" + [guid]::NewGuid().ToString("N"))
if (Test-Path -LiteralPath $ProbeRoot) {
    Stop-Preflight "probe_root_exists" "$ProbeRoot already exists; refusing to reuse it"
}
New-Item -ItemType Directory -Path $ProbeRoot | Out-Null

$ProbeDir = Join-Path $ProbeRoot "probe-dir"
$ProbeFile = Join-Path $ProbeRoot "probe-file.txt"
New-Item -ItemType Directory -Path $ProbeDir | Out-Null
Set-Content -LiteralPath $ProbeFile -Value "acl preflight" -Encoding ASCII

Write-Host "ACL_PREFLIGHT_ROOT=$ProbeRoot"
Write-Host "ACL_PREFLIGHT_CUSTODIAN_NAME=$CustodianName"
Write-Host "ACL_PREFLIGHT_CUSTODIAN_SID=$CustodianSid"

# --------------------------------------------------------------------------- #
# P1/P2. The defect itself, reproduced and then corrected, on the probe directory.
# --------------------------------------------------------------------------- #
# The negative control is the whole reason this preflight exists: a bare numeric SID must
# FAIL, and the failure must be visible in the exit code. If this "passes", icacls is not
# resolving principals the way the correction assumes and the rest of the run means nothing.
#
# This is the ONE place where a failure is expected, so it is the one place where the
# error preference is softened -- and it is softened around the call, not for the script.
# icacls writes its diagnostic to STDERR. In Windows PowerShell 5.1 a native command's
# stderr becomes a non-terminating ErrorRecord once it is merged with 2>&1, and under
# ErrorActionPreference = "Stop" that record can terminate the run: the probe would die
# instead of reporting, and the diagnostic the owner needs would be lost in a stack trace.
# "Continue" here records the output and the exit code; the "finally" restores the strict
# preference before anything else runs, so real provisioning keeps its Stop semantics.
$BareOutput = ""
$BareExit = -1
$PreferenceBeforeControl = $ErrorActionPreference
$ErrorActionPreference = "Continue"
try {
    $BareOutput = (& icacls $ProbeDir /grant:r "S-1-5-18:(OI)(CI)R" 2>&1 | Out-String).Trim()
    $BareExit = $LASTEXITCODE
}
finally {
    $ErrorActionPreference = $PreferenceBeforeControl
}
if ($BareExit -lt 0) {
    Add-ProbeFailure "bare_numeric_sid_not_executed" ("icacls could not be run at all: " + $BareOutput)
}
elseif ($BareExit -eq 0) {
    Add-ProbeFailure "bare_numeric_sid_accepted" ("icacls accepted an unprefixed SID and exited 0: " + $BareOutput)
}
else {
    Add-ProbePass "bare_numeric_sid_rejected" ("exit " + $BareExit + " :: " + $BareOutput)
}

# The positive control stays under the script's Stop preference -- a provisioning failure
# here is a real failure and must not be softened. It is still wrapped, because a probe that
# crashes instead of reporting is worth nothing: a terminating error becomes a recorded
# FAIL with the message that caused it, and no error preference is changed to achieve that.
$StarOutput = ""
$StarExit = -1
try {
    $StarOutput = (& icacls $ProbeDir /grant:r "*S-1-5-18:(OI)(CI)R" 2>&1 | Out-String).Trim()
    $StarExit = $LASTEXITCODE
}
catch {
    $StarOutput = "terminating error: $_"
}
if ($StarExit -ne 0) {
    Add-ProbeFailure "asterisk_numeric_sid_rejected" ("icacls rejected '*S-1-5-18' and exited " + $StarExit + ": " + $StarOutput)
} else {
    Add-ProbePass "asterisk_numeric_sid_accepted" ("exit 0 :: " + $StarOutput)
}

# --------------------------------------------------------------------------- #
# P3/P4/P5. Directory: provision, read the owner back, ask the accepted verifier.
# --------------------------------------------------------------------------- #
try {
    $DirDetail = Set-PrivateResourceAcl -Path $ProbeDir -Label "PREFLIGHT_DIR" -CustodianSid $CustodianSid -Container
    Add-ProbePass "provision_directory" $DirDetail
}
catch {
    Add-ProbeFailure "provision_directory_failed" "$_"
}

# GetOwner([SecurityIdentifier]).Value, not .Owner: the Owner property may return a
# RESOLVED ACCOUNT NAME, and comparing a name to a SID is false on a correct machine.
$DirOwner = (Get-Acl -LiteralPath $ProbeDir).GetOwner(
    [System.Security.Principal.SecurityIdentifier]
).Value
if ($DirOwner -eq $CustodianSid) {
    Add-ProbePass "directory_owner_is_custodian" ("owner " + $DirOwner)
} else {
    Add-ProbeFailure "directory_owner_not_custodian" ("owner is " + $DirOwner + ", expected " + $CustodianSid)
}

$VerifierOutput = (& $Python -I $Verifier $RepoRoot $ProbeDir 2>&1 | Out-String).Trim()
$VerifierExit = $LASTEXITCODE
if ($VerifierExit -eq 0) {
    Add-ProbePass "directory_dacl_accepted_verifier" ($VerifierOutput -replace "`r?`n", " | ")
} else {
    Add-ProbeFailure "directory_dacl_rejected_by_verifier" ("exit " + $VerifierExit + " :: " + ($VerifierOutput -replace "`r?`n", " | "))
}

# --------------------------------------------------------------------------- #
# P6/P7/P8/P9. File: same provisioning, no inheritance flags, classified not inferred.
# --------------------------------------------------------------------------- #
try {
    $FileDetail = Set-PrivateResourceAcl -Path $ProbeFile -Label "PREFLIGHT_FILE" -CustodianSid $CustodianSid
    Add-ProbePass "provision_file" $FileDetail
}
catch {
    Add-ProbeFailure "provision_file_failed" "$_"
}

$FileOwner = (Get-Acl -LiteralPath $ProbeFile).GetOwner(
    [System.Security.Principal.SecurityIdentifier]
).Value
if ($FileOwner -eq $CustodianSid) {
    Add-ProbePass "file_owner_is_custodian" ("owner " + $FileOwner)
} else {
    Add-ProbeFailure "file_owner_not_custodian" ("owner is " + $FileOwner + ", expected " + $CustodianSid)
}

# (OI)(CI) on a FILE is the other half of the argument-syntax defect: icacls rejects it,
# and a file that silently kept an inheritance flag would grant to children it never has.
$FileFlags = (Get-Acl -LiteralPath $ProbeFile).Access | ForEach-Object {
    [string]$_.InheritanceFlags + "/" + [string]$_.PropagationFlags
}
$UnexpectedFlags = @($FileFlags | Where-Object { $_ -ne "None/None" })
if ($UnexpectedFlags.Count -eq 0) {
    Add-ProbePass "file_has_no_inheritance_flags" ("rules: " + $FileFlags.Count + ", all None/None")
} else {
    Add-ProbeFailure "file_has_inheritance_flags" ("file ACEs carry inheritance flags: " + ($UnexpectedFlags -join ", "))
}

$FileDescriptor = & $Python -I $DescribeScript $ProbeFile
$DescribeExit = $LASTEXITCODE
if ($DescribeExit -ne 0) {
    Add-ProbeFailure "file_descriptor_unreadable" ("describe_acl.py exited " + $DescribeExit + ": " + (($FileDescriptor | Out-String).Trim()))
} else {
    $FileVerdict = (($FileDescriptor | Out-String).Trim() | & $Python -I $ClassifyScript 2>&1 | Out-String).Trim()
    $ClassifyExit = $LASTEXITCODE
    if ($ClassifyExit -eq 0 -and $FileVerdict -eq "PROTECTED") {
        Add-ProbePass "file_dacl_classified_protected" ("classify_acl.py -> " + $FileVerdict)
    } else {
        Add-ProbeFailure "file_dacl_not_protected" ("classify_acl.py exited " + $ClassifyExit + " -> " + $FileVerdict)
    }
}

# --------------------------------------------------------------------------- #
# P10/P11. The helper's own refusals: no silent success on a bad SID or a missing path.
# --------------------------------------------------------------------------- #
try {
    Set-PrivateResourceAcl -Path $ProbeDir -Label "PREFLIGHT_BAD_SID" -CustodianSid "cai-not-a-sid" -Container | Out-Null
    Add-ProbeFailure "non_sid_custodian_accepted" "a non-SID custodian was not refused"
}
catch {
    if ("$_" -like "acl_custodian_sid_invalid*") {
        Add-ProbePass "non_sid_custodian_refused" "$_"
    } else {
        Add-ProbeFailure "non_sid_custodian_wrong_refusal" "refused for the wrong reason: $_"
    }
}

try {
    Set-PrivateResourceAcl -Path (Join-Path $ProbeRoot "absent") -Label "PREFLIGHT_MISSING" -CustodianSid $CustodianSid -Container | Out-Null
    Add-ProbeFailure "missing_target_accepted" "a path that does not exist was not refused"
}
catch {
    if ("$_" -like "acl_target_missing*") {
        Add-ProbePass "missing_target_refused" "$_"
    } else {
        Add-ProbeFailure "missing_target_wrong_refusal" "refused for the wrong reason: $_"
    }
}

# --------------------------------------------------------------------------- #
# Result
# --------------------------------------------------------------------------- #
Write-Host "ACL_PREFLIGHT_PROBES=$($script:Probes)"
Write-Host "ACL_PREFLIGHT_FAILURES=$($script:Failures.Count)"

if ($script:Failures.Count -eq 0) {
    if (-not $KeepResources) {
        # Only the tree this run created. The DACL just applied leaves the custodial
        # account with FullControl, so removal does not depend on the parent's grants.
        Remove-Item -LiteralPath $ProbeRoot -Recurse -Force
        Write-Host "ACL_PREFLIGHT_CLEANUP=removed"
    } else {
        Write-Host "ACL_PREFLIGHT_CLEANUP=kept:$ProbeRoot"
    }
    Write-Host "ACL_PREFLIGHT_RESULT=PASS"
    Write-Host "ACL_PREFLIGHT_EXIT=0"
    exit 0
}

Write-Host "ACL_PREFLIGHT_CLEANUP=kept:$ProbeRoot"
Write-Host "ACL_PREFLIGHT_RESULT=FAIL"
Write-Host "ACL_PREFLIGHT_EXIT=1"
exit 1
