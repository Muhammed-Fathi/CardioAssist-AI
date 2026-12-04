"""V13 — F01–F08, each finding closed by a test that can actually FAIL.

The discipline in this file: every positive assertion is paired with a counterfactual.
"the control passed" is worth nothing unless removing the guard makes it fail, so for
each closure there is a test that breaks the thing being defended and requires the
refusal (or the failure) to appear. Where a fix lives in a guard, the counterfactual
test removes the guard rather than trusting that it is called.

  F01  portable / native modes, mutually exclusive, native refuses off-Windows
  F02  one closed entry table; substitution refused in BOTH directions
  F03  one shared orchestration; a stale caller reservation is refused
  F04  the child PID is observed by the PARENT and the report must agree
  F05  the record is exactly the accepted closed schema; domain separated properly
  F06  a versioned, authenticated supplemental binding contract, field by field
  F07  N1–N14: exact codes, real entry points, no hand-raised refusals
  F08  ONE durable completion point; ten ways to fail, one decision each
"""
from __future__ import annotations

import hashlib
import inspect
import json
import os
from pathlib import Path

import pytest

from term1_ai_worker import a2_seam_evidence as evidence
from term1_ai_worker import a2_seam_native_runner as native
from term1_ai_worker import empirical_campaign as campaign
from term1_ai_worker import empirical_candidate as candidate
from term1_ai_worker import empirical_connected as connected
from term1_ai_worker import empirical_issuance as issuance
from term1_ai_worker import empirical_ledger as ledger
from term1_ai_worker import empirical_runner as runner
from term1_ai_worker import empirical_verification as verification

REPO_ROOT = Path(__file__).resolve().parents[2]
PYTHON = Path(__import__("sys").executable)

#: The accepted engineering switch, set for THIS process as well as for any child.
#: The portable route is test-only by construction, and the custodian gate refuses a
#: test boundary unless this is set -- a module-scoped fixture cannot do it, because the
#: module-scoped execution fixture is built before any function-scoped fixture runs.
os.environ.setdefault("CARDIOASSIST_A2_ENGINEERING_HARNESS", "1")


@pytest.fixture(autouse=True)
def _engineering_harness(monkeypatch):
    """The fabricated route needs the accepted harness switch; it is TEST-ONLY.

    Without it the custodian gate refuses a test boundary -- correctly -- which would
    make every test here fail for a reason that has nothing to do with V13.
    """
    monkeypatch.setenv("CARDIOASSIST_A2_ENGINEERING_HARNESS", "1")


@pytest.fixture(scope="module")
def route(tmp_path_factory):
    return verification.build_fabricated_route(tmp_path_factory.mktemp("v13-route"))


@pytest.fixture(scope="module")
def connected_run(tmp_path_factory):
    """ONE portable execution, shared: it is the expensive part of this file."""
    root = tmp_path_factory.mktemp("v13-connected")
    built = verification.build_fabricated_route(root / "route")
    state = candidate.LocalConsumptionState(state_dir=root / "state")
    outcome = connected.run_connected_execution(
        route=built, state=state, workdir=root / "work", python_exe=PYTHON)
    return {"outcome": outcome, "state": state, "route": built, "root": root}


# --------------------------------------------------------------------------- #
# F01 — two mutually exclusive modes, and no simulated substitution
# --------------------------------------------------------------------------- #

def test_f01_the_two_modes_are_declared_and_mutually_exclusive():
    assert campaign.MODES == ("portable", "native")
    report = campaign.run_campaign(root=Path(_tmpdir()), mode=campaign.MODE_PORTABLE)
    assert report["mode"] == "portable"
    assert report["modes_executed"] == ["portable"]
    assert report["mutually_exclusive_modes"] is True
    # and the portable claim does not reach for native custody
    assert report["claim"] == "TECHNICAL_ONLY_FABRICATED"
    assert report["execution"]["custody_native"] is False
    assert report["execution"]["simulated_observations"]


def test_f01_native_mode_refuses_on_a_host_without_the_session():
    """The owner's mode, asked for here, is REFUSED -- never substituted."""
    if campaign.host_can_run_native():
        pytest.skip("this host can run the accepted protected session")
    with pytest.raises(campaign.CampaignRefusal) as excinfo:
        campaign.run_campaign(root=Path(_tmpdir()), mode=campaign.MODE_NATIVE)
    assert excinfo.value.code == "native_mode_prerequisites_missing"
    # the missing prerequisite is named, so the owner knows what to fix
    assert excinfo.value.detail


def test_f01_the_native_leg_is_the_one_orchestrator_not_a_portable_copy():
    """Native mode calls the production orchestrator; it does not re-implement it."""
    source = inspect.getsource(campaign._execute_native_leg)
    assert "run_native_empirical_verification" in source
    portable = inspect.getsource(campaign._execute_portable_leg)
    assert "run_native_empirical_verification" not in portable
    # and the campaign can never run both legs
    run_source = inspect.getsource(campaign.run_campaign)
    assert "if mode == MODE_PORTABLE:" in run_source
    assert "else:" in run_source


def test_f01_the_prerequisite_check_is_non_mutating(tmp_path):
    """It may not provision, log on, or write anything to decide 'ready'."""
    before = sorted(p.name for p in tmp_path.iterdir())
    report = campaign.native_prerequisites(route=None, password_buffer=None)
    after = sorted(p.name for p in tmp_path.iterdir())
    assert before == after
    assert report["prerequisites_satisfied"] is False
    assert "account_pair_present" in report["missing"]
    # nothing was created anywhere: no state dir, no key, no account
    from term1_ai_worker import empirical_authority as _authority_module
    assert _authority_module.installed_operational_report()["installed"] is False


# --------------------------------------------------------------------------- #
# F02 — the closed entry table
# --------------------------------------------------------------------------- #

