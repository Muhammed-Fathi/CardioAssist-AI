"""Read-only synthetic completion preflight. No activation or publication path.

This experimental component cannot authorize a result. It has no startup/HTTP
integration and intentionally does not drop the unconditional insert barrier.
A future separately reviewed caller must hold a SQLite write lock, enforce an
approved signed grant/freshness and repeat all checks inside one transaction.
"""
from sqlalchemy import select
from backend.app.term1 import inference_lifecycle
from backend.app.term1.assessments import snapshot_digest
from backend.app.term1.models import AssessmentSnapshot
from .proposed_response import validate_synthetic_response


def validate_candidate(session, *, clock, request, response_bytes, trusted_sibling_sha256s, trusted_calibration):
    """Validate synthetic response against actual current C2 lifecycle rows; no writes."""
    attempt, assessment = inference_lifecycle._fenced(session, clock=clock,
        attempt_id=request['attempt_id'], worker_id=request['worker_id'], fence_token=request['fence_token'])
    if not inference_lifecycle._authorization_is_active(session, assessment):
        raise ValueError('authorization_withdrawn')
    snapshot = session.execute(select(AssessmentSnapshot).where(
        AssessmentSnapshot.snapshot_id == assessment.snapshot_id)).scalar_one_or_none()
    if snapshot is None or snapshot_digest(snapshot.snapshot_json) != snapshot.snapshot_sha256:
        raise ValueError('snapshot_invalid')
    expected = {'assessment_id': assessment.assessment_id, 'attempt_id': attempt.attempt_id,
        'generation': attempt.generation, 'snapshot_id': snapshot.snapshot_id,
        'snapshot_sha256': snapshot.snapshot_sha256, 'panel_id': snapshot.panel_id,
        'panel_version': snapshot.panel_version, 'panel_contract_sha256': snapshot.panel_contract_sha256,
        'source_kind': snapshot.source_kind, 'source_contract_version': snapshot.source_contract_version}
    if any(type(request.get(k)) is not type(v) or request.get(k) != v for k,v in expected.items()):
        raise ValueError('binding_mismatch')
    env = snapshot.snapshot_json
    if any(request.get(k) != env.get(k) for k in ('inputs','units','missing_reasons')):
        raise ValueError('snapshot_input_mismatch')
    return validate_synthetic_response(request, response_bytes, trusted_sibling_sha256s=trusted_sibling_sha256s,
                                       trusted_calibration=trusted_calibration)
