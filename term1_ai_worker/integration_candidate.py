"""A1.5 — AI integration candidate: the complete positive path on DISPOSABLE
synthetic fabric only. TEST-SIDE; NEVER imported by any operational path.

Governance (binding; restated in every publication derived from this module):

* This module wires the ALREADY ACCEPTED components into one explicit
  end-to-end candidate — it introduces no new scientific logic:
  - the A1.3 fabricated-artifact boundary (``synthetic_ipc_harness``:
    trained synthetic package, capture authentication, expected-binding
    pin, verified-byte loader, ``executor_handle``),
  - the test-only isolated worker (``synthetic_ipc_worker``: authenticated
    bounded loopback IPC, single-execution claim, watchdog),
  - the proposed scientific wire + backend validator
    (``proposed_response.validate_synthetic_response`` via
    ``synthetic_ipc_harness.validate_wire_bytes``),
  - the C2 lifecycle semantics (immutable snapshot digest discipline of
    ``backend.app.term1.assessments``; lease/fence/generation/consent/
    assignment reauthorization and atomic completion of the TX-R2 fabric),
  - the TX-R2 corrected completion/publication transaction
    (``tests.backend.term1_c2.synthetic_publication_harness``).
* NOTHING here authorizes A2, A3, B, inference activation, persistence in
  the migrated application database, patient-visible scores, publication
  anywhere real, or merge. ``HISTORICAL_ADMISSION=CLOSED``. The operational
  disabled worker (``backend.app.term1_c2.worker``) still answers every live
  request ``503 real_ai_not_authorized`` and is untouched.
* NO OPERATIONAL TEST BYPASS EXISTS: this module reads no environment
  variable, exposes no CLI, holds no global switch, and cannot be enabled by
  configuration. Every run requires explicit caller-supplied objects
  (fabricated package, disposable database, synthetic clock). The migrated
  application database keeps ``tr_result_insert_forbidden`` unconditionally;
  the only publication this module can reach is the disposable synthetic
  fabric whose guard is part of that schema.
* The production publication integration remains BLOCKED pending a separate
  owner decision and a reviewed A3-class migration (see
  ``docs/term1/TERM1_A1_5_ACTIVATION_AND_MIGRATION_TRANSITION_PROPOSED.md``).
* All identities, digests, tokens, model material and patient-shaped inputs
  here are FABRICATED synthetic test material. No real patient data. No
  clinical claim. ``RESEARCH_ONLY`` / ``clinical_use_authorized=false`` are
  hard constants.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import uuid
from pathlib import Path
from types import SimpleNamespace

CANDIDATE = 'A1.5-INTEGRATION-CANDIDATE-V1'
OPERATIONAL_EFFECT = 'NONE'

# Hard constants — never overridable by any caller argument.
SERVING_ELIGIBILITY = 'RESEARCH_ONLY'
CLINICAL_USE_AUTHORIZED = False
SCORE_INTERPRETATION = 'RESEARCH_ONLY_NOT_INDIVIDUAL_CLINICAL_RISK'
# Closed projection statuses mirrored from backend.app.term1.constants.
PATIENT_RESEARCH_OUTPUT = None  # B NOT_AUTHORIZED: never projected, ever.


class IntegrationRefusal(Exception):
    """Fail-closed refusal with a stable code. Never a success conversion."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


# --------------------------------------------------------------------------- #
# Immutable assessment snapshot (C2 digest discipline, fabricated content)
# --------------------------------------------------------------------------- #

def _c2_constants():
    from backend.app.term1 import constants
    return constants


