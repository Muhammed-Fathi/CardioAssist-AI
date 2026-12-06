"""Print one object's NTFS security descriptor as JSON, for the phase scripts.

Kept as a file rather than an inline here-string in PowerShell for two reasons: a
long embedded block is where the ``$self``-style corruption happened during the
writing of this package, and a file can be reviewed, tested and linted.

Output (stdout, one line)::

    {"owner": "S-1-5-21-...", "protected": true, "dacl_present": true,
     "aces": [{"type": 0, "flags": 0, "mask": 2032127, "sid": "S-1-5-18"}, ...]}

Exit codes: ``0`` success, ``2`` refusal (code on stdout), ``3`` not Windows.

This is a *reader*. It applies no policy: ``classify_acl.py`` applies the policy to
this output, and the kernel ``AccessCheck`` in ``probe_worker_access.py`` is the
authority on effective access. Three separate roles, deliberately.
"""

from __future__ import annotations

import ctypes
import json
import struct
import sys
from ctypes import wintypes

SE_FILE_OBJECT = 1
OWNER_SECURITY_INFORMATION = 0x00000001
DACL_SECURITY_INFORMATION = 0x00000004
SE_DACL_PRESENT = 0x0004
SE_DACL_PROTECTED = 0x1000


def _refuse(code: str) -> int:
    print(f"REFUSED={code}", flush=True)
    return 2


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        return _refuse("invalid_arguments")
    if sys.platform != "win32":
        return _refuse("windows_only")

    path = argv[1]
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
            raise OSError(ctypes.get_last_error())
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
            return _refuse(f"get_security_info_failed:{code}")

        control = wintypes.WORD(0)
        revision = wintypes.DWORD(0)
        if not advapi32.GetSecurityDescriptorControl(
            sd_ptr, ctypes.byref(control), ctypes.byref(revision)
        ):
            return _refuse("descriptor_control_failed")

        aces: list[dict[str, object]] = []
        dacl_present = bool(control.value & SE_DACL_PRESENT)
        if dacl_present and dacl_ptr.value:
            size = struct.unpack_from("<BBHHH", ctypes.string_at(dacl_ptr.value, 8))[2]
            raw = ctypes.string_at(dacl_ptr.value, size)
            count = struct.unpack_from("<BBHHH", raw, 0)[3]
            offset = 8
            for _index in range(count):
                ace_type, ace_flags, ace_mask = struct.unpack_from("<BBH", raw, offset)
                ace_size = struct.unpack_from("<H", raw, offset + 2)[0]
                sid_bytes = raw[offset + 8 : offset + ace_size]
                buffer = ctypes.create_string_buffer(sid_bytes, len(sid_bytes))
                aces.append(
                    {
                        "type": ace_type,
                        "flags": ace_flags,
                        "mask": ace_mask,
                        "sid": sid_to_string(ctypes.cast(buffer, ctypes.c_void_p)),
                    }
                )
                offset += ace_size

        print(
            json.dumps(
                {
                    "owner": sid_to_string(owner_ptr.value),
                    "protected": bool(control.value & SE_DACL_PROTECTED),
                    "dacl_present": dacl_present,
                    "aces": aces,
                },
                sort_keys=True,
            )
        )
        return 0
    finally:
        if sd_ptr.value:
            kernel32.LocalFree(sd_ptr)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
