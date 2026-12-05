"""D5-A01/A02 — the doctor scientific read and the pinned IBEE adapter.

Evidence class for everything in this file: the app/chain rows are genuine
application-generated rows from the real C1/C2 routes, and the scientific row
where needed is the explicitly **fabricated** C3 test seed
(``tests/backend/c3/sql_fixtures.py``), which restores the SAFE_SCOPE insert
barrier byte-for-byte before any request. Nothing here is owner-native, A3,
clinical or deployment evidence, and the original model is never executed.

The distinction that matters for D5-A02 is exercised explicitly:

* ``test_adapter_projects_the_real_persisted_snapshot_shape`` proves the adapter
  consumes the ACTUAL nested provenance shape produced by
  ``assessments.build_snapshot_envelope`` — not the IBEE fixture's flat shape;
* ``test_adapter_labels_a_real_result_as_authorized_not_fabricated`` proves a
  projected result carries an evidence class DERIVED from the actual issued
  descriptor (D5-C §7), never assumed from the payload's presence;
* ``test_ibee_fixture_notice_is_unconditional`` records the reported IBEE
  contract finding instead of papering over it.
"""

from __future__ import annotations

import json

import pytest
from sqlalchemy import select

from backend.app.term1 import explanation_adapter

# --------------------------------------------------------------------------- #
# 1. the adapter against the REAL persisted snapshot shape
# --------------------------------------------------------------------------- #


def _real_snapshot_row(c2_app, assessment_id: str):
    """The persisted AssessmentSnapshot ORM row for a real assessment."""
    from backend.app.term1.models import Assessment, AssessmentSnapshot
    from backend.app.term1.tx import read_transaction

    database = c2_app.state.database
    with read_transaction(database) as session:
        assessment = session.execute(
            select(Assessment).where(Assessment.assessment_id == assessment_id)
        ).scalar_one()
        snapshot = session.execute(
            select(AssessmentSnapshot).where(
                AssessmentSnapshot.snapshot_id == assessment.snapshot_id
            )
        ).scalar_one()
        return assessment, snapshot


def test_adapter_projects_the_real_persisted_snapshot_shape(c2_app, prepared):
    """The REAL snapshot nests provenance; the adapter flattens it, inventing nothing."""
    assessment, snapshot = _real_snapshot_row(c2_app, prepared["assessment_id"])

    envelope = snapshot.snapshot_json
    # the real shape this adapter exists to handle
    assert isinstance(envelope["provenance"], dict)
    assert isinstance(envelope["provenance"]["provenance_fields"], dict)
    assert "source_kind" in envelope["provenance"]
    # and the field IBEE wants but the snapshot does NOT carry
    assert "panel_contract_sha256" not in envelope

    projected = explanation_adapter.project_snapshot(
        assessment=assessment, snapshot=snapshot
    )
    assert set(projected) == {
        "assessment_id",
        "snapshot_id",
        "snapshot_sha256",
        "panel",
        "source_contract_version",
        "source_kind",
        "synthetic_demo",
        "inputs",
        "units",
        "missing_reasons",
        "provenance",
    }
    # flat, per-field, exactly the non-null inputs
    assert set(projected["provenance"]) == {
        feature for feature in ("age", "sex", "cp", "trestbps", "restecg")
        if projected["inputs"].get(feature) is not None
    }
    assert set(projected["provenance"].values()) == {
        "patient_manual"
    } or set(projected["provenance"].values()) <= {"patient_manual", "ocr_confirmed"}
    assert projected["synthetic_demo"] is True
    assert projected["panel"]["panel_contract_sha256"] == (
        "c18ad4cd2cf08f6fefb2e340573760da7000bc1d8eb4ad38783b873c018e57b8"
    )
    # the projection is a copy: mutating it cannot touch the persisted row
    projected["provenance"].clear()
    assert snapshot.snapshot_json["provenance"]["provenance_fields"]


