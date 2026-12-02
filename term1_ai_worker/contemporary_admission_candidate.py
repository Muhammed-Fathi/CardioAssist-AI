"""A1.5 — CONTEMPORARY-ADMISSION CANDIDATE (DISABLED; fabricated artifacts
only; TEST-SIDE; never imported by any operational path).

Commission: the consolidated Term 1 delivery requires a DISABLED
contemporary-admission candidate — the smallest fabricated-artifact version
that reuses the ACCEPTED custody / IPC / oracle components unmodified, per the
CA-R3 design direction ("disabled fabricated implementation before
provisioning"). The controlling design is
``docs/term1/TERM1_A1_2_R2_CONTEMPORARY_ADMISSION_DESIGN.md`` (after CA-R5,
proposal-only; G1=NOT_RATIFIED). This module authorizes nothing, admits
nothing, issues nothing and persists nothing.

What it reuses, UNMODIFIED (CA-ADM-04 — no parallel verification
architecture):

* custody — ``term1_ai_worker.conditional_historical.evaluate_conditional``
  (the accepted A1.2-R2 conditional pipeline; ``provenance='synthetic_fixture'``,
  ``route='producer'``), including its signed-manifest authentication, exact
  byte loading and fixed synthetic fixture battery;
* IPC — the accepted A1.3 isolated worker and authenticated bounded loopback
  (``term1_ai_worker.synthetic_ipc_harness`` / ``synthetic_ipc_worker``),
  orchestrated through the test-only ``integration_candidate`` helpers;
* oracle — ``backend.app.term1_c2.coalition_oracle.permutation_shapley``,
  exercised inside the accepted independent numerics check
  (``term1_ai_worker.independent_checks.verify_numerics``) within the custody
  pipeline's fixture battery (``independent_numerics_passed``).

Gates (fail-closed ladder). An explicit owner grant record and an independent
review record are REQUIRED structural inputs bound to this candidate and to
the exact fabricated artifact identity. Even with structurally valid
FABRICATED records the admission decision ALWAYS refuses
(``contemporary_admission_disabled``): the design is not ratified (G1
NOT_RATIFIED), no execution grant exists (G4 class), and issuance is a
separate G6/ESC-class decision (CA-ADM-03) — ``evaluate_issuance`` refuses
unconditionally. The historical empirical v1 issuer
(``empirical_authorization.build_empirical_evidence_record``) is never called
by this module and remains an unconditional refusal
(``historical_evidence_issuance_closed``) under every clause of the design.

Runtime pins and honest evidence labels. The positive custody path requires
the EXACT ``CANDIDATE_PINS`` runtime (owner Windows environment, Python
3.12.9). On any other host the accepted MOCKED-RUNTIME discipline of
``tests/experiments/test_term1_conditional_historical.py`` is required
(monkeypatched ``empirical_compatibility.candidate_runtime``); mocked-runtime
results are NEVER native evidence on any interpreter. This module never
patches the runtime itself and never weakens a pin.

Zero runtime persistence (A2 window). This module imports NO database module,
opens NO connection and writes NOTHING outside the caller-supplied disposable
artifact root. Every verdict carries ``runtime_persistence='NONE'``.

Mandatory labelling (CA-ADM-02). Every record this module emits carries the
verbatim statements ``historical provenance: UNRESOLVED`` and
``marker_provenance: UNRESOLVED`` and the single provenance constant
``HISTORICAL_UNRESOLVED``. A record or verifier accepting any other spelling
is structurally invalid and is refused (``assert_unresolved_carried``).

Narrow policy amendments. ``NARROW_POLICY_AMENDMENTS`` registers every place
where this minimal candidate differs from the CA-R5 design of record. Each
entry is PROPOSED_NOT_APPLIED, explicitly NOT waived, and requires its own
separate written owner decision. Nothing here silently waives any CA-R5
requirement.

All identities, keys, records and artifacts in tests of this module are
FABRICATED synthetic test material. No real patient data. No historical
artifact access, keys, provisioning or deserialization. No clinical claim.
"""
from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass, field
from pathlib import Path

from term1_ai_worker import conditional_historical as ch
from term1_ai_worker import integration_candidate as ic
from term1_ai_worker import producer_compatibility as pc
from term1_ai_worker import synthetic_ipc_harness as harness
from term1_ai_worker.strict_json import (BUNDLE_NAME, HEX, StrictJsonRefusal,
                                         bounded_json_object, canonical_json,
                                         reject_path_like, require_ascii,
                                         require_closed_keys, require_exact,
                                         require_hex64, require_rfc3339_utc)