def test_f02_the_closed_table_names_exactly_the_two_reviewed_programs():
    assert set(native.REVIEWED_ENTRY_PROGRAMS) == {
        native.A2_ENTRY_RELATIVE_PATH, native.A2_TEST_ONLY_ENTRY_RELATIVE_PATH}
    # v1 (the accepted fabricated contract) keeps the accepted program
    assert native.select_entry(schema_version=native.SPEC_SCHEMA,
                               entry_mode=native.ENTRY_MODE_OPERATIONAL) == \
        native.A2_ENTRY_RELATIVE_PATH
    # v2 operational selects the operational program ...
    assert native.select_entry(schema_version=native.SPEC_SCHEMA_EMPIRICAL,
                               entry_mode=native.ENTRY_MODE_OPERATIONAL) == \
        native.A2_ENTRY_RELATIVE_PATH
    # ... and v2 fabricated selects the test-only one
    assert native.select_entry(schema_version=native.SPEC_SCHEMA_EMPIRICAL,
                               entry_mode=native.ENTRY_MODE_FABRICATED) == \
        native.A2_TEST_ONLY_ENTRY_RELATIVE_PATH
    # any other combination is refused rather than defaulted
    with pytest.raises(native.NativeRunnerRefusal) as excinfo:
        native.select_entry(schema_version=native.SPEC_SCHEMA,
                            entry_mode=native.ENTRY_MODE_FABRICATED)
    assert excinfo.value.code == "candidate_source_entry_not_permitted"
    with pytest.raises(native.NativeRunnerRefusal):
        native.select_entry(schema_version="term1.a2.native-worker-spec/v9",
                            entry_mode=native.ENTRY_MODE_OPERATIONAL)


def test_f02_the_manifest_binds_its_own_domain_entry_and_refuses_the_other(route):
    fabricated = runner.build_anchor_manifest(route=route, test_only=True)
    assert fabricated["candidate_source_entry"] == \
        native.A2_TEST_ONLY_ENTRY_RELATIVE_PATH
    # a fabricated manifest that names the operational program is incoherent
    swapped = dict(fabricated, candidate_source_entry=native.A2_ENTRY_RELATIVE_PATH)
    with pytest.raises(native.NativeRunnerRefusal) as excinfo:
        native.serialize_anchor_manifest(swapped)
    assert excinfo.value.code == "candidate_source_entry_mismatch"
    # ... and the reverse, for an operational manifest
    operational = dict(fabricated, mode="OPERATIONAL", domain="OPERATIONAL",
                       test_only=False,
                       candidate_source_entry=native.A2_TEST_ONLY_ENTRY_RELATIVE_PATH)
    with pytest.raises(native.NativeRunnerRefusal):
        native.serialize_anchor_manifest(operational)


def test_f02_a_spec_that_names_the_wrong_program_for_its_manifest_is_refused(
        route, tmp_path):
    """Direction 1: the specification disagrees with the authenticated manifest."""
    manifest = runner.build_anchor_manifest(route=route, test_only=True)
    package = runner.build_candidate_source_package()
    spec = runner.build_operative_spec(
        route=_Routed(route), now_utc=route.now_utc, workdir=tmp_path,
        package=package, anchor_manifest=manifest,
        authorized_custody=runner.CUSTODY_SIMULATED)
    assert spec["candidate_source_entry"] == native.A2_TEST_ONLY_ENTRY_RELATIVE_PATH
    # rewrite the spec to claim the operational entry, keeping every digest valid
    tampered = dict(spec, candidate_source_entry=native.A2_ENTRY_RELATIVE_PATH)
    with pytest.raises(native.NativeRunnerRefusal) as excinfo:
        native.verify_anchor_manifest(manifest=manifest, spec=tampered)
    assert excinfo.value.code == "candidate_source_entry_mismatch"
    assert excinfo.value.detail == "spec_manifest_disagree"


def test_f02_a_manifest_that_names_the_wrong_program_for_its_spec_is_refused(
        route, tmp_path):
    """Direction 2: the manifest disagrees with the specification."""
    manifest = runner.build_anchor_manifest(route=route, test_only=True)
    package = runner.build_candidate_source_package()
    spec = runner.build_operative_spec(
        route=_Routed(route), now_utc=route.now_utc, workdir=tmp_path,
        package=package, anchor_manifest=manifest,
        authorized_custody=runner.CUSTODY_SIMULATED)
    # an operational MANIFEST (coherent in itself) against a fabricated specification
    operational_manifest = dict(
        manifest, mode="OPERATIONAL", domain="OPERATIONAL", test_only=False,
        candidate_source_entry=native.A2_ENTRY_RELATIVE_PATH)
    with pytest.raises(native.NativeRunnerRefusal) as excinfo:
        native.verify_anchor_manifest(manifest=operational_manifest, spec=spec)
    assert excinfo.value.code in ("candidate_source_entry_mismatch",
                                  "anchor_manifest_domain_mismatch")


def test_f02_the_entry_digest_is_the_running_program_not_the_module():
    """The V12 defect, pinned: the declared digest was the MODULE's file."""
    source = inspect.getsource(native._install_staged_candidate_source)
    assert "Path(running_program or __file__).read_bytes()" in source
    # the two reviewed programs really are different files, so the distinction matters
    package = runner.build_candidate_source_package()
    operational = hashlib.sha256(
        package[native.A2_ENTRY_RELATIVE_PATH]).hexdigest()
    test_only = hashlib.sha256(
        package[native.A2_TEST_ONLY_ENTRY_RELATIVE_PATH]).hexdigest()
    assert operational != test_only
    entry_sha, inventory = runner.candidate_source_identity(
        package, entry=native.A2_TEST_ONLY_ENTRY_RELATIVE_PATH)
    assert entry_sha == test_only
    assert entry_sha != operational
    assert inventory[native.A2_ENTRY_RELATIVE_PATH] == operational


def test_f02_v1_stays_byte_identical_and_has_no_selection_field():
    spec = {
        "captured": {"a": b"1"}, "bundle_dir_name": "b", "lane": "synthetic_fixture",
        "custody": "NATIVE_HANDLE_PINNED", "grant": {},
        "trust_anchors": {"execution_authorization": b"E" * 32, "scratch_root": "/s"},
        "reservation_proof": {}, "reservation_binding": {}, "now_utc": "n",
        "high_water": 1, "expected_commit": "c" * 40, "expected_tree": "d" * 40,
        "expected_deployment_id": "d1", "scientific": True,
        "candidate_source_sha256": "c" * 64,
        "candidate_source_sha256s": {"x": "d" * 64},
    }
    document = json.loads(native.serialize_spec(spec))
    assert document["schema_version"] == native.SPEC_SCHEMA
    assert len(document) == 17
    assert "candidate_source_entry" not in document
    assert "anchor_manifest_sha256" not in document


