"""F01–F06 corrective lane: ONE authenticated-byte execution path.

The lane is built from the accepted FABRICATED synthetic fixtures
(``synthetic_ipc_harness``). The marker-bearing accepted twin is used as the
accepted-inventory capture fixture; it is a synthetic artifact in every respect and
is NEVER a stand-in for the owner's historical bundle. The historical lane stays
unconditionally refused and is exercised only as a negative control.

No item here monkeypatches the runtime, the loader, the predictor or the scientific
checks: the positive test deserializes the real captured ``model.joblib`` bytes and
runs the accepted scientific battery on that model.
"""
from __future__ import annotations

import ast
import base64
import hashlib
import hmac
import json
import subprocess
import sys
import warnings
from pathlib import Path

import pytest

from term1_ai_worker import a2_seam as seam
from term1_ai_worker import captured_bundle
from term1_ai_worker import synthetic_ipc_harness as harness

REPO_ROOT = Path(__file__).resolve().parents[2]
CANDIDATE_PINS = dict(seam.__dict__.get("CANDIDATE_PINS") or {}) or None


# --------------------------------------------------------------------------- #
# fixtures
# --------------------------------------------------------------------------- #

@pytest.fixture(scope="module")
def accepted_twin(tmp_path_factory):
    """Fabricated accepted-inventory twin (marker + synthetic research_authorization)."""
    package = harness.build_synthetic_accepted_package(tmp_path_factory.mktemp("twin"))
    captured = harness.capture_artifact_inventory(package.bundle_dir)
    return {"package": package, "captured": captured,
            "bundle_dir": package.bundle_dir, "root": package.trusted_root,
            "key": package.signing_key}


@pytest.fixture(scope="module")
def development_package(tmp_path_factory):
    """Fabricated development inventory (manifest + six siblings, no marker)."""
    package = harness.build_synthetic_development_package(
        tmp_path_factory.mktemp("dev"))
    captured = harness.capture_development_inventory(package.bundle_dir)
    return {"package": package, "captured": captured,
            "bundle_dir": package.bundle_dir, "root": package.trusted_root,
            "key": package.signing_key}


#: Filled by the ``snapshot`` fixture; spawn children receive it as an argument.
_SIGNING_KEY_FOR_TESTS: list[bytes] = []


@pytest.fixture(scope="module")
def snapshot(accepted_twin):
    _SIGNING_KEY_FOR_TESTS.append(accepted_twin["key"])
    return seam.build_trusted_snapshot(
        captured=accepted_twin["captured"], bundle_dir=accepted_twin["bundle_dir"],
        trusted_root=accepted_twin["root"], signing_key=accepted_twin["key"],
        custody=seam.CUSTODY_SIMULATED)


