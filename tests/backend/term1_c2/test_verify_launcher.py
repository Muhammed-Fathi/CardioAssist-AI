"""Launcher passes only operator configuration, never backend secrets or paths as args.

The bootstrap handed to ``python -I -c`` is verified **structurally** (AST), not by
substring matching: the repository root is bound by ``sys.path.insert(0, <root>)``
and must equal ``str(root)`` exactly, whatever the platform's path separator or
Python's string-literal escaping happens to produce. Both POSIX and Windows
representations are exercised so a separator-dependent assertion cannot pass here
and fail on native Windows.
"""
import ast
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.app.term1_c2 import verify_local_bundle

BOOTSTRAP_INDEX = 3


def _bootstrap(root: Path, *, argv=None, environ=None):
    """Run ``main()`` with ``root`` anchored and capture the execve call."""
    captured = {}

    def execve(executable, args, environ):
        captured.update(executable=executable, args=args, environ=environ)
        raise OSError('test stop')

    with patch.object(verify_local_bundle.sys, 'argv', argv or ['verify_local_bundle']), \
         patch.dict(verify_local_bundle.os.environ, environ or {}, clear=True), \
         patch.object(verify_local_bundle, '_anchored_interpreter',
                      return_value=(root, root / '.venv-ai-worker' / 'bin' / 'python')), \
         patch.object(verify_local_bundle.os, 'chdir'), \
         patch.object(verify_local_bundle.os, 'execve', side_effect=execve):
        result = verify_local_bundle.main()
    return result, captured


def _bootstrap_tree(bootstrap: str) -> ast.Module:
    return ast.parse(bootstrap, mode='exec')


def _sys_path_inserts(tree: ast.Module):
    """Every ``sys.path.insert(...)`` call in the bootstrap, with its arguments."""
    calls = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if not (isinstance(func, ast.Attribute) and func.attr == 'insert'):
            continue
        owner = func.value
        if (isinstance(owner, ast.Attribute) and owner.attr == 'path'
                and isinstance(owner.value, ast.Name) and owner.value.id == 'sys'):
            calls.append(node)
    return calls


def _run_module_targets(tree: ast.Module):
    """Every ``runpy.run_module(<name>, ...)`` call, with its module-name constant."""
    targets = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if not (isinstance(func, ast.Attribute) and func.attr == 'run_module'):
            continue
        owner = func.value
        if isinstance(owner, ast.Name) and owner.id == 'runpy' and node.args:
            first = node.args[0]
            if isinstance(first, ast.Constant):
                targets.append(first.value)
    return targets


