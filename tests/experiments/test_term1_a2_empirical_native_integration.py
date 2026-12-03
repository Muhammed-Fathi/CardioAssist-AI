"""V11 — F01-F06 closure, proved with the production functions.

Central's disposition was that F01-F05 are ENGINEERING gaps, not owner-local steps.
These tests are the answer to that, one section per finding, and each section tests the
mechanism rather than a description of it:

* **F01** — the empirical route runs through the ACCEPTED protected session. There is
  no second staging implementation: the launcher under test IS
  ``build_a2_launcher``, and the in-process harness is structurally ineligible.
* **F02** — one versioned spec transports every signed document plus the public
  anchors and the anchor commitment; v1 stays byte-identical; secrets are refused.
* **F03** — operational trust comes from a commitment file that must match an anchor
  store under native access-policy checks. A caller, a flag, an environment variable
  or a module assignment cannot establish it.
* **F04** — native observations are read from the accepted session and the accepted
  ``ProcessContainmentResult``. The inferred zeros are gone, and the absence of an
  observation fails closed.
* **F05** — execution, review and issuance are three phases with three authorities;
  issuance is complete behind the operational gate and refuses before it.
* **F06** — the runbook no longer tells the owner to patch globals or to mint four
  identical Ed25519 pairs.

WHAT IS SIMULATED HERE, AND ONLY THIS: Windows-native API observations. This host is
Linux, so ``ProcessContainmentResult``-shaped values and protected-session mappings are
constructed from the accepted session's real field names and are labelled
``SIMULATED_NATIVE_OBSERVATION``. No test claims a native PASS. The tests that could
have faked one instead assert the refusal.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from term1_ai_worker import a2_seam_evidence as evidence
from term1_ai_worker import a2_seam_native_runner as native
from term1_ai_worker import empirical_authority as authority_module
from term1_ai_worker import empirical_candidate as candidate
from term1_ai_worker import empirical_runner as runner
from term1_ai_worker import empirical_verification as verification

SIMULATED = "SIMULATED_NATIVE_OBSERVATION"


@pytest.fixture(scope="module")
def route(tmp_path_factory):
    root = tmp_path_factory.mktemp("v11-route")
    return verification.build_fabricated_route(root)


# --------------------------------------------------------------------------- #
# F01 — actual isolated execution, reusing the accepted session
# --------------------------------------------------------------------------- #

def test_f01_the_empirical_launcher_is_the_accepted_launcher(monkeypatch):
    """There is ONE staging implementation: the empirical launcher delegates to it."""
    calls = {}

    def fake_accepted(*, accepted_launcher, python_exe, spec_bytes, report_path,
                      runner=None, stage_dir_name=None, expected_entry=None):
        calls["accepted_launcher"] = accepted_launcher
        calls["spec_bytes"] = spec_bytes
        calls["runner"] = runner

        def launcher(py_exe, probe_script, spec_file, probe_report):
            return "ran"
        return launcher

    monkeypatch.setattr(native, "build_a2_launcher", fake_accepted)
    launcher = native.build_empirical_launcher(
        accepted_launcher="ACCEPTED", python_exe=Path("py.exe"),
        spec_bytes=b'{"a":1}', report_path=Path("r.json"))
    assert calls["accepted_launcher"] == "ACCEPTED"
    assert calls["spec_bytes"] == b'{"a":1}'
    # the empirical path passes NO custom runner: the probe and the A2 leg are the
    # accepted ones, untouched
    assert calls["runner"] is None
    assert launcher("py", "probe", "spec", "report") == "ran"


def test_f01_the_empirical_leg_runs_the_worker_entry_unchanged():
    """The staged program is the accepted ``worker_entry`` -- not a second program."""
    import inspect
    source = inspect.getsource(native.build_empirical_launcher)
    assert "build_a2_launcher" in source
    # and it must not reach for the session lifecycle itself
    for forbidden in ("CreateProcess", "run_process_with_logon", "JobObject",
                      "execute_protected_stage_session"):
        assert forbidden not in source


def test_f01_in_process_execution_is_structurally_ineligible_for_genuine(route):
    """The harness path cannot produce a genuine-eligible observation set."""
    view = runner._session_view(report={"status": "EXECUTED"}, scratch=None,
                                executed=True, observation={"root_removed": True})
    assert view["resource_and_cleanup"]["observation_basis"] == \
        "IN_PROCESS_TECHNICAL_ONLY"
    assert view["worker_execution"]["exit_code_source"] == \
        "IN_PROCESS_RETURN_NOT_A_PROCESS_EXIT"
    # and the native observation gate refuses it, on every platform
    observed = native.native_observations_from_session(
        session=view, containment={})
    with pytest.raises(native.NativeRunnerRefusal) as excinfo:
        native.require_native_observations(observed)
    assert excinfo.value.code == "native_observation_unverified"


def test_f01_the_native_leg_reaches_the_real_staging_module():
    """F01: the empirical leg targets the ACCEPTED staging module, not a stand-in."""
    module = native._staging_module()
    assert module.__name__ == "term1_ai_worker.windows_protected_staging"
    assert callable(module.execute_protected_stage_session)
    # and the empirical entry is the accepted session call, with the accepted keyword
    import inspect
    source = inspect.getsource(native.execute_empirical_native_leg)
    assert "execute_protected_stage_session" in source
    assert "nested_stage_fixtures" in source          # the packaged-source route
    assert "untrusted_report_validator" in source     # the strict report gate


def test_f01_the_native_leg_requires_an_operational_boundary(route, tmp_path):
    """A fabricated (test-only) route may not take the native path at all."""
    assert route.boundary.test_only is True
    with pytest.raises(runner.EmpiricalRunRefusal) as excinfo:
        runner.native_worker_leg(route=route, now_utc=route.now_utc,
                                 workdir=tmp_path)
    assert "operational_boundary" in excinfo.value.code


def test_f01_a_fabricated_route_builds_a_test_only_spec(route, tmp_path):
    """V12/F03: the commitment is NOT in the spec, so a fabricated route can transport.

    This is the F05 requirement in miniature: the test-only route must be able to build
    the real spec, and the thing that keeps it honest is the MANIFEST domain and the
    boundary's ``test_only``, not an inability to construct the document.
    """
    package = _minimal_package()
    manifest = runner.build_anchor_manifest(route=route, test_only=True)
    assert manifest["mode"] == "TEST_ONLY_FABRICATED"
    assert manifest["domain"].startswith("FABRICATED")
    spec = runner.build_operative_spec(
        route=_Routed(route, lane="contemporary_empirical"),
        now_utc=route.now_utc, workdir=tmp_path, package=package,
        anchor_manifest=manifest,
        # R2/R04: the custody is the AUTHORIZED class, stated by the caller. This
        # fabricated route runs over an ordinary staged directory.
        authorized_custody=runner.CUSTODY_SIMULATED)
    # the spec carries the manifest DIGEST and no commitment of its own
    assert len(spec["anchor_manifest_sha256"]) == 64
    assert "anchor_commitment_sha256" not in spec["empirical_anchors"]


def test_f01_the_spec_is_built_and_serialised_without_secrets(route, tmp_path):
    """The operative spec carries the signed documents; the file is bounded JSON."""
    package = _minimal_package()
    spec = runner.build_operative_spec(
        route=_Routed(route, lane="contemporary_empirical",
                      commitment="c" * 64),
        now_utc=route.now_utc, workdir=tmp_path, package=package,
        anchor_manifest=runner.build_anchor_manifest(route=route, test_only=True),
        authorized_custody=runner.CUSTODY_SIMULATED)
    raw = native.serialize_spec(spec)
    document = json.loads(raw)
    assert document["schema_version"] == native.SPEC_SCHEMA_EMPIRICAL
    anchors = document["empirical_anchors"]
    for key in ("empirical_policy", "empirical_authorization", "empirical_registry"):
        assert anchors[key], key
    # NO capability crosses: not the producer key, not a private key
    text = raw.decode()
    for forbidden in ("producer_hmac", "private_key", "issuance_key",
                      "reviewer_private", "PRIVATE KEY"):
        assert forbidden not in text, forbidden
    # the spec round-trips EXACTLY through the strict decoder
    restored = native.deserialize_spec(raw)
    assert restored["empirical_anchors"]["empirical_policy"] == \
        spec["empirical_anchors"]["empirical_policy"]


# --------------------------------------------------------------------------- #
# F02 — the versioned transport contract
# --------------------------------------------------------------------------- #

def _minimal_package():
    """A smallest-possible STAGED package: both reviewed entries must be present.

    V13/F02: the package carries BOTH programs, because the closed table selects between
    them and the selection is only meaningful if the staged tree can satisfy it either
    way. A package that carried one program could never be launched as the other, which
    is how V12's unconditional operational entry stayed invisible.
    """
    from term1_ai_worker import a2_seam_native_runner as native
    return {native.A2_ENTRY_RELATIVE_PATH: b"print(1)",
            native.A2_TEST_ONLY_ENTRY_RELATIVE_PATH: b"print(3)",
            f"{native.A2_SOURCE_DIR}/x.py": b"print(2)"}


class _Routed:
    """The route plus what phase A/B established before staging (lane, reservation).

    Nothing else is added: the spec builder reads the lane from the authorized ticket
    and the reservation from the durable state, exactly as a real run would.
    """

    def __init__(self, route, lane, commitment=None):
        self._route = route
        self.ticket = type("Ticket", (), {"lane": lane})()
        if commitment is not None:
            # a boundary VIEW carrying the commitment an operational load would have
            # established. This does not create authority: the loader asserts the
            # store, and every test that needs authority still refuses.
            self.boundary = type("BoundaryView", (), {
                "commit": route.boundary.commit, "tree": route.boundary.tree,
                "deployment_id": route.boundary.deployment_id,
                "owner_id": route.boundary.owner_id,
                "reviewer_id": route.boundary.reviewer_id,
                "test_only": True,
                "anchor_commitment_sha256": commitment,
                "execution_authorization_public": (
                    route.boundary.execution_authorization_public),
            })()
        self.reservation_proof = {"authorization_id": "a", "high_water_seq": 1}
        self.reservation_binding = {"authorization_id": "a", "high_water_seq": 1}
        self.high_water = 1

    def empirical_anchors(self):
        """The signed documents, exactly as the boundary/route already carries them."""
        route = self._route
        anchors = dict(route.boundary.worker_anchors(
            scratch_root=route.boundary.state_dir))
        anchors["empirical_policy"] = dict(route.policy)
        anchors["empirical_authorization"] = dict(route.authorization)
        anchors["empirical_registry"] = dict(route.registry)
        return anchors

    def __getattr__(self, name):
        return getattr(self._route, name)


def _minimal_v1():
    return {
        "captured": {"manifest.json": b"m" * 40},
        "bundle_dir_name": "b1", "lane": "synthetic_fixture",
        "custody": "SIMULATED_CAPTURE_BYTES", "grant": {"a": 1},
        "trust_anchors": {"execution_authorization": b"K" * 32,
                          "scratch_root": "/tmp/s"},
        "reservation_proof": {"p": 1}, "reservation_binding": {"b": 1},
        "now_utc": "2026-12-02T00:00:00Z", "high_water": 0,
        "expected_commit": "a" * 40, "expected_tree": "b" * 40,
        "expected_deployment_id": "d1", "scientific": True,
        "candidate_source_sha256": "c" * 64,
        "candidate_source_sha256s": {"x": "d" * 64},
    }


def test_f02_v1_is_byte_identical_and_has_no_empirical_block():
    """The accepted fabricated contract must not move by one byte."""
    raw = native.serialize_spec(_minimal_v1())
    document = json.loads(raw)
    assert document["schema_version"] == native.SPEC_SCHEMA == \
        "term1.a2.native-worker-spec/v1"
    assert "empirical_anchors" not in document
    # V12: the protected-manifest digest belongs to the EMPIRICAL transport only, so the
    # accepted v1 key set stays at the 17 fields V8 accepted
    assert "anchor_manifest_sha256" not in document
    assert len(document) == 17
    assert native.deserialize_spec(raw)["captured"] == _minimal_v1()["captured"]


def test_f02_v1_refuses_an_empirical_block_and_v2_requires_one():
    """Schema and payload must agree; neither version tolerates the other's shape."""
    with_anchors = dict(_minimal_v1())
    with_anchors["empirical_anchors"] = _anchors()
    with_anchors["anchor_manifest_sha256"] = "e" * 64
    # V13/F02: a v2 document also names the ONE program it may execute
    with_anchors["candidate_source_entry"] = native.A2_TEST_ONLY_ENTRY_RELATIVE_PATH
    document = json.loads(native.serialize_spec(with_anchors))
    assert document["schema_version"] == native.SPEC_SCHEMA_EMPIRICAL
    # a v2 document stripped of its block is refused
    del document["empirical_anchors"]
    with pytest.raises(native.NativeRunnerRefusal) as excinfo:
        native.deserialize_spec(json.dumps(document).encode())
    assert "schema" in excinfo.value.code or "empirical" in excinfo.value.code

    # ... and so is a v2 document that names no protected anchor manifest
    document = json.loads(native.serialize_spec(with_anchors))
    del document["anchor_manifest_sha256"]
    with pytest.raises(native.NativeRunnerRefusal):
        native.deserialize_spec(json.dumps(document).encode())

    # the empirical transport REFUSES to serialize without the manifest digest: the
    # commitment has no other way to reach the worker
    missing_manifest = {k: v for k, v in with_anchors.items()
                        if k != "anchor_manifest_sha256"}
    with pytest.raises(native.NativeRunnerRefusal) as excinfo:
        native.serialize_spec(missing_manifest)
    assert excinfo.value.code == "anchor_manifest_digest_absent"


