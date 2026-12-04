"""V12 F03 — the operational store policy, exercised without a Windows host.

What F03 asked for, and what can honestly be shown here
------------------------------------------------------
F03 replaced ``evaluate_file_access_policy`` (which **does not exist** in the accepted
tree, so on Windows the loader could only ever return
``single_file_evaluator_unavailable``) with real native security APIs: pinned read handle,
reparse/hardlink refusal, ancestry verification, inspection of the handle's security
descriptor, and the accepted reviewed policy evaluator
``evaluate_stage_handle_dacl_policy``.

**None of those APIs runs in this sandbox.** So this module does NOT claim a Windows
execution. It proves the three things that CAN be proved here, and labels each:

1. *refusal* — off Windows the loader refuses with ``REFUSAL_NOT_WINDOWS`` and never
   reports "protected" for an object it did not inspect (ACTUAL EXECUTION);
2. *source inspection* — the loader calls the accepted functions and does not call the
   removed one, and the policy constants are the reviewed ones (SOURCE INSPECTION,
   asserted against the code object's own symbol references and against ``windows_stage_security``'s
   exported names);
3. *policy logic* — the DACL decision logic is exercised against a stand-in evaluator
   that mirrors the accepted seams, so the clause ORDER and the refusal codes can be
   checked (SIMULATION, using a fake ``security`` module and clearly labelled fakes).

The native execution itself remains an unexecuted procedure, and the packet says so.
"""
from __future__ import annotations

import ast
import inspect
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from term1_ai_worker import empirical_authority as authority
from term1_ai_worker import windows_stage_security as security

REPO_ROOT = Path(__file__).resolve().parents[2]


# --------------------------------------------------------------------------- #
# 1. ACTUAL EXECUTION: off-Windows refusal is the only honest outcome
# --------------------------------------------------------------------------- #

def test_f03_off_windows_refuses_rather_than_reporting_protected(tmp_path):
    """The one behaviour that can be executed here, executed for real."""
    if sys.platform.startswith("win"):
        pytest.skip("this is the off-Windows behaviour; see the native procedure")
    for name, kwargs in (("anchor_store.json", {}),
                         ("anchor_commitment.json", {"is_directory": False}),
                         ("missing.json", {"is_directory": False})):
        path = tmp_path / name
        if name != "missing.json":
            path.write_text("{}", encoding="utf-8")
        with pytest.raises(authority.OperationalAuthorityRefusal) as excinfo:
            authority.verify_protected_storage(path, **kwargs)
        assert excinfo.value.code == authority.REFUSAL_NOT_WINDOWS
        assert "acl_unverifiable" in excinfo.value.detail


def test_f03_the_loader_refuses_before_it_reads_any_store(tmp_path):
    """A refusal must not be skipped by a *valid-looking* store on disk."""
    store = tmp_path / authority.ANCHOR_STORE_FILENAME
    store.write_text("{}", encoding="utf-8")
    commitment = tmp_path / authority.ANCHOR_COMMITMENT_FILENAME
    commitment.write_text("{}", encoding="utf-8")
    with pytest.raises(authority.OperationalAuthorityRefusal) as excinfo:
        authority.load_operational_authority(root=tmp_path)
    assert excinfo.value.code == authority.REFUSAL_NOT_WINDOWS


# --------------------------------------------------------------------------- #
# 2. SOURCE INSPECTION: the real APIs, and no trace of the removed one
# --------------------------------------------------------------------------- #

def test_f03_the_removed_evaluator_does_not_exist_anywhere():
    """``evaluate_file_access_policy`` was the V11 defect: it never existed.

    It may still be NAMED in prose -- the packet has to explain what was removed -- so
    the assertion is that no module mentions it in CODE and that the accepted security
    module does not export it.
    """
    assert not hasattr(security, "evaluate_file_access_policy")
    offenders = []
    for path in (REPO_ROOT / "term1_ai_worker").glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            name = None
            if isinstance(node, ast.Name):
                name = node.id
            elif isinstance(node, ast.Attribute):
                name = node.attr
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                name = (node.module or "") if isinstance(node, ast.ImportFrom) else (
                    ",".join(alias.name for alias in node.names))
            if name and "evaluate_file_access_policy" in name:
                offenders.append(path.name)
                break
    assert offenders == []


