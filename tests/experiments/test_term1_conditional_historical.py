"""Synthetic-only tests for the A1.2-R1 conditional historical interfaces.

Every artifact here is fabricated: simulated accepted bundles, test-only HMAC
keys, invented digests and synthetic authorization/evidence records. No
historical bundle, key, or private evidence is accessed. These tests prove the
conditional architecture's ordering, binding and refusal behavior; they do NOT
establish historical producer compatibility, historical reproducibility,
clinical validity, or authorization to load anything real.

AFR-1 evidence levels used below: unit tests exercise parsing/binding and
refusal logic with prebuilt values; only the genuine fabricated-bundle
end-to-end tests deserialize the actual synthetic model from the exact
captured authenticated bytes through the reviewed byte loader. None of these
tests is native-Windows custody evidence, and no synthetic result is A2
evidence.

R3-01 labelling: EVERY test in this module that monkeypatches
``term1_ai_worker.empirical_compatibility.candidate_runtime`` is MOCKED-RUNTIME
portable unit coverage — it exercises the pipeline logic, never the native
candidate runtime, on any interpreter (Linux 3.11.2 included). The dedicated
native acceptance selection lives in
``tests/experiments/test_term1_native_candidate_runtime.py`` and invokes the
real ``candidate_runtime()`` with no monkeypatching. Do not cite this module's
E2E/deserialization tests as native-runtime evidence.
"""
import ast
import hashlib
import hmac
import inspect
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from term1_ai_worker import conditional_historical as ch
from term1_ai_worker import empirical_authorization as ea
from term1_ai_worker import producer_compatibility as pc
from term1_ai_worker import strict_json
from ai.filesystem_security import ensure_private_directory
from ai.packaging import (
    get_or_create_local_signing_key, package_research_bundle,
    write_bundle_acceptance_marker,
)
from ai.panels import DA_A2_RESTING_PANEL
from ai.training import train_research_model
from ai.diagnostic_scope import DIAGNOSTIC_TARGET_BUNDLE
from tests.experiments.diagnostic_fixtures import (
    FAST_DIAGNOSTIC_CONFIG, make_simulated_accepted_bundle,
    make_synthetic_resting_cohort,
)
from tests.experiments.test_term1_independent_checks import _untrained_synthetic_predictor

REPO_ROOT = Path(__file__).resolve().parents[2]
NEW_MODULES = ('strict_json.py', 'producer_compatibility.py',
               'empirical_authorization.py', 'conditional_historical.py')
COMMIT = 'a' * 40
TREE = 'b' * 40
DEPLOYMENT = '123e4567-e89b-42d3-a456-426655440000'
AUTHORIZATION_ID = '123e4567-e89b-42d3-a456-426655440001'
OWNER_ID = 'SYNTHETIC-OWNER'
REVIEWER_ID = 'SYNTHETIC-REVIEWER'
ISSUED = '2026-11-30T00:00:00Z'
EXPIRES = '2026-12-02T00:00:00Z'
NOW = '2026-12-01T00:00:00Z'
EVIDENCE_KEY = b'E' * 32


def auth_boundary():
    return dict(authorization_commit=COMMIT, authorization_tree=TREE,
                now_utc=NOW, authorization_deployment_id=DEPLOYMENT,
                authorization_owner_id=OWNER_ID,
                authorization_reviewer_id=REVIEWER_ID)


# --------------------------------------------------------------------------- #
# Fixture helpers
# --------------------------------------------------------------------------- #

@pytest.fixture(scope='module')
def bundle(tmp_path_factory):
    return make_simulated_accepted_bundle(tmp_path_factory.mktemp('a12_bundle'))


@pytest.fixture(scope='module')
def captured(bundle):
    from term1_ai_worker.captured_bundle import INVENTORY
    return {name: (bundle.bundle_dir / name).read_bytes() for name in INVENTORY}


@pytest.fixture(scope='module')
def manifest(captured):
    return json.loads(captured['manifest.json'])


@pytest.fixture(scope='module')
def identity(bundle, captured, manifest):
    return {
        'bundle_dir_name': bundle.bundle_dir.name,
        'manifest_sha256': hashlib.sha256(captured['manifest.json']).hexdigest(),
        'source_sha256': manifest['research_authorization']['expected_source_sha256'],
        'model_id': manifest['model']['model_id'],
        'model_version': manifest['model']['model_version'],
        'protocol_id': manifest['model']['protocol_id'],
        'execution_profile': manifest['model']['execution_profile'],
        'panel_id': manifest['panel_contract']['panel_id'],
        'panel_version': manifest['panel_contract']['panel_version'],
        'panel_contract_sha256': manifest['panel_contract']['contract_sha256'],
    }


@pytest.fixture(scope='module')
def sibling_digests(captured):
    from term1_ai_worker.captured_bundle import SIBLINGS
    return {name: hashlib.sha256(captured[name]).hexdigest() for name in SIBLINGS}


@pytest.fixture(scope='module')
def synth_package(tmp_path_factory):
    """Unaccepted synthetic development package: manifest + six siblings only."""
    root = ensure_private_directory(tmp_path_factory.mktemp('a12_synth'))
    trusted_root = ensure_private_directory(root / 'trusted_bundles')
    key_dir = ensure_private_directory(root / 'private_keys')
    key_path = key_dir / 'synthetic_local_bundle_hmac_v1.key'
    signing_key = get_or_create_local_signing_key(key_path)
    records, labels = make_synthetic_resting_cohort()
    run = train_research_model(
        records, labels, DA_A2_RESTING_PANEL,
        model_id=DIAGNOSTIC_TARGET_BUNDLE['expected_model_id'],
        development_cohort_id='synthetic_cleveland',
        development_dataset_id='DA-A2:synthetic_test',
        synthetic_data_confirmed=True,
        config=FAST_DIAGNOSTIC_CONFIG,
    )
    bundle_dir = trusted_root / 'a12_r1_synthetic_package_v1'
    descriptor = package_research_bundle(run, bundle_dir, signing_key=signing_key)
    return SimpleNamespace(root=root, trusted_root=trusted_root, bundle_dir=bundle_dir,
                           key_path=key_path, signing_key=signing_key,
                           descriptor=descriptor)


@pytest.fixture(scope='module')
def synth_captured(synth_package):
    from term1_ai_worker.captured_bundle import SIBLINGS
    names = ('manifest.json', *SIBLINGS)
    return {name: (synth_package.bundle_dir / name).read_bytes() for name in names}


@pytest.fixture(scope='module')
def synth_manifest(synth_captured):
    return json.loads(synth_captured['manifest.json'])


@pytest.fixture(scope='module')
def synth_identity(synth_package, synth_captured, synth_manifest):
    return {
        'bundle_dir_name': synth_package.bundle_dir.name,
        'manifest_sha256': hashlib.sha256(synth_captured['manifest.json']).hexdigest(),
        'source_sha256': 'd' * 64,  # synthetic packages carry no research_authorization
        'model_id': synth_manifest['model']['model_id'],
        'model_version': synth_manifest['model']['model_version'],
        'protocol_id': synth_manifest['model']['protocol_id'],
        'execution_profile': synth_manifest['model']['execution_profile'],
        'panel_id': synth_manifest['panel_contract']['panel_id'],
        'panel_version': synth_manifest['panel_contract']['panel_version'],
        'panel_contract_sha256': synth_manifest['panel_contract']['contract_sha256'],
    }


@pytest.fixture(scope='module')
def synth_siblings(synth_captured):
    from term1_ai_worker.captured_bundle import SIBLINGS
    return {name: hashlib.sha256(synth_captured[name]).hexdigest() for name in SIBLINGS}


@pytest.fixture(scope='module')
def synth_context(synth_package):
    return {'bundle_dir': str(synth_package.bundle_dir),
            'trusted_root': str(synth_package.trusted_root)}


@pytest.fixture()
def accepted_synth_material(tmp_path, synth_package, synth_identity):
    """Accepted synthetic inventory: capture/auth pass, synthetic eligibility.

    A copy of the synthetic package whose manifest is extended with a
    synthetic-provenance research_authorization block (test-only source digest)
    and re-signed, then marked accepted. Capture and HMAC authentication pass;
    the synthetic load path must still refuse it.
    """
    import shutil
    from term1_ai_worker.captured_bundle import INVENTORY, SIBLINGS
    from ai.packaging import _compute_manifest_attestation_hmac

    dst = tmp_path / 'accepted_synth_variant'
    shutil.copytree(synth_package.bundle_dir, dst)
    manifest_path = dst / 'manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    manifest['research_authorization'] = {'expected_source_sha256': 'd' * 64}
    core = {k: v for k, v in manifest.items() if k != 'local_producer_attestation'}
    key_id, mac = _compute_manifest_attestation_hmac(core, synth_package.signing_key)
    manifest['local_producer_attestation']['key_id'] = key_id
    manifest['local_producer_attestation']['hmac_sha256'] = mac
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + '\n',
                             encoding='utf-8')
    write_bundle_acceptance_marker(
        dst, expected_source_sha256='d' * 64,
        accepted_by='SYNTHETIC TEST - NO HUMAN SIGNATURE',
        detail='Synthetic accepted-fixture control for A1.2-R1. No real source.')
    captured = {name: (dst / name).read_bytes() for name in INVENTORY}
    identity = dict(synth_identity)
    identity['bundle_dir_name'] = dst.name
    identity['manifest_sha256'] = hashlib.sha256(captured['manifest.json']).hexdigest()
    identity['source_sha256'] = 'd' * 64
    siblings = {name: hashlib.sha256(captured[name]).hexdigest() for name in SIBLINGS}
    return captured, identity, siblings


def _canonical(record):
    return json.dumps(record, sort_keys=True, separators=(',', ':'),
                      ensure_ascii=True, allow_nan=False).encode('utf-8')


def signed_authorization(identity, sibling_digests, key=EVIDENCE_KEY, **overrides):
    record = {
        'schema_version': ea.AUTH_SCHEMA_VERSION,
        'authorization_id': AUTHORIZATION_ID,
        'deployment_id': DEPLOYMENT,
        'owner_id': OWNER_ID,
        'reviewer_id': REVIEWER_ID,
        'issued_at_utc': ISSUED,
        'expires_at_utc': EXPIRES,
        'reviewed_commit': COMMIT,
        'reviewed_tree': TREE,
        'bundle_dir_name': identity['bundle_dir_name'],
        'manifest_sha256': identity['manifest_sha256'],
        'source_sha256': identity['source_sha256'],
        'model_id': identity['model_id'],
        'model_version': identity['model_version'],
        'protocol_id': identity['protocol_id'],
        'execution_profile': identity['execution_profile'],
        'panel_id': identity['panel_id'],
        'panel_version': identity['panel_version'],
        'panel_contract_sha256': identity['panel_contract_sha256'],
        'sibling_sha256s': dict(sibling_digests),
        'runtime_versions': dict(ea.CANDIDATE_PINS),
        'evidence_schema_version': ea.EVIDENCE_SCHEMA_VERSION,
    }
    record.update(overrides)
    core = dict(record)
    mac = hmac.new(key, ea.AUTH_HMAC_DOMAIN + _canonical(core), hashlib.sha256).hexdigest()
    record['attestation'] = {
        'scheme': ea.AUTH_ATTESTATION_SCHEME,
        'key_id': hashlib.sha256(key).hexdigest()[:16],
        'hmac_sha256': mac,
    }
    return _canonical(record)


