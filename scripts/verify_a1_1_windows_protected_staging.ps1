# PowerShell 5.1+ owner-local orchestration for A1.1-R2 Windows two-account NTFS protected staging.
# Status in Arena: NOT_RUN (Linux sandbox cannot execute native Windows Win32/NTFS APIs).
#
# Security & credential rules:
# - NEVER pass, log, persist, or export passwords in CLI flags, env vars, transcripts, or files.
#   The Python custodian prompts directly on the Windows console without echo and zeroes its
#   in-memory WCHAR buffer immediately after LogonUserW / CreateProcessWithLogonW.
# - NEVER reuse or modify accepted C2 service accounts ('cai-backend', 'cai-ocr').
#   Use a dedicated disposable local non-admin account (e.g. 'cai-a1-stage-worker').
# - Refuses stale pre-existing output reports and requires 0 unexpected native test skips.
# - Uses fabricated synthetic fixtures and synthetic keys ONLY. Historical admission and real
#   artifact deserialization remain CLOSED.

param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^[0-9a-f]{40}$')]
    [string]$ExpectedSha,

    [Parameter(Mandatory = $true)]
    [ValidatePattern('^[0-9a-f]{40}$')]
    [string]$ExpectedTree,

    [Parameter(Mandatory = $true)]
    [string]$WorkspaceParent,

    [Parameter(Mandatory = $true)]
    [ValidatePattern('^(?:[A-Za-z0-9._-]{1,64}\\|\.\\)?[A-Za-z0-9._-]{1,64}$')]
    [string]$WorkerAccount,

    [Parameter(Mandatory = $false)]
    [string]$PythonExe = '.\.venv-ai-worker\Scripts\python.exe',

    [Parameter(Mandatory = $false)]
    [string]$WorkerPythonExe = '',

    [Parameter(Mandatory = $false)]
    [string]$ReportOut = ''
)

$ErrorActionPreference = 'Stop'

function Assert-ZeroExit([string]$Step, [int]$Code) {
    if ($Code -ne 0) {
        throw "FAIL [$Step]: exited with code $Code."
    }
}

function Assert-True([bool]$Condition, [string]$Message) {
    if (-not $Condition) {
        throw "FAIL: $Message"
    }
}

function Assert-CleanWorktree {
    $global:LASTEXITCODE = 0
    $porcelain = @(git status --porcelain --untracked-files=all)
    Assert-ZeroExit 'git status --porcelain' $LASTEXITCODE
    if ($porcelain.Count -ne 0) {
        throw 'Repository working tree is not clean; refusing execution.'
    }
}

$RepoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
Set-Location -LiteralPath $RepoRoot

# 1. Refuse reserved C2 accounts, built-in admin/service accounts, or current custodian account.
$AccountParts = $WorkerAccount -split '\\', 2
$AccountDomain = if ($AccountParts.Count -eq 2) { $AccountParts[0] } else { '.' }
$LeafWorker = $AccountParts[-1]
$LeafWorkerLower = $LeafWorker.ToLowerInvariant()
if ($LeafWorkerLower -in @('cai-backend', 'cai-ocr', 'administrator', 'system', 'guest', 'localservice', 'networkservice')) {
    throw "Prohibited WorkerAccount '$WorkerAccount': never use C2 service accounts or built-in system/admin accounts."
}
if ($env:USERNAME -and ($LeafWorkerLower -eq $env:USERNAME.ToLowerInvariant())) {
    throw "WorkerAccount '$WorkerAccount' matches current custodian user; distinct accounts are required."
}

# 2. Verify exact repository HEAD, tree, ancestry to 070aff26, and clean worktree.
$global:LASTEXITCODE = 0
$ActualHead = (git rev-parse HEAD).Trim()
Assert-ZeroExit 'git rev-parse HEAD' $LASTEXITCODE
if ($ActualHead -cne $ExpectedSha) {
    throw "HEAD mismatch: expected $ExpectedSha, got $ActualHead."
}

$global:LASTEXITCODE = 0
$ActualTree = (git rev-parse 'HEAD^{tree}').Trim()
Assert-ZeroExit 'git rev-parse HEAD^{tree}' $LASTEXITCODE
if ($ActualTree -cne $ExpectedTree) {
    throw "Tree mismatch: expected $ExpectedTree, got $ActualTree."
}

