"""OPR-01-R6/F03-F05 — role-specific custody, public authority, and storage qualification.

Three questions, and each is answered by driving accepted code rather than by describing
it:

**F03 — role-specific custody.** The reviewer's key is judged under the approved REVIEWER
SID, the issuer's under the approved ISSUER SID, and custodian material stays under the
custodian's. A caller that merely *claims* a SID is not enough: the process identity is
measured, and a measured mismatch is refused. The restricted worker holds no role key.

**F04 — public authority transfer and issuance feasibility.** A reviewer can establish
approved public authority from a published copy of the store plus the digest in its own
approval, without opening the custodian's directory. The copy is admitted only if it
reproduces the approved commitment. And the issuer's position is stated exactly as it is:
the interface can give the issuer its own key custody, but the boundary installation that
`issue` still performs takes the PRODUCER's HMAC key -- so role purity there is not
reachable by re-pointing a SID, and this module proves that rather than papering over it.

**F05 — protected storage qualification.** Per object: approved owner, readers, writers,
the protection policy that actually applies, and how it moves between roles. The measured
limitations from R5 (the evaluator admits a writable custodian; it cannot distinguish
mutable from immutable) are carried forward, not quietly dropped.

Everything is TEST-ONLY: synthetic SIDs and literal seeds. No real account exists on this
host and no operational material is touched.
"""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from term1_ai_worker import empirical_authority as authority
from term1_ai_worker import operational_interface as interface
from term1_ai_worker import windows_stage_security as security

CUSTODIAN = "S-1-5-21-1111111111-1111111111-1111111111-1001"
REVIEWER = "S-1-5-21-2222222222-2222222222-2222222222-1002"
ISSUER = "S-1-5-21-3333333333-3333333333-3333333333-1003"
STRANGER = "S-1-5-21-9999999999-9999999999-9999999999-4242"
DEPLOYMENT = "9b2f0f6c-1d4a-4a2e-9a1b-6c3d7e5f0a11"

FILE_READ = security.FILE_READ_DATA
GENERIC_ALL = security.GENERIC_ALL_ACCESS


def _ace(sid: str, mask: int) -> SimpleNamespace:
    return SimpleNamespace(sid=sid, access_mask=mask,
                           ace_type=security.ACCESS_ALLOWED_ACE_TYPE, ace_flags=0)


def _descriptor(owner: str, aces: list) -> SimpleNamespace:
    return SimpleNamespace(owner_sid=owner, dacl_present=True, dacl_is_null=False,
                           dacl_protected=True, aces=tuple(aces))


def _policy(descriptor, *, custodian_sid: str) -> SimpleNamespace:
    """The accepted evaluator, asked exactly as the store evaluator asks it."""
    return authority._evaluate_store_dacl(security=security, snapshot=descriptor,
                                          owner_sid=custodian_sid, is_directory=False)


def _identity() -> dict:
    return {key: f"value-{key}" for key in authority.ARTIFACT_IDENTITY_KEYS}


def _store(**overrides) -> dict:
    base = {
        "schema_version": authority.ANCHOR_STORE_SCHEMA,
        "domain": authority.OPERATIONAL_DOMAIN,
        "deployment_id": DEPLOYMENT,
        "owner_id": "owner-01", "reviewer_id": "reviewer-01",
        "commit": "a" * 40, "tree": "b" * 40,
        "artifact_identity": _identity(),
        "custodian_sid": CUSTODIAN, "reviewer_sid": REVIEWER, "issuer_sid": ISSUER,
        "execution_authorization_public": (b"E" * 32).hex(),
        "evidence_issuance_public": (b"I" * 32).hex(),
        "review_public": (b"R" * 32).hex(),
    }
    base.update(overrides)
    return base


def _approval(store: dict) -> dict:
    """The owner's independent approval, in the v2 shape."""
    return {
        "schema_version": interface.TRUST_ANCHOR_SCHEMA,
        "expected_anchor_commitment_sha256": authority.commitment_digest(store),
        "commit": store["commit"], "tree": store["tree"],
        "deployment_id": store["deployment_id"],
        "artifact_identity": dict(store["artifact_identity"]),
        "owner_id": store["owner_id"], "reviewer_id": store["reviewer_id"],
        "custodian_sid": store["custodian_sid"],
        "reviewer_sid": store["reviewer_sid"], "issuer_sid": store["issuer_sid"],
        "state_dir": "/approved/state", "artifact_root": "/approved/artifact",
        "approved_at_utc": "2026-12-02T00:00:00Z",
        "approval_basis": "R6 focused regression approval record",
    }


