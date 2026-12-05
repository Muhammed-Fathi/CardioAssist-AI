# D4-G — owner-local PowerShell runbook (copy/paste)

One pass, top to bottom, in **Windows PowerShell 5.1** or PowerShell 7. Every block is
copyable as-is. Run each block in **one single window**, in order — the variables below are
deliberately re-derived inside each block, so do not rely on anything surviving between
windows and do not split a block across two terminals.

**What this does and does not do.** It verifies the D4 educational chain locally with the
**original model artifact and synthetic inputs only**. It does **not** authorize clinical
use, production serving, operational A2 acceptance, or publication of any result to a
patient. `MERGE=HOLD` stays in force. Your model bundle and producer key never leave your
machine, are never printed, and are never asked for by anyone else.

**Two rules that make this run honest.** First, this runbook never switches, resets or
writes inside either of your two existing checkouts — it creates one new checkout and works
only there. Second, it never creates key material: it reads the producer key you already
have and refuses if that key is missing.

---

## 0. The reviewed revision (supplied by Central — do not invent it)

This runbook must not contain its own commit's SHA, so the reviewed revision is an **input**.
Paste the two values Central gives you in the D4-R2 review message, replacing both
`<REVIEWED_COMMIT>` and `<REVIEWED_TREE>` in **this one block only**. Everything after this
block reads them from `$Head` / `$HeadTree`.

```powershell
$Head     = "<REVIEWED_COMMIT>"     # <<< EDIT: 40-char commit Central reviewed
$HeadTree = "<REVIEWED_TREE>"       # <<< EDIT: 40-char tree  Central reviewed
if ($Head -notmatch '^[0-9a-f]{40}$' -or $HeadTree -notmatch '^[0-9a-f]{40}$') {
    throw "Refusing: paste the exact 40-character reviewed commit and tree."
}
$Remote   = "origin"
$Branch   = "arena/4cda2423-cardioassist-ai"
```

Everything else on this page is fixed and must not be edited:

```powershell
$Shell       = "E:\CardioAssist-Term1-Shell"                                   # the software shell (untouched)
$ArtifactRoot= "E:\CardioAssist_AI_GitHub_Starter\data\experiments"            # artifact root (read-only)
$BundleName  = "cai_real_cleveland_d047_20261027T070610Z_deffa577"
$Py          = "E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe"          # pinned ML runtime
$KeyPath     = Join-Path $env:LOCALAPPDATA "CardioAssistAI\local_bundle_hmac_v1.key"

$Integration = "E:\CAI-A2-D4R2-Integration"     # NEW checkout (created by §2)
$Pass        = "E:\CAI-A2-D4R2-Pass-01"         # NEW disposable DB + private docs (§2)

Write-Host "reviewed commit: $Head"
Write-Host "reviewed tree  : $HeadTree"
if (-not (Test-Path $Shell))        { throw "Refusing: shell not found at $Shell" }
if (-not (Test-Path $ArtifactRoot)) { throw "Refusing: artifact root not found at $ArtifactRoot" }
if (-not (Test-Path $Py))           { throw "Refusing: pinned runtime not found at $Py" }
if (-not (Test-Path $KeyPath))      { throw "Refusing: no producer key at $KeyPath. This runbook never creates one. Stop and report." }
if (Test-Path $Integration)         { throw "Refusing: $Integration exists. Pick a new folder; this runbook never reuses one." }
if (Test-Path $Pass)                { throw "Refusing: $Pass exists. Pick a new folder; this runbook never reuses evidence." }
Write-Host "preflight OK: shell, artifact root, runtime, producer key present; new folders free"
```

**Expect** `preflight OK` and the reviewed commit/tree echoed back. If anything else
throws, **stop** — do not create a key, do not delete a folder, do not switch a checkout.
Report the exact message.

---

## 1. Two dependency environments (check what is actually installed)

The pinned runtime owns the ML stack. The application process needs its **own** backend
dependencies. They are separate; do not assume one has the other. Here you only *measure*
what is installed, and you never install anything into the pinned runtime.

```powershell
& $Py -c "import sys, numpy, scipy, sklearn, joblib; print('ML runtime ', sys.version.split()[0], '| numpy', numpy.__version__, '| scipy', scipy.__version__, '| sklearn', sklearn.__version__, '| joblib', joblib.__version__)"

& $Py -m pip list 2>$null | Select-String -Pattern '^(fastapi|uvicorn|sqlalchemy|alembic|httpx|pytest|pydantic)\b'
```

**Expect** the ML line, and the second command to list `fastapi`, `uvicorn`,
`sqlalchemy`, `alembic`, `httpx`, `pytest` and `pydantic` with versions. Interpretation:

* **All seven present** → one runtime serves both roles. Use `$Py` everywhere below.
* **The backend set missing** → those packages belong to the software shell's own
  environment. Use **that** interpreter for the application-side blocks (§3, §4 and the
  submission step of §5c) and `$Py` for the worker and for anything that deserializes the
  model. Record which interpreter you used for each block in §7.

Do not `pip install` into `E:\CAI-A2-Standalone-Runtime-4d8710b54e78`; it is pinned evidence.

---

## 2. New checkout, new disposable database, private document root

Nothing here touches `$Shell` or the artifact folder. You clone the **authenticated remote**
and detach at the reviewed revision.

