"""URC §4 — the COMPLETE served response, validated against the unmodified schemas.

Why this file exists
--------------------
Central's finding: both authoritative IBEE presentation schemas are
``additionalProperties: false``, and neither declares ``scientific_read_arm``.
Arena 2's route appended that key to both arms. Every boundary was correct and the
client still had to reject the body — the contract was violated by the *adapter*,
not by the science.

These tests exist so that class of defect cannot recur unnoticed. They differ from
the neighbouring tests in one decisive way:

* they validate the **actual HTTP response body**, exactly as it goes on the wire;
* against the **unmodified** authoritative schema file, read from disk;
* they do **not** render a document separately, and they do **not** strip fields
  before validating. Stripping is what makes a test of this kind vacuous.

Arm A is exercised through the genuinely served endpoint on a disposable
deployment: no grant exists, so status-only is what an ordinary deployment returns.

Arm B cannot be reached on that deployment — that is the design, not a gap. It is
exercised through IBEE's established seam (the same
``build_patient_b_presentation`` call with the same trusted-capability and
D4-descriptor objects that the route uses), and the result is then validated as a
**complete HTTP response body**. This is CONTRACT VERIFICATION, not genuine
original-model evidence: the source is a fixture, and the test says so.

Evidence class: FABRICATED / DISPOSABLE. The original model is never executed and
no GENUINE evidence class is claimed anywhere in this file.
"""

from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import pytest

from backend.app.term1 import patient_scientific_read

ROOT = Path(__file__).resolve().parents[3]

#: The authoritative schemas, as shipped by IBEE-R2. Read from disk rather than
#: restated here: a copy in this file could drift from the thing being checked,
#: and the whole point is to validate against the real artifact.
SCHEMA_DIR = ROOT / "term1_explanations" / "schema"
SCHEMA_A_PATH = SCHEMA_DIR / "presentation.schema.json"
SCHEMA_B_PATH = SCHEMA_DIR / "patient_b.schema.json"

#: The two route paths that serve these bodies, for the error messages only.
ROUTE = "/v1/me/assessments/{assessment_id}/scientific-read"


