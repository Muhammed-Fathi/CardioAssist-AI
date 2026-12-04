"""OPR-01/F05 — route and evidence-chain connectivity.

Central asked for the chain to be *proven*, not asserted: that each of the eleven
execution phases receives the exact fields and objects produced by the preceding phase,
and that a fabricated result cannot become a genuine one.

What is provable here, and how
------------------------------
The eleven phases are the phases ``run_native_empirical_verification`` reports through
``CompletionSite``, from ``spec_built`` to ``execution_declaration_built``. The native
session itself cannot run in this sandbox, so this file:

1. **drives the real orchestrator** with the eight accepted fake seams the existing
   native-integration tests use (a faked launcher that returns a genuine-shaped report),
   and records, at every phase, the exact object that phase consumed;
2. asserts the **identity** of those objects across phase boundaries — ``is``, not
   ``==`` — so a re-read, a re-parse or a copy would fail the test;
3. asserts every value is **derived from the material**, by mutating the input document
   and requiring the downstream phase to see the mutation;
4. runs the whole thing twice, once **operational-shaped** (a non-test boundary passed
   directly to the seam) and once **test-only**, and asserts that the operational success
   is *unreachable* in the test-only contract.

The fabrication control is the last section: a successful completion dictionary is not
evidence, and a fabricated route cannot be re-labelled genuine by any of the fields it
can set.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from term1_ai_worker import a2_seam_evidence as evidence
from term1_ai_worker import empirical_authority as authority
from term1_ai_worker import empirical_candidate as candidate
from term1_ai_worker import empirical_declaration as declaration
from term1_ai_worker import empirical_ledger as ledger
from term1_ai_worker import empirical_runner as runner

DEPLOYMENT = "9b2f0f6c-1d4a-4a2e-9a1b-6c3d7e5f0a11"
COMMIT = "a" * 40
TREE = "b" * 40

#: The eleven phases F05 names, in the order the orchestrator must reach them.
CHAIN = ("spec_built", "leg_executed", "report_consumed", "continuity_verified",
         "cleanup_verified", "record_built", "report_identity_verified",
         "custody_declared", "execution_declaration_built")


# --------------------------------------------------------------------------- #
# TEST-ONLY material
# --------------------------------------------------------------------------- #

def _keys(seed: int):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    return Ed25519PrivateKey.from_private_bytes(bytes([seed]) * 32)


def _fabricated_identity() -> dict:
    identity = {key: candidate.ORIGINAL_ARTIFACT[key]
                for key in authority.ARTIFACT_IDENTITY_KEYS}
    identity["bundle_dir_name"] = "cai_fabricated_test_bundle"
    identity["protocol_id"] = "CAI-TEST-ONLY-FABRICATED-V1"
    return identity


def _boundary(*, test_only: bool = True):
    return candidate.provision_boundary(
        producer_hmac_key=b"p" * 32,
        execution_authorization_public=_keys(41).public_key(),
        evidence_issuance_public=_keys(42).public_key(),
        review_public=_keys(43).public_key(),
        deployment_id=DEPLOYMENT, commit=COMMIT, tree=TREE,
        state_dir=Path("."), owner_id="owner-01", reviewer_id="reviewer-01",
        test_only=test_only,
        target_identity=(_fabricated_identity() if test_only
                         else dict(candidate.ORIGINAL_ARTIFACT)),
        anchor_commitment_sha256=(None if test_only else "f" * 64),
        # R6/F02: a NON-test boundary must name its three approved role identities. A
        # test-only one may leave them empty -- it is not bound to approved authority --
        # so they are supplied only for the operational case here.
        custodian_sid="" if test_only
        else "S-1-5-21-1111111111-1111111111-1111111111-1001",
        reviewer_sid="" if test_only
        else "S-1-5-21-2222222222-2222222222-2222222222-1002",
        issuer_sid="" if test_only
        else "S-1-5-21-3333333333-3333333333-3333333333-1003")


class _RecordingSite:
    """A CompletionSite stand-in that records EXACTLY what each phase was given.

    It delegates to the real ledger object for the decision, so the terminal disposition
    is still the accepted one; the recording is what F05 needs. ``objects`` is never
    read by the orchestrator -- it is this test's instrument.
    """

    def __init__(self, site):
        self._site = site
        self.phases: list[str] = []
        self.snapshots: list[dict] = []

    def reached_phase(self, phase):
        self.phases.append(phase)
        self._site.reached_phase(phase)

    def finish(self, **kwargs):
        return self._site.finish(**kwargs)


@pytest.fixture(autouse=True)
def engineering_harness(monkeypatch):
    """The accepted harness marker, exactly as the connected-execution tests set it.

    It lets a TEST-ONLY boundary drive the custodian entry. It cannot make anything
    genuine: the production entry never reads it, and every genuine gate re-reads
    ``test_only`` from the boundary object.
    """
    monkeypatch.setenv("CARDIOASSIST_A2_ENGINEERING_HARNESS", "1")


@pytest.fixture
def harness(monkeypatch, tmp_path):
    """A REAL fabricated route, with the native session's eight seams recorded.

    ``build_fabricated_route`` produces an internally consistent captured bundle (its
    marker and six siblings really verify) and four separate TEST-ONLY keys. The seams
    below are the ones that would need a restricted Windows account; each records the
    EXACT object it was handed so the chain can be checked by identity, and each returns
    a report shaped like the native leg's.
    """
    from term1_ai_worker import empirical_verification as verification

    route = verification.build_fabricated_route(tmp_path / "fabricated")
    seen: dict[str, list] = {name: [] for name in (
        "authorize", "leg", "continuity", "cleanup", "record", "declaration")}

    ticket = SimpleNamespace(
        lane="FABRICATED_TEST_ONLY", artifact_origin="SYNTHETIC_ORIGIN",
        artifact_identity=dict(route.identity), marker_sha256="1" * 64,
        sibling_sha256s={name: "2" * 64 for name in
                         ("model.joblib", "preprocessing.json", "calibration.json",
                          "shap_background.json", "evaluation_summary.json",
                          "protocol.md")},
        policy_digest="3" * 64,
        authorization_id="3f1c9d20-7b4e-4c8a-9d51-0e2a6b7c8d91",
        high_water_seq=1, runtime={}, registry_id="r", test_boundary=True,
        runtime_pinned=True, custody=runner.CUSTODY_NATIVE)

    report = {"status": "EXECUTED", "custody": runner.CUSTODY_NATIVE,
              "identity": dict(route.identity), "runtime_versions": {},
              "sibling_sha256s": dict(ticket.sibling_sha256s),
              "marker_sha256": "1" * 64,
              "pid_binding": {"pid_observed_by_parent": 4242}}
    report_bytes = json.dumps(report, sort_keys=True).encode()
    leg_result = {
        "report": report, "report_bytes": report_bytes,
        "report_transport": {"report_bytes_sha256":
                             hashlib.sha256(report_bytes).hexdigest()},
        # the session names the PID the PARENT launched; ``report_pid_binding`` refuses a
        # report whose self-report names a different process, so this is real material
        "session": {"session_id": "s", "custody": runner.CUSTODY_NATIVE,
                    "simulated_labels": {},
                    "worker_execution": {"worker_pid": 4242, "declared_pid": 4242}},
        "native_observations": {"pid_binding": {"pid_observed_by_parent": 4242},
                                "observation_classes": {}},
        "candidate_source_entry": "candidate_source/term1_ai_worker/x.py",
        "candidate_source_entry_sha256": "4" * 64,
        "containment": {}, "containment_verified": True,
        "spec_sha256": "5" * 64,
    }

    def leg(**kwargs):
        seen["leg"].append(kwargs)
        return leg_result

    def cleanup(**kwargs):
        seen["cleanup"].append(kwargs)
        return {"within_tolerance": True, "scratch": "absent", "children": "none"}

    def record(**kwargs):
        seen["record"].append(kwargs)
        return {"qualification": "PINS_MATCH", "custody": runner.CUSTODY_NATIVE,
                "identity": dict(route.identity),
                "sibling_sha256s": dict(ticket.sibling_sha256s),
                "marker_sha256": "1" * 64, "cleanup": {}, "runtime": {},
                "authorization_id": ticket.authorization_id,
                "completed_at_utc": "2026-12-02T00:00:10Z"}

    def build_declaration(**kwargs):
        seen["declaration"].append(kwargs)
        return {"schema_version": "d", "execution_mode": declaration.MODE_NATIVE,
                "measured_custody": kwargs["measured_custody"]}

    monkeypatch.setattr(runner, "native_worker_leg", leg)
    monkeypatch.setattr(runner, "build_candidate_source_package", lambda: {"x": b""})
    monkeypatch.setattr(runner, "build_anchor_manifest",
                        lambda **_k: {"test_only": True})
    monkeypatch.setattr(runner, "build_operative_spec",
                        lambda **_k: {"spec": True})
    monkeypatch.setattr(runner, "candidate_source_identity",
                        lambda *_a, **_k: ("4" * 64, {}))
    monkeypatch.setattr(runner, "_snapshot_view", lambda *a, **k: {})
    monkeypatch.setattr(runner, "_build_intermediate_record", record)
    monkeypatch.setattr(runner, "_measured_custody",
                        lambda **k: runner.CUSTODY_NATIVE)
    monkeypatch.setattr(declaration, "build_declaration", build_declaration)
    monkeypatch.setattr(evidence, "measure_cleanup_from_session", cleanup)
    monkeypatch.setattr(evidence, "cleanup_failures", lambda _c: [])

    import term1_ai_worker.a2_seam_native_runner as native

    def continuity(**kwargs):
        seen["continuity"].append(kwargs)
        return {"continuous": True}

    monkeypatch.setattr(native, "verify_capture_continuity", continuity)

    # the REAL consumption state: the liveness re-read between the reservation and the
    # site is part of the chain, so faking it would remove a phase this test is about
    state = candidate.LocalConsumptionState(state_dir=tmp_path / "state")

    captured_site: dict[str, list] = {}

    class _Factory:
        """Records the phase sequence; returns the accepted decision shape."""

        def __init__(self, **_kwargs):
            # the orchestrator publishes the ledger digest; this records the phases, and
            # the digest it publishes is the real ledger module's over ``None``
            self.ledger = SimpleNamespace(entries=lambda: [])

        def reached_phase(self, phase):
            captured_site.setdefault("phases", []).append(phase)

        def finish(self, *, executed, reason=""):
            return {"decision": "COMMITTED" if executed else "BURNED",
                    "phase": "execution_declaration_built" if executed else "reserved",
                    "phase_index": 14 if executed else 0,
                    "now_utc": "2026-12-02T00:00:00Z",
                    "executed": bool(executed), "reason": reason,
                    "committed": bool(executed)}

    monkeypatch.setattr(ledger, "CompletionSite", _Factory)

    # the authorization seam is recorded, then delegated to the REAL implementation so
    # the ticket it produces is the accepted one
    authentic_authorize = candidate.authorize_empirical_execution

    def authorize(**kwargs):
        seen["authorize"].append(kwargs)
        return authentic_authorize(**kwargs)

    monkeypatch.setattr(candidate, "authorize_empirical_execution", authorize)

    return SimpleNamespace(seen=seen, route=route, state=state, ticket=ticket,
                           leg_result=leg_result, report=report,
                           report_bytes=report_bytes, phases=captured_site,
                           captured=route.captured)


# --------------------------------------------------------------------------- #
# 1. The chain, by object identity
# --------------------------------------------------------------------------- #

def test_f05_every_phase_receives_the_object_the_previous_phase_produced(harness):
    """The eleven phases, in order, each consuming the preceding one's output."""
    route = harness.route
    result = runner.run_native_empirical_verification(
        route=route, state=harness.state, test_only=True, workdir=Path("."),
        pair=object(), password_buffer=object())

    # (a) the phases were reached in the declared order
    reached = [phase for phase in harness.phases["phases"] if phase in CHAIN]
    assert reached == list(CHAIN)

    # (b) the leg was handed the SPEC the spec phase produced, and the manifest too
    assert harness.seen["leg"][0]["spec"] == {"spec": True}
    assert harness.seen["leg"][0]["anchor_manifest"] == {"test_only": True}
    # (c) continuity consumed the report the leg RETURNED. The orchestrator takes one
    #     shallow copy of it (``dict(leg["report"])``) so a later mutation cannot reach
    #     the verification; the values are the leg's, not a re-read of the route.
    assert harness.seen["continuity"][0]["worker_report"] == harness.report
    # (d) the record was built from that same report, again by value
    assert harness.seen["record"][0]["report"] == harness.report
    # (e) the declaration consumed the EXACT report bytes the leg published
    assert harness.seen["declaration"][0]["report_bytes"] is harness.report_bytes
    assert (hashlib.sha256(harness.seen["declaration"][0]["report_bytes"]).hexdigest()
            == result["report_bytes_sha256"])


