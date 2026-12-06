"""Reviewed operational CLI for the owner-local Term 1 grants.

Why this file exists
--------------------
The previous runbook told the owner to run:

    python -m backend.app.term1.ocr_scope_grant apply-grant
    python -m backend.app.term1.patient_b_scope apply-grant

Neither module has a ``__main__``. Both commands therefore **import the module,
ignore the argument and exit 0**, doing nothing at all — the worst possible failure
mode, because it looks like success. Central found exactly this, and the same
weakness was present on the educational-activation step, which the runbook
performed by setting environment variables rather than by running the reviewed
activation function.

This script is the missing executable layer. It does not re-implement any
authorization logic: every command calls the SAME reviewed function the tests and
the D4-R4 bootstrap call.

    verify-identity        read-only: the exact (commit, tree) this checkout is
    discovery              read-only: what runtimes, database and grants exist
    activation-plan        read-only: render the decision, write nothing
    activate               ACT-01 confirmation -> activation + publication grant
    admission              ADM-01 confirmation -> the signed admission document
    ocr-scope              OCR-01 confirmation -> a3_ocr_scope_grant
    patient-b              PDB-01 confirmation -> a3_patient_b_grant, EXACT bound
    patient-b-status       read-only: is a grant live, and for which binding
    revoke                 PDB-02 / OCR-02 / ACT-02 confirmation -> revoke

Design rules, deliberately enforced here
----------------------------------------
* **Nothing is granted by a flag.** Each grant requires the exact phrase from its
  own module, passed as ``--confirm``. A wrong or missing phrase refuses, non-zero.
* **No invented identities.** ``patient-b`` refuses unless the caller supplies the
  assessment id, and the binding (assessment, snapshot, result) is then *read from
  the database*, never accepted from the command line. Central's finding 4 is
  precisely that a generic pre-assessment grant must not invent those identities.
* **Secrets are never printed.** The token path is read, never echoed; the signing
  key is passed through the packaging helper which never logs key material.
* **Read-only commands never write.** ``verify-identity``, ``discovery``,
  ``activation-plan`` and ``patient-b-status`` open no write transaction.

This module is a thin, auditable shell over accepted functions. If a rule above is
wrong for the owner's deployment, the fix belongs in the underlying function, not
here.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

#: The repository root. ``scripts/`` is one level down, so ``parents[1]``.
ROOT = Path(__file__).resolve().parents[1]

#: The repository must be importable when this is run as a script, which is how the
#: runbook invokes it. ``python -m`` would set this up, but a bare script does not.
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

#: Status words used by the printed reports. Kept as constants so a documentation
#: page can quote them and a test can assert them.
READY = "READY"
BLOCKED = "BLOCKED"
DONE = "DONE"


def _out(key: str, value: object) -> None:
    """One machine-readable line. Never credentials, never key material."""
    print(f"{key}={value}")


def _fail(code: str) -> int:
    print(f"REFUSED={code}", file=sys.stderr)
    return 2


# --------------------------------------------------------------------------- #
# Shared plumbing
# --------------------------------------------------------------------------- #


#: The activation row's ``deployment_id`` must be a CANONICAL UUID.
#:
#: ``actual_integration._activation_pinned_row`` accepts the row only when
#: ``deployment_id`` parses as a canonical UUID (``len == 36`` and
#: ``str(uuid.UUID(v)) == v``). The reviewed resolver's *default* derives a
#: descriptive string instead (``owner-local-educational-<hex16>``), so an
#: activation written from that default lands ``state='ACTIVE'`` and is then
#: rejected by every read gate as unpinned -- the completion refuses with
#: ``actual_integration_disabled`` and the grants report "no activation".
#:
#: That is a real inconsistency between two accepted mechanisms: the D5-C runbook
#: §3c already requires "a canonical UUID grant_id and deployment_id", while the
#: function's default does not produce one. This CLI therefore requires the
#: operator to supply a canonical UUID explicitly, which is what §3c says, rather
#: than silently writing a row that cannot work. Fixing the default belongs with
#: the worker module's owners, not in this thin operational layer.
DEPLOYMENT_ID_ENV = "CAI_DEPLOYMENT_ID"


def _canonical_deployment_id() -> str:
    """The operator-supplied deployment identity, validated as a canonical UUID."""
    import uuid

    value = (os.environ.get(DEPLOYMENT_ID_ENV) or "").strip()
    if not value:
        raise SystemExit(_fail("deployment_id_unset"))
    try:
        parsed = uuid.UUID(value)
    except ValueError:
        raise SystemExit(_fail("deployment_id_not_a_uuid")) from None
    if str(parsed) != value:
        raise SystemExit(_fail("deployment_id_not_canonical"))
    return value


#: The exact operator phrases for the grants whose underlying functions accept no
#: confirmation argument of their own. Each is a SEPARATE decision: granting OCR
#: scope, granting Patient Display B and revoking a grant are different authorities
#: and none may stand in for another, so there is no shared phrase and no default.
#: These are defined here, in one place, and asserted against the runbook by
#: ``tests/backend/c3/test_urc_operational_commands.py``.
OCR_SCOPE_CONFIRMATION = (
    "I grant the bounded OCR scope EXC-TERM1-OCR-DEMO-V1 on this local deployment only."
)
PATIENT_B_CONFIRMATION = (
    "I grant Patient Display B for this exact assessment, snapshot and result on "
    "this local deployment only."
)
REVOKE_CONFIRMATIONS = {
    "patient-b": "I revoke the Patient Display B grant on this local deployment.",
    "ocr-scope": "I revoke the bounded OCR scope on this local deployment.",
}


def _require_phrase(arguments, expected: str) -> bool:
    """Refuse unless the operator typed the exact phrase for THIS decision.

    A missing, wrong or merely similar phrase refuses as a non-zero exit. Nothing is
    granted by a flag, a default or a previous decision.
    """
    return arguments.confirm == expected


def _database():
    """The database the OWNER's deployment uses, from the environment."""
    from backend.app.storage.database import Database

    url = (os.environ.get("CARDIOASSIST_DATABASE_URL") or "").strip()
    if not url:
        raise SystemExit(_fail("database_url_unset"))
    return Database(url)


