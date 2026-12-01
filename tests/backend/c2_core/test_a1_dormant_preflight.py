"""Real migrated C2 lifecycle rows, synthetic IPC; no publication."""
import hashlib
import pytest
from sqlalchemy import select, func
from backend.app.term1.models import AssessmentSnapshot, InferenceAttempt, InferenceResult
from backend.app.term1.tx import read_transaction
from backend.app.term1.errors import ApiError
from backend.app.term1_c2.dormant_preflight import validate_candidate
from backend.app.term1_c2 import proposed_response as p
from tests.backend.c2_core.test_c2_lifecycle import _start_running_attempt
from tests.backend.term1_c2.test_proposed_response import example
from backend.app.term1_c2.worker_client import BINDING_FIELDS


def prepare(app, created):
    req, resp, hashes, _ = example()
    with read_transaction(app.state.database) as session:
        snap = session.get(AssessmentSnapshot, created['snapshot_id'])
        attempt = session.get(InferenceAttempt, created['attempt_id'])
        req.update(assessment_id=created['assessment_id'], attempt_id=attempt.attempt_id, generation=attempt.generation,
            fence_token=attempt.fence_token, worker_id=attempt.worker_id, snapshot_id=snap.snapshot_id,
            snapshot_sha256=snap.snapshot_sha256, panel_id=snap.panel_id, panel_version=snap.panel_version,
            panel_contract_sha256=snap.panel_contract_sha256, source_kind=snap.source_kind,
            source_contract_version=snap.source_contract_version,
            inputs=snap.snapshot_json['inputs'], units=snap.snapshot_json['units'], missing_reasons=snap.snapshot_json['missing_reasons'])
    resp.update({k:req[k] for k in BINDING_FIELDS})
    stored = {k:req[k] for k in BINDING_FIELDS if k not in ('worker_id','fence_token')}
    stored.update({k:resp[k] for k in p.IDENTITY}); stored.update({k:resp[k] for k in p.SCORES})
    stored.update({v:resp[k] for k,v in p.RENAMED.items()}); stored['lime_status'] = resp['lime_status']
    stored.update({v:hashes[k] for k,v in p.SIBLINGS.items()})
    resp['result_sha256'] = hashlib.sha256(p.canonical(stored)).hexdigest()
    return req, resp, hashes


def test_real_rows_preflight_and_fence(monkeypatch, app, client):
    _, created = _start_running_attempt(monkeypatch, app, client)
    monkeypatch.undo()
    req, resp, hashes = prepare(app, created)
    with read_transaction(app.state.database) as session:
        out = validate_candidate(session, clock=app.state.term1.clock, request=req, response_bytes=p.canonical(resp),
                                 trusted_sibling_sha256s=hashes, trusted_calibration=resp['calibration_meta'])
        assert out['snapshot_id'] == created['snapshot_id']
        assert session.scalar(select(func.count()).select_from(InferenceResult)) == 0
    req['fence_token'] = 'f' * 64
    with read_transaction(app.state.database) as session, pytest.raises(ApiError):
        validate_candidate(session, clock=app.state.term1.clock, request=req, response_bytes=p.canonical(resp),
                           trusted_sibling_sha256s=hashes, trusted_calibration=resp['calibration_meta'])


def test_real_rows_reject_revoked_consent(monkeypatch, app, client):
    import uuid
    from tests.backend.c2_core.conftest import both
    seeded, created = _start_running_attempt(monkeypatch, app, client)
    monkeypatch.undo()
    req, resp, hashes = prepare(app, created)
    revoke = client.post('/v1/me/consent/synthetic-demo/revoke', headers=both(seeded['token'], f'revoke-{uuid.uuid4()}'),
                         json={'reason_code':'patient_revoked_demo'})
    assert revoke.status_code == 200
    with read_transaction(app.state.database) as session, pytest.raises(ValueError, match='authorization_withdrawn'):
        validate_candidate(session, clock=app.state.term1.clock, request=req, response_bytes=p.canonical(resp),
                           trusted_sibling_sha256s=hashes, trusted_calibration=resp['calibration_meta'])


def test_real_rows_reject_expired_lease_and_snapshot_substitution(monkeypatch, app, client, clock):
    _, created = _start_running_attempt(monkeypatch, app, client)
    monkeypatch.undo()
    req, resp, hashes = prepare(app, created)
    altered = dict(req, inputs=dict(req['inputs'], age=99))
    with read_transaction(app.state.database) as session, pytest.raises(ValueError, match='snapshot_input_mismatch'):
        validate_candidate(session, clock=app.state.term1.clock, request=altered, response_bytes=p.canonical(resp),
                           trusted_sibling_sha256s=hashes, trusted_calibration=resp['calibration_meta'])
    clock.advance(seconds=300)
    with read_transaction(app.state.database) as session, pytest.raises(ApiError):
        validate_candidate(session, clock=app.state.term1.clock, request=req, response_bytes=p.canonical(resp),
                           trusted_sibling_sha256s=hashes, trusted_calibration=resp['calibration_meta'])