def fabricate_snapshot(*, assessment_id: str, patient_id: str,
                       assignment_id: str, consent_id: str,
                       health_profile_id: str, profile_sha256: str,
                       inputs: dict, units: dict, missing_reasons: dict,
                       source_kind: str,
                       attached_documents=()) -> dict:
    """Build the canonical C2 snapshot envelope for fabricated material.

    Mirrors ``backend.app.term1.assessments.build_snapshot_envelope`` exactly
    (same keys, same provenance block, same confirmed-values formula) and
    digests it with the REAL ``assessments.snapshot_digest`` — the production
    S1 snapshot pipeline remains the binding authority; this fabricates its
    output shape for the disposable candidate only.
    """
    from backend.app.term1.assessments import (snapshot_digest,
                                               snapshot_schema_sha256)
    from backend.app.term1.idempotency import canonical_public
    from backend.app.term1.crypto import sha256_hex
    constants = _c2_constants()
    if source_kind not in (constants.SOURCE_KIND_MANUAL,
                           constants.SOURCE_KIND_OCR_CONFIRMED):
        raise IntegrationRefusal('invalid_source_kind')
    provenance_value = ('patient_manual'
                        if source_kind == constants.SOURCE_KIND_MANUAL
                        else 'ocr_confirmed')
    provenance_fields = {field: provenance_value
                         for field in sorted(inputs)
                         if inputs[field] is not None}
    confirmed_values_sha256 = sha256_hex(canonical_public({
        'inputs': inputs, 'units': units,
        'missing_reasons': missing_reasons,
        'provenance_fields': provenance_fields}))
    sorted_documents = sorted(attached_documents,
                              key=lambda item: (item['document_id'],
                                                item['binding_id']))
    envelope = {
        'schema_version': constants.SNAPSHOT_SCHEMA_VERSION,
        'schema_sha256': snapshot_schema_sha256(),
        'assessment_id': assessment_id,
        'patient_id': patient_id,
        'assignment_id': assignment_id,
        'consent_id': consent_id,
        'health_profile_id': health_profile_id,
        'panel': {
            'panel_id': constants.PANEL_ID,
            'panel_version': constants.PANEL_VERSION,
            'panel_contract_sha256': constants.PANEL_CONTRACT_SHA256,
        },
        'source_contract_version': constants.SOURCE_CONTRACT_VERSION,
        'source_kind': source_kind,
        'inputs': dict(inputs),
        'units': dict(units),
        'missing_reasons': dict(missing_reasons),
        'provenance': {
            'source_contract_version': constants.SOURCE_CONTRACT_VERSION,
            'source_kind': source_kind,
            'health_profile_id': health_profile_id,
            'health_profile_sha256': profile_sha256,
            'provenance_fields': provenance_fields,
            'confirmed_values_sha256': confirmed_values_sha256,
        },
        'attached_documents': sorted_documents,
    }
    return {'envelope': envelope,
            'snapshot_sha256': snapshot_digest(envelope)}


def verify_snapshot_binding(envelope: dict, stored_snapshot_sha256: str,
                            request: dict) -> dict:
    """Immutable assessment snapshot validation (handoff §5.C item 3).

    Refuses — before any dispatch — unless the stored digest re-computes from
    the envelope, and the wire request's panel inputs, units, missingness,
    identity bindings and panel constants are EXACTLY the stored snapshot's.
    A request that diverges from the immutable snapshot by even one value is
    refused; there is no normalization and no coercion.
    """
    from backend.app.term1.assessments import snapshot_digest
    constants = _c2_constants()
    if type(envelope) is not dict or type(request) is not dict:
        raise IntegrationRefusal('snapshot_malformed')
    if snapshot_digest(envelope) != stored_snapshot_sha256:
        raise IntegrationRefusal('snapshot_digest_mismatch')
    for field in ('inputs', 'units', 'missing_reasons'):
        if request.get(field) != envelope.get(field):
            raise IntegrationRefusal('snapshot_input_mismatch')
    panel = envelope.get('panel') or {}
    if (request.get('panel_id') != panel.get('panel_id')
            or panel.get('panel_id') != constants.PANEL_ID
            or request.get('panel_version') != panel.get('panel_version')
            or panel.get('panel_version') != constants.PANEL_VERSION
            or request.get('panel_contract_sha256')
            != panel.get('panel_contract_sha256')
            or panel.get('panel_contract_sha256')
            != constants.PANEL_CONTRACT_SHA256):
        raise IntegrationRefusal('snapshot_panel_mismatch')
    if (request.get('assessment_id') != envelope.get('assessment_id')
            or request.get('source_kind') != envelope.get('source_kind')
            or request.get('source_contract_version')
            != envelope.get('source_contract_version')
            or request.get('snapshot_sha256') != stored_snapshot_sha256):
        raise IntegrationRefusal('snapshot_binding_mismatch')
    return envelope


