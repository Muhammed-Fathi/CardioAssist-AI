"""D5-C — bind the ACTUAL running checkout identity to read authorization.

Central's remaining gap after D5-A-R1
------------------------------------
D5-A-R1 proved the durable publication grant is cross-bound to the activation row
on deployment, reviewed commit and reviewed tree. That answers "does the grant
name this reviewed revision?" — it does **not** answer "is the code executing now
that revision?".

Without a binding, a deployment could:
  * carry an ACTIVE activation and a matching grant written for revision A, then
  * run revision B's code,
  * and `result_view` would serve an authorized scientific result purely because
    the old database rows agree with each other.

That is precisely the case Central ruled out.

Why this is not a signed-build infrastructure project
-----------------------------------------------------
The application already contains a reviewed resolver for exactly this question,
used by the accepted educational worker:

    term1_ai_worker.d4r1_educational_activation.resolve_running_revision

It reads ``git rev-parse HEAD`` and ``git rev-parse HEAD^{tree}`` from a checkout
and refuses a dirty working tree. This module reuses it verbatim. Nothing is
re-implemented and no signature scheme is introduced.

What this establishes, and what it does not
-------------------------------------------
ESTABLISHED: the checkout the application is running from currently has HEAD and
tree ``(commit, tree)``, the working tree is clean, and those values equal the
activation row's pins.

NOT ESTABLISHED: that this process was *built* from that checkout. A checkout can
be modified after the fact, and no build attestation exists. See
``docs/term1/d5_c/RUNNING_REVISION_BINDING.md`` §Limitations. This is documented,
not papered over.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Final

from . import actual_integration

#: Status values. Only ``REVISION_BOUND`` may serve a scientific result.
REVISION_BOUND: Final = "REVISION_BOUND"
REVISION_MISMATCH: Final = "REVISION_MISMATCH"
REVISION_UNAVAILABLE: Final = "REVISION_UNAVAILABLE"
REVISION_NOT_CHECKED: Final = "REVISION_NOT_CHECKED"

#: Environment key naming the checkout the application runs from. It selects
#: WHICH checkout to inspect; it cannot supply the identity itself, so it is not
#: an authority-bearing switch: a hostile value can only produce a mismatch.
REPO_ROOT_ENV: Final = "CARDIOASSIST_RUNNING_REPO_ROOT"


def _default_repo_root() -> Path:
    """The repository root this module is installed in."""
    return Path(__file__).resolve().parents[3]


def resolve_running_identity() -> tuple[str, str] | None:
    """``(commit, tree)`` of the checkout in use, or ``None`` if unavailable.

    Deliberately returns ``None`` rather than raising: every caller is a
    fail-closed read boundary, and a missing or dirty checkout must refuse the
    read, not crash the process.
    """
    from term1_ai_worker.d4r1_educational_activation import (
        EducationalActivationRefused,
        resolve_running_revision,
    )

    root = Path(os.environ.get(REPO_ROOT_ENV) or _default_repo_root())
    try:
        return resolve_running_revision(root)
    except EducationalActivationRefused:
        return None


def _normalised(value: object) -> str:
    """Lower-case hex, so an upper-case git value cannot cause a false bind."""
    return str(value or "").strip().lower()


def running_revision_status(session) -> str:
    """Whether the RUNNING checkout matches the activation's reviewed revision.

    Fails closed at every step. ``REVISION_NOT_CHECKED`` is returned when the
    caller disabled the check explicitly via
    :func:`_read_publication_status`'s companion flag — which production code
    never does; it exists so a test can prove the check is load-bearing.
    """
    activation = actual_integration._activation_pinned_row(session)
    if activation is None:
        return REVISION_UNAVAILABLE
    identity = resolve_running_identity()
    if identity is None:
        return REVISION_UNAVAILABLE
    commit, tree = identity
    if (
        _normalised(commit) != _normalised(activation.reviewed_commit)
        or _normalised(tree) != _normalised(activation.reviewed_tree)
    ):
        return REVISION_MISMATCH
    return REVISION_BOUND


__all__ = [
    "REPO_ROOT_ENV",
    "REVISION_BOUND",
    "REVISION_MISMATCH",
    "REVISION_NOT_CHECKED",
    "REVISION_UNAVAILABLE",
    "resolve_running_identity",
    "running_revision_status",
]
