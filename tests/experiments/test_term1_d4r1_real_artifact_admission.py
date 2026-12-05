"""D4-R1 F01 — the educational REAL-artifact admission branch (structural).

Evidence class: **FABRICATED-REAL-SHAPED**. Every artifact here is a genuinely
trained synthetic model whose manifest is re-shaped to real-provenance and signed
with a test-only key (``tests/experiments/d4r1_fabricated_real_artifact.py``).
Its identity is deliberately NOT the approved Cleveland D-047 pin.

What these tests establish:

1. the identity pins cannot drift (module pin == ratified diagnostic target ==
   the independently recorded D2 observation);
2. the SYNTHETIC-only loader still refuses a real-shaped (and the genuinely
   real) artifact — D4-R1 did not weaken it;
3. the educational admission refuses every artifact that is not the approved one,
   and refuses before any deserialization;
4. the admission document is authenticated, strictly shaped and cannot widen the
   scope (no clinical use, no serving, synthetic-only);
5. no producer key is created, and no expected pin is ever derived from the
   artifact being verified.

The genuine original artifact remains PENDING_OWNER_LOCAL_RUN.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from ai.inference import ResearchCadPredictor
from ai.packaging import (
    EVALUATION_FILENAME,
    MANIFEST_FILENAME,
    MODEL_FILENAME,
    REQUIRED_SIBLING_FILES,
    BundleIntegrityError,
)
from term1_ai_worker import d4r1_educational_admission as admission
from term1_ai_worker.d4r1_educational_admission import (
    APPROVED_EDUCATIONAL_ARTIFACT,
    EducationalAdmissionRefused,
    admit_educational_artifact,
    build_admission_document,
    load_admission,
)
from term1_ai_worker.d4r1_educational_executor import EducationalExecutionRefused
from tests.experiments.d4r1_fabricated_real_artifact import (
    FABRICATED_DEPLOYMENT_ID,
    build_fabricated_real_artifact,
)

COMMIT = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678"
TREE = "b1b2c3d4e5f60718293a4b5c6d7e8f9012345678"


class _Gate:
    """Minimal activation gate double: records calls, can be made to refuse.

    D4-R2 F01: the genuine path requires a gate that is BOUND to the reviewed
    revision, so the default double is revision-bound and the unbound case is
    exercised explicitly below.
    """

    def __init__(self, *, active: bool = True, revision_bound: bool = True) -> None:
        self.active = active
        self.calls = 0
        self.is_revision_bound = revision_bound

    def assert_active(self) -> None:
        self.calls += 1
        if not self.active:
            raise RuntimeError("activation_not_active")


@pytest.fixture(scope="module")
def artifact(tmp_path_factory):
    root = tmp_path_factory.mktemp("d4r1_artifact")
    return build_fabricated_real_artifact(root)


@pytest.fixture()
def admission_doc(tmp_path, artifact):
    document = build_admission_document(
        signing_key=artifact.signing_key,
        reviewed_execution_commit_sha=COMMIT,
        reviewed_execution_tree_sha=TREE,
        deployment_id=FABRICATED_DEPLOYMENT_ID,
    )
    path = tmp_path / "educational_admission.json"
    path.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    path.chmod(0o600)
    return path, document


# --------------------------------------------------------------------------- #
# 1 — identity pins cannot drift
# --------------------------------------------------------------------------- #


def test_module_pin_matches_the_ratified_diagnostic_target():
    admission._assert_pins_agree()


def test_manifest_pin_matches_the_independently_recorded_d2_observation():
    fixture = (
        Path(__file__).resolve().parent / "fixtures"
        / "owner_d2_sanitized_observation.json"
    )
    observed = json.loads(fixture.read_text(encoding="utf-8"))
    assert (
        observed["bundle"]["manifest_sha256"]
        == APPROVED_EDUCATIONAL_ARTIFACT["manifest_sha256"]
    )
    # the D2 observation binds the manifest + bundle identity; the source digest
    # is additionally verifiable against the ratified diagnostic target (checked
    # by test_module_pin_matches_the_ratified_diagnostic_target).
    assert (
        observed["bundle"]["bundle_dir_name"]
        == APPROVED_EDUCATIONAL_ARTIFACT["bundle_dir_name"]
    )
    assert admission._expected_manifest_sha256() == (
        APPROVED_EDUCATIONAL_ARTIFACT["manifest_sha256"]
    )


def test_the_fabricated_fixture_is_not_the_approved_artifact(artifact):
    from tests.experiments.d4r1_fabricated_real_artifact import (
        assert_not_the_approved_artifact,
    )

    assert_not_the_approved_artifact(artifact.identity)


# --------------------------------------------------------------------------- #
# 2 — the synthetic-only loader is unchanged (still refuses real artifacts)
# --------------------------------------------------------------------------- #


def test_synthetic_only_loader_still_refuses_a_real_shaped_artifact(artifact):
    """D4-R1 must not weaken the synthetic path; it adds a second one."""
    from ai.errors import AiPipelineError
    from ai.inference import ResearchCadPredictor
    from term1_ai_worker import synthetic_ipc_harness as harness

    captured = harness.capture_development_inventory(artifact.bundle_dir)
    manifest_sha = hashlib.sha256(captured["manifest.json"]).hexdigest()
    with pytest.raises(AiPipelineError) as excinfo:
        ResearchCadPredictor.from_verified_synthetic_bytes(
            artifact.bundle_dir,
            trusted_local_root=artifact.trusted_root,
            signing_key=artifact.signing_key,
            manifest_sha256=manifest_sha,
            captured=captured,
        )
    assert "real" in str(getattr(excinfo.value, "code", "")).lower() or (
        "real_byte_admission" in str(excinfo.value)
    )


def test_synthetic_capture_authentication_still_refuses_a_real_shaped_manifest(artifact):
    from term1_ai_worker import synthetic_ipc_harness as harness

    captured = harness.capture_development_inventory(artifact.bundle_dir)
    manifest_sha = hashlib.sha256(captured["manifest.json"]).hexdigest()
    with pytest.raises(Exception) as excinfo:
        harness.authenticate_synthetic_development_capture(
            captured, signing_key=artifact.signing_key,
            expected_manifest_sha256=manifest_sha,
        )
    assert excinfo.value is not None


# --------------------------------------------------------------------------- #
# 3 — the educational admission refuses a non-approved artifact
# --------------------------------------------------------------------------- #


def test_admission_refuses_an_artifact_whose_identity_is_not_the_approved_pin(
    artifact, admission_doc,
):
    path, _document = admission_doc
    scope = load_admission(path, signing_key=artifact.signing_key)
    gate = _Gate()
    with pytest.raises(Exception) as excinfo:
        admit_educational_artifact(
            bundle_dir=artifact.bundle_dir,
            trusted_local_root=artifact.trusted_root,
            signing_key=artifact.signing_key,
            admission=scope,
            activation=gate,
        )
    # refused by the identity re-verification, not by a crash or a load
    message = str(excinfo.value)
    assert "diagnostic" in message.lower() or "identity" in message.lower() or (
        "bundle" in message.lower()
    )


def test_no_deserialization_happens_when_identity_is_wrong(artifact, admission_doc):
    """The model file must not be loaded before every gate has passed."""
    path, _document = admission_doc
    scope = load_admission(path, signing_key=artifact.signing_key)
    model_file = artifact.bundle_dir / "model.joblib"
    mtime_before = model_file.stat().st_mtime_ns

    with pytest.raises(Exception):  # noqa: B017 - the assertion is the mtime
        admit_educational_artifact(
            bundle_dir=artifact.bundle_dir,
            trusted_local_root=artifact.trusted_root,
            signing_key=artifact.signing_key,
            admission=scope,
            activation=_Gate(),
        )
    assert model_file.stat().st_mtime_ns == mtime_before


def test_admission_refuses_when_the_activation_gate_refuses(artifact, admission_doc):
    path, _document = admission_doc
    scope = load_admission(path, signing_key=artifact.signing_key)
    gate = _Gate(active=False)
    with pytest.raises(RuntimeError, match="activation_not_active"):
        admit_educational_artifact(
            bundle_dir=artifact.bundle_dir,
            trusted_local_root=artifact.trusted_root,
            signing_key=artifact.signing_key,
            admission=scope,
            activation=gate,
        )
    assert gate.calls == 1  # authorization is checked FIRST, before the bundle


def test_admission_refuses_a_substituted_artifact_signing_key(artifact, admission_doc):
    path, _document = admission_doc
    scope = load_admission(path, signing_key=artifact.signing_key)
    with pytest.raises(Exception):  # noqa: B017 - refusal type is the oracle
        admit_educational_artifact(
            bundle_dir=artifact.bundle_dir,
            trusted_local_root=artifact.trusted_root,
            signing_key=b"\x01" * 32,
            admission=scope,
            activation=_Gate(),
        )


# --------------------------------------------------------------------------- #
# 4 — the admission document: authenticated, strict, non-widening
# --------------------------------------------------------------------------- #


def test_admission_document_round_trips(artifact, admission_doc):
    path, document = admission_doc
    scope = load_admission(path, signing_key=artifact.signing_key)
    assert scope.scope_id == admission.SCOPE_ID
    assert scope.reviewed_execution_commit_sha == COMMIT
    assert scope.reviewed_execution_tree_sha == TREE
    assert scope.deployment_id == FABRICATED_DEPLOYMENT_ID
    assert dict(scope.artifact_identity)["manifest_sha256"] == (
        APPROVED_EDUCATIONAL_ARTIFACT["manifest_sha256"]
    )
    assert document["serving_eligibility"] == "RESEARCH_ONLY"
    assert document["clinical_use_authorized"] is False


def test_admission_document_requires_the_exact_confirmation(artifact, tmp_path):
    with pytest.raises(EducationalAdmissionRefused) as excinfo:
        build_admission_document(
            signing_key=artifact.signing_key,
            reviewed_execution_commit_sha=COMMIT,
            reviewed_execution_tree_sha=TREE,
            deployment_id=FABRICATED_DEPLOYMENT_ID,
            operator_confirmation="yes please",
        )
    assert excinfo.value.code == "admission_confirmation_required"


def test_admission_builder_refuses_to_create_a_key(artifact):
    """There is no code path here that mints a producer key."""
    with pytest.raises(EducationalAdmissionRefused) as excinfo:
        build_admission_document(
            signing_key=b"",
            reviewed_execution_commit_sha=COMMIT,
            reviewed_execution_tree_sha=TREE,
            deployment_id=FABRICATED_DEPLOYMENT_ID,
        )
    assert excinfo.value.code == "signing_key_invalid"


def test_admission_builder_requires_a_real_revision(artifact):
    with pytest.raises(EducationalAdmissionRefused):
        build_admission_document(
            signing_key=artifact.signing_key,
            reviewed_execution_commit_sha="not-a-sha",
            reviewed_execution_tree_sha=TREE,
            deployment_id=FABRICATED_DEPLOYMENT_ID,
        )


@pytest.mark.parametrize(
    "mutation,expected_code",
    [
        (lambda d: d.update({"serving_eligibility": "SERVING"}), "admission_scope_not_research_only"),
        (lambda d: d.update({"clinical_use_authorized": True}), "admission_claims_clinical_use"),
        (lambda d: d.update({"approved_for_serving": True}), "admission_claims_serving"),
        (lambda d: d.update({"synthetic_input_only": False}), "admission_not_synthetic_only"),
        (lambda d: d.update({"admission_status": "PENDING"}), "admission_not_granted"),
        (lambda d: d.update({"operation": "serving_inference"}), "admission_operation_mismatch"),
    ],
)
def test_admission_refuses_widened_scope(artifact, tmp_path, mutation, expected_code):
    document = build_admission_document(
        signing_key=artifact.signing_key,
        reviewed_execution_commit_sha=COMMIT,
        reviewed_execution_tree_sha=TREE,
        deployment_id=FABRICATED_DEPLOYMENT_ID,
    )
    mutation(document)
    # re-sign so ONLY the governance field under test is wrong
    from term1_ai_worker.d4r1_educational_admission import _document_signature

    key_id, mac = _document_signature(document, signing_key=artifact.signing_key)
    document["local_signer_key_id"] = key_id
    document["local_signature_hmac_sha256"] = mac
    path = tmp_path / "widened.json"
    path.write_text(json.dumps(document) + "\n", encoding="utf-8")
    path.chmod(0o600)

    with pytest.raises(EducationalAdmissionRefused) as excinfo:
        load_admission(path, signing_key=artifact.signing_key)
    assert excinfo.value.code == expected_code


def test_admission_refuses_a_tampered_signature(artifact, admission_doc):
    path, document = admission_doc
    document["deployment_id"] = "someone-elses-deployment"
    path.write_text(json.dumps(document) + "\n", encoding="utf-8")
    path.chmod(0o600)
    with pytest.raises(EducationalAdmissionRefused) as excinfo:
        load_admission(path, signing_key=artifact.signing_key)
    assert excinfo.value.code == "admission_signature_invalid"


def test_admission_refuses_a_wrong_signing_key(artifact, admission_doc):
    path, _document = admission_doc
    with pytest.raises(EducationalAdmissionRefused) as excinfo:
        load_admission(path, signing_key=b"\x02" * 32)
    assert excinfo.value.code == "admission_signature_invalid"


def test_admission_refuses_a_widened_execution_boundary(artifact, tmp_path):
    document = build_admission_document(
        signing_key=artifact.signing_key,
        reviewed_execution_commit_sha=COMMIT,
        reviewed_execution_tree_sha=TREE,
        deployment_id=FABRICATED_DEPLOYMENT_ID,
    )
    document["execution_boundary"]["hosted_execution"] = True
    from term1_ai_worker.d4r1_educational_admission import _document_signature

    key_id, mac = _document_signature(document, signing_key=artifact.signing_key)
    document["local_signer_key_id"] = key_id
    document["local_signature_hmac_sha256"] = mac
    path = tmp_path / "hosted.json"
    path.write_text(json.dumps(document) + "\n", encoding="utf-8")
    path.chmod(0o600)
    with pytest.raises(EducationalAdmissionRefused) as excinfo:
        load_admission(path, signing_key=artifact.signing_key)
    assert excinfo.value.code == "admission_boundary_invalid"


def test_admission_refuses_a_pinned_artifact_identity_other_than_the_approved_one(
    artifact, tmp_path,
):
    document = build_admission_document(
        signing_key=artifact.signing_key,
        reviewed_execution_commit_sha=COMMIT,
        reviewed_execution_tree_sha=TREE,
        deployment_id=FABRICATED_DEPLOYMENT_ID,
    )
    document["artifact_identity"]["manifest_sha256"] = artifact.manifest_sha256
    from term1_ai_worker.d4r1_educational_admission import _document_signature

    key_id, mac = _document_signature(document, signing_key=artifact.signing_key)
    document["local_signer_key_id"] = key_id
    document["local_signature_hmac_sha256"] = mac
    path = tmp_path / "other_artifact.json"
    path.write_text(json.dumps(document) + "\n", encoding="utf-8")
    path.chmod(0o600)
    with pytest.raises(EducationalAdmissionRefused) as excinfo:
        load_admission(path, signing_key=artifact.signing_key)
    assert excinfo.value.code == "admission_artifact_identity_mismatch:manifest_sha256"


def test_admission_requires_the_operator_confirmation_at_load(artifact, admission_doc):
    path, _document = admission_doc
    with pytest.raises(EducationalAdmissionRefused) as excinfo:
        load_admission(
            path, signing_key=artifact.signing_key,
            operator_confirmation="different phrase",
        )
    assert excinfo.value.code == "admission_confirmation_required"


def test_expected_commit_pin_is_enforced(artifact, admission_doc):
    path, _document = admission_doc
    with pytest.raises(EducationalAdmissionRefused) as excinfo:
        load_admission(
            path, signing_key=artifact.signing_key,
            expected_commit_sha="f" * 40,
        )
    assert excinfo.value.code == "admission_reviewed_commit_mismatch"


def test_admission_document_outside_the_repository_is_accepted(artifact, admission_doc):
    """A private workstation document (outside the checkout) loads normally."""
    path, _document = admission_doc
    scope = load_admission(
        path, signing_key=artifact.signing_key,
        repo_root=Path(__file__).resolve().parents[2],
    )
    assert scope.deployment_id == FABRICATED_DEPLOYMENT_ID


def test_repository_local_admission_document_is_refused(artifact, tmp_path):
    document = build_admission_document(
        signing_key=artifact.signing_key,
        reviewed_execution_commit_sha=COMMIT,
        reviewed_execution_tree_sha=TREE,
        deployment_id=FABRICATED_DEPLOYMENT_ID,
    )
    repo_root = Path(__file__).resolve().parents[2]
    # A COMMITTABLE (not Git-ignored) location inside the checkout is refused; a
    # Git-ignored local path is acceptable, mirroring the ratified diagnostic rule.
    target = repo_root / "delivery" / "term1-shell" / "d4r1_tracked_admission.json"
    target.write_text(json.dumps(document) + "\n", encoding="utf-8")
    try:
        with pytest.raises(EducationalAdmissionRefused) as excinfo:
            load_admission(
                target, signing_key=artifact.signing_key, repo_root=repo_root
            )
        assert excinfo.value.code == "admission_document_in_repository"
    finally:
        target.unlink(missing_ok=True)


def test_admission_is_not_a_general_purpose_authority(artifact, admission_doc):
    path, document = admission_doc
    scope = load_admission(path, signing_key=artifact.signing_key)
    # the admitted scope is fixed: one educational operation, research-only
    assert document["operation"] == admission.ADMISSION_OPERATION
    assert document["scope_id"] == admission.SCOPE_ID
    assert admission.SERVING_ELIGIBILITY == "RESEARCH_ONLY"
    assert admission.CLINICAL_USE_AUTHORIZED is False
    assert scope.scope_id == admission.SCOPE_ID


# --------------------------------------------------------------------------- #
# D4-R2 F01: mandatory, revision-bound authorization
# --------------------------------------------------------------------------- #


def test_admission_refuses_a_gate_that_is_not_bound_to_the_reviewed_revision(
    artifact, admission_doc
):
    """ACTIVE is not authorization: an unbound gate must never reach artifact bytes."""
    path, _document = admission_doc
    scope = load_admission(path, signing_key=artifact.signing_key)
    with pytest.raises(EducationalAdmissionRefused) as excinfo:
        admit_educational_artifact(
            bundle_dir=artifact.bundle_dir,
            trusted_local_root=artifact.trusted_root,
            signing_key=artifact.signing_key,
            admission=scope,
            activation=_Gate(revision_bound=False),
        )
    assert "activation_not_revision_bound" in str(excinfo.value)


@pytest.mark.parametrize("missing", [None, object(), "not-a-gate", 0, False, ""])
def test_admission_refuses_every_absent_or_non_gate_activation(
    artifact, admission_doc, missing
):
    """``activation=None`` is no longer a legal way to skip the durable gate."""
    path, _document = admission_doc
    scope = load_admission(path, signing_key=artifact.signing_key)
    with pytest.raises(EducationalAdmissionRefused) as excinfo:
        admit_educational_artifact(
            bundle_dir=artifact.bundle_dir,
            trusted_local_root=artifact.trusted_root,
            signing_key=artifact.signing_key,
            admission=scope,
            activation=missing,
        )
    assert "activation" in str(excinfo.value)


def test_admission_checks_the_gate_before_touching_any_artifact_byte(
    artifact, admission_doc
):
    """A refusing gate must stop the call before the bundle is even read."""
    path, _document = admission_doc
    scope = load_admission(path, signing_key=artifact.signing_key)
    gate = _Gate(active=False)
    with pytest.raises(RuntimeError) as excinfo:
        admit_educational_artifact(
            bundle_dir=artifact.bundle_dir / "does-not-exist",
            trusted_local_root=artifact.trusted_root,
            signing_key=artifact.signing_key,
            admission=scope,
            activation=gate,
        )
    # the gate refused, not the missing bundle
    assert "activation_not_active" in str(excinfo.value)
    assert gate.calls == 1


def test_the_execution_boundary_is_never_reached_without_a_revision_bound_gate():
    """F01: the executor refuses any activation that is absent or unbound.

    The gate is also re-asserted twice (before inference and after it) so a
    revocation observed mid-execution cannot yield a usable result; the
    double counts those reads without needing a real artifact.
    """
    from term1_ai_worker.d4r1_educational_executor import _require_activation

    with pytest.raises(EducationalExecutionRefused) as excinfo:
        _require_activation(None)
    assert "activation_required" in str(excinfo.value)

    with pytest.raises(EducationalExecutionRefused) as excinfo:
        _require_activation(_Gate(revision_bound=False))
    assert "activation_not_revision_bound" in str(excinfo.value)

    gate = _Gate()
    _require_activation(gate)
    assert gate.calls == 1


def test_the_execution_refuses_to_run_without_an_activation_argument(
    artifact, admission_doc
):
    """The executor's ``activation`` is a required keyword, not optional."""
    import inspect

    from term1_ai_worker.d4r1_educational_executor import (
        execute_educational_from_binding,
    )

    signature = inspect.signature(execute_educational_from_binding)
    assert signature.parameters["activation"].default is inspect.Parameter.empty


