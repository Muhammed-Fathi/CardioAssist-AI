"""V13-R5 — T01–T12: the N1 native workspace and authorization lifecycle.

The owner ran the published V13-R4 candidate on the actual Windows host. For the first
time N0–N14 all executed, and the campaign came back ``15 controls / 14 passed / 1
failed / 0 not_claimed`` with ``FULLY_PASSED=False``. The single failure was N1, and it
was two defects in one control:

* **F01 — the workspace parent did not exist.** ``_n1_tamper_manifest_fresh_session``
  handed ``root / "work"`` to the accepted native leg and never created it. The accepted
  guard :func:`windows_stage_security.verify_ntfs_volume_and_ancestors` requires
  ``p.exists()``, so the control refused with ``invalid_workspace_parent_path`` before the
  protected session was ever entered. The owner's own inspection recorded
  ``N1_ROOT_EXISTS=True``, ``N1_WORK_EXISTS=False``.
* **F02 — the refusal was unreachable, so the authorization never ended.** V13-R4 called
  ``_burn_independent_authorization`` only AFTER the refusal had been validated. A failure
  anywhere earlier skipped it: the owner's N1 state shows ``HIGH_WATER=0
  RESERVED_COUNT=1 CONSUMED_COUNT=0`` and *no* ``completion_ledger.json`` at either
  inspected path. The ledger path was also wrong by construction -- the state lives in
  ``root/state`` while the site was given ``root/n1``, i.e. ``root/n1/n1``.

Each test below is numbered in the R5 brief. They drive the REAL production orchestration
(``_n1_tamper_manifest_fresh_session`` and ``_burn_independent_authorization``), not a
re-implementation of it, and the Windows-only surfaces are the same labelled substitutes
the accepted connected-CLI suite installs.

**What these tests do not establish.** They are Linux contract evidence. None of them
shows that the owner's Windows run passes V13-R5; that requires the owner to execute the
campaign, and it is reported as ``REQUIRES_OWNER_EXECUTION``. The owner's V13-R4 artifacts
are treated throughout as immutable historical evidence: nothing here consumes, rewrites,
reconciles or manufactures a decision for the failed V13-R4 N1 reservation.
"""
from __future__ import annotations

import ast
import ctypes
import inspect
import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from term1_ai_worker import a2_seam_native_runner as native
from term1_ai_worker import empirical_campaign as campaign
from term1_ai_worker import empirical_ledger as ledger
from term1_ai_worker import windows_stage_security as security

# the accepted connected-CLI fixtures: a Windows-shaped host with labelled substitutes
from tests.experiments.test_term1_a2_v13r1_connected_cli import (  # noqa: F401
    CUSTODIAN_ACCOUNT,
    WORKER_ACCOUNT,
    native_host,
    owner_typed_password,
    simulated_kernel,
)

N1_SOURCE = campaign._n1_tamper_manifest_fresh_session


def _n1(**kwargs):
    """Call the production N1 orchestration with the campaign's own defaults."""
    parameters = {"base": kwargs.pop("base"), "mode": kwargs.pop("mode", "native"),
                  "context": kwargs.pop("context")}
    parameters.update(kwargs)
    return N1_SOURCE(**parameters)


# --------------------------------------------------------------------------- #
# T01 — a fresh workspace parent exists BEFORE the native call
# --------------------------------------------------------------------------- #

def test_t01_the_workspace_parent_exists_before_the_native_entry(native_host,
                                                                simulated_kernel,
                                                                tmp_path, monkeypatch):
    """F01, directly: the directory is created, and it is created BEFORE the entry.

    The order is asserted from the CALL, not from the source text: the native leg is
    wrapped, and at the moment it is entered the workspace parent it was handed must
    already exist on disk. That is exactly the precondition whose absence produced the
    owner's ``invalid_workspace_parent_path``.
    """
    seen: dict = {}
    real = native.execute_empirical_native_leg

    def watching(*args, **kwargs):
        parent = Path(kwargs["workspace_parent"])
        seen["exists_at_entry"] = parent.exists()
        seen["is_dir_at_entry"] = parent.is_dir()
        seen["parent"] = parent
        return real(*args, **kwargs)

    monkeypatch.setattr(native, "execute_empirical_native_leg", watching)
    base = tmp_path / "root"
    result = _n1(base=base, context=native_host.context())

    assert seen["exists_at_entry"] is True, "the workspace parent did not exist at entry"
    assert seen["is_dir_at_entry"] is True
    # inside the authorized campaign root, not somewhere else on the volume
    assert seen["parent"].resolve().is_relative_to((base / "n1").resolve())
    assert result["workspace_parent_created_before_entry"] is True