@pytest.fixture(scope="module")
def grant_authority():
    """Test-only Ed25519 authority. NOT a production key; never exported."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    private = Ed25519PrivateKey.generate()
    return private, private.public_key()


COMMIT = "a" * 40
TREE = "b" * 40
DEPLOYMENT = "deploy-synthetic-verification-0001"
NOW = "2026-12-02T12:00:00Z"


def _grant(snapshot, private, *, route="synthetic_verification", lane=None,
           now_offset=None, high_water_seq=7, identity=None, siblings=None,
           owner="owner-synthetic-01", reviewer="reviewer-synthetic-01",
           commit=COMMIT, tree=TREE, deployment=DEPLOYMENT,
           issued="2026-12-01T00:00:00Z", not_before="2026-12-01T00:00:00Z",
           expires="2027-01-01T00:00:00Z", key_id=None):
    payload = {
        "schema_version": seam.AUTHORIZATION_SCHEMA,
        "route": route,
        "commit": commit,
        "tree": tree,
        "deployment_id": deployment,
        "owner_id": owner,
        "reviewer_id": reviewer,
        "issued_at_utc": issued,
        "not_before_utc": not_before,
        "expires_at_utc": expires,
        "high_water_seq": high_water_seq,
        "lane": snapshot.lane if lane is None else lane,
        "identity": dict(snapshot.identity if identity is None else identity),
        "sibling_sha256s": dict(snapshot.sibling_sha256s if siblings is None
                                else siblings),
        "key_id": (hashlib.sha256(private.public_key().public_bytes_raw()).hexdigest()
                   if key_id is None else key_id),
        "signature_b64": "",
    }
    signature = private.sign(seam.grant_payload(payload))
    payload["signature_b64"] = base64.urlsafe_b64encode(signature).decode().rstrip("=")
    return payload


PINS = {"python": "3.12.9", "numpy": "1.26.4", "scipy": "1.15.3",
        "scikit_learn": "1.6.1", "joblib": "1.4.2", "threadpoolctl": "3.6.0"}
ON_PIN = seam.measure_runtime() == PINS


def _historical_captured(twin):
    """Same fabricated bytes with the AUTHENTICATED manifest no longer synthetic-only."""
    captured = dict(twin["captured"])
    manifest = json.loads(captured["manifest.json"])
    manifest["eligibility"]["synthetic_only"] = False
    from ai.packaging import _compute_manifest_attestation_hmac
    core = {k: v for k, v in manifest.items() if k != "local_producer_attestation"}
    key_id, mac = _compute_manifest_attestation_hmac(core, twin["key"])
    manifest["local_producer_attestation"]["key_id"] = key_id
    manifest["local_producer_attestation"]["hmac_sha256"] = mac
    captured["manifest.json"] = json.dumps(
        manifest, indent=2, sort_keys=True).encode() + b"\n"
    return captured


def _historical_snapshot(twin):
    return seam.build_trusted_snapshot(
        captured=_historical_captured(twin), bundle_dir=twin["bundle_dir"],
        trusted_root=twin["root"], signing_key=twin["key"],
        custody=seam.CUSTODY_SIMULATED)


def _run(snapshot, grant, private, **overrides):
    """Run the chain. Off the pinned interpreter the sandbox takes the EXPLICIT
    technical-only downgrade, which the record labels as non-issuable; the
    native W-1 run on Python 3.12.9 executes the same path with ``PINS_MATCH``."""
    kwargs = dict(snapshot=snapshot, grant=grant,
                  trusted_public_key=private.public_key(), now_utc=NOW,
                  high_water=0, expected_commit=COMMIT, expected_tree=TREE,
                  expected_deployment_id=DEPLOYMENT,
                  measured_runtime=seam.measure_runtime(),
                  allow_off_pin_runtime=not ON_PIN)
    kwargs.update(overrides)
    return seam.run_seam(**kwargs)


# --------------------------------------------------------------------------- #
# 1. the connected path: identity, single load, science, cleanup, evidence
# --------------------------------------------------------------------------- #

def test_accepted_twin_executes_on_one_set_of_authenticated_bytes(
        snapshot, grant_authority):
    private, _ = grant_authority
    record = _run(snapshot, _grant(snapshot, private), private)
    verdict = record.verdict()

    # identity: authenticated manifest + all six siblings + pinned source
    artifact = verdict["artifact"]
    assert artifact["sibling_binding_count"] == 6
    assert set(artifact["sibling_sha256s"]) == set(captured_bundle.SIBLINGS)
    assert artifact["source_sha256"] == harness.SYNTHETIC_ARTIFACT_SOURCE_SHA256
    assert artifact["manifest_sha256"] == hashlib.sha256(
        snapshot.buffer("manifest.json")).hexdigest()
    assert artifact["marker_sha256"] == hashlib.sha256(
        snapshot.buffer("POST_RUN_ACCEPTANCE.json")).hexdigest()
    assert verdict["lane"] == seam.LANE_SYNTHETIC_FIXTURE

    # one deserialization, one loader invocation, no pathname fallback
    trace = verdict["execution"]["trace"]
    assert trace["deserializations"] == 1
    assert trace["loader_invocations"] == 1
    assert trace["unbound_descriptor_path_absent"] is True

    # the science really ran on the loaded model
    science = verdict["execution"]["scientific"]
    assert science["verified_fixture_count"] >= 2
    assert science["repeatable"] is True
    assert science["additivity_passed"] is True
    assert science["shap_sum_check_passed"] is True
    assert science["all_coalitions_evaluated"] == 2 ** 5
    assert 0.0 < science["calibrated_research_score"] < 1.0

    # worker identity continuity, custody, cleanup, governance
    worker = verdict["execution"]["worker_identity"]
    for key in seam.BOUND_IDENTITY_KEYS:
        assert worker[key] == artifact[key]
    assert verdict["custody"] == seam.CUSTODY_SIMULATED
    assert verdict["cleanup"] == {"files_written": 0, "database_opened": False,
                                  "processes_left": 0, "buffers_released": True,
                                  "pathname_opened_after_capture": False}
    assert verdict["governance"]["a2_state"] == "NOT_RUN"
    assert verdict["governance"]["historical_admission"] == "CLOSED"
    assert verdict["state"] == "CANDIDATE"
    assert verdict["operational_effect"] == "NONE"

    # the runtime is measured; off the pinned interpreter the record says so
    runtime = verdict["runtime"]
    assert runtime["runtime_qualification"] == (
        seam.RUNTIME_PINS_MATCH if ON_PIN else seam.RUNTIME_OFF_PIN)
    assert runtime["evidence_issued"] is False
    if not ON_PIN:
        assert runtime["evidence_qualification"] == "TECHNICAL_ONLY"


def test_record_is_sanitized_and_deterministic(snapshot, grant_authority):
    private, _ = grant_authority
    first = _run(snapshot, _grant(snapshot, private), private)
    second = _run(snapshot, _grant(snapshot, private), private)
    assert first.record_digest == second.record_digest
    blob = json.dumps(first.verdict(), sort_keys=True, default=str)
    key_material = base64.urlsafe_b64encode(
        private.private_bytes_raw()).decode().rstrip("=")
    assert key_material not in blob
    # filenames appear (inventory); content, keys and model material must not
    for forbidden in ("calibration_intercept", "cohort", "pickle_bytes",
                      "local_producer_attestation", "hmac_sha256", "b3133"):
        assert forbidden not in blob


def test_evidence_is_execution_derived_not_declared(snapshot, grant_authority):
    private, _ = grant_authority
    record = _run(snapshot, _grant(snapshot, private), private)
    runtime = record.verdict()["runtime"]
    # measured, and self-labelled as non-issuing
    assert sorted(k for k in runtime if k in seam.measure_runtime()) == sorted(
        seam.measure_runtime())
    assert runtime["evidence_issued"] is False
    assert runtime["runtime_qualification"] in (seam.RUNTIME_PINS_MATCH,
                                               seam.RUNTIME_OFF_PIN)
    assert record.verdict()["evidence_binding"]["evidence_authority"].startswith(
        "NONE")


# --------------------------------------------------------------------------- #
# 2. F02 — immutable snapshot, and no mutable custody
# --------------------------------------------------------------------------- #

def test_snapshot_cannot_be_mutated(accepted_twin, snapshot):
    with pytest.raises(Exception):
        snapshot.manifest_sha256 = "0" * 64
    with pytest.raises(TypeError):
        snapshot.sibling_sha256s["model.joblib"] = "0" * 64
    with pytest.raises(TypeError):
        snapshot.identity["source_sha256"] = "0" * 64
    with pytest.raises(TypeError):
        snapshot._bytes["model.joblib"] = b"x"
    # the caller's mapping is not aliased: mutating it cannot change the snapshot
    captured = accepted_twin["captured"]
    original = captured["model.joblib"]
    before = snapshot.digest_of("model.joblib")
    try:
        captured["model.joblib"] = b"tampered"
        assert snapshot.digest_of("model.joblib") == before
    finally:
        captured["model.joblib"] = original
    assert isinstance(captured_bundle.INVENTORY, frozenset)
    with pytest.raises(AttributeError):
        captured_bundle.INVENTORY.add("x")   # no mutation API exists


def test_mutation_after_capture_is_refused(accepted_twin, snapshot):
    stored = snapshot.buffer("model.joblib")
    object.__setattr__(snapshot, "_bytes",
                       seam._immutable({**dict(snapshot._bytes),
                                        "model.joblib": stored + b"\x00"}))
    with pytest.raises(seam.SeamRefusal) as excinfo:
        snapshot.verify_integrity()
    assert excinfo.value.code in (seam.REFUSAL_SNAPSHOT_AUTH,
                                  seam.REFUSAL_SNAPSHOT_IMMUTABLE)
    object.__setattr__(snapshot, "_bytes",
                       seam._immutable({**dict(snapshot._bytes),
                                        "model.joblib": stored}))
    assert snapshot.verify_integrity() is True


def test_snapshot_has_no_pathname_escape(snapshot, tmp_path):
    with pytest.raises(seam.SeamRefusal) as fspath:
        snapshot.__fspath__()
    assert fspath.value.code == seam.REFUSAL_PATHNAME
    with pytest.raises(seam.SeamRefusal):
        snapshot.open("rb")
    with pytest.raises(seam.SeamRefusal):
        open(snapshot)


def test_single_use_capability_prevents_a_second_snapshot(monkeypatch):
    capability = seam._BuildOnce()
    assert capability.claim() is True
    assert capability.claim() is False


# --------------------------------------------------------------------------- #
# 3. F03 — the loader authenticates; declarations cannot authorize a load
# --------------------------------------------------------------------------- #

def test_wrong_key_cannot_authenticate_the_manifest(accepted_twin):
    with pytest.raises(seam.SeamRefusal) as excinfo:
        seam.build_trusted_snapshot(
            captured=accepted_twin["captured"],
            bundle_dir=accepted_twin["bundle_dir"],
            trusted_root=accepted_twin["root"], signing_key=b"k" * 32,
            custody=seam.CUSTODY_SIMULATED)
    assert excinfo.value.code == seam.REFUSAL_SNAPSHOT_AUTH


def test_substituted_sibling_is_refused(accepted_twin):
    captured = dict(accepted_twin["captured"])
    captured["calibration.json"] = captured["calibration.json"].replace(
        b"1", b"2", 1)
    with pytest.raises(seam.SeamRefusal) as excinfo:
        seam.build_trusted_snapshot(
            captured=captured, bundle_dir=accepted_twin["bundle_dir"],
            trusted_root=accepted_twin["root"], signing_key=accepted_twin["key"],
            custody=seam.CUSTODY_SIMULATED)
    assert excinfo.value.code == seam.REFUSAL_SNAPSHOT_AUTH


def test_incomplete_inventory_is_refused(accepted_twin):
    captured = dict(accepted_twin["captured"])
    del captured["protocol.md"]
    with pytest.raises(seam.SeamRefusal) as excinfo:
        seam.build_trusted_snapshot(
            captured=captured, bundle_dir=accepted_twin["bundle_dir"],
            trusted_root=accepted_twin["root"], signing_key=accepted_twin["key"],
            custody=seam.CUSTODY_SIMULATED)
    assert excinfo.value.code == seam.REFUSAL_SNAPSHOT_INVENTORY


def test_capture_outside_trusted_root_is_refused(accepted_twin, tmp_path):
    """The bundle must live under the trusted root; a foreign root cannot bind it."""
    with pytest.raises(seam.SeamRefusal) as excinfo:
        seam.build_trusted_snapshot(
            captured=accepted_twin["captured"],
            bundle_dir=accepted_twin["bundle_dir"],
            trusted_root=tmp_path, signing_key=accepted_twin["key"],
            custody=seam.CUSTODY_SIMULATED)
    assert excinfo.value.code == seam.REFUSAL_SNAPSHOT_INVENTORY


def test_caller_digest_map_cannot_authorize_deserialization(snapshot):
    """A fabricated digest map changes nothing: digests come from the bytes."""
    forged = seam.TrustedSnapshot.__new__(seam.TrustedSnapshot)
    for key, value in (("lane", snapshot.lane), ("custody", snapshot.custody),
                       ("trusted_root", snapshot.trusted_root),
                       ("bundle_dir", snapshot.bundle_dir),
                       ("manifest_sha256", snapshot.manifest_sha256),
                       ("marker_sha256", snapshot.marker_sha256),
                       ("source_sha256", snapshot.source_sha256),
                       ("sibling_sha256s", seam._immutable(
                           {name: "0" * 64 for name in captured_bundle.SIBLINGS})),
                       ("identity", snapshot.identity),
                       ("_bytes", snapshot._bytes),
                       ("seal", snapshot.seal)):
        object.__setattr__(forged, key, value)
    with pytest.raises(seam.SeamRefusal):
        forged.verify_integrity()
    with pytest.raises(seam.SeamRefusal):
        seam.execute_in_snapshot(snapshot=forged, scientific=False)


def test_development_inventory_requires_its_own_boundary(development_package):
    """The accepted-inventory verifier refuses a development inventory outright.

    The snapshot boundary therefore authenticates each inventory shape with the
    verifier accepted for that shape; the accepted verifier is never widened.
    """
    captured = development_package["captured"]
    manifest = json.loads(captured["manifest.json"])
    with pytest.raises(captured_bundle.CapturedBundleRefused):
        captured_bundle.verify_captured_bytes(
            captured, bundle_name=development_package["bundle_dir"].name,
            expected_manifest_sha256=hashlib.sha256(
                captured["manifest.json"]).hexdigest(),
            expected_source_sha256=harness.SYNTHETIC_ARTIFACT_SOURCE_SHA256,
            signing_key=development_package["key"])
    # and the manifest carries no research_authorization at all
    assert manifest.get("research_authorization") is None


def test_development_inventory_cannot_bind_a_source(development_package):
    """No research_authorization -> no authenticated source -> no snapshot.

    This is the F01/F03 fix expressed as a refusal: rather than loading a capture
    whose source digest is absent (or, worse, declared by a caller), the seam refuses.
    """
    with pytest.raises(seam.SeamRefusal) as excinfo:
        seam.build_trusted_snapshot(
            captured=development_package["captured"],
            bundle_dir=development_package["bundle_dir"],
            trusted_root=development_package["root"],
            signing_key=development_package["key"], custody=seam.CUSTODY_SIMULATED)
    assert excinfo.value.code == seam.REFUSAL_SNAPSHOT_NO_SOURCE


def test_development_capture_with_a_forged_source_is_refused(development_package):
    """A caller cannot add a research_authorization block to invent a source."""
    captured = dict(development_package["captured"])
    manifest = json.loads(captured["manifest.json"])
    manifest["research_authorization"] = {
        "expected_source_sha256": harness.SYNTHETIC_ARTIFACT_SOURCE_SHA256}
    captured["manifest.json"] = json.dumps(
        manifest, indent=2, sort_keys=True).encode() + b"\n"
    with pytest.raises(seam.SeamRefusal):
        seam.build_trusted_snapshot(
            captured=captured, bundle_dir=development_package["bundle_dir"],
            trusted_root=development_package["root"],
            signing_key=development_package["key"], custody=seam.CUSTODY_SIMULATED)


# --------------------------------------------------------------------------- #
# 4. F01 — no duplicate deserialization, no pathname-dependent execution
# --------------------------------------------------------------------------- #

def test_accepted_evaluator_is_never_invoked(snapshot, grant_authority):
    """The accepted evaluator would deserialize a second time. It must not run."""
    from term1_ai_worker import conditional_historical

    calls = []
    original = conditional_historical.evaluate_conditional

    def spy(*args, **kwargs):
        calls.append(kwargs)
        return original(*args, **kwargs)

    conditional_historical.evaluate_conditional = spy
    try:
        private, _ = grant_authority
        _run(snapshot, _grant(snapshot, private), private)
    finally:
        conditional_historical.evaluate_conditional = original
    assert calls == []


def test_module_never_imports_the_pathname_executor():
    source = Path(seam.__file__).read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                imported.add(alias.name)
            if isinstance(node, ast.ImportFrom):
                imported.add(node.module or "")
    assert not any("evaluate_conditional" in name for name in imported)
    # the name appears only in prose/docstrings, never in executed code
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            assert node.attr != "evaluate_conditional"


def test_open_is_refused_so_a_second_load_cannot_happen(snapshot, grant_authority,
                                                        monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("a pathname was opened during the run")

    monkeypatch.setattr("builtins.open", forbidden)
    private, _ = grant_authority
    record = _run(snapshot, _grant(snapshot, private), private)
    assert record.verdict()["execution"]["trace"]["deserializations"] == 1


def test_duplicate_deserialization_is_structurally_refused(snapshot):
    """A second construction on the same trace trips the single-load guard."""
    from term1_ai_worker.conditional_historical import warnings_strict_scope

    trace = seam.LoadTrace()
    with warnings_strict_scope():
        seam._worker_construct(snapshot, trace)
        with pytest.raises(seam.SeamRefusal) as excinfo:
            seam._worker_construct(snapshot, trace)
    assert excinfo.value.code == seam.REFUSAL_TWO_DESERIALIZATIONS
    assert trace.deserializations == 2      # the guard fired on the second attempt
    assert trace.loader_invocations == 2


# --------------------------------------------------------------------------- #
def test_absent_authorization_refused(snapshot, grant_authority):
    private, _ = grant_authority
    with pytest.raises(seam.SeamRefusal) as excinfo:
        _run(snapshot, None, private)
    assert excinfo.value.code == seam.REFUSAL_AUTH_ABSENT


@pytest.mark.parametrize("mutate,expected", [
    (lambda g: g.update(identity={**g["identity"], "source_sha256": "e" * 64}),
     seam.REFUSAL_AUTH_INVALID),
    (lambda g: g.update(sibling_sha256s={**g["sibling_sha256s"],
                                         "model.joblib": "f" * 64}),
     seam.REFUSAL_AUTH_INVALID),
    (lambda g: g.update(owner_id=g["reviewer_id"]), seam.REFUSAL_AUTH_INVALID),
    (lambda g: g.update(high_water_seq=0), seam.REFUSAL_AUTH_STALE),
    (lambda g: g.update(expires_at_utc="2026-11-01T00:00:00Z"),
     seam.REFUSAL_AUTH_EXPIRED),
    (lambda g: g.update(not_before_utc="2027-01-01T00:00:00Z"),
     seam.REFUSAL_AUTH_EXPIRED),
    (lambda g: g.update(route="historical_admission"), seam.REFUSAL_AUTH_ROUTE),
])
def test_grant_refusals(snapshot, grant_authority, mutate, expected):
    private, _ = grant_authority
    grant = _grant(snapshot, private)
    mutate(grant)
    with pytest.raises(seam.SeamRefusal) as excinfo:
        _run(snapshot, grant, private)
    assert excinfo.value.code == expected


def test_grant_with_a_stale_high_water_is_refused(snapshot, grant_authority):
    private, _ = grant_authority
    with pytest.raises(seam.SeamRefusal) as excinfo:
        _run(snapshot, _grant(snapshot, private, high_water_seq=7), private,
             high_water=7)
    assert excinfo.value.code == seam.REFUSAL_AUTH_STALE


def test_grant_signed_by_an_untrusted_key_is_refused(snapshot, grant_authority):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    private, _ = grant_authority
    impostor = Ed25519PrivateKey.generate()
    grant = _grant(snapshot, impostor)          # key_id matches the impostor only
    with pytest.raises(seam.SeamRefusal) as excinfo:
        _run(snapshot, grant, private)
    assert excinfo.value.code == seam.REFUSAL_AUTH_UNTRUSTED


def test_tampered_grant_payload_is_refused(snapshot, grant_authority):
    """Signature verification itself, with a CORRECT key id.

    The `untrusted key` test above is caught by the key-id comparison, so it does
    not prove the signature is verified. Here the key id is right and only the
    signed material is altered: only Ed25519 verification can catch this.
    """
    private, _ = grant_authority
    grant = _grant(snapshot, private)
    # fields covered by an earlier equality gate are refused there (defence in
    # depth); fields with no earlier gate can ONLY be caught by the signature.
    cases = (("commit", "c" * 40, seam.REFUSAL_AUTH_INVALID),
             ("deployment_id", DEPLOYMENT + "-evil", seam.REFUSAL_AUTH_INVALID),
             ("high_water_seq", 99, seam.REFUSAL_AUTH_UNTRUSTED),
             ("owner_id", "owner-other", seam.REFUSAL_AUTH_UNTRUSTED))
    for field_name, value, expected in cases:
        tampered = {**grant, field_name: value}
        with pytest.raises(seam.SeamRefusal) as excinfo:
            _run(snapshot, tampered, private)
        assert excinfo.value.code == expected, field_name


def test_grant_signed_by_another_key_with_a_borrowed_key_id_is_refused(
        snapshot, grant_authority):
    """Signature and key id cannot be mixed: a forged sig under the real id fails."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    private, _ = grant_authority
    real_key_id = hashlib.sha256(private.public_key().public_bytes_raw()).hexdigest()
    impostor = Ed25519PrivateKey.generate()
    grant = _grant(snapshot, impostor, key_id=real_key_id)
    with pytest.raises(seam.SeamRefusal) as excinfo:
        _run(snapshot, grant, private)
    assert excinfo.value.code == seam.REFUSAL_AUTH_UNTRUSTED


