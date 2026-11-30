"""Fail-closed A2 admission checkpoint; not yet an A2 verification implementation.

No flags, artifact paths or input records are accepted from a caller. Producer
compatibility is not established by this module: after authenticated identity
checking it always stops before deserialization until an approved implementation
of the producer evidence contract exists.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace

REPO_ROOT = Path(__file__).resolve().parents[1]
SCOPE = "CAI-SCOPE-BOUNDED-OFFLINE-DIAGNOSTIC-INFERENCE-CLEVELAND-D047-V1"


class Refusal(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _private_absolute(value: str) -> Path:
    from ai.filesystem_security import has_reparse_between, is_reparse_or_symlink

    p = Path(value)
    if not value or not p.is_absolute() or '..' in p.parts or has_reparse_between(p, Path(p.anchor)) or is_reparse_or_symlink(p):
        raise Refusal('operator_path_invalid')
    resolved = p.resolve()
    repo = REPO_ROOT.resolve()
    if resolved == repo or repo in resolved.parents or resolved in repo.parents:
        raise Refusal('operator_path_invalid')
    return p


def _read_key(path: Path) -> bytes:
    from ai.filesystem_security import is_reparse_or_symlink, verify_access_control

    if not path.is_file() or is_reparse_or_symlink(path):
        raise Refusal('signing_key_missing_or_unsafe')
    if not verify_access_control(path.parent, expect_directory=True, strict_private=True).ok or not verify_access_control(path, expect_directory=False, strict_private=True).ok:
        raise Refusal('signing_key_permissions_invalid')
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0))
        with os.fdopen(fd, 'rb') as stream:
            before = os.fstat(stream.fileno())
            key = stream.read(4097)
            after = path.stat()
            if is_reparse_or_symlink(path) or (before.st_dev, before.st_ino) != (after.st_dev, after.st_ino):
                raise Refusal('signing_key_missing_or_unsafe')
    except OSError:
        raise Refusal('signing_key_missing_or_unsafe') from None
    if not 32 <= len(key) <= 4096:
        raise Refusal('signing_key_invalid')
    return key


def check_admission(environ) -> None:
    """Perform identity-only admission, then always refuse before model load."""
    from ai.diagnostic_inference import verify_accepted_bundle_identity
    from ai.diagnostic_scope import RATIFIED_DIAGNOSTIC_INFERENCE_SCOPES
    from ai.filesystem_security import is_strictly_within_directory
    from ai.packaging import verify_trusted_local_bundle

    root = _private_absolute(environ.get('CARDIOASSIST_LOCAL_TRUSTED_ROOT', ''))
    bundle = _private_absolute(environ.get('CARDIOASSIST_LOCAL_BUNDLE_DIR', ''))
    key_path = _private_absolute(environ.get('CARDIOASSIST_LOCAL_HMAC_KEY_PATH', ''))
    if not is_strictly_within_directory(bundle.resolve(), root.resolve()):
        raise Refusal('operator_path_invalid')
    key = _read_key(key_path)
    descriptor = verify_trusted_local_bundle(bundle, trusted_local_root=root, signing_key=key)
    # Identity values only; no invocation or substitution of the historical
    # scope authorization routine, whose exact revision gate remains unchanged.
    identity = SimpleNamespace(**RATIFIED_DIAGNOSTIC_INFERENCE_SCOPES[SCOPE])
    verify_accepted_bundle_identity(descriptor, scope=identity)
    # No schema authorizing a producer version alternative has been ratified.
    # Do not call from_verified_bundle or joblib.load until it is.
    raise Refusal('producer_compatibility_unproven')


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args:
        print(json.dumps({'status': 'FAIL_CLOSED', 'code': 'arguments_not_permitted'}))
        return 2
    try:
        check_admission(os.environ)
    except Refusal as exc:
        print(json.dumps({'status': 'FAIL_CLOSED', 'code': exc.code}))
        return 1
    except Exception:
        # Never print local paths, keys, artifact contents or exception text.
        print(json.dumps({'status': 'FAIL_CLOSED', 'code': 'artifact_admission_failed'}))
        return 1
    print(json.dumps({'status': 'FAIL_CLOSED', 'code': 'admission_not_implemented'}))
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