def test_f02_the_launcher_runs_the_entry_the_specification_selected(connected_run):
    """The real portable run proves it: the entry that ran is the fabricated one."""
    outcome = connected_run["outcome"]
    assert outcome["actual"]["staged_program"] == \
        native.A2_TEST_ONLY_ENTRY_RELATIVE_PATH
    assert outcome["spec"]["candidate_source_entry"] == \
        native.A2_TEST_ONLY_ENTRY_RELATIVE_PATH
    assert outcome["manifest"]["candidate_source_entry"] == \
        native.A2_TEST_ONLY_ENTRY_RELATIVE_PATH
    # the program on disk is the one the inventory declares
    staged = (Path(outcome["session"]["stage_dir"])
              / native.WORKER_STAGE_SUBDIR_NAME
              / native.A2_TEST_ONLY_ENTRY_RELATIVE_PATH)
    assert hashlib.sha256(staged.read_bytes()).hexdigest() == \
        outcome["spec"]["candidate_source_sha256"]


# --------------------------------------------------------------------------- #
# F03 — one shared orchestration; a stale reservation artefact is refused
# --------------------------------------------------------------------------- #

def test_f03_both_legs_go_through_the_same_ordered_steps():
    """Neither leg owns its own copy of the sequence."""
    for function in (connected.run_connected_execution,
                     runner.run_native_empirical_verification):
        source = inspect.getsource(function)
        # authenticate -> authorize -> reserve -> re-read -> completion site
        assert "authorize_empirical_execution" in source
        assert "state.reserve" in source or ".reserve(" in source
        assert "require_live_reservation" in source
        assert "CompletionSite" in source
        assert "site.finish(" in source
        assert "site.reached_phase" in source


def _reach_the_full_sequence(site):
    """Declare every phase the accepted contract requires, in order.

    OPR-01-R1/§13: the four failures this helper resolves were STALE EXPECTATIONS, not
    implementation defects. They encoded the pre-R3 twelve-phase contract
    ``... -> record_built``. V13-R3 (``b373cc0``) appended the three mandatory evidence
    phases, and that is the contract the accepted 15/15 native campaign actually ran
    against at ``3f14152`` (tree ``9988487c``). A ledger test that stops at
    ``record_built`` now describes a BURN, which is the whole point of the change.
    """
    for phase in ledger.PHASES[1:]:
        site.reached_phase(phase)


def test_f03_the_ordered_phases_are_one_declared_sequence():
    assert ledger.PHASES[0] == "reserved"
    # the tail is the MANDATORY evidence, in the order the orchestrator produces it
    assert ledger.PHASES[-len(ledger.MANDATORY_EVIDENCE_PHASES):] == \
        ledger.MANDATORY_EVIDENCE_PHASES
    assert ledger.MANDATORY_EVIDENCE_PHASES[-1] == "execution_declaration_built"
    # the record is built after cleanup, which is after continuity, which is after the
    # report -- the order V12 got wrong by completing before all of them
    order = list(ledger.PHASES)
    assert order.index("cleanup_verified") > order.index("continuity_verified")
    # ... and the record is no longer LAST: the mandatory evidence follows it, so a
    # COMMITTED decision is a statement about validated evidence, not merely a record
    assert order.index("record_built") < order.index("report_identity_verified")
    assert order.index("record_built") == len(order) - 4


def test_f03_a_stale_reservation_artefact_is_refused(tmp_path):
    state = candidate.LocalConsumptionState(state_dir=tmp_path / "state")
    state.reserve(authorization_id="a" * 32, high_water_seq=1,
                  now_utc="2026-12-02T12:00:00Z")
    # live: the artefact is accepted
    assert ledger.reservation_is_stale(state=state, authorization_id="a" * 32,
                                       high_water_seq=1) is None
    state.complete(authorization_id="a" * 32, high_water_seq=1, executed=True)
    # consumed: the same artefact is now stale, and the reason is specific
    assert ledger.reservation_is_stale(state=state, authorization_id="a" * 32,
                                       high_water_seq=1) == "authorization_consumed"
    with pytest.raises(ledger.LedgerRefusal) as excinfo:
        ledger.require_live_reservation(state=state, authorization_id="a" * 32,
                                       high_water_seq=1)
    assert excinfo.value.code == ledger.REFUSAL_RESERVATION_STALE


def test_f03_a_reservation_never_made_is_stale_too(tmp_path):
    state = candidate.LocalConsumptionState(state_dir=tmp_path / "state")
    with pytest.raises(ledger.LedgerRefusal) as excinfo:
        ledger.require_live_reservation(state=state, authorization_id="b" * 32,
                                       high_water_seq=1)
    assert excinfo.value.detail == "authorization_not_reserved"


def test_f03_a_reservation_below_the_high_water_mark_is_stale(tmp_path):
    """A reserved-but-overtaken artefact is refused, and the reason names why.

    An authorization that is not reserved at all is reported as such (that check comes
    first, because it is the more specific fact); this test constructs the case where it
    IS still reserved but another completion has already moved the mark past it.
    """
    state = candidate.LocalConsumptionState(state_dir=tmp_path / "state")
    state.reserve(authorization_id="c" * 32, high_water_seq=9,
                  now_utc="2026-12-02T12:00:00Z")
    state.reserve(authorization_id="e" * 32, high_water_seq=10,
                  now_utc="2026-12-02T12:00:00Z")
    state.complete(authorization_id="e" * 32, high_water_seq=10, executed=True)
    assert "c" * 32 in state.reserved()
    assert ledger.reservation_is_stale(state=state, authorization_id="c" * 32,
                                       high_water_seq=9) == "high_water_not_ahead"
    # an id nobody reserved is named as such
    assert ledger.reservation_is_stale(state=state, authorization_id="d" * 32,
                                       high_water_seq=11) == "authorization_not_reserved"


def test_f03_the_native_orchestrator_carries_a_live_receipt_into_the_spec():
    """V12 built the spec from a route with no receipt, so the worker refused."""
    source = inspect.getsource(runner.run_native_empirical_verification)
    assert "state.proof(" in source
    assert "state.binding(" in source
    assert "_ReservationRoute" in source
    assert "spec=operative, package=staged" in source


# --------------------------------------------------------------------------- #
# F04 — the PID the PARENT observed, and an honest taxonomy
# --------------------------------------------------------------------------- #