CANDIDATE = 'A1.5-CONTEMPORARY-ADMISSION-CANDIDATE-V1'
STATE = 'DISABLED'
OPERATIONAL_EFFECT = 'NONE'
ADMISSION = 'NOT_PERFORMED'
ISSUANCE = 'CLOSED'
RUNTIME_PERSISTENCE = 'NONE'

# CA-ADM-02: mandatory verbatim statements + the single provenance constant.
PROVENANCE_STATEMENTS = ('historical provenance: UNRESOLVED',
                         'marker_provenance: UNRESOLVED')
RECORD_PROVENANCE_CONSTANT = 'HISTORICAL_UNRESOLVED'

GOVERNANCE_STATE = {
    'HISTORICAL_ADMISSION': 'CLOSED',
    'HISTORICAL_MARKER_PROVENANCE': 'UNRESOLVED',
    'HISTORICAL_PRODUCER_VERSIONS': 'UNPROVEN',
    'HISTORICAL_REPRODUCIBILITY': 'UNPROVEN',
    'A2': 'NOT_RUN',
    'A3': 'NOT_AUTHORIZED',
    'B': 'NOT_AUTHORIZED',
    'G1': 'NOT_RATIFIED',
    'G2': 'NOT_AUTHORIZED',
    'G6': 'NOT_AUTHORIZED',
}

# CA-ADM dependencies of this candidate (exact texts live in design §13;
# CA-ADM-01 is documentation-side and is not a code obligation).
CA_ADM_DEPENDENCIES = ('CA-ADM-02', 'CA-ADM-03', 'CA-ADM-04', 'CA-ADM-05')

# Test-only, explicitly UNRATIFIED provisional schema names. The design of
# record names the authorization/evidence authorities
# ``term1.a2.contemporary-authorization/v1`` (or its ratified name) — an
# unratified schema is never operationalized (design §12), so these carry a
# TEST-ONLY suffix and a mandatory ``test_only: true`` field instead.
GRANT_SCHEMA_VERSION = \
    'term1.contemporary-admission-candidate-owner-grant/v1-TEST-ONLY'
REVIEW_SCHEMA_VERSION = \
    'term1.contemporary-admission-candidate-independent-review/v1-TEST-ONLY'
REVIEW_SCOPES = ('pre_execution_design', 'post_execution_evidence')  # CA-R5-02
RECORD_MAX_BYTES = 16 * 1024

GRANT_KEYS = frozenset((
    'schema_version', 'test_only', 'grant_id', 'candidate', 'owner_id',
    'issued_at_utc', 'expires_at_utc', 'artifact_bundle_dir_name',
    'artifact_manifest_sha256', 'artifact_source_sha256',
    'design_review_sha256', 'revocation_epoch', 'grant_sha256'))
REVIEW_KEYS = frozenset((
    'schema_version', 'test_only', 'review_id', 'scope',
    'reviewer_record_ref', 'review_sha256', 'bound_candidate',
    'bound_artifact_manifest_sha256', 'record_sha256'))

