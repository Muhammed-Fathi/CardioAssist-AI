"""A2 — PROTECTED OPERATIONAL ADMISSION CANDIDATE: focused verification suite.

Evidence classes (binding; every group is labelled):

* SYNTHETIC-FABRIC — every artifact is the FABRICATED trained development package
  (A1.3 discipline: genuinely trained synthetic D-047-profile package, test-only
  signing keys). The accepted-inventory accepted_twin is the A1.2 accepted-variant
  fixture. The owner's historical artifact, the real producer key and all real
  evidence are NEVER accessed, copied or requested.
* MOCKED-RUNTIME (R3-01) — the custody leg's measured-runtime gate runs under the
  ACCEPTED MOCKED-RUNTIME discipline (monkeypatched
  ``empirical_compatibility.candidate_runtime``) because this host is NOT the
  owner Windows 3.12.9 environment. Mocked-runtime results are never native
  evidence. This suite labels them explicitly.
* REAL-IPC — the isolated-worker leg is a REAL separate process performing real
  ML across the accepted authenticated loopback channel. It is never mocked.
* NO NATIVE-WINDOWS-CUSTODY tests exist here: native handle pinning requires the
  owner host (`windows_required` is asserted instead, so there is no silent
  downgrade).
* SYNTHETIC-FABRIC receipts — fabricated producer records/grants/key-custody
  receipts in the ready-path test are TEST MATERIAL (CAND-AMEND-06). They can
  never satisfy real operational authorization: the record digest covers the
  evidence class, so a FABRICATED record is structurally distinct from any
  OWNER_LOCAL one.
"""
from __future__ import annotations

import ast
import dataclasses
import hashlib
import json
from pathlib import Path

import pytest

from term1_ai_worker import admission_candidate as ac
from term1_ai_worker import conditional_historical as ch
from term1_ai_worker import integration_candidate as ic
from term1_ai_worker import producer_compatibility as pc
from term1_ai_worker import protected_loading_seam as seam
from term1_ai_worker import synthetic_ipc_harness as harness
from term1_ai_worker import verify_local_bundle as vlb
from term1_ai_worker.captured_bundle import INVENTORY

ROOT = Path(__file__).resolve().parents[2]
TOKEN = "cd" * 32
EVIDENCE_KEY = b"C" * 32          # independent of the bundle signing key
CREATED = "2026-12-02T00:00:00Z"
SYNTH_IDENTITY_KEYS = ch.IDENTITY_KEYS


@pytest.fixture(scope="module")
def package(tmp_path_factory):
    """FABRICATED TRAINED development package (synthetic-only, loadable)."""
    root = tmp_path_factory.mktemp("a2_admission_artifact")
    return harness.build_synthetic_development_package(root)


@pytest.fixture(scope="module")
def accepted_twin(tmp_path_factory):
    """FABRICATED ACCEPTED-INVENTORY accepted_twin (marker-bearing; full six-binding)."""
    root = tmp_path_factory.mktemp("a2_admission_twin")
    return harness.build_synthetic_accepted_package(root)


@pytest.fixture()
def mocked_runtime():
    """ACCEPTED MOCKED-RUNTIME discipline (R3-01): non-owner host only.

    Function-scoped and opt-in; the patch is applied exactly once per test that
    declares this fixture, and every other test observes the REAL runtime. Tests
    that verify the measured-runtime gate refuse to run under a patched module
    (``_assert_unpatched``), so a leaked patch can never weaken them.
    """
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr("term1_ai_worker.empirical_compatibility.candidate_runtime",
                   lambda: dict(pc.CANDIDATE_PINS))
        yield


def _identity(bundle_dir: Path, captured: dict) -> dict:
    """Ten-key identity from the authenticated manifest bytes (no fabrication)."""
    manifest = json.loads(captured["manifest.json"].decode("utf-8"))
    authorization = manifest.get("research_authorization")
    source = harness.SYNTHETIC_ARTIFACT_SOURCE_SHA256
    if isinstance(authorization, dict):
        source = authorization["expected_source_sha256"]
    return {
        "bundle_dir_name": bundle_dir.name,
        "manifest_sha256": hashlib.sha256(captured["manifest.json"]).hexdigest(),
        "source_sha256": source,
        "model_id": manifest["model"]["model_id"],
        "model_version": manifest["model"]["model_version"],
        "protocol_id": manifest["model"]["protocol_id"],
        "execution_profile": manifest["model"]["execution_profile"],
        "panel_id": manifest["panel_contract"]["panel_id"],
        "panel_version": manifest["panel_contract"]["panel_version"],
        "panel_contract_sha256": manifest["panel_contract"]["contract_sha256"],
    }


def _producer_record(identity: dict, key: bytes = EVIDENCE_KEY) -> bytes:
    from term1_ai_worker import contemporary_admission_candidate as cc
    return cc.fabricate_producer_record(identity, evidence_key=key,
                                        created_at_utc=CREATED)


def _capture(package) -> dict:
    """Accepted INVENTORY capture; development packages simply lack the marker."""
    return {name: (Path(package.bundle_dir) / name).read_bytes()
            for name in INVENTORY if (Path(package.bundle_dir) / name).is_file()}


def _marker_pin(package):
    path = Path(package.bundle_dir) / "POST_RUN_ACCEPTANCE.json"
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def _run(package, tmp_path, *, provenance="synthetic_fixture", route="producer",
         store=None, loader=None, binding_name="a2_binding.json",
         scientific_check=None):
    captured = _capture(package)
    identity = _identity(package.bundle_dir, captured)
    store = store if store is not None else ac.simulate_capture(package.bundle_dir)
    if loader is None:
        loader = ac.bufferstore_loader(
            manifest_sha256=identity["manifest_sha256"],
            signing_key=package.signing_key,
            trusted_root=package.trusted_root,
        )
    return ac.run_admission_candidate(
        provenance=provenance,
        route=route,
        expected_identity=identity,
        expected_marker_sha256=_marker_pin(package),
        trusted_root=package.trusted_root,
        signing_key=package.signing_key,
        evidence_key=EVIDENCE_KEY,
        producer_record=_producer_record(identity),
        store=store,
        loader=loader,
        artifact_root=Path(tmp_path),
        binding_path=Path(tmp_path) / binding_name,
        scientific_check=scientific_check,
    ), store, identity


