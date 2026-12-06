"""R4-R1 F05 — the custody policy for the NEW restricted staging boundary.

Why a new policy exists
-----------------------
The accepted Windows verifier uses ``strict_private=True``, which admits only the calling
account, ``SYSTEM`` and ``Administrators`` as positive principals and requires trusted
ownership. That is exactly right for the ORIGINAL artifact and the ORIGINAL HMAC key: one
account, nobody else, no exceptions. It is *not* right for the staging boundary R4
introduces, because that boundary has a different purpose -- an owner-controlled copy that
a *different, restricted* account must be able to READ and must never be able to change.

The two cannot be satisfied by one rule. Applying ``strict_private`` to the staged tree
means the worker cannot open it, and the restricted path refuses
(``insecure_trusted_root_permissions``). Loosening ``strict_private`` would weaken the
original artifact's protection, which is a boundary this checkpoint preserves absolutely.
So the policy is *separately scoped*: it applies only to a staging root the owner nominates
for this purpose, and it never authorizes access to the original materials.

What the policy requires
------------------------
For the staged trusted root, the staged bundle directory and every staged file:

* **Custodian ownership.** The object's owner is the custodian (the owner account), not
  the worker, not ``Users``, not an unmapped SID.
* **A protected DACL.** ``SE_DACL_PROTECTED`` -- no inherited ACE can widen it later, and
  no ancestor's grant silently becomes a grant here.
* **Positive ACEs from a closed set.** Custodian, ``SYSTEM`` and ``Administrators`` hold
  full control; the restricted worker holds exactly the read/traverse mask (SDDL ``FR``
  for files, ``FRFX`` for directories). Any other positive principal is a refusal.
* **No worker mutation.** No worker ACE may carry create, write, append, delete,
  ``WRITE_DAC`` or ``WRITE_OWNER``. This is asserted at the mask level, not inferred from
  an ordering of ACEs.
* **No OCR access, and no other restricted role.** The staging boundary is between the
  owner and the educational worker. Every other restricted role is an intruder here.
* **Exact-byte consumption.** The bytes read by the worker are digested and compared to
  the attestation before deserialization, which is where the actual guarantee lives; the
  ACL only makes the guarantee physically reachable.

Reuse rather than reinvention
-----------------------------
:func:`evaluate_restricted_stage_policy` is a thin adapter over the already-accepted
``windows_stage_security.evaluate_stage_handle_dacl_policy``, whose SDDL builders
(``build_sealed_stage_directory_sddl`` / ``build_sealed_stage_file_sddl``) produce exactly
the ACE set described above. Nothing here re-implements ACE parsing or mask arithmetic.

What this module is NOT
-----------------------
It is a policy OVER a descriptor that some reader produced. The decisive check is the
kernel's ``AccessCheck`` against a real worker token, run by
``delivery/term1-dashboard/windows/probes/probe_role_matrix.py``. This module makes the
descriptor question testable on any platform; it does not claim to be native evidence.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

#: The accepted staging implementation. Imported for its constants and its policy
#: evaluator so that there is exactly one implementation of "what a sealed stage looks
#: like" in the repository.
from term1_ai_worker import windows_stage_security as security

#: The only restricted role permitted to read the staging boundary.
STAGE_READER_ROLE: Final[str] = "worker"

#: Roles that must hold NOTHING on the staging boundary, by name, so that a future role
#: has to be added deliberately rather than appearing through a loop.
STAGE_EXCLUDED_ROLES: Final[tuple[str, ...]] = ("backend", "ocr", "dashboard")


class RestrictedStageRefused(Exception):
    """Fail-closed refusal. The code is the diagnosis; there is no degraded mode."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True, slots=True)
class StageCustodyVerdict:
    """The closed answer for one object under the restricted-stage policy."""

    ok: bool
    code: str
    detail: str = ""
    worker_granted_mask: int = 0

    @property
    def worker_can_mutate(self) -> bool:
        return bool(self.worker_granted_mask & security.FORBIDDEN_WORKER_MASK)


def _ace_to_security_ace(ace: Any) -> security.ParsedWindowsAce:
    """Adapt whatever the reader produced to the accepted ACE record.

    Accepting several shapes here is deliberate: the native reader, the test fixtures and
    ``probes/describe_acl.py`` each carry the same four fields under different names, and
    a policy that silently dropped an unrecognised shape would be a policy with a hole.
    """
    from ai.filesystem_security import ParsedWindowsAce

    if isinstance(ace, ParsedWindowsAce):
        return ace
    if isinstance(ace, Mapping):
        return ParsedWindowsAce(
            ace_type=int(ace["type"] if "type" in ace else ace["ace_type"]),
            ace_flags=int(ace["flags"] if "flags" in ace else ace["ace_flags"]),
            access_mask=int(ace["mask"] if "mask" in ace else ace["access_mask"]),
            sid=str(ace["sid"]),
        )
    return ParsedWindowsAce(
        ace_type=int(ace.ace_type),
        ace_flags=int(ace.ace_flags),
        access_mask=int(ace.access_mask),
        sid=str(ace.sid),
    )


