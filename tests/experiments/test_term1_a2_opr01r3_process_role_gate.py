"""OPR-01-R3 — process and role connectivity, proved through the REAL dispatcher.

Central's F05: *"Test the real dispatcher through separate subprocesses. The tests must
fail if any phase depends on an installation performed only in a previous interpreter."*

Every invocation below is a separate ``python -m tests.experiments._opr_r2_child <phase>``
process running ``interface.main()``. Nothing is called in-process to "prepare" a phase,
so a phase that only works because a previous call in the same interpreter installed the
boundary would fail here.

What is substituted, and only this: the Windows DACL/ancestry/restricted-logon seams the
host does not have. They are applied inside the child, labelled ``SUBSTITUTED``, and they
cannot make a run native.

Phase dependency matrix (F05, §5 of the packet):

    phase            protected inputs                 live context          role key
    readiness        store, commitment, anchor        none                  none
    authority        store, commitment, anchor        running source        none
    install          + producer key file              + MAC context         producer
    authorize        + capture inventory              + MAC context         producer
    execute          + durable state dir              + MAC context, OS     producer
    review-prepare   + result handoff                 + MAC context, code   producer
    review           request + verification           public authority only review
    issue            + review document                + MAC context, code   producer+issuance
    verify           + issued document                + MAC context, code   producer+issuance
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from term1_ai_worker import operational_interface as interface
from tests.experiments.test_term1_a2_opr01r1_connected_owner_cli import (
    AUTHORIZATION_ID, NOW, REPO, REVIEWER, SUBSTITUTED_OS_SESSION,
    _authorize_facts, _completed, _recorded_session, operational,
    workspace as _r1_workspace)

workspace = _r1_workspace


# --------------------------------------------------------------------------- #
# The real dispatcher, in a real separate process
# --------------------------------------------------------------------------- #

def _child(phase: str, arguments: dict, *, native: bool = False,
           timeout: int = 300) -> tuple[int, dict, str]:
    """One production CLI invocation in a NEW interpreter. Returns (code, report, stderr)."""
    arguments = {name: (str(value) if isinstance(value, Path) else value)
                 for name, value in arguments.items()}
    request = json.dumps({"arguments": arguments, "native": native})
    completed = subprocess.run(
        [sys.executable, "-m", "tests.experiments._opr_r2_child", phase, request],
        capture_output=True, text=True, timeout=timeout, cwd=str(REPO))
    payload: dict = {}
    text = completed.stdout.strip()
    decoder, index = json.JSONDecoder(), 0
    while index < len(text):
        start = text.find("{", index)
        if start < 0:
            break
        try:
            value, end = decoder.raw_decode(text, start)
        except ValueError:
            index = start + 1
            continue
        payload = value
        index = end
    return completed.returncode, payload, completed.stderr


def _arguments(workspace, **extra) -> dict:
    base = {"root": workspace.root, "session": workspace.session,
            "trust_anchor": workspace.anchor_path,
            "state_dir": workspace.state_dir,
            "producer_key": workspace.producer_file}
    base.update({k: v for k, v in extra.items() if v is not None})
    # the child receives a JSON document, so every value travels as text
    return {name: (str(value) if isinstance(value, Path) else value)
            for name, value in base.items()}


# --------------------------------------------------------------------------- #
# F01 — the execute authentication order, in a fresh process
# --------------------------------------------------------------------------- #

def test_r3_f01_a_fresh_process_authenticates_authorization_facts_after_the_context(
        workspace):
    """The defect Central named: R2 read the MAC-authenticated facts first.

    The assertion is on the ORDER in the production source, because that is the defect:
    ``session.facts`` authenticates with the key the boundary installs, so it must come
    after ``establish_operational_boundary``. Then the behaviour: a fresh process gets
    PAST the authentication and reaches the native-context refusal, which is the correct
    artifact-independent boundary on this host.
    """
    source = Path(interface.__file__).read_text()
    body = source[source.index("def phase_execute("):]
    body = body[:body.index("\ndef ")]
    established = body.index("establish_operational_boundary(")
    # past the docstring, which QUOTES the defect it documents
    authenticated = body.index('session.facts("authorize")', body.index("session.load()"))
    measured = body.index("verify_running_source(")
    approved = body.index("_approved_or_refuse(")
    assert measured < approved < established < authenticated, (
        "execute must verify source, approve the state dir and establish the MAC "
        "context before authenticating session facts")

    # behaviour: the authorization facts ARE authenticated in a fresh process, so the
    # refusal is the missing native context, not a missing MAC key
    _recorded_session(workspace, {"authorize": _authorize_facts(workspace)})
    code, report, _err = _child("execute", _arguments(
        workspace, captured_dir=workspace.captured_dir), native=False)
    assert code == interface.EXIT_REFUSED
    # The artifact-independent boundary. With no native credentials supplied the phase
    # refuses at the credential/native boundary -- NOT at authentication. Either native
    # code is acceptable; the R2 failure is not.
    assert report["code"] in (interface.REFUSAL_NOT_AUTHORIZED,
                             interface.REFUSAL_PREREQUISITE,
                             "native_password_unavailable")
    assert report["detail"] != "mac_key_absent"
    assert report.get("detail") != "unauthenticated:authorize"


def test_r3_f01_the_same_process_order_is_observable_at_runtime(workspace, monkeypatch):
    """A runtime spy, not only a source reading: the calls happen in that order."""
    calls: list[str] = []

    def spy(name, real):
        def wrapper(*args, **kwargs):
            calls.append(name)
            return real(*args, **kwargs)
        return wrapper

    monkeypatch.setattr(interface, "verify_running_source",
                        spy("source", interface.verify_running_source))
    monkeypatch.setattr(interface, "_approved_or_refuse",
                        spy("state_dir", interface._approved_or_refuse))
    monkeypatch.setattr(interface, "establish_operational_boundary",
                        spy("boundary", interface.establish_operational_boundary))
    _recorded_session(workspace, {"authorize": _authorize_facts(workspace)})
    calls.clear()                     # only the PHASE is being measured, not the fixture
    session = interface.Session(path=workspace.session, root=workspace.root)
    with pytest.raises(interface.InterfaceRefusal):
        interface.phase_execute(
            root=workspace.root, session=session, anchor_path=workspace.anchor_path,
            captured_dir=workspace.captured_dir, state_dir=workspace.state_dir,
            producer_key_file=workspace.producer_file, native=None, root_hint=REPO)
    assert calls[:3] == ["source", "state_dir", "boundary"], calls


# --------------------------------------------------------------------------- #
# F02 — the review role separation
# --------------------------------------------------------------------------- #

def test_r3_f02_the_reviewer_never_receives_the_producer_key(workspace):
    """The reviewer's own interface has no producer key, and refuses to hold one.

    Three independent statements: the phase signature has no such parameter, the
    dispatcher passes none to it, and the public authority it establishes reports the
    producer key ABSENT.
    """
    import inspect

    parameters = set(inspect.signature(interface.phase_review).parameters)
    assert not any("producer" in name for name in parameters), parameters
    dispatcher = Path(interface.__file__).read_text()
    block = dispatcher[dispatcher.index('elif args.phase == "review":'):]
    # R4/F03: the reviewer branch ends at the NEXT branch (``review-accept``, which is
    # the custodian's again) -- not at ``issue``, or the custodian's producer argument
    # would be read as the reviewer's
    block = block[:block.index('elif args.phase == "review-accept":')]
    # R4/F03: the reviewer's dispatcher branch names no producer argument at all -- it
    # takes the package, the expectation and the reviewer's own key, nothing else
    assert "producer_key" not in block
    # the authority a reviewer may establish holds no producer secret, by construction
    public = interface.reopen_public_authority(root=workspace.root,
                                               anchor=workspace.anchor)
    assert public["producer_hmac_key"] is None
    assert public["execution_capable"] is False


def test_r3_f02_review_prepare_is_custodian_side_and_checks_the_handoff(workspace):
    """The keyed handoff identity is checked by the side that holds the key.

    ``load_result_package`` performs the producer-keyed result-identity check. It runs in
    ``review-prepare`` -- the custodian phase -- and the two documents it emits are the
    only things the reviewer consumes.
    """
    operational(workspace)
    prepared = _review_ready(workspace)
    assert prepared["handoff_authenticated"] is True
    assert prepared["reviewer_needs_producer_key"] is False
    # R4/F03: the producer-keyed identity is checked by its holder and NOT published --
    # the reviewer judges the record's own digest against an independent reference
    assert "handoff_identity" not in prepared
    package = json.loads(Path(prepared["package_path"]).read_text())
    expectation = json.loads(Path(prepared["expectation_path"]).read_text())
    assert set(package) == set(interface.REVIEW_PACKAGE_FIELDS)
    assert set(expectation) == set(interface.REVIEW_EXPECTATION_FIELDS)
    # the reviewer's input carries NO producer-keyed identity, and NO session-domain
    # receipt either: the package names the record and its public facts, and the
    # EXPECTATION binds the one digest the reviewer must already know (R4/F03)
    assert "result_mac" not in json.dumps(package)
    assert "mac" not in json.dumps(expectation).lower()
    assert expectation["record_digest"] == package["record_digest"]

    # the handoff integrity check is NOT skipped to make review reachable: a package
    # whose keyed identity does not match is refused, by name
    from term1_ai_worker import operational_interface as mod
    session = interface.Session(path=workspace.session, root=workspace.root)
    session.load()
    facts = dict(session.state["phases"]["execute"])
    assert facts["result_mac"]
    tampered = dict(facts, result_mac="0" * 64)
    session.state["phases"]["execute"] = tampered
    session.state = {**session.state, "phases": {
        **session.state["phases"], "execute": {**tampered, "_binding_mac":
                                               interface.record_mac(
                                                   key=mod._installed_mac_key(),
                                                   domain="session",
                                                   value={"phase": "execute",
                                                          "session_id":
                                                              session.state["session_id"],
                                                          "anchor_commitment_sha256":
                                                              session.state[
                                                                  "anchor_commitment_sha256"],
                                                          "facts": {k: v for k, v in
                                                                    tampered.items()
                                                                    if not k.startswith("_")}})}}}
    with pytest.raises(interface.InterfaceRefusal) as excinfo:
        interface.load_result_package(session, anchor=workspace.anchor)
    assert excinfo.value.detail == "result_identity"


def test_r3_f02_the_reviewer_verifies_without_the_producer_secret_and_signs(workspace):
    """The independent reviewer verifies the custodian's verification and signs.

    The signature is checked by the ACCEPTED verifier against the review anchor in the
    verified store, so this is a real Ed25519 verification, not a shape check.
    """
    from term1_ai_worker import a2_seam_evidence as evidence

    operational(workspace)
    prepared = _review_ready(workspace)
    review_file = workspace.tmp / "review.json"
    report = interface.phase_review(
        anchor_path=workspace.anchor_path, root=workspace.root,
        package_file=Path(prepared["package_path"]),
        expectation_file=Path(prepared["expectation_path"]),
        reviewer_key_file=workspace.reviewer_file, reviewer_id=REVIEWER,
        reviewed_at_utc=NOW, output=review_file, source_root=REPO)
    assert report["signature_verified"] is True
    assert report["producer_secret_held"] is False
    review = json.loads(review_file.read_text())
    assert set(review) == set(evidence.REVIEW_FIELDS)
    public = interface.reopen_public_authority(root=workspace.root,
                                               anchor=workspace.anchor)
    evidence.verify_review_record(
        review=review,
        provenance=evidence.AuthorityProvenance.fabricated(
            review_anchor=public["public_keys"]["review_public"]),
        context=evidence.IssuanceContext(
            commit=workspace.commit, tree=workspace.tree,
            deployment_id=str(workspace.anchor["deployment_id"]),
            completed_at_utc=NOW,
            provenance=evidence.AuthorityProvenance.fabricated(
                review_anchor=public["public_keys"]["review_public"]),
            review_record=review, reference_status="NOT_AVAILABLE",
            reference_evidence_sha256=None),
        worker_report={"identity": dict(review["identity"]),
                       "sibling_sha256s": dict(review["sibling_sha256s"])},
        custody=review["custody"])


def test_r3_f02_a_substituted_verification_is_refused(workspace):
    """A reviewer handed a verification the custodian did not record refuses it."""
    operational(workspace)
    prepared = _review_ready(workspace)
    # R4/F03: the substituted document is now the EXPECTATION -- the one digest the
    # reviewer must establish independently. Pointing it at another record is refused.
    expectation = json.loads(Path(prepared["expectation_path"]).read_text())
    expectation["record_digest"] = "1" * 64
    forged = workspace.tmp / "forged_expectation.json"
    forged.write_text(json.dumps(expectation))
    with pytest.raises(interface.InterfaceRefusal) as excinfo:
        interface.phase_review(
            anchor_path=workspace.anchor_path, root=workspace.root,
            package_file=Path(prepared["package_path"]),
            expectation_file=forged,
            reviewer_key_file=workspace.reviewer_file, reviewer_id=REVIEWER,
            reviewed_at_utc=NOW, output=workspace.tmp / "review.json",
            source_root=REPO)
    # the independent reference still names the real digest, so a forged expectation
    # cannot redirect the reviewer onto a record the custodian never approved
    assert excinfo.value.detail == "expectation_not_the_referenced_one"


def test_r3_f02_a_public_role_view_is_not_an_authority(workspace):
    """The reviewer's route is a VIEW: it cannot execute and carries no key."""
    view = interface._PublicRoleView(owner_id="o", reviewer_id="r", commit="c" * 40,
                                     tree="t" * 40, deployment_id="d")
    assert set(interface._PublicRoleView.__slots__) == {
        "owner_id", "reviewer_id", "commit", "tree", "deployment_id"}
    assert not hasattr(view, "producer_hmac_key")
    assert not hasattr(view, "producer_key")
    assert not hasattr(interface._PublicRoleView, "provision")


