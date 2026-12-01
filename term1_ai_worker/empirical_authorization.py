"""PROPOSED synthetic-review interfaces for the empirical A2 route — A1.2-R1.

The empirical alternative is described in
``docs/term1/TERM1_A1_EMPIRICAL_A2_ALTERNATIVE_PROPOSED.md`` and its proposed
owner wording / evidence schema in
``docs/term1/TERM1_A1_EMPIRICAL_RATIFICATION_DRAFT.md``. Neither document is
granted. Both are proposals pending explicit owner ratification and independent
review. These parsers verify **shape, binding and integrity only**; they never
establish historical producer versions, historical reproducibility, clinical
validity, or authority to load. The production admission gates remain closed.

Trust boundary (PROPOSED; not ratified by this checkpoint)
-----------------------------------------------------------
Every expected value consumed here (reviewed commit/tree, deployment id,
artifact identity, six sibling digests, measured runtime pins, verification
key) must come from the *trusted local boundary*, never from the record being
verified: the reviewed and independently pinned A2 candidate tree; the
owner-local protected operator session (``CARDIOASSIST_LOCAL_TRUSTED_ROOT``/
``..._BUNDLE_DIR``/``..._HMAC_KEY_PATH`` style configuration established per
``TERM1_A1_WINDOWS_A2_CONDITIONAL_RUNBOOK.md``); independently protected local
keys created outside this repository; and, at execution time, the bytes that
were actually authenticated and loaded. A caller-supplied key plus a
caller-supplied record proving nothing beyond the record's own internal
consistency is never authorization. In this tree no such boundary exists for
the historical bundle, so admission always fails closed.

Key separation (PROPOSED): the bundle producer key authenticates the bundle
manifest/marker; the empirical *authorization* and *evidence envelope* keys
are distinct local keys, neither of which is the bundle producer key. The
algorithm/keys for historical producer evidence are a separate route
(``producer_compatibility.py``); do not interchange their semantics or keys.

Exact domain bytes, canonical serialization and key-ID formats (PROPOSED;
frozen test vectors in ``tests/experiments/test_term1_conditional_historical.py``):

* canonical JSON = UTF-8, ``sort_keys=True``, separators ``(',', ':')``,
  ``ensure_ascii=True``, ``allow_nan=False``, duplicate keys rejected, no
  nonfinite values;
* authorization domain ``b'cardioassist.term1.a2.empirical-authorization/v1\x00'``
  (single NUL byte, 0x00, terminator as the committed modules implement),
  attestation scheme ``hmac-sha256-local-empirical-authorization-v1``,
  key ID = ``sha256(key)[:16]`` (bundle-producer convention);
* producer-compatibility domain ``b'cardioassist.term1.producer-compatibility/v1\x00'``,
  scheme ``hmac-sha256-local-compatibility-record-v1``, key ID = full
  lowercase ``sha256(key)`` (as the amendment text states);
* evidence-envelope domain ``b'cardioassist.term1.a2.empirical-evidence/v1\x00'``,
  scheme ``hmac-sha256-local-a2-evidence-envelope-v1``, key ID =
  ``sha256(key)[:16]`` (new proposal, mirroring the bundle-producer convention).

The human-readable grant
``AUTHORIZE-TERM1-A2-EMPIRICAL-COMPATIBILITY-V1: ...`` in the ratification
draft remains the governing owner-facing wording. ``term1.a2.empirical-authorization/v1``
is the proposed machine-checkable canonical signed form of that grant's binding;
it is not an issued grant. Nothing in this module ratifies the proposed trust
model, and no external signing infrastructure is introduced or assumed.
"""

from __future__ import annotations

from dataclasses import dataclass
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
ENVELOPE_SCHEMA_VERSION = 'term1.a2.empirical-evidence-envelope/v1'
ENVELOPE_ATTESTATION_SCHEME = 'hmac-sha256-local-a2-evidence-envelope-v1'
ENVELOPE_HMAC_DOMAIN = b'cardioassist.term1.a2.empirical-evidence/v1\x00'
MAX_ENVELOPE_BYTES = 32_768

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