def test_empty_or_malformed_signature_is_refused(snapshot, grant_authority):
    private, _ = grant_authority
    grant = _grant(snapshot, private)
    for bad in ("", "!!!!", base64.urlsafe_b64encode(b"x" * 16).decode()):
        with pytest.raises(seam.SeamRefusal) as excinfo:
            _run(snapshot, {**grant, "signature_b64": bad}, private)
        assert excinfo.value.code == seam.REFUSAL_AUTH_UNTRUSTED


def test_grant_with_extra_or_missing_fields_is_refused(snapshot, grant_authority):
    private, _ = grant_authority
    grant = _grant(snapshot, private)
    extra = {**grant, "note": "smuggled"}
    missing = {k: v for k, v in grant.items() if k != "high_water_seq"}
    for bad in (extra, missing):
        with pytest.raises(seam.SeamRefusal) as excinfo:
            _run(snapshot, bad, private)
        assert excinfo.value.code == seam.REFUSAL_AUTH_INVALID


def test_grant_lane_must_match_the_captured_lane(snapshot, grant_authority):
    """A grant for the historical lane cannot be applied to a synthetic capture."""
    private, _ = grant_authority
    with pytest.raises(seam.SeamRefusal) as excinfo:
        _run(snapshot, _grant(snapshot, private, lane=seam.LANE_HISTORICAL), private)
    assert excinfo.value.code == seam.REFUSAL_AUTH_INVALID


