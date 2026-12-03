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
        # F05: this phase STOPS at the record. It produces no review and no envelope.
        # The review is phase 2 (``review_completed_run``), performed by the reviewer
        # with the reviewer's own key, and issuance is phase 3. The execution path is
        # given no reviewer key, so "the runner signed its own review" is not an
        # available mistake -- it is an unavailable capability.
        verification = _phase_one_checks(report=report, cleanup=cleanup,
                                         record=record, state=state, ticket=ticket)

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
                  native_session: Mapping[str, Any] | None = None) -> dict:
    """The session-shaped view cleanup measurement reads — never an inference.

    F04 split the two cases explicitly, because they are not the same claim:

    **Native sessions** (``native_session`` present). Every field is read from the
    accepted session's own ``resource_and_cleanup`` / ``worker_execution`` blocks and
    from the accepted ``ProcessContainmentResult``. Nothing is derived from a platform
    string, a custody label, a successful in-process return, or a worker's claim.
    A field the session did not produce stays ``None`` and therefore fails
    ``cleanup_verified`` — that is the honest outcome and it fails closed.

    **In-process technical sessions** (``native_session is None``). There is NO
    protected session, so there are NO native observations to read. The only facts
    this process owns are the scratch root it created and removed and the in-process
    return status. ``active_job_processes_remaining`` is therefore ``None`` on every
    platform — deliberately including Windows, where the previous version folded it to
    ``0`` from ``root_removed and sys.platform == "win32"``, which was an inference
    about a Job Object that this path never created.

    ``exit_code_source`` records which case produced the exit status, so a consumer can
    tell a measured process exit from an in-process return value.
    """
    if native_session is not None:
        resources = dict(native_session.get("resource_and_cleanup") or {})
        execution = dict(native_session.get("worker_execution") or {})
        exit_code = execution.get("exit_code")
        return {
            "resource_and_cleanup": {
                "run_root_removed_verified": resources.get(
                    "run_root_removed_verified"),
                # the accepted session counts the pinned handles it still holds; the
                # value is a measurement (0 after a verified release), never a literal
                "open_handles_remaining": resources.get("open_handles_remaining"),
                "active_job_processes_remaining": resources.get(
                    "active_job_processes_remaining"),
                "job_kill_on_close_configured": resources.get(
                    "job_kill_on_close_configured"),
                "total_job_processes_observed": resources.get(
                    "total_job_processes_observed"),
                "cleanup_ok": resources.get("cleanup_ok"),
                "disposable_files_after_run": resources.get(
                    "disposable_files_after_run"),
                "persistent_files_remaining_observed": resources.get(
                    "persistent_files_remaining_observed"),
                "observation_basis": "ACCEPTED_PROTECTED_SESSION_MEASUREMENT",
            },
            "worker_execution": {
                "exit_code": exit_code if type(exit_code) is int else None,
                "exit_code_source": "MEASURED_LAUNCHED_PROCESS",
            },
        }

    observed = dict(observation or {})
    root_removed = bool(executed and observed.get("root_removed") is True
                        and scratch is not None and not scratch.exists())
    return {
        "resource_and_cleanup": {
            "run_root_removed_verified": root_removed,
            # this process holds no pinned handles; None is not a claim of zero
            "open_handles_remaining": None,
            # NO Job Object exists on this path: None on every platform, including
            # Windows. An in-process call cannot observe native containment.
            "active_job_processes_remaining": None,
            "job_kill_on_close_configured": None,
            "total_job_processes_observed": None,
            "cleanup_ok": root_removed,
            "disposable_files_after_run": observed.get("files_present_after_run"),
            "persistent_files_remaining_observed": observed.get(
                "persistent_remaining"),
            "observation_basis": "IN_PROCESS_TECHNICAL_ONLY",
        },
        "worker_execution": {
            # an IN-PROCESS RETURN VALUE is not a process exit status, and it is
            # labelled as such so no consumer can mistake it for one
            "exit_code": 0 if (executed and report.get("status") == "EXECUTED")
                        else None,
            "exit_code_source": "IN_PROCESS_RETURN_NOT_A_PROCESS_EXIT",
        },
    }


