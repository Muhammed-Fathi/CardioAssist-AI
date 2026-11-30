"""Synthetic mocks only: no private artifacts or real identity verification."""
from unittest.mock import Mock
import pytest

from term1_ai_worker import verify_local_bundle as cli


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
    monkeypatch.setattr(cli, '_verify_panel_version', Mock())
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


def test_full_pipeline_on_simulated_synthetic_bundle_only(tmp_path, monkeypatch):
    """Real packager/loader/predictor; only test-local identity and evidence differ."""
    import platform
    from importlib.metadata import version
    from tests.experiments.diagnostic_fixtures import make_simulated_accepted_bundle
    from ai.diagnostic_scope import RATIFIED_DIAGNOSTIC_INFERENCE_SCOPES

    fixture = make_simulated_accepted_bundle(tmp_path)
    config = {'CARDIOASSIST_LOCAL_TRUSTED_ROOT': str(fixture.trusted_root),
              'CARDIOASSIST_LOCAL_BUNDLE_DIR': str(fixture.bundle_dir),
              'CARDIOASSIST_LOCAL_HMAC_KEY_PATH': str(fixture.key_path)}
    identity = dict(RATIFIED_DIAGNOSTIC_INFERENCE_SCOPES[cli.SCOPE])
    identity['expected_manifest_sha256'] = fixture.manifest_sha256
    monkeypatch.setitem(RATIFIED_DIAGNOSTIC_INFERENCE_SCOPES, cli.SCOPE, identity)
    versions = {'python': platform.python_version(), 'numpy': version('numpy'), 'scipy': version('scipy'),
                'scikit_learn': version('scikit-learn'), 'joblib': version('joblib'),
                'threadpoolctl': version('threadpoolctl')}
    # Explicit test-only evidence double: cannot authorize any real artifact.
    monkeypatch.setattr(cli, '_producer_evidence', lambda descriptor: versions)
    monkeypatch.setattr(cli, '_require_deserialization_custody', lambda: None)  # synthetic test only
    import sqlite3
    monkeypatch.setattr(sqlite3, 'connect', Mock(side_effect=AssertionError('runtime database access')))
    report = cli.run_verification(config)
    assert report['status'] == 'VERIFIED_SYNTHETIC_FIXTURES'
    assert report['synthetic_verification']['fixture_count'] == 4
    assert [x['status'] for x in report['synthetic_verification']['fixtures']] == [
        'VERIFIED', 'VERIFIED', 'ABSTAINED_OPTIONAL_FIELD_MISSING', 'ABSTAINED_OPTIONAL_FIELD_MISSING']
    assert str(fixture.root) not in str(report)


def test_incompatible_synthetic_evidence_refused_before_loader(monkeypatch):
    import platform
    from importlib.metadata import version
    values = {'python': platform.python_version(), 'numpy': version('numpy'), 'scipy': version('scipy'),
              'scikit_learn': version('scikit-learn'), 'joblib': '0.0.0', 'threadpoolctl': version('threadpoolctl')}
    with pytest.raises(cli.Refusal, match='producer_version_mismatch'):
        cli._verify_runtime_compatibility(values)


def test_wrong_panel_version_refused():
    from types import SimpleNamespace
    descriptor = SimpleNamespace(panel=SimpleNamespace(panel_id='da_a2_resting_v1', panel_version='1.0.0'),
        manifest={'panel_contract': {'panel_version': 'wrong'}})
    with pytest.raises(cli.Refusal, match='panel_version_mismatch'):
        cli._verify_panel_version(descriptor)


def test_predictor_rechecks_identity_before_joblib_load(monkeypatch, tmp_path):
    import ai.inference
    import ai.diagnostic_inference
    import joblib
    descriptor = object()
    monkeypatch.setattr(cli, '_require_deserialization_custody', lambda: None)  # synthetic test only
    original = Mock(return_value=descriptor)
    monkeypatch.setattr(ai.inference, 'verify_trusted_local_bundle', original)
    monkeypatch.setattr(ai.diagnostic_inference, 'verify_accepted_bundle_identity', Mock(side_effect=ValueError('changed identity')))
    loader = Mock(side_effect=AssertionError('deserialization must not happen'))
    monkeypatch.setattr(joblib, 'load', loader)
    admitted = cli.AdmittedBundle(tmp_path / 'bundle', tmp_path, b'k' * 32, object(), descriptor, {})
    with pytest.raises(ValueError, match='changed identity'):
        cli._construct_predictor(admitted)
    loader.assert_not_called()
    assert ai.inference.verify_trusted_local_bundle is original


def test_signing_key_is_not_in_admission_repr(tmp_path):
    key = b'INVENTED_TEST_SECRET_SHOULD_NOT_APPEAR'
    admitted = cli.AdmittedBundle(tmp_path / 'bundle', tmp_path, key, object(), object(), {})
    assert key.decode() not in repr(admitted)


def test_predictor_identity_substitution_refused_before_fixtures(monkeypatch, tmp_path):
    from types import SimpleNamespace
    identity = SimpleNamespace(expected_model_id='expected', expected_model_version='v',
        expected_protocol_id='p', expected_execution_profile='e', expected_model_family='f', expected_panel_id='panel')
    descriptor = SimpleNamespace(verified_files={})
    admitted = cli.AdmittedBundle(tmp_path, tmp_path, b'x'*32, identity, descriptor, {})
    predictor = SimpleNamespace(model_id='substituted')
    monkeypatch.setattr(cli, 'check_admission', lambda _: admitted)
    monkeypatch.setattr(cli, '_require_deserialization_custody', lambda: None)  # synthetic test only
    monkeypatch.setattr(cli, '_construct_predictor', lambda _: predictor)
    with pytest.raises(cli.Refusal, match='predictor_identity_mismatch'):
        cli.run_verification({})


def test_second_closed_gate_refuses_even_if_admission_is_stubbed(monkeypatch):
    monkeypatch.setattr(cli, 'check_admission', lambda _: object())
    with pytest.raises(cli.Refusal, match='deserialization_custody_unproven'):
        cli._construct_predictor(object())
