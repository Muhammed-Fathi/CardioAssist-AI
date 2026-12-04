"""The CHILD side of the OPR-01-R4 role-separated review tests. Not a test module.

Invoked as ``python -m tests.experiments._opr_r4_child <role> <json-args>``.

Each call is a real, separate interpreter performing one ROLE's work and nothing else.
The point of a separate process is that role custody becomes a fact about the operating
system rather than an assertion in a report field:

* the ``reviewer`` role is given ONLY the review package, the independently authenticated
  expectation reference, its own Ed25519 key, the trust anchor and the authority root.
  It is given no producer key path, and the harness records whether ``operational_mac_key``
  is reachable at all -- which it is not, because nothing installed a boundary here;
* the ``custodian`` roles (``prepare`` and ``accept``) hold the producer key and the
  session, because that is their own custody.

The Windows DACL/ancestry/restricted-logon seams are substituted here, in the child, and
are named in the JSON result. They cannot make a run native.
"""
from __future__ import annotations

import json
import os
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
        lambda pinned: SimpleNamespace(owner_sid="S-1-5-21-owner", dacl_protected=True,
                                       dacl_present=True, dacl_is_null=False, aces=()))
    security.close_win32_handle = lambda pinned: None
    security.evaluate_stage_handle_dacl_policy = (
        lambda snapshot, *, custodian_sid, worker_sid, is_directory, allow_worker_read:
        SimpleNamespace(ok=True, code="permitted"))
    security.ProtectedStagingError = Error


def _probe_mac_key_access() -> dict:
    """What this process can reach of the producer secret, measured, not asserted.

    This is Central's F01 requirement: a report field is not evidence. The child asks the
    production function directly and records the actual outcome.
    """
    from term1_ai_worker import empirical_candidate as candidate
    from term1_ai_worker import operational_interface as interface

    result = {"operational_mac_key_callable": False, "operational_mac_key_obtained": False,
              "boundary_installed": False, "producer_key_path_supplied": False,
              "producer_key_path_env_present": "OPR_R4_PRODUCER_KEY" in os.environ,
              "error": ""}
    try:
        boundary = candidate.operational_boundary()
        result["boundary_installed"] = True
        result["boundary_type"] = type(boundary).__name__
    except Exception as error:                          # noqa: BLE001 - measured
        result["boundary_error"] = str(getattr(error, "code", "") or type(error).__name__)
    try:
        interface.operational_mac_key()
        result["operational_mac_key_obtained"] = True
    except Exception as error:                          # noqa: BLE001 - measured
        result["error"] = str(getattr(error, "code", "") or type(error).__name__)
    result["operational_mac_key_callable"] = callable(interface.operational_mac_key)
    # The same question about PUBLIC authority, which is what a reviewer is entitled to.
    # If this also fails, the reviewer is not blocked by the producer secret alone.
    try:
        import pathlib as _p
        root = _p.Path(os.environ["OPR_R4_ROOT"]) if "OPR_R4_ROOT" in os.environ \
            else None
        anchor_path = (_p.Path(os.environ["OPR_R4_ANCHOR"])
                       if "OPR_R4_ANCHOR" in os.environ else None)
        if root is not None and anchor_path is not None:
            anchor = interface.load_trust_anchor(anchor_path)
            public = interface.reopen_public_authority(root=root, anchor=anchor)
            result["public_authority"] = "OK"
            result["approval_is_protected"] = public["approval_is_protected"]
            result["producer_hmac_key_absent"] = public["producer_hmac_key"] is None
        else:
            result["public_authority"] = "NOT_PROBED"
    except Exception as error:                          # noqa: BLE001 - measured
        result["public_authority"] = str(getattr(error, "code", "")
                                         or type(error).__name__)
        result["public_authority_detail"] = str(getattr(error, "detail", ""))
    return result


