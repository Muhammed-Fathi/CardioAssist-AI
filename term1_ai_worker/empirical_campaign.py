"""N1–N14 — ONE executable campaign, in TWO mutually exclusive modes (V13/F01/F07).

    py -3.12 -m term1_ai_worker.empirical_campaign --report campaign.json
    py -3.12 -m term1_ai_worker.empirical_campaign --mode native --report native.json

Portable mode (default) is what a host without a Windows kernel can run: a fabricated
route over the accepted synthetic bundle, a test-only boundary, the REAL staged worker
program executed as a subprocess, and every control that does not need a kernel facility
driven to its refusal through a PRODUCTION entry point.

Native mode is what the OWNER runs on the Windows host: the same N1–N14, but the
execution leg goes through the accepted protected staging session (protected handles,
restricted logon, Job Object) instead of a portable directory. It refuses to start on a
host that cannot provide that session -- it never silently falls back to a portable run,
because a campaign that quietly runs the portable leg while claiming native custody is
exactly the substitution this phase exists to deny.

What neither mode does: provision authority, issue genuine evidence, read the owner's
original artifact, or claim a Windows observation it did not make.

The campaign's contract
-----------------------
Each control carries its V9 identity and meaning, and a **class** that says exactly what
happened:

======================  ==================================================
EXECUTED_REFUSAL        the control ran and the expected refusal occurred (a PASS)
EXECUTED_PASS           the control ran and an expected acceptance occurred (a PASS)
REQUIRES_NATIVE_WINDOWS the observation needs the owner's Windows host -- NOT CLAIMED
OPERATIONAL_ONLY        needs operational authority that does not exist -- NOT CLAIMED
======================  ==================================================

A refusal is never a failure: expected negative-control refusals are successes, and one
control refusing does not stop the campaign. A control that was supposed to refuse and
did NOT is the only failure mode, and it fails loudly.

V13/F07 corrected seven controls that could not have failed on the owner's host:

N1  anchor-manifest tampering            -- now drives the STAGED worker program over a
                                            tampered manifest and reads ITS refusal
N3  direct Job-Object kill-on-close      -- runs in native mode, NOT_CLAIMED elsewhere
N5  second deserialization               -- a real second construction on a used trace,
                                            inside the worker's own refusal-control path
N8  revocation between reservation and   -- drives `issue_test_evidence`, the issuance
    issuance                                entry, not a private helper
N9  high-water regression                -- asserts the exact refusal code
N11 off-pin runtime refusal              -- a POSITIVE observation of the downgrade
N14 structural claim as measured         -- a real projection test, no manual raise
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping

CAMPAIGN_ID = "TERM1-A2-EMPIRICAL-CAMPAIGN-V13"
CAMPAIGN_SCHEMA = "term1.a2.empirical-campaign-report/v13r1"

MODE_PORTABLE = "portable"
MODE_NATIVE = "native"
MODES = (MODE_PORTABLE, MODE_NATIVE)

EXECUTED_REFUSAL = "EXECUTED_REFUSAL"
EXECUTED_PASS = "EXECUTED_PASS"
REQUIRES_NATIVE_WINDOWS = "REQUIRES_NATIVE_WINDOWS"
OPERATIONAL_ONLY = "OPERATIONAL_ONLY"

MEANINGS = {
    # N0 is the campaign's own pre-condition: the execution leg it reports really ran,
    # in the mode it declares. It is not one of the V9 controls and is reported first.
    "N0": "execution leg ran in the declared mode",
    "N1": "anchor-manifest tampering",
    "N2": "sibling-set substitution",
    "N3": "direct Job-Object kill-on-close",
    "N4": "quarantine refusal",
    "N5": "second deserialization refusal",
    "N6": "unexpected warning refusal",
    "N7": "authorization replay",
    "N8": "revocation between reservation and issuance",
    "N9": "high-water regression",
    "N10": "fabricated evidence refused for genuine use",
    "N11": "off-pin runtime refusal",
    "N12": "simulated custody refused as native",
    "N13": "surviving process / incomplete cleanup",
    "N14": "structural claim refused as measured evidence",
}

#: Every required control, in the order it is reported. N0 is the campaign's own
#: precondition: the leg it reports really executed, in the mode it declares.
ALL_CONTROLS = tuple(MEANINGS)

#: The exact refusal each control must produce. F07's rule: no control passes because
#: "something was raised" -- the code is part of the contract, and an unrelated
#: exception (an AttributeError, a missing function, a hand-raised stand-in) is a FAIL.
EXPECTED_CODES: dict[str, tuple[str, ...]] = {
    "N1": ("anchor_manifest_digest_mismatch",),
    "N2": ("issuance_sibling_set_wrong",),
    "N3": ("job_object_kill_on_close_observed",),
    "N4": ("empirical_malformed", "quarantine_sentinel_present"),
    "N5": ("issuance_controls_incomplete", "duplicate_deserialization"),
    "N6": ("UserWarning",),
    "N7": ("empirical_authorization_already_consumed",),
    "N8": ("empirical_authorization_revoked",),
    "N9": ("empirical_high_water_regressed",),
    # R2/R01: the first refusal a relabelled TEST document meets is the accepted-genuine
    # verifier's "out-of-MAC bindings" refusal; the domain refusal follows on the same
    # document with that block removed. Both are declared, and the control asserts both.
    "N10": ("issuance_envelope_malformed", "issuance_domain_mismatch",
            "issuance_domain_is_fabricated"),
    "N11": ("off_pin_run_never_qualified_as_pinned",),
    "N12": ("simulated_custody_insufficient",),
    "N13": ("issuance_cleanup_incomplete",),
    "N14": ("structural_claim_as_measurement",),
}


@dataclass
class Control:
    key: str
    classification: str
    passed: bool
    observed: str
    detail: dict = field(default_factory=dict)

    def summary(self) -> dict:
        return {"control": self.key, "meaning": MEANINGS.get(self.key, ""),
                "classification": self.classification,
                "passed": bool(self.passed), "observed": self.observed,
                "detail": self.detail}


def _expect_refusal(key: str, call: Callable[[], Any], *,
                    codes: tuple[str, ...] | None = None) -> Control:
    """Run ``call``; ONLY the declared refusal code is a PASS (F07).

    ``codes`` defaults to the control's declared expectation, so a control cannot be
    "passed" by loosening its own argument. Any other exception -- including a bare
    ``Exception`` or a name error from a missing function -- is a failure, because it is
    a statement about the test, not a refusal by the system.
    """
    expected = tuple(codes if codes is not None else EXPECTED_CODES.get(key, ()))
    try:
        call()
    except Exception as error:                          # noqa: BLE001 - normalized
        code = str(getattr(error, "code", "") or type(error).__name__)
        passed = bool(expected) and code in expected
        return Control(key, EXECUTED_REFUSAL, passed, code,
                       {"expected": list(expected), "observed_code": code})
    return Control(key, EXECUTED_REFUSAL, False, "not_refused",
                   {"expected": list(expected)})


def _observed_pass(key: str, call: Callable[[], Any]) -> Control:
    """Run a positive observation; a claim that does not hold is a failure.

    V13-R5/F02: when the failing call had already taken a TERMINAL DECISION before it
    failed -- ``CompletionSite.finish`` was reached and the authorization was burned --
    that decision travels in the failure's detail. It is read from the exception the
    production code attached it to, never reconstructed: a control that burned its
    authorization must say so, and a control that never reached the decision simply has
    no such field.
    """
    try:
        detail = call()
    except Exception as error:                          # noqa: BLE001 - normalized
        burned = getattr(error, "n1_completion", None)
        observed = {}
        if isinstance(burned, dict) and burned:
            observed["independent_terminal_state"] = dict(burned)
        return Control(key, EXECUTED_PASS, False,
                       str(getattr(error, "code", "") or type(error).__name__),
                       observed)
    return Control(key, EXECUTED_PASS, True, "observed", dict(detail or {}))


def _not_claimed(key: str, classification: str, why: str) -> Control:
    """A control this host cannot honestly run. Recorded as NOT CLAIMED."""
    return Control(key, classification, False, "not_claimed", {"why": why})


# --------------------------------------------------------------------------- #
# F01: mode selection, prerequisities and the two execution legs
# --------------------------------------------------------------------------- #

class CampaignRefusal(Exception):
    """A campaign-level refusal. Never counted as a control's refusal."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(code)
        self.code = code
        self.detail = detail


def host_can_run_native() -> bool:
    """Whether THIS host could run the accepted protected session at all.

    Deliberately conservative: it checks the platform and that the accepted staging
    module exposes the session, without importing Windows-only machinery.
    """
    if not sys.platform.startswith("win"):
        return False
    try:
        from term1_ai_worker import windows_protected_staging as staging
    except Exception:                                   # noqa: BLE001 - not provable
        return False
    return callable(getattr(staging, "execute_protected_stage_session", None))


def native_prerequisites(*, route: Any = None, password_buffer: Any = None) -> dict:
    """A NON-MUTATING prerequisite check for the native mode (F01).

    Nothing here provisions, decrypts, logs on or touches a file. It answers one
    question -- "have I been given everything the protected session needs?" -- so the
    owner learns what is missing BEFORE an authorization is reserved and burned. A
    reservation is a one-shot resource; discovering a missing account after spending it
    would be the most expensive possible way to find out.
    """
    checks: dict[str, Any] = {
        "platform_windows": sys.platform.startswith("win"),
        "native_session_available": host_can_run_native(),
        "account_pair_present": bool(getattr(route, "pair", None) is not None),
        "password_buffer_present": password_buffer is not None,
        "worker_account_is_domain_user": bool(
            getattr(getattr(route, "pair", None), "worker_account", "")),
        "worker_python_present": bool(
            getattr(getattr(route, "pair", None), "python_exe", None)),
    }
    missing = sorted(name for name, value in checks.items() if value is not True)
    return {"prerequisites_satisfied": not missing, "checks": checks,
            "missing": missing}


def require_native_mode(*, route: Any = None, password_buffer: Any = None) -> dict:
    """Refuse to run the native campaign unless this host can actually run it."""
    report = native_prerequisites(route=route, password_buffer=password_buffer)
    if not report["prerequisites_satisfied"]:
        raise CampaignRefusal("native_mode_prerequisites_missing",
                              ",".join(report["missing"]))
    return report


def _execute_portable_leg(*, route: Any, state: Any, work: Path,
                          python_exe: Path) -> dict:
    """The portable leg: the REAL staged program, no kernel facility. Labelled as such."""
    from term1_ai_worker import empirical_connected as connected

    return connected.run_connected_execution(
        route=route, state=state, workdir=work, python_exe=python_exe,
        execution_mode="PORTABLE_STAGED")


def _execute_native_leg(*, route: Any, state: Any, work: Path,
                        context: Any) -> dict:
    """The native leg: the ACCEPTED protected session, through the one orchestrator.

    The orchestrator is the same function the owner's real run uses
    (:func:`empirical_runner.run_native_empirical_verification`); the route here is the
    fabricated TEST-ONLY one, so it can exercise the mechanism without creating genuine
    evidence -- and it refuses if the boundary is not test-only.
    """
    from term1_ai_worker import empirical_runner as runner

    # R01: the accepted pair and the credential come from the owner's validated context
    # and from nowhere else -- there is no global, no environment variable and no
    # default that could supply a session the owner did not authorize.
    try:
        return runner.run_native_empirical_verification(
            route=route, state=state, workdir=work, custody=runner.CUSTODY_NATIVE,
            test_only=True, pair=context.pair,
            password_buffer=context.password_buffer)
    except BaseException as error:
        # V13-R3/F03: the orchestrator takes ONE terminal decision and, if a later step
        # refuses, attaches that decision to the error. A refusal must never erase the
        # disposition it produced -- the caller reports the BURN, not a blank.
        completion = getattr(error, "completion", None)
        if isinstance(completion, dict) and completion:
            global LAST_COMPLETION

            LAST_COMPLETION = dict(completion)
        raise


# --------------------------------------------------------------------------- #
# the campaign
# --------------------------------------------------------------------------- #