def build_dispatch_request(envelope: dict, snapshot_sha256: str, *,
                           snapshot_id: str, attempt_id: str, generation: int,
                           fence_token: str, worker_id: str,
                           lime_seed: int = 20261026) -> dict:
    """Assemble the wire request FROM the immutable snapshot only.

    Uses the accepted A1.3 ``build_request`` (wire-validated), then re-verifies
    the snapshot binding so a caller can never dispatch inputs that diverge
    from the stored snapshot.
    """
    from term1_ai_worker import synthetic_ipc_harness as harness
    request = harness.build_request(
        inputs=envelope['inputs'], units=envelope['units'],
        missing_reasons=envelope['missing_reasons'],
        ids={'assessment_id': envelope['assessment_id'],
             'attempt_id': attempt_id, 'snapshot_id': snapshot_id},
        generation=generation, fence_token=fence_token, worker_id=worker_id,
        snapshot_sha256=snapshot_sha256, lime_seed=lime_seed,
        source_kind=envelope['source_kind'])
    verify_snapshot_binding(envelope, snapshot_sha256, request)
    return request


# --------------------------------------------------------------------------- #
# Isolated worker: spawn / bounded POST / teardown (test-only transport)
# --------------------------------------------------------------------------- #

REPO_ROOT = Path(__file__).resolve().parents[1]
READY_TIMEOUT_S = 60.0


def _child_env(token: str) -> dict:
    env = {'PATH': os.environ.get('PATH', ''), 'LANG': 'C.UTF-8',
           'CARDIOASSIST_AI_SYNTHETIC_IPC_TOKEN': token}
    for key in ('SystemRoot', 'WINDIR', 'TEMP', 'TMP', 'USERPROFILE',
                'PATHEXT'):
        value = os.environ.get(key)
        if value:
            env[key] = value
    return env


def spawn_isolated_worker(package, *, binding_path: Path, token: str,
                          ready_timeout_s: float = READY_TIMEOUT_S):
    """Spawn the accepted test-only isolated worker as a real separate
    process with a sanitized environment. Returns ``(proc, port)``."""
    from term1_ai_worker import synthetic_ipc_harness as harness
    args = [sys.executable, '-u', '-m', 'term1_ai_worker.synthetic_ipc_worker',
            '--bundle-dir', str(package.bundle_dir),
            '--trusted-root', str(package.trusted_root),
            '--key-path', str(package.key_path),
            '--expected-source-sha256',
            harness.SYNTHETIC_ARTIFACT_SOURCE_SHA256,
            '--expected-binding-path', str(binding_path),
            '--port', '0']
    proc = subprocess.Popen(args, cwd=str(REPO_ROOT),
                            env=_child_env(token),
                            stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE)
    ready: dict = {}

    def _read_ready():
        ready['line'] = proc.stdout.readline()

    reader = threading.Thread(target=_read_ready, daemon=True)
    reader.start()
    reader.join(ready_timeout_s)
    line = ready.get('line', b'')
    if reader.is_alive() or not line:
        _terminate(proc)
        raise IntegrationRefusal('worker_ready_timeout')
    decoded = line.decode('utf-8', errors='replace').strip()
    if not decoded.startswith('READY '):
        _terminate(proc)
        raise IntegrationRefusal('worker_start_failed')
    return proc, int(decoded[len('READY '):])


def _terminate(proc) -> None:
    if proc.poll() is not None:
        return
    try:
        proc.wait(timeout=2.0)
        return
    except subprocess.TimeoutExpired:
        pass
    try:
        proc.terminate()
        proc.wait(timeout=5)
    except Exception:  # noqa: BLE001 - best-effort bounded reap
        proc.kill()
        proc.wait(timeout=5)


