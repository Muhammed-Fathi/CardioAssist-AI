"""D3-R1 — ACTUAL owner observation compatibility (read-only verification).

EVIDENCE CLASS — KEEP SEPARATE FROM FIXTURE-ONLY MAPPING TESTS
--------------------------------------------------------------
The fixture-only mapping mechanism tests live in
``tests/experiments/test_term1_d3_scientific_adapter.py`` and use FABRICATED
synthetic material exclusively. This module is the *other* evidence class
required by the D3-R1 directive (F01/F04):

* It loads the GENUINE owner D2 observation (sanitized; attached by Central
  Engineering, committed once under ``tests/experiments/fixtures/`` for
  reproducibility) and verifies PRODUCER-SHAPE COMPATIBILITY of the D3
  adapter candidate through ``verify_observation_compatibility`` — the same
  envelope/record schema enforcement the mapping path applies.
* The exact observation is used ONLY for read-only compatibility
  verification. It is NEVER fed to ``adapt_offline_observation`` and NEVER
  reused as an application response: no test in this module maps it, and the
  compatibility report structurally cannot contain a scientific response.
* Every expectation below is file-driven (the projection must equal the
  file's own fields) — this module hardcodes no genuine observation value.
* The calibration link stays PENDING: it is the only owner-only material, and
  no fabricated calibration values, invented holdout counts or arbitrary
  fixture digests are substituted anywhere in these results.

Governance: FULL_OPERATIONAL_A2=NOT_ACCEPTED; LIVE_ACTIVATION=
NOT_AUTHORIZED; MERGE=HOLD; the compatibility report is not operational
evidence.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from term1_ai_worker import d3_execution_binding as binding_mod
from term1_ai_worker import d3_scientific_adapter as adapter
from ai import diagnostic_scope as scope_mod
from backend.app.term1_c2 import proposed_response as contract

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = (ROOT / "tests" / "experiments" / "fixtures"
           / "owner_d2_sanitized_observation.json")


def _actual_observation() -> dict:
    assert FIXTURE.exists(), (
        "genuine owner observation fixture missing — this module verifies "
        "producer-shape compatibility against the exact attached observation")
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def _fabricated_admission() -> dict:
    """Structurally valid admission record (FABRICATED decision reference —
    verifying a human decision is the owner's/Central's control, never this
    module's). Used only to prove the mapping path refuses the historical
    observation at the binding layer."""
    return {
        "candidate_id": adapter.EDUCATIONAL_ADMISSION_CANDIDATE,
        "decision_id": adapter.OWNER_ACTIVATION_DECISION,
        "decision_reference": "FABRICATED-OWNER-DECISION-REFERENCE",
        "ratified": True,
        "scope_id": scope_mod.DIAGNOSTIC_SCOPE_ID,
        "activation_commit_sha": adapter.APPROVED_EXECUTION_COMMIT_SHA,
        "permitted_use": adapter.PERMITTED_USE,
        "bundle_pins": {
            "bundle_dir_name": contract.IDENTITY["bundle_dir_name"],
            "manifest_sha256": contract.IDENTITY["manifest_sha256"],
            "source_sha256": contract.IDENTITY["source_sha256"],
        },
        "non_claims": list(adapter.REQUIRED_NON_CLAIMS),
        "evidence_class": adapter.EVIDENCE_CLASS,
    }


# --------------------------------------------------------------------------- #
# F01 — producer-shape compatibility of the ACTUAL observation.
# --------------------------------------------------------------------------- #

def test_actual_observation_producer_shape_compatible():
    observation = _actual_observation()
    report = adapter.verify_observation_compatibility(observation=observation)

    assert report["verification_only"] is True
    assert report["scientific_response_emitted"] is False
    assert report["operational_effect"] == "NONE"
    assert report["candidate"] == adapter.D3_ADAPTER_CANDIDATE

    # The genuine envelope carries ONE complete-input record and no abstention
    # records; the classification matches the file itself.
    assert report["record_classification"]["complete_input_indices"] == [
        r["record_index"] for r in observation["records"]]
    assert report["record_classification"]["abstention_records"] == []

    entry = report["per_complete_record"][0]
    uncertainty = observation["records"][0]["uncertainty"]
    dispersion = uncertainty["fold_calibrated_score_dispersion"]
    # F01: the ACTUAL six-field schema validates; the contract projection is
    # exactly the four contract fields with the file's own values, and
    # iqr/range are preserved observation-side (contract never changed).
    assert set(dispersion) == {"min", "max", "mean", "std", "iqr", "range"}
    assert entry["fold_dispersion_projected_to_contract"] == {
        key: dispersion[key] for key in ("min", "max", "mean", "std")}
    assert entry["fold_dispersion_observation_only"] == {
        key: dispersion[key] for key in ("iqr", "range")}
    # Verified fold-ensemble metadata cross-checks against the file.
    assert entry["fold_ensemble_count"] == uncertainty["fold_ensemble_count"]

    # F03: derived genuine binding material (no execution, no fabrication).
    derived = entry["lime_wire_evidence_derived"]
    assert set(derived) == {"model_prediction_at_instance", "holdout_rows",
                            "top_k", "num_perturbations"}
    assert derived["model_prediction_at_instance"] == \
        observation["records"][0]["scores"]["calibrated_log_odds"]
    assert derived["top_k"] == \
        observation["records"][0]["lime"]["quality"]["stability_summary"]["top_k"]
    assert entry["shap_attestation_derived"] == [True, False]

    # The only owner-only material stays PENDING, digest-pinned to the
    # observation's own authenticated hash — never substituted.
    calibration = report["binding_material_status"]["calibration_metadata"]
    assert calibration["status"] == "PENDING_OWNER_EXTRACTION"
    assert calibration["authenticated_pin"] == \
        observation["bundle"]["verified_artifact_hashes"]["calibration.json"]
    assert report["binding_material_status"]["execution_receipt"].startswith(
        "UNAVAILABLE_FOR_HISTORICAL_OBSERVATIONS")
    assert list(report["historical_binding_limitations"]) == \
        list(binding_mod.HISTORICAL_BINDING_LIMITATIONS)

    # Governance boundaries ride along unchanged; no scientific response.
    assert report["governance"] == dict(adapter.GOVERNANCE_CONSTANTS)
    assert "NOT OPERATIONAL EVIDENCE" in report["evidence_note"]
    assert "scientific_response" not in report


def test_lime_config_digest_authenticates_frozen_defaults():
    """The genuine run's config_sha256 equals the frozen default LimeConfig
    digest recomputed from repository code — the configuration behind
    num_perturbations/top_k/holdout is authenticated, not assumed."""
    from ai.lime_explainability import LimeConfig
    observation = _actual_observation()
    lime = observation["records"][0]["lime"]
    assert lime["config_sha256"] == LimeConfig().config_sha256


def test_holdout_evidence_derivation_matches_frozen_arithmetic():
    """holdout_rows follows the frozen code's own arithmetic (registered
    fraction + clamps + conditions) and the run's own model_rows_scored;
    derived evidence is consistent with the emitted holdout_weighted_r2."""
    from ai.lime_explainability import LimeConfig
    observation = _actual_observation()
    record = observation["records"][0]
    ordered = list(observation["bundle"]["ordered_feature_names"])
    derived = binding_mod.derive_lime_wire_evidence(
        record, ordered_feature_names=ordered)

    cfg = LimeConfig().to_json_dict()
    n_rows = int(cfg["num_perturbations"])
    expected_holdout = max(
        min(int(cfg["min_holdout_rows"]), n_rows - 1),
        int(round(float(cfg["holdout_fraction"]) * n_rows)))
    assert derived["num_perturbations"] == n_rows
    assert derived["holdout_rows"] == expected_holdout
    fidelity = record["lime"]["fidelity"]
    assert int(fidelity["model_rows_scored"]) == \
        n_rows + (1 if cfg["include_instance_row"] else 0)
    if derived["holdout_rows"] > 0:
        assert fidelity["holdout_weighted_r2"] is not None


def test_shap_attestation_derivation_requires_producer_authentication():
    """The code-gated attestation derivation refuses when the envelope's
    producer authentication flags are absent (fail-closed, never defaulted)."""
    observation = _actual_observation()
    record = observation["records"][0]
    assert binding_mod.shap_attestation_basis(
        record, observation) == (True, False)
    broken = json.loads(json.dumps(observation))
    broken["bundle"]["producer_authenticated"] = False
    with pytest.raises(binding_mod.ExecutionBindingRefusal) as excinfo:
        binding_mod.shap_attestation_basis(record, broken)
    assert excinfo.value.code == "shap_attestation_not_derivable"


def test_calibration_link_refuses_unauthenticated_extraction():
    """No fabricated substitution: extraction material that does not bind to
    the observation's authenticated calibration.json digest refuses."""
    observation = _actual_observation()
    record = observation["records"][0]
    fabricated = {
        "schema_version": "cardioassist.ai.calibration/v1",
        "method": "oof_monotone_platt_logistic",
        "model_family": "l2_logistic_regression",
        "status": "FITTED_OOF_MONOTONE_LOGISTIC",
        "fitted_strictly_out_of_fold": True,
        "input_link": "exact_raw_log_odds",
        "fit_scope": "FULL_DEVELOPMENT_OOF_FINAL",
        "intercept": 0.0, "slope": 1.0, "development_prevalence": 0.5,
        "calibration_json_sha256": "f" * 64,  # NOT the authenticated digest
    }
    with pytest.raises(binding_mod.ExecutionBindingRefusal) as excinfo:
        binding_mod.verify_extracted_calibration(fabricated, observation, record)
    assert excinfo.value.code == "calibration_digest_mismatch"