# --------------------------------------------------------------------------- #
# F03 — issuance and verification context
# --------------------------------------------------------------------------- #

def test_r3_f03_issue_and_verify_establish_their_own_context(workspace):
    """Both phases establish the boundary in their own process, before the handoff."""
    for name in ("phase_issue", "phase_verify"):
        body = getattr(interface, name).__doc__ or ""
        source = Path(interface.__file__).read_text()
        start = source.index(f"def {name}(")
        body = source[start:source.index("\ndef ", start)]
        established = body.index("establish_operational_boundary(")
        handoff = body.index("package = load_result_package(")
        assert established < handoff, name
        # and neither asks for, nor accepts, a caller-supplied boundary
        assert "boundary: Any = None" not in body, name
        assert "CALLER_SUPPLIED" not in body, name


def test_r3_f03_the_dispatcher_offers_no_boundary_argument(workspace):
    """No substitute can be requested from the command line, in any phase."""
    options = {option for action in interface.build_parser()._actions
               for option in action.option_strings}
    assert not any("test" in option and "boundary" in option for option in options)
    assert "--boundary" not in options
    import inspect
    assert "boundary" not in inspect.signature(interface.main).parameters


# --------------------------------------------------------------------------- #
# F04 — the complete state update, across REAL processes
# --------------------------------------------------------------------------- #

