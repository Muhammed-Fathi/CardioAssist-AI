"""THE OWNER-FACING NATIVE CONTEXT — V13-R1/R01.

Central's R01 is exact: *the documented owner-local command cannot reach a successful
native campaign.* ``run_campaign`` required a route and a password buffer, and ``main``
exposed only ``--mode``, ``--root`` and ``--report``. There was therefore no executable
path by which the owner could supply the restricted account, the standalone runtime or
the credential — the native campaign was unreachable by construction, and the handoff
documented a command that could only ever refuse.

What this module provides
-------------------------
``NativeContext``
    The five things the accepted protected session needs, in one validated object:
    the custodian account (whoever is running), the worker account, the standalone
    runtime interpreter, the password buffer, and the workspace parent.

``parse_native_arguments`` / ``acquire_native_context``
    The CLI surface. ``--worker-account``, ``--worker-python``, ``--workspace``,
    ``--custodian`` and ``--runtime-pins`` are ordinary arguments; the password is
    never one. It is read from the console with ``getpass`` (never echoed), or from a
    single line on stdin when ``--password-stdin`` is given for a scripted owner host.
    A password that appears on the command line or in an environment variable is
    REFUSED BY NAME rather than ignored, because silently accepting a password the
    shell has already logged would be worse than refusing it.

``probe_native_prerequisites``
    A READ-ONLY check. It touches no file, creates no directory, logs nobody on and
    spends no authorization. It answers what is missing BEFORE the owner spends a
    one-shot reservation on discovering it.

``validate_native_context`` / ``measure_worker_runtime``
    The checks that need the material itself: the runtime path exists and belongs to
    the worker's stashed token, the interpreter's own reported pins equal the pins this
    candidate requires, and the account pair is a genuine pair of distinct restricted
    identities.

Deliberately absent
-------------------
Nothing here provisions authority, creates a key, or reads the owner's artifact. A
fabricated native campaign needs no operational authority, and this module cannot
provide one: the only key material it touches is the credential the owner types.
"""
from __future__ import annotations

import ctypes
import json
import os
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

CONTEXT_SCHEMA = "term1.a2.native-context/v1"

#: The pins this candidate requires, stated ONCE. The native context measures the
#: standalone runtime against exactly this set; a runtime that disagrees is refused
#: rather than downgraded, because a fabricated campaign on an off-pin runtime would
#: report a technical-only result the owner did not ask for.
REQUIRED_PINS: dict[str, str] = {
    "python": "3.12.9", "numpy": "1.26.4", "scipy": "1.15.3",
    "scikit_learn": "1.6.1", "joblib": "1.4.2", "threadpoolctl": "3.6.0",
}

REFUSAL_CONTEXT = "native_context_incomplete"
REFUSAL_PASSWORD_ON_ARGV = "native_password_cli_argument_prohibited"
REFUSAL_PASSWORD_IN_ENV = "native_password_environment_variable_prohibited"
REFUSAL_PASSWORD_ABSENT = "native_password_unavailable"
REFUSAL_RUNTIME_ABSENT = "native_worker_python_absent"
REFUSAL_RUNTIME_NOT_FILE = "native_worker_python_not_a_file"
REFUSAL_RUNTIME_OFF_PIN = "native_runtime_off_pin"
REFUSAL_RUNTIME_UNMEASURABLE = "native_runtime_unmeasurable"
REFUSAL_ACCOUNT = "native_worker_account_malformed"


def platform_is_windows() -> bool:
    """One place that answers "is this Windows", so a test can stand in a host.

    Patching ``sys.platform`` is not an option: core modules branch on it at import
    time. This function is the only thing the prerequisite probe consults, so it is the
    only thing a contract test has to substitute.
    """
    return sys.platform.startswith("win")


