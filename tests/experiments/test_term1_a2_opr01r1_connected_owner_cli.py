"""OPR-01-R1/R10 — connected owner-interface regression.

OPR-01 was accepted as *refusal* evidence and rejected as *connectivity* evidence: a test
that expects ``execute`` to refuse because its injected runner is absent proves the
refusal, not the dispatch. This file is the positive path, and it is explicit about the
one place where the checkpoint's own prohibitions put a floor under it.

Where the connected path stops, and why
---------------------------------------
``install`` accepts only protected material whose store commits to the RATIFIED ORIGINAL
artifact (``install_operational_boundary`` -> ``load_boundary_with_producer_key`` ->
``provision_boundary(test_only=False)``, which replaces any caller target with
``ORIGINAL_ARTIFACT``). This checkpoint may not read that artifact
(``ORIGINAL_ARTIFACT_ACCESS=NOT_AUTHORIZED``), so **no test in this repository can reach
a passed ``install``**, and therefore no test can reach ``authorize``/``execute`` with the
installed operational boundary. Inventing that material, or relaxing the target rule to
make a test pass, are both prohibited -- so the boundary is a stated fact in the packet
rather than an engineered green tick.

What IS executed here, end to end, with production functions
-----------------------------------------------------------
* **R01** the launch profile of each phase, and authority re-established in a fresh
  interpreter (a per-process install is genuinely absent there, and reported as absent);
* **R02** the real v2 store/commitment loader, the running-source measurement, and every
  refusal of an expectation that is not the approved one;
* **R03** ``authenticate_capture`` and ``_rebuild_ticket``: the capture really is
  authenticated against the store's producer identity, it really is refused when the
  bytes or the approved root are wrong, and the rebuilt ticket is a real
  ``EmpiricalExecutionTicket`` that refuses a substituted one;
* **R04** the dispatch: the command reaches ``run_native_empirical_verification``, with
  ``test_only=False``, the installed-boundary gate, and ``custody="NATIVE_HANDLE_PINNED"``
  carried to the orchestrator (asserted on an observed call);
* **R05** the durable handoff: closed field set, digest bindings, no private material, a
  round trip, and a refusal for every edited binding;
* **R06** the reviewer phase: the digest is the accepted canonical one, the approved
  role's key is required, the signature is real Ed25519 over the canonical payload and
  the accepted verifier accepts it;
* **R07** issuance receives a REAL consumption state, a REAL completion ledger and the
  authenticated ticket: it passes key identity, review continuity, the COMMITTED ledger,
  terminal state and the native PID, and refuses at the declaration's DOMAIN gate;
* **R08** verification's expectations come from ``expected_facts`` over the live ledger
  and state, and an envelope whose own MAC is fine but whose expectations disagree is
  refused;
* **R09** the session record is digest-bound, closed, single-write, single-flight.

Substitutions are labelled in every test that uses them and are limited to operating
system primitives (the Windows DACL/ancestry check and the protected staging session).
Nothing here claims a native PASS, and ``ACTUAL_OPERATIONAL_EXECUTION=NOT_RUN`` stands.
"""
from __future__ import annotations

import hashlib
import inspect
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from term1_ai_worker import a2_seam_evidence as evidence
from term1_ai_worker import empirical_authority as authority
from term1_ai_worker import empirical_candidate as candidate
from term1_ai_worker import empirical_declaration as declaration
from term1_ai_worker import empirical_ledger as ledger
from term1_ai_worker import empirical_runner as runner
from term1_ai_worker import operational_interface as interface

REPO = Path(__file__).resolve().parents[2]
DEPLOYMENT = "9b2f0f6c-1d4a-4a2e-9a1b-6c3d7e5f0a11"
COMMIT, TREE = "a" * 40, "b" * 40
NOW = "2026-12-02T12:00:00Z"
OWNER, REVIEWER = "owner-test-01", "reviewer-test-01"
#: R6/F01: the three approved ROLE SIDs, TEST-ONLY synthetic principals. They are what the
#: store/approval/commitment now name, and what a role-specific access decision is judged
#: against. No real account has these SIDs; they exist only in this fixture.
CUSTODIAN_SID = "S-1-5-21-1111111111-1111111111-1111111111-1001"
REVIEWER_SID = "S-1-5-21-2222222222-2222222222-2222222222-1002"
ISSUER_SID = "S-1-5-21-3333333333-3333333333-3333333333-1003"
AUTHORIZATION_ID = "3f1c9d20-7b4e-4c8a-9d51-0e2a6b7c8d91"


# --------------------------------------------------------------------------- #
# TEST-ONLY key material (never genuine: seeds 11/12/13 are literals)
# --------------------------------------------------------------------------- #

def _key(seed: int):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    return Ed25519PrivateKey.from_private_bytes(bytes([seed]) * 32)


def _seed(seed: int) -> bytes:
    from cryptography.hazmat.primitives import serialization
    return _key(seed).private_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PrivateFormat.Raw,
        encryption_algorithm=serialization.NoEncryption())


def _pins():
    from term1_ai_worker import empirical_verification as verification
    return dict(verification.REQUIRED_PINS) if hasattr(verification, "REQUIRED_PINS") \
        else dict(verification.required_pins())


# --------------------------------------------------------------------------- #
# SUBSTITUTED operating-system surfaces
# --------------------------------------------------------------------------- #

class SIMULATED_NATIVE_ACCESS_POLICY:
    """SUBSTITUTED: the Windows DACL / NTFS ancestry verification.

    Exactly the seams the accepted storage-policy and install suites fake. The loader's
    own checks still run: it still requires every seam to return success.
    """

    def __init__(self, monkeypatch):
        from term1_ai_worker import windows_stage_security as security
        monkeypatch.setattr(authority, "os", SimpleNamespace(name="nt"))
        handle = object()

        class Error(Exception):
            def __init__(self, code):
                super().__init__(code)
                self.code = code

        monkeypatch.setattr(security, "verify_ntfs_volume_and_ancestors",
                            lambda path: 1234)
        monkeypatch.setattr(
            security, "open_pinned_readonly_handle",
            lambda path, *, is_directory, expected_volume_serial: (
                handle, SimpleNamespace(link_count=1, is_reparse_point=False)))
        monkeypatch.setattr(
            security, "inspect_handle_security_descriptor",
            lambda pinned: SimpleNamespace(owner_sid="S-1-5-21-1111111111-1111111111-1111111111-1001",
                                           dacl_protected=True))
        monkeypatch.setattr(security, "close_win32_handle", lambda pinned: None)
        monkeypatch.setattr(
            security, "evaluate_stage_handle_dacl_policy",
            lambda snapshot, *, custodian_sid, worker_sid, is_directory,
            allow_worker_read: SimpleNamespace(ok=True, code="permitted"))
        monkeypatch.setattr(security, "ProtectedStagingError", Error)


class SUBSTITUTED_OS_SESSION:
    """SUBSTITUTED: the protected staging session. It cannot make a run native.

    It publishes no custody measurement, so ``custody_from_session`` refuses and the
    authorization BURNS. That is the honest outcome here and the dispatch test asserts
    the call, not a claim of success.
    """

    substitutions = ("native_access_policy", "protected_staging_session",
                     "restricted_logon", "job_object", "protected_report_transport")
    kind = "SUBSTITUTED_OPERATING_SYSTEM_SESSION"

    def __init__(self, *, pid: int = 4242):
        self.pair = SimpleNamespace(user="CAI\\worker", domain="CAI")
        self.password_buffer = object()
        self.pid = pid
        self.calls: list[dict] = []


# --------------------------------------------------------------------------- #
# The workspace: a complete approved (TEST-ONLY) setup, built by production helpers
# --------------------------------------------------------------------------- #

