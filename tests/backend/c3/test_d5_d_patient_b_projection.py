"""D5-D §5 — Patient Display B: authoritative-contract projection and boundary.

Central found the D5-C candidate was a competing renderer: wrong SHAP shape
(``contributions`` list vs ``attributions`` mapping), duplicated ranking, missing
bilingual medical text, never served. These tests prove the replacement is held to
IBEE's ACTUAL contract rather than to its own idea of one.

Evidence classes:
* CONTRACT — validated against ``term1_explanations/schema/patient_b_proposed.schema.json``
  with a real JSON-Schema validator, in both languages.
* SYNTHETIC-FABRIC — the scientific content is fabricated. No model runs here.
* ACTUAL-APP — the real grant table, the real authorization decision, the real
  immutability and CHECK constraints.

``PATIENT_DISPLAY_B=NOT_AUTHORIZED`` is asserted throughout: this suite prepares a
candidate, it does not activate one.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from jsonschema import Draft202012Validator
from sqlalchemy import create_engine, text

from backend.app.storage.database import Database
from backend.app.term1 import patient_b_grant
from backend.app.term1 import patient_b_projection as projection
from backend.app.term1.timeutil import Clock
from backend.app.term1.tx import read_transaction, write_transaction

ROOT = Path(__file__).resolve().parents[3]
SCHEMA_PATH = ROOT / "term1_explanations" / "schema" / "patient_b_proposed.schema.json"
CANDIDATE_DELTA = (
    ROOT / "backend" / "migrations" / "candidates"
    / "20261202_11_a3_actual_integration_candidate.py"
)

pytestmark = pytest.mark.skipif(
    not (SCHEMA_PATH.exists() and CANDIDATE_DELTA.exists()),
    reason="Requires the IBEE proposed contract and the candidate delta.",
)

BASE = datetime(2026, 12, 6, 12, 0, 0, tzinfo=UTC)
NOW = "2026-12-06T12:00:00Z"


def _git_identity() -> tuple[str, str]:
    import subprocess

    try:
        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT,
            capture_output=True, text=True, check=True,
        ).stdout.strip()
        tree = subprocess.run(
            ["git", "rev-parse", "HEAD^{tree}"], cwd=ROOT,
            capture_output=True, text=True, check=True,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "!" * 40, "!" * 40
    return commit, tree


GIT_IDENTITY = _git_identity()


@pytest.fixture(autouse=True)
def _pin_running_revision(monkeypatch):
    from backend.app.term1 import running_revision

    monkeypatch.setattr(
        running_revision, "resolve_running_identity", lambda: GIT_IDENTITY
    )


@pytest.fixture(scope="module")
def schema() -> dict:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


@pytest.fixture()
def validator(schema):
    return Draft202012Validator(schema)


@pytest.fixture()
def app_db(tmp_path):
    path = tmp_path / "patient_b.sqlite3"
    url = f"sqlite:///{path.as_posix()}"
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["database_url"] = url
    command.upgrade(config, "head")
    return path, url


@pytest.fixture()
def database(app_db):
    return Database(app_db[1])


def _apply_delta(url: str) -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location("candidate_20261202_11", CANDIDATE_DELTA)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    engine = create_engine(url)
    try:
        with engine.begin() as connection:
            context = MigrationContext.configure(connection)
            with Operations.context(context):
                module.upgrade()
    finally:
        engine.dispose()


def _activate(path: Path, *, epoch: int = 1) -> None:
    db = sqlite3.connect(path)
    try:
        db.execute(
            "UPDATE a3_activation_state SET state='ACTIVE', grant_id=?, "
            "grant_sha256=?, reviewed_commit=?, reviewed_tree=?, deployment_id=?, "
            "revocation_epoch=?, updated_at=? WHERE singleton=1",
            (
                "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa", "e" * 64,
                GIT_IDENTITY[0], GIT_IDENTITY[1],
                "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb", epoch, NOW,
            ),
        )
        db.execute(
            "INSERT INTO a3_publication_grant (singleton, state, grant_id, "
            "grant_sha256, deployment_id, reviewed_commit, reviewed_tree, epoch, "
            "created_at, revoked_at) "
            "VALUES (1,'GRANTED',?,?,?,?,?,?,?,NULL)",
            (
                "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa", "e" * 64,
                "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
                GIT_IDENTITY[0], GIT_IDENTITY[1], epoch, NOW,
            ),
        )
        db.commit()
    finally:
        db.close()


def _clock() -> Clock:
    return Clock(source=lambda: BASE)


def _fabricated_result() -> dict:
    """The persisted-result SHAPE, with fabricated science. SYNTHETIC-FABRIC."""
    return {
        "result_id": str(uuid.uuid4()),
        "calibrated_research_score": 0.42,
        "shap": {
            "attributions": {
                "age": 0.11, "sex": -0.04, "cp": 0.30,
                "trestbps": 0.0, "restecg": -0.20,
            }
        },
        "limitations": ["Research-only educational output."],
        "lime_status": "CERTIFIED",
        "lime": {"weights": []},
        "source_kind": "synthetic_demo_patient_manual",
    }


_INPUTS = {"age": 54, "sex": 0, "cp": 1, "trestbps": 130.0, "restecg": 0}


def _capability():
    """A capability built through the module's own private seal.

    The seal is module-private, so a caller cannot do this; a test can because it
    owns the process. That is precisely the property: unforgeability holds for
    code that does not already run inside the trusted boundary.
    """
    return projection.PatientBAuthorization(
        projection._SEAL, scope_id=projection._SCOPE_ID
    )


# --------------------------------------------------------------------------- #
# 1. Default denial is the contract's own not-authorized shape
# --------------------------------------------------------------------------- #


def test_default_denial_raises_and_names_the_reason():
    with pytest.raises(projection.PatientBFRefused) as excinfo:
        projection.build_patient_b_projection(
            authorization=None, result=None, snapshot_inputs=None,
            assessment={}, language="en",
        )
    assert excinfo.value.code == "patient_display_b_not_authorized"


def test_no_authorization_is_minted_on_an_ordinary_database(database):
    with read_transaction(database) as session:
        assert projection.patient_b_authorization(session) is None


def test_the_capability_cannot_be_constructed_by_a_caller():
    with pytest.raises(TypeError) as excinfo:
        projection.PatientBAuthorization(object(), scope_id="x")
    assert "cannot be constructed directly" in str(excinfo.value)


def test_production_code_never_mints_a_capability():
    """No module may call the constructor with the seal outside this one."""
    import subprocess

    out = subprocess.run(
        ["grep", "-rn", "PatientBAuthorization(", str(ROOT / "backend"),
         "--include=*.py"],
        capture_output=True, text=True,
    ).stdout
    offenders = [
        line for line in out.splitlines()
        if "patient_b_projection.py" not in line and "def __init__" not in line
    ]
    assert not offenders, offenders


def test_no_served_route_exposes_patient_b():
    from backend.app.term1 import openapi

    paths = [str(item).lower() for item in openapi.SERVED_OPERATIONS]
    assert not any("patient" in path and "b" in path.replace("patient", "")
                   for path in paths)


# --------------------------------------------------------------------------- #
# 2. The projection is valid against IBEE's ACTUAL contract
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("language", ["en", "ar-EG"])
def test_the_authorized_projection_validates_against_the_ibee_schema(
    validator, language
):
    """CONTRACT: zero validation errors against the real schema, both languages."""
    document = projection.build_patient_b_projection(
        authorization=_capability(),
        result=_fabricated_result(),
        snapshot_inputs=_INPUTS,
        assessment={"review_state": "NOT_REVIEWED", "review_version": 0},
        language=language,
        evidence_class="FABRICATED_FIXTURE",
        upstream_verified=False,
    )
    errors = sorted(validator.iter_errors(document), key=lambda e: e.path)
    assert not errors, [f"{list(e.path)}: {e.message}" for e in errors[:6]]


@pytest.mark.parametrize("language", ["en", "ar-EG"])
def test_both_languages_come_from_the_same_result(validator, language):
    """No inference rerun: one result, two renderings, identical numbers."""
    result = _fabricated_result()
    documents = {
        lang: projection.build_patient_b_projection(
            authorization=_capability(),
            result=result,
            snapshot_inputs=_INPUTS,
            assessment={"review_state": "NOT_REVIEWED", "review_version": 0},
            language=lang,
            evidence_class="FABRICATED_FIXTURE",
        )
        for lang in ("en", "ar-EG")
    }
    en, ar = documents["en"], documents["ar-EG"]
    # numeric values are locale-invariant
    assert en["research_score"]["value"] == ar["research_score"]["value"]
    assert [c["model_contribution"]["signed_value"] for c in en["feature_cards"]] == [
        c["model_contribution"]["signed_value"] for c in ar["feature_cards"]
    ]
    # and the TEXT differs, which is the point of the second rendering
    assert en["research_score"]["accessible_explanation"] != (
        ar["research_score"]["accessible_explanation"]
    )
    assert en["direction"] == "ltr" and ar["direction"] == "rtl"


def test_the_projection_reads_attributions_not_contributions():
    """Central's first finding: the accepted SHAP shape is a MAPPING."""
    result = _fabricated_result()
    # a list-shaped ``contributions`` payload must NOT be accepted
    bad = dict(result)
    bad["shap"] = {"contributions": [{"feature": "age", "contribution": 0.1}]}
    with pytest.raises(projection.PatientBFRefused) as excinfo:
        projection.build_patient_b_projection(
            authorization=_capability(), result=bad, snapshot_inputs=_INPUTS,
            assessment={}, language="en",
        )
    assert excinfo.value.code == "shap_attributions_shape_invalid"