# --------------------------------------------------------------------------- #
# F03 — role-specific custody, decided by the real evaluator
# --------------------------------------------------------------------------- #

def test_r6_f03_a_reviewer_owned_key_is_accepted_under_the_approved_reviewer_sid():
    """The correction R5 asked for: the judge is the role, not the custodian."""
    decision = _policy(_descriptor(REVIEWER, [_ace(REVIEWER, FILE_READ)]),
                       custodian_sid=REVIEWER)
    assert decision.ok is True, decision


def test_r6_f03_the_same_reviewer_key_is_REFUSED_under_the_custodian_sid():
    """And R5's contradiction still reproduces when the OLD judge is used.

    This is the before/after in one file: the only difference is which approved SID the
    interface now supplies. It is refused because the reviewer is not a permitted
    principal on custodian material -- which is the policy behaving correctly.
    """
    decision = _policy(_descriptor(REVIEWER, [_ace(REVIEWER, FILE_READ)]),
                       custodian_sid=CUSTODIAN)
    assert decision.ok is False
    assert decision.code == "untrusted_stage_owner"


def test_r6_f03_an_issuer_owned_key_is_accepted_under_the_approved_issuer_sid():
    decision = _policy(_descriptor(ISSUER, [_ace(ISSUER, FILE_READ)]),
                       custodian_sid=ISSUER)
    assert decision.ok is True, decision
    refused = _policy(_descriptor(ISSUER, [_ace(ISSUER, FILE_READ)]),
                      custodian_sid=CUSTODIAN)
    assert refused.ok is False and refused.code == "untrusted_stage_owner"


def test_r6_f03_a_role_key_shared_with_the_custodian_is_refused_both_ways():
    """No "shared transfer artifact": a DACL naming two roles is refused under either.

    The two refusals have different NAMES and both are correct: judged as the custodian, the
    file's owner is not the custodian (``untrusted_stage_owner``); judged as the reviewer,
    the custodian is an unauthorized extra principal (``unauthorized_stage_principal``).
    Recording both names is the point -- one code would hide which check fired.
    """
    shared = _descriptor(REVIEWER, [_ace(REVIEWER, FILE_READ), _ace(CUSTODIAN, FILE_READ)])
    as_custodian = _policy(shared, custodian_sid=CUSTODIAN)
    assert as_custodian.ok is False
    assert as_custodian.code == "untrusted_stage_owner"
    as_reviewer = _policy(shared, custodian_sid=REVIEWER)
    assert as_reviewer.ok is False
    assert as_reviewer.code == "unauthorized_stage_principal"


def test_r6_f03_the_worker_holds_no_access_to_any_role_key():
    """The restricted worker is not a permitted principal, and must never be one."""
    worker = "S-1-5-21-4444444444-4444444444-4444444444-1004"
    for judge in (REVIEWER, ISSUER, CUSTODIAN):
        decision = _policy(_descriptor(judge, [_ace(judge, FILE_READ),
                                              _ace(worker, FILE_READ)]),
                           custodian_sid=judge)
        assert decision.ok is False, (judge, decision)
        assert decision.code == "unauthorized_stage_principal"


def test_r6_f03_the_role_readers_pass_the_approved_sid_and_nothing_else():
    """Read from the accepted source: no default, no caller-chosen role SID."""
    import inspect

    reviewer = inspect.getsource(interface._reviewer_key)
    assert 'role="reviewer"' in reviewer
    assert 'owner_sid=reviewer_sid or ""' in reviewer
    # the two identities are mutually exclusive: passing both is a refusal, so neither can
    # silently stand in for the other
    assert "reviewer_key_role_ambiguous" in reviewer

    issue = inspect.getsource(interface.phase_issue)
    assert '_read_key_file(issuance_key_file, role="issuer"' in issue
    assert 'owner_sid=approved_sids["issuer"]' in issue
    # the custodian's SID no longer judges the issuer's file
    assert 'issuance_key_file,\n                                  custodian=' not in issue

    verify = inspect.getsource(interface.phase_verify)
    assert 'role="issuer"' in verify


def test_r6_f03_a_role_sid_never_comes_from_a_caller(monkeypatch):
    """The only source of a role SID is the verified store, via the public authority view."""
    import inspect

    for name in ("phase_review", "phase_issue", "phase_verify"):
        source = inspect.getsource(getattr(interface, name))
        assert 'public["role_sids"]' in source or 'approved_sids' in source, name
        # no function signature takes a role SID from the caller
        for parameter in inspect.signature(getattr(interface, name)).parameters:
            assert parameter not in ("reviewer_sid", "issuer_sid", "custodian_sid"), \
                (name, parameter)


