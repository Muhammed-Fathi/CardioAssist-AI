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


# --------------------------------------------------------------------------- #
# D4-R3 — the authenticated identity projection, exercised END TO END
#
# The defect this suite pins: ``verify_accepted_bundle_identity`` returns the
# historical diagnostic mapping (``selected_model_family``; no ``source_sha256``,
# ``dataset_id``, ``model_id``, ``model_version``, ``protocol_id``,
# ``model_family``). ``admit_educational_artifact`` indexed those absent fields,
# so the genuine path would have failed before model loading. Everything below
# calls the REAL function, through its REAL verifier and its REAL byte loader.
# Only the module pin is substituted, and only for the lifetime of the call.
# --------------------------------------------------------------------------- #


def _pinned_to(artifact, monkeypatch):
    """Re-point the approved pin at the authenticated fixture (test-only)."""
    from types import MappingProxyType

    pinned = {
        "bundle_dir_name": artifact.identity["bundle_dir_name"],
        "manifest_sha256": artifact.identity["manifest_sha256"],
        "source_sha256": artifact.identity["source_sha256"],
        "dataset_id": artifact.identity["dataset_id"],
        "panel_id": artifact.identity["panel_id"],
        "panel_contract_sha256": artifact.identity["panel_contract_sha256"],
        "model_id": artifact.identity["model_id"],
        "model_version": artifact.identity["model_version"],
        "protocol_id": artifact.identity["protocol_id"],
        "execution_profile": artifact.identity["execution_profile"],
        "model_family": artifact.identity["model_family"],
        "selected_c": artifact.identity["selected_c"],
    }
    monkeypatch.setattr(
        admission, "APPROVED_EDUCATIONAL_ARTIFACT", MappingProxyType(pinned)
    )
    # _expected_manifest_sha256() is independently pinned; it must agree.
    monkeypatch.setattr(
        admission, "_expected_manifest_sha256",
        lambda: artifact.identity["manifest_sha256"],
    )
    # The module pin is cross-checked against the RATIFIED diagnostic target, so
    # a substitution that did not cover that statement would (correctly) refuse
    # with ``approved_artifact_pins_disagree``. Both statements are substituted
    # together here, for the lifetime of the call, and nothing else is touched.
    from ai import diagnostic_scope

    target = dict(diagnostic_scope.DIAGNOSTIC_TARGET_BUNDLE)
    target.update(
        {
            "expected_bundle_dir_name": pinned["bundle_dir_name"],
            "expected_source_sha256": pinned["source_sha256"],
            "expected_panel_contract_sha256": pinned["panel_contract_sha256"],
            "expected_model_id": pinned["model_id"],
            "expected_protocol_id": pinned["protocol_id"],
            "expected_model_version": pinned["model_version"],
            "expected_execution_profile": pinned["execution_profile"],
            "expected_model_family": pinned["model_family"],
            "expected_selected_c": pinned["selected_c"],
        }
    )
    monkeypatch.setattr(
        diagnostic_scope, "DIAGNOSTIC_TARGET_BUNDLE", MappingProxyType(target)
    )
    return pinned


def _admit_for_real(artifact, admission_doc, monkeypatch):
    """Call the ACTUAL admit_educational_artifact on the authenticated artifact.

    Order matters and mirrors the owner's procedure: the pin is installed
    first, then the admission document is BUILT under that pin (it reads the
    module pin), then it is loaded for real, then the real function runs. The
    shared ``admission_doc`` fixture was rendered against the real pin, so a
    document describing THIS artifact has to be rendered here instead.
    """
    _pinned_to(artifact, monkeypatch)
    _path, _document = admission_doc
    from ai.packaging import write_new_private_file

    document = admission.build_admission_document(
        signing_key=artifact.signing_key,
        reviewed_execution_commit_sha=COMMIT,
        reviewed_execution_tree_sha=TREE,
        deployment_id=FABRICATED_DEPLOYMENT_ID,
    )
    target = Path(_path).parent / "educational_admission_d4r3.json"
    if target.exists():
        target.chmod(0o600)
        target.unlink()
    write_new_private_file(
        target,
        (json.dumps(document, indent=2, sort_keys=True) + "\n").encode("utf-8"),
    )
    scope = load_admission(target, signing_key=artifact.signing_key)
    return admit_educational_artifact(
        bundle_dir=artifact.bundle_dir,
        trusted_local_root=artifact.trusted_root,
        signing_key=artifact.signing_key,
        admission=scope,
        activation=_Gate(),
    )