#: F04 — the phase the campaign has reached, so a failure report names it. It is a
#: plain module value rather than a return value because the failure path may be an
#: exception raised several modules deep; the report reads what actually ran.
FAILURE_CONTEXT: dict[str, str] = {"phase": "not_started"}

#: F03 — the terminal decision the run produced, when it produced one, so a refusal
#: report can state it. Written ONLY from a completion decision the orchestrator actually
#: took; never synthesised, never inferred from the mode or from an exit code.
LAST_COMPLETION: dict = {}


#: V13-R4/F03 — the CONTROL the campaign is inside, and the last one it completed. A
#: failure that happens outside a control (the execution leg, the prerequisite probe)
#: leaves ``current_control`` empty rather than guessing an owner for it.
CONTROL_CONTEXT: dict[str, dict] = {"current": {}, "last_completed": {}}


def _phase(name: str) -> None:
    """Record how far the campaign got. Bounded: only the names below are accepted."""
    if name in FAILURE_PHASES:
        FAILURE_CONTEXT["phase"] = name


def _begin_control(key: str, description: str) -> None:
    CONTROL_CONTEXT["current"] = {"key": key, "description": description}


def _end_control(control: "Control") -> None:
    CONTROL_CONTEXT["current"] = {}
    CONTROL_CONTEXT["last_completed"] = {
        "key": control.key,
        "classification": control.classification,
        "passed": bool(control.passed),
        "detail": str(control.detail)[:120],
    }


def _tracked(key: str, call: Callable[[], Any], *, description: str) -> "Control":
    """Run one control with the campaign's control context pointing at it.

    F03: an unexpected exception inside a control escapes ``_observed_pass`` /
    ``_expect_refusal`` (they catch ``Exception``, and a bug that raises inside the
    reporting path itself must not be swallowed), so the failure report needs to know
    which control was running. It is recorded HERE, once, instead of at fourteen call
    sites.
    """
    _begin_control(key, description)
    try:
        control = call()
    except BaseException:
        # the context STAYS pointing at the control that failed: a report written from
        # the raising frame must still name it (F03)
        raise
    _end_control(control)
    return control


def run_campaign(*, root: Path | None = None, mode: str = MODE_PORTABLE,
                 context: Any = None) -> dict:
    """Run N1–N14 once, in ONE mode. Returns a sanitized, path-free report.

    V13-R1/R01: ``context`` is the owner's :class:`NativeContext` — the restricted
    account, the standalone runtime and the credential, acquired by the CLI and by
    nothing else. It is REQUIRED for native mode and refused by portable mode, so the
    two modes cannot be confused about who supplied what.
    """
    if mode not in MODES:
        raise CampaignRefusal("campaign_mode_unknown", str(mode))
    # F03/F04: the failure context is per-RUN state, reset here so a refusal can never
    # report a decision that belonged to an earlier campaign in the same process
    FAILURE_CONTEXT["phase"] = "prerequisite_check"
    LAST_COMPLETION.clear()
    CONTROL_CONTEXT["current"] = {}
    CONTROL_CONTEXT["last_completed"] = {}

    from term1_ai_worker import a2_seam_native_runner as native
    from term1_ai_worker import empirical_connected as connected
    from term1_ai_worker import empirical_issuance as issuance
    from term1_ai_worker import empirical_result as result_contract
    from term1_ai_worker import empirical_runner as runner
    from term1_ai_worker import empirical_verification as verification

    os.environ.setdefault("CARDIOASSIST_A2_ENGINEERING_HARNESS", "1")
    _phase("prerequisite_check")
    if mode == MODE_PORTABLE and context is not None:
        raise CampaignRefusal("campaign_portable_refuses_native_context")

    # ---- R01: the prerequisite decision, BEFORE anything is created ---------- #
    # A reservation is one-shot and a scratch tree is a side effect. Neither may happen
    # until the context has been proved complete, so the probe runs first and the
    # report is built from its result, not from an exception.
    if mode == MODE_NATIVE:
        from term1_ai_worker import empirical_native_context as native_context
        if context is None:
            prerequisites = native_context.probe_native_prerequisites(
                subject=None, host_can_run_native=host_can_run_native(),
                staging_available=_staging_available())
            # R1: ONE contract-visible code for "cannot start natively", with the
            # reason in the detail. V13-R1 introduced a second code here; the accepted
            # corrective test pins the code the owner's documentation names, and a
            # second spelling of the same refusal is exactly the kind of drift that
            # makes an exit-code table untrue.
            raise CampaignRefusal(
                "native_mode_prerequisites_missing",
                "context_absent:" + ",".join(prerequisites["missing"]))
        prerequisites = native_context.probe_native_prerequisites(
            subject=context, host_can_run_native=host_can_run_native(),
            staging_available=_staging_available())
        if not prerequisites["prerequisites_satisfied"]:
            # R2/R05: the refusal names the STAGE that failed, so a missing credential
            # (an execution question) is never reported as a structural defect
            failed_stage = next(
                (name for name in native_context.READINESS_STAGES
                 if prerequisites["stages"][name]), "structural")
            raise CampaignRefusal(
                "native_mode_prerequisites_missing",
                f"{failed_stage}:" + ",".join(
                    prerequisites["stages"][failed_stage]))
        native_context.validate_native_context(
            context, host_can_run_native=host_can_run_native(),
            staging_available=_staging_available())
    else:
        prerequisites = {"probe": "read_only", "mutations": "none",
                         "prerequisites_satisfied": True,
                         "checks": {"portable_mode_requested": True},
                         "missing": []}

    base = Path(root) if root is not None else Path(tempfile.mkdtemp(
        prefix="cai-campaign-"))
    base.mkdir(parents=True, exist_ok=True)
    host_native = host_can_run_native()

    controls: list[Control] = []
    # F04: from here on the campaign is RUNNING, so a failure anywhere below is
    # reported as a campaign failure rather than a prerequisite failure
    _phase("campaign_run")
    route = verification.build_fabricated_route(base / "route")
    state = _campaign_state(base)

    # ---- the execution leg, through the ONE validated result contract --------- #
    if mode == MODE_PORTABLE:
        executed = _execute_portable_leg(route=route, state=state,
                                         work=base / "work",
                                         python_exe=Path(sys.executable))
    else:
        executed = _execute_native_leg(route=route, state=state,
                                       work=base / "native", context=context)
    # R02: the campaign CONSUMES the contract instead of indexing into a dictionary it
    # hoped was shaped a certain way. A leg that omits a field is refused here, named.
    consumed = result_contract.validate_result(executed, mode=mode)
    ticket = executed["ticket"]
    completion = dict(executed["completion"])

    controls.append(_tracked(
        "N0",
        lambda: _observed_pass("N0", lambda: _control_execution_is_real(
            executed=executed, mode=mode, host_native=host_native, consumed=consumed)),
        description="the execution leg really ran in this mode"))

    # ---- N1: an INDEPENDENT fabricated session, tampered, then executed ------- #
    # R03: the positive run's stage has already been cleaned and its artifact must never
    # be deserialized again. N1 therefore builds a FRESH fabricated authority, reserves
    # its own authorization, runs its own protected session with a tampered manifest and
    # records the production worker's refusal.
    controls.append(_tracked(
        "N1",
        lambda: _observed_pass("N1", lambda: _n1_tamper_manifest_fresh_session(
            base=base, mode=mode, context=context)),
        description="a tampered manifest is refused by a fresh protected session"))

    # ---- N2: a substituted sibling digest cannot enter the envelope --------------
    controls.append(_tracked(
        "N2",
        lambda: _expect_refusal("N2", lambda: _n2_sibling_substitution(
            ticket=ticket, issuance=issuance)),
        description="a substituted sibling digest cannot enter the envelope"))

    # ---- N3: the DIRECT kernel-backed control, on THIS execution ---------------
    controls.append(_tracked(
        "N3",
        lambda: _n3_kill_on_close(executed=executed, consumed=consumed),
        description="kill-on-close is observed directly, on a live child"))

    # ---- N4: quarantine must refuse ---------------------------------------------
    controls.append(_tracked(
        "N4",
        lambda: _expect_refusal("N4", lambda: _n4_quarantine(route=route)),
        description="quarantine refuses a malformed artifact"))

    # ---- N5: a second deserialization is refused --------------------------------
    controls.append(_tracked(
        "N5",
        lambda: _expect_refusal("N5", lambda: _n5_second_deserialization(
            executed=executed, ticket=ticket, route=route, issuance=issuance)),
        description="a second deserialization is refused"))

    # ---- N6: an unexpected warning is refused -----------------------------------
    controls.append(_tracked(
        "N6",
        lambda: _expect_refusal("N6", _n6_unexpected_warning),
        description="an unexpected warning is refused"))

    # ---- N7: the authorization cannot be replayed --------------------------------
    controls.append(_tracked(
        "N7",
        lambda: _expect_refusal("N7", lambda: _n7_replay(
            state=state, ticket=ticket)),
        description="the authorization cannot be replayed"))

    # ---- N8: revocation before issuance stops the ISSUANCE entry ----------------
    controls.append(_tracked(
        "N8",
        lambda: _expect_refusal("N8", lambda: _n8_revocation_at_issuance(
            executed=executed, route=route, base=base)),
        description="a revoked authorization cannot reach issuance"))

    # ---- N9: the high-water mark cannot go backwards -----------------------------
    controls.append(_tracked(
        "N9",
        lambda: _expect_refusal(
            "N9", lambda: _n9_high_water(state_dir=base / "state_n9")),
        description="a regressed high-water mark is refused"))

    # ---- N10: fabricated evidence cannot be used as genuine ----------------------
    controls.append(_tracked(
        "N10",
        lambda: _expect_refusal("N10", lambda: _n10_relabelled_envelope(
            executed=executed, route=route, issuance=issuance)),
        description="fabricated evidence is refused for genuine use"))

    # ---- N11: off-pin runtime cannot become evidence -----------------------------
    controls.append(_tracked(
        "N11",
        lambda: _n11_off_pin(route=route, executed=executed),
        description="an off-pin runtime cannot be qualified as pinned"))

    # ---- N12: simulated custody cannot be presented as native -------------------
    controls.append(_tracked(
        "N12",
        lambda: _expect_refusal("N12", lambda: _n12_simulated_custody(
            executed=executed, evidence=evidence_ref(), runner=runner)),
        description="simulated custody cannot be presented as native"))

    # ---- N13: a surviving process blocks issuance -------------------------------
    controls.append(_tracked(
        "N13",
        lambda: _expect_refusal("N13", lambda: _n13_cleanup(
            executed=executed, issuance=issuance)),
        description="a surviving process blocks issuance"))

    # ---- N14: a structural claim is not a measurement ---------------------------
    controls.append(_tracked(
        "N14",
        lambda: _expect_refusal("N14", lambda: _n14_structural_claim(
            executed=executed, evidence=evidence_ref())),
        description="a structural claim is not a measurement"))

    # ---- operational-only controls: named, never claimed -----------------------
    operational = [
        ("O1", "genuine Ed25519 execution-authorization key",
         "does not exist in this tree and may not be created here"),
        ("O2", "evidence-issuance key and independent review anchor",
         "operational provisioning, NOT_AUTHORIZED"),
        ("O3", "the owner's real producer HMAC key",
         "exists in the accepted bundle and was not read, copied or regenerated"),
        ("O4", "genuine operational authority provisioning",
         "GENUINE_AUTHORITY_PROVISIONING=NOT_AUTHORIZED; the fabricated native "
         "campaign needs none, and N3 is a kernel observation, not an authority"),
        ("O5", "the single original-artifact execution",
         "REAL_A2=NOT_RUN; the owner's artifact was never accessed"),
        ("O6", "genuine evidence issuance and audit",
         "GENUINE_EVIDENCE_ISSUANCE=NOT_AUTHORIZED"),
    ]

    passed = [c for c in controls if c.passed]
    failed = [c for c in controls if not c.passed and c.observed != "not_claimed"]
    not_claimed = [c for c in controls if c.observed == "not_claimed"]
    classifications: dict[str, int] = {}
    for control in controls:
        classifications[control.classification] = classifications.get(
            control.classification, 0) + 1
    report = {
        "campaign": CAMPAIGN_ID,
        "schema_version": CAMPAIGN_SCHEMA,
        "mode": mode,
        "modes_executed": [mode],
        "mutually_exclusive_modes": True,
        "declared_mode_matches_execution": (
            consumed["mode"] == mode
            and consumed["execution_mode"] == (
                "NATIVE_PROTECTED_SESSION" if mode == MODE_NATIVE
                else "PORTABLE_STAGED")),
        "claim": "TECHNICAL_ONLY_FABRICATED",
        "prerequisites": prerequisites,
        "host": {"platform": sys.platform,
                 "custody": runner.custody_class(),
                 "native_session_available": host_native},
        "context": (context.report() if context is not None else None),
        "counts": {"controls": len(controls), "passed": len(passed),
                   "failed": len(failed), "not_claimed": len(not_claimed)},
        "classifications": classifications,
        "controls": [control.summary() for control in controls],
        "failures": [control.summary() for control in failed],
        "not_claimed_controls": [control.summary() for control in not_claimed],
        "operational_prerequisites": [
            {"key": key, "requirement": text, "state": why}
            for key, text, why in operational],
        "execution": _execution_evidence(executed=executed, mode=mode),
        "leg_result": consumed,
        "declaration": dict(executed["declaration"]),
        "completion": completion,
        "terminal_state": _terminal_state(state=state, ticket=ticket,
                                          base=base, executed=executed),
        "governance": {
            "REAL_A2": "NOT_RUN",
            "GENUINE_AUTHORITY_PROVISIONING": "NOT_AUTHORIZED",
            "GENUINE_EVIDENCE_ISSUANCE": "NOT_AUTHORIZED",
            "HISTORICAL_ADMISSION": "CLOSED",
            "A3": "NOT_AUTHORIZED",
            "B": "NOT_AUTHORIZED",
            "MERGE": "HOLD",
            "clinical_use_authorized": False,
            "serving_eligibility": "RESEARCH_ONLY",
        },
        "not_claimed": [
            "genuine authority provisioning",
            "genuine evidence issuance",
            "any observation of the owner's original artifact",
            "clinical validity or serving eligibility",
        ] + (["native Windows execution"] if mode == MODE_PORTABLE else []),
        # R01/§11: "fully passed" means EVERY control executed and passed. A portable
        # run therefore never reports it, because the native-only controls cannot be
        # executed here and pretending otherwise is the defect this field exists for.
        "fully_passed": bool(not failed and not not_claimed),
        # What the MODE owes, stated separately from what the whole campaign could do, so
        # the exit code never has to guess: portable is answerable for the controls it
        # declares in scope, native is answerable for all fifteen.
        "required_controls": [c.key for c in controls
                              if c.key in _required_controls(mode)],
        "required_controls_unexecuted": [c.key for c in not_claimed
                                         if c.key in _required_controls(mode)],
        "out_of_scope_controls": [
            {"control": c.key,
             "why": "requires the owner's Windows host; not in the scope this mode "
                    "declares, so it is NOT CLAIMED and not counted as passed"}
            for c in not_claimed if c.key not in _required_controls(mode)],
        "no_required_control_failed": bool(
            not failed and not [c for c in not_claimed
                                if c.key in _required_controls(mode)]),
    }
    return report


