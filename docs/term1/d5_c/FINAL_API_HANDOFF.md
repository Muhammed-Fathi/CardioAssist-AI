# D5-C — final API handoff for Arena 3

> **SUPERSEDED by `docs/term1/d5_d/FINAL_API_CONTRACT.md` (D5-D §8).**
>
> This document was measured against the running application and found to disagree
> with it: it named `POST /v1/me/documents/{id}/confirm` for a route registered as
> `.../{document_id}/confirm`, described `POST /v1/assessments/{assessment_id}` where
> the creation route is `POST /v1/assessments` (the parameterised one is a `GET`),
> and covered 10 of the 46 registered operations. It is kept unmodified below as the
> record of what was previously handed over.
>
> The replacement is generated from the FastAPI route table and is enforced in both
> directions by `tests/backend/c3/test_d5_d_api_inventory.py`. Do not extend this
> file; extend the replacement.


Authoritative inventory of what the served application actually implements, which
routes depend on authorization that is not granted, and what a client may rely on
today.

Source of truth: `backend/app/term1/openapi.py::SERVED_OPERATIONS`
(**47 operations over 45 paths**), asserted by
`tests/backend/c1/test_c1_contracts.py::test_c1_operation_counts`.

The surface grew additively by exactly one route since this handoff was written:
D5-D §5's `GET /v1/me/assessments/{assessment_id}/scientific-read`, the
authorization-gated patient scientific read. It is the second half of the
two-arm union described in section 6; it refuses closed for every patient who
has not been granted display B, so its presence does not widen what a client may
rely on today. D5-A01's doctor read was already counted in the 46.

Do not infer the surface from the YAML contracts or from this document: the
inventory above is authoritative and machine-checked.

---

## 1. Operational status of each area

| area | status | notes |
| --- | --- | --- |
| auth, sessions, password | **AVAILABLE** | login/refresh/logout/me/sessions |
| admin accounts, doctor creation | **AVAILABLE** | requires an existing administrator |
| doctor verified visits, invitations | **AVAILABLE** | synthetic demo identifiers only |
| patient registration, consent | **AVAILABLE** | demo grammar enforced |
| health profile (PATCH/GET) | **AVAILABLE** | `da_a2_resting_v1` only |
| assessment create (manual) | **AVAILABLE** | exact manual contract |
| assessment create (OCR-confirmed) | **REFUSED BY DEFAULT** | `403 ocr_inference_not_authorized` |
| assessment get (patient) | **AVAILABLE** | status-only, `research_output` always null |
| assessment get (doctor) | **AVAILABLE** | full projection |
| doctor scientific-read | **AUTHORIZATION-DEPENDENT** | see §3 |
| documents (upload/extract/confirm) | **AVAILABLE** | bounded C2 surface |
| doctor document acknowledge/content | **AVAILABLE** | |
| reviews, follow-up, history | **AVAILABLE** | |
| notifications, messages, read-ack | **AVAILABLE** | |
| patient scientific display (B) | **NOT SERVED** | no route exists |

## 2. Routes that depend on authorization not granted

These are **implemented and served** but return a refusal in the default
deployment. A client must handle the refusal, not assume success.

### `GET /v1/doctor/assessments/{assessment_id}/scientific-read`

Refusal conditions, all returning a fixed envelope with no payload leak:

| condition | status | code |
| --- | --- | --- |
| activation not ACTIVE / not fully pinned | 200 with `research_output: null` | — |
| publication grant absent, revoked or mismatched | 200 with `research_output: null` | — |
| running revision != activation's reviewed revision | 200 with `research_output: null` | — |
| no persisted result yet | 200 with `research_output: null` | — |
| non-synthetic source | 422 | `non_synthetic_source_refused` |
| explanation could not be rendered | 422 | `explanation_unavailable` |
| wrong role / not the assigned doctor / patient token | 404 | `assessment_not_found` (non-enumerating) |

**Important:** withholding a scientific result is reported as `200` with
`research_output: null`, **not** as an error. A client must never treat
`research_output: null` as "no result exists" — it means "not authorized to
present one here".

### `POST /v1/assessments` with `input_mode: "ocr_confirmed"`

`403 ocr_inference_not_authorized` unless the durable OCR scope is granted. The
default refusal is unchanged in status, code and **ordering**: authorization is
decided before the `ocr_source` payload shape is validated, so a client cannot
probe the OCR payload rules of an unauthorized feature.

## 3. The response fields a client may rely on

### `term1_assessment_get_response.schema.json` (S2)

D5-C §9 added exactly one enum member: `status` may now be `PENDING_REVIEW`.
Everything else is unchanged — 21 properties, `additionalProperties: false`,
`research_output` still `{"type": "null"}`.

The distinction a client needs:

| field | meaning |
| --- | --- |
| `status: PENDING_REVIEW` | inference completed and landed; awaiting doctor review |
| `review_state: NOT_REVIEWED` | no doctor has reviewed it yet |
| `review_version: 0` | initial review version |
| `research_output: null` | patient view, **always**; never a score |

### Doctor scientific-read

| field | meaning today |
| --- | --- |
| `research_output` | `null` unless activation + grant + running revision + result all hold |
| `presentation_evidence_class` | `STATUS_ONLY`, or the evidence class **derived from the descriptor actually issued** |
| `values_are_fabricated` | `true` / `false` / **`null`** — `null` means *unknown*, never "real science" |
| `scientific_presentation` | `WITHHELD_NO_RESULT` / `WITHHELD_UNVERIFIED` / `PRESENTED_FABRICATED` / `PRESENTED_GENUINE` |
| `explanations` | `null` whenever the presentation is withheld |

`values_are_fabricated` is deliberately tri-state. A client that treats it as a
boolean will mislabel an unverified result.

**Today's honest answer for a real persisted result is
`UNVERIFIED_UPSTREAM_PROVENANCE` with `values_are_fabricated: null` and the
scientific presentation withheld**, because the D4 application execution does not
persist the D3 receipt that alone could establish genuine execution
(`IBEE_R1_PROVENANCE_COMPATIBILITY.md`).

## 4. What does NOT exist, and must not be built against

* no patient scientific-display route (B is `NOT_AUTHORIZED`);
* no `/v1/admin/bootstrap` — the administrator is created by the deployment
  preparation step, not over HTTP;
* no OCR scope grant route, flag or environment variable;
* no route returning raw model scores to a patient;
* no receipt/attestation route.

## 5. Suggested client sequence (manual path, fully supported today)

```
POST /v1/auth/login                                  -> session_token
POST /v1/me/health-profile                           -> health_profile_id
POST /v1/me/documents            (multipart)         -> document_id
POST /v1/me/documents/{id}/extract                   -> extraction_id
POST /v1/me/documents/{id}/confirm                   -> confirmed_values_sha256
POST /v1/assessments             (input_mode=manual) -> assessment_id
GET  /v1/assessments/{id}                            -> status (poll to PENDING_REVIEW)
GET  /v1/doctor/assessments/{id}/scientific-read     -> research_output (may be null)
POST /v1/assessments/{id}/reviews                    -> review_state
POST /v1/assessments/{id}/follow-up                  -> follow-up
GET  /v1/me/notifications                            -> inbox
POST /v1/me/notifications/{id}/read                  -> expected_version = its own
```
