"""Decide whether a private resource is isolated, from a security descriptor.

Called by ``phase-a-prepare.ps1`` (and by ``phase-c-launch.ps1`` and
``custody_preflight.py``) with the whole JSON descriptor a native read produced, so the
decision procedure is testable off-Windows. The classifier itself lives in
``ntfs_effective_access.py``.

Usage::

    <descriptor-json on stdin> -> python classify_acl.py

Prints ``PROTECTED`` / ``BROAD_READ`` / ``BROAD_WRITE`` on stdout and exits 0, or prints
a refusal code and exits 2.

Why the descriptor arrives on stdin
-----------------------------------
An earlier revision took the ACE array as a command-line argument::

    python classify_acl.py '<json>' <owner-sid>

Two things were wrong with that, and both were live:

* **The wrong object went over the wire.** Phase A sent ``$sd.aces`` -- an ACE
  COLLECTION -- while this script expected the DESCRIPTOR that contains it. A
  multi-ACE collection is a JSON array, ``.get`` does not exist on a list, and every
  classification failed. A SINGLETON collection serializes as a bare object, ``.get``
  succeeds, ``aces`` is absent, and the empty ACE list classifies as ``PROTECTED`` --
  a false pass on a resource nobody examined. Empty, singleton and multiple collections
  therefore had three different behaviours, one of them silently wrong.
* **Raw JSON on a native command line.** PowerShell 5.1 re-quotes arguments passed to
  a native command; embedded quotes and braces do not survive intact. A descriptor is
  exactly the wrong thing to put there.

The descriptor now arrives as one UTF-8 JSON object on stdin and the command line is
empty, so neither failure mode is reachable.

Why the refusal code is printed
-------------------------------
``phase-a-prepare.ps1`` treats a non-zero exit as a stop condition AND quotes the code
into the blocker. Tooling that cannot classify a resource must not look like tooling
that classified it as safe, and the operator must be able to see WHY.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ntfs_effective_access import (  # noqa: E402
    Ace,
    AclPolicyRefused,
    TokenView,
    classify_protected_resource,
    evaluate_access,
)

_MASK_LIMIT = 0xFFFFFFFF
_BYTE_LIMIT = 0xFF


def _refuse(code: str) -> int:
    """A refusal is a decision, so it is stated on both streams and exits non-zero."""
    print(code)
    print(f"REFUSED={code}", file=sys.stderr)
    return 2


def _require(condition: bool, code: str) -> None:
    if not condition:
        raise AclPolicyRefused(code)


def _ace_records(descriptor: dict) -> list[Ace]:
    """Turn ``descriptor['aces']`` into :class:`Ace` values, refusing anything unstated."""
    records = descriptor.get("aces")
    _require(isinstance(records, list), "descriptor_missing_ace_list")
    aces: list[Ace] = []
    for item in records:
        _require(isinstance(item, dict), "descriptor_ace_is_not_an_object")
        raw_type = item.get("type")
        raw_flags = item.get("flags")
        raw_mask = item.get("mask")
        raw_sid = item.get("sid")
        _require(isinstance(raw_type, int) and not isinstance(raw_type, bool), "descriptor_ace_type_not_an_integer")
        _require(isinstance(raw_flags, int) and not isinstance(raw_flags, bool), "descriptor_ace_flags_not_an_integer")
        _require(isinstance(raw_mask, int) and not isinstance(raw_mask, bool), "descriptor_ace_mask_not_an_integer")
        _require(isinstance(raw_sid, str), "descriptor_ace_sid_not_a_string")
        # A mask is a 32-bit field. Anything wider means the producer read the wrong
        # field -- which is exactly the defect that reported AceSize as AccessMask.
        _require(0 <= raw_mask <= _MASK_LIMIT, "descriptor_ace_mask_out_of_range")
        _require(0 <= raw_type <= _BYTE_LIMIT, "descriptor_ace_type_out_of_range")
        _require(0 <= raw_flags <= _BYTE_LIMIT, "descriptor_ace_flags_out_of_range")
        aces.append(Ace(ace_type=raw_type, flags=raw_flags, mask=raw_mask, sid=raw_sid))
    return aces


def classify_descriptor(descriptor: object) -> str:
    """``PROTECTED`` / ``BROAD_READ`` / ``BROAD_WRITE`` for one descriptor.

    Raises :class:`AclPolicyRefused` whenever the descriptor does not say enough to
    answer. An answer is never inferred from an absence.
    """
    # A bare ACE collection is the shape the old producer sent. Name it, rather than
    # letting list.get() raise AttributeError into a generic failure.
    _require(isinstance(descriptor, dict), "descriptor_is_not_an_object")

    owner_sid = descriptor.get("owner")
    _require(isinstance(owner_sid, str), "descriptor_missing_owner")

    # An ABSENT DACL and a NULL DACL both grant every caller full control. They are not
    # "no ACEs to worry about": they are the opposite of private. Only a DACL that is
    # present and non-null can be classified at all.
    if "dacl_present" not in descriptor:
        raise AclPolicyRefused("descriptor_missing_dacl_state")
    _require(isinstance(descriptor["dacl_present"], bool), "descriptor_dacl_state_not_boolean")
    if descriptor["dacl_present"] is False:
        raise AclPolicyRefused("absent_dacl_grants_full_access")

    if "dacl_is_null" not in descriptor:
        raise AclPolicyRefused("descriptor_missing_dacl_state")
    _require(isinstance(descriptor["dacl_is_null"], bool), "descriptor_dacl_state_not_boolean")
    if descriptor["dacl_is_null"] is True:
        raise AclPolicyRefused("null_dacl_grants_full_access")

    # Present, non-null, and possibly EMPTY: an empty DACL genuinely denies everyone.
    return classify_protected_resource(_ace_records(descriptor), owner_sid=owner_sid)


def main(argv: list[str]) -> int:
    # No arguments, deliberately: the transport is stdin, so nothing about the
    # descriptor can be damaged by native command-line quoting.
    if len(argv) != 1:
        return _refuse("invalid_arguments")

    raw = sys.stdin.buffer.read()
    if not raw.strip():
        return _refuse("empty_descriptor")
    try:
        descriptor = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        return _refuse(f"malformed_descriptor:{type(error).__name__}")

    try:
        verdict = classify_descriptor(descriptor)
    except AclPolicyRefused as error:
        return _refuse(error.code)
    print(verdict)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))


__all__ = [
    "Ace",
    "AclPolicyRefused",
    "TokenView",
    "classify_descriptor",
    "evaluate_access",
    "main",
]
