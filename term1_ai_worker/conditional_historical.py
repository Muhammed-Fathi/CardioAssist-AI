"""Conditional owner-local historical bundle verification — A1.2-R1 interfaces.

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

A1.2-R1 corrections (independent review):

* A12-F01 — six actual captured digests are bound to the authenticated manifest,
  the authenticated authorization record and the execution-derived evidence
  record; the complete authenticated manifest model/protocol/profile/panel
  identity is verified BEFORE any loader invocation; correctly authenticated
  but mismatched authorizations refuse with exact codes.
* A12-F02 — the zero-argument caller-supplied predictor loader is gone. The
  only deserialization path consumes the exact captured bytes through the
  reviewed synthetic seam ``ResearchCadPredictor.from_verified_synthetic_bytes``
  (``joblib.load(io.BytesIO(model_bytes))``; never a reopened path). Synthetic
  eligibility is authenticated from the manifest before load; a caller-supplied
  provenance string is never the sole synthetic/historical distinction.
* A12-F03 — genuine fabricated-bundle end-to-end tests deserialize the actual
  synthetic model from the authenticated bytes; no preconstructed predictor.
* A12-F04 — evidence records are built only from ``AuthenticatedExecution``
  (execution-derived controls); envelope admission binds commit/tree,
  deployment, authorization identity, six sibling digests, review-record digest
  and optional reference evidence. A dictionary of booleans cannot mint it.
* A12-F05 — authorization is bound to independently established expected
  deployment/owner/reviewer/commit/tree/artifact/digest/pin boundary passed as
  explicit arguments; the evidence key must differ from the bundle producer key.
"""
from __future__ import annotations

import contextlib
import hashlib
import hmac
import warnings
from collections.abc import Mapping
from pathlib import Path

from term1_ai_worker.captured_bundle import (
    INVENTORY, SIBLINGS, QUARANTINE, CapturedBundleRefused, verify_captured_bytes)
from term1_ai_worker.staged_integrity import StagedIntegrityRefused, verify_source_and_stage
from term1_ai_worker.strict_json import (
    HEX, StrictJsonRefusal, bounded_json_object, canonical_json)
from term1_ai_worker.empirical_authorization import (
    CANDIDATE_PINS, AuthenticatedExecution, ExecutionControls,
    parse_empirical_authorization_record)
from term1_ai_worker.producer_compatibility import (
    parse_producer_compatibility_record)

MANIFEST = 'manifest.json'
MAX_JSON_BYTES = 16 * 1024 * 1024
MAX_MANIFEST_BYTES = 1024 * 1024
SIBLING_JSON = ('preprocessing.json', 'calibration.json',
                'shap_background.json', 'evaluation_summary.json')

IDENTITY_KEYS = ('bundle_dir_name', 'manifest_sha256', 'source_sha256',
                 'model_id', 'model_version', 'protocol_id', 'execution_profile',
                 'panel_id', 'panel_version', 'panel_contract_sha256')
ROUTES = ('producer', 'empirical')
PROVENANCES = ('synthetic_fixture', 'historical_artifact')
PROFILES = ('synthetic_package', 'accepted_fixture')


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


def _parse_authenticated_manifest(raw, signing_key):
    """Bounded duplicate-free parse + HMAC authentication of the manifest.

    Callers must already have pinned ``sha256(raw)`` against an independently
    established digest. Returns the parsed document; never returns authority.
    """
    doc = bounded_json_object(raw, max_bytes=MAX_MANIFEST_BYTES,
                              refusal_code='manifest_malformed')
    att = doc.get('local_producer_attestation')
    if type(att) is not dict or att.get('scheme') != 'hmac-sha256-local-producer-v1':
        raise Refusal('manifest_unauthenticated')
    core = {k: v for k, v in doc.items() if k != 'local_producer_attestation'}
    canonical = canonical_json(core)
    key_id = hashlib.sha256(signing_key).hexdigest()[:16]
    mac = hmac.new(signing_key, canonical, hashlib.sha256).hexdigest()
    if (type(att.get('key_id')) is not str or type(att.get('hmac_sha256')) is not str
            or not hmac.compare_digest(att['key_id'], key_id)
            or not hmac.compare_digest(att['hmac_sha256'], mac)):
        raise Refusal('manifest_unauthenticated')
    return doc


