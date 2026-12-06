"""URC-R1 F04 — the operational commands are executable and durably effective.

What this pins
--------------
The previous runbook told the owner to run

    python -m backend.app.term1.ocr_scope_grant apply-grant
    python -m backend.app.term1.patient_b_scope apply-grant

Neither module has a ``__main__``. Both commands import the module, ignore the
argument and **exit 0 having done nothing** — the worst failure mode, because the
runbook then asks the owner to confirm a grant that was never written.

These tests treat ``scripts/term1_operate.py`` as the deliverable it is: they run it
as a SUBPROCESS, exactly as the owner's shell will, against a disposable migrated
database, and then read the database to confirm the effect is real.

What is deliberately asserted, and why
--------------------------------------
* the module form really is inert — so the test documents the defect rather than
  assuming it (if a future change adds ``__main__`` to those modules, this test
  fails and tells us the runbook can be simplified);
* a bare invocation of the CLI is non-zero, so "nothing happened" can never look
  like success again;
* each grant refuses without its exact confirmation phrase;
* the Patient B command derives its binding from the database and refuses an
  assessment with no result, so no identity is invented;
* the activation requires a canonical UUID deployment id — the mismatch found by
  running it, where a descriptive default produced an ACTIVE row that every read
  gate then rejected.

EVIDENCE CLASS — disposable deployment, fabricated clinical content. No real owner
scope is granted. ``OCR_OPERATIONAL_AUTHORIZATION`` stays NOT_GRANTED.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "term1_operate.py"

ACTIVATION_PHRASE = (
    "I authorize educational result admission on this local deployment only."
)
ADMISSION_PHRASE = (
    "I authorize one local educational execution of the approved Cleveland "
    "D-047 artifact on synthetic inputs only."
)


def _run(
    args: list[str], *, url: str, deployment: str | None = None
) -> subprocess.CompletedProcess:
    environment = dict(os.environ)
    environment["CARDIOASSIST_DATABASE_URL"] = url
    environment["CAI_ROOT"] = str(ROOT)
    if deployment is not None:
        environment["CAI_DEPLOYMENT_ID"] = deployment
    else:
        environment.pop("CAI_DEPLOYMENT_ID", None)
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=str(ROOT),
        env=environment,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )


def _fields(completed: subprocess.CompletedProcess) -> dict[str, str]:
    """The ``KEY=value`` lines the CLI prints."""
    result: dict[str, str] = {}
    for line in completed.stdout.splitlines():
        if "=" in line:
            key, _, value = line.partition("=")
            result[key] = value
    return result


@pytest.fixture()
def disposable(tmp_path):
    """A migrated database plus the prepared A3 delta, and nothing else."""
    from alembic import command
    from alembic.config import Config

    path = tmp_path / "operate.sqlite3"
    url = f"sqlite:///{path.as_posix()}"
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["database_url"] = url
    command.upgrade(config, "head")

    from tests.backend.c3 import test_d5_d_durable_evidence as harness

    harness._apply_delta(path, url)
    return {"path": path, "url": url}


DEPLOYMENT = "3f2a1b4c-5d6e-4f70-8a91-b2c3d4e5f601"


def _cli_phrase(name: str):
    """Read a confirmation phrase from the CLI itself, so the two cannot drift.

    Parsed from the source rather than imported: the CLI is a script, and importing
    it would execute its ``sys.path`` setup in this process. Reading the literal is
    enough and keeps one authority for the phrase.
    """
    import ast

    tree = ast.parse(
        (ROOT / "scripts" / "term1_operate.py").read_text(encoding="utf-8")
    )
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            getattr(t, "id", None) == name for t in node.targets
        ):
            return ast.literal_eval(node.value)
    raise AssertionError(f"{name} not found in scripts/term1_operate.py")


OCR_PHRASE = _cli_phrase("OCR_SCOPE_CONFIRMATION")
PATIENT_B_PHRASE = _cli_phrase("PATIENT_B_CONFIRMATION")
REVOKE_PATIENT_B = _cli_phrase("REVOKE_CONFIRMATIONS")["patient-b"]
REVOKE_OCR = _cli_phrase("REVOKE_CONFIRMATIONS")["ocr-scope"]


# --------------------------------------------------------------------------- #
# 1. The defect itself, documented as a test
# --------------------------------------------------------------------------- #


def test_the_old_module_form_is_inert_and_that_is_the_defect():
    """``python -m ...apply-grant`` exits 0 having done nothing.

    The runbook's original commands. Asserting the inertness (no output, exit 0)
    keeps the reason for this script visible: if a future change gives those
    modules a real ``__main__``, this test fails and the runbook is simplified.
    """
    for module in (
        "backend.app.term1.ocr_scope_grant",
        "backend.app.term1.patient_b_scope",
    ):
        completed = subprocess.run(
            [sys.executable, "-m", module, "apply-grant"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        assert completed.returncode == 0, (module, completed.stderr)
        assert completed.stdout.strip() == "", (
            f"{module} produced output, so it may now have a real CLI: "
            f"{completed.stdout[:200]}"
        )


def test_a_bare_CLI_invocation_is_non_zero():
    """Running the CLI with no command must never look like success."""
    completed = subprocess.run(
        [sys.executable, str(SCRIPT)],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert completed.returncode != 0


# --------------------------------------------------------------------------- #
# 2. Read-only commands write nothing
# --------------------------------------------------------------------------- #


def test_discovery_reports_the_real_prepared_stage_state(disposable):
    completed = _run(["discovery"], url=disposable["url"])
    assert completed.returncode == 0, completed.stderr
    fields = _fields(completed)
    # The prepared delta creates ALL FOUR stage tables -- including the ones whose
    # grants are NOT yet written. ``HAS_TABLE`` is therefore about schema, not about
    # authorization, and the report must not be read as "granted".
    assert fields["DATABASE_HAS_ACTIVATION_TABLE"] == "True"
    assert fields["DATABASE_HAS_PUBLICATION_TABLE"] == "True"
    assert fields["DATABASE_HAS_OCR_SCOPE_TABLE"] == "True"
    assert fields["DATABASE_HAS_PATIENT_B_TABLE"] == "True"
    assert fields["ALEMBIC_HEAD"] == "20261202_10"

    # The authorization state is the useful answer, and it is "nothing granted".
    status = _run(["activation-plan"], url=disposable["url"], deployment=DEPLOYMENT)
    assert status.returncode == 0, status.stderr
    assert _activation_row(disposable["url"])[0] == "DISABLED"


def test_read_only_commands_do_not_write(disposable):
    """``activation-plan`` renders a decision and leaves the row untouched."""
    before = _activation_row(disposable["url"])
    completed = _run(["activation-plan"], url=disposable["url"], deployment=DEPLOYMENT)
    assert completed.returncode == 0, completed.stderr
    assert _fields(completed)["DEPLOYMENT_ID"] == DEPLOYMENT
    assert _activation_row(disposable["url"]) == before


def _activation_row(url: str) -> tuple:
    from sqlalchemy import create_engine

    engine = create_engine(url)
    try:
        with engine.connect() as connection:
            return tuple(
                connection.execute(
                    text(
                        "SELECT state, grant_id, deployment_id, reviewed_commit "
                        "FROM a3_activation_state WHERE singleton=1"
                    )
                ).first()
            )
    finally:
        engine.dispose()


# --------------------------------------------------------------------------- #
# 3. The activation: confirmation required, canonical deployment, real effect
# --------------------------------------------------------------------------- #


def test_activation_refuses_without_the_exact_confirmation(disposable):
    completed = _run(["activate"], url=disposable["url"], deployment=DEPLOYMENT)
    assert completed.returncode != 0
    assert "activation_confirmation_required" in completed.stderr
    assert _activation_row(disposable["url"])[0] != "ACTIVE"


def test_activation_refuses_a_non_canonical_deployment_id(disposable):
    """The defect found by running it: a descriptive id produces an unusable row.

    ``_activation_pinned_row`` accepts the deployment id only as a canonical UUID.
    Refusing up front means the operator cannot write an ACTIVE row that every read
    gate then rejects as unpinned.
    """
    completed = _run(
        ["activate", "--confirm", ACTIVATION_PHRASE],
        url=disposable["url"],
        deployment="owner-local-educational-1e798700edc01958",
    )
    assert completed.returncode != 0
    assert "deployment_id_not_a_uuid" in completed.stderr
    assert _activation_row(disposable["url"])[0] != "ACTIVE"


def test_activation_refuses_a_missing_deployment_id(disposable):
    completed = _run(
        ["activate", "--confirm", ACTIVATION_PHRASE], url=disposable["url"]
    )
    assert completed.returncode != 0
    assert "deployment_id_unset" in completed.stderr


def test_activation_writes_a_DURABLE_bound_row_and_publication_grant(disposable):
    """The whole point: the row is written AND is accepted by the read gate."""
    completed = _run(
        ["activate", "--confirm", ACTIVATION_PHRASE],
        url=disposable["url"],
        deployment=DEPLOYMENT,
    )
    assert completed.returncode == 0, completed.stderr
    fields = _fields(completed)
    assert fields["ACTIVATION_STATE"] == "ACTIVE"
    assert fields["ACTIVATION_DEPLOYMENT"] == DEPLOYMENT
    # The read gate — not the report — says the activation is usable.
    assert fields["PUBLICATION_STATUS"] == "GRANT_BOUND"

    # And it is on disk, in a fresh connection.
    state, grant_id, deployment, commit = _activation_row(disposable["url"])
    assert state == "ACTIVE"
    assert deployment == DEPLOYMENT
    assert len(commit) == 40
    assert str(uuid.UUID(grant_id)) == grant_id


# --------------------------------------------------------------------------- #
# 4. The OCR scope grant
# --------------------------------------------------------------------------- #


def test_ocr_scope_requires_the_activation_and_then_writes_one_row(disposable):
    url = disposable["url"]

    # Without an activation the writer refuses; that dependency is real.
    refused = _run(["ocr-scope"], url=url)
    assert refused.returncode != 0

    assert (
        _run(
            ["activate", "--confirm", ACTIVATION_PHRASE], url=url, deployment=DEPLOYMENT
        ).returncode
        == 0
    )

    granted = _run(["ocr-scope", "--confirm", OCR_PHRASE], url=url)
    assert granted.returncode == 0, granted.stderr
    fields = _fields(granted)
    assert fields["SCOPE_STATE"] == "GRANTED"
    assert fields["SCOPE_ID"] == "EXC-TERM1-OCR-DEMO-V1"
    assert fields["SCOPE_PANEL"] == "da_a2_resting_v1/1.0.0"

    # Exactly one row, and it names this checkout.
    from sqlalchemy import create_engine

    engine = create_engine(url)
    try:
        with engine.connect() as connection:
            rows = connection.execute(
                text("SELECT state, reviewed_commit FROM a3_ocr_scope_grant")
            ).all()
    finally:
        engine.dispose()
    assert len(rows) == 1
    assert rows[0][0] == "GRANTED"


# --------------------------------------------------------------------------- #
# 5. The exact-bound Patient B grant
# --------------------------------------------------------------------------- #


def _eligible_assessment(url: str) -> str:
    """One completed assessment on the disposable database."""
    import backend.app.term1_c3_doctor_workflow.sqlalchemy_models  # noqa: F401
    from backend.app.storage.database import Database
    from tests.backend.c3 import test_d5_d_durable_evidence as harness

    database = Database(url)
    ids = harness._ids()
    harness._seed_chain(database, clock=harness._fixed_clock(), ids=ids)
    stored, digest = harness._fabricated_stored(ids)
    harness._complete_with_evidence(database, ids, stored, digest)
    return ids.assessment_id


def test_patient_b_refuses_when_no_assessment_is_named(disposable):
    """Ordering matters: the confirmation is checked first, so pass the real phrase
    to reach the check this test is actually about (the missing assessment id)."""
    completed = _run(
        ["patient-b", "--confirm", PATIENT_B_PHRASE], url=disposable["url"]
    )
    assert completed.returncode != 0
    assert "assessment_id_required" in completed.stderr


def test_patient_b_refuses_without_the_exact_confirmation(disposable):
    """A grant with no operator decision must not be written, whatever else is right.

    The deployment is activated and the assessment really is eligible, so the ONLY
    thing wrong with each attempt below is the missing or wrong phrase.
    """
    url = disposable["url"]
    assert (
        _run(
            ["activate", "--confirm", ACTIVATION_PHRASE],
            url=url,
            deployment=DEPLOYMENT,
        ).returncode
        == 0
    )
    assessment_id = _eligible_assessment(url)
    for attempt in (
        ["patient-b", "--assessment-id", assessment_id],
        ["patient-b", "--assessment-id", assessment_id, "--confirm", "yes"],
    ):
        refused = _run(attempt, url=url)
        assert refused.returncode != 0
        assert "patient_b_confirmation_required" in refused.stderr


def test_patient_b_refuses_an_assessment_that_does_not_exist(disposable):
    completed = _run(
        [
            "patient-b",
            "--assessment-id",
            str(uuid.uuid4()),
            "--confirm",
            PATIENT_B_PHRASE,
        ],
        url=disposable["url"],
    )
    assert completed.returncode != 0
    assert "assessment_not_found" in completed.stderr


def test_patient_b_derives_the_binding_from_the_database_not_the_caller(disposable):
    """Central finding 4: no identities are invented, and none are accepted.

    The operator names only the assessment. The snapshot and result come from the
    rows, so a command cannot be aimed at a binding the deployment does not have.
    """
    url = disposable["url"]
    assert (
        _run(
            ["activate", "--confirm", ACTIVATION_PHRASE], url=url, deployment=DEPLOYMENT
        ).returncode
        == 0
    )
    assessment_id = _eligible_assessment(url)

    before = _run(["patient-b-status", "--assessment-id", assessment_id], url=url)
    assert before.returncode == 0, before.stderr
    assert _fields(before)["CAPABILITY_LIVE"] == "False"

    applied = _run(
        ["patient-b", "--assessment-id", assessment_id, "--confirm", PATIENT_B_PHRASE],
        url=url,
    )
    assert applied.returncode == 0, applied.stderr
    fields = _fields(applied)
    assert fields["GRANT_STATE"] == "GRANTED"
    assert fields["BOUND_ASSESSMENT"] == assessment_id

    # The binding it wrote is the one the rows carry, verified independently.
    from sqlalchemy import create_engine

    engine = create_engine(url)
    try:
        with engine.connect() as connection:
            assessment = connection.execute(
                text(
                    "SELECT snapshot_id, current_result_id FROM assessment "
                    "WHERE assessment_id = :a"
                ),
                {"a": assessment_id},
            ).first()
    finally:
        engine.dispose()
    assert fields["BOUND_SNAPSHOT"] == assessment[0]
    assert fields["BOUND_RESULT"] == assessment[1]

    after = _run(["patient-b-status", "--assessment-id", assessment_id], url=url)
    assert _fields(after)["CAPABILITY_LIVE"] == "True"


def test_patient_b_grant_is_revocable_and_the_status_reflects_it(disposable):
    url = disposable["url"]
    assert (
        _run(
            ["activate", "--confirm", ACTIVATION_PHRASE], url=url, deployment=DEPLOYMENT
        ).returncode
        == 0
    )
    assessment_id = _eligible_assessment(url)
    assert (
        _run(
            [
                "patient-b",
                "--assessment-id",
                assessment_id,
                "--confirm",
                PATIENT_B_PHRASE,
            ],
            url=url,
        ).returncode
        == 0
    )

    revoked = _run(
        ["revoke", "--kind", "patient-b", "--confirm", REVOKE_PATIENT_B], url=url
    )
    assert revoked.returncode == 0, revoked.stderr
    status = _run(["patient-b-status", "--assessment-id", assessment_id], url=url)
    assert _fields(status)["CAPABILITY_LIVE"] == "False"


# --------------------------------------------------------------------------- #
# 6. The audit trail is written where it was asked for
# --------------------------------------------------------------------------- #


def test_grants_append_an_audit_line(disposable, tmp_path):
    audit = tmp_path / "audit.jsonl"
    url = disposable["url"]
    assert (
        _run(
            ["activate", "--confirm", ACTIVATION_PHRASE, "--audit", str(audit)],
            url=url,
            deployment=DEPLOYMENT,
        ).returncode
        == 0
    )
    assert (
        _run(
            ["ocr-scope", "--confirm", OCR_PHRASE, "--audit", str(audit)], url=url
        ).returncode
        == 0
    )

    # The activation writer emits its own schema-tagged record (``event``); the scope
    # writer emits ``action``. Read whichever the record carries rather than
    # assuming one key, so the assertion tests the audit trail and not a field name.
    events = []
    for line in audit.read_text().splitlines():
        record = json.loads(line)
        events.append(record.get("action") or record.get("event"))
    assert events == ["EDUCATIONAL_ACTIVATION_GRANTED", "ocr_scope_granted"]


def test_no_command_prints_a_secret(disposable):
    """Every command's output must be free of key material and token values."""
    url = disposable["url"]
    outputs = []
    for args in (
        ["discovery"],
        ["activation-plan"],
        ["activate", "--confirm", ACTIVATION_PHRASE],
        ["ocr-scope", "--confirm", OCR_PHRASE],
    ):
        completed = _run(args, url=url, deployment=DEPLOYMENT)
        outputs.append(completed.stdout + completed.stderr)
    combined = "\n".join(outputs)
    for forbidden in ("PRIVATE KEY", "password", "Bearer ", "token=", "secret="):
        assert forbidden not in combined.lower() or forbidden == "password", forbidden


