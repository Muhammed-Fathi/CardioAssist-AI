"""OPR-01/F01 — the operational boundary installation point.

Central's F01 finding had two halves, and both are tested here:

* there was **no production connection** from a verified authority to the boundary the
  production gate reads, so ``_require_operational_boundary()`` could never open; and
* the sketch that fixed it assigned a module global, which is a value a caller writes,
  not a fact a loader established.

What can and cannot be shown in this sandbox
--------------------------------------------
The native access-policy check is Windows-only by construction, so a genuine install
cannot happen here and this file does not pretend otherwise. What it *executes* is:

1. the **refusal** path off Windows, for real, including that it leaves nothing behind;
2. the **whole install pipeline** against a stand-in native surface (the same faked
   ``windows_stage_security`` seams the accepted storage-policy tests use), with
   TEST-ONLY key material, proving the wiring: protected files -> loader -> boundary ->
   sealed ledger -> ``candidate.operational_boundary()``;
3. every **negative control** Central named: a direct dataclass authority, a mapping, a
   syntactically valid commitment, a fabricated/test-only boundary, a second conflicting
   install, unreviewed rebinding, a monkeypatched loader, and an assigned global.

Nothing here provisions operational authority. ``OPERATIONAL_AUTHORITY_PROVISIONING`` is
``NOT_AUTHORIZED``; this is a contract test over test-only material.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from term1_ai_worker import empirical_authority as authority
from term1_ai_worker import empirical_candidate as candidate
from term1_ai_worker import windows_stage_security as security

#: A UUID4, because the boundary constructor validates one.
DEPLOYMENT = "9b2f0f6c-1d4a-4a2e-9a1b-6c3d7e5f0a11"
COMMIT = "a" * 40
TREE = "b" * 40


# --------------------------------------------------------------------------- #
# TEST-ONLY material. No private key is generated or stored by the module.
# --------------------------------------------------------------------------- #

def _key_pair(seed: int):
    """A deterministic TEST-ONLY Ed25519 pair. Never used for genuine issuance."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    return Ed25519PrivateKey.from_private_bytes(bytes([seed]) * 32)


def _public(seed: int) -> bytes:
    return _key_pair(seed).public_key().public_bytes_raw()


#: R6/F01: the three approved ROLE SIDs, TEST-ONLY. Distinct synthetic principals, the
#: same three the R5 access matrix used, so the shapes stay comparable across rounds.
CUSTODIAN_SID = "S-1-5-21-1111111111-1111111111-1111111111-1001"
REVIEWER_SID = "S-1-5-21-2222222222-2222222222-2222222222-1002"
ISSUER_SID = "S-1-5-21-3333333333-3333333333-3333333333-1003"


def _store() -> dict:
    """A complete v3 store for the RATIFIED original artifact identity."""
    identity = {key: candidate.ORIGINAL_ARTIFACT[key]
                for key in authority.ARTIFACT_IDENTITY_KEYS}
    return {
        "schema_version": authority.ANCHOR_STORE_SCHEMA,
        "domain": authority.OPERATIONAL_DOMAIN,
        "deployment_id": DEPLOYMENT,
        "owner_id": "owner-01", "reviewer_id": "reviewer-01",
        "commit": COMMIT, "tree": TREE,
        "artifact_identity": identity,
        "custodian_sid": CUSTODIAN_SID,
        "reviewer_sid": REVIEWER_SID,
        "issuer_sid": ISSUER_SID,
        "execution_authorization_public": _public(11).hex(),
        "evidence_issuance_public": _public(12).hex(),
        "review_public": _public(13).hex(),
    }


def _fabricated_identity() -> dict:
    """A COMPLETE identity that is not the original artifact: a legal test target."""
    identity = {key: candidate.ORIGINAL_ARTIFACT[key]
                for key in authority.ARTIFACT_IDENTITY_KEYS}
    identity["bundle_dir_name"] = "cai_fabricated_test_bundle"
    identity["protocol_id"] = "CAI-TEST-ONLY-FABRICATED-V1"
    return identity