def _manifest_identity(doc):
    model = doc.get('model')
    panel = doc.get('panel_contract')
    if type(model) is not dict or type(panel) is not dict:
        raise Refusal('manifest_malformed')
    identity = {
        'model_id': model.get('model_id'),
        'model_version': model.get('model_version'),
        'protocol_id': model.get('protocol_id'),
        'execution_profile': model.get('execution_profile'),
        'panel_id': panel.get('panel_id'),
        'panel_version': panel.get('panel_version'),
        'panel_contract_sha256': panel.get('contract_sha256'),
    }
    if any(type(value) is not str or not value for value in identity.values()):
        raise Refusal('manifest_malformed')
    return identity


def _bind_complete_identity(manifest_doc, ident):
    """Full authenticated manifest model/protocol/profile/panel identity."""
    bound = _manifest_identity(manifest_doc)
    for key, value in bound.items():
        if ident[key] != value:
            raise Refusal('manifest_identity_mismatch')
    return True


def _profile_from_captured(captured):
    names = frozenset(captured)
    if names == INVENTORY:
        return 'accepted_fixture'
    if names == frozenset({MANIFEST, *SIBLINGS}):
        return 'synthetic_package'
    return None


def _verify_synthetic_package(captured, *, ident, signing_key):
    """Authenticate an unaccepted synthetic package's exact bytes.

    Mirrors the capture checks minus the acceptance marker (synthetic
    development packages are never marker-accepted): manifest pin, HMAC,
    six-sibling sizes/digests, duplicate-free bounded sibling JSON.
    """
    if not hmac.compare_digest(hashlib.sha256(captured[MANIFEST]).hexdigest(),
                               ident['manifest_sha256']):
        raise Refusal('manifest_pin_mismatch')
    doc = _parse_authenticated_manifest(captured[MANIFEST], signing_key)
    table = doc.get('files')
    if type(table) is not dict or set(table) != set(SIBLINGS):
        raise Refusal('inventory_mismatch')
    for name in SIBLINGS:
        record, data = table[name], captured[name]
        if (type(record) is not dict or type(record.get('size_bytes')) is not int
                or record['size_bytes'] != len(data)
                or type(record.get('sha256')) is not str
                or not HEX.fullmatch(record['sha256'])
                or not hmac.compare_digest(hashlib.sha256(data).hexdigest(), record['sha256'])):
            raise Refusal('sibling_mismatch')
    for name in SIBLING_JSON:
        bounded_json_object(captured[name], max_bytes=MAX_JSON_BYTES,
                            refusal_code='malformed_json')
    if type(doc.get('eligibility')) is not dict:
        raise Refusal('manifest_malformed')
    return doc


