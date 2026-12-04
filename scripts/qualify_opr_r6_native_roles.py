#!/usr/bin/env python
"""OPR-01-R6/F06 — the NATIVE role-custody qualification probe.

This is the executable half of
``docs/term1/TERM1_A2_OPR01R6_NATIVE_ROLE_CUSTODY_QUALIFICATION_20261202.md``. It runs on
the OWNER's Windows host, under Central's separate approval, and it decides one question:

    On real Windows, with real NTFS ACLs and three distinct standard-user roles, does the
    APPROVED v3 role model behave the way the accepted policy says it does?

It is NOT operational provisioning and it establishes nothing genuine:

* every key it touches is 32 random TEST bytes created by the qualification procedure;
* it reads no artifact, executes no model, consumes no authorization, issues no evidence;
* it writes only inside a fresh, empty, caller-supplied root and refuses if that root already
  contains anything.

Why this file exists at all (Central's F06 finding against R5): R5's probe was a heredoc
assembled on the host, with a placeholder function in it, key-file content printed to prove
access, and ``runas`` starts treated as child results. This file is a reviewed, hash-pinned
artifact instead:

* **no placeholder** — every function here is called;
* **secure password entry** — ``getpass`` per role, never on the command line, never in the
  environment, never echoed, and the plaintext is used only to build a ctypes buffer that is
  zeroed afterwards;
* **identity is MEASURED, not claimed** — each logon is inspected through
  ``windows_stage_security.logon_worker_token_for_inspection`` +
  ``inspect_token_handle``, so the SID and the admin/system flags come from the token;
* **children report their own results** — a role operation runs in a real child process
  launched by ``run_process_with_logon`` (``CreateProcessWithLogonW`` + Job containment),
  the child writes its own JSON document, and the parent REFUSES an absent document rather
  than inferring success from a returned pid;
* **no key content is ever printed** — access is proven by an *operation* (open for read, or
  a refusal), recorded as a boolean, and by a digest comparison inside the child;
* **every step is exit-code checked** — a failed logon, an absent result or an unmet
  expectation exits non-zero.
"""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Mapping, Sequence

#: The roles this qualification exercises, in the order the schema lists them.
ROLES: tuple[str, ...] = ("custodian", "reviewer", "issuer", "worker")

#: What each role's own key file is expected to be, and who must own it. ``worker`` holds
#: no key: that is the point of including it.
ROLE_OBJECTS: dict[str, str] = {
    "custodian": "producer.key",
    "reviewer": "review.key",
    "issuer": "issuance.key",
}

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_USAGE = 2
EXIT_REFUSED = 3


class QualificationRefusal(Exception):
    """A step could not be established. Always fails the run; never a warning."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(code)
        self.code = code
        self.detail = detail


# --------------------------------------------------------------------------- #
# Small, boring helpers
# --------------------------------------------------------------------------- #

def _emit(report: Mapping[str, Any], path: Path | None) -> None:
    text = json.dumps(report, indent=2, sort_keys=True, default=str)
    print(text)
    if path is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text + "\n", encoding="utf-8")


def _refuse_secret_in_argv(argv: Sequence[str]) -> str | None:
    """No password may arrive as an argument. Same rule the accepted staging tool has."""
    for token in argv:
        low = token.lower()
        if low in ("-p", "--password", "--worker-password", "--role-password"):
            return token
        if low.startswith(("--password=", "--worker-password=", "--role-password=")):
            return token.split("=", 1)[0]
    return None


def _secure_password(prompt: str) -> str:
    """ONE password, entered at a console prompt, never echoed and never logged."""
    import getpass

    value = getpass.getpass(prompt)
    if not value:
        raise QualificationRefusal("password_empty", prompt)
    return value


def _password_buffer(password: str) -> ctypes.Array[Any]:
    """The ctypes buffer the accepted launch helper takes. Zeroed by the caller."""
    return ctypes.create_unicode_buffer(password)


def _zero(buffer: ctypes.Array[Any] | None) -> None:
    if buffer is None:
        return
    try:
        ctypes.memset(ctypes.addressof(buffer), 0, ctypes.sizeof(buffer))
    except Exception:                                   # noqa: BLE001 - best effort zero
        pass


def _require_empty_root(root: Path) -> None:
    """A qualification that reused a directory would be measuring someone else's ACLs."""
    if not root.exists():
        root.mkdir(parents=True)
        return
    if any(root.iterdir()):
        raise QualificationRefusal("root_not_empty", str(root))