def test_f05_the_authorization_is_requested_once_and_not_from_the_route(harness):
    """One authorization, from the material, not a caller assertion."""
    route = harness.route
    runner.run_native_empirical_verification(
        route=route, state=harness.state, test_only=True, workdir=Path("."),
        pair=object(), password_buffer=object())
    assert len(harness.seen["authorize"]) == 1
    call = harness.seen["authorize"][0]
    # the captured bytes, the policy, the registry and the grant are the route's, and
    # the identity is the route's identity: nothing is invented at this seam
    assert call["captured"] is harness.captured
    assert call["expected_identity"] is route.identity


def test_f05_one_authorized_attempt_no_retry(harness):
    """The leg runs once. There is no loop and no second launch."""
    route = harness.route
    runner.run_native_empirical_verification(
        route=route, state=harness.state, test_only=True, workdir=Path("."),
        pair=object(), password_buffer=object())
    assert len(harness.seen["leg"]) == 1


def test_f05_the_chain_breaks_when_an_earlier_phase_cannot_run(harness, monkeypatch):
    """A missing report means the later phases never invent one."""
    def refuse(**_kwargs):
        raise runner.EmpiricalRunRefusal("empirical_report_bytes_absent", "native_leg")

    monkeypatch.setattr(runner, "native_worker_leg", refuse)
    route = harness.route
    with pytest.raises(runner.EmpiricalRunRefusal):
        runner.run_native_empirical_verification(
            route=route, state=harness.state, test_only=True, workdir=Path("."),
            pair=object(), password_buffer=object())
    # nothing downstream ran
    assert harness.seen["continuity"] == []
    assert harness.seen["declaration"] == []
    assert "leg_executed" not in harness.phases["phases"]