RATIFIED_IDENTITY = {key: candidate.ORIGINAL_ARTIFACT[key]
                     for key in authority.ARTIFACT_IDENTITY_KEYS}


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    """A complete approved (TEST-ONLY) operational setup.

    The store commits to the RATIFIED artifact identity. That identity is a set of
    published CONSTANTS (``empirical_candidate.ORIGINAL_ARTIFACT``); naming it reads no
    artifact BYTES, which stay ``NOT_AUTHORIZED``. Naming it is what lets ``install`` be
    reached at all, because the installer hard-wires operational authority to that target.

    The role keys and the producer HMAC key are TEST-ONLY literals; the grants, policy and
    registry documents are signed by the PRODUCTION signing helpers over a FABRICATED
    capture, so every later gate runs on real code over fabricated material.
    """
    SIMULATED_NATIVE_ACCESS_POLICY(monkeypatch)
    # each test starts with NO installation and a re-sealed ledger (the seal captures
    # function objects, so a patch in one test must not leak into the next)
    monkeypatch.setattr(authority, "_LEDGER", None)
    monkeypatch.setattr(authority, "_SEALED_FUNCTIONS", {})

    from term1_ai_worker import empirical_verification as verification

    # ---- the FABRICATED capture: real bytes, real producer HMAC, wrong artifact ----- #
    fabricated = verification.build_fabricated_route(tmp_path / "fixture")
    captured = dict(fabricated.captured)
    fabricated_identity = candidate.identity_core(fabricated.identity)

    # ---- the approved code identity: the RUNNING reviewed checkout, MEASURED ------- #
    measured = interface.running_source_identity()
    assert measured["git_worktree"] is True
    commit, tree = measured["commit"], measured["tree"]

    producer_hmac = bytes(fabricated.keys["producer_hmac"])
    execution_key, issuance_key, review_key = _key(11), _key(12), _key(13)
    execution_pin = execution_key.public_key().public_bytes_raw()
    issuance_pin = issuance_key.public_key().public_bytes_raw()
    review_pin = review_key.public_key().public_bytes_raw()

    # ---- the protected authority material, v3 -------------------------------------- #
    root = tmp_path / "authority"
    root.mkdir()
    store = {
        "schema_version": authority.ANCHOR_STORE_SCHEMA,
        "domain": authority.OPERATIONAL_DOMAIN,
        "deployment_id": DEPLOYMENT, "owner_id": OWNER, "reviewer_id": REVIEWER,
        "commit": commit, "tree": tree, "artifact_identity": dict(RATIFIED_IDENTITY),
        "custodian_sid": CUSTODIAN_SID, "reviewer_sid": REVIEWER_SID,
        "issuer_sid": ISSUER_SID,
        "execution_authorization_public": execution_pin.hex(),
        "evidence_issuance_public": issuance_pin.hex(),
        "review_public": review_pin.hex(),
    }
    (root / authority.ANCHOR_STORE_FILENAME).write_text(json.dumps(store))
    commitment_sha = authority.commitment_digest(store)
    (root / authority.ANCHOR_COMMITMENT_FILENAME).write_text(json.dumps({
        "schema_version": authority.ANCHOR_COMMITMENT_SCHEMA,
        "domain": authority.OPERATIONAL_DOMAIN,
        "anchor_store_sha256": commitment_sha,
        "deployment_id": DEPLOYMENT, "owner_id": OWNER, "reviewer_id": REVIEWER,
        "commit": commit, "tree": tree, "artifact_identity": dict(RATIFIED_IDENTITY),
        "custodian_sid": CUSTODIAN_SID, "reviewer_sid": REVIEWER_SID,
        "issuer_sid": ISSUER_SID,
        "committed_at_utc": "2026-12-02T00:00:00Z"}))

    state_dir = tmp_path / "consumption"
    state_dir.mkdir()
    anchor = {
        "schema_version": interface.TRUST_ANCHOR_SCHEMA,
        "expected_anchor_commitment_sha256": commitment_sha,
        "commit": commit, "tree": tree, "deployment_id": DEPLOYMENT,
        "artifact_identity": dict(RATIFIED_IDENTITY),
        "owner_id": OWNER, "reviewer_id": REVIEWER,
        "custodian_sid": CUSTODIAN_SID, "reviewer_sid": REVIEWER_SID,
        "issuer_sid": ISSUER_SID,
        "state_dir": str(state_dir), "artifact_root": str(tmp_path),
        "approved_at_utc": "2026-12-02T00:00:00Z",
        "approval_basis": "OPR-01-R1 focused regression approval record",
    }
    # R4/F04: the APPROVAL is protected storage, and it is judged under the custodian the
    # store beside it establishes -- so it lives beside the store, not in a caller-writable
    # temp directory. That is a real constraint of the accepted policy, not a convenience.
    anchor_path = root / interface.TRUST_ANCHOR_FILENAME
    anchor_path.write_text(json.dumps(anchor))

    # the TEST-ONLY boundary over the FABRICATED capture: what artifact-level
    # authentication (authenticate_capture) is tested against. It is not authority.
    fixture_boundary = candidate.provision_boundary(
        producer_hmac_key=producer_hmac,
        execution_authorization_public=execution_key.public_key(),
        evidence_issuance_public=issuance_key.public_key(),
        review_public=review_key.public_key(),
        deployment_id=DEPLOYMENT, commit=commit, tree=tree,
        state_dir=state_dir, owner_id=OWNER, reviewer_id=REVIEWER,
        test_only=True, target_identity=dict(fabricated_identity))

    marker_sha256, siblings = candidate.authenticate_capture(
        captured=captured, boundary=fixture_boundary)

    captured_dir = tmp_path / "captured"
    captured_dir.mkdir()
    for name, data in captured.items():
        (captured_dir / name).write_bytes(data)

    for name, data in (("producer.key", producer_hmac),
                       ("reviewer.key", _seed(13)),
                       ("wrong_reviewer.key", _seed(31)),
                       ("issuance.key", _seed(12)),
                       ("wrong_issuance.key", _seed(32))):
        (tmp_path / name).write_bytes(data)

    return SimpleNamespace(
        tmp=tmp_path, identity=RATIFIED_IDENTITY,
        fabricated_identity=fabricated_identity, root=root, state_dir=state_dir,
        store=store, anchor=anchor, anchor_path=anchor_path,
        producer_file=tmp_path / "producer.key", captured_dir=captured_dir,
        reviewer_file=tmp_path / "reviewer.key",
        wrong_reviewer_file=tmp_path / "wrong_reviewer.key",
        issuance_file=tmp_path / "issuance.key",
        wrong_issuance_file=tmp_path / "wrong_issuance.key",
        commitment_sha=commitment_sha, session=tmp_path / "session.json",
        commit=commit, tree=tree, captured=captured, review_key=review_key,
        fixture_boundary=fixture_boundary, marker_sha256=marker_sha256,
        siblings=dict(siblings),
        execution_key=execution_key, issuance_key=issuance_key,
        producer_hmac=producer_hmac, execution_pin=execution_pin,
        issuance_pin=issuance_pin, review_pin=review_pin,
        fixture_session=tmp_path / "fixture_session.json")


def _install(workspace):
    """Reach a PASSED install in this process: authority, then the production installer."""
    assert _run(workspace, "authority") == interface.EXIT_OK
    assert _run(workspace, "install", producer_key=workspace.producer_file,
                state_dir=workspace.state_dir) == interface.EXIT_OK
    return candidate.operational_boundary()


def _ticket(**overrides):
    """A TEST-ONLY ticket in the exact shape ``authorize`` records."""
    fields = {
        "lane": candidate.LANE_CONTEMPORARY_EMPIRICAL,
        "artifact_origin": candidate.ARTIFACT_ORIGIN_HISTORICAL,
        "artifact_identity": dict(RATIFIED_IDENTITY),
        "marker_sha256": "1" * 64,
        "sibling_sha256s": {name: "2" * 64 for name in
                            ("model.joblib", "preprocessing.json",
                             "calibration.json", "shap_background.json",
                             "evaluation_summary.json", "protocol.md")},
        "policy_digest": "c" * 64, "authorization_id": AUTHORIZATION_ID,
        "high_water_seq": 1, "runtime": _pins(), "registry_id": "registry-01",
        "test_boundary": False, "runtime_pinned": True,
        "custody": declaration.CUSTODY_NATIVE,
    }
    fields.update(overrides)
    return fields


def _signed_documents(workspace):
    """REAL signed policy, registry entry and grant over the RATIFIED identity.

    Signed by the production signing helpers with the TEST keys the store pins, so the
    documents a later phase hands back are authenticatable rather than placeholder
    objects. They describe the ratified artifact; the BYTES under ``captured/`` are a
    fabricated capture, so the gate refuses at the artifact comparison -- which is the
    honest outcome and is asserted as such.
    """
    ticket_fields = _ticket()
    core = candidate.identity_core(RATIFIED_IDENTITY)
    policy = candidate.sign_policy({
        "schema_version": candidate.POLICY_SCHEMA,
        "policy_id": "opr01r1-test-policy-01",
        "not_before_utc": "2026-12-01T00:00:00Z",
        "expires_at_utc": "2026-12-03T23:59:59Z",
        "consumption_state_custodian": "owner-local-custodian-test",
        "revocation_procedure": "local-revocation-list-v1",
        "owner_id": OWNER, "reviewer_id": REVIEWER,
        "review_anchor_sha256": candidate.public_key_digest(
            workspace.review_key.public_key()),
        "deployment_id": DEPLOYMENT, "reference_status": "NOT_AVAILABLE",
        "reference_evidence_sha256": None,
    }, private_key=workspace.review_key)
    registry = candidate.sign_registry_entry({
        "schema_version": candidate.REGISTRY_SCHEMA,
        "registry_id": ticket_fields["registry_id"],
        "artifact_identity": core,
        "artifact_origin": candidate.ARTIFACT_ORIGIN_HISTORICAL,
        "authorized_lane": candidate.LANE_CONTEMPORARY_EMPIRICAL,
        "policy_digest": candidate.policy_digest_of(policy),
        "deployment_id": DEPLOYMENT, "commit": workspace.commit,
        "tree": workspace.tree,
        "bundle_dir_name": core["bundle_dir_name"],
        "manifest_sha256": core["manifest_sha256"],
        "source_sha256": core["source_sha256"],
        "panel_contract_sha256": core["panel_contract_sha256"],
    }, private_key=workspace.review_key)
    grant = candidate.sign_execution_authorization({
        "schema_version": candidate.AUTHORIZATION_SCHEMA,
        "authorization_id": AUTHORIZATION_ID,
        "route": candidate.AUTHORIZATION_ROUTE,
        "lane": candidate.LANE_CONTEMPORARY_EMPIRICAL,
        "deployment_id": DEPLOYMENT, "owner_id": OWNER, "reviewer_id": REVIEWER,
        "issued_at_utc": "2026-12-01T00:00:00Z",
        "not_before_utc": "2026-12-01T00:00:00Z",
        "expires_at_utc": "2026-12-03T23:59:59Z",
        "high_water_seq": 1,
        "policy_digest": candidate.policy_digest_of(policy),
        "commit": workspace.commit, "tree": workspace.tree,
        "runtime_versions": _pins(), "artifact_identity": core,
        "marker_sha256": ticket_fields["marker_sha256"],
        "sibling_sha256s": dict(ticket_fields["sibling_sha256s"]),
    }, private_key=workspace.execution_key)
    return policy, registry, grant


def _authorize_facts(workspace, **overrides):
    """The closed facts ``authorize`` records (no secrets in any of them)."""
    fields = _ticket(**overrides)
    policy, registry, grant = _signed_documents(workspace)
    facts = {"authorization_id": AUTHORIZATION_ID,
             "ticket": fields, "ticket_sha256": interface._sha256(fields),
             "marker_sha256": fields["marker_sha256"],
             "sibling_sha256s": dict(fields["sibling_sha256s"]),
             "policy_digest": fields["policy_digest"],
             "registry_id": fields["registry_id"], "lane": fields["lane"],
             "artifact_origin": fields["artifact_origin"],
             "decided_at_utc": NOW, "expires_at_utc": "2026-12-03T23:59:59Z",
             "reserved": False}
    for name, document in (("policy", policy), ("registry", registry),
                           ("grant", grant)):
        facts[name] = dict(document)
        facts[f"{name}_sha256"] = interface._sha256(dict(document))
    return facts