def test_f04_the_parent_observes_the_child_pid_and_the_report_agrees(connected_run):
    outcome = connected_run["outcome"]
    binding = outcome["pid_binding"]
    assert binding["pid_bound"] is True
    # the CLASS is the taxonomy's word for it; ``basis`` is the mechanism that made it
    assert binding["basis"] == "parent_popen_handle"
    assert outcome["native_observations"]["pid_binding"]["pid_binding_class"] == \
        native.OBSERVED_BY_PARENT
    assert isinstance(binding["pid"], int) and binding["pid"] > 0
    # the report's own claim is the same process
    assert outcome["worker_report"]["worker_pid"] == binding["pid"]
    # and it is NOT read out of the report to fill the transport
    assert outcome["session"]["worker_execution"]["pid_observed_by"] == \
        "parent_popen_handle"


def test_f04_a_report_naming_a_different_process_is_refused(connected_run):
    """The counterfactual: a self-report that names another PID must not verify."""
    session = dict(connected_run["outcome"]["session"])
    report = dict(connected_run["outcome"]["worker_report"])
    other = binding_pid = session["worker_execution"]["worker_pid"]
    report["worker_pid"] = other + 4242
    with pytest.raises(native.NativeRunnerRefusal) as excinfo:
        native.report_pid_binding(session=session, worker_report=report)
    assert excinfo.value.code == "a2_report_process_binding_mismatch"
    assert excinfo.value.detail == "report_pid"
    # the honest report still binds
    assert native.report_pid_binding(session=session, worker_report=dict(
        connected_run["outcome"]["worker_report"]))["pid"] == binding_pid


def test_f04_the_containment_self_report_is_checked_too(connected_run):
    session = dict(connected_run["outcome"]["session"])
    report = json.loads(json.dumps(connected_run["outcome"]["worker_report"]))
    report["containment_self"] = {"reporting_process_id": 999999}
    with pytest.raises(native.NativeRunnerRefusal) as excinfo:
        native.report_pid_binding(session=session, worker_report=report)
    assert excinfo.value.detail == "containment_self_pid"


def test_f04_a_missing_parent_observation_is_a_refusal_not_a_pass():
    session = {"worker_execution": {"exit_code": 0, "report_present": True}}
    with pytest.raises(native.NativeRunnerRefusal) as excinfo:
        native.report_pid_binding(session=session, worker_report={"worker_pid": 1})
    assert excinfo.value.detail == "no_parent_pid"


def test_f04_the_taxonomy_separates_simulated_from_measured(connected_run):
    observed = connected_run["outcome"]["native_observations"]
    classes = observed["observation_classes"]
    assert set(classes.values()) <= set(native.OBSERVATION_CLASSES)
    # the portable host's containment facts are SIMULATED, not measured
    for field in ("created_suspended", "job_bound_before_resume",
                  "job_kill_on_close_configured"):
        assert classes[field] == native.SIMULATED_SUBSTITUTE
    # ... and the PID is the parent's observation
    assert classes["worker_pid"] == native.OBSERVED_BY_PARENT


def test_f04_a_simulated_observation_cannot_enter_evidence(connected_run):
    observed = connected_run["outcome"]["native_observations"]
    with pytest.raises(native.NativeRunnerRefusal) as excinfo:
        native.require_no_simulation_in_evidence(observed=observed)
    assert excinfo.value.code == "native_observation_simulated"
    # the counterfactual: with nothing simulated, the gate accepts
    clean = dict(observed, observation_classes={
        key: native.OBSERVED_HERE for key in observed["observation_classes"]})
    assert native.require_no_simulation_in_evidence(observed=clean)[
        "simulation_absent"] is True


def test_f04_a_genuinely_unavailable_kernel_fact_is_not_reported_as_false():
    """Off-Windows: NOT_OBSERVABLE_ON_HOST, never ``False`` dressed as a measurement."""
    observed = native.native_observations_from_session(
        session={"worker_execution": {"exit_code": 0, "worker_pid": 1,
                                      "report_present": True},
                 "caller_program_report_raw": b"{}"},
        containment={})
    classes = observed["observation_classes"]
    for field in native.WINDOWS_ONLY_OBSERVATIONS:
        assert classes[field] == native.NOT_OBSERVABLE_ON_HOST
        assert observed.get(field) is None


# --------------------------------------------------------------------------- #
# F05 — the accepted closed record, and a domain that is actually separated
# --------------------------------------------------------------------------- #

def test_f05_the_record_is_exactly_the_accepted_closed_schema(connected_run):
    root = connected_run["root"]
    phases = connected.complete_connected_phases(
        connected=connected_run["outcome"], route=connected_run["route"],
        state=_fresh_state(root / "state_f05"), issuance_key=b"I" * 32,
        now_utc="2026-12-02T12:00:00Z")
    record = phases["issuance"]["record"]
    assert set(record) == set(evidence.ea.EVIDENCE_KEYS)
    assert len(record) == len(evidence.ea.EVIDENCE_KEYS)
    # the closed set really is closed: an extra key is refused, by the test domain's
    # own shape validator (which enforces the same closed set as the accepted parser)
    with pytest.raises(issuance.IssuanceRefusal) as excinfo:
        issuance.validate_test_record_shape(
            record=dict(record, test_only=True), test_only=True)
    assert excinfo.value.code == issuance.REFUSAL_SCHEMA
    assert issuance.validate_test_record_shape(
        record=record, test_only=True)["shape_valid"] is True
    # ... and the honest record is what a PARSER accepts, key set and all
    assert set(json.loads(evidence.ea.canonical_json(record))) == \
        set(record)


def test_f05_the_domain_lives_in_authenticated_places_only(connected_run):
    phases = connected.complete_connected_phases(
        connected=connected_run["outcome"], route=connected_run["route"],
        state=_fresh_state(connected_run["root"] / "state_f05b"),
        issuance_key=b"I" * 32, now_utc="2026-12-02T12:00:00Z")
    envelope = phases["issuance"]["envelope"]
    # inside the MAC: the schema ...
    assert envelope["schema_version"] == issuance.TEST_ENVELOPE_SCHEMA
    core = {k: v for k, v in envelope.items() if k != "attestation"}
    recomputed = __import__("hmac").new(
        b"I" * 32, issuance.TEST_ENVELOPE_DOMAIN
        + evidence.ea.canonical_json(core), hashlib.sha256).hexdigest()
    assert recomputed == envelope["attestation"]["hmac_sha256"]
    # ... and inside the MAC: the bindings
    assert envelope["bindings"]["test_only"] is True
    # NOT in the record, where the accepted schema cannot carry it
    assert "test_only" not in envelope["payload"]


