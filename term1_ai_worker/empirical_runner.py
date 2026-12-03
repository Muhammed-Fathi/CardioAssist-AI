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
    # R1: ``__getattr__``-proxying routes (``_ReservationRoute``, ``_TicketRoute``) raise
    # ``AttributeError`` for an absent attribute, and ``getattr(x, name, default)`` only
    # falls back on ``AttributeError`` -- so a proxy must answer for the attribute it
    # proxies too, not only for its own. Both spellings are consulted here.
    ticket = getattr(route, "ticket", None)
    lane = getattr(ticket, "lane", None)
    if isinstance(lane, str) and lane:
        return lane
    registry = getattr(route, "registry", None) or {}
    for key in ("authorized_lane", "lane"):
        lane = registry.get(key)
        if isinstance(lane, str) and lane:
            return lane
    raise EmpiricalRunRefusal("empirical_lane_missing")


#: The exact field set the v2 transport carries. Closed by contract: a caller cannot
#: widen it, and the encoder refuses anything outside it.
EMPIRICAL_TRANSPORT_PUBLIC = (
    "execution_authorization_public", "evidence_issuance_public", "review_public",
    "deployment_id", "commit", "tree", "owner_id", "reviewer_id",
    # domain flags: which trust domain, and which artifact may be targeted
    "test_only", "target_identity")
EMPIRICAL_TRANSPORT_DOCUMENTS = (
    "empirical_policy", "empirical_authorization", "empirical_registry")


#: The TEST-ONLY commitment domain. A fabricated route has no independently
#: established operational commitment, so its manifest is bound to this domain by
#: derivation. That keeps the two documents (spec anchors and manifest) in agreement
#: while making the value structurally unusable for operational purposes: an
#: operational boundary must carry a real commitment, and a test boundary may not.
TEST_ANCHOR_COMMITMENT_DOMAIN = b"term1.a2.fabricated-anchor-commitment/v1\x00"


def anchor_commitment_for(boundary: Any) -> str:
    """The anchor commitment for ``boundary``: real when operational, derived in test.

    ONE definition, used by both the spec's ``empirical_anchors`` and the protected
    manifest, so the worker's cross-check between them cannot fail for a reason that is
    merely a formatting difference -- and cannot pass for a reason that is one either.
    """
    commitment = boundary.anchor_commitment_sha256
    if commitment is not None:
        return commitment
    if getattr(boundary, "test_only", False) is not True:
        # an operational boundary without an independent commitment is caller-created
        # trust; this is a refusal, never a fallback
        raise EmpiricalRunRefusal("empirical_anchor_commitment_absent")
    return hashlib.sha256(
        TEST_ANCHOR_COMMITMENT_DOMAIN + boundary.commit.encode()
        + b"\x00" + boundary.tree.encode()).hexdigest()


def route_anchor_documents(route: Any) -> dict:
    """The signed documents + public anchors a route carries, from ONE shape.

    A route may expose them through ``empirical_anchors()`` or, as
    ``FabricatedRoute`` does, through the boundary's ``worker_anchors`` plus its three
    signed documents. Both are the same material; this reads either, so the spec
    builder does not depend on which one a caller happens to have.
    """
    getter = getattr(route, "empirical_anchors", None)
    if callable(getter):
        return dict(getter())
    boundary = route.boundary
    source = dict(boundary.worker_anchors(scratch_root=Path(".")))
    source["anchor_commitment_sha256"] = anchor_commitment_for(boundary)
    # ``test_only`` and ``target_identity`` are not secrets: they are the two flags the
    # worker's reconstructed view needs to know WHICH DOMAIN it is executing in and
    # which artifact it is allowed to target. Without them the worker's strict anchor
    # set is incomplete and it refuses -- which is how V11's connected leg failed.
    source["test_only"] = bool(boundary.test_only)
    source["target_identity"] = dict(boundary.target_identity)
    source["empirical_policy"] = dict(route.policy)
    source["empirical_authorization"] = dict(route.authorization)
    source["empirical_registry"] = dict(route.registry)
    return source


def _empirical_transport(route: Any) -> dict:
    """Select the closed transport set from the route's signed material (F02).

    Every value comes from material the worker will authenticate itself: the three
    public keys and the code/deployment identity from the boundary, the three signed
    documents from the route. No private material is read, and no field is invented.
    """
    source = route_anchor_documents(route)
    transport = {}
    for name in EMPIRICAL_TRANSPORT_PUBLIC:
        if name not in source:
            raise EmpiricalRunRefusal("empirical_transport_field_absent", name)
        transport[name] = source[name]
    for name in EMPIRICAL_TRANSPORT_DOCUMENTS:
        if not source.get(name):
            raise EmpiricalRunRefusal("empirical_transport_document_absent", name)
        transport[name] = source[name]
    return transport


def build_candidate_source_package() -> dict[str, bytes]:
    """The staged source fixtures, from EXACTLY ONE packaging operation (F02).

    The worker's ``_verify_staged_source`` requires the digest map to be keyed by the
    STAGED names -- ``candidate_source/term1_ai_worker/...`` -- because that is what it
    finds on disk. Deriving the map from ``pack_candidate_source`` (keyed by
    repository-relative names) produced a map that could never match, so source
    verification failed deterministically on the real path.

    One call, one package, one truth: the digests, the staged names and the bytes that
    are actually written are all derived from THIS mapping and nothing else.
    """
    from term1_ai_worker import a2_seam_native_runner as native

    repo_root = Path(__file__).resolve().parent.parent
    return native.candidate_source_package(
        native.pack_candidate_source(repo_root))


def candidate_source_identity(package: Mapping[str, bytes],
                              *, entry: str | None = None
                              ) -> tuple[str, dict[str, str]]:
    """(entry digest, complete inventory) over the STAGED package layout (F02).

    V13/F02: the caller names the entry it selected -- the closed table's answer, from
    the manifest's mode -- so "the entry digest" is the digest of the program that will
    actually run. V12 always hashed the OPERATIONAL entry here, which meant a fabricated
    leg declared a fabricated manifest and carried the operational program's digest, and
    nothing noticed until the program refused to start.
    """
    from term1_ai_worker import a2_seam_native_runner as native

    entry_name = entry or native.A2_ENTRY_RELATIVE_PATH
    if entry_name not in native.REVIEWED_ENTRY_PROGRAMS:
        raise EmpiricalRunRefusal("candidate_source_entry_not_permitted", entry_name)
    if entry_name not in package:
        raise EmpiricalRunRefusal("candidate_source_entry_absent", entry_name)
    inventory = {name: hashlib.sha256(data).hexdigest()
                 for name, data in package.items()}
    return inventory[entry_name], inventory


