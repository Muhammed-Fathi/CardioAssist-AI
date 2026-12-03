"""A2 SEAM CONNECTED — the one executable end-to-end path (candidate; R01–R06).

    authenticated (native-capable) capture
      -> independently pinned identity
      -> immutable authenticated bytes
      -> verified scoped authorization
      -> isolated worker process
      -> runtime measured INSIDE the worker
      -> one byte-only deserialization
      -> complete scientific + refusal verification
      -> measured cleanup
      -> verified sanitized evidence envelope

Design points that came directly from Central's R01–R06 review:

* **R01** The worker — not the parent — verifies the authorization. The parent
  passes the signed grant and the *public* anchor across the boundary; the worker
  re-derives the artifact identity from the bytes, verifies the grant itself and
  mints its own single-use token. There is no callable loading path that accepts
  a snapshot and a lane: the only execution entry is :func:`run_connected`, and
  it refuses without a grant that the worker can verify.
* **R02** The runtime is measured inside the worker (`measure_runtime` in
  ``a2_seam_worker``), before deserialization. The parent never supplies a runtime
  to the worker, and a caller-supplied runtime cannot authorize anything.
* **R03** Capture uses the accepted native boundary with independently pinned
  manifest/source digests (see ``a2_seam.capture_and_authenticate``).
* **R04** Custody is returned by the capture boundary, not declared. Cleanup is
  measured (worker exit code, files left, buffers) rather than asserted. The
  record digest is explicitly labelled *unkeyed bookkeeping*; authenticity comes
  only from the signed envelope produced by the evidence boundary.
* **R05** The worker entry lives in ``a2_seam_worker``, not in a test module. The
  producer HMAC key never crosses into the worker.
* **R06** ``scientific=False`` refuses; the complete fixture inventory and every
  control are required; a technical-only runtime can never be issued.
"""
from __future__ import annotations

import hashlib
import multiprocessing as mp
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from term1_ai_worker import a2_seam as seam
from term1_ai_worker import a2_seam_evidence as evidence
from term1_ai_worker import a2_seam_trust as trust
from term1_ai_worker import a2_seam_worker as worker

CONNECTED_CANDIDATE = "A2-SEAM-CONNECTED-CANDIDATE-V1"
STATE = "CANDIDATE"
OPERATIONAL_EFFECT = "NONE"

REFUSAL_NO_ANCHORS = "trust_anchors_absent"
REFUSAL_NO_CAPTURE = "capture_absent"
REFUSAL_WORKER_FAILED = "worker_failed"
REFUSAL_WORKER_TIMEOUT = "worker_timeout"
REFUSAL_WORKER_REFUSED = "worker_refused"
REFUSAL_ALREADY_CONSUMED = "authorization_already_consumed"
REFUSAL_EVIDENCE = "evidence_not_issued"
REFUSAL_HISTORICAL = seam.REFUSAL_HISTORICAL