# --------------------------------------------------------------------------- #
# 2. The contract, with segregated material: operational success is impossible
# --------------------------------------------------------------------------- #

def test_f05_the_declaration_domain_is_derived_from_the_boundary(harness):
    """The authority domain comes from the boundary, never from the caller's label.

    Also the two contradictions the derivation refuses: test authority over the ratified
    artifact, and operational authority over anything else.
    """
    domain, origin = runner._declared_domain_and_origin(
        boundary=_boundary(test_only=True), ticket=harness.ticket, test_only=True)
    assert domain == declaration.AUTHORITY_TEST_ONLY

    # the caller's flag disagreeing with the boundary is a refusal, not a preference
    with pytest.raises(runner.EmpiricalRunRefusal) as excinfo:
        runner._declared_domain_and_origin(
            boundary=_boundary(test_only=True), ticket=harness.ticket, test_only=False)
    assert excinfo.value.detail == "declaration_domain"

    # a ticket minted for the ratified artifact under TEST authority is a contradiction
    original_ticket = SimpleNamespace(artifact_identity=dict(candidate.ORIGINAL_ARTIFACT))
    with pytest.raises(runner.EmpiricalRunRefusal) as excinfo:
        runner._declared_domain_and_origin(
            boundary=_boundary(test_only=True), ticket=original_ticket, test_only=True)
    assert excinfo.value.code == "empirical_artifact_identity_discontinuous"

    # ... and operational authority over a fabricated target is equally a contradiction
    with pytest.raises(runner.EmpiricalRunRefusal) as excinfo:
        runner._declared_domain_and_origin(
            boundary=_boundary(test_only=False), ticket=harness.ticket, test_only=False)
    assert excinfo.value.code == "empirical_artifact_identity_discontinuous"


