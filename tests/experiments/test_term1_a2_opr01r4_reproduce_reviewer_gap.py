"""OPR-01-R4/F01 — reproduce the reviewer authentication contradiction FIRST.

Central's finding: the independent reviewer calls ``session.facts("review-prepare")``,
which authenticates with ``operational_mac_key()`` -- the producer HMAC key of the
boundary installed in that process. A genuinely independent reviewer has neither.

This module is written to FAIL against R3. It must keep failing (for the right reason)
until the reviewer contract no longer needs the producer secret, and it must then pass
with the defect *absent* rather than merely masked.

The reviewer is started as a real separate interpreter with no producer key path in its
arguments and no boundary installed. The child measures what it can actually reach.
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


def _child(role: str, request: dict, *, timeout: int = 300) -> tuple[int, dict]:
    request = {name: (str(value) if isinstance(value, Path) else value)
               for name, value in request.items()}
    import os

    environment = dict(os.environ)
    # the reviewer may be TOLD where public authority lives; it is never told where the
    # producer key is
    environment["OPR_R4_ROOT"] = str(request.get("root", ""))
    environment["OPR_R4_ANCHOR"] = str(request.get("anchor", ""))
    environment.pop("OPR_R4_PRODUCER_KEY", None)
    completed = subprocess.run(
        [sys.executable, "-m", "tests.experiments._opr_r4_child", role,
         json.dumps(request)],
        capture_output=True, text=True, timeout=timeout, cwd=str(REPO),
        env=environment)
    payload: dict = {}
    text = completed.stdout.strip()
    if text:
        payload = json.loads(text.splitlines()[-1])
    return completed.returncode, payload


def test_r4_f01_a_separate_reviewer_process_cannot_reach_the_producer_secret(workspace):
    """The premise of F01, measured in a real subprocess rather than asserted.

    If this test ever reports ``boundary_installed: True``, the later tests are proving
    nothing: the reviewer would be running with the custodian's context.
    """
    code, outcome = _child("reviewer", {
        "anchor": workspace.anchor_path, "root": workspace.root,
        "package": workspace.tmp / "absent_package.json",
        "expectation": workspace.tmp / "absent_expectation.json",
        "reviewer_key": workspace.reviewer_file, "reviewer_id": REVIEWER,
        "now_utc": NOW, "output": workspace.tmp / "review.json",
        "source_root": REPO})
    access = outcome["producer_secret_access"]
    assert access["boundary_installed"] is False, access
    assert access["operational_mac_key_obtained"] is False, access
    assert access["producer_key_path_env_present"] is False, access
    # and the PUBLIC authority it is entitled to is reachable with no secret at all
    assert access["public_authority"] == "OK", access
    assert access["producer_hmac_key_absent"] is True, access
    assert code == 1 and outcome["status"] == "REFUSED"


def test_r4_f01_the_r3_reviewer_contract_needs_the_producer_secret(workspace):
    """The DEFECT, stated as an executable fact.

    R3's reviewer reads ``session.facts("review-prepare")``. That call authenticates with
    the process's operational MAC key, so a reviewer process without the producer secret
    cannot authenticate the preparation -- even when it is handed the custodian's own
    preparation documents.
    """
    operational(workspace)                          # custodian side, in THIS process
    prepared, session = _review_ready(workspace, with_session=True)

    code, outcome = _child("reviewer-r3", {
        "anchor": workspace.anchor_path, "root": workspace.root,
        "session": workspace.session,
        "package": prepared["request_path"],
        "expectation": prepared["verification_path"],
        "reviewer_key": workspace.reviewer_file, "reviewer_id": REVIEWER,
        "now_utc": NOW, "output": workspace.tmp / "review.json",
        "source_root": REPO})

    # the reviewer has no boundary and no producer key ...
    assert outcome["producer_secret_access"]["boundary_installed"] is False
    assert outcome["producer_secret_access"]["operational_mac_key_obtained"] is False
    # ... therefore it CANNOT produce an accepted review. Under R3 this is the defect;
    # under R4 the contract must make this succeed WITHOUT the secret.
    assert code == 1
    assert outcome["status"] == "REFUSED"
    detail = outcome.get("detail", "")
    code_name = outcome.get("code", "")
    # The exact R3 failure chain, asserted frame by frame rather than by message:
    #   phase_review -> session.facts("review-prepare") -> operational_mac_key()
    #   -> candidate.operational_boundary() -> genuine_authority_not_provisioned
    assert code_name == "genuine_authority_not_provisioned", (code_name, detail)
    assert detail == "operational_boundary_installation_refused", detail
    frames = outcome.get("traceback", "")
    assert 'session.facts("review-prepare")' in frames, frames
    assert "operational_mac_key()" in frames, frames
    assert "operational_boundary()" in frames, frames


def test_r4_f01_the_session_phase_review_does_not_exist_in_the_reviewer_path():
    """The reviewer must not read the custodian's MAC-authenticated session at all.

    A structural assertion, so a later "fix" that merely re-authenticates the same record
    under a weaker mode is caught: the reviewer's phase must not take a session.
    """
    import inspect

    parameters = set(inspect.signature(interface.phase_review).parameters)
    assert "session" not in parameters, parameters


def test_r4_f01_no_producer_private_material_travels_with_the_package(workspace):
    """Neither review document may contain the producer key or its derived identities."""
    operational(workspace)
    prepared, _session = _review_ready(workspace, with_session=True)
    producer = Path(workspace.producer_file).read_bytes()
    for name in (prepared["request_path"], prepared["verification_path"]):
        raw = Path(name).read_bytes()
        assert producer.hex().encode() not in raw
        assert producer not in raw
        document = json.loads(raw.decode("utf-8"))
        text = json.dumps(document).lower()
        assert "producer_hmac" not in text
        assert "result_mac" not in text


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #

def _review_ready(workspace, *, with_session: bool = False):
    result, record = _completed(workspace)
    package = interface._build_result_package(
        result=result, boundary=operational(workspace),
        launch=SUBSTITUTED_OS_SESSION(), state_dir=workspace.state_dir)
    path = workspace.tmp / "result.json"
    path.write_text(json.dumps(package, indent=2, sort_keys=True))
    import hashlib

    material = Path(path).read_bytes()
    session = _recorded_session(workspace, {
        "authorize": _authorize_facts(workspace),
        "execute": {"authorization_id": AUTHORIZATION_ID,
                    "result_path": str(path),
                    "result_sha256": hashlib.sha256(material).hexdigest(),
                    "result_mac": interface.record_mac(
                        key=interface.operational_mac_key(), domain="result",
                        value=json.loads(material.decode("utf-8")))}})
    request_file = workspace.tmp / "review_request.json"
    verification_file = workspace.tmp / "review_verification.json"
    prepared = interface.phase_review_prepare(
        root=workspace.root, session=session, anchor_path=workspace.anchor_path,
        producer_key_file=workspace.producer_file, state_dir=workspace.state_dir,
        output=request_file, verification_output=verification_file,
        source_root=REPO)
    return (prepared, session) if with_session else prepared
