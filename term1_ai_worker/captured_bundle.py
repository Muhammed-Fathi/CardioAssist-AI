"""Strict byte-only integrity checks; these NEVER grant loading authority.

The acceptance marker is not signed: its validity additionally requires a
separately proven, continuous custodian boundary. The caller must not mistake
this function's successful return for custody, source verification or A2.
"""
import hashlib
import hmac
import json
import re

MANIFEST = 'manifest.json'
MARKER = 'POST_RUN_ACCEPTANCE.json'
QUARANTINE = 'QUARANTINED_DO_NOT_TRUST.json'
SIBLINGS = ('model.joblib', 'preprocessing.json', 'calibration.json', 'shap_background.json', 'evaluation_summary.json', 'protocol.md')
INVENTORY = frozenset((MANIFEST, MARKER, *SIBLINGS))
MAX_FILE = 64 * 1024 * 1024
MAX_TOTAL = 128 * 1024 * 1024


class CapturedBundleRefused(ValueError):
    pass


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise CapturedBundleRefused('duplicate_json_key')
        result[key] = value
    return result


def _parse(raw):
    try:
        value = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique,
            parse_constant=lambda _: (_ for _ in ()).throw(CapturedBundleRefused('nonfinite_json')))
        if type(value) is not dict:
            raise ValueError()
        return value
    except CapturedBundleRefused:
        raise
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise CapturedBundleRefused('malformed_json') from None


def verify_captured_bytes(captured, *, bundle_name, expected_manifest_sha256, expected_source_sha256, signing_key):
    """Check immutable captured content; no authority, no filesystem, no loading.

    expected identities and key must come from an independent trust boundary;
    a caller-created dict or successful HMAC alone is never authorization.
    """
    if (type(captured) is not dict or set(captured) != INVENTORY
        or type(bundle_name) is not str or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{1,127}', bundle_name)
        or type(signing_key) is not bytes or not 32 <= len(signing_key) <= 4096
        or any(type(x) is not str or not re.fullmatch(r'[0-9a-f]{64}', x) for x in (expected_manifest_sha256, expected_source_sha256))):
        raise CapturedBundleRefused('invalid_input')
    # Copy mapping immediately, so mutation of caller mapping cannot substitute bytes.
    files = dict(captured)
    if any(type(data) is not bytes or len(data) > MAX_FILE for data in files.values()) or sum(map(len, files.values())) > MAX_TOTAL:
        raise CapturedBundleRefused('capture_bounds')
    if not hmac.compare_digest(hashlib.sha256(files[MANIFEST]).hexdigest(), expected_manifest_sha256):
        raise CapturedBundleRefused('manifest_mismatch')
    manifest = _parse(files[MANIFEST]); marker = _parse(files[MARKER])
    try:
        att = manifest['local_producer_attestation']
        if type(att) is not dict or att['scheme'] != 'hmac-sha256-local-producer-v1':
            raise CapturedBundleRefused('authentication_failed')
        core = {k:v for k,v in manifest.items() if k != 'local_producer_attestation'}
        encoded = json.dumps(core, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False).encode('utf-8')
        key_id = hashlib.sha256(signing_key).hexdigest()[:16]
        mac = hmac.new(signing_key, encoded, hashlib.sha256).hexdigest()
        if (type(att.get('key_id')) is not str or type(att.get('hmac_sha256')) is not str
                or not hmac.compare_digest(att['key_id'], key_id) or not hmac.compare_digest(att['hmac_sha256'], mac)):
            raise CapturedBundleRefused('authentication_failed')
        source = manifest['research_authorization']['expected_source_sha256']
        if (source != expected_source_sha256 or marker.get('marker') != MARKER
                or marker.get('bundle_acceptance_version') != 'cardioassist.ai.bundle_acceptance/v1'
                or marker.get('accepted_for_loading') is not True
                or marker.get('bundle_dir_name') != bundle_name or marker.get('expected_source_sha256') != expected_source_sha256):
            raise CapturedBundleRefused('acceptance_mismatch')
        table = manifest['files']
        if type(table) is not dict or set(table) != set(SIBLINGS):
            raise CapturedBundleRefused('inventory_mismatch')
        for name in SIBLINGS:
            record, data = table[name], files[name]
            if (type(record) is not dict or type(record.get('size_bytes')) is not int or record['size_bytes'] != len(data)
                    or type(record.get('sha256')) is not str or not re.fullmatch(r'[0-9a-f]{64}', record['sha256'])
                    or not hmac.compare_digest(hashlib.sha256(data).hexdigest(), record['sha256'])):
                raise CapturedBundleRefused('sibling_mismatch')
        # Malformed and duplicate-key JSON in the data-bearing siblings is refused
        # before any future reader can interpret them.
        for name in ('preprocessing.json', 'calibration.json', 'shap_background.json', 'evaluation_summary.json'):
            _parse(files[name])
    except CapturedBundleRefused:
        raise
    except (ValueError, TypeError, KeyError, UnicodeError, OverflowError, RecursionError):
        raise CapturedBundleRefused('malformed_capture') from None
    return None  # intentionally no descriptor, booleans, authority or model load
