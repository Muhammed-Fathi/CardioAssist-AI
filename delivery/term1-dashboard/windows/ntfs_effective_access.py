"""Owner-local NTFS effective-access classifier for the deployment scripts.

Why this exists
---------------
The owner's preflight found broad-group ``Allow`` ACEs on the candidate repository,
the work root, the database and the two service runtimes, and found **no** direct
``Allow`` ACE for the three restricted accounts on the original bundle or the signing
key. Central's point is that neither reading is an effective-access determination: a
capability is decided by the account's **whole** token — its own SID, the groups and
logon-identities it enables, and the deny ACEs that override every allow.

So this module evaluates one target against one token and answers a closed question:
can that account *write* here, and can it *read* here? It is
deliberately conservative:

* it applies deny ACEs **before** allow ACEs, per-ACE-type precedence;
* it expands the token's group SIDs, ``S-1-1-0`` (Everyone), ``S-1-5-11``
  (Authenticated Users) and ``S-1-5-2`` (NETWORK), which every interactive local
  account holds whether or not they are listed in the token's group list;
* it treats any unknown or unsupported ACE type as **denied**, not allowed.

Access modes, stated as closed questions
---------------------------------------
R4-R1 F03. An earlier version of the caller asked ``expectation="read"`` for
directories the procedure itself intends the role to *write* -- and "read" was
implemented as ``can_read and not can_write``, which no writable directory can ever
satisfy. The expectation vocabulary is now four explicit modes, and each one is a
conjunction of positive and negative requirements:

=====================  ====================================  ========================
mode                   requires                              forbids
=====================  ====================================  ========================
``NO_ACCESS``          nothing read                          every read and mutation
``READ_ONLY``          read and traverse                     every mutation right
``READ_WRITE``         read, and create/write/append         deleting or re-ACLing the
                                                             object itself
``PROTECTED_EXECUTABLE``  read and execute                   every mutation right
=====================  ====================================  ========================

``READ_WRITE`` deliberately permits ``FILE_DELETE_CHILD`` (replacing a temp file
inside your own runtime directory is normal SQLite/log behaviour) but never ``DELETE``,
``WRITE_DAC`` or ``WRITE_OWNER`` on the object being checked: a role that can re-ACL
its own runtime root can grant itself anything, so that is refused even where the role
is otherwise allowed to write.

Scope and honesty
-----------------
This is not a Windows security API. It does not read a security descriptor, it does
not call ``AccessCheck`` and it does not know about integrity levels, mandatory
labels, sharing modes or ownership privileges. It classifies an ACE list that the
native tooling produced, and it exists so the *decision procedure* is testable
without Windows.

The authoritative effective-access check remains the kernel one already accepted in
this repository: ``term1_ai_worker.windows_stage_security`` obtains a real logon
token with ``LogonUserW`` and runs Win32 ``AccessCheck`` against the object's
security descriptor. Phase A invokes that check, not this one, for the decisive
verdict. Where the two disagree, the kernel wins and the phase stops.

Nothing here is executed on Windows by Arena, and no native result is claimed.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Final

# ACE types, as in the Windows ACE header.
ACE_TYPE_ACCESS_ALLOWED: Final[int] = 0x00
ACE_TYPE_ACCESS_DENIED: Final[int] = 0x01

# ACE flags.
ACE_FLAG_INHERIT_ONLY: Final[int] = 0x08

# Access-mask bits used by the decision.
FILE_READ_DATA: Final[int] = 0x00000001
FILE_WRITE_DATA: Final[int] = 0x00000002
FILE_APPEND_DATA: Final[int] = 0x00000004
FILE_DELETE_CHILD: Final[int] = 0x00000040
DELETE: Final[int] = 0x00010000
WRITE_DAC: Final[int] = 0x00040000
WRITE_OWNER: Final[int] = 0x00080000
GENERIC_READ: Final[int] = 0x80000000
GENERIC_WRITE: Final[int] = 0x40000000
GENERIC_ALL: Final[int] = 0x10000000

FILE_EXECUTE: Final[int] = 0x00000020
FILE_TRAVERSE: Final[int] = 0x00000020
FILE_READ_ATTRIBUTES: Final[int] = 0x00000080
FILE_READ_EA: Final[int] = 0x00000008
SYNCHRONIZE: Final[int] = 0x00100000
FILE_WRITE_EA: Final[int] = 0x00000010
FILE_WRITE_ATTRIBUTES: Final[int] = 0x00000100

WRITE_LIKE_MASK: Final[int] = (
    FILE_WRITE_DATA
    | FILE_APPEND_DATA
    | FILE_WRITE_EA
    | FILE_WRITE_ATTRIBUTES
    | FILE_DELETE_CHILD
    | DELETE
    | WRITE_DAC
    | WRITE_OWNER
    | GENERIC_WRITE
    | GENERIC_ALL
)
READ_MASK: Final[int] = FILE_READ_DATA | GENERIC_READ | GENERIC_ALL

#: The complete "can read or traverse here" question, expressed as the bits a read-only
#: grant actually carries (SDDL ``FR`` / ``FRFX`` expand to these).
READ_OR_TRAVERSE_MASK: Final[int] = (
    FILE_READ_DATA | FILE_TRAVERSE | FILE_READ_EA | FILE_READ_ATTRIBUTES | READ_MASK
)
EXECUTE_MASK: Final[int] = FILE_EXECUTE | FILE_TRAVERSE | 0x20000000 | GENERIC_ALL

#: Mutating the *container's* own permissions or existence. Never permitted to a
#: restricted role, at any mode, on any object.
ACL_OR_IDENTITY_MASK: Final[int] = DELETE | WRITE_DAC | WRITE_OWNER | GENERIC_ALL

#: Creating, appending or replacing a child. Permitted at ``READ_WRITE`` only.
CREATE_OR_WRITE_CHILD_MASK: Final[int] = (
    FILE_WRITE_DATA
    | FILE_APPEND_DATA
    | FILE_WRITE_EA
    | FILE_WRITE_ATTRIBUTES
    | FILE_DELETE_CHILD
    | GENERIC_WRITE
)

#: The four explicit access modes. A bare string is never accepted where one of these
#: is meant -- that is how ``"read"`` came to mean "read and not write".
NO_ACCESS: Final[str] = "NO_ACCESS"
READ_ONLY: Final[str] = "READ_ONLY"
READ_WRITE: Final[str] = "READ_WRITE"
PROTECTED_EXECUTABLE: Final[str] = "PROTECTED_EXECUTABLE"

ACCESS_MODES: Final[frozenset[str]] = frozenset(
    {NO_ACCESS, READ_ONLY, READ_WRITE, PROTECTED_EXECUTABLE}
)

#: Token SIDs every local account effectively carries, listed or not. A DACL that
#: grants these is granting the account, so they must be expanded before deciding.
#:
#: ``BUILTIN\Users`` is in this set deliberately. A local account is a member of it by
#: default, and the owner's preflight found broad ``Users`` Allow ACEs on the work root
#: and the service runtimes. A "no ACE names the worker" reading would call that safe;
#: expanding Users is what makes the finding visible.
UNIVERSAL_TOKEN_SIDS: Final[frozenset[str]] = frozenset(
    {
        "S-1-1-0",  # Everyone
        "S-1-5-11",  # Authenticated Users
        "S-1-5-2",  # NETWORK
        "S-1-5-4",  # INTERACTIVE
        "S-1-5-32-545",  # BUILTIN\Users - every local account's default membership
    }
)

#: Principals that make a "protected" resource not protected, if they hold read.
BROAD_PRINCIPAL_SIDS: Final[frozenset[str]] = frozenset(
    {
        "S-1-1-0",
        "S-1-5-11",
        "S-1-5-32-545",  # BUILTIN\Users
        "S-1-5-32-546",  # BUILTIN\Guests
        "S-1-5-4",
        "S-1-5-2",
        "S-1-5-32-547",  # BUILTIN\Power Users
    }
)


@dataclass(frozen=True, slots=True)
class Ace:
    """One parsed ACE: ``(type, flags, mask, sid)``."""

    ace_type: int
    flags: int
    mask: int
    sid: str


@dataclass(frozen=True, slots=True)
class TokenView:
    """The parts of a token this classifier needs."""

    user_sid: str
    group_sids: Sequence[str] = ()

    def effective_sids(self) -> frozenset[str]:
        return frozenset({self.user_sid, *self.group_sids}) | UNIVERSAL_TOKEN_SIDS


@dataclass(frozen=True, slots=True)
class AccessVerdict:
    """The closed answer for one (token, target) pair, with its reasons.

    ``can_write`` means "holds any write-like bit", which is the historical and still
    useful summary. The mode evaluation below is the authoritative one: it distinguishes
    "may create a child here" from "may delete or re-ACL this object", which
    ``can_write`` deliberately does not.
    """

    can_read: bool
    can_write: bool
    reasons: tuple[str, ...]
    granted_mask: int = 0

    @property
    def can_create_child(self) -> bool:
        return bool(self.granted_mask & CREATE_OR_WRITE_CHILD_MASK)

    @property
    def can_mutate_container(self) -> bool:
        """Can delete the object itself or change its permissions."""
        return bool(self.granted_mask & ACL_OR_IDENTITY_MASK)

    @property
    def can_execute(self) -> bool:
        return bool(self.granted_mask & EXECUTE_MASK)

    @property
    def ok(self) -> bool:
        return True  # a verdict is always a success; the answers are the content


@dataclass(frozen=True, slots=True)
class ModeVerdict:
    """One access mode, evaluated against one token and one object."""

    mode: str
    satisfied: bool
    failures: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return self.satisfied

    def describe(self) -> str:
        if self.satisfied:
            return self.mode
        return f"{self.mode}_VIOLATED({';'.join(self.failures)})"


def evaluate_access_mode(verdict: AccessVerdict, mode: str) -> ModeVerdict:
    """Decide one explicit access MODE, as a conjunction of required and forbidden rights.

    Every branch states what must hold *and* what must not. A mode that only listed
    positives would let a role hold ``WRITE_DAC`` on a "read-only" resource and still
    pass, which is the class of mistake F03 was raised for. An unknown mode raises
    rather than falling back to the most permissive branch.
    """
    if mode not in ACCESS_MODES:
        raise AclPolicyRefused(f"unknown_access_mode:{mode}")
    failures: list[str] = []

    if mode == NO_ACCESS:
        if verdict.can_read:
            failures.append("read_granted")
        # F02: mutation is decided on MUTATION_MASK, not on the narrower READ_WRITE
        # question. ``evaluate_access`` answers can_write for the *provisioning* decision;
        # a denied role's row is about *mutation*, which additionally includes
        # permission-changing rights. A role that can WRITE_DAC can undo its own denial.
        if verdict.granted_mask & MUTATION_MASK:
            failures.append(
                f"mutation_granted:0x{verdict.granted_mask & MUTATION_MASK:08x}"
            )
        if verdict.granted_mask & PERMISSION_MASK:
            failures.append(
                f"permission_change_granted:0x{verdict.granted_mask & PERMISSION_MASK:08x}"
            )

    elif mode in (READ_ONLY, PROTECTED_EXECUTABLE):
        # Read/traverse is required for both; PROTECTED_EXECUTABLE additionally needs
        # the execute bit, because a launcher or an interpreter binary that reads but
        # cannot be executed is not usable by the role that owns it.
        if not (verdict.granted_mask & READ_OR_TRAVERSE_MASK):
            failures.append("read_or_traverse_missing")
        if mode == PROTECTED_EXECUTABLE and not verdict.can_execute:
            failures.append("execute_missing")
        # And no mutation of any kind -- including replacing the object.
        if verdict.granted_mask & WRITE_LIKE_MASK:
            failures.append(
                f"mutation_granted:0x{verdict.granted_mask & WRITE_LIKE_MASK:08x}"
            )

    elif mode == READ_WRITE:
        if not (verdict.granted_mask & READ_OR_TRAVERSE_MASK):
            failures.append("read_or_traverse_missing")
        if not verdict.can_create_child:
            failures.append("create_or_write_missing")
        # Deliberately permitted: DELETE_CHILD (a role may replace its own temp files).
        # Deliberately refused: DELETE / WRITE_DAC / WRITE_OWNER on the object itself.
        if verdict.granted_mask & ACL_OR_IDENTITY_MASK:
            failures.append(
                f"acl_or_delete_granted:0x{verdict.granted_mask & ACL_OR_IDENTITY_MASK:08x}"
            )

    return ModeVerdict(mode=mode, satisfied=not failures, failures=tuple(failures))


class AclPolicyRefused(ValueError):
    """The inputs cannot be evaluated, so nothing may be concluded from them."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _require_ace(ace: Ace) -> None:
    if not isinstance(ace.sid, str) or not ace.sid.startswith("S-1-"):
        raise AclPolicyRefused("invalid_ace_sid")
    if ace.ace_type not in (ACE_TYPE_ACCESS_ALLOWED, ACE_TYPE_ACCESS_DENIED):
        raise AclPolicyRefused("unsupported_ace_type")
    if ace.flags & ACE_FLAG_INHERIT_ONLY:
        raise AclPolicyRefused("inherit_only_ace_not_evaluable_at_this_node")
    if ace.mask == 0:
        raise AclPolicyRefused("empty_ace_mask")


