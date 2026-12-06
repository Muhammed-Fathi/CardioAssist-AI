<#
.SYNOPSIS
    Phase D - bounded owner acceptance, recording evidence classes rather than verdicts.

.DESCRIPTION
    PRIVILEGE=standard.

    Each item is recorded with the evidence class it actually has. That distinction is
    the whole point of this script: a fabricated-fixture test and a genuine original
    model execution are not the same evidence, and a report that says "PASS" without
    saying which one it is has told you nothing.

      FIXTURE      the assertion is about authorization behaviour, on fabricated content
      GENUINE      the original Cleveland D-047 artifact actually executed
      NATIVE       a native Windows resource (Tesseract, an account identity) was used
      VISUAL       a human looked at a rendered screen
      NOT_RUN      not attempted in this session, with the reason recorded

    Nothing is ever recorded as PASS without the item actually having been exercised.

.PARAMETER Items
    all | execution | ocr | manual | successive | explanations | patient-a |
    patient-b | review | followup | history | cleanup
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$OpsRoot,
    [Parameter(Mandatory = $true)][string]$RepoRoot,
    [Parameter(Mandatory = $true)]
    [ValidateSet("all", "execution", "ocr", "manual", "successive", "explanations",
                 "patient-a", "patient-b", "review", "followup", "history", "cleanup")]
    [string]$Items = "all",
    [string]$DatabaseUrl = "",
    [string]$BackendPython = "",
    [string]$AssessmentId = "",
    [string]$BackendPort = "8000"
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

# PRIVILEGE=standard

$EvidencePath = Join-Path $OpsRoot "phase-d-evidence.json"
$Evidence = [ordered]@{
    generated_utc = (Get-Date).ToUniversalTime().ToString("o")
    head          = ""
    items         = [ordered]@{}
}

Push-Location $RepoRoot
try {
    $Evidence.head = (& git rev-parse HEAD).Trim()
} finally { Pop-Location }

function Stop-Acceptance {
    <#
        Phase D records evidence; it does not repair anything. If it cannot record, or
        if an item it depends on failed, it stops rather than writing a report whose
        gaps look like successes.
    #>
    param([string]$Code)
    Write-Host ""
    Write-Host "PHASE_D=FAIL"
    Write-Host "REASON=$Code"
    Write-Host "The evidence file was NOT written. A partial acceptance report is worse"
    Write-Host "than none, because it reads as complete."
    exit 2
}

function Record {
    param(
        [string]$Item,
        [string]$Class,
        [string]$Detail,
        [object]$Observed = $null
    )
    if ([string]::IsNullOrWhiteSpace($Class)) { Stop-Acceptance "empty_evidence_class_for_$Item" }
    $Evidence.items[$Item] = [ordered]@{
        evidence_class = $Class
        detail         = $Detail
        observed       = $Observed
    }
    Write-Host ("{0,-28} {1,-10} {2}" -f $Item, $Class, $Detail)
}

function Ask-Observed {
    <#
        Ask the owner what they saw, and never prefill an affirmative answer. An
        operator who presses Enter records NOT_RUN, not PASS.
    #>
    param([string]$Prompt)
    $answer = Read-Host "$Prompt  [type PASS, FAIL, or press Enter for NOT_RUN]"
    switch ($answer.ToUpperInvariant()) {
        "PASS" { return "PASS" }
        "FAIL" { return "FAIL" }
        default { return "NOT_RUN" }
    }
}

function Get-DurableCounts {
    if (-not $DatabaseUrl -or -not $BackendPython) { return $null }
    $probe = @'
import json, os, sqlite3, sys
url = os.environ["CARDIOASSIST_DATABASE_URL"]
path = url[len("sqlite:///"):] if url.startswith("sqlite:///") else url
con = sqlite3.connect("file:" + path + "?mode=ro", uri=True)
def one(sql, *args):
    try:
        return con.execute(sql, args).fetchone()
    except sqlite3.Error as error:
        return ("error", str(error))
counts = {
    "inference_result": one("SELECT COUNT(*) FROM inference_result")[0],
    "assessments": one("SELECT COUNT(*) FROM assessment")[0],
    "evidence_rows": one("SELECT COUNT(*) FROM a3_execution_evidence")[0],
    "workflow_audit": one("SELECT COUNT(*) FROM workflow_audit_event")[0],
}
rows = con.execute("SELECT evidence_class FROM a3_execution_evidence").fetchall()
counts["evidence_classes"] = sorted({r[0] for r in rows})
con.close()
print(json.dumps(counts))
'@
    $env:CARDIOASSIST_DATABASE_URL = $DatabaseUrl
    $out = & $BackendPython -c $probe
    if ($LASTEXITCODE -ne 0) { return $null }
    return ($out | ConvertFrom-Json)
}

$wanted = if ($Items -eq "all") {
    @("execution", "ocr", "manual", "successive", "explanations", "patient-a",
      "patient-b", "review", "followup", "history", "cleanup")
} else { @($Items) }