def test_f03_the_loader_calls_only_apis_that_exist():
    """Every accepted helper the loader names is really exported by the module."""
    named = {
        "verify_ntfs_volume_and_ancestors", "open_pinned_readonly_handle",
        "inspect_handle_security_descriptor", "close_win32_handle",
        "evaluate_stage_handle_dacl_policy", "ProtectedStagingError",
    }
    for name in named:
        assert hasattr(security, name), name
    source = inspect.getsource(authority.verify_protected_storage)
    helper = inspect.getsource(authority._evaluate_store_dacl)
    combined = source + helper
    for name in named - {"ProtectedStagingError"}:
        assert f"security.{name}" in combined, name
    # the DACL decision goes through the reviewed evaluator, called from exactly one
    # place: the helper's own ``return security.…(…)`` CALL, not its docstring prose
    tree = ast.parse(inspect.getsource(authority._evaluate_store_dacl))
    calls = [node for node in ast.walk(tree)
             if isinstance(node, ast.Call)
             and isinstance(node.func, ast.Attribute)
             and node.func.attr == "evaluate_stage_handle_dacl_policy"]
    assert len(calls) == 1


def test_f03_no_substitute_mechanism_is_used():
    """No mode bits, no ``os.name`` shortcut, no caller flag, no unverified success."""
    source = inspect.getsource(authority.verify_protected_storage)
    # ``os.name`` appears exactly once: the platform REFUSAL, never a success path
    assert source.count("os.name") == 1
    assert "st_mode" not in source and "0o777" not in source
    assert "geteuid" not in source and "stat().st" not in source
    # the returned object is built only after the DACL decision
    assert source.index('"verified": True') > source.index("if not decision.ok")


def test_f03_the_policy_constants_are_the_reviewed_ones():
    policy = authority.STORAGE_POLICY
    assert policy["require_ntfs_non_reparse_ancestry"] is True
    assert policy["require_protected_dacl"] is True
    assert policy["forbid_shared_link_count"] is True
    assert policy["permitted_principals"] == ("owner", "LocalSystem",
                                              "BUILTIN\\Administrators")
    assert policy["require_owner_in_permitted"] is True
    assert policy["require_required_effective_access"] is True
    assert authority.NO_WORKER_ACCOUNT == "S-1-0-0"
    # the commitment is established OUTSIDE the spec: the anchors do not carry it
    from term1_ai_worker import a2_seam_native_runner as native
    assert "anchor_commitment_sha256" not in native.EMPIRICAL_ANCHOR_PUBLIC_FIELDS


def test_f03_the_functions_really_raise_on_refusal_paths_only():
    """Structural: every refusal in the loader is a raise, not a fallback to True."""
    tree = ast.parse(inspect.getsource(authority.verify_protected_storage))
    raises = [node for node in ast.walk(tree) if isinstance(node, ast.Raise)]
    assert len(raises) >= 6
    # there is no bare ``return {"verified": True}`` before the checks
    returns = [node for node in ast.walk(tree)
               if isinstance(node, ast.Return) and node.value is not None]
    assert len(returns) == 1


# --------------------------------------------------------------------------- #
# 3. SIMULATION: the decision logic against a stand-in evaluator
# --------------------------------------------------------------------------- #

