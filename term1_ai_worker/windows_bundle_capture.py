"""Windows-only multi-handle synthetic custody experiment, not authorization.

This is intentionally not connected to historical admission or deserialization.
A private DACL does not prove separation from untrusted processes sharing the
custodian SID. Independent native security review and a separate worker-account
proof are prerequisites, and cannot be supplied as caller booleans here.
"""
from __future__ import annotations
import os
from pathlib import Path
from .captured_bundle import INVENTORY, MAX_FILE, MAX_TOTAL, verify_captured_bytes


class BundleCustodyRefused(ValueError):
    pass


class WindowsBundleCapture:
    """Pin ancestors, bundle and all files through capture and byte verification.

    No authority is returned. Caller must use an independently protected,
    exclusively trusted custodian account; SYSTEM/admin compromise and other
    processes under that same account are not excluded by this implementation.
    """
    def __init__(self, root, bundle):
        if os.name != 'nt':
            raise BundleCustodyRefused('windows_required')
        self.root, self.bundle = Path(root), Path(bundle)
        self.handles = []
        self.files = {}
        self._open = False

    def __enter__(self):
        import ctypes
        from ctypes import wintypes
        from ai.filesystem_security import verify_access_control
        self._ctypes, self._wintypes = ctypes, wintypes
        p, root = self.bundle, self.root
        if (not p.is_absolute() or not root.is_absolute() or p.drive.startswith('\\\\')
                or '..' in p.parts or '..' in root.parts or p.parent != root
                or any(part.endswith((' ', '.')) for part in p.parts[1:])):
            raise BundleCustodyRefused('invalid_path')
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        self.k = kernel
        kernel.CreateFileW.argtypes = [wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,ctypes.c_void_p,wintypes.DWORD,wintypes.DWORD,wintypes.HANDLE]
        kernel.CreateFileW.restype = wintypes.HANDLE
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel.CloseHandle.restype = wintypes.BOOL
        kernel.ReadFile.argtypes = [wintypes.HANDLE,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(wintypes.DWORD),ctypes.c_void_p]
        kernel.ReadFile.restype = wintypes.BOOL
        kernel.GetDriveTypeW.argtypes = [wintypes.LPCWSTR]; kernel.GetDriveTypeW.restype = wintypes.UINT
        kernel.GetVolumeInformationW.argtypes = [wintypes.LPCWSTR,wintypes.LPWSTR,wintypes.DWORD,ctypes.POINTER(wintypes.DWORD),ctypes.POINTER(wintypes.DWORD),ctypes.POINTER(wintypes.DWORD),wintypes.LPWSTR,wintypes.DWORD]
        kernel.GetVolumeInformationW.restype = wintypes.BOOL
        kernel.GetLongPathNameW.argtypes = [wintypes.LPCWSTR,wintypes.LPWSTR,wintypes.DWORD]
        kernel.GetLongPathNameW.restype = wintypes.DWORD
        class Info(ctypes.Structure):
            _fields_ = [('attrs',wintypes.DWORD),('created',wintypes.FILETIME),('accessed',wintypes.FILETIME),
              ('written',wintypes.FILETIME),('volume',wintypes.DWORD),('size_high',wintypes.DWORD),('size_low',wintypes.DWORD),
              ('links',wintypes.DWORD),('index_high',wintypes.DWORD),('index_low',wintypes.DWORD)]
        self.Info = Info
        kernel.GetFileInformationByHandle.argtypes = [wintypes.HANDLE,ctypes.POINTER(Info)]
        kernel.GetFileInformationByHandle.restype = wintypes.BOOL
        try:
            fs = ctypes.create_unicode_buffer(64); serial = wintypes.DWORD(); flags = wintypes.DWORD()
            if (kernel.GetDriveTypeW(p.anchor) != 3 or not kernel.GetVolumeInformationW(p.anchor, None, 0, ctypes.byref(serial), None, ctypes.byref(flags), fs, len(fs))
                    or fs.value.upper() != 'NTFS' or not flags.value & 0x8):
                raise BundleCustodyRefused('unsupported_volume')
            long_name = ctypes.create_unicode_buffer(32768)
            n = kernel.GetLongPathNameW(str(p), long_name, len(long_name))
            if not n or n >= len(long_name) or os.path.normcase(long_name.value) != os.path.normcase(str(p)):
                raise BundleCustodyRefused('path_alias')
            self.volume_serial = serial.value
            for ancestor in list(reversed(p.parents)) + [p]:
                self._pin(ancestor, directory=True)
            for protected in (root, p):
                if not verify_access_control(protected, expect_directory=True, strict_private=True).ok:
                    raise BundleCustodyRefused('unsafe_directory_acl')
            if set(os.listdir(p)) != INVENTORY:
                raise BundleCustodyRefused('inventory_mismatch')
            for name in sorted(INVENTORY):
                handle, info = self._pin(p / name, directory=False)
                if info.links != 1 or not verify_access_control(p / name, expect_directory=False, strict_private=True).ok:
                    raise BundleCustodyRefused('unsafe_file_acl_or_hardlink')
                self.files[name] = (handle, info)
            if set(os.listdir(p)) != INVENTORY:
                raise BundleCustodyRefused('inventory_mismatch')
            self._open = True
            return self
        except BaseException:
            self.close()
            raise

    def _info(self, handle):
        info = self.Info()
        if not self.k.GetFileInformationByHandle(handle, self._ctypes.byref(info)):
            raise BundleCustodyRefused('file_identity_unavailable')
        return info

    def _pin(self, path, *, directory):
        ctypes = self._ctypes
        handle = self.k.CreateFileW(str(path), 0x80 if directory else 0x80000000, 1, None, 3,
                                   0x00200000 | (0x02000000 if directory else 0), None)
        if handle == ctypes.c_void_p(-1).value:
            raise BundleCustodyRefused('handle_unavailable')
        self.handles.append(handle)
        info = self._info(handle)
        if (info.attrs & 0x400 or bool(info.attrs & 0x10) != directory or info.volume != self.volume_serial):
            raise BundleCustodyRefused('unsafe_type_or_volume')
        return handle, info

    def capture_and_verify(self, *, expected_manifest_sha256, expected_source_sha256, signing_key):
        """Capture immutable bytes from pinned handles and verify while held."""
        try:
            return self._capture_and_verify(expected_manifest_sha256=expected_manifest_sha256,
                expected_source_sha256=expected_source_sha256, signing_key=signing_key)
        except BaseException:
            self.close()
            raise

    def _capture_and_verify(self, *, expected_manifest_sha256, expected_source_sha256, signing_key):
        if not self._open:
            raise BundleCustodyRefused('session_closed')
        captured, total = {}, 0
        for name, (handle, initial) in self.files.items():
            size = (initial.size_high << 32) | initial.size_low
            if size > MAX_FILE or total + size > MAX_TOTAL:
                raise BundleCustodyRefused('capture_bounds')
            data = bytearray()
            while True:
                buffer = self._ctypes.create_string_buffer(65536)
                count = self._wintypes.DWORD()
                if not self.k.ReadFile(handle, buffer, len(buffer), self._ctypes.byref(count), None):
                    raise BundleCustodyRefused('read_failed')
                if count.value == 0:
                    break
                data.extend(buffer.raw[:count.value])
                if len(data) > size:
                    raise BundleCustodyRefused('concurrent_modification')
            current = self._info(handle)
            if (len(data) != size or current.volume != initial.volume or current.index_high != initial.index_high
                    or current.index_low != initial.index_low or current.links != 1
                    or current.size_high != initial.size_high or current.size_low != initial.size_low):
                raise BundleCustodyRefused('concurrent_modification')
            captured[name] = bytes(data); total += len(data)
        if set(os.listdir(self.bundle)) != INVENTORY:
            raise BundleCustodyRefused('inventory_mismatch')
        verify_captured_bytes(captured, bundle_name=self.bundle.name,
            expected_manifest_sha256=expected_manifest_sha256, expected_source_sha256=expected_source_sha256, signing_key=signing_key)
        if set(os.listdir(self.bundle)) != INVENTORY:
            raise BundleCustodyRefused('inventory_mismatch')
        return captured

    def close(self):
        self._open = False
        for handle in reversed(self.handles):
            self.k.CloseHandle(handle)
        self.handles.clear(); self.files.clear()

    def __exit__(self, *_):
        self.close()