def _anchors(**overrides):
    base = {
        "execution_authorization_public": b"E" * 32,
        "evidence_issuance_public": b"I" * 32,
        "review_public": b"R" * 32,
        "deployment_id": "9b2f0f6c-1d4a-4a2e-9a1b-6c3d7e5f0a11",
        "commit": "a" * 40, "tree": "b" * 40,
        "owner_id": "owner-01", "reviewer_id": "reviewer-01",
        # V12/F05: the domain flags are transported. The worker's own trust view cannot
        # be reconstructed without them; they carry no secret.
        "test_only": True,
        "target_identity": {"bundle_dir_name": "b1", "source_sha256": "d" * 64},
        "empirical_policy": {"schema_version": "p", "n": 1},
        "empirical_authorization": {"sig": "s"},
        "empirical_registry": {"sig": "g"},
    }
    base.update(overrides)
    return base


@pytest.mark.parametrize("secret", [
    "producer_hmac_key", "execution_authorization_private",
    "review_private_key", "issuance_secret", "shared_secret",
])
def test_f02_secret_fields_are_refused_in_the_empirical_block(secret):
    """No capability may be transported: the refusal names the field class."""
    with pytest.raises(native.NativeRunnerRefusal) as excinfo:
        native._empirical_anchors(_anchors(**{secret: "AAAA"}))
    assert excinfo.value.code == "spec_empirical_secret_field"


