"""TERM1-MODEL-03/F03 — the scientific-output contract for ONE bounded observation.

This module defines what a sanitized research observation from the ORIGINAL Cleveland
D-047 bundle must contain, where each field comes from, and what may never appear in it.

It does not run anything and it reads nothing. Its job is to be the schema a reviewer and
an owner can check an output against, and the place where "the model produced this" and
"the code asserts this" are kept apart.

Every field below is taken from the SHIPPED verifier, not invented here:

* ``ai/diagnostic_inference.verify_diagnostic_result`` returns
  ``{scores, shap, lime, uncertainty, limitations, all_exact_checks_passed,
  lime_weights_trusted}``;
* ``_verify_scores_and_calibration`` supplies the score/calibration block;
* ``_verify_shap`` supplies the exact-SHAP block and its additivity;
* ``_verify_lime`` supplies the LIME block, its quality verdict and the rule that
  untrusted weights are DELETED rather than qualified;
* ``run_offline_diagnostics`` supplies the closed envelope (scope, bundle identity,
  input declaration, verification checks, governance claims).

The sanitization rules are the ones the shipped code already enforces: no input feature
values, no background rows, no local paths, no key material. Two of them are properties of
the producer, so this module states them as such instead of re-checking them.
"""
from __future__ import annotations

from typing import Any, Final, Mapping

#: The output sections one bounded observation consists of, in order. A report that is
#: missing one of these is not an observation; it is a fragment.
#:
#: The shipped ``run_offline_diagnostics`` emits its envelope as TOP-LEVEL keys
#: (``status``, ``scope``, ``bundle``, ``input``, ``verification``, ``records``,
#: ``governance``, ``limitations``), so the contract speaks in those names rather than
#: describing an envelope it would then have to map onto them. ``input`` is the shipped
#: section that carries the five-feature mapping; the mapping's own keys are
#: :data:`INPUT_MAPPING_FIELDS`.
OBSERVATION_SECTIONS: Final[tuple[str, ...]] = (
    "status", "scope", "bundle", "input", "verification", "records", "governance",
    "limitations",
)

#: Prediction score and interpretation. ``exploratory_above_threshold_flag`` is an
#: EXPLORATORY label at a fixed 0.5 threshold, never a diagnosis.
SCORE_FIELDS: Final[tuple[str, ...]] = (
    "raw_model_score", "raw_model_log_odds", "calibrated_research_score",
    "calibrated_log_odds", "recomputed_calibrated_log_odds", "exploratory_threshold",
    "exploratory_above_threshold_flag", "score_interpretation",
    "deterministic_on_repeat", "passed",
)

#: Calibration is not a separate fetch: the verifier RECOMPUTES the calibrated log-odds
#: from the bundle's own OOF logistic calibrator and refuses a mismatch beyond
#: ``ADDITIVITY_TOLERANCE``. ``passed`` is that verdict.
CALIBRATION_FIELDS: Final[tuple[str, ...]] = (
    "calibrated_log_odds", "recomputed_calibrated_log_odds", "calibrated_research_score",
)

#: The exact-SHAP block. ``attributions`` is one entry per feature, in the panel's own
#: order, and ``max_abs_discrepancy`` is ``|base + sum(attributions) - target|``.
SHAP_FIELDS: Final[tuple[str, ...]] = (
    "method", "explained_quantity", "scale", "additive_on_calibrated_probability",
    "base_value", "sum_of_attributions", "target_prediction_on_scale",
    "max_abs_discrepancy", "linked_probability_value", "sum_check_passed",
    "attributions", "passed",
)

#: The two tolerances the shipped checks use. Recorded because an observation that reports
#: ``passed`` without them is quoting a verdict whose basis it did not state.
SHAP_EXACT_TOLERANCE: Final[float] = 1e-7
SHAP_LINK_TOLERANCE: Final[float] = 1e-9

#: LIME. ``feature_weights`` is ``None`` whenever the quality verdict is not
#: ``ACCEPTABLE_LOCAL_APPROXIMATION`` — the shipped verifier deletes the weights instead of
#: publishing them with a caveat, and this contract keeps that shape.
LIME_FIELDS: Final[tuple[str, ...]] = (
    "requested", "status", "feature_weights_trusted", "feature_weights",
    "weights_suppression_reason", "explained_quantity", "scale", "config_sha256",
    "seeds", "stability_assessment", "per_seed_fidelity_statuses", "fidelity",
    "stability_metrics", "comparability", "quality", "passed",
)

#: The five verdicts ``ai.lime_quality.LimeQualityStatus`` can return. An observation whose
#: LIME status is outside this set is quoting a verdict the model's own policy cannot emit.
LIME_STATUSES: Final[tuple[str, ...]] = (
    "ACCEPTABLE_LOCAL_APPROXIMATION", "LOW_LOCAL_FIDELITY", "UNSTABLE",
    "UNVERIFIED_STABILITY", "INVALID",
)

