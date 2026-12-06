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

    # The artifact root, needed by the owner-path worker (CAI_BUNDLE_DIR).
    [string]$BundleRoot = "",

    # Role accounts. Supplied by the owner; never invented, never defaulted to the
    # owner's own account (that would silently remove the isolation).
    [string]$BackendAccount = "",
    [string]$OcrAccount = "",
    [string]$DashboardAccount = "",
    [string]$WorkerAccount = "",

    # R4: launch the RESTRICTED worker (no HMAC key), and the two public pins it needs.
    # Both pins come from the owner's own records: reading them out of the trust anchor
    # would verify a file against its own claim.
    [switch]$RestrictedWorker,
    [string]$DeploymentKeyId = "",
    [string]$ProducerKeyId = "",

    # R4-R1 F06: the dashboard account is optional, and accepting the owner's own
    # identity for this read-only client is an explicit, recorded decision rather than a
    # silent fallback.
    [switch]$AllowOwnerDashboard,

    # Required by the readiness check: the revision this launch believes it is running.
    [string]$ApprovedCommit = "",
    [string]$ApprovedTree = ""
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

# Async stream drains, keyed by role: a long-lived supervisor must never block on a full
# pipe, and the phase must never block waiting for the supervisor to exit.
$script:StdoutTasks = @{}
$script:StderrTasks = @{}

# R2C-4: the owner identity was USED by Write-RoleEnvironmentFile and never DEFINED.
# Under StrictMode -Version Latest that is a hard error on the first environment file, and
# without StrictMode it is an empty string silently producing an ACE for "nobody". Defined
# here, at script scope, so the helper sees it.
$OwnerSid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value

# The credential helpers are a dot-sourced LIBRARY, not a phase. Without this line
# Start-RoleProcess would call Read-RoleCredential and Write-CredentialToProcessStdin and
# fail at the first launch -- which is precisely the class of defect this checkpoint is
# about: a function that exists, is reviewed, and is never loaded.
$credentialLibrary = Join-Path $PSScriptRoot "role-credentials.ps1"
if (-not (Test-Path -LiteralPath $credentialLibrary)) {
    Write-Host "FAIL=credential_library_missing: role-credentials.ps1 is not in the package"
    exit 2
}
. $credentialLibrary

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

function Invoke-ScopedGit {
    <#
        R2C item 4: revision verification under the restricted role.

        Phase C verifies the checkout it is about to execute, and on Windows that check
        runs into two Git behaviours that have nothing to do with the revision:

          ownership   Git refuses a repository owned by another account. The protected
                      source is created by the owner and read by a restricted role, so
                      the refusal is guaranteed unless the path is trusted. It is trusted
                      per invocation, for THIS path only. A global ``safe.directory=*``
                      would delete the protection for every repository on the machine.

          locking     ``status`` may refresh the index. This checkout is deliberately not
                      writable by the role, so ``GIT_OPTIONAL_LOCKS=0`` stops Git asking
                      for a lock it does not need.

        The environment is set for the child only and restored afterwards, so the scoped
        settings cannot leak into anything else the script launches.
    #>
    param(
        [Parameter(Mandatory = $true)][string] $Repository,
        [Parameter(Mandatory = $true)][string[]] $Arguments
    )

    $previousLocks = $env:GIT_OPTIONAL_LOCKS
    $previousPrompt = $env:GIT_TERMINAL_PROMPT
    $env:GIT_OPTIONAL_LOCKS = "0"
    $env:GIT_TERMINAL_PROMPT = "0"
    try {
        $output = & git -c ("safe.directory=" + $Repository) -C $Repository @Arguments 2>&1
        $code = $LASTEXITCODE
    } finally {
        $env:GIT_OPTIONAL_LOCKS = $previousLocks
        $env:GIT_TERMINAL_PROMPT = $previousPrompt
    }
    if ($code -ne 0) {
        Fail ("git_failed_under_restricted_role: {0} exited {1}: {2}" -f ($Arguments -join " "), $code, ($output -join "; "))
    }
    return (($output | ForEach-Object { "$_" }) -join "`n")
}

