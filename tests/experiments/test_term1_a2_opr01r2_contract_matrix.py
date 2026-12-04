"""OPR-01-R2/F05 — the producer-consumer matrix, built from ACTUAL generated objects.

Central's F05: *"produce a mechanical producer-consumer matrix from actual generated
objects"*, and the R1 packet's own claim was that its contracts were checked. They were
not checked against the producers: ``RECORD_KEYS`` required four fields no producer
emits and omitted ten it does. This module derives each consumer's closed key set from a
REAL object the producer generates, and asserts the two are the same set -- so the matrix
is a property of the code, and it fails when either side moves.

Each row is (producer, consumer, object). Every object below is produced by calling the
real function; nothing is transcribed by hand, which is what R1 did and what Central
rejected.
"""
from __future__ import annotations

import json
from types import SimpleNamespace

from term1_ai_worker import empirical_authorization as ea
from term1_ai_worker import empirical_declaration as declaration
from term1_ai_worker import empirical_runner as runner
from term1_ai_worker import operational_interface as interface

# --------------------------------------------------------------------------- #
# The producers, called for real
# --------------------------------------------------------------------------- #

SIBLINGS = ("model.joblib", "preprocessing.json", "calibration.json",
            "shap_background.json", "evaluation_summary.json", "protocol.md")


def produced_intermediate_record() -> dict:
    """``_build_intermediate_record`` over a report in the accepted worker shape."""
    identity = {key: "v" for key in ea.IDENTITY_KEYS}
    identity["marker_sha256"] = "1" * 64
    report = {
        "identity": identity,
        "sibling_sha256s": {name: "2" * 64 for name in SIBLINGS},
        "runtime": {key: "1.0" for key in ea.VERSION_KEYS},
        "custody": declaration.CUSTODY_NATIVE,
        "trace": {"deserializations": 1, "loader_invocations": 1},
        "science": {"fixture_count": 4, "verified_fixture_count": 4,
                    "abstained_fixture_count": 0, "repeatable": True,
                    "all_coalitions_evaluated": True, "lime_status": "COMPUTED",
                    "lime_withheld": False, "max_abs_discrepancy": 0.0,
                    "additivity_passed": True, "score_calibration_passed": True,
                    "shap_sum_check_passed": True},
        "controls": {"single_deserialization": True},
    }
    route = SimpleNamespace(policy={"reference_status": "NOT_AVAILABLE",
                                    "reference_evidence_sha256": None})
    ticket = SimpleNamespace(authorization_id="id", registry_id="registry-01",
                             lane=ea.LANE_CONTEMPORARY_EMPIRICAL
                             if hasattr(ea, "LANE_CONTEMPORARY_EMPIRICAL")
                             else "contemporary_empirical",
                             artifact_origin="HISTORICAL_ORIGIN")
    record = dict(runner._build_intermediate_record(
        route=route, ticket=ticket, report=report,
        cleanup={"processes": [], "verified": True}, now="2026-12-02T00:00:00Z"))
    # the two fields the NATIVE orchestrator appends at ``record_built``
    record["native_observations"] = {}
    record["test_only_run"] = False
    return record


def produced_declaration() -> dict:
    return declaration.build_declaration(
        authority_domain=declaration.AUTHORITY_TEST_ONLY,
        artifact_origin=declaration.ORIGIN_SYNTHETIC,
        execution_mode=declaration.MODE_PORTABLE,
        measured_custody=declaration.CUSTODY_SIMULATED,
        staged_program="candidate.py", staged_program_sha256="0" * 64,
        report_bytes=b"{}", simulated_observations={})


def produced_review() -> dict:
    """A REAL signed review, from the production signer, with a real Ed25519 key."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    key = Ed25519PrivateKey.from_private_bytes(bytes(range(13, 45)))
    record = produced_intermediate_record()
    return runner.review_completed_run(
        route=SimpleNamespace(boundary=SimpleNamespace(
            reviewer_id="reviewer-01", owner_id="owner-01",
            commit="a" * 40, tree="b" * 40, deployment_id="deployment-01")),
        record=dict(record, qualification="PINS_MATCH",
                    custody=declaration.CUSTODY_NATIVE),
        reviewer_key=key, reviewed_at_utc="2026-12-02T00:00:00Z")


# --------------------------------------------------------------------------- #
# The matrix
# --------------------------------------------------------------------------- #

def test_r2_f05_intermediate_record_fields_match_the_consumer_contract():
    produced = produced_intermediate_record()
    assert set(produced) == set(interface.RECORD_KEYS), {
        "missing_from_consumer": sorted(set(produced) - set(interface.RECORD_KEYS)),
        "phantom_in_consumer": sorted(set(interface.RECORD_KEYS) - set(produced))}
    # closed in both directions: the consumer would refuse one extra or missing field
    assert len(produced) == len(interface.RECORD_KEYS)


def test_r2_f05_execution_declaration_fields_match_the_consumer_contract():
    produced = produced_declaration()
    assert set(produced) == set(interface.DECLARATION_FIELDS), {
        "missing_from_consumer": sorted(set(produced) - set(interface.DECLARATION_FIELDS)),
        "phantom_in_consumer": sorted(set(interface.DECLARATION_FIELDS) - set(produced))}


def test_r2_f05_signed_review_fields_match_both_consumers():
    from term1_ai_worker import a2_seam_evidence as evidence

    review = produced_review()
    # the producer emits exactly the accepted schema
    assert set(review) == set(evidence.REVIEW_FIELDS)
    # the issuer's digest contract accepts it, and the digest covers the signature
    digest = interface.canonical_review_digest(review)
    assert isinstance(digest, str) and len(digest) == 64
    assert digest == interface._sha256({name: review[name]
                                        for name in evidence.REVIEW_FIELDS})
    # and a re-read of the same document (what issue/verify do) gives the same identity
    assert interface.canonical_review_digest(json.loads(json.dumps(review))) == digest


def test_r2_f05_the_review_digest_is_not_the_unsigned_digest():
    """The distinction F04 named: the signature is part of a signed document's identity."""
    from term1_ai_worker import a2_seam_evidence as evidence

    review = produced_review()
    unsigned_view = {name: review[name] for name in evidence.REVIEW_FIELDS
                     if name != "signature_b64"}
    assert interface.canonical_review_digest(review) != interface._sha256(unsigned_view)
    # the two digests R1 compared were exactly these two different objects
    assert set(unsigned_view) != set(review)


