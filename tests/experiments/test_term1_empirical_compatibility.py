"""Fabricated synthetic predictor only; no historical bundle or data."""
import pytest
from term1_ai_worker import empirical_compatibility as empirical
from tests.experiments.test_term1_independent_checks import _untrained_synthetic_predictor


def test_candidate_requires_exact_all_versions(monkeypatch):
    monkeypatch.setattr(empirical.platform, 'python_version', lambda: '3.12.9')
    versions = {'numpy':'1.26.4', 'scipy':'1.15.3', 'scikit-learn':'1.6.1', 'joblib':'1.4.2', 'threadpoolctl':'3.6.0'}
    monkeypatch.setattr(empirical, 'version', lambda package: versions[package])
    assert empirical.candidate_runtime() == empirical.CANDIDATE
    versions['joblib'] = '1.4.3'
    with pytest.raises(ValueError, match='candidate_runtime_mismatch'): empirical.candidate_runtime()


def test_synthetic_assessment_and_warning_strict(monkeypatch):
    import warnings
    predictor = _untrained_synthetic_predictor()
    predictor._descriptor.manifest['eligibility'] = {'synthetic_only': True}
    monkeypatch.setattr(empirical, 'candidate_runtime', lambda: dict(empirical.CANDIDATE))
    result = empirical.synthetic_assessment(predictor)
    assert result['historical_producer_versions'] == 'UNPROVEN'
    assert result['historical_reproducibility'] == 'UNPROVEN'
    assert result['checks']['fixture_count'] == 4
    import term1_ai_worker.synthetic_verification as check
    monkeypatch.setattr(check, 'verify_fixed_synthetic_fixtures', lambda _: warnings.warn('incompatible version', UserWarning))
    with pytest.raises(UserWarning): empirical.synthetic_assessment(predictor)


def test_real_shaped_descriptor_refused_before_checks():
    predictor = _untrained_synthetic_predictor()
    predictor._descriptor.manifest['eligibility'] = {'synthetic_only': False}
    with pytest.raises(ValueError, match='synthetic_fixture_required'): empirical.synthetic_assessment(predictor)


def test_warning_strict_starts_before_synthetic_joblib_load(monkeypatch, tmp_path):
    import hashlib
    import warnings
    from sklearn.exceptions import InconsistentVersionWarning
    import ai.inference
    from ai.packaging import MANIFEST_FILENAME, REQUIRED_SIBLING_FILES
    from tests.experiments.diagnostic_fixtures import make_simulated_accepted_bundle
    # Real-shaped simulated fixtures are refused before load by the synthetic seam.
    fixture = make_simulated_accepted_bundle(tmp_path)
    data = {name:(fixture.bundle_dir/name).read_bytes() for name in (MANIFEST_FILENAME,*REQUIRED_SIBLING_FILES)}
    monkeypatch.setattr(empirical, 'candidate_runtime', lambda: dict(empirical.CANDIDATE))
    from ai.errors import BundleIntegrityError
    def warning_loader(*args, **kwargs):
        warnings.warn('incompatible synthetic model', InconsistentVersionWarning)
    monkeypatch.setattr(ai.inference.joblib, 'load', warning_loader)
    with pytest.raises(BundleIntegrityError, match='Only synthetic'):
        empirical.synthetic_bundle_assessment(fixture.bundle_dir, fixture.trusted_root, fixture.key_path.read_bytes(), hashlib.sha256(data[MANIFEST_FILENAME]).hexdigest(), data)


def test_inconsistent_warning_from_loader_cannot_be_downgraded(monkeypatch):
    import warnings
    import ai.inference
    from sklearn.exceptions import InconsistentVersionWarning
    monkeypatch.setattr(empirical, 'candidate_runtime', lambda: dict(empirical.CANDIDATE))
    def loader(*args, **kwargs):
        # A generic warning exercises the same warning-strict deserialization scope.
        warnings.warn('synthetic incompatible model', UserWarning)
    monkeypatch.setattr(ai.inference.ResearchCadPredictor, 'from_verified_synthetic_bytes', loader)
    with pytest.raises(UserWarning):
        empirical.synthetic_bundle_assessment(None, None, b'', '0'*64, {})


from tests.experiments.test_ai_cli import synthetic_bundle  # noqa: F401,E402


def test_real_synthetic_loader_inconsistent_version_warning_is_error(synthetic_bundle, monkeypatch):
    import hashlib
    import warnings
    import ai.inference
    from sklearn.exceptions import InconsistentVersionWarning
    from ai.packaging import MANIFEST_FILENAME, REQUIRED_SIBLING_FILES
    data = {name:(synthetic_bundle.bundle_dir/name).read_bytes() for name in (MANIFEST_FILENAME,*REQUIRED_SIBLING_FILES)}
    monkeypatch.setattr(empirical, 'candidate_runtime', lambda: dict(empirical.CANDIDATE))
    def loader(*args, **kwargs):
        warnings.warn(InconsistentVersionWarning(estimator_name='synthetic', current_sklearn_version='1.6.1', original_sklearn_version='0.0.0'))
    monkeypatch.setattr(ai.inference.joblib, 'load', loader)
    with pytest.raises(InconsistentVersionWarning):
        empirical.synthetic_bundle_assessment(synthetic_bundle.bundle_dir, synthetic_bundle.trusted_root,
           synthetic_bundle.signing_key, hashlib.sha256(data[MANIFEST_FILENAME]).hexdigest(), data)