def _required_controls(mode: str) -> tuple[str, ...]:
    """Which controls THIS MODE is answerable for.

    The portable mode is a real execution on a host with no kernel containment, and it
    says so in its declaration; it is answerable for the controls that do not need that
    facility. The native mode is answerable for every one of them, which is why a native
    campaign with a single unexecuted control is not a passing campaign (§11).
    """
    native_only = {"N3"}
    return tuple(key for key in ALL_CONTROLS if mode == MODE_NATIVE or key not in native_only)


def evidence_ref() -> Any:
    """The evidence module, imported once per call (it imports lazily in places)."""
    from term1_ai_worker import a2_seam_evidence as evidence
    return evidence


def _staging_available() -> bool:
    """Whether the accepted protected session is importable here. Non-mutating."""
    try:
        from term1_ai_worker import windows_protected_staging as staging
    except Exception:                                   # noqa: BLE001 - not provable
        return False
    return callable(getattr(staging, "execute_protected_stage_session", None))


def _campaign_state(base: Path) -> Any:
    """One consumption state for the whole campaign, plus its ledger."""
    from term1_ai_worker import empirical_candidate as candidate

    return candidate.LocalConsumptionState(state_dir=base / "state")


def _execution_evidence(*, executed: Mapping[str, Any], mode: str) -> dict:
    """What actually ran, in the terms of the mode that ran it (R04).

    The custody class is the DECLARATION's measured value, so a native fabricated run
    reports the protected custody it really had and a portable run can never claim it.
    """
    declaration = dict(executed["declaration"])
    if mode == MODE_PORTABLE:
        subprocess_report = dict(executed["subprocess"])
        actual = dict(executed["actual"])
        return {
            "leg": "portable_staged_subprocess",
            "subprocess_returncode": subprocess_report["returncode"],
            "child_pid": actual["child_pid"],
            "child_pid_observed_by": actual["child_pid_observed_by"],
            "report_bytes_sha256": executed["report_bytes_sha256"],
            "report_bytes_len": executed["report_bytes_len"],
            "staged_program": actual["staged_program"],
            "python_flags": actual["python_flags"],
            "cwd_outside_repository": actual["cwd_outside_repository"],
            "cleanup_verified": executed["cleanup_verified"],
            "custody": declaration["measured_custody"],
            "custody_native": declaration["measured_custody"] == "NATIVE_HANDLE_PINNED",
            "execution_mode": declaration["execution_mode"],
            "genuine_eligible": declaration["genuine_eligible"],
            "simulated_observations": sorted(executed.get("simulated") or {}),
        }
    session = dict(executed["session"])
    observations = dict(executed["native_observations"])
    containment = dict(executed.get("containment") or {})
    return {
        "leg": "accepted_protected_session",
        "report_bytes_sha256": executed["report_bytes_sha256"],
        "report_bytes_len": executed["report_bytes_len"],
        "worker_pid": observations.get("worker_pid"),
        "report_bytes_present": observations.get("report_bytes_present"),
        "created_suspended": observations.get("created_suspended"),
        "job_bound_before_resume": observations.get("job_bound_before_resume"),
        "job_kill_on_close_configured": observations.get("job_kill_on_close_configured"),
        "descendants_terminated_verified": observations.get(
            "descendants_terminated_verified"),
        "active_job_processes_remaining": observations.get(
            "active_job_processes_remaining"),
        "open_handles_remaining": observations.get("open_handles_remaining"),
        "run_root_removed_verified": observations.get("run_root_removed_verified"),
        "cleanup_verified": bool(executed["cleanup_verified"]),
        "custody": declaration["measured_custody"],
        "custody_native": declaration["measured_custody"] == "NATIVE_HANDLE_PINNED",
        "execution_mode": declaration["execution_mode"],
        "genuine_eligible": declaration["genuine_eligible"],
        "session_keys": sorted(session) if isinstance(session, Mapping) else [],
        "simulated_observations": sorted(executed.get("simulated") or {}),
        "observation_classes": dict(observations.get("observation_classes") or {}),
        "containment_enforced": containment.get("enforced"),
    }


def _terminal_state(*, state: Any, ticket: Any, base: Path,
                    executed: Mapping[str, Any]) -> dict:
    """The durable terminal state of the execution authorization (R07).

    Reported from the stores themselves, and reconciled if the two writes disagree --
    which is what an interruption between them looks like. The reconciliation can only
    APPLY a decision the ledger already holds; it never invents one.
    """
    from term1_ai_worker import empirical_ledger as ledger

    authorization_id = str(executed["authorization_id"])
    journal = ledger.CompletionLedger(Path(getattr(state, "state_dir", base / "state")))
    try:
        reconciled = ledger.reconcile_terminal_state(
            ledger=journal, state=state, authorization_id=authorization_id)
        consistent = True
    except ledger.LedgerRefusal as refusal:
        reconciled = {"outcome": "REFUSED", "code": refusal.code,
                      "detail": refusal.detail}
        consistent = False
    return {
        "authorization_id": authorization_id,
        "ledger_decision": (journal.decision_for(authorization_id) or {}).get(
            "decision"),
        "consumed": authorization_id in tuple(state.consumed()),
        "still_reserved": authorization_id in tuple(state.reserved()),
        "reserved_before_execution": bool(
            executed.get("reservation_authorization_id") == authorization_id),
        "reconciliation": reconciled,
        "consistent": consistent,
        "ledger_digest": ledger.ledger_digest(journal),
        "atomicity": "NOT_CLAIMED",
        "two_writes": ["completion_ledger.json", "consumption_state.json"],
    }


# --------------------------------------------------------------------------- #
# the controls, one function each so the campaign reads as a list of claims
# --------------------------------------------------------------------------- #

def _control_execution_is_real(*, executed: Mapping[str, Any], mode: str,
                               host_native: bool, consumed: Mapping[str, Any]) -> dict:
    """N0: the execution actually happened, and the mode claims only what it did."""
    completion = dict(executed["completion"])
    if completion.get("decision") != "COMMITTED":
        raise CampaignRefusal("campaign_execution_not_committed",
                              str(completion.get("reason")))
    if mode == MODE_NATIVE and not host_native:
        raise CampaignRefusal("campaign_native_claim_on_non_native_host")
    declaration = dict(executed["declaration"])
    expected_mode = ("NATIVE_PROTECTED_SESSION" if mode == MODE_NATIVE
                     else "PORTABLE_STAGED")
    if declaration["execution_mode"] != expected_mode:
        # R04: the declared mode and the executed mode are the same fact or the report
        # is describing a run that did not happen
        raise CampaignRefusal("campaign_declared_mode_mismatch",
                              declaration["execution_mode"])
    if declaration["authority_domain"] != "TEST_ONLY_FABRICATED":
        raise CampaignRefusal("campaign_fabricated_run_claimed_operational_authority")
    if declaration["genuine_eligible"] is not False:
        # a fabricated run can NEVER be genuine-eligible, in any mode
        raise CampaignRefusal("campaign_fabricated_run_genuine_eligible")
    if mode == MODE_PORTABLE:
        if declaration["measured_custody"] != "SIMULATED_CAPTURE_BYTES":
            raise CampaignRefusal("campaign_portable_custody_misreported")
        if not isinstance(executed["actual"]["child_pid"], int):
            raise CampaignRefusal("campaign_child_pid_not_observed")
    return {"decision": completion["decision"], "phase": completion["phase"],
            "mode": mode, "host_native": host_native,
            "execution_mode": declaration["execution_mode"],
            "measured_custody": declaration["measured_custody"],
            "genuine_eligible": declaration["genuine_eligible"],
            "contract_keys": consumed["keys_present"]}


#: V13-R5/F01 — the workspace parent N1 creates inside the authorized campaign root.
#: The accepted session creates its own nonce-named ``cai_a1_stage_*`` run root inside
#: it; this directory exists only so that parent EXISTS when the NTFS/ancestor guard,
#: which requires ``p.exists()``, is asked about it.
N1_WORKSPACE_DIR_NAME = "work"

#: V13-R5/F02 — the ONE state directory N1's authorization is recorded in. It is
#: ``<campaign root>/n1/state``, the same directory the consumption state uses, so the
#: terminal decision and the reservation it disposes of are never in two places.
N1_STATE_DIR_NAME = "state"

#: V13-R5/F02 — the ledger's location, stated for the operator in the report. V13-R4
#: used ``root / "n1"`` here while the state lived in ``root / "state"``, which put the
#: ledger in ``<campaign root>/n1/n1/completion_ledger.json`` -- one level deeper than
#: the path anyone would inspect, and absent from the path the owner checked.
N1_LEDGER_PATH_NOTE = "<campaign_root>/n1/state/completion_ledger.json"

