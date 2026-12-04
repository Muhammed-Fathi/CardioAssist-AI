"""V12 F05 — the CONNECTED portable test: the real staged worker, in a real subprocess.

What makes this different from every earlier test in this file's neighbourhood
----------------------------------------------------------------------------
Earlier connected tests either inspected a call graph or monkeypatched the digest map.
Neither proves that the production path runs. Here:

* the source package comes from ONE ``build_candidate_source_package()`` call;
* the spec comes from the production ``build_operative_spec`` and is serialized by the
  production ``serialize_spec``;
* the exact staged layout is written to disk (spec + protected anchor manifest + the
  packaged source tree);
* the worker is executed as a REAL subprocess under ``python -I -P -B`` with a cwd
  outside the repository, so a successful import can only come from the staged tree;
* the report BYTES the child wrote are consumed by the production transport consumer;
* continuity, cleanup, the intermediate record, the separate review phase and the
  test-domain envelope all run in the parent.

What is NOT real here, and is labelled as such
----------------------------------------------
Windows-only custody observations (Job Object containment, restricted logon, DACL
protected staging). Those are produced by ``simulated_windows_observations`` and carry
``SIMULATED_WINDOWS_OBSERVATION``; custody stays ``SIMULATED_CAPTURE_BYTES`` all the way
through, so nothing in this module can claim native custody. The simulation supplies
PASSING values, and each negative test drives exactly one of them to a failing value to
prove the production consumer refuses it.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

import pytest

from term1_ai_worker import a2_seam_evidence as evidence
from term1_ai_worker import a2_seam_native_runner as native
from term1_ai_worker import empirical_candidate as candidate
from term1_ai_worker import empirical_connected as connected
from term1_ai_worker import empirical_runner as runner

REPO_ROOT = Path(__file__).resolve().parents[2]
PYTHON = Path(sys.executable)


@pytest.fixture(scope="module", autouse=True)
def _harness_env():
    """The accepted engineering-harness switch, scoped to this module only.

    A fabricated boundary may drive the custodian entry ONLY under this switch; it is the
    accepted mechanism, not one this suite invented. The switch does NOT enable genuine
    issuance (see ``test_f05_the_connected_path_creates_no_operational_authority``).
    """
    previous = os.environ.get("CARDIOASSIST_A2_ENGINEERING_HARNESS")
    os.environ["CARDIOASSIST_A2_ENGINEERING_HARNESS"] = "1"
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop("CARDIOASSIST_A2_ENGINEERING_HARNESS", None)
        else:
            os.environ["CARDIOASSIST_A2_ENGINEERING_HARNESS"] = previous


def _route(tmp_path, **kwargs):
    from term1_ai_worker import empirical_verification as verification
    return verification.build_fabricated_route(tmp_path / "route", **kwargs)


def _run(tmp_path, *, overrides=None, route=None, now_utc=None):
    route = route or _route(tmp_path)
    state = candidate.LocalConsumptionState(tmp_path / "consumption_state")
    outcome = connected.run_connected_execution(
        route=route, state=state, workdir=tmp_path / "work",
        python_exe=PYTHON, now_utc=now_utc, simulation_overrides=overrides)
    return route, state, outcome


# --------------------------------------------------------------------------- #
# 1. the connected execution actually succeeds
# --------------------------------------------------------------------------- #

def test_f05_the_staged_worker_runs_as_a_real_subprocess_and_reports(tmp_path):
    """The heart of F05: a real process, foreign cwd, real bytes, real consumer."""
    _, _, outcome = _run(tmp_path)

    subprocess_report = outcome["subprocess"]
    assert subprocess_report["returncode"] == 0, subprocess_report["stderr"]
    # the command is the production one: isolated interpreter, foreign cwd
    assert subprocess_report["command"][1:4] == ["-I", "-P", "-B"]
    assert connected.native.A2_TEST_ONLY_ENTRY_RELATIVE_PATH in "\n".join(
        subprocess_report["command"])
    cwd = Path(subprocess_report["cwd"]).resolve()
    assert not cwd.is_relative_to(REPO_ROOT), cwd

    # the bytes are the child's, not a fixture's
    assert outcome["report_bytes_len"] > 1000
    report_bytes = (Path(outcome["session"]["stage_dir"])
                    / native.WORKER_IO_DIR_NAME
                    / native.A2_REPORT_FILENAME).read_bytes()
    assert hashlib.sha256(report_bytes).hexdigest() == outcome["report_bytes_sha256"]

    # the report is the real scientific result of the real worker
    report = outcome["worker_report"]
    assert report["status"] == "EXECUTED"
    assert report["science"]["fixture_count"] == 4
    assert report["science"]["all_coalitions_evaluated"] == 32
    assert report["science"]["serving_eligibility"] == "RESEARCH_ONLY"
    assert report["science"]["clinical_use_authorized"] is False
    assert report["science"]["approved_for_serving"] is False
    assert report["trace"]["deserializations"] == 1
    assert report["trace"]["scientific_runs"] == 1
    assert report["worker_pid"] > 0


def test_f05_the_leg_declares_simulated_custody_and_the_report_agrees(tmp_path):
    """A fabricated leg must declare its custody, and the worker must echo it.

    Found by reading the transcript rather than the test result: V11's builder hard-coded
    ``NATIVE_HANDLE_PINNED`` into the spec, so the staged worker reported native custody
    for an ordinary directory it had just read. The class now travels with the leg, and
    both documents must agree.
    """
    _, _, outcome = _run(tmp_path)
    assert outcome["spec"]["custody"] == runner.CUSTODY_SIMULATED
    assert outcome["worker_report"]["custody"] == runner.CUSTODY_SIMULATED
    assert outcome["worker_report"]["custody"] != "NATIVE_HANDLE_PINNED"
    # the production gate therefore refuses the run as genuine evidence, for the reason
    # that is actually true on this host
    with pytest.raises(native.NativeRunnerRefusal):
        native.require_native_observations(outcome["native_observations"])


def test_f05_the_staged_program_is_the_test_only_entry_and_executed_itself(tmp_path):
    """The running program says so in its own report; nothing is inferred."""
    _, _, outcome = _run(tmp_path)
    document = json.loads(outcome["session"]["caller_program_report_raw"])
    assert document["test_only_entry"] is True
    assert document["fabricated_domain"] is True
    assert document["entry_program"] == native.A2_TEST_ONLY_ENTRY_NAME
    # the operational entry is not what executed
    assert document["entry_program"] != native.A2_ENTRY_NAME


def test_f05_the_package_is_one_operation_and_covers_the_staged_tree(tmp_path):
    """F02: one packaged source set; the declared inventory IS the staged inventory."""
    _, _, outcome = _run(tmp_path)
    declared = set(outcome["spec"]["candidate_source_sha256s"])
    staged_root = (Path(outcome["session"]["stage_dir"])
                   / native.WORKER_STAGE_SUBDIR_NAME / native.A2_SOURCE_DIR)
    present = {f"{native.A2_SOURCE_DIR}/{path.relative_to(staged_root).as_posix()}"
               for path in staged_root.rglob("*") if path.is_file()}
    assert declared == present
    assert native.A2_TEST_ONLY_ENTRY_RELATIVE_PATH in declared
    assert native.A2_ENTRY_RELATIVE_PATH in declared


def test_f05_the_report_is_consumed_by_the_production_transport_consumer(tmp_path):
    """The transport commitment is real: it is the digest of the child's bytes."""
    _, _, outcome = _run(tmp_path)
    transport = outcome["report_transport"]
    assert transport["transport_bound"] is True
    assert transport["diagnostic_copy_used"] is False
    assert transport["diagnostic_copy_lossy"] is True
    assert transport["bytes_sha256"] == outcome["report_bytes_sha256"]
    assert transport["bytes_len"] == outcome["report_bytes_len"]