def _canonical_sid(value: Any, field: str) -> str:
    """Validate with the ACCEPTED validator, not a second copy of the rule."""
    from term1_ai_worker import empirical_authority as authority

    try:
        return authority.require_canonical_sid(
            value, code=authority.REFUSAL_ROLE_SIDS, field=field)
    except authority.OperationalAuthorityRefusal as refusal:
        raise QualificationRefusal("sid_not_canonical", f"{field}:{refusal.detail}") \
            from None


def resolve_account_sid(account: str) -> str:
    """The SID of a local account, resolved by the OS (never parsed from a name)."""
    import subprocess

    script = (
        "$ErrorActionPreference='Stop';"
        f"(New-Object System.Security.Principal.NTAccount('{account}'))"
        ".Translate([System.Security.Principal.SecurityIdentifier]).Value"
    )
    completed = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True, text=True, timeout=60, check=False)
    if completed.returncode != 0:
        raise QualificationRefusal(
            "account_not_resolvable",
            f"{account}: exit={completed.returncode}")
    sid = completed.stdout.strip()
    if not sid:
        raise QualificationRefusal("account_not_resolvable", account)
    return _canonical_sid(sid, account)


# --------------------------------------------------------------------------- #
# The measured logon: identity comes from the TOKEN, not from the account name
# --------------------------------------------------------------------------- #

def measure_logon(*, account: str, password: str) -> dict[str, Any]:
    """Log on as ``account`` and read the resulting token's real identity.

    This is the correction of R5's "runas start-up is the result": a logon that succeeds
    proves the account's credentials, and the token that comes back is what the policy and
    the process identity check will actually see.
    """
    from term1_ai_worker import windows_stage_security as security

    domain, _, username = account.rpartition("\\")
    buffer = _password_buffer(password)
    try:
        token = security.logon_worker_token_for_inspection(
            domain or os.environ.get("COMPUTERNAME", "."), username, buffer)
    finally:
        _zero(buffer)
    try:
        snapshot = security.inspect_token_handle(token)
    finally:
        security.close_win32_handle(token)
    return {
        "account": account,
        "user_sid": _canonical_sid(str(snapshot.user_sid), f"token:{account}"),
        "integrity_rid": int(getattr(snapshot, "integrity_rid", -1)),
        "is_admin": bool(getattr(snapshot, "is_admin", False)),
        "is_system": bool(getattr(snapshot, "is_system", False)),
        "enabled_group_count": len(getattr(snapshot, "enabled_group_sids", ()) or ()),
        "measured": True,
        "basis": "logon_token_inspected",
    }


# --------------------------------------------------------------------------- #
# The child: ONE role operation, its own result document, its own exit code
# --------------------------------------------------------------------------- #

#: The child's ONE job: prove, by an OPERATION, whether this process can read a file that
#: belongs to a role. It never prints the file's bytes -- only whether a bounded read
#: succeeded, the byte count, and a digest of the bytes it read (which is a one-way value
#: and cannot be turned back into key material).
CHILD_SOURCE = r'''
import hashlib, json, os, sys
from pathlib import Path

spec = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
report = {"child": True, "operation": spec["operation"], "role": spec["role"],
          "operation_ok": False, "bytes_read": 0, "sha256": "", "error": "",
          "pid": os.getpid(), "user": os.environ.get("USERNAME", "")}
try:
    target = Path(spec["path"])
    if not target.is_file():
        raise FileNotFoundError(str(target))
    material = target.read_bytes()
    if not 0 < len(material) <= 4096:
        raise ValueError("size")
    report["bytes_read"] = len(material)
    report["sha256"] = hashlib.sha256(material).hexdigest()
    report["operation_ok"] = True
except Exception as error:                              # noqa: BLE001 - the measurement
    report["error"] = type(error).__name__
Path(spec["result"]).write_text(json.dumps(report, sort_keys=True), encoding="utf-8")
sys.exit(0 if report["operation_ok"] else 1)
'''


