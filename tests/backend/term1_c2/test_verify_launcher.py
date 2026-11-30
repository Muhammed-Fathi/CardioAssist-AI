"""Launcher passes only operator configuration, never backend secrets or paths as args."""
import unittest
from unittest.mock import patch

from backend.app.term1_c2 import verify_local_bundle


class LauncherTests(unittest.TestCase):
    def test_no_arguments_and_minimal_environment(self):
        captured = {}
        def execve(executable, args, environ):
            captured.update(executable=executable, args=args, environ=environ)
            raise OSError('test stop')
        with patch.object(verify_local_bundle.sys, 'argv', ['verify_local_bundle']), \
             patch.dict(verify_local_bundle.os.environ, {'CARDIOASSIST_LOCAL_TRUSTED_ROOT': '/trusted', 'BACKEND_SECRET': 'secret'}, clear=True), \
             patch.object(verify_local_bundle.os, 'execve', side_effect=execve):
            self.assertEqual(verify_local_bundle.main(), 1)
        self.assertEqual(captured['args'][1:], ['-m', 'term1_ai_worker.verify_local_bundle'])
        self.assertEqual(captured['environ'], {'CARDIOASSIST_LOCAL_TRUSTED_ROOT': '/trusted'})

    def test_caller_arguments_never_reach_worker(self):
        with patch.object(verify_local_bundle.sys, 'argv', ['verify_local_bundle', '--bundle', '/private']), \
             patch.object(verify_local_bundle.os, 'execve', side_effect=AssertionError('unexpected execution')):
            self.assertEqual(verify_local_bundle.main(), 2)
