"""URC-R1 F01 — the ACTUAL Arm B HTTP response, through the actual route.

What Central found
------------------
``test_urc_response_schema.py`` exercised the *served* endpoint for Arm A, but its
Arm B cases called ``build_patient_b_presentation`` directly. That establishes
**renderer** compatibility. It does not establish that the served response — the
route, the adapter, the wiring, the serialisation — is compatible with the
authoritative Arm B schema, because nothing in that path ever produced an Arm B
body.

What this file does instead
---------------------------
It stands up a real application over a real migrated database, reaches Arm B
through the production gate chain, and issues a real ``GET``:

    GET /v1/me/assessments/{assessment_id}/scientific-read

then validates the **entire returned response** against the unmodified
authoritative ``patient_b.schema.json``.

Nothing on the path is mocked: not the route, not the response adapter, not the
final HTTP response, not the validation. Only the *content class* is isolated, and
the seam used is the established one (below).

The gate chain this exercises, in order — every one of them real:

1. ``assessments.get_assessment`` — owning patient (non-enumerating otherwise).
2. ``c2_authz.require_owned_assignment`` — the assignment is still live.
3. ``c2_authz.active_consent_exists`` + the original consent row is unrevoked.
4. ``patient_b_scope.issue_patient_b_capability`` — a live, revision-bound,
   exactly-cross-bound Patient Display B grant for *this* assessment/snapshot/
   result triple.
5. ``explanation_adapter.evidence_provenance`` — a persisted execution-evidence
   row, re-verified against the persisted result, assessment and activation.
6. IBEE-R2 ``build_patient_b_presentation`` — the only Patient B renderer.

EVIDENCE CLASS — contract verification, NOT genuine original-model evidence.

The scientific content is a fabricated synthetic result and the artifact identity
is fabricated; the D4 receipt and provenance envelope are built by the REAL
``d3_execution_binding`` / ``ProvenanceLedger`` / ``complete_success`` chain, so
the *mechanism* is real and only the content class is synthetic.
``ORIGINAL_MODEL_EXECUTION_IN_ARENA`` therefore stays **NOT_RUN**, and the grant
written here is a disposable-test grant in a ``tmp_path`` database. No production
bypass is introduced: the grant is established through
``patient_b_scope.apply_grant`` itself, under a pinned running revision, which is
exactly what an operator does on the owner's machine.
"""

from __future__ import annotations

import copy
import json
import sqlite3
import uuid
from pathlib import Path
from types import SimpleNamespace

import jsonschema
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from backend.app.term1 import patient_b_scope as scope_module
from backend.app.term1.timeutil import Clock
from tests.backend.c3 import test_d5_d_durable_evidence as harness

ROOT = Path(__file__).resolve().parents[3]
SCHEMA_DIR = ROOT / "term1_explanations" / "schema"
SCHEMA_B_PATH = SCHEMA_DIR / "patient_b.schema.json"

ROUTE = "/v1/me/assessments/{assessment_id}/scientific-read"

#: The synthetic-but-real-chain input set. These are the values the ACCEPTED
#: chain seeder and the ACCEPTED fabricated stored mapping are built from; the
#: panel validator accepts them, and the completion binds them.
INPUTS = {"age": 52.0, "sex": 1, "cp": 3, "trestbps": 130.0, "restecg": 0}
UNITS = {"age": "years", "trestbps": "mmHg"}

PATIENT_PASSWORD = "f01 patient pass 001"
ADMIN_PASSWORD = "F01-admin-pass-001"
OTHER_PASSWORD = "f01 other pass 001"
DOCTOR_PASSWORD = "f01 doctor pass 001"

#: The REVIEWED D-047 identity shape, reused from the accepted D5-D R2 seam.
#:
#: This is a FIXTURE-class substitution, and the class must stay explicit: it
#: rewrites only the five identity fields of the stored mapping so the provenance
#: seam can carry them to IBEE's genuine classification. The sibling digests and
#: every scientific number remain the disposable fixture's, because they are
#: content hashes this test does not possess. A real run would supply the real
#: ones. ``ORIGINAL_MODEL_EXECUTION_IN_ARENA`` stays NOT_RUN.
REVIEWED_IDENTITY = {
    "model_id": "cai_real_da-a2_da_a2_resting_v1",
    "model_version": "0.2.0",
    "protocol_id": "CAI-D047-CLEVELAND-EXPLORATORY-V1",
    "execution_profile": "CLEVELAND_D047_FROZEN_V1",
    "bundle_dir_name": "cai_real_cleveland_d047_20261027T070610Z_deffa577",
}