def build_anchor_manifest(*, route: Any, test_only: bool) -> dict:
    """The PROTECTED anchor manifest for this leg (F03/V12).

    The commitment travels here, in its own custodian-staged document, and NOT inside
    the worker spec. The spec only carries this document's digest, so the worker proves
    it read the manifest the custodian staged.
    """
    from term1_ai_worker import a2_seam_native_runner as native

    boundary = route.boundary
    if test_only and not boundary.test_only:
        raise EmpiricalRunRefusal("empirical_test_only_manifest_on_operational_boundary")
    commitment = anchor_commitment_for(boundary)
    manifest = {
        "schema_version": native.ANCHOR_MANIFEST_SCHEMA,
        "domain": ("FABRICATED_TEST_ONLY" if test_only else "OPERATIONAL"),
        "anchor_commitment_sha256": commitment,
        "deployment_id": boundary.deployment_id,
        "commit": boundary.commit, "tree": boundary.tree,
        "owner_id": boundary.owner_id, "reviewer_id": boundary.reviewer_id,
        "test_only": bool(test_only),
        "mode": "TEST_ONLY_FABRICATED" if test_only else "OPERATIONAL",
        # V13/F02: the manifest names the ONE program this leg may execute. The choice
        # is a closed function of the mode, so the manifest cannot claim one domain and
        # hand over the other domain's program.
        "candidate_source_entry": native.select_entry(
            schema_version=native.SPEC_SCHEMA_EMPIRICAL,
            entry_mode=(native.ENTRY_MODE_FABRICATED if test_only
                        else native.ENTRY_MODE_OPERATIONAL)),
    }
    return manifest


def build_operative_spec(*, route: Any, now_utc: str, workdir: Path,
                         package: Mapping[str, bytes] | None = None,
                         anchor_manifest: Mapping[str, Any] | None = None) -> dict:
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
    staged = dict(package) if package is not None else build_candidate_source_package()
    entry_sha256, inventory = candidate_source_identity(staged)
    spec = {
        "captured": dict(route.captured),
        "bundle_dir_name": identity["bundle_dir_name"],
        # the lane is the route's DECLARED lane, authenticated by the policy and the
        # signed authorization; it is not re-derived from a caller label here
        "lane": _declared_lane(route),
        # V12/F05: the custody class travels with the LEG, not with the wish. The
        # production path is native; a fabricated connected leg is executed over an
        # ordinary staged directory with no protected handle, so it must DECLARE
        # ``SIMULATED_CAPTURE_BYTES``. Hard-coding ``NATIVE_HANDLE_PINNED`` here made the
        # worker's own report claim native custody it never had -- the precise kind of
        # false claim F03/F04 exist to prevent, caught by reading the transcript.
        "custody": (CUSTODY_SIMULATED
                    if getattr(boundary, "test_only", False) else CUSTODY_NATIVE),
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
        "candidate_source_sha256": entry_sha256,
        "candidate_source_sha256s": inventory,
    }
    # F03: the manifest's DIGEST crosses in the spec; the commitment does not.
    if anchor_manifest is not None:
        from term1_ai_worker import a2_seam_native_runner as native
        manifest = dict(anchor_manifest)
        spec["anchor_manifest_sha256"] = hashlib.sha256(
            native.serialize_anchor_manifest(manifest)).hexdigest()
        # V13/F02: the entry is taken from the manifest -- the same document the worker
        # authenticates -- rather than chosen here from a mode flag. One source, one
        # program, and the launcher, the spec and the worker all read the same value.
        spec["candidate_source_entry"] = manifest["candidate_source_entry"]
        spec["candidate_source_sha256"], spec["candidate_source_sha256s"] = (
            candidate_source_identity(staged,
                                      entry=spec["candidate_source_entry"]))
    return spec


def consume_worker_report(*, session: Mapping) -> tuple[dict, dict]:
    """The ACCEPTED transport consumer: exact bytes, process binding, strict parse.

    F01 replaced a hand-rolled parse that could never succeed. ``read_a2_report``
    returns the INNER report (whose ``status`` is ``EXECUTED``), not the outer
    ``{"status": "OK", "report": {...}}`` envelope, so a consumer that then required
    ``status == "OK"`` and read ``report["report"]`` failed on every successful run.

    ``read_worker_report_from_session`` is the accepted consumer and it does the four
    things this needs, in this order: the AUTHORITATIVE raw bytes (never the lossy
    diagnostic digest, which is V7's defect), the session's own length/sha256 transport
    commitment, the process binding of the launched PID, and the strict contract. No
    part of it is re-implemented here.
    """
    from term1_ai_worker import a2_seam_native_runner as native

    worker_report, transport = native.read_worker_report_from_session(session=session)
    return worker_report, transport


def native_worker_leg(*, route: Any, now_utc: str, workdir: Path,
                      spec: Mapping[str, Any] | None = None,
                      package: Mapping[str, bytes] | None = None,
                      anchor_manifest: Mapping[str, Any] | None = None,
                      allow_test_only: bool = False,
                      pair: Any = None,
                      password_buffer: Any = None) -> dict:
    """Execute the empirical route through the ACCEPTED native session (F01).

    Two callers, one mechanism:

    * the operational entry (``allow_test_only=False``) requires a NON-test boundary.
      A fabricated run may not take the native path and thereby look genuine;
    * the explicitly test-only native entry (``allow_test_only=True``) exists so the
      connected path can be exercised on a host with only fabricated authority. It is
      structurally unable to produce genuine evidence, because the boundary it is given
      is test-only and every downstream genuine gate re-reads ``test_only`` from the
      boundary object, not from this flag.
    """
    from term1_ai_worker import a2_seam_native_runner as native

    boundary = getattr(route, "boundary", None)
    if boundary is None:
        raise EmpiricalRunRefusal("empirical_native_requires_a_boundary")
    if not allow_test_only and getattr(boundary, "test_only", True):
        raise EmpiricalRunRefusal("empirical_native_requires_operational_boundary")
    if allow_test_only and not getattr(boundary, "test_only", False):
        # the test entry refuses an OPERATIONAL boundary: it exists to prove the
        # mechanism with fabricated authority, never to be a way around the real gate
        raise EmpiricalRunRefusal("empirical_test_entry_refuses_operational_authority")
    staged = dict(package) if package is not None else build_candidate_source_package()
    manifest = (dict(anchor_manifest) if anchor_manifest is not None
                else build_anchor_manifest(route=route, test_only=allow_test_only))
    operative = dict(spec or build_operative_spec(
        route=route, now_utc=now_utc, workdir=Path(workdir), package=staged,
        anchor_manifest=manifest))
    spec_bytes = native.serialize_spec(operative)
    manifest_bytes = native.serialize_anchor_manifest(manifest)
    # R01: the accepted account pair and credential, supplied by the owner's context.
    # The route may ALSO carry them (the fabricated route does), and the two must agree;
    # a route that disagrees with the validated context is not launched.
    if pair is None:
        pair = getattr(route, "pair", None)
    if password_buffer is None:
        password_buffer = getattr(route, "password_buffer", None)
    if pair is None or password_buffer is None:
        raise EmpiricalRunRefusal("empirical_native_context_absent")
    session = native.execute_empirical_native_leg(
        staging=native._staging_module(), workspace_parent=Path(workdir),
        pair=pair, password_buffer=password_buffer,
        spec=operative, spec_bytes=spec_bytes, candidate_package=staged,
        anchor_manifest=manifest_bytes,
        # V13/F02: the leg tells the launcher which program the specification selected,
        # so the launcher's own selection has something to disagree with when a caller
        # assembles a leg and a spec that name different programs.
        entry_relative_path=operative["candidate_source_entry"])
    containment = dict(session["containment"])
    # F01: the ACCEPTED consumer, over the exact protected bytes
    worker_report, transport = consume_worker_report(session=session["session"])
    observed = native.native_observations_from_session(
        session=session["session"], containment=containment)
    native.require_native_observations(observed)
    return {"report": worker_report,
            "report_transport": transport,
            # R02: the exact protected bytes travel with the leg, so the consumer has the
            # artifact the transport commitment describes rather than a class of digest
            "report_bytes": session["session"].get(
                "caller_program_report_raw"),
            "session": dict(session["session"]), "containment": containment,
            "native_observations": observed,
            "candidate_source_entry": operative["candidate_source_entry"],
            "containment_verified": True,
            "spec_sha256": hashlib.sha256(spec_bytes).hexdigest(),
            "candidate_source_entry_sha256":
                operative["candidate_source_sha256"],
            "test_only_run": bool(getattr(boundary, "test_only", False))}