def run_role_operation(*, role: str, account: str, password: str, target: Path,
                       result_path: Path, python_exe: Path, scratch: Path,
                       timeout_seconds: float = 120.0) -> dict[str, Any]:
    """Launch the child AS ``role`` and require ITS OWN result document.

    A returned pid is not a result. ``run_process_with_logon`` gives the real exit code and
    Job containment; the child writes ``result_path``; and an absent document is a refusal
    here rather than a "probably fine".
    """
    from term1_ai_worker import windows_stage_security as security

    scratch.mkdir(parents=True, exist_ok=True)
    script = scratch / f"role_operation_{role}.py"
    spec_file = scratch / f"role_operation_{role}.spec.json"
    if result_path.exists():
        result_path.unlink()
    script.write_text(CHILD_SOURCE, encoding="utf-8")
    spec_file.write_text(json.dumps({"operation": "read_role_key", "role": role,
                                     "path": str(target),
                                     "result": str(result_path)}), encoding="utf-8")

    domain, _, username = account.rpartition("\\")
    buffer = _password_buffer(password)
    try:
        containment = security.run_process_with_logon(
            domain=domain or os.environ.get("COMPUTERNAME", "."),
            username=username, password_buf=buffer,
            executable=Path(python_exe),
            arguments=["-I", "-B", str(script), str(spec_file)],
            working_directory=scratch,
            clean_env={"USERPROFILE": str(scratch), "TEMP": str(scratch),
                       "TMP": str(scratch), "SYSTEMROOT": os.environ.get(
                           "SYSTEMROOT", r"C:\Windows")},
            timeout_seconds=timeout_seconds)
    finally:
        _zero(buffer)

    outcome: dict[str, Any] = {
        "role": role, "account": account,
        "exit_code": int(containment.exit_code) if containment is not None else None,
        "pid": getattr(containment, "worker_pid", None),
        "job_bound_before_resume": bool(
            getattr(containment, "job_bound_before_resume", False)),
        "result_document_present": result_path.is_file(),
        "operation_ok": False, "bytes_read": 0, "sha256": "", "error": "",
        "cross_role_read_blocked": False,
    }
    if containment is None or type(outcome["exit_code"]) is not int:
        # no measured exit code: uncertainty is never success
        outcome["error"] = "exit_code_unmeasured"
        return outcome
    if not outcome["result_document_present"]:
        # the child never got far enough to report: a refusal, not an inference
        outcome["error"] = "result_document_absent"
        return outcome
    document = json.loads(result_path.read_text(encoding="utf-8"))
    outcome.update({
        "operation_ok": bool(document.get("operation_ok")),
        "bytes_read": int(document.get("bytes_read") or 0),
        "sha256": str(document.get("sha256") or ""),
        "error": str(document.get("error") or ""),
        "child_pid": document.get("pid"),
        "child_user": document.get("user"),
    })
    # the KEY MEASUREMENT: the child's own report and its exit code must agree, and a
    # blocked read is a genuine refusal (the bytes were never produced)
    if outcome["operation_ok"] and outcome["exit_code"] != 0:
        raise QualificationRefusal("child_contradiction",
                                   f"{role}: ok but exit={outcome['exit_code']}")
    if not outcome["operation_ok"] and outcome["exit_code"] == 0:
        raise QualificationRefusal("child_contradiction",
                                   f"{role}: refused but exit=0")
    outcome["cross_role_read_blocked"] = not outcome["operation_ok"]
    return outcome


# --------------------------------------------------------------------------- #
# The decisions: the ACCEPTED readers, never a second policy
# --------------------------------------------------------------------------- #

def judge_object(*, path: Path, owner_sid: str, role: str) -> dict[str, Any]:
    """Ask the accepted loader whether ``path`` is protected storage under ``role``'s SID.

    ``expected_owner_sid`` is the whole point: the file's REAL owner must be the approved
    identity, so "it is owned by an elevated creator" fails even when the DACL looks right.
    """
    from term1_ai_worker import empirical_authority as authority

    try:
        report = authority.verify_protected_storage(
            path, custodian_sid=owner_sid, is_directory=False,
            expected_owner_sid=owner_sid)
    except authority.OperationalAuthorityRefusal as refusal:
        return {"role": role, "verdict": "REFUSED", "code": refusal.code,
                "detail": refusal.detail, "verified": False}
    except Exception as error:                          # noqa: BLE001 - normalized
        return {"role": role, "verdict": "REFUSED",
                "code": type(error).__name__, "detail": "", "verified": False}
    return {"role": role, "verdict": "ACCEPTED", "code": "",
            "detail": "", "verified": report.get("verified") is True,
            "role_policy": dict(report.get("role_policy") or {})}