def post_inference_request(port: int, request: dict, *, token: str,
                           deadline_s: float = 30.0):
    """One bounded authenticated loopback POST. Returns ``(status, bytes)``."""
    from term1_ai_worker import synthetic_ipc_harness as harness
    try:
        return harness.synthetic_post(port, request, token=token,
                                      deadline_s=deadline_s)
    except harness.SyntheticIpcError as exc:
        raise IntegrationRefusal(f'transport:{exc}') from None


# --------------------------------------------------------------------------- #
# Backend-side scientific response validation + atomic publication
# --------------------------------------------------------------------------- #

def validate_worker_response(request: dict, status: int, body: bytes, *,
                             expected_identity: dict,
                             sibling_sha256s: dict,
                             trusted_calibration: dict):
    """Backend scientific response validation (handoff §5.C item 5).

    Validates the ACTUAL received bytes with no normalization against the
    independently authenticated artifact boundary. Returns
    ``(stored_mapping_or_None, wire_result_sha256_or_None)``:

    * ``stored`` is the exact §5.3 persisted mapping on a validated
      PENDING_REVIEW success; ``None`` means a validated FAILURE shape
      (worker error / abstention / unavailable) — the caller terminalizes
      through lifecycle semantics and publishes NOTHING.
    * Anything else (transport failure, wrong status, invalid bytes, binding
      mismatch, digest mismatch, identity mismatch) is an
      ``IntegrationRefusal`` — never a success conversion, never a fallback.
    """
    from term1_ai_worker import synthetic_ipc_harness as harness
    if status != 200:
        raise IntegrationRefusal('worker_transport_failure')
    stored = harness.validate_wire_bytes(
        request, body, sibling_sha256s=sibling_sha256s,
        trusted_calibration=trusted_calibration,
        expected_identity=dict(expected_identity))
    doc = json.loads(body.decode('utf-8'))  # already strict-validated above
    if stored is None:
        return None, None
    wire_digest = doc['result_sha256']
    return stored, wire_digest


def complete_publication(db, *, request: dict, stored: dict,
                         wire_result_sha256: str, clock,
                         result_id: str | None = None,
                         after_lock_acquired=None):
    """Atomic durable result publication on the disposable TX-R2 fabric.

    Reuses the corrected completion transaction verbatim: post-lock clock
    sample, activation marker, DURABLE independently established high-water,
    live lease/generation/worker/fence, exact assessment/snapshot/patient
    binding, live consent+assignment reauthorization, single-use eligibility,
    atomic result/attempt/assessment/audit consistency, mandatory precommit
    recheck, and rollback protection for every post-BEGIN operation. The
    exact validated §5.3 mapping is persisted atomically with the result row
    and cross-checked against the wire digest.

    Returns the fabric's ``result_sha256`` (12-key binding payload digest).
    """
    from term1_ai_worker import synthetic_ipc_harness as harness
    fabric = getattr(db, 'fabric', None)
    if fabric is None:
        raise IntegrationRefusal('fabric_not_seeded')
    if stored.get('schema_version') != harness.SCHEMA_VERSION:
        raise IntegrationRefusal('schema_version_mismatch')
    payload = db.fabricate_result(
        result_id=result_id or f"res-{uuid.uuid4()}")
    # The binding payload must carry exactly the validated wire bindings.
    for key in ('assessment_id', 'attempt_id', 'snapshot_id',
                'snapshot_sha256', 'generation', 'panel_id',
                'panel_version', 'panel_contract_sha256'):
        if stored.get(key) != payload.get(key):
            raise IntegrationRefusal('result_binding_mismatch')
    scientific_digest = _canonical_digest(stored)
    return db.complete(
        attempt_id=request['attempt_id'], generation=request['generation'],
        worker_id=request['worker_id'], fence_token=request['fence_token'],
        result=payload, expected_result_sha256=db.result_digest(payload),
        clock=clock, after_lock_acquired=after_lock_acquired,
        scientific=stored, scientific_sha256=scientific_digest,
        wire_result_sha256=wire_result_sha256)