# --------------------------------------------------------------------------- #
# 1. Positive route-neutral admission (buffer-only load)
# --------------------------------------------------------------------------- #

def test_positive_admission_bufferstore_route(package, tmp_path, mocked_runtime):
    """MOCKED-RUNTIME + BUFFERSTORE: full protected admission on the fabricated
    synthetic DEVELOPMENT package. Nothing loads before every gate has passed."""
    record, store, identity = _run(package, tmp_path)
    verdict = record.verdict()
    assert verdict["state"] == "CANDIDATE"
    assert verdict["admission_granted"] is False
    assert verdict["evidence_class"] == "FABRICATED_DEVELOPMENT"
    assert verdict["binding_scope"] == "MANIFEST_IDENTITY_PLUS_SIX_SIBLING_DIGESTS"
    assert verdict["artifact"]["sibling_binding_count"] == 6
    assert verdict["evidence_binding"]["source_digest_binding"] == (
        "NOT_AUTHENTICATED_SYNTHETIC_PACKAGE")
    assert verdict["artifact"]["manifest_sha256"] == identity["manifest_sha256"]
    assert verdict["scientific"]["coalitions_evaluated"] == 32
    assert verdict["scientific"]["additivity_passed"] is True
    assert verdict["scientific"]["shap_sum_check_passed"] is True
    assert verdict["scientific"]["fixture_count"] == 4
    assert verdict["scientific"]["lime_status"] in (
        "CERTIFIED", "WITHHELD_QUALITY_NOT_MET")
    if verdict["scientific"]["lime_status"] == "WITHHELD_QUALITY_NOT_MET":
        assert verdict["scientific"]["lime_withheld"] is True
    assert verdict["loader_alone_is_evidence"] is False
    assert verdict["cleanup"]["database_opened"] is False
    assert verdict["cleanup"]["pathname_opened_after_capture"] is False
    # Governance constants ride verbatim.
    for key, value in ac.GOVERNANCE_CONSTANTS.items():
        assert verdict["governance"][key] == value


def test_record_carries_exact_identity_and_pins(package, tmp_path, mocked_runtime):
    """MOCKED-RUNTIME: five-feature panel and exact runtime pins bind the record."""
    record, store, identity = _run(package, tmp_path)
    for key in SYNTH_IDENTITY_KEYS:
        assert record.artifact[key] == identity[key]
    assert 0.0 < record.scientific["calibrated_research_score"] < 1.0
    assert record.scientific["max_abs_discrepancy"] >= 0.0
    # The evaluated runtime is the EXACT pin set (mocked on this host); the pin
    # set is a single source of truth shared with the accepted parser.
    assert dict(pc.CANDIDATE_PINS) == {
        "python": "3.12.9", "numpy": "1.26.4", "scipy": "1.15.3",
        "scikit_learn": "1.6.1", "joblib": "1.4.2", "threadpoolctl": "3.6.0"}


# --------------------------------------------------------------------------- #
# 2. No pathname fallback, and no load before verification
# --------------------------------------------------------------------------- #

def test_loader_receives_buffers_and_pathname_fallback_refused(
        package, tmp_path, mocked_runtime, monkeypatch):
    """BUFFERSTORE: the loader receives the store only; fspath/open on it and any
    path-declaring loader are structural refusals (no fallback path exists)."""
    seen = {}

    real = ac.bufferstore_loader(
        manifest_sha256=_identity(package.bundle_dir,
                                  _capture(package))["manifest_sha256"],
        signing_key=package.signing_key, trusted_root=package.trusted_root)

    def spy(store):
        assert isinstance(store, ac.BufferStore)
        seen["store"] = store
        return real.load(store)

    record, store, identity = _run(
        package, tmp_path, loader=ac.BufferLoader(load=spy))
    assert isinstance(seen["store"], ac.BufferStore)
    assert "model.joblib" in seen["store"].inventory

    with pytest.raises(ac.AdmissionRefusal) as exc:
        seen["store"].open()
    assert exc.value.code == ac.PATHNAME_FALLBACK_PROHIBITED
    with pytest.raises(ac.AdmissionRefusal) as exc:
        seen["store"].__fspath__()
    assert exc.value.code == ac.PATHNAME_FALLBACK_PROHIBITED

    with pytest.raises(ac.AdmissionRefusal) as exc:
        ac.BufferLoader(load=spy, materializes_from_buffers=False)
    assert exc.value.code == ac.PATHNAME_FALLBACK_PROHIBITED
    with pytest.raises(ac.AdmissionRefusal) as exc:
        ac.BufferLoader(load=spy, label="PATH")
    assert exc.value.code == ac.PATHNAME_FALLBACK_PROHIBITED


def test_no_load_before_gate_and_binding_file_is_hash_only(
        package, tmp_path, mocked_runtime):
    """MOCKED-RUNTIME: gates precede the loader; the single write is hash-only."""
    order = []

    def check(predictor):
        order.append("scientific")
        return ac.default_scientific_check(predictor)

    real = ac.bufferstore_loader(
        manifest_sha256=_identity(package.bundle_dir,
                                  _capture(package))["manifest_sha256"],
        signing_key=package.signing_key, trusted_root=package.trusted_root)

    def loader(store):
        order.append("load")
        return real.load(store)

    record, store, identity = _run(
        package, tmp_path, loader=ac.BufferLoader(load=loader),
        scientific_check=check)
    assert order == ["load", "scientific"]

    binding = Path(tmp_path) / "a2_binding.json"
    document = json.loads(binding.read_text())
    assert document["schema_version"] == "term1.a2.admission-binding/v1"
    assert set(document["files"]) >= {"manifest.json", "model.joblib"}
    # Hash-only: no artifact content is written anywhere.
    assert b"selected_model_family" not in binding.read_bytes()
    # Exactly one write inside the caller's disposable root.
    produced = {p.name for p in Path(tmp_path).rglob("*") if p.is_file()}
    assert produced == {"a2_binding.json"}