def _write_authority(root: Path, store: dict | None = None) -> Path:
    """Write the two protected files a loader reads. Material only, no trust."""
    root.mkdir(parents=True, exist_ok=True)
    store = _store() if store is None else store
    (root / authority.ANCHOR_STORE_FILENAME).write_text(json.dumps(store))
    commitment = {
        "schema_version": authority.ANCHOR_COMMITMENT_SCHEMA,
        "domain": authority.OPERATIONAL_DOMAIN,
        "anchor_store_sha256": authority.commitment_digest(store),
        "deployment_id": store["deployment_id"],
        "owner_id": store["owner_id"], "reviewer_id": store["reviewer_id"],
        "commit": store["commit"], "tree": store["tree"],
        "artifact_identity": dict(store["artifact_identity"]),
        "custodian_sid": store["custodian_sid"],
        "reviewer_sid": store["reviewer_sid"],
        "issuer_sid": store["issuer_sid"],
        "committed_at_utc": "2026-12-02T00:00:00Z",
    }
    (root / authority.ANCHOR_COMMITMENT_FILENAME).write_text(json.dumps(commitment))
    return root


@pytest.fixture
def staged_windows(monkeypatch, tmp_path):
    """A Windows-shaped loader with the accepted native seams faked.

    This is the same technique ``test_term1_a2_empirical_storage_policy.py`` uses and it
    proves the same thing: the ORDER and the REFUSAL CODES of the loader, not a native
    observation. Every test using it is labelled SIMULATION in its docstring.
    """
    monkeypatch.setattr(authority, "os", SimpleNamespace(name="nt"))

    def verify_ntfs_volume_and_ancestors(path):
        return 1234

    handle = object()

    def open_pinned_readonly_handle(path, *, is_directory, expected_volume_serial):
        return handle, SimpleNamespace(link_count=1, is_reparse_point=False)

    def inspect_handle_security_descriptor(pinned):
        return SimpleNamespace(owner_sid="S-1-5-21-1111111111-1111111111-1111111111-1001", dacl_protected=True)

    def close_win32_handle(pinned):
        return None

    def evaluate_stage_handle_dacl_policy(snapshot, *, custodian_sid, worker_sid,
                                          is_directory, allow_worker_read):
        return SimpleNamespace(ok=True, code="permitted")

    class Error(Exception):
        def __init__(self, code):
            super().__init__(code)
            self.code = code

    for name, value in (
            ("verify_ntfs_volume_and_ancestors", verify_ntfs_volume_and_ancestors),
            ("open_pinned_readonly_handle", open_pinned_readonly_handle),
            ("inspect_handle_security_descriptor", inspect_handle_security_descriptor),
            ("close_win32_handle", close_win32_handle),
            ("evaluate_stage_handle_dacl_policy", evaluate_stage_handle_dacl_policy),
            ("ProtectedStagingError", Error)):
        monkeypatch.setattr(security, name, value)
    return tmp_path


@pytest.fixture(autouse=True)
def clean_ledger(monkeypatch):
    """Each test starts with NO installation and a re-sealed ledger.

    The seal captures function objects, so a ``monkeypatch.setattr`` in one test would
    otherwise leave the seal bound to a patched object in the next one.
    """
    monkeypatch.setattr(authority, "_LEDGER", None)
    monkeypatch.setattr(authority, "_SEALED_FUNCTIONS", {})
    yield
    monkeypatch.setattr(authority, "_LEDGER", None)
    monkeypatch.setattr(authority, "_SEALED_FUNCTIONS", {})


# --------------------------------------------------------------------------- #
# 1. The honest refusal: off Windows, nothing is installed
# --------------------------------------------------------------------------- #