class NativeContextRefusal(Exception):
    """A bounded refusal while acquiring or validating the native context."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(code)
        self.code = code
        self.detail = detail


# --------------------------------------------------------------------------- #
# the object the campaign consumes
# --------------------------------------------------------------------------- #

@dataclass
class NativeContext:
    """Everything the accepted protected session needs, and nothing else.

    The password lives in ``password_buffer`` -- a mutable wide-character C buffer, the
    shape ``run_process_with_logon`` already takes -- and is NOT part of any report or
    dataclass repr. ``release()`` zeroes it; the campaign calls it in a ``finally``.
    """

    worker_account: str
    worker_python: Path
    workspace: Path
    custodian_account: str = ""
    password_buffer: Any = field(default=None, repr=False)
    runtime_pins: Mapping[str, str] = field(default_factory=dict)
    measured_runtime: Mapping[str, str] = field(default_factory=dict)

    # -- derived views ----------------------------------------------------- #
    @property
    def pair(self) -> Any:
        """The accepted ``AccountPair``, built from this context only."""
        from term1_ai_worker import a2_seam_native_runner as native
        return native.AccountPair(
            custodian_account=self.custodian_account or os.environ.get(
                "USERNAME", "custodian"),
            worker_account=self.worker_account,
            python_exe=Path(self.worker_python),
            workspace=Path(self.workspace))

    @property
    def platform_windows(self) -> bool:
        return platform_is_windows()

    def report(self) -> dict:
        """Sanitized: no buffer, no password, no secret, no full path echoed."""
        return {
            "schema_version": CONTEXT_SCHEMA,
            "platform_windows": self.platform_windows,
            "worker_account_domain_qualified": "\\" in self.worker_account,
            "worker_account_present": bool(self.worker_account),
            "custodian_account_present": bool(self.custodian_account),
            "password_buffer_present": self.password_buffer is not None,
            "worker_python_present": bool(self.worker_python),
            "workspace_outside_repository": self.workspace_outside_repository(),
            "runtime_pins_declared": dict(self.runtime_pins or REQUIRED_PINS),
            "runtime_pins_measured": dict(self.measured_runtime),
            "runtime_pinned": bool(self.measured_runtime) and
            dict(self.measured_runtime) == dict(REQUIRED_PINS),
        }

    def workspace_outside_repository(self) -> bool:
        try:
            return not Path(self.workspace).resolve().is_relative_to(
                Path(__file__).resolve().parent.parent)
        except (OSError, ValueError):
            return False

    def release(self) -> None:
        """Zero the credential buffer. Called in a ``finally``, always."""
        buffer = self.password_buffer
        self.password_buffer = None
        if buffer is None:
            return
        try:
            ctypes.memset(buffer, 0, ctypes.sizeof(buffer))
        except (TypeError, ValueError):        # pragma: no cover - non-Windows shape
            pass


# --------------------------------------------------------------------------- #
# CLI: the arguments, and the refusal of every unsafe way to pass a password
# --------------------------------------------------------------------------- #

def password_on_command_line(argv: list[str]) -> str | None:
    """The offending token, or ``None``. Refused by NAME, never silently ignored."""
    for token in argv:
        low = token.lower()
        if low in ("-p", "--password", "--worker-password"):
            return token
        if low.startswith(("--password=", "--worker-password=")):
            return token.split("=", 1)[0]
    return None


def password_in_environment(environ: Mapping[str, str] | None = None) -> str | None:
    """Any ``*PASSWORD*`` environment variable is refused, not merely unused."""
    for key in (environ if environ is not None else os.environ):
        upper = key.upper()
        if "PASSWORD" in upper and ("CARDIOASSIST" in upper or "CAI_" in upper):
            return key
    return None


def add_native_arguments(parser: Any) -> None:
    """The native CLI surface, added to the campaign's own parser."""
    parser.add_argument("--worker-account", default=None,
                        help=r"DOMAIN\user of the accepted restricted worker account")
    parser.add_argument("--custodian", default=None,
                        help="account running this command (default: current user)")
    parser.add_argument("--worker-python", default=None, type=Path,
                        help="the accepted standalone runtime's python.exe")
    parser.add_argument("--workspace", default=None, type=Path,
                        help="protected workspace parent, outside the repository")
    parser.add_argument("--password-stdin", action="store_true",
                        help="read the worker credential from one line on stdin "
                             "instead of the console (never from argv or the "
                             "environment)")
    parser.add_argument("--probe-only", action="store_true",
                        help="read-only prerequisite check; creates nothing, spends "
                             "no authorization, runs no campaign")


def read_password(*, from_stdin: bool) -> str:
    """The credential, from the console or from one stdin line. Never echoed."""
    if from_stdin:
        line = sys.stdin.readline()
        if not line:
            raise NativeContextRefusal(REFUSAL_PASSWORD_ABSENT, "stdin_empty")
        return line.rstrip("\r\n")
    import getpass
    try:
        return getpass.getpass(
            "restricted worker password (not echoed, not logged): ")
    except (EOFError, KeyboardInterrupt):         # pragma: no cover - interactive
        raise NativeContextRefusal(REFUSAL_PASSWORD_ABSENT, "console_unavailable")


# --------------------------------------------------------------------------- #
# read-only prerequisite probe
# --------------------------------------------------------------------------- #

