"""Synthetic-review interface for authenticated in-manifest producer metadata.

Not connected to production admission. The caller must first establish trusted
local custody and exact bundle identity with the existing verifier. This parser
rechecks HMAC and exact raw manifest digest; it does not make path reads safe.
"""
import hashlib
import hmac
import json
import re

MAX_MANIFEST = 1024 * 1024
VERSION_KEYS = frozenset({'python', 'numpy', 'scipy', 'scikit_learn', 'joblib', 'threadpoolctl'})
VERSION = re.compile(r'[A-Za-z0-9][A-Za-z0-9._+!-]{0,63}\Z')
HEX = re.compile(r'[0-9a-f]{64}\Z')


class EvidenceRefusal(ValueError):
    pass


def _unique(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise EvidenceRefusal('producer_evidence_malformed')
        obj[key] = value
    return obj


def _constant(_):
    raise EvidenceRefusal('producer_evidence_malformed')


def authenticated_manifest_versions(raw: bytes, *, expected_sha256: str, signing_key: bytes, descriptor) -> dict:
    """Return only exact signed producer versions; no version inference or fallback.

    Metadata schema is proposed and requires separate ratification. The raw bytes,
    expected digest, key and descriptor must come from a trusted admission flow;
    authentication here is not a substitute for custody, acceptance or identity.
    """
    try:
        if (type(raw) is not bytes or not 0 < len(raw) <= MAX_MANIFEST
                or type(expected_sha256) is not str or not HEX.fullmatch(expected_sha256)
                or type(signing_key) is not bytes or not 32 <= len(signing_key) <= 4096
                or descriptor.producer_authenticated is not True
                or descriptor.safe_for_pickle_deserialization is not True
                or descriptor.integrity_verified_only_not_authenticated is not False):
            raise EvidenceRefusal('producer_evidence_unauthenticated')
        if not hmac.compare_digest(hashlib.sha256(raw).hexdigest(), expected_sha256):
            raise EvidenceRefusal('producer_evidence_tampered')
        doc = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique, parse_constant=_constant)
        if type(doc) is not dict or doc != dict(descriptor.manifest):
            raise EvidenceRefusal('producer_evidence_conflict')
        att = doc.get('local_producer_attestation')
        if type(att) is not dict or att.get('scheme') != 'hmac-sha256-local-producer-v1':
            raise EvidenceRefusal('producer_evidence_unauthenticated')
        core = {k: v for k, v in doc.items() if k != 'local_producer_attestation'}
        canonical = json.dumps(core, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False).encode('utf-8')
        if (type(att.get('key_id')) is not str or type(att.get('hmac_sha256')) is not str
                or not hmac.compare_digest(att['key_id'], hashlib.sha256(signing_key).hexdigest()[:16])
                or not hmac.compare_digest(att['hmac_sha256'], hmac.new(signing_key, canonical, hashlib.sha256).hexdigest())):
            raise EvidenceRefusal('producer_evidence_unauthenticated')
        meta = doc.get('producer_metadata')
        if meta is None:
            raise EvidenceRefusal('producer_compatibility_unproven')
        if type(meta) is not dict or set(meta) != {'schema_version', 'software_versions'} or meta['schema_version'] != 'term1.producer-metadata/v1':
            raise EvidenceRefusal('producer_evidence_malformed')
        versions = meta['software_versions']
        if type(versions) is not dict or set(versions) != VERSION_KEYS or any(type(v) is not str or not VERSION.fullmatch(v) for v in versions.values()):
            raise EvidenceRefusal('producer_evidence_malformed')
        return dict(versions)
    except EvidenceRefusal:
        raise
    except (ValueError, TypeError, UnicodeError, OverflowError, RecursionError, AttributeError):
        raise EvidenceRefusal('producer_evidence_malformed') from None
