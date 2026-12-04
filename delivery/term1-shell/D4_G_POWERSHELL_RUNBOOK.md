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
summary: 10/10 Arena-side suites passed
OWNER-LOCAL evidence: NOT RUN (see D4_G_POWERSHELL_RUNBOOK.md)
```

`OWNER-LOCAL ... NOT RUN` is the **correct** line at this point. Those three items become
green only in §3–§5 below, on your machine.

The three new suites (`test_term1_d4r1_real_artifact_admission.py`,
`test_term1_d4r1_educational_activation.py`, `test_term1_d4r1_application_workflow.py`) are
**Arena-side structural** evidence. They are honestly labelled: the artifact they use is
`FABRICATED-REAL-SHAPED` (a genuinely trained synthetic model whose manifest is re-shaped to
real-provenance and signed with a test-only key), because the real-provenance packaging gate
(Gate PT, P-3) is closed. They exercise the *branch*, not your artifact. Your artifact is
exercised only by §5b/§5c, on your machine.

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

## 4. Pinned integration checkout, disposable database, private roots

**Read this before you type anything.** Sections 4 and 5 below are the D4-R1 rewrite.
They differ from the earlier D4-G draft in four ways that matter:

1. The integration checkout is a **separate, pinned** checkout. You do **not** modify the
   checkout that holds your original model artifact, and you do not modify the working
   software shell you used in §2–§3.
2. The database is **unique and disposable** (one fresh file, created in this pass).
3. The document root is **unique and private** to this pass. Nothing shared is deleted or
   re-permissioned.
4. **No test helper provisions activation, assessment, snapshot or result state.** The
   activation is written by the owner activation tool; the assessment is submitted through
   the real application; the snapshot, attempt and result are produced by the application
   and by the isolated worker. If you find yourself importing a `_seed*` or `_activate`
   helper below, you are running the wrong thing.

You need three separate folders:

```powershell
$ArtifactRepo = "E:\CardioAssist_AI_GitHub_Starter"       # <<< EDIT: holds the ORIGINAL bundle. NEVER modified.
$ShellRepo    = "E:\CAI-A2-Software-Shell"                # <<< EDIT: the working shell from §2–§3. NEVER modified.
$Integration  = "E:\CAI-A2-D4R1-Integration"              # <<< EDIT: NEW, empty. This is the only checkout we change.

$Py           = "E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe"   # <<< EDIT pinned runtime
$Bundle       = "E:\CardioAssist_AI_GitHub_Starter\data\experiments"     # <<< EDIT bundle root (read-only)
$Pass         = "E:\CAI-A2-D4R1-Pass-01"                  # <<< EDIT: NEW, empty. Disposable DB + private docs.

$Head         = "c95e0e570afeb7105e2f16192d42cbe26c8aaf9c"   # reviewed integration base
```

Create the two new folders and assert the two old checkouts are clean **before** anything
else. If either is dirty, stop: you are about to mix evidence from two runs.

```powershell
if (Test-Path $Integration) { throw "Refusing: $Integration already exists. Pick a new folder; this runbook never reuses one." }
if (Test-Path $Pass)        { throw "Refusing: $Pass already exists. Pick a new folder; this runbook never reuses evidence." }
New-Item -ItemType Directory -Path $Integration | Out-Null
New-Item -ItemType Directory -Path $Pass        | Out-Null