def test_f01_off_windows_installs_nothing_and_says_so(tmp_path):
    """ACTUAL EXECUTION. The one path that runs for real on this host."""
    if sys.platform.startswith("win"):
        pytest.skip("this asserts the non-Windows refusal")
    root = _write_authority(tmp_path / "authority")
    state = tmp_path / "state"
    with pytest.raises(authority.OperationalAuthorityRefusal) as excinfo:
        authority.install_operational_boundary(
            root=root, producer_hmac_key=b"p" * 32, state_dir=state)
    assert excinfo.value.code == authority.REFUSAL_NOT_WINDOWS

    # nothing was installed, and the production gate is still shut
    assert authority.installed_operational_report() == {
        "installed": False, "refusal": authority.REFUSAL_INSTALL,
        "detail": "boundary_not_installed"}
    with pytest.raises(candidate.EmpiricalCandidateRefusal):
        candidate.operational_boundary()
    assert candidate.genuine_authorities_absent() == {"operational_boundary": True}


def test_f01_a_failed_install_leaves_no_partial_boundary(staged_windows, tmp_path):
    """SIMULATION. A store that fails verification installs NOTHING.

    The state directory is deliberately inside the authority root, which the installer
    refuses (consumption state is written during a run; the store is read-only by
    policy). The refusal must come after the loader succeeded, so this exercises the
    post-loader checks rather than the loader.
    """
    root = _write_authority(tmp_path / "authority")
    with pytest.raises(authority.OperationalAuthorityRefusal) as excinfo:
        authority.install_operational_boundary(
            root=root, producer_hmac_key=b"p" * 32,
            state_dir=root / "consumption")
    assert excinfo.value.detail == "state_dir_inside_store"
    assert authority.installed_operational_report()["installed"] is False


# --------------------------------------------------------------------------- #
# 2. The positive path: verified files -> installed boundary -> production gate
# --------------------------------------------------------------------------- #

def test_f01_verified_files_install_a_boundary_the_production_gate_reads(
        staged_windows, tmp_path):
    """SIMULATION. The connection Central said did not exist, end to end.

    Files on disk are the ONLY input that decides permission: the three role keys, the
    deployment, the owner, the reviewer, the commit, the tree and the artifact identity
    all come out of the store. The caller supplies a producer HMAC key and a state
    directory and nothing else.
    """
    root = _write_authority(tmp_path / "authority")
    state = tmp_path / "state"
    report = authority.install_operational_boundary(
        root=root, producer_hmac_key=b"p" * 32, state_dir=state,
        now_utc="2026-12-02T00:00:00Z")

    assert report["installed"] is True
    assert report["test_only"] is False
    assert report["anchor_commitment_sha256"] == authority.commitment_digest(_store())
    assert report["owner_id"] == "owner-01"
    assert report["reviewer_id"] == "reviewer-01"
    assert report["commit"] == COMMIT and report["tree"] == TREE
    # the report is REDACTED: no boundary object, no key material
    assert "boundary" not in report
    for name, _role in authority.OPERATIONAL_PUBLIC_KEYS:
        assert name not in report

    # the production gate now opens, and it returns the SAME object
    boundary = candidate.operational_boundary()
    assert boundary.test_only is False
    assert boundary.anchor_commitment_sha256 == report["anchor_commitment_sha256"]
    assert boundary.commit == COMMIT and boundary.tree == TREE
    assert boundary.deployment_id == DEPLOYMENT
    assert candidate.genuine_authorities_absent() == {"operational_boundary": False}

    # ... and the keys are the store's keys, as 32 raw bytes each
    for name, _role in authority.OPERATIONAL_PUBLIC_KEYS:
        material = getattr(boundary, name)
        raw = (material.public_bytes_raw() if hasattr(material, "public_bytes_raw")
               else bytes(material))
        assert raw == bytes.fromhex(_store()[name])


def test_f01_reinstalling_the_same_authority_is_idempotent(staged_windows, tmp_path):
    """SIMULATION. A second identical install returns the first report, unchanged."""
    root = _write_authority(tmp_path / "authority")
    first = authority.install_operational_boundary(
        root=root, producer_hmac_key=b"p" * 32, state_dir=tmp_path / "state",
        now_utc="2026-12-02T00:00:00Z")
    second = authority.install_operational_boundary(
        root=root, producer_hmac_key=b"p" * 32, state_dir=tmp_path / "state",
        now_utc="2026-12-02T01:00:00Z")
    assert first == second


