"""Print one object's NTFS security descriptor as JSON, for the phase scripts.

Kept as a file rather than an inline here-string in PowerShell for two reasons: a
long embedded block is where the ``$self``-style corruption happened during the
writing of this package, and a file can be reviewed, tested and linted.

Output (stdout, one line)::

    {"owner": "S-1-5-21-...", "protected": true,
     "dacl_present": true, "dacl_is_null": false,
     "aces": [{"type": 0, "flags": 0, "mask": 2032127, "sid": "S-1-5-18"}, ...]}

Exit codes: ``0`` success, ``2`` refusal (code on stdout).

This is a *reader*. It applies no policy: ``classify_acl.py`` applies the policy to
this output, and the kernel ``AccessCheck`` in ``probe_worker_access.py`` is the
authority on effective access. Three separate roles, deliberately.

ACE decoding is **not** implemented here
-----------------------------------------
An earlier revision unpacked the ACE header as ``<BBH`` and used the third field as
the access mask. The third field is ``AceSize``, not ``AccessMask``: the mask is a
32-bit value at offset 4 of the ACE. Every mask this tool reported was therefore a
byte count, which reads as a plausible-looking number and is not an access mask at
all -- a full-width mask such as ``0x001F01FF`` silently became ``0x0024``.

The decoding is now the accepted reader in :mod:`ai.filesystem_security`
(``parse_windows_acl_bytes``), which already reads the mask at offset 4, rejects
malformed lengths, and refuses to promote an unsupported ACE type into something
that looks permissive or benign.

DACL states, kept distinct
--------------------------
Three different descriptors all have "no ACEs" and mean three different things:

===============  ==================  ==========================================
state            ``dacl_present``    meaning
===============  ==================  ==========================================
absent           False               no DACL: every caller is granted access
null             True, is_null       NULL DACL: every caller is granted access
empty            True                a real DACL with no ACEs: denies everyone
===============  ==================  ==========================================

Collapsing null into empty is the difference between "everyone has full control"
and "nobody has anything", reported identically. The state is emitted so the
classifier can refuse the two that are not private.
"""

from __future__ import annotations

import ctypes
import json
import struct
import sys
from ctypes import wintypes
from pathlib import Path

# ``$BackendPython -I`` does not put the script's directory on sys.path, so it is
# inserted explicitly.
_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parents[2]
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))


def _load_accepted_reader():
    """Load ``ai/filesystem_security.py`` by PATH, not through the ``ai`` package.

    ``import ai.filesystem_security`` executes ``ai/__init__.py``, which imports the
    model stack (numpy and friends). An ACL reader has no business requiring that, and
    ``-I`` ignores site-packages on purpose. Loading the module file directly reuses the
    SAME accepted code -- ``parse_windows_acl_bytes`` and the MS-DTYP decoding in it --
    without dragging the model into a custody preflight.
    """
    import importlib.util

    path = _ROOT / "ai" / "filesystem_security.py"
    name = "_accepted_filesystem_security"
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    # ``@dataclass`` resolves annotations through ``sys.modules[cls.__module__]``, so the
    # module has to be registered before it executes.
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


parse_windows_acl_bytes = _load_accepted_reader().parse_windows_acl_bytes

SE_FILE_OBJECT = 1
OWNER_SECURITY_INFORMATION = 0x00000001
DACL_SECURITY_INFORMATION = 0x00000004
SE_DACL_PRESENT = 0x0004
SE_DACL_PROTECTED = 0x1000


