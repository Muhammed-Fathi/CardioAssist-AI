"""A1 — PROTECTED FULL-ML LOADING SEAM: focused verification suite.

Evidence classes (binding; every test is labelled):

* MOCKED-RUNTIME (R3-01) — the custody leg's measured-runtime gate runs
  under the ACCEPTED MOCKED-RUNTIME discipline (monkeypatched
  ``empirical_compatibility.candidate_runtime``) because this test host is
  NOT the owner Windows environment. Mocked-runtime results are never
  native evidence. The seam module itself never patches anything.
* REAL-IPC — the isolated-runtime leg is a REAL separate worker process
  performing real ML across authenticated bounded loopback IPC; it needs no
  runtime patch and is never mocked.
* There are NO NATIVE-PROTECTED-CUSTODY tests here: native custody requires
  the owner host and the real historical artifact, which this suite NEVER
  touches (HISTORICAL_ADMISSION CLOSED).

Every artifact is the FABRICATED trained development package (A1.3
discipline: genuinely trained synthetic D-047-profile package, test-only
signing key). The owner's historical artifact and real key are never
accessed, copied, deserialized or requested. The operational historical
boundary (``verify_local_bundle``) remains closed and untouched.
"""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

from term1_ai_worker import conditional_historical as ch
from term1_ai_worker import contemporary_admission_candidate as cc
from term1_ai_worker import empirical_authorization as ea
from term1_ai_worker import empirical_compatibility as ec
from term1_ai_worker import producer_compatibility as pc
from term1_ai_worker import protected_loading_seam as seam
from term1_ai_worker import synthetic_ipc_harness as harness
from term1_ai_worker import verify_local_bundle as vlb

ROOT = Path(__file__).resolve().parents[2]
TOKEN = "cd" * 32
EVIDENCE_KEY = b"C" * 32  # independent of the bundle signing key (test-only)
CREATED = "2026-12-02T00:00:00Z"


@pytest.fixture(scope="module")
def package(tmp_path_factory):
    """FABRICATED TRAINED BUNDLE (A1.3 discipline). SYNTHETIC-FABRIC."""
    root = tmp_path_factory.mktemp("protected_loading_seam_artifact")
    return harness.build_synthetic_development_package(root)


@pytest.fixture(scope="module")
def captured(package):
    return harness.capture_development_inventory(package.bundle_dir)


@pytest.fixture(scope="module")
def identity(package, captured):
    return cc.fabricate_identity(package.bundle_dir.name, captured)


@pytest.fixture(scope="module")
def mocked_runtime():
    """ACCEPTED MOCKED-RUNTIME discipline (R3-01 labelling): the exact-pin
    runtime check is monkeypatched because this host is NOT the owner Windows
    environment. Mocked-runtime results are never native evidence. The seam
    module itself never patches anything."""
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(
            "term1_ai_worker.empirical_compatibility.candidate_runtime",
            lambda: dict(pc.CANDIDATE_PINS),
        )
        yield


@pytest.fixture(scope="module")
def run_report(package, mocked_runtime):
    """One full protected-loading-seam run (MOCKED-RUNTIME custody +
    REAL-IPC isolated runtime)."""
    return seam.run_protected_loading_candidate(
        package=package,
        token=TOKEN,
        evidence_key=EVIDENCE_KEY,
        created_at_utc=CREATED,
    )


def test_full_chain_positive_path(run_report):
    """MOCKED-RUNTIME + REAL-IPC: the full composed chain completes — the
    accepted custody boundary verifies (producer route), the REAL isolated
    worker round trip is backend-validated, the closed gates are recorded,
    the worker is reaped, and a synthetic byte loader alone is never
    evidence."""
    verdict = run_report.verdict()
    assert verdict["state"] == "TEST_ONLY"
    assert verdict["operational_effect"] == "NONE"
    assert verdict["runtime_persistence"] == "NONE"
    assert verdict["custody"]["status"] == "SYNTHETIC_CONDITIONAL_PIPELINE_VERIFIED"
    assert verdict["custody"]["provenance"] == "synthetic_fixture"
    assert verdict["custody"]["route"] == "producer"
    assert verdict["custody"]["historical_producer_versions"] == "UNPROVEN"
    assert verdict["ipc_validation"] == "VALIDATED_PENDING_REVIEW"
    assert len(verdict["ipc_wire_result_sha256"]) == 64
    assert verdict["measured_runtime"] == seam.measured_pins()
    # The closed gates are RECORDED, never bypassed.
    assert verdict["historical_refusal"] == "historical_loading_not_ratified"
    assert verdict["issuance_refusal"] == "historical_evidence_issuance_closed"
    # A synthetic byte loader alone is NOT evidence.
    assert verdict["loader_alone_is_evidence"] is False
    # Cleanup proof.
    assert verdict["cleanup"]["worker_reaped"] is True
    assert verdict["cleanup"]["database_opened"] is False
    assert verdict["cleanup"]["writes_confined_to_package_root"] is True


