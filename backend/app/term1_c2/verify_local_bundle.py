"""Launch the standalone isolated verification process; no backend AI imports.

Run this module only from the separately provisioned AI environment. Arguments
and inherited backend/OCR secrets are not forwarded to the isolated process.
The actual verification is currently fail-closed pending producer evidence.
"""
from __future__ import annotations

import json
import os
import sys

_ALLOWED_ENV = frozenset({
    'PATH', 'LANG', 'LC_ALL', 'SYSTEMROOT', 'WINDIR', 'TEMP', 'TMP', 'PATHEXT',
    'CARDIOASSIST_LOCAL_TRUSTED_ROOT', 'CARDIOASSIST_LOCAL_BUNDLE_DIR',
    'CARDIOASSIST_LOCAL_HMAC_KEY_PATH',
})


def main() -> int:
    if sys.argv[1:]:
        print(json.dumps({'status': 'FAIL_CLOSED', 'code': 'arguments_not_permitted'}))
        return 2
    environ = {key: value for key, value in os.environ.items() if key.upper() in _ALLOWED_ENV}
    try:
        os.execve(sys.executable, [sys.executable, '-m', 'term1_ai_worker.verify_local_bundle'], environ)
    except OSError:
        print(json.dumps({'status': 'FAIL_CLOSED', 'code': 'verification_process_unavailable'}))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