def test_ranking_is_ibee_s_definition_not_a_second_one():
    """Central's second finding: no duplicated attribution ranking.

    The rank is IBEE's ordering (descending absolute contribution, ties broken by
    the schema's feature order) applied to IBEE's own numbers. ``trestbps`` is zero
    and is therefore UNRANKED — ``null``, the value the contract defines — not an
    invented rank of 0.
    """
    document = projection.build_patient_b_projection(
        authorization=_capability(), result=_fabricated_result(),
        snapshot_inputs=_INPUTS, assessment={}, language="en",
    )
    cards = {card["feature_id"]: card for card in document["feature_cards"]}
    assert cards["cp"]["model_contribution"]["rank_among_nonzero_contributions"] == 1
    assert cards["restecg"]["model_contribution"]["rank_among_nonzero_contributions"] == 2
    assert cards["age"]["model_contribution"]["rank_among_nonzero_contributions"] == 3
    assert cards["sex"]["model_contribution"]["rank_among_nonzero_contributions"] == 4
    assert cards["trestbps"]["model_contribution"][
        "rank_among_nonzero_contributions"
    ] is None


def test_every_card_carries_the_complete_bilingual_medical_text():
    """Central's third finding: the text the contract requires, from IBEE only."""
    cards = projection.build_patient_b_projection(
        authorization=_capability(), result=_fabricated_result(),
        snapshot_inputs=_INPUTS, assessment={}, language="ar-EG",
    )["feature_cards"]
    assert len(cards) == 5
    for card in cards:
        assert card["what_this_feature_means"].strip()
        assert card["general_medical_relevance"]["text"].strip()
        assert card["general_medical_relevance"]["is_model_attribution"] is False
        assert card["limitations"] and card["limitations"][0].strip()
        assert card["knowledge_references"]
        # Egyptian Arabic, not English fallback
        assert any("\u0600" <= ch <= "\u06ff" for ch in card["label"]), card["label"]


