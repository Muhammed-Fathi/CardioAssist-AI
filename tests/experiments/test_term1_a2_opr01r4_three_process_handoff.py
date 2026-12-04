"""OPR-01-R4/F05 -- the DECISIVE acceptance test: three real processes, three roles.

Central's main gate. Every earlier "role separation" claim was made from one interpreter
calling ``operational()`` and then the reviewer phase in sequence, which cannot establish
that the reviewer lacks the producer secret -- the same process had already installed the
boundary. Here the three roles are three separate interpreters:

1. **custodian-prepare** -- holds the producer key and the session. Re-establishes the
   operational context, authenticates the ACTUAL result, reconciles durable terminal
   state, and emits the review PACKAGE and the review EXPECTATION.
2. **independent reviewer** -- holds its own Ed25519 key and nothing else. It is given no
   session, no state directory and no producer key. It must establish public authority,
   verify the package against the independently authenticated reference, and sign.
3. **custodian-accept** -- re-establishes its own context, re-authenticates the original
   preparation and the completed execution, verifies the returned signature against the
   APPROVED review public key, and only then records the acceptance.

Positive: the whole leg succeeds, and the review the custodian accepts is the review the
reviewer signed over the record the custodian prepared.

Negative: each of Central's eight substitutions is refused, by name, in a real process.

Scope: TEST-ONLY material. The capture is fabricated and the Windows DACL/ancestry seams
are substituted in the children and named in their output. Nothing here claims a native
run, a real artifact, or genuine evidence -- those are ``NOT_AUTHORIZED``.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from term1_ai_worker import a2_seam_evidence as evidence
from term1_ai_worker import operational_interface as interface
from tests.experiments.test_term1_a2_opr01r1_connected_owner_cli import (
    AUTHORIZATION_ID, NOW, REPO, REVIEWER, SUBSTITUTED_OS_SESSION,
    _authorize_facts, _completed, _recorded_session, operational,
    workspace as _r1_workspace)

workspace = _r1_workspace

#: Every child gets its own environment; only the reviewer probe needs root+anchor, and
#: NO child is ever given the producer key through the environment.
def _child(role: str, request: dict, *, timeout: int = 300) -> tuple[int, dict]:
    request = {name: (str(value) if isinstance(value, Path) else value)
               for name, value in request.items()}
    environment = dict(os.environ)
    environment["OPR_R4_ROOT"] = str(request.get("root", ""))
    environment["OPR_R4_ANCHOR"] = str(request.get("anchor", ""))
    environment.pop("OPR_R4_PRODUCER_KEY", None)
    completed = subprocess.run(
        [sys.executable, "-m", "tests.experiments._opr_r4_child", role,
         json.dumps(request)],
        capture_output=True, text=True, timeout=timeout, cwd=str(REPO),
        env=environment)
    text = completed.stdout.strip()
    payload = json.loads(text.splitlines()[-1]) if text else {}
    return completed.returncode, payload


# --------------------------------------------------------------------------- #
# custodian side: a REAL preparation, in a separate process
# --------------------------------------------------------------------------- #

def _custodian_prepare(workspace, *, result_path: Path) -> dict:
    """Run ``review-prepare`` as its own process and assert it actually prepared."""
    package_file = workspace.tmp / "review_package.json"
    expectation_file = workspace.tmp / "review_expectation.json"
    code, outcome = _child("custodian-prepare", {
        "root": workspace.root, "anchor": workspace.anchor_path,
        "session": workspace.session, "producer_key": workspace.producer_file,
        "state_dir": workspace.state_dir,
        "package": package_file, "expectation": expectation_file,
        "source_root": REPO})
    assert code == 0, outcome
    assert outcome["status"] == "OK", outcome
    report = outcome["report"]
    assert report["handoff_authenticated"] is True
    assert report["reviewer_needs_producer_key"] is False
    return {"report": report, "package": package_file,
            "expectation": expectation_file, "pid": outcome["pid"]}


def _establish_reference(workspace, *, digest: str, transfer: str | None = None,
                         reviewer_id: str = REVIEWER,
                         authorization_id: str = AUTHORIZATION_ID) -> Path:
    """The authorized transfer of the independent review trust reference."""
    reference = {
        "schema_version": interface.REVIEW_TRUST_REFERENCE_SCHEMA,
        "record_digest": digest,
        "anchor_commitment_sha256":
            workspace.anchor["expected_anchor_commitment_sha256"],
        "reviewer_id": reviewer_id,
        "authorization_id": authorization_id,
        "established_at_utc": NOW,
        "transfer": interface.REVIEW_TRUST_TRANSFER if transfer is None else transfer,
    }
    path = workspace.root / interface.REVIEW_TRUST_REFERENCE_FILENAME
    path.write_text(json.dumps(reference, indent=2, sort_keys=True))
    return path


def _prepared_run(workspace) -> dict:
    """A completed execution plus the custodian's real preparation, as three processes."""
    result, record = _completed(workspace)
    result_package = interface._build_result_package(
        result=result, boundary=operational(workspace),
        launch=SUBSTITUTED_OS_SESSION(), state_dir=workspace.state_dir)
    result_path = workspace.tmp / "result.json"
    result_path.write_text(json.dumps(result_package, indent=2, sort_keys=True))
    _recorded_session(workspace, _execution_facts(workspace, result_path))
    prepared = _custodian_prepare(workspace, result_path=result_path)
    _establish_reference(workspace, digest=prepared["report"]["record_digest"])
    return {"record": record, "result_path": result_path, **prepared}