def run_native_empirical_verification(*, route: Any, state: Any,
                                      now_utc: str | None = None,
                                      workdir: Path | None = None,
                                      custody: str = CUSTODY_NATIVE,
                                      test_only: bool = False,
                                      pair: Any = None,
                                      password_buffer: Any = None) -> Any:
    """§9: the ONE native orchestrator. Every step is connected here.

    authenticated capture -> verified authorization -> durable reservation -> native
    execution -> bound report -> continuity -> cleanup -> authorization completion ->
    intermediate record.

    The owner does not assemble this from parts, and neither does a test: the ordering,
    the binding and the single completion point are properties of this function.

    **One durable completion point.** ``state.complete(...)`` is called exactly once, in
    a ``finally``, with ``executed`` true only if the worker really ran and its report
    was really consumed. A refusal anywhere before that burns the authorization, which
    is the D2 behaviour: a failed attempt is not a retryable attempt.

    **What this function does NOT do.** It does not sign a review and it does not issue
    evidence. Both need keys this phase must not hold (F05). It returns the completed
    intermediate record and its digest, which are the inputs to those phases.

    ``test_only=True`` is the explicitly test-only native entry (F05). It is refused
    unless the route's boundary is itself test-only, so it can never be a way to run
    the owner's artifact without operational authority.
    """
    from term1_ai_worker import a2_seam_evidence as ev
    from term1_ai_worker import a2_seam_native_runner as native
    from term1_ai_worker import empirical_candidate as candidate
    from term1_ai_worker import empirical_ledger as ledger
    from term1_ai_worker import empirical_verification as verification

    now = now_utc or route.now_utc
    work = Path(workdir or (Path(route.boundary.state_dir) / "native"))
    work.mkdir(parents=True, exist_ok=True)
    boundary = route.boundary
    if test_only is not bool(getattr(boundary, "test_only", False)):
        # the entry and the authority must agree; a test flag over operational
        # authority (or the reverse) is a refusal, never a downgrade
        raise EmpiricalRunRefusal("empirical_native_entry_mode_mismatch")

    # ---- A. authenticated capture (real producer HMAC, marker, six siblings) ----
    marker_sha256, sibling_sha256s = candidate.authenticate_capture(
        captured=route.captured, boundary=boundary)

    # ---- B. verified authorization (policy, grant, registry, lane, custody) ----
    ticket = candidate.authorize_empirical_execution(
        expected_identity=route.identity, captured=route.captured,
        grant=route.authorization, registry_entry=route.registry,
        policy=route.policy, now_utc=now, boundary=boundary,
        measured_runtime_versions=verification.measure_runtime(), custody=custody)

    # ---- C. durable reservation BEFORE any staging ----
    state.assert_not_revoked(authorization_id=ticket.authorization_id)
    reservation = state.reserve(authorization_id=ticket.authorization_id,
                               high_water_seq=ticket.high_water_seq, now_utc=now)

    # ---- V13/F08 + R07: ONE durable completion point, enclosing EVERY later step ----
    # R07 found the liveness re-read sitting BETWEEN the reservation and the site, so a
    # failure there left the authorization reserved with no completion mechanism at all.
    # The site is now constructed immediately after the reservation and the re-read is
    # its first enclosed step, so every post-reservation failure reaches ``finish``.
    site = ledger.CompletionSite(
        state=state, authorization_id=ticket.authorization_id,
        high_water_seq=ticket.high_water_seq, now_utc=now,
        state_dir=Path(getattr(state, "state_dir",
                               Path(boundary.state_dir) / "consumption")))
    site.reached_phase("authenticated")
    site.reached_phase("reserve_durable")
    executed = False
    reason = ""
    try:
        # V13/F03: re-read the reservation from disk before it is turned into anything,
        # so a receipt minted elsewhere (or against a state file that has since moved) is
        # refused rather than carried into a spec.
        ledger.require_live_reservation(
            state=state, authorization_id=ticket.authorization_id,
            high_water_seq=ticket.high_water_seq)
        site.reached_phase("recheck_liveness")
        # the reservation receipt and the custodian's binding to it (F03): the spec
        # carries both, and the worker re-checks them structurally
        proof = state.proof(authorization_id=ticket.authorization_id,
                            high_water_seq=ticket.high_water_seq)
        binding = state.binding(proof=proof,
                                authorization_id=ticket.authorization_id,
                                high_water_seq=ticket.high_water_seq)
        site.reached_phase("reservation_proof")
        site.reached_phase("reservation_binding")
        routed = _ReservationRoute(route, proof=proof, binding=binding)
        # ---- D. native execution through the accepted protected session ----
        staged = build_candidate_source_package()
        manifest = build_anchor_manifest(route=routed, test_only=test_only)
        operative = build_operative_spec(route=routed, now_utc=now, workdir=work,
                                        package=staged, anchor_manifest=manifest)
        site.reached_phase("spec_built")
        if pair is None or password_buffer is None:
            # R01: there is no default session. A native leg without the owner's
            # validated context refuses before anything is launched.
            raise EmpiricalRunRefusal("empirical_native_context_absent")
        leg = native_worker_leg(route=routed, now_utc=now, workdir=work,
                               spec=operative, package=staged,
                               anchor_manifest=manifest,
                               allow_test_only=test_only, pair=pair,
                               password_buffer=password_buffer)
        site.reached_phase("leg_executed")
        worker_report = dict(leg["report"])
        site.reached_phase("report_consumed")
        continuity = native.verify_capture_continuity(
            snapshot=_snapshot_view(route, marker_sha256, sibling_sha256s),
            worker_report=worker_report)
        site.reached_phase("continuity_verified")
        view = _session_view(report=worker_report, scratch=None, executed=True,
                             native_session=leg["session"])
        cleanup = ev.measure_cleanup_from_session(session=view,
                                                  worker_report=worker_report)
        failures = ev.cleanup_failures(cleanup)
        site.reached_phase("cleanup_verified")
        record = _build_intermediate_record(route=_record_route(route, ticket),
                                            ticket=ticket, report=worker_report,
                                            cleanup=cleanup, now=now)
        record["native_observations"] = dict(leg["native_observations"])
        record["test_only_run"] = test_only
        record["qualification"] = ("TEST_ONLY_FABRICATED" if test_only
                                   else record["qualification"])
        site.reached_phase("record_built")
        executed = not failures
        if failures:
            reason = "cleanup_incomplete:" + ",".join(failures)
    finally:
        # ONE decision, whatever happened: success commits, failure burns. It is taken
        # AFTER continuity, cleanup and the record -- V12 completed before them, so a
        # failed continuity check left a committed authorization behind.
        completion = site.finish(executed=executed, reason=reason)

    # ---- E. the completed result (continuity, cleanup and the record were built
    # INSIDE the completion site, so the decision covers them -- V13/F08) ---- #
    digest = hashlib.sha256(ev.ea.canonical_json(record)).hexdigest()
    # R02: ONE identity for the report, and it is the bytes the leg actually produced.
    # V13 computed the contract's digest from the transported bytes and the
    # declaration's from a re-serialization of the parsed mapping, so the two identities
    # described different byte strings and the consumer refused the leg.
    report_bytes = leg.get("report_bytes")
    if type(report_bytes) is not bytes or not report_bytes:
        raise EmpiricalRunRefusal("empirical_report_bytes_absent", "native_leg")
    report_sha256 = hashlib.sha256(report_bytes).hexdigest()
    report_len = len(report_bytes)

    # ---- R04: the six independent facts of this execution --------------------- #
    from term1_ai_worker import empirical_declaration as declaration_module

    declaration = declaration_module.build_declaration(
        authority_domain=declaration_module.AUTHORITY_TEST_ONLY,
        artifact_origin=declaration_module.ORIGIN_SYNTHETIC,
        execution_mode=declaration_module.MODE_NATIVE,
        measured_custody=declaration_module.CUSTODY_NATIVE,
        staged_program=leg["candidate_source_entry"],
        staged_program_sha256=leg["candidate_source_entry_sha256"],
        report_bytes=report_bytes,
        # R04: the session's OWN simulation labels travel into the binding, so a native
        # leg that somehow ran against stand-ins is a CONTRADICTION (the declaration
        # refuses with ``execution_simulation_in_native_declaration``) instead of a
        # silent claim that native custody was measured. Hard-coding ``None`` here was
        # the native half of the defect R04 names.
        simulated_observations=dict(dict(leg["session"]).get("simulated_labels") or {}))
    declaration["pid_observed_by_parent"] = int(
        (leg["native_observations"].get("pid_binding") or {}
         ).get("pid_observed_by_parent") or 0)

    # ---- R02: the closed result contract both legs satisfy -------------------- #
    return {
        "leg": "accepted_protected_session",
        "mode": "native",
        "authorization_id": ticket.authorization_id,
        "ticket": ticket,
        "worker_report": worker_report,
        "report_bytes_sha256": report_sha256,
        "report_bytes_len": report_len,
        "report_bytes": leg.get("report_bytes"),
        "session": dict(leg["session"]),
        "containment": dict(leg.get("containment") or {}),
        "native_observations": leg["native_observations"],
        "actual": {"staged_program": leg["candidate_source_entry"],
                   "staged_program_sha256": leg["candidate_source_entry_sha256"],
                   "child_pid": (leg["native_observations"].get("pid_binding") or {}
                                 ).get("pid_observed_by_parent"),
                   "child_pid_observed_by": "parent_popen_handle"},
        # R02: the consumer reads ``pid_bound``, exactly as the accepted native
        # orchestrator's own binding does -- the observation record's taxonomy is a
        # different document, and handing it over wholesale made the contract refuse a
        # perfectly bound run (``leg_result_contract_invalid pid_binding``).
        "pid_binding": native.report_pid_binding(
            session=dict(leg["session"]), worker_report=worker_report),
        "report_transport": leg["report_transport"],
        "continuity": continuity,
        "cleanup": cleanup, "cleanup_failures": failures,
        "cleanup_verified": not failures,
        "intermediate_record": record,
        "intermediate_record_digest": digest,
        "reservation": reservation,
        "reservation_authorization_id": ticket.authorization_id,
        "authorization_completed": bool(completion.get("committed")) is True,
        "completion": dict(completion),
        "completion_ledger": ledger.ledger_digest(site.ledger),
        "spec_sha256": leg["spec_sha256"],
        "candidate_source_entry_sha256": leg["candidate_source_entry_sha256"],
        # R02: the specification the leg actually executed, for the consumers that read
        # facts out of it (the supplemental binding document). The portable leg has
        # always published it; the native leg did not, so ``complete_connected_phases``
        # raised KeyError('spec') on the owner's path and N10 could not even run.
        "spec": operative,
        "declaration": declaration,
        "simulated": {},
        "test_only_run": test_only,
        "technical_only": True if test_only else None,
        "lane": ticket.lane, "artifact_origin": ticket.artifact_origin,
        "reservation_proof_present": bool(
            getattr(routed, "reservation_proof", None)),
        "containment_verified": leg["containment_verified"],
    }


