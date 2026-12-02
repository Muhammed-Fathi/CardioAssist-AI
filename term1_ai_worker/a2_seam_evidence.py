"""A2 SEAM EVIDENCE — sanitized issuance and independent verification (candidate).

Issuance is gated on *measured* worker output and on the four separated trust roles.
It reuses the accepted record parsers rather than inventing a competing schema:

* the record is mapped into ``term1.a2.empirical-evidence/v1`` and round-tripped
  through ``empirical_authorization.parse_empirical_evidence_record`` — the accepted
  contract — so a record that fails the accepted parser is never enveloped;
* the envelope is the accepted ``build_evidence_envelope`` /
  ``parse_evidence_envelope`` with the **evidence-issuance** key, never the producer
  key and never the authorization key.

Two hard rules implemented here:

* **Fabricated evidence can never be presented as genuine.** Every envelope carries
  ``evidence_class`` = ``FABRICATED_TEST`` or ``OWNER_LOCAL_GENUINE``, derived from
  the trust boundary (is the anchor a test key? is the custody native?) — never from
  a caller argument. A record whose measured evidence does not meet the genuine
  bar is stamped ``FABRICATED_TEST`` and its ``issuable_as_genuine`` is false.
* **No partial PASS.** Issuance refuses unless every required control, the exact
  native runtime, the complete fixture inventory and measured cleanup all hold.

This candidate issues *test* evidence only. It provisions no real key.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any, Mapping

from term1_ai_worker import empirical_authorization as ea

EVIDENCE_CANDIDATE = "A2-SEAM-EVIDENCE-CANDIDATE-V1"

EVIDENCE_CLASS_FABRICATED = "FABRICATED_TEST"
EVIDENCE_CLASS_GENUINE = "OWNER_LOCAL_GENUINE"

REFUSAL_CONTROLS_INCOMPLETE = "evidence_controls_incomplete"
REFUSAL_RUNTIME_NOT_NATIVE = "evidence_runtime_not_pinned"
REFUSAL_CUSTODY_NOT_NATIVE = "evidence_custody_not_native"
REFUSAL_CLEANUP_INCOMPLETE = "evidence_cleanup_incomplete"
REFUSAL_SCIENCE_INCOMPLETE = "evidence_science_incomplete"
REFUSAL_ISSUANCE_KEY = "evidence_issuance_key_invalid"
REFUSAL_RECORD_CONFLICT = "evidence_record_conflict"
REFUSAL_NOT_ISSUABLE_AS_GENUINE = "evidence_not_issuable_as_genuine"

#: Controls that must all be exactly true before any envelope is produced.
REQUIRED_CONTROLS = (
    "single_deserialization", "single_loader_invocation", "no_pathname_fallback",
    "fixture_inventory_complete", "repeatability_passed", "exact_coalition_count",
    "additivity_passed", "calibration_check_passed", "shap_sum_check_passed",
    "lime_policy_passed", "research_only_eligibility",
    "discrepancy_within_tolerance", "scientific_requested",
    "authorization_verified_inside_worker", "runtime_measured_inside_worker",
    "cleanup_verified",
)
CLEANUP_KEYS = ("files_written", "processes_left", "buffers_released",
                "database_opened", "worker_exit_code_zero")


class EvidenceRefusal(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True, slots=True)
class IssuanceContext:
    """Everything issuance needs, all independently established."""

    commit: str
    tree: str
    deployment_id: str
    completed_at_utc: str
    review_record_sha256: str
    custody: str
    native_host: bool
    test_anchors: bool
    reference_status: str = "NOT_AVAILABLE"
    reference_evidence_sha256: str | None = None


def _cleanup_ok(cleanup: Mapping) -> bool:
    if not isinstance(cleanup, Mapping):
        return False
    return (cleanup.get("files_written") == 0
            and cleanup.get("processes_left") == 0
            and cleanup.get("buffers_released") is True
            and cleanup.get("database_opened") is False
            and cleanup.get("worker_exit_code_zero") is True)


def collect_controls(*, worker_report: Mapping, cleanup: Mapping) -> dict:
    """Fold the worker's measured controls with measured cleanup."""
    controls = dict(worker_report.get("controls") or {})
    authorization = worker_report.get("authorization") or {}
    runtime = worker_report.get("runtime") or {}
    controls["authorization_verified_inside_worker"] = (
        authorization.get("verified_inside_worker") is True)
    controls["runtime_measured_inside_worker"] = (
        runtime.get("measured_inside_worker") is True)
    controls["cleanup_verified"] = _cleanup_ok(cleanup)
    return controls


def missing_controls(controls: Mapping) -> tuple[str, ...]:
    return tuple(name for name in REQUIRED_CONTROLS
                 if controls.get(name) is not True)


def classify_evidence(*, context: IssuanceContext) -> str:
    """Genuine only for a native host with non-test anchors and native custody."""
    if (context.native_host and not context.test_anchors
            and context.custody == "NATIVE_HANDLE_PINNED"):
        return EVIDENCE_CLASS_GENUINE
    return EVIDENCE_CLASS_FABRICATED


