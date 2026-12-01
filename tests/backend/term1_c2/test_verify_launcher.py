"""Launcher passes only operator configuration, never backend secrets or paths as args."""
import unittest
from unittest.mock import patch
from pathlib import Path

from backend.app.term1_c2 import verify_local_bundle


class LauncherTests(unittest.TestCase):
    def test_no_arguments_and_minimal_environment(self):
        captured = {}
        def execve(executable, args, environ):
            captured.update(executable=executable, args=args, environ=environ)
            raise OSError('test stop')
        with patch.object(verify_local_bundle.sys, 'argv', ['verify_local_bundle']), \
             patch.dict(verify_local_bundle.os.environ, {'CARDIOASSIST_LOCAL_TRUSTED_ROOT': '/trusted', 'BACKEND_SECRET': 'secret'}, clear=True), \
             patch.object(verify_local_bundle, '_anchored_interpreter', return_value=(Path('/repo'), Path('/repo/.venv-ai-worker/bin/python'))), \
             patch.object(verify_local_bundle.os, 'chdir'), \
             patch.object(verify_local_bundle.os, 'execve', side_effect=execve):
            self.assertEqual(verify_local_bundle.main(), 1)
        self.assertEqual(captured['args'][1:3], ['-I', '-c'])
        self.assertIn('/repo', captured['args'][3])
        self.assertIn('term1_ai_worker.verify_local_bundle', captured['args'][3])
        self.assertEqual(captured['environ'], {'CARDIOASSIST_LOCAL_TRUSTED_ROOT': '/trusted'})

    def test_caller_arguments_never_reach_worker(self):
        with patch.object(verify_local_bundle.sys, 'argv', ['verify_local_bundle', '--bundle', '/private']), \
             patch.object(verify_local_bundle.os, 'execve', side_effect=AssertionError('unexpected execution')):
            self.assertEqual(verify_local_bundle.main(), 2)

    def test_wrong_environment_is_refused(self):
        with patch.object(verify_local_bundle.sys, 'argv', ['verify_local_bundle']), \
             patch.object(verify_local_bundle.sys, 'prefix', '/unexpected'), \
             patch.object(verify_local_bundle.os, 'execve', side_effect=AssertionError('unexpected execution')):
            self.assertEqual(verify_local_bundle.main(), 1)