def _canonical_digest(obj) -> str:
    import hashlib
    from term1_ai_worker import synthetic_ipc_harness as harness
    return hashlib.sha256(harness.canonical(obj)).hexdigest()


# --------------------------------------------------------------------------- #
# Patient / doctor projections (candidate mappers; C3 owns the real read API)
# --------------------------------------------------------------------------- #

def project_patient(*, assessment_id: str, status: str, reason_code,
                    created_at, review_state, result_row=None) -> dict:
    """Patient projection — STRICTLY STATUS-ONLY (B NOT_AUTHORIZED).

    Mirrors ``backend.app.term1.assessments._patient_projection``. Even when
    a published result row exists, ``research_output`` is ``None`` and no
    score, threshold, attribution or explanation field can appear: the
    patient-visible display gate (B) is not authorized and no argument of
    this function can change that.
    """
    return {
        'contract_version': 'v1',
        'assessment_id': assessment_id,
        'status': status,
        'reason_code': reason_code,
        'created_at': created_at,
        'review_state': review_state,
        'research_output': PATIENT_RESEARCH_OUTPUT,
    }


def project_doctor(*, assessment_id: str, status: str, reason_code,
                   assignment_id: str, health_profile_id: str,
                   snapshot_id: str, snapshot_sha256: str,
                   envelope: dict, result_row=None,
                   assignment_ok: bool) -> dict:
    """Doctor projection — the only view that can carry research output, and
    only over a current assignment (P-14 semantics at candidate level).

    ``assignment_ok=False`` refuses (the real API's non-enumerating 404 is
    C3's responsibility; this candidate mapper fails closed instead). The
    research output block is emitted ONLY from the atomically persisted,
    digest-verified scientific payload and ALWAYS carries the mandatory
    ``RESEARCH_ONLY_NOT_INDIVIDUAL_CLINICAL_RISK`` interpretation, the
    ``RESEARCH_ONLY`` eligibility and ``clinical_use_authorized=false``.
    """
    if not assignment_ok:
        raise IntegrationRefusal('assignment_not_current')
    research_output = None
    if result_row is not None:
        research_output = _doctor_research_output(result_row)
    return {
        'contract_version': 'v1',
        'assessment_id': assessment_id,
        'assignment_id': assignment_id,
        'health_profile_id': health_profile_id,
        'snapshot_id': snapshot_id,
        'snapshot_sha256': snapshot_sha256,
        'panel_id': envelope['panel']['panel_id'],
        'panel_version': envelope['panel']['panel_version'],
        'source_contract_version': envelope['source_contract_version'],
        'source_kind': envelope['source_kind'],
        'status': status,
        'reason_code': reason_code,
        'inputs': envelope['inputs'],
        'units': envelope['units'],
        'missing_reasons': envelope['missing_reasons'],
        'attached_documents': envelope['attached_documents'],
        'review_state': 'NOT_REVIEWED',  # C3 (Arena 2) owns review CAS
        'review_version': None,
        'research_output': research_output,
    }