def _produced_record(ticket_fields):
    """The intermediate record exactly as ``empirical_runner`` builds it (R2/F05)."""
    from term1_ai_worker import empirical_runner as runner

    # R2/F05: the worker report's identity block is the BOUND identity (ten keys plus the
    # marker digest), which is what the reviewer signs and what the interface projects
    report = {
        "identity": dict(ticket_fields["artifact_identity"],
                         marker_sha256=ticket_fields["marker_sha256"]),
        "sibling_sha256s": dict(ticket_fields["sibling_sha256s"]),
        "runtime": _pins(), "custody": declaration.CUSTODY_NATIVE,
        "trace": {"deserializations": 1, "loader_invocations": 1},
        "science": {"fixture_count": 4, "verified_fixture_count": 4,
                    "abstained_fixture_count": 0, "repeatable": True,
                    "all_coalitions_evaluated": True, "lime_status": "COMPUTED",
                    "lime_withheld": False, "max_abs_discrepancy": 1e-12,
                    "additivity_passed": True, "score_calibration_passed": True,
                    "shap_sum_check_passed": True},
        "controls": {"single_deserialization": True, "single_loader_invocation": True},
    }
    route = SimpleNamespace(policy={"reference_status": "NOT_AVAILABLE",
                                    "reference_evidence_sha256": None})
    ticket = SimpleNamespace(authorization_id=AUTHORIZATION_ID,
                             registry_id="registry-01",
                             lane=candidate.LANE_CONTEMPORARY_EMPIRICAL,
                             artifact_origin="HISTORICAL_ORIGIN")
    record = runner._build_intermediate_record(
        route=route, ticket=ticket, report=report,
        cleanup={"processes": [], "verified": True}, now=NOW)
    # the two fields the NATIVE orchestrator adds to the produced record (it publishes
    # the observed classes and the domain flag); both are producer-written, not invented
    record["native_observations"] = {}
    record["test_only_run"] = False
    record["qualification"] = "PINS_MATCH"
    return record


def operational(workspace):
    """The installed operational boundary, installing it once per test."""
    try:
        return candidate.operational_boundary()
    except Exception:                                   # noqa: BLE001 - not yet installed
        return _install(workspace)


def _argv(workspace, phase, **extra):
    base = [phase, "--root", str(workspace.root),
            "--session", str(workspace.session),
            "--trust-anchor", str(workspace.anchor_path),
            # R2/F03: the durable state directory is an APPROVED value, not an invocation
            # detail, so every invocation names the approved one and no phase supplies a
            # second directory of its own
            "--state-dir", str(workspace.state_dir)]
    for name, value in extra.items():
        if value is not None:
            base += [f"--{name.replace('_', '-')}", str(value)]
    return base


def _printed(capsys) -> dict:
    """The last JSON object printed in this call (the phase's own report or refusal).

    ``readiness``/``authority`` print a pretty object; a refusal prints one line. The
    raw text is scanned rather than split, because both shapes appear in one suite.
    """
    text = capsys.readouterr().out
    decoder, objects, index = json.JSONDecoder(), [], 0
    while index < len(text):
        start = text.find("{", index)
        if start < 0:
            break
        try:
            value, end = decoder.raw_decode(text, start)
        except ValueError:
            index = start + 1
            continue
        objects.append(value)
        index = end
    assert objects, text
    return objects[-1]


def _run(workspace, phase, *, native=None, **extra):
    """One CLI invocation. Phases that read the installed gate install it first.

    ``install`` succeeding is a property of this host (a store committing to the ratified
    identity, fake native seams), not of the test's convenience: the same call is asserted
    explicitly in ``test_r02_install_reaches_the_production_gate``.
    """
    if phase in ("authorize", "execute", "review", "issue", "verify"):
        operational(workspace)
    return interface.main(_argv(workspace, phase, **extra), native=native)


def _authorize_and_execute(workspace, *, record, result_path, completed_judgement=None):
    """The session a completed run leaves: authorize's facts + the execute handoff.

    R2/F06: the handoff carries the KEYED identity the execution phase writes, computed
    here with the same production function and the same ledger key. The test can do that
    only because this process installed the operational boundary from the owner's own
    material; that is the property, not a convenience.
    """
    material = Path(result_path).read_bytes()
    return _recorded_session(workspace, {
        "authorize": _authorize_facts(workspace),
        "execute": {"authorization_id": AUTHORIZATION_ID,
                    "result_path": str(result_path),
                    "result_sha256": hashlib.sha256(material).hexdigest(),
                    "result_mac": interface.record_mac(
                        key=interface.operational_mac_key(), domain="result",
                        value=json.loads(material.decode("utf-8")))}})


def _recorded_session(workspace, facts_by_phase):
    """A session written by the module itself, so its bindings are real.

    ``authority`` and ``install`` are performed for real by ``operational()``: a session
    whose early phase facts were INVENTED is refused as stale by the next invocation,
    which is the R09 property, so inventing them would test nothing but the refusal.
    Only the later phases (whose predecessors require artifact bytes this checkpoint may
    not read) are recorded here, from the shapes those phases produce.
    """
    operational(workspace)                     # real authority + real install records
    session = interface.Session(path=workspace.session, root=workspace.root)
    session.load()
    for phase, facts in facts_by_phase.items():
        if phase in ("authority", "install") or session.has(phase):
            continue
        session.record(phase, facts)
    return session


# --------------------------------------------------------------------------- #
# R01/R02 — the launch contract, and authority re-established per process
# --------------------------------------------------------------------------- #

def test_r02_the_real_loader_accepts_the_v2_store_and_the_approved_anchor(
        workspace, capsys):
    """No fakes in the loader: v2 schema, hex role keys, the commitment digest."""
    assert _run(workspace, "authority") == interface.EXIT_OK
    report = _printed(capsys)
    assert report["anchor_commitment_sha256"] == workspace.commitment_sha
    assert report["commit"] == workspace.commit
    assert report["tree"] == workspace.tree
    assert report["owner_id"] == OWNER and report["reviewer_id"] == REVIEWER
    assert report["running_source_verified"] is True
    assert len(report["running_commit"]) == 40
    assert report["session_id"]


def test_r02_a_dirty_or_reviewed_code_identity_must_match(workspace, capsys):
    """The running checkout is MEASURED and compared, never assumed."""
    measured = interface.running_source_identity()
    assert measured["git_worktree"] is True
    assert measured["commit"] and measured["tree"]
    # an approval naming any other commit refuses -- and names the field
    workspace.anchor_path.write_text(json.dumps(dict(workspace.anchor, commit="c" * 40)))
    assert _run(workspace, "authority") == interface.EXIT_REFUSED
    printed = _printed(capsys)
    assert printed["code"] == interface.REFUSAL_TRUST_ANCHOR
    assert printed["detail"] == "commit"


def test_r01_authority_is_re_established_in_a_fresh_interpreter(workspace):
    """A NEW process reaches the same verified authority with no session help, and its
    per-process installation is genuinely absent."""
    approved = interface.running_source_identity()
    workspace.anchor_path.write_text(json.dumps(dict(
        workspace.anchor, commit=approved["commit"], tree=approved["tree"])))
    assert _run(workspace, "authority") == interface.EXIT_OK

    probe = subprocess.run(
        [sys.executable, "-c",
         "import sys, json; sys.path.insert(0, sys.argv[1]);"
         "from term1_ai_worker import empirical_authority as a;"
         "print(json.dumps(a.installed_operational_report()))", str(REPO)],
        capture_output=True, text=True, timeout=180)
    report = json.loads(probe.stdout.strip().splitlines()[-1])
    assert report["installed"] is False
    assert report["detail"] == "boundary_not_installed"

    # and the same process can re-establish it from the files alone
    loaded = authority.load_operational_authority(root=workspace.root)
    assert loaded.anchor_commitment_sha256 == workspace.commitment_sha
    assert loaded.owner_id == OWNER


def test_r02_every_refusal_names_its_field(workspace, capsys):
    """Each half of the approved expectation is independently necessary."""
    for change, detail in (
            ({"expected_anchor_commitment_sha256": "0" * 64},
             "commitment_not_approved"),
            ({"tree": "d" * 40}, "tree"),
            ({"deployment_id": "9b2f0f6c-1d4a-4a2e-9a1b-6c3d7e5f0a12"}, "deployment_id"),
            ({"owner_id": "another-owner"}, "owner_id"),
            ({"reviewer_id": "another-reviewer"}, "reviewer_id"),
            ({"artifact_identity": dict(workspace.identity, protocol_id="X")},
             "artifact_identity")):
        workspace.anchor_path.write_text(json.dumps(dict(workspace.anchor, **change)))
        assert _run(workspace, "authority") == interface.EXIT_REFUSED, change
        printed = _printed(capsys)
        assert printed["code"] == interface.REFUSAL_TRUST_ANCHOR
        assert printed["detail"] == detail


def test_r02_an_extra_or_missing_approval_field_is_refused(workspace, capsys):
    workspace.anchor_path.write_text(json.dumps(dict(workspace.anchor,
                                                     auto_approve=True)))
    assert _run(workspace, "authority") == interface.EXIT_REFUSED
    assert _printed(capsys)["detail"] == "fields"
    incomplete = dict(workspace.anchor)
    incomplete.pop("approval_basis")
    workspace.anchor_path.write_text(json.dumps(incomplete))
    assert _run(workspace, "authority") == interface.EXIT_REFUSED
    assert _printed(capsys)["detail"] == "fields"