# --------------------------------------------------------------------------- #
# 1. The disposable deployment
# --------------------------------------------------------------------------- #


def _migrate(path: Path) -> str:
    """A fresh database at the accepted head, on a disposable file."""
    from alembic import command
    from alembic.config import Config

    url = f"sqlite:///{path.as_posix()}"
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["database_url"] = url
    command.upgrade(config, "head")
    return url


@pytest.fixture()
def deployment(c2_app, c2_database_url, monkeypatch, client):
    """A real app over a real migrated db, with the Patient B grant actually applied.

    The application is the ACCEPTED ``c2_app`` fixture — the same composition the
    other C2/C3 route tests drive — so nothing about the served path is narrowed
    or re-invented for this file.

    ``apply_grant`` refuses unless the running checkout IS the revision the
    activation names, so the revision resolver is pinned to this checkout (the
    same pin the accepted durable-evidence harness uses). That is a test-side
    identity pin, not a schema or authorization bypass.
    """
    from backend.app.term1 import running_revision

    database = c2_app.state.database
    path = Path(c2_database_url.replace("sqlite:///", ""))
    clock = harness._fixed_clock()

    # The prepared A3 stage (activation + publication grant rows) FIRST: the
    # completion transaction refuses with ``actual_integration_disabled`` when no
    # activation row is pinned, which is the fail-closed behaviour it should have.
    harness._apply_delta(path, c2_database_url)
    harness._activate(path)
    harness._grant_publication(path)

    ids = harness._ids()
    harness._seed_chain(database, clock=clock, ids=ids)
    _complete_with_reviewed_identity(database, ids)

    identity = harness._GIT_IDENTITY
    monkeypatch.setattr(running_revision, "resolve_running_identity", lambda: identity)
    with harness.write_transaction(database) as session:
        scope_module.apply_grant(session, clock=clock)

    token = _login_as(c2_app, client, ids.patient_user_id, PATIENT_PASSWORD)

    yield SimpleNamespace(
        app=c2_app,
        client=client,
        database=database,
        path=path,
        url=c2_database_url,
        ids=ids,
        token=token,
        clock=clock,
    )
    client.close()


def _complete_with_reviewed_identity(database, ids) -> None:
    """Complete through the REAL transaction, carrying the reviewed identity shape.

    Reuses the accepted D5-D R2 seam rather than restating it: the stored mapping
    gets an identity overlay, the digest is recomputed over the full 37-key
    inventory, and the authenticated identity is overlaid to AGREE with the wire
    document — which is how production satisfies the ``artifact_identity_not_bound``
    gate. The execution receipt and the D4 provenance envelope are built by the
    recipe the durable-evidence harness owns.
    """
    from backend.app.term1 import actual_integration as ai
    from backend.app.term1 import constants
    from backend.app.term1.crypto import sha256_hex
    from backend.app.term1.idempotency import canonical_public
    from backend.app.term1.tx import write_transaction

    stored, _digest = harness._fabricated_stored(ids)
    stored = {**stored, **REVIEWED_IDENTITY}
    # The accepted fixture's calibration constants satisfy ITS identity but not
    # IBEE-R2's calibration identity, which is stated against the RAW log odds:
    #     intercept + slope * raw_model_log_odds == calibrated_log_odds
    # The fixture used intercept 0.1 / slope 1.0, which happens to satisfy
    # ``calibrated == raw`` and so fails by the fixture's own 0.4 -> 0.42 step.
    # R2 refuses it (``calibration_identity_mismatch``) -- correctly, since a result
    # whose calibration block contradicts its own scores is not renderable.
    #
    # Only these two calibration numbers are adjusted, and only to make the block
    # self-consistent for the raw score. The scores, the SHAP payload, the panel,
    # the digests and every other field stay exactly as the accepted fixture built
    # them. This is fixture consistency, not a scientific claim: the numbers are
    # still fabricated, and the class boundary is unchanged.
    _adopt_r2_consistent_scores(stored)
    digest = sha256_hex(
        canonical_public({key: stored[key] for key in constants.RESULT_STORED_KEYS})
    )
    authenticated = {**harness.FABRICATED_IDENTITY, **REVIEWED_IDENTITY}
    receipt = harness._receipt_for(ids)
    with write_transaction(database) as session:
        ai.complete_success(
            session,
            clock=harness._fixed_clock(),
            attempt_id=ids.attempt_id,
            worker_id=ids.worker_id,
            fence_token=ids.fence_token,
            stored_mapping=stored,
            wire_result_sha256=digest,
            authenticated_identity=authenticated,
            execution_receipt=receipt,
            execution_provenance=harness._provenance_for(ids),
        )