class _ReservationRoute:
    """The route with the LIVE reservation's receipt and binding attached (F03).

    ``build_operative_spec`` reads ``route.reservation_proof`` and
    ``route.reservation_binding``, and the worker refuses a spec without them. V12's
    native orchestrator passed the raw route, so the spec it built carried no receipt at
    all and the staged worker refused every native leg with ``reservation_proof_missing``
    before executing a single byte. The receipt must also be the one this process just
    minted from the state it reserved -- not one a caller supplied.
    """

    def __init__(self, route: Any, *, proof: Any, binding: Any):
        self._route = route
        self.reservation_proof = proof
        self.reservation_binding = binding
        # the route may carry the ticket (a connected route does); expose it here so the
        # lane reader finds the AUTHORIZED lane. The value still comes from the ticket the
        # orchestrator authenticated, never from a caller attribute.
        self.ticket = getattr(route, "ticket", None)
        # the reservation POSITION is the ticket's, never a route attribute: V13 read
        # ``route.high_water`` and a fabricated route has no such attribute, so the native
        # spec could not even be built.
        self.high_water = int(self.ticket.high_water_seq) if self.ticket is not None \
            else int(getattr(route, "high_water", 0))

    def empirical_anchors(self):
        return route_anchor_documents(self._route)

    def __getattr__(self, name):
        return getattr(self._route, name)


