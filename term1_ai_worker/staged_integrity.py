"""Byte-level source-to-stage comparison, not a custodian or a handoff.

This deliberately operates only on already captured bytes.  It does not create
staging directories, identify tokens, authenticate the origin of a marker pin,
or authorize a worker to load anything.  The independent marker digest must
ultimately come from reviewed evidence under an independently established
custody chain; a caller-supplied digest is not such a chain.
"""
import hashlib
import hmac
import re

from .captured_bundle import INVENTORY, CapturedBundleRefused, verify_captured_bytes


class StagedIntegrityRefused(ValueError):
    pass


def verify_source_and_stage(source, staged, *, bundle_name,
                            expected_manifest_sha256, expected_source_sha256,
                            expected_marker_sha256, signing_key):
    """Check synthetic copies without conferring authority or returning a token.

    The dictionaries must contain immutable byte values.  This function is not
    a safe way to read files and cannot establish that either snapshot was made
    under continuous custody.  It never opens a path or invokes a deserializer.
    """
    if (type(source) is not dict or type(staged) is not dict
            or set(source) != INVENTORY or set(staged) != INVENTORY
            or type(expected_marker_sha256) is not str
            or not re.fullmatch(r'[0-9a-f]{64}', expected_marker_sha256)):
        raise StagedIntegrityRefused('invalid_input')
    # Snapshots are made before any checks and must consist of immutable bytes.
    source, staged = dict(source), dict(staged)
    if any(type(value) is not bytes for value in (*source.values(), *staged.values())):
        raise StagedIntegrityRefused('invalid_input')
    try:
        for captured in (source, staged):
            verify_captured_bytes(captured, bundle_name=bundle_name,
                expected_manifest_sha256=expected_manifest_sha256,
                expected_source_sha256=expected_source_sha256, signing_key=signing_key)
    except CapturedBundleRefused as exc:
        raise StagedIntegrityRefused('integrity_failed') from exc
    marker_digest = hashlib.sha256(source['POST_RUN_ACCEPTANCE.json']).hexdigest()
    if not hmac.compare_digest(marker_digest, expected_marker_sha256):
        raise StagedIntegrityRefused('marker_pin_mismatch')
    # A direct comparison also binds the unsigned marker and all exact bytes.
    if any(not hmac.compare_digest(source[name], staged[name]) for name in INVENTORY):
        raise StagedIntegrityRefused('copy_mismatch')
    return None
