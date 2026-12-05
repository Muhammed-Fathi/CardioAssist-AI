"""D4-R4 — shared bootstrap for the genuinely two-process regression.

Three roles, three **separate interpreters**:

``prepare``   applies the reviewed migration head, the bounded local candidate
              delta, the identity-key binding, the administrator bootstrap and
              the revision-bound educational activation, then writes the signed
              admission. This is the reviewed local procedure, not a fixture:
              it runs the same functions the runbook calls.

``app``       a real uvicorn server on loopback with ``create_app`` and the
              ``allow_prepared_integration_stage=True`` bounded selection, plus
              an admin-provisioned doctor and an invitation for the patient.
              It never imports the worker or the ML stack.

``worker``    builds its OWN ``Database``, its own ``admitted_context`` and
              serves the real loopback IPC. It never imports ``backend.app.main``
              and therefore never inherits the application's registered
              metadata.

Every role prints one ``D4R4_REPORT {json}`` line. Only the test harness reads
them; no production module imports this file.
"""

from __future__ import annotations

BANNER = "D4R4_REPORT "

PREPARE = """
import json, os, pathlib, secrets, sys
sys.path.insert(0, os.environ["D4R4_ROOT"])
ROOT = pathlib.Path(os.environ["D4R4_ROOT"])
os.chdir(ROOT)

from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine

url = os.environ["D4R4_DB_URL"]

# 1. the reviewed head
config = Config(str(ROOT / "alembic.ini"))
config.attributes["database_url"] = url
command.upgrade(config, "head")

# 2. the bounded local candidate delta (the prepared A3 stage)
spec = __import__("importlib.util").util.spec_from_file_location(
    "d4r4_candidate",
    ROOT / "backend" / "migrations" / "candidates"
    / "20261202_11_a3_actual_integration_candidate.py",
)
module = __import__("importlib.util").util.module_from_spec(spec)
spec.loader.exec_module(module)
engine = create_engine(url)
try:
    with engine.begin() as connection:
        module.op = Operations(MigrationContext.configure(connection))
        module.upgrade()
finally:
    engine.dispose()

from backend.app.storage.database import Database
from backend.app.term1.accounts import bootstrap_administrator
from backend.app.term1.identity import verify_or_activate
from backend.app.term1.settings import load_settings
from backend.app.term1.timeutil import Clock
from backend.app.term1.tx import write_transaction
from term1_ai_worker import d4r1_educational_activation as act
from term1_ai_worker import d4r1_educational_admission as admission
from ai.packaging import (
    read_existing_local_signing_key,
    write_new_private_file,
)

# ---- TEST-ONLY pin substitution (the established D4-R3 pattern) ---------- #
# The authenticated fabricated real-shaped artifact is not the ratified D-047
# original. Re-point the approved pins at it in THIS interpreter, before any
# activation or admission statement reads them, so every derived digest in this
# process is internally consistent. Exactly the three statements the D4-R3 suite
# substitutes; the production pin on disk is never touched.
from types import MappingProxyType
from ai import diagnostic_scope
from term1_ai_worker import d4r1_educational_admission as _admission

_identity = json.loads(os.environ["D4R4_FIXTURE_IDENTITY"])
_admission.APPROVED_EDUCATIONAL_ARTIFACT = MappingProxyType(
    {
        key: _identity[key]
        for key in _admission.APPROVED_EDUCATIONAL_ARTIFACT
        if key in _identity
    }
)
_admission._expected_manifest_sha256 = lambda: _identity["manifest_sha256"]
# ``d4r1_educational_activation`` imports APPROVED_EDUCATIONAL_ARTIFACT BY NAME at
# module load, so patching the admission module alone does not reach
# ``compute_grant_identity`` (which hashes the pinned manifest digest). The
# activation module's own binding has to be substituted too, or the grant row is
# minted against the real pin and then fails to recompute in the worker.
from term1_ai_worker import d4r1_educational_activation as _activation

_activation.APPROVED_EDUCATIONAL_ARTIFACT = _admission.APPROVED_EDUCATIONAL_ARTIFACT
_target = dict(diagnostic_scope.DIAGNOSTIC_TARGET_BUNDLE)
_target.update(
    {
        "expected_bundle_dir_name": _identity["bundle_dir_name"],
        "expected_source_sha256": _identity["source_sha256"],
        "expected_panel_contract_sha256": _identity["panel_contract_sha256"],
        "expected_model_id": _identity["model_id"],
        "expected_protocol_id": _identity["protocol_id"],
        "expected_model_version": _identity["model_version"],
        "expected_execution_profile": _identity["execution_profile"],
        "expected_model_family": _identity["model_family"],
        "expected_selected_c": _identity["selected_c"],
    }
)
diagnostic_scope.DIAGNOSTIC_TARGET_BUNDLE = MappingProxyType(_target)


settings = load_settings()
database = Database(url)
report = {}
try:
    # 3. bind the operator identity keys on the empty database
    with write_transaction(database) as session:
        verify_or_activate(session, settings=settings, clock=Clock(), write=True)

    # 4. the one-time local administrator
    with write_transaction(database) as session:
        admin = bootstrap_administrator(
            session,
            clock=Clock(),
            settings=settings,
            bootstrap_secret=settings.admin_bootstrap_secret.decode("ascii"),
            email=os.environ["D4R4_ADMIN_EMAIL"],
            password=os.environ["D4R4_ADMIN_PASSWORD"],
        )
    report["admin_user_id"] = admin["user_id"]

    # 5. revision-bound educational activation (the reviewed F01/F02 path)
    decision = act.plan_activation(
        repo_root=ROOT, deployment_id=os.environ["D4R4_DEPLOYMENT_ID"]
    )
    with write_transaction(database) as session:
        act.apply_activation(
            session,
            decision=decision,
            operator_confirmation=act.ACTIVATION_CONFIRMATION,
        )
    report["activation"] = {
        "deployment_id": decision.deployment_id,
        "reviewed_commit_sha": decision.reviewed_commit_sha,
        "reviewed_tree_sha": decision.reviewed_tree_sha,
    }
finally:
    database.dispose()

# 6. the signed admission for THIS revision and deployment.
document = admission.build_admission_document(
    signing_key=read_existing_local_signing_key(),
    reviewed_execution_commit_sha=decision.reviewed_commit_sha,
    reviewed_execution_tree_sha=decision.reviewed_tree_sha,
    deployment_id=decision.deployment_id,
)
path = pathlib.Path(os.environ["D4R4_ADMISSION_PATH"])
if path.exists():
    path.chmod(0o600)
    path.unlink()
write_new_private_file(path, (json.dumps(document) + "\\n").encode("utf-8"))
report["admission_path"] = str(path)
report["pid"] = os.getpid()

print("D4R4_REPORT " + json.dumps(report))
"""


