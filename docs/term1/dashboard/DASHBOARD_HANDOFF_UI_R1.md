# Dashboard handoff — UI-R1 client preparation

**Scope.** This document covers the UI-R1 work on `delivery/term1-dashboard/`:
the IBEE-R1 contract swap, the proposed Patient B design study, the transport
split and the thin D5-B HTTP client layer. UI01–UI04 is unchanged in intent and
is documented in `DASHBOARD_HANDOFF_UI01_UI04.md`; read that first for the screen
inventory, the component hierarchy and the role model.

**Status.** Preparation only. No model execution, no OCR authorization, no
Patient B activation, no production deployment, no merge. Patient Display B is
`PATIENT_DISPLAY_B_NOT_AUTHORIZED`; clinical use is `UNSUPPORTED_AND_UNAUTHORIZED`.

| Reference | Revision | Tree |
| --- | --- | --- |
| IBEE-R1 (pin) | `6ca8f60e15049e4ee7b8e7069814940ec0eac166` | `ca6f33bf52a1b504e1ad1bd93ac48ca58b4ae62c` |
| IBEE (superseded UI01–UI04 pin) | `694f42b1ab7ea02b44ecae9a29e90fba7b641c85` | `9055e9f824ce7badfc9e58ea88a15cc15f40edeb` |
| D5-B backend (read-only reference) | `c29fb30abb45f72ffa16f66dbba1049880a48548` | — |

---

## 1. What changed in the pinned IBEE contract (R1)

Every file in `term1_dashboard/data/ibee/` is copied **byte-for-byte** from
IBEE-R1 and pinned by SHA-256 **and** by git blob hash against the revision
(`tests/term1_dashboard/test_pinned_ibee.py`). Nothing was reformatted,
translated or "fixed" locally.

Twelve pinned files: the eight UI01–UI04 files plus four design-only additions.

| Local path | Source path | Role |
| --- | --- | --- |
| `presentation.schema.json` | `schema/presentation.schema.json` | presentation contract v1 |
| `knowledge_base.json` | `knowledge_base.json` | bilingual feature knowledge |
| `message_catalog.json` | `message_catalog.json` | IBEE scientific messages |
| `presentation_input.json` | `fixtures/presentation_input.json` | fabricated doctor input |
| `patient_en.json`, `patient_ar_eg.json` | `fixtures/…` | fabricated STATUS_ONLY projections |
| `doctor_en.json`, `doctor_ar_eg.json` | `fixtures/…` | fabricated doctor projections |
| `patient_b_proposed.schema.json` | `schema/patient_b_proposed.schema.json` | **proposed** Patient B contract |
| `proposed_patient_b/README.md` | `fixtures/proposed_patient_b/README.md` | fixture provenance |
| `proposed_patient_b/patient_b_proposed_{en,ar_eg}.json` | `fixtures/proposed_patient_b/…` | **proposed** design examples |

### 1.1 `status.evidence_classification` is now required

`$defs/status` requires `evidence_classification`, an object with exactly
`class`, `trusted_upstream` and `basis`:

| `class` | `trusted_upstream` | `basis` |
| --- | --- | --- |
| `FABRICATED_FIXTURE` | `false` | `repository_pinned_fabricated_presentation_fixture` |
| `GENUINE_EDUCATIONAL_INFERENCE` | `true` | `trusted_D3_execution_receipt_and_persisted_result_boundary` |
| `UNVERIFIED_UPSTREAM_PROVENANCE` | `false` | `no_trusted_upstream_provenance_supplied` |

Client handling (`term1_dashboard/ibee/contract.py`):

- `evidence_classification(payload)` reads the declared class and **never
  defaults** it. A missing or unknown class renders as
  `evidence.class_unknown`, not as "fabricated".
- `evidence_problems(payload)` rejects a payload whose `basis` does not match its
  class, and rejects `trusted_upstream` values that contradict the class.
- `assert_patient_safe` and `assert_doctor_payload` now include these checks, so
  the render gate fails closed on an R1-invalid payload.
- The patient status screen and the doctor scientific screen both display the
  class, `trusted_upstream`, `basis` and the lifecycle state verbatim.

### 1.2 The patient binding is redacted