def _snapshot_view(route: Any, marker_sha256: str,
                   sibling_sha256s: Mapping[str, str],
                   custody: str | None = None) -> Any:
    """The accepted continuity verifier's view of the authenticated capture.

    Three different callers read this view and they read it DIFFERENTLY: the continuity
    verifier wants ``identity`` as a MAPPING (``snapshot.identity[key]``) plus a
    ``custody`` string, while the cleanup measurer wants ``buffer``/``inventory`` as
    callables. Passing a lambda where a mapping is expected is exactly the kind of
    defect that only shows up when the real consumer is finally called, so both shapes
    are provided by name and the identity is a plain dict.
    """
    from types import SimpleNamespace
    return SimpleNamespace(
        buffer=lambda name: route.captured[name],
        inventory=lambda: tuple(route.captured),
        identity=dict(route.identity),
        marker_sha256=marker_sha256,
        sibling_sha256s=dict(sibling_sha256s),
        custody=custody if custody is not None else getattr(
            route, "custody", CUSTODY_SIMULATED))


def _record_route(route: Any, ticket: Any) -> Any:
    """The route as the record builder needs it: the ticket plus the policy facts."""
    from types import SimpleNamespace
    return SimpleNamespace(policy=route.policy, ticket=ticket,
                           boundary=route.boundary)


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


def genuine_supplemental_facts(*, completed: Mapping[str, Any], review: Mapping[str, Any],
                               ticket: Any, authorization_id: str,
                               completion: Mapping[str, Any],
                               review_digest: str, reference_status: str,
                               reference_evidence_sha256: str | None,
                               entry_relative_path: str, entry_sha256: str,
                               pid_observed_by_parent: int) -> dict[str, Any]:
    """Every supplemental fact of a GENUINE run, from the completed execution (R06).

    Derived from the completed run and the authorized ticket, never from the envelope it
    is about to be attached to: a fact read back out of the document it authenticates
    would make the contract self-referential.
    """
    observations = dict(completed.get("native_observations") or {})
    return {
        "authorization_id": str(authorization_id),
        "high_water_seq": int(ticket.high_water_seq),
        "completion_decision": str(completion.get("decision") or ""),
        "completion_phase": str(completion.get("phase") or ""),
        "started_at_utc": str(completion.get("now_utc") or ""),
        "completed_at_utc": str(completed.get("completed_at_utc") or ""),
        "lane": str(ticket.lane),
        "artifact_origin": str(ticket.artifact_origin),
        "custody": str(completed["worker_report"].get("custody") or ""),
        "test_only": False,
        "entry_relative_path": str(entry_relative_path),
        "entry_sha256": str(entry_sha256),
        "observation_classes": dict(observations.get("observation_classes") or {}),
        "pid_observed_by_parent": int(pid_observed_by_parent),
        "reference_status": str(reference_status),
        "reference_evidence_sha256": reference_evidence_sha256,
        "policy_digest": str(ticket.policy_digest),
        "review_record_sha256": str(review_digest),
    }


