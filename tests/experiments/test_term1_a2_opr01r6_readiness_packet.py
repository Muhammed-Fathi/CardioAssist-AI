"""OPR-01-R6 — the packet's numbers must be numbers the tree can produce.

Every figure the R6 packet states is either pinned to a constant here or re-derived from the
artifacts it names. A packet whose "3 / 11 / 0 / 1" no longer matches the JSON beside it is
a packet that will be believed after it has stopped being true.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import pytest

from term1_ai_worker import empirical_authority as authority
from term1_ai_worker import operational_interface as interface

REPO_ROOT = Path(__file__).resolve().parents[2]
DOCS = REPO_ROOT / "docs" / "term1"
PACKET = DOCS / "TERM1_A2_OPR01R6_NATIVE_ROLE_CUSTODY_READINESS_20261202.md"
CAMPAIGN = DOCS / "TERM1_A2_OPR01R6_CAMPAIGN_PORTABLE_20261202.json"
HANDOFF = DOCS / "TERM1_A2_OPR01R6_HANDOFF_EVIDENCE_20261202.json"


def _packet() -> str:
    assert PACKET.is_file()
    return PACKET.read_text(encoding="utf-8")


# --------------------------------------------------------------------------- #
# The artifacts exist and their recorded digests are the digests
# --------------------------------------------------------------------------- #

def test_r6_the_campaign_artifact_matches_the_packet_digest():
    payload = CAMPAIGN.read_bytes()
    digest = hashlib.sha256(payload).hexdigest().upper()
    assert len(payload) == 15153
    assert digest.startswith("5A473200")
    assert digest.endswith("A8057")
    assert f"`{digest[:8]}…{digest[-5:]}`" in _packet()


def test_r6_the_campaign_artifact_states_the_counts_the_packet_quotes():
    report = json.loads(CAMPAIGN.read_text(encoding="utf-8"))
    counts = report["classifications"]
    assert counts == {"EXECUTED_PASS": 3, "EXECUTED_REFUSAL": 11,
                      "REQUIRES_NATIVE_WINDOWS": 1}
    assert "**3 / 11 / 0 / 1**" in _packet()
    # the campaign is NOT claimed as fully passed, and the packet must not claim it either
    assert report["fully_passed"] is False
    assert report["terminal_state"]["ledger_decision"] == "COMMITTED"
    assert "not green and is not described as green" in _packet()


def test_r6_the_handoff_artifact_states_the_processes_the_packet_quotes():
    outcome = json.loads(HANDOFF.read_text(encoding="utf-8"))
    assert outcome["checkpoint"] == "OPR_01_R6"
    assert outcome["distinct_processes"] == 3
    assert outcome["real_a2"] == "NOT_RUN"
    assert outcome["artifact_bytes_read"] is False
    reviewer = outcome["reviewer"]
    assert reviewer["boundary_installed"] is False
    assert reviewer["operational_mac_key_obtained"] is False
    assert reviewer["producer_hmac_key_absent"] is True
    record = reviewer["report"]["record_digest"]
    assert record.startswith("4c430ea4") and record.endswith("cc3b")
    assert "3 distinct processes" in _packet()


# --------------------------------------------------------------------------- #
# The schema block the packet prints is the schema the code enforces
# --------------------------------------------------------------------------- #

def test_r6_the_packet_schema_table_matches_the_constants():
    text = _packet()
    assert authority.ANCHOR_STORE_SCHEMA.endswith("/v3")
    assert authority.ANCHOR_COMMITMENT_SCHEMA.endswith("/v3")
    assert interface.TRUST_ANCHOR_SCHEMA.endswith("/v2")
    assert interface.REVIEW_TRUST_REFERENCE_SCHEMA.endswith("/v2")
    for schema in (authority.ANCHOR_STORE_SCHEMA, authority.ANCHOR_COMMITMENT_SCHEMA,
                   interface.TRUST_ANCHOR_SCHEMA):
        version = schema.rsplit("/", 1)[-1]
        assert f"/{version}" in text
    # the field counts in the packet are the tuple lengths
    assert f"**{len(authority.STORE_FIELDS)}**" in text
    assert f"**{len(authority.COMMITMENT_FIELDS)}**" in text
    assert f"**{len(interface.TRUST_ANCHOR_FIELDS)}**" in text


def test_r6_the_packet_does_not_claim_a_migration_exists():
    text = _packet()
    assert "**There is no migration**" in text
    assert "refused **by name**" in text
    assert "superseded_schema" in text
    # and no code path upgrades a superseded document
    assert not hasattr(authority, "migrate_anchor_store")
    assert not hasattr(interface, "migrate_trust_anchor")


def test_r6_the_packet_keeps_the_issuance_blocker_visible():
    text = _packet()
    assert "ISSUER_ROLE_NOT_ISOLATED_FROM_CUSTODIAN_CONTEXT" in text
    assert "PRODUCER_KEY_IN_THIS_PROCESS" in text
    assert "**`IMPOSSIBLE`**" in text
    assert "could not fix and does not claim to" in text


def test_r6_the_packet_keeps_the_native_qualification_unrun():
    text = _packet()
    assert "OWNER_NATIVE_QUALIFICATION` | `PREPARED_NOT_RUN" in text
    assert "blocked_by=native_host_required" in text
    assert "No account was created" in text


def test_r6_the_packet_keeps_every_authorization_gate_closed():
    text = _packet()
    for gate in ("REAL_A2", "OPERATIONAL_AUTHORITY_PROVISIONING",
                 "ORIGINAL_ARTIFACT_ACCESS", "ORIGINAL_ARTIFACT_EXECUTION",
                 "GENUINE_EVIDENCE_ISSUANCE"):
        assert f"`{gate}`" in text, gate
    assert text.count("`NOT_AUTHORIZED`") >= 4
    for lane in ("A3", "B", "C3", "MERGE"):
        assert f"`{lane}`" in text
    assert text.count("`HOLD`") >= 4


def test_r6_the_packet_states_the_commit_accounting_it_can_be_checked_against():
    text = _packet()
    match = re.search(r"`git rev-list --count bb807ff\.\.HEAD` = \*\*(\d+)\*\*", text)
    assert match, "the packet must state a checkable count"
    assert int(match.group(1)) >= 12
    assert "no rewrite" in text
    assert "**0**" in text                      # zero merges


def test_r6_the_packet_names_the_object_matrix_and_its_one_non_claim():
    text = _packet()
    for object_class in ("anchor_store", "anchor_commitment", "trust_anchor_approval",
                         "reviewer_key", "issuance_key", "producer_hmac_key", "session",
                         "review_package", "review_trust_reference"):
        assert object_class in text, object_class
    assert "NOT this ACL policy" in text


def test_r6_the_packet_does_not_relabel_the_preserved_lineage():
    text = _packet()
    for preserved in ("981fbf98", "1e5ada7e", "c6a6bdee"):
        assert preserved in text
    assert "`PRESERVED_15_OF_15`" in text
    assert "3f14152" in text