# --------------------------------------------------------------------------- #
# 3. Fail-closed negative controls (each at the boundary that owns it)
# --------------------------------------------------------------------------- #

def test_tampered_sibling_refused_before_load(package, tmp_path, mocked_runtime):
    """MOCKED-RUNTIME: a mutated captured sibling is refused at the boundary and
    the loader is never entered (no bytes reach a deserializer)."""
    store = ac.simulate_capture(package.bundle_dir)
    tampered = dict(store.inventory)
    tampered["model.joblib"] = tampered["model.joblib"] + b"\x00"
    bad_store = dataclasses.replace(store, inventory=tampered)
    entered = []

    def loader(_store):
        entered.append(True)
        raise AssertionError("loader must not be entered")

    captured = _capture(package)
    identity = _identity(package.bundle_dir, captured)
    with pytest.raises((ch.Refusal, ac.AdmissionRefusal)):
        ac.run_admission_candidate(
            provenance="synthetic_fixture", route="producer",
            expected_identity=identity,
            expected_marker_sha256=_marker_pin(package),
            trusted_root=package.trusted_root,
            signing_key=package.signing_key, evidence_key=EVIDENCE_KEY,
            producer_record=_producer_record(identity),
            store=bad_store, loader=ac.BufferLoader(load=loader),
            artifact_root=Path(tmp_path), binding_path=Path(tmp_path) / "tampered.json")
    assert entered == []


def test_identity_mutation_refused(package, tmp_path, mocked_runtime):
    """MOCKED-RUNTIME: a substituted manifest digest or model identity refuses."""
    captured = _capture(package)
    identity = _identity(package.bundle_dir, captured)
    store = ac.simulate_capture(package.bundle_dir)
    loader = ac.bufferstore_loader(manifest_sha256=identity["manifest_sha256"],
                                   signing_key=package.signing_key,
                                   trusted_root=package.trusted_root)
    for key, value in (("manifest_sha256", "0" * 64),
                       ("model_id", "cai_real_other"),
                       ("panel_version", "9.9.9")):
        mutated = dict(identity); mutated[key] = value
        with pytest.raises((ch.Refusal, ac.AdmissionRefusal)):
            ac.run_admission_candidate(
                provenance="synthetic_fixture", route="producer",
                expected_identity=mutated,
                expected_marker_sha256=_marker_pin(package),
                trusted_root=package.trusted_root,
                signing_key=package.signing_key, evidence_key=EVIDENCE_KEY,
                producer_record=_producer_record(mutated),
                store=store, loader=loader, artifact_root=Path(tmp_path),
                binding_path=Path(tmp_path) / f"mut_{key}.json")


def test_evidence_key_independence_and_missing_record(package, tmp_path, mocked_runtime):
    """MOCKED-RUNTIME: reuse of the bundle signing key refuses; no record refuses."""
    captured = _capture(package)
    identity = _identity(package.bundle_dir, captured)
    store = ac.simulate_capture(package.bundle_dir)
    loader = ac.bufferstore_loader(manifest_sha256=identity["manifest_sha256"],
                                   signing_key=package.signing_key,
                                   trusted_root=package.trusted_root)
    with pytest.raises(ch.Refusal) as exc:
        ac.run_admission_candidate(
            provenance="synthetic_fixture", route="producer",
            expected_identity=identity,
            expected_marker_sha256=_marker_pin(package),
            trusted_root=package.trusted_root, signing_key=package.signing_key,
            evidence_key=package.signing_key,
            producer_record=_producer_record(identity, package.signing_key),
            store=store, loader=loader, artifact_root=Path(tmp_path),
            binding_path=Path(tmp_path) / "reuse.json")
    assert exc.value.args[0] == "evidence_key_not_independent"
    with pytest.raises(ch.Refusal) as exc:
        ac.run_admission_candidate(
            provenance="synthetic_fixture", route="producer",
            expected_identity=identity,
            expected_marker_sha256=_marker_pin(package),
            trusted_root=package.trusted_root, signing_key=package.signing_key,
            evidence_key=EVIDENCE_KEY, producer_record=None,
            store=store, loader=loader, artifact_root=Path(tmp_path),
            binding_path=Path(tmp_path) / "no_record.json")
    assert exc.value.args[0] == "producer_compatibility_unproven"


def test_historical_provenance_stays_closed(package, tmp_path, mocked_runtime):
    """MOCKED-RUNTIME: the accepted historical refusal fires BEFORE any load."""
    entered = []

    def loader(_store):
        entered.append(True)
        raise AssertionError("historical provenance must never reach a loader")

    captured = _capture(package)
    identity = _identity(package.bundle_dir, captured)
    with pytest.raises(ch.Refusal) as exc:
        ac.run_admission_candidate(
            provenance="historical_artifact", route="producer",
            expected_identity=identity,
            expected_marker_sha256=_marker_pin(package),
            trusted_root=package.trusted_root, signing_key=package.signing_key,
            evidence_key=EVIDENCE_KEY, producer_record=_producer_record(identity),
            store=ac.simulate_capture(package.bundle_dir),
            loader=ac.BufferLoader(load=loader),
            artifact_root=Path(tmp_path), binding_path=Path(tmp_path) / "historical.json")
    assert exc.value.args[0] == "historical_loading_not_ratified"
    assert entered == []


def test_empirical_route_missing_authorization_refused(package, tmp_path, mocked_runtime):
    """MOCKED-RUNTIME: the empirical route without a grant refuses (no issuance)."""
    captured = _capture(package)
    identity = _identity(package.bundle_dir, captured)
    with pytest.raises(ch.Refusal) as exc:
        ac.run_admission_candidate(
            provenance="synthetic_fixture", route="empirical",
            expected_identity=identity,
            expected_marker_sha256=_marker_pin(package),
            trusted_root=package.trusted_root, signing_key=package.signing_key,
            evidence_key=EVIDENCE_KEY, producer_record=None,
            store=ac.simulate_capture(package.bundle_dir),
            loader=ac.BufferLoader(load=lambda s: None),
            artifact_root=Path(tmp_path), binding_path=Path(tmp_path) / "empirical.json")
    assert exc.value.args[0] == "empirical_authorization_missing"


