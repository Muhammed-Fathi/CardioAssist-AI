"""Decide whether a private resource is isolated, from a security descriptor.

Called by ``phase-a-prepare.ps1`` with the JSON a native read produced, so the
decision procedure is testable off-Windows. The classifier itself lives in
``ntfs_effective_access.py``.

Usage::

    python classify_acl.py <security-descriptor-json> <owner-sid>

Prints one of ``PROTECTED`` / ``BROAD_READ`` / ``BROAD_WRITE`` / ``UNREADABLE``
and exits 0, or prints a refusal code and exits 2.

Why the exit code and not only the string
-----------------------------------------
``phase-a-prepare.ps1`` treats a non-zero exit as a stop condition. Tooling that
cannot classify a resource must not be able to look like tooling that classified
it as safe.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ntfs_effective_access import (
    Ace,
    AclPolicyRefused,
    TokenView,
    classify_protected_resource,
    evaluate_access,
)


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("invalid_arguments", file=sys.stderr)
        return 2
    try:
        descriptor = json.loads(argv[1])
        owner_sid = argv[2]
        aces = [
            Ace(
                ace_type=int(item["type"]),
                flags=int(item["flags"]),
                mask=int(item["mask"]),
                sid=str(item["sid"]),
            )
            for item in descriptor.get("aces", [])
        ]
        verdict = classify_protected_resource(aces, owner_sid=owner_sid)
    except AclPolicyRefused as error:
        print(error.code)
        return 2
    except (KeyError, TypeError, ValueError) as error:
        print(f"malformed_descriptor:{type(error).__name__}")
        return 2
    print(verdict)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))


__all__ = ["Ace", "AclPolicyRefused", "TokenView", "evaluate_access"]