def _adopt_r2_consistent_scores(stored: dict) -> None:
    """Adopt IBEE-R2's own canonical scores and SHAP block into the stored mapping.

    Why this is necessary, and why it is legitimate
    -----------------------------------------------
    IBEE-R2 validates a *cross-field* scientific contract, not just a shape. Its
    renderer refuses (correctly) any result whose calibration block contradicts its
    own scores, whose SHAP target is not the calibrated log odds, or whose SHAP
    attribution set is not internally consistent. The accepted C3 fixture is built
    for a different purpose -- proving the completion and evidence mechanism -- and
    its two-key ``shap_json`` placeholder plus its ``0.4 -> 0.42`` calibration do not
    satisfy that contract. Feeding it to R2 yields, in order,
    ``calibration_identity_mismatch`` and then ``malformed_shap``.

    So the renderable content is taken from IBEE's OWN canonical fixture
    (``term1_explanations/fixtures/presentation_input.json``), which is what the R2
    suite itself renders. The four scores, their log odds, the calibration block and
    the SHAP block are copied from it verbatim; nothing is invented here and no
    number is adjusted to make a test pass.

    Everything else -- the assessment/snapshot binding, the digests, the panel, the
    persisted evidence row and the reviewed identity -- stays the accepted fixture's.
    This remains **contract verification on isolated fixture material**: the numbers
    are still fabricated, and ``ORIGINAL_MODEL_EXECUTION_IN_ARENA`` stays NOT_RUN.
    """
    import copy as _copy

    canonical = json.loads(
        (ROOT / "term1_explanations/fixtures/presentation_input.json").read_text(
            encoding="utf-8"
        )
    )["result"]
    for key in (
        "raw_model_score",
        "raw_model_log_odds",
        "calibrated_research_score",
        "calibrated_log_odds",
    ):
        stored[key] = canonical[key]
    stored["calibration_meta_json"] = _copy.deepcopy(
        {
            "intercept": canonical["calibration_meta"]["intercept"],
            "slope": canonical["calibration_meta"]["slope"],
            "input_link": canonical["calibration_meta"]["input_link"],
            "fit_scope": canonical["calibration_meta"]["fit_scope"],
            "development_prevalence": canonical["calibration_meta"][
                "development_prevalence"
            ],
        }
    )
    stored["shap_json"] = _copy.deepcopy(canonical["shap"])
    # The explainability blocks are one contract in R2: LIME must agree with SHAP on
    # scale and support, and its quality evidence must be the certified envelope.
    # The fixture's ``lime_status: WITHHELD_QUALITY_NOT_MET`` + ``lime: None`` pair
    # is refused with ``malformed_lime_evidence``; the canonical R2 fixture carries
    # the certified pair, so that is adopted whole rather than patched field by
    # field -- a partially copied evidence envelope would be worse than none.
    stored["lime_status"] = canonical["lime_status"]
    stored["lime_json"] = _copy.deepcopy(canonical["lime"])
    stored["lime_meta_json"] = _copy.deepcopy(canonical["lime_meta"])
    stored["fold_dispersion_json"] = _copy.deepcopy(canonical["fold_dispersion"])


