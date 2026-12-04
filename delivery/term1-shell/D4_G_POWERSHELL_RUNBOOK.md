# D4-G — owner-local PowerShell runbook (copy/paste)

One pass, top to bottom, in **PowerShell 7** (or Windows PowerShell 5.1) started in the
folder where you keep your checkouts. Every block is copyable as-is.

**What this does and does not do.** It verifies the D4 educational chain locally with the
**original model artifact and synthetic inputs only**. It does **not** authorize clinical
use, production serving, operational A2 acceptance, or publication of any result to a
patient. `MERGE=HOLD` stays in force. Your model bundle and producer key never leave your
machine and are never asked for by anyone else.

> Placeholders you may need to change are marked `# <<< EDIT` (checkout root, runtime
> python, bundle root). Nothing else should need editing.

---

## 0. Sanity: which python, which branch

```powershell
$Repo = "E:\CardioAssist_AI_GitHub_Starter"          # <<< EDIT checkout root
$Py   = "E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe"   # <<< EDIT pinned runtime

cd $Repo
git switch arena/4cda2423-cardioassist-ai
git log --oneline -8
git status --short
& $Py -c "import sys, numpy, scipy, sklearn, joblib, cryptography as c; print(sys.version.split()[0], numpy.__version__, scipy.__version__, sklearn.__version__, joblib.__version__, c.__version__)"
```

Expect: `3.12.x 1.26.4 1.15.3 1.6.1 1.4.2 50.0.2` and a clean `git status`.
If `git status` is not clean, stop — do not run the rest on a dirty tree.

---

## 1. Arena-side suites only (fast, no bundle, no keys)

```powershell
cd $Repo
& $Py delivery\term1-shell\scripts\run_d4_focused_suite.py
```

Expect the last two lines to be:

```text
summary: 7/7 Arena-side suites passed
OWNER-LOCAL evidence: NOT RUN (see D4_G_POWERSHELL_RUNBOOK.md)
```

`OWNER-LOCAL ... NOT RUN` is the **correct** line at this point. Those three items become
green only in §3–§5 below, on your machine.

To keep the machine-readable evidence:

```powershell
& $Py delivery\term1-shell\scripts\run_d4_focused_suite.py --junit var\d4-evidence
Get-ChildItem var\d4-evidence
```

---

## 2. Fresh disposable demo environment (default app, no activation)

```powershell
cd $Repo
& $Py delivery\term1-shell\scripts\setup_demo.py --reset
```

Expect these lines (order may vary slightly):

```text
private document root ready and verified: ...\Temp\cardioassist-demo-docs
wrote .env.demo (32 random bytes per secret)
... migration graph to head 20261202_10 ...
note: no OCR worker is listening on 127.0.0.1:8077.
```

`private document root ready and verified` is the **D4-E** fix. If it is missing, or you
see `Cannot prepare the private document root`, do the `icacls` block in
`QUICKSTART_WINDOWS.md` §"protected directory" for **that one folder only**, delete the
folder, and re-run. Do not touch permissions of any parent or shared folder.

---

## 3. Default app smoke (expects fail-closed inference)

```powershell
# terminal A
cd $Repo
& $Py delivery\term1-shell\scripts\run_demo_backend.py

# terminal B
cd $Repo
& $Py delivery\term1-shell\scripts\http_smoke_test.py
```

Expect: **PASS 33 / BLOCKED 0 / exit 0**. `GET /v1/me/documents` must be **200**, not 500
and not 503. In the default graph, `POST /v1/assessments` still answers
`INFERENCE_UNAVAILABLE` and no result is ever produced — that is the barrier working.

Record it:

```powershell
& $Py delivery\term1-shell\scripts\http_smoke_test.py 2>&1 | Tee-Object var\d4-smoke.txt
Select-String -Path var\d4-smoke.txt -Pattern "PASS|BLOCKED"
```

---

## 4. Genuine original-artifact execution (D4-B), NO database write

This is the step only you can run: your bundle, your producer key, your machine.

