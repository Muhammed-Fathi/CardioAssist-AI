#!/usr/bin/env python3
"""The cross-phase resource contract for one deployment.

R4-R2. Why this module exists
-----------------------------
The previous revision of this procedure carried the access matrix TWICE: once as the
``icacls`` grants in ``phase-a-prepare.ps1``, and once as the expected modes in
``probes/verify_role_layout.py``. Two copies of one fact drift, and they drifted into
mutual contradiction:

  * Phase A granted the worker read on the ORIGINAL bundle so that
    ``probe_worker_access.py`` could prove "the worker can read the artifact";
  * the verifier simultaneously required ``NO_ACCESS`` on that same bundle for that same
    worker.

Both were "correct" relative to their own copy. The procedure could never pass, and the
only way anyone noticed was by reading the two files side by side.

So the matrix lives here, once. Phase A provisions FROM it, the verifier checks AGAINST
it, and a test asserts that Phase A's grants and the verifier's expectations are derived
from the same rows. A contradiction is then a single edit that both sides see.

The other half of this module is the **canonical path derivation**. The previous revision
staged to ``staging\\worker\\staged`` in Phase B and handed the worker
``staging\\worker`` in Phase C; because the loader resolves
``bundle_dir = staging_root / bundle_name``, the worker looked for
``staging\\worker\\<bundle>`` while the bytes were in
``staging\\worker\\staged\\<bundle>``. A deterministic composition defect with no
symptom until the worker started under the restricted account. Paths are therefore
derived here, once, and Phase C reads them from the readiness record rather than
recomputing them.

What this module is not
-----------------------
It is not a verifier. It holds facts and derivations; it performs no ``AccessCheck``, and
it cannot make a layout pass. The kernel check remains
``verify_role_layout.py`` with ``windows_account.py``, and nothing here substitutes for it.
"""

from __future__ import annotations

import inspect
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# --------------------------------------------------------------------------- #
# Access modes
# --------------------------------------------------------------------------- #

NO_ACCESS = "NO_ACCESS"
READ_ONLY = "READ_ONLY"
READ_WRITE = "READ_WRITE"
PROTECTED_EXECUTABLE = "PROTECTED_EXECUTABLE"

MODES = (NO_ACCESS, READ_ONLY, READ_WRITE, PROTECTED_EXECUTABLE)

#: The rights a DENY ACE must carry for a genuine ``NO_ACCESS``.
#:
#: F02: the previous provisioning wrote ``/deny <sid>:(RX)``. Denying only read and
#: traverse does NOT deny mutation -- an inherited ``M`` or a pre-existing grant still
#: lets the holder create, replace and delete inside the tree, and the classifier would
#: still report the row as denied because it asked only about read. The deny mask below
#: is the union of every right that can read, write, append, delete, replace or
#: re-permission the object, so "denied" means denied.
#:
#: ``0x10000000`` is GENERIC_ALL and ``0x40000000`` GENERIC_WRITE; the specific bits are
#: listed too because a specific-bit DENY is what the kernel evaluates against a specific
#: ACCESS_MASK, and SDDL expands generics on the way in.
DENY_MUTATION_AND_READ_MASK = (
    "0x00000001"  # FILE_READ_DATA / FILE_LIST_DIRECTORY
    "|0x00000002"  # FILE_WRITE_DATA / FILE_ADD_FILE
    "|0x00000004"  # FILE_APPEND_DATA / FILE_ADD_SUBDIRECTORY
    "|0x00000008"  # FILE_READ_EA
    "|0x00000010"  # FILE_WRITE_EA
    "|0x00000020"  # FILE_EXECUTE / FILE_TRAVERSE
    "|0x00000040"  # FILE_DELETE_CHILD
    "|0x00000080"  # FILE_READ_ATTRIBUTES
    "|0x00000100"  # FILE_WRITE_ATTRIBUTES
    "|0x00010000"  # DELETE
    "|0x00040000"  # WRITE_DAC
    "|0x00080000"  # WRITE_OWNER
    "|0x00100000"  # SYNCHRONIZE
    "|0x10000000"  # GENERIC_ALL
    "|0x40000000"  # GENERIC_WRITE
    "|0x80000000"  # GENERIC_READ
)

#: The icacls right string for the same denial. ``icacls`` accepts a hex mask, which is
#: used rather than a mnemonic because ``(RX)`` is exactly the mistake being corrected and
#: a mnemonic invites its return.
#: Written WITHOUT its own parentheses: icacls takes ``SID:(RIGHTS)``, so the phase
#: supplies the grouping and this is only the mask. Wrapping it here produced
#: ``((0x001F01FF))``, which icacls rejects.
DENY_ICACLS_RIGHTS = "0x001F01FF"  # STANDARD_RIGHTS_ALL | FILE_ALL_ACCESS

#: Broad groups that must never hold a write right on a protected resource. Named so the
#: verifier reports ``BROAD_GROUP_WRITE:<sid>`` instead of an anonymous failure.
BROAD_GROUP_SIDS = (
    "S-1-1-0",  # Everyone
    "S-1-5-11",  # Authenticated Users
    "S-1-5-32-545",  # Users
    "S-1-5-32-546",  # Guests
)

#: The restricted identities. ``owner`` is not restricted; it is the custodian.
RESTRICTED_ROLES = ("backend", "ocr", "worker", "dashboard")
ROLES = ("owner",) + RESTRICTED_ROLES

#: Roles whose staging sub-tree this deployment provisions.
STAGED_ROLES = ("ocr", "worker")