def signed_producer_record(identity, key=EVIDENCE_KEY, **overrides):
    record = {
        'schema_version': pc.SCHEMA_VERSION,
        'created_at_utc': NOW,
        'bundle_dir_name': identity['bundle_dir_name'],
        'manifest_sha256': identity['manifest_sha256'],
        'source_sha256': identity['source_sha256'],
        'model_id': identity['model_id'],
        'model_version': identity['model_version'],
        'protocol_id': identity['protocol_id'],
        'execution_profile': identity['execution_profile'],
        'panel_id': identity['panel_id'],
        'panel_version': identity['panel_version'],
        'panel_contract_sha256': identity['panel_contract_sha256'],
        'producer_run_id': 'SYNTHETIC-PRODUCER-RUN',
        'producer_versions': dict(pc.CANDIDATE_PINS),
        'historical_evidence_sha256': 'c' * 64,
        'historical_evidence_kind': 'SYNTHETIC_TEST_RECORD',
        'binding_evidence_sha256': 'd' * 64,
        'binding_method': 'SYNTHETIC_TEST_BINDING',
        'independent_review_id': 'SYNTHETIC-REVIEW-0001',
    }
    record.update(overrides)
    core = dict(record)
    mac = hmac.new(key, pc.HMAC_DOMAIN + _canonical(core), hashlib.sha256).hexdigest()
    record['attestation'] = {
        'scheme': pc.ATTESTATION_SCHEME,
        'key_id': hashlib.sha256(key).hexdigest(),
        'hmac_sha256': mac,
    }
    return _canonical(record)


def parse_auth(raw, identity, **overrides):
    args = dict(signing_key=EVIDENCE_KEY, expected_identity=identity,
                expected_commit=COMMIT, expected_tree=TREE, now_utc=NOW,
                expected_deployment_id=DEPLOYMENT, expected_owner_id=OWNER_ID,
                expected_reviewer_id=REVIEWER_ID)
    args.update(overrides)
    return ea.parse_empirical_authorization_record(raw, **args)


def _test_only_evidence_record(identity, sibling_digests, **overrides):
    """TEST-ONLY schema fixture — a hand-written evidence-shaped dict.

    This constructs a PROPOSED-schema-valid record for testing the parsers and
    envelope machinery. It is NOT an execution report, it is NOT evidence of
    anything, it certifies no artifact and no execution, it is never admitted
    as historical A2 evidence, and it exists only in this test module. Every
    value below is invented test material.
    """
    trues = {key: True for key in ea.EVIDENCE_BOOLEAN_KEYS}
    record = {
        'schema_version': ea.EVIDENCE_SCHEMA_VERSION,
        'commit': COMMIT, 'tree': TREE, 'deployment_id': DEPLOYMENT,
        **{key: identity[key] for key in ea.IDENTITY_KEYS},
        'sibling_sha256s': dict(sibling_digests),
        'runtime_versions': dict(ea.CANDIDATE_PINS),
        **trues,
        'reference_status': 'NOT_AVAILABLE',
        'reference_evidence_sha256': None,
        'historical_producer_versions': 'UNPROVEN',
        'historical_reproducibility': 'UNPROVEN',
        'clinical_validity': 'NOT_ASSESSED',
        'runtime_persistence': 'NONE',
        'completed_at_utc': NOW,
        'review_record_sha256': 'e' * 64,
        'verdict': 'PASS',
    }
    record.update(overrides)
    return record


# --------------------------------------------------------------------------- #
# Strict JSON primitives
# --------------------------------------------------------------------------- #

def test_strict_json_rejects_duplicates_nonfinite_and_bounds():
    with pytest.raises(strict_json.StrictJsonRefusal):
        strict_json.bounded_json_object(b'{"a":1,"a":2}', max_bytes=1024, refusal_code='x')
    with pytest.raises(strict_json.StrictJsonRefusal):
        strict_json.bounded_json_object(b'{"a":NaN}', max_bytes=1024, refusal_code='x')
    with pytest.raises(strict_json.StrictJsonRefusal):
        strict_json.bounded_json_object(b'[1]', max_bytes=1024, refusal_code='x')
    with pytest.raises(strict_json.StrictJsonRefusal):
        strict_json.bounded_json_object(b' ' * 1025, max_bytes=1024, refusal_code='x')
    with pytest.raises(strict_json.StrictJsonRefusal):
        strict_json.bounded_json_object('{"a":1}', max_bytes=1024, refusal_code='x')


def test_strict_json_rfc3339_and_uuid4():
    assert strict_json.require_rfc3339_utc('2026-12-01T00:00:00Z', 'x') == '2026-12-01T00:00:00Z'
    for bad in ('2026-13-01T00:00:00Z', '2026-12-01 00:00:00', '2026-12-01T00:00:00+00:00',
                '2026-02-30T00:00:00Z'):
        with pytest.raises(strict_json.StrictJsonRefusal):
            strict_json.require_rfc3339_utc(bad, 'x')
    assert strict_json.require_uuid4(DEPLOYMENT, 'x') == DEPLOYMENT
    with pytest.raises(strict_json.StrictJsonRefusal):
        strict_json.require_uuid4('123e4567-e89b-12d3-a456-426655440000', 'x')  # not v4


def test_fixed_hmac_test_vectors():
    """Fixed independent vectors pinning domain bytes, serialization and key IDs."""
    key = bytes(range(32))
    assert hashlib.sha256(key).hexdigest()[:16] == '630dcd2966c43366'
    assert hashlib.sha256(key).hexdigest() == (
        '630dcd2966c4336691125448bbb25b4ff412a49c732db2c8abc1b8581bd710dd')
    assert strict_json.canonical_json({'b': 1, 'a': 'x'}) == b'{"a":"x","b":1}'
    assert ea.AUTH_HMAC_DOMAIN == b'cardioassist.term1.a2.empirical-authorization/v1\x00'
    assert pc.HMAC_DOMAIN == b'cardioassist.term1.producer-compatibility/v1\x00'
    assert ea.ENVELOPE_HMAC_DOMAIN == b'cardioassist.term1.a2.empirical-evidence/v1\x00'
    vector_a = strict_json.canonical_json({'vector': 'A12-R1-AUTH-TEST-VECTOR'})
    vector_p = strict_json.canonical_json({'vector': 'A12-R1-PROD-TEST-VECTOR'})
    vector_e = strict_json.canonical_json({'vector': 'A12-R1-ENVELOPE-TEST-VECTOR'})
    assert hmac.new(key, ea.AUTH_HMAC_DOMAIN + vector_a,
                    hashlib.sha256).hexdigest() == (
        'db826b643acdd3ce9828d0ab497f347809204ca8c8518a08b09969535e2cddb1')
    assert hmac.new(key, pc.HMAC_DOMAIN + vector_p,
                    hashlib.sha256).hexdigest() == (
        '0f0ea40760954075ba44ecf7b5f78617899d122e6b4a546886929f74c2f76588')
    assert hmac.new(key, ea.ENVELOPE_HMAC_DOMAIN + vector_e,
                    hashlib.sha256).hexdigest() == (
        '9c76e9e31367eb49c401a8e69417327fc74432dbb3d55f9c63c152b21605d04d')


# --------------------------------------------------------------------------- #
# Producer-compatibility record (proposed schema)
# --------------------------------------------------------------------------- #

def test_producer_record_round_trip(identity):
    record = signed_producer_record(identity)
    versions = pc.parse_producer_compatibility_record(
        record, signing_key=EVIDENCE_KEY, expected_identity=identity)
    assert versions == pc.CANDIDATE_PINS


def test_producer_record_rejects_tamper_and_wrong_key(identity):
    record = signed_producer_record(identity)
    tampered = record.replace(b'SYNTHETIC-PRODUCER-RUN', b'SYNTHETIC-PRODUCER-XUN')
    with pytest.raises(pc.ProducerCompatibilityRefusal) as exc:
        pc.parse_producer_compatibility_record(tampered, signing_key=EVIDENCE_KEY,
                                               expected_identity=identity)
    assert exc.value.code == 'producer_evidence_unauthenticated'
    with pytest.raises(pc.ProducerCompatibilityRefusal) as exc:
        pc.parse_producer_compatibility_record(record, signing_key=b'F' * 32,
                                               expected_identity=identity)
    assert exc.value.code == 'producer_evidence_unauthenticated'


def test_producer_record_identity_conflict(identity):
    record = signed_producer_record(identity)
    other = dict(identity); other['model_version'] = '9.9.9'
    with pytest.raises(pc.ProducerCompatibilityRefusal) as exc:
        pc.parse_producer_compatibility_record(record, signing_key=EVIDENCE_KEY,
                                               expected_identity=other)
    assert exc.value.code == 'producer_evidence_conflict'


def test_producer_record_version_mismatch_and_shape(identity):
    wrong = dict(pc.CANDIDATE_PINS); wrong['joblib'] = '1.4.3'
    record = signed_producer_record(identity, producer_versions=wrong)
    with pytest.raises(pc.ProducerCompatibilityRefusal) as exc:
        pc.parse_producer_compatibility_record(record, signing_key=EVIDENCE_KEY,
                                               expected_identity=identity)
    assert exc.value.code == 'producer_version_mismatch'
    for bad in (b'{}', b'[]', b'{"schema_version":1}'):
        with pytest.raises(pc.ProducerCompatibilityRefusal):
            pc.parse_producer_compatibility_record(bad, signing_key=EVIDENCE_KEY,
                                                   expected_identity=identity)


