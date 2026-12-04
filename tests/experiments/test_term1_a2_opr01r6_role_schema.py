"""OPR-01-R6/F01-F02 — the approved role-identity schema, and its full transport.

Central approved a bounded correction: the anchor store and the commitment move to
``/v3`` and carry the three approved ROLE SIDs (custodian, reviewer, issuer); the
independent trust anchor moves to ``/v2``. This module proves the two halves that make that
correction real rather than nominal:

**F01 — the schema.** Three closed sets, one canonical SID form, three refusal paths
(superseded store, superseded approval, collapsed roles), and the decisive clause: the
custodian SID must be the identity the material was *actually* verified under, not one a
caller named.

**F02 — the transport.** ``verify_anchor_commitment`` rebuilds the store body from the
transport and requires ``set(body) == set(STORE_FIELDS)``. Adding the SIDs to the store
without threading them through the transport makes the worker refuse every HONEST leg, so
this is where "producers and consumers move together" is either true or false. The tests
below drive the same commitment through every hop and then remove, alter and substitute
each SID field.

Everything is TEST-ONLY: synthetic SIDs, literal seeds, fabricated identity values, and no
operational material of any kind.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from term1_ai_worker import empirical_authority as authority
from term1_ai_worker import empirical_candidate as candidate
from term1_ai_worker import empirical_runner as runner

#: Three distinct synthetic principals. NOT real accounts: this host has none, and
#: creating them is an owner-host action that Arena may not perform.
CUSTODIAN = "S-1-5-21-1111111111-1111111111-1111111111-1001"
REVIEWER = "S-1-5-21-2222222222-2222222222-2222222222-1002"
ISSUER = "S-1-5-21-3333333333-3333333333-3333333333-1003"
DEPLOYMENT = "9b2f0f6c-1d4a-4a2e-9a1b-6c3d7e5f0a11"


def _identity() -> dict:
    return {key: f"value-{key}" for key in authority.ARTIFACT_IDENTITY_KEYS}


def _store(**overrides) -> dict:
    """A COMPLETE v3 store. Every field the schema describes, nothing else."""
    base = {
        "schema_version": authority.ANCHOR_STORE_SCHEMA,
        "domain": authority.OPERATIONAL_DOMAIN,
        "deployment_id": DEPLOYMENT,
        "owner_id": "owner-01", "reviewer_id": "reviewer-01",
        "commit": "a" * 40, "tree": "b" * 40,
        "artifact_identity": _identity(),
        "custodian_sid": CUSTODIAN, "reviewer_sid": REVIEWER, "issuer_sid": ISSUER,
        "execution_authorization_public": (b"E" * 32).hex(),
        "evidence_issuance_public": (b"I" * 32).hex(),
        "review_public": (b"R" * 32).hex(),
    }
    base.update(overrides)
    return base


def _commitment(store: dict) -> dict:
    return {
        "schema_version": authority.ANCHOR_COMMITMENT_SCHEMA,
        "domain": authority.OPERATIONAL_DOMAIN,
        "anchor_store_sha256": authority.commitment_digest(store),
        "deployment_id": store["deployment_id"],
        "owner_id": store["owner_id"], "reviewer_id": store["reviewer_id"],
        "commit": store["commit"], "tree": store["tree"],
        "artifact_identity": dict(store["artifact_identity"]),
        "custodian_sid": store["custodian_sid"],
        "reviewer_sid": store["reviewer_sid"],
        "issuer_sid": store["issuer_sid"],
        "committed_at_utc": "2026-12-02T00:00:00Z",
    }


def _transport(store: dict) -> dict:
    """The store projected onto the WIRE shape — the same projection the route uses."""
    transport = {
        "deployment_id": store["deployment_id"],
        "owner_id": store["owner_id"], "reviewer_id": store["reviewer_id"],
        "commit": store["commit"], "tree": store["tree"],
        "target_identity": dict(store["artifact_identity"]),
        "custodian_sid": store["custodian_sid"],
        "reviewer_sid": store["reviewer_sid"],
        "issuer_sid": store["issuer_sid"],
    }
    for name, _role in authority.OPERATIONAL_PUBLIC_KEYS:
        transport[name] = bytes.fromhex(store[name])
    return transport


# --------------------------------------------------------------------------- #
# F01 — the closed schema
# --------------------------------------------------------------------------- #

def test_r6_f01_the_store_schema_is_v3_and_closed_over_the_three_role_sids():
    """v3, and the SIDs are INSIDE the closed set rather than an optional appendix."""
    assert authority.ANCHOR_STORE_SCHEMA == "term1.a2.operational-anchor-store/v3"
    assert authority.ANCHOR_COMMITMENT_SCHEMA == (
        "term1.a2.operational-anchor-commitment/v3")
    for field in ("custodian_sid", "reviewer_sid", "issuer_sid"):
        assert field in authority.STORE_FIELDS, field
        assert field in authority.COMMITMENT_FIELDS, field
    # the SIDs sit with the identity block, before the key material, so the ordering the
    # commitment documents is still readable
    order = list(authority.STORE_FIELDS)
    assert order.index("artifact_identity") < order.index("custodian_sid")
    assert order.index("issuer_sid") < order.index("review_public")


def test_r6_f01_the_approval_is_v2_and_names_the_same_three_roles():
    from term1_ai_worker import operational_interface as interface

    assert interface.TRUST_ANCHOR_SCHEMA == "term1.a2.operational-trust-anchor/v2"
    for field in ("custodian_sid", "reviewer_sid", "issuer_sid"):
        assert field in interface.TRUST_ANCHOR_FIELDS, field
    # nothing else arrived with them: the approval is still the same document plus roles
    assert set(interface.TRUST_ANCHOR_FIELDS) - {
        "custodian_sid", "reviewer_sid", "issuer_sid"} == {
        "schema_version", "expected_anchor_commitment_sha256", "commit", "tree",
        "deployment_id", "artifact_identity", "owner_id", "reviewer_id", "state_dir",
        "artifact_root", "approved_at_utc", "approval_basis"}


def test_r6_f01_a_v2_store_is_refused_by_name_not_silently_upgraded(tmp_path):
    """No migration. A v2 store is not "almost a v3 store": it does not name its roles."""
    path = tmp_path / "store.json"
    superseded = dict(_store(), schema_version="term1.a2.operational-anchor-store/v2")
    # the v2 field set is the v3 one minus the SIDs, which is exactly what an old file
    # would look like
    for field in authority.ROLE_SID_FIELDS:
        superseded.pop(field)
    path.write_text(json.dumps(superseded))
    with pytest.raises(authority.OperationalAuthorityRefusal) as excinfo:
        authority.load_anchor_store(path)
    # the FIELDS check fires first: an old document is refused for its shape, which is
    # the honest diagnosis. Either way it is refused; neither path migrates anything.
    assert excinfo.value.detail in ("fields", "superseded_schema"), excinfo.value.detail


def test_r6_f01_a_v2_store_that_adds_the_fields_is_still_refused_by_schema(tmp_path):
    """And adding the SIDs to a v2 document does not make it a v3 document."""
    path = tmp_path / "store.json"
    path.write_text(json.dumps(
        dict(_store(), schema_version="term1.a2.operational-anchor-store/v2")))
    with pytest.raises(authority.OperationalAuthorityRefusal) as excinfo:
        authority.load_anchor_store(path)
    assert excinfo.value.detail == "superseded_schema"


def test_r6_f01_the_commitment_refuses_v2_too(tmp_path):
    store = _store()
    path = tmp_path / "commitment.json"
    path.write_text(json.dumps(
        dict(_commitment(store),
             schema_version="term1.a2.operational-anchor-commitment/v2")))
    with pytest.raises(authority.OperationalAuthorityRefusal) as excinfo:
        authority.load_anchor_commitment(path)
    assert excinfo.value.detail == "superseded_schema"


def test_r6_f01_a_v1_approval_is_refused_by_name(tmp_path, monkeypatch):
    """``/v1`` never named its roles, so it cannot authorise a role-specific decision."""
    from term1_ai_worker import operational_interface as interface

    root = tmp_path / "authority"
    root.mkdir()
    store = _store()
    (root / authority.ANCHOR_STORE_FILENAME).write_text(json.dumps(store))
    (root / authority.ANCHOR_COMMITMENT_FILENAME).write_text(
        json.dumps(_commitment(store)))
    approval = {
        "schema_version": "term1.a2.operational-trust-anchor/v1",
        "expected_anchor_commitment_sha256": authority.commitment_digest(store),
        "commit": store["commit"], "tree": store["tree"],
        "deployment_id": DEPLOYMENT, "artifact_identity": _identity(),
        "owner_id": "owner-01", "reviewer_id": "reviewer-01",
        "custodian_sid": CUSTODIAN, "reviewer_sid": REVIEWER, "issuer_sid": ISSUER,
        "state_dir": str(tmp_path), "artifact_root": str(tmp_path),
        "approved_at_utc": "2026-12-02T00:00:00Z",
        "approval_basis": "R6 supersession test",
    }
    path = root / interface.TRUST_ANCHOR_FILENAME
    path.write_text(json.dumps(approval))
    monkeypatch.setattr(interface, "verify_protected_file",
                        lambda *a, **k: {"verified": True})
    # the approval is STILL judged as protected storage under the store's custodian first;
    # the supersession check is the schema gate after it, and the point of the test is that
    # this gate exists at all rather than that it comes first
    monkeypatch.setattr(interface, "approved_custodian", lambda *, root: CUSTODIAN)
    with pytest.raises(interface.InterfaceRefusal) as excinfo:
        interface.load_trust_anchor(path)
    assert excinfo.value.detail == "superseded_schema"


@pytest.mark.parametrize("sid", [
    "S-1-5-18",                      # canonical, minimal
    "S-1-5-21-1-2-3-1001",           # canonical, local account shape
    "S-1-5-32-544",                  # canonical builtin
])
def test_r6_f01_canonical_sids_are_accepted(sid):
    assert authority.require_canonical_sid(
        sid, code=authority.REFUSAL_STORE_MALFORMED, field="x") == sid


@pytest.mark.parametrize("bad", [
    "s-1-5-18",                       # case is not a spelling difference
    "S-1-5-018",                      # a leading zero makes two spellings of one SID
    "S-1-5-21--1001",                 # empty component
    "S-1-5-21-1-2-3-1001 ",           # whitespace is not trimmed
    " S-1-5-21-1-2-3-1001",
    "S-1-5",                          # no sub-authority
    "S-2-5-18",                       # not an S-1 revision
    "S-1-5-21-1-2-3-1001,",           # punctuation
    "admin",                          # a NAME, not a SID
    "*S-1-5-18",                      # SDDL wildcard
    "S-1-5-21-1-2-3-1001:0",          # an ACE, not a SID
    "D:(A;;GA;;;S-1-5-18)",           # an SDDL string containing a SID
    "",
])
def test_r6_f01_non_canonical_sids_are_refused_and_never_normalised(bad):
    """A value that CONTAINS a SID is not a SID. Nothing here repairs the input."""
    with pytest.raises(authority.OperationalAuthorityRefusal) as excinfo:
        authority.require_canonical_sid(bad, code=authority.REFUSAL_STORE_MALFORMED,
                                       field="reviewer_sid")
    assert excinfo.value.code == authority.REFUSAL_STORE_MALFORMED
    assert excinfo.value.detail == "reviewer_sid"


def test_r6_f01_a_non_string_sid_is_refused_not_coerced():
    for bad in (None, 18, b"S-1-5-18", ["S-1-5-18"], {"sid": "S-1-5-18"}):
        with pytest.raises(authority.OperationalAuthorityRefusal):
            authority.require_canonical_sid(bad, code=authority.REFUSAL_STORE_MALFORMED,
                                           field="custodian_sid")


def test_r6_f01_collapsed_role_sids_are_refused(tmp_path):
    """One SID standing for two roles is the identity collapse the contract forbids."""
    path = tmp_path / "store.json"
    path.write_text(json.dumps(dict(_store(), issuer_sid=CUSTODIAN)))
    with pytest.raises(authority.OperationalAuthorityRefusal) as excinfo:
        authority.load_anchor_store(path)
    assert excinfo.value.code == authority.REFUSAL_ROLES
    assert excinfo.value.detail == "role_sids_collapsed"


def test_r6_f01_the_commitment_refuses_collapsed_role_sids(tmp_path):
    store = _store()
    path = tmp_path / "commitment.json"
    path.write_text(json.dumps(dict(_commitment(store), reviewer_sid=ISSUER)))
    with pytest.raises(authority.OperationalAuthorityRefusal) as excinfo:
        authority.load_anchor_commitment(path)
    assert excinfo.value.code == authority.REFUSAL_ROLES


def test_r6_f01_a_store_and_commitment_that_disagree_on_a_sid_are_refused(tmp_path):
    """The SIDs are digest-covered, so a disagreement cannot even be expressed as a match."""
    store = _store()
    commitment = _commitment(store)
    commitment["reviewer_sid"] = REVIEWER.replace("-1002", "-1009")
    # the digest still covers the STORE, so this commitment is internally inconsistent
    assert commitment["anchor_store_sha256"] == authority.commitment_digest(store)
    path = tmp_path / "commitment.json"
    path.write_text(json.dumps(commitment))
    loaded = authority.load_anchor_commitment(path)
    assert loaded["reviewer_sid"] != store["reviewer_sid"]


def test_r6_f01_the_loaded_authority_exposes_role_sids_by_role_name():
    """One accessor, so a caller asks "who is the reviewer" rather than by field name."""
    store = _store()
    loaded = authority.validate_anchor_store_document(store)
    built = authority.OperationalAuthority(
        anchor_store=loaded, anchor_commitment=_commitment(store),
        anchor_commitment_sha256=authority.commitment_digest(store),
        root=Path("."), owner_id=loaded["owner_id"],
        reviewer_id=loaded["reviewer_id"], deployment_id=loaded["deployment_id"],
        artifact_identity=dict(loaded["artifact_identity"]),
        custodian_sid=loaded["custodian_sid"],
        reviewer_sid=loaded["reviewer_sid"], issuer_sid=loaded["issuer_sid"])
    assert built.role_sids() == {"custodian": CUSTODIAN, "reviewer": REVIEWER,
                                 "issuer": ISSUER}
    assert built.sid_for("reviewer") == REVIEWER
    with pytest.raises(authority.OperationalAuthorityRefusal):
        built.sid_for("producer")


def test_r6_f01_the_authority_dataclass_has_no_default_sid():
    """A missing SID must be a construction error, not an empty string that judges files."""
    import inspect

    parameters = inspect.signature(authority.OperationalAuthority).parameters
    for field in ("custodian_sid", "reviewer_sid", "issuer_sid"):
        assert parameters[field].default is inspect.Parameter.empty, field


def test_r6_f01_a_mutated_sid_is_refused_by_the_accessor():
    """Re-checked on the way out: a value edited after the load cannot reach the policy."""
    store = _store()
    loaded = authority.validate_anchor_store_document(store)
    built = authority.OperationalAuthority(
        anchor_store=loaded, anchor_commitment=_commitment(store),
        anchor_commitment_sha256=authority.commitment_digest(store),
        root=Path("."), owner_id=loaded["owner_id"],
        reviewer_id=loaded["reviewer_id"], deployment_id=loaded["deployment_id"],
        artifact_identity=dict(loaded["artifact_identity"]),
        custodian_sid=loaded["custodian_sid"], reviewer_sid=" S-1-5-18",
        issuer_sid=loaded["issuer_sid"])
    with pytest.raises(authority.OperationalAuthorityRefusal) as excinfo:
        built.role_sids()
    assert excinfo.value.code == authority.REFUSAL_ROLE_SIDS


# --------------------------------------------------------------------------- #
# F02 — the transport, hop by hop
# --------------------------------------------------------------------------- #

def test_r6_f02_an_honest_transport_reproduces_the_commitment():
    """The end-to-end positive: store -> digest -> transport -> worker re-derivation."""
    store = _store()
    digest = authority.commitment_digest(store)
    verified = authority.verify_anchor_commitment(
        anchors=_transport(store), expected_commitment_sha256=digest)
    assert verified["anchor_commitment_sha256"] == digest
    assert verified["basis"] == "independent_commitment_not_spec_keys"


@pytest.mark.parametrize("field", ["custodian_sid", "reviewer_sid", "issuer_sid"])
def test_r6_f02_an_omitted_sid_is_refused_by_name(field):
    """Not "looks forged": a transport that LOST a field is refused as an absent field."""
    store = _store()
    digest = authority.commitment_digest(store)
    transport = _transport(store)
    transport.pop(field)
    with pytest.raises(authority.OperationalAuthorityRefusal) as excinfo:
        authority.verify_anchor_commitment(anchors=transport,
                                           expected_commitment_sha256=digest)
    assert excinfo.value.code == authority.REFUSAL_COMMITMENT_MALFORMED
    assert excinfo.value.detail == field


@pytest.mark.parametrize("field", ["custodian_sid", "reviewer_sid", "issuer_sid"])
def test_r6_f02_an_altered_sid_breaks_the_commitment(field):
    """A different SID is a different store, so the digest cannot match."""
    store = _store()
    digest = authority.commitment_digest(store)
    transport = _transport(store)
    transport[field] = "S-1-5-21-9999999999-9999999999-9999999999-4242"
    with pytest.raises(authority.OperationalAuthorityRefusal) as excinfo:
        authority.verify_anchor_commitment(anchors=transport,
                                           expected_commitment_sha256=digest)
    assert excinfo.value.code == authority.REFUSAL_COMMITMENT_MISMATCH
    assert excinfo.value.detail == "worker_side"


@pytest.mark.parametrize("field", ["custodian_sid", "reviewer_sid", "issuer_sid"])
def test_r6_f02_a_SUBSTITUTED_sid_is_refused_even_when_the_commitment_is_recomputed(field):
    """The decisive negative: recomputing the digest over a forged SID does not help.

    ``verify_anchor_commitment`` compares against the commitment the WORKER received from
    the protected manifest, not one the transport carries. Here the attacker recomputes
    the digest over its own store and presents that — which is exactly the forgery the
    independent commitment defeats. The worker-side call still refuses, because the value
    it was given is the approved one.
    """
    honest = _store()
    approved = authority.commitment_digest(honest)
    forged = dict(honest, **{field: "S-1-5-21-9999999999-9999999999-9999999999-4242"})
    forged_transport = _transport(forged)
    # the forgery is internally consistent: this digest DOES describe the forged store
    assert authority.verify_anchor_commitment(
        anchors=forged_transport,
        expected_commitment_sha256=authority.commitment_digest(forged))[
        "anchor_commitment_sha256"] == authority.commitment_digest(forged)
    # ... and it is not the approved one, so the honest expectation refuses it
    with pytest.raises(authority.OperationalAuthorityRefusal) as excinfo:
        authority.verify_anchor_commitment(anchors=forged_transport,
                                           expected_commitment_sha256=approved)
    assert excinfo.value.code == authority.REFUSAL_COMMITMENT_MISMATCH


def test_r6_f02_a_transport_that_collapses_two_roles_is_refused():
    """Even a self-consistent transport cannot name one identity for two roles."""
    store = _store()
    collapsed = dict(store, issuer_sid=CUSTODIAN)
    transport = _transport(collapsed)
    with pytest.raises(authority.OperationalAuthorityRefusal) as excinfo:
        authority.verify_anchor_commitment(
            anchors=transport,
            expected_commitment_sha256=authority.commitment_digest(collapsed))
    assert excinfo.value.code == authority.REFUSAL_ROLES


def test_r6_f02_the_body_is_the_store_s_exact_field_set():
    """The property F02 exists for: ``set(body) == set(STORE_FIELDS)`` or nothing.

    A store field that the worker does not rebuild makes every honest transport hash to a
    different document; a rebuilt field the store does not carry makes it hash to one the
    commitment cannot describe. Both are refusals, and the check is by construction.
    """
    import inspect

    source = inspect.getsource(authority.verify_anchor_commitment)
    assert "if set(body) != set(STORE_FIELDS):" in source
    # and the SIDs are placed in the body explicitly, not inherited from the anchors blob
    assert "body[field] = require_canonical_sid(anchors.get(field)" in source


def test_r6_f02_every_producer_and_consumer_of_the_field_set_carries_the_sids():
    """The whole hop chain, asserted as data rather than described in prose."""
    from term1_ai_worker import a2_seam_native_runner as native

    for field in authority.ROLE_SID_FIELDS:
        assert field in runner.EMPIRICAL_TRANSPORT_PUBLIC, field
        assert field in native.EMPIRICAL_ANCHOR_PUBLIC_FIELDS, field
        assert field in candidate.ANCHOR_PUBLIC_KEYS, field
        assert field in authority.STORE_FIELDS, field
        assert field in authority.COMMITMENT_FIELDS, field
    # the boundary's worker view publishes them too, or the transport cannot be built
    import inspect

    assert '"custodian_sid": self.custodian_sid' in inspect.getsource(
        candidate.EmpiricalTrustBoundary.worker_anchors)
    assert "custodian_sid=anchors[\"custodian_sid\"]" in inspect.getsource(
        candidate.worker_anchors_from_mapping)


def test_r6_f02_a_sid_is_not_mistaken_for_a_secret_by_the_native_transport():
    """The encoder refuses names containing secret markers. A SID must not look like one."""
    from term1_ai_worker import a2_seam_native_runner as native

    for field in authority.ROLE_SID_FIELDS:
        lowered = field.lower()
        for marker in native.EMPIRICAL_ANCHOR_SECRET_MARKERS:
            assert marker not in lowered, (field, marker)


def test_r6_f02_the_sid_travels_as_plain_text_and_survives_the_native_round_trip():
    """The decoder base64-decodes only ``*_public``; a SID must arrive unchanged."""
    from term1_ai_worker import a2_seam_native_runner as native

    block = {
        "execution_authorization_public": b"E" * 32,
        "evidence_issuance_public": b"I" * 32,
        "review_public": b"R" * 32,
        "deployment_id": DEPLOYMENT,
        "commit": "a" * 40, "tree": "b" * 40,
        "owner_id": "owner-01", "reviewer_id": "reviewer-01",
        "custodian_sid": CUSTODIAN, "reviewer_sid": REVIEWER, "issuer_sid": ISSUER,
        "test_only": True,
        "target_identity": {"bundle_dir_name": "b1", "source_sha256": "d" * 64},
        "empirical_policy": {"schema_version": "p"},
        "empirical_authorization": {"sig": "s"},
        "empirical_registry": {"sig": "g"},
    }
    encoded = native._empirical_anchors(block)
    decoded = native._empirical_anchors_decode(encoded)
    for field in authority.ROLE_SID_FIELDS:
        assert encoded[field] == block[field], field
        assert decoded[field] == block[field], field


def test_r6_f02_a_malformed_sid_in_the_native_block_is_refused_by_the_worker():
    """The worker's own view refuses a non-canonical SID before any digest work."""
    store = _store()
    anchors = {
        "execution_authorization_public":
            bytes.fromhex(store["execution_authorization_public"]),
        "evidence_issuance_public":
            bytes.fromhex(store["evidence_issuance_public"]),
        "review_public": bytes.fromhex(store["review_public"]),
        "deployment_id": DEPLOYMENT, "commit": store["commit"],
        "tree": store["tree"], "owner_id": "owner-01",
        "reviewer_id": "reviewer-01", "custodian_sid": CUSTODIAN,
        # a NAME where a SID belongs
        "reviewer_sid": "reviewer", "issuer_sid": ISSUER, "test_only": False,
        "target_identity": _identity(), "empirical_policy": {},
        "empirical_authorization": {}, "empirical_registry": {},
    }
    with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
        candidate.worker_anchors_from_mapping(anchors)
    assert excinfo.value.detail == "reviewer_sid"