```powershell
if (Test-Path $Integration) { throw "Refusing: $Integration already exists." }
git clone --no-checkout --branch $Branch --single-branch https://github.com/Muhammed-Fathi/CardioAssist-AI.git $Integration
if ($LASTEXITCODE -ne 0) { throw "clone failed (exit $LASTEXITCODE)" }

Push-Location $Integration
git fetch --depth 1 $Remote $Head
if ($LASTEXITCODE -ne 0) { throw "fetch of the reviewed commit failed (exit $LASTEXITCODE)" }
git checkout --detach $Head
if ($LASTEXITCODE -ne 0) { throw "detach at the reviewed commit failed (exit $LASTEXITCODE)" }

$actual = (git rev-parse HEAD).Trim()
$tree   = (git rev-parse "HEAD^{tree}").Trim()
$dirty  = (git status --porcelain --untracked-files=normal)
Write-Host "integration head: $actual"
Write-Host "integration tree: $tree"
Pop-Location

if ($actual -ne $Head)     { throw "wrong commit: $actual (expected $Head)" }
if ($tree   -ne $HeadTree) { throw "wrong tree: $tree (expected $HeadTree)" }
if ($dirty)                { throw "integration checkout is dirty. Stop; do not run on a dirty tree." }
Write-Host "checkout OK: detached at the reviewed commit/tree, clean"
```

**Expect** `checkout OK`. The activation in §5 binds **this exact commit and tree** and
refuses any other; a dirty tree cannot be activated at all. If you already keep a second
worktree you would rather use, `git worktree add --detach <path> <reviewed commit>` from
`$Shell` is equivalent — but **never** switch either existing checkout, and never reuse one.

Now the unique disposable database and its private document root:

```powershell
Push-Location $Integration
$env:CAI_DB   = Join-Path $Pass "d4r2.sqlite3"
$env:CAI_DOCS = Join-Path $Pass "docs-private"
if (Test-Path $env:CAI_DB) { throw "Refusing: database already exists: $($env:CAI_DB)" }

& $Py -c @"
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
        mod.upgrade()                   # grant table + conditional guard, by hand
finally:
    eng.dispose()

docs = pathlib.Path(os.environ['CAI_DOCS'])
docs.mkdir(parents=True, exist_ok=False)
print('database :', db)
print('docs root:', docs)
print('candidate delta applied to the DISPOSABLE database only')
"@
if ($LASTEXITCODE -ne 0) { throw "database setup failed (exit $LASTEXITCODE)" }
Pop-Location
```

**Expect** `candidate delta applied to the DISPOSABLE database only`.

That database is now at the **prepared A3 actual-integration stage**. Since D4-R2 the
application **refuses it by default**: the stage is a bounded local procedure, selected
explicitly, never an ordinary production deployment. Prove both halves before you authorize
anything:

```powershell
Push-Location $Integration
& $Py -c @"
import sys; sys.path.insert(0, '.')
import os
from backend.app.storage.database import Database
url = 'sqlite:///' + os.environ['CAI_DB'].replace('\\', '/')

db = Database(url)
try:
    db.verify_schema()                      # ordinary default: must refuse
    raise SystemExit('FAIL: the ordinary default accepted a prepared database')
except RuntimeError as exc:
    if 'prepared A3 actual-integration stage' not in str(exc):
        raise SystemExit('FAIL: unexpected refusal: ' + str(exc)[:200])
    print('default refusal  : OK (prepared stage is not a production deployment)')
finally:
    db.dispose()

db = Database(url)
try:
    db.verify_schema(allow_prepared_stage=True)   # explicit selection: must accept
    print('explicit select  : OK (bounded local procedure)')
finally:
    db.dispose()
"@
if ($LASTEXITCODE -ne 0) { throw "stage selection check failed (exit $LASTEXITCODE)" }
Pop-Location
```

**Expect both** `default refusal  : OK` and `explicit select  : OK`.

---

## 3. Default application smoke (still fail-closed, untouched)

This runs against the **shell's own** demo environment, not the pass above. It proves the
ordinary application is unchanged by this work. Start it from `$Shell`; `setup_demo.py`
creates its own demo secrets in its own directory. **Never reset existing data**: if a demo
environment already exists, leave it and use a new folder for this smoke.

```powershell
# terminal A  (a SECOND window only for this section; close it before §5)
Push-Location $Shell
& $Py delivery\term1-shell\scripts\run_demo_backend.py

# terminal B
Push-Location $Shell
& $Py delivery\term1-shell\scripts\http_smoke_test.py
```

**Expect** `PASS 33 / BLOCKED 0 / exit 0`, and `GET /v1/me/documents` **200** (not 500, not
503). `POST /v1/assessments` still answers `INFERENCE_UNAVAILABLE` and produces no result —
that is the barrier working.

```powershell
Push-Location $Shell
& $Py delivery\term1-shell\scripts\http_smoke_test.py 2>&1 | Tee-Object -FilePath (Join-Path $Pass "d4-smoke.txt")
Select-String -Path (Join-Path $Pass "d4-smoke.txt") -Pattern "PASS|BLOCKED"
Pop-Location
```

---

## 4. Revision transition (§4a ONLY if you already activated the previous revision)

**Read this first if you already completed the D4-R2 activation.** Your existing database
holds an `ACTIVE` activation with a `GRANTED` publication grant, and that grant binds the
**previous** reviewed commit/tree. It must not be silently reused, and it must not be edited
to authorize this revision — a grant is a statement about one exact revision.