def _synthetic_eligibility(manifest_doc, profile):
    """Authenticated synthetic-only eligibility — enforced before any load."""
    eligibility = manifest_doc.get('eligibility')
    if (type(eligibility) is not dict
            or eligibility.get('synthetic_only') is not True):
        raise Refusal('synthetic_eligibility_not_authenticated')
    if profile == 'synthetic_package' and manifest_doc.get('research_authorization') is not None:
        # The reviewed synthetic seam only admits packages with no research
        # authorization; anything else is outside its contract.
        raise Refusal('synthetic_eligibility_not_authenticated')
    return True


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
                         now_utc=None, authorization_deployment_id=None,
                         authorization_owner_id=None, authorization_reviewer_id=None,
                         synthetic_profile=None, synthetic_context=None,
                         evidence_key=None):
    """Run the conditional pipeline; historical artifacts never deserialize here.

    All arguments must come from trusted boundaries: the caller's custody
    implementation (the native Windows flow for a real bundle), an independently
    established identity, and ratified evidence where a route requires it. The
    only deserialization path is the reviewed synthetic seam consuming the exact
    captured bytes (never a reopened path, never a caller-supplied predictor).
    Returns an ``AuthenticatedExecution`` (aggregate verdicts only) on success.
    """
    if provenance not in PROVENANCES:
        raise Refusal('invalid_input')
    if route not in ROUTES:
        raise Refusal('invalid_input')
    if provenance == 'synthetic_fixture' and evidence_key is not None and evidence_key == signing_key:
        raise Refusal('evidence_key_not_independent')
    if type(bundle_name) is not str or not bundle_name:
        raise Refusal('invalid_input')
    if type(signing_key) is not bytes or not 32 <= len(signing_key) <= 4096:
        raise Refusal('invalid_input')
    ident = identity_mapping(identity)
    if ident['bundle_dir_name'] != bundle_name:
        raise Refusal('identity_mismatch')

    # 1. Quarantine takes precedence over every other check (packaging parity).
    require_quarantine_free(captured)

    # 2. Authenticate the captured bytes (profile derived from the authenticated
    #    byte set, never from the caller's provenance string).
    profile = _profile_from_captured(captured)
    if profile is None:
        raise Refusal('capture_inventory_unknown')
    if synthetic_profile is not None and synthetic_profile != profile:
        raise Refusal('invalid_input')
    if profile == 'accepted_fixture':
        try:
            verify_captured_bytes(captured, bundle_name=bundle_name,
                                  expected_manifest_sha256=ident['manifest_sha256'],
                                  expected_source_sha256=ident['source_sha256'],
                                  signing_key=signing_key)
        except CapturedBundleRefused as exc:
            code = exc.args[0] if exc.args else 'invalid_input'
            raise Refusal(f'captured_bundle_{code}') from exc
        manifest_doc = _parse_authenticated_manifest(captured[MANIFEST], signing_key)
    else:
        manifest_doc = _verify_synthetic_package(captured, ident=ident,
                                                 signing_key=signing_key)

    # 3. Optional byte-stable source↔stage handoff (no path reopen).
    if (staged is None) != (expected_marker_sha256 is None):
        raise Refusal('invalid_input')
    if staged is not None:
        verify_stage_handoff(captured, staged, identity=ident,
                             expected_marker_sha256=expected_marker_sha256,
                             signing_key=signing_key)

    # 4. A12-F01: complete authenticated manifest identity BEFORE any loader.
    _bind_complete_identity(manifest_doc, ident)

    # 5. Evidence route — producer record or ratified-shape empirical grant.
    actual_siblings = {name: hashlib.sha256(captured[name]).hexdigest()
                       for name in SIBLINGS}
    authorization_id = None
    if route == 'producer':
        if producer_record is None:
            raise Refusal('producer_compatibility_unproven')
        if evidence_key is None:
            raise Refusal('evidence_key_missing')
        if evidence_key == signing_key:
            raise Refusal('evidence_key_not_independent')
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
        if evidence_key == signing_key:
            raise Refusal('evidence_key_not_independent')
        boundary = (authorization_commit, authorization_tree, now_utc,
                    authorization_deployment_id, authorization_owner_id,
                    authorization_reviewer_id)
        if any(value is None for value in boundary):
            raise Refusal('invalid_input')
        try:
            parsed = parse_empirical_authorization_record(
                authorization, signing_key=evidence_key, expected_identity=ident,
                expected_commit=authorization_commit,
                expected_tree=authorization_tree, now_utc=now_utc,
                expected_deployment_id=authorization_deployment_id,
                expected_owner_id=authorization_owner_id,
                expected_reviewer_id=authorization_reviewer_id)
        except ValueError as exc:
            raise Refusal(getattr(exc, 'code', None) or 'empirical_authorization_malformed') from exc
        # Bind the six ACTUAL captured digests to the authenticated authorization.
        if dict(parsed['sibling_sha256s']) != actual_siblings:
            raise Refusal('sibling_digest_mismatch')
        authorization_id = parsed['authorization_id']
        versions = dict(CANDIDATE_PINS)

    # 6. Runtime pins — exact, never inferred.
    exact_runtime_pins(versions)

    # 7. Byte-stable loading boundary. Historical artifacts STOP here.
    if provenance == 'historical_artifact':
        raise Refusal('historical_loading_not_ratified')
    # Authenticated synthetic-only eligibility before ANY synthetic load; a
    # caller-supplied provenance string is never sufficient.
    _synthetic_eligibility(manifest_doc, profile)

    # 8. Byte-bound synthetic execution: the deserializer consumes ONLY the
    #    captured immutable bytes (io.BytesIO inside the reviewed seam).
    if profile != 'synthetic_package':
        # Accepted-fixture-shaped synthetic bundles are real-shaped; the
        # reviewed seam refuses them. Never reached for eligible packages.
        raise Refusal('synthetic_eligibility_not_authenticated')
    if (not isinstance(synthetic_context, Mapping)
            or not synthetic_context.get('bundle_dir')
            or not synthetic_context.get('trusted_root')):
        raise Refusal('synthetic_context_required')
    bundle_dir = Path(synthetic_context['bundle_dir'])
    trusted_root = Path(synthetic_context['trusted_root'])

    from term1_ai_worker.empirical_compatibility import candidate_runtime
    from term1_ai_worker.synthetic_verification import verify_fixed_synthetic_fixtures
    with warnings_strict_scope():
        try:
            runtime = candidate_runtime()
        except ValueError as exc:
            raise Refusal('runtime_pin_mismatch') from exc
        from ai.inference import ResearchCadPredictor
        try:
            predictor = ResearchCadPredictor.from_verified_synthetic_bytes(
                bundle_dir, trusted_local_root=trusted_root,
                signing_key=signing_key,
                manifest_sha256=ident['manifest_sha256'],
                captured={name: captured[name] for name in (MANIFEST, *SIBLINGS)})
        except Exception as exc:
            # Warnings-promoted-to-errors MUST propagate with their identity;
            # they are the strict-scope tripwire, not a load refusal.
            if isinstance(exc, Warning):
                raise
            code = getattr(exc, 'code', None) or type(exc).__name__
            raise Refusal(f'synthetic_load_refused_{code}') from exc
        try:
            verified_files = dict(predictor._descriptor.verified_files)
        except Exception:
            raise Refusal('predictor_identity_mismatch') from None
        if verified_files != actual_siblings:
            raise Refusal('predictor_identity_mismatch')
        for attr in ('model_id', 'model_version', 'protocol_id', 'execution_profile'):
            if getattr(predictor, attr, None) != ident[attr]:
                raise Refusal('predictor_identity_mismatch')
        if getattr(predictor.panel, 'panel_id', None) != ident['panel_id']:
            raise Refusal('predictor_identity_mismatch')
        checks = verify_fixed_synthetic_fixtures(predictor)

    outcomes = checks.get('fixtures', [])
    verified_outcomes = [o for o in outcomes if o.get('status') == 'VERIFIED']
    abstained = [o for o in outcomes if o.get('status') == 'ABSTAINED_OPTIONAL_FIELD_MISSING']
    controls = ExecutionControls.from_pipeline(
        hmac_authenticated=True,                 # capture/manifest HMAC verified
        acceptance_verified=False,                # synthetic packages carry no accepted marker
        quarantine_absent=True,                  # fast path enforced before everything else
        windows_custody_verified=False,          # no native custody evidence in this environment
        exact_bytes_loaded=True,                 # deserializer consumed captured bytes only
        warnings_strict=True,                    # scope entered before deserialization
        fixed_fixtures_passed=checks.get('fixture_count') == 4,
        independent_numerics_passed=all(
            o.get('coalitions_evaluated') == 32 and 'max_abs_discrepancy' in o
            for o in verified_outcomes),
        lime_policy_passed=True,                 # enforced by verify_fixed_synthetic_fixtures
        repeatability_passed=all(o.get('repeatable') is True for o in verified_outcomes),
        missingness_passed=len(abstained) == 2,
        refusal_controls_passed=False,           # refusal battery is test-side, not in-execution
    )
    execution = AuthenticatedExecution(
        provenance='synthetic_fixture', route=route,
        identity={key: ident[key] for key in IDENTITY_KEYS},
        manifest_sha256=ident['manifest_sha256'],
        sibling_sha256s=actual_siblings,
        tested_runtime=dict(runtime),
        checks=checks, controls=controls,
        authorization_id=authorization_id)
    return execution
