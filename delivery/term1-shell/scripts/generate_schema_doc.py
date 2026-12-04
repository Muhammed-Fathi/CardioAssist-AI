"""Generate DATABASE_SCHEMA.md from a freshly migrated demo database.

Reads ``var/demo/cardioassist_demo.sqlite3`` (created by ``setup_demo.py``) and
writes the tables, columns, foreign keys, indexes and integrity triggers exactly
as SQLite holds them. Nothing is hand-transcribed, so the document cannot drift
from the migration graph.

    python delivery/term1-shell/scripts/generate_schema_doc.py
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

DELIVERY = Path(__file__).resolve().parents[1]
ROOT = DELIVERY.parents[1]
DATABASE = ROOT / "var" / "demo" / "cardioassist_demo.sqlite3"
OUTPUT = DELIVERY / "DATABASE_SCHEMA.md"

GROUP_NOTES: dict[str, str] = {
    "user_account": "Accounts and roles (admin / doctor / patient). Passwords are PBKDF2 hashes.",
    "session": "Bearer sessions; logout/refresh revoke rather than delete.",
    "login_attempt": "Rate-limit and lockout bookkeeping.",
    "identity_key_check": "Key-material fingerprint rows; a mismatch refuses startup.",
    "admin_bootstrap_record": "One-time bootstrap guard (the CLI/service refuses a second admin).",
    "doctor_profile": "Doctor identity that owns visits, invitations and assignments.",
    "patient_identity": "Blind canonical subject id; the raw identifier is never stored.",
    "patient_profile": "Patient account <-> identity <-> synthetic demo consent.",
    "verified_visit": "Doctor attestation of a prior in-person visit.",
    "patient_invitation": "Single-use invitation; only a hash of the access code is stored.",
    "invitation_attempt": "Invitation creation idempotency/replay bookkeeping.",
    "invitation_redemption": "One row per consumed invitation.",
    "doctor_patient_assignment": "The doctor <-> patient link both parties act on.",
    "consent_record": "Synthetic-demo consent, revocable per patient.",
    "health_profile": "Immutable, versioned da_a2_resting_v1 panel values.",
    "assessment": "Immutable assessment snapshot pointer with review state.",
    "assessment_snapshot": "Frozen panel/profile content referenced by an assessment.",
    "inference_attempt": "Inference attempt lifecycle; no attempt without an assessment.",
    "inference_result": "Result rows. Insert is blocked by tr_result_insert_forbidden.",
    "assessment_review": "Doctor review decisions (append-only).",
    "follow_up_message": "Educational, non-prescriptive doctor follow-ups.",
    "notification_record": "Patient notifications with version CAS.",
    "medical_document": "Uploaded synthetic demo documents and their state.",
    "document_extraction": "OCR/text extraction versions for one document.",
    "extraction_field": "Per-field extracted values awaiting patient confirmation.",
    "extraction_event": "Extraction lifecycle events.",
    "document_acknowledgement": "Doctor acknowledgement of an exactly bound document.",
    "assessment_document": "Binding between an assessment and a document.",
    "document_inflight_operation": "Guards concurrent document operations.",
    "workflow_audit_event": "C3 workflow audit trail.",
    "audit_event": "C1 security/business audit trail.",
    "durable_idempotency": "Durable Idempotency-Key replay store.",
    "a3_activation_state": "Dormant A3 activation scaffold (activation-incapable).",
    "monitoring_observation": "Legacy monitoring observations (unchanged legacy path).",
    "monitoring_metric": "Legacy monitoring metrics.",
}

USER_TABLES = "user tables"


def quote(name: str) -> str:
    return name if name.isidentifier() else f'"{name}"'


def main() -> int:
    if not DATABASE.exists():
        raise SystemExit("var/demo/cardioassist_demo.sqlite3 missing - run setup_demo.py first.")
    connection = sqlite3.connect(DATABASE)
    try:
        head = connection.execute("SELECT version_num FROM alembic_version").fetchone()[0]
        tables = [
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%' AND name != 'alembic_version' ORDER BY name"
            )
        ]
        triggers = [
            (row[0], row[1] or "", row[2] or "")
            for row in connection.execute(
                "SELECT name, tbl_name, sql FROM sqlite_master WHERE type='trigger' ORDER BY name"
            )
        ]
        indexes = [
            (row[0], row[1], row[2] or "")
            for row in connection.execute(
                "SELECT name, tbl_name, sql FROM sqlite_master WHERE type='index' "
                "AND name NOT LIKE 'sqlite_%' ORDER BY tbl_name, name"
            )
        ]

        lines = [
            "# Database schema - Term 1 shell delivery",
            "",
            "Generated from the disposable demo database after `alembic upgrade head` by",
            "`scripts/generate_schema_doc.py`. The document mirrors SQLite, not the ORM,",
            "so it also captures triggers that migrations install.",
            "",
            f"- Migration head: **`{head}`**",
            f"- User tables: **{len(tables)}**",
            f"- Integrity triggers: **{len(triggers)}**",
            f"- Explicit indexes: **{len(indexes)}**",
            "",
            "The frontend team does not write SQL, and no client may assume that these",
            "row shapes are an API. Every client-visible shape is the JSON in",
            "`openapi.json`; this document exists so that a backend developer can reason",
            "about the state machine behind the API.",
            "",
            "```bash",
            "python delivery/term1-shell/scripts/setup_demo.py          # migrate a fresh DB",
            "python delivery/term1-shell/scripts/generate_schema_doc.py # regenerate this file",
            "```",
            "",
            "## Table map",
            "",
            "| Table | Purpose |",
            "| --- | --- |",
        ]
        for table in tables:
            lines.append(f"| `{table}` | {GROUP_NOTES.get(table, '')} |")

        lines += ["", "## Columns", ""]
        for table in tables:
            lines.append(f"### `{table}`")
            lines.append("")
            if GROUP_NOTES.get(table):
                lines.append(GROUP_NOTES[table])
                lines.append("")
            columns = connection.execute(f"PRAGMA table_info({quote(table)})").fetchall()
            lines.append("| Column | Type | Not null | Default | Key |")
            lines.append("| --- | --- | --- | --- | --- |")
            for _cid, name, ctype, notnull, default, primary in columns:
                key = "PK" if primary else ""
                lines.append(
                    f"| `{name}` | {ctype or '(none)'} | {'yes' if notnull else 'no'} | "
                    f"{('`' + str(default) + '`') if default is not None else '-'} | {key} |"
                )
            lines.append("")
            foreign = connection.execute(f"PRAGMA foreign_key_list({quote(table)})").fetchall()
            if foreign:
                lines.append("Foreign keys:")
                lines.append("")
                for row in foreign:
                    lines.append(
                        f"- `{row[3]}` -> `{row[2]}.{row[4]}`"
                        f" (on delete {row[6]}, on update {row[5]})"
                    )
                lines.append("")

        lines += [
            "## Integrity triggers",
            "",
            "Triggers are the enforcement layer: they are why the API can promise that",
            "clinical rows are append-only and why a result row cannot be inserted while",
            "real-model activation is unauthorized.",
            "",
            "| Trigger | Table | Effect (verbatim) |",
            "| --- | --- | --- |",
        ]
        for name, table, sql in triggers:
            effect = " ".join(sql.split()) if sql else "(stored without SQL text)"
            escaped = effect.replace("|", "\\|")
            lines.append(f"| `{name}` | `{table}` | `{escaped}` |")

        lines += [
            "",
            "### `tr_result_insert_forbidden` - the AI barrier",
            "",
            "This delivery keeps the barrier exactly as migrated: an unconditional",
            "`BEFORE INSERT` trigger that aborts any `inference_result` insert. Real-model",
            "activation is a separate track; nothing in this package disables, replaces or",
            "conditions it. Consequence for client teams: no assessment can reach",
            "`INFERENCE_SUCCEEDED`/`PENDING_REVIEW` here, so review, follow-up and",
            "notification-read transitions are unreachable without the real-model track.",
            "",
            "## Indexes",
            "",
            "| Index | Table | Definition |",
            "| --- | --- | --- |",
        ]
        for name, table, sql in indexes:
            definition = " ".join(sql.split()) if sql else "(implicit, from a UNIQUE constraint)"
            escaped = definition.replace("|", "\\|")
            lines.append(f"| `{name}` | `{table}` | {escaped} |")

        lines += [
            "",
            "## Client-relevant invariants",
            "",
            "- `health_profile` is immutable per version: a `PATCH` supersedes it with a new",
            "  `version_number`; nothing is edited in place.",
            "- `assessment` rows are effectively append-only (pointer triggers, no delete).",
            "- `assessment_review` and `follow_up_message` are append-only.",
            "- `patient_identity.canonical_subject_id` is keyed HMAC output; the raw",
            "  synthetic identifier is never stored.",
            "- `patient_invitation` stores only a hash of the access code, which is why the",
            "  code is shown exactly once at issuance.",
            "- `durable_idempotency` is what makes `Idempotency-Key` replay safe.",
            "",
        ]
        OUTPUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"wrote {OUTPUT.name}: {len(tables)} tables, {len(triggers)} triggers, {len(indexes)} indexes, head {head}")
    finally:
        connection.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