Two facts, both verified against the actual tooling:

* `apply_activation` sets the grant to `GRANTED` **once** for a revision. After any
  revocation the row is `REVOKED`, and a second `apply_activation` refuses with
  `activation_already_applied`. There is **no** in-place re-activation, and this correction
  adds none (that would be new authorization infrastructure).
* Therefore, transitioning revisions legitimately means: **revoke**, **preserve**, then
  perform the activation on a **new** disposable database. Nothing is rebuilt, nothing is
  retrained, and no completed check is repeated.

```powershell
# 4a. Revoke the previous grant (this is the correct, auditable end of THAT pass).
#     Run this with the PREVIOUS pass's variables, from the checkout that pass used.
Push-Location $Integration            # the checkout the previous activation was minted in
$env:CAI_DB_OLD = "E:\CAI-A2-D4R2-Pass-01\d4r2.sqlite3"   # <<< EDIT: the PREVIOUS pass DB

& $Py -c @"
import os, pathlib, sys
sys.path.insert(0, '.')
from backend.app.storage.database import Database
from backend.app.term1.tx import write_transaction
from term1_ai_worker import d4r1_educational_activation as act

db_path = pathlib.Path(os.environ['CAI_DB_OLD'])
if not db_path.exists():
    raise SystemExit('refusing: previous database not found at ' + str(db_path))
database = Database('sqlite:///' + db_path.as_posix())
try:
    with write_transaction(database) as session:
        record = act.revoke_activation(
            session,
            audit_path=db_path.parent / 'docs-private' / 'activation-audit.jsonl')
    print('revoked:', record['event'], 'epoch', record['revocation_epoch'])
finally:
    database.dispose()
"@
if ($LASTEXITCODE -ne 0) { throw "revocation failed (exit $LASTEXITCODE)" }
Pop-Location
```

**Expect** `revoked: EDUCATIONAL_ACTIVATION_REVOKED epoch 2`.

Preserve that pass's evidence **in place** — copy the whole folder, never overwrite it:

```powershell
$EvidenceOld = "E:\CAI-A2-D4R2-Pass-01-evidence"
if (Test-Path $EvidenceOld) { throw "Refusing: $EvidenceOld exists. Pick a new name; never overwrite evidence." }
Copy-Item -Recurse -Path "E:\CAI-A2-D4R2-Pass-01" -Destination $EvidenceOld
Write-Host "previous pass preserved at $EvidenceOld"
```

Then continue with §0–§3 and §4b below, using a **new** `$Pass` (for example
`E:\CAI-A2-D4R3-Pass-01`) and a **new** `$Integration`. You do **not** re-run the dependency
checks (§1), you do not rebuild either runtime, and you do **not** re-apply migrations to the
old database.

### Why not just point the old database at the new revision?

Because that is exactly the silent reuse this procedure forbids. The old grant's
`grant_sha256` is recomputed from `(reviewed_commit, reviewed_tree, deployment, epoch)` and
the revision-bound gate compares it field by field, so a database whose grant names the
previous revision would be **refused** by the admission gate — loudly, before any artifact
byte. Refusing is correct; hand-editing the row to match is not, and this runbook never does
it.

---

## 4b. The owner activation (writes the two rows, by the owner tool)

Run **§4–§5c in this one window**, from `$Integration`. The activation binds the actual
reviewed commit and tree, the actual local deployment identity, and the exact approved model
identity. There is no `_activate` helper: this is the owner tool, and it refuses a dirty tree,
a moved revision, a wrong deployment, a pre-existing grant, and any widened scope.

```powershell
Push-Location $Integration
$env:CAI_DB   = Join-Path $Pass "d4r2.sqlite3"
$env:CAI_DOCS = Join-Path $Pass "docs-private"
$env:CAI_RUNNING_COMMIT_SHA = $Head
$env:CAI_RUNNING_TREE_SHA   = $HeadTree

& $Py -c @"
import json, os, pathlib, sys
sys.path.insert(0, '.')
from backend.app.storage.database import Database
from backend.app.term1.tx import write_transaction
from term1_ai_worker import d4r1_educational_activation as act

db_path = pathlib.Path(os.environ['CAI_DB'])
url = 'sqlite:///' + db_path.as_posix()

reviewed_commit = os.environ['CAI_RUNNING_COMMIT_SHA']
reviewed_tree   = os.environ['CAI_RUNNING_TREE_SHA']

# The deployment identity comes from the reviewed resolver (machine identity based),
# NOT from a value pasted between windows and NOT from a local re-derivation.
deployment = act.resolve_deployment_id()

database = Database(url)
try:
    decision = act.plan_activation(repo_root=pathlib.Path('.').resolve(),
                                   deployment_id=deployment)
    if decision.reviewed_commit_sha != reviewed_commit:
        raise SystemExit('refusing: checkout is not the reviewed commit')
    if decision.reviewed_tree_sha != reviewed_tree:
        raise SystemExit('refusing: checkout is not the reviewed tree')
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
"@
if ($LASTEXITCODE -ne 0) { throw "activation failed (exit $LASTEXITCODE)" }
Pop-Location
```

**Expect** the decision echo, then `activation:` with `event` `ACTIVATED`, the reviewed
commit/tree, and a `grant_id`/`grant_sha256`. Record all five values for §7. The deployment
identity is recomputed the same way in §5, so you never have to copy it — but do record it.

