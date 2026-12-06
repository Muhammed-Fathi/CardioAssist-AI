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
    [ValidateSet("activation", "admission", "ocr-scope", "patient-b", "status", "revoke")]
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
    [ValidateSet("patient-b", "ocr-scope")][string]$RevokeKind = "patient-b"
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

# Script-scoped so the functions below can read the reviewed pair and the validated
# Phase A report without re-reading (and therefore re-validating) them.
$script:ApprovedCommit = $ApprovedCommit
$script:ApprovedTree = $ApprovedTree
$script:PhaseAReport = $null

# PRIVILEGE=standard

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
$ReportFile = Join-Path $OpsRoot "phase-a-report.json"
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
$ReportDbHash = "$($PhaseA.database_sha256_post)".ToUpperInvariant()
$ActualDbPath = $DatabaseUrl -replace "^sqlite:///", ""
if (-not (Test-Path -LiteralPath $ActualDbPath)) {
    Stop-Decision "database_missing: $ActualDbPath"
}
$ActualDbHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $ActualDbPath).Hash.ToUpperInvariant()
if ($ReportDbHash -and $ReportDbHash -ne $ActualDbHash) {
    Stop-Decision "phase_a_database_drifted: the prepared database is not the one Phase A reviewed"
}
if ($PhaseA.ops_root -ne $OpsRoot) {
    Stop-Decision "phase_a_ops_root_mismatch: the report describes '$($PhaseA.ops_root)'"
}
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
        $report = Get-Content (Join-Path $OpsRoot "phase-a-report.json") -Raw | ConvertFrom-Json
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
        $report = Get-Content (Join-Path $OpsRoot "phase-a-report.json") -Raw | ConvertFrom-Json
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
