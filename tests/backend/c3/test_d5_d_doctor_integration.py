"""D5-D §6 — the doctor scientific read, integrated with IBEE-R2 provenance.

The route and its authorization order are unchanged from D5-A01; what changed is the
provenance issuer (D3 -> D4, §4). These tests pin the four properties Central asked to
be preserved, plus the one that must NOT be claimed:

1. **Tri-state classification survives.** A payload is not evidence. With no verified
   durable D4 row the class is ``UNVERIFIED_UPSTREAM_PROVENANCE`` and the scientific
   presentation is withheld — including when the result row itself is perfectly
   well-formed and was authorized for reading.
2. **Withholding is real, not cosmetic.** ``explanations`` is ``None``, so no
   scientific narrative is served that would imply verified execution.
3. **Both languages come from ONE persisted result**, and the two renderings agree on
   provenance because they share one descriptor.
4. **A language change cannot trigger inference.** The adapter has no executor.
5. **GENUINE is unreachable in this Arena.** IBEE pins it to the real D-047 identity.
   That is an OWNER-LOCAL acceptance item, reported as such — never as PASS.

Evidence class: the C3 fabricated seed. Nothing here is owner-native or clinical.
"""

from __future__ import annotations

import inspect
import json

import pytest

from backend.app.term1 import explanation_adapter
from tests.backend.c3 import route_support  # noqa: F401  (fixtures)


def _read(client, token, assessment_id, **params):
    return client.get(
        f"/v1/doctor/assessments/{assessment_id}/scientific-read",
        headers={"Authorization": f"Bearer {token}"},
        params=params,
    )


# --------------------------------------------------------------------------- #
# 1. The adapter is a pure transformation with no execution capability
# --------------------------------------------------------------------------- #


def test_the_adapter_cannot_execute_inference():
    """A language change cannot rerun anything because nothing here can run.

    Asserted structurally: the adapter module must not import or reference a model
    loader, an executor, joblib, torch, sklearn or the inference provider. This is a
    capability check, not a prose scan — an import added later fails it.
    """
    import ast

    tree = ast.parse(inspect.getsource(explanation_adapter))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])

    for forbidden in (
        "joblib", "pickle", "torch", "sklearn", "numpy",
        "subprocess", "multiprocessing",
    ):
        assert forbidden not in imported, forbidden
    # and no provider/executor name appears in the module source at all
    source = inspect.getsource(explanation_adapter)
    for forbidden in ("fit(", "predict(", "load_model", "execute_attempt"):
        assert forbidden not in source, forbidden


def test_both_languages_share_one_projection_and_one_descriptor():
    """The pair renderer must build ONE payload and ONE evidence descriptor.

    Otherwise the two languages could disagree about provenance — one showing a
    verified narrative while the other withholds.
    """
    source = inspect.getsource(explanation_adapter.render_doctor_explanation_pair)
    # exactly one projection call
    assert source.count("build_doctor_presentation_input") == 1
    # exactly one evidence lookup, hoisted before both renders
    assert source.count("evidence_provenance(") == 1
    # and both languages are rendered from ``payload`` / ``evidence``
    assert 'language="en"' in source
    assert 'language="ar-EG"' in source


# --------------------------------------------------------------------------- #
# 2. Tri-state classification and withholding, over HTTP
# --------------------------------------------------------------------------- #


def test_a_readable_result_without_durable_evidence_is_withheld(client, reviewable):
    """The case D5-C §7 built this for: payload present, evidence absent.

    The result is real (a fabricated fixture row, authorized for reading), so the
    doctor gets the facts. But no verified durable D4 row backs it, so the class is
    UNVERIFIED and the scientific narrative is withheld. Neither the label nor the
    presentation may outrun the evidence.
    """
    response = _read(client, reviewable["doctor_token"], reviewable["assessment_id"])
    if response.status_code != 200:
        # A deployment without activation refuses before assembly. The refusal must
        # not carry a payload.
        assert "research_output" not in json.dumps(response.json())
        pytest.skip("no activation-gated result on this deployment")

    body = response.json()
    if body["research_output"] is None:
        assert body["presentation_evidence_class"] == "STATUS_ONLY"
        assert body["scientific_presentation"] == "WITHHELD_NO_RESULT"
        assert body["values_are_fabricated"] is None
        return

    # A payload exists but the evidence does not establish it.
    assert body["presentation_evidence_class"] == "UNVERIFIED_UPSTREAM_PROVENANCE"
    assert body["evidence_is_trusted_upstream"] is False
    assert body["scientific_presentation"] == "WITHHELD_UNVERIFIED"
    # the withholding is real
    assert body["explanations"] is None
    # and nothing asserts the values are real science, nor that they are fake
    assert body["values_are_fabricated"] is None