$global:LASTEXITCODE = 0
git merge-base --is-ancestor 070aff26aaadf58757c10b2902f655d8feae26b7 HEAD
Assert-ZeroExit 'git merge-base --is-ancestor 070aff26 HEAD' $LASTEXITCODE

Assert-CleanWorktree

# 3. Preflight: Secondary Logon service, local worker account non-admin check, workspace & stale report refusal.
$SecLogon = Get-Service -Name 'seclogon' -ErrorAction SilentlyContinue
if ($null -eq $SecLogon -or $SecLogon.StartType -eq 'Disabled') {
    throw "Windows Secondary Logon service ('seclogon') is missing or Disabled. Enable it ('sc.exe config seclogon start= demand') before running."
}

if ($AccountDomain -eq '.' -or $AccountDomain -ieq $env:COMPUTERNAME) {
    if (Get-Command -Name 'Get-LocalUser' -ErrorAction SilentlyContinue) {
        $LocalWorker = Get-LocalUser -Name $LeafWorker -ErrorAction SilentlyContinue
        Assert-True ($null -ne $LocalWorker) "Disposable local worker account '$LeafWorker' was not found."
        Assert-True ([bool]$LocalWorker.Enabled) "Disposable local worker account '$LeafWorker' is disabled."
        if (Get-Command -Name 'Get-LocalGroupMember' -ErrorAction SilentlyContinue) {
            $AdminSids = @(Get-LocalGroupMember -SID 'S-1-5-32-544' -ErrorAction SilentlyContinue | ForEach-Object { $_.SID.Value })
            Assert-True ($AdminSids -notcontains $LocalWorker.SID.Value) "Worker account '$LeafWorker' is a member of BUILTIN\Administrators; non-admin required."
        }
    }
}

Assert-True (Test-Path -LiteralPath $WorkspaceParent -PathType Container) "WorkspaceParent '$WorkspaceParent' must be an existing local NTFS directory."
$ResolvedWs = (Resolve-Path -LiteralPath $WorkspaceParent).Path
Assert-True (-not $ResolvedWs.StartsWith($RepoRoot, [System.StringComparison]::OrdinalIgnoreCase)) 'WorkspaceParent must lie outside the repository root.'
if ($env:USERPROFILE) {
    Assert-True (-not $ResolvedWs.StartsWith($env:USERPROFILE, [System.StringComparison]::OrdinalIgnoreCase)) 'WorkspaceParent lies under %USERPROFILE%, blocking traversal by a separate non-admin worker account.'
}

$WsDriveRoot = [System.IO.Path]::GetPathRoot($ResolvedWs)
$DriveInfo = [System.IO.DriveInfo]::new($WsDriveRoot)
Assert-True ($DriveInfo.DriveType -eq [System.IO.DriveType]::Fixed -and $DriveInfo.DriveFormat -ieq 'NTFS') "WorkspaceParent '$ResolvedWs' must reside on a fixed local NTFS volume (found $($DriveInfo.DriveType)/$($DriveInfo.DriveFormat))."

$FullReportOut = if ($ReportOut) { [System.IO.Path]::GetFullPath($ReportOut) } else { Join-Path $ResolvedWs 'a1_1_r2_protected_staging_report.json' }
Assert-True (-not $FullReportOut.StartsWith($RepoRoot, [System.StringComparison]::OrdinalIgnoreCase)) 'ReportOut must lie outside the repository root so the worktree stays clean.'
if (Test-Path -LiteralPath $FullReportOut) {
    throw "Stale pre-existing output report exists at '$FullReportOut'; remove it or specify a fresh -ReportOut path."
}

# 4. Verify AI worker virtual environment, dependency isolation (no openpyxl), and Python preflight.
Assert-True (Test-Path -LiteralPath $PythonExe -PathType Leaf) "Python interpreter not found at '$PythonExe'."
$ResolvedPy = (Resolve-Path -LiteralPath $PythonExe).Path

$global:LASTEXITCODE = 0
& $ResolvedPy -m pip check
Assert-ZeroExit 'pip check (.venv-ai-worker)' $LASTEXITCODE