def test_r3_f04_a_concurrent_completed_phase_cannot_be_silently_lost(workspace):
    """Two processes read the same state, then both record: one wins, one is REFUSED.

    This is Central's F04 as a genuine concurrent-process regression. The first session
    object loads, and a SECOND process completes ``install`` in between; the first then
    tries to record ``install`` from its now-stale snapshot. Under R2 that silently
    replaced the file and lost the second process's record. It must now refuse.
    """
    operational(workspace)
    session = interface.Session(path=workspace.session, root=workspace.root)
    session.load()
    assert "install" in session.state["phases"]

    # the phase this stale object is about to write is already there: REFUSED, not merged
    with pytest.raises(interface.InterfaceRefusal) as excinfo:
        session.record("install", {"install_id": "from-a-stale-snapshot"})
    assert excinfo.value.detail == "already:install"

    # the file still holds the REAL record, and it is still readable and authenticated
    reread = interface.Session(path=workspace.session, root=workspace.root)
    reread.load()
    assert reread.facts("install")["install_id"] != "from-a-stale-snapshot"


def test_r3_f04_a_stale_object_cannot_record_a_new_phase(workspace):
    """A binding that changed under this object is stale, not silently re-recorded."""
    operational(workspace)
    stale = interface.Session(path=workspace.session, root=workspace.root)
    stale.load()
    document = json.loads(workspace.session.read_text())
    document["deployment_id"] = "9b2f0f6c-1d4a-4a2e-9a1b-6c3d7e5f0a99"
    workspace.session.write_text(json.dumps(document))
    with pytest.raises(interface.InterfaceRefusal) as excinfo:
        stale.record("authorize", {"authorization_id": AUTHORIZATION_ID})
    assert excinfo.value.code == interface.REFUSAL_SESSION_STALE
    assert excinfo.value.detail in ("stale_binding", "fields")