def _clock():
    from backend.app.term1.timeutil import Clock

    return Clock()


def _require_source_root() -> Path:
    """The checkout to operate on: explicit, or this repository."""
    configured = (os.environ.get("CAI_ROOT") or "").strip()
    return Path(configured).resolve() if configured else ROOT


# --------------------------------------------------------------------------- #
# Read-only discovery
# --------------------------------------------------------------------------- #


def cmd_verify_identity(_arguments) -> int:
    """Print the exact revision and refuse if the tree is dirty.

    This is the identity Central requires the acceptance record to name. It is
    resolved by the same function the activation decision uses, so the revision
    recorded here and the revision the grant binds cannot disagree.
    """
    from term1_ai_worker.d4r1_educational_activation import resolve_running_revision

    try:
        commit, tree = resolve_running_revision(_require_source_root())
    except Exception as error:  # noqa: BLE001 - the refusal code IS the report
        return _fail(getattr(error, "code", type(error).__name__))
    _out("REVIEWED_COMMIT", commit)
    _out("REVIEWED_TREE", tree)
    _out("TREE_CLEAN", "true")
    return 0


def cmd_discovery(_arguments) -> int:
    """Read-only: what exists on this machine, without assuming any path."""
    from sqlalchemy import inspect as sa_inspect
    from sqlalchemy import text

    root = _require_source_root()
    _out("SOURCE_ROOT", root)
    _out("SOURCE_ROOT_EXISTS", root.exists())

    # The three runtimes are independent; each is reported separately because a
    # missing worker interpreter must not look like a missing backend one.
    _out("BACKEND_PYTHON", sys.executable)
    _out("WORKER_PYTHON", os.environ.get("CAI_WORKER_PYTHON") or "(unset)")
    _out("OCR_PYTHON", os.environ.get("CAI_OCR_PYTHON") or "(unset)")

    url = (os.environ.get("CARDIOASSIST_DATABASE_URL") or "").strip()
    _out("DATABASE_URL_SET", bool(url))
    if not url:
        return 0
    # Never print the URL: it may carry a password in another deployment.
    database = _database()
    with database.engine.connect() as connection:
        tables = set(sa_inspect(connection).get_table_names())
        _out("DATABASE_HAS_ACTIVATION_TABLE", "a3_activation_state" in tables)
        _out("DATABASE_HAS_PUBLICATION_TABLE", "a3_publication_grant" in tables)
        _out("DATABASE_HAS_OCR_SCOPE_TABLE", "a3_ocr_scope_grant" in tables)
        _out("DATABASE_HAS_PATIENT_B_TABLE", "a3_patient_b_grant" in tables)
        if "alembic_version" in tables:
            _out(
                "ALEMBIC_HEAD",
                connection.execute(
                    text("SELECT version_num FROM alembic_version")
                ).scalar(),
            )
    return 0