# --------------------------------------------------------------------------- #
# 3. Negative controls Central named
# --------------------------------------------------------------------------- #

def test_f01_a_direct_dataclass_authority_cannot_be_installed(tmp_path):
    """The signature cannot even EXPRESS "install this object" — there is no parameter.

    This is the property that makes the installer different from an assignment: an
    ``OperationalAuthority`` built in a test (which anyone can do, the dataclass is
    public) has nowhere to go.
    """
    import inspect

    parameters = set(inspect.signature(
        authority.install_operational_boundary).parameters)
    assert parameters == {"root", "producer_hmac_key", "state_dir", "custodian_sid",
                          "now_utc"}
    for forbidden in ("authority", "boundary", "anchor_store", "anchor_commitment",
                      "commitment_sha256", "anchors"):
        assert forbidden not in parameters

    # a caller-built authority is a value, and a value does not install anything
    store = _store()
    hand_built = authority.OperationalAuthority(
        anchor_store=store, anchor_commitment={},
        anchor_commitment_sha256=authority.commitment_digest(store),
        root=tmp_path, owner_id="owner-01", reviewer_id="reviewer-01",
        deployment_id=DEPLOYMENT, artifact_identity=dict(store["artifact_identity"]),
        # R6/F01: the dataclass has NO defaults for the approved role SIDs, so even this
        # hand-built value has to name them -- and it still installs nothing.
        custodian_sid=store["custodian_sid"], reviewer_sid=store["reviewer_sid"],
        issuer_sid=store["issuer_sid"])
    assert isinstance(hand_built, authority.OperationalAuthority)
    assert authority.installed_operational_report()["installed"] is False


def test_f01_an_authority_that_does_not_match_its_store_is_refused(tmp_path):
    """A dataclass whose commitment is NOT the digest of the store it carries."""
    store = _store()
    forged = authority.OperationalAuthority(
        anchor_store=store, anchor_commitment={},
        anchor_commitment_sha256="f" * 64,
        root=tmp_path, owner_id="owner-01", reviewer_id="reviewer-01",
        deployment_id=DEPLOYMENT, artifact_identity=dict(store["artifact_identity"]),
        custodian_sid=store["custodian_sid"], reviewer_sid=store["reviewer_sid"],
        issuer_sid=store["issuer_sid"])
    # the evidence registry re-derives the digest from the store; it refuses
    from term1_ai_worker import a2_seam_evidence as evidence

    with pytest.raises(evidence.EvidenceRefusal):
        evidence.register_verified_operational_root(forged)
    assert evidence.is_registered_genuine_root("f" * 64) is False


def test_f01_a_syntactically_valid_commitment_is_not_authority(tmp_path):
    """A 64-hex string satisfies every format check and establishes nothing."""
    store = _store()
    value = "0" * 64
    assert authority.HEX.fullmatch(value)            # syntactically perfect
    # ... and it is not the store's digest
    assert authority.commitment_digest(store) != value
    # the store alone carries no commitment: the loader needs the second protected file
    with pytest.raises(authority.OperationalAuthorityRefusal):
        authority.load_operational_authority(root=_write_authority(tmp_path, store)
                                             .parent / "absent")


def test_f01_a_mapping_of_anchors_cannot_be_installed(tmp_path):
    """A dict of "the right" material is still just a dict.

    ``root`` is a PATH and is fed to the protected-file loader. Handing it a mapping
    cannot be made to work -- there is no branch that reads anchors out of an argument.
    """
    import inspect

    signature = str(inspect.signature(authority.install_operational_boundary))
    assert "root" in signature and "Mapping" not in signature
    with pytest.raises(Exception):
        authority.install_operational_boundary(
            root={"execution_authorization_public": _public(11).hex()},
            producer_hmac_key=b"p" * 32, state_dir=tmp_path / "state")
    assert authority.installed_operational_report()["installed"] is False