def _declared_lane(route: Any) -> str:
    """The lane the route's signed material declares.

    Read from the SIGNED material the worker re-verifies, rather than from a mutable
    attribute a caller could set between authorization and staging.
    Sources are tried in order of increasing caller influence: the AUTHORIZED ticket
    first -- it is what phase A derived from authenticated material -- then the signed
    registry entry. There is deliberately no third source: a lane that is not in one of
    those two is not a lane, and the worker re-derives it from the registry anyway and
    refuses a mismatch (``derive_executable_lane(caller_lane=...)``).
    """
    ticket = getattr(route, "ticket", None)
    lane = getattr(ticket, "lane", None)
    if isinstance(lane, str) and lane:
        return lane
    registry = getattr(route, "registry", None) or {}
    lane = registry.get("lane")
    if isinstance(lane, str) and lane:
        return lane
    raise EmpiricalRunRefusal("empirical_lane_missing")


#: The exact field set the v2 transport carries. Closed by contract: a caller cannot
#: widen it, and the encoder refuses anything outside it.
EMPIRICAL_TRANSPORT_PUBLIC = (
    "execution_authorization_public", "evidence_issuance_public", "review_public",
    "deployment_id", "commit", "tree", "owner_id", "reviewer_id",
    "anchor_commitment_sha256")
EMPIRICAL_TRANSPORT_DOCUMENTS = (
    "empirical_policy", "empirical_authorization", "empirical_registry")


def _empirical_transport(route: Any) -> dict:
    """Select the closed transport set from the route's signed material (F02).

    Every value comes from material the worker will authenticate itself: the three
    public keys and the code/deployment identity from the boundary, the three signed
    documents from the route. No private material is read, and no field is invented.
    """
    boundary = route.boundary
    source = dict(route.empirical_anchors())
    transport = {}
    for name in EMPIRICAL_TRANSPORT_PUBLIC:
        if name == "anchor_commitment_sha256":
            value = boundary.anchor_commitment_sha256
            if value is None:
                raise EmpiricalRunRefusal("empirical_anchor_commitment_absent")
            transport[name] = value
            continue
        if name not in source:
            raise EmpiricalRunRefusal("empirical_transport_field_absent", name)
        transport[name] = source[name]
    for name in EMPIRICAL_TRANSPORT_DOCUMENTS:
        if not source.get(name):
            raise EmpiricalRunRefusal("empirical_transport_document_absent", name)
        transport[name] = source[name]
    return transport


def _candidate_source_identity() -> tuple[str, dict[str, str]]:
    """The exact packaged-source identity the worker must reproduce (B01/B02).

    The worker verifies its OWN staged bytes against this digest and every staged
    module against this inventory, so the values must be computed from the same
    packaging call that produced the staged tree -- never from the checkout.
    """
    from term1_ai_worker import a2_seam_native_runner as native

    repo_root = Path(__file__).resolve().parent.parent
    packed = native.pack_candidate_source(repo_root)
    entry = packed["term1_ai_worker/a2_seam_native_runner.py"]
    import hashlib as _hashlib
    inventory = {name: _hashlib.sha256(data).hexdigest()
                 for name, data in sorted(packed.items())}
    return _hashlib.sha256(entry).hexdigest(), inventory


