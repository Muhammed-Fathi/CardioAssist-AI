# D5-B03 — genuine owner-local OCR evidence runbook

**Status: OWNER-EXECUTED PROCEDURE. NOT RUN in Arena.** Arena has no Tesseract
binary, so nothing here was executed and no genuine OCR is claimed by D5-B.

This runbook **reuses** the accepted installation. It does not reinstall, rebuild,
re-ACL, reset or retrain anything. If a step finds a prerequisite missing, **stop
and report** — do not install.

Companion documents (read, do not duplicate):
* `backend/app/term1_c2_documents/WINDOWS_OCR_WORKER_RUNBOOK.md` — accounts, DACL,
  reparse safety, strict environment
* `backend/app/term1_c2_documents/EVIDENCE.md` — the prior genuine-run record
* `backend/requirements-ocr-worker.txt` — the pinned imaging stack

---

## 0. What this proves, and what it does not

**Proves:** the existing isolated runtime is intact; the pinned Tesseract version;
that the genuine engine extracts the five panel fields from the approved
fabricated fixture; that the patient-confirmed draft persists with its digest and
per-field provenance; and that the assessment is then *ready* for authorized
inference.

**Does not prove, and must not be read as:** any clinical validity, any real
patient data, any model execution, or OCR inference authorization. The final
authorized-inference step is a **separate, later approval** (§7).

## 1. Existing runtime identity and survival

Do not reconfigure. Observe and record only.

```powershell
# 1a. The dedicated worker environment still exists
Test-Path .venv-ocr-worker\Scripts\python.exe

# 1b. The pinned imaging stack is present and unchanged
.venv-ocr-worker\Scripts\python -m pip list |
  Select-String "pdfminer.six|pypdfium2|Pillow|pytesseract"

# 1c. The native Tesseract binary and its traineddata
& "C:\...\tesseract.exe" --version
& "C:\...\tesseract.exe" --list-langs
```

Record: the four pinned versions from (1b) and the exact Tesseract version string
from (1c). Expected per `EVIDENCE.md`: Tesseract **5.4.1**, `pdfminer.six
20250506`, `pypdfium2 4.30.0`, `Pillow 11.2.1`, `pytesseract 0.3.13`.

**Stop condition:** any version different from `EVIDENCE.md`, or a missing
binary, or `eng.traineddata` absent. Report; do not reinstall.

## 2. Worker account and isolation

```powershell
# 2a. The two accounts still exist and are distinct
Get-LocalUser cai-backend, cai-ocr |
  Select-Object Name, Enabled, LastLogon

# 2b. The OCR account cannot read the backend's secrets or the AI bundle
#     (run as cai-ocr; every one of these MUST fail)
Get-Content <backend secrets path>\pepper.bin              # expect: denied
Get-Content <ai bundle root>\manifest.json                 # expect: denied
Test-Path <database path>                                  # expect: denied/open fails

# 2c. The private document root DACL is still protected and non-broad
icacls <private doc root>
```

Record the `icacls` output and the result of each (2b) probe. **Stop condition:**
any (2b) probe SUCCEEDS, or `icacls` shows a broad principal. That is an isolation
regression and must be reported, not patched here.

## 3. Supported fabricated fixture identity

Use only the approved fixture, and record its digest.

```powershell
Get-FileHash <fixtures>\resting_text.pdf -Algorithm SHA256
Get-FileHash <fixtures>\resting_raster.pdf -Algorithm SHA256
```

Expected SHA-256 **first 16** per `EVIDENCE.md`:
`resting_text.pdf` → `636377381872fea6`; `resting_raster.pdf` →
`dea8eff2c87dd78e`.

**Stop condition:** either digest is not in the fixture manifest allowlist. The
worker refuses non-allowlisted bytes by design; do not work around it.

## 4. Genuine extraction of the five fields

Run the worker normally (existing account, existing environment allowlist).

```powershell
# 4a. Start the OCR worker as cai-ocr, with ONLY its allowlisted environment.
#     Its own verify_sanitized_env refuses anything else — that refusal is the
#     isolation guarantee, not an obstacle.
$env:CARDIOASSIST_OCR_IPC_TOKEN = "<existing token>"
$env:CARDIOASSIST_PRIVATE_DOC_DIR = "<private doc root>"
$env:CARDIOASSIST_TESSERACT_CMD = "<tesseract.exe>"
$env:TESSDATA_PREFIX = "<tessdata>"
.venv-ocr-worker\Scripts\python -m backend.app.term1_c2_documents.worker --port 8765
```

