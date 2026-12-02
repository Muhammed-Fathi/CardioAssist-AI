"""No deserialization; synthetic POSIX handle and immutable-byte tests."""
import hashlib
import os
import pytest
from term1_ai_worker.verified_bytes import open_directory, capture, CaptureRefused

pytestmark = pytest.mark.skipif(os.name != 'posix', reason='POSIX-only feasibility; native Windows handle custody not implemented')


def digest(data): return hashlib.sha256(data).hexdigest()


def test_file_and_directory_replacement_do_not_change_open_handle(tmp_path):
    directory = tmp_path / 'original'
    directory.mkdir()
    (directory / 'model.joblib').write_bytes(b'expected synthetic bytes')
    fd = open_directory(directory)
    try:
        directory.rename(tmp_path / 'renamed')
        directory.mkdir()
        (directory / 'model.joblib').write_bytes(b'attacker')
        assert capture(fd, 'model.joblib', digest(b'expected synthetic bytes'), max_bytes=1024) == b'expected synthetic bytes'
        (tmp_path / 'renamed' / 'model.joblib').write_bytes(b'changed')
        with pytest.raises(CaptureRefused, match='digest_mismatch'):
            capture(fd, 'model.joblib', digest(b'expected synthetic bytes'), max_bytes=1024)
    finally:
        os.close(fd)


def test_symlink_and_directory_symlink_rejected(tmp_path):
    directory = tmp_path / 'dir'
    directory.mkdir()
    (directory / 'f').write_bytes(b'data')
    (directory / 'link').symlink_to(directory / 'f')
    (tmp_path / 'dirlink').symlink_to(directory, target_is_directory=True)
    with pytest.raises(OSError): open_directory(tmp_path / 'dirlink')
    fd = open_directory(directory)
    try:
        with pytest.raises(OSError): capture(fd, 'link', digest(b'data'), max_bytes=64)
    finally: os.close(fd)


def test_opened_file_replaced_mid_read_yields_pinned_bytes(tmp_path, monkeypatch):
    import term1_ai_worker.verified_bytes as module
    directory = tmp_path / 'dir'; directory.mkdir()
    target = directory / 'model.joblib'; target.write_bytes(b'x' * 80000)
    fd = open_directory(directory)
    original_read = module.os.read
    calls = 0
    def racing_read(file_fd, count):
        nonlocal calls
        data = original_read(file_fd, count)
        calls += 1
        if calls == 1:
            target.rename(directory / 'old')
            target.write_bytes(b'evil')
        return data
    monkeypatch.setattr(module.os, 'read', racing_read)
    try:
        assert capture(fd, 'model.joblib', digest(b'x'*80000), max_bytes=100000) == b'x'*80000
    finally: os.close(fd)


def test_concurrent_in_place_write_fails_digest(tmp_path, monkeypatch):
    import term1_ai_worker.verified_bytes as module
    directory = tmp_path / 'dir'; directory.mkdir()
    target = directory / 'model.joblib'; target.write_bytes(b'x' * 80000)
    fd = open_directory(directory)
    original_read = module.os.read
    calls = 0
    def racing_read(file_fd, count):
        nonlocal calls
        data = original_read(file_fd, count)
        calls += 1
        if calls == 1:
            with target.open('r+b') as writer:
                writer.seek(70000); writer.write(b'z' * 1000)
        return data
    monkeypatch.setattr(module.os, 'read', racing_read)
    try:
        with pytest.raises(CaptureRefused, match='digest_mismatch'):
            capture(fd, 'model.joblib', digest(b'x'*80000), max_bytes=100000)
    finally: os.close(fd)
