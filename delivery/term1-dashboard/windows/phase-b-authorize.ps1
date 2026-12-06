<#
.SYNOPSIS
    Phase B - the four authorization decisions, one at a time.

.DESCRIPTION
    This script does NOT grant anything. It runs exactly one decision per
    invocation, from an explicit switch the owner passes, and it never carries a
    confirmation phrase: the CLI requires the phrase to be typed, and the owner types
    it at the prompt. That is the whole design.

    PRIVILEGE=standard. Each decision is read back durably afterwards, through the
    read gate rather than the writer's own message.

.PARAMETER Decision
    activation | admission | ocr-scope | patient-b | status | revoke

.EXAMPLE
    # decision 1 - educational activation
    .\phase-b-authorize.ps1 -Decision activation -OpsRoot E:\CAI-URC-Final-01-Ops

.EXAMPLE
    # read-only: is Patient B live for this exact triple?
    .\phase-b-authorize.ps1 -Decision status -OpsRoot ... -AssessmentId <uuid>

.NOTES
    Run each decision as its own command. Do not batch them: Central requires that
    activation, admission, OCR scope and Patient B remain four separate owner
    decisions, and a script that issued all four in one run would make a single
    keystroke stand for four consents.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet("activation", "admission", "key-init", "key-anchor", "attest", "stage",
                 "readiness", "ocr-scope", "patient-b", "status", "revoke")]
    [string]$Decision,

    [Parameter(Mandatory = $true)][string]$OpsRoot,
    [Parameter(Mandatory = $true)][string]$RepoRoot,

    # The canonical deployment UUID, supplied by the owner. Never defaulted: the
    # unified procedure must carry an explicit canonical UUID into every write.
    [Parameter(Mandatory = $true)][ValidatePattern('^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$')]
    [string]$DeploymentId,

    [string]$DatabaseUrl = "",
    # The revision and tree this deployment approved. When supplied, Phase B refuses a
    # Phase A report that reviewed a different pair, so a report cannot authorize a
    # revision the owner did not approve.
    [string]$ApprovedCommit = "",
    [string]$ApprovedTree = "",

    [string]$BackendPython = "",
    [string]$AssessmentId = "",
    [ValidateSet("patient-b", "ocr-scope")][string]$RevokeKind = "patient-b",

    # ---- R4 steps (key-init, key-anchor, attest, stage) ------------------- #
    # Every one of these is an OWNER act, run as its own command. None of them is invoked
    # by another decision and none is implied by the previous one.
    [string]$HmacKeyPath = "",
    [string]$BundleRoot = "",
    [string]$TrustedLocalRoot = "",
    [string]$AdmissionPath = "",
    [string]$KeyDir = "",
    [string]$AnchorPath = "",
    [string]$AttestationPath = "",
    [string]$PinnedBy = "",
    [string]$DeploymentKeyId = "",
    [string]$ProducerKeyId = "",
    [string]$WorkerAccount = "",
    [string]$WorkerSid = "",
    [string]$WorkerPort = "",
    [switch]$Replace
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

# Script-scoped so the functions below can read the reviewed pair and the validated
# Phase A report without re-reading (and therefore re-validating) them.
$script:ApprovedCommit = $ApprovedCommit
$script:ApprovedTree = $ApprovedTree
$script:PhaseAReport = $null

# PRIVILEGE=standard

function Get-DeploymentLayout {
    <#
        Ask the shared contract where everything is (R4-R2 F04).

        Phase B does not compute paths. It asks deployment_contract.Layout, which is also
        what Phase A's manifest and the verifier use, and what Phase C will read back out
        of the readiness record this decision writes. One derivation, three consumers.
    #>
    if ($script:Layout) { return $script:Layout }
    $contract = Join-Path $PSScriptRoot "deployment_contract.py"
    if (-not (Test-Path -LiteralPath $contract)) {
        Stop-Decision "deployment_contract_missing: deployment_contract.py is not in the package"
    }
    $json = & $BackendPython -I $contract --print-layout --ops-root $OpsRoot --repo-root $RepoRoot
    if ($LASTEXITCODE -ne 0 -or -not $json) {
        Stop-Decision "layout_contract_failed: deployment_contract.py did not return a layout"
    }
    $script:Layout = ($json -join "`n") | ConvertFrom-Json
    return $script:Layout
}

function Invoke-ScopedGit {
    <#
        R2C item 4. Revision verification has to work from whatever account runs this
        phase, and Windows Git refuses a repository owned by another account
        ("detected dubious ownership"). Trust is granted PER INVOCATION for THIS path --
        ``-c safe.directory=<repository>`` -- and never as a global ``safe.directory=*``,
        which would disable the check for every repository on the machine.

        ``GIT_OPTIONAL_LOCKS=0`` because the protected copy is not written by the caller
        and ``status`` must not fail on an index refresh it does not need.
    #>
    param(
        [Parameter(Mandatory = $true)][string] $Repository,
        [Parameter(Mandatory = $true)][string[]] $Arguments
    )
    $scoped = @("-c", ("safe.directory=" + $Repository), "-C", $Repository) + $Arguments
    $previousLocks = $env:GIT_OPTIONAL_LOCKS
    $previousPrompt = $env:GIT_TERMINAL_PROMPT
    $env:GIT_OPTIONAL_LOCKS = "0"
    $env:GIT_TERMINAL_PROMPT = "0"
    try {
        $output = & git @scoped 2>&1
        $code = $LASTEXITCODE
    } finally {
        $env:GIT_OPTIONAL_LOCKS = $previousLocks
        $env:GIT_TERMINAL_PROMPT = $previousPrompt
    }
    if ($code -ne 0) {
        throw ("git_failed: {0} exited {1}: {2}" -f ($Arguments -join " "), $code, ($output -join "; "))
    }
    return (($output | ForEach-Object { "$_" }) -join "`n").Trim()
}