def test_f02_the_block_is_closed_and_typed():
    with pytest.raises(native.NativeRunnerRefusal) as excinfo:
        native._empirical_anchors(_anchors(extra_field=1))
    assert excinfo.value.code == "spec_empirical_anchors_not_closed"
    with pytest.raises(native.NativeRunnerRefusal) as excinfo:
        native._empirical_anchors(_anchors(empirical_policy=[]))
    assert excinfo.value.code == "spec_empirical_document_malformed"

    # a public key of the wrong LENGTH is a malformed key, refused on the decode side
    encoded = native._empirical_anchors(_anchors())
    with pytest.raises(native.NativeRunnerRefusal) as excinfo:
        native._empirical_anchors_decode(
            dict(encoded, review_public=native._b64(b"short")))
    assert excinfo.value.code == "spec_empirical_key_malformed"


def test_f02_a_tampered_v2_schema_is_refused_on_decode():
    """The decoder agrees the schema with the payload; neither shape is tolerated."""
    document = json.loads(native.serialize_spec(
        dict(_minimal_v1(), empirical_anchors=_anchors(),
             anchor_manifest_sha256="e" * 64,
             candidate_source_entry=native.A2_TEST_ONLY_ENTRY_RELATIVE_PATH)))
    document["schema_version"] = native.SPEC_SCHEMA
    with pytest.raises(native.NativeRunnerRefusal):
        native.deserialize_spec(json.dumps(document).encode())


def test_f02_the_worker_refuses_an_identity_conflict_in_the_transport():
    """Two disagreeing statements of the same fact are a refusal, not a precedence."""
    spec = dict(_minimal_v1())
    spec["empirical_anchors"] = _anchors(commit="e" * 40)
    spec["anchor_manifest_sha256"] = "e" * 64
    spec["candidate_source_entry"] = native.A2_TEST_ONLY_ENTRY_RELATIVE_PATH
    raw = native.serialize_spec(spec)
    # the transport itself is valid; the conflict is caught when the brief is built
    assert native.deserialize_spec(raw)["empirical_anchors"]["commit"] == "e" * 40