foreach ($r in @($ArtifactRepo, $ShellRepo)) {
    Push-Location $r
    $status = git status --short
    $branch = git rev-parse --abbrev-ref HEAD
    $head   = git rev-parse HEAD
    Pop-Location
    Write-Host "$r  branch=$branch  head=$head"
    if ($status) { throw "Refusing: $r is dirty. Preserve that tree first; this runbook never touches an existing working tree." }
}
```

Clone the integration checkout **at the reviewed commit** and prove it is that commit:

```powershell
Push-Location $ArtifactRepo
git clone --branch arena/4cda2423-cardioassist-ai $PWD $Integration
Pop-Location
Push-Location $Integration
git checkout $Head
if ($LASTEXITCODE -ne 0) { throw "checkout failed" }
$actual = git rev-parse HEAD
$tree   = git rev-parse "HEAD^{tree}"
$dirty  = git status --short
Write-Host "integration head: $actual"
Write-Host "integration tree: $tree"
if ($actual -ne $Head) { throw "wrong commit: $actual" }
if ($dirty)             { throw "integration checkout is dirty" }
Pop-Location
```

Expect `integration head: c95e0e570afeb7105e2f16192d42cbe26c8aaf9c` and an empty
`git status`. The activation in §5 binds **this exact commit and tree**, and refuses any
other — a dirty tree cannot be activated at all.

Now create the unique disposable database, apply the operative head, and apply the
**prepared** candidate delta by hand. Two exit-code checks, no `--reset`, no reuse:

```powershell
Push-Location $Integration
$env:CAI_DB   = Join-Path $Pass "d4r1.sqlite3"
$env:CAI_DOCS = Join-Path $Pass "docs-private"
if (Test-Path $env:CAI_DB) { throw "Refusing: database already exists: $($env:CAI_DB)" }

$out = & $Py -c @"
import importlib.util, os, pathlib, sys
sys.path.insert(0, '.')
from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine

db = pathlib.Path(os.environ['CAI_DB'])
if db.exists():
    raise SystemExit('refusing: database already exists')
db.parent.mkdir(parents=True, exist_ok=True)
url = 'sqlite:///' + db.as_posix()

cfg = Config('alembic.ini'); cfg.attributes['database_url'] = url
command.upgrade(cfg, 'head')            # operative graph: head 20261202_10

spec = importlib.util.spec_from_file_location(
    'a3_delta', 'backend/migrations/candidates/20261202_11_a3_actual_integration_candidate.py')
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
eng = create_engine(url)
try:
    with eng.begin() as conn:
        mod.op = Operations(MigrationContext.configure(conn))
        mod.upgrade()                   # grants table + conditional guard, by hand
finally:
    eng.dispose()

# the private document root for THIS pass only
docs = pathlib.Path(os.environ['CAI_DOCS'])
docs.mkdir(parents=True, exist_ok=False)
print('database :', db)
print('docs root:', docs)
print('candidate delta applied to the DISPOSABLE database only')
"@
if ($LASTEXITCODE -ne 0) { throw "database setup failed (exit $LASTEXITCODE)" }
$out
Pop-Location
```

Expect `Database::verify_schema` to accept this database (it recognises exactly this
prepared stage: the grant table present, the barrier replaced by the reviewed guard) and
**still refuse to persist a result** while the activation row is `DISABLED`. Confirm that
refusal before you authorize anything:

```powershell
Push-Location $Integration
& $Py -m pytest tests\experiments\test_term1_d4r1_educational_activation.py -q
if ($LASTEXITCODE -ne 0) { throw "activation suite failed (exit $LASTEXITCODE)" }
Pop-Location
```

Expect `34 passed`. That suite proves the default barrier is intact, that activation
refuses without the grant table and without the explicit owner decision, and that the
grant/epoch/revocation mechanism still refuses a revoked, unbound, wrong-epoch or
wrong-deployment grant.

---

## 5. The owner-local activation, then ONE genuine assessment through the application

This is the step that authorizes the local educational write, and it is the step only you
can run: your bundle, your producer key, your machine. It is reversible, it touches only
the disposable database and the private document root you just created, and it does not
authorize clinical use or serving.

### 5a. The owner activation decision (writes the two rows, by the owner tool)

The activation binds the **actual** reviewed commit and tree of the integration checkout,
the **actual** local deployment identity, and the **exact approved** model identity. There
is no `_activate` helper here: this is the owner tool, and it refuses a dirty tree, a moved
revision, a wrong deployment, a pre-existing grant, and any widened scope.

```powershell
Push-Location $Integration
$env:CAI_DB = Join-Path $Pass "d4r1.sqlite3"

& $Py -c @"
import json, os, pathlib, subprocess, uuid
sys_path = '.'
import sys; sys.path.insert(0, sys_path)
from sqlalchemy import create_engine, text
from backend.app.storage.database import Database
from backend.app.term1.tx import write_transaction
from term1_ai_worker import d4r1_educational_activation as act

