"""PROPOSED synthetic-review interfaces for the empirical A2 route — A1.2-R2.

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

Authority separation and future provisioning boundary (R2-04; PROPOSED)
----------------------------------------------------------------------
Authorization-issuance authority (who may grant the right to load/execute)
is separate from evidence-issuance authority (who may attest that a specific
execution happened and what it verified). The current schemas propose distinct
keys and distinct domain separators for the two roles; a shared protected key
is NOT proposed and MUST NOT be introduced without an explicit, written
justification presented to and approved by Central Engineering (a shared key
couples the two failure domains and voids independent signature semantics).

A concrete future trusted-local provisioning boundary (not created here, no
keys created or accessed in this checkpoint) would require at minimum: an
offline, operator-witnessed provisioning procedure; distinct keys per role
stored under owner-local protected directories with private ACLs and no
copies outside the boundary; documented rotation and emergency-revocation;
an independently recorded high-water/ledger binding so a restored backup
alone can never resurrect a revoked authorization; and review-record binding
for every use. No real key creation, no external signing infrastructure and
no owner-local historical access are part of this design.

Historical A2 evidence issuance is CLOSED in this candidate
----------------------------------------------------------
``build_empirical_evidence_record`` is an unconditional refusal stub. The
``term1.a2.empirical-evidence/v1`` schema remains as a PROPOSED contract for
review only. ``SyntheticExecutionReport`` objects are the only execution
report type this candidate produces; they are synthetic-only by construction
and establish nothing about any historical artifact.

Synthetic verdict semantics (A1.2-R3-02): ``verdict()`` returns
``SYNTHETIC_CONDITIONAL_PIPELINE_VERIFIED`` only when every required
execution control (authentication, quarantine absence, byte-exact load,
warnings-strict scope, fixture inventory, numerics, LIME policy,
repeatability, missingness) is exactly ``True``; otherwise it refuses with
``synthetic_verification_failed``. The intentionally false out-of-scope
controls (acceptance marker, native Windows custody, refusal battery) are
never required and remain reported as ``false``.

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
from collections.abc import Mapping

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


SYNTHETIC_SOURCE_UNAUTHENTICATED = 'SYNTHETIC_PACKAGE_SOURCE_UNAUTHENTICATED'

REQUIRED_SYNTHETIC_CONTROLS = (
    'hmac_authenticated', 'quarantine_absent', 'exact_bytes_loaded',
    'warnings_strict', 'fixed_fixtures_passed',
    'independent_numerics_passed', 'lime_policy_passed',
    'repeatability_passed', 'missingness_passed')
# Controls intentionally false in this environment: acceptance marker
# (synthetic packages carry none), native Windows custody evidence, and the
# in-execution refusal battery (exercisable only test-side). They bound what a
# synthetic report does NOT prove, are never required for the verdict, and
# remain reported as False.
OUT_OF_SCOPE_CONTROLS = (
    'acceptance_verified', 'windows_custody_verified', 'refusal_controls_passed')


@dataclass(frozen=True)
class SyntheticExecutionReport:
    """Sanitized aggregate of one SYNTHETIC pipeline execution; never raw outputs.

    This is a report object, not evidence of anything historical. Construction
    is refused for any provenance other than ``synthetic_fixture``; a relabeled
    or hand-built object is never an authenticated historical execution and can
    never establish one. ``identity['source_sha256']`` carries marker-bound
    values for accepted fixtures and the literal
    ``SYNTHETIC_PACKAGE_SOURCE_UNAUTHENTICATED`` for synthetic development
    packages (which have no source binding at all). No method of this class
    issues, admits or implies historical A2 evidence.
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

    def __post_init__(self):
        if self.provenance != 'synthetic_fixture':
            raise EmpiricalEvidenceRefusal('synthetic_execution_only')
        if self.route not in ('producer', 'empirical'):
            raise EmpiricalEvidenceRefusal('empirical_evidence_malformed')
        if not isinstance(self.controls, ExecutionControls):
            raise EmpiricalEvidenceRefusal('empirical_evidence_malformed')
        if self.tested_runtime != CANDIDATE_PINS:
            raise EmpiricalEvidenceRefusal('empirical_evidence_runtime_pin_mismatch')
        if not isinstance(self.identity, dict):
            raise EmpiricalEvidenceRefusal('empirical_evidence_malformed')
        for key in IDENTITY_KEYS:
            if type(self.identity.get(key)) is not str or not self.identity[key]:
                raise EmpiricalEvidenceRefusal('empirical_evidence_malformed')
        if type(self.manifest_sha256) is not str or not HEX.fullmatch(self.manifest_sha256):
            raise EmpiricalEvidenceRefusal('empirical_evidence_malformed')
        if _check_siblings(self.sibling_sha256s) is None:
            raise EmpiricalEvidenceRefusal('empirical_evidence_malformed')
        if self.authorization_id is not None:
            try:
                require_uuid4(self.authorization_id, 'empirical_evidence_malformed')
            except StrictJsonRefusal as exc:
                raise EmpiricalEvidenceRefusal('empirical_evidence_malformed') from exc

    def verdict(self):
        false_required = tuple(key for key in REQUIRED_SYNTHETIC_CONTROLS
                               if getattr(self.controls, key) is not True)
        if false_required:
            exc = EmpiricalEvidenceRefusal('synthetic_verification_failed')
            exc.false_controls = false_required
            raise exc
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

    This is a PROPOSED schema contract for review — shape verification only.
    It never performs admission, never proves an execution occurred, and never
    authorizes A2 handling of any artifact.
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


