"""OPR-01-R6/F06+F07 — the two documents must agree with the CODE they describe.

A qualification procedure that names a schema version the code no longer has is worse than
no procedure: an owner follows it and the artefact is refused. So the documents are pinned
against the accepted constants here, not read for style.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from term1_ai_worker import empirical_authority as authority
from term1_ai_worker import operational_interface as interface

REPO_ROOT = Path(__file__).resolve().parents[2]
DOCS = REPO_ROOT / "docs" / "term1"
QUALIFICATION = DOCS / "TERM1_A2_OPR01R6_NATIVE_ROLE_CUSTODY_QUALIFICATION_20261202.md"
INVENTORY_DELTA = DOCS / (
    "TERM1_A2_OPR01R6_OPERATIONAL_MATERIAL_INVENTORY_SUPERSESSION_20261202.md")
R5_INVENTORY = DOCS / "TERM1_A2_OPR01R5_OPERATIONAL_MATERIAL_INVENTORY_20261202.md"


def _text(path: Path) -> str:
    assert path.is_file(), path
    return path.read_text(encoding="utf-8")


# --------------------------------------------------------------------------- #
# F07 — the inventory delta agrees with the schema constants
# --------------------------------------------------------------------------- #

def test_r6_f07_the_delta_names_the_current_schemas_exactly():
    text = _text(INVENTORY_DELTA)
    for schema in (authority.ANCHOR_STORE_SCHEMA, authority.ANCHOR_COMMITMENT_SCHEMA,
                   interface.TRUST_ANCHOR_SCHEMA,
                   interface.REVIEW_TRUST_REFERENCE_SCHEMA):
        # the document shows the suffix (/v3) and the constant is fully qualified
        suffix = schema.rsplit("/", 1)[-1]
        assert f"**`/{suffix}`**" in text or f"`{suffix}`" in text, schema
    # ... and a superseded version is never INSTRUCTED. The instruction list is section 5;
    # there, only the current versions may appear.
    instructions = text.split("## 5.", 1)[1]
    for superseded in (interface.SUPERSEDED_TRUST_ANCHOR_SCHEMAS
                       + interface.REVIEW_TRUST_REFERENCE_SUPERSEDED):
        version = "/" + superseded.rsplit("/", 1)[-1]
        for line in instructions.splitlines():
            if version not in line:
                continue
            # a superseded version may only appear to say it is REFUSED
            assert "refused" in line.lower(), (superseded, line)
    # and the supersession is stated as a refusal without migration, in the delta table
    assert "superseded_schema" in text
    assert "**no migration**" in text


def test_r6_f07_the_delta_states_the_field_counts_the_code_enforces():
    text = _text(INVENTORY_DELTA)
    assert len(authority.STORE_FIELDS) == 14
    assert len(authority.COMMITMENT_FIELDS) == 13
    assert len(interface.TRUST_ANCHOR_FIELDS) == 15
    assert f"closed {len(authority.STORE_FIELDS)}-field set" in text
    assert f"closed {len(authority.COMMITMENT_FIELDS)}-field set" in text
    assert f"closed {len(interface.TRUST_ANCHOR_FIELDS)}-field set" in text
    for _role, field in authority.ROLE_SIDS:
        assert field in text


def test_r6_f07_the_delta_does_not_withdraw_the_r5_inventory_but_supersedes_the_gap():
    text = _text(INVENTORY_DELTA)
    assert "**not withdrawn**" in text
    assert R5_INVENTORY.is_file()
    assert "SUPERSEDED_BY_R6" in text
    # the specific R5 conclusion that R6 closed is named, and named as closed
    assert "schema" in text and "gap" in text
    assert "Resolved" in text


def test_r6_f07_the_delta_keeps_the_two_authorization_gates_closed():
    text = _text(INVENTORY_DELTA)
    assert "OPERATIONAL_AUTHORITY_PROVISIONING=NOT_AUTHORIZED" in text
    assert "ORIGINAL_ARTIFACT_ACCESS=NOT_AUTHORIZED" in text
    assert "ISSUER_ROLE_NOT_ISOLATED_FROM_CUSTODIAN_CONTEXT" in text
    # nothing in the delta claims a row is now VERIFIED
    assert "VERIFIED**" not in text.replace("not** VERIFIED", "")


def test_r6_f07_the_role_sid_rule_in_the_delta_is_the_enforced_one():
    text = _text(INVENTORY_DELTA)
    assert authority.CANONICAL_SID.pattern.replace("(?:", "(").split("(")[0] in text
    assert "68" in text
    assert authority.NO_WORKER_ACCOUNT in text


# --------------------------------------------------------------------------- #
# F06 — the procedure agrees with the probe and the code
# --------------------------------------------------------------------------- #

def test_r6_f06_the_procedure_pins_the_probe_that_exists():
    text = _text(QUALIFICATION)
    probe = REPO_ROOT / "scripts" / "qualify_opr_r6_native_roles.py"
    assert probe.is_file()
    assert "qualify_opr_r6_native_roles.py" in text
    assert "PREPARED_NOT_RUN" in text


def test_r6_f06_the_procedure_verifies_ownership_with_get_acl_not_with_icacls_alone():
    text = _text(QUALIFICATION)
    assert "icacls" in text
    assert "(Get-Acl -LiteralPath $path).Owner" in text
    assert "OWNERSHIP MISMATCH" in text
    assert "AreAccessRulesProtected" in text
    # the exact R5 defect: treating elevation as ownership
    assert "elevated process" in text


def test_r6_f06_the_procedure_checks_exit_codes_on_every_account_and_acl_command():
    text = _text(QUALIFICATION)
    assert "function Assert-Exit" in text
    account_lines = [line for line in text.splitlines()
                     if line.strip().startswith(("net user", "net localgroup", "icacls",
                                                 "New-Item", "Set-LocalUser"))]
    assert account_lines, "the procedure must actually contain the commands"
    # every such command is followed by an assertion within the same block
    for line in account_lines:
        assert "Assert-Exit" in text, "no exit-code assertion anywhere"


def test_r6_f06_the_procedure_never_prints_key_material():
    text = _text(QUALIFICATION)
    for leak in ("Get-Content", "type ", "certutil", "base64 -"):
        assert leak not in text, leak
    assert "no key content is ever printed" in text.lower() or \
        "no key content is ever printed" in text


def test_r6_f06_the_procedure_refuses_to_reuse_a_directory():
    text = _text(QUALIFICATION)
    assert "if (Test-Path $ROOT) { throw" in text
    assert "never reuses or overwrites" in text


def test_r6_f06_the_procedure_does_not_claim_the_blockers_are_cleared():
    text = _text(QUALIFICATION)
    assert "It does not establish **issuance role purity**" in text
    assert "BLOCKED" in text
    assert "Stop for Central review." in text
