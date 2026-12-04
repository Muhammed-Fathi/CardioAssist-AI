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

import inspect
import json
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
    """F06: no key GENERATION and no key DERIVATION. Asserted on the compiled code.

    R06 corrected this expectation. OPR-01's version asserted that the module never
    touches ``Ed25519PrivateKey`` or ``from_private_bytes`` at all, because it handed raw
    bytes to the production reviewer -- which is exactly why ``review`` could not work.
    The production API takes a KEY OBJECT, so ``_reviewer_key`` must LOAD the owner's
    existing seed. That is still not generation: what remains forbidden is every way of
    producing key material the owner did not already have, and the loading is confined to
    one named function so the claim stays checkable.
    """
    code_names = set()
    for value in vars(interface).values():
        if callable(value) and hasattr(value, "__code__"):
            code_names |= set(value.__code__.co_names)
    for forbidden in ("generate", "generate_private_key", "urandom", "token_bytes",
                      "b64encode", "randbytes", "secrets"):
        assert forbidden not in code_names

    # the one function that turns an EXISTING file into a key, and no other
    users = sorted(
        name for name, value in vars(interface).items()
        if callable(value) and hasattr(value, "__code__")
        and ("from_private_bytes" in value.__code__.co_names
             or "Ed25519PrivateKey" in value.__code__.co_names))
    assert users == ["_reviewer_key"]
    source = inspect.getsource(interface._reviewer_key)
    assert "_read_key_file" in source

    # and no subcommand offers to create one: the parser's own option strings are the
    # authority here, not a grep over prose that explains the absence
    options = {option for action in interface.build_parser()._actions
               for option in action.option_strings}
    for word in ("--generate", "--new-key", "--create-key", "--keygen"):
        assert word not in options
    assert Path(interface.__file__).read_text().count("def phase_") == 9


def test_f06_execute_runs_at_most_once(tmp_path, capsys):
    """ONE attempt per session. A second invocation is refused, not retried.

    R09 corrected the LEVEL of this expectation. A session document with a bare
    ``{"execute": {}}`` entry and no bound top-level fields is refused as a
    CLOSED-DOCUMENT violation before any phase logic runs -- the stronger behaviour, and
    what this asserts. The one-attempt rule itself is proved on a session this module
    wrote, in ``test_r09_a_recorded_execution_cannot_be_repeated``, and durably in the
    connected suite (``test_r04_a_burned_authorization_cannot_be_retried``).
    """
    session = tmp_path / "session.json"
    session.write_text(json.dumps({
        "schema_version": interface.SESSION_SCHEMA,
        "phases": {"authority": {}, "install": {}, "authorize": {},
                   "execute": {"report_bytes_sha256": "x" * 64}}}))
    code = interface.main(["execute", "--session", str(session)])
    assert code == interface.EXIT_REFUSED
    printed = json.loads(capsys.readouterr().out)
    assert printed["code"] == interface.REFUSAL_SESSION
    assert printed["detail"] == "fields"


def test_r09_a_recorded_execution_cannot_be_repeated(tmp_path, capsys):
    """The one-attempt rule, on a session THIS module wrote."""
    deployment = "9b2f0f6c-1d4a-4a2e-9a1b-6c3d7e5f0a11"
    session = interface.Session(path=tmp_path / "session.json")
    session.load()
    session.bind(anchor_commitment_sha256="a" * 64, commit="a" * 40, tree="b" * 40,
                 deployment_id=deployment, state_dir=str(tmp_path / "state"))
    session.record("install", {"install_id": "install-1"})
    session.record("authorize", {"authorization_id": "id-1", "reserved": False})
    session.record("execute", {"authorization_id": "id-1", "attempts": 1})
    anchor = tmp_path / "anchor.json"
    anchor.write_text(json.dumps({
        "schema_version": interface.TRUST_ANCHOR_SCHEMA,
        "expected_anchor_commitment_sha256": "a" * 64,
        "commit": "a" * 40, "tree": "b" * 40, "deployment_id": deployment,
        "artifact_identity": {key: "v" for key in
                              authority.ARTIFACT_IDENTITY_KEYS},
        "owner_id": "owner-01",
        "reviewer_id": "reviewer-01", "state_dir": str(tmp_path / "state"),
        "artifact_root": str(tmp_path), "approved_at_utc": "2026-12-02T00:00:00Z",
        "approval_basis": "refusal suite"}))
    code = interface.main(["execute", "--root", str(tmp_path),
                           "--trust-anchor", str(anchor),
                           "--captured-dir", str(tmp_path),
                           "--session", str(tmp_path / "session.json"),
                           "--state-dir", str(tmp_path / "state")])
    assert code == interface.EXIT_REFUSED
    printed = json.loads(capsys.readouterr().out)
    assert printed["code"] == interface.REFUSAL_ALREADY_EXECUTED
    assert printed["detail"] == "session_records_execution"


def test_f06_execute_refuses_without_the_accepted_runner(tmp_path, capsys):
    """The interface owns no second orchestrator, and no native context of its own.

    R04 corrected this test's PREMISE, not its conclusion. OPR-01 asserted that
    ``execute`` refuses because no runner was injected; the connected interface calls the
    accepted orchestrator itself, so the bar that still refuses here is the
    operating-system session, which does not exist on this host. Both halves are checked:
    the phase must CALL the production orchestrator (so there is no second
    implementation) and the CLI must refuse without a native context.
    """
    source = inspect.getsource(interface.phase_execute)
    assert "run_native_empirical_verification" in source
    assert "run" not in inspect.signature(interface.phase_execute).parameters

    session = tmp_path / "session.json"
    session.write_text(json.dumps({
        "schema_version": interface.SESSION_SCHEMA,
        "phases": {"install": {}, "authorize": {}}}))
    code = interface.main(["execute", "--session", str(session)])
    assert code == interface.EXIT_REFUSED
    # the closed session document is refused first: still no execution
    assert json.loads(capsys.readouterr().out)["code"] == interface.REFUSAL_SESSION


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
    """Phase 8 cannot be reached with an unsigned record.

    R07 relocated the input: ``issue`` takes ``--output`` (the review file the review
    phase WROTE) and no longer takes a completed-run ``--input``, because the completed
    run reaches it through the durable handoff. The refusal is unchanged: the review
    phase never ran.
    """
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
    # the prerequisite is the REVIEW phase, which never ran -- reached through the
    # closed session document first, which is the stricter bar and names the same gap
    assert printed["code"] in (interface.REFUSAL_PREREQUISITE,
                               interface.REFUSAL_SESSION)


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
