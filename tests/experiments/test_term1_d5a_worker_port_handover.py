"""D5-A — the one-shot worker must hand its port to its successor.

Why this file exists
--------------------
The educational worker is deliberately ONE-SHOT: 0.25 s after it answers, it
shuts its server down and exits. A journey needs a SECOND assessment, so it needs
a SECOND worker process. The application reads its worker origin from an
environment variable that is fixed when the application process starts, so the
successor has to come back on the SAME port.

That rebind is not automatic. Whoever sends the first FIN owns the TIME_WAIT for
the connection, and a port in TIME_WAIT cannot be bound again even with
``SO_REUSEADDR``. The socket is also deliberately ``allow_reuse_address = False``
(a fresh socket per execution is the isolation property Central asked for), so
nothing absorbs the collision -- the successor simply dies in its constructor
with ``OSError: [Errno 98] Address already in use``.

The observed effect, before the fix, was a journey whose FIRST assessment
succeeded and whose second assessment reported a worker that "never reported".
The cause was far away from the symptom: the previous worker's *response path*.

This regression pins the property directly and cheaply: N successive REAL
``EducationalWorker`` processes on ONE fixed port, each serving one request and
exiting, with every successor required to bind. It needs no database, no
application and no model, so it is a fast guard on a lifecycle guarantee that
otherwise only surfaces inside the slow continuous harness.

The port MUST be shared by all generations. Handing each generation a fresh
free port would test nothing: a port that was never used cannot be in TIME_WAIT.
An earlier draft of this file made exactly that mistake and passed against the
unfixed worker.

Measured on this box, 8 successive starts on one port: 1/8 before the fix, 8/8
after. The pre-fix failure is generation 2, not generation 8 -- once a
generation cannot bind, the chain is over. That is why this is a single test
that walks the chain and stops at the first generation that fails.
"""

from __future__ import annotations

import http.client
import os
import socket
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

#: Successive worker generations on one fixed port. Eight is the number the fix
#: was measured over; it is comfortably past the point where the pre-fix code
#: always failed (generation 2).
GENERATIONS = 8

TOKEN = "0" * 64

#: The child is the REAL worker, unmodified. The only test-side addition is a
#: timer that makes the process one-shot on EVERY response. The product only
#: schedules its own shutdown after a completed execution; a request rejected as
#: malformed returns earlier and would leave the child listening forever, which
#: is fine for the product (the application never sends a malformed request) but
#: useless as a restart probe. Every response here is a rejection precisely so
#: that no database, admission or model is involved.
_CHILD = f"""
import sys, threading, time

sys.path.insert(0, {str(ROOT)!r})

from term1_ai_worker.d4r1_educational_worker import EducationalWorker

worker = EducationalWorker(PORT_PLACEHOLDER, {TOKEN!r}, {{"running_revision": "port-handover"}})
threading.Thread(target=lambda: (time.sleep(3.0), worker.shutdown()), daemon=True).start()
print("LISTENING", flush=True)
worker.serve_forever()
"""


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def _start(port: int, stderr_path: Path) -> subprocess.Popen:
    environment = dict(os.environ)
    environment.setdefault("PYTHONPATH", str(ROOT))
    return subprocess.Popen(
        [sys.executable, "-c", _CHILD.replace("PORT_PLACEHOLDER", str(port))],
        cwd=str(ROOT),
        env=environment,
        stdout=subprocess.PIPE,
        stderr=open(stderr_path, "w", encoding="utf-8"),  # noqa: SIM115 - owned by child
        text=True,
    )


def _post_once(port: int) -> int:
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        connection.request(
            "POST",
            "/internal/ai/v1/educational-infer",
            body=b"{}",
            headers={"Authorization": "Bearer " + TOKEN, "Content-Length": "2"},
        )
        response = connection.getresponse()
        response.read()
        return response.status
    finally:
        connection.close()


def test_successive_workers_hand_over_one_fixed_port(tmp_path: Path) -> None:
    """Each generation must bind, serve and exit cleanly on the SAME port."""
    port = _free_port()

    for generation in range(1, GENERATIONS + 1):
        stderr_path = tmp_path / f"worker-{generation}.log"
        process = _start(port, stderr_path)
        try:
            banner = process.stdout.readline().strip() if process.stdout else ""
            if banner != "LISTENING":
                process.wait(timeout=30)
                detail = stderr_path.read_text(encoding="utf-8", errors="replace")
                raise AssertionError(
                    f"worker generation {generation} could not bind port {port}, "
                    f"which its predecessor used\nstdout: {banner!r}\n"
                    f"stderr:\n{detail[-2000:]}"
                )

            # A rejection is the point: it exercises the response path (where the
            # connection is closed) without touching a database or a model.
            assert _post_once(port) == 400

            process.wait(timeout=30)
            assert process.returncode == 0, (
                f"generation {generation} exited {process.returncode}: "
                + stderr_path.read_text(encoding="utf-8", errors="replace")[-2000:]
            )
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=30)
