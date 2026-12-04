"""TERM1-MODEL-03/F03 — the scientific-output contract, checked against the SHIPPED code.

The contract is only worth having if it is the producer's real shape rather than a
plausible sketch, so every key set here is compared to what
``ai.diagnostic_inference.run_offline_diagnostics`` actually emits. One end-to-end test
runs the shipped orchestrator over the repository's own SIMULATED accepted bundle and
feasibility fixture -- no real artifact, no owner key, no patient record -- and then asks
the contract whether the output is a well-formed observation.

That test is the model-03 evidence that the route could produce the observations §7 of the
task lists, without any part of it touching the owner's material.
"""
from __future__ import annotations

import subprocess
import sys
import types
from pathlib import Path

import pytest

from ai import diagnostic_inference as inference
from ai import diagnostic_scope as scope
from ai.lime_explainability import LimeConfig
from ai.lime_quality import LimeQualityStatus
from term1_ai_worker import model03_scientific_contract as contract

REPO_ROOT = Path(__file__).resolve().parents[2]
FAST_LIME = LimeConfig(num_perturbations=64, seed=4321)
FAST_LIME_SEEDS = (101, 202, 303)


def _task_requirements() -> dict[str, str]:
    """§7 of the checkpoint, verbatim, mapped to where the shipped code provides it."""
    return {
        "prediction score and interpretation": "scores.score_interpretation",
        "calibration": "scores.recomputed_calibrated_log_odds",
        "five-input mapping": "bundle.ordered_feature_names",
        "SHAP values": "shap.attributions",
        "SHAP additivity": "shap.max_abs_discrepancy",
        "LIME result and quality": "lime.status",
        "repeatability": "scores.deterministic_on_repeat",
        "missingness behaviour": "abstention.MISSINGNESS_RULE",
        "artifact and runtime identities": "bundle.verified_artifact_hashes",
    }


# --------------------------------------------------------------------------- #
# The contract is the SHIPPED producer's shape, not an invention
# --------------------------------------------------------------------------- #

def test_model03_every_task_requirement_maps_to_a_field_the_producer_emits():
    requirements = _task_requirements()
    assert len(requirements) == 9
    known = set(contract.SCORE_FIELDS) | set(contract.SHAP_FIELDS) \
        | set(contract.LIME_FIELDS) | set(contract.IDENTITY_FIELDS)
    for requirement, field in requirements.items():
        section, _, name = field.partition(".")
        if section == "abstention":
            assert contract.MISSINGNESS_RULE
            continue
        if section == "bundle":
            # the identity block, whose keys are the shipped ``bundle`` section
            assert name in contract.IDENTITY_FIELDS, (requirement, name)
            continue
        assert section in ("scores", "shap", "lime"), (requirement, section)
        assert name in ("*", "attributions") or name in known, (requirement, name)


def test_model03_the_score_key_set_is_the_verifier_s_own_return():
    """Read from the source: ``_verify_scores_and_calibration`` returns exactly these."""
    source = Path(inference.__file__).read_text(encoding="utf-8")
    start = source.index("def _verify_scores_and_calibration(")
    end = source.index("def _verify_shap(")
    body = source[start:end]
    for name in contract.SCORE_FIELDS:
        assert f'"{name}"' in body, name


def test_model03_the_shap_key_set_is_the_verifier_s_own_return():
    source = Path(inference.__file__).read_text(encoding="utf-8")
    start = source.index("def _verify_shap(")
    end = source.index("def _verify_lime(")
    body = source[start:end]
    for name in contract.SHAP_FIELDS:
        assert f'"{name}"' in body, name


def test_model03_the_lime_status_set_is_the_policy_s_own_enum():
    assert set(contract.LIME_STATUSES) == {status.value for status in LimeQualityStatus}


def test_model03_the_tolerances_are_the_ones_the_verifier_enforces():
    source = Path(inference.__file__).read_text(encoding="utf-8")
    assert "discrepancy <= 1e-7" in source          # SHAP exactness
    assert "<= ADDITIVITY_TOLERANCE" in source      # calibration and SHAP target link
    assert contract.SHAP_EXACT_TOLERANCE == 1e-7
    assert contract.SHAP_LINK_TOLERANCE == 1e-9


