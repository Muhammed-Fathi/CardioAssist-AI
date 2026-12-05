# Screenshot index — Term 1 bilingual dashboard

Every image here was produced by `scripts/capture_screenshots.py` against a live
`streamlit run app.py` (headless Chromium 158, viewport 1440 × 1000, page height
adapted per screen). `CAPTURE_REPORT.json` records the result of that run:
**captured 31 · failed 0 · console errors 0**, against IBEE-R1
`6ca8f60e15049e4ee7b8e7069814940ec0eac166`.

Nothing in this folder is hand-edited. To regenerate:

```bash
cd delivery/term1-dashboard
streamlit run app.py --server.address 0.0.0.0 --server.port 8501 --server.headless true &
python scripts/capture_screenshots.py --url http://127.0.0.1:8501 --chromium /path/to/chrome
```

Read together with `docs/term1/dashboard/DASHBOARD_HANDOFF_UI01_UI04.md` §3
(screen inventory) and `docs/term1/dashboard/DASHBOARD_HANDOFF_UI_R1.md`
(verification, evidence classes, transport split).

## Patient role

| # | File | Language / dir | Screen | What it shows |
| - | --- | --- | --- | --- |
| 01 | `01_patient_overview_en.png` | en · LTR | overview | Greeting, `STATUS_ONLY` status card, next step, lifecycle stepper |
| 02 | `02_patient_overview_ar.png` | ar-EG · RTL | overview | Same screen mirrored: sidebar right, Arabic copy right-aligned, digits Latin |
| 03 | `03_patient_new_assessment_en.png` | en · LTR | new_assessment | The five-field panel with units and codebook, validation copy |
| 04 | `04_patient_new_assessment_ar.png` | ar-EG · RTL | new_assessment | Panel in Arabic; `years` / `mmHg` stay Latin |
| 05 | `05_patient_assessments_en.png` | en · LTR | assessments | Status-only list + selected detail card (selector drives both) |
| 06 | `06_patient_review_status_en.png` | en · LTR | review | Review state `NOT_REVIEWED` with the "not accepted" banner |
| 07 | `07_patient_assessments_ar.png` | ar-EG · RTL | assessments | Arabic list + detail |
| 08 | `08_patient_documents_ocr_en.png` | en · LTR | documents | Synthetic upload, fabricated report page, extraction draft with per-field provenance |
| 09 | `09_patient_documents_ocr_ar.png` | ar-EG · RTL | documents | Same intake in Arabic; provenance quotes stay as recorded |
| 10 | `10_patient_messages_en.png` | en · LTR | messages | Doctor message + delivery state |
| 11 | `11_patient_messages_ar.png` | ar-EG · RTL | messages | Arabic messages |
| 12 | `12_patient_history_en.png` | en · LTR | history | Status-only chronological history |
| 13 | `13_patient_enrolment_ar.png` | ar-EG · RTL | auth | Registration tab with access-code field and assigned-doctor card |

## Doctor role

| # | File | Language / dir | Screen | What it shows |
| - | --- | --- | --- | --- |
| 14 | `14_doctor_dashboard_en.png` | en · LTR | dashboard | Assignment card, metrics, assessment table (`PENDING_REVIEW`) |
| 15 | `15_doctor_dashboard_ar.png` | ar-EG · RTL | dashboard | Arabic doctor dashboard |
| 16 | `16_doctor_assessment_en.png` | en · LTR | assessment | Immutable snapshot + hashes, manual provenance, fabricated report page |
| 17 | `17_doctor_assessment_ar.png` | ar-EG · RTL | assessment | Arabic assessment detail |
| 18 | `18_doctor_scientific_en.png` | en · LTR | scientific | Score dial 0–1, raw/calibrated log-odds, grouped signed SHAP with the frozen magnitude definition, five feature cards, LIME `CERTIFIED`, calibration, dispersion, limitations |
| 19 | `19_doctor_scientific_ar.png` | ar-EG · RTL | scientific | Same payload in Arabic; every number identical |
| 20 | `20_doctor_scientific_withheld_en.png` | en · LTR | scientific (`withheld`) | LIME `WITHHELD_QUALITY_NOT_MET` — no bars, no substitute weights |
| 21 | `21_doctor_scientific_abstained_ar.png` | ar-EG · RTL | scientific (`abstained`) | `SCIENTIFIC_RESULT_UNAVAILABLE`: no score, no SHAP, no LIME |
| 22 | `22_doctor_scientific_ocr_en.png` | en · LTR | scientific (`ocr`) | `ocr_confirmed` provenance card beside the full scientific result |
| 23 | `23_doctor_review_en.png` | en · LTR | review | Simulated decision, rationale, educational follow-up preview |
| 24 | `24_doctor_review_ar.png` | ar-EG · RTL | review | Arabic review screen |
| 25 | `25_doctor_notifications_en.png` | en · LTR | notifications | Notification feed, design reference |
| 26 | `26_doctor_history_en.png` | en · LTR | history | Durable-history shape, design reference |

## Reviewer areas

| # | File | Language / dir | Area | What it shows |
| - | --- | --- | --- | --- |
| 27 | `27_design_gate_en.png` | en · LTR | design gate | The acknowledgement gate in front of the design study |
| 28 | `28_design_study_ar.png` | ar-EG · RTL | design study | Proposed Patient B in Arabic: 0–1 research score, overall explanation, five feature cards, LIME status, provenance, review state, parity block |
| 31 | `31_patient_b_study_en.png` | en · LTR | design study | The same proposed Patient B study in English, with `activation_status = PATIENT_DISPLAY_B_NOT_AUTHORIZED` visible |
| 29 | `29_reviewer_evidence_en.png` | en · LTR | evidence | Pin audit (12 IBEE files, live SHA-256), evidence classes, capability matrix, D5-C dependencies, derived manifest |
| 30 | `30_reviewer_evidence_ar.png` | ar-EG · RTL | evidence | Same audit in Arabic |

## Reading notes

- Captures 02, 04, 09, 13, 15, 17, 19, 21, 24, 28 and 30 are the Arabic set:
  eleven shots exercise the RTL layout end to end. `CAPTURE_REPORT.json` records
  `"direction": "rtl"` and the checked sidebar label for each, which is the
  readiness signal the harness waits on (nav labels differ from screen headings by
  design, and English text is not usable as a wait condition in RTL).
- 18/19 and 22 are tall pages (≈5,000 px) because the scientific result is long;
  28 and 31 are ≈3,700 px because the Patient B study is long;
  the harness grows the viewport rather than truncating the page.
- The Arabic shots render correctly only when an Arabic-capable font is installed
  in the capture environment; the harness note in `CAPTURE_REPORT.json` records
  what the sandbox needed.