def _execution_facts(workspace, result_path: Path) -> dict:
    import hashlib

    material = Path(result_path).read_bytes()
    return {
        "authorize": _authorize_facts(workspace),
        "execute": {"authorization_id": AUTHORIZATION_ID,
                    "result_path": str(result_path),
                    "result_sha256": hashlib.sha256(material).hexdigest(),
                    "result_mac": interface.record_mac(
                        key=interface.operational_mac_key(), domain="result",
                        value=json.loads(material.decode("utf-8")))}}


def _review_in_its_own_process(workspace, prepared, *, reviewer_key=None,
                               package=None, expectation=None) -> tuple[int, dict]:
    return _child("reviewer", {
        "root": workspace.root, "anchor": workspace.anchor_path,
        "package": package or prepared["package"],
        "expectation": expectation or prepared["expectation"],
        "reviewer_key": reviewer_key or workspace.reviewer_file,
        "reviewer_id": REVIEWER, "now_utc": NOW,
        "output": workspace.tmp / "review.json", "source_root": REPO})


def _accept_in_its_own_process(workspace, prepared, *, review: Path | None = None,
                               package=None, expectation=None) -> tuple[int, dict]:
    return _child("custodian-accept", {
        "root": workspace.root, "anchor": workspace.anchor_path,
        "session": workspace.session, "producer_key": workspace.producer_file,
        "state_dir": workspace.state_dir,
        "review": review or workspace.tmp / "review.json",
        "package": package or prepared["package"],
        "expectation": expectation or prepared["expectation"],
        "source_root": REPO})


# --------------------------------------------------------------------------- #
# F05 POSITIVE -- the whole leg, across three processes
# --------------------------------------------------------------------------- #