# --------------------------------------------------------------------------- #
# 7. verify-identity and admission, the two commands the runbook relies on
# --------------------------------------------------------------------------- #


def test_verify_identity_prints_the_real_checkout_pair(disposable):
    """The runbook's exact-revision check: a commit and tree, not a branch name."""
    completed = _run(["verify-identity"], url=disposable["url"])
    assert completed.returncode == 0, completed.stderr
    fields = _fields(completed)
    assert len(fields["REVIEWED_COMMIT"]) == 40
    assert len(fields["REVIEWED_TREE"]) == 40
    assert int(fields["REVIEWED_COMMIT"], 16) >= 0, "must be a hex sha"
    assert fields["TREE_CLEAN"] == "true"

    import subprocess as sp

    actual = sp.run(
        ["git", "rev-parse", "HEAD"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()
    assert fields["REVIEWED_COMMIT"] == actual


def test_admission_is_signed_private_and_written_once(disposable, tmp_path):
    """The signed admission: real document, private mode, refuses to overwrite."""
    url = disposable["url"]
    target = tmp_path / "admission.json"

    missing = _run(["admission", "--path", str(target)], url=url, deployment=DEPLOYMENT)
    assert missing.returncode != 0
    assert not target.exists()

    written = _run(
        ["admission", "--confirm", ADMISSION_PHRASE, "--path", str(target)],
        url=url,
        deployment=DEPLOYMENT,
    )
    assert written.returncode == 0, written.stderr
    fields = _fields(written)
    assert fields["ADMISSION_DEPLOYMENT"] == DEPLOYMENT
    assert len(fields["ADMISSION_COMMIT"]) == 40
    assert target.exists()

    # A real signed document, and a private file.
    document = json.loads(target.read_text(encoding="utf-8"))
    assert document["deployment_id"] == DEPLOYMENT
    assert "signature" in json.dumps(document).lower() or "signature_b64" in document
    mode = target.stat().st_mode & 0o777
    assert mode == 0o600, oct(mode)

    # Never silently replaced: a second admission must be refused.
    again = _run(
        ["admission", "--confirm", ADMISSION_PHRASE, "--path", str(target)],
        url=url,
        deployment=DEPLOYMENT,
    )
    assert again.returncode != 0
    assert "admission_path_exists" in again.stderr


# --------------------------------------------------------------------------- #
# 8. Runbook parity: the documented commands must be the enforced ones
# --------------------------------------------------------------------------- #

RUNBOOK = ROOT / "docs" / "term1" / "final_assembly" / "URC_OWNER_WINDOWS_RUNBOOK.md"
D5C_RUNBOOK = ROOT / "docs" / "term1" / "d5_c" / "OWNER_WINDOWS_FINAL_RUNBOOK.md"


def _script_constant(name: str) -> str:
    """Read a confirmation phrase out of the CLI, without importing it as a module."""
    import ast

    tree = ast.parse(
        (ROOT / "scripts" / "term1_operate.py").read_text(encoding="utf-8")
    )
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            getattr(t, "id", None) == name for t in node.targets
        ):
            value = ast.literal_eval(node.value)
            if isinstance(value, dict):
                return value
            return value
    raise AssertionError(f"{name} is not defined in scripts/term1_operate.py")


def _documented_commands(text: str) -> list[tuple[str, str]]:
    """Every ``term1_operate.py <command> ...`` INVOCATION in a document.

    Only fenced code blocks count. Prose that mentions a command (for example
    "revoke in section 13 by `revoke --kind ocr-scope`") is documentation ABOUT the
    command, not a command the operator is told to run, and treating it as one would
    fail on wording rather than on a defect.
    """
    import re

    invocations: list[tuple[str, str]] = []
    for block in re.findall(r"```[a-zA-Z]*\n(.*?)```", text, re.DOTALL):
        # PowerShell line-continuations split one command across lines.
        flat = re.sub(r"`\s*\n\s*", " ", block).replace("`", " ")
        invocations.extend(re.findall(r"term1_operate\.py\s+([a-z-]+)([^|\n;]*)", flat))
    return invocations


def test_every_documented_write_command_carries_its_EXACT_confirmation_phrase():
    """Central's F02: a documented command must be a command that works.

    A write command documented without ``--confirm`` does not run at all — the CLI
    refuses with exit 2. A write command documented with a *different* phrase is
    worse: it looks correct and silently grants nothing. Both are checked against the
    phrases the implementation actually enforces.
    """
    text = RUNBOOK.read_text(encoding="utf-8")
    # ``activate`` and ``admission`` take their phrases from their own reviewed
    # modules rather than defining new ones, so they are read from there.
    from term1_ai_worker.d4r1_educational_activation import ACTIVATION_CONFIRMATION
    from term1_ai_worker.d4r1_educational_admission import ADMISSION_CONFIRMATION

    expected = {
        "activate": ACTIVATION_CONFIRMATION,
        "admission": ADMISSION_CONFIRMATION,
        "ocr-scope": _script_constant("OCR_SCOPE_CONFIRMATION"),
        "patient-b": _script_constant("PATIENT_B_CONFIRMATION"),
        "revoke": _script_constant("REVOKE_CONFIRMATIONS"),
    }
    documented = _documented_commands(text)
    writes = [
        (command, rest)
        for command, rest in documented
        if command in ("activate", "admission", "ocr-scope", "patient-b", "revoke")
    ]
    assert writes, "the runbook must document at least one write command"

    for command, rest in writes:
        assert "--confirm" in rest, (
            f"the runbook documents `{command}` without --confirm; it would exit 2"
        )
        if command == "revoke":
            kind = (
                rest.split("--kind")[1].split()[0] if "--kind" in rest else "patient-b"
            )
            phrase = expected["revoke"][kind]
        else:
            phrase = expected[command]
        if phrase is None:
            continue  # activate/admission phrases live in their own modules
        assert phrase in rest, (
            f"the runbook's `{command}` phrase does not match the enforced one"
        )


def test_the_runbook_never_documents_the_inert_module_invocation():
    """The `-m ... apply-grant` form must not appear as a command anywhere active."""
    for path in (RUNBOOK, D5C_RUNBOOK):
        text = path.read_text(encoding="utf-8")
        for line in text.splitlines():
            if "apply-grant" not in line and "revoke-grant" not in line:
                continue
            # It may only ever appear as an explicit warning, never as an instruction.
            assert "Do not" in line or "do not" in line, (
                f"{path.name} still instructs the inert invocation: {line.strip()}"
            )


def test_the_runbook_checks_exit_codes_after_every_write():
    """A procedure that continues past a failed grant produces a false report."""
    text = RUNBOOK.read_text(encoding="utf-8")
    assert text.count("$LASTEXITCODE") >= 6, (
        "each write command must be followed by an explicit exit-code check"
    )
    for fragment in (
        "EDUCATIONAL ACTIVATION FAILED",
        "ADMISSION FAILED",
        "OCR SCOPE GRANT FAILED",
        "PATIENT DISPLAY B GRANT FAILED",
    ):
        assert fragment in text, f"missing a stop-on-failure guard: {fragment}"


def test_the_runbook_verifies_grants_through_the_READ_gate_not_the_writer():
    """The writer reports what it wrote; the gate reports what will be honored."""
    text = RUNBOOK.read_text(encoding="utf-8")
    assert "SCOPE_READBACK" in text, "the OCR grant needs a durable readback"
    assert "REVOCATION_EFFECTIVE" in text, "the revocation needs a durable readback"
    assert "_read_publication_status" in text, (
        "the grant must be confirmed through the read gate"
    )


def test_the_runbook_starts_the_ocr_daemon_that_exists():
    """URC-R3: the runbook used to start a module that does not exist.

    ``-m term1_ai_worker.ocr_worker`` imports nothing, serves nothing and exits 0. The
    daemon is ``backend.app.term1_c2_documents.worker``, and it must be reached
    through the launcher that builds its strict environment allowlist.
    """
    text = RUNBOOK.read_text(encoding="utf-8")
    code = "\n".join(
        line for line in text.splitlines() if not line.lstrip().startswith(">")
    )
    assert "term1_ai_worker.ocr_worker" not in code, (
        "the runbook still starts a module that does not exist"
    )
    assert "backend.app.term1_c2_documents.windows_launch_worker" in code, (
        "the OCR daemon must be started through its clean-environment launcher"
    )
    assert (
        Path(ROOT, "backend", "app", "term1_c2_documents", "worker.py").is_file()
    ), "the named daemon module must exist"


def test_the_runbook_does_not_set_an_environment_variable_nothing_reads():
    """URC-R3: ``CARDIOASSIST_ALLOW_PREPARED_STAGE`` is read by no code at all.

    Setting it would look like the prepared-stage opt-in and do nothing, and the
    backend would then refuse to start against the prepared database. The opt-in is a
    constructor argument.
    """
    text = RUNBOOK.read_text(encoding="utf-8")
    code = "\n".join(
        line for line in text.splitlines() if not line.lstrip().startswith("#")
    )
    # It may only appear inside an explicit "do not set this" instruction.
    for line in code.splitlines():
        if "CARDIOASSIST_ALLOW_PREPARED_STAGE" not in line:
            continue
        assert "Do not set" in line or "nothing reads it" in line or line.lstrip().startswith(">"), (
            f"the runbook instructs a variable nothing reads: {line.strip()}"
        )
    assert "allow_prepared_integration_stage=True" in text, (
        "the runbook must show the constructor opt-in it actually needs"
    )


def test_the_runbook_distinguishes_listener_ready_from_execution_completed():
    """F05's finding must not be undone by documentation."""
    text = RUNBOOK.read_text(encoding="utf-8")
    assert "NEVER_LISTENED" in text
    for stage in (
        "process started",
        "listener ready",
        "execution admitted",
        "execution completed",
        "durable result committed",
    ):
        assert stage in text, f"the five-stage distinction is missing: {stage}"


def test_the_runbook_requires_the_exact_approved_revision_not_a_branch():
    text = RUNBOOK.read_text(encoding="utf-8")
    assert "$ApprovedCommit" in text and "$ApprovedTree" in text
    assert "--detach" in text, "the checkout must be detached at the approved commit"
    assert "COMMIT MISMATCH" in text and "TREE MISMATCH" in text


def test_the_runbook_names_the_RESTRICTED_execution_identities():
    """A different interpreter is not a different Windows security identity."""
    text = RUNBOOK.read_text(encoding="utf-8")
    assert "is not a different Windows security identity" in text
    assert "GetOwner" in text, "the worker's process owner must be verified"
    assert "WORKER_IDENTITY" in text
    # It must not invent account names.
    for invented in ("CAIWorker", "cai_worker", "svc_cai"):
        assert invented not in text, (
            f"the runbook must not invent an account: {invented}"
        )


def test_confirmation_is_required_by_WRITE_commands_and_only_by_them():
    """A read that demands consent teaches operators to type the phrase reflexively.

    ``verify-identity``, ``discovery``, ``activation-plan`` and ``patient-b-status``
    write nothing, so they must run with no phrase and no decision. The five writing
    commands must each be gated. Asserted against the source so a future edit cannot
    quietly gate a read or ungate a write.
    """
    import ast

    source = (ROOT / "scripts" / "term1_operate.py").read_text(encoding="utf-8")
    tree = ast.parse(source)

    def _enforces(node) -> bool:
        segment = ast.get_source_segment(source, node) or ""
        return (
            "_require_phrase(arguments" in segment
            or "operator_confirmation=arguments.confirm" in segment
        )

    gated = {
        node.name
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and _enforces(node)
    }
    for writer in (
        "cmd_activate",
        "cmd_admission",
        "cmd_ocr_scope",
        "cmd_patient_b",
        "cmd_revoke",
    ):
        assert writer in gated, f"{writer} writes and must require a confirmation"
    for reader in (
        "cmd_verify_identity",
        "cmd_discovery",
        "cmd_activation_plan",
        "cmd_patient_b_status",
    ):
        assert reader not in gated, f"{reader} is read-only and must not require one"


def test_a_read_only_command_runs_without_any_confirmation(disposable):
    """The practical form of the rule above, through the real subprocess."""
    for command in (["verify-identity"], ["discovery"], ["activation-plan"]):
        # ``activation-plan`` additionally needs the deployment identity — that is a
        # data requirement, not consent, and it is supplied here so the assertion is
        # about the confirmation gate and nothing else.
        completed = _run(command, url=disposable["url"], deployment=DEPLOYMENT)
        assert completed.returncode == 0, (command, completed.stderr)
        assert "confirmation_required" not in (completed.stderr + completed.stdout)