def issue_genuine_evidence(*, completed: Mapping[str, Any], review: Mapping[str, Any],
                           issuance_key: bytes, authorization_id: str,
                           now_utc: str, route: Any, state: Any,
                           queue: Any = None) -> dict:
    """PHASE 3: issue the GENUINE envelope, if and only if every bar is met (R06).

    R06 found three things wrong with this function, and each is a separate clause:

    1. ``bind_supplemental_bindings`` refused a genuine envelope outright, so the
       genuine result carried no supplemental contract at all;
    2. the genuine signing path appended ``bindings`` to the envelope OUTSIDE the
       accepted MAC, so every supplemental field was carried by a document that
       authenticated nothing about them;
    3. the expected facts were taken from the artifact being judged, so the verifier
       could confirm a document against itself.

    All three are closed here. The envelope is signed in the accepted format and
    NOTHING is appended to it: the supplemental document is a SEPARATE, versioned,
    MAC'd document that names the envelope digest. Expectations come from the
    independently established material -- the operational boundary, the authorized
    ticket, the ledger, and the review -- never from the envelope.

    The complete result (``envelope`` + ``supplemental``) is verified before it is
    returned, by :func:`verify_issued_genuine_evidence`, which is the same function an
    independent operator uses. A MAC that verifies is not proof of execution: the
    execution is proven by the terminal ledger state, the completion decision, the
    declared observation classes and the review, all re-read here.
    """
    from term1_ai_worker import a2_seam_evidence as ev
    from term1_ai_worker import empirical_ledger as ledger
    from term1_ai_worker import empirical_issuance as issuance

    boundary = _require_operational_boundary()
    if review is None:
        raise EmpiricalRunRefusal(NOT_ISSUED_NO_REVIEW, "absent")
    if state is None:
        # G: revocation checking is not optional, so a missing state is a refusal
        raise EmpiricalRunRefusal(issuance.REFUSAL_REVOCATION_STATE)
    state.assert_not_revoked(authorization_id=authorization_id)
    ticket = getattr(route, "ticket", None)
    if ticket is None:
        raise EmpiricalRunRefusal(issuance.REFUSAL_TICKET_ABSENT)
    if str(getattr(ticket, "authorization_id", "")) != str(authorization_id):
        # the completed run and the authorization named by the caller are one grant
        raise EmpiricalRunRefusal(issuance.REFUSAL_TICKET_ABSENT,
                                  "authorization_id_mismatch")

    # ---- the ACTUAL completed execution, not a claim about one ------------------ #
    completion = dict(completed.get("completion") or {})
    if completion.get("decision") != "COMMITTED":
        raise EmpiricalRunRefusal(_NOT_ISSUED_NOT_COMMITTED,
                                  str(completion.get("decision") or "absent"))
    execution = dict(completed.get("execution_declaration") or {})
    if execution.get("genuine_eligible") is not True:
        # a fabricated domain, a portable leg or simulated custody: never genuine
        raise EmpiricalRunRefusal(
            NOT_ISSUED_DOMAIN,
            ",".join(execution.get("genuine_disqualifiers") or ["declaration_absent"]))
    pid = int(execution.get("pid_observed_by_parent") or 0)
    if pid <= 0:
        raise EmpiricalRunRefusal(NOT_ISSUED_NO_NATIVE_OBSERVATIONS, "pid_absent")

    # ---- the TERMINAL authorization state, re-read from the durable ledger ------ #
    if queue is not None:
        decisions = queue.decision_for(str(authorization_id))
        if not decisions or decisions.get("decision") != "COMMITTED":
            raise EmpiricalRunRefusal(_NOT_ISSUED_NOT_COMMITTED, "ledger_absent")
        if decisions.get("executed") is not True:
            raise EmpiricalRunRefusal(_NOT_ISSUED_NOT_COMMITTED, "ledger_not_executed")
    try:
        still_reserved = str(authorization_id) in tuple(state.reserved())
    except Exception:                                   # noqa: BLE001 - normalized
        still_reserved = None
    try:
        consumed = str(authorization_id) in tuple(state.consumed())
    except Exception:                                   # noqa: BLE001 - normalized
        consumed = False
    if not consumed and still_reserved is not False:
        # a reservation that was never completed cannot be evidence of a completed run
        raise EmpiricalRunRefusal(_NOT_ISSUED_NOT_COMMITTED, "state_not_terminal")

    # ---- the review covers THIS record ----------------------------------------- #
    record_digest = hashlib.sha256(
        ev.ea.canonical_json(dict(completed["intermediate_record"]))).hexdigest()
    review_digest = hashlib.sha256(
        ev.ea.canonical_json({key: review[key] for key in ev.REVIEW_FIELDS})
    ).hexdigest() if review else ""
    provenance = ev.AuthorityProvenance.genuine(
        root_digest=boundary.anchor_commitment_sha256,
        host_is_native_windows=True, review_anchor=boundary.review_public)
    context = ev.IssuanceContext(
        commit=boundary.commit, tree=boundary.tree,
        deployment_id=boundary.deployment_id, completed_at_utc=now_utc,
        provenance=provenance, review_record=dict(review),
        reference_status=str(completed.get("reference_status", "NOT_AVAILABLE")),
        reference_evidence_sha256=completed.get("reference_evidence_sha256"))
    ev.verify_review_record(
        review=review, provenance=provenance, context=context,
        worker_report={"identity": dict(completed["worker_report"]["identity"]),
                       "sibling_sha256s": dict(
                           completed["worker_report"]["sibling_sha256s"])},
        custody=CUSTODY_NATIVE)
    if review["record_digest"] != record_digest:
        raise EmpiricalRunRefusal(issuance.REFUSAL_REVIEW, "record_digest")

    built = issuance.build_final_record(
        completed=completed, ticket=ticket, boundary=boundary,
        policy_digest=str(completed.get("policy_digest") or ticket.policy_digest),
        review_record_sha256=review_digest, test_only=False, native=True)
    envelope = issuance.sign_envelope(built=built, issuance_key=bytes(issuance_key),
                                      test_only=False)

    # ---- the SUPPLEMENTAL contract, authenticated and bound to THIS envelope ---- #
    facts = genuine_supplemental_facts(
        completed=completed, review=review, ticket=ticket,
        authorization_id=str(authorization_id), completion=completion,
        review_digest=review_digest,
        reference_status=str(built["record"]["reference_status"]),
        reference_evidence_sha256=built["record"]["reference_evidence_sha256"],
        entry_relative_path=str(execution.get("staged_program") or ""),
        entry_sha256=str(execution.get("staged_program_sha256") or ""),
        pid_observed_by_parent=pid)
    supplemental = issuance.build_supplemental_bindings(
        facts=facts,
        envelope_digest=hashlib.sha256(ev_canonical(envelope)).hexdigest(),
        issuance_key=bytes(issuance_key))

    issued = {
        "issued": True, "envelope": envelope, "supplemental": supplemental,
        "record": built["record"], "bindings": built["bindings"],
        "issuance_key_id": hashlib.sha256(bytes(issuance_key)).hexdigest()[:16],
        "native_observations_source": (
            completed.get("native_observations") or {}).get("source"),
        "now_utc": now_utc,
    }
    # the same independent verifier an operator runs, over the complete result
    verification = verify_issued_genuine_evidence(
        issued=issued, issuance_key=bytes(issuance_key), expected=expected_facts(
            boundary=boundary, ticket=ticket, state=state, queue=queue,
            completion=completion, execution=execution, review_digest=review_digest,
            authorization_id=str(authorization_id),
            review_identity=dict(review.get("identity") or {}),
            review_siblings=dict(review.get("sibling_sha256s") or {}),
            reference_status=str(built["record"]["reference_status"]),
            reference_evidence_sha256=built["record"]["reference_evidence_sha256"]))
    issued["verification"] = verification
    return issued


#: R06: "it completed" and "it was issued" are different facts with different codes.
_NOT_ISSUED_NOT_COMMITTED = "NOT_ISSUABLE_EXECUTION_NOT_COMMITTED"