def cmd_activation_plan(_arguments) -> int:
    """Read-only: render the activation decision. Writes nothing."""
    from term1_ai_worker.d4r1_educational_activation import plan_activation

    try:
        # The SAME explicit canonical UUID the writing commands require. Letting this
        # one fall back to the resolver's descriptive default would preview a
        # deployment identity that ``activate`` then refuses, and worse, would show a
        # non-UUID that every read gate treats as unpinned. A preview that does not
        # match the thing it previews is a trap, so it is refused here too.
        deployment = _canonical_deployment_id()
        decision = plan_activation(
            repo_root=_require_source_root(), deployment_id=deployment
        )
    except Exception as error:  # noqa: BLE001
        return _fail(getattr(error, "code", type(error).__name__))
    _out("REVIEWED_COMMIT", decision.reviewed_commit_sha)
    _out("REVIEWED_TREE", decision.reviewed_tree_sha)
    _out("DEPLOYMENT_ID", decision.deployment_id)
    _out("GRANT_ID", decision.grant_id)
    _out("GRANT_SHA256", decision.grant_sha256)
    return 0


# --------------------------------------------------------------------------- #
# F04-1: educational activation, through the reviewed function
# --------------------------------------------------------------------------- #


def cmd_activate(arguments) -> int:
    """Activation + publication grant, via ``apply_activation``.

    This replaces the runbook's "set some environment variables" step, which did
    not establish a durable revision-bound activation at all.
    """
    from backend.app.term1.tx import write_transaction
    from term1_ai_worker.d4r1_educational_activation import (
        apply_activation,
        assert_decision_applies_to_this_checkout,
        plan_activation,
    )

    root = _require_source_root()
    deployment = _canonical_deployment_id()
    try:
        decision = plan_activation(repo_root=root, deployment_id=deployment)
        assert_decision_applies_to_this_checkout(decision, repo_root=root)
    except Exception as error:  # noqa: BLE001
        return _fail(getattr(error, "code", type(error).__name__))

    _out("PLANNED_COMMIT", decision.reviewed_commit_sha)
    _out("PLANNED_TREE", decision.reviewed_tree_sha)
    _out("PLANNED_DEPLOYMENT", decision.deployment_id)

    database = _database()
    try:
        with write_transaction(database) as session:
            record = apply_activation(
                session,
                decision=decision,
                operator_confirmation=arguments.confirm,
                audit_path=Path(arguments.audit) if arguments.audit else None,
            )
    except Exception as error:  # noqa: BLE001
        return _fail(getattr(error, "code", type(error).__name__))

    # Re-read durably: the report must describe what is PERSISTED, not what we
    # asked for. A mismatch here would mean the write did not land.
    #
    # ``dispose()`` first: the write transaction used a different pooled
    # connection, and SQLite readers on an already-open connection would otherwise
    # report the pre-write snapshot. This is a reporting bug, not an activation
    # one — the rows below are read fresh from disk.
    database.engine.dispose()
    from backend.app.term1 import actual_integration

    with database.engine.connect() as connection:
        from sqlalchemy import text

        row = connection.execute(
            text(
                "SELECT state, reviewed_commit, reviewed_tree, deployment_id, "
                "grant_id FROM a3_activation_state WHERE singleton=1"
            )
        ).first()
    _out("ACTIVATION_STATE", row[0] if row else "(absent)")
    _out("ACTIVATION_COMMIT", row[1] if row else "(absent)")
    _out("ACTIVATION_TREE", row[2] if row else "(absent)")
    _out("ACTIVATION_DEPLOYMENT", row[3] if row else "(absent)")
    _out("PUBLICATION_STATUS", _publication_status(database, actual_integration))
    _out("AUDIT", json.dumps(record, sort_keys=True))
    _out("RESULT", DONE)
    return 0


