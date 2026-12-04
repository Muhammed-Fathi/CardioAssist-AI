"""D3-R1 — Execution-to-request binding + bounded authenticated binding material.

TEST-SIDE / EDUCATIONAL-CANDIDATE. NEVER imported by any operational path.

Companion to ``term1_ai_worker.d3_scientific_adapter`` (D3 checkpoint). This
module implements exactly two things the D3-R1 directive (F02, F03) requires:

F02 — the minimal execution-to-request binding
    ``build_execution_receipt`` is the EXECUTION-SIDE binder: in the future
    educational integration path the execution wrapper calls it inside the
    same trusted execution process that actually performs inference,
    immediately after the ratified runner returns, with the validated
    dispatch request and the emitted envelope. The receipt binds:
      * the exact normalized inputs (canonical digest of the request's
        validated panel values, in the bundle's ordered feature order),
      * the resulting scientific payload (digest of the exact envelope the
        execution emitted — the record payload the adapter later maps),
      * the snapshot digest, attempt and assessment binding (identity echo
        taken from the validated dispatch request at execution time),
      * the panel pins, the ratified scope id and the activation commit.
    ``verify_execution_receipt`` is the CONSUMER-SIDE chain check used by the
    adapter: envelope digest, input digest recomputed from the supplied
    request, identity echo, record index and panel pins must all bind.
    A caller assertion, or a hash constructed independently of the execution,
    is not accepted in place of any link of that chain.

    PROVENANCE BOUNDARY (stated honestly): a receipt is a digest binder, not
    an authority artifact. Nothing here introduces authority infrastructure
    and nothing here can cryptographically stop an actor with WRITE access to
    execution storage from reconstructing a consistent (receipt, request,
    envelope) triple. Provenance is a process boundary: the receipt must be
    emitted by the execution process and persisted WITH the envelope, and the
    completion path must read both from execution storage — the same trusted
    execution/snapshot mechanisms the application stack already uses. A
    historical envelope (the D2 owner run) predates this mechanism: no
    genuine receipt exists for it, the mapping path therefore refuses it, and
    D2 evidence can never become an operational application result this way.

F03 — bounded extraction of genuine additional binding material
    * ``derive_lime_wire_evidence``: the actual LIME configuration and holdout
      evidence, derived WITHOUT any model execution — the frozen default
      ``LimeConfig`` digest is recomputed from ``ai.lime_explainability`` and
      must equal the observation's authenticated ``config_sha256``; the
      holdout row count follows the frozen code's own arithmetic
      (``round(holdout_fraction * num_perturbations)`` with the registered
      clamps and conditions), cross-checked against the run's own emitted
      ``model_rows_scored``; ``top_k`` comes from the observation's quality
      block; ``model_prediction_at_instance`` is the record's calibrated
      log-odds (cross-checked by the adapter and the existing validator).
      ``ai/lime_explainability.py`` is byte-identical between the approved
      execution commit ``82822076397ffc186a2313755f4b7a3f19b56e23`` and this
      branch's HEAD, so the derivation is authenticated by commit lineage.
    * ``shap_attestation_basis``: the SHAP model-family attestation is
      code-gated, not caller-asserted — the shipped producer only passes a
      record when ``explanation.synthetic_placeholder is False`` and
      ``explanation.faithful_to_model_family is True`` (record gate in
      ``ai/diagnostic_inference.py``), and the frozen explainability
      implementation constructs attributions with exactly
      ``faithful_to_model_family=True, synthetic_placeholder=False``
      (``ai/explainability.py``). Both files are byte-identical since the
      approved execution commit; the derivation requires the producer
      authentication flags and the passed record, and derives (True, False).
    * ``verify_extracted_calibration``: the ONLY owner-only material. The
      authenticated ``calibration.json`` fields (intercept, slope,
      input_link, fit_scope, development_prevalence) are extracted by the
      owner with the single read-only PowerShell block provided in the D3-R1
      return; this verifier binds the extracted values to the digest the
      observation's producer-authenticated ``verified_artifact_hashes``
      already pins for ``calibration.json``, re-checks the frozen calibration
      schema/literals/bounds and the calibrator identity against the bound
      record (``intercept + slope * raw_log_odds == calibrated_log_odds``).
      Fabricated calibration values are never substituted: without the
      owner-extracted, digest-authenticated file the calibration link stays
      PENDING and no genuine mapping is claimed.
    * ``verify_fold_metadata``: the verified fold-ensemble metadata inside
      the observation's uncertainty block (ensemble count == family count,
      homogeneous family, per-fold calibrator flag, descriptive
      uncertainty semantics and non-validated flags) — producer-emitted,
      envelope-digest-bound, cross-checked here.

Sibling digests and artifact identity need no extraction at all: they are
already inside every producer envelope (``bundle.verified_artifact_hashes``
and the bundle pins), authenticated at execution by the producer's sha256
integrity and HMAC attestation checks, and the adapter binds them against
the registry and the caller-supplied binding.

No file I/O, no model loading, no inference and no network access happens in
this module. Every value it returns is derived from the supplied observation,
the supplied dispatch request, the owner-extracted calibration JSON, or
constants of the frozen repository code.
"""
from __future__ import annotations