$global:LASTEXITCODE = 0
& $ResolvedPy -c "import importlib.util, sys; sys.exit(1 if importlib.util.find_spec('openpyxl') is not None else 0)"
Assert-ZeroExit 'worker env openpyxl absence check' $LASTEXITCODE

$PreflightArgs = @(
    '-m', 'term1_ai_worker.windows_protected_staging',
    '--preflight-only',
    '--workspace-parent', $ResolvedWs,
    '--worker-account', $WorkerAccount,
    '--report-out', $FullReportOut
)
if ($WorkerPythonExe) {
    Assert-True (Test-Path -LiteralPath $WorkerPythonExe -PathType Leaf) "WorkerPythonExe not found at '$WorkerPythonExe'."
    $PreflightArgs += @('--worker-python', (Resolve-Path -LiteralPath $WorkerPythonExe).Path)
}
$global:LASTEXITCODE = 0
& $ResolvedPy @PreflightArgs
Assert-ZeroExit 'preflight (machine-wide worker interpreter, NTFS, reparse-free ancestors, fresh report)' $LASTEXITCODE

# 5. Run selected native Windows security tests; deselect the 4 POSIX-only non-Windows refusal tests
#    and require 0 failures, 0 errors, and 0 skips on all selected native tests!
$JUnitXml = Join-Path $ResolvedWs ("pytest_native_" + [guid]::NewGuid().ToString('N').Substring(0, 12) + '.xml')
try {
    $DeselectExpr = 'not (test_non_windows_entrypoints_fail_closed or test_non_windows_session_refuses_without_opening_paths or test_non_windows_refuses or test_f05_diagnostic_cli_fails_closed_without_windows)'
    $global:LASTEXITCODE = 0
    & $ResolvedPy -m pytest -q -rs -W error `
        -k $DeselectExpr `
        "--junitxml=$JUnitXml" `
        tests/experiments/test_term1_windows_protected_staging.py `
        tests/experiments/test_term1_windows_bundle_capture.py `
        tests/experiments/test_term1_windows_custody.py `
        tests/experiments/test_term1_captured_bundle.py `
        tests/experiments/test_term1_staged_integrity.py `
        tests/experiments/test_term1_verified_byte_loader.py
    $PytestExit = $LASTEXITCODE
    Assert-ZeroExit 'native Windows security pytest suite' $PytestExit
    Assert-True (Test-Path -LiteralPath $JUnitXml -PathType Leaf) 'pytest did not produce JUnit XML results.'

    [xml]$XmlDoc = Get-Content -Raw -LiteralPath $JUnitXml
    $Suites = if ($XmlDoc.testsuites) { @($XmlDoc.testsuites.testsuite) } else { @($XmlDoc.testsuite) }
    $TotalTests = 0; $TotalFailures = 0; $TotalErrors = 0; $TotalSkipped = 0
    foreach ($s in $Suites) {
        $TotalTests += [int]$s.tests
        $TotalFailures += [int]$s.failures
        $TotalErrors += [int]$s.errors
        $TotalSkipped += [int]$s.skipped
    }
    Assert-True ($TotalTests -ge 80) "Expected at least 80 selected security tests to execute, got $TotalTests."
    Assert-True ($TotalFailures -eq 0 -and $TotalErrors -eq 0) "Selected native security tests had failures=$TotalFailures errors=$TotalErrors."
    Assert-True ($TotalSkipped -eq 0) "Unexpected native test skip detected (skipped=$TotalSkipped). Enable Windows Developer Mode / symlink privilege and ensure no @native_win test is skipped."
}
finally {
    if (Test-Path -LiteralPath $JUnitXml) {
        Remove-Item -LiteralPath $JUnitXml -Force
    }
}

# 6. Execute interactive two-account cross-process protected staging (vertical + bundle + 8 adversarial).
$StageArgs = @(
    '-m', 'term1_ai_worker.windows_protected_staging',
    '--workspace-parent', $ResolvedWs,
    '--worker-account', $WorkerAccount,
    '--mode', 'all',
    '--report-out', $FullReportOut
)
if ($WorkerPythonExe) {
    $StageArgs += @('--worker-python', (Resolve-Path -LiteralPath $WorkerPythonExe).Path)
}