def test_lime_weights_are_never_exposed_to_a_patient():
    document = projection.build_patient_b_projection(
        authorization=_capability(), result=_fabricated_result(),
        snapshot_inputs=_INPUTS, assessment={}, language="en",
    )
    assert document["lime"]["weights_exposed"] is False
    assert document["lime"]["availability"] == "CERTIFIED"


# --------------------------------------------------------------------------- #
# 3. Prohibited content is structurally excluded
# --------------------------------------------------------------------------- #


def test_a_prohibited_key_in_the_projection_is_refused():
    with pytest.raises(projection.PatientBFRefused) as excinfo:
        projection._assert_no_prohibited_content({"nested": {"risk_band": "high"}})
    assert excinfo.value.code == "prohibited_key:risk_band"


def test_prohibited_patient_prose_is_refused():
    with pytest.raises(projection.PatientBFRefused) as excinfo:
        projection._assert_no_prohibited_content(
            {"text": "Based on this, you have coronary artery disease."}
        )
    assert "prohibited_content" in excinfo.value.code


def test_the_contract_s_literal_units_label_is_not_a_false_positive():
    """``scale: "calibrated_log_odds"`` is REQUIRED by the schema.

    Guarding on prose would reject every valid projection. What matters is that no
    calibrated-log-odds NUMBER reaches the patient, which the whitelist ensures.
    """
    projection._assert_no_prohibited_content(
        {"model_contribution": {"scale": "calibrated_log_odds"}}
    )