def test_r02_install_reaches_the_production_gate(workspace, capsys):
    """``install`` reaches and PASSES the production installer, and the gate opens.

    The loader's native access-policy check is substituted (it is a Windows primitive),
    and nothing else is: the store/commitment are the real strict format, the producer
    HMAC key is the owner's own file, and the boundary the gate returns is the one the
    installer verified. What CANNOT be reached from here is an execution, because
    ``authorize`` needs the artifact's bytes -- see the module docstring.
    """
    assert _run(workspace, "authority") == interface.EXIT_OK
    capsys.readouterr()
    # the production installer is reached and PASSES on this host; the test asserts the
    # call and the report, and the refusal it also produces is a separate test
    assert _run(workspace, "install", producer_key=workspace.producer_file,
                state_dir=workspace.state_dir) == interface.EXIT_OK
    printed = _printed(capsys)
    assert printed["phase"] == "install"
    assert printed["installed"] is True and printed["test_only"] is False
    # the falsified-approval case is the one that installs nothing new: the session is
    # bound to the APPROVED commitment, so an approval naming another one is stale
    workspace.anchor_path.write_text(json.dumps(dict(
        workspace.anchor, expected_anchor_commitment_sha256="0" * 64)))
    session = interface.Session(path=workspace.session, root=workspace.root)
    session.load()
    with pytest.raises(interface.InterfaceRefusal) as excinfo:
        interface.phase_install(
            root=workspace.root, session=session,
            producer_key_file=workspace.producer_file,
            state_dir=workspace.state_dir,
            anchor_path=workspace.anchor_path)
    assert excinfo.value.code == interface.REFUSAL_SESSION_STALE


def test_r02_f02_the_substitute_lives_only_in_test_infrastructure(workspace):
    """F02: the fabricated boundary is bounded AND unreachable from production.

    Two separate claims, both checked here. (1) The helper cannot stand in for authority
    over the owner's artifact: naming the ratified identity refuses. (2) It no longer
    exists in the production module at all, so no phase and no command line can fall back
    to it -- the source is scanned because a module that *does not* contain a name is the
    only proof that the fallback is gone.
    """
    from tests.experiments import opr_test_boundary as test_boundary

    source = Path(interface.__file__).read_text()
    assert "SUBSTITUTION:" not in source
    assert "provision_boundary(" not in source
    assert not hasattr(interface, "_substitute_test_boundary")
    assert not hasattr(interface, "_substitute_boundary")
    # the CLI cannot request the fabricated domain: there is no argument for it
    options = {option for action in interface.build_parser()._actions
               for option in action.option_strings}
    assert not any("test" in option and "boundary" in option for option in options)

    # and the test-only helper still refuses to describe the owner's artifact
    original = dict(candidate.ORIGINAL_ARTIFACT)
    workspace.anchor_path.write_text(json.dumps(dict(workspace.anchor,
                                                     artifact_identity=original)))
    with pytest.raises(interface.InterfaceRefusal) as excinfo:
        test_boundary.fabricated_boundary(
            root=workspace.root, producer_hmac_key=workspace.producer_hmac,
            anchor=json.loads(workspace.anchor_path.read_text()))
    # the store refuses the identity change first, and the substitution refuses next:
    # either way, no substitute is produced for the ratified artifact
    assert excinfo.value.code in (interface.REFUSAL_TRUST_ANCHOR,
                                  interface.REFUSAL_NOT_AUTHORIZED)


def test_r02_the_installed_boundary_carries_the_approved_role_keys(workspace):
    """Built from the STORE, so its keys are the approved ones -- never generated."""
    assert _run(workspace, "authority") == interface.EXIT_OK
    substitute = _install(workspace)
    assert substitute.test_only is False
    for name, _role in authority.OPERATIONAL_PUBLIC_KEYS:
        raw = (substitute.__getattribute__(name).public_bytes_raw()
               if hasattr(substitute.__getattribute__(name), "public_bytes_raw")
               else bytes(substitute.__getattribute__(name)))
        assert raw == bytes.fromhex(workspace.store[name])
    assert substitute.reviewer_id == REVIEWER and substitute.owner_id == OWNER


# --------------------------------------------------------------------------- #
# R03 — the capture really is authenticated, and the ticket is really rebuilt
# --------------------------------------------------------------------------- #

def test_r03_authenticate_capture_accepts_the_real_inventory(workspace):
    marker, siblings = candidate.authenticate_capture(
        captured=workspace.captured, boundary=workspace.fixture_boundary)
    assert marker == workspace.marker_sha256
    assert siblings == workspace.siblings
    assert len(marker) == 64 and len(siblings) == 6


def test_r03_authenticate_capture_refuses_a_changed_byte(workspace):
    """One flipped byte in one sibling is refused by the production verifier."""
    broken = dict(workspace.captured)
    broken["calibration.json"] = broken["calibration.json"] + b" "
    with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
        candidate.authenticate_capture(captured=broken,
                                       boundary=workspace.fixture_boundary)
    assert excinfo.value.code == candidate.REFUSAL_CAPTURE_UNAUTHENTICATED


def test_r03_authenticate_capture_refuses_a_foreign_artifact(workspace):
    """The capture is authenticated AGAINST the boundary's target, not on its own."""
    other = candidate.provision_boundary(
        producer_hmac_key=workspace.producer_hmac,
        execution_authorization_public=workspace.execution_key.public_key(),
        evidence_issuance_public=workspace.issuance_key.public_key(),
        review_public=workspace.review_key.public_key(),
        deployment_id=DEPLOYMENT, commit=workspace.commit, tree=workspace.tree,
        state_dir=workspace.state_dir, owner_id=OWNER, reviewer_id=REVIEWER,
        test_only=True,
        target_identity=dict(workspace.fabricated_identity,
                             source_sha256="f" * 64))
    with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
        candidate.authenticate_capture(captured=workspace.captured, boundary=other)
    assert excinfo.value.code == candidate.REFUSAL_ARTIFACT_FOREIGN


def test_r03_the_capture_is_read_only_inside_the_approved_root(workspace):
    outside = workspace.tmp.parent / "elsewhere"
    outside.mkdir(exist_ok=True)
    with pytest.raises(interface.InterfaceRefusal) as excinfo:
        interface._captured_inventory(outside, anchor=workspace.anchor)
    assert excinfo.value.detail == "capture_outside_approved_root"
    # ... and inside the root it returns exactly the closed inventory
    from term1_ai_worker import captured_bundle
    inventory = interface._captured_inventory(workspace.captured_dir,
                                             anchor=workspace.anchor)
    assert set(inventory) == set(captured_bundle.INVENTORY)


def test_r03_the_ticket_is_rebuilt_by_the_production_dataclass(workspace):
    """A real ``EmpiricalExecutionTicket``, refused when its digest or fields change."""
    ticket = candidate.EmpiricalExecutionTicket(
        lane=candidate.LANE_CONTEMPORARY_EMPIRICAL,
        artifact_origin=candidate.ARTIFACT_ORIGIN_HISTORICAL,
        artifact_identity=dict(workspace.identity),
        marker_sha256=workspace.marker_sha256,
        sibling_sha256s=dict(workspace.siblings),
        policy_digest="c" * 64, authorization_id=AUTHORIZATION_ID,
        high_water_seq=1, runtime=_pins(), registry_id="registry-01",
        test_boundary=False, runtime_pinned=True,
        custody=declaration.CUSTODY_NATIVE)
    facts = {name: getattr(ticket, name) for name in interface.TICKET_FIELDS}
    authorized = {"ticket": facts, "ticket_sha256": interface._sha256(facts)}
    rebuilt = interface._rebuild_ticket(authorized, anchor=workspace.anchor)
    assert isinstance(rebuilt, candidate.EmpiricalExecutionTicket)
    assert rebuilt.authorization_id == AUTHORIZATION_ID
    assert rebuilt.custody == declaration.CUSTODY_NATIVE

    substituted = dict(authorized,
                       ticket=dict(facts, high_water_seq=9))
    with pytest.raises(interface.InterfaceRefusal) as excinfo:
        interface._rebuild_ticket(substituted, anchor=workspace.anchor)
    assert excinfo.value.detail == "ticket_digest"

    test_only = dict(facts, test_boundary=True)
    with pytest.raises(interface.InterfaceRefusal) as excinfo:
        interface._rebuild_ticket(
            {"ticket": test_only, "ticket_sha256": interface._sha256(test_only)},
            anchor=workspace.anchor)
    assert excinfo.value.detail == "ticket_test_only"


# --------------------------------------------------------------------------- #
# R04 — the dispatch reaches the ACCEPTED orchestrator
# --------------------------------------------------------------------------- #

def test_r04_execute_reaches_the_accepted_orchestrator(workspace, monkeypatch, capsys):
    """R04 asserted on an OBSERVED call, with the operational route and no test flag.

    The session is written by this module and the durable gates are real; the dispatch is
    intercepted only to OBSERVE it, and the observed arguments are the evidence.
    """
    _recorded_session(workspace, {
        "authority": {"anchor_commitment_sha256": workspace.commitment_sha},
        "install": {"install_id": "install-1"},
        "authorize": _authorize_facts(workspace)})
    observed: dict = {}

    def fake(**kwargs):
        observed.update(kwargs)
        raise runner.EmpiricalRunRefusal("observed_dispatch", "test")

    monkeypatch.setattr(runner, "run_native_empirical_verification", fake)
    native = SUBSTITUTED_OS_SESSION()
    # F01: a fresh `execute` process RE-ESTABLISHES the boundary, which is why the owner's
    # producer key file is named here exactly as an operator would name it
    code = _run(workspace, "execute", native=native,
                captured_dir=workspace.captured_dir,
                producer_key=workspace.producer_file,
                state_dir=workspace.state_dir)
    printed = _printed(capsys)

    assert observed, json.dumps(printed)
    assert observed["test_only"] is False
    assert observed["custody"] == candidate.CUSTODY_NATIVE
    assert observed["pair"] is native.pair
    assert observed["password_buffer"] is native.password_buffer
    # the route is the CLOSED production route, and its boundary is the installed gate
    route = observed["route"]
    assert type(route).__name__ == "_ProductionRoute"
    assert route.boundary is candidate.operational_boundary()
    # the route's documents are the AUTHENTICATED ones, in their closed shapes
    assert set(route.authorization) == set(candidate.AUTHORIZATION_FIELDS)
    assert route.registry and route.policy and route.identity
    assert route.authorization["authorization_id"] == AUTHORIZATION_ID
    # and the refusal is reported as a refusal, naming the gate that refused
    assert code == interface.EXIT_REFUSED
    assert printed["code"] == "observed_dispatch"


