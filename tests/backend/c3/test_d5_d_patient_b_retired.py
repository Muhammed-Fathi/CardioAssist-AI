"""D5-C Patient B candidate tests — SUPERSEDED by D5-D §5.

Central found the module these tests exercise is not the requested renderer: it
reads ``shap.contributions`` instead of IBEE's ``shap.attributions``, duplicates
attribution ranking, and lacks the contract's bilingual medical text.

The replacement and its tests are ``test_d5_d_patient_b_projection.py``, which
validates against IBEE's ACTUAL ``patient_b_proposed.schema.json``.

Only one property from this file is still worth keeping, and it is kept here: that
the retired module stays unroutable. The rest is removed rather than left green,
because a green test over a superseded renderer would imply it is still the
contract.
"""

from __future__ import annotations

import inspect

import pytest

from backend.app.term1 import openapi
from backend.app.term1 import patient_b_candidate as retired


def test_the_retired_candidate_is_still_unroutable():
    """No served operation may reference the superseded module."""
    paths = [str(item) for item in openapi.SERVED_OPERATIONS]
    assert not any("patient" in path.lower() and "b" in path.lower() for path in paths)
    assert not hasattr(retired, "ROUTE")


def test_the_retired_candidate_cannot_mint_authorization():
    """The old module must not become a second gate by accident."""
    source = inspect.getsource(retired)
    assert "patient_display_b_not_authorized" in source
    # no served route, no grant writer
    assert "INSERT INTO" not in source


def test_the_replacement_is_the_contract_validated_projection():
    """The authoritative module exists and is schema-validated elsewhere."""
    from backend.app.term1 import patient_b_projection

    assert hasattr(patient_b_projection, "build_patient_b_projection")
    assert hasattr(patient_b_projection, "patient_b_authorization")
    with pytest.raises(patient_b_projection.PatientBFRefused):
        patient_b_projection.build_patient_b_projection(
            authorization=None, result=None, snapshot_inputs=None,
            assessment={}, language="en",
        )