def test_the_descriptor_path_is_proved_absent_at_run_time(snapshot, grant_authority):
    """The run reports that its descriptor pointed at a NON-EXISTENT path.

    That measurement is what makes the load byte-only: a pathname-dependent
    loader could not have succeeded against a path that is not there.
    """
    private, _ = grant_authority
    record = _run(snapshot, _grant(snapshot, private), private)
    trace = record.verdict()["execution"]["trace"]
    assert trace["unbound_descriptor_path_absent"] is True
    unbound = snapshot.trusted_root / f"__unbound__{snapshot.bundle_dir.name}"
    assert not unbound.exists()
    assert snapshot.bundle_dir != unbound


def test_a_signature_over_the_unprefixed_payload_is_refused(snapshot,
                                                            grant_authority):
    """Domain separation is what makes a cross-protocol signature unusable."""
    private, _ = grant_authority
    grant = _grant(snapshot, private)
    core = {k: grant[k] for k in seam.AUTHORIZATION_FIELDS if k != "signature_b64"}
    core["identity"] = dict(core["identity"])
    core["sibling_sha256s"] = dict(core["sibling_sha256s"])
    bare = json.dumps(core, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode()
    for payload in (bare, b"term1.a2.something-else/v1\x00" + bare):
        forged = {**grant, "signature_b64": base64.urlsafe_b64encode(
            private.sign(payload)).decode().rstrip("=")}
        with pytest.raises(seam.SeamRefusal) as excinfo:
            _run(snapshot, forged, private)
        assert excinfo.value.code == seam.REFUSAL_AUTH_UNTRUSTED


def test_seal_catches_post_freeze_identity_mutation(snapshot):
    """The digests protect the bytes; the seal protects the bound identity."""
    original = dict(snapshot.identity)
    object.__setattr__(snapshot, "identity",
                       seam._immutable({**original, "model_version": "9.9.9"}))
    try:
        with pytest.raises(seam.SeamRefusal) as excinfo:
            snapshot.verify_integrity()
        assert excinfo.value.code == seam.REFUSAL_SNAPSHOT_IMMUTABLE
    finally:
        object.__setattr__(snapshot, "identity", seam._immutable(original))
    assert snapshot.verify_integrity() is True


def test_a_signature_from_another_domain_is_refused(snapshot, grant_authority):
    """Domain separation: the same key signing the same bytes for another purpose
    (the admission/record domain) must not be usable as an execution grant."""
    private, _ = grant_authority
    grant = _grant(snapshot, private)
    core = {k: grant[k] for k in seam.AUTHORIZATION_FIELDS if k != "signature_b64"}
    core["identity"] = dict(core["identity"])
    core["sibling_sha256s"] = dict(core["sibling_sha256s"])
    foreign = private.sign(seam.ADMISSION_DOMAIN + json.dumps(
        core, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
        allow_nan=False).encode())
    forged = {**grant,
              "signature_b64": base64.urlsafe_b64encode(foreign).decode().rstrip("=")}
    with pytest.raises(seam.SeamRefusal) as excinfo:
        _run(snapshot, forged, private)
    assert excinfo.value.code == seam.REFUSAL_AUTH_UNTRUSTED


def test_second_layer_sibling_binding_is_independently_enforced(accepted_twin):
    """The snapshot re-derives the six digests; it does not trust the manifest table."""
    manifest = json.loads(accepted_twin["captured"]["manifest.json"])
    manifest["files"]["calibration.json"] = {
        **manifest["files"]["calibration.json"], "sha256": "0" * 64}
    with pytest.raises(seam.SeamRefusal) as excinfo:
        seam._bind(manifest, accepted_twin["captured"], accepted_twin["bundle_dir"])
    assert excinfo.value.code == seam.REFUSAL_SNAPSHOT_INVENTORY

    manifest = json.loads(accepted_twin["captured"]["manifest.json"])
    manifest["files"]["model.joblib"] = {
        **manifest["files"]["model.joblib"],
        "size_bytes": manifest["files"]["model.joblib"]["size_bytes"] + 1}
    with pytest.raises(seam.SeamRefusal):
        seam._bind(manifest, accepted_twin["captured"], accepted_twin["bundle_dir"])


def test_record_with_a_wrong_digest_is_refused(snapshot, grant_authority):
    from dataclasses import replace
    private, _ = grant_authority
    record = _run(snapshot, _grant(snapshot, private), private)
    for bad in ("x" * 64, record.record_digest[:-1], ""):
        with pytest.raises(seam.SeamRefusal) as excinfo:
            seam.verify_record_digest(replace(record, record_digest=bad))
        assert excinfo.value.code == seam.REFUSAL_RECORD_TAMPERED


def test_grant_signature_cannot_be_reused_for_other_bytes(snapshot, grant_authority,
                                                          accepted_twin):
    private, _ = grant_authority
    grant = _grant(snapshot, private)
    other = _historical_snapshot(accepted_twin)
    with pytest.raises(seam.SeamRefusal) as excinfo:
        seam.run_seam(snapshot=other, grant=grant,
                      trusted_public_key=private.public_key(), now_utc=NOW,
                      high_water=0, expected_commit=COMMIT, expected_tree=TREE,
                      expected_deployment_id=DEPLOYMENT,
                      measured_runtime=seam.measure_runtime(),
                      allow_off_pin_runtime=True)
    assert excinfo.value.code == seam.REFUSAL_HISTORICAL


def test_commit_tree_deployment_binding_is_enforced(snapshot, grant_authority):
    private, _ = grant_authority
    grant = _grant(snapshot, private, commit="c" * 40)
    with pytest.raises(seam.SeamRefusal) as excinfo:
        _run(snapshot, grant, private)
    assert excinfo.value.code == seam.REFUSAL_AUTH_INVALID


def test_non_ed25519_trusted_key_is_refused(snapshot, grant_authority):
    private, _ = grant_authority
    with pytest.raises(seam.SeamRefusal):
        seam.run_seam(snapshot=snapshot, grant=_grant(snapshot, private),
                      trusted_public_key=b"not-a-key", now_utc=NOW, high_water=0,
                      expected_commit=COMMIT, expected_tree=TREE,
                      expected_deployment_id=DEPLOYMENT,
                      measured_runtime=seam.measure_runtime())


# --------------------------------------------------------------------------- #
# 6. historical lane: unconditional refusal, and fixtures are never relabelled
# --------------------------------------------------------------------------- #

def test_historical_manifest_is_classified_historical_then_refused(
        accepted_twin, grant_authority):
    """A real-shaped (non-synthetic) manifest is never admitted, with or without a grant."""
    private, _ = grant_authority
    snap = _historical_snapshot(accepted_twin)
    assert snap.lane == seam.LANE_HISTORICAL

    # even a perfectly signed historical grant cannot load it
    grant = _grant(snap, private, route="historical_admission")
    with pytest.raises(seam.SeamRefusal) as excinfo:
        seam.run_seam(snapshot=snap, grant=grant,
                      trusted_public_key=private.public_key(), now_utc=NOW,
                      high_water=0, expected_commit=COMMIT, expected_tree=TREE,
                      expected_deployment_id=DEPLOYMENT,
                      measured_runtime=seam.measure_runtime(),
                      allow_off_pin_runtime=True,
                      required_route="historical_admission")
    assert excinfo.value.code == seam.REFUSAL_HISTORICAL

    # and without any grant too
    with pytest.raises(seam.SeamRefusal) as excinfo:
        seam.execute_in_snapshot(snapshot=snap)
    assert excinfo.value.code == seam.REFUSAL_HISTORICAL


def test_historical_refusal_precedes_authorization(accepted_twin):
    """The historical lane is refused before the grant is even inspected."""
    snap = _historical_snapshot(accepted_twin)
    with pytest.raises(seam.SeamRefusal) as excinfo:
        seam.run_seam(snapshot=snap, grant=None, trusted_public_key=None,
                      now_utc=NOW, high_water=0, expected_commit=COMMIT,
                      expected_tree=TREE, expected_deployment_id=DEPLOYMENT,
                      measured_runtime=seam.measure_runtime(),
                      required_route="historical_admission")
    assert excinfo.value.code == seam.REFUSAL_HISTORICAL


def test_lane_is_not_a_caller_parameter():
    import inspect
    signature = inspect.signature(seam.build_trusted_snapshot)
    assert "lane" not in signature.parameters
    assert "expected_source_sha256" not in signature.parameters
    assert "expected_marker_sha256" not in signature.parameters
    run_signature = inspect.signature(seam.run_seam)
    assert "lane" not in run_signature.parameters
    assert "producer_authenticated" not in run_signature.parameters
    assert "safe_for_pickle_deserialization" not in run_signature.parameters


def test_governance_constants_are_frozen_and_unchanged():
    assert seam.STATE == "CANDIDATE"
    assert seam.OPERATIONAL_EFFECT == "NONE"
    assert dict(seam.GOVERNANCE_CONSTANTS) == {
        "historical_admission": "CLOSED", "historical_provenance": "UNRESOLVED",
        "marker_provenance": "UNRESOLVED",
        "historical_producer_versions": "UNPROVEN",
        "historical_reproducibility": "UNPROVEN",
        "legacy_evidence_issuance": "CLOSED", "a2_state": "NOT_RUN",
        "a3_state": "NOT_AUTHORIZED", "b_state": "NOT_AUTHORIZED",
        "clinical_use_authorized": False,
        "serving_eligibility": "RESEARCH_ONLY"}
    with pytest.raises(TypeError):
        seam.GOVERNANCE_CONSTANTS["a2_state"] = "RUN"


# --------------------------------------------------------------------------- #
# 7. runtime, warnings-strict, cleanup
# --------------------------------------------------------------------------- #

def test_off_pin_runtime_is_refused_and_downgrade_is_explicit(snapshot,
                                                              grant_authority):
    private, _ = grant_authority
    pins = seam.measure_runtime()
    wrong = {**pins, "python": "0.0.0"}
    with pytest.raises(seam.SeamRefusal) as excinfo:
        _run(snapshot, _grant(snapshot, private), private, measured_runtime=wrong,
             allow_off_pin_runtime=False)
    assert excinfo.value.code == seam.REFUSAL_RUNTIME
    record = _run(snapshot, _grant(snapshot, private), private,
                  measured_runtime=wrong, allow_off_pin_runtime=True)
    runtime = record.verdict()["runtime"]
    assert runtime["runtime_qualification"] == seam.RUNTIME_OFF_PIN
    assert runtime["evidence_qualification"] == "TECHNICAL_ONLY"
    assert record.verdict()["runtime"]["runtime_pins_match"] is False


def test_declared_runtime_must_measure_the_same_keys(snapshot, grant_authority):
    private, _ = grant_authority
    with pytest.raises(seam.SeamRefusal):
        _run(snapshot, _grant(snapshot, private), private,
             measured_runtime={"python": "3.12.9"}, allow_off_pin_runtime=False)


def test_runtime_is_measured_not_accepted_from_the_caller(snapshot, grant_authority):
    private, _ = grant_authority
    record = _run(snapshot, _grant(snapshot, private), private)
    assert record.verdict()["runtime"]["python"] == sys.version.split()[0]
    assert seam.measure_runtime()["numpy"] != ""


def test_execution_emits_no_warnings(snapshot, grant_authority):
    private, _ = grant_authority
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        record = _run(snapshot, _grant(snapshot, private), private)
    assert record.verdict()["controls"]["warnings_strict_scope"] is True


def test_cleanup_is_measured_and_empty(snapshot, grant_authority):
    private, _ = grant_authority
    record = _run(snapshot, _grant(snapshot, private), private)
    cleanup = record.verdict()["cleanup"]
    assert cleanup["files_written"] == 0
    assert cleanup["pathname_opened_after_capture"] is False
    assert record.verdict()["runtime_persistence"] == "NONE"


# --------------------------------------------------------------------------- #
# 8. isolation: no operational import, no entry point, no switch
# --------------------------------------------------------------------------- #

OPERATIONAL_GLOBS = ("backend/app/**/*.py", "streamlit_app/**/*.py",
                     "term1_ai_worker/verify_local_bundle.py",
                     "term1_ai_worker/conditional_historical.py",
                     "ai/*.py")


def test_no_operational_module_imports_the_candidate():
    offenders = []
    for pattern in OPERATIONAL_GLOBS:
        for path in REPO_ROOT.glob(pattern):
            text = path.read_text(encoding="utf-8", errors="ignore")
            if "a2_seam" in text:
                offenders.append(str(path.relative_to(REPO_ROOT)))
    assert offenders == []


def test_module_has_no_operational_entry_point():
    tree = ast.parse(Path(seam.__file__).read_text(encoding="utf-8"))
    assigned = {target.id for node in tree.body
                if isinstance(node, ast.Assign)
                for target in node.targets if isinstance(target, ast.Name)}
    for forbidden in ("__main__", "ENTRYPOINT", "IS_OPERATIONAL", "ENABLED"):
        assert forbidden not in assigned
    source = Path(seam.__file__).read_text(encoding="utf-8")
    assert "os.environ" not in source and "argparse" not in source


def test_candidate_import_is_side_effect_free():
    code = ("import json,sys; import term1_ai_worker.a2_seam as m;"
            "print(json.dumps([m.STATE, m.OPERATIONAL_EFFECT,"
            "m.RUNTIME_PERSISTENCE]))")
    result = subprocess.run([sys.executable, "-c", code], cwd=REPO_ROOT,
                            capture_output=True, text=True, timeout=300)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout.strip().splitlines()[-1]) == [
        "CANDIDATE", "NONE", "NONE"]