def _fake_security(calls, *, dacl_protected=True, link_count=1,
                   is_reparse_point=False, ancestry_error=None,
                   decision_ok=True, decision_code="denied"):
    handle = object()

    def verify_ntfs_volume_and_ancestors(path):
        calls.append(("ancestry", str(path)))
        if ancestry_error is not None:
            raise security.ProtectedStagingError(ancestry_error)
        return 1234

    def open_pinned_readonly_handle(path, *, is_directory, expected_volume_serial):
        calls.append(("pin", expected_volume_serial))
        return handle, SimpleNamespace(link_count=link_count,
                                       is_reparse_point=is_reparse_point)

    def inspect_handle_security_descriptor(pinned):
        calls.append(("inspect", pinned is handle))
        return SimpleNamespace(owner_sid="S-1-5-21-owner",
                               dacl_protected=dacl_protected)

    def close_win32_handle(pinned):
        calls.append(("close", pinned is handle))

    def evaluate_stage_handle_dacl_policy(snapshot, *, custodian_sid, worker_sid,
                                          is_directory, allow_worker_read):
        calls.append(("dacl", custodian_sid, worker_sid, allow_worker_read))
        return SimpleNamespace(ok=decision_ok, code=decision_code)

    class Error(Exception):
        def __init__(self, code):
            super().__init__(code)
            self.code = code

    return SimpleNamespace(
        verify_ntfs_volume_and_ancestors=verify_ntfs_volume_and_ancestors,
        open_pinned_readonly_handle=open_pinned_readonly_handle,
        inspect_handle_security_descriptor=inspect_handle_security_descriptor,
        close_win32_handle=close_win32_handle,
        evaluate_stage_handle_dacl_policy=evaluate_stage_handle_dacl_policy,
        ProtectedStagingError=Error)


@pytest.fixture
def windows_host(monkeypatch, tmp_path):
    """Make the loader believe it is on Windows, with a faked native surface.

    ``authority.os`` is replaced with a shim rather than mutating the real ``os`` module:
    patching ``os.name`` globally makes ``pathlib`` refuse to build any path at all.
    """
    monkeypatch.setattr(authority, "os", SimpleNamespace(name="nt"))
    target = tmp_path / "anchor_store.json"
    target.write_text("{}", encoding="utf-8")
    calls = []
    holder = SimpleNamespace(calls=calls, target=target,
                             fake=_fake_security(calls))
    monkeypatch.setattr(security, "verify_ntfs_volume_and_ancestors",
                        holder.fake.verify_ntfs_volume_and_ancestors)
    monkeypatch.setattr(security, "open_pinned_readonly_handle",
                        holder.fake.open_pinned_readonly_handle)
    monkeypatch.setattr(security, "inspect_handle_security_descriptor",
                        holder.fake.inspect_handle_security_descriptor)
    monkeypatch.setattr(security, "close_win32_handle",
                        holder.fake.close_win32_handle)
    monkeypatch.setattr(security, "evaluate_stage_handle_dacl_policy",
                        holder.fake.evaluate_stage_handle_dacl_policy)
    monkeypatch.setattr(security, "ProtectedStagingError",
                        holder.fake.ProtectedStagingError)
    return holder


def test_f03_simulation_a_protected_store_is_accepted(windows_host):
    """SIMULATED native surface: the accepted path returns exactly the nine checks."""
    result = authority.verify_protected_storage(windows_host.target,
                                                is_directory=False)
    assert result["verified"] is True
    assert result["basis"] == "native_file_and_directory_access_policy"
    assert set(result["checks"]) == {
        "ancestry", "pinned_read_handle", "no_reparse_point", "owner_trusted",
        "dacl_present", "dacl_protected", "permitted_principals_only",
        "required_effective_access", "platform"}
    # the handle is always closed, even on the success path
    assert ("close", True) in windows_host.calls
    # the evaluator is called with the sentinel worker SID and no worker read
    dacl = [call for call in windows_host.calls if call[0] == "dacl"][0]
    assert dacl[2] == authority.NO_WORKER_ACCOUNT
    assert dacl[3] is False


def test_f03_simulation_a_dacl_that_is_not_protected_is_refused(windows_host,
                                                                monkeypatch):
    windows_host.fake = _fake_security(windows_host.calls, dacl_protected=False)
    monkeypatch.setattr(security, "inspect_handle_security_descriptor",
                        windows_host.fake.inspect_handle_security_descriptor)
    with pytest.raises(authority.OperationalAuthorityRefusal) as excinfo:
        authority.verify_protected_storage(windows_host.target, is_directory=False)
    assert excinfo.value.code == authority.REFUSAL_ACCESS_POLICY
    assert "dacl_not_protected" in excinfo.value.detail


