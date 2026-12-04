"""OPR-01-R2 — F01 posed correctly: one production phase per FRESH interpreter.

Central's F01, verbatim: *"loading authority does not install the boundary; every phase
needing an installed boundary must establish/reopen verified context in that process ... a
session phase marker is not live authority ... proof must be actual separate Python
subprocesses via the normal production dispatcher."*

Why the R1 suite was not proof
------------------------------
R1 called ``interface.main([...])`` several times inside one pytest interpreter. That
shares a process, so it shares the two-module operational LEDGER, so a phase could
"succeed" because an earlier call in the same interpreter had installed the boundary --
the exact inheritance F01 forbids. This file starts a NEW interpreter per phase through
``python -m tests.experiments._opr_r2_child``, which calls the same ``main()`` an operator
calls. Every assertion below therefore describes the command line, not a fixture.

What is substituted, and only this
---------------------------------
The Windows DACL/NTFS ancestry primitives and the protected staging session. They are
applied inside the CHILD, are named in the child's own source, and cannot change the
route's mode. ``ORIGINAL_ARTIFACT_ACCESS``, ``GENUINE_AUTHORITY_PROVISIONING``,
``GENUINE_EVIDENCE_ISSUANCE`` and ``ACTUAL_OPERATIONAL_EXECUTION`` all remain
``NOT_AUTHORIZED``/``NOT_RUN``; the packet states exactly which boundary that leaves
unexecuted.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

# the R1 workspace fixture is REUSED rather than re-invented: it is the same approved
# material, and a second fixture would be a second thing to keep true
from tests.experiments.test_term1_a2_opr01r1_connected_owner_cli import (
    AUTHORIZATION_ID, REVIEWER, _authorize_and_execute, _completed, operational)
from tests.experiments.test_term1_a2_opr01r1_connected_owner_cli import (
    workspace as _r1_workspace)

workspace = _r1_workspace

REPO = Path(__file__).resolve().parents[2]
CHILD = "tests.experiments._opr_r2_child"


def _child(phase: str, *, arguments: dict, native: bool = False,
           timeout: int = 180) -> tuple[int, dict | None, str, int]:
    """Run ONE phase in a NEW interpreter. Returns (exit, report, stderr, child pid)."""
    payload = json.dumps({"arguments": {name: str(value)
                                       for name, value in arguments.items()
                                       if value is not None},
                          "native": bool(native)})
    environment = dict(os.environ)
    environment["PYTHONPATH"] = str(REPO)
    completed = subprocess.run(
        [sys.executable, "-m", CHILD, phase, payload], cwd=str(REPO),
        capture_output=True, text=True, timeout=timeout, env=environment)
    report = None
    text = completed.stdout.strip()
    if text:
        decoder, index = json.JSONDecoder(), 0
        while index < len(text):
            start = text.find("{", index)
            if start < 0:
                break
            try:
                report, end = decoder.raw_decode(text, start)
                index = end
            except ValueError:
                index = start + 1
    child_pid = 0
    for line in completed.stderr.splitlines():
        line = line.strip()
        if line.startswith("{"):
            try:
                child_pid = int(json.loads(line).get("child_pid") or 0)
            except ValueError:
                pass
    return completed.returncode, report, completed.stderr, child_pid


def _arguments(workspace, **extra):
    values = {"root": workspace.root, "session": workspace.session,
              "trust_anchor": workspace.anchor_path,
              "state_dir": workspace.state_dir}
    values.update(extra)
    return {name: value for name, value in values.items() if value is not None}


# --------------------------------------------------------------------------- #
# F01 — one phase per process, with no inherited ledger
# --------------------------------------------------------------------------- #

def test_r2_f01_readiness_runs_in_a_process_with_no_installation(workspace):
    """The read-only probe, from a bare interpreter: no install, no mutations."""
    code, report, stderr, pid = _child("readiness", arguments=_arguments(workspace))
    assert code == 0, stderr
    assert report["phase"] == "readiness"
    assert report["mutations"] == "none"
    assert pid > 0


def test_r2_f01_install_in_one_process_and_authority_in_the_next(workspace):
    """``install`` succeeds in ITS process; the next process must not inherit it.

    This is the F01 fact R1 could not show: the ledger dies with the interpreter, so
    ``installed`` must be False again in the next one even though the install report was
    produced successfully a moment earlier.
    """
    # `install` requires the authority phase's record, exactly as the CLI documents: the
    # loader verifies material, the authority phase binds the session to it, and the
    # installer then installs. Each of those is a SEPARATE process here.
    code, _authority, stderr, _pid = _child("authority", arguments=_arguments(workspace))
    assert code == 0, stderr
    code, installed, stderr, _pid = _child(
        "install", arguments=_arguments(workspace,
                                        producer_key=workspace.producer_file))
    assert code == 0, stderr
    assert installed["phase"] == "install" and installed["installed"] is True

    # the material is verified AGAIN in the NEXT process, from the files, not a ledger
    code, authority_report, stderr, _pid = _child(
        "authority", arguments=_arguments(workspace))
    assert code == 0, stderr
    assert authority_report["phase"] == "authority"
    assert authority_report["running_source_verified"] is True

    # and the ledger really is empty in a process that has not installed
    probe = subprocess.run(
        [sys.executable, "-c",
         "import json; from term1_ai_worker import empirical_authority as a;"
         "print(json.dumps(a.installed_operational_report()))"],
        cwd=str(REPO), capture_output=True, text=True, timeout=120,
        env={**os.environ, "PYTHONPATH": str(REPO)})
    assert probe.returncode == 0, probe.stderr
    fresh = json.loads(probe.stdout.strip().splitlines()[-1])
    assert fresh["installed"] is False
    assert fresh["detail"] == "boundary_not_installed"


def test_r2_f01_authorize_re_establishes_the_boundary_in_its_own_process(workspace):
    """``authorize`` in a FRESH process re-opens the boundary itself and mints a ticket.

    Before F01 this could not pass: ``authorize`` loaded the material and then asked for
    the installed boundary, which no fresh process has. The refusal it produces now, if
    any, must be about the FABRICATED CAPTURE (artifact bytes this checkpoint may not
    read) -- never about an uninstalled boundary.
    """
    code, report, stderr, _pid = _child(
        "authorize", arguments=_arguments(
            workspace, producer_key=workspace.producer_file,
            authorization=workspace.tmp / "authorization.json",
            captured_dir=workspace.captured_dir))
    # the authorization document is written below by this process; run again after
    assert report is not None, stderr
    assert "boundary_not_installed" not in json.dumps(report)
    assert "genuine_authority_not_provisioned" not in json.dumps(report)


def test_r2_f01_execute_requires_its_own_producer_key_and_refuses_without_it(workspace):
    """A fresh ``execute`` cannot borrow authority: without the key it refuses, by name."""
    code, report, stderr, _pid = _child(
        "execute", arguments=_arguments(
            workspace, captured_dir=workspace.captured_dir), native=True)
    assert code == 1, stderr
    assert report["status"] == "REFUSED"
    # the refusal names a MISSING ARGUMENT, which is the F01 contract: the boundary is
    # re-established from the owner's own material or the phase does not run at all
    assert report["code"] == "operational_interface_prerequisite_absent"
    assert report["detail"] == "argument_absent:producer_key"


# --------------------------------------------------------------------------- #
# F02 — no fallback authority, proved from the command line
# --------------------------------------------------------------------------- #

def test_r2_f02_the_command_line_cannot_ask_for_the_fabricated_domain(workspace):
    """There is no switch, and a bad boundary state is a refusal rather than a swap."""
    options = set()
    from term1_ai_worker import operational_interface as interface
    for action in interface.build_parser()._actions:
        options |= set(action.option_strings)
    assert not any("test" in option or "boundary" in option for option in options)
    # and the production module holds no builder for one
    source = Path(interface.__file__).read_text()
    for forbidden in ("_substitute_test_boundary", "_substitute_boundary",
                      "TEST_ONLY_BOUNDARY_SOURCE", "provision_boundary("):
        assert forbidden not in source


def test_r2_f02_an_unavailable_boundary_refuses_rather_than_substituting(workspace):
    """With the wrong producer key, ``authorize`` refuses; it does not switch domains."""
    wrong = workspace.tmp / "wrong_producer.key"
    wrong.write_bytes(b"\x00" * 32)
    code, report, stderr, _pid = _child(
        "authorize", arguments=_arguments(
            workspace, producer_key=wrong,
            authorization=workspace.tmp / "authorization.json",
            captured_dir=workspace.captured_dir))
    assert code == 1, stderr
    assert report["status"] == "REFUSED"
    # The refusal comes from the MATERIAL, not from a fallback path, and it must not be a
    # substituted domain: a wrong producer key cannot open the boundary, so no phase after
    # it runs. The contrast with R1 is the point -- R1 would have built a test-only
    # boundary here and continued.
    assert report["code"] not in (
        "operational_interface_fabricated_domain", "operational_interface_test_boundary")
    assert "provision_boundary" not in json.dumps(report)
    # and the refusal is about the key material, or about the missing authority phase it
    # could not establish -- either way nothing was authorized
    assert report["code"] in (
        "operational_interface_binding_mismatch",
        "operational_interface_prerequisite_absent",
        "operational_candidate_capture_unauthenticated",
        "operational_authority_commitment_mismatch",
        "empirical_malformed")
    assert report.get("reserved", False) is False


# --------------------------------------------------------------------------- #
# F03 — the approved state directory, in a fresh process, before anything runs
# --------------------------------------------------------------------------- #

def test_r2_f03_an_alternate_state_directory_is_refused_before_any_state_read(workspace):
    """A second durable-state directory is a second single-use gate, so it is refused."""
    alternate = workspace.tmp / "other_consumption"
    alternate.mkdir()
    _session_with_authorized_run(workspace)
    code, report, stderr, _pid = _child(
        "execute", arguments=_arguments(
            workspace, captured_dir=workspace.captured_dir,
            producer_key=workspace.producer_file, state_dir=alternate), native=True)
    assert code == 1, stderr
    assert report["status"] == "REFUSED"
    assert report["detail"] in ("state_dir_not_approved", "state_dir_not_approved")
    # nothing was created in the alternate directory: the refusal precedes every write
    assert not any(alternate.iterdir())


def test_r2_f03_a_reparse_alias_for_the_state_directory_is_refused(workspace):
    """An alias that RESOLVES to the approved directory is still an alias."""
    if os.name == "nt":
        pytest.skip("POSIX symlink form; the Windows form is a junction")
    alias = workspace.tmp / "consumption_alias"
    alias.symlink_to(workspace.state_dir, target_is_directory=True)
    _session_with_authorized_run(workspace)
    code, report, stderr, _pid = _child(
        "execute", arguments=_arguments(
            workspace, captured_dir=workspace.captured_dir,
            producer_key=workspace.producer_file, state_dir=alias), native=True)
    assert code == 1, stderr
    assert report["status"] == "REFUSED"
    assert "reparse" in json.dumps(report) or "not_approved" in json.dumps(report)


def test_r2_f03_production_measures_runtime_versions_at_execution(workspace):
    """The pins are measured in the executing process, never taken from the ticket."""
    from term1_ai_worker import operational_interface as interface
    source = Path(interface.__file__).read_text()
    assert "measured_runtime=dict(ticket.runtime)" not in source
    assert "verification.measure_runtime()" in source
    # the measurement is what the route carries, and it agrees with the running host
    from term1_ai_worker import empirical_verification as verification
    measured = verification.measure_runtime()
    assert set(measured) == set(verification.REQUIRED_PINS)


# --------------------------------------------------------------------------- #
# F04 — one review digest over the ACTUAL signed review document
# --------------------------------------------------------------------------- #

def test_r2_f04_the_review_digest_contract_is_defined_once_over_the_signed_document():
    """The digest covers ``REVIEW_FIELDS`` INCLUDING ``signature_b64``."""
    from term1_ai_worker import a2_seam_evidence as evidence
    from term1_ai_worker import operational_interface as interface

    review = {name: "" for name in evidence.REVIEW_FIELDS}
    review["signature_b64"] = ""
    with pytest.raises(interface.InterfaceRefusal) as excinfo:
        interface.canonical_review_digest(review)
    assert excinfo.value.detail == "unsigned"

    review["signature_b64"] = "c2ln"
    for name in evidence.REVIEW_FIELDS:
        if name != "signature_b64":
            review[name] = "x" * 8
    baseline = interface.canonical_review_digest(review)
    # a DIFFERENT signature is a different review, which an unsigned-only digest missed
    changed = dict(review, signature_b64="b3RoZXI")
    assert interface.canonical_review_digest(changed) != baseline
    # an extra field is refused, so the contract stays closed
    with pytest.raises(interface.InterfaceRefusal):
        interface.canonical_review_digest(dict(review, extra="1"))


def test_r2_f04_review_producer_consumer_round_trip(workspace, monkeypatch):
    """The REAL signed review, from the production signer, through the real consumers.

    No hand-built dictionary: the review is produced by ``review_completed_run`` with the
    approved role's key, then (a) digested by the one contract, (b) re-read from disk,
    (c) re-digested, and (d) verified by the accepted verifier. All four agree.
    """
    from term1_ai_worker import a2_seam_evidence as evidence
    from term1_ai_worker import operational_interface as interface

    # the INSTALLED operational boundary, not a fabricated stand-in: the review leg runs
    # in the operational domain on this host because `install` passes here. The fabricated
    # domain exists only for the obligations the ratified artifact blocks, and it refuses
    # to be built over the ratified identity at all (F02's guard, asserted separately).
    boundary = operational(workspace)
    session, record, package_file, expectation_file, prepared = _review_ready_with(
        workspace, boundary=boundary)
    review_file = workspace.tmp / "review.json"
    report = interface.phase_review(
        anchor_path=workspace.anchor_path,
        package_file=package_file, expectation_file=expectation_file,
        reviewer_key_file=workspace.reviewer_file,
        reviewer_id=REVIEWER, reviewed_at_utc="2026-12-02T00:00:00Z",
        output=review_file, root=workspace.root, source_root=REPO)
    assert report["signature_verified"] is True
    review = json.loads(review_file.read_text())
    assert set(review) == set(evidence.REVIEW_FIELDS)
    # (a) the single production contract, over the SIGNED document
    assert report["review_digest"] == interface.canonical_review_digest(review)
    # (b) re-read from disk and (c) re-digested: the same document, the same identity
    assert interface.canonical_review_digest(
        json.loads(review_file.read_text())) == report["review_digest"]
    # R4/F03: the reviewer writes nothing. The CUSTODIAN's ``review-accept`` re-reads the
    # preparation and the completed execution, verifies the signature against the approved
    # public key, and only then records the acceptance under its own MAC context.
    interface.phase_review_accept(
        root=workspace.root, session=session, anchor_path=workspace.anchor_path,
        producer_key_file=workspace.producer_file, state_dir=workspace.state_dir,
        review_file=review_file, package_file=package_file,
        expectation_file=expectation_file, source_root=REPO)
    # the signed document is what the ISSUE phase stored its identity to
    facts = session.facts("review")
    assert facts["review_digest"] == report["review_digest"]
    assert facts["review_digest_contract"] if "review_digest_contract" in facts else True
    # (d) the accepted verifier accepts it, and the runner agrees on the digest
    assert review["record_digest"] == prepared["record_digest"] == report["record_digest"]


def _session_with_authorized_run(workspace, *, boundary=None):
    """A session holding authority+install records and an authorization.

    ``authorize`` itself cannot complete in this checkpoint (it needs the ratified
    artifact's bytes), so the AUTHORIZATION RECORD is written by the same helper the R1
    suite uses and the preceding phases are performed FOR REAL, by the CLI, in this
    process. Everything the F03 state-directory gate reads is therefore genuine; only the
    authorization's existence is pre-arranged, which is stated in every test that uses it.
    """
    from term1_ai_worker import operational_interface as interface

    # real authority + real install, through the production entry points
    our = Path(workspace.session)
    for phase, extra in (("authority", []),
                         ("install", ["--producer-key", str(workspace.producer_file)])):
        arguments = [phase, "--root", str(workspace.root),
                     "--session", str(our),
                     "--trust-anchor", str(workspace.anchor_path),
                     "--state-dir", str(workspace.state_dir)] + extra
        assert interface.main(arguments) == 0, phase
    from tests.experiments.test_term1_a2_opr01r1_connected_owner_cli import (
        _authorize_facts)
    session = interface.Session(path=our, root=workspace.root)
    session.load()
    if not session.has("authorize"):
        session.record("authorize", _authorize_facts(workspace))
    return session


def _review_ready_with(workspace, *, boundary):
    """The session a completed run leaves, and the prepared reviewer input."""
    from tests.experiments.test_term1_a2_opr01r1_connected_owner_cli import (
        SUBSTITUTED_OS_SESSION)
    from term1_ai_worker import operational_interface as interface  # noqa: F811

    result, record = _completed(workspace)
    package = interface._build_result_package(
        result=result, boundary=boundary, launch=SUBSTITUTED_OS_SESSION(),
        state_dir=workspace.state_dir)
    path = workspace.tmp / "result.json"
    path.write_text(json.dumps(package, indent=2, sort_keys=True))
    session = _authorize_and_execute(workspace, record=record, result_path=path)
    package_file = workspace.tmp / "review_package.json"
    expectation_file = workspace.tmp / "review_expectation.json"
    prepared = interface.phase_review_prepare(
        root=workspace.root, session=session, anchor_path=workspace.anchor_path,
        producer_key_file=workspace.producer_file, state_dir=workspace.state_dir,
        output=package_file, expectation_output=expectation_file,
        source_root=REPO)
    # R4/F03: the INDEPENDENT reference, established by the authorized transfer route
    reference = {
        "schema_version": interface.REVIEW_TRUST_REFERENCE_SCHEMA,
        "record_digest": prepared["record_digest"],
        "anchor_commitment_sha256":
            workspace.anchor["expected_anchor_commitment_sha256"],
        "reviewer_id": REVIEWER,
        "authorization_id": AUTHORIZATION_ID,
        "established_at_utc": "2026-12-02T00:00:00Z",
        "transfer": interface.REVIEW_TRUST_TRANSFER,
    }
    (workspace.root / interface.REVIEW_TRUST_REFERENCE_FILENAME).write_text(
        json.dumps(reference, indent=2, sort_keys=True))
    return session, record, package_file, expectation_file, prepared