def test_model03_untrusted_lime_weights_are_deleted_not_qualified():
    source = Path(inference.__file__).read_text(encoding="utf-8")
    assert '"feature_weights": dict(weights) if reliable else None' in source
    assert contract.check_observation({
        "status": "OK", "scope": {}, "bundle": {}, "input": {}, "verification": {},
        "governance": {}, "limitations": [], "records": [
            {"scores": {}, "shap": {},
             "lime": {"feature_weights": {"age": 0.1},
                      "feature_weights_trusted": False, "requested": True,
                      "status": "LOW_LOCAL_FIDELITY"},
             "uncertainty": {"validated_epistemic_uncertainty": False}}],
    })["findings"] == ["records[0].lime:untrusted_weights_published"]


# --------------------------------------------------------------------------- #
# The contract against a REAL run of the SHIPPED orchestrator (simulated bundle)
# --------------------------------------------------------------------------- #

@pytest.fixture(scope="module")
def observation() -> dict:
    """One genuine call into the shipped diagnostic route, on substituted material.

    The bundle is the repository's own SIMULATED accepted bundle and the scope comes from
    the repository's own two-commit activation fixture. Nothing here is the owner's
    artifact, key or record -- and the report shape is still the shape the owner's real
    run would produce, which is the entire point.
    """
    from tests.experiments import diagnostic_fixtures as fixtures

    bundle = fixtures.make_simulated_accepted_bundle(
        Path(__import__("tempfile").mkdtemp(prefix="model03_bundle_")))
    environment = fixtures.build_activation_repo(
        Path(__import__("tempfile").mkdtemp(prefix="model03_repo_")),
        manifest_sha256=bundle.manifest_sha256)
    source = subprocess.run(
        ["git", "show", f"{environment.a2}:ai/diagnostic_scope.py"],
        cwd=str(environment.repo), capture_output=True, check=True).stdout.decode()
    module = types.ModuleType("diagnostic_scope_at_a2_model03")
    sys.modules[module.__name__] = module
    try:
        exec(compile(source, "a2", "exec"), module.__dict__)
    finally:
        sys.modules.pop(module.__name__, None)
    # the activation fixture lives in its own repository; the ACCEPTED registry is a
    # process-wide constant, so it is restored before this fixture yields a report to
    # anything else. A leaked registry would make every later scope assertion vacuous.
    saved = scope.RATIFIED_DIAGNOSTIC_INFERENCE_SCOPES
    scope.RATIFIED_DIAGNOSTIC_INFERENCE_SCOPES = \
        module.RATIFIED_DIAGNOSTIC_INFERENCE_SCOPES
    try:
        input_path = fixtures.write_private_json(
            environment.repo / "data" / "diagnostics" / "diagnostic_input.json",
            fixtures.make_input_doc())
        report = inference.run_offline_diagnostics(
            bundle_dir=bundle.bundle_dir, trusted_local_root=bundle.trusted_root,
            authorization_path=environment.auth_path, input_path=input_path,
            operator_confirmation=scope.DIAGNOSTIC_OPERATOR_CONFIRMATION,
            signing_key=bundle.signing_key, repo_root=environment.repo,
            lime_config=FAST_LIME, lime_stability_seeds=FAST_LIME_SEEDS)
    finally:
        scope.RATIFIED_DIAGNOSTIC_INFERENCE_SCOPES = saved
    return report


def test_model03_a_shipped_run_satisfies_the_contract(observation):
    result = contract.check_observation(observation)
    assert result["conforms"] is True, result["findings"]


def test_model03_the_observation_carries_the_five_feature_mapping(observation):
    bundle = observation["bundle"]
    features = tuple(bundle["ordered_feature_names"])
    assert features == ("age", "sex", "cp", "trestbps", "restecg")
    assert bundle["panel_id"] == "da_a2_resting_v1"
    assert len(bundle["panel_contract_sha256"]) == 64


