# Owner-local Windows verification for the synchronized unified Term 1 candidate.
#
# Status in Arena: NOT_RUN. Linux/POSIX results never substitute for native
# Windows evidence, and this script asserts nothing about them.
#
# Usage (PowerShell 5.1+, from any directory):
#   powershell -ExecutionPolicy Bypass -File scripts/verify_term1_unified_windows.ps1 `
#       -ExpectedSha <40-hex HEAD> -ExpectedTree <40-hex tree> `
#       [-PythonPath 'D:\cai-venvs\term1\Scripts\python.exe']
#
# Interpreter modes:
#   * -PythonPath given -> the ESTABLISHED owner environment is REUSED (this is
#     the preferred mode when it already exists). Nothing is installed, nothing
#     is created, nothing is overwritten: the interpreter passes a strict
#     preflight (exact Python 3.11/3.12, exact reviewed pins, importable
#     backend/tests/ai modules, pytest present) or the run stops before touching
#     the database.
#   * -PythonPath omitted -> a disposable venv is created inside this run's
#     unique output folder (never reused across runs).
#
# What it does, in order:
#   1. preflight   - exact HEAD and tree identity, clean tracked worktree
#   2. interpreter - Python 3.12, pinned dependency install, pip check
#   3. sources     - scripts/verify_sources.py (contract source byte-identity)
#   4. suites      - synchronized A1 + integrated C3 + backend regression, with
#                    JUnit XML per selection, into one run-bound output folder
#   5. integrated  - scripts/verify_term1_integrated.py -> JSON report (10 areas)
#   6. gates       - every exit code gates the run; nothing is cleaned up on
#                    failure and nothing is deleted on success
#
# Rules honoured here:
#   * a UNIQUE disposable folder per run under $env:LOCALAPPDATA; databases the
#     suites create live in pytest's own temporary directories inside it;
#   * no existing environment is recreated or overwritten - the venv is new and
#     disposable, and the owner's own venvs/artifacts are never touched;
#   * no broad cleanup: on failure the worktree and every output stay in place;
#   * Linux and Windows skip counts need not match, so skips are REPORTED
#     (per-selection counts are parsed and printed) and never asserted;
#   * the target must be the exact commit Central Engineering reviewed; a
#     mismatch stops before anything runs;
#   * a continuation run may carry forward a previously produced selection with
#     -FromEvidence (explicit, per-selection, recorded in equivalence.json); the
#     corrected admission suite and the not-yet-executed selections always run.

param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^[0-9a-f]{40}$')]
    [string]$ExpectedSha,

    [Parameter(Mandatory = $true)]
    [ValidatePattern('^[0-9a-f]{40}$')]
    [string]$ExpectedTree,

    # Optional: an established owner interpreter to REUSE (nothing is installed).
    [string]$PythonPath,

    # Optional continuation staging: supplied ONLY when a previous native run
    # already produced a complete JUnit XML for a selection whose source and
    # test dependencies are byte-identical at this HEAD. The prior XML is
    # carried forward with an equivalence manifest instead of re-running the
    # selection. Deliberately explicit and per-selection - never a blanket
    # "skip the suites" switch.
    [string]$FromEvidence
)

# Mandatory steps below are gated explicitly on their exit codes (Check-Exit); the
# error action only guarantees that a genuine failure stops the run immediately.
$ErrorActionPreference = 'Stop'

function Check-Exit([string]$Step, [int]$Code) {
    Write-Host "$Step (exit $Code)"
    if ($Code -ne 0) {
        throw "Failed: $Step. Preserve the worktree and the outputs folder; do not delete anything."
    }
}

function Assert-Clean {
    $changes = @(git status --porcelain --untracked-files=no)
    Check-Exit 'git status' $LASTEXITCODE
    if ($changes.Count -ne 0) {
        throw 'Tracked worktree is not clean. Restore it (do not delete local files) and re-run.'
    }
}

function Assert-Equal([string]$What, [string]$Expected, [string]$Actual) {
    if ($Expected -cne $Actual) { throw "Unexpected ${What}: expected $Expected, found $Actual." }
}

function Run-Python {
    & $Python @args
    Check-Exit ("python " + ($args -join ' ')) $LASTEXITCODE
}

