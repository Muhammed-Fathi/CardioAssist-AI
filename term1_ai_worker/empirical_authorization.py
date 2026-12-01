"""PROPOSED synthetic-review interfaces for the empirical A2 compatibility route.

The empirical alternative is described in
``docs/term1/TERM1_A1_EMPIRICAL_A2_ALTERNATIVE_PROPOSED.md`` and its proposed
owner wording / evidence schema in
``docs/term1/TERM1_A1_EMPIRICAL_RATIFICATION_DRAFT.md``. Neither document is
granted. Both are proposals pending explicit owner ratification and independent
review. These parsers verify **shape, binding and integrity only**; they never
establish historical producer versions, historical reproducibility, clinical
validity, or authority to load. The production admission gates remain closed.

``term1.a2.empirical-authorization/v1`` is the proposed machine-checkable
binding record implied by the draft grant wording ("The final signed grant must
bind exact reviewed 40-hex commit and tree, deployment, date/expiry, owner
identity and A2 evidence schema version; owner and reviewer must agree the
artifact/source/panel and six digest binding prior to signing"). The draft's
human-readable token remains the governing owner-facing wording; this record is
a proposal for its canonical signed form, not an issued grant. The signing
scheme below (``hmac-sha256-local-empirical-authorization-v1``) is a proposal
mirroring the producer-evidence HMAC pattern; the owner-facing control is the
ratified grant itself. Private keys never belong in the repository.
"""
from __future__ import annotations

import hashlib
import hmac

from term1_ai_worker.strict_json import (
    BUNDLE_NAME, HEX, KEY_ID16, StrictJsonRefusal, VERSION, bounded_json_object,
    canonical_json, reject_path_like, require_ascii, require_commit,
    require_hex64, require_rfc3339_utc, require_uuid4,
)

AUTH_SCHEMA_VERSION = 'term1.a2.empirical-authorization/v1'
EVIDENCE_SCHEMA_VERSION = 'term1.a2.empirical-evidence/v1'
AUTH_ATTESTATION_SCHEME = 'hmac-sha256-local-empirical-authorization-v1'
AUTH_HMAC_DOMAIN = b'cardioassist.term1.a2.empirical-authorization/v1\x00'
MAX_AUTHORIZATION_BYTES = 65_536
MAX_EVIDENCE_BYTES = 16_384

SIBLINGS = ('model.joblib', 'preprocessing.json', 'calibration.json',
            'shap_background.json', 'evaluation_summary.json', 'protocol.md')

# identity keys shared by the authorization and evidence records
IDENTITY_KEYS = ('bundle_dir_name', 'manifest_sha256', 'source_sha256',
                 'model_id', 'model_version', 'protocol_id', 'execution_profile',
                 'panel_id', 'panel_version', 'panel_contract_sha256')

AUTHORIZATION_KEYS = frozenset((
    'schema_version', 'authorization_id', 'deployment_id', 'owner_id', 'reviewer_id',
    'issued_at_utc', 'expires_at_utc', 'reviewed_commit', 'reviewed_tree',
    *IDENTITY_KEYS, 'sibling_sha256s', 'runtime_versions',
    'evidence_schema_version', 'attestation',
))
ATTESTATION_KEYS = frozenset(('scheme', 'key_id', 'hmac_sha256'))
VERSION_KEYS = frozenset({'python', 'numpy', 'scipy', 'scikit_learn', 'joblib', 'threadpoolctl'})
CANDIDATE_PINS = {'python': '3.12.9', 'numpy': '1.26.4', 'scipy': '1.15.3',
                  'scikit_learn': '1.6.1', 'joblib': '1.4.2', 'threadpoolctl': '3.6.0'}

EVIDENCE_KEYS = frozenset((
    'schema_version', 'commit', 'tree', 'deployment_id', *IDENTITY_KEYS,
    'sibling_sha256s', 'runtime_versions',
    'hmac_authenticated', 'acceptance_verified', 'quarantine_absent',
    'windows_custody_verified', 'exact_bytes_loaded', 'warnings_strict',
    'fixed_fixtures_passed', 'independent_numerics_passed', 'lime_policy_passed',
    'repeatability_passed', 'missingness_passed', 'refusal_controls_passed',
    'reference_status', 'reference_evidence_sha256',
    'historical_producer_versions', 'historical_reproducibility',
    'clinical_validity', 'runtime_persistence',
    'completed_at_utc', 'review_record_sha256', 'verdict',
))
EVIDENCE_BOOLEAN_KEYS = ('hmac_authenticated', 'acceptance_verified',
                         'quarantine_absent', 'windows_custody_verified',
                         'exact_bytes_loaded', 'warnings_strict',
                         'fixed_fixtures_passed', 'independent_numerics_passed',
                         'lime_policy_passed', 'repeatability_passed',
                         'missingness_passed', 'refusal_controls_passed')