def test_producer_record_bounds_and_extra_keys(identity):
    record = signed_producer_record(identity)
    with pytest.raises(pc.ProducerCompatibilityRefusal):
        pc.parse_producer_compatibility_record(record + b' ' * (pc.MAX_RECORD_BYTES),
                                               signing_key=EVIDENCE_KEY,
                                               expected_identity=identity)
    doc = json.loads(record)
    doc['surprise'] = 'x'
    core = {k: v for k, v in doc.items() if k != 'attestation'}
    mac = hmac.new(EVIDENCE_KEY, pc.HMAC_DOMAIN + _canonical(core),
                   hashlib.sha256).hexdigest()
    doc['attestation'] = {'scheme': pc.ATTESTATION_SCHEME,
                          'key_id': hashlib.sha256(EVIDENCE_KEY).hexdigest(),
                          'hmac_sha256': mac}
    with pytest.raises(pc.ProducerCompatibilityRefusal) as exc:
        pc.parse_producer_compatibility_record(_canonical(doc),
                                               signing_key=EVIDENCE_KEY,
                                               expected_identity=identity)
    assert exc.value.code == 'producer_evidence_malformed'


# --------------------------------------------------------------------------- #
# Empirical authorization record (proposed schema)
# --------------------------------------------------------------------------- #

def test_authorization_round_trip(identity, sibling_digests):
    record = signed_authorization(identity, sibling_digests)
    parsed = parse_auth(record, identity)
    assert parsed['deployment_id'] == DEPLOYMENT
    assert parsed['runtime_versions'] == ea.CANDIDATE_PINS


def test_authorization_binding_mismatch(identity, sibling_digests):
    record = signed_authorization(identity, sibling_digests)
    with pytest.raises(ea.EmpiricalAuthorizationRefusal) as exc:
        parse_auth(record, identity, expected_commit='0' * 40)
    assert exc.value.code == 'empirical_authorization_conflict'
    with pytest.raises(ea.EmpiricalAuthorizationRefusal) as exc:
        parse_auth(record, identity, expected_tree='1' * 40)
    assert exc.value.code == 'empirical_authorization_conflict'


def test_authorization_expected_boundary_mismatch(identity, sibling_digests):
    """Caller-established boundary must match the authenticated record."""
    record = signed_authorization(identity, sibling_digests)
    with pytest.raises(ea.EmpiricalAuthorizationRefusal) as exc:
        parse_auth(record, identity,
                   expected_deployment_id='123e4567-e89b-42d3-a456-426655440099')
    assert exc.value.code == 'empirical_authorization_conflict'
    with pytest.raises(ea.EmpiricalAuthorizationRefusal) as exc:
        parse_auth(record, identity, expected_owner_id='OTHER-OWNER')
    assert exc.value.code == 'empirical_authorization_conflict'
    with pytest.raises(ea.EmpiricalAuthorizationRefusal) as exc:
        parse_auth(record, identity, expected_reviewer_id='OTHER-REVIEWER')
    assert exc.value.code == 'empirical_authorization_conflict'


def test_authorization_expiry_window(identity, sibling_digests):
    record = signed_authorization(identity, sibling_digests)
    with pytest.raises(ea.EmpiricalAuthorizationRefusal) as exc:
        parse_auth(record, identity, now_utc='2026-12-02T00:00:00Z')
    assert exc.value.code == 'empirical_authorization_expired'
    with pytest.raises(ea.EmpiricalAuthorizationRefusal) as exc:
        parse_auth(record, identity, now_utc='2026-11-29T00:00:00Z')
    assert exc.value.code == 'empirical_authorization_not_yet_valid'


def test_authorization_runtime_pins_and_siblings(identity, sibling_digests):
    wrong = dict(ea.CANDIDATE_PINS); wrong['numpy'] = '1.99.0'
    record = signed_authorization(identity, sibling_digests, runtime_versions=wrong)
    with pytest.raises(ea.EmpiricalAuthorizationRefusal) as exc:
        parse_auth(record, identity)
    assert exc.value.code == 'empirical_authorization_runtime_pin_mismatch'
    bad_siblings = dict(sibling_digests); bad_siblings['model.joblib'] = 'A' * 64
    record = signed_authorization(identity, bad_siblings)
    with pytest.raises(ea.EmpiricalAuthorizationRefusal):
        parse_auth(record, identity)
    missing = {k: v for k, v in sibling_digests.items() if k != 'protocol.md'}
    record = signed_authorization(identity, missing)
    with pytest.raises(ea.EmpiricalAuthorizationRefusal):
        parse_auth(record, identity)


def test_authorization_hmac_and_shape(identity, sibling_digests):
    record = signed_authorization(identity, sibling_digests)
    with pytest.raises(ea.EmpiricalAuthorizationRefusal) as exc:
        parse_auth(record, identity, signing_key=b'F' * 32)
    assert exc.value.code == 'empirical_authorization_unauthenticated'
    doc = json.loads(record)
    doc['owner_id'] = 'SERVICE/../escape'
    core = {k: v for k, v in doc.items() if k != 'attestation'}
    mac = hmac.new(EVIDENCE_KEY, ea.AUTH_HMAC_DOMAIN + _canonical(core),
                   hashlib.sha256).hexdigest()
    doc['attestation'] = {'scheme': ea.AUTH_ATTESTATION_SCHEME,
                          'key_id': hashlib.sha256(EVIDENCE_KEY).hexdigest()[:16],
                          'hmac_sha256': mac}
    with pytest.raises(ea.EmpiricalAuthorizationRefusal):
        parse_auth(_canonical(doc), identity)


# --------------------------------------------------------------------------- #
# Empirical evidence record (proposed schema) — execution-bound only
# --------------------------------------------------------------------------- #

def test_evidence_record_round_trip(identity, sibling_digests):
    record = _test_only_evidence_record(identity, sibling_digests)
    parsed = ea.parse_empirical_evidence_record(
        _canonical(record), expected_identity=identity,
        expected_commit=COMMIT, expected_tree=TREE,
        expected_deployment_id=DEPLOYMENT)
    assert parsed['verdict'] == 'PASS'
    assert parsed['reference_status'] == 'NOT_AVAILABLE'
    assert parsed['reference_evidence_sha256'] is None
    text = _canonical(record).decode()
    assert '\\' not in text and 'C:' not in text and '..' not in text


def test_evidence_authenticated_match_requires_digest(identity, sibling_digests):
    record = _test_only_evidence_record(identity, sibling_digests,
                                        reference_status='AUTHENTICATED_MATCH',
                                        reference_evidence_sha256='f' * 64)
    parsed = ea.parse_empirical_evidence_record(
        _canonical(record), expected_identity=identity,
        expected_commit=COMMIT, expected_tree=TREE,
        expected_deployment_id=DEPLOYMENT)
    assert parsed['reference_evidence_sha256'] == 'f' * 64
    with pytest.raises(ea.EmpiricalEvidenceRefusal):
        ea.parse_empirical_evidence_record(_canonical(
            _test_only_evidence_record(identity, sibling_digests,
                                       reference_status='AUTHENTICATED_MATCH',
                                       reference_evidence_sha256=None)))
    with pytest.raises(ea.EmpiricalEvidenceRefusal):
        ea.parse_empirical_evidence_record(_canonical(
            _test_only_evidence_record(identity, sibling_digests,
                                       reference_status='NOT_AVAILABLE',
                                       reference_evidence_sha256='f' * 64)))


def test_historical_evidence_issuance_is_unconditionally_closed():
    """R2-01: no production-shaped historical A2 issuer exists in this candidate."""
    for kwargs in ({}, {'execution': 'anything'},
                   {key: True for key in ea.EVIDENCE_BOOLEAN_KEYS},
                   {'commit': COMMIT, 'tree': TREE, 'deployment_id': DEPLOYMENT}):
        with pytest.raises(ea.EmpiricalEvidenceRefusal) as exc:
            ea.build_empirical_evidence_record(**kwargs)
        assert exc.value.code == 'historical_evidence_issuance_closed'


def test_all_true_synthetic_controls_cannot_mint_historical_evidence(identity,
                                                                     sibling_digests):
    """R2-01 regression: all-True synthetic controls mint nothing."""
    controls = ea.ExecutionControls(**{key: True for key in ea.EVIDENCE_BOOLEAN_KEYS})
    report = ea.SyntheticExecutionReport(
        provenance='synthetic_fixture', route='empirical',
        identity={key: identity[key] for key in ea.IDENTITY_KEYS},
        manifest_sha256=identity['manifest_sha256'],
        sibling_sha256s=dict(sibling_digests),
        tested_runtime=dict(ea.CANDIDATE_PINS),
        checks={'fixture_count': 4, 'fixtures': []}, controls=controls,
        authorization_id=AUTHORIZATION_ID)
    assert report.verdict()['historical_producer_versions'] == 'UNPROVEN'
    assert report.verdict()['runtime_persistence'] == 'NONE'
    with pytest.raises(ea.EmpiricalEvidenceRefusal) as exc:
        ea.build_empirical_evidence_record(
            execution=report, commit=COMMIT, tree=TREE,
            deployment_id=DEPLOYMENT, completed_at_utc=NOW,
            review_record_sha256='e' * 64)
    assert exc.value.code == 'historical_evidence_issuance_closed'


def test_relabeling_synthetic_object_does_not_establish_historical_execution(identity,
                                                                             sibling_digests):
    """R2-01 regression: a relabeled constructed object is not history."""
    trues = {key: True for key in ea.EVIDENCE_BOOLEAN_KEYS}
    controls = ea.ExecutionControls(**trues)
    base = dict(
        route='empirical',
        identity={key: identity[key] for key in ea.IDENTITY_KEYS},
        manifest_sha256=identity['manifest_sha256'],
        sibling_sha256s=dict(sibling_digests),
        tested_runtime=dict(ea.CANDIDATE_PINS),
        checks={'fixture_count': 4, 'fixtures': []}, controls=controls,
        authorization_id=AUTHORIZATION_ID)
    for relabeled in ('historical_artifact', 'HISTORICAL_ARTIFACT',
                      'real_artifact', 'historical', ''):
        with pytest.raises(ea.EmpiricalEvidenceRefusal) as exc:
            ea.SyntheticExecutionReport(provenance=relabeled, **base)
        assert exc.value.code == 'synthetic_execution_only'


def test_caller_metadata_cannot_substitute_for_execution_identity(
        synth_package, synth_captured, synth_identity, synth_siblings,
        synth_context, monkeypatch):
    """R2-01 regression: a caller-claimed source digest never reaches the report."""
    monkeypatch.setattr('term1_ai_worker.empirical_compatibility.candidate_runtime',
                        lambda: dict(ea.CANDIDATE_PINS))
    claimed = dict(synth_identity)
    claimed['source_sha256'] = 'f' * 64  # caller-invented "source evidence"
    auth = signed_authorization(claimed, synth_siblings)
    result = ch.evaluate_conditional(
        provenance='synthetic_fixture', identity=claimed, captured=synth_captured,
        bundle_name=claimed['bundle_dir_name'],
        signing_key=synth_package.signing_key, route='empirical',
        authorization=auth, **auth_boundary(), synthetic_context=synth_context,
        evidence_key=EVIDENCE_KEY)
    assert result.identity['source_sha256'] == 'SYNTHETIC_PACKAGE_SOURCE_UNAUTHENTICATED'