#: V13-R5/F03 — the refusal a tampered anchor manifest must produce, from the
#: production digest gate (``a2_seam_native_runner`` step 2 and the launcher's staged-
#: digest proof). Declared once; the control reads it, never re-spells it.
N1_EXPECTED_REFUSAL = "anchor_manifest_digest_mismatch"


def _n1_workspace_parent(*, root: Path) -> Path:
    """F01/R5: the EXISTING workspace parent N1 hands the accepted protected session.

    V13-R4 passed ``root / "work"`` and never created it. The accepted
    :func:`windows_stage_security.verify_ntfs_volume_and_ancestors` requires
    ``p.exists()``, so on the owner's host N1 refused with
    ``invalid_workspace_parent_path`` *before* the session was entered -- one failed
    control in an otherwise passing campaign, and, because the refusal happened before
    the terminal-decision site existed, a reserved authorization with no ledger entry.

    The directory is created HERE, inside the authorized campaign root (which itself
    lies under the owner's external workspace), with ``mkdir(parents=True,
    exist_ok=True)``. Nothing about the guard is relaxed: the session still runs the
    real NTFS volume check, the real reparse-point walk over every ancestor, the real
    ``_assert_workspace_outside_repo`` containment check and the real handle pinning
    against this directory. What changes is only that the path N1 offers is a path that
    exists, which is exactly the precondition the guard documents.

    ``exist_ok=True`` is deliberate rather than accidental: a retried N1 (a second
    control run, a re-entered campaign) must reuse the parent it already made instead
    of failing on its own earlier success. It is NOT a way to weaken the "fresh"
    property of the session: freshness is the nonce-named ``cai_a1_stage_*`` run root
    the session creates inside this parent, and the session owns that.
    """
    parent = Path(root) / N1_WORKSPACE_DIR_NAME
    try:
        parent.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        # a bounded, path-free statement: the caller reports code+diagnostic, never the
        # owner's directory layout
        raise CampaignRefusal("campaign_n1_workspace_parent_unavailable",
                              type(error).__name__) from None
    if not parent.is_dir():
        raise CampaignRefusal("campaign_n1_workspace_parent_unavailable", "not_a_directory")
    return parent


def _n1_positive_leg_snapshot(*, campaign_state: Any, authorization_id: str) -> dict:
    """F02/R5: the POSITIVE leg's durable position, read BEFORE N1 touches anything.

    N1 shares one consumption state with the positive leg, so "N1's burn did not disturb
    the positive leg" has to be a comparison against a reading taken beforehand, not an
    assertion written from memory. Only durable values are read, and the position is
    read from the store rather than carried in a module global.
    """
    authorization_id = str(authorization_id)
    return {
        "authorization_id": authorization_id,
        "high_water": int(campaign_state.high_water()),
        "positive_consumed": authorization_id in tuple(campaign_state.consumed()),
        "positive_still_reserved": authorization_id in tuple(campaign_state.reserved()),
    }


def _n1_parse_worker_code(*, outcome: Mapping[str, Any]) -> str:
    """F03/R5: the refusal code the WORKER PROGRAM itself published, if it published one.

    Two transports carry it, and both belong to the production machinery:

    * the launcher gate -- ``execute_protected_stage_session`` catches the refusal
      raised inside the caller's staged program and re-raises it as a
      ``ProtectedStagingError`` whose ``diagnostics["failure_code"]`` is that exact code
      (see ``windows_protected_staging`` step 5-6, ``worker_process_nonzero_exit``);
    * the worker's own ``campaign_probe.json`` report, when the worker exited on its own
      terms and wrote one (the portable staged path reads it directly).

    Nothing here maps, guesses or maps-in a code: an absent code stays absent, and a
    different code stays different. The control's PASS depends on this value, so a
    generic infrastructure failure can never be promoted into the expected refusal.
    """
    observed = str((outcome.get("report") or {}).get("code") or "")
    if observed:
        return observed
    diagnostics = outcome.get("diagnostics")
    if isinstance(diagnostics, Mapping):
        return str(diagnostics.get("failure_code") or "")
    return ""


def _n1_refusal_transport(*, outcome: Mapping[str, Any], expected: str) -> dict:
    """F03/R5: the end-to-end refusal TRANSPORT, stated exactly as observed.

    ``accepted`` is true only for the one shape the control is allowed to accept: the
    production mechanism produced the expected code, and every other fact agrees with
    it. The three ways a run can fail to be that shape are named, never smoothed over:

    * ``exit_zero`` -- no refusal at all;
    * ``unexpected_code`` -- a refusal, but not this one (the original infrastructure
      error keeps its own code; it is not overwritten by the expected string);
    * ``no_observable_code`` -- a non-zero exit with no code on either transport.
    """
    returncode = outcome.get("returncode")
    code = _n1_parse_worker_code(outcome=outcome)
    if returncode == 0:
        status = "exit_zero"
    elif not code:
        status = "no_observable_code"
    elif code != expected:
        status = "unexpected_code"
    else:
        status = "expected_refusal_observed"
    return {"status": status, "exit_code": returncode, "code": code,
            "expected_code": expected,
            "accepted": status == "expected_refusal_observed",
            "nonzero_exit_alone_is_not_acceptance": True,
            "code_source": ("worker_report" if (outcome.get("report") or {}).get("code")
                            else ("launcher_diagnostics"
                                  if isinstance(outcome.get("diagnostics"), Mapping)
                                  else "none"))}


def _n1_terminal_from_ledger(*, state: Any, terminal: Mapping[str, Any],
                             state_dir: Path) -> dict:
    """F02/R5: the terminal decision, read back from the DURABLE ledger and store.

    ``_burn_independent_authorization`` already re-reads the store. This re-reads the
    LEDGER -- the file on disk, through a fresh handle -- so the decision the control
    reports is the one a later reader will find, not the one the site returned.

    The ledger is at the N1 state directory, documented in :data:`N1_LEDGER_PATH_NOTE`:
    ``<campaign root>/n1/state/completion_ledger.json``, beside
    ``consumption_state.json``, written by the ONE :class:`CompletionSite` N1 mints.
    """
    from term1_ai_worker import empirical_ledger as ledger

    journal = ledger.CompletionLedger(Path(state_dir))
    entry = journal.decision_for(str(terminal["authorization_id"])) or {}
    reserved = str(terminal["authorization_id"]) in tuple(state.reserved())
    consumed = str(terminal["authorization_id"]) in tuple(state.consumed())
    problems: list[str] = []
    if str(entry.get("decision") or "") != "BURNED":
        problems.append("ledger_decision_not_burned")
    if str(entry.get("phase") or "") not in ledger.PHASES:
        problems.append("ledger_phase_not_a_known_phase")
    if consumed is not True:
        problems.append("authorization_not_consumed")
    if reserved is not False:
        problems.append("authorization_still_reserved")
    return {
        "decision": str(entry.get("decision") or "ABSENT"),
        "phase": str(entry.get("phase") or ""),
        "reason": str(entry.get("reason") or "")[:120],
        "executed": entry.get("executed"),
        "executor_ran": entry.get("executor_ran"),
        "evidence_validated": entry.get("evidence_validated"),
        "consumed": consumed,
        "still_reserved": reserved,
        "ledger_entries": len(journal.entries()),
        "ledger_digest": ledger.ledger_digest(journal),
        "ledger_path": N1_LEDGER_PATH_NOTE,
        "consistent": not problems,
        "problems": problems,
        "atomicity": "NOT_CLAIMED",
    }