EVIDENCE_LITERALS = {'historical_producer_versions': 'UNPROVEN',
                     'historical_reproducibility': 'UNPROVEN',
                     'clinical_validity': 'NOT_ASSESSED',
                     'runtime_persistence': 'NONE',
                     'verdict': 'PASS'}


class EmpiricalAuthorizationRefusal(ValueError):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class EmpiricalEvidenceRefusal(ValueError):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _check_binding_identity(doc, expected, conflict):
    for key in IDENTITY_KEYS:
        if key not in expected:
            raise EmpiricalAuthorizationRefusal(conflict)
        want = expected[key]
        if type(want) is not str or doc[key] != want:
            raise EmpiricalAuthorizationRefusal(conflict)
    return doc


def _check_siblings(value):
    if type(value) is not dict or set(value) != set(SIBLINGS):
        return None
    digests = {}
    for name in SIBLINGS:
        digest = value[name]
        if type(digest) is not str or not HEX.fullmatch(digest):
            return None
        digests[name] = digest
    return digests


def _check_pins(value):
    if type(value) is not dict or set(value) != VERSION_KEYS:
        return None
    for key, val in value.items():
        if type(val) is not str or not VERSION.fullmatch(val):
            return None
    return dict(value)


def parse_empirical_authorization_record(raw, *, signing_key, expected_identity,
                                         expected_commit, expected_tree, now_utc):
    """Parse, authenticate and bind a proposed empirical authorization record.

    ``expected_identity`` must be a mapping carrying all ten artifact identity
    keys; ``expected_commit``/``expected_tree`` are the independently reviewed
    code identity; ``now_utc`` is the trusted current time as an RFC 3339 UTC
    string. Every value is checked; nothing is inferred. Returns the verified
    record mapping on success. Raises ``EmpiricalAuthorizationRefusal``.
    """
    try:
        if type(signing_key) is not bytes or not 32 <= len(signing_key) <= 4096:
            raise EmpiricalAuthorizationRefusal('empirical_authorization_unauthenticated')
        require_commit(expected_commit, 'empirical_authorization_conflict')
        require_commit(expected_tree, 'empirical_authorization_conflict')
        require_rfc3339_utc(now_utc, 'empirical_authorization_malformed')
        doc = bounded_json_object(raw, max_bytes=MAX_AUTHORIZATION_BYTES,
                                  refusal_code='empirical_authorization_malformed')
        if set(doc) != AUTHORIZATION_KEYS:
            raise EmpiricalAuthorizationRefusal('empirical_authorization_malformed')
        malformed = 'empirical_authorization_malformed'
        if doc['schema_version'] != AUTH_SCHEMA_VERSION:
            raise EmpiricalAuthorizationRefusal(malformed)
        require_uuid4(doc['authorization_id'], malformed)
        require_uuid4(doc['deployment_id'], malformed)
        require_ascii(doc['owner_id'], max_length=128, refusal_code=malformed)
        require_ascii(doc['reviewer_id'], max_length=128, refusal_code=malformed)
        for key in ('owner_id', 'reviewer_id', 'bundle_dir_name'):
            reject_path_like(doc[key], malformed)
        issued = require_rfc3339_utc(doc['issued_at_utc'], malformed)
        expires = require_rfc3339_utc(doc['expires_at_utc'], malformed)
        if not issued < expires:
            raise EmpiricalAuthorizationRefusal(malformed)
        if now_utc < issued:
            raise EmpiricalAuthorizationRefusal('empirical_authorization_not_yet_valid')
        if now_utc >= expires:
            raise EmpiricalAuthorizationRefusal('empirical_authorization_expired')
        require_commit(doc['reviewed_commit'], malformed)
        require_commit(doc['reviewed_tree'], malformed)
        if doc['reviewed_commit'] != expected_commit or doc['reviewed_tree'] != expected_tree:
            raise EmpiricalAuthorizationRefusal('empirical_authorization_conflict')
        if type(doc['bundle_dir_name']) is not str or not BUNDLE_NAME.fullmatch(doc['bundle_dir_name']):
            raise EmpiricalAuthorizationRefusal(malformed)
        for key in ('manifest_sha256', 'source_sha256', 'panel_contract_sha256'):
            require_hex64(doc[key], malformed)
        for key in ('model_id', 'model_version', 'protocol_id', 'execution_profile',
                    'panel_id', 'panel_version'):
            require_ascii(doc[key], max_length=128, refusal_code=malformed)
            reject_path_like(doc[key], malformed)
        _check_binding_identity(doc, expected_identity, 'empirical_authorization_conflict')
        if _check_siblings(doc['sibling_sha256s']) is None:
            raise EmpiricalAuthorizationRefusal(malformed)
        pins = _check_pins(doc['runtime_versions'])
        if pins is None:
            raise EmpiricalAuthorizationRefusal(malformed)
        if pins != CANDIDATE_PINS:
            raise EmpiricalAuthorizationRefusal('empirical_authorization_runtime_pin_mismatch')
        if doc['evidence_schema_version'] != EVIDENCE_SCHEMA_VERSION:
            raise EmpiricalAuthorizationRefusal(malformed)
        attestation = doc['attestation']
        if type(attestation) is not dict or set(attestation) != ATTESTATION_KEYS:
            raise EmpiricalAuthorizationRefusal(malformed)
        if attestation['scheme'] != AUTH_ATTESTATION_SCHEME:
            raise EmpiricalAuthorizationRefusal('empirical_authorization_unauthenticated')
        if (type(attestation['key_id']) is not str or not KEY_ID16.fullmatch(attestation['key_id'])
                or type(attestation['hmac_sha256']) is not str
                or not HEX.fullmatch(attestation['hmac_sha256'])):
            raise EmpiricalAuthorizationRefusal('empirical_authorization_unauthenticated')
        if not hmac.compare_digest(attestation['key_id'],
                                   hashlib.sha256(signing_key).hexdigest()[:16]):
            # Mirrors the bundle-producer attestation convention (sha256[:16]).
            raise EmpiricalAuthorizationRefusal('empirical_authorization_unauthenticated')
        core = {k: v for k, v in doc.items() if k != 'attestation'}
        mac = hmac.new(signing_key, AUTH_HMAC_DOMAIN + canonical_json(core),
                       hashlib.sha256).hexdigest()
        if not hmac.compare_digest(attestation['hmac_sha256'], mac):
            raise EmpiricalAuthorizationRefusal('empirical_authorization_unauthenticated')
        return dict(doc)
    except EmpiricalAuthorizationRefusal:
        raise
    except StrictJsonRefusal as exc:
        raise EmpiricalAuthorizationRefusal('empirical_authorization_malformed') from exc
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        raise EmpiricalAuthorizationRefusal('empirical_authorization_malformed') from exc