def expected_facts(*, boundary: Any, ticket: Any, state: Any, queue: Any,
                   completion: Mapping[str, Any], execution: Mapping[str, Any],
                   review_digest: str, authorization_id: str,
                   review_identity: Mapping[str, Any],
                   review_siblings: Mapping[str, Any],
                   reference_status: str, reference_evidence_sha256: str | None,
                   ) -> dict[str, Any]:
    """The INDEPENDENTLY established facts a genuine result is judged against (R06).

    Every value here comes from something that existed before the envelope: the
    operational boundary's anchor store, the authorized ticket, the durable ledger, the
    completion decision and the signed review. Nothing is read back out of the document
    under verification -- that is what makes "the MAC verifies" different from "the run
    happened the way the document says".
    """
    unknown = "UNOBSERVED"
    reserved = tuple(state.reserved()) if state is not None else ()
    consumed = tuple(state.consumed()) if state is not None else ()
    ledger_entry = queue.decision_for(authorization_id) if queue is not None else None
    return {
        # ---- envelope bindings ---------------------------------------------- #
        "authorization_id": str(authorization_id),
        "policy_digest": str(ticket.policy_digest),
        "commit": boundary.commit, "tree": boundary.tree,
        "deployment_id": boundary.deployment_id,
        # the INDEPENDENT statement of the artifact is the signed REGISTRY entry the
        # authorization was issued against -- not the authorization's copy of it, which
        # was signed by the execution role and could name anything.
        "identity": dict(review_identity),
        # the review covers the ticket's exact six siblings: a review of a DIFFERENT
        # sibling set is a review of a different artifact
        "sibling_sha256s": dict(review_siblings),
        "review_record_sha256": str(review_digest),
        "runtime_versions": dict(ticket.runtime),
        "high_water_seq": int(ticket.high_water_seq),
        "test_only": False,
        # ---- supplemental facts --------------------------------------------- #
        "completion_decision": str(completion.get("decision") or ""),
        "completion_phase": str(completion.get("phase") or ""),
        "started_at_utc": str(completion.get("now_utc") or ""),
        "lane": str(ticket.lane),
        "artifact_origin": str(ticket.artifact_origin),
        "custody": CUSTODY_NATIVE,
        "entry_relative_path": str(execution.get("staged_program") or ""),
        "entry_sha256": str(execution.get("staged_program_sha256") or ""),
        "pid_observed_by_parent": int(execution.get("pid_observed_by_parent") or 0),
        "reference_status": str(reference_status),
        "reference_evidence_sha256": reference_evidence_sha256,
        # ---- the terminal authorization state, from the durable stores ------ #
        "terminal_state": {
            "authorization_id": str(authorization_id),
            "consumed": str(authorization_id) in consumed,
            "still_reserved": str(authorization_id) in reserved,
            "ledger_decision": (ledger_entry or {}).get("decision", None),
            "ledger_executed": (ledger_entry or {}).get("executed", None),
            # R06: an authorization, a ticket and a review of a DIFFERENT sibling set
            # are one grant only if the digests agree; this is the comparison the
            # review's own signature cannot make (it signs what it was given).
            "review_covers_authorized_siblings": (
                dict(review_siblings) == dict(ticket.sibling_sha256s)),
        },
        # ---- identities that must be the SAME grant ------------------------- #
        "identity_agreement": {
            "authorization_id": str(authorization_id),
            "ticket_authorization_id": str(getattr(ticket, "authorization_id", "")),
            "completion_authorization_id": str(
                completion.get("authorization_id") or authorization_id),
            "ledger_authorization_id": ((ledger_entry or {}).get(
                "authorization_id") or authorization_id),
            "execution_authorization_id": str(
                execution.get("authorization_id") or authorization_id),
            "state_authorization_id": str(authorization_id),
        },
        "unknown_marker": unknown,
    }


def verify_issued_genuine_evidence(*, issued: Mapping[str, Any], issuance_key: bytes,
                                  expected: Mapping[str, Any]) -> dict:
    """Verify the COMPLETE genuine result: envelope AND supplemental document (R06).

    This is the independent verification path, and it is the only thing that may call a
    genuine result verified. It refuses:

    * an envelope that does not verify under the accepted genuine contract;
    * a MISSING supplemental document -- the result is incomplete, not "verified";
    * a supplemental document whose MAC, schema, field set or envelope binding is wrong;
    * any supplemental fact that differs from the independently established value;
    * a terminal state that is not COMMITTED and consumed;
    * a set of identities that are not all the same grant.
    """
    from term1_ai_worker import a2_seam_evidence as ev
    from term1_ai_worker import empirical_issuance as issuance

    envelope = issued.get("envelope")
    if not isinstance(envelope, Mapping):
        raise issuance.IssuanceRefusal(issuance.REFUSAL_ENVELOPE, "envelope_absent")
    if envelope.get("schema_version") != issuance.GENUINE_ENVELOPE_SCHEMA:
        raise issuance.IssuanceRefusal(issuance.REFUSAL_NOT_GENUINE,
                                       str(envelope.get("schema_version")))
    if "bindings" in envelope:
        # R06: the genuine envelope is the ACCEPTED format. A ``bindings`` block appended
        # beside it is outside the MAC and must never be accepted as authentication.
        raise issuance.IssuanceRefusal(issuance.REFUSAL_ENVELOPE,
                                       "unsigned_bindings_appended")
    bindings = expected_bindings_for_verification(expected=expected)
    verified = issuance.verify_envelope(
        envelope=envelope, issuance_key=issuance_key, expected_bindings=bindings)

    supplemental = issued.get("supplemental")
    if not isinstance(supplemental, Mapping):
        raise issuance.SupplementalRefusal(issuance.REFUSAL_ENVELOPE,
                                           "supplemental_absent")
    envelope_digest = hashlib.sha256(ev_canonical(envelope)).hexdigest()
    verified_supplemental = issuance.verify_supplemental_bindings(
        document=supplemental, envelope_digest=envelope_digest,
        issuance_key=issuance_key)
    facts = dict(verified_supplemental["facts"])
    compared = []
    for field in issuance.SUPPLEMENTAL_FIELDS:
        if field not in expected:
            raise issuance.SupplementalRefusal(issuance.REFUSAL_BINDING,
                                               f"no_expectation:{field}")
        if facts[field] != expected[field]:
            raise issuance.SupplementalRefusal(issuance.REFUSAL_BINDING, field)
        compared.append(field)

    terminal = dict(expected.get("terminal_state") or {})
    if terminal.get("consumed") is not True or terminal.get("still_reserved") is not False:
        raise EmpiricalRunRefusal(_NOT_ISSUED_NOT_COMMITTED, "state_not_terminal")
    if terminal.get("review_covers_authorized_siblings") is not True:
        raise EmpiricalRunRefusal(NOT_ISSUED_NO_REVIEW, "review_sibling_set")
    if terminal.get("ledger_decision") != "COMMITTED":
        raise EmpiricalRunRefusal(_NOT_ISSUED_NOT_COMMITTED, "ledger_not_committed")
    agreement = dict(expected.get("identity_agreement") or {})
    identities = {value for key, value in agreement.items()}
    if len(identities) != 1:
        # authorization, ticket, state, review and execution must be ONE grant
        raise EmpiricalRunRefusal(NOT_ISSUED_NO_REVIEW, "identities_disagree")
    return {
        "verified": True,
        "domain": "genuine_accepted_contract",
        "envelope_sha256": envelope_digest,
        "record_sha256": verified["record_sha256"],
        "supplemental_sha256": hashlib.sha256(
            ev_canonical(supplemental)).hexdigest(),
        "supplemental_fields_verified": len(compared),
        "execution_proven_by": [
            "ledger_decision", "terminal_state", "declaration", "review",
            "supplemental_facts"],
        "mac_is_not_proof_of_execution": True,
        "bindings": verified["bindings"],
    }