def test_r6_f03_requiring_the_wrong_role_is_refused_by_measurement(monkeypatch):
    """A process whose token says one thing cannot pass as another role."""
    monkeypatch.setattr(interface, "current_process_identity",
                        lambda: {"measured": True, "platform": "win32",
                                 "user_sid": STRANGER, "account": "CAI\\stranger"})
    with pytest.raises(interface.InterfaceRefusal) as excinfo:
        interface.require_role_identity(role="reviewer", approved_sid=REVIEWER)
    assert excinfo.value.detail == "role_identity_mismatch:reviewer"
    # the refusal does not echo the identity it saw
    assert STRANGER not in excinfo.value.detail


def test_r6_f03_the_matching_role_passes_and_reports_its_basis(monkeypatch):
    monkeypatch.setattr(interface, "current_process_identity",
                        lambda: {"measured": True, "platform": "win32",
                                 "user_sid": REVIEWER, "account": "CAI\\reviewer",
                                 "is_admin": False, "is_system": False})
    result = interface.require_role_identity(role="reviewer", approved_sid=REVIEWER)
    assert result["identity_verified"] is True
    assert result["basis"] == "process_token_user_sid"
    assert result["account"] == "CAI\\reviewer"


def test_r6_f03_an_unmeasurable_identity_is_never_reported_as_verified(monkeypatch):
    """Off Windows there is no token: the honest report says so, and never "verified"."""
    monkeypatch.setattr(interface, "current_process_identity",
                        lambda: {"measured": False, "platform": "linux",
                                 "user_sid": "", "error": "no_token_off_windows"})
    # required=True (the qualification's mode) REFUSES
    with pytest.raises(interface.InterfaceRefusal) as excinfo:
        interface.require_role_identity(role="issuer", approved_sid=ISSUER)
    assert excinfo.value.detail == "role_identity_unmeasurable:issuer"
    # the permissive mode reports the limitation instead of claiming a pass
    reported = interface.require_role_identity(role="issuer", approved_sid=ISSUER,
                                               required=False)
    assert reported["identity_verified"] is False
    assert reported["measured"] is False
    assert reported["basis"] == "unmeasurable_on_this_platform"


def test_r6_f03_the_permissive_mode_still_REFUSES_a_measured_mismatch(monkeypatch):
    """It relaxes the platform, never the comparison."""
    monkeypatch.setattr(interface, "current_process_identity",
                        lambda: {"measured": True, "platform": "win32",
                                 "user_sid": CUSTODIAN})
    with pytest.raises(interface.InterfaceRefusal):
        interface.require_role_identity(role="issuer", approved_sid=ISSUER,
                                        required=False)


def test_r6_f03_the_process_identity_reader_is_measured_not_assumed(monkeypatch):
    """Off Windows there is no token, and the accessor says so rather than guessing."""
    result = interface.current_process_identity()
    if result["measured"]:
        # a real Windows host: the token was inspected, so the SID must be canonical
        authority.require_canonical_sid(result["user_sid"],
                                       code=authority.REFUSAL_ROLE_SIDS,
                                       field="user_sid")
    else:
        assert result["platform"] != "win32"
        assert result["error"] == "no_token_off_windows"


def test_r6_f03_a_role_file_is_native_on_windows_and_unverifiable_elsewhere(monkeypatch,
                                                                          tmp_path):
    """The platform distinction, asserted in both directions.

    The decision uses ``sys.platform`` rather than ``authority.os``, so a simulated Windows
    seam cannot make a native ACL check pass. That is the property this test pins.
    """
    target = tmp_path / "reviewer.key"
    target.write_bytes(b"k" * 32)

    # (a) simulated Windows must NOT be enough: a patched authority.os changes nothing
    monkeypatch.setattr(authority, "os", SimpleNamespace(name="nt"))
    monkeypatch.setattr(interface.sys, "platform", "linux")
    report = interface._verify_protected_role_file(target, role="reviewer",
                                                   owner_sid=REVIEWER)
    assert report["verified"] is None
    assert report["basis"] == "UNVERIFIABLE_ON_THIS_PLATFORM"

    # (b) a REAL Windows host path calls the accepted loader with the approved SID and
    #     requires the file's own owner to be it
    calls = {}

    def fake_verify(path, *, custodian_sid=None, is_directory=None,
                    expected_owner_sid=None):
        calls.update(custodian_sid=custodian_sid, expected_owner_sid=expected_owner_sid,
                     is_directory=is_directory)
        return {"verified": True, "checks": {}}

    monkeypatch.setattr(interface.sys, "platform", "win32")
    monkeypatch.setattr(authority, "verify_protected_storage", fake_verify)
    report = interface._verify_protected_role_file(target, role="reviewer",
                                                   owner_sid=REVIEWER)
    assert report["verified"] is True
    assert report["basis"] == "APPROVED_ROLE_SID_NATIVE"
    assert calls == {"custodian_sid": REVIEWER, "expected_owner_sid": REVIEWER,
                     "is_directory": False}


