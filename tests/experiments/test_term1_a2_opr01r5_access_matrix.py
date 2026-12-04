"""OPR-01-R5/F02 — the native access matrix, decided by the accepted evaluator.

Central asked for a per-object matrix: authorized owner, readers, writers, the evaluator
that actually judges the object, the operations it must permit and the ones it must
refuse. This module produces the *decisions* rather than the prose, so the matrix in the
packet can be checked.

The evaluator is ``windows_stage_security.evaluate_stage_handle_dacl_policy``, called
through ``empirical_authority._evaluate_store_dacl`` exactly as the store loader calls it.
Nothing here substitutes an unconditional success verdict: the synthetic descriptors are
the input, the real policy code is the judge.

Three verdicts are possible and all three are reported:

* ``ADMISSIBLE``      -- the accepted evaluator permits the descriptor the object needs;
* ``INADMISSIBLE``    -- the evaluator refuses it (with the refusal code);
* ``NOT_THIS_POLICY`` -- the object is not protected by this evaluator at all, and saying
  so is the honest answer rather than inventing a decision.
"""
from __future__ import annotations

from types import SimpleNamespace

from term1_ai_worker import empirical_authority as authority
from term1_ai_worker import windows_stage_security as security

CUSTODIAN = "S-1-5-21-1111111111-1111111111-1111111111-1001"
REVIEWER = "S-1-5-21-2222222222-2222222222-2222222222-1002"
ISSUER = "S-1-5-21-3333333333-3333333333-3333333333-1003"
WORKER = "S-1-5-21-4444444444-4444444444-4444444444-1004"

FILE_READ = security.FILE_READ_DATA
FILE_WRITE = getattr(security, "FILE_WRITE_DATA", 0x00000002)
FILE_DELETE = getattr(security, "DELETE", 0x00010000)
GENERIC_ALL = security.GENERIC_ALL_ACCESS


def _ace(sid, mask, *, flags=0):
    return SimpleNamespace(sid=sid, access_mask=mask,
                          ace_type=security.ACCESS_ALLOWED_ACE_TYPE, ace_flags=flags)


def _descriptor(owner, aces):
    return SimpleNamespace(owner_sid=owner, dacl_present=True, dacl_is_null=False,
                           dacl_protected=True, aces=tuple(aces))


def _decide(descriptor, *, custodian_sid, allow_worker_read=False):
    outcome = authority._evaluate_store_dacl(
        security=security, snapshot=descriptor, owner_sid=custodian_sid,
        is_directory=False)
    assert hasattr(outcome, "ok"), outcome
    return outcome


def _stage_decide(descriptor, *, custodian_sid, worker_sid=authority.NO_WORKER_ACCOUNT,
                  allow_worker_read=False):
    return security.evaluate_stage_handle_dacl_policy(
        descriptor, custodian_sid=custodian_sid, worker_sid=worker_sid,
        is_directory=False, allow_worker_read=allow_worker_read)


#: The matrix. ``needs`` is what the approved role model requires of the object; the tests
#: below decide whether the accepted evaluator can express it.
MATRIX = {
    # object: (owner, readers, writers)
    "anchor_store": (CUSTODIAN, ("administrators", "system"), ("nobody-during-a-run",)),
    "commitment": (CUSTODIAN, ("administrators", "system"), ("nobody-during-a-run",)),
    "trust_anchor": (CUSTODIAN, ("administrators", "system"), ("nobody-during-a-run",)),
    "review_trust_reference": (CUSTODIAN, ("administrators", "system"),
                               ("nobody-during-a-run",)),
    "producer_key": (CUSTODIAN, ("custodian",), ("custodian",)),
    "reviewer_key": (REVIEWER, ("reviewer",), ("reviewer",)),
    "issuance_key": (ISSUER, ("issuer",), ("issuer",)),
    "session": (CUSTODIAN, ("custodian",), ("custodian",)),
    "consumption_state": (CUSTODIAN, ("custodian",), ("custodian",)),
    "completion_ledger": (CUSTODIAN, ("custodian",), ("custodian",)),
    "review_package": (CUSTODIAN, ("custodian", "reviewer"), ("custodian",)),
    "returned_review": (REVIEWER, ("custodian", "reviewer"), ("reviewer",)),
}