def _n1_tamper_manifest_fresh_session(*, base: Path, mode: str,
                                      context: Any) -> dict:
    """N1: tamper the manifest of an INDEPENDENT fabricated session, and run it (R03).

    The V13 control edited the positive run's stage directory, which the accepted session
    had already cleaned; and in native mode there was no stage directory at all, so the
    control refused with ``campaign_n1_requires_staged_directory`` and N1 could never
    execute where it mattered. Here:

    * a FRESH fabricated authority and a FRESH consumption state are built;
    * a FRESH authorization is reserved through the same durable state machine;
    * the terminal-decision site is constructed IMMEDIATELY after that reservation, so
      every later step -- including an unexpected failure -- reaches exactly one durable
      decision (V13-R5/F02);
    * the session is assembled by the same spec/manifest/launch machinery the positive
      run used, in the same mode, with an EXISTING workspace parent (V13-R5/F01);
    * the MANIFEST is tampered before launch, and the spec still names the untampered
      digest;
    * the production worker is launched and must refuse with its own code
      (``anchor_manifest_digest_mismatch``), which is asserted from the transport the
      production mechanism actually used (V13-R5/F03).

    The positive run's artifact is never touched and never deserialized again, and the
    positive leg's durable position is snapshotted first so "N1 did not disturb it" is a
    comparison rather than a claim.
    """
    from term1_ai_worker import a2_seam_native_runner as native
    from term1_ai_worker import empirical_connected as connected
    from term1_ai_worker import empirical_ledger as ledger
    from term1_ai_worker import empirical_runner as runner
    from term1_ai_worker import empirical_verification as verification

    root = Path(base) / "n1"
    # R2: N1 is driven directly by the contract test as well as by the campaign, and it
    # builds fabricated authority in either case, so the engineering-harness precondition
    # that authorizes a TEST-ONLY boundary is asserted here -- the same way
    # ``run_campaign`` asserts it, and never for an operational route.
    os.environ.setdefault("CARDIOASSIST_A2_ENGINEERING_HARNESS", "1")
    route = verification.build_fabricated_route(root / "route", high_water_seq=1)
    # V13-R5/F02: the state directory is ``root / "state"`` (``_campaign_state``), the
    # ledger is written INTO that same directory, and neither may drift into
    # ``root / "n1"`` / ``root / "n1" / "n1"`` again. Both are stated once, here.
    state = _campaign_state(root)
    from term1_ai_worker import empirical_candidate as candidate

    # ---- the positive leg's durable position, BEFORE N1 touches anything -------- #
    # NOTE the two different stores, deliberately: the POSITIVE leg's authorization lives
    # in ``base/state`` (``_campaign_state(base)``), while N1's own authorization lives in
    # ``base/n1/state``. Reading the baseline from N1's store found only N1's own fresh
    # reservation and compared the wrong authorization entirely.
    campaign_state = _campaign_state(Path(base))
    positive_authorization_id = _positive_leg_authorization_id(
        campaign_state=campaign_state)
    baseline = (None if positive_authorization_id is None
                else _n1_positive_leg_snapshot(
                    campaign_state=campaign_state,
                    authorization_id=positive_authorization_id))

    ticket = candidate.authorize_empirical_execution(
        expected_identity=route.identity, captured=route.captured,
        grant=route.authorization, registry_entry=route.registry,
        policy=route.policy, now_utc=route.now_utc, boundary=route.boundary,
        measured_runtime_versions=verification.measure_runtime(),
        custody=runner.CUSTODY_SIMULATED)
    state.reserve(authorization_id=ticket.authorization_id,
                  high_water_seq=ticket.high_water_seq, now_utc=route.now_utc)

    # ---- V13-R5/F02: ONE terminal-decision site, minted immediately after reserve -- #
    # V13-R4 minted it AFTER the refusal was validated, so a refusal (or any other
    # failure) in the workspace check, the spec build, the staging, the launch or the
    # report check skipped the ``finally`` entirely: the authorization stayed RESERVED
    # with NO ledger at all. The site is created here and closed exactly once, in the
    # ``finally`` below, for every outcome -- refusal, success, or unexpected failure.
    site = ledger.CompletionSite(
        state=state, authorization_id=ticket.authorization_id,
        high_water_seq=ticket.high_water_seq, now_utc=route.now_utc,
        state_dir=root / N1_STATE_DIR_NAME)
    # the accepted session's error type is resolved BEFORE the enclosed attempt, so a
    # module-import problem is not silently caught by the ``except`` clause below
    staging_error = _accepted_staging_error()
    refusal_codes: dict = {}
    failure: BaseException | None = None
    try:
        site.reached_phase("authenticated")
        site.reached_phase("reserve_durable")
        proof = state.proof(authorization_id=ticket.authorization_id,
                            high_water_seq=ticket.high_water_seq)
        site.reached_phase("reservation_proof")
        binding = state.binding(proof=proof,
                                authorization_id=ticket.authorization_id,
                                high_water_seq=ticket.high_water_seq)
        site.reached_phase("reservation_binding")
        # the ticket must travel WITH the route: the declared lane and the authorized
        # identity are read from the TICKET (the material phase A authenticated), not
        # from a mutable attribute a caller could set between authorization and staging
        routed = connected._TicketRoute(route, ticket, proof=proof, binding=binding)
        package = runner.build_candidate_source_package()
        manifest = runner.build_anchor_manifest(route=routed, test_only=True)
        # V13-R5/F01: an EXISTING workspace parent, created inside the authorized
        # campaign root before the accepted session is entered.
        workspace_parent = _n1_workspace_parent(root=root)
        operative = runner.build_operative_spec(
            route=routed, now_utc=route.now_utc, workdir=workspace_parent,
            package=package, anchor_manifest=manifest,
            # R2/R04: N1 runs the same production machinery, so it declares the custody
            # its own authorization established (a staged fabricated run: simulated)
            authorized_custody=str(getattr(ticket, "custody", "") or ""))
        site.reached_phase("spec_built")
        # ---- the TAMPER: change the manifest, leave the spec's digest alone ------- #
        tampered = dict(manifest, anchor_commitment_sha256="0" * 64)
        tampered_raw = native.serialize_anchor_manifest(tampered)
        declared_digest = operative["anchor_manifest_sha256"]
        if hashlib.sha256(tampered_raw).hexdigest() == declared_digest:
            raise CampaignRefusal("campaign_n1_tamper_did_not_change_digest")
        manifest_raw = tampered_raw

        # R1: the ACCEPTED wording for "the staged program refused" is kept, because the
        # accepted corrective test pins it; the native launcher gate names itself.
        refused_by = "the staged worker program"
        expected = N1_EXPECTED_REFUSAL
        if mode == MODE_NATIVE:
            # the SAME protected-session mechanism, with a tampered fixture map.
            # Whichever production component refuses -- the launcher's staged-digest gate
            # before the worker is created, or the worker itself -- its own code is the
            # observation, and ``refused_by`` says which. The accepted session wraps a
            # launcher refusal in a ``ProtectedStagingError`` whose ``diagnostics
            # ['failure_code']`` is that exact code, so the code travels on a production
            # channel rather than being reconstructed here.
            try:
                native.execute_empirical_native_leg(
                    staging=native._staging_module(), workspace_parent=workspace_parent,
                    pair=context.pair, password_buffer=context.password_buffer,
                    spec=operative, spec_bytes=native.serialize_spec(operative),
                    candidate_package=package, anchor_manifest=manifest_raw,
                    entry_relative_path=operative["candidate_source_entry"])
            except native.NativeRunnerRefusal as refusal:
                outcome = {"returncode": 1,
                           "report": {"code": str(refusal.code)},
                           "stderr": str(refusal.detail)[:200]}
                refused_by = "the production launcher gate"
            except staging_error as refusal:
                # the launcher refused INSIDE the accepted session: the session's own
                # error carries the worker-program code it observed
                outcome = {"returncode": _n1_diagnostic_int(refusal, "worker_exit_code"),
                           "report": {},
                           "diagnostics": dict(getattr(refusal, "diagnostics", {}) or {}),
                           "stderr": str(getattr(refusal, "detail", ""))[:200]}
                refused_by = "the accepted protected session"
            else:
                raise CampaignRefusal("campaign_n1_native_was_not_refused")
        else:
            stage_layout = connected._materialize_stage(
                stage_dir=workspace_parent / "stage",
                spec_bytes=native.serialize_spec(operative),
                manifest_bytes=manifest_raw, package=package)
            outcome = _run_staged_worker_once(stage_dir=stage_layout["stage"])
        refusal_codes = _n1_refusal_transport(outcome=outcome, expected=expected)
    except BaseException as error:
        # V13-R5/F02: the ORIGINAL failure is kept. It is not converted into the expected
        # refusal and it is not replaced by one -- the burn below is attached to it, and
        # then this same exception keeps propagating.
        failure = error
        raise
    finally:
        # ONE decision, whatever happened above. ``finish`` is called exactly once: on a
        # real refusal it records BURNED at the phase actually reached; on an unexpected
        # failure it records BURNED for the same reason. There is no success-only cleanup
        # and no second terminal write.
        #
        # ``burn_error`` is captured rather than raised here: raising inside ``finally``
        # would REPLACE the in-flight exception, which is precisely the "a misleading
        # bookkeeping failure hides the real infrastructure failure" defect. On the
        # failure path the original exception wins and the burn problem is attached to
        # it; on the success path the burn problem is the refusal, because an
        # authorization that cannot be disposed of is not an acceptable outcome.
        burn_error: BaseException | None = None
        burned: dict = {}
        try:
            burned = _burn_independent_authorization(site=site, ticket=ticket)
        except BaseException as error:                  # noqa: BLE001 - reported below
            burn_error = error
        if failure is not None:
            try:
                setattr(failure, "n1_completion", dict(burned)
                        if burned else {"decision": "UNREADABLE",
                                        "reason": str(getattr(burn_error, "code", "")
                                                      or type(burn_error).__name__)})
            except (AttributeError, TypeError):         # pragma: no cover - read-only
                pass
        elif burn_error is not None:
            raise CampaignRefusal(
                "campaign_n1_terminal_decision_unavailable",
                str(getattr(burn_error, "code", "") or type(burn_error).__name__)) \
                from None

    # ---- the durable re-read: the decision is what the LEDGER says --------------- #
    if not burned:
        raise CampaignRefusal("campaign_n1_terminal_decision_unavailable", "no_decision")
    n1_state_dir = root / N1_STATE_DIR_NAME
    terminal = _n1_terminal_from_ledger(state=state, terminal=burned,
                                        state_dir=n1_state_dir)
    if not refusal_codes.get("accepted"):
        # the run did not produce the expected refusal, so N1 does not pass. The status
        # names which of the three shapes it was, and the burn above still happened.
        raise CampaignRefusal("campaign_n1_refusal_not_observed",
                              str(refusal_codes.get("status") or "unknown"))
    if not terminal["consistent"]:
        raise CampaignRefusal("campaign_n1_terminal_state_incomplete",
                              ",".join(terminal["problems"]))
    # ---- F04/T08: the positive leg's position is compared, when there is one ----- #
    if baseline is not None:
        if int(campaign_state.high_water()) != baseline["high_water"]:
            # a BURN does not advance the high-water mark; a movement here would mean
            # N1's terminal decision touched the positive leg's position
            raise CampaignRefusal("campaign_n1_disturbed_positive_leg", "high_water")
        if not baseline["positive_consumed"] or baseline["positive_still_reserved"]:
            raise CampaignRefusal("campaign_n1_disturbed_positive_leg",
                                  "positive_not_terminal")
        if baseline["authorization_id"] in tuple(campaign_state.reserved()):
            raise CampaignRefusal("campaign_n1_disturbed_positive_leg", "positive_reserved")
        unchanged: dict = {
            "positive_leg_present": True,
            "state_dir": "campaign_root/state (the positive leg)",
            "high_water_before": baseline["high_water"],
            "high_water_after": int(campaign_state.high_water()),
            "positive_terminal_before": baseline["positive_consumed"],
            "positive_still_reserved_after": (
                baseline["authorization_id"] in tuple(campaign_state.reserved())),
            "verified": True,
        }
    else:
        # standalone N1: nothing to compare, and NOTHING is claimed about it
        unchanged = {"positive_leg_present": False, "verified": False,
                     "why": "no_consumed_positive_authorization_in_this_state"}
    return {"worker_exit_code": refusal_codes["exit_code"],
            "worker_refusal": refusal_codes["code"],
            "tamper": "anchor commitment replaced, spec digest untouched",
            "refusal_raised_by": refused_by,
            "refusal_transport": dict(refusal_codes),
            "workspace_parent_created_before_entry": workspace_parent.is_dir(),
            # MEASURED, not declared: the directory N1 created must lie inside the
            # authorized campaign root it was derived from
            "workspace_parent_inside_campaign_root": (
                workspace_parent.resolve().is_relative_to(Path(root).resolve())),
            "independent_session": True,
            "fresh_authorization": ticket.authorization_id,
            "independent_terminal_state": {
                **{key: burned[key] for key in
                   ("decision", "consumed", "still_reserved", "ledger_digest",
                    "atomicity", "phase")},
                **{key: terminal[key] for key in
                   ("ledger_entries", "ledger_path", "consistent", "problems",
                    "executed", "executor_ran", "evidence_validated", "reason")}},
            "positive_leg_unchanged": unchanged,
            "mode": mode}


def _accepted_staging_error() -> type:
    """The accepted staging error type, from its OWNING module (F03/R5).

    Deliberately not read off the injected staging object: the type that describes a
    session refusal is a production class, and it must be the same class whether the
    campaign was handed the real module or a contract substitute. Reading it from the
    module keeps the ``except`` clause about the PRODUCTION error rather than about
    whatever attribute an injected double happens to carry.

    The import is lazy because the module pulls in a large Windows-shaped surface; it is
    imported here at the point of use rather than at campaign import time.
    """
    from term1_ai_worker import windows_protected_staging as staging

    return staging.ProtectedStagingError


def _n1_diagnostic_int(error: BaseException, name: str) -> int | None:
    """A diagnostic integer the accepted session published, or ``None`` (F03/R5).

    The accepted error carries bounded ``diagnostics``; the worker's exit status is one
    of them. It is read when it is an ``int`` and reported as ``None`` when the session
    never launched a worker -- never defaulted to a plausible number.
    """
    diagnostics = getattr(error, "diagnostics", None)
    if not isinstance(diagnostics, Mapping):
        return None
    value = diagnostics.get(name)
    return value if type(value) is int else None


def _positive_leg_authorization_id(*, campaign_state: Any) -> str | None:
    """The POSITIVE leg's authorization id, from the durable store (F02/R5).

    Read from the consumption state rather than remembered in a module global: N1 may be
    driven by the campaign or by a contract test, and the value it must not disturb is
    the one on disk.

    ``None`` is returned when no authorization has been consumed yet, which is the
    standalone case (a contract test driving N1 alone on a fresh root). In that case
    there is no positive leg to have disturbed, and the report says so explicitly rather
    than claiming an unchanged position it never measured. Inside a campaign the positive
    leg has always run by the time N1 executes, so the comparison is real there.
    """
    consumed = tuple(campaign_state.consumed())
    return consumed[-1] if consumed else None


def _burn_independent_authorization(*, site: Any, ticket: Any) -> dict:
    """Drive the N1 authorization to its only lawful terminal state: BURNED (R2/R06).

    A refused run did not execute, so the durable decision must be BURNED, and the store
    must show the authorization as consumed and no longer reserved. Every clause is read
    back from the durable store afterwards -- the completion call is not evidence that the
    state moved, so the state is re-read and reported.

    V13-R5/F02 changed TWO things here, both about placement rather than principle:

    * the :class:`CompletionSite` is now CONSTRUCTED by the caller immediately after the
      reservation and passed in, so this function is the ``finally`` action rather than
      something a success path reaches. A failure before the refusal is validated (the
      V13-R4 shape: missing workspace parent) therefore still ends the authorization.
    * the ledger lives in the site's ``state_dir`` -- which N1 now sets to
      ``<campaign root>/n1/state``, beside the consumption state -- instead of
      ``<campaign root>/n1/n1``. The nested path was why the owner's inspection of
      ``n1/state/completion_ledger.json`` found nothing: the ledger had been written, when
      it was written at all, one level deeper than the state it describes. Both facts
      come from the ONE ``CompletionSite``, so they cannot disagree.

    ``CompletionSite`` reports the phase it actually reached, and it is used rather than
    invented: the campaign asserts the BURN, not a phase name of its own choosing.
    """
    from term1_ai_worker import empirical_ledger as ledger

    site.finish(executed=False, reason="campaign_n1_anchor_manifest_tampered")
    entry = site.ledger.decision_for(ticket.authorization_id)
    reserved = str(ticket.authorization_id) in tuple(site.state.reserved())
    consumed = str(ticket.authorization_id) in tuple(site.state.consumed())
    if (entry or {}).get("decision") != "BURNED":
        raise CampaignRefusal("campaign_n1_terminal_decision_not_burned",
                              str((entry or {}).get("decision")))
    if consumed is not True or reserved is not False:
        # the burn did not reach the durable consumption store: fail closed
        raise CampaignRefusal("campaign_n1_terminal_state_incomplete",
                              f"consumed={consumed} reserved={reserved}")
    # NOTE what is NOT returned: the ledger's absolute directory. It is a real path on
    # the owner's disk, and the control's detail travels into the campaign report. The
    # reader that re-opens the ledger is given the directory directly; the REPORT names
    # it by constant (``N1_LEDGER_PATH_NOTE``).
    return {"authorization_id": str(ticket.authorization_id),
            "decision": "BURNED", "consumed": True, "still_reserved": False,
            "phase": str((entry or {}).get("phase") or ""),
            "ledger_digest": ledger.ledger_digest(site.ledger),
            "atomicity": "NOT_CLAIMED"}


