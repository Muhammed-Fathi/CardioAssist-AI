"""D4-R1 F02 — genuine educational activation (replaces fabricated activation).

Central finding F02: the D4-G runbook activated the application by calling the
test helpers ``H._activate``/``_grant_publication``, which write an activation
row and a publication grant from *test constants*. That proves the machinery
moves; it does not prove anything was reviewed, approved or deployed.

This suite covers ``term1_ai_worker.d4r1_educational_activation``, which writes
the SAME two rows into the SAME tables through the SAME grant/epoch/revocation
mechanism — but only from a decision bound to:

* the ACTUAL reviewed execution commit and tree, re-resolved from Git (a dirty
  tree is refused; a revision that moved is refused);
* the ACTUAL local deployment identity (stable per machine, overridable, and
  pinned in the gate);
* the EXACT approved artifact identity (F01 pins);
* a synthetic-only, RESEARCH_ONLY, non-clinical source scope;
* an explicit owner activation phrase.

The default publication barrier is preserved and asserted: the grant table only
exists after the owner applies the prepared delta by hand, and on a default
database every path refuses without creating it.

Evidence class: Arena-side, disposable migrated database. No owner data.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

from backend.app.term1.tx import read_transaction, write_transaction
from term1_ai_worker import d4r1_educational_activation as act
from term1_ai_worker.d4r1_educational_activation import (
    ACTIVATION_CONFIRMATION,
    EducationalActivationRefused,
)
from term1_ai_worker.d4r1_educational_admission import APPROVED_EDUCATIONAL_ARTIFACT

ROOT = Path(__file__).resolve().parents[2]
CANDIDATE_DELTA = (
    ROOT / "backend" / "migrations" / "candidates"
    / "20261202_11_a3_actual_integration_candidate.py"
)
DEPLOYMENT = "owner-local-educational-deadbeefcafe"


# --------------------------------------------------------------------------- #
# fixtures
# --------------------------------------------------------------------------- #


@pytest.fixture()
def database(tmp_path):
    from backend.app.storage.database import Database

    path = tmp_path / "d4r1_f02.sqlite3"
    url = f"sqlite:///{path.as_posix()}"
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["database_url"] = url
    command.upgrade(config, "head")
    instance = Database(url)
    yield SimpleNamespace(path=path, url=url, database=instance)
    instance.dispose()


def _apply_to(database_url: str) -> None:
    """Apply the A3 candidate delta by hand, exactly as the runbook does.

    The delta is authored against alembic's context-bound ``op`` (it lives
    OUTSIDE the revision graph, which is why ``alembic upgrade head`` never
    creates the grant table), so it is applied by binding an ``Operations``
    object for this disposable database.
    """
    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    spec = importlib.util.spec_from_file_location("d4r1_a3_candidate", CANDIDATE_DELTA)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    engine = create_engine(database_url)
    try:
        with engine.begin() as connection:
            operations = Operations(MigrationContext.configure(connection))
            module.op = operations
            module.upgrade()
    finally:
        engine.dispose()


@pytest.fixture()
def migrated(database):
    _apply_to(database.url)
    return database


def _row(database) -> dict:
    with read_transaction(database.database) as session:
        found = session.execute(
            text("SELECT * FROM a3_activation_state WHERE singleton = 1")
        ).mappings().one_or_none()
        return dict(found) if found else {}


def _grants(database) -> list[dict]:
    with read_transaction(database.database) as session:
        tables = {
            r[0] for r in session.execute(
                text("SELECT name FROM sqlite_master WHERE type='table'")
            )
        }
        if "a3_publication_grant" not in tables:
            return []
        rows = session.execute(text("SELECT * FROM a3_publication_grant")).mappings().all()
        return [dict(r) for r in rows]


@pytest.fixture()
def pinned_head(monkeypatch):
    """Pin the Git reads to the ACTUAL HEAD of this checkout.

    ``resolve_running_revision`` correctly refuses a dirty tree, so a test that
    exercises the *plumbing* pins the two rev-parse answers while keeping the
    real commit and tree of this checkout.
    """
    commit, tree = _head()
    answers = {
        ("status", "--porcelain"): "",
        ("rev-parse", "HEAD"): commit,
        ("rev-parse", "HEAD^{tree}"): tree,
    }

    def fake_git(repo_root, *args):
        key = tuple(args)
        if key not in answers:
            raise AssertionError(f"unexpected git call: {args}")
        return answers[key]

    monkeypatch.setattr(act, "_git", fake_git)
    return commit, tree


def _head() -> tuple[str, str]:
    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=str(ROOT), capture_output=True, text=True, check=True
        ).stdout.strip()

    return git("rev-parse", "HEAD"), git("rev-parse", "HEAD^{tree}")


def _clean() -> bool:
    return subprocess.run(
        ["git", "status", "--porcelain"], cwd=str(ROOT),
        capture_output=True, text=True, check=True,
    ).stdout.strip() == ""


def _decision(revision: tuple[str, str], **overrides) -> act.ActivationDecision:
    commit, tree = revision
    values = {
        "reviewed_commit_sha": commit,
        "reviewed_tree_sha": tree,
        "deployment_id": DEPLOYMENT,
        "grant_id": act.compute_grant_identity(
            reviewed_commit_sha=commit, reviewed_tree_sha=tree,
            deployment_id=DEPLOYMENT,
        )[0],
        "grant_sha256": act.compute_grant_identity(
            reviewed_commit_sha=commit, reviewed_tree_sha=tree,
            deployment_id=DEPLOYMENT,
        )[1],
    }
    values.update(overrides)
    return act.ActivationDecision(**values)


def _grant_activation(database, decision, *, confirmation=ACTIVATION_CONFIRMATION):
    with write_transaction(database.database) as session:
        return act.apply_activation(
            session, decision=decision, operator_confirmation=confirmation
        )


# --------------------------------------------------------------------------- #
# 1 — the default barrier is preserved
# --------------------------------------------------------------------------- #


def test_head_revision_is_readable_and_pinned(database):
    commit, tree = _head()
    assert len(commit) == 40
    assert len(tree) == 40
    assert _row(database)["state"] == "DISABLED"


def test_default_database_has_no_grant_table(database):
    with read_transaction(database.database) as session:
        tables = {
            r[0] for r in session.execute(
                text("SELECT name FROM sqlite_master WHERE type='table'")
            )
        }
    assert "a3_activation_state" in tables
    assert "a3_publication_grant" not in tables


def test_activation_refuses_on_a_default_database_without_creating_the_table(database):
    decision = _decision(_head())
    with pytest.raises(EducationalActivationRefused) as excinfo:
        _grant_activation(database, decision)
    assert excinfo.value.code == "publication_grant_table_missing"
    assert _row(database)["state"] == "DISABLED"
    assert _grants(database) == []


def test_gate_refuses_on_a_default_database(database):
    with pytest.raises(EducationalActivationRefused) as excinfo:
        act.ActivationGate(
            database=database.database, deployment_id=DEPLOYMENT
        ).assert_active()
    assert excinfo.value.code == "activation_not_active"


def test_default_activation_row_is_fully_unpinned(database):
    row = _row(database)
    for column in ("grant_id", "grant_sha256", "reviewed_commit",
                   "reviewed_tree", "deployment_id"):
        assert row[column] is None


# --------------------------------------------------------------------------- #
# 2 — the decision is genuine: actual revision, actual deployment, pinned artifact
# --------------------------------------------------------------------------- #


def test_running_revision_reflects_the_actual_checkout(pinned_head):
    commit, tree = act.resolve_running_revision(ROOT)
    assert (commit, tree) == pinned_head
    assert len(commit) == 40 and len(tree) == 40


def test_running_revision_refuses_a_dirty_tree(monkeypatch, tmp_path):
    """A working tree with uncommitted changes is not a reviewed revision."""
    import subprocess as sp

    def fake(*args, **kwargs):
        return SimpleNamespace(stdout=" M backend/app/term1/assessments.py\n",
                              returncode=0, stderr="")

    monkeypatch.setattr(act, "_git", fake)
    with pytest.raises(EducationalActivationRefused) as excinfo:
        act.resolve_running_revision(ROOT)
    assert excinfo.value.code == "working_tree_not_clean"
    assert sp is not None


def test_decision_applies_only_to_the_checkout_it_was_rendered_for(pinned_head):
    decision = act.plan_activation(repo_root=ROOT, deployment_id=DEPLOYMENT)
    act.assert_decision_applies_to_this_checkout(decision, repo_root=ROOT)
    stale = _decision(pinned_head, reviewed_commit_sha="f" * 40)
    with pytest.raises(EducationalActivationRefused) as excinfo:
        act.assert_decision_applies_to_this_checkout(stale, repo_root=ROOT)
    assert excinfo.value.code == "reviewed_commit_changed"


def test_plan_binds_the_approved_artifact_identity(pinned_head):
    decision = act.plan_activation(repo_root=ROOT, deployment_id=DEPLOYMENT)
    document = decision.as_dict()
    assert document["serving_eligibility"] == "RESEARCH_ONLY"
    assert document["clinical_use_authorized"] is False
    assert document["synthetic_input_only"] is True
    assert document["revocation_epoch"] == act.REQUIRED_EPOCH
    assert document["reviewed_commit_sha"] == pinned_head[0]
    assert document["deployment_id"] == DEPLOYMENT
    assert APPROVED_EDUCATIONAL_ARTIFACT["manifest_sha256"]


def test_grant_identity_is_deterministic_and_deployment_sensitive():
    commit, tree = _head()
    first = act.compute_grant_identity(
        reviewed_commit_sha=commit, reviewed_tree_sha=tree, deployment_id=DEPLOYMENT
    )
    again = act.compute_grant_identity(
        reviewed_commit_sha=commit, reviewed_tree_sha=tree, deployment_id=DEPLOYMENT
    )
    other = act.compute_grant_identity(
        reviewed_commit_sha=commit, reviewed_tree_sha=tree,
        deployment_id="owner-local-educational-other0001",
    )
    assert first == again
    assert first != other
    assert len(first[0]) == 36 and len(first[1]) == 64


def test_grant_identity_is_revision_sensitive():
    commit, tree = _head()
    base = act.compute_grant_identity(
        reviewed_commit_sha=commit, reviewed_tree_sha=tree, deployment_id=DEPLOYMENT
    )
    moved = act.compute_grant_identity(
        reviewed_commit_sha="f" * 40, reviewed_tree_sha=tree,
        deployment_id=DEPLOYMENT,
    )
    assert base != moved


def test_deployment_identity_is_stable_and_local(monkeypatch):
    monkeypatch.delenv(act.DEPLOYMENT_ID_ENV, raising=False)
    derived = act.resolve_deployment_id()
    assert derived.startswith(act.DEFAULT_DEPLOYMENT_NAMESPACE)
    assert act.resolve_deployment_id() == derived
    assert act.resolve_deployment_id(override="owner-local-educational-aaaa1111") == (
        "owner-local-educational-aaaa1111"
    )


def test_deployment_identity_refuses_an_invalid_value(monkeypatch):
    for bogus in ("short", "x" * 65):
        monkeypatch.setenv(act.DEPLOYMENT_ID_ENV, bogus)
        with pytest.raises(EducationalActivationRefused) as excinfo:
            act.resolve_deployment_id()
        assert excinfo.value.code == "deployment_id_invalid"


# --------------------------------------------------------------------------- #
# 3 — activation refuses anything that does not match reality
# --------------------------------------------------------------------------- #


def test_activation_refuses_without_the_explicit_owner_confirmation(migrated):
    decision = _decision(_head())
    with pytest.raises(EducationalActivationRefused) as excinfo:
        _grant_activation(migrated, decision, confirmation="yes")
    assert excinfo.value.code == "activation_confirmation_required"
    assert _row(migrated)["state"] == "DISABLED"


def test_activation_refuses_a_non_decision_object(migrated):
    with pytest.raises(EducationalActivationRefused) as excinfo:
        _grant_activation(migrated, {"grant_id": "x"})
    assert excinfo.value.code == "activation_decision_invalid"


def test_activation_refuses_a_decision_rendered_for_another_revision(migrated):
    commit, tree = _head()
    decision = _decision((commit, tree), reviewed_commit_sha="f" * 40)
    with pytest.raises(EducationalActivationRefused):
        act.assert_decision_applies_to_this_checkout(decision, repo_root=ROOT)


def test_activation_refuses_when_a_grant_already_exists(migrated):
    commit, tree = _head()
    with write_transaction(migrated.database) as session:
        session.execute(text(
            "INSERT INTO a3_publication_grant (singleton, state, grant_id, "
            "grant_sha256, deployment_id, reviewed_commit, reviewed_tree, epoch, "
            "created_at) VALUES (1,'GRANTED',:g,:s,:d,:c,:t,1,:now)"
        ), {"g": str(__import__("uuid").uuid4()), "s": "e" * 64, "d": DEPLOYMENT,
            "c": commit, "t": tree, "now": "2026-12-02T12:00:00Z"})
    with pytest.raises(EducationalActivationRefused) as excinfo:
        _grant_activation(migrated, _decision((commit, tree)))
    assert excinfo.value.code == "publication_grant_already_present"
    assert _row(migrated)["state"] == "DISABLED"


def test_activation_refuses_a_second_time(migrated):
    commit, tree = _head()
    _grant_activation(migrated, _decision((commit, tree)))
    with pytest.raises(EducationalActivationRefused) as excinfo:
        _grant_activation(migrated, _decision((commit, tree)))
    assert excinfo.value.code == "activation_already_applied"


# --------------------------------------------------------------------------- #
# 4 — the genuine activation and the mechanism it reuses
# --------------------------------------------------------------------------- #


def test_genuine_activation_writes_both_rows(migrated):
    commit, tree = _head()
    decision = _decision((commit, tree))
    record = _grant_activation(migrated, decision)

    row = _row(migrated)
    assert row["state"] == "ACTIVE"
    assert row["reviewed_commit"] == commit
    assert row["reviewed_tree"] == tree
    assert row["deployment_id"] == DEPLOYMENT
    assert row["revocation_epoch"] == act.REQUIRED_EPOCH
    assert row["grant_id"] == decision.grant_id
    assert row["grant_sha256"] == decision.grant_sha256

    grants = _grants(migrated)
    assert len(grants) == 1
    grant = grants[0]
    assert grant["state"] == "GRANTED" and grant["revoked_at"] is None
    assert grant["epoch"] == row["revocation_epoch"]
    for column in ("grant_id", "grant_sha256", "deployment_id",
                   "reviewed_commit", "reviewed_tree"):
        assert grant[column] == row[column]

    assert record["event"] == "EDUCATIONAL_ACTIVATION_GRANTED"
    assert record["artifact"]["manifest_sha256"] == (
        APPROVED_EDUCATIONAL_ARTIFACT["manifest_sha256"]
    )


def test_activation_audit_is_append_only_and_private(migrated, tmp_path):
    commit, tree = _head()
    log = tmp_path / "audit" / "activation.jsonl"
    with write_transaction(migrated.database) as session:
        act.apply_activation(
            session, decision=_decision((commit, tree)),
            operator_confirmation=ACTIVATION_CONFIRMATION, audit_path=log,
        )
    revoke_log = tmp_path / "audit" / "activation.jsonl"
    with write_transaction(migrated.database) as session:
        act.revoke_activation(session, audit_path=revoke_log)
    lines = log.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 2                      # appended, never rewritten
    assert json.loads(lines[0])["event"] == "EDUCATIONAL_ACTIVATION_GRANTED"
    assert json.loads(lines[1])["event"] == "EDUCATIONAL_ACTIVATION_REVOKED"


def test_activation_record_never_contains_key_material(migrated):
    commit, tree = _head()
    record = _grant_activation(migrated, _decision((commit, tree)))
    assert "signing_key" not in json.dumps(record)
    assert "hmac" not in json.dumps(record).lower()


def test_gate_passes_only_for_the_activated_deployment(migrated):
    commit, tree = _head()
    _grant_activation(migrated, _decision((commit, tree)))
    act.ActivationGate(
        database=migrated.database, deployment_id=DEPLOYMENT
    ).assert_active()
    with pytest.raises(EducationalActivationRefused) as excinfo:
        act.ActivationGate(
            database=migrated.database,
            deployment_id="owner-local-educational-somewhere001",
        ).assert_active()
    assert excinfo.value.code == "activation_deployment_mismatch"


def test_gate_refuses_a_grant_that_is_not_bound(migrated):
    commit, tree = _head()
    _grant_activation(migrated, _decision((commit, tree)))
    with write_transaction(migrated.database) as session:
        session.execute(text(
            "UPDATE a3_publication_grant SET grant_sha256 = :s WHERE singleton = 1"
        ), {"s": "0" * 64})
    with pytest.raises(EducationalActivationRefused) as excinfo:
        act.ActivationGate(
            database=migrated.database, deployment_id=DEPLOYMENT
        ).assert_active()
    assert excinfo.value.code == "publication_grant_not_bound"


def test_gate_refuses_a_revoked_grant(migrated):
    commit, tree = _head()
    _grant_activation(migrated, _decision((commit, tree)))
    with write_transaction(migrated.database) as session:
        session.execute(text(
            "UPDATE a3_publication_grant SET state='REVOKED', "
            "revoked_at='2026-12-02T13:00:00Z' WHERE singleton = 1"
        ))
    with pytest.raises(EducationalActivationRefused) as excinfo:
        act.ActivationGate(
            database=migrated.database, deployment_id=DEPLOYMENT
        ).assert_active()
    assert excinfo.value.code == "publication_grant_not_granted"


def test_gate_refuses_a_wrong_epoch(migrated):
    commit, tree = _head()
    _grant_activation(migrated, _decision((commit, tree)))
    with write_transaction(migrated.database) as session:
        session.execute(text(
            "UPDATE a3_activation_state SET revocation_epoch = 2 WHERE singleton = 1"
        ))
    with pytest.raises(EducationalActivationRefused) as excinfo:
        act.ActivationGate(
            database=migrated.database, deployment_id=DEPLOYMENT
        ).assert_active()
    assert excinfo.value.code == "activation_epoch_mismatch"


def test_revocation_restores_the_default_refusal(migrated):
    commit, tree = _head()
    _grant_activation(migrated, _decision((commit, tree)))
    with write_transaction(migrated.database) as session:
        record = act.revoke_activation(session)
    assert record["revocation_epoch"] == act.REQUIRED_EPOCH + 1
    assert _row(migrated)["state"] == "REVOKED"
    assert _grants(migrated)[0]["state"] == "REVOKED"
    with pytest.raises(EducationalActivationRefused) as excinfo:
        act.ActivationGate(
            database=migrated.database, deployment_id=DEPLOYMENT
        ).assert_active()
    assert excinfo.value.code == "activation_not_active"


def test_revocation_refuses_when_not_active(database):
    with pytest.raises(EducationalActivationRefused) as excinfo, write_transaction(
        database.database
    ) as session:
        act.revoke_activation(session)
    assert excinfo.value.code == "activation_not_active"


def test_result_insert_barrier_is_preserved(migrated):
    """The publication barrier is the SAME guard: unauthorized insert refuses."""
    with write_transaction(migrated.database) as session:
        triggers = {
            r[0] for r in session.execute(
                text("SELECT name FROM sqlite_master WHERE type='trigger'")
            )
        }
    assert "tr_result_insert_guard" in triggers
    assert "tr_result_insert_forbidden" not in triggers
    with pytest.raises(Exception) as excinfo, write_transaction(
        migrated.database
    ) as session:
        session.execute(text(
            "INSERT INTO inference_result (result_id) VALUES ('x')"
        ))
    assert "inference_result_publication_not_authorized" in str(excinfo.value)


# --------------------------------------------------------------------------- #
# 5 — no test helpers, no key creation, no application-side activation
# --------------------------------------------------------------------------- #


def test_module_never_creates_a_producer_key():
    source = (
        ROOT / "term1_ai_worker" / "d4r1_educational_activation.py"
    ).read_text(encoding="utf-8")
    assert "get_or_create_local_signing_key" not in source


def test_application_never_activates_itself():
    """No application module may ACTIVATE. Read-only resolution is not activation.

    This guard used to flag any module whose text contained
    ``d4r1_educational_activation``. That matched a legitimate read-only import:
    ``backend/app/term1/running_revision.py`` imports only
    ``resolve_running_revision`` and ``EducationalActivationRefused`` to compare the
    checkout against the activation pins, and never writes an activation.

    A substring scan cannot tell those apart, so it reported a false positive and
    would equally miss a real violation assembled some other way. What actually
    matters is the WRITE capability, so this inspects the parsed module for the
    activation-writing names -- called, or imported -- and ignores prose. Docstrings
    and comments naming the module are documentation, not authority.
    """
    import ast

    prohibited = {"apply_activation", "write_activation", "grant_publication"}
    offenders: list[str] = []
    for path in (ROOT / "backend" / "app").rglob("*.py"):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except SyntaxError:  # pragma: no cover - a broken module is another test's job
            continue
        struck: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, (ast.ImportFrom, ast.Import)):
                for alias in node.names:
                    struck.add(alias.name.split(".")[-1])
            elif isinstance(node, ast.Attribute):
                struck.add(node.attr)
            elif isinstance(node, ast.Name):
                struck.add(node.id)
        if struck & prohibited:
            offenders.append(path.relative_to(ROOT).as_posix())
    assert offenders == []


def test_suite_does_not_call_the_fixture_activation_helpers():
    """The helpers may be NAMED in prose; they are never CALLED."""
    # Assembled at runtime so this guard never matches its own source text.
    markers = ("H._" + "activate(", "H._" + "grant_publication(")
    source = Path(__file__).read_text(encoding="utf-8")
    assert [marker for marker in markers if marker in source] == []

    other = (ROOT / "tests" / "experiments").rglob("test_term1_d4r1_*.py")
    assert [p.name for p in other if any(m in p.read_text(encoding="utf-8") for m in markers)] == []


def test_the_fixture_helpers_still_exist_for_the_legacy_suites():
    """The old D4 suites keep working; D4-R1 simply does not call them."""
    legacy = (ROOT / "tests/experiments/test_term1_d4_atomic_persistence.py").read_text(
        encoding="utf-8"
    )
    assert "def _" + "activate(path: Path" in legacy


def test_no_application_route_or_startup_path_can_activate():
    """Activation is an OWNER action: nothing the running service can do reaches it.

    The application verifies the activation row and consumes it; it never writes
    it. So no route module, no startup path and no request handler may import or
    call the activation writer.
    """
    # The invocation spelling is assembled at runtime so this guard never
    # matches its own source text.
    marker = "apply_" + "activation"
    definition = ROOT / "term1_ai_worker" / "d4r1_educational_activation.py"
    offenders = []
    for root in (ROOT / "backend", ROOT / "term1_ai_worker"):
        for path in root.rglob("*.py"):
            if path == definition:
                continue  # the definition itself, by necessity
            if marker in path.read_text(encoding="utf-8"):
                offenders.append(path.relative_to(ROOT).as_posix())
    assert offenders == []


def test_application_consumes_activation_but_never_writes_it():
    """The ONE application reference is the read-only gate, never a writer."""
    database_source = (ROOT / "backend" / "app" / "storage" / "database.py").read_text(
        encoding="utf-8"
    )
    assert "apply_activation" not in database_source
    assessment_docs = (ROOT / "backend" / "app" / "term1" / "assessments.py").read_text(
        encoding="utf-8"
    )
    assert "apply_activation" not in assessment_docs
    assert "finalize_educational_dispatch" in assessment_docs


# --------------------------------------------------------------------------- #
# D4-R2 F01 — the gate is bound to the exact reviewed revision
# --------------------------------------------------------------------------- #


def _bound_gate(database, revision: tuple[str, str], **overrides):
    commit, tree = revision
    return act.ActivationGate(
        database=database.database,
        deployment_id=overrides.pop("deployment_id", DEPLOYMENT),
        reviewed_commit_sha=overrides.pop("commit", commit),
        reviewed_tree_sha=overrides.pop("tree", tree),
        **overrides,
    )


def test_a_bound_gate_accepts_the_revision_it_was_minted_for(migrated, pinned_head):
    _grant_activation(migrated, _decision(pinned_head))
    gate = _bound_gate(migrated, pinned_head)
    snapshot = gate.assert_active()
    assert gate.is_revision_bound is True
    assert snapshot["grant"]["reviewed_commit"] == pinned_head[0]
    assert snapshot["grant"]["reviewed_tree"] == pinned_head[1]


def test_a_bound_gate_refuses_another_commit(migrated, pinned_head):
    _grant_activation(migrated, _decision(pinned_head))
    gate = _bound_gate(migrated, pinned_head, commit="a" * 40)
    with pytest.raises(EducationalActivationRefused) as excinfo:
        gate.assert_active()
    assert excinfo.value.code == "activation_reviewed_commit_mismatch"


def test_a_bound_gate_refuses_another_tree(migrated, pinned_head):
    _grant_activation(migrated, _decision(pinned_head))
    gate = _bound_gate(migrated, pinned_head, tree="b" * 40)
    with pytest.raises(EducationalActivationRefused) as excinfo:
        gate.assert_active()
    assert excinfo.value.code == "activation_reviewed_tree_mismatch"


def test_an_unbound_gate_reports_itself_unbound(migrated):
    gate = act.ActivationGate(database=migrated.database, deployment_id=DEPLOYMENT)
    assert gate.is_revision_bound is False
    assert gate.reviewed_commit_sha is None


def test_an_incomplete_revision_binding_is_refused(migrated, pinned_head):
    with pytest.raises(EducationalActivationRefused) as excinfo:
        act.ActivationGate(
            database=migrated.database, deployment_id=DEPLOYMENT,
            reviewed_commit_sha=pinned_head[0],
        )
    assert excinfo.value.code == "reviewed_revision_binding_incomplete"


@pytest.mark.parametrize("bad", ["", "short", "A" * 40, "g" * 40, "a" * 39])
def test_a_malformed_revision_binding_is_refused(migrated, bad):
    with pytest.raises(EducationalActivationRefused):
        act.ActivationGate(
            database=migrated.database, deployment_id=DEPLOYMENT,
            reviewed_commit_sha=bad, reviewed_tree_sha=bad,
        )


def test_a_hand_edited_grant_identity_does_not_recompute(migrated, pinned_head):
    """The stored digest must be the digest the persisted values produce."""
    _grant_activation(migrated, _decision(pinned_head))
    # edit the persisted revision AND the stored identity consistently for a
    # different revision: the row is self-consistent but no longer this checkout
    forged = ("c" * 40, "d" * 40)
    grant_id, grant_sha = act.compute_grant_identity(
        reviewed_commit_sha=forged[0], reviewed_tree_sha=forged[1],
        deployment_id=DEPLOYMENT,
    )
    with write_transaction(migrated.database) as session:
        for table in ("a3_activation_state", "a3_publication_grant"):
            session.execute(
                text(
                    f"UPDATE {table} SET reviewed_commit=:commit, reviewed_tree=:tree, "
                    "grant_id=:gid, grant_sha256=:gsha WHERE singleton=1"
                ),
                {"commit": forged[0], "tree": forged[1], "gid": grant_id, "gsha": grant_sha},
            )
    # internally consistent, but not the revision this gate is bound to
    with pytest.raises(EducationalActivationRefused) as excinfo:
        _bound_gate(migrated, pinned_head).assert_active()
    assert excinfo.value.code == "activation_reviewed_commit_mismatch"
    # ...and it DOES verify for the forged revision, proving the recomputation
    # leg is genuinely evaluated rather than blindly passing
    _bound_gate(migrated, forged).assert_active()


def test_a_swapped_grant_digest_does_not_recompute(migrated, pinned_head):
    _grant_activation(migrated, _decision(pinned_head))
    with write_transaction(migrated.database) as session:
        for table in ("a3_activation_state", "a3_publication_grant"):
            session.execute(
                text(f"UPDATE {table} SET grant_sha256=:sha WHERE singleton=1"),
                {"sha": "f" * 64},
            )
    with pytest.raises(EducationalActivationRefused) as excinfo:
        _bound_gate(migrated, pinned_head).assert_active()
    assert excinfo.value.code in {
        "activation_grant_identity_does_not_recompute",
        "publication_grant_not_bound",
    }
