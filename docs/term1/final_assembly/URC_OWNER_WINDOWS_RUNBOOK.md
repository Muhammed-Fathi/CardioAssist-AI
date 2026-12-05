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

```powershell
git checkout arena/4cda2423-cardioassist-ai
git rev-parse HEAD
git rev-parse HEAD^{tree}
```

Record both hashes in the report. They are the identity of what you tested.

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

### 6a. Only if activated

```powershell
$env:CARDIOASSIST_EDUCATIONAL_WORKER_URL  = "http://127.0.0.1:8099"
$env:CARDIOASSIST_EDUCATIONAL_WORKER_TOKEN = <the existing worker token>
```

The token must be **64 lowercase hex characters**. A malformed token refuses
rather than silently downgrading to SAFE_SCOPE — that is the designed behaviour,
and if you see a refusal here, fix the token rather than the check.

The URL must be loopback. A non-loopback URL is refused.

---

## 7. Decision 2 — bounded OCR (separate explicit confirmation)

Read this before answering: granting the OCR scope permits OCR-sourced assessments
to reach inference. It does not make the OCR genuine — that is decided by whether a
rendered page and the native binary were actually used, which §1c told you.

```powershell
$OcrGrant = Read-Host "Type GRANT-OCR-SCOPE to grant the bounded OCR scope, or press Enter to leave it ungranted"
if ($OcrGrant -eq "GRANT-OCR-SCOPE") {
    & "$BackendVenv\Scripts\python.exe" -m backend.app.term1.ocr_scope_grant apply-grant
}
```

Verify the grant took, and record the state:

```powershell
& "$BackendVenv\Scripts\python.exe" -c @"
import sqlite3
c = sqlite3.connect(r'$NewDb')
print(c.execute('SELECT scope_id, state FROM a3_ocr_scope_grant').fetchall())
"@
```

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
if ($BGrant -eq "GRANT-PATIENT-B") {
    & "$BackendVenv\Scripts\python.exe" -m backend.app.term1.patient_b_scope apply-grant
}
```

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
# Only if the prepared stage is applied and intended:
$env:CARDIOASSIST_ALLOW_PREPARED_STAGE = "1"

cd $RepoRoot
& "$BackendVenv\Scripts\python.exe" -m uvicorn backend.app.main:app `
    --host 127.0.0.1 --port 8000 --log-level warning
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

```powershell
$env:CARDIOASSIST_OCR_WORKER_URL = "http://127.0.0.1:8098"
& "$OcrVenv\Scripts\python.exe" -m term1_ai_worker.ocr_worker
```

If §7 was left ungranted, skip this section entirely and record
`OCR_WORKER=NOT_STARTED`.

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
[1/50] worker pid 12345 exited 0
```

`exited 0` is success, not a crash. Leave the supervisor running for the whole
session, and stop it with Ctrl-C when you are done.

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
& "$BackendVenv\Scripts\python.exe" -m backend.app.term1.ocr_scope_grant revoke-grant
```

Record `OCR_SCOPE_REVOCATION_EFFECTIVE=YES|NO`.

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