def test_r4_f05_three_processes_complete_the_authenticated_review_handoff(workspace):
    """THE gate: prepare (custodian) -> review (independent) -> accept (custodian).

    Not one interpreter touches two roles. The reviewer's process is measured to have no
    boundary and no producer key, and its review is still verified by the custodian's
    process against the APPROVED public key and recorded under the custodian MAC.
    """
    result, record = _completed(workspace)
    result_package = interface._build_result_package(
        result=result, boundary=operational(workspace),
        launch=SUBSTITUTED_OS_SESSION(), state_dir=workspace.state_dir)
    result_path = workspace.tmp / "result.json"
    result_path.write_text(json.dumps(result_package, indent=2, sort_keys=True))
    _recorded_session(workspace, _execution_facts(workspace, result_path))

    # ---- process 1: the custodian prepares ------------------------------- #
    prepared = _custodian_prepare(workspace, result_path=result_path)
    digest = prepared["report"]["record_digest"]
    _establish_reference(workspace, digest=digest)
    package = json.loads(Path(prepared["package"]).read_text())
    assert set(package) == set(interface.REVIEW_PACKAGE_FIELDS)
    assert package["record_digest"] == digest
    # the reviewed record is the one the custodian prepared -- its own bytes, re-hashed
    assert interface._sha256(dict(package["record"])) == digest
    assert digest == interface._sha256(record)

    # ---- process 2: the independent reviewer ----------------------------- #
    code, outcome = _review_in_its_own_process(workspace, prepared)
    assert code == 0, outcome
    assert outcome["status"] == "OK", outcome
    access = outcome["producer_secret_access"]
    # MEASURED, in the reviewer's own interpreter: no boundary, no producer secret, and
    # public authority nevertheless reachable
    assert access["boundary_installed"] is False, access
    assert access["operational_mac_key_obtained"] is False, access
    assert access["producer_key_path_env_present"] is False, access
    assert access["public_authority"] == "OK", access
    assert access["producer_hmac_key_absent"] is True, access
    assert access["approval_is_protected"] is True, access
    report = outcome["report"]
    assert report["signature_verified"] is True
    assert report["record_digest"] == digest
    assert report["producer_secret_held"] is False

    # ---- the signature is a REAL Ed25519 signature over the record -------- #
    review = json.loads(Path(report["path"]).read_text())
    assert set(review) == set(evidence.REVIEW_FIELDS)
    assert review["record_digest"] == digest
    public = interface.reopen_public_authority(root=workspace.root,
                                               anchor=workspace.anchor)
    review_public = public["public_keys"]["review_public"]
    provenance = evidence.AuthorityProvenance.fabricated(review_anchor=review_public)
    evidence.verify_review_record(
        review=review, provenance=provenance,
        context=evidence.IssuanceContext(
            commit=workspace.commit, tree=workspace.tree,
            deployment_id=str(workspace.anchor["deployment_id"]),
            completed_at_utc=NOW, provenance=provenance, review_record=review,
            reference_status=package["reference_status"],
            reference_evidence_sha256=package["reference_evidence_sha256"]),
        worker_report={"identity": dict(review["identity"]),
                       "sibling_sha256s": dict(review["sibling_sha256s"])},
        custody=review["custody"])

    # ---- process 3: the custodian accepts -------------------------------- #
    code, accepted = _accept_in_its_own_process(workspace, prepared)
    assert code == 0, accepted
    assert accepted["status"] == "OK", accepted
    assert accepted["report"]["signature_verified"] is True
    assert accepted["report"]["review_accepted"] is True
    assert accepted["report"]["record_digest"] == digest

    # ---- identity continuity, and the acceptance is under the CUSTODIAN's MAC --- #
    session = interface.Session(path=workspace.session, root=workspace.root)
    session.load()
    facts = session.facts("review")
    assert facts["record_digest"] == digest
    assert facts["review_digest"] == interface.canonical_review_digest(review)
    assert facts["verified_against"] == "APPROVED_REVIEW_PUBLIC_KEY"
    assert facts["accepted_by"] == "CUSTODIAN"
    # three processes, three pids: this is process separation, not a report field
    assert len({prepared["pid"], outcome["pid"], accepted["pid"]}) == 3


def test_r4_f05_the_reviewer_process_has_no_write_access_to_the_custodian_session(workspace):
    """The reviewer's own process is given no session and no state dir -- by argument.

    Central: the reviewer must need no write access to the custodian's MAC-authenticated
    session. Here that is a property of the invocation: the reviewer's request carries no
    ``session`` and no ``state_dir`` key at all, and the session file is unchanged across
    the reviewer's run.
    """
    prepared = _prepared_run(workspace)
    before = Path(workspace.session).read_bytes()
    code, outcome = _review_in_its_own_process(workspace, prepared)
    assert code == 0, outcome
    after = Path(workspace.session).read_bytes()
    assert before == after, "the reviewer wrote the custodian session"
    # and the phase itself takes neither: a signature that cannot hold them
    import inspect

    parameters = set(inspect.signature(interface.phase_review).parameters)
    assert not parameters & {"session", "state_dir", "producer_key_file"}, parameters


# --------------------------------------------------------------------------- #
# F05 NEGATIVE -- each substitution is refused, in a real process
# --------------------------------------------------------------------------- #

def test_r5_f03_a_burned_run_cannot_be_prepared_for_review(workspace):
    """R5/F03 (Central): agreement is not disposition.

    A run whose durable ledger and handoff BOTH say ``BURNED`` agree perfectly, and R4
    would have prepared a review request for it. The custodian now requires the mandatory
    disposition -- COMMITTED, recorded EXECUTED, CONSUMED, no longer RESERVED -- so a
    burned run is refused by name and no package is written for it.
    """
    result, record = _completed(workspace, decision="BURNED", executed=False)
    result_package = interface._build_result_package(
        result=result, boundary=operational(workspace),
        launch=SUBSTITUTED_OS_SESSION(), state_dir=workspace.state_dir)
    result_path = workspace.tmp / "burned.json"
    result_path.write_text(json.dumps(result_package, indent=2, sort_keys=True))
    _recorded_session(workspace, _execution_facts(workspace, result_path))

    package_file = workspace.tmp / "burned_package.json"
    expectation_file = workspace.tmp / "burned_expectation.json"
    code, outcome = _child("custodian-prepare", {
        "root": workspace.root, "anchor": workspace.anchor_path,
        "session": workspace.session, "producer_key": workspace.producer_file,
        "state_dir": workspace.state_dir,
        "package": package_file, "expectation": expectation_file,
        "source_root": REPO})
    assert code == 1 and outcome["status"] == "REFUSED", outcome
    assert outcome["detail"] in ("completion_decision_not_committed",
                                 "completion_decision_disagreement"), outcome
    assert not package_file.exists(), "a review package was written for a burned run"