def test_t01_the_previous_implementation_fails_this_exact_assertion(tmp_path):
    """T02: the defect is REPRODUCED, so the new test is known to be able to fail.

    The V13-R4 shape is reconstructed here -- ``root / "work"`` handed over without being
    created -- and the accepted guard is asked about it. It must refuse with the owner's
    exact code. Without this, ``test_t01`` could be a test that passes because it checks
    nothing.
    """
    root = tmp_path / "n1"
    root.mkdir(parents=True)
    uncreated = root / "work"
    assert not uncreated.exists(), "precondition: the V13-R4 path was never created"

    with _fake_ntfs_guard() as guard:
        with pytest.raises(security.ProtectedStagingError) as excinfo:
            security.verify_ntfs_volume_and_ancestors(uncreated)
    assert excinfo.value.code == "invalid_workspace_parent_path"
    # and the refusal is the FIRST clause: the volume was never even interrogated, which
    # is why the owner's report showed a bare path refusal with no volume diagnostics
    assert guard.asked_about is None
    assert guard.calls == []


def test_t02_the_guard_still_passes_once_the_open_workspace_parent_exists(tmp_path):
    """The correction does not relax the guard: it satisfies it.

    The same production function, with the same fake Win32 surface, ACCEPTS the path N1
    now creates. So F01 was a missing directory, not a weak check -- and the check is
    still doing its work (the previous test).
    """
    root = tmp_path / "n1"
    root.mkdir(parents=True)
    created = campaign._n1_workspace_parent(root=root)
    with _fake_ntfs_guard():
        assert security.verify_ntfs_volume_and_ancestors(created) == 1234


class _fake_ntfs_guard:
    """A Windows-shaped Win32 surface for the REAL verify_ntfs_volume_and_ancestors.

    Only the kernel surface is substituted. The function under test -- its absolute/UNC/
    ``..``/trailing-dot/existence clauses, its NTFS + persistent-ACL volume clause, its
    long-path clause and its ancestor walk -- is the production implementation.
    """

    def __init__(self):
        self.asked_about = None

    def __enter__(self):
        self.calls = []
        self._saved = (security._STAGE_WIN32_CACHE, security.require_windows_nt,
                       security.query_handle_file_identity)
        outer = self

        class FakeWintypes:
            DWORD = ctypes.c_ulong

        class K32:
            def GetDriveTypeW(self, anchor):
                outer.calls.append("GetDriveTypeW")
                return security.DRIVE_FIXED

            def GetVolumeInformationW(self, anchor, vn, vnl, serial, mc, flags, fs, fsl):
                outer.calls.append("GetVolumeInformationW")
                serial._obj.value = 1234
                flags._obj.value = security.FILE_PERSISTENT_ACLS
                fs.value = "NTFS"
                return 1

            def GetLongPathNameW(self, p, buf, n):
                outer.calls.append("GetLongPathNameW")
                outer.asked_about = Path(p)
                buf.value = p
                return len(p)

            def CreateFileW(self, path, *args, **kwargs):
                return 4242

            def CloseHandle(self, handle):
                return 1

        security._STAGE_WIN32_CACHE = {"wintypes": FakeWintypes, "kernel32": K32(),
                                       "advapi32": object(),
                                       "INVALID_HANDLE_VALUE": 0}
        security.require_windows_nt = lambda: None
        security.query_handle_file_identity = lambda handle: SimpleNamespace(
            is_reparse_point=False, is_directory=True, volume_serial=1234)
        return self

    def __exit__(self, *exc):
        (security._STAGE_WIN32_CACHE, security.require_windows_nt,
         security.query_handle_file_identity) = self._saved
        return False


# --------------------------------------------------------------------------- #
# T03 — the exact production refusal, from the production mechanism
# --------------------------------------------------------------------------- #

