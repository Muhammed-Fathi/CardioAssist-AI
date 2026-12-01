"""Start verification only from the repository's isolated AI environment.

This wrapper is never called by backend requests. It rejects arguments and
backend/OCR secrets, anchors its interpreter and source root to this file, and
uses Python isolated mode rather than caller-supplied import paths or cwd.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys

_ALLOWED_ENV = frozenset({
    'PATH', 'LANG', 'LC_ALL', 'SYSTEMROOT', 'WINDIR', 'TEMP', 'TMP', 'PATHEXT',
    'CARDIOASSIST_LOCAL_TRUSTED_ROOT', 'CARDIOASSIST_LOCAL_BUNDLE_DIR',
    'CARDIOASSIST_LOCAL_HMAC_KEY_PATH',
})


def _anchored_interpreter() -> tuple[Path, Path]:
    root = Path(__file__).resolve().parents[3]
    environment = root / '.venv-ai-worker'
    executable = environment / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    norm = lambda path: os.path.normcase(os.path.abspath(str(path)))
    if norm(sys.prefix) != norm(environment) or norm(sys.executable) != norm(executable) or not executable.is_file():
        raise ValueError('isolated_interpreter_required')
    return root, executable


def main() -> int:
    if sys.argv[1:]:
        print(json.dumps({'status': 'FAIL_CLOSED', 'code': 'arguments_not_permitted'}))
        return 2
    try:
        root, executable = _anchored_interpreter()
    except (OSError, ValueError):
        print(json.dumps({'status': 'FAIL_CLOSED', 'code': 'isolated_interpreter_required'}))
        return 1
    environ = {key: value for key, value in os.environ.items() if key.upper() in _ALLOWED_ENV}
    bootstrap = ('import runpy,sys; sys.path.insert(0,' + repr(str(root)) + '); '
                 "runpy.run_module('term1_ai_worker.verify_local_bundle',run_name='__main__')")
    try:
        os.chdir(root)
        os.execve(str(executable), [str(executable), '-I', '-c', bootstrap], environ)
    except OSError:
        print(json.dumps({'status': 'FAIL_CLOSED', 'code': 'verification_process_unavailable'}))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