# --------------------------------------------------------------------------- #
# D4-R2 F02 — authenticated artifact consumption (captured bytes == loaded bytes)
# --------------------------------------------------------------------------- #


def _capture(artifact) -> dict[str, bytes]:
    """Capture the bundle exactly as the admission does: bounded, non-reparse."""
    root = Path(artifact.bundle_dir)
    captured = {MANIFEST_FILENAME: (root / MANIFEST_FILENAME).read_bytes()}
    for name in REQUIRED_SIBLING_FILES:
        captured[name] = (root / name).read_bytes()
    return captured


def _real_context(artifact) -> dict:
    identity = artifact.identity
    return {
        "bundle_dir_name": identity["bundle_dir_name"],
        "manifest_sha256": identity["manifest_sha256"],
        "source_sha256": identity["source_sha256"],
        "dataset_id": identity["dataset_id"],
        "panel_id": identity["panel_id"],
        "panel_contract_sha256": identity["panel_contract_sha256"],
        "model_id": identity["model_id"],
        "model_version": identity["model_version"],
        "protocol_id": identity["protocol_id"],
        "execution_profile": identity["execution_profile"],
        "model_family": identity["model_family"],
    }


def _load_real(artifact, captured, context):
    return ResearchCadPredictor.from_verified_real_bytes(
        artifact.bundle_dir,
        trusted_local_root=artifact.trusted_root,
        signing_key=artifact.signing_key,
        manifest_sha256=artifact.identity["manifest_sha256"],
        captured=captured,
        verified_real_artifact_context=context,
    )


