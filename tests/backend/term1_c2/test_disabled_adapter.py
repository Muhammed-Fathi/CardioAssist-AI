import socket
import unittest
from unittest.mock import patch

from backend.app.term1_c2.disabled_adapter import AiNotAuthorized, DisabledAiAdapter


class DisabledAdapterTests(unittest.TestCase):
    def test_refusal_does_not_touch_network_or_files(self):
        with patch('builtins.open', side_effect=AssertionError('file access')), patch.object(socket, 'socket', side_effect=AssertionError('network access')):
            with self.assertRaisesRegex(AiNotAuthorized, 'real_ai_not_authorized'):
                DisabledAiAdapter().infer({'patient_id': 'must not inspect'})
