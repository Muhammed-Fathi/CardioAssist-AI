"""The integrated verification entry point is executable and stays honest.

``scripts/verify_term1_integrated.py`` is the reproducible evidence for the ten
areas the integration return lists. These tests keep it from rotting: the area
list is pinned, the CLI runs end to end, and the report is machine readable.
They never assert that the *whole* run passed (that is the script's own job);
they assert that the script still covers all ten areas.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts/verify_term1_integrated.py"

EXPECTED_AREAS = (
    "sources",
    "migration",
    "preservation",
    "parity",
    "triggers",
    "barrier",
    "startup",
    "routes",
    "contracts",
    "workflow",
)


def _module():
    import importlib.util

    spec = importlib.util.spec_from_file_location("verify_term1_integrated", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    # dataclasses resolve their annotations through ``sys.modules``, so the
    # module must be registered under its own name before execution.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_the_script_covers_the_ten_returned_areas():
    module = _module()
    assert tuple(name for name, _title, _function in module.AREAS) == EXPECTED_AREAS
    assert len(module.AREAS) == 10


def test_the_script_targets_the_actual_head_and_sources():
    module = _module()
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    heads = tuple(
        sorted(
            ScriptDirectory.from_config(
                Config(str(ROOT / "alembic.ini"))
            ).get_heads()
        )
    )
    assert heads == (module.HEAD_REVISION,)
    assert module.PARENT_REVISION == "20261201_09"
    assert module.RESERVED_SUCCESSOR == "20261202_11"
    # The reserved successor must NOT be a graph revision.
    assert module.RESERVED_SUCCESSOR != module.HEAD_REVISION
    assert set(module.SOURCES) == {"c2_accepted", "arena1_a1", "arena2_c3_candidate"}


def test_the_script_runs_end_to_end_for_a_cheap_area_selection(tmp_path):
    report = tmp_path / "report.json"
    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--only",
            "sources,workflow",
            "--json",
            str(report),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
        timeout=900,
    )
    assert completed.returncode == 0, completed.stdout[-4000:] + completed.stderr[-2000:]
    document = json.loads(report.read_text(encoding="utf-8"))
    assert document["passed"] is True
    assert [area["area"] for area in document["areas"]] == ["sources", "workflow"]
    assert "Disposable databases only" in document["note"]
    for area in document["areas"]:
        assert area["passed"] is True
        assert area["observations"], area["area"]


def test_the_script_refuses_an_unknown_area(tmp_path):
    completed = subprocess.run(
        [sys.executable, str(SCRIPT), "--only", "not_an_area"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
        timeout=300,
    )
    assert completed.returncode != 0
    assert "unknown area" in completed.stderr
