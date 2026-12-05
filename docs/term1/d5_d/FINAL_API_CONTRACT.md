# D5-D §8 — candidate API contract inventory

**Generated from the running application, not hand-maintained.**

Every operation below was read out of the FastAPI route table by
`backend/app/term1/d5d_api_inventory.py`. `tests/backend/c3/test_d5_d_api_inventory.py`
fails if this document and the application disagree in EITHER direction: a route
missing from here, or a route promised here that is not registered.

`contract_version`: `cai.term1.d5d_api_inventory/v1`  
`operations`: **46**  
`openapi paths`: **44**

## Standing dispositions

```
PATIENT_DISPLAY_B=NOT_AUTHORIZED
OCR_OPERATIONAL_AUTHORIZATION=NOT_GRANTED
MERGE=HOLD
A3=NOT_AUTHORIZED
CLINICAL_USE=NOT_AUTHORIZED
```

`GATED` below means the operation is served but fails closed unless the durable
activation, publication grant, running-revision binding and (for the scientific
read) verified execution evidence all hold. `GATED` is not a synonym for
authorized: every gate is a refusal path that was measured, not assumed.

## Areas with NO route at all

* **`patient_scientific_read`** — closed by not being built. There is no endpoint to guard,
  which is stronger than guarding one. `PATIENT_DISPLAY_B=NOT_AUTHORIZED`,
  and the accepted `patient_b_proposed` contract can express only the denied
  state, so there is nothing to serve.

## Feature areas (carried by existing routes, not their own endpoints)

### `evidence_classification`

* **carried_by**: GET /v1/doctor/assessments/{assessment_id}/scientific-read
* **fields**: presentation_evidence_class, evidence_is_trusted_upstream, evidence_basis, values_are_fabricated, scientific_presentation
* **authorization**: GATED

### `language_selection`

* **carried_by**: GET /v1/doctor/assessments/{assessment_id}/scientific-read
* **mechanism**: query parameter `language`
* **omitted_means**: both languages, from ONE persisted result
* **authorization**: GATED

## Language selection — EN and Egyptian Arabic from ONE persisted result

```
mechanism = query parameter `language` on the doctor scientific read
supported = ['en', 'ar-EG']
absent_parameter_returns = both languages from ONE persisted result
reruns_inference = False
client_can_grant_authority = False
```

`ar-EG` is the Egyptian Arabic tag. Omitting the parameter returns both
languages. Neither path executes inference: the adapter is a pure transformation
over the result row the completion already persisted, so a language choice can
never become a rerun.

## Operations, by contract area

### `doctor_scientific_read` — GATED

This area now holds **two** routes, one per role. They are counterparts, not
duplicates: each reads the same persisted result and the same snapshot, under the
same activation gate, and each withholds unless genuine evidence is established. The
doctor route serves the approved doctor payload; the patient route serves the R2
patient presentation and never the doctor payload.

| method | path | in contract | declares 500 |
| --- | --- | --- | --- |
| GET | `/v1/doctor/assessments/{assessment_id}/scientific-read` | yes | yes |
| GET | `/v1/me/assessments/{assessment_id}/scientific-read` | yes | yes |

#### The patient read's two-arm union

`GET /v1/me/assessments/{assessment_id}/scientific-read` returns **the presentation
document itself**, not an envelope. Which document is a documented union:

| arm | when | `scientific_read_arm` | `schema_version` |
| --- | --- | --- | --- |
| **A** | default; any authorization or evidence failure | `A_STATUS_ONLY` | `cardioassist.term1.explanation_patient/v1` |
| **B** | every gate passes | `B_PATIENT_B_SCIENTIFIC_RESEARCH_PRESENTATION` | `cardioassist.term1.explanation_patient_b/v2` |

Arm B additionally carries `presentation_status =
PATIENT_B_SCIENTIFIC_RESEARCH_PRESENTATION` and `patient_display_state =
SCIENTIFIC_RESEARCH_ONLY`, and is validated against
`term1_explanations/schema/patient_b.schema.json`.

