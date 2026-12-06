#!/usr/bin/env python3
"""Assert the new ops root satisfies the accepted strict_private policy.

Uses the repository's own ``verify_access_control``, not this package's classifier: the
accepted verifier is authoritative for "is this private".

Usage: check_ops_root_policy.py <repo_root> <ops_root>
Exit 0 when private, 4 when not, 2 on a usage or import error.
"""

from __future__ import annotations

import sys


def main() -> int:
    if len(sys.argv) != 3:
        print("OPS_POLICY_ERROR=usage", file=sys.stderr)
        return 2
    sys.path.insert(0, sys.argv[1])
    try:
        from pathlib import Path

        from ai.filesystem_security import verify_access_control
    except Exception as error:  # noqa: BLE001
        print(f"OPS_POLICY_ERROR=import_failed:{type(error).__name__}", file=sys.stderr)
        return 2

    result = verify_access_control(
        Path(sys.argv[2]), expect_directory=True, strict_private=True
    )
    print("OPS_ROOT_POLICY=" + ("PRIVATE" if result.ok else result.reason_category))
    print("OPS_ROOT_DETAIL=" + (result.detail or "ok"))
    return 0 if result.ok else 4


if __name__ == "__main__":
    raise SystemExit(main())
