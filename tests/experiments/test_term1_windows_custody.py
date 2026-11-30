"""Native Windows, synthetic temporary files only."""
import hashlib
import os
import pytest
from term1_ai_worker.windows_custody import capture_synthetic, WindowsCustodyRefused


def test_non_windows_refuses():
    if os.name == 'nt': pytest.skip('non-Windows refusal only')
    with pytest.raises(WindowsCustodyRefused, match='windows_required'):
        capture_synthetic('/ignored', '0'*64)


@pytest.mark.skipif(os.name != 'nt', reason='NOT_RUN: native Windows NTFS handle and DACL required')
def test_native_private_synthetic_bytes_and_tamper(tmp_path):
    from ai.filesystem_security import ensure_private_directory, protect_private_file
    root = ensure_private_directory(tmp_path / 'fixture')
    file = root / 'fixture.bin'
    file.write_bytes(b'synthetic bytes only')
    protect_private_file(file)
    expected = hashlib.sha256(b'synthetic bytes only').hexdigest()
    assert capture_synthetic(file, expected) == b'synthetic bytes only'
    file.write_bytes(b'substitution')
    with pytest.raises(WindowsCustodyRefused, match='digest_mismatch'):
        capture_synthetic(file, expected)


@pytest.mark.skipif(os.name != 'nt', reason='NOT_RUN: native Windows NTFS handle and DACL required')
def test_native_existing_writer_is_refused(tmp_path):
    from ai.filesystem_security import ensure_private_directory, protect_private_file
    root = ensure_private_directory(tmp_path / 'fixture')
    path = root / 'fixture.bin'
    path.write_bytes(b'fixture')
    protect_private_file(path)
    with path.open('r+b'):
        with pytest.raises(WindowsCustodyRefused, match='handle_unavailable'):
            capture_synthetic(path, hashlib.sha256(b'fixture').hexdigest())


@pytest.mark.skipif(os.name != 'nt', reason='NOT_RUN: native Windows NTFS handle and DACL required')
def test_native_symlink_refused(tmp_path):
    from ai.filesystem_security import ensure_private_directory, protect_private_file
    root = ensure_private_directory(tmp_path / 'fixture')
    path = root / 'real.bin'
    path.write_bytes(b'fixture'); protect_private_file(path)
    link = root / 'link.bin'
    try:
        link.symlink_to(path)
    except OSError:
        pytest.skip('Windows account cannot create symbolic links')
    with pytest.raises(WindowsCustodyRefused):
        capture_synthetic(link, hashlib.sha256(b'fixture').hexdigest())
