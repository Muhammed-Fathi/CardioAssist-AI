"""D3 — Bounded educational scientific adapter candidate. TEST-SIDE.

NEVER imported by any operational path. This module is a bounded candidate for
the D3 Scientific Integration Checkpoint: it reconciles a sanitized offline
diagnostic observation (the shipped ``run_offline_diagnostics`` envelope of the
ratified ``offline_synthetic_input_diagnostic_inference`` scope) with the exact
37-key application scientific contract (``RESULT_STORED_KEYS`` via
``backend.app.term1_c2.proposed_response``).

D3-R1 revision (actual observation compatibility): validated against the
GENUINE owner D2 observation — the producer emits SIX dispersion fields
{min,max,mean,std,iqr,range}; the adapter now enforces that actual schema,
projects the contract's four fields unchanged and preserves iqr/range in the
report's observation-side section only (F01). The mapping path now requires an
execution-time receipt binding the exact normalized inputs, the emitted
envelope, the record index and the dispatch-request identity echo (F02,
``d3_execution_binding``); historical envelopes without such a receipt can
never be mapped. ``verify_observation_compatibility`` provides the read-only
producer-shape compatibility verification that never emits a scientific
response (F04). The application contract itself is UNCHANGED.

What it is
----------
* A VERIFY-AND-MAP adapter: it validates a caller-supplied observation against
  the ratified scope registry and the pinned application identity, maps the
  selected complete-input record into the wire scientific response shape, and
  passes the result through the EXISTING operational validator
  (``validate_synthetic_response``) unchanged. The validator's own returned
  stored mapping IS the adapter's scientific response — no re-implementation
  of any scientific check happens here.
* A VERIFY-ONLY educational admission classifier
  (``evaluate_educational_integration_admission``) for the separate, narrowly
  scoped educational integration admission candidate (``D3-ADMIT-1``). It never
  issues, manufactures or relabels evidence and never claims A2.

What it is NOT
--------------
* Not an authorization. Not A2 (``FULL_OPERATIONAL_A2=NOT_ACCEPTED``). Not API
  serving (the ratified diagnostic authorization permits OFFLINE inference
  only; this module does not extend it). Not patient-visible. Not operational
  evidence issuance. Persistence of any mapped result still requires the
  existing A3 activation/grant path (migration ``20261202_11`` drop-in,
  activation row, publication-grant row) and the atomic ``complete_success``
  mechanism, all unchanged and still unauthorized.
* Not a model. It loads nothing, deserializes nothing, runs no inference and
  reads no file. Every value it emits comes from exactly three sources:
  (a) the caller-supplied observation, (b) the caller-supplied independently
  verified execution binding, (c) pinned contract/scope constants. A missing
  value is a refusal — never an invented one. The sanitized owner observation
  is a comparison oracle for tests only; no observed prediction is embedded
  here or may be used as an application response.

Provenance of the reused implementations (all pre-existing, all unchanged)
--------------------------------------------------------------------------
* ``ai.diagnostic_scope`` — the ratified scope registry (blob-identical to the
  approved execution commit ``82822076397ffc186a2313755f4b7a3f19b56e23``).
* ``ai.diagnostic_inference`` — the shipped envelope/verifier constants
  (``DIAGNOSTIC_LIMITATIONS`` and the record blocks this adapter validates).
* ``backend.app.term1_c2.proposed_response`` — the operational scientific
  validator and the pinned identity/sibling/limitations constants.
* ``backend.app.term1_c2.lime_evidence`` — the registered LIME evidence policy
  pins and the ``certified()`` gate (invoked by the validator, never here).
* ``backend.app.term1.constants.RESULT_STORED_KEYS`` — the 37-key persisted
  scientific contract.

Schema differences between the offline observation and the 37-key contract are
resolved explicitly and fail-closed; the full table lives in
``SCHEMA_DIFFERENCE_RESOLUTIONS`` and in the D3 checkpoint document.
"""
from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass, field
from typing import Any, Final, Mapping

#: Candidate identity. Restated in every publication derived from this module.
D3_ADAPTER_CANDIDATE = "D3-EDUCATIONAL-SCIENTIFIC-ADAPTER-V1"
EDUCATIONAL_ADMISSION_CANDIDATE = "D3-EDUCATIONAL-INTEGRATION-ADMISSION-V1"
OPERATIONAL_EFFECT = "NONE"

#: The Central-approved D2 original-model offline execution commit (registry-only
#: activation of the single ratified diagnostic scope). Governance constant from
#: the D3 directive; NOT a value this module can verify by itself — the adapter
#: binds it into every admission and refuses any observation whose scope was not
#: activated at it.
APPROVED_EXECUTION_COMMIT_SHA: Final[str] = (
    "82822076397ffc186a2313755f4b7a3f19b56e23"
)

#: The exact owner decision this candidate requires before ANY application
#: activation. Prepared, never assumed.
OWNER_ACTIVATION_DECISION: Final[str] = "D3-ADMIT-1"

PERMITTED_USE: Final[str] = "EDUCATIONAL_LOCAL_SYNTHETIC_INPUT_ONLY"
EVIDENCE_CLASS: Final[str] = "SANITIZED_OWNER_OBSERVATION"

#: Honest governance constants carried in EVERY report. Nothing here changes
#: them and nothing here may contradict them.
GOVERNANCE_CONSTANTS: Final[Mapping[str, str]] = {
    "FULL_OPERATIONAL_A2": "NOT_ACCEPTED",
    "ORIGINAL_MODEL_OFFLINE_EXECUTION": "OWNER_REPORTED_PASS_NOT_RE_RUN_HERE",
    "API_SERVING": "NOT_AUTHORIZED",
    "PATIENT_VISIBLE_RESULTS": "NOT_AUTHORIZED",
    "HISTORICAL_ADMISSION": "CLOSED",
    "GENUINE_EVIDENCE_ISSUANCE": "NOT_AUTHORIZED",
    "CLINICAL_USE": "NOT_AUTHORIZED",
    "DIAGNOSTIC_SCOPE_EXTENSION_TO_SERVING": "PROHIBITED",
    "MIGRATION_20261202_11": "NOT_PROMOTED",
    "PUBLICATION_BARRIER": "UNCHANGED",
}

#: The admission record must enumerate every one of these non-claims.
REQUIRED_NON_CLAIMS: Final[tuple[str, ...]] = (
    "FULL_A2_ACCEPTANCE",
    "CLINICAL_USE",
    "API_SERVING",
    "PATIENT_VISIBLE_RESULTS",
    "HISTORICAL_ADMISSION_REOPEN",
    "OPERATIONAL_EVIDENCE_ISSUANCE",
)

#: The single ratified scope operation this candidate binds to.
RATIFIED_OPERATION: Final[str] = "offline_synthetic_input_diagnostic_inference"

#: Top-level sections of the shipped envelope (producer: run_offline_diagnostics).
OBSERVATION_SECTIONS: Final[tuple[str, ...]] = (
    "status", "scope", "bundle", "input", "verification", "records",
    "governance", "limitations",
)

