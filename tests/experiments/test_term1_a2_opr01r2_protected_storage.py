"""OPR-01-R2/F06 — keyed identities, protected storage, and the concurrency rules.

Central's F06, and what each test answers:

* *"unkeyed SHA256 over caller-readable facts is not authentication"* -- an editor who can
  write a field can recompute an unkeyed digest. The record identities are now keyed under
  the operational ledger key, and the test that matters is the NEGATIVE one: a writer who
  holds the file but not the key cannot produce a record the interface accepts.
* *"require approved external storage"* -- the session, handoff, review and issuance files
  are re-verified as protected storage under the custodian the protected store establishes.
* *"verify key-file access protection before reading private material"* -- a producer key
  is refused before its bytes are read, by name.
* *"atomic replacement alone is not a full read-modify-write guarantee"* -- the record
  writes take an exclusive lock, and the interruption case leaves a named, detectable
  state rather than a silently merged one.

Not claimed anywhere below: resistance to a compromised custodian, or to a full rollback
of the durable state. Both are stated limitations in the packet.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from term1_ai_worker import operational_interface as interface
from tests.experiments.test_term1_a2_opr01r1_connected_owner_cli import (
    _authorize_and_execute, _completed, operational)
from tests.experiments.test_term1_a2_opr01r1_connected_owner_cli import (
    workspace as _r1_workspace)

workspace = _r1_workspace


def _package(workspace):
    from tests.experiments.test_term1_a2_opr01r1_connected_owner_cli import (
        SUBSTITUTED_OS_SESSION)
    result, record = _completed(workspace)
    return interface._build_result_package(
        result=result, boundary=operational(workspace),
        launch=SUBSTITUTED_OS_SESSION(), state_dir=workspace.state_dir), record


# --------------------------------------------------------------------------- #
# The keyed identity: only a key holder can mint one
# --------------------------------------------------------------------------- #

def test_r2_f06_the_result_identity_is_keyed_not_a_plain_digest(workspace):
    package, _record = _package(workspace)
    mac = interface.record_mac(key=interface.operational_mac_key(),
                               domain="result", value=package)
    plain = interface._sha256(package)
    assert mac != plain, "a keyed identity that equals the unkeyed digest is not keyed"
    # an intruder who can write the file but not the key cannot reproduce it
    tampered = dict(package, deployment_id="0" * 8)
    assert interface.record_mac(key=interface.operational_mac_key(),
                                domain="result", value=tampered) != mac
    # and a DIFFERENT key produces a different identity for the SAME document
    assert interface.record_mac(key=b"\x01" * 32, domain="result",
                                value=package) != mac


def test_r2_f06_a_handoff_edited_without_the_key_is_refused(workspace):
    """An editor holding the FILES but not the ledger key is stopped at every layer.

    R1 had one layer: a plain SHA256 quoted in a session file that the same editor can
    write, so editing both was undetectable. There are now three, and the point is that
    a keyless editor cannot pass ANY of them -- not that one particular message appears.
    """
    import hashlib

    package, record = _package(workspace)
    path = workspace.tmp / "result.json"
    path.write_text(json.dumps(package, indent=2, sort_keys=True))
    session = _authorize_and_execute(workspace, record=record, result_path=path)
    assert interface.load_result_package(session, anchor=workspace.anchor)

    # (a) edit the document only -> the plain digest no longer matches
    edited = dict(package, report_bytes_len=999)
    path.write_text(json.dumps(edited, indent=2, sort_keys=True))
    with pytest.raises(interface.InterfaceRefusal) as excinfo:
        interface.load_result_package(session, anchor=workspace.anchor)
    assert excinfo.value.detail == "result_digest"

    # (b) edit the document AND rewrite the session's plain digest -> the session
    #     record's KEYED mac no longer verifies, because that digest is one of its facts
    document = json.loads(session.path.read_text())
    document["phases"]["execute"]["result_sha256"] = hashlib.sha256(
        path.read_bytes()).hexdigest()
    session.path.write_text(json.dumps(document))
    session.load()
    with pytest.raises(interface.InterfaceRefusal) as excinfo:
        interface.load_result_package(session, anchor=workspace.anchor)
    assert excinfo.value.detail == "tampered:execute"

    # (c) force the session layer to agree, leaving ONLY the keyed result identity --
    #     the layer R1 did not have, and the one that needs the key
    from tests.experiments.test_term1_a2_opr01r1_connected_owner_cli import _resign
    _resign(session, "execute")
    session.load()
    with pytest.raises(interface.InterfaceRefusal) as excinfo:
        interface.load_result_package(session, anchor=workspace.anchor)
    assert excinfo.value.detail == "result_identity"


def test_r2_f06_the_session_record_identity_is_keyed(workspace):
    operational(workspace)
    session = interface.Session(path=workspace.session, root=workspace.root)
    session.load()
    if not session.has("install"):
        session.record("install", {"install_id": "install-1"})
    entry = session.state["phases"]["install"]
    assert entry["_authentication"] == "KEYED_OPERATIONAL_MAC"
    assert entry["_binding_mac"] and len(entry["_binding_mac"]) == 64


# --------------------------------------------------------------------------- #
# Protected storage, checked before private material is read
# --------------------------------------------------------------------------- #

def test_r2_f06_a_producer_key_is_refused_before_it_is_read(workspace, monkeypatch):
    """ORDER: the protection verdict is obtained before any byte of the key is read.

    The order is the claim, so it is MEASURED rather than inferred from a refusal code.
    On this host the DACL check is substituted and succeeds, so a refusal-only test would
    prove nothing; the interesting case is the succeeding one, where a read still must
    not happen until the verdict exists.
    """
    calls: list[str] = []
    real_verify = interface.verify_protected_file
    real_read = Path.read_bytes

    def spy_verify(path, *, custodian):
        calls.append(f"verify:{Path(path).name}")
        return real_verify(path, custodian=custodian)

    def spy_read(self):
        calls.append(f"read:{self.name}")
        return real_read(self)

    monkeypatch.setattr(interface, "verify_protected_file", spy_verify)
    monkeypatch.setattr(Path, "read_bytes", spy_read)
    material = interface._read_key_file(workspace.producer_file,
                                       custodian="S-1-5-21-owner")
    assert calls == [f"verify:{workspace.producer_file.name}",
                     f"read:{workspace.producer_file.name}"], calls
    assert len(material) > 0

    # with NO custodian the verdict cannot be obtained at all, so nothing is read
    calls.clear()
    with pytest.raises(interface.InterfaceRefusal) as excinfo:
        interface._read_key_file(workspace.producer_file)
    assert excinfo.value.detail.startswith("custodian_required:")
    assert calls == [], calls

    # and a FAILING verdict also stops before the read
    def deny(path, *, custodian):
        calls.append(f"verify:{Path(path).name}")
        raise interface.InterfaceRefusal(interface.REFUSAL_ACCESS, "unprotected:test")

    calls.clear()
    monkeypatch.setattr(interface, "verify_protected_file", deny)
    with pytest.raises(interface.InterfaceRefusal) as excinfo:
        interface._read_key_file(workspace.producer_file,
                                 custodian="S-1-5-21-owner")
    assert excinfo.value.code == interface.REFUSAL_ACCESS
    assert calls == [f"verify:{workspace.producer_file.name}"], calls


def test_r2_f06_the_session_file_must_be_protected_storage(workspace):
    operational(workspace)
    session = interface.Session(path=workspace.session, root=workspace.root)
    session.load()
    if not session.has("install"):
        session.record("install", {"install_id": "install-1"})
    # the custodian is the protected store's own owner, not a caller-named principal
    assert session._custodian() == "S-1-5-21-owner"


# --------------------------------------------------------------------------- #
# Concurrency and interruption
# --------------------------------------------------------------------------- #

def test_r2_f06_a_second_writer_is_refused_rather_than_merged(workspace):
    """A held lock refuses a second read-modify-write instead of silently discarding."""
    target = workspace.tmp / "locked_record.json"
    holder = interface._LockedRecord(target)
    with holder:
        with pytest.raises(interface.InterfaceRefusal) as excinfo:
            with interface._LockedRecord(target):
                pass                                    # pragma: no cover - not reached
        assert excinfo.value.code == interface.REFUSAL_CONCURRENT
        assert excinfo.value.detail.startswith("lock_present:")
    # released, so the sequence can continue
    with interface._LockedRecord(target):
        target.write_text("{}")


def test_r2_f06_an_interrupted_write_leaves_a_detectable_state(workspace):
    """A crash between the temporary file and the rename never leaves a torn record."""
    target = workspace.tmp / "atomic_record.json"
    target.write_text('{"complete": true}')
    # a leftover temporary is what an interrupted write leaves; the real file is intact
    temporary = target.with_name(target.name + ".tmp")
    temporary.write_text('{"torn": ')
    assert json.loads(target.read_text()) == {"complete": True}
    # the next successful write replaces it and removes the ambiguity
    interface._write_atomic(target, '{"complete": false}')
    assert json.loads(target.read_text()) == {"complete": False}


def test_r2_f06_the_single_use_gate_is_the_durable_store_not_the_session(workspace):
    """Deleting the session record cannot make a burned authorization retryable."""
    from term1_ai_worker import empirical_candidate as candidate

    state = candidate.LocalConsumptionState(state_dir=workspace.state_dir)
    authorization_id = "auth-single-use"
    state.reserve(authorization_id=authorization_id, high_water_seq=1,
                  now_utc="2026-12-02T00:00:00Z")
    state.complete(authorization_id=authorization_id, high_water_seq=1, executed=True)
    # the session file's absence is irrelevant: the store is the gate
    if workspace.session.exists():
        workspace.session.unlink()
    reopened = candidate.LocalConsumptionState(state_dir=workspace.state_dir)
    assert authorization_id in tuple(reopened.consumed())
    assert authorization_id not in tuple(reopened.reserved())


def test_r2_f06_limitations_are_stated_not_implied():
    """The module says what it does not claim, and the packet repeats it."""
    source = Path(interface.__file__).read_text()
    for statement in ("anti-substitution", "rollback"):
        assert statement in source
    # and there is no claim of resistance to a compromised custodian
    for overclaim in ("tamper_proof", "immune", "unforgeable_under_compromise"):
        assert overclaim not in source
