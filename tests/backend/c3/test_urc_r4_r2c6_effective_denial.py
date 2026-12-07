"""Focused tests of the real denial function; the Win32 boundary alone is mocked."""
import ctypes
from ctypes import wintypes
from types import SimpleNamespace
import pytest

from term1_ai_worker import windows_stage_security as security


class _Native:
    def __init__(self, *, allowed, fail=False):
        self.allowed = allowed
        self.fail = fail
        self.requests = []
        self.closed = 0

    def DuplicateToken(self, token, level, output):
        output._obj.value = 123
        return True

    def AccessCheck(self, sd, token, desired, mapping, privileges, length, granted, status):
        self.requests.append(desired)
        if self.fail:
            return False
        permitted = (desired & self.allowed) == desired
        granted._obj.value = desired if permitted else 0
        status._obj.value = int(permitted)
        return True

    def CloseHandle(self, handle):
        self.closed += 1


def _bind(monkeypatch, native):
    monkeypatch.setattr(security, '_win32', lambda: {
        'wintypes': wintypes, 'advapi32': native, 'kernel32': native,
        'GENERIC_MAPPING': lambda **kw: ctypes.c_int(0),
    })


def test_denial_result_has_real_constructor():
    assert security.EffectiveDenialResult(False, 0).read_granted is False
    assert security.EffectiveDenialResult(True, 1, 'granted').granted_mask == 1


@pytest.mark.parametrize('is_directory', [False, True])
@pytest.mark.parametrize('allowed', [0, 1, 0x80])
def test_actual_denial_function_uses_single_decisive_right(monkeypatch, is_directory, allowed):
    native = _Native(allowed=allowed)
    _bind(monkeypatch, native)
    result = security.check_effective_access_denied_with_token(b'sd', 9, is_directory=is_directory)
    assert native.requests == [1]
    assert result.read_granted is bool(allowed & 1)
    assert result.granted_mask == (allowed & 1)
    assert native.closed == 1


def test_api_failure_is_not_a_denial(monkeypatch):
    native = _Native(allowed=0, fail=True)
    _bind(monkeypatch, native)
    monkeypatch.setattr(security.ctypes, 'get_last_error', lambda: 5, raising=False)
    with pytest.raises(security.ProtectedStagingError, match='AccessCheck'):
        security.check_effective_access_denied_with_token(b'sd', 9, is_directory=False)
    assert native.closed == 1