# --------------------------------------------------------------------------- #
# 9. F04 — the ACTUAL loader inside a separate, measured worker process
# --------------------------------------------------------------------------- #

def _capture_arg(snapshot):
    """Bytes + boundary inputs the child needs. Custody state is NOT sent."""
    return {"captured": {name: snapshot.buffer(name) for name in snapshot.inventory()},
            "bundle_dir": str(snapshot.bundle_dir),
            "root": str(snapshot.trusted_root),
            "key": _SIGNING_KEY_FOR_TESTS[0]}


def _worker_entry(connection, capture) -> None:
    """Child process body: rebuild custody through the SAME trust boundary, execute.

    Nothing but captured bytes, the bundle path and the signing key crosses the
    boundary; the child authenticates and freezes its own snapshot, then runs the
    same reviewed loader. A snapshot itself is deliberately untransferable.
    """
    try:
        snapshot = seam.build_trusted_snapshot(
            captured=capture["captured"], bundle_dir=Path(capture["bundle_dir"]),
            trusted_root=Path(capture["root"]), signing_key=capture["key"],
            custody=seam.CUSTODY_SIMULATED)
        execution = seam.execute_in_snapshot(snapshot=snapshot)
        connection.send({"status": "OK", "execution": execution,
                         "runtime": seam.measure_runtime()})
    except seam.SeamRefusal as refusal:
        connection.send({"status": "REFUSED", "code": refusal.code})
    except BaseException as error:            # noqa: BLE001 - reported, not raised
        connection.send({"status": "ERROR", "code": type(error).__name__})
    finally:
        connection.close()


