"""Only fabricated packages; immutable-content verification, not custody."""
import hashlib
import json
import pytest
from unittest.mock import patch
from tests.experiments.diagnostic_fixtures import make_simulated_accepted_bundle
from term1_ai_worker.captured_bundle import INVENTORY, SIBLINGS, verify_captured_bytes, CapturedBundleRefused


@pytest.fixture
def case(tmp_path):
    bundle = make_simulated_accepted_bundle(tmp_path)
    data = {name:(bundle.bundle_dir / name).read_bytes() for name in INVENTORY}
    manifest = json.loads(data['manifest.json'])
    return bundle, data, hashlib.sha256(data['manifest.json']).hexdigest(), manifest['research_authorization']['expected_source_sha256']


def verify(case, data=None, **kw):
    bundle, source, digest, source_sha = case
    return verify_captured_bytes(source if data is None else data, bundle_name=bundle.bundle_dir.name,
        expected_manifest_sha256=kw.get('digest', digest), expected_source_sha256=source_sha,
        signing_key=kw.get('key', bundle.key_path.read_bytes()))


def test_success_and_no_deserializer(case):
    with patch('joblib.load', side_effect=AssertionError('no loading')) as spy:
        assert verify(case) is None
        spy.assert_not_called()


@pytest.mark.parametrize('name', list(SIBLINGS) + ['manifest.json', 'POST_RUN_ACCEPTANCE.json'])
def test_each_substitution_is_rejected(case, name):
    data = dict(case[1]); data[name] = b'{"tampered":true}'
    with patch('joblib.load', side_effect=AssertionError('no loading')) as spy:
        with pytest.raises(CapturedBundleRefused): verify(case, data)
        spy.assert_not_called()


def test_inventory_quarantine_and_wrong_hmac(case):
    for data in (dict(case[1], **{'QUARANTINED_DO_NOT_TRUST.json':b'{}'}),
                 {k:v for k,v in case[1].items() if k != 'protocol.md'}):
        with pytest.raises(CapturedBundleRefused): verify(case, data)
    with pytest.raises(CapturedBundleRefused, match='authentication_failed'): verify(case, key=b'X'*32)


def test_duplicate_marker_and_mutable_buffer(case):
    data = dict(case[1]); data['POST_RUN_ACCEPTANCE.json'] = b'{"marker":1,"marker":2}'
    with pytest.raises(CapturedBundleRefused, match='duplicate_json_key'): verify(case, data)
    data = dict(case[1]); data['model.joblib'] = bytearray(data['model.joblib'])
    with pytest.raises(CapturedBundleRefused, match='capture_bounds'): verify(case, data)


def test_malformed_manifest_and_bounds(case, monkeypatch):
    import term1_ai_worker.captured_bundle as module
    data = dict(case[1]); data['manifest.json'] = b'{broken'
    digest = hashlib.sha256(data['manifest.json']).hexdigest()
    with pytest.raises(CapturedBundleRefused, match='malformed_json'):
        verify(case, data, digest=digest)
    monkeypatch.setattr(module, 'MAX_FILE', 1)
    with pytest.raises(CapturedBundleRefused, match='capture_bounds'):
        verify(case)
    monkeypatch.setattr(module, 'MAX_FILE', 64 * 1024 * 1024)
    monkeypatch.setattr(module, 'MAX_TOTAL', 1)
    with pytest.raises(CapturedBundleRefused, match='capture_bounds'):
        verify(case)