import hashlib
import json
import math
from typing import Any, Final, Mapping

#: Receipt schema literal. Bumped only by an explicitly identified contract
#: change; nothing here is wired to any operational consumer.
RECEIPT_SCHEMA_VERSION: Final[str] = "cai.term1.d3_execution_receipt/v1"

#: Exact key inventory of an execution receipt (execution-side and
#: consumer-side agree on this set; a fragment or an extra is a refusal).
EXECUTION_RECEIPT_KEYS: Final[frozenset[str]] = frozenset({
    "schema_version",
    "scope_id",                # ratified diagnostic scope id at execution
    "activation_commit_sha",   # activation merge commit at execution
    "panel_id", "panel_contract_sha256", "ordered_feature_names",
    "normalized_inputs_sha256",  # digest of the exact normalized request inputs
    "envelope_sha256",           # digest of the exact emitted observation envelope
    "record_index",              # the complete-input record this receipt binds
    "assessment_id", "attempt_id", "snapshot_id", "generation",
    "snapshot_sha256",           # application binding echo from the validated
                                 # dispatch request, taken at execution time
})

#: Identity fields echoed from the validated dispatch request into the receipt.
RECEIPT_IDENTITY_ECHO_FIELDS: Final[tuple[str, ...]] = (
    "assessment_id", "attempt_id", "snapshot_id", "generation", "snapshot_sha256",
)

#: Why a HISTORICAL (pre-mechanism) envelope such as the D2 owner run can
#: never complete a genuine mapping. Carried into compatibility reports so the
#: limitation is data, not prose.
HISTORICAL_BINDING_LIMITATIONS: Final[tuple[str, ...]] = (
    "NO_EXECUTION_RECEITABLE: the envelope predates the execution-receipt "
    "mechanism; no genuine receipt exists and re-running the original model "
    "is not authorized by the D3-R1 directive.",
    "NO_DISPATCH_REQUEST: the historical offline run was not driven by an "
    "application dispatch request; any request supplied later is a fabricated "
    "or unrelated binding context, never proven execution material.",
    "CALIBRATION_EXTRACTION_PENDING: the authenticated calibration.json "
    "metadata is owner-only material; until the single read-only extraction "
    "is provided and digest-verified, the calibration link stays PENDING and "
    "no fabricated values may substitute.",
    "OWNER_DECISION_D3_ADMIT_1_PENDING: educational activation requires the "
    "owner decision D3-ADMIT-1; nothing in this module issues or assumes it.",
)