def test_the_actual_loader_executes_a_science_in_a_separate_process(
        snapshot, grant_authority):
    import multiprocessing as mp

    context = mp.get_context("spawn")
    parent, child = context.Pipe(duplex=False)
    process = context.Process(target=_worker_entry, args=(child, _capture_arg(snapshot)))
    process.start()
    child.close()
    try:
        assert parent.poll(300), "worker did not report"
        message = parent.recv()
    finally:
        parent.close()
        process.join(60)
        if process.is_alive():  # pragma: no cover - defensive
            process.terminate()
            process.join(30)

    assert message["status"] == "OK", message
    execution = message["execution"]
    assert process.exitcode == 0                  # measured, not assumed
    assert execution["trace"]["deserializations"] == 1
    assert execution["trace"]["loader_invocations"] == 1
    assert execution["trace"]["unbound_descriptor_path_absent"] is True
    assert execution["scientific"]["additivity_passed"] is True
    assert execution["scientific"]["all_coalitions_evaluated"] == 2 ** 5

    # identity / manifest / source / panel / six siblings continue into the child
    continuity = seam.verify_worker_continuity(
        snapshot=snapshot, worker_identity=execution["worker_identity"],
        worker_siblings=execution["worker_sibling_sha256s"],
        worker_manifest_sha256=execution["worker_identity"]["manifest_sha256"])
    assert continuity == {"worker_identity_matches": True,
                          "worker_siblings_matched": 6,
                          "worker_manifest_matches": True}
    assert execution["worker_identity"]["source_sha256"] == (
        harness.SYNTHETIC_ARTIFACT_SOURCE_SHA256)
    # the child measured its own runtime rather than inheriting a declaration
    assert sorted(message["runtime"]) == sorted(seam.measure_runtime())


