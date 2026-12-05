"""The pinned IBEE copy must be byte-identical to the recorded source revision.

Two independent checks per file:

1. the SHA-256 recorded in ``data/ibee/SOURCES.json`` matches the bytes on disk;
2. the git blob hash of the file on disk matches the blob hash of
   ``694f42b1:term1_explanations/<path>`` in *this* repository, which is the
   authoritative statement that the copy was never edited.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import pytest

IBEE_REVISION = "694f42b1ab7ea02b44ecae9a29e90fba7b641c85"
IBEE_TREE = "9055e9f824ce7badfc9e58ea88a15cc15f40edeb"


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


@pytest.mark.parametrize("entry", [0, 1, 2, 3, 4, 5, 6, 7])
def test_sha256_matches_record(dashboard_root: Path, entry: int):
    document = _sources(dashboard_root)
    record = document["files"][entry]
    path = dashboard_root / "term1_dashboard" / "data" / "ibee" / record["local_path"]
    assert path.exists(), f"{record['local_path']} is missing"
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    assert digest == record["sha256"], f"{record['local_path']} bytes changed"
    assert record["bytes"] == path.stat().st_size


@pytest.mark.parametrize("entry", [0, 1, 2, 3, 4, 5, 6, 7])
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
    assert document["pin"]["branch"] == "arena/7f525839-cardioassist-ai"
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
    assert summary["checked"] == 16
    assert summary["files"] == 8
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
    }
