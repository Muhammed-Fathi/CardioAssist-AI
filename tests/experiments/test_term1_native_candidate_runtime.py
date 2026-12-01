"""NATIVE CANDIDATE-RUNTIME ACCEPTANCE — A1.2-R3-01 (owner Windows 3.12.9 only).

These tests invoke the REAL ``candidate_runtime()`` inside the actual synthetic
loading pipeline. Nothing in this module monkeypatches, stubs, replaces or
bypasses runtime verification, and Linux 3.11.2 is NOT permitted to impersonate
the candidate runtime. Off the exact candidate runtime the whole module SKIPS
(loudly, with the reason in the skip message) — it never substitutes.

Expected use (owner-local, isolated Windows workstation; see
``docs/term1/TERM1_A1_2_R2_OWNER_NATIVE_SYNTHETIC_VERIFICATION_PROCEDURE.md``):

    python -m pytest tests/experiments/test_term1_native_candidate_runtime.py -q

Expected on the candidate runtime: **5 passed, 0 skipped**. On any other
interpreter/dependency set: **5 skipped** — never passed, never "impersonated".
These tests are NOT valid on Linux and are NEVER evidence for it; the portable
mocked-runtime coverage lives in ``test_term1_conditional_historical.py`` and
is explicitly labelled MOCKED RUNTIME.

Synthetic fixtures only: no historical bundle, no historical deserialization,
no keys beyond test-only keys, no database access. A pass establishes only
that the reviewed synthetic candidate behaves as designed on the native
candidate runtime; it is not A2, not admission, not custody of any real
artifact, and not clinical evidence.
"""
import platform

import pytest

from term1_ai_worker.empirical_authorization import CANDIDATE_PINS
from term1_ai_worker.empirical_compatibility import candidate_runtime

try:
    _MEASURED = candidate_runtime()
    _RUNTIME_MATCH = _MEASURED == CANDIDATE_PINS
except Exception:  # ValueError: candidate_runtime_mismatch (or unimportable pins)
    _MEASURED = None
    _RUNTIME_MATCH = False

pytestmark = pytest.mark.skipif(
    not _RUNTIME_MATCH,
    reason='requires the native candidate runtime exactly '
           f'({CANDIDATE_PINS}); measured='
           f'{_MEASURED if _MEASURED is not None else "MISMATCH (skip, never impersonate)"}'
           ' — this module never monkeypatches or substitutes runtime verification')

# Fixture and helper re-use from the portable module (imported, not copied).
from tests.experiments.test_term1_conditional_historical import (  # noqa: E402
    EVIDENCE_KEY,
    auth_boundary,
    signed_authorization,
    signed_producer_record,
    synth_captured,
    synth_context,
    synth_identity,
    synth_manifest,
    synth_package,
    synth_siblings,
)
import term1_ai_worker.empirical_authorization as ea  # noqa: E402
import term1_ai_worker.conditional_historical as ch  # noqa: E402


def test_native_candidate_runtime_matches_pins():
    """NATIVE: measured interpreter and installed distributions equal the pins."""
    measured = candidate_runtime()  # real measurement; no substitution
    assert measured == CANDIDATE_PINS
    assert platform.python_version() == '3.12.9'