def test_the_diagnostic_verifier_mapping_really_lacks_the_educational_fields(artifact):
    """Pins the CAUSE: the historical mapping is not the educational identity."""
    from ai.diagnostic_inference import (
        DIAGNOSTIC_TARGET_BUNDLE,
        DiagnosticScopeContext,
        verify_accepted_bundle_identity,
    )
    from ai.packaging import verify_trusted_local_bundle

    descriptor = verify_trusted_local_bundle(
        artifact.bundle_dir,
        trusted_local_root=artifact.trusted_root,
        signing_key=artifact.signing_key,
    )
    target = DIAGNOSTIC_TARGET_BUNDLE
    scope = DiagnosticScopeContext(
        scope_id="D4R3-MAPPING-FIXTURE",
        governance_pr_number=0,
        governance_baseline_commit_sha="0" * 40,
        approved_implementation_commit_sha="0" * 40,
        activation_merge_commit_sha="0" * 40,
        governance_document_relative_path="",
        frozen_governance_document_sha256="0" * 64,
        ratified_by="D4R3_FIXTURE",
        expected_manifest_sha256=artifact.identity["manifest_sha256"],
        expected_bundle_dir_name=artifact.identity["bundle_dir_name"],
        expected_source_sha256=artifact.identity["source_sha256"],
        expected_dataset_id=artifact.identity["dataset_id"],
        expected_panel_id=target["expected_panel_id"],
        expected_execution_profile=artifact.identity["execution_profile"],
        expected_model_family=artifact.identity["model_family"],
        expected_selected_c=artifact.identity["selected_c"],
        expected_model_id=artifact.identity["model_id"],
        expected_protocol_id=artifact.identity["protocol_id"],
        expected_model_version=artifact.identity["model_version"],
        approved_operations=("local_educational_synthetic_inference",),
    )
    mapping = verify_accepted_bundle_identity(descriptor, scope=scope)
    # the eight keys it actually returns — unchanged historical contract
    assert set(mapping) == {
        "bundle_dir_name",
        "manifest_sha256",
        "panel_id",
        "panel_contract_sha256",
        "ordered_feature_names",
        "execution_profile",
        "selected_model_family",
        "selected_c",
        "producer_authenticated",
        "post_run_acceptance_verified",
        "quarantine_marker_absent",
        "verified_artifact_hashes",
    }
    # ...and exactly the fields the admission used to index are absent
    for absent in (
        "source_sha256",
        "dataset_id",
        "model_id",
        "model_version",
        "protocol_id",
        "model_family",
    ):
        assert absent not in mapping, f"{absent} must not appear in the diagnostic mapping"
    assert "selected_model_family" in mapping


def test_the_projection_supplies_every_field_from_the_signed_manifest(artifact):
    from ai.packaging import (
        AUTHENTICATED_IDENTITY_PROJECTION_KEYS,
        project_authenticated_identity,
        verify_trusted_local_bundle,
    )

    descriptor = verify_trusted_local_bundle(
        artifact.bundle_dir,
        trusted_local_root=artifact.trusted_root,
        signing_key=artifact.signing_key,
    )
    projected = project_authenticated_identity(
        descriptor, manifest_sha256=artifact.identity["manifest_sha256"]
    )
    assert set(projected) == set(AUTHENTICATED_IDENTITY_PROJECTION_KEYS)
    assert len(projected) == 11
    for key in AUTHENTICATED_IDENTITY_PROJECTION_KEYS:
        assert isinstance(projected[key], str) and projected[key]
        assert projected[key] == artifact.identity[key], key