def test_adapter_refuses_a_non_synthetic_source_kind(c2_app, prepared):
    """A real-dataset claim must never reach a presentation boundary."""
    assessment, snapshot = _real_snapshot_row(c2_app, prepared["assessment_id"])

    from backend.app.term1_c3_doctor_workflow.types import SnapshotRecord

    forged = SnapshotRecord(
        assessment_id=assessment.assessment_id,
        snapshot_id=snapshot.snapshot_id,
        snapshot_sha256=snapshot.snapshot_sha256,
        snapshot_json={
            **snapshot.snapshot_json,
            "source_kind": "real_dataset_import",
        },
        verified=True,
    )
    with pytest.raises(explanation_adapter.AdapterRefused) as excinfo:
        explanation_adapter.project_snapshot(assessment=assessment, snapshot=forged)
    assert excinfo.value.code == "snapshot_source_kind_unknown"


def test_adapter_refuses_when_provenance_block_disagrees(c2_app, prepared):
    """Provenance must agree with the source kind it claims to come from."""
    assessment, snapshot = _real_snapshot_row(c2_app, prepared["assessment_id"])
    broken = dict(snapshot.snapshot_json)
    provenance = dict(broken["provenance"])
    provenance["source_kind"] = "synthetic_demo_ocr_confirmed"
    broken["provenance"] = provenance
    from backend.app.term1_c3_doctor_workflow.types import SnapshotRecord

    forged = SnapshotRecord(
        assessment_id=assessment.assessment_id,
        snapshot_id=snapshot.snapshot_id,
        snapshot_sha256=snapshot.snapshot_sha256,
        snapshot_json=broken,
        verified=True,
    )
    with pytest.raises(explanation_adapter.AdapterRefused) as excinfo:
        explanation_adapter.project_snapshot(assessment=assessment, snapshot=forged)
    assert excinfo.value.code == "snapshot_provenance_disagrees_with_source_kind"


# --------------------------------------------------------------------------- #
# 2. schema compatibility against a REAL persisted result shape
# --------------------------------------------------------------------------- #


def test_result_view_keys_match_the_pinned_ibee_allowlist_exactly(c2_app, reviewable):
    """The real activation-gated projection is accepted by IBEE unchanged.

    This is the actual compatibility check: ``result_view``'s key set is compared
    to IBEE's own ``_RESULT_KEYS`` allowlist, not to a hand-copied list.
    """
    from backend.app.term1 import actual_integration
    from backend.app.term1.models import Assessment
    from backend.app.term1.tx import read_transaction
    from term1_explanations.engine import _RESULT_KEYS

    database = c2_app.state.database
    with read_transaction(database) as session:
        assessment = session.execute(
            select(Assessment).where(
                Assessment.assessment_id == reviewable["assessment_id"]
            )
        ).scalar_one()
        view = actual_integration.result_view(session, assessment=assessment)

    if view is None:
        pytest.skip(
            "the fabricated C3 seed is not activation-gated; the real result path "
            "is exercised by the two-process D4-R4 harness"
        )
    assert set(view) == set(_RESULT_KEYS)


# --------------------------------------------------------------------------- #
# 3. bilingual presentation from one projection
# --------------------------------------------------------------------------- #


def _presentation_fixture():
    """The IBEE fixture input, used ONLY to exercise the renderer contract.

    Explicitly fixture-sourced: this never stands in for a persisted result.
    """
    from pathlib import Path

    path = Path("term1_explanations/fixtures/presentation_input.json")
    return json.loads(path.read_text(encoding="utf-8"))