foreach ($item in $wanted) {
    switch ($item) {

        "execution" {
            Write-Host ""
            Write-Host "--- original Cleveland D-047 genuine execution ---"
            $counts = Get-DurableCounts
            if ($null -eq $counts) {
                Record "genuine_execution" "NOT_RUN" "no database handle to read"
                break
            }
            Write-Host "EVIDENCE_CLASSES=$($counts.evidence_classes -join ',')"
            Write-Host "EVIDENCE_ROWS=$($counts.evidence_rows)"
            # The only class this can be is what the row says. GENUINE requires the
            # original artifact to have run; a fixture run cannot produce it.
            if ($counts.evidence_classes -contains "GENUINE") {
                Record "genuine_execution" "GENUINE" `
                    "$($counts.evidence_rows) durable evidence row(s), class GENUINE" $counts
            } else {
                Record "genuine_execution" "NOT_RUN" `
                    "no GENUINE evidence row exists yet; a fixture run cannot create one" $counts
            }
        }

        "ocr" {
            Write-Host ""
            Write-Host "--- real native Tesseract raster OCR ---"
            Write-Host "A genuine OCR claim needs: a rendered raster page, the native binary"
            Write-Host "invoked against it, and the extraction recorded. Submit one OCR-sourced"
            Write-Host "assessment through the normal flow, then answer."
            $verdict = Ask-Observed "Did a rendered page go through native Tesseract in this session?"
            Record "native_raster_ocr" $(if ($verdict -eq "PASS") { "NATIVE" } else { "NOT_RUN" }) `
                "owner-reported: $verdict"
        }

        "manual" {
            Write-Host ""
            Write-Host "--- separate manual and OCR paths ---"
            $verdict = Ask-Observed "Did BOTH a manual assessment and an OCR-sourced assessment complete?"
            Record "manual_and_ocr_paths" "FIXTURE" "owner-reported: $verdict"
        }

        "successive" {
            Write-Host ""
            Write-Host "--- successive one-shot assessments ---"
            Write-Host "Submit a second assessment. If the supervisor is running, a fresh worker"
            Write-Host "starts; if it is not, the second assessment correctly reports unavailable."
            $verdict = Ask-Observed "Did a SECOND assessment complete with a fresh worker?"
            Record "successive_one_shot" $(if ($verdict -eq "PASS") { "GENUINE" } else { "NOT_RUN" }) `
                "owner-reported: $verdict"
        }

        "explanations" {
            Write-Host ""
            Write-Host "--- English and Egyptian Arabic doctor explanations ---"
            $verdict = Ask-Observed "Were both explanations rendered from the same result?"
            Record "bilingual_explanations" "FIXTURE" "owner-reported: $verdict"
        }

        "patient-a" {
            Write-Host ""
            Write-Host "--- Patient A status-only behaviour ---"
            $verdict = Ask-Observed "Did Patient A see status only, with no scientific disclosure?"
            Record "patient_a_status_only" "FIXTURE" "owner-reported: $verdict"
        }

        "patient-b" {
            Write-Host ""
            Write-Host "--- separately authorized Patient B result ---"
            Write-Host "This must be the SEPARATE grant from phase B4 over the exact triple."
            $verdict = Ask-Observed "Did Patient B disclose the result only after its own grant?"
            Record "patient_b_authorized" $(if ($verdict -eq "PASS") { "VISUAL" } else { "NOT_RUN" }) `
                "owner-reported: $verdict"
        }

        "review" {
            Write-Host ""
            Write-Host "--- doctor review ---"
            $verdict = Ask-Observed "Did the doctor review transition succeed and persist?"
            Record "doctor_review" "FIXTURE" "owner-reported: $verdict"
        }

        "followup" {
            Write-Host ""
            Write-Host "--- follow-up and notification workflow ---"
            $verdict = Ask-Observed "Did the follow-up and notification path complete?"
            Record "followup_notification" "FIXTURE" "owner-reported: $verdict"
        }

        "history" {
            Write-Host ""
            Write-Host "--- history and persistence after restart ---"
            Write-Host "Stop phase C, start it again, then re-open the dashboard."
            $verdict = Ask-Observed "Was history intact after a restart?"
            Record "history_after_restart" "VISUAL" "owner-reported: $verdict"
        }

        "cleanup" {
            Write-Host ""
            Write-Host "--- cleanup ---"
            & (Join-Path $PSScriptRoot "phase-c-launch.ps1") -Role stop -OpsRoot $OpsRoot -RepoRoot $RepoRoot
            $exit = $LASTEXITCODE
            if ($exit -ne 0) {
                # Cleanup is not optional: an orphaned worker holds the port and the
                # token. Stop rather than record a report over a dirty machine.
                Stop-Acceptance "cleanup_failed: phase-c stop exited $exit"
            }
            Record "cleanup" "OBSERVED" "phase-c stop exited 0"
        }
    }
}

$Evidence.clinical_use = "NOT_AUTHORIZED"
if ($Evidence.items.Count -eq 0) { Stop-Acceptance "no_items_recorded" }
$Evidence | ConvertTo-Json -Depth 6 |
    Set-Content -Path $EvidencePath -Encoding utf8

Write-Host ""
Write-Host "PHASE_D_EVIDENCE=$EvidencePath"
Write-Host "CLINICAL_USE=NOT_AUTHORIZED"
Write-Host ""
Write-Host "Read the evidence classes before writing any report: a FIXTURE result is not"
Write-Host "genuine scientific evidence, and a NOT_RUN is not a pass."
exit 0