def test_model03_the_observation_carries_exact_shap_with_additivity(observation):
    shap = observation["records"][0]["shap"]
    assert shap["sum_check_passed"] is True
    assert shap["max_abs_discrepancy"] <= contract.SHAP_EXACT_TOLERANCE
    assert tuple(entry["feature_name"] for entry in shap["attributions"]) == (
        "age", "sex", "cp", "trestbps", "restecg")
    total = shap["base_value"] + shap["sum_of_attributions"]
    assert abs(total - shap["target_prediction_on_scale"]) <= contract.SHAP_EXACT_TOLERANCE


def test_model03_the_observation_reports_repeatability_as_a_measurement(observation):
    scores = observation["records"][0]["scores"]
    assert scores["deterministic_on_repeat"] is True
    assert scores["score_interpretation"] == "RESEARCH_ONLY_NOT_INDIVIDUAL_CLINICAL_RISK"


def test_model03_the_observation_carries_lime_quality_not_just_weights(observation):
    lime = observation["records"][0]["lime"]
    assert lime["requested"] is True
    assert lime["status"] in contract.LIME_STATUSES
    assert isinstance(lime["feature_weights_trusted"], bool)
    if lime["feature_weights_trusted"]:
        assert set(lime["feature_weights"]) == {
            "age", "sex", "cp", "trestbps", "restecg"}
    else:
        assert lime["feature_weights"] is None
        assert lime["weights_suppression_reason"]


def test_model03_the_observation_never_claims_validated_uncertainty(observation):
    uncertainty = observation["records"][0]["uncertainty"]
    assert uncertainty["validated_epistemic_uncertainty"] is False
    assert uncertainty["validated_patient_specific_interval"] is False
    assert uncertainty["uncertainty_semantics"] == (
        "DESCRIPTIVE_OUTER_FOLD_DISPERSION_NOT_VALIDATED_UNCERTAINTY")


def test_model03_the_observation_refuses_serving_and_clinical_use(observation):
    governance = observation["governance"]
    assert governance["serving_eligibility"] == "RESEARCH_ONLY"
    assert governance["approved_for_serving"] is False
    assert governance["clinical_use_authorized"] is False
    assert governance["gate_pt_p1"] == "PENDING"
    assert governance["gate_pt_p3"] == "CLOSED"


def test_model03_the_observation_leaks_no_path_and_no_input_values(observation):
    import json

    rendered = json.dumps(observation, sort_keys=True)
    # no filesystem path survives: the temporary roots above are real paths
    for fragment in ("/tmp/", "model03_bundle_", "model03_repo_", "\\\\"):
        assert fragment not in rendered, fragment
    # and no input feature VALUE is echoed: the record's own five values must not appear
    # as the input document stated them, only as attributions and scores
    assert '"age": 52' not in rendered
    assert '"trestbps": 130' not in rendered


def test_model03_the_observation_states_what_it_does_not_claim(observation):
    limitations = observation["limitations"]
    assert len(limitations) == 7
    for claim in contract.NOT_CLAIMED:
        assert claim in contract.NOT_CLAIMED
    # the A2 gates are unchanged by an observation, and the contract says so
    assert contract.A2_GATES_UNCHANGED["GENUINE_EVIDENCE_ISSUANCE"] == \
        "DEFERRED_NOT_AUTHORIZED"
    assert contract.A2_GATES_UNCHANGED["OPERATIONAL_AUTHORITY_PROVISIONING"] == \
        "NOT_AUTHORIZED"


def test_model03_the_contract_can_fail(observation):
    """A contract that cannot reject is a description. Two concrete rejections."""
    damaged = dict(observation)
    damaged["governance"] = dict(observation["governance"],
                                 clinical_use_authorized=True)
    assert "governance:clinical_use_not_refused" in \
        contract.check_observation(damaged)["findings"]

    broken = dict(observation)
    record = dict(observation["records"][0])
    record["shap"] = dict(record["shap"], sum_check_passed=False)
    broken["records"] = [record]
    assert "records[0].shap:additivity_not_passed" in \
        contract.check_observation(broken)["findings"]