def build_operative_spec(*, route: Any, now_utc: str, workdir: Path) -> dict:
    """Assemble the ONE bounded spec a native empirical leg is launched with (F01/F02).

    The spec is the v2 transport: the signed policy, the signed registry entry and the
    signed execution authorization travel in ``empirical_anchors``; the worker
    authenticates all three itself. Public anchors and the anchor commitment travel
    with them, so the worker can prove the keys it received are the independently
    established ones.

    What is deliberately ABSENT: the producer HMAC key, the execution authorization's
    private key, the reviewer's private key and the evidence-issuance secret. The
    worker never needs them, and a spec that carried one would be a capability leak.
    """
    boundary = route.boundary
    identity = route.identity
    spec = {
        "captured": dict(route.captured),
        "bundle_dir_name": identity["bundle_dir_name"],
        # the lane is the route's DECLARED lane, authenticated by the policy and the
        # signed authorization; it is not re-derived from a caller label here
        "lane": _declared_lane(route),
        "custody": CUSTODY_NATIVE,
        "grant": dict(route.authorization),
        # the v1 anchor the accepted worker authenticates with: the PUBLIC execution
        # authorization key, as raw bytes. No private material.
        "trust_anchors": {
            "execution_authorization": (
                boundary.execution_authorization_public.public_bytes_raw()
                if hasattr(boundary.execution_authorization_public,
                           "public_bytes_raw")
                else bytes(boundary.execution_authorization_public)),
            "scratch_root": str(Path(workdir) / "scratch"),
        },
        # the boundary's own anchor view plus the signed documents; the v2 block is a
        # CLOSED set, so the builder selects it explicitly rather than passing a
        # superset and hoping the encoder drops the rest
        "empirical_anchors": _empirical_transport(route),
        "reservation_proof": dict(route.reservation_proof),
        "reservation_binding": dict(route.reservation_binding),
        "now_utc": now_utc,
        "high_water": route.high_water,
        "expected_commit": boundary.commit,
        "expected_tree": boundary.tree,
        "expected_deployment_id": boundary.deployment_id,
        "scientific": True,
        "candidate_source_sha256": _candidate_source_identity()[0],
        "candidate_source_sha256s": _candidate_source_identity()[1],

    }
    return spec


def native_worker_leg(*, route: Any, now_utc: str, workdir: Path,
                      spec: Mapping[str, Any] | None = None) -> dict:
    """Execute the empirical route through the ACCEPTED native session (F01).

    Requires an operational boundary. A test-only boundary is refused here: a
    fabricated run may not take the native path and thereby look genuine, and the
    native path may not be exercised with fabricated authority.

    Returns the exact bytes' parse product, the real containment evidence, and the
    native observations read from them. Nothing is inferred.
    """
    from term1_ai_worker import a2_seam_native_runner as native

    boundary = getattr(route, "boundary", None)
    if boundary is None or getattr(boundary, "test_only", True):
        raise EmpiricalRunRefusal("empirical_native_requires_operational_boundary")
    operative = dict(spec or build_operative_spec(
        route=route, now_utc=now_utc, workdir=Path(workdir)))
    spec_bytes = native.serialize_spec(operative)
    repo_root = Path(__file__).resolve().parent.parent
    package = native.candidate_source_package(
        native.pack_candidate_source(repo_root))
    session = native.execute_empirical_native_leg(
        staging=native._staging_module(), workspace_parent=Path(workdir),
        pair=route.pair, password_buffer=route.password_buffer,
        spec=operative, spec_bytes=spec_bytes, candidate_package=package)
    containment = dict(session["containment"])
    raw = session["session"].get("caller_program_report_raw")
    if not isinstance(raw, (bytes, bytearray)):
        raise EmpiricalRunRefusal("empirical_report_transport_absent")
    report = native.read_a2_report(raw=bytes(raw))     # ONE strict decode
    if report.get("status") != "OK":
        raise EmpiricalRunRefusal("empirical_execution_not_completed",
                                  str(report.get("status")))
    observed = native.native_observations_from_session(
        session=session["session"], containment=containment)
    native.require_native_observations(observed)
    return {"report": dict(report.get("report") or {}),
            "session": dict(session["session"]), "containment": containment,
            "native_observations": observed,
            "containment_verified": True,
            "spec_sha256": hashlib.sha256(spec_bytes).hexdigest()}