def test_r6_f03_a_role_file_owned_by_another_principal_is_refused_natively(monkeypatch,
                                                                         tmp_path):
    """On Windows the check is MANDATORY: a mismatch is a refusal, not a report."""
    target = tmp_path / "issuer.key"
    target.write_bytes(b"k" * 32)
    monkeypatch.setattr(interface.sys, "platform", "win32")

    def refusing(path, *, custodian_sid=None, is_directory=None,
                 expected_owner_sid=None):
        raise authority.OperationalAuthorityRefusal(
            authority.REFUSAL_ACCESS_POLICY, "owner_not_the_approved_role")

    monkeypatch.setattr(authority, "verify_protected_storage", refusing)
    with pytest.raises(interface.InterfaceRefusal) as excinfo:
        interface._verify_protected_role_file(target, role="issuer", owner_sid=ISSUER)
    assert "role_file_not_protected:issuer" in excinfo.value.detail


def test_r6_f03_the_loader_requires_the_store_owner_to_be_the_approved_custodian(
        monkeypatch, tmp_path):
    """F01's decisive clause: the declared custodian must really own the material."""
    store = _store()
    root = tmp_path / "authority"
    root.mkdir()
    (root / authority.ANCHOR_STORE_FILENAME).write_text(json.dumps(store))
    (root / authority.ANCHOR_COMMITMENT_FILENAME).write_text(json.dumps({
        "schema_version": authority.ANCHOR_COMMITMENT_SCHEMA,
        "domain": authority.OPERATIONAL_DOMAIN,
        "anchor_store_sha256": authority.commitment_digest(store),
        **{key: store[key] for key in (
            "deployment_id", "owner_id", "reviewer_id", "commit", "tree",
            "custodian_sid", "reviewer_sid", "issuer_sid")},
        "artifact_identity": dict(store["artifact_identity"]),
        "committed_at_utc": "2026-12-02T00:00:00Z"}))
    monkeypatch.setattr(authority, "os", SimpleNamespace(name="nt"))
    handle = object()

    monkeypatch.setattr(security, "verify_ntfs_volume_and_ancestors", lambda p: 1234)
    monkeypatch.setattr(security, "open_pinned_readonly_handle",
                        lambda path, *, is_directory, expected_volume_serial:
                        (handle, SimpleNamespace(link_count=1, is_reparse_point=False)))
    # the material is owned by STRANGER, not by the custodian the store declares
    monkeypatch.setattr(security, "inspect_handle_security_descriptor",
                        lambda pinned: _descriptor(STRANGER, [_ace(STRANGER, FILE_READ)]))
    monkeypatch.setattr(security, "close_win32_handle", lambda pinned: None)
    monkeypatch.setattr(security, "evaluate_stage_handle_dacl_policy",
                        lambda snapshot, *, custodian_sid, worker_sid, is_directory,
                        allow_worker_read: SimpleNamespace(ok=True, code="permitted"))
    monkeypatch.setattr(security, "ProtectedStagingError", Exception)

    with pytest.raises(authority.OperationalAuthorityRefusal) as excinfo:
        authority.load_operational_authority(root=root)
    assert excinfo.value.code == authority.REFUSAL_ACCESS_POLICY
    assert excinfo.value.detail == "owner_not_the_approved_role"


def test_r6_f03_a_caller_sid_that_is_not_the_approved_custodian_is_refused(monkeypatch,
                                                                           tmp_path):
    """A caller-supplied SID can only NARROW the judgment, never select the judge."""
    store = _store()
    root = tmp_path / "authority"
    root.mkdir()
    (root / authority.ANCHOR_STORE_FILENAME).write_text(json.dumps(store))
    monkeypatch.setattr(authority, "os", SimpleNamespace(name="nt"))
    with pytest.raises(authority.OperationalAuthorityRefusal) as excinfo:
        authority.load_operational_authority(root=root, custodian_sid=STRANGER)
    assert excinfo.value.code == authority.REFUSAL_ROLE_SIDS
    assert excinfo.value.detail == "caller_sid_is_not_the_approved_custodian"


