"""Synthetic-only IPC harness for the disabled A1 AI/backend integration — A1.3.

This module wires the EXISTING, reviewed pieces into one explicitly isolated,
fabricated-artifact path:

* the disabled-worker wire schema (``backend.app.term1_c2.worker.validate_request``),
* the reviewed scientific projection (``term1_ai_worker.scientific_wire.project_scientific``),
* the PROPOSED response validator (``backend.app.term1_c2.proposed_response.validate_synthetic_response``).

It is **not** wired to dispatch, CAS, persistence or publication, and the
operational backend and the disabled worker remain exactly as reviewed: every
live request to the worker still ends in ``real_ai_not_authorized``. No
operational path imports this module or the test-only spawned worker; it is a
test-side integration harness. Note: this module intentionally imports the
reviewed ``backend.app.term1_c2`` contract modules for reuse; isolation is
established by test-only entrypoints and by nothing importing them on an
operational path — never by AST-import checks, which prove nothing transitive.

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
import socket
import time
import uuid
from pathlib import Path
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
                      lime_config=None, lime_quality_policy=None,
                      expected_identity=None):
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

    identity = IDENTITY if expected_identity is None else dict(expected_identity)
    boundary = ('legacy_contract_literals' if expected_identity is None
                else 'caller_supplied_authenticated_capture')
    doc = {key: request[key] for key in BINDING_FIELDS}
    doc.update(identity)
    doc.update(projection)
    doc['sibling_sha256s'] = dict(sibling_sha256s)
    doc['status'] = 'PENDING_REVIEW'
    doc['reason_code'] = None
    doc['result_sha256'] = reconstructed_result_digest(request, doc, sibling_sha256s)
    return SimpleNamespace(request=request, payload=payload, result=result,
                           projection=projection, doc=doc,
                           expected_identity=identity, identity_boundary=boundary)


def failure_response(request, status, reason_code):
    """Assemble a failure-shaped proposed response (test/review material)."""
    doc = {key: request[key] for key in BINDING_FIELDS}
    doc['status'] = status
    doc['reason_code'] = reason_code
    return doc


def validate_wire_bytes(request, raw_body, *, sibling_sha256s,
                        trusted_calibration, expected_identity=None):
    """Validate the ACTUAL received response bytes, with no normalization.

    Duplicate keys (any depth), invalid UTF-8, non-finite constants and
    non-canonical encodings are refused by the underlying byte-exact
    validator. This is the path to use for bytes that crossed a transport.
    """
    if expected_identity is None:
        return validate_synthetic_response(
            request, raw_body, trusted_sibling_sha256s=sibling_sha256s,
            trusted_calibration=trusted_calibration)
    from backend.app.term1_c2.proposed_response import (
        validate_synthetic_response_against_expected_identity)
    return validate_synthetic_response_against_expected_identity(
        request, raw_body, trusted_sibling_sha256s=sibling_sha256s,
        trusted_calibration=trusted_calibration,
        expected_identity=dict(expected_identity))


def validate_wire_document(request, doc, *, sibling_sha256s, trusted_calibration,
                           expected_identity=None):
    """Validate a proposed response against caller-supplied trusted bindings.

    Dict convenience for tests that build/mutate documents; re-encodes with
    canonical() first. Never use this for bytes received over a transport —
    use validate_wire_bytes instead.
    """
    return validate_wire_bytes(
        request, canonical(doc), sibling_sha256s=sibling_sha256s,
        trusted_calibration=trusted_calibration,
        expected_identity=expected_identity)


# --------------------------------------------------------------------------- #
# A1.3-F01/F02 — actual-artifact boundary (fabricated, trained, authenticated)
#
# Everything below reuses the A1.2 synthetic fixtures discipline: a genuinely
# trained synthetic D-047-profile package is built in-test, its owner-accepted
# state is simulated exactly as in the A1.2 accepted-variant fixture, the
# capture is authenticated with the test-only signing key, and the predictor
# is created only through the real verified-byte loader. NOTHING here reads,
# hashes or deserializes the historical D-047 artifact; the D-047 literal
# IDENTITY constants remain a separate, contract-shape boundary.
# --------------------------------------------------------------------------- #

# Wire-contract placeholder ONLY (see artifact_identity_from_capture). This is
# invented synthetic test material: not an A1.2 authenticated source digest,
# not an accepted-bundle binding, and never evidence about any artifact's
# provenance. The A1.2 accepted-twin fixture below reuses the same literal
# solely so the twin's research_authorization block is self-consistent fab
# material; it authenticates nothing about any real or historical source.
SYNTHETIC_ARTIFACT_SOURCE_SHA256 = 'd' * 64


def _train_package(root, name, *, accepted):
    from ai.filesystem_security import ensure_private_directory
    from ai.panels import DA_A2_RESTING_PANEL
    from ai.packaging import get_or_create_local_signing_key, package_research_bundle
    from ai.training import train_research_model
    from ai.diagnostic_inference import DIAGNOSTIC_TARGET_BUNDLE
    from tests.experiments.diagnostic_fixtures import (
        FAST_DIAGNOSTIC_CONFIG, make_synthetic_resting_cohort)

    root = Path(root)
    trusted_root = ensure_private_directory(root / 'trusted_root')
    key_dir = ensure_private_directory(root / 'private_keys')
    key_path = key_dir / 'synthetic_local_bundle_hmac_v1.key'
    signing_key = get_or_create_local_signing_key(key_path)
    records, labels = make_synthetic_resting_cohort()
    run = train_research_model(
        records, labels, DA_A2_RESTING_PANEL,
        model_id=DIAGNOSTIC_TARGET_BUNDLE['expected_model_id'],
        development_cohort_id='synthetic_cleveland',
        development_dataset_id='DA-A2:synthetic_test',
        synthetic_data_confirmed=True,
        config=FAST_DIAGNOSTIC_CONFIG)
    if run.selected_model_family != 'l2_logistic_regression':
        raise AssertionError('fixture must remain the L2 LR synthetic model')
    bundle_dir = trusted_root / name
    package_research_bundle(run, bundle_dir, signing_key=signing_key)
    if accepted:
        # A1.2 accepted-variant pattern: extend manifest with a SYNTHETIC
        # source binding, re-sign with the test-only key, then write the
        # marker. The synthetic byte loader refuses this shape by design;
        # this twin exists only to exercise the INVENTORY-authenticating
        # A1.2 capture path end to end.
        from ai.packaging import (
            _compute_manifest_attestation_hmac, write_bundle_acceptance_marker)
        manifest_path = bundle_dir / 'manifest.json'
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        manifest['research_authorization'] = {
            'expected_source_sha256': SYNTHETIC_ARTIFACT_SOURCE_SHA256}
        core = {k: v for k, v in manifest.items() if k != 'local_producer_attestation'}
        key_id, mac = _compute_manifest_attestation_hmac(core, signing_key)
        manifest['local_producer_attestation']['key_id'] = key_id
        manifest['local_producer_attestation']['hmac_sha256'] = mac
        manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + '\n',
                                 encoding='utf-8')
        write_bundle_acceptance_marker(
            bundle_dir, expected_source_sha256=SYNTHETIC_ARTIFACT_SOURCE_SHA256,
            accepted_by='SYNTHETIC TEST - NO HUMAN SIGNATURE',
            detail='A1.3 synthetic accepted twin. No real source, no human signature.')
    return SimpleNamespace(root=root, trusted_root=trusted_root, bundle_dir=bundle_dir,
                           key_path=key_path, signing_key=signing_key)


def build_synthetic_development_package(root, name='a13_synthetic_ipc_artifact_v1'):
    """Plain synthetic development package: synthetic-only, LOADABLE (no marker).

    The predictor binds to this artifact. It carries no research_authorization
    and no marker, exactly like the A1.2 synthetic package fixture family.
    """
    return _train_package(root, name, accepted=False)


def build_synthetic_accepted_package(root, name='a13_synthetic_ipc_accepted_twin_v1'):
    """Accepted-variant twin: MARKER-bearing, authenticated via the A1.2 capture
    INVENTORY checks. Exists only to exercise the authenticated-capture leg end
    to end. By design NOT loadable through the synthetic byte loader (a
    real-shaped manifest is unconditionally refused). Never conflated with the
    development package.
    """
    return _train_package(root, name, accepted=True)


def capture_artifact_inventory(bundle_dir):
    """Read the A1.2 capture INVENTORY (manifest + marker + six siblings)."""
    from term1_ai_worker.captured_bundle import INVENTORY
    bundle_dir = Path(bundle_dir)
    return {name: (bundle_dir / name).read_bytes() for name in INVENTORY}


def capture_development_inventory(bundle_dir):
    """Read the loader's exact inventory (manifest + six siblings; no marker)."""
    from term1_ai_worker.captured_bundle import SIBLINGS
    bundle_dir = Path(bundle_dir)
    return {name: (bundle_dir / name).read_bytes()
            for name in ('manifest.json', *SIBLINGS)}


