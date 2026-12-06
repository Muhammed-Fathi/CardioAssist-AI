# Unified release candidate — owner Windows runbook

**Status: NOT EXECUTED IN ARENA.** This procedure has never been run on a Windows
host. Every command below is PowerShell, derived from the previously successful
native D4-R4 approach, and none of it has been executed in this environment. Treat
"the runbook is ready" and "the runbook works" as two different claims, and only
the owner can establish the second.

**Candidate:** branch `arena/4cda2423-cardioassist-ai`. The exact commit and tree
are recorded in `docs/term1/final_assembly/URC_RELEASE_CANDIDATE_HANDOFF.md`;
this document deliberately does not repeat a mutable hash.

**Companion documents.** `docs/term1/d5_c/OWNER_WINDOWS_FINAL_RUNBOOK.md` covers
the backend-only acceptance in far more detail (each OCR probe, each evidence
class). This document is the *unified* procedure: the same backend plus the
connected dashboard, with one decision point per authorization. Where the two
disagree, this one wins because it is newer; where this one is silent, the older
document is authoritative.

---

## 0. What this procedure will and will not establish

It establishes, if it passes:

* the unified candidate starts on a fresh isolated database;
* the backend serves **47 operations over 45 paths**;
* the connected dashboard talks to that backend for real;
* the patient scientific read answers status-only and **validates against the
  pinned IBEE schema**;
* the doctor scientific read withholds without verified evidence;
* review, follow-up, notifications and history work end to end;
* the one-shot educational worker is consumed by exactly one assessment, and a
  fresh worker makes the next one work;
* everything survives a restart.

It does **not** establish, and must never be reported as passed:

* genuine original-model execution (needs the real D-047 artifact and a real run);
* genuine Tesseract raster OCR (needs a rendered page and the native binary);
* authorized Patient Display B with real scientific content (needs both of the
  above plus an operator grant);
* clinical validity of any kind.

`CLINICAL_USE = NOT_AUTHORIZED`. `MERGE = HOLD`.

---

## 1. Read-only discovery — establish what exists before touching it

Do not repair, rebuild, reinstall, re-ACL or retrain anything here. The only goal
is to learn whether the previous environment still exists exactly as accepted.

```powershell
# EDIT THESE to your real paths. They are placeholders, not defaults.
$WorkerVenv   = "C:\cai\venv-worker"
$OcrVenv      = "C:\cai\venv-ocr"
$BackendVenv  = "C:\cai\venv-backend"
$DashVenv     = "C:\cai\venv-dashboard"          # NEW: the dashboard venv
$Tesseract    = "C:\Program Files\Tesseract-OCR"
$BundleRoot   = "C:\cai\artifacts\cai_real_cleveland_d047_20261027T070610Z_deffa577"
$SigningKey   = "C:\cai\private\admission_signing_key.pem"
$EvidenceRoot = "C:\cai\evidence"
$RepoRoot     = "C:\cai\CardioAssist-AI"
$WorkRoot     = "C:\cai\urc"                     # NEW working directory for this run
```

### 1a. The interpreter you already have — discover it, do not assume it

```powershell
# The previous passes used a Python 3.11 interpreter. Find it rather than guessing.
Get-Command py -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source
py -0p                                           # every installed version + path

# Then point $Py at the 3.11 one you intend to use, e.g.:
$Py = "C:\Users\<you>\AppData\Local\Programs\Python\Python311\python.exe"
& $Py --version
& $Py -c "import sys; print(sys.version_info[:2])"
```

If `py -0p` shows no 3.11, stop and record
`PREREQUISITE=PYTHON_3_11_NOT_PRESENT`. Do not upgrade or replace an existing
interpreter to make this procedure work: the accepted runtimes are part of what
you are preserving.

### 1b. The three pre-existing venvs

```powershell
foreach ($venv in @($WorkerVenv, $OcrVenv, $BackendVenv)) {
    Write-Host "== $venv"
    Test-Path "$venv\Scripts\python.exe"
    if (Test-Path "$venv\Scripts\python.exe") {
        & "$venv\Scripts\python.exe" --version
    }
}
```

### 1c. The OCR imaging stack and the native binary

```powershell
& "$OcrVenv\Scripts\python.exe" -m pip list |
    Select-String -Pattern "pdfminer.six|pypdfium2|Pillow|pytesseract"

Test-Path "$Tesseract\tesseract.exe"
if (Test-Path "$Tesseract\tesseract.exe") {
    & "$Tesseract\tesseract.exe" --version
    & "$Tesseract\tesseract.exe" --list-langs
}
```

**This decides which OCR claim you are permitted to make.** Record the answer
verbatim; §6 uses it.

### 1d. The artifact, the key and the evidence tree — presence only

```powershell
Test-Path $BundleRoot
Get-ChildItem $BundleRoot -Recurse -File |
    Measure-Object -Property Length -Sum |
    Select-Object Count, Sum
Test-Path $SigningKey
Test-Path $EvidenceRoot
```

Do not open, parse or hash the artifact's contents beyond what §1e records. It is
signed evidence; reading it is not your job here.

### 1e. Record the whole discovery, so the report is checkable

```powershell
New-Item -ItemType Directory -Force -Path "$WorkRoot\discovery" | Out-Null
& $Py --version                       *> "$WorkRoot\discovery\python.txt"
& $Py -m pip list                     *> "$WorkRoot\discovery\pip-freeze.txt"
Get-ChildItem $EvidenceRoot -Recurse -File |
    Select-Object FullName, Length, LastWriteTime |
    Export-Csv "$WorkRoot\discovery\evidence-listing.csv" -NoTypeInformation
```

### 1f. If a prerequisite is missing

Record it as `NOT_ESTABLISHED` and stop that branch. Do not substitute an
environment, do not re-download the artifact, do not regenerate the key. The
previous passes are the reference; a rebuilt environment measures nothing.

---

## 2. The candidate checkout — exact and fresh

```powershell
cd $RepoRoot
git fetch origin
git rev-parse HEAD
git status --porcelain
```

`git status --porcelain` **must be empty**. The harness refuses a dirty tree with
`working_tree_not_clean`, by design: a run from an uncommitted tree cannot be
reproduced from a commit.

Checking out the **branch** is not enough: a branch moves, so "I tested
arena/4cda2423-cardioassist-ai" does not name a revision. The acceptance record must
name the exact commit and tree, and the checkout must be held to them.

Set the approved pair, from the publication record Central issued:

```powershell
$ApprovedCommit = "<the remote HEAD Central published>"
$ApprovedTree   = "<the tree Central published>"
```

Then check out that **exact commit** and assert it:

```powershell
git fetch origin
git checkout --detach $ApprovedCommit

$ActualCommit = (git rev-parse HEAD).Trim()
$ActualTree   = (git rev-parse ("HEAD" + "^{tree}")).Trim()
if ($ActualCommit -ne $ApprovedCommit) { throw "COMMIT MISMATCH: $ActualCommit" }
if ($ActualTree   -ne $ApprovedTree)   { throw "TREE MISMATCH: $ActualTree" }

$Dirty = git status --porcelain
if ($Dirty) { throw "WORKING TREE NOT CLEAN: $Dirty" }

Write-Host "Verified commit $ActualCommit tree $ActualTree"
```

The three assertions are the point: a detached checkout at the approved commit
cannot silently drift, and the tree check catches a modified checkout whose commit
hash was preserved some other way.

The same identity is then re-verified by the tooling itself, which resolves it with
the identical function the activation decision uses:

```powershell
& "$BackendVenv\Scripts\python.exe" scripts\term1_operate.py verify-identity
```

That command prints `REVIEWED_COMMIT` / `REVIEWED_TREE` and refuses a dirty tree.
Both must equal the values above. Record all of it in the report — this is the
revision identity of what you tested, and it must be a commit, not a branch name.

---

## 3. A brand-new database, never the accepted one

The accepted D4 database is **not touched**: not migrated, not renamed, not opened
for write.

```powershell
New-Item -ItemType Directory -Force -Path "$WorkRoot\archive" | Out-Null
$ExistingDb = "C:\cai\data\d4r4.sqlite3"        # EDIT: the accepted D4 database
Copy-Item $ExistingDb "$WorkRoot\archive\d4r4-$(Get-Date -Format yyyyMMdd).sqlite3"
Get-FileHash "$WorkRoot\archive\d4r4-$(Get-Date -Format yyyyMMdd).sqlite3" `
    -Algorithm SHA256 | Tee-Object "$WorkRoot\archive\d4r4-hash.txt"
```

Reusing the D4 database would silently reuse its activation and grant, which is the
one thing this procedure must not do.

---

## 4. Create the candidate database at the accepted head

```powershell
$NewDb = "$WorkRoot\urc.sqlite3"
$NewDbUrl = "sqlite:///" + ($NewDb -replace '\\','/')

$env:CARDIOASSIST_DATABASE_URL = $NewDbUrl
& "$BackendVenv\Scripts\python.exe" -m alembic upgrade head
```

```powershell
# confirm the head and the table inventory BEFORE the prepared stage
& "$BackendVenv\Scripts\python.exe" -m alembic current
& "$BackendVenv\Scripts\python.exe" -c @"
import sqlite3
c = sqlite3.connect(r'$NewDb')
rows = c.execute("""
    SELECT name FROM sqlite_master WHERE type='table' ORDER BY name
""").fetchall()
print(len(rows), 'tables')
print([r[0] for r in rows if r[0].startswith('a3_')])
"@
```

Before the prepared stage there should be **no** `a3_*` tables. Record that; it is
what makes §5 auditable.

---

## 5. Apply the prepared-stage schema

```powershell
& "$BackendVenv\Scripts\python.exe" -c @"
import importlib.util
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine

path = r'$RepoRoot\backend\migrations\candidates\20261202_11_a3_actual_integration_candidate.py'
spec = importlib.util.spec_from_file_location('urc_delta_11', path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

engine = create_engine(r'$NewDbUrl')
with engine.begin() as connection:
    context = MigrationContext.configure(connection)
    with Operations.context(context):
        module.upgrade()
engine.dispose()
print('prepared stage applied')
"@
```

Re-run the table inventory from §4. You should now see exactly four `a3_*` tables:

```
a3_publication_grant
a3_execution_evidence
a3_ocr_scope_grant
a3_patient_b_grant
```

The tables existing grants **nothing**. Each of §6, §7 and §8 is a separate
decision.

---

## 6. Decision 1 — educational activation (separate explicit confirmation)

**Do not proceed on a default.** This is a distinct go/no-go.

Read this paragraph before answering: activation means an assessment may hand work
to the isolated educational worker, which is a real process doing real work on a
fabricated artifact. It does not authorize clinical use, and it does not make the
output genuine.

```powershell
$Activation = Read-Host "Type ACTIVATE-EDUCATIONAL to enable the educational worker, or press Enter to keep SAFE_SCOPE"
if ($Activation -ne "ACTIVATE-EDUCATIONAL") {
    Write-Host "SAFE_SCOPE retained. The manual path will report INFERENCE_UNAVAILABLE / real_ai_not_authorized."
}
```

If you did **not** type the phrase, skip §6a and §7 and record
`EDUCATIONAL_ACTIVATION=NOT_AUTHORIZED`. That is a complete, honest outcome; the
rest of the procedure still works and still proves the workflow.

### 6a. Only if activated — the durable activation, through the reviewed function

An earlier version of this section set environment variables and stopped there.
That establishes nothing durable: the activation row is what the completion and
every read gate actually check, and no environment variable writes it. The real
mechanism is `apply_activation`, which this command calls unchanged.

**First choose the deployment identity.** It must be a **canonical UUID**. This is
not a style preference: `_activation_pinned_row` accepts the row only when
`deployment_id` parses as a canonical UUID, and the resolver's *default* produces a
descriptive string instead. An operator who accepts the default writes
`state='ACTIVE'` and then finds every read gate rejecting it — the completion
refuses with `actual_integration_disabled` and the grant commands report "no
activation". The backend runbook §3c says "a canonical UUID `grant_id` and
`deployment_id`" for exactly this reason. `scripts/term1_operate.py` enforces it.

```powershell
$env:CAI_ROOT              = $RepoRoot
$env:CARDIOASSIST_DATABASE_URL = "sqlite:///$($NewDb -replace '\\','/')"
$env:CAI_DEPLOYMENT_ID     = [guid]::NewGuid().ToString()
Write-Host "Deployment identity: $env:CAI_DEPLOYMENT_ID   (record this)"
```

**Then read the decision without writing anything**, and check it names the
revision you verified in §3:

```powershell
& "$BackendVenv\Scripts\python.exe" scripts\term1_operate.py activation-plan
```

Expect `REVIEWED_COMMIT` / `REVIEWED_TREE` to equal the pair §3 printed. If they
differ, the checkout moved — stop and re-verify rather than proceeding.

**Then write it**, with the exact confirmation phrase:

```powershell
& "$BackendVenv\Scripts\python.exe" scripts\term1_operate.py activate `
    --confirm "I authorize educational result admission on this local deployment only." `
    --audit "$WorkRoot\audit.jsonl"
if ($LASTEXITCODE -ne 0) {
    throw "EDUCATIONAL ACTIVATION FAILED (exit $LASTEXITCODE). STOP. Do not continue to 6b or beyond."
}
```

The confirmation is the exact phrase the reviewed function requires; it is required,
not a default, and a missing or wrong phrase exits non-zero without writing. Every
write command below checks `$LASTEXITCODE` for the same reason: a procedure that
continues past a failed grant produces a report whose grants were never made.

Success looks like:

```
ACTIVATION_STATE=ACTIVE
ACTIVATION_DEPLOYMENT=<the UUID from above>
PUBLICATION_STATUS=GRANT_BOUND
RESULT=DONE
```

`PUBLICATION_STATUS` is the important line: it is the **read gate's** verdict, not
the writer's. If it does not say `GRANT_BOUND`, the activation is not usable and
the rest of the procedure will refuse — do not continue.

**Then the worker dispatch variables.** These are separate from the activation and
are still required:

```powershell
$env:CARDIOASSIST_EDUCATIONAL_WORKER_URL  = "http://127.0.0.1:8099"
$env:CARDIOASSIST_EDUCATIONAL_WORKER_TOKEN = <the existing worker token>
```

The token must be **64 lowercase hex characters**. A malformed token refuses
rather than silently downgrading to SAFE_SCOPE — that is the designed behaviour,
and if you see a refusal here, fix the token rather than the check.

The URL must be loopback. A non-loopback URL is refused.

The signed admission and the worker context come next, in §6b, because the worker
refuses to start without them.

### 6b. The signed admission, and the admitted worker context

The worker does not start without a signed admission naming **this** revision and
deployment. This is the same reviewed function the D4-R4 procedure uses.

```powershell
& "$BackendVenv\Scripts\python.exe" scripts\term1_operate.py admission `
    --confirm "I authorize one local educational execution of the approved Cleveland D-047 artifact on synthetic inputs only." `
    --path "$WorkRoot\admission.json"
if ($LASTEXITCODE -ne 0) {
    throw "ADMISSION FAILED (exit $LASTEXITCODE). STOP. The worker will refuse to start without it."
}
```

It refuses `admission_path_exists` rather than overwriting: a previous admission may
be the only record of an earlier authorized session, so remove it deliberately if you
really mean to replace it.

Verify the file is private and names this revision — do not take the command's own
success message as proof:

```powershell
$Admission = Get-Content "$WorkRoot\admission.json" -Raw | ConvertFrom-Json
$Admission.reviewed_execution_commit_sha   # must equal $ApprovedCommit
$Admission.deployment_id                   # must equal $env:CAI_DEPLOYMENT_ID
(Get-Acl "$WorkRoot\admission.json").Access | Select-Object IdentityReference, FileSystemRights
```

Two different phrases are required — activation and admission are deliberately
separate authorities and neither implies the other.

The admitted context is then built by the `run_worker.py` launcher the backend
runbook §4b generates, which performs revision → admission → activation → artifact
in that order and refuses **before opening any bundle bytes** if they disagree. The
supervisor in §11 runs that launcher; do not write a second one.

---

## 7. Decision 2 — bounded OCR (separate explicit confirmation)

Read this before answering: granting the OCR scope permits OCR-sourced assessments
to reach inference. It does not make the OCR genuine — that is decided by whether a
rendered page and the native binary were actually used, which §1c told you.

```powershell
$OcrGrant = Read-Host "Type GRANT-OCR-SCOPE to grant the bounded OCR scope, or press Enter to leave it ungranted"
if ($OcrGrant -eq "GRANT-OCR-SCOPE") {
    & "$BackendVenv\Scripts\python.exe" scripts\term1_operate.py ocr-scope `
        --confirm "I grant the bounded OCR scope EXC-TERM1-OCR-DEMO-V1 on this local deployment only." `
        --audit "$WorkRoot\audit.jsonl"
    if ($LASTEXITCODE -ne 0) {
        throw "OCR SCOPE GRANT FAILED (exit $LASTEXITCODE). STOP. Do not continue to section 8."
    }
}
```

> **Do not use `python -m backend.app.term1.ocr_scope_grant apply-grant`.** That
> module has no `__main__`, so the command imports it, ignores the argument and
> exits **0 having written nothing**. It reports success and grants nothing, which
> is why it was removed from this procedure.

The writer itself re-checks all five binding conditions, including that the
reviewed revision in the grant is the revision actually checked out. It **requires
the activation from §6a** — granting OCR before activation refuses. That dependency
is real, not a formality: the scope row cross-binds to the activation on every pin.

Success looks like:

```
READINESS=READY
SCOPE_STATE=GRANTED
SCOPE_ID=EXC-TERM1-OCR-DEMO-V1
SCOPE_TEMPLATE=CAI-DEMO-RESTING-CARDIAC-REPORT-V1
SCOPE_PANEL=da_a2_resting_v1/1.0.0
RESULT=DONE
```

Record the `SCOPE_*` lines verbatim; they are the evidence that the bounded scope
names exactly one template, panel and version.

**Then verify it through the READ gate, not the writer's own message.** The writer
reports what it wrote; the gate reports what the application will honor, and those
are different claims:

```powershell
$ScopeAssert = @'
import os, sqlite3
from backend.app.storage.database import Database
from backend.app.term1 import actual_integration as ai
from backend.app.term1.tx import read_transaction
db = Database(os.environ["CARDIOASSIST_DATABASE_URL"])
try:
    with read_transaction(db) as session:
        activation = ai._activation_pinned_row(session)
        print("PUBLICATION_STATUS=" + str(ai._read_publication_status(session, activation)))
finally:
    db.dispose()
con = sqlite3.connect(os.environ["CARDIOASSIST_DB_PATH"])
row = con.execute("SELECT state, scope_id, template_id, panel_id, reviewed_commit "
                  "FROM a3_ocr_scope_grant WHERE singleton = 1").fetchone()
con.close()
print("DURABLE_SCOPE=" + repr(row))
assert row is not None and row[0] == "GRANTED", "the scope did NOT persist"
assert row[1] == "EXC-TERM1-OCR-DEMO-V1", row[1]
assert row[4].lower() == os.environ["CAI_REVIEWED_COMMIT"].lower(), row[4]
print("SCOPE_READBACK=OK")
'@
$env:CAI_REVIEWED_COMMIT = $ApprovedCommit
$env:CARDIOASSIST_DB_PATH = $NewDb
& "$BackendVenv\Scripts\python.exe" -c $ScopeAssert
if ($LASTEXITCODE -ne 0) { throw "SCOPE READBACK FAILED. The grant is not durably in force." }
```

Note the last assertion: the scope row's reviewed commit must be the commit you are
running, or the application is working from a stale grant that cannot bind this
checkout.

**Revocation parity.** The scope is revoked in §13 (revocation block) by
`scripts\term1_operate.py revoke --kind ocr-scope` with its own phrase. Verify the
revocation durably by re-running the block above and expecting the assertion to FAIL
with `state='REVOKED'` — a revocation you did not read back is a revocation you do
not know happened.

If you did not grant it, record `OCR_OPERATIONAL_AUTHORIZATION=NOT_GRANTED`. The
connected dashboard will render the backend's real `403
ocr_inference_not_authorized` — that refusal is the correct, expected result and
must be reported as such, not as a failure.

---

## 8. Decision 3 — Patient Display B (separate explicit confirmation)

**The route exists. The route existing is not the grant.** With no grant, the
patient scientific read answers with the status-only presentation and validates
cleanly against the pinned schema. That is a correct, complete answer.

```powershell
$BGrant = Read-Host "Type GRANT-PATIENT-B to grant Patient Display B, or press Enter to leave it ungranted"
```

> **Do not use `python -m backend.app.term1.patient_b_scope apply-grant`.** Same
> defect as the OCR module: no `__main__`, so it exits 0 having written nothing.

**This grant must be aimed at one specific assessment.** The scope is bound to the
exact `(assessment_id, snapshot_id, result_id)` triple — that is the whole point of
it. A pre-assessment command that invented those identities would violate the
binding, so the command takes only the assessment and reads the other two from the
database.

Complete an assessment first (§9 runs the manual path), then:

```powershell
$Eligible = Read-Host "Paste the assessment_id of the COMPLETED assessment you are granting"

# Read-only: confirms eligibility and shows the exact triple, grants nothing.
& "$BackendVenv\Scripts\python.exe" scripts\term1_operate.py patient-b-status --assessment-id $Eligible

if ($BGrant -eq "GRANT-PATIENT-B") {
    & "$BackendVenv\Scripts\python.exe" scripts\term1_operate.py patient-b `
        --assessment-id $Eligible `
        --confirm "I grant Patient Display B for this exact assessment, snapshot and result on this local deployment only." `
        --audit "$WorkRoot\audit.jsonl"
    if ($LASTEXITCODE -ne 0) {
        throw "PATIENT DISPLAY B GRANT FAILED (exit $LASTEXITCODE). STOP."
    }
}
```

It refuses with `assessment_has_no_result` for an assessment that has not completed:
there is nothing to disclose yet, and the grant names a result id.

Success looks like:

```
BOUND_ASSESSMENT=<the assessment you named>
BOUND_SNAPSHOT=<read from the database>
BOUND_RESULT=<read from the database>
GRANT_STATE=GRANTED
RESULT=DONE
```

Re-run `patient-b-status` afterwards: `CAPABILITY_LIVE=True` is the confirmation.
Record all three ids — they are what makes the grant verifiable later.

### 8a. Verify the status-only arm is what an ordinary deployment serves

Run this **through the real HTTP endpoint**, not against a rendered document:

```powershell
$PatientAssert = @'
import json, os, urllib.request
base = os.environ["CAI_BASE"]
token = os.environ["PATIENT_TOKEN"]
assessment = os.environ["ASSESSMENT_ID"]
request = urllib.request.Request(
    base + "/v1/me/assessments/" + assessment + "/scientific-read?language=en",
    headers={"Authorization": "Bearer " + token},
)
with urllib.request.urlopen(request, timeout=60) as response:
    body = json.loads(response.read().decode("utf-8"))

# The arm is identified from the SCHEMA'S OWN discriminators. Both authoritative
# schemas are additionalProperties:false, so there is deliberately no bespoke
# "scientific_read_arm" marker to read -- and its presence would itself be a bug.
print("schema_version:", body.get("schema_version"))
print("presentation_status:", body.get("presentation_status"))
print("patient_display_state:", body.get("patient_display_state"))
assert "scientific_read_arm" not in body, "UNDECLARED MARKER PRESENT"
assert body["schema_version"] == "cardioassist.term1.explanation_presentation/v1"

# validate the WHOLE body against the unmodified authoritative schema
import pathlib, jsonschema
schema = json.loads(pathlib.Path(os.environ["PATIENT_SCHEMA"]).read_text(encoding="utf-8"))
jsonschema.validate(instance=body, schema=schema)

serialized = json.dumps(body)
for leaked in ("research_output", "shap_json", "lime_json", "model_id",
               "result_id", "attempt_id", "calibrated_log_odds"):
    assert leaked not in serialized, leaked
print("STATUS-ONLY ARM VERIFIED: schema-valid, no marker, no doctor payload")
'@
Set-Content -Path "$WorkRoot\assert_patient.py" -Value $PatientAssert -Encoding utf8

$env:CAI_BASE = "http://127.0.0.1:8000"
$env:PATIENT_TOKEN = <the patient session token>
$env:ASSESSMENT_ID = <the assessment id>
$env:PATIENT_SCHEMA = "$RepoRoot\term1_explanations\schema\presentation.schema.json"
& "$BackendVenv\Scripts\python.exe" "$WorkRoot\assert_patient.py"
```

**If you granted B in §8 and this still returns status-only**, that is not a
failure to work around: B additionally requires verified durable evidence from a
real model execution (the `GENUINE` class), which needs the original artifact to
actually run. A granted B over a fabricated artifact correctly stays status-only.

---

## 9. Start the backend

```powershell
$env:CARDIOASSIST_DATABASE_URL = $NewDbUrl

# The prepared stage is selected by a CONSTRUCTOR ARGUMENT, not by uvicorn flags and
# not by an environment variable. Do not set CARDIOASSIST_ALLOW_PREPARED_STAGE:
# nothing reads it, so setting it would look like an opt-in and do nothing, and the
# backend would refuse to start against a prepared database.
$StartBackend = @'
import os, sys
sys.path.insert(0, os.environ["CAI_ROOT"])
import uvicorn
from backend.app.main import create_app

app = create_app(allow_prepared_integration_stage=True)
uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("CAI_PORT", "8000")),
            log_level="warning")
'@
Set-Content -Path "$OpsRoot\launchers\run_backend.py" -Value $StartBackend -Encoding utf8

$env:CAI_ROOT = $RepoRoot
$env:CAI_PORT = "8000"
& "$BackendVenv\Scripts\python.exe" "$OpsRoot\launchers\run_backend.py"
```

Confirm the live surface in a second terminal:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/openapi.json |
    ForEach-Object {
        $ops = 0
        foreach ($item in $_.paths.PSObject.Properties) {
            $ops += ($item.Value.PSObject.Properties |
                     Where-Object { $_.Name -in @('get','post','patch','delete','put') }).Count
        }
        "operations: $ops"
        "paths: $($_.paths.PSObject.Properties.Count)"
    }
```

Expected: **47 operations, 45 paths**. The frozen
`delivery/term1-shell/openapi.json` is a **historical artifact** pinned at 45/43
with a sha1 that two tests enforce; it is deliberately not updated. Do not compare
against it and conclude something is wrong.

---

## 10. Start the OCR worker (only if §7 granted a scope)

> **Corrected in URC-R3.** This section previously started
> `-m term1_ai_worker.ocr_worker`. **That module does not exist.** The OCR daemon is
> `backend.app.term1_c2_documents.worker`, and it cannot be started directly from a
> logon session either: `verify_sanitized_env` refuses any variable outside its strict
> allowlist, and a normal session carries many. The reviewed launcher
> `backend.app.term1_c2_documents.windows_launch_worker` builds that allowlist from a
> protected config file, so it is the only documented way to start the daemon.

Write the protected config first. The launcher refuses any key it does not know, and
`CARDIOASSIST_OCR_WORKER_URL` is a **backend** setting — putting it here would make
the launcher refuse:

```powershell
$OcrConfig = "$OpsRoot\secrets\ocr-worker-config.json"
@{
    CARDIOASSIST_OCR_IPC_TOKEN   = (Read-Host "OCR IPC token, 32+ chars")
    CARDIOASSIST_PRIVATE_DOC_DIR = "<the private document root outside the repo>"
    CARDIOASSIST_TESSERACT_CMD   = "$Tesseract"
    TESSDATA_PREFIX              = "<the tessdata directory beside tesseract.exe>"
} | ConvertTo-Json | Set-Content $OcrConfig -Encoding utf8
```

Then start it under the **OCR account**, not yours:

```powershell
$cred = Get-Credential -UserName "<the OCR account>"
Start-Process -FilePath "$OcrVenv\Scripts\python.exe" `
    -ArgumentList "-m", "backend.app.term1_c2_documents.windows_launch_worker",
                  "--config", $OcrConfig, "--port", "8098" `
    -WorkingDirectory $RepoRoot -Credential $cred
```

Verify the **child's** owner, not your own session (§10b.2), and record
`OCR_WORKER=listener_ready` only after seeing
`OCR worker listening on 127.0.0.1:8098`. A listener is not an OCR: no page has been
rendered and no native binary has been used yet.

The backend is the client side and needs its own three settings —
`CARDIOASSIST_PRIVATE_DOC_DIR`, `CARDIOASSIST_OCR_WORKER_URL`,
`CARDIOASSIST_OCR_IPC_TOKEN` — in **its** environment, with the same token value.

If §7 was left ungranted, skip this section entirely and record
`OCR_WORKER=NOT_STARTED`.

---

## 10b. Execution identity — read this before starting the workers

> **URC-R3: the executable form of this section now exists.**
> `delivery/term1-dashboard/windows/` implements §1-§14 as four scripts with the
> identity checks below built in, and `URC_R3_OWNER_NATIVE_HANDOFF.md` records the one
> item that could legitimately stop Phase C (the worker's key custody). Prefer the
> package: it generates the launchers instead of having you type them, and it verifies
> each child's process owner rather than assuming. This section remains the authority
> for *what* must be true; the package is *how*.
>
> **URC-R4 resolves that one item by substitution, not by granting the key.** The
> educational worker now has a second, credential-free path:
> `restricted_admitted_context` takes **no signing key**, and authenticates the artifact
> from an owner-signed Ed25519 deployment attestation verified against a protected public
> trust anchor. The original HMAC key stays in owner custody; `strict_private` is
> unchanged; the worker still runs as its own account. The owner path is untouched and
> still requires the key.
>
> Read `URC_R4_CUSTODY_NATIVE_LAUNCH_HANDOFF.md` §3 for what that preserves and, more
> importantly, what it does **not** claim (the manifest HMAC is not recomputed in the
> worker; a signature is not proof of custody; the anchor is a file). Package README §5,
> §5b and §6b are the procedure, the six restricted steps, and the safe update from
> `c9ddb3c`.
>
> R4 also makes two Phase A probes decisive: a **skipped** probe is now a blocker rather
> than an `UNPROVEN` note, and the probe asserts the worker is **denied** read on the
> original key rather than merely unable to write it.

**A different Python interpreter is not a different Windows security identity.**
`subprocess.Popen` inherits the launching account, so a supervisor started from your
ordinary or administrative session produces worker processes running as **you**. That
is not the accepted isolation model, and it must not be reported as if it were.

`TERM1_A1_R1_R4_SECURITY_DESIGN.md` requires, on a disposable NTFS volume, a
separate provisioned **custodian account** and a least-privileged **worker account**
with no administrator membership and no access to the private real bundle or key; and
`TERM1_A1_WINDOWS_A2_CONDITIONAL_RUNBOOK.md` requires the owner and reviewer to check
owner/SYSTEM-only DACLs, all inherited grants and reparse points, with **separate AI
and OCR accounts**. Those documents are the authority. This section does not replace
them and does not invent account names or paths.

### 10b.1 Establish the real identities by read-only discovery

Do not assume — read. Run each command in the session that will actually start the
process, and record the output locally (`icacls` output is local-sensitive and must
not be copied into public review):

```powershell
# who is this session? (do this IN each intended session)
whoami /user
whoami /groups | Select-String "Mandatory Label|Administrators"

# the three execution identities the accepted model requires
#   1. backend      -> the account that hosts the API
#   2. OCR          -> the separate OCR account
#   3. educational  -> the least-privileged worker account
Get-LocalUser | Select-Object Name, Enabled, Description

# what does the worker interpreter's ACL actually allow?
icacls "<path to the worker interpreter, e.g. the worker venv python.exe>"
icacls "<the reviewed run_worker.py>"
```

Record, for each of the three: the account used, its SID, whether it is in
`Administrators`, and whether it can read the model bundle and signing key.

**Stop conditions.** Do not start a worker under an account that is an
administrator, that can write the artefact or key, or that shares a token with the
OCR account. Do not continue on a DACL you have not read.

### 10b.2 Start the supervisor under the intended restricted identity

The supervisor must be launched **as the worker account**, not as you. The accepted
mechanism is a separate logon session for that account; two forms are acceptable,
whichever the owner's machine policy allows:

```powershell
# FORM 1 - a separate interactive/credentialed session for the worker account.
# Credentials are entered interactively by the owner and never written to a file,
# a script, an environment variable or this report.
Start-Process -FilePath "$WorkerVenv\Scripts\python.exe" `
    -ArgumentList "scripts\worker_supervisor.py",
                  "--worker-python", "$WorkerVenv\Scripts\python.exe",
                  "--worker-script", "$WorkRoot\run_worker.py",
                  "--max-workers", "50" `
    -WorkingDirectory "$RepoRoot\delivery\term1-dashboard" `
    -Credential (Get-Credential -UserName "<the provisioned worker account>")
```

```powershell
# FORM 2 - if the machine runs the worker as a service under that account, start the
# service instead and skip the supervisor entirely; the service manager performs the
# same one-process-per-assessment role.
Start-Service -Name "<the provisioned worker service>"
```

Verify the identity **from inside the worker's own process**, not from yours. The
supervisor prints the child pid; check that pid's owner:

```powershell
$WorkerPid = <the pid the supervisor printed>
Get-CimInstance Win32_Process -Filter "ProcessId = $WorkerPid" |
    Invoke-CimMethod -MethodName GetOwner |
    Select-Object Domain, User, ReturnValue
```

`User` must be the provisioned worker account. If it is your own account, the
isolation is **not** in place — stop and record `WORKER_IDENTITY=FAILED`. A POSIX
test in Arena cannot establish this; it can only show the supervisor starts *a*
process.

### 10b.3 The five things to record, and they are not interchangeable

`LISTENED` is evidence that the worker announced its listener. It is **not** evidence
that an assessment executed. Record each separately, and record what you actually saw:

| Stage | How you know | What it does NOT prove |
| --- | --- | --- |
| process started | the supervisor printed a pid, and §10b.2 confirmed its owner | that it bound anything |
| listener ready | the `worker listening on` line / `LISTENED` verdict | that it was authorized to run |
| execution admitted | the backend accepted the dispatch (no `403`, no refusal code) | that it finished |
| execution completed | the worker returned `PENDING_REVIEW` for that attempt | that it was published |
| durable result committed | the assessment reads back `PENDING_REVIEW` with a result id | that any patient may see it |

A session where every generation prints `exited 0 NEVER_LISTENED` served **nothing**;
the supervisor says so and exits non-zero. Do not record such a session as served.

### 10b.4 Cleanup

Stop the supervisor with Ctrl-C: it stops its current child in order, so no worker is
left holding the port or the token. If you used FORM 2, stop the service. Then
confirm nothing is left:

```powershell
Get-CimInstance Win32_Process |
    Where-Object { $_.CommandLine -like "*run_worker.py*" } |
    Select-Object ProcessId, Name, CommandLine
```

An empty result is the expected one. Record `WORKER_CLEANUP=COMPLETE|INCOMPLETE`.

**What Arena did and did not verify.** The supervisor's verdict logic, its non-zero
session exit and its orphan-free shutdown are pinned by POSIX tests against a
stand-in launcher (`tests/term1_dashboard/test_worker_supervisor_lifecycle.py`).
Those tests prove the *verdict*; they cannot prove Windows account isolation, DACLs,
or the owner's actual machine identities. Those remain owner-local acceptance items.

---

## 11. Start the educational worker — supervised, one process per assessment

The worker is **one-shot by design**. It serves exactly one execution, schedules its
own shutdown and exits. That isolation is a security property and is not weakened
by anything here.

The operational consequence is real: the second assessment finds no worker and gets
`INFERENCE_UNAVAILABLE / real_ai_not_authorized` — not because anything is broken,
but because the worker that served the first assessment correctly exited. Requiring
you to notice that and start a fresh worker between submissions would be an
undisclosed manual intervention, so use the supervisor:

```powershell
$env:CARDIOASSIST_EDUCATIONAL_WORKER_URL   = "http://127.0.0.1:8099"
$env:CARDIOASSIST_EDUCATIONAL_WORKER_TOKEN = <the existing worker token>

# the SAME reviewed launcher the backend runbook (section 4b) generates:
$env:CAI_WORKER_PORT    = "8099"
$env:CAI_ADMISSION_PATH = "$WorkRoot\admission.json"
$env:CAI_BUNDLE_DIR     = $BundleRoot
$env:CAI_DEPLOYMENT_ID  = "<the deployment_id from 3c>"
$env:CAI_TOKEN_PATH     = "$WorkRoot\worker.token"

cd "$RepoRoot\delivery\term1-dashboard"
& "$BackendVenv\Scripts\python.exe" scripts\worker_supervisor.py `
    --worker-python "$WorkerVenv\Scripts\python.exe" `
    --worker-script "$WorkRoot\run_worker.py" --max-workers 50
```

It runs the **existing, unmodified** worker as a child process and starts a fresh
one each time the previous exits. From the worker's point of view it is simply
started once per assessment, which is exactly what it was built for. It grants
nothing: the backend still requires the configured URL and 64-hex token.

Note two deliberate choices. It takes `--worker-script`, not a `--port`: the
worker must be started through the section 4b launcher, which performs
`admitted_context()` (revision -> admission -> activation -> artifact) before it
serves, and the port arrives through `CAI_WORKER_PORT`. And it does **not** run
the worker as a bare module — `term1_ai_worker.d4r1_educational_worker` has no
`__main__`, so `python -m ...` would exit immediately without serving anything.

You will see, per assessment:

```
[1/50] worker pid 12345 up
    worker listening on ('127.0.0.1', 8099)
[1/50] worker pid 12345 exited 0 LISTENED
```

**Read the word after the exit code, not the code.** `exited 0 LISTENED` means a
worker really bound the port and served. `exited 0 NEVER_LISTENED` means it exited
cleanly having served **nothing** — the failure mode that made the old procedure
look successful, because the original launcher invoked a module with no `__main__`,
which exits 0 immediately. The supervisor prints a `FAILURE:` line to stderr in
that case and exits non-zero if no generation ever listened.

An ordinary serving worker exits 0 because it is one-shot: it finished its single
execution and shut itself down. That is success — but only together with the
banner. Leave the supervisor running for the whole session and stop it with
Ctrl-C; it stops its current child in order, so no orphan is left holding the port.

If you prefer to run the worker by hand instead, that is supported — just start a
fresh `$WorkerVenv\Scripts\python.exe $WorkRoot\run_worker.py` before each
assessment. The supervisor exists so you do not have to.

A further note, because it is easy to misread as a crash: successive workers reuse
**one fixed port**, and a port cannot be rebound while a previous connection on it
is in `TIME_WAIT`. The worker therefore drains the request stream before closing,
so the client sends the first FIN and the worker's own port is released
immediately. Verified here: four successive worker generations on one port all
`exited 0`; with the drain removed the second and later generations fail with
`OSError: [Errno 98] Address already in use`.

**Record `WORKER_LIFECYCLE=single_process_per_assessment`** in your report, and note
how many worker processes were consumed.

---

## 12. Start the dashboard

```powershell
cd "$RepoRoot\delivery\term1-dashboard"

# First time only
& $Py -m venv $DashVenv
& "$DashVenv\Scripts\Activate.ps1"
& $Py -m pip install --upgrade pip
& $Py -m pip install -r requirements.txt

# Every run
$env:CARDIOASSIST_API_BASE_URL = "http://127.0.0.1:8000"
# Do NOT set CARDIOASSIST_PATIENT_SCIENCE_ROUTE: the unified backend SERVES the
# route, so the probe is unnecessary. Leaving it unset is the ordinary build.
Remove-Item Env:\CARDIOASSIST_PATIENT_SCIENCE_ROUTE -ErrorAction SilentlyContinue

& "$DashVenv\Scripts\python.exe" -m streamlit run app.py `
    --server.address 127.0.0.1 --server.port 8501 --server.headless true
```

Open <http://localhost:8501>.

---

## 13. Verify — manual path

In the dashboard, signed in as a patient:

1. **New assessment**, manual input, the five permitted resting fields only
   (`age`, `sex`, `cp`, `trestbps`, `restecg`). Anything else — `chol`, `fbs`,
   `thalach`, `exang`, `oldpeak`, `slope`, `ca`, `thal` — is refused with
   `422 prohibited_clinical_field` **by design**, because those are laboratory and
   outcome-leakage fields.
2. Submit. Expect `INFERENCE_UNAVAILABLE` / `real_ai_not_authorized` if §6 was not
   activated, or a `PENDING_REVIEW` result if it was.
3. Open **My research explanation**. Expect the status-only pane, no score and no
   cards. Record the `schema_version` you actually received.

Record: assessment id, final status, reason code.

---

## 14. Verify — the OCR candidate path

1. Upload a report, extract, confirm the extraction, then **Submit as
   OCR-confirmed**.
2. If §7 was not granted: expect the backend's `403
   ocr_inference_not_authorized`, rendered as-is by the dashboard. **This is a
   correct result.** Record it as `OCR_CANDIDATE_WORKFLOW=REFUSED_BY_SCOPE`.
3. If §7 *was* granted: the assessment should be admitted, and its `source_kind`
   should be `synthetic_demo_ocr_confirmed`. Record whether the extraction came
   from the PDF text layer or from a raster page. If the latter, §1c must have
   shown the native binary; otherwise the claim is the text layer.
4. **Revoked-scope transition.** This is the check the Arena run could only make
   at the boundary function, so it is worth making here for real: revoke the OCR
   scope, then attempt one more OCR-confirmed submission. It must be refused with
   the same `403`.

```powershell
& "$BackendVenv\Scripts\python.exe" scripts\term1_operate.py revoke --kind ocr-scope `
    --confirm "I revoke the bounded OCR scope on this local deployment."
if ($LASTEXITCODE -ne 0) { throw "OCR SCOPE REVOCATION FAILED (exit $LASTEXITCODE)" }

& "$BackendVenv\Scripts\python.exe" scripts\term1_operate.py revoke --kind patient-b `
    --confirm "I revoke the Patient Display B grant on this local deployment."
if ($LASTEXITCODE -ne 0) { throw "PATIENT DISPLAY B REVOCATION FAILED (exit $LASTEXITCODE)" }
```

Verify the revocation durably — the exit code says the command ran, not that the
row changed:

```powershell
$RevokeAssert = @'
import os, sqlite3, sys
con = sqlite3.connect(os.environ["CARDIOASSIST_DB_PATH"])
row = con.execute("SELECT state, scope_id FROM a3_ocr_scope_grant "
                  "WHERE singleton = 1").fetchone()
con.close()
print("DURABLE_SCOPE_AFTER_REVOKE=" + repr(row))
ok = row is not None and row[0] == "REVOKED"
print("REVOCATION_EFFECTIVE=" + ("YES" if ok else "NO"))
sys.exit(0 if ok else 1)
'@
$env:CARDIOASSIST_DB_PATH = $NewDb
& "$BackendVenv\Scripts\python.exe" -c $RevokeAssert
if ($LASTEXITCODE -ne 0) { throw "REVOCATION DID NOT PERSIST. Nothing else in this report is trustworthy." }
```

Then submit one more OCR-confirmed assessment through the dashboard. It must be
refused with `403 ocr_inference_not_authorized` — that refusal, arriving over the
real route after a real revocation, is the evidence that revocation is enforced and
not merely recorded.

Record `OCR_SCOPE_REVOCATION_EFFECTIVE=YES|NO`.

**The same revoke now also refuses an OCR dispatch and an OCR completion that were
already admitted.** That is URC-R2's production change: the scope is re-decided
immediately before worker dispatch and again inside the completion transaction, so a
revocation landing between admission and completion stops the result from being
committed. What it does **not** do is cancel a worker that already started — no
cancellation exists, and none should be reported. Record
`OCR_POST_INTAKE_ENFORCEMENT=OBSERVED|NOT_OBSERVED` only if you actually observed it.

---

## 15. Verify — bilingual scientific presentation

For English and then Egyptian Arabic (`العربية (مصري)`):

* the same numbers, in the same order, in both;
* Arabic renders RTL (`direction: rtl` on the document);
* the status-only arm makes **no scientific claim in either language**.

If B was granted *and* genuine evidence exists, the scientific arm must show the
same figures in both languages — semantic parity is a contract requirement, not a
translation nicety. If it does not, record
`BILINGUAL_PARITY=FAILED` and stop.

---

## 16. Verify — doctor review, follow-up, notification, history

Signed in as the doctor:

1. **Review queue** shows the assessment once it reaches a reviewable state.
2. **Record a review** with `REVIEW_COMPLETE`.
3. **Follow-up** with an educational note.
4. The patient sees a **notification**; marking it read is version-CAS'd and an
   idempotent replay returns the same body.
5. **History** on both sides shows the events.

Record one review id, one follow-up id, one notification id.

---

## 17. Restart and clean shutdown

```powershell
# stop the backend (Ctrl-C in its terminal), stop the dashboard (Ctrl-C)

# confirm it is down
Start-Sleep -Seconds 2
try { Invoke-RestMethod http://127.0.0.1:8000/openapi.json -TimeoutSec 3 | Out-Null
      "STILL UP - do not proceed" }
catch { "confirmed down" }

# start the backend again, same $NewDbUrl, same env
```

Then re-check, in the dashboard:

* the assessment is still there, same status, same reason code;
* the scientific read still validates against the schema;
* history and notifications still show the same counts.

Record `RESTART_DURABILITY=YES|NO` with the before/after values.

Finally, clean shutdown: stop the OCR worker, stop any educational worker, stop the
dashboard, stop the backend. **Do not delete the database** — it is your evidence.
Do not modify the archive from §3.

---

## 18. What to report back

One document. Every item either answered or marked `NOT_ESTABLISHED`:

1. every §1 answer, verbatim, including which interpreter you found;
2. the `(commit, tree)` pair from §2, and the empty `git status --porcelain`;
3. the new database path, its head revision, and the table inventory **before and
   after** §5 — specifically that no `a3_*` table existed before;
4. the three decisions in §6, §7, §8 as typed phrases, not defaults;
5. the §8a assertion output verbatim, including `schema_version` and
   `patient_display_state`;
6. the live `/openapi.json` counts (expect 47/45);
7. the manual path: assessment id, final status, reason code;
8. the OCR outcome: which refusal, or which `source_kind`, and whether the text
   layer or a raster page was used;
9. `OCR_SCOPE_REVOCATION_EFFECTIVE`, if §14.4 was run;
10. the bilingual comparison, including whether the Arabic was RTL;
11. one review id, one follow-up id, one notification id;
12. `RESTART_DURABILITY` with before/after values;
13. an explicit list of everything that did not match, and everything you refused
    to repair.

**Never claim** genuine model execution, genuine raster OCR, clinical validity, or
an authorized Patient Display B unless you have the evidence for that exact claim.
State what ran, in which process, from which revision.

---

## 19. Doors this procedure does not open

```
MERGE=HOLD
CLINICAL_USE=NOT_AUTHORIZED
PATIENT_DISPLAY_B=NOT_AUTHORIZED          (unless you typed the phrase in §8)
OCR_OPERATIONAL_AUTHORIZATION=NOT_GRANTED (unless you typed the phrase in §7)
OWNER_LOCAL_EVIDENCE=UNTOUCHED
```

No branch was merged. No production migration was promoted. No owner database,
artifact, key or evidence tree was read, modified or re-created by this document's
author. The original model was not executed in Arena.

A passing run of this procedure makes the candidate **ready for Central's review of
the owner's evidence**. It does not make it clinically usable.
