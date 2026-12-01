# PowerShell 5.1+ owner-local orchestration for A1.1-R2 Windows two-account NTFS protected staging.
# Status in Arena: NOT_RUN (Linux sandbox cannot execute native Windows Win32/NTFS APIs).
#
# Security & credential rules:
# - NEVER pass, log, persist, or export passwords in CLI flags, env vars, transcripts, or files.
#   The Python custodian prompts directly on the Windows console without echo and zeroes its
#   in-memory WCHAR buffer immediately after LogonUserW / CreateProcessWithLogonW.
# - NEVER reuse or modify accepted C2 service accounts ('cai-backend', 'cai-ocr').
#   Use a dedicated disposable local non-admin account (e.g. 'cai-a1-stage-worker').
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

# 1. Refuse reserved C2 accounts, built-in admin/guest, or current custodian account.
$LeafWorker = ($WorkerAccount -split '\\')[-1].ToLowerInvariant()
if ($LeafWorker -in @('cai-backend', 'cai-ocr', 'administrator', 'system', 'guest', 'localservice', 'networkservice')) {
    throw "Prohibited WorkerAccount '$WorkerAccount': never use C2 service accounts or built-in system/admin accounts."
}
if ($env:USERNAME -and ($LeafWorker -eq $env:USERNAME.ToLowerInvariant())) {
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

# 3. Validate WorkspaceParent outside repo and outside %USERPROFILE%.
if (-not (Test-Path -LiteralPath $WorkspaceParent -PathType Container)) {
    throw "WorkspaceParent '$WorkspaceParent' must be an existing local NTFS directory."
}
$ResolvedWs = (Resolve-Path -LiteralPath $WorkspaceParent).Path
if ($ResolvedWs.StartsWith($RepoRoot, [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "WorkspaceParent must lie outside the repository root."
}
if ($env:USERPROFILE -and $ResolvedWs.StartsWith($env:USERPROFILE, [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "WorkspaceParent lies under %USERPROFILE%, which blocks traversal by a separate non-admin worker account. Use a dedicated local NTFS folder such as D:\cai-a1-synth-lab."
}

if (-not $ReportOut) {
    $ReportOut = Join-Path $ResolvedWs 'a1_1_r2_protected_staging_report.json'
}
$ResolvedReportDir = Split-Path -Parent ([System.IO.Path]::GetFullPath($ReportOut))
if ($ResolvedReportDir.StartsWith($RepoRoot, [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "ReportOut must lie outside the repository root so the worktree stays clean."
}

# 4. Verify AI worker virtual environment & dependency isolation (no openpyxl in worker env).
if (-not (Test-Path -LiteralPath $PythonExe -PathType Leaf)) {
    throw "Python interpreter not found at '$PythonExe'."
}
$ResolvedPy = (Resolve-Path -LiteralPath $PythonExe).Path

$global:LASTEXITCODE = 0
& $ResolvedPy -m pip check
Assert-ZeroExit 'pip check (.venv-ai-worker)' $LASTEXITCODE

$global:LASTEXITCODE = 0
& $ResolvedPy -c "import importlib.util, sys; sys.exit(1 if importlib.util.find_spec('openpyxl') is not None else 0)"
Assert-ZeroExit 'worker env openpyxl absence check' $LASTEXITCODE

# 5. Run native Windows synthetic custody & protected-staging pytest suite (warnings-as-errors).
$global:LASTEXITCODE = 0
& $ResolvedPy -m pytest -q -rs -W error `
    tests/experiments/test_term1_windows_protected_staging.py `
    tests/experiments/test_term1_windows_bundle_capture.py `
    tests/experiments/test_term1_windows_custody.py `
    tests/experiments/test_term1_captured_bundle.py `
    tests/experiments/test_term1_staged_integrity.py `
    tests/experiments/test_term1_verified_byte_loader.py
Assert-ZeroExit 'native Windows custody & staging pytest suite' $LASTEXITCODE

# 6. Execute interactive two-account cross-process protected staging (vertical + bundle + adversarial).
$StageArgs = @(
    '-m', 'term1_ai_worker.windows_protected_staging',
    '--workspace-parent', $ResolvedWs,
    '--worker-account', $WorkerAccount,
    '--mode', 'all',
    '--report-out', $ReportOut
)
if ($WorkerPythonExe) {
    $StageArgs += @('--worker-python', (Resolve-Path -LiteralPath $WorkerPythonExe).Path)
}

Write-Host 'Launching two-account protected staging custodian (enter disposable worker password at console prompt)...'
$global:LASTEXITCODE = 0
& $ResolvedPy @StageArgs
Assert-ZeroExit 'term1_ai_worker.windows_protected_staging' $LASTEXITCODE

# 7. Verify sanitized machine-readable report and post-run directory/worktree cleanliness.
if (-not (Test-Path -LiteralPath $ReportOut -PathType Leaf)) {
    throw "Expected sanitized report was not written to '$ReportOut'."
}
$Report = Get-Content -Raw -LiteralPath $ReportOut | ConvertFrom-Json
if ($Report.schema_version -ne 'cardioassist.a1_1_r2.protected_staging_report/v1') {
    throw "Unexpected report schema_version: $($Report.schema_version)"
}
if ($Report.overall_status -ne 'PASS' -or [int]$Report.summary.failed_checks -ne 0 -or [int]$Report.summary.passed_checks -ne 10) {
    throw "Report did not meet exact pass criteria (overall_status=$($Report.overall_status), passed=$($Report.summary.passed_checks), failed=$($Report.summary.failed_checks))."
}

$Leftovers = @(Get-ChildItem -LiteralPath $ResolvedWs -Force | Where-Object {
    $_.Name -like 'cai_a1_stage_*' -or $_.Name -like 'cai_a1_src_*' -or $_.Name -like 'cai_adv_*'
})
if ($Leftovers.Count -ne 0) {
    throw "Cleanup verification failed: $($Leftovers.Count) temporary staging directories remained."
}

Assert-CleanWorktree
Write-Host "PASS A1.1-R2 native Windows two-account protected staging verified (10/10 checks PASS; sanitized report saved)."
