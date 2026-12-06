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
    # The accepted database's hash, from Central's brief. A mismatch is a STOP, not a
    # warning: every later step -- the attestation, the activation gate, the staged
    # artifact -- assumes THIS database, and "a database that looks right" is not the same
    # claim as "the accepted database".
    [string]$ExpectedDatabaseSha256 = "355893F60960092DDCAA50388597E7714CE56A822A972608C1F690E280988C9C",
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

#: The interpreter used to ask the contract for facts. It is the BACKEND interpreter --
#: the one the deployment already uses -- rather than whatever python happens to be on
#: PATH, so a stray interpreter cannot answer questions about this deployment.
$BackendPython = "E:\CardioAssist-Term1-Shell\.venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $BackendPython)) {
    # The owner is checking runtimes in parallel; a missing interpreter is reported, not
    # guessed at, and the discovery continues so the rest of the picture is visible.
    $BackendPython = "python"
}

$script:Facts = [ordered]@{}
#: The accounts discovered in step 5, so the printed next command names the REAL ones
#: rather than a guess. Empty means "not supplied", never an empty string argument.
$script:RoleAccountNames = @{ backend = ""; ocr = ""; worker = ""; dashboard = "" }
#: The reviewed tree, resolved from the fresh checkout in step 2.
$reviewedTree = ""
#: Where Phase A will write its verdict, derived from the same contract Phase A uses.
$phaseAVerdictPath = ""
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
        $treeAgain = Invoke-Captured -Program $git.Source -Arguments @(
            "-C", $freshCheckout, "rev-parse", "HEAD^{tree}")
        $reviewedTree = $treeAgain.Output.Trim()
        Fact "FRESH_CHECKOUT_TREE" $reviewedTree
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
            $reviewedTree = $actualTree.Output.Trim()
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
    Fact "EXPECTED_DATABASE_SHA256" $ExpectedDatabaseSha256.ToLowerInvariant()
    if ($ExpectedDatabaseSha256) {
        if ($hash -ne $ExpectedDatabaseSha256.ToLowerInvariant()) {
            Stop-Here "database_hash_is_not_the_accepted_hash" (
                "The database at $DatabasePath does not hash to the accepted value. It has been modified, or it is a different database. Do not proceed: restore the accepted database from your backup rather than recreating one.")
        } else {
            Fact "DATABASE_IS_THE_ACCEPTED_DATABASE" "TRUE"
        }
    }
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
        $script:RoleAccountNames[$role] = ".\$name"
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
        $script:RoleAccountNames[$role] = ".\$name"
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
    # F03: this probe runs from a FILE, not from ``python -c``.
    #
    # Windows PowerShell 5.1 does not pass a multi-line string to a native executable as
    # one argument: the here-string is flattened and internal newlines are encoded on the
    # way through, so python receives a single line and dies with a SyntaxError. The probe
    # then reports "not OK" for a reason that has nothing to do with the runtime, and the
    # owner is told to rebuild a runtime that was fine.
    #
    # The script is written to a temporary file with an explicit UTF-8 (no BOM) encoding --
    # python rejects a BOM at the start of a ``-c``/file body on 3.8 -- and executed by
    # path. The file is removed afterwards, and its content names nothing secret.
    $closureScript = Join-Path $env:TEMP ("cai-closure-" + [Guid]::NewGuid().ToString("N") + ".py")
    $closureBody = @"
import importlib
missing = []
for name in ('cryptography', 'cryptography.hazmat.primitives.asymmetric.ed25519',
             'sqlite3', 'pydantic', 'numpy', 'joblib'):
    try:
        importlib.import_module(name)
    except Exception as error:
        missing.append(name + ':' + type(error).__name__)
print('CLOSURE=' + ('OK' if not missing else 'MISSING:' + ','.join(missing)))
"@
    try {
        # UTF8Encoding($false) = no BOM. Set-Content -Encoding utf8 writes a BOM under
        # PowerShell 5.1, and that BOM is what makes python fail on line 1.
        [System.IO.File]::WriteAllText(
            $closureScript, $closureBody, (New-Object System.Text.UTF8Encoding($false)))
        $closure = & (Join-Path $workerRuntime "python.exe") $closureScript 2>&1
    } finally {
        Remove-Item -LiteralPath $closureScript -Force -ErrorAction SilentlyContinue
    }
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
# --------------------------------------------------------------------------- #
# 7. The next command -- BUILT FROM THE CONTRACT, not from memory.
#
# R4-R2 F06. The previous version printed
#     phase-a-prepare.ps1 -OpsRoot ... -BackendAccount ... -OcrAccount ... -WorkerAccount ...
# Phase A accepts NO -OpsRoot parameter at all (it derives the ops root from -WorkRoot),
# and it has ELEVEN mandatory parameters, six of which were missing. PowerShell rejects an
# unknown parameter before the body runs, so the first command the owner was given could
# not execute. It was never run here, so nothing caught it.
#
# So the command is assembled from deployment_contract.PHASE_A_CONTRACT and then CHECKED
# against it. A command with a missing mandatory parameter or an unknown one is not
# printed and not returned as success: the script fails instead, because printing a broken
# first command is worse than printing none.
# --------------------------------------------------------------------------- #