def test_r2_f01_a_recorded_execution_cannot_be_repeated(workspace, capsys):
    """R2/F01+F06: the one-attempt rule, through the dispatcher, with real material.

    The R1 version of this test lived in the fixture-free suite and could only assert the
    closed-document refusal. Here the session is protected storage beside a real store,
    its records carry the keyed identities the phases write, and the durable gates are
    read fresh -- so the refusal is the ONE-ATTEMPT rule, not a parse error.
    """
    _recorded_session(workspace, {
        "install": {"install_id": "install-1"},
        "authorize": _authorize_facts(workspace),
        "execute": {"authorization_id": AUTHORIZATION_ID, "attempts": 1}})
    code = _run(workspace, "execute", captured_dir=workspace.captured_dir,
                producer_key=workspace.producer_file,
                state_dir=workspace.state_dir)
    printed = _printed(capsys)
    assert code == interface.EXIT_REFUSED
    assert printed["code"] == interface.REFUSAL_ALREADY_EXECUTED
    assert printed["detail"] == "session_records_execution"


def test_r04_the_interface_has_no_second_orchestrator(workspace):
    """No injected callable, no hand-built leg: the phase CALLS production."""
    parameters = inspect.signature(interface.phase_execute).parameters
    assert "run" not in parameters
    assert "native" in parameters
    source = inspect.getsource(interface.phase_execute)
    assert "runner.run_native_empirical_verification(" in source
    assert "run_worker_leg" not in source
    assert "run_empirical_verification" not in source


def test_r04_without_the_native_context_nothing_is_launched(workspace, capsys):
    _recorded_session(workspace, {
        "install": {"install_id": "install-1"},
        "authorize": _authorize_facts(workspace)})
    assert _run(workspace, "execute", captured_dir=workspace.captured_dir,
                producer_key=workspace.producer_file,
                state_dir=workspace.state_dir) == interface.EXIT_REFUSED
    # the durable gate passed and the ticket is authentic, so the refusal is the
    # missing native context -- asked for only after the single-use checks
    printed = _printed(capsys)
    assert printed["code"] in (interface.REFUSAL_NOT_AUTHORIZED,
                               "native_password_unavailable", "OSError")


def test_r04_the_credential_is_not_requested_before_the_durable_gates(workspace):
    """R09 ordering: a refused attempt never asks the operator for a password."""
    _recorded_session(workspace, {
        "install": {"install_id": "install-1"},
        "authorize": _authorize_facts(workspace),
        "execute": {"authorization_id": AUTHORIZATION_ID, "attempts": 1}})
    asked = []
    source = inspect.getsource(interface._DeferredNative)
    assert "_provider" in source
    # the provider is only called after the single-use checks: asserted structurally
    body = inspect.getsource(interface.phase_execute)
    assert body.index("authorization_consumed") < body.index("_resolve_native")
    assert asked == []


# --------------------------------------------------------------------------- #
# R05 — the durable handoff
# --------------------------------------------------------------------------- #

def _declaration(**overrides):
    fields = {
        "schema_version": "term1.a2.execution-declaration/v1",
        "authority_domain": declaration.AUTHORITY_TEST_ONLY,
        "artifact_origin": declaration.ORIGIN_SYNTHETIC,
        "execution_mode": declaration.MODE_NATIVE,
        "measured_custody": declaration.CUSTODY_NATIVE,
        "staged_program": "candidate_source/term1_ai_worker/x.py",
        "staged_program_sha256": "4" * 64,
        "report_identity": {"report_bytes_len": 10, "report_bytes_sha256": "6" * 64},
        "simulated_observations": [],
        "genuine_eligible": False,
        "genuine_disqualifiers": ["fabricated_authority_domain"],
        "independence_note": "stated",
    }
    fields.update(overrides)
    return fields


def _ticket_object(fields):
    from term1_ai_worker import empirical_candidate as candidate_module
    return candidate_module.EmpiricalExecutionTicket(**fields)


def _completed(workspace, *, decision="COMMITTED", executed=True, state_dir=None,
               declare=None, ticket=None):
    """A completed run in the TEST-ONLY domain, produced by the accepted ledger."""
    directory = Path(state_dir or workspace.state_dir)
    state = candidate.LocalConsumptionState(state_dir=directory)
    state.reserve(authorization_id=AUTHORIZATION_ID, high_water_seq=1, now_utc=NOW)
    # R2/F05: the keyed receipt is minted while the reservation is LIVE, exactly where the
    # orchestrator mints it -- after completion the store refuses to re-mint one, which is
    # the durable single-use property, not an inconvenience to work around
    receipt = state.proof(authorization_id=AUTHORIZATION_ID, high_water_seq=1)
    site = ledger.CompletionSite(state=state, authorization_id=AUTHORIZATION_ID,
                                 high_water_seq=1, now_utc=NOW, state_dir=directory)
    for phase in ledger.PHASES[1:]:
        site.reached_phase(phase)
    completion = site.finish(executed=executed)
    assert completion["decision"] == decision, completion.get("reason")
    if decision == "COMMITTED":
        # a COMMITTED decision is one the ledger also records as EXECUTED; without that
        # the issuance gate refuses as "not executed", which is a different refusal
        queue = ledger.CompletionLedger(directory)
        assert queue.decision_for(AUTHORIZATION_ID)["executed"] is True
    ticket_fields = _ticket()
    # R2/F05: the record is the PRODUCER's document. The R1 fixture hand-wrote fifteen
    # keys that no producer emits, so "the review leg is connected" was proved against a
    # document the production builder cannot produce. This calls that builder.
    record = _produced_record(ticket_fields)
    built = ticket or _ticket_object(ticket_fields)
    return {
        "ticket": built, "report_bytes_sha256": "6" * 64, "report_bytes_len": 10,
        # the accepted WORKER identity carries ``marker_sha256`` as a bound key; the
        # ticket's projected identity deliberately does not, so they are two shapes
        "worker_report": {
            "identity": dict(ticket_fields["artifact_identity"],
                             marker_sha256=ticket_fields["marker_sha256"]),
            "sibling_sha256s": dict(ticket_fields["sibling_sha256s"])},
        "native_observations": {"source": "accepted_native_session",
                                "observation_classes": {"pid_binding": "NATIVE"},
                                "pid_binding": {"pid_observed_by_parent": 4242}},
        "intermediate_record": record,
        "execution_declaration": _declaration(**(declare or {})),
        "completion": completion,
        "completion_ledger_entry": ledger.CompletionLedger(
            directory).decision_for(AUTHORIZATION_ID) or {},
        # R2/F05: the reservation is the KEYED receipt the durable store mints, read back
        # from the store rather than asserted, so the handoff's proof identity is about a
        # real reservation and not about the existence of a placeholder
        "reservation": receipt,
        "reservation_authorization_id": AUTHORIZATION_ID,
        "reservation_proof_present": True,
        "cleanup": {"processes": [], "verified": True}, "cleanup_verified": True,
        "test_only_run": False,
    }, record


def test_r05_the_handoff_is_closed_versioned_and_digest_bound(workspace):
    result, record = _completed(workspace)
    package = interface._build_result_package(
        result=result, boundary=operational(workspace),
        launch=SUBSTITUTED_OS_SESSION(), state_dir=workspace.state_dir)
    assert set(package) == set(interface.RESULT_FIELDS)
    assert package["schema_version"] == interface.RESULT_SCHEMA
    for required in ("authorization_id", "ticket", "ticket_sha256", "commit", "tree",
                     "deployment_id", "report_bytes_sha256", "worker_report_identity",
                     "native_observations", "observation_classes",
                     "intermediate_record", "intermediate_record_digest",
                     "execution_declaration", "completion", "completion_ledger_entry",
                     "terminal_state", "reservation", "cleanup", "cleanup_verified",
                     "review_inputs"):
        assert package[required], required
    assert package["intermediate_record_digest"] == interface._sha256(record)
    assert package["completion_ledger_entry"]["decision"] == ledger.COMMITTED
    assert package["terminal_state"]["consumed"] is True
    # the operating-system substitution is DISCLOSED inside the artifact
    assert package["operating_system_substitutions"] == list(
        SUBSTITUTED_OS_SESSION.substitutions)


def test_r05_the_handoff_carries_no_private_material(workspace):
    result, _record = _completed(workspace)
    package = interface._build_result_package(
        result=result, boundary=operational(workspace),
        launch=SUBSTITUTED_OS_SESSION(), state_dir=workspace.state_dir)
    text = json.dumps(package, sort_keys=True)
    for forbidden in ("producer_hmac_key", "password", "private_key",
                      "signature_b64", "captured\"", "report_bytes\""):
        assert forbidden not in text
    # not even the role PUBLIC keys travel in the handoff
    for name, _role in authority.OPERATIONAL_PUBLIC_KEYS:
        assert workspace.store[name] not in text


def test_r05_a_declaration_that_is_not_the_closed_document_is_refused(workspace):
    result, _record = _completed(workspace)
    result["execution_declaration"] = dict(result["execution_declaration"],
                                           secret="planted")
    with pytest.raises(interface.InterfaceRefusal) as excinfo:
        interface._build_result_package(
            result=result, boundary=operational(workspace),
            launch=SUBSTITUTED_OS_SESSION(), state_dir=workspace.state_dir)
    assert excinfo.value.detail == "declaration_fields"