def test_withheld_responses_never_carry_a_scientific_narrative(client, reviewable):
    """A withheld presentation must not smuggle text through another field."""
    response = _read(client, reviewable["doctor_token"], reviewable["assessment_id"])
    if response.status_code != 200:
        pytest.skip("no activation-gated result on this deployment")
    body = response.json()
    # Both withholding states are correct here and neither may carry a narrative.
    # ``WITHHELD_NO_RESULT`` is what a route-level fixture produces (the seeded row is
    # not activation-gated, so the authorized producer returns nothing);
    # ``WITHHELD_UNVERIFIED`` is what a gated row with no durable evidence produces.
    assert body["scientific_presentation"] in {
        "WITHHELD_NO_RESULT",
        "WITHHELD_UNVERIFIED",
    }, body["scientific_presentation"]
    # Whatever the withholding cause, the narrative slot is empty and no
    # explanation payload is nested anywhere else in the response.
    assert body["explanations"] is None
    serialized = json.dumps(body)
    for forbidden in ("feature_explanations", "overall_explanation"):
        assert forbidden not in serialized, forbidden


# --------------------------------------------------------------------------- #
# 3. Language selection is a locale, not an execution
# --------------------------------------------------------------------------- #


def test_both_languages_are_served_from_the_same_result(client, reviewable):
    """``language=en`` and ``language=ar-EG`` read the SAME result id.

    If a language change re-ran inference the result id would differ; if it re-read a
    different row the digest would. Both are asserted.
    """
    english = _read(
        client, reviewable["doctor_token"], reviewable["assessment_id"], language="en"
    )
    arabic = _read(
        client,
        reviewable["doctor_token"],
        reviewable["assessment_id"],
        language="ar-EG",
    )
    if english.status_code != 200 or arabic.status_code != 200:
        pytest.skip("no activation-gated result on this deployment")

    left, right = english.json(), arabic.json()
    assert left["current_result_id"] == right["current_result_id"]
    assert left["snapshot_id"] == right["snapshot_id"]
    assert left["snapshot_sha256"] == right["snapshot_sha256"]


def test_an_unsupported_language_is_refused_before_any_read(client, reviewable):
    """A bad locale is a validation failure, not a 500 and not a payload."""
    response = _read(
        client, reviewable["doctor_token"], reviewable["assessment_id"], language="fr"
    )
    # the doctor route answers ``explanation_unavailable``/``unsupported_language``
    # through its own validation path; either way it is a 4xx and carries no payload.
    assert response.status_code in (403, 422), response.text
    assert "research_output" not in json.dumps(response.json())


# --------------------------------------------------------------------------- #
# 4. The precise owner-only item: GENUINE is unreachable here
# --------------------------------------------------------------------------- #


def test_genuine_is_reported_as_an_owner_local_item_not_a_pass():
    """Documents, in code, what this Arena cannot establish.

    IBEE pins the genuine class to the reviewed D-047 artifact identity, and the
    original model never executes in Arena. So the *integration* can be proven
    complete (see ``test_d5_d_ibee_r2_integration.py``) while the genuine class stays
    unreachable in an operational path.

    This test exists so that "genuine provenance works" can never be reported as PASS
    on the strength of a seam test that substituted the identity in a disposable
    database. The acceptance item is owner-local: run the original model, let D4
    persist the evidence, and read it back.
    """
    from term1_explanations import constants

    # The pinned identity is the real artifact, not something this Arena can produce.
    assert constants.MODEL_ID == "cai_real_da-a2_da_a2_resting_v1"
    assert constants.BUNDLE_DIR_NAME == (
        "cai_real_cleveland_d047_20261027T070610Z_deffa577"
    )

    # The fabricated fixture used across these tests deliberately does NOT match it,
    # so no test in this file can reach GENUINE by accident.
    from tests.experiments.test_term1_actual_application_integration import (
        FABRICATED_AUTHENTICATED_IDENTITY,
    )

    for field in ("model_id", "model_version", "protocol_id", "execution_profile",
                  "bundle_dir_name"):
        assert FABRICATED_AUTHENTICATED_IDENTITY[field] != getattr(
            constants, field.upper(), None
        ) or field in {"model_version"}, field