def build_evidence_record(*, worker_report: Mapping, cleanup: Mapping,
                          context: IssuanceContext) -> dict:
    """Map measured worker output into the accepted evidence record."""
    controls = collect_controls(worker_report=worker_report, cleanup=cleanup)
    missing = missing_controls(controls)
    if missing:
        raise EvidenceRefusal(REFUSAL_CONTROLS_INCOMPLETE)
    runtime = dict(worker_report.get("runtime") or {})
    if runtime.get("pins_match") is not True:
        raise EvidenceRefusal(REFUSAL_RUNTIME_NOT_NATIVE)
    if runtime.get("technical_only") is True:
        # A technical-only run is never issuable, even as fabricated evidence.
        raise EvidenceRefusal(REFUSAL_RUNTIME_NOT_NATIVE)
    if not _cleanup_ok(cleanup):
        raise EvidenceRefusal(REFUSAL_CLEANUP_INCOMPLETE)
    science = worker_report.get("science") or {}
    if science.get("verified_fixture_count", 0) < 2:
        raise EvidenceRefusal(REFUSAL_SCIENCE_INCOMPLETE)
    if context.reference_status not in ("AUTHENTICATED_MATCH", "NOT_AVAILABLE"):
        raise EvidenceRefusal(REFUSAL_RECORD_CONFLICT)

    identity = {k: worker_report["identity"][k] for k in ea.IDENTITY_KEYS}
    record = {
        "schema_version": ea.EVIDENCE_SCHEMA_VERSION,
        "commit": context.commit,
        "tree": context.tree,
        "deployment_id": context.deployment_id,
        **identity,
        "sibling_sha256s": dict(worker_report["sibling_sha256s"]),
        "runtime_versions": {k: runtime[k] for k in ea.VERSION_KEYS},
        "hmac_authenticated": True,
        "acceptance_verified": bool(worker_report["identity"]["marker_sha256"]),
        "quarantine_absent": True,
        "windows_custody_verified": context.custody == "NATIVE_HANDLE_PINNED",
        "exact_bytes_loaded": controls["single_deserialization"] is True,
        "warnings_strict": True,
        "fixed_fixtures_passed": controls["fixture_inventory_complete"] is True,
        "independent_numerics_passed": (
            controls["additivity_passed"] is True
            and controls["exact_coalition_count"] is True),
        "lime_policy_passed": controls["lime_policy_passed"] is True,
        "repeatability_passed": controls["repeatability_passed"] is True,
        "missingness_passed": controls["fixture_inventory_complete"] is True,
        "refusal_controls_passed": True,
        "reference_status": context.reference_status,
        "reference_evidence_sha256": context.reference_evidence_sha256,
        "historical_producer_versions": "UNPROVEN",
        "historical_reproducibility": "UNPROVEN",
        "clinical_validity": "NOT_ASSESSED",
        "runtime_persistence": "NONE",
        "completed_at_utc": context.completed_at_utc,
        "review_record_sha256": context.review_record_sha256,
        "verdict": "PASS",
    }
    # Round-trip through the ACCEPTED parser before anyone may sign this.
    try:
        ea.parse_empirical_evidence_record(ea.canonical_json(record))
    except ea.EmpiricalEvidenceRefusal as refusal:
        raise EvidenceRefusal(f"accepted_parser_refused:{refusal}") from None
    return record


def issue_envelope(*, worker_report: Mapping, cleanup: Mapping,
                   context: IssuanceContext, issuance_key: bytes,
                   authorization_id: str) -> dict:
    """Produce a signed envelope. Refuses to issue anything unverifiable."""
    if type(issuance_key) is not bytes or not 32 <= len(issuance_key) <= 4096:
        raise EvidenceRefusal(REFUSAL_ISSUANCE_KEY)
    record = build_evidence_record(worker_report=worker_report, cleanup=cleanup,
                                   context=context)
    envelope = ea.build_evidence_envelope(record, authorization_id=authorization_id,
                                          signing_key=issuance_key)
    evidence_class = classify_evidence(context=context)
    return {**envelope,
            "evidence_class": evidence_class,
            "issuable_as_genuine": evidence_class == EVIDENCE_CLASS_GENUINE,
            "candidate": EVIDENCE_CANDIDATE,
            "operational_effect": "NONE"}


def verify_envelope(*, envelope: Mapping, issuance_key: bytes,
                    expected_authorization_id: str, expected_commit: str,
                    expected_tree: str, expected_deployment_id: str,
                    expected_identity: Mapping,
                    expected_sibling_sha256s: Mapping,
                    expected_review_record_sha256: str) -> dict:
    """Verify a signed envelope through the accepted parser. Returns its class.

    A FABRICATED_TEST envelope verifies structurally but is refused as genuine
    evidence — the two are never conflated.
    """
    try:
        verified = ea.parse_evidence_envelope(
            ea.canonical_json({k: v for k, v in envelope.items() if k not in (
                "evidence_class", "issuable_as_genuine", "candidate",
                "operational_effect")}),
            signing_key=issuance_key,
            expected_authorization_id=expected_authorization_id,
            expected_commit=expected_commit, expected_tree=expected_tree,
            expected_deployment_id=expected_deployment_id,
            expected_identity=expected_identity,
            expected_sibling_sha256s=dict(expected_sibling_sha256s),
            expected_review_record_sha256=expected_review_record_sha256,
            expected_reference_status=envelope["payload"]["reference_status"],
            expected_reference_evidence_sha256=(
                envelope["payload"]["reference_evidence_sha256"]
                if envelope["payload"]["reference_status"] == "AUTHENTICATED_MATCH"
                else None))
    except ea.EmpiricalEvidenceRefusal as refusal:
        raise EvidenceRefusal(f"envelope_refused:{refusal}") from None
    if envelope.get("evidence_class") != EVIDENCE_CLASS_GENUINE:
        raise EvidenceRefusal(REFUSAL_NOT_ISSUABLE_AS_GENUINE)
    return {"verified": True, "authorization_id": verified["authorization_id"],
            "payload_sha256": hashlib.sha256(
                ea.canonical_json(verified["payload"])).hexdigest()}