class LauncherTests(unittest.TestCase):
    def test_no_arguments_and_minimal_environment(self):
        root = Path('/repo')
        result, captured = _bootstrap(
            root,
            environ={
                'CARDIOASSIST_LOCAL_TRUSTED_ROOT': '/trusted',
                'BACKEND_SECRET': 'secret',
            },
        )
        self.assertEqual(result, 1)
        # Exact isolated interpreter, isolated mode, and the module is `-c` code.
        self.assertEqual(
            captured['executable'], str(root / '.venv-ai-worker' / 'bin' / 'python')
        )
        self.assertEqual(captured['args'][0], captured['executable'])
        self.assertEqual(captured['args'][1:3], ['-I', '-c'])
        self.assertEqual(len(captured['args']), 4)
        # Minimal allowlisted environment: the backend secret is gone.
        self.assertEqual(
            captured['environ'], {'CARDIOASSIST_LOCAL_TRUSTED_ROOT': '/trusted'}
        )

        # Structural verification of the generated bootstrap.
        tree = _bootstrap_tree(captured['args'][BOOTSTRAP_INDEX])
        inserts = _sys_path_inserts(tree)
        self.assertEqual(len(inserts), 1, 'exactly one sys.path.insert')
        self.assertEqual(len(inserts[0].args), 2, 'insert(position, path)')
        position, path_arg = inserts[0].args
        self.assertIsInstance(position, ast.Constant)
        self.assertEqual(position.value, 0)
        self.assertIsInstance(path_arg, ast.Constant)
        self.assertEqual(
            path_arg.value, str(root), 'the bound root must be exactly str(root)'
        )
        self.assertEqual(_run_module_targets(tree), ['term1_ai_worker.verify_local_bundle'])

    def test_bootstrap_binds_root_portably_across_path_styles(self):
        """POSIX and Windows root representations are both bound exactly."""
        if sys.platform == 'win32':
            roots = (Path(r'C:\repo'), Path('C:/repo'), Path(r'\\server\share\repo'))
        else:
            roots = (Path('/repo'), Path('/srv/cardio/repo'), Path('/repo with space'))
        for root in roots:
            with self.subTest(root=str(root)):
                result, captured = _bootstrap(root)
                self.assertEqual(result, 1)
                tree = _bootstrap_tree(captured['args'][BOOTSTRAP_INDEX])
                inserts = _sys_path_inserts(tree)
                self.assertEqual(len(inserts), 1)
                path_arg = inserts[0].args[1]
                self.assertIsInstance(path_arg, ast.Constant)
                self.assertEqual(path_arg.value, str(root))
                # Escaping is irrelevant: the *parsed* value is the exact string,
                # and re-rendering the bootstrap still round-trips it.
                rebuilt = ast.unparse(tree)
                self.assertEqual(
                    _sys_path_inserts(ast.parse(rebuilt))[0].args[1].value, str(root)
                )
                # And it must be the string form of the root, not a prefix of it.
                self.assertEqual(str(root), str(path_arg.value))
                self.assertTrue(str(path_arg.value).rstrip('/\\') not in ('', '.'))
                self.assertEqual(
                    Path(path_arg.value).name, root.name,
                    'the bound root is the repository root itself, not a parent',
                )

    def test_caller_arguments_never_reach_worker(self):
        with patch.object(verify_local_bundle.sys, 'argv', ['verify_local_bundle', '--bundle', '/private']), \
             patch.object(verify_local_bundle.os, 'execve', side_effect=AssertionError('unexpected execution')):
            self.assertEqual(verify_local_bundle.main(), 2)

    def test_wrong_environment_is_refused(self):
        with patch.object(verify_local_bundle.sys, 'argv', ['verify_local_bundle']), \
             patch.object(verify_local_bundle.sys, 'prefix', '/unexpected'), \
             patch.object(verify_local_bundle.os, 'execve', side_effect=AssertionError('unexpected execution')):
            self.assertEqual(verify_local_bundle.main(), 1)

    def test_anchored_working_directory_is_the_repository_root(self):
        root = Path('/repo')
        with patch.object(verify_local_bundle.sys, 'argv', ['verify_local_bundle']), \
             patch.object(verify_local_bundle.os.environ, 'items', return_value=[]), \
             patch.object(verify_local_bundle, '_anchored_interpreter', return_value=(root, root / 'bin' / 'python')), \
             patch.object(verify_local_bundle.os, 'chdir') as chdir, \
             patch.object(verify_local_bundle.os, 'execve', side_effect=OSError('test stop')):
            self.assertEqual(verify_local_bundle.main(), 1)
        chdir.assert_called_once_with(root)

    def test_environment_allowlist_excludes_backend_and_ocr_secrets(self):
        root = Path('/repo')
        poisoned = {
            'PATH': '/usr/bin',
            'SYSTEMROOT': 'C:/Windows',
            'CARDIOASSIST_LOCAL_TRUSTED_ROOT': '/trusted',
            'CARDIOASSIST_DATABASE_URL': 'sqlite:///owner.db',
            'CARDIOASSIST_OCR_WORKER_TOKEN': 'ocr-secret',
            'CARDIOASSIST_PEPPER': 'pepper',
            'AWS_SECRET_ACCESS_KEY': 'aws',
            'OPENAI_API_KEY': 'key',
            'BACKEND_SECRET': 'secret',
        }
        result, captured = _bootstrap(root, environ=poisoned)
        self.assertEqual(result, 1)
        self.assertEqual(captured['environ'], {
            'PATH': '/usr/bin',
            'SYSTEMROOT': 'C:/Windows',
            'CARDIOASSIST_LOCAL_TRUSTED_ROOT': '/trusted',
        })
