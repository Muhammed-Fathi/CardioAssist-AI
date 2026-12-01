"""Synthetic POSIX feasibility experiment, not an admission or pickle loader.

Caller must already possess an authenticated digest and independently trusted
custody. Never available on Windows, where CRT path flags cannot prove NTFS
reparse/DACL or handle-sharing guarantees. No filesystem paths are reopened for
reading once pinned; no deserialization is performed here.
"""
import hashlib
import hmac
import os
import re
import stat


class CaptureRefused(ValueError):
    pass


def open_directory(path):
    if os.name != 'posix' or not hasattr(os, 'O_NOFOLLOW') or not hasattr(os, 'O_DIRECTORY'):
        raise CaptureRefused('platform_unsupported')
    path = os.fspath(path)
    if not isinstance(path, str) or not os.path.isabs(path) or '..' in path.split('/'):
        raise CaptureRefused('invalid_path')
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, 'O_CLOEXEC', 0)
    fd = os.open('/', flags)
    try:
        for component in path.split('/'):
            if not component or component == '.':
                continue
            nxt = os.open(component, flags, dir_fd=fd)
            os.close(fd)
            fd = nxt
        return fd
    except BaseException:
        os.close(fd)
        raise


def capture(directory_fd, name, expected_sha256, *, max_bytes):
    """Return immutable captured bytes only after matching the authenticated hash."""
    if os.name != 'posix' or not hasattr(os, 'O_NOFOLLOW'):
        raise CaptureRefused('platform_unsupported')
    if (type(name) is not str or not re.fullmatch(r'[A-Za-z0-9_.-]{1,128}', name)
            or name in ('.', '..') or type(expected_sha256) is not str
            or not re.fullmatch(r'[0-9a-f]{64}', expected_sha256)
            or type(max_bytes) is not int or not 0 < max_bytes <= 128 * 1024 * 1024):
        raise CaptureRefused('invalid_request')
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | getattr(os, 'O_CLOEXEC', 0) | getattr(os, 'O_NONBLOCK', 0), dir_fd=directory_fd)
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_size > max_bytes:
            raise CaptureRefused('invalid_file')
        chunks, length = [], 0
        while True:
            part = os.read(fd, min(65536, max_bytes + 1 - length))
            if not part:
                break
            chunks.append(part)
            length += len(part)
            if length > max_bytes:
                raise CaptureRefused('file_too_large')
        result = b''.join(chunks)
        if not hmac.compare_digest(hashlib.sha256(result).hexdigest(), expected_sha256):
            raise CaptureRefused('digest_mismatch')
        return result
    finally:
        os.close(fd)