# --------------------------------------------------------------------------- #
# The canonical layout
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class Layout:
    """Every path this deployment derives, from one root.

    Constructed once per phase. ``phase-b-authorize.ps1`` records the derived values in
    the readiness record; ``phase-c-launch.ps1`` reads them back rather than deriving its
    own. That is the fix for the divergent-staged-root defect: there is one derivation and
    one consumer of its result.
    """

    ops_root: Path
    repo_root: Path

    # --- Phase A objects -------------------------------------------------- #
    @property
    def staging_root(self) -> Path:
        return self.ops_root / "staging"

    @property
    def role_staging_root(self) -> Mapping[str, Path]:
        return {role: self.staging_root / role for role in STAGED_ROLES}

    @property
    def document_root(self) -> Path:
        return self.ops_root / "documents"

    @property
    def launcher_root(self) -> Path:
        return self.ops_root / "launchers"

    @property
    def restricted_worker_launcher(self) -> Path:
        return self.launcher_root / "run_worker_restricted.py"

    @property
    def owner_worker_launcher(self) -> Path:
        return self.launcher_root / "run_worker.py"

    @property
    def runtime_root(self) -> Mapping[str, Path]:
        return {role: self.ops_root / "runtime" / role for role in RESTRICTED_ROLES}

    @property
    def secrets_root(self) -> Path:
        return self.ops_root / "secrets"

    @property
    def worker_token(self) -> Path:
        return self.secrets_root / "worker.token"

    @property
    def run_root(self) -> Path:
        return self.ops_root / "run"

    @property
    def logs_root(self) -> Path:
        return self.ops_root / "logs"

    @property
    def preparation_verdict(self) -> Path:
        return self.ops_root / "phase-a-preparation-verdict.json"

    @property
    def layout_verdict(self) -> Path:
        return self.ops_root / "role-layout-verdict.json"

    @property
    def probe_root(self) -> Path:
        """The DISPOSABLE resource the effective-access probe exercises.

        This is the object ``probe_worker_access.py`` must read. It is not the original
        artifact: the original artifact is the owner's, is not modified, and is required
        to be UNREADABLE to the worker. The probe needs *a* read-only protected resource
        to demonstrate the read grant, and a disposable copy is the only honest candidate.
        """
        return self.staging_root / "worker" / "probe"

    # --- Phase B objects -------------------------------------------------- #
    @property
    def deployment_key_dir(self) -> Path:
        return self.ops_root / "deployment-keys"

    @property
    def attestation(self) -> Path:
        return self.ops_root / "attestation.json"

    @property
    def anchor(self) -> Path:
        return self.secrets_root / "deployment_attestation_trust_anchor.json"

    @property
    def admission(self) -> Path:
        return self.ops_root / "admission.json"

    @property
    def staged_root(self) -> Path:
        """The root the stage command writes INTO: ``staged_root / bundle_name``.

        The name is deliberately one level deeper than ``staging_root``. The previous
        revision's Phase C handed the worker ``staging_root/worker`` while the bytes were
        at ``staging_root/worker/staged/<bundle>``; this property is the single authority
        for which of the two a consumer must use.
        """
        return self.staging_root / "worker" / "staged"

    @property
    def readiness_record(self) -> Path:
        return self.ops_root / "phase-b-execution-readiness.json"

    @property
    def sqlite_dir(self) -> Path:
        """The database's own directory: sidecars are created here, not beside it."""
        return self.ops_root / "database"

    # --- F02: protected COPIES, never in-place ACL edits ------------------- #
    #
    # The historical requirement is that this deployment must not rewrite the ACLs of
    # existing runtime/bundle/key/deployment objects. But a runtime directory under a
    # share carrying an inherited write ACE for a broad group cannot be made
    # role-restricted in place. The resolution is to PROTECT A COPY: each role gets a
    # fresh runtime root, and the checkout gets a fresh deployment-owned copy, both
    # created under the (already private) ops root. The originals keep their ACLs.
    @property
    def runtime_live_root(self) -> Path:
        """The parent of the per-role protected runtime copies.

        Each role's own directory is ``runtime_root[role]``; this property is the common
        parent, present so provisioning and verification agree on one path rather than
        deriving ``ops_root / "runtime"`` independently in each.
        """
        return self.ops_root / "runtime"

    @property
    def source_checkout(self) -> Path:
        """A deployment-owned copy of the reviewed checkout -- a REAL Git checkout.

        F02 requires a PROTECTED checkout rather than lowering the ACL of the owner's
        clone. The copy is made from a verified commit into the ops root, so its DACL is
        inherited from a private parent and holds no broad-group write allowance.

        R2B item 1: this must be a genuine Git working tree, not the output of
        ``git archive``. ``d4r1_educational_activation.resolve_running_revision`` and
        ``d4r1_deployment_keys_cli._git_identity`` both resolve the running revision with
        ``git rev-parse HEAD`` and ``git status --porcelain`` inside the source root. An
        archive has no ``.git``, so those readers find nothing -- they do not report a
        wrong revision, they fail, and the failure surfaces as
        ``revision_unavailable`` in a command the owner has already authorized. The
        archive also could not be verified as the reviewed revision at all, which is the
        property the whole protected-copy argument rests on.

        A ``file://`` clone into the private ops root gives both: a real ``.git`` whose
        HEAD is the reviewed commit, and a DACL this deployment composes.
        """
        return self.ops_root / "code"

    @property
    def source_origin(self) -> Path:
        """The owner's checkout the protected copy is cloned FROM, read only."""
        return self.repo_root

    def source_revision_record(self) -> Path:
        """Where the protected copy's identity is recorded for the later phases.

        The record is what lets Phase B, Phase C and the acceptance evidence prove they
        are executing the same source, instead of each re-reading a working tree that may
        have been replaced.
        """
        return self.ops_root / "protected-source.json"

    @property
    def deployment_db_dir(self) -> Path:
        """The deployment's OWN database directory: the prepared DB is COPIED here.

        ``E:\\CAI-URC-Final-01\\urc.sqlite3`` is the owner's accepted artifact and is not
        modified, moved or re-created. The deployment works on a copy whose directory the
        deployment owns, because the SQLite sidecars (``-wal``/``-shm``/``-journal``)
        are created beside the database with names unknown in advance and the copied
        file's directory is the only place those can be restricted.
        """
        return self.ops_root / "database"

    @property
    def deployment_database(self) -> Path:
        """The database file the deployment actually opens."""
        return self.deployment_db_dir / "urc.sqlite3"

    def role_temp_dir(self, role: str) -> Path:
        """A role's own TMPDIR.

        A role whose process inherits a machine-wide ``TEMP`` writes outside its
        protected runtime, so the runtime restriction would be decorative. Phase A sets
        ``TEMP``/``TMP`` to this path in the launcher environment.
        """
        return self.runtime_root[role] / "tmp"

    # --- R2B item 2: protected RUNTIME copies ------------------------------ #
    #
    # Creating ``runtime/<role>`` establishes a writable directory. It does not establish
    # that an interpreter or its package closure exists inside it, and the manifest used
    # to name the HISTORICAL interpreters instead -- so the layout was protected around a
    # runtime that the deployment did not own.
    #
    # Each role therefore gets a real protected interpreter of its own. The construction
    # is driven by what a Windows virtual environment actually is, because the naive
    # "copy the venv folder" is the failure this item names:
    #
    #   * ``<venv>/Scripts/python.exe`` is a small launcher that resolves the base
    #     interpreter through ``pyvenv.cfg``'s ``home`` key and ``sys.prefix``. It reads
    #     its own location, so a copied launcher still works -- but only if the base
    #     interpreter in ``home`` is still reachable, and NOT if the copy is moved
    #     somewhere whose path the launcher was not built for in a way that changes the
    #     prefix relationship.
    #   * ``pyvenv.cfg`` holds an ABSOLUTE ``home=``. Copying the tree to a new location
    #     with the original ``pyvenv.cfg`` points the copy at the ORIGINAL base
    #     interpreter -- so the "protected" copy executes bytes outside its own tree.
    #   * ``Lib/site-packages`` is relocatable: pure-Python packages resolve by path and
    #     compiled extensions are found by package-relative name, not by absolute path.
    #
    # So the protected runtime is: the base interpreter's own DLLs and stdlib for that
    # role, plus a rewritten ``pyvenv.cfg`` whose ``home`` points at the protected base,
    # plus the role's ``Lib/site-packages`` copied from the historical environment. The
    # pins are copied, never resolved and never upgraded.
    @property
    def runtime_copies_root(self) -> Path:
        """Where the protected interpreter trees live, one per role."""
        return self.ops_root / "runtimes"

    def runtime_copy(self, role: str) -> Path:
        """One role's protected interpreter tree."""
        return self.runtime_copies_root / role

    def runtime_copy_python(self, role: str) -> Path:
        """The interpreter Phase C must launch -- inside the protected tree.

        ``Scripts/python.exe`` for a venv-shaped tree; the probe that builds the tree
        records which layout it produced, and this is the venv-shaped answer.
        """
        return self.runtime_copy(role) / "Scripts" / "python.exe"

    def runtime_copy_map(self) -> Mapping[str, Path]:
        """Every role's protected interpreter tree, for per-role expansion."""
        return {role: self.runtime_copy(role) for role in RESTRICTED_ROLES}

    def runtime_closure_record(self, role: str) -> Path:
        """Where the role's verified closure and pins are recorded."""
        return self.runtime_copy(role) / "protected-runtime.json"

    @property
    def role_temp_dirs(self) -> Mapping[str, Path]:
        """Per-role TMPDIR, expanded the same way ``runtime_root`` is."""
        return {role: self.role_temp_dir(role) for role in RESTRICTED_ROLES}

    def all_protected_copies(self) -> tuple[Path, ...]:
        """Every object this deployment provisions as a NEW protected copy.

        None of these is an in-place edit of an existing resource: each is created under
        the private ops root, so it inherits a DACL with no broad-group write allowance.
        """
        return (
            self.runtime_live_root,
            *(self.role_temp_dir(role) for role in RESTRICTED_ROLES),
            self.runtime_copies_root,
            *(self.runtime_copy(role) for role in RESTRICTED_ROLES),
            self.source_checkout,
            self.deployment_db_dir,
        )

    def staged_bundle(self, bundle_name: str) -> Path:
        return self.staged_root / bundle_name

    # --- convenience ------------------------------------------------------ #
    def all_phase_a_directories(self) -> tuple[Path, ...]:
        return (
            self.ops_root,
            self.staging_root,
            *self.role_staging_root.values(),
            self.probe_root,
            self.staged_root,
            self.document_root,
            self.launcher_root,
            self.secrets_root,
            self.run_root,
            self.logs_root,
            *self.runtime_root.values(),
        )


# --------------------------------------------------------------------------- #
# The access matrix -- ONE table, consumed by provisioning and by verification
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class Resource:
    """One object, the modes each restricted role must hold on it, and why.

    ``modes`` maps role -> mode. A role absent from the map holds ``NO_ACCESS``, which is
    stated rather than implied: an omission that defaults to "no access" is fine, but an
    omission that defaults to "no access" while a reader assumes "not checked" is how the
    original-bundle contradiction survived review.
    """

    name: str
    path_key: str
    modes: Mapping[str, str]
    note: str
    kind: str = "directory"  # directory | file
    provisioning: str = ""
    #: True when the object does not exist until a later phase, so Phase A's manifest
    #: marks it DEFERRED rather than requiring it.
    later_phase: bool = False