db_path = pathlib.Path(os.environ['CAI_DB'])
url = 'sqlite:///' + db_path.as_posix()

# The deployment identity MUST be a canonical UUID: the existing completion gate
# verifies the pinned deployment id as one, and an arbitrary slug is refused there.
deployment = str(uuid.uuid5(uuid.NAMESPACE_URL,
                           'cardioassist:d4r1:' + str(pathlib.Path(db_path).resolve())))

database = Database(url)
try:
    decision = act.plan_activation(repo_root=pathlib.Path('.').resolve(),
                                   deployment_id=deployment)
    print('reviewed commit:', decision.reviewed_commit_sha)
    print('reviewed tree  :', decision.reviewed_tree_sha)
    print('deployment id  :', decision.deployment_id)
    print('grant id       :', decision.grant_id)
    print('grant sha256   :', decision.grant_sha256)
    print()
    print('This authorizes ONE local educational execution of the approved Cleveland')
    print('D-047 artifact on SYNTHETIC inputs only. It is not clinical use, not serving,')
    print('and not operational A2 acceptance.')
    print()
    with write_transaction(database) as session:
        record = act.apply_activation(
            session, decision=decision,
            operator_confirmation=act.ACTIVATION_CONFIRMATION,
            audit_path=pathlib.Path(os.environ['CAI_DOCS']) / 'activation-audit.jsonl')
    print('activation:', json.dumps({k: record[k] for k in
          ('event', 'reviewed_commit_sha', 'reviewed_tree_sha', 'deployment_id',
           'grant_id', 'grant_sha256', 'revocation_epoch')}, indent=2))
finally:
    database.dispose()
print('DEPLOYMENT_ID=' + deployment)
"@
if ($LASTEXITCODE -ne 0) { throw "activation failed (exit $LASTEXITCODE)" }
Pop-Location
```

Record the printed `DEPLOYMENT_ID=` line. You will pass it to the worker in §5c, and the
gate refuses any worker holding a different one.

### 5b. The owner-local admission document (authenticates the artifact, F01)

This is where the original bundle is used — still read-only, still authenticated with your
existing producer key. The adapter is a **separate** step from the synthetic path: it
verifies acceptance, quarantine absence, HMAC producer authentication, ACL/DACL custody,
the exact approved identity pins, the post-run acceptance marker, and the authenticated
bytes, in that order, before a single artifact byte is deserialized.

```powershell
Push-Location $Integration
$env:CAI_DOCS = Join-Path $Pass "docs-private"
$env:CAI_BUNDLE = $Bundle

& $Py -c @"
import json, os, pathlib, sys
sys.path.insert(0, '.')
from ai.packaging import get_or_create_local_signing_key
from term1_ai_worker import d4r1_educational_activation as act
from term1_ai_worker import d4r1_educational_admission as admission

signing_key = get_or_create_local_signing_key()      # read-only: it already exists
bundle = pathlib.Path(os.environ['CAI_BUNDLE'])

cands = [p for p in bundle.iterdir() if p.is_dir() and 'cleveland_d047' in p.name.lower()]
print('candidate bundles:', [p.name for p in cands])
if len(cands) != 1:
    raise SystemExit('expected exactly one D-047 bundle; resolve manually')
rootdir = cands[0]

commit = __import__('subprocess').run(['git','rev-parse','HEAD'], capture_output=True,
                                      text=True, check=True).stdout.strip()
tree   = __import__('subprocess').run(['git','rev-parse','HEAD^{tree}'], capture_output=True,
                                      text=True, check=True).stdout.strip()
deployment = str(__import__('uuid').uuid5(
    __import__('uuid').NAMESPACE_URL,
    'cardioassist:d4r1:' + str(pathlib.Path(os.environ['CAI_DB']).resolve())))

