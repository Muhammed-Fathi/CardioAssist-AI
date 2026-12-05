"""The pinned IBEE copy must be byte-identical to the recorded source revision.

Two independent checks per file:

1. the SHA-256 recorded in ``data/ibee/SOURCES.json`` matches the bytes on disk;
2. the git blob hash of the file on disk matches the blob hash of
   ``6ca8f60e:term1_explanations/<path>`` in *this* repository, which is the
   authoritative statement that the copy was never edited.

UI-R1 swapped the pin from the earlier branch snapshot ``694f42b1`` to the
IBEE-R1 commit ``6ca8f60e`` and added four design-only files. The old revision
stays reachable (it is an ancestor) for the historical comparison, but it is not
the pin any more.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import pytest

IBEE_REVISION = "6ca8f60e15049e4ee7b8e7069814940ec0eac166"
IBEE_TREE = "ca6f33bf52a1b504e1ad1bd93ac48ca58b4ae62c"
SUPERSEDED_REVISION = "694f42b1ab7ea02b44ecae9a29e90fba7b641c85"


def _sources(dashboard_root: Path) -> dict:
    return json.loads((dashboard_root / "term1_dashboard" / "data" / "ibee" / "SOURCES.json").read_text("utf-8"))


def _git(*args: str, cwd: Path) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


def _blob_hash(path: Path, cwd: Path) -> str:
    return _git("hash-object", str(path), cwd=cwd)


@pytest.fixture(scope="module")
def repo(dashboard_root: Path) -> Path:
    root = _git("rev-parse", "--show-toplevel", cwd=dashboard_root)
    return Path(root)


def test_pinned_revision_is_present(repo: Path):
    _git("cat-file", "-e", f"{IBEE_REVISION}^{{commit}}", cwd=repo)


def test_pinned_tree_matches(repo: Path):
    assert _git("rev-parse", f"{IBEE_REVISION}^{{tree}}", cwd=repo) == IBEE_TREE


@pytest.mark.parametrize("entry", list(range(12)))
def test_sha256_matches_record(dashboard_root: Path, entry: int):
    document = _sources(dashboard_root)
    record = document["files"][entry]
    path = dashboard_root / "term1_dashboard" / "data" / "ibee" / record["local_path"]
    assert path.exists(), f"{record['local_path']} is missing"
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    assert digest == record["sha256"], f"{record['local_path']} bytes changed"
    assert record["bytes"] == path.stat().st_size


@pytest.mark.parametrize("entry", list(range(12)))
def test_git_blob_is_identical_to_pinned_source(dashboard_root: Path, repo: Path, entry: int):
    document = _sources(dashboard_root)
    record = document["files"][entry]
    local = dashboard_root / "term1_dashboard" / "data" / "ibee" / record["local_path"]
    pinned = f"{IBEE_REVISION}:{record['source_path']}"
    assert _git("rev-parse", pinned, cwd=repo) == _blob_hash(local, cwd=repo), (
        f"{record['local_path']} is not byte-identical to {pinned}"
    )


def test_sources_record_the_revision_and_tree(dashboard_root: Path):
    document = _sources(dashboard_root)
    assert document["pin"]["revision"] == IBEE_REVISION
    assert document["pin"]["tree"] == IBEE_TREE
    assert document["pin"]["superseded_pin"]["revision"] == SUPERSEDED_REVISION
    assert document["pin"]["superseded_pin"]["tree"] == "9055e9f824ce7badfc9e58ea88a15cc15f40edeb"
    assert document["pin"]["presentation_contract"] == "cardioassist.term1.explanation_presentation/v1"


def test_no_ibee_python_is_vendored(dashboard_root: Path):
    """A thin renderer only: the engine itself must not be copied in."""
    package = dashboard_root / "term1_dashboard"
    vendored = [
        path.name
        for path in package.rglob("*.py")
        if path.name in {"engine.py", "knowledge_base.py", "messages.py", "constants.py", "errors.py"}
    ]
    assert vendored == [], f"IBEE implementation copied into the dashboard: {vendored}"


def test_pin_verification_helpers_agree(fixtures_module):
    summary = fixtures_module.audit_summary()
    assert summary["ok"] is True
    assert summary["checked"] == 20
    assert summary["files"] == 12
    assert summary["design_only"] == 4
    assert summary["derived"] == 8
    assert {check.local_path for check in summary["checks"]} >= {
        "presentation.schema.json",
        "knowledge_base.json",
        "message_catalog.json",
        "presentation_input.json",
        "patient_en.json",
        "patient_ar_eg.json",
        "doctor_en.json",
        "doctor_ar_eg.json",
        "patient_b_proposed.schema.json",
        "proposed_patient_b/README.md",
        "proposed_patient_b/patient_b_proposed_en.json",
        "proposed_patient_b/patient_b_proposed_ar_eg.json",
    }


def test_r1_evidence_classification_is_pinned_everywhere(dashboard_root: Path, ibee_fixtures):
    """R1 added ``status.evidence_classification``; every pinned projection declares it."""
    for language in ibee_fixtures.LANGUAGES:
        payload = ibee_fixtures.patient_payload(language)
        assert payload["status"]["evidence_classification"] == {
            "class": "FABRICATED_FIXTURE",
            "trusted_upstream": False,
            "basis": "repository_pinned_fabricated_presentation_fixture",
        }
        for scenario in ibee_fixtures.DOCTOR_SCENARIOS:
            doctor = ibee_fixtures.doctor_payload(scenario, language)
            assert doctor["status"]["evidence_classification"]["class"] == "FABRICATED_FIXTURE"
        for case_id, case in ibee_fixtures.patient_lifecycle(language).items():
            assert case["status"]["evidence_classification"]["class"] == "FABRICATED_FIXTURE", case_id


def test_r1_redacts_the_patient_binding(ibee_fixtures):
    for language in ibee_fixtures.LANGUAGES:
        assert ibee_fixtures.patient_payload(language)["binding"] == {}
        for case_id, case in ibee_fixtures.patient_lifecycle(language).items():
            assert case["binding"] == {}, case_id


def test_r1_renamed_categories_are_pinned(ibee_fixtures):
    features = {feature["id"]: feature for feature in ibee_fixtures.knowledge_base()["features"]}
    assert features["trestbps"]["label"]["en"] == "Resting blood pressure on admission"
    for feature_id, feature in features.items():
        meaning = ibee_fixtures.feature_meaning_status(feature)
        assert meaning["status"], feature_id
        assert meaning["source"], feature_id
    assert features["trestbps"]["measurement"]["meaning_status"] == (
        "ESTABLISHED_SOURCE_FIELD_UNIT; CLINICAL_CONTEXT_UNRESOLVED"
    )
    assert features["cp"]["measurement"]["category_meaning_status"] == (
        "ESTABLISHED_FROM_CLEVELAND_SOURCE_LINEAGE"
    )
    cp_labels = [entry["label"]["en"] for entry in features["cp"]["measurement"]["codebook"]]
    assert cp_labels == [
        "Typical angina (source code 1)",
        "Atypical angina (source code 2)",
        "Non-anginal pain (source code 3)",
        "Asymptomatic (source code 4)",
    ]


def test_the_derived_payloads_record_the_current_pin(ibee_fixtures):
    manifest = ibee_fixtures.derived_manifest()
    assert manifest["source_revision"] == IBEE_REVISION
    assert "build_fabricated_doctor_presentation" in manifest["engine_call"]
    document = _sources(Path(__file__).resolve().parents[2] / "delivery" / "term1-dashboard")
    assert document["derived"]["source_revision"] == IBEE_REVISION