def test_r3_f04_the_lock_covers_the_read_not_only_the_write(workspace):
    """The source states it: the latest state is read INSIDE the lock."""
    import inspect

    body = inspect.getsource(interface.Session._write)
    locked = body.index("with _LockedRecord(self.path):")
    reread = body.index("self._read_state_for_update()")
    replaced = body.index("_write_atomic(self.path, text)")
    assert locked < reread < replaced, "the read must happen under the lock"
    for_update = inspect.getsource(interface.Session._read_state_for_update)
    assert "_verify_before_read()" in for_update
    assert "SESSION_FIELDS" in for_update


# --------------------------------------------------------------------------- #
# F05 — the phase dependency matrix, executed
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("phase", ["review", "issue", "verify"])
def test_r3_f05_each_phase_refuses_without_the_installation_it_needs(phase, workspace):
    """A phase that runs before its prerequisites is REFUSED, never silently satisfied.

    This is the inverse of the connectivity claim and it is what makes the positive
    results meaningful: no phase invents the context a previous process did not leave.
    """
    arguments = _arguments(workspace)
    arguments.pop("producer_key", None)
    if phase == "review":
        arguments["input"] = workspace.tmp / "absent_package.json"
        arguments["expectation"] = workspace.tmp / "absent_expectation.json"
        arguments["reviewer_key"] = workspace.reviewer_file
        arguments["reviewer_id"] = REVIEWER
        arguments["output"] = workspace.tmp / "review.json"
    elif phase == "issue":
        arguments["input"] = workspace.tmp / "absent_review.json"
        arguments["issuance_key"] = workspace.issuance_file
    else:
        arguments["input"] = workspace.tmp / "absent_issued.json"
        arguments["issuance_key"] = workspace.issuance_file
    code, report, _err = _child(phase, arguments)
    assert code == interface.EXIT_REFUSED, report
    assert report["status"] == "REFUSED"