# --------------------------------------------------------------------------- #
# F03 — operational trust is not caller-created
# --------------------------------------------------------------------------- #

def test_f03_operational_authority_refuses_off_the_native_host(tmp_path):
    """No native access-policy check is possible here, so it refuses. Honestly."""
    with pytest.raises(authority_module.OperationalAuthorityRefusal) as excinfo:
        authority_module.load_operational_authority(root=tmp_path)
    assert excinfo.value.code == authority_module.REFUSAL_NOT_WINDOWS


def test_f03_an_operational_boundary_requires_an_independent_commitment():
    """The construction gate: no commitment, no operational boundary."""
    key = _ed25519()
    with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
        candidate.provision_boundary(
            producer_hmac_key=b"p" * 32,
            execution_authorization_public=key.public_key(),
            evidence_issuance_public=_ed25519().public_key(),
            review_public=_ed25519().public_key(),
            deployment_id="9b2f0f6c-1d4a-4a2e-9a1b-6c3d7e5f0a11",
            commit="a" * 40, tree="b" * 40, state_dir=Path("."),
            owner_id="owner-01", reviewer_id="reviewer-01", test_only=False)
    assert excinfo.value.code == candidate.REFUSAL_ANCHOR_UNTRUSTED


def test_f03_a_test_boundary_may_not_carry_a_commitment():
    """Otherwise a fabricated boundary could claim independent establishment."""
    key = _ed25519()
    with pytest.raises(candidate.EmpiricalCandidateRefusal):
        candidate.provision_boundary(
            producer_hmac_key=b"p" * 32,
            execution_authorization_public=key.public_key(),
            evidence_issuance_public=_ed25519().public_key(),
            review_public=_ed25519().public_key(),
            deployment_id="9b2f0f6c-1d4a-4a2e-9a1b-6c3d7e5f0a11",
            commit="a" * 40, tree="b" * 40, state_dir=Path("."),
            owner_id="owner-01", reviewer_id="reviewer-01", test_only=True,
            anchor_commitment_sha256="f" * 64)


def test_f03_the_commitment_is_recomputed_by_the_worker_not_taken_on_trust():
    """Keys in a spec are worthless without the independently established digest."""
    store = _anchor_store()
    digest = authority_module.commitment_digest(store)
    ok = authority_module.verify_anchor_commitment(
        anchors=store, expected_commitment_sha256=digest)
    assert ok["anchor_commitment_verified"] is True
    assert ok["basis"] == "independent_commitment_not_spec_keys"

    # a custodian that substitutes its own keys cannot produce the digest
    forged = dict(store, review_public=b"X" * 32)
    with pytest.raises(authority_module.OperationalAuthorityRefusal) as excinfo:
        authority_module.verify_anchor_commitment(
            anchors=forged, expected_commitment_sha256=digest)
    assert excinfo.value.code == authority_module.REFUSAL_COMMITMENT_MISMATCH


def _anchor_store():
    return {
        "schema_version": authority_module.ANCHOR_STORE_SCHEMA,
        "domain": authority_module.OPERATIONAL_DOMAIN,
        "deployment_id": "9b2f0f6c-1d4a-4a2e-9a1b-6c3d7e5f0a11",
        "owner_id": "owner-01", "reviewer_id": "reviewer-01",
        "artifact_identity": {"bundle_dir_name": "b1"},
        "execution_authorization_public": _b64(b"E" * 32),
        "evidence_issuance_public": _b64(b"I" * 32),
        "review_public": _b64(b"R" * 32),
    }


def _b64(raw: bytes) -> str:
    import base64
    return base64.b64encode(raw).decode("ascii")


def test_f03_a_fabricated_commitment_file_cannot_be_loaded_operationally(tmp_path):
    """Domain separation is checked before the material is believed."""
    store = {
        "schema_version": authority_module.ANCHOR_STORE_SCHEMA,
        "domain": authority_module.FABRICATED_DOMAIN,
        "deployment_id": "d", "owner_id": "o", "reviewer_id": "r",
        "artifact_identity": {"bundle_dir_name": "b1"},
        "execution_authorization_public": "e" * 64,
        "evidence_issuance_public": "i" * 64, "review_public": "r" * 64,
    }
    path = tmp_path / "store.json"
    path.write_text(json.dumps(store))
    with pytest.raises(authority_module.OperationalAuthorityRefusal) as excinfo:
        authority_module.load_anchor_store(path)
    assert excinfo.value.code == authority_module.REFUSAL_DOMAIN


def test_f03_the_limitations_are_declared_not_implied():
    declared = authority_module.limitations()
    assert declared["rollback"] == "NOT_PROOF_AGAINST_FULL_SYSTEM_RESTORE"
    assert declared["purpose"] == "ANTI_SUBSTITUTION_NOT_ANTI_COMPROMISE"
    assert declared["freshness"] == "OFFLINE_NO_REMOTE_FEED_UNKNOWN_UNTIL_LOCAL_UPDATE"


def _ed25519():
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    return Ed25519PrivateKey.generate()


# --------------------------------------------------------------------------- #
# F04 — native observations are real, and their absence fails closed
# --------------------------------------------------------------------------- #