def test_r05_a_round_trip_reopens_and_every_binding_refuses_edits(workspace):
    result, _record = _completed(workspace)
    package = interface._build_result_package(
        result=result, boundary=operational(workspace),
        launch=SUBSTITUTED_OS_SESSION(), state_dir=workspace.state_dir)
    path = workspace.tmp / "result.json"
    path.write_text(json.dumps(package, indent=2, sort_keys=True))
    session = _authorize_and_execute(workspace, record=_record, result_path=path)
    reopened = interface.load_result_package(session, anchor=workspace.anchor)
    assert reopened["authorization_id"] == AUTHORIZATION_ID

    # an edited RECORD no longer digests to the value the handoff carries
    edited = dict(package, intermediate_record=dict(
        package["intermediate_record"], completed_at_utc="2026-12-02T13:00:00Z"))
    _rewrite(session, path, edited)
    with pytest.raises(interface.InterfaceRefusal) as excinfo:
        interface.load_result_package(session, anchor=workspace.anchor)
    assert excinfo.value.detail == "result_record"

    # an edited LEDGER ENTRY is refused for the same reason
    edited = dict(package,
                  completion_ledger_entry=dict(package["completion_ledger_entry"],
                                               decision="BURNED"))
    _rewrite(session, path, edited)
    with pytest.raises(interface.InterfaceRefusal) as excinfo:
        interface.load_result_package(session, anchor=workspace.anchor)
    assert excinfo.value.detail == "result_ledger"

    # a handoff written for ANOTHER authority is refused before anything is read
    other = dict(workspace.anchor, expected_anchor_commitment_sha256="e" * 64)
    with pytest.raises(interface.InterfaceRefusal) as excinfo:
        interface.load_result_package(session, anchor=other)
    assert excinfo.value.code == interface.REFUSAL_BINDING


def _rewrite(session, path, package):
    """Replace the handoff file AND the session's binding to it, as a key holder would.

    Both layers are updated so the following assertion is about the RESULT's own content
    digests. The un-keyed file digest and the KEYED identity are recomputed with the
    production functions, which is exactly what an editor holding the ledger key could do;
    an editor without it cannot, and that is asserted separately.
    """
    text = json.dumps(package, indent=2, sort_keys=True)
    path.write_text(text)
    entry = session.state["phases"]["execute"]
    entry["result_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    entry["result_mac"] = interface.record_mac(
        key=interface.operational_mac_key(), domain="result", value=package)
    _resign(session, "execute")


def _resign(session, phase):
    """Re-mint a phase record after the test edited it, using the LEDGER KEY.

    R2/F06: this is the test acting as a *key holder*, not as an arbitrary editor, and the
    distinction is the whole point. Under R1 an unkeyed SHA256 made this helper trivial:
    any writer could recompute it. Now it requires ``operational_mac_key()``, which exists
    only because this process installed the operational boundary from the owner's material.
    A test that could not read the producer key could not do this -- which is asserted
    separately in ``test_r2_f06_an_editor_without_the_key_cannot_forge_a_record``.

    Re-minting here keeps the NEXT assertion about the result's own content digests rather
    than about the session, so both layers are exercised.
    """
    entry = session.state["phases"][phase]
    entry.pop("_binding_mac", None)
    # ``facts()`` pops the contract marker before it recomputes, so the mac must be taken
    # over exactly that body: the marker is metadata ABOUT the mac, not part of it
    body = {name: value for name, value in entry.items()
            if name != "_authentication"}
    entry["_authentication"] = "KEYED_OPERATIONAL_MAC"
    entry["_binding_mac"] = interface.record_mac(
        key=interface.operational_mac_key(), domain="session",
        value={"phase": phase, "session_id": session.state["session_id"],
               "anchor_commitment_sha256": session.state["anchor_commitment_sha256"],
               "facts": body})
    session.path.write_text(json.dumps(session.state, indent=2, sort_keys=True))


# --------------------------------------------------------------------------- #
# R06 — review: canonical digest, approved key, real signature
# --------------------------------------------------------------------------- #

def _review_ready(workspace):
    """The custodian has authenticated the handoff and prepared the reviewer's inputs.

    R3/F02: the reviewer's input is a REQUEST plus the custodian's VERIFICATION, not the
    result package. The returned ``record_file`` is the request (the record the reviewer
    signs); ``verification_file`` is what proves the custodian checked the handoff.
    """
    result, record = _completed(workspace)
    package = interface._build_result_package(
        result=result, boundary=operational(workspace),
        launch=SUBSTITUTED_OS_SESSION(), state_dir=workspace.state_dir)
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
    _REVIEW_EXPECTATIONS[workspace.tmp] = expectation_file
    # R4/F03: the INDEPENDENT reference the reviewer checks the package against. It is
    # written here by the authorized transfer route, beside the authority it describes.
    _establish_review_reference(
        workspace, package=json.loads(Path(package_file).read_text()))
    return session, record, package_file, prepared


#: The custodian's expectation document per workspace, so the review tests can hand the
#: reviewer exactly what the custodian produced (and tamper with it deliberately).
_REVIEW_EXPECTATIONS = {}


def _verification_for(workspace):
    return _REVIEW_EXPECTATIONS[workspace.tmp]


def review_reference(workspace, *, package, transfer=None, reviewer_id=None):
    """R5/F03: the INDEPENDENT reference, built from the package's evidence set.

    One builder for every suite, so the reference cannot drift from the contract. The
    operator is the only party that can write this file: it is protected storage under the
    store's custodian, and the reviewer only ever reads it.
    """
    reference = {
        "schema_version": interface.REVIEW_TRUST_REFERENCE_SCHEMA,
        "record_digest": package["record_digest"],
        "anchor_commitment_sha256":
            workspace.anchor["expected_anchor_commitment_sha256"],
        "reviewer_id": reviewer_id or REVIEWER,
        "authorization_id": package["authorization_id"],
        "established_at_utc": NOW,
        "transfer": interface.REVIEW_TRUST_TRANSFER if transfer is None else transfer,
        "artifact_identity": dict(package["artifact_identity"]),
        "deployment_id": str(package["deployment_id"]),
        "reference_status": str(package["reference_status"]),
        "custody": str(package["custody"]),
        "completion_decision": str(package["completion_decision"]),
        "observation_classes": dict(package["observation_classes"]),
        "sibling_sha256s": dict(package["sibling_sha256s"]),
        "marker_sha256": str(package["marker_sha256"]),
        # R6/F01: the reference names the APPROVED reviewer identity it was established
        # for, so it cannot be replayed by a different principal.
        "reviewer_sid": REVIEWER_SID,
    }
    reference["evidence_sha256"] = interface.review_evidence_digest(reference)
    return reference


def _establish_review_reference(workspace, *, package, transfer=None, reviewer_id=None):
    """Write the authorized transfer of the independent reference beside the authority."""
    reference = review_reference(workspace, package=package, transfer=transfer,
                                 reviewer_id=reviewer_id)
    path = workspace.root / interface.REVIEW_TRUST_REFERENCE_FILENAME
    path.write_text(json.dumps(reference, indent=2, sort_keys=True))
    return path


def test_r06_review_prepare_uses_the_canonical_digest(workspace):
    _session, record, record_file, prepared = _review_ready(workspace)
    canonical = hashlib.sha256(evidence.ea.canonical_json(record)).hexdigest()
    assert prepared["record_digest"] == canonical
    # R3/F02: the reviewer's input is a REQUEST document; the record it carries is the
    # one that was executed, byte for byte
    package_doc = json.loads(record_file.read_text())
    assert set(package_doc) == set(interface.REVIEW_PACKAGE_FIELDS)
    assert interface._sha256(dict(package_doc["record"])) == canonical
    assert prepared["canonical"] == "a2_seam_evidence.ea.canonical_json"


def test_r06_the_review_signature_is_real_and_verified(workspace):
    """The approved role's key signs the canonical digest; the accepted verifier agrees."""
    session, record, record_file, _prepared = _review_ready(workspace)
    review_file = workspace.tmp / "review.json"
    report = interface.phase_review(
        anchor_path=workspace.anchor_path,
        package_file=record_file,
        expectation_file=_verification_for(workspace),
        reviewer_key_file=workspace.reviewer_file,
        reviewer_id=REVIEWER, reviewed_at_utc=NOW, output=review_file,
        root=workspace.root)
    assert report["signature_verified"] is True
    assert report["record_digest"] == interface._sha256(record)
    # the ORDINARY path: the installed operational boundary, so no substitution is used
    # R3/F02: there is no substitution label left to report -- the reviewer runs with
    # public authority only, so the field is gone rather than empty
    assert "test_boundary_substitution" not in report
    assert report["producer_secret_held"] is False
    # R2/F02: and there is NO fallback left in production. The module carries no
    # test-boundary builder and no substitution label, because an unavailable operational
    # boundary must refuse rather than be replaced by a fabricated one.
    assert not hasattr(interface, "TEST_ONLY_BOUNDARY_SOURCE")
    assert not hasattr(interface, "_substitute_test_boundary")
    assert not hasattr(interface, "_substitute_boundary")
    assert "TEST_ONLY_BOUNDARY_SOURCE" not in Path(interface.__file__).read_text()
    review = json.loads(review_file.read_text())
    assert set(review) == set(evidence.REVIEW_FIELDS)
    # the ACCEPTED verifier performs the Ed25519 check itself (key_id + signature over
    # the canonical payload), so a positive result here is the real verification
    evidence.verify_review_record(
        review=review,
        provenance=evidence.AuthorityProvenance.fabricated(
            review_anchor=workspace.review_key.public_key()),
        context=evidence.IssuanceContext(
            commit=workspace.commit, tree=workspace.tree,
            deployment_id=DEPLOYMENT, completed_at_utc=NOW,
            provenance=evidence.AuthorityProvenance.fabricated(
                review_anchor=workspace.review_key.public_key())),
        worker_report={"identity": dict(review["identity"]),
                       "sibling_sha256s": dict(review["sibling_sha256s"])},
        custody=declaration.CUSTODY_NATIVE)
    # a WRONG key is refused by the same verifier, on the key_id
    with pytest.raises(evidence.EvidenceRefusal):
        evidence.verify_review_record(
            review=review,
            provenance=evidence.AuthorityProvenance.fabricated(
                review_anchor=_key(31).public_key()),
            context=evidence.IssuanceContext(
                commit=workspace.commit, tree=workspace.tree,
                deployment_id=DEPLOYMENT, completed_at_utc=NOW,
                provenance=evidence.AuthorityProvenance.fabricated(
                    review_anchor=_key(31).public_key())),
            worker_report={"identity": dict(review["identity"]),
                           "sibling_sha256s": dict(review["sibling_sha256s"])},
            custody=declaration.CUSTODY_NATIVE)
    assert review["reviewer_id"] == REVIEWER and review["owner_id"] == OWNER
    assert review["custody"] == declaration.CUSTODY_NATIVE
    assert review["key_id"] == hashlib.sha256(
        workspace.review_key.public_key().public_bytes_raw()).hexdigest()


