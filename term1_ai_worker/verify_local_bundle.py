"""Standalone A2 verify-only pipeline; historical producer gate remains closed.

No caller-provided paths or input records. Exact identity is checked before
and during predictor construction. Until independently ratified producer evidence
is supported, production admission refuses before any deserialization.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from importlib.metadata import version
import platform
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


@dataclass(frozen=True)
class AdmittedBundle:
    bundle: Path
    root: Path
    key: bytes = field(repr=False)
    identity: object
    descriptor: object
    producer_versions: dict


def _producer_evidence(descriptor) -> dict:
    """Closed pending ratified evidence format and independent historic proof."""
    raise Refusal('producer_compatibility_unproven')


def _verify_runtime_compatibility(producer_versions: dict) -> None:
    """Compare independently established producer versions, never infer them."""
    packages = {'numpy': 'numpy', 'scipy': 'scipy', 'scikit_learn': 'scikit-learn',
                'joblib': 'joblib', 'threadpoolctl': 'threadpoolctl'}
    pins = {'numpy': '1.26.4', 'scipy': '1.15.3', 'scikit_learn': '1.6.1',
            'joblib': '1.4.2', 'threadpoolctl': '3.6.0'}
    if not isinstance(producer_versions, dict) or set(producer_versions) != {'python', *packages}:
        raise Refusal('producer_evidence_malformed')
    actual = {'python': platform.python_version()}
    try:
        actual.update({key: version(package) for key, package in packages.items()})
    except Exception:
        raise Refusal('runtime_compatibility_unavailable') from None
    if any(not isinstance(producer_versions[key], str) or producer_versions[key] != value for key, value in actual.items()):
        raise Refusal('producer_version_mismatch')
    if any(actual[key] != value for key, value in pins.items()):
        raise Refusal('runtime_pin_mismatch')


def _verify_panel_version(descriptor) -> None:
    panel = descriptor.panel
    block = descriptor.manifest.get('panel_contract')
    if (not isinstance(block, dict) or panel.panel_id != 'da_a2_resting_v1'
            or panel.panel_version != '1.0.0' or block.get('panel_version') != '1.0.0'):
        raise Refusal('panel_version_mismatch')


def check_admission(environ) -> AdmittedBundle:
    """Authenticate exact identity, require independent producer evidence and pins."""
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
    _verify_panel_version(descriptor)
    producer = _producer_evidence(descriptor)
    _verify_runtime_compatibility(producer)
    return AdmittedBundle(bundle, root, key, identity, descriptor, producer)


def _require_deserialization_custody():
    """Closed until exact-byte loading and native custody receive independent review."""
    raise Refusal('deserialization_custody_unproven')


def _construct_predictor(admitted: AdmittedBundle):
    """Bind the predictor's own re-verification to exact identity pre-load.

    This runs only inside the one-shot isolated verification process. The
    predictor itself re-verifies before joblib.load; the temporary wrapper adds
    exact identity and producer checks to *that* verifier invocation. No
    historical research source file or authorization registry is modified.
    """
    _require_deserialization_custody()
    import ai.inference as inference
    from ai.diagnostic_inference import verify_accepted_bundle_identity
    original = inference.verify_trusted_local_bundle

    def bound_verifier(*args, **kwargs):
        checked = original(*args, **kwargs)
        verify_accepted_bundle_identity(checked, scope=admitted.identity)
        _verify_panel_version(checked)
        producer = _producer_evidence(checked)
        _verify_runtime_compatibility(producer)
        if producer != admitted.producer_versions:
            raise Refusal('producer_evidence_conflict')
        return checked

    inference.verify_trusted_local_bundle = bound_verifier
    try:
        return inference.ResearchCadPredictor.from_verified_bundle(
            admitted.bundle, trusted_local_root=admitted.root, signing_key=admitted.key)
    finally:
        inference.verify_trusted_local_bundle = original


def run_verification(environ) -> dict:
    from term1_ai_worker.synthetic_verification import verify_fixed_synthetic_fixtures
    admitted = check_admission(environ)
    predictor = _construct_predictor(admitted)
    expected = admitted.identity
    if (predictor.model_id != expected.expected_model_id
            or predictor.model_version != expected.expected_model_version
            or predictor.protocol_id != expected.expected_protocol_id
            or predictor.execution_profile != expected.expected_execution_profile
            or predictor.model_family != expected.expected_model_family
            or predictor.panel.panel_id != expected.expected_panel_id
            or dict(predictor._descriptor.verified_files) != dict(admitted.descriptor.verified_files)):
        raise Refusal('predictor_identity_mismatch')
    report = verify_fixed_synthetic_fixtures(predictor)
    return {'status': 'VERIFIED_SYNTHETIC_FIXTURES', 'bundle_dir_name': admitted.bundle.name,
            'manifest_sha256': admitted.identity.expected_manifest_sha256,
            'source_sha256': admitted.identity.expected_source_sha256,
            'model_id': admitted.identity.expected_model_id, 'model_version': admitted.identity.expected_model_version,
            'panel_id': admitted.identity.expected_panel_id, 'panel_version': '1.0.0',
            'sibling_sha256s': dict(admitted.descriptor.verified_files),
            'producer_authenticated': True, 'post_run_acceptance': True,
            'attestation_scheme': 'hmac-sha256-local-producer-v1',
            'producer_compatibility': 'VERIFIED', 'runtime_versions': admitted.producer_versions,
            'synthetic_verification': report}


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args:
        print(json.dumps({'status': 'FAIL_CLOSED', 'code': 'arguments_not_permitted'}))
        return 2
    try:
        report = run_verification(os.environ)
        serialized = json.dumps(report, sort_keys=True, allow_nan=False)
    except Refusal as exc:
        print(json.dumps({'status': 'FAIL_CLOSED', 'code': exc.code}))
        return 1
    except Exception:
        # Never print local paths, keys, artifact contents or exception text.
        print(json.dumps({'status': 'FAIL_CLOSED', 'code': 'artifact_admission_failed'}))
        return 1
    print(serialized)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