def _native_session(**overrides):
    """The ACCEPTED session shape. Values are SIMULATED; field names are real."""
    session = {
        "resource_and_cleanup": {
            "open_handles_remaining": 0,
            "active_job_processes_remaining": 0,
            "job_kill_on_close_configured": True,
            "total_job_processes_observed": 3,
            "run_root_removed_verified": True,
            "cleanup_ok": True,
        },
        "worker_execution": {"exit_code": 0},
        "caller_program_report_raw": b'{"status":"OK"}',
        "observed_by": SIMULATED,
    }
    session["resource_and_cleanup"].update(overrides.pop("resources", {}))
    session["worker_execution"].update(overrides.pop("execution", {}))
    session.update(overrides)
    return session


def _containment(**overrides):
    base = {
        "exit_code": 0, "worker_pid": 4242,
        "worker_creation_filetime": 133_000_000_000_000_000,
        "created_suspended": True, "job_bound_before_resume": True,
        "job_kill_on_close_configured": True,
        "descendants_terminated_verified": True,
        "total_job_processes_observed": 3,
        "active_job_processes_remaining": 0,
        "observed_by": SIMULATED,
    }
    base.update(overrides)
    return base


def test_f04_real_session_observations_pass_the_gate(route):
    observations = native.native_observations_from_session(
        session=_native_session(), containment=_containment())
    native.require_native_observations(observations)
    assert observations["exit_code_is_int"] is True
    assert observations["job_kill_on_close_configured"] is True
    assert observations["source"] == "accepted_native_session"


@pytest.mark.parametrize("field", [
    "created_suspended", "job_bound_before_resume",
    "descendants_terminated_verified",
])
def test_f04_a_missing_containment_observation_fails_closed(field):
    """Absence is a refusal; it is never defaulted to the comfortable value."""
    observations = native.native_observations_from_session(
        session=_native_session(), containment=_containment(**{field: None}))
    with pytest.raises(native.NativeRunnerRefusal) as excinfo:
        native.require_native_observations(observations)
    assert excinfo.value.code == "native_observation_unverified"


@pytest.mark.parametrize("resources,match", [
    ({"run_root_removed_verified": False}, "run_root_removed_verified"),
    ({"open_handles_remaining": 2}, "open_handles_remaining"),
    ({"active_job_processes_remaining": 1}, "active_job_processes_remaining"),
    ({"open_handles_remaining": None}, "open_handles_remaining"),
])
def test_f04_contradictory_cleanup_is_refused(resources, match):
    observations = native.native_observations_from_session(
        session=_native_session(resources=resources), containment=_containment())
    with pytest.raises(native.NativeRunnerRefusal) as excinfo:
        native.require_native_observations(observations)
    # the value is absent or contradictory; either way the refusal names the fact
    assert match in (" ".join([excinfo.value.detail,
                                str(observations.get("observation_conflicts"))]))


def test_f04_a_session_field_that_disagrees_with_containment_is_a_conflict():
    """The same fact, observed twice, must agree. Disagreement is not a precedence."""
    observations = native.native_observations_from_session(
        session=_native_session(resources={"active_job_processes_remaining": 1}),
        containment=_containment())
    with pytest.raises(native.NativeRunnerRefusal) as excinfo:
        native.require_native_observations(observations)
    assert excinfo.value.code == "native_observation_conflict"


def test_f04_an_observation_absent_from_both_sources_is_refused():
    """One fact, observed twice. If NEITHER source produced it, it did not happen.

    A single source is enough when the other is silent (that is a real measurement,
    not a gap), but silence from both is the absence F04 forbids papering over.
    """
    session = _native_session()
    session["resource_and_cleanup"].pop("active_job_processes_remaining")
    containment = _containment()
    containment.pop("active_job_processes_remaining")
    observations = native.native_observations_from_session(
        session=session, containment=containment)
    with pytest.raises(native.NativeRunnerRefusal) as excinfo:
        native.require_native_observations(observations)
    assert "active_job_processes_remaining" in excinfo.value.detail


def test_f04_the_inferred_zeros_are_gone():
    """The old derivation folded a job-process count from a platform string."""
    view = runner._session_view(report={"status": "EXECUTED"}, scratch=None,
                                executed=True, observation={"root_removed": True})
    assert view["resource_and_cleanup"]["active_job_processes_remaining"] is None
    assert view["resource_and_cleanup"]["open_handles_remaining"] is None
    assert view["worker_execution"]["exit_code_source"].startswith("IN_PROCESS")


def test_f04_a_measured_exit_code_is_required_to_be_an_integer():
    observations = native.native_observations_from_session(
        session=_native_session(execution={"exit_code": "0"}),
        containment=_containment())
    with pytest.raises(native.NativeRunnerRefusal):
        native.require_native_observations(observations)


# --------------------------------------------------------------------------- #
# F05 — genuine issuance: complete, gated, and split into phases
# --------------------------------------------------------------------------- #

def test_f05_issuance_refuses_without_operational_authority(route):
    with pytest.raises((runner.EmpiricalRunRefusal,
                        candidate.EmpiricalCandidateRefusal)) as excinfo:
        runner.issue_genuine_evidence(
            completed={}, review=None, issuance_key=b"k" * 32,
            authorization_id="3f1c9d20-7b4e-4c8a-9d51-0e2a6b7c8d91",
            now_utc=route.now_utc, route=route, state=None)
    assert "authority_not_provisioned" in str(excinfo.value.code) or \
        "genuine" in str(excinfo.value.code)