Arm A is IBEE's existing patient presentation and is what every patient receives on
every deployment without an operator grant (`PATIENT_DISPLAY_B = NOT_AUTHORIZED`).
A request cannot move a caller from A to B: the only query parameter is `language`,
which selects a locale and nothing else. Authorization comes from durable grant rows
read inside the backend boundary.

Authorization failures are **non-enumerating**: wrong patient, wrong role, absent
grant, revoked grant, missing evidence, altered evidence and a non-existent
assessment all produce the same `404 assessment_not_found`. The caller never learns
which gate failed or whether the assessment exists.

Neither arm carries doctor `research_output`, raw model scores beyond R2's own single
calibrated research score, internal result identifiers, attempt/worker/fence
identifiers, or private metadata. R2's own forbidden-key guard enforces this from the
renderer side; `patient_scientific_read._assert_no_private_leakage` enforces it again
over the assembled document from the wiring side.

### `manual_intake` — GATED

| method | path | in contract | declares 500 |
| --- | --- | --- | --- |
| POST | `/v1/assessments` | yes | yes |
| GET | `/v1/me/health-profile` | yes | yes |
| PATCH | `/v1/me/health-profile` | yes | yes |
| POST | `/v1/patients/link` | yes | yes |
| POST | `/v1/patients/register` | yes | yes |

### `notifications_and_history` — AUTHORIZED

| method | path | in contract | declares 500 |
| --- | --- | --- | --- |
| GET | `/v1/me/assessments` | yes | yes |
| GET | `/v1/me/history` | yes | yes |
| GET | `/v1/me/messages` | yes | yes |
| GET | `/v1/me/notifications` | yes | yes |
| POST | `/v1/me/notifications/{notification_id}/read` | yes | yes |

### `ocr_intake` — GATED

| method | path | in contract | declares 500 |
| --- | --- | --- | --- |
| GET | `/v1/me/documents` | yes | yes |
| POST | `/v1/me/documents` | yes | yes |
| GET | `/v1/me/documents/{document_id}` | yes | yes |
| POST | `/v1/me/documents/{document_id}/confirm` | yes | yes |
| GET | `/v1/me/documents/{document_id}/content` | yes | yes |
| POST | `/v1/me/documents/{document_id}/extract` | yes | yes |
| GET | `/v1/me/documents/{document_id}/extraction` | yes | yes |

### `patient_status_only` — AUTHORIZED

| method | path | in contract | declares 500 |
| --- | --- | --- | --- |
| PATCH | `/v1/admin/accounts/{user_id}/status` | yes | yes |
| POST | `/v1/admin/doctors` | yes | yes |
| GET | `/v1/assessments/{assessment_id}` | yes | yes |
| POST | `/v1/auth/login` | yes | yes |
| POST | `/v1/auth/logout` | yes | yes |
| GET | `/v1/auth/me` | yes | yes |
| POST | `/v1/auth/refresh` | yes | yes |
| POST | `/v1/me/password` | yes | yes |
| GET | `/v1/me/sessions` | yes | yes |
| DELETE | `/v1/me/sessions/{session_id}` | yes | yes |
| POST | `/v1/monitoring/observations` | yes | yes |
| POST | `/v1/predictions/cad-tabular` | yes | yes |

### `review_and_followup` — GATED