def evaluate_access(aces: Iterable[Ace], token: TokenView) -> AccessVerdict:
    """Decide read and write for ``token`` against ``aces``, deny-first.

    Deny ACEs are collected first and subtracted from every allow, which is the
    safe ordering where the real precedence rules are more subtle than a single
    pass can express. Being stricter than Windows can only cause a phase to stop,
    never to proceed on an unverified assumption.
    """
    if not isinstance(token, TokenView):
        raise AclPolicyRefused("invalid_token_view")
    if not token.user_sid.startswith("S-1-"):
        raise AclPolicyRefused("invalid_token_sid")

    sids = token.effective_sids()
    denied = 0
    allowed = 0
    reasons: list[str] = []

    for ace in aces:
        _require_ace(ace)
        if ace.sid not in sids:
            continue
        if ace.ace_type == ACE_TYPE_ACCESS_DENIED:
            denied |= ace.mask
            reasons.append(f"deny mask 0x{ace.mask:08x} from {ace.sid}")
        else:
            allowed |= ace.mask

    granted = allowed & ~denied
    can_read = bool(granted & READ_MASK)
    can_write = bool(granted & WRITE_LIKE_MASK)
    if not can_read:
        reasons.append("no effective read bit granted to this token")
    if can_write:
        reasons.append("effective write-like bit granted to this token")
    return AccessVerdict(
        can_read=can_read,
        can_write=can_write,
        reasons=tuple(reasons),
        granted_mask=granted,
    )


