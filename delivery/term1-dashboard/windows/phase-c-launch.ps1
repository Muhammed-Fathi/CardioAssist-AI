<#
.SYNOPSIS
    Phase C - start the four roles, each under its own Windows identity.

.DESCRIPTION
    PRIVILEGE=standard for this script. Starting a process as another account needs
    that account's credentials, which the owner enters interactively; starting a
    service needs elevation and is a separate, explicit form.

    Roles and their real entry points (verified against source, not assumed):

      backend    uvicorn backend.app.main:app, started through a launcher file that
                 passes allow_prepared_integration_stage=True as a CONSTRUCTOR
                 argument. Nothing reads an environment variable for this; setting
                 one would silently have no effect and the backend would refuse to
                 start against the prepared database.
      ocr        backend.app.term1_c2_documents.windows_launch_worker, which builds
                 the strict environment allowlist from a protected config file. The
                 daemon itself (backend.app.term1_c2_documents.worker) refuses any
                 non-allowlisted variable, so it cannot be started from a normal
                 logon session.
      worker     delivery/term1-dashboard/scripts/worker_supervisor.py, which runs
                 the reviewed one-shot worker launcher (run_worker.py). The worker
                 module has no __main__ and must never be started with -m.
      dashboard  streamlit run delivery/term1-dashboard/app.py, in its own venv.

.PARAMETER Role
    backend | ocr | worker | dashboard | stop | inspect
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet("backend", "ocr", "worker", "dashboard", "stop", "inspect")]
    [string]$Role,

    [Parameter(Mandatory = $true)][string]$OpsRoot,
    [Parameter(Mandatory = $true)][string]$RepoRoot,

    [string]$BackendPython = "",
    [string]$OcrPython = "",
    [string]$WorkerPython = "",
    [string]$DashboardPython = "",
    [string]$DatabaseUrl = "",
    [string]$DeploymentId = "",
    [int]$BackendPort = 8000,
    [int]$EducationalWorkerPort = 8099,
    [int]$OcrWorkerPort = 8098,
    [string]$DashboardPort = "8501",

    # Role accounts. Supplied by the owner; never invented, never defaulted to the
    # owner's own account (that would silently remove the isolation).
    [string]$BackendAccount = "",
    [string]$OcrAccount = "",
    [string]$WorkerAccount = ""
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

# PRIVILEGE=standard

$Logs = Join-Path $OpsRoot "logs"
if (-not (Test-Path $Logs)) { throw "phase-a layout missing at $OpsRoot; run phase-a-prepare.ps1 first" }

function Fail {
    param([string]$Code)
    Write-Host "LAUNCH=$Role"
    Write-Host "OUTCOME=REFUSED"
    Write-Host "REASON=$Code"
    exit 2
}

function Assert-RevisionStillApproved {
    <#
        Starting a process against a checkout that has drifted from the approved
        revision is exactly how an unreviewed change gets executed. Check it here.
    #>
    $report = Get-Content (Join-Path $OpsRoot "phase-a-report.json") -Raw | ConvertFrom-Json
    Push-Location $RepoRoot
    try {
        $head = (& git rev-parse HEAD).Trim()
        $tree = (& git rev-parse 'HEAD^{tree}').Trim()
        $dirty = (& git status --porcelain)
    } finally { Pop-Location }
    if ($head -ne $report.head) { Fail "commit_drifted_since_phase_a" }
    if ($tree -ne $report.tree) { Fail "tree_drifted_since_phase_a" }
    if ($dirty) { Fail "working_tree_dirty" }
    Write-Host "REVIEWED_COMMIT=$head"
    Write-Host "REVIEWED_TREE=$tree"
}