Write-Host 'Launching two-account protected staging custodian (enter disposable worker password at console prompt)...'
$global:LASTEXITCODE = 0
& $ResolvedPy @StageArgs
Assert-ZeroExit 'term1_ai_worker.windows_protected_staging' $LASTEXITCODE

# 7. Full invariant verification on the freshly written sanitized aggregate report (Python + PowerShell).
Assert-True (Test-Path -LiteralPath $FullReportOut -PathType Leaf) "Expected sanitized report was not written to '$FullReportOut'."

$global:LASTEXITCODE = 0
& $ResolvedPy -m term1_ai_worker.windows_protected_staging --validate-report-file $FullReportOut --mode all
Assert-ZeroExit 'windows_protected_staging --validate-report-file' $LASTEXITCODE

$Report = Get-Content -Raw -LiteralPath $FullReportOut | ConvertFrom-Json
Assert-True ($Report.schema_version -eq 'cardioassist.a1_1_r2.protected_staging_report/v1') "Unexpected schema_version: $($Report.schema_version)"
Assert-True ($Report.overall_status -eq 'PASS' -and $Report.mode -eq 'all') "Unexpected overall_status=$($Report.overall_status) mode=$($Report.mode)"

$Gov = $Report.boundaries_and_governance
Assert-True (
    [bool]$Gov.synthetic_fixtures_only -and
    $Gov.historical_admission_status -eq 'CLOSED' -and
    $Gov.real_deserialization_status -eq 'CLOSED' -and
    $Gov.marker_provenance_status -eq 'SYNTHETIC_FIXTURE_ONLY_HISTORICAL_UNRESOLVED' -and
    [bool]$Gov.c2_service_accounts_untouched
) 'Governance boundary invariants failed in report.'

$RequiredProbes = @(
    'deny_write_staged_file',
    'deny_append_staged_file',
    'deny_write_attributes_staged_file',
    'deny_create_extra_file',
    'deny_create_subdirectory',
    'deny_insert_quarantine_marker',
    'deny_delete_staged_file',
    'deny_rename_staged_file',
    'deny_replace_stage_or_ancestor',
    'deny_modify_dacl',
    'deny_modify_owner',
    'deny_hardlink_inside_stage',
    'deny_hardlink_external_scratch',
    'deny_junction_or_reparse_substitution',
    'deny_read_custodian_private_root'
)
$RequiredControls = @(
    'control_write_file',
    'control_append_file',
    'control_write_attributes',
    'control_create_extra_file',
    'control_create_subdirectory',
    'control_insert_quarantine_marker',
    'control_delete_file',
    'control_rename_and_replace_file',
    'control_move_and_remove_directory',
    'control_modify_dacl',
    'control_modify_owner',
    'control_create_hardlink',
    'control_create_and_detect_junction'
)

foreach ($WfName in @('vertical_synthetic_staging', 'integrated_synthetic_bundle_staging')) {
    $Wf = $Report.workflows.$WfName
    Assert-True ($null -ne $Wf -and $Wf.status -eq 'PASS') "Workflow '$WfName' did not PASS."
    Assert-True (
        [bool]$Wf.identity_separation.custodian_and_worker_distinct_sids -and
        [bool]$Wf.identity_separation.custodian_and_worker_distinct_pids -and
        [bool]$Wf.identity_separation.launched_worker_process_matched_report -and
        [bool]$Wf.identity_separation.worker_non_admin -and
        [int]$Wf.identity_separation.worker_dangerous_privileges_count -eq 0
    ) "Identity separation invariants failed in '$WfName'."
    Assert-True (
        $Wf.stage_protection.worker_stage_dir_granted_mask_hex -eq '0x001200a9' -and
        $Wf.stage_protection.worker_stage_file_granted_mask_hex -eq '0x00120089'
    ) "Effective AccessCheck mask invariants failed in '$WfName'."
    Assert-True (
        [bool]$Wf.worker_probe.protected_object_identities_verified -and
        [bool]$Wf.worker_probe.expected_security_winerrors_verified -and
        [int]$Wf.worker_probe.positive_controls_count -eq 13 -and
        [bool]$Wf.worker_probe.all_positive_controls_passed -and
        [int]$Wf.worker_probe.prohibited_mutation_attempts_count -eq 15 -and
        [bool]$Wf.worker_probe.all_prohibited_mutations_denied -and
        [bool]$Wf.worker_probe.external_junction_reparse_detected
    ) "Worker probe summary invariants failed in '$WfName'."

    foreach ($CtrlName in $RequiredControls) {
        Assert-True ([bool]$Wf.worker_probe.positive_controls.$CtrlName) "Positive control '$CtrlName' did not pass in '$WfName'."
    }
    foreach ($ProbeName in $RequiredProbes) {
        Assert-True ([bool]$Wf.worker_probe.mutation_denials.$ProbeName) "Security denial probe '$ProbeName' did not pass in '$WfName'."
    }

    Assert-True (
        [bool]$Wf.resource_and_cleanup.worker_created_suspended -and
        [bool]$Wf.resource_and_cleanup.worker_job_bound -and
        [bool]$Wf.resource_and_cleanup.worker_job_bound_before_resume -and
        [bool]$Wf.resource_and_cleanup.worker_descendants_cleaned_verified -and
        [int]$Wf.resource_and_cleanup.active_job_processes_remaining -eq 0 -and
        [int]$Wf.resource_and_cleanup.open_handles_remaining -eq 0 -and
        [bool]$Wf.resource_and_cleanup.run_root_removed_verified -and
        [bool]$Wf.resource_and_cleanup.cleanup_ok
    ) "Job Object containment or cleanup invariants failed in '$WfName'."
}

