"""Run the Term 1 backend locally on 127.0.0.1 with the demo environment.

Single worker on purpose: the C1 rate limiting and idempotency bookkeeping are
per-process, and the demo is not a deployment.

    python delivery/term1-shell/scripts/run_demo_backend.py            # port 8000
    python delivery/term1-shell/scripts/run_demo_backend.py --port 8010

The secrets are read from ``.env.demo`` (created by ``setup_demo.py``) and are
passed to the process environment only. Nothing is written by this script.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

DELIVERY = Path(__file__).resolve().parents[1]
ROOT = DELIVERY.parents[1]
ENV_FILE = ROOT / ".env.demo"


def load_env() -> dict[str, str]:
    if not ENV_FILE.exists():
        raise SystemExit(
            f"{ENV_FILE.name} not found - run delivery/term1-shell/scripts/setup_demo.py first."
        )
    values: dict[str, str] = {}
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            values[key.strip()] = value.strip()
    return values


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", default="127.0.0.1", help="bind address (keep it loopback)")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)

    env = dict(os.environ)
    env.update(load_env())
    env.setdefault(
        "CARDIOASSIST_DATABASE_URL",
        f"sqlite:///{(ROOT / 'var' / 'demo' / 'cardioassist_demo.sqlite3').as_posix()}",
    )
    print(f"Term 1 demo backend: http://{args.host}:{args.port}")
    print(f"  OpenAPI: http://{args.host}:{args.port}/openapi.json")
    print(f"  database: {env['CARDIOASSIST_DATABASE_URL']}")
    print("  Ctrl+C to stop. This is a local demo, not a deployment.")
    return subprocess.call(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "backend.app.main:app",
            "--host",
            args.host,
            "--port",
            str(args.port),
            "--workers",
            "1",
        ],
        cwd=ROOT,
        env=env,
    )


if __name__ == "__main__":
    raise SystemExit(main())