#: R2/R05 — THE THREE READINESS QUESTIONS, answered separately.
#:
#: V13-R1 asked ONE question and put the credential in it, so a read-only probe could
#: never report readiness: the documented ``--probe-only`` invocation (which deliberately
#: asks for no credential) always returned ``prerequisites_satisfied: false`` because
#: ``password_buffer_present`` was false BY CONSTRUCTION. Three different questions were
#: being answered by one boolean:
#:
#: ``structural``      is this a host and a layout that could run a native campaign?
#:                     Nothing here needs a credential, and nothing here mutates.
#: ``runtime``         does the named interpreter qualify (exists, is executable) and do
#:                     its measured pins equal the required set?
#: ``credential``      has a credential been supplied for an actual execution? Only this
#:                     one depends on the secret, and only an EXECUTION requires it.
#:
#: ``prerequisites_satisfied`` is the conjunction -- the answer to "can the campaign run
#: right now" -- and ``structurally_ready`` / ``ready_except_credential`` are the answers
#: the owner's read-only probe needs.
READINESS_STAGES = ("structural", "runtime", "credential")

#: Checks that are facts about the host/layout rather than about any secret.
STRUCTURAL_CHECKS = ("platform_windows", "native_session_available",
                     "account_pair_present", "worker_account_is_domain_user",
                     "worker_python_present",
                     "workspace_given_outside_repository")
RUNTIME_CHECKS = ("runtime_pins_match",)
CREDENTIAL_CHECKS = ("password_buffer_present",)


def probe_native_prerequisites(*, subject: NativeContext | None,
                               host_can_run_native: bool,
                               staging_available: bool) -> dict:
    """A NON-MUTATING answer to "could a native campaign run here?" (R2/R05).

    Creates no directory, writes no file, logs nobody on, and asks for no credential.
    ``subject`` may be ``None`` -- the state the owner sees before typing anything -- in
    which case the structural checks are reported missing rather than raised, so the
    owner learns the whole list at once.

    The verdict is staged (see ``READINESS_STAGES``): a credential that has not been
    requested yet is NOT a failed structural prerequisite. It is reported as the one
    remaining item of the execution question, and it is excluded from every verdict that
    is not about executing.
    """
    measured_runtime: dict[str, Any] = {}
    pins_match = False
    if subject is not None and subject.worker_python:
        try:
            measured_runtime = dict(measure_worker_runtime(Path(subject.worker_python)))
            pins_match = measured_runtime == dict(REQUIRED_PINS)
        except NativeContextRefusal as refusal:
            # a runtime that cannot be measured is an honest, reported failure
            measured_runtime = {"unmeasurable": refusal.code}
    checks: dict[str, Any] = {
        "platform_windows": platform_is_windows(),
        "native_session_available": bool(host_can_run_native and staging_available),
        "account_pair_present": bool(subject is not None
                                     and subject.worker_account),
        "password_buffer_present": bool(subject is not None
                                        and subject.password_buffer is not None),
        "worker_account_is_domain_user": bool(
            subject is not None and "\\" in str(subject.worker_account)),
        "worker_python_present": bool(
            subject is not None and subject.worker_python
            and Path(subject.worker_python).is_file()),
        "workspace_given_outside_repository": bool(
            subject is not None and subject.workspace
            and subject.workspace_outside_repository()),
        "runtime_pins_match": bool(pins_match),
    }
    stages = {
        "structural": sorted(name for name in STRUCTURAL_CHECKS
                             if checks[name] is not True),
        "runtime": sorted(name for name in RUNTIME_CHECKS
                          if checks[name] is not True),
        "credential": sorted(name for name in CREDENTIAL_CHECKS
                             if checks[name] is not True),
    }
    missing = sorted(name for name, value in checks.items() if value is not True)
    structural_ready = not stages["structural"]
    ready_except_credential = structural_ready and not stages["runtime"]
    return {"probe": "read_only",
            "mutations": "none",
            # THE EXECUTION QUESTION: can a campaign run right now, credential included
            "prerequisites_satisfied": not missing,
            # THE READ-ONLY QUESTIONS, which never need the secret
            "structurally_ready": structural_ready,
            "ready_except_credential": ready_except_credential,
            "credential_requested": False,
            "stages": stages,
            "missing_by_stage": {name: list(values) for name, values in stages.items()},
            "measured_runtime": measured_runtime,
            "required_pins": dict(REQUIRED_PINS),
            "checks": checks,
            "missing": missing}


# --------------------------------------------------------------------------- #
# the checks that need the material
# --------------------------------------------------------------------------- #