function Stop-Decision {
    param([string]$Reason)
    Write-Host ""
    Write-Host "DECISION=$Decision"
    Write-Host "OUTCOME=REFUSED"
    Write-Host "REASON=$Reason"
    Write-Host "Nothing was written. Do not proceed to the next decision."
    exit 2
}

if (-not $BackendPython) { Stop-Decision "backend_python_not_supplied" }
if (-not (Test-Path $BackendPython)) { Stop-Decision "backend_python_missing" }
if (-not $DatabaseUrl)    { Stop-Decision "database_url_not_supplied" }
# --------------------------------------------------------------------------- #
# Phase A must have SUCCEEDED, and its evidence must agree with this run
# --------------------------------------------------------------------------- #
# R4-F02(F). A present report is not a successful report. The previous version checked
# only for existence, so a report left over from a failed or half-finished Phase A -- or
# one from a different deployment -- authorized every later decision. The checks below
# are the ones the report can actually answer: its phase, the blockers it listed, the
# revision it reviewed, the layout verdict, and the database it was taken against.
$ReportFile = Join-Path $OpsRoot "phase-a-preparation-verdict.json"
if (-not (Test-Path -LiteralPath $ReportFile)) {
    Stop-Decision "phase_a_report_missing: run phase-a-prepare.ps1 first and read its verdict"
}
$ReportAge = (Get-Date) - (Get-Item -LiteralPath $ReportFile).LastWriteTime
if ($ReportAge.TotalDays -gt 7) {
    Stop-Decision "phase_a_report_stale: the report is $([int]$ReportAge.TotalDays) days old; re-run Phase A"
}
$PhaseA = Get-Content -LiteralPath $ReportFile -Raw | ConvertFrom-Json
if ($PhaseA.phase -ne "A") {
    Stop-Decision "phase_a_report_wrong_phase: expected A, found '$($PhaseA.phase)'"
}
if ($PhaseA.blockers -and @($PhaseA.blockers).Count -gt 0) {
    Stop-Decision "phase_a_reported_blockers: $((@($PhaseA.blockers) -join '; '))"
}
if ($PhaseA.database_unchanged -ne $true) {
    Stop-Decision "phase_a_database_mutated: Phase A changed the prepared database"
}
if ($PhaseA.role_layout -ne "PASS") {
    Stop-Decision "phase_a_role_layout_not_proven: the per-role staging layout was not verified"
}
if ($PhaseA.worktree -ne "CLEAN") {
    Stop-Decision "phase_a_worktree_not_clean"
}
# The contract is resolved from this script's own package: the protected source may not
# exist yet when a decision that only reads the record is being made.
$ContractPath = Join-Path $PSScriptRoot "deployment_contract.py"

# R2B item 3: the OPERATIONAL database is a different file from the PRESERVED SOURCE,
# and they are asked different questions.
#
#   preserved source  = $PhaseA.preserved_source_database -- must still be the approved
#                       artifact. It is never written by the deployment.
#   operational       = $PhaseA.operational_database -- the copy every phase and every
#                       role uses. After an AUTHORIZED activation it is EXPECTED to
#                       change, so a pristine hash requirement applied here would make
#                       every decision after activation refuse a correct database.
#
# The previous check compared the activated database against the hash Phase A took before
# activation, which can only hold while nothing has been activated.
$PreservedSource = $PhaseA.preserved_source_database
if ($PreservedSource) {
    $preservedArgs = @($ContractPath, "--database-mode", "preserved",
                       "--database-path", $PreservedSource,
                       "--database-sha256", $PhaseA.owner_database_sha256,
                       "--ops-root", $OpsRoot, "--repo-root", $RepoRoot)
    & $BackendPython -I @preservedArgs | Out-Host
    if ($LASTEXITCODE -ne 0) {
        Stop-Decision "preserved_database_modified: the owner's source database is no longer the approved artifact"
    }
} else {
    Stop-Decision "preserved_source_database_not_recorded: Phase A did not name the source it preserved"
}

# The operational database must be the one Phase A recorded. It is compared by IDENTITY,
# not by hash, and it must live under the ops root -- if it resolves to the preserved
# source, an operational write would land on the owner's artifact.
$ActualDbPath = ($DatabaseUrl -replace "^sqlite:///", "")
if (-not (Test-Path -LiteralPath $ActualDbPath)) {
    Stop-Decision "database_missing: $ActualDbPath"
}
$RecordedOperational = $PhaseA.operational_database
if ($RecordedOperational -and `
    ((Resolve-Path -LiteralPath $ActualDbPath).Path -ne (Resolve-Path -LiteralPath $RecordedOperational).Path)) {
    Stop-Decision ("database_is_not_the_operational_copy: -DatabaseUrl names {0} but the deployment operates on {1}" -f $ActualDbPath, $RecordedOperational)
}
if ($PreservedSource -and `
    ((Resolve-Path -LiteralPath $ActualDbPath).Path -eq (Resolve-Path -LiteralPath $PreservedSource).Path)) {
    Stop-Decision "database_is_the_preserved_source: operational writes would modify the owner's artifact"
}