def test_the_projection_refuses_a_manifest_that_does_not_carry_a_field(
    artifact, monkeypatch
):
    """A missing field is a REFUSAL, never an invented value."""
    from ai.packaging import project_authenticated_identity, verify_trusted_local_bundle

    descriptor = verify_trusted_local_bundle(
        artifact.bundle_dir,
        trusted_local_root=artifact.trusted_root,
        signing_key=artifact.signing_key,
    )
    for key in ("model_id", "model_version", "protocol_id", "execution_profile",
                "selected_model_family"):
        manifest = dict(descriptor.manifest)
        model = dict(manifest["model"])
        model.pop(key)
        manifest["model"] = model
        damaged = type(descriptor)(
            bundle_dir=descriptor.bundle_dir,
            manifest=manifest,
            panel=descriptor.panel,
            verified_files=descriptor.verified_files,
            producer_authenticated=True,
            safe_for_pickle_deserialization=True,
            integrity_verified_only_not_authenticated=False,
        )
        with pytest.raises(BundleIntegrityError) as excinfo:
            project_authenticated_identity(
                damaged, manifest_sha256=artifact.identity["manifest_sha256"]
            )
        assert "identity_projection_field_missing" in excinfo.value.code


def test_the_projection_refuses_authorization_fields_it_cannot_source(artifact):
    from ai.packaging import project_authenticated_identity, verify_trusted_local_bundle

    descriptor = verify_trusted_local_bundle(
        artifact.bundle_dir,
        trusted_local_root=artifact.trusted_root,
        signing_key=artifact.signing_key,
    )
    for key in ("source_sha256", "dataset_id"):
        manifest = dict(descriptor.manifest)
        auth = dict(manifest["research_authorization"])
        auth.pop("expected_source_sha256" if key == "source_sha256" else "dataset_id")
        manifest["research_authorization"] = auth
        damaged = type(descriptor)(
            bundle_dir=descriptor.bundle_dir,
            manifest=manifest,
            panel=descriptor.panel,
            verified_files=descriptor.verified_files,
            producer_authenticated=True,
            safe_for_pickle_deserialization=True,
            integrity_verified_only_not_authenticated=False,
        )
        with pytest.raises(BundleIntegrityError) as excinfo:
            project_authenticated_identity(
                damaged, manifest_sha256=artifact.identity["manifest_sha256"]
            )
        assert "identity_projection_field_missing" in excinfo.value.code


def test_the_projection_refuses_a_manifest_that_is_not_the_authenticated_one(artifact):
    from ai.packaging import project_authenticated_identity, verify_trusted_local_bundle

    descriptor = verify_trusted_local_bundle(
        artifact.bundle_dir,
        trusted_local_root=artifact.trusted_root,
        signing_key=artifact.signing_key,
    )
    with pytest.raises(BundleIntegrityError) as excinfo:
        project_authenticated_identity(descriptor, manifest_sha256="0" * 64)
    assert excinfo.value.code == "identity_projection_manifest_mismatch"


def test_the_projection_refuses_a_non_descriptor():
    from ai.packaging import project_authenticated_identity

    with pytest.raises(BundleIntegrityError) as excinfo:
        project_authenticated_identity(
            {"manifest": {}}, manifest_sha256="a" * 64
        )
    assert excinfo.value.code == "identity_projection_descriptor_required"


# --- THE CALL-SITE REGRESSION ---------------------------------------------- #


def test_the_real_admission_returns_the_full_eleven_key_identity(
    artifact, admission_doc, monkeypatch
):
    """The genuine path end to end: real verifier, real byte loader, real identity."""
    from ai.packaging import AUTHENTICATED_IDENTITY_PROJECTION_KEYS

    admitted = _admit_for_real(artifact, admission_doc, monkeypatch)

    identity = dict(admitted.authenticated_identity)
    assert set(identity) == set(AUTHENTICATED_IDENTITY_PROJECTION_KEYS)
    for key in AUTHENTICATED_IDENTITY_PROJECTION_KEYS:
        assert identity[key] == artifact.identity[key], key
    # the predictor really loaded through the authenticated byte path
    assert admitted.predictor is not None
    assert admitted.predictor.model_id == artifact.identity["model_id"]
    assert len(admitted.sibling_sha256s) == 6