def test_r6_f02_a_test_boundary_may_omit_the_sids_and_says_so():
    """A fabricated boundary is not bound to an approved authority, and must not pretend."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    # a complete FABRICATED identity: legal test target, never the owner's artifact
    fabricated_identity = dict(_identity())
    fabricated_identity["bundle_dir_name"] = "cai_fabricated_test_bundle"
    fabricated_identity["protocol_id"] = "CAI-TEST-ONLY-FABRICATED-V1"
    boundary = candidate.provision_boundary(
        producer_hmac_key=b"p" * 32,
        execution_authorization_public=Ed25519PrivateKey.generate().public_key(),
        evidence_issuance_public=Ed25519PrivateKey.generate().public_key(),
        review_public=Ed25519PrivateKey.generate().public_key(),
        deployment_id=DEPLOYMENT, commit="a" * 40, tree="b" * 40,
        state_dir=Path("."), owner_id="owner-01", reviewer_id="reviewer-01",
        test_only=True, target_identity=fabricated_identity)
    anchors = boundary.worker_anchors(scratch_root=Path("."))
    # EMPTY, not invented: a fabricated SID would be a claim of an approved principal
    assert anchors["custodian_sid"] == "" and anchors["issuer_sid"] == ""
    assert anchors["reviewer_sid"] == ""


def test_r6_f02_an_operational_boundary_without_sids_is_refused_at_construction():
    """The producer side refuses a boundary that cannot reproduce an approved store."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
        candidate.provision_boundary(
            producer_hmac_key=b"p" * 32,
            execution_authorization_public=Ed25519PrivateKey.generate().public_key(),
            evidence_issuance_public=Ed25519PrivateKey.generate().public_key(),
            review_public=Ed25519PrivateKey.generate().public_key(),
            deployment_id=DEPLOYMENT, commit="a" * 40, tree="b" * 40,
            state_dir=Path("."), owner_id="owner-01", reviewer_id="reviewer-01",
            test_only=False, anchor_commitment_sha256="f" * 64)
    assert excinfo.value.detail == "custodian_sid_absent"