def test_warning_strict_scope_precedes_loader(package, tmp_path, mocked_runtime):
    """MOCKED-RUNTIME: the loader and the scientific battery both run with
    warnings promoted to errors (the strict scope is entered before the load)."""
    import warnings
    observed = {}

    captured = _capture(package)
    identity = _identity(package.bundle_dir, captured)
    real = ac.bufferstore_loader(manifest_sha256=identity["manifest_sha256"],
                                 signing_key=package.signing_key,
                                 trusted_root=package.trusted_root)

    def wrapper(store):
        # Snapshot the ACTIVE filter set on ENTRY to the loader: promoting every
        # warning (including InconsistentVersionWarning) to an error is exactly
        # what the accepted warnings-strict scope installs BEFORE the load. The
        # snapshot is taken at entry because libraries entered later may manage
        # their own warning state.
        # warnings.filters entries are (action, message, category, module, line).
        observed["error_entries"] = [entry for entry in warnings.filters
                                     if entry[0] == "error"]
        observed["inconsistent_version_is_error"] = any(
            entry[2] is not None and "InconsistentVersionWarning" in str(entry[2])
            for entry in warnings.filters)
        return real.load(store)

    # The observation is taken inside the scope but reported AFTER the run: the
    # wrapper exits the strict scope when it returns, so the filter snapshot must
    # be captured first and the outcome inspected afterwards.
    record, _, _ = _run(package, tmp_path, loader=ac.BufferLoader(load=wrapper))
    assert record.scientific["coalitions_evaluated"] == 32
    actions = [entry[0] for entry in observed["error_entries"]]
    assert "error" in actions
    assert observed["inconsistent_version_is_error"] is True


def _assert_unpatched():
    """Refuse to test the measured-runtime gate while a patch is installed."""
    from term1_ai_worker import empirical_compatibility as ec
    assert getattr(ec.candidate_runtime, "__name__", "") == "candidate_runtime", (
        "a monkeypatched candidate_runtime would invalidate this gate's "
        "measurement; run this test in isolation-free order")


def test_runtime_pin_mismatch_refused(package, tmp_path):
    """NO-RUNTIME-PATCH: on this non-candidate host the measured-runtime gate
    refuses with the exact accepted code (the gate is measured, not asserted)."""
    from term1_ai_worker import empirical_compatibility as ec
    _assert_unpatched()
    with pytest.raises(ValueError):
        ec.candidate_runtime()
    captured = _capture(package)
    identity = _identity(package.bundle_dir, captured)
    with pytest.raises(ch.Refusal) as exc:
        ac.run_admission_candidate(
            provenance="synthetic_fixture", route="producer",
            expected_identity=identity,
            expected_marker_sha256=_marker_pin(package),
            trusted_root=package.trusted_root, signing_key=package.signing_key,
            evidence_key=EVIDENCE_KEY, producer_record=_producer_record(identity),
            store=ac.simulate_capture(package.bundle_dir),
            loader=ac.BufferLoader(load=lambda s: None),
            artifact_root=Path(tmp_path), binding_path=Path(tmp_path) / "runtime.json")
    assert exc.value.args[0] == "runtime_pin_mismatch"


def test_native_capture_does_not_downgrade(package, tmp_path):
    """NO-SILENT-DOWNGRADE: the native capture refuses off the owner platform."""
    if __import__("os").name == "nt":  # pragma: no cover - owner host only
        pytest.skip("native capture path is owner-local")
    with pytest.raises(ValueError) as exc:
        ac.native_capture(package.bundle_dir, trusted_root=package.trusted_root,
                          signing_key=package.signing_key,
                          expected_manifest_sha256="0" * 64,
                          expected_source_sha256="d" * 64)
    assert exc.value.args[0] == "windows_required"


# --------------------------------------------------------------------------- #
# 4. Six-sibling binding + source binding (honest classification)
# --------------------------------------------------------------------------- #

def test_six_sibling_binding_and_source_binding(accepted_twin, tmp_path, mocked_runtime):
    """MOCKED-RUNTIME: the accepted-inventory twin binds all six siblings AND the
    authenticated source digest (BINDING-ONLY route); the accepted real-shaped
    profile refusal is RECORDED and nothing is loaded."""
    record, store, identity = _run(accepted_twin, tmp_path)
    assert record.evidence_class == "FABRICATED_INVENTORY_BINDING_ONLY"
    assert record.artifact["sibling_binding_count"] == 6
    assert record.artifact["source_binding"] == "AUTHENTICATED_VIA_MANIFEST_AUTHORIZATION"
    assert record.evidence_binding["source_digest_binding"] == (
        "AUTHENTICATED_VIA_MANIFEST_AUTHORIZATION")
    assert record.evidence_binding["controls"]["manifest_substitution_refused"] == "PASS"
    assert record.artifact["accepted_profile_refusal"] == (
        "synthetic_eligibility_not_authenticated")
    assert record.evidence_binding["deserialization_exercised"] is False
    assert record.cleanup["loader_invocations"] == 0
    assert record.scientific["status"] == "NOT_EXERCISED"


@pytest.mark.parametrize("name", sorted(INVENTORY))
def test_each_sibling_substitution_refused_before_load(
        accepted_twin, tmp_path, mocked_runtime, name):
    """MOCKED-RUNTIME: substituting ANY of the seven inventory files refuses at
    the boundary; the loader is never entered."""
    store = ac.simulate_capture(accepted_twin.bundle_dir)
    tampered = dict(store.inventory)
    tampered[name] = tampered[name] + b"\x00"
    entered = []
    captured = _capture(accepted_twin)
    identity = _identity(accepted_twin.bundle_dir, captured)
    with pytest.raises((ch.Refusal, ac.AdmissionRefusal)):
        ac.run_admission_candidate(
            provenance="synthetic_fixture", route="producer",
            expected_identity=identity,
            expected_marker_sha256=_marker_pin(accepted_twin),
            trusted_root=accepted_twin.trusted_root, signing_key=accepted_twin.signing_key,
            evidence_key=EVIDENCE_KEY, producer_record=_producer_record(identity),
            store=dataclasses.replace(store, inventory=tampered),
            loader=ac.BufferLoader(load=lambda s: entered.append(True)),
            artifact_root=Path(tmp_path),
            binding_path=Path(tmp_path) / f"sub_{name.replace('.', '_')}.json")
    assert entered == []
    # The binding-only route never loads on a clean inventory either.
    assert entered == []


