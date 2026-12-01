"""Synthetic-only tests for the A1.2 conditional historical interfaces.

Every artifact here is fabricated: simulated accepted bundles, test-only HMAC
keys, invented digests and synthetic authorization/evidence records. No
historical bundle, key, or private evidence is accessed. These tests prove the
conditional architecture's ordering, binding and refusal behavior; they do NOT
establish historical producer compatibility, historical reproducibility,
clinical validity, or authorization to load anything real.
"""
import ast
import hashlib
import hmac
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from term1_ai_worker import conditional_historical as ch
from term1_ai_worker import empirical_authorization as ea
from term1_ai_worker import producer_compatibility as pc
from term1_ai_worker import strict_json
from tests.experiments.diagnostic_fixtures import make_simulated_accepted_bundle
from tests.experiments.test_term1_independent_checks import _untrained_synthetic_predictor

REPO_ROOT = Path(__file__).resolve().parents[2]
NEW_MODULES = ('strict_json.py', 'producer_compatibility.py',
               'empirical_authorization.py', 'conditional_historical.py')
COMMIT = 'a' * 40
TREE = 'b' * 40
DEPLOYMENT = '123e4567-e89b-42d3-a456-426655440000'
ISSUED = '2026-11-30T00:00:00Z'
EXPIRES = '2026-12-02T00:00:00Z'
NOW = '2026-12-01T00:00:00Z'
EVIDENCE_KEY = b'E' * 32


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


def _canonical(record):
    return json.dumps(record, sort_keys=True, separators=(',', ':'),
                      ensure_ascii=True, allow_nan=False).encode('utf-8')