#: The shipped per-record verify block key sets (producer:
#: verify_diagnostic_result via _verify_scores_and_calibration/_verify_shap/
#: _verify_lime). Exact-set enforced; a fragment is not an observation.
SCORE_OBS_KEYS: Final[frozenset[str]] = frozenset({
    "raw_model_score", "raw_model_log_odds", "calibrated_research_score",
    "calibrated_log_odds", "recomputed_calibrated_log_odds",
    "exploratory_threshold", "exploratory_above_threshold_flag",
    "score_interpretation", "deterministic_on_repeat", "passed",
})
SHAP_OBS_KEYS: Final[frozenset[str]] = frozenset({
    "method", "explained_quantity", "scale",
    "additive_on_calibrated_probability", "base_value",
    "sum_of_attributions", "target_prediction_on_scale",
    "max_abs_discrepancy", "linked_probability_value", "sum_check_passed",
    "attributions", "passed",
})
UNCERTAINTY_SEMANTICS: Final[str] = (
    "DESCRIPTIVE_OUTER_FOLD_DISPERSION_NOT_VALIDATED_UNCERTAINTY"
)

#: The ACTUAL producer schema (D3-R1/F01, verified against the genuine owner
#: observation of 20261202): the uncertainty block emits SIX dispersion
#: fields. The 37-key application contract carries exactly four
#: {min, max, mean, std}; the adapter validates all six, projects the four
#: into the contract unchanged and carries {iqr, range} in the report's
#: observation-side projection section only. The contract is never changed.
DISPERSION_OBS_KEYS: Final[frozenset[str]] = frozenset(
    {"min", "max", "mean", "std", "iqr", "range"})
DISPERSION_CONTRACT_KEYS: Final[tuple[str, ...]] = ("min", "max", "mean", "std")
DISPERSION_OBSERVATION_ONLY_KEYS: Final[tuple[str, ...]] = ("iqr", "range")

#: The execution binding this candidate requires, with the provenance each
#: field must have. The adapter never derives, defaults or invents any of it.
BINDING_KEYS: Final[frozenset[str]] = frozenset({
    "record_index",          # int — which observation record is the complete-input run
    "request",               # the dispatch request doc from the locally verified stored
                             # snapshot (existing builder); validated via validate_request
    "identity_pins",         # the 9 independently authenticated identity fields, equal to
                             # the pinned operational IDENTITY (source_sha256 is bound HERE:
                             # it is deliberately not a bundle key of the producer)
    "trusted_sibling_sha256s",  # 6 file-name->digest values authenticated at bundle load
                             # (SIBLINGS keys); the stored mapping renames them to
                             # the contract's six column names via the validator
    "trusted_calibration",   # the 5 calibration-meta values from the verified calibration.json
    "lime_evidence",         # 4 wire-evidence fields the sanitized producer does not emit:
                             # model_prediction_at_instance, holdout_rows, top_k,
                             # num_perturbations (from the verified run/LIME configuration)
    "attestations",          # shap_faithful_to_model_family=True, shap_synthetic_placeholder
                             # =False — attested by the caller from the verified execution;
                             # the shipped producer gate already enforces both for any passed
                             # record, the adapter refuses to default them
    "fold_ensemble_count",   # int — the verified outer-fold ensemble count (5 for D2),
                             # cross-checked against the observation's uncertainty block
    "execution_receipt",     # D3-R1/F02 — the execution-time receipt built by the SAME
                             # trusted execution context that performed inference
                             # (d3_execution_binding.build_execution_receipt): binds the
                             # exact normalized inputs, the emitted envelope digest, the
                             # record index and the dispatch-request identity echo
                             # (assessment/attempt/snapshot/generation/snapshot digest).
                             # A historical envelope without an execution-emitted receipt
                             # cannot be mapped — see HISTORICAL_BINDING_LIMITATIONS.
})

#: Optional binding keys. ``withheld_lime_evidence`` is required ONLY on the
#: withheld-quality path (the full wire evidence block, independently verified);
#: it is absent on the certified path and its presence never relaxes any check.
OPTIONAL_BINDING_KEYS: Final[frozenset[str]] = frozenset({
    "withheld_lime_evidence",
})

LIME_EVIDENCE_BINDING_KEYS: Final[frozenset[str]] = frozenset({
    "model_prediction_at_instance", "holdout_rows", "top_k", "num_perturbations",
})
ATTESTATION_KEYS: Final[frozenset[str]] = frozenset({
    "shap_faithful_to_model_family", "shap_synthetic_placeholder",
})

#: LIME verdicts the wire contract can express from an observation verdict.
CERTIFIED_DIAGNOSTIC_STATUS: Final[str] = "ACCEPTABLE_LOCAL_APPROXIMATION"
WITHHELD_DIAGNOSTIC_STATUSES: Final[frozenset[str]] = frozenset({
    "LOW_LOCAL_FIDELITY", "UNSTABLE", "UNVERIFIED_STABILITY", "INVALID",
})

