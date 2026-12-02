"""PROPOSED synthetic-review parser: ``term1.producer-compatibility/v1``.

This verifies the *shape and self-consistency* of the producer-compatibility
record proposed in ``docs/term1/TERM1_A1_PRODUCER_EVIDENCE_AMENDMENT_PROPOSED.md``.
That document is a proposal; it is not owner ratification, not an A2 grant and
not approval to deserialize the historical bundle. This module is not connected
to admission (``_producer_evidence`` in ``verify_local_bundle`` remains closed).

A fresh HMAC on this new record proves only that the record was not modified
after it was written with the independently protected local compatibility key.
It does NOT prove that the recorded historical producer versions are true: an
independently reviewed binding between this record and the actual producing
execution remains mandatory and is out of scope here.
"""
from __future__ import annotations

import hashlib
import hmac

from term1_ai_worker.strict_json import (
    HEX, StrictJsonRefusal, VERSION, bounded_json_object, canonical_json,
    reject_path_like, require_ascii, require_hex64, require_rfc3339_utc,
)

SCHEMA_VERSION = 'term1.producer-compatibility/v1'
ATTESTATION_SCHEME = 'hmac-sha256-local-compatibility-record-v1'
HMAC_DOMAIN = b'cardioassist.term1.producer-compatibility/v1\x00'
MAX_RECORD_BYTES = 65_536
IDENTITY_KEYS = ('bundle_dir_name', 'manifest_sha256', 'source_sha256',
                 'model_id', 'model_version', 'protocol_id', 'execution_profile',
                 'panel_id', 'panel_version', 'panel_contract_sha256')
RECORD_KEYS = frozenset((
    'schema_version', 'created_at_utc', *IDENTITY_KEYS, 'producer_run_id',
    'producer_versions', 'historical_evidence_sha256', 'historical_evidence_kind',
    'binding_evidence_sha256', 'binding_method', 'independent_review_id',
    'attestation',
))
VERSION_KEYS = frozenset({'python', 'numpy', 'scipy', 'scikit_learn', 'joblib', 'threadpoolctl'})
CANDIDATE_PINS = {'python': '3.12.9', 'numpy': '1.26.4', 'scipy': '1.15.3',
                  'scikit_learn': '1.6.1', 'joblib': '1.4.2', 'threadpoolctl': '3.6.0'}


class ProducerCompatibilityRefusal(ValueError):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _identity_equal(doc, expected_identity):
    for key in IDENTITY_KEYS:
        want = expected_identity.get(key) if hasattr(expected_identity, 'get') else getattr(expected_identity, key, None)
        if type(want) is not str or doc[key] != want:
            return False
    return True