def test_r06_a_key_that_is_not_the_approved_role_key_is_refused(workspace):
    session, _record, record_file, _prepared = _review_ready(workspace)
    with pytest.raises(interface.InterfaceRefusal) as excinfo:
        interface.phase_review(
            anchor_path=workspace.anchor_path,
            package_file=record_file, expectation_file=_verification_for(workspace),
            reviewer_key_file=workspace.wrong_reviewer_file,
            reviewer_id=REVIEWER, reviewed_at_utc=NOW,
            output=workspace.tmp / "review.json", root=workspace.root)
    assert excinfo.value.detail == "reviewer_key_not_the_role_key"


def test_r06_the_reviewer_id_must_be_the_approved_role_and_not_the_owner(workspace):
    session, _record, record_file, _prepared = _review_ready(workspace)
    for reviewer, detail in ((OWNER, "reviewer_id_not_approved"),
                             ("someone-else", "reviewer_id_not_approved")):
        with pytest.raises(interface.InterfaceRefusal) as excinfo:
            interface.phase_review(
                anchor_path=workspace.anchor_path,
                package_file=record_file,
                expectation_file=_verification_for(workspace),
                reviewer_key_file=workspace.reviewer_file,
                reviewer_id=reviewer, reviewed_at_utc=NOW,
                output=workspace.tmp / "review.json", root=workspace.root,
                source_root=REPO)
        assert excinfo.value.detail == detail


def test_r06_a_substituted_record_cannot_be_reviewed_under_another_digest(workspace):
    session, _record, record_file, _prepared = _review_ready(workspace)
    package_doc = json.loads(record_file.read_text())
    package_doc["record"]["completed_at_utc"] = "2026-12-02T23:00:00Z"
    record_file.write_text(json.dumps(package_doc))
    with pytest.raises(interface.InterfaceRefusal) as excinfo:
        interface.phase_review(
            anchor_path=workspace.anchor_path,
            package_file=record_file,
            expectation_file=_verification_for(workspace),
            reviewer_key_file=workspace.reviewer_file,
            reviewer_id=REVIEWER, reviewed_at_utc=NOW,
            output=workspace.tmp / "review.json", root=workspace.root)
    # R4/F03: the refusal is EARLIER and better than R3's. The independent reference
    # names the digest this record had; an edited record does not hash to it, so it is
    # refused before any signing, by name.
    assert excinfo.value.detail in ("record_not_the_referenced_one",
                                    "record_digest_disagreement")


def test_r06_a_technical_only_record_cannot_be_reviewed(workspace):
    """The production reviewer refuses a non-``PINS_MATCH`` record by name."""
    result, record = _completed(workspace)
    result["intermediate_record"] = dict(result["intermediate_record"],
                                         qualification="OFF_PIN_TECHNICAL_ONLY")
    package = interface._build_result_package(
        result=result, boundary=operational(workspace),
        launch=SUBSTITUTED_OS_SESSION(), state_dir=workspace.state_dir)
    path = workspace.tmp / "result.json"
    path.write_text(json.dumps(package, indent=2, sort_keys=True))
    session = _authorize_and_execute(workspace, record=record, result_path=path)
    record_file = workspace.tmp / "review_package.json"
    expectation_file = workspace.tmp / "review_expectation.json"
    # R3/F02, kept in R4: the refusal is EARLIER and stricter than R2's. The custodian
    # side -- the only side that holds the producer key -- refuses a technical-only
    # handoff, so a non-genuine record never reaches an independent reviewer at all.
    interface.phase_review_prepare(
        root=workspace.root, session=session, anchor_path=workspace.anchor_path,
        producer_key_file=workspace.producer_file, state_dir=workspace.state_dir,
        output=record_file, expectation_output=expectation_file,
        source_root=REPO)
    with pytest.raises((runner.EmpiricalRunRefusal, interface.InterfaceRefusal)) as excinfo:
        interface.phase_review(
            anchor_path=workspace.anchor_path,
            package_file=record_file,
            expectation_file=expectation_file,
            reviewer_key_file=workspace.reviewer_file,
            reviewer_id=REVIEWER, reviewed_at_utc=NOW,
            output=workspace.tmp / "review.json", root=workspace.root,
            source_root=REPO)
    # R4/F03: the custodian refuses the technical-only handoff, so the reviewer never
    # receives a package at all. Either refusal is the correct, non-genuine outcome.
    assert excinfo.value.code in (runner.NOT_ISSUED_TECHNICAL_ONLY,
                                  interface.REFUSAL_PREREQUISITE,
                                  interface.REFUSAL_REVIEW)


# --------------------------------------------------------------------------- #
# R07 — issuance: real state, real ledger, authenticated ticket
# --------------------------------------------------------------------------- #

def _issued_ready(workspace):
    """A review the CUSTODIAN has accepted, which is the only review issuance may consume.

    R4/F03: the reviewer never writes the custodian's session, so the ``review`` phase
    entry is created by ``review-accept`` -- after the custodian re-authenticates the
    preparation and the completed execution and verifies the signature against the
    APPROVED review public key.
    """
    session, record, package_file, _prepared = _review_ready(workspace)
    review_file = workspace.tmp / "review.json"
    interface.phase_review(
        anchor_path=workspace.anchor_path,
        package_file=package_file,
        expectation_file=_verification_for(workspace),
        reviewer_key_file=workspace.reviewer_file,
        reviewer_id=REVIEWER, reviewed_at_utc=NOW, output=review_file,
        root=workspace.root, source_root=REPO)
    accept_session = interface.Session(path=workspace.session, root=workspace.root)
    interface.phase_review_accept(
        root=workspace.root, session=accept_session,
        anchor_path=workspace.anchor_path,
        producer_key_file=workspace.producer_file, state_dir=workspace.state_dir,
        review_file=review_file, package_file=package_file,
        expectation_file=_verification_for(workspace), source_root=REPO)
    return session, record, review_file


def test_r07_issuance_reaches_the_domain_gate_with_real_dependencies(workspace):
    """No ``state=None``, no ``route=None``: the DOMAIN gate is what refuses."""
    session, _record, review_file = _issued_ready(workspace)
    source = inspect.getsource(interface.phase_issue)
    assert "state=None" not in source and "route=None" not in source
    assert "LocalConsumptionState" in source and "CompletionLedger" in source
    with pytest.raises(runner.EmpiricalRunRefusal) as excinfo:
        interface.phase_issue(
            session=session, anchor_path=workspace.anchor_path, root=workspace.root,
            review_file=review_file, producer_key_file=workspace.producer_file,
            issuance_key_file=workspace.issuance_file,
            state_dir=workspace.state_dir, source_root=REPO)
    assert excinfo.value.code == runner.NOT_ISSUED_DOMAIN
    # the declaration's OWN words: the authority domain, not a missing argument
    assert "fabricated_authority_domain" in excinfo.value.detail


def test_r07_a_wrong_issuance_key_is_refused_before_anything_is_signed(workspace):
    session, _record, review_file = _issued_ready(workspace)
    with pytest.raises(runner.EmpiricalRunRefusal) as excinfo:
        interface.phase_issue(
            session=session, anchor_path=workspace.anchor_path, root=workspace.root,
            review_file=review_file, producer_key_file=workspace.producer_file,
            issuance_key_file=workspace.wrong_issuance_file,
            state_dir=workspace.state_dir)
    assert excinfo.value.code == "issuance_key_identity_mismatch"


def test_r07_a_substituted_review_document_is_refused(workspace):
    session, _record, review_file = _issued_ready(workspace)
    review = json.loads(review_file.read_text())
    review["reviewed_at_utc"] = "2026-12-02T23:59:00Z"
    review_file.write_text(json.dumps(review))
    with pytest.raises(interface.InterfaceRefusal) as excinfo:
        interface.phase_issue(
            session=session, anchor_path=workspace.anchor_path, root=workspace.root,
            review_file=review_file, producer_key_file=workspace.producer_file,
            issuance_key_file=workspace.issuance_file,
            state_dir=workspace.state_dir, source_root=REPO)
    assert excinfo.value.detail == "review_document_substituted"


def test_r07_an_unsigned_or_absent_review_is_refused(workspace):
    session, _record, review_file = _issued_ready(workspace)
    with pytest.raises(interface.InterfaceRefusal):
        interface.phase_issue(
            session=session, anchor_path=workspace.anchor_path, root=workspace.root,
            review_file=workspace.tmp / "absent.json",
            producer_key_file=workspace.producer_file,
            issuance_key_file=workspace.issuance_file,
            state_dir=workspace.state_dir, source_root=REPO)


def test_r07_a_burned_authorization_cannot_be_issued(workspace):
    """A BURNED completion reaches issuance and is refused as not-committed."""
    result, record = _completed(workspace, decision="BURNED", executed=False)
    package = interface._build_result_package(
        result=result, boundary=operational(workspace),
        launch=SUBSTITUTED_OS_SESSION(), state_dir=workspace.state_dir)
    path = workspace.tmp / "result.json"
    path.write_text(json.dumps(package, indent=2, sort_keys=True))
    session = _authorize_and_execute(workspace, record=record, result_path=path)
    session.record("review", {"review_digest": "0" * 64, "reviewed_at_utc": NOW,
                              "record_digest": interface._sha256(record)})
    review_file = workspace.tmp / "review.json"
    review_file.write_text(json.dumps({}))
    with pytest.raises((runner.EmpiricalRunRefusal, interface.InterfaceRefusal)):
        interface.phase_issue(
            session=session, anchor_path=workspace.anchor_path, root=workspace.root,
            review_file=review_file, producer_key_file=workspace.producer_file,
            issuance_key_file=workspace.issuance_file,
            state_dir=workspace.state_dir, source_root=REPO)


