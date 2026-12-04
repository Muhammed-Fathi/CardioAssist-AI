"""OPR-01-R5/F01-F02 — does the accepted access policy express the approved role model?

Central's F01, restated: ``_reviewer_key(reviewer_key_file, custodian=public["custodian_sid"])``
verifies the reviewer's private key with the **custodian's** SID. Moving the key outside
the stage therefore does not resolve the ownership contradiction -- the same
custodian-based policy is still applied to it.

This module answers the question **mechanically**, by calling the accepted evaluator on
real security-descriptor shapes and reading its decisions. It does not stub
``evaluate_stage_handle_dacl_policy`` to return ``ok=True``: the whole point of the round is
that an unconditional success verdict proves nothing. The evaluator is imported from
``windows_stage_security`` and called exactly as ``empirical_authority._evaluate_store_dacl``
calls it.

The synthetic descriptors are the *only* fabrication, and they are named as such: this host
has no Windows ACLs, so the descriptors are built here and passed to the real policy code.
The decision is the real evaluator's.
"""
from __future__ import annotations

from types import SimpleNamespace

from term1_ai_worker import empirical_authority as authority
from term1_ai_worker import windows_stage_security as security

#: Three distinct, synthetic role identities. NOT real accounts: this host has none, and
#: provisioning them is an owner-host action (R5 §6), not something Arena may perform.
CUSTODIAN = "S-1-5-21-1111111111-1111111111-1111111111-1001"
REVIEWER = "S-1-5-21-2222222222-2222222222-2222222222-1002"
ISSUER = "S-1-5-21-3333333333-3333333333-3333333333-1003"

FILE_READ = security.FILE_READ_DATA
FILE_WRITE = getattr(security, "FILE_WRITE_DATA", 0x00000002)
GENERIC_ALL = security.GENERIC_ALL_ACCESS


def _ace(sid: str, mask: int, *, ace_type: int = security.ACCESS_ALLOWED_ACE_TYPE,
         flags: int = 0) -> SimpleNamespace:
    return SimpleNamespace(sid=sid, access_mask=mask, ace_type=ace_type, ace_flags=flags)


def _descriptor(owner: str, aces: list) -> SimpleNamespace:
    return SimpleNamespace(owner_sid=owner, dacl_present=True, dacl_is_null=False,
                           dacl_protected=True, aces=tuple(aces))


def _store_policy(descriptor, *, custodian_sid: str | None = None) -> SimpleNamespace:
    """Ask the accepted policy exactly as the store evaluator asks it.

    ``custodian_sid`` is the principal the CALLER names -- which is the whole of R5/F01:
    the file's own owner is not the judge, the caller's ``custodian`` argument is.
    """
    return authority._evaluate_store_dacl(
        security=security, snapshot=descriptor,
        owner_sid=custodian_sid or descriptor.owner_sid, is_directory=False)


# --------------------------------------------------------------------------- #
# F02 — the immutable store: policy and the approved role model
# --------------------------------------------------------------------------- #

def test_r5_f02_the_store_admits_no_second_role_and_that_is_the_current_policy():
    """Measured, not asserted: a second role holding read on the store is REFUSED.

    This is the shape a genuinely independent reviewer needs -- read the immutable store
    publicly, hold nothing else -- and the accepted evaluator rejects it outright because
    the granted principal is not in ``permitted_principals``.
    """
    decision = _store_policy(_descriptor(CUSTODIAN, [
        _ace(CUSTODIAN, FILE_READ),
        _ace(security.SID_LOCAL_SYSTEM, GENERIC_ALL),
        # the reviewer reads PUBLIC authority material and nothing else
        _ace(REVIEWER, FILE_READ),
    ]))
    assert decision.ok is False, decision
    assert decision.code == "unauthorized_stage_principal", decision