def test_t03_the_refusal_is_the_exact_production_code(native_host, simulated_kernel,
                                                      tmp_path):
    """F03: ``anchor_manifest_digest_mismatch``, and nothing else will do."""
    result = _n1(base=tmp_path / "root", context=native_host.context())
    assert result["worker_refusal"] == "anchor_manifest_digest_mismatch"
    assert result["worker_refusal"] == campaign.N1_EXPECTED_REFUSAL
    transport = result["refusal_transport"]
    assert transport["status"] == "expected_refusal_observed"
    assert transport["accepted"] is True
    assert transport["code"] == campaign.N1_EXPECTED_REFUSAL
    assert transport["nonzero_exit_alone_is_not_acceptance"] is True
    # the campaign never raises this code itself: it is the production gate's
    assert result["tamper"] == "anchor commitment replaced, spec digest untouched"


def test_t03_the_mismatch_is_raised_by_production_source_not_by_the_campaign():
    """The code's ORIGIN, stated in source: a digest comparison in the runner.

    The control's own module must not contain a ``raise`` of this code (that would be a
    manufactured refusal, which V13/V13-R4 forbade), while the production gate must.
    """
    campaign_source = inspect.getsource(campaign)
    for pattern in (f'raise CampaignRefusal("{campaign.N1_EXPECTED_REFUSAL}"',
                    f'raise native.NativeRunnerRefusal("{campaign.N1_EXPECTED_REFUSAL}"',
                    f"raise NativeRunnerRefusal(\"{campaign.N1_EXPECTED_REFUSAL}\""):
        assert pattern not in campaign_source
    runner_source = inspect.getsource(native)
    code = campaign.N1_EXPECTED_REFUSAL
    assert f'NativeRunnerRefusal("{code}")' in runner_source
    # ... and it is produced by an actual digest comparison, not a bare raise
    occurrences = [match.start() for match in
                   re.finditer(re.escape(code), runner_source)]
    assert occurrences, "the production code no longer raises the expected refusal"
    window = runner_source[:occurrences[0]]
    assert "compare_digest(" in window.split("def ")[-1] or "compare_digest(" in \
        runner_source[max(0, occurrences[0] - 1200):occurrences[0]]


def test_t03_an_unrelated_failure_is_not_accepted_as_the_refusal(native_host,
                                                                simulated_kernel,
                                                                tmp_path, monkeypatch):
    """A generic session failure must NOT be promoted into the expected refusal.

    The tampered bytes are still handed over, but the session raises an unrelated
    infrastructure error. The control refuses, and the burn still happened -- the
    authorization does not survive a failure it could not classify.
    """
    class Boom(Exception):
        pass

    def exploding(**kwargs):
        raise Boom("staging unavailable")

    monkeypatch.setattr(native, "execute_empirical_native_leg", exploding)
    base = tmp_path / "root"
    with pytest.raises(Boom):
        _n1(base=base, context=native_host.context())

    # the ORIGINAL error propagated, and it carries the terminal decision
    burned = _only_ledger_entry(base / "n1" / "state")
    assert burned["decision"] == "BURNED"
    assert _consumed_state(base / "n1" / "state")["consumed"]


def test_t03_a_nonzero_exit_without_a_code_is_not_acceptance():
    """The transport helper itself: only the EXPECTED code is accepted.

    It is called directly with the four shapes, so the acceptance rule is tested where it
    lives rather than inferred from a run.
    """
    expected = campaign.N1_EXPECTED_REFUSAL
    accepted = campaign._n1_refusal_transport(
        outcome={"returncode": 1, "report": {"code": expected}}, expected=expected)
    assert accepted["accepted"] is True
    zero = campaign._n1_refusal_transport(
        outcome={"returncode": 0, "report": {}}, expected=expected)
    assert zero["accepted"] is False and zero["status"] == "exit_zero"
    other = campaign._n1_refusal_transport(
        outcome={"returncode": 3, "report": {"code": "worker_process_nonzero_exit"}},
        expected=expected)
    assert other["accepted"] is False and other["status"] == "unexpected_code"
    assert other["code"] == "worker_process_nonzero_exit"
    silent = campaign._n1_refusal_transport(
        outcome={"returncode": 9, "report": {}}, expected=expected)
    assert silent["accepted"] is False and silent["status"] == "no_observable_code"


# --------------------------------------------------------------------------- #
# T04 — the terminal decision, read back from the durable ledger
# --------------------------------------------------------------------------- #