def test_evidence_from_pipeline_requires_exact_bools():
    trues = {key: True for key in ea.EVIDENCE_BOOLEAN_KEYS}
    assert ea.ExecutionControls.from_pipeline(**trues).as_dict() == trues
    for bad_value in (1, 'true', None):
        with pytest.raises(ea.EmpiricalEvidenceRefusal):
            ea.ExecutionControls.from_pipeline(**{**trues, 'lime_policy_passed': bad_value})
    with pytest.raises(ea.EmpiricalEvidenceRefusal):
        ea.ExecutionControls.from_pipeline(**{k: v for k, v in trues.items()
                                              if k != 'lime_policy_passed'})


def test_evidence_historical_literals_and_verdict(identity, sibling_digests):
    record = json.loads(_canonical(_test_only_evidence_record(identity, sibling_digests)))
    for key, literal in ea.EVIDENCE_LITERALS.items():
        doc = dict(record); doc[key] = 'PROVEN' if key.startswith('historical') else 'X'
        with pytest.raises(ea.EmpiricalEvidenceRefusal):
            ea.parse_empirical_evidence_record(_canonical(doc))


def test_evidence_rejects_extras_paths_and_oversize(identity, sibling_digests):
    record = json.loads(_canonical(_test_only_evidence_record(identity, sibling_digests)))
    doc = dict(record); doc['note'] = 'x'
    with pytest.raises(ea.EmpiricalEvidenceRefusal):
        ea.parse_empirical_evidence_record(_canonical(doc))
    doc = dict(record); doc['model_id'] = 'C:/escape/model.joblib'
    with pytest.raises(ea.EmpiricalEvidenceRefusal):
        ea.parse_empirical_evidence_record(_canonical(doc))
    with pytest.raises(ea.EmpiricalEvidenceRefusal):
        ea.parse_empirical_evidence_record(b' ' * (ea.MAX_EVIDENCE_BYTES + 1))


def test_evidence_boolean_is_exact(identity, sibling_digests):
    record = json.loads(_canonical(_test_only_evidence_record(identity, sibling_digests)))
    doc = dict(record); doc['hmac_authenticated'] = 1
    with pytest.raises(ea.EmpiricalEvidenceRefusal):
        ea.parse_empirical_evidence_record(_canonical(doc))


def test_evidence_deployment_binding_enforced(identity, sibling_digests):
    record = _test_only_evidence_record(identity, sibling_digests)
    with pytest.raises(ea.EmpiricalEvidenceRefusal) as exc:
        ea.parse_empirical_evidence_record(
            _canonical(record), expected_identity=identity,
            expected_commit=COMMIT, expected_tree=TREE,
            expected_deployment_id='123e4567-e89b-42d3-a456-426655440099')
    assert exc.value.code == 'empirical_evidence_conflict'


# --------------------------------------------------------------------------- #
# Evidence envelope (PROPOSED trust boundary; never A2 admission by itself)
# --------------------------------------------------------------------------- #

def build_envelope(record, authorization_id=AUTHORIZATION_ID, key=EVIDENCE_KEY):
    return ea.build_evidence_envelope(record, authorization_id=authorization_id,
                                      signing_key=key)


def parse_envelope(envelope, identity, sibling_digests, **overrides):
    args = dict(signing_key=EVIDENCE_KEY,
                expected_authorization_id=AUTHORIZATION_ID,
                expected_commit=COMMIT, expected_tree=TREE,
                expected_deployment_id=DEPLOYMENT,
                expected_identity=identity,
                expected_sibling_sha256s=sibling_digests,
                expected_review_record_sha256='e' * 64,
                expected_reference_status='NOT_AVAILABLE')
    args.update(overrides)
    return ea.parse_evidence_envelope(_canonical(envelope), **args)


def test_envelope_round_trip(identity, sibling_digests):
    record = _test_only_evidence_record(identity, sibling_digests)
    envelope = build_envelope(record)
    # The signed payload is the strict parser's output, never the caller's dict.
    assert envelope['payload'] == ea.parse_empirical_evidence_record(
        _canonical(record))
    assert envelope['attestation']['scheme'] == ea.ENVELOPE_ATTESTATION_SCHEME
    assert envelope['attestation']['key_id'] == hashlib.sha256(
        EVIDENCE_KEY).hexdigest()[:16]
    parsed = parse_envelope(envelope, identity, sibling_digests)
    assert parsed['verdict'] == 'PASS'


def test_envelope_build_requires_parser_valid_record(identity, sibling_digests):
    bad = _test_only_evidence_record(identity, sibling_digests)
    bad['hmac_authenticated'] = False
    with pytest.raises(ea.EmpiricalEvidenceRefusal):
        build_envelope(bad)
    bad2 = _test_only_evidence_record(identity, sibling_digests)
    bad2['verdict'] = 'MAYBE'
    with pytest.raises(ea.EmpiricalEvidenceRefusal):
        build_envelope(bad2)


def test_envelope_rejects_tampering_and_wrong_key(identity, sibling_digests):
    record = _test_only_evidence_record(identity, sibling_digests)
    envelope = build_envelope(record)
    tampered = json.loads(_canonical(envelope))
    tampered['payload']['commit'] = '0' * 40
    with pytest.raises(ea.EmpiricalEvidenceRefusal):
        parse_envelope(tampered, identity, sibling_digests)
    with pytest.raises(ea.EmpiricalEvidenceRefusal) as exc:
        parse_envelope(envelope, identity, sibling_digests,
                       signing_key=b'F' * 32)
    assert exc.value.code == 'empirical_evidence_unauthenticated'


def test_envelope_expected_bindings_enforced(identity, sibling_digests):
    record = _test_only_evidence_record(identity, sibling_digests)
    envelope = build_envelope(record)
    with pytest.raises(ea.EmpiricalEvidenceRefusal) as exc:
        parse_envelope(envelope, identity, sibling_digests,
                       expected_authorization_id='123e4567-e89b-42d3-a456-426655440099')
    assert exc.value.code == 'empirical_evidence_conflict'
    with pytest.raises(ea.EmpiricalEvidenceRefusal) as exc:
        parse_envelope(envelope, identity, sibling_digests, expected_commit='0' * 40)
    assert exc.value.code == 'empirical_evidence_conflict'
    with pytest.raises(ea.EmpiricalEvidenceRefusal) as exc:
        parse_envelope(envelope, identity, sibling_digests,
                       expected_review_record_sha256='0' * 64)
    assert exc.value.code == 'empirical_evidence_conflict'
    wrong_siblings = dict(sibling_digests); wrong_siblings['protocol.md'] = '0' * 64
    with pytest.raises(ea.EmpiricalEvidenceRefusal) as exc:
        parse_envelope(envelope, identity, sibling_digests,
                       expected_sibling_sha256s=wrong_siblings)
    assert exc.value.code == 'empirical_evidence_conflict'


def test_envelope_reference_expectation(identity, sibling_digests):
    record = _test_only_evidence_record(identity, sibling_digests,
                                        reference_status='AUTHENTICATED_MATCH',
                                        reference_evidence_sha256='f' * 64)
    envelope = build_envelope(record)
    parsed = parse_envelope(envelope, identity, sibling_digests,
                            expected_reference_status='AUTHENTICATED_MATCH',
                            expected_reference_evidence_sha256='f' * 64)
    assert parsed['reference_evidence_sha256'] == 'f' * 64
    # Missing expected identity / missing reference status are refused outright.
    with pytest.raises(ea.EmpiricalEvidenceRefusal) as exc:
        ea.parse_evidence_envelope(
            _canonical(envelope), signing_key=EVIDENCE_KEY,
            expected_authorization_id=AUTHORIZATION_ID,
            expected_commit=COMMIT, expected_tree=TREE,
            expected_deployment_id=DEPLOYMENT,
            expected_sibling_sha256s=sibling_digests,
            expected_review_record_sha256='e' * 64,
            expected_reference_status='AUTHENTICATED_MATCH',
            expected_reference_evidence_sha256='f' * 64)  # identity omitted
    assert exc.value.code == 'empirical_evidence_conflict'
    with pytest.raises(ea.EmpiricalEvidenceRefusal) as exc:
        parse_envelope(envelope, identity, sibling_digests,
                       expected_reference_status='UNSET')
    assert exc.value.code == 'empirical_evidence_conflict'
    # Reference downgrade: a NOT_AVAILABLE expectation cannot dodge a digest.
    with pytest.raises(ea.EmpiricalEvidenceRefusal) as exc:
        parse_envelope(envelope, identity, sibling_digests,
                       expected_reference_status='NOT_AVAILABLE',
                       expected_reference_evidence_sha256=None)
    assert exc.value.code == 'empirical_evidence_conflict'
    # Reference upgrade/dodge: AUTHENTICATED_MATCH must carry the exact digest.
    not_avail = _test_only_evidence_record(identity, sibling_digests)
    env_na = build_envelope(not_avail)
    with pytest.raises(ea.EmpiricalEvidenceRefusal) as exc:
        parse_envelope(env_na, identity, sibling_digests,
                       expected_reference_status='AUTHENTICATED_MATCH',
                       expected_reference_evidence_sha256='f' * 64)
    assert exc.value.code == 'empirical_evidence_conflict'
    with pytest.raises(ea.EmpiricalEvidenceRefusal) as exc:
        parse_envelope(env_na, identity, sibling_digests,
                       expected_reference_status='NOT_AVAILABLE',
                       expected_reference_evidence_sha256='f' * 64)
    assert exc.value.code == 'empirical_evidence_conflict'
    with pytest.raises(ea.EmpiricalEvidenceRefusal) as exc:
        parse_envelope(envelope, identity, sibling_digests,
                       expected_reference_status='AUTHENTICATED_MATCH')  # digest missing
    assert exc.value.code == 'empirical_evidence_conflict'
    with pytest.raises(ea.EmpiricalEvidenceRefusal) as exc:
        parse_envelope(envelope, identity, sibling_digests,
                       expected_reference_status='AUTHENTICATED_MATCH',
                       expected_reference_evidence_sha256='0' * 64)
    assert exc.value.code == 'empirical_evidence_conflict'