class EmpiricalEvidenceRefusal(ValueError):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class ExecutionControls:
    """Execution-derived control verdicts; never caller-asserted booleans.

    Values are produced only by the conditional pipeline from checks it
    actually executed (capture authentication, marker/quarantine verification,
    warnings-strict scope, exact byte loading, fixed fixtures, independent
    numerics, LIME policy, repeatability, missingness, refusal battery).
    Synthetic executions in this tree cannot yield all-True controls.
    """
    hmac_authenticated: bool
    acceptance_verified: bool
    quarantine_absent: bool
    windows_custody_verified: bool
    exact_bytes_loaded: bool
    warnings_strict: bool
    fixed_fixtures_passed: bool
    independent_numerics_passed: bool
    lime_policy_passed: bool
    repeatability_passed: bool
    missingness_passed: bool
    refusal_controls_passed: bool

    @classmethod
    def from_pipeline(cls, **kwargs):
        if set(kwargs) != set(EVIDENCE_BOOLEAN_KEYS):
            raise EmpiricalEvidenceRefusal('empirical_evidence_malformed')
        for key, value in kwargs.items():
            if type(value) is not bool:
                raise EmpiricalEvidenceRefusal('empirical_evidence_malformed')
        return cls(**kwargs)

    def as_dict(self):
        return {key: getattr(self, key) for key in EVIDENCE_BOOLEAN_KEYS}


@dataclass(frozen=True)
class AuthenticatedExecution:
    """Sanitized aggregate of one authenticated execution; never raw outputs.

    ``identity['source_sha256']`` is present for accepted artifacts whose
    manifest binds a research authorization; it is ``None`` for fabricated
    synthetic packages (no source binding exists there), which can therefore
    never mint an A2 evidence record.
    """
    provenance: str
    route: str
    identity: dict
    manifest_sha256: str
    sibling_sha256s: dict
    tested_runtime: dict
    checks: dict
    controls: ExecutionControls
    authorization_id: str | None = None

    def evidence_identity(self):
        identity = dict(self.identity)
        identity['manifest_sha256'] = self.manifest_sha256
        missing = [key for key in IDENTITY_KEYS
                   if not isinstance(identity.get(key), str) or not identity[key]]
        if missing:
            raise EmpiricalEvidenceRefusal('empirical_evidence_malformed')
        return {key: identity[key] for key in IDENTITY_KEYS}

    def verdict(self):
        return {'status': 'SYNTHETIC_CONDITIONAL_PIPELINE_VERIFIED',
                'provenance': self.provenance,
                'route': self.route,
                'tested_runtime': dict(self.tested_runtime),
                'manifest_sha256': self.manifest_sha256,
                'sibling_sha256s': dict(self.sibling_sha256s),
                'historical_producer_versions': 'UNPROVEN',
                'historical_reproducibility': 'UNPROVEN',
                'clinical_validity': 'NOT_ASSESSED',
                'runtime_persistence': 'NONE',
                'controls': self.controls.as_dict(),
                'checks': dict(self.checks)}


class EmpiricalAuthorizationRefusal(ValueError):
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
                                         expected_commit, expected_tree, now_utc,
                                         expected_deployment_id,
                                         expected_owner_id,
                                         expected_reviewer_id):
    """Parse, authenticate and bind a proposed empirical authorization record.

    ``expected_identity`` must be a mapping carrying all ten artifact identity
    keys; ``expected_commit``/``expected_tree`` are the independently reviewed
    code identity; ``now_utc`` is the trusted current time as an RFC 3339 UTC
    string; ``expected_deployment_id``/``expected_owner_id``/``expected_reviewer_id``
    are the independently established deployment and authority bindings from the
    trusted local boundary (never from the record itself). Every value is
    checked; nothing is inferred. Returns the verified record mapping on
    success. Raises ``EmpiricalAuthorizationRefusal``. A caller-supplied key
    plus a caller-supplied record is never proof of authorization: the
    expected boundary must be established independently before this call.
    """
    try:
        if type(signing_key) is not bytes or not 32 <= len(signing_key) <= 4096:
            raise EmpiricalAuthorizationRefusal('empirical_authorization_unauthenticated')
        require_commit(expected_commit, 'empirical_authorization_conflict')
        require_commit(expected_tree, 'empirical_authorization_conflict')
        require_rfc3339_utc(now_utc, 'empirical_authorization_malformed')
        require_uuid4(expected_deployment_id, 'empirical_authorization_conflict')
        require_ascii(expected_owner_id, max_length=128,
                      refusal_code='empirical_authorization_conflict')
        require_ascii(expected_reviewer_id, max_length=128,
                      refusal_code='empirical_authorization_conflict')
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
        if doc['deployment_id'] != expected_deployment_id:
            raise EmpiricalAuthorizationRefusal('empirical_authorization_conflict')
        if doc['owner_id'] != expected_owner_id or doc['reviewer_id'] != expected_reviewer_id:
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
                                    expected_commit=None, expected_tree=None,
                                    expected_deployment_id=None):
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
        if expected_deployment_id is not None and doc['deployment_id'] != expected_deployment_id:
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


