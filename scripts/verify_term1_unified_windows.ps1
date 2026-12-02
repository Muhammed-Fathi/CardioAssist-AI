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
#     mismatch stops before anything runs.

param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^[0-9a-f]{40}$')]
    [string]$ExpectedSha,

    [Parameter(Mandatory = $true)]
    [ValidatePattern('^[0-9a-f]{40}$')]
    [string]$ExpectedTree,

    # Optional: an established owner interpreter to REUSE (nothing is installed).
    [string]$PythonPath
)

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
# Lint tooling is intentionally NOT installed into this environment: `ruff` is
# a developer-machine tool and is absent from the pinned requirement files. The
# lint gate below is therefore advisory (reported) rather than fatal; the
# authoritative gates are the suites, the integrated report and the tree check.
$Ruff = Join-Path $Out 'ruff-advisory.txt'
& $Python -m ruff check backend/app/storage/schema_triggers.py backend/app/term1_c3_doctor_workflow tests/backend/c3 scripts/verify_term1_integrated.py *> $Ruff
$RuffCode = $LASTEXITCODE
Write-Host "ruff advisory exit $RuffCode (output retained: $Ruff) - not a gate"

# ---------------------------------------------------------------- 3. sources
Run-Python scripts/verify_sources.py

# ------------------------------------------------------------------ 4. suites
Run-Pytest 'c3-workflow'  'tests/backend/c3'                                 (Join-Path $Out 'c3.xml')
Run-Pytest 'a1-completion' 'tests/experiments/test_term1_actual_application_integration.py' (Join-Path $Out 'a1-completion.xml')
Run-Pytest 'a1-loading'   'tests/experiments/test_term1_protected_loading_seam.py'          (Join-Path $Out 'a1-loading.xml')
Run-Pytest 'a1-admission' 'tests/experiments/test_term1_admission_checkpoint.py'            (Join-Path $Out 'a1-admission.xml')
Run-Pytest 'a1-5'         'tests/experiments/test_term1_a1_5_integration_candidate.py'      (Join-Path $Out 'a1-5.xml')
Run-Pytest 'backend'      'tests/backend'                                    (Join-Path $Out 'backend.xml')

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