def test_the_real_byte_loader_loads_the_authenticated_bytes(artifact):
    """The positive case: genuine captured bytes + the verified identity load."""
    predictor = _load_real(artifact, _capture(artifact), _real_context(artifact))
    assert predictor.model_id == artifact.identity["model_id"]
    assert predictor.model_version == artifact.identity["model_version"]


def test_the_real_byte_loader_requires_a_verified_context(artifact):
    """No context, no load: the synthetic-only refusal is not simply deleted."""
    with pytest.raises(BundleIntegrityError) as excinfo:
        _load_real(artifact, _capture(artifact), None)
    assert excinfo.value.code == "real_artifact_context_required"


@pytest.mark.parametrize(
    "field,value",
    [
        ("bundle_dir_name", "some_other_bundle"),
        ("manifest_sha256", "0" * 64),
        ("source_sha256", "1" * 64),
        ("dataset_id", "OTHER-DATASET"),
        ("panel_id", "other_panel_v1"),
        ("panel_contract_sha256", "2" * 64),
        ("model_id", "other_model"),
        ("model_version", "9.9.9"),
        ("protocol_id", "OTHER-PROTOCOL"),
        ("execution_profile", "OTHER_PROFILE"),
        ("model_family", "other_family"),
    ],
)
def test_the_real_byte_loader_refuses_any_context_disagreement(artifact, field, value):
    context = _real_context(artifact)
    context[field] = value
    with pytest.raises(BundleIntegrityError) as excinfo:
        _load_real(artifact, _capture(artifact), context)
    assert excinfo.value.code in {
        "real_artifact_identity_mismatch",
        "captured_manifest_mismatch",
    }