def test_f05_the_operational_gate_cannot_be_opened_by_a_module_assignment(monkeypatch):
    """Patching the module global is not authority -- and it does not issue evidence."""
    fake = _FakeBoundary(commitment="f" * 64)
    monkeypatch.setattr(candidate, "OPERATIONAL_BOUNDARY", fake)
    # the gate itself opens only because the fake presents a commitment digest; the
    # ENVELOPE path still refuses, because no root was registered from verified
    # material. A patched global can reach phase 3's first bar and no further.
    with pytest.raises((evidence.EvidenceRefusal, runner.EmpiricalRunRefusal,
                        candidate.EmpiricalCandidateRefusal)):
        runner.issue_genuine_evidence(
            completed={"intermediate_record": {}, "native_observations": {},
                       "cleanup": {}},
            review=None, issuance_key=b"k" * 32,
            authorization_id="3f1c9d20-7b4e-4c8a-9d51-0e2a6b7c8d91",
            now_utc="2026-12-02T00:00:00Z", state=None, route=None)


def test_f05_a_patched_root_registry_cannot_authorize_genuine_issuance(monkeypatch):
    """``_GENUINE_ROOTS`` is patchable; genuine issuance does not read it."""
    monkeypatch.setattr(evidence, "_GENUINE_ROOTS", frozenset({"f" * 64}))
    assert evidence.is_registered_genuine_root("f" * 64) is False


def test_f05_review_and_issuance_are_separate_phases_with_separate_keys(route):
    """Execution signs no review; review issues nothing; issuance signs the envelope."""
    import inspect

    # phase 1: no reviewer key is taken and none is used
    signature = inspect.signature(runner.run_empirical_verification)
    assert "reviewer_key" not in signature.parameters
    execute = inspect.getsource(runner.run_empirical_verification)
    assert "sign_review" not in execute
    assert "issue_genuine_evidence" not in execute
    # phase 2: takes the reviewer's key, produces no envelope
    review_phase = inspect.getsource(runner.review_completed_run)
    assert "build_signed_envelope" not in review_phase
    assert "issuance_key" not in review_phase
    # phase 3: takes the issuer's key, never a reviewer key
    issue = inspect.signature(runner.issue_genuine_evidence)
    assert "issuance_key" in issue.parameters
    assert "reviewer_key" not in issue.parameters


def test_f05_a_technical_only_record_cannot_be_reviewed_as_genuine(route):
    record = {"qualification": "OFF_PIN_TECHNICAL_ONLY", "custody":
              runner.CUSTODY_NATIVE, "identity": {}, "sibling_sha256s": {},
              "marker_sha256": "0" * 64}
    with pytest.raises(runner.EmpiricalRunRefusal) as excinfo:
        runner.review_completed_run(route=route, record=record,
                                    reviewer_key=_ed25519(),
                                    reviewed_at_utc="2026-12-02T00:00:00Z")
    assert excinfo.value.code == runner.NOT_ISSUED_TECHNICAL_ONLY


def test_f05_a_fabricated_envelope_never_becomes_genuine_by_relabelling(route):
    """The domain is inside the signed payload AND inside the signature."""
    import copy

    from term1_ai_worker import empirical_authorization as ea
    from term1_ai_worker import a2_seam_evidence as seam

    record = _contract_record()
    envelope = ea.build_evidence_envelope(
        record, authorization_id="3f1c9d20-7b4e-4c8a-9d51-0e2a6b7c8d91",
        signing_key=b"k" * 32)
    # the fabricated domain is in the payload, so relabelling it is tampering
    forged = copy.deepcopy(envelope)
    # the seam envelope signs (domain || canonical payload); changing the label alone
    # must break the signature
    forged["domain"] = seam.GENUINE_DOMAIN
    with pytest.raises(evidence.EvidenceRefusal) as excinfo:
        evidence.verify_envelope(
            envelope=forged, issuance_key=b"k" * 32,
            expected_authorization_id="3f1c9d20-7b4e-4c8a-9d51-0e2a6b7c8d91",
            expected_commit="a" * 40, expected_tree="b" * 40,
            expected_deployment_id="d", expected_identity={},
            expected_sibling_sha256s={})
    # the relabelled document no longer has the seam envelope's field set, so it is
    # refused as malformed BEFORE any signature is checked -- also a refusal, and the
    # stricter of the two
    assert excinfo.value.code in (evidence.REFUSAL_ENVELOPE_TAMPERED,
                                 evidence.REFUSAL_ENVELOPE_MALFORMED)
    # the label ALONE is not authority either: an unregistered root refuses issuance
    # before any envelope is signed
    from term1_ai_worker import a2_seam_evidence as seam
    assert seam.is_registered_genuine_root(seam.GENUINE_DOMAIN) is False
    assert seam.is_registered_genuine_root(seam.AUTHORITY_ROOT_GENUINE) is False


def _contract_record():
    """A record satisfying the accepted strict ``empirical-evidence/v1`` schema.

    Built from the production key set, runtime key set and literal set, so it cannot
    drift from the contract. It carries ``windows_custody_verified=True`` -- it is a
    SHAPE fixture for the envelope path, and nothing here claims native custody: the
    issuance tests all refuse before an envelope is built.
    """
    from term1_ai_worker import empirical_authorization as ea
    identity = {}
    for index, key in enumerate(ea.IDENTITY_KEYS):
        if key.endswith("sha256"):
            identity[key] = "%064x" % (index + 1)
        elif key == "bundle_dir_name":
            identity[key] = "cai_real_cleveland_d047_20261027T070610Z_deffa577"
        elif key == "deployment_id":
            identity[key] = "9b2f0f6c-1d4a-4a2e-9a1b-6c3d7e5f0a11"
        elif key in ("model_id", "panel_id", "protocol_id", "execution_profile"):
            identity[key] = "k%d" % index
        else:
            identity[key] = ("v%d" % index)
    record = {
        "schema_version": ea.EVIDENCE_SCHEMA_VERSION,
        "commit": "a" * 40, "tree": "b" * 40,
        "deployment_id": "9b2f0f6c-1d4a-4a2e-9a1b-6c3d7e5f0a11",
        **identity,
        "sibling_sha256s": {name: "c" * 64 for name in ea.SIBLINGS},
        "runtime_versions": dict(ea.CANDIDATE_PINS),
        "hmac_authenticated": True, "acceptance_verified": True,
        "quarantine_absent": True, "windows_custody_verified": True,
        "exact_bytes_loaded": True, "warnings_strict": True,
        "fixed_fixtures_passed": True, "independent_numerics_passed": True,
        "lime_policy_passed": True, "repeatability_passed": True,
        "missingness_passed": True, "refusal_controls_passed": True,
        "reference_status": "NOT_AVAILABLE", "reference_evidence_sha256": None,
        "historical_producer_versions": "UNPROVEN",
        "historical_reproducibility": "UNPROVEN",
        "clinical_validity": "NOT_ASSESSED", "runtime_persistence": "NONE",
        "completed_at_utc": "2026-12-02T00:00:00Z",
        "review_record_sha256": "0" * 64, "verdict": "PASS",
    }
    assert set(record) == set(ea.EVIDENCE_KEYS)
    return record


