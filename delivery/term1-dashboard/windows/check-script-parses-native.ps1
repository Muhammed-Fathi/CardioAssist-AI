<#
.SYNOPSIS
    Parse every deployment script with the ACTUAL Windows PowerShell parser.

.DESCRIPTION
    R2C-3 item 3. An independent grammar (tree-sitter-powershell) is used in this
    repository's Python controls because it is the only parser available where those tests
    run. It is NOT the parser that will execute the phase, and a script that an
    independent grammar accepts can still fail to parse on Windows -- a duplicate
    hashtable key, for instance, is a parse-time error in PowerShell that a permissive
    grammar may not reject.

    This script answers that question locally, with the real engine:

        [System.Management.Automation.Language.Parser]::ParseFile(path, [ref]$tokens, [ref]$errors)

    It parses; it does not execute. A parse error is reported with its line, column and
    message, and the exit code is non-zero.

.PARAMETER Path
    Files or directories to check. Defaults to the directory holding this script.

.PARAMETER Detailed
    Also print the parse error position for every file, not only the failures.

.EXAMPLE
    .\check-script-parses-native.ps1
    .\check-script-parses-native.ps1 -Path .\phase-a-prepare.ps1 -Detailed

.NOTES
    PRIVILEGE=standard (non-elevated). Parsing reads files; it changes nothing.

    Exit codes: 0 every file parsed; 2 a parse error; 3 no files found.
#>
[CmdletBinding()]
param(
    [string[]] $Path = @($PSScriptRoot),
    [switch] $Detailed
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

# PRIVILEGE=standard

function Fail {
    param([string] $Reason)
    Write-Host ("STOP={0}" -f $Reason)
    exit 2
}

Write-Host "PARSER_ENGINE=$($PSVersionTable.PSEdition) $($PSVersionTable.PSVersion)"
Write-Host "PARSE_ONLY=TRUE (nothing is executed)"

if (-not ('System.Management.Automation.Language.Parser' -as [type])) {
    Write-Host "PARSER_UNAVAILABLE=TRUE"
    exit 3
}
if (-not (Get-Command Get-ChildItem -ErrorAction SilentlyContinue)) {
    Fail "no_file_enumeration_available"
}

$files = New-Object System.Collections.Generic.List[string]
foreach ($entry in $Path) {
    if (-not (Test-Path -LiteralPath $entry)) {
        Write-Host "MISSING_PATH=$entry"
        continue
    }
    $item = Get-Item -LiteralPath $entry
    if ($item.PSIsContainer) {
        Get-ChildItem -LiteralPath $entry -Filter '*.ps1' -File |
            ForEach-Object { $files.Add($_.FullName) }
    } else {
        $files.Add($item.FullName)
    }
}

if ($files.Count -eq 0) {
    Write-Host "NO_FILES_FOUND=TRUE"
    exit 3
}

$failed = 0
foreach ($file in ($files | Sort-Object -Unique)) {
    $tokens = $null
    $errors = $null
    try {
        # ParseFile is the SAME entry point the engine uses before execution. It returns
        # the AST; the errors come back through the by-reference parameter.
        [void][System.Management.Automation.Language.Parser]::ParseFile(
            $file, [ref]$tokens, [ref]$errors)
    } catch {
        Write-Host ("PARSE_ENGINE_ERROR={0}:{1}" -f $file, $_.Exception.Message)
        $failed++
        continue
    }

    if ($errors -and $errors.Count -gt 0) {
        $failed++
        Write-Host ("PARSE_FAILED={0} errors={1}" -f $file, $errors.Count)
        foreach ($error in $errors) {
            $extent = $error.Extent
            Write-Host ("  line {0} col {1}: {2}" -f `
                $extent.StartLineNumber, $extent.StartColumnNumber, $error.Message)
        }
    } else {
        if ($Detailed) {
            Write-Host ("PARSE_OK={0} tokens={1}" -f $file, $tokens.Count)
        } else {
            Write-Host ("PARSE_OK={0}" -f (Split-Path -Leaf $file))
        }
    }
}

Write-Host ""
if ($failed -gt 0) {
    Write-Host ("NATIVE_PARSE=FAILED files={0} of {1}" -f $failed, $files.Count)
    exit 2
}
Write-Host ("NATIVE_PARSE=PASS files={0}" -f $files.Count)
exit 0