def test_t04_the_authorization_is_burned_consumed_and_no_longer_reserved(
        native_host, simulated_kernel, tmp_path):
    """F02: BURNED / consumed True / still_reserved False, from disk."""
    base = tmp_path / "root"
    result = _n1(base=base, context=native_host.context())
    terminal = result["independent_terminal_state"]

    assert terminal["decision"] == "BURNED"
    assert terminal["consumed"] is True
    assert terminal["still_reserved"] is False
    assert terminal["consistent"] is True
    assert terminal["problems"] == []
    assert terminal["atomicity"] == "NOT_CLAIMED"
    # the phase is the one the site ACTUALLY reached. The launcher's staged-digest gate
    # refuses BEFORE any worker process is created, so the attempt stops at the
    # specification and ``leg_executed`` is never declared -- which is why the ledger
    # records ``executor_ran: false`` for this burn. (On the portable path the worker
    # does run, and the phase goes further; see T09.)
    assert terminal["phase"] in ledger.PHASES
    assert terminal["phase"] == "spec_built"
    assert terminal["executed"] is False
    assert terminal["executor_ran"] is False
    assert terminal["ledger_entries"] >= 1

    # ... and the same facts are on disk, in both stores
    entry = _only_ledger_entry(base / "n1" / "state")
    assert entry["decision"] == "BURNED"
    assert entry["executed"] is False
    state = _consumed_state(base / "n1" / "state")
    assert entry["authorization_id"] in state["consumed"]
    assert entry["authorization_id"] not in state["reserved"]


def test_t04_the_burn_is_recorded_exactly_once(native_host, simulated_kernel, tmp_path):
    """No duplicate terminal writes: one authorization, one entry, one decision."""
    base = tmp_path / "root"
    first = _n1(base=base, context=native_host.context())
    authorization_id = first["fresh_authorization"]

    journal = ledger.CompletionLedger(base / "n1" / "state")
    entries = journal.entries()
    assert list(entries) == [authorization_id]
    # a second finish on the same authorization is refused, never applied
    site = ledger.CompletionSite(state=campaign._campaign_state(base / "n1"),
                                 authorization_id=authorization_id, high_water_seq=1,
                                 state_dir=base / "n1" / "state")
    with pytest.raises(ledger.LedgerRefusal) as excinfo:
        site.finish(executed=False, reason="retry")
    assert excinfo.value.detail == "already_burned"
    assert journal.entries() == entries


# --------------------------------------------------------------------------- #
# T05 — an unexpected failure AFTER the reservation still reaches one decision
# --------------------------------------------------------------------------- #

def test_t05_an_unexpected_workspace_failure_burns_and_preserves_the_original_code(
        native_host, simulated_kernel, tmp_path, monkeypatch):
    """F02's core case: the failure that used to leave a live reservation behind.

    The workspace creation itself fails. The control refuses with ITS OWN code (not the
    expected refusal), the authorization is burned, and exactly one decision exists.
    """
    def unavailable(**kwargs):
        raise campaign.CampaignRefusal("campaign_n1_workspace_parent_unavailable",
                                       "PermissionError")

    monkeypatch.setattr(campaign, "_n1_workspace_parent", unavailable)
    base = tmp_path / "root"
    with pytest.raises(campaign.CampaignRefusal) as excinfo:
        _n1(base=base, context=native_host.context())
    # the ORIGINAL refusal code survived; it was not overwritten by the expected one
    assert excinfo.value.code == "campaign_n1_workspace_parent_unavailable"
    assert excinfo.value.code != campaign.N1_EXPECTED_REFUSAL
    # the burn happened and is attached to the error the caller received
    attached = getattr(excinfo.value, "n1_completion", {})
    assert attached["decision"] == "BURNED"
    entry = _only_ledger_entry(base / "n1" / "state")
    assert entry["decision"] == "BURNED"
    # the phase names where it actually failed: before the specification existed
    assert entry["phase"] == "reservation_binding"
    state = _consumed_state(base / "n1" / "state")
    assert entry["authorization_id"] in state["consumed"]
    assert entry["authorization_id"] not in state["reserved"]


