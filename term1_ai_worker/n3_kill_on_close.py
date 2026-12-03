"""N3 — DIRECT KERNEL-BACKED KILL-ON-CLOSE — V13-R1/R05.

Central's R05 has two halves, and both are about what a *measurement* is.

First: ``_n3_kill_on_close`` decided eligibility from ``host_can_run_native()`` rather
than from the execution that actually happened. A portable run on a Windows-capable host
was therefore eligible for N3 while its containment values were labelled simulations —
the host's capability was being reported as the run's observation.

Second, and worse: *configured kill-on-close plus zero remaining processes after a normal
exit* does not prove kill-on-close. A worker that exits on its own leaves zero processes
whether or not the Job Object would have killed anything. The V13 control could not have
failed, which is the defect class F07 exists to close.

This module runs the control as an EXPERIMENT with an outcome that is not determined in
advance:

1. create a ``JOB_OBJECT_LIMIT_KILL_ON_CLOSE`` Job Object (the accepted kernel calls,
   the accepted flag — :mod:`windows_stage_security` owns both);
2. launch a long-lived child **suspended**, assign it to the job, resume it;
3. require, independently, that the child is ACTIVE and NOT exited before the close —
   otherwise the observation is meaningless and the control refuses;
4. close the last job handle;
5. require the child to EXIT. If the handle is closed and the child keeps running, the
   kernel did not kill it and the control FAILS.

The classification is part of the answer: a portable run on Windows reports N3 as
``NOT_OBSERVABLE_ON_HOST`` for *this execution*, a simulated value is never a native
observation, and a genuine Windows control reports which kernel facts produced the
verdict. There is no path by which a run that did not execute the control can be
reported as having passed it.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from typing import Any, Mapping

CONTROL_SCHEMA = "term1.a2.n3-kill-on-close-control/v1"

#: classification vocabulary, matching the observation taxonomy's intent
OUTCOME_OBSERVED_TERMINATED = "KILL_ON_CLOSE_OBSERVED"
OUTCOME_OBSERVED_SURVIVED = "KILL_ON_CLOSE_NOT_OBSERVED"
OUTCOME_INCONCLUSIVE = "INCONCLUSIVE"
OUTCOME_NOT_EXECUTED = "NOT_EXECUTED"

REFUSAL_NOT_EXECUTED = "n3_control_not_executed"
REFUSAL_INCONCLUSIVE = "n3_control_inconclusive"
REFUSAL_SURVIVED = "n3_child_survived_step_close"
REFUSAL_PORTABLE = "n3_control_refused_on_portable_execution"


class N3Refusal(Exception):
    """A bounded refusal from the N3 control."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(code)
        self.code = code
        self.detail = detail


def eligibility(*, execution_mode: str, observation_source: str,
                simulated_values: Mapping[str, Any] | None) -> dict:
    """Whether N3 may be attempted for THIS execution — not for this host.

    ``execution_mode`` is the declaration's word for how the leg ran
    (``NATIVE_PROTECTED_SESSION`` / ``PORTABLE_STAGED``); ``observation_source`` is where
    the leg's containment numbers came from. A portable leg is ineligible even on a
    Windows host, and a leg whose containment values are stand-ins is ineligible
    whatever its mode says.
    """
    reasons: list[str] = []
    if execution_mode != "NATIVE_PROTECTED_SESSION":
        reasons.append("execution_mode_not_native")
    if observation_source != "accepted_native_session":
        reasons.append("observation_source_not_native_session")
    if simulated_values:
        reasons.append("simulated_values_present")
    eligible = not reasons
    return {
        "eligible": eligible,
        "basis": "executed_mode_and_observation_provenance",
        "execution_mode": execution_mode,
        "observation_source": observation_source,
        "ineligibility_reasons": reasons,
        # the host's capability is reported and deliberately NOT consulted
        "host_can_run_native_ignored": True,
    }


def _windows_kernel() -> Any:
    """The accepted kernel surface, or a refusal. No second Win32 binding here."""
    if not sys.platform.startswith("win"):
        raise N3Refusal(REFUSAL_NOT_EXECUTED, "not_windows")
    from term1_ai_worker import windows_stage_security as security
    return security


