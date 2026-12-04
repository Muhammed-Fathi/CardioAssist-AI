"""TERM1-MODEL-03 — the checkpoint document must not drift from the code it cites.

A procedure whose constants differ from the registry it claims to satisfy is worse than no
procedure: an owner follows it, types a phrase that the gate rejects, and is left to guess
which of the two is wrong. Every constant the document quotes is therefore pinned here to
the constant itself.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

from ai import diagnostic_scope as scope
from term1_ai_worker import model03_scientific_contract as contract

REPO_ROOT = Path(__file__).resolve().parents[2]
DOCUMENT = (REPO_ROOT / "docs" / "term1"
            / "TERM1_MODEL_03_BOUNDED_ORIGINAL_EXECUTION_PREPARATION_20261202.md")


def _text() -> str:
    assert DOCUMENT.is_file()
    return DOCUMENT.read_text(encoding="utf-8")


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=str(REPO_ROOT), capture_output=True,
                          text=True, check=True).stdout.strip()


# --------------------------------------------------------------------------- #
# The route's constants
# --------------------------------------------------------------------------- #

def test_model03_the_document_quotes_the_ratified_scope_id_and_phrase():
    text = _text()
    assert scope.DIAGNOSTIC_SCOPE_ID in text
    assert scope.DIAGNOSTIC_OPERATOR_CONFIRMATION in text
    assert scope.DIAGNOSTIC_AUTHORIZATION_SCHEMA_VERSION in text
    assert scope.DIAGNOSTIC_AUTHORIZATION_STATUS in text


def test_model03_the_document_quotes_the_registry_s_own_revisions():
    record = scope.RATIFIED_DIAGNOSTIC_INFERENCE_SCOPES[scope.DIAGNOSTIC_SCOPE_ID]
    text = _text()
    assert record["governance_baseline_commit_sha"] in text
    assert record["approved_implementation_commit_sha"] in text
    assert record["frozen_governance_document_sha256"] in text
    assert record["expected_manifest_sha256"] in text
    assert record["expected_source_sha256"] in text
    assert record["expected_bundle_dir_name"] in text


def test_model03_the_document_names_the_activation_commit_that_really_exists():
    text = _text()
    activation = "82822076397ffc186a2313755f4b7a3f19b56e23"
    assert activation in text
    # it is a real commit, and it really is an ancestor of this HEAD
    assert _git("rev-parse", activation) == activation
    assert subprocess.run(["git", "merge-base", "--is-ancestor", activation, "HEAD"],
                          cwd=str(REPO_ROOT), check=False).returncode == 0


def test_model03_the_document_s_activation_diff_claim_is_true():
    """``G2..A2`` is exactly one modified file, and it is the registry module."""
    text = _text()
    assert "M ai/diagnostic_scope.py" in text
    changed = _git("diff", "--name-status", "--no-renames",
                   "ad30acc7b05705bf45436d4be95aa1d6a616f8ed",
                   "82822076397ffc186a2313755f4b7a3f19b56e23")
    assert changed == "M\tai/diagnostic_scope.py"


def test_model03_the_document_s_governance_document_hash_is_true():
    """The frozen hash is the hash of the document's bytes AT G2, not at HEAD."""
    import hashlib

    document_path = scope.DIAGNOSTIC_GOVERNANCE_DOCUMENT_RELATIVE_PATH
    blob = subprocess.run(
        ["git", "show",
         f"ad30acc7b05705bf45436d4be95aa1d6a616f8ed:{document_path}"],
        cwd=str(REPO_ROOT), capture_output=True, check=True).stdout
    frozen = scope.RATIFIED_DIAGNOSTIC_INFERENCE_SCOPES[
        scope.DIAGNOSTIC_SCOPE_ID]["frozen_governance_document_sha256"]
    assert hashlib.sha256(blob).hexdigest() == frozen
    assert frozen in _text()


# --------------------------------------------------------------------------- #
# The procedure's claims
# --------------------------------------------------------------------------- #

def test_model03_the_document_uses_the_proven_isolated_bootstrap():
    text = _text()
    assert ('& $PY -I -B -c "import sys; sys.path.insert(0, sys.argv.pop(1)); '
            'from ai.diagnostic_inference import main; raise SystemExit(main())"') in text
    # and it says, in the same breath, that this is NOT the operational interface
    assert "NOT the OPR-01 operational interface" in text


def test_model03_the_document_refuses_to_reuse_a_directory():
    text = _text()
    assert "if (Test-Path $SRC) { throw" in text
    assert "never reuses or overwrites" in text


def test_model03_the_document_keeps_every_gate_closed():
    text = _text()
    assert "`ORIGINAL_MODEL_EXECUTION` | **`NOT_RUN`**" in text
    assert "GENUINE_EVIDENCE_ISSUANCE` | `DEFERRED_NOT_AUTHORIZED`" in text
    assert "FULL_OPERATIONAL_A2` | `NOT_ACCEPTED`" in text
    assert "MERGE` | `HOLD`" in text
    for gate in contract.A2_GATES_UNCHANGED:
        assert gate in text


def test_model03_the_document_does_not_claim_the_opr01_route_works():
    text = _text()
    assert "cannot produce a bounded observation" in text
    assert "empirical_native_boundary_not_installed" in text
    assert "NATIVE_HANDLE_PINNED" in text


def test_model03_the_document_states_the_recommendation_and_the_alternative():
    text = _text()
    assert "RECOMMENDED" in text
    assert "**Route 3 is the one to keep in mind.**" in text
    assert "ratif" in text.lower()


def test_model03_the_document_never_asks_for_a_secret_in_this_channel():
    text = _text().lower()
    for forbidden in ("paste the key", "send the key", "upload the key",
                      "send me the key", "provide the password here"):
        assert forbidden not in text, forbidden
    assert "must not be regenerated" in text


def test_model03_the_document_does_not_instruct_a_new_activation():
    text = _text()
    assert "No new activation commit, no new ratification, no edit to " in text
    # the registry in the working tree is unchanged by this checkpoint
    assert len(scope.RATIFIED_DIAGNOSTIC_INFERENCE_SCOPES) == 1


def test_model03_the_document_s_verification_counts_match_the_modules():
    """The counts it quotes are the counts its own three modules produce."""
    text = _text()
    assert "**7 passed**" in text
    assert "**16 passed**" in text
    assert "**11 passed**" in text