def classify_protected_resource(aces: Iterable[Ace], *, owner_sid: str) -> str:
    """``PROTECTED`` / ``BROAD_READ`` / ``BROAD_WRITE`` for a private resource.

    The policy mirrors the accepted verifier: a private resource may grant only its
    owner, ``SYSTEM`` and ``Administrators``. Anything broader is reported, and the
    caller stops. The owner's finding that no restricted account holds a direct ACE
    on the bundle or key is therefore *not* the same as "the resource is isolated" —
    this function answers the isolation question directly.
    """
    if not owner_sid.startswith("S-1-"):
        raise AclPolicyRefused("invalid_owner_sid")
    trusted = {owner_sid, "S-1-5-18", "S-1-5-32-544"}
    broad_read = False
    broad_write = False
    for ace in aces:
        _require_ace(ace)
        if ace.ace_type != ACE_TYPE_ACCESS_ALLOWED or ace.sid in trusted:
            continue
        if ace.sid in BROAD_PRINCIPAL_SIDS:
            if ace.mask & WRITE_LIKE_MASK:
                broad_write = True
            elif ace.mask & READ_MASK:
                broad_read = True
        else:
            # An ACE for some other specific account. Not broad, but it is still an
            # access grant on a private resource and must be reported, not ignored.
            broad_read = broad_read or bool(ace.mask & READ_MASK)
    if broad_write:
        return "BROAD_WRITE"
    if broad_read:
        return "BROAD_READ"
    return "PROTECTED"