def _matrix() -> tuple[Resource, ...]:
    """The canonical access matrix for one deployment.

    Every row cites the consumer that needs it. A row with no consumer is a row nobody
    can justify, and a consumer with no row is an object nobody verified.
    """
    return (
        # ---- original materials: DENIED, and not modified ------------------ #
        Resource(
            name="original_bundle_root",
            path_key="original_bundle_root",
            modes={
                "backend": NO_ACCESS,
                "ocr": NO_ACCESS,
                "worker": NO_ACCESS,
                "dashboard": NO_ACCESS,
            },
            note=(
                "The OWNER's accepted artifact. Every restricted role is denied. The "
                "worker authenticates a COPY via the deployment attestation, never these "
                "bytes, and this deployment must not change their ACLs. This row is what "
                "the previous Phase A contradicted when its probe read this directory."
            ),
            provisioning="none (read-only source; existing ACLs preserved)",
        ),
        Resource(
            name="hmac_key_dir",
            path_key="hmac_key_dir",
            modes={
                "backend": NO_ACCESS,
                "ocr": NO_ACCESS,
                "worker": NO_ACCESS,
                "dashboard": NO_ACCESS,
            },
            note=(
                "The original HMAC signing key. Read on it IS signing capability, so no "
                "restricted role may hold it. The custodian (owner) reads it in exactly "
                "one decision: attest."
            ),
            provisioning="none (owner custody; unchanged)",
        ),
        Resource(
            name="hmac_key_file",
            path_key="hmac_key_file",
            modes={
                "backend": NO_ACCESS,
                "ocr": NO_ACCESS,
                "worker": NO_ACCESS,
                "dashboard": NO_ACCESS,
            },
            note=(
                "Checked separately from its directory: a directory that denies read does "
                "not imply its children do, and a single inherited grant on the file would "
                "defeat the directory."
            ),
            kind="file",
            provisioning="none (owner custody; unchanged)",
        ),
        # ---- the disposable probe ------------------------------------------ #
        Resource(
            name="probe_root",
            path_key="probe_root",
            modes={
                "worker": READ_ONLY,
                "backend": NO_ACCESS,
                "ocr": NO_ACCESS,
                "dashboard": NO_ACCESS,
            },
            note=(
                "The DISPOSABLE resource the effective-access probe exercises. It exists "
                "so the read grant and the write denial can both be demonstrated without "
                "pointing the probe at the owner's artifact. Populated in Phase A from a "
                "disposable source and removable afterwards."
            ),
            provisioning="created in Phase A; worker RX, no write",
        ),
        # ---- code, launchers, interpreters -------------------------------- #
        Resource(
            name="code_root",
            path_key="code_root",
            modes={role: PROTECTED_EXECUTABLE for role in RESTRICTED_ROLES},
            note=(
                "The reviewed checkout, as a DEPLOYMENT-OWNED COPY. Every restricted role "
                "executes it and none may modify it -- a role that can write the code it "
                "runs is not restricted. F02: the copy exists because the owner's clone "
                "sits under a parent whose inherited ACEs this deployment must not "
                "rewrite. A copy made into the private ops root inherits a DACL with no "
                "broad-group write allowance, so PROTECTED_EXECUTABLE is achievable "
                "without touching the original tree."
            ),
            provisioning=(
                "copied from the reviewed commit into <ops>/code in Phase A; the original "
                "checkout's ACLs are NOT modified"
            ),
        ),
        Resource(
            name="launcher_root",
            path_key="launcher_root",
            modes={role: PROTECTED_EXECUTABLE for role in ("backend", "ocr", "worker")},
            note=(
                "The generated launchers. They are EXECUTABLE by the roles that run them "
                "and mutable by nobody but the custodian. They are deliberately NOT "
                "owner-only: a launcher the worker cannot execute cannot start the worker, "
                "and requiring both would be unsatisfiable."
            ),
            provisioning="created in Phase A; owner FULL, roles RX",
        ),
        # ---- per-role writable runtime ------------------------------------- #
        Resource(
            name="runtime_dirs",
            path_key="runtime_dirs",
            modes={role: READ_WRITE for role in RESTRICTED_ROLES},
            note=(
                "Each role writes its OWN temp and logs, and is denied every other role's. "
                "A role that can write another's runtime can plant a file the other trusts."
            ),
            provisioning="created in Phase A, one per role; owner FULL + that role RW",
        ),
        # ---- documents ----------------------------------------------------- #
        Resource(
            name="document_root",
            path_key="document_root",
            modes={
                "backend": READ_WRITE,
                "ocr": READ_ONLY,
                "worker": NO_ACCESS,
                "dashboard": NO_ACCESS,
            },
            note=(
                "OCR opens this storage READ-ONLY: the reviewed OCR worker scans a document "
                "and returns text, and never writes into the store it read. The previous "
                "verifier required READ_WRITE here, which the reviewed worker does not need "
                "and should not have. The worker holds nothing: document content is not an "
                "educational artifact."
            ),
            provisioning="created in Phase A; backend RW, ocr RX",
        ),
        # ---- the database and its sidecars --------------------------------- #
        Resource(
            name="database_path",
            path_key="database_path",
            modes={
                "backend": READ_WRITE,
                "worker": READ_WRITE,
                "ocr": NO_ACCESS,
                "dashboard": NO_ACCESS,
            },
            note=(
                "The backend owns the database; the educational worker is an existing, "
                "accepted TRUSTED completion writer and this record states that grant "
                "rather than claiming it away. OCR and the dashboard reach it only "
                "through the API."
            ),
            kind="file",
            provisioning=(
                "COPIED byte-for-byte from the owner's prepared database into the "
                "deployment database directory in Phase A. The original file at its "
                "owner path is never written, moved, migrated or activated; the copy's "
                "SHA256 is compared to the original's so 'unchanged' is measured."
            ),
        ),
        Resource(
            name="sqlite_dir",
            path_key="sqlite_dir",
            modes={
                "backend": READ_WRITE,
                "worker": READ_WRITE,
                "ocr": NO_ACCESS,
                "dashboard": NO_ACCESS,
            },
            note=(
                "SQLite creates -wal/-shm/-journal beside the database with names unknown "
                "in advance, so the DIRECTORY carries the requirement. A role with write "
                "on the file but not the directory cannot commit."
            ),
            provisioning=(
                "created in Phase A inside the private ops root, so the sidecars SQLite "
                "creates there are covered by a DACL this deployment owns"
            ),
        ),
        # ---- F02: per-role temporary directories --------------------------- #
        # ---- R2C item 2: the EXECUTABLE runtime trees ----------------------- #
        Resource(
            name="runtime_copies",
            path_key="runtime_copies",
            modes={role: PROTECTED_EXECUTABLE for role in RESTRICTED_ROLES},
            note=(
                "The protected interpreter trees the roles actually launch. EXECUTE and "
                "read for the owning role, mutation for nobody -- a role that can write "
                "the interpreter it runs can change what it executes. Deliberately a "
                "different object from ``runtime_dirs``, which is the WRITABLE directory: "
                "one directory cannot be both, and treating it as interchangeable is how "
                "the copies ended up with no ACEs while the layout check passed."
            ),
            provisioning=(
                "built in Phase A by probes/build_protected_runtime.py and verified by "
                "executing the destination interpreter; ACLed PROTECTED_EXECUTABLE"
            ),
        ),
        Resource(
            name="role_temp_dirs",
            path_key="role_temp_dirs",
            modes={role: READ_WRITE for role in RESTRICTED_ROLES},
            note=(
                "'Its runtime is protected' is decorative if the process still writes "
                "TEMP to a machine-wide directory: a role that can create files in a "
                "shared temp can plant one another role trusts. Each role therefore gets "
                "its own temp under its protected runtime, and Phase A/C point TEMP and "
                "TMP at it."
            ),
            provisioning="created in Phase A, one per role; owner FULL + that role RW",
        ),
        # ---- Phase B objects ----------------------------------------------- #
        Resource(
            name="staged_root",
            path_key="staged_root",
            modes={
                "worker": READ_ONLY,
                "backend": NO_ACCESS,
                "ocr": NO_ACCESS,
                "dashboard": NO_ACCESS,
            },
            note=(
                "The staged copy of the attested artifact. The worker reads it and may not "
                "mutate or replace it -- mutation authority over the bytes it verifies is "
                "the same as the ability to defeat verification."
            ),
            later_phase=True,
            provisioning="created empty in Phase A; sealed by Phase B stage",
        ),
        Resource(
            name="anchor_path",
            path_key="anchor_path",
            modes={
                "worker": READ_ONLY,
                "backend": NO_ACCESS,
                "ocr": NO_ACCESS,
                "dashboard": NO_ACCESS,
            },
            note=(
                "A PUBLIC key: the worker must read its own authority or it cannot verify "
                "anything. Not private, read-only, and only the worker reads it."
            ),
            kind="file",
            later_phase=True,
            provisioning="rendered by Phase B key anchor",
        ),
        Resource(
            name="deployment_key_dir",
            path_key="deployment_key_dir",
            modes={role: NO_ACCESS for role in RESTRICTED_ROLES},
            note=(
                "The deployment PRIVATE signing key. Read is signing capability, so no "
                "restricted role may hold any right here, including the worker that the "
                "corresponding public anchor is readable by."
            ),
            later_phase=True,
            provisioning="created by Phase B key init",
        ),
        Resource(
            name="worker_token",
            path_key="worker_token",
            modes={
                "worker": READ_ONLY,
                "backend": READ_ONLY,
                "ocr": NO_ACCESS,
                "dashboard": NO_ACCESS,
            },
            note=(
                "The shared 64-hex worker token the backend presents and the worker "
                "accepts. A file, read-only to the two holders; never an environment "
                "value in a report and never a command-line argument."
            ),
            kind="file",
            provisioning="created in Phase A; owner FULL + readers RX",
        ),
    )