#: The LIME fidelity/stability quantities that make "quality" checkable rather than a word.
LIME_FIDELITY_FIELDS: Final[tuple[str, ...]] = (
    "local_fidelity_abs_error", "local_fidelity_relative_error",
    "neighborhood_output_weighted_sd", "local_fidelity_error_in_neighborhood_sigma",
    "weighted_r2", "holdout_weighted_r2", "n_effective_samples",
    "design_condition_number", "surrogate_prediction_at_instance",
)
LIME_STABILITY_FIELDS: Final[tuple[str, ...]] = (
    "min_pairwise_spearman", "mean_pairwise_spearman", "sign_agreement_fraction",
    "top_k_overlap_fraction", "max_feature_weight_std",
)

#: Repeatability. The verifier runs the prediction TWICE and refuses a changed score, so
#: ``deterministic_on_repeat`` is an executed observation, not a declaration.
REPEATABILITY_FIELDS: Final[tuple[str, ...]] = ("deterministic_on_repeat",)

#: The five-input mapping: the panel's ordered features, exactly as the artifact defines
#: them. The OBSERVATION carries the NAMES and the panel contract digest, never the values;
#: the values stay with the owner because they are the input, not the result.
INPUT_MAPPING_FIELDS: Final[tuple[str, ...]] = (
    "panel_id", "panel_contract_sha256", "ordered_feature_names",
)

#: Missingness. A record with an optional field absent ABSTAINS rather than being silently
#: imputed; the owner's record therefore states, per input, either a usable value or the
#: declared reason it abstained. ``input_mapping`` reports the shape; the abstention itself
#: is reported in the record's status, never by inventing a value.
MISSINGNESS_RULE: Final[str] = (
    "ABSENT_OPTIONAL_FIELD_ABSTAINS_NEVER_IMPUTED")

#: Identity of the artifact and of the runtime, using the keys the SHIPPED report actually
#: publishes. ``run_offline_diagnostics`` returns ``bundle`` with
#: ``{bundle_dir_name, manifest_sha256, panel_contract_sha256, panel_id,
#: ordered_feature_names, selected_model_family, selected_c, execution_profile,
#: verified_artifact_hashes, producer_authenticated, post_run_acceptance_verified,
#: quarantine_marker_absent}``. ``source_sha256`` is deliberately NOT a bundle key: the
#: interface binds it through ``scope.expected_source_sha256`` and through the digests in
#: ``verified_artifact_hashes``, and a contract that demanded a key the producer never
#: emits would be a contract that always fails.
IDENTITY_FIELDS: Final[tuple[str, ...]] = (
    "bundle_dir_name", "manifest_sha256", "panel_contract_sha256", "panel_id",
    "ordered_feature_names", "selected_model_family", "selected_c",
    "execution_profile", "verified_artifact_hashes", "producer_authenticated",
    "post_run_acceptance_verified", "quarantine_marker_absent",
)
#: Where the ARTIFACT identity is bound when it is not a ``bundle`` key.
IDENTITY_BINDING_FIELDS: Final[tuple[str, ...]] = (
    "scope.expected_source_sha256", "scope.expected_manifest_sha256",
)
RUNTIME_FIELDS: Final[tuple[str, ...]] = (
    "python", "numpy", "scikit_learn", "joblib", "shap", "scipy",
)

#: What a sanitized observation may NEVER contain. The first group is enforced by the
#: shipped producer; the second is a property of this contract's consumers.
FORBIDDEN_IN_OBSERVATION: Final[tuple[str, ...]] = (
    "input feature values", "SHAP background rows", "local filesystem paths",
    "producer HMAC key", "reviewer private key", "issuance private key",
    "the bundle's raw bytes", "any patient-identifying field",
)

#: The claims this observation does NOT support. Stated with the observation so a reader
#: cannot upgrade it by reading only the numbers.
NOT_CLAIMED: Final[tuple[str, ...]] = (
    "CLINICAL_VALIDATION", "HISTORICAL_PRODUCER_REPRODUCIBILITY",
    "OPERATIONAL_EVIDENCE_ISSUANCE", "FULL_A2_ACCEPTANCE", "SERVING_ELIGIBILITY",
    "INDIVIDUAL_PATIENT_RISK",
)

#: The three A2-wide gates, each of which stays exactly where it is.
A2_GATES_UNCHANGED: Final[dict[str, str]] = {
    "OPERATIONAL_AUTHORITY_PROVISIONING": "NOT_AUTHORIZED",
    "ORIGINAL_ARTIFACT_EXECUTION": "REQUIRES_SEPARATE_AUTHORIZATION",
    "GENUINE_EVIDENCE_ISSUANCE": "DEFERRED_NOT_AUTHORIZED",
}