def custody_handoff_status(
    *, bundle: str, key: str, work_root: str, database: str
) -> dict[str, str]:
    """Summarise the four resources Phase A must report on before activation.

    The values are the outputs of :func:`classify_protected_resource`. This function
    exists so the scripts report a status rather than print a wall of ``icacls``
    output that nobody evaluates.
    """
    return {
        "BUNDLE_ACL": bundle,
        "SIGNING_KEY_ACL": key,
        "WORK_ROOT_ACL": work_root,
        "DATABASE_ACL": database,
    }


__all__ = [
    "ACCESS_MODES",
    "ACE_FLAG_INHERIT_ONLY",
    "ACE_TYPE_ACCESS_ALLOWED",
    "ACE_TYPE_ACCESS_DENIED",
    "BROAD_PRINCIPAL_SIDS",
    "NO_ACCESS",
    "PROTECTED_EXECUTABLE",
    "READ_ONLY",
    "READ_WRITE",
    "AccessVerdict",
    "Ace",
    "AclPolicyRefused",
    "ModeVerdict",
    "TokenView",
    "classify_protected_resource",
    "custody_handoff_status",
    "evaluate_access",
    "evaluate_access_mode",
]


# --------------------------------------------------------------------------- #
# F02: mutation denial, and the broad-group allowance it must not miss
# --------------------------------------------------------------------------- #
#
# The defect F02 names is precise: ``NO_ACCESS`` was provisioned as a DENY ACE carrying
# only ``(RX)``, and evaluated by asking only "can this token read?". Denying read and
# traverse does not deny mutation. A holder that keeps an inherited ``M`` -- or whose
# group holds one -- can create, replace and delete inside the tree while every
# read-based assertion reports the row as denied.
#
# So ``NO_ACCESS`` is decided by a MUTATION question, and separately by the question the
# denied role must actually not be able to answer: "may this token change this object or
# its contents?"