function Assert-ExecutionReadiness {
    <#
        R4-R1 F02: B and C may not bypass the mandatory prerequisites.

        Phase A issues a PREPARATION verdict -- "the machine can perform the remaining
        phases" -- and must not require the authorization artifacts, because they do not
        exist yet; requiring them was the cycle. Phase B issues EXECUTION_READINESS --
        "every gate an execution needs exists" -- and only after the owner has made each
        authorization decision.

        Phase C requires the SECOND. Accepting the preparation verdict here would let a
        launch happen with no key, no anchor, no attestation and no staged tree, and the
        role would fail later in a way that looks like a runtime error.
    #>
    # R4-R2 F04: the record's location is derived from the SAME contract Phase B writes
    # with, rather than spelled out again here.
    $readinessPath = $script:Layout.readiness_record
    if (-not (Test-Path -LiteralPath $readinessPath)) {
        Fail "execution_readiness_missing: run phase-b-authorize.ps1 -Decision readiness after the six R4 steps"
    }
    $readiness = Get-Content -LiteralPath $readinessPath -Raw | ConvertFrom-Json
    if ($readiness.record_kind -ne "execution_readiness") {
        Fail "readiness_record_is_not_a_readiness_record"
    }
    if (-not $readiness.asserts_authorization) {
        Fail "readiness_record_asserts_no_authorization"
    }
    if ($readiness.deployment_id -ne $DeploymentId) {
        Fail "readiness_record_is_for_another_deployment"
    }
    if ($readiness.reviewed_commit_sha -ne $ApprovedCommit -or
        $readiness.reviewed_tree_sha -ne $ApprovedTree) {
        Fail "readiness_record_is_for_another_revision"
    }

    # R4-R2 F04: the record must NAME every path a launch consumes, and every named path
    # must exist. A record that omits the staged root cannot be repaired downstream without
    # re-deriving a path -- which is the defect. ``deployment_contract`` declares the key
    # set, so a key Phase C needs and a key Phase B writes cannot drift apart.
    & $BackendPython -I $script:ContractPath --readiness $readinessPath `
        --ops-root $OpsRoot --repo-root $RepoRoot | Out-Host
    if ($LASTEXITCODE -ne 0) {
        Fail "readiness_record_incomplete: it does not name everything a launch consumes"
    }
    foreach ($name in @("anchor_path", "attestation_path", "staged_root", "staging_root",
                        "protected_source", "backend_python", "ocr_python", "worker_python",
                        "operational_database", "launcher_root")) {
        if (-not (Test-Path -LiteralPath $readiness.$name)) {
            Fail ("readiness_record_names_a_missing_object: {0}={1}" -f $name, $readiness.$name)
        }
    }

    # ----------------------------------------------------------------------- #
    # R2B item 3: LAUNCH THE RECORDED RESOURCES
    # ----------------------------------------------------------------------- #
    # Phase C used to launch whatever -RepoRoot and -DatabaseUrl named, so a launch could
    # execute a different checkout and write a different database from the ones Phase A
    # provisioned and Phase B authorized, and nothing in the evidence would show it.
    #
    # Every consumed value is now taken from the readiness record. The parameters remain
    # required, but they are CHECKED AGAINST the record rather than trusted.
    $script:ProtectedSource = $readiness.protected_source
    $script:OperationalDatabase = $readiness.operational_database

    if (-not (Test-Path -LiteralPath (Join-Path $script:ProtectedSource ".git"))) {
        Fail "protected_source_is_not_a_checkout: $($script:ProtectedSource) has no .git"
    }
    $liveHead = (Invoke-ScopedGit -Repository $script:ProtectedSource -Arguments @("rev-parse", "HEAD")).Trim()
    $liveTree = (Invoke-ScopedGit -Repository $script:ProtectedSource -Arguments @("rev-parse", "HEAD^{tree}")).Trim()
    if ($liveHead -ne $readiness.protected_source_head -or $liveTree -ne $readiness.protected_source_tree) {
        Fail ("protected_source_drifted: {0}/{1} is not the recorded {2}/{3}" -f $liveHead, $liveTree, $readiness.protected_source_head, $readiness.protected_source_tree)
    }
    if ((Invoke-ScopedGit -Repository $script:ProtectedSource -Arguments @("status", "--porcelain")).Trim()) {
        Fail "protected_source_dirty"
    }

    $namedDb = ($DatabaseUrl -replace "^sqlite:///", "")
    if ($namedDb -and (Test-Path -LiteralPath $namedDb)) {
        if ((Resolve-Path -LiteralPath $namedDb).Path -ne (Resolve-Path -LiteralPath $script:OperationalDatabase).Path) {
            Fail ("launch_database_is_not_the_operational_copy: -DatabaseUrl names {0}, the record names {1}" -f $namedDb, $script:OperationalDatabase)
        }
    }
    if ($readiness.preserved_source_database -and
        (Test-Path -LiteralPath $readiness.preserved_source_database)) {
        if ((Resolve-Path -LiteralPath (Resolve-Path -LiteralPath $script:OperationalDatabase).Path).Path -eq
            (Resolve-Path -LiteralPath $readiness.preserved_source_database).Path) {
            Fail "operational_database_is_the_preserved_source"
        }
    }

    # R2C-2: the Git the restricted roles will run. Phase A resolved it as the owner and
    # recorded it, because the roles' sanitized PATH cannot see Git -- Git for Windows is
    # not in system32. Consumed from the record, never re-derived: a re-derivation here
    # would run under an account that may not be able to see it.
    $script:GitExecutable = $readiness.git_executable
    $script:GitDirectory = $readiness.git_directory
    if (-not $script:GitExecutable -or -not (Test-Path -LiteralPath $script:GitExecutable)) {
        Fail ("readiness_record_names_no_usable_git: the record names '{0}'" -f $script:GitExecutable)
    }
    if (-not $script:GitDirectory -or -not (Test-Path -LiteralPath $script:GitDirectory)) {
        Fail ("git_directory_unusable: the record names '{0}'" -f $script:GitDirectory)
    }
    # The role PATH stays SANITIZED. The single Git directory is appended, and nothing
    # else from this shell's PATH is inherited -- a worker that can run an arbitrary
    # toolbox is a worker whose isolation is a comment. `system32` is kept first so the
    # Windows binaries resolve before anything else.
    $script:RolePath = "$env:SystemRoot\system32;$env:SystemRoot;$script:GitDirectory"
    Write-Host "LAUNCH_GIT_EXECUTABLE=$script:GitExecutable"
    Write-Host "LAUNCH_GIT_DIRECTORY=$script:GitDirectory"
    Write-Host "LAUNCH_ROLE_PATH=$script:RolePath"

    # Every role is launched through ITS OWN protected interpreter, and the historical
    # ones are not consulted at all.
    # R2C item 3: these MUST be script scope. PowerShell creates a FUNCTION-LOCAL
    # variable on assignment, so `$RepoRoot = ...` inside this function changed a local and
    # left the script-level `param()` binding -- the historical path the owner passed on the
    # command line -- in place for every launch below. The function then reported the
    # protected values while the launches used the historical ones, which is the worst
    # arrangement: the evidence looked right.
    $script:RepoRoot      = $script:ProtectedSource
    $script:BackendPython = $readiness.backend_python
    $script:OcrPython     = $readiness.ocr_python
    $script:WorkerPython  = $readiness.worker_python
    $script:DatabaseUrl   = "sqlite:///" + ($script:OperationalDatabase -replace '\\', '/')

    # Role temp directories come from the record too. They used to be invented here as
    # `run\<role>-temp`, which is a path Phase A never created, never permissioned and
    # never verified -- so a role either could not write to it or wrote somewhere the
    # layout did not describe.
    $script:RoleTempDirs = $readiness.role_temp_dirs
    if (-not $script:RoleTempDirs) {
        Fail "readiness_record_has_no_role_temp_dirs: Phase A must record them; they are not re-derived here"
    }
    foreach ($roleName in @("backend", "ocr", "worker")) {
        $tempPath = $script:RoleTempDirs.$roleName
        if (-not $tempPath) { Fail ("role_temp_dir_not_recorded: {0}" -f $roleName) }
        if (-not (Test-Path -LiteralPath $tempPath)) {
            Fail ("role_temp_dir_missing: {0}={1}" -f $roleName, $tempPath)
        }
    }

    Write-Host "LAUNCH_SOURCE=$script:RepoRoot"
    Write-Host "LAUNCH_SOURCE_REVISION=$liveHead"
    Write-Host "LAUNCH_DATABASE=$script:OperationalDatabase"
    Write-Host "LAUNCH_BACKEND_PYTHON=$script:BackendPython"
    Write-Host "LAUNCH_OCR_PYTHON=$script:OcrPython"
    Write-Host "LAUNCH_WORKER_PYTHON=$script:WorkerPython"
    Write-Host "LAUNCH_TEMP_BACKEND=$($script:RoleTempDirs.backend)"
    Write-Host "LAUNCH_TEMP_OCR=$($script:RoleTempDirs.ocr)"
    Write-Host "LAUNCH_TEMP_WORKER=$($script:RoleTempDirs.worker)"
    foreach ($name in @("bundle_name", "custodian_sid", "worker_account", "deployment_key_id", "producer_key_id")) {
        if ([string]::IsNullOrWhiteSpace([string]$readiness.$name)) {
            Fail "readiness_record_has_an_empty_field: $name"
        }
    }
    $script:Readiness = $readiness
    Write-Host "EXECUTION_READINESS=PASS ($readinessPath)"
    Write-Host "READINESS_STAGED_ROOT=$($readiness.staged_root)"
    Write-Host "READINESS_BUNDLE_NAME=$($readiness.bundle_name)"
}

function Assert-RevisionStillApproved {
    <#
        Starting a process against a checkout that has drifted from the approved
        revision is exactly how an unreviewed change gets executed. Check it here.
    #>
    $report = Get-Content (Join-Path $OpsRoot "phase-a-preparation-verdict.json") -Raw | ConvertFrom-Json
    $head = (Invoke-ScopedGit -Repository $RepoRoot -Arguments @("rev-parse", "HEAD")).Trim()
    $tree = (Invoke-ScopedGit -Repository $RepoRoot -Arguments @("rev-parse", "HEAD^{tree}")).Trim()
    $dirty = (Invoke-ScopedGit -Repository $RepoRoot -Arguments @("status", "--porcelain")).Trim()
    if ($head -ne $report.head) { Fail "commit_drifted_since_phase_a" }
    if ($tree -ne $report.tree) { Fail "tree_drifted_since_phase_a" }
    if ($dirty) { Fail "working_tree_dirty" }
    Write-Host "REVIEWED_COMMIT=$head"
    Write-Host "REVIEWED_TREE=$tree"
}

function Resolve-AccountSid {
    <#
        R4-R1 F01: identity is a SID, never a name.

        The previous check compared the child's account to the expected account with
        ``-notlike "*$expectedLeaf"``. That is not an identity test: ``cai-worker-2``,
        ``not-cai-worker`` and any account whose name merely ENDS the same way all match.
        A SID is the identity the kernel uses, so the expected SID is resolved once here
        and compared for equality by the launcher.
    #>
    param([string]$Account, [string]$RoleName)
    if ([string]::IsNullOrWhiteSpace($Account)) { Fail "${RoleName}_account_not_supplied" }
    try {
        $sid = (New-Object System.Security.Principal.NTAccount($Account)).Translate(
            [System.Security.Principal.SecurityIdentifier]).Value
    } catch {
        Fail "${RoleName}_account_not_found: $Account"
    }
    if ($sid -notmatch '^S-1-[0-9-]+$') { Fail "${RoleName}_account_sid_unreadable" }
    Write-Host ("{0,-34} {1} ({2})" -f ("ACCOUNT_" + $RoleName.ToUpper()), $Account, $sid)
    return $sid
}

function Write-RoleEnvironmentFile {
    <#
        R4-R1 F01: the role's environment is a FILE, and it is complete.

        The launcher passes this mapping to CreateProcessWithLogonW with
        CREATE_UNICODE_ENVIRONMENT, so anything absent from it is absent from the child --
        "no dependency on stale parent-session variables" becomes a property of the launch
        rather than a hope about the calling shell. Secrets are IN this file (which is
        protected) and never on a command line, where every process could read them.
    #>
    param([string]$RoleName, [hashtable]$Variables)
    $path = Join-Path $OpsRoot "secrets\$RoleName-env.json"
    $Variables | ConvertTo-Json -Depth 3 | Set-Content -Path $path -Encoding utf8
    # R2C-4: a numeric SID needs an explicit '*' or icacls performs a NAME lookup for the
    # literal text "S-1-5-18" and fails. Account names must not carry it, and the colon is
    # what separates the principal from the permission.
    $OwnerPrincipal  = "*" + $OwnerSid
    $SystemPrincipal = "*S-1-5-18"
    $AdminsPrincipal = "*S-1-5-32-544"
    & icacls $path /inheritance:r /grant:r `
        "${OwnerPrincipal}:F" "${SystemPrincipal}:F" "${AdminsPrincipal}:F" | Out-Null
    if ($LASTEXITCODE -ne 0) { Fail "${RoleName}_env_file_acl_failed" }

    # R2C-5 F04. Phase C runs at STANDARD privilege and does NOT take ownership.
    #
    # /setowner needs SeRestorePrivilege to hand an object to anyone else, so requiring it
    # here would turn a missing elevation into a launch failure -- for a file this very
    # process just created, and therefore already owns. The narrative said Phase C
    # validates ownership without escalating; the code now does exactly that.
    #
    # What matters is not that the owner is SET but that it is CHECKED. A file created
    # under this token must be owned by this SID. If it is not -- an environment file left
    # by an earlier elevated attempt, say -- this refuses rather than writing role secrets
    # into an object someone else controls.
    #
    # GetOwner([SecurityIdentifier]).Value, not .Owner: the Owner property may hand back a
    # RESOLVED ACCOUNT NAME, and a name compared against a SID is false everywhere.
    $EnvFileOwner = ""
    try {
        $EnvFileOwner = (Get-Acl -LiteralPath $path).GetOwner(
            [System.Security.Principal.SecurityIdentifier]
        ).Value
    }
    catch {
        Fail "${RoleName}_env_file_owner_failed"
    }
    if ($EnvFileOwner -ne $OwnerSid) {
        Fail "${RoleName}_env_file_owner_not_custodian"
    }
    Write-Host ("{0,-34} {1}" -f ("ENV_FILE_" + $RoleName.ToUpper()), $path)
    return $path
}