---

## 5. The owner artifact: authenticate, admit, then ONE genuine assessment

### 5a. Read and verify the producer key (never create it)

```powershell
Push-Location $Integration
$env:CAI_DOCS = Join-Path $Pass "docs-private"
$env:CAI_KEY   = $KeyPath
$env:CAI_BUNDLE= Join-Path $ArtifactRoot $BundleName

& $Py -c @"
import os, pathlib, sys, hashlib
sys.path.insert(0, '.')
from ai.packaging import read_existing_local_signing_key, default_local_signing_key_path

expected = pathlib.Path(os.environ['CAI_KEY'])
default  = default_local_signing_key_path()
if pathlib.Path(default) != expected:
    raise SystemExit('refusing: unusual key location ' + str(default))

key = read_existing_local_signing_key()      # READ + VERIFY ONLY. Never creates.
raw = expected.read_bytes()
print('key path  :', expected)
print('key length:', len(raw), 'bytes')
print('key id    :', hashlib.sha256(key).hexdigest()[:16])
print('READ-ONLY: this step can neither create nor replace the key')
"@
if ($LASTEXITCODE -ne 0) { throw "producer key verification failed (exit $LASTEXITCODE). Do NOT create a key; report this." }
Pop-Location
```

**Expect** the path, `32 bytes`, and a `key id`. If this refuses with `signing_key_missing`
or any custody error, **stop**: do not create, copy or regenerate a key, and do not edit an
expectation to match something else. Report the exact message.

### 5b. The admission document, pinned to the reviewed revision

The document is signed with your existing key and names the reviewed commit/tree and the
deployment identity.

```powershell
Push-Location $Integration
$env:CAI_DB    = Join-Path $Pass "d4r2.sqlite3"
$env:CAI_DOCS  = Join-Path $Pass "docs-private"
$env:CAI_RUNNING_COMMIT_SHA = $Head
$env:CAI_RUNNING_TREE_SHA   = $HeadTree

& $Py -c @"
import json, os, pathlib, sys
sys.path.insert(0, '.')
from ai.packaging import read_existing_local_signing_key
from term1_ai_worker import d4r1_educational_activation as act
from term1_ai_worker import d4r1_educational_admission as admission

signing_key = read_existing_local_signing_key()
docs     = pathlib.Path(os.environ['CAI_DOCS'])
deployment = act.resolve_deployment_id()

document = admission.build_admission_document(
    signing_key=signing_key,
    reviewed_execution_commit_sha=os.environ['CAI_RUNNING_COMMIT_SHA'],
    reviewed_execution_tree_sha=os.environ['CAI_RUNNING_TREE_SHA'],
    deployment_id=deployment,
)
target = docs / 'educational_admission.json'
# Write through the EXISTING private-file primitive: exclusive create, 0600 /
# verified NTFS D:PAI user-only DACL, and a verification that fails closed.
# load_admission() re-verifies this protection before it reads a byte, so a
# world-readable authority document can never be loaded.
from ai.filesystem_security import write_new_private_file
write_new_private_file(
    target,
    (json.dumps(document, indent=2, sort_keys=True) + '\n').encode('utf-8'))
if target.exists() is False:
    raise SystemExit('refusing: the admission document was not written')
print('admission document:', target)
print()
print('approved identity this document pins (ratified target, NOT derived from your bundle):')
for key in ('bundle_dir_name', 'manifest_sha256', 'source_sha256', 'model_id',
            'model_version', 'protocol_id', 'execution_profile'):
    print('  %-22s %s' % (key, admission.APPROVED_EDUCATIONAL_ARTIFACT[key]))
print()
print('Your bundle must match those pins exactly. If a digest differs, STOP: do not')
print('edit the expectation and do not create a replacement key. Report it.')
"@
if ($LASTEXITCODE -ne 0) { throw "admission document failed (exit $LASTEXITCODE)" }
Pop-Location
```

**Expected approved pins:**

```text
bundle                 cai_real_cleveland_d047_20261027T070610Z_deffa577
manifest               089f931be27be67606b9d2622beea54208976f1743a70909029619f50a6e5d4a
source                 a74b7efa387bc9d108d7d0115d831fe9b414b29ae7124f331b622b4efa0427c8
model                  cai_real_da-a2_da_a2_resting_v1 v0.2.0
family                 l2_logistic_regression   profile CLEVELAND_D047_FROZEN_V1
panel                  da_a2_resting_v1   contract c18ad4cd2cf08f6fefb2e340573760da7000bc1d8eb4ad38783b873c018e57b8
```

### 5c. Admit the artifact for real — revision-bound, bytes-bound

Authorization is checked **first** (the durable, revision-bound gate, mandatory since
D4-R2), then the artifact is authenticated, then the *captured* bytes — not a reopened path —
are what get consumed.

