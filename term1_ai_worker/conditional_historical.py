"""Conditional owner-local historical bundle verification — A1.2 interfaces.

This module wires the *already reviewed building blocks* (authenticated capture
verification, source-to-stage byte comparison, strict proposed-schema parsers,
exact runtime pins, warnings-strict deserialization scope, independent numerical
checks, LIME quality withholding, repeatability/missingness verdicts) into a
single fail-closed conditional architecture for the bounded historical bundle.

Hard boundaries, unchanged by this module:

* It never accesses the historical bundle, keys or any private evidence; tests
  use fabricated synthetic fixtures and test-only signing keys only.
* The historical loading path remains fail-closed. ``provenance='historical_artifact'``
  refuses with ``historical_loading_not_ratified`` before any deserialization,
  in every environment, until a separately reviewed and separately ratified A1.2
  candidate or A2 procedure changes this. No caller flag, environment variable or
  keyword argument can open it.
* The production gates in ``verify_local_bundle`` (``producer_compatibility_unproven``,
  ``deserialization_custody_unproven``, ``verified_byte_loader_not_implemented``)
  are NOT modified, stubbed or bypassed by this module.
* Nothing here asserts historical producer versions or historical reproducibility;
  both remain ``UNPROVEN``. The empirical route, when ratified, proves only that
  the exact artifact works with the exact tested runtime.
* No database access, no runtime writes, no inference publication, no clinical
  claim. This module imports nothing from the backend.
"""
from __future__ import annotations

import contextlib
import hashlib
import warnings
from collections.abc import Mapping

from term1_ai_worker.captured_bundle import (
    SIBLINGS, QUARANTINE, CapturedBundleRefused, verify_captured_bytes)
from term1_ai_worker.staged_integrity import StagedIntegrityRefused, verify_source_and_stage
from term1_ai_worker.empirical_authorization import (
    CANDIDATE_PINS, parse_empirical_authorization_record)
from term1_ai_worker.producer_compatibility import (
    parse_producer_compatibility_record)

IDENTITY_KEYS = ('bundle_dir_name', 'manifest_sha256', 'source_sha256',
                 'model_id', 'model_version', 'protocol_id', 'execution_profile',
                 'panel_id', 'panel_version', 'panel_contract_sha256')
ROUTES = ('producer', 'empirical')
PROVENANCES = ('synthetic_fixture', 'historical_artifact')