# --------------------------------------------------------------------------- #
# F02/F04 — historical D2 evidence can never become an application result.
# --------------------------------------------------------------------------- #

def test_historical_observation_is_refused_at_the_binding_layer():
    """The genuine D2 envelope predates the execution-receipt mechanism: a
    binding without an execution-emitted receipt refuses BEFORE any scientific
    content is touched. The adapter is never run to completion against the
    genuine observation anywhere in this module."""
    observation = _actual_observation()
    binding = {
        "record_index": 0,
        "request": {"placeholder": True},   # never reached; refusal is earlier
        "identity_pins": {}, "trusted_sibling_sha256s": {},
        "trusted_calibration": {}, "lime_evidence": {},
        "attestations": {}, "fold_ensemble_count": 5,
        # execution_receipt DELIBERATELY ABSENT: no genuine receipt exists
        # for the historical run and no re-execution is authorized.
    }
    with pytest.raises(adapter.ScientificAdapterRefusal) as excinfo:
        adapter.adapt_offline_observation(
            observation=observation, admission=_fabricated_admission(),
            execution_binding=binding)
    assert excinfo.value.code == "execution_binding_missing_field"


def test_genuine_observation_values_are_not_embedded_in_candidate_sources():
    """Governance scan: the adapter and binding modules derive every genuine
    value at runtime; no genuine digest, score or dispersion value from the
    actual observation is embedded in either candidate source."""
    forbidden_tokens = [
        # authenticated artifact digests from the genuine envelope
        "77150bbab8af4f453c359cb806baa3349f781e887641783be7227a49e953fd12",
        "4edab8a9c1cb143d4923ed4a315f377e2774cc357b73b243782ad2ce4bcedfd8",
        "c0969fa55b2ef8fd3a02619f66279f0ff61c294cefa49227a85a6f3065336c0f",
        "0f064d028bf637a17bfd706ac78c6f97eb77362d2acd9e7a521ab12eca7a70b0",
        "8eeb5563502b675424f107a704bf085ee4a32301a7c15ef0b030f82a843eca69",
        "ce2a6a76d59d02e8592badd12576ce478f54205c7ea2e968829537b20a5ddb72",
        "51d4a8dbf386eea9517ddaeefc5f2840743fdf703748568e3074753fd012a532",
        # genuine scientific values from the directive/oracle + dispersion
        "0.2272918369710833", "0.2378920668167186", "1.1642711202146692",
        "0.9996994855193992", "0.9993416793030762",
        "0.19887632241877476", "0.29271319550345565",
        "0.2359218107456868", "0.09383687308468089", "0.04724566004109321",
    ]
    for source_path in (ROOT / "term1_ai_worker" / "d3_scientific_adapter.py",
                        ROOT / "term1_ai_worker" / "d3_execution_binding.py"):
        source = source_path.read_text(encoding="utf-8")
        for token in forbidden_tokens:
            assert token not in source, (source_path.name, token)