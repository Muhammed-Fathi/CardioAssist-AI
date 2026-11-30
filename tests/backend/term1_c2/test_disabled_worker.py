"""Disabled worker uses synthetic IPC payloads; it never reads artifacts."""
import http.client
import json
import threading
import unittest
from unittest.mock import patch

from backend.app.term1_c2.worker import DisabledWorkerServer, PANEL_HASH, validate_request, verify_sanitized_env

TOKEN = 'a' * 64


def payload():
    return {'assessment_id':'12345678-1234-4234-8234-123456789abc', 'attempt_id':'12345678-1234-4234-8234-123456789abd',
            'generation':0, 'fence_token':'b'*64, 'worker_id':'worker_1', 'snapshot_sha256':'c'*64,
            'panel_id':'da_a2_resting_v1','panel_version':'1.0.0','panel_contract_sha256':PANEL_HASH,
            'source_contract_version':'term1.c2.intake/v1','source_kind':'synthetic_demo_patient_manual',
            'inputs':{'age':52,'sex':1,'cp':3,'trestbps':130,'restecg':0},
            'units':{'age':'years','trestbps':'mmHg'},'missing_reasons':{},'lime_seed':12}


class DisabledWorkerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = DisabledWorkerServer(0, TOKEN)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def post(self, body, token=TOKEN, extra=None, path='/internal/ai/v1/infer'):
        conn = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=3)
        headers = {'Authorization': 'Bearer '+token, 'Content-Type':'application/json'}
        headers.update(extra or {})
        conn.request('POST', path, body=body, headers=headers)
        response = conn.getresponse()
        result = response.status, json.loads(response.read())
        conn.close()
        return result

    def test_valid_authenticated_request_is_disabled_without_files(self):
        with patch('builtins.open', side_effect=AssertionError('file access')):
            status, result = self.post(json.dumps(payload()))
        self.assertEqual((status, result), (503, {'code':'real_ai_not_authorized'}))

    def test_auth_path_origin_and_size_refusal(self):
        raw = json.dumps(payload())
        self.assertEqual(self.post(raw, token='b'*64)[0], 401)
        self.assertEqual(self.post(raw, path='/wrong')[0], 404)
        self.assertEqual(self.post(raw, extra={'Origin':'https://example.com'})[0], 400)
        self.assertEqual(self.post('x'*16385)[0], 413)

    def test_strict_schema_and_duplicates(self):
        doc = payload()
        doc['patient_id'] = 'not-allowed'
        self.assertEqual(self.post(json.dumps(doc))[0], 400)
        self.assertEqual(self.post('{"generation":0,"generation":1}')[0], 400)
        doc = payload()
        doc['inputs']['age'] = float('nan')
        self.assertEqual(self.post(json.dumps(doc))[0], 400)
        doc = payload()
        doc['snapshot_sha256'] = '0'*63
        self.assertEqual(self.post(json.dumps(doc))[0], 400)

    def test_missingness_and_token_validation(self):
        doc = payload()
        doc['inputs']['trestbps'] = None
        doc['units'].pop('trestbps')
        doc['missing_reasons']['trestbps'] = 'not_measured'
        self.assertEqual(validate_request(json.dumps(doc).encode()), doc)
        doc['missing_reasons'].clear()
        with self.assertRaises(ValueError):
            validate_request(json.dumps(doc).encode())
        with self.assertRaises(ValueError):
            DisabledWorkerServer(0, 'short')


class WorkerEnvironmentTests(unittest.TestCase):
    def test_rejects_backend_or_ocr_secrets(self):
        verify_sanitized_env({'PATH': '/bin', 'CARDIOASSIST_AI_IPC_TOKEN': TOKEN})
        with self.assertRaises(ValueError):
            verify_sanitized_env({'CARDIOASSIST_IDENTITY_MATCH_KEY': 'secret'})
        with self.assertRaises(ValueError):
            verify_sanitized_env({'CARDIOASSIST_PRIVATE_DOC_DIR': '/private'})