class ConnectedRefusal(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(code)
        self.code = code
        self.detail = detail


def _scratch_root(anchors: trust.TrustAnchors) -> Path:
    return Path(anchors.state_dir) / "worker_scratch"


# --------------------------------------------------------------------------- #
# Process supervision: the worker is a real child, its exit is measured
# --------------------------------------------------------------------------- #

def _spawn_worker(brief: worker.WorkerBrief, *, timeout: float) -> dict:
    """Run the real worker entry in a spawned child and measure it."""
    context = mp.get_context("spawn")
    parent, child = context.Pipe(duplex=False)
    process = context.Process(target=worker.worker_main, args=(child, brief),
                              name="term1-a2-seam-worker", daemon=True)
    process.start()
    child.close()
    message: dict
    try:
        if not parent.poll(timeout):
            raise ConnectedRefusal(REFUSAL_WORKER_TIMEOUT)
        message = parent.recv()
    finally:
        parent.close()
        process.join(timeout)
        if process.is_alive():                      # pragma: no cover - defensive
            process.terminate()
            process.join(timeout)
    if process.exitcode != 0:
        raise ConnectedRefusal(REFUSAL_WORKER_FAILED,
                               f"exitcode={process.exitcode}")
    return {**message, "exit_code": process.exitcode,
            "child_pid_seen_by_parent": process.pid,
            "_process": process}


# --------------------------------------------------------------------------- #
# The connected run
# --------------------------------------------------------------------------- #

@dataclass(frozen=True, slots=True)
class ConnectedResult:
    status: str
    lane: str
    custody: str
    authorization_id: str
    worker_report: Mapping
    cleanup: Mapping
    controls: Mapping
    envelope: Mapping | None
    evidence_class: str | None
    record_digest: str
    governance: Mapping
    state: str = STATE
    operational_effect: str = OPERATIONAL_EFFECT


def run_connected(*, bundle_dir: Path, trusted_root: Path, pinned: Any,
                  anchors: trust.TrustAnchors | None, grant: Mapping | None,
                  issuance_context: evidence.IssuanceContext | None = None,
                  native: bool = False,
                  scientific: bool = True,
                  allow_historical: bool = False,
                  clock: "Any | None" = None,
                  timeout: float = 600.0) -> ConnectedResult:
    """The single connected execution path. Every refusal happens before a load.

    C01: the time is taken from the configured trusted clock (never from a caller
    string), the authorization is durably RESERVED before the worker is spawned,
    and a failed execution burns the reservation rather than restoring it. There is
    no way to execute without a durable reservation.
    """
    if anchors is None:
        raise ConnectedRefusal(REFUSAL_NO_ANCHORS)
    if grant is None:
        raise ConnectedRefusal(worker.REFUSAL_AUTH_ABSENT)
    if not scientific:
        # R06: a run without the battery is never issuable, so never started.
        raise ConnectedRefusal(worker.REFUSAL_SCIENCE_INCOMPLETE)

    # 1-3: capture, authenticate, freeze, and check the INDEPENDENTLY pinned identity
    snapshot = seam.capture_and_authenticate(
        bundle_dir=Path(bundle_dir), trusted_root=Path(trusted_root),
        signing_key=anchors.producer_hmac_key, pinned=pinned, native=native)

    # D9: the historical lane stays closed; the contemporary empirical lane is
    # the only non-synthetic lane, and it must be asked for explicitly.
    if snapshot.lane == seam.LANE_HISTORICAL:
        if not allow_historical:
            raise ConnectedRefusal(REFUSAL_HISTORICAL)
        raise ConnectedRefusal(
            REFUSAL_HISTORICAL,
            "contemporary_empirical_lane_not_ratified_for_this_build")

    # 4: the trusted measured clock, and the local state
    state = trust.ConsumptionState(anchors.state_dir)
    high_water = state.high_water()
    consumed = state.consumed()
    reserved = state.reserved()
    revoked = state.revoked()
    authorization_id = grant.get("authorization_id") if isinstance(grant, Mapping) else None
    if not isinstance(authorization_id, str) or not authorization_id:
        raise ConnectedRefusal(worker.REFUSAL_AUTH_INVALID)
    if authorization_id in consumed or authorization_id in reserved:
        raise ConnectedRefusal(REFUSAL_ALREADY_CONSUMED)
    if authorization_id in revoked:
        raise ConnectedRefusal(worker.REFUSAL_AUTH_REVOKED)
    now_utc = trust.trusted_now(clock=clock)
    high_water_seq = grant.get("high_water_seq")
    if type(high_water_seq) is not int or high_water_seq <= 0:
        raise ConnectedRefusal(worker.REFUSAL_AUTH_INVALID)

    # 4b: DURABLE RESERVATION, exclusively locked, BEFORE any deserialization
    try:
        reservation_proof = state.reserve(
            authorization_id=authorization_id, high_water_seq=high_water_seq)
    except trust.TrustRefusal as refusal:
        if refusal.code in ("authorization_already_consumed",
                            "authorization_revoked"):
            raise ConnectedRefusal(REFUSAL_ALREADY_CONSUMED, refusal.code) from None
        raise ConnectedRefusal(worker.REFUSAL_AUTH_STALE, refusal.code) from None

    # T03: the CUSTODIAN authenticates the receipt MAC and proves the reservation is
    # live in the durable state BEFORE the worker is constructed. The worker's keyless
    # check is structural only; this is the cryptographic one, and the binding below
    # is what lets the worker re-check that the spec carries THIS reservation.
    try:
        verified = state.verify_reservation_proof(
            reservation_proof, authorization_id=authorization_id,
            high_water_seq=high_water_seq, authority_key=state.authority_key())
        if verified.get("receipt_authenticated") is not True:
            raise ConnectedRefusal(worker.REFUSAL_AUTH_INVALID,
                                   "reservation_not_authenticated")
        state.assert_live(authorization_id=authorization_id)
        if authorization_id not in state.reserved():
            raise ConnectedRefusal(worker.REFUSAL_AUTH_INVALID,
                                   "reservation_not_live")
    except trust.TrustRefusal as refusal:
        raise ConnectedRefusal(worker.REFUSAL_AUTH_INVALID, refusal.code) from None
    reservation_binding = state.reservation_binding(
        proof=reservation_proof, authorization_id=authorization_id,
        high_water_seq=high_water_seq)

    scratch = _scratch_root(anchors)
    scratch.mkdir(parents=True, exist_ok=True)
    brief = worker.WorkerBrief(
        captured={name: snapshot.buffer(name) for name in snapshot.inventory()},
        bundle_dir_name=snapshot.bundle_dir.name,
        lane=snapshot.lane,
        custody=snapshot.custody,
        grant=dict(grant),
        trust_anchors=anchors.worker_anchors(scratch_root=scratch),
        now_utc=now_utc,
        high_water=high_water,
        expected_commit=anchors.commit,
        expected_tree=anchors.tree,
        expected_deployment_id=anchors.deployment_id,
        excluded_owner_ids=tuple(anchors.excluded_owner_ids),
        revoked_authorization_ids=revoked,
        consumed_authorization_ids=consumed,
        scientific=scientific,
        reservation_proof=reservation_proof,
        reservation_binding=reservation_binding,
    )

    # 5-8: isolated worker, measured runtime, one load, full science.
    # A refusal or crash burns the reservation: a spent grant is never restored.
    try:
        outcome = _spawn_worker(brief, timeout=timeout)
    except BaseException:
        state.burn(authorization_id=authorization_id, reason="worker_interrupted")
        raise
    if outcome["status"] != "OK":
        state.burn(authorization_id=authorization_id,
                   reason=f"worker_{outcome.get('status', 'error')}")
        raise ConnectedRefusal(REFUSAL_WORKER_REFUSED,
                               outcome.get("code", "unknown"))
    report = outcome["report"]

    # 9: continuity against the parent's authenticated snapshot (R05)
    for key in worker.BOUND_IDENTITY_KEYS:
        if report["identity"][key] != snapshot.identity[key]:
            raise ConnectedRefusal(worker.REFUSAL_IDENTITY_MISMATCH)
    if dict(report["sibling_sha256s"]) != dict(snapshot.sibling_sha256s):
        raise ConnectedRefusal(worker.REFUSAL_SIBLING_MISMATCH)
    # Off-pin: the run is technical-only and may not produce evidence. The worker
    # decided this from its own measurement; the parent only enforces the
    # consequence (R02).
    if report["runtime"]["pins_match"] is False and issuance_context is not None:
        raise ConnectedRefusal(worker.REFUSAL_RUNTIME,
                               "off_pin_runtime_cannot_issue_evidence")

    # 10: measured cleanup
    cleanup = measure_cleanup(outcome=outcome, scratch=scratch,
                              process=outcome.get("_process"))
    controls = evidence.collect_controls(worker_report=report, cleanup=cleanup)
    controls["worker_identity_continuous"] = True
    controls["authorization_verified_inside_worker"] = True
    missing = evidence.missing_controls(controls)

    # 11: revocation is rechecked at the EXECUTION boundary...
    if authorization_id in state.revoked():
        state.burn(authorization_id=authorization_id, reason="revoked_after_exec")
        raise ConnectedRefusal(worker.REFUSAL_AUTH_REVOKED, "revoked_during_execution")

    # ...and the reservation is promoted to consumed. No bypass exists.
    state.commit(authorization_id=report["authorization"]["authorization_id"],
                 high_water_seq=report["authorization"]["high_water_seq"])

    # 12: issuance only when it was requested AND nothing is missing. A run with
    # no issuance context is still a valid measured run; it simply issues nothing.
    envelope = None
    evidence_class = None
    if issuance_context is not None and missing:
        raise ConnectedRefusal(REFUSAL_EVIDENCE, ",".join(missing))
    if issuance_context is not None:
        # Revocation is checked at the ISSUANCE boundary too (C01).
        if authorization_id in state.revoked():
            raise ConnectedRefusal(worker.REFUSAL_AUTH_REVOKED,
                                   "revoked_before_issuance")
        envelope = evidence.issue_envelope(
            worker_report=report, cleanup=cleanup, context=issuance_context,
            provenance=issuance_context.provenance,
            custody=snapshot.custody,
            issuance_key=anchors.evidence_issuance_key,
            authorization_id=report["authorization"]["authorization_id"],
            review_record=issuance_context.review_record)
        evidence_class = envelope.get("domain")

    record_digest = hashlib.sha256(
        b"cardioassist.term1.a2.connected-run/v1\x00" + seam._canonical({
            "identity": report["identity"], "siblings": report["sibling_sha256s"],
            "authorization_id": report["authorization"]["authorization_id"],
            "trace": report["trace"], "science": report["science"],
            "controls": controls, "cleanup": cleanup,
        })).hexdigest()

    return ConnectedResult(
        status="EXECUTED", lane=snapshot.lane, custody=snapshot.custody,
        authorization_id=report["authorization"]["authorization_id"],
        worker_report=report, cleanup=cleanup, controls=controls,
        envelope=envelope, evidence_class=evidence_class,
        record_digest=record_digest, governance=dict(seam.GOVERNANCE_CONSTANTS))


def measure_cleanup(*, outcome: Mapping, scratch: Path,
                    process: "Any | None" = None) -> dict:
    """MEASURED cleanup (C05). Fixed claims are removed.

    * ``processes_left`` is the number of live children actually observed, not 0.
    * ``buffers_released`` is inferred from the child having exited.
    * ``database_opened`` is reported as a STRUCTURAL guarantee (the module imports
      no database and opens no connection) and labelled as such, never as a
      runtime observation.
    """
    leftover = []
    if Path(scratch).exists():
        leftover = [str(p.relative_to(scratch)) for p in Path(scratch).rglob("*")]
    alive = 0
    if process is not None:
        try:
            alive = 1 if process.is_alive() else 0
        except Exception:
            alive = 0
    exited = outcome.get("exit_code") is not None
    return {
        "files_written": len(leftover),
        "leftover": leftover[:16],
        "processes_left": alive,
        "worker_exit_code": outcome.get("exit_code"),
        "worker_exit_code_zero": outcome.get("exit_code") == 0,
        "buffers_released": bool(exited and alive == 0),
        "database_opened": False,
        "database_basis": "STRUCTURAL_NO_DATABASE_IMPORT",
        "scratch_root": str(scratch),
        "measured": ["files_written", "processes_left", "worker_exit_code",
                     "buffers_released"],
        "structural": ["database_opened"],
    }


# --------------------------------------------------------------------------- #
# Refusal controls usable without a full run
# --------------------------------------------------------------------------- #

def refuse_direct_worker_invocation(*, snapshot: Any) -> None:
    """There is no snapshot+lane execution path. Record it as a structural fact."""
    raise ConnectedRefusal(
        worker.REFUSAL_AUTH_ABSENT,
        "run_seam/execute_in_snapshot cannot authorize; use run_connected")