def test_worker_identity_mismatch_is_refused(snapshot):
    tampered = {**dict(snapshot.identity), "model_version": "9.9.9"}
    with pytest.raises(seam.SeamRefusal) as excinfo:
        seam.verify_worker_continuity(snapshot=snapshot, worker_identity=tampered)
    assert excinfo.value.code == seam.REFUSAL_WORKER_IDENTITY

    with pytest.raises(seam.SeamRefusal):
        seam.verify_worker_continuity(
            snapshot=snapshot, worker_identity=dict(snapshot.identity),
            worker_siblings={**dict(snapshot.sibling_sha256s),
                             "model.joblib": "0" * 64})
    with pytest.raises(seam.SeamRefusal):
        seam.verify_worker_continuity(
            snapshot=snapshot, worker_identity=dict(snapshot.identity),
            worker_manifest_sha256="0" * 64)


def test_historical_snapshot_cannot_be_sent_to_a_worker(accepted_twin):
    """The refusal happens in the child too: no lane is enabled by process choice."""
    import multiprocessing as mp

    snap = _historical_snapshot(accepted_twin)
    context = mp.get_context("spawn")
    parent, child = context.Pipe(duplex=False)
    process = context.Process(target=_worker_entry, args=(child, _capture_arg(snap)))
    process.start()
    child.close()
    try:
        assert parent.poll(300)
        message = parent.recv()
    finally:
        parent.close()
        process.join(60)
    assert message == {"status": "REFUSED", "code": seam.REFUSAL_HISTORICAL}