#: Every right that permits changing an object or the set of objects inside it. Wider
#: than ``WRITE_LIKE_MASK`` because a DENY on ``FILE_WRITE_DATA`` alone still leaves
#: ``FILE_DELETE_CHILD`` and ``DELETE`` available, and ``WRITE_DAC`` permits granting
#: oneself the rest.
MUTATION_MASK: Final[int] = (
    FILE_WRITE_DATA
    | FILE_APPEND_DATA
    | FILE_WRITE_EA
    | FILE_WRITE_ATTRIBUTES
    | FILE_DELETE_CHILD
    | DELETE
    | WRITE_DAC
    | WRITE_OWNER
    | GENERIC_WRITE
    | GENERIC_ALL
)

#: The rights that RE-ESTABLISH access after a denial: with ``WRITE_DAC`` a holder can
#: rewrite the DACL to remove the deny, so a resource that is alleged to be closed to a
#: role must not grant it. Kept separate so a failure says which capability leaked.
PERMISSION_MASK: Final[int] = WRITE_DAC | WRITE_OWNER | GENERIC_ALL

#: Broad groups whose write allowance invalidates a protected resource, whatever the
#: restricted roles hold. Their SIDs, because a name comparison is not an identity test.
BROAD_GROUP_SIDS: Final[tuple[str, ...]] = (
    "S-1-1-0",  # Everyone
    "S-1-5-11",  # Authenticated Users
    "S-1-5-32-545",  # BUILTIN\Users
    "S-1-5-32-546",  # BUILTIN\Guests
)


@dataclass(frozen=True)
class MutationVerdict:
    """Whether a token can change an object, and on what evidence."""

    can_mutate: bool
    granted_mask: int
    reasons: tuple[str, ...] = ()

    def describe(self) -> str:
        if self.can_mutate:
            return f"MUTATION_GRANTED:0x{self.granted_mask & MUTATION_MASK:08x}"
        return "MUTATION_DENIED"


def evaluate_mutation(aces: Iterable[Ace], token: TokenView) -> MutationVerdict:
    """Decide whether ``token`` can modify the object, deny-first.

    The question is deliberately NOT "is read denied". A token whose read is denied and
    whose write is allowed still cannot read the object and CAN replace it, which for a
    staged artifact is the more serious of the two.
    """
    if not isinstance(token, TokenView):
        raise AclPolicyRefused("invalid_token_view")
    if not token.user_sid.startswith("S-1-"):
        raise AclPolicyRefused("invalid_token_sid")

    sids = token.effective_sids()
    denied = 0
    allowed = 0
    reasons: list[str] = []
    for ace in aces:
        _require_ace(ace)
        if ace.sid not in sids:
            continue
        if ace.ace_type == ACE_TYPE_ACCESS_DENIED:
            denied |= ace.mask
            reasons.append(f"deny mask 0x{ace.mask:08x} from {ace.sid}")
        else:
            allowed |= ace.mask

    granted = allowed & ~denied
    can_mutate = bool(granted & MUTATION_MASK)
    if can_mutate:
        reasons.append(
            f"effective mutation bits 0x{granted & MUTATION_MASK:08x} granted to this token"
        )
    return MutationVerdict(
        can_mutate=can_mutate,
        granted_mask=granted,
        reasons=tuple(reasons),
    )


@dataclass(frozen=True)
class BroadGroupFinding:
    """A broad group holding a right it must not hold on a protected resource."""

    sid: str
    mask: int
    grants_mutation: bool

    def describe(self) -> str:
        kind = "WRITE" if self.grants_mutation else "READ"
        return f"BROAD_GROUP_{kind}:{self.sid}:0x{self.mask:08x}"


def evaluate_broad_groups(aces: Iterable[Ace]) -> tuple[BroadGroupFinding, ...]:
    """Every allow ACE held by a broad group on this object, with what it permits.

    F02: adding a direct ACE for a role does not REMOVE an inherited allowance for
    ``BUILTIN\\Users``, and a resource whose ACL still carries that allowance is not
    protected no matter how the restricted role's own row reads. This is the check that
    makes "role-restricted" mean it.

    A DENY ACE for a broad group is not a finding -- it is the remedy.
    """
    findings: list[BroadGroupFinding] = []
    for ace in aces:
        _require_ace(ace)
        if ace.sid not in BROAD_GROUP_SIDS:
            continue
        if ace.ace_type != ACE_TYPE_ACCESS_ALLOWED:
            continue
        findings.append(
            BroadGroupFinding(
                sid=ace.sid,
                mask=ace.mask,
                grants_mutation=bool(ace.mask & MUTATION_MASK),
            )
        )
    return tuple(findings)