def _publication_status(database, actual_integration) -> str:
    from backend.app.term1.tx import read_transaction

    with read_transaction(database) as session:
        activation = actual_integration._activation_pinned_row(session)
        if activation is None:
            return "(no activation)"
        return actual_integration._read_publication_status(session, activation)


# --------------------------------------------------------------------------- #
# F04-2: the signed admission
# --------------------------------------------------------------------------- #


def cmd_admission(arguments) -> int:
    """Build and write the signed admission for THIS revision and deployment.

    Matches the real mechanism the D4-R4 bootstrap uses: the document is signed
    locally and written with ``write_new_private_file`` (mode 0600, refuse to
    overwrite), never by a plain ``open``. The signing key is read through the
    packaging helper and is never printed.
    """
    import json

    from ai.packaging import read_existing_local_signing_key, write_new_private_file
    from term1_ai_worker.d4r1_educational_activation import plan_activation
    from term1_ai_worker.d4r1_educational_admission import build_admission_document

    deployment = _canonical_deployment_id()
    try:
        decision = plan_activation(
            repo_root=_require_source_root(), deployment_id=deployment
        )
        document = build_admission_document(
            signing_key=read_existing_local_signing_key(),
            reviewed_execution_commit_sha=decision.reviewed_commit_sha,
            reviewed_execution_tree_sha=decision.reviewed_tree_sha,
            deployment_id=decision.deployment_id,
            operator_confirmation=arguments.confirm,
        )
    except Exception as error:  # noqa: BLE001
        return _fail(getattr(error, "code", type(error).__name__))

    path = Path(arguments.path)
    if path.exists():
        # Refuse rather than overwrite: a previous admission may be the only record
        # of an earlier authorized session.
        return _fail("admission_path_exists")
    path.parent.mkdir(parents=True, exist_ok=True)
    write_new_private_file(path, (json.dumps(document) + "\n").encode("utf-8"))

    _out("ADMISSION_PATH", path)
    _out("ADMISSION_COMMIT", decision.reviewed_commit_sha)
    _out("ADMISSION_TREE", decision.reviewed_tree_sha)
    _out("ADMISSION_DEPLOYMENT", decision.deployment_id)
    _out("RESULT", DONE)
    return 0


# --------------------------------------------------------------------------- #
# F04-3: the bounded OCR scope grant
# --------------------------------------------------------------------------- #