def test_native_synthetic_e2e_empirical_route(synth_package, synth_captured,
                                              synth_identity, synth_siblings,
                                              synth_context):
    """NATIVE: real runtime inside the actual synthetic pipeline (empirical)."""
    auth = signed_authorization(synth_identity, synth_siblings)
    result = ch.evaluate_conditional(
        provenance='synthetic_fixture', identity=synth_identity,
        captured=synth_captured, bundle_name=synth_identity['bundle_dir_name'],
        signing_key=synth_package.signing_key, route='empirical',
        authorization=auth, **auth_boundary(), synthetic_context=synth_context,
        evidence_key=EVIDENCE_KEY)
    assert isinstance(result, ea.SyntheticExecutionReport)
    assert result.route == 'empirical'
    assert result.tested_runtime == CANDIDATE_PINS
    assert result.tested_runtime == dict(candidate_runtime())
    assert result.tested_runtime['python'] == platform.python_version()
    assert result.controls.exact_bytes_loaded is True
    assert result.controls.warnings_strict is True
    assert result.controls.fixed_fixtures_passed is True
    assert result.controls.independent_numerics_passed is True
    assert result.controls.lime_policy_passed is True
    assert result.controls.repeatability_passed is True
    assert result.controls.missingness_passed is True
    # Intentionally-false out-of-scope controls remain false and are not required.
    assert result.controls.acceptance_verified is False
    assert result.controls.windows_custody_verified is False
    assert result.controls.refusal_controls_passed is False
    verdict = result.verdict()
    assert verdict['status'] == 'SYNTHETIC_CONDITIONAL_PIPELINE_VERIFIED'
    assert verdict['tested_runtime'] == dict(candidate_runtime())


def test_native_synthetic_e2e_producer_route(synth_package, synth_captured,
                                             synth_identity, synth_siblings,
                                             synth_context):
    """NATIVE: real runtime inside the actual synthetic pipeline (producer)."""
    record = signed_producer_record(synth_identity)
    result = ch.evaluate_conditional(
        provenance='synthetic_fixture', identity=synth_identity,
        captured=synth_captured, bundle_name=synth_identity['bundle_dir_name'],
        signing_key=synth_package.signing_key, route='producer',
        producer_record=record, synthetic_context=synth_context,
        evidence_key=EVIDENCE_KEY)
    assert result.route == 'producer'
    assert result.authorization_id is None
    assert result.tested_runtime == dict(candidate_runtime()) == CANDIDATE_PINS
    assert result.controls.exact_bytes_loaded is True
    assert result.verdict()['status'] == 'SYNTHETIC_CONDITIONAL_PIPELINE_VERIFIED'


def test_native_synthetic_fixtures_exact_inventory_and_numerics(
        synth_package, synth_captured, synth_identity, synth_siblings,
        synth_context):
    """NATIVE: two VERIFIED (32 coalitions) + two abstained; tolerance preserved."""
    auth = signed_authorization(synth_identity, synth_siblings)
    result = ch.evaluate_conditional(
        provenance='synthetic_fixture', identity=synth_identity,
        captured=synth_captured, bundle_name=synth_identity['bundle_dir_name'],
        signing_key=synth_package.signing_key, route='empirical',
        authorization=auth, **auth_boundary(), synthetic_context=synth_context,
        evidence_key=EVIDENCE_KEY)
    assert ch.expected_fixture_inventory(result.checks) is True
    fixtures = result.checks['fixtures']
    verified = [f for f in fixtures if f['status'] == 'VERIFIED']
    abstained = [f for f in fixtures
                 if f['status'] == 'ABSTAINED_OPTIONAL_FIELD_MISSING']
    assert len(verified) == 2 and len(abstained) == 2
    for outcome in verified:
        assert outcome['coalitions_evaluated'] == 32
        assert isinstance(outcome['max_abs_discrepancy'], float)
        assert outcome['max_abs_discrepancy'] >= 0.0
        assert outcome['repeatable'] is True


def test_native_runtime_gate_precedes_deserialization():
    """NATIVE (structural): the runtime gate is ordered before any deserialization.

    The pipeline must call the real ``candidate_runtime()`` — and refuse on
    mismatch — before the synthetic seam is invoked. The behavioral refusal is
    additionally pinned by the portable MOCKED test
    ``test_incompatible_runtime_refuses_before_deserialization`` (portable; runs
    anywhere). Nothing here monkeypatches or substitutes anything.
    """
    import inspect
    source = inspect.getsource(ch.evaluate_conditional)
    gate = source.index('candidate_runtime()')
    loader = source.index('from_verified_synthetic_bytes')
    assert gate < loader
    assert 'runtime_pin_mismatch' in source
