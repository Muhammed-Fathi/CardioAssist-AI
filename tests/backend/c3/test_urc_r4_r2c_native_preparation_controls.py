"""R4-R2C: the four bounded corrections, checked EXECUTABLY where that is possible.

Each control here is a FALSIFIER: it is written so that the pre-correction behaviour fails
it. That is the whole point of the checkpoint -- R4-R1's suites passed while the
contradictions existed, because they asserted substrings inside one file instead of
running the code that disagreed.

Evidence labels are honest:

``executed``  a real Python function ran on real inputs.
``parsed``    a PowerShell construct was parsed by a tree-sitter grammar; no PowerShell
              ran. No test here is a claim about native Windows behaviour.
``stubbed``   a fake supplied an interface; the real control flow ran.

Native acceptance remains ``OWNER_LOCAL_REQUIRED``.
"""

from __future__ import annotations

import ast
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
PACKAGE = ROOT / "delivery" / "term1-dashboard" / "windows"
PROBES = PACKAGE / "probes"

sys.path.insert(0, str(PACKAGE))
sys.path.insert(0, str(PROBES))

import deployment_contract as contract

GIT = shutil.which("git")


def _read(name: str) -> str:
    return (PACKAGE / name).read_text(encoding="utf-8")


def _probe(name: str) -> str:
    return (PROBES / name).read_text(encoding="utf-8")


def _code(name: str) -> str:
    """A script with its COMMENTS removed.

    A control must assert on what the script DOES. Explanatory prose that names the
    rejected construct ("never a global safe.directory=*") would otherwise satisfy a
    negative assertion, or fail it, without any code changing.
    """
    # PowerShell has TWO comment forms. ``<# ... #>`` blocks are the ones the explanatory
    # prose lives in, and a line-based stripper passes them straight through -- which is
    # exactly how a comment satisfied (or broke) a negative assertion here.
    text = re.sub(r"<#.*?#>", "", _read(name), flags=re.DOTALL)

    lines = []
    for line in text.splitlines():
        stripped = line.lstrip()
        if stripped.startswith("#"):
            continue
        # Strip a trailing comment that is not inside a string; the scripts here do not
        # put '#' inside revision arguments, so a plain scan is sufficient and honest.
        if " #" in line:
            line = line.split(" #", 1)[0]
        lines.append(line)
    return "\n".join(lines)