def parse_empirical_evidence_record(raw, *, expected_identity=None,
                                    expected_commit=None, expected_tree=None):
    """Strictly verify a proposed ``term1.a2.empirical-evidence/v1`` record.

    The record carries aggregate verdicts only; any path, key, background row or
    extra field is refused. All twelve boolean controls must be exactly true.
    Historical fields are fixed literals and can never become ``PROVEN`` through
    this parser. When ``expected_identity``/``expected_commit``/``expected_tree``
    are supplied they must match exactly. Returns the record mapping.
    """
    try:
        doc = bounded_json_object(raw, max_bytes=MAX_EVIDENCE_BYTES,
                                  refusal_code='empirical_evidence_malformed')
        if set(doc) != EVIDENCE_KEYS:
            raise EmpiricalEvidenceRefusal('empirical_evidence_malformed')
        malformed = 'empirical_evidence_malformed'
        if doc['schema_version'] != EVIDENCE_SCHEMA_VERSION:
            raise EmpiricalEvidenceRefusal(malformed)
        require_commit(doc['commit'], malformed)
        require_commit(doc['tree'], malformed)
        require_uuid4(doc['deployment_id'], malformed)
        if expected_commit is not None and doc['commit'] != expected_commit:
            raise EmpiricalEvidenceRefusal('empirical_evidence_conflict')
        if expected_tree is not None and doc['tree'] != expected_tree:
            raise EmpiricalEvidenceRefusal('empirical_evidence_conflict')
        if type(doc['bundle_dir_name']) is not str or not BUNDLE_NAME.fullmatch(doc['bundle_dir_name']):
            raise EmpiricalEvidenceRefusal(malformed)
        for key in ('manifest_sha256', 'source_sha256', 'panel_contract_sha256'):
            require_hex64(doc[key], malformed)
        for key in ('model_id', 'model_version', 'protocol_id', 'execution_profile',
                    'panel_id', 'panel_version'):
            require_ascii(doc[key], max_length=128, refusal_code=malformed)
            reject_path_like(doc[key], malformed)
        if expected_identity is not None:
            for key in IDENTITY_KEYS:
                want = expected_identity.get(key) if hasattr(expected_identity, 'get') else getattr(expected_identity, key, None)
                if type(want) is not str or doc[key] != want:
                    raise EmpiricalEvidenceRefusal('empirical_evidence_conflict')
        if _check_siblings(doc['sibling_sha256s']) is None:
            raise EmpiricalEvidenceRefusal(malformed)
        pins = _check_pins(doc['runtime_versions'])
        if pins is None:
            raise EmpiricalEvidenceRefusal(malformed)
        if pins != CANDIDATE_PINS:
            raise EmpiricalEvidenceRefusal('empirical_evidence_runtime_pin_mismatch')
        for key in EVIDENCE_BOOLEAN_KEYS:
            if doc[key] is not True:
                raise EmpiricalEvidenceRefusal('empirical_evidence_failed')
        status = doc['reference_status']
        ref = doc['reference_evidence_sha256']
        if status == 'AUTHENTICATED_MATCH':
            require_hex64(ref, malformed)
        elif status == 'NOT_AVAILABLE':
            if ref is not None:
                raise EmpiricalEvidenceRefusal(malformed)
        else:
            raise EmpiricalEvidenceRefusal(malformed)
        for key, literal in EVIDENCE_LITERALS.items():
            if doc[key] != literal:
                raise EmpiricalEvidenceRefusal('empirical_evidence_failed')
        require_rfc3339_utc(doc['completed_at_utc'], malformed)
        require_hex64(doc['review_record_sha256'], malformed)
        return dict(doc)
    except EmpiricalEvidenceRefusal:
        raise
    except StrictJsonRefusal as exc:
        raise EmpiricalEvidenceRefusal('empirical_evidence_malformed') from exc
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        raise EmpiricalEvidenceRefusal('empirical_evidence_malformed') from exc