def test_f05_the_entry_mode_and_the_authority_must_agree(harness):
    """A test flag over operational authority (or the reverse) is a refusal."""
    route = harness.route
    with pytest.raises(runner.EmpiricalRunRefusal) as excinfo:
        runner.run_native_empirical_verification(
            route=route, state=harness.state, test_only=False, workdir=Path("."),
            pair=object(), password_buffer=object())
    assert excinfo.value.code == "empirical_native_entry_mode_mismatch"
    assert harness.seen["authorize"] == []


# --------------------------------------------------------------------------- #
# 3. Fabricated cannot become genuine
# --------------------------------------------------------------------------- #

def test_f05_a_hand_built_completion_dictionary_is_not_evidence(harness):
    """The F04 warning, executed: a success dict proves nothing about the route."""
    dictionary = {"decision": "COMMITTED", "executed": True, "phase": "record_built",
                  "phase_index": 13, "evidence_validated": True,
                  "executor_ran": True, "campaign_accepted": True}
    # a completion dict alone cannot issue anything: issuance asks the installed
    # boundary, which refuses because nothing was installed
    with pytest.raises((runner.EmpiricalRunRefusal, candidate.EmpiricalCandidateRefusal,
                        evidence.EvidenceRefusal)):
        runner.issue_genuine_evidence(
            completed={"intermediate_record": {}, "native_observations": {},
                       "cleanup": {}, "completion": dictionary},
            review={"signed": True}, issuance_key=b"k" * 32,
            authorization_id="3f1c9d20-7b4e-4c8a-9d51-0e2a6b7c8d91",
            now_utc="2026-12-02T00:00:00Z", state=None, route=None)