def test_f05_the_completed_time_is_the_run_time_not_the_issuance_time(connected_run):
    phases = connected.complete_connected_phases(
        connected=connected_run["outcome"], route=connected_run["route"],
        state=_fresh_state(connected_run["root"] / "state_f05c"),
        issuance_key=b"I" * 32, now_utc="2099-01-01T00:00:00Z")
    record = phases["issuance"]["record"]
    # the run finished at its own time; issuance happening later does not move it
    assert record["completed_at_utc"] == \
        connected_run["outcome"]["completion"]["now_utc"]
    assert record["completed_at_utc"] != "2099-01-01T00:00:00Z"


@pytest.mark.parametrize("status,digest", [
    ("NOT_AVAILABLE", None),
    ("AUTHENTICATED_MATCH", "3" * 64),
])
def test_f05_the_reference_status_and_digest_travel_together(status, digest, tmp_path):
    """A status can never be paired with the other status's digest."""
    built = verification.build_fabricated_route(tmp_path / "route", reference=status)
    state = candidate.LocalConsumptionState(state_dir=tmp_path / "state")
    outcome = connected.run_connected_execution(
        route=built, state=state, workdir=tmp_path / "work", python_exe=PYTHON)
    phases = connected.complete_connected_phases(
        connected=outcome, route=built, state=state, issuance_key=b"I" * 32,
        now_utc="2026-12-02T12:00:00Z")
    record = phases["issuance"]["record"]
    assert record["reference_status"] == status
    if status == "NOT_AVAILABLE":
        assert record["reference_evidence_sha256"] is None
    else:
        # the digest is the one the AUTHORIZED policy names, carried with the status --
        # the parameter above is the fabricated route's own digest, not a constant
        assert record["reference_evidence_sha256"] == \
            built.policy["reference_evidence_sha256"]
        assert record["reference_evidence_sha256"] == hashlib.sha256(
            b"fabricated-reference-evidence").hexdigest()


def test_f05_the_issuance_key_is_not_an_authority_commitment(connected_run):
    """F05 last clause: the key's identity is checked, the commitment is not forged."""
    key = b"I" * 32
    phases = connected.complete_connected_phases(
        connected=connected_run["outcome"], route=connected_run["route"],
        state=_fresh_state(connected_run["root"] / "state_f05d"),
        issuance_key=key, now_utc="2026-12-02T12:00:00Z")
    built = phases["issuance"]
    envelope = phases["issuance"]["envelope"]
    # the key id is the key's digest prefix, and nothing about it is a commitment
    assert envelope["attestation"]["key_id"] == \
        hashlib.sha256(key).hexdigest()[:16]
    assert envelope["attestation"]["key_id"] != \
        connected_run["route"].boundary.anchor_commitment_sha256
    # a different key cannot verify it, and cannot reuse the key id
    with pytest.raises(issuance.IssuanceRefusal):
        issuance.verify_envelope(
            envelope=envelope, issuance_key=b"J" * 32,
            expected_bindings=_bindings_of(envelope))


def test_f05_a_fabricated_record_can_never_be_signed_genuine(connected_run):
    """The genuine signing path refuses a run whose custody and domain are fabricated."""
    outcome = connected_run["outcome"]
    built = issuance.build_final_record(
        completed={"worker_report": outcome["worker_report"],
                   "cleanup": outcome["cleanup"],
                   "completed_at_utc": outcome["completion"]["now_utc"],
                   "reference_status": "NOT_AVAILABLE",
                   "reference_evidence_sha256": None},
        ticket=outcome["ticket"], boundary=connected_run["route"].boundary,
        policy_digest=outcome["ticket"].policy_digest,
        review_record_sha256="5" * 64, test_only=True, native=False)
    with pytest.raises(issuance.IssuanceRefusal) as excinfo:
        issuance.sign_envelope(built=built, issuance_key=b"I" * 32, test_only=False)
    assert excinfo.value.code == issuance.REFUSAL_NOT_GENUINE


# --------------------------------------------------------------------------- #
# F06 — the authenticated supplemental contract, field by field
# --------------------------------------------------------------------------- #

def _supplemental(connected_run):
    phases = connected.complete_connected_phases(
        connected=connected_run["outcome"], route=connected_run["route"],
        state=_fresh_state(connected_run["root"] / "state_f06"),
        issuance_key=b"I" * 32, now_utc="2026-12-02T12:00:00Z")
    return phases["supplemental"]


def test_f06_every_relied_on_field_is_inside_the_supplemental_mac(connected_run):
    supplemental = _supplemental(connected_run)
    document = supplemental["document"]
    assert document["schema_version"] == issuance.SUPPLEMENTAL_SCHEMA
    assert set(document["facts"]) == set(issuance.SUPPLEMENTAL_FIELDS)
    # the fields the orchestrator relies on afterwards are all present
    for field in ("authorization_id", "high_water_seq", "completion_decision",
                  "completion_phase", "started_at_utc", "completed_at_utc",
                  "lane", "artifact_origin", "custody", "test_only",
                  "entry_relative_path", "entry_sha256", "observation_classes",
                  "pid_observed_by_parent", "reference_status",
                  "reference_evidence_sha256", "policy_digest",
                  "review_record_sha256"):
        assert field in document["facts"], field
    assert supplemental["verification"]["supplemental_verified"] is True


@pytest.mark.parametrize("field", list(issuance.SUPPLEMENTAL_FIELDS))
def test_f06_a_single_tampered_field_breaks_the_supplemental_mac(field, connected_run):
    """One field at a time, every field. None is carried outside the MAC."""
    supplemental = _supplemental(connected_run)
    document = json.loads(json.dumps(supplemental["document"]))
    original = document["facts"][field]
    if isinstance(original, bool):
        document["facts"][field] = not original
    elif isinstance(original, int):
        document["facts"][field] = original + 1
    elif isinstance(original, str):
        document["facts"][field] = original + "-tampered"
    elif isinstance(original, dict):
        document["facts"][field] = dict(original, tampered=True)
    else:
        document["facts"][field] = "tampered"
    with pytest.raises(issuance.SupplementalRefusal) as excinfo:
        issuance.verify_supplemental_bindings(
            document=document,
            envelope_digest=supplemental["envelope_sha256"],
            issuance_key=b"I" * 32)
    assert excinfo.value.code in (issuance.REFUSAL_TAMPERED, issuance.REFUSAL_BINDING)