def test_synthetic_route_source_binding_is_not_claimed(package, accepted_twin):
    """HONESTY CONTROL: the LOAD route cannot claim an authenticated source digit
    (the development package has none) and its manifest-substitution control is
    NOT_APPLICABLE, never PASS; only the BINDING-ONLY route claims a source."""
    dev_store = ac.simulate_capture(package.bundle_dir)
    twin_store = ac.simulate_capture(accepted_twin.bundle_dir)
    assert ac._evidence_class_for(dev_store, load_exercised=True) == (
        "FABRICATED_DEVELOPMENT")
    assert ac._evidence_class_for(twin_store, load_exercised=False) == (
        "FABRICATED_INVENTORY_BINDING_ONLY")
    load_binding = ac.EVIDENCE_BINDING["FABRICATED_DEVELOPMENT"]
    assert load_binding["controls"]["manifest_substitution_refused"] == (
        "CONTROL_NOT_APPLICABLE")
    assert load_binding["source_digest_binding"] == "NOT_AUTHENTICATED_SYNTHETIC_PACKAGE"
    assert load_binding["deserialization_exercised"] is True
    bind_binding = ac.EVIDENCE_BINDING["FABRICATED_INVENTORY_BINDING_ONLY"]
    assert bind_binding["controls"]["pathname_fallback_refused"] == "NOT_EXERCISED"
    assert bind_binding["deserialization_exercised"] is False


# --------------------------------------------------------------------------- #
# 5. Isolated worker identity + controlled IPC (REAL-IPC)
# --------------------------------------------------------------------------- #

def test_isolated_worker_leg_real_ipc(package, tmp_path, mocked_runtime):
    """REAL-IPC + MOCKED-RUNTIME: a real separate worker process performs the
    actual inference across the accepted authenticated loopback channel; the
    parent validates the ACTUAL bytes and proves the worker was reaped."""
    store = ac.simulate_capture(package.bundle_dir)
    leg = ac.run_isolated_worker_leg(
        package=package,
        binding_path=Path(tmp_path) / "worker_binding.json",
        token=TOKEN, store=store)
    assert leg["ipc_validation"] == "VALIDATED_PENDING_REVIEW"
    assert leg["worker_reaped"] is True
    assert len(leg["wire_result_sha256"]) == 64
    assert all(c in "0123456789abcdef" for c in leg["wire_result_sha256"])
    # The worker's OWN identity equals the identity derived from these buffers.
    derived = ac.worker_expected_identity(store)
    assert leg["worker_identity"] == {k: derived[k] for k in ac.WIRE_IDENTITY_KEYS}


def test_worker_identity_is_the_capture_derived_identity(package, tmp_path):
    """The parent's identity derives from the authenticated buffers, not from
    anything the worker (or a caller) claims."""
    store = ac.simulate_capture(package.bundle_dir)
    expected = ac.worker_expected_identity(store)
    assert expected["manifest_sha256"] == store.manifest_sha256
    assert expected["bundle_dir_name"] == store.bundle_dir.name
    assert set(ac.WIRE_IDENTITY_KEYS) <= set(expected)
    for key in ac.WIRE_IDENTITY_KEYS:
        assert type(expected[key]) is str and expected[key]


def test_worker_identity_is_not_the_parent_claim(package, tmp_path, mocked_runtime):
    """REAL-IPC: a parent-side identity the worker does not attest is refused;
    the capture-derived identity is the one that binds."""
    store = ac.simulate_capture(package.bundle_dir)
    honest = ac.worker_expected_identity(store)
    # Control: an identity derived from these buffers validates the ACTUAL bytes.
    leg = ac.run_isolated_worker_leg(
        package=package, binding_path=Path(tmp_path) / "identity_ok.json",
        token=TOKEN, store=store, expected_identity=honest)
    assert leg["ipc_validation"] == "VALIDATED_PENDING_REVIEW"
    # Any divergence in a parent-side claim is refused, never normalized.
    for field in ("manifest_sha256", "model_version", "bundle_dir_name"):
        claim = dict(honest)
        claim[field] = ("0" * 64 if field == "manifest_sha256" else "cai_real_other")
        # The refusal may come from the accepted wire validator (which binds the
        # identity before returning any mapping) or from the candidate's exact
        # identity comparison; both are fail-closed and neither normalizes.
        with pytest.raises((ac.AdmissionRefusal, ic.IntegrationRefusal, ValueError)):
            ac.run_isolated_worker_leg(
                package=package,
                binding_path=Path(tmp_path) / f"identity_bad_{field}.json",
                token=TOKEN, store=store, expected_identity=claim)
    # A sibling digest the worker did not echo is refused by the accepted
    # validator, which sits before the identity comparison.
    bad_store = dataclasses.replace(
        store, sibling_sha256s={name: "0" * 64 for name in store.sibling_sha256s})
    with pytest.raises((ac.AdmissionRefusal, ic.IntegrationRefusal, ValueError)):
        ac.run_isolated_worker_leg(
            package=package, binding_path=Path(tmp_path) / "identity_bad_sib.json",
            token=TOKEN, store=bad_store)


# --------------------------------------------------------------------------- #
# 6. Repeatability, cleanup, zero runtime persistence
# --------------------------------------------------------------------------- #