def _py_code(module) -> str:
    """A Python module's code with docstrings and comments removed.

    Same rule as ``_code``: a docstring that explains WHY a wildcard is refused must not
    be mistaken for a call site that uses one. The AST is the authority on that.
    """
    tree = ast.parse(Path(module.__file__).read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(
            node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            body = node.body
            if (
                body
                and isinstance(body[0], ast.Expr)
                and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)
            ):
                node.body = body[1:] or [ast.Pass()]
    return ast.unparse(tree)


# --------------------------------------------------------------------------- #
# ITEM 1 -- dependency policy
# --------------------------------------------------------------------------- #
def test_presence_of_an_unneeded_package_is_not_a_refusal():
    """EXECUTED. The probe refused a CORRECT environment because scikit-learn was
    installed. Installation is not authority: the boundary is what the process imports."""
    import check_runtime

    observed = check_runtime.evaluate(
        "backend", present=lambda name: name in {"fastapi", "sqlalchemy", "sklearn"}
    )
    # scikit-learn is present, the role does not need it, and the closure is still judged
    # only on what the role REQUIRES.
    assert "sklearn" in observed["not_required_present"]


def test_check_runtime_passes_when_only_unneeded_packages_are_extra():
    """EXECUTED. A complete closure plus extra packages must SUCCEED and report them."""
    import check_runtime

    required = {name for name, _why in check_runtime.REQUIRED["backend"]}
    observed = check_runtime.evaluate(
        "backend", present=lambda name: name in required | {"sklearn"}
    )
    assert observed["closure"] == "COMPLETE"
    assert observed["missing"] == []
    assert observed["exit_code"] == 0
    assert "sklearn" in observed["not_required_present"]
    # The pre-correction behaviour refused exactly this environment.
    assert "RUNTIME_FORBIDDEN_PRESENT" not in _probe("check_runtime.py")


def test_a_missing_required_module_still_refuses():
    """EXECUTED. Demoting presence must not demote the real requirement."""
    import check_runtime

    observed = check_runtime.evaluate("backend", present=lambda name: name != "fastapi")
    assert observed["closure"] == "INCOMPLETE"
    assert observed["missing"] == ["fastapi"]
    assert observed["exit_code"] == 4


def test_the_import_boundary_follows_the_reachable_graph_not_every_file():
    """EXECUTED. Walking every .py in the worker would flag the scientific worker's
    legitimate numpy/sklearn use as a backend violation. The boundary is the REACHABLE
    graph: the app, plus only the worker modules the app imports."""
    import build_protected_runtime as builder

    findings = builder.attest_import_boundary(ROOT, "backend")
    assert findings == [], findings
    findings = builder.attest_import_boundary(ROOT, "worker")
    assert findings == [], findings


def test_the_boundary_attestation_actually_detects_a_violation(tmp_path):
    """EXECUTED. A control that cannot fail is not a control."""
    import build_protected_runtime as builder

    shutil.copytree(ROOT / "backend" / "app", tmp_path / "backend" / "app")
    shutil.copytree(ROOT / "term1_ai_worker", tmp_path / "term1_ai_worker")
    (tmp_path / "backend" / "app" / "leak.py").write_text(
        "import sklearn\nfrom numpy import array\n", encoding="utf-8"
    )
    backend = builder.attest_import_boundary(tmp_path, "backend")
    assert any(f.startswith("sklearn:") for f in backend), backend
    assert any(f.startswith("numpy:") for f in backend), backend
    # The OCR role reaches the same file, the worker role does not reach it at all.
    assert any(
        f.startswith("sklearn:")
        for f in builder.attest_import_boundary(tmp_path, "ocr")
    )
    assert builder.attest_import_boundary(tmp_path, "worker") == []


# --------------------------------------------------------------------------- #
# ITEM 2 -- executable runtime copies
# --------------------------------------------------------------------------- #
def test_executable_tree_is_a_different_object_from_the_writable_directory():
    """EXECUTED. The defect was provisioning ACLs on ``runtime\\<role>`` (the WRITABLE
    directory) while the role launched ``runtimes\\<role>`` (the interpreter tree), which
    had no ACEs at all. The two are different objects and must never be the same path."""
    layout = contract.Layout(ops_root=Path("E:/ops"), repo_root=Path("E:/repo"))
    writable = layout.runtime_root
    for role in contract.RESTRICTED_ROLES:
        assert writable[role] != layout.runtime_copy(role)
        assert layout.runtime_copy(role).parent == layout.runtime_copies_root
        assert layout.runtime_copy_python(role).parent.name.lower() == "scripts"
        assert layout.runtime_copy_python(role).parent.parent == layout.runtime_copy(
            role
        )


def test_every_role_can_execute_only_its_own_interpreter():
    """EXECUTED. Read/execute for the owner, NO_ACCESS for every other role. A role that
    can write the interpreter it runs can change what it executes."""
    layout = contract.Layout(ops_root=Path("E:/ops"), repo_root=Path("E:/repo"))
    cells = contract.expected_layout_cells(layout)
    for owner in contract.RESTRICTED_ROLES:
        rows = {
            role: mode
            for name, role, _path, mode in cells
            if name == f"runtime_copies.{owner}"
        }
        assert set(rows) == set(contract.RESTRICTED_ROLES), (owner, rows)
        for role, mode in rows.items():
            expected = (
                contract.PROTECTED_EXECUTABLE if role == owner else contract.NO_ACCESS
            )
            assert mode == expected, (owner, role, mode)


def test_the_access_modes_are_distinct_and_the_deny_mask_covers_mutation():
    """EXECUTED. "No mutation rights" must be a mask, not a comment: the DENY set has to
    include every right that can write, append, delete or re-permission."""
    assert len(set(contract.MODES)) == len(contract.MODES)
    assert contract.PROTECTED_EXECUTABLE != contract.READ_WRITE
    denied = [int(part, 16) for part in contract.DENY_MUTATION_AND_READ_MASK.split("|")]
    for right, label in (
        (0x00000002, "FILE_WRITE_DATA"),
        (0x00000004, "FILE_APPEND_DATA"),
        (0x00000010, "FILE_WRITE_EA"),
        (0x00000040, "FILE_DELETE_CHILD"),
        (0x00010000, "DELETE"),
        (0x00040000, "WRITE_DAC"),
        (0x00080000, "WRITE_OWNER"),
    ):
        assert right in denied, label


def test_the_verifier_requires_a_row_for_every_executable_tree():
    """EXECUTED (contract) + parsed (verifier). Phase A grants what the verifier requires."""
    layout = contract.Layout(ops_root=Path("E:/ops"), repo_root=Path("E:/repo"))
    names = {name for name, _r, _p, _m in contract.expected_layout_cells(layout)}
    for owner in contract.RESTRICTED_ROLES:
        assert f"runtime_copies.{owner}" in names
    source = _probe("verify_role_layout.py")
    assert "runtime_copies" in source


# --------------------------------------------------------------------------- #
# ITEM 3 -- Phase C scope
# --------------------------------------------------------------------------- #
def test_the_readiness_assignments_reach_the_launch_code():
    """PARSED. PowerShell creates a FUNCTION-LOCAL variable on assignment. The five values
    were assigned inside ``Assert-ExecutionReadiness`` without ``$script:``, so the launch
    code kept reading the param() defaults -- the historical paths -- while the function
    printed the newly resolved ones. The evidence looked right."""
    source = _read("phase-c-launch.ps1")
    for name in (
        "RepoRoot",
        "BackendPython",
        "OcrPython",
        "WorkerPython",
        "DatabaseUrl",
    ):
        assert re.search(r"\$script:" + name + r"\s*=", source), (
            f"{name} is assigned without script scope"
        )


def test_role_temp_dirs_come_from_the_record_with_no_historical_fallback():
    """PARSED. The temps were a path Phase A never created or permissioned. They must come
    from the readiness record, and their absence must REFUSE rather than fall back to a
    historical path."""
    source = _code("phase-c-launch.ps1")
    # No invented "<role>-temp" path may remain in executable code in the launch phase.
    assert "-temp" not in source.replace("RoleTempDirs", "")
    assert "role_temp_dirs" in source
    assert "readiness_record_has_no_role_temp_dirs" in source
    assert "role_temp_dir_not_recorded" in source
    assert "role_temp_dir_missing" in source
    for role in ("backend", "ocr", "worker"):
        assert f"$script:RoleTempDirs.{role}" in source, role


def test_the_contract_admits_the_readiness_keys_phase_c_reads():
    """EXECUTED. The contract is the only place that says which keys the record must
    carry; a key Phase C reads but the contract does not list is an unenforced read."""
    assert "role_temp_dirs" in contract.READINESS_PATH_KEYS
    assert "runtime_root" in contract.READINESS_PATH_KEYS


# --------------------------------------------------------------------------- #
# ITEM 4 -- Git under the restricted role
# --------------------------------------------------------------------------- #
def test_git_trust_is_scoped_to_one_path_and_never_global():
    """PARSED. ``safe.directory=*`` would disable the ownership check for every repository
    on the machine. Trust is granted per invocation, for this path, and no phase may pass
    a wildcard."""
    for name in ("phase-a-prepare.ps1", "phase-b-authorize.ps1", "phase-c-launch.ps1"):
        source = _code(name)
        assert "function Invoke-ScopedGit" in source, name
        assert "safe.directory=*" not in source, name
        assert "safe.directory=*" not in source.replace(" ", ""), name
        # The path is concatenated into the -c value, not hard-coded to one machine.
        assert '("safe.directory=" + ' in source or '"safe.directory=" +' in source, (
            name
        )
        assert "GIT_OPTIONAL_LOCKS" in source, name
        # No Git invocation may escape the helper in the revision-verifying phases.
        for line in source.splitlines():
            stripped = line.strip()
            if stripped.startswith(("& git", "git ")):
                assert (
                    "@scoped" in stripped
                    or "clone" in stripped
                    or "checkout" in stripped
                ), (
                    name,
                    stripped,
                )


def test_the_python_readers_scope_git_trust_and_disable_optional_locks():
    """EXECUTED. The activation reader is what runs under the restricted role, and it used
    a bare ``git`` call with the inherited environment."""
    from term1_ai_worker import d4r1_educational_activation as activation

    environment = activation.restricted_git_environment()
    assert environment["GIT_OPTIONAL_LOCKS"] == "0"
    assert environment["GIT_TERMINAL_PROMPT"] == "0"
    source = _py_code(activation)
    assert "safe.directory=" in source
    assert "env" in source and "GIT_OPTIONAL_LOCKS" in source
    # No CALL SITE may pass the wildcard. The docstring that explains the refusal is not
    # code and is stripped before this assertion.
    assert "safe.directory=*" not in source


@pytest.mark.skipif(GIT is None, reason="git not installed")
def test_the_reader_works_on_a_read_only_checkout(tmp_path):
    """EXECUTED. A restricted role cannot write the protected copy, so the revision read
    must not need to write. Before the correction ``status`` could die on an index
    refresh, and the ownership check could refuse the repository outright.

    The tree is built from the INDEX (the committed content) so the working tree in this
    sandbox, which may be dirty while a change is under construction, does not decide it.
    """
    from term1_ai_worker.d4r1_educational_activation import _git

    checkout = tmp_path / "ro"
    checkout.mkdir()
    subprocess.run([GIT, "-C", str(checkout), "init", "--quiet"], check=True)
    subprocess.run(
        [GIT, "-C", str(checkout), "config", "user.email", "t@example.invalid"],
        check=True,
    )
    subprocess.run(
        [GIT, "-C", str(checkout), "config", "user.name", "control"], check=True
    )
    (checkout / "a.txt").write_text("one\n", encoding="utf-8")
    subprocess.run([GIT, "-C", str(checkout), "add", "a.txt"], check=True)
    subprocess.run(
        [GIT, "-C", str(checkout), "commit", "--quiet", "-m", "one"], check=True
    )
    head = subprocess.run(
        [GIT, "-C", str(checkout), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()

    # Make the ENTIRE tree read-only, .git included: this is the role's view.
    for path in sorted(checkout.rglob("*"), key=lambda p: len(p.parts), reverse=True):
        path.chmod(0o555 if path.is_dir() else 0o444)
    checkout.chmod(0o555)
    try:
        assert _git(checkout, "rev-parse", "HEAD") == head
        assert _git(checkout, "rev-parse", "HEAD^{tree}") != ""
        assert _git(checkout, "status", "--porcelain") == ""
    finally:
        for path in sorted(checkout.rglob("*"), key=lambda p: len(p.parts)):
            path.chmod(0o755 if path.is_dir() else 0o644)
        checkout.chmod(0o755)


def test_the_owner_command_names_a_declared_parameter_set():
    """PARSED. The printed first command must not name something the script refuses."""
    source = _read("phase-a-prepare.ps1")
    for required in ("HmacKeyFile", "PreparedStageApplied", "ExpectedDatabaseSha256"):
        assert re.search(r"\$" + required + r"\b", source), required


# --------------------------------------------------------------------------- #
# R2C-2 -- the minimal operational defect correction
# --------------------------------------------------------------------------- #
#
# These four controls exist because the R2C revision above could not run at all on
# Windows, and each defect was invisible to a Python-level check: a duplicate hashtable
# key is a PowerShell PARSE error, an ACL applied before its object exists provisions
# nothing, an optional identity was treated as required, and a sanitized PATH cannot see
# Git. Nothing here runs PowerShell; the grammar parse below is a parser, not the
# Windows parser, and `WINDOWS_NATIVE_ACCEPTANCE=OWNER_LOCAL_REQUIRED` still holds.
def _hashtable_keys(script: str) -> list[tuple[str, list[int]]]:
    """Every key declared in each hashtable literal, with the lines it appears on.

    A DUPLICATE KEY in a PowerShell hashtable literal is a parse-time error, so a script
    containing one cannot start. Detecting it needs the literal's boundaries, not a grep:
    the same key legitimately appears in several DIFFERENT literal in this package.
    """
    import re as _re

    key_pattern = _re.compile(r"^\s{4,}([A-Za-z_][A-Za-z0-9_]*)\s*=")
    lines = script.splitlines()
    found: list[tuple[str, list[int]]] = []
    index = 0
    while index < len(lines):
        if _re.search(r"=\s*\[ordered\]@\{|=\s*@\{\s*$", lines[index]):
            depth = 0
            declared: dict[str, list[int]] = {}
            cursor = index
            while cursor < len(lines):
                depth += lines[cursor].count("{") - lines[cursor].count("}")
                match = key_pattern.match(lines[cursor])
                if match and depth >= 1:
                    declared.setdefault(match.group(1), []).append(cursor + 1)
                if cursor > index and depth <= 0:
                    break
                cursor += 1
            for key, where in declared.items():
                if len(where) > 1:
                    found.append((key, where))
            index = cursor
        index += 1
    return found


def test_no_script_declares_a_duplicate_hashtable_key():
    """PARSED. A duplicate key is a parse-time failure: the phase could not start.

    Phase A declared `runtime_copies` twice in one literal -- directory paths at 1277 and
    interpreter paths at 1310 -- so the whole script was unparseable, before any of its
    logic ran. The two identities are now separate keys.
    """
    for name in (
        "phase-a-prepare.ps1",
        "phase-b-authorize.ps1",
        "phase-c-launch.ps1",
        "owner-entry.ps1",
    ):
        duplicates = _hashtable_keys(_read(name))
        assert duplicates == [], f"{name} declares duplicate keys: {duplicates}"


def test_the_duplicate_key_detector_actually_detects():
    """EXECUTED falsifier for the control above: it must fail on the pre-correction text."""
    broken = """
$x = [ordered]@{
    alpha = 1
    runtime_copies = 2
    beta = 3
    runtime_copies = 4
}
$y = [ordered]@{
    runtime_copies = 5
}
"""
    duplicates = _hashtable_keys(broken)
    assert duplicates == [("runtime_copies", [4, 6])], duplicates


def test_the_two_runtime_identities_are_distinct_keys():
    """PARSED. A directory map and an interpreter-path map are different objects with
    different permissions; sharing one name is what produced the duplicate."""
    manifest = _code("phase-a-prepare.ps1")
    assert "runtime_copies      = $(if ($ProtectedPython.Count)" in manifest
    assert "protected_python    = $(if ($ProtectedPython.Count)" in manifest
    # The contract must publish both too, or the manifest has a key nothing consumes.
    layout = contract.Layout(ops_root=Path("E:/ops"), repo_root=Path("E:/repo"))
    for role in ("backend", "ocr", "worker"):
        assert layout.runtime_copy(role) != layout.runtime_copy_python(role)


def test_runtime_acl_grants_follow_construction():
    """PARSED. An ACE can only be applied to an object that exists.

    The protected-runtime grants ran BEFORE the builder created the trees, so on a first
    run every branch hit `runtime_copy_missing`, provisioned nothing, and the phase
    continued to report on a layout whose executable ACLs had never been written.
    """
    script = _read("phase-a-prepare.ps1")
    # Anchor on the INVOCATION of the builder, not a comment that names the probe.
    construction = script.index("$ProtectedPython = [ordered]@{}")
    builder_call = script.index("& $BackendPython -I @buildArgs")
    first_grant = script.index("Grant-RoleAccess -Path $copy -Account")
    assert construction < builder_call, "the builder runs after the map is declared"
    assert builder_call < first_grant, (
        "the protected-runtime grant precedes runtime construction"
    )
    # And before the manifest that records the result is written.
    assert first_grant < script.index("$ManifestPath = Join-Path")


def test_the_optional_dashboard_interpreter_is_deferred_not_failed():
    """PARSED. dashboard_python is optional by declaration; its absence is not a failure.

    The verifier recorded `dashboard_python:not_named` as a FAILURE unconditionally, so
    the owner's documented configuration -- a deployment with no fourth role -- could
    never pass. The optionality is read from the manifest's own unprovisioned set.
    """
    verifier = _probe("verify_role_layout.py")
    block = verifier[verifier.index("for role, key in (") :]
    block = block[: block.index('check(f"{role}_python"')]
    assert "if role in unprovisioned:" in block, block
    assert "DEFERRED_TO_PROVISIONING" in block
    # A genuinely missing mandatory interpreter must STILL fail.
    assert 'failures.append(f"{role}_python:not_named")' in verifier
    # And the phase must actually declare which roles those are.
    assert "optional_unprovisioned_roles" in _code("phase-a-prepare.ps1")


def test_ancestor_access_is_evaluated_per_role_and_against_that_roles_need():
    """PARSED. The old form demanded READ_ONLY for every authorised role on every ancestor
    of every reachable path -- including another role's private subtree, which the contract
    deliberately denies. Ancestor verification is now per role from its own contract row,
    and the requirement is TRAVERSE (the actual need), not the ability to list."""
    verifier = _probe("verify_role_layout.py")
    assert "role_paths" in verifier
    assert "def reach(" in verifier
    assert "def _denied(" in verifier
    # The per-role loop must gate on that role's tokens, and must not ask for READ_ONLY.
    section = verifier[verifier.index("# ANCESTORS: traverse") :]
    section = section[: section.index("Owner-custody objects")]
    assert "for role in contract.RESTRICTED_ROLES:" in section
    assert "acl.READ_ONLY" not in section, "ancestors still demand READ_ONLY"
    assert "acl.READ_OR_TRAVERSE_MASK" in section
    # R2C-3 superseded the single "ops_root_not_traversable" diagnostic with the
    # three-authority model, and the controls for that model are below. What this control
    # retains is the ORIGINAL intent: a traversal question must be reported by name, with
    # its own state, rather than as an anonymous missing right.
    assert "TRAVERSE_PRIVILEGE=" in section
    assert "ANCESTOR_AUTHORITY=" in section


def test_a_denied_role_is_never_required_to_traverse_another_roles_subtree():
    """EXECUTED. The requirement that broke the previous form: it asked the OCR role for
    READ_ONLY on the worker's private runtime, which the contract denies. Reachability for
    a denied role must exclude that path, not demand access to it."""
    layout = contract.Layout(ops_root=Path("E:/ops"), repo_root=Path("E:/repo"))
    cells = {
        (name, role): mode
        for name, role, _path, mode in contract.expected_layout_cells(layout)
    }
    # Each role owns its own runtime and is denied every other.
    assert cells[("runtime_dirs.backend", "backend")] == contract.READ_WRITE
    assert cells[("runtime_dirs.backend", "ocr")] == contract.NO_ACCESS
    # So a per-role ancestor walk for `ocr` must never be asked to enter `runtime\backend`.
    assert cells[("runtime_dirs.worker", "ocr")] == contract.NO_ACCESS


def test_the_revision_reader_names_its_git_executable():
    """EXECUTED. The restricted roles run with PATH=%SystemRoot%\\system32;%SystemRoot%,
    and Git for Windows is not in system32. A bare "git" raised FileNotFoundError under
    the restricted account, and a path-scoped safe.directory cannot help: trust is
    irrelevant when the executable cannot be found."""
    from term1_ai_worker import d4r1_educational_activation as activation

    source = Path(activation.__file__).read_text(encoding="utf-8")
    assert "CAI_GIT_EXECUTABLE" in source
    assert "def git_executable(" in source
    assert "git_executable_unavailable" in source
    # An unresolvable executable is a DISTINCT refusal, not "revision_unavailable".
    import os

    previous = os.environ.get("CAI_GIT_EXECUTABLE")
    os.environ["CAI_GIT_EXECUTABLE"] = "/nonexistent/git-for-control"
    try:
        with pytest.raises(activation.EducationalActivationRefused) as caught:
            activation._git(ROOT, "rev-parse", "HEAD")
        assert "git_executable_unavailable" in str(caught.value)
    finally:
        if previous is None:
            os.environ.pop("CAI_GIT_EXECUTABLE", None)
        else:
            os.environ["CAI_GIT_EXECUTABLE"] = previous


@pytest.mark.skipif(GIT is None, reason="git not installed")
def test_the_reader_resolves_git_from_the_configured_path():
    """EXECUTED. With CAI_GIT_EXECUTABLE set, a sanitized PATH still works -- which is the
    whole point: the directory is added and the executable is named."""
    import os

    from term1_ai_worker.d4r1_educational_activation import _git

    head = subprocess.run(
        [GIT, "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()
    previous_git = os.environ.get("CAI_GIT_EXECUTABLE")
    previous_path = os.environ.get("PATH")
    os.environ["CAI_GIT_EXECUTABLE"] = GIT
    os.environ["PATH"] = "/nonexistent-system32"
    try:
        assert _git(ROOT, "rev-parse", "HEAD") == head
    finally:
        os.environ["PATH"] = previous_path or ""
        if previous_git is None:
            os.environ.pop("CAI_GIT_EXECUTABLE", None)
        else:
            os.environ["CAI_GIT_EXECUTABLE"] = previous_git


def test_the_role_path_gains_exactly_one_directory():
    """PARSED. Adding the whole owner PATH would have put an arbitrary set of tools in
    front of the worker to fix a single dependency."""
    launch = _code("phase-c-launch.ps1")
    assert "$script:RolePath = " in launch
    # Exactly one appended directory, and it is the recorded one.
    line = launch[launch.index("$script:RolePath = ") :].splitlines()[0]
    assert line.count('";"') == 0
    assert line.count(";") == 2, line  # system32; SystemRoot; GitDirectory
    assert "$script:GitDirectory" in line
    for role_map in ("$backendVariables", "$ocrVariables", "$workerVariables"):
        assert role_map in launch
    assert launch.count("PATH  ") >= 3
    assert "CAI_GIT_EXECUTABLE" in launch


def test_the_contract_records_the_git_resource_across_phases():
    """EXECUTED. A resource Phase C consumes but the contract does not name is an
    unvalidated read -- and the readiness record is what Phase C trusts."""
    assert "git_executable" in contract.READINESS_PATH_KEYS
    assert "git_directory" in contract.READINESS_PATH_KEYS
    assert "git_executable" in _code("phase-a-prepare.ps1")
    assert "git_executable" in _code("phase-b-authorize.ps1")


# --------------------------------------------------------------------------- #
# R2C-3 -- the container-policy reconciliation
# --------------------------------------------------------------------------- #
#
# These controls are about ONE question Central raised: the pure DACL evaluator reported
# that the strict-private ops root makes every role resource beneath it unreachable. That
# conclusion was drawn from ACL arithmetic alone. On Windows the traversal decision is made
# by the I/O manager during IRP_MJ_CREATE using SeChangeNotifyPrivilege, so an evaluator
# that models only the DACL cannot settle it.
#
# Nothing here runs Windows. The native control is supplied for the owner to run;
# WINDOWS_NATIVE_ACCEPTANCE=OWNER_LOCAL_REQUIRED.
BYPASS_TRAVERSE_URL = (
    "https://learn.microsoft.com/en-us/windows/security/threat-protection/"
    "security-policy-settings/bypass-traverse-checking"
)


def test_the_ancestor_check_distinguishes_dacl_privilege_and_native_access():
    """PARSED. Reporting a missing FILE_TRAVERSE as a FAILURE asserted impossibility from
    an evaluator that only models the DACL. The three authorities are now separate."""
    verifier = _probe("verify_role_layout.py")
    section = verifier[verifier.index("# ANCESTORS: traverse") :]
    section = section[: section.index("Owner-custody objects")]
    for state in (
        "EXPLICIT_TRAVERSE",
        "TRAVERSE_BY_PRIVILEGE",
        "NO_TRAVERSE_NO_PRIVILEGE",
        "TRAVERSE_UNDETERMINED",
    ):
        assert state in section, state
    # A missing DACL grant must NOT, on its own, be a failure any more.
    assert "ancestor_unreachable:{role}:{ancestor}:no_traverse\"" not in section
    # And the privilege must actually be consulted.
    assert "role_bypasses_traverse" in verifier
    assert "SeChangeNotifyPrivilege" in verifier


def test_undetermined_is_not_recorded_as_failure_or_as_pass():
    """PARSED. "We could not find out" leads to the opposite conclusion from "the role
    does not hold the right", so the two must not share a list."""
    verifier = _probe("verify_role_layout.py")
    assert "unproven: list[str] = []" in verifier
    section = verifier[verifier.index("# ANCESTORS: traverse") :]
    section = section[: section.index("Owner-custody objects")]
    undetermined = section[section.index("TRAVERSE_UNDETERMINED") :]
    undetermined = undetermined[: undetermined.index("if mutation:")]
    assert "unproven.append" in undetermined
    assert "failures.append" not in undetermined


def test_the_privilege_lookup_reports_undeterminable_rather_than_false():
    """EXECUTED. On a host with no local security policy the lookup must answer None,
    never False -- and the caller must map the error to None, not to a finding."""
    sys.path.insert(0, str(PROBES))
    import windows_account

    assert hasattr(windows_account, "token_holds_privilege")
    if sys.platform != "win32":
        with pytest.raises(OSError):
            windows_account.token_holds_privilege(".\\someone", "SeChangeNotifyPrivilege")
    verifier = _probe("verify_role_layout.py")
    # The except branch assigns None, so a refusal becomes UNRESOLVED.
    assert "role_bypasses_traverse[role] = None" in verifier


def _probe_module():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "probe_container_traversal", PACKAGE / "probe_container_traversal.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run_checks(
    probe,
    *,
    role="worker",
    containers=(),
    reachable=(),
    denied=(),
    deny_listing=(),
):
    """Drive ``_checks`` with the types the OWNER establishes before impersonation.

    Mirrors ``_resource_kinds`` grouped the way Phase A groups the arguments: containers and
    deny-listing targets are directories, reachable and denied targets are files. The probe
    no longer discovers either under the restricted identity, so a control that omits the
    map is exercising the old contract.
    """
    kinds: dict[str, bool] = {}
    for path in list(reachable) + list(denied):
        kinds[str(path)] = False
    for path in list(containers) + list(deny_listing):
        kinds[str(path)] = True
    return probe._checks(
        role=role,
        containers=list(containers),
        reachable=list(reachable),
        denied=list(denied),
        deny_listing=list(deny_listing),
        kinds=kinds,
    )


def test_the_native_control_requires_mutation_to_be_DENIED():
    """EXECUTED. Traversal is not authority. A control that only demonstrated "can open"
    would be evidence for the opposite proposition, so every mutation is a denial check."""
    probe = _probe_module()
    reachable = Path("C:/ops/runtime/worker/tmp/x")
    target = Path("C:/ops/probes/probe-payload.txt")
    container = Path("C:/ops")

    def correct(path, access, is_directory):
        if path == reachable and access == probe.GENERIC_READ:
            return "OPENED", 0
        return "DENIED", 5

    probe._create_file = correct
    probe._list_directory = lambda _p: ("DENIED", 5)
    assert (
        _run_checks(
            probe,
            role="worker",
            containers=[container],
            reachable=[reachable],
            denied=[target],
            deny_listing=[container],
        )
        == 0
    )

    # Falsifier: a mutation that is ALLOWED must make the control refuse.
    probe._create_file = lambda _p, _a, _d: ("OPENED", 0)
    assert (
        _run_checks(
            probe,
            role="worker",
            containers=[container],
            reachable=[reachable],
            denied=[target],
            deny_listing=[container],
        )
        == 2
    )


def test_mutation_denial_is_checked_on_the_authorized_descendant_too():
    """EXECUTED. The descendant is the resource the role can actually reach; checking
    mutation only on the fully-denied target leaves the reachable one unexamined."""
    probe = _probe_module()
    reachable = Path("C:/ops/runtime/worker/tmp/x")
    target = Path("C:/ops/probes/probe-payload.txt")

    seen: list[tuple[Path, int]] = []

    def read_ok_write_allowed(path, access, is_directory):
        seen.append((path, access))
        if path == reachable and access == probe.GENERIC_READ:
            return "OPENED", 0
        if path == reachable:
            return "OPENED", 0  # mutation on the DESCENDANT is wrongly permitted
        return "DENIED", 5

    probe._create_file = read_ok_write_allowed
    probe._list_directory = lambda _p: ("DENIED", 5)
    assert (
        _run_checks(
            probe,
            role="worker",
            containers=[Path("C:/ops")],
            reachable=[reachable],
            denied=[target],
            deny_listing=[Path("C:/ops")],
        )
        == 2
    )
    # The descendant WAS probed for mutation, not only for read.
    descendant_mutation = [
        access for path, access in seen
        if path == reachable and access != probe.GENERIC_READ
    ]
    assert descendant_mutation, "mutation was never tested on the authorized descendant"
    for access in (probe.GENERIC_WRITE, probe.FILE_APPEND_DATA, probe.DELETE, probe.WRITE_DAC):
        assert access in descendant_mutation, hex(access)


def test_only_a_real_denial_counts_as_denial():
    """EXECUTED. The previous form treated every failed open as proof of denial, so a
    missing resource or a bad argument "proved" isolation."""
    probe = _probe_module()
    assert probe.classify(5) == "DENIED"          # ERROR_ACCESS_DENIED
    assert probe.classify(1314) == "DENIED"       # ERROR_PRIVILEGE_NOT_HELD
    # None of these is a denial, and none may be counted as one.
    for error, marker in (
        (2, "resource_absent"),
        (3, "path_absent"),
        (32, "sharing_violation"),
        (87, "invalid_argument"),
        (6, "invalid_handle"),
    ):
        outcome = probe.classify(error)
        assert outcome != "DENIED", (error, outcome)
        assert marker in outcome, (error, outcome)
    # And an unrecognised error is not silently a denial either.
    assert probe.classify(123).startswith("UNEXPECTED")


def test_an_inconclusive_result_is_not_a_pass():
    """EXECUTED. If every open fails with FILE_NOT_FOUND the probe must refuse -- not
    report that isolation was established."""
    probe = _probe_module()
    probe._create_file = lambda _p, _a, _d: ("INCONCLUSIVE:resource_absent", 2)
    probe._list_directory = lambda _p: ("INCONCLUSIVE:resource_absent", 2)
    assert (
        _run_checks(
            probe,
            role="worker",
            containers=[Path("C:/ops")],
            reachable=[Path("C:/ops/runtime/worker/tmp/x")],
            denied=[Path("C:/ops/probes/probe-payload.txt")],
            deny_listing=[Path("C:/ops")],
        )
        == 2
    )


class _InaccessibleResource:
    """A Path stand-in whose metadata query is DENIED, exactly as the owner observed.

    Reading a file's attributes is itself an access check, so ``is_dir`` raises
    ``PermissionError(winerror=5)`` for an account with no access to the object. This is the
    owner's native traceback, reduced to the one call that produced it:

        is_directory = path.is_dir()
        PermissionError: [WinError 5] Access is denied
    """

    def __init__(self, name: str) -> None:
        self._name = name

    def __str__(self) -> str:
        return self._name

    def is_dir(self) -> bool:
        raise PermissionError(5, "Access is denied")

    # ``exists`` is a metadata query too, and is denied the same way.
    exists = is_dir


def test_directory_handles_use_backup_semantics():
    """PARSED. CreateFileW cannot open a DIRECTORY without FILE_FLAG_BACKUP_SEMANTICS; it
    fails with ERROR_ACCESS_DENIED, which is indistinguishable from a real denial. Omitting
    the flag made the probe measure its own argument list on every container.

    R2C-4 metadata correction: the flag must still be supplied for directories, but the type
    must NOT be discovered by querying the target under the restricted identity.
    """
    import inspect

    probe = _probe_module()
    assert probe.FILE_FLAG_BACKUP_SEMANTICS == 0x02000000

    # The flag is selected from the CARRIED type.
    create = inspect.getsource(probe._create_file)
    assert "is_directory: bool" in create
    assert "FILE_FLAG_BACKUP_SEMANTICS if is_directory" in create

    # And the native call receives the computed variable, not a literal 0.
    native = inspect.getsource(probe._native_open)
    assert "OPEN_EXISTING, flags, None" in native

    # The carried type reaches CreateFileW as the flag word.
    seen: list[int] = []

    def fake_open(target, access, flags):
        seen.append(flags)
        return False, 5

    probe._native_open = fake_open
    probe._create_file(_InaccessibleResource("E:/ops/private"), probe.GENERIC_WRITE, True)
    probe._create_file(_InaccessibleResource("E:/ops/private"), probe.GENERIC_WRITE, False)
    assert seen == [probe.FILE_FLAG_BACKUP_SEMANTICS, 0]


def test_the_owner_observed_metadata_permissionerror_is_reproduced_and_avoided():
    """EXECUTED. Reproduces the owner's native failure, then shows the corrected probe
    reaches the requested native operation instead of crashing on a metadata query.

    The owner's run stopped at ``path.is_dir()`` on the negative control with
    ``PermissionError: [WinError 5]``. The probe was killed by the denial it was built to
    classify -- and the file it died on was the control, not the resource under test.
    """
    probe = _probe_module()
    resource = _InaccessibleResource(
        r"E:\CAI-URC-TraversalProbe-1692227-2481225ff669\owner-private.txt"
    )

    # 1. Reproduce the observation: the metadata query is denied, under the restricted token.
    with pytest.raises(PermissionError) as denied:
        resource.is_dir()
    # ERROR_ACCESS_DENIED. Windows reports it as ``winerror``; a POSIX host reports the
    # same numeric code as ``errno``, and this stand-in must behave the same on both.
    caught = denied.value
    assert getattr(caught, "winerror", caught.errno) == 5

    # 2. The corrected call performs NO metadata query and reaches CreateFileW, which is
    #    the operation under test. Note the denial is CLASSIFIED from the native error --
    #    it is not assumed, and no PermissionError is swallowed to manufacture a pass.
    seen: list[tuple[str, int, int]] = []

    def fake_open(target, access, flags):
        seen.append((target, access, flags))
        return False, 5

    probe._native_open = fake_open
    outcome, error = probe._create_file(resource, probe.GENERIC_READ, is_directory=False)

    assert seen == [(str(resource), probe.GENERIC_READ, 0)], seen
    assert (outcome, error) == ("DENIED", 5)

    # 3. A denial is still only a denial because the native call said so: an inconclusive
    #    native error on the same object must NOT become a pass.
    probe._native_open = lambda target, access, flags: (False, 2)
    assert probe._create_file(resource, probe.GENERIC_READ, False)[0].startswith("INCONCLUSIVE")


def test_resource_types_are_established_before_impersonation():
    """PARSED. The type must be resolved as the OWNER, before the restricted logon.

    Any metadata query left inside the restricted section re-introduces the crash for
    exactly the resources the probe is pointed at: the protected ones.
    """
    import inspect

    probe = _probe_module()
    main = inspect.getsource(probe.main)

    # Classified before the impersonating call is made.
    assert main.index("_resource_kinds(") < main.index("exit_code = run("), (
        "resource types are still discovered after impersonation"
    )
    # Every group the run touches is validated, not just the ones that are convenient.
    kinds_call = main[main.index("_resource_kinds("):]
    kinds_call = kinds_call[: kinds_call.index(")")]
    for group in ("containers", "reachable", "denied", "deny_listing"):
        assert group in kinds_call, f"{group} is not validated before impersonation"

    # Nothing that runs under the restricted identity queries metadata.
    for name in ("run", "_checks", "_create_file", "_list_directory", "_native_open"):
        assert "is_dir()" not in inspect.getsource(getattr(probe, name)), (
            f"{name} still queries metadata under the restricted identity"
        )


def test_a_resource_whose_type_was_never_validated_fails_loudly():
    """EXECUTED. The probe must refuse a resource it was not told about rather than guess.

    Guessing "file" would silently drop FILE_FLAG_BACKUP_SEMANTICS from a directory check,
    and guessing by querying would reinstate the PermissionError. Both are worse than
    stopping.
    """
    import contextlib
    import io

    probe = _probe_module()
    probe._create_file = lambda _p, _a, _d: ("DENIED", 5)
    probe._list_directory = lambda _p: ("DENIED", 5)

    with contextlib.redirect_stdout(io.StringIO()):
        with pytest.raises(RuntimeError, match="not validated before impersonation"):
            probe._checks(
                role="worker",
                containers=[Path("C:/ops")],
                reachable=[Path("C:/r")],
                denied=[Path("C:/t")],
                deny_listing=[Path("C:/ops")],
                kinds={},
            )


def test_resource_kinds_classifies_and_refuses_an_absent_resource():
    """EXECUTED. The owner-side pass answers exactly one question, and refuses to answer it
    for a resource that is not there -- which is a refusal, not a denial."""
    probe = _probe_module()
    directory = ROOT / "delivery" / "term1-dashboard" / "windows"
    the_file = directory / "probe_container_traversal.py"

    kinds = probe._resource_kinds([directory, the_file])
    assert kinds[str(directory)] is True
    assert kinds[str(the_file)] is False

    with pytest.raises(FileNotFoundError):
        probe._resource_kinds([directory / "no-such-resource.txt"])


def test_the_evidence_names_the_role_it_tested():
    """EXECUTED. A worker-only native result must not be readable as all-role isolation."""
    probe = _probe_module()
    import contextlib
    import io

    probe._create_file = lambda p, a, _d: (
        ("OPENED", 0) if p == Path("C:/r") and a == probe.GENERIC_READ else ("DENIED", 5)
    )
    probe._list_directory = lambda _p: ("DENIED", 5)
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        _run_checks(
            probe,
            role="worker",
            containers=[Path("C:/ops")],
            reachable=[Path("C:/r")],
            denied=[Path("C:/t")],
            deny_listing=[Path("C:/ops")],
        )
    output = buffer.getvalue()
    assert "PROBE_SUBJECT_ROLE=worker" in output
    assert "PROBE_SCOPE=single_account" in output
    # Every observation line carries the role.
    observations = [
        line for line in output.splitlines()
        if line.startswith(("DESCENDANT_", "TARGET_", "CONTAINER_"))
        and "=" in line
    ]
    assert observations
    for line in observations:
        assert "role=worker" in line, line
    # And it must explicitly refuse to generalise.
    assert "NATIVE_ISOLATION_ACCEPTANCE=NOT_CLAIMED" in output


def _traversal_args(script: str) -> dict[str, str]:
    """The literal arguments Phase A passes to the traversal probe.

    Returns the ``--flag`` -> value pairs, so a control asks what the probe will actually be
    TOLD rather than what a comment says about it.
    """
    section = script[script.index("$TraversalArgs = @("):]
    section = section[: section.index("switch ($LASTEXITCODE)")]
    return {
        flag: value.strip()
        for flag, value in re.findall(r'"(--[a-z-]+)",\s*([^\n,]+)', section)
    }


def _is_within(path: Path, ancestor: Path) -> bool:
    """True when ``path`` is ``ancestor`` or lies beneath it."""
    try:
        path.relative_to(ancestor)
    except ValueError:
        return False
    return True


READ_MODES = {"READ_ONLY", "READ_WRITE", "PROTECTED_EXECUTABLE"}


def _layout() -> "contract.Layout":
    return contract.Layout(
        ops_root=Path(r"E:\CAI-URC-Final-01-Ops"), repo_root=Path(r"E:\Repo")
    )


def _effective_access(statements, target: Path) -> str:
    """Model the ACL evaluation the probe performs under the worker's token.

    ``statements`` are the (path, mode) pairs Phase A writes for the worker, with ``DENIED``
    standing in for a NO_ACCESS ACE. A deny wins outright; otherwise the nearest granting
    ancestor-or-self applies, which is how inheritance resolves. Deliberately simple,
    because the property under test is simple: can this account open this object?
    """
    best: tuple[int, str] | None = None
    for path, mode in statements:
        if not _is_within(target, path):
            continue
        if mode == "DENIED":
            return "DENIED"
        depth = len(path.parts)
        if best is None or depth > best[0]:
            best = (depth, mode)
    return best[1] if best else "NONE"


def test_the_negative_control_is_a_separate_resource_from_the_probe_payload():
    """PARSED. --denied was $ProbePayload, which lives INSIDE $ProbeRoot -- the resource the
    worker is granted READ_ONLY so the worker-access probe can read it.

    So the traversal probe was told to require TARGET_READ denial on the one file this phase
    exists to prove the worker CAN read. Two probes were pointed at each other's resources,
    and no correct deployment could satisfy both.
    """
    script = _code("phase-a-prepare.ps1")
    arguments = _traversal_args(script)

    assert arguments["--denied"] == "$NegativeControl", arguments["--denied"]
    assert arguments["--denied"] != "$ProbePayload", (
        "the negative control is still the payload the worker is granted READ_ONLY"
    )

    # The payload is PRESERVED exactly as it was: the worker-access probe still reads it.
    assert '$ProbePayload = Join-Path $ProbeRoot "probe-payload.txt"' in script
    assert (
        'Grant-RoleAccess -Path $ProbeRoot -Account $RoleAccounts["worker"] -Mode "READ_ONLY"'
        in script
    )


def test_the_negative_control_is_denied_and_sits_under_no_grant_to_the_worker():
    """PARSED + LAYOUT. Independence, which is the whole of the correction.

    A negative control under $ProbeRoot inherits the worker's READ_ONLY ACE and the denial it
    is supposed to demonstrate never happens. So it must be a different object in a
    different subtree, and its denial must be a WRITTEN ACE rather than an absence --
    absence inherits whatever an ancestor grants.
    """
    layout = _layout()
    script = _code("phase-a-prepare.ps1")

    # A new child of the private ops root, not a leaf of the probe payload's tree.
    assert '$NegativeControlRoot = Join-Path $OpsRoot "negative-control"' in script
    control = layout.ops_root / "negative-control" / "denied-control.txt"

    # Nothing the worker is granted is an ancestor of it.
    worker_readable = {
        "probe_root": layout.probe_root,
        "runtime_copy_python": layout.runtime_copy_python("worker"),
        "role_staging_root": layout.role_staging_root["worker"],
        "runtime_root": layout.runtime_root["worker"],
    }
    for name, granted in worker_readable.items():
        assert not _is_within(control, granted), (
            f"the negative control lies under {name} ({granted}), which the worker is granted"
        )

    # The denial is written for every restricted role, not only the account under test.
    deny = re.search(
        r'foreach \(\$role in @\("backend", "ocr", "worker", "dashboard"\)\) \{\s*'
        r'Grant-RoleAccess -Path \$NegativeControlRoot -Account \$RoleAccounts\[\$role\]'
        r' -Mode "NO_ACCESS"',
        script,
    )
    assert deny, (
        "the negative control has no explicit NO_ACCESS ACE for the restricted roles"
    )


def test_the_same_worker_can_read_the_reachable_target_and_not_the_control():
    """EXECUTED. The producer-consumer relationship Phase A and the probe actually share.

    Phase A writes DACLs; the probe reads effective access under the worker's token. This
    control models BOTH targets for the SAME account, so the pair the phase hands to the
    probe is shown to be satisfiable -- and then replays the previous binding to show the
    contradiction was real rather than a misreading of it.
    """
    layout = _layout()
    script = _code("phase-a-prepare.ps1")

    # The grants are read from the script, not invented here: these are what Phase A writes.
    arguments = _traversal_args(script)
    assert arguments["--reachable"] == '$Canonical.runtime_copy_python["worker"]'
    assert (
        '$copyPython = $Canonical.runtime_copy_python.$role' in script
        and 'Grant-RoleAccess -Path $copyPython -Account $RoleAccounts[$role]'
        ' -Mode "PROTECTED_EXECUTABLE"' in script
    ), "the reachable target is not the resource the worker is granted execute on"

    # What Phase A writes for the worker, read from the deployment contract's own layout.
    statements = [
        (layout.probe_root, "READ_ONLY"),
        (layout.runtime_copy_python("worker"), "PROTECTED_EXECUTABLE"),
        (layout.ops_root / "negative-control", "DENIED"),
    ]

    # Half one: the reachable target must be readable, or DESCENDANT_READ fails.
    reachable = layout.runtime_copy_python("worker")
    assert _effective_access(statements, reachable) in READ_MODES

    # Half two: resolve the ACTUAL --denied expression to a path and require it to be
    # denied. This is the producer-consumer binding -- the probe's requirement is checked
    # against the resource Phase A really passes it.
    resolved = {
        "$NegativeControl": layout.ops_root / "negative-control" / "denied-control.txt",
        "$ProbePayload": layout.probe_root / "probe-payload.txt",
    }
    denied_expression = arguments["--denied"]
    assert denied_expression in resolved, (
        f"unrecognised --denied expression: {denied_expression}"
    )
    assert _effective_access(statements, resolved[denied_expression]) == "DENIED", (
        "the probe requires TARGET_READ to be denied on --denied, but this account can "
        "still reach the resource Phase A passes it"
    )

    # And the payload the worker-access probe reads stays readable -- which is precisely
    # why it could not serve as the negative control.
    assert (
        _effective_access(statements, layout.probe_root / "probe-payload.txt") in READ_MODES
    )


def test_phase_a_does_not_claim_all_role_isolation_from_one_run():
    """PARSED. The probe runs against ONE account. Recording that as role isolation for
    four accounts is the exact over-claim the checkpoint names."""
    script = _code("phase-a-prepare.ps1")
    section = script[script.index("$TraversalArgs = @(") :]
    section = section[: section.index("# A7. Report") if "# A7. Report" in section else len(section)]
    assert "WORKER account only" in section
    assert "NATIVE_ISOLATION_ACCEPTANCE" in section
    assert "NOT_CLAIMED" in section


def test_the_native_control_is_not_run_on_a_non_windows_host():
    """EXECUTED. Exit 3 is NOT_RUN, which is neither a pass nor a failure -- and the phase
    treats it as a blocker rather than as success."""
    import subprocess

    completed = subprocess.run(
        [
            sys.executable,
            str(PACKAGE / "probe_container_traversal.py"),
            "--role", "worker",
            "--account", ".\\nobody",
            "--reachable", str(ROOT),
        ],
        capture_output=True, text=True, check=False,
    )
    if sys.platform != "win32":
        assert completed.returncode == 3, completed.stdout + completed.stderr
        assert "NOT_RUN" in completed.stdout
        assert "container_traversal_skipped" in _code("phase-a-prepare.ps1")


def test_the_historical_strict_private_verifier_is_unchanged():
    """EXECUTED (git). Central authorised preserving it unchanged. Proven against history,
    not asserted in prose."""
    import subprocess

    baseline = subprocess.run(
        ["git", "log", "--oneline", "--all", "--", "ai/filesystem_security.py"],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )
    if baseline.returncode != 0:
        pytest.skip("git unavailable")
    diff = subprocess.run(
        ["git", "diff", "--stat", "1bdffe8ce2d45851cdcc04eb40cd577f572be482", "--",
         "ai/filesystem_security.py"],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )
    assert diff.returncode == 0, diff.stderr
    assert diff.stdout.strip() == "", f"strict-private verifier was modified: {diff.stdout}"
    # And the ops-root policy probe still calls it with strict_private=True.
    policy = _probe("check_ops_root_policy.py")
    assert "strict_private=True" in policy


def test_the_git_installation_is_verified_not_modified():
    """PARSED. An additive ACE is still an ACL modification, and the owner's Git
    installation is not this deployment's to change."""
    # Use the raw text for slicing on a comment heading, then strip comments from the
    # slice: _code() removes the headings, so it cannot be used to FIND a section.
    raw = _read("phase-a-prepare.ps1")
    start = raw.index("# --- the GIT installation: CHECKED, never modified")
    end = raw.index("# --- protected RUNTIME COPIES", start)
    section = raw[start:end]
    body = "\n".join(
        line for line in section.splitlines() if not line.lstrip().startswith("#")
    )
    assert "Grant-RoleAccess" not in body, "the Git install is still being re-ACLed"
    assert "Get-Acl" in body
    assert "GIT_INSTALLATION_MODIFIED" in body
    # A negative result must be a blocker, not a silent grant.
    assert "git_not_executable_by_restricted_roles" in body
    # The scoped executable handling is preserved. Phase A RECORDS the executable; it is
    # Phase C that hands it to the role, so the variable is asserted where it is set.
    assert "git_executable" in _code("phase-a-prepare.ps1")
    assert "CAI_GIT_EXECUTABLE" in _code("phase-c-launch.ps1")


def test_a_native_parser_check_is_supplied_for_the_owner():
    """PARSED. An independent grammar accepting a script is not evidence that Windows will
    parse it: tree-sitter accepts a duplicate hashtable key, which PowerShell rejects at
    parse time. The check that settles it must run on Windows."""
    native = (PACKAGE / "check-script-parses-native.ps1").read_text(encoding="utf-8")
    assert "Parser]::ParseFile" in native
    assert "[System.Management.Automation.Language.Parser]" in native
    assert "PARSE_ONLY=TRUE" in native
    assert "NATIVE_PARSE=PASS" in native
    # It must be a genuine engine call, not a grammar emulation.
    assert "tree-sitter" not in native.lower() or "not the parser" in native.lower()


def test_the_independent_grammar_is_not_accepted_as_the_windows_parser():
    """EXECUTED falsifier for the claim above, where the grammar is available."""
    try:
        sys.path.insert(0, "/tmp/psmods")
        import tree_sitter_powershell
        from tree_sitter import Language, Parser
    except Exception:  # noqa: BLE001 - an absent optional grammar skips, never fails
        pytest.skip("tree-sitter grammar not installed")
    parser = Parser(Language(tree_sitter_powershell.language()))
    duplicate = b"$x = @{\n  a = 1\n  a = 2\n}\n"
    # The independent grammar does NOT reject this; PowerShell does. That gap is why the
    # native parse check exists and why a duplicate-key scanner is still needed here.
    assert parser.parse(duplicate).root_node.has_error is False