def judge_under_foreign_sid(*, path: Path, foreign_sid: str, role: str) -> dict[str, Any]:
    """The NEGATIVE: the same bytes judged under another role's approved SID."""
    from term1_ai_worker import empirical_authority as authority

    try:
        authority.verify_protected_storage(path, custodian_sid=foreign_sid,
                                           is_directory=False,
                                           expected_owner_sid=foreign_sid)
    except authority.OperationalAuthorityRefusal as refusal:
        return {"role": role, "verdict": "REFUSED", "code": refusal.code,
                "detail": refusal.detail}
    except Exception as error:                          # noqa: BLE001 - normalized
        return {"role": role, "verdict": "REFUSED", "code": type(error).__name__,
                "detail": ""}
    return {"role": role, "verdict": "ACCEPTED", "code": "", "detail": ""}


# --------------------------------------------------------------------------- #
# The run
# --------------------------------------------------------------------------- #

def qualify(*, root: Path, accounts: Mapping[str, str], python_exe: Path,
            progress_log: Path | None = None) -> dict[str, Any]:
    """Every measurement, in the order the procedure describes. Exits non-zero on failure."""
    report: dict[str, Any] = {
        "checkpoint": "OPR_01_R6",
        "kind": "NATIVE_ROLE_CUSTODY_QUALIFICATION",
        "root": str(root),
        "python": str(python_exe),
        "accounts": dict(accounts),
        "test_only": True,
        "operational_material": "ABSENT_BY_DESIGN",
        "original_artifact_access": "NOT_AUTHORIZED",
        "model_execution": "NOT_RUN",
        "genuine_evidence_issuance": "NOT_AUTHORIZED",
        "identities": {}, "objects": {}, "own_role_reads": {},
        "cross_role_refusals": {}, "worker_access": {},
        "expectations_met": {}, "failures": [],
    }

    if sys.platform != "win32":
        report["verdict"] = "BLOCKED"
        report["blocked_by"] = "native_host_required"
        report["failures"].append("not_windows")
        return report

    _require_empty_root(root)

    # ---- 1. identities: resolved by the OS, validated by the accepted rule ---------- #
    sids: dict[str, str] = {}
    for role, account in accounts.items():
        sids[role] = resolve_account_sid(account)
        report["identities"][role] = {"account": account, "sid": sids[role]}
    report["identities"]["distinct_sids"] = len(set(sids.values()))
    if len(set(sids.values())) != len(sids):
        raise QualificationRefusal("role_sids_collapsed", str(sorted(sids)))
    wellknown = {"S-1-5-18", "S-1-5-32-544"}
    if set(sids.values()) & wellknown:
        raise QualificationRefusal("role_is_well_known_principal", str(sids))

    # ---- 2. the logon measurement: the token IS the identity ----------------------- #
    passwords: dict[str, str] = {}
    try:
        for role in ("custodian", "reviewer", "issuer"):
            password = _secure_password(
                f"password for {accounts[role]} (role {role}, not echoed, not logged): ")
            passwords[role] = password
            measured = measure_logon(account=accounts[role], password=password)
            report["identities"][role]["token"] = measured
            if measured["user_sid"] != sids[role]:
                # the account resolved to one SID and the token carries another: refuse
                raise QualificationRefusal("token_sid_mismatch", role)
            if measured["is_admin"]:
                raise QualificationRefusal("role_is_administrator", role)
            if measured["is_system"]:
                raise QualificationRefusal("role_is_system", role)

        # ---- 3. the objects: own role ACCEPTED, foreign role REFUSED --------------- #
        for role, filename in ROLE_OBJECTS.items():
            path = root / role / filename
            accepted = judge_object(path=path, owner_sid=sids[role], role=role)
            report["objects"][f"{role}/{filename}"] = accepted
            foreign = next(other for other in ROLES
                           if other != role and other in sids)
            refused = judge_under_foreign_sid(path=path, foreign_sid=sids[foreign],
                                              role=role)
            report["objects"][f"{role}/{filename}"]["judged_under_{foreign}"] = refused
            report["expectations_met"][f"object:{role}:own_accepted"] = (
                accepted["verdict"] == "ACCEPTED")
            report["expectations_met"][f"object:{role}:foreign_refused"] = (
                refused["verdict"] == "REFUSED")

        # ---- 4. the operations: real children, real results ------------------------ #
        scratch = root / "_scratch"
        for role, filename in ROLE_OBJECTS.items():
            outcome = run_role_operation(
                role=role, account=accounts[role], password=passwords[role],
                target=root / role / filename, result_path=root / "_results" /
                f"{role}_own.json", python_exe=python_exe, scratch=scratch)
            report["own_role_reads"][role] = outcome
            report["expectations_met"][f"read:{role}:own_succeeds"] = (
                outcome["operation_ok"] is True)

            # the reviewer's view of custodian material, and vice versa: must be blocked
            other = "custodian" if role != "custodian" else "reviewer"
            cross = run_role_operation(
                role=role, account=accounts[role],
                target=root / other / ROLE_OBJECTS[other],
                result_path=root / "_results" / f"{role}_cross_{other}.json",
                password=passwords[role], python_exe=python_exe, scratch=scratch)
            report["cross_role_refusals"][f"{role}->{other}"] = cross
            report["expectations_met"][f"read:{role}:{other}_blocked"] = (
                cross["cross_role_read_blocked"] is True)

        # ---- 5. the restricted worker: blocked for EVERY role key ------------------ #
        worker_password = _secure_password(
            f"password for {accounts['worker']} (the restricted worker, not echoed): ")
        worker_token = measure_logon(account=accounts["worker"],
                                     password=worker_password)
        report["identities"]["worker"]["token"] = worker_token
        for role, filename in ROLE_OBJECTS.items():
            blocked = run_role_operation(
                role="worker", account=accounts["worker"], password=worker_password,
                target=root / role / filename,
                result_path=root / "_results" / f"worker_{role}.json",
                python_exe=python_exe, scratch=scratch)
            report["worker_access"][role] = blocked
            report["expectations_met"][f"read:worker:{role}_blocked"] = (
                blocked["cross_role_read_blocked"] is True)
    finally:
        # the plaintext exists only for the ctypes buffers, which are zeroed in each
        # launcher; the strings themselves are dropped here
        passwords.clear()

    report["verdict"] = ("PASS" if all(report["expectations_met"].values())
                         else "FAILED")
    report["failures"] = sorted(name for name, met in report["expectations_met"].items()
                                if not met)
    if progress_log is not None:
        progress_log.write_text(
            json.dumps({name: report["expectations_met"][name]
                        for name in sorted(report["expectations_met"])},
                       indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def main(argv: Sequence[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    offending = _refuse_secret_in_argv(raw)
    if offending is not None:
        print(json.dumps({"verdict": "REFUSED", "code": "secret_in_argv",
                          "argument": offending}, sort_keys=True))
        return EXIT_USAGE

    parser = argparse.ArgumentParser(
        prog="qualify_opr_r6_native_roles.py",
        description="OPR-01-R6/F06 native role-custody qualification. SYNTHETIC material "
                    "only; never provisions operational authority.")
    parser.add_argument("--root", type=Path, required=True,
                        help="a NEW, empty directory outside the repository")
    parser.add_argument("--report", type=Path, default=None,
                        help="where the JSON report is written (also printed)")
    parser.add_argument("--progress-log", type=Path, default=None)
    parser.add_argument("--python", type=Path, default=Path(sys.executable),
                        help="the pinned interpreter the children run under")
    parser.add_argument("--custodian-account", default="cai-r6-custodian")
    parser.add_argument("--reviewer-account", default="cai-r6-reviewer")
    parser.add_argument("--issuer-account", default="cai-r6-issuer")
    parser.add_argument("--worker-account", default=".cai-a1-stage-worker")
    args = parser.parse_args(raw)

    accounts = {"custodian": args.custodian_account, "reviewer": args.reviewer_account,
                "issuer": args.issuer_account, "worker": args.worker_account}
    try:
        report = qualify(root=args.root, accounts=accounts, python_exe=args.python,
                         progress_log=args.progress_log)
    except QualificationRefusal as refusal:
        _emit({"verdict": "REFUSED", "code": refusal.code, "detail": refusal.detail,
               "checkpoint": "OPR_01_R6", "kind": "NATIVE_ROLE_CUSTODY_QUALIFICATION"},
              args.report)
        return EXIT_REFUSED

    _emit(report, args.report)
    if report["verdict"] != "PASS":
        # a non-PASS is a FAILED qualification, whatever the individual rows say
        return EXIT_FAILED
    return EXIT_OK


if __name__ == "__main__":                              # pragma: no cover - host only
    raise SystemExit(main())