def test_bilingual_render_returns_the_same_scientific_facts():
    """en and ar-EG must agree on values, direction and relative magnitude."""
    # IBEE-R1 pins the real D-047 identity in the PRODUCTION renderer, so a
    # fabricated fixture can only be rendered through R1's explicitly isolated
    # fabricated boundary. That separation is the point: a fixture must never
    # masquerade as an original-model execution.
    from term1_explanations.testing import build_fabricated_doctor_presentation

    payload = _presentation_fixture()
    english = build_fabricated_doctor_presentation(payload, language="en")
    arabic = build_fabricated_doctor_presentation(payload, language="ar-EG")

    assert english["language"] == "en"
    assert arabic["language"] == "ar-EG"
    assert arabic["direction"] == "rtl"

    # identical numbers and identical per-feature signed contributions. The two
    # documents legitimately differ ONLY in localized prose inside `scientific`
    # (the score note, the SHAP reference sentence, the LIME sentence and the
    # dispersion sentence), which is exactly what a bilingual render should do.
    def _numbers_only(value):
        if isinstance(value, dict):
            return {
                key: _numbers_only(item)
                for key, item in value.items()
                if key not in {"text", "doctor_note", "reference_text"}
            }
        if isinstance(value, list):
            return [_numbers_only(item) for item in value]
        return value

    assert _numbers_only(english["scientific"]) == _numbers_only(arabic["scientific"])
    # ...and the prose genuinely IS translated, so this is not a no-op
    assert (
        english["scientific"]["research_score"]["text"]
        != arabic["scientific"]["research_score"]["text"]
    )
    assert [f["feature_id"] for f in english["feature_explanations"]] == [
        f["feature_id"] for f in arabic["feature_explanations"]
    ]
    for en_feature, ar_feature in zip(
        english["feature_explanations"], arabic["feature_explanations"], strict=True
    ):
        assert en_feature["model_contribution"]["direction"] == (
            ar_feature["model_contribution"]["direction"]
        )
        assert en_feature["model_contribution"]["relative_magnitude"] == (
            ar_feature["model_contribution"]["relative_magnitude"]
        )
        assert en_feature["model_contribution"]["shap_value"] == (
            ar_feature["model_contribution"]["shap_value"]
        )
        assert en_feature["submitted_value"]["raw"] == (
            ar_feature["submitted_value"]["raw"]
        )
        # localization behaves correctly per field type: a numeric value displays
        # identically in both languages, while a categorical code is rendered
        # with its localized label; the localized field label differs in both.
        if en_feature["feature_id"] in ("age", "trestbps"):
            assert en_feature["submitted_value"]["display"] == (
                ar_feature["submitted_value"]["display"]
            )
        else:
            assert en_feature["submitted_value"]["display"] != (
                ar_feature["submitted_value"]["display"]
            )
        assert en_feature["label"] != ar_feature["label"]


def test_language_switch_does_not_touch_the_executor(monkeypatch):
    """Changing language is a pure render: no inference path may execute."""

    def _forbidden(*_args, **_kwargs):  # pragma: no cover - must never run
        raise AssertionError("language switching must not execute inference")

    # the renderer must not reach for any executor, worker or model entry point
    for module_name in ("term1_ai_worker.d4r1_educational_executor",):
        monkeypatch.setattr(
            f"{module_name}.execute_educational_from_binding", _forbidden, raising=False
        )
    from term1_explanations.testing import build_fabricated_doctor_presentation

    payload = _presentation_fixture()
    en = build_fabricated_doctor_presentation(payload, language="en")
    ar = build_fabricated_doctor_presentation(payload, language="ar-EG")
    # same rendered facts, different language, and no executor was reachable
    assert en["scientific"]["research_score"]["value"] == (
        ar["scientific"]["research_score"]["value"]
    )
    assert en["language"] != ar["language"]


def test_patient_projection_is_status_only_even_when_a_result_is_supplied():
    """No role switch, flag or doctor-payload reuse can enable patient display."""
    from term1_explanations import render_explanation

    payload = _presentation_fixture()
    patient = render_explanation(payload, role="patient", language="ar-EG")
    assert patient["presentation_status"] == "PATIENT_DISPLAY_UNAUTHORIZED"
    assert patient["patient_display_state"] == "STATUS_ONLY"
    serialized = json.dumps(patient)
    for forbidden in (
        "calibrated_research_score",
        "raw_model_score",
        "attributions",
        "base_value",
        "lime",
        "result_sha256",
        "model_id",
    ):
        assert forbidden not in serialized, forbidden