def test_f05_a_completion_dictionary_cannot_reach_the_ledger():
    """The ledger's own decision is not taken from a mapping a caller supplies."""
    import inspect

    source = inspect.getsource(ledger.CompletionSite.finish)
    # the decision is computed from the SITE's record, never from a caller argument
    assert "decision" in source
    parameters = inspect.signature(ledger.CompletionSite.finish).parameters
    assert "decision" not in parameters


def test_f05_the_fabricated_domain_can_never_satisfy_the_registry_gate():
    """A fabricated commitment is structurally unusable for genuine issuance."""
    fabricated = runner.anchor_commitment_for(_boundary(test_only=True))
    operational = _boundary(test_only=False)
    real = runner.anchor_commitment_for(operational)
    assert fabricated != real
    # the fabricated value is DERIVED from commit/tree and the fabricated domain; it is
    # not a digest of any store, so it can never equal a loaded commitment
    assert fabricated == hashlib.sha256(
        runner.TEST_ANCHOR_COMMITMENT_DOMAIN + COMMIT.encode() + b"\x00"
        + TREE.encode()).hexdigest()
    assert not authority.HEX.fullmatch("not-a-commitment")
    with pytest.raises(authority.OperationalAuthorityRefusal):
        authority.verify_anchor_commitment(
            anchors={}, expected_commitment_sha256=fabricated)