| method | path | in contract | declares 500 |
| --- | --- | --- | --- |
| POST | `/v1/assessments/{assessment_id}/follow-up` | yes | yes |
| POST | `/v1/assessments/{assessment_id}/reviews` | yes | yes |
| GET | `/v1/doctor/assignments/{assignment_id}/assessments` | yes | yes |
| POST | `/v1/doctor/assignments/{assignment_id}/assessments/{assessment_id}/documents/{document_id}/acknowledge` | yes | yes |
| GET | `/v1/doctor/assignments/{assignment_id}/documents/{document_id}/content` | yes | yes |
| GET | `/v1/doctor/assignments/{assignment_id}/history` | yes | yes |
| POST | `/v1/doctor/assignments/{assignment_id}/revoke` | yes | yes |
| GET | `/v1/doctor/invitations/{invitation_id}` | yes | yes |
| POST | `/v1/doctor/invitations/{invitation_id}/revoke` | yes | yes |
| GET | `/v1/doctor/patients` | yes | yes |
| POST | `/v1/doctor/verified-visits` | yes | yes |
| GET | `/v1/doctor/verified-visits/{visit_id}` | yes | yes |
| POST | `/v1/doctor/verified-visits/{visit_id}/invitations` | yes | yes |
| GET | `/v1/me/assignments` | yes | yes |
| POST | `/v1/me/assignments/{assignment_id}/revoke` | yes | yes |
| POST | `/v1/me/consent/synthetic-demo/revoke` | yes | yes |

## Manual and OCR request shapes — the SAME endpoint, a real branch

Both modes are `POST /v1/assessments`. `input_mode` is a strict XOR: it selects
exactly one path, and each path produces the SAME canonical normalised inputs
before they converge. Read from `backend/app/term1/assessments.py`.

### `input_mode: "patient_manual"`

```json
{
  "input_mode": "patient_manual",
  "assignment_id": "<uuid>",
  "health_profile_id": "<uuid>",
  "panel_input": { "age": 0, "sex": "", "cp": "", "trestbps": 0, "restecg": "" }
}
```

Carrying `ocr_source` on this path is a `validation_failed`: a manual intake must
not claim a document binding.

### `input_mode: "ocr_confirmed"`

```json
{
  "input_mode": "ocr_confirmed",
  "assignment_id": "<uuid>",
  "health_profile_id": "<uuid>",
  "ocr_source": {
    "document_id": "<uuid>",
    "extraction_id": "<uuid>",
    "extraction_version": 0
  }
}
```

**Authorization precedes payload validation, deliberately.** The decision reads only
durable rows — there is no request flag, environment switch or caller assertion that
can produce a permitting decision. Because of that ordering a caller cannot probe the
`ocr_source` payload rules of an operation that is not authorized: they receive a
fixed `403 ocr_inference_not_authorized` with no detail.

`OCR_OPERATIONAL_AUTHORIZATION=NOT_GRANTED`. Absent the durable prepared-stage grant,
this branch always refuses. When the grant exists, the values must come from the
stored confirmed extraction, and `synthetic_demo_ocr_confirmed` must survive
snapshot → worker → result unchanged.

## Doctor scientific read — the evidence fields

`GET /v1/doctor/assessments/{assessment_id}/scientific-read`

| field | values |
| --- | --- |
| `presentation_evidence_class` | `GENUINE_EDUCATIONAL_INFERENCE`, `AUTHENTICATED_FABRICATED_FIXTURE`, `UNVERIFIED_UPSTREAM_PROVENANCE` |
| `evidence_is_trusted_upstream` | boolean |
| `evidence_basis` | fixed string naming what the class rests on |
| `values_are_fabricated` | `true`, `false`, or `null` when unknown |
| `scientific_presentation` | `PRESENTED_GENUINE`, `PRESENTED_FABRICATED`, `WITHHELD_UNVERIFIED`, `WITHHELD_NO_RESULT` |

`null` is not a third failure mode: it is the honest answer when the evidence cannot
say. It is never a bare `false`, which would assert that the numbers are real
science.

## Patient status-only

`GET /v1/assessments/{assessment_id}` is the patient's status projection.
`research_output` is always `null` here and no scientific key appears in the body,
even when a durable result exists. It is an administrative status surface, never a
scientific one.

## What this document does NOT promise

* Any patient explanation route. `patient_scientific_read` has no route.
* An authorized OCR journey. The shape above is documented; the authorization is
  not granted.
* A review or follow-up route that bypasses the review CAS. Review is a compare-and-
  swap on `review_version`; a stale version is `409`, never a silent overwrite.