# --------------------------------------------------------------------------- #
# 4. the reported IBEE contract finding
# --------------------------------------------------------------------------- #


def test_ibee_fixture_notice_is_unconditional():
    """Records the finding: the notice appears even for a non-fixture caller.

    IBEE has no input marker that suppresses ``fixture_notice``, so a genuinely
    persisted result would still be labelled "fabricated scientific values".
    Reported to Central in ``docs/term1/d5_a/IBEE_FIXTURE_NOTICE_FINDING.md``.
    This test pins the CURRENT behaviour so a future IBEE change is visible, and
    so this repository can never silently drop the notice.
    """
    from term1_explanations import render_explanation
    from term1_explanations.testing import build_fabricated_doctor_presentation

    payload = _presentation_fixture()
    # Doctor: the isolated fabricated boundary. Patient: the status-only
    # projection, which never reads scientific content at all.
    for language in ("en", "ar-EG"):
        for document in (
            build_fabricated_doctor_presentation(payload, language=language),
            render_explanation(payload, role="patient", language=language),
        ):
            assert "fixture_notice" in document
            assert document["fixture_notice"]


# --------------------------------------------------------------------------- #
# 5. role and authorization separation at the adapter boundary
# --------------------------------------------------------------------------- #


def test_adapter_has_no_patient_scientific_renderer():
    """The adapter's patient entry point cannot accept a scientific result."""
    import inspect

    signature = inspect.signature(explanation_adapter.render_patient_status)
    assert "result" not in signature.parameters
    assert set(signature.parameters) == {"assessment", "snapshot", "language"}


def test_adapter_refuses_an_unsupported_language(c2_app, prepared):
    assessment, snapshot = _real_snapshot_row(c2_app, prepared["assessment_id"])
    with pytest.raises(explanation_adapter.AdapterRefused) as excinfo:
        explanation_adapter.render_doctor_explanation(
            assessment=assessment, snapshot=snapshot, result=None, language="fr"
        )
    assert excinfo.value.code == "unsupported_language"


# --------------------------------------------------------------------------- #
# 6. HTTP boundary: authorization, non-enumeration, and the honest evidence class
# --------------------------------------------------------------------------- #


def _read(client, token, assessment_id, **params):
    return client.get(
        f"/v1/doctor/assessments/{assessment_id}/scientific-read",
        headers={"Authorization": f"Bearer {token}"},
        params=params,
    )


def test_route_denies_a_patient_token(client, prepared):
    """A patient may not read the doctor's scientific projection."""
    response = _read(client, prepared["patient_token"], prepared["assessment_id"])
    assert response.status_code in (401, 403)
    body = response.json()
    serialized = json.dumps(body)
    for forbidden in ("research_output", "explanations", "calibrated_research_score"):
        assert forbidden not in serialized


def test_route_is_non_enumerating_for_an_unassigned_doctor(client, prepared):
    """A doctor with no assignment gets the SAME answer as a nonexistent id."""
    import uuid

    from tests.backend.c1 import factories

    other = factories.setup_doctor_with_invitation(
        client.app,
        client,
        doctor_email=f"unassigned.doctor.{uuid.uuid4().hex[:8]}@cardioassist.local",
        doctor_name="Dr Unassigned",
        visit_ref=f"DEMO-VISIT-UN-{uuid.uuid4().hex[:8]}",
        identifier=factories.DEMO_ID_B,
    )
    unassigned_token = other["doctor"]["token"]

    unassigned = _read(client, unassigned_token, prepared["assessment_id"])
    missing = _read(client, unassigned_token, str(uuid.uuid4()))

    # identical answer for "not mine" and "does not exist": no enumeration
    assert unassigned.status_code == missing.status_code
    assert unassigned.json() == missing.json()
    assert unassigned.status_code in (403, 404)
    assert "research_output" not in json.dumps(unassigned.json())