function Start-RoleProcess {
    <#
        R4-R1 F01: the ACTUAL role-specific launch.

        A role started with plain Start-Process inherits the launching account, so it IS
        the owner and a later assertion can only discover that. This runs the reviewed
        launcher file, which calls CreateProcessWithLogonW with CREATE_SUSPENDED, verifies
        the CHILD TOKEN'S SID while the child is still suspended, assigns a
        KILL_ON_JOB_CLOSE Job Object, and only then resumes the thread.

        The launcher is also the supervisor: it holds the job handle for the role's whole
        life, so the role cannot outlive the launch that verified it, and stopping it
        stops the tree.
    #>
    param(
        [string]$RoleName,
        [string]$Account,
        [string]$AccountSid,
        [string]$Python,
        [string]$Executable,
        [string]$WorkingDirectory,
        [string[]]$Arguments,
        [hashtable]$Variables
    )
    $envPath = Write-RoleEnvironmentFile -RoleName $RoleName -Variables $Variables
    $launcherFile = Join-Path $PSScriptRoot "launch_role.py"
    if (-not (Test-Path -LiteralPath $launcherFile)) { Fail "launch_role_missing" }

    $stopFile = Join-Path $OpsRoot "run\$RoleName.stop"
    $launchArgs = @(
        $launcherFile,
        "--role", $RoleName,
        "--account", $Account,
        "--expected-sid", $AccountSid,
        "--executable", $Executable,
        "--working-directory", $WorkingDirectory,
        "--env-json", $envPath,
        "--stop-file", $stopFile,
        "--fact-log", (Join-Path $Logs "$RoleName.launch.log")
    )
    foreach ($argument in $Arguments) { $launchArgs += @("--argument", $argument) }

    $outLog = Join-Path $Logs "$RoleName.supervisor.out.log"
    $errLog = Join-Path $Logs "$RoleName.supervisor.err.log"

    # R4-R2 F05: the credential goes through STDIN, and the prompt is the OWNER'S OWN.
    #
    # The previous version used Start-Process -WindowStyle Hidden with redirected output
    # and expected a getpass prompt inside that hidden process to be answerable. It was
    # not: a hidden process with redirected output has no console to prompt on. Asking here
    # -- in the console the owner is already looking at -- and writing one line to the
    # launcher's stdin is a transport that actually works, and it never puts the password
    # on a command line, in an environment block, in a file, or in a report.
    $credential = Read-RoleCredential -Account $Account
    try {
        $plain = $null
        if ($credential -is [System.Security.SecureString]) {
            $plain = ConvertTo-OneLineCredential -Secure $credential
        } else {
            # Non-interactive test path: the value was supplied, not typed.
            $plain = [string]$credential
        }

        # ProcessStartInfo directly rather than Start-Process: Start-Process cannot
        # redirect stdin, and stdin is the transport.
        $startInfo = New-Object System.Diagnostics.ProcessStartInfo
        $startInfo.FileName = $Python
        foreach ($launchArg in $launchArgs) { $startInfo.ArgumentList.Add([string]$launchArg) }
        $startInfo.WorkingDirectory = $RepoRoot
        $startInfo.UseShellExecute = $false
        $startInfo.CreateNoWindow = $true
        $startInfo.RedirectStandardInput = $true
        $startInfo.RedirectStandardOutput = $true
        $startInfo.RedirectStandardError = $true
        $supervisor = New-Object System.Diagnostics.Process
        $supervisor.StartInfo = $startInfo
        if (-not $supervisor.Start()) { Fail "${RoleName}_supervisor_did_not_start" }

        # Drain both streams ASYNCHRONOUSLY. A long-lived supervisor fills a pipe buffer
        # and then blocks forever on its next write; a synchronous ReadToEnd would also
        # block this phase for the supervisor's whole life.
        $script:StdoutTasks[$RoleName] = $supervisor.StandardOutput.ReadToEndAsync()
        $script:StderrTasks[$RoleName] = $supervisor.StandardError.ReadToEndAsync()

        try {
            Write-CredentialToProcessStdin -Process $supervisor -Credential $plain
        } finally {
            # Drop the last managed reference to the password immediately.
            $plain = $null
        }
        # The helper closed stdin, so the launcher sees EOF after exactly one line.
    } finally {
        $credential = $null
    }

    Write-Host ("{0,-34} {1}" -f ("SUPERVISOR_PID_" + $RoleName.ToUpper()), $supervisor.Id)

    # Read the launcher's own identity facts. Each is a separate fact, so a launch that
    # got the identity wrong is distinguishable from one that never started.
    # The launcher writes its facts to BOTH stdout and the role's own launcher file, so
    # this reads the file. That is why the file exists: a redirected stdout is a stream
    # whose timing depends on buffering, and readiness must not depend on how a pipe
    # flushes.
    $factFile = Join-Path $Logs "$RoleName.launch.log"
    $facts = @{}
    $deadline = (Get-Date).AddSeconds(90)
    while ((Get-Date) -lt $deadline) {
        if (Test-Path -LiteralPath $factFile) {
            foreach ($line in (Get-Content -LiteralPath $factFile -ErrorAction SilentlyContinue)) {
                if ($line -match '^([A-Z_]+)=(.*)$') { $facts[$Matches[1]] = $Matches[2] }
            }
        }
        if ($facts.ContainsKey("ROLE_LAUNCH") -or $facts.ContainsKey("REFUSED")) { break }
        if ($supervisor.HasExited) { break }
        Start-Sleep -Milliseconds 250
    }
    if ($facts.ContainsKey("REFUSED")) { Fail "${RoleName}_launch_refused: $($facts['REFUSED'])" }
    if (-not $facts.ContainsKey("ROLE_LAUNCH")) {
        Get-Content -LiteralPath $errLog -Tail 25 -ErrorAction SilentlyContinue | Out-Host
        Fail "${RoleName}_launch_never_reporting: read the supervisor log above"
    }
    if ($facts["ROLE_IDENTITY_VERIFIED_BY_SID"] -ne "True") {
        Stop-RoleProcess -RoleName $RoleName
        Fail "${RoleName}_identity_not_verified: the launch did not prove its identity"
    }
    if ($facts["ROLE_ACCOUNT_SID"] -ne $AccountSid) {
        Stop-RoleProcess -RoleName $RoleName
        Fail "${RoleName}_identity_is_not_the_expected_sid"
    }
    Write-Host ("{0,-34} {1}" -f ("ROLE_PID_" + $RoleName.ToUpper()), $facts["ROLE_PID"])
    Write-Host ("{0,-34} {1}" -f ("ROLE_SID_" + $RoleName.ToUpper()), $facts["ROLE_ACCOUNT_SID"])
    return [pscustomobject]@{
        Role       = $RoleName
        Pid        = [int]$facts["ROLE_PID"]
        Sid        = $facts["ROLE_ACCOUNT_SID"]
        Supervisor = $supervisor.Id
        StopFile   = $stopFile
    }
}