function Assert-ProcessOwner {
    <#
        A different interpreter is not a different Windows security identity.
        subprocess.Popen and Start-Process inherit the launching account, so the ONLY
        way to know is to ask the child's own process token.
    #>
    param([int]$ProcessId, [string]$ExpectedAccount, [string]$RoleName)
    Start-Sleep -Milliseconds 750
    $owner = Get-CimInstance Win32_Process -Filter "ProcessId = $ProcessId" |
        Invoke-CimMethod -MethodName GetOwner
    if ($owner.ReturnValue -ne 0) { Fail "${RoleName}_owner_unreadable" }
    $actual = "$($owner.Domain)\$($owner.User)"
    Write-Host "PROCESS_OWNER=$actual"
    if ($actual -ieq "$env:USERDOMAIN\$env:USERNAME") {
        Fail "${RoleName}_is_running_as_the_owner: isolation is not in place"
    }
    if ($ExpectedAccount) {
        $expectedLeaf = ($ExpectedAccount -split '\\')[-1]
        if ($actual -notlike "*$expectedLeaf") {
            Fail "${RoleName}_owner_is_not_the_intended_account"
        }
    }
}

function Get-ListeningPorts {
    param([int[]]$Ports)
    Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue |
        Where-Object { $Ports -contains $_.LocalPort } |
        Select-Object -Property @('LocalAddress', 'LocalPort', 'OwningProcess')
}

function Wait-ForListener {
    <#
        Listener-ready is the THIRD of five distinct stages, not proof that anything
        executed. This function only ever reports readiness.
    #>
    param([int]$Port, [int]$TimeoutSeconds = 120)
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        $conn = Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue |
            Where-Object { $_.LocalPort -eq $Port -and $_.LocalAddress -in @("127.0.0.1", "0.0.0.0", "::1") }
        if ($conn) { return $conn | Select-Object -First 1 }
        Start-Sleep -Milliseconds 500
    }
    return $null
}

Assert-RevisionStillApproved