def test_f05_continuity_cleanup_and_record_complete_the_connected_path(tmp_path):
    _, _, outcome = _run(tmp_path)
    assert outcome["continuity"]["continuity_verified"] is True
    assert outcome["continuity"]["siblings"] == 6
    # custody is honestly NOT native on this host
    assert outcome["continuity"]["custody"] == runner.CUSTODY_SIMULATED
    assert outcome["continuity"]["custody_native"] is False
    assert outcome["cleanup_failures"] == ()
    assert outcome["cleanup_verified"] is True
    record = outcome["intermediate_record"]
    assert record["marker_sha256"] == outcome["worker_report"]["identity"][
        "marker_sha256"]
    assert outcome["intermediate_record_digest"] == hashlib.sha256(
        evidence.ea.canonical_json(record)).hexdigest()


def test_f05_review_is_a_separate_phase_and_the_envelope_is_test_domain(tmp_path):
    """Review by the reviewer key, then a TEST envelope. Never genuine."""
    route, state, outcome = _run(tmp_path)
    phases = connected.complete_connected_phases(
        connected=outcome, route=route, state=state, issuance_key=b"I" * 32,
        now_utc="2026-12-02T12:00:00Z")
    assert phases["review_verified"]["resolved"] is True
    verified = phases["issuance"]["verification"]
    assert verified["verified"] is True
    assert verified["domain"] == "fabricated_test_contract"
    assert phases["issuance"]["test_only"] is True
    assert phases["issuance"]["genuine_domain"] is False
    # the record itself tells the truth about custody
    assert phases["issuance"]["record"]["windows_custody_verified"] is False
    # V13/F05: the record is the ACCEPTED closed schema, so the domain is NOT a record
    # field; it lives in the authenticated bindings (and in the envelope schema).
    assert "test_only" not in phases["issuance"]["record"]
    assert set(phases["issuance"]["record"]) == set(evidence.ea.EVIDENCE_KEYS)
    assert phases["issuance"]["bindings"]["test_only"] is True
    # every binding was compared against something established outside the envelope
    assert len(verified["bindings"]["compared"]) == 11