ACCESS_MATRIX: tuple[Resource, ...] = _matrix()


def resource(name: str) -> Resource:
    for entry in ACCESS_MATRIX:
        if entry.name == name:
            return entry
    raise KeyError(f"no such resource in the contract: {name}")


def mode_for(resource_name: str, role: str) -> str:
    """The required mode. A role not named in a row holds NO_ACCESS, stated explicitly."""
    return resource(resource_name).modes.get(role, NO_ACCESS)


def expected_layout_cells(layout: Layout) -> list[tuple[str, str, str, str]]:
    """(resource, role, path, mode) for every cell the contract requires.

    This is the list ``verify_role_layout.py`` checks and the list
    ``phase-a-prepare.ps1`` provisions. Deriving both from here is what makes the two
    sides incapable of contradicting each other.
    """
    cells: list[tuple[str, str, str, str]] = []
    resolution = _resolver(layout)
    for entry in ACCESS_MATRIX:
        path = resolution(entry)
        if path is None:
            continue
        for role in RESTRICTED_ROLES:
            cells.append((entry.name, role, str(path), mode_for(entry.name, role)))
    cells.extend(runtime_cells(layout))
    cells.extend(temp_cells(layout))
    cells.extend(runtime_copy_cells(layout))
    return cells


def _resolver(layout: Layout) -> Callable[[Resource], Path | None]:
    def resolve(entry: Resource) -> Path | None:
        if entry.name in ("runtime_dirs", "role_temp_dirs", "runtime_copies"):
            return None  # expanded per role by the caller
        if entry.name == "code_root":
            # The protected COPY, not layout.repo_root: the owner's clone keeps its
            # own ACLs and is not what a restricted role executes.
            return layout.source_checkout
        if entry.name == "database_path":
            # The deployment's COPY. The row describes what the DEPLOYMENT opens; the
            # owner's prepared database keeps its own ACLs and is never modified.
            return layout.deployment_database
        value = getattr(layout, entry.path_key, None)
        return Path(value) if value is not None else None

    return resolve


def runtime_copy_cells(layout: Layout) -> list[tuple[str, str, str, str]]:
    """Per-role executable trees: the owner reads/executes, every other role is denied."""
    cells = []
    for owner, path in layout.runtime_copy_map().items():
        for role in RESTRICTED_ROLES:
            mode = PROTECTED_EXECUTABLE if role == owner else NO_ACCESS
            cells.append((f"runtime_copies.{owner}", role, str(path), mode))
    return cells


def temp_cells(layout: Layout) -> list[tuple[str, str, str, str]]:
    """Per-role temp directories: each role RW on its own, NO_ACCESS on the others."""
    cells = []
    for owner, path in layout.role_temp_dirs.items():
        for role in RESTRICTED_ROLES:
            mode = READ_WRITE if role == owner else NO_ACCESS
            cells.append((f"role_temp_dirs.{owner}", role, str(path), mode))
    return cells


def runtime_cells(layout: Layout) -> list[tuple[str, str, str, str]]:
    """Per-role runtime directories: each role RW on its own, NO_ACCESS on the others."""
    cells = []
    for owner, path in layout.runtime_root.items():
        for role in RESTRICTED_ROLES:
            mode = READ_WRITE if role == owner else NO_ACCESS
            cells.append((f"runtime_dirs.{owner}", role, str(path), mode))
    return cells


# --------------------------------------------------------------------------- #
# The execution-readiness record -- the Phase B -> Phase C interface
# --------------------------------------------------------------------------- #

READINESS_KIND = "execution_readiness"
PREPARATION_KIND = "preparation_verdict"

#: Every key Phase C requires in a readiness record. Phase C refuses a record missing any
#: of them, so a field that Phase C needs cannot be absent from what Phase B writes.
READINESS_REQUIRED_KEYS: tuple[str, ...] = (
    "record_kind",
    "phase",
    "deployment_id",
    "reviewed_commit_sha",
    "reviewed_tree_sha",
    "preparation_verdict",
    "deployment_key_id",
    "producer_key_id",
    "anchor_path",
    "attestation_path",
    "staging_root",
    "staged_root",
    "bundle_name",
    "custodian_sid",
    "worker_account",
    "worker_sid",
    "asserts_authorization",
    "issued_at_utc",
)

#: Keys whose value is a path. Phase C resolves consumed paths from these strings
#: verbatim, which is the point: it must not reconstruct a path from a root it derives.
READINESS_PATH_KEYS: tuple[str, ...] = (
    "anchor_path",
    "attestation_path",
    "staging_root",
    "staged_root",
    "preparation_verdict",
    # R2B item 3: the resources Phase A provisioned. Phase C launches THESE, so they are
    # named in the record rather than re-derived from a root.
    "protected_source",
    "backend_python",
    "ocr_python",
    "worker_python",
    "operational_database",
    "launcher_root",
    "worker_token",
    "deployment_key_dir",
    # R2C item 3: Phase C points each role's TEMP/TMP at the recorded directory, so the
    # record must carry them. Inventing `run\<role>-temp` meant launching with a path no
    # phase had created or permissioned.
    "role_temp_dirs",
    "runtime_root",
    # R2C-2: the Git the restricted roles must be able to invoke. Phase A resolves it as
    # the owner -- the roles' sanitized PATH cannot see Git -- and Phase C hands it on.
    # Named in the record because it is a RESOURCE the launch depends on, not a detail of
    # how a command happens to be spelled.
    "git_executable",
    "git_directory",
)

#: R2B item 3: every key the preparation verdict must carry as the single authoritative
#: operational-resource record. Phase A produces them; Phase B and Phase C consume and
#: validate them. A resource that exists but is not in this list is a resource the later
#: phases will silently reconstruct, which is the defect.
PREPARATION_RESOURCE_KEYS: tuple[str, ...] = (
    "protected_source",
    "protected_source_head",
    "protected_source_tree",
    "backend_python",
    "ocr_python",
    "worker_python",
    "operational_database",
    "preserved_source_database",
    "role_temp_dirs",
    "launcher_root",
    "staging_root",
    "staged_root",
    "worker_token",
    "deployment_key_dir",
    "anchor_path",
    "attestation_path",
)

#: The subset of the above that must exist on disk BY THE END OF PHASE A. The rest belong
#: to Phase B, and requiring them here is the cycle the earlier revisions fixed.
PREPARATION_RESOURCE_PRESENT_IN_A: tuple[str, ...] = (
    "protected_source",
    "backend_python",
    "ocr_python",
    "worker_python",
    "operational_database",
    "role_temp_dirs",
    "launcher_root",
    "staging_root",
    "staged_root",
    "worker_token",
)