# --------------------------------------------------------------------------- #
# F04 — public authority transfer
# --------------------------------------------------------------------------- #

def _copy_document(store: dict, **overrides) -> dict:
    document = authority.public_authority_copy_document(
        anchor_store=store, published_at_utc="2026-12-02T00:00:00Z")
    document.update(overrides)
    return document


def test_r6_f04_a_published_copy_reproduces_the_approved_commitment():
    store = _store()
    approved = authority.commitment_digest(store)
    document = _copy_document(store)
    verified = authority.verify_public_authority_copy(
        document, approved_commitment_sha256=approved)
    assert verified["public_authority_verified"] is True
    assert verified["anchor_commitment_sha256"] == approved
    assert verified["private_material_present"] is False
    # the copy carries NO private material: assert it by field, not by promise
    serialised = json.dumps(document).lower()
    for marker in ("private", "secret", "hmac_key", "password"):
        assert marker not in serialised, marker


def test_r6_f04_a_copy_whose_store_was_edited_is_refused():
    """The ONLY thing that makes a copy trustworthy is the approved digest over it."""
    store = _store()
    approved = authority.commitment_digest(store)
    tampered = dict(store, review_public=(b"X" * 32).hex())
    document = _copy_document(tampered)
    with pytest.raises(authority.PublicAuthorityCopyRefusal) as excinfo:
        authority.verify_public_authority_copy(
            document, approved_commitment_sha256=approved)
    assert excinfo.value.code == authority.REFUSAL_COMMITMENT_MISMATCH
    assert excinfo.value.detail == "public_copy"


def test_r6_f04_a_copy_that_is_not_a_copy_is_refused():
    store = _store()
    approved = authority.commitment_digest(store)
    for bad in ({}, {"anchor_store": store}, _copy_document(store, extra=1),
                _copy_document(store, schema_version="term1.a2.public-authority-copy/v9")):
        with pytest.raises(authority.PublicAuthorityCopyRefusal):
            authority.verify_public_authority_copy(
                bad, approved_commitment_sha256=approved)


def test_r6_f04_a_second_copy_of_the_same_authority_is_the_same_commitment(tmp_path):
    """Two independently published copies are interchangeable -- and both are checks.

    This is the "independently verified public-material copies" clause: the reviewer holds
    copy A, the issuer holds copy B, and each proves the same approved commitment. Neither
    proves anything to the other, and neither needs the custodian.
    """
    store = _store()
    approved = authority.commitment_digest(store)
    first = tmp_path / "reviewer" / "public_authority_copy.json"
    second = tmp_path / "issuer" / "public_authority_copy.json"
    for path in (first, second):
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(_copy_document(store)))
    approval = _approval(store)
    for path in (first, second):
        report = interface.read_public_authority_copy(copy_path=path, anchor=approval)
        assert report["anchor_commitment_sha256"] == approved
        assert report["custodian_directory_read"] is False
        assert report["producer_hmac_key"] is None
        assert report["execution_capable"] is False


def test_r6_f04_a_copy_naming_another_role_is_refused_by_the_approval(tmp_path):
    """Reproducing the commitment is necessary and not sufficient: the roles must match."""
    store = _store()
    forged = dict(store, reviewer_sid=STRANGER)
    approval = _approval(store)
    path = tmp_path / "copy.json"
    # a copy whose store was edited cannot match the APPROVED commitment at all -- it is
    # refused at the digest, which is the strongest form of this refusal
    path.write_text(json.dumps(_copy_document(forged)))
    with pytest.raises(authority.PublicAuthorityCopyRefusal) as excinfo:
        interface.read_public_authority_copy(copy_path=path, anchor=approval)
    assert excinfo.value.code == authority.REFUSAL_COMMITMENT_MISMATCH

    # ... and a copy that DOES reproduce the commitment but disagrees with the approval on
    # an identity field is refused field by field
    path.write_text(json.dumps(_copy_document(store)))
    diverging = dict(approval, reviewer_sid=STRANGER)
    with pytest.raises(interface.InterfaceRefusal) as excinfo:
        interface.read_public_authority_copy(copy_path=path, anchor=diverging)
    assert excinfo.value.detail == "copy_reviewer_sid"