def _doctor_research_output(result_row) -> dict:
    """Rebuild the doctor research output from the PERSISTED scientific
    payload only — never from response objects still in memory."""
    import hashlib
    payload_json, scientific_sha256 = result_row['scientific_payload_json'], \
        result_row['scientific_sha256']
    if not payload_json or not scientific_sha256:
        raise IntegrationRefusal('scientific_payload_missing')
    payload = json.loads(payload_json)
    if _canonical_digest(payload) != scientific_sha256:
        raise IntegrationRefusal('scientific_payload_digest_mismatch')
    if payload.get('serving_eligibility') != SERVING_ELIGIBILITY:
        raise IntegrationRefusal('serving_eligibility_violation')
    if payload.get('clinical_use_authorized') is not CLINICAL_USE_AUTHORIZED:
        raise IntegrationRefusal('clinical_use_violation')
    return {
        'result_id': result_row['result_id'],
        'result_sha256': scientific_sha256,
        'serving_eligibility': SERVING_ELIGIBILITY,
        'clinical_use_authorized': CLINICAL_USE_AUTHORIZED,
        'score_interpretation': SCORE_INTERPRETATION,
        'model': {key: payload[key] for key in (
            'model_id', 'model_version', 'protocol_id',
            'execution_profile', 'bundle_dir_name', 'manifest_sha256',
            'source_sha256')},
        'raw_model_score': payload['raw_model_score'],
        'raw_model_log_odds': payload['raw_model_log_odds'],
        'calibrated_research_score': payload['calibrated_research_score'],
        'calibrated_log_odds': payload['calibrated_log_odds'],
        'calibration_meta': payload['calibration_meta_json'],
        'shap': payload['shap_json'],
        'lime_status': payload['lime_status'],
        'lime': payload['lime_json'],
        'lime_meta': payload['lime_meta_json'],
        'fold_dispersion': payload['fold_dispersion_json'],
        'limitations': payload['limitations_json'],
        'sibling_sha256s': {name: payload[target] for name, target in (
            ('model.joblib', 'model_joblib_sha256'),
            ('preprocessing.json', 'preprocessing_json_sha256'),
            ('calibration.json', 'calibration_json_sha256'),
            ('shap_background.json', 'shap_background_sha256'),
            ('evaluation_summary.json', 'evaluation_summary_sha256'),
            ('protocol.md', 'protocol_md_sha256'))},
    }


# --------------------------------------------------------------------------- #
# One-call positive-path orchestration (test composition convenience)
# --------------------------------------------------------------------------- #

FABRICATED_INPUTS = {'age': 52, 'sex': 1, 'cp': 3, 'trestbps': 130,
                     'restecg': 0}
FABRICATED_UNITS = {'age': 'years', 'trestbps': 'mmHg'}
FABRICATED_MISSING = {}


def fabricated_ids() -> dict:
    """Fresh canonical-UUID identities for one candidate run (fabricated)."""
    return {
        'assessment_id': str(uuid.uuid4()),
        'attempt_id': str(uuid.uuid4()),
        'snapshot_id': str(uuid.uuid4()),
        'patient_id': str(uuid.uuid4()),
        'assignment_id': str(uuid.uuid4()),
        'consent_id': str(uuid.uuid4()),
        'health_profile_id': str(uuid.uuid4()),
        'profile_sha256': uuid.uuid4().hex + uuid.uuid4().hex,
        'worker_id': 'a15-integration-worker',
        'fence_token': uuid.uuid4().hex + uuid.uuid4().hex,
        'result_id': str(uuid.uuid4()),
        'generation': 1,
        'lime_seed': 20261026,
    }


def seed_disposable_fabric(db, ids: dict, *, snapshot: dict,
                           lease_until: int = 1600) -> None:
    """Seed the disposable TX-R2 fabric with the wire-format identities, the
    real panel constants and the immutable snapshot digest. The activation
    marker starts ACTIVE (test-controlled double) and the durable
    high-water anchor is established by ``seed()`` (fixture-side simulation
    of the independent authority; TX-R2 tests prove true independence)."""
    constants = _c2_constants()
    db.seed(
        lease_until=lease_until,
        assessment_id=ids['assessment_id'],
        attempt_id=ids['attempt_id'],
        snapshot_id=ids['snapshot_id'],
        patient_id=ids['patient_id'],
        assignment_id=ids['assignment_id'],
        consent_id=ids['consent_id'],
        worker_id=ids['worker_id'],
        fence_token=ids['fence_token'],
        generation=ids['generation'],
        snapshot_sha256=snapshot['snapshot_sha256'],
        panel_id=constants.PANEL_ID,
        panel_version=constants.PANEL_VERSION,
        panel_contract_sha256=constants.PANEL_CONTRACT_SHA256,
    )


def read_result_row(db, attempt_id: str) -> dict | None:
    row = db.db.execute(
        'SELECT result_id, assessment_id, attempt_id, generation, snapshot_id,'
        ' result_sha256, serving_eligibility, clinical_use_authorized,'
        ' scientific_payload_json, scientific_sha256'
        ' FROM inference_result WHERE attempt_id=?', (attempt_id,)).fetchone()
    if row is None:
        return None
    return dict(zip(('result_id', 'assessment_id', 'attempt_id',
                     'generation', 'snapshot_id', 'result_sha256',
                     'serving_eligibility', 'clinical_use_authorized',
                     'scientific_payload_json', 'scientific_sha256'), row))