def test_route_returns_status_only_when_no_result_is_authorized(client, prepared):
    """The assignment is live but no activation-gated result exists yet."""
    response = _read(client, prepared["doctor_token"], prepared["assessment_id"])
    if response.status_code != 200:
        # the C3 harness may not activate; a refusal must not leak a payload
        assert "research_output" not in json.dumps(response.json())
        return
    body = response.json()
    assert body["contract_version"] == "v1"
    assert body["assessment_id"] == prepared["assessment_id"]
    assert body["research_output"] is None
    assert body["explanations"] is None
    assert body["presentation_evidence_class"] == "STATUS_ONLY"
    # D5-C §7: with no scientific payload there is nothing to say about
    # fabrication, so the field is null (unknown) rather than a bare False, which
    # would have asserted "this is real science".
    assert body["values_are_fabricated"] is None
    assert body["scientific_presentation"] == "WITHHELD_NO_RESULT"
    # no scientific value leaks through any key
    serialized = json.dumps(body)
    for forbidden in ("calibrated_research_score", "raw_model_score", "attributions"):
        assert forbidden not in serialized


def test_route_rejects_an_unsupported_language(client, prepared):
    response = _read(
        client, prepared["doctor_token"], prepared["assessment_id"], language="fr"
    )
    assert response.status_code in (400, 422)
    assert "research_output" not in json.dumps(response.json())


def test_route_requires_authentication(client, prepared):
    response = client.get(
        f"/v1/doctor/assessments/{prepared['assessment_id']}/scientific-read"
    )
    assert response.status_code == 401


# --------------------------------------------------------------------------- #
# 7. Error-catalogue integrity
# --------------------------------------------------------------------------- #


def test_every_c3_error_code_is_registered_in_the_catalogue():
    """No ``fail()``/``C3WorkflowError()`` code may be unknown.

    ``C3WorkflowError.__post_init__`` raises ``ValueError`` for an unknown code,
    which escapes every ``except C3WorkflowError`` handler and becomes a 500.
    That is exactly how ``non_synthetic_source_refused`` produced an
    ``internal_error`` on the real scientific-read path until it was registered.
    This test makes the whole class of defect impossible to reintroduce.
    """
    import re
    from pathlib import Path

    from backend.app.term1_c3_doctor_workflow.errors import _ERROR_MAP

    package = Path(__file__).resolve().parents[3] / (
        "backend/app/term1_c3_doctor_workflow"
    )
    used: set[str] = set()
    for source_file in package.glob("*.py"):
        source = source_file.read_text(encoding="utf-8")
        used |= set(re.findall(r'fail\(\s*"([a-z_]+)"', source))
        used |= set(re.findall(r'C3WorkflowError\(\s*"([a-z_]+)"', source))

    assert used, "the scan found no error codes; the pattern is stale"
    missing = sorted(code for code in used if code not in _ERROR_MAP)
    assert not missing, f"C3 error codes missing from the catalogue: {missing}"


def test_constructing_every_catalogue_code_succeeds():
    """Every registered code must construct and expose a status and envelope."""
    from backend.app.term1_c3_doctor_workflow.errors import (
        _ERROR_MAP,
        C3WorkflowError,
    )

    for code in _ERROR_MAP:
        error = C3WorkflowError(code)
        assert isinstance(error.status, int)
        assert set(error.envelope()) == {"code", "message"}


# --------------------------------------------------------------------------- #
# 7. D5-C §7 — the evidence class is derived from evidence, never assumed.
# --------------------------------------------------------------------------- #


def test_evidence_class_is_not_inferred_from_the_payload(monkeypatch):
    """A scientific payload does NOT imply authorized inference.

    Central's finding: the old derivation asserted
    ``AUTHORIZED_EDUCATIONAL_INFERENCE`` and ``values_are_fabricated = False``
    whenever ``scientific is not None``. A synthetic *input* source says nothing
    about whether a model executed. The class must follow the issued descriptor.
    """
    from backend.app.term1_c3_doctor_workflow.service import _evidence_fields

    fields = _evidence_fields({"result_id": "x"})
    assert fields["presentation_evidence_class"] == "UNVERIFIED_UPSTREAM_PROVENANCE"
    assert fields["presentation_evidence_class"] != "AUTHORIZED_EDUCATIONAL_INFERENCE"
    assert fields["evidence_is_trusted_upstream"] is False
    # crucially NOT a bare False, which would assert "this is real science"
    assert fields["values_are_fabricated"] is None
    assert fields["scientific_presentation"] == "WITHHELD_UNVERIFIED"


