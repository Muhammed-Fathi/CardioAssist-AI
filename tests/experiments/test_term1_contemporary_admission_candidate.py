"""A1.5 — DISABLED contemporary-admission candidate: gate ladder, fabricated
custody/IPC/oracle reuse, zero persistence, explicit amendments.

Evidence class (binding): Linux synthetic, Python 3.11.2, fabricated material.
The positive custody path below runs under the ACCEPTED MOCKED-RUNTIME
discipline of ``tests/experiments/test_term1_conditional_historical.py``
(monkeypatched ``empirical_compatibility.candidate_runtime``) — those results
are NOT native evidence on any interpreter. Native verification requires the
owner Windows environment (exact CANDIDATE_PINS, Python 3.12.9) per the
consolidated Windows verification procedure.

This suite proves: the candidate is disabled and fails closed at every gate;
an explicit owner grant + independent review are REQUIRED structural inputs
even for the synthetic exercise; the accepted custody/IPC/oracle components
are reused unmodified; nothing is ever issued, admitted or persisted; the
historical empirical v1 issuer stays closed; and every narrow policy
amendment against the CA-R5 design is explicit, proposed and NOT waived.
"""
from __future__ import annotations

import ast
import hashlib
from pathlib import Path

import pytest

from term1_ai_worker import conditional_historical as ch
from term1_ai_worker import contemporary_admission_candidate as cand
from term1_ai_worker import empirical_authorization as ea
from term1_ai_worker import producer_compatibility as pc
from term1_ai_worker import synthetic_ipc_harness as harness

REPO_ROOT = Path(__file__).resolve().parents[2]
TOKEN = 'cd' * 32
EVIDENCE_KEY = b'C' * 32  # independent of the bundle signing key (test-only)
CREATED = '2026-12-02T00:00:00Z'


@pytest.fixture(scope='module')
def package(tmp_path_factory):
    root = tmp_path_factory.mktemp('a15_contemporary_artifact')
    return harness.build_synthetic_development_package(root)


@pytest.fixture(scope='module')
def captured(package):
    return harness.capture_development_inventory(package.bundle_dir)


@pytest.fixture(scope='module')
def identity(package, captured):
    return cand.fabricate_identity(package.bundle_dir.name, captured)


@pytest.fixture(scope='module')
def mocked_runtime():
    """ACCEPTED MOCKED-RUNTIME discipline (A1.2-R2 test module, R3-01 labelling):
    the exact-pin runtime check is monkeypatched because this host is NOT the
    owner Windows environment. Mocked-runtime results are never native
    evidence. The candidate module itself never patches anything."""
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr('term1_ai_worker.empirical_compatibility.candidate_runtime',
                   lambda: dict(pc.CANDIDATE_PINS))
        yield


@pytest.fixture(scope='module')
def custody_execution(package, captured, identity, mocked_runtime):
    """One accepted-custody producer-route execution (module-scoped: the
    fixture battery runs exactly once for this suite)."""
    record = cand.fabricate_producer_record(identity, evidence_key=EVIDENCE_KEY,
                                            created_at_utc=CREATED)
    return ch.evaluate_conditional(
        provenance='synthetic_fixture', route='producer', identity=identity,
        captured=captured, bundle_name=package.bundle_dir.name,
        signing_key=package.signing_key, producer_record=record,
        evidence_key=EVIDENCE_KEY,
        synthetic_context={'bundle_dir': str(package.bundle_dir),
                           'trusted_root': str(package.trusted_root)})


def _grant(identity, **overrides):
    return cand.fabricate_owner_grant(identity, **overrides)


def _review(identity, **overrides):
    return cand.fabricate_independent_review(identity, **overrides)


# --------------------------------------------------------------------------- #
# 1. Inertness + disabled state
# --------------------------------------------------------------------------- #

