"""PORTABLE CONNECTED SESSION — F05, on a host with no Windows protected staging.

Central's F05 requirement is a **connected** test: the real staged worker program,
executed as a subprocess under ``python -I -P -B``, with a cwd outside the repository,
producing real report bytes that are consumed by the production transport consumer. A
call-graph inspection is explicitly not acceptable.

Two of those requirements are portable and two are Windows-only:

===================  ==========================================================
Real                 simulated / substituted here
===================  ==========================================================
staging layout       Windows DACL, restricted logon, Job Object
``-I -P -B`` launch  ``caller_program_report_contract`` production shape
worker entry         ``worker_execution`` / ``resource_and_cleanup`` blocks
report bytes         ``containment_self`` (documented below)
production consumer
review + envelope
===================  ==========================================================

**This module cannot produce genuine evidence and does not pretend to.** It runs with
a test-only boundary and a fabricated route; the envelope it verifies is the dedicated
fabricated-test domain. Every substituted Windows observation is produced by
:func:`simulated_windows_observations` and is labelled
``SIMULATED_WINDOWS_OBSERVATION`` in the result, so no consumer of this output can
mistake it for a native measurement.

Why the simulated observations are shaped the way they are: the production consumer
(``native_observations_from_session`` → ``require_native_observations``) must be
exercised for real, including its refusals. So the simulation supplies PASSING values
by default and each test drives it to a FAILING value to prove the refusal. The
simulation never decides anything: it fills the fields the Windows session would have
measured, and the production code judges them.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Mapping

from term1_ai_worker import a2_seam_native_runner as native
from term1_ai_worker import empirical_runner as runner

SIMULATED_LABEL = "SIMULATED_WINDOWS_OBSERVATION"
CONNECTED_LABEL = "ACTUAL_CONNECTED_EXECUTION"

#: The environment the child gets: deliberately minimal, and NOT the parent's. The
#: child must not inherit a PYTHONPATH that could make the repository importable --
#: that would defeat the whole point of staging the source.
_CHILD_ENV = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8"}


class ConnectedSessionRefusal(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(code)
        self.code = code
        self.detail = detail


def simulated_windows_observations(*, worker_pid: int, exit_code: int,
                                   overrides: Mapping[str, Any] | None = None
                                   ) -> dict[str, Any]:
    """The Windows-only observations this host cannot make, clearly labelled.

    Each value is what the accepted ``ProcessContainmentResult`` and protected-session
    cleanup block would carry. Nothing here is used as evidence of native custody: the
    label travels with the values, and ``custody`` stays ``SIMULATED_CAPTURE_BYTES``
    everywhere downstream.
    """
    observations = {
        "labelled": SIMULATED_LABEL,
        "worker_pid": worker_pid,
        "worker_creation_filetime": 0,
        "exit_code": exit_code,
        "created_suspended": True,
        "job_bound_before_resume": True,
        "job_kill_on_close_configured": True,
        "descendants_terminated_verified": True,
        "total_job_processes_observed": 1,
        "active_job_processes_remaining": 0,
        "open_handles_remaining": 0,
        "run_root_removed_verified": True,
        "cleanup_ok": True,
    }
    observations.update(dict(overrides or {}))
    return observations


def _materialize_stage(*, stage_dir: Path, spec_bytes: bytes,
                       manifest_bytes: bytes,
                       package: Mapping[str, bytes]) -> dict[str, Path]:
    """Write the exact staged layout the accepted session produces.

    Flat fixtures beside the stage directory's ``worker_stage`` subtree:

        <stage>/a2_worker_spec.json
        <stage>/a2_anchor_manifest.json
        <stage>/worker_io/                     (the report lands here)
        <stage>/worker_stage/candidate_source/...
    """
    stage_dir.mkdir(parents=True, exist_ok=True)
    (stage_dir / native.A2_SPEC_FILENAME).write_bytes(spec_bytes)
    (stage_dir / native.ANCHOR_MANIFEST_FILENAME).write_bytes(manifest_bytes)
    worker_io = stage_dir / native.WORKER_IO_DIR_NAME
    worker_io.mkdir(exist_ok=True)
    stage_root = stage_dir / native.WORKER_STAGE_SUBDIR_NAME
    for name, data in package.items():
        target = stage_root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return {"stage": stage_dir, "worker_io": worker_io,
            "entry": stage_root / native.A2_ENTRY_RELATIVE_PATH}


def run_staged_worker_subprocess(*, stage_dir: Path, python_exe: Path,
                                 cwd: Path, entry_relative_path: str | None = None,
                                 timeout: float = 600.0) -> dict[str, Any]:
    """Execute the REAL worker entry as a subprocess: ``-I -P -B``, foreign cwd.

    The flags are the production launcher's flags. ``-I`` removes the script directory
    and PYTHONPATH from ``sys.path``, ``-P`` keeps the entry's own directory off the
    path, ``-B`` writes no bytecode. The child's cwd is outside the repository, so a
    successful import can only come from the staged source tree.

    V13/F04: the child PID is CAPTURED here, from ``Popen``, by the parent -- not read
    out of the child's own report and not filled in afterwards. That is the difference
    between "a process reported that it was PID 1234" and "PID 1234 is the process this
    parent created": only the second is a binding, and it is what lets the consumer
    reject a report whose PID the parent never launched.
    """
    entry = (stage_dir / native.WORKER_STAGE_SUBDIR_NAME
             / (entry_relative_path or native.A2_TEST_ONLY_ENTRY_RELATIVE_PATH))
    spec = stage_dir / native.A2_SPEC_FILENAME
    report = entry_relative_report = (stage_dir / native.WORKER_IO_DIR_NAME
                                      / native.A2_REPORT_FILENAME)
    command = [str(python_exe), "-I", "-P", "-B", str(entry),
               "--test-only", "--spec-file", str(spec),
               "--report-file", str(report)]
    process = subprocess.Popen(command, cwd=str(cwd), env=dict(_CHILD_ENV),
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    # observed by THIS process, about THE process it created
    child_pid = int(process.pid)
    child_pid_observed_by = "parent_popen_handle"
    try:
        stdout, stderr = process.communicate(timeout=timeout)
        returncode = int(process.returncode)
        timed_out = False
    except subprocess.TimeoutExpired:
        process.kill()
        stdout, stderr = process.communicate()
        returncode = -1
        timed_out = True
    return {"command": command, "cwd": str(cwd), "returncode": returncode,
            "child_pid": child_pid, "child_pid_observed_by": child_pid_observed_by,
            "timed_out": timed_out,
            "stdout": stdout.decode("utf-8", "replace")[-4000:],
            "stderr": stderr.decode("utf-8", "replace")[-4000:],
            "report_bytes": (report.read_bytes() if report.is_file() else None),
            "report_path": str(entry_relative_report)}


def run_connected_execution(*, route: Any, state: Any, workdir: Path,
                            python_exe: Path | None = None,
                            now_utc: str | None = None,
                            simulation_overrides: Mapping[str, Any] | None = None,
                            execution_mode: str = "PORTABLE_STAGED"
                            ) -> dict[str, Any]:
    """The complete connected path, exercised for real (F05), completed ONCE (F08).

    capture -> authorization -> durable reservation -> re-read liveness -> reservation
    proof/binding -> production spec -> exact serialization -> package materialization
    -> REAL subprocess (parent-observed PID) -> production report consumer -> PID
    binding -> continuity -> cleanup -> intermediate record -> ONE completion point.

    V12 stopped one step early: it reserved, executed, measured and returned without
    ever completing or burning the authorization, so a portable run left the grant
    RESERVED for ever and a second attempt would have been refused as a replay of an
    attempt that had actually finished. The completion point is now a ``finally`` that
    encloses every step after the reservation (F08), and the durable ledger refuses a
    second decision for the same authorization.

    **What this run can and cannot claim.** The portable leg has no Windows kernel, so
    the containment observations are labelled ``SIMULATED_WINDOWS_OBSERVATION`` and the
    custody class is ``SIMULATED_CAPTURE_BYTES`` throughout. What is real is the staged
    program, the ``-I -P -B`` launch, the bytes the child wrote, the production consumer
    that bound them to the launched process, the continuity check, the measured cleanup
    and the built record.
    """
    from term1_ai_worker import a2_seam_evidence as ev
    from term1_ai_worker import empirical_candidate as candidate
    from term1_ai_worker import empirical_ledger as ledger
    from term1_ai_worker import empirical_verification as verification

    now = now_utc or route.now_utc
    work = Path(workdir)
    stage_dir = work / "stage"
    child_cwd = work / "child_cwd"
    child_cwd.mkdir(parents=True, exist_ok=True)
    if Path(child_cwd).resolve().is_relative_to(
            Path(__file__).resolve().parent.parent):
        raise ConnectedSessionRefusal("child_cwd_inside_repository")

    boundary = route.boundary
    if getattr(boundary, "test_only", False) is not True:
        # this route is TEST-ONLY by construction and must never be pointed at the
        # owner's artifact or at operational authority
        raise ConnectedSessionRefusal("connected_route_requires_test_boundary")

    # ---- A. authenticated capture -------------------------------------------
    candidate.authenticate_capture(captured=route.captured, boundary=boundary)

    # ---- B. verified authorization ------------------------------------------
    ticket = candidate.authorize_empirical_execution(
        expected_identity=route.identity, captured=route.captured,
        grant=route.authorization, registry_entry=route.registry,
        policy=route.policy, now_utc=now, boundary=boundary,
        measured_runtime_versions=verification.measure_runtime(),
        custody=runner.CUSTODY_SIMULATED)

    # ---- C. durable reservation (never optional, never skipped) -------------
    state.assert_not_revoked(authorization_id=ticket.authorization_id)
    state.reserve(authorization_id=ticket.authorization_id,
                  high_water_seq=ticket.high_water_seq, now_utc=now)

    # ---- F08 + R07: THE one completion point, enclosing EVERY later step -----
    # R07: the reservation is re-read from disk before it is turned into anything (a
    # receipt minted by another process, for another state file, or against an
    # authorization that has meanwhile been consumed or revoked is refused here), and
    # that re-read is now INSIDE the site, so a failure in it still reaches ``finish``
    # and burns the reservation instead of leaving it reserved for ever.
    site = ledger.CompletionSite(
        state=state, authorization_id=ticket.authorization_id,
        high_water_seq=ticket.high_water_seq, now_utc=now,
        state_dir=Path(getattr(state, "state_dir", work / "consumption_state")))
    site.reached_phase("authenticated")
    site.reached_phase("reserve_durable")
    executed_ok = False
    reason = ""
    # V13-R3/F03: the mandatory evidence is validated INSIDE the site, so a declaration
    # that cannot be built burns the authorization instead of being raised after the
    # terminal decision had already been taken.
    declaration: dict | None = None
    try:
        ledger.require_live_reservation(
            state=state, authorization_id=ticket.authorization_id,
            high_water_seq=ticket.high_water_seq)
        site.reached_phase("recheck_liveness")
        proof = state.proof(authorization_id=ticket.authorization_id,
                            high_water_seq=ticket.high_water_seq)
        binding = state.binding(proof=proof,
                                authorization_id=ticket.authorization_id,
                                high_water_seq=ticket.high_water_seq)
        site.reached_phase("reservation_proof")
        site.reached_phase("reservation_binding")

        routed = _TicketRoute(route, ticket, proof=proof, binding=binding)
        package = runner.build_candidate_source_package()
        manifest = runner.build_anchor_manifest(route=routed, test_only=True)
        operative = runner.build_operative_spec(
            route=routed, now_utc=now, workdir=work, package=package,
            anchor_manifest=manifest,
            # R2/R04: a PORTABLE leg runs over an ordinary staged directory with no
            # protected handle, so its custody is simulated -- stated here, by the caller
            # that knows how it runs, instead of being inferred from the domain.
            authorized_custody=runner.CUSTODY_SIMULATED)
        spec_bytes = native.serialize_spec(operative)
        manifest_bytes = native.serialize_anchor_manifest(manifest)
        site.reached_phase("spec_built")
        layout = _materialize_stage(stage_dir=stage_dir, spec_bytes=spec_bytes,
                                    manifest_bytes=manifest_bytes, package=package)

        # ---- D. REAL subprocess execution, PID observed by the parent --------
        executed = run_staged_worker_subprocess(
            stage_dir=layout["stage"],
            python_exe=Path(python_exe or sys.executable), cwd=child_cwd,
            # F02: the entry the SPECIFICATION selected -- not a hard-coded program
            entry_relative_path=operative["candidate_source_entry"])
        if executed["report_bytes"] is None:
            raise ConnectedSessionRefusal(
                "worker_wrote_no_report",
                f"exit={executed['returncode']} err={executed['stderr'][-400:]}")
        site.reached_phase("leg_executed")

        # ---- E. the PRODUCTION transport consumer, over the real bytes ------
        session = _session_from_real_bytes(
            executed=executed, stage_dir=layout["stage"],
            overrides=simulation_overrides)
        worker_report, transport = runner.consume_worker_report(session=session)
        # F04: the report's own PID claim is judged against the PID the PARENT
        # launched. Separate from the transport binding, and the check V12 could never
        # fail because both sides came from the same document.
        pid_binding = native.report_pid_binding(session=session,
                                                worker_report=worker_report)
        site.reached_phase("report_consumed")

        # ---- F. continuity and cleanup --------------------------------------
        continuity = native.verify_capture_continuity(
            snapshot=_snapshot_view(route, ticket), worker_report=worker_report)
        site.reached_phase("continuity_verified")
        view = runner._session_view(report=worker_report, scratch=None,
                                    executed=True, native_session=session)
        cleanup = ev.measure_cleanup_from_session(session=view,
                                                  worker_report=worker_report)
        failures = ev.cleanup_failures(cleanup)
        site.reached_phase("cleanup_verified")

        record = runner._build_intermediate_record(
            route=_RecordRoute(route, ticket), ticket=ticket, report=worker_report,
            cleanup=cleanup, now=now)
        record_digest = hashlib.sha256(ev.ea.canonical_json(record)).hexdigest()
        site.reached_phase("record_built")
        executed_ok = not failures and bool(worker_report.get("status") == "EXECUTED")
        if not executed_ok:
            reason = ("cleanup_incomplete:" + ",".join(failures) if failures
                      else "worker_report_not_executed")

        # ---- F03: the MANDATORY EVIDENCE, before the terminal decision ---------- #
        report_bytes = executed["report_bytes"]
        if type(report_bytes) is not bytes or not report_bytes:
            raise ConnectedSessionRefusal("worker_wrote_no_report", "post_consume")
        report_sha256 = hashlib.sha256(report_bytes).hexdigest()
        consumed_digest = str((transport or {}).get("report_bytes_sha256") or "")
        if consumed_digest and consumed_digest != report_sha256:
            raise ConnectedSessionRefusal("report_identity_mismatch",
                                          "transport_vs_leg")
        site.reached_phase("report_identity_verified")
        from term1_ai_worker import empirical_declaration as declaration_module

        measured_custody = declaration_module.custody_from_session(
            session=session, simulated_labels=None,
            mode=declaration_module.MODE_PORTABLE)
        site.reached_phase("custody_declared")
        # R04: the six independent facts. A portable leg measured simulated custody and
        # ran in a portable mode -- and the one equality that binds the two is checked by
        # ``build_declaration``, not assumed by either side.
        declaration = declaration_module.build_declaration(
            authority_domain=declaration_module.AUTHORITY_TEST_ONLY,
            artifact_origin=declaration_module.ORIGIN_SYNTHETIC,
            execution_mode=execution_mode,
            measured_custody=measured_custody,
            staged_program=str(operative["candidate_source_entry"]),
            staged_program_sha256=str(operative["candidate_source_sha256"]),
            report_bytes=report_bytes,
            simulated_observations=_simulation_labels(session=session,
                                                      execution_mode=execution_mode))
        declaration["pid_observed_by_parent"] = int(executed.get("child_pid") or 0)
        site.reached_phase("execution_declaration_built")
    finally:
        # ONE decision, whatever happened above: complete if the whole sequence was
        # reached and the report/cleanup were sound, BURN otherwise.
        completion = site.finish(executed=executed_ok, reason=reason)

    # F03: the declaration was built INSIDE the completion site, under the terminal
    # decision, so ``completion`` describes a validated result.
    report_sha256 = hashlib.sha256(executed["report_bytes"]).hexdigest()

    return {
        "label": CONNECTED_LABEL,
        "leg": "portable_staged_subprocess",
        "mode": "portable",
        "authorization_id": ticket.authorization_id,
        "lane": ticket.lane,
        "artifact_origin": ticket.artifact_origin,
        "ticket": ticket,
        "declaration": declaration,
        "spec_bytes_sha256": hashlib.sha256(spec_bytes).hexdigest(),
        "spec": operative,
        "manifest": manifest,
        "manifest_bytes_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
        "package_file_count": len(package),
        "package_names": sorted(package),
        "subprocess": {k: v for k, v in executed.items()
                       if k != "report_bytes"},
        "report_bytes_sha256": hashlib.sha256(
            executed["report_bytes"]).hexdigest(),
        "report_bytes_len": len(executed["report_bytes"]),
        "worker_report": worker_report,
        "report_transport": transport,
        "session": session,
        "native_observations": native.native_observations_from_session(
            session=session, containment=session),
        "pid_binding": pid_binding,
        "continuity": continuity,
        "cleanup": cleanup,
        "cleanup_failures": failures,
        "cleanup_verified": not failures,
        "intermediate_record": record,
        "intermediate_record_digest": record_digest,
        # F08: the durable decision, and the phase the attempt reached
        "completion": dict(completion),
        "completion_ledger": ledger.ledger_digest(site.ledger),
        "reservation_authorization_id": ticket.authorization_id,
        "test_only_run": True,
        "simulated": dict(session["simulated_labels"]),
        "actual": {"subprocess_executed": True,
                   "staged_program": operative.get("candidate_source_entry"),
                   "python_flags": ["-I", "-P", "-B"],
                   "cwd_outside_repository": True,
                   "report_bytes_produced_by_subprocess": True,
                   "report_consumed_by_production_consumer": True,
                   # F04: observed by the parent about the child it created
                   "child_pid": executed.get("child_pid"),
                   "child_pid_observed_by": executed.get("child_pid_observed_by"),
                   "entry_selected_by": "closed_table(schema_version,manifest_mode)"},
    }


def _simulation_labels(*, session: Mapping, execution_mode: str) -> dict:
    """F02: the session's simulation labels, from EITHER label field.

    A native-mode leg refuses any label at all (``build_declaration``); a portable leg
    publishes them so its declaration says the custody values are stand-ins. Both
    spellings are read here, so a producer cannot bypass classification by using the
    other one.
    """
    from term1_ai_worker import empirical_declaration as declaration_module

    labels = declaration_module._simulation_labels(dict(session))
    if execution_mode == declaration_module.MODE_NATIVE and labels:
        raise declaration_module.DeclarationRefusal(
            declaration_module.REFUSAL_SIMULATION, ",".join(sorted(labels)[:5]))
    return labels


def _session_from_real_bytes(*, executed: Mapping[str, Any], stage_dir: Path,
                             overrides: Mapping[str, Any] | None) -> dict:
    """Build the session mapping the production consumer reads.

    The REAL parts: the report bytes, their length and their sha256 (measured here from
    the bytes the child actually wrote), the report-present flag, and the worker's own
    exit code. The SIMULATED parts: the Windows containment observations, which no
    Linux host can make.
    """
    raw = executed["report_bytes"]
    simulated = simulated_windows_observations(
        worker_pid=os.getpid(), exit_code=executed["returncode"],
        overrides=overrides)
    documented = json.loads(raw.decode("utf-8"))
    reported_pid = (documented.get("report") or {}).get("worker_pid")
    # V13/F04: the SIMULATED containment block is filled with the PID the PARENT
    # launched -- an observation this process made of the process it created -- and the
    # child's own claim is then judged against it by the production consumer. V12 filled
    # this field from the child's report, which made the binding check compare a value
    # with itself and pass no matter what the child claimed. The claim is still carried
    # (``declared_pid``) so the consumer has something to compare and the mismatch is
    # visible rather than impossible.
    launched_pid = executed.get("child_pid")
    if type(launched_pid) is not int or launched_pid <= 0:
        raise ConnectedSessionRefusal("child_pid_not_observed")
    simulated["worker_pid"] = launched_pid
    digest = hashlib.sha256(raw).hexdigest()
    session = {
        "caller_program_report_raw": raw,
        "caller_program_report_contract": {
            "authoritative_field": native.A2_CALLER_REPORT_CONTRACT[
                "authoritative_field"],
            "diagnostic_field": native.A2_CALLER_REPORT_CONTRACT["diagnostic_field"],
            "diagnostic_is_lossy": True,
            "transport": {"source": "protected_worker_io",
                          "report_present": True,
                          "report_bytes_len": len(raw),
                          "report_bytes_sha256": digest,
                          # the PID the PARENT observed, for the binding check below
                          "worker_pid": launched_pid},
        },
        "worker_execution": {"exit_code": executed["returncode"],
                             "worker_pid": launched_pid,
                             "declared_pid": reported_pid,
                             "pid_observed_by": executed["child_pid_observed_by"],
                             "report_present": True},
        "resource_and_cleanup": {
            "open_handles_remaining": simulated["open_handles_remaining"],
            "active_job_processes_remaining":
                simulated["active_job_processes_remaining"],
            "job_kill_on_close_configured":
                simulated["job_kill_on_close_configured"],
            "total_job_processes_observed":
                simulated["total_job_processes_observed"],
            "run_root_removed_verified": simulated["run_root_removed_verified"],
            "cleanup_ok": simulated["cleanup_ok"],
        },
        "simulated_labels": {key: SIMULATED_LABEL for key in
                             ("created_suspended", "job_bound_before_resume",
                              "job_kill_on_close_configured",
                              "descendants_terminated_verified",
                              "active_job_processes_remaining",
                              "open_handles_remaining",
                              "run_root_removed_verified", "cleanup_ok")},
        **{key: simulated[key] for key in
           ("created_suspended", "job_bound_before_resume",
            "job_kill_on_close_configured",
            "descendants_terminated_verified", "total_job_processes_observed",
            "active_job_processes_remaining", "worker_creation_filetime")},
    }
    session["stage_dir"] = str(stage_dir)
    return session


def _snapshot_view(route: Any, ticket: Any) -> Any:
    """The continuity verifier's view of the authenticated capture.

    Delegates to the orchestrator's ONE builder rather than keeping a second copy: the
    copy that lived here called ``identity`` and expected a mapping, which only failed
    once the real verifier ran.
    """
    # R2/R04: the class comes from the AUTHORIZED ticket, which the connected leg
    # authorized with ``CUSTODY_SIMULATED``. Stating the constant here instead would be a
    # second, unattested opinion about the same run.
    custody = str(getattr(ticket, "custody", "") or "")
    if custody != runner.CUSTODY_SIMULATED:
        # a portable leg runs over an ordinary staged directory: it can only ever have
        # simulated custody, and it says so by refusing rather than by assuming
        raise ConnectedSessionRefusal("connected_custody_not_simulated", custody)
    return runner._snapshot_view(route, ticket.marker_sha256,
                                 dict(ticket.sibling_sha256s), custody)


class _TicketRoute:
    """The route, with the AUTHORIZED ticket and the DURABLE RECEIPT attached.

    ``reservation_proof`` and ``reservation_binding`` are minted by the consumption state
    that just reserved -- the receipt proves the durable reservation and the binding names
    the state it came from. A spec built without them is refused by the worker
    (``reservation_proof_missing``) before anything executes, which is what V11's
    connected leg would have hit had it ever run the staged program.
    """

    def __init__(self, route: Any, ticket: Any, *, proof: Any, binding: Any):
        self._route = route
        self.ticket = ticket
        self.high_water = ticket.high_water_seq
        self.reservation_proof = proof
        self.reservation_binding = binding

    def empirical_anchors(self):
        # the wrapped route may expose the material either way; defer to the shared
        # reader so there is one definition of "the documents this route carries"
        return runner.route_anchor_documents(self._route)

    def __getattr__(self, name):
        return getattr(self._route, name)


class _RecordRoute:
    def __init__(self, route: Any, ticket: Any):
        self.policy = route.policy
        self.ticket = ticket
        self.boundary = route.boundary


def complete_connected_phases(*, connected: Mapping[str, Any], route: Any,
                              state: Any, issuance_key: bytes,
                              now_utc: str) -> dict:
    """Phases 2 and 3 of the connected test: review, then TEST-domain issuance.

    Deliberately goes through the FABRICATED TEST domain and never through
    ``issue_genuine_evidence``: a connected test on a portable host must not be able to
    create genuine evidence even if every Windows observation were real.
    """
    from term1_ai_worker import a2_seam_evidence as ev

    record = dict(connected["intermediate_record"])
    review = runner.sign_review(
        reviewer_key=route.keys["review"], reviewer_id=route.boundary.reviewer_id,
        owner_id=route.boundary.owner_id, commit=route.boundary.commit,
        tree=route.boundary.tree, deployment_id=route.boundary.deployment_id,
        identity=connected["worker_report"]["identity"],
        sibling_sha256s=connected["worker_report"]["sibling_sha256s"],
        marker_sha256=connected["worker_report"]["identity"]["marker_sha256"],
        custody=runner.CUSTODY_SIMULATED,
        record_digest=connected["intermediate_record_digest"],
        reviewed_at_utc=now_utc)
    review_verified = ev.verify_review_record(
        review=review,
        provenance=ev.AuthorityProvenance.fabricated(
            host_is_native_windows=False,
            review_anchor=route.boundary.review_public),
        context=ev.IssuanceContext(
            commit=route.boundary.commit, tree=route.boundary.tree,
            deployment_id=route.boundary.deployment_id,
            completed_at_utc=now_utc,
            provenance=ev.AuthorityProvenance.fabricated()),
        worker_report={"identity": connected["worker_report"]["identity"],
                       "sibling_sha256s":
                           connected["worker_report"]["sibling_sha256s"]},
        custody=runner.CUSTODY_SIMULATED)
    review_digest = hashlib.sha256(
        ev.ea.canonical_json({key: review[key] for key in ev.REVIEW_FIELDS})
    ).hexdigest()
    started_at = str(connected["completion"].get("now_utc") or now_utc)
    completed = {
        "worker_report": connected["worker_report"],
        "cleanup": connected["cleanup"],
        "boundary": route.boundary,
        "ticket": connected["ticket"],
        "policy_digest": connected["ticket"].policy_digest,
        "review_record_sha256": review_digest,
        # V13/F05: the completion time is the time the RUN finished, carried from the
        # durable completion decision, not the time issuance happens to be called. The
        # reference status and digest travel together from the authorized policy, so a
        # record can never pair one with the other's value.
        "completed_at_utc": started_at,
        "reference_status": route.policy["reference_status"],
        "reference_evidence_sha256": route.policy["reference_evidence_sha256"],
    }
    issued = runner.issue_test_evidence(completed=completed,
                                       issuance_key=issuance_key)
    # V13/F05/F06: the supplemental binding document. Its facts come from the completed
    # run, its envelope binding is the digest of the envelope that was just signed, and
    # its own MAC covers every one of them.
    supplemental = _supplemental_facts(
        connected=connected, route=route, completed_at_utc=started_at,
        review_record_sha256=review_digest,
        envelope_digest=hashlib.sha256(
            ev.ea.canonical_json(issued["envelope"])).hexdigest())
    issued["supplemental"] = runner.bind_supplemental_bindings(
        facts=supplemental, issuance_key=issuance_key,
        envelope=issued["envelope"])
    return {"review": review, "review_verified": review_verified,
            "review_record_sha256": review_digest,
            "record": record, "issuance": issued,
            "supplemental": issued["supplemental"]}


def _supplemental_facts(*, connected: Mapping[str, Any], route: Any,
                        completed_at_utc: str, review_record_sha256: str,
                        envelope_digest: str) -> dict[str, Any]:
    """Every supplemental fact, from the completed run -- none of it re-derived later."""
    completion = dict(connected["completion"])
    actual = dict(connected["actual"])
    observations = dict(connected["native_observations"])
    ticket = connected["ticket"]
    return {
        "authorization_id": str(ticket.authorization_id),
        "high_water_seq": int(ticket.high_water_seq),
        "completion_decision": str(completion["decision"]),
        "completion_phase": str(completion["phase"]),
        "started_at_utc": str(completion.get("now_utc") or completed_at_utc),
        "completed_at_utc": str(completed_at_utc),
        "lane": str(ticket.lane),
        "artifact_origin": str(ticket.artifact_origin),
        "custody": str(connected["worker_report"]["custody"]),
        "test_only": True,
        "entry_relative_path": str(actual["staged_program"]),
        "entry_sha256": str(connected["spec"]["candidate_source_sha256"]),
        "observation_classes": dict(observations.get("observation_classes") or {}),
        "pid_observed_by_parent": int(actual["child_pid"]),
        "reference_status": str(route.policy["reference_status"]),
        "reference_evidence_sha256": route.policy["reference_evidence_sha256"],
        "policy_digest": str(ticket.policy_digest),
        "review_record_sha256": str(review_record_sha256),
    }