# Pre-activation the copy is expected to equal the source; afterwards it legitimately will
# not. Reported, not enforced.
$OperationalHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $ActualDbPath).Hash.ToUpperInvariant()
$PreservedHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $PreservedSource).Hash.ToUpperInvariant()
if ($OperationalHash -eq $PreservedHash) {
    Write-Host "OPERATIONAL_DATABASE_STATE=IDENTICAL_TO_PRESERVED_SOURCE (no authorized activation yet)"
} else {
    Write-Host "OPERATIONAL_DATABASE_STATE=DIVERGED_FROM_PRESERVED_SOURCE (activation has been authorized)"
}
if ($PhaseA.ops_root -ne $OpsRoot) {
    Stop-Decision "phase_a_ops_root_mismatch: the report describes '$($PhaseA.ops_root)'"
}

# --------------------------------------------------------------------------- #
# R2B item 3: CONSUME the operational-resource record, do not reconstruct it
# --------------------------------------------------------------------------- #
# Phase A names the protected source, the protected interpreters, the operational
# database, the launcher/staging/authority paths and the role temp dirs. Phase B adopts
# those values. Re-deriving any of them here would be a second opinion about a layout, and
# a second opinion is what produced the staged-root defect in the first place.
& $BackendPython -I $ContractPath --preparation $ReportFile --ops-root $OpsRoot --repo-root $RepoRoot | Out-Host
if ($LASTEXITCODE -ne 0) {
    Stop-Decision "phase_a_record_incomplete: the verdict does not carry the operational-resource record (see PREPARATION_MISSING_KEY above); re-run Phase A with this build"
}

$ProtectedSource = $PhaseA.protected_source
if (-not $ProtectedSource -or -not (Test-Path -LiteralPath $ProtectedSource)) {
    Stop-Decision "protected_source_missing: the record names '$ProtectedSource'"
}
# The protected source must BE a git checkout at the reviewed revision. Phase A proved
# that when it made the copy; this proves the copy has not been replaced since, and it is
# the identity the revision-verifying commands below will read.
if (-not (Test-Path -LiteralPath (Join-Path $ProtectedSource ".git"))) {
    Stop-Decision "protected_source_is_not_a_checkout: $ProtectedSource has no .git, so no revision can be verified against it"
}
try {
    $SourceHead = (Invoke-ScopedGit -Repository $ProtectedSource -Arguments @("rev-parse", "HEAD"))
    $SourceTree = (Invoke-ScopedGit -Repository $ProtectedSource -Arguments @("rev-parse", "HEAD^{tree}"))
    $SourceDirty = (Invoke-ScopedGit -Repository $ProtectedSource -Arguments @("status", "--porcelain"))
} catch {
    Stop-Decision "protected_source_revision_unreadable: $_"
}
if ($SourceHead -ne $ApprovedCommit) {
    Stop-Decision "protected_source_head_mismatch: $SourceHead is not the reviewed $ApprovedCommit"
}
if ($SourceTree -ne $ApprovedTree) {
    Stop-Decision "protected_source_tree_mismatch: $SourceTree is not the reviewed $ApprovedTree"
}
if ($SourceDirty) {
    Stop-Decision "protected_source_dirty: the protected checkout has local changes"
}
Write-Host "PROTECTED_SOURCE=VALIDATED ($ProtectedSource at $SourceHead)"

# THE NAMED COMMANDS RUN FROM THE PROTECTED SOURCE, not from a path passed on the command
# line. If they ran from $RepoRoot, the revision they verified would not be the revision
# the roles execute.
$RepoRoot = $ProtectedSource
$BackendPython = $PhaseA.backend_python
if (-not $BackendPython -or -not (Test-Path -LiteralPath $BackendPython)) {
    Stop-Decision "protected_backend_python_missing: the record names '$BackendPython'"
}
$OperationalDatabase = $PhaseA.operational_database
if (-not $OperationalDatabase -or -not (Test-Path -LiteralPath $OperationalDatabase)) {
    Stop-Decision "operational_database_missing: the record names '$OperationalDatabase'"
}
Write-Host "OPERATIONAL_DATABASE=$OperationalDatabase"
Write-Host "PROTECTED_BACKEND_PYTHON=$BackendPython"

Write-Host "PHASE_A_REPORT=VALIDATED (phase A, no blockers, layout PASS, database unchanged)"
Write-Host "PHASE_A_OPS_ROOT=$($PhaseA.ops_root)"
$script:PhaseAReport = $PhaseA

# ---- the state every decision inherits -------------------------------------- #
$env:CAI_ROOT                    = $RepoRoot
$env:CARDIOASSIST_DATABASE_URL   = $DatabaseUrl
$env:CAI_DEPLOYMENT_ID           = $DeploymentId

$Operate = Join-Path $RepoRoot "scripts\term1_operate.py"
if (-not (Test-Path $Operate)) { Stop-Decision "operate_cli_missing" }

$Audit = Join-Path $OpsRoot "logs\audit.jsonl"