def preparation_resource_gaps(document: Mapping[str, Any]) -> list[str]:
    """Keys absent from a candidate preparation verdict."""
    return [key for key in PREPARATION_RESOURCE_KEYS if key not in document]


def protected_source_gaps(
    document: Mapping[str, Any], *, expected_head: str, expected_tree: str
) -> list[str]:
    """Why a recorded protected source is not the reviewed revision.

    Returned as reasons rather than a boolean, because "the source is wrong" is not
    actionable and "the source is at <sha>, not <sha>" is.
    """
    gaps: list[str] = []
    if document.get("head") != expected_head:
        gaps.append(f"head={document.get('head')} not {expected_head}")
    if document.get("tree") != expected_tree:
        gaps.append(f"tree={document.get('tree')} not {expected_tree}")
    if document.get("clean") is not True:
        gaps.append("working tree is not clean")
    if not document.get("source_checkout"):
        gaps.append("no source_checkout")
    return gaps


def readiness_gaps(document: Mapping[str, Any]) -> list[str]:
    """Keys absent from a candidate readiness record."""
    return [key for key in READINESS_REQUIRED_KEYS if key not in document]


def worker_environment(layout: Layout, readiness: Mapping[str, Any]) -> dict[str, str]:
    """The environment the restricted worker launcher must receive.

    Built from the readiness record, not from the layout, so Phase C cannot hand the
    worker a path that Phase B did not verify. ``CAI_STAGING_ROOT`` is the value Phase B
    recorded -- the same string the stage command wrote into and the custody verifier
    read -- rather than a re-derivation that could differ by one directory level.
    """
    return {
        "CAI_ROOT": str(layout.repo_root),
        "CAI_ATTESTATION_PATH": str(readiness["attestation_path"]),
        "CAI_TRUST_ANCHOR_PATH": str(readiness["anchor_path"]),
        "CAI_STAGING_ROOT": str(readiness["staging_root"]),
        "CAI_STAGED_ROOT": str(readiness["staged_root"]),
        "CAI_BUNDLE_NAME": str(readiness["bundle_name"]),
        "CAI_DEPLOYMENT_ID": str(readiness["deployment_id"]),
        "CAI_DEPLOYMENT_KEY_ID": str(readiness["deployment_key_id"]),
        "CAI_PRODUCER_KEY_ID": str(readiness["producer_key_id"]),
        "CAI_CUSTODIAN_SID": str(readiness["custodian_sid"]),
        "CARDIOASSIST_DATABASE_URL": str(readiness.get("database_url", "")),
        "CAI_TOKEN_PATH": str(layout.worker_token),
        "CAI_WORKER_PORT": str(readiness.get("worker_port", "")),
        "TEMP": str(layout.runtime_root["worker"]),
        "TMP": str(layout.runtime_root["worker"]),
    }


# --------------------------------------------------------------------------- #
# The generated launcher must satisfy the actual function signature
# --------------------------------------------------------------------------- #


#: Arguments that are satisfied by the launcher itself rather than by the environment,
#: with the constructor the launcher must use. Anything not listed here must come from
#: the environment, and a required argument missing from BOTH is the defect F03 found.
LAUNCHER_SUPPLIED_ARGUMENTS = {
    "database": "Database(...)",
    "clock": "Clock()",
    "repo_root": "ROOT",
    "bundle_name": "CAI_BUNDLE_NAME",
}

#: Parameter name -> the environment variable the generated launcher reads it from.
LAUNCHER_ENVIRONMENT = {
    "attestation_path": "CAI_ATTESTATION_PATH",
    "trust_anchor_path": "CAI_TRUST_ANCHOR_PATH",
    "staging_root": "CAI_STAGING_ROOT",
    "deployment_id": "CAI_DEPLOYMENT_ID",
    "expected_deployment_key_id": "CAI_DEPLOYMENT_KEY_ID",
    "expected_producer_key_id": "CAI_PRODUCER_KEY_ID",
    "custodian_sid": "CAI_CUSTODIAN_SID",
}


def restricted_context_parameters() -> tuple[tuple[str, ...], tuple[str, ...]]:
    """(required, optional) parameter names of the real restricted context builder.

    Read from the function rather than restated, so this contract cannot drift from the
    implementation. Imported lazily because it pulls in the worker module.
    """
    from term1_ai_worker.d4r1_educational_worker import restricted_admitted_context

    signature = inspect.signature(restricted_admitted_context)
    required, optional = [], []
    for name, parameter in signature.parameters.items():
        if parameter.kind in (
            inspect.Parameter.VAR_POSITIONAL,
            inspect.Parameter.VAR_KEYWORD,
        ):
            continue
        if parameter.default is inspect.Parameter.empty:
            required.append(name)
        else:
            optional.append(name)
    return tuple(required), tuple(optional)


def _launcher_ast(launcher_source: str):
    """Parse the generated launcher.

    AST, not substring. The first version of these checks searched the raw source and
    reported ``read_existing_local_signing_key`` as present because the launcher's
    DOCSTRING says, in words, that it is absent. A checker that cannot tell a comment from
    a call is not checking anything -- it is checking whether someone wrote the word down.
    Parsing gives the actual call site: which keywords are really passed, which names are
    really referenced.
    """
    import ast

    return ast.parse(launcher_source)


def _launcher_call(tree, function_name: str):
    import ast

    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            target = node.func
            name = (
                target.attr
                if isinstance(target, ast.Attribute)
                else getattr(target, "id", "")
            )
            if name == function_name:
                return node
    return None


def _supplied_keywords(tree, function_name: str) -> set[str]:
    """Keyword names actually passed at the real call site."""

    call = _launcher_call(tree, function_name)
    if call is None:
        return set()
    supplied = {keyword.arg for keyword in call.keywords if keyword.arg}
    # ``context(**mapping)`` would defeat a static check, so it is reported loudly rather
    # than silently treated as supplying everything.
    if any(keyword.arg is None for keyword in call.keywords):
        supplied.add("**kwargs")
    return supplied


def _reference_names(tree) -> set[str]:
    """Every identifier and string constant the code actually references.

    Includes attribute names and string literals because both are how a launcher reaches
    a forbidden resource: ``os.environ["CAI_BUNDLE_DIR"]`` is a string, and
    ``module.read_existing_local_signing_key`` is an attribute.
    """
    import ast

    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            names.add(node.id)
        elif isinstance(node, ast.Attribute):
            names.add(node.attr)
        elif isinstance(node, (ast.ImportFrom, ast.Import)):
            for alias in node.names:
                names.add(alias.name)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            names.add(node.value)
        elif isinstance(node, ast.Subscript):
            # os.environ["CAI_X"]: the key is already a Constant above, but a computed
            # subscript is recorded so a checker can see it happened.
            names.add("subscript")
    return names


def unsupplied_parameters(launcher_source: str) -> list[str]:
    """Required parameters the generated launcher never supplies AT THE CALL SITE.

    The defect this catches: ``restricted_admitted_context`` requires ``custodian_sid``
    keyword-only, and the generated launcher did not pass it. Phase C dutifully set
    ``CAI_CUSTODIAN_SID``, which nothing read. The launcher would have raised
    ``TypeError`` the moment the worker account ran it -- under the restricted account,
    with output going to a log file nobody was watching.
    """
    required, _optional = restricted_context_parameters()
    tree = _launcher_ast(launcher_source)
    supplied = _supplied_keywords(tree, "restricted_admitted_context")
    if "**kwargs" in supplied:
        return [
            "restricted_admitted_context is called with **kwargs, so no parameter can be checked"
        ]
    missing: list[str] = []
    for name in required:
        if name in LAUNCHER_SUPPLIED_ARGUMENTS:
            continue
        if name not in supplied:
            missing.append(name)
            continue
        # Named at the call site: the value behind it must be read from somewhere real.
        variable = LAUNCHER_ENVIRONMENT.get(name)
        if variable and variable not in _reference_names(tree):
            missing.append(f"{name} (passed, but it never reads {variable})")
    return missing


def launcher_environment_agreement(
    launcher_source: str, environment: Mapping[str, str]
) -> list[str]:
    """Environment names the launcher requires that Phase C would not have supplied."""
    tree = _launcher_ast(launcher_source)
    referenced = _reference_names(tree)
    return sorted(
        name
        for name in LAUNCHER_ENVIRONMENT.values()
        if name in referenced and name not in environment
    )