def test_t05_an_unexpected_staging_failure_burns_exactly_once(native_host,
                                                             simulated_kernel,
                                                             tmp_path, monkeypatch):
    """The failure the owner actually hit (a missing directory) is now non-fatal to the
    ledger: even when it still happens, the authorization ends exactly once.

    ``mkdir`` itself is made to fail, so the PRODUCTION translation of that ``OSError``
    into ``campaign_n1_workspace_parent_unavailable`` is what runs -- not a stand-in.
    """
    base = tmp_path / "root"
    # the real helper is exercised: ``root/n1/work`` is a FILE, so its
    # ``mkdir(parents=True, exist_ok=True)`` raises FileExistsError, which the PRODUCTION
    # translation below turns into the bounded campaign refusal
    (base / "n1").mkdir(parents=True)
    ((base / "n1") / campaign.N1_WORKSPACE_DIR_NAME).write_text("not a directory")

    with pytest.raises(campaign.CampaignRefusal) as excinfo:
        _n1(base=base, context=native_host.context())
    assert excinfo.value.code == "campaign_n1_workspace_parent_unavailable"
    assert excinfo.value.detail == "FileExistsError"
    assert len(ledger.CompletionLedger(base / "n1" / "state").entries()) == 1
    entry = _only_ledger_entry(base / "n1" / "state")
    assert entry["decision"] == "BURNED"
    # the failure was BEFORE the specification existed: the burn says exactly how far it
    # got -- the reservation was bound, and ``spec_built`` was never declared
    assert entry["phase"] == "reservation_binding"


def test_t05_the_ledger_cannot_mask_the_original_failure(native_host, simulated_kernel,
                                                        tmp_path, monkeypatch):
    """A burn that itself fails must not REPLACE the infrastructure error.

    This is the "misleading expected-refusal" trap in its other form: a bookkeeping
    failure raised from the ``finally`` would hide the real cause. The original exception
    wins, and the burn problem is attached to it.
    """
    class OriginalError(Exception):
        pass

    def exploding(**kwargs):
        raise OriginalError("the real cause")

    monkeypatch.setattr(native, "execute_empirical_native_leg", exploding)

    def ledger_down(*, site, ticket):
        raise ledger.LedgerRefusal("empirical_completion_not_ledgered", "disk_gone")

    monkeypatch.setattr(campaign, "_burn_independent_authorization", ledger_down)
    with pytest.raises(OriginalError) as excinfo:
        _n1(base=tmp_path / "root", context=native_host.context())
    attached = getattr(excinfo.value, "n1_completion", {})
    assert attached["decision"] == "UNREADABLE"
    assert attached["reason"] == "empirical_completion_not_ledgered"


# --------------------------------------------------------------------------- #
# T06 — a failed report validation is never converted into success
# --------------------------------------------------------------------------- #

def test_t06_a_report_validation_failure_burns_and_does_not_pass(
        native_host, simulated_kernel, tmp_path, monkeypatch):
    """The session succeeds but its report does not validate: no pass, still burned."""
    def successful_but_unusable(**kwargs):
        raise security.ProtectedStagingError(
            "worker_process_nonzero_exit", "report absent",
            diagnostics={"worker_exit_code": 7, "failure_code": None})

    monkeypatch.setattr(native, "execute_empirical_native_leg",
                        successful_but_unusable)
    base = tmp_path / "root"
    with pytest.raises(campaign.CampaignRefusal) as excinfo:
        _n1(base=base, context=native_host.context())
    # the refusal came from the accepted session, but the code was NOT the expected one
    assert excinfo.value.code == "campaign_n1_refusal_not_observed"
    assert excinfo.value.detail == "no_observable_code"
    assert excinfo.value.code != campaign.N1_EXPECTED_REFUSAL
    entry = _only_ledger_entry(base / "n1" / "state")
    assert entry["decision"] == "BURNED"
    assert entry["executor_ran"] is False


def test_t06_a_session_refusal_carries_its_own_code_through(native_host,
                                                           simulated_kernel,
                                                           tmp_path, monkeypatch):
    """The accepted session's ``failure_code`` IS a production transport for the code.

    When the launcher gate refuses inside the session, the accepted error carries the
    worker program's exact code in its diagnostics. A control that reads it is reading
    the production report, not a reconstructed value -- so this shape is ACCEPTED, and
    the control passes.
    """
    def gate_refusal(**kwargs):
        raise security.ProtectedStagingError(
            "worker_process_nonzero_exit", "worker refused",
            diagnostics={"worker_exit_code": 1,
                         "failure_code": campaign.N1_EXPECTED_REFUSAL})

    monkeypatch.setattr(native, "execute_empirical_native_leg", gate_refusal)
    result = _n1(base=tmp_path / "root", context=native_host.context())
    assert result["refusal_raised_by"] == "the accepted protected session"
    assert result["refusal_transport"]["code_source"] == "launcher_diagnostics"
    assert result["worker_exit_code"] == 1
    assert result["worker_refusal"] == campaign.N1_EXPECTED_REFUSAL