def test_r2_f05_the_handoff_contract_is_closed_over_its_builder():
    """The builder enforces ``RESULT_FIELDS`` at construction, both directions."""
    import inspect

    source = inspect.getsource(interface._build_result_package)
    # the check is in the builder, so a field added by accident refuses at the SOURCE
    assert "if set(package) != set(RESULT_FIELDS)" in source
    assert "package_fields" in source
    # and the private material the handoff may never carry is not in the contract
    for forbidden in ("producer_hmac_key", "password", "private_key", "report_bytes",
                      "captured", "signature_b64"):
        assert forbidden not in interface.RESULT_FIELDS
    # the two fields F05 named as ABSENT from R1's reconstruction are in the contract
    assert "terminal_state" in interface.RESULT_FIELDS
    assert "completion_ledger_entry" in interface.RESULT_FIELDS


def test_r2_f05_terminal_state_is_read_from_durable_state_not_asserted(tmp_path):
    """``terminal_state`` must be a READING, so it changes when the store changes."""
    from term1_ai_worker import empirical_candidate as candidate

    state_dir = tmp_path / "consumption"
    state_dir.mkdir()
    state = candidate.LocalConsumptionState(state_dir=state_dir)
    authorization_id = "auth-terminal-state"

    before = interface._terminal_state(state_dir=state_dir,
                                       authorization_id=authorization_id,
                                       ledger_entry={})
    assert before["consumed"] is False and before["still_reserved"] is False
    assert before["source"] == "local_consumption_state_and_completion_ledger"

    state.reserve(authorization_id=authorization_id, high_water_seq=1,
                  now_utc="2026-12-02T00:00:00Z")
    reserved = interface._terminal_state(state_dir=state_dir,
                                         authorization_id=authorization_id,
                                         ledger_entry={})
    assert reserved["still_reserved"] is True and reserved["consumed"] is False

    state.complete(authorization_id=authorization_id, high_water_seq=1, executed=True)
    finished = interface._terminal_state(state_dir=state_dir,
                                         authorization_id=authorization_id,
                                         ledger_entry={"decision": "COMMITTED",
                                                       "executed": True})
    assert finished["consumed"] is True and finished["still_reserved"] is False
    assert finished["ledger_decision"] == "COMMITTED"
    # R1 wrote these two values as LITERALS, which is why they could not be contradicted
    assert finished != {"consumed": True, "still_reserved": False}


def test_r2_f05_a_stub_reservation_is_refused_as_a_proof():
    """R1 hashed ``{"present": true}``; that is refused now, by name."""
    base = {"reservation": {"reservation": {"authorization_id": "auth-1"},
                            "mac": "", "receipt_key_id": "k"},
            "reservation_authorization_id": "auth-1"}
    with_assert = base
    try:
        interface._reservation_proof_digest(with_assert, authorization_id="auth-1")
    except interface.InterfaceRefusal as refusal:
        assert refusal.detail == "reservation_proof_unkeyed"
    else:                                                # pragma: no cover - guard
        raise AssertionError("an unkeyed receipt was accepted as a proof")

    keyed = {"reservation": {"reservation": {"authorization_id": "auth-1"},
                             "mac": "a" * 64, "receipt_key_id": "k"},
             "reservation_authorization_id": "auth-1"}
    first = interface._reservation_proof_digest(keyed, authorization_id="auth-1")
    # a DIFFERENT reservation has a different identity, which a presence hash did not
    other = {"reservation": {"reservation": {"authorization_id": "auth-1"},
                             "mac": "b" * 64, "receipt_key_id": "k"},
             "reservation_authorization_id": "auth-1"}
    assert interface._reservation_proof_digest(other, authorization_id="auth-1") != first
    # and a receipt for ANOTHER authorization is refused
    try:
        interface._reservation_proof_digest(keyed, authorization_id="auth-2")
    except interface.InterfaceRefusal as refusal:
        assert refusal.detail == "reservation_proof_other_authorization"
    else:                                                # pragma: no cover - guard
        raise AssertionError("a receipt for another authorization was accepted")
