"""Synthetic byte comparison only; no custody or authorization is implied."""
import hashlib
from unittest.mock import patch

import pytest

from term1_ai_worker.captured_bundle import INVENTORY
from term1_ai_worker.staged_integrity import StagedIntegrityRefused, verify_source_and_stage
from tests.experiments.test_term1_captured_bundle import case


def verify(case, source=None, staged=None, marker=None):
    bundle, data, digest, source_sha = case
    source = data if source is None else source
    staged = dict(data) if staged is None else staged
    return verify_source_and_stage(source, staged, bundle_name=bundle.bundle_dir.name,
        expected_manifest_sha256=digest, expected_source_sha256=source_sha,
        expected_marker_sha256=marker or hashlib.sha256(data['POST_RUN_ACCEPTANCE.json']).hexdigest(),
        signing_key=bundle.key_path.read_bytes())


def test_exact_bytes_do_not_authorize_or_deserialize(case):
    with patch('joblib.load', side_effect=AssertionError('must not load')) as load:
        assert verify(case) is None
        load.assert_not_called()


@pytest.mark.parametrize('name', sorted(INVENTORY))
def test_stage_substitution_refused_before_deserialization(case, name):
    stage = dict(case[1]); stage[name] = b'{}'
    with patch('joblib.load', side_effect=AssertionError('must not load')) as load:
        with pytest.raises(StagedIntegrityRefused):
            verify(case, staged=stage)
        load.assert_not_called()


def test_marker_pin_mismatch_and_inventory_refused(case):
    with pytest.raises(StagedIntegrityRefused, match='marker_pin_mismatch'):
        verify(case, marker='0' * 64)
    stage = dict(case[1]); stage['QUARANTINED_DO_NOT_TRUST.json'] = b'{}'
    with pytest.raises(StagedIntegrityRefused, match='invalid_input'):
        verify(case, staged=stage)


def test_semantically_valid_changed_marker_requires_exact_pin_and_copy(case):
    import json
    original = case[1]
    altered = dict(original)
    marker = json.loads(original['POST_RUN_ACCEPTANCE.json'])
    marker['additional_synthetic_note'] = 'substitution'
    altered['POST_RUN_ACCEPTANCE.json'] = json.dumps(marker).encode()
    with pytest.raises(StagedIntegrityRefused, match='copy_mismatch'):
        verify(case, staged=altered)
    with pytest.raises(StagedIntegrityRefused, match='marker_pin_mismatch'):
        verify(case, source=altered, staged=altered)


def test_mutable_byte_buffer_refused(case):
    stage = dict(case[1]); stage['model.joblib'] = bytearray(stage['model.joblib'])
    with pytest.raises(StagedIntegrityRefused, match='invalid_input'):
        verify(case, staged=stage)