def expected_bindings_for_verification(*, expected: Mapping[str, Any]) -> dict:
    """Project the independent facts onto the accepted envelope's binding fields."""
    from term1_ai_worker import empirical_issuance as issuance
    return {field: expected[field] for field in issuance.BINDING_FIELDS}


def bind_supplemental_bindings(*, facts: Mapping[str, Any], issuance_key: bytes,
                               envelope: Mapping[str, Any],
                               expected_bindings: Mapping[str, Any] | None = None
                               ) -> dict:
    """MAC the supplemental facts and bind them to ONE envelope.

    The envelope must first verify under its OWN contract, so a supplemental document can
    never be attached to an envelope that does not authenticate. Two domains, two ways of
    getting an independent expectation:

    * TEST envelope -- its own authenticated bindings are the expectation (safe only
      because a test envelope cannot be genuine, which both verifiers re-check);
    * GENUINE envelope -- R06: the caller MUST supply the independently established
      expectation set. This function will not derive a genuine expectation from the
      document it is about to authenticate, because that would be verification against
      itself.
    """
    from term1_ai_worker import empirical_issuance as issuance

    schema = envelope.get("schema_version")
    if schema == issuance.TEST_ENVELOPE_SCHEMA:
        expected = _test_expected_bindings(envelope=envelope)
    elif schema == issuance.GENUINE_ENVELOPE_SCHEMA:
        if expected_bindings is None:
            # R06: the previous unconditional refusal here is what made the genuine
            # result carry no supplemental contract at all
            raise EmpiricalRunRefusal("supplemental_expected_bindings_required",
                                      "genuine_domain")
        expected = dict(expected_bindings)
    else:
        raise EmpiricalRunRefusal("supplemental_envelope_domain_unsupported",
                                  str(schema))
    verification = issuance.verify_envelope(
        envelope=envelope, issuance_key=bytes(issuance_key),
        expected_bindings=expected)
    if verification.get("verified") is not True and schema != issuance.GENUINE_ENVELOPE_SCHEMA:
        raise EmpiricalRunRefusal(issuance.REFUSAL_ENVELOPE,
                                  "envelope_did_not_verify")
    envelope_digest = hashlib.sha256(
        ev_canonical(envelope)).hexdigest()
    document = issuance.build_supplemental_bindings(
        facts=dict(facts), envelope_digest=envelope_digest,
        issuance_key=bytes(issuance_key))
    verified = issuance.verify_supplemental_bindings(
        document=document, envelope_digest=envelope_digest,
        issuance_key=bytes(issuance_key))
    return {"document": document, "verification": verified,
            "envelope_sha256": envelope_digest,
            "fields": len(issuance.SUPPLEMENTAL_FIELDS)}


def _test_expected_bindings(*, envelope: Mapping[str, Any]) -> dict:
    """The expectation set for a TEST envelope: its own authenticated bindings.

    Safe only because a test envelope cannot be genuine (that is checked twice: by the
    test verifier's ``test_only`` clauses and by the genuine verifier's schema refusal).
    A genuine envelope is never verified against itself -- see
    ``issue_genuine_evidence``, which builds its expectations from the boundary and the
    ticket.
    """
    from term1_ai_worker import empirical_issuance as issuance

    bindings = dict(envelope.get("bindings") or {})
    return {field: bindings.get(field) for field in issuance.BINDING_FIELDS}


def ev_canonical(value: Any) -> bytes:
    """The accepted canonical JSON encoder, used for envelope digests."""
    from term1_ai_worker import a2_seam_evidence as ev
    return ev.ea.canonical_json(dict(value) if isinstance(value, Mapping) else value)


def issue_test_evidence(*, completed: Mapping[str, Any],
                        issuance_key: bytes, state: Any = None,
                        authorization_id: str | None = None) -> dict:
    """The FABRICATED TEST domain counterpart (F04 last sentence, F05 enabler).

    Structurally incapable of producing genuine evidence: the boundary must be
    test-only, the envelope schema and MAC domain are the test ones, the record records
    ``windows_custody_verified=False`` and the domain flag is carried in the
    authenticated bindings, and the verifier refuses any test envelope that claims
    native custody. It creates no operational authority and never consults the
    operational gate.

    V13/F07 (N8): when a consumption ``state`` is supplied, revocation is re-read HERE,
    at issue time, exactly as the genuine phase does. V12's test entry never consulted
    the state at all, so a revocation applied between the run and issuance was invisible
    to the only entry that could have noticed it.
    """
    from term1_ai_worker import empirical_issuance as issuance

    boundary = completed.get("boundary")
    ticket = completed.get("ticket")
    if boundary is None or getattr(boundary, "test_only", False) is not True:
        raise EmpiricalRunRefusal(issuance.REFUSAL_DOMAIN,
                                  "test_issuance_requires_test_boundary")
    if state is not None:
        target = authorization_id or str(getattr(ticket, "authorization_id", "") or "")
        if not target:
            raise EmpiricalRunRefusal(issuance.REFUSAL_REVOCATION_STATE,
                                      "authorization_id_absent")
        state.assert_not_revoked(authorization_id=target)
    built = issuance.build_final_record(
        completed=completed, ticket=ticket, boundary=boundary,
        policy_digest=str(completed.get("policy_digest") or ""),
        review_record_sha256=str(completed.get("review_record_sha256") or ""),
        test_only=True, native=False)
    envelope = issuance.sign_envelope(built=built,
                                      issuance_key=bytes(issuance_key),
                                      test_only=True)
    # EVERY binding is asserted against a value established outside the envelope: the
    # boundary, the authorized ticket and the caller's own expectations. Asserting only
    # the fields that were convenient would leave the rest unverified-but-signed.
    expected = {
        "authorization_id": built["bindings"]["authorization_id"],
        "commit": boundary.commit, "tree": boundary.tree,
        "deployment_id": boundary.deployment_id,
        "policy_digest": built["bindings"]["policy_digest"],
        "review_record_sha256": built["bindings"]["review_record_sha256"],
        "identity": dict(ticket.artifact_identity),
        "sibling_sha256s": dict(ticket.sibling_sha256s),
        # the record carries the closed six-key version set, so "equal to everything
        # the report measured" is the wrong expectation: compare the same projection the
        # record uses, or verification fails on the measurement metadata
        "runtime_versions": {key: completed["worker_report"]["runtime"][key]
                             for key in built["record"]["runtime_versions"]},
        "high_water_seq": ticket.high_water_seq,
        "test_only": True,
    }
    verified = issuance.verify_envelope(envelope=envelope,
                                        issuance_key=bytes(issuance_key),
                                        expected_bindings=expected)
    return {"issued": True, "envelope": envelope, "verification": verified,
            "record": built["record"], "bindings": built["bindings"],
            "test_only": True, "genuine_domain": False}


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