# --------------------------------------------------------------------------- #
# 10. F05 — the evidence record is independently verifiable, never relabellable
# --------------------------------------------------------------------------- #

def test_record_digest_can_be_recomputed_by_a_third_party(snapshot, grant_authority):
    from dataclasses import replace

    private, _ = grant_authority
    record = _run(snapshot, _grant(snapshot, private), private)
    assert seam.verify_record_digest(record) == {
        "record_digest_verified": True, "record_digest": record.record_digest}

    relabellings = [
        {"lane": seam.LANE_HISTORICAL},                       # relabel as history
        {"custody": seam.CUSTODY_NATIVE},                      # claim native custody
        {"state": "ACCEPTED"},                                 # claim acceptance
        {"operational_effect": "A2_ADMITTED"},
        {"controls": {**dict(record.controls), "single_deserialization": True,
                      "no_pathname_fallback": True, "extra_claim": True}},
    ]
    for change in relabellings:
        with pytest.raises(seam.SeamRefusal) as excinfo:
            seam.verify_record_digest(replace(record, **change))
        assert excinfo.value.code == seam.REFUSAL_RECORD_TAMPERED

    forged_artifact = {**dict(record.artifact), "model_version": "0.2.0",
                       "sibling_sha256s": {**dict(record.artifact["sibling_sha256s"]),
                                           "model.joblib": "0" * 64}}
    with pytest.raises(seam.SeamRefusal):
        seam.verify_record_digest(replace(record, artifact=forged_artifact))
    forged_exec = {**record.execution,
                   "trace": {**record.execution["trace"], "deserializations": 1}}
    with pytest.raises(seam.SeamRefusal):
        seam.verify_record_digest(replace(
            record, execution={**forged_exec, "scientific": {
                **record.execution["scientific"],
                "calibrated_research_score": 0.99}}))


def test_record_never_claims_acceptance_or_issuance(snapshot, grant_authority):
    private, _ = grant_authority
    verdict = _run(snapshot, _grant(snapshot, private), private).verdict()
    assert verdict["state"] == "CANDIDATE"
    assert verdict["operational_effect"] == "NONE"
    assert verdict["runtime"]["evidence_issued"] is False
    assert verdict["governance"]["legacy_evidence_issuance"] == "CLOSED"
    assert verdict["governance"]["a2_state"] == "NOT_RUN"
    blob = json.dumps(verdict, sort_keys=True, default=str).lower()
    for forbidden in ("accepted", "admitted", "ratified", "approved_for_serving"):
        assert f'"{forbidden}"' not in blob