def run_direct_kill_on_close(*, observation_seconds: float = 2.0,
                             exit_wait_seconds: float = 10.0,
                             api: Any = None) -> dict:
    """The control itself: close the job, and see whether the kernel kills the child.

    Only kernel operations are substitutable (``api``); the LOGIC below — the ordering,
    the "must be active before the close" precondition and the survival check — is not,
    because that logic is the control.
    """
    security = api if api is not None else _windows_kernel()
    handle = None
    process = None
    try:
        job = security.create_kill_on_close_job()
        handle = job
        process = security.spawn_suspended_in_job(job)
        # ---- PRECONDITION: the child is running and has NOT exited -------------- #
        if not security.job_child_is_active(process):
            raise N3Refusal(REFUSAL_INCONCLUSIVE, "child_not_active_before_close")
        time.sleep(float(observation_seconds))
        active_before = security.job_child_is_active(process)
        if not active_before:
            # it exited on its own: a close cannot be observed to have killed anything
            raise N3Refusal(REFUSAL_INCONCLUSIVE, "child_exited_before_close")
        # ---- THE OPERATION: close the last job handle --------------------------- #
        security.close_kill_on_close_job(handle)
        handle = None
        # ---- THE MEASUREMENT: did the kernel terminate it? --------------------- #
        exited, exit_code, waited = security.wait_child_exit(
            process, timeout=float(exit_wait_seconds))
        if not exited:
            raise N3Refusal(REFUSAL_SURVIVED,
                            f"alive_after_{waited:.1f}s")
        return {
            "schema_version": CONTROL_SCHEMA,
            "outcome": OUTCOME_OBSERVED_TERMINATED,
            "code": "job_object_kill_on_close_observed",
            "child_pid": security.child_pid(process),
            "child_active_before_close": True,
            "job_handle_closed": True,
            "child_exited_after_close": True,
            "exit_code": exit_code,
            "measured_by": "kernel_wait_after_job_handle_close",
            "observation_seconds": float(observation_seconds),
            "direct_termination_evidence": True,
        }
    finally:
        # never leak the handles, and never leave a child behind on the failure path
        if process is not None:
            try:
                security.terminate_child_if_alive(process)
            except Exception:                            # noqa: BLE001 - cleanup
                pass
        if handle is not None:
            try:
                security.close_kill_on_close_job(handle)
            except Exception:                            # noqa: BLE001 - cleanup
                pass


def evaluate(*, execution: Mapping[str, Any], api: Any = None) -> dict:
    """The campaign's call: eligibility from the execution, then the control itself.

    Returns the verdict the campaign reports. A refusal is a FAILED control, never a
    silent ``not claimed``: an ineligible execution is reported as such with its reason,
    and an eligible execution that cannot produce direct termination evidence is refused
    by code.
    """
    declaration = dict(execution.get("declaration") or {})
    observations = dict(execution.get("native_observations") or {})
    source = str(observations.get("source") or "unknown")
    gate = eligibility(
        execution_mode=str(declaration.get("execution_mode") or ""),
        observation_source=source,
        simulated_values=(
            {name: True for name in (execution.get("simulated") or {})}))
    if not gate["eligible"]:
        return {"executed": False, "passed": False, "gate": gate,
                "reason": gate["ineligibility_reasons"],
                "classification": "REQUIRES_NATIVE_WINDOWS"}
    control = run_direct_kill_on_close(api=api)
    if control.get("direct_termination_evidence") is not True:
        raise N3Refusal(REFUSAL_INCONCLUSIVE, "no_direct_termination_evidence")
    return {"executed": True, "passed": True, "gate": gate,
            "control": control, "classification": "EXECUTED_PASS"}


# --------------------------------------------------------------------------- #
# A portable stand-in used ONLY by the contract test on a non-Windows host
# --------------------------------------------------------------------------- #

class SimulatedKernel:
    """An explicitly labelled SUBSTITUTE for the Windows kernel surface.

    It exists so the ORDERING and the SURVIVAL CHECK can be exercised where no kernel
    exists. Every value it produces is labelled, it is never reachable from the campaign
    (which gates on the declaration first), and a verdict it produces can never be
    reported as a native observation.
    """

    label = "SIMULATED_WINDOWS_OBSERVATION"
    simulated = True

    def __init__(self, *, child_survives: bool = False):
        self.child_survives = bool(child_survives)
        self.calls: list[str] = []
        self.handle_open = False
        self.child_alive = False

    # -- the substituted operations ----------------------------------------- #
    def create_kill_on_close_job(self) -> dict:
        self.calls.append("CreateJobObjectW+SetInformationJobObject(KILL_ON_JOB_CLOSE)")
        self.handle_open = True
        return {"handle": "simulated-job"}

    def spawn_suspended_in_job(self, job: Any) -> dict:
        self.calls.append("CreateProcessWithLogonW(CREATE_SUSPENDED)+AssignProcessToJobObject")
        self.child_alive = True
        return {"process": "simulated-child"}

    def job_child_is_active(self, process: Any) -> bool:
        self.calls.append("QueryInformationJobObject(ActiveProcesses)")
        return bool(self.child_alive)

    def close_kill_on_close_job(self, handle: Any) -> None:
        self.calls.append("CloseHandle(job)")
        self.handle_open = False
        if not self.child_survives:
            self.child_alive = False

    def wait_child_exit(self, process: Any, *, timeout: float) -> tuple[bool, int, float]:
        self.calls.append("WaitForSingleObject(child)")
        if self.child_alive:
            return False, None, float(timeout)
        return True, 1, 0.0

    def child_pid(self, process: Any) -> int:
        return 4242

    def terminate_child_if_alive(self, process: Any) -> None:
        self.calls.append("TerminateProcess(child)")
        self.child_alive = False