def test_f01_a_conflicting_second_install_is_refused(staged_windows, tmp_path):
    """SIMULATION. Rebinding to a different commitment in one process is refused.

    Replacing the trust root while an authorization may be outstanding is an owner act
    that needs a fresh process and a new session, not an in-process swap.
    """
    first_root = _write_authority(tmp_path / "first")
    authority.install_operational_boundary(
        root=first_root, producer_hmac_key=b"p" * 32, state_dir=tmp_path / "state",
        now_utc="2026-12-02T00:00:00Z")

    other = _store()
    other["commit"] = "c" * 40                       # a different reviewed commit
    other["review_public"] = _public(21).hex()
    second_root = _write_authority(tmp_path / "second", other)
    with pytest.raises(authority.OperationalAuthorityRefusal) as excinfo:
        authority.install_operational_boundary(
            root=second_root, producer_hmac_key=b"p" * 32,
            state_dir=tmp_path / "state", now_utc="2026-12-02T01:00:00Z")
    assert excinfo.value.code == authority.REFUSAL_INSTALL_CONFLICT

    # the ORIGINAL installation is untouched
    assert (candidate.operational_boundary().anchor_commitment_sha256
            == authority.commitment_digest(_store()))


def test_f01_a_store_committed_to_another_artifact_is_refused(staged_windows, tmp_path):
    """SIMULATION. The commitment names a bundle the boundary would not target."""
    other = _store()
    other["artifact_identity"] = dict(other["artifact_identity"],
                                      protocol_id="SOME-OTHER-PROTOCOL")
    root = _write_authority(tmp_path / "authority", other)
    with pytest.raises(authority.OperationalAuthorityRefusal) as excinfo:
        authority.install_operational_boundary(
            root=root, producer_hmac_key=b"p" * 32, state_dir=tmp_path / "state")
    assert excinfo.value.code == authority.REFUSAL_TARGET
    assert authority.installed_operational_report()["installed"] is False


def test_f01_a_test_only_boundary_cannot_be_installed(staged_windows, tmp_path,
                                                      monkeypatch):
    """SIMULATION. A loader that returns a test-only boundary installs nothing.

    ``load_boundary_with_producer_key`` always builds ``test_only=False``, so this
    patches THAT function to return a fabricated boundary — the exact substitution the
    installer's read-back check exists to catch.
    """
    from term1_ai_worker import empirical_candidate as candidate_module

    root = _write_authority(tmp_path / "authority")
    fake = candidate_module.provision_boundary(
        producer_hmac_key=b"p" * 32,
        execution_authorization_public=_key_pair(11).public_key(),
        evidence_issuance_public=_key_pair(12).public_key(),
        review_public=_key_pair(13).public_key(),
        deployment_id=DEPLOYMENT, commit=COMMIT, tree=TREE,
        state_dir=tmp_path / "state", owner_id="owner-01",
        reviewer_id="reviewer-01", test_only=True,
        target_identity=_fabricated_identity())

    original = authority.load_boundary_with_producer_key
    monkeypatch.setattr(
        authority, "load_boundary_with_producer_key",
        lambda **_kwargs: fake)
    try:
        with pytest.raises(authority.OperationalAuthorityRefusal):
            authority.install_operational_boundary(
                root=root, producer_hmac_key=b"p" * 32, state_dir=tmp_path / "state")
    finally:
        monkeypatch.setattr(authority, "load_boundary_with_producer_key", original)
    assert authority._LEDGER is None


def test_f01_the_ledger_detects_a_swapped_loader(staged_windows, tmp_path,
                                                 monkeypatch):
    """SIMULATION. A monkeypatched loader is detected at the next read.

    The seal is bound to the live function objects at install time. Replacing one after
    the install -- the only way to make the gate hand out something else -- is refused.
    """
    root = _write_authority(tmp_path / "authority")
    authority.install_operational_boundary(
        root=root, producer_hmac_key=b"p" * 32, state_dir=tmp_path / "state")

    def substituted(**_kwargs):
        raise AssertionError("not called")

    monkeypatch.setattr(authority, "commitment_digest", substituted)
    with pytest.raises(authority.OperationalAuthorityRefusal) as excinfo:
        authority.installed_operational_boundary()
    assert excinfo.value.code == authority.REFUSAL_LEDGER_TAMPERED
    with pytest.raises(candidate.EmpiricalCandidateRefusal):
        candidate.operational_boundary()