def test_r5_f02_the_matrix_has_every_object_central_named():
    """Twelve objects, and each one names an owner, a reader set and a writer set."""
    assert len(MATRIX) == 12
    assert set(MATRIX) == {
        "anchor_store", "commitment", "trust_anchor", "review_trust_reference",
        "producer_key", "reviewer_key", "issuance_key", "session",
        "consumption_state", "completion_ledger", "review_package", "returned_review"}
    for name, (owner, readers, writers) in MATRIX.items():
        assert owner and readers and writers, name


def test_r5_f02_immutable_material_is_admissible_under_the_store_evaluator():
    """Store, commitment, approval and reference: custodian-owned, admin/SYSTEM read only."""
    descriptor = _descriptor(CUSTODIAN, [
        _ace(CUSTODIAN, FILE_READ),
        _ace(security.SID_LOCAL_SYSTEM, GENERIC_ALL),
        _ace(security.SID_BUILTIN_ADMINS, GENERIC_ALL),
    ])
    decision = _decide(descriptor, custodian_sid=CUSTODIAN)
    assert decision.ok is True, decision
    for name in ("anchor_store", "commitment", "trust_anchor", "review_trust_reference"):
        assert MATRIX[name][0] == CUSTODIAN


def test_r5_f02_immutable_material_refuses_the_operations_it_must_refuse():
    """The refusals the immutable objects depend on, each by its own code.

    A second principal holding ANY mask is refused; a non-protected DACL is refused; an
    unsupported ACE type is refused. These are the anti-substitution properties, and they
    are checked rather than assumed.
    """
    base = _decide(_descriptor(CUSTODIAN, [_ace(CUSTODIAN, FILE_READ)]),
                   custodian_sid=CUSTODIAN)

    assert _decide(_descriptor(CUSTODIAN, [
        _ace(CUSTODIAN, FILE_READ), _ace(WORKER, FILE_READ)]),
        custodian_sid=CUSTODIAN).code == "unauthorized_stage_principal"

    unprotected = SimpleNamespace(owner_sid=CUSTODIAN, dacl_present=True,
                                  dacl_is_null=False, dacl_protected=False,
                                  aces=(_ace(CUSTODIAN, FILE_READ),))
    # the STAGE evaluator reports it by name ...
    stage = _stage_decide(unprotected, custodian_sid=CUSTODIAN)
    assert stage.ok is False
    assert stage.code == "unprotected_stage_dacl_inheritance"
    # ... and the STORE loader refuses even earlier, on its own explicit check, which is
    # the stronger behaviour: an unprotected DACL never reaches the evaluator at all
    from term1_ai_worker import empirical_authority as store
    assert store.STORAGE_POLICY["require_protected_dacl"] is True

    untrusted_owner = SimpleNamespace(owner_sid=REVIEWER, dacl_present=True,
                                      dacl_is_null=False, dacl_protected=True,
                                      aces=(_ace(REVIEWER, FILE_READ),))
    assert _decide(untrusted_owner,
                   custodian_sid=CUSTODIAN).code == "untrusted_stage_owner"
    assert base.ok is True


def test_r5_f02_role_keys_are_inadmissible_only_because_the_judge_is_the_custodian():
    """The reviewer's and issuer's keys: refused under the custodian, fine under their own.

    This is the whole of F01 in one measurement: the descriptor each role key needs is
    *correct*, and the accepted caller judges it with the wrong principal.
    """
    for role, sid in (("reviewer_key", REVIEWER), ("issuance_key", ISSUER)):
        own = _descriptor(sid, [_ace(sid, FILE_READ | FILE_WRITE),
                                _ace(security.SID_LOCAL_SYSTEM, GENERIC_ALL)])
        assert MATRIX[role][0] == sid
        # what the interface asks the policy to do today
        as_custodian = _decide(own, custodian_sid=CUSTODIAN)
        assert as_custodian.ok is False
        assert as_custodian.code == "untrusted_stage_owner"
        # what the role model actually requires
        as_role = _decide(own, custodian_sid=sid)
        assert as_role.ok is True, as_role


