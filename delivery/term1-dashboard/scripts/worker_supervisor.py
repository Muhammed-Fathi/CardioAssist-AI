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

It drives the SAME reviewed entry point the backend runbook's §4b generates,
``$WorkRoot\\run_worker.py``, which builds ``admitted_context()`` (revision ->
admission -> activation -> artifact, refusing before any bundle byte is read)
and then serves. That script is passed in with ``--worker-script`` because its
path is machine-specific. The worker never runs as a bare module: the module has
no ``__main__``, so ``python -m term1_ai_worker.d4r1_educational_worker`` exits
immediately without serving anything.

Usage, against the owner's existing worker venv::

    python scripts/worker_supervisor.py ^
        --worker-python "C:\\cai\\venv-worker\\Scripts\\python.exe" ^
        --worker-script "C:\\cai\\work\\run_worker.py" ^
        --max-workers 50

Stop with Ctrl-C. Every worker is a fresh process, so a crash in one cannot poison
the next.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


#: The line ``run_worker.py`` prints once the socket is bound and serving. It is the
#: only positive evidence this supervisor can obtain that a worker actually came up,
#: and it is why exit status alone is not enough (see ``main``).
LISTENING_MARKER = "worker listening on"


def _spawn(worker_python: str, worker_script: str) -> subprocess.Popen:
    """Start ONE worker through the reviewed entry point, unmodified.

    The port is not passed here: ``run_worker.py`` reads ``CAI_WORKER_PORT`` from
    its environment (backend runbook §4b), so the operator sets it once and every
    generation inherits it.

    ``stdout`` is piped so this process can see the listening banner; the child is
    otherwise untouched -- same interpreter, same script, same environment.

    On POSIX the child is given its own process group, so the operator's Ctrl-C
    reaches only this supervisor, which then shuts the child down in order. Without
    that, the terminal signal would kill the supervisor and could leave the worker
    running -- an orphan holding the port and the token.
    """
    options: dict[str, object] = {}
    if os.name == "posix":
        options["start_new_session"] = True
    return subprocess.Popen(
        [worker_python, worker_script],
        cwd=str(ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        **options,
    )


def _drain(child: subprocess.Popen, seen: dict[str, bool]) -> None:
    """Forward the child's output and note whether it ever announced listening."""
    if child.stdout is None:
        return
    for line in child.stdout:
        if LISTENING_MARKER in line:
            seen["listening"] = True
        sys.stdout.write("    " + line)
    sys.stdout.flush()


def _shutdown(child: subprocess.Popen) -> None:
    """Stop a child we started, in order, so nothing is left holding the port."""
    if child.poll() is not None:
        return
    child.terminate()
    try:
        child.wait(timeout=15)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait(timeout=15)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--worker-python",
        required=True,
        help="the owner's existing worker interpreter, e.g. C:\\cai\\venv-worker\\Scripts\\python.exe",
    )
    parser.add_argument(
        "--worker-script",
        required=True,
        help="the reviewed run_worker.py from the backend runbook §4b "
        "(reads CAI_WORKER_PORT, CAI_ADMISSION_PATH, CAI_BUNDLE_DIR, "
        "CAI_DEPLOYMENT_ID, CAI_TOKEN_PATH from its environment)",
    )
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
    if not Path(arguments.worker_script).exists():
        print(f"error: no worker script at {arguments.worker_script}", file=sys.stderr)
        return 2

    port = os.environ.get("CAI_WORKER_PORT") or "(unset: set CAI_WORKER_PORT)"
    print(
        f"worker supervisor: CAI_WORKER_PORT={port}, "
        f"max {arguments.max_workers} processes, Ctrl-C to stop"
    )

    started = 0
    failed = 0
    served = 0
    child: subprocess.Popen | None = None
    try:
        while started < arguments.max_workers:
            seen = {"listening": False}
            child = _spawn(arguments.worker_python, arguments.worker_script)
            started += 1
            print(f"[{started}/{arguments.max_workers}] worker pid {child.pid} up")

            # The worker exits by itself after one execution. Read its output as it
            # goes, so the operator sees the real reason rather than only a number.
            _drain(child, seen)
            code = child.wait()

            # A ZERO EXIT IS NOT EVIDENCE THAT A WORKER SERVED.
            #
            # The worker also exits 0 when it never bound at all, and an operator
            # reading only "exited 0" would record a served assessment that did not
            # happen. The only positive evidence available here is the listening
            # banner, so its absence is reported as a FAILURE even when the exit
            # status is 0.
            if seen["listening"]:
                served += 1
                verdict = "LISTENED"
            else:
                failed += 1
                verdict = "NEVER_LISTENED"
            print(
                f"[{started}/{arguments.max_workers}] worker pid {child.pid} "
                f"exited {code} {verdict}"
            )
            if not seen["listening"]:
                print(
                    f"    FAILURE: pid {child.pid} never announced listening, so it "
                    "served nothing. Read the lines above for the cause; do not "
                    "record this assessment as served.",
                    file=sys.stderr,
                )

            # The worker drains the request stream before closing, so it leaves
            # no TIME_WAIT on its own port and the next generation binds
            # immediately. This gap is only a moment for the kernel to finish
            # tearing the process down; it is NOT a substitute for that drain.
            time.sleep(0.25)
        print(
            "worker supervisor: reached --max-workers; "
            f"{served} worker(s) listened, {failed} failed to start; "
            "restart it to continue serving"
        )
        # A session where NOTHING came up is a failed session, not a quiet one.
        return 0 if failed == 0 else 1
    except KeyboardInterrupt:
        print("\nworker supervisor: interrupted by operator")
        if child is not None:
            _shutdown(child)
            print(f"worker pid {child.pid} stopped; no worker left running")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