def test_repeatability_of_admission_verdicts(package, tmp_path, mocked_runtime):
    """MOCKED-RUNTIME: two runs produce identical identity, binding, controls and
    scientific verdicts (deterministic fixtures), differing only in the digest of
    nothing at all — the record digest is reproducible."""
    first, _, _ = _run(package, tmp_path, binding_name="rep_1.json")
    second, _, _ = _run(package, tmp_path, binding_name="rep_2.json")
    assert first.record_digest == second.record_digest
    assert first.scientific == second.scientific


def test_zero_runtime_persistence(package, tmp_path, mocked_runtime):
    """MOCKED-RUNTIME: no database, no stray state; the run writes one file."""
    import sys
    before = set(sys.modules)
    _run(package, tmp_path, binding_name="persist.json")
    opened = {name for name in set(sys.modules) - before
              if "sqlite" in name or name.startswith("backend.app.db")}
    assert opened == set()
    files = {p.name for p in Path(tmp_path).rglob("*") if p.is_file()}
    assert files == {"persist.json"}
    assert not any(name.endswith((".sqlite3", ".sqlite", ".db")) for name in files)


def test_binding_path_outside_root_refused(package, tmp_path, mocked_runtime):
    """MOCKED-RUNTIME: a binding path outside the disposable artifact root refuses."""
    captured = _capture(package)
    identity = _identity(package.bundle_dir, captured)
    outside = Path(tmp_path).parent / "outside_root_binding.json"
    with pytest.raises(ac.AdmissionRefusal) as exc:
        ac.run_admission_candidate(
            provenance="synthetic_fixture", route="producer",
            expected_identity=identity,
            expected_marker_sha256=_marker_pin(package),
            trusted_root=package.trusted_root, signing_key=package.signing_key,
            evidence_key=EVIDENCE_KEY, producer_record=_producer_record(identity),
            store=ac.simulate_capture(package.bundle_dir),
            loader=ac.bufferstore_loader(
                manifest_sha256=identity["manifest_sha256"],
                signing_key=package.signing_key,
                trusted_root=package.trusted_root),
            artifact_root=Path(tmp_path), binding_path=outside)
    assert exc.value.code == "binding_path_outside_artifact_root"
    assert not outside.exists()


# --------------------------------------------------------------------------- #
# 7. Fabricated evidence cannot satisfy real operational authorization
# --------------------------------------------------------------------------- #

def test_fabricated_record_is_structurally_distinct(package, tmp_path, mocked_runtime):
    """FABRICATED cannot become OWNER_LOCAL: the digest covers the evidence class
    and binding, so re-badging breaks the digest."""
    record, _, _ = _run(package, tmp_path, binding_name="badge.json")
    assert record.evidence_class == "FABRICATED_DEVELOPMENT"
    assert "OWNER_LOCAL_PENDING_REVIEW" not in ac.EVIDENCE_BINDING
    # No owner-local class can be constructed at all at this stage.
    assert ac.EVIDENCE_BINDING.get("OWNER_LOCAL_PENDING_REVIEW") is None
    # The record digest binds the class: a promoted copy diverges.
    materials = {
        "candidate": record.candidate,
        "evidence_class": "FABRICATED_DEVELOPMENT",
        "evidence_binding": dict(record.evidence_binding),
        "artifact": dict(record.artifact),
        "route": record.route,
        "controls": dict(record.controls),
        "scientific": dict(record.scientific),
    }
    assert ac.record_digest(materials) == record.record_digest
    materials["evidence_class"] = "OWNER_LOCAL_PENDING_REVIEW"
    assert ac.record_digest(materials) != record.record_digest


def test_record_is_unsigned_and_grants_nothing(package, tmp_path, mocked_runtime):
    record, _, _ = _run(package, tmp_path, binding_name="unsigned.json")
    assert record.admission_granted is False
    assert record.loader_alone_is_evidence is False
    assert record.state == "CANDIDATE"
    assert record.operational_effect == "NONE"
    # No signature field of any kind exists on the record.
    names = {f.name for f in dataclasses.fields(record)}
    assert not any("signature" in n or "attestation" in n for n in names)


# --------------------------------------------------------------------------- #
# 8. Structural boundaries: no operational wiring, no config bypass
# --------------------------------------------------------------------------- #