def _run_staged_worker_once(*, stage_dir: Path,
                            python_exe: Path | None = None) -> dict[str, Any]:
    """Run the staged TEST-ONLY entry once and return its code/report.

    Deliberately the real program with the real flags: a control that reaches the
    worker and is refused there is evidence about the worker, not about the campaign.
    """
    from term1_ai_worker import empirical_connected as connected

    entry = (stage_dir / connected.native.WORKER_STAGE_SUBDIR_NAME
             / connected.native.A2_TEST_ONLY_ENTRY_RELATIVE_PATH)
    report = stage_dir / connected.native.WORKER_IO_DIR_NAME / "campaign_probe.json"
    if report.is_file():
        report.unlink()
    child_cwd = stage_dir.parent / "campaign_child_cwd"
    child_cwd.mkdir(parents=True, exist_ok=True)
    completed = subprocess.run(
        [str(python_exe or sys.executable), "-I", "-P", "-B", str(entry),
         "--test-only",
         "--spec-file", str(stage_dir / connected.native.A2_SPEC_FILENAME),
         "--report-file", str(report)],
        cwd=str(child_cwd),
        env=dict(connected._CHILD_ENV),
        capture_output=True, check=False)
    document = {}
    if report.is_file():
        try:
            document = json.loads(report.read_bytes().decode("utf-8"))
        except (ValueError, UnicodeError):
            document = {}
    return {"returncode": completed.returncode, "report": document,
            "stderr": completed.stderr.decode("utf-8", "replace")[-400:]}


def _require_worker_refusal(outcome: Mapping[str, Any], code: str) -> None:
    """A worker refusal is a NON-ZERO exit AND that refusal code in its own report."""
    if outcome.get("returncode") == 0:
        raise CampaignRefusal("campaign_control_was_not_refused", "exit_zero")
    observed = str((outcome.get("report") or {}).get("code") or "")
    if observed != code:
        raise CampaignRefusal("campaign_unexpected_worker_refusal",
                              observed or "no_code")


def _n2_sibling_substitution(*, ticket: Any, issuance: Any) -> None:
    swapped = dict(ticket.sibling_sha256s)
    swapped[next(iter(swapped))] = "0" * 64
    issuance.require_sibling_set(record_siblings=swapped, ticket=ticket)


def _n3_kill_on_close(*, executed: Mapping[str, Any],
                      consumed: Mapping[str, Any]) -> Control:
    """N3: the DIRECT kernel-backed control, gated on the EXECUTION (R05).

    Eligibility comes from the declaration and the observation provenance -- how this leg
    ran and where its containment numbers came from -- never from what the host is
    capable of. So a portable run on a Windows host stays ineligible, and a native run
    that somehow carried simulated values stays ineligible too.

    When eligible, the control is not read out of the run's own report at all: it is
    EXECUTED as its own experiment (``n3_kill_on_close.run_direct_kill_on_close``), and
    it passes only if a live child inside a kill-on-close job actually dies when the last
    job handle is closed.
    """
    from term1_ai_worker import n3_kill_on_close as control

    gate = control.eligibility(
        execution_mode=str(consumed.get("execution_mode") or ""),
        observation_source=str(
            (executed.get("native_observations") or {}).get("source") or "unknown"),
        simulated_values=dict(executed.get("simulated") or {}))
    if not gate["eligible"]:
        return _not_claimed(
            "N3", REQUIRES_NATIVE_WINDOWS,
            "not observable in this execution: " + ",".join(
                gate["ineligibility_reasons"]))
    try:
        verdict = control.evaluate(execution=executed)
    except control.N3Refusal as refusal:
        # an eligible execution that could not produce direct termination evidence is a
        # FAILED control, not an unclaimed one
        return Control("N3", EXECUTED_REFUSAL, False, refusal.code,
                       {"gate": gate, "detail": refusal.detail})
    if not verdict.get("passed"):
        return _not_claimed("N3", REQUIRES_NATIVE_WINDOWS,
                            "control returned an unclaimed verdict")
    observed = dict(verdict["control"])
    return Control("N3", EXECUTED_PASS, True, observed["code"],
                   {"gate": gate,
                    "child_active_before_close": observed["child_active_before_close"],
                    "child_exited_after_close": observed["child_exited_after_close"],
                    "measured_by": observed["measured_by"],
                    "direct_termination_evidence": True})


def _n4_quarantine(*, route: Any) -> None:
    from term1_ai_worker import conditional_historical as historical
    from term1_ai_worker import empirical_candidate as candidate

    quarantined = dict(route.captured)
    quarantined[historical.QUARANTINE] = b"{}"
    candidate.authenticate_capture(captured=quarantined, boundary=route.boundary)


def _n5_second_deserialization(*, executed: Mapping[str, Any], ticket: Any,
                               route: Any, issuance: Any) -> None:
    """N5: a REAL second construction on a used trace, then the record that admits it.

    V12 asked ``hasattr(worker, "load_joblib_once")`` and silently did nothing when the
    function did not exist, then raised its own refusal. Here the worker's own
    single-use guard is driven with the worker's own helper, and the control requires the
    worker's own refusal code; the record half is kept, so both statements must hold.
    """
    from term1_ai_worker import a2_seam_worker as worker

    report = dict(executed["worker_report"])
    if (report.get("trace") or {}).get("deserializations") != 1:
        raise CampaignRefusal("campaign_n5_baseline_not_single_deserialization")
    # the worker's session code, reached through the worker's own entry point
    observed = worker._refusal_controls(  # noqa: SLF001 - the control it exercises
        brief=_minimal_brief(route=route), identity=report["identity"],
        siblings=report["sibling_sha256s"],
        scratch=Path(tempfile.mkdtemp(prefix="campaign-n5-")))
    if observed.get("passed") is not True:
        raise CampaignRefusal("campaign_n5_worker_guard_did_not_refuse",
                              str(observed.get("observed")))
    doubled = json.loads(json.dumps(report))
    doubled["trace"]["deserializations"] = 2
    built = {"worker_report": doubled, "cleanup": executed["cleanup"],
             "completed_at_utc": completion_clock(executed),
             "reference_status": "NOT_AVAILABLE"}
    issuance.build_final_record(
        completed=built, ticket=ticket, boundary=route.boundary,
        policy_digest=ticket.policy_digest, review_record_sha256="",
        test_only=True, native=False)


def _minimal_brief(*, route: Any) -> Any:
    """A brief carrying only what the worker's refusal control reads."""
    from term1_ai_worker import a2_seam_worker as worker

    return worker.WorkerBrief(
        captured=dict(route.captured),
        bundle_dir_name=route.identity["bundle_dir_name"],
        lane=worker.LANE_CONTEMPORARY_EMPIRICAL,
        custody="SIMULATED_CAPTURE_BYTES", grant={}, trust_anchors={},
        now_utc=route.now_utc, high_water=0,
        expected_commit=route.boundary.commit,
        expected_tree=route.boundary.tree,
        expected_deployment_id=route.boundary.deployment_id)


def completion_clock(executed: Mapping[str, Any]) -> str:
    """The run's own completion time, from the durable decision."""
    return str((executed.get("completion") or {}).get("now_utc") or
               "2026-12-02T12:00:00Z")


def _n6_unexpected_warning() -> None:
    import warnings
    from term1_ai_worker import conditional_historical as historical

    with historical.warnings_strict_scope():
        warnings.warn("unexpected_warning", UserWarning)


def _n7_replay(*, state: Any, ticket: Any) -> None:
    state.reserve(authorization_id=ticket.authorization_id,
                  high_water_seq=ticket.high_water_seq,
                  now_utc="2026-12-02T12:00:00Z")


def _n8_revocation_at_issuance(*, executed: Mapping[str, Any], route: Any,
                               base: Path) -> None:
    """N8: revoke between the run and ISSUANCE, and drive the issuance entry.

    V12 revoked a state file nobody then consulted and called ``assert_not_revoked``
    directly, so the control proved the helper works, not that issuance refuses. Here the
    production issuance entry is called with a state that has the authorization revoked,
    and its own refusal is the observation.
    """
    from term1_ai_worker import empirical_candidate as candidate
    from term1_ai_worker import empirical_runner as runner

    live = candidate.LocalConsumptionState(state_dir=base / "state_n8")
    live.revoke(executed["ticket"].authorization_id)
    runner.issue_test_evidence(
        completed={"worker_report": executed["worker_report"],
                   "cleanup": executed["cleanup"],
                   "boundary": route.boundary,
                   "ticket": executed["ticket"],
                   "policy_digest": executed["ticket"].policy_digest,
                   "review_record_sha256": "",
                   "completed_at_utc": completion_clock(executed),
                   "reference_status": "NOT_AVAILABLE",
                   "reference_evidence_sha256": None},
        issuance_key=b"C" * 32, state=live,
        authorization_id=executed["ticket"].authorization_id)


def _n9_high_water(*, state_dir: Path) -> None:
    from term1_ai_worker import empirical_candidate as candidate

    state = candidate.LocalConsumptionState(state_dir=state_dir)
    state.reserve(authorization_id="a9" * 16, high_water_seq=5,
                  now_utc="2026-12-02T12:00:00Z")
    state.complete(authorization_id="a9" * 16, high_water_seq=5, executed=True)
    state.reserve(authorization_id="b9" * 16, high_water_seq=4,
                  now_utc="2026-12-02T12:00:00Z")


def _n10_relabelled_envelope(*, executed: Mapping[str, Any], route: Any,
                             issuance: Any) -> None:
    """N10: a test envelope relabelled genuine is refused by the genuine contract."""
    from term1_ai_worker import empirical_candidate as candidate

    state = candidate.LocalConsumptionState(
        state_dir=Path(tempfile.mkdtemp(prefix="campaign-n10-")))
    state.reserve(authorization_id=executed["authorization_id"],
                  high_water_seq=executed["ticket"].high_water_seq,
                  now_utc="2026-12-02T12:00:00Z")
    from term1_ai_worker import empirical_connected as connected

    phases = connected.complete_connected_phases(
        connected=executed, route=route, state=state,
        issuance_key=b"I" * 32, now_utc="2026-12-02T12:00:00Z")
    envelope = phases["issuance"]["envelope"]
    if envelope["schema_version"] != issuance.TEST_ENVELOPE_SCHEMA:
        raise CampaignRefusal("campaign_n10_run_was_not_test_domain")
    bindings = dict(envelope["bindings"])
    relabelled = dict(envelope, schema_version=issuance.GENUINE_ENVELOPE_SCHEMA)
    # the expectation set is the envelope's own bindings, deliberately: this control is
    # about the DOMAIN gate, and a partial expectation would make the binding gate refuse
    # first, so the domain check would never be the reason. (A relabelled test envelope
    # cannot survive either gate; the control pins which one speaks.)
    expected = {field: bindings[field] for field in issuance.BINDING_FIELDS}
    # R2/R01: a relabelled TEST envelope is now refused by the accepted-genuine verifier
    # for the most direct reason there is -- the test document carries an out-of-MAC
    # ``bindings`` block, which the genuine format does not have and never accepts. That
    # refusal is what the production verifier produces (``verify_issued_genuine_evidence``
    # refuses the same shape before it reads a single binding), so the control asserts the
    # verifier that actually speaks. The domain refusal is asserted too, on the same
    # document WITHOUT the block, so neither gate can regress unnoticed.
    try:
        issuance.verify_envelope(
            envelope=relabelled, issuance_key=b"I" * 32, expected_bindings=expected)
    except issuance.IssuanceRefusal as refusal:
        if refusal.code == issuance.REFUSAL_ENVELOPE and \
                refusal.detail == "unsigned_bindings_appended":
            stripped = {key: value for key, value in envelope.items()
                        if key != "bindings"}
            issuance.verify_envelope(
                envelope=dict(stripped,
                              schema_version=issuance.GENUINE_ENVELOPE_SCHEMA),
                issuance_key=b"I" * 32, expected_bindings=expected)
            return
        raise
    raise CampaignRefusal("campaign_n10_relabelled_envelope_was_not_refused")