def forbidden_in_restricted_launcher(launcher_source: str) -> list[str]:
    """Names the restricted launcher must not REFERENCE, as code.

    The restricted path exists to make "no HMAC key" durable. A launcher that imports the
    key reader, or that names the bundle directory directly instead of locating it through
    the attestation, reopens the door the design closed. Prose about their absence is
    fine and is not reported.
    """
    forbidden = (
        "read_existing_local_signing_key",
        "CAI_HMAC_KEY_PATH",
        "CARDIOASSIST_LOCAL_HMAC_KEY_PATH",
        "CAI_BUNDLE_DIR",
        "local_bundle_hmac_v1.key",
    )
    referenced = _reference_names(_launcher_ast(launcher_source))
    return [name for name in forbidden if name in referenced]


# --------------------------------------------------------------------------- #
# Worker readiness: the listener belongs to the one-shot CHILD
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class ListenerClaim:
    """What a claimed-ready worker listener must actually be.

    Phase C previously compared the listener's PID against the SUPERVISOR's PID. The
    supervisor never listens: ``worker_supervisor.py`` spawns ``run_worker.py`` as a
    child and only drains its stdout. So the comparison could never succeed, and a
    pre-existing listener on the port was refused for the wrong reason while a genuine
    child was refused as well.
    """

    port: int
    supervisor_pid: int
    listener_pid: int
    listener_sid: str
    supervisor_sid: str
    worker_sid: str

    def defects(self) -> list[str]:
        """Why this claim is not readiness. Empty tuple means it is."""
        reasons: list[str] = []
        if self.listener_pid in (0, self.supervisor_pid):
            reasons.append(
                f"listener_is_not_a_child: listener_pid={self.listener_pid} "
                f"supervisor_pid={self.supervisor_pid}"
            )
        if self.listener_sid != self.worker_sid:
            reasons.append(
                f"listener_sid_is_not_the_worker: listener_sid={self.listener_sid} "
                f"worker_sid={self.worker_sid}"
            )
        if self.supervisor_sid != self.worker_sid:
            reasons.append(
                f"supervisor_sid_is_not_the_worker: supervisor_sid={self.supervisor_sid} "
                f"worker_sid={self.worker_sid}"
            )
        return reasons

    def ok(self) -> bool:
        return not self.defects()


@dataclass(frozen=True)
class ChildClosure:
    """The supervisor's observed child generation for one-shot execution.

    The worker is ONE-SHOT: it exits after a single execution and the supervisor starts a
    new child on the same port. Readiness therefore cannot be "this PID is the listener"
    for the deployment's whole life -- it must be "the CURRENT child of THIS supervisor
    owns the listener", which stays true as children are replaced.
    """

    supervisor_pid: int
    child_pids: tuple[int, ...] = ()
    #: Set once the supervisor has been seen to serve and replace at least one child.
    replacement_observed: bool = False

    def contains(self, pid: int) -> bool:
        return pid in self.child_pids

    def readiness(
        self,
        port: int,
        listener_pid: int,
        listener_sid: str,
        supervisor_sid: str,
        worker_sid: str,
    ) -> ListenerClaim:
        return ListenerClaim(
            port=port,
            supervisor_pid=self.supervisor_pid,
            listener_pid=listener_pid,
            listener_sid=listener_sid,
            supervisor_sid=supervisor_sid,
            worker_sid=worker_sid,
        )


def readiness_defects(
    supervisor_pid: int,
    listener_pid: int,
    listener_sid: str,
    supervisor_sid: str,
    worker_sid: str,
    child_pids: Iterable[int],
) -> list[str]:
    """The readiness rule, in one place, so Phase C and its tests agree.

    All of the following must hold:
      1. a listener exists (no listener means no readiness -- not "probably fine");
      2. the listener is NOT the supervisor, because the supervisor never listens;
      3. the listener is a CHILD of that supervisor;
      4. the listener's SID equals the independently resolved worker SID;
      5. the supervisor's own SID is the worker SID.
    """
    reasons: list[str] = []
    children = set(child_pids)
    if listener_pid <= 0:
        reasons.append("no_listener: a role that never bound the port is not ready")
        return reasons
    if listener_pid == supervisor_pid:
        reasons.append(
            "listener_is_the_supervisor: the supervisor spawns the worker and never "
            "binds the port itself"
        )
    if children and listener_pid not in children:
        reasons.append(
            f"listener_is_not_a_child_of_the_supervisor: listener_pid={listener_pid} "
            f"children={sorted(children)}"
        )
    if listener_sid != worker_sid:
        reasons.append(
            f"listener_sid_is_not_the_worker: {listener_sid} != {worker_sid}"
        )
    if supervisor_sid != worker_sid:
        reasons.append(
            f"supervisor_sid_is_not_the_worker: {supervisor_sid} != {worker_sid}"
        )
    return reasons


# --------------------------------------------------------------------------- #
# Phase parameter contracts
# --------------------------------------------------------------------------- #
#
# The previous revision's owner-entry script printed a Phase A command containing
# ``-OpsRoot``, which Phase A does not accept, while omitting six mandatory arguments. It
# was never executed, so the mismatch was invisible: a printed command is not a checked
# command.
#
# The parameter list therefore lives here, once, and two things consume it:
#   * the test that compares it against the real ``param()`` block of each script;
#   * ``owner-entry.ps1``, by refusing to print a command that is missing a mandatory
#     parameter -- it asks this module rather than formatting a string from memory.


@dataclass(frozen=True)
class ScriptContract:
    """The actual calling contract of one phase script."""

    script: str
    purpose: str
    #: name -> why it is needed. Order is the order a person should meet them.
    mandatory: tuple[tuple[str, str], ...]
    optional: tuple[tuple[str, str], ...] = ()
    privilege: str = "ELEVATED"

    def parameter_names(self) -> tuple[str, ...]:
        return tuple(name for name, _ in self.mandatory + self.optional)


PHASE_A_CONTRACT = ScriptContract(
    script="phase-a-prepare.ps1",
    purpose=(
        "establish the deployment directories, their access matrix and the disposable "
        "probe resource; authorize NOTHING"
    ),
    mandatory=(
        ("RepoRoot", "the reviewed candidate checkout"),
        ("WorkRoot", "the owner's work root, outside the R2 checkout"),
        ("PreparedDatabase", "the preserved accepted database; never recreated"),
        (
            "ExpectedDatabaseSha256",
            "the approved SHA256 of the prepared database; PRISTINE IS MANDATORY",
        ),
        ("ApprovedCommit", "the reviewed commit SHA"),
        ("ApprovedTree", "the reviewed tree SHA"),
        ("BackendPython", "the backend interpreter"),
        ("OcrPython", "the OCR interpreter"),
        ("WorkerPython", "the protected scientific worker interpreter"),
        ("BundleRoot", "the ORIGINAL owner-private artifact (read-only source)"),
        ("HmacKeyDir", "the ORIGINAL HMAC key's directory"),
        ("Tesseract", "the native Tesseract executable the OCR role runs"),
    ),
    optional=(
        ("HmacKeyFile", "the ORIGINAL HMAC key file, so its own ACE is checked too"),
        ("BackendAccount", r"e.g. .\cai-backend"),
        ("OcrAccount", r"e.g. .\cai-ocr"),
        ("WorkerAccount", r"e.g. .\cai-a1-stage-worker"),
        ("DashboardAccount", "optional fourth identity; absent is not a blocker"),
        (
            "DashboardPython",
            "optional fourth interpreter; absent with the account, not a blocker",
        ),
        ("PreparedStageApplied", "records that the prepared stage was already applied"),
    ),
)