```powershell
Push-Location $Integration
$env:CAI_DB     = Join-Path $Pass "d4r2.sqlite3"
$env:CAI_DOCS   = Join-Path $Pass "docs-private"
$env:CAI_BUNDLE = Join-Path $ArtifactRoot $BundleName
$env:CAI_RUNNING_COMMIT_SHA = $Head
$env:CAI_RUNNING_TREE_SHA   = $HeadTree

& $Py -c @"
import os, pathlib, sys
sys.path.insert(0, '.')
from ai.packaging import read_existing_local_signing_key
from backend.app.storage.database import Database
from term1_ai_worker import d4r1_educational_activation as act
from term1_ai_worker import d4r1_educational_admission as admission

signing_key = read_existing_local_signing_key()
bundle  = pathlib.Path(os.environ['CAI_BUNDLE'])
docs    = pathlib.Path(os.environ['CAI_DOCS'])
db_path = pathlib.Path(os.environ['CAI_DB'])
url = 'sqlite:///' + db_path.as_posix()
deployment = act.resolve_deployment_id()

scope = admission.load_admission(
    docs / 'educational_admission.json', signing_key=signing_key,
    operator_confirmation=admission.ADMISSION_CONFIRMATION,
    expected_commit_sha=os.environ['CAI_RUNNING_COMMIT_SHA'],
    expected_tree_sha=os.environ['CAI_RUNNING_TREE_SHA'],
)

database = Database(url)
try:
    gate = act.ActivationGate(
        database=database, deployment_id=deployment,
        reviewed_commit_sha=os.environ['CAI_RUNNING_COMMIT_SHA'],
        reviewed_tree_sha=os.environ['CAI_RUNNING_TREE_SHA'],
    )
    admitted = admission.admit_educational_artifact(
        bundle_dir=bundle, trusted_local_root=bundle.parent,
        signing_key=signing_key, admission=scope, activation=gate)
finally:
    database.dispose()

ident = dict(admitted.authenticated_identity)
print('ADMITTED for one local educational execution')
for key in ('bundle_dir_name', 'manifest_sha256', 'source_sha256', 'model_id',
            'model_version', 'protocol_id', 'execution_profile'):
    print('  %-22s %s' % (key, ident[key]))
print('  sibling digests       %d (authenticated bytes == consumed bytes)' % len(admitted.sibling_sha256s))
print()
print('The GENUINE execution has NOT run yet. Section 5d runs it through the')
print('application, in the isolated worker, on a synthetic record.')
"@
if ($LASTEXITCODE -ne 0) { throw "artifact admission failed (exit $LASTEXITCODE)" }
Pop-Location
```

Acceptance for §5b–§5c — **all** must hold:

| # | Check | Expected |
| --- | --- | --- |
| 5c.1 | producer key | read + verified, `32 bytes`, **never created** |
| 5c.2 | admission document | signature verified; commit/tree are the reviewed ones |
| 5c.3 | identity pins | all seven match the printed approved values exactly |
| 5c.4 | governance | `RESEARCH_ONLY`, `clinical_use_authorized False` |
| 5c.5 | authorization first | the gate is revision-bound; no bytes are read without it |
| 5c.6 | sibling digests | six authenticated digests bound to the consumed bytes |
| 5c.7 | no execution yet | §5c prints no score at all |

### 5d. ONE genuine synthetic assessment, submitted THROUGH the application

Generate the IPC secret with a cryptographic RNG, and hand it to the worker **in this same
window** — the worker writes it to a private file that no other window has to know about:

```powershell
Push-Location $Integration
$env:CAI_DB     = Join-Path $Pass "d4r2.sqlite3"
$env:CAI_DOCS   = Join-Path $Pass "docs-private"
$env:CAI_BUNDLE = Join-Path $ArtifactRoot $BundleName
$env:CAI_RUNNING_COMMIT_SHA = $Head
$env:CAI_RUNNING_TREE_SHA   = $HeadTree

& $Py -c @"
import os, pathlib, secrets, sys
sys.path.insert(0, '.')
from ai.packaging import read_existing_local_signing_key
from backend.app.storage.database import Database
from backend.app.term1.timeutil import Clock
from term1_ai_worker import d4r1_educational_worker as worker

token_file = pathlib.Path(os.environ['CAI_DOCS']) / 'worker-token.txt'
token = secrets.token_hex(32)                       # CSPRNG, 256 bits
token_file.write_text(token, encoding='utf-8')
print('wrote the IPC secret to', token_file, '(never printed)')

context = worker.admitted_context(
    database=Database('sqlite:///' + pathlib.Path(os.environ['CAI_DB']).as_posix()),
    clock=Clock(),
    admission_path=pathlib.Path(os.environ['CAI_DOCS']) / 'educational_admission.json',
    signing_key=read_existing_local_signing_key(),
    bundle_dir=pathlib.Path(os.environ['CAI_BUNDLE']),
    trusted_local_root=pathlib.Path(os.environ['CAI_BUNDLE']).parent,
    deployment_id=None,
    repo_root=pathlib.Path('.').resolve(),
)
print('revision:', context['running_revision'])
"@
if ($LASTEXITCODE -ne 0) { throw "worker context failed (exit $LASTEXITCODE)" }
Pop-Location
```

`deployment_id=None` above is **not** a way to skip the deployment pin: the worker derives it
from the resolved database path (the same derivation as §4) and cross-checks it against the
signed admission and the durable activation row. If those three disagree, it refuses here,
before any artifact byte is touched.

Then submit. This uses the **real routes only**, in the documented order:
`POST /v1/admin/doctors` → temporary-password login → `POST /v1/me/password` →
`POST /v1/doctor/verified-visits` → `POST /v1/doctor/verified-visits/{id}/invitations` →
`POST /v1/patients/register` → patient login → `PATCH /v1/me/health-profile` →
`POST /v1/assessments` with an `Idempotency-Key`. Nothing here writes an assessment,
snapshot, attempt or result row directly.

```powershell
Push-Location $Integration
$env:CAI_DB   = Join-Path $Pass "d4r2.sqlite3"
$env:CAI_DOCS = Join-Path $Pass "docs-private"
$env:CAI_ADMIN_EMAIL    = "demo.admin@cardioassist.local"
$env:CAI_ADMIN_PASSWORD = "demo admin password 001"

& $Py -c @"
import os, sys
sys.path.insert(0, '.')
import secrets
from backend.app.storage.database import Database
from backend.app.term1.accounts import bootstrap_administrator
from backend.app.term1.settings import load_settings
from backend.app.term1.timeutil import Clock
from backend.app.term1.tx import write_transaction
url = 'sqlite:///' + os.environ['CAI_DB'].replace('\\', '/')
settings = load_settings()
boot = settings.admin_bootstrap_secret.decode('ascii')
db = Database(url)
try:
    with write_transaction(db) as session:
        bootstrap_administrator(
            session, clock=Clock(), settings=settings,
            bootstrap_secret=boot,
            email=os.environ['CAI_ADMIN_EMAIL'],
            password=os.environ['CAI_ADMIN_PASSWORD'])
finally:
    db.dispose()
print('disposable demo administrator bootstrapped')
"@
if ($LASTEXITCODE -ne 0) { throw "administrator bootstrap failed (exit $LASTEXITCODE)" }
Pop-Location
```

Now start the application against the disposable database, **selecting the prepared stage
explicitly**, with the worker configured from the private token file:

```powershell
Push-Location $Integration
$env:CAI_DB   = Join-Path $Pass "d4r2.sqlite3"
$env:CAI_DOCS = Join-Path $Pass "docs-private"
$env:CARDIOASSIST_EDUCATIONAL_WORKER_URL   = "http://127.0.0.1:8765"
$env:CARDIOASSIST_EDUCATIONAL_WORKER_TOKEN = (Get-Content (Join-Path $env:CAI_DOCS "worker-token.txt") -Raw).Trim()

& $Py -c @"
import json, os, pathlib, secrets, sys, time
sys.path.insert(0, '.')
from fastapi.testclient import TestClient
from backend.app.main import create_app

url = 'sqlite:///' + os.environ['CAI_DB'].replace('\\', '/')
# allow_prepared_integration_stage=True is the BOUNDED LOCAL SELECTION. The ordinary
# default refuses this database (proved in section 2).
app = create_app(
    database_url=url,
    term1_clock=lambda: 1000.0,
    allow_prepared_integration_stage=True,
)
client = TestClient(app, raise_server_exceptions=False)
suffix = secrets.token_hex(4)
def auth(t): return {'Authorization': 'Bearer ' + t}
def fail(step, r):
    raise SystemExit('%s failed: HTTP %s %s' % (step, r.status_code, r.text[:300]))

# --- 1. provision a demo doctor (admin route) and clear the temporary password ---
r = client.post('/v1/auth/login', json={'email': os.environ['CAI_ADMIN_EMAIL'],
                                       'password': os.environ['CAI_ADMIN_PASSWORD']})
if r.status_code != 200: fail('admin login', r)
admin_token = r.json()['session_token']
doctor_email = 'demo.doctor.d4r2.%s@cardioassist.local' % suffix
r = client.post('/v1/admin/doctors', headers={**auth(admin_token),
               'Idempotency-Key': 'doctor-%s' % suffix},
               json={'email': doctor_email, 'display_name': 'D4R2 Doctor %s' % suffix,
                     'temp_password_policy': 'one_time_secret'})
if r.status_code != 201: fail('admin doctors', r)
temp_secret = r.json().get('temp_secret') or r.json().get('temporary_password')
r = client.post('/v1/auth/login', json={'email': doctor_email, 'password': temp_secret})
if r.status_code != 200: fail('doctor temp login', r)
temp_token = r.json()['session_token']
doctor_password = 'd4r2 doctor password %s' % suffix
r = client.post('/v1/me/password', headers=auth(temp_token),
                json={'current_password': temp_secret, 'new_password': doctor_password})
if r.status_code != 200: fail('doctor password change', r)
r = client.post('/v1/auth/login', json={'email': doctor_email, 'password': doctor_password})
if r.status_code != 200: fail('doctor login', r)
doctor_token = r.json()['session_token']

# --- 2. verified visit + single-use invitation ---
subject = 'DEMO-ID-%s' % secrets.token_hex(3).upper()
r = client.post('/v1/doctor/verified-visits', headers={**auth(doctor_token),
               'Idempotency-Key': 'visit-%s' % suffix},
               json={'visit_ref': 'VISIT-%s' % suffix, 'subject_identifier': subject,
                     'asserted_visit_at': '2026-11-25T10:00:00Z',
                     'attestation_code': 'PRIOR_IN_PERSON_VISIT_DEMO'})
if r.status_code != 201: fail('verified visit', r)
visit_id = r.json()['visit_id']
r = client.post('/v1/doctor/verified-visits/%s/invitations' % visit_id,
                headers={**auth(doctor_token), 'Idempotency-Key': 'invite-%s' % suffix},
                json={'subject_identifier': subject})
if r.status_code != 201: fail('invitation', r)
access_code = r.json()['access_code']

# --- 3. register + sign in the patient ---
patient_email = 'demo.patient.d4r2.%s@cardioassist.local' % suffix
patient_password = 'd4r2 patient password %s' % suffix
r = client.post('/v1/patients/register', headers={'Idempotency-Key': 'register-%s' % suffix},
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
                'Idempotency-Key': 'profile-%s' % suffix},
                json={'contract_version': 'v1', 'panel_id': 'da_a2_resting_v1',
                      'panel_version': '1.0.0', 'inputs': panel_inputs,
                      'units': panel_units, 'missing_reasons': {}})
if r.status_code != 200: fail('health profile', r)
profile_id = r.json()['health_profile_id']
print('profile   :', profile_id, r.json().get('status'))

# --- 5. ONE assessment, through the documented API ---
r = client.post('/v1/assessments', headers={**auth(patient_token),
               'Idempotency-Key': 'assessment-%s' % suffix},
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
    r = client.get('/v1/assessments/%s' % assessment_id, headers=auth(patient_token))
    body = r.json() if r.status_code == 200 else {}
    if body.get('status') not in ('INFERENCE_RUNNING', 'INPUT_VALIDATED'):
        break
    time.sleep(1)
print('status    :', body.get('status'), '| reason:', body.get('reason_code'))
print('review    :', body.get('review_state'))
print('research_output:', json.dumps(body.get('research_output'), indent=2)[:900])
pathlib.Path(os.environ['CAI_DOCS'], 'd4r2-assessment.json').write_text(
    json.dumps(body, indent=2, sort_keys=True), encoding='utf-8')
print('wrote d4r2-assessment.json into the private document root')
"@
if ($LASTEXITCODE -ne 0) { throw "application submission failed (exit $LASTEXITCODE)" }
Pop-Location
```

**D4-R4 — worker ORM registration (read this before §5d).** The worker is a separate
process and does **not** import the FastAPI application, so it never inherits the
application's registered SQLAlchemy metadata. Before D4-R4 it registered 25 tables instead
of 35: `assessment_review` was missing, which left two unresolvable foreign keys on the
`assessment` mapping. The completion transaction writes `inference_result` and mutates
`assessment` in one flush, and SQLAlchemy resolves those foreign keys when it sorts tables
for that flush — so the transaction died with `NoReferencedTableError` *before any refusal
gate ran*. The worker's IPC error boundary then correctly collapsed it into one generic
`actual_inference_not_available`, which is exactly what the D4-R3-R1 pass reported.

Run this read-only check in the worker's own interpreter; it must report `35` and `True`
before you submit anything:

```powershell
Push-Location $Integration
& $Py -c @"
import sys
sys.path.insert(0, '.')
from term1_ai_worker import d4r1_educational_worker as w   # the worker's own closure
from backend.app.storage.models import Base
print('REGISTERED_TABLES=', len(Base.metadata.tables))
print('ASSESSMENT_REVIEW_REGISTERED=', 'assessment_review' in Base.metadata.tables)
print('APP_MAIN_IMPORTED=', 'backend.app.main' in sys.modules)
"@
if ($LASTEXITCODE -ne 0) { throw "worker ORM check failed (exit $LASTEXITCODE)" }
Pop-Location
```

Expected: `REGISTERED_TABLES= 35`, `ASSESSMENT_REVIEW_REGISTERED= True`,
`APP_MAIN_IMPORTED= False`. Anything else is a blocker — paste it in §7, do not submit.

Acceptance for §5d — **all** must hold:

| # | Check | Expected |
| --- | --- | --- |
| 5d.0 | worker ORM | `35` tables, `assessment_review` registered, app never imported |
| 5d.1 | worker startup | `admitted_context` succeeded; `revision:` echoes the reviewed commit/tree |
| 5d.2 | IPC secret | written with a CSPRNG, never printed, never pasted between windows |
| 5d.3 | submission | `assessment: 201` |
| 5d.4 | landing | `status: PENDING_REVIEW`, `reason_code: None` |
| 5d.5 | review state | `NOT_REVIEWED` — PENDING_REVIEW is **not** a review |
| 5d.6 | research output | scores present, `RESEARCH_ONLY`, `clinical_use_authorized false` |
| 5d.7 | provenance | the result carries its own execution identity, not a fixture |
| 5d.8 | re-submission | a second assessment ends `INFERENCE_UNAVAILABLE` (single execution) |
| 5d.9 | worker NOT started | still `201`, then `INFERENCE_UNAVAILABLE` — never a `500` |

**A genuinely computed score is admissible even if it numerically equals a historical
score.** Freshness here is provenance, not numerical inequality: the result row is bound to
the snapshot digest, the fence token and the execution identity of *this* run.

If the assessment ends `INFERENCE_UNAVAILABLE`, that is an honest refusal, not a pass: no
result row is written, and the `reason_code` says why. Paste that code in §7 rather than
retrying with something changed.

**D4-R4 owner transition — after the candidate is verified.** Your D4-R3-R1 pass at
`E:\CAI-A2-D4R3R1-Integration` / `E:\CAI-A2-D4R3R1-Pass-01` is **evidence, not a
workspace**: leave the failed assessment `5169ed83-883f-41a9-90df-02a31e964361`, its
attempt `9478bbbc-4f4c-45c1-a4b4-a1b1ee44df95`, the activation/audit rows and the worker
log exactly as they are. Do not delete, reset, replay or repair them by hand.

The minimal legitimate move is §4a again, with the D4-R3-R1 pass as the "previous" one:

1. **revoke** the D4-R3-R1 grant from that pass's own checkout (auditable end of that
   pass) — §4a;
2. **copy** `E:\CAI-A2-D4R3R1-Pass-01` to a new evidence folder and never write to the
   original again;
3. **new disposable database** for this revision, then §2 → §4b → §5 with the new `$Head`;
4. keep **both** installed virtual environments and the original producer key untouched —
   the key is not regenerated, and the bundle is not rebuilt.

The previous grant binds the previous revision and is deliberately unusable here.

Finally, re-run the two affected suites **in the integration checkout** (explicit stage
selection is exercised there, and the ordinary default is asserted too):

```powershell
Push-Location $Integration
& $Py -m pytest tests\experiments\test_term1_d4r1_application_workflow.py -q
if ($LASTEXITCODE -ne 0) { throw "workflow suite failed (exit $LASTEXITCODE)" }
& $Py -m pytest tests\experiments\test_term1_d4_contract_boundary.py -q
if ($LASTEXITCODE -ne 0) { throw "contract suite failed (exit $LASTEXITCODE)" }
Pop-Location
```

**Expect** `28 passed` then `17 passed`. The first suite asserts both halves: the authorized
path end to end, and the default path unchanged (no dispatch, attempt unavailable, zero
result rows) — plus the startup gate itself (head accepted; prepared stage accepted only
when explicitly selected; tampered shapes refused whether or not it is selected).

---

## 6. Roll back everything you just created

This pass created exactly two folders. Remove those, and nothing else. There is no `--reset`,
no shared document root and no re-permissioning anywhere in this runbook.

```powershell
# stop the worker and the application first: Ctrl+C / close the window running §5d.

if (-not (Test-Path $Pass))        { throw "Refusing: $Pass does not exist. Nothing to roll back; check your variables." }
if (-not (Test-Path $Integration)) { throw "Refusing: $Integration does not exist. Check your variables." }

# 1. preserve the evidence BEFORE deleting the disposable database
New-Item -ItemType Directory -Path (Join-Path $Pass "evidence") -ErrorAction SilentlyContinue | Out-Null
Copy-Item (Join-Path $Pass "docs-private\*.json*") (Join-Path $Pass "evidence") -ErrorAction SilentlyContinue
Copy-Item (Join-Path $Pass "docs-private\*.jsonl") (Join-Path $Pass "evidence") -ErrorAction SilentlyContinue
Copy-Item (Join-Path $Pass "docs-private\worker-token.txt") (Join-Path $Pass "evidence") -ErrorAction SilentlyContinue
Get-ChildItem (Join-Path $Pass "evidence")

# 2. delete ONLY the two folders this runbook created
Remove-Item -Recurse -Force $Pass
Remove-Item -Recurse -Force $Integration

# 3. prove the shell and the artifact folder are still untouched
Push-Location $Shell
Write-Host "shell head=$((git rev-parse HEAD).Trim()) dirty=$([bool](git status --porcelain))"
Pop-Location
Write-Host "artifact root still present: $(Test-Path $ArtifactRoot)"
Write-Host "producer key still present : $(Test-Path $KeyPath)"
```

The candidate migration `20261202_11` was only ever applied to the disposable file inside
`$Pass`, which you just deleted. The operative migration head remains `20261202_10`.

**Never delete an existing shared document directory, and never re-permission one.** If §2
failed on the private document root, create a new `$Pass` folder rather than changing the
permissions of a directory that already exists. If an earlier pass already produced
evidence, leave it alone — new folder for a new pass.

---

## 7. What to send back

Paste or attach, in this order:

1. §0 the reviewed commit/tree Central gave you, and the `preflight OK` line.
2. §1 the ML runtime line and which interpreter you used for the application blocks.
3. §2 `integration head` / `integration tree`, and both stage-selection lines
   (`default refusal : OK` and `explicit select : OK`).
4. §2/§3 the `PASS/BLOCKED` counts and the `GET /v1/me/documents` status code.
5. §4 the reviewed commit/tree, `deployment id`, `grant id` and `grant sha256`.
6. §5a the key path, key length and key id (**never the key itself**).
7. §5c the admitted identity lines and the sibling-digest count.
8. §5d the assessment `status`, `reason_code`, review state and the research output block.
9. Any line that did not match the expected value — unresolved is fine, silent is not.

Do **not** paste `.env.demo`, the producer key, `worker-token.txt`, the bundle bytes, or any
real patient data.

---

## 8. What still needs Central before anything else happens

* `MERGE=HOLD` — this runbook does not merge anything.
* The candidate migration `20261202_11` stays **outside** the revision graph until Central
  reviews it, and the prepared stage it creates is reachable only by explicit local
  selection.
* `PRODUCTION_ACTIVATION=NOT_AUTHORIZED`, `FULL_OPERATIONAL_A2=NOT_ACCEPTED`,
  `A3=NOT_AUTHORIZED`, `B=NOT_AUTHORIZED` all remain in force.
* Your §5 run is **owner-local educational evidence**. It is not operational A2
  acceptance, not clinical validation, and not a publication approval.
* `PATIENT_DISPLAY_B=NOT_AUTHORIZED` — §5d reads the result back through the **doctor**
  projection only. Nothing here renders a result to a patient.
* `ORIGINAL_MODEL_APPLICATION_EXECUTION=PENDING_OWNER_LOCAL_RUN` until your §5d completes.