def test_module_is_inert_test_side_only():
    source = (REPO_ROOT / 'term1_ai_worker/contemporary_admission_candidate.py'
              ).read_text(encoding='utf-8')
    tree = ast.parse(source)
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
    forbidden_prefixes = ('sqlite3', 'sqlalchemy', 'psycopg', 'asyncpg',
                          'alembic', 'argparse')
    for name in imported:
        for prefix in forbidden_prefixes:
            assert not name.startswith(prefix), f'forbidden import {name}'
        assert name == '__future__' \
            or name == 'term1_ai_worker' or name.startswith('term1_ai_worker.') \
            or name in ('hashlib', 'hmac', 'dataclasses', 'pathlib',
                        'backend') or name.startswith('backend.'), \
            f'unexpected import root: {name}'
    # no CLI, no main, no env-driven activation
    assert 'argparse' not in source and 'sys.argv' not in source
    assert 'os.environ' not in source and 'getenv' not in source
    functions = {node.name for node in ast.walk(tree)
                 if isinstance(node, ast.FunctionDef)}
    assert 'main' not in functions
    # the issuance seam is never referenced as a call anywhere in code
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            name = getattr(func, 'attr', None) or getattr(func, 'id', None)
            assert name != 'build_empirical_evidence_record'
    # operational roots never import the candidate
    inert_roots = (
        'backend/app/main.py',
        'backend/app/term1_c2/worker.py',
        'backend/app/term1_c2/worker_client.py',
        'backend/app/term1_c2/proposed_response.py',
        'backend/app/term1/inference_lifecycle.py',
        'backend/app/term1/assessments.py',
        'backend/app/term1/c2_api.py',
        'backend/app/term1/api.py',
        'term1_ai_worker/verify_local_bundle.py',
    )
    for rel in inert_roots:
        root_tree = ast.parse((REPO_ROOT / rel).read_text(encoding='utf-8'))
        for node in ast.walk(root_tree):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            else:
                continue
            for name in names:
                assert 'contemporary_admission_candidate' not in name, \
                    f'{rel} imports {name}'


def test_disabled_state_constants():
    assert cand.STATE == 'DISABLED'
    assert cand.OPERATIONAL_EFFECT == 'NONE'
    assert cand.ADMISSION == 'NOT_PERFORMED'
    assert cand.ISSUANCE == 'CLOSED'
    assert cand.RUNTIME_PERSISTENCE == 'NONE'
    assert cand.GOVERNANCE_STATE['HISTORICAL_ADMISSION'] == 'CLOSED'
    assert cand.GOVERNANCE_STATE['A2'] == 'NOT_RUN'
    assert cand.GOVERNANCE_STATE['G1'] == 'NOT_RATIFIED'
    assert cand.PROVENANCE_STATEMENTS == ('historical provenance: UNRESOLVED',
                                          'marker_provenance: UNRESOLVED')
    assert cand.RECORD_PROVENANCE_CONSTANT == 'HISTORICAL_UNRESOLVED'


# --------------------------------------------------------------------------- #
# 2. Gate ladder — fail closed at every step
# --------------------------------------------------------------------------- #

def test_gate_ladder_fail_closed(identity):
    with pytest.raises(cand.AdmissionRefusal) as exc:
        cand.evaluate_gates(None, None)
    assert exc.value.code == 'owner_grant_required'
    with pytest.raises(cand.AdmissionRefusal) as exc:
        cand.evaluate_gates(_grant(identity), None)
    assert exc.value.code == 'independent_review_required'
    with pytest.raises(cand.AdmissionRefusal) as exc:
        cand.evaluate_gates(b'{}', None)
    assert exc.value.code == 'owner_grant_malformed'
    # every structural input valid — STILL refused (the candidate is DISABLED)
    with pytest.raises(cand.AdmissionRefusal) as exc:
        cand.evaluate_gates(_grant(identity), _review(identity))
    assert exc.value.code == 'contemporary_admission_disabled'
    # issuance is a separate G6/ESC-class decision — unconditional refusal
    with pytest.raises(cand.AdmissionRefusal) as exc:
        cand.evaluate_issuance()
    assert exc.value.code == 'issuance_seam_closed'
    with pytest.raises(cand.AdmissionRefusal) as exc:
        cand.evaluate_issuance(commit='a' * 40, tree='b' * 40)
    assert exc.value.code == 'issuance_seam_closed'