def test_no_raw_score_or_internal_identifier_reaches_the_document():
    document = projection.build_patient_b_projection(
        authorization=_capability(), result=_fabricated_result(),
        snapshot_inputs=_INPUTS, assessment={}, language="en",
    )
    text_blob = json.dumps(document, ensure_ascii=False).lower()
    for forbidden in ("result_id", "model_id", "bundle_dir_name", "attempt_id",
                      "raw_model_score", "risk_band"):
        assert forbidden not in text_blob, forbidden


# --------------------------------------------------------------------------- #
# 4. The grant: prepared stage, revision-bound, denied by default
# --------------------------------------------------------------------------- #


def test_the_grant_table_does_not_exist_at_the_operative_head(database):
    with read_transaction(database) as session:
        assert patient_b_grant.grant_readiness(session) == patient_b_grant.TABLE_ABSENT
        assert projection.patient_b_authorization(session) is None


def test_the_candidate_delta_creates_the_grant_table_empty(app_db, database):
    path, url = app_db
    _apply_delta(url)
    connection = database.engine.connect()
    try:
        count = connection.execute(
            text("SELECT COUNT(*) FROM a3_patient_b_grant")
        ).scalar_one()
    finally:
        connection.close()
    assert count == 0
    with read_transaction(database) as session:
        assert projection.patient_b_authorization(session) is None


def test_a_bound_grant_mints_a_capability(app_db, database):
    path, url = app_db
    _apply_delta(url)
    _activate(path)
    with write_transaction(database) as session:
        record = patient_b_grant.apply_grant(session, clock=_clock())
    assert record["scope_id"] == patient_b_grant.SCOPE_ID
    with read_transaction(database) as session:
        capability = projection.patient_b_authorization(session)
    assert capability is not None
    assert capability.scope_id == patient_b_grant.SCOPE_ID


def test_a_grant_for_another_revision_mints_nothing(app_db, database):
    """The running checkout must BE the revision the grant names."""
    path, url = app_db
    _apply_delta(url)
    _activate(path)
    with write_transaction(database) as session:
        patient_b_grant.apply_grant(session, clock=_clock())
    from backend.app.term1 import running_revision

    # a NEW running revision against the old grant
    original = running_revision.resolve_running_identity
    try:
        running_revision.resolve_running_identity = lambda: ("9" * 40, "8" * 40)
        with read_transaction(database) as session:
            assert projection.patient_b_authorization(session) is None
    finally:
        running_revision.resolve_running_identity = original


def test_revocation_denies_at_the_next_read(app_db, database):
    path, url = app_db
    _apply_delta(url)
    _activate(path)
    with write_transaction(database) as session:
        patient_b_grant.apply_grant(session, clock=_clock())
    with read_transaction(database) as session:
        assert projection.patient_b_authorization(session) is not None
    with write_transaction(database) as session:
        patient_b_grant.revoke_grant(session, clock=_clock())
    with read_transaction(database) as session:
        assert projection.patient_b_authorization(session) is None


def test_the_grant_scope_id_is_pinned_by_the_schema(app_db, database):
    path, url = app_db
    _apply_delta(url)
    _activate(path)
    connection = database.engine.connect()
    try:
        with pytest.raises(Exception) as excinfo:
            connection.execute(
                text(
                    "INSERT INTO a3_patient_b_grant (singleton, scope_id, state, "
                    "grant_id, grant_sha256, reviewed_commit, reviewed_tree, "
                    "deployment_id, revocation_epoch, created_at, revoked_at) "
                    "VALUES (1,'SOME-OTHER-SCOPE','GRANTED','g','e','a','b','d',1,"
                    "'now',NULL)"
                )
            )
        assert "CHECK constraint failed" in str(excinfo.value)
    finally:
        connection.rollback()
        connection.close()


def test_the_grant_module_imports_no_test_helper():
    import ast

    tree = ast.parse(Path(patient_b_grant.__file__).read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef)):
            body = node.body
            if (body and isinstance(body[0], ast.Expr)
                    and isinstance(body[0].value, ast.Constant)
                    and isinstance(body[0].value.value, str)):
                node.body = body[1:] or [ast.Pass()]
    code = ast.unparse(tree)
    for forbidden in ("tests.", "pytest", "ocr_scope_support"):
        assert forbidden not in code