def test_r5_f03_a_committed_run_reports_the_disposition_it_required(workspace):
    """The positive direction, stated as a fact the preparation reports."""
    prepared = _prepared_run(workspace)
    assert prepared["report"]["terminal_disposition"] == "COMMITTED_EXECUTED_CONSUMED"
    assert prepared["report"]["terminal_state_reconciled"] is True


def test_r4_f05_a_substituted_request_package_is_refused(workspace):
    """A package the custodian did not produce is refused by the reviewer."""
    prepared = _prepared_run(workspace)
    package = json.loads(Path(prepared["package"]).read_text())
    package["record"]["completed_at_utc"] = "2026-12-02T23:59:59Z"
    forged = workspace.tmp / "substituted_package.json"
    forged.write_text(json.dumps(package))
    code, outcome = _review_in_its_own_process(workspace, prepared, package=forged)
    assert code == 1 and outcome["status"] == "REFUSED", outcome
    # the record no longer hashes to the digest the reference names
    assert outcome["detail"] in ("record_not_the_referenced_one",
                                 "expectation_not_the_referenced_one",
                                 "record_digest_disagreement"), outcome


def test_r4_f05_a_substituted_expected_digest_is_refused(workspace):
    """An expectation pointing at another record is refused: it is not the reference."""
    prepared = _prepared_run(workspace)
    expectation = json.loads(Path(prepared["expectation"]).read_text())
    expectation["record_digest"] = "0" * 64
    forged = workspace.tmp / "substituted_expectation.json"
    forged.write_text(json.dumps(expectation))
    code, outcome = _review_in_its_own_process(workspace, prepared, expectation=forged)
    assert code == 1 and outcome["status"] == "REFUSED", outcome
    assert outcome["detail"] == "expectation_not_the_referenced_one", outcome


def test_r4_f05_a_changed_record_is_refused(workspace):
    """The record is re-hashed by the reviewer; an edited one cannot sign."""
    prepared = _prepared_run(workspace)
    package = json.loads(Path(prepared["package"]).read_text())
    package["record"]["identity"] = dict(package["record"]["identity"],
                                         image_path_sha256="e" * 64)
    forged = workspace.tmp / "changed_record.json"
    forged.write_text(json.dumps(package))
    code, outcome = _review_in_its_own_process(workspace, prepared, package=forged)
    assert code == 1 and outcome["status"] == "REFUSED", outcome
    assert outcome["detail"] in ("record_not_the_referenced_one",
                                 "record_digest_disagreement"), outcome


def test_r4_f05_a_wrong_reviewer_key_is_refused(workspace):
    """A key that is not the approved review role cannot sign as it."""
    prepared = _prepared_run(workspace)
    code, outcome = _review_in_its_own_process(workspace, prepared,
                                               reviewer_key=workspace.wrong_reviewer_file)
    assert code == 1 and outcome["status"] == "REFUSED", outcome
    assert outcome["detail"] == "reviewer_key_not_the_role_key", outcome


def test_r4_f05_a_foreign_authorization_is_refused(workspace):
    """A review prepared under another authorization is refused at acceptance."""
    prepared = _prepared_run(workspace)
    _establish_reference(workspace, digest=prepared["report"]["record_digest"],
                         authorization_id="some-other-authorization")
    package = json.loads(Path(prepared["package"]).read_text())
    assert package["authorization_id"] != "some-other-authorization"
    code, outcome = _review_in_its_own_process(workspace, prepared)
    # the reference and the package disagree about the authorization: either side may
    # refuse, and both are the same property (the documents must agree with the reference)
    assert code == 1 and outcome["status"] == "REFUSED", outcome
    assert "authorization" in outcome["detail"], outcome