PHASE_B_CONTRACT = ScriptContract(
    script="phase-b-authorize.ps1",
    purpose=(
        "nine separate decisions, each with a phrase the owner types; the only phase "
        "that grants authority"
    ),
    mandatory=(
        ("Decision", "which decision; see the ValidateSet"),
        ("OpsRoot", "the deployment's ops root, created by Phase A"),
        ("RepoRoot", "the reviewed candidate checkout"),
        ("DeploymentId", "the canonical deployment UUID"),
    ),
    optional=(
        ("DatabaseUrl", "the deployment database"),
        ("ApprovedCommit", "the reviewed commit SHA"),
        ("ApprovedTree", "the reviewed tree SHA"),
        ("BackendPython", "the backend interpreter"),
        ("AssessmentId", "status and patient-b decisions"),
        ("RevokeKind", "which grant to revoke"),
        ("BundleRoot", "the ORIGINAL artifact, read once by attest"),
        ("HmacKeyPath", "the ORIGINAL key, read once by attest; never by a role"),
        ("TrustedLocalRoot", "attest"),
        ("AdmissionPath", "attest"),
        ("KeyDir", "deployment signing key directory"),
        ("AnchorPath", "the public trust anchor"),
        ("AttestationPath", "the attestation the stage consumes"),
        ("PinnedBy", "who independently pinned the public key"),
        ("DeploymentKeyId", "the public deployment key id"),
        ("ProducerKeyId", "the pinned producer HMAC key id"),
        ("WorkerAccount", "the restricted worker identity"),
        ("WorkerSid", "the worker's SID, verified not derived"),
        ("WorkerPort", "the port readiness is claimed for"),
        ("Replace", "deliberate replacement of an existing artifact"),
    ),
    # No phrase parameter: a confirmation phrase is TYPED by the owner at the prompt and
    # is never supplied to a script. A parameter would make it embeddable, which is the
    # one thing every phase is forbidden to allow.
)

PHASE_C_CONTRACT = ScriptContract(
    script="phase-c-launch.ps1",
    purpose=(
        "start one role under its restricted identity, bound to the readiness record; "
        "refuses without it"
    ),
    mandatory=(
        ("Role", "backend | ocr | worker | dashboard | stop"),
        ("OpsRoot", "the deployment's ops root, which holds the readiness record"),
        ("RepoRoot", "the reviewed candidate checkout"),
    ),
    optional=(
        ("ApprovedCommit", "checked against the readiness record"),
        ("ApprovedTree", "checked against the readiness record"),
        ("DeploymentId", "checked against the readiness record"),
        ("BackendPython", "needed by backend and worker"),
        ("OcrPython", "needed by ocr"),
        ("WorkerPython", "needed by worker"),
        ("BackendAccount", "needed by backend"),
        ("OcrAccount", "needed by ocr"),
        ("WorkerAccount", "needed by worker"),
        ("DatabaseUrl", "needed by backend and worker"),
        ("BackendPort", "the API port"),
        ("DashboardPort", "the dashboard port"),
        ("EducationalWorkerPort", "the port worker readiness is claimed for"),
        ("OcrWorkerPort", "the OCR port"),
        ("DashboardPython", "the dashboard interpreter, when a fourth role is used"),
        ("BundleRoot", "the OWNER path's bundle; unused by the restricted launch"),
        ("DeploymentKeyId", "the public deployment key id"),
        ("ProducerKeyId", "the pinned producer HMAC key id"),
        (
            "RestrictedWorker",
            "use the attested restricted launcher rather than the owner path",
        ),
        ("DashboardAccount", "optional fourth identity; absent is not a blocker"),
        ("AllowOwnerDashboard", "explicit choice when no fourth identity exists"),
    ),
)


def phase_contract(script: str) -> ScriptContract:
    for entry in (PHASE_A_CONTRACT, PHASE_B_CONTRACT, PHASE_C_CONTRACT):
        if entry.script == script:
            return entry
    raise KeyError(script)


def command_gaps(
    contract: ScriptContract, supplied: Iterable[str]
) -> tuple[list[str], list[str]]:
    """(missing mandatory, unknown) parameter names for a proposed command.

    ``unknown`` is the class of defect that made the previous first command
    unrunnable: ``-OpsRoot`` was printed for a script that does not declare it, and
    PowerShell rejects an unknown parameter before the script body runs.
    """
    provided = set(supplied)
    known = set(contract.parameter_names())
    missing = [name for name, _ in contract.mandatory if name not in provided]
    unknown = sorted(provided - known)
    return missing, unknown


# --------------------------------------------------------------------------- #
# CLI: the ONE place a layout is derived, for PowerShell to consume
# --------------------------------------------------------------------------- #
#
# ``phase-a-prepare.ps1`` cannot import Python, so it asks this module for the layout as
# JSON rather than computing paths itself. That is the whole point: a path computed in the
# phase script would be a second opinion about the layout, and a second opinion is what
# produced the staged-root defect.


def layout_document(layout: Layout) -> dict[str, Any]:
    """The canonical layout as JSON-serialisable facts."""
    return {
        "ops_root": str(layout.ops_root),
        "repo_root": str(layout.repo_root),
        "staging_root": str(layout.staging_root),
        "role_staging_root": {
            role: str(path) for role, path in layout.role_staging_root.items()
        },
        "probe_root": str(layout.probe_root),
        "staged_root": str(layout.staged_root),
        "document_root": str(layout.document_root),
        "launcher_root": str(layout.launcher_root),
        "restricted_worker_launcher": str(layout.restricted_worker_launcher),
        "owner_worker_launcher": str(layout.owner_worker_launcher),
        "runtime_root": {role: str(path) for role, path in layout.runtime_root.items()},
        "secrets_root": str(layout.secrets_root),
        "worker_token": str(layout.worker_token),
        "run_root": str(layout.run_root),
        "logs_root": str(layout.logs_root),
        "preparation_verdict": str(layout.preparation_verdict),
        "layout_verdict": str(layout.layout_verdict),
        "deployment_key_dir": str(layout.deployment_key_dir),
        "attestation": str(layout.attestation),
        "anchor": str(layout.anchor),
        "admission": str(layout.admission),
        "readiness_record": str(layout.readiness_record),
        "sqlite_dir": str(layout.sqlite_dir),
        # R2B: the objects the later phases must CONSUME rather than reconstruct.
        "source_checkout": str(layout.source_checkout),
        "source_origin": str(layout.source_origin),
        "source_revision_record": str(layout.source_revision_record()),
        "deployment_database": str(layout.deployment_database),
        "deployment_db_dir": str(layout.deployment_db_dir),
        "role_temp_dirs": {
            role: str(path) for role, path in layout.role_temp_dirs.items()
        },
        "runtime_copies_root": str(layout.runtime_copies_root),
        "runtime_copies": {
            role: str(layout.runtime_copy(role)) for role in RESTRICTED_ROLES
        },
        "runtime_copy_python": {
            role: str(layout.runtime_copy_python(role)) for role in RESTRICTED_ROLES
        },
    }


