"""Artificial signed metadata; no historical artifacts or evidence."""
import copy
import hashlib
import json
from types import SimpleNamespace
import pytest
from ai.packaging import _compute_manifest_attestation_hmac
from term1_ai_worker.manifest_evidence import authenticated_manifest_versions, EvidenceRefusal

KEY = b'synthetic manifest key material only 123'
VERSIONS = {'python':'3.11.9','numpy':'1.26.4','scipy':'1.15.3','scikit_learn':'1.6.1','joblib':'1.4.2','threadpoolctl':'3.6.0'}


def fixture(metadata=True):
    doc = {'fixture': 'synthetic'}
    if metadata:
        doc['producer_metadata'] = {'schema_version':'term1.producer-metadata/v1', 'software_versions':copy.deepcopy(VERSIONS)}
    key_id, mac = _compute_manifest_attestation_hmac(doc, KEY)
    doc['local_producer_attestation'] = {'scheme':'hmac-sha256-local-producer-v1','key_id':key_id,'hmac_sha256':mac}
    raw = json.dumps(doc, sort_keys=True).encode()
    descriptor = SimpleNamespace(manifest=doc, producer_authenticated=True, safe_for_pickle_deserialization=True, integrity_verified_only_not_authenticated=False)
    return raw, hashlib.sha256(raw).hexdigest(), descriptor


def run(raw, digest, descriptor, key=KEY):
    return authenticated_manifest_versions(raw, expected_sha256=digest, signing_key=key, descriptor=descriptor)


def test_authenticated_metadata_and_missing():
    raw, digest, desc = fixture()
    assert run(raw, digest, desc) == VERSIONS
    raw, digest, desc = fixture(False)
    with pytest.raises(EvidenceRefusal, match='unproven'): run(raw, digest, desc)


def test_wrong_key_digest_descriptor_and_duplicates():
    raw, digest, desc = fixture()
    for r, d, obj, key in [(raw, digest, desc, b'X'*32), (raw+b' ', digest, desc, KEY),
        (raw, digest, SimpleNamespace(manifest=desc.manifest, producer_authenticated=False, safe_for_pickle_deserialization=True, integrity_verified_only_not_authenticated=False), KEY)]:
        with pytest.raises(EvidenceRefusal): run(r,d,obj,key)
    duplicate = b'{"fixture":1,"fixture":2}'
    with pytest.raises(EvidenceRefusal, match='malformed'): run(duplicate, hashlib.sha256(duplicate).hexdigest(), desc)


@pytest.mark.parametrize('change', ['extra','missing','unknown_schema','invalid_version'])
def test_strict_metadata_refusal(change):
    raw, _, desc = fixture()
    doc = json.loads(raw)
    meta = doc['producer_metadata']
    if change == 'extra': meta['other'] = 1
    if change == 'missing': del meta['software_versions']['python']
    if change == 'unknown_schema': meta['schema_version'] = 'other'
    if change == 'invalid_version': meta['software_versions']['python'] = 'x\n'
    att = doc.pop('local_producer_attestation')
    att['key_id'], att['hmac_sha256'] = _compute_manifest_attestation_hmac(doc, KEY)
    doc['local_producer_attestation'] = att
    raw = json.dumps(doc).encode()
    desc.manifest = doc
    with pytest.raises(EvidenceRefusal, match='malformed'): run(raw, hashlib.sha256(raw).hexdigest(), desc)


def test_real_synthetic_bundle_verifier_authenticates_metadata(tmp_path):
    from tests.experiments.diagnostic_fixtures import make_simulated_accepted_bundle
    from ai.packaging import verify_trusted_local_bundle
    fixture = make_simulated_accepted_bundle(tmp_path)
    path = fixture.bundle_dir / 'manifest.json'
    doc = json.loads(path.read_text(encoding='utf-8'))
    doc['producer_metadata'] = {'schema_version':'term1.producer-metadata/v1', 'software_versions': VERSIONS}
    att = doc.pop('local_producer_attestation')
    key = fixture.key_path.read_bytes()
    att['key_id'], att['hmac_sha256'] = _compute_manifest_attestation_hmac(doc, key)
    doc['local_producer_attestation'] = att
    raw = (json.dumps(doc, indent=2, sort_keys=True, ensure_ascii=True, allow_nan=False) + '\n').encode()
    path.write_bytes(raw)
    descriptor = verify_trusted_local_bundle(fixture.bundle_dir, trusted_local_root=fixture.trusted_root, signing_key=key)
    assert run(raw, hashlib.sha256(raw).hexdigest(), descriptor, key) == VERSIONS