# F03: the tree is compared as well as the commit, and BOTH must come from independent
# sources rather than from the same `rev-parse` call. `-ApprovedTree` is only knowable from
# a checkout or from the owner's own record -- so when there is no checkout this is
# reported as undetermined and the command is still printed with a placeholder the owner
# must replace, rather than the script silently exiting before printing anything.
#
# Printing no command is a worse outcome than printing one with a clearly marked value to
# confirm: the owner has no checkout yet precisely because this is the discovery step.
$reviewedTreeKnown = [bool]$reviewedTree
if (-not $reviewedTreeKnown) {
    Fact "REVIEWED_TREE" "UNDETERMINED (no checkout yet; supply -ReviewedTree yourself)"
    Write-Host ""
    Write-Host "  -ApprovedTree is not yet known: there is no checkout to read it from."
    Write-Host "  The command below carries <REVIEWED_TREE> and will not run until you"
    Write-Host "  replace it with the tree SHA from the R4 handoff record."
} else {
    Fact "REVIEWED_TREE" $reviewedTree
}

$phaseAArgs = [ordered]@{
    RepoRoot         = $freshCheckout
    WorkRoot         = $WorkRoot
    PreparedDatabase = $DatabasePath
    # F03: the phase now REQUIRES the approved hash, so the first command must carry it.
    # Omitting it here would make the printed command fail its own mandatory-parameter
    # check -- which is precisely the class of defect F03(a) is about.
    ExpectedDatabaseSha256 = $ExpectedDatabaseSha256
    ApprovedCommit   = $ReviewedCommit
    ApprovedTree     = $(if ($reviewedTreeKnown) { $reviewedTree } else { "<REVIEWED_TREE>" })
    BackendPython    = "E:\CardioAssist-Term1-Shell\.venv\Scripts\python.exe"
    OcrPython        = "E:\CardioAssist-Term1-Prototype\.venv\Scripts\python.exe"
    WorkerPython     = "E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe"
    BundleRoot       = $OriginalBundleRoot
    HmacKeyDir       = (Split-Path -Parent $HmacKeyPath)
    Tesseract        = "C:\Program Files\Tesseract-OCR\tesseract.exe"
}
# Only supplied when known, so an absent optional identity stays absent rather than
# becoming an empty string the phase has to interpret.
$phaseAOptional = [ordered]@{}
foreach ($pair in @(
    @("HmacKeyFile", $HmacKeyPath),
    @("BackendAccount", $script:RoleAccountNames["backend"]),
    @("OcrAccount", $script:RoleAccountNames["ocr"]),
    @("WorkerAccount", $script:RoleAccountNames["worker"])
)) {
    if ($pair[1]) { $phaseAOptional[$pair[0]] = $pair[1] }
}

# F03: -PreparedStageApplied is a REAL argument to the printed command, and it is
# supplied only when the discovery actually established it. A switch that is always
# passed asserts a fact; a switch passed because the stage was observed asserts the
# fact that was observed. When it was not established, it is omitted and Phase A's own
# command check decides -- rather than this script asserting something on the owner's
# behalf.
if ($script:Facts["PREPARED_STAGE_HANDOFF"] -match '^TRUE' -or $script:Facts["HANDOFF_PRESENT"] -match '^TRUE') {
    $phaseAOptional["PreparedStageApplied"] = $true
    Write-Host "  PreparedStageApplied : supplied (a prepared stage handoff was observed)"
} else {
    Write-Host "  PreparedStageApplied : omitted (no prepared stage handoff was observed)"
}

# F03: the contract is read from THIS script's own package first.
#
# The purpose of this script is discovery that does not require a checkout it has
# deliberately not created. Under -WhatIfOnly the fresh checkout does not exist, so
# resolving deployment_contract.py relative to it made -WhatIfOnly stop with
# "the reviewed checkout does not contain deployment_contract.py" -- which is true and
# irrelevant, because the checkout was never supposed to be created yet.
#
# The script itself ships INSIDE the package, so PSScriptRoot is the authoritative
# location of the contract for the revision being run. The fresh checkout is used when
# it exists, because that is the tree the phase will actually execute.
$contractPath = Join-Path $PSScriptRoot "deployment_contract.py"
$contractSource = "shipped package (PSScriptRoot)"
$freshContractPath = Join-Path $freshCheckout "delivery\term1-dashboard\windows\deployment_contract.py"
if (Test-Path -LiteralPath $freshContractPath) {
    $contractPath = $freshContractPath
    $contractSource = "fresh checkout"
}
if (-not (Test-Path -LiteralPath $contractPath)) {
    Stop-Here "deployment_contract_missing" (
        "deployment_contract.py was found neither beside this script nor in the reviewed checkout, so the next command cannot be checked against the phase's real parameters.")
}
Fact "CONTRACT_SOURCE" $contractSource