def _main(argv: list[str]) -> int:
    import argparse
    import json

    parser = argparse.ArgumentParser(
        description="the deployment contract, for PowerShell"
    )
    parser.add_argument(
        "--print-layout", action="store_true", help="emit the canonical layout as JSON"
    )
    parser.add_argument("--ops-root", required=True)
    parser.add_argument("--repo-root", required=True)
    parser.add_argument(
        "--check-launcher",
        default="",
        help="verify a generated launcher satisfies the real signature",
    )
    parser.add_argument(
        "--readiness",
        default="",
        help="verify a readiness record names everything Phase C needs",
    )
    parser.add_argument(
        "--preparation",
        default="",
        help="verify a preparation verdict carries the operational-resource record",
    )
    parser.add_argument(
        "--database-mode",
        default="",
        help=(
            "verify a database against the approved hash in the mode the phase is in: "
            "pristine (before activation) or operational (after authorized activation)"
        ),
    )
    parser.add_argument(
        "--database-sha256",
        default="",
        help="the approved SHA256, with --database-mode",
    )
    parser.add_argument(
        "--database-path", default="", help="the database file, with --database-mode"
    )
    parser.add_argument(
        "--readiness-claim",
        action="store_true",
        help="judge whether an observed listener is the worker's readiness",
    )
    parser.add_argument("--supervisor-pid", type=int, default=0)
    parser.add_argument("--listener-pid", type=int, default=0)
    parser.add_argument("--listener-sid", default="")
    parser.add_argument("--supervisor-sid", default="")
    parser.add_argument("--worker-sid", default="")
    parser.add_argument("--child-pids", default="")
    parser.add_argument(
        "--check-command",
        default="",
        help="verify a proposed invocation against a phase's real parameters",
    )
    parser.add_argument(
        "--supplied",
        default="",
        help="comma-separated parameter names the proposed command passes",
    )
    arguments = parser.parse_args(argv)

    layout = Layout(
        ops_root=Path(arguments.ops_root), repo_root=Path(arguments.repo_root)
    )

    if arguments.print_layout:
        print(json.dumps(layout_document(layout), indent=2))
        return 0

    if arguments.check_launcher:
        source = Path(arguments.check_launcher).read_text(encoding="utf-8")
        missing = unsupplied_parameters(source)
        forbidden = forbidden_in_restricted_launcher(source)
        environment = worker_environment(layout, _placeholder_readiness(layout))
        unagreed = launcher_environment_agreement(source, environment)
        for name in missing:
            print(f"LAUNCHER_MISSING_PARAMETER={name}")
        for name in forbidden:
            print(f"LAUNCHER_FORBIDDEN_REFERENCE={name}")
        for name in unagreed:
            print(f"LAUNCHER_ENVIRONMENT_UNSUPPLIED={name}")
        if missing or forbidden or unagreed:
            print("LAUNCHER_CONTRACT=FAIL")
            return 4
        print("LAUNCHER_CONTRACT=PASS")
        return 0

    if arguments.check_command:
        contract = phase_contract(arguments.check_command)
        supplied = [name for name in arguments.supplied.split(",") if name.strip()]
        missing, unknown = command_gaps(contract, supplied)
        for name in missing:
            print(f"COMMAND_MISSING_MANDATORY={name}")
        for name in unknown:
            print(f"COMMAND_UNKNOWN_PARAMETER={name}")
        if missing or unknown:
            print("COMMAND_CONTRACT=FAIL")
            return 4
        print(
            f"COMMAND_CONTRACT=PASS supplied={len(supplied)} mandatory={len(contract.mandatory)}"
        )
        return 0

    if arguments.readiness_claim:
        children = tuple(
            int(value)
            for value in arguments.child_pids.split(",")
            if value.strip().isdigit()
        )
        defects = readiness_defects(
            supervisor_pid=arguments.supervisor_pid,
            listener_pid=arguments.listener_pid,
            listener_sid=arguments.listener_sid,
            supervisor_sid=arguments.supervisor_sid,
            worker_sid=arguments.worker_sid,
            child_pids=children,
        )
        for defect in defects:
            print(f"LISTENER_DEFECT={defect}")
        if defects:
            print("WORKER_READINESS=FAIL")
            return 4
        print(f"WORKER_LISTENER_OWNER=child_of_{arguments.supervisor_pid}")
        print("WORKER_READINESS=PASS")
        return 0

    if arguments.preparation:
        document = json.loads(Path(arguments.preparation).read_text(encoding="utf-8-sig"))
        gaps = preparation_resource_gaps(document)
        for name in gaps:
            print(f"PREPARATION_MISSING_KEY={name}")
        if document.get("record_kind") != PREPARATION_KIND:
            print(f"PREPARATION_WRONG_KIND={document.get('record_kind')}")
        # The protected source's identity must be the reviewed one, and the record must
        # say so itself: a later phase comparing two working trees is not the same as
        # comparing against a value written when the copy was made.
        recorded = Path(document.get("protected_source_record") or "")
        if recorded.is_file():
            protected = json.loads(recorded.read_text(encoding="utf-8-sig"))
            for reason in protected_source_gaps(
                protected,
                expected_head=str(document.get("protected_source_head") or ""),
                expected_tree=str(document.get("protected_source_tree") or ""),
            ):
                print(f"PROTECTED_SOURCE_PROBLEM={reason}")
        else:
            print(f"PROTECTED_SOURCE_RECORD_MISSING={recorded}")
        if (
            gaps
            or document.get("record_kind") != PREPARATION_KIND
            or not recorded.is_file()
        ):
            print("PREPARATION_CONTRACT=FAIL")
            return 4
        print(
            "PREPARATION_CONTRACT=PASS "
            f"resources={len(PREPARATION_RESOURCE_KEYS)} "
            f"source={document.get('protected_source_head', '')[:12]}"
        )
        return 0

    if arguments.database_mode:
        return _database_mode_check(arguments)

    if arguments.readiness:
        document = json.loads(Path(arguments.readiness).read_text(encoding="utf-8-sig"))
        gaps = readiness_gaps(document)
        for name in gaps:
            print(f"READINESS_MISSING_KEY={name}")
        if document.get("record_kind") != READINESS_KIND:
            print(f"READINESS_WRONG_KIND={document.get('record_kind')}")
        if document.get("asserts_authorization") is not True:
            print("READINESS_ASSERTS_NO_AUTHORIZATION")
        if gaps or document.get("record_kind") != READINESS_KIND:
            print("READINESS_CONTRACT=FAIL")
            return 4
        print("READINESS_CONTRACT=PASS")
        return 0

    parser.error("nothing to do: pass --print-layout, --check-launcher or --readiness")


def _database_mode_check(arguments: Any) -> int:
    """Pristine before activation; operational after.

    R2B item 3. The pristine check is correct exactly once: before the deployment's
    database has been authorized for use. Once activation has been authorized, the
    operational database legitimately changes -- that is what activation is FOR -- and
    re-applying the pristine requirement to it would make every later phase refuse a
    database that is behaving correctly. Equally, relaxing the pristine check for the
    PRESERVED SOURCE would let the owner's artifact be quietly used as the operational
    one. So the two files are asked different questions.

    ``pristine``     -- the operational database must equal the approved hash, or no
                        operational database exists yet (it has not been created).
    ``operational``  -- the operational database must exist and must NOT be reported as
                        unchanged merely because it still matches: matching is allowed,
                        drifting is allowed, absence is not.
    ``preserved``    -- the owner's source database must equal the approved hash. Always.
    """
    import hashlib

    mode = arguments.database_mode
    path = Path(arguments.database_path or "")
    approved = (arguments.database_sha256 or "").strip().upper()

    if mode == "preserved":
        if not approved:
            print("DATABASE_MODE_ERROR=preserved_requires_the_approved_hash")
            return 2
        if not path.is_file():
            print(f"DATABASE_ABSENT={path}")
            print("DATABASE_PRESERVED=FAIL")
            return 4
        actual = hashlib.sha256(path.read_bytes()).hexdigest().upper()
        if actual != approved:
            print(f"DATABASE_PRESERVED_DIVERGED expected={approved} found={actual}")
            print("DATABASE_PRESERVED=FAIL")
            return 4
        print(
            "DATABASE_PRESERVED=PASS (the source is the approved artifact, unchanged)"
        )
        return 0

    if mode == "pristine":
        if not path.is_file():
            print(f"DATABASE_PRISTINE=NOT_YET_CREATED ({path})")
            return 0
        actual = hashlib.sha256(path.read_bytes()).hexdigest().upper()
        if approved and actual != approved:
            print(f"DATABASE_PRISTINE_DIVERGED expected={approved} found={actual}")
            print("DATABASE_PRISTINE=FAIL")
            return 4
        print("DATABASE_PRISTINE=PASS")
        return 0

    if mode == "operational":
        if not path.is_file():
            print(f"DATABASE_OPERATIONAL_ABSENT={path}")
            print("DATABASE_OPERATIONAL=FAIL")
            return 4
        actual = hashlib.sha256(path.read_bytes()).hexdigest().upper()
        unchanged = bool(approved) and actual == approved
        print(f"DATABASE_OPERATIONAL=PASS sha256={actual}")
        print(f"DATABASE_OPERATIONAL_UNCHANGED_SINCE_COPY={unchanged}")
        # Explicitly NOT a failure: after authorized activation the operational database
        # is expected to differ from the preserved source.
        print(
            "DATABASE_OPERATIONAL_NOTE=divergence from the preserved source is permitted once activation is authorized"
        )
        return 0

    print(f"DATABASE_MODE_ERROR=unknown_mode:{mode}")
    return 2


def _placeholder_readiness(layout: Layout) -> dict[str, str]:
    """A record with every key present, so an environment-agreement check can run.

    Only the KEY SET matters for that check; the values are the layout's own paths, which
    is exactly what a real record holds.
    """
    return {
        "attestation_path": str(layout.attestation),
        "anchor_path": str(layout.anchor),
        "staging_root": str(layout.staging_root),
        "staged_root": str(layout.staged_root),
        "bundle_name": "<bundle>",
        "deployment_id": "<deployment>",
        "deployment_key_id": "<key>",
        "producer_key_id": "<producer>",
        "custodian_sid": "<sid>",
        "database_url": "",
        "worker_port": "",
    }


if __name__ == "__main__":
    import sys as _sys

    raise SystemExit(_main(_sys.argv[1:]))