def test_f06_a_supplemental_document_from_another_run_is_refused(connected_run):
    supplemental = _supplemental(connected_run)
    with pytest.raises(issuance.SupplementalRefusal):
        issuance.verify_supplemental_bindings(
            document=supplemental["document"],
            envelope_digest="f" * 64, issuance_key=b"I" * 32)


def test_f06_an_extra_or_missing_field_is_refused(connected_run):
    supplemental = _supplemental(connected_run)
    document = json.loads(json.dumps(supplemental["document"]))
    document["facts"]["surprise"] = True
    with pytest.raises(issuance.SupplementalRefusal):
        issuance.verify_supplemental_bindings(
            document=document,
            envelope_digest=supplemental["envelope_sha256"],
            issuance_key=b"I" * 32)
    document = json.loads(json.dumps(supplemental["document"]))
    document["facts"].pop("reference_status")
    with pytest.raises(issuance.SupplementalRefusal):
        issuance.verify_supplemental_bindings(
            document=document,
            envelope_digest=supplemental["envelope_sha256"],
            issuance_key=b"I" * 32)


def test_f06_the_build_refuses_a_fact_set_that_is_not_closed(connected_run):
    supplemental = _supplemental(connected_run)
    facts = dict(supplemental["document"]["facts"])
    facts["extra"] = 1
    with pytest.raises(issuance.SupplementalRefusal):
        issuance.build_supplemental_bindings(
            facts=facts, envelope_digest=supplemental["envelope_sha256"],
            issuance_key=b"I" * 32)
    truncated = {k: v for k, v in facts.items() if k != "extra"}
    truncated.pop("lane")
    with pytest.raises(issuance.SupplementalRefusal):
        issuance.build_supplemental_bindings(
            facts=truncated, envelope_digest=supplemental["envelope_sha256"],
            issuance_key=b"I" * 32)


# --------------------------------------------------------------------------- #
# F07 — N1-N14 are real: exact codes, production entries, counterfactuals
# --------------------------------------------------------------------------- #

@pytest.fixture(scope="module")
def campaign_report(tmp_path_factory):
    return campaign.run_campaign(
        root=tmp_path_factory.mktemp("v13-campaign"),
        mode=campaign.MODE_PORTABLE)


def test_f07_the_campaign_runs_every_control_and_none_fails(campaign_report):
    assert campaign_report["failures"] == []
    keys = [control["control"] for control in campaign_report["controls"]]
    assert keys == ["N0"] + [f"N{i}" for i in range(1, 15)]


def test_f07_every_executed_control_observed_its_exact_declared_code(campaign_report):
    """No control passes on 'something was raised'."""
    for control in campaign_report["controls"]:
        if control["classification"] not in (campaign.EXECUTED_REFUSAL,
                                             campaign.EXECUTED_PASS):
            continue
        if control["classification"] != campaign.EXECUTED_REFUSAL:
            # a positive observation reports what it saw, not a refusal code
            assert control["passed"] is True
            assert control["detail"]
            continue
        expected = campaign.EXPECTED_CODES.get(control["control"])
        assert expected, control["control"]
        assert control["observed"] in expected, control["control"]
        assert control["passed"] is True


def test_f07_no_control_refuses_by_raising_its_own_code():
    """The V12 defect, pinned in source: no control raises its expected refusal."""
    source = inspect.getsource(campaign)
    for code in ("anchor_manifest_digest_mismatch",
                 "structural_claim_as_measurement",
                 "off_pin_run_never_qualified_as_pinned"):
        assert f'raise CampaignRefusal("{code}"' not in source
        assert f'raise native.NativeRunnerRefusal("{code}"' not in source
    # and the off-pin control does not raise a refusal at all
    n11 = inspect.getsource(campaign._n11_off_pin)
    assert "CampaignRefusal(" not in n11.replace("raise CampaignRefusal", "")
    assert "_observed_pass" in n11


def test_f07_n3_is_not_claimed_off_windows(campaign_report):
    n3 = next(control for control in campaign_report["controls"]
              if control["control"] == "N3")
    assert n3["classification"] == campaign.REQUIRES_NATIVE_WINDOWS
    assert n3["passed"] is False
    assert n3["observed"] == "not_claimed"
    assert n3["detail"]["why"]


def test_f07_n1_is_the_worker_refusing_not_the_campaign(campaign_report):
    n1 = next(control for control in campaign_report["controls"]
              if control["control"] == "N1")
    assert n1["classification"] == campaign.EXECUTED_PASS
    assert n1["detail"]["worker_exit_code"] != 0
    assert n1["detail"]["worker_refusal"] == "anchor_manifest_digest_mismatch"
    assert n1["detail"]["refusal_raised_by"] == "the staged worker program"


def test_f07_n11_reports_what_it_observed(campaign_report):
    n11 = next(control for control in campaign_report["controls"]
               if control["control"] == "N11")
    assert n11["classification"] == campaign.EXECUTED_PASS
    assert n11["detail"]["observed"] in ("OFF_PIN_DOWNGRADED",
                                         "PINNED_HOST_DOWNGRADE_NOT_EXERCISABLE")
    assert "host_pinned" in n11["detail"]


def test_f07_the_campaign_claims_nothing_it_did_not_do(campaign_report):
    assert campaign_report["governance"]["REAL_A2"] == "NOT_RUN"
    assert campaign_report["governance"]["MERGE"] == "HOLD"
    assert campaign_report["host"]["custody"] != "NATIVE_HANDLE_PINNED"
    for claim in ("native Windows execution", "genuine evidence issuance",
                  "any observation of the owner's original artifact"):
        assert claim in campaign_report["not_claimed"]