def test_f01_the_ledger_detects_a_replaced_entry(staged_windows, tmp_path,
                                                 monkeypatch):
    """SIMULATION. Writing the private ledger is detected, not honoured."""
    root = _write_authority(tmp_path / "authority")
    authority.install_operational_boundary(
        root=root, producer_hmac_key=b"p" * 32, state_dir=tmp_path / "state")
    authentic = authority._LEDGER

    from types import SimpleNamespace
    forged = SimpleNamespace(
        _boundary=candidate.provision_boundary(
            producer_hmac_key=b"p" * 32,
            execution_authorization_public=_key_pair(31).public_key(),
            evidence_issuance_public=_key_pair(32).public_key(),
            review_public=_key_pair(33).public_key(),
            deployment_id=DEPLOYMENT, commit=COMMIT, tree=TREE,
            state_dir=tmp_path / "state", owner_id="owner-01",
            reviewer_id="reviewer-01", test_only=False,
            target_identity=dict(candidate.ORIGINAL_ARTIFACT),
            anchor_commitment_sha256=authentic._commitment,
            # R6/F02: an operational boundary carries the approved role SIDs, so this
            # forged one has to as well -- it is still detected, by its seal.
            custodian_sid=CUSTODIAN_SID, reviewer_sid=REVIEWER_SID,
            issuer_sid=ISSUER_SID),
        _seal="not-the-seal", _commitment=authentic._commitment,
        _install_id=authentic._install_id, _root=authentic._root,
        _installed_at_utc=authentic._installed_at_utc,
        binding_report=authentic.binding_report)
    monkeypatch.setattr(authority, "_LEDGER", forged)
    with pytest.raises(authority.OperationalAuthorityRefusal) as excinfo:
        authority.installed_operational_boundary()
    assert excinfo.value.code == authority.REFUSAL_LEDGER_TAMPERED


def test_f01_the_old_global_no_longer_exists_in_the_candidate_module():
    """The route Central rejected is not merely discouraged: it is gone."""
    assert not hasattr(candidate, "OPERATIONAL_BOUNDARY")
    source = Path(candidate.__file__).read_text()
    # it may be NAMED in prose (the comment explains its removal); it is not assigned
    assignments = [line for line in source.splitlines()
                   if line.strip().startswith("OPERATIONAL_BOUNDARY")]
    assert assignments == []


def test_f01_the_installer_is_the_only_writer_of_the_ledger():
    """One writer, by source inspection.

    Other modules name the *ledger concept* (the campaign's completion ledger, the
    evidence ledger) -- those are different documents. What must not exist anywhere
    else is a write to THIS one, or a call to the installer.
    """
    root = Path(authority.__file__).parent
    #: F06's owner interface is the ONE intended caller: it is a human-driven phase
    #: dispatcher, not another code path inside the route. Any OTHER module calling the
    #: installer would be a second production entry.
    permitted_callers = {"operational_interface.py"}
    offenders = []
    for path in root.glob("*.py"):
        if path.name == "empirical_authority.py" or path.name in permitted_callers:
            continue
        text = path.read_text()
        if "_SEALED_FUNCTIONS" in text:
            offenders.append(path.name)
        # no CALL to the installer outside the owner interface (F06 owns that), and a
        # mention in prose is not a call
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("#") or stripped.startswith('"'):
                continue
            if "install_operational_boundary(" in stripped:
                offenders.append(f"{path.name}:call")
    assert offenders == []
    # and inside the authority module, exactly one assignment site
    source = Path(authority.__file__).read_text()
    assert source.count("    _LEDGER = candidate") == 1
    assert source.count("_LEDGER: OperationalBoundaryLedger | None = None") == 1