#: Every offline-observation ↔ 37-key-contract difference and its resolution.
#: Each one is enforced fail-closed by the adapter; none is silent.
SCHEMA_DIFFERENCE_RESOLUTIONS: Final[tuple[str, ...]] = (
    "limitations: the envelope carries the producer's DIAGNOSTIC_LIMITATIONS; "
    "the wire/stored contract carries the application's exact LIMITATIONS "
    "constant. Both sides are pinned and equality-checked on their own side; "
    "they are never mixed and neither is generated here.",
    "shap.attributions: the observation emits a list of {feature_name, "
    "shap_value}; the wire contract requires a dict keyed by the five panel "
    "fields. The adapter translates naming only, requiring the exact field "
    "set; values pass through untouched.",
    "shap.target: observation target_prediction_on_scale maps to wire target; "
    "the wire tolerance (1e-9, and reported discrepancy consistent to 1e-12) "
    "is STRICTER than the producer's 1e-7 and is enforced by the existing "
    "validator, never relaxed here.",
    "shap.model_family: bound from observation bundle.selected_model_family "
    "and required to equal the registry pin l2_logistic_regression.",
    "shap.faithful_to_model_family / synthetic_placeholder: not emitted by the "
    "sanitized producer; required as caller attestations from the verified "
    "execution (the shipped gate already enforces True/False for any passed "
    "record). Absent attestation is a refusal, never a default. The "
    "attestation is code-gated and derivable from the bound envelope "
    "(d3_execution_binding.shap_attestation_basis): the producer record gate "
    "plus the frozen explainability constants, lineage byte-identical since "
    "the approved execution commit.",
    "calibration_meta: not emitted by the observation (intercept/slope/"
    "development_prevalence live in the verified calibration.json). Bound from "
    "the caller-supplied trusted_calibration; the existing validator enforces "
    "the intercept+slope*raw_log_odds identity and the pinned link/fit-scope. "
    "This is the ONLY owner-only material: extracted by the single read-only "
    "PowerShell block and digest-bound to the observation's authenticated "
    "calibration.json hash by "
    "d3_execution_binding.verify_extracted_calibration; fabricated values are "
    "never substituted — without genuine extraction the link stays PENDING "
    "and no genuine mapping is claimed.",
    "source_sha256: deliberately not a bundle key of the producer; bound from "
    "the caller-supplied independently authenticated identity_pins and "
    "required to equal the pinned operational IDENTITY value.",
    "sibling digests: observation bundle.verified_artifact_hashes and the "
    "caller-supplied trusted_sibling_sha256s are both keyed by the SIBLINGS "
    "file names and must EQUAL each other field-for-field; the wire document "
    "carries them under the same file-name keys and the EXISTING validator's "
    "stored mapping renames them to the contract's six column names. Any "
    "mismatch is a refusal.",
    "lime evidence: the wire certified() shape needs model_prediction_at_"
    "instance, holdout_rows, top_k, num_perturbations and the registered "
    "policy pins, which the sanitized observation does not emit. The policy "
    "pins are contract constants cross-checked against the observation's "
    "quality.policy_sha256; the four numeric fields are bound from the "
    "verified execution binding. Every overlapping numeric is cross-checked "
    "against the observation; any mismatch refuses. The four fields are also "
    "DERIVABLE without any execution (d3_execution_binding."
    "derive_lime_wire_evidence): the frozen default LimeConfig digest is "
    "recomputed and must equal the observation's authenticated config_sha256; "
    "the holdout row count follows the frozen code arithmetic and is "
    "cross-checked against the run's own model_rows_scored and "
    "holdout_weighted_r2; top_k comes from the observation's quality block; "
    "model_prediction_at_instance is the record's calibrated log-odds.",
    "fold_dispersion: the ACTUAL producer emits SIX fields "
    "{min,max,mean,std,iqr,range} (verified against the genuine owner "
    "observation, D3-R1/F01); the 37-key application contract carries exactly "
    "four {min,max,mean,std}. The adapter validates all six (finite; range == "
    "max - min within 1e-12; iqr >= 0), projects the four into the contract "
    "through the existing validator unchanged, and carries iqr/range in the "
    "report's observation-side projection section only — the contract is "
    "never changed. The uncertainty block's "
    "validated_epistemic_uncertainty=False, the descriptive-semantics "
    "constant and fold_ensemble_count are cross-checked.",
    "status: the wire success status is PENDING_REVIEW with reason_code None "
    "(the completion-lifecycle landing state); the stored mapping carries no "
    "status of its own.",
    "binding fields: assessment/snapshot/attempt binding exists only in the "
    "application context, never in an offline observation. The complete "
    "request document is caller-supplied from the locally verified stored "
    "snapshot and echoed into the wire doc by the adapter; a missing or "
    "invalid request is a refusal.",
    "execution-to-request binding (D3-R1/F02): matching panel identity alone "
    "never proves the scientific result was computed from the request's exact "
    "inputs. The future educational integration path binds it at execution "
    "time: the execution wrapper emits an execution receipt from the SAME "
    "trusted execution context that performs inference (digest of the emitted "
    "envelope, digest of the exact normalized inputs, record index, panel "
    "pins, and the dispatch-request identity echo — assessment, attempt, "
    "snapshot id/digest, generation). The adapter verifies the full chain: "
    "envelope digest, input digest recomputed from the request, identity "
    "echo, record index and panel pins. Caller assertions alone are refused, "
    "and a historical envelope without an execution-emitted receipt cannot be "
    "mapped at all — D2 evidence can never become an application result.",
    "missingness: records with absent optional fields are NEVER mapped to a "
    "scientific response. They are collected into the report's abstention "
    "evidence, kept separate from the successful complete-input observation; "
    "selecting a missingness record is a refusal, and nothing is imputed.",
)