switch ($Role) {

    # ----------------------------------------------------------------------- #
    "backend" {
        if (-not $BackendPython -or -not (Test-Path $BackendPython)) { Fail "backend_python_missing" }
        if (-not $DatabaseUrl) { Fail "database_url_not_supplied" }
        if (-not $BackendAccount) { Fail "backend_account_not_supplied" }

        # The prepared stage is selected by a constructor argument and by nothing
        # else: no environment variable and no request can turn it on. This launcher
        # is generated, not typed, so the selection is auditable in the ops root.
        $Launcher = Join-Path $OpsRoot "launchers\run_backend.py"
        @'
import sys, os
sys.path.insert(0, os.environ["CAI_ROOT"])
import uvicorn
from backend.app.main import create_app

app = create_app(allow_prepared_integration_stage=True)
uvicorn.run(app, host="127.0.0.1", port=int(os.environ["CAI_PORT"]), log_level="warning")
'@ | Set-Content -Path $Launcher -Encoding utf8

        # The backend is the owner of the private document root and the DIALER of the
        # OCR worker, so it needs the C2 settings. They come from a protected file
        # rather than a command line, because two of them are secrets.
        $BackendConfigPath = Join-Path $OpsRoot "secrets\backend-config.json"
        if (-not (Test-Path $BackendConfigPath)) {
            Fail "backend_config_missing: write it first (see the package README); this script will not invent IPC secrets"
        }
        $backendConfig = Get-Content $BackendConfigPath -Raw | ConvertFrom-Json
        $descriptor = & $BackendPython (Join-Path $PSScriptRoot "describe_acl.py") $BackendConfigPath
        if ($LASTEXITCODE -ne 0) { Fail "backend_config_acl_unreadable" }
        $sd = $descriptor | ConvertFrom-Json
        $acesJson = $sd.aces | ConvertTo-Json -Depth 4 -Compress
        $backendConfigClass = & $BackendPython (Join-Path $PSScriptRoot "classify_acl.py") $acesJson $sd.owner
        Write-Host "BACKEND_CONFIG_ACL=$backendConfigClass"
        if ($backendConfigClass -ne "PROTECTED") {
            Fail "backend_config_not_private: the file carrying IPC secrets is readable beyond its owner"
        }

        $env:CAI_ROOT = $RepoRoot
        $env:CAI_PORT = "$BackendPort"
        $env:CARDIOASSIST_DATABASE_URL      = $DatabaseUrl
        $env:CARDIOASSIST_PRIVATE_DOC_DIR   = $backendConfig.CARDIOASSIST_PRIVATE_DOC_DIR
        $env:CARDIOASSIST_OCR_WORKER_URL    = "http://127.0.0.1:$OcrWorkerPort"
        $env:CARDIOASSIST_OCR_IPC_TOKEN     = (Get-Content (Join-Path $OpsRoot "secrets\ocr-ipc.token") -Raw).Trim()

        $proc = Start-Process -FilePath $BackendPython `
            -ArgumentList $Launcher `
            -WorkingDirectory $RepoRoot `
            -RedirectStandardOutput (Join-Path $Logs "backend.out.log") `
            -RedirectStandardError  (Join-Path $Logs "backend.err.log") `
            -PassThru
        Write-Host "BACKEND_PID=$($proc.Id)"
        Assert-ProcessOwner -ProcessId $proc.Id -ExpectedAccount $BackendAccount -RoleName "backend"

        $listener = Wait-ForListener -Port $BackendPort
        if (-not $listener) { Fail "backend_never_listened" }
        Write-Host "BACKEND_LISTENER=READY 127.0.0.1:$BackendPort"

        # A listener is not a working API: read the real surface.
        try {
            $spec = Invoke-RestMethod "http://127.0.0.1:$BackendPort/openapi.json" -TimeoutSec 15
        } catch {
            Fail "backend_api_not_answerable: the port is open but the app is not serving"
        }
        $operations = 0
        foreach ($item in $spec.paths.PSObject.Properties) {
            $operations += ($item.Value.PSObject.Properties |
                Where-Object { $_.Name -in @('get', 'post', 'patch', 'delete', 'put') }).Count
        }
        Write-Host "BACKEND_PATHS=$($spec.paths.PSObject.Properties.Count)"
        Write-Host "BACKEND_OPERATIONS=$operations"
        if ($operations -ne 47) {
            Fail "backend_surface_unexpected: expected 47 operations, saw $operations"
        }
        Write-Host "BACKEND=READY"
    }

    # ----------------------------------------------------------------------- #
    "ocr" {
        if (-not $OcrPython -or -not (Test-Path $OcrPython)) { Fail "ocr_python_missing" }
        if (-not $OcrAccount) { Fail "ocr_account_not_supplied" }

        # The daemon refuses any non-allowlisted variable, so it must be started
        # through the reviewed launcher with a protected config file. The config is
        # written here, once, with the keys the launcher actually requires.
        $ConfigPath = Join-Path $OpsRoot "secrets\ocr-worker-config.json"
        if (-not (Test-Path $ConfigPath)) {
            Fail "ocr_config_missing: write it first (see the package README, section C2); this script will not invent a token"
        }

        # The config is private because it carries the IPC token, and the launcher
        # refuses keys it does not know. Both are checked before anything starts.
        $descriptor = & $BackendPython (Join-Path $PSScriptRoot "describe_acl.py") $ConfigPath
        if ($LASTEXITCODE -ne 0) { Fail "ocr_config_acl_unreadable" }
        $sd = $descriptor | ConvertFrom-Json
        $acesJson = $sd.aces | ConvertTo-Json -Depth 4 -Compress
        $configClass = & $BackendPython (Join-Path $PSScriptRoot "classify_acl.py") $acesJson $sd.owner
        Write-Host "OCR_CONFIG_ACL=$configClass"
        if ($configClass -ne "PROTECTED") {
            Fail "ocr_config_not_private: the file carrying the IPC token is readable beyond its owner"
        }

        $env:CAI_ROOT = $RepoRoot
        $launcherArgs = @(
            "-m", "backend.app.term1_c2_documents.windows_launch_worker",
            "--config", $ConfigPath,
            "--port", "$OcrWorkerPort"
        )
        $proc = Start-Process -FilePath $OcrPython -ArgumentList $launcherArgs `
            -WorkingDirectory $RepoRoot `
            -RedirectStandardOutput (Join-Path $Logs "ocr.out.log") `
            -RedirectStandardError  (Join-Path $Logs "ocr.err.log") `
            -PassThru
        Write-Host "OCR_PID=$($proc.Id)"
        Assert-ProcessOwner -ProcessId $proc.Id -ExpectedAccount $OcrAccount -RoleName "ocr"

        $listener = Wait-ForListener -Port $OcrWorkerPort
        if (-not $listener) {
            Write-Host "--- last OCR log lines ---"
            Get-Content (Join-Path $Logs "ocr.err.log") -Tail 20 -ErrorAction SilentlyContinue |
                Out-Host
            Fail "ocr_never_listened: read the log above; a non-allowlisted variable is the usual cause"
        }
        Write-Host "OCR_LISTENER=READY 127.0.0.1:$OcrWorkerPort"
        Write-Host "OCR=READY (listener only; no OCR has been exercised)"
    }

    # ----------------------------------------------------------------------- #
    "worker" {
        if (-not $WorkerPython -or -not (Test-Path $WorkerPython)) { Fail "worker_python_missing" }
        if (-not $WorkerAccount) { Fail "worker_account_not_supplied" }
        if (-not $DeploymentId) { Fail "deployment_id_not_supplied" }

        $WorkerScript = Join-Path $OpsRoot "launchers\run_worker.py"
        if (-not (Test-Path $WorkerScript)) {
            Fail "worker_launcher_missing: phase-a does not generate it and this script will not guess at admitted_context arguments"
        }
        $Admission = Join-Path $OpsRoot "admission.json"
        if (-not (Test-Path $Admission)) { Fail "admission_missing: run section B2 first; the worker refuses to start without it" }

        $env:CAI_ROOT                = $RepoRoot
        $env:CAI_WORKER_PORT         = "$EducationalWorkerPort"
        $env:CAI_ADMISSION_PATH      = $Admission
        $env:CAI_DEPLOYMENT_ID       = $DeploymentId
        $env:CARDIOASSIST_DATABASE_URL = $DatabaseUrl

        # The backend dials the worker with THESE two names, and the token must be
        # the same 64 lowercase hex value the launcher puts in CAI_TOKEN_PATH.
        $env:CARDIOASSIST_EDUCATIONAL_WORKER_URL   = "http://127.0.0.1:$EducationalWorkerPort"
        $env:CARDIOASSIST_EDUCATIONAL_WORKER_TOKEN = (Get-Content (Join-Path $OpsRoot "secrets\worker.token") -Raw).Trim()

        $supervisor = Join-Path $RepoRoot "delivery\term1-dashboard\scripts\worker_supervisor.py"
        if (-not (Test-Path $supervisor)) { Fail "supervisor_missing" }

        # The supervisor must run UNDER THE WORKER ACCOUNT; otherwise every worker it
        # starts inherits the owner's identity and the isolation is gone.
        $credential = Get-Credential -UserName $WorkerAccount -Message "worker account for the educational supervisor"
        $proc = Start-Process -FilePath $WorkerPython `
            -ArgumentList @($supervisor, "--worker-python", $WorkerPython,
                            "--worker-script", $WorkerScript, "--max-workers", "50") `
            -WorkingDirectory (Join-Path $RepoRoot "delivery\term1-dashboard") `
            -Credential $credential -PassThru `
            -RedirectStandardOutput (Join-Path $Logs "worker-supervisor.out.log") `
            -RedirectStandardError  (Join-Path $Logs "worker-supervisor.err.log")
        Write-Host "SUPERVISOR_PID=$($proc.Id)"
        Assert-ProcessOwner -ProcessId $proc.Id -ExpectedAccount $WorkerAccount -RoleName "supervisor"

        $listener = Wait-ForListener -Port $EducationalWorkerPort
        if (-not $listener) {
            Get-Content (Join-Path $Logs "worker-supervisor.err.log") -Tail 25 -ErrorAction SilentlyContinue |
                Out-Host
            Fail "worker_never_listened"
        }
        Write-Host "WORKER_LISTENER=READY 127.0.0.1:$EducationalWorkerPort"
        Write-Host "WORKER_STAGE=listener_ready"
        Write-Host "WORKER_NOTE=LISTENED is not proof of execution; execution admitted/completed and a durable result are recorded separately."

        # The supervisor prints each child pid. Verify the CHILD's owner too: the
        # supervisor's identity and the worker's are not the same claim.
        Start-Sleep -Seconds 2
        $children = Get-CimInstance Win32_Process |
            Where-Object { $_.CommandLine -like "*run_worker.py*" }
        foreach ($child in $children) {
            $childOwner = $child | Invoke-CimMethod -MethodName GetOwner
            Write-Host "WORKER_CHILD_PID=$($child.ProcessId) OWNER=$($childOwner.Domain)\$($childOwner.User)"
        }
        Write-Host "WORKER=READY"
    }

    # ----------------------------------------------------------------------- #
    "dashboard" {
        if (-not $DashboardPython -or -not (Test-Path $DashboardPython)) { Fail "dashboard_python_missing" }
        $app = Join-Path $RepoRoot "delivery\term1-dashboard\app.py"
        if (-not (Test-Path $app)) { Fail "dashboard_app_missing" }

        $env:CARDIOASSIST_API_BASE_URL = "http://127.0.0.1:$BackendPort"
        Start-Process -FilePath $DashboardPython `
            -ArgumentList @("-m", "streamlit", "run", $app,
                            "--server.port", "$DashboardPort",
                            "--server.address", "127.0.0.1",
                            "--browser.gatherUsageStats", "false") `
            -WorkingDirectory (Join-Path $RepoRoot "delivery\term1-dashboard") `
            -RedirectStandardOutput (Join-Path $Logs "dashboard.out.log") `
            -RedirectStandardError  (Join-Path $Logs "dashboard.err.log") | Out-Null
        $listener = Wait-ForListener -Port ([int]$DashboardPort)
        if (-not $listener) { Fail "dashboard_never_listened" }
        Write-Host "DASHBOARD_LISTENER=READY 127.0.0.1:$DashboardPort"
        Write-Host "DASHBOARD_NOTE=not proof that a screen renders; that is an owner visual acceptance item."
    }

    # ----------------------------------------------------------------------- #
    "inspect" {
        Write-Host "--- listening ports of interest ---"
        Get-ListeningPorts -Ports @($BackendPort, $OcrWorkerPort, $EducationalWorkerPort, [int]$DashboardPort) | Out-Host
        Write-Host "--- process owners ---"
        Get-CimInstance Win32_Process |
            Where-Object { $_.CommandLine -like "*run_backend.py*" -or
                           $_.CommandLine -like "*term1_c2_documents*" -or
                           $_.CommandLine -like "*worker_supervisor.py*" -or
                           $_.CommandLine -like "*run_worker.py*" -or
                           $_.CommandLine -like "*streamlit*" } |
            ForEach-Object {
                $o = $_ | Invoke-CimMethod -MethodName GetOwner
                [pscustomobject]@{
                    ProcessId = $_.ProcessId
                    Owner     = "$($o.Domain)/$($o.User)"
                    Shape     = ($_.CommandLine -replace '\s+', ' ').Substring(0, [Math]::Min(90, $_.CommandLine.Length))
                }
            } | Format-Table -AutoSize | Out-Host
    }

    # ----------------------------------------------------------------------- #
    "stop" {
        # Deterministic shutdown, children before the thing that supervises them,
        # and no claim of success until the ports are actually free.
        Write-Host "--- stopping in order: worker supervisor, workers, dashboard, OCR, backend ---"
        foreach ($pattern in @("worker_supervisor.py", "run_worker.py", "streamlit", "term1_c2_documents", "run_backend.py")) {
            Get-CimInstance Win32_Process |
                Where-Object { $_.CommandLine -like "*$pattern*" } |
                ForEach-Object {
                    Write-Host "stopping pid $($_.ProcessId) ($pattern)"
                    Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
                }
        }
        Start-Sleep -Seconds 2
        $left = Get-ListeningPorts -Ports @($BackendPort, $OcrWorkerPort, $EducationalWorkerPort, [int]$DashboardPort)
        if ($left) {
            $left | Out-Host
            Fail "ports_still_listening: cleanup did not complete"
        }
        $orphans = Get-CimInstance Win32_Process |
            Where-Object { $_.CommandLine -like "*run_worker.py*" }
        if ($orphans) { Fail "WORKER_CLEANUP=INCOMPLETE" }
        Write-Host "WORKER_CLEANUP=COMPLETE"
        Write-Host "CLEANUP=DONE"
    }
}

exit 0