def signed_authorization(identity, sibling_digests, key=EVIDENCE_KEY, **overrides):
    record = {
        'schema_version': ea.AUTH_SCHEMA_VERSION,
        'authorization_id': '123e4567-e89b-42d3-a456-426655440001',
        'deployment_id': DEPLOYMENT,
        'owner_id': 'SYNTHETIC-OWNER',
        'reviewer_id': 'SYNTHETIC-REVIEWER',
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


def aggregate_true():
    return {key: True for key in ea.EVIDENCE_BOOLEAN_KEYS}


def build_evidence(identity, sibling_digests, **overrides):
    args = dict(
        commit=COMMIT, tree=TREE, deployment_id=DEPLOYMENT,
        identity=identity, sibling_sha256s=sibling_digests,
        runtime_versions=dict(ea.CANDIDATE_PINS),
        reference_status='NOT_AVAILABLE', reference_evidence_sha256=None,
        completed_at_utc=NOW, review_record_sha256='e' * 64,
        aggregate_verdicts=aggregate_true())
    args.update(overrides)
    return ea.build_empirical_evidence_record(**args)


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
    parsed = ea.parse_empirical_authorization_record(
        record, signing_key=EVIDENCE_KEY, expected_identity=identity,
        expected_commit=COMMIT, expected_tree=TREE, now_utc=NOW)
    assert parsed['deployment_id'] == DEPLOYMENT
    assert parsed['runtime_versions'] == ea.CANDIDATE_PINS


def test_authorization_binding_mismatch(identity, sibling_digests):
    record = signed_authorization(identity, sibling_digests)
    with pytest.raises(ea.EmpiricalAuthorizationRefusal) as exc:
        ea.parse_empirical_authorization_record(
            record, signing_key=EVIDENCE_KEY, expected_identity=identity,
            expected_commit='0' * 40, expected_tree=TREE, now_utc=NOW)
    assert exc.value.code == 'empirical_authorization_conflict'
    with pytest.raises(ea.EmpiricalAuthorizationRefusal) as exc:
        ea.parse_empirical_authorization_record(
            record, signing_key=EVIDENCE_KEY, expected_identity=identity,
            expected_commit=COMMIT, expected_tree='1' * 40, now_utc=NOW)
    assert exc.value.code == 'empirical_authorization_conflict'


def test_authorization_expiry_window(identity, sibling_digests):
    record = signed_authorization(identity, sibling_digests)
    with pytest.raises(ea.EmpiricalAuthorizationRefusal) as exc:
        ea.parse_empirical_authorization_record(
            record, signing_key=EVIDENCE_KEY, expected_identity=identity,
            expected_commit=COMMIT, expected_tree=TREE,
            now_utc='2026-12-02T00:00:00Z')
    assert exc.value.code == 'empirical_authorization_expired'
    with pytest.raises(ea.EmpiricalAuthorizationRefusal) as exc:
        ea.parse_empirical_authorization_record(
            record, signing_key=EVIDENCE_KEY, expected_identity=identity,
            expected_commit=COMMIT, expected_tree=TREE,
            now_utc='2026-11-29T00:00:00Z')
    assert exc.value.code == 'empirical_authorization_not_yet_valid'


def test_authorization_runtime_pins_and_siblings(identity, sibling_digests):
    wrong = dict(ea.CANDIDATE_PINS); wrong['numpy'] = '1.99.0'
    record = signed_authorization(identity, sibling_digests, runtime_versions=wrong)
    with pytest.raises(ea.EmpiricalAuthorizationRefusal) as exc:
        ea.parse_empirical_authorization_record(
            record, signing_key=EVIDENCE_KEY, expected_identity=identity,
            expected_commit=COMMIT, expected_tree=TREE, now_utc=NOW)
    assert exc.value.code == 'empirical_authorization_runtime_pin_mismatch'
    bad_siblings = dict(sibling_digests); bad_siblings['model.joblib'] = 'A' * 64
    record = signed_authorization(identity, bad_siblings)
    with pytest.raises(ea.EmpiricalAuthorizationRefusal):
        ea.parse_empirical_authorization_record(
            record, signing_key=EVIDENCE_KEY, expected_identity=identity,
            expected_commit=COMMIT, expected_tree=TREE, now_utc=NOW)
    missing = {k: v for k, v in sibling_digests.items() if k != 'protocol.md'}
    record = signed_authorization(identity, missing)
    with pytest.raises(ea.EmpiricalAuthorizationRefusal):
        ea.parse_empirical_authorization_record(
            record, signing_key=EVIDENCE_KEY, expected_identity=identity,
            expected_commit=COMMIT, expected_tree=TREE, now_utc=NOW)


def test_authorization_hmac_and_shape(identity, sibling_digests):
    record = signed_authorization(identity, sibling_digests)
    with pytest.raises(ea.EmpiricalAuthorizationRefusal) as exc:
        ea.parse_empirical_authorization_record(
            record, signing_key=b'F' * 32, expected_identity=identity,
            expected_commit=COMMIT, expected_tree=TREE, now_utc=NOW)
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
        ea.parse_empirical_authorization_record(
            _canonical(doc), signing_key=EVIDENCE_KEY, expected_identity=identity,
            expected_commit=COMMIT, expected_tree=TREE, now_utc=NOW)


# --------------------------------------------------------------------------- #
# Empirical evidence record (proposed schema)
# --------------------------------------------------------------------------- #

def test_evidence_record_round_trip(identity, sibling_digests):
    record = build_evidence(identity, sibling_digests)
    parsed = ea.parse_empirical_evidence_record(
        _canonical(record), expected_identity=identity,
        expected_commit=COMMIT, expected_tree=TREE)
    assert parsed['verdict'] == 'PASS'
    assert parsed['reference_status'] == 'NOT_AVAILABLE'
    assert parsed['reference_evidence_sha256'] is None
    text = _canonical(record).decode()
    assert '\\' not in text and 'C:' not in text and '..' not in text


def test_evidence_authenticated_match_requires_digest(identity, sibling_digests):
    record = build_evidence(identity, sibling_digests,
                            reference_status='AUTHENTICATED_MATCH',
                            reference_evidence_sha256='f' * 64)
    assert record['reference_evidence_sha256'] == 'f' * 64
    with pytest.raises(ea.EmpiricalEvidenceRefusal):
        build_evidence(identity, sibling_digests,
                       reference_status='AUTHENTICATED_MATCH',
                       reference_evidence_sha256=None)
    with pytest.raises(ea.EmpiricalEvidenceRefusal):
        build_evidence(identity, sibling_digests,
                       reference_status='NOT_AVAILABLE',
                       reference_evidence_sha256='f' * 64)


def test_evidence_controls_must_be_exactly_true(identity, sibling_digests):
    for key in ea.EVIDENCE_BOOLEAN_KEYS:
        bad = aggregate_true(); bad[key] = False
        with pytest.raises(ea.EmpiricalEvidenceRefusal):
            build_evidence(identity, sibling_digests, aggregate_verdicts=bad)


def test_evidence_historical_literals_and_verdict(identity, sibling_digests):
    record = json.loads(_canonical(build_evidence(identity, sibling_digests)))
    for key, literal in ea.EVIDENCE_LITERALS.items():
        doc = dict(record); doc[key] = 'PROVEN' if key.startswith('historical') else 'X'
        with pytest.raises(ea.EmpiricalEvidenceRefusal):
            ea.parse_empirical_evidence_record(_canonical(doc))


def test_evidence_rejects_extras_paths_and_oversize(identity, sibling_digests):
    record = json.loads(_canonical(build_evidence(identity, sibling_digests)))
    doc = dict(record); doc['note'] = 'x'
    with pytest.raises(ea.EmpiricalEvidenceRefusal):
        ea.parse_empirical_evidence_record(_canonical(doc))
    doc = dict(record); doc['model_id'] = 'C:/escape/model.joblib'
    with pytest.raises(ea.EmpiricalEvidenceRefusal):
        ea.parse_empirical_evidence_record(_canonical(doc))
    with pytest.raises(ea.EmpiricalEvidenceRefusal):
        ea.parse_empirical_evidence_record(b' ' * (ea.MAX_EVIDENCE_BYTES + 1))


def test_evidence_boolean_is_exact(identity, sibling_digests):
    record = json.loads(_canonical(build_evidence(identity, sibling_digests)))
    doc = dict(record); doc['hmac_authenticated'] = 1
    with pytest.raises(ea.EmpiricalEvidenceRefusal):
        ea.parse_empirical_evidence_record(_canonical(doc))


# --------------------------------------------------------------------------- #
# Orchestrator: capture, quarantine, handoff, pins, historical gate
# --------------------------------------------------------------------------- #

def test_quarantine_fast_path_precedes_inventory(identity, captured):
    planted = dict(captured); planted['QUARANTINED_DO_NOT_TRUST.json'] = b'{"quarantine":true}'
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
    called = {'loader': False}

    def loader():
        called['loader'] = True
        return None

    monkeypatch.setattr('term1_ai_worker.empirical_compatibility.candidate_runtime',
                        lambda: dict(ea.CANDIDATE_PINS))
    # Wire the synthetic authorization so every upstream stage would pass.
    auth = signed_authorization(identity, sibling_digests)
    with pytest.raises(ch.Refusal) as exc:
        ch.evaluate_conditional(
            provenance='historical_artifact', identity=identity, captured=captured,
            bundle_name=identity['bundle_dir_name'],
            signing_key=bundle.signing_key, route='empirical',
            authorization=auth, authorization_commit=COMMIT,
            authorization_tree=TREE, now_utc=NOW,
            predictor_loader=loader, evidence_key=EVIDENCE_KEY)
    assert exc.value.code == 'historical_loading_not_ratified'
    assert called['loader'] is False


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
            authorization=auth, authorization_commit=COMMIT,
            authorization_tree=TREE, now_utc=NOW)
    assert exc.value.code == 'evidence_key_missing'
    record = signed_producer_record(identity)
    with pytest.raises(ch.Refusal) as exc:
        ch.evaluate_conditional(
            provenance='synthetic_fixture', identity=identity, captured=captured,
            bundle_name=identity['bundle_dir_name'],
            signing_key=bundle.signing_key, route='producer',
            producer_record=record)
    assert exc.value.code == 'evidence_key_missing'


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