def test_gate_binding_mismatches_refuse(identity):
    other = dict(identity, manifest_sha256='9' * 64)
    with pytest.raises(cand.AdmissionRefusal) as exc:
        cand.evaluate_gates(_grant(identity), _review(other))
    assert exc.value.code == 'review_artifact_binding_mismatch'
    with pytest.raises(cand.AdmissionRefusal) as exc:
        cand.evaluate_gates(_grant(identity),
                            _review(identity, bound_candidate='OTHER'))
    assert exc.value.code == 'review_candidate_mismatch'


def test_grant_and_review_structural_validation(identity):
    # tampered self-digest
    tampered = bytearray(_grant(identity))
    tampered[-3] = ord('0') if tampered[-3] != ord('0') else ord('1')
    with pytest.raises(cand.AdmissionRefusal) as exc:
        cand.verify_owner_grant(bytes(tampered))
    assert exc.value.code == 'owner_grant_malformed'
    # non-test-only records are structurally invalid for this candidate
    with pytest.raises(cand.AdmissionRefusal):
        cand.verify_owner_grant(_grant(identity, test_only=False))
    with pytest.raises(cand.AdmissionRefusal):
        cand.verify_independent_review(_review(identity, test_only='true'))
    # wrong candidate binding
    with pytest.raises(cand.AdmissionRefusal):
        cand.verify_owner_grant(_grant(identity, candidate='OTHER'))
    # inverted window
    with pytest.raises(cand.AdmissionRefusal):
        cand.verify_owner_grant(_grant(identity, issued_at_utc='2026-12-09T00:00:00Z',
                                       expires_at_utc='2026-12-02T00:00:00Z'))
    # path-like bundle name
    with pytest.raises(cand.AdmissionRefusal):
        cand.verify_owner_grant(_grant(identity,
                                       artifact_bundle_dir_name='../../etc'))
    # extra key (closed inventory)
    with pytest.raises(cand.AdmissionRefusal):
        cand.verify_owner_grant(_grant(identity, extra_field='x'))
    # scope outside the closed CA-R5-02 variants
    with pytest.raises(cand.AdmissionRefusal):
        cand.verify_independent_review(_review(identity, scope='other'))
    # negative revocation epoch
    with pytest.raises(cand.AdmissionRefusal):
        cand.verify_owner_grant(_grant(identity, revocation_epoch=-1))
    # non-integer epoch
    with pytest.raises(cand.AdmissionRefusal):
        cand.verify_owner_grant(_grant(identity, revocation_epoch='0'))


# --------------------------------------------------------------------------- #
# 3. Fabricated identity + producer record (accepted shapes, test material)
# --------------------------------------------------------------------------- #

def test_identity_fabrication_binds_authenticated_manifest(package, captured,
                                                            identity):
    import json
    manifest = json.loads(captured['manifest.json'])
    assert identity['manifest_sha256'] == hashlib.sha256(
        captured['manifest.json']).hexdigest()
    # a synthetic development package carries NO source binding: the
    # wire-contract placeholder, never an authenticated source digest
    assert identity['source_sha256'] == harness.SYNTHETIC_ARTIFACT_SOURCE_SHA256
    assert identity['model_id'] == manifest['model']['model_id']
    assert identity['panel_id'] == manifest['panel_contract']['panel_id']
    assert identity['panel_contract_sha256'] == \
        manifest['panel_contract']['contract_sha256']
    assert set(identity) == set(ch.IDENTITY_KEYS)