def test_f07_counterfactual_n1_without_the_worker_refusal_the_control_fails(
        tmp_path, monkeypatch):
    """Remove the refusal N1 observes and the control must FAIL, not pass.

    The guard lives inside the STAGED WORKER (a separate process), so the honest
    counterfactual here is a worker that does not refuse: the control is then required to
    fail, which is what proves it is reading a refusal rather than asserting one.
    """
    real = campaign._run_staged_worker_once

    def worker_that_does_not_refuse(*, stage_dir):
        outcome = real(stage_dir=stage_dir)
        # a zero exit and no refusal code: exactly what a missing guard would produce
        return {"returncode": 0, "report": {}, "stderr": outcome["stderr"]}

    monkeypatch.setattr(campaign, "_run_staged_worker_once",
                        worker_that_does_not_refuse)
    report = campaign.run_campaign(root=tmp_path / "broken",
                                   mode=campaign.MODE_PORTABLE)
    n1 = next(control for control in report["controls"]
              if control["control"] == "N1")
    assert n1["passed"] is False, "the control passed without its guard"
    assert report["failures"]


def test_f07_counterfactual_n14_without_the_projector_the_control_fails(
        tmp_path, monkeypatch):
    """A structural claim, offered as a measurement, is only refused by the projector."""
    real = evidence.require_measured_only

    def permissive(*, cleanup, demanded):
        return {"measured_only": True}          # no check at all

    monkeypatch.setattr(evidence, "require_measured_only", permissive)
    report = campaign.run_campaign(root=tmp_path / "broken14",
                                   mode=campaign.MODE_PORTABLE)
    n14 = next(control for control in report["controls"]
               if control["control"] == "N14")
    assert n14["passed"] is False
    assert n14["observed"] == "not_refused"
    monkeypatch.setattr(evidence, "require_measured_only", real)


def test_f07_counterfactual_an_unrelated_exception_is_not_a_refusal():
    """F07's rule: AttributeError, a name error or a bare Exception is a FAILURE."""
    def broken():
        raise AttributeError("no such function")

    outcome = campaign._expect_refusal("N1", broken,
                                       codes=("anchor_manifest_digest_mismatch",))
    assert outcome.passed is False
    assert outcome.observed == "AttributeError"


# --------------------------------------------------------------------------- #
# F08 — one durable completion point, ten ways to fail
# --------------------------------------------------------------------------- #

FAILURE_SCENARIOS = (
    ("reservation_proof", "state.proof"),
    ("reservation_binding", "state.binding"),
    ("spec_built", "serialize_spec"),
    ("spec_built", "materialize"),
    ("leg_executed", "subprocess"),
    ("report_consumed", "consume_worker_report"),
    ("report_consumed", "report_pid_binding"),
    ("continuity_verified", "verify_capture_continuity"),
    ("cleanup_verified", "measure_cleanup_from_session"),
    ("record_built", "build_intermediate_record"),
)


def _break(monkeypatch, *, where: str, name: str) -> None:
    """Inject exactly one failure into the connected orchestration."""
    class Boom(Exception):
        code = "v13_injected_failure"

    def explode(*args, **kwargs):
        raise Boom("injected")

    if where == "reservation_proof":
        monkeypatch.setattr(candidate.LocalConsumptionState, "proof", explode)
    elif where == "reservation_binding":
        monkeypatch.setattr(candidate.LocalConsumptionState, "binding", explode)
    elif name == "serialize_spec":
        monkeypatch.setattr(native, "serialize_spec", explode)
    elif name == "materialize":
        monkeypatch.setattr(connected, "_materialize_stage", explode)
    elif name == "subprocess":
        monkeypatch.setattr(connected, "run_staged_worker_subprocess", explode)
    elif name == "consume_worker_report":
        monkeypatch.setattr(runner, "consume_worker_report", explode)
    elif name == "report_pid_binding":
        monkeypatch.setattr(native, "report_pid_binding", explode)
    elif name == "verify_capture_continuity":
        monkeypatch.setattr(native, "verify_capture_continuity", explode)
    elif name == "measure_cleanup_from_session":
        monkeypatch.setattr(evidence, "measure_cleanup_from_session", explode)
    elif name == "build_intermediate_record":
        monkeypatch.setattr(runner, "_build_intermediate_record", explode)
    else:                                                # pragma: no cover
        raise AssertionError(name)


@pytest.mark.parametrize("phase,name", FAILURE_SCENARIOS)
def test_f08_each_failure_burns_once_and_is_recorded_once(phase, name, tmp_path,
                                                          monkeypatch):
    """Ten failures: one durable decision each, the reservation never left dangling."""
    built = verification.build_fabricated_route(tmp_path / "route")
    state = candidate.LocalConsumptionState(state_dir=tmp_path / "state")
    _break(monkeypatch, where=phase, name=name)
    with pytest.raises(Exception):
        connected.run_connected_execution(
            route=built, state=state, workdir=tmp_path / "work", python_exe=PYTHON)
    monkeypatch.undo()

    authorization_id = built.authorization["authorization_id"]
    # the authorization is spent, not left reserved
    assert authorization_id not in state.reserved()
    assert authorization_id in state.consumed()
    # and exactly ONE decision was written
    entries = ledger.CompletionLedger(tmp_path / "state").entries()
    assert list(entries) == [authorization_id]
    entry = entries[authorization_id]
    assert entry["decision"] == ledger.BURNED
    assert entry["executed"] is False
    assert entry["phase_index"] <= ledger.PHASES.index(phase)
    # a retry cannot rewrite it
    site = ledger.CompletionSite(state=state, authorization_id=authorization_id,
                                 high_water_seq=1, state_dir=tmp_path / "state")
    with pytest.raises(ledger.LedgerRefusal):
        site.finish(executed=True)


def test_f08_success_commits_exactly_once(connected_run):
    completion = connected_run["outcome"]["completion"]
    assert completion["decision"] == ledger.COMMITTED
    # OPR-01-R1/§13: the terminal phase is the LAST mandatory evidence phase. The
    # assertion used to name ``record_built``, which V13-R3 made a BURN.
    assert completion["phase"] == ledger.PHASES[-1]
    assert completion["phase"] == "execution_declaration_built"
    entries = ledger.CompletionLedger(
        connected_run["state"].state_dir).entries()
    assert len(entries) == 1
    assert list(entries.values())[0]["decision"] == ledger.COMMITTED


