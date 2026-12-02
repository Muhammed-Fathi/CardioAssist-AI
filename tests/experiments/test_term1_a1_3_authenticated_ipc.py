"""A1.3-F01/F02 — execution bound to an actual authenticated synthetic artifact.

Every artifact here is fabricated: a synthetic D-047-profile model is trained
in-memory at fixture-build time, packaged with the reviewed secure packager,
and (for the accepted twin only) marked with a simulated owner acceptance using
a test-only HMAC key. NOTHING reads, hashes or deserializes the historical
D-047 artifact; the D-047 IDENTITY literals remain a separate contract-shape
boundary and are refused here.

The development package and the accepted twin are two seams of the same A1.2
fixture family. By design no single artifact enters both seams (the synthetic
byte loader unconditionally refuses real-shaped manifests; the accepted
INVENTORY route requires the marker) — this module exercises each seam and
binds the RESULT to the development package, the only artifact that can load.
"""
import hashlib
import json
from pathlib import Path

import pytest

from backend.app.term1_c2.proposed_response import IDENTITY
from term1_ai_worker import synthetic_ipc_harness as harness
from term1_ai_worker.independent_checks import verify_numerics

REPO_ROOT = Path(__file__).resolve().parents[2]
INPUTS = {'age': 52, 'sex': 1, 'cp': 3, 'trestbps': 130, 'restecg': 0}
UNITS = {'age': 'years', 'trestbps': 'mmHg'}
D047_MANIFEST = IDENTITY['manifest_sha256']
D047_SOURCE = IDENTITY['source_sha256']


@pytest.fixture(scope='module')
def package(tmp_path_factory):
    root = tmp_path_factory.mktemp('a13_artifact')
    return harness.build_synthetic_development_package(root)


@pytest.fixture(scope='module')
def twin(tmp_path_factory):
    root = tmp_path_factory.mktemp('a13_twin')
    return harness.build_synthetic_accepted_package(root)


@pytest.fixture(scope='module')
def captured(package):
    return harness.capture_development_inventory(package.bundle_dir)


@pytest.fixture(scope='module')
def manifest_sha(captured):
    return harness.capture_sha256(captured, 'manifest.json')


@pytest.fixture(scope='module')
def identity(package, captured):
    return harness.artifact_identity_from_capture(package.bundle_dir.name, captured)


@pytest.fixture(scope='module')
def siblings(captured):
    return harness.trusted_sibling_digests_from_capture(captured)


@pytest.fixture(scope='module')
def calibration(captured):
    return harness.trusted_calibration_from_capture(captured)


@pytest.fixture(scope='module')
def predictor(package, captured, manifest_sha):
    return harness.load_artifact_predictor(
        package.bundle_dir, captured, signing_key=package.signing_key,
        trusted_root=package.trusted_root, manifest_sha256=manifest_sha)


@pytest.fixture(scope='module')
def expected_binding(package):
    return harness.authenticate_and_bind_development_capture(
        package.bundle_dir, signing_key=package.signing_key)


@pytest.fixture(scope='module')
def run(package, expected_binding):
    from types import SimpleNamespace
    request = harness.build_request(inputs=INPUTS, units=UNITS, missing_reasons={})
    doc = harness.executor_handle(
        bundle_dir=package.bundle_dir, trusted_root=package.trusted_root,
        signing_key=package.signing_key,
        expected_source_sha256=harness.SYNTHETIC_ARTIFACT_SOURCE_SHA256,
        request=request, expected_binding=expected_binding)
    return SimpleNamespace(request=request, doc=doc)


# --------------------------------------------------------------------------- #
# Authenticated capture, twin and loader boundary
# --------------------------------------------------------------------------- #

def test_development_capture_authenticates(captured, package, manifest_sha):
    harness.authenticate_synthetic_development_capture(
        captured, signing_key=package.signing_key, expected_manifest_sha256=manifest_sha)