def test_producer_record_roundtrip_and_independence(identity):
    raw = cand.fabricate_producer_record(identity, evidence_key=EVIDENCE_KEY,
                                         created_at_utc=CREATED)
    versions = pc.parse_producer_compatibility_record(
        raw, signing_key=EVIDENCE_KEY, expected_identity=identity,
        require_candidate_pins=True)
    assert versions == pc.CANDIDATE_PINS
    # the bundle signing key must NOT be usable as the evidence key
    with pytest.raises(pc.ProducerCompatibilityRefusal) as exc:
        pc.parse_producer_compatibility_record(
            raw, signing_key=b'S' * 32, expected_identity=identity,
            require_candidate_pins=True)
    assert exc.value.code == 'producer_evidence_unauthenticated'
    # an identity conflict refuses
    with pytest.raises(pc.ProducerCompatibilityRefusal) as exc:
        pc.parse_producer_compatibility_record(
            raw, signing_key=EVIDENCE_KEY,
            expected_identity=dict(identity, model_id='other'),
            require_candidate_pins=True)
    assert exc.value.code == 'producer_evidence_conflict'


def test_evidence_key_must_be_independent_of_signing_key(package, captured,
                                                          identity):
    record = cand.fabricate_producer_record(identity,
                                            evidence_key=EVIDENCE_KEY,
                                            created_at_utc=CREATED)
    with pytest.raises(ch.Refusal) as exc:
        ch.evaluate_conditional(
            provenance='synthetic_fixture', route='producer', identity=identity,
            captured=captured, bundle_name=package.bundle_dir.name,
            signing_key=package.signing_key, producer_record=record,
            evidence_key=package.signing_key)
    assert exc.value.code == 'evidence_key_not_independent'


# --------------------------------------------------------------------------- #
# 4. Positive custody path (MOCKED-RUNTIME — never native evidence)
# --------------------------------------------------------------------------- #

def test_custody_pipeline_verifies_with_oracle(custody_execution):
    verdict = custody_execution.verdict()
    assert verdict['status'] == 'SYNTHETIC_CONDITIONAL_PIPELINE_VERIFIED'
    assert verdict['provenance'] == 'synthetic_fixture'
    assert verdict['route'] == 'producer'
    # CA-ADM-02 / R3-01 labelling: historical facts stay UNPROVEN
    assert verdict['historical_producer_versions'] == 'UNPROVEN'
    assert verdict['historical_reproducibility'] == 'UNPROVEN'
    assert verdict['clinical_validity'] == 'NOT_ASSESSED'
    assert verdict['runtime_persistence'] == 'NONE'
    # the synthetic package has no source binding; the report says so
    assert custody_execution.identity['source_sha256'] == \
        ea.SYNTHETIC_SOURCE_UNAUTHENTICATED
    # the ACCEPTED oracle component ran inside the independent numerics
    controls = custody_execution.controls
    assert controls.independent_numerics_passed is True
    assert controls.hmac_authenticated is True
    assert controls.exact_bytes_loaded is True
    assert controls.acceptance_verified is False  # dev package: no marker
    assert controls.windows_custody_verified is False  # not the owner host
    verified = [outcome for outcome in custody_execution.checks['fixtures']
                if outcome['status'] == 'VERIFIED']
    assert len(verified) == 2  # two complete fixtures; two abstain on missing
    assert all(outcome['coalitions_evaluated'] == 32 for outcome in verified)
    assert custody_execution.checks['fixture_count'] == 4


def test_historical_provenance_stays_unresolved(package, captured, identity,
                                                mocked_runtime):
    """The producer route with a historical provenance label refuses BEFORE
    any loading (accepted component behavior, re-asserted for the candidate)."""
    record = cand.fabricate_producer_record(identity, evidence_key=EVIDENCE_KEY,
                                            created_at_utc=CREATED)
    with pytest.raises(ch.Refusal) as exc:
        ch.evaluate_conditional(
            provenance='historical_artifact', route='producer',
            identity=identity, captured=captured,
            bundle_name=package.bundle_dir.name,
            signing_key=package.signing_key, producer_record=record,
            evidence_key=EVIDENCE_KEY)
    assert exc.value.code == 'historical_loading_not_ratified'


# --------------------------------------------------------------------------- #
# 5. Full disabled candidate run: gates recorded, zero persistence
# --------------------------------------------------------------------------- #