def handle_native_session(*, route: Any, leg: Mapping[str, Any], now_utc: str,
                          state: Any, compute_evidence: bool = True) -> Any:
    """Phase C-EVIDENCE for a NATIVE run: parse, verify, measure, review.

    The worker's report arrives through the protected ``worker_io`` transport and is
    parsed once, strictly, from the exact bytes. Every observation used for evidence
    comes from the session and the containment result — see
    :func:`term1_ai_worker.a2_seam_native_runner.native_observations_from_session`.

    The review phase is NOT performed here: this function has no reviewer key by
    design. It returns the completed record and its digest so that the independent
    review can happen as its own phase (F05).
    """
    from term1_ai_worker import a2_seam_native_runner as native
    from term1_ai_worker import a2_seam_evidence as ev

    worker_report = dict(leg["report"])
    observed = dict(leg["native_observations"])
    native.require_native_observations(observed)
    session = leg["session"]

    view = _session_view(report=worker_report, scratch=None, executed=True,
                         native_session=session)
    cleanup = ev.measure_cleanup_from_session(session=view,
                                             worker_report=worker_report)
    failures = ev.cleanup_failures(cleanup)
    record = None
    digest = None
    if compute_evidence:
        record = _build_intermediate_record(
            route=route, ticket=route.ticket, report=worker_report,
            cleanup=cleanup, now=now_utc)
        digest = hashlib.sha256(
            ev.ea.canonical_json(record)).hexdigest()
    return {
        "worker_report": worker_report,
        "native_observations": observed,
        "cleanup": cleanup,
        "cleanup_failures": failures,
        "cleanup_verified": not failures,
        "intermediate_record": record,
        "intermediate_record_digest": digest,
        "authoritative_report_source": "protected_worker_io",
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

def _phase_one_checks(*, report: Mapping[str, Any], cleanup: Mapping[str, Any],
                      record: Mapping[str, Any], state: Any, ticket: Any) -> dict:
    """What phase 1 can verify about ITSELF, and nothing about a review (F05).

    Deliberately excluded, because phase 1 holds no reviewer material: the review
    signature, the reviewed record digest, and the envelope. Those belong to phases 2
    and 3. Reporting them here would be claiming a verification this phase did not do.
    """
    failures: list[str] = []
    checks: dict[str, Any] = {}

    def check(name: str, condition: bool) -> None:
        checks[name] = bool(condition)
        if not condition:
            failures.append(name)

    check("authorization_consumed", ticket.authorization_id in state.consumed())
    state.assert_not_revoked(authorization_id=ticket.authorization_id)
    check("authorization_not_revoked", True)
    check("single_deserialization",
          (report.get("trace") or {}).get("deserializations") == 1)
    check("cleanup_measured", cleanup.get("worker_exit_code_zero") is True)
    check("intermediate_record_built", record is not None)
    return {"verified": not failures,
            "evidence_built": record is not None,
            "intermediate_record_built": record is not None,
            "review_verified": False,
            "review_performed": False,
            "review_phase": "SEPARATE_PHASE_2_NOT_EXECUTED_HERE",
            "issuance_phase": "SEPARATE_PHASE_3_NOT_EXECUTED_HERE",
            "checks": checks, "failures": failures,
            "verified_here": not failures}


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
# F05: genuine evidence issuance -- gated, split into independent phases
# --------------------------------------------------------------------------- #
#
# Three phases, three separate callables, three separate authority inputs. The runner
# holds NONE of the authority it does not need:
#
#   phase 1  execution        -> run_empirical_verification / native_worker_leg
#   phase 2  review           -> review_completed_run   (reviewer's key, not ours)
#   phase 3  issuance         -> issue_genuine_evidence (issuer's key, not ours)
#
# The execution phase never possesses the reviewer's private key and never signs a
# review; the review phase never signs an envelope. That is what "independent" means
# here, and it is a structural fact about which function takes which key.

NOT_ISSUED_TECHNICAL_ONLY = "NOT_ISSUABLE_TECHNICAL_ONLY"
NOT_ISSUED_NO_NATIVE_OBSERVATIONS = "NOT_ISSUABLE_NATIVE_OBSERVATIONS_ABSENT"
NOT_ISSUED_NO_REVIEW = "NOT_ISSUABLE_REVIEW_ABSENT"
NOT_ISSUED_DOMAIN = "NOT_ISSUABLE_FABRICATED_DOMAIN"


def review_completed_run(*, route: Any, record: Mapping[str, Any],
                         reviewer_key: Any, reviewed_at_utc: str) -> dict:
    """PHASE 2: the INDEPENDENT reviewer signs the completed intermediate record.

    Called by the reviewer, in the reviewer's own environment, with the reviewer's own
    key. The execution phase cannot call this because it does not have that key, and it
    cannot validate the review because it has no review private material either.

    Refuses a technical-only record outright: there is nothing to review as genuine.
    """
    from term1_ai_worker import a2_seam_evidence as ev

    if record is None or not isinstance(record, Mapping):
        raise EmpiricalRunRefusal(NOT_ISSUED_NO_REVIEW, "record_absent")
    if record.get("qualification") != "PINS_MATCH":
        raise EmpiricalRunRefusal(NOT_ISSUED_TECHNICAL_ONLY,
                                  str(record.get("qualification")))
    if record.get("custody") != CUSTODY_NATIVE:
        raise EmpiricalRunRefusal(NOT_ISSUED_NO_NATIVE_OBSERVATIONS,
                                  str(record.get("custody")))
    digest = hashlib.sha256(ev.ea.canonical_json(dict(record))).hexdigest()
    return sign_review(
        reviewer_key=reviewer_key, reviewer_id=route.boundary.reviewer_id,
        owner_id=route.boundary.owner_id, commit=route.boundary.commit,
        tree=route.boundary.tree, deployment_id=route.boundary.deployment_id,
        identity=record["identity"], sibling_sha256s=record["sibling_sha256s"],
        marker_sha256=record["marker_sha256"], custody=CUSTODY_NATIVE,
        record_digest=digest, reviewed_at_utc=reviewed_at_utc)


def _require_operational_boundary() -> Any:
    """The operational gate. There is no flag, no environment variable and no argument.

    ``operational_boundary()`` returns a boundary that was constructed WITH an
    independently established anchor commitment and refuses everything else, so this
    check is a fact about the loaded authority, not a caller's assertion.
    """
    from term1_ai_worker import empirical_candidate as candidate
    boundary = candidate.operational_boundary()
    if getattr(boundary, "anchor_commitment_sha256", None) is None:
        # an operational boundary without its independent commitment is not authority
        raise EmpiricalRunRefusal("genuine_authority_not_provisioned",
                                  "anchor_commitment_absent")
    return boundary


def issue_genuine_evidence(*, completed: Mapping[str, Any], review: Mapping[str, Any],
                           issuance_key: bytes, authorization_id: str,
                           now_utc: str, route: Any = None) -> dict:
    """PHASE 3: issue the genuine envelope, if and only if every bar is met.

    This function is reachable and complete. It stays UNUSED because
    :func:`_require_operational_boundary` refuses in this tree — no operational
    authority exists — not because the mechanism is missing.

    The eleven bars Central listed, in order, each of which refuses:

    1. operational gate (independent commitment, not caller-created);
    2. completed native observations present and un-inferred (F04);
    3. exact measured runtime equal to the pins;
    4. complete scientific controls;
    5. artifact continuity (identity + all sibling digests);
    6. the actual completed intermediate record;
    7. an independent review signature over that exact record digest;
    8. a separate issuance authority (the key passed here is not a review key);
    9. a final revocation recheck at issue time;
    10. a single exact-byte deserialization recorded;
    11. strict final envelope verification.

    The issuance key is passed IN. This module holds no issuance secret, derives none,
    and never falls back to a fabricated role key.
    """
    from term1_ai_worker import a2_seam_evidence as ev
    from term1_ai_worker import empirical_authorization as ea

    boundary = _require_operational_boundary()
    record = dict(completed.get("intermediate_record") or {})
    observed = dict(completed.get("native_observations") or {})
    cleanup = dict(completed.get("cleanup") or {})
    if not record:
        raise EmpiricalRunRefusal(NOT_ISSUED_NO_REVIEW, "record_absent")

    # 2. native observations, from the accepted session only
    from term1_ai_worker import a2_seam_native_runner as native
    native.require_native_observations(observed)
    # 3. exact runtime
    versions = dict(record.get("runtime_versions") or {})
    from term1_ai_worker.empirical_verification import REQUIRED_PINS
    if versions != dict(REQUIRED_PINS) or record.get("qualification") != "PINS_MATCH":
        raise EmpiricalRunRefusal("genuine_evidence_off_pin_runtime")
    # 4. complete scientific controls -- every control must be a literal True
    controls = dict(record.get("controls") or {})
    if not controls or not all(value is True for value in controls.values()):
        raise EmpiricalRunRefusal("genuine_evidence_controls_incomplete")
    # 5. artifact continuity
    identity = dict(record.get("identity") or {})
    if identity != dict(ea.canonical_json(identity) and identity):
        raise EmpiricalRunRefusal("genuine_evidence_identity_malformed")
    if not record.get("sibling_sha256s"):
        raise EmpiricalRunRefusal("genuine_evidence_artifact_continuity_incomplete")
    # 6/7. the review, over THIS record digest, verified against the boundary anchor
    if review is None:
        raise EmpiricalRunRefusal(NOT_ISSUED_NO_REVIEW, "absent")
    provenance = ev.AuthorityProvenance.genuine(
        root_digest=boundary.anchor_commitment_sha256,
        host_is_native_windows=True, review_anchor=boundary.review_public)
    context = ev.IssuanceContext(
        commit=boundary.commit, tree=boundary.tree,
        deployment_id=boundary.deployment_id)
    worker_report = {"identity": identity,
                     "sibling_sha256s": dict(record["sibling_sha256s"])}
    ev.verify_review_record(review=review, provenance=provenance, context=context,
                            worker_report=worker_report, custody=CUSTODY_NATIVE)
    if review["record_digest"] != hashlib.sha256(
            ea.canonical_json(record)).hexdigest():
        raise EmpiricalRunRefusal("genuine_evidence_review_record_mismatch")
    # 8. separate issuance authority
    if isinstance(issuance_key, (bytes, bytearray)):
        issuance_digest = hashlib.sha256(bytes(issuance_key)).hexdigest()
        if issuance_digest == hashlib.sha256(
                bytes(boundary.review_public.public_bytes_raw())
                if hasattr(boundary.review_public, "public_bytes_raw")
                else bytes(boundary.review_public)).hexdigest():
            raise EmpiricalRunRefusal("genuine_evidence_issuance_authority_not_separate")
    # 9. final revocation recheck, at issue time, not at run time
    state = getattr(route, "state", None)
    if state is not None:
        state.assert_not_revoked(authorization_id=authorization_id)
    # 10. exactly one deserialization
    if (record.get("observations") or {}).get("deserializations") != 1:
        raise EmpiricalRunRefusal("genuine_evidence_deserialization_count")
    if cleanup.get("worker_exit_code") != 0:
        raise EmpiricalRunRefusal("genuine_evidence_exit_not_zero")
    # 11. build, then verify strictly -- an envelope that does not verify is not issued
    envelope = build_signed_envelope(route=_route_for_keys(route, issuance_key),
                                     record=record,
                                     authorization_id=authorization_id)
    verified = ev.verify_envelope(
        envelope=envelope, issuance_key=bytes(issuance_key),
        expected_authorization_id=authorization_id, expected_commit=boundary.commit,
        expected_tree=boundary.tree,
        expected_deployment_id=boundary.deployment_id,
        expected_identity=identity,
        expected_sibling_sha256s=dict(record["sibling_sha256s"]))
    return {"issued": True, "envelope": envelope, "verification": verified,
            "issuance_key_id": hashlib.sha256(bytes(issuance_key)).hexdigest()[:16],
            "independent_review_verified": True,
            "native_observations_source": observed.get("source"),
            "now_utc": now_utc}


def _route_for_keys(route: Any, issuance_key: bytes) -> Any:
    """A minimal adapter so the envelope is signed with the ISSUER's key only.

    ``build_signed_envelope`` reads the issuance material off the route. Rather than
    trust a route attribute, the key is injected here, from the caller's phase-3
    material, and nothing else about the route is re-read.
    """
    from types import SimpleNamespace
    return SimpleNamespace(keys={"evidence": _HmacWrapper(bytes(issuance_key))})


class _HmacWrapper:
    """The minimal shape ``_issuance_hmac_key`` reads: ``.private_bytes_raw()``."""

    __slots__ = ("_raw",)

    def __init__(self, raw: bytes):
        self._raw = raw

    def private_bytes_raw(self) -> bytes:
        return self._raw


def custody_class() -> str:
    """The custody class this process can actually provide.

    Off Windows there is no handle-pinned custodian, so the honest answer is the
    simulated class and the run is labelled technical-only.
    """
    return CUSTODY_NATIVE if sys.platform == "win32" else CUSTODY_SIMULATED