# Narrow policy amendments against the CA-R5 design of record — the ONLY
# permitted extensions are design §3.1 seams (all FUTURE). Every entry below
# is PROPOSED, NOT APPLIED, NOT WAIVED; each requires its own separate
# written owner decision. Nothing here may be read as a silent waiver.
NARROW_POLICY_AMENDMENTS = (
    {
        'id': 'CAND-AMEND-01',
        'title': 'Test-HMAC custody, not the ratified Ed25519 authorities',
        'text': ('The CA-R5 design (§6) requires separate Ed25519 '
                 'authorization and evidence authorities with separate '
                 'contemporary and A3 keys under strong continuous custody. '
                 'This candidate reuses ONLY the accepted A1.2-R2 HMAC '
                 'test-key discipline on a fabricated package. Operational '
                 'use requires ratified authorities and owner provisioning; '
                 'not implemented here, not waived.'),
        'status': 'PROPOSED_NOT_APPLIED',
        'waived': False,
        'decision': 'SEPARATE_WRITTEN_OWNER_GRANT_REQUIRED',
    },
    {
        'id': 'CAND-AMEND-02',
        'title': 'No issuance of any kind',
        'text': ('G6/ESC-class issuance decisions are separate (CA-ADM-03). '
                 'This candidate implements NO evidence issuance, calls NO '
                 'issuance seam (``evaluate_issuance`` refuses '
                 'unconditionally), and the historical empirical v1 issuer '
                 '``build_empirical_evidence_record`` remains an '
                 'unconditional refusal (``historical_evidence_issuance_'
                 'closed``) under every clause of the design. The signed '
                 'success-only contemporary evidence (CA-R4-02) is NOT '
                 'implemented.'),
        'status': 'PROPOSED_NOT_APPLIED',
        'waived': False,
        'decision': 'SEPARATE_WRITTEN_OWNER_GRANT_REQUIRED',
    },
    {
        'id': 'CAND-AMEND-03',
        'title': 'No witnessed review-acceptance sittings or witness book',
        'text': ('CA-R5-01 requires CE review records to be pinned by '
                 'owner-and-physical-human-witness countersigned '
                 '``review_acceptance`` witness-book entries BEFORE any '
                 'dependent act; CA-R5-02 fixes the closed entry variants, '
                 'the single ``entry_sequence`` field and the sequence/'
                 'floor separation. This candidate accepts review records '
                 'as STRUCTURAL inputs only and CANNOT establish their '
                 'authenticity; the witness book (§3.1 FUTURE seams) is '
                 'not implemented. Not waived.'),
        'status': 'PROPOSED_NOT_APPLIED',
        'waived': False,
        'decision': 'SEPARATE_WRITTEN_OWNER_GRANT_REQUIRED',
    },
    {
        'id': 'CAND-AMEND-04',
        'title': 'No independent high-water anchor',
        'text': ('The CA-R3 direction requires the offline independently '
                 'witnessed anti-rollback anchor (design §9.6; §3.1 FUTURE '
                 '``high_water_anchor.py``). The durable high-water '
                 'discipline demonstrated by TX-R2 exists only as the '
                 'synthetic-fabric simulation. Not implemented in this '
                 'candidate; not waived.'),
        'status': 'PROPOSED_NOT_APPLIED',
        'waived': False,
        'decision': 'SEPARATE_WRITTEN_OWNER_GRANT_REQUIRED',
    },
    {
        'id': 'CAND-AMEND-05',
        'title': 'Exact runtime pins; MOCKED-RUNTIME on non-owner hosts',
        'text': ('The positive custody path requires the EXACT '
                 'CANDIDATE_PINS runtime (owner Windows, Python 3.12.9). On '
                 'any other host only the accepted MOCKED-RUNTIME '
                 'monkeypatch discipline applies and its results are NEVER '
                 'native evidence. This module never patches the runtime '
                 'itself and never weakens a pin; native verification '
                 'remains an owner-local procedure (consolidated Windows '
                 'verification procedure).'),
        'status': 'PROPOSED_NOT_APPLIED',
        'waived': False,
        'decision': 'OWNER_LOCAL_NATIVE_VERIFICATION_REQUIRED',
    },
    {
        'id': 'CAND-AMEND-06',
        'title': 'Fabricated producer record, not owner-custody producer evidence',
        'text': ('The candidate\'s producer route consumes a FABRICATED '
                 'producer-compatibility record (SYNTHETIC_TEST_RECORD '
                 'literals) signed with a test evidence key. The real path '
                 'requires the producer key in owner-local custody, read-only '
                 'inside the two-account boundary, else refusal '
                 '``producer_key_not_in_owner_custody`` (design §4). No '
                 'substitute key, no reconstruction, no new key. Not waived.'),
        'status': 'PROPOSED_NOT_APPLIED',
        'waived': False,
        'decision': 'SEPARATE_WRITTEN_OWNER_GRANT_REQUIRED',
    },
    {
        'id': 'CAND-AMEND-07',
        'title': 'Governance state unchanged by this candidate',
        'text': ('This candidate exists under the owner\'s explicit '
                 'commission in the consolidated Term 1 delivery. Its '
                 'existence and synthetic testing are NOT issuance, NOT '
                 'admission, NOT provisioning and imply NO G-gate '
                 'ratification (CA-ADM-03). HISTORICAL_ADMISSION=CLOSED, '
                 'A2=NOT_RUN, A3/B=NOT_AUTHORIZED, G1=NOT_RATIFIED and '
                 'G2=NOT_AUTHORIZED all stand; every later gate requires '
                 'its own separate written grant.'),
        'status': 'PROPOSED_NOT_APPLIED',
        'waived': False,
        'decision': 'SEPARATE_WRITTEN_OWNER_GRANT_REQUIRED',
    },
)


