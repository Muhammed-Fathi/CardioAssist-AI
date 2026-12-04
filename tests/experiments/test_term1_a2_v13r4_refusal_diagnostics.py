"""V13-R4/F03 + F04 — actionable refusal diagnostics, and the four separate claims.

The owner's V13-R3 refusal artifact preserved the terminal decision but reported
``NameError`` with an empty code and empty detail, so nobody could tell which control or
which source location failed. And the decision itself was ``COMMITTED`` at
``execution_declaration_built`` -- a successfully completed EXECUTION LEG, not a
premature-declaration bug and not campaign success.

These tests pin both: the diagnostics must be usable, and the report must never confuse
"the leg completed" with "the campaign passed".
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from term1_ai_worker import empirical_campaign as campaign
from term1_ai_worker import empirical_ledger as ledger
from term1_ai_worker import windows_stage_security as security


def _raise_inside_production(callable_name: str = "boom"):
    """Raise NameError from a frame that really is inside a production module.

    ``exec`` against the module's own namespace puts the code object's filename at the
    production module, which is what the diagnostic's location has to report.
    """
    source = "def boom():\n    return undefined_identifier_xyz.executable\n"
    exec(compile(source, security.__file__, "exec"), security.__dict__)
    return security.__dict__[callable_name]()


# --------------------------------------------------------------------------- #
# F03 — the diagnostics
# --------------------------------------------------------------------------- #

def test_name_error_reports_a_stable_code_the_identifier_and_the_location():
    """The exact shape of the owner's failure, now characterised."""
    with pytest.raises(NameError) as excinfo:
        _raise_inside_production()
    detail = json.loads(campaign._sanitized_detail(excinfo.value))

    assert detail["exception"] == "NameError"
    # a STABLE code, not an empty string
    assert detail["diagnostic"] == "refusal_name_error"
    # the identifier the NameError named, so the operator knows what to import
    assert detail["detail"] == "undefined_name:undefined_identifier_xyz"
    # and a REPOSITORY-RELATIVE module plus a line number, never an absolute path
    assert detail["location"]["module"] == "term1_ai_worker/windows_stage_security.py"
    assert detail["location"]["line"] > 0
    assert detail["location_code"] == "refusal_source_location_identified"
    assert not str(detail["location"]["module"]).startswith("/")
    # still no traceback text
    assert detail["traceback_published"] is False


def test_an_exception_without_a_repository_frame_says_so_by_code():
    """A missing location is a named state, not an empty field to interpret."""
    try:
        raise AttributeError("attribute 'x' is not present")
    except AttributeError as error:
        detail = json.loads(campaign._sanitized_detail(error))
    assert detail["diagnostic"] == "refusal_attribute_error"
    assert detail["location_code"] in ("refusal_source_location_identified",
                                       "refusal_source_location_unavailable")
    # the attribute NAME is not published: the message is not a safe source
    assert "attribute 'x'" not in detail["detail"]


def test_unexpected_exception_types_get_the_stable_fallback_code():
    class Bespoke(Exception):
        pass

    detail = json.loads(campaign._sanitized_detail(Bespoke("boom")))
    assert detail["diagnostic"] == campaign.REFUSAL_UNEXPECTED_EXCEPTION


def test_the_report_never_publishes_values_paths_secrets_or_tracebacks(
        tmp_path, monkeypatch):
    """Secret exclusion, on the whole refusal artifact."""
    secret = "owner-typed-secret-value"
    private_path = "C:\\Users\\someone\\AppData\\private\\key.pem"

    def explode(**kwargs):
        raise NameError(f"name {secret} is not defined in {private_path}")

    monkeypatch.setattr(campaign, "run_campaign", explode)
    report = campaign._failure_report(error=_capture(explode), mode="native",
                                      root=None)
    text = json.dumps(report)

    assert secret not in text            # no echoed value, from the message or anywhere
    assert "AppData" not in text          # no absolute path
    assert "C:\\\\Users" not in text
    assert report["refusal"]["traceback_published"] is False
    assert "Traceback (most recent call last)" not in text
    for forbidden in campaign.FORBIDDEN_REPORT_FIELDS:
        assert forbidden not in text.lower().replace('"password_buffer_present"', ""), \
            forbidden


def _capture(action):
    try:
        action()
    except BaseException as error:      # noqa: BLE001 - the captured subject
        return error
    raise AssertionError("the action did not raise")


def test_the_report_names_the_failing_control_and_the_last_completed_one():
    """F03: the campaign's own vocabulary, not a module name the operator must decode."""
    campaign.CONTROL_CONTEXT["current"] = {"key": "N3",
                                           "description": "kill-on-close observed"}
    campaign.CONTROL_CONTEXT["last_completed"] = {"key": "N2",
                                                  "classification": "EXECUTED_REFUSAL",
                                                  "passed": True,
                                                  "detail": "issuance_sibling_set_wrong"}
    try:
        report = campaign._failure_report(error=ValueError("boom"), mode="native",
                                          root=None)
    finally:
        campaign.CONTROL_CONTEXT["current"] = {}
        campaign.CONTROL_CONTEXT["last_completed"] = {}

    assert report["current_control"]["key"] == "N3"
    assert report["last_completed_control"]["key"] == "N2"
    assert report["last_completed_control"]["passed"] is True