class DescriptorError(RuntimeError):
    """The descriptor could not be read or decoded, so nothing may be concluded."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def decode_aces(raw_dacl: bytes) -> list[dict[str, object]]:
    """Decode a raw Win32 ``ACL`` buffer into JSON-ready ACE records.

    Defers to the accepted reader, so the access mask is the real 32-bit field at
    offset 4 and an unsupported ACE type becomes an explicit
    ``<UNSUPPORTED_ACE_TYPE>`` principal that the classifier refuses -- rather than a
    zero mask that would read as harmless.
    """
    return [
        {
            "type": ace.ace_type,
            "flags": ace.ace_flags,
            "mask": ace.access_mask,
            "sid": ace.sid,
        }
        for ace in parse_windows_acl_bytes(raw_dacl)
    ]


def describe(path: str) -> dict[str, object]:
    """Read ``path``'s owner and DACL. Raises :class:`DescriptorError` on refusal."""
    if sys.platform != "win32":
        raise DescriptorError("windows_only")

    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    advapi32.GetNamedSecurityInfoW.restype = wintypes.DWORD
    advapi32.GetNamedSecurityInfoW.argtypes = [
        wintypes.LPWSTR,
        ctypes.c_int,
        wintypes.DWORD,
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(ctypes.c_void_p),
    ]
    advapi32.ConvertSidToStringSidW.restype = wintypes.BOOL
    advapi32.ConvertSidToStringSidW.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(wintypes.LPWSTR),
    ]
    advapi32.GetSecurityDescriptorControl.restype = wintypes.BOOL
    advapi32.GetSecurityDescriptorControl.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(wintypes.WORD),
        ctypes.POINTER(wintypes.DWORD),
    ]
    kernel32.LocalFree.restype = ctypes.c_void_p
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]

    def sid_to_string(pointer) -> str:
        out = wintypes.LPWSTR()
        if not advapi32.ConvertSidToStringSidW(pointer, ctypes.byref(out)):
            raise DescriptorError(f"sid_conversion_failed:{ctypes.get_last_error()}")
        try:
            return str(out.value)
        finally:
            kernel32.LocalFree(out)

    owner_ptr = ctypes.c_void_p()
    dacl_ptr = ctypes.c_void_p()
    sd_ptr = ctypes.c_void_p()
    try:
        code = advapi32.GetNamedSecurityInfoW(
            path,
            SE_FILE_OBJECT,
            OWNER_SECURITY_INFORMATION | DACL_SECURITY_INFORMATION,
            ctypes.byref(owner_ptr),
            None,
            ctypes.byref(dacl_ptr),
            None,
            ctypes.byref(sd_ptr),
        )
        if code != 0:
            raise DescriptorError(f"get_security_info_failed:{code}")

        control = wintypes.WORD(0)
        revision = wintypes.DWORD(0)
        if not advapi32.GetSecurityDescriptorControl(
            sd_ptr, ctypes.byref(control), ctypes.byref(revision)
        ):
            raise DescriptorError("descriptor_control_failed")

        # SE_DACL_PRESENT describes the descriptor; the POINTER describes the DACL.
        # A present DACL whose pointer is NULL is a NULL DACL, which grants everyone
        # full control. It is NOT an empty DACL, which denies everyone.
        dacl_present = bool(control.value & SE_DACL_PRESENT)
        dacl_is_null = dacl_present and not dacl_ptr.value

        aces: list[dict[str, object]] = []
        if dacl_present and dacl_ptr.value:
            header = ctypes.string_at(dacl_ptr.value, 8)
            (acl_size,) = struct.unpack_from("<H", header, 2)
            if acl_size < 8:
                raise DescriptorError(f"malformed_dacl:acl_size={acl_size}")
            raw_dacl = ctypes.string_at(dacl_ptr.value, acl_size)
            try:
                aces = decode_aces(raw_dacl)
            except ValueError as error:
                raise DescriptorError(f"malformed_dacl:{error}") from None

        return {
            "owner": sid_to_string(owner_ptr.value),
            "protected": bool(control.value & SE_DACL_PROTECTED),
            "dacl_present": dacl_present,
            "dacl_is_null": dacl_is_null,
            "aces": aces,
        }
    finally:
        if sd_ptr.value:
            kernel32.LocalFree(sd_ptr)


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("REFUSED=invalid_arguments", flush=True)
        return 2
    try:
        descriptor = describe(argv[1])
    except DescriptorError as error:
        print(f"REFUSED={error.code}", flush=True)
        return 2
    print(json.dumps(descriptor, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))


__all__ = ["DescriptorError", "decode_aces", "describe", "main"]