def _synthetic_predictor_for(captured, manifest):
    predictor = _untrained_synthetic_predictor()
    siblings = {name: hashlib.sha256(captured[name]).hexdigest()
                for name in ('model.joblib', 'preprocessing.json', 'calibration.json',
                             'shap_background.json', 'evaluation_summary.json', 'protocol.md')}
    descriptor = SimpleNamespace(
        panel=predictor._descriptor.panel,
        manifest={'model': dict(manifest['model']),
                  'panel_contract': dict(manifest['panel_contract']),
                  'eligibility': {'synthetic_only': True}},
        verified_files=siblings)
    predictor._descriptor = descriptor
    return predictor


def test_synthetic_end_to_end_empirical_route(identity, captured, manifest,
                                              sibling_digests, bundle, monkeypatch):
    monkeypatch.setattr('term1_ai_worker.empirical_compatibility.candidate_runtime',
                        lambda: dict(ea.CANDIDATE_PINS))
    predictor = _synthetic_predictor_for(captured, manifest)
    auth = signed_authorization(identity, sibling_digests)
    result = ch.evaluate_conditional(
        provenance='synthetic_fixture', identity=identity, captured=captured,
        bundle_name=identity['bundle_dir_name'], signing_key=bundle.signing_key,
        route='empirical', authorization=auth,
        authorization_commit=COMMIT, authorization_tree=TREE, now_utc=NOW,
        predictor_loader=lambda: predictor, evidence_key=EVIDENCE_KEY)
    assert result['status'] == 'SYNTHETIC_CONDITIONAL_PIPELINE_VERIFIED'
    assert result['historical_producer_versions'] == 'UNPROVEN'
    assert result['historical_reproducibility'] == 'UNPROVEN'
    assert result['runtime_persistence'] == 'NONE'
    assert result['checks']['fixture_count'] == 4
    assert all(item['status'] in ('VERIFIED', 'ABSTAINED_OPTIONAL_FIELD_MISSING')
               for item in result['checks']['fixtures'])