def build_empirical_evidence_record(*, commit, tree, deployment_id, identity,
                                    sibling_sha256s, runtime_versions,
                                    reference_status, reference_evidence_sha256,
                                    completed_at_utc, review_record_sha256,
                                    aggregate_verdicts):
    """Construct and round-trip-validate an evidence record from aggregates.

    ``identity`` is the ten-key artifact identity mapping. ``aggregate_verdicts``
    must map each of the twelve control names to exactly ``True``; any other
    value is refused. No paths, keys, rows or raw outputs can enter the record.
    """
    if not hasattr(aggregate_verdicts, 'get'):
        raise EmpiricalEvidenceRefusal('empirical_evidence_malformed')
    for forbidden in ('model_path', 'signing_key', 'background', 'rows', 'password'):
        if forbidden in aggregate_verdicts:
            raise EmpiricalEvidenceRefusal('empirical_evidence_malformed')
    controls = {key: aggregate_verdicts.get(key) for key in EVIDENCE_BOOLEAN_KEYS}
    if any(value is not True for value in controls.values()):
        raise EmpiricalEvidenceRefusal('empirical_evidence_failed')
    record = {
        'schema_version': EVIDENCE_SCHEMA_VERSION,
        'commit': commit, 'tree': tree, 'deployment_id': deployment_id,
        **{key: identity[key] for key in IDENTITY_KEYS},
        'sibling_sha256s': dict(_siblings_or_raise(sibling_sha256s)),
        'runtime_versions': dict(_pins_or_raise(runtime_versions)),
        **controls,
        'reference_status': reference_status,
        'reference_evidence_sha256': reference_evidence_sha256,
        'historical_producer_versions': 'UNPROVEN',
        'historical_reproducibility': 'UNPROVEN',
        'clinical_validity': 'NOT_ASSESSED',
        'runtime_persistence': 'NONE',
        'completed_at_utc': completed_at_utc,
        'review_record_sha256': review_record_sha256,
        'verdict': 'PASS',
    }
    raw = canonical_json(record)
    return parse_empirical_evidence_record(
        raw, expected_identity=identity, expected_commit=commit, expected_tree=tree)


def _siblings_or_raise(value):
    digests = _check_siblings(value)
    if digests is None:
        raise EmpiricalEvidenceRefusal('empirical_evidence_malformed')
    return digests


def _pins_or_raise(value):
    pins = _check_pins(value)
    if pins is None or pins != CANDIDATE_PINS:
        raise EmpiricalEvidenceRefusal('empirical_evidence_runtime_pin_mismatch')
    return pins