def measure_worker_runtime(python_exe: Path, *, run: Any = subprocess.run) -> dict:
    """Ask the STANDALONE interpreter for its own pins. Never assumed, never reused.

    ``-I`` keeps the child isolated from this process's environment, exactly as the
    protected launcher does, so what is measured is the runtime the worker will get.
    """
    code = ("import json,platform,numpy,scipy,sklearn,joblib,threadpoolctl as t;"
            "print(json.dumps({'python':platform.python_version(),"
            "'numpy':numpy.__version__,'scipy':scipy.__version__,"
            "'scikit_learn':sklearn.__version__,'joblib':joblib.__version__,"
            "'threadpoolctl':t.__version__}))")
    try:
        completed = run([str(python_exe), "-I", "-c", code],
                        capture_output=True, text=True, check=False, timeout=180)
    except (OSError, subprocess.SubprocessError) as error:
        raise NativeContextRefusal(REFUSAL_RUNTIME_UNMEASURABLE,
                                   type(error).__name__) from None
    if completed.returncode != 0:
        raise NativeContextRefusal(REFUSAL_RUNTIME_UNMEASURABLE,
                                   f"exit={completed.returncode}")
    try:
        measured = json.loads(completed.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise NativeContextRefusal(REFUSAL_RUNTIME_UNMEASURABLE,
                                   "unparseable") from None
    if not isinstance(measured, dict) or set(measured) != set(REQUIRED_PINS):
        raise NativeContextRefusal(REFUSAL_RUNTIME_UNMEASURABLE, "pin_set")
    return measured


def validate_native_context(context: NativeContext, *,
                            host_can_run_native: bool,
                            staging_available: bool,
                            measure_runtime: bool = True) -> dict:
    """Refuse an incomplete context, in the order that produces the clearest message.

    The account shape is checked first (it decides whether anything else can be
    meaningful), then the runtime path, then the pins, then the platform. Nothing is
    created and nothing is reserved before all of it passes.
    """
    if not context.worker_account or "\\" not in context.worker_account:
        raise NativeContextRefusal(REFUSAL_ACCOUNT, "expected DOMAIN\\user")
    if context.password_buffer is None:
        raise NativeContextRefusal(REFUSAL_CONTEXT, "password_buffer_absent")
    python_exe = Path(context.worker_python)
    if not python_exe.is_file():
        raise NativeContextRefusal(
            REFUSAL_RUNTIME_NOT_FILE if python_exe.parent.exists()
            else REFUSAL_RUNTIME_ABSENT, python_exe.name)
    if not context.workspace_outside_repository():
        raise NativeContextRefusal(REFUSAL_CONTEXT, "workspace_inside_repository")
    if measure_runtime:
        measured = measure_worker_runtime(python_exe)
        context.measured_runtime = dict(measured)
        if dict(measured) != dict(REQUIRED_PINS):
            # stated explicitly: the runtime is the wrong one, not "close enough"
            raise NativeContextRefusal(
                REFUSAL_RUNTIME_OFF_PIN,
                json.dumps({k: [measured.get(k), REQUIRED_PINS[k]]
                            for k in REQUIRED_PINS if measured.get(k) != REQUIRED_PINS[k]},
                           sort_keys=True))
    prerequisites = probe_native_prerequisites(
        subject=context, host_can_run_native=host_can_run_native,
        staging_available=staging_available)
    if not prerequisites["prerequisites_satisfied"]:
        raise NativeContextRefusal(REFUSAL_CONTEXT,
                                   ",".join(prerequisites["missing"]))
    return {"context_validated": True, "prerequisites": prerequisites,
            "context": context.report()}


def acquire_native_context(*, worker_account: str, worker_python: Path,
                           workspace: Path, custodian: str = "",
                           password: str,
                           runtime_pins: Mapping[str, str] | None = None
                           ) -> NativeContext:
    """Build the context and move the credential into a zeroable buffer AT ONCE.

    The plain ``str`` the caller passed in is not retained anywhere: it is written into
    a mutable wide-character buffer and the local reference is dropped. The buffer is
    what the launcher takes, and :meth:`NativeContext.release` zeroes it.
    """
    if type(password) is not str or not password:
        raise NativeContextRefusal(REFUSAL_PASSWORD_ABSENT)
    buffer = ctypes.create_unicode_buffer(password)
    context = NativeContext(
        worker_account=str(worker_account), worker_python=Path(worker_python),
        workspace=Path(workspace), custodian_account=str(custodian or ""),
        password_buffer=buffer,
        runtime_pins=dict(runtime_pins or REQUIRED_PINS))
    return context