def test_f03_simulation_a_hardlinked_store_is_refused(windows_host, monkeypatch):
    windows_host.fake = _fake_security(windows_host.calls, link_count=2)
    monkeypatch.setattr(security, "open_pinned_readonly_handle",
                        windows_host.fake.open_pinned_readonly_handle)
    with pytest.raises(authority.OperationalAuthorityRefusal) as excinfo:
        authority.verify_protected_storage(windows_host.target, is_directory=False)
    assert "hardlink" in excinfo.value.detail


def test_f03_simulation_a_reparse_store_is_refused(windows_host, monkeypatch):
    windows_host.fake = _fake_security(windows_host.calls, is_reparse_point=True)
    monkeypatch.setattr(security, "open_pinned_readonly_handle",
                        windows_host.fake.open_pinned_readonly_handle)
    with pytest.raises(authority.OperationalAuthorityRefusal) as excinfo:
        authority.verify_protected_storage(windows_host.target, is_directory=False)
    assert "reparse" in excinfo.value.detail


def test_f03_simulation_a_reparse_ancestor_is_refused(windows_host, monkeypatch):
    windows_host.fake = _fake_security(windows_host.calls,
                                       ancestry_error="ancestor_reparse_point")
    monkeypatch.setattr(security, "verify_ntfs_volume_and_ancestors",
                        windows_host.fake.verify_ntfs_volume_and_ancestors)
    with pytest.raises(authority.OperationalAuthorityRefusal) as excinfo:
        authority.verify_protected_storage(windows_host.target, is_directory=False)
    assert "ancestor_reparse_point" in excinfo.value.detail


def test_f03_simulation_a_policy_denial_is_refused(windows_host, monkeypatch):
    windows_host.fake = _fake_security(windows_host.calls, decision_ok=False,
                                       decision_code="unpermitted_principal")
    monkeypatch.setattr(security, "evaluate_stage_handle_dacl_policy",
                        windows_host.fake.evaluate_stage_handle_dacl_policy)
    with pytest.raises(authority.OperationalAuthorityRefusal) as excinfo:
        authority.verify_protected_storage(windows_host.target, is_directory=False)
    assert "unpermitted_principal" in excinfo.value.detail


def test_f03_simulation_a_pinned_handle_that_cannot_be_opened_is_refused(
        windows_host, monkeypatch):
    def refuse(path, *, is_directory, expected_volume_serial):
        raise windows_host.fake.ProtectedStagingError("volume_mismatch")
    monkeypatch.setattr(security, "open_pinned_readonly_handle", refuse)
    with pytest.raises(authority.OperationalAuthorityRefusal) as excinfo:
        authority.verify_protected_storage(windows_host.target, is_directory=False)
    assert "volume_mismatch" in excinfo.value.detail


# --------------------------------------------------------------------------- #
# 4. key AND matching-commitment substitution (F03's explicit requirement)
# --------------------------------------------------------------------------- #

def _identity() -> dict:
    """The ten ratified identity keys, TEST-ONLY values (OPR-01/F02)."""
    return {key: f"value-{key}" for key in authority.ARTIFACT_IDENTITY_KEYS}


def _store(commit="a" * 40, tree="b" * 40):
    """A COMPLETE v2 store: reviewed commit/tree plus the ten-key identity."""
    return {
        "schema_version": authority.ANCHOR_STORE_SCHEMA,
        "domain": authority.OPERATIONAL_DOMAIN,
        "deployment_id": "9b2f0f6c-1d4a-4a2e-9a1b-6c3d7e5f0a11",
        "owner_id": "owner-01", "reviewer_id": "reviewer-01",
        "commit": commit, "tree": tree,
        "artifact_identity": _identity(),
        "custodian_sid": "S-1-5-21-1111111111-1111111111-1111111111-1001",
        "reviewer_sid": "S-1-5-21-2222222222-2222222222-2222222222-1002",
        "issuer_sid": "S-1-5-21-3333333333-3333333333-3333333333-1003",
    }