# --------------------------------------------------------------------------- #
# T07 — the ledger's placement, and the nested drift that hid it
# --------------------------------------------------------------------------- #

def test_t07_the_ledger_is_beside_the_state_it_describes(native_host, simulated_kernel,
                                                         tmp_path):
    """F02: ``n1/state/completion_ledger.json``, not ``n1/n1/completion_ledger.json``."""
    base = tmp_path / "root"
    result = _n1(base=base, context=native_host.context())

    state_dir = base / "n1" / "state"
    assert (state_dir / ledger.LEDGER_FILENAME).is_file()
    assert (state_dir / "consumption_state.json").is_file()
    # the reported location is the documented one, and it names no absolute path: the
    # section of the report that describes the ledger is path-free by construction
    terminal = result["independent_terminal_state"]
    assert terminal["ledger_path"] == campaign.N1_LEDGER_PATH_NOTE
    assert str(base) not in json.dumps(terminal, sort_keys=True)
    # the V13-R4 drift: a nested duplicate must not exist
    assert not (base / "n1" / "n1" / ledger.LEDGER_FILENAME).exists()
    assert not (base / "n1" / "n1").exists()


def test_t07_the_nested_ledger_path_is_rejected_and_the_old_defect_reproduced(
        native_host, simulated_kernel, tmp_path):
    """The drift is REPRODUCED: the old path really did put the ledger one level deep.

    Construction, not a comment: a site given ``root/n1`` writes
    ``root/n1/completion_ledger.json`` while the state it disposes of lives in
    ``root/state``. That is the V13-R4 shape, and it is why the owner's inspection of
    ``n1/state/completion_ledger.json`` found nothing.
    """
    root = tmp_path / "legacy-n1"
    state = campaign._campaign_state(root)
    state.reserve(authorization_id="legacy-authorization", high_water_seq=1,
                  now_utc="2026-01-01T00:00:00Z")
    legacy_site = ledger.CompletionSite(state=state, authorization_id="legacy-authorization",
                                        high_water_seq=1, state_dir=root / "n1")
    legacy_site.finish(executed=False, reason="legacy")
    # the drift, exactly as the old call site produced it
    assert (root / "n1" / ledger.LEDGER_FILENAME).is_file()
    assert not (root / "state" / ledger.LEDGER_FILENAME).exists()
    assert legacy_site.ledger.state_dir == root / "n1"
    # ... whereas the state it describes is in root/state, a different directory
    assert (root / "state" / "consumption_state.json").is_file()
    # the corrected constant points somewhere else entirely
    assert campaign.N1_STATE_DIR_NAME == "state"


# --------------------------------------------------------------------------- #
# T08 — the positive leg is untouched
# --------------------------------------------------------------------------- #

def test_t08_the_positive_legs_state_and_ledger_are_unchanged(native_host,
                                                             simulated_kernel,
                                                             tmp_path):
    """N1 shares the campaign state but must not move the positive leg's position."""
    base = tmp_path / "root"
    report = campaign.run_campaign(root=base, mode="native",
                                   context=native_host.context())
    positive_id = report["terminal_state"]["authorization_id"]
    positive_ledger = ledger.CompletionLedger(base / "state").entries()
    positive_state = _consumed_state(base / "state")

    n1 = next(control for control in report["controls"] if control["control"] == "N1")
    assert n1["passed"] is True, n1
    unchanged = n1["detail"]["positive_leg_unchanged"]
    assert unchanged["positive_leg_present"] is True
    assert unchanged["verified"] is True
    assert unchanged["high_water_before"] == unchanged["high_water_after"]
    assert unchanged["positive_still_reserved_after"] is False

    # the campaign's own decision is exactly where it was
    assert ledger.CompletionLedger(base / "state").entries() == positive_ledger
    assert _consumed_state(base / "state") == positive_state
    assert positive_id in positive_state["consumed"]
    assert positive_id not in positive_state["reserved"]
    # N1's authorization lives in a DIFFERENT store: a separate consumption state, a
    # separate high-water mark, and a separate ledger. (The fabricated route mints one
    # fixed authorization id per call, so equality of the id proves nothing either way --
    # the segregation that matters is the durable one, asserted here.)
    n1_state = base / "n1" / "state"
    assert n1_state != (base / "state")
    # N1's terminal decision is in N1's ledger, and it is a BURN
    n1_entry = ledger.CompletionLedger(n1_state).decision_for(
        n1["detail"]["fresh_authorization"])
    assert n1_entry["decision"] == "BURNED"
    # the campaign's ledger still holds exactly ONE entry -- its own COMMITTED decision --
    # and N1's burn neither added to it nor rewrote it
    assert positive_ledger == ledger.CompletionLedger(base / "state").entries()
    assert [entry["decision"] for entry in positive_ledger.values()] == ["COMMITTED"]
    # a BURN does not advance the high-water mark: N1's own store still sits at 0, which
    # is why N1 cannot have moved the positive leg's position either
    assert _consumed_state(n1_state)["high_water"] == 0
    assert unchanged["high_water_before"] == unchanged["high_water_after"]


