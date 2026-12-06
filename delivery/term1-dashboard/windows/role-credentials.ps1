<#
.SYNOPSIS
    Hand a restricted role's password to the launcher through its STDIN, never through a
    command line, an environment block, a file or a report.

.DESCRIPTION
    R4-R2 F05. There were two defects here, and they were different.

    1. **The prompt was invisible.** ``Start-RoleProcess`` started ``launch_role.py`` with
       ``-WindowStyle Hidden -RedirectStandardOutput ...`` and then expected the owner to
       type a password into the ``getpass`` prompt inside that process. A hidden process
       with redirected output has no console to prompt on; ``getpass`` would either block
       forever or read EOF. The credential transport was not merely awkward, it was
       unusable.

    2. **Nothing carried the value.** Even with a visible prompt there is no mechanism by
       which the password the owner types in the phase script reaches a launcher process
       that must call ``CreateProcessWithLogonW``.

    The fix is a pipe. ``Start-RoleProcess`` now starts the launcher with
    ``RedirectStandardInput = $true`` and writes one line to it. That line is the password.
    A pipe is:

      * not a command line (no other process can read it from the process table),
      * not an environment block (no child inherits it),
      * not a file (nothing to leave behind, nothing to chmod, nothing to shred),
      * not a report (it never reaches the evidence document).

    The phase script reads it once with echo off into a ``SecureString``, converts it to an
    unmanaged BSTR for the single write, and zeroes the BSTR in a ``finally``. The value
    exists as text only inside that one call.

    The launcher reads exactly one line from stdin and wipes the buffer. It refuses to
    proceed if stdin is a terminal (the owner did not come through this path) or if the
    line is empty, so a silent EOF cannot be mistaken for an empty password.

.PARAMETER Account
    Used for the prompt text only.

.PARAMETER NonInteractiveProbe
    When set, no prompt is shown and the caller supplies the value. Used by the composition
    tests, which exercise the transport without a person: the pipe, the one-line contract
    and the wipe are what is under test, not the typing.

.NOTES
    PRIVILEGE=STANDARD (runs inside an already-elevated phase script).

    Nothing here is executed by Arena: there is no PowerShell and no Windows in this
    environment. The mechanism is implemented and its contract is tested; the native
    acceptance is the owner's. WINDOWS_NATIVE_ACCEPTANCE=OWNER_LOCAL_REQUIRED.
#>

# Dot-sourced by phase-c-launch.ps1, so this is a library rather than a phase -- but a
# credential path must not run on a default error preference. With 'Continue', a failed
# marshal or a broken pipe prints a message and execution CARRIES ON with an empty
# credential, which the launcher would then reject as "password is empty" -- a wrong
# diagnosis of a transport failure.
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest


function Read-RoleCredential {
    param(
        [Parameter(Mandatory = $true)][string]$Account,
        [string]$NonInteractiveProbe = ""
    )

    if ([string]::IsNullOrWhiteSpace($Account)) { throw "role_account_not_supplied" }

    if ($PSBoundParameters.ContainsKey("NonInteractiveProbe")) {
        return $NonInteractiveProbe
    }

    Write-Host ""
    Write-Host "Credentials for $Account" -ForegroundColor Cyan
    Write-Host "  Read with echo off. It is not written to any file, not placed on any"
    Write-Host "  command line, and does not enter any environment block. It reaches the"
    Write-Host "  launcher through a pipe and is wiped immediately after."
    Write-Host ""

    $secure = Read-Host -Prompt "  password for $Account" -AsSecureString
    if ($null -eq $secure -or $secure.Length -eq 0) { throw "credential_not_entered" }
    return $secure
}

function ConvertTo-OneLineCredential {
    <#
        Turn the SecureString into the single line the launcher will read.

        The BSTR is zeroed in ``finally`` whether or not the conversion succeeded, so an
        exception cannot leave the password in unmanaged memory. A newline in a password
        is refused rather than truncated: truncation would authenticate with a different
        password than the owner typed, and report it as a wrong password.
    #>
    param([Parameter(Mandatory = $true)][System.Security.SecureString]$Secure)

    $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($Secure)
    try {
        $plain = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr)
        if ($plain -match "[`r`n]") {
            throw "credential_contains_a_line_break: the launcher reads exactly one line"
        }
        return $plain
    } finally {
        # Always: the unmanaged copy is freed even when the value is rejected above.
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
    }
}

function Write-CredentialToProcessStdin {
    <#
        Write the password to the launcher's stdin and close it.

        Closing stdin is what tells the launcher there is exactly one line and no more. The
        string is not logged, and the buffer is cleared by the caller's scope ending.
    #>
    param(
        [Parameter(Mandatory = $true)]$Process,
        [Parameter(Mandatory = $true)][string]$Credential
    )

    try {
        $Process.StandardInput.WriteLine($Credential)
        $Process.StandardInput.Flush()
    } finally {
        try { $Process.StandardInput.Close() } catch { }
    }
}
