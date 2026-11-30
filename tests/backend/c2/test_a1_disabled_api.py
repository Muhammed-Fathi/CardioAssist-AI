"""Real synthetic API denial probe: no AI dispatch or inference publication."""
import socket
import uuid
from unittest.mock import patch

from sqlalchemy import text

from backend.app.term1.tx import read_transaction
from backend.app.term1_c2.worker_client import DisabledWorkerClient
from term1_ai_worker import verify_local_bundle as local_verifier
from tests.backend.c2.test_c2_assessment_binding_integration import _manual_submission
from tests.backend.c2_core.conftest import both


def test_s1_s2_s3_disabled_no_network_or_result(client, patient, c2_app):
    token, body, _ = _manual_submission(client, patient)
    key = f'disabled-{uuid.uuid4()}'
    with patch.object(socket, 'create_connection', side_effect=AssertionError('AI network dispatch')), \
         patch.object(DisabledWorkerClient, 'probe', side_effect=AssertionError('worker probe')), \
         patch.object(local_verifier, 'check_admission', side_effect=AssertionError('artifact admission')), \
         patch.object(local_verifier, '_read_key', side_effect=AssertionError('private key read')):
        first = client.post('/v1/assessments', headers=both(token, key), json=body)
        assert first.status_code == 201, first.text
        output = first.json()
        assert output['status'] == 'INFERENCE_UNAVAILABLE'
        assert output['reason_code'] == 'real_ai_not_authorized'
        replay = client.post('/v1/assessments', headers=both(token, key), json=body)
        assert replay.status_code == 201
        assert replay.json()['assessment_id'] == output['assessment_id']
        detail = client.get('/v1/assessments/' + output['assessment_id'], headers={'Authorization': f'Bearer {token}'})
        assert detail.status_code == 200
        assert detail.json()['research_output'] is None
        doctor_token = patient['doctor']['token']
        doctor_detail = client.get('/v1/assessments/' + output['assessment_id'], headers={'Authorization': f'Bearer {doctor_token}'})
        assert doctor_detail.status_code == 200
        assert doctor_detail.json()['research_output'] is None
        ocr_body = dict(body, input_mode='ocr_confirmed')
        ocr = client.post('/v1/assessments', headers=both(token, f'ocr-{uuid.uuid4()}'), json=ocr_body)
        assert ocr.status_code == 403 and ocr.json()['error']['code'] == 'ocr_inference_not_authorized'
        history = client.get('/v1/me/assessments', headers={'Authorization': f'Bearer {token}'})
        assert history.status_code == 200
        assert all('research_output' not in item for item in history.json()['items'])
        revoke = client.post('/v1/me/consent/synthetic-demo/revoke', headers=both(token, f'revoke-{uuid.uuid4()}'),
                             json={'reason_code': 'patient_revoked_demo'})
        assert revoke.status_code == 200
        denied = client.post('/v1/assessments', headers=both(token, f'after-revoke-{uuid.uuid4()}'), json=body)
        assert denied.status_code == 403 and denied.json()['error']['code'] == 'consent_required'

    with read_transaction(c2_app.state.database) as session:
        assert session.execute(text('SELECT COUNT(*) FROM inference_result')).scalar_one() == 0
        assert session.execute(text('SELECT COUNT(*) FROM inference_attempt')).scalar_one() == 1
