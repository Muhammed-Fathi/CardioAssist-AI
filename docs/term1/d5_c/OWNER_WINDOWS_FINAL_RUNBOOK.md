# D5-C §11 — consolidated Windows runbook for the next reviewed candidate

**Status: OWNER-EXECUTED PROCEDURE. NOT RUN. Nothing here was executed in Arena,
and no owner-local transition is authorized by this document.**

This runbook prepares the **next** reviewed integrated candidate. It reuses
everything that already exists and installs nothing.

Companion documents (read, do not duplicate):
* `backend/app/term1_c2_documents/WINDOWS_OCR_WORKER_RUNBOOK.md` — accounts, DACL, isolation
* `docs/term1/d5_b/GENUINE_OCR_OWNER_RUNBOOK.md` — the genuine OCR evidence procedure
* `term1_ai_worker/d4r1_educational_activation.py` — the activation resolver and its pins

---

## 0. First: establish survival and identity. Do not skip to §4.

The whole point of this section is to find out whether the previous environment
still exists **before** planning any execution. If a prerequisite is missing,
**stop and report**. Do not reinstall, rebuild, re-ACL, retrain or "repair".

```powershell
# 0a. the standalone Python runtime used for the educational worker
Test-Path <existing worker venv>\Scripts\python.exe
<existing worker venv>\Scripts\python --version

# 0b. the OCR worker environment and its pinned imaging stack
Test-Path <existing ocr venv>\Scripts\python.exe
<existing ocr venv>\Scripts\python -m pip list |
  Select-String "pdfminer.six|pypdfium2|Pillow|pytesseract"

# 0c. the native Tesseract binary (record the EXACT version string)
& "<tesseract>\tesseract.exe" --version
& "<tesseract>\tesseract.exe" --list-langs

# 0d. the original model bundle is intact and still carries its manifest
Test-Path "<bundle root>\manifest.json"
Get-FileHash "<bundle root>\manifest.json" -Algorithm SHA256

# 0e. the existing signing key is present and unchanged
Test-Path "<signing key path>"
Get-FileHash "<signing key path>" -Algorithm SHA256

# 0f. the backend environment
<backend venv>\Scripts\python --version

# 0g. the OCR worker account still exists and is still isolated
Get-LocalUser cai-backend, cai-ocr | Select-Object Name, Enabled
icacls "<private doc root>"
```

Record every answer. **Comparison basis:**
`backend/app/term1_c2_documents/EVIDENCE.md` holds the previously recorded pins
(Tesseract 5.4.1, `pdfminer.six 20250506`, `pypdfium2 4.30.0`, `Pillow 11.2.1`,
`pytesseract 0.3.13`).

**Stop conditions — report, do not fix:**
* any version differs from `EVIDENCE.md`;
* any path is missing;
* the bundle manifest hash is not the recorded one;
* the signing key hash is not the recorded one;
* `icacls` shows a broad principal, or the DACL is no longer protected.

## 1. Preserve the existing D4-R4 evidence

The successful D4-R4 database and every earlier artifact stay exactly where they
are. This runbook does not touch them.

```powershell
# 1a. copy (never move) the D4-R4 database to a dated archive
Copy-Item "<d4r4 database>" "<archive>\d4r4-<date>.sqlite3"
Get-FileHash "<archive>\d4r4-<date>.sqlite3" -Algorithm SHA256

# 1b. record the existing evidence directory listing
Get-ChildItem "<evidence root>" -Recurse | Select-Object FullName, Length, LastWriteTime
```

**The new candidate uses a SEPARATE, NEW database.** Reusing the D4-R4 database
would silently reuse its old grant, which is exactly what Central prohibited.

## 2. Create the new candidate database

```powershell
$env:CARDIOASSIST_DATABASE_URL = "sqlite:///<new candidate database>"
<backend venv>\Scripts\python -m alembic upgrade head
```

Confirm the head is the operative revision and that the A3/OCR tables are
**absent** (they are prepared-stage only and must not be promoted):

```powershell
<backend venv>\Scripts\python - <<'PY'
import sqlite3, os
db = sqlite3.connect(os.environ["CARDIOASSIST_DATABASE_URL"].replace("sqlite:///",""))
tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
print("head tables:", len(tables))
for absent in ("a3_publication_grant", "a3_ocr_scope_grant"):
    print(absent, "->", "UNEXPECTEDLY PRESENT" if absent in tables else "absent (correct)")
PY
```

