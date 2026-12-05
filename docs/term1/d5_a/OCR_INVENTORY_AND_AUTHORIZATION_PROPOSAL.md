# D5-A04 — OCR inventory and the proposed narrow authorization scope

**Status: INVENTORY COMPLETE. `OCR_INFERENCE=NOT_AUTHORIZED` — UNCHANGED.**

This document does not authorize anything. It inventories what exists, states
exactly what was verified in Arena versus what only the owner can verify, and
proposes a **narrow** scope for Central to accept or reject.

---

## 1. What exists

`backend/app/term1_c2_documents/` — 6,924 lines across the package:

| module | role |
| --- | --- |
| `ocr_engine.py` | real engine driver: subprocess boundary, per-page timeout, total deadline, `tesseract --version` probe |
| `template_parser.py` | fixed-template field extraction → typed values |
| `parser_process.py` | isolated parser process invocation |
| `worker.py` / `worker_client.py` | isolated loopback worker IPC (`POST /internal/ocr/v1/extract`) |
| `windows_launch_worker.py` | runbook-driven Windows launcher under a separate OS account |
| `models.py` | `document_extraction` + `extraction_field` with confirmation constraints |
| `admission.py` / `storage.py` / `triggers.py` / `audit.py` | admission, content-addressed storage, immutability triggers, audit |
| `fixture_generation.py` / `fixture_manifest.py` / `fixtures/` | fabricated demo reports |

**Isolation design** (`EVIDENCE.md`, `WINDOWS_OCR_WORKER_RUNBOOK.md`): the engine
runs in `.venv-ocr-worker` under a separate unprivileged OS account; the backend
never imports an imaging library and never runs OCR in-process.

## 2. The refusal, and why it stays

`backend/app/term1/assessments.py:654`:

```python
if input_mode == constants.INPUT_MODE_OCR_CONFIRMED:
    # EXC-TERM1-OCR-DEMO-V1 and A3 remain PENDING (SAFE_SCOPE gate).
    raise api_error("ocr_inference_not_authorized")
```

**Not touched.** It is the authorization boundary, not an implementation gap.
D5-A04's instruction is explicit: do not remove the refusal, do not authorize.
There is also no code path that could bypass it: `input_mode` is validated by
strict XOR, `ocr_source` must be `null`, and `panel_input` must be present for
manual mode.

## 3. Genuine execution versus parser fixtures — verified distinction

| claim | Arena status | evidence |
| --- | --- | --- |
| real engine executed on fabricated reports | **OWNER-ONLY** | `EVIDENCE.md` records Tesseract 5.4.1, pdfminer 20250506, pypdfium2 4.30.0, Pillow 11.2.1, pin 200 DPI, with per-file SHA-256 first-16, mode, engine, mean confidence and extracted values for all 10 allowlisted fixtures |
| `tesseract` binary present in Arena | **NO** | `which tesseract` → not installed |
| upload / list / read / content / extract / extraction / confirm routes exist and are wired | **YES** | `api.py` DOC1–DOC7, each with `handler.authenticate` + `Idempotency-Key` |
| confirmation is patient-explicit and constraint-enforced | **YES** | `ck_document_extraction_confirmation`: `is_confirmed=1` requires `confirmed_values_sha256`, `confirmed_at` and `extraction_status='CONFIRMED_BY_PATIENT'` — all-or-nothing at the DB level |
| DOC7 refuses missing mappings and unknown keys | **YES** | `api.py` requires exactly 7 fields, no silent `{}` defaulting |
| extraction is immutable once bound | **YES** | `triggers.py` immutability triggers, asserted by `test_c2_document_lifecycle.py` |

So: **the parser/fixture half is proven in Arena; the genuine-OCR half is proven
by the owner's local evidence and cannot be re-proven here.** Any D5-A statement
about genuine OCR extraction is owner-evidence, not Arena-executed.

## 4. The template and its contract

`CAI-DEMO-RESTING-CARDIAC-REPORT-V1` (`constants.TEMPLATE_RESTING`). The five
typed fields are the panel's five features: `age`, `sex`, `cp`, `trestbps`,
`restecg` — the same `FEATURE_ORDER` the model and IBEE use.

## 5. Proposed narrow OCR → inference authorization scope

Proposed only. Central may accept, narrow or reject; **nothing here is enabled by
D5-A** and all of it presumes `EXC-TERM1-OCR-DEMO-V1` ratification *and* `A3`
activation, both of which remain pending.

1. **Template identity** — `template_id` must equal `TEMPLATE_RESTING` exactly;
   any other template → `422 validation_failed`, no partial acceptance.
2. **Document ownership** — the `document_id` must belong to the authenticated
   patient, be bound to the *same* `assignment_id` under assessment, and have an
   `OCR_SOURCE_REPORT` binding. Cross-patient or cross-assignment → the existing
   non-enumerating `404`.
3. **Confirmed draft binding** — accept only `is_confirmed = 1` at the exact
   `extraction_version` named by the caller; stale or unconfirmed versions →
   `409 extraction_version_conflict`. The confirmed values are read **from the
   DB rows**, never from the request body (zero caller replacement).
4. **Five-field normalization** — the confirmed inputs must map onto the panel's
   five features with units and `missing_reasons`; an unparseable or
   out-of-domain value is a validation failure, not a silent coercion.
5. **Source-kind preservation** — `source_kind` must be
   `synthetic_demo_ocr_confirmed` and the snapshot provenance must record
   `ocr_confirmed` per field, so the IBEE adapter and the evidence-class label
   stay truthful. The D5-A adapter already asserts exactly this.
6. **Input validation / missingness** — reuse the existing manual-mode validators
   unchanged; `missing_reasons` must cover every null feature; a result may not
   be produced from an incomplete input set.
7. **Patient confirmation ≠ clinician verification** — patient confirmation
   establishes *data provenance*, not scientific or clinical validity. It must
   never set `serving_eligibility` beyond `RESEARCH_ONLY` or
   `clinical_use_authorized = True`.
8. **Failure and tamper handling** — a digest mismatch, a mutated confirmed row,
   a replayed extraction, or a trigger violation fails closed with the existing
   conflict codes; nothing degrades to manual-mode inference.
9. **Worker and activation bindings** — the existing worker identity, pinned
   model revision, deployment row and publication grant all apply unchanged; OCR
   adds a document binding, never a bypass of the activation gate.
10. **Operational test procedure** — an iterative test-only iteration on
    fabricated reports must show, per iteration: engine version string, fixture
    SHA-256, mean OCR confidence, the five extracted values, the patient
    confirmation receipt, the persisted `confirmed_values_sha256`, the snapshot
    `source_kind`, and the IBEE human-readable output — with the process model
    and `source_kind` labelled on every receipt.

**Explicitly out of scope even if ratified:** real patient documents, any
template other than `TEMPLATE_RESTING`, OCR-driven patient display, and any
change to `serving_eligibility` or `clinical_use_authorized`.

## 6. What D5-A actually changed here

**Nothing.** No OCR file, route, trigger, template, test or refusal was modified.
The only D5-A work touching OCR is this inventory.