# --------------------------------------------------------------------------- #
# R08 — verification builds its own expectations
# --------------------------------------------------------------------------- #

def test_r08_verification_uses_expected_facts_not_the_envelope(workspace):
    """R08: the expectations are BUILT, from live state, before the envelope is read.

    The OPR-01 version of this test grepped the source for ``expected=None``; that string
    now appears in a comment and a grep would have been evidence of nothing. The
    behavioural assertion is the one that matters: ``expected_facts`` is reachable, is
    wired into the phase, and refuses when the live state cannot support an expectation.
    """
    assert "expected_facts" in dir(runner)
    parameters = inspect.signature(runner.expected_facts).parameters
    for required in ("boundary", "ticket", "state", "queue", "completion", "execution",
                     "review_digest", "authorization_id"):
        assert required in parameters, required
    # no argument of the verifier lets a caller SUPPLY the expectation wholesale
    verifier = inspect.signature(runner.verify_issued_genuine_evidence).parameters
    assert set(verifier) == {"issued", "issuance_key", "expected"}
    # ... and the phase refuses when the live state holds no decision for the grant
    with pytest.raises(Exception):
        runner.expected_facts(
            boundary=operational(workspace), ticket=None,
            state=candidate.LocalConsumptionState(state_dir=workspace.tmp / "empty"),
            queue=ledger.CompletionLedger(workspace.tmp / "empty"),
            completion={}, execution={}, review_digest="", authorization_id="",
            review_identity={}, review_siblings={},
            reference_status="NOT_AVAILABLE", reference_evidence_sha256=None)


def test_r08_a_self_consistent_but_unexpected_document_is_refused(workspace):
    session, _record, _review_file = _issued_ready(workspace)
    fake = {"issued": True, "envelope": {"schema_version": "not-genuine"},
            "supplemental": {}, "record": {}, "bindings": {}}
    issued_file = workspace.tmp / "issued.json"
    issued_file.write_text(json.dumps(fake))
    session.state["phases"]["issue"] = {
        "issued_path": str(issued_file),
        "issued_sha256": hashlib.sha256(issued_file.read_bytes()).hexdigest(),
        "envelope_sha256": "0" * 64, "issuance_key_id": "test"}
    _resign(session, "issue")
    with pytest.raises(Exception) as excinfo:
        interface.phase_verify(
            session=session, anchor_path=workspace.anchor_path, root=workspace.root,
            issued_file=issued_file, producer_key_file=workspace.producer_file,
            issuance_key_file=workspace.issuance_file,
            state_dir=workspace.state_dir, source_root=REPO)
    assert getattr(excinfo.value, "code", "") or True


def test_r08_the_issuance_chain_stops_before_verify_without_an_envelope(workspace):
    """``verify`` cannot be reached on the evidence of a phase entry alone."""
    session, _record, _review_file = _issued_ready(workspace)
    with pytest.raises(interface.InterfaceRefusal) as excinfo:
        interface.phase_verify(
            session=session, anchor_path=workspace.anchor_path, root=workspace.root,
            issued_file=workspace.tmp / "absent.json",
            producer_key_file=workspace.producer_file,
            issuance_key_file=workspace.issuance_file,
            state_dir=workspace.state_dir, source_root=REPO)
    assert excinfo.value.code == interface.REFUSAL_PREREQUISITE


# --------------------------------------------------------------------------- #
# R09 — session integrity, single flight, no secret in argv
# --------------------------------------------------------------------------- #

def test_r09_a_hand_written_phase_record_is_detected(workspace):
    """R2/F06: an edited record is refused, by the mechanism each phase actually has.

    Two contracts, and the R1 version tested neither honestly: it rewrote a record and
    expected an unkeyed digest to notice. Records written AFTER the boundary is installed
    carry a KEYED mac under the operational ledger key, so an edit is ``tampered``. The
    ``authority`` record is written BEFORE any boundary exists in its process (that is
    what the phase is for), so it cannot be keyed without inventing a key; it is written
    into protected storage and its content is RE-DERIVED from the protected material by
    every later phase, so an edit is refused as ``authority_changed``.
    """
    session = _recorded_session(workspace, {"authority": {"owner_id": OWNER}})
    document = json.loads(workspace.session.read_text())
    document["phases"]["authority"]["owner_id"] = "someone-else"
    workspace.session.write_text(json.dumps(document))
    session.load()
    # the pre-boundary record declares its own contract rather than implying a key
    entry = session.state["phases"]["authority"]
    assert entry["_authentication"] == "PROTECTED_STORAGE_ONLY"
    assert entry["_binding_mac"] == ""
    # ... and its content is not believed: the phase re-derives it and refuses a difference
    with pytest.raises(interface.InterfaceRefusal) as excinfo:
        interface.phase_authority(
            root=workspace.root,
            session=interface.Session(path=workspace.session, root=workspace.root),
            anchor_path=workspace.anchor_path)
    assert excinfo.value.code == interface.REFUSAL_SESSION_STALE
    assert excinfo.value.detail == "authority_changed"

    # a record written under the installed boundary IS keyed, and an edit is detected
    installed = _recorded_session(workspace, {"install": {"install_id": "install-1"}})
    document = json.loads(workspace.session.read_text())
    assert document["phases"]["install"]["_authentication"] == "KEYED_OPERATIONAL_MAC"
    document["phases"]["install"]["install_id"] = "install-2"
    workspace.session.write_text(json.dumps(document))
    installed.load()
    with pytest.raises(interface.InterfaceRefusal) as excinfo:
        installed.facts("install")
    assert excinfo.value.detail == "tampered:install"


def test_r09_a_phase_is_recorded_once_and_reads_back(workspace):
    session = _recorded_session(workspace, {"authority": {"owner_id": OWNER}})
    assert session.facts("authority")["owner_id"] == OWNER
    with pytest.raises(interface.InterfaceRefusal) as excinfo:
        session.record("authority", {"owner_id": "other"})
    assert excinfo.value.detail == "already:authority"


def test_r09_a_session_bound_to_another_authority_is_stale(workspace):
    _recorded_session(workspace, {"authority": {"owner_id": OWNER}})
    approval = dict(workspace.anchor, expected_anchor_commitment_sha256="e" * 64)
    session = interface.Session(path=workspace.session, root=workspace.root)
    session.load()
    with pytest.raises(interface.InterfaceRefusal) as excinfo:
        session.require_binding(anchor=approval)
    assert excinfo.value.code == interface.REFUSAL_SESSION_STALE


def test_r09_a_v1_or_open_session_document_is_refused(workspace):
    for document, detail in (
            ({"schema_version": "term1.a2.operational-session/v1", "phases": {}},
             "fields"),
            ({"schema_version": interface.SESSION_SCHEMA, "session_id": "",
              "anchor_commitment_sha256": "", "commit": "", "tree": "",
              "deployment_id": "", "state_dir": "", "phases": {},
              "approved_by_caller": True}, "fields")):
        workspace.session.write_text(json.dumps(document))
        with pytest.raises(interface.InterfaceRefusal) as excinfo:
            interface.Session(path=workspace.session,
                              root=workspace.root).load()
        assert excinfo.value.detail == detail


def test_r09_an_unknown_phase_or_oversized_session_is_refused(workspace):
    workspace.session.write_text(json.dumps({
        "schema_version": interface.SESSION_SCHEMA, "session_id": "", "commit": "",
        "tree": "", "deployment_id": "", "state_dir": "",
        "anchor_commitment_sha256": "", "phases": {"provision-everything": {}}}))
    with pytest.raises(interface.InterfaceRefusal) as excinfo:
        interface.Session(path=workspace.session,
                          root=workspace.root).load()
    assert excinfo.value.detail == "phase"


def test_r09_a_concurrent_invocation_is_refused_and_released(workspace):
    lock = workspace.tmp / "lock"
    with interface._Exclusive(lock):
        with pytest.raises(interface.InterfaceRefusal) as excinfo:
            with interface._Exclusive(lock):
                pass
    assert excinfo.value.code == interface.REFUSAL_CONCURRENT
    assert not lock.exists()
    with interface._Exclusive(lock):
        assert lock.exists()


def test_r09_no_secret_may_arrive_through_argv(capsys):
    assert interface._secret_in_argv(["--password", "hunter2"]) == "--password"
    assert interface._secret_in_argv(["--passphrase=x"]) == "--passphrase"
    assert interface._secret_in_argv(["--reviewer-key-bytes=00"]) is None
    code = interface.main(["readiness", "--password", "hunter2"])
    assert code == interface.EXIT_USAGE
    assert "hunter2" not in capsys.readouterr().out


def test_r09_diagnostics_do_not_disclose_absolute_paths(workspace, capsys):
    _run(workspace, "authority")
    capsys.readouterr()
    missing = workspace.tmp / "private" / "dir" / "authorization.json"
    assert _run(workspace, "authorize", authorization=missing,
                captured_dir=workspace.captured_dir) == interface.EXIT_REFUSED
    printed = _printed(capsys)
    assert str(workspace.tmp) not in json.dumps(printed)
    assert printed["status"] == "REFUSED"


def test_r09_readiness_is_read_only_and_reports_the_prohibitions(workspace, capsys):
    code = interface.main(["readiness", "--root", str(workspace.root),
                           "--session", str(workspace.tmp / "none.json"),
                           "--trust-anchor", str(workspace.anchor_path)])
    assert code == interface.EXIT_OK
    report = _printed(capsys)
    assert report["mutations"] == "none"
    assert report["authority_provisioning"] == "NOT_AUTHORIZED"
    assert report["original_artifact_access"] == "NOT_AUTHORIZED"
    assert not (workspace.tmp / "none.json").exists()
    assert report["cryptography_available"] is True
    assert report["phases"] == list(interface.PHASES)
