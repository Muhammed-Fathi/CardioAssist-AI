"""Synthetic mocks only: no private artifacts or real identity verification."""
from unittest.mock import Mock
import pytest

from backend.app.term1_c2 import verify_local_bundle as cli


@pytest.fixture
def operator_config(tmp_path):
    root = tmp_path / 'trusted'
    bundle = root / 'fixture'
    keys = tmp_path / 'keys'
    root.mkdir(mode=0o700)
    bundle.mkdir(mode=0o700)
    keys.mkdir(mode=0o700)
    key = keys / 'fake.key'
    key.write_bytes(b'T' * 32)
    key.chmod(0o600)
    return {'CARDIOASSIST_LOCAL_TRUSTED_ROOT':str(root), 'CARDIOASSIST_LOCAL_BUNDLE_DIR':str(bundle),
            'CARDIOASSIST_LOCAL_HMAC_KEY_PATH':str(key)}


def test_authenticated_test_double_still_refuses_before_deserialization(operator_config, monkeypatch):
    import ai.packaging
    import ai.diagnostic_inference
    import ai.inference
    descriptor = object()
    verify = Mock(return_value=descriptor)
    identity = Mock()
    load = Mock(side_effect=AssertionError('must not deserialize'))
    monkeypatch.setattr(ai.packaging, 'verify_trusted_local_bundle', verify)
    monkeypatch.setattr(ai.diagnostic_inference, 'verify_accepted_bundle_identity', identity)
    monkeypatch.setattr(ai.inference.ResearchCadPredictor, 'from_verified_bundle', load)
    with pytest.raises(cli.Refusal, match='producer_compatibility_unproven'):
        cli.check_admission(operator_config)
    verify.assert_called_once()
    identity.assert_called_once()
    load.assert_not_called()


def test_missing_key_does_not_create_key_or_load(operator_config, monkeypatch):
    import ai.packaging
    from pathlib import Path
    key = Path(operator_config['CARDIOASSIST_LOCAL_HMAC_KEY_PATH'])
    key.unlink()
    verify = Mock(side_effect=AssertionError('must not access artifact'))
    monkeypatch.setattr(ai.packaging, 'verify_trusted_local_bundle', verify)
    with pytest.raises(cli.Refusal, match='signing_key_missing_or_unsafe'):
        cli.check_admission(operator_config)
    assert not key.exists()
    verify.assert_not_called()


def test_verifier_failure_never_loads(operator_config, monkeypatch):
    import ai.packaging
    import ai.inference
    monkeypatch.setattr(ai.packaging, 'verify_trusted_local_bundle', Mock(side_effect=ValueError('simulated tamper')))
    load = Mock(side_effect=AssertionError('must not deserialize'))
    monkeypatch.setattr(ai.inference.ResearchCadPredictor, 'from_verified_bundle', load)
    with pytest.raises(ValueError, match='simulated tamper'):
        cli.check_admission(operator_config)
    load.assert_not_called()


def test_no_caller_arguments(capsys):
    assert cli.main(['--bundle', '/ignored']) == 2
    assert 'arguments_not_permitted' in capsys.readouterr().out


def test_real_verifier_rejects_empty_synthetic_bundle_before_deserialization(operator_config, monkeypatch):
    import ai.inference
    from ai.errors import BundleIntegrityError
    load = Mock(side_effect=AssertionError('must not deserialize'))
    monkeypatch.setattr(ai.inference.ResearchCadPredictor, 'from_verified_bundle', load)
    with pytest.raises(BundleIntegrityError):
        cli.check_admission(operator_config)
    load.assert_not_called()


def test_symlinked_trusted_root_refused(operator_config, tmp_path):
    from pathlib import Path
    link = tmp_path / 'root_link'
    try:
        link.symlink_to(Path(operator_config['CARDIOASSIST_LOCAL_TRUSTED_ROOT']), target_is_directory=True)
    except OSError:
        pytest.skip('symlink unavailable')
    operator_config['CARDIOASSIST_LOCAL_TRUSTED_ROOT'] = str(link)
    with pytest.raises(cli.Refusal, match='operator_path_invalid'):
        cli.check_admission(operator_config)


def test_synthetic_quarantine_refuses_before_deserialization(operator_config, monkeypatch):
    import ai.inference
    from ai.errors import BundleIntegrityError
    from pathlib import Path
    marker = Path(operator_config['CARDIOASSIST_LOCAL_BUNDLE_DIR']) / 'QUARANTINED_DO_NOT_TRUST.json'
    marker.write_text('{}')
    load = Mock(side_effect=AssertionError('must not deserialize'))
    monkeypatch.setattr(ai.inference.ResearchCadPredictor, 'from_verified_bundle', load)
    with pytest.raises(BundleIntegrityError) as failure:
        cli.check_admission(operator_config)
    assert failure.value.code == 'bundle_quarantined_not_accepted'
    load.assert_not_called()


def test_identity_mismatch_refuses_before_deserialization(operator_config, monkeypatch):
    import ai.packaging
    import ai.diagnostic_inference
    import ai.inference
    monkeypatch.setattr(ai.packaging, 'verify_trusted_local_bundle', Mock(return_value=object()))
    monkeypatch.setattr(ai.diagnostic_inference, 'verify_accepted_bundle_identity', Mock(side_effect=ValueError('synthetic identity mismatch')))
    load = Mock(side_effect=AssertionError('must not deserialize'))
    monkeypatch.setattr(ai.inference.ResearchCadPredictor, 'from_verified_bundle', load)
    with pytest.raises(ValueError, match='identity mismatch'):
        cli.check_admission(operator_config)
    load.assert_not_called()
