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

WRITE_LIKE_MASK: Final[int] = (
    FILE_WRITE_DATA
    | FILE_APPEND_DATA
    | FILE_DELETE_CHILD
    | DELETE
    | WRITE_DAC
    | WRITE_OWNER
    | GENERIC_WRITE
    | GENERIC_ALL
)
READ_MASK: Final[int] = FILE_READ_DATA | GENERIC_READ | GENERIC_ALL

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
    """The closed answer for one (token, target) pair, with its reasons."""

    can_read: bool
    can_write: bool
    reasons: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return True  # a verdict is always a success; the answers are the content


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
    return AccessVerdict(can_read=can_read, can_write=can_write, reasons=tuple(reasons))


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
    "ACE_FLAG_INHERIT_ONLY",
    "ACE_TYPE_ACCESS_ALLOWED",
    "ACE_TYPE_ACCESS_DENIED",
    "BROAD_PRINCIPAL_SIDS",
    "AccessVerdict",
    "Ace",
    "AclPolicyRefused",
    "TokenView",
    "classify_protected_resource",
    "custody_handoff_status",
    "evaluate_access",
]