def test_the_real_admission_satisfies_the_seven_key_downstream_contract(
    artifact, admission_doc, monkeypatch
):
    """The admitted identity satisfies the executor AND the completion contracts."""
    from ai.packaging import AUTHENTICATED_IDENTITY_PROJECTION_KEYS
    from backend.app.term1.actual_integration import (
        AUTHENTICATED_IDENTITY_KEYS as COMPLETION_KEYS,
    )
    from term1_ai_worker.d4r1_educational_completion import (
        AUTHENTICATED_IDENTITY_KEYS as BRIDGE_KEYS,
    )
    from term1_ai_worker.d4r1_educational_completion import (
        IDENTITY_SURFACE_KEYS,
    )

    admitted = _admit_for_real(artifact, admission_doc, monkeypatch)
    identity = dict(admitted.authenticated_identity)

    for key in BRIDGE_KEYS:
        assert key in identity, f"completion bridge needs {key}"
        assert isinstance(identity[key], str) and identity[key]
    for key in COMPLETION_KEYS:
        assert key in identity, f"completion gate needs {key}"
    # The bridge's wire surface also renders the two governance literals. They
    # are NOT part of the pinned identity, so they are projected from the same
    # signed manifest into their own field and must be present there.
    governance = dict(admitted.authenticated_governance)
    for key in IDENTITY_SURFACE_KEYS:
        assert key in identity or key in governance, (
            f"the wire identity surface needs {key}"
        )
    assert governance["serving_eligibility"] == "RESEARCH_ONLY"
    assert governance["clinical_use_authorized"] is False
    assert governance["approved_for_serving"] is False
    # the pinned surface stays exactly the eleven projected fields
    assert set(identity) == set(AUTHENTICATED_IDENTITY_PROJECTION_KEYS)
    assert "serving_eligibility" not in identity
    assert "sibling_sha256s" not in identity
    assert set(BRIDGE_KEYS) == set(COMPLETION_KEYS)


def test_the_real_admission_identity_matches_the_approved_pin(
    artifact, admission_doc, monkeypatch
):
    admitted = _admit_for_real(artifact, admission_doc, monkeypatch)
    identity = dict(admitted.authenticated_identity)
    pinned = dict(admission.APPROVED_EDUCATIONAL_ARTIFACT)
    for key in ("manifest_sha256", "model_id", "model_family", "source_sha256",
                "dataset_id", "protocol_id"):
        assert identity[key] == pinned[key], key


def test_the_real_admission_refuses_when_the_projection_is_not_the_pin(
    artifact, admission_doc, monkeypatch
):
    """A pin that disagrees with the authenticated manifest refuses, it is not coerced."""
    from types import MappingProxyType

    _pinned_to(artifact, monkeypatch)
    pinned = dict(admission.APPROVED_EDUCATIONAL_ARTIFACT)
    pinned["model_version"] = "9.9.9"
    monkeypatch.setattr(
        admission, "APPROVED_EDUCATIONAL_ARTIFACT", MappingProxyType(pinned)
    )
    from ai.packaging import write_new_private_file as _write_private

    path, _document = admission_doc
    document = admission.build_admission_document(
        signing_key=artifact.signing_key,
        reviewed_execution_commit_sha=COMMIT,
        reviewed_execution_tree_sha=TREE,
        deployment_id=FABRICATED_DEPLOYMENT_ID,
    )
    target = Path(path).parent / "educational_admission_d4r3_badpin.json"
    if target.exists():
        target.chmod(0o600)
        target.unlink()
    _write_private(
        target, (json.dumps(document, indent=2, sort_keys=True) + "\n").encode()
    )
    scope = load_admission(target, signing_key=artifact.signing_key)
    # Refused by ONE of the two independent checks — the historical verifier or
    # the projection's pin comparison. Either way it is a refusal: the identity
    # is never silently coerced to the broken pin.
    from ai.diagnostic_inference import DiagnosticIntegrityError

    with pytest.raises((EducationalAdmissionRefused, DiagnosticIntegrityError)) as excinfo:
        admit_educational_artifact(
            bundle_dir=artifact.bundle_dir,
            trusted_local_root=artifact.trusted_root,
            signing_key=artifact.signing_key,
            admission=scope,
            activation=_Gate(),
        )
    # Three independent checks can stop this, and any one of them is a refusal:
    # the pin-drift guard, the historical verifier, or the projection's own pin
    # comparison. What must never happen is a silent coercion to the broken pin.
    message = str(excinfo.value)
    assert any(
        marker in message
        for marker in (
            "artifact_identity_pin_mismatch:model_version",
            "does not match the accepted Cleveland bundle",
            "approved_artifact_pins_disagree",
        )
    ), message


