"""V13-R4/F02 — undefined-name static analysis over the reachable campaign modules.

The owner's native campaign refused with ``NameError`` at the N3 control. A single missing
import is not an interesting finding; the interesting question is whether it was the only
one. This module answers that with an analyzer that has no new dependency
(:mod:`tools.undefined_names`, ``ast`` + ``builtins`` only) and that is tuned to
under-report rather than to invent defects.

Two tests:

* the whole production tree is clean right now, and stays clean;
* the analyzer actually detects a planted defect of the same class (otherwise a green
  result would prove nothing).
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools import undefined_names  # noqa: E402

#: Every module a native campaign run can reach. Not "everything in the tree": the
#: campaign's own import graph, plus the Windows-only branches underneath it.
REACHABLE_MODULES = (
    "term1_ai_worker/empirical_campaign.py",
    "term1_ai_worker/empirical_native_context.py",
    "term1_ai_worker/empirical_runner.py",
    "term1_ai_worker/empirical_connected.py",
    "term1_ai_worker/empirical_ledger.py",
    "term1_ai_worker/empirical_declaration.py",
    "term1_ai_worker/empirical_result.py",
    "term1_ai_worker/empirical_verification.py",
    "term1_ai_worker/empirical_candidate.py",
    "term1_ai_worker/empirical_issuance.py",
    "term1_ai_worker/empirical_authority.py",
    "term1_ai_worker/a2_seam_native_runner.py",
    "term1_ai_worker/a2_seam_evidence.py",
    "term1_ai_worker/n3_kill_on_close.py",
    "term1_ai_worker/windows_protected_staging.py",
    "term1_ai_worker/windows_stage_security.py",
    "term1_ai_worker/windows_stage_worker_probe.py",
    "term1_ai_worker/a2_seam.py",
    "term1_ai_worker/a2_seam_trust.py",
    "term1_ai_worker/a2_test_only_entry.py",
    "term1_ai_worker/strict_json.py",
    "term1_ai_worker/manifest_evidence.py",
)


def test_no_undefined_names_in_any_reachable_production_module():
    """The gate. Every candidate is reported by module:line, not just the count."""
    problems = []
    for name in REACHABLE_MODULES:
        for finding in undefined_names.findings(ROOT / name):
            problems.append(f"{name}:{finding['line']}: {finding['name']!r} "
                            f"in {finding['scope']}")
    assert problems == [], "undefined names reachable from the native campaign:\n" + \
        "\n".join(problems)


def test_the_whole_term1_worker_tree_is_clean():
    """Wider than the campaign's import graph, because Windows-only paths hide here."""
    problems = []
    for name in undefined_names.repository_modules(ROOT):
        for finding in undefined_names.findings(name):
            problems.append(f"{name}:{finding['line']}: {finding['name']!r}")
    assert problems == [], "\n".join(problems)


def test_the_analyzer_detects_the_confirmed_defect_class(tmp_path):
    """A planted defect, so a green gate cannot be a green no-op.

    This is the shape of the owner's failure: a production function using a stdlib module
    the module never imported, on its DEFAULT argument path.
    """
    module = tmp_path / "planted.py"
    module.write_text(
        "def spawn(executable=None):\n"
        "    return Path(executable or sys.executable)\n", encoding="utf-8")
    found = {finding["name"] for finding in undefined_names.findings(module)}
    # ``sys`` is the defect; ``Path`` is a second, deliberate one (no import either)
    assert found == {"sys", "Path"}

    # a properly imported name is NOT reported: the analyzer does not cry wolf
    module.write_text(
        "import sys\n"
        "from pathlib import Path\n"
        "def spawn(executable=None):\n"
        "    return Path(executable or sys.executable)\n", encoding="utf-8")
    assert undefined_names.findings(module) == []


def test_local_bindings_and_comprehension_scopes_are_understood(tmp_path):
    """The analyzer's approximations, pinned so a future edit cannot make it noisy."""
    module = tmp_path / "scope.py"
    module.write_text(
        "def f(items):\n"
        "    total = 0\n"
        "    for item in items:\n"
        "        total += item\n"
        "    doubled = [entry * 2 for entry in items]\n"
        "    with open('x') as handle:\n"
        "        total += len(handle.read())\n"
        "    try:\n"
        "        total += 1\n"
        "    except ValueError as error:\n"
        "        total += bool(error)\n"
        "    def inner(value):\n"
        "        return value + 1\n"
        "    return total + len(doubled) + inner(1)\n", encoding="utf-8")
    assert undefined_names.findings(module) == []


def test_a_missing_import_inside_a_class_method_is_reported(tmp_path):
    """Class and method scopes are walked, not skipped."""
    module = tmp_path / "klass.py"
    module.write_text(
        "class Engine:\n"
        "    def run(self, raw):\n"
        "        return json.dumps(raw)\n", encoding="utf-8")
    found = undefined_names.findings(module)
    assert [item["name"] for item in found] == ["json"]
    assert found[0]["scope"] == "function:run"


@pytest.mark.parametrize("module", REACHABLE_MODULES)
def test_each_reachable_module_parses_with_the_stdlib_ast(module):
    """A parse failure would silently satisfy a "no findings" assertion."""
    source = (ROOT / module).read_text(encoding="utf-8")
    tree = ast.parse(source)
    assert isinstance(tree, ast.Module)
    assert tree.body, module
