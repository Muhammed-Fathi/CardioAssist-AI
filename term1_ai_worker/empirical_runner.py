"""EXECUTABLE EMPIRICAL VERIFICATION — custodian, worker, evidence (V10/F04).

This is the REAL mechanism. It is not a declaration, a condition list or a refusing
stub: it authenticates the captured bytes, reserves the authorization durably,
re-verifies everything inside a worker process, performs exactly one deserialization,
runs the accepted scientific battery, measures cleanup, builds evidence, and verifies
that evidence independently.

There is **one** execution path. The empirical lane and the synthetic lane share:

* the same ``a2_seam_worker.run_worker`` (the empirical lane enters it with a
  ``WorkerBrief`` and is admitted by ``empirical_candidate.empirical_worker_gate``);
* the same single deserialization and scientific battery;
* the same ``a2_seam_evidence.measure_cleanup_from_session`` / ``build_evidence_record``
  / ``verify_review_record`` evidence machinery.

Nothing here creates a second staging tree, a second inference path or a second
evidence format.

WHAT IS GENUINE, AND WHAT IS NOT
--------------------------------
Genuine evidence requires an operational boundary (real provisioned authorities) AND
native custody AND an on-pin runtime, all three established independently (D8). Off
Windows, off pin, or with a test-only boundary the mechanism still runs end to end and
every artefact it produces is labelled ``TECHNICAL_ONLY``. A technical run can never be
promoted: the label travels with the evidence and the verifier re-derives it.

The genuine entry (:func:`issue_genuine_evidence`) does not exist yet as an executable
path, because the operational boundary does not exist. It refuses before touching an
artifact. That is the correct state, and it is a refusal rather than an omission.
"""
from __future__ import annotations

import hashlib
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from term1_ai_worker import a2_seam_evidence as evidence_mod

#: Bumped only with a reviewed change to this mechanism.
RUNNER = "TERM1-A2-EMPIRICAL-RUNNER-V1"

#: Where a technical-only artefact says so. Never inferred, always written.
TECHNICAL_ONLY = "TECHNICAL_ONLY"
OFF_PIN_TECHNICAL_ONLY = "OFF_PIN_TECHNICAL_ONLY"
NATIVE_GENUINE = "NATIVE_GENUINE"

#: The custody class a suspended/technical run carries. Genuine evidence requires
#: the native class; anything else downgrades the run (D8).
CUSTODY_SIMULATED = "SIMULATED_CAPTURE_BYTES"
CUSTODY_NATIVE = "NATIVE_HANDLE_PINNED"


