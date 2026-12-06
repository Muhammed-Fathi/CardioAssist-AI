<#
.SYNOPSIS
    The one command the owner runs. It establishes what is true, then STOPS.

.DESCRIPTION
    R4-R1, deliverable 8. Every previous attempt at this procedure has been a sequence of
    scripts the owner was expected to run in the right order, having read a document that
    explained the order. That is a procedure enforced by attention, and attention is not a
    control.

    This script is the entry point. It:

      1. verifies the installed R2 checkout is UNALTERED, because every later step assumes
         it was built from the accepted revision;
      2. obtains the exact reviewed revision into a FRESH checkout, without touching the
         R2 checkout;
      3. preserves and hash-checks the prepared database, so a failed attempt does not
         require recreating it;
      4. preserves the original model and the original HMAC key, for the same reason;
      5. reports the account and runtime prerequisites, and which are ABSENT;
      6. tells you the exact next command, and where it must stop.

    It stops BEFORE any unapproved account creation, key provisioning, activation or
    grant. It performs none of those. It is read-only apart from creating one new
    directory tree for the fresh checkout and writing an evidence file inside it.

    Nothing here grants authority. Authority is granted by Phase B, one decision at a
    time, each with a phrase you type.

.PARAMETER R2Checkout
    The installed R2 checkout. Read-only: this script never writes to it. Defaults to the
    path recorded when R2 was accepted.

.PARAMETER WorkRoot
    Where the fresh checkout and the evidence file go. Must NOT be inside R2Checkout.

.PARAMETER ReviewedCommit
    The exact commit to build. Defaults to the revision this script shipped with, and is
    reported so you can compare it against the reviewed SHA in the handoff record.

.PARAMETER ExpectedR2Commit
    The commit the installed R2 checkout must be at. A mismatch is a STOP: every step
    below assumes the accepted build.

.PARAMETER EvidencePath
    Where to write the discovery record. Defaults to WorkRoot\owner-entry-evidence.json.

.PARAMETER WhatIfOnly
    Report everything and change nothing at all, including not creating WorkRoot.

.EXIT CODES
    0  discovery complete, nothing blocked, next command printed
    2  a STOP condition: something is wrong and must be fixed before proceeding
    3  discovery could not be completed (a probe did not run)

.NOTES
    PRIVILEGE=STANDARD for discovery. The next command it prints needs ELEVATED, and says
    so, because preparing role directories is an Administrator operation.

    This script has NOT been executed by anyone in Arena. There is no PowerShell here.
    WINDOWS_NATIVE_ACCEPTANCE=OWNER_LOCAL_REQUIRED.
