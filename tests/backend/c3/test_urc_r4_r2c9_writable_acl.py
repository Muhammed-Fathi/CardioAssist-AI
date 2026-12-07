"""R2C-9: provisioning masks must satisfy the unchanged ACL classifier."""
import importlib.util
from pathlib import Path
import re
import sys
import pytest

WINDOWS = Path(__file__).resolve().parents[3] / "delivery" / "term1-dashboard" / "windows"
SID = "S-1-5-21-1-2-3-1005"

def _acl():
    spec = importlib.util.spec_from_file_location("r2c9_acl", WINDOWS / "ntfs_effective_access.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module

@pytest.mark.parametrize("directory", [False, True])
def test_actual_provisioning_masks_satisfy_read_write(directory):
    source = (WINDOWS / "role-acl-provisioning.ps1").read_text(encoding="utf-8-sig")
    match = re.search(r'\$mask = if \(\$item\.PSIsContainer\) \{ (0x[0-9A-Fa-f]+) \} else \{ (0x[0-9A-Fa-f]+) \}', source)
    assert match, "explicit read/write masks missing"
    mask = int(match.group(1 if directory else 2), 16)
    acl = _acl()
    verdict = acl.evaluate_access([acl.Ace(0, 0, mask, SID)], acl.TokenView(SID))
    outcome = acl.evaluate_access_mode(verdict, acl.READ_WRITE)
    assert verdict.granted_mask & (acl.DELETE | acl.WRITE_DAC | acl.WRITE_OWNER) == 0
    assert outcome.ok
    assert verdict.can_read and verdict.can_create_child
    assert bool(verdict.granted_mask & acl.FILE_DELETE_CHILD) is directory
    # Previous Modify mask must still be refused by the unchanged classifier.
    old = acl.evaluate_access([acl.Ace(0, 0, 0x001301BF, SID)], acl.TokenView(SID))
    assert old.granted_mask & acl.DELETE
    assert not acl.evaluate_access_mode(old, acl.READ_WRITE).ok

def test_protected_temp_receives_own_and_cross_role_grants():
    source = (WINDOWS / "phase-a-prepare.ps1").read_text(encoding="utf-8-sig")
    assert '$ownTemp = $RoleTempDirs[$role]' in source
    assert 'Grant-RoleAccess -Path $ownTemp -Account $RoleAccounts[$role] -Mode "READ_WRITE"' in source
    assert 'Grant-RoleAccess -Path $ownTemp -Account $RoleAccounts[$other] -Mode "NO_ACCESS"' in source

def test_native_traversal_uses_bound_local_account():
    source = (WINDOWS / "phase-a-prepare.ps1").read_text(encoding="utf-8-sig")
    assert '"--account", $WorkerProbeAccount,\n        "--expected-sid", $RoleSids["worker"],' in source
    probe = (WINDOWS / "probe_container_traversal.py").read_text(encoding="utf-8-sig")
    assert 'identity.user_sid != expected_sid' in probe


def test_phase_a_uses_native_role_transport():
    source = (WINDOWS / "phase-a-prepare.ps1").read_text(encoding="utf-8-sig")
    assert '. $RoleAclLibrary' in source
    assert 'Set-CaiRoleAccessRule -Path $fullPath -Sid $sid -Mode $Mode' in source
    assert 'role_acl_sid_changed' in source
    assert 'role_acl_outside_new_deployment' in source
    assert 'Stop-Phase "role_acl_provisioning"' in source