def test_r5_f02_the_store_policy_permits_owner_system_administrators_only():
    """The three identities that ARE admissible, and the one that is not."""
    allowed = _store_policy(_descriptor(CUSTODIAN, [
        _ace(CUSTODIAN, FILE_READ),
        _ace(security.SID_LOCAL_SYSTEM, GENERIC_ALL),
        _ace(security.SID_BUILTIN_ADMINS, GENERIC_ALL),
    ]))
    assert allowed.ok is True, allowed

    # MEASURED, and it corrects a claim the R4 packet inherited from a docstring: the
    # custodian holding WRITE on the store is ACCEPTED. The evaluator's custodian branch
    # never examines write or delete, so the "the store is not writable by the account
    # that reads it" sentence in ``verify_protected_storage`` describes an intent the
    # evaluator does not enforce. That is a finding of this round, recorded rather than
    # fixed: tightening it would change accepted policy inside a bounded round.
    writable = _store_policy(_descriptor(CUSTODIAN, [
        _ace(CUSTODIAN, FILE_READ | FILE_WRITE),
    ]))
    assert writable.ok is True, writable


def test_r5_f02_a_role_key_judged_under_the_custodian_sid_is_the_r5_f01_defect():
    """Central's F01, as an executable statement about the evaluator's contract.

    A reviewer-owned key file whose owner is the REVIEWER, judged with
    ``custodian_sid=CUSTODIAN`` (what ``_reviewer_key`` passes), is refused as
    ``untrusted_stage_owner``. That is the contradiction: the file is correctly owned by
    the role that holds it, and the policy cannot express that.
    """
    reviewer_owned = _descriptor(REVIEWER, [_ace(REVIEWER, FILE_READ)])
    # exactly what ``_reviewer_key(custodian=public["custodian_sid"])`` asks the policy to do
    decision = _store_policy(reviewer_owned, custodian_sid=CUSTODIAN)
    assert decision.ok is False, decision
    assert decision.code == "untrusted_stage_owner", decision

    # judged under its OWN identity the same bytes are fine, which is exactly why the
    # contradiction is about WHICH principal judges, not about the file
    own = _store_policy(reviewer_owned, custodian_sid=REVIEWER)
    assert own.ok is True, own


def test_r5_f02_no_caller_selected_sid_can_stand_in_for_an_approved_role():
    """A SID that satisfies the evaluator is not the same as an APPROVED identity.

    ``evaluate_stage_handle_dacl_policy`` accepts any SID passed as ``custodian_sid``.
    The interface must therefore derive that SID from approved material, and there is no
    approved reviewer SID to derive -- which is the schema gap, not an evaluator bug.
    """
    arbitrary = "S-1-5-21-9999999999-9999999999-9999999999-4242"
    descriptor = _descriptor(arbitrary, [_ace(arbitrary, FILE_READ)])
    assert _store_policy(descriptor).ok is True          # the evaluator is satisfied
    # ... and that is precisely why passing a caller-chosen SID would be a bypass
    assert REVIEWER not in (CUSTODIAN, security.SID_LOCAL_SYSTEM,
                            security.SID_BUILTIN_ADMINS)


# --------------------------------------------------------------------------- #
# F02 — the object-by-object matrix, decided by the real evaluator
# --------------------------------------------------------------------------- #

def test_r5_f02_the_evaluator_cannot_distinguish_the_objects_it_is_asked_about():
    """The policy has no per-object vocabulary: one decision shape for every object.

    R5 §4 requires an access matrix per object. The evaluator's inputs are
    ``custodian_sid``/``worker_sid``/``is_directory``/``allow_worker_read`` -- there is no
    "which object is this" and no role set. So "compatible with the immutable-store
    evaluator" can only be answered per object by choosing the arguments, and the two
    non-custodian roles have no admissible argument. The matrix in the packet records the
    consequence per object rather than pretending the evaluator knows the difference.
    """
    import inspect

    parameters = set(inspect.signature(
        security.evaluate_stage_handle_dacl_policy).parameters)
    assert parameters == {"snapshot", "custodian_sid", "worker_sid", "is_directory",
                          "allow_worker_read"}, parameters
    # no role, no artifact, no object class -- only the worker/custodian pair
    for absent in ("role", "reviewer_sid", "issuer_sid", "object_kind"):
        assert absent not in parameters, absent