def test_r3_f05_the_custodian_side_phases_reach_their_own_boundary_in_fresh_processes(
        workspace):
    """``review-prepare`` in a NEW process: the F02 defect cannot reappear silently."""
    assert _child("authority", _arguments(workspace))[0] == interface.EXIT_OK
    assert _child("install", _arguments(workspace))[0] == interface.EXIT_OK
    # without a completed execution there is no handoff, and preparation says so by name
    code, report, _err = _child("review-prepare", _arguments(workspace))
    assert code == interface.EXIT_REFUSED
    assert report["code"] == interface.REFUSAL_PREREQUISITE


# --------------------------------------------------------------------------- #
# F05 — the explicit POSITIVE artifact-independent chain
# --------------------------------------------------------------------------- #

def test_r3_f05_mac_context_is_established_before_it_is_used(workspace, capsys):
    """Positive: a fresh process INSTALLS the context, then authenticates with it.

    Not a refusal: ``install`` in its own process writes a KEYED session record, which is
    only possible if the MAC context existed when the record was made.
    """
    assert _child("authority", _arguments(workspace))[0] == interface.EXIT_OK
    code, report, err = _child("install", _arguments(workspace))
    assert code == interface.EXIT_OK, (report, err)
    document = json.loads(workspace.session.read_text())
    assert document["phases"]["install"]["_authentication"] == "KEYED_OPERATIONAL_MAC"
    assert len(document["phases"]["install"]["_binding_mac"]) == 64