function Assert-ReviewedRevision {
    <#
        Every write re-checks that the checkout is the reviewed one. The CLI refuses
        a dirty tree; running it is therefore also the check, but the reason is
        printed so a refusal is not mistaken for a database problem.
    #>
    & $BackendPython $Operate verify-identity | Tee-Object -Variable identity | Out-Host
    if ($LASTEXITCODE -ne 0) { Stop-Decision "verify_identity_refused" }
    $commit = ($identity | Where-Object { $_ -like "REVIEWED_COMMIT=*" }) -replace ".*=", ""
    $tree   = ($identity | Where-Object { $_ -like "REVIEWED_TREE=*" }) -replace ".*=", ""
    $report = $script:PhaseAReport
    if (-not $report) {
        $report = Get-Content (Join-Path $OpsRoot "phase-a-preparation-verdict.json") -Raw | ConvertFrom-Json
    }
    if ($commit -ne $report.head) { Stop-Decision "commit_drifted_since_phase_a" }
    if ($tree   -ne $report.tree) { Stop-Decision "tree_drifted_since_phase_a" }
    # The reviewed pair must also be the pair the owner approved; a Phase A that
    # reviewed a different commit than this deployment approved is not a pass.
    if ($script:ApprovedCommit -and $report.head -ne $script:ApprovedCommit) {
        Stop-Decision "phase_a_reviewed_a_different_commit"
    }
    if ($script:ApprovedTree -and $report.tree -ne $script:ApprovedTree) {
        Stop-Decision "phase_a_reviewed_a_different_tree"
    }
    Write-Host "REVIEWED_COMMIT=$commit"
    Write-Host "REVIEWED_TREE=$tree"
}