def observation_schema() -> dict[str, Any]:
    """The contract as data, for a checker or a reviewer to diff against a real output."""
    return {
        "sections": list(OBSERVATION_SECTIONS),
        "scores": list(SCORE_FIELDS),
        "calibration": list(CALIBRATION_FIELDS),
        "shap": {
            "fields": list(SHAP_FIELDS),
            "exact_tolerance": SHAP_EXACT_TOLERANCE,
            "link_tolerance": SHAP_LINK_TOLERANCE,
            "additivity": "base_value + sum(attributions) == target_prediction_on_scale",
        },
        "lime": {
            "fields": list(LIME_FIELDS),
            "fidelity": list(LIME_FIDELITY_FIELDS),
            "stability": list(LIME_STABILITY_FIELDS),
            "weights_rule": (
                "published ONLY when quality == ACCEPTABLE_LOCAL_APPROXIMATION; "
                "otherwise feature_weights is None"),
        },
        "repeatability": list(REPEATABILITY_FIELDS),
        "input_mapping": list(INPUT_MAPPING_FIELDS),
        "missingness": MISSINGNESS_RULE,
        "identity": list(IDENTITY_FIELDS),
        "runtime": list(RUNTIME_FIELDS),
        "forbidden": list(FORBIDDEN_IN_OBSERVATION),
        "not_claimed": list(NOT_CLAIMED),
        "a2_gates": dict(A2_GATES_UNCHANGED),
    }


def check_observation(report: Mapping[str, Any]) -> dict[str, Any]:
    """Check a SHIPPED diagnostic report against this contract. Returns findings only.

    It does not perform inference, verification, or repair. A missing section is a finding;
    an absent key is a finding; a LIME weight published alongside an untrusted verdict is a
    finding -- because those are the three ways an observation stops being one.
    """
    findings: list[str] = []
    if not isinstance(report, Mapping):
        return {"conforms": False, "findings": ["report_not_a_mapping"]}
    for section in OBSERVATION_SECTIONS:
        if section not in report:
            findings.append(f"section_absent:{section}")

    scope = report.get("scope") or {}
    if scope and not scope.get("activation_merge_commit_sha"):
        findings.append("scope:activation_revision_absent")
    bundle = report.get("bundle") or {}
    for name in ("manifest_sha256", "bundle_dir_name", "panel_contract_sha256"):
        if bundle and not bundle.get(name):
            findings.append(f"bundle_identity absent:{name}")
    if bundle:
        if bundle.get("producer_authenticated") is not True:
            findings.append("bundle:producer_not_authenticated")
        if bundle.get("post_run_acceptance_verified") is not True:
            findings.append("bundle:acceptance_not_verified")
        if bundle.get("quarantine_marker_absent") is not True:
            findings.append("bundle:quarantine_not_absent")
        digests = bundle.get("verified_artifact_hashes") or {}
        if not isinstance(digests, Mapping) or len(digests) < 6:
            findings.append("bundle:artifact_digests_incomplete")

    for index, record in enumerate(report.get("records") or ()):
        scores = (record or {}).get("scores") or {}
        if scores and set(scores) != set(SCORE_FIELDS):
            findings.append(f"records[{index}].scores:key_set")
        shap = (record or {}).get("shap") or {}
        if shap:
            if set(shap) != set(SHAP_FIELDS):
                findings.append(f"records[{index}].shap:key_set")
            if shap.get("sum_check_passed") is not True:
                findings.append(f"records[{index}].shap:additivity_not_passed")
            discrepancy = shap.get("max_abs_discrepancy")
            if not isinstance(discrepancy, float) or discrepancy > SHAP_EXACT_TOLERANCE:
                findings.append(f"records[{index}].shap:discrepancy_over_tolerance")
        lime = (record or {}).get("lime") or {}
        if lime:
            if lime.get("feature_weights") is not None and not lime.get(
                    "feature_weights_trusted"):
                findings.append(f"records[{index}].lime:untrusted_weights_published")
            if lime.get("requested") and lime.get("status") not in LIME_STATUSES:
                findings.append(f"records[{index}].lime:status_unrecognised")
        uncertainty = (record or {}).get("uncertainty") or {}
        if uncertainty.get("validated_epistemic_uncertainty") is not False:
            findings.append(f"records[{index}].uncertainty:claimed_as_validated")

    governance = report.get("governance") or {}
    if governance:
        if governance.get("clinical_use_authorized") is not False:
            findings.append("governance:clinical_use_not_refused")
        if governance.get("approved_for_serving") is not False:
            findings.append("governance:serving_not_refused")
        if str(governance.get("serving_eligibility")) != "RESEARCH_ONLY":
            findings.append("governance:eligibility_not_research_only")
    return {"conforms": not findings, "findings": findings}
