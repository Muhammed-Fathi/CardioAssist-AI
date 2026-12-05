"""Shared fixtures for the dashboard test suite.

The dashboard is a *standalone* deliverable: it lives under
``delivery/term1-dashboard`` and is not on the repository import path, so the
tests put it there explicitly. Nothing here imports the backend, the AI package
or the worker.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
DASHBOARD_ROOT = REPO_ROOT / "delivery" / "term1-dashboard"

if str(DASHBOARD_ROOT) not in sys.path:
    sys.path.insert(0, str(DASHBOARD_ROOT))


@pytest.fixture(scope="session")
def dashboard_root() -> Path:
    return DASHBOARD_ROOT


@pytest.fixture(scope="session")
def ibee_fixtures():
    """The dashboard's pinned-fixture accessors (``term1_dashboard.ibee.fixtures``)."""
    from term1_dashboard.ibee import fixtures

    return fixtures


@pytest.fixture(scope="session")
def contract():
    """The contract validator and patient-boundary gates."""
    from term1_dashboard.ibee import contract as module

    return module


@pytest.fixture(scope="session")
def catalog():
    """The centralised UI message catalog."""
    from term1_dashboard.i18n import catalog as module

    return module


@pytest.fixture(scope="session")
def fixtures_module():
    from term1_dashboard.ibee import fixtures

    return fixtures


@pytest.fixture(scope="session")
def contract_module():
    from term1_dashboard.ibee import contract

    return contract


@pytest.fixture(scope="session")
def catalog_module():
    from term1_dashboard.i18n import catalog

    return catalog