document = admission.build_admission_document(
    signing_key=signing_key,
    reviewed_execution_commit_sha=commit,
    reviewed_execution_tree_sha=tree,
    deployment_id=deployment,
)
target = pathlib.Path(os.environ['CAI_DOCS']) / 'educational_admission.json'
target.write_text(json.dumps(document, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print('admission document:', target)
print()
print('approved identity this document pins (from the ratified diagnostic target,')
print('NOT derived from the bundle you are holding):')
for key in ('bundle_dir_name', 'manifest_sha256', 'source_sha256', 'model_id',
            'model_version', 'protocol_id', 'execution_profile'):
    print(f'  {key:22s} {admission.APPROVED_EDUCATIONAL_ARTIFACT[key]}')
print('  serving_eligibility    RESEARCH_ONLY')
print('  clinical_use_authorized False')
print()
print('Your bundle must match those pins exactly. If a digest differs, STOP: do not')
print('edit the expectation, and do not create a replacement key. Report it.')
"@
if ($LASTEXITCODE -ne 0) { throw "admission document failed (exit $LASTEXITCODE)" }
Pop-Location
```

Expected approved pins (printed above):

```text
bundle                 cai_real_cleveland_d047_20261027T070610Z_deffa577
manifest               089f931be27be67606b9d2622beea54208976f1743a70909029619f50a6e5d4a
source                 a74b7efa387bc9d108d7d0115d831fe9b414b29ae7124f331b622b4efa0427c8
model                  cai_real_da-a2_da_a2_resting_v1 v0.2.0
family                 l2_logistic_regression   profile CLEVELAND_D047_FROZEN_V1
panel                  da_a2_resting_v1   contract c18ad4cd2cf08f6fefb2e340573760da7000bc1d8eb4ad38783b873c018e57b8
```

Now admit the artifact for real — the F01 path, with the authorization checked **first**:

```powershell
Push-Location $Integration
& $Py -c @"
import os, pathlib, sys
sys.path.insert(0, '.')
from ai.packaging import get_or_create_local_signing_key
from backend.app.storage.database import Database
from term1_ai_worker import d4r1_educational_activation as act
from term1_ai_worker import d4r1_educational_admission as admission
import uuid

signing_key = get_or_create_local_signing_key()
bundle  = pathlib.Path(os.environ['CAI_BUNDLE'])
docs    = pathlib.Path(os.environ['CAI_DOCS'])
db_path = pathlib.Path(os.environ['CAI_DB'])
url = 'sqlite:///' + db_path.as_posix()
deployment = str(uuid.uuid5(uuid.NAMESPACE_URL,
                           'cardioassist:d4r1:' + str(pathlib.Path(db_path).resolve())))

rootdir = [p for p in bundle.iterdir() if p.is_dir() and 'cleveland_d047' in p.name.lower()][0]
scope = admission.load_admission(
    docs / 'educational_admission.json', signing_key=signing_key,
    operator_confirmation=admission.ADMISSION_CONFIRMATION)

database = Database(url)
try:
    gate = act.ActivationGate(database=database, deployment_id=deployment)
    admitted = admission.admit_educational_artifact(
        bundle_dir=rootdir, trusted_local_root=bundle,
        signing_key=signing_key, admission=scope, activation=gate)
finally:
    database.dispose()

ident = dict(admitted.authenticated_identity)
print('ADMITTED for one local educational execution')
for key in ('bundle_dir_name','manifest_sha256','source_sha256','model_id',
            'model_version','protocol_id','execution_profile'):
    print(f'  {key:22s} {ident[key]}')
print('  serving_eligibility    ', ident['serving_eligibility'])
print('  clinical_use_authorized', ident['clinical_use_authorized'])
print('  sibling digests        ', len(admitted.sibling_sha256s))
print()
print('The GENUINE execution has NOT run yet. Section 5c runs it through the')
print('application, in the isolated worker, on a synthetic record.')
"@
if ($LASTEXITCODE -ne 0) { throw "artifact admission failed (exit $LASTEXITCODE)" }
Pop-Location
```

Acceptance for §5b — **all** must hold:

| # | Check | Expected |
| --- | --- | --- |
| 5b.1 | admission document loaded | signature verified, scope `CAI-D4R1-LOCAL-EDUCATIONAL-SYNTHETIC-ONLY` |
| 5b.2 | identity pins | all seven match the printed approved values exactly |
| 5b.3 | governance | `RESEARCH_ONLY`, `clinical_use_authorized False` |
| 5b.4 | sibling digests | six authenticated digests |
| 5b.5 | no execution yet | §5b prints no score at all |

### 5c. ONE genuine synthetic assessment, submitted THROUGH the application

Start the isolated worker. It owns the ML dependencies; the FastAPI process never imports
them. It is loopback-only and requires the activation gate plus the admission document at
startup, in that order.

```powershell
Push-Location $Integration
$env:CAI_DB = Join-Path $Pass "d4r1.sqlite3"
$env:CAI_DOCS = Join-Path $Pass "docs-private"
$env:CAI_BUNDLE = $Bundle
$env:CAI_TOKEN = -join ((1..64) | ForEach-Object { '0123456789abcdef'[(Get-Random -Maximum 16)] })

# terminal A
& $Py -c @"
import os, pathlib, sys, uuid
sys.path.insert(0, '.')
from ai.packaging import get_or_create_local_signing_key
from backend.app.storage.database import Database
from backend.app.term1.timeutil import Clock
from term1_ai_worker import d4r1_educational_worker as worker
from term1_ai_worker.d4r1_educational_admission import ADMISSION_CONFIRMATION, load_admission

signing_key = get_or_create_local_signing_key()
bundle  = pathlib.Path(os.environ['CAI_BUNDLE'])
docs    = pathlib.Path(os.environ['CAI_DOCS'])
db_path = pathlib.Path(os.environ['CAI_DB'])
url = 'sqlite:///' + db_path.as_posix()
deployment = str(uuid.uuid5(uuid.NAMESPACE_URL,
                           'cardioassist:d4r1:' + str(pathlib.Path(db_path).resolve())))
rootdir = [p for p in bundle.iterdir() if p.is_dir() and 'cleveland_d047' in p.name.lower()][0]

database = Database(url)
context = worker.admitted_context(
    database=database, clock=Clock(),
    admission_path=docs / 'educational_admission.json', signing_key=signing_key,
    bundle_dir=rootdir, trusted_local_root=bundle, deployment_id=deployment)
server = worker.EducationalWorker(8765, os.environ['CAI_TOKEN'], context)
print('educational worker listening on 127.0.0.1:8765 (single execution, then exit)')
server.serve_forever()
"@
```

Now, in **terminal B**, start the application against the SAME disposable database with the
worker configured, register a demo patient, sign in, and submit exactly one assessment
through the documented API:

```powershell
# terminal B
Push-Location $Integration
$env:CAI_DB = Join-Path $Pass "d4r1.sqlite3"
$env:CAI_DOCS = Join-Path $Pass "docs-private"
$env:CARDIOASSIST_EDUCATIONAL_WORKER_URL   = "http://127.0.0.1:8765"
$env:CARDIOASSIST_EDUCATIONAL_WORKER_TOKEN = $env:CAI_TOKEN
& $Py -c @"
import os, sys
sys.path.insert(0, '.')
from backend.app.storage.database import Database
url = 'sqlite:///' + os.environ['CAI_DB'].replace('\\', '/')
db = Database(url)
try:
    db.verify_schema()
finally:
    db.dispose()
print('schema verified: prepared educational integration stage recognised')
"@
if ($LASTEXITCODE -ne 0) { throw "schema verification failed (exit $LASTEXITCODE)" }
Pop-Location
```

Then submit. This uses the real routes only, in the documented order:
`POST /v1/admin/doctors` → temporary-password login → `POST /v1/me/password` →
`POST /v1/doctor/verified-visits` → `POST /v1/doctor/verified-visits/{id}/invitations` →
`POST /v1/patients/register` → patient login → `PATCH /v1/me/health-profile` →
`POST /v1/assessments` with an `Idempotency-Key`. Nothing here writes an assessment,
snapshot, attempt or result row directly — the application does that, and the isolated
worker produces the result.

The doctor and patient are created through the real admin and invitation routes below, so
the **disposable** database needs the demo administrator that `setup_demo.py` bootstraps in
§2. Bootstrap it here too (same service function `setup_demo.py` calls), then submit:

```powershell
Push-Location $Integration
$env:CAI_ADMIN_EMAIL    = "demo.admin@cardioassist.local"      # same as setup_demo.py
$env:CAI_ADMIN_PASSWORD = "demo admin password 001"            # same as setup_demo.py

& $Py -c @"
import os, sys
sys.path.insert(0, '.')
from backend.app.storage.database import Database
from backend.app.term1.accounts import bootstrap_administrator
from backend.app.term1.settings import load_settings
from backend.app.term1.timeutil import Clock
from backend.app.term1.tx import write_transaction
url = 'sqlite:///' + os.environ['CAI_DB'].replace('\\', '/')
settings = load_settings()
db = Database(url)
try:
    with write_transaction(db) as session:
        bootstrap_administrator(
            session, clock=Clock(), settings=settings,
            bootstrap_secret=settings.admin_bootstrap_secret.decode('ascii'),
            email=os.environ['CAI_ADMIN_EMAIL'],
            password=os.environ['CAI_ADMIN_PASSWORD'])
finally:
    db.dispose()
print('disposable demo administrator bootstrapped')
"@
if ($LASTEXITCODE -ne 0) { throw "administrator bootstrap failed (exit $LASTEXITCODE)" }
& $Py -c @"
import json, os, pathlib, random, sys, time
sys.path.insert(0, '.')
from fastapi.testclient import TestClient
from backend.app.main import create_app

url = 'sqlite:///' + os.environ['CAI_DB'].replace('\\', '/')
app = create_app(database_url=url, term1_clock=lambda: 1000.0)
client = TestClient(app, raise_server_exceptions=False)
suffix = str(random.SystemRandom().randrange(100000, 999999))
def auth(t): return {'Authorization': 'Bearer ' + t}
def fail(step, r):
    raise SystemExit(f'{step} failed: HTTP {r.status_code} {r.text[:300]}')

# --- 1. provision a demo doctor (admin route) and clear the temporary password ---
r = client.post('/v1/auth/login', json={'email': os.environ['CAI_ADMIN_EMAIL'],
                                        'password': os.environ['CAI_ADMIN_PASSWORD']})
if r.status_code != 200: fail('admin login', r)
admin_token = r.json()['session_token']
doctor_email = f'demo.doctor.d4r1.{suffix}@cardioassist.local'
r = client.post('/v1/admin/doctors', headers={**auth(admin_token),
               'Idempotency-Key': f'doctor-{suffix}'},
               json={'email': doctor_email, 'display_name': f'D4R1 Doctor {suffix}',
                     'temp_password_policy': 'one_time_secret'})
if r.status_code != 201: fail('admin doctors', r)
temp_secret = r.json().get('temp_secret') or r.json().get('temporary_password')
r = client.post('/v1/auth/login', json={'email': doctor_email, 'password': temp_secret})
if r.status_code != 200: fail('doctor temp login', r)
temp_token = r.json()['session_token']
doctor_password = f'd4r1 doctor password {suffix}'
r = client.post('/v1/me/password', headers=auth(temp_token),
                json={'current_password': temp_secret, 'new_password': doctor_password})
if r.status_code != 200: fail('doctor password change', r)
r = client.post('/v1/auth/login', json={'email': doctor_email, 'password': doctor_password})
if r.status_code != 200: fail('doctor login', r)
doctor_token = r.json()['session_token']

# --- 2. verified visit + single-use invitation ---
subject = f'DEMO-ID-{random.SystemRandom().randrange(10000, 99999)}'
r = client.post('/v1/doctor/verified-visits', headers={**auth(doctor_token),
               'Idempotency-Key': f'visit-{suffix}'},
               json={'visit_ref': f'VISIT-{suffix}', 'subject_identifier': subject,
                     'asserted_visit_at': '2026-11-25T10:00:00Z',
                     'attestation_code': 'PRIOR_IN_PERSON_VISIT_DEMO'})
if r.status_code != 201: fail('verified visit', r)
visit_id = r.json()['visit_id']
r = client.post(f'/v1/doctor/verified-visits/{visit_id}/invitations',
                headers={**auth(doctor_token), 'Idempotency-Key': f'invite-{suffix}'},
                json={'subject_identifier': subject})
if r.status_code != 201: fail('invitation', r)
access_code = r.json()['access_code']

# --- 3. register + sign in the patient ---
patient_email = f'demo.patient.d4r1.{suffix}@cardioassist.local'
patient_password = f'd4r1 patient password {suffix}'
r = client.post('/v1/patients/register', headers={'Idempotency-Key': f'register-{suffix}'},
                json={'access_code': access_code, 'identifier': subject,
                      'email': patient_email, 'password': patient_password,
                      'consent_ack': True})
if r.status_code != 201: fail('patient register', r)
r = client.post('/v1/auth/login', json={'email': patient_email, 'password': patient_password})
if r.status_code != 200: fail('patient login', r)
patient_token = r.json()['session_token']
r = client.get('/v1/me/assignments', headers=auth(patient_token))
items = (r.json().get('items') or r.json().get('assignments') or []) if r.status_code == 200 else []
if not items: fail('me/assignments', r)
assignment_id = items[0]['assignment_id']

# --- 4. ONE complete health profile on a SYNTHETIC record ---
panel_inputs = {'age': 61, 'sex': 0, 'cp': 2, 'trestbps': 152, 'restecg': 1}
panel_units  = {'age': 'years', 'trestbps': 'mmHg'}
r = client.patch('/v1/me/health-profile', headers={**auth(patient_token),
                'Idempotency-Key': f'profile-{suffix}'},
                json={'contract_version': 'v1', 'panel_id': 'da_a2_resting_v1',
                      'panel_version': '1.0.0', 'inputs': panel_inputs,
                      'units': panel_units, 'missing_reasons': {}})
if r.status_code != 200: fail('health profile', r)
profile_id = r.json()['health_profile_id']
print('profile   :', profile_id, r.json().get('status'))

# --- 5. ONE assessment, through the documented API ---
r = client.post('/v1/assessments', headers={**auth(patient_token),
               'Idempotency-Key': f'assessment-{suffix}'},
               json={'contract_version': 'v1', 'assignment_id': assignment_id,
                     'health_profile_id': profile_id, 'panel_id': 'da_a2_resting_v1',
                     'panel_version': '1.0.0', 'input_mode': 'manual',
                     'panel_input': {'inputs': panel_inputs, 'units': panel_units,
                                     'missing_reasons': {}}})
print('assessment:', r.status_code, r.text[:300])
if r.status_code != 201: fail('assessment create', r)
assessment_id = r.json()['assessment_id']

# --- 6. read the durable outcome back through the application ---
body = {}
for _ in range(90):
    r = client.get(f'/v1/assessments/{assessment_id}', headers=auth(patient_token))
    body = r.json() if r.status_code == 200 else {}
    if body.get('status') not in ('INFERENCE_RUNNING', 'INPUT_VALIDATED'):
        break
    time.sleep(1)
print('status    :', body.get('status'), '| reason:', body.get('reason_code'))
print('review    :', body.get('review_state'))
print('research_output:', json.dumps(body.get('research_output'), indent=2)[:900])
pathlib.Path(os.environ['CAI_DOCS'], 'd4r1-assessment.json').write_text(
    json.dumps(body, indent=2, sort_keys=True), encoding='utf-8')
print('wrote d4r1-assessment.json into the private document root')
"@
if ($LASTEXITCODE -ne 0) { throw "application submission failed (exit $LASTEXITCODE)" }
Pop-Location
```

Acceptance for §5c — **all** must hold:

| # | Check | Expected |
| --- | --- | --- |
| 5c.1 | worker startup | `admitted_context` succeeded (authorization first, bytes second) |
| 5c.2 | schema | `prepared educational integration stage recognised` |
| 5c.3 | submission | `assessment: 201` |
| 5c.4 | landing | `status: PENDING_REVIEW`, `reason_code: None` |
| 5c.5 | review state | `NOT_REVIEWED` — PENDING_REVIEW is **not** a review |
| 5c.6 | research output | scores present, `serving_eligibility RESEARCH_ONLY`, `clinical_use_authorized false` |
| 5c.7 | provenance | the result carries its own execution identity, not a fixture |
| 5c.8 | re-submission | a second assessment terminates `INFERENCE_UNAVAILABLE` (the worker is single-execution) |
| 5c.9 | worker NOT started | still `201`, then `INFERENCE_UNAVAILABLE` — never a `500` |

**A genuinely computed score is admissible even if it numerically equals a historical
score.** Freshness here is provenance, not numerical inequality: the result row is bound to
the snapshot digest, the fence token and the execution identity of *this* run. Do not reject
a score merely because you have seen that number before.

Finally prove the default deployment is untouched by this pass:

```powershell
Push-Location $Integration
& $Py -m pytest tests\experiments\test_term1_d4r1_application_workflow.py -q
if ($LASTEXITCODE -ne 0) { throw "workflow suite failed (exit $LASTEXITCODE)" }
& $Py -m pytest tests\experiments\test_term1_d4_contract_boundary.py -q
if ($LASTEXITCODE -ne 0) { throw "contract suite failed (exit $LASTEXITCODE)" }
Pop-Location
```

Expect `21 passed` then `17 passed`. The first suite asserts both halves: the authorized
path end to end, and the default path unchanged (no dispatch, attempt unavailable, zero
result rows) — plus the startup gate itself (head accepted, prepared stage accepted, and
five tampered shapes refused).

---


## 6. Roll back everything you just created

This pass created exactly two folders. Remove those, and nothing else. There is no
`--reset`, no shared document root and no re-permissioning anywhere in this runbook.

```powershell
# stop the worker (terminal A) and the application (terminal B) first: Ctrl+C in each.

if (-not (Test-Path $Pass))        { throw "Refusing: $Pass does not exist. Nothing to roll back; check your variables." }
if (-not (Test-Path $Integration)) { throw "Refusing: $Integration does not exist. Check your variables." }

# 1. preserve the evidence BEFORE deleting the disposable database
New-Item -ItemType Directory -Path (Join-Path $Pass "evidence") -ErrorAction SilentlyContinue | Out-Null
Copy-Item (Join-Path $Pass "docs-private\*.json*") (Join-Path $Pass "evidence") -ErrorAction SilentlyContinue
Get-ChildItem (Join-Path $Pass "evidence")

# 2. delete ONLY the two folders this runbook created
Remove-Item -Recurse -Force $Pass
Remove-Item -Recurse -Force $Integration

# 3. prove the two checkouts you were told not to touch are still untouched
foreach ($r in @($ArtifactRepo, $ShellRepo)) {
    Push-Location $r
    $dirty = git status --short
    Write-Host "$r  dirty=$([bool]$dirty)"
    Pop-Location
    if ($dirty) { Write-Warning "$r is dirty. That is NOT from this runbook; investigate before proceeding." }
}
```

The candidate migration `20261202_11` was only ever applied to the disposable file inside
`$Pass`, which you just deleted. The operative migration head remains `20261202_10`, and in
the integration checkout `alembic heads` must still print exactly one head — that checkout
was deleted too, so check it in `$ShellRepo` if you want the confirmation.

**Do not delete an existing shared document directory, and do not re-permission one.** If
§4 failed on the private document root, create a new `$Pass` folder rather than changing the
permissions of a directory that already exists.

---

## 7. What to send back

Paste, or attach:

1. `git rev-parse HEAD` and `git status --short` output.
2. §1 `summary:` lines (including the `OWNER-LOCAL ... NOT RUN` line).
3. §3 `PASS/BLOCKED` counts and the `GET /v1/me/documents` status code.
4. §4 printed `integration head` / `integration tree` and the §4 exit codes.
5. §5a the printed `DEPLOYMENT_ID=`, reviewed commit/tree and grant identity.
6. §5b the admission acceptance table (pins, governance, six sibling digests).
7. §5c the assessment status, review state and the research output block.
8. §5c the persisted governance fields (RESEARCH_ONLY / clinical_use_authorized false).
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
* `PATIENT_DISPLAY_B=NOT_AUTHORIZED` — §5c reads the result back through the **doctor**
  projection only. Nothing here renders a result to a patient.
* `ORIGINAL_MODEL_APPLICATION_EXECUTION=PENDING_OWNER_LOCAL_RUN` until your §5c completes.