## 3. Bind the new candidate to THIS reviewed revision

The application now refuses to serve a scientific result unless the running
checkout matches the activation's pins (see
`RUNNING_REVISION_BINDING.md`). So the activation must be written **from the
checkout you are about to run**, not copied from an earlier record.

```powershell
cd <the exact reviewed checkout>
git rev-parse HEAD
git rev-parse "HEAD^{tree}"
git status --porcelain      # MUST be empty: a dirty tree is refused
```

Record that `(commit, tree)` pair. It is the revision this candidate binds.

> **Note:** the running-revision binding verifies the *checkout*, not a build.
> A checkout modified after the fact would not be detected. This limitation is
> documented in `RUNNING_REVISION_BINDING.md` and is accepted for the bounded
> local deliverable.

## 4. Manual path — one authorized assessment per execution

The educational worker is **one-shot**: it completes one assessment then exits.
Each authorized assessment therefore needs its own correctly bound execution.
This is the existing design; do not weaken it by reusing one worker run.

```powershell
# 4a. start a FRESH worker for this assessment
.\scripts\run_educational_worker.ps1 `
    -AssessmentId <id> -AttemptId <id> -WorkerId <id> -FenceToken <token>

# 4b. the worker executes, builds its receipt, and completes exactly once
# 4c. confirm ONE immutable result and PENDING_REVIEW / NOT_REVIEWED
```

Assert afterwards:

```powershell
<backend venv>\Scripts\python - <<'PY'
import sqlite3, os
db = sqlite3.connect(os.environ["CARDIOASSIST_DATABASE_URL"].replace("sqlite:///",""))
row = db.execute(
  "SELECT COUNT(*) FROM inference_result WHERE assessment_id=?",
  (os.environ["ASSESSMENT_ID"],)
).fetchone()[0]
print("results for this assessment:", row, "(must be exactly 1)")
print(db.execute(
  "SELECT status, review_state FROM assessment WHERE assessment_id=?",
  (os.environ["ASSESSMENT_ID"],)
).fetchone(), "(expect PENDING_REVIEW, NOT_REVIEWED)")
PY
```

## 5. OCR path

The OCR path requires the durable OCR scope, which is **not ratified**. Until
Central ratifies `EXC-TERM1-OCR-DEMO-V1` and approves the `a3_ocr_scope_grant`
table:

* do **not** apply the candidate migration to a real deployment;
* do **not** submit `input_mode = "ocr_confirmed"` outside a disposable database;
* record the genuine OCR evidence only via
  `docs/term1/d5_b/GENUINE_OCR_OWNER_RUNBOOK.md` §4–§6.

When ratification arrives, the sequence is:

```powershell
# 5a. genuine extraction of the five fields (GENUINE_OCR_OWNER_RUNBOOK §4)
# 5b. patient confirmation, editable draft (§5)
# 5c. durable confirmation + provenance (§6)
# 5d. THEN submit input_mode=ocr_confirmed with the concrete extraction identity
```

## 6. What to report back

One document containing:

1. every §0 answer, with the comparison verdict against `EVIDENCE.md`;
2. the D4-R4 archive hash and the untouched-evidence listing;
3. the new database path, head revision, and confirmation that both A3 tables
   are absent;
4. the exact `(commit, tree)` the candidate is bound to, plus a clean `git status`;
5. the manual-path result count (exactly 1), assessment status and review state;
6. for OCR, whether **genuine raster** OCR executed (`extraction_mode`,
   engine identity) and the confirmed-values digest;
7. an explicit statement of anything that did not match, or that you refused to
   repair.

**Do not claim genuine model execution, genuine OCR, or clinical validity.**
State exactly what ran.

## 7. Doors this runbook does NOT open

`OCR_INFERENCE=NOT_AUTHORIZED`, `PATIENT_DISPLAY_B=NOT_AUTHORIZED`,
`A3=NOT_AUTHORIZED`, `B=NOT_AUTHORIZED`, `MERGE=HOLD`. Running this procedure
produces evidence for a future decision; it does not constitute one.
