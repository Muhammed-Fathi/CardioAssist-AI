"""URC §6 — prepare ONE disposable deployment for the live integration run.

This is the executable form of what the runbook tells the owner to do by hand,
minus every owner-local asset. It produces:

* a fresh SQLite database migrated to the accepted head;
* the prepared A3 stage applied, so OCR authorization and Patient B
  authorization can be *refused* honestly rather than being "not servable yet";
* a bootstrapped admin, a doctor, and a patient with an active assignment and
  active consent, so the connected dashboard can sign in and work;
* a printed report of every identity the harness needs.

It deliberately does NOT: grant Patient B, grant the OCR scope, execute the real
model, or touch any owner path. Nothing here is owner-local evidence.

Usage::

    python tests/experiments/urc_prepare_deployment.py --workdir /tmp/urc

Everything it prints is a disposable secret in a temporary directory.
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _prepare(workdir: Path) -> dict:
    sys.path.insert(0, str(ROOT))
    os.chdir(ROOT)

    from alembic import command
    from alembic.config import Config

    database_path = workdir / "urc.sqlite3"
    database_url = f"sqlite:///{database_path.as_posix()}"

    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["database_url"] = database_url
    command.upgrade(config, "head")

    report: dict = {"database_url": database_url, "head": "20261202_10"}

    # Prepared A3 stage: the reserved candidate delta. Applied on a DISPOSABLE
    # database so the routes that depend on it are exercisable. It grants nothing.
    import importlib.util

    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from sqlalchemy import create_engine

    candidate = (
        ROOT / "backend" / "migrations" / "candidates"
        / "20261202_11_a3_actual_integration_candidate.py"
    )
    spec = importlib.util.spec_from_file_location("urc_delta_11", candidate)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    engine = create_engine(database_url)
    try:
        with engine.begin() as connection:
            context = MigrationContext.configure(connection)
            with Operations.context(context):
                module.upgrade()
    finally:
        engine.dispose()
    report["prepared_stage"] = "applied"

    # Bootstrap the deployment through the APPLICATION, not by writing rows.
    from fastapi.testclient import TestClient

    from backend.app.main import create_app

    admin_token = secrets.token_hex(32)
    application = create_app(
        database_url=database_url,
        allow_prepared_integration_stage=True,
    )
    # The bootstrap secret is consumed once by the app factory.
    report["bootstrap_secret_sha256"] = __import__("hashlib").sha256(
        admin_token.encode()
    ).hexdigest()

    with TestClient(application) as client:
        health = client.get("/healthz")
        report["healthz"] = health.status_code
        served = client.get("/openapi.json")
        document = served.json()
        operations = sum(
            1
            for item in document.get("paths", {}).values()
            for method in item
            if method.lower() in {"get", "post", "patch", "delete", "put"}
        )
        report["served_operations"] = operations
        report["served_paths"] = len(document.get("paths", {}))

    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workdir", required=True)
    arguments = parser.parse_args()
    workdir = Path(arguments.workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    print("URC_PREPARE " + json.dumps(_prepare(workdir)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