def test_envelope_build_rejects_bad_key_and_authorization(identity, sibling_digests):
    record = _test_only_evidence_record(identity, sibling_digests)
    with pytest.raises(ea.EmpiricalEvidenceRefusal):
        ea.build_evidence_envelope(record, authorization_id=AUTHORIZATION_ID,
                                   signing_key=b'short')
    with pytest.raises(ea.EmpiricalEvidenceRefusal):
        ea.build_evidence_envelope(record,
                                   authorization_id='not-a-uuid',
                                   signing_key=EVIDENCE_KEY)
    with pytest.raises(ea.EmpiricalEvidenceRefusal):
        ea.build_evidence_envelope({'schema_version': 'nope'},
                                   authorization_id=AUTHORIZATION_ID,
                                   signing_key=EVIDENCE_KEY)


# --------------------------------------------------------------------------- #
# Orchestrator: capture, quarantine, handoff, pins, historical gate
# --------------------------------------------------------------------------- #

def test_quarantine_fast_path_precedes_inventory(identity, captured):
    planted = dict(captured)
    planted['QUARANTINED_DO_NOT_TRUST.json'] = b'{"quarantine":true}'
    with pytest.raises(ch.Refusal) as exc:
        ch.require_quarantine_free(planted)
    assert exc.value.code == 'quarantine_sentinel_present'
    with pytest.raises(ch.Refusal) as exc:
        ch.evaluate_conditional(
            provenance='synthetic_fixture', identity=identity, captured=planted,
            bundle_name=identity['bundle_dir_name'], signing_key=b'x' * 32,
            route='empirical')
    assert exc.value.code == 'quarantine_sentinel_present'


def test_exact_runtime_pins():
    assert ch.exact_runtime_pins(dict(ea.CANDIDATE_PINS)) == ea.CANDIDATE_PINS
    bad = dict(ea.CANDIDATE_PINS); bad['python'] = '3.12.10'
    with pytest.raises(ch.Refusal) as exc:
        ch.exact_runtime_pins(bad)
    assert exc.value.code == 'runtime_pin_mismatch'
    with pytest.raises(ch.Refusal):
        ch.exact_runtime_pins({'python': '3.12.9'})


def test_handoff_requires_pin_and_match(identity, captured, bundle):
    marker_sha = hashlib.sha256(captured['POST_RUN_ACCEPTANCE.json']).hexdigest()
    assert ch.verify_stage_handoff(captured, dict(captured), identity=identity,
                                   expected_marker_sha256=marker_sha,
                                   signing_key=bundle.signing_key) is True
    with pytest.raises(ch.Refusal) as exc:
        ch.verify_stage_handoff(captured, dict(captured), identity=identity,
                                expected_marker_sha256='0' * 64,
                                signing_key=bundle.signing_key)
    assert exc.value.code == 'stage_handoff_failed'
    staged = dict(captured); staged['protocol.md'] = b'tampered'
    with pytest.raises(ch.Refusal) as exc:
        ch.verify_stage_handoff(captured, staged, identity=identity,
                                expected_marker_sha256=marker_sha,
                                signing_key=bundle.signing_key)
    assert exc.value.code == 'stage_handoff_failed'


def test_historical_provenance_refuses_before_deserialization(identity, captured,
                                                              sibling_digests, bundle,
                                                              monkeypatch):
    invoked = []

    def spy(_self):
        invoked.append(True)
        raise AssertionError('synthetic loader must not run for historical provenance')

    monkeypatch.setattr(
        'ai.inference.ResearchCadPredictor.from_verified_synthetic_bytes', spy)
    auth = signed_authorization(identity, sibling_digests)
    with pytest.raises(ch.Refusal) as exc:
        ch.evaluate_conditional(
            provenance='historical_artifact', identity=identity, captured=captured,
            bundle_name=identity['bundle_dir_name'],
            signing_key=bundle.signing_key, route='empirical',
            authorization=auth, **auth_boundary(), evidence_key=EVIDENCE_KEY)
    assert exc.value.code == 'historical_loading_not_ratified'
    assert invoked == []


def test_empirical_route_requires_authorization(identity, captured, bundle):
    with pytest.raises(ch.Refusal) as exc:
        ch.evaluate_conditional(
            provenance='synthetic_fixture', identity=identity, captured=captured,
            bundle_name=identity['bundle_dir_name'],
            signing_key=bundle.signing_key, route='empirical')
    assert exc.value.code == 'empirical_authorization_missing'
    with pytest.raises(ch.Refusal) as exc:
        ch.evaluate_conditional(
            provenance='synthetic_fixture', identity=identity, captured=captured,
            bundle_name=identity['bundle_dir_name'],
            signing_key=bundle.signing_key, route='producer')
    assert exc.value.code == 'producer_compatibility_unproven'


def test_evidence_key_is_required(identity, captured, sibling_digests, bundle):
    auth = signed_authorization(identity, sibling_digests)
    with pytest.raises(ch.Refusal) as exc:
        ch.evaluate_conditional(
            provenance='synthetic_fixture', identity=identity, captured=captured,
            bundle_name=identity['bundle_dir_name'],
            signing_key=bundle.signing_key, route='empirical',
            authorization=auth, **auth_boundary())
    assert exc.value.code == 'evidence_key_missing'
    record = signed_producer_record(identity)
    with pytest.raises(ch.Refusal) as exc:
        ch.evaluate_conditional(
            provenance='synthetic_fixture', identity=identity, captured=captured,
            bundle_name=identity['bundle_dir_name'],
            signing_key=bundle.signing_key, route='producer',
            producer_record=record)
    assert exc.value.code == 'evidence_key_missing'
    with pytest.raises(ch.Refusal) as exc:
        ch.evaluate_conditional(
            provenance='synthetic_fixture', identity=identity, captured=captured,
            bundle_name=identity['bundle_dir_name'],
            signing_key=bundle.signing_key, route='producer',
            producer_record=record, evidence_key=bundle.signing_key)
    assert exc.value.code == 'evidence_key_not_independent'


def test_evidence_key_independent_of_signing_key(identity, captured, sibling_digests,
                                                 bundle):
    auth = signed_authorization(identity, sibling_digests)
    with pytest.raises(ch.Refusal) as exc:
        ch.evaluate_conditional(
            provenance='synthetic_fixture', identity=identity, captured=captured,
            bundle_name=identity['bundle_dir_name'],
            signing_key=bundle.signing_key, route='empirical',
            authorization=auth, **auth_boundary(), evidence_key=bundle.signing_key)
    assert exc.value.code == 'evidence_key_not_independent'


def test_capture_refusals_surface_with_codes(identity, captured, bundle):
    tampered = dict(captured); tampered['model.joblib'] = b'\x00' * 16
    with pytest.raises(ch.Refusal) as exc:
        ch.evaluate_conditional(
            provenance='historical_artifact', identity=identity, captured=tampered,
            bundle_name=identity['bundle_dir_name'], signing_key=bundle.signing_key,
            route='empirical')
    assert exc.value.code.startswith('captured_bundle_')


def test_stage_handoff_pairing_required(identity, captured, bundle):
    with pytest.raises(ch.Refusal) as exc:
        ch.evaluate_conditional(
            provenance='synthetic_fixture', identity=identity, captured=captured,
            bundle_name=identity['bundle_dir_name'], signing_key=bundle.signing_key,
            route='empirical', staged=dict(captured))
    assert exc.value.code == 'invalid_input'


def test_signature_has_no_caller_loader():
    params = inspect.signature(ch.evaluate_conditional).parameters
    assert 'predictor_loader' not in params


def test_authorization_rejects_unknown_evidence_route_value(identity, captured, bundle):
    with pytest.raises(ch.Refusal) as exc:
        ch.evaluate_conditional(
            provenance='synthetic_fixture', identity=identity, captured=captured,
            bundle_name=identity['bundle_dir_name'], signing_key=bundle.signing_key,
            route='self_attested')
    assert exc.value.code == 'invalid_input'


# --------------------------------------------------------------------------- #
# F01 — A12-bound six digests, manifest identity, mismatch controls
# --------------------------------------------------------------------------- #

def _loader_spy(monkeypatch):
    invoked = []

    def spy(*_args, **_kwargs):
        invoked.append(True)
        raise AssertionError('synthetic loader must not be invoked')

    monkeypatch.setattr(
        'ai.inference.ResearchCadPredictor.from_verified_synthetic_bytes', spy)
    return invoked


def test_manifest_identity_mismatch_refused_before_load(synth_package, synth_captured,
                                                        synth_identity, synth_siblings,
                                                        synth_context, monkeypatch):
    invoked = _loader_spy(monkeypatch)
    monkeypatch.setattr('term1_ai_worker.empirical_compatibility.candidate_runtime',
                        lambda: dict(ea.CANDIDATE_PINS))
    wrong_values = {
        'model_id': 'synth_wrong_model',
        'model_version': '9.9.9',
        'protocol_id': 'synthetic_wrong_protocol',
        'execution_profile': 'SYNTHETIC_WRONG_PROFILE',
        'panel_id': 'wrong_panel',
        'panel_version': '9.9.9',
        'panel_contract_sha256': 'f' * 64,
    }
    for key, wrong in wrong_values.items():
        identity = dict(synth_identity); identity[key] = wrong
        auth = signed_authorization(identity, synth_siblings)
        with pytest.raises(ch.Refusal) as exc:
            ch.evaluate_conditional(
                provenance='synthetic_fixture', identity=identity,
                captured=synth_captured, bundle_name=identity['bundle_dir_name'],
                signing_key=synth_package.signing_key, route='empirical',
                authorization=auth, **auth_boundary(), synthetic_context=synth_context,
                evidence_key=EVIDENCE_KEY)
        assert exc.value.code == 'manifest_identity_mismatch', key
    assert invoked == []


@pytest.mark.parametrize('sibling', ('model.joblib', 'preprocessing.json',
                                     'calibration.json', 'shap_background.json',
                                     'evaluation_summary.json', 'protocol.md'))
def test_sibling_digest_binding_enforced_before_load(synth_package, synth_captured,
                                                     synth_identity, synth_siblings,
                                                     synth_context, monkeypatch,
                                                     sibling):
    """A correctly authenticated authorization whose six digests mismatch."""
    invoked = _loader_spy(monkeypatch)
    monkeypatch.setattr('term1_ai_worker.empirical_compatibility.candidate_runtime',
                        lambda: dict(ea.CANDIDATE_PINS))
    bad = dict(synth_siblings); bad[sibling] = '0' * 64
    # Re-sign with the evidence key: cryptographically valid, semantically wrong.
    auth = signed_authorization(synth_identity, bad)
    with pytest.raises(ch.Refusal) as exc:
        ch.evaluate_conditional(
            provenance='synthetic_fixture', identity=synth_identity,
            captured=synth_captured, bundle_name=synth_identity['bundle_dir_name'],
            signing_key=synth_package.signing_key, route='empirical',
            authorization=auth, **auth_boundary(), synthetic_context=synth_context,
            evidence_key=EVIDENCE_KEY)
    assert exc.value.code == 'sibling_digest_mismatch'
    assert invoked == []


