"""Keep a one-shot educational worker available for successive assessments.

The problem this solves
-----------------------
``term1_ai_worker/d4r1_educational_worker.py`` is **one-shot by design**: it serves
exactly one execution, schedules ``self.server.shutdown`` and exits. That isolation
is a security property and must not be weakened.

The consequence is operational. A connected dashboard submitting a second
assessment finds no worker and gets
``INFERENCE_UNAVAILABLE / real_ai_not_authorized`` — not because anything is
broken, but because the worker that served the first assessment has correctly
exited. Requiring an operator to notice and start a fresh worker between
submissions is exactly the undisclosed manual intervention the runbook must not
depend on.

What this script does — and does not do
---------------------------------------
It supervises the EXISTING worker binary as an unmodified child process: when a
worker exits having served its one execution, another is started on the same port.
It never imports the worker, never calls into it, and never changes its one-shot
behaviour. From the worker's point of view it is simply started once per
assessment, which is what it was built for.

It deliberately does NOT:
  * grant or imply any authorization — the worker still requires its configured
    URL and 64-hex token, and the backend still refuses without them;
  * retry a refusal — if the backend refuses before dispatch, no worker is needed
    and none is started beyond the standing one;
  * run the model itself.

Usage, against the owner's existing worker venv::

    python scripts/worker_supervisor.py ^
        --worker-python "C:\\cai\\venv-worker\\Scripts\\python.exe" ^
        --port 8099 --max-workers 50

Stop with Ctrl-C. Every worker is a fresh process, so a crash in one cannot poison
the next.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def _spawn(worker_python: str, port: int) -> subprocess.Popen:
    """Start ONE worker. Unmodified module, unmodified arguments."""
    return subprocess.Popen(
        [
            worker_python,
            "-m",
            "term1_ai_worker.d4r1_educational_worker",
            "--port",
            str(port),
        ],
        cwd=str(ROOT),
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--worker-python",
        required=True,
        help="the owner's existing worker interpreter, e.g. C:\\cai\\venv-worker\\Scripts\\python.exe",
    )
    parser.add_argument("--port", type=int, default=8099)
    parser.add_argument(
        "--max-workers",
        type=int,
        default=25,
        help="upper bound on worker processes for this session (a safety rail, not a limit on assessments)",
    )
    arguments = parser.parse_args()

    if not Path(arguments.worker_python).exists():
        print(f"error: no interpreter at {arguments.worker_python}", file=sys.stderr)
        return 2

    print(
        f"worker supervisor: port {arguments.port}, "
        f"max {arguments.max_workers} processes, Ctrl-C to stop"
    )

    started = 0
    try:
        while started < arguments.max_workers:
            child = _spawn(arguments.worker_python, arguments.port)
            started += 1
            print(f"[{started}/{arguments.max_workers}] worker pid {child.pid} up")

            # The worker exits by itself after one execution. Wait for that, then
            # stand the next one up. A non-zero exit is reported but does not stop
            # the supervisor: one bad run must not take the whole session down.
            code = child.wait()
            print(f"[{started}/{arguments.max_workers}] worker pid {child.pid} exited {code}")

            # A small gap so the listening socket is released before rebinding.
            time.sleep(0.5)
        print(
            "worker supervisor: reached --max-workers; restart it to continue serving"
        )
        return 0
    except KeyboardInterrupt:
        print("\nworker supervisor: interrupted by operator")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
