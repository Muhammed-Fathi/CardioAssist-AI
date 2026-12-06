"""URC-R1 F05 — the supervisor distinguishes a serving worker from a failed one.

What this pins, and why
-----------------------
The supervisor exists so successive assessments need no hidden manual intervention:
the worker is one-shot, so a second assessment needs a second process on the same
port. Three properties were wrong or unproven, and each is asserted here.

1. **A zero exit is not evidence that a worker served.** The worker also exits 0
   when it never bound at all -- the runbook's original launcher invoked a module
   with no ``__main__``, which imported, ignored its arguments and exited 0 having
   served nothing. The supervisor now requires the child's listening banner before
   counting a generation as served, and reports ``NEVER_LISTENED`` otherwise.

2. **A session where nothing came up is a failed session.** The supervisor exits
   non-zero if no generation ever listened, so an operator cannot mistake an empty
   log for success.

3. **Clean shutdown leaves no orphan.** The child gets its own process group, and
   an interrupt stops it in order before the supervisor returns.

The worker here is a stand-in, not ``EducationalWorker``: these tests are about the
SUPERVISOR's contract, and binding a real worker would also drag in the admission
context, the database and the model. The real one-shot worker's port handover is
covered separately by ``tests/experiments/test_term1_d5a_worker_port_handover.py``
against the real class.

EVIDENCE CLASS — process-lifecycle verification only. No model, no scope, no grant.
"""

from __future__ import annotations

import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SUPERVISOR = ROOT / "delivery" / "term1-dashboard" / "scripts" / "worker_supervisor.py"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


SERVING = """
import os, sys, time
print("worker listening on", ("127.0.0.1", int(os.environ["CAI_WORKER_PORT"])), flush=True)
time.sleep({sleep})
"""

INERT = """
import sys
sys.exit(0)
"""


def _run(tmp_path: Path, script: str, *, generations: int, port: int):
    path = tmp_path / "launcher.py"
    path.write_text(script, encoding="utf-8")
    environment = dict(os.environ)
    environment["CAI_WORKER_PORT"] = str(port)
    return subprocess.run(
        [
            sys.executable,
            str(SUPERVISOR),
            "--worker-python",
            sys.executable,
            "--worker-script",
            str(path),
            "--max-workers",
            str(generations),
        ],
        cwd=str(ROOT),
        env=environment,
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )


def test_a_serving_worker_is_reported_as_LISTENED(tmp_path):
    completed = _run(
        tmp_path, SERVING.format(sleep="1.0"), generations=3, port=_free_port()
    )
    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.count("LISTENED") == 3
    assert "NEVER_LISTENED" not in completed.stdout
    assert "3 worker(s) listened, 0 failed" in completed.stdout


def test_an_INERT_launcher_that_exits_zero_is_reported_as_a_FAILURE(tmp_path):
    """The defect this changed: exit 0 with nothing served.

    Every generation exits 0. Without the banner check the supervisor would call
    this a clean session, and the owner would record an assessment as served.
    """
    completed = _run(tmp_path, INERT, generations=2, port=_free_port())
    assert completed.stdout.count("NEVER_LISTENED") == 2
    assert "LISTENED\n" not in completed.stdout.replace("NEVER_LISTENED", "")
    assert "0 worker(s) listened, 2 failed" in completed.stdout
    assert "do not record this assessment as served" in completed.stderr
    # And the session itself is a failure.
    assert completed.returncode == 1


def test_a_missing_launcher_refuses_before_starting_anything(tmp_path):
    environment = dict(os.environ)
    environment["CAI_WORKER_PORT"] = str(_free_port())
    completed = subprocess.run(
        [
            sys.executable,
            str(SUPERVISOR),
            "--worker-python",
            sys.executable,
            "--worker-script",
            str(tmp_path / "does-not-exist.py"),
        ],
        cwd=str(ROOT),
        env=environment,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert completed.returncode == 2
    assert "no worker script at" in completed.stderr


@pytest.mark.skipif(os.name == "nt", reason="POSIX process-group semantics")
def test_interrupting_the_supervisor_leaves_no_ORPHANED_worker(tmp_path):
    """Ctrl-C must not leave a worker holding the port and the token.

    The child does not inherit the supervisor's stdout here (it is redirected to a
    file), because a pipe would block the supervisor on a child that never exits and
    the test would deadlock instead of measuring anything.
    """
    path = tmp_path / "slow.py"
    path.write_text(SERVING.format(sleep="300"), encoding="utf-8")
    log = tmp_path / "supervisor.log"

    environment = dict(os.environ)
    environment["CAI_WORKER_PORT"] = str(_free_port())
    with open(log, "w", encoding="utf-8") as sink:
        supervisor = subprocess.Popen(
            [
                sys.executable,
                str(SUPERVISOR),
                "--worker-python",
                sys.executable,
                "--worker-script",
                str(path),
            ],
            cwd=str(ROOT),
            env=environment,
            stdout=sink,
            stderr=subprocess.STDOUT,
            text=True,
            start_new_session=True,
        )
    try:
        # Wait for a child to exist. Watching the process tree, not the log, keeps
        # this independent of buffering.
        children: list[int] = []
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            children = _children_of(supervisor.pid)
            if children:
                break
            time.sleep(0.1)
        assert children, "expected a running worker child"

        supervisor.send_signal(signal.SIGINT)
        supervisor.wait(timeout=60)

        for _ in range(120):
            if not any(_alive(pid) for pid in children):
                break
            time.sleep(0.1)
        assert not [pid for pid in children if _alive(pid)], "orphaned worker survived"
        assert "no worker left running" in log.read_text(encoding="utf-8")
    finally:
        if supervisor.poll() is None:
            supervisor.kill()
            supervisor.wait(timeout=30)


def _children_of(pid: int) -> list[int]:
    """Direct children of ``pid``, via /proc (POSIX only; the test is skipped on NT)."""
    result = subprocess.run(
        ["pgrep", "-P", str(pid)], capture_output=True, text=True, check=False
    )
    return [int(line) for line in result.stdout.split() if line.strip()]


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    # A zombie still answers kill(0); treat it as gone for this purpose.
    status = Path(f"/proc/{pid}/stat")
    if status.exists():
        try:
            return status.read_text().split()[2] != "Z"
        except OSError:
            return True
    return True