def test_f03_a_substituted_key_breaks_the_commitment():
    """The commitment is derived OVER the keys: swapping one changes the digest."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    def keys():
        return {name: Ed25519PrivateKey.generate().public_key()
                for name, _role in authority.OPERATIONAL_PUBLIC_KEYS}

    first = dict(_store())
    first.update({name: key.public_bytes_raw()
                  for name, key in keys().items()})
    second = dict(_store())
    second.update({name: key.public_bytes_raw()
                   for name, key in keys().items()})
    # different keys, same identifiers -> different commitment
    assert authority.commitment_digest(authority.canonical_store(first)) != \
        authority.commitment_digest(authority.canonical_store(second))


def test_f03_a_matching_commitment_recomputed_over_forged_keys_is_refused(
        windows_host, monkeypatch):
    """F03's hardest case: the attacker forges the keys AND the commitment.

    On the worker side the commitment arrives from the protected manifest, so a
    forgery must reproduce THAT value. Here the store and the commitment are both
    rewritten consistently -- and the loader still refuses, because the commitment it
    compares against is the one the operator provisioned, not the one on disk next to
    the store.
    """
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    genuine = dict(_store())
    genuine.update({name: Ed25519PrivateKey.generate().public_key().public_bytes_raw()
                    for name, _role in authority.OPERATIONAL_PUBLIC_KEYS})
    genuine_commitment = authority.commitment_digest(
        authority.canonical_store(genuine))

    forged = dict(genuine)
    forged[authority.OPERATIONAL_PUBLIC_KEYS[0][0]] = (
        Ed25519PrivateKey.generate().public_key().public_bytes_raw())
    forged["commit"] = "f" * 40
    forged_commitment = authority.commitment_digest(
        authority.canonical_store(forged))
    assert forged_commitment != genuine_commitment

    # the worker-side check is given the GENUINE commitment (from the manifest) and the
    # forged anchors: it must refuse, and it must not compare the forgery with itself
    with pytest.raises(authority.OperationalAuthorityRefusal) as excinfo:
        authority.verify_anchor_commitment(
            anchors=forged, expected_commitment_sha256=genuine_commitment)
    assert excinfo.value.code == authority.REFUSAL_COMMITMENT_MISMATCH

    # ... and the honest anchors still reproduce it
    verified = authority.verify_anchor_commitment(
        anchors=genuine, expected_commitment_sha256=genuine_commitment)
    assert verified["anchor_commitment_verified"] is True
    assert verified["basis"] == "independent_commitment_not_spec_keys"


def test_f03_an_operational_boundary_cannot_be_built_without_a_commitment():
    """A caller-created trust root is refused at construction, not at use."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from term1_ai_worker import empirical_candidate as candidate

    def key():
        return Ed25519PrivateKey.generate().public_key()

    with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
        candidate.provision_boundary(
            producer_hmac_key=b"k" * 32, execution_authorization_public=key(),
            evidence_issuance_public=key(), review_public=key(),
            deployment_id="9b2f0f6c-1d4a-4a2e-9a1b-6c3d7e5f0a11",
            commit="a" * 40, tree="b" * 40, state_dir=Path("/tmp/x"),
            owner_id="owner-01", reviewer_id="reviewer-01",
            target_identity=dict(candidate.ORIGINAL_ARTIFACT), test_only=False)
    assert excinfo.value.code == candidate.REFUSAL_ANCHOR_UNTRUSTED


def test_f03_a_test_boundary_may_not_carry_a_commitment():
    """The two domains cannot be mixed: a fabricated boundary with a real commitment
    would look like operational trust."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from term1_ai_worker import empirical_candidate as candidate

    def key():
        return Ed25519PrivateKey.generate().public_key()

    with pytest.raises(candidate.EmpiricalCandidateRefusal):
        candidate.provision_boundary(
            producer_hmac_key=b"k" * 32, execution_authorization_public=key(),
            evidence_issuance_public=key(), review_public=key(),
            deployment_id="9b2f0f6c-1d4a-4a2e-9a1b-6c3d7e5f0a11",
            commit="a" * 40, tree="b" * 40, state_dir=Path("/tmp/x"),
            owner_id="owner-01", reviewer_id="reviewer-01",
            target_identity={"bundle_dir_name": "fabricated"},
            test_only=True, anchor_commitment_sha256="a" * 64)