def evaluate_restricted_stage_policy(
    aces: Iterable[Any],
    *,
    owner_sid: str,
    custodian_sid: str,
    worker_sid: str,
    is_directory: bool,
    dacl_present: bool = True,
    dacl_is_null: bool = False,
    dacl_protected: bool = True,
) -> StageCustodyVerdict:
    """Decide one staged object against the restricted-stage custody policy.

    Every argument is a fact read from the object or from the caller's own account
    records. There is no boolean that selects a laxer policy and no default that widens
    what is accepted: a descriptor this cannot evaluate is a refusal.
    """
    if not dacl_present or dacl_is_null:
        return StageCustodyVerdict(
            ok=False,
            code="restricted_stage_dacl_absent",
            detail="A null or absent DACL grants everyone; it is not a staging boundary.",
        )
    if not dacl_protected:
        return StageCustodyVerdict(
            ok=False,
            code="restricted_stage_dacl_inherited",
            detail="The staged DACL must be protected so no ancestor grant can widen it.",
        )
    if owner_sid == worker_sid:
        # The worker owning the staged tree would let it rewrite the bytes it is supposed
        # to verify, which makes the attestation a formality.
        return StageCustodyVerdict(
            ok=False,
            code="restricted_stage_owned_by_worker",
            detail="The worker owns the staged object; ownership is mutation authority.",
        )

    parsed = [_ace_to_security_ace(ace) for ace in aces]
    snapshot = security.HandleSecuritySnapshot(
        owner_sid=owner_sid,
        group_sid=owner_sid,
        dacl_present=dacl_present,
        dacl_protected=dacl_protected,
        dacl_is_null=dacl_is_null,
        aces=tuple(parsed),
        self_relative_sd=b"",
    )
    decision = security.evaluate_stage_handle_dacl_policy(
        snapshot,
        custodian_sid=custodian_sid,
        worker_sid=worker_sid,
        is_directory=is_directory,
        allow_worker_read=True,
    )
    if not decision.ok:
        return StageCustodyVerdict(
            ok=False,
            code=f"restricted_stage_{decision.code}",
            detail=decision.detail,
        )

    worker_mask = 0
    for ace in parsed:
        if ace.sid != worker_sid:
            continue
        if ace.ace_type == security.ACCESS_ALLOWED_ACE_TYPE:
            worker_mask |= ace.access_mask
        elif ace.ace_type == security.ACCESS_DENIED_ACE_TYPE:
            worker_mask &= ~ace.access_mask
    if worker_mask & security.FORBIDDEN_WORKER_MASK:
        return StageCustodyVerdict(
            ok=False,
            code="restricted_stage_worker_holds_mutation_mask",
            detail=f"Worker mask 0x{worker_mask:08x} carries a mutation bit.",
            worker_granted_mask=worker_mask,
        )
    return StageCustodyVerdict(
        ok=True, code="RESTRICTED_STAGE_PROTECTED", worker_granted_mask=worker_mask
    )


def read_stage_descriptor(path: Path) -> dict[str, Any]:
    """Read one object's owner, DACL flags and ACEs with ``READ_CONTROL`` only.

    ``READ_CONTROL`` is the minimum right needed to read a descriptor, so opening with it
    cannot be confused for a use grant on the staged bytes. Windows only; the caller is
    responsible for having established that, because a probe that silently degrades to
    "no answer" is worse than one that refuses.

    Raises rather than returning a partial descriptor: an unreadable descriptor is not an
    object with no permissions.
    """
    from term1_ai_worker import windows_stage_security as security

    api = security._win32()
    kernel32 = api["kernel32"]
    handle = kernel32.CreateFileW(
        str(path),
        security.READ_CONTROL_ACCESS | security.FILE_READ_ATTRIBUTES,
        security.FILE_SHARE_READ
        | security.FILE_SHARE_WRITE
        | security.FILE_SHARE_DELETE,
        None,
        security.OPEN_EXISTING,
        security.FILE_FLAG_BACKUP_SEMANTICS,  # required to open a directory
        None,
    )
    if handle == api["INVALID_HANDLE_VALUE"] or not handle:
        raise RestrictedStageRefused("restricted_stage_descriptor_unreadable")
    try:
        snapshot = security.inspect_handle_security_descriptor(handle)
    finally:
        kernel32.CloseHandle(handle)
    return {
        "owner_sid": snapshot.owner_sid,
        "dacl_present": snapshot.dacl_present,
        "dacl_is_null": snapshot.dacl_is_null,
        "dacl_protected": snapshot.dacl_protected,
        "aces": snapshot.aces,
    }


def assert_no_excluded_role(
    evaluated_roles: Iterable[str],
) -> None:
    """Refuse a layout that forgot to check a role that must be excluded.

    This exists because "we checked the worker" is not the same claim as "no other
    restricted role can reach this". A caller that checks three roles and omits the
    fourth must fail, not pass with a smaller matrix.
    """
    missing = [
        role for role in STAGE_EXCLUDED_ROLES if role not in set(evaluated_roles)
    ]
    if missing:
        raise RestrictedStageRefused(
            f"restricted_stage_role_not_evaluated:{','.join(sorted(missing))}"
        )


def stage_acl_requirement(*, custodian_sid: str, worker_sid: str) -> dict[str, str]:
    """The SDDL the owner applies to a staged directory and file, for the record.

    Returned rather than applied: applying a DACL is the owner's action in Phase B, and a
    module that applied one on import would be an ACL change nobody reviewed.
    """
    return {
        "directory_sddl": security.build_sealed_stage_directory_sddl(
            custodian_sid, worker_sid
        ),
        "file_sddl": security.build_sealed_stage_file_sddl(custodian_sid, worker_sid),
        "reader_role": STAGE_READER_ROLE,
        "excluded_roles": ",".join(STAGE_EXCLUDED_ROLES),
        "historical_strict_private": "UNCHANGED (still applies to the original artifact)",
    }


__all__ = [
    "STAGE_EXCLUDED_ROLES",
    "STAGE_READER_ROLE",
    "RestrictedStageRefused",
    "StageCustodyVerdict",
    "assert_no_excluded_role",
    "evaluate_restricted_stage_policy",
    "read_stage_descriptor",
    "stage_acl_requirement",
]