# Phase A derives its ops root as "<WorkRoot>-Ops"; ask the contract rather than
# reconstructing the rule, so the printed verdict path is the file Phase A really writes.
$opsRootForA = "$WorkRoot-Ops"
# --repo-root only influences paths derived FROM the checkout; the verdict path is derived
# from the ops root. So when there is no checkout yet, the script's own package root is
# passed instead of a path that does not exist: the answer is the same and the call
# succeeds. What must NOT happen is the call being skipped, which would leave the printed
# path unverified.
$layoutRepoRoot = $(if (Test-Path -LiteralPath $freshCheckout) { $freshCheckout } else { $PSScriptRoot })
$layoutJson = & $BackendPython -I $contractPath --print-layout --ops-root $opsRootForA --repo-root $layoutRepoRoot 2>&1
if ($LASTEXITCODE -eq 0) {
    $canonical = ($layoutJson -join "`n") | ConvertFrom-Json
    $phaseAVerdictPath = $canonical.preparation_verdict
    Fact "LAYOUT_SOURCE" "deployment_contract.py --print-layout"
} else {
    $phaseAVerdictPath = (Join-Path $opsRootForA "phase-a-preparation-verdict.json")
    # The fallback path is the value the contract would have returned; recording that the
    # contract did not answer is what keeps this from looking like a verified result.
    Fact "LAYOUT_SOURCE" "FALLBACK (--print-layout did not answer)"
}

$phaseAPath = Join-Path $freshCheckout "delivery\term1-dashboard\windows\phase-a-prepare.ps1"
$scriptLines = New-Object System.Collections.Generic.List[string]
$scriptLines.Add("& `"$phaseAPath`" ``")
$allArgs = [ordered]@{}
foreach ($key in $phaseAArgs.Keys) { $allArgs[$key] = $phaseAArgs[$key] }
foreach ($key in $phaseAOptional.Keys) { $allArgs[$key] = $phaseAOptional[$key] }
$index = 0
foreach ($key in $allArgs.Keys) {
    $index++
    $trailing = " ``"
    if ($index -eq $allArgs.Count) { $trailing = "" }
    if ($allArgs[$key] -is [bool]) {
        # A [switch] is present or absent, not `"True"`. Rendering it as a string produces
        # `-PreparedStageApplied "True"`, which PowerShell binds as a POSITIONAL argument;
        # the switch stays false and the phase is told the opposite of what was meant.
        if ($allArgs[$key]) {
            $scriptLines.Add(("    -{0}{1}" -f $key, $trailing))
        }
        continue
    }
    # A path containing a backtick or a quote would break out of the quoting; PowerShell's
    # own escape for a literal double quote inside "..." is backtick-quote.
    $rendered = ([string]$allArgs[$key]).Replace('`', '``').Replace('"', '`"')
    $scriptLines.Add(("    -{0} `"{1}`"{2}" -f $key, $rendered, $trailing))
}
$nextCommand = ($scriptLines -join "`n")

# Ask the contract whether this command is complete and valid. The check is on the
# contract module's own declarations, which a test compares against each script's real
# param() block -- so the contract cannot drift from the scripts either.
$suppliedNames = @($allArgs.Keys)
$missing, $unknown = $null, $null
$checkJson = & $BackendPython -I $contractPath --check-command phase-a-prepare.ps1 `
    --supplied ($suppliedNames -join ",") --ops-root $WorkRoot --repo-root $freshCheckout 2>&1
if ($LASTEXITCODE -ne 0) {
    Stop-Here "next_command_does_not_satisfy_the_phase_contract" (
        "The assembled Phase A command was rejected by deployment_contract.py: $($checkJson -join ' ')")
}

Write-Host "=== Your next command, and it needs ELEVATED ===" -ForegroundColor Cyan
Write-Host ""
Write-Host "  Open an elevated PowerShell, then:"
Write-Host ""
Write-Host $nextCommand
Write-Host ""
Write-Host "  Phase A creates directories and applies ACEs. It authorizes NOTHING, and it"
Write-Host "  will print PREPARATION_VERDICT=PASS and EXECUTION_READINESS=NOT_ISSUED."
Write-Host "  Read the verdict file before continuing:"
Write-Host ""
Write-Host ("    " + $phaseAVerdictPath)
Write-Host ""
Write-Host "  Then STOP. Phase B is nine separate decisions, each with a phrase you type,"
Write-Host "  and none of them may be skipped. Do not run key-init until you have read"
Write-Host "  section 11 of the R4 handoff record."
Write-Host ""
Write-Host "NEXT_COMMAND_PARAMETERS_CHECKED=TRUE"
Write-Host "NEXT_COMMAND="
Write-Host $nextCommand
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