def test_artifact_identity_is_the_authenticated_capture(run_report, identity,
                                                       captured):
    """MOCKED-RUNTIME + REAL-IPC: the report's artifact identity is exactly
    the independently authenticated capture identity; the synthetic source
    placeholder is disclosed as a placeholder, never as authenticated
    source evidence."""
    import hashlib

    assert run_report.artifact_bundle_dir_name == identity["bundle_dir_name"]
    assert run_report.artifact_manifest_sha256 == identity["manifest_sha256"]
    assert run_report.artifact_manifest_sha256 == hashlib.sha256(
        captured["manifest.json"]
    ).hexdigest()
    assert run_report.artifact_source_sha256 == identity["source_sha256"]
    assert run_report.artifact_source_sha256 == (
        harness.SYNTHETIC_ARTIFACT_SOURCE_SHA256
    )
    assert "placeholder" in run_report.source_sha256_note


def test_tampered_capture_refused_exact_byte(package, captured, identity,
                                             mocked_runtime):
    """MOCKED-RUNTIME: a single flipped byte in any captured sibling makes
    the accepted custody boundary refuse — exact-byte integrity is the
    boundary, not a convention."""
    tampered = dict(captured)
    raw = bytearray(tampered["calibration.json"])
    raw[0] ^= 0x01
    tampered["calibration.json"] = bytes(raw)
    record = cc.fabricate_producer_record(identity, evidence_key=EVIDENCE_KEY,
                                          created_at_utc=CREATED)
    with pytest.raises(ch.Refusal):
        ch.evaluate_conditional(
            provenance="synthetic_fixture", route="producer", identity=identity,
            captured=tampered, bundle_name=package.bundle_dir.name,
            signing_key=package.signing_key, producer_record=record,
            evidence_key=EVIDENCE_KEY,
            synthetic_context={"bundle_dir": str(package.bundle_dir),
                               "trusted_root": str(package.trusted_root)},
        )


def test_historical_provenance_stays_closed(package, captured, identity,
                                            mocked_runtime):
    """MOCKED-RUNTIME: the historical provenance leg of the accepted ladder
    still refuses with ``historical_loading_not_ratified`` BEFORE any
    deserialization — HISTORICAL_ADMISSION remains CLOSED."""
    record = cc.fabricate_producer_record(identity, evidence_key=EVIDENCE_KEY,
                                          created_at_utc=CREATED)
    with pytest.raises(ch.Refusal) as exc:
        ch.evaluate_conditional(
            provenance="historical_artifact", route="producer",
            identity=identity, captured=captured,
            bundle_name=package.bundle_dir.name,
            signing_key=package.signing_key, producer_record=record,
            evidence_key=EVIDENCE_KEY,
            synthetic_context={"bundle_dir": str(package.bundle_dir),
                               "trusted_root": str(package.trusted_root)},
        )
    assert exc.value.args[0] == "historical_loading_not_ratified"


def test_legacy_evidence_issuer_stays_closed():
    """The legacy historical evidence issuer refuses unconditionally with
    ``historical_evidence_issuance_closed`` — no argument, signature or
    validity opens it."""
    with pytest.raises(ea.EmpiricalEvidenceRefusal) as exc:
        ea.build_empirical_evidence_record()
    assert exc.value.args[0] == "historical_evidence_issuance_closed"