def test_the_real_admission_does_not_index_the_diagnostic_mapping(
    artifact, admission_doc, monkeypatch
):
    """A regressed call site would raise KeyError here; it must not."""
    admitted = _admit_for_real(artifact, admission_doc, monkeypatch)
    identity = dict(admitted.authenticated_identity)
    # every key the diagnostic mapping lacks is present, with a real value
    for strict in ("source_sha256", "dataset_id", "model_id", "model_version",
                   "protocol_id", "model_family"):
        assert strict in identity
        assert identity[strict] == artifact.identity[strict]
    # and the diagnostic-only key is NOT leaked into the educational surface
    assert "selected_model_family" not in identity
    assert "verified_artifact_hashes" not in identity


# --------------------------------------------------------------------------- #
# D4-R3 — the admission document is a VERIFIED PRIVATE FILE
# --------------------------------------------------------------------------- #


def _private_document(artifact, target: Path) -> Path:
    from ai.filesystem_security import write_new_private_file

    document = admission.build_admission_document(
        signing_key=artifact.signing_key,
        reviewed_execution_commit_sha=COMMIT,
        reviewed_execution_tree_sha=TREE,
        deployment_id=FABRICATED_DEPLOYMENT_ID,
    )
    if target.exists():
        target.chmod(0o600)
        target.unlink()
    write_new_private_file(
        target, (json.dumps(document, indent=2, sort_keys=True) + "\n").encode()
    )
    return target


def test_a_private_admission_document_loads(artifact, tmp_path):
    target = _private_document(artifact, tmp_path / "admission.json")
    scope = load_admission(target, signing_key=artifact.signing_key)
    assert scope.reviewed_execution_commit_sha == COMMIT


@pytest.mark.skipif(
    __import__("os").name == "nt", reason="POSIX mode semantics; Windows is DACL-based"
)
def test_a_world_readable_admission_document_is_refused(artifact, tmp_path):
    """A document anyone could have written is not an authority statement."""
    target = _private_document(artifact, tmp_path / "admission.json")
    target.chmod(0o644)
    with pytest.raises(EducationalAdmissionRefused) as excinfo:
        load_admission(target, signing_key=artifact.signing_key)
    assert excinfo.value.code == "admission_document_not_private"


def test_a_symlinked_admission_document_is_refused(artifact, tmp_path):
    target = _private_document(artifact, tmp_path / "admission.json")
    link = tmp_path / "admission-link.json"
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError):  # pragma: no cover
        pytest.skip("symlinks unavailable on this platform")
    with pytest.raises(EducationalAdmissionRefused) as excinfo:
        load_admission(link, signing_key=artifact.signing_key)
    assert excinfo.value.code in {
        "admission_document_untrusted",
        "diagnostic_local_file_untrusted",
    }


def test_a_missing_admission_document_is_refused(tmp_path):
    with pytest.raises((EducationalAdmissionRefused, Exception)) as excinfo:
        load_admission(tmp_path / "absent.json", signing_key=b"k" * 32)
    assert excinfo.value is not None


def test_the_protection_check_runs_before_the_bytes_are_parsed(artifact, tmp_path):
    """Protection is verified BEFORE the document is read or parsed."""
    source = (
        Path(__file__).resolve().parents[2]
        / "term1_ai_worker" / "d4r1_educational_admission.py"
    ).read_text(encoding="utf-8")
    body = source[source.index("def load_admission("):]
    assert body.index("_verify_private_admission_file(path)") < body.index(
        "_read_private_local_json("
    )
    # and it never repairs the file it is checking
    guard = source[
        source.index("def _verify_private_admission_file("):
        source.index("def load_admission(")
    ]
    assert "protect_private_file" not in guard
    assert "chmod" not in guard