def _n11_off_pin(*, route: Any, executed: Mapping[str, Any]) -> Control:
    """N11: observe the DOWNGRADE, positively, instead of raising a stand-in.

    V12 reached its conclusion and then raised a refusal it invented, so on the owner's
    pinned host the control "passed" by raising. This is a positive observation: the
    ticket, the ledger and the worker report must all agree about whether the run was
    qualified, and the campaign reports which one it saw.
    """
    from term1_ai_worker import empirical_candidate as candidate
    from term1_ai_worker import empirical_runner as runner
    from term1_ai_worker import empirical_verification as verification

    measured = dict(verification.measure_runtime())
    required = dict(verification.REQUIRED_PINS)
    off_pin = measured != required

    def _observe() -> dict:
        ticket = candidate.authorize_empirical_execution(
            expected_identity=route.identity, captured=route.captured,
            grant=route.authorization, registry_entry=route.registry,
            policy=route.policy, now_utc=route.now_utc,
            boundary=route.boundary, measured_runtime_versions=measured,
            custody=runner.CUSTODY_SIMULATED)
        report_runtime = dict(executed["worker_report"]["runtime"])
        downgraded = (report_runtime.get("pins_match") is False
                      and report_runtime.get("technical_only") is True
                      and report_runtime.get("qualification")
                      == "OFF_PIN_TECHNICAL_ONLY")
        if off_pin:
            if ticket.runtime_pinned is not False:
                raise CampaignRefusal("campaign_off_pin_qualified_as_pinned")
            if dict(ticket.runtime) != measured:
                raise CampaignRefusal("campaign_off_pin_measurement_not_recorded")
            if not downgraded:
                raise CampaignRefusal("campaign_off_pin_run_not_downgraded")
            return {"host_pinned": False, "ticket_runtime_pinned": False,
                    "worker_qualification": report_runtime.get("qualification"),
                    "observed": "OFF_PIN_DOWNGRADED"}
        # a pinned host: the honest observation is that the downgrade cannot be produced
        if ticket.runtime_pinned is not True:
            raise CampaignRefusal("campaign_pinned_host_not_qualified")
        return {"host_pinned": True, "ticket_runtime_pinned": True,
                "worker_qualification": report_runtime.get("qualification"),
                "observed": "PINNED_HOST_DOWNGRADE_NOT_EXERCISABLE"}

    return _observed_pass("N11", _observe)


def _n12_simulated_custody(*, executed: Mapping[str, Any], evidence: Any,
                           runner: Any) -> None:
    controls_map = evidence.collect_controls(
        worker_report=executed["worker_report"], cleanup=executed["cleanup"])
    missing = evidence.required_native_controls(controls_map,
                                                custody=runner.CUSTODY_SIMULATED)
    if not missing:
        raise CampaignRefusal("campaign_simulated_custody_satisfied_native")
    raise evidence.EvidenceRefusal("simulated_custody_insufficient")


def _n13_cleanup(*, executed: Mapping[str, Any], issuance: Any) -> None:
    dirty = dict(executed["cleanup"], processes_left=1)
    issuance.require_complete_cleanup(cleanup=dirty)


def _n14_structural_claim(*, executed: Mapping[str, Any], evidence: Any) -> None:
    """N14: a structural claim, projected as a measurement, is refused.

    V12 constructed the projection and then refused it itself. The refusal now comes
    from the consumer's own projector, and the control requires that code.
    """
    cleanup = evidence.measure_cleanup_from_session(
        session=executed["session"], worker_report=executed["worker_report"])
    if "database_opened" in cleanup.get("measured_observations", ()):
        raise CampaignRefusal("campaign_n14_structural_claim_listed_as_measured")
    if "database_opened" not in cleanup.get("structural_claims", ()):
        raise CampaignRefusal("campaign_n14_claim_not_labelled_structural")
    evidence.require_measured_only(
        cleanup=cleanup, demanded=("database_opened",))


# --------------------------------------------------------------------------- #
# the command
# --------------------------------------------------------------------------- #

def main(argv: list[str] | None = None) -> int:
    """The owner-facing command. Exit codes are part of the contract (§11).

    0  every control FAILED none, and every control THIS MODE is answerable for was
       EXECUTED (native: all fifteen; portable: N3 is out of scope and says so)
    1  the campaign ran but a control failed, or a required control was not claimed
    2  the campaign refused to start (bad mode, unsafe credential, incomplete context)
    3  the credential could not be read at all

    ``report["fully_passed"]`` is the STRICTER statement -- every one of the fifteen
    controls executed and passed -- and therefore stays ``false`` for any portable run,
    however clean. The exit code answers "did this mode's campaign fail", the report
    answers "was the whole campaign closed", and they are deliberately not the same bit.
    """
    from term1_ai_worker import empirical_native_context as native_context

    raw_argv = list(sys.argv[1:] if argv is None else argv)
    FAILURE_CONTEXT["phase"] = "not_started"
    LAST_COMPLETION.clear()

    # ---- R01: the credential may never arrive through argv or the environment ---- #
    offending = native_context.password_on_command_line(raw_argv)
    if offending is not None:
        print(json.dumps({"status": "REFUSED",
                          "code": native_context.REFUSAL_PASSWORD_ON_ARGV,
                          "argument": offending}, sort_keys=True))
        return 2
    offending_env = native_context.password_in_environment()
    if offending_env is not None:
        print(json.dumps({"status": "REFUSED",
                          "code": native_context.REFUSAL_PASSWORD_IN_ENV,
                          "variable": offending_env}, sort_keys=True))
        return 2

    parser = argparse.ArgumentParser(
        description="Run the N1-N14 empirical campaign (owner-local, one mode).")
    parser.add_argument("--mode", choices=MODES, default=MODE_PORTABLE,
                        help="portable (any host) or native (owner's Windows host)")
    parser.add_argument("--report", type=Path, default=None,
                        help="Write the sanitized JSON report here.")
    parser.add_argument("--root", type=Path, default=None,
                        help="Scratch root (default: a fresh temporary directory).")
    native_context.add_native_arguments(parser)
    args = parser.parse_args(raw_argv)

    # ---- the READ-ONLY probe: no credential, no directory, no reservation ------- #
    # ``--probe-only`` answers the NATIVE question whatever mode was written, because
    # the native campaign is the only one whose prerequisites can be missing.
    if args.probe_only:
        subject = None
        if args.worker_account or args.worker_python or args.workspace:
            subject = native_context.NativeContext(
                worker_account=str(args.worker_account or ""),
                worker_python=Path(args.worker_python) if args.worker_python
                else Path(""),
                workspace=Path(args.workspace) if args.workspace else Path(""),
                custodian_account=str(args.custodian or ""))
        probe = native_context.probe_native_prerequisites(
            subject=subject, host_can_run_native=host_can_run_native(),
            staging_available=_staging_available())
        probe["mode"] = MODE_NATIVE
        # R2/R05: the probe reports what it actually established. The read-only verdict
        # is ``ready_except_credential`` -- a credential nobody was asked for is not a
        # failed structural prerequisite, and this command must be able to say "ready"
        # before the owner has typed a secret.
        if probe["structurally_ready"] and probe["ready_except_credential"]:
            probe["next"] = ("ready: run the same command with --mode native; the "
                             "credential will be requested then (not by this probe)")
        elif probe["structurally_ready"]:
            probe["next"] = ("structure is ready; the named interpreter's measured pins "
                             "do not equal the required set: " +
                             ",".join(probe["stages"]["runtime"]))
        else:
            probe["next"] = ("supply the missing structural items (" +
                             ",".join(probe["stages"]["structural"]) +
                             "), then re-run this probe; no credentials are requested "
                             "by it")
        # R1: a read-only probe must not create the directory it would write into.
        # V13-R1 created it here, so ``--probe-only --report <missing dir>`` mutating the
        # filesystem contradicted the probe's own ``"mutations": "none"`` claim.
        written = None
        if args.report is not None:
            parent = args.report.parent
            if parent and not parent.exists():
                written = {"written": False, "reason": "parent_directory_absent"}
            else:
                args.report.write_text(
                    json.dumps(dict(probe, report_written=True), indent=2,
                               sort_keys=True) + "\n", encoding="utf-8")
                written = {"written": True}
        probe["report"] = written or {"written": None, "requested": False}
        text = json.dumps(probe, indent=2, sort_keys=True)
        print(text)
        # exit 0 only when the READ-ONLY question is fully answered: structure and
        # runtime qualify. The credential is deliberately not part of this verdict.
        return 0 if probe["ready_except_credential"] else 1

    context = None
    if args.mode == MODE_NATIVE:
        if not _native_arguments(args):
            print(json.dumps({"status": "REFUSED",
                              "code": "native_context_arguments_missing",
                              "required": ["--worker-account", "--worker-python",
                                           "--workspace"]}, sort_keys=True))
            return 2
        try:
            password = native_context.read_password(from_stdin=args.password_stdin)
        except native_context.NativeContextRefusal as refusal:
            print(json.dumps({"status": "REFUSED", "code": refusal.code,
                              "detail": refusal.detail}, sort_keys=True))
            return 3
        context = native_context.acquire_native_context(
            worker_account=str(args.worker_account),
            worker_python=Path(args.worker_python),
            workspace=Path(args.workspace),
            custodian=str(args.custodian or ""), password=password)
        del password

    try:
        report = run_campaign(root=args.root, mode=args.mode, context=context)
    except CampaignRefusal as refusal:
        print(json.dumps({"status": "REFUSED", "code": refusal.code,
                          "detail": refusal.detail,
                          "mode": args.mode}, sort_keys=True))
        return 2
    except BaseException as error:                      # noqa: BLE001 - normalized
        # V13-R3/F04: the owner's real native run exited on an unhandled traceback with
        # NO sanitized report, so the failure left the operator nothing to send. A
        # bounded refusal report is written instead -- and it is written as a REFUSAL,
        # never as evidence: it cannot be mistaken for a successful result because
        # ``status`` is REFUSED and ``claim`` is NOT_A_CLAIM.
        refusal = _failure_report(error=error, mode=args.mode, root=args.root)
        text = json.dumps(refusal, indent=2, sort_keys=True, default=str)
        if args.report is not None:
            try:
                args.report.parent.mkdir(parents=True, exist_ok=True)
                args.report.write_text(text + "\n", encoding="utf-8")
            except OSError as write_error:              # pragma: no cover - io failure
                refusal["report_write"] = {"written": False,
                                           "code": type(write_error).__name__}
                text = json.dumps(refusal, indent=2, sort_keys=True, default=str)
        print(text)
        # 1: the campaign ran (or started to) and did not pass. Never 0 -- a refusal is
        # never a success, and never 2/3, which mean "nothing was spent".
        return 1
    finally:
        if context is not None:
            context.release()

    text = json.dumps(report, indent=2, sort_keys=True, default=str)
    if args.report is not None:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(text + "\n", encoding="utf-8")
    print(text)
    # §11: exit 0 only when no control failed AND every control this mode is answerable
    # for was executed. ``fully_passed`` stays the stricter statement (all fifteen), so a
    # portable run exits 0 while its report still says it is not fully passed.
    return 0 if report.get("no_required_control_failed") else 1


