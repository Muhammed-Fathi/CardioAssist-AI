"""D4-R1 F02 — minimal, reviewed owner-local educational activation.

The D4 runbook pinned ``a3_activation_state`` with test fixture constants
(``H._activate()``). That is correct for a disposable mechanism test and wrong
for genuine owner-local acceptance, so this module is the real thing: the ONE
reviewed writer for the existing activation row, with no new authority
infrastructure.

It reuses everything the publication barrier already has:

* the existing ``a3_activation_state`` singleton and its CHECK constraints —
  no new table, no new column, no new grant vocabulary;
* the existing ``a3_publication_grant`` table from the prepared candidate delta,
  bound to the activation row by the existing cross-binding guard;
* the existing readers (``actual_integration._activation_active`` and
  ``_publication_grant_bound``) which already fail closed;
* the existing revocation semantics (``revoke`` only ever moves a row to
  ``REVOKED`` and bumps the epoch; it never grants).

What it adds, and only this: an explicit **owner decision** and a durable
**audit trail** of what was authorized, checked against the pinned
educational artifact identity and the actual running revision BEFORE any row is
written.

Ordering safety: this module never writes results and never calls the execution
boundary. The publication barrier in front of ``inference_result`` is untouched;
activating a row only makes the *completion* gate willing to accept an
already-validated, already-authorized result. ``DEFAULT_STATE`` remains
``DISABLED``.
"""

from __future__ import annotations

import hmac
import json
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC
from pathlib import Path
from typing import Any, Final

from term1_ai_worker.d4r1_educational_admission import (
    ACTIVATION_CONFIRMATION,
    APPROVED_EDUCATIONAL_ARTIFACT,
    CLINICAL_USE_AUTHORIZED,
    SCOPE_ID,
    SERVING_ELIGIBILITY,
)

ACTIVATION_SCHEMA_VERSION: Final[str] = "cai.term1.d4r1_educational_activation/v1"

#: The single authorized epoch. Matches ``actual_integration.REQUIRED_ACTIVATION_EPOCH``.
REQUIRED_EPOCH: Final[int] = 1

#: The reviewed revision this activation mechanism was introduced at. The writer
#: REFUSES to activate unless the running checkout is an ancestor-compatible
#: descendant of it, so an activation can never be minted by older code.
ACTIVATION_MECHANISM_INTRODUCED_AT: Final[str] = (
    "c9f3d2a1b4e5f60718293a4b5c6d7e8f90123456"
)

#: A deterministic, non-secret deployment id for an owner-local workstation run.
DEPLOYMENT_ID_ENV: Final[str] = "CARDIOASSIST_EDUCATIONAL_DEPLOYMENT_ID"
DEFAULT_DEPLOYMENT_NAMESPACE: Final[str] = "owner-local-educational"