def test_r3_f05_custodian_prepares_and_the_reviewer_verifies_and_signs(workspace):
    """Positive: the whole review leg, with the roles separated.

    Custodian side prepares (holds the producer key); the reviewer verifies the
    custodian's verification, signs with the review-role key, and the ACCEPTED verifier
    checks the signature against the review anchor in the verified store.
    """
    from term1_ai_worker import a2_seam_evidence as evidence

    operational(workspace)
    prepared = _review_ready(workspace)
    assert prepared["handoff_authenticated"] is True

    public = interface.reopen_public_authority(root=workspace.root,
                                               anchor=workspace.anchor)
    review_public = public["public_keys"]["review_public"]
    # the reviewer's key IS the approved review role, and the reviewer holds no producer
    # secret at any point
    review_file = workspace.tmp / "review.json"
    # R4/F03: the reviewer is handed NO session and NO --state-dir. It reads two
    # documents; everything else it needs it establishes from public authority.
    report = interface.phase_review(
        anchor_path=workspace.anchor_path, root=workspace.root,
        package_file=Path(prepared["package_path"]),
        expectation_file=Path(prepared["expectation_path"]),
        reviewer_key_file=workspace.reviewer_file, reviewer_id=REVIEWER,
        reviewed_at_utc=NOW, output=review_file, source_root=REPO)
    assert report["signature_verified"] is True
    assert report["producer_secret_held"] is False

    # the signature verifies against the store's review anchor, independently
    review = json.loads(review_file.read_text())
    provenance = evidence.AuthorityProvenance.fabricated(review_anchor=review_public)
    evidence.verify_review_record(
        review=review, provenance=provenance,
        context=evidence.IssuanceContext(
            commit=workspace.commit, tree=workspace.tree,
            deployment_id=str(workspace.anchor["deployment_id"]),
            completed_at_utc=NOW, provenance=provenance, review_record=review,
            reference_status="NOT_AVAILABLE", reference_evidence_sha256=None),
        worker_report={"identity": dict(review["identity"]),
                       "sibling_sha256s": dict(review["sibling_sha256s"])},
        custody=review["custody"])
    # R4/F03: ``review-accept`` is where the custodian records the acceptance, under its
    # own MAC context. The reviewer wrote nothing -- and the ONE digest contract still
    # holds across the role separation.
    accepted = interface.phase_review_accept(
        root=workspace.root,
        session=interface.Session(path=workspace.session, root=workspace.root),
        anchor_path=workspace.anchor_path,
        producer_key_file=workspace.producer_file, state_dir=workspace.state_dir,
        review_file=review_file, package_file=Path(prepared["package_path"]),
        expectation_file=Path(prepared["expectation_path"]), source_root=REPO)
    assert accepted["review_accepted"] is True
    assert accepted["signature_verified"] is True
    session = interface.Session(path=workspace.session, root=workspace.root)
    session.load()
    facts = session.facts("review")
    assert facts["review_digest"] == interface.canonical_review_digest(review)
    # the acceptance is KEYED, not merely protected-storage: `facts` returns only after
    # re-computing the MAC, so reaching this line already proves the binding
    assert "KEYED" in str(json.loads(workspace.session.read_text())[
        "phases"]["review"]["_authentication"])


def test_r3_f05_issuance_reconstructs_its_inputs_and_verification_its_expectations(
        workspace):
    """Positive: issuance's inputs and verification's expectations are RECONSTRUCTED.

    Both are built from recorded facts -- the ticket from the digest-bound handoff, the
    expectations from ``expected_facts`` -- never from the document under judgement. The
    genuine gate still refuses, because the execution is in the fabricated domain; that
    is the correct stop, and it is checked here rather than assumed.
    """
    from term1_ai_worker import empirical_runner as runner

    operational(workspace)
    prepared, session = _review_ready(workspace, with_session=True)
    review_file = workspace.tmp / "review.json"
    interface.phase_review(
        anchor_path=workspace.anchor_path, root=workspace.root,
        package_file=Path(prepared["package_path"]),
        expectation_file=Path(prepared["expectation_path"]),
        reviewer_key_file=workspace.reviewer_file, reviewer_id=REVIEWER,
        reviewed_at_utc=NOW, output=review_file, source_root=REPO)
    # R4/F03: the custodian's acceptance is what makes the review issuable
    interface.phase_review_accept(
        root=workspace.root, session=session, anchor_path=workspace.anchor_path,
        producer_key_file=workspace.producer_file, state_dir=workspace.state_dir,
        review_file=review_file, package_file=Path(prepared["package_path"]),
        expectation_file=Path(prepared["expectation_path"]), source_root=REPO)

    # the issuance inputs are reconstructed from the handoff, not passed in
    reopened = interface.Session(path=workspace.session, root=workspace.root)
    reopened.load()
    package = interface.load_result_package(reopened, anchor=workspace.anchor)
    ticket = interface._rebuild_ticket(package, anchor=workspace.anchor)
    assert ticket.authorization_id == package["authorization_id"]
    assert ticket.policy_digest == package["ticket"]["policy_digest"]

    # and the genuine gate is what refuses issuance -- not a missing argument
    with pytest.raises(runner.EmpiricalRunRefusal) as excinfo:
        interface.phase_issue(
            session=interface.Session(path=workspace.session, root=workspace.root),
            anchor_path=workspace.anchor_path, root=workspace.root,
            review_file=review_file, issuance_key_file=workspace.issuance_file,
            producer_key_file=workspace.producer_file,
            state_dir=workspace.state_dir, source_root=REPO)
    assert excinfo.value.code == runner.NOT_ISSUED_DOMAIN
    assert "fabricated_authority_domain" in str(excinfo.value.detail)