def test_f08_a_premature_executed_flag_is_burned_not_committed(tmp_path):
    """'executed' alone is not enough: the whole sequence must have been reached."""
    state = candidate.LocalConsumptionState(state_dir=tmp_path / "state")
    state.reserve(authorization_id="e" * 32, high_water_seq=1,
                  now_utc="2026-12-02T12:00:00Z")
    site = ledger.CompletionSite(state=state, authorization_id="e" * 32,
                                 high_water_seq=1, state_dir=tmp_path / "state")
    site.reached_phase("leg_executed")
    result = site.finish(executed=True)
    assert result["decision"] == ledger.BURNED
    # OPR-01-R1/§13: with the mandatory evidence phases in the contract, the burn is
    # reported against THEM by name -- a strictly more specific refusal than the generic
    # ``incomplete_sequence:`` this test used to expect, and it names what was missing.
    assert result["reason"].startswith("mandatory_evidence_invalid:")
    for phase in ledger.MANDATORY_EVIDENCE_PHASES:
        assert phase in result["reason"]
    assert "e" * 32 in state.consumed()


def test_f08_a_second_finish_is_refused(tmp_path):
    state = candidate.LocalConsumptionState(state_dir=tmp_path / "state")
    state.reserve(authorization_id="f" * 32, high_water_seq=1,
                  now_utc="2026-12-02T12:00:00Z")
    site = ledger.CompletionSite(state=state, authorization_id="f" * 32,
                                 high_water_seq=1, state_dir=tmp_path / "state")
    site.reached_phase("record_built")
    site.finish(executed=True)
    with pytest.raises(ledger.LedgerRefusal) as excinfo:
        site.finish(executed=False)
    assert excinfo.value.code == ledger.REFUSAL_COMPLETION_NOT_LEDGERED


def test_f08_a_second_process_cannot_re_decide(tmp_path):
    """The ledger is the authority even for a fresh object over the same directory."""
    state = candidate.LocalConsumptionState(state_dir=tmp_path / "state")
    state.reserve(authorization_id="a" * 32, high_water_seq=1,
                  now_utc="2026-12-02T12:00:00Z")
    first = ledger.CompletionSite(state=state, authorization_id="a" * 32,
                                  high_water_seq=1, state_dir=tmp_path / "state")
    # OPR-01-R1/§13: reach the FULL declared sequence, so the first decision really is
    # COMMITTED. The test used to stop at ``record_built``, which the accepted R3
    # contract burns -- and then asserted the detail said "committed".
    _reach_the_full_sequence(first)
    assert first.finish(executed=True)["decision"] == ledger.COMMITTED
    second = ledger.CompletionSite(state=state, authorization_id="a" * 32,
                                   high_water_seq=1, state_dir=tmp_path / "state")
    _reach_the_full_sequence(second)
    with pytest.raises(ledger.LedgerRefusal) as excinfo:
        second.finish(executed=False)
    assert "already_committed" in excinfo.value.detail
    assert ledger.CompletionLedger(tmp_path / "state").decision_for(
        "a" * 32)["decision"] == ledger.COMMITTED


def test_f08_a_tampered_ledger_is_refused(tmp_path):
    path = tmp_path / "completion_ledger.json"
    path.write_text(json.dumps({"schema_version": ledger.LEDGER_VERSION,
                                "entries": {},
                                "extra": "field"}))
    with pytest.raises(ledger.LedgerRefusal) as excinfo:
        ledger.CompletionLedger(tmp_path).entries()
    assert excinfo.value.code == ledger.REFUSAL_COMPLETION_NOT_LEDGERED


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #

def _tmpdir() -> str:
    import tempfile
    return tempfile.mkdtemp(prefix="v13-test-")


def _fresh_state(path: Path) -> Any:
    return candidate.LocalConsumptionState(state_dir=path)


def _bindings_of(envelope) -> dict:
    return {field: envelope["bindings"][field]
            for field in issuance.BINDING_FIELDS}


def _clean_cleanup() -> dict:
    return {"files_written": 0, "persistent_files_remaining": 0,
            "processes_left": 0, "buffers_released": True,
            "worker_exit_code": 0, "worker_exit_code_zero": True,
            "database_opened": False}


def _minimal_report(route) -> dict:
    return {"status": "EXECUTED", "custody": "SIMULATED_CAPTURE_BYTES",
            "identity": dict(route.identity), "sibling_sha256s": dict(
                candidate.authenticate_capture(captured=route.captured,
                                               boundary=route.boundary)[1]),
            "runtime": dict(verification.REQUIRED_PINS),
            "controls": {"single_deserialization": True,
                         "single_loader_invocation": True,
                         "no_pathname_fallback": True,
                         "fixture_inventory_complete": True,
                         "repeatability_passed": True,
                         "exact_coalition_count": True,
                         "additivity_passed": True,
                         "calibration_check_passed": True,
                         "shap_sum_check_passed": True,
                         "lime_policy_passed": True,
                         "research_only_eligibility": True,
                         "discrepancy_within_tolerance": True,
                         "scientific_requested": True,
                         "runtime_measured_inside_worker": True},
            "authorization": {"verified_inside_worker": True},
            "refusal_controls": {"passed": True},
            "continuity": {"identity_matches": True},
            "trace": {"deserializations": 1, "loader_invocations": 1},
            "science": {}, "worker_pid": 1}


def _minimal_ticket(route) -> Any:
    from types import SimpleNamespace
    marker, siblings = candidate.authenticate_capture(
        captured=route.captured, boundary=route.boundary)
    return SimpleNamespace(authorization_id="3f1c9d20-7b4e-4c8a-9d51-0e2a6b7c8d91",
                           high_water_seq=1, lane="contemporary_empirical",
                           artifact_origin="historical_artifact",
                           artifact_identity=dict(route.identity),
                           sibling_sha256s=dict(siblings), marker_sha256=marker,
                           policy_digest="4" * 64, registry_id="r",
                           test_boundary=True)


class _Routed:
    """A route with the lane and reservation a real run would carry."""

    def __init__(self, route):
        self._route = route
        self.ticket = __import__("types").SimpleNamespace(
            lane="contemporary_empirical")
        self.high_water = 1
        self.reservation_proof = {"authorization_id": "a", "high_water_seq": 1}
        self.reservation_binding = {"authorization_id": "a", "high_water_seq": 1}

    def empirical_anchors(self):
        return runner.route_anchor_documents(self._route)

    def __getattr__(self, name):
        return getattr(self._route, name)