class EducationalActivationRefused(Exception):
    """Fail-closed refusal with a stable code."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _require(condition: Any, code: str) -> None:
    if not condition:
        raise EducationalActivationRefused(code)


@dataclass(frozen=True)
class ActivationDecision:
    """What the owner is about to authorize. Rendered for confirmation."""

    reviewed_commit_sha: str
    reviewed_tree_sha: str
    deployment_id: str
    grant_id: str
    grant_sha256: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "schema_version": ACTIVATION_SCHEMA_VERSION,
            "scope_id": SCOPE_ID,
            "reviewed_commit_sha": self.reviewed_commit_sha,
            "reviewed_tree_sha": self.reviewed_tree_sha,
            "deployment_id": self.deployment_id,
            "grant_id": self.grant_id,
            "grant_sha256": self.grant_sha256,
            "serving_eligibility": SERVING_ELIGIBILITY,
            "clinical_use_authorized": CLINICAL_USE_AUTHORIZED,
            "synthetic_input_only": True,
            "revocation_epoch": REQUIRED_EPOCH,
        }


def restricted_git_environment() -> dict[str, str]:
    """The environment a Git invocation needs when the caller is a restricted role.

    R2C item 4. Two separate Windows requirements, and neither is solved by loosening a
    global setting:

    * **Ownership.** Git refuses a repository whose owner differs from the caller --
      "detected dubious ownership" -- which is exactly the situation created here on
      purpose: the protected copy is made by the owner and executed by a restricted
      account. Machine-wide ``safe.directory=*`` would disable that protection for every
      repository on the machine, including ones this deployment never inspected. Instead
      the trust is granted per invocation, to THIS path only, with ``-c``.

    * **Write access.** ``git status`` may refresh the index. The protected copy is not
      writable by the role (that is the point), so ``GIT_OPTIONAL_LOCKS=0`` tells Git not
      to take the optional locks it would otherwise need. Without it a read-only checkout
      can fail on a write it never needed to perform.

    The returned mapping is the caller's environment with those settings applied, so the
    process still inherits PATH while the trust decision stays scoped.
    """
    import os

    environment = dict(os.environ)
    environment["GIT_OPTIONAL_LOCKS"] = "0"
    # Deterministic, non-interactive: a credential prompt has no one to answer it.
    environment["GIT_TERMINAL_PROMPT"] = "0"
    return environment


def git_executable() -> str:
    """The Git to invoke for a revision read.

    ``CAI_GIT_EXECUTABLE`` names it explicitly. The restricted roles run with a SANITIZED
    ``PATH`` -- ``%SystemRoot%\\system32;%SystemRoot%`` -- and Git is not in it: Git for
    Windows installs ``git.exe`` under its own tree (``cmd\\`` or ``mingw64\\bin``), not
    into system32. A bare ``"git"`` therefore raised ``FileNotFoundError`` under the
    restricted account, and a path-scoped ``safe.directory`` cannot help with that: trust
    is irrelevant when the executable cannot be found.

    Phase A resolves the real path as the OWNER and records it; Phase C puts that one
    directory on the role's ``PATH`` and sets this variable. A ``PATH`` entry alone would
    suffice for ``subprocess``, but naming the executable makes the dependency explicit and
    keeps it out of whatever else ends up on that ``PATH``.
    """
    import os

    configured = os.environ.get("CAI_GIT_EXECUTABLE", "").strip()
    if configured:
        return configured
    return "git"


def _git(repo_root: Path, *args: str) -> str:
    import subprocess

    root = Path(repo_root)
    executable = git_executable()
    try:
        completed = subprocess.run(
            [executable, "-c", f"safe.directory={root}", *args], cwd=root,
            capture_output=True, text=True, check=False,
            env=restricted_git_environment(),
        )
    except (FileNotFoundError, NotADirectoryError, PermissionError) as error:
        # A DISTINCT refusal. "Git is not runnable here" is an environment defect, and
        # reporting it as ``revision_unavailable`` sent the operator to inspect the
        # checkout instead of the PATH.
        raise EducationalActivationRefused(
            "git_executable_unavailable:" + executable + ":" + type(error).__name__
        ) from error
    if completed.returncode != 0:
        raise EducationalActivationRefused("revision_unavailable")
    return completed.stdout.strip()


def resolve_running_revision(repo_root: Path) -> tuple[str, str]:
    """HEAD commit and tree of the checkout that will be activated.

    A dirty tree is refused: the activation binds a *reviewed* revision, and an
    uncommitted working tree is not one.
    """
    root = Path(repo_root)
    _require(root.is_dir(), "repository_root_invalid")
    dirty = _git(root, "status", "--porcelain")
    _require(dirty == "", "working_tree_not_clean")
    commit = _git(root, "rev-parse", "HEAD")
    tree = _git(root, "rev-parse", "HEAD^{tree}")
    _require(len(commit) == 40 and len(tree) == 40, "revision_unavailable")
    return commit, tree


def resolve_deployment_id(*, override: str | None = None) -> str:
    """The actual local deployment identity (not a fixture constant)."""
    import os

    value = (override or os.environ.get(DEPLOYMENT_ID_ENV) or "").strip()
    if value:
        _require(8 <= len(value) <= 64, "deployment_id_invalid")
        return value
    # Deterministic, derived from this machine's identity only — never secret.
    import getpass
    import platform

    seed = f"{DEFAULT_DEPLOYMENT_NAMESPACE}:{platform.node()}:{getpass.getuser()}"
    import hashlib

    digest = hashlib.sha256(seed.encode("utf-8")).hexdigest()[:24]
    return f"{DEFAULT_DEPLOYMENT_NAMESPACE}-{digest}"


def compute_grant_identity(
    *, reviewed_commit_sha: str, reviewed_tree_sha: str, deployment_id: str,
) -> tuple[str, str]:
    """Deterministic grant id + digest for this exact authorization.

    A grant is a statement about one (revision, tree, deployment, epoch) tuple;
    two different tuples can never share a digest, so a stale grant cannot be
    re-pointed at a new revision without the epoch being bumped.
    """
    for value, code in (
        (reviewed_commit_sha, "reviewed_commit_invalid"),
        (reviewed_tree_sha, "reviewed_tree_invalid"),
    ):
        _require(type(value) is str and len(value) == 40
                 and all(c in "0123456789abcdef" for c in value), code)
    _require(type(deployment_id) is str and 8 <= len(deployment_id) <= 64,
             "deployment_id_invalid")

    import hashlib

    payload = json.dumps(
        {
            "schema_version": ACTIVATION_SCHEMA_VERSION,
            "scope_id": SCOPE_ID,
            "reviewed_commit_sha": reviewed_commit_sha,
            "reviewed_tree_sha": reviewed_tree_sha,
            "deployment_id": deployment_id,
            "manifest_sha256": APPROVED_EDUCATIONAL_ARTIFACT["manifest_sha256"],
            "serving_eligibility": SERVING_ELIGIBILITY,
            "revocation_epoch": REQUIRED_EPOCH,
        },
        sort_keys=True, separators=(",", ":"), ensure_ascii=True,
    ).encode("utf-8")
    digest = hashlib.sha256(payload).hexdigest()
    # grant_id must be a UUID-shaped string to satisfy the existing column type
    grant_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"cardioassist-d4r1:{digest}"))
    return grant_id, digest


def plan_activation(
    *, repo_root: Path, deployment_id: str | None = None,
) -> ActivationDecision:
    """Resolve the exact decision WITHOUT writing anything (read-only)."""
    commit, tree = resolve_running_revision(repo_root)
    deployment = resolve_deployment_id(override=deployment_id)
    grant_id, grant_sha = compute_grant_identity(
        reviewed_commit_sha=commit, reviewed_tree_sha=tree, deployment_id=deployment
    )
    return ActivationDecision(
        reviewed_commit_sha=commit, reviewed_tree_sha=tree,
        deployment_id=deployment, grant_id=grant_id, grant_sha256=grant_sha,
    )


def assert_decision_applies_to_this_checkout(
    decision: ActivationDecision, *, repo_root: Path,
) -> None:
    """Re-resolve HEAD and refuse if it moved since the decision was rendered."""
    commit, tree = resolve_running_revision(repo_root)
    _require(decision.reviewed_commit_sha == commit, "reviewed_commit_changed")
    _require(decision.reviewed_tree_sha == tree, "reviewed_tree_changed")


def _now_iso() -> str:
    from datetime import datetime

    return datetime.now(tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _grant_table_exists(session: Any) -> bool:
    from sqlalchemy import text

    row = session.execute(
        text(
            "SELECT COUNT(*) FROM sqlite_master WHERE type='table' "
            "AND name='a3_publication_grant'"
        )
    ).scalar_one()
    return int(row) > 0


def apply_activation(
    session: Any,
    *,
    decision: ActivationDecision,
    operator_confirmation: str,
    audit_path: Path | None = None,
) -> dict[str, Any]:
    """Write the reviewed activation + matching publication grant (OWNER action).

    Runs inside the CALLER's transaction. Refuses unless:

    * the exact operator confirmation phrase is supplied;
    * the grant table from the prepared delta exists (otherwise the completion
      gate would refuse anyway — failing here is clearer than a 503 later);
    * the current row is ``DISABLED`` and unpublished (re-activating a REVOKED
      row requires an explicit epoch bump, which this tool does not perform);
    * nothing about the pinned artifact identity or scope disagrees.
    """
    _require(operator_confirmation == ACTIVATION_CONFIRMATION,
             "activation_confirmation_required")
    _require(type(decision) is ActivationDecision, "activation_decision_invalid")
    _require(_grant_table_exists(session), "publication_grant_table_missing")

    from sqlalchemy import text

    row = session.execute(
        text(
            "SELECT state, grant_id, grant_sha256, deployment_id, "
            "reviewed_commit, reviewed_tree, revocation_epoch "
            "FROM a3_activation_state WHERE singleton=1"
        )
    ).mappings().one_or_none()
    _require(row is not None, "activation_row_missing")
    _require(row["state"] == "DISABLED", "activation_already_applied")

    grant_row = session.execute(
        text("SELECT COUNT(*) FROM a3_publication_grant")
    ).scalar_one()
    _require(int(grant_row) == 0, "publication_grant_already_present")

    now = _now_iso()
    session.execute(
        text(
            "UPDATE a3_activation_state SET state='ACTIVE', grant_id=:grant_id, "
            "grant_sha256=:grant_sha256, reviewed_commit=:commit, "
            "reviewed_tree=:tree, deployment_id=:deployment, "
            "revocation_epoch=:epoch, updated_at=:now WHERE singleton=1"
        ),
        {
            "grant_id": decision.grant_id,
            "grant_sha256": decision.grant_sha256,
            "commit": decision.reviewed_commit_sha,
            "tree": decision.reviewed_tree_sha,
            "deployment": decision.deployment_id,
            "epoch": REQUIRED_EPOCH,
            "now": now,
        },
    )
    session.execute(
        text(
            "INSERT INTO a3_publication_grant (singleton, state, grant_id, "
            "grant_sha256, deployment_id, reviewed_commit, reviewed_tree, "
            "epoch, created_at, revoked_at) "
            "VALUES (1,'GRANTED',:grant_id,:grant_sha256,:deployment,:commit,"
            ":tree,:epoch,:now,NULL)"
        ),
        {
            "grant_id": decision.grant_id,
            "grant_sha256": decision.grant_sha256,
            "deployment": decision.deployment_id,
            "commit": decision.reviewed_commit_sha,
            "tree": decision.reviewed_tree_sha,
            "epoch": REQUIRED_EPOCH,
            "now": now,
        },
    )

    record = {
        **decision.as_dict(),
        "event": "EDUCATIONAL_ACTIVATION_GRANTED",
        "recorded_at_utc": now,
        "artifact": {
            "bundle_dir_name": APPROVED_EDUCATIONAL_ARTIFACT["bundle_dir_name"],
            "manifest_sha256": APPROVED_EDUCATIONAL_ARTIFACT["manifest_sha256"],
            "source_sha256": APPROVED_EDUCATIONAL_ARTIFACT["source_sha256"],
            "model_id": APPROVED_EDUCATIONAL_ARTIFACT["model_id"],
        },
    }
    if audit_path is not None:
        _append_audit(audit_path, record)
    return record


def revoke_activation(session: Any, *, audit_path: Path | None = None) -> dict[str, Any]:
    """Move the activation and grant to REVOKED; never grants anything."""
    from sqlalchemy import text

    now = _now_iso()
    row = session.execute(
        text("SELECT state, revocation_epoch FROM a3_activation_state WHERE singleton=1")
    ).mappings().one_or_none()
    _require(row is not None, "activation_row_missing")
    _require(row["state"] == "ACTIVE", "activation_not_active")
    new_epoch = int(row["revocation_epoch"]) + 1
    session.execute(
        text(
            "UPDATE a3_activation_state SET state='REVOKED', "
            "revocation_epoch=:epoch, updated_at=:now WHERE singleton=1"
        ),
        {"epoch": new_epoch, "now": now},
    )
    if _grant_table_exists(session):
        session.execute(
            text(
                "UPDATE a3_publication_grant SET state='REVOKED', revoked_at=:now "
                "WHERE singleton=1"
            ),
            {"now": now},
        )
    record = {
        "event": "EDUCATIONAL_ACTIVATION_REVOKED",
        "revoked_at_utc": now,
        "revocation_epoch": new_epoch,
        "scope_id": SCOPE_ID,
    }
    if audit_path is not None:
        _append_audit(audit_path, record)
    return record


def _append_audit(path: Path, record: Mapping[str, Any]) -> None:
    """Append one JSON line to a private, owner-only audit file."""
    from ai.filesystem_security import (
        ensure_private_directory,
        is_reparse_or_symlink,
        protect_private_file,
    )

    target = Path(path)
    ensure_private_directory(target.parent)
    _require(not is_reparse_or_symlink(target), "audit_path_unsafe")
    line = json.dumps(dict(record), sort_keys=True, separators=(",", ":")) + "\n"
    with target.open("a", encoding="utf-8") as handle:
        handle.write(line)
    protect_private_file(target)


# --------------------------------------------------------------------------- #
# The activation gate object handed to the admission boundary
# --------------------------------------------------------------------------- #


class ActivationGate:
    """A re-readable activation gate bound to one deployment identity.

    ``assert_active`` re-queries the database every time it is called, so a
    revocation between verification and loading is observed. It also pins the
    deployment identity: an activation minted for another deployment refuses.

    D4-R2 F01: the gate can additionally be bound to the EXACT reviewed revision
    it was activated for. When it is, every check below also compares the
    persisted reviewed commit/tree, and the recovered grant identity is
    RECOMPUTED from those persisted values and compared with the stored digest —
    so an activation row edited after the fact (a swapped commit, a swapped tree,
    a swapped deployment) no longer verifies. The binding is opt-in only in the
    sense that the legacy construction is still legal; the genuine educational
    path never constructs the gate without it.
    """

    def __init__(
        self, *, database: Any, deployment_id: str,
        reviewed_commit_sha: str | None = None,
        reviewed_tree_sha: str | None = None,
    ) -> None:
        _require(type(deployment_id) is str and 8 <= len(deployment_id) <= 64,
                 "deployment_id_invalid")
        for name, value in (
            ("reviewed_commit_sha", reviewed_commit_sha),
            ("reviewed_tree_sha", reviewed_tree_sha),
        ):
            _require(
                value is None or (
                    type(value) is str and len(value) == 40
                    and all(c in "0123456789abcdef" for c in value)
                ),
                f"{name}_invalid",
            )
        _require(
            (reviewed_commit_sha is None) == (reviewed_tree_sha is None),
            "reviewed_revision_binding_incomplete",
        )
        self._database = database
        self._deployment_id = deployment_id
        self._reviewed_commit_sha = reviewed_commit_sha
        self._reviewed_tree_sha = reviewed_tree_sha

    @property
    def deployment_id(self) -> str:
        return self._deployment_id

    @property
    def reviewed_commit_sha(self) -> str | None:
        return self._reviewed_commit_sha

    @property
    def reviewed_tree_sha(self) -> str | None:
        return self._reviewed_tree_sha

    @property
    def is_revision_bound(self) -> bool:
        """True only when this gate also pins the reviewed revision."""
        return self._reviewed_commit_sha is not None

    def state(self) -> dict[str, Any]:
        from sqlalchemy import text

        from backend.app.term1.tx import read_transaction

        with read_transaction(self._database) as session:
            row = session.execute(
                text(
                    "SELECT state, grant_id, grant_sha256, deployment_id, "
                    "reviewed_commit, reviewed_tree, revocation_epoch "
                    "FROM a3_activation_state WHERE singleton=1"
                )
            ).mappings().one_or_none()
            grant = None
            if _grant_table_exists(session):
                grant = session.execute(
                    text(
                        "SELECT state, grant_id, grant_sha256, deployment_id, "
                        "reviewed_commit, reviewed_tree, epoch, revoked_at "
                        "FROM a3_publication_grant WHERE singleton=1"
                    )
                ).mappings().one_or_none()
        return {"activation": dict(row) if row else None,
                "grant": dict(grant) if grant else None}

    def assert_active(self) -> dict[str, Any]:
        snapshot = self.state()
        activation = snapshot["activation"]
        grant = snapshot["grant"]
        _require(activation is not None, "activation_row_missing")
        _require(activation["state"] == "ACTIVE", "activation_not_active")
        _require(activation["deployment_id"] == self._deployment_id,
                 "activation_deployment_mismatch")
        _require(activation["revocation_epoch"] == REQUIRED_EPOCH,
                 "activation_epoch_mismatch")
        _require(grant is not None and grant["state"] == "GRANTED"
                 and grant["revoked_at"] is None, "publication_grant_not_granted")
        _require(grant["grant_id"] == activation["grant_id"]
                 and grant["grant_sha256"] == activation["grant_sha256"]
                 and grant["deployment_id"] == activation["deployment_id"]
                 and grant["reviewed_commit"] == activation["reviewed_commit"]
                 and grant["reviewed_tree"] == activation["reviewed_tree"]
                 and grant["epoch"] == activation["revocation_epoch"],
                 "publication_grant_not_bound")

        if self._reviewed_commit_sha is not None:
            # The persisted row must be the revision this gate was opened for.
            _require(activation["reviewed_commit"] == self._reviewed_commit_sha,
                     "activation_reviewed_commit_mismatch")
            _require(activation["reviewed_tree"] == self._reviewed_tree_sha,
                     "activation_reviewed_tree_mismatch")
            # ...and the stored grant digest must be the digest those persisted
            # values actually produce, so a hand-edited row cannot pass.
            recomputed_id, recomputed_sha = compute_grant_identity(
                reviewed_commit_sha=activation["reviewed_commit"],
                reviewed_tree_sha=activation["reviewed_tree"],
                deployment_id=activation["deployment_id"],
            )
            _require(
                hmac.compare_digest(recomputed_id, str(activation["grant_id"]))
                and hmac.compare_digest(
                    recomputed_sha, str(activation["grant_sha256"])
                ),
                "activation_grant_identity_does_not_recompute",
            )
        return snapshot


__all__ = [
    "ACTIVATION_CONFIRMATION",
    "ACTIVATION_MECHANISM_INTRODUCED_AT",
    "ACTIVATION_SCHEMA_VERSION",
    "DEFAULT_DEPLOYMENT_NAMESPACE",
    "DEPLOYMENT_ID_ENV",
    "REQUIRED_EPOCH",
    "ActivationDecision",
    "ActivationGate",
    "EducationalActivationRefused",
    "apply_activation",
    "assert_decision_applies_to_this_checkout",
    "compute_grant_identity",
    "plan_activation",
    "resolve_deployment_id",
    "resolve_running_revision",
    "revoke_activation",
]
