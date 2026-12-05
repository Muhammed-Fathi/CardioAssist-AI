# D5-A03 — Manual workflow: the fifteen steps and where each is proven

**Status: EXECUTED IN ARENA where the platform allows; OWNER-ONLY remainder
identified precisely.** No step below is claimed on the strength of a fixture.

Legend: **ARENA** = executed and asserted in this repository's tests.
**OWNER** = requires the owner's real bundle/activation and is executed only by
the owner-local procedure in `D5_A_HANDOFF.md` §5.

| # | step | class | mechanism / assertion |
| --- | --- | --- | --- |
| 1 | provisioning | ARENA | `tests/backend/c1/factories.py` real route chain; admin + doctor + visit + invitation |
| 2 | visit / invitation | ARENA | `factories.setup_doctor_with_invitation` |
| 3 | enrollment | ARENA | `factories.register_patient`, consent grant |
| 4 | report upload + durable binding | ARENA | DOC1 upload, content-addressed; `OCR_SOURCE_REPORT` binding at `_create_assessment` |
| 5 | manual five-field entry | ARENA | `POST /v1/assessments` with `input_mode=manual`, exact five features, units, `missing_reasons` |
| 6 | actual inference | **OWNER** | `tests/experiments/test_term1_d4r4_isolated_worker_orm.py` runs it with the authenticated **fabricated real-shaped** artifact; the genuine run is owner-local (§5d) |
| 7 | `PENDING_REVIEW` + exactly one result | ARENA | asserted: `status=PENDING_REVIEW`, `review_state=NOT_REVIEWED`, `review_version=0`, `current_review_id=None`, `attempt_state=INFERENCE_SUCCEEDED`, `COUNT(inference_result)=1` |
| 8 | doctor reads the bound report | ARENA | DOC8 content route, doctor-role, assignment-scoped |
| 9 | doctor gets the scientific result | ARENA | **D5-A01** `GET /v1/doctor/assessments/{id}/scientific-read` → `actual_integration.result_view` |
| 10 | doctor gets bilingual IBEE | ARENA | **D5-A02** adapter → pinned package, `en` + `ar-EG`, one projection |
| 11 | review decision | ARENA | `POST /v1/assessments/{id}/reviews`, CAS on `review_version` |
| 12 | follow-up + educational prescription | ARENA | `POST /v1/assessments/{id}/follow-up`, educational-only wording enforced |
| 13 | patient notification / inbox | ARENA | `GET /v1/me/notifications`, `GET /v1/me/messages` |
| 14 | patient acknowledgement | ARENA | `POST /v1/me/notifications/{id}/read`, version CAS |
| 15 | restart durability | ARENA | the two-process harness kills nothing but re-reads every row from a fresh `Database`; `test_migration_preservation` + trigger inventory |

## Rejected and reassessment paths

Both are covered by the existing accepted C3 review tests and were re-run
unchanged in D5-A:

* `REJECTED` — `record_review` with `decision=REJECTED`, `review_version` 0→1,
  `review_state=REJECTED`; a rejected assessment is **not** eligible for the
  doctor scientific read's follow-up branch.
* `REASSESSMENT_REQUESTED` — creates a reassessment chain; the prior result stays
  immutable and remains readable under its own assessment id.

The D5-A read is decision-agnostic by design: it reports whatever the persisted
`status`/`review_state`/`review_version` are, and never infers a decision.

## Immutability of inputs and result

* Inputs: `tr_medical_document_stored_immutable`,
  `tr_extraction_confirmed_immutable`, `tr_extraction_field_insert_guard`
  (migration `20261128_08`).
* Result: `tr_result_insert_forbidden` makes every `inference_result` insert
  illegal under SAFE_SCOPE; the two-process harness proves the genuine path runs
  with the result barrier intact and exactly one result row.
* The scientific read **never writes**: `get_doctor_scientific_read` opens a
  read-only transaction and `result_view` re-verifies the digest at read time.

## The evidence class of step 6, stated plainly

Arena cannot execute the owner's original model. The inference in Arena uses the
**authenticated fabricated real-shaped artifact**, whose identity matches the
real D-047 identity in four of five fields — `bundle_dir_name` necessarily
differs, which is why IBEE refuses to explain that row
(`IBEE_IDENTITY_PIN_FINDING.md`). This is exactly the distinction the directive
asks for, and it is never presented as a genuine result.

## No patient display B

The patient path is `render_patient_status(*, assessment, snapshot, language)` —
no result parameter exists. Every D5-A patient assertion checks the *withheld
shape* (no score, no SHAP/LIME, no result digest, no model identity), not merely
a refusal code. `PATIENT_DISPLAY_B=NOT_AUTHORIZED`.