`$defs/patientBinding` is `maxProperties: 0`. The patient projection's `binding`
is `{}`: no assessment id, snapshot id, digest or result id. `doctorBinding` keeps
`assessment_id`, `snapshot_id`, `snapshot_sha256` (and `result_id` /
`result_sha256` when a result exists).

Client handling: `views/patient.py` no longer reads `binding.*`; the "record
binding" card shows an explicit *withheld from the patient projection* state plus
`patient.assessment.binding_redacted_note`. `contract.binding_problems` enforces
both directions (patient binding must be empty, doctor binding must carry the
three identifiers).

### 1.3 `fixture_notice` is evidence-class aware

The envelope key is unchanged for compatibility, but its text now depends on the
declared class (`evidence_fabricated` / `evidence_genuine` / `evidence_unverified`).
The dashboard renders `status.evidence_classification` itself and does not treat
`fixture_notice` as a constant.

### 1.4 Knowledge base: named categories + declared meaning status

- `cp` labels: `Typical angina (source code 1)`, `Atypical angina (source code 2)`,
  `Non-anginal pain (source code 3)`, `Asymptomatic (source code 4)`.
- `restecg`: `ST-T wave abnormality: T-wave inversions and/or ST elevation or
  depression greater than 0.05 mV (source ECG code 1)`.
- `trestbps` is renamed **`Resting blood pressure on admission`** with explicit
  "no systolic/diastolic reconstruction" wording.
- Each feature's `measurement` now carries `meaning_status` + `meaning_source`
  (categorical features use `category_meaning_status`), for example
  `ESTABLISHED_SOURCE_FIELD_UNIT; CLINICAL_CONTEXT_UNRESOLVED`.

Client handling: `fixtures.feature_meaning_status()` returns the declared status
and source; the patient panel prints both under each field. The old UI04 test
that banned the words *angina* / *asymptomatic* was **replaced** (not deleted):
R1 deliberately names the categories and declares how much meaning is
established, so the guard now checks that the status and source are shown and that
no invented clinical gloss ("high risk", "diagnosed with", …) appears.

### 1.5 Message catalog: eight new keys

`evidence_fabricated`, `evidence_genuine`, `evidence_unverified`,
`status_draft`, `status_input_validated`, `status_inference_running`,
`status_pending_review`, `status_provenance_unverified` (each `en` + `ar-EG`).
The evidence screen lists them so a reviewer can see the pinned text beside the
class it belongs to.

### 1.6 Derived payloads had to be re-derived, not edited

`data/derived/*` is *not* IBEE output copied from the repository: it is the pinned
engine's exact output for mutated fabricated inputs (LIME withheld, optional field
absent → withheld science, OCR provenance, ten patient lifecycle states). R1
broke that pipeline in two real ways, both fixed in `scripts/derive_fixtures.py`:

1. the fabricated input now carries the fabricated artifact identity
   (`IBEE_FABRICATED_PRESENTATION_TEST_ONLY`), so the real-identity
   `render_explanation(role="doctor")` refuses it with `result_identity_mismatch`;
2. a doctor projection is refused unless it is given the issued
   `FABRICATED_FIXTURE` evidence descriptor.

The script therefore calls
`term1_explanations.testing.build_fabricated_doctor_presentation(..., provenance=fabricated_fixture_provenance())`
— the isolation hook R1 added — and `render_explanation(role="patient")` for the
status-only projections. It never weakens production validation and never
hand-writes a scientific number. `data/derived/MANIFEST.json` and the
`derived` block of `SOURCES.json` record the revision, the renderer call and
the provenance argument.

---

## 2. Proposed Patient B — design study, not a feature

Source: `schema/patient_b_proposed.schema.json` +
`fixtures/proposed_patient_b/{en,ar_eg}.json`, with
`x-ibee-activation-status = PATIENT_DISPLAY_B_NOT_AUTHORIZED` and
`x-ibee-fixture-policy = FABRICATED_SYNTHETIC_DESIGN_TEST_ARTIFACTS_ONLY`.

It **replaces** the independently authored UI01 future-patient example
(`views/design_preview.py` + `data/design_preview/patient_future_example.json`,
both removed). The rendered content is now entirely the pinned proposal:

| Screen block | Payload field | Notes |
| --- | --- | --- |
| Research score | `research_score` | `zero_to_one_research_score`, `RESEARCH_ONLY_NOT_INDIVIDUAL_CLINICAL_RISK` |
| Dynamic overall explanation | `overall_explanation` | `attribution_boundary = MODEL_RELATIVE_DIRECTION_NOT_MEDICAL_DIRECTION` |
| Five feature cards | `feature_cards[5]` | exactly five, authoritative panel order |
| — medical meaning | `what_this_feature_means` | verbatim |
| — general relevance | `general_medical_relevance.text` | `is_model_attribution: false` is enforced |
| — submitted value | `submitted_value` | display, unit, `verified_category_description` |
| — signed contribution | `model_contribution` | SHAP, `calibrated_log_odds`, direction + direction_text, `relative_magnitude`, rank |
| — limitations + references | `limitations`, `knowledge_references` | verbatim, incl. `PENDING_CLINICAL_CONTENT_REVIEW` |
| LIME availability | `lime` | `weights_exposed: false` is enforced; no weights are drawn |
| Provenance | `provenance` | evidence class, `synthetic_inputs`, `input_source` (manual/OCR), `ocr_is_not_clinician_verified` |
| Review state | `doctor_review` | `NOT_REVIEWED` is never shown as accepted |
| Bilingual parity | `semantic_parity` | parity status + locale-invariant numbers |

Safety properties (`term1_dashboard/ibee/patient_b.py`, tested in
`tests/term1_dashboard/test_patient_b_design.py`):

- it refuses anything whose `activation_status`, `fixture_status` or
  `provenance.evidence_class` is not the pinned design-only value, and the screen
  renders an explicit refusal state instead of drawing it;
- the root contract's forbidden keys (`raw_model_score`, `raw_model_log_odds`,
  `calibrated_log_odds`, `diagnostic_threshold`, `risk_band`,
  `personal_risk_percentage`, `model_identity`, `private_artifacts`, `result_id`,
  `result_sha256`, `snapshot_id`, `assessment_id`) are re-checked before drawing;
- there is no band, threshold, percentage, diagnosis or treatment text; the score
  is drawn on the declared zero-to-one scale only;
- the module imports neither `doctor_payload` nor `patient_payload`, and is
  reachable only from the `design` reviewer role behind an acknowledgement
  (`state.PATIENT_SCREENS` / `DOCTOR_SCREENS` are closed tuples that do not
  contain `design`; forcing the gate flags inside a patient session still renders
  a patient screen).

**Contract divergence, deliberately not unified:** the proposed Patient B
definition is `abs(signed_value) / sum(abs(signed_value) for all five panel
features)` while the served doctor contract says `abs(shap_value) / …`. Both are
kept as named constants (`patient_b.PATIENT_B_MAGNITUDE_DEFINITION`,
`contract.RELATIVE_MAGNITUDE_DEFINITION`) and asserted to stay different.
Unifying them in the client would silently rewrite a pinned contract; Central
should decide which wording is canonical before Patient B is ever authorized.

---

## 3. Shared vocabulary

| Concept | Values | Where the client gets it |
| --- | --- | --- |
| Assessment lifecycle (IBEE) | `DRAFT`, `INPUT_VALIDATED`, `INFERENCE_RUNNING`, `INFERENCE_SUCCEEDED`, `PENDING_REVIEW`, `INFERENCE_ABSTAINED`, `INFERENCE_UNAVAILABLE`, `INFERENCE_ERROR` | pinned payload `status.assessment_status`; enum mirrored in `contract`/`transport.contract` |
| Assessment lifecycle (D5-B, served) | `INPUT_VALIDATED`, `INFERENCE_RUNNING`, `INFERENCE_UNAVAILABLE`, `INFERENCE_ABSTAINED`, `INFERENCE_ERROR` |  `GET /v1/assessments/{assessment_id}` |
| Evidence class | `FABRICATED_FIXTURE`, `GENUINE_EDUCATIONAL_INFERENCE`, `UNVERIFIED_UPSTREAM_PROVENANCE` | `status.evidence_classification` |
| Presentation status | `PATIENT_DISPLAY_UNAUTHORIZED`, `SCIENTIFIC_EXPLANATION_READY_FOR_DOCTOR_REVIEW`, `SCIENTIFIC_RESULT_UNAVAILABLE`, … | pinned payload |
| Review state (API) | `NOT_REVIEWED`, `IN_REVIEW`, `CHANGED`, `ACCEPTED` | `review_state` |
| Review decision (server) | `NOT_REVIEWED`, `ACCEPTED`, `REJECTED`, `REASSESSMENT_REQUESTED` | review/follow-up bodies |
| Notification delivery | `PENDING`, `DELIVERED`, `READ` (version 0..2) | `delivery_state` |
| LIME availability | `CERTIFIED`, `WITHHELD_QUALITY_NOT_MET` (+ `UNAVAILABLE` in the proposed Patient B contract) | scientific section / `lime` |
| Score scale | `zero_to_one` (doctor) / `zero_to_one_research_score` (Patient B) | payload |