def build_empirical_evidence_record(*, execution, commit, tree, deployment_id,
                                    completed_at_utc, review_record_sha256,
                                    reference_status='NOT_AVAILABLE',
                                    reference_evidence_sha256=None):
    """Construct and round-trip-validate an evidence record from an EXECUTION.

    ``execution`` must be an ``AuthenticatedExecution`` produced by the
    conditional pipeline — a hand-built dict of booleans is refused. Every
    identity, digest, runtime and control value in the record comes from the
    verified execution, never from the author's parameters. All twelve
    execution-derived controls must be exactly true. No paths, keys, rows or
    raw outputs can enter the record. Synthetic executions in this tree yield
    at least one false control and can never mint this record.
    """
    if not isinstance(execution, AuthenticatedExecution):
        raise EmpiricalEvidenceRefusal('empirical_evidence_malformed')
    controls = execution.controls.as_dict()
    if any(value is not True for value in controls.values()):
        raise EmpiricalEvidenceRefusal('empirical_evidence_failed')
    identity = execution.evidence_identity()
    pins = dict(execution.tested_runtime)
    if pins != CANDIDATE_PINS:
        raise EmpiricalEvidenceRefusal('empirical_evidence_runtime_pin_mismatch')
    try:
        siblings = _siblings_or_raise(execution.sibling_sha256s)
        require_commit(commit, 'empirical_evidence_malformed')
        require_commit(tree, 'empirical_evidence_malformed')
        require_uuid4(deployment_id, 'empirical_evidence_malformed')
        require_rfc3339_utc(completed_at_utc, 'empirical_evidence_malformed')
        require_hex64(review_record_sha256, 'empirical_evidence_malformed')
        if reference_status == 'AUTHENTICATED_MATCH':
            require_hex64(reference_evidence_sha256, 'empirical_evidence_malformed')
        elif reference_status == 'NOT_AVAILABLE':
            if reference_evidence_sha256 is not None:
                raise EmpiricalEvidenceRefusal('empirical_evidence_malformed')
        else:
            raise EmpiricalEvidenceRefusal('empirical_evidence_malformed')
    except StrictJsonRefusal as exc:
        raise EmpiricalEvidenceRefusal('empirical_evidence_malformed') from exc
    record = {
        'schema_version': EVIDENCE_SCHEMA_VERSION,
        'commit': commit, 'tree': tree, 'deployment_id': deployment_id,
        **identity,
        'sibling_sha256s': dict(siblings),
        'runtime_versions': dict(pins),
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
        raw, expected_identity=identity, expected_commit=commit,
        expected_tree=tree, expected_deployment_id=deployment_id)


def build_evidence_envelope(record, *, authorization_id, signing_key):
    """Wrap an evidence record in a canonically signed envelope (PROPOSED).

    The envelope binds the exact canonical payload bytes and the consuming
    authorization identity. ``signing_key`` is the independently protected
    local evidence-envelope key — never the bundle producer key. The resulting
    envelope is evidence only after an admission boundary reviews it; it is
    not an A2 verdict by itself.
    """
    if (not isinstance(record, dict)
            or record.get('schema_version') != EVIDENCE_SCHEMA_VERSION):
        raise EmpiricalEvidenceRefusal('empirical_evidence_malformed')
    if type(signing_key) is not bytes or not 32 <= len(signing_key) <= 4096:
        raise EmpiricalEvidenceRefusal('empirical_evidence_unauthenticated')
    try:
        require_uuid4(authorization_id, 'empirical_evidence_malformed')
        # Round-trip the record through the strict parser before signing.
        canonical_json(record)
    except StrictJsonRefusal as exc:
        raise EmpiricalEvidenceRefusal('empirical_evidence_malformed') from exc
    core = {'schema_version': ENVELOPE_SCHEMA_VERSION,
            'payload': record,
            'authorization_id': authorization_id}
    mac = hmac.new(signing_key, ENVELOPE_HMAC_DOMAIN + canonical_json(core),
                   hashlib.sha256).hexdigest()
    envelope = dict(core)
    envelope['attestation'] = {
        'scheme': ENVELOPE_ATTESTATION_SCHEME,
        'key_id': hashlib.sha256(signing_key).hexdigest()[:16],
        'hmac_sha256': mac,
    }
    return envelope