def test_t08_a_standalone_n1_claims_nothing_about_a_positive_leg(native_host,
                                                                simulated_kernel,
                                                                tmp_path):
    """Driven alone there is no positive leg, and the report says so instead of "verified"."""
    result = _n1(base=tmp_path / "root", context=native_host.context())
    unchanged = result["positive_leg_unchanged"]
    assert unchanged["positive_leg_present"] is False
    assert unchanged["verified"] is False
    assert unchanged["why"] == "no_consumed_positive_authorization_in_this_state"


# --------------------------------------------------------------------------- #
# T09 — the portable N1 still passes
# --------------------------------------------------------------------------- #

def test_t09_the_portable_n1_control_still_passes(tmp_path):
    """The portable path is unchanged in behaviour: the real staged worker refuses."""
    result = _n1(base=tmp_path / "portable", mode="portable", context=None)
    assert result["worker_refusal"] == campaign.N1_EXPECTED_REFUSAL
    assert result["worker_exit_code"] != 0
    assert result["refusal_raised_by"] == "the staged worker program"
    assert result["independent_terminal_state"]["decision"] == "BURNED"
    assert result["workspace_parent_created_before_entry"] is True


def test_t09_the_portable_n1_also_leaves_one_durable_decision(tmp_path):
    base = tmp_path / "portable"
    result = _n1(base=base, mode="portable", context=None)
    entry = _only_ledger_entry(base / "n1" / "state")
    assert entry["decision"] == "BURNED"
    assert entry["authorization_id"] == result["fresh_authorization"]


# --------------------------------------------------------------------------- #
# T10 — the connected campaign keeps every distinct outcome
# --------------------------------------------------------------------------- #

def test_t10_the_connected_native_campaign_keeps_its_distinct_outcomes(
        native_host, simulated_kernel, tmp_path):
    """All fifteen controls execute; N1 passes; nothing is flattened together."""
    report = campaign.run_campaign(root=tmp_path / "root", mode="native",
                                   context=native_host.context())
    assert report["counts"] == {"controls": 15, "passed": 15, "failed": 0,
                                "not_claimed": 0}
    by_key = {control["control"]: control for control in report["controls"]}
    # N0 is a positive observation, N1 an executed pass, N3 the direct kernel control
    assert by_key["N0"]["classification"] == campaign.EXECUTED_PASS
    assert by_key["N1"]["classification"] == campaign.EXECUTED_PASS
    assert by_key["N1"]["observed"] == "observed"
    assert by_key["N3"]["classification"] == campaign.EXECUTED_PASS
    # the refusal controls stay refusals, with their own codes
    assert by_key["N2"]["classification"] == campaign.EXECUTED_REFUSAL
    assert by_key["N2"]["detail"]["observed_code"] == "issuance_sibling_set_wrong"
    assert by_key["N14"]["observed"] == "structural_claim_as_measurement"
    assert report["fully_passed"] is True
    assert report["no_required_control_failed"] is True


def test_t10_a_native_campaign_with_a_failing_n1_is_diagnosable(native_host,
                                                               simulated_kernel,
                                                               tmp_path, monkeypatch):
    """The owner's V13-R4 shape -- N1 fails -- now carries its burn into the report."""
    def refusing(**kwargs):
        raise campaign.CampaignRefusal("campaign_n1_workspace_parent_unavailable",
                                       "PermissionError")

    monkeypatch.setattr(campaign, "_n1_workspace_parent", refusing)
    base = tmp_path / "root"
    report = campaign.run_campaign(root=base, mode="native",
                                  context=native_host.context())
    n1 = next(control for control in report["controls"] if control["control"] == "N1")
    assert n1["passed"] is False
    assert n1["observed"] == "campaign_n1_workspace_parent_unavailable"
    # F02: the failure is not silent about the authorization it burned
    terminal = n1["detail"]["independent_terminal_state"]
    assert terminal["decision"] == "BURNED"
    assert terminal["consumed"] is True
    # and the other fourteen outcomes are untouched by it
    assert report["counts"]["not_claimed"] == 0
    others = [control for control in report["controls"] if control["control"] != "N1"]
    assert all(control["passed"] for control in others)