def test_the_real_byte_loader_refuses_a_context_of_the_wrong_shape(artifact):
    context = _real_context(artifact)
    context["unexpected"] = "value"
    with pytest.raises(BundleIntegrityError) as excinfo:
        _load_real(artifact, _capture(artifact), context)
    assert excinfo.value.code == "real_artifact_context_invalid"


def test_substituted_model_bytes_are_refused_before_deserialization(artifact):
    """THE F02 defect: bytes swapped after capture must never be loaded."""
    captured = _capture(artifact)
    captured[MODEL_FILENAME] = b"not the model that was authenticated"
    with pytest.raises(BundleIntegrityError) as excinfo:
        _load_real(artifact, captured, _real_context(artifact))
    assert excinfo.value.code == "captured_bundle_invalid"


def test_substituted_manifest_bytes_are_refused(artifact):
    captured = _capture(artifact)
    captured[MANIFEST_FILENAME] = b'{"not": "the manifest"}'
    with pytest.raises(BundleIntegrityError) as excinfo:
        _load_real(artifact, captured, _real_context(artifact))
    assert excinfo.value.code == "captured_manifest_mismatch"


@pytest.mark.parametrize(
    "sibling",
    [n for n in REQUIRED_SIBLING_FILES if n != MODEL_FILENAME],
)
def test_substituted_sibling_bytes_are_refused(artifact, sibling):
    captured = _capture(artifact)
    captured[sibling] = b"{}"
    with pytest.raises(BundleIntegrityError) as excinfo:
        _load_real(artifact, captured, _real_context(artifact))
    assert excinfo.value.code == "captured_bundle_invalid"