class ExecutionBindingRefusal(Exception):
    """Fail-closed refusal with a stable code. Never a success conversion."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _require(condition: Any, code: str) -> None:
    if not condition:
        raise ExecutionBindingRefusal(code)


def _finite(x: Any) -> float:
    _require(type(x) in (int, float) and math.isfinite(x), "nonfinite_number")
    return float(x)


def _canonical(obj: Any) -> bytes:
    """Deterministic canonical bytes for receipt digests (self-contained; the
    receipt is a D3 candidate artifact, not a wire-contract document).

    A non-finite envelope refuses with a stable code instead of leaking a raw
    serialization error."""
    try:
        return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (ValueError, TypeError) as exc:
        raise ExecutionBindingRefusal("nonfinite_envelope") from exc


def _sha256_hex(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


# --------------------------------------------------------------------------- #
# F02 — normalized inputs and the execution receipt.
# --------------------------------------------------------------------------- #

def normalized_inputs_digest(inputs: Mapping, ordered_feature_names: Any) -> str:
    """Digest of the EXACT normalized panel inputs.

    ``inputs`` must carry every ordered feature exactly once with a non-None
    value (a missing optional field is not a complete-input execution); the
    digest is over the canonical JSON of {field: value} in panel order with
    JSON-native values, so the execution side and the consumer side compute
    the identical digest from the identical validated values.
    """
    _require(type(ordered_feature_names) is list and ordered_feature_names,
             "receipt_ordered_features_invalid")
    _require(type(inputs) is dict, "receipt_inputs_invalid")
    normalized: dict[str, Any] = {}
    for name in ordered_feature_names:
        _require(name in inputs and inputs[name] is not None,
                 "receipt_inputs_incomplete")
        value = inputs[name]
        _require(type(value) in (int, float, str) and not isinstance(value, bool),
                 "receipt_inputs_invalid")
        normalized[name] = value
    _require(frozenset(inputs) == frozenset(ordered_feature_names),
             "receipt_inputs_invalid")
    return _sha256_hex(_canonical(normalized))


def envelope_digest(observation: Mapping) -> str:
    """Digest of the exact emitted observation envelope."""
    _require(type(observation) is dict, "observation_not_a_mapping")
    return _sha256_hex(_canonical(observation))


def build_execution_receipt(*, observation: Mapping, record_index: int,
                            dispatch_request: Mapping) -> dict:
    """EXECUTION-SIDE binder — call inside the trusted execution process.

    The future educational integration wrapper calls this immediately after
    the ratified runner returns, with the validated dispatch request and the
    emitted envelope, and persists the receipt WITH the envelope in execution
    storage. This pure function performs no I/O and runs no inference; it is
    the binding shape, and the process context is what makes it genuine.
    """
    _require(type(observation) is dict and type(dispatch_request) is dict,
             "receipt_material_invalid")
    scope = observation.get("scope")
    bundle = observation.get("bundle")
    _require(type(scope) is dict and type(bundle) is dict, "receipt_material_invalid")
    ordered = bundle.get("ordered_feature_names")
    inputs = dispatch_request.get("inputs")
    normalized = normalized_inputs_digest(inputs or {}, ordered)
    receipt = {
        "schema_version": RECEIPT_SCHEMA_VERSION,
        "scope_id": scope.get("scope_id"),
        "activation_commit_sha": scope.get("activation_merge_commit_sha"),
        "panel_id": bundle.get("panel_id"),
        "panel_contract_sha256": bundle.get("panel_contract_sha256"),
        "ordered_feature_names": list(ordered) if type(ordered) is list else ordered,
        "normalized_inputs_sha256": normalized,
        "envelope_sha256": envelope_digest(observation),
        "record_index": record_index,
    }
    for field in RECEIPT_IDENTITY_ECHO_FIELDS:
        _require(field in dispatch_request, "receipt_request_invalid")
        receipt[field] = dispatch_request[field]
    _require(type(record_index) is int, "receipt_record_index_invalid")
    return receipt


def verify_execution_receipt(receipt: Any, *, observation: Mapping,
                             dispatch_request: Mapping, record_index: int) -> dict:
    """CONSUMER-SIDE chain verification used by the adapter.

    Verifies the FULL chain: receipt shape, scope/activation binding against
    the envelope, panel pins against the envelope, the envelope digest against
    the exact observation supplied, the record index against the selected
    record, the normalized-input digest recomputed from the supplied request's
    validated inputs, and the identity echo (assessment/attempt/snapshot/
    generation/snapshot digest) against the supplied request. Any break is a
    refusal; nothing is defaulted or reconstructed.
    """
    _require(type(receipt) is dict, "execution_receipt_invalid")
    _require(frozenset(receipt) == EXECUTION_RECEIPT_KEYS, "execution_receipt_invalid")
    _require(receipt["schema_version"] == RECEIPT_SCHEMA_VERSION,
             "execution_receipt_invalid")
    _require(type(receipt["record_index"]) is int, "execution_receipt_invalid")
    _require(type(receipt["ordered_feature_names"]) is list,
             "execution_receipt_invalid")

    scope = observation.get("scope") if type(observation) is dict else None
    bundle = observation.get("bundle") if type(observation) is dict else None
    _require(type(scope) is dict and type(bundle) is dict,
             "execution_receipt_invalid")
    _require(receipt["scope_id"] == scope.get("scope_id")
             and receipt["activation_commit_sha"]
             == scope.get("activation_merge_commit_sha"),
             "execution_receipt_scope_mismatch")
    _require(receipt["panel_id"] == bundle.get("panel_id")
             and receipt["panel_contract_sha256"]
             == bundle.get("panel_contract_sha256")
             and receipt["ordered_feature_names"]
             == list(bundle.get("ordered_feature_names") or []),
             "execution_receipt_panel_mismatch")
    _require(receipt["envelope_sha256"] == envelope_digest(observation),
             "execution_receipt_envelope_mismatch")
    _require(receipt["record_index"] == record_index,
             "execution_receipt_record_mismatch")

    ordered = bundle["ordered_feature_names"]
    inputs = dispatch_request.get("inputs") if type(dispatch_request) is dict else None
    _require(normalized_inputs_digest(inputs or {}, ordered)
             == receipt["normalized_inputs_sha256"],
             "execution_receipt_input_mismatch")

    for field in RECEIPT_IDENTITY_ECHO_FIELDS:
        _require(field in dispatch_request
                 and type(dispatch_request[field]) is type(receipt[field])
                 and dispatch_request[field] == receipt[field],
                 "execution_receipt_identity_mismatch")
    return dict(receipt)


# --------------------------------------------------------------------------- #
# F03 — genuine derived binding material (no execution, no fabrication).
# --------------------------------------------------------------------------- #

def derive_lime_wire_evidence(record: Mapping, *,
                              ordered_feature_names: list) -> dict:
    """Derive the four wire LIME-evidence fields from the bound envelope.

    Authentication chain: the frozen default ``LimeConfig`` digest is
    recomputed from ``ai.lime_explainability`` and must equal the
    observation's ``config_sha256``; the registered stability seeds must match
    both frozen constants; ``top_k`` must agree between the quality summary
    and the quality policy; the holdout row count follows the frozen code's
    arithmetic and must be consistent with the run's own emitted
    ``model_rows_scored`` and ``holdout_weighted_r2``; and
    ``model_prediction_at_instance`` is the record's calibrated log-odds
    (the adapter's own pre-check and the existing validator's certified gate
    re-enforce the link). Any deviation is a refusal — never a default.
    """
    from ai.lime_explainability import DEFAULT_LIME_STABILITY_SEEDS, LimeConfig

    _require(type(record) is dict, "lime_record_invalid")
    lime = record.get("lime")
    _require(type(lime) is dict, "lime_block_invalid")
    scores = record.get("scores")
    _require(type(scores) is dict, "scores_block_invalid")

    config = LimeConfig()
    config_dict = config.to_json_dict()
    _require(lime.get("config_sha256") == config.config_sha256,
             "lime_config_not_frozen_default")

    seeds = lime.get("seeds")
    _require(list(seeds or []) == list(DEFAULT_LIME_STABILITY_SEEDS),
             "lime_config_seed_mismatch")
    quality = lime.get("quality")
    _require(type(quality) is dict, "lime_quality_block_missing")
    _require(list(quality.get("stability_seeds") or [])
             == list(DEFAULT_LIME_STABILITY_SEEDS),
             "lime_config_seed_mismatch")

    summary = quality.get("stability_summary")
    policy = quality.get("policy")
    _require(type(summary) is dict and type(policy) is dict,
             "lime_top_k_inconsistent")
    top_k = summary.get("top_k")
    _require(type(top_k) is int and top_k == policy.get("top_k"),
             "lime_top_k_inconsistent")

    fidelity = lime.get("fidelity")
    _require(type(fidelity) is dict, "lime_fidelity_block_invalid")
    n_rows = int(config_dict["num_perturbations"])
    min_holdout = int(config_dict["min_holdout_rows"])
    n_holdout = max(min(min_holdout, n_rows - 1),
                    int(round(float(config_dict["holdout_fraction"]) * n_rows)))
    holdout_diagnostic_ok = (
        config_dict["with_holdout_diagnostic"] is True
        and n_holdout >= min_holdout
        and (n_rows - n_holdout) >= len(ordered_feature_names) + min_holdout
    )
    holdout_rows = n_holdout if holdout_diagnostic_ok else 0
    rows_scored = fidelity.get("model_rows_scored")
    expected_rows = n_rows + (1 if config_dict["include_instance_row"] else 0)
    _require(type(rows_scored) in (int, float) and math.isfinite(rows_scored)
             and int(rows_scored) == expected_rows,
             "lime_rows_scored_inconsistent")
    holdout_r2 = fidelity.get("holdout_weighted_r2")
    if holdout_rows == 0:
        _require(holdout_r2 is None, "lime_holdout_evidence_inconsistent")
    else:
        _require(holdout_r2 is not None and math.isfinite(float(holdout_r2)),
                 "lime_holdout_evidence_inconsistent")
        _require(0 <= holdout_rows < n_rows, "lime_holdout_evidence_inconsistent")

    model_at_instance = _finite(scores.get("calibrated_log_odds"))
    return {
        "model_prediction_at_instance": model_at_instance,
        "holdout_rows": holdout_rows,
        "top_k": top_k,
        "num_perturbations": n_rows,
    }


def shap_attestation_basis(record: Mapping, observation: Mapping) -> tuple:
    """Derive (faithful_to_model_family, synthetic_placeholder) = (True, False).

    The attestation is code-gated, not caller-asserted: the shipped producer
    record gate (``ai/diagnostic_inference.py``) only passes a record when the
    explanation carries ``synthetic_placeholder is False`` and
    ``faithful_to_model_family is True``, and the frozen explainability
    implementation (``ai/explainability.py``) constructs exactly those values
    for the accepted l2_logistic_regression family. Both files are
    byte-identical between the approved execution commit and this branch's
    HEAD. Derivation additionally requires the producer authentication flags
    and the passed, synthetic-confirmed record inside the bound envelope.
    """
    _require(type(record) is dict and type(observation) is dict,
             "shap_attestation_not_derivable")
    bundle = observation.get("bundle")
    _require(type(bundle) is dict, "shap_attestation_not_derivable")
    _require(bundle.get("producer_authenticated") is True
             and bundle.get("post_run_acceptance_verified") is True
             and bundle.get("quarantine_marker_absent") is True
             and bundle.get("selected_model_family") == "l2_logistic_regression",
             "shap_attestation_not_derivable")
    _require(record.get("synthetic_input_confirmed") is True
             and record.get("all_exact_checks_passed") is True,
             "shap_attestation_not_derivable")
    shap = record.get("shap")
    _require(type(shap) is dict and shap.get("passed") is True
             and shap.get("method") == "linear_shap_interventional",
             "shap_attestation_not_derivable")
    return (True, False)


def verify_extracted_calibration(extracted: Any, observation: Mapping,
                                 record: Mapping) -> dict:
    """Bind owner-extracted calibration metadata to the authenticated artifact.

    ``extracted`` is the JSON produced by the single read-only PowerShell
    extraction block (five calibration.json fields plus schema literals and
    the file's SHA256). The digest MUST equal the digest the producer
    authenticated inside the bound envelope for ``calibration.json``; the
    frozen schema/version/method/family/status/literal checks are re-run; and
    the calibrator identity is cross-checked against the record itself. The
    returned dict is exactly the adapter binding's ``trusted_calibration``
    key inventory. Without genuine extraction material this function is never
    called — the link stays PENDING and nothing is fabricated.
    """
    from ai.calibration import (CALIBRATION_SCHEMA_VERSION, VALID_FIT_SCOPES,
                                VALID_INPUT_LINKS)

    _require(type(extracted) is dict, "calibration_extraction_invalid")
    _require(type(observation) is dict and type(record) is dict,
             "calibration_extraction_invalid")
    hashes = observation["bundle"].get("verified_artifact_hashes")
    _require(type(hashes) is dict
             and "calibration.json" in hashes, "calibration_digest_mismatch")
    _require(extracted.get("calibration_json_sha256")
             == hashes["calibration.json"], "calibration_digest_mismatch")
    _require(extracted.get("schema_version") == CALIBRATION_SCHEMA_VERSION,
             "calibration_schema_mismatch")
    _require(extracted.get("method") == "oof_monotone_platt_logistic"
             and extracted.get("model_family") == "l2_logistic_regression"
             and extracted.get("status") == "FITTED_OOF_MONOTONE_LOGISTIC"
             and extracted.get("fitted_strictly_out_of_fold") is True,
             "calibration_fields_mismatch")
    _require(extracted.get("input_link") == "exact_raw_log_odds"
             and extracted.get("input_link") in VALID_INPUT_LINKS
             and extracted.get("fit_scope") == "FULL_DEVELOPMENT_OOF_FINAL"
             and extracted.get("fit_scope") in VALID_FIT_SCOPES,
             "calibration_fields_mismatch")
    intercept = _finite(extracted.get("intercept"))
    slope = _finite(extracted.get("slope"))
    prevalence = _finite(extracted.get("development_prevalence"))
    _require(slope >= 0.0 and 0.0 < prevalence < 1.0,
             "calibration_fields_mismatch")

    scores = record.get("scores")
    _require(type(scores) is dict, "scores_block_invalid")
    raw_log = _finite(scores.get("raw_model_log_odds"))
    cal_log = _finite(scores.get("calibrated_log_odds"))
    _require(abs(intercept + slope * raw_log - cal_log) <= 1e-9,
             "calibration_identity_inconsistent")
    return {
        "intercept": intercept,
        "slope": slope,
        "input_link": extracted["input_link"],
        "fit_scope": extracted["fit_scope"],
        "development_prevalence": prevalence,
    }


def verify_fold_metadata(record: Mapping) -> int:
    """Cross-check the verified fold-ensemble metadata; return the count."""
    _require(type(record) is dict, "fold_metadata_inconsistent")
    uncertainty = record.get("uncertainty")
    _require(type(uncertainty) is dict, "fold_metadata_inconsistent")
    count = uncertainty.get("fold_ensemble_count")
    families = uncertainty.get("fold_model_families")
    _require(type(count) is int and count >= 1, "fold_metadata_inconsistent")
    _require(type(families) is list and len(families) == count,
             "fold_metadata_inconsistent")
    _require(uncertainty.get("homogeneous_model_family") is True
             and all(f == families[0] for f in families),
             "fold_metadata_inconsistent")
    _require(uncertainty.get("each_fold_calibrated_by_own_training_fold_calibrator")
             is True, "fold_metadata_inconsistent")
    _require(uncertainty.get("uncertainty_semantics")
             == "DESCRIPTIVE_OUTER_FOLD_DISPERSION_NOT_VALIDATED_UNCERTAINTY"
             and uncertainty.get("validated_epistemic_uncertainty") is False
             and uncertainty.get("validated_patient_specific_interval") is False
             and uncertainty.get("action_threshold_validated") is False,
             "fold_metadata_inconsistent")
    return count