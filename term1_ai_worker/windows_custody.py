"""Native Windows handle-pinning prototype for synthetic custody tests only.

NOT an authorization boundary or operational A2 staging implementation. All
ancestors are pinned without delete/write sharing and reparse points are
rejected; private DACL checks are delegated to the existing Windows policy.
The producer gate and historical loading remain closed. Native independent
review including existing handles, security descriptors and account separation
is still required.
"""
from __future__ import annotations

import hashlib
import hmac
import os
from pathlib import Path
import re


class WindowsCustodyRefused(ValueError):
    pass


def capture_synthetic(path, expected_sha256, *, max_bytes=64*1024*1024):
    if os.name != 'nt':
        raise WindowsCustodyRefused('windows_required')
    import ctypes
    from ctypes import wintypes
    from ai.filesystem_security import verify_access_control
    p = Path(path)
    if (not p.is_absolute() or p.drive.startswith('\\\\') or '..' in p.parts
            or not re.fullmatch(r'[a-zA-Z0-9_.-]{1,128}', p.name)
            or not re.fullmatch(r'[0-9a-f]{64}', expected_sha256)
            or type(max_bytes) is not int or not 0 < max_bytes <= 64*1024*1024):
        raise WindowsCustodyRefused('invalid_request')
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    create = kernel.CreateFileW
    create.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    create.restype = wintypes.HANDLE
    close = kernel.CloseHandle
    close.argtypes = [wintypes.HANDLE]
    close.restype = wintypes.BOOL
    read = kernel.ReadFile
    read.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
    read.restype = wintypes.BOOL
    class FileInfo(ctypes.Structure):
        _fields_ = [('attrs',wintypes.DWORD),('created',wintypes.FILETIME),('accessed',wintypes.FILETIME),
                    ('written',wintypes.FILETIME),('volume',wintypes.DWORD),('size_high',wintypes.DWORD),
                    ('size_low',wintypes.DWORD),('links',wintypes.DWORD),('index_high',wintypes.DWORD),('index_low',wintypes.DWORD)]
    info_fn = kernel.GetFileInformationByHandle
    info_fn.argtypes = [wintypes.HANDLE, ctypes.POINTER(FileInfo)]
    info_fn.restype = wintypes.BOOL
    invalid = ctypes.c_void_p(-1).value
    handles = []
    def pin(target, directory):
        # FILE_SHARE_READ only: pre-existing or subsequent write/delete access conflicts.
        handle = create(str(target), 0x80 if directory else 0x80000000, 1, None, 3, 0x00200000 | (0x02000000 if directory else 0), None)
        if handle == invalid:
            raise WindowsCustodyRefused('handle_unavailable')
        handles.append(handle)
        info = FileInfo()
        if not info_fn(handle, ctypes.byref(info)) or info.attrs & 0x400 or bool(info.attrs & 0x10) != directory:
            raise WindowsCustodyRefused('unsafe_file_type')
        return handle, info
    try:
        ancestors = list(reversed(p.parent.parents)) + [p.parent]
        for ancestor in ancestors:
            pin(ancestor, True)
        if not verify_access_control(p.parent, expect_directory=True, strict_private=True).ok:
            raise WindowsCustodyRefused('unsafe_directory_acl')
        handle, info = pin(p, False)
        if not verify_access_control(p, expect_directory=False, strict_private=True).ok:
            raise WindowsCustodyRefused('unsafe_file_acl')
        size = (info.size_high << 32) | info.size_low
        if size > max_bytes:
            raise WindowsCustodyRefused('file_too_large')
        result = bytearray()
        while True:
            buffer = ctypes.create_string_buffer(65536)
            count = wintypes.DWORD()
            if not read(handle, buffer, 65536, ctypes.byref(count), None):
                raise WindowsCustodyRefused('read_failed')
            if count.value == 0:
                break
            result.extend(buffer.raw[:count.value])
            if len(result) > max_bytes:
                raise WindowsCustodyRefused('file_too_large')
        data = bytes(result)
        if len(data) != size or not hmac.compare_digest(hashlib.sha256(data).hexdigest(), expected_sha256):
            raise WindowsCustodyRefused('digest_mismatch')
        return data
    finally:
        for handle in reversed(handles):
            close(handle)