def test_authenticated_authorization_for_wrong_bundle_refused(synth_package,
                                                              synth_captured,
                                                              synth_identity,
                                                              synth_siblings,
                                                              synth_context,
                                                              monkeypatch, bundle,
                                                              captured):
    """Authorization validly signed for bundle A must not admit bundle B."""
    from term1_ai_worker.captured_bundle import SIBLINGS
    invoked = _loader_spy(monkeypatch)
    monkeypatch.setattr('term1_ai_worker.empirical_compatibility.candidate_runtime',
                        lambda: dict(ea.CANDIDATE_PINS))
    manifest_b = json.loads(captured['manifest.json'])
    identity_b = {
        'bundle_dir_name': bundle.bundle_dir.name,
        'manifest_sha256': hashlib.sha256(captured['manifest.json']).hexdigest(),
        'source_sha256': manifest_b['research_authorization']['expected_source_sha256'],
        'model_id': manifest_b['model']['model_id'],
        'model_version': manifest_b['model']['model_version'],
        'protocol_id': manifest_b['model']['protocol_id'],
        'execution_profile': manifest_b['model']['execution_profile'],
        'panel_id': manifest_b['panel_contract']['panel_id'],
        'panel_version': manifest_b['panel_contract']['panel_version'],
        'panel_contract_sha256': manifest_b['panel_contract']['contract_sha256'],
    }
    siblings_b = {name: hashlib.sha256(captured[name]).hexdigest() for name in SIBLINGS}
    # Validly signed authorization for bundle B, presented for the synth package.
    auth = signed_authorization(identity_b, siblings_b)
    with pytest.raises(ch.Refusal) as exc:
        ch.evaluate_conditional(
            provenance='synthetic_fixture', identity=synth_identity,
            captured=synth_captured, bundle_name=synth_identity['bundle_dir_name'],
            signing_key=synth_package.signing_key, route='empirical',
            authorization=auth, **auth_boundary(), synthetic_context=synth_context,
            evidence_key=EVIDENCE_KEY)
    assert exc.value.code == 'empirical_authorization_conflict'
    assert invoked == []


# --------------------------------------------------------------------------- #
# F02 — authenticated synthetic-only eligibility before any synthetic load
# --------------------------------------------------------------------------- #

def test_real_shaped_accepted_bundle_refused_before_load(identity, captured,
                                                         sibling_digests, bundle,
                                                         monkeypatch):
    invoked = _loader_spy(monkeypatch)
    auth = signed_authorization(identity, sibling_digests)
    with pytest.raises(ch.Refusal) as exc:
        ch.evaluate_conditional(
            provenance='synthetic_fixture', identity=identity, captured=captured,
            bundle_name=identity['bundle_dir_name'],
            signing_key=bundle.signing_key, route='empirical',
            authorization=auth, **auth_boundary(), evidence_key=EVIDENCE_KEY)
    assert exc.value.code == 'synthetic_eligibility_not_authenticated'
    assert invoked == []


def test_accepted_synthetic_inventory_refused_before_load(accepted_synth_material,
                                                          synth_package,
                                                          monkeypatch):
    captured, identity, siblings = accepted_synth_material
    invoked = _loader_spy(monkeypatch)
    monkeypatch.setattr('term1_ai_worker.empirical_compatibility.candidate_runtime',
                        lambda: dict(ea.CANDIDATE_PINS))
    auth = signed_authorization(identity, siblings)
    with pytest.raises(ch.Refusal) as exc:
        ch.evaluate_conditional(
            provenance='synthetic_fixture', identity=identity, captured=captured,
            bundle_name=identity['bundle_dir_name'],
            signing_key=synth_package.signing_key, route='empirical',
            authorization=auth, **auth_boundary(),
            synthetic_context={'bundle_dir': identity['bundle_dir_name'],
                               'trusted_root': '.'},
            evidence_key=EVIDENCE_KEY)
    assert exc.value.code == 'synthetic_eligibility_not_authenticated'
    assert invoked == []


def test_synthetic_eligibility_unit_contract():
    ok = {'eligibility': {'synthetic_only': True}, 'research_authorization': None}
    assert ch._synthetic_eligibility(ok, 'synthetic_package') is True
    with pytest.raises(ch.Refusal):
        ch._synthetic_eligibility(
            {'eligibility': {'synthetic_only': False}, 'research_authorization': None},
            'synthetic_package')
    with pytest.raises(ch.Refusal):
        ch._synthetic_eligibility(
            {'eligibility': {'synthetic_only': True},
             'research_authorization': {'expected_source_sha256': 'd' * 64}},
            'synthetic_package')
    with pytest.raises(ch.Refusal):
        ch._synthetic_eligibility({}, 'synthetic_package')


# --------------------------------------------------------------------------- #
# F03 — genuine fabricated-bundle end-to-end evidence (synthetic only)
# --------------------------------------------------------------------------- #

def test_genuine_synthetic_e2e_empirical_route(synth_package, synth_captured,
                                               synth_identity, synth_siblings,
                                               synth_context, monkeypatch):
    """MOCKED RUNTIME (portable): runtime gate monkeypatched to CANDIDATE_PINS.

    Deserializes the actual synthetic model from the authenticated bytes, but the
    measured runtime is substituted; NOT native-runtime evidence. Native selection:
    tests/experiments/test_term1_native_candidate_runtime.py.
    """
    monkeypatch.setattr('term1_ai_worker.empirical_compatibility.candidate_runtime',
                        lambda: dict(ea.CANDIDATE_PINS))
    auth = signed_authorization(synth_identity, synth_siblings)
    result = ch.evaluate_conditional(
        provenance='synthetic_fixture', identity=synth_identity,
        captured=synth_captured, bundle_name=synth_identity['bundle_dir_name'],
        signing_key=synth_package.signing_key, route='empirical',
        authorization=auth, **auth_boundary(), synthetic_context=synth_context,
        evidence_key=EVIDENCE_KEY)
    assert isinstance(result, ea.SyntheticExecutionReport)
    assert result.provenance == 'synthetic_fixture' and result.route == 'empirical'
    assert result.manifest_sha256 == synth_identity['manifest_sha256']
    assert result.sibling_sha256s == synth_siblings
    assert result.tested_runtime == ea.CANDIDATE_PINS
    assert result.authorization_id == AUTHORIZATION_ID
    controls = result.controls
    assert controls.hmac_authenticated is True
    assert controls.acceptance_verified is False  # synthetic package: no marker
    assert controls.quarantine_absent is True
    assert controls.windows_custody_verified is False  # not native custody
    assert controls.exact_bytes_loaded is True
    assert controls.warnings_strict is True
    assert controls.fixed_fixtures_passed is True
    assert controls.independent_numerics_passed is True
    assert controls.lime_policy_passed is True
    assert controls.repeatability_passed is True
    assert controls.missingness_passed is True
    assert controls.refusal_controls_passed is False
    checks = result.checks
    assert checks['fixture_count'] == 4
    verified = [f for f in checks['fixtures'] if f['status'] == 'VERIFIED']
    abstained = [f for f in checks['fixtures']
                 if f['status'] == 'ABSTAINED_OPTIONAL_FIELD_MISSING']
    assert len(verified) == 2 and len(abstained) == 2
    for outcome in verified:
        assert outcome['coalitions_evaluated'] == 32
        assert isinstance(outcome['max_abs_discrepancy'], float)
        assert outcome['max_abs_discrepancy'] >= 0.0
        assert outcome['repeatable'] is True
    verdict = result.verdict()
    assert verdict['status'] == 'SYNTHETIC_CONDITIONAL_PIPELINE_VERIFIED'
    assert verdict['historical_producer_versions'] == 'UNPROVEN'
    assert verdict['historical_reproducibility'] == 'UNPROVEN'
    assert verdict['clinical_validity'] == 'NOT_ASSESSED'
    assert verdict['runtime_persistence'] == 'NONE'


def test_genuine_synthetic_e2e_producer_route(synth_package, synth_captured,
                                              synth_identity, synth_siblings,
                                              synth_context, monkeypatch):
    """MOCKED RUNTIME (portable): measured runtime substituted; not native evidence."""
    monkeypatch.setattr('term1_ai_worker.empirical_compatibility.candidate_runtime',
                        lambda: dict(ea.CANDIDATE_PINS))
    record = signed_producer_record(synth_identity)
    result = ch.evaluate_conditional(
        provenance='synthetic_fixture', identity=synth_identity,
        captured=synth_captured, bundle_name=synth_identity['bundle_dir_name'],
        signing_key=synth_package.signing_key, route='producer',
        producer_record=record, synthetic_context=synth_context,
        evidence_key=EVIDENCE_KEY)
    assert result.route == 'producer' and result.authorization_id is None
    assert result.controls.exact_bytes_loaded is True
    assert result.checks['fixture_count'] == 4


def test_deserialization_consumes_captured_bytes_only(synth_package, synth_captured,
                                                      synth_identity, synth_siblings,
                                                      synth_context, monkeypatch):
    """MOCKED RUNTIME (portable): runtime gate substituted; proves only byte-binding."""
    import io
    import ai.inference as inference

    monkeypatch.setattr('term1_ai_worker.empirical_compatibility.candidate_runtime',
                        lambda: dict(ea.CANDIDATE_PINS))
    original_load = inference.joblib.load
    seen = []

    def spy(source):
        assert isinstance(source, io.BytesIO)
        assert source.getvalue() == synth_captured['model.joblib']
        seen.append(source.getvalue())
        return original_load(source)

    monkeypatch.setattr(inference.joblib, 'load', spy)
    auth = signed_authorization(synth_identity, synth_siblings)
    result = ch.evaluate_conditional(
        provenance='synthetic_fixture', identity=synth_identity,
        captured=synth_captured, bundle_name=synth_identity['bundle_dir_name'],
        signing_key=synth_package.signing_key, route='empirical',
        authorization=auth, **auth_boundary(), synthetic_context=synth_context,
        evidence_key=EVIDENCE_KEY)
    assert seen == [synth_captured['model.joblib']]
    assert result.controls.exact_bytes_loaded is True