#>
[CmdletBinding()]
param(
    [string]$R2Checkout = "E:\CardioAssist-URC-R2-c9ddb3c",
    [string]$WorkRoot = "E:\CAI-URC-R4-R1",
    [string]$ReviewedCommit = "",
    [string]$ExpectedR2Commit = "c9ddb3c",
    [string]$EvidencePath = "",
    [string]$RemoteUrl = "https://github.com/Muhammed-Fathi/CardioAssist-AI.git",
    [string]$Branch = "arena/4cda2423-cardioassist-ai",
    [string]$DatabasePath = "E:\CAI-URC-Final-01\urc.sqlite3",
    [string]$OriginalBundleRoot = "",
    [string]$HmacKeyPath = "",
    [switch]$WhatIfOnly
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$ProgressPreference = 'SilentlyContinue'

# The revision this file was published at. Recorded so the owner can compare it with the
# reviewed SHA in the handoff record rather than trusting a default.
$ShippedRevision = "R4-R1"

# Automatic variables are not exempt from Set-StrictMode: $LASTEXITCODE does not exist
# until a native command has run, so it is initialised rather than left to chance.
$LASTEXITCODE = 0

$script:Facts = [ordered]@{}
$script:Stops = New-Object System.Collections.Generic.List[string]
$script:NextCommands = New-Object System.Collections.Generic.List[string]

function Fact {
    param([string]$Name, [string]$Value)
    $script:Facts[$Name] = $Value
    Write-Host ("{0,-42} {1}" -f $Name, $Value)
}

function Stop-Here {
    param([string]$Code, [string]$Detail)
    $script:Stops.Add("$Code : $Detail")
    Write-Host ""
    Write-Host "STOP=$Code" -ForegroundColor Red
    Write-Host "  $Detail"
}

function Complete-Discovery {
    # Written before any exit so a STOP is still evidence.
    if ($WhatIfOnly) { return }
    $payload = [ordered]@{
        record_kind       = "owner_entry_discovery"
        shipped_revision  = $ShippedRevision
        generated_at_utc  = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
        host              = $env:COMPUTERNAME
        facts             = $script:Facts
        stops             = @($script:Stops)
        next_commands     = @($script:NextCommands)
        asserts_authorization = $false
    }
    $target = $EvidencePath
    if (-not $target) { $target = Join-Path $WorkRoot "owner-entry-evidence.json" }
    $parent = Split-Path -Parent $target
    if ($parent -and (Test-Path -LiteralPath $parent)) {
        $payload | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $target -Encoding utf8
        Write-Host ""
        Write-Host "EVIDENCE=$target"
    } else {
        Write-Host "EVIDENCE=NOT_WRITTEN (parent directory does not exist)"
    }
}

function Invoke-Captured {
    # Runs a native command and returns combined output. Never throws on a non-zero exit:
    # the caller decides what a failure means, because a probe that did not run and a
    # probe that ran and failed are different answers.
    param([string]$Program, [string[]]$Arguments)
    $output = & $Program @Arguments 2>&1
    return @{ ExitCode = $LASTEXITCODE; Output = ($output -join "`n") }
}

# --------------------------------------------------------------------------- #
# 0. Preconditions
# --------------------------------------------------------------------------- #

Write-Host ""
Write-Host "=== R4-R1 owner entry: discovery only ===" -ForegroundColor Cyan
Write-Host "This establishes what is true. It grants nothing and authorizes nothing."
Write-Host ""

Fact "WHATIF_ONLY" $WhatIfOnly
Fact "R2_CHECKOUT" $R2Checkout
Fact "WORK_ROOT" $WorkRoot

$git = Get-Command git -ErrorAction SilentlyContinue
if ($null -eq $git) {
    Stop-Here "git_not_found" "Git is not on PATH. Nothing below can be verified without it."
    Complete-Discovery
    exit 2
}
Fact "GIT" $git.Source

if (-not (Test-Path -LiteralPath $R2Checkout)) {
    Stop-Here "r2_checkout_missing" "$R2Checkout does not exist. Point -R2Checkout at the installed R2 build."
    Complete-Discovery
    exit 2
}

# The fresh checkout must not land inside the installed build, or verifying one would
# modify the other.
$r2Full = [System.IO.Path]::GetFullPath($R2Checkout).TrimEnd('\')
$workFull = [System.IO.Path]::GetFullPath($WorkRoot).TrimEnd('\')
if ($workFull.StartsWith($r2Full + '\', [System.StringComparison]::OrdinalIgnoreCase) -or
    $workFull -eq $r2Full) {
    Stop-Here "work_root_inside_r2" "WorkRoot must be outside R2Checkout; otherwise building the new revision would modify the accepted one."
    Complete-Discovery
    exit 2
}
Fact "WORK_ROOT_SEPARATE" "TRUE"

# --------------------------------------------------------------------------- #
# 1. The installed R2 checkout must be unaltered
# --------------------------------------------------------------------------- #

Write-Host ""
Write-Host "--- 1. installed R2 checkout ---"

$head = Invoke-Captured -Program $git.Source -Arguments @("-C", $R2Checkout, "rev-parse", "HEAD")
if ($head.ExitCode -ne 0) {
    Stop-Here "r2_not_a_checkout" "$R2Checkout is not a git checkout."
    Complete-Discovery
    exit 2
}
$r2Head = $head.Output.Trim()
Fact "R2_HEAD" $r2Head

if (-not $r2Head.StartsWith($ExpectedR2Commit)) {
    Stop-Here "r2_head_is_not_the_accepted_commit" (
        "Expected $ExpectedR2Commit, found $r2Head. Every later step assumes the accepted build.")
} else {
    Fact "R2_HEAD_IS_ACCEPTED" "TRUE"
}

$status = Invoke-Captured -Program $git.Source -Arguments @("-C", $R2Checkout, "status", "--porcelain")
if ($status.ExitCode -ne 0) {
    Stop-Here "r2_status_unreadable" "Could not read the R2 working-tree status."
} elseif ($status.Output.Trim()) {
    # Modified files in the accepted build mean the thing being verified is not the thing
    # that was accepted. This is a STOP, not a warning.
    $count = @($status.Output.Trim() -split "`n").Count
    Fact "R2_DIRTY_PATHS" "$count"
    Stop-Here "r2_checkout_modified" (
        "$count files differ from the accepted commit. The installed build is not what was accepted; do not proceed until this is explained.")
} else {
    Fact "R2_CHECKOUT_UNALTERED" "TRUE"
}

# --------------------------------------------------------------------------- #
# 2. The reviewed revision, into a fresh checkout
# --------------------------------------------------------------------------- #

Write-Host ""
Write-Host "--- 2. reviewed revision ---"

if (-not $ReviewedCommit) {
    # Ask the remote for the branch tip rather than assuming. This is a read; it changes
    # nothing locally.
    $ls = Invoke-Captured -Program $git.Source -Arguments @(
        "ls-remote", $RemoteUrl, "refs/heads/$Branch")
    if ($ls.ExitCode -ne 0 -or -not $ls.Output.Trim()) {
        Stop-Here "reviewed_revision_not_resolvable" (
            "Could not resolve $Branch on the remote. Supply -ReviewedCommit explicitly.")
        Complete-Discovery
        exit 2
    }
    $ReviewedCommit = ($ls.Output.Trim() -split "\s+")[0]
    Fact "REVIEWED_REVISION_SOURCE" "remote branch tip"
} else {
    Fact "REVIEWED_REVISION_SOURCE" "supplied by the owner"
}
Fact "REVIEWED_COMMIT" $ReviewedCommit
Fact "REVIEWED_BRANCH" $Branch

# Compare against the SHA recorded in the handoff, which the owner must have read.
$handoff = Join-Path $R2Checkout "docs\term1\final_assembly\URC_R4_CUSTODY_NATIVE_LAUNCH_HANDOFF.md"
if (Test-Path -LiteralPath $handoff) {
    $mentioned = Select-String -LiteralPath $handoff -Pattern '\b[0-9a-f]{40}\b' -AllMatches |
        ForEach-Object { $_.Matches } | ForEach-Object { $_.Value } | Select-Object -Unique
    Fact "HANDOFF_RECORDS_SHAS" (@($mentioned).Count)
    # R2's handoff cannot know the R4 SHA, so a mismatch here is information rather than a
    # stop: the owner confirms the reviewed SHA against the R4 record.
    if ($mentioned -contains $ReviewedCommit) {
        Fact "REVIEWED_COMMIT_IN_HANDOFF" "TRUE"
    } else {
        Fact "REVIEWED_COMMIT_IN_HANDOFF" "FALSE (expected: the R2 handoff predates this revision)"
    }
} else {
    Fact "HANDOFF_PRESENT" "FALSE"
}

$freshCheckout = Join-Path $WorkRoot "repo-$($ReviewedCommit.Substring(0, 12))"
Fact "FRESH_CHECKOUT" $freshCheckout

if ($WhatIfOnly) {
    Fact "FRESH_CHECKOUT_CREATED" "NOT_IN_WHATIF"
} elseif (Test-Path -LiteralPath $freshCheckout) {
    $freshHead = Invoke-Captured -Program $git.Source -Arguments @(
        "-C", $freshCheckout, "rev-parse", "HEAD")
    if ($freshHead.ExitCode -eq 0 -and $freshHead.Output.Trim() -eq $ReviewedCommit) {
        # Already there and at the right revision: reuse rather than fail, so a second run
        # of this script is possible without deleting evidence.
        Fact "FRESH_CHECKOUT_CREATED" "ALREADY_PRESENT_AT_REVIEWED_REVISION"
    } else {
        Stop-Here "fresh_checkout_exists_at_another_revision" (
            "$freshCheckout exists and is not at $ReviewedCommit. Move it aside rather than overwriting: it may hold evidence.")
    }
} else {
    New-Item -ItemType Directory -Path $WorkRoot -Force | Out-Null
    # A blobless clone of exactly one branch, then a checkout of the exact commit: no
    # history rewrite can change what is built, and the SHA is verified after the fact.
    $clone = Invoke-Captured -Program $git.Source -Arguments @(
        "clone", "--filter=blob:none", "--no-checkout", "--branch", $Branch, $RemoteUrl, $freshCheckout)
    if ($clone.ExitCode -ne 0) {
        Stop-Here "clone_failed" "git clone failed: $($clone.Output)"
    } else {
        $co = Invoke-Captured -Program $git.Source -Arguments @(
            "-C", $freshCheckout, "checkout", "--detach", $ReviewedCommit)
        if ($co.ExitCode -ne 0) {
            Stop-Here "checkout_failed" "Could not check out $ReviewedCommit : $($co.Output)"
        } else {
            $actual = Invoke-Captured -Program $git.Source -Arguments @(
                "-C", $freshCheckout, "rev-parse", "HEAD")
            $actualTree = Invoke-Captured -Program $git.Source -Arguments @(
                "-C", $freshCheckout, "rev-parse", "HEAD^{tree}")
            Fact "FRESH_CHECKOUT_HEAD" $actual.Output.Trim()
            Fact "FRESH_CHECKOUT_TREE" $actualTree.Output.Trim()
            if ($actual.Output.Trim() -ne $ReviewedCommit) {
                Stop-Here "fresh_checkout_head_mismatch" "The checkout is not at the reviewed commit."
            } else {
                Fact "FRESH_CHECKOUT_CREATED" "TRUE"
            }
            # Report, do not compare: the tree SHA is what the attestation will bind, and
            # the owner needs to see it next to the reviewed value.
            $script:NextCommands.Add("Compare FRESH_CHECKOUT_TREE against the reviewed tree SHA in the R4 handoff record.")
        }
    }
}

# --------------------------------------------------------------------------- #
# 3. The database must be preserved, not recreated
# --------------------------------------------------------------------------- #

Write-Host ""
Write-Host "--- 3. prepared database ---"

if (-not (Test-Path -LiteralPath $DatabasePath)) {
    Stop-Here "database_missing" (
        "$DatabasePath does not exist. Do NOT create a new one: the accepted database is the one that must be preserved. Restore it from your backup.")
} else {
    $dbItem = Get-Item -LiteralPath $DatabasePath
    Fact "DATABASE_PATH" $dbItem.FullName
    Fact "DATABASE_BYTES" $dbItem.Length
    # Hash the database INCLUDING its sidecars, because SQLite in WAL mode keeps recent
    # commits in the -wal file and a hash of the main file alone would not describe the
    # database you actually have.
    $sidecars = @()
    foreach ($suffix in @("-wal", "-shm", "-journal")) {
        $candidate = "$DatabasePath$suffix"
        if (Test-Path -LiteralPath $candidate) { $sidecars += $candidate }
    }
    # ``if`` is a STATEMENT in PowerShell, not an expression: the inline form above would
    # be a parse error under Windows PowerShell 5.1, which is what ships with Windows 11.
    $sidecarText = "NONE"
    if ($sidecars.Count -gt 0) { $sidecarText = ($sidecars -join ",") }
    Fact "DATABASE_SIDECARS" $sidecarText
    $hash = (Get-FileHash -LiteralPath $DatabasePath -Algorithm SHA256).Hash.ToLowerInvariant()
    Fact "DATABASE_SHA256" $hash
    if ($sidecars.Count -gt 0) {
        # A preserved copy is only a copy if it is taken correctly. Copying the main file
        # while the database is open loses the WAL contents.
        Stop-Here "database_is_open" (
            "The database has WAL/journal sidecars, so it is open or was not closed cleanly. Stop every role that uses it and re-run; a copy taken now may not be the database you have.")
    }
    $preserved = Join-Path $WorkRoot "preserved\urc.sqlite3"
    if ($WhatIfOnly) {
        Fact "DATABASE_PRESERVED" "NOT_IN_WHATIF"
    } elseif (Test-Path -LiteralPath $preserved) {
        $preservedHash = (Get-FileHash -LiteralPath $preserved -Algorithm SHA256).Hash.ToLowerInvariant()
        Fact "DATABASE_PRESERVED_ALREADY" "TRUE"
        Fact "PRESERVED_SHA256" $preservedHash
        if ($preservedHash -ne $hash) {
            # The preserved copy is the thing a later rollback restores, so a divergence is
            # a stop: which one is the accepted database is now unknown.
            Stop-Here "preserved_database_differs" (
                "The preserved copy does not match the live database. Do not overwrite either; establish which one is accepted first.")
        }
    } else {
        New-Item -ItemType Directory -Path (Split-Path -Parent $preserved) -Force | Out-Null
        Copy-Item -LiteralPath $DatabasePath -Destination $preserved
        $preservedHash = (Get-FileHash -LiteralPath $preserved -Algorithm SHA256).Hash.ToLowerInvariant()
        Fact "DATABASE_PRESERVED" "TRUE"
        Fact "PRESERVED_SHA256" $preservedHash
        if ($preservedHash -ne $hash) {
            Stop-Here "preserved_database_copy_corrupt" "The copy does not hash to the source. Do not use it."
        }
        Fact "OWNER_DATABASE_MODIFIED" "NO (copied, not opened for write)"
    }
}

# --------------------------------------------------------------------------- #
# 4. The original model and the original HMAC key
# --------------------------------------------------------------------------- #

Write-Host ""
Write-Host "--- 4. original artifact and key ---"

if (-not $OriginalBundleRoot) {
    $candidate = "E:\CAI-URC-Final-01\accepted"
    if (Test-Path -LiteralPath $candidate) { $OriginalBundleRoot = $candidate }
}
if ($OriginalBundleRoot -and (Test-Path -LiteralPath $OriginalBundleRoot)) {
    Fact "ORIGINAL_BUNDLE_ROOT" $OriginalBundleRoot
    $marker = Join-Path $OriginalBundleRoot "POST_RUN_ACCEPTANCE.json"
    Fact "ORIGINAL_ACCEPTANCE_MARKER" (Test-Path -LiteralPath $marker)
    $model = Join-Path $OriginalBundleRoot "model.joblib"
    if (Test-Path -LiteralPath $model) {
        # Hashed, never opened for write, never re-signed.
        Fact "ORIGINAL_MODEL_SHA256" ((Get-FileHash -LiteralPath $model -Algorithm SHA256).Hash.ToLowerInvariant())
        Fact "OWNER_MODEL_MODIFIED" "NO (read-only hash)"
    } else {
        Stop-Here "original_model_missing" "model.joblib is not in $OriginalBundleRoot."
    }
} else {
    Fact "ORIGINAL_BUNDLE_ROOT" "NOT_FOUND"
    $script:NextCommands.Add("Pass -OriginalBundleRoot with the accepted artifact directory.")
}

# The key's location is supplied by the owner, never assumed by the script. A hard-coded
# default is how a script ends up pointing a later step at key material it should not
# know about; requiring the path keeps the decision, and the knowledge, with the owner.
if (-not $HmacKeyPath) {
    Fact "ORIGINAL_HMAC_KEY" "NOT_SUPPLIED"
    $script:NextCommands.Add(
        "Pass -HmacKeyPath with the original HMAC key. This script will not guess: a wrong path would report a key as missing when it merely moved, and the key cannot be regenerated.")
} elseif (Test-Path -LiteralPath $HmacKeyPath) {
    Fact "ORIGINAL_HMAC_KEY" "PRESENT (path withheld from the evidence record)"
    Fact "ORIGINAL_HMAC_KEY_SHA256" ((Get-FileHash -LiteralPath $HmacKeyPath -Algorithm SHA256).Hash.ToLowerInvariant())
    Fact "HMAC_KEY_HANDLING" "hashed in place, never copied, never opened for write, never used by any role"
} else {
    Fact "ORIGINAL_HMAC_KEY" "NOT_FOUND at the supplied path"
    Stop-Here "hmac_key_missing" (
        "$HmacKeyPath does not exist. This key authenticates the original artifact and cannot be regenerated: regenerating it would orphan every accepted digest.")
}

# --------------------------------------------------------------------------- #
# 5. Accounts and runtimes
# --------------------------------------------------------------------------- #

Write-Host ""
Write-Host "--- 5. accounts and runtimes ---"

$requiredAccounts = [ordered]@{
    "backend"  = "cai-backend"
    "ocr"      = "cai-ocr"
    "worker"   = "cai-a1-stage-worker"
}
$optionalAccounts = [ordered]@{ "dashboard" = "cai-dashboard" }

foreach ($role in $requiredAccounts.Keys) {
    $name = $requiredAccounts[$role]
    $sid = $null
    try {
        $sid = (New-Object System.Security.Principal.NTAccount($name)).Translate(
            [System.Security.Principal.SecurityIdentifier]).Value
    } catch { $sid = $null }
    if ($sid) {
        Fact ("ACCOUNT_" + $role.ToUpper()) "$name ($sid)"
    } else {
        Fact ("ACCOUNT_" + $role.ToUpper()) "$name NOT_PROVISIONED"
        Stop-Here "account_not_provisioned:$role" (
            "The $role account does not exist. Creating it is an ELEVATED, separately reviewed step; this script does not create accounts.")
    }
}
foreach ($role in $optionalAccounts.Keys) {
    $name = $optionalAccounts[$role]
    $sid = $null
    try {
        $sid = (New-Object System.Security.Principal.NTAccount($name)).Translate(
            [System.Security.Principal.SecurityIdentifier]).Value
    } catch { $sid = $null }
    # Optional: absent is a decision to record, never a blocker. This is the F06 fix --
    # an account that has never existed must not gate the three that do.
    if ($sid) {
        Fact ("ACCOUNT_" + $role.ToUpper()) "$name ($sid)"
    } else {
        Fact ("ACCOUNT_" + $role.ToUpper()) "$name NOT_PROVISIONED (optional)"
        $script:NextCommands.Add(
            "Optional: run provision-dashboard-account.ps1 -Action plan, then -Action create ELEVATED, if you want a fourth identity. Otherwise Phase C needs -AllowOwnerDashboard.")
    }
}

$probeFailed = $false
$workerRuntime = "E:\CAI-A2-Standalone-Runtime-4d8710b54e78"
if (Test-Path -LiteralPath (Join-Path $workerRuntime "python.exe")) {
    Fact "WORKER_RUNTIME" $workerRuntime
    # F06: the worker imports cryptography, and a runtime that cannot import it fails at
    # startup under the restricted account where the error is hardest to read. Check the
    # whole closure here, where you can still do something about it.
    $closure = & (Join-Path $workerRuntime "python.exe") -c @"
import importlib, sys
missing = []
for name in ('cryptography', 'cryptography.hazmat.primitives.asymmetric.ed25519',
             'sqlite3', 'pydantic', 'numpy', 'joblib'):
    try:
        importlib.import_module(name)
    except Exception as error:
        missing.append(f'{name}:{type(error).__name__}')
print('CLOSURE=' + ('OK' if not missing else 'MISSING:' + ','.join(missing)))
"@ 2>&1
    $closureLine = ($closure | Where-Object { $_ -match 'CLOSURE=' }) -join ""
    Fact "WORKER_DEPENDENCY_CLOSURE" $closureLine
    if (-not $closureLine) {
        # The interpreter ran but said nothing recognisable: this is "could not be
        # determined", which is neither a pass nor a missing dependency. Exit 3 exists for
        # exactly this, and reporting it as either of the others would be a wrong answer.
        $script:Facts["WORKER_DEPENDENCY_CLOSURE"] = "UNDETERMINED"
        $probeFailed = $true
    }
    if ($closureLine -notmatch 'CLOSURE=OK') {
        Stop-Here "worker_dependency_closure_incomplete" (
            "The worker runtime cannot import its full closure under this interpreter. Do NOT upgrade packages in place; prepare a NEW protected runtime copy.")
    }
} else {
    Fact "WORKER_RUNTIME" "NOT_FOUND at $workerRuntime"
    $script:NextCommands.Add("Pass the real worker runtime path; the default was not found.")
}

Fact "OPS_ROOT" "E:\CAI-URC-Final-01-Ops"

# --------------------------------------------------------------------------- #
# 6. Verdict
# --------------------------------------------------------------------------- #

Write-Host ""
Write-Host "--- verdict ---"

Complete-Discovery

if ($script:Stops.Count -gt 0) {
    Write-Host ""
    Write-Host "DISCOVERY=BLOCKED stops=$($script:Stops.Count)" -ForegroundColor Red
    Write-Host "Fix every STOP above. Nothing has been authorized, created or granted."
    exit 2
}
if ($probeFailed) {
    # Distinct from a STOP: nothing is known to be wrong, but something could not be
    # established. Treating "unknown" as "fine" is how an unverified prerequisite becomes
    # an assumed one.
    Write-Host ""
    Write-Host "DISCOVERY=INCOMPLETE a probe did not report" -ForegroundColor Yellow
    Write-Host "Do not proceed on an unanswered prerequisite."
    exit 3
}

Write-Host ""
Write-Host "DISCOVERY=PASS" -ForegroundColor Green
Write-Host "NOTHING_HAS_BEEN_AUTHORIZED=True"
Write-Host "ACCOUNT_CREATED=NO"
Write-Host "KEY_PROVISIONED=NO"
Write-Host "ACTIVATION_GRANTED=NO"
Write-Host ""
Write-Host "=== Your next command, and it needs ELEVATED ===" -ForegroundColor Cyan
Write-Host ""
Write-Host "  Open an elevated PowerShell, then:"
Write-Host ""
Write-Host "    & `"$freshCheckout\delivery\term1-dashboard\windows\phase-a-prepare.ps1`" ``"
Write-Host "        -OpsRoot `"E:\CAI-URC-Final-01-Ops`" ``"
Write-Host "        -BackendAccount '.\cai-backend' ``"
Write-Host "        -OcrAccount '.\cai-ocr' ``"
Write-Host "        -WorkerAccount '.\cai-a1-stage-worker'"
Write-Host ""
Write-Host "  Phase A creates directories and applies ACEs. It authorizes NOTHING, and it"
Write-Host "  will print PREPARATION_VERDICT=PASS and EXECUTION_READINESS=NOT_ISSUED."
Write-Host "  Read the verdict file before continuing:"
Write-Host ""
Write-Host "    $freshCheckout\...\phase-a-preparation-verdict.json"
Write-Host ""
Write-Host "  Then STOP. Phase B is nine separate decisions, each with a phrase you type,"
Write-Host "  and none of them may be skipped. Do not run key-init until you have read"
Write-Host "  section 11 of the R4 handoff record."
Write-Host ""
if ($script:NextCommands.Count -gt 0) {
    Write-Host "Also:"
    foreach ($item in $script:NextCommands) { Write-Host "  - $item" }
    Write-Host ""
}
Write-Host "EDUCATIONAL_ACTIVATION=NOT_AUTHORIZED"
Write-Host "OCR_AUTHORIZATION=NOT_GRANTED"
Write-Host "PATIENT_DISPLAY_B=NOT_AUTHORIZED"
Write-Host "CLINICAL_USE=NOT_AUTHORIZED"
exit 0