function Stop-RoleProcess {
    <#
        Stop by ASKING the supervisor to stop, then verifying, then -- only if that fails
        -- by terminating the supervisor. A "kill every process whose command line matches
        this string" step is a guess: it matches a process from a previous session, and it
        matches any process with the same words in an unrelated argument.
    #>
    param([string]$RoleName)
    $stopFile = Join-Path $OpsRoot "run\$RoleName.stop"
    New-Item -ItemType File -Path $stopFile -Force | Out-Null
    $deadline = (Get-Date).AddSeconds(20)
    $outLog = Join-Path $Logs "$RoleName.supervisor.out.log"
    while ((Get-Date) -lt $deadline) {
        if (Test-Path -LiteralPath $outLog) {
            $content = Get-Content -LiteralPath $outLog -Raw -ErrorAction SilentlyContinue
            if ($content -match 'ROLE_CLEANUP_COMPLETE=True') { return $true }
        }
        Start-Sleep -Milliseconds 250
    }
    return $false
}

function Wait-ForOwnedListener {
    <#
        R4-R1 F01: readiness is bound to the LAUNCHED process.

        A port that is already open belongs to somebody, and it is usually a leftover from
        a previous session. The previous version returned the first listener on the port
        and reported READY, which is how a dead role gets a green light. Here the owning
        PID must be the child this launcher verified.
    #>
    param([int]$Port, [int]$ExpectedPid, [string]$RoleName, [int]$TimeoutSeconds = 120)
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        $conn = Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue |
            Where-Object { $_.LocalPort -eq $Port -and $_.LocalAddress -in @("127.0.0.1", "0.0.0.0", "::1") } |
            Select-Object -First 1
        if ($conn) {
            if ($conn.OwningProcess -ne $ExpectedPid) {
                Write-Host ("LISTENER_OWNER_MISMATCH port={0} expected_pid={1} listener_pid={2}" -f `
                    $Port, $ExpectedPid, $conn.OwningProcess)
                Fail "${RoleName}_listener_belongs_to_another_process: a port that is already open is not this role"
            }
            Write-Host ("{0,-34} {1}" -f ("LISTENER_" + $RoleName.ToUpper()), "READY 127.0.0.1:$Port (pid $ExpectedPid)")
            return
        }
        Start-Sleep -Milliseconds 500
    }
    Stop-RoleProcess -RoleName $RoleName | Out-Null
    Fail "${RoleName}_never_listened: the launched process never opened the port; cleanup requested"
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

# R4-R2 F04: the layout comes from the shared contract, so every path this script checks
# or exports is the same path Phase A provisioned and Phase B verified. It is resolved
# BEFORE the readiness gate, because the gate needs the record's own location.
$script:ContractPath = Join-Path $PSScriptRoot "deployment_contract.py"
if (-not (Test-Path -LiteralPath $script:ContractPath)) {
    Fail "deployment_contract_missing: deployment_contract.py is not in the package"
}
$layoutJson = & $BackendPython -I $script:ContractPath --print-layout --ops-root $OpsRoot --repo-root $RepoRoot
if ($LASTEXITCODE -ne 0 -or -not $layoutJson) {
    Fail "layout_contract_failed: deployment_contract.py did not return a layout"
}
$script:Layout = ($layoutJson -join "`n") | ConvertFrom-Json

Assert-RevisionStillApproved
Assert-ExecutionReadiness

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
        # R2C-4 custody transport: the WHOLE descriptor goes over stdin. Sending only the
        # ACE collection -- and sending it on the command line -- was the composition the
        # owner's Phase A exposed; this call site had the same shape.
        $descriptor = & $BackendPython -I (Join-Path $PSScriptRoot "describe_acl.py") $BackendConfigPath
        if ($LASTEXITCODE -ne 0) { Fail ("backend_config_acl_unreadable: " + (($descriptor | Out-String).Trim())) }
        # The descriptor is ASCII by construction, so no encoding need be forced.
        $backendConfigClass = (($descriptor | Out-String).Trim() | & $BackendPython -I (Join-Path $PSScriptRoot "classify_acl.py") 2>&1 | Out-String).Trim()
        $classifyExit = $LASTEXITCODE
        if ($classifyExit -ne 0) { Fail ("backend_config_acl_unclassified: " + $backendConfigClass) }
        Write-Host "BACKEND_CONFIG_ACL=$backendConfigClass"
        if ($backendConfigClass -ne "PROTECTED") {
            Fail "backend_config_not_private: the file carrying IPC secrets is readable beyond its owner"
        }

        # R4-F02(D): the backend must receive the EDUCATIONAL WORKER url and token
        # BEFORE it starts. They are read at application construction, so a backend
        # launched without them comes up in a state where the C2 handover cannot work --
        # and the failure would surface much later as a dispatch error rather than as a
        # launch error. Both are supplied here, and the token is read from a file.
        $WorkerTokenPath = Join-Path $OpsRoot "secrets\worker.token"
        if (-not (Test-Path -LiteralPath $WorkerTokenPath)) {
            Fail "worker_token_missing: the backend needs the educational worker token before it can start"
        }
        # R4-R1 F01: the environment is DECLARED COMPLETELY HERE and handed to the
        # launcher as a protected file. Nothing is inherited from this shell, so a stale
        # CARDIOASSIST_* variable from an earlier session cannot reach the backend. The
        # two tokens are read from their files into this mapping and never appear on a
        # command line.
        $backendVariables = @{
            SystemRoot                         = $env:SystemRoot
            SystemDrive                        = $env:SystemDrive
            PATH                               = $script:RolePath
            CAI_GIT_EXECUTABLE                 = $script:GitExecutable
            TEMP                               = $script:RoleTempDirs.backend
            TMP                                = $script:RoleTempDirs.backend
            PYTHONPATH                         = $RepoRoot
            PYTHONDONTWRITEBYTECODE            = "1"
            CAI_ROOT                           = $RepoRoot
            CAI_PORT                           = "$BackendPort"
            CARDIOASSIST_DATABASE_URL          = $DatabaseUrl
            CARDIOASSIST_PRIVATE_DOC_DIR       = $backendConfig.CARDIOASSIST_PRIVATE_DOC_DIR
            CARDIOASSIST_OCR_WORKER_URL        = "http://127.0.0.1:$OcrWorkerPort"
            CARDIOASSIST_OCR_IPC_TOKEN         = (Get-Content (Join-Path $OpsRoot "secrets\ocr-ipc.token") -Raw).Trim()
            CARDIOASSIST_EDUCATIONAL_WORKER_URL   = "http://127.0.0.1:$EducationalWorkerPort"
            CARDIOASSIST_EDUCATIONAL_WORKER_TOKEN = (Get-Content $WorkerTokenPath -Raw).Trim()
        }
        New-Item -ItemType Directory -Path $backendVariables.TEMP -Force | Out-Null
        Write-Host ("BACKEND_ENV_NAMES=" + (($backendVariables.Keys | Sort-Object) -join ","))

        $backendSid = Resolve-AccountSid -Account $BackendAccount -RoleName "backend"
        $backendRole = Start-RoleProcess -RoleName "backend" -Account $BackendAccount `
            -AccountSid $backendSid -Python $BackendPython -Executable $BackendPython `
            -WorkingDirectory $RepoRoot -Arguments @($Launcher) -Variables $backendVariables

        Wait-ForOwnedListener -Port $BackendPort -ExpectedPid $backendRole.Pid -RoleName "backend"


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
        # R2C-4 custody transport: same stdin composition as Phase A and the backend config.
        $descriptor = & $BackendPython -I (Join-Path $PSScriptRoot "describe_acl.py") $ConfigPath
        if ($LASTEXITCODE -ne 0) { Fail ("ocr_config_acl_unreadable: " + (($descriptor | Out-String).Trim())) }
        # The descriptor is ASCII by construction, so no encoding need be forced.
        $configClass = (($descriptor | Out-String).Trim() | & $BackendPython -I (Join-Path $PSScriptRoot "classify_acl.py") 2>&1 | Out-String).Trim()
        $classifyExit = $LASTEXITCODE
        if ($classifyExit -ne 0) { Fail ("ocr_config_acl_unclassified: " + $configClass) }
        Write-Host "OCR_CONFIG_ACL=$configClass"
        if ($configClass -ne "PROTECTED") {
            Fail "ocr_config_not_private: the file carrying the IPC token is readable beyond its owner"
        }

        # R4-R1 F01: declared completely, nothing inherited. The daemon refuses any
        # non-allowlisted variable, so this mapping is also the allowlist in practice --
        # which is exactly why it must be written out rather than assembled from the
        # owner's shell.
        $ocrVariables = @{
            SystemRoot             = $env:SystemRoot
            SystemDrive            = $env:SystemDrive
            # R2C-2: same sanitized PATH plus the one recorded Git directory. The OCR role
            # reads its running revision too, so it hits the same not-found without it.
            PATH                   = $script:RolePath
            CAI_GIT_EXECUTABLE     = $script:GitExecutable
            TEMP                   = $script:RoleTempDirs.ocr
            TMP                    = $script:RoleTempDirs.ocr
            PYTHONPATH             = $RepoRoot
            PYTHONDONTWRITEBYTECODE = "1"
            CAI_ROOT               = $RepoRoot
            CAI_OCR_CONFIG         = $ConfigPath
            CAI_OCR_PORT           = "$OcrWorkerPort"
        }
        New-Item -ItemType Directory -Path $ocrVariables.TEMP -Force | Out-Null

        $ocrSid = Resolve-AccountSid -Account $OcrAccount -RoleName "ocr"
        $ocrRole = Start-RoleProcess -RoleName "ocr" -Account $OcrAccount `
            -AccountSid $ocrSid -Python $OcrPython -Executable $OcrPython `
            -WorkingDirectory $RepoRoot `
            -Arguments @("-m", "backend.app.term1_c2_documents.windows_launch_worker",
                         "--config", $ConfigPath, "--port", "$OcrWorkerPort") `
            -Variables $ocrVariables

        Wait-ForOwnedListener -Port $OcrWorkerPort -ExpectedPid $ocrRole.Pid -RoleName "ocr"
        Write-Host "OCR=READY (listener only; no OCR has been exercised)"
    }

    # ----------------------------------------------------------------------- #
    "worker" {
        if (-not $WorkerPython -or -not (Test-Path $WorkerPython)) { Fail "worker_python_missing" }
        if (-not $WorkerAccount) { Fail "worker_account_not_supplied" }
        if (-not $DeploymentId) { Fail "deployment_id_not_supplied" }

        $Admission = Join-Path $OpsRoot "admission.json"
        if (-not $RestrictedWorker) {
            $WorkerScript = Join-Path $OpsRoot "launchers\run_worker.py"
            if (-not (Test-Path $WorkerScript)) {
                Fail "worker_launcher_missing: phase-a generates it; this script will not guess at admitted_context arguments"
            }
            if (-not (Test-Path $Admission)) {
                Fail "admission_missing: run section B2 first; the worker refuses to start without it"
            }
        }

        # R4-R1 F01: the same declared isolation the backend and OCR now use. The
        # environment is a COMPLETE mapping handed to the launcher, not a set of $env:
        # mutations the supervisor might or might not inherit. The token is read from a
        # file into this mapping; it is never on a command line and never printed.
        $workerVariables = @{
            SystemRoot                              = $env:SystemRoot
            SystemDrive                             = $env:SystemDrive
            PATH                                    = $script:RolePath
            CAI_GIT_EXECUTABLE                      = $script:GitExecutable
            TEMP                                    = $script:RoleTempDirs.worker
            TMP                                     = $script:RoleTempDirs.worker
            PYTHONPATH                              = $RepoRoot
            PYTHONDONTWRITEBYTECODE                 = "1"
            CAI_ROOT                                = $RepoRoot
            CAI_WORKER_PORT                         = "$EducationalWorkerPort"
            CAI_DEPLOYMENT_ID                       = $DeploymentId
            CARDIOASSIST_DATABASE_URL               = $DatabaseUrl
            CAI_TOKEN_PATH                          = (Join-Path $OpsRoot "secrets\worker.token")
            CARDIOASSIST_EDUCATIONAL_WORKER_URL     = "http://127.0.0.1:$EducationalWorkerPort"
            CARDIOASSIST_EDUCATIONAL_WORKER_TOKEN   = (Get-Content (Join-Path $OpsRoot "secrets\worker.token") -Raw).Trim()
        }
        New-Item -ItemType Directory -Path $workerVariables.TEMP -Force | Out-Null

        if ($RestrictedWorker) {
            # R4: the restricted launcher takes NO signing key, so the key path and the
            # admission path are ABSENT from the mapping. A variable that is present but
            # unused is a variable a later edit can start using; omission is the safer
            # statement, and the environment here is explicit so omission is meaningful.
            $WorkerScript = Join-Path $OpsRoot "launchers\run_worker_restricted.py"
            if (-not (Test-Path $WorkerScript)) {
                Fail "restricted_worker_launcher_missing: phase-a generates it; re-run phase A"
            }
            foreach ($name in @("CAI_ADMISSION_PATH", "CARDIOASSIST_LOCAL_HMAC_KEY_PATH", "CAI_BUNDLE_DIR")) {
                if ($workerVariables.ContainsKey($name)) { Fail "${name}_must_not_be_set_for_the_restricted_worker" }
            }
            # R4-R2 F04: EVERY value below is READ FROM THE READINESS RECORD.
            #
            # The previous version re-derived them here, and derived CAI_STAGING_ROOT as
            # ``staging\worker`` while Phase B had staged into
            # ``staging\worker\staged``. Because the loader resolves
            # bundle_dir = staging_root / bundle_name, the worker looked one directory too
            # high and would have refused with a missing-bundle error under the restricted
            # account. Reading the verified record makes re-derivation impossible.
            $ready = $script:Readiness
            $workerVariables.CAI_ATTESTATION_PATH  = $ready.attestation_path
            $workerVariables.CAI_TRUST_ANCHOR_PATH = $ready.anchor_path
            $workerVariables.CAI_STAGING_ROOT      = $ready.staging_root
            $workerVariables.CAI_STAGED_ROOT       = $ready.staged_root
            $workerVariables.CAI_BUNDLE_NAME       = $ready.bundle_name
            $workerVariables.CAI_DEPLOYMENT_KEY_ID = $ready.deployment_key_id
            $workerVariables.CAI_PRODUCER_KEY_ID   = $ready.producer_key_id
            # The owner account's SID: the staged tree's custodian. Recorded by Phase B from
            # the account it actually sealed the tree with, so Phase C cannot substitute a
            # different one. A wrong value fails the custody policy and admits nothing.
            $workerVariables.CAI_CUSTODIAN_SID     = $ready.custodian_sid
            foreach ($name in @("CAI_ATTESTATION_PATH", "CAI_TRUST_ANCHOR_PATH",
                                "CAI_STAGING_ROOT", "CAI_STAGED_ROOT")) {
                if (-not (Test-Path -LiteralPath $workerVariables[$name])) {
                    Fail "${name}_missing: $($workerVariables[$name])"
                }
            }
            # The staged BUNDLE is what the loader opens, so it is checked too -- the root
            # existing is not the same claim as the bundle being where the record says.
            $stagedBundle = Join-Path $ready.staged_root $ready.bundle_name
            if (-not (Test-Path -LiteralPath $stagedBundle)) {
                Fail "staged_bundle_missing: $stagedBundle -- the readiness record names a bundle that is not there"
            }
            Write-Host "WORKER_STAGED_BUNDLE=$stagedBundle"
        } else {
            $workerVariables.CAI_ADMISSION_PATH = $Admission
            $workerVariables.CAI_BUNDLE_DIR     = $BundleRoot
            if (-not (Test-Path -LiteralPath $BundleRoot)) { Fail "bundle_dir_missing: $BundleRoot" }
        }

        $supervisor = Join-Path $RepoRoot "delivery\term1-dashboard\scripts\worker_supervisor.py"
        if (-not (Test-Path $supervisor)) { Fail "supervisor_missing" }

        $workerSid = Resolve-AccountSid -Account $WorkerAccount -RoleName "worker"
        $workerRole = Start-RoleProcess -RoleName "worker" -Account $WorkerAccount `
            -AccountSid $workerSid -Python $WorkerPython -Executable $WorkerPython `
            -WorkingDirectory (Join-Path $RepoRoot "delivery\term1-dashboard") `
            -Arguments @($supervisor, "--worker-python", $WorkerPython,
                         "--worker-script", $WorkerScript, "--max-workers", "50") `
            -Variables $workerVariables

        # R4-R2 F05: readiness belongs to the CHILD that owns the listener.
        #
        # The previous version called
        #     Wait-ForOwnedListener -ExpectedPid $workerRole.Pid
        # where $workerRole.Pid is the SUPERVISOR. The supervisor never binds the port:
        # worker_supervisor.py spawns run_worker.py as a child and drains its stdout, so
        # the listener is always a grandchild of the launcher and a CHILD of the
        # supervisor. The comparison could never succeed, and a genuinely ready worker was
        # reported as "listener belongs to another process".
        #
        # The worker is ONE-SHOT: it exits after one execution and the supervisor starts a
        # fresh child on the same port. So readiness is not "this PID is the listener" for
        # the deployment's whole life -- it is "the CURRENT child of THIS supervisor owns
        # the listener". That stays true across replacement, which is the contract.
        $supervisorPid = [int]$workerRole.Pid
        $supervisorSid = $workerSid
        $childPids = @()
        $deadline = (Get-Date).AddSeconds(120)
        $listener = $null
        while ((Get-Date) -lt $deadline) {
            $childPids = @(
                Get-CimInstance Win32_Process -Filter "ParentProcessId = $supervisorPid" -ErrorAction SilentlyContinue |
                    ForEach-Object { [int]$_.ProcessId }
            )
            $conn = Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue |
                Where-Object { $_.LocalPort -eq $EducationalWorkerPort -and
                               $_.LocalAddress -in @("127.0.0.1", "0.0.0.0", "::1") } |
                Select-Object -First 1
            if ($conn) { $listener = $conn; break }
            if ($workerRole.HasExited) { break }
            Start-Sleep -Milliseconds 500
        }

        if ($null -eq $listener) {
            Stop-RoleProcess -RoleName "worker" | Out-Null
            Fail "worker_never_listened: no listener on port $EducationalWorkerPort; no listener means no readiness, and cleanup was requested"
        }

        # The listener's identity, resolved from the PROCESS, not from its name.
        $listenerSid = $null
        try {
            $listenerProcess = Get-CimInstance Win32_Process -Filter "ProcessId = $($listener.OwningProcess)"
            $owner = $listenerProcess | Invoke-CimMethod -MethodName GetOwner
            $listenerSid = (New-Object System.Security.Principal.NTAccount(
                "$($owner.Domain)\$($owner.User)")).Translate(
                    [System.Security.Principal.SecurityIdentifier]).Value
        } catch { $listenerSid = "UNRESOLVED" }

        Write-Host "WORKER_SUPERVISOR_PID=$supervisorPid SID=$supervisorSid"
        Write-Host "WORKER_CHILD_PIDS=$($childPids -join ',')"
        Write-Host "WORKER_LISTENER_PID=$($listener.OwningProcess) SID=$listenerSid"

        # Ask the shared contract whether this is readiness. The same function is what the
        # tests exercise, so the rule has one implementation rather than two.
        $verdictJson = & $BackendPython -I $script:ContractPath --readiness-claim `
            --supervisor-pid $supervisorPid --listener-pid $listener.OwningProcess `
            --listener-sid $listenerSid --supervisor-sid $supervisorSid `
            --worker-sid $workerSid --child-pids ($childPids -join ",") `
            --ops-root $OpsRoot --repo-root $RepoRoot
        $verdictExit = $LASTEXITCODE
        $verdictJson | Out-Host
        if ($verdictExit -ne 0) {
            # A wrong identity or a listener the supervisor does not own is not a warning:
            # the tree is stopped, so nothing keeps running under an identity nobody
            # verified.
            Stop-RoleProcess -RoleName "worker" | Out-Null
            Fail "worker_readiness_refused: the listener does not satisfy the child-listener rule (see LISTENER_DEFECT lines above); cleanup requested"
        }
        Write-Host "WORKER_STAGE=listener_ready child_owned"
        Write-Host "WORKER_NOTE=LISTENED is not proof of execution; execution admitted/completed and a durable result are recorded separately."
        Write-Host "WORKER=READY"
    }

    # ----------------------------------------------------------------------- #
    "dashboard" {
        if (-not $DashboardPython -or -not (Test-Path $DashboardPython)) { Fail "dashboard_python_missing" }
        $app = Join-Path $RepoRoot "delivery\term1-dashboard\app.py"
        if (-not (Test-Path $app)) { Fail "dashboard_app_missing" }

        # R4-R1 F06: the dashboard identity is OPTIONAL and is NOT assumed.
        #
        # The owner's machine has three restricted accounts (cai-backend, cai-ocr,
        # cai-a1-stage-worker). 'cai-dashboard' does not exist there, and the previous
        # version of this script required it for Phase A to pass at all -- which made a
        # role that had never been provisioned a prerequisite of every other role.
        #
        # The dashboard is a READ-ONLY HTTP client: it holds no database, no document, no
        # model and no key, so its isolation is a much weaker requirement than the other
        # three. Two forms are therefore legitimate, and this script names which one it is
        # using rather than leaving it to be inferred:
        #
        #   separated  a fourth local account, provisioned deliberately by the owner with
        #              provision-dashboard-account.ps1 (a separate, reviewed act);
        #   owner      the owner's own account, explicitly accepted, reported as such.
        #
        # 'owner' is NOT a silent fallback. It prints DASHBOARD_IDENTITY=OWNER_ACCEPTED
        # and the phase report records it, so a reviewer sees the choice.
        if ($DashboardAccount) {
            $dashboardSid = Resolve-AccountSid -Account $DashboardAccount -RoleName "dashboard"
            $dashboardIdentity = "SEPARATED"
            $dashboardVariables = @{
                SystemRoot                    = $env:SystemRoot
                SystemDrive                   = $env:SystemDrive
                PATH                          = "$env:SystemRoot\system32;$env:SystemRoot"
                # The dashboard is optional and may be unprovisioned, so it has no
                # recorded temp dir; it gets its own runtime directory (created and
                # permissioned in Phase A) rather than an invented `run\dashboard-temp`.
                TEMP                          = $script:Layout.runtime_root.dashboard
                TMP                           = $script:Layout.runtime_root.dashboard
                PYTHONDONTWRITEBYTECODE       = "1"
                CARDIOASSIST_API_BASE_URL     = "http://127.0.0.1:$BackendPort"
            }
            New-Item -ItemType Directory -Path $dashboardVariables.TEMP -Force | Out-Null
            $dashboardRole = Start-RoleProcess -RoleName "dashboard" -Account $DashboardAccount `
                -AccountSid $dashboardSid -Python $DashboardPython -Executable $DashboardPython `
                -WorkingDirectory (Join-Path $RepoRoot "delivery\term1-dashboard") `
                -Arguments @("-m", "streamlit", "run", $app,
                             "--server.port", "$DashboardPort",
                             "--server.address", "127.0.0.1",
                             "--browser.gatherUsageStats", "false") `
                -Variables $dashboardVariables
            Wait-ForOwnedListener -Port ([int]$DashboardPort) -ExpectedPid $dashboardRole.Pid -RoleName "dashboard"
        } else {
            if (-not $AllowOwnerDashboard) {
                Fail "dashboard_identity_not_supplied: pass -DashboardAccount with a provisioned account, or -AllowOwnerDashboard to accept the owner's own identity for this read-only client"
            }
            $dashboardIdentity = "OWNER_ACCEPTED"
            Write-Host "DASHBOARD_IDENTITY=OWNER_ACCEPTED"
            Write-Host "DASHBOARD_PRIVILEGE_NOTE=the dashboard holds no database, document, model or key; it is an HTTP client and this is recorded, not assumed"
            $env:CARDIOASSIST_API_BASE_URL = "http://127.0.0.1:$BackendPort"
            $dashboardProc = Start-Process -FilePath $DashboardPython `
                -ArgumentList @("-m", "streamlit", "run", $app,
                                "--server.port", "$DashboardPort",
                                "--server.address", "127.0.0.1",
                                "--browser.gatherUsageStats", "false") `
                -WorkingDirectory (Join-Path $RepoRoot "delivery\term1-dashboard") -PassThru `
                -RedirectStandardOutput (Join-Path $Logs "dashboard.out.log") `
                -RedirectStandardError  (Join-Path $Logs "dashboard.err.log")
            Wait-ForOwnedListener -Port ([int]$DashboardPort) -ExpectedPid $dashboardProc.Id -RoleName "dashboard"
        }
        Write-Host "DASHBOARD_IDENTITY=$dashboardIdentity"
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
        # R4-R1 F01: stop by ASKING each supervisor, then verify, then verify the ports.
        #
        # The previous version killed every process whose command line matched a string.
        # That is a guess twice over: it matches a process from an unrelated session, and
        # it misses a descendant whose command line does not contain the pattern. Here
        # each role is stopped through the launcher that owns its Job Object, so the whole
        # tree goes with it, and success is only claimed once the reports agree.
        Write-Host "--- stopping: dashboard, worker, ocr, backend ---"
        $roles = @("dashboard", "worker", "ocr", "backend")
        $failures = @()
        foreach ($name in $roles) {
            $stopped = Stop-RoleProcess -RoleName $name
            if ($stopped) {
                Write-Host ("{0,-34} {1}" -f ("STOPPED_" + $name.ToUpper()), "cleanup reported complete")
            } else {
                # The supervisor did not report a clean drain. Terminate it -- closing the
                # job handle is the kill-on-close path -- and record that it was needed.
                $stale = Get-CimInstance Win32_Process |
                    Where-Object { $_.CommandLine -like "*launch_role.py*--role $name*" }
                foreach ($proc in $stale) {
                    Write-Host ("{0,-34} {1}" -f ("FORCING_" + $name.ToUpper()), "pid $($proc.ProcessId)")
                    Stop-Process -Id $proc.ProcessId -Force -ErrorAction SilentlyContinue
                }
                if ($stale) {
                    Write-Host ("{0,-34} {1}" -f ("FORCED_" + $name.ToUpper()), "supervisor terminated; job closed")
                } else {
                    Write-Host ("{0,-34} {1}" -f ("NOT_RUNNING_" + $name.ToUpper()), "no supervisor found")
                }
            }
        }
        Start-Sleep -Seconds 3
        $left = Get-ListeningPorts -Ports @($BackendPort, $OcrWorkerPort, $EducationalWorkerPort, [int]$DashboardPort)
        if ($left) {
            $left | Out-Host
            Fail "ports_still_listening: cleanup did not complete"
        }
        # No role process may survive by ANY match on the launcher -- not a guessed one.
        $orphans = Get-CimInstance Win32_Process |
            Where-Object { $_.CommandLine -like "*launch_role.py*" }
        if ($orphans) {
            $orphans | Select-Object -Property @('ProcessId', 'CommandLine') | Out-Host
            Fail "ROLE_CLEANUP=INCOMPLETE"
        }
        foreach ($name in $roles) {
            Remove-Item (Join-Path $OpsRoot "run\$name.stop") -ErrorAction SilentlyContinue
        }
        Write-Host "ROLE_CLEANUP=COMPLETE"
        Write-Host "CLEANUP=DONE"
    }
}

exit 0