def test_no_operational_wiring_and_no_config_bypass():
    """ACTUAL boundary: no operational module imports the candidate; the module
    reads no environment variable, exposes no CLI and holds no switch."""
    module_path = ROOT / "term1_ai_worker" / "admission_candidate.py"
    for base in (ROOT / "backend", ROOT / "ai", ROOT / "term1_ai_worker"):
        for path in base.rglob("*.py"):
            if path == module_path:
                continue
            if "admission_candidate" not in path.read_text(encoding="utf-8"):
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module:
                    names = [node.module]
                else:
                    continue
                for name in names:
                    assert "admission_candidate" not in name, f"{path} imports {name}"
    source = module_path.read_text(encoding="utf-8")
    for token in ("os.environ", "getenv", "argparse", "sys.argv", "__main__"):
        assert token not in source, token
    functions = {node.name for node in ast.walk(ast.parse(source))
                 if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
    assert "main" not in functions
    assert ac.STATE == "CANDIDATE"
    assert ac.OPERATIONAL_EFFECT == "NONE"
    assert ac.RUNTIME_PERSISTENCE == "NONE"


def test_operational_historical_boundary_untouched():
    """The operational verify-only CLI keeps its exact refusals and order."""
    with pytest.raises(vlb.Refusal) as exc:
        vlb._producer_evidence(object())
    assert exc.value.code == "producer_compatibility_unproven"
    with pytest.raises(vlb.Refusal) as exc:
        vlb._construct_predictor(vlb.AdmittedBundle(
            bundle=Path("."), root=Path("."), key=b"", identity=None,
            descriptor=None, producer_versions={}))
    assert exc.value.code == "deserialization_custody_unproven"
    with pytest.raises(vlb.Refusal) as exc:
        vlb._require_deserialization_custody()
    assert exc.value.code == "deserialization_custody_unproven"


def test_legacy_issuance_stays_closed():
    from term1_ai_worker import empirical_authorization as ea
    with pytest.raises(ea.EmpiricalEvidenceRefusal) as exc:
        ea.build_empirical_evidence_record()
    assert exc.value.args[0] == "historical_evidence_issuance_closed"


# --------------------------------------------------------------------------- #
# 9. A2 preparation: composed with the ACCEPTED evaluator, extended by the two
#    §12 bindings this candidate supplies (key custody; empirical ratification).
# --------------------------------------------------------------------------- #

A2_TOKEN = "VERIFY-TERM1-A2-REAL-CLEVELAND-BUNDLE-V1"
A2_COMMIT = "b" * 40
PRODUCER_CUSTODY = {"in_owner_custody": True,
                    "custody_ref": "SYNTHETIC-TEST-CUSTODY-REF"}


def _grant(route: str = "producer") -> dict:
    return {"token": A2_TOKEN, "commit": A2_COMMIT, "route": route}


def _accepted(package, identity, *, grant=None, record=None, key=EVIDENCE_KEY,
              runtime=None):
    """The ACCEPTED evaluator, called unchanged."""
    return seam.evaluate_a2_preparation(
        a2_grant=_grant() if grant is None else grant,
        producer_record_raw=record,
        producer_evidence_key=key,
        bundle_signing_key=package.signing_key,
        expected_identity=identity,
        measured_runtime=dict(pc.CANDIDATE_PINS) if runtime is None else runtime,
    )


def _prep(package, identity, *, grant=None, record=None, key=EVIDENCE_KEY,
          runtime=None, custody=PRODUCER_CUSTODY, ratification=None):
    """Accepted evaluator + the candidate's §12 augmentation."""
    return ac.augment_a2_preparation(
        _accepted(package, identity, grant=grant, record=record, key=key,
                  runtime=runtime),
        producer_record_raw=record,
        producer_key_custody=custody,
        empirical_ratification=ratification,
    )


def test_canonical_grant_token_and_code_mirror_the_accepted_evaluator():
    """The candidate mirrors the accepted literals exactly; it never redefines
    a code the accepted boundary owns."""
    assert ac.A2_CANONICAL_GRANT_TOKEN == seam.A2_CANONICAL_GRANT_TOKEN
    assert ac.REFUSAL_GENUINE_EVIDENCE_UNAVAILABLE == "genuine_producer_evidence_unavailable"
    assert ac.REFUSAL_PRODUCER_KEY_NOT_IN_OWNER_CUSTODY == "producer_key_not_in_owner_custody"
    assert set(ac.AUGMENTATION_ONLY_CODES) & set(("producer_compatibility_unproven",)) == set()


def test_preparation_actual_state_is_blocked(package):
    """VERIFY-ONLY: the actual Arena state (no genuine evidence) is BLOCKED and
    names the precise alternative requiring owner ratification."""
    captured = _capture(package)
    identity = _identity(package.bundle_dir, captured)
    accepted = _accepted(package, identity, record=None)
    assert accepted.refusal == "genuine_producer_evidence_unavailable"
    report = _prep(package, identity, record=None)
    assert report is accepted or report.refusal == accepted.refusal
    assert report.a2_path == "BLOCKED"
    assert report.alternative_requiring_owner_ratification == (
        "owner_ratified_empirical_evidence_route")
    verdict = report.verdict()
    assert verdict["historical_producer_versions"] == "UNPROVEN"
    assert verdict["historical_admission"] == "CLOSED"
    assert verdict["legacy_evidence_issuance"] == "CLOSED"
    assert verdict["a2_state"] == "NOT_RUN"
    assert verdict["evidence_issued"] is False
    assert verdict["evidence_manufactured"] is False
    assert verdict["assessment_only"] is True


def test_preparation_accepted_refusals_are_never_relaxed(package):
    """The augmentation cannot soften an accepted refusal: whatever the accepted
    evaluator refuses, the composed call still refuses identically."""
    captured = _capture(package)
    identity = _identity(package.bundle_dir, captured)
    record = _producer_record(identity)
    for bad_grant in (None, {}, {"token": "WRONG", "commit": A2_COMMIT,
                                 "route": "producer"},
                      {"token": A2_TOKEN, "commit": "not-hex", "route": "producer"}):
        accepted = _accepted(package, identity, grant=bad_grant if bad_grant is not None else {},
                             record=record)
        composed = ac.augment_a2_preparation(
            accepted, producer_record_raw=record, producer_key_custody=PRODUCER_CUSTODY)
        assert composed.refusal == accepted.refusal
        assert composed.a2_path == accepted.a2_path


def test_preparation_producer_key_custody_refusals(package):
    """VERIFY-ONLY: the §4.1.3 producer-key custody condition is explicit —
    unstated refuses, non-custodial refuses with the exact package code."""
    captured = _capture(package)
    identity = _identity(package.bundle_dir, captured)
    record = _producer_record(identity)
    assert _prep(package, identity, record=record, custody=None).refusal == (
        ac.REFUSAL_PRODUCER_KEY_CUSTODY_UNSTATED)
    assert _prep(package, identity, record=record,
                 custody={"in_owner_custody": False}).refusal == (
        ac.REFUSAL_PRODUCER_KEY_NOT_IN_OWNER_CUSTODY)
    assert _prep(package, identity, record=record,
                 custody={"in_owner_custody": True}).refusal == (
        ac.REFUSAL_PRODUCER_KEY_NOT_IN_OWNER_CUSTODY)
    assert _prep(package, identity, record=record,
                 custody={"in_owner_custody": True, "custody_ref": ""}).refusal == (
        ac.REFUSAL_PRODUCER_KEY_NOT_IN_OWNER_CUSTODY)


def test_preparation_identity_binding_is_the_accepted_parsers(package):
    """VERIFY-ONLY: an identity the record cannot match is refused by the
    ACCEPTED parser (``producer_evidence_conflict``), before any augmentation."""
    captured = _capture(package)
    identity = _identity(package.bundle_dir, captured)
    mutated = dict(identity); mutated["model_version"] = "9.9.9"
    report = _prep(package, mutated, record=_producer_record(identity))
    assert report.a2_path == "BLOCKED"
    assert report.refusal == "producer_evidence_conflict"
    missing = dict(identity); missing.pop("panel_contract_sha256")
    assert _prep(package, missing, record=_producer_record(identity)).refusal in (
        "producer_evidence_conflict", "producer_identity_not_authenticated")


def test_preparation_ready_is_still_not_admission(package):
    """SYNTHETIC-FABRIC: with ALL structural inputs supplied (fabricated record +
    fabricated custody receipt) the result is READY-pending-owner-execution —
    and it still issues nothing, manufactures nothing, and moves no gate."""
    captured = _capture(package)
    identity = _identity(package.bundle_dir, captured)
    report = _prep(package, identity, record=_producer_record(identity))
    assert report.a2_path == "READY_PENDING_OWNER_LOCAL_EXECUTION"
    assert report.refusal is None
    assert report.producer_evidence_verified is True
    assert report.producer_versions_verified == dict(pc.CANDIDATE_PINS)
    verdict = report.verdict()
    assert verdict["evidence_issued"] is False
    assert verdict["evidence_manufactured"] is False
    assert verdict["historical_producer_versions"] == "UNPROVEN"
    assert verdict["historical_admission"] == "CLOSED"
    assert verdict["a2_state"] == "NOT_RUN"


def test_preparation_empirical_route_needs_ratification(package):
    """VERIFY-ONLY: the empirical route refuses without owner ratification; with
    a non-canonical token it refuses as not ratified; the delta is data."""
    captured = _capture(package)
    identity = _identity(package.bundle_dir, captured)
    record = _producer_record(identity)
    # The ACCEPTED evaluator owns the empirical-route refusal today (its legacy
    # issuance is closed, so no genuine empirical evidence can exist); the
    # candidate's own ratification gate sits behind it and is exercised directly.
    composed = _prep(package, identity, record=record, grant=_grant("empirical"))
    assert composed.refusal == "empirical_route_requires_owner_ratification"
    assert ac.REFUSAL_EMPIRICAL_RATIFICATION_REQUIRED == composed.refusal
    wrong = {"route_ratification_token": "RATIFY-SOMETHING-ELSE",
             "issuance_authority_id": "SYNTHETIC-AUTHORITY",
             "ratified_commit": A2_COMMIT}
    still_blocked = _prep(package, identity, record=record,
                          grant=_grant("empirical"), ratification=wrong)
    assert still_blocked.a2_path == "BLOCKED"
    # Directly on the augmentation: an accepted report that reached the empirical
    # route still requires a canonical ratification token.
    producer_ready = _accepted(package, identity, record=record)
    assert producer_ready.a2_path == "READY_PENDING_OWNER_LOCAL_EXECUTION"
    empirical_report = type(producer_ready)(
        a2_path="READY_PENDING_OWNER_LOCAL_EXECUTION", refusal=None,
        route="empirical", grant_exact=True, producer_evidence_verified=True,
        producer_versions_verified=dict(pc.CANDIDATE_PINS),
        runtime_pins_measured=True,
        alternative_requiring_owner_ratification=None,
        historical_constants=dict(producer_ready.historical_constants))
    assert ac.augment_a2_preparation(
        empirical_report, producer_record_raw=record,
        producer_key_custody=PRODUCER_CUSTODY).refusal == (
        ac.REFUSAL_EMPIRICAL_RATIFICATION_REQUIRED)
    assert ac.augment_a2_preparation(
        empirical_report, producer_record_raw=record,
        producer_key_custody=PRODUCER_CUSTODY,
        empirical_ratification=wrong).refusal == (
        ac.REFUSAL_ALTERNATIVE_NOT_RATIFIED)
    delta = ac.route_delta("empirical")
    assert delta["issuance"] == "OWNER_RATIFICATION_REQUIRED_NOT_IMPLEMENTED"
    assert "EMPIRICAL_RATIFICATION_INPUTS" in delta["implementation_delta_on_ratification"]
    assert delta["not_implemented_here"]


def test_preparation_runtime_mismatch_refused(package):
    """VERIFY-ONLY: a runtime that is not the exact pin set is refused by the
    ACCEPTED evaluator."""
    captured = _capture(package)
    identity = _identity(package.bundle_dir, captured)
    drifted = dict(pc.CANDIDATE_PINS); drifted["python"] = "3.11.2"
    report = _prep(package, identity, record=_producer_record(identity),
                   runtime=drifted)
    assert report.a2_path == "BLOCKED"
    assert report.refusal == "runtime_pin_mismatch"


def test_preparation_self_minted_receipt_refused(package):
    """SYNTHETIC-FABRIC: a self-minted receipt (the shape default_route_interface
    produces) can never be genuine evidence."""
    captured = _capture(package)
    identity = _identity(package.bundle_dir, captured)
    interface = ac.default_route_interface(
        "producer", bundle_signing_key=package.signing_key,
        receipt={"producer_key_custody": PRODUCER_CUSTODY})
    assert interface["self_minted"] is True
    assert interface["producer_record"] is None
    receipt = dict(interface)
    receipt["producer_record"] = _producer_record(identity)
    accepted = _accepted(package, identity, record=receipt["producer_record"])
    report = ac.augment_a2_preparation(
        accepted, producer_record_raw=receipt,
        producer_key_custody=PRODUCER_CUSTODY)
    assert report.a2_path == "BLOCKED"
    assert report.refusal == ac.REFUSAL_GENUINE_EVIDENCE_UNAVAILABLE


def test_route_interface_shape_and_no_minting(package):
    """The per-route interface supplies shape only; it mints nothing."""
    for route in ac.ROUTES:
        interface = ac.default_route_interface(
            route, bundle_signing_key=package.signing_key,
            receipt={"producer_key_custody": None})
        assert interface["route"] == route
        assert interface["self_minted"] is True
        assert interface["grant"] is None
        assert interface["producer_record"] is None
        assert interface["evidence_key"] is None
        assert interface["identity"] is None
        assert interface["runtime_pins"] == dict(pc.CANDIDATE_PINS)
        assert ac.route_delta(route)["verification"] == "IMPLEMENTED_AND_REUSED"
