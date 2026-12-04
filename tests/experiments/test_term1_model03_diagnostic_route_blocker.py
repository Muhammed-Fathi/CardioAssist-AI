"""TERM1-MODEL-03: what the ratified diagnostic route ACTUALLY refuses on, today.

Not an execution. This module asks the shipped guards the question the checkpoint asks --
"can the existing protected route produce one bounded original-model observation?" -- and
records the exact refusal, because a recommendation that names a blocker must be able to
name it from the code rather than from a reading of the code.

Nothing here reads the artifact, opens a bundle, deserializes a model, or writes anywhere.
"""
from __future__ import annotations

import pytest

from ai import diagnostic_scope as scope


def _document(**overrides):
    """A maximally well-formed local operator authorization, from the shipped constants."""
    target = scope.DIAGNOSTIC_TARGET_BUNDLE
    document = {
        "schema_version": scope.DIAGNOSTIC_AUTHORIZATION_SCHEMA_VERSION,
        "authorization_status": scope.DIAGNOSTIC_AUTHORIZATION_STATUS,
        "scope_id": scope.DIAGNOSTIC_SCOPE_ID,
        "governance_pr_number": 63,
        "governance_baseline_commit_sha": "ad30acc7b05705bf45436d4be95aa1d6a616f8ed",
        "approved_implementation_commit_sha":
            "87bccd6d3ef2331f1e2b2ba8905f34366734538d",
        "activation_merge_commit_sha":
            "82822076397ffc186a2313755f4b7a3f19b56e23",
        "activation_registry_relative_path": "ai/diagnostic_scope.py",
        "governance_document_relative_path":
            scope.DIAGNOSTIC_GOVERNANCE_DOCUMENT_RELATIVE_PATH,
        "frozen_governance_document_sha256":
            "e85e7306448a5bd29330510665a163e7f7fed764720f64a92e542425f3f7467b",
        "ratified_by": "Muhammed-Fathi",
        "ratification_comment_exact":
            "RATIFY-BOUNDED-OFFLINE-DIAGNOSTIC-INFERENCE-SCOPE",
        "approved_operations": ("offline_synthetic_input_diagnostic_inference",),
        "supervisor_signoff_claimed": False,
        "human_attestation": " ".join(scope.DIAGNOSTIC_ATTESTATION_TOKENS),
        "bundle_identity": {
            "bundle_dir_name": target["expected_bundle_dir_name"],
            "expected_manifest_sha256":
                "089f931be27be67606b9d2622beea54208976f1743a70909029619f50a6e5d4a",
            "expected_source_sha256": target["expected_source_sha256"],
            "expected_dataset_id": target["expected_dataset_id"],
            "expected_panel_id": target["expected_panel_id"],
            "expected_model_family": target["expected_model_family"],
            "expected_execution_profile": target["expected_execution_profile"],
            "expected_selected_c": target["expected_selected_c"],
        },
        "input_declaration": {
            "origin": "EXPLICITLY_FABRICATED",
            "contains_patient_data": False,
            "panel_id": target["expected_panel_id"],
            "records_are_synthetic": True,
        },
        "execution_boundary": {
            "offline_only": True, "api_serving": False, "telemetry": False,
            "uploads": False, "writes_bundle": False,
            "retraining_or_tuning": False, "patient_data_inputs": False,
        },
        "local_signer": "owner",
        "local_signed_at_iso8601": "2026-12-02T00:00:00+00:00",
        "local_signature_attestation":
            " ".join(scope.DIAGNOSTIC_ATTESTATION_TOKENS),
        "operator_confirmation": scope.DIAGNOSTIC_OPERATOR_CONFIRMATION,
    }
    document.update(overrides)
    return document


def _refusal(document, **kwargs):
    with pytest.raises(scope.DiagnosticScopeError) as excinfo:
        scope.validate_diagnostic_scope(document, **kwargs)
    return excinfo.value


def test_model03_the_registry_is_no_longer_empty_so_the_old_refusal_is_gone():
    """R6-era documentation says the registry is EMPTY. It is not.

    ``8282207`` ("A3 registry-only activation") put exactly one record in it, and that
    commit is an ancestor of HEAD. Any statement that every invocation fails with
    ``diagnostic_scope_not_ratified`` is a statement about a tree that no longer exists.
    """
    assert len(scope.RATIFIED_DIAGNOSTIC_INFERENCE_SCOPES) == 1
    assert scope.DIAGNOSTIC_SCOPE_ID in scope.RATIFIED_DIAGNOSTIC_INFERENCE_SCOPES


def test_model03_the_local_authorization_shape_is_accepted():
    """The document itself can be complete: this is the half an operator controls."""
    scope.validate_local_authorization(
        _document(), operator_confirmation=scope.DIAGNOSTIC_OPERATOR_CONFIRMATION)


def test_model03_the_first_blocking_gate_is_the_G2_to_A2_registry_only_binding():
    """The precise blocker, named by the guard that raises it.

    ``validate_diagnostic_scope`` re-proves the activation from Git: HEAD must EQUAL the
    locally declared A2, and ``G2..A2`` must be exactly the one-line registry activation.
    Nothing else in this route can be satisfied while that is untrue -- and on this branch
    it is untrue by construction, because this branch's HEAD is 570 commits past ``8282207``
    and thousands of files away from ``G2``.
    """
    refusal = _refusal(_document())
    assert refusal.code == "diagnostic_activation_revision_mismatch"
    assert refusal.field == "activation_merge_commit_sha"


def test_model03_declaring_HEAD_as_A2_does_not_help_because_the_diff_is_not_registry_only():
    """The second half of the same gate: pointing A2 at HEAD fails the DIFF instead.

    Both halves are re-proved from real Git state, so neither can be satisfied by editing
    the authorization document. This is the property that makes the route honest, and the
    property that makes it unusable as a way to run anything from a working branch.
    """
    import subprocess

    head = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True,
                          text=True, check=True).stdout.strip()
    refusal = _refusal(_document(activation_merge_commit_sha=head))
    assert refusal.code in ("diagnostic_activation_diff_not_registry_only",
                            "diagnostic_registry_baseline_not_empty")
    assert refusal.field in ("ai/diagnostic_scope.py", "governance_baseline_commit_sha")


def test_model03_the_activation_commit_itself_cannot_be_HEAD_now():
    """``8282207`` is a real ancestor; it is simply not the checkout the operator runs."""
    import subprocess

    head = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True,
                          text=True, check=True).stdout.strip()
    assert head != "82822076397ffc186a2313755f4b7a3f19b56e23"
    ancestor = subprocess.run(
        ["git", "merge-base", "--is-ancestor",
         "82822076397ffc186a2313755f4b7a3f19b56e23", "HEAD"], check=False)
    assert ancestor.returncode == 0


def test_model03_the_operator_confirmation_is_a_phrase_not_a_secret():
    """What the owner must type, verbatim. Recorded so the procedure can quote it."""
    assert scope.DIAGNOSTIC_OPERATOR_CONFIRMATION == (
        "I_CONFIRM_BOUNDED_OFFLINE_CLEVELAND_D047_DIAGNOSTIC_INFERENCE")
    assert scope.DIAGNOSTIC_MAX_RECORDS == 8


def test_model03_the_scope_covers_exactly_one_operation_and_no_serving():
    assert scope.DIAGNOSTIC_ALLOWED_OPERATIONS == (
        "offline_synthetic_input_diagnostic_inference",)
    for forbidden in ("clinical_inference", "serving_inference", "patient_data_input"):
        assert forbidden not in scope.DIAGNOSTIC_ALLOWED_OPERATIONS