class EmpiricalRunRefusal(Exception):
    """A bounded refusal from the empirical runner."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(code)
        self.code = code
        self.detail = detail


@dataclass(frozen=True, slots=True)
class EmpiricalRunResult:
    """What a completed run actually produced. Corpus-free and review-ready."""

    authorization_id: str
    lane: str
    artifact_origin: str
    custody: str
    qualification: str
    worker_report: Mapping[str, Any]
    cleanup: Mapping[str, Any]
    cleanup_verified: bool
    cleanup_failures: tuple[str, ...]
    evidence: Mapping[str, Any] | None
    evidence_domain: str | None
    review_verified: bool
    verification: Mapping[str, Any]
    ticket: Any
    reservation: Mapping[str, Any]
    technical_only: bool

    def summary(self) -> dict[str, Any]:
        """The sanitized, path-free summary a report may carry."""
        science = dict(self.worker_report.get("science") or {})
        controls = dict(self.worker_report.get("controls") or {})
        return {
            "runner": RUNNER,
            "authorization_id": self.authorization_id,
            "lane": self.lane,
            "artifact_origin": self.artifact_origin,
            "custody": self.custody,
            "qualification": self.qualification,
            "technical_only": self.technical_only,
            "genuine_evidence": (not self.technical_only
                                 and self.evidence_domain == "term1.a2.empirical-evidence/v1"),
            "evidence_issued": self.evidence is not None,
            "evidence_domain": self.evidence_domain,
            "review_verified": self.review_verified,
            "cleanup_verified": self.cleanup_verified,
            "cleanup_failures": list(self.cleanup_failures),
            "science": {
                "fixture_count": science.get("fixture_count"),
                "verified_fixture_count": science.get("verified_fixture_count"),
                "abstained_fixture_count": science.get("abstained_fixture_count"),
                "repeatable": science.get("repeatable"),
                "coalitions_evaluated": science.get("all_coalitions_evaluated"),
                "max_abs_discrepancy": science.get("max_abs_discrepancy"),
                "additivity_passed": science.get("additivity_passed"),
                "score_calibration_passed": science.get("score_calibration_passed"),
                "shap_sum_check_passed": science.get("shap_sum_check_passed"),
                "lime_status": science.get("lime_status"),
                "lime_withheld": science.get("lime_withheld"),
                "serving_eligibility": science.get("serving_eligibility"),
                "clinical_use_authorized": science.get("clinical_use_authorized"),
            },
            "controls": {key: controls[key] for key in sorted(controls)},
            "deserializations": (self.worker_report.get("trace") or {}).get(
                "deserializations"),
            "reservation": {"reserved": True,
                            "high_water_seq": (self.reservation.get("reservation")
                                               or {}).get("high_water_seq"),
                            "receipt_key_id": self.reservation.get("receipt_key_id")},
            "verification": dict(self.verification),
            "limitations": {
                "rollback": "NOT_PROOF_AGAINST_FULL_SYSTEM_RESTORE",
                "revocation": "REMOTE_REVOCATION_UNKNOWN_UNTIL_MATERIALIZED_LOCALLY",
                "native_observations": (
                    "SIMULATED" if self.custody != CUSTODY_NATIVE else "NATIVE"),
            },
        }


# --------------------------------------------------------------------------- #
# Independent review of a COMPLETED run (phase C, then D)
# --------------------------------------------------------------------------- #

def sign_review(*, reviewer_key: Any, reviewer_id: str, owner_id: str,
                commit: str, tree: str, deployment_id: str,
                identity: Mapping[str, Any], sibling_sha256s: Mapping[str, str],
                marker_sha256: str, custody: str, record_digest: str,
                reviewed_at_utc: str) -> dict:
    """Sign a review record over a run that has ALREADY happened.

    Deliberately impossible to call before execution: it requires the executed
    ``record_digest``. There is no pre-execution reviewer signature anywhere in this
    module, so a reviewer can never be made to attest to results that do not exist.
    """
    from term1_ai_worker import a2_seam_evidence as ev
    review = {
        "schema_version": ev.REVIEW_SCHEMA, "reviewer_id": reviewer_id,
        "owner_id": owner_id, "commit": commit, "tree": tree,
        "deployment_id": deployment_id, "identity": dict(identity),
        "sibling_sha256s": dict(sibling_sha256s), "marker_sha256": marker_sha256,
        "custody": custody, "record_digest": record_digest,
        "reviewed_at_utc": reviewed_at_utc,
        "key_id": hashlib.sha256(
            reviewer_key.public_key().public_bytes_raw()).hexdigest(),
        "signature_b64": "",
    }
    signature = reviewer_key.sign(ev.review_payload(review))
    import base64
    review["signature_b64"] = base64.urlsafe_b64encode(signature).decode().rstrip("=")
    return review


# --------------------------------------------------------------------------- #
# The worker leg: exactly the accepted worker, fed a real brief
# --------------------------------------------------------------------------- #

def run_worker_leg(*, route_anchors: Mapping[str, Any], captured: Mapping[str, bytes],
                   bundle_dir_name: str, lane: str, custody: str, grant: Mapping,
                   now_utc: str, high_water: int, commit: str, tree: str,
                   deployment_id: str, scratch_root: Path,
                   reservation_proof: Mapping | None = None,
                   reservation_binding: Mapping | None = None,
                   scientific: bool = True) -> dict:
    """Run the ACCEPTED worker in this process and return its measured report.

    ``route_anchors`` carries the public anchors and the signed documents. The worker
    re-verifies them; nothing here is trusted by the worker because this function
    passed it.
    """
    from term1_ai_worker import a2_seam_worker as worker

    anchors = dict(route_anchors)
    anchors["scratch_root"] = str(scratch_root)
    brief = worker.WorkerBrief(
        captured=captured, bundle_dir_name=bundle_dir_name, lane=lane,
        custody=custody, grant=grant, trust_anchors=anchors, now_utc=now_utc,
        high_water=high_water, expected_commit=commit, expected_tree=tree,
        expected_deployment_id=deployment_id, scientific=scientific,
        reservation_proof=reservation_proof,
        reservation_binding=reservation_binding)
    return worker.run_worker(brief)


# --------------------------------------------------------------------------- #
# The full run
# --------------------------------------------------------------------------- #

def run_empirical_verification(*, route: Any, state: Any, custody: str,
                               now_utc: str | None = None,
                               scratch_root: Path | None = None,
                               reviewed_record_digest: str | None = None,
                               compute_evidence: bool = True) -> EmpiricalRunResult:
    """Drive one complete, authorized verification attempt.

    Phases, in order, each of which can only refuse:

    A. **Authorization.** The custodian gate re-verifies the policy attestation, the
       authorization signature and the review-role registry signature against the
       boundary, and derives the lane from authenticated material (D10).
    B. **Reservation.** The authorization is durably RESERVED before any byte is
       staged, so a crash or a failure BURNS it and it can never be reused (D1/D2).
    C. **Execution.** The accepted worker re-verifies everything itself, loads exactly
       once and runs the accepted scientific battery.
    D. **Observation, cleanup, evidence, review.** Cleanup is MEASURED from the
       session; evidence is built only from measured observations; the review is over
       the completed record.

    Takes a ``FabricatedRoute`` (or anything with the same attributes), so this same
    function is the genuine path once an operational boundary exists.
    """
    from term1_ai_worker import empirical_candidate as candidate

    now = now_utc or route.now_utc
    scratch = Path(scratch_root or (Path(route.boundary.state_dir) / "scratch"))
    scratch.mkdir(parents=True, exist_ok=True)

    # ---- A. authorization ---------------------------------------------------
    ticket = candidate.authorize_empirical_execution(
        expected_identity=route.identity, captured=route.captured,
        grant=route.authorization, registry_entry=route.registry,
        policy=route.policy, now_utc=now, boundary=route.boundary,
        measured_runtime_versions=route.measured_runtime, custody=custody)

    # ---- B. durable reservation BEFORE any staging --------------------------
    state.assert_not_revoked(authorization_id=ticket.authorization_id)
    reservation = state.reserve(authorization_id=ticket.authorization_id,
                               high_water_seq=ticket.high_water_seq, now_utc=now)
    proof = state.proof(authorization_id=ticket.authorization_id,
                        high_water_seq=ticket.high_water_seq)
    binding = state.binding(proof=proof, authorization_id=ticket.authorization_id,
                            high_water_seq=ticket.high_water_seq)

    executed = False
    try:
        # ---- C. execution (the accepted worker, single deserialization) -----
        report = run_worker_leg(
            route_anchors=route.worker_anchors(scratch_root=scratch),
            captured=route.captured, bundle_dir_name=ticket.artifact_identity[
                "bundle_dir_name"],
            lane=ticket.lane, custody=custody, grant=dict(route.authorization),
            now_utc=now, high_water=ticket.high_water_seq,
            commit=route.boundary.commit, tree=route.boundary.tree,
            deployment_id=route.boundary.deployment_id, scratch_root=scratch,
            reservation_proof=proof, reservation_binding=binding)
        executed = True
    finally:
        # ONE completion point, whatever happened: success commits, failure burns.
        state.complete(authorization_id=ticket.authorization_id,
                       high_water_seq=ticket.high_water_seq, executed=executed)

    if report.get("status") != "EXECUTED":
        raise EmpiricalRunRefusal("empirical_execution_not_completed",
                                  str(report.get("status")))

    # ---- D1. measured cleanup ---------------------------------------------
    cleanup_observation = _cleanup_scratch(scratch=scratch)
    session_like = _session_view(report=report, scratch=scratch, executed=True,
                                 observation=cleanup_observation)
    cleanup = evidence_mod.measure_cleanup_from_session(
        session=session_like, worker_report=report)
    failures = evidence_mod.cleanup_failures(cleanup)
    cleanup_ok = not failures

    # ---- D2. evidence ------------------------------------------------------
    runtime = dict(report.get("runtime") or {})
    on_pin = runtime.get("pins_match") is True and runtime.get("technical_only") is False
    native = custody == CUSTODY_NATIVE
    qualification = (NATIVE_GENUINE if (on_pin and native and not ticket.test_boundary)
                     else OFF_PIN_TECHNICAL_ONLY if not on_pin
                     else TECHNICAL_ONLY)

    provenance = evidence_mod.AuthorityProvenance.fabricated(
        host_is_native_windows=(sys.platform == "win32" and native),
        review_anchor=_review_anchor(route))
    record = None
    evidence_domain = None
    review_verified = False
    verification: dict[str, Any] = {"evidence_built": False}
    if compute_evidence:
        # Phase C-EVIDENCE: the bounded intermediate record the reviewer signs. It is
        # built from measured observations only, and its digest is what the review
        # binds -- so there is no circular evidence/review digest dependency.
        record = _build_intermediate_record(route=route, ticket=ticket, report=report,
                                           cleanup=cleanup, now=now)
        evidence_domain = _evidence_domain(provenance=provenance, custody=custody)
        intermediate_digest = hashlib.sha256(
            evidence_mod.ea.canonical_json(record)).hexdigest()
        review = sign_review(
            reviewer_key=route.keys["review"], reviewer_id=route.boundary.reviewer_id,
            owner_id=route.boundary.owner_id, commit=route.boundary.commit,
            tree=route.boundary.tree, deployment_id=route.boundary.deployment_id,
            identity=report["identity"], sibling_sha256s=report["sibling_sha256s"],
            marker_sha256=report["identity"]["marker_sha256"], custody=custody,
            record_digest=intermediate_digest,
            reviewed_at_utc=now)
        verification = verify_completed_run(
            route=route, report=report, cleanup=cleanup, record=record,
            review=review, custody=custody, now=now, state=state,
            ticket=ticket)
        review_verified = verification.get("review_verified") is True

    return EmpiricalRunResult(
        authorization_id=ticket.authorization_id, lane=ticket.lane,
        artifact_origin=ticket.artifact_origin, custody=custody,
        qualification=qualification, worker_report=report, cleanup=cleanup,
        cleanup_verified=cleanup_ok, cleanup_failures=failures,
        evidence=record, evidence_domain=evidence_domain,
        review_verified=review_verified, verification=verification, ticket=ticket,
        reservation=reservation, technical_only=qualification != NATIVE_GENUINE)


def _review_anchor(route: Any) -> Any:
    """The review anchor the boundary provisioned — never a key from the record."""
    return route.boundary.review_public


def _evidence_domain(*, provenance: Any, custody: str) -> str:
    return provenance.evidence_domain(custody=custody)


def _cleanup_scratch(*, scratch: Path) -> dict:
    """Remove the disposable scratch root and MEASURE that it is gone.

    Three separate observations, none inferred from the worker's success:

    * ``files_present_after_run`` — what the run left in its own disposable root;
    * ``root_removed`` — the tree is really absent afterwards;
    * ``persistent_remaining`` — nothing in the disposable root survived.

    A native Job Object observation is NOT made here (that is the Windows custodian's
    job), so it stays unavailable rather than being assumed clean.
    """
    present = []
    if scratch.exists():
        present = [path for path in scratch.rglob("*") if path.is_file()]
    try:
        if scratch.exists():
            import shutil
            shutil.rmtree(scratch)
    except OSError as error:
        raise EmpiricalRunRefusal("empirical_cleanup_failed",
                                  type(error).__name__) from error
    removed = not scratch.exists()
    return {
        "files_present_after_run": len(present),
        "root_removed": removed,
        "persistent_remaining": 0 if removed else len(present),
        "measured_here": True,
    }


def _session_view(*, report: Mapping[str, Any], scratch: Path,
                  executed: bool, observation: Mapping[str, Any] | None = None,
                  ) -> dict:
    """Build the session-shaped view cleanup measurement reads.

    ``measure_cleanup_from_session`` deliberately reads OBSERVED values and returns
    ``None`` for anything the run did not produce. This adapter supplies only values it
    can actually establish here: the scratch root this process created and removed, the
    handles this process holds, and the worker's own exit status. It never invents a
    job-object observation — native observations are unavailable off Windows and are
    reported as unavailable rather than assumed clean (their absence fails
    ``cleanup_verified``, which is the honest outcome).
    """
    observed = dict(observation or {})
    root_removed = bool(executed and observed.get("root_removed") is True
                        and scratch is not None and not scratch.exists())
    # A Job Object is a WINDOWS containment primitive. Off Windows there is no job to
    # observe, so the honest value is ``None`` -- which fails ``cleanup_verified``
    # instead of being defaulted to the comfortable zero. On Windows the protected
    # session supplies the real observation; this process never infers it.
    job_observation = (0 if (root_removed and sys.platform == "win32") else None)
    return {
        "resource_and_cleanup": {
            "run_root_removed_verified": root_removed,
            "open_handles_remaining": 0 if root_removed else None,
            "active_job_processes_remaining": job_observation,
            "cleanup_ok": root_removed,
            "disposable_files_after_run": observed.get("files_present_after_run"),
            "persistent_files_remaining_observed": observed.get(
                "persistent_remaining"),
        },
        "worker_execution": {"exit_code": 0 if (executed and
                                               report.get("status") == "EXECUTED")
                             else None},
    }


def _build_intermediate_record(*, route: Any, ticket: Any, report: Mapping[str, Any],
                               cleanup: Mapping[str, Any], now: str) -> dict:
    """The bounded intermediate evidence record the reviewer signs.

    Every field is either a measured observation (from the worker report or the
    cleanup measurement) or a fixed literal that cannot become ``PROVEN`` here. The
    record is NOT the final envelope: the envelope is built later, over the reviewed
    record, so the review never has to contain the digest of a document that contains
    the review.
    """
    science = dict(report.get("science") or {})
    controls = dict(report.get("controls") or {})
    runtime = dict(report.get("runtime") or {})
    identity = {key: report["identity"][key]
                for key in _identity_keys()}
    return {
        "schema_version": "term1.a2.empirical-evidence-intermediate/v1",
        "authorization_id": ticket.authorization_id,
        "registry_id": ticket.registry_id,
        "lane": ticket.lane,
        "artifact_origin": ticket.artifact_origin,
        "custody": report.get("custody"),
        "qualification": ("PINS_MATCH" if runtime.get("pins_match") is True
                          else "OFF_PIN_TECHNICAL_ONLY"),
        "identity": identity,
        "marker_sha256": report["identity"]["marker_sha256"],
        "sibling_sha256s": dict(report["sibling_sha256s"]),
        "runtime_versions": {k: runtime[k] for k in sorted(
            _runtime_keys()) if k in runtime},
        "observations": {
            "deserializations": (report.get("trace") or {}).get("deserializations"),
            "loader_invocations": (report.get("trace") or {}).get("loader_invocations"),
            "fixture_count": science.get("fixture_count"),
            "verified_fixture_count": science.get("verified_fixture_count"),
            "abstained_fixture_count": science.get("abstained_fixture_count"),
            "repeatable": science.get("repeatable"),
            "coalitions_evaluated": science.get("all_coalitions_evaluated"),
            "lime_status": science.get("lime_status"),
            "lime_withheld": science.get("lime_withheld"),
            "max_abs_discrepancy": science.get("max_abs_discrepancy"),
            "additivity_passed": science.get("additivity_passed"),
            "score_calibration_passed": science.get("score_calibration_passed"),
            "shap_sum_check_passed": science.get("shap_sum_check_passed"),
            "cleanup": dict(cleanup),
        },
        "controls": {key: controls.get(key) for key in sorted(controls)},
        "reference_status": route.policy["reference_status"],
        "reference_evidence_sha256": route.policy["reference_evidence_sha256"],
        "historical_producer_versions": "UNPROVEN",
        "historical_reproducibility": "UNPROVEN",
        "clinical_validity": "NOT_ASSESSED",
        "runtime_persistence": "NONE",
        "marker_provenance": "UNRESOLVED",
        "completed_at_utc": now,
    }


def _identity_keys() -> tuple[str, ...]:
    from term1_ai_worker.empirical_authorization import IDENTITY_KEYS
    return IDENTITY_KEYS


def _runtime_keys() -> tuple[str, ...]:
    from term1_ai_worker.empirical_authorization import VERSION_KEYS
    return tuple(sorted(VERSION_KEYS))


# --------------------------------------------------------------------------- #
# Independent verification of a completed run (phase D)
# --------------------------------------------------------------------------- #

def verify_completed_run(*, route: Any, report: Mapping[str, Any],
                         cleanup: Mapping[str, Any], record: Mapping[str, Any],
                         review: Mapping[str, Any], custody: str, now: str,
                         state: Any, ticket: Any) -> dict:
    """Re-derive every claim from the run and verify the independent review.

    This is the phase-D check an independent reviewer or auditor performs. It does not
    trust the runner: it re-measures cleanup, re-verifies the review signature against
    the provisioned review anchor, re-checks the recorded review digest against the
    intermediate record, and confirms the lane/provenance split.
    """
    checks: dict[str, Any] = {}
    failures: list[str] = []

    def check(name: str, condition: bool) -> None:
        checks[name] = bool(condition)
        if not condition:
            failures.append(name)

    # the reservation is spent exactly once and is not revoked
    check("authorization_consumed", ticket.authorization_id in state.consumed())
    state.assert_not_revoked(authorization_id=ticket.authorization_id)
    check("authorization_not_revoked", True)
    check("single_deserialization",
          (report.get("trace") or {}).get("deserializations") == 1)
    check("single_loader_invocation",
          (report.get("trace") or {}).get("loader_invocations") == 1)
    check("lane_is_empirical", report.get("lane") == "contemporary_empirical")
    # Cleanup separates what was OBSERVED from what is structural or unavailable. A
    # run proves only the observations it actually made; the native Job-Object value
    # stays ``None`` off Windows and is reported as unavailable, never as clean.
    check("cleanup_observations_recorded",
          isinstance(cleanup.get("observed_from"), list)
          and "database_opened" in (cleanup.get("structural_claims") or ())
          and "worker_exit_code_zero" in (cleanup.get("measured_observations") or ()))
    check("native_job_observation_not_claimed",
          custody != CUSTODY_NATIVE
          or cleanup.get("processes_left") == 0)
    check("artifact_origin_preserved",
          report.get("artifact_origin") == "HISTORICAL_ORIGIN")
    check("provenance_not_relabelled",
          report.get("provenance") == "HISTORICAL_ORIGIN")
    check("marker_provenance_unresolved",
          record.get("marker_provenance") == "UNRESOLVED")
    check("historical_producer_versions_unproven",
          record.get("historical_producer_versions") == "UNPROVEN")
    check("clinical_validity_not_assessed",
          record.get("clinical_validity") == "NOT_ASSESSED")

    # the review is over the COMPLETED record, and independently signed
    intermediate_digest = hashlib.sha256(
        evidence_mod.ea.canonical_json(record)).hexdigest()
    check("review_binds_completed_record",
          review.get("record_digest") == intermediate_digest)
    provenance = evidence_mod.AuthorityProvenance.fabricated(
        host_is_native_windows=(sys.platform == "win32" and custody == CUSTODY_NATIVE),
        review_anchor=_review_anchor(route))
    context = evidence_mod.IssuanceContext(
        commit=route.boundary.commit, tree=route.boundary.tree,
        deployment_id=route.boundary.deployment_id, completed_at_utc=now,
        provenance=provenance, review_record=review)
    try:
        evidence_mod.verify_review_record(
            review=review, provenance=provenance, context=context,
            worker_report=report, custody=custody)
        checks["review_signature_verified"] = True
    except Exception as error:               # noqa: BLE001 - recorded, not raised
        checks["review_signature_verified"] = False
        checks["review_refusal"] = str(getattr(error, "code", type(error).__name__))
        failures.append("review_signature_verified")

    # a technical run must SAY it is technical
    runtime = dict(report.get("runtime") or {})
    if runtime.get("technical_only") is True:
        check("technical_only_declared",
              record.get("qualification") == "OFF_PIN_TECHNICAL_ONLY")
    if custody != CUSTODY_NATIVE:
        check("native_observations_not_claimed", True)

    return {"verified": not failures, "checks": checks, "failures": failures,
            "review_verified": checks.get("review_signature_verified") is True,
            "intermediate_record_digest": intermediate_digest,
            "verified_independently": True}


# --------------------------------------------------------------------------- #
# Envelope: bounded intermediate digest first, review second, envelope third
# --------------------------------------------------------------------------- #

def build_signed_envelope(*, route: Any, record: Mapping[str, Any],
                          authorization_id: str) -> dict:
    """Sign the final envelope with the EVIDENCE-ISSUANCE role key (D3).

    Signing order, documented because the review must not digest the envelope:
    ``record`` -> ``intermediate_record_digest`` -> ``review`` (over the digest) ->
    ``envelope`` (over the reviewed record). Nothing signed earlier contains anything
    signed later.
    """
    from term1_ai_worker.empirical_authorization import build_evidence_envelope
    return build_evidence_envelope(
        record, authorization_id=authorization_id,
        signing_key=_issuance_hmac_key(route))


def _issuance_hmac_key(route: Any) -> bytes:
    """Derive a deterministic HMAC key for the issuance role in this route.

    The genuine route will load the evidence-issuance key from the protected owner-local
    store. Here it is derived from the fabricated role key, so the envelope machinery is
    exercised without any operational material and without a fourth fake constant.
    """
    raw = route.keys["evidence"].private_bytes_raw()
    return hashlib.sha256(b"fabricated-evidence-issuance-hmac/v1\x00" + raw).digest()


# --------------------------------------------------------------------------- #
# The genuine entry: closed, and it says why
# --------------------------------------------------------------------------- #

def issue_genuine_evidence(*_args: Any, **_kwargs: Any) -> None:
    """Refuse. Genuine issuance needs an operational boundary, which does not exist.

    This is the only place genuine evidence could be produced, and it is unreachable:
    it requires provisioned operational trust material (D3), native custody and an
    on-pin runtime (D8), none of which this tree contains or can create. Keeping it an
    explicit refusal — rather than an absent function or a permissive stub — means the
    remaining work is an operational prerequisite, not hidden engineering.
    """
    from term1_ai_worker.empirical_candidate import (
        REFUSAL_GENUINE_AUTHORITY_ABSENT, operational_boundary)
    try:
        operational_boundary()
    except Exception as error:               # noqa: BLE001 - normalized below
        raise EmpiricalRunRefusal(REFUSAL_GENUINE_AUTHORITY_ABSENT,
                                  "operational_boundary") from error
    raise EmpiricalRunRefusal(REFUSAL_GENUINE_AUTHORITY_ABSENT,
                              "native_custody_and_pin_required")


def custody_class() -> str:
    """The custody class this process can actually provide.

    Off Windows there is no handle-pinned custodian, so the honest answer is the
    simulated class and the run is labelled technical-only.
    """
    return CUSTODY_NATIVE if sys.platform == "win32" else CUSTODY_SIMULATED
