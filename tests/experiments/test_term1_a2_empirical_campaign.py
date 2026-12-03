"""V12 F06 — the campaign's SEMANTICS, not just its exit code.

F06 asked for one executable owner-local command with the V9 N1–N14 identities restored,
where expected negative-control refusals are successes, one refusal never stops the
campaign, and operational-only controls are named without being claimed.

These tests encode the three ways a campaign like this usually lies:
1. it stops at the first refusal (here: every control still runs);
2. it reports a control it never ran as passed (here: ``not_claimed`` is its own class);
3. it forgets which control was which (here: the V9 meanings are pinned).
"""
from __future__ import annotations

from pathlib import Path

import pytest

from term1_ai_worker import empirical_campaign as campaign

EXPECTED_MEANINGS = {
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


@pytest.fixture(scope="module")
def report(tmp_path_factory):
    return campaign.run_campaign(root=tmp_path_factory.mktemp("campaign"))


def test_f06_the_v9_identities_and_meanings_are_restored():
    # V13 added N0 (the campaign's own execution pre-condition) and nothing else moved:
    # every V9 identity still means exactly what it meant
    assert {k: v for k, v in campaign.MEANINGS.items() if k != "N0"} == \
        EXPECTED_MEANINGS
    assert set(campaign.MEANINGS) == {"N0"} | {f"N{i}" for i in range(1, 15)}


def test_f06_every_control_runs_even_after_a_refusal(report):
    """N0 plus the 14 V9 controls: none is skipped, none stops the campaign."""
    assert report["counts"]["controls"] == 15
    assert [control["control"] for control in report["controls"]] == [
        "N0"] + [f"N{i}" for i in range(1, 15)]
    assert report["failures"] == []


def test_f06_an_expected_refusal_is_a_success(report):
    """Each executable refusal control ENDED in its DECLARED refusal code.

    V13/F07: the code is part of the contract, so "something was raised" no longer
    counts. N1 is a positive observation (the worker refusing), which is why it is
    excluded from this list rather than counted as a raised refusal.
    """
    executed = [control for control in report["controls"]
                if control["classification"] == campaign.EXECUTED_REFUSAL]
    # 11 raised-refusal controls (N1 is a positive observation, N3 not claimed)
    assert len(executed) == 11
    assert all(control["passed"] for control in executed)
    for control in executed:
        assert control["observed"] in campaign.EXPECTED_CODES[control["control"]]
        assert control["observed"] not in ("not_refused", "")


def test_f06_an_unexecuted_control_is_never_reported_as_passed(report):
    """N3 needs a Windows kernel facility: recorded, NOT claimed."""
    native = [control for control in report["controls"]
              if control["classification"] == campaign.REQUIRES_NATIVE_WINDOWS]
    assert [control["control"] for control in native] == ["N3"]
    assert native[0]["passed"] is False
    assert native[0]["observed"] == "not_claimed"
    assert report["not_claimed_controls"][0]["control"] == "N3"


def test_f06_operational_prerequisites_are_named_not_claimed(report):
    keys = [item["key"] for item in report["operational_prerequisites"]]
    assert keys == ["O1", "O2", "O3", "O4", "O5", "O6"]
    for item in report["operational_prerequisites"]:
        # each is a real, specific absence -- never a bare "not done"
        assert len(item["state"]) > 20
        assert "NOT_AUTHORIZED" in item["state"] or "NOT_RUN" in item["state"] \
            or "not read" in item["state"] or "requires" in item["state"] \
            or "may not be created" in item["state"]


def test_f06_the_campaign_carries_the_connected_execution_evidence(report):
    """The campaign is not a list of assertions: it ran the real staged subprocess."""
    connected = report["execution"]
    assert connected["leg"] == "portable_staged_subprocess"
    assert connected["subprocess_returncode"] == 0
    assert connected["staged_program"] == "candidate_source/a2_test_only_entry.py"
    assert connected["python_flags"] == ["-I", "-P", "-B"]
    assert connected["cwd_outside_repository"] is True
    assert connected["report_bytes_len"] > 1000
    assert connected["cleanup_verified"] is True
    # V13/F04: the PID is the one the PARENT observed, and it is recorded
    assert isinstance(connected["child_pid"], int)
    assert connected["child_pid_observed_by"] == "parent_popen_handle"
    # and it is honestly NOT native
    assert connected["custody_native"] is False
    assert connected["simulated_observations"]


def test_f06_the_campaign_claims_nothing_it_did_not_do(report):
    assert report["claim"] == "TECHNICAL_ONLY_FABRICATED"
    assert report["governance"]["REAL_A2"] == "NOT_RUN"
    assert report["governance"]["GENUINE_EVIDENCE_ISSUANCE"] == "NOT_AUTHORIZED"
    assert report["governance"]["MERGE"] == "HOLD"
    assert report["host"]["custody"] != "NATIVE_HANDLE_PINNED"
    for claim in ("native Windows execution", "genuine evidence issuance",
                  "any observation of the owner's original artifact"):
        assert claim in report["not_claimed"]


def test_f06_a_control_that_fails_to_refuse_is_a_real_failure(tmp_path):
    """The one failure mode: something that SHOULD refuse did not.

    Proven directly on the helper, because a campaign whose controls all pass cannot
    demonstrate its own failure path.
    """
    outcome = campaign._expect_refusal(
        "N2", lambda: None, codes=("issuance_sibling_set_wrong",))
    assert outcome.passed is False
    assert outcome.observed == "not_refused"


def test_f06_the_command_is_executable_as_a_module(tmp_path):
    """One owner-local command, and it exits 0 when nothing failed."""
    import subprocess
    import sys
    report_path = tmp_path / "campaign.json"
    completed = subprocess.run(
        [sys.executable, "-m", "term1_ai_worker.empirical_campaign",
         "--report", str(report_path), "--root", str(tmp_path / "root")],
        capture_output=True, text=True, check=False,
        cwd=str(Path(__file__).resolve().parents[2]))
    assert completed.returncode == 0, completed.stderr[-2000:]
    assert report_path.is_file()