Then, through the real HTTP surface as the synthetic demo patient:

1. `POST /v1/me/documents` (multipart) with `resting_raster.pdf` —
   `document_kind=RESTING_CARDIAC_DEMO_REPORT`,
   `fixture_template_id=CAI-DEMO-RESTING-CARDIAC-REPORT-V1`.
2. `POST /v1/me/documents/{document_id}/extract`.
3. `GET /v1/me/documents/{document_id}/extraction`.

Record from (3): `extraction_mode` (must be `RASTER_OCR` for this fixture, proving
the engine ran rather than the text-layer path), `engine_name`, `engine_version`,
`template_id`, and the five parsed values.

Expected per `EVIDENCE.md`: `age 54, sex 1, cp 2, trestbps 130, restecg 0`, mean
OCR confidence ≈ `0.925`.

**This is the decisive evidence.** A `PDF_TEXT` mode, or `engine_name` /
`engine_version` that is not genuine Tesseract, means the engine did **not**
execute — record that plainly rather than accepting the values.

## 5. Editable draft and explicit patient confirmation

1. Review the draft. Confirm the patient *edits* the draft if a value is wrong —
   the point is that the patient, not the engine, decides.
2. `POST /v1/me/documents/{document_id}/confirm` with exactly the seven required
   fields, including `confirm_fabricated_demo_inputs`.
3. Record from the response: `extraction_id`, `extraction_version`,
   `confirmed_values_sha256`, `extraction_status` (must be
   `CONFIRMED_BY_PATIENT`), `confirmed_at`.

**Note:** patient confirmation establishes *data provenance*. It is **not**
clinician verification and confers no clinical validity.

## 6. Durable confirmation and provenance

Prove the persisted state, not just the response:

```powershell
sqlite3 <database> "SELECT extraction_id, extraction_version, is_confirmed,
  confirmed_values_sha256, extraction_status, confirmed_at
  FROM document_extraction WHERE document_id='<id>';"

sqlite3 <database> "SELECT field_name, confirmed_value_json, unit,
  field_provenance FROM extraction_field
  WHERE extraction_id='<extraction_id>' ORDER BY field_name;"
```

Assert:
* `is_confirmed = 1`, `extraction_status = 'CONFIRMED_BY_PATIENT'`, non-null
  digest and timestamp (the CHECK constraint makes any other combination
  impossible);
* every field's `field_provenance = 'OCR_EXTRACTED_PATIENT_CONFIRMED'`;
* **the two provenance vocabularies stay distinct** — the document layer uses
  `OCR_EXTRACTED_PATIENT_CONFIRMED`; the assessment snapshot layer will use
  `ocr_confirmed`. Never conflate them.

Then prove immutability: re-run the same confirm and expect a conflict, and
attempt an `UPDATE` on the confirmed row and expect the trigger to refuse.

## 7. Readiness for authorized OCR inference — STOP LINE

At this point the extraction is confirmed, durable and provenance-bound. That is
the end of what D5-B03 authorizes.

**Do NOT submit an `input_mode = "ocr_confirmed"` assessment.** It is refused by
`403 ocr_inference_not_authorized`, and that refusal is correct. Turning it into
an authorized path requires, in order:

1. Central ratification of the decision text in `OCR_AUTHORIZATION_SCOPE.md` §2;
2. approval and implementation of the `a3_ocr_scope_grant` table (§3);
3. a revision-bound OCR grant for **one** reviewed revision;
4. separate approval to run the model against OCR-sourced input.

## 8. Report back

Return, as one document: the four pinned versions, the Tesseract version string,
the `icacls` output, the three isolation probes, both fixture digests, the
extraction record (`extraction_mode`, engine identity, five values, mean
confidence), the confirmation record including `confirmed_values_sha256`, the
`extraction_field` provenance rows, and the two immutability refusals.

State explicitly whether genuine raster OCR executed. If it did not, say so — a
parser-fixture result is not OCR evidence.