def run_candidate(*, db, package, token: str, ids: dict, clock,
                  inputs=None, units=None, missing_reasons=None,
                  source_kind=None, expected_bundle_binding: dict | None = None,
                  after_lock_acquired=None) -> SimpleNamespace:
    """Full positive-path candidate run on the disposable fabric.

    Snapshot fabrication -> wire dispatch (snapshot-verified) -> isolated
    worker IPC -> backend scientific response validation -> atomic durable
    publication (TX-R2) -> patient/doctor projections. Every failure point
    refuses with an ``IntegrationRefusal`` and publishes nothing. Returns a
    namespace with the run artifacts; raises on any refusal.
    """
    from term1_ai_worker import synthetic_ipc_harness as harness
    inputs = FABRICATED_INPUTS if inputs is None else inputs
    units = FABRICATED_UNITS if units is None else units
    missing_reasons = (FABRICATED_MISSING if missing_reasons is None
                       else missing_reasons)
    constants = _c2_constants()
    source_kind = source_kind or constants.SOURCE_KIND_MANUAL

    snapshot = fabricate_snapshot(
        assessment_id=ids['assessment_id'], patient_id=ids['patient_id'],
        assignment_id=ids['assignment_id'], consent_id=ids['consent_id'],
        health_profile_id=ids['health_profile_id'],
        profile_sha256=ids['profile_sha256'],
        inputs=inputs, units=units, missing_reasons=missing_reasons,
        source_kind=source_kind)
    seed_disposable_fabric(db, ids, snapshot=snapshot)

    # Parent-side capture + mirror authentication BEFORE any spawn (the
    # accepted A1.3 discipline): the trusted calibration literals and the six
    # sibling digests the backend validator compares against are established
    # from authenticated capture bytes, never from the worker's response.
    binding = harness.authenticate_and_bind_development_capture(
        package.bundle_dir, signing_key=package.signing_key)
    identity = {key: value for key, value in binding.items()
                if key not in ('calibration', 'sibling_sha256s')}
    if expected_bundle_binding is not None and binding != expected_bundle_binding:
        # An independently pinned expectation (e.g. from an earlier reviewed
        # run) must match the freshly authenticated capture exactly.
        raise IntegrationRefusal('expected_artifact_binding_mismatch')

    request = build_dispatch_request(
        snapshot['envelope'], snapshot['snapshot_sha256'],
        snapshot_id=ids['snapshot_id'], attempt_id=ids['attempt_id'],
        generation=ids['generation'], fence_token=ids['fence_token'],
        worker_id=ids['worker_id'], lime_seed=ids['lime_seed'])

    binding_path = Path(package.root) / 'expected_artifact_binding.json'
    binding_path.write_bytes(harness.canonical(binding))
    proc, port = spawn_isolated_worker(
        package, binding_path=binding_path, token=token)
    try:
        status, body = post_inference_request(port, request, token=token)
    finally:
        _terminate(proc)

    stored, wire_digest = validate_worker_response(
        request, status, body, expected_identity=identity,
        sibling_sha256s=binding['sibling_sha256s'],
        trusted_calibration=binding['calibration'])
    if stored is None:
        raise IntegrationRefusal('worker_failure_shape')
    result_sha = complete_publication(
        db, request=request, stored=stored,
        wire_result_sha256=wire_digest, clock=clock,
        result_id=ids['result_id'],
        after_lock_acquired=after_lock_acquired)
    result_row = read_result_row(db, ids['attempt_id'])
    return SimpleNamespace(
        snapshot=snapshot, request=request, stored=stored,
        wire_result_sha256=wire_digest, result_sha256=result_sha,
        result_row=result_row, identity=identity, binding=binding,
        status='PUBLISHED_CANDIDATE')