def parse_producer_compatibility_record(raw, *, signing_key, expected_identity,
                                        require_candidate_pins=True):
    """Parse and self-check a proposed compatibility record.

    ``expected_identity`` is a mapping (or simple namespace) with the ten
    identity keys; it must come from an independent trusted admission boundary,
    never from the record itself. ``raw`` is the exact record bytes. Returns the
    exact six-key ``producer_versions`` mapping on success; raises
    ``ProducerCompatibilityRefusal`` otherwise. Never loads an artifact.
    """
    try:
        if type(signing_key) is not bytes or not 32 <= len(signing_key) <= 4096:
            raise ProducerCompatibilityRefusal('producer_evidence_unauthenticated')
        if hasattr(expected_identity, 'get'):
            getter = expected_identity.get
            if any(getter(key) is None for key in IDENTITY_KEYS):
                raise ProducerCompatibilityRefusal('producer_evidence_conflict')
        doc = bounded_json_object(raw, max_bytes=MAX_RECORD_BYTES,
                                  refusal_code='producer_evidence_malformed')
        if set(doc) != RECORD_KEYS:
            raise ProducerCompatibilityRefusal('producer_evidence_malformed')
        reject_path_like(doc['bundle_dir_name'], 'producer_evidence_malformed')
        if doc['schema_version'] != SCHEMA_VERSION:
            raise ProducerCompatibilityRefusal('producer_evidence_malformed')
        require_rfc3339_utc(doc['created_at_utc'], 'producer_evidence_malformed')
        bundle_name = doc['bundle_dir_name']
        if type(bundle_name) is not str or not bundle_name or len(bundle_name) > 128:
            raise ProducerCompatibilityRefusal('producer_evidence_malformed')
        for key in ('manifest_sha256', 'source_sha256', 'panel_contract_sha256',
                    'historical_evidence_sha256', 'binding_evidence_sha256'):
            require_hex64(doc[key], 'producer_evidence_malformed')
        # The proposal pins exact literals supplied by the caller's trust
        # boundary; a record that merely agrees with itself is not evidence.
        if not _identity_equal(doc, expected_identity):
            raise ProducerCompatibilityRefusal('producer_evidence_conflict')
        require_ascii(doc['model_id'], max_length=128, refusal_code='producer_evidence_malformed')
        require_ascii(doc['model_version'], max_length=128, refusal_code='producer_evidence_malformed')
        require_ascii(doc['protocol_id'], max_length=128, refusal_code='producer_evidence_malformed')
        require_ascii(doc['execution_profile'], max_length=128, refusal_code='producer_evidence_malformed')
        require_ascii(doc['panel_id'], max_length=128, refusal_code='producer_evidence_malformed')
        require_ascii(doc['panel_version'], max_length=128, refusal_code='producer_evidence_malformed')
        require_ascii(doc['producer_run_id'], max_length=128, refusal_code='producer_evidence_malformed')
        require_ascii(doc['historical_evidence_kind'], max_length=128, refusal_code='producer_evidence_malformed')
        require_ascii(doc['binding_method'], max_length=128, refusal_code='producer_evidence_malformed')
        require_ascii(doc['independent_review_id'], max_length=128, refusal_code='producer_evidence_malformed')
        for key in ('bundle_dir_name', 'model_id', 'model_version', 'protocol_id',
                    'execution_profile', 'panel_id', 'panel_version',
                    'producer_run_id', 'historical_evidence_kind',
                    'binding_method', 'independent_review_id'):
            reject_path_like(doc[key], 'producer_evidence_malformed')
        versions = doc['producer_versions']
        if type(versions) is not dict or set(versions) != VERSION_KEYS:
            raise ProducerCompatibilityRefusal('producer_evidence_malformed')
        for key, value in versions.items():
            if type(value) is not str or not VERSION.fullmatch(value):
                raise ProducerCompatibilityRefusal('producer_evidence_malformed')
        attestation = doc['attestation']
        if type(attestation) is not dict or set(attestation) != {'scheme', 'key_id', 'hmac_sha256'}:
            raise ProducerCompatibilityRefusal('producer_evidence_malformed')
        if attestation['scheme'] != ATTESTATION_SCHEME:
            raise ProducerCompatibilityRefusal('producer_evidence_unauthenticated')
        if (type(attestation['key_id']) is not str or not HEX.fullmatch(attestation['key_id'])
                or type(attestation['hmac_sha256']) is not str
                or not HEX.fullmatch(attestation['hmac_sha256'])):
            raise ProducerCompatibilityRefusal('producer_evidence_unauthenticated')
        if not hmac.compare_digest(attestation['key_id'], hashlib.sha256(signing_key).hexdigest()):
            raise ProducerCompatibilityRefusal('producer_evidence_unauthenticated')
        core = {k: v for k, v in doc.items() if k != 'attestation'}
        mac = hmac.new(signing_key, HMAC_DOMAIN + canonical_json(core), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(attestation['hmac_sha256'], mac):
            raise ProducerCompatibilityRefusal('producer_evidence_unauthenticated')
        if require_candidate_pins and dict(versions) != CANDIDATE_PINS:
            raise ProducerCompatibilityRefusal('producer_version_mismatch')
        return dict(versions)
    except ProducerCompatibilityRefusal:
        raise
    except StrictJsonRefusal as exc:
        raise ProducerCompatibilityRefusal('producer_evidence_malformed') from exc
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        raise ProducerCompatibilityRefusal('producer_evidence_malformed') from exc


def candidate_pins():
    """The exact five research pins plus Python 3.12.9; the only supported runtime."""
    return dict(CANDIDATE_PINS)