def test_r6_f04_the_review_phase_can_use_a_local_copy_and_then_opens_no_custodian_path(
        monkeypatch, tmp_path):
    """The decisive F04 property, asserted on the SOURCE and on the CONTROL FLOW.

    ``phase_review`` must reach the copy branch when a copy is supplied, and that branch
    must not call ``reopen_public_authority`` -- the one function that opens the
    custodian's directory.
    """
    import inspect

    source = inspect.getsource(interface.phase_review)
    assert "if public_authority_copy is not None:" in source
    copy_branch = source.split("if public_authority_copy is not None:")[1]
    before_else = copy_branch.split("else:")[0]
    assert "read_public_authority_copy" in before_else
    # the CALL is what matters, not the prose: strip comments before asserting absence, so
    # the docstring may (and does) explain that this function is deliberately not called
    code_only = "\n".join(line for line in before_else.splitlines()
                          if not line.strip().startswith("#"))
    assert "reopen_public_authority(" not in code_only, code_only
    assert '"public_authority_source": "PUBLIC_AUTHORITY_COPY"' in before_else
    # the custodian branch still exists for the custodian-side caller, and says which it is
    assert 'public["public_authority_source"] = "CUSTODIAN_PROTECTED_STORE"' in source

    # the CLI exposes it, so a reviewer can actually invoke it
    parser_source = inspect.getsource(interface.build_parser)
    assert "--public-authority-copy" in parser_source

    # and the report distinguishes the two routes rather than calling both "authority"
    monkeypatch.setattr(interface, "_review_trust_reference_from_copy",
                        lambda *, copy_path: None)
    report = interface.read_public_authority_copy(
        copy_path=_write_copy(tmp_path, _store()), anchor=_approval(_store()))
    assert report["custodian_directory_read"] is False


def _write_copy(tmp_path: Path, store: dict) -> Path:
    path = tmp_path / "copy.json"
    path.write_text(json.dumps(_copy_document(store)))
    return path


def test_r6_f04_the_copy_is_protected_storage_under_the_role_sid_natively(tmp_path):
    """A copy in a world-writable directory is not a custody claim.

    The report records whether protection was REQUIRED; the requirement itself is a native
    check the qualification performs, and this test only pins that the report cannot claim
    more than it did.
    """
    store = _store()
    report = interface.read_public_authority_copy(
        copy_path=_write_copy(tmp_path, store), anchor=_approval(store))
    assert report["protection_required"] is True
    assert report["basis"] == "approved_commitment_over_published_public_copy"


def test_r6_f04_a_copy_does_not_become_an_authority():
    """It cannot build a boundary, install one, or sign anything."""
    store = _store()
    verified = authority.verify_public_authority_copy(
        _copy_document(store),
        approved_commitment_sha256=authority.commitment_digest(store))
    assert not hasattr(verified, "anchor_store") or isinstance(verified, dict)
    # the loader's own type is what carries authority, and the copy path never makes one
    assert not isinstance(verified, authority.OperationalAuthority)
    for capability in ("public_keys", "role_sids", "sid_for"):
        assert not callable(verified.get(capability)), capability


def test_r6_f04_issuance_reaches_role_specific_key_custody_but_not_role_purity():
    """The exact state of the issuer's position (F04's feasibility answer).

    ``issue`` now reads its key under the APPROVED ISSUER SID. It still has to install the
    operational boundary in its own process, and that installation takes the PRODUCER's
    HMAC key. Those are different roles' custody, and the phase says so in its report
    rather than claiming an isolation it does not have.
    """
    import inspect

    source = inspect.getsource(interface.phase_issue)
    assert 'role="issuer"' in source
    assert 'owner_sid=approved_sids["issuer"]' in source
    # the producer key is still required to establish the boundary -- the blocker
    assert "establish_operational_boundary" in source
    install = inspect.getsource(interface.establish_operational_boundary)
    assert "producer_key_file" in inspect.signature(
        interface.establish_operational_boundary).parameters
    assert "_read_key_file(producer_key_file" in install
    # and the accepted installer's only caller-supplied value is that key
    install_sig = inspect.signature(authority.install_operational_boundary).parameters
    assert "producer_hmac_key" in install_sig
    # the phase reports the limitation instead of hiding it
    assert "ISSUER_ROLE_NOT_ISOLATED_FROM_CUSTODIAN_CONTEXT" in source
    assert '"issuer_holds_producer_key": False' in source