def test_warnings_scope_active_during_real_deserialization(synth_package,
                                                           synth_captured,
                                                           synth_identity,
                                                           synth_siblings,
                                                           synth_context,
                                                           monkeypatch):
    """MOCKED RUNTIME (portable): runtime gate substituted; proves only warnings-scope behavior."""
    import warnings as _warnings
    import ai.inference as inference
    from sklearn.exceptions import InconsistentVersionWarning

    monkeypatch.setattr('term1_ai_worker.empirical_compatibility.candidate_runtime',
                        lambda: dict(ea.CANDIDATE_PINS))
    entered = []

    def noisy_load(source):
        entered.append(True)
        _warnings.warn(InconsistentVersionWarning(
            estimator_name='synthetic', current_sklearn_version='1.6.1',
            original_sklearn_version='0.0.0'))
        return None

    monkeypatch.setattr(inference.joblib, 'load', noisy_load)
    auth = signed_authorization(synth_identity, synth_siblings)
    with pytest.raises(InconsistentVersionWarning):
        ch.evaluate_conditional(
            provenance='synthetic_fixture', identity=synth_identity,
            captured=synth_captured, bundle_name=synth_identity['bundle_dir_name'],
            signing_key=synth_package.signing_key, route='empirical',
            authorization=auth, **auth_boundary(), synthetic_context=synth_context,
            evidence_key=EVIDENCE_KEY)
    assert entered == [True]


def test_genuine_synthetic_execution_cannot_mint_evidence(synth_package, synth_captured,
                                                          synth_identity,
                                                          synth_siblings,
                                                          synth_context,
                                                          monkeypatch):
    """R2-01: even a real synthetic execution mints nothing — issuance is closed."""
    monkeypatch.setattr('term1_ai_worker.empirical_compatibility.candidate_runtime',
                        lambda: dict(ea.CANDIDATE_PINS))
    auth = signed_authorization(synth_identity, synth_siblings)
    result = ch.evaluate_conditional(
        provenance='synthetic_fixture', identity=synth_identity,
        captured=synth_captured, bundle_name=synth_identity['bundle_dir_name'],
        signing_key=synth_package.signing_key, route='empirical',
        authorization=auth, **auth_boundary(), synthetic_context=synth_context,
        evidence_key=EVIDENCE_KEY)
    with pytest.raises(ea.EmpiricalEvidenceRefusal) as exc:
        ea.build_empirical_evidence_record(
            execution=result, commit=COMMIT, tree=TREE,
            deployment_id=DEPLOYMENT, completed_at_utc=NOW,
            review_record_sha256='e' * 64)
    assert exc.value.code == 'historical_evidence_issuance_closed'


# --------------------------------------------------------------------------- #
# No runtime side effects: static import scan of the new modules
# --------------------------------------------------------------------------- #

