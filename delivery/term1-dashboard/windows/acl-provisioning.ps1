<#
.SYNOPSIS
    The one place a private resource's owner and DACL are provisioned.

.DESCRIPTION
    Dot-sourced by acl-preflight.ps1 and by phase-a-prepare.ps1, so the preflight exercises
    the commands Phase A will actually run rather than a copy that can drift away from them.
    The library contains no decision of its own: it applies three native arguments and
    reports what the filesystem says afterwards.

    Three native details are encoded here. Each one either stopped the owner's run or would
    have produced a wrong answer about it.

    1. A NUMERIC SID NEEDS A LEADING ASTERISK.
       icacls resolves every principal that appears in an ACE argument. With an explicit
       '*' the remainder of the token is read as a SECURITY IDENTIFIER; without it icacls
       performs an account-NAME lookup for the literal text "S-1-5-18" and fails with

           No mapping between account names and security IDs was done.

       That is the exact refusal the owner hit at OPS_ROOT. A fully qualified ACCOUNT NAME
       must NOT be prefixed, because '*' would then assert that "COMPUTER\cai-worker" is a
       SID. Only literal SIDs and the custodian's own SID are numeric at these call sites.

    2. CREATION DOES NOT MAKE THE CALLING USER THE OWNER.
       Run from an elevated shell, an object created by this script is owned by
       BUILTIN\Administrators, not by the account that created it. Strict-private custody
       then fails on a directory whose DACL is exactly right, and the symptom reads like a
       permissions problem when it is an ownership one. So ownership is SET explicitly and
       READ BACK through Get-Acl. An assumed owner is the same class of defect as an ACE
       that is applied and never verified.

    3. FILES AND DIRECTORIES TAKE DIFFERENT ARGUMENTS.
       (OI)(CI) makes a directory's grants reach the objects created under it. On a FILE
       icacls rejects those flags outright. -Container selects between the two forms, so a
       file cannot be handed a directory's argument by accident.

    Why this throws instead of returning a status
    ---------------------------------------------
    A function that reports failure by return value can be called and the value discarded,
    and the phase then continues with a resource nobody secured. Every failure here is a
    terminating error carrying its own code, so the calling phase cannot ignore it: the
    code lands in a blocker and the phase stops.

.NOTES
    PRIVILEGE=inherited: this file runs inside its caller and needs no privilege of its own.
    /setowner costs SeRestorePrivilege for a foreign owner and none for your own, so the
    same code is correct from an elevated shell and from an ordinary one -- it simply
    reports what it could not do.
#>

$ErrorActionPreference = 'Stop'

function Set-PrivateResourceAcl {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)][string]$Label,
        [Parameter(Mandatory = $true)][string]$CustodianSid,
        [switch]$Container
    )

    if ([string]::IsNullOrWhiteSpace($CustodianSid) -or -not $CustodianSid.StartsWith("S-1-")) {
        throw "acl_custodian_sid_invalid: ${Label}: custodian is not a SID: '$CustodianSid'"
    }
    if (-not (Test-Path -LiteralPath $Path)) {
        # icacls would CREATE a missing object rather than refuse, which is how a grant to a
        # path that was never made becomes a real, permissive object.
        throw "acl_target_missing: ${Label}: refusing to apply an ACE to a path that does not exist: $Path"
    }

    $Inherit = ""
    if ($Container) { $Inherit = "(OI)(CI)" }

    # Built once, from one SID, so the two native calls cannot disagree about who the
    # custodian is.
    $OwnerPrincipal = "*" + $CustodianSid
    $SystemPrincipal = "*S-1-5-18"
    $AdminsPrincipal = "*S-1-5-32-544"

    & icacls $Path /setowner $OwnerPrincipal | Out-Null
    if ($LASTEXITCODE -ne 0) {
        throw "acl_setowner_failed: ${Label}: icacls /setowner $OwnerPrincipal returned $LASTEXITCODE on $Path"
    }

    # The colon is not decoration: icacls splits the argument at it into PRINCIPAL
    # and PERMISSION. Without it the whole token is one principal name --
    # "*S-1-5-18(OI)(CI)F" -- which is not a SID icacls can resolve.
    & icacls $Path /inheritance:r /grant:r `
        "${OwnerPrincipal}:${Inherit}F" `
        "${SystemPrincipal}:${Inherit}F" `
        "${AdminsPrincipal}:${Inherit}F" | Out-Null
    if ($LASTEXITCODE -ne 0) {
        throw "acl_grant_failed: ${Label}: icacls /grant:r returned $LASTEXITCODE on $Path"
    }

    # GetOwner([SecurityIdentifier]).Value, not .Owner. The Owner property may hand back a
    # RESOLVED ACCOUNT NAME -- "COMPUTER\cai-backend" rather than "S-1-5-21-..." -- and a
    # name compared against a SID is false on every machine, including a correct one. Asking
    # for the SecurityIdentifier forces the conversion and gives a value that can be compared
    # to another SID.
    $ActualOwner = (Get-Acl -LiteralPath $Path).GetOwner(
        [System.Security.Principal.SecurityIdentifier]
    ).Value
    if ($ActualOwner -ne $CustodianSid) {
        throw "acl_owner_not_custodian: ${Label}: owner SID is $ActualOwner, expected $CustodianSid"
    }

    return "${Label}: owner $CustodianSid; DACL owner/SYSTEM/Administrators${Inherit}F"
}