$BundleWf = $Report.workflows.integrated_synthetic_bundle_staging
Assert-True (
    [bool]$BundleWf.windows_bundle_capture_verified -and
    [bool]$BundleWf.source_verify_captured_bytes_ok -and
    [bool]$BundleWf.pre_worker_verify_source_and_stage_ok -and
    [bool]$BundleWf.post_worker_verify_source_and_stage_ok -and
    [int]$BundleWf.staged_inventory_count -eq 8 -and
    ($BundleWf.joblib_deserialization_invoked -eq $false) -and
    [bool]$BundleWf.source_holder_removed_verified
) 'Integrated synthetic bundle workflow invariants failed.'

$ExpectedAdversarialNames = @(
    'adversarial_same_identity_refused',
    'adversarial_reserved_c2_account_refused',
    'adversarial_existing_unsealed_stage_directory_refused',
    'adversarial_preexisting_mutation_handle_before_pin_refused',
    'adversarial_reparse_ancestor_or_stage_refused',
    'adversarial_hardlink_alias_before_pin_refused',
    'adversarial_tampered_marker_or_stage_copy_refused',
    'adversarial_cleanup_failure_detected_and_resealed'
)
$ActualAdversarial = @($Report.adversarial_checks)
Assert-True ($ActualAdversarial.Count -eq 8) "Expected 8 adversarial checks, got $($ActualAdversarial.Count)."
for ($i = 0; $i -lt 8; $i++) {
    $Item = $ActualAdversarial[$i]
    Assert-True (
        $Item.name -eq $ExpectedAdversarialNames[$i] -and
        $Item.status -eq 'PASS' -and
        (-not [string]::IsNullOrWhiteSpace($Item.refusal_code)) -and
        $Item.refusal_code -eq $Item.expected_code
    ) "Adversarial check index $i ('$($Item.name)') failed invariant verification."
}

Assert-True (
    [int]$Report.summary.total_checks -eq 10 -and
    [int]$Report.summary.passed_checks -eq 10 -and
    [int]$Report.summary.failed_checks -eq 0
) "Aggregate summary mismatch: total=$($Report.summary.total_checks) passed=$($Report.summary.passed_checks) failed=$($Report.summary.failed_checks)."

$Leftovers = @(Get-ChildItem -LiteralPath $ResolvedWs -Force | Where-Object {
    $_.Name -like 'cai_a1_stage_*' -or $_.Name -like 'cai_a1_src_*' -or $_.Name -like 'cai_adv_*'
})
Assert-True ($Leftovers.Count -eq 0) "Cleanup verification failed: $($Leftovers.Count) temporary staging directories remained."

Assert-CleanWorktree
Write-Host "PASS A1.1-R2 native Windows two-account protected staging verified (2/2 workflows, 15/15 live probes, 13/13 positive controls, 8/8 adversarial checks, Job containment & cleanup verified)."
