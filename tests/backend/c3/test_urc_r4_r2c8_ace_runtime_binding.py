"""R2C-8: real accepted ACE schema and protected-runtime path binding."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import pytest
from ai.filesystem_security import ParsedWindowsAce

WINDOWS = Path(__file__).resolve().parents[3] / "delivery" / "term1-dashboard" / "windows"

def _probe(monkeypatch):
    monkeypatch.syspath_prepend(str(WINDOWS))
    spec = importlib.util.spec_from_file_location("r2c8_windows_account", WINDOWS / "probes" / "windows_account.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def test_actual_ace_adapter_preserves_mask_flags_and_order(monkeypatch):
    probe = _probe(monkeypatch)
    original = (
        ParsedWindowsAce(1, 0x13, 0x001f01ff, "S-1-5-21-1-2-3-1005"),
        ParsedWindowsAce(0, 0x10, 0x001200a9, "S-1-5-18"),
    )
    snapshot = SimpleNamespace(dacl_present=True, dacl_is_null=False, aces=original)
    converted = probe._snapshot_to_aces(snapshot)
    assert [(a.ace_type, a.flags, a.mask, a.sid) for a in converted] == [
        (a.ace_type, a.ace_flags, a.access_mask, a.sid) for a in original
    ]

@pytest.mark.parametrize("present,null,aces", [(False, False, ()), (True, True, ()), (True, False, ())])
def test_missing_null_or_empty_acl_is_not_a_pass(monkeypatch, present, null, aces):
    with pytest.raises(ValueError):
        _probe(monkeypatch)._snapshot_to_aces(SimpleNamespace(dacl_present=present, dacl_is_null=null, aces=aces))

def test_phase_a_consumes_builder_record_for_protected_python():
    script = (WINDOWS / "phase-a-prepare.ps1").read_text(encoding="utf-8-sig")
    assert 'Join-Path $destination "protected-runtime.json"' in script
    assert '$ProtectedPython[$role] = $recordPython' in script
    assert '$copyPython = $ProtectedPython[$role]' in script
    assert '"--reachable", $ProtectedPython["worker"]' in script
    assert 'Join-Path $destination "python.exe"' in script
    assert '$ProtectedPython[$role] = $Canonical.runtime_copy_python.$role' not in script