def build_empirical_evidence_record(*args, **kwargs):
    """CLOSED in this candidate — historical A2 evidence issuance does not exist.

    Central Engineering (A1.2-R1/R2-01) established that a production-shaped
    issuer must not exist while historical execution is unimplemented: no
    statement, dataclass, truthiness, key possession or signature in this tree
    can establish that a historical artifact executed. This function therefore
    accepts no inputs and always refuses with
    ``historical_evidence_issuance_closed``. A future issuance design requires
    its own independently approved trust design and its own ratified grant; it
    is not implied, hinted at or seeded here. The
    ``term1.a2.empirical-evidence/v1`` *schema* below remains as a PROPOSED
    contract for review; it is not an issuer and never returns authority.
    """
    raise EmpiricalEvidenceRefusal('historical_evidence_issuance_closed')


def build_evidence_envelope(record, *, authorization_id, signing_key):
    """Wrap an evidence record in a canonically signed envelope (PROPOSED).

    The record is admitted to the envelope path ONLY after it passes the strict
    ``term1.a2.empirical-evidence/v1`` parser round-trip, and the signed payload
    is the parser's output — never the caller's dictionary. The envelope binds
    the exact canonical payload bytes and the consuming authorization identity.
    ``signing_key`` is the independently protected local evidence-envelope key —
    never the bundle producer key. This function issues NO evidence and grants
    NO admission: a valid HMAC envelope is never proof that any execution
    occurred, and no code path in this candidate treats one as such.
    """
    if not isinstance(record, dict):
        raise EmpiricalEvidenceRefusal('empirical_evidence_malformed')
    if type(signing_key) is not bytes or not 32 <= len(signing_key) <= 4096:
        raise EmpiricalEvidenceRefusal('empirical_evidence_unauthenticated')
    try:
        require_uuid4(authorization_id, 'empirical_evidence_malformed')
    except StrictJsonRefusal as exc:
        raise EmpiricalEvidenceRefusal('empirical_evidence_malformed') from exc
    try:
        raw = canonical_json(record)
    except (StrictJsonRefusal, ValueError, TypeError) as exc:
        raise EmpiricalEvidenceRefusal('empirical_evidence_malformed') from exc
    parsed = parse_empirical_evidence_record(raw)  # strict round-trip; pass-or-refuse
    core = {'schema_version': ENVELOPE_SCHEMA_VERSION,
            'payload': parsed,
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
                            expected_authorization_id='UNSET',
                            expected_commit='UNSET', expected_tree='UNSET',
                            expected_deployment_id='UNSET',
                            expected_identity='UNSET',
                            expected_sibling_sha256s='UNSET',
                            expected_review_record_sha256='UNSET',
                            expected_reference_status='UNSET',
                            expected_reference_evidence_sha256=None):
    """Verify a proposed evidence envelope against an expected boundary.

    This is a PROPOSED contract for review only — NOT admission. Nothing in
    this candidate contains an authoritative source for the ``expected_*``
    values, so no call to this function establishes that any execution
    occurred, that any artifact is genuine, or that A2 may proceed; a valid
    HMAC envelope is never proof of execution. Every ``expected_*`` argument
    is mandatory and must come from an independently approved trusted local
    boundary (independently established reviewed candidate commit/tree,
    deployment, artifact identity, six sibling digests, review-record digest,
    consuming authorization, and reference-evidence expectation); the sentinel
    default refuses with ``empirical_evidence_conflict`` when it is not
    replaced. The reference expectation is symmetric:

    * AUTHENTICATED_MATCH — the record's reference digest must be exactly
      ``expected_reference_evidence_sha256`` (mandatory, 64-hex);
    * NOT_AVAILABLE — the record's reference digest must be null and
      ``expected_reference_evidence_sha256`` must not be supplied;

    i.e. a NOT_AVAILABLE record cannot dodge an independently expected digest,
    and an AUTHENTICATED_MATCH record cannot be waved through without one.
    The inner record must itself pass the strict evidence parser bound to the
    same expected identity, commit/tree and deployment. Returns the verified
    inner record mapping for review; the caller decides nothing on the basis
    of this function in this candidate.
    """
    malformed = 'empirical_evidence_malformed'
    try:
        if type(signing_key) is not bytes or not 32 <= len(signing_key) <= 4096:
            raise EmpiricalEvidenceRefusal('empirical_evidence_unauthenticated')
        if expected_authorization_id == 'UNSET':
            raise EmpiricalEvidenceRefusal('empirical_evidence_conflict')
        if expected_commit == 'UNSET' or expected_tree == 'UNSET':
            raise EmpiricalEvidenceRefusal('empirical_evidence_conflict')
        if expected_deployment_id == 'UNSET':
            raise EmpiricalEvidenceRefusal('empirical_evidence_conflict')
        if expected_identity == 'UNSET':
            raise EmpiricalEvidenceRefusal('empirical_evidence_conflict')
        if expected_sibling_sha256s == 'UNSET':
            raise EmpiricalEvidenceRefusal('empirical_evidence_conflict')
        if expected_review_record_sha256 == 'UNSET':
            raise EmpiricalEvidenceRefusal('empirical_evidence_conflict')
        if expected_reference_status not in ('NOT_AVAILABLE', 'AUTHENTICATED_MATCH'):
            raise EmpiricalEvidenceRefusal('empirical_evidence_conflict')
        if expected_reference_status == 'AUTHENTICATED_MATCH':
            require_hex64(expected_reference_evidence_sha256,
                          'empirical_evidence_conflict')
        elif expected_reference_evidence_sha256 is not None:
            # A digest expected under NOT_AVAILABLE is a downgrade attempt.
            raise EmpiricalEvidenceRefusal('empirical_evidence_conflict')
        require_uuid4(expected_authorization_id, 'empirical_evidence_conflict')
        require_commit(expected_commit, 'empirical_evidence_conflict')
        require_commit(expected_tree, 'empirical_evidence_conflict')
        require_uuid4(expected_deployment_id, 'empirical_evidence_conflict')
        require_hex64(expected_review_record_sha256, 'empirical_evidence_conflict')
        if not isinstance(expected_identity, Mapping) or set(expected_identity) != set(IDENTITY_KEYS):
            raise EmpiricalEvidenceRefusal('empirical_evidence_conflict')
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
        # Symmetric reference-expectation semantics: the record's status must
        # equal the independently expected status, and the digest coupling must
        # agree exactly in both directions.
        if record['reference_status'] != expected_reference_status:
            raise EmpiricalEvidenceRefusal('empirical_evidence_conflict')
        if expected_reference_status == 'AUTHENTICATED_MATCH':
            if record['reference_evidence_sha256'] != expected_reference_evidence_sha256:
                raise EmpiricalEvidenceRefusal('empirical_evidence_conflict')
        else:
            if record['reference_evidence_sha256'] is not None:
                raise EmpiricalEvidenceRefusal('empirical_evidence_conflict')
        return record
    except EmpiricalEvidenceRefusal:
        raise
    except StrictJsonRefusal as exc:
        code = exc.args[0] if exc.args else None
        if not (isinstance(code, str) and code.endswith('_conflict')):
            code = malformed
        raise EmpiricalEvidenceRefusal(code) from exc
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        raise EmpiricalEvidenceRefusal(malformed) from exc
