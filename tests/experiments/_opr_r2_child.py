"""The CHILD side of the OPR-01-R2 fresh-process tests. Not a test module.

Invoked as ``python -m tests.experiments._opr_r2_child <phase> <json-args>`` so each call
is a real separate interpreter running the production dispatcher. Two facts make this the
only honest proof of F01:

* the operational boundary lives in a per-process ledger, so a phase that "works" only
  because an earlier ``main()`` call in the SAME interpreter installed it is not evidence
  about the command line;
* the reconstruction of a fabricated-domain boundary needs the operating-system policy
  seams this host does not have, and those are the only substitutions made -- they are
  applied here, in the child, and named in the JSON result.
"""
from __future__ import annotations

import json
import sys
from types import SimpleNamespace


def _apply_os_substitutions() -> None:
    """The Windows DACL/ancestry seams, substituted in THIS child process only."""
    from term1_ai_worker import empirical_authority as authority
    from term1_ai_worker import windows_stage_security as security

    authority.os = SimpleNamespace(name="nt")
    handle = object()

    class Error(Exception):
        def __init__(self, code):
            super().__init__(code)
            self.code = code

    security.verify_ntfs_volume_and_ancestors = lambda path: 1234
    security.open_pinned_readonly_handle = (
        lambda path, *, is_directory, expected_volume_serial: (
            handle, SimpleNamespace(link_count=1, is_reparse_point=False)))
    security.inspect_handle_security_descriptor = (
        lambda pinned: SimpleNamespace(owner_sid="S-1-5-21-1111111111-1111111111-1111111111-1001", dacl_protected=True))
    security.close_win32_handle = lambda pinned: None
    security.evaluate_stage_handle_dacl_policy = (
        lambda snapshot, *, custodian_sid, worker_sid, is_directory, allow_worker_read:
        SimpleNamespace(ok=True, code="permitted"))
    security.ProtectedStagingError = Error


class _SubstitutedSession:
    """The protected staging session: it cannot make a run native, and says so."""

    substitutions = ("native_access_policy", "protected_staging_session")
    kind = "SUBSTITUTED_OPERATING_SYSTEM_SESSION"

    def __init__(self):
        self.pair = SimpleNamespace(user="CAI\\worker", domain="CAI")
        self.password_buffer = object()
        self.pid = 4242


def main(argv: list[str]) -> int:
    phase = argv[0]
    request = json.loads(argv[1])
    _apply_os_substitutions()
    from term1_ai_worker import operational_interface as interface

    arguments = [phase]
    for name, value in request.get("arguments", {}).items():
        arguments += [f"--{name.replace('_', '-')}", str(value)]
    native = _SubstitutedSession() if request.get("native") else None
    code = interface.main(arguments, native=native)
    # the parent reads the exit code and the printed JSON; this marker only proves the
    # child really was a fresh interpreter
    sys.stderr.write(json.dumps({"child_pid": __import__("os").getpid(),
                                 "phase": phase}) + "\n")
    return code


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