def test_full_disabled_candidate_run(package, identity, mocked_runtime):
    before = {path.relative_to(package.root)
              for path in package.root.rglob('*')}
    report = cand.run_disabled_candidate(
        package=package, owner_grant=_grant(identity),
        independent_review=_review(identity), evidence_key=EVIDENCE_KEY,
        token=TOKEN, created_at_utc=CREATED)
    after = {path.relative_to(package.root)
             for path in package.root.rglob('*')}

    # disabled invariants, enforced by the report constructor itself
    assert report.state == 'DISABLED'
    assert report.admission == 'NOT_PERFORMED'
    assert report.issuance == 'CLOSED'
    assert report.runtime_persistence == 'NONE'
    assert report.gates_refusal == 'contemporary_admission_disabled'
    assert report.issuance_refusal == 'issuance_seam_closed'
    assert report.ipc_validation == 'VALIDATED_PENDING_REVIEW'
    assert len(report.ipc_wire_result_sha256) == 64
    verdict = report.verdict()
    assert tuple(verdict['mandatory_statements']) == cand.PROVENANCE_STATEMENTS
    assert verdict['provenance_constant'] == 'HISTORICAL_UNRESOLVED'
    assert verdict['custody']['status'] == \
        'SYNTHETIC_CONDITIONAL_PIPELINE_VERIFIED'
    assert verdict['governance_state'] == cand.GOVERNANCE_STATE

    # zero persistence: the ONLY new file is the caller-root binding file;
    # no database file appears anywhere in the disposable artifact root
    assert after - before == {Path('contemporary_candidate_binding.json')}
    artifact_root = package.root
    assert not [path for path in artifact_root.rglob('*')
                if path.suffix in ('.sqlite', '.sqlite3', '.db')]


def test_full_run_refuses_unbound_grant_before_any_heavy_leg(package, identity,
                                                              mocked_runtime):
    foreign = dict(identity, manifest_sha256='9' * 64)
    with pytest.raises(cand.AdmissionRefusal) as exc:
        cand.run_disabled_candidate(
            package=package, owner_grant=_grant(foreign),
            independent_review=_review(foreign), evidence_key=EVIDENCE_KEY,
            token=TOKEN, created_at_utc=CREATED)
    assert exc.value.code == 'owner_grant_artifact_mismatch'
    with pytest.raises(cand.AdmissionRefusal) as exc:
        cand.run_disabled_candidate(
            package=package, owner_grant=_grant(identity),
            independent_review=_review(foreign), evidence_key=EVIDENCE_KEY,
            token=TOKEN, created_at_utc=CREATED)
    assert exc.value.code == 'review_artifact_binding_mismatch'
    with pytest.raises(cand.AdmissionRefusal) as exc:
        cand.run_disabled_candidate(
            package=package, owner_grant=None,
            independent_review=_review(identity), evidence_key=EVIDENCE_KEY,
            token=TOKEN, created_at_utc=CREATED)
    assert exc.value.code == 'owner_grant_malformed'


# --------------------------------------------------------------------------- #
# 6. Issuance seams stay closed; labelling enforced; amendments explicit
# --------------------------------------------------------------------------- #

def test_empirical_v1_issuer_stays_closed_after_candidate_runs(identity):
    for kwargs in ({}, {'execution': 'anything'},
                   {key: True for key in ea.EVIDENCE_BOOLEAN_KEYS}):
        with pytest.raises(ea.EmpiricalEvidenceRefusal) as exc:
            ea.build_empirical_evidence_record(**kwargs)
        assert exc.value.code == 'historical_evidence_issuance_closed'