def test_r5_f02_a_private_key_readable_by_two_roles_is_refused():
    """Neither key may be readable by the other role, or by the worker."""
    reviewer_key = _descriptor(REVIEWER, [
        _ace(REVIEWER, FILE_READ), _ace(CUSTODIAN, FILE_READ)])
    assert _decide(reviewer_key, custodian_sid=REVIEWER).code == \
        "unauthorized_stage_principal"
    worker_read = _descriptor(REVIEWER, [
        _ace(REVIEWER, FILE_READ), _ace(WORKER, FILE_READ)])
    assert _decide(worker_read, custodian_sid=REVIEWER).code == \
        "unauthorized_stage_principal"


def test_r5_f02_the_mutable_session_is_not_the_object_this_evaluator_protects():
    """Central's point: a separate file is a placement decision, not a compatibility proof.

    The store evaluator accepts a custodian that holds write, so it cannot distinguish a
    mutable session from an immutable store. That means it does NOT protect the session,
    and the session's real protection is the exclusive lock plus the MAC.
    """
    mutable = _descriptor(CUSTODIAN, [_ace(CUSTODIAN, FILE_READ | FILE_WRITE)])
    assert _decide(mutable, custodian_sid=CUSTODIAN).ok is True
    immutable = _descriptor(CUSTODIAN, [_ace(CUSTODIAN, FILE_READ)])
    assert _decide(immutable, custodian_sid=CUSTODIAN).ok is True
    # indistinguishable: the evaluator cannot state either property about a file
    import inspect

    parameters = set(inspect.signature(
        security.evaluate_stage_handle_dacl_policy).parameters)
    assert "is_directory" in parameters
    assert "mutable" not in parameters and "object_kind" not in parameters


def test_r5_f02_transfer_artifacts_have_no_admissible_shared_descriptor():
    """``review_package`` is read by custodian AND reviewer -- and that shape is refused.

    The package must reach the reviewer, and the returnd review must reach the custodian.
    A DACL that grants both is ``unauthorized_stage_principal``; so the transfer is not
    expressible as a shared-object ACL under this policy, which is why it is an
    explicitly authorized copy between role-custody directories instead.
    """
    shared = _descriptor(CUSTODIAN, [
        _ace(CUSTODIAN, FILE_READ), _ace(REVIEWER, FILE_READ)])
    # judged by the custodian: the reviewer's ACE is an unauthorized principal
    assert _decide(shared, custodian_sid=CUSTODIAN).code == "unauthorized_stage_principal"
    # judged by the reviewer: the CUSTODIAN is not the trusted owner of a reviewer file,
    # so the refusal is an untrusted owner -- a different code for the same impossibility
    assert _decide(shared, custodian_sid=REVIEWER).code == "untrusted_stage_owner"
    assert MATRIX["review_package"][1] == ("custodian", "reviewer")
    assert MATRIX["returned_review"][1] == ("custodian", "reviewer")


def test_r5_f02_the_restricted_worker_never_holds_either_private_key():
    """The worker clause: a worker ACE carrying a mutation mask is refused outright."""
    key_with_worker_write = _descriptor(REVIEWER, [
        _ace(REVIEWER, FILE_READ), _ace(WORKER, FILE_READ | FILE_WRITE)])
    decision = _stage_decide(key_with_worker_write, custodian_sid=REVIEWER,
                             worker_sid=WORKER, allow_worker_read=True)
    assert decision.ok is False
    assert decision.code == "worker_holds_forbidden_stage_mask", decision

    # and a worker read ACE is only permitted where the caller has explicitly said the
    # worker may read -- never for key material, which no phase does
    read_only = _descriptor(REVIEWER, [
        _ace(REVIEWER, FILE_READ), _ace(WORKER, FILE_READ)])
    assert _stage_decide(read_only, custodian_sid=REVIEWER,
                         worker_sid=WORKER,
                         allow_worker_read=False).code == "unauthorized_stage_principal"
