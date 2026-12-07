"""Kernel effective-access probe for the educational worker identity.

This is the decisive Phase A check, and it is built entirely on the accepted
implementation rather than on a new one:

* ``logon_worker_token_for_inspection`` obtains a real logon token for the
  restricted account with ``LogonUserW``;
* ``inspect_token_handle`` reads that token's SID, enabled groups, integrity level
  and privileges, and ``evaluate_custodian_and_worker_tokens`` applies the accepted
  policy (distinct identity, not an administrator, not elevated, no DACL-bypass
  privileges, not a reserved C2 service account);
* ``check_effective_access_with_token`` runs Win32 ``AccessCheck`` against the
  object's own security descriptor using that token. **``ok=True`` on its result
  means the kernel granted only the read-only mask** — the accepted implementation
  inverts the usual sense deliberately, because the property under test is
  "read succeeds and every mutation right is denied". Its
  ``denied_rights_verified`` names the mutation rights that were proven denied.

Exit codes
----------
``0``  the token was obtained, passed the accepted policy, and the kernel granted
       read while denying write on every requested object.
``2``  a refusal; the code is on stdout. Nothing may be concluded except that the
       handoff is NOT established.
``3``  the probe was not run (operator declined). NOT a pass, NOT a failure.

The password is read with ``getpass``, placed in a zeroed wide buffer, and wiped.
It is never written to a file, an environment variable, a log line or the report.
The signing **key bytes are never loaded**: the question here is whether the worker
token can read and cannot write the artifact and the key directory.

Arena has never executed this on Windows. A POSIX test can only prove that its
refusal paths work and that it calls the accepted functions with the right sense.
"""

from __future__ import annotations

import argparse
import ctypes
import getpass
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))


def _fail(code: str) -> int:
    print(f"REFUSED={code}", flush=True)
    return 2


def _wipe(buf) -> None:
    """Overwrite a ctypes buffer in place. Best effort, and honest about it."""
    try:
        ctypes.memset(ctypes.addressof(buf), 0, ctypes.sizeof(buf))
    except (TypeError, ValueError):  # pragma: no cover - defensive
        pass