def test_report_construction_enforces_disabled_labelling(identity):
    base = dict(candidate=cand.CANDIDATE, state=cand.STATE,
                admission=cand.ADMISSION, issuance=cand.ISSUANCE,
                runtime_persistence=cand.RUNTIME_PERSISTENCE,
                mandatory_statements=cand.PROVENANCE_STATEMENTS,
                provenance_constant=cand.RECORD_PROVENANCE_CONSTANT,
                custody_verdict={'status': 'SYNTHETIC_CONDITIONAL_PIPELINE_'
                                          'VERIFIED'},
                ipc_validation='VALIDATED_PENDING_REVIEW',
                ipc_wire_result_sha256='e' * 64,
                gates_refusal='contemporary_admission_disabled',
                issuance_refusal='issuance_seam_closed',
                artifact_manifest_sha256='f' * 64)
    with pytest.raises(cand.AdmissionRefusal):
        cand.CandidateRunReport(**{**base, 'state': 'ENABLED'})
    with pytest.raises(cand.AdmissionRefusal):
        cand.CandidateRunReport(**{**base, 'admission': 'PERFORMED'})
    with pytest.raises(cand.AdmissionRefusal):
        cand.CandidateRunReport(**{**base, 'issuance': 'ISSUED'})
    with pytest.raises(cand.AdmissionRefusal):
        cand.CandidateRunReport(**{**base, 'runtime_persistence': 'SQLITE'})
    with pytest.raises(cand.AdmissionRefusal):
        cand.CandidateRunReport(**{**base, 'gates_refusal': 'granted'})
    with pytest.raises(cand.AdmissionRefusal):
        cand.CandidateRunReport(**{**base, 'mandatory_statements': ()})
    with pytest.raises(cand.AdmissionRefusal):
        cand.CandidateRunReport(
            **{**base, 'provenance_constant': 'HISTORICAL_RESOLVED'})
    # the untouched report validates cleanly
    report = cand.CandidateRunReport(**base)
    assert report.verdict()['runtime_persistence'] == 'NONE'


def test_unresolved_labelling_is_structurally_enforced():
    good = {'mandatory_statements': list(cand.PROVENANCE_STATEMENTS),
            'provenance_constant': cand.RECORD_PROVENANCE_CONSTANT}
    assert cand.assert_unresolved_carried(good) == good
    for bad in ({'mandatory_statements': ['historical provenance: unresolved'],
                 'provenance_constant': cand.RECORD_PROVENANCE_CONSTANT},
                {'mandatory_statements': [],
                 'provenance_constant': cand.RECORD_PROVENANCE_CONSTANT},
                {'mandatory_statements': list(cand.PROVENANCE_STATEMENTS),
                 'provenance_constant': 'UNRESOLVED'},
                'not-a-record'):
        with pytest.raises(cand.AdmissionRefusal) as exc:
            cand.assert_unresolved_carried(bad)
        assert exc.value.code in ('unresolved_statement_missing',
                                  'provenance_constant_invalid')


def test_narrow_policy_amendments_are_explicit_and_not_waived():
    amendments = cand.NARROW_POLICY_AMENDMENTS
    assert len(amendments) >= 7
    ids = [entry['id'] for entry in amendments]
    assert len(ids) == len(set(ids))
    for entry in amendments:
        assert entry['status'] == 'PROPOSED_NOT_APPLIED'
        assert entry['waived'] is False
        assert entry['decision'] in ('SEPARATE_WRITTEN_OWNER_GRANT_REQUIRED',
                                     'OWNER_LOCAL_NATIVE_VERIFICATION_REQUIRED')
        assert len(entry['text']) > 80
        lowered = entry['text'].lower()
        assert ('not waived' in lowered or 'never' in lowered
                or 'not implemented' in lowered or 'not issuance' in lowered
                or 'not admission' in lowered), entry['id']
    assert cand.CA_ADM_DEPENDENCIES == ('CA-ADM-02', 'CA-ADM-03', 'CA-ADM-04',
                                        'CA-ADM-05')


def test_production_gates_stay_unmodified():
    """CA-ADM-05: the three production refusals in verify_local_bundle.py
    stay unmodified; the candidate never touches that module."""
    source = (REPO_ROOT / 'term1_ai_worker/verify_local_bundle.py').read_text(
        encoding='utf-8')
    for literal in ('producer_compatibility_unproven',
                    'producer_evidence_malformed',
                    'runtime_compatibility_unavailable'):
        assert literal in source
    candidate_source = (
        REPO_ROOT / 'term1_ai_worker/contemporary_admission_candidate.py'
    ).read_text(encoding='utf-8')
    assert 'verify_local_bundle' not in candidate_source
