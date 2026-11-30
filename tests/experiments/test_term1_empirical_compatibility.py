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