def test_r6_f04_the_issuance_key_identity_gate_is_unchanged():
    """No weakening: the issuer's key is still checked against the anchor's public key."""
    import inspect

    from term1_ai_worker import empirical_runner as runner

    source = inspect.getsource(runner._verify_issuance_key_identity)
    assert "issuance_key_identity_mismatch" in source
    assert "bound_to_anchor_commitment" in inspect.getsource(
        runner._verify_issuance_key_identity)
    # the genuine gate itself is untouched by this round
    assert "genuine_authority_not_provisioned" in inspect.getsource(
        runner._require_operational_boundary)


def test_r6_f04_envelope_verification_is_a_shared_secret_contract_not_public_key():
    """Stated as a test so the qualification cannot drift into a stronger claim."""
    import inspect

    from term1_ai_worker import empirical_issuance as issuance

    source = inspect.getsource(issuance.build_supplemental_bindings)
    assert "hmac.new(issuance_key" in source
    # the verifier takes the same secret: possession of the public anchor is not enough
    parameters = inspect.signature(
        issuance.verify_supplemental_bindings).parameters
    assert "issuance_key" in parameters


# --------------------------------------------------------------------------- #
# F05 — the per-object storage qualification
# --------------------------------------------------------------------------- #

#: One row per object class: (approved owner, readers, writers, policy that applies,
#: transfer mechanism). This table IS the F05 deliverable, asserted so it cannot rot.
OBJECT_MATRIX = {
    "anchor_store": {
        "owner": "custodian",
        "readers": ("custodian", "SYSTEM", "Administrators"),
        "writers": ("custodian",),
        "policy": "verify_protected_storage(custodian_sid=approved, "
                  "expected_owner_sid=approved)",
        "transfer": "PUBLIC_AUTHORITY_COPY (public material only; no shared ACL)",
    },
    "anchor_commitment": {
        "owner": "custodian",
        "readers": ("custodian", "SYSTEM", "Administrators"),
        "writers": ("custodian",),
        "policy": "verify_protected_storage(custodian_sid=approved, "
                  "expected_owner_sid=approved)",
        "transfer": "DIGEST_TRAVELS_IN_THE_APPROVAL (independent statement)",
    },
    "trust_anchor_approval": {
        "owner": "custodian",
        "readers": ("custodian", "SYSTEM", "Administrators"),
        "writers": ("custodian",),
        "policy": "verify_protected_file(custodian=store owner)",
        "transfer": "OWNER_AUTHORIZED_OFFLINE_TRANSFER, verified independently",
    },
    "reviewer_key": {
        "owner": "reviewer",
        "readers": ("reviewer", "SYSTEM", "Administrators"),
        "writers": ("reviewer",),
        "policy": "_verify_protected_role_file(role=reviewer, owner_sid=approved)",
        "transfer": "NEVER — the key does not move; only its public half is in the store",
    },
    "issuance_key": {
        "owner": "issuer",
        "readers": ("issuer", "SYSTEM", "Administrators"),
        "writers": ("issuer",),
        "policy": "_verify_protected_role_file(role=issuer, owner_sid=approved)",
        "transfer": "NEVER — the key does not move; only its public half is in the store",
    },
    "producer_hmac_key": {
        "owner": "custodian",
        "readers": ("custodian",),
        "writers": ("custodian",),
        "policy": "_read_key_file(custodian=store owner) — the pre-R6 rule, unchanged",
        "transfer": "NEVER — this is why the issuer cannot be isolated yet (F04)",
    },
    "session": {
        "owner": "custodian",
        "readers": ("custodian",),
        "writers": ("custodian",),
        "policy": "MUTABLE — exclusive-lock read-modify-write + MAC, NOT this ACL policy",
        "transfer": "NEVER — the reviewer is given documents, not the session",
    },
    "review_package": {
        "owner": "custodian",
        "readers": ("custodian", "reviewer (by copy)"),
        "writers": ("custodian",),
        "policy": "verify_protected_file(custodian=store owner), then a role-local copy",
        "transfer": "AUTHORIZED COPY into the reviewer's own custody",
    },
    "review_trust_reference": {
        "owner": "custodian",
        "readers": ("custodian", "reviewer (by copy)"),
        "writers": ("custodian",),
        "policy": "verify_protected_file + re-derived evidence digest",
        "transfer": "AUTHORIZED COPY beside the public-authority copy",
    },
}


def test_r6_f05_every_object_class_states_its_owner_readers_writers_and_transfer():
    assert set(OBJECT_MATRIX) == {
        "anchor_store", "anchor_commitment", "trust_anchor_approval", "reviewer_key",
        "issuance_key", "producer_hmac_key", "session", "review_package",
        "review_trust_reference"}
    for name, row in OBJECT_MATRIX.items():
        assert row["owner"] in ("custodian", "reviewer", "issuer"), name
        assert row["readers"] and row["writers"] and row["policy"] and row["transfer"], name
        # no role may be a reader of another role's PRIVATE key
        if name.endswith("_key") and name != "producer_hmac_key":
            assert row["readers"][0] == row["owner"], name