APP = """
import json, os, pathlib, sys, time
sys.path.insert(0, os.environ["D4R4_ROOT"])
ROOT = pathlib.Path(os.environ["D4R4_ROOT"])
os.chdir(ROOT)

# The application process imports the application and NOTHING from the worker.
from backend.app.main import create_app
import backend.app.term1_c3_doctor_workflow.sqlalchemy_models  # noqa: F401
from backend.app.storage.models import Base

import uvicorn

report = {
    "pid": os.getpid(),
    "registered_tables": len(Base.metadata.tables),
    "assessment_review_registered": "assessment_review" in Base.metadata.tables,
    "worker_module_imported": any(
        name.startswith("term1_ai_worker") for name in sys.modules
    ),
    "ml_imported": any(
        name.split(".")[0] in {"sklearn", "joblib", "numpy", "scipy"}
        for name in sys.modules
    ),
}
# prove the application really is the one that registered the review table
port = int(os.environ["D4R4_APP_PORT"])
application = create_app(
    database_url=os.environ["D4R4_DB_URL"],
    allow_prepared_integration_stage=True,
)
print("D4R4_REPORT " + json.dumps(report), flush=True)
uvicorn.run(application, host="127.0.0.1", port=port, log_level="warning")
"""


WORKER = """
import json, os, pathlib, sys
sys.path.insert(0, os.environ["D4R4_ROOT"])
ROOT = pathlib.Path(os.environ["D4R4_ROOT"])
os.chdir(ROOT)

# ---- the worker's own closure: no application, no FastAPI app, no C3 API ---- #
from ai.packaging import read_existing_local_signing_key
from backend.app.storage.database import Database
from backend.app.term1.timeutil import Clock
from backend.app.storage.models import Base
from term1_ai_worker import d4r1_educational_worker as worker_module
from term1_ai_worker import d4r1_educational_completion as bridge
from term1_ai_worker import d4r1_educational_executor as executor
from term1_ai_worker import d4r1_dispatch_binding as binding_module
from backend.app.term1 import actual_integration

# ---- TEST-ONLY pin substitution (the established D4-R3 pattern) ---------- #
# The authenticated fabricated real-shaped artifact is not the ratified D-047
# original. Re-point the approved pins at it in THIS interpreter, before any
# activation or admission statement reads them, so every derived digest in this
# process is internally consistent. Exactly the three statements the D4-R3 suite
# substitutes; the production pin on disk is never touched.
from types import MappingProxyType
from ai import diagnostic_scope
from term1_ai_worker import d4r1_educational_admission as _admission

_identity = json.loads(os.environ["D4R4_FIXTURE_IDENTITY"])
_admission.APPROVED_EDUCATIONAL_ARTIFACT = MappingProxyType(
    {
        key: _identity[key]
        for key in _admission.APPROVED_EDUCATIONAL_ARTIFACT
        if key in _identity
    }
)
_admission._expected_manifest_sha256 = lambda: _identity["manifest_sha256"]
# ``d4r1_educational_activation`` imports APPROVED_EDUCATIONAL_ARTIFACT BY NAME at
# module load, so patching the admission module alone does not reach
# ``compute_grant_identity`` (which hashes the pinned manifest digest). The
# activation module's own binding has to be substituted too, or the grant row is
# minted against the real pin and then fails to recompute in the worker.
from term1_ai_worker import d4r1_educational_activation as _activation

_activation.APPROVED_EDUCATIONAL_ARTIFACT = _admission.APPROVED_EDUCATIONAL_ARTIFACT
_target = dict(diagnostic_scope.DIAGNOSTIC_TARGET_BUNDLE)
_target.update(
    {
        "expected_bundle_dir_name": _identity["bundle_dir_name"],
        "expected_source_sha256": _identity["source_sha256"],
        "expected_panel_contract_sha256": _identity["panel_contract_sha256"],
        "expected_model_id": _identity["model_id"],
        "expected_protocol_id": _identity["protocol_id"],
        "expected_model_version": _identity["model_version"],
        "expected_execution_profile": _identity["execution_profile"],
        "expected_model_family": _identity["model_family"],
        "expected_selected_c": _identity["selected_c"],
    }
)
diagnostic_scope.DIAGNOSTIC_TARGET_BUNDLE = MappingProxyType(_target)

report = {
    "pid": os.getpid(),
    "table_count": len(Base.metadata.tables),
    "assessment_review_registered": "assessment_review" in Base.metadata.tables,
    "app_main_imported": "backend.app.main" in sys.modules,
    "term1_api_imported": "backend.app.term1.api" in sys.modules,
    "c3_models_imported": "backend.app.term1_c3_doctor_workflow.sqlalchemy_models"
    in sys.modules,
    "ml_imported": sorted(
        name.split(".")[0] for name in sys.modules
        if name.split(".")[0] in {"sklearn", "joblib", "numpy", "scipy"}
    ),
}
try:
    sorted_tables = Base.metadata.sorted_tables
    report["sorted_tables_ok"] = True
    report["sorted_table_count"] = len(sorted_tables)
except Exception as error:
    report["sorted_tables_ok"] = False
    report["sorted_tables_error"] = type(error).__name__ + ": " + str(error)

database = Database(os.environ["D4R4_DB_URL"])
try:
    context = worker_module.admitted_context(
        database=database,
        clock=Clock(),
        admission_path=pathlib.Path(os.environ["D4R4_ADMISSION_PATH"]),
        signing_key=read_existing_local_signing_key(),
        bundle_dir=pathlib.Path(os.environ["D4R4_BUNDLE_DIR"]),
        trusted_local_root=pathlib.Path(os.environ["D4R4_BUNDLE_DIR"]).parent,
        deployment_id=os.environ["D4R4_DEPLOYMENT_ID"],
        repo_root=ROOT,
    )
except BaseException as error:
    report["context_ok"] = False
    report["context_error"] = type(error).__name__ + ": " + str(error)[:600]
    print("D4R4_REPORT " + json.dumps(report), flush=True)
    raise SystemExit(3)

report["context_ok"] = True
report["running_revision"] = context["running_revision"]
report["context_table_count"] = len(Base.metadata.tables)

token_path = pathlib.Path(os.environ["D4R4_TOKEN_PATH"])
token = token_path.read_text(encoding="utf-8").strip()
server = worker_module.EducationalWorker(
    int(os.environ["D4R4_WORKER_PORT"]), token, context
)
report["worker_port"] = server.server_address[1]
print("D4R4_REPORT " + json.dumps(report), flush=True)

# Diagnostics: log every request the worker receives and every outcome it sends.
import logging
logging.basicConfig(level=logging.INFO, stream=sys.stderr,
                    format="%(levelname)-7s %(name)s: %(message)s")
_log = logging.getLogger("cardioassist.d4r4.worker")

_original_serve = server.serve_execution
def _logged_serve(pointer):
    _log.info("received pointer: %s", sorted(pointer))
    try:
        outcome = _original_serve(pointer)
    except BaseException as error:
        _log.exception("serve_execution failed")
        # Surface the UNDERLYING cause that the worker's IPC boundary collapses
        # into one generic refusal. Diagnostic only; public refusal semantics are
        # unchanged. This is what turns
        # ``ActualIntegrationRefusal: actual_inference_not_available`` back into
        # the real NoReferencedTableError when the registration is missing.
        cause = error.__cause__ or error.__context__
        _log.error("underlying cause: %r", cause)
        raise
    _log.info("served outcome status=%s result_id=%s",
              outcome.get("status"), outcome.get("result_id"))
    return outcome
server.serve_execution = _logged_serve
_log.info("worker listening on %s", server.server_address)
server.serve_forever()
"""
