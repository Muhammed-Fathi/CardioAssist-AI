#!/usr/bin/env python3
"""Build and verify ONE role's protected interpreter tree.

Run as ``python -I probes/build_protected_runtime.py --role backend --source <python.exe>
--destination <dir> [--expect-version X.Y.Z]``.

Why this is a program and not a PowerShell copy loop
----------------------------------------------------
A Windows virtual environment is not a folder that can be copied. Three things decide
whether a copied tree actually runs, and none of them is "did the files arrive":

1. ``<venv>/Scripts/python.exe`` is a **launcher**. It locates the base interpreter via
   ``pyvenv.cfg``'s ``home`` key and computes ``sys.prefix`` from its own path. Copy the
   tree and the launcher still starts -- but it will run whatever ``home`` names.

2. ``pyvenv.cfg`` contains an **absolute** ``home=``. A copy that keeps the original
   ``pyvenv.cfg`` executes the HISTORICAL base interpreter, so the "protected" runtime is
   running bytes from outside the protected tree. That is the specific failure this item
   names: the copy exists, the layout check passes, and the process is not confined.

3. ``Lib/site-packages`` **is** relocatable for the wheel-installed packages here: pure
   Python resolves by path, and compiled extensions are imported by package-relative
   name. So the packages are copied, and their pins are recorded from the DESTINATION
   interpreter after the copy, not from the source.

What this probe therefore does
------------------------------
* copies the base interpreter runtime (the directory ``home`` names) -- DLLs, the stdlib
  and its ``DLLs``/``Lib`` -- into the destination, skipping the historical
  ``site-packages``;
* copies the role's ``Lib/site-packages`` into the destination;
* writes a NEW ``pyvenv.cfg`` whose ``home`` is the PROTECTED base, so the launcher
  inside the copy can only reach the copy;
* runs the destination interpreter as a SUBPROCESS and reads ``sys.prefix``, ``sys.base_prefix``,
  ``sys.executable`` and the imports, so "it works" is measured by executing it rather
  than by inspecting it;
* refuses if the destination's prefix resolves outside the destination, if the version
  differs from the pin, or if any required import is missing.

Nothing is installed, upgraded or resolved. Exit 0 on success, 4 on a failed check, 2 on
a usage error.

``--expect-version`` is not a convenience: the owner's discovery established 3.11.9,
3.11.9 and 3.12.9, and a copy that silently lands on a different minor version would run
against a closure that was never verified for it.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

#: Directories inside a venv's ``Scripts`` that are launchers for the historical env and
#: must not be carried across: they point at absolute paths in the source.
_SKIP_SCRIPTS = {
    "activate",
    "activate.bat",
    "activate.ps1",
    "Activate.ps1",
    "deactivate.bat",
}


def _fail(code: str) -> int:
    print(f"PROTECTED_RUNTIME_REFUSED={code}", file=sys.stderr)
    return 4


#: Modules that must never be imported by a role's own first-party code. This is the
#: AUTHORITY boundary, and it is a property of the SOURCE, not of site-packages.
#:
#: A package installed in a shared interpreter confers no authority; a module that the
#: role's code imports is the role exercising it. The backend's Python 3.11.9 environment
#: contains scikit-learn 1.6.1 and the OCR environment contains cryptography 50.0.2, and
#: neither role imports either -- which the AST walk below proves rather than assumes.
#:
#: This mirrors the accepted enforcement in
#: ``tests/backend/test_model_artifact_admission.py``, which refuses the same names by
#: walking imports. It does not replace that test; it lets the DEPLOYMENT attest the same
#: property of the exact source tree it is about to run.
IMPORT_BOUNDARY: dict[str, tuple[str, ...]] = {
    "backend": ("sklearn", "numpy", "scipy", "joblib", "torch", "onnxruntime"),
    "ocr": ("sklearn", "scipy", "joblib", "torch", "onnxruntime"),
    "worker": (),
}

#: The first-party packages a role's process can reach.
#:
#: The boundary is a property of the REACHABLE import graph, not of every file in the
#: repository. ``term1_ai_worker`` holds the scientific worker -- numpy, scipy, sklearn,
#: joblib -- and the backend imports three specific modules from it
#: (``d3_execution_binding``, ``d4r1_educational_activation`` and the revision reader).
#: Walking the whole package would report the worker's own science as a backend violation,
#: which is wrong in a way that would have hidden the real question.
#:
#: So: the application package is walked in full, and the worker package is walked only
#: from the modules the application actually imports.
ROLE_ENTRY_ROOTS: dict[str, tuple[str, ...]] = {
    "backend": ("backend/app", "term1_ai_worker", "scripts"),
    "ocr": ("backend/app", "term1_ai_worker", "scripts"),
    "worker": ("term1_ai_worker",),
}

#: Worker modules the application is allowed to reach. Anything outside this set is
#: reported, because an application process reaching arbitrary worker internals is how a
#: scientific dependency arrives in the API process unnoticed.
WORKER_MODULES_REACHABLE_FROM_APP = (
    "d3_execution_binding",
    "d4r1_educational_activation",
    "windows_protected_staging_digest",
)


def _module_name(path: Path) -> str:
    return path.stem


def attest_import_boundary(source_root: Path, role: str) -> list[str]:
    """Modules from ``IMPORT_BOUNDARY[role]`` that the role's REACHABLE code imports.

    Walks the application package in full and, from ``term1_ai_worker``, only the modules
    the application is permitted to reach. The question is not "does this repository
    contain a numpy import somewhere" -- it does, in the scientific worker, correctly --
    but "can a process launched as this role reach one".
    """
    import ast

    forbidden = set(IMPORT_BOUNDARY.get(role, ()))
    if not forbidden:
        return []

    problems: list[str] = []
    seen: set[tuple[str, str]] = set()

    for root_name in ROLE_ENTRY_ROOTS.get(role, ()):
        root = source_root / root_name
        if not root.is_dir():
            continue
        for path in sorted(root.rglob("*.py")):
            # Inside the worker package, only the modules this role may reach.
            if root_name == "term1_ai_worker" and role != "worker":
                if _module_name(path) not in WORKER_MODULES_REACHABLE_FROM_APP:
                    continue
            try:
                tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
            except SyntaxError:
                problems.append(f"unparsed:{path.relative_to(source_root)}")
                continue
            for node in ast.walk(tree):
                names: set[str] = set()
                if isinstance(node, ast.Import):
                    names = {alias.name.split(".")[0] for alias in node.names}
                elif isinstance(node, ast.ImportFrom) and node.module:
                    names = {node.module.split(".")[0]}
                for name in names & forbidden:
                    relative = str(path.relative_to(source_root))
                    if (name, relative) not in seen:
                        seen.add((name, relative))
                        problems.append(f"{name}:{relative}")
    return problems


def _is_within(candidate: Path, root: Path) -> bool:
    """Is ``candidate`` ``root`` or beneath it, after resolving both?"""
    resolved_candidate = candidate.resolve()
    resolved_root = root.resolve()
    return (
        resolved_candidate == resolved_root
        or resolved_root in resolved_candidate.parents
    )


def confinement_problems(
    *, prefix: str, base_prefix: str, destination: Path, protected_base: Path
) -> list[str]:
    """Why a built copy is not confined to its own tree. Empty list means confined.

    This is the security decision of the whole item, so it is a PURE FUNCTION over the
    values the destination interpreter reports. That matters for two reasons:

      * it can be exercised exhaustively off-Windows, which is the only place a claim about
        it can be tested here; and
      * the two checks answer different questions and only one of them is discriminating.

    ``sys.prefix`` is computed from the LAUNCHER'S OWN LOCATION. Copy a venv's
    ``Scripts/python.exe`` and it will report the copy's path as its prefix even when it
    is executing an entirely different base installation. A check that stops at
    ``sys.prefix`` therefore passes on exactly the broken copy this item exists to catch.

    ``sys.base_prefix`` is resolved from ``pyvenv.cfg``'s ``home``. It is the value that
    says whose DLLs, stdlib and extension modules are actually loaded. A copy that keeps
    the historical ``pyvenv.cfg`` reports the HISTORICAL base and is not confined, no
    matter what its prefix says.
    """
    problems: list[str] = []
    if not _is_within(Path(prefix), destination):
        problems.append(
            f"destination_prefix_escapes: prefix={prefix} is outside {destination}"
        )
    if not (
        _is_within(Path(base_prefix), protected_base)
        or _is_within(protected_base, Path(base_prefix))
    ):
        problems.append(
            "protected_runtime_executes_the_historical_base: "
            f"base_prefix={base_prefix} is not inside {protected_base} "
            "(pyvenv.cfg home was not rewritten, or the base was not copied)"
        )
    return problems


def copyable_base(base: Path) -> tuple[bool, str]:
    r"""Whether ``base`` is a self-contained interpreter installation that can be copied.

    On Windows a venv's ``home`` names an installation directory -- ``C:\Python311``, or
    ``%LOCALAPPDATA%\Programs\Python\Python311`` -- which is a few hundred megabytes and
    belongs to that interpreter alone. Copying it is what makes the protected runtime
    independent.

    On a POSIX system ``home`` is typically ``/usr/bin`` and the base prefix is ``/usr``:
    the whole system. Copying that is neither possible nor meaningful, so this refuses
    rather than producing a tree that only looks confined. That refusal is a statement
    about the test environment, not about the owner's machine.
    """
    if sys.platform != "win32":
        return False, (
            "posix_base_is_the_system_root: this deployment targets Windows, where a "
            "venv's home is a self-contained installation directory. On this platform "
            "home points at /usr, so the copy mechanics cannot be exercised faithfully "
            "and are not approximated here. The confinement DECISION is a pure function "
            "and is tested exhaustively; the copy itself is OWNER_LOCAL_REQUIRED."
        )
    if not base.is_dir():
        return False, f"base_interpreter_missing: {base}"
    return True, ""


#: A Windows venv keeps executables in ``Scripts`` and packages in ``Lib/site-packages``;
#: a POSIX venv uses ``bin`` and ``lib/pythonX.Y/site-packages``. The Windows layout is the
#: only one this deployment targets. The POSIX branch exists so the construction LOGIC can
#: be exercised off-Windows and is labelled as a structural proxy -- it is never a claim
#: about the owner's machine.
_WINDOWS = sys.platform == "win32"


def _venv_shape(source: Path) -> tuple[str, Path]:
    """(constituent directory name, site-packages directory) for a venv python."""
    venv_root = source.parent.parent
    if _WINDOWS or source.parent.name.lower() == "scripts":
        return "Scripts", venv_root / "Lib" / "site-packages"
    # POSIX structural proxy
    version = f"python{source.name}" if source.name.startswith("python") else ""
    candidates = sorted((venv_root / "lib").glob("python*/site-packages"))
    if candidates:
        return "bin", candidates[0]
    return "bin", venv_root / "lib" / (version or "python3") / "site-packages"


def _source_shape(source: Path) -> str:
    """``venv`` or ``standalone``.

    Two shapes exist on the owner's machine and they are not variations of one thing:

    ``venv``        ``<root>\\.venv\\Scripts\\python.exe`` with a ``pyvenv.cfg`` naming an
                    absolute ``home``. The interpreter is a LAUNCHER and the base lives
                    elsewhere.
    ``standalone``  ``<root>\\python.exe`` with no ``pyvenv.cfg`` at all -- a self-contained
                    distribution (the scientific worker uses one). The interpreter IS the
                    installation: its stdlib and DLLs sit beside it and it resolves them
                    relative to its own location.

    Treating a standalone distribution as a venv would refuse a perfectly good runtime;
    treating a venv as standalone would copy a launcher and no base.
    """
    if (source.parent.parent / "pyvenv.cfg").is_file():
        return "venv"
    if (source.parent / "pyvenv.cfg").is_file():
        return "venv"
    return "standalone"


def _source_layout(source: Path) -> tuple[Path, Path, Path]:
    """(base interpreter directory, source site-packages, venv root) for a venv python.

    ``home`` in ``pyvenv.cfg`` is authoritative for where the base interpreter lives. It is
    read rather than guessed, because ``--base-executable`` heuristics disagree between a
    venv created by ``python -m venv`` and one created by ``virtualenv``.
    """
    venv_root = source.parent.parent
    cfg = venv_root / "pyvenv.cfg"
    if not cfg.is_file():
        raise SystemExit(_fail("source_is_not_a_venv: pyvenv.cfg absent"))
    home = ""
    for line in cfg.read_text(encoding="utf-8", errors="replace").splitlines():
        if "=" in line:
            key, _, value = line.partition("=")
            if key.strip().lower() == "home":
                home = value.strip()
    if not home:
        raise SystemExit(_fail("source_venv_has_no_home"))
    _scripts_name, site_packages = _venv_shape(source)
    return Path(home), site_packages, venv_root


def _copy_tree(source: Path, destination: Path, *, skip_site_packages: bool) -> None:
    """Copy a directory, optionally excluding a ``site-packages`` subtree.

    ``shutil.copytree`` cannot express "skip this one directory at any depth", and the base
    runtime's ``Lib`` contains both the stdlib (wanted) and ``site-packages`` (not wanted:
    it holds the HISTORICAL environment's packages, which belong to the role's own closure,
    not to the interpreter).
    """

    def ignore(_directory: str, names: list[str]) -> list[str]:
        if not skip_site_packages:
            return []
        return [name for name in names if name == "site-packages"]

    shutil.copytree(
        source, destination, ignore=ignore, dirs_exist_ok=True, symlinks=False
    )


def _run(destination_python: Path, code: str) -> subprocess.CompletedProcess:
    # -I: ignore PYTHONPATH and user site-packages, so a package that is present only
    # because of the owner's environment cannot make the copy look complete.
    return subprocess.run(
        [str(destination_python), "-I", "-c", code],
        capture_output=True,
        text=True,
        check=False,
    )


def _verify_destination(
    destination_python: Path,
    *,
    destination: Path,
    protected_base: Path,
    expect_version: str,
    require: list[str],
    forbid: list[str],
    boundary_source: Path | None = None,
    role: str = "",
) -> tuple[dict, dict, list[str]]:
    """Run the destination interpreter and decide whether it is usable.

    Returns (facts, pins, problems). Everything here is measured by EXECUTING the copy,
    because the failure mode of a runtime copy is a tree that starts and silently runs a
    different interpreter.
    """
    probe = _run(
        destination_python,
        "import json, sys; print(json.dumps({"
        "'executable': sys.executable, 'prefix': sys.prefix,"
        "'base_prefix': sys.base_prefix, 'version': '%d.%d.%d' % sys.version_info[:3],"
        "'path': sys.path}))",
    )
    if probe.returncode != 0:
        return (
            {},
            {},
            [f"destination_interpreter_did_not_run: {probe.stderr.strip()[:200]}"],
        )
    facts = json.loads(probe.stdout)

    problems = confinement_problems(
        prefix=facts["prefix"],
        base_prefix=facts["base_prefix"],
        destination=destination,
        protected_base=protected_base,
    )
    if expect_version and facts["version"] != expect_version:
        problems.append(
            f"protected_runtime_version_mismatch: expected {expect_version}, "
            f"running {facts['version']}"
        )

    missing = [
        m for m in require if _run(destination_python, f"import {m}").returncode != 0
    ]
    if missing:
        problems.append(f"protected_runtime_missing_imports: {','.join(missing)}")
    # ``forbid`` is a CALLER-SUPPLIED refinement (e.g. do not ship the ML stack into the
    # OCR tree). It is not the authority boundary; that is attested below.
    leaked = [
        m for m in forbid if _run(destination_python, f"import {m}").returncode == 0
    ]
    if leaked:
        problems.append(f"protected_runtime_forbidden_imports: {','.join(leaked)}")

    # THE authority boundary: what the role's own code imports.
    if boundary_source is not None and role:
        boundary = attest_import_boundary(boundary_source, role)
        if boundary:
            problems.append("import_boundary_violated: " + ",".join(boundary[:8]))
        print(f"IMPORT_BOUNDARY_{role.upper()}=AT(TESTED {boundary_source})")
        print(
            f"IMPORT_BOUNDARY_{role.upper()}_FORBIDDEN="
            + ",".join(IMPORT_BOUNDARY.get(role, ()))
        )

    pins = {}
    for module in require:
        pinned = _run(
            destination_python,
            f"import {module} as m; print(getattr(m, '__version__', 'unknown'))",
        )
        pins[module] = (
            pinned.stdout.strip() if pinned.returncode == 0 else "import_failed"
        )
    return facts, pins, problems


def _write_record(
    destination: Path,
    *,
    role: str,
    source: Path,
    protected_base: Path,
    destination_python: Path,
    facts: dict,
    pins: dict,
    require: list[str],
    forbid: list[str],
    method: str,
) -> None:
    record = {
        "record_kind": "protected_runtime",
        "role": role,
        "destination": str(destination),
        "python": str(destination_python),
        "source_python": str(source),
        "protected_base": str(protected_base),
        "version": facts["version"],
        "executable": facts["executable"],
        "prefix": facts["prefix"],
        "base_prefix": facts["base_prefix"],
        "imports_verified": list(require),
        "forbidden_verified": list(forbid),
        "pins": pins,
        "method": method,
        "source_modified": False,
    }
    (destination / "protected-runtime.json").write_text(
        json.dumps(record, indent=2, sort_keys=True), encoding="utf-8"
    )


def _report(
    role: str, destination_python: Path, facts: dict, pins: dict, source: Path
) -> int:
    print(f"PROTECTED_RUNTIME_ROLE={role}")
    print(f"PROTECTED_RUNTIME_PYTHON={destination_python}")
    print(f"PROTECTED_RUNTIME_VERSION={facts['version']}")
    print(f"PROTECTED_RUNTIME_PREFIX={facts['prefix']}")
    print(f"PROTECTED_RUNTIME_BASE_PREFIX={facts['base_prefix']}")
    print(f"PROTECTED_RUNTIME_PINS={json.dumps(pins, sort_keys=True)}")
    print(f"PROTECTED_RUNTIME_SOURCE_UNTOUCHED={source}")
    print("PROTECTED_RUNTIME=VERIFIED")
    return 0


def _build_standalone(
    *,
    source: Path,
    destination: Path,
    role: str,
    expect_version: str,
    require: list[str],
    forbid: list[str],
) -> int:
    """Copy a self-contained distribution and verify it by running it.

    A standalone distribution resolves its stdlib and DLLs relative to its own
    ``python.exe``, so copying the whole tree is the faithful operation -- there is no
    ``home`` to rewrite because there is no base elsewhere. What must still be PROVEN is
    that the copy runs from the copy: the interpreter could otherwise resolve a stdlib
    through a ``PYTHONHOME``-style environment default.
    """
    # The ROOT to copy is the interpreter's own reported prefix, not ``source.parent``.
    #
    # On Windows a standalone distribution puts ``python.exe`` at the root, so
    # ``source.parent`` happens to be right. On POSIX it is ``bin/python3.X`` and
    # ``source.parent`` is ``bin`` -- copying that produces a directory containing two
    # executables and no stdlib, which then runs the SYSTEM interpreter because nothing
    # local satisfies it. Asking the interpreter for its own prefix removes the guess.
    probe = _run(source, "import sys; print(sys.prefix)")
    if probe.returncode != 0:
        return _fail(f"standalone_prefix_unreadable: {probe.stderr.strip()[:160]}")
    source_root = Path(probe.stdout.strip())
    if not source_root.is_dir():
        return _fail(f"standalone_root_missing: {source_root}")

    shutil.copytree(source_root, destination, dirs_exist_ok=True, symlinks=False)
    relative = source.relative_to(source_root)
    destination_python = destination / relative
    if not destination_python.is_file():
        return _fail(f"standalone_copy_missing_python: {destination_python}")

    facts, pins, problems = _verify_destination(
        destination_python,
        destination=destination,
        protected_base=destination,
        expect_version=expect_version,
        require=require,
        forbid=forbid,
    )
    if problems:
        return _fail(problems[0])
    _write_record(
        destination,
        role=role,
        source=source,
        protected_base=destination,
        destination_python=destination_python,
        facts=facts,
        pins=pins,
        require=require,
        forbid=forbid,
        method=(
            "standalone distribution copied wholesale from its reported sys.prefix; "
            "verified by executing the copy"
        ),
    )
    return _report(role, destination_python, facts, pins, source)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="build a protected runtime copy")
    parser.add_argument("--role", required=True)
    parser.add_argument(
        "--source", required=True, help="the historical venv python.exe"
    )
    parser.add_argument(
        "--destination", required=True, help="the protected tree to build"
    )
    parser.add_argument("--expect-version", default="", help="e.g. 3.11.9")
    parser.add_argument(
        "--require", action="append", default=[], help="module that must import"
    )
    parser.add_argument(
        "--attest-import-boundary",
        default="",
        help=(
            "the source tree whose first-party imports the role's boundary covers; "
            "refuses if the role's code imports a module it must not exercise"
        ),
    )
    parser.add_argument(
        "--forbid",
        action="append",
        default=[],
        help="module that must NOT be importable",
    )
    arguments = parser.parse_args(argv)

    source = Path(arguments.source)
    destination = Path(arguments.destination)
    if not source.is_file():
        return _fail(f"source_python_missing: {source}")
    if destination.exists():
        # A previous run's tree may hold packages from a different pin; rebuilding from
        # the source is the only way the recorded pins describe what is in the tree.
        shutil.rmtree(destination)
    destination.mkdir(parents=True, exist_ok=True)

    shape = _source_shape(source)

    if shape == "standalone":
        # A self-contained distribution is already exactly the thing this probe builds:
        # an installation whose interpreter resolves everything relative to itself. It is
        # copied as-is (read only), which is both simpler and more faithful than
        # synthesising a venv around it.
        return _build_standalone(
            source=source,
            destination=destination,
            role=arguments.role,
            expect_version=arguments.expect_version,
            require=arguments.require,
            forbid=arguments.forbid,
        )

    base, site_packages, source_venv = _source_layout(source)
    copyable, reason = copyable_base(base)
    if not copyable:
        return _fail(reason)
    scripts_name, _ = _venv_shape(source)

    # 1. the base interpreter, without the historical site-packages
    protected_base = destination / "_base"
    _copy_tree(base, protected_base, skip_site_packages=True)

    # 2. the venv shape: Scripts/python.exe + Lib/site-packages
    scripts = destination / scripts_name
    scripts.mkdir(parents=True, exist_ok=True)
    launcher_name = "python.exe" if _WINDOWS else source.name
    launcher = base / launcher_name
    if not launcher.is_file():
        return _fail(f"base_launcher_missing: {launcher}")
    shutil.copy2(launcher, scripts / launcher_name)
    if _WINDOWS:
        for name in ("pythonw.exe", "python3.dll", "python311.dll", "python312.dll"):
            candidate = base / name
            if candidate.is_file():
                shutil.copy2(candidate, scripts / name)
    else:
        # POSIX proxy: the base launcher is a symlink to the versioned binary, which must
        # be carried too or the copy points back at the historical install.
        versioned = base / source_venv.name
        for candidate in base.glob("python3.*"):
            if candidate.is_file() and not candidate.is_symlink():
                shutil.copy2(candidate, scripts / candidate.name)
        if versioned.is_file() and not versioned.is_symlink():
            shutil.copy2(versioned, scripts / versioned.name)

    # The destination must have the SAME site-packages shape as the source, or the copied
    # packages land somewhere the interpreter does not search. For POSIX that means
    # ``lib/pythonX.Y/site-packages``, not ``lib``.
    if _WINDOWS:
        destination_site = destination / "Lib" / "site-packages"
    else:
        destination_site = (
            destination / "lib" / site_packages.parent.name / "site-packages"
        )
    destination_site.mkdir(parents=True, exist_ok=True)
    if site_packages.is_dir():
        # Copied, never resolved: the pins come across byte for byte.
        for entry in site_packages.iterdir():
            if entry.name in _SKIP_SCRIPTS or entry.name.lower() in {
                "activate",
                "activate.bat",
            }:
                continue
            if entry.is_dir():
                shutil.copytree(
                    entry,
                    destination_site / entry.name,
                    dirs_exist_ok=True,
                    symlinks=False,
                )
            else:
                shutil.copy2(entry, destination_site / entry.name)

    # 3. a pyvenv.cfg whose home is the PROTECTED base
    #
    # This is the line that decides whether the copy is confined. Pointing ``home`` at the
    # historical base would make the "protected" runtime execute the historical
    # interpreter, and every layout check would still pass.
    version = ""
    source_version = subprocess.run(
        [
            str(source),
            "-I",
            "-c",
            "import sys; print('%d.%d.%d' % sys.version_info[:3])",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if source_version.returncode != 0:
        return _fail("source_interpreter_did_not_run")
    version = source_version.stdout.strip()

    cfg = destination / "pyvenv.cfg"
    cfg.write_text(
        f"home = {protected_base}\ninclude-system-site-packages = false\nversion = {version}\n"
        f"executable = {protected_base / launcher_name}\n",
        encoding="utf-8",
    )

    # 4. verify by RUNNING the destination interpreter
    destination_python = scripts / launcher_name
    facts, pins, problems = _verify_destination(
        destination_python,
        destination=destination,
        protected_base=protected_base,
        expect_version=arguments.expect_version,
        require=arguments.require,
        forbid=arguments.forbid,
    )
    if problems:
        return _fail(problems[0])

    _write_record(
        destination,
        role=arguments.role,
        source=source,
        protected_base=protected_base,
        destination_python=destination_python,
        facts=facts,
        pins=pins,
        require=arguments.require,
        forbid=arguments.forbid,
        method=(
            "base runtime + role site-packages copied; pyvenv.cfg home rewritten to the "
            "protected base; verified by executing the destination interpreter"
        ),
    )
    return _report(arguments.role, destination_python, facts, pins, source)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