def test_r6_f05_the_mutable_session_is_not_claimed_as_immutable_authority():
    """Measured in R5 and still true: this evaluator cannot see mutability at all."""
    mutable = _policy(_descriptor(CUSTODIAN, [_ace(CUSTODIAN, FILE_READ | 0x2)]),
                      custodian_sid=CUSTODIAN)
    immutable = _policy(_descriptor(CUSTODIAN, [_ace(CUSTODIAN, FILE_READ)]),
                        custodian_sid=CUSTODIAN)
    assert mutable.ok is True and immutable.ok is True
    assert mutable.ok == immutable.ok          # indistinguishable, and stated as such
    # the session's real protection is named in the matrix, not attributed to this policy
    assert "MUTABLE" in OBJECT_MATRIX["session"]["policy"]
    assert "NOT this ACL policy" in OBJECT_MATRIX["session"]["policy"]


def test_r6_f05_a_writable_custodian_file_is_accepted_and_is_NOT_immutability():
    """R5's measured finding, carried forward rather than "fixed" into a false claim."""
    decision = _policy(_descriptor(CUSTODIAN, [_ace(CUSTODIAN, FILE_READ | 0x2)]),
                       custodian_sid=CUSTODIAN)
    assert decision.ok is True
    # ... and the store's real anti-substitution is the commitment, not this clause
    store = _store()
    tampered = dict(store, review_public=(b"X" * 32).hex())
    assert authority.commitment_digest(tampered) != authority.commitment_digest(store)


def test_r6_f05_rollback_and_custodian_compromise_limitations_are_declared():
    declared = authority.limitations()
    assert declared["rollback"] == "NOT_PROOF_AGAINST_FULL_SYSTEM_RESTORE"
    assert declared["compromise"] == "NOT_PROOF_AGAINST_CUSTODIAN_ACCOUNT_COMPROMISE"
    assert declared["purpose"] == "ANTI_SUBSTITUTION_NOT_ANTI_COMPROMISE"
    assert declared["platform"] == "NATIVE_ACCESS_POLICY_REQUIRED_SO_WINDOWS_ONLY"


def test_r6_f05_the_store_policy_still_admits_only_owner_system_administrators():
    """No widening: the correction added ROLE JUDGES, not permitted principals."""
    allowed = _policy(_descriptor(CUSTODIAN, [
        _ace(CUSTODIAN, FILE_READ),
        _ace(security.SID_LOCAL_SYSTEM, GENERIC_ALL),
        _ace(security.SID_BUILTIN_ADMINS, GENERIC_ALL)]), custodian_sid=CUSTODIAN)
    assert allowed.ok is True, allowed
    for stranger in (REVIEWER, ISSUER):
        refused = _policy(_descriptor(CUSTODIAN, [
            _ace(CUSTODIAN, FILE_READ), _ace(stranger, FILE_READ)]),
            custodian_sid=CUSTODIAN)
        assert refused.ok is False, stranger
        assert refused.code == "unauthorized_stage_principal"


def test_r6_f05_the_storage_policy_constant_is_unchanged_by_this_round():
    """The reviewed policy dictionary is NOT part of the correction."""
    assert authority.STORAGE_POLICY["permitted_principals"] == (
        "owner", "LocalSystem", "BUILTIN\\Administrators")
    assert authority.STORAGE_POLICY["require_protected_dacl"] is True
    assert authority.STORAGE_POLICY["require_ntfs_non_reparse_ancestry"] is True
    assert authority.STORAGE_POLICY["forbid_shared_link_count"] is True
    # and the worker sentinel is still a SID no real DACL can contain
    assert authority.NO_WORKER_ACCOUNT == "S-1-0-0"


def test_r6_f05_each_role_gets_its_own_protected_file_reader_and_nothing_more():
    """The role readers are exactly two functions, and neither takes a caller SID."""
    import inspect

    assert list(inspect.signature(interface._verify_protected_role_file).parameters) == [
        "path", "role", "owner_sid"]
    assert list(inspect.signature(interface.verify_protected_file).parameters) == [
        "path", "custodian"]
    # verify_protected_file is the CUSTODIAN-material path and is unchanged
    assert "custodian_sid=custodian" in inspect.getsource(
        interface.verify_protected_file)