def test_r4_f05_a_foreign_deployment_package_is_refused(workspace):
    """A package naming another deployment is refused against the trust anchor."""
    prepared = _prepared_run(workspace)
    package = json.loads(Path(prepared["package"]).read_text())
    package["deployment_id"] = "another-deployment"
    forged = workspace.tmp / "foreign_deployment.json"
    forged.write_text(json.dumps(package))
    code, outcome = _review_in_its_own_process(workspace, prepared, package=forged)
    assert code == 1 and outcome["status"] == "REFUSED", outcome
    assert outcome["detail"] == "package_deployment_id", outcome


def test_r4_f05_fabricated_evidence_is_refused(workspace):
    """Evidence that is technical-only is refused; the reviewer signs nothing."""
    result, record = _completed(workspace)
    result["intermediate_record"] = dict(result["intermediate_record"],
                                         qualification="OFF_PIN_TECHNICAL_ONLY")
    result_package = interface._build_result_package(
        result=result, boundary=operational(workspace),
        launch=SUBSTITUTED_OS_SESSION(), state_dir=workspace.state_dir)
    result_path = workspace.tmp / "technical.json"
    result_path.write_text(json.dumps(result_package, indent=2, sort_keys=True))
    _recorded_session(workspace, _execution_facts(workspace, result_path))
    prepared = _custodian_prepare(workspace, result_path=result_path)
    _establish_reference(workspace, digest=prepared["report"]["record_digest"])
    code, outcome = _review_in_its_own_process(workspace, prepared)
    assert code == 1 and outcome["status"] == "REFUSED", outcome
    assert outcome["code"] == "NOT_ISSUABLE_TECHNICAL_ONLY", outcome
    assert not (workspace.tmp / "review.json").exists() or \
        json.loads((workspace.tmp / "review.json").read_text()).get("record_digest") \
        != prepared["report"]["record_digest"]


def test_r4_f05_a_missing_authenticated_transfer_reference_is_refused(workspace):
    """With no independent reference the reviewer refuses rather than trusting the package.

    This is the R2/R3 defect Central named: a digest bundled with the document it judges
    is not a reference. Absent is refused, and a reference naming an unauthorized
    transfer route is refused too -- so an ad-hoc copy cannot stand in for the transfer.
    """
    result, record = _completed(workspace)
    result_package = interface._build_result_package(
        result=result, boundary=operational(workspace),
        launch=SUBSTITUTED_OS_SESSION(), state_dir=workspace.state_dir)
    result_path = workspace.tmp / "result.json"
    result_path.write_text(json.dumps(result_package, indent=2, sort_keys=True))
    _recorded_session(workspace, _execution_facts(workspace, result_path))
    prepared = _custodian_prepare(workspace, result_path=result_path)

    # (a) no reference at all
    reference = workspace.root / interface.REVIEW_TRUST_REFERENCE_FILENAME
    assert not reference.exists()
    code, outcome = _review_in_its_own_process(workspace, prepared)
    assert code == 1 and outcome["status"] == "REFUSED", outcome
    assert outcome["detail"] == "review_trust_reference_absent", outcome

    # (b) a reference that does not name the authorized transfer
    _establish_reference(workspace, digest=prepared["report"]["record_digest"],
                         transfer="COPIED_BY_HAND")
    code, outcome = _review_in_its_own_process(workspace, prepared)
    assert code == 1 and outcome["status"] == "REFUSED", outcome
    assert outcome["detail"] == "reference_transfer", outcome


def test_r4_f05_a_tampered_review_cannot_be_accepted_by_the_custodian(workspace):
    """The custodian's acceptance is a real signature check, not a shape check.

    A review whose signed field was edited after signing is refused at acceptance, and
    nothing is recorded -- the reviewer's process is not trusted to have behaved.
    """
    prepared = _prepared_run(workspace)
    code, outcome = _review_in_its_own_process(workspace, prepared)
    assert code == 0, outcome
    review_path = Path(outcome["report"]["path"])
    review = json.loads(review_path.read_text())
    review["reviewed_at_utc"] = "2026-12-02T23:59:59Z"
    review_path.write_text(json.dumps(review))
    code, accepted = _accept_in_its_own_process(workspace, prepared, review=review_path)
    assert code == 1 and accepted["status"] == "REFUSED", accepted
    assert not (accepted["detail"] == "" and accepted["code"] == ""), accepted
    session = interface.Session(path=workspace.session, root=workspace.root)
    session.load()
    assert not session.has("review"), "a refused review was recorded anyway"
