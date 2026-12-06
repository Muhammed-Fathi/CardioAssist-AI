"""Owner-local, READ-ONLY custody preflight for the four resources Phase A classifies.

This exists so the custody decision can be reproduced -- and diagnosed -- without running
Phase A. It calls the *same* code Phase A calls, in the same order:

``describe_acl.describe`` reads one descriptor, ``classify_acl.classify_descriptor``
decides it. There is no second classifier, no second ACE parser and no transport in
between, so a verdict here is the verdict Phase A will reach.

It changes nothing: the only Win32 calls are ``GetNamedSecurityInfoW`` and
``ConvertSidToStringSidW``. No ACE is written, no file is created, no account or key is
touched.

Usage::

    python custody_preflight.py \
        --bundle-root  "E:\\CardioAssist_AI_GitHub_Starter\\data\\experiments\\cai_real_cleveland_d047_20261027T070610Z_deffa577" \
        --work-root    "E:\\CAI-URC-Final-01" \
        --database     "E:\\CAI-URC-Final-01\\urc.sqlite3"

``--bundle-parent`` defaults to the bundle root's parent, which is what Phase A uses.

Exit codes: ``0`` every resource classified private, ``2`` a refusal or a non-private
classification, ``3`` not Windows. ``CLASSIFY=`` lines are the diagnosis; a refusal names
its cause rather than saying "classification failed".
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import classify_acl  # noqa: E402
import describe_acl  # noqa: E402

PRIVATE = "PROTECTED"


def _report(label: str, path: str) -> tuple[bool, str]:
    """Classify one resource. Returns ``(is_private, line)``."""
    try:
        descriptor = describe_acl.describe(path)
    except describe_acl.DescriptorError as error:
        return False, f"{label}=UNREADABLE reason={error.code} path={path}"

    try:
        verdict = classify_acl.classify_descriptor(descriptor)
    except classify_acl.AclPolicyRefused as error:
        state = (
            f"dacl_present={descriptor.get('dacl_present')} "
            f"dacl_is_null={descriptor.get('dacl_is_null')} "
            f"aces={len(descriptor.get('aces') or [])}"
        )
        return False, f"{label}=REFUSED reason={error.code} {state} path={path}"

    state = (
        f"protected={descriptor.get('protected')} "
        f"dacl_present={descriptor.get('dacl_present')} "
        f"dacl_is_null={descriptor.get('dacl_is_null')} "
        f"aces={len(descriptor.get('aces') or [])}"
    )
    return verdict == PRIVATE, f"{label}={verdict} {state} path={path}"


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle-root", required=True)
    parser.add_argument("--work-root", required=True)
    parser.add_argument("--database", required=True)
    parser.add_argument(
        "--bundle-parent",
        default="",
        help="defaults to the bundle root's parent, as Phase A uses",
    )
    arguments = parser.parse_args(argv[1:])

    if sys.platform != "win32":
        print("CUSTODY_PREFLIGHT=NOT_RUN reason=not_windows")
        return 3

    bundle_root = arguments.bundle_root
    bundle_parent = arguments.bundle_parent or str(Path(bundle_root).parent)

    # Exactly the four Phase A classifies, in Phase A's order.
    targets = (
        ("BUNDLE_PARENT_ACL", bundle_parent),
        ("BUNDLE_ACL", bundle_root),
        ("WORK_ROOT_ACL", arguments.work_root),
        ("DATABASE_ACL", arguments.database),
    )

    failures = 0
    for label, path in targets:
        is_private, line = _report(label, path)
        print(line)
        if not is_private:
            failures += 1

    if failures:
        print(f"CUSTODY_PREFLIGHT=REFUSED non_private_or_unclassified={failures}")
        return 2
    print("CUSTODY_PREFLIGHT=PASS all=PROTECTED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))


__all__ = ["main"]