# --------------------------------------------------------------------------- #
# Protected read-back probes
# --------------------------------------------------------------------------- #
# These live in files under probes\ and are passed to python with -I. Passing a
# multi-line program to ``python -c`` is unsafe under PowerShell 5.1, and a read-back
# that fails because of quoting is indistinguishable from a grant that is not in force.
function Assert-Probe {
    param([string]$Name)
    $path = Join-Path $PSScriptRoot ("probes\" + $Name)
    if (-not (Test-Path -LiteralPath $path)) {
        Write-Host "BLOCKER probe_missing $path" -ForegroundColor Red
        exit 2
    }
    return $path
}
$ActivationProbe = Assert-Probe "read_activation_state.py"
$OcrScopeProbe = Assert-Probe "read_ocr_scope_state.py"

function Read-Back {
    <#
        Read the durable state through the READ gate. The writer reports what it
        wrote; the gate reports what the application will honor, and only the second
        answers the question the owner is actually asking.
    #>
    param([string]$Label)
    & $BackendPython -I $ActivationProbe
    if ($LASTEXITCODE -ne 0) { Stop-Decision "${Label}_readback_failed: the durable state could not be read" }
}

Write-Host "=== Phase B: $Decision ==="
Assert-ReviewedRevision

switch ($Decision) {

    # ----------------------------------------------------------------------- #
    "activation" {
        Write-Host ""
        Write-Host "Decision 1 of 4 - EDUCATIONAL ACTIVATION"
        Write-Host "This permits an assessment to hand work to the isolated worker."
        Write-Host "It does not authorize clinical use, and it does not make output genuine."
        & $BackendPython $Operate activation-plan
        if ($LASTEXITCODE -ne 0) { Stop-Decision "activation_plan_refused" }

        $Phrase = Read-Host "Type the activation phrase exactly as documented, or press Enter to abort"
        if ([string]::IsNullOrWhiteSpace($Phrase)) {
            Write-Host "ABORTED by owner. ACTIVATION=NOT_AUTHORIZED"; exit 0
        }
        & $BackendPython $Operate activate --confirm $Phrase --audit $Audit
        if ($LASTEXITCODE -ne 0) { Stop-Decision "activation_failed: do not continue to admission" }
        Read-Back -Label "activation"
    }

    # ----------------------------------------------------------------------- #
    "admission" {
        Write-Host ""
        Write-Host "Decision 2 of 4 - SIGNED EDUCATIONAL ADMISSION"
        Write-Host "This signs one local execution of the approved artifact on synthetic inputs."
        Write-Host "The signing key stays where it is; this command reads it and never copies it."
        $AdmissionPath = Join-Path $OpsRoot "admission.json"
        if (Test-Path $AdmissionPath) {
            Stop-Decision "admission_path_exists: a previous admission is the record of an earlier authorized session; remove it deliberately if you mean to replace it"
        }
        $Phrase = Read-Host "Type the admission phrase exactly as documented, or press Enter to abort"
        if ([string]::IsNullOrWhiteSpace($Phrase)) {
            Write-Host "ABORTED by owner. ADMISSION=NOT_AUTHORIZED"; exit 0
        }
        & $BackendPython $Operate admission --confirm $Phrase --path $AdmissionPath
        if ($LASTEXITCODE -ne 0) { Stop-Decision "admission_failed" }

        # Read the document back: it must name THIS revision and THIS deployment.
        $doc = Get-Content $AdmissionPath -Raw | ConvertFrom-Json
        $report = Get-Content (Join-Path $OpsRoot "phase-a-preparation-verdict.json") -Raw | ConvertFrom-Json
        Write-Host "ADMISSION_COMMIT=$($doc.reviewed_execution_commit_sha)"
        Write-Host "ADMISSION_DEPLOYMENT=$($doc.deployment_id)"
        if ($doc.reviewed_execution_commit_sha -ne $report.head) { Stop-Decision "admission_names_a_different_commit" }
        if ($doc.deployment_id -ne $DeploymentId) { Stop-Decision "admission_names_a_different_deployment" }
    }

    # ----------------------------------------------------------------------- #
    "ocr-scope" {
        Write-Host ""
        Write-Host "Decision 3 of 4 - BOUNDED OCR SCOPE"
        Write-Host "This permits OCR-sourced assessments to reach inference. It does not make"
        Write-Host "the OCR genuine: that is decided by whether a rendered page and the native"
        Write-Host "binary were actually used, which the owner records separately."
        $Phrase = Read-Host "Type the OCR scope phrase exactly as documented, or press Enter to leave it ungranted"
        if ([string]::IsNullOrWhiteSpace($Phrase)) {
            Write-Host "ABORTED by owner. OCR_OPERATIONAL_AUTHORIZATION=NOT_GRANTED"; exit 0
        }
        & $BackendPython $Operate ocr-scope --confirm $Phrase --audit $Audit
        if ($LASTEXITCODE -ne 0) { Stop-Decision "ocr_scope_failed" }

        # Durable read-back, from the database rather than from the console.
        & $BackendPython -I $OcrScopeProbe --expect-state GRANTED | Out-Host
        if ($LASTEXITCODE -ne 0) { Stop-Decision "scope_readback_failed: the grant is not durably in force" }
    }

    # ----------------------------------------------------------------------- #
    "patient-b" {
        Write-Host ""
        Write-Host "Decision 4 of 4 - PATIENT DISPLAY B"
        Write-Host "Bound to one exact (assessment, snapshot, result) triple. There is nothing"
        Write-Host "to grant until an assessment has completed, so this refuses without a result."
        if (-not $AssessmentId) { Stop-Decision "assessment_id_required" }

        Write-Host "--- read-only eligibility check (grants nothing) ---"
        & $BackendPython $Operate patient-b-status --assessment-id $AssessmentId
        if ($LASTEXITCODE -ne 0) { Stop-Decision "patient_b_ineligible" }

        $Phrase = Read-Host "Type the Patient Display B phrase exactly as documented, or press Enter to leave it ungranted"
        if ([string]::IsNullOrWhiteSpace($Phrase)) {
            Write-Host "ABORTED by owner. PATIENT_DISPLAY_B=NOT_AUTHORIZED"; exit 0
        }
        & $BackendPython $Operate patient-b --assessment-id $AssessmentId --confirm $Phrase --audit $Audit
        if ($LASTEXITCODE -ne 0) { Stop-Decision "patient_b_failed" }

        # Read back through the read-only command, which issues a real capability.
        & $BackendPython $Operate patient-b-status --assessment-id $AssessmentId
        if ($LASTEXITCODE -ne 0) { Stop-Decision "patient_b_readback_failed" }
    }

    # ----------------------------------------------------------------------- #
    # R4: the six-step custody handoff, each step its own command.
    # ----------------------------------------------------------------------- #
    # These exist because the earlier procedure documented them in prose and offered no
    # switch, so the only way to run them was to assemble the raw CLI by hand from a
    # runbook -- which is exactly where a step gets skipped or an argument gets retyped.
    # Each one still runs the CLI, so the phrase is still typed by the owner and the CLI
    # still does the refusing.
    "key-init" {
        if (-not $KeyDir) { Stop-Decision "key_dir_not_supplied" }
        $existing = Join-Path $KeyDir "deployment_attestation_ed25519.key.pem"
        if ((Test-Path -LiteralPath $existing) -and -not $Replace) {
            Stop-Decision "deployment_key_already_exists: this script will not replace it; a replaced signing key orphans every attestation"
        }
        Write-Host ""
        Write-Host "This creates ONE Ed25519 deployment signing key, in $KeyDir."
        Write-Host "It is NOT the original HMAC key and it never replaces it."
        Write-Host "The CLI will ask you to type the authorization phrase yourself."
        & $BackendPython -m term1_ai_worker.d4r1_deployment_keys_cli key init --key-dir $KeyDir
        if ($LASTEXITCODE -ne 0) { Stop-Decision "key_init_refused" }
    }

    "key-anchor" {
        if (-not $KeyDir) { Stop-Decision "key_dir_not_supplied" }
        if (-not $AnchorPath) { Stop-Decision "anchor_path_not_supplied" }
        if (-not $PinnedBy) {
            Stop-Decision "pinned_by_not_supplied: give the sha256 of the reviewed governance document that records this key; an anchor that names nothing is a key with no provenance"
        }
        $anchorArgs = @("-m", "term1_ai_worker.d4r1_deployment_keys_cli", "key", "anchor",
                        "--key-dir", $KeyDir, "--anchor-path", $AnchorPath, "--pinned-by", $PinnedBy)
        if ($Replace) { $anchorArgs += "--replace" }
        & $BackendPython @anchorArgs
        if ($LASTEXITCODE -ne 0) { Stop-Decision "key_anchor_refused" }
        Write-Host ""
        Write-Host "RECORD the PUBLIC_KEY_ID above in your own notes. Phase C pins it"
        Write-Host "independently (-DeploymentKeyId); it is never read back from the anchor."
    }

    "attest" {
        if (-not $HmacKeyPath) { Stop-Decision "hmac_key_path_not_supplied" }
        if (-not $BundleRoot) { Stop-Decision "bundle_root_not_supplied" }
        if (-not $TrustedLocalRoot) { Stop-Decision "trusted_local_root_not_supplied" }
        if (-not $AdmissionPath) { Stop-Decision "admission_path_not_supplied" }
        if (-not $KeyDir) { Stop-Decision "key_dir_not_supplied" }
        if (-not $AttestationPath) { Stop-Decision "attestation_path_not_supplied" }
        if (-not (Test-Path -LiteralPath $HmacKeyPath)) {
            Stop-Decision "hmac_key_file_missing: the custodian runs with the ORIGINAL key and this command is the only one that reads it"
        }
        # The gate is read from the deployment database, so an attestation cannot be
        # issued for a deployment that is not active. The CLI checks this again; doing it
        # here means the refusal comes before the phrase prompt.
        $attestArgs = @("-m", "term1_ai_worker.d4r1_deployment_keys_cli", "attest",
                        "--source-root", $RepoRoot, "--expected-commit", $ApprovedCommit,
                        "--admission-path", $AdmissionPath, "--bundle-dir", $BundleRoot,
                        "--trusted-local-root", $TrustedLocalRoot,
                        "--hmac-key-path", $HmacKeyPath, "--key-dir", $KeyDir,
                        "--deployment-id", $DeploymentId, "--database-url", $DatabaseUrl,
                        "--attestation-path", $AttestationPath)
        if ($Replace) { $attestArgs += "--replace" }
        & $BackendPython @attestArgs
        if ($LASTEXITCODE -ne 0) { Stop-Decision "attestation_refused" }
        Write-Host ""
        Write-Host "The attestation is a SIGNED STATEMENT ABOUT the artifact, not a copy of it"
        Write-Host "and not a copy of the key. The original key never leaves your custody."
    }

    "stage" {
        if (-not $AttestationPath) { Stop-Decision "attestation_path_not_supplied" }
        if (-not $AnchorPath) { Stop-Decision "anchor_path_not_supplied" }
        if (-not $BundleRoot) { Stop-Decision "bundle_root_not_supplied" }
        if (-not $DeploymentKeyId) {
            Stop-Decision "deployment_key_id_not_supplied: the stage command refuses an anchor it has no independent pin for"
        }
        # R4-R2 F04: the staged root comes from the SHARED contract, not from a string
        # written here. Phase C previously handed the worker ``staging\worker`` while the
        # stage command wrote to ``staging\worker\staged``; because the loader resolves
        # bundle_dir = staging_root / bundle_name, the worker looked one directory too
        # high. Deriving both from deployment_contract.Layout removes the possibility.
        $Canonical = Get-DeploymentLayout
        $StagedRoot = $Canonical.staged_root
        if (-not (Test-Path -LiteralPath $StagedRoot)) {
            New-Item -ItemType Directory -Path $StagedRoot -Force | Out-Null
        }
        & $BackendPython -m term1_ai_worker.d4r1_deployment_keys_cli stage `
            --attestation-path $AttestationPath --anchor-path $AnchorPath `
            --bundle-dir $BundleRoot --staging-root $StagedRoot `
            --expected-key-id $DeploymentKeyId
        if ($LASTEXITCODE -ne 0) { Stop-Decision "stage_refused" }

        # The staged tree must be READABLE by the worker and mutable by nobody else. The
        # policy is applied and then re-read, because applying an ACE is not the same
        # claim as having verified it.
        if (-not $WorkerAccount) {
            Stop-Decision "worker_account_not_supplied: the staged tree's DACL names the worker; without the account it cannot be sealed"
        }
        $stagedBundle = Get-ChildItem -LiteralPath $StagedRoot -Directory | Select-Object -First 1
        if ($null -eq $stagedBundle) { Stop-Decision "staged_bundle_absent_after_stage" }
        Write-Host ""
        Write-Host "STAGED_BUNDLE=$($stagedBundle.FullName)"
        Write-Host "Applying the restricted-stage DACL: owner FULL, worker READ, nobody else."
        & icacls $stagedBundle.FullName /inheritance:r `
            /grant:r "${WorkerAccount}:(OI)(CI)RX" | Out-Null
        if ($LASTEXITCODE -ne 0) { Stop-Decision "staged_acl_failed" }
        # Re-read the tree we just sealed. Applying an ACE is not the same claim as having
        # verified it, and the whole point of reviewing this step is that the seal is
        # checked rather than asserted.
        $stagedProbe = Join-Path $PSScriptRoot "probes\verify_staged_tree.py"
        if (-not (Test-Path -LiteralPath $stagedProbe)) {
            Stop-Decision "probe_missing: probes\verify_staged_tree.py is not in the package"
        }
        & $BackendPython -I $stagedProbe --staged-root $StagedRoot --repo-root $RepoRoot `
            --custodian-sid $([Security.Principal.WindowsIdentity]::GetCurrent().User.Value) `
            --worker-account $WorkerAccount
        if ($LASTEXITCODE -ne 0) {
            Stop-Decision "staged_tree_custody_unverified: the sealed tree does not satisfy the restricted-stage policy (see VERDICT lines above)"
        }
        Write-Host "STAGED_TREE_CUSTODY=VERIFIED"

        # R4-R2 F04: the bundled name is recorded so consumers never re-derive it and the
        # readiness record can carry the exact staged path.
        $StagedBundleName = $stagedBundle.Name
        Write-Host "STAGED_BUNDLE_NAME=$StagedBundleName"
        $StageRecordPath = Join-Path $OpsRoot "phase-b-stage-record.json"
        ([ordered]@{
            record_kind  = "stage_record"
            staged_root  = $StagedRoot
            bundle_name  = $StagedBundleName
            staged_bundle = $stagedBundle.FullName
            attestation_path = $AttestationPath
            anchor_path  = $AnchorPath
            worker_account = $WorkerAccount
            issued_at_utc = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
        } | ConvertTo-Json -Depth 4) | Set-Content -Path $StageRecordPath -Encoding utf8
        Write-Host "STAGE_RECORD=$StageRecordPath"
    }

    "readiness" {
        # R4-R1 F02: EXECUTION_READINESS is a Phase B verdict, and it is issued only when
        # every artifact an execution needs actually exists and is sealed. Phase A cannot
        # issue it (it must not require these files) and Phase C must not proceed without
        # it. That is the acyclic ordering, made checkable.
        # R4-R2 F04: every path Phase C will consume is resolved HERE, from the shared
        # contract, and written into the record. Phase C then reads them rather than
        # recomputing -- which is the entire fix: a consumer that re-derives a path is a
        # consumer that can derive a different one.
        $Canonical = Get-DeploymentLayout
        $StagedRoot = $Canonical.staged_root
        # The staged bundle name comes from the stage record, so this decision cannot name
        # a directory the stage decision did not create.
        $StageRecordPath = Join-Path $OpsRoot "phase-b-stage-record.json"
        if (-not (Test-Path -LiteralPath $StageRecordPath)) {
            Stop-Decision "stage_record_missing: run -Decision stage first; readiness is a verdict about what stage produced"
        }
        $StageRecord = Get-Content -LiteralPath $StageRecordPath -Raw | ConvertFrom-Json
        $BundleName = $StageRecord.bundle_name
        $StagedBundlePath = $StageRecord.staged_bundle
        if (-not $BundleName -or -not (Test-Path -LiteralPath $StagedBundlePath)) {
            Stop-Decision "staged_bundle_missing: the record names $StagedBundlePath, which is not there"
        }

        $checks = [ordered]@{}
        $checks["preparation_verdict"] = (Test-Path -LiteralPath $ReportFile)
        $checks["deployment_key"] = (Test-Path -LiteralPath (Join-Path $KeyDir "deployment_attestation_ed25519.key.pem"))
        $checks["trust_anchor"] = (Test-Path -LiteralPath $AnchorPath)
        $checks["attestation"] = (Test-Path -LiteralPath $AttestationPath)
        $StagedRoot = Join-Path $OpsRoot "staging\worker\staged"
        $checks["staged_tree"] = (Test-Path -LiteralPath $StagedBundlePath)
        $checks["admission"] = (Test-Path -LiteralPath (Join-Path $OpsRoot "admission.json"))
        # Activation is a DURABLE state, read through the gate rather than trusted from a
        # file. A refusal here means the deployment is not active, not that a file is
        # missing, and the two must not be reported the same way.
        Write-Host "--- activation gate ---"
        Read-Back -Label "readiness-activation"
        foreach ($name in $checks.Keys) {
            Write-Host ("{0,-34} {1}" -f ("READY_" + $name.ToUpper()), $checks[$name])
        }
        $missing = @($checks.Keys | Where-Object { -not $checks[$_] })
        if ($missing.Count -gt 0) {
            Stop-Decision ("execution_readiness_incomplete: " + ($missing -join ","))
        }

        # Existence is not readiness. A placeholder file at each path would satisfy every
        # check above, and a readiness record that a placeholder can satisfy is the defect
        # this phase exists to prevent. Each artifact is therefore VERIFIED:
        #   * the attestation against the trust anchor and the staged bytes, by the same
        #     `verify` path the worker uses at startup;
        #   * the staged tree against the custody policy it will be read under.
        Write-Host "--- verifying the attestation against the anchor and the staged bytes ---"
        Push-Location $RepoRoot
        try {
            & $BackendPython -m term1_ai_worker.d4r1_deployment_keys_cli verify `
                --attestation-path $AttestationPath `
                --anchor-path $AnchorPath `
                --staging-root $StagedRoot `
                --commit $ApprovedCommit `
                --tree $ApprovedTree `
                --deployment-id $DeploymentId
            $verifyExit = $LASTEXITCODE
        } finally {
            Pop-Location
        }
        if ($verifyExit -ne 0) {
            Stop-Decision "execution_readiness_attestation_unverified: the attestation does not verify against the anchor for this revision and these staged bytes (exit $verifyExit)"
        }
        Write-Host "ATTESTATION_VERIFIED=TRUE"

        Write-Host "--- verifying the staged tree custody ---"
        $stagedProbe = Join-Path $PSScriptRoot "probes\verify_staged_tree.py"
        if (-not (Test-Path -LiteralPath $stagedProbe)) {
            Stop-Decision "probe_missing: probes\verify_staged_tree.py is not in the package"
        }
        & $BackendPython -I $stagedProbe --staged-root $StagedRoot --repo-root $RepoRoot `
            --custodian-sid $([Security.Principal.WindowsIdentity]::GetCurrent().User.Value) `
            --worker-account $WorkerAccount
        if ($LASTEXITCODE -ne 0) {
            Stop-Decision "execution_readiness_staged_tree_unverified: the sealed tree does not satisfy the restricted-stage policy"
        }
        Write-Host "STAGED_TREE_CUSTODY=VERIFIED"

        # R4-R2 F04: the bundled name is recorded so consumers never re-derive it and the
        # readiness record can carry the exact staged path.
        $StagedBundleName = $stagedBundle.Name
        Write-Host "STAGED_BUNDLE_NAME=$StagedBundleName"
        $StageRecordPath = Join-Path $OpsRoot "phase-b-stage-record.json"
        ([ordered]@{
            record_kind  = "stage_record"
            staged_root  = $StagedRoot
            bundle_name  = $StagedBundleName
            staged_bundle = $stagedBundle.FullName
            attestation_path = $AttestationPath
            anchor_path  = $AnchorPath
            worker_account = $WorkerAccount
            issued_at_utc = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
        } | ConvertTo-Json -Depth 4) | Set-Content -Path $StageRecordPath -Encoding utf8
        Write-Host "STAGE_RECORD=$StageRecordPath"
        # R4-R2 F04: the record carries EVERY value Phase C consumes, including the exact
        # staged root, the bundle name and the custodian SID. ``deployment_contract``
        # declares the required key set and Phase C validates against it, so a key this
        # records and a key Phase C needs cannot drift apart.
        $readiness = [ordered]@{
            record_kind               = "execution_readiness"
            phase                     = "B"
            deployment_id             = $DeploymentId
            reviewed_commit_sha       = $ApprovedCommit
            reviewed_tree_sha         = $ApprovedTree
            preparation_verdict       = $ReportFile
            deployment_key_id         = $DeploymentKeyId
            producer_key_id           = $ProducerKeyId
            anchor_path               = $Canonical.anchor
            attestation_path          = $Canonical.attestation
            staging_root              = $Canonical.staging_root
            staged_root               = $StagedRoot
            bundle_name               = $BundleName
            staged_bundle             = $StagedBundlePath
            custodian_sid             = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
            worker_account            = $WorkerAccount
            worker_sid                = $WorkerSid
            database_url              = $DatabaseUrl
            worker_port               = $WorkerPort
            deployment_key_dir        = $Canonical.deployment_key_dir
            worker_token              = $Canonical.worker_token
            # R2B item 3: carried straight through from Phase A's record, so Phase C
            # launches the resources Phase A provisioned rather than re-deriving any of
            # them from a root.
            protected_source          = $PhaseA.protected_source
            protected_source_head     = $PhaseA.protected_source_head
            protected_source_tree     = $PhaseA.protected_source_tree
            backend_python            = $PhaseA.backend_python
            ocr_python                = $PhaseA.ocr_python
            worker_python             = $PhaseA.worker_python
            operational_database      = $PhaseA.operational_database
            preserved_source_database = $PhaseA.preserved_source_database
            owner_database_sha256     = $PhaseA.owner_database_sha256
            role_temp_dirs            = $PhaseA.role_temp_dirs
            launcher_root             = $PhaseA.launcher_root
            runtime_root              = $PhaseA.runtime_dirs
            runtime_copies            = $PhaseA.runtime_copies
            # R2C-2: the Git the restricted roles must be able to RUN. Phase A resolved it
            # as the owner; it is carried through rather than re-derived, because the
            # account that re-derived it might be one that cannot see Git at all.
            git_executable            = $PhaseA.git_executable
            git_directory             = $PhaseA.git_directory
            asserts_authorization     = $true
            issued_at_utc             = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
        }
        $readinessPath = $Canonical.readiness_record

        # Validate our own output against the contract before announcing a PASS. A record
        # that Phase C would reject is not readiness, and finding that out at Phase C --
        # under the restricted account, after the owner has moved on -- is too late.
        $readiness | ConvertTo-Json -Depth 6 | Set-Content -Path $readinessPath -Encoding utf8
        & $BackendPython -I (Join-Path $PSScriptRoot "deployment_contract.py") `
            --readiness $readinessPath --ops-root $OpsRoot --repo-root $RepoRoot
        if ($LASTEXITCODE -ne 0) {
            Stop-Decision "readiness_record_incomplete: the record does not name everything Phase C consumes (see READINESS_MISSING_KEY above)"
        }
        Write-Host ""
        Write-Host "EXECUTION_READINESS=PASS"
        Write-Host "READINESS_RECORD=$readinessPath"
        Write-Host "Phase C refuses to start any role without this record."
    }

    # ----------------------------------------------------------------------- #
    "status" {
        Write-Host "Read-only status. Grants nothing, changes nothing."
        if (-not $AssessmentId) { Stop-Decision "assessment_id_required" }
        Write-Host "--- activation / publication gate ---"
        Read-Back -Label "status"
        Write-Host "--- Patient B for the named assessment ---"
        & $BackendPython $Operate patient-b-status --assessment-id $AssessmentId
        if ($LASTEXITCODE -ne 0) { Stop-Decision "patient_b_status_refused" }
    }

    # ----------------------------------------------------------------------- #
    "revoke" {
        Write-Host ""
        Write-Host "Revocation of $RevokeKind. Effective at the next read; no restart is needed."
        Write-Host "Revoking an OCR scope does NOT cancel a worker that was already admitted."
        $Phrase = Read-Host "Type the revocation phrase exactly as documented, or press Enter to abort"
        if ([string]::IsNullOrWhiteSpace($Phrase)) {
            Write-Host "ABORTED by owner. NOTHING_REVOKED"; exit 0
        }
        & $BackendPython $Operate revoke --kind $RevokeKind --confirm $Phrase --audit $Audit
        if ($LASTEXITCODE -ne 0) { Stop-Decision "revocation_failed" }

        # A revocation you did not read back is a revocation you do not know happened.
        if ($RevokeKind -eq "ocr-scope") {
            & $BackendPython -I $OcrScopeProbe --expect-state REVOKED | Out-Host
            if ($LASTEXITCODE -ne 0) { Stop-Decision "revocation_not_effective" }
        } else {
            if (-not $AssessmentId) { Stop-Decision "assessment_id_required_for_readback" }
            & $BackendPython $Operate patient-b-status --assessment-id $AssessmentId
            if ($LASTEXITCODE -eq 0) { Stop-Decision "patient_b_still_live_after_revocation" }
            Write-Host "REVOCATION_EFFECTIVE=patient-b (the read gate now refuses)"
        }
    }
}

Write-Host ""
Write-Host "DECISION=$Decision"
Write-Host "OUTCOME=DONE"
Write-Host "DEPLOYMENT_ID=$DeploymentId"
Write-Host "Next: run the NEXT decision as its own command. None is implied by this one."
exit 0