**Known divergence to escalate, not to fix in the client:** the D5-B API
`review_state` enum (`NOT_REVIEWED|IN_REVIEW|CHANGED|ACCEPTED`) still differs from
the server's stored review vocabulary (`NOT_REVIEWED|ACCEPTED|REJECTED|
REASSESSMENT_REQUESTED`). Both are named in `transport/contract.py`
(`REVIEW_STATES`, `SERVER_REVIEW_DECISIONS`); the client renders what the server
returns and does not translate one into the other.

---

## 4. Transport split and the thin HTTP client

`term1_dashboard/transport/` is the single boundary. Views never build a request;
they ask the transport.

```
transport/
├─ __init__.py      public surface (build_transport, errors, DemoTransport, HttpTransport)
├─ base.py          Transport interface, typed errors, AuthSession, HttpTransport, factory
├─ demo.py          DemoTransport over the pinned fixtures (reads only)
├─ contract.py      exact D5-B request/response shapes + local validation
└─ capabilities.py  the served/pending/blocked inventory and the D5-C dependency list
```

### 4.1 No silent fallback between transports

- `build_transport()` returns the **demo** transport. `build_transport("http", …)`
  raises `PreparedOnly` unless a base URL **and** `enable_http=True` are passed.
- `HttpTransport(None)` raises `PreparedOnly`; `HttpTransport(base, enabled=False)`
  refuses every call with `PreparedOnly` before opening a socket.
- There is **no silent fallback** in either direction: every HTTP failure is a typed error (`SessionExpired`, `InvalidRequest`,
  `Conflict`, `UpstreamUnavailable`, `TransportError`) carrying the server's
  `error.code`. **No code path maps a failure onto fixture data.**
- `DemoReadOnly` is raised for every mutation, so a demo screen can never pretend
  a write happened.

### 4.2 Session and auth behaviour

- `AuthSession` keeps the token in memory only: `repr`/`str` redact it, it never
  reaches disk, a URL or a log line, and `logout()` drops it **even when the
  revoke call fails**.
- `X-Contract-Version: v1` and `Authorization: Bearer <token>` are set by the
  transport, never by a view.
- 401 → `SessionExpired` ("sign in again"); the request is never retried
  automatically. 403/404 → the same generic refusal, so the client cannot
  enumerate another account's records. 409 → `Conflict` (review-version CAS or
  notification-version CAS). 413/415 → field-level upload errors. 422 → field
  details, rendered as validation errors.
- Timeouts (default 10 s) surface as `UpstreamUnavailable`, not as an empty
  success.

### 4.3 Idempotency and versioning

- `idempotency_key(operation, *parts, nonce="")` is a deterministic SHA-256 of the
  logical action, so a retry of the *same* action replays while a genuinely new
  action gets a new key. It is at most 64 characters (server limit 128).
- Review bodies carry `expected_review_state` and `expected_review_version`
  (0..1) exactly as the server expects; the response's new `review_version` is
  displayed and used for the next action.
- Mark-read carries `expected_version` (0..2) and renders `READ` with the new
  version, including the `idempotent_replay` case.

### 4.4 Uploads

`validate_upload()` checks extension → media type, the 5 MiB ceiling and the
declared template before anything leaves the client; `upload_document()` then
sends `multipart/form-data` with `contract_version`, `document_kind`,
`fixture_template_id` and the file, plus an `Idempotency-Key` derived from the
content digest.

### 4.5 Capability inventory and the explicit unsupported states

`transport/capabilities.py` lists every capability with `state`, `method`, `path`
and the D5-C dependency. `SERVED` means the D5-B route exists; `BLOCKED_BY_SCOPE`
means the route exists but SAFE_SCOPE refuses it today; `PENDING_D5C` means **no
route exists** and the client must render an unavailable state.

The evidence screen renders this matrix live (D5-B state vs what the demo
transport actually answers) so a reviewer can see the gap without reading code.

---

## 5. API mapping (D5-B, `c29fb30a…`)

46 operations over 44 paths are served by D5-B (2 legacy + 20 C1 + 12 C2 + 12
C3). The client implements exactly the shapes below and refuses to compose
anything else. All request bodies carry `contract_version: "v1"`; all paginated
reads take `limit` (default 20, max 100) and `cursor` (≤ 96 chars).

### 5.1 Auth and account

| Capability | Operation | Request | Response (client reads) |
| --- | --- | --- | --- |
| Sign in | `POST /v1/auth/login` | `{email, password}` (+`contract_version`) | `user_id, role, profile_id, session_token, expires_at, password_change_required, session_id` |
| Profile | `GET /v1/auth/me` | — | `user_id, role, profile_id, email, display_name, status, password_change_required` |
| Sign out | `POST /v1/auth/logout` | empty body accepted | — (token dropped locally regardless) |
| Rotate | `POST /v1/auth/refresh` | — | new `session_token`, `expires_at` |
| Change password | `POST /v1/me/password` | — | revokes other sessions |
| Sessions | `GET /v1/me/sessions`, `DELETE /v1/me/sessions/{session_id}` | — | own sessions only; cross-account → 404 |
| Doctor provisioning | `POST /v1/admin/doctors` | `{email, display_name}` | one-time `temp_secret` (admin only) |
| Account status | `PATCH /v1/admin/accounts/{user_id}/status` | — | last-administrator protection |

### 5.2 Enrolment, visits, assignments

| Capability | Operation | Request | Notes |
| --- | --- | --- | --- |
| Patient registration | `POST /v1/patients/register` | `{access_code(32..256), identifier, email, password, consent_ack}` | atomic; consumes a live invitation |
| Link existing patient | `POST /v1/patients/link` | `{access_code, identifier}` | doctor-initiated |
| Verified visit | `POST /v1/doctor/verified-visits` | `{visit_ref, subject_identifier, asserted_visit_at, attestation_code}` | idle replay flag possible |
| Invitation | `POST /v1/doctor/verified-visits/{visit_id}/invitations` | — | `access_code` emitted **once**; never logged |
| Read invitation | `GET /v1/doctor/invitations/{invitation_id}` | — | `ACTIVE|CONSUMED|REVOKED|EXPIRED` |
| My assignments | `GET /v1/me/assignments` | — | patient only; `revoked_at` |
| Assigned patients | `GET /v1/doctor/patients` | — | `DEMO-SUBJECT-XXXXXXXX` labels |
| Doctor history | `GET /v1/doctor/assignments/{assignment_id}/history` | — | timeline envelope |

### 5.3 Health profile, documents, assessments

| Capability | Operation | Request | Notes |
| --- | --- | --- | --- |
| Read profile | `GET /v1/me/health-profile` | — | `version_number`, `profile_sha256`, provenance |
| Update profile | `PATCH /v1/me/health-profile` | `{panel_id, panel_version, expected_version_number, inputs, units, missing_reasons}` | CAS; 409 on stale version |
| Upload | `POST /v1/me/documents` | multipart: `contract_version, document_kind, fixture_template_id, file` | pdf/png/jpeg ≤ 5 MiB; 413/415 |
| List / read / content | `GET /v1/me/documents`, `GET /v1/me/documents/{document_id}`, `GET /v1/me/documents/{document_id}/content` | — | digest-checked binary read |
| Manual assessment | `POST /v1/assessments` | `{assignment_id, health_profile_id, panel_id, panel_version, input_mode: "manual", panel_input{inputs, units, missing_reasons}}` | always ends `INFERENCE_UNAVAILABLE` |
| OCR-confirmed assessment | `POST /v1/assessments` with `input_mode: "ocr_confirmed"` | `ocr_source` non-null | **403 `ocr_inference_not_authorized`** today |
| List assessments | `GET /v1/me/assessments` | — | status-only rows |
| Read / poll | `GET /v1/assessments/{assessment_id}` | — | role-projected; poll until a terminal state |
| Doctor scientific read | `GET /v1/doctor/assessments/{assessment_id}/scientific-read?language=en\|ar-EG` | — | D5-A01 additive route (see 5.5) |
| Doctor acknowledgement | `POST /v1/doctor/assignments/{assignment_id}/assessments/{assessment_id}/documents/{document_id}/acknowledge` | `{binding_id, extraction_id, extraction_version}` | exactly-bound only |

### 5.4 Reviews, follow-up, notifications, messages, history

| Capability | Operation | Request | Response |
| --- | --- | --- | --- |
| Record review | `POST /v1/assessments/{assessment_id}/reviews` | `{expected_review_state, expected_review_version(0..1), decision, reason_code, rationale(≤500)}` | `review_id, effective_state, review_version, status, recorded_at[, idempotent_replay]` |
| Educational follow-up | `POST /v1/assessments/{assessment_id}/follow-up` | `{review_id, note(≤2000), prescription_json}` | `message_id, notification_id, assessment_id, review_id, created_at` |
| Notifications | `GET /v1/me/notifications` | — | `notification_id, type, message_id, delivery_state, version, created_at, read_at` |
| Mark read | `POST /v1/me/notifications/{notification_id}/read` | `{expected_version}` | `delivery_state: "READ"`, `version 1..2`, `read_at` |
| Messages | `GET /v1/me/messages` | — | `body`, `prescription_json`, `notification_version` |
| Patient history | `GET /v1/me/history` | — | timeline items (`ASSESSMENT`, `REVIEW`, `MESSAGE`, …) |

`prescription_json` is `{kind: "EDUCATIONAL_DEMO", items: 1..3 unique}` drawn from
the closed set `REVIEW_FABRICATED_REPORT`, `PRACTICE_INPUT_COMPLETENESS`,
`DISCUSS_DEMO_LIMITATIONS`, `PREPARE_DEMO_FOLLOW_UP_QUESTIONS` (≤ 2048 bytes, or
`null`). `reason_code` must come from the per-decision set in
`transport/contract.py:REASON_CODES_BY_DECISION`.

### 5.5 The doctor scientific read (D5-A01)

`GET /v1/doctor/assessments/{assessment_id}/scientific-read?language=en|ar-EG`
is an **additive C3 route that is not in `delivery/term1-shell/openapi.json`**
(the shell snapshot predates it). Authoritative shape, read from
`term1_c3_doctor_workflow/openapi_candidate.py` and `service.py`:

```
contract_version "v1", assessment_id, assignment_id, snapshot_id,
snapshot_sha256 (64 hex), status, review_state, review_version (>=0),
current_result_id (uuid|null),
source_kind ∈ {synthetic_demo_patient_manual, synthetic_demo_ocr_confirmed},
presentation_evidence_class ∈ {AUTHORIZED_EDUCATIONAL_INFERENCE, STATUS_ONLY},
values_are_fabricated: false,
research_output (object|null), explanations (object|null, keyed by language)
```

Server-side checks, in order: principal → assignment for this doctor → consent →
snapshot verification → review projection. Refusals: `non_synthetic_source_refused`,
`unsupported_language`, `explanation_unavailable` (never a 500, never a partial
payload). The client renders whatever authorized presentation comes back and
never assembles one itself.

---

## 6. Exact D5-C dependencies (and why the client cannot finish without them)

| Capability | State | Blocking dependency |
| --- | --- | --- |
| `documents.extract` (OCR / text extraction) | `PENDING_D5C` | no served extraction route for the dashboard |
| `documents.confirm` (confirm extracted values) | `PENDING_D5C` | extraction must be authorized first |
| `assessments.create_ocr` (`input_mode: ocr_confirmed`) | `BLOCKED_BY_SCOPE` | route exists, SAFE_SCOPE returns 403 |
| `ocr.to_inference` | `PENDING_D5C` | OCR-to-inference path + receipt ratification |
| `patient_b.display` | `PENDING_D5C` | Central authorization of Patient Display B; no route served |
| `patient.scientific_disclosure` | `PENDING_D5C` | Central decision on any patient-facing science |

Also still `BLOCKED_BY_SCOPE` on the server (the client may send, and must render
the refusal): `doctor.review` and `doctor.follow_up` remain BLOCKED-AI for
publication.

D5-C work is owned by Arena 2; this client must not assume those routes exist.
The three "unsupported" capabilities have **no method or path** in the inventory,
so a test can assert the client never invents one.

---

## 7. Verification performed

- `python -m pytest tests/term1_dashboard/ -q` → **293 passed** (~16 s).
  Groups: `app_shell_and_rtl` 16, `capture_evidence` 12, `contract_and_boundary` 40,
  `docs_and_scope` 12, `doctor_scientific_render` 21, `doctor_workspace` 27,
  `patient_b_design` 17, `patient_isolation` 23, `patient_journey` 47,
  `pinned_ibee` 33, `transport_contract` 32, `ui_catalog` 13.
- `test_transport_contract.py` runs a **real isolated mock HTTP server**
  (`http.server`, ephemeral port, `127.0.0.1`) that speaks the D5-B envelopes:
  login/me/logout, assessment create, review CAS, follow-up 422, notification
  CAS, document upload (multipart) and binary content read, polling to a terminal
  state, timeout and connection failure. No CardioAssist backend is started.
- `test_patient_b_design.py` renders the gated study with Streamlit's `AppTest`
  in both languages and checks the gate, the unreachability from patient and
  doctor sessions (including deep links and forced gate flags), the five cards,
  the zero-to-one scale, and the absence of `%`, bands and thresholds.
- The pinned files are verified twice: SHA-256 against `SOURCES.json`, and git
  blob hash against `6ca8f60e:term1_explanations/…`.
- Screenshots re-captured against a real Streamlit run
  (`captured=31 failed=0 console_errors=0`, IBEE-R1 pin recorded in
  `CAPTURE_REPORT.json`); the browser was driven by Chromium and the Arabic
  screens were inspected for RTL layout, font fallback and mirrored bars. Shot
  `31_patient_b_study_en` is the new proposed-Patient-B design study; shots 27/28
  are its gate and Arabic rendering. `05_patient_assessments_en` now shows the
  redacted patient binding explicitly.

---

## 8. Remaining integration steps (before real backend mode)

1. **Central approval** of the D5-B integration (real backend must not be the
   default before that). Then set the base URL and `enable_http=True` in one
   place — no view changes.
2. **Confirm the served scientific-read route** is deployed (it is a C3
   candidate in D5-B, absent from the shell OpenAPI snapshot). Regenerate that
   snapshot after deployment.
3. **Decide the canonical relative-magnitude wording** (`signed_value` in the
   proposed Patient B contract vs `shap_value` in the served doctor contract)
   before Patient B is ever authorized.
4. **Reconcile the review vocabulary** (`review_state` vs stored decision enum)
   on the server; the client keeps both names and will follow whichever the
   server publishes.
5. **D5-C**: extraction, confirmation, OCR-to-inference, Patient Display B and
   patient scientific disclosure. Until then the client keeps these as explicit
   unsupported states; no frontend switch may authorize them.
6. Swap the demo login/enrolment screens for the HTTP client only after (1) and
   keep the demo transport available for review builds.

## 9. Constraints honoured in this work

- Exclusive scope: only `delivery/term1-dashboard/**`,
  `tests/term1_dashboard/**`, `docs/term1/dashboard/**`.
- No backend, AI, IBEE source, migration, validator or activation-infrastructure
  change; the IBEE-R1 and D5-B branches were read, not modified.
- No engine vendored or recreated; the client only renders authorized content.
- No passwords, signing keys or tokens in repository files or logs.
- Language switching never submits an assessment or runs inference.
- No merge, no deployment; published to `arena/b7a7d9ec-cardioassist-ai` only.
