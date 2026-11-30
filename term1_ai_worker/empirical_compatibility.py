"""Synthetic-only preview of a proposed empirical A2 alternative; not admission.

A runtime pass cannot establish historical producer versions, reproducibility,
clinical validity, or authority to deserialize a historical artifact.
"""
import platform
import warnings
from importlib.metadata import version

CANDIDATE = {'python':'3.12.9', 'numpy':'1.26.4', 'scipy':'1.15.3',
             'scikit_learn':'1.6.1', 'joblib':'1.4.2', 'threadpoolctl':'3.6.0'}


def candidate_runtime():
    actual = {'python':platform.python_version(), 'numpy':version('numpy'), 'scipy':version('scipy'),
              'scikit_learn':version('scikit-learn'), 'joblib':version('joblib'), 'threadpoolctl':version('threadpoolctl')}
    if actual != CANDIDATE:
        raise ValueError('candidate_runtime_mismatch')
    return actual


def synthetic_assessment(predictor):
    """No bundle or path is accepted; not callable from operational CLI.

    A synthetic fixture descriptor is not a custody or authorization proof.
    Tests must use fabricated inputs/artifacts only.
    """
    from term1_ai_worker.synthetic_verification import verify_fixed_synthetic_fixtures
    if predictor._descriptor.manifest.get('eligibility', {}).get('synthetic_only') is not True:
        raise ValueError('synthetic_fixture_required')
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        runtime = candidate_runtime()
        checks = verify_fixed_synthetic_fixtures(predictor)
    return {'status':'SYNTHETIC_EMPIRICAL_CHECKS_PASSED', 'tested_runtime':runtime,
            'historical_producer_versions':'UNPROVEN', 'historical_reproducibility':'UNPROVEN',
            'clinical_validity':'NOT_ASSESSED', 'persistence':'NONE', 'checks':checks}


def synthetic_bundle_assessment(bundle, root, key, manifest_sha256, captured):
    """Synthetic signed bundle only; warnings are errors before deserialization.

    The underlying loader independently invokes trusted local authentication,
    verifies the supplied exact buffers and refuses non-synthetic provenance.
    This is not connected to historical admission or a production CLI.
    """
    from ai.inference import ResearchCadPredictor
    from sklearn.exceptions import InconsistentVersionWarning
    from term1_ai_worker.synthetic_verification import verify_fixed_synthetic_fixtures
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        warnings.filterwarnings('error', category=InconsistentVersionWarning)
        runtime = candidate_runtime()
        predictor = ResearchCadPredictor.from_verified_synthetic_bytes(
            bundle, trusted_local_root=root, signing_key=key,
            manifest_sha256=manifest_sha256, captured=captured)
        checks = verify_fixed_synthetic_fixtures(predictor)
    return {'status':'SYNTHETIC_EMPIRICAL_CHECKS_PASSED', 'tested_runtime':runtime,
            'historical_producer_versions':'UNPROVEN', 'historical_reproducibility':'UNPROVEN',
            'clinical_validity':'NOT_ASSESSED', 'persistence':'NONE', 'checks':checks}