def test_accepted_twin_authenticates_via_a12_inventory_route(twin):
    from term1_ai_worker.captured_bundle import verify_captured_bytes
    twin_capture = harness.capture_artifact_inventory(twin.bundle_dir)
    digest = harness.capture_sha256(twin_capture, 'manifest.json')
    verify_captured_bytes(
        twin_capture, bundle_name=twin.bundle_dir.name,
        expected_manifest_sha256=digest,
        expected_source_sha256=harness.SYNTHETIC_ARTIFACT_SOURCE_SHA256,
        signing_key=twin.signing_key)


def test_accepted_twin_is_refused_by_synthetic_loader(twin, captured):
    """The synthetic byte loader unconditionally refuses real-shaped manifests."""
    import ai.inference as inference
    with pytest.raises(inference.BundleIntegrityError):
        inference.ResearchCadPredictor.from_verified_synthetic_bytes(
            twin.bundle_dir, trusted_local_root=twin.trusted_root,
            signing_key=twin.signing_key,
            manifest_sha256=harness.capture_sha256(captured, 'manifest.json'),
            captured=harness.artifact_loader_capture(
                harness.capture_artifact_inventory(twin.bundle_dir)))


@pytest.mark.parametrize('name', ['model.joblib', 'calibration.json', 'manifest.json'])
def test_tampered_capture_refused_before_load(package, captured, name):
    tampered = dict(captured)
    tampered[name] = captured[name] + b'tamper'
    with pytest.raises(ValueError):
        harness.authenticate_synthetic_development_capture(
            tampered, signing_key=package.signing_key,
            expected_manifest_sha256=harness.capture_sha256(captured, 'manifest.json'))


# --------------------------------------------------------------------------- #
# Result bound to the authenticated artifact
# --------------------------------------------------------------------------- #

def test_identity_is_capture_derived_not_historical(identity, package):
    assert identity['bundle_dir_name'] == package.bundle_dir.name == 'a13_synthetic_ipc_artifact_v1'
    assert identity['manifest_sha256'] != D047_MANIFEST
    assert identity['source_sha256'] == harness.SYNTHETIC_ARTIFACT_SOURCE_SHA256 != D047_SOURCE
    assert identity['serving_eligibility'] == 'RESEARCH_ONLY'
    assert identity['clinical_use_authorized'] is False


def test_sibling_digests_derived_from_capture(siblings, captured):
    for name, digest in siblings.items():
        assert digest == hashlib.sha256(captured[name]).hexdigest()


def test_calibration_trust_established_from_authenticated_bytes(captured, calibration):
    raw = json.loads(captured['calibration.json'])
    assert calibration == {k: raw[k] for k in
                           ('intercept', 'slope', 'input_link', 'fit_scope',
                            'development_prevalence')}
    assert calibration['input_link'] == 'exact_raw_log_odds'
    assert calibration['fit_scope'] == 'FULL_DEVELOPMENT_OOF_FINAL'


def test_numeric_oracle_agrees_on_actual_artifact(predictor, package):
    payload = {'synthetic': True, 'panel_id': 'da_a2_resting_v1',
               'features': dict(INPUTS), 'units': dict(UNITS), 'missing_reasons': {}}
    result = predictor.predict_research_only(payload)
    outcome = verify_numerics(predictor=predictor, payload=payload, result=result)
    assert outcome['coalitions_evaluated'] == 32
    assert outcome['additivity_passed'] is True


def test_actual_artifact_end_to_end_validates(package, run, identity, siblings, calibration):
    stored = harness.validate_wire_document(
        run.request, run.doc, sibling_sha256s=siblings,
        trusted_calibration=calibration, expected_identity=identity)
    assert stored['bundle_dir_name'] == 'a13_synthetic_ipc_artifact_v1'
    assert stored['manifest_sha256'] == identity['manifest_sha256']
    assert stored['manifest_sha256'] != D047_MANIFEST
    assert stored['lime_status'] == 'CERTIFIED'  # naturally observed outcome of this fixture


def test_result_sha256_independently_reconstructed(run, siblings):
    digest = harness.reconstructed_result_digest(run.request, run.doc, siblings)
    assert digest == run.doc['result_sha256']