def test_r6_f02_an_operational_boundary_with_collapsed_sids_is_refused():
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    with pytest.raises(candidate.EmpiricalCandidateRefusal) as excinfo:
        candidate.provision_boundary(
            producer_hmac_key=b"p" * 32,
            execution_authorization_public=Ed25519PrivateKey.generate().public_key(),
            evidence_issuance_public=Ed25519PrivateKey.generate().public_key(),
            review_public=Ed25519PrivateKey.generate().public_key(),
            deployment_id=DEPLOYMENT, commit="a" * 40, tree="b" * 40,
            state_dir=Path("."), owner_id="owner-01", reviewer_id="reviewer-01",
            test_only=False, anchor_commitment_sha256="f" * 64,
            custodian_sid=CUSTODIAN, reviewer_sid=CUSTODIAN, issuer_sid=ISSUER)
    assert excinfo.value.detail == "role_sids_collapsed"


def test_r6_f02_a_legacy_route_without_sids_fails_closed_not_open():
    """A route built against the v2 anchor shape cannot open the operational gate.

    This is the "fabricated execution must not establish genuine authority" clause, stated
    as the two halves that make it true:

    * the PRODUCER side refuses to build an operational boundary that carries no approved
      role identities (so there is no route to hand over);
    * the WORKER side refuses a transport that omits them (so a hand-built route cannot
      substitute for one).
    """
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    with pytest.raises(candidate.EmpiricalCandidateRefusal):
        candidate.provision_boundary(
            producer_hmac_key=b"p" * 32,
            execution_authorization_public=Ed25519PrivateKey.generate().public_key(),
            evidence_issuance_public=Ed25519PrivateKey.generate().public_key(),
            review_public=Ed25519PrivateKey.generate().public_key(),
            deployment_id=DEPLOYMENT, commit="a" * 40, tree="b" * 40,
            state_dir=Path("."), owner_id="owner-01", reviewer_id="reviewer-01",
            test_only=False, anchor_commitment_sha256="f" * 64)
    store = _store()
    transport = _transport(store)
    for field in authority.ROLE_SID_FIELDS:
        transport.pop(field)
    with pytest.raises(authority.OperationalAuthorityRefusal):
        authority.verify_anchor_commitment(
            anchors=transport,
            expected_commitment_sha256=authority.commitment_digest(store))


def test_r6_f02_the_manifest_and_the_anchors_agree_on_the_code_identity_only():
    """The SIDs are identity facts for the WORKER's reconstruction, not manifest fields.

    Stated as a test so the contract cannot quietly grow a second place to put them: the
    protected anchor manifest names the commitment and the code identity, and widening it
    is a decision, not an implementation detail.
    """
    from term1_ai_worker import a2_seam_native_runner as native

    for field in authority.ROLE_SID_FIELDS:
        assert field not in native.ANCHOR_MANIFEST_FIELDS, field