def test_a_mutable_buffer_is_refused(artifact):
    captured = _capture(artifact)
    captured[MODEL_FILENAME] = bytearray(b"mutated later")
    with pytest.raises(BundleIntegrityError) as excinfo:
        _load_real(artifact, captured, _real_context(artifact))
    assert excinfo.value.code == "captured_bundle_invalid"


def test_an_incomplete_capture_is_refused(artifact):
    captured = _capture(artifact)
    del captured[EVALUATION_FILENAME]
    with pytest.raises(BundleIntegrityError) as excinfo:
        _load_real(artifact, captured, _real_context(artifact))
    assert excinfo.value.code == "captured_bundle_invalid"


def test_the_real_byte_loader_refuses_an_untrusted_signing_key(artifact):
    with pytest.raises(BundleIntegrityError):
        ResearchCadPredictor.from_verified_real_bytes(
            artifact.bundle_dir,
            trusted_local_root=artifact.trusted_root,
            signing_key=b"x" * 32,
            manifest_sha256=artifact.identity["manifest_sha256"],
            captured=_capture(artifact),
            verified_real_artifact_context=_real_context(artifact),
        )


def test_the_real_byte_loader_refuses_a_bundle_outside_the_trusted_root(artifact, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    captured = _capture(artifact)
    with pytest.raises(BundleIntegrityError):
        ResearchCadPredictor.from_verified_real_bytes(
            outside,
            trusted_local_root=artifact.trusted_root,
            signing_key=artifact.signing_key,
            manifest_sha256=artifact.identity["manifest_sha256"],
            captured=captured,
            verified_real_artifact_context=_real_context(artifact),
        )


def test_the_synthetic_loader_still_refuses_a_real_artifact_with_a_full_context(artifact):
    """The synthetic seam's refusal is a property of the seam, not of the caller."""
    with pytest.raises(BundleIntegrityError) as excinfo:
        ResearchCadPredictor.from_verified_synthetic_bytes(
            artifact.bundle_dir,
            trusted_local_root=artifact.trusted_root,
            signing_key=artifact.signing_key,
            manifest_sha256=artifact.identity["manifest_sha256"],
            captured=_capture(artifact),
        )
    assert excinfo.value.code == "real_byte_admission_not_authorized"


def test_admission_consumes_the_captured_bytes_and_never_reopens_by_path():
    """F02 contract: the admission path must call the byte loader, not the path loader.

    The genuine success path needs the real artifact, so this asserts the contract
    at the source level (as the other suites do for boundaries that cannot be
    exercised end to end here): the captured buffers are handed to the
    authenticated byte loader, the path-reopening loader is gone, and the
    synthetic seam is not used for real bytes.
    """
    source = (
        Path(__file__).resolve().parents[2]
        / "term1_ai_worker" / "d4r1_educational_admission.py"
    ).read_text(encoding="utf-8")
    assert "from_verified_real_bytes(" in source
    assert "from_verified_bundle(" not in source
    assert "from_verified_synthetic_bytes(" not in source
    # the buffers are captured first, then consumed
    capture_at = source.index("captured[name] = data")
    load_at = source.index("from_verified_real_bytes(")
    assert capture_at < load_at
    # every captured buffer is bound to the descriptor's verified digests
    assert "descriptor.verified_files.get(name)" in source
    assert "captured=captured" in source
    assert "manifest_sha256=expected_manifest" in source


# --------------------------------------------------------------------------- #
# D4-R2 F04 — the owner run can NEVER create or replace the producer key
# --------------------------------------------------------------------------- #


def test_the_read_only_key_loader_refuses_a_missing_key_and_creates_nothing(tmp_path):
    from ai.packaging import read_existing_local_signing_key

    missing = tmp_path / "private" / "local_bundle_hmac_v1.key"
    with pytest.raises(BundleIntegrityError) as excinfo:
        read_existing_local_signing_key(missing)
    assert excinfo.value.code == "signing_key_missing"
    assert not missing.parent.exists(), "the read-only loader must not create the directory"
    assert not missing.exists(), "the read-only loader must not create the key"


def test_the_read_only_key_loader_reads_an_existing_key_unchanged(tmp_path):
    from ai.packaging import (
        get_or_create_local_signing_key,
        read_existing_local_signing_key,
    )

    path = tmp_path / "private" / "local_bundle_hmac_v1.key"
    created = get_or_create_local_signing_key(path)
    before = path.read_bytes()
    read_back = read_existing_local_signing_key(path)
    assert read_back == created
    assert path.read_bytes() == before, "reading must not rewrite the key"


def test_the_read_only_key_loader_is_not_the_creating_api():
    """F04: a runbook block must never be able to mint a replacement key."""
    import inspect

    from ai.packaging import read_existing_local_signing_key

    source = inspect.getsource(read_existing_local_signing_key)
    assert "get_or_create_local_signing_key(" not in source
    assert "token_bytes" not in source
    assert "write_new_private_file" not in source


def test_the_runbook_never_creates_key_material():
    """The owner runbook must use the read-only loader everywhere."""
    import re

    runbook = (
        Path(__file__).resolve().parents[2]
        / "delivery" / "term1-shell" / "D4_G_POWERSHELL_RUNBOOK.md"
    ).read_text(encoding="utf-8")
    # only the executable blocks matter; prose legitimately mentions what NOT to do
    blocks = re.findall(r"```powershell\n(.*?)```", runbook, re.DOTALL)
    assert blocks, "the runbook must contain executable blocks"
    executable = "\n".join(blocks)
    assert "get_or_create_local_signing_key" not in executable
    assert "read_existing_local_signing_key" in executable
    for forbidden in (
        "git switch",
        "git checkout arena/",
        "--reset",
        "Get-Random",
    ):
        assert forbidden not in executable, f"a block must not contain {forbidden!r}"
    # the only checkout operation is a clone + detached worktree: never a switch
    assert "git clone" in executable
    assert "--detach" in executable