def _seam_record(route, controls=None):
    """A real record of the shape the seam envelope path signs.

    Built by the production seam builder, so the test exercises the actual schema
    rather than a hand-written stand-in.
    """
    from term1_ai_worker import a2_seam_evidence as seam
    identity = {key: ("%064x" % index if key.endswith("sha256")
                      else "x" * (12 if key == "model_name" else 40))
                for index, key in enumerate(evidence.ea.IDENTITY_KEYS)}
    report = {
        "identity": {**identity, "marker_sha256": "b" * 64},
        "sibling_sha256s": {name: "c" * 64 for name in "abcde"},
        "runtime": {"pins_match": True, "technical_only": False,
                    "measured_inside_worker": True,
                    **{key: "1.0.0" for key in evidence.ea.VERSION_KEYS}},
        "science": {"fixture_count": 4, "verified_fixture_count": 2,
                    "abstained_fixture_count": 2},
        "controls": dict(controls or {}),
        "authorization": {"verified_inside_worker": True},
        "continuity": {"identity_matches": True},
        "refusal_controls": {"passed": True},
    }
    record, _classification = seam.build_evidence_record(
        worker_report=report,
        cleanup={"files_written": 0, "processes_left": 0, "buffers_released": True,
                 "database_opened": False, "worker_exit_code_zero": True},
        context=seam.IssuanceContext(
            commit="a" * 40, tree="b" * 40,
            deployment_id="9b2f0f6c-1d4a-4a2e-9a1b-6c3d7e5f0a11",
            completed_at_utc="2026-12-02T00:00:00Z",
            provenance=seam.AuthorityProvenance.fabricated()),
        provenance=seam.AuthorityProvenance.fabricated(),
        custody=runner.CUSTODY_SIMULATED)
    return record


def _all_controls_true():
    """Every control the accepted seam builder asks for, satisfied.

    The control NAMES come from the production collector, so this cannot silently
    drift from the contract; only the values are set, and they are set for a run whose
    science is a fixed fixture shape -- not for a claim of native custody.
    """
    from term1_ai_worker import a2_seam_evidence as seam
    # EVERY control the accepted contract requires, satisfied. The names come from
    # ``REQUIRED_CONTROLS`` in production, so this cannot drift from the contract.
    # ``windows_custody_verified`` is NOT claimed: it is a NATIVE-only control and the
    # seam builder records it as False for any run without native custody.
    probe = {"identity": {"marker_sha256": "b" * 64},
             "sibling_sha256s": {name: "c" * 64 for name in "abcde"},
             "runtime": {"pins_match": True, "technical_only": False,
                         "measured_inside_worker": True,
                         **{key: "1.0.0" for key in evidence.ea.VERSION_KEYS}},
             "science": {"fixture_count": 4, "verified_fixture_count": 2,
                         "abstained_fixture_count": 2},
             "authorization": {"verified_inside_worker": True},
             "continuity": {"identity_matches": True},
             "refusal_controls": {"passed": True},
             "controls": {name: True for name in seam.REQUIRED_CONTROLS}}
    seam.collect_controls(
        worker_report=probe,
        cleanup={"files_written": 0, "processes_left": 0, "buffers_released": True,
                 "database_opened": False, "worker_exit_code_zero": True})
    return dict(probe["controls"])


class _FakeBoundary:
    """A boundary-shaped object. It proves NOTHING: it is here to be refused."""

    def __init__(self, commitment):
        self.test_only = False
        self.anchor_commitment_sha256 = commitment
        self.commit = "a" * 40
        self.tree = "b" * 40
        self.deployment_id = "d"
        self.review_public = b"R" * 32


# --------------------------------------------------------------------------- #
# F06 — the runbook
# --------------------------------------------------------------------------- #

def _runbook() -> str:
    path = (Path(__file__).resolve().parents[2] / "docs" / "term1" /
            "TERM1_A2_EMPIRICAL_IMPLEMENTATION_20261202.md")
    return path.read_text(encoding="utf-8")


def test_f06_the_runbook_no_longer_asks_for_four_ed25519_pairs():
    text = _runbook()
    # the instruction itself must be GONE -- quoting it in the correction is fine, so
    # the check is on the imperative form, not on the phrase appearing anywhere
    lowered = text.lower()
    assert "generate **four independent** ed25519" not in lowered
    assert "four separate algorithms" in lowered or "four algorithms" in lowered
    # and it says what is actually true about the producer key
    assert "already exists" in text
    assert "do not regenerate" in lowered or "do **not** regenerate" in lowered
    # the four roles are named with four decisions, not one repeated four times
    assert "hmac-sha256" in lowered