```powershell
$Bundle = "E:\CardioAssist_AI_GitHub_Starter\data\experiments"   # <<< EDIT bundle root
$Work   = "E:\CAI-A2-Native-Work"                                 # <<< EDIT work root

cd $Repo
& $Py -c @"
import json, pathlib, sys
sys.path.insert(0, '.')
from ai.packaging import get_or_create_local_signing_key
from term1_ai_worker import synthetic_ipc_harness as h

# Your producer key: %LOCALAPPDATA%\CardioAssistAI\local_bundle_hmac_v1.key
# (or CARDIOASSIST_LOCAL_SIGNING_KEY_PATH). Read-only here: it already exists.
signing_key = get_or_create_local_signing_key()

bundle = pathlib.Path(r'$Bundle')
# --- identify the accepted D-047 bundle directory (read-only) ---
cands = [p for p in bundle.iterdir() if p.is_dir() and 'cleveland_d047' in p.name.lower()]
print('candidate bundles:', [p.name for p in cands])
assert len(cands) == 1, 'expected exactly one D-047 bundle; resolve manually'
rootdir = cands[0]
print('bundle:', rootdir.name)

# --- authenticate the captured bytes (producer key from %LOCALAPPDATA%) ---
captured = h.capture_development_inventory(rootdir)
manifest_sha = h.capture_sha256(captured, 'manifest.json')
print('manifest sha256:', manifest_sha)
h.authenticate_synthetic_development_capture(
    captured, signing_key=signing_key, expected_manifest_sha256=manifest_sha)
identity = h.artifact_identity_from_capture(rootdir.name, captured)
print(json.dumps(identity, indent=2))
"@
```

The printed identity must be:

```text
bundle         cai_real_cleveland_d047_20261027T070610Z_deffa577
manifest       089f931be27be67606b9d2622beea54208976f1743a70909029619f50a6e5d4a
source         a74b7efa387bc9d108d7d0115d831fe9b414b29ae7124f331b622b4efa0427c8
model          cai_real_da-a2_da_a2_resting_v1 v0.2.0
family         l2_logistic_regression   profile CLEVELAND_D047_FROZEN_V1
panel          da_a2_resting_v1   contract c18ad4cd2cf08f6fefb2e340573760da7000bc1d8eb4ad38783b873c018e57b8
```

**If any digest differs, STOP.** Do not "fix" it by editing the expectation — report it.
Then run the genuine execution on a **synthetic** five-field record that is **not** the
historical D-2016 observation:

```powershell
cd $Repo
& $Py -c @"
import json, sys, uuid
sys.path.insert(0, '.')
from ai.packaging import get_or_create_local_signing_key
from term1_ai_worker import synthetic_ipc_harness as h
from term1_ai_worker import d4_educational_executor as ex

signing_key = get_or_create_local_signing_key()
rootdir, captured, manifest_sha = None, None, None
import pathlib
bundle = pathlib.Path(r'$Bundle')
rootdir = [p for p in bundle.iterdir() if p.is_dir() and 'cleveland_d047' in p.name.lower()][0]
captured = h.capture_development_inventory(rootdir)
manifest_sha = h.capture_sha256(captured, 'manifest.json')
h.authenticate_synthetic_development_capture(
    captured, signing_key=signing_key, expected_manifest_sha256=manifest_sha)

predictor = h.load_artifact_predictor(
    rootdir, captured, signing_key=signing_key,
    trusted_root=bundle, manifest_sha256=manifest_sha)

# a SYNTHETIC record, deliberately NOT the historical observation
inputs = {'age': 61, 'sex': 0, 'cp': 2, 'trestbps': 152, 'restecg': 1}
units  = {'age': 'years', 'trestbps': 'mmHg'}
ids = {k: str(uuid.uuid4()) for k in ('assessment_id', 'attempt_id', 'snapshot_id')}

out = ex.execute_educational(
    predictor=predictor,
    trusted_calibration=h.trusted_calibration_from_capture(captured),
    sibling_sha256s=h.trusted_sibling_digests_from_capture(captured),
    expected_identity=h.artifact_identity_from_capture(rootdir.name, captured),
    inputs=inputs, units=units, missing_reasons={}, ids=ids,
    generation=1, fence_token='a'*64, worker_id='owner-local-d4',
    snapshot_sha256='b'*64, source_kind='synthetic_demo_patient_manual',
    consent_synthetic=True)

p = out['projection']
print(json.dumps({
    'raw_model_score': p['raw_model_score'],
    'raw_model_log_odds': p['raw_model_log_odds'],
    'calibrated_research_score': p['calibrated_research_score'],
    'calibrated_log_odds': p['calibrated_log_odds'],
    'shap_sum_check_passed': p['shap']['sum_check_passed'],
    'shap_max_abs_discrepancy': p['shap']['max_abs_discrepancy'],
    'lime_status': p['lime_status'],
    'calibration_meta': p['calibration_meta'],
    'serving_eligibility': out['observation']['governance']['serving_eligibility'],
    'clinical_use_authorized': out['observation']['governance']['clinical_use_authorized'],
    'receipt_verified': out['verified'],
}, indent=2))
pathlib.Path(r'$Work\d4-genuine-execution.json').write_text(
    json.dumps(out['observation'], indent=2, sort_keys=True), encoding='utf-8')
print('wrote', r'$Work\d4-genuine-execution.json')
"@
```

Acceptance for §4 — **all** must hold:

| # | Check | Expected |
| --- | --- | --- |
| 4.1 | execution completes, no refusal | four finite scores printed |
| 4.2 | scores are NOT the historical observation | raw ≠ `0.2272918369710833`, calibrated ≠ `0.2378920668167186` |
| 4.3 | SHAP | `sum_check_passed = true`, discrepancy `<= 1e-9` |
| 4.4 | LIME | `CERTIFIED` (or `WITHHELD_QUALITY_NOT_MET`, which is also acceptable — it is explicit) |
| 4.5 | calibration | comes from the artifact, `fit_scope FULL_DEVELOPMENT_OOF_FINAL` |
| 4.6 | governance | `serving_eligibility RESEARCH_ONLY`, `clinical_use_authorized false` |
| 4.7 | receipt | `receipt_verified` includes envelope + input digests |

Nothing was written to any database in §4. That is intentional.

---

## 5. Genuine end-to-end persistence (D4-C) — disposable DB, explicit authorization

> This is the step that **authorizes** the local educational write. It is reversible and
> touches only a disposable database. Do it only if you accept the owner-local educational
> integration decision. It does not authorize clinical use or serving.

```powershell
cd $Repo
& $Py -c @"
import pathlib, sqlite3, sys, uuid, importlib.util
sys.path.insert(0, '.')
from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine
from backend.app.storage.database import Database
from backend.app.term1_c3_doctor_workflow import sqlalchemy_models  # noqa: F401

db = pathlib.Path(r'var\d4-local\d4c.sqlite3')          # <<< EDIT if you want
db.parent.mkdir(parents=True, exist_ok=True)
if db.exists(): db.unlink()
url = f'sqlite:///{db.as_posix()}'

cfg = Config('alembic.ini'); cfg.attributes['database_url'] = url
command.upgrade(cfg, 'head')          # operative head 20261202_10

# apply the PREPARED candidate delta's exact upgrade() (never the graph)
spec = importlib.util.spec_from_file_location(
    'a3_delta', 'backend/migrations/candidates/20261202_11_a3_actual_integration_candidate.py')
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
eng = create_engine(url)
with eng.begin() as conn:
    ctx = MigrationContext.configure(conn)
    with Operations.context(ctx):
        mod.upgrade()
eng.dispose()
print('candidate delta applied to the DISPOSABLE db only')
"@
```

That leaves the database **still refusing** (activation DISABLED, no grant). Confirm it
refuses before authorizing anything:

```powershell
cd $Repo
& $Py -m pytest tests\experiments\test_term1_d4_atomic_persistence.py -q -k "refuses_on_default_schema or without_activation"
```

Now authorize the local educational write on **that disposable database** by pinning the
activation row and its matching publication grant, then run the chain:

```powershell
cd $Repo
& $Py -c @"
import json, pathlib, sqlite3, sys, uuid
sys.path.insert(0, '.')
from datetime import datetime, timezone
from alembic import command
from alembic.config import Config
from backend.app.storage.database import Database
from backend.app.term1_c3_doctor_workflow import sqlalchemy_models  # noqa: F401
from backend.app.term1 import actual_integration as ai, constants as C
from backend.app.term1.timeutil import Clock
from backend.app.term1.tx import write_transaction, read_transaction
# Load the audited test helpers BY PATH: inserting 'tests' on sys.path would put
# tests/backend ahead of backend/ and break the application imports.
import importlib.util
spec = importlib.util.spec_from_file_location(
    'd4_helpers', 'tests/experiments/test_term1_d4_atomic_persistence.py')
H = importlib.util.module_from_spec(spec); spec.loader.exec_module(H)
from ai.packaging import get_or_create_local_signing_key
from term1_ai_worker import synthetic_ipc_harness as h

signing_key = get_or_create_local_signing_key()

# --- self-contained disposable database: migrate, then apply the PREPARED
#     candidate delta's exact upgrade() (the revision graph is never touched) ---
from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine

db_path = pathlib.Path(r'var\d4-local\d4c.sqlite3')
db_path.parent.mkdir(parents=True, exist_ok=True)
if db_path.exists():
    db_path.unlink()
url = f'sqlite:///{db_path.as_posix()}'
cfg = Config('alembic.ini'); cfg.attributes['database_url'] = url
command.upgrade(cfg, 'head')          # operative head 20261202_10, unchanged
delta_spec = importlib.util.spec_from_file_location(
    'a3_delta', 'backend/migrations/candidates/20261202_11_a3_actual_integration_candidate.py')
delta = importlib.util.module_from_spec(delta_spec); delta_spec.loader.exec_module(delta)
eng = create_engine(url)
with eng.begin() as conn:
    ctx = MigrationContext.configure(conn)
    with Operations.context(ctx):
        delta.upgrade()
eng.dispose()

database = Database(url)
clock = Clock(source=lambda: datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc))

# --- your original bundle, authenticated ---
bundle = pathlib.Path(r'$Bundle')
rootdir = [p for p in bundle.iterdir() if p.is_dir() and 'cleveland_d047' in p.name.lower()][0]
captured = h.capture_development_inventory(rootdir)
manifest_sha = h.capture_sha256(captured, 'manifest.json')
h.authenticate_synthetic_development_capture(
    captured, signing_key=signing_key, expected_manifest_sha256=manifest_sha)
loaded = {
    'predictor': h.load_artifact_predictor(rootdir, captured,
        signing_key=signing_key, trusted_root=bundle,
        manifest_sha256=manifest_sha),
    'trusted_calibration': h.trusted_calibration_from_capture(captured),
    'sibling_sha256s': h.trusted_sibling_digests_from_capture(captured),
    'expected_identity': h.artifact_identity_from_capture(rootdir.name, captured),
}

H._activate(db_path)                    # OWNER-LOCAL AUTHORIZATION (disposable db)
ids = H._seed_chain(database, clock=clock)
execution = H._execute(loaded, ids)

from term1_ai_worker import d4_educational_completion as completion
with write_transaction(database) as session:
    outcome = completion.complete_educational(
        session=session, clock=clock, execution=execution,
        trusted_calibration=loaded['trusted_calibration'],
        expected_identity=loaded['expected_identity'])

print('completion outcome keys:', sorted(outcome) if isinstance(outcome, dict) else outcome)
print('inference_result rows :', H._counts(db_path)['results'])
print('assessment state      :', H._assessment_state(db_path, ids.assessment_id))
with read_transaction(database) as session:
    from backend.app.term1.models import InferenceResult
    row = session.query(InferenceResult).one()
    print('serving_eligibility   :', row.serving_eligibility)
    print('clinical_use_authorized:', row.clinical_use_authorized)
    print('calibrated score      :', row.calibrated_research_score)
database.dispose()
"@
```

Acceptance for §5:

| # | Check | Expected |
| --- | --- | --- |
| 5.1 | exactly one `inference_result` row | `1` |
| 5.2 | assessment landed | `('PENDING_REVIEW', 'NOT_REVIEWED', 0, <result_id>)` |
| 5.3 | persisted governance | `RESEARCH_ONLY` / `clinical_use_authorized` false |
| 5.4 | persisted score | equals the §4 calibrated score for the same inputs |
| 5.5 | re-running the completion | refuses (`actual_integration_disabled`/fenced family), still 1 row |

Then prove the doctor-review lifecycle picks it up (still on the disposable DB), and that
the **default** app does not:

```powershell
cd $Repo
& $Py -m pytest tests\experiments\test_term1_d4_atomic_persistence.py -q
& $Py -m pytest tests\experiments\test_term1_d4_contract_boundary.py -q
```

---

## 6. Roll back everything you just created

```powershell
cd $Repo
# stop the backend first (Ctrl+C in terminal A)
Remove-Item -Recurse -Force var\d4-local -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force var\d4-evidence, var\d4-smoke.txt -ErrorAction SilentlyContinue
& $Py delivery\term1-shell\scripts\setup_demo.py --reset
git status --short          # must be clean again
```

The candidate migration was only ever applied to the disposable file above. The operative
migration head remains `20261202_10`; `alembic heads` must still print exactly one head.

---

## 7. What to send back

Paste, or attach:

1. `git rev-parse HEAD` and `git status --short` output.
2. §1 `summary:` lines (including the `OWNER-LOCAL ... NOT RUN` line).
3. §3 `PASS/BLOCKED` counts and the `GET /v1/me/documents` status code.
4. §4 printed JSON (the four scores, SHAP discrepancy, LIME status, receipt flag).
5. §5 rows count, assessment state tuple, and the persisted governance fields.
6. Any line that did not match the expected value — unresolved is fine, silent is not.

Do **not** paste `.env.demo`, the producer key, the bundle bytes, or any real patient data.

---

## 8. What still needs Central before anything else happens

* `MERGE=HOLD` — this runbook does not merge anything.
* The candidate migration `20261202_11` stays **outside** the revision graph until Central
  reviews it.
* `PRODUCTION_ACTIVATION=NOT_AUTHORIZED`, `FULL_OPERATIONAL_A2=NOT_ACCEPTED`,
  `A3=NOT_AUTHORIZED`, `B=NOT_AUTHORIZED` all remain in force.
* Your §5 run is **owner-local educational evidence**. It is not operational A2
  acceptance, not clinical validation, and not a publication approval.