def test_new_modules_have_no_backend_or_io_roots():
    # Module-level (import-time) roots forbidden everywhere; 'ai' is permitted
    # only behind lazy, function-level imports required to reuse the reviewed
    # synthetic seam (A12-F02) — never at import time, never reaching backend.
    forbidden_top = {'backend', 'sqlite3', 'ai', 'joblib', 'requests', 'urllib',
                     'httpx', 'grpc', 'socket', 'subprocess', 'pickle'}
    forbidden_nested = {'backend', 'sqlite3', 'requests', 'urllib', 'httpx',
                        'grpc', 'socket', 'subprocess', 'pickle'}

    def roots(node):
        found = set()
        if isinstance(node, ast.Import):
            found.update(alias.name.split('.')[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0 and node.module:
                found.add(node.module.split('.')[0])
        return found

    for name in NEW_MODULES:
        source = (REPO_ROOT / 'term1_ai_worker' / name).read_text(encoding='utf-8')
        tree = ast.parse(source)
        top_roots = set().union(*(roots(node) for node in tree.body))
        assert not (top_roots & forbidden_top), (name, top_roots & forbidden_top)
        all_roots = set().union(*(roots(node) for node in ast.walk(tree)))
        assert not (all_roots & forbidden_nested), (name, all_roots & forbidden_nested)


def test_cli_admission_gates_unchanged():
    source = (REPO_ROOT / 'term1_ai_worker' / 'verify_local_bundle.py').read_text(encoding='utf-8')
    assert "Refusal('producer_compatibility_unproven')" in source
    assert "Refusal('deserialization_custody_unproven')" in source
    assert "Refusal('verified_byte_loader_not_implemented')" in source
    assert 'conditional_historical' not in source


# --------------------------------------------------------------------------- #
# A1.2-R2-03: snapshot boundary, fixture inventory, synthetic source honesty
# --------------------------------------------------------------------------- #

def test_snapshot_rejects_non_byte_values():
    from term1_ai_worker.captured_bundle import SIBLINGS, MANIFEST as MANIFEST_NAME
    material = {MANIFEST_NAME: b'{}'}
    for name in SIBLINGS:
        material[name] = b'x'
    material[MANIFEST_NAME] = 'not-bytes'
    with pytest.raises(ch.Refusal) as exc:
        ch.snapshot_captured(material)
    assert exc.value.code == 'captured_not_bytes'
    material[MANIFEST_NAME] = b'{}'
    material[SIBLINGS[0]] = bytearray(b'x')
    with pytest.raises(ch.Refusal) as exc:
        ch.snapshot_captured(material)
    assert exc.value.code == 'captured_not_bytes'


def test_snapshot_rejects_oversize_and_aggregate():
    from term1_ai_worker.captured_bundle import SIBLINGS, MANIFEST as MANIFEST_NAME, MAX_FILE, MAX_TOTAL
    material = {MANIFEST_NAME: b'{}'}
    for name in SIBLINGS:
        material[name] = b'x'
    oversized = dict(material)
    oversized['protocol.md'] = b'x' * (MAX_FILE + 1)
    with pytest.raises(ch.Refusal) as exc:
        ch.snapshot_captured(oversized)
    assert exc.value.code == 'captured_file_too_large'


def test_snapshot_returns_caller_independent_copy():
    from term1_ai_worker.captured_bundle import SIBLINGS
    material = {'manifest.json': b'{}'}
    for name in SIBLINGS:
        material[name] = b'data'
    snap = ch.snapshot_captured(material)
    material['manifest.json'] = b'tampered'
    material[SIBLINGS[0]] = b'tampered'
    assert snap['manifest.json'] == b'{}'
    assert snap[SIBLINGS[0]] == b'data'
    assert set(snap) == set(material)


def test_snapshot_unknown_inventory_and_quarantine_precedence():
    from term1_ai_worker.captured_bundle import SIBLINGS
    material = {'manifest.json': b'{}'}
    for name in SIBLINGS:
        material[name] = b'x'
    material['stray.bin'] = b'x'
    with pytest.raises(ch.Refusal) as exc:
        ch.snapshot_captured(material)
    assert exc.value.code == 'capture_inventory_unknown'
    del material['stray.bin']
    material['QUARANTINED_DO_NOT_TRUST.json'] = b'x'  # planted sentinel takes precedence
    with pytest.raises(ch.Refusal) as exc:
        ch.snapshot_captured(material)
    assert exc.value.code == 'quarantine_sentinel_present'


def test_expected_fixture_inventory_semantics():
    good = {'fixture_count': 4, 'fixtures': [
        {'status': 'VERIFIED', 'coalitions_evaluated': 32,
         'max_abs_discrepancy': 0.0, 'repeatable': True, 'lime_status': 'WITHHELD'},
        {'status': 'VERIFIED', 'coalitions_evaluated': 32,
         'max_abs_discrepancy': 1e-9, 'repeatable': True, 'lime_status': 'WITHHELD'},
        {'status': 'ABSTAINED_OPTIONAL_FIELD_MISSING'},
        {'status': 'ABSTAINED_OPTIONAL_FIELD_MISSING'},
    ]}
    assert ch.expected_fixture_inventory(good) is True
    # Vacuous or plausible-but-wrong inventories are rejected, never defaulted true.
    for bad in (
        {'fixture_count': 4, 'fixtures': []},
        {'fixture_count': 4, 'fixtures': good['fixtures'][:2]},
        {'fixture_count': 4, 'fixtures': [dict(f, extra='x') if f['status'] == 'VERIFIED' else f
                                          for f in good['fixtures']]},
        {'fixture_count': 4, 'fixtures': [
            dict(good['fixtures'][0], coalitions_evaluated=31), *good['fixtures'][1:]]},
        {'fixture_count': 4, 'fixtures': [
            dict(good['fixtures'][0], repeatable=1), *good['fixtures'][1:]]},
        {'fixture_count': 4, 'fixtures': [
            dict(good['fixtures'][0], max_abs_discrepancy=-0.1), *good['fixtures'][1:]]},
        {'fixture_count': 4, 'fixtures': [
            dict(good['fixtures'][0], max_abs_discrepancy=float('inf')), *good['fixtures'][1:]]},
        {'fixture_count': 4, 'fixtures': [
            dict(good['fixtures'][0], max_abs_discrepancy=0), *good['fixtures'][1:]]},
        {'fixture_count': 4, 'fixtures': [
            dict(good['fixtures'][0], lime_status=''), *good['fixtures'][1:]]},
        {'fixture_count': 4, 'fixtures': [
            dict(good['fixtures'][2], lime_status='WITHHELD'), good['fixtures'][3],
            *good['fixtures'][:2]]},
        {'fixture_count': 3, 'fixtures': good['fixtures']},
        {'fixtures': good['fixtures']},
        {},
        {'fixture_count': 4, 'fixtures': 'not-a-list'},
    ):
        assert ch.expected_fixture_inventory(bad) is False


def test_synthetic_report_marks_source_unauthenticated(synth_package, synth_captured,
                                                        synth_identity, synth_siblings,
                                                        synth_context, monkeypatch):
    monkeypatch.setattr('term1_ai_worker.empirical_compatibility.candidate_runtime',
                        lambda: dict(ea.CANDIDATE_PINS))
    auth = signed_authorization(synth_identity, synth_siblings)
    result = ch.evaluate_conditional(
        provenance='synthetic_fixture', identity=synth_identity,
        captured=synth_captured, bundle_name=synth_identity['bundle_dir_name'],
        signing_key=synth_package.signing_key, route='empirical',
        authorization=auth, **auth_boundary(), synthetic_context=synth_context,
        evidence_key=EVIDENCE_KEY)
    assert isinstance(result, ea.SyntheticExecutionReport)
    assert result.identity['source_sha256'] == 'SYNTHETIC_PACKAGE_SOURCE_UNAUTHENTICATED'
    assert result.identity['source_sha256'] != synth_identity['source_sha256']


def test_staged_handoff_snapshots_staged_mapping(synth_package, synth_captured,
                                                 synth_identity, synth_siblings,
                                                 synth_context, monkeypatch):
    monkeypatch.setattr('term1_ai_worker.empirical_compatibility.candidate_runtime',
                        lambda: dict(ea.CANDIDATE_PINS))
    auth = signed_authorization(synth_identity, synth_siblings)
    staged = dict(synth_captured)
    staged['manifest.json'] = synth_captured['manifest.json'].decode('latin1')  # str, not bytes
    with pytest.raises(ch.Refusal) as exc:
        ch.evaluate_conditional(
            provenance='synthetic_fixture', identity=synth_identity,
            captured=synth_captured, bundle_name=synth_identity['bundle_dir_name'],
            signing_key=synth_package.signing_key, route='empirical',
            staged=staged, expected_marker_sha256='a' * 64,
            authorization=auth, **auth_boundary(), synthetic_context=synth_context,
            evidence_key=EVIDENCE_KEY)
    assert exc.value.code == 'captured_not_bytes'


# --------------------------------------------------------------------------- #
# A1.2-R3-01/02 — runtime-gate refusal before deserialization; fail-closed reports
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize('mismatch_style', ('raises', 'wrong_values'))
def test_incompatible_runtime_refuses_before_deserialization(
        synth_package, synth_captured, synth_identity, synth_siblings,
        synth_context, monkeypatch, mismatch_style):
    """MOCKED RUNTIME (portable): an incompatible runtime refuses BEFORE any load.

    ``raises`` mirrors the real ``candidate_runtime()`` contract (ValueError on
    mismatch); ``wrong_values`` pins that even a returned-but-wrong dict is
    refused by the pipeline's exact-pins gate. Either way the synthetic seam is
    never invoked.
    """
    import term1_ai_worker.empirical_compatibility as ec
    if mismatch_style == 'raises':
        def incompatible():
            raise ValueError('candidate_runtime_mismatch')
    else:
        def incompatible():
            return dict(ea.CANDIDATE_PINS, python='3.11.2')
    monkeypatch.setattr(ec, 'candidate_runtime', incompatible)
    invoked = _loader_spy(monkeypatch)
    auth = signed_authorization(synth_identity, synth_siblings)
    with pytest.raises(ch.Refusal) as exc:
        ch.evaluate_conditional(
            provenance='synthetic_fixture', identity=synth_identity,
            captured=synth_captured, bundle_name=synth_identity['bundle_dir_name'],
            signing_key=synth_package.signing_key, route='empirical',
            authorization=auth, **auth_boundary(), synthetic_context=synth_context,
            evidence_key=EVIDENCE_KEY)
    assert exc.value.code == 'runtime_pin_mismatch'
    assert invoked == []


def _two_verified_two_abstained(coalitions=32, discrepancy=0.0):
    return [
        {'status': 'VERIFIED', 'coalitions_evaluated': coalitions,
         'max_abs_discrepancy': discrepancy, 'repeatable': True,
         'lime_status': 'WITHHELD'},
        {'status': 'VERIFIED', 'coalitions_evaluated': coalitions,
         'max_abs_discrepancy': discrepancy, 'repeatable': True,
         'lime_status': 'WITHHELD'},
        {'status': 'ABSTAINED_OPTIONAL_FIELD_MISSING'},
        {'status': 'ABSTAINED_OPTIONAL_FIELD_MISSING'},
    ]


@pytest.mark.parametrize('bad_checks', (
    {'fixture_count': 4, 'fixtures': []},                                   # incomplete
    {'fixture_count': 4, 'fixtures': _two_verified_two_abstained(coalitions=31)},
    {'fixture_count': 4,
     'fixtures': [dict(f, repeatable=False) if f['status'] == 'VERIFIED' else f
                  for f in _two_verified_two_abstained()]},
    {'fixture_count': 4,
     'fixtures': [dict(f, max_abs_discrepancy=1e-6, lime_status='')
                  if f['status'] == 'VERIFIED' else f
                  for f in _two_verified_two_abstained(discrepancy=1e-6)][:1]
                 + _two_verified_two_abstained()[1:]},
    {'fixture_count': 3, 'fixtures': _two_verified_two_abstained()},       # count mismatch
    {'fixtures': _two_verified_two_abstained()},                            # missing count
))
def test_orchestrator_rejects_malformed_numerical_results(
        synth_package, synth_captured, synth_identity, synth_siblings,
        synth_context, monkeypatch, bad_checks):
    """MOCKED RUNTIME (portable) + MOCKED FIXTURES: impossible to report success.

    A malformed or incomplete numerical outcome inventory must refuse with
    ``fixture_inventory_mismatch``; no successful report is returned.
    """
    import term1_ai_worker.synthetic_verification as sv
    monkeypatch.setattr('term1_ai_worker.empirical_compatibility.candidate_runtime',
                        lambda: dict(ea.CANDIDATE_PINS))
    monkeypatch.setattr(sv, 'verify_fixed_synthetic_fixtures',
                        lambda _predictor: bad_checks)
    auth = signed_authorization(synth_identity, synth_siblings)
    with pytest.raises(ch.Refusal) as exc:
        ch.evaluate_conditional(
            provenance='synthetic_fixture', identity=synth_identity,
            captured=synth_captured, bundle_name=synth_identity['bundle_dir_name'],
            signing_key=synth_package.signing_key, route='empirical',
            authorization=auth, **auth_boundary(), synthetic_context=synth_context,
            evidence_key=EVIDENCE_KEY)
    assert exc.value.code == 'fixture_inventory_mismatch'


def test_synthetic_report_verdict_refuses_failed_required_controls(identity,
                                                                   sibling_digests):
    """R3-02: verdict() never labels failed required controls as VERIFIED."""
    base = dict(
        provenance='synthetic_fixture', route='empirical',
        identity={key: identity[key] for key in ea.IDENTITY_KEYS},
        manifest_sha256=identity['manifest_sha256'],
        sibling_sha256s=dict(sibling_digests),
        tested_runtime=dict(ea.CANDIDATE_PINS),
        checks={'fixture_count': 4, 'fixtures': []},
        authorization_id=AUTHORIZATION_ID)
    trues = {key: True for key in ea.EVIDENCE_BOOLEAN_KEYS}
    # Required control false -> refusal, naming the failed control.
    bad = ea.ExecutionControls.from_pipeline(**{**trues, 'lime_policy_passed': False})
    report = ea.SyntheticExecutionReport(controls=bad, **base)
    with pytest.raises(ea.EmpiricalEvidenceRefusal) as exc:
        report.verdict()
    assert exc.value.code == 'synthetic_verification_failed'
    assert exc.value.false_controls == ('lime_policy_passed',)
    # Every required control false, one at a time -> refusal each time.
    for key in ea.REQUIRED_SYNTHETIC_CONTROLS:
        bad = ea.ExecutionControls.from_pipeline(**{**trues, key: False})
        report = ea.SyntheticExecutionReport(controls=bad, **base)
        with pytest.raises(ea.EmpiricalEvidenceRefusal) as exc:
            report.verdict()
        assert exc.value.code == 'synthetic_verification_failed'
        assert exc.value.false_controls == (key,)
    # Intentionally-false out-of-scope controls do NOT block the verdict and are
    # reported as False, never relabelled.
    out = dict(trues)
    for key in ea.OUT_OF_SCOPE_CONTROLS:
        out[key] = False
    ok = ea.ExecutionControls.from_pipeline(**out)
    report = ea.SyntheticExecutionReport(controls=ok, **base)
    verdict = report.verdict()
    assert verdict['status'] == 'SYNTHETIC_CONDITIONAL_PIPELINE_VERIFIED'
    for key in ea.OUT_OF_SCOPE_CONTROLS:
        assert verdict['controls'][key] is False


# --------------------------------------------------------------------------- #
# A1.2-R4-01 — native module fixture-registration regression (platform-independent)
# --------------------------------------------------------------------------- #

def test_native_candidate_module_fixture_closure():
    """Every fixture the native module needs must resolve, transitively.

    Platform-independent: this does NOT rely on the native module's off-candidate
    skip, and does NOT run the pipeline. It inspects the native module's test
    functions, resolves each parameter as a pytest fixture in the native module
    namespace (imported fixtures are registered exactly like locally defined
    ones), recurses through each fixture's own parameters, and asserts the full
    transitive closure is resolvable. This is the regression control for the
    A1.2-R3 native setup failure (`fixture 'synth_manifest' not found`).
    """
    import inspect as _inspect
    import tests.experiments.test_term1_native_candidate_runtime as native

    port = __import__('tests.experiments.test_term1_conditional_historical',
                      fromlist=['x'])

    def known_fixture_names(module):
        return {attr for attr, obj in _inspect.getmembers(module, _inspect.isfunction)
                if hasattr(obj, '_fixture_function_marker')}

    pytest_builtins = {'tmp_path', 'tmp_path_factory', 'monkeypatch',
                       'capsys', 'capfd', 'caplog', 'request', 'pytestconfig'}
    known = known_fixture_names(port) | known_fixture_names(native) | pytest_builtins

    def resolve(name):
        obj = getattr(native, name, None)
        if obj is None or not hasattr(obj, '_fixture_function_marker'):
            return None
        return obj

    closure = {}
    frontier = []
    for attr, fn in _inspect.getmembers(native, _inspect.isfunction):
        if attr.startswith('test_'):
            for param in _inspect.signature(fn).parameters:
                frontier.append((attr, param))

    unresolved = []
    while frontier:
        owner, param = frontier.pop()
        if param in closure:
            continue
        if param in pytest_builtins:
            continue
        obj = resolve(param)
        if obj is None:
            # A known project fixture missing from the native namespace, or an
            # unknown parameter name — either way it cannot resolve on the runner.
            if param in known or param not in pytest_builtins:
                unresolved.append((owner, param))
            continue
        closure[param] = obj
        for inner in _inspect.signature(obj).parameters:
            frontier.append((param, inner))

    assert unresolved == [], f'unresolvable fixtures in native module: {unresolved}'
    # The exact three native E2E tests CE flagged must have complete closures.
    required = {'test_native_synthetic_e2e_empirical_route',
                'test_native_synthetic_e2e_producer_route',
                'test_native_synthetic_fixtures_exact_inventory_and_numerics'}
    native_tests = {attr for attr, _obj in _inspect.getmembers(native, _inspect.isfunction)
                    if attr.startswith('test_')}
    assert required <= native_tests
    for test_name in required:
        fn = getattr(native, test_name)
        for param in _inspect.signature(fn).parameters:
            assert resolve(param) is not None, (test_name, param)
    # Explicitly pin the previously missing transitive dependency.
    assert resolve('synth_manifest') is not None
    assert 'synth_manifest' in closure
    assert 'synth_identity' in closure