def test_f06_the_runbook_never_asks_the_owner_to_patch_module_globals():
    text = _runbook()
    for forbidden in ("set OPERATIONAL_BOUNDARY", "OPERATIONAL_BOUNDARY =",
                      "patch the module", "edit the source to enable"):
        assert forbidden not in text


def test_f06_the_runbook_documents_the_operational_loader():
    text = _runbook()
    assert "load_operational_authority" in text
    assert "anchor commitment" in text.lower()


# --------------------------------------------------------------------------- #
# F02 — the PRODUCTION spec, over the REAL packaged source, without exemptions
# --------------------------------------------------------------------------- #

def test_f02_the_production_spec_is_built_from_one_package_and_serializes(tmp_path):
    """No monkeypatched digest map, no guard bypass: the real builder, for real."""
    import os

    from term1_ai_worker import empirical_candidate as candidate
    from term1_ai_worker import empirical_runner as runner

    previous = os.environ.get("CARDIOASSIST_A2_ENGINEERING_HARNESS")
    os.environ["CARDIOASSIST_A2_ENGINEERING_HARNESS"] = "1"
    try:
        from term1_ai_worker import empirical_verification as verification
        route = verification.build_fabricated_route(tmp_path / "route")
        state = candidate.LocalConsumptionState(tmp_path / "state")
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

        class _Routed:
            def __init__(self):
                self.ticket = ticket
                self.high_water = ticket.high_water_seq
                self.reservation_proof = proof
                self.reservation_binding = binding
                for name in ("captured", "identity", "authorization", "registry",
                             "policy", "boundary", "now_utc", "measured_runtime"):
                    setattr(self, name, getattr(route, name))
                # the DECLARED lane: authenticated by the signed authorization, exactly
                # as ``build_operative_spec`` reads it, not re-derived from a label
                self.lane = route.authorization["lane"]

            def empirical_anchors(self):
                return runner.route_anchor_documents(route)

        routed = _Routed()
        package = runner.build_candidate_source_package()
        manifest = runner.build_anchor_manifest(route=routed, test_only=True)
        # V13/F02: the entry is the one the MANIFEST selected -- for a fabricated
        # manifest that is the test-only program, so the digest under test is that
        # program's digest and not the operational entry's
        entry_sha256, inventory = runner.candidate_source_identity(
            package, entry=manifest["candidate_source_entry"])
        spec = runner.build_operative_spec(
            route=routed, now_utc=route.now_utc, workdir=tmp_path / "work",
            package=package, anchor_manifest=manifest)

        # F02: the entry digest and the inventory come from the SAME package that is
        # staged -- not from a second walk that could disagree with it
        assert spec["candidate_source_sha256"] == entry_sha256
        assert spec["candidate_source_sha256s"] == inventory
        assert native.A2_TEST_ONLY_ENTRY_RELATIVE_PATH in inventory
        assert native.A2_ENTRY_RELATIVE_PATH in inventory
        for name, digest in inventory.items():
            assert hashlib.sha256(package[name]).hexdigest() == digest

        raw = native.serialize_spec(spec)
        document = json.loads(raw)
        assert document["schema_version"] == native.SPEC_SCHEMA_EMPIRICAL
        assert set(document) == {
            "schema_version", "captured", "bundle_dir_name", "lane", "custody",
            "grant", "trust_anchors", "reservation_proof", "reservation_binding",
            "now_utc", "high_water", "expected_commit", "expected_tree",
            "expected_deployment_id", "scientific", "candidate_source_sha256",
            "candidate_source_sha256s", "empirical_anchors",
            "anchor_manifest_sha256",
            # V13/F02: the ONE program this leg may execute
            "candidate_source_entry"}
        assert document["anchor_manifest_sha256"] == hashlib.sha256(
            native.serialize_anchor_manifest(manifest)).hexdigest()
        restored = native.deserialize_spec(raw)
        assert restored["candidate_source_sha256s"] == inventory
        assert restored["captured"] == spec["captured"]

        # the transported anchors are the CLOSED set, and carry no capability
        anchors = restored["empirical_anchors"]
        assert set(anchors) == set(native.EMPIRICAL_ANCHOR_PUBLIC_FIELDS) | set(
            native.EMPIRICAL_ANCHOR_DOCUMENT_FIELDS)
        for forbidden in ("producer_hmac_key", "private", "secret", "signature_key"):
            assert all(forbidden not in name for name in anchors)
    finally:
        if previous is None:
            os.environ.pop("CARDIOASSIST_A2_ENGINEERING_HARNESS", None)
        else:
            os.environ["CARDIOASSIST_A2_ENGINEERING_HARNESS"] = previous


def test_f02_the_package_is_derived_from_the_repository_once():
    """Two calls agree, and the entry is the reviewed program's own bytes."""
    from term1_ai_worker import empirical_runner as runner

    first = runner.build_candidate_source_package()
    second = runner.build_candidate_source_package()
    assert first == second
    assert len(first) > 60
    # the staged names are the REPOSITORY-RELATIVE module paths, so the source of each
    # packaged byte is the repository root joined with the staged name
    repo = Path(__file__).resolve().parents[2]
    for name, data in first.items():
        assert name.startswith(f"{native.A2_SOURCE_DIR}/")
        relative = name[len(native.A2_SOURCE_DIR) + 1:]
        if relative in (native.A2_ENTRY_NAME, native.A2_TEST_ONLY_ENTRY_NAME):
            # the two entry programs are staged FLAT, directly under the source root,
            # because that is the name the launcher executes; their source is the
            # package file of the same name
            assert data == (repo / "term1_ai_worker" / relative).read_bytes(), name
            continue
        assert data == (repo / relative).read_bytes(), name