# --------------------------------------------------------------------------- #
# Substitution controls — always with correctly recomputed hashes
# --------------------------------------------------------------------------- #

def _resha(run, siblings, mutation):
    doc = dict(run.doc)
    mutation(doc)
    doc['result_sha256'] = harness.reconstructed_result_digest(run.request, doc, siblings)
    return doc


def _expect_refusal(run, siblings, calibration, identity, doc):
    with pytest.raises(ValueError):
        harness.validate_wire_document(
            run.request, doc, sibling_sha256s=siblings,
            trusted_calibration=calibration, expected_identity=identity)


def test_d047_relabel_refused_with_recomputed_hash(run, siblings, calibration, identity):
    # Substituting the historical D-047 literals (model id stays identical in
    # this fixture; the digests/name are what must refuse).
    doc = _resha(run, siblings, lambda d: d.update(IDENTITY))
    _expect_refusal(run, siblings, calibration, identity, doc)
    # The operational historical boundary is a separate trust decision with
    # caller-supplied trusted bindings; it is not (and must not be) weakened
    # here, and its pinned D-047 identity semantics are covered by its own
    # suite. Nothing synthetic may be admitted through it in this module.


def test_model_substitution_refused_with_recomputed_hash(run, siblings, calibration, identity):
    doc = _resha(run, siblings, lambda d: d.update(model_version='9.9.9'))
    _expect_refusal(run, siblings, calibration, identity, doc)
    doc = _resha(run, siblings, lambda d: d.update(model_id='cai_real_other_model_v0'))
    _expect_refusal(run, siblings, calibration, identity, doc)


def test_calibration_substitution_refused_with_recomputed_hash(run, siblings, calibration, identity):
    def mutate(d):
        meta = dict(d['calibration_meta'])
        meta['intercept'] = meta['intercept'] + 0.5
        d['calibration_meta'] = meta
    doc = _resha(run, siblings, mutate)
    _expect_refusal(run, siblings, calibration, identity, doc)


def test_response_identity_substitution_refused_with_recomputed_hash(run, siblings, calibration, identity):
    for field, value in (('execution_profile', 'CLEVELAND_D047_EXPLORATORY_V2'),
                         ('protocol_id', 'CAI-OTHER-PROTOCOL'),
                         ('bundle_dir_name', 'a13_synthetic_ipc_accepted_twin_v1')):
        doc = _resha(run, siblings, lambda d, k=field, v=value: d.update({k: v}))
        _expect_refusal(run, siblings, calibration, identity, doc)


def test_twin_manifest_binding_refused(twin, package, run):
    """Cross-artifact control: the twin and the dev package share the seeded
    training cohort, so their SIX sibling digests are typically identical; what
    distinguishes them is the manifest (the twin carries research_authorization
    and a re-issued attestation). The result must refuse against the twin's
    manifest binding even when every other value matches."""
    twin_capture = harness.capture_artifact_inventory(twin.bundle_dir)
    twin_identity = harness.artifact_identity_from_capture(twin.bundle_dir.name, twin_capture)
    assert twin_identity['manifest_sha256'] != run.doc['manifest_sha256']
    with pytest.raises(ValueError):
        harness.validate_wire_document(
            run.request, run.doc, sibling_sha256s=harness.trusted_sibling_digests_from_capture(twin_capture),
            trusted_calibration=harness.trusted_calibration_from_capture(twin_capture),
            expected_identity=twin_identity)


def test_run_synthetic_ipc_caller_supplied_boundary_matches(package, identity, siblings, calibration, predictor):
    run = harness.run_synthetic_ipc(
        predictor=predictor, inputs=INPUTS, units=UNITS, missing_reasons={},
        sibling_sha256s=siblings, expected_identity=identity)
    assert run.identity_boundary == 'caller_supplied_authenticated_capture'
    assert run.expected_identity == identity
    stored = harness.validate_wire_document(
        run.request, run.doc, sibling_sha256s=siblings,
        trusted_calibration=calibration, expected_identity=identity)
    assert stored['lime_status'] == 'CERTIFIED'