# --------------------------------------------------------------------------- #
# T11 — the V13-R4 N3 production work stays green
# --------------------------------------------------------------------------- #

def test_t11_the_v13r4_n3_production_suite_is_still_collected():
    """The N3 production primitives this round must not regress still exist and are
    collected from their own module."""
    module = "tests.experiments.test_term1_a2_v13r4_n3_production"
    imported = __import__(module, fromlist=["x"])
    names = [name for name in dir(imported) if name.startswith("test_")]
    assert len(names) >= 20
    assert "spawn_suspended_in_job" in inspect.getsource(security)


def test_t11_the_n3_control_is_unchanged_in_this_round():
    """N3 was an ACTUAL PASS at V13-R4; this round does not touch its production path."""
    source = inspect.getsource(campaign._n3_kill_on_close)
    # the gate is on the EXECUTION (the declaration and the observation provenance), and
    # the control is EXECUTED as its own experiment rather than read out of a report
    assert "run_direct_kill_on_close" in source
    assert "execution_mode" in source or "measured_custody" in source
    assert "not_claimed" in source or "_not_claimed" in source


# --------------------------------------------------------------------------- #
# T12 — the diagnostics are bounded, and carry no secret or path
# --------------------------------------------------------------------------- #

def test_t12_the_n1_report_carries_no_secret_and_no_absolute_path(
        native_host, simulated_kernel, tmp_path):
    """§10: what crosses the boundary is bounded, path-free and secret-free."""
    base = tmp_path / "root"
    result = _n1(base=base, context=native_host.context())
    document = json.dumps(result, sort_keys=True)

    # no credential-shaped field, anywhere
    for forbidden in campaign.FORBIDDEN_REPORT_FIELDS:
        assert forbidden not in document
    # no absolute path from this host, and no campaign root
    assert str(base) not in document
    assert str(tmp_path) not in document
    assert re.search(r'(?<![\w.])/(?:home|tmp|Users)/', document) is None
    # the SECRET never appears. ``password_buffer_present`` is a boolean the accepted
    # context report publishes on purpose, so the assertion is about the value, not the
    # substring -- and about a forbidden FIELD, matched as a key.
    assert native_host.password not in document
    assert not set(result).intersection(campaign.FORBIDDEN_REPORT_FIELDS)
    # the ledger is described by CONSTANT, not by where it happened to be
    assert result["independent_terminal_state"]["ledger_path"] == \
        campaign.N1_LEDGER_PATH_NOTE


def test_t12_a_failure_report_about_n1_is_still_not_a_claim(native_host,
                                                           simulated_kernel,
                                                           tmp_path, monkeypatch):
    """A failure report never looks like success, and never publishes a traceback."""
    def refusing(**kwargs):
        raise campaign.CampaignRefusal("campaign_n1_workspace_parent_unavailable",
                                       "PermissionError")

    monkeypatch.setattr(campaign, "_n1_workspace_parent", refusing)
    base = tmp_path / "root"
    report = campaign.run_campaign(root=base, mode="native",
                                  context=native_host.context())
    assert report["fully_passed"] is False
    n1 = next(control for control in report["controls"] if control["control"] == "N1")
    assert n1["passed"] is False
    assert n1["detail"]["independent_terminal_state"]["decision"] == "BURNED"
    # the campaign report still refuses to publish a traceback or a secret
    document = json.dumps(report, sort_keys=True)
    assert str(base) not in document
    assert native_host.password not in document
    assert report["claim"] in ("TECHNICAL_ONLY_FABRICATED", "NOT_A_CLAIM")


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #

def _only_ledger_entry(state_dir: Path) -> dict:
    """The single terminal decision in a ledger directory."""
    journal = ledger.CompletionLedger(Path(state_dir))
    entries = journal.entries()
    assert len(entries) == 1, entries
    return next(iter(entries.values()))


def _consumed_state(state_dir: Path) -> dict:
    """The consumption state document, read as a consumer would read it."""
    path = Path(state_dir) / "consumption_state.json"
    assert path.is_file(), path
    return json.loads(path.read_text(encoding="utf-8"))