def authenticate_synthetic_development_capture(captured, *, signing_key,
                                               expected_manifest_sha256):
    """Synthetic-only authentication of the development inventory.

    Mirrors exactly the checks the verified-byte loader performs on the
    captured mapping: immutable bytes, per-file and aggregate bounds, pinned
    manifest digest, producer-HMAC over the manifest core, exact files-table
    inventory, per-sibling size/digest, mandatory sibling JSON parseability,
    synthetic-only eligibility, and refusal of any research_authorization.
    This is a TEST-SIDE boundary established before inference; it is NOT
    verify_captured_bytes (the accepted-inventory route used on the twin) and
    NOT historical admission.
    """
    import hmac
    import json as _json
    from term1_ai_worker.captured_bundle import MAX_FILE, MAX_TOTAL, SIBLINGS

    def refuse(code):
        raise ValueError(code)

    if (type(captured) is not dict or set(captured) != {'manifest.json', *SIBLINGS}
            or type(signing_key) is not bytes or not 32 <= len(signing_key) <= 4096
            or type(expected_manifest_sha256) is not str
            or len(expected_manifest_sha256) != 64
            or any(c not in '0123456789abcdef' for c in expected_manifest_sha256)):
        refuse('invalid_input')
    files = dict(captured)
    if (any(type(data) is not bytes or len(data) > MAX_FILE for data in files.values())
            or sum(map(len, files.values())) > MAX_TOTAL):
        refuse('capture_bounds')
    manifest_raw = files['manifest.json']
    if not hmac.compare_digest(hashlib.sha256(manifest_raw).hexdigest(),
                               expected_manifest_sha256):
        refuse('manifest_mismatch')

    def _unique(pairs):
        out = {}
        for k, v in pairs:
            if k in out:
                refuse('duplicate_json_key')
            out[k] = v
        return out

    try:
        manifest = _json.loads(manifest_raw.decode('utf-8'), object_pairs_hook=_unique,
                               parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
        if type(manifest) is not dict:
            refuse('malformed_json')
        att = manifest['local_producer_attestation']
        core = {k: v for k, v in manifest.items() if k != 'local_producer_attestation'}
        encoded = _json.dumps(core, sort_keys=True, separators=(',', ':'),
                              ensure_ascii=True, allow_nan=False).encode('utf-8')
        key_id = hashlib.sha256(signing_key).hexdigest()[:16]
        mac = hmac.new(signing_key, encoded, hashlib.sha256).hexdigest()
        if (type(att) is not dict or att.get('scheme') != 'hmac-sha256-local-producer-v1'
                or not hmac.compare_digest(str(att.get('key_id')), key_id)
                or not hmac.compare_digest(str(att.get('hmac_sha256')), mac)):
            refuse('authentication_failed')
        if manifest.get('research_authorization') is not None:
            refuse('real_shaped_manifest_refused')
        if manifest.get('eligibility', {}).get('synthetic_only') is not True:
            refuse('synthetic_only_required')
        table = manifest['files']
        if type(table) is not dict or set(table) != set(SIBLINGS):
            refuse('inventory_mismatch')
        for name in SIBLINGS:
            record, data = table[name], files[name]
            if (type(record) is not dict or type(record.get('size_bytes')) is not int
                    or record['size_bytes'] != len(data)
                    or not isinstance(record.get('sha256'), str)
                    or not hmac.compare_digest(record['sha256'],
                                               hashlib.sha256(data).hexdigest())):
                refuse('sibling_mismatch')
        for name in ('preprocessing.json', 'calibration.json',
                     'shap_background.json', 'evaluation_summary.json'):
            parsed = _json.loads(files[name].decode('utf-8'), object_pairs_hook=_unique)
            if type(parsed) is not dict:
                refuse('malformed_json')
    except ValueError:
        raise
    except (KeyError, UnicodeError, OverflowError, RecursionError, TypeError):
        refuse('malformed_capture')


def authenticate_captured(captured, *, bundle_name, signing_key,
                          expected_manifest_sha256,
                          expected_source_sha256=SYNTHETIC_ARTIFACT_SOURCE_SHA256):
    from term1_ai_worker.captured_bundle import verify_captured_bytes
    verify_captured_bytes(captured, bundle_name=bundle_name,
                          expected_manifest_sha256=expected_manifest_sha256,
                          expected_source_sha256=expected_source_sha256,
                          signing_key=signing_key)


def capture_sha256(captured, name):
    return hashlib.sha256(captured[name]).hexdigest()


def artifact_identity_from_capture(bundle_name, captured):
    """Derive the expected artifact identity from AUTHENTICATED capture bytes.

    Anything the capture cannot attest fails closed rather than being invented.
    """
    manifest = json.loads(captured['manifest.json'])
    authorization = manifest.get('research_authorization')
    if (isinstance(authorization, dict)
            and isinstance(authorization.get('expected_source_sha256'), str)):
        source = authorization['expected_source_sha256']
    else:
        # Synthetic development packages carry no source binding at all
        # (A1.2 established exactly this: such packages carry
        # SYNTHETIC_PACKAGE_SOURCE_UNAUTHENTICATED and no caller-supplied
        # source metadata is represented as authenticated source evidence).
        # The literal 'd'*64 is a WIRE-CONTRACT PLACEHOLDER so the proposed
        # response document has a 64-hex field to carry; it is NOT an A1.2
        # authenticated source digest, is NOT consistent with any A1.2
        # accepted-bundle convention, and must never be cited as one.
        source = SYNTHETIC_ARTIFACT_SOURCE_SHA256
    return {
        'model_id': manifest['model']['model_id'],
        'model_version': manifest['model']['model_version'],
        'protocol_id': manifest['model']['protocol_id'],
        'execution_profile': manifest['model']['execution_profile'],
        'bundle_dir_name': bundle_name,
        'manifest_sha256': capture_sha256(captured, 'manifest.json'),
        'source_sha256': source,
        'serving_eligibility': 'RESEARCH_ONLY',
        'clinical_use_authorized': False,
    }


def trusted_calibration_from_capture(captured):
    """Calibration literals established INDEPENDENTLY from authenticated bytes."""
    calibration = json.loads(captured['calibration.json'])
    return {key: calibration[key] for key in ('intercept', 'slope', 'input_link',
                                              'fit_scope', 'development_prevalence')}


def build_expected_artifact_binding(bundle_name, captured):
    """Immutable expected binding derived from an AUTHENTICATED capture.

    Callers must have run authenticate_synthetic_development_capture (or the
    A1.2 INVENTORY route) on ``captured`` first. Produces the caller-supplied
    expected identity plus independent calibration literals and the six sibling
    digests, exactly as the response must echo them. Never trusts, re-labels or
    re-signs anything.
    """
    return {**artifact_identity_from_capture(bundle_name, captured),
            'calibration': trusted_calibration_from_capture(captured),
            'sibling_sha256s': trusted_sibling_digests_from_capture(captured)}


def authenticate_and_bind_development_capture(bundle_dir, *, signing_key):
    """Parent-side: capture, mirror-authenticate and derive the immutable binding."""
    captured = capture_development_inventory(bundle_dir)
    authenticate_synthetic_development_capture(
        captured, signing_key=signing_key,
        expected_manifest_sha256=capture_sha256(captured, 'manifest.json'))
    return build_expected_artifact_binding(Path(bundle_dir).name, captured)


def trusted_sibling_digests_from_capture(captured):
    return {name: capture_sha256(captured, name) for name in SIBLINGS}


def artifact_loader_capture(captured):
    """Subset of the capture bound to the byte loader's exact key set."""
    return {name: data for name, data in captured.items() if name in {'manifest.json', *SIBLINGS}}


def load_artifact_predictor(bundle_dir, captured, *, signing_key, trusted_root,
                            manifest_sha256):
    import ai.inference as inference
    return inference.ResearchCadPredictor.from_verified_synthetic_bytes(
        Path(bundle_dir), trusted_local_root=Path(trusted_root),
        signing_key=signing_key, manifest_sha256=manifest_sha256,
        captured=artifact_loader_capture(captured))


def executor_handle(*, bundle_dir, trusted_root, signing_key,
                    expected_source_sha256, request, expected_binding=None,
                    load_marker_path=None, load_entry_marker_path=None):
    # expected_source_sha256 is accepted for CLI symmetry with the A1.2
    # accepted-INVENTORY route; the synthetic development inventory is
    # authenticated by manifest pin + HMAC + files table instead. The
    # identity's source binding is a wire-contract placeholder ('d'*64):
    # not an A1.2-authenticated source digest and never cited as one.
    """Single-request pipeline shared by the test-only isolated synthetic worker.

    Authenticates, loads through the real verified-byte loader, computes the
    actual synthetic prediction, projects it and returns the proposed response
    document. Synthetic-only; never authorizes anything.
    """
    from ai.lime_explainability import LimeConfig
    from ai.lime_quality import LimeQualityPolicy
    from ai.panels import validate_clinical_record
    from term1_ai_worker.scientific_wire import project_scientific

    bundle_dir = Path(bundle_dir)
    bundle_name = bundle_dir.name
    if expected_binding is None:
        raise ValueError('expected_artifact_binding_required')
    captured = capture_development_inventory(bundle_dir)
    manifest_sha = capture_sha256(captured, 'manifest.json')
    authenticate_synthetic_development_capture(
        captured, signing_key=signing_key, expected_manifest_sha256=manifest_sha)
    identity = artifact_identity_from_capture(bundle_name, captured)
    siblings = trusted_sibling_digests_from_capture(captured)
    captured_binding = build_expected_artifact_binding(bundle_name, captured)
    if captured_binding != expected_binding:
        # Substitution control: an independently valid, correctly HMAC-signed
        # package that differs from the parent-established expectation is
        # refused BEFORE any deserialization occurs.
        raise ValueError('expected_artifact_binding_mismatch')
    if request['missing_reasons']:
        return failure_response(request, 'INFERENCE_ABSTAINED', 'optional_panel_field_missing')
    # Loader-entry marker: written ONLY when the verified-byte loader is
    # actually entered, immediately before the call. This establishes absence
    # of loader invocation on the refused-substitution path (not merely
    # absence of successful loader completion). Test-only; never produced or
    # consumed by any operational path.
    if load_entry_marker_path is not None:
        Path(load_entry_marker_path).write_text('{"loader_entered": true}', encoding='utf-8')
    predictor = load_artifact_predictor(bundle_dir, captured, signing_key=signing_key,
                                        trusted_root=trusted_root,
                                        manifest_sha256=manifest_sha)
    # Loader-completion marker: written only after the loader returns.
    if load_marker_path is not None:
        Path(load_marker_path).write_text('{"loader_completed": true}', encoding='utf-8')
    payload = {'synthetic': True, 'panel_id': PANEL_ID,
               'features': dict(request['inputs']), 'units': dict(request['units']),
               'missing_reasons': dict(request['missing_reasons'])}
    validated = validate_clinical_record(payload, predictor.panel, require_synthetic=True)
    if validated.missing_fields_with_reason:
        return failure_response(request, 'INFERENCE_ABSTAINED',
                                'optional_panel_field_missing')
    result = predictor.predict_research_only(
        payload, lime_config=LimeConfig(), lime_quality_policy=LimeQualityPolicy())
    projection = project_scientific(result, predictor._calibrator)
    doc = {key: request[key] for key in BINDING_FIELDS}
    doc.update(identity)
    doc.update(projection)
    doc['sibling_sha256s'] = dict(siblings)
    doc['status'] = 'PENDING_REVIEW'
    doc['reason_code'] = None
    doc['result_sha256'] = reconstructed_result_digest(request, doc, siblings)
    return doc


# --------------------------------------------------------------------------- #
# A1.3-F03/F04 — bounded test-only client and completion/replay guard
# --------------------------------------------------------------------------- #

class SyntheticIpcError(RuntimeError):
    """Bounded client/ledger failure. Test-only; never crosses into production."""

HEADER_CAP = 16 * 1024
RESPONSE_CAP = 512 * 1024


def synthetic_post(port, payload, *, token, deadline_s=10.0):
    """Bounded 127.0.0.1 POST returning (status:int, body:bytes).

    Enforces exact framing, response-size caps and a caller-chosen deadline.
    Any deviation raises SyntheticIpcError. Test-only support code.
    """
    body = canonical(payload)
    header = (f'POST /internal/ai/v1/infer HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n'
              f'Authorization: Bearer {token}\r\nContent-Type: application/json\r\n'
              f'Content-Length: {len(body)}\r\nConnection: close\r\n\r\n').encode('ascii')
    deadline = time.monotonic() + deadline_s

    def remaining():
        left = deadline - time.monotonic()
        if left <= 0:
            raise SyntheticIpcError('deadline_exceeded')
        return left

    try:
        with socket.create_connection(('127.0.0.1', port), timeout=deadline_s) as conn:
            conn.settimeout(deadline_s)
            pending = memoryview(header + body)
            while pending:
                remaining()
                count = conn.send(pending)
                if not count:
                    raise SyntheticIpcError('connection_closed')
                pending = pending[count:]
            received = bytearray()
            while b'\r\n\r\n' not in received:
                conn.settimeout(remaining())
                chunk = conn.recv(min(4096, HEADER_CAP + 1 - len(received)))
                if not chunk:
                    raise SyntheticIpcError('malformed_response_headers')
                received.extend(chunk)
                if b'\r\n\r\n' not in received and len(received) > HEADER_CAP:
                    raise SyntheticIpcError('response_headers_too_large')
            raw_headers, rest = bytes(received).split(b'\r\n\r\n', 1)
            if len(raw_headers) > HEADER_CAP:
                raise SyntheticIpcError('response_headers_too_large')
            lines = raw_headers.decode('ascii').split('\r\n')
            status_line = lines[0].split(' ', 2)
            if len(status_line) < 2 or status_line[0] != 'HTTP/1.1' or not status_line[1].isdigit():
                raise SyntheticIpcError('malformed_status_line')
            status = int(status_line[1])
            headers = {}
            for line in lines[1:]:
                if ':' not in line:
                    raise SyntheticIpcError('malformed_header_line')
                name, value = line.split(':', 1)
                key = name.strip().lower()
                if not key or key in headers:
                    raise SyntheticIpcError('duplicate_or_empty_header')
                headers[key] = value.strip()
            if 'transfer-encoding' in headers:
                raise SyntheticIpcError('transfer_encoding_refused')
            if headers.get('content-type') != 'application/json':
                raise SyntheticIpcError('response_content_type_refused')
            length_field = headers.get('content-length', '')
            if (not length_field.isascii() or not length_field.isdigit()
                    or len(length_field) > 6 or int(length_field) > RESPONSE_CAP):
                raise SyntheticIpcError('response_content_length_invalid')
            expected = int(length_field)
            data = bytearray(rest)
            if len(data) > expected:
                raise SyntheticIpcError('response_body_oversize')
            while len(data) < expected:
                conn.settimeout(remaining())
                chunk = conn.recv(min(65536, expected - len(data)))
                if not chunk:
                    raise SyntheticIpcError('response_truncated')
                data += chunk
            return status, bytes(data)
    except SyntheticIpcError:
        raise
    except (socket.timeout, TimeoutError):
        raise SyntheticIpcError('deadline_exceeded') from None
    except (OSError, ValueError, UnicodeError) as exc:
        raise SyntheticIpcError(f'transport_failure:{type(exc).__name__}') from None


class CompletionLedger:
    """TEST-ONLY bounded duplicate-completion/replay guard.

    This is NOT the production CAS. Live eligibility (fence consumption,
    generation compare-and-swap, snapshot/consent/assignment reauthorization,
    exactly-once completion) requires the atomic SQLite transaction obligations
    recorded for A1.4 — including the SAFE_SCOPE barrier and
    ``tr_result_insert_forbidden`` — and is documented, not implemented, here.
    """

    def __init__(self):
        self._seen = {}

    @staticmethod
    def key(request):
        return (request['assessment_id'], request['attempt_id'])

    @staticmethod
    def token(request):
        return hashlib.sha256(canonical({
            key: request[key] for key in
            ('assessment_id', 'attempt_id', 'generation', 'fence_token',
             'snapshot_sha256')})).hexdigest()

    def consume(self, request):
        """Consume one completion. Exact replay refuses; fence mismatch refuses."""
        key, token = self.key(request), self.token(request)
        prior = self._seen.get(key)
        if prior is None:
            self._seen[key] = token
            return {'attempt_id': key[1], 'generation': request['generation'],
                    'completion': 'CONSUMED', 'completion_token': token}
        if prior == token:
            raise SyntheticIpcError('duplicate_completion')
        raise SyntheticIpcError('completion_fence_mismatch')