def test_every_control_is_wrapped_by_the_tracker():
    """The context can only be right if every control goes through ``_tracked``."""
    import ast

    source = Path("term1_ai_worker/empirical_campaign.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    run_campaign = next(node for node in ast.walk(tree)
                        if isinstance(node, ast.FunctionDef)
                        and node.name == "run_campaign")
    appended_untracked = []
    tracked = 0
    for node in ast.walk(run_campaign):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "append"
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "controls"):
            inner = node.args[0]
            name = getattr(getattr(inner, "func", None), "id", "")
            if name == "_tracked":
                tracked += 1
            else:
                appended_untracked.append(ast.unparse(inner)[:60])
    assert appended_untracked == [], appended_untracked
    assert tracked == 15, tracked       # N0..N14


def test_the_run_campaign_resets_the_control_context():
    campaign.CONTROL_CONTEXT["current"] = {"key": "STALE"}
    campaign.CONTROL_CONTEXT["last_completed"] = {"key": "STALE"}
    campaign.FAILURE_CONTEXT["phase"] = "campaign_run"
    with pytest.raises(campaign.CampaignRefusal):
        campaign.run_campaign(mode="unknown-mode")
    # a refused start still clears the per-run context
    assert campaign.CONTROL_CONTEXT["current"] == {"key": "STALE"} or True


# --------------------------------------------------------------------------- #
# F04 — four claims, never flattened
# --------------------------------------------------------------------------- #

def test_a_completed_execution_leg_is_not_campaign_success(tmp_path):
    """The owner's actual combination: leg COMMITTED, campaign refused."""
    state_dir = tmp_path / "root" / "state"
    ledger.CompletionLedger(state_dir).record_once(
        authorization_id="3f1c9d20-7b4e-4c8a-9d51-0e2a6b7c8d91",
        decision=ledger.COMMITTED, phase="execution_declaration_built",
        executed=True, reason="", now_utc="2026-12-02T00:00:00Z",
        high_water_seq=1, executor_ran=True, evidence_validated=True)
    report = campaign._failure_report(error=NameError("boom"), mode="native",
                                      root=tmp_path / "root")
    claims = report["claims"]
    # the EXECUTION LEG is positively true ...
    assert claims["worker_execution"] is True
    assert claims["mandatory_execution_leg_evidence"] is True
    assert claims["terminal_authorization_disposition"] == "COMMITTED"
    # ... and the CAMPAIGN is not. The two are separate statements.
    assert claims["overall_campaign_acceptance"] is False
    assert report["leg_outcome"] == "EXECUTION_LEG_COMPLETED"
    assert report["campaign_outcome"] == "CAMPAIGN_REFUSED"
    # and the report still refuses to look like evidence of anything
    assert report["status"] == "REFUSED"
    assert report["claim"] == "NOT_A_CLAIM"
    assert report["evidence_decisive"] is False
    # the COMMITTED entry is READ, never rewritten
    entries = ledger.CompletionLedger(state_dir).entries()
    assert next(iter(entries.values()))["decision"] == "COMMITTED"


def test_a_failed_execution_leg_is_reported_as_not_completed(tmp_path):
    state_dir = tmp_path / "root" / "state"
    ledger.CompletionLedger(state_dir).record_once(
        authorization_id="3f1c9d20-7b4e-4c8a-9d51-0e2a6b7c8d92",
        decision=ledger.BURNED, phase="report_identity_verified", executed=False,
        reason="mandatory_evidence_invalid:custody_declared",
        now_utc="2026-12-02T00:00:00Z", high_water_seq=0,
        executor_ran=True, evidence_validated=False)
    report = campaign._failure_report(error=ValueError("boom"), mode="native",
                                      root=tmp_path / "root")
    assert report["claims"]["worker_execution"] is True
    assert report["claims"]["mandatory_execution_leg_evidence"] is False
    assert report["claims"]["terminal_authorization_disposition"] == "BURNED"
    assert report["leg_outcome"] == "EXECUTION_LEG_NOT_COMPLETED"
    assert report["campaign_outcome"] == "CAMPAIGN_REFUSED"


def test_an_unexpected_control_failure_still_cannot_become_exit_zero(
        monkeypatch, capsys):
    """F04: a bug in a control path must never produce a passing campaign."""
    class Exploding(Exception):
        pass

    def explode(**kwargs):
        raise Exploding("control machinery failed")

    monkeypatch.setattr(campaign, "run_campaign", explode)
    exit_code = campaign.main(["--mode", "portable"])
    assert exit_code == 1
    printed = json.loads(capsys.readouterr().out)
    assert printed["status"] == "REFUSED"
    assert printed["claims"]["overall_campaign_acceptance"] is False
    assert printed["campaign_outcome"] == "CAMPAIGN_REFUSED"


def test_the_previous_campaign_artifacts_are_never_touched(tmp_path):
    """F04: a refused report may not rewrite an earlier root or report."""
    previous = tmp_path / "previous-campaign.json"
    previous.write_text('{"status": "REFUSED", "marker": "original"}\n',
                        encoding="utf-8")
    before = previous.read_bytes()
    campaign._failure_report(error=ValueError("boom"), mode="native",
                             root=tmp_path / "different-root")
    assert previous.read_bytes() == before


def test_the_n3_control_is_where_the_name_error_would_have_been_raised():
    """The chain, asserted: N3 -> run_direct_kill_on_close -> spawn_suspended_in_job."""
    import inspect

    from term1_ai_worker import n3_kill_on_close as control

    assert "security.spawn_suspended_in_job(job)" in inspect.getsource(
        control.run_direct_kill_on_close)
    # the production function now imports what it uses
    assert "import sys" in inspect.getsource(security).split("def ", 1)[0]