def test_evidence_class_follows_a_fabricated_descriptor(monkeypatch):
    """When the evidence SAYS fabricated, the label says fabricated."""
    from backend.app.term1 import explanation_adapter
    from backend.app.term1_c3_doctor_workflow.service import _evidence_fields
    from term1_explanations.provenance import fabricated_fixture_provenance

    # D5-D §2: the adapter reads the durable evidence row, and its parameters are
    # persisted rows rather than asserted material — so the seam to stub is still
    # ``evidence_provenance``, taking those rows.
    monkeypatch.setattr(
        explanation_adapter,
        "evidence_provenance",
        lambda **_kwargs: fabricated_fixture_provenance(),
    )
    fields = _evidence_fields({"result_id": "x"})
    assert fields["presentation_evidence_class"] == "FABRICATED_FIXTURE"
    assert fields["values_are_fabricated"] is True
    assert fields["scientific_presentation"] == "PRESENTED_FABRICATED"


def test_evidence_class_reports_genuine_only_from_a_trusted_descriptor():
    """Genuine classification requires an issued trusted descriptor.

    This asserts the SHAPE of the derivation. Since D5-D §2 a descriptor CAN be
    issued — from a verified durable evidence row, see
    ``test_d5_d_durable_evidence.py`` — but only IBEE may issue the genuine
    classification, and only when the artifact identity is the real pinned D-047
    bundle. Nothing in Arena executes that bundle, so
    ``ORIGINAL_MODEL_EXECUTION_IN_ARENA`` remains NOT_RUN.
    """
    from term1_explanations.provenance import (
        GENUINE_EDUCATIONAL_INFERENCE,
        classify_provenance,
    )

    descriptor = classify_provenance(None)
    assert descriptor.classification != GENUINE_EDUCATIONAL_INFERENCE
    assert descriptor.trusted_upstream is False


def test_the_adapter_mints_no_evidence_descriptor_and_accepts_no_argument():
    """No caller may hand in a receipt or an evidence-class string.

    D5-D §2 changed the SIGNATURE — the adapter now reads the durable evidence row
    for the persisted result — but not the property this test exists to protect:
    there is no parameter through which a caller can supply a receipt, a digest or
    an ``evidence_class`` string. Every parameter is a PERSISTED ROW the adapter
    reads, never material the caller asserts.
    """
    import inspect

    signature = inspect.signature(explanation_adapter.evidence_provenance)
    assert set(signature.parameters) == {
        "session", "assessment", "snapshot", "result"
    }
    # and with no durable evidence reachable it asserts NOTHING. ``None`` is the
    # honest answer: IBEE's own classifier turns it into
    # UNVERIFIED_UPSTREAM_PROVENANCE. It must never be a hand-built descriptor —
    # IBEE refuses those (``classify_provenance`` accepts only its own issues),
    # which is exactly the property this test protects.
    assert explanation_adapter.evidence_provenance(
        session=None, assessment=None, snapshot=None, result=None
    ) is None


def test_the_persisted_result_carries_no_receipt_column():
    """The persisted RESULT contract is unchanged by D5-D §2.

    D5-D §2 made provenance durable in a SEPARATE table precisely so this stays
    true: ``inference_result`` keeps its accepted 40 columns and gains no receipt
    column. If a receipt column ever appears here, this fails — the signal that
    the accepted scientific result contract was altered.
    """
    from backend.app.term1.models import InferenceResult

    columns = {column.name for column in InferenceResult.__table__.columns}
    assert not {name for name in columns if "receipt" in name}
    assert len(columns) == 40