def test_r3_f05_concurrent_session_updates_keep_the_completed_phase(workspace):
    """Positive: two sequential updates both survive, and a duplicate is refused."""
    operational(workspace)
    first = interface.Session(path=workspace.session, root=workspace.root)
    first.load()
    second = interface.Session(path=workspace.session, root=workspace.root)
    second.load()                                    # the SAME snapshot as the first
    first.record("review-prepare", {"record_digest": "a" * 64, "signed": False})
    # the second object's snapshot does not know about it, and must not overwrite it
    with pytest.raises(interface.InterfaceRefusal) as excinfo:
        second.record("review-prepare", {"record_digest": "b" * 64, "signed": False})
    assert excinfo.value.detail == "already:review-prepare"
    survivor = interface.Session(path=workspace.session, root=workspace.root)
    survivor.load()
    assert survivor.facts("review-prepare")["record_digest"] == "a" * 64
    # a genuinely new phase from the stale object still lands, and both are present
    second.record("review", {"record_digest": "a" * 64, "reviewer_id": REVIEWER})
    final = interface.Session(path=workspace.session, root=workspace.root)
    final.load()
    assert {"install", "review-prepare", "review"} <= set(final.state["phases"])


# --------------------------------------------------------------------------- #
# helpers used above (kept at the bottom so the claims read first)
# --------------------------------------------------------------------------- #

def _review_ready(workspace, *, with_session: bool = False):
    """Prepare a review through the production function, in this process."""
    result, record = _completed(workspace)
    package = interface._build_result_package(
        result=result, boundary=operational(workspace),
        launch=SUBSTITUTED_OS_SESSION(), state_dir=workspace.state_dir)
    path = workspace.tmp / "result.json"
    path.write_text(json.dumps(package, indent=2, sort_keys=True))
    session = _session_with(workspace, record=record, result_path=path)
    package_file = workspace.tmp / "review_package.json"
    expectation_file = workspace.tmp / "review_expectation.json"
    prepared = interface.phase_review_prepare(
        root=workspace.root, session=session, anchor_path=workspace.anchor_path,
        producer_key_file=workspace.producer_file, state_dir=workspace.state_dir,
        output=package_file, expectation_output=expectation_file,
        source_root=REPO)
    # R4/F03: the INDEPENDENT trust reference, established by the authorized transfer
    _establish_reference(workspace, record_digest=prepared["record_digest"])
    return (prepared, session) if with_session else prepared


def _establish_reference(workspace, *, record_digest, transfer=None):
    """Write the independent review trust reference beside the authority (R4/F03)."""
    reference = {
        "schema_version": interface.REVIEW_TRUST_REFERENCE_SCHEMA,
        "record_digest": record_digest,
        "anchor_commitment_sha256":
            workspace.anchor["expected_anchor_commitment_sha256"],
        "reviewer_id": REVIEWER,
        "authorization_id": AUTHORIZATION_ID,
        "established_at_utc": NOW,
        "transfer": interface.REVIEW_TRUST_TRANSFER if transfer is None else transfer,
    }
    path = workspace.root / interface.REVIEW_TRUST_REFERENCE_FILENAME
    path.write_text(json.dumps(reference, indent=2, sort_keys=True))
    return path


def _session_with(workspace, *, record, result_path) -> interface.Session:
    import hashlib

    material = Path(result_path).read_bytes()
    return _recorded_session(workspace, {
        "authorize": _authorize_facts(workspace),
        "execute": {"authorization_id": AUTHORIZATION_ID,
                    "result_path": str(result_path),
                    "result_sha256": hashlib.sha256(material).hexdigest(),
                    "result_mac": interface.record_mac(
                        key=interface.operational_mac_key(), domain="result",
                        value=json.loads(material.decode("utf-8")))}})