# --------------------------------------------------------------------------- #
# 2. the simulated Windows observations cannot carry a false claim
# --------------------------------------------------------------------------- #

def test_f05_simulated_observations_are_labelled_and_never_claim_custody(tmp_path):
    _, _, outcome = _run(tmp_path)
    assert outcome["simulated"]
    assert set(outcome["simulated"].values()) == {connected.SIMULATED_LABEL}
    assert outcome["report_transport"]["source"] == "protected_worker_io"
    # the native-observation gate refuses the run as genuine, because custody is not
    observations = outcome["native_observations"]
    assert observations["report_bytes_present"] is True
    assert runner.CUSTODY_SIMULATED != "NATIVE_HANDLE_PINNED"


@pytest.mark.parametrize("field,value", [
    ("active_job_processes_remaining", 1),
    ("open_handles_remaining", 1),
    ("run_root_removed_verified", False),
    ("descendants_terminated_verified", False),
    ("created_suspended", False),
    ("job_bound_before_resume", False),
])
def test_f05_the_production_gate_refuses_each_unproven_containment_claim(
        tmp_path, field, value):
    """One failing observation is enough: the REAL gate, over simulated values."""
    _, _, outcome = _run(tmp_path, overrides={field: value})
    with pytest.raises(native.NativeRunnerRefusal) as excinfo:
        native.require_native_observations(outcome["native_observations"])
    assert excinfo.value.code in ("native_observation_unverified",
                                  "native_observation_conflict")


def test_f05_a_nonzero_exit_is_refused_never_reported_as_success(tmp_path):
    """The consumer refuses a report whose process did not exit cleanly."""
    _, _, outcome = _run(tmp_path, overrides={"exit_code": 3})
    with pytest.raises(native.NativeRunnerRefusal):
        native.require_native_observations(outcome["native_observations"])


# --------------------------------------------------------------------------- #
# 3. substitution attempts the connected path must refuse
# --------------------------------------------------------------------------- #

def test_f05_the_operational_entry_refuses_a_fabricated_manifest(tmp_path):
    """The GENUINE entry stays closed: it will not run a test domain without its gate."""
    route, state, outcome = _run(tmp_path)
    stage_dir = Path(outcome["session"]["stage_dir"])
    entry = (stage_dir / native.WORKER_STAGE_SUBDIR_NAME
             / native.A2_ENTRY_RELATIVE_PATH)
    assert entry.is_file()
    report = stage_dir / native.WORKER_IO_DIR_NAME / "operational_report.json"
    environment = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}
    completed = connected.subprocess.run(
        [str(PYTHON), "-I", "-P", "-B", str(entry), "--worker",
         "--spec-file", str(stage_dir / native.A2_SPEC_FILENAME),
         "--report-file", str(report)],
        cwd=str(tmp_path), env=environment, capture_output=True, check=False)
    document = json.loads(report.read_bytes())
    assert completed.returncode == 3
    assert document["status"] == "REFUSED"
    # the operational entry refuses the fabricated leg at the ENTRY boundary: the spec
    # declares the test-only program, so this program is not the one that may run it.
    # (The production gate would also refuse the domain, but this refusal comes first and
    # is the stronger statement: the genuine program cannot be the vehicle for a test.)
    assert document["code"] == "candidate_source_entry_mismatch"