#: F04 — the bounded phases a failure report may name. Closed on purpose: an operator
#: message that names the phase is useful, one that echoes an arbitrary attribute is not.
FAILURE_PHASES = (
    "argument_parsing", "prerequisite_check", "credential_read",
    "context_acquisition", "campaign_run", "report_write",
)

#: F04 — the field a report may never carry, whatever happens
FORBIDDEN_REPORT_FIELDS = ("password", "passwd", "private_key", "issuance_key",
                           "producer_hmac_key", "password_buffer", "worker_password",
                           "reservation_proof", "reservation_binding", "secret",
                           "api_key", "token", "credential")


#: V13-R4/F03 — the stable diagnostic codes a refusal report may carry. Closed on
#: purpose: ``NAME_ERROR`` has a stable meaning, and a reader never has to parse prose.
DIAGNOSTIC_CODES = {
    "NameError": "refusal_name_error",
    "ModuleNotFoundError": "refusal_missing_module",
    "ImportError": "refusal_import_error",
    "AttributeError": "refusal_attribute_error",
    "TypeError": "refusal_type_error",
    "KeyError": "refusal_key_error",
    "IndexError": "refusal_index_error",
    "ValueError": "refusal_value_error",
    "OSError": "refusal_os_error",
    "PermissionError": "refusal_permission_error",
    "FileNotFoundError": "refusal_file_not_found",
    "MemoryError": "refusal_memory_error",
    "RecursionError": "refusal_recursion_error",
}
REFUSAL_UNEXPECTED_EXCEPTION = "refusal_unexpected_exception"
REFUSAL_NO_SOURCE_LOCATION = "refusal_source_location_unavailable"

#: The repository's own source root, so a reported frame is a RELATIVE module path and
#: never an absolute one from the owner's disk.
_REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


def _relative_source_module(filename: str) -> str:
    """``term1_ai_worker/x.py`` for a frame inside the repository, else ``<external>``.

    F03: an absolute path can disclose the owner's directory layout, a drive letter, a
    user name or a campaign root. Only a repository-relative module path is published,
    and anything outside the repository is reduced to a constant.
    """
    if not filename or (filename.startswith("<") and filename.endswith(">")):
        # "<string>", "<stdin>", "<frozen ...>": not a file, so not a location
        return "<unknown>"
    try:
        resolved = Path(filename).resolve()
    except (OSError, ValueError):                       # pragma: no cover - exotic paths
        return "<unknown>"
    try:
        relative = resolved.relative_to(_REPOSITORY_ROOT)
    except ValueError:
        return "<external>"
    return relative.as_posix()


def _innermost_repository_frame(error: BaseException) -> dict:
    """The innermost traceback frame that belongs to THIS repository.

    Traced from the exception's own traceback, innermost first, keeping only frames whose
    file is inside the repository. Nothing else from the frame is read: no locals, no
    globals, no source line -- only the file's repository-relative path and the line
    number, which is enough to find the defect and says nothing about the values.
    """
    traceback = error.__traceback__
    last: dict = {}
    while traceback is not None:
        code = traceback.tb_frame.f_code
        module = _relative_source_module(code.co_filename)
        if module not in ("<unknown>", "<external>"):
            last = {"module": module, "line": int(traceback.tb_lineno),
                    "function": str(code.co_name)[:80]}
        traceback = traceback.tb_next
    return last


def _sanitized_detail(error: BaseException) -> str:
    """A bounded, path-free, secret-free description of what went wrong.

    Only the exception TYPE, its refusal code/detail, a STABLE diagnostic code, the
    identifier a ``NameError`` names, and the innermost repository-relative frame are
    reported. A traceback is never published and never written into the report: it can
    contain absolute paths and, in some paths, the values that caused the failure.
    ``str(error)`` is deliberately NOT published -- a message can quote the value that
    caused the failure, and a refusal report must be safe to send.
    """
    import re as _re

    code = str(getattr(error, "code", "") or "")
    detail = str(getattr(error, "detail", "") or "")
    scrub = lambda text: _re.sub(r"[^A-Za-z0-9_:,.=\[\]/-]", "?", text)[:120]
    name = type(error).__name__
    # the missing MODULE / NAME is published: both are public identifiers, and they are
    # precisely what the operator needs. The VALUE a NameError would have resolved to is
    # unknowable from the error, so nothing about it can leak.
    if isinstance(error, NameError):
        missing_name = str(getattr(error, "name", "") or "")[:80]
        detail = f"undefined_name:{missing_name}" if missing_name else "undefined_name"
    elif isinstance(error, ModuleNotFoundError):
        detail = f"missing_module:{str(getattr(error, 'name', '') or '')[:80]}"
    frame = _innermost_repository_frame(error)
    diagnostic = DIAGNOSTIC_CODES.get(name, REFUSAL_UNEXPECTED_EXCEPTION)
    return json.dumps({
        "exception": name,
        "diagnostic": diagnostic,
        "code": scrub(code),
        "detail": scrub(detail),
        "location": {
            "module": frame.get("module") or "<uncharacterised>",
            "line": frame.get("line"),
            "function": frame.get("function", ""),
        },
        # the frame is named only when it could be; a missing location is reported as a
        # stable code, never as an empty field the operator has to interpret
        "location_code": (REFUSAL_NO_SOURCE_LOCATION if not frame
                          else "refusal_source_location_identified"),
        "traceback_published": False,
    }, sort_keys=True)


def _failure_report(*, error: BaseException, mode: str,
                    root: Path | None) -> dict:
    """F04: what a failed campaign leaves behind, and what it must NOT claim.

    The report distinguishes the four things V13 conflated when it crashed:

    * did a worker execute? (``worker_execution_observed``)
    * did the mandatory evidence validate? (``mandatory_evidence_validated``)
    * what is the authorization's terminal disposition? (read from the durable ledger,
      never assumed)
    * is this a successful result? (``status: REFUSED``, ``claim: NOT_A_CLAIM``)

    It carries no credential, no key, no path from inside the campaign root, no raw
    protected artifact and no reservation secret. ``evidence_decisive`` is false: a
    failure report is never evidence of a run, whatever it happens to contain.
    """
    from term1_ai_worker import empirical_ledger as ledger

    phase = str(FAILURE_CONTEXT.get("phase") or "campaign_run")
    if phase not in FAILURE_PHASES:
        phase = "campaign_run"
    disposition = {"state": "UNKNOWN", "source": "durable_ledger_not_reached"}
    try:
        if root is not None:
            entries = ledger.CompletionLedger(Path(root) / "state").entries()
            # the campaign's own authorization is the LAST decision the ledger holds
            if entries:
                last = list(entries.values())[-1]
                disposition = {
                    "state": str(last.get("decision") or "UNKNOWN"),
                    "phase": str(last.get("phase") or ""),
                    "phase_index": last.get("phase_index"),
                    "executed": last.get("executed"),
                    "executor_ran": last.get("executor_ran"),
                    "evidence_validated": last.get("evidence_validated"),
                    "reason": str(last.get("reason") or "")[:120],
                    "high_water_seq": last.get("high_water_seq"),
                    "source": "durable_ledger",
                }
    except Exception:                                   # noqa: BLE001 - never fatal
        disposition = {"state": "UNREADABLE", "source": "durable_ledger"}

    # the decision the FAILING call itself carried takes precedence over any module
    # state, and then over an unreadable ledger -- but only ever a decision that was
    # actually taken (``decision`` present), never an inferred one
    attached = getattr(error, "completion", None)
    carried = attached if isinstance(attached, dict) and attached else LAST_COMPLETION
    if carried and disposition.get("state") in ("UNKNOWN", "UNREADABLE"):
        disposition = {
            "state": str(carried.get("decision") or "UNKNOWN"),
            "phase": str(carried.get("phase") or ""),
            "phase_index": carried.get("phase_index"),
            "executed": carried.get("executed"),
            "executor_ran": carried.get("executor_ran"),
            "evidence_validated": carried.get("evidence_validated"),
            "reason": str(carried.get("reason") or "")[:120],
            "high_water_seq": carried.get("high_water_seq"),
            "source": "completion_site_in_process",
        }
    diagnostics = json.loads(_sanitized_detail(error))
    report = {
        "campaign": CAMPAIGN_ID,
        "schema_version": CAMPAIGN_SCHEMA,
        "status": "REFUSED",
        "claim": "NOT_A_CLAIM",
        "mode": str(mode),
        "failure_phase": phase,
        "refusal": diagnostics,
        # F03: the identifier a NameError named, at the top level as well as inside the
        # refusal, because that is the one field an operator greps for
        "missing_identifier": (
            diagnostics["detail"].split("undefined_name:", 1)[1]
            if diagnostics["detail"].startswith("undefined_name:") else ""),
        # F03: WHERE the campaign was, in its own vocabulary
        "current_control": dict(CONTROL_CONTEXT.get("current") or {}),
        "last_completed_control": dict(CONTROL_CONTEXT.get("last_completed") or {}),
        "worker_execution_observed": bool(
            disposition.get("executor_ran") is True),
        "mandatory_evidence_validated": bool(
            disposition.get("evidence_validated") is True),
        "terminal_authorization_disposition": disposition,
        # V13-R4/F04: the FOUR claims, kept apart. The owner's V13-R3 run had a
        # successful execution leg and a refused campaign; that combination is legal and
        # must be readable as such, not flattened into "the run failed".
        "claims": {
            "worker_execution": bool(disposition.get("executor_ran") is True),
            "mandatory_execution_leg_evidence": bool(
                disposition.get("evidence_validated") is True),
            "terminal_authorization_disposition": str(
                disposition.get("state") or "UNKNOWN"),
            "overall_campaign_acceptance": False,
        },
        "leg_outcome": ("EXECUTION_LEG_COMPLETED"
                        if disposition.get("evidence_validated") is True
                        else "EXECUTION_LEG_NOT_COMPLETED"),
        "campaign_outcome": "CAMPAIGN_REFUSED",
        # a refusal report is a diagnostic artifact, not evidence, and it says so
        "evidence_decisive": False,
        "evidence_preserved": "NOTHING_WAS_ISSUED",
        "traceback_published": False,
        "atomicity": "NOT_CLAIMED",
        "governance": {
            "REAL_A2": "NOT_RUN",
            "GENUINE_AUTHORITY_PROVISIONING": "NOT_AUTHORIZED",
            "GENUINE_EVIDENCE_ISSUANCE": "NOT_AUTHORIZED",
            "HISTORICAL_ADMISSION": "CLOSED",
            "A3": "NOT_AUTHORIZED", "B": "NOT_AUTHORIZED",
            "C3": "NOT_ADDRESSED", "MERGE": "HOLD",
        },
    }
    # the closed-field guard: a failure report may never carry a secret-shaped field
    forbidden = [name for name in FORBIDDEN_REPORT_FIELDS
                 if name in json.dumps(report, sort_keys=True, default=str)]
    if forbidden:                                       # pragma: no cover - guard
        report = {"campaign": CAMPAIGN_ID, "schema_version": CAMPAIGN_SCHEMA,
                  "status": "REFUSED", "claim": "NOT_A_CLAIM",
                  "failure_phase": phase,
                  "refusal": {"exception": "RedactedRefusal",
                              "code": "failure_report_redacted", "detail": ""},
                  "evidence_decisive": False, "evidence_preserved": "REDACTED"}
    return report


def _native_arguments(args: Any) -> bool:
    """Whether the owner supplied the three arguments a native run needs."""
    return all(getattr(args, name, None) for name in
               ("worker_account", "worker_python", "workspace"))


if __name__ == "__main__":                              # pragma: no cover
    raise SystemExit(main())
