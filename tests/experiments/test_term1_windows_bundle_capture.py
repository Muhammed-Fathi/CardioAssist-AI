"""Native NTFS bundle capture tests use fabricated packages and keys only."""
import hashlib
import json
import os
import pytest
from term1_ai_worker.windows_bundle_capture import WindowsBundleCapture, BundleCustodyRefused
from term1_ai_worker.captured_bundle import INVENTORY


def test_non_windows_session_refuses_without_opening_paths():
    if os.name == 'nt': pytest.skip('non-Windows refusal only')
    with pytest.raises(BundleCustodyRefused, match='windows_required'):
        WindowsBundleCapture('/nonexistent', '/nonexistent/bundle')


@pytest.fixture
def fake_bundle(tmp_path):
    from tests.experiments.diagnostic_fixtures import make_simulated_accepted_bundle
    b = make_simulated_accepted_bundle(tmp_path)
    data = (b.bundle_dir / 'manifest.json').read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    source = json.loads(data)['research_authorization']['expected_source_sha256']
    return b, digest, source


def args(case):
    b, digest, source = case
    return {'expected_manifest_sha256':digest, 'expected_source_sha256':source, 'signing_key':b.key_path.read_bytes()}


native = pytest.mark.skipif(os.name != 'nt', reason='NOT_RUN: native Windows NTFS bundle session required')


@native
def test_native_synthetic_whole_bundle_capture(fake_bundle):
    b, _, _ = fake_bundle
    with WindowsBundleCapture(b.trusted_root, b.bundle_dir) as session:
        captured = session.capture_and_verify(**args(fake_bundle))
        assert set(captured) == INVENTORY
        assert all(type(x) is bytes for x in captured.values())
        assert len(session.handles) >= len(INVENTORY) + 2
    assert not session.handles


@native
@pytest.mark.parametrize('entry', ['unexpected.txt', 'QUARANTINED_DO_NOT_TRUST.json'])
def test_native_unexpected_inventory_refused(fake_bundle, entry):
    b, _, _ = fake_bundle
    (b.bundle_dir / entry).write_bytes(b'x')
    session = WindowsBundleCapture(b.trusted_root, b.bundle_dir)
    with pytest.raises(BundleCustodyRefused):
        with session: pass
    assert not session.handles


@native
def test_native_writer_and_quarantine_appearance_refused(fake_bundle):
    b, _, _ = fake_bundle
    with (b.bundle_dir/'model.joblib').open('r+b'):
        with pytest.raises(BundleCustodyRefused):
            with WindowsBundleCapture(b.trusted_root, b.bundle_dir): pass
    session = WindowsBundleCapture(b.trusted_root, b.bundle_dir)
    with session:
        (b.bundle_dir / 'QUARANTINED_DO_NOT_TRUST.json').write_bytes(b'{}')
        with pytest.raises(BundleCustodyRefused, match='inventory_mismatch'):
            session.capture_and_verify(**args(fake_bundle))
        assert not session.handles


@native
def test_native_hardlink_and_replace_refused(fake_bundle, tmp_path):
    b, _, _ = fake_bundle
    alias = tmp_path / 'external-hardlink'
    os.link(b.bundle_dir / 'model.joblib', alias)
    session = WindowsBundleCapture(b.trusted_root, b.bundle_dir)
    with pytest.raises(BundleCustodyRefused):
        with session: pass
    assert not session.handles
    alias.unlink()
    with WindowsBundleCapture(b.trusted_root, b.bundle_dir):
        with pytest.raises(OSError):
            os.replace(b.bundle_dir, b.trusted_root / 'moved-bundle')
        with pytest.raises(OSError):
            (b.bundle_dir / 'model.joblib').unlink()