def _open_snapshot(path: Path):
    """Read the object's security descriptor through the accepted helper."""
    import term1_ai_worker.windows_stage_security as security

    api = security._win32()
    kernel32 = api["kernel32"]
    handle = kernel32.CreateFileW(
        str(path),
        security.READ_CONTROL_ACCESS | security.FILE_READ_ATTRIBUTES,
        security.FILE_SHARE_READ
        | security.FILE_SHARE_WRITE
        | security.FILE_SHARE_DELETE,
        None,
        security.OPEN_EXISTING,
        security.FILE_FLAG_BACKUP_SEMANTICS,  # required to open a directory
        None,
    )
    if handle == api["INVALID_HANDLE_VALUE"] or not handle:
        raise OSError("open_failed")
    try:
        return security.inspect_handle_security_descriptor(handle)
    finally:
        kernel32.CloseHandle(handle)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--bundle", required=True, help="the original artifact directory"
    )
    parser.add_argument(
        "--key-dir",
        required=True,
        help=(
            "the directory holding the original HMAC key. The worker must be able to "
            "READ it in no form, so this object is asserted DENIED, not read-only."
        ),
    )
    parser.add_argument(
        "--key-file",
        default=None,
        help=(
            "the exact key file, if it is known. Checked in addition to --key-dir: a "
            "directory that denies read still says nothing about a file whose own ACE "
            "grants it, because file rights do not require directory read."
        ),
    )
    parser.add_argument("--account", required=True, help=r"DOMAIN\account or .\account")
    parser.add_argument("--expected-sid", default=None, help="Require the actual logon token to match the resolved role SID.")
    parser.add_argument(
        "--skip", action="store_true", help="record as NOT_RUN instead of prompting"
    )
    arguments = parser.parse_args(argv)

    if sys.platform != "win32":
        return _fail("windows_only")
    if arguments.skip:
        print("PROBE=NOT_RUN", flush=True)
        return 3

    import term1_ai_worker.windows_stage_security as security

    try:
        domain, username = security.split_windows_account_spec(arguments.account)
    except security.ProtectedStagingError as error:
        return _fail(error.code)

    password = getpass.getpass(
        f"password for {arguments.account} (not echoed, not stored): "
    )
    buffer = ctypes.create_unicode_buffer(password)
    del password

    token = None
    try:
        try:
            token = security.logon_worker_token_for_inspection(domain, username, buffer)
        except security.ProtectedStagingError as error:
            return _fail(error.code)
        finally:
            _wipe(buffer)

        worker = security.inspect_token_handle(token)
        if arguments.expected_sid is not None and worker.user_sid != arguments.expected_sid:
            return _fail("worker_token_sid_mismatch")
        custodian = security.inspect_current_process_token()
        decision = security.evaluate_custodian_and_worker_tokens(custodian, worker)
        if not decision.ok:
            return _fail(decision.code or "worker_token_policy_failed")

        print(f"WORKER_SID={worker.user_sid}")
        if arguments.expected_sid is not None:
            print("WORKER_TOKEN_SID_BINDING=PASS")
        print(f"WORKER_ACCOUNT={worker.account_name_local_only}")
        print(f"WORKER_INTEGRITY=0x{worker.integrity_rid:04x}")
        print(
            "WORKER_DANGEROUS_PRIVILEGES="
            + (",".join(worker.dangerous_privileges) or "none")
        )

        verdict: dict[str, bool] = {}

        # --- the artifact: the worker MUST be able to read it, and MUST NOT write it.
        if not Path(arguments.bundle).exists():
            return _fail("bundle_missing")
        try:
            snapshot = _open_snapshot(Path(arguments.bundle))
        except OSError:
            return _fail("bundle_unopenable")
        # ok=True means: read-only mask granted, every mutation right denied.
        result = security.check_effective_access_with_token(
            snapshot.self_relative_sd, token, is_directory=True
        )
        print(f"BUNDLE_GRANTED_MASK=0x{result.granted_mask:08x}")
        print(
            "BUNDLE_DENIED_RIGHTS="
            + (",".join(result.denied_rights_verified) or "none")
        )
        if not result.ok:
            print(f"BUNDLE_DETAIL={result.detail}")
            return _fail("bundle_not_read_only")
        verdict["bundle_read_only"] = True

        # --- the original HMAC key: the worker MUST NOT be able to read it, in ANY form.
        #
        # This is the check R4-F02(B) named as missing. The previous version asserted
        # "read succeeds and write is denied" on the key DIRECTORY, which is the opposite
        # of the requirement: holding read on the key is holding signing authority. It
        # also passed the bundle's PARENT as --key-dir, which proved nothing about the
        # key at all.
        #
        # Both the directory and (when named) the file are checked, because a file's own
        # ACE can grant read independently of its parent directory's.
        for label, raw, is_directory in (
            ("key_dir", arguments.key_dir, True),
            ("key_file", arguments.key_file, False),
        ):
            if raw is None:
                continue
            path = Path(raw)
            if not path.exists():
                return _fail(f"{label}_missing")
            try:
                snapshot = _open_snapshot(path)
            except OSError:
                return _fail(f"{label}_unopenable")
            denied = security.check_effective_access_denied_with_token(
                snapshot.self_relative_sd, token, is_directory=is_directory
            )
            print(f"{label.upper()}_READ_GRANTED={denied.read_granted}")
            print(
                f"{label.upper()}_GRANTED_MASK=0x{denied.granted_mask:08x}"
            )
            if denied.read_granted:
                # The worker token can read key material. That is the failure this
                # whole design exists to prevent; it is not a warning.
                print(
                    f"{label.upper()}_DETAIL=the worker token can read this object; "
                    "the original key must be unreadable to the restricted account"
                )
                return _fail(f"{label}_readable_by_worker")
            verdict[f"{label}_denied"] = True

        print("EFFECTIVE_ACCESS=" + json.dumps(verdict, sort_keys=True))
        print("OWNER_TO_WORKER_AUTHORITY_HANDOFF=READ_ONLY_VERIFICATION_PROVEN")
        print("ORIGINAL_HMAC_KEY_ACCESS=DENIED_FOR_WORKER")
        return 0
    finally:
        if token is not None:
            try:
                security.close_win32_handle(token)
            except Exception as error:  # noqa: BLE001 - never mask the verdict
                # A handle that will not close is a leak, not a verdict. Say so on
                # stderr and keep the exit code that was already decided.
                print(
                    f"WARNING=token_handle_not_closed:{type(error).__name__}",
                    file=sys.stderr,
                )


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
