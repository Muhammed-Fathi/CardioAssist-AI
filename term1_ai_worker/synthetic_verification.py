"""Bounded synthetic-only numerical verification, not connected to admission.

Called only after a separately authorized trusted-admission gate. No caller
records, artifact paths, DB writes, or output publication are accepted here.
"""
from __future__ import annotations

from term1_ai_worker.independent_checks import verify_numerics


def _fixtures():
    common = {'synthetic': True, 'panel_id': 'da_a2_resting_v1'}
    return (
        {**common, 'features': {'age': 52, 'sex': 1, 'cp': 3, 'trestbps': 130, 'restecg': 0}, 'units': {'age': 'years', 'trestbps': 'mmHg'}, 'missing_reasons': {}},
        {**common, 'features': {'age': 63, 'sex': 0, 'cp': 2, 'trestbps': 142, 'restecg': 1}, 'units': {'age': 'years', 'trestbps': 'mmHg'}, 'missing_reasons': {}},
        {**common, 'features': {'age': 52, 'sex': 1, 'cp': 3, 'trestbps': None, 'restecg': 0}, 'units': {'age': 'years'}, 'missing_reasons': {'trestbps': 'not_measured'}},
        {**common, 'features': {'age': 52, 'sex': 1, 'cp': 3, 'trestbps': 130, 'restecg': None}, 'units': {'age': 'years', 'trestbps': 'mmHg'}, 'missing_reasons': {'restecg': 'not_available_at_time'}},
    )


def verify_fixed_synthetic_fixtures(predictor):
    """Return only aggregate verification verdicts, not model or background data."""
    from ai.diagnostic_inference import verify_diagnostic_result
    from ai.lime_explainability import LimeConfig
    from ai.lime_quality import LimeQualityPolicy
    from ai.panels import validate_clinical_record

    policy = LimeQualityPolicy()
    config = LimeConfig()
    outcomes = []
    for payload in _fixtures():
        validated = validate_clinical_record(payload, predictor.panel, require_synthetic=True)
        if validated.missing_fields_with_reason:
            outcomes.append({'status': 'ABSTAINED_OPTIONAL_FIELD_MISSING'})
            continue
        first = predictor.predict_research_only(payload, lime_config=config, lime_quality_policy=policy)
        second = predictor.predict_research_only(payload, lime_config=config, lime_quality_policy=policy)
        for result in (first, second):
            if (dict(result.verified_artifact_hashes) != dict(predictor._descriptor.verified_files)
                    or result.serving_eligibility != 'RESEARCH_ONLY'
                    or result.clinical_use_authorized is not False
                    or result.approved_for_serving is not False):
                raise ValueError('result_identity_or_eligibility_mismatch')
        diagnostic = verify_diagnostic_result(result=first, reference=second, calibrator=predictor._calibrator,
            lime_requested=True, lime_policy=policy, require_acceptable_lime_quality=False)
        numerical = verify_numerics(predictor=predictor, payload=payload, result=first)
        if first.explanation.to_dict() != second.explanation.to_dict() or first.lime_explanation.state_sha256 != second.lime_explanation.state_sha256:
            raise ValueError('explanations_not_repeatable')
        trusted = diagnostic['lime_weights_trusted']
        if not trusted and diagnostic['lime']['feature_weights'] is not None:
            raise ValueError('lime_withholding_failed')
        outcomes.append({'status': 'VERIFIED', 'coalitions_evaluated': numerical['coalitions_evaluated'],
            'max_abs_discrepancy': numerical['max_abs_discrepancy'], 'repeatable': True,
            'lime_status': diagnostic['lime']['status'] if trusted else 'WITHHELD_QUALITY_NOT_MET'})
    return {'fixture_count': len(outcomes), 'fixtures': outcomes}