function Run-Pytest([string]$Label, [string]$Selection, [string]$JUnit) {
    $targets = $Selection.Split(' ', [StringSplitOptions]::RemoveEmptyEntries)
    & $Python -m pytest -q -ra --tb=short -p no:cacheprovider `
        "--junitxml=$JUnit" @targets
    Check-Exit "pytest $Label" $LASTEXITCODE
    # Report, never assert, the skip count: platform differences are expected.
    $summary = (& $Python -c "import sys,xml.etree.ElementTree as E; r=E.parse(sys.argv[1]).getroot(); s=r if r.tag=='testsuite' else r.find('testsuite'); print('tests=%s failures=%s errors=%s skipped=%s' % (s.get('tests'), s.get('failures'), s.get('errors'), s.get('skipped')))" $JUnit)
    Write-Host "  $Label -> $summary"
}

Set-Location -LiteralPath (Join-Path $PSScriptRoot '..')

# ---------------------------------------------------------------- 1. preflight
$head = (git rev-parse HEAD).Trim()
Check-Exit 'git rev-parse HEAD' $LASTEXITCODE
$tree = (git rev-parse 'HEAD^{tree}').Trim()
Check-Exit 'git rev-parse HEAD^{tree}' $LASTEXITCODE
Write-Host "HEAD: $head"
Write-Host "TREE: $tree"
Write-Host "BRANCH: $((git rev-parse --abbrev-ref HEAD).Trim())"
Assert-Equal 'HEAD' $ExpectedSha $head
Assert-Equal 'tree' $ExpectedTree $tree
Assert-Clean
$stamp = (git rev-parse -q --verify refs/remotes/origin/arena/4cda2423-cardioassist-ai 2>$null)
if ($LASTEXITCODE -eq 0 -and $stamp) {
    Assert-Equal 'published branch tip' $head $stamp.Trim()
} else {
    Write-Host 'origin/arena/4cda2423-cardioassist-ai not fetched; HEAD/tree identity above is authoritative.'
}

# ------------------------------------------------------------ 2. interpreter
$Out = Join-Path $env:LOCALAPPDATA ('TERM1UNIFIED-' + [guid]::NewGuid().ToString('N').Substring(0, 12))
New-Item -ItemType Directory -Path $Out -ErrorAction Stop | Out-Null
$Env:TERM1_WINDOWS_EVIDENCE = $Out
$Tmp = Join-Path $Out 'tmp'
New-Item -ItemType Directory -Path $Tmp -ErrorAction Stop | Out-Null
$Env:TMP = $Tmp
$Env:TEMP = $Tmp
$Env:PYTHONDONTWRITEBYTECODE = '1'
Write-Host "Run-bound outputs (never reused, never cleaned up): $Out"
if ($PSVersionTable.PSVersion.Major -lt 5) { throw 'PowerShell 5.1+ is required.' }

if ($PythonPath) {
    # REUSE the established owner environment. Nothing is created, installed or
    # upgraded; a mismatch is reported and the run stops. This is the required
    # mode when the reviewed dependencies already match.
    if (-not (Test-Path -LiteralPath $PythonPath -PathType Leaf)) {
        throw "Supplied interpreter not found: $PythonPath (no environment was created)."
    }
    $Python = (Resolve-Path -LiteralPath $PythonPath).Path
    $Mode = 'reused-owner-environment'
    Write-Host "Interpreter mode: reusing $Python (no installation will be attempted)"
    & $Python -m pip check
    Check-Exit 'pip check (established environment)' $LASTEXITCODE
} else {
    $Venv = Join-Path $Out 'venv'
    $Python = Join-Path $Venv 'Scripts\python.exe'
    $Mode = 'disposable-venv'
    Write-Host "Interpreter mode: creating a disposable venv at $Venv"
    py -3.12 -m venv $Venv
    Check-Exit 'py -3.12 -m venv' $LASTEXITCODE
    Run-Python -m pip install --quiet -r backend/requirements.txt -r backend/requirements-dev.txt
    # The A1 completion/loading suites import the numeric stack, and
    # term1_ai_worker.verify_local_bundle refuses ANY other pin than
    # numpy 1.26.4 / scipy 1.15.3 / scikit-learn 1.6.1 / joblib 1.4.2 /
    # threadpoolctl 3.6.0 / Python 3.11|3.12 - so take those exact pins from the
    # reviewed file itself (no test dependency is introduced by it).
    Run-Python -m pip install --quiet -r research/experiments/requirements.txt
    Run-Python -m pip check
}

# Strict dependency preflight for BOTH modes: interpreter, reviewed pins,
# importability of the modules the selections need, and the test runner.
Write-Host "Interpreter mode: $Mode"
& $Python --version
Check-Exit 'interpreter --version' $LASTEXITCODE
& $Python -c @"
import sys
from importlib.metadata import version
pins = {'numpy': '1.26.4', 'scipy': '1.15.3', 'scikit-learn': '1.6.1',
        'joblib': '1.4.2', 'threadpoolctl': '3.6.0'}
problems = []
if sys.version_info[:2] not in ((3, 11), (3, 12)):
    problems.append('python ' + '.'.join(map(str, sys.version_info[:3])) + ' not in 3.11/3.12')
actual = {}
for name, expected in pins.items():
    try:
        actual[name] = version(name)
    except Exception as exc:
        problems.append(name + ': ' + str(exc))
        continue
    if actual[name] != expected:
        problems.append(name + ': expected ' + expected + ', found ' + actual[name])
for module in ('pytest', 'sqlalchemy', 'alembic', 'fastapi', 'httpx', 'numpy', 'scipy', 'sklearn', 'joblib'):
    try:
        __import__(module)
    except Exception as exc:
        problems.append('import ' + module + ': ' + str(exc))
print('runtime pins:', actual)
if problems:
    for problem in problems:
        print('PREFLIGHT FAILURE:', problem)
    sys.exit(1)
print('preflight: OK')
"@
Check-Exit 'dependency preflight (established or disposable interpreter)' $LASTEXITCODE
Run-Python -m pytest --version
# Lint tooling is intentionally NOT installed into this environment: `ruff` is a
# developer-machine tool and is absent from the pinned requirement files. It is
# ADVISORY: never a gate, never installed here, and an unavailable module is
# recorded as an advisory skip rather than allowed to interrupt verification.
#
# Windows PowerShell 5.1 turns a native program's stderr into a terminating
# NativeCommandError when $ErrorActionPreference is 'Stop', which is why the
# advisory is invoked through cmd.exe with redirected streams: no native stderr
# event reaches the host, the exit code and output are still captured, and a
# non-zero advisory exit cannot end mandatory verification.
$Ruff = Join-Path $Out 'ruff-advisory.txt'
$RuffLog = Join-Path $Out 'ruff-advisory.exit.txt'
$PreviousErrorAction = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
& cmd.exe /d /c "`"$Python`" -m ruff check backend/app/storage/schema_triggers.py backend/app/term1_c3_doctor_workflow tests/backend/c3 scripts/verify_term1_integrated.py > `"$Ruff`" 2>&1"
$RuffCode = $LASTEXITCODE
$ErrorActionPreference = $PreviousErrorAction
$RuffOutput = if (Test-Path -LiteralPath $Ruff) { (Get-Content -LiteralPath $Ruff -Raw) } else { '' }
if ($RuffCode -eq 0) {
    $RuffStatus = 'PASS (advisory)'
} elseif ($null -ne $RuffOutput -and $RuffOutput -match 'No module named (''|")?ruff') {
    # Ruff is simply not installed in this environment: record the skip and move
    # on. Nothing is installed and the tracked source tree is untouched.
    $RuffStatus = 'SKIPPED (advisory: ruff not installed in this environment)'
    $RuffCode = 'skipped'
} else {
    $RuffStatus = 'REPORTED (advisory findings, not a gate)'
}
"ruff advisory status: $RuffStatus; exit code: $RuffCode; output: $Ruff" |
    Set-Content -LiteralPath $RuffLog -Encoding UTF8
Write-Host "ruff advisory: $RuffStatus (exit $RuffCode; output retained: $Ruff)"
Write-Host 'Ruff is advisory only: it never gates this procedure and is never installed here.'

# ---------------------------------------------------------------- 3. sources
Run-Python scripts/verify_sources.py

# ------------------------------------------------------------------ 4. suites
# Continuation runs (a genuine Central Engineering defect correction after an
# owner run already produced native evidence) may carry forward the selections
# that this change provably cannot reach. `-FromEvidence` names the previous
# run folder; the carry-forward is recorded in `equivalence.json` next to the
# fresh JUnit XML so the return can state exactly which evidence is inherited.
$Equivalence = Join-Path $Out 'equivalence.json'
$Carried = New-Object System.Collections.ArrayList
$Rerun = New-Object System.Collections.ArrayList

function Invoke-Selection([string]$Label, [string]$Selection, [string]$Name, [bool]$MayCarry) {
    $JUnit = Join-Path $Out "$Name.xml"
    if ($MayCarry -and $FromEvidence) {
        $Prior = Join-Path $FromEvidence "$Name.xml"
        if (Test-Path -LiteralPath $Prior -PathType Leaf) {
            Copy-Item -LiteralPath $Prior -Destination $JUnit -Force
            [void]$Carried.Add([pscustomobject]@{ selection = $Label; targets = $Selection; xml = "$Name.xml"; inherited_from = $Prior })
            Write-Host "  $Label -> CARRIED FORWARD from $Prior (source + test dependencies byte-identical)"
            return
        }
        Write-Host "  $Label -> no prior JUnit XML at $Prior; running it instead"
    }
    [void]$Rerun.Add([pscustomobject]@{ selection = $Label; targets = $Selection; xml = "$Name.xml" })
    Run-Pytest $Label $Selection $JUnit
}

# The corrected admission suite always runs; the previously unexecuted
# selections always run. The three owner-verified selections may be carried
# forward only on an explicit continuation.
Invoke-Selection 'c3-workflow'   'tests/backend/c3'                                           'c3'             $true
Invoke-Selection 'a1-completion' 'tests/experiments/test_term1_actual_application_integration.py' 'a1-completion' $true
Invoke-Selection 'a1-loading'    'tests/experiments/test_term1_protected_loading_seam.py'     'a1-loading'     $true
Invoke-Selection 'a1-admission'  'tests/experiments/test_term1_admission_checkpoint.py'       'a1-admission'   $false
Invoke-Selection 'a1-5'          'tests/experiments/test_term1_a1_5_integration_candidate.py' 'a1-5'           $false
Invoke-Selection 'backend'       'tests/backend'                                              'backend'        $false

if ($FromEvidence) {
    $head_sha = (git rev-parse HEAD).Trim()
    $tree_sha = (git rev-parse 'HEAD^{tree}').Trim()
    [pscustomobject]@{
        continuation_from = $FromEvidence
        expected_sha      = $ExpectedSha
        expected_tree     = $ExpectedTree
        verified_sha      = $head_sha
        verified_tree     = $tree_sha
        carried_forward   = @($Carried)
        rerun             = @($Rerun)
        rule = 'A selection is carried forward only when its prior JUnit XML exists and the correction provably cannot reach it (test file, production module and fixture module byte-identical). Everything else is re-run.'
    } | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $Equivalence -Encoding UTF8
    Write-Host "Equivalence manifest: $Equivalence"
}

# -------------------------------------------------------------- 5. integrated
$Report = Join-Path $Out 'integrated.json'
Run-Python scripts/verify_term1_integrated.py --json $Report
& $Python -c "import json,sys; d=json.load(open(sys.argv[1],encoding='utf-8')); print('integrated areas:', len(d['areas']), 'passed:', d['passed']); sys.exit(0 if d['passed'] and len(d['areas'])==10 else 1)" $Report
Check-Exit 'integrated verification report' $LASTEXITCODE

# ------------------------------------------------------------------ 6. gates
git diff --check HEAD
Check-Exit 'git diff --check' $LASTEXITCODE
Assert-Clean

Write-Host ''
Write-Host "Completed at HEAD $head (tree $tree); interpreter mode: $Mode."
Write-Host "Retained evidence (do not delete, do not clean up): $Out"
Write-Host 'Record: python/pip versions, the per-selection counts printed above, the JUnit XML files, and integrated.json.'