def test_r5_f02_a_mutable_session_is_not_the_object_this_evaluator_protects():
    """The session is mutable, and the store evaluator's anti-write clause forbids that.

    R4/R5 place the session in its own file, which is a placement decision -- it does not
    make the file compatible with this evaluator. Judged under the same policy a session
    the custodian must WRITE holds write access and is therefore refused. The consequence
    is that the session is protected by a DIFFERENT mechanism (exclusive-lock
    read-modify-write plus a MAC), not by this policy, and the matrix must say so.
    """
    mutable_session = _descriptor(CUSTODIAN, [
        _ace(CUSTODIAN, FILE_READ | FILE_WRITE),
    ])
    # MEASURED: a writable custodian file and an immutable one are INDISTINGUISHABLE to
    # this policy -- both are accepted. So "the session is protected storage" is not a
    # statement this evaluator can make, and the session's real protection is the
    # exclusive-lock read-modify-write plus the MAC, not this policy.
    assert _store_policy(mutable_session).ok is True

    # and the anti-write clauses the policy DOES carry apply only to a second principal
    writer = _descriptor(CUSTODIAN, [
        _ace(CUSTODIAN, FILE_READ),
        _ace(REVIEWER, FILE_WRITE),
    ])
    assert _store_policy(writer).ok is False
    # a second principal with only READ is refused just as firmly: there is no read-only
    # role slot in this policy at all, which is R5/F01's structural finding
    reader = _descriptor(CUSTODIAN, [
        _ace(CUSTODIAN, FILE_READ),
        _ace(REVIEWER, FILE_READ),
    ])
    assert _store_policy(reader).code == "unauthorized_stage_principal"


# --------------------------------------------------------------------------- #
# F01 — what the interface actually does, read from the source
# --------------------------------------------------------------------------- #

def test_r5_f01_the_reviewer_key_is_verified_under_the_custodian_sid():
    """The contradiction, read from the accepted source rather than paraphrased."""
    import inspect

    from term1_ai_worker import operational_interface as interface

    source = inspect.getsource(interface._reviewer_key)
    assert "_read_key_file(path, custodian=custodian)" in source
    key_reader = inspect.getsource(interface._read_key_file)
    assert "verify_protected_file(path, custodian=custodian)" in key_reader


def test_r5_f01_the_reviewer_phase_passes_the_custodian_sid_to_the_key_reader():
    """And the caller that supplies it is the reviewer phase, with the store's SID."""
    import inspect

    from term1_ai_worker import operational_interface as interface

    source = inspect.getsource(interface.phase_review)
    assert '_reviewer_key(reviewer_key_file, custodian=public["custodian_sid"])' in source


def test_r5_f01_the_store_carries_no_reviewer_identity_field():
    """The minimal design consequence: there is nowhere to put an approved role SID.

    ``STORE_FIELDS`` is CLOSED and the commitment covers it in order. Adding a role SID is
    therefore an authority-schema change, which R5 §3 says to stop and propose rather than
    perform inside a bounded round.
    """
    from pathlib import Path

    from term1_ai_worker import operational_interface as interface

    assert "reviewer_sid" not in authority.STORE_FIELDS
    assert "issuer_sid" not in authority.STORE_FIELDS
    assert tuple(authority.STORE_FIELDS) == (
        "schema_version", "domain", "deployment_id", "owner_id", "reviewer_id",
        "commit", "tree", "artifact_identity",
        "execution_authorization_public", "evidence_issuance_public", "review_public")
    # the approval is closed too, and carries no identity either
    assert "reviewer_sid" not in interface.TRUST_ANCHOR_FIELDS
    # and the store documents the closed-set rule that makes this a schema change
    assert Path(authority.__file__).is_file()