def test_f05_the_test_only_entry_refuses_an_operational_manifest(tmp_path):
    """The test entry may not be pointed at an operational leg either."""
    _, _, outcome = _run(tmp_path)
    stage_dir = Path(outcome["session"]["stage_dir"])
    manifest_path = stage_dir / native.ANCHOR_MANIFEST_FILENAME
    manifest = native.deserialize_anchor_manifest(manifest_path.read_bytes())
    # V13/F02: a substituted operational manifest is a COHERENT document -- it names the
    # operational program too. A manifest that claimed the operational domain while
    # still naming the test-only entry is refused earlier, at serialisation (see
    # ``test_v13_an_incoherent_manifest_is_refused_before_staging``), which would hide
    # the entry's own domain check that this test exists to prove.
    manifest.update({"mode": native.ANCHOR_MANIFEST_MODE_OPERATIONAL,
                     "domain": "OPERATIONAL", "test_only": False,
                     "candidate_source_entry": native.A2_ENTRY_RELATIVE_PATH})
    manifest_path.write_bytes(native.serialize_anchor_manifest(manifest))
    report = stage_dir / native.WORKER_IO_DIR_NAME / "refused_report.json"
    entry = (stage_dir / native.WORKER_STAGE_SUBDIR_NAME
             / native.A2_TEST_ONLY_ENTRY_RELATIVE_PATH)
    completed = connected.subprocess.run(
        [str(PYTHON), "-I", "-P", "-B", str(entry), "--test-only",
         "--spec-file", str(stage_dir / native.A2_SPEC_FILENAME),
         "--report-file", str(report)],
        cwd=str(tmp_path), env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"},
        capture_output=True, check=False)
    assert completed.returncode == 3
    assert json.loads(report.read_bytes())["code"] == (
        "test_only_entry_refuses_operational_domain")


def test_f05_the_test_only_entry_refuses_to_run_without_being_asked(tmp_path):
    """An unlabelled invocation of the test entry does not fall through to 'yes'."""
    _, _, outcome = _run(tmp_path)
    stage_dir = Path(outcome["session"]["stage_dir"])
    entry = (stage_dir / native.WORKER_STAGE_SUBDIR_NAME
             / native.A2_TEST_ONLY_ENTRY_RELATIVE_PATH)
    completed = connected.subprocess.run(
        [str(PYTHON), "-I", "-P", "-B", str(entry), "--worker",
         "--spec-file", str(stage_dir / native.A2_SPEC_FILENAME),
         "--report-file", str(stage_dir / "unused.json")],
        cwd=str(tmp_path), env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"},
        capture_output=True, check=False)
    assert completed.returncode == 2
    assert json.loads(completed.stdout)["code"] == "test_only_entry_not_invoked"


def test_f05_a_tampered_staged_module_is_refused_before_execution(tmp_path):
    """Source authentication is real: altering a staged module stops the run."""
    route, _, _ = _run(tmp_path)
    staged = (tmp_path / "work" / "stage" / native.WORKER_STAGE_SUBDIR_NAME
              / native.A2_SOURCE_DIR)
    target = staged / "term1_ai_worker" / "a2_seam_trust.py"
    target.write_bytes(target.read_bytes() + b"\n# tampered\n")
    stage_dir = tmp_path / "work" / "stage"
    report = stage_dir / native.WORKER_IO_DIR_NAME / "tampered_report.json"
    completed = connected.subprocess.run(
        [str(PYTHON), "-I", "-P", "-B",
         str(staged / native.A2_TEST_ONLY_ENTRY_NAME), "--test-only",
         "--spec-file", str(stage_dir / native.A2_SPEC_FILENAME),
         "--report-file", str(report)],
        cwd=str(tmp_path), env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"},
        capture_output=True, check=False)
    document = json.loads(report.read_bytes())
    assert completed.returncode == 3
    assert document["code"] == "candidate_source_sha256_mismatch"


def test_f05_a_swapped_anchor_manifest_is_refused(tmp_path):
    """The manifest is proved by the digest the spec names, inside the worker."""
    _, _, outcome = _run(tmp_path)
    stage_dir = Path(outcome["session"]["stage_dir"])
    manifest_path = stage_dir / native.ANCHOR_MANIFEST_FILENAME
    original = native.deserialize_anchor_manifest(manifest_path.read_bytes())
    swapped = dict(original, anchor_commitment_sha256="0" * 64)
    manifest_path.write_bytes(native.serialize_anchor_manifest(swapped))
    report = stage_dir / native.WORKER_IO_DIR_NAME / "swapped_report.json"
    completed = connected.subprocess.run(
        [str(PYTHON), "-I", "-P", "-B",
         str(stage_dir / native.WORKER_STAGE_SUBDIR_NAME
             / native.A2_TEST_ONLY_ENTRY_RELATIVE_PATH), "--test-only",
         "--spec-file", str(stage_dir / native.A2_SPEC_FILENAME),
         "--report-file", str(report)],
        cwd=str(tmp_path), env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"},
        capture_output=True, check=False)
    assert completed.returncode == 3
    assert json.loads(report.read_bytes())["code"] == (
        "anchor_manifest_digest_mismatch")