class ScientificAdapterRefusal(Exception):
    """Fail-closed refusal with a stable code. Never a success conversion."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class EducationalAdmissionReport:
    """VERIFY-ONLY readiness classification of the educational admission.

    Never issues evidence, never relabels anything as A2, never assumes the
    offline execution re-ran here. ``evidence_issued`` and
    ``evidence_manufactured`` are False in every report, by construction.
    """

    admitted_structurally: bool
    refusal: str | None
    scope_id: str | None
    activation_commit_sha: str | None
    observation_scope_bound: bool
    admission_record_complete: bool
    governance: dict = field(default_factory=dict)
    evidence_issued: bool = False
    evidence_manufactured: bool = False
    assessment_only: bool = True

    def to_dict(self) -> dict:
        return {
            "admitted_structurally": self.admitted_structurally,
            "refusal": self.refusal,
            "scope_id": self.scope_id,
            "activation_commit_sha": self.activation_commit_sha,
            "observation_scope_bound": self.observation_scope_bound,
            "admission_record_complete": self.admission_record_complete,
            "governance": dict(GOVERNANCE_CONSTANTS),
            "evidence_issued": self.evidence_issued,
            "evidence_manufactured": self.evidence_manufactured,
            "assessment_only": self.assessment_only,
        }


# --------------------------------------------------------------------------- #
# Lazy imports of the pre-existing pinned contracts (never at module import
# time: this module must stay inert and import-light for any caller).
# --------------------------------------------------------------------------- #

def _scope_module():
    from ai import diagnostic_scope
    return diagnostic_scope


def _diagnostic_module():
    from ai import diagnostic_inference
    return diagnostic_inference


def _contract():
    from backend.app.term1_c2 import proposed_response
    return proposed_response


def _lime_policy():
    from backend.app.term1_c2 import lime_evidence
    return lime_evidence


def _stored_keys():
    from backend.app.term1 import constants
    return constants.RESULT_STORED_KEYS


def _validate_request():
    from backend.app.term1_c2.worker import validate_request
    return validate_request


# --------------------------------------------------------------------------- #
# Small strict helpers (deliberately minimal; the scientific enforcement lives
# in the existing validator, never here).
# --------------------------------------------------------------------------- #

def _require(condition: Any, code: str) -> None:
    if not condition:
        raise ScientificAdapterRefusal(code)


def _finite(x: Any) -> float:
    _require(type(x) in (int, float) and math.isfinite(x), "nonfinite_number")
    return float(x)


def _exact_keys(node: Any, keys: frozenset, code: str) -> Mapping:
    _require(type(node) is dict, code)
    _require(frozenset(node) == keys, code)
    return node


def _hex64(x: Any) -> str:
    _require(
        type(x) is str and len(x) == 64
        and all(c in "0123456789abcdef" for c in x),
        "digest_shape_invalid",
    )
    return x


def _registry_entry() -> Mapping:
    scope_mod = _scope_module()
    entry = scope_mod.RATIFIED_DIAGNOSTIC_INFERENCE_SCOPES.get(
        scope_mod.DIAGNOSTIC_SCOPE_ID
    )
    _require(entry is not None, "scope_registry_unavailable")
    return entry


# --------------------------------------------------------------------------- #
# Observation envelope validation (shipped producer shape, fail-closed).
# --------------------------------------------------------------------------- #

def _validate_observation_envelope(observation: Any) -> tuple[list, list]:
    """Validate the envelope; return (records, abstention_records).

    Abstention records (missing optional fields, incomplete stage, or not
    verified) are COLLECTED SEPARATELY and are never mappable: the missingness
    execution evidence stays separate from the successful complete-input
    observation.
    """
    _require(type(observation) is dict, "observation_not_a_mapping")
    for section in OBSERVATION_SECTIONS:
        _require(section in observation, "observation_section_absent")
    _require(observation["status"] == "OK", "observation_status_not_ok")
    _require(observation.get("command") == "offline-diagnostics",
             "observation_command_mismatch")
    _require(observation.get("interface_version")
             == _scope_module().DIAGNOSTIC_INTERFACE_VERSION,
             "observation_interface_version_mismatch")

    registry = _registry_entry()
    scope_mod = _scope_module()
    scope = observation["scope"]
    _require(type(scope) is dict, "observation_scope_binding_absent")
    _require(scope.get("scope_id") == scope_mod.DIAGNOSTIC_SCOPE_ID,
             "observation_scope_mismatch")
    _require(scope.get("activation_merge_commit_sha") == APPROVED_EXECUTION_COMMIT_SHA,
             "observation_activation_commit_mismatch")
    _require(scope.get("governance_baseline_commit_sha")
             == registry.get("governance_baseline_commit_sha"),
             "observation_scope_mismatch")
    _require(scope.get("approved_implementation_commit_sha")
             == registry.get("approved_implementation_commit_sha"),
             "observation_scope_mismatch")
    _require(RATIFIED_OPERATION in (scope.get("approved_operations") or []),
             "observation_scope_mismatch")
    for field_name, registry_key in (
        ("expected_bundle_dir_name", "expected_bundle_dir_name"),
        ("expected_manifest_sha256", "expected_manifest_sha256"),
        ("expected_panel_id", "expected_panel_id"),
        ("expected_execution_profile", "expected_execution_profile"),
        ("expected_model_family", "expected_model_family"),
        ("expected_selected_c", "expected_selected_c"),
    ):
        _require(scope.get(field_name) == registry.get(registry_key),
                 "observation_scope_mismatch")

    bundle = observation["bundle"]
    _require(type(bundle) is dict, "observation_bundle_absent")
    _require(bundle.get("bundle_dir_name") == registry["expected_bundle_dir_name"],
             "observation_identity_mismatch")
    _require(bundle.get("manifest_sha256") == registry["expected_manifest_sha256"],
             "observation_identity_mismatch")
    _require(bundle.get("panel_id") == registry["expected_panel_id"],
             "observation_panel_mismatch")
    target = scope_mod.DIAGNOSTIC_TARGET_BUNDLE
    _require(bundle.get("panel_contract_sha256")
             == target["expected_panel_contract_sha256"], "observation_panel_mismatch")
    _require(list(bundle.get("ordered_feature_names") or [])
             == list(target["expected_ordered_feature_names"]),
             "observation_panel_mismatch")
    _require(bundle.get("selected_model_family") == registry["expected_model_family"],
             "observation_identity_mismatch")
    _require(bundle.get("execution_profile") == registry["expected_execution_profile"],
             "observation_identity_mismatch")
    _require(bundle.get("selected_c") == registry["expected_selected_c"],
             "observation_identity_mismatch")
    _require(bundle.get("producer_authenticated") is True,
             "observation_producer_not_authenticated")
    _require(bundle.get("post_run_acceptance_verified") is True,
             "observation_acceptance_not_verified")
    _require(bundle.get("quarantine_marker_absent") is True,
             "observation_quarantine_marker_present")
    contract = _contract()
    digests = bundle.get("verified_artifact_hashes")
    _require(type(digests) is dict, "observation_digests_incomplete")
    mapped_siblings: dict[str, str] = {}
    for file_name, column in contract.SIBLINGS.items():
        _require(file_name in digests, "observation_digests_incomplete")
        mapped_siblings[column] = _hex64(digests[file_name])

    input_section = observation["input"]
    _require(type(input_section) is dict, "observation_input_declaration_invalid")
    _require(input_section.get("schema_version")
             == _diagnostic_module().DIAGNOSTIC_INPUT_SCHEMA_VERSION,
             "observation_input_declaration_invalid")
    _require(input_section.get("records_are_synthetic") is True
             and input_section.get("contains_patient_data") is False,
             "observation_input_declaration_invalid")
    _require(input_section.get("panel_id") == registry["expected_panel_id"],
             "observation_panel_mismatch")

    verification = observation["verification"]
    _require(type(verification) is dict, "observation_verification_absent")
    for flag in ("no_api_serving", "no_telemetry", "no_uploads",
                 "no_bundle_writes", "no_retraining_or_tuning",
                 "no_real_patient_inputs"):
        _require(verification.get(flag) is True, "observation_verification_absent")

    governance = observation["governance"]
    _require(type(governance) is dict, "observation_governance_not_refused")
    _require(governance.get("serving_eligibility") == "RESEARCH_ONLY"
             and governance.get("approved_for_serving") is False
             and governance.get("clinical_use_authorized") is False,
             "observation_governance_not_refused")
    _require(governance.get("governance_document")
             == scope_mod.DIAGNOSTIC_GOVERNANCE_DOCUMENT_RELATIVE_PATH,
             "observation_governance_not_refused")

    diagnostic_limits = list(_diagnostic_module().DIAGNOSTIC_LIMITATIONS)
    _require(observation["limitations"] == diagnostic_limits,
             "observation_limitations_mismatch")

    records = observation["records"]
    _require(type(records) is list and len(records) > 0,
             "observation_records_invalid")
    _require(input_section.get("record_count") == len(records),
             "observation_records_invalid")

    complete: list[tuple[int, dict]] = []
    abstentions: list[dict] = []
    for index, record in enumerate(records):
        _require(type(record) is dict, "record_not_found")
        if _record_is_complete_input(record, diagnostic_limits):
            complete.append((index, record))
        else:
            abstentions.append(_abstention_summary(index, record))
    _require(complete, "no_complete_input_record")
    return complete, abstentions


def _record_is_complete_input(record: Mapping, diagnostic_limits: list) -> bool:
    """A complete-input record: verified, synthetic, deterministic, no missingness.

    Anything else (missing optional fields, incomplete stage, failed checks,
    non-determinism) is missingness/abstention evidence and is never mapped.
    """
    try:
        _require(record.get("synthetic_input_confirmed") is True, "x")
        _require(record.get("all_exact_checks_passed") is True, "x")
        _require(record.get("limitations") == diagnostic_limits, "x")
        scores = _exact_keys(record.get("scores"), SCORE_OBS_KEYS, "x")
        _require(scores.get("passed") is True, "x")
        _require(scores.get("deterministic_on_repeat") is True, "x")
        uncertainty = record.get("uncertainty")
        _require(type(uncertainty) is dict, "x")
        completeness = uncertainty.get("input_completeness")
        _require(type(completeness) is dict, "x")
        _require(completeness.get("missing_optional_features") == [], "x")
        _require(completeness.get("stage_completeness_fraction") == 1.0, "x")
        return True
    except ScientificAdapterRefusal:
        return False


def _abstention_summary(index: int, record: Mapping) -> dict:
    summary: dict[str, Any] = {"record_index": index}
    try:
        completeness = (record.get("uncertainty") or {}).get("input_completeness") or {}
        summary["missing_optional_features"] = [
            {"field": item.get("field"), "reason": item.get("reason")}
            for item in (completeness.get("missing_optional_features") or [])
            if type(item) is dict
        ]
        summary["stage_completeness_fraction"] = completeness.get(
            "stage_completeness_fraction")
    except (AttributeError, TypeError):
        pass
    summary["mapped_to_scientific_response"] = False
    return summary


# --------------------------------------------------------------------------- #
# Educational admission classifier (VERIFY-ONLY).
# --------------------------------------------------------------------------- #

ADMISSION_KEYS: Final[frozenset[str]] = frozenset({
    "candidate_id", "decision_id", "decision_reference", "ratified",
    "scope_id", "activation_commit_sha", "permitted_use", "bundle_pins",
    "non_claims", "evidence_class",
})


def evaluate_educational_integration_admission(
    *, admission: Any, observation: Any = None,
) -> EducationalAdmissionReport:
    """Classify whether the D3 educational admission record is structurally
    complete and bound to the ratified scope/activation. VERIFY-ONLY: never
    issues, manufactures or relabels evidence; never claims A2.

    ``decision_reference`` is the owner's decision-record reference; this
    classifier checks its structural presence only — verifying a human decision
    is the owner's/Central's control, never this module's.
    """
    try:
        _require(type(admission) is dict, "admission_record_invalid")
        _exact_keys(admission, ADMISSION_KEYS, "admission_field_missing")
        _require(admission["candidate_id"] == EDUCATIONAL_ADMISSION_CANDIDATE,
                 "admission_candidate_mismatch")
        _require(admission["decision_id"] == OWNER_ACTIVATION_DECISION,
                 "admission_decision_mismatch")
        _require(type(admission["decision_reference"]) is str
                 and admission["decision_reference"], "admission_field_missing")
        _require(admission["ratified"] is True, "admission_not_ratified")
        _require(admission["permitted_use"] == PERMITTED_USE,
                 "admission_permitted_use_mismatch")
        _require(admission["evidence_class"] == EVIDENCE_CLASS,
                 "admission_evidence_class_mismatch")
        _require(set(admission["non_claims"] or ()) >= set(REQUIRED_NON_CLAIMS),
                 "admission_non_claims_incomplete")
        scope_mod = _scope_module()
        registry = _registry_entry()
        _require(admission["scope_id"] == scope_mod.DIAGNOSTIC_SCOPE_ID,
                 "admission_scope_mismatch")
        _require(admission["activation_commit_sha"] == APPROVED_EXECUTION_COMMIT_SHA,
                 "admission_activation_commit_mismatch")
        pins = _exact_keys(admission["bundle_pins"],
                           frozenset({"bundle_dir_name", "manifest_sha256",
                                      "source_sha256"}),
                           "admission_bundle_pin_mismatch")
        contract = _contract()
        _require(pins["bundle_dir_name"] == contract.IDENTITY["bundle_dir_name"]
                 == registry["expected_bundle_dir_name"],
                 "admission_bundle_pin_mismatch")
        _require(pins["manifest_sha256"] == contract.IDENTITY["manifest_sha256"]
                 == registry["expected_manifest_sha256"],
                 "admission_bundle_pin_mismatch")
        _require(pins["source_sha256"] == contract.IDENTITY["source_sha256"],
                 "admission_bundle_pin_mismatch")
        _require(pins["manifest_sha256"] == _hex64(pins["manifest_sha256"])
                 and pins["source_sha256"] == _hex64(pins["source_sha256"]),
                 "digest_shape_invalid")

        observation_bound = False
        if observation is not None:
            _validate_observation_envelope(observation)
            observation_bound = True

        return EducationalAdmissionReport(
            admitted_structurally=True, refusal=None,
            scope_id=scope_mod.DIAGNOSTIC_SCOPE_ID,
            activation_commit_sha=APPROVED_EXECUTION_COMMIT_SHA,
            observation_scope_bound=observation_bound,
            admission_record_complete=True,
            governance=dict(GOVERNANCE_CONSTANTS),
        )
    except ScientificAdapterRefusal as exc:
        return EducationalAdmissionReport(
            admitted_structurally=False, refusal=exc.code,
            scope_id=None, activation_commit_sha=None,
            observation_scope_bound=False, admission_record_complete=False,
            governance=dict(GOVERNANCE_CONSTANTS),
        )


# --------------------------------------------------------------------------- #
# The bounded adapter.
# --------------------------------------------------------------------------- #

def _map_shap(record: Mapping, binding: Mapping, registry: Mapping) -> dict:
    shap = _exact_keys(record.get("shap"), SHAP_OBS_KEYS, "shap_block_invalid")
    _require(shap.get("sum_check_passed") is True, "shap_sum_check_not_passed")
    _require(shap.get("passed") is True, "shap_block_invalid")
    _require(shap.get("method") == "linear_shap_interventional",
             "shap_method_mismatch")
    _require(shap.get("scale") == "calibrated_log_odds"
             and shap.get("explained_quantity") == "calibrated_log_odds",
             "shap_scale_mismatch")
    _require(shap.get("additive_on_calibrated_probability") is False,
             "shap_scale_mismatch")
    contract = _contract()
    _require(registry["expected_model_family"] == "l2_logistic_regression",
             "shap_method_mismatch")
    attributions = shap.get("attributions")
    _require(type(attributions) is list and len(attributions) == len(contract.FIELDS),
             "attributions_invalid")
    mapped: dict[str, Any] = {}
    for item in attributions:
        _require(type(item) is dict and set(item) == {"feature_name", "shap_value"},
                 "attributions_invalid")
        name = item["feature_name"]
        _require(name in contract.FIELDS and name not in mapped,
                 "attributions_invalid")
        mapped[name] = _finite(item["shap_value"])
    _require(frozenset(mapped) == frozenset(contract.FIELDS), "attributions_invalid")
    attestations = _exact_keys(binding.get("attestations"), ATTESTATION_KEYS,
                               "shap_attestation_missing")
    _require(attestations["shap_faithful_to_model_family"] is True
             and attestations["shap_synthetic_placeholder"] is False,
             "shap_attestation_missing")
    return {
        "method": shap["method"],
        "model_family": registry["expected_model_family"],
        "faithful_to_model_family": True,
        "synthetic_placeholder": False,
        "additive_on_calibrated_probability": False,
        "linked_probability_value": _finite(shap["linked_probability_value"]),
        "scale": shap["scale"],
        "explained_quantity": shap["explained_quantity"],
        "base_value": _finite(shap["base_value"]),
        "attributions": mapped,
        "target": _finite(shap["target_prediction_on_scale"]),
        "sum_check_passed": True,
        "max_abs_discrepancy": _finite(shap["max_abs_discrepancy"]),
    }


def _map_lime(record: Mapping, binding: Mapping, observation: Mapping,
              cal_log_odds: float) -> tuple[str, Any, dict]:
    """Return (lime_status, lime_payload, lime_meta_payload).

    The certified path maps the observation's trusted weights and cross-checks
    every overlapping numeric against the wire evidence built from the verified
    execution binding; the existing validator's certified() gate remains the
    only scientific enforcement. The withheld path requires a fully
    caller-supplied verified evidence block; untrusted weights are NEVER
    published.
    """
    policy = _lime_policy()
    lime = record.get("lime")
    _require(type(lime) is dict, "lime_block_invalid")
    _require(lime.get("requested") is True, "lime_not_requested")
    status = lime.get("status")
    quality = lime.get("quality")
    _require(type(quality) is dict, "lime_quality_block_missing")
    _require(quality.get("policy_sha256") == policy.POLICY_SHA256,
             "lime_policy_mismatch")
    comparability = lime.get("comparability")
    _require(type(comparability) is dict and comparability.get("comparable") is True,
             "lime_comparability_not_established")

    fidelity = _require_fidelity(lime.get("fidelity"))
    stability_metrics = _require_stability(lime.get("stability_metrics"))
    seeds = lime.get("seeds")
    _require(type(seeds) is list and len(seeds) >= 1
             and all(type(s) is int for s in seeds), "lime_seeds_invalid")
    _require(lime.get("scale") == "calibrated_log_odds"
             and lime.get("explained_quantity") == "calibrated_log_odds",
             "lime_scale_mismatch")

    evidence_binding = _exact_keys(binding.get("lime_evidence"),
                                   LIME_EVIDENCE_BINDING_KEYS,
                                   "lime_evidence_binding_missing")
    model_at_instance = _finite(evidence_binding["model_prediction_at_instance"])
    _require(abs(model_at_instance - cal_log_odds) <= 1e-9,
             "lime_evidence_binding_inconsistent")
    top_k = evidence_binding["top_k"]
    _require(type(top_k) is int, "lime_evidence_binding_missing")
    stability_summary = quality.get("stability_summary")
    if type(stability_summary) is dict and "top_k" in stability_summary:
        _require(stability_summary["top_k"] == top_k, "lime_policy_mismatch")

    if status == CERTIFIED_DIAGNOSTIC_STATUS:
        _require(lime.get("feature_weights_trusted") is True,
                 "lime_trust_inconsistent")
        weights = lime.get("feature_weights")
        contract = _contract()
        _require(type(weights) is dict
                 and frozenset(weights) == frozenset(contract.FIELDS),
                 "lime_weights_invalid")
        mapped_weights = {k: _finite(weights[k]) for k in contract.FIELDS}
        evidence = {
            "policy_version": policy.POLICY_VERSION,
            "policy_sha256": policy.POLICY_SHA256,
            "fidelity": {
                "model_prediction_at_instance": model_at_instance,
                "local_fidelity_abs_error": fidelity["local_fidelity_abs_error"],
                "local_fidelity_relative_error":
                    fidelity["local_fidelity_relative_error"],
                "neighborhood_output_weighted_sd":
                    fidelity["neighborhood_output_weighted_sd"],
                "local_fidelity_error_in_neighborhood_sigma":
                    fidelity["local_fidelity_error_in_neighborhood_sigma"],
                "weighted_r2": fidelity["weighted_r2"],
                "holdout_weighted_r2": fidelity["holdout_weighted_r2"],
                "holdout_rows": _require_int(evidence_binding["holdout_rows"]),
            },
            "surrogate": {
                "surrogate_prediction_at_instance":
                    fidelity["surrogate_prediction_at_instance"],
                "n_effective_samples": fidelity["n_effective_samples"],
                "design_condition_number": fidelity["design_condition_number"],
            },
            "stability": {
                "seeds": seeds,
                "top_k": top_k,
                "min_pairwise_spearman": stability_metrics["min_pairwise_spearman"],
                "sign_agreement_fraction": stability_metrics["sign_agreement_fraction"],
                "top_k_overlap_fraction": stability_metrics["top_k_overlap_fraction"],
            },
            "num_perturbations": _require_int(evidence_binding["num_perturbations"]),
        }
        return ("CERTIFIED",
                {"scale": lime["scale"], "weights": mapped_weights},
                {"quality_status": CERTIFIED_DIAGNOSTIC_STATUS,
                 "evidence": evidence})

    if status in WITHHELD_DIAGNOSTIC_STATUSES:
        _require(lime.get("feature_weights") is None
                 and lime.get("feature_weights_trusted") is False,
                 "lime_trust_inconsistent")
        withheld = binding.get("withheld_lime_evidence")
        _require(type(withheld) is dict, "lime_evidence_binding_missing")
        _cross_check_withheld_evidence(withheld, fidelity, stability_metrics, seeds)
        return ("WITHHELD_QUALITY_NOT_MET", None,
                {"quality_status": status, "evidence": withheld})

    raise ScientificAdapterRefusal("lime_status_not_mapping")


def _require_fidelity(node: Any) -> dict:
    _require(type(node) is dict, "lime_fidelity_block_invalid")
    fidelity = node
    out: dict[str, Any] = {}
    for key in ("local_fidelity_abs_error", "local_fidelity_relative_error",
                "neighborhood_output_weighted_sd",
                "local_fidelity_error_in_neighborhood_sigma",
                "weighted_r2", "holdout_weighted_r2",
                "n_effective_samples", "design_condition_number",
                "surrogate_prediction_at_instance"):
        out[key] = _finite(fidelity.get(key))
    return out


def _require_stability(node: Any) -> dict:
    _require(type(node) is dict, "lime_stability_block_invalid")
    metrics = node
    out: dict[str, Any] = {}
    for key in ("min_pairwise_spearman", "sign_agreement_fraction",
                "top_k_overlap_fraction"):
        out[key] = _finite(metrics.get(key))
    return out


def _require_int(x: Any) -> int:
    _require(type(x) is int, "lime_evidence_binding_missing")
    return x


def _cross_check_withheld_evidence(withheld: Mapping, fidelity: Mapping,
                                   stability_metrics: Mapping, seeds: list) -> None:
    """Every overlapping numeric in a withheld evidence block must equal the
    observation; anything else is a refusal (never a silent substitution)."""
    f = withheld.get("fidelity")
    s = withheld.get("surrogate")
    st = withheld.get("stability")
    _require(type(f) is dict and type(s) is dict and type(st) is dict,
             "lime_evidence_binding_missing")
    for key in ("local_fidelity_abs_error", "local_fidelity_relative_error",
                "neighborhood_output_weighted_sd",
                "local_fidelity_error_in_neighborhood_sigma",
                "weighted_r2", "holdout_weighted_r2"):
        if f.get(key) is not None:
            _require(f.get(key) == fidelity.get(key),
                     "lime_evidence_binding_inconsistent")
    _require(s.get("surrogate_prediction_at_instance")
             == fidelity["surrogate_prediction_at_instance"],
             "lime_evidence_binding_inconsistent")
    _require(s.get("n_effective_samples") == fidelity["n_effective_samples"]
             and s.get("design_condition_number")
             == fidelity["design_condition_number"],
             "lime_evidence_binding_inconsistent")
    for key in ("min_pairwise_spearman", "sign_agreement_fraction",
                "top_k_overlap_fraction"):
        if st.get(key) is not None:
            _require(st.get(key) == stability_metrics.get(key),
                     "lime_evidence_binding_inconsistent")
    _require(list(st.get("seeds") or []) == seeds,
             "lime_evidence_binding_inconsistent")


def _project_dispersion(node: Any) -> tuple[dict, dict]:
    """Validate the ACTUAL six-field producer dispersion schema and project the
    contract's four fields (D3-R1/F01).

    The genuine producer emits {min, max, mean, std, iqr, range}. Semantics
    preserved: all six are finite numbers; ``range`` must equal ``max - min``
    within 1e-12 (the producer's own exact identity); ``iqr`` must be
    non-negative. The 37-key application contract carries exactly
    {min, max, mean, std} — unchanged, enforced by the existing validator.
    ``iqr``/``range`` are returned separately for the report's
    observation-side projection section only; they NEVER enter the scientific
    response.
    """
    dispersion = _exact_keys(node, DISPERSION_OBS_KEYS, "fold_dispersion_invalid")
    values = {key: _finite(dispersion[key]) for key in DISPERSION_OBS_KEYS}
    _require(abs(values["range"] - (values["max"] - values["min"])) <= 1e-12,
             "fold_dispersion_range_inconsistent")
    _require(values["iqr"] >= 0.0, "fold_dispersion_invalid")
    fold_doc = {key: values[key] for key in DISPERSION_CONTRACT_KEYS}
    observation_only = {key: values[key]
                        for key in DISPERSION_OBSERVATION_ONLY_KEYS}
    return fold_doc, observation_only


def _execution_binding_module():
    from term1_ai_worker import d3_execution_binding
    return d3_execution_binding


def adapt_offline_observation(
    *, observation: Any, admission: Any, execution_binding: Any,
) -> dict:
    """Map ONE sanitized complete-input observation record into the exact 37-key
    application scientific contract, enforced by the EXISTING operational
    validator. Returns the adapter report; raises ``ScientificAdapterRefusal``
    with a stable code on any deviation. Never issues evidence; the returned
    mapping is NOT an operational result row until the separately authorized
    A3 persistence path runs (unchanged, still unauthorized).
    """
    admission_report = evaluate_educational_integration_admission(
        admission=admission, observation=observation)
    _require(admission_report.admitted_structurally,
             admission_report.refusal or "admission_record_invalid")

    complete, abstentions = _validate_observation_envelope(observation)
    _require(type(execution_binding) is dict, "execution_binding_missing_field")
    _require(BINDING_KEYS <= frozenset(execution_binding)
             <= BINDING_KEYS | OPTIONAL_BINDING_KEYS,
             "execution_binding_missing_field")
    binding = execution_binding
    contract = _contract()
    registry = _registry_entry()

    # --- record selection (complete-input only; missingness stays separate) ---
    index = binding["record_index"]
    _require(type(index) is int, "record_index_missing")
    selected: dict | None = None
    for record_index, record in complete:
        if record_index == index:
            selected = record
            break
    _require(selected is not None, "selected_record_not_complete_input")

    # --- identity pins: caller-attested, equal to the pinned contract identity ---
    identity_pins = _exact_keys(binding["identity_pins"],
                                frozenset(contract.IDENTITY),
                                "binding_identity_pin_mismatch")
    for key, expected in contract.IDENTITY.items():
        _require(identity_pins[key] == expected, "binding_identity_pin_mismatch")

    # --- scores ---
    scores_obs = _exact_keys(selected["scores"], SCORE_OBS_KEYS, "scores_block_invalid")
    mapped_scores = {
        key: _finite(scores_obs[key]) for key in contract.SCORES
    }

    # --- siblings: observation digests must equal the authenticated binding ---
    digests = observation["bundle"]["verified_artifact_hashes"]
    trusted_siblings = _exact_keys(binding["trusted_sibling_sha256s"],
                                   frozenset(contract.SIBLINGS),
                                   "execution_binding_missing_field")
    for file_name in contract.SIBLINGS:
        _require(trusted_siblings[file_name] == _hex64(digests[file_name]),
                 "sibling_digest_mismatch")

    # --- calibration meta: bound from the verified calibration document ---
    trusted_calibration = _exact_keys(
        binding["trusted_calibration"],
        frozenset({"intercept", "slope", "input_link", "fit_scope",
                   "development_prevalence"}),
        "calibration_binding_invalid")
    _require(trusted_calibration["input_link"] == "exact_raw_log_odds"
             and trusted_calibration["fit_scope"] == "FULL_DEVELOPMENT_OOF_FINAL",
             "calibration_binding_invalid")
    for key in ("intercept", "slope", "development_prevalence"):
        _finite(trusted_calibration[key])
    _require(0 < trusted_calibration["development_prevalence"] < 1,
             "calibration_binding_invalid")

    # --- shap / lime / fold dispersion ---
    shap_doc = _map_shap(selected, binding, registry)
    cal_log = mapped_scores["calibrated_log_odds"]
    lime_status, lime_payload, lime_meta = _map_lime(
        selected, binding, observation, cal_log)

    uncertainty = selected["uncertainty"]
    _require(uncertainty.get("validated_epistemic_uncertainty") is False
             and uncertainty.get("uncertainty_semantics") == UNCERTAINTY_SEMANTICS,
             "uncertainty_semantics_mismatch")
    _require(uncertainty.get("fold_ensemble_count")
             == binding["fold_ensemble_count"], "fold_count_mismatch")
    fold_doc, dispersion_observation_only = _project_dispersion(
        uncertainty.get("fold_calibrated_score_dispersion"))

    # --- request: the application binding context, validated by the EXISTING
    # request validator; the adapter never invents binding values ---
    request = binding["request"]
    _require(type(request) is dict, "request_invalid")
    try:
        validated_request = _validate_request()(contract.canonical(request))
    except (ValueError, TypeError, KeyError, UnicodeError, OverflowError,
            RecursionError):
        raise ScientificAdapterRefusal("request_invalid") from None
    _require(validated_request["missing_reasons"] == {},
             "request_missing_reasons_not_success")
    _require(validated_request["panel_id"] == observation["bundle"]["panel_id"]
             and validated_request["panel_contract_sha256"]
             == observation["bundle"]["panel_contract_sha256"],
             "request_panel_mismatch")

    # --- execution-to-request binding (D3-R1/F02): the full receipt chain ---
    # The receipt must have been built at execution time by the same trusted
    # execution context that performed inference; the consumer side re-verifies
    # every link (envelope digest, recomputed input digest, identity echo,
    # record index, panel pins). A historical envelope has no such receipt and
    # is refused here — D2 evidence can never become an application result.
    binding_mod = _execution_binding_module()
    try:
        binding_mod.verify_execution_receipt(
            binding["execution_receipt"], observation=observation,
            dispatch_request=validated_request, record_index=index)
    except binding_mod.ExecutionBindingRefusal as exc:
        raise ScientificAdapterRefusal(exc.code) from None

    # --- wire document assembly (exact SUCCESS_KEYS) ---
    doc: dict[str, Any] = {}
    for key in contract.BINDING_FIELDS:
        doc[key] = validated_request[key]
    doc.update(contract.IDENTITY)
    doc.update(mapped_scores)
    doc["calibration_meta"] = dict(trusted_calibration)
    doc["shap"] = shap_doc
    doc["lime"] = lime_payload
    doc["lime_meta"] = lime_meta
    doc["fold_dispersion"] = fold_doc
    doc["limitations"] = list(contract.LIMITATIONS)
    doc["sibling_sha256s"] = dict(trusted_siblings)
    doc["lime_status"] = lime_status
    doc["status"] = "PENDING_REVIEW"
    doc["reason_code"] = None

    stored_projection: dict[str, Any] = {
        key: validated_request[key]
        for key in contract.BINDING_FIELDS
        if key not in ("fence_token", "worker_id")
    }
    stored_projection.update({key: doc[key] for key in contract.IDENTITY})
    stored_projection.update({key: doc[key] for key in contract.SCORES})
    stored_projection.update(
        {target: doc[source] for source, target in contract.RENAMED.items()})
    stored_projection["lime_status"] = lime_status
    stored_projection.update(
        {target: trusted_siblings[source]
         for source, target in contract.SIBLINGS.items()})
    doc["result_sha256"] = hashlib.sha256(contract.canonical(stored_projection)).hexdigest()

    # --- the EXISTING operational validator is the enforcement ---
    try:
        stored = contract.validate_synthetic_response(
            validated_request, contract.canonical(doc),
            trusted_sibling_sha256s=trusted_siblings,
            trusted_calibration=trusted_calibration)
    except (ValueError, TypeError) as exc:
        raise ScientificAdapterRefusal("scientific_validator_refusal") from None
    _require(stored == stored_projection, "stored_projection_mismatch")
    _require(frozenset(stored) == frozenset(_stored_keys()),
             "stored_inventory_mismatch")

    return {
        "candidate": D3_ADAPTER_CANDIDATE,
        "operational_effect": OPERATIONAL_EFFECT,
        "admission": admission_report.to_dict(),
        "scientific_response": {
            "stored_mapping": stored,
            "result_sha256": doc["result_sha256"],
            "wire_document": doc,
            "lime_status": lime_status,
            "scores": mapped_scores,
        },
        "record_selection": {"record_index": index, "complete_input": True},
        "missingness_separation": {
            "abstention_records": abstentions,
            "missingness_evidence_separate_from_observation": True,
            "imputed_values": False,
        },
        "observation_projection": {
            "fold_dispersion_observation_only": dispersion_observation_only,
            "note": (
                "OBSERVATION-SIDE producer fields (iqr, range) of the "
                "six-field fold dispersion: validated and preserved here, "
                "deliberately NOT part of the 37-key application scientific "
                "contract (which carries exactly min/max/mean/std)."),
        },
        "schema_differences_resolved": list(SCHEMA_DIFFERENCE_RESOLUTIONS),
        "governance": dict(GOVERNANCE_CONSTANTS),
        "evidence_note": (
            "ADAPTER OUTPUT IS NOT OPERATIONAL EVIDENCE. No inference ran here; "
            "persistence requires the separately authorized A3 activation/grant "
            "path and the atomic complete_success mechanism, unchanged."
        ),
    }


# --------------------------------------------------------------------------- #
# D3-R1/F01+F04 — read-only producer-shape compatibility verification.
# --------------------------------------------------------------------------- #

def verify_observation_compatibility(*, observation: Any) -> dict:
    """VERIFY-ONLY producer-shape compatibility of a candidate observation.

    Runs the full envelope/record schema enforcement (the same checks the
    mapping path applies) and reports the GENUINE derived binding material:
    the six-field dispersion validation + four-field contract projection, the
    derived LIME wire evidence (frozen-config-digest authenticated), the
    code-gated SHAP attestation basis and the verified fold-ensemble
    metadata. It NEVER returns a scientific response, never accepts a request
    and never reuses the observation as an application result; compatibility
    is a producer-shape property, not an application outcome. Raises
    ``ScientificAdapterRefusal`` on any schema deviation.
    """
    complete, abstentions = _validate_observation_envelope(observation)
    binding_mod = _execution_binding_module()
    ordered = list(observation["bundle"]["ordered_feature_names"])
    per_record: list[dict] = []
    for index, record in complete:
        fold_doc, dispersion_observation_only = _project_dispersion(
            record["uncertainty"].get("fold_calibrated_score_dispersion"))
        faithful, placeholder = binding_mod.shap_attestation_basis(
            record, observation)
        per_record.append({
            "record_index": index,
            "fold_dispersion_projected_to_contract": fold_doc,
            "fold_dispersion_observation_only": dispersion_observation_only,
            "fold_ensemble_count": binding_mod.verify_fold_metadata(record),
            "lime_wire_evidence_derived": binding_mod.derive_lime_wire_evidence(
                record, ordered_feature_names=ordered),
            "shap_attestation_derived": [faithful, placeholder],
            "shap_attestation_basis": (
                "CODE-GATED: the producer record gate in "
                "ai/diagnostic_inference.py only passes records whose "
                "explanation carries synthetic_placeholder=False and "
                "faithful_to_model_family=True; the frozen constants in "
                "ai/explainability.py construct exactly those values; both "
                "files are byte-identical since the approved execution "
                "commit."),
        })
    return {
        "candidate": D3_ADAPTER_CANDIDATE,
        "verification_only": True,
        "scientific_response_emitted": False,
        "operational_effect": OPERATIONAL_EFFECT,
        "record_classification": {
            "complete_input_indices": [index for index, _ in complete],
            "abstention_records": abstentions,
        },
        "per_complete_record": per_record,
        "binding_material_status": {
            "artifact_identity_and_sibling_digests": (
                "IN_OBSERVATION (producer-authenticated: 6/6 file digests; "
                "bundle pins equal the registry)"),
            "lime_configuration_and_holdout_evidence": (
                "DERIVED (frozen default LimeConfig digest recomputed and "
                "equal to the observation's authenticated config_sha256; "
                "holdout rows from the frozen code arithmetic; the run's own "
                "model_rows_scored cross-checked)"),
            "shap_model_family_attestation": (
                "DERIVED (code-gated; see per-record basis)"),
            "fold_ensemble_metadata": (
                "IN_OBSERVATION (producer-emitted; cross-checked)"),
            "calibration_metadata": {
                "status": "PENDING_OWNER_EXTRACTION",
                "required_from_extraction": [
                    "intercept", "slope", "input_link", "fit_scope",
                    "development_prevalence", "schema_version", "method",
                    "model_family", "status",
                    "fitted_strictly_out_of_fold", "calibration_json_sha256",
                ],
                "authenticated_pin": observation["bundle"][
                    "verified_artifact_hashes"]["calibration.json"],
                "verification": (
                    "d3_execution_binding.verify_extracted_calibration "
                    "(digest-bound + frozen schema + record identity "
                    "cross-check)"),
            },
            "execution_receipt": (
                "UNAVAILABLE_FOR_HISTORICAL_OBSERVATIONS (the mechanism "
                "postdates them; no original-model re-execution is "
                "authorized)"),
        },
        "mapping_preconditions": [
            "owner decision D3-ADMIT-1 ratified (educational admission)",
            "a real dispatch request bound to a locally verified stored "
            "snapshot (existing mechanism)",
            "an execution receipt emitted by the future educational "
            "execution wrapper for THIS exact envelope",
            "owner-extracted digest-authenticated calibration metadata",
        ],
        "historical_binding_limitations": list(
            binding_mod.HISTORICAL_BINDING_LIMITATIONS),
        "governance": dict(GOVERNANCE_CONSTANTS),
        "evidence_note": (
            "READ-ONLY COMPATIBILITY VERIFICATION. This report is not an "
            "application response and the observation is never reused as "
            "one; no inference ran here; ADAPTER OUTPUT IS NOT OPERATIONAL "
            "EVIDENCE."),
    }