def main(argv: list[str]) -> int:
    role = argv[0]
    request = json.loads(argv[1])
    _apply_os_substitutions()
    from term1_ai_worker import operational_interface as interface

    outcome: dict = {"role": role, "pid": os.getpid()}
    if role == "reviewer":
        outcome["producer_secret_access"] = _probe_mac_key_access()
        # the reviewer is handed NO producer key: there is no such argument to give it
        assert "producer_key" not in request, "reviewer was handed a producer key path"
        try:
            report = interface.phase_review(
                session=None,
                anchor_path=__import__("pathlib").Path(request["anchor"]),
                root=__import__("pathlib").Path(request["root"]),
                package_file=__import__("pathlib").Path(request["package"]),
                expectation_file=__import__("pathlib").Path(request["expectation"]),
                reviewer_key_file=__import__("pathlib").Path(
                    request["reviewer_key"]),
                reviewer_id=request["reviewer_id"],
                reviewed_at_utc=request["now_utc"],
                output=__import__("pathlib").Path(request["output"]),
                source_root=__import__("pathlib").Path(request["source_root"]))
            outcome.update({"status": "OK", "report": report})
        except Exception as error:                      # noqa: BLE001 - reported
            outcome.update({"status": "REFUSED",
                            "code": str(getattr(error, "code", "") or ""),
                            "detail": str(getattr(error, "detail", "")
                                          or type(error).__name__)})
    elif role == "reviewer-r3":
        # The R3 CONTRACT, called exactly as R3 defines it: it takes the custodian's
        # session, and authenticates that session's preparation record. This exists to
        # document the defect precisely; it is not the R4 reviewer.
        outcome["producer_secret_access"] = _probe_mac_key_access()
        try:
            report = interface.phase_review(
                session=interface.Session(
                    path=__import__("pathlib").Path(request["session"]),
                    root=__import__("pathlib").Path(request["root"])),
                anchor_path=__import__("pathlib").Path(request["anchor"]),
                root=__import__("pathlib").Path(request["root"]),
                request_file=__import__("pathlib").Path(request["package"]),
                verification_file=__import__("pathlib").Path(request["expectation"]),
                reviewer_key_file=__import__("pathlib").Path(
                    request["reviewer_key"]),
                reviewer_id=request["reviewer_id"],
                reviewed_at_utc=request["now_utc"],
                output=__import__("pathlib").Path(request["output"]),
                source_root=__import__("pathlib").Path(request["source_root"]))
            outcome.update({"status": "OK", "report": report})
        except Exception as error:                      # noqa: BLE001 - reported
            import traceback as _tb
            outcome.update({"status": "REFUSED",
                            "code": str(getattr(error, "code", "") or ""),
                            "detail": str(getattr(error, "detail", "")
                                          or type(error).__name__),
                            "traceback": _tb.format_exc()})
    elif role == "custodian-prepare":
        session = interface.Session(
            path=__import__("pathlib").Path(request["session"]),
            root=__import__("pathlib").Path(request["root"]))
        try:
            report = interface.phase_review_prepare(
                root=__import__("pathlib").Path(request["root"]), session=session,
                anchor_path=__import__("pathlib").Path(request["anchor"]),
                producer_key_file=__import__("pathlib").Path(request["producer_key"]),
                state_dir=__import__("pathlib").Path(request["state_dir"]),
                output=__import__("pathlib").Path(request["package"]),
                verification_output=__import__("pathlib").Path(
                    request["expectation"]),
                source_root=__import__("pathlib").Path(request["source_root"]))
            outcome.update({"status": "OK", "report": report})
        except Exception as error:                      # noqa: BLE001 - reported
            outcome.update({"status": "REFUSED",
                            "code": str(getattr(error, "code", "") or ""),
                            "detail": str(getattr(error, "detail", "")
                                          or type(error).__name__)})
    elif role == "custodian-accept":
        session = interface.Session(
            path=__import__("pathlib").Path(request["session"]),
            root=__import__("pathlib").Path(request["root"]))
        try:
            report = interface.phase_review_accept(
                root=__import__("pathlib").Path(request["root"]), session=session,
                anchor_path=__import__("pathlib").Path(request["anchor"]),
                producer_key_file=__import__("pathlib").Path(request["producer_key"]),
                state_dir=__import__("pathlib").Path(request["state_dir"]),
                review_file=__import__("pathlib").Path(request["review"]),
                package_file=__import__("pathlib").Path(request["package"]),
                expectation_file=__import__("pathlib").Path(request["expectation"]),
                source_root=__import__("pathlib").Path(request["source_root"]))
            outcome.update({"status": "OK", "report": report})
        except Exception as error:                      # noqa: BLE001 - reported
            outcome.update({"status": "REFUSED",
                            "code": str(getattr(error, "code", "") or ""),
                            "detail": str(getattr(error, "detail", "")
                                          or type(error).__name__)})
    else:                                               # pragma: no cover - closed
        outcome.update({"status": "REFUSED", "detail": f"unknown_role:{role}"})
    if request.get("traceback"):
        import traceback as _tb
        outcome["traceback"] = _tb.format_exc()
    sys.stderr.write(json.dumps({"child_pid": os.getpid(), "role": role}) + "\n")
    sys.stdout.write(json.dumps(outcome, sort_keys=True, default=str) + "\n")
    return 0 if outcome.get("status") == "OK" else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