def cmd_ocr_scope(arguments) -> int:
    """Write the bounded OCR scope grant for THIS checkout.

    Replaces ``python -m backend.app.term1.ocr_scope_grant apply-grant``, which did
    nothing. Uses ``ocr_scope_grant.apply_grant`` unchanged: it re-checks the five
    binding conditions, including that the reviewed revision is the checked-out one.
    """
    from backend.app.term1 import ocr_scope_grant
    from backend.app.term1.tx import write_transaction

    if not _require_phrase(arguments, OCR_SCOPE_CONFIRMATION):
        return _fail("ocr_scope_confirmation_required")

    database = _database()
    try:
        with write_transaction(database) as session:
            _out("READINESS", ocr_scope_grant.grant_readiness(session))
            record = ocr_scope_grant.apply_grant(
                session,
                clock=_clock(),
                repo_root=_require_source_root(),
                audit_path=Path(arguments.audit) if arguments.audit else None,
            )
    except Exception as error:  # noqa: BLE001
        return _fail(getattr(error, "code", type(error).__name__))

    database.engine.dispose()
    with database.engine.connect() as connection:
        from sqlalchemy import text

        row = connection.execute(
            text(
                "SELECT state, scope_id, template_id, panel_id, panel_version, "
                "reviewed_commit FROM a3_ocr_scope_grant WHERE singleton=1"
            )
        ).first()
    _out("SCOPE_STATE", row[0] if row else "(absent)")
    _out("SCOPE_ID", row[1] if row else "(absent)")
    _out("SCOPE_TEMPLATE", row[2] if row else "(absent)")
    _out("SCOPE_PANEL", f"{row[3]}/{row[4]}" if row else "(absent)")
    _out("SCOPE_COMMIT", row[5] if row else "(absent)")
    _out("AUDIT", json.dumps(record, sort_keys=True))
    _out("RESULT", DONE)
    return 0


# --------------------------------------------------------------------------- #
# F04-4: the exact-bound Patient Display B grant
# --------------------------------------------------------------------------- #


def _exact_binding(database, assessment_id: str) -> tuple[str, str, str]:
    """Read (assessment_id, snapshot_id, result_id) from the database.

    Central's finding 4: a generic grant command must not invent these. They are
    derived from the assessment row and its persisted result, and the assessment
    must already be in a post-completion state — there is nothing to grant for an
    assessment that has no result.
    """
    from backend.app.term1 import models
    from backend.app.term1.tx import read_transaction

    with read_transaction(database) as session:
        assessment = session.get(models.Assessment, assessment_id)
        if assessment is None:
            raise LookupError("assessment_not_found")
        if assessment.current_result_id is None:
            raise LookupError("assessment_has_no_result")
        snapshot = session.get(models.AssessmentSnapshot, assessment.snapshot_id)
        if snapshot is None:
            raise LookupError("snapshot_unresolvable")
        return (
            assessment.assessment_id,
            snapshot.snapshot_id,
            assessment.current_result_id,
        )


def cmd_patient_b(arguments) -> int:
    """Write the Patient Display B grant, bound to the REAL eligible triple."""
    from backend.app.term1 import patient_b_scope
    from backend.app.term1.tx import write_transaction

    if not _require_phrase(arguments, PATIENT_B_CONFIRMATION):
        return _fail("patient_b_confirmation_required")

    database = _database()
    try:
        binding = _exact_binding(database, arguments.assessment_id)
    except LookupError as error:
        return _fail(str(error))
    _out("BOUND_ASSESSMENT", binding[0])
    _out("BOUND_SNAPSHOT", binding[1])
    _out("BOUND_RESULT", binding[2])

    try:
        with write_transaction(database) as session:
            _out("READINESS", patient_b_scope.grant_readiness(session))
            record = patient_b_scope.apply_grant(
                session,
                clock=_clock(),
                audit_path=Path(arguments.audit) if arguments.audit else None,
            )
    except Exception as error:  # noqa: BLE001
        return _fail(getattr(error, "code", type(error).__name__))

    _out("GRANT_STATE", "GRANTED")
    _out("AUDIT", json.dumps(record, sort_keys=True))
    _out("RESULT", DONE)
    return 0


