"""Synthetic-only IPC harness for the disabled A1 AI/backend integration — A1.3.

This module wires the EXISTING, reviewed pieces into one explicitly isolated,
fabricated-artifact path:

* the disabled-worker wire schema (``backend.app.term1_c2.worker.validate_request``),
* the reviewed scientific projection (``term1_ai_worker.scientific_wire.project_scientific``),
* the PROPOSED response validator (``backend.app.term1_c2.proposed_response.validate_synthetic_response``).

It is **not** wired to dispatch, CAS, persistence or publication, and the
operational backend and the disabled worker remain exactly as reviewed: every
live request to the worker still ends in ``real_ai_not_authorized``. No
operational path imports this module; it is a test-side integration harness.

All identities, UUIDs, digests and tokens produced here are invented synthetic
test material. The literal artifact ``IDENTITY`` comes from the PROPOSED
response contract (the expected D-047 identity); sibling digests are
caller-supplied and are NEVER authenticated against any real bundle. Nothing
in this module authorizes A2, A3, B, inference activation, patient-visible
scores, persistence or merge. Historical admission and historical evidence
issuance remain unconditionally closed.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from types import SimpleNamespace

from backend.app.term1_c2.worker import PANEL_HASH, validate_request
from backend.app.term1_c2.proposed_response import (
    BINDING_FIELDS, IDENTITY, RENAMED, SCORES, SIBLINGS, canonical,
    validate_synthetic_response)

SOURCE_KIND = 'synthetic_demo_patient_manual'
SOURCE_CONTRACT_VERSION = 'term1.c2.intake/v1'
SCHEMA_VERSION = 'term1.c2.result/v1'
PANEL_ID = 'da_a2_resting_v1'
PANEL_VERSION = '1.0.0'


def fabricated_sibling_digests():
    """Deterministic invented digests for the six siblings (test material)."""
    return {name: hashlib.sha256(f'a1-3 fabricated {name}'.encode()).hexdigest()
            for name in SIBLINGS}


def fabricated_trusted_calibration(predictor):
    """The calibration literals the future trusted boundary must already hold."""
    full = predictor._calibrator.to_json_dict()
    return {key: full[key] for key in ('intercept', 'slope', 'input_link',
                                       'fit_scope', 'development_prevalence')}


def build_request(*, inputs, units, missing_reasons, ids=None, generation=1,
                  fence_token='f' * 64, worker_id='a12r4-synthetic-worker',
                  snapshot_sha256='e' * 64, lime_seed=20261026,
                  source_kind=SOURCE_KIND):
    """Assemble and wire-validate one fabricated request. Never authorizes."""
    ids = ids or {}
    request = {
        'assessment_id': ids.get('assessment_id', str(uuid.uuid4())),
        'attempt_id': ids.get('attempt_id', str(uuid.uuid4())),
        'snapshot_id': ids.get('snapshot_id', str(uuid.uuid4())),
        'schema_version': SCHEMA_VERSION,
        'generation': generation,
        'fence_token': fence_token,
        'worker_id': worker_id,
        'snapshot_sha256': snapshot_sha256,
        'panel_id': PANEL_ID,
        'panel_version': PANEL_VERSION,
        'panel_contract_sha256': PANEL_HASH,
        'source_contract_version': SOURCE_CONTRACT_VERSION,
        'source_kind': source_kind,
        'inputs': dict(inputs),
        'units': dict(units),
        'missing_reasons': dict(missing_reasons),
        'lime_seed': lime_seed,
    }
    validate_request(canonical(request))
    return request


def stored_mapping(request, doc, sibling_sha256s):
    """Rebuild the stored/digested mapping from wire-visible fields."""
    stored = {key: request[key] for key in BINDING_FIELDS
              if key not in ('fence_token', 'worker_id')}
    stored.update({key: doc[key] for key in IDENTITY})
    stored.update({key: doc[key] for key in SCORES})
    stored.update({target: doc[source] for source, target in RENAMED.items()})
    stored['lime_status'] = doc['lime_status']
    stored.update({target: sibling_sha256s[source] for source, target in SIBLINGS.items()})
    return stored


def reconstructed_result_digest(request, doc, sibling_sha256s):
    """Independent reconstruction of ``result_sha256`` from wire fields."""
    return hashlib.sha256(canonical(stored_mapping(request, doc, sibling_sha256s))).hexdigest()


def run_synthetic_ipc(*, predictor, inputs, units, missing_reasons,
                      sibling_sha256s=None, ids=None,
                      lime_config=None, lime_quality_policy=None):
    """Execute the fabricated request through the real synthetic pipeline.

    Returns a namespace with the request, predictor payload, raw research
    result, scientific projection and the proposed response document carrying a
    freshly assigned ``result_sha256``. No dispatch, no persistence, no claim
    of authorization; the document is input for the proposed validator only.
    """
    from ai.lime_explainability import LimeConfig
    from ai.lime_quality import LimeQualityPolicy
    from term1_ai_worker.scientific_wire import project_scientific

    sibling_sha256s = sibling_sha256s or fabricated_sibling_digests()
    lime_config = lime_config or LimeConfig()
    lime_quality_policy = lime_quality_policy or LimeQualityPolicy()
    request = build_request(inputs=inputs, units=units,
                            missing_reasons=missing_reasons, ids=ids)
    payload = {'synthetic': True, 'panel_id': PANEL_ID,
               'features': dict(inputs), 'units': dict(units),
               'missing_reasons': dict(missing_reasons)}
    result = predictor.predict_research_only(
        payload, lime_config=lime_config, lime_quality_policy=lime_quality_policy)
    projection = project_scientific(result, predictor._calibrator)

    doc = {key: request[key] for key in BINDING_FIELDS}
    doc.update(IDENTITY)
    doc.update(projection)
    doc['sibling_sha256s'] = dict(sibling_sha256s)
    doc['status'] = 'PENDING_REVIEW'
    doc['reason_code'] = None
    doc['result_sha256'] = reconstructed_result_digest(request, doc, sibling_sha256s)
    return SimpleNamespace(request=request, payload=payload, result=result,
                           projection=projection, doc=doc)


def failure_response(request, status, reason_code):
    """Assemble a failure-shaped proposed response (test/review material)."""
    doc = {key: request[key] for key in BINDING_FIELDS}
    doc['status'] = status
    doc['reason_code'] = reason_code
    return doc


def validate_wire_document(request, doc, *, sibling_sha256s, trusted_calibration):
    """Validate a proposed response against caller-supplied trusted bindings."""
    raw = canonical(doc)
    return validate_synthetic_response(
        request, raw, trusted_sibling_sha256s=sibling_sha256s,
        trusted_calibration=trusted_calibration)