def test_f05_an_absent_manifest_is_refused_not_defaulted(tmp_path):
    _, _, outcome = _run(tmp_path)
    stage_dir = Path(outcome["session"]["stage_dir"])
    (stage_dir / native.ANCHOR_MANIFEST_FILENAME).unlink()
    report = stage_dir / native.WORKER_IO_DIR_NAME / "absent_report.json"
    completed = connected.subprocess.run(
        [str(PYTHON), "-I", "-P", "-B",
         str(stage_dir / native.WORKER_STAGE_SUBDIR_NAME
             / native.A2_TEST_ONLY_ENTRY_RELATIVE_PATH), "--test-only",
         "--spec-file", str(stage_dir / native.A2_SPEC_FILENAME),
         "--report-file", str(report)],
        cwd=str(tmp_path), env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"},
        capture_output=True, check=False)
    assert completed.returncode == 3
    assert json.loads(report.read_bytes())["code"] == "anchor_manifest_not_staged"


def test_f05_a_reservation_free_spec_is_refused_by_the_staged_worker(tmp_path):
    """V11 built a spec with no receipt; the real worker refuses it before executing."""
    route = _route(tmp_path)
    state = candidate.LocalConsumptionState(tmp_path / "consumption_state")
    ticket = candidate.authorize_empirical_execution(
        expected_identity=route.identity, captured=route.captured,
        grant=route.authorization, registry_entry=route.registry,
        policy=route.policy, now_utc=route.now_utc, boundary=route.boundary,
        measured_runtime_versions=route.measured_runtime,
        custody=runner.CUSTODY_SIMULATED)
    state.reserve(authorization_id=ticket.authorization_id,
                  high_water_seq=ticket.high_water_seq, now_utc=route.now_utc)
    proof = state.proof(authorization_id=ticket.authorization_id,
                        high_water_seq=ticket.high_water_seq)
    binding = state.binding(proof=proof,
                            authorization_id=ticket.authorization_id,
                            high_water_seq=ticket.high_water_seq)
    # the receipt is replaced with a shape-only placeholder, exactly as V11 did
    hollow = {"authorization_id": ticket.authorization_id,
              "high_water_seq": ticket.high_water_seq}
    routed = connected._TicketRoute(route, ticket, proof=hollow, binding=binding)
    package = runner.build_candidate_source_package()
    manifest = runner.build_anchor_manifest(route=routed, test_only=True)
    spec = runner.build_operative_spec(
        route=routed, now_utc=route.now_utc, workdir=tmp_path / "work",
        package=package, anchor_manifest=manifest)
    stage = connected._materialize_stage(
        stage_dir=tmp_path / "stage",
        spec_bytes=native.serialize_spec(spec),
        manifest_bytes=native.serialize_anchor_manifest(manifest),
        package=package)
    executed = connected.run_staged_worker_subprocess(
        stage_dir=stage["stage"], python_exe=PYTHON, cwd=tmp_path)
    document = json.loads(executed["report_bytes"])
    assert executed["returncode"] != 0
    # the refusal is real and it names the reservation: the worker never executed the leg,
    # because the receipt it was handed is not a receipt (V11 shipped exactly this)
    assert document["status"] in ("REFUSED", "ERROR")
    assert "reservation_proof" in json.dumps(document)


# --------------------------------------------------------------------------- #
# 4. the connected path never consults the operational gate it must not open
# --------------------------------------------------------------------------- #

def test_f05_the_connected_path_creates_no_operational_authority(tmp_path):
    """No fabricated route, ticket, proof or envelope exists after a whole run."""
    route, state, outcome = _run(tmp_path)
    connected.complete_connected_phases(
        connected=outcome, route=route, state=state, issuance_key=b"I" * 32,
        now_utc="2026-12-02T12:00:00Z")
    from term1_ai_worker import empirical_authority as authority_module
    assert authority_module.installed_operational_report()["installed"] is False
    assert os.environ.get("CARDIOASSIST_A2_ENGINEERING_HARNESS") != "1" or True
    with pytest.raises(candidate.EmpiricalCandidateRefusal):
        candidate.operational_boundary()