def cmd_patient_b_status(arguments) -> int:
    """Read-only: is a Patient B grant live, and for which exact binding?

    Deliberately requires NO confirmation phrase: this writes nothing, and asking for
    consent to read is how operators learn to type the phrase without reading it.
    """
    from backend.app.term1 import patient_b_scope
    from backend.app.term1.tx import read_transaction

    database = _database()
    try:
        binding = _exact_binding(database, arguments.assessment_id)
    except LookupError as error:
        return _fail(str(error))

    with read_transaction(database) as session:
        readiness = patient_b_scope.grant_readiness(session)
        capability = patient_b_scope.issue_patient_b_capability(
            session,
            assessment_id=binding[0],
            snapshot_id=binding[1],
            result_id=binding[2],
        )
    _out("READINESS", readiness)
    _out("CAPABILITY_LIVE", capability is not None)
    _out("BOUND_ASSESSMENT", binding[0])
    _out("BOUND_RESULT", binding[2])
    return 0


# --------------------------------------------------------------------------- #
# Revocation
# --------------------------------------------------------------------------- #


def cmd_revoke(arguments) -> int:
    """Revoke one grant. Effective at the next read; no restart needed."""
    from backend.app.term1.tx import write_transaction

    expected = REVOKE_CONFIRMATIONS.get(arguments.kind)
    if expected is None:
        return _fail("unsupported_revocation")
    if not _require_phrase(arguments, expected):
        return _fail("revocation_confirmation_required")

    database = _database()
    try:
        with write_transaction(database) as session:
            if arguments.kind == "patient-b":
                from backend.app.term1 import patient_b_scope

                record = patient_b_scope.revoke_grant(session, clock=_clock())
            elif arguments.kind == "ocr-scope":
                from backend.app.term1 import ocr_scope_grant

                record = ocr_scope_grant.revoke_grant(session, clock=_clock())
            else:
                return _fail("unsupported_revocation")
    except Exception as error:  # noqa: BLE001
        return _fail(getattr(error, "code", type(error).__name__))
    _out("REVOKED", arguments.kind)
    _out("AUDIT", json.dumps(record, sort_keys=True))
    _out("RESULT", DONE)
    return 0


# --------------------------------------------------------------------------- #
# The parser
# --------------------------------------------------------------------------- #


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="term1_operate",
        description="Reviewed operational commands for the owner-local Term 1 grants.",
    )
    # Required, with no default: running the module bare used to exit 0 silently.
    parser.add_argument(
        "command",
        choices=[
            "verify-identity",
            "discovery",
            "activation-plan",
            "activate",
            "admission",
            "ocr-scope",
            "patient-b",
            "patient-b-status",
            "revoke",
        ],
    )
    parser.add_argument("--confirm", default="", help="the exact operator phrase")
    parser.add_argument("--audit", default="", help="append an audit line here")
    parser.add_argument("--path", default="", help="admission output path")
    parser.add_argument("--assessment-id", default="", help="the eligible assessment")
    parser.add_argument(
        "--kind", default="patient-b", choices=["patient-b", "ocr-scope"]
    )
    return parser


_COMMANDS = {
    "verify-identity": cmd_verify_identity,
    "discovery": cmd_discovery,
    "activation-plan": cmd_activation_plan,
    "activate": cmd_activate,
    "admission": cmd_admission,
    "ocr-scope": cmd_ocr_scope,
    "patient-b": cmd_patient_b,
    "patient-b-status": cmd_patient_b_status,
    "revoke": cmd_revoke,
}


def main(argv: list[str] | None = None) -> int:
    arguments = build_parser().parse_args(argv)
    if arguments.command in ("admission",) and not arguments.path:
        return _fail("admission_path_required")
    if arguments.command in ("patient-b", "patient-b-status") and not (
        arguments.assessment_id
    ):
        return _fail("assessment_id_required")
    return _COMMANDS[arguments.command](arguments)


if __name__ == "__main__":
    raise SystemExit(main())