def parse_evidence_envelope(raw, *, signing_key,
                            expected_authorization_id,
                            expected_commit, expected_tree,
                            expected_deployment_id, expected_identity,
                            expected_sibling_sha256s,
                            expected_review_record_sha256,
                            expected_reference_evidence_sha256='UNSET'):
    """Authenticate and admit an evidence envelope against a trusted boundary.

    Every ``expected_*`` argument is mandatory binding from the trusted local
    boundary (independently established reviewed candidate commit/tree,
    deployment, artifact identity including manifest and source digests, six
    sibling digests, the independently established review-record digest and
    the consuming authorization). Nothing is optional or inferred. The inner
    record must itself pass the strict evidence parser with the same bindings.
    Returns the verified inner record mapping. Genuine historical A2 evidence
    is never constructible in this tree; synthetic envelopes admitted here are
    test fixtures, not A2 verdicts.
    """
    malformed = 'empirical_evidence_malformed'
    try:
        if type(signing_key) is not bytes or not 32 <= len(signing_key) <= 4096:
            raise EmpiricalEvidenceRefusal('empirical_evidence_unauthenticated')
        require_uuid4(expected_authorization_id, 'empirical_evidence_conflict')
        require_commit(expected_commit, 'empirical_evidence_conflict')
        require_commit(expected_tree, 'empirical_evidence_conflict')
        require_uuid4(expected_deployment_id, 'empirical_evidence_conflict')
        require_hex64(expected_review_record_sha256, 'empirical_evidence_conflict')
        doc = bounded_json_object(raw, max_bytes=MAX_ENVELOPE_BYTES,
                                  refusal_code=malformed)
        if set(doc) != {'schema_version', 'payload', 'authorization_id', 'attestation'}:
            raise EmpiricalEvidenceRefusal(malformed)
        if doc['schema_version'] != ENVELOPE_SCHEMA_VERSION:
            raise EmpiricalEvidenceRefusal(malformed)
        if doc['authorization_id'] != expected_authorization_id:
            raise EmpiricalEvidenceRefusal('empirical_evidence_conflict')
        attestation = doc['attestation']
        if type(attestation) is not dict or set(attestation) != ATTESTATION_KEYS:
            raise EmpiricalEvidenceRefusal(malformed)
        if attestation['scheme'] != ENVELOPE_ATTESTATION_SCHEME:
            raise EmpiricalEvidenceRefusal('empirical_evidence_unauthenticated')
        if (type(attestation['key_id']) is not str or not KEY_ID16.fullmatch(attestation['key_id'])
                or type(attestation['hmac_sha256']) is not str
                or not HEX.fullmatch(attestation['hmac_sha256'])):
            raise EmpiricalEvidenceRefusal('empirical_evidence_unauthenticated')
        if not hmac.compare_digest(attestation['key_id'],
                                   hashlib.sha256(signing_key).hexdigest()[:16]):
            raise EmpiricalEvidenceRefusal('empirical_evidence_unauthenticated')
        core = {k: v for k, v in doc.items() if k != 'attestation'}
        mac = hmac.new(signing_key, ENVELOPE_HMAC_DOMAIN + canonical_json(core),
                       hashlib.sha256).hexdigest()
        if not hmac.compare_digest(attestation['hmac_sha256'], mac):
            raise EmpiricalEvidenceRefusal('empirical_evidence_unauthenticated')
        payload = doc['payload']
        if type(payload) is not dict:
            raise EmpiricalEvidenceRefusal(malformed)
        record = parse_empirical_evidence_record(
            canonical_json(payload), expected_identity=expected_identity,
            expected_commit=expected_commit, expected_tree=expected_tree,
            expected_deployment_id=expected_deployment_id)
        siblings = _check_siblings(record['sibling_sha256s'])
        expected_siblings = _check_siblings(expected_sibling_sha256s)
        if siblings is None or expected_siblings is None or siblings != expected_siblings:
            raise EmpiricalEvidenceRefusal('empirical_evidence_conflict')
        if record['review_record_sha256'] != expected_review_record_sha256:
            raise EmpiricalEvidenceRefusal('empirical_evidence_conflict')
        if record['reference_status'] == 'AUTHENTICATED_MATCH':
            if expected_reference_evidence_sha256 == 'UNSET':
                raise EmpiricalEvidenceRefusal('empirical_evidence_conflict')
            require_hex64(expected_reference_evidence_sha256, 'empirical_evidence_conflict')
            if record['reference_evidence_sha256'] != expected_reference_evidence_sha256:
                raise EmpiricalEvidenceRefusal('empirical_evidence_conflict')
        return record
    except EmpiricalEvidenceRefusal:
        raise
    except StrictJsonRefusal as exc:
        raise EmpiricalEvidenceRefusal(malformed) from exc
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        raise EmpiricalEvidenceRefusal(malformed) from exc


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