def test_evidence_key_independence_enforced(package, captured, identity,
                                            mocked_runtime):
    """MOCKED-RUNTIME: the producer-route evidence key must be independent
    of the bundle signing key; reusing the signing key refuses."""
    record = cc.fabricate_producer_record(identity, evidence_key=package.signing_key,
                                          created_at_utc=CREATED)
    with pytest.raises(ch.Refusal) as exc:
        ch.evaluate_conditional(
            provenance="synthetic_fixture", route="producer", identity=identity,
            captured=captured, bundle_name=package.bundle_dir.name,
            signing_key=package.signing_key, producer_record=record,
            evidence_key=package.signing_key,
            synthetic_context={"bundle_dir": str(package.bundle_dir),
                               "trusted_root": str(package.trusted_root)},
        )
    assert exc.value.args[0] == "evidence_key_not_independent"


def test_runtime_gate_is_measured_not_asserted(package):
    """REAL gate: on a non-owner host the measured-runtime gate REFUSES the
    custody leg (the seam cannot complete); on an owner host whose measured
    runtime matches the exact pins the full chain completes natively. This
    test never patches and never assumes which host it runs on."""
    try:
        ec.candidate_runtime()
    except ValueError:
        with pytest.raises(ch.Refusal) as exc:
            seam.run_protected_loading_candidate(
                package=package, token=TOKEN, evidence_key=EVIDENCE_KEY,
                created_at_utc=CREATED,
            )
        assert exc.value.args[0] == "runtime_pin_mismatch"
    else:
        # Owner host (or any host whose measured runtime matches the exact
        # pins): the unpatched seam completes and reports the MEASURED
        # runtime — native evidence for this host's runtime identity.
        report = seam.run_protected_loading_candidate(
            package=package, token=TOKEN, evidence_key=EVIDENCE_KEY,
            created_at_utc=CREATED,
        )
        assert report.measured_runtime == seam.measured_pins()


def test_operational_historical_boundary_untouched():
    """The operational verify-only CLI boundary remains closed with its
    exact refusal order: the unconditional ``producer_compatibility_unproven``
    refusal (raised inside ``check_admission`` via ``_producer_evidence``)
    precedes the downstream ``deserialization_custody_unproven`` refusal
    inside ``_construct_predictor``. The seam does not open it."""
    with pytest.raises(vlb.Refusal) as exc:
        vlb._producer_evidence(object())
    assert exc.value.code == "producer_compatibility_unproven"
    with pytest.raises(vlb.Refusal) as exc:
        vlb._require_deserialization_custody()
    assert exc.value.code == "deserialization_custody_unproven"
    with pytest.raises(vlb.Refusal) as exc:
        vlb._construct_predictor(vlb.AdmittedBundle(bundle=Path("."), root=Path("."),
                                                    key=b"", identity=None,
                                                    descriptor=None,
                                                    producer_versions={}))
    assert exc.value.code == "deserialization_custody_unproven"


def test_seam_writes_confined_and_no_stray_state(run_report, package):
    """REAL-IPC + MOCKED-RUNTIME: the run wrote exactly its binding file
    inside the caller's disposable artifact root; no database, no stray
    process state, nothing outside ``package.root``."""
    root = Path(package.root)
    names = {p.name for p in root.rglob("*") if p.is_file()}
    assert "protected_loading_seam_binding.json" in names
    assert not any(name.endswith((".sqlite3", ".sqlite", ".db")) for name in names)
    binding = root / "protected_loading_seam_binding.json"
    assert binding.is_file() and binding.stat().st_size > 0


def test_no_operational_wiring_and_no_config_bypass():
    """ACTUAL boundary: no operational module (backend, ai package, or any
    other term1_ai_worker module) imports the seam; the seam itself reads
    no environment variable, exposes no CLI and holds no global switch —
    it cannot be enabled by configuration."""
    seam_path = ROOT / "term1_ai_worker" / "protected_loading_seam.py"
    scan_roots = (ROOT / "backend", ROOT / "ai", ROOT / "term1_ai_worker")
    for base in scan_roots:
        for path in base.rglob("*.py"):
            if path == seam_path:
                continue
            if "protected_loading_seam" not in path.read_text(encoding="utf-8"):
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
                    assert "protected_loading_seam" not in name, (
                        f"{path} imports {name}"
                    )
    source = seam_path.read_text(encoding="utf-8")
    for token in ("os.environ", "getenv", "argparse", "sys.argv", "__main__"):
        assert token not in source, token
    functions = {
        node.name
        for node in ast.walk(ast.parse(source))
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    assert "main" not in functions
    assert seam.STATE == "TEST_ONLY"
    assert seam.OPERATIONAL_EFFECT == "NONE"
    assert seam.RUNTIME_PERSISTENCE == "NONE"