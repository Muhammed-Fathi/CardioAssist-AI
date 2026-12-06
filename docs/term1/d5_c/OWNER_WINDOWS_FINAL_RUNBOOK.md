# D5-D §7 — executable owner Windows procedure (next reviewed candidate)

**Status: OWNER-EXECUTED PROCEDURE. NOT RUN.**

Nothing in this document was executed in Arena. It authorizes no transition, and
running it produces evidence for a future decision rather than making one.

Standing dispositions this procedure does **not** change:

```
MERGE=HOLD
OWNER_LOCAL_EVIDENCE=UNTOUCHED
ORIGINAL_MODEL_EXECUTION_IN_ARENA=NOT_RUN
OCR_OPERATIONAL_AUTHORIZATION=NOT_GRANTED
PATIENT_DISPLAY_B=NOT_AUTHORIZED
A3=NOT_AUTHORIZED
CLINICAL_USE=NOT_AUTHORIZED
```

Everything below is **PowerShell**. There are no POSIX heredocs, no `<<'PY'`
blocks, no `python -` scripts piped from a here-string, and no launcher that does
not exist in this repository. Where a block needs Python it writes a temporary
`.py` file with `Set-Content` and runs it with the explicit interpreter path,
because that is the one form that behaves identically in Windows PowerShell 5.1
and PowerShell 7.

---

## 0. Read-only discovery first — establish what is there before touching it

Do not repair, rebuild, reinstall, re-ACL or retrain anything during this step.
The only goal is to learn whether the previous environment still exists.

```powershell
# EDIT THESE to your real paths. They are placeholders, not defaults.
$WorkerVenv   = "C:\cai\venv-worker"            # standalone educational worker venv
$OcrVenv      = "C:\cai\venv-ocr"               # isolated OCR runtime venv
$BackendVenv  = "C:\cai\venv-backend"           # backend venv
$Tesseract    = "C:\Program Files\Tesseract-OCR"
$BundleRoot   = "C:\cai\artifacts\cai_real_cleveland_d047_20261027T070610Z_deffa577"
$SigningKey   = "C:\cai\private\admission_signing_key.pem"
$EvidenceRoot = "C:\cai\evidence"
$WorkRoot     = "C:\cai\d5d"                    # NEW working directory for this run
```

```powershell
# 0a. the three interpreters
Test-Path "$WorkerVenv\Scripts\python.exe"
& "$WorkerVenv\Scripts\python.exe" --version
Test-Path "$OcrVenv\Scripts\python.exe"
& "$OcrVenv\Scripts\python.exe" --version
& "$BackendVenv\Scripts\python.exe" --version

# 0b. the OCR imaging stack actually installed in the OCR runtime
& "$OcrVenv\Scripts\python.exe" -m pip list |
    Select-String -Pattern "pdfminer.six|pypdfium2|Pillow|pytesseract"

# 0c. the native Tesseract binary, if it is installed at all
Test-Path "$Tesseract\tesseract.exe"
if (Test-Path "$Tesseract\tesseract.exe") {
    & "$Tesseract\tesseract.exe" --version
    & "$Tesseract\tesseract.exe" --list-langs
}

# 0d. the ORIGINAL signed bundle, and whether it still carries its manifest
Test-Path "$BundleRoot\manifest.json"
Get-FileHash "$BundleRoot\manifest.json" -Algorithm SHA256

# 0e. the existing signing key (record the hash only - never its contents)
Test-Path $SigningKey
Get-FileHash $SigningKey -Algorithm SHA256

# 0f. the reviewed checkout, and whether it is clean
Set-Location C:\cai\CardioAssist-AI
git rev-parse HEAD
git rev-parse "HEAD^{tree}"
git status --porcelain      # MUST print nothing
```

Record every answer before continuing. The comparison basis is
`backend/app/term1_c2_documents/EVIDENCE.md`, which holds the previously recorded
pins (Tesseract 5.4.1, `pdfminer.six 20250506`, `pypdfium2 4.30.0`, `Pillow 11.2.1`,
`pytesseract 0.3.13`).

### 0x. If a prerequisite cannot be established

If any of these cannot be answered — a path does not exist, a version differs, a
hash is not the recorded one, the tree is dirty, the isolated OCR runtime is
missing, or Tesseract is absent — then:

1. **Stop.** Do not proceed to §2.
2. Write the unanswered item into the report as **`NOT_ESTABLISHED`**, with the
   exact command you ran and its exact output.
3. Continue only with the parts that *can* be established. The manual path (§4)
   does not need Tesseract, so it can proceed independently of §5.

A path that cannot be discovered is a **finding to report**, never a reason to
invent a substitute or to reorganize the machine.

**Do not** assume Tesseract exists. `pytesseract` being installed in a venv does
not mean the native binary is present, and a PDF with a text layer does not need
raster OCR at all. §5 is written to record which of those actually happened.

---

## 1. Preserve the existing evidence, then use a brand-new database

The previously accepted D4 owner database is **not touched** by this procedure —
not migrated, not renamed, not opened for write.

```powershell
New-Item -ItemType Directory -Force -Path "$WorkRoot\archive" | Out-Null

# 1a. copy (never move) the existing database to a dated archive, then hash it
$ExistingDb = "C:\cai\data\d4r4.sqlite3"       # EDIT: the accepted D4 database
Copy-Item $ExistingDb "$WorkRoot\archive\d4r4-$(Get-Date -Format yyyyMMdd).sqlite3"
Get-FileHash "$WorkRoot\archive\d4r4-$(Get-Date -Format yyyyMMdd).sqlite3" -Algorithm SHA256

# 1b. record the existing evidence tree without changing it
Get-ChildItem $EvidenceRoot -Recurse |
    Select-Object FullName, Length, LastWriteTime |
    Export-Csv "$WorkRoot\archive\evidence-listing.csv" -NoTypeInformation
```

The new candidate gets a **new, empty database file**. Reusing the D4 database
would silently reuse its activation and grant, which is the one thing this
procedure must not do.

---

## 2. Create the new candidate database at the accepted head

```powershell
$NewDb = "$WorkRoot\candidate-$(Get-Date -Format yyyyMMdd-HHmmss).sqlite3"
$env:CARDIOASSIST_DATABASE_URL = "sqlite:///$($NewDb -replace '\\','/')"

& "$BackendVenv\Scripts\python.exe" -m alembic upgrade head
```

Confirm the head, and confirm the prepared-stage tables are **absent**. That
absence is correct: they exist only after §3, and only for this run.

```powershell
$Check = @'
import os, sqlite3
path = os.environ["CARDIOASSIST_DATABASE_URL"].replace("sqlite:///", "", 1)
db = sqlite3.connect(path)
names = {r[0] for r in db.execute(
    "SELECT name FROM sqlite_master WHERE type='table'")}
print("database:", path)
print("table count:", len(names))
for absent in ("a3_publication_grant", "a3_execution_evidence",
               "a3_ocr_scope_grant", "a3_patient_b_grant"):
    print(absent, "->", "UNEXPECTEDLY PRESENT" if absent in names else "absent (correct)")
row = db.execute("SELECT version_num FROM alembic_version").fetchone()
print("alembic head:", row[0] if row else "NONE")
'@
Set-Content -Path "$WorkRoot\check_head.py" -Value $Check -Encoding utf8
& "$BackendVenv\Scripts\python.exe" "$WorkRoot\check_head.py"
```

---

## 3. Prepare the stage on the NEW database

The prepared stages are deliberately outside the migration graph. They are applied
**explicitly, to this disposable database, for this run**, and the application must
be started with the matching opt-in. Neither step grants authority: the activation,
the stages and the grants all still have to be bound in §3b–§3d.

```powershell
# 3a. apply the prepared candidate delta to THIS database only
$Apply = @'
import importlib.util, os, sys
sys.path.insert(0, os.environ["CAI_ROOT"])
from sqlalchemy import create_engine
from alembic.migration import MigrationContext
from alembic.operations import Operations

delta = os.path.join(
    os.environ["CAI_ROOT"], "backend", "migrations", "candidates",
    "20261202_11_a3_actual_integration_candidate.py")
spec = importlib.util.spec_from_file_location("a3_delta", delta)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

url = os.environ["CARDIOASSIST_DATABASE_URL"]
engine = create_engine(url)
with engine.begin() as connection:
    context = MigrationContext.configure(connection)
    with Operations.context(context):
        module.upgrade()
print("prepared stage applied to", url)
'@
$env:CAI_ROOT = "C:\cai\CardioAssist-AI"
Set-Content -Path "$WorkRoot\apply_stage.py" -Value $Apply -Encoding utf8
& "$BackendVenv\Scripts\python.exe" "$WorkRoot\apply_stage.py"
```

Re-run the §2 check script. All four tables must now print `UNEXPECTEDLY PRESENT`
— which is expected here, and only here. Their presence is what marks this database
as a *prepared stage*, and `verify_schema` will refuse to serve it unless the
application is started with `allow_prepared_integration_stage=True`.

### 3b. Bind the activation to THIS checkout

The activation must be written from the checkout you are about to run, because the
read boundary compares the running revision against it
(`docs/term1/d5_c/RUNNING_REVISION_BINDING.md`).

```powershell
Set-Location C:\cai\CardioAssist-AI
$Commit = (git rev-parse HEAD).Trim()
$Tree   = (git rev-parse "HEAD^{tree}").Trim()
$Status = git status --porcelain
if ($Status) { Write-Error "REFUSING: working tree is not clean." }
"commit = $Commit"
"tree   = $Tree"
```

> **Known limitation, accepted for this bounded deliverable:** the binding verifies
> the *checkout*, not a signed build. A checkout modified after the fact would not
> be detected. Central accepted clean-checkout binding as sufficient in principle
> and explicitly declined a signed-build attestation project.

### 3c. Write the activation row (operator-reviewed)

Use the reviewed activation procedure for your deployment; the obligation is that
`a3_activation_state` ends at `state='ACTIVE'`, `revocation_epoch=1`, with
`reviewed_commit`/`reviewed_tree` equal to the `$Commit`/`$Tree` printed above, and
a canonical UUID `grant_id` and `deployment_id`.

### 3d. Bind the publication grant to that activation

`backend/app/term1/ocr_scope_grant.py` exposes the readiness check and the writer.
They are a **procedure, not a startup action**: run them from an operator shell with
the backend venv, never from the application.

```powershell
$Grant = @'
import os, sys
sys.path.insert(0, os.environ["CAI_ROOT"])
from pathlib import Path
from backend.app.storage.database import Database
from backend.app.term1.timeutil import Clock
from backend.app.term1.tx import read_transaction, write_transaction
from backend.app.term1 import ocr_scope_grant

database = Database(os.environ["CARDIOASSIST_DATABASE_URL"])

# readiness is READ-ONLY and prints why it is not ready
with read_transaction(database) as session:
    print("OCR scope readiness:", ocr_scope_grant.grant_readiness(session))

# the publication grant must be bound FIRST; readiness reports
# PUBLICATION_NOT_BOUND until it is
with write_transaction(database) as session:
    from backend.app.term1 import actual_integration
    print("publication status:",
          actual_integration._read_publication_status(
              session, actual_integration._activation_pinned_row(session)))
'@
Set-Content -Path "$WorkRoot\grant_readiness.py" -Value $Grant -Encoding utf8
& "$BackendVenv\Scripts\python.exe" "$WorkRoot\grant_readiness.py"
```

Only when readiness prints `READY` should the write step be attempted.

**Use the canonical executable procedure, not an ad-hoc snippet.** The grant is
written by `scripts/term1_operate.py`, which calls the same reviewed function and
adds the two things a bare Python call lacks: the operator's explicit confirmation
phrase, and a recorded audit line.

```powershell
& "$BackendVenv\Scripts\python.exe" scripts\term1_operate.py ocr-scope `
    --confirm "I grant the bounded OCR scope EXC-TERM1-OCR-DEMO-V1 on this local deployment only." `
    --audit "$WorkRoot\audit.jsonl"
if ($LASTEXITCODE -ne 0) { throw "OCR SCOPE GRANT FAILED (exit $LASTEXITCODE). STOP." }
```

The underlying call is `ocr_scope_grant.apply_grant(session, clock=Clock(),
repo_root=...)` inside a `write_transaction`; it refuses (`ScopeGrantRefused`) rather
than writing a partially bound row, and the refusal code is the diagnosis. The CLI
prints that code and exits non-zero, so you never have to read a success you did not
get.

> **Do not run `python -m backend.app.term1.ocr_scope_grant apply-grant`.** The
> module has no `__main__`: the command imports it, ignores the argument and exits
> **0 having written nothing**. It reports success and grants nothing.

### 3e. Start the backend with the prepared-stage opt-in

```powershell
# the opt-in is a constructor argument, NOT an environment variable and NOT a
# caller flag: no request can turn it on
$StartBackend = @'
import os, sys, uvicorn
sys.path.insert(0, os.environ["CAI_ROOT"])
from backend.app.main import create_app

app = create_app(allow_prepared_integration_stage=True)
uvicorn.run(app, host="127.0.0.1",
            port=int(os.environ.get("CAI_PORT", "8000")))
'@
Set-Content -Path "$WorkRoot\run_backend.py" -Value $StartBackend -Encoding utf8
$env:CAI_PORT = "8000"
& "$BackendVenv\Scripts\python.exe" "$WorkRoot\run_backend.py"
```

Leave this process running in its own window. It serves the doctor/patient surface
and the internal AI endpoint the worker calls.

---

## 4. Manual path — one authorized assessment, one one-shot worker

The educational worker is **one-shot**: it accepts exactly one execution, completes
it, and shuts down. It is not a service and it is not reused. Each assessment
therefore gets its own worker process.

The worker needs `ai.packaging`, the backend storage layer and the ML stack, so it
runs from `$WorkerVenv`. It reaches the backend over loopback only.

```powershell
# 4a. verify the ORIGINAL signed bundle. It takes NO arguments - it reads its
#     inputs from the environment and REFUSES any argv (exit 2,
#     arguments_not_permitted), so do not pass paths on the command line.
Set-Location C:\cai\CardioAssist-AI
$env:CARDIOASSIST_LOCAL_TRUSTED_ROOT  = Split-Path $BundleRoot -Parent
$env:CARDIOASSIST_LOCAL_BUNDLE_DIR    = $BundleRoot
$env:CARDIOASSIST_LOCAL_HMAC_KEY_PATH = $SigningKey

& "$WorkerVenv\Scripts\python.exe" -m term1_ai_worker.verify_local_bundle
if ($LASTEXITCODE -ne 0) {
    Write-Error "bundle verification REFUSED (exit $LASTEXITCODE). Stop and report."
}
```

`term1_ai_worker/verify_local_bundle.py` is the reviewed artefact verifier in this
repository. It prints one JSON object and never prints local paths, key material or
artefact contents; a refusal is a fixed `{"status": "FAIL_CLOSED", "code": ...}`
body. It does **not** execute a model. Record its output verbatim.

```powershell
# 4b. run the one-shot worker through its own reviewed entry point
#     EducationalWorker is the one-shot server; admitted_context() performs
#     revision -> admission -> activation -> artifact in that order and refuses
#     before any bundle bytes are opened if they disagree.
$RunWorker = @'
import os, pathlib, sys
sys.path.insert(0, os.environ["CAI_ROOT"])
from ai.packaging import read_existing_local_signing_key
from backend.app.storage.database import Database
from backend.app.term1.timeutil import Clock
from term1_ai_worker import d4r1_educational_worker as worker_module

root = pathlib.Path(os.environ["CAI_ROOT"])
context = worker_module.admitted_context(
    database=Database(os.environ["CARDIOASSIST_DATABASE_URL"]),
    clock=Clock(),
    admission_path=pathlib.Path(os.environ["CAI_ADMISSION_PATH"]),
    signing_key=read_existing_local_signing_key(),
    bundle_dir=pathlib.Path(os.environ["CAI_BUNDLE_DIR"]),
    trusted_local_root=pathlib.Path(os.environ["CAI_BUNDLE_DIR"]).parent,
    deployment_id=os.environ["CAI_DEPLOYMENT_ID"],
    repo_root=root,
)
print("running revision:", context["running_revision"])
token = pathlib.Path(os.environ["CAI_TOKEN_PATH"]).read_text().strip()
server = worker_module.EducationalWorker(int(os.environ["CAI_WORKER_PORT"]),
                                         token, context)
print("worker listening on", server.server_address)
server.serve_forever()   # exits after the single execution it accepts
'@
Set-Content -Path "$WorkRoot\run_worker.py" -Value $RunWorker -Encoding utf8

$env:CAI_ADMISSION_PATH = "$WorkRoot\admission.json"
$env:CAI_BUNDLE_DIR     = $BundleRoot
$env:CAI_DEPLOYMENT_ID  = "<the deployment_id written in 3c>"
$env:CAI_TOKEN_PATH     = "$WorkRoot\worker.token"
$env:CAI_WORKER_PORT    = "8765"
& "$WorkerVenv\Scripts\python.exe" "$WorkRoot\run_worker.py"
```

```powershell
# 4c. submit ONE assessment through the application, then confirm the outcome
#     (use the normal doctor flow; the worker completes in its own process)
# 4d. assert exactly one durable result and the expected state
$Assert = @'
import os, sqlite3
path = os.environ["CARDIOASSIST_DATABASE_URL"].replace("sqlite:///", "", 1)
db = sqlite3.connect(path)
count = db.execute(
    "SELECT COUNT(*) FROM inference_result WHERE assessment_id = ?",
    (os.environ["ASSESSMENT_ID"],)).fetchone()[0]
print("results for this assessment:", count, "(must be exactly 1)")
print("assessment state:", db.execute(
    "SELECT status, review_state, review_version FROM assessment "
    "WHERE assessment_id = ?", (os.environ["ASSESSMENT_ID"],)).fetchone())

# D5-D: the durable evidence row must exist, in the SAME transaction as the result
evidence = db.execute(
    "SELECT COUNT(*) FROM a3_execution_evidence WHERE assessment_id = ?",
    (os.environ["ASSESSMENT_ID"],)).fetchone()[0]
print("durable evidence rows:", evidence, "(must be exactly 1)")
row = db.execute(
    "SELECT process_id, projected_at_monotonic_ns, execution_id "
    "FROM a3_execution_evidence WHERE assessment_id = ?",
    (os.environ["ASSESSMENT_ID"],)).fetchone()
if row:
    print("executing pid:", row[0], "(must be > 0, and the WORKER's pid)")
    print("monotonic instant:", row[1], "(must be > 0)")
    print("execution id length:", len(row[2]), "(must be 64)")
'@
Set-Content -Path "$WorkRoot\assert_result.py" -Value $Assert -Encoding utf8
$env:ASSESSMENT_ID = "<the assessment id>"
& "$BackendVenv\Scripts\python.exe" "$WorkRoot\assert_result.py"
```

The `process_id` in the evidence row must be the **worker's** PID, not the backend's
and not `0`. That is the point of the field: it is the process that executed. If it
is `0`, the run did not cross the D4 execution boundary and the evidence cannot
describe an execution.

---

## 5. OCR path — prepared-stage schema, isolated runtime, honest evidence

OCR carries its own authorization and is **not granted** by this runbook. Two
separate questions must be answered and reported separately:

* **Which extraction actually ran?** A PDF with a usable text layer can be read by
  `pdfminer.six` alone; that is a *parser / text-layer* extraction. Raster OCR
  requires `pypdfium2` to render pages **and** a working native Tesseract binary
  through `pytesseract`. Do not call the first one OCR.
* **Was the scope grant bound?** `a3_ocr_scope_grant` must be at `GRANTED` at
  intake, at dispatch, at completion, and must still be `GRANTED` when the result
  is read — a revocation in between withholds the result.

```powershell
# 5a. establish which extractor is available BEFORE submitting anything
$Probe = @'
import importlib.util, shutil, subprocess, sys
print("pdfminer.six:", bool(importlib.util.find_spec("pdfminer")))
print("pypdfium2   :", bool(importlib.util.find_spec("pypdfium2")))
print("pytesseract :", bool(importlib.util.find_spec("pytesseract")))
exe = shutil.which("tesseract")
print("tesseract binary on PATH:", exe or "MISSING")
if exe:
    try:
        out = subprocess.run([exe, "--version"], capture_output=True,
                             text=True, timeout=20)
        print("tesseract version:", (out.stdout or out.stderr).splitlines()[0])
    except Exception as error:
        print("tesseract probe failed:", type(error).__name__)
'@
Set-Content -Path "$WorkRoot\probe_ocr.py" -Value $Probe -Encoding utf8
& "$OcrVenv\Scripts\python.exe" "$WorkRoot\probe_ocr.py"
```

Record this output **verbatim**. It is the evidence that decides what you are
allowed to claim later.

```powershell
# 5b. only if 3d printed READY and the probe shows a text-layer or raster path:
#     submit input_mode = "ocr_confirmed" through the normal API.
#     NEVER expect a patient to type values the parser did not extract.
```

```powershell
# 5c. assert the scope stayed bound and that provenance is the CONFIRMED extraction
$OcrAssert = @'
import os, sqlite3
path = os.environ["CARDIOASSIST_DATABASE_URL"].replace("sqlite:///", "", 1)
db = sqlite3.connect(path)
print("scope grant:", db.execute(
    "SELECT state FROM a3_ocr_scope_grant WHERE singleton = 1").fetchone())
print("source_kind:", db.execute(
    "SELECT source_kind FROM assessment WHERE assessment_id = ?",
    (os.environ["ASSESSMENT_ID"],)).fetchone())
print("ocr_confirmed preserved through the result:", db.execute(
    "SELECT source_kind FROM inference_result WHERE assessment_id = ?",
    (os.environ["ASSESSMENT_ID"],)).fetchone())
'@
Set-Content -Path "$WorkRoot\assert_ocr.py" -Value $OcrAssert -Encoding utf8
& "$BackendVenv\Scripts\python.exe" "$WorkRoot\assert_ocr.py"
```

**Honesty requirement.** In the report, state exactly one of:

* `EXTRACTION=PDF_TEXT_LAYER` — `pdfminer.six` parsed an embedded text layer;
  **no raster OCR ran**, and Tesseract availability is irrelevant to this run;
* `EXTRACTION=RASTER_TESSERACT` — pages were rendered and Tesseract produced the
  text; include the exact `--version` string;
* `EXTRACTION=NOT_ESTABLISHED` — nothing was extracted and no OCR claim is made.

Do not write "OCR ran" when a text layer was parsed. Do not claim Tesseract when
the binary was missing.

---

## 6. Patient Display B — the route exists now, and stays CLOSED until you grant it

**Changed in D5-D §5.** There IS now a served patient scientific read:

```
GET /v1/me/assessments/{assessment_id}/scientific-read?language=en|ar-EG
```

It answers with one of exactly two documents (the documented two-arm union):

| arm | when | `scientific_read_arm` | `schema_version` |
| --- | --- | --- | --- |
| **A** | default, and after ANY authorization or evidence failure | `A_STATUS_ONLY` | `...explanation_patient/v1` |
| **B** | every gate passes | `B_PATIENT_B_SCIENTIFIC_RESEARCH_PRESENTATION` | `...explanation_patient_b/v2` |

`PATIENT_DISPLAY_B` remains **NOT_AUTHORIZED** in every disposition this procedure
carries. The route existing is not the grant. Arm A is what you get, and it is a
correct, complete answer: `presentation_status = PATIENT_DISPLAY_UNAUTHORIZED`,
`patient_display_state = STATUS_ONLY`.

### 6a. Verify arm A is what an ordinary deployment serves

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
print("arm:", body.get("scientific_read_arm"))
print("presentation_status:", body.get("presentation_status"))
print("patient_display_state:", body.get("patient_display_state"))
assert body["scientific_read_arm"] == "A_STATUS_ONLY", body["scientific_read_arm"]
assert body["presentation_status"] == "PATIENT_DISPLAY_UNAUTHORIZED"
assert body["patient_display_state"] == "STATUS_ONLY"
serialized = json.dumps(body)
for leaked in ("research_output", "shap_json", "lime_json", "model_id",
               "result_id", "attempt_id", "calibrated_log_odds"):
    assert leaked not in serialized, leaked
print("ARM A VERIFIED: status-only, no doctor payload, no internal identifiers")
'@
Set-Content -Path "$WorkRoot\assert_patient_a.py" -Value $PatientAssert -Encoding utf8
& "$BackendVenv\Scripts\python.exe" "$WorkRoot\assert_patient_a.py"
```

Record `PATIENT_DISPLAY_B=STILL_DENIED` with that output. Also confirm the
**non-enumeration** property, which is what stops the route being an oracle:

```powershell
# the same request against an assessment that is not yours, and against an id that
# does not exist, must be BYTE-IDENTICAL
# (use a second registered patient's token for the first)
```

### 6b. IF — and only if — you are separately authorized to grant B

This procedure does **not** grant it, and nothing in it should be read as granting
it. If a separate authorization exists, the operator procedure is a Python call
inside a write transaction, exactly like the OCR grant:

**Use the canonical executable procedure.** This grant is bound to ONE exact
`(assessment, snapshot, result)` triple, so it cannot be issued before the assessment
exists — the CLI takes only the assessment id and reads the other two from the
database rather than inventing them.

```powershell
$Eligible = Read-Host "Paste the assessment_id of the COMPLETED assessment you are granting"

# read-only: confirms eligibility and shows the exact triple, grants nothing
& "$BackendVenv\Scripts\python.exe" scripts\term1_operate.py patient-b-status `
    --assessment-id $Eligible

& "$BackendVenv\Scripts\python.exe" scripts\term1_operate.py patient-b `
    --assessment-id $Eligible `
    --confirm "I grant Patient Display B for this exact assessment, snapshot and result on this local deployment only." `
    --audit "$WorkRoot\audit.jsonl"
if ($LASTEXITCODE -ne 0) { throw "PATIENT DISPLAY B GRANT FAILED (exit $LASTEXITCODE). STOP." }
```

> **Do not run `python -m backend.app.term1.patient_b_scope apply-grant`.** Same
> defect as the OCR module: no `__main__`, so it exits 0 having written nothing.

The underlying call refuses (`PatientBGrantRefused`) unless the table exists, the
activation is fully pinned, and the running checkout IS the revision the grant names.
Then re-run 6a and expect **arm B**:

```powershell
# after a successful grant, arm B additionally requires verified durable D4 evidence
# for THAT result. If evidence is absent the route still answers arm A — the grant is
# necessary, not sufficient, and it must never alone produce a scientific narrative.
```

Report `PATIENT_DISPLAY_B=GRANTED_AND_VERIFIED` **only** if arm B came back with
`patient_display_state = SCIENTIFIC_RESEARCH_ONLY`. Anything else is
`PATIENT_DISPLAY_B=STILL_DENIED`.

> **Do not grant B for a fabricated fixture and report it as a working patient
> display.** IBEE pins GENUINE to the real D-047 identity, so a fabricated artifact
> yields arm A by design. Arm B on a fabricated artifact would mean the evidence
> checks were bypassed.

---

## 7. The one-shot worker — read this before the second assessment

`EducationalWorker` serves **exactly one execution**. After a successful response it
schedules `server.shutdown` on a 0.25 s timer, and it refuses a second concurrent
claim with `single_execution_claimed`. That is the isolation property: one execution
per process, so an execution cannot observe another's state.

Consequences for this procedure:

* a worker you started is **consumed** by the first assessment that reaches it;
* the **second** assessment needs a **fresh** worker on the **same port**, because the
  backend's dispatch environment names that port;
* if you submit a second assessment without restarting the worker, it terminates
  `INFERENCE_UNAVAILABLE / real_ai_not_authorized` — that is correct behaviour, not a
  bug, and the runbook's job is to avoid it.

Use the same worker launcher for every assessment, exactly as §4 does for the first
one. Do not "fix" a consumed worker by restarting the backend instead: the app does
not need restarting, only the worker does.

---

## 8. What to report back

One document, with every item either answered or marked `NOT_ESTABLISHED`:

1. every §0 answer, with a per-item verdict against `EVIDENCE.md`;
2. the D4 archive hash, and confirmation the evidence tree was not modified;
3. the new database path, its head revision, and the table inventory before and
   after §3;
4. the exact `(commit, tree)` pair, and the empty `git status --porcelain` output;
5. the manual path: result count (exactly 1), `status`/`review_state`, and the
   evidence row's `process_id` and `projected_at_monotonic_ns`;
6. the OCR probe output verbatim, plus one of the three `EXTRACTION=` statements;
7. the OCR scope state at intake and at read, and whether any revocation occurred;
8. `PATIENT_DISPLAY_B=STILL_DENIED` (or the §6b outcome) with the patient read's
   assertions, including the non-enumeration pair;
9. the patient scientific read's **arm** for both languages, and the
   `schema_version` you actually received;
10. an explicit list of everything that did not match, and everything you refused to
    repair.

**Never claim genuine model execution, genuine OCR, clinical validity, or an
authorized Patient Display B.** State exactly what ran, in which process, from
which revision.

---

## 9. Doors this procedure does not open

```
MERGE=HOLD
OWNER_LOCAL_EVIDENCE=UNTOUCHED
ORIGINAL_MODEL_EXECUTION_IN_ARENA=NOT_RUN
OCR_OPERATIONAL_AUTHORIZATION=NOT_GRANTED
PATIENT_DISPLAY_B=NOT_AUTHORIZED
A3=NOT_AUTHORIZED
CLINICAL_USE=NOT_AUTHORIZED
```

Running this procedure produces evidence for a future decision. It is not one.
