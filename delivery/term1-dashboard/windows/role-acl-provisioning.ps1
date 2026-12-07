# Native role ACE transport. The candidate below passed owner-local disposable tests.
function Set-CaiRoleAccessRule {
    param(
        [Parameter(Mandatory=$true)][string]$Path,
        [Parameter(Mandatory=$true)][System.Security.Principal.SecurityIdentifier]$Sid,
        [Parameter(Mandatory=$true)][ValidateSet('NO_ACCESS','READ_ONLY','READ_WRITE','PROTECTED_EXECUTABLE')][string]$Mode
    )
    $item = Get-Item -LiteralPath $Path -Force -ErrorAction Stop
    if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'role_acl_reparse_point' }
    $acl = Get-Acl -LiteralPath $Path -ErrorAction Stop
    if (-not $acl.AreAccessRulesCanonical) { throw 'role_acl_noncanonical' }
    $ownerBefore = $acl.GetOwner([System.Security.Principal.SecurityIdentifier]).Value
    $protectedBefore = $acl.AreAccessRulesProtected
    $rawBefore = [System.Security.AccessControl.RawSecurityDescriptor]::new($acl.GetSecurityDescriptorBinaryForm(),0)
    if (-not ($rawBefore.ControlFlags -band [System.Security.AccessControl.ControlFlags]::DiscretionaryAclPresent) -or $null -eq $rawBefore.DiscretionaryAcl) { throw 'role_acl_absent_or_null' }
    if ($Sid.Value -in @($ownerBefore,'S-1-5-18','S-1-5-32-544')) { throw 'role_acl_custodian_or_privileged_sid' }
    $flags = [System.Security.AccessControl.InheritanceFlags]::None
    $rawFlags = 0
    if ($item.PSIsContainer) {
        $flags = [System.Security.AccessControl.InheritanceFlags]::ContainerInherit -bor [System.Security.AccessControl.InheritanceFlags]::ObjectInherit
        $rawFlags = 3
    }
    $kind = [System.Security.AccessControl.AccessControlType]::Allow
    $aceType = [System.Security.AccessControl.AceType]::AccessAllowed
    switch ($Mode) {
        'NO_ACCESS' { $mask = 0x001F01FF; $kind = [System.Security.AccessControl.AccessControlType]::Deny; $aceType = [System.Security.AccessControl.AceType]::AccessDenied }
        'READ_WRITE' { $mask = if ($item.PSIsContainer) { 0x001201FF } else { 0x001201BF } }
        default { $mask = 0x001200A9 }
    }
    $rights = [System.Security.AccessControl.FileSystemRights]$mask
    $rule = [System.Security.AccessControl.FileSystemAccessRule]::new($Sid,$rights,$flags,[System.Security.AccessControl.PropagationFlags]::None,$kind)
    if ([int]$rule.FileSystemRights -ne $mask) { throw "role_acl_managed_mask_mismatch:$Mode" }
    $acl.SetAccessRule($rule)
    Set-Acl -LiteralPath $Path -AclObject $acl -ErrorAction Stop
    $after = Get-Acl -LiteralPath $Path -ErrorAction Stop
    if (-not $after.AreAccessRulesCanonical -or $after.AreAccessRulesProtected -ne $protectedBefore -or $after.GetOwner([System.Security.Principal.SecurityIdentifier]).Value -ne $ownerBefore) { throw 'role_acl_owner_or_protection_changed' }
    $rawAfter = [System.Security.AccessControl.RawSecurityDescriptor]::new($after.GetSecurityDescriptorBinaryForm(),0)
    if (-not ($rawAfter.ControlFlags -band [System.Security.AccessControl.ControlFlags]::DiscretionaryAclPresent) -or $null -eq $rawAfter.DiscretionaryAcl) { throw 'role_acl_readback_absent_or_null' }
    $matching = @($rawAfter.DiscretionaryAcl | Where-Object { $_ -is [System.Security.AccessControl.CommonAce] -and $_.SecurityIdentifier.Value -eq $Sid.Value -and $_.AceType -eq $aceType -and -not ([int]$_.AceFlags -band 16) })
    if ($matching.Count -ne 1 -or $matching[0].AccessMask -ne $mask -or [int]$matching[0].AceFlags -ne $rawFlags) { throw "role_acl_raw_readback_mismatch:$Mode" }
    Write-Host ('ROLE_ACL_RAW=PASS MODE={0} SID={1} MASK=0x{2:X8} FLAGS={3} PATH={4}' -f $Mode,$Sid.Value,$mask,$rawFlags,$Path)
}