def _schema(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _validate(document: dict, schema_path: Path) -> None:
    """Validate a COMPLETE body. No pruning, no reshaping, no leniency."""
    schema = _schema(schema_path)
    jsonschema.validate(instance=document, schema=schema)


def _read(client, token, assessment_id, **params):
    return client.get(
        f"/v1/me/assessments/{assessment_id}/scientific-read",
        headers={"Authorization": f"Bearer {token}"},
        params=params,
    )


# --------------------------------------------------------------------------- #
# 0. The premise: the schemas really are closed, and really lack the marker
# --------------------------------------------------------------------------- #


def test_the_authoritative_schemas_are_closed_and_do_not_declare_the_marker():
    """If this ever fails, the §4 correction has been silently undone.

    Either the schema grew an open ``additionalProperties`` (forbidden: it would
    let an adapter smuggle arbitrary fields to a client) or it started declaring
    ``scientific_read_arm`` (which would be a change to the authoritative IBEE
    contract, and it was never the adapter's to make).
    """
    for path in (SCHEMA_A_PATH, SCHEMA_B_PATH):
        schema = _schema(path)
        assert schema["additionalProperties"] is False, path.name
        assert "scientific_read_arm" not in schema["properties"], path.name


def test_both_schemas_pin_a_distinct_schema_version_const():
    """The arms must remain distinguishable WITHOUT a bespoke marker.

    This is the property that makes the §4 fix safe rather than merely compliant:
    dropping the marker is only acceptable because the schemas already carry a
    decisive discriminator of their own.
    """
    version_a = _schema(SCHEMA_A_PATH)["properties"]["schema_version"]["const"]
    version_b = _schema(SCHEMA_B_PATH)["properties"]["schema_version"]["const"]
    assert version_a != version_b
    assert version_a == patient_scientific_read.ARM_STATUS_ONLY
    assert version_b == patient_scientific_read.ARM_PATIENT_B


# --------------------------------------------------------------------------- #
# 1. Arm A — the COMPLETE body from the ACTUAL served endpoint
# --------------------------------------------------------------------------- #


def test_the_served_status_only_body_validates_against_the_unmodified_schema(
    client, prepared
):
    """The regression Central found, asserted at the wire.

    Before the §4 correction this body carried ``scientific_read_arm`` and failed
    validation with ``Additional properties are not allowed``. The assertion below
    is on the whole response object, so any undeclared key fails here.
    """
    response = _read(client, prepared["patient_token"], prepared["assessment_id"])
    assert response.status_code == 200, response.text
    body = response.json()

    _validate(body, SCHEMA_A_PATH)

    # and specifically: the key that broke it is gone
    assert "scientific_read_arm" not in body
    # the arm is still identifiable, from the schema's own discriminator
    assert patient_scientific_read.arm_of(body) == patient_scientific_read.ARM_STATUS_ONLY
    assert body["patient_display_state"] == "STATUS_ONLY"


def test_the_served_status_only_body_is_schema_valid_in_both_languages(
    client, prepared
):
    for language, direction in (("en", "ltr"), ("ar-EG", "rtl")):
        response = _read(
            client,
            prepared["patient_token"],
            prepared["assessment_id"],
            language=language,
        )
        assert response.status_code == 200, response.text
        body = response.json()
        _validate(body, SCHEMA_A_PATH)
        assert body["language"] == language
        assert body["direction"] == direction


def test_the_served_bodies_do_not_validated_against_the_other_arm_schema(
    client, prepared
):
    """The union must be a genuine two-document union, not one document twice.

    Arm A must NOT validate against the R2 schema, and (in §2) arm B must not
    validate against the status-only schema. Without this pair the schemas could be
    so permissive that "both validate" would prove nothing.
    """
    response = _read(client, prepared["patient_token"], prepared["assessment_id"])
    body = response.json()
    with pytest.raises(jsonschema.ValidationError):
        _validate(body, SCHEMA_B_PATH)


# --------------------------------------------------------------------------- #
# 2. Arm B — the COMPLETE body, via IBEE's established seam
# --------------------------------------------------------------------------- #


def _arm_b_body(language: str = "en") -> dict:
    """Render arm B through the seam the route itself uses.

    ``build_patient_b_presentation`` is called with exactly the three things the
    route supplies: a source document, a trusted capability, and a D4 evidence
    descriptor. The objects come from IBEE's own R2 test seam, which is why this is
    contract verification on explicitly isolated material and NOT a claim that a
    real model ran.

    CONTRACT VERIFICATION — NOT GENUINE EVIDENCE.
    """
    import sys

    sys.path.insert(0, str(ROOT))
    from term1_explanations.patient_b import build_patient_b_presentation
    from tests.term1_explanations.test_patient_b_r2 import (
        TrustedArena2Grant,
        genuine_d4,
        production_source,
    )

    source = production_source()
    return build_patient_b_presentation(
        source,
        language=language,
        authorization=TrustedArena2Grant(),
        provenance=genuine_d4(source),
    )


def test_the_arm_b_complete_body_validates_against_the_unmodified_schema():
    """The half of Central's finding that no existing test covered.

    Arm B was never exercised over HTTP at all, so its schema compatibility was
    unverified. The §4 fix had to remove the marker from *both* arms; this asserts
    the R2 half against the real schema file.
    """
    body = _arm_b_body()
    assert "scientific_read_arm" not in body
    _validate(body, SCHEMA_B_PATH)
    assert patient_scientific_read.arm_of(body) == patient_scientific_read.ARM_PATIENT_B
    assert body["presentation_status"] == "PATIENT_B_SCIENTIFIC_RESEARCH_PRESENTATION"
    assert body["patient_display_state"] == "SCIENTIFIC_RESEARCH_ONLY"


def test_the_arm_b_complete_body_validates_in_egyptian_arabic():
    body = _arm_b_body("ar-EG")
    _validate(body, SCHEMA_B_PATH)
    assert body["direction"] == "rtl"


def test_the_arm_b_body_does_not_validate_against_the_status_only_schema():
    body = _arm_b_body()
    with pytest.raises(jsonschema.ValidationError):
        _validate(body, SCHEMA_A_PATH)


def test_an_added_marker_makes_the_body_invalid():
    """The negative control, so the two passing tests above mean something.

    Re-introducing the exact key the adapter used to append must reproduce the
    client-side rejection Central described. If this test ever passes without
    raising, ``additionalProperties: false`` has stopped doing its job and every
    other test in this file became decorative.
    """
    body = _arm_b_body()
    body["scientific_read_arm"] = "A_STATUS_ONLY"
    with pytest.raises(jsonschema.ValidationError) as caught:
        _validate(body, SCHEMA_B_PATH)
    assert "scientific_read_arm" in str(caught.value)


# --------------------------------------------------------------------------- #
# 3. The discriminators cannot disagree with the arm they claim
# --------------------------------------------------------------------------- #


def test_arm_of_refuses_an_unrecognised_schema_version():
    with pytest.raises(patient_scientific_read.PatientLeakageRefused):
        patient_scientific_read.arm_of({"schema_version": "something/v9"})


def test_arm_of_refuses_disagreeing_arm_b_discriminators():
    """A body that says 'R2' while contradicting its own status is malformed.

    The schema pins all three to consts, so this cannot arise from the renderer;
    the guard exists for the wiring, which is where hand-assembled documents would
    originate.
    """
    body = _arm_b_body()
    body["patient_display_state"] = "STATUS_ONLY"
    with pytest.raises(patient_scientific_read.PatientLeakageRefused):
        patient_scientific_read.arm_of(body)