class AdmissionRefusal(Exception):
    """Fail-closed refusal with a stable code. Never a success conversion."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


# --------------------------------------------------------------------------- #
# Labelling + canonical helpers
# --------------------------------------------------------------------------- #

def canonical_bytes(obj) -> bytes:
    return canonical_json(obj)


def record_digest(obj) -> str:
    """Canonical SHA-256 of a record (self-digest discipline)."""
    return hashlib.sha256(canonical_json(obj)).hexdigest()


def assert_unresolved_carried(record) -> dict:
    """CA-ADM-02 structural enforcement.

    Every record this module emits must carry BOTH mandatory statements
    verbatim and the single provenance constant. Any other spelling — or a
    missing statement — is structurally invalid and is refused. No clause of
    this candidate may be read as establishing, implying or encoding
    historical producer identity, historical reproducibility, historical
    marker validity, clinical validity, A3, B or activation.
    """
    if type(record) is not dict:
        raise AdmissionRefusal('unresolved_statement_missing')
    statements = record.get('mandatory_statements')
    if (type(statements) is not list
            or tuple(statements) != PROVENANCE_STATEMENTS):
        raise AdmissionRefusal('unresolved_statement_missing')
    if record.get('provenance_constant') != RECORD_PROVENANCE_CONSTANT:
        raise AdmissionRefusal('provenance_constant_invalid')
    return record


# --------------------------------------------------------------------------- #
# Fabricated identity + producer record (test material; accepted shapes)
# --------------------------------------------------------------------------- #

def fabricate_identity(bundle_name: str, captured: dict) -> dict:
    """The closed ten-key identity from the AUTHENTICATED capture bytes.

    Mirrors the accepted A1.2-R2 fixture discipline: model/protocol/profile/
    panel fields come from the manifest; a synthetic development package
    carries NO source binding, so ``source_sha256`` is the wire-contract
    placeholder ``SYNTHETIC_ARTIFACT_SOURCE_SHA256`` (never an authenticated
    source digest).
    """
    manifest = bounded_json_object(captured['manifest.json'],
                                   max_bytes=ch.MAX_MANIFEST_BYTES,
                                   refusal_code='manifest_malformed')
    authorization = manifest.get('research_authorization')
    if (isinstance(authorization, dict)
            and isinstance(authorization.get('expected_source_sha256'), str)):
        source = authorization['expected_source_sha256']
    else:
        source = harness.SYNTHETIC_ARTIFACT_SOURCE_SHA256
    model = manifest.get('model')
    panel = manifest.get('panel_contract')
    if type(model) is not dict or type(panel) is not dict:
        raise AdmissionRefusal('manifest_malformed')
    identity = {
        'bundle_dir_name': bundle_name,
        'manifest_sha256': hashlib.sha256(
            captured['manifest.json']).hexdigest(),
        'source_sha256': source,
        'model_id': model.get('model_id'),
        'model_version': model.get('model_version'),
        'protocol_id': model.get('protocol_id'),
        'execution_profile': model.get('execution_profile'),
        'panel_id': panel.get('panel_id'),
        'panel_version': panel.get('panel_version'),
        'panel_contract_sha256': panel.get('contract_sha256'),
    }
    if any(type(value) is not str or not value for value in identity.values()):
        raise AdmissionRefusal('manifest_malformed')
    return identity


def fabricate_producer_record(identity: dict, *, evidence_key: bytes,
                              created_at_utc: str,
                              producer_run_id: str = 'SYNTHETIC-PRODUCER-RUN',
                              independent_review_id: str =
                              'SYNTHETIC-REVIEW-0001') -> bytes:
    """FABRICATE a producer-compatibility record in the ACCEPTED shape.

    Signed with the INDEPENDENT test evidence key (never the bundle signing
    key). The SYNTHETIC literals say exactly what this record is: test
    material, not historical producer evidence (CAND-AMEND-06).
    """
    record = {
        'schema_version': pc.SCHEMA_VERSION,
        'created_at_utc': created_at_utc,
        **identity,
        'producer_run_id': producer_run_id,
        'producer_versions': dict(pc.CANDIDATE_PINS),
        'historical_evidence_sha256': 'c' * 64,
        'historical_evidence_kind': 'SYNTHETIC_TEST_RECORD',
        'binding_evidence_sha256': 'd' * 64,
        'binding_method': 'SYNTHETIC_TEST_BINDING',
        'independent_review_id': independent_review_id,
    }
    core = dict(record)
    mac = hmac.new(evidence_key, pc.HMAC_DOMAIN + canonical_json(core),
                   hashlib.sha256).hexdigest()
    record['attestation'] = {
        'scheme': pc.ATTESTATION_SCHEME,
        'key_id': hashlib.sha256(evidence_key).hexdigest(),
        'hmac_sha256': mac,
    }
    return canonical_json(record)


# --------------------------------------------------------------------------- #
# Gate records: explicit owner authorization + independent review
# --------------------------------------------------------------------------- #

def fabricate_owner_grant(identity: dict, *, grant_id: str =
                          'synthetic-grant-0001', owner_id: str =
                          'SYNTHETIC-OWNER', issued_at_utc: str =
                          '2026-12-02T00:00:00Z', expires_at_utc: str =
                          '2026-12-09T00:00:00Z', design_review_sha256: str =
                          'e' * 64, revocation_epoch: int = 0,
                          **overrides) -> bytes:
    """FABRICATE the explicit owner-authorization record (test material)."""
    grant = {
        'schema_version': GRANT_SCHEMA_VERSION,
        'test_only': True,
        'grant_id': grant_id,
        'candidate': CANDIDATE,
        'owner_id': owner_id,
        'issued_at_utc': issued_at_utc,
        'expires_at_utc': expires_at_utc,
        'artifact_bundle_dir_name': identity['bundle_dir_name'],
        'artifact_manifest_sha256': identity['manifest_sha256'],
        'artifact_source_sha256': identity['source_sha256'],
        'design_review_sha256': design_review_sha256,
        'revocation_epoch': revocation_epoch,
    }
    grant.update(overrides)
    core = {key: value for key, value in grant.items()
            if key != 'grant_sha256'}
    grant['grant_sha256'] = record_digest(core)
    return canonical_json(grant)


def fabricate_independent_review(identity: dict, *, review_id: str =
                                 'synthetic-review-0001', scope: str =
                                 'pre_execution_design', reviewer_record_ref:
                                 str = 'synthetic-reviewer-record-0001',
                                 review_sha256: str = 'f' * 64,
                                 **overrides) -> bytes:
    """FABRICATE the independent-review record (test material).

    Structural input ONLY: this candidate cannot establish the record's
    authenticity — CA-R5-01 witnessed acceptance sittings are not
    implemented (CAND-AMEND-03).
    """
    review = {
        'schema_version': REVIEW_SCHEMA_VERSION,
        'test_only': True,
        'review_id': review_id,
        'scope': scope,
        'reviewer_record_ref': reviewer_record_ref,
        'review_sha256': review_sha256,
        'bound_candidate': CANDIDATE,
        'bound_artifact_manifest_sha256': identity['manifest_sha256'],
    }
    review.update(overrides)
    core = {key: value for key, value in review.items()
            if key != 'record_sha256'}
    review['record_sha256'] = record_digest(core)
    return canonical_json(review)


def _parse_record(raw, expected_keys, refusal_code):
    if raw is None:
        raise AdmissionRefusal(refusal_code)
    try:
        doc = bounded_json_object(raw, max_bytes=RECORD_MAX_BYTES,
                                  refusal_code=refusal_code)
        require_closed_keys(doc, expected_keys, refusal_code)
        return doc
    except StrictJsonRefusal as exc:
        raise AdmissionRefusal(exc.args[0] if exc.args else refusal_code) \
            from None


def _verify_common_head(doc, schema_version, refusal_code):
    require_exact(doc['schema_version'], schema_version, refusal_code)
    if doc['test_only'] is not True:
        raise AdmissionRefusal(refusal_code)


def verify_owner_grant(raw) -> dict:
    """Strict structural parse of the owner-authorization record.

    Authenticity is NOT established here — a witnessed owner ceremony is
    CA-R5 machinery that this candidate does not implement (CAND-AMEND-03).
    This parser enforces the closed shape, the candidate binding, the exact
    artifact binding, the window and the self-digest.
    """
    refusal_code = 'owner_grant_malformed'
    try:
        return _verify_owner_grant_raw(raw, refusal_code)
    except StrictJsonRefusal as exc:
        raise AdmissionRefusal(exc.args[0] if exc.args else refusal_code) \
            from None


def _verify_owner_grant_raw(raw, refusal_code):
    doc = _parse_record(raw, GRANT_KEYS, refusal_code)
    _verify_common_head(doc, GRANT_SCHEMA_VERSION, refusal_code)
    require_exact(doc['candidate'], CANDIDATE, refusal_code)
    for key in ('grant_id', 'owner_id'):
        require_ascii(doc[key], max_length=64, refusal_code=refusal_code)
        reject_path_like(doc[key], refusal_code)
    for key in ('artifact_manifest_sha256', 'artifact_source_sha256',
                'design_review_sha256', 'grant_sha256'):
        require_hex64(doc[key], refusal_code)
    name = doc['artifact_bundle_dir_name']
    require_ascii(name, max_length=128, refusal_code=refusal_code)
    reject_path_like(name, refusal_code)
    if BUNDLE_NAME.fullmatch(name) is None:
        raise AdmissionRefusal(refusal_code)
    require_rfc3339_utc(doc['issued_at_utc'], refusal_code)
    require_rfc3339_utc(doc['expires_at_utc'], refusal_code)
    if doc['expires_at_utc'] < doc['issued_at_utc']:
        raise AdmissionRefusal(refusal_code)
    epoch = doc['revocation_epoch']
    if type(epoch) is not int or epoch < 0:
        raise AdmissionRefusal(refusal_code)
    core = {key: value for key, value in doc.items()
            if key != 'grant_sha256'}
    if doc['grant_sha256'] != record_digest(core):
        raise AdmissionRefusal(refusal_code)
    return doc


def verify_independent_review(raw) -> dict:
    """Strict structural parse of the independent-review record."""
    refusal_code = 'independent_review_malformed'
    try:
        return _verify_independent_review_raw(raw, refusal_code)
    except StrictJsonRefusal as exc:
        raise AdmissionRefusal(exc.args[0] if exc.args else refusal_code) \
            from None


def _verify_independent_review_raw(raw, refusal_code):
    doc = _parse_record(raw, REVIEW_KEYS, refusal_code)
    _verify_common_head(doc, REVIEW_SCHEMA_VERSION, refusal_code)
    for key in ('review_id', 'reviewer_record_ref'):
        require_ascii(doc[key], max_length=64, refusal_code=refusal_code)
        reject_path_like(doc[key], refusal_code)
    if doc['scope'] not in REVIEW_SCOPES:
        raise AdmissionRefusal(refusal_code)
    require_hex64(doc['review_sha256'], refusal_code)
    require_hex64(doc['bound_artifact_manifest_sha256'], refusal_code)
    core = {key: value for key, value in doc.items()
            if key != 'record_sha256'}
    if doc['record_sha256'] != record_digest(core):
        raise AdmissionRefusal(refusal_code)
    return doc


def evaluate_gates(owner_grant, independent_review) -> dict:
    """The admission decision — ALWAYS a refusal under current governance.

    Fail-closed ladder: missing grant → missing review → malformed records →
    binding mismatches → ``contemporary_admission_disabled`` even when every
    structural input is valid (STATE=DISABLED; G1 NOT_RATIFIED; no execution
    grant). Returns only on refusal-by-exception; a successful return is
    impossible by construction.
    """
    grant = verify_owner_grant(owner_grant) if owner_grant is not None else None
    if grant is None:
        raise AdmissionRefusal('owner_grant_required')
    review = (verify_independent_review(independent_review)
              if independent_review is not None else None)
    if review is None:
        raise AdmissionRefusal('independent_review_required')
    if review['bound_candidate'] != CANDIDATE:
        raise AdmissionRefusal('review_candidate_mismatch')
    if (review['bound_artifact_manifest_sha256']
            != grant['artifact_manifest_sha256']):
        raise AdmissionRefusal('review_artifact_binding_mismatch')
    # Every structural input valid — still refused: the candidate is DISABLED
    # and no gate authorizes admission. This refusal is unconditional.
    raise AdmissionRefusal('contemporary_admission_disabled')


def evaluate_issuance(*args, **kwargs) -> dict:
    """Unconditional refusal (CA-ADM-03): issuance is a separate G6/ESC-class
    owner decision. No argument, signature or validity can open this seam."""
    raise AdmissionRefusal('issuance_seam_closed')


# --------------------------------------------------------------------------- #
# The disabled candidate run (in-memory; zero persistence)
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class CandidateRunReport:
    """In-memory aggregate verdict of one DISABLED candidate run.

    Construction enforces the disabled invariants: state, admission,
    issuance, persistence and the mandatory labelling. A report can never
    claim admission, issuance or persistence, and never drops the UNRESOLVED
    statements.
    """
    candidate: str
    state: str
    admission: str
    issuance: str
    runtime_persistence: str
    mandatory_statements: tuple
    provenance_constant: str
    custody_verdict: dict
    ipc_validation: str
    ipc_wire_result_sha256: str
    gates_refusal: str
    issuance_refusal: str
    artifact_manifest_sha256: str
    governance_state: dict = field(default_factory=dict)

    def __post_init__(self):
        object.__setattr__(self, 'mandatory_statements',
                           tuple(self.mandatory_statements))
        if self.candidate != CANDIDATE:
            raise AdmissionRefusal('report_labeling_invalid')
        if self.state != STATE or self.admission != ADMISSION:
            raise AdmissionRefusal('report_labeling_invalid')
        if self.issuance != ISSUANCE or self.runtime_persistence != RUNTIME_PERSISTENCE:
            raise AdmissionRefusal('report_labeling_invalid')
        if self.ipc_validation != 'VALIDATED_PENDING_REVIEW':
            raise AdmissionRefusal('report_labeling_invalid')
        if (type(self.ipc_wire_result_sha256) is not str
                or HEX.fullmatch(self.ipc_wire_result_sha256) is None):
            raise AdmissionRefusal('report_labeling_invalid')
        if self.gates_refusal != 'contemporary_admission_disabled':
            raise AdmissionRefusal('report_labeling_invalid')
        if self.issuance_refusal != 'issuance_seam_closed':
            raise AdmissionRefusal('report_labeling_invalid')
        assert_unresolved_carried({
            'mandatory_statements': list(self.mandatory_statements),
            'provenance_constant': self.provenance_constant})

    def verdict(self) -> dict:
        record = {
            'candidate': self.candidate,
            'state': self.state,
            'admission': self.admission,
            'issuance': self.issuance,
            'runtime_persistence': self.runtime_persistence,
            'mandatory_statements': list(self.mandatory_statements),
            'provenance_constant': self.provenance_constant,
            'gates_refusal': self.gates_refusal,
            'issuance_refusal': self.issuance_refusal,
            'ipc_validation': self.ipc_validation,
            'ipc_wire_result_sha256': self.ipc_wire_result_sha256,
            'artifact_manifest_sha256': self.artifact_manifest_sha256,
            'governance_state': dict(self.governance_state),
            'custody': dict(self.custody_verdict),
        }
        return assert_unresolved_carried(record)


def run_disabled_candidate(*, package, owner_grant, independent_review,
                           evidence_key: bytes, token: str,
                           created_at_utc: str,
                           lime_seed: int = 20261026,
                           inputs=None, units=None,
                           missing_reasons=None) -> CandidateRunReport:
    """One DISABLED candidate run over the fabricated artifact.

    Legs (all accepted components, unmodified):

    1. custody — capture + mirror authentication + ``evaluate_conditional``
       producer route on the fabricated package (which internally exercises
       the coalition-oracle-backed independent numerics);
    2. IPC — one authenticated isolated-worker round trip over the same
       fabricated package, backend-validated;
    3. gates — the fail-closed ladder, whose refusal is RECORDED in the
       report and can never be bypassed.

    On non-owner hosts the caller must apply the accepted MOCKED-RUNTIME
    monkeypatch discipline (module docstring); this function never patches
    anything itself. Writes NOTHING outside ``package.root`` (the caller's
    disposable artifact root) and opens NO database.
    """
    inputs = ic.FABRICATED_INPUTS if inputs is None else inputs
    units = ic.FABRICATED_UNITS if units is None else units
    missing_reasons = (ic.FABRICATED_MISSING if missing_reasons is None
                       else missing_reasons)

    # Leg 0 — the explicit owner authorization binds to THIS artifact.
    grant = verify_owner_grant(owner_grant)
    review = verify_independent_review(independent_review)

    captured = harness.capture_development_inventory(package.bundle_dir)
    binding = harness.authenticate_and_bind_development_capture(
        package.bundle_dir, signing_key=package.signing_key)
    identity = fabricate_identity(package.bundle_dir.name, captured)

    if grant['artifact_bundle_dir_name'] != identity['bundle_dir_name']:
        raise AdmissionRefusal('owner_grant_artifact_mismatch')
    if grant['artifact_manifest_sha256'] != identity['manifest_sha256']:
        raise AdmissionRefusal('owner_grant_artifact_mismatch')
    if grant['artifact_source_sha256'] != identity['source_sha256']:
        raise AdmissionRefusal('owner_grant_artifact_mismatch')
    if (review['bound_artifact_manifest_sha256']
            != identity['manifest_sha256']):
        raise AdmissionRefusal('review_artifact_binding_mismatch')

    # Leg 1 — accepted custody pipeline (producer route, synthetic fixture).
    producer_record = fabricate_producer_record(
        identity, evidence_key=evidence_key, created_at_utc=created_at_utc)
    custody = ch.evaluate_conditional(
        provenance='synthetic_fixture', route='producer', identity=identity,
        captured=captured, bundle_name=package.bundle_dir.name,
        signing_key=package.signing_key, producer_record=producer_record,
        evidence_key=evidence_key,
        synthetic_context={'bundle_dir': str(package.bundle_dir),
                           'trusted_root': str(package.trusted_root)})
    custody_verdict = custody.verdict()

    # Leg 2 — accepted A1.3 IPC: one isolated-worker round trip, backend
    # validated against the independently authenticated boundary. No DB.
    ids = ic.fabricated_ids()
    snapshot = ic.fabricate_snapshot(
        assessment_id=ids['assessment_id'], patient_id=ids['patient_id'],
        assignment_id=ids['assignment_id'], consent_id=ids['consent_id'],
        health_profile_id=ids['health_profile_id'],
        profile_sha256=ids['profile_sha256'],
        inputs=inputs, units=units, missing_reasons=missing_reasons,
        source_kind=ic._c2_constants().SOURCE_KIND_MANUAL)
    request = ic.build_dispatch_request(
        snapshot['envelope'], snapshot['snapshot_sha256'],
        snapshot_id=ids['snapshot_id'], attempt_id=ids['attempt_id'],
        generation=ids['generation'], fence_token=ids['fence_token'],
        worker_id=ids['worker_id'], lime_seed=ids['lime_seed'])
    binding_path = Path(package.root) / 'contemporary_candidate_binding.json'
    binding_path.write_bytes(harness.canonical(binding))
    proc, port = ic.spawn_isolated_worker(package, binding_path=binding_path,
                                          token=token)
    try:
        status, body = ic.post_inference_request(port, request, token=token)
    finally:
        ic._terminate(proc)
    identity_expected = {key: value for key, value in binding.items()
                         if key not in ('calibration', 'sibling_sha256s')}
    stored, wire_digest = ic.validate_worker_response(
        request, status, body, expected_identity=identity_expected,
        sibling_sha256s=binding['sibling_sha256s'],
        trusted_calibration=binding['calibration'])
    if stored is None:
        raise AdmissionRefusal('worker_failure_shape')

    # Leg 3 — the gates. The refusal is recorded, never bypassed.
    try:
        evaluate_gates(owner_grant, independent_review)
        gates_refusal = 'gate_returned_without_refusal'  # unreachable
    except AdmissionRefusal as exc:
        gates_refusal = exc.code
    try:
        evaluate_issuance()
        issuance_refusal = 'issuance_returned_without_refusal'  # unreachable
    except AdmissionRefusal as exc:
        issuance_refusal = exc.code

    return CandidateRunReport(
        candidate=CANDIDATE, state=STATE, admission=ADMISSION,
        issuance=ISSUANCE, runtime_persistence=RUNTIME_PERSISTENCE,
        mandatory_statements=PROVENANCE_STATEMENTS,
        provenance_constant=RECORD_PROVENANCE_CONSTANT,
        custody_verdict=custody_verdict,
        ipc_validation='VALIDATED_PENDING_REVIEW',
        ipc_wire_result_sha256=wire_digest,
        gates_refusal=gates_refusal, issuance_refusal=issuance_refusal,
        artifact_manifest_sha256=identity['manifest_sha256'],
        governance_state=dict(GOVERNANCE_STATE))