def test_synthetic_end_to_end_producer_route(identity, captured, manifest,
                                             sibling_digests, bundle, monkeypatch):
    monkeypatch.setattr('term1_ai_worker.empirical_compatibility.candidate_runtime',
                        lambda: dict(ea.CANDIDATE_PINS))
    predictor = _synthetic_predictor_for(captured, manifest)
    record = signed_producer_record(identity)
    result = ch.evaluate_conditional(
        provenance='synthetic_fixture', identity=identity, captured=captured,
        bundle_name=identity['bundle_dir_name'], signing_key=bundle.signing_key,
        route='producer', producer_record=record,
        predictor_loader=lambda: predictor, evidence_key=EVIDENCE_KEY)
    assert result['status'] == 'SYNTHETIC_CONDITIONAL_PIPELINE_VERIFIED'
    assert result['route'] == 'producer'


def test_predictor_identity_mismatch_refused(identity, captured, manifest,
                                             sibling_digests, bundle, monkeypatch):
    monkeypatch.setattr('term1_ai_worker.empirical_compatibility.candidate_runtime',
                        lambda: dict(ea.CANDIDATE_PINS))
    predictor = _synthetic_predictor_for(captured, manifest)
    predictor._descriptor.verified_files = {}
    auth = signed_authorization(identity, sibling_digests)
    with pytest.raises(ch.Refusal) as exc:
        ch.evaluate_conditional(
            provenance='synthetic_fixture', identity=identity, captured=captured,
            bundle_name=identity['bundle_dir_name'], signing_key=bundle.signing_key,
            route='empirical', authorization=auth,
            authorization_commit=COMMIT, authorization_tree=TREE, now_utc=NOW,
            predictor_loader=lambda: predictor, evidence_key=EVIDENCE_KEY)
    assert exc.value.code == 'predictor_identity_mismatch'


def test_warnings_become_errors_before_deserialization(identity, captured, manifest,
                                                       sibling_digests, bundle, monkeypatch):
    from sklearn.exceptions import InconsistentVersionWarning
    monkeypatch.setattr('term1_ai_worker.empirical_compatibility.candidate_runtime',
                        lambda: dict(ea.CANDIDATE_PINS))

    def noisy_loader():
        import warnings as _warnings
        _warnings.warn(InconsistentVersionWarning(
            estimator_name='synthetic', current_sklearn_version='1.6.1',
            original_sklearn_version='0.0.0'))
        return None

    auth = signed_authorization(identity, sibling_digests)
    with pytest.raises(InconsistentVersionWarning):
        ch.evaluate_conditional(
            provenance='synthetic_fixture', identity=identity, captured=captured,
            bundle_name=identity['bundle_dir_name'], signing_key=bundle.signing_key,
            route='empirical', authorization=auth,
            authorization_commit=COMMIT, authorization_tree=TREE, now_utc=NOW,
            predictor_loader=noisy_loader, evidence_key=EVIDENCE_KEY)


# --------------------------------------------------------------------------- #
# No runtime side effects: static import scan of the new modules
# --------------------------------------------------------------------------- #

def test_new_modules_have_no_backend_or_io_roots():
    forbidden = {'backend', 'sqlite3', 'ai', 'joblib', 'requests', 'urllib',
                 'httpx', 'grpc', 'socket', 'subprocess', 'pickle'}
    for name in NEW_MODULES:
        source = (REPO_ROOT / 'term1_ai_worker' / name).read_text(encoding='utf-8')
        tree = ast.parse(source)
        roots = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                roots.update(alias.name.split('.')[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                if node.level == 0 and node.module:
                    roots.add(node.module.split('.')[0])
        assert not (roots & forbidden), (name, roots & forbidden)


def test_cli_admission_gates_unchanged():
    source = (REPO_ROOT / 'term1_ai_worker' / 'verify_local_bundle.py').read_text(encoding='utf-8')
    assert "Refusal('producer_compatibility_unproven')" in source
    assert "Refusal('deserialization_custody_unproven')" in source
    assert "Refusal('verified_byte_loader_not_implemented')" in source
    assert 'conditional_historical' not in source