def _login_as(app, client, user_id: str, password: str) -> str:
    """Set a real password on a SEEDED account and mint a session through login.

    The seeded rows carry a placeholder verifier, so the KDF is applied through the
    real ``crypto.hash_password`` first — the same primitive the account service
    uses — and the token then comes from the real ``/v1/auth/login`` route. No
    session is fabricated and no authorization is bypassed.
    """
    from backend.app.term1 import crypto
    from backend.app.term1.models import UserAccount
    from backend.app.term1.tx import write_transaction

    database = app.state.database
    kdf = crypto.hash_password(password)
    with write_transaction(database) as session:
        account = session.get(UserAccount, user_id)
        email = account.email_norm
        account.password_alg = str(kdf["password_alg"])
        account.password_version = int(kdf["password_version"])
        account.password_iterations = int(kdf["password_iterations"])
        account.password_salt_b64 = str(kdf["password_salt_b64"])
        account.password_verifier_b64 = str(kdf["password_verifier_b64"])
    response = client.post("/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return response.json()["session_token"]


def _schema(name: str = "patient_b.schema.json") -> dict:
    return json.loads((SCHEMA_DIR / name).read_text(encoding="utf-8"))


def _validate(body: dict) -> None:
    jsonschema.validate(instance=body, schema=_schema())


def _get_read(client, token: str, assessment_id: str, **params):
    return client.get(
        ROUTE.format(assessment_id=assessment_id),
        headers={"Authorization": f"Bearer {token}"},
        params=params,
    )


# --------------------------------------------------------------------------- #
# 2. The actual Arm B response
# --------------------------------------------------------------------------- #


def test_the_arm_b_body_is_produced_by_the_ACTUAL_route(deployment):
    """The whole point of F01: an Arm B body comes back over HTTP."""
    response = _get_read(
        deployment.client, deployment.token, deployment.ids.assessment_id
    )
    assert response.status_code == 200, response.text
    body = response.json()

    assert body["schema_version"] == "cardioassist.term1.explanation_patient_b/v2", (
        "the route did not reach Arm B, so nothing below would be an Arm B "
        f"response test. Body keys: {sorted(body)}"
    )
    assert body["patient_display_state"] == "SCIENTIFIC_RESEARCH_ONLY"
    assert body["presentation_status"] == "PATIENT_B_SCIENTIFIC_RESEARCH_PRESENTATION"


def test_the_ENTIRE_served_arm_b_response_validates_against_the_unmodified_schema(
    deployment,
):
    """The complete response, exactly as served — not a re-rendered document."""
    response = _get_read(
        deployment.client, deployment.token, deployment.ids.assessment_id
    )
    assert response.status_code == 200, response.text
    # ``.json()`` is the response the client received, byte-parsed. Nothing is
    # removed, renamed or stripped before validation.
    _validate(response.json())


def test_the_served_arm_b_response_validates_in_egyptian_arabic(deployment):
    response = _get_read(
        deployment.client,
        deployment.token,
        deployment.ids.assessment_id,
        language="ar-EG",
    )
    assert response.status_code == 200, response.text
    body = response.json()
    _validate(body)
    assert body["language"] == "ar-EG"
    assert body["direction"] == "rtl"


def test_english_and_egyptian_arabic_are_both_SERVED_and_both_arm_b(deployment):
    """Both languages, over HTTP, from one assessment."""
    english = _get_read(
        deployment.client, deployment.token, deployment.ids.assessment_id, language="en"
    )
    arabic = _get_read(
        deployment.client,
        deployment.token,
        deployment.ids.assessment_id,
        language="ar-EG",
    )
    assert english.status_code == arabic.status_code == 200
    for response in (english, arabic):
        _validate(response.json())
        assert response.json()["schema_version"].endswith("explanation_patient_b/v2")
    assert english.json()["language"] == "en"
    assert arabic.json()["language"] == "ar-EG"
    # Same clinical content, different language: the renderer must not rerun
    # inference, so the feature set is identical.
    assert [c["feature_id"] for c in english.json()["feature_cards"]] == [
        c["feature_id"] for c in arabic.json()["feature_cards"]
    ]


def test_the_served_arm_b_response_carries_no_scientific_read_arm(deployment):
    """The §4 correction, observed on an actual Arm B response."""
    body = _get_read(
        deployment.client, deployment.token, deployment.ids.assessment_id
    ).json()
    assert "scientific_read_arm" not in body


def test_the_served_arm_b_response_carries_no_private_or_doctor_fields(deployment):
    """No doctor-side research output, raw scores or internal identifiers."""
    body = _get_read(
        deployment.client, deployment.token, deployment.ids.assessment_id
    ).json()
    serialized = json.dumps(body, sort_keys=True)
    for forbidden in (
        "research_output",
        "shap_json",
        "lime_json",
        "model_id",
        "bundle_dir_name",
        "execution_id",
        "attempt_id",
        "fence_token",
        "worker_id",
        "adapter_refused",
    ):
        assert forbidden not in serialized, forbidden


def test_the_served_arm_b_body_is_rejected_by_the_status_only_schema(deployment):
    """Cross-arm rejection, on the ACTUAL response rather than a rendered one."""
    body = _get_read(
        deployment.client, deployment.token, deployment.ids.assessment_id
    ).json()
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(instance=body, schema=_schema("presentation.schema.json"))


def test_an_added_marker_on_the_ACTUAL_response_is_rejected(deployment):
    """The negative control for this file.

    If the schema stopped being closed, every validation above would be
    decorative. Re-introducing the exact key §4 removed must be a rejection.
    """
    body = copy.deepcopy(
        _get_read(deployment.client, deployment.token, deployment.ids.assessment_id).json()
    )
    body["scientific_read_arm"] = "B_PATIENT_B_SCIENTIFIC_RESEARCH_PRESENTATION"
    with pytest.raises(jsonschema.ValidationError) as caught:
        _validate(body)
    assert "scientific_read_arm" in str(caught.value)


# --------------------------------------------------------------------------- #
# 3. The gates on the path are real, not skipped
# --------------------------------------------------------------------------- #


def test_without_the_patient_b_grant_the_SAME_request_serves_status_only(deployment):
    """Removing only the grant flips the arm — so the route really evaluated it.

    This is what distinguishes "the route produced Arm B" from "the route always
    produces Arm B". Nothing else about the deployment changes.
    """
    with harness.write_transaction(deployment.database) as session:
        scope_module.revoke_grant(session, clock=deployment.clock)
    body = _get_read(
        deployment.client, deployment.token, deployment.ids.assessment_id
    ).json()
    assert body["schema_version"] == "cardioassist.term1.explanation_presentation/v1"
    assert body["patient_display_state"] == "STATUS_ONLY"


def test_the_patient_b_capability_is_minted_LIVE_and_bound_to_the_exact_triple(
    deployment,
):
    """The capability is bound to the triple it was MINTED for, and re-minted per read.

    An earlier version of this test asked ``issue_patient_b_capability`` for a
    deliberately wrong triple and expected the returned capability to refuse it.
    That test was wrong, and its failure was informative: no capability is stored
    anywhere. ``_patient_b_document`` mints one fresh, per read, already bound to
    the exact ``(assessment_id, snapshot_id, result_id)`` it just resolved. The
    capability therefore cannot be handed a different triple by a caller — there
    is no call site that could do it.

    So the exact-binding property is asserted where it actually lives: mint for the
    real triple, and confirm that capability refuses every neighbouring triple. That
    is the production object, not a stand-in.
    """
    from backend.app.term1 import actual_integration
    from backend.app.term1.tx import read_transaction

    with read_transaction(deployment.database) as session:
        from backend.app.term1 import models

        assessment = session.get(models.Assessment, deployment.ids.assessment_id)
        snapshot = session.get(models.AssessmentSnapshot, assessment.snapshot_id)
        result = actual_integration.result_view(session, assessment=assessment)
        tuple_real = (
            assessment.assessment_id,
            snapshot.snapshot_id,
            result["result_id"],
        )
        issued = scope_module.issue_patient_b_capability(
            session,
            assessment_id=tuple_real[0],
            snapshot_id=tuple_real[1],
            result_id=tuple_real[2],
        )
        assert issued is not None, "the grant should be live for this deployment"

        # The real triple passes.
        issued.assert_patient_b_scope(
            assessment_id=tuple_real[0],
            snapshot_id=tuple_real[1],
            result_id=tuple_real[2],
        )

        # Every neighbour is refused -- a swapped result, a swapped snapshot, and a
        # swapped assessment.
        for index in range(3):
            neighbour = list(tuple_real)
            neighbour[index] = str(uuid.uuid4())
            with pytest.raises(scope_module.PatientBScopeRefused):
                issued.assert_patient_b_scope(
                    assessment_id=neighbour[0],
                    snapshot_id=neighbour[1],
                    result_id=neighbour[2],
                )


def test_a_wrong_owner_cannot_reach_the_arm_b_body(deployment):
    """Non-enumeration is preserved on the real route even with a live grant.

    A second patient is registered for real and must not be able to read this
    assessment. The response must be indistinguishable from "does not exist".
    """
    other_token = _second_patient_token(deployment)
    response = _get_read(deployment.client, other_token, deployment.ids.assessment_id)
    assert response.status_code in (403, 404), response.text
    serialized = json.dumps(response.json())
    assert "feature_cards" not in serialized
    assert "SCIENTIFIC_RESEARCH_ONLY" not in serialized


def test_a_wrong_ROLE_cannot_reach_the_arm_b_body(deployment):
    """The route is patient-only; a doctor session must be refused."""
    doctor_token = _login_as(
        deployment.app, deployment.client, deployment.ids.doctor_user_id, DOCTOR_PASSWORD
    )
    response = _get_read(
        deployment.client, doctor_token, deployment.ids.assessment_id
    )
    assert response.status_code in (403, 404), response.text
    assert "SCIENTIFIC_RESEARCH_ONLY" not in json.dumps(response.json())


def _second_patient_token(deployment) -> str:
    """A SECOND, genuinely seeded patient, with its own real login session.

    Seeded through the same accepted chain helper the primary patient uses, so the
    actor is a real row set in the same disposable database rather than an invented
    identity or a hand-made token.
    """
    other_ids = harness._ids()
    harness._seed_chain(deployment.database, clock=deployment.clock, ids=other_ids)
    return _login_as(
        deployment.app, deployment.client, other_ids.patient_user_id, OTHER_PASSWORD
    )