class Refusal(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def require_quarantine_free(captured):
    """Explicit quarantine fast path, mirroring the packaged-bundle semantics.

    Runs BEFORE inventory verification so a planted sentinel yields the exact
    refusal code rather than a generic inventory mismatch.
    """
    if not isinstance(captured, Mapping):
        raise Refusal('invalid_input')
    if QUARANTINE in captured:
        raise Refusal('quarantine_sentinel_present')
    return True


def exact_runtime_pins(actual):
    """Require the exact six-key candidate pins; never infer, never fallback."""
    if not isinstance(actual, Mapping) or dict(actual) != CANDIDATE_PINS:
        raise Refusal('runtime_pin_mismatch')
    return dict(CANDIDATE_PINS)


def identity_mapping(identity):
    """Normalize a mapping or attribute namespace to the closed identity dict."""
    if identity is None:
        raise Refusal('invalid_input')
    if isinstance(identity, Mapping):
        values = {key: identity.get(key) for key in IDENTITY_KEYS}
    else:
        values = {key: getattr(identity, key, None) for key in IDENTITY_KEYS}
    if any(type(value) is not str or not value for value in values.values()):
        raise Refusal('identity_invalid')
    return values


@contextlib.contextmanager
def warnings_strict_scope():
    """Warnings-as-errors scope to enter BEFORE any deserialization occurs."""
    from sklearn.exceptions import InconsistentVersionWarning
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        warnings.filterwarnings('error', category=InconsistentVersionWarning)
        yield


def verify_stage_handoff(source, staged, *, identity, expected_marker_sha256, signing_key):
    """Byte-stable source↔stage handoff on already-captured bytes.

    Never opens a path, never reopens a file. ``expected_marker_sha256`` must
    come from independently reviewed evidence under an established custody
    chain; a caller-supplied digest alone is not such a chain for history.
    """
    ident = identity_mapping(identity)
    if type(expected_marker_sha256) is not str or len(expected_marker_sha256) != 64:
        raise Refusal('marker_pin_invalid')
    try:
        verify_source_and_stage(
            source, staged,
            bundle_name=ident['bundle_dir_name'],
            expected_manifest_sha256=ident['manifest_sha256'],
            expected_source_sha256=ident['source_sha256'],
            expected_marker_sha256=expected_marker_sha256,
            signing_key=signing_key)
    except StagedIntegrityRefused as exc:
        raise Refusal('stage_handoff_failed') from exc
    return True


def evaluate_conditional(*, provenance, identity, captured, bundle_name,
                         signing_key, route,
                         staged=None, expected_marker_sha256=None,
                         producer_record=None, authorization=None,
                         authorization_commit=None, authorization_tree=None,
                         now_utc=None, predictor_loader=None,
                         evidence_key=None):
    """Run the conditional pipeline; historical artifacts never deserialize here.

    All arguments must come from trusted boundaries: the caller's custody
    implementation (the native Windows flow for a real bundle), an independently
    established identity, and ratified evidence where a route requires it.
    Synthetic fixtures may pass ``predictor_loader`` to exercise the numerical
    stages with fabricated artifacts. ``evidence_key`` must be the independent
    local compatibility/authorization key — never the bundle producer key and
    never a repository asset. Returns only aggregate verdicts.
    """
    if provenance not in PROVENANCES:
        raise Refusal('invalid_input')
    if route not in ROUTES:
        raise Refusal('invalid_input')
    if type(bundle_name) is not str or not bundle_name:
        raise Refusal('invalid_input')
    ident = identity_mapping(identity)
    if ident['bundle_dir_name'] != bundle_name:
        raise Refusal('identity_mismatch')

    # 1. Quarantine takes precedence over every other check (packaging parity).
    require_quarantine_free(captured)

    # 2. Byte-only authenticated capture verification (identity, HMAC, exact
    #    eight-file inventory, six sibling sizes/digests, acceptance marker).
    try:
        verify_captured_bytes(captured, bundle_name=bundle_name,
                              expected_manifest_sha256=ident['manifest_sha256'],
                              expected_source_sha256=ident['source_sha256'],
                              signing_key=signing_key)
    except CapturedBundleRefused as exc:
        code = exc.args[0] if exc.args else 'invalid_input'
        raise Refusal(f'captured_bundle_{code}') from exc

    # 3. Optional byte-stable source↔stage handoff (no path reopen).
    if (staged is None) != (expected_marker_sha256 is None):
        raise Refusal('invalid_input')
    if staged is not None:
        verify_stage_handoff(captured, staged, identity=ident,
                             expected_marker_sha256=expected_marker_sha256,
                             signing_key=signing_key)

    # 4. Evidence route — producer record or ratified-shape empirical grant.
    #    Neither route is authorized in this tree; both verify schema and binding.
    if route == 'producer':
        if producer_record is None:
            raise Refusal('producer_compatibility_unproven')
        if evidence_key is None:
            raise Refusal('evidence_key_missing')
        try:
            versions = parse_producer_compatibility_record(
                producer_record, signing_key=evidence_key,
                expected_identity=ident, require_candidate_pins=True)
        except ValueError as exc:
            raise Refusal(getattr(exc, 'code', None) or 'producer_evidence_malformed') from exc
    else:
        if authorization is None:
            raise Refusal('empirical_authorization_missing')
        if evidence_key is None:
            raise Refusal('evidence_key_missing')
        if (authorization_commit is None or authorization_tree is None
                or now_utc is None):
            raise Refusal('invalid_input')
        try:
            parse_empirical_authorization_record(
                authorization, signing_key=evidence_key, expected_identity=ident,
                expected_commit=authorization_commit,
                expected_tree=authorization_tree, now_utc=now_utc)
        except ValueError as exc:
            raise Refusal(getattr(exc, 'code', None) or 'empirical_authorization_malformed') from exc
        versions = dict(CANDIDATE_PINS)

    # 5. Runtime pins — exact, never inferred.
    exact_runtime_pins(versions)

    # 6. Byte-stable loading boundary. Historical artifacts STOP here, in every
    #    environment, until separately reviewed and separately ratified.
    if provenance == 'historical_artifact':
        raise Refusal('historical_loading_not_ratified')
    if predictor_loader is None:
        raise Refusal('verified_byte_loader_not_implemented')

    # 7. Synthetic evaluation only: warnings-strict BEFORE deserialization,
    #    then the fixed fabricated fixtures, independent numerics, LIME policy,
    #    repeatability, missingness and refusal behavior.
    from term1_ai_worker.empirical_compatibility import candidate_runtime
    from term1_ai_worker.synthetic_verification import verify_fixed_synthetic_fixtures
    with warnings_strict_scope():
        runtime = candidate_runtime()
        predictor = predictor_loader()
        if predictor is None:
            raise Refusal('verified_byte_loader_not_implemented')
        try:
            verified_files = dict(predictor._descriptor.verified_files)
        except Exception:
            raise Refusal('predictor_identity_mismatch') from None
        expected_siblings = {
            name: hashlib.sha256(captured[name]).hexdigest()
            for name in SIBLINGS
        }
        if verified_files != expected_siblings:
            raise Refusal('predictor_identity_mismatch')
        for attr in ('model_id', 'model_version', 'protocol_id', 'execution_profile'):
            if getattr(predictor, attr, None) != ident[attr]:
                raise Refusal('predictor_identity_mismatch')
        if getattr(predictor.panel, 'panel_id', None) != ident['panel_id']:
            raise Refusal('predictor_identity_mismatch')
        checks = verify_fixed_synthetic_fixtures(predictor)

    return {'status': 'SYNTHETIC_CONDITIONAL_PIPELINE_VERIFIED',
            'provenance': 'synthetic_fixture',
            'route': route,
            'tested_runtime': runtime,
            'historical_producer_versions': 'UNPROVEN',
            'historical_reproducibility': 'UNPROVEN',
            'clinical_validity': 'NOT_ASSESSED',
            'runtime_persistence': 'NONE',
            'checks': checks}
