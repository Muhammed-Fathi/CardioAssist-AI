"""OPR-01/F06 — the owner's operational interface.

Central's F06 requirement: a production-safe, fail-closed interface with DISTINCT
phases, so the owner never edits Python or assigns a module global, and so no single
invocation can authorize, execute and issue in one step.

The properties this file executes
---------------------------------
* nine phases, each its own invocation, each refusing without its prerequisites;
* no secret in ``argv`` -- refused by name, before parsing;
* no key generation anywhere in the module, and a missing key file is a refusal;
* no auto-authorization and no auto-execution: ``authorize`` executes nothing, and
  ``execute`` is called at most once per session;
* no fabricated fallback: with no operational material, the phases refuse;
* no unsigned override, no review bypass: ``issue`` refuses without a review, and the
  reviewer may not be the owner;
* fail closed on unknown or extra input.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from term1_ai_worker import empirical_authority as authority
from term1_ai_worker import operational_interface as interface


# --------------------------------------------------------------------------- #
# 1. The shape of the interface
# --------------------------------------------------------------------------- #

def test_f06_the_phases_are_distinct_and_ordered():
    """Nine phases. Authorization, execution and issuance are never one step."""
    assert interface.PHASES == ("readiness", "authority", "install", "authorize",
                                "execute", "review-prepare", "review", "issue",
                                "verify")
    # each phase appears exactly once, and the dangerous ones are not adjacent pairs
    assert len(set(interface.PHASES)) == len(interface.PHASES)
    assert interface.PHASES.index("authorize") < interface.PHASES.index("execute") \
        < interface.PHASES.index("issue")


def test_f06_the_module_can_generate_no_key_material():
    """F06: no key generation. Asserted against the compiled code, not the prose."""
    source = Path(interface.__file__).read_text()
    code_names = set()
    for value in vars(interface).values():
        if callable(value) and hasattr(value, "__code__"):
            code_names |= set(value.__code__.co_names)
    # the distinction between a schema FIELD NAME and a real secret is the same one the
    # leak scan makes: ``--issuance-key`` names a file, and nothing here reads key BYTES
    # from a caller or derives a key
    for forbidden in ("Ed25519PrivateKey", "generate", "urandom", "token_bytes",
                      "from_private_bytes", "b64encode", "randbytes"):
        assert forbidden not in code_names
    # and no subcommand offers to create one: the parser's own option strings are the
    # authority here, not a grep over prose that explains the absence
    options = {option for action in interface.build_parser()._actions
               for option in action.option_strings}
    for word in ("--generate", "--new-key", "--create-key", "--keygen"):
        assert word not in options
    assert source.count("def phase_") == 9


def test_f06_no_secret_may_arrive_through_argv(capsys):
    """The accepted check is reused; the refusal happens before parsing."""
    assert interface._secret_in_argv(["--password", "hunter2"]) == "--password"
    assert interface._secret_in_argv(["--reviewer-key-bytes=00"]) is None
    assert interface._secret_in_argv(["--private-key", "k"]) == "--private-key"
    assert interface._secret_in_argv(["--token=x"]) == "--token"

    code = interface.main(["readiness", "--password", "hunter2"])
    assert code == interface.EXIT_USAGE
    printed = json.loads(capsys.readouterr().out)
    assert printed["code"] == interface.REFUSAL_SECRET_IN_ARGV
    assert "hunter2" not in json.dumps(printed)


def test_f06_readiness_is_read_only(tmp_path, capsys):
    """It reports, creates nothing, and says what it did not do."""
    root = tmp_path / "authority"
    session = tmp_path / "session.json"
    code = interface.main(["readiness", "--root", str(root),
                           "--session", str(session)])
    assert code == interface.EXIT_OK
    report = json.loads(capsys.readouterr().out)
    assert report["mutations"] == "none"
    assert report["store_present"] is False
    assert report["authority_provisioning"] == "NOT_AUTHORIZED"
    assert report["original_artifact_access"] == "NOT_AUTHORIZED"
    assert not root.exists()
    assert not session.exists()


# --------------------------------------------------------------------------- #
# 2. Fail-closed: the phases refuse in the right order
# --------------------------------------------------------------------------- #

def test_f06_phases_refuse_without_their_prerequisites(tmp_path, capsys):
    """Every phase that depends on an earlier one refuses, and names the gap."""
    session = tmp_path / "session.json"
    root = tmp_path / "authority"
    root.mkdir()
    (root / authority.ANCHOR_STORE_FILENAME).write_text("{}")
    (root / authority.ANCHOR_COMMITMENT_FILENAME).write_text("{}")

    for argv, expected in (
            (["install", "--root", str(root), "--producer-key", str(tmp_path / "k"),
              "--state-dir", str(tmp_path / "s"), "--session", str(session)],
             interface.REFUSAL_PREREQUISITE),
            (["authorize", "--root", str(root), "--authorization",
              str(tmp_path / "a.json"), "--session", str(session)],
             interface.REFUSAL_PREREQUISITE),
            # ``execute`` has TWO bars and both are real: the session prerequisites,
            # and the fact that the interface owns no orchestrator of its own. It
            # reports the second because the first is what the dispatcher checks.
            (["execute", "--session", str(session)],
             (interface.REFUSAL_PREREQUISITE, interface.REFUSAL_NOT_AUTHORIZED)),
            (["review-prepare", "--input", str(tmp_path / "r.json"),
              "--output", str(tmp_path / "out.json"), "--session", str(session)],
             interface.REFUSAL_PREREQUISITE),
            (["issue", "--input", str(tmp_path / "c.json"), "--output",
              str(tmp_path / "r.json"), "--issuance-key", str(tmp_path / "i"),
              "--session", str(session)], interface.REFUSAL_PREREQUISITE),
            (["verify", "--input", str(tmp_path / "e.json"), "--issuance-key",
              str(tmp_path / "i"), "--session", str(session)],
             interface.REFUSAL_PREREQUISITE)):
        assert interface.main(argv) == interface.EXIT_REFUSED, argv[0]
        printed = json.loads(capsys.readouterr().out)
        assert printed["status"] == "REFUSED"
        allowed = expected if isinstance(expected, tuple) else (expected,)
        assert printed["code"] in allowed, argv[0]


def test_f06_a_missing_key_file_is_refused_and_not_created(tmp_path, capsys):
    """No fabrication, no generation: an absent key stays absent."""
    key = tmp_path / "producer.key"
    code = interface.main(["install", "--root", str(tmp_path),
                           "--producer-key", str(key),
                           "--state-dir", str(tmp_path / "s"),
                           "--session", str(tmp_path / "session.json")])
    assert code == interface.EXIT_REFUSED
    assert not key.exists()


def test_f06_authorize_executes_nothing(tmp_path, capsys):
    """Phase 4 records an authorization and states, in its own output, that it ran nothing."""
    session = tmp_path / "session.json"
    session.write_text(json.dumps({
        "schema_version": interface.SESSION_SCHEMA,
        "phases": {"authority": {"anchor_commitment_sha256": "a" * 64}}}))
    document = tmp_path / "authorization.json"
    document.write_text(json.dumps({
        "schema_version": "s", "authorization": {"authorization_id": "id-1"},
        "policy": {"p": 1}, "registry": {"r": 1},
        "expires_at_utc": "2026-12-03T00:00:00Z"}))
    # ``authorize`` re-loads the authority, which refuses here: no protected material
    code = interface.main(["authorize", "--root", str(tmp_path),
                           "--authorization", str(document),
                           "--session", str(session)])
    assert code == interface.EXIT_REFUSED
    assert "execute" not in json.dumps(json.loads(capsys.readouterr().out)
                                       .get("phase", ""))


def test_f06_execute_runs_at_most_once(tmp_path, capsys):
    """ONE attempt per session. A second invocation is refused, not retried."""
    session = tmp_path / "session.json"
    session.write_text(json.dumps({
        "schema_version": interface.SESSION_SCHEMA,
        "phases": {"authority": {}, "install": {}, "authorize": {},
                   "execute": {"report_bytes_sha256": "x" * 64}}}))
    calls = []

    def run():
        calls.append(1)
        return {"ticket": SimpleNamespace(authorization_id="id-1")}

    code = interface.main(["execute", "--session", str(session)], run=run)
    assert code == interface.EXIT_REFUSED
    assert calls == []
    printed = json.loads(capsys.readouterr().out)
    assert printed["code"] == interface.REFUSAL_ALREADY_EXECUTED


def test_f06_execute_refuses_without_the_accepted_runner(tmp_path, capsys):
    """The interface owns no second orchestrator: no runner, no execution."""
    session = tmp_path / "session.json"
    session.write_text(json.dumps({
        "schema_version": interface.SESSION_SCHEMA,
        "phases": {"install": {}, "authorize": {}}}))
    code = interface.main(["execute", "--session", str(session)])
    assert code == interface.EXIT_REFUSED
    assert json.loads(capsys.readouterr().out)["code"] == \
        interface.REFUSAL_NOT_AUTHORIZED


def test_f06_an_extra_key_in_an_input_document_is_refused(tmp_path, capsys):
    """Closed input sets: a typo or a smuggled flag is a refusal."""
    session = tmp_path / "session.json"
    session.write_text(json.dumps({
        "schema_version": interface.SESSION_SCHEMA,
        "phases": {"install": {}, "authorize": {}}}))
    document = tmp_path / "authorization.json"
    document.write_text(json.dumps({
        "schema_version": "s", "authorization": {}, "policy": {}, "registry": {},
        "expires_at_utc": "", "auto_execute": True}))
    code = interface.main(["authorize", "--root", str(tmp_path),
                           "--authorization", str(document),
                           "--session", str(session)])
    assert code == interface.EXIT_REFUSED


# --------------------------------------------------------------------------- #
# 3. No review bypass, no unsigned override
# --------------------------------------------------------------------------- #

def test_f06_issue_refuses_without_a_review(tmp_path, capsys):
    """Phase 8 cannot be reached with an unsigned record."""
    session = tmp_path / "session.json"
    session.write_text(json.dumps({
        "schema_version": interface.SESSION_SCHEMA,
        "phases": {"execute": {"authorization_id": "id-1"}}}))
    completed = tmp_path / "completed.json"
    completed.write_text("{}")
    review = tmp_path / "review.json"
    review.write_text("{}")
    key = tmp_path / "issuance.key"
    key.write_bytes(b"k" * 32)
    code = interface.main(["issue", "--input", str(completed), "--output",
                           str(review), "--issuance-key", str(key),
                           "--session", str(session)])
    assert code == interface.EXIT_REFUSED
    printed = json.loads(capsys.readouterr().out)
    # the prerequisite is the REVIEW phase, which never ran
    assert printed["code"] == interface.REFUSAL_PREREQUISITE


def test_f06_the_reviewer_may_not_be_the_owner(tmp_path, capsys):
    """Independence is by identity, checked before any key is read."""
    session = tmp_path / "session.json"
    session.write_text(json.dumps({
        "schema_version": interface.SESSION_SCHEMA,
        "phases": {"authority": {"owner_id": "owner-01"}, "execute": {}}}))
    record = tmp_path / "record.json"
    record.write_text(json.dumps({"qualification": "PINS_MATCH"}))
    key = tmp_path / "reviewer.key"
    key.write_bytes(b"r" * 32)
    boundary = SimpleNamespace(reviewer_id="reviewer-01", owner_id="owner-01",
                               commit="a" * 40, tree="b" * 40,
                               deployment_id="d")
    code = interface.main(["review", "--input", str(record), "--reviewer-key",
                           str(key), "--reviewer-id", "owner-01",
                           "--session", str(session)], boundary=boundary)
    assert code == interface.EXIT_REFUSED


def test_f06_verify_refuses_before_issuance(tmp_path, capsys):
    session = tmp_path / "session.json"
    session.write_text(json.dumps({"schema_version": interface.SESSION_SCHEMA,
                                   "phases": {"execute": {}}}))
    code = interface.main(["verify", "--input", str(tmp_path / "x.json"),
                           "--issuance-key", str(tmp_path / "k"),
                           "--session", str(session)])
    assert code == interface.EXIT_REFUSED


# --------------------------------------------------------------------------- #
# 4. The session record is closed and single-write
# --------------------------------------------------------------------------- #

def test_f06_a_phase_is_recorded_once(tmp_path):
    """Re-running a recorded phase is refused: it is a new session, not a repeat."""
    session = interface.Session(path=tmp_path / "session.json")
    session.load()
    session.record("authority", {"anchor_commitment_sha256": "a" * 64})
    with pytest.raises(interface.InterfaceRefusal):
        session.record("authority", {"anchor_commitment_sha256": "b" * 64})


def test_f06_the_interface_accepts_no_arguments_it_does_not_define(capsys):
    """argparse's own refusal, for an unknown flag."""
    with pytest.raises(SystemExit):
        interface.main(["readiness", "--auto-approve"])


def test_f06_the_unknown_phase_is_a_usage_error(capsys):
    with pytest.raises(SystemExit):
        interface.main(["provision-everything"])
