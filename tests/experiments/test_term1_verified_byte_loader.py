"""Synthetic signed bundles only; original historical artifacts are never used."""
import hashlib
import io
from unittest.mock import patch
import pytest
import ai.inference as inference
from ai.errors import BundleIntegrityError
from ai.packaging import MANIFEST_FILENAME, REQUIRED_SIBLING_FILES
from tests.experiments.test_ai_cli import synthetic_bundle  # noqa: F401


def captured(fixture):
    return {name:(fixture.bundle_dir / name).read_bytes() for name in (MANIFEST_FILENAME, *REQUIRED_SIBLING_FILES)}


def load(fixture, data, *, digest=None, key=None):
    return inference.ResearchCadPredictor.from_verified_synthetic_bytes(
        fixture.bundle_dir, trusted_local_root=fixture.trusted_root,
        signing_key=fixture.signing_key if key is None else key,
        manifest_sha256=digest or hashlib.sha256(data[MANIFEST_FILENAME]).hexdigest(), captured=data)


def test_verified_bytes_use_memory_and_shared_predictor(synthetic_bundle):
    data = captured(synthetic_bundle)
    original = inference.joblib.load
    def require_buffer(source):
        assert isinstance(source, io.BytesIO)
        assert source.getvalue() == data['model.joblib']
        return original(source)
    with patch.object(inference.joblib, 'load', side_effect=require_buffer) as spy:
        predictor = load(synthetic_bundle, data)
    assert spy.call_count == 1
    assert predictor.model_id == synthetic_bundle.descriptor.manifest['model']['model_id']


@pytest.mark.parametrize('name', (MANIFEST_FILENAME, *REQUIRED_SIBLING_FILES))
def test_each_substituted_buffer_refuses_before_load(synthetic_bundle, name):
    data = captured(synthetic_bundle)
    digest = hashlib.sha256(data[MANIFEST_FILENAME]).hexdigest()
    data[name] += b'changed'
    with patch.object(inference.joblib, 'load', side_effect=AssertionError('unverified load')) as spy:
        with pytest.raises(BundleIntegrityError): load(synthetic_bundle, data, digest=digest)
        spy.assert_not_called()


def test_bad_key_bad_inventory_and_mutable_buffer_refused(synthetic_bundle):
    data = captured(synthetic_bundle)
    with patch.object(inference.joblib, 'load', side_effect=AssertionError('unverified load')) as spy:
        with pytest.raises(BundleIntegrityError): load(synthetic_bundle, data, key=b'bad-key'*8)
        bad = dict(data); bad.pop('protocol.md')
        with pytest.raises(BundleIntegrityError): load(synthetic_bundle, bad)
        bad = dict(data); bad['model.joblib'] = bytearray(bad['model.joblib'])
        with pytest.raises(BundleIntegrityError): load(synthetic_bundle, bad)
        spy.assert_not_called()


def test_snapshot_mapping_before_concurrent_substitution(synthetic_bundle, monkeypatch):
    data = captured(synthetic_bundle)
    expected = data['model.joblib']
    actual_verifier = inference.verify_trusted_local_bundle
    def race(*args, **kwargs):
        descriptor = actual_verifier(*args, **kwargs)
        data['model.joblib'] = b'untrusted replacement'
        return descriptor
    monkeypatch.setattr(inference, 'verify_trusted_local_bundle', race)
    original = inference.joblib.load
    def inspect(source):
        assert source.getvalue() == expected
        return original(source)
    with patch.object(inference.joblib, 'load', side_effect=inspect):
        load(synthetic_bundle, data)


def test_real_shaped_manifest_is_refused_before_load(tmp_path):
    from tests.experiments.diagnostic_fixtures import make_simulated_accepted_bundle
    fixture = make_simulated_accepted_bundle(tmp_path)
    data = captured(fixture)
    with patch.object(inference.joblib, 'load', side_effect=AssertionError('real load')) as spy:
        with pytest.raises(BundleIntegrityError, match='Only synthetic'):
            load(fixture, data, key=fixture.key_path.read_bytes())
        spy.assert_not_called()
