# C3 Contract Freeze Candidate

**Checkpoint:** CP02 — documentation-only design candidate<br>
**Status:** `PROPOSED — NOT OWNER-RATIFIED; NOT A SERVED CONTRACT`<br>
**Accepted readiness HEAD:** `409f1401065aba19e1ed5f0a6aa6731f472d9937`<br>
**Immutable C2 baseline:** `070aff26aaadf58757c10b2902f655d8feae26b7`<br>
**Gate snapshot:** `A1=INCOMPLETE`, `A2=NOT_RUN`, `A3=NOT_AUTHORIZED`, `B=NOT_AUTHORIZED`, `C3=READINESS_ONLY`, `C4=NOT_STARTED`, `C5=NOT_STARTED`

This file proposes the HTTP contract for D1–D4, M1–M3, H2–H3 and DOC8–DOC9. It does not alter `shared/contracts/`, OpenAPI, runtime code, tests, or the accepted readiness packet. **No C3 route, schema, error, migration, or client change is authorized by this candidate.** Alternatives still requiring owner approval are labelled below.

## 1. Contract decisions and compatibility boundary

### 1.1 Review-state vocabulary

The C3 candidate uses exactly the controlling C0 state vocabulary:

```text
NOT_REVIEWED → ACCEPTED | REJECTED | REASSESSMENT_REQUESTED
```

`NOT_REVIEWED` is the initial state. `review_version` starts at `0` and increments to `1` exactly once for the review on that assessment. A reassessment is a **new assessment row** linked by `reassessment_of_id`; it never resets or overwrites the old assessment, result, review, or version.

The accepted C2 database currently permits only `NOT_REVIEWED` and version `0`. Two existing response schemas enumerate the incompatible values `NOT_REVIEWED`, `IN_REVIEW`, `CHANGED`, `ACCEPTED`:

- `shared/contracts/term1/schemas/term1_assessment_get_response.schema.json`
- `shared/contracts/term1/schemas/term1_me_assessments_response.schema.json`

**CE recommendation:** document and approve a formal pre-release contract amendment for these affected response schemas before a C3 state can be returned. Preserve `shared/contracts/term1/schemas/term1_assessment_create_response.schema.json` and S1 creation semantics: new assessment response remains `review_state: NOT_REVIEWED`; it gains no `review_version` field and its status/body semantics do not change. Do not add `IN_REVIEW` or `CHANGED` aliases.

**Receiving React/Flutter compatibility:** clients generated from the current enum may fail deserialization, exhaustive `switch`/`when` handling, or status rendering when they first receive `REJECTED` or `REASSESSMENT_REQUESTED`. Before release, update generated types, enum parsers, serializers, exhaustive UI branches, fixtures, and contract tests together. Do not map the new values to `ACCEPTED`, `IN_REVIEW`, or `CHANGED`; render the authoritative decision/state. No client repository is changed by CP02.

### 1.2 Common wire rules (candidate)

- All JSON operations use the existing Term 1 envelope: `contract_version: "v1"`. Whether the pre-release schema amendment requires a version bump remains an owner decision; do not silently change the accepted version.
- JSON is UTF-8, duplicate object members and non-finite numbers are rejected, object schemas use `additionalProperties: false`, and timestamps are UTC RFC3339 date-times.
- UUID fields are canonical 36-character UUID strings. SHA-256 fields, where present, are lowercase 64-character hex.
- Authenticated operations require `Authorization: Bearer <session token>`. Wrong role is `403`; role/profile inconsistency retains existing `409 role_profile_mismatch`. Ordinary lookup of unknown, wrong-owner, unrelated-assignment, or revoked doctor-scoped objects follows the non-enumerating `404` contract. For a matching durable replay, first reauthorize live; the inherited C2 replay rule specifies `403 consent_required` or `409 assignment_already_revoked` before any stored body is returned. Administrators receive `403 admin_clinical_content_forbidden` for clinical content.
- Authenticated C3 operations retain the C2 common status baseline (`401`, `403`, `500`, `503`) plus every reachable `409`; the exact existing `503` code/reachability for each operation is still a contract-owner reconciliation item. Use only existing catalogue codes unless an explicit versioned amendment adds one; do not invent a generic `service_unavailable` code.
- Mutating D3, D4, M3 and DOC9 require exactly one `Idempotency-Key` header (1–255 visible ASCII characters; confirm the existing header limit/validation in the contract owner freeze). Use the existing actor-bound durable idempotency helper and 24-hour TTL; no new replay subsystem. The initial success body omits `idempotent_replay`; an authorized matching replay returns the stored public body plus `idempotent_replay: true`, as in the existing helper, and the strict response schema must cover both forms. The existing replay precheck runs before domain/object/consent queries; a matching replay then performs the required live authorization checks before returning its stored public response.
- Every JSON response, including errors, uses `Cache-Control: no-store` and `Pragma: no-cache`. Binary DOC8 responses are buffered and digest-verified before any status/headers/body are sent.
- Cursor lists use `limit` integer `1..100` (default `20`), `cursor` optional string (maximum `96`), and `next_cursor` string or `null` (maximum `96`). Candidate ordering is descending timestamp then descending stable UUID. Cursor contents are server-issued keyset values, bound to the operation, actor and assignment/filter; they contain no patient identifier or clinical value.

## 2. Proposed operation inventory

| ID | Method and candidate path | Role / scope | Idempotency | Candidate success |
|---|---|---|---|---|
| D1 | `GET /v1/doctor/patients` | DOCTOR; caller's active assignments only | No | `200` paginated assignment/patient-label list |
| D2 | `GET /v1/doctor/assignments/{assignment_id}/assessments` | DOCTOR; exact active assignment | No | `200` paginated eligible review queue; empty under current SAFE_SCOPE |
| D3 | `POST /v1/assessments/{assessment_id}/reviews` | DOCTOR; assessment's exact active assignment | Yes; target `assessment_id` | `201` append-only review + effective state/version |
| D4 | `POST /v1/assessments/{assessment_id}/follow-up` | DOCTOR; eligible review under exact active assignment | Yes; target `review_id` | `201` one doctor-authored follow-up + notification IDs |
| M1 | `GET /v1/me/messages` | PATIENT; caller's own inbox | No | `200` paginated messages and associated read state |
| M2 | `GET /v1/me/notifications` | PATIENT; caller's own notifications | No | `200` paginated notifications |
| M3 | `POST /v1/me/notifications/{notification_id}/read` | PATIENT; own notification only | Yes; target `notification_id` | `200` monotonic READ state/version |
| H2 | `GET /v1/me/history` | PATIENT; caller's own history | No | `200` paginated redacted timeline |
| H3 | `GET /v1/doctor/assignments/{assignment_id}/history` | DOCTOR; exact active assignment only | No | `200` paginated assignment-bound timeline |
| DOC8 | `GET /v1/doctor/assignments/{assignment_id}/documents/{document_id}/content` | DOCTOR; bound document within exact active assignment | No | `200` raw verified bytes |
| DOC9 | `POST /v1/doctor/assignments/{assignment_id}/assessments/{assessment_id}/documents/{document_id}/acknowledge` | DOCTOR; exact active assignment, assessment and non-null binding | Yes; target `binding_id` | `200` acknowledgement metadata only |

D3/D4's `{id}` placeholder in older matrix text is proposed as `{assessment_id}` for consistent OpenAPI naming; that is a path-template naming clarification, not a URL-shape change. M3 similarly names `{notification_id}`. Contract owner must approve the exact operation inventory and served OpenAPI composition before implementation.

## 3. Candidate request/response contracts

### 3.1 D1 — assigned patients

**Request:** no body; optional query `limit`, `cursor`. Return active assignments only; do not expose a revoked assignment or raw patient identity.

**Response (`200`):**

```json
{
  "contract_version": "v1",
  "items": [
    {
      "assignment_id": "<uuid>",
      "patient_label": "<synthetic label, 1..64 characters>",
      "active": true
    }
  ],
  "next_cursor": "<string up to 96 characters>"
}
```

`patient_label` is a server-generated synthetic display label only: no real name, contact detail, national identifier, date of birth, or health value. Candidate errors: `400 malformed_request`, `401 authentication_required|invalid_session`, `403 forbidden|admin_clinical_content_forbidden|password_change_required`, `500 internal_error`.

### 3.2 D2 — review queue

**Request:** path `assignment_id` UUID; no body; optional `limit`, `cursor`. Candidate queue includes only assessments for that exact active assignment whose status is `PENDING_REVIEW`, current result is present/verified, and review state is `NOT_REVIEWED`. Stable order: `created_at DESC, assessment_id DESC`.

**Response (`200`):**

```json
{
  "contract_version": "v1",
  "items": [
    {
      "assessment_id": "<uuid>",
      "assignment_id": "<uuid>",
      "status": "PENDING_REVIEW",
      "review_state": "NOT_REVIEWED",
      "review_version": 0,
      "created_at": "<UTC RFC3339>"
    }
  ],
  "next_cursor": "<string up to 96 characters>"
}
```

This queue is status-only in this candidate; it does not expose score, log-odds, SHAP/LIME, artifact digest, raw OCR, or internal diagnostics. With revision-08 SAFE_SCOPE, it returns an empty queue; it must not fabricate eligibility. Candidate errors: `400 malformed_request`, `401`, `403`, `404 assignment_not_found`, `500`.

### 3.3 D3 — append-only review with explicit CAS

**Request (`POST`, `Idempotency-Key` required):**

```json
{
  "contract_version": "v1",
  "expected_review_state": "NOT_REVIEWED",
  "expected_review_version": 0,
  "decision": "ACCEPTED",
  "reason_code": "<closed owner-approved code>",
  "rationale": "<1..500 Unicode characters>"
}
```

Candidate schema bounds: `expected_review_state` is one of the four canonical states; `expected_review_version` is integer `0..1` (only one review transition per assessment); `decision` is one of `ACCEPTED`, `REJECTED`, `REASSESSMENT_REQUESTED`; `reason_code` is a closed, versioned enum with a maximum serialized token length of 64 (the enum values are an owner decision and are intentionally not invented here); `rationale` is required, non-empty after validation, maximum 500 Unicode characters. No extra properties. Whether rationale should be required for every decision is an owner decision; this candidate proposes it as required.

A write is eligible only for the assigned active doctor, an assessment with a genuine current authorized result and `status=PENDING_REVIEW`, and an unused legal transition. CAS must check both expected state and version atomically. Distinguish errors:

- `409 review_conflict`: expected state/version no longer matches, including a concurrent winner.
- `409 review_transition_conflict`: expected pair matches but the requested state transition or review eligibility is illegal.

Do **not** collapse these codes. `REASSESSMENT_REQUESTED` leaves the prior assessment/review immutable and requires a new S1 assessment with `reassessment_of_id` and an approved reason; it never resets the old row.

**Response (`201`):**

```json
{
  "contract_version": "v1",
  "review_id": "<uuid>",
  "assessment_id": "<uuid>",
  "decision": "ACCEPTED",
  "effective_state": "ACCEPTED",
  "review_version": 1,
  "recorded_at": "<UTC RFC3339>"
}
```

The initial `201` omits `idempotent_replay`; an authorized matching replay adds `idempotent_replay: true` without repeating writes. Both forms must be represented in the approved schema. The exact public projection and whether `reason_code` is returned to the doctor require contract-owner approval. Patient projections do not expose the doctor's private rationale; they show only the approved review state and clinician-authored message projection.

Candidate errors: `400 malformed_request|idempotency_key_required`, `401 authentication_required|invalid_session`, `403 forbidden|admin_clinical_content_forbidden|consent_required|password_change_required`, non-enumerating `404 assessment_not_found`, `409 review_conflict|review_transition_conflict|idempotency_key_conflict|idempotency_scope_conflict`, `422 validation_failed`, `500 internal_error`. On a matching replay only, apply the inherited C2 live-reauthorization denial (`403 consent_required` or `409 assignment_already_revoked`) before returning the stored response; ordinary revoked/unassigned object lookup remains non-enumerating `404`. Exact consent and status-to-code mapping is still an owner decision.

### 3.4 D4 — clinician-authored follow-up

**Request (`POST`, `Idempotency-Key` required):**

```json
{
  "contract_version": "v1",
  "review_id": "<uuid>",
  "note": "<1..2000 Unicode characters>",
  "prescription_json": {
    "kind": "EDUCATIONAL_DEMO",
    "items": [
      {"label": "<1..80 characters>", "instruction": "<1..240 characters>"}
    ]
  }
}
```

Candidate bounds: `review_id` UUID must belong to the path `assessment_id`; `note` required, maximum 2,000 characters; `prescription_json` required as object or `null`; if object, no unknown keys, `kind` exactly `EDUCATIONAL_DEMO`, `items` length `1..3`, each `label` 1..80 and `instruction` 1..240 characters, canonical object at most 2,048 UTF-8 bytes. It is a **fictional non-pharmacological educational demo**, not a medical prescription: no medication/drug, dosage, route, frequency, diagnosis, test interpretation, treatment order, or AI-authored content. The exact allowed vocabulary/template and whether these proposed bounds are accepted remain owner decisions. No model/AI may write `note` or `prescription_json`.

Eligibility: current genuine successful result, review decision `ACCEPTED` or `REASSESSMENT_REQUESTED`, active exact assignment, and no prior follow-up for `review_id`. `REJECTED` is ineligible. This candidate does not use C0 §7.4's optional historical-grant alternative; CE must explicitly reconcile that boundary before implementation. Enforce one follow-up per review with a database unique constraint in addition to the transaction check.

**Response (`201`):**

```json
{
  "contract_version": "v1",
  "message_id": "<uuid>",
  "notification_id": "<uuid>",
  "assessment_id": "<uuid>",
  "review_id": "<uuid>",
  "created_at": "<UTC RFC3339>"
}
```

The initial `201` omits `idempotent_replay`; an authorized matching replay adds `idempotent_replay: true` without repeating the message, notification, audit or idempotency effect. Both response forms must be represented in the approved schema.

Candidate errors: common `400/401/403`, non-enumerating `404 assessment_not_found`, `409 duplicate_follow_up|review_conflict|idempotency_key_conflict|idempotency_scope_conflict`, `422 not_reviewed|validation_failed`, `500 internal_error`. On a matching replay only, apply the inherited C2 live-reauthorization denial (`403 consent_required` or `409 assignment_already_revoked`) before returning the stored response; ordinary revoked/unassigned object lookup remains non-enumerating `404`. The exact status for a stale/missing result is a contract-owner decision; it must fail closed with no write.

### 3.5 M1 — patient inbox

**Request:** no body; optional `limit`, `cursor`. Caller sees only messages addressed to their patient account.

**Response (`200`):**

```json
{
  "contract_version": "v1",
  "items": [
    {
      "message_id": "<uuid>",
      "assessment_id": "<uuid>",
      "review_id": "<uuid>",
      "body": "<doctor-authored note>",
      "prescription_json": null,
      "created_at": "<UTC RFC3339>",
      "notification_id": "<uuid>",
      "delivery_state": "DELIVERED",
      "notification_version": 1,
      "read_at": null
    }
  ],
  "next_cursor": null
}
```

No reviewer account ID, assignment ID, private rationale, inference output, or other patient's identifier is included. `prescription_json` follows the strict D4 educational-demo schema. Candidate errors: `400 malformed_request`, `401 authentication_required|invalid_session`, `403 admin_clinical_content_forbidden|forbidden`, `500`.

### 3.6 M2 — patient notifications

**Request:** no body; optional `limit`, `cursor`.

**Response (`200`):**

```json
{
  "contract_version": "v1",
  "items": [
    {
      "notification_id": "<uuid>",
      "type": "FOLLOW_UP_AVAILABLE",
      "message_id": "<uuid>",
      "delivery_state": "DELIVERED",
      "version": 1,
      "created_at": "<UTC RFC3339>",
      "read_at": null
    }
  ],
  "next_cursor": null
}
```

`type` is a closed enum and the response uses a strict message/system-notice union. A follow-up notification has non-null `message_id`, null `system_event_key`, and candidate type `FOLLOW_UP_AVAILABLE`. A system notice has null `message_id`, a closed `system_*` type (candidate `system_review_recorded` only if D3 notification is approved), and a unique server-generated `system_event_key` derived from event type, recipient and source object. The final enum and whether D3 creates a notice are owner decisions. Never expose `system_event_key`, internal idempotency hashes, other recipients, or audit metadata. GET is side-effect-free.

### 3.7 M3 — mark own notification read (version CAS)

**Request (`POST`, `Idempotency-Key` required):** `{"contract_version":"v1","expected_version":1}` where `expected_version` is an integer `0..9007199254740991`. The authenticated PATIENT request is self-scoped; run durable-idempotency precheck before querying notification ownership, then resolve the exact caller-owned notification without disclosing any other user's ID or state.

**Initial response (`200`):** `{"contract_version":"v1","notification_id":"<uuid>","delivery_state":"READ","version":2,"read_at":"<UTC RFC3339>"}`. An authorized matching replay adds `idempotent_replay: true` without repeating writes; both forms must be covered by the approved response schema.

Transitions are the C0 state machine only: `PENDING→READ`, `DELIVERED→READ`; `READ` is terminal. A repeated read with the current expected version is idempotent: it returns the original `read_at` and does not increment version again. An expected-version mismatch is `409 version_conflict`; no stale write is allowed. Exact policy for a same-key replay after state/version change is inherited from the existing idempotency helper plus live authorization.

Candidate errors: `400 malformed_request|idempotency_key_required`, `401`, non-enumerating `404 not_found`, `409 version_conflict|idempotency_key_conflict|idempotency_scope_conflict`, `500`.

### 3.8 H2 — patient-owned longitudinal history

**Request:** no body; optional `limit`, `cursor`.

**Response (`200`):** a redacted timeline envelope with `contract_version`, `items`, `next_cursor`. Candidate item union (strict `kind` discriminator):

- `ASSESSMENT`: `assessment_id`, `status`, `review_state`, `created_at`.
- `REVIEW`: `review_id`, `assessment_id`, `decision`, `recorded_at`; no private rationale or reviewer user ID.
- `MESSAGE`: the M1 patient message projection.
- `NOTIFICATION`: the M2 patient notification projection.

Stable order is timestamp descending then `(kind, resource_uuid)` descending; cursor must bind to the patient actor and route. Patient-owned reads require a valid patient account/session but **do not require an active doctor assignment**. Consent withdrawal does not erase the patient's own history. The candidate emits no research score; score remains blocked until B. Exact union field set, inclusion of review items, and cursor encoding need owner sign-off.

### 3.9 H3 — doctor history for one active assignment

**Request:** path `assignment_id` UUID; no body; optional `limit`, `cursor`.

**Response (`200`):** paginated timeline containing only records whose stored `assignment_id` equals the path assignment and whose active assignment is owned by the caller. Candidate union includes D2 assessment status/state/version, append-only review metadata, clinician-authored follow-up, and DOC9 acknowledgement metadata (never report bytes). No history from a different or revoked assignment is visible; reassignment does not transfer old history. Exact union and whether DOC9 acknowledgement appears in H3 need owner approval.

### 3.10 DOC8 — bound report download

**Request:** GET path `assignment_id` and `document_id`; no body and no idempotency key. There must be at least one immutable `assessment_document` binding for the document within the exact active assignment. Return only the document content; never use a patient-owned document ID as authority by itself.

**Response (`200`):** raw buffered bytes, at most `5 MiB`, with the stored safe media type and sanitized attachment filename; `Cache-Control: no-store`, `Pragma: no-cache`, `X-Content-Type-Options: nosniff`, `Content-Security-Policy: default-src 'none'`, strict `Content-Disposition`. Before sending headers/body verify both `medical_document.content_sha256` and every applicable binding's `document_sha256_at_bind`. Any length/hash mismatch returns `409 document_integrity_mismatch` with zero binary bytes. Whether to add `assessment_id` to disambiguate multiple bindings is an explicit owner decision; this candidate retains the matrix path and fails closed if matching binding digests disagree.

Candidate errors: `401`, `403 admin_clinical_content_forbidden|forbidden`, non-enumerating `404 document_not_found|assignment_not_found`, `409 document_integrity_mismatch`, `500`, `503`.

### 3.11 DOC9 — acknowledgement only; note removal requires amendment approval

**Request (`POST`, `Idempotency-Key` required):**

```json
{
  "contract_version": "v1",
  "binding_id": "<non-null UUID>",
  "extraction_id": null,
  "extraction_version": null
}
```

`binding_id` must resolve exactly to `assessment_document.binding_id` for the path assessment, assignment and document. `extraction_id` and `extraction_version` are either both `null` for a manual binding or both non-null and exactly match that immutable binding. `note` is **omitted from this candidate**; the current C2 API/OCR document still contains the optional note until an owner-approved, documented pre-release amendment is recorded. The recommendation is to remove the optional note before first implementation; once that amendment is effective, strict validation rejects any undeclared `note` rather than ignoring it. Do not change the currently described served behavior before the amendment is approved.

**Response (`200`):**

```json
{
  "contract_version": "v1",
  "acknowledgement_id": "<uuid>",
  "assignment_id": "<uuid>",
  "assessment_id": "<uuid>",
  "document_id": "<uuid>",
  "binding_id": "<uuid>",
  "extraction_id": null,
  "extraction_version": null,
  "acknowledged_at": "<UTC RFC3339>"
}
```

The initial `200` omits `idempotent_replay`; an authorized matching replay adds `idempotent_replay: true` without repeating acknowledgement/event/audit writes. Both forms must be represented in the approved schema.

DOC9 means only “the assigned doctor acknowledged this bound document”; it is not clinical verification. Candidate errors: `400`, `401`, `403 consent_required|forbidden|admin_clinical_content_forbidden`, non-enumerating `404`, `409 extraction_version_conflict|document_acknowledgement_exists|idempotency_key_conflict|idempotency_scope_conflict`, `500`. On a matching replay only, apply the inherited C2 live-reauthorization denial (`403 consent_required` or `409 assignment_already_revoked`) before returning the stored response; ordinary revoked/unassigned object lookup remains non-enumerating `404`. Whether duplicate acknowledgement maps to a new code or an existing `concurrency_conflict` requires owner approval.

## 4. Error and replay crosswalk (candidate)

The operation-level codes below are candidate domain mappings. Every authenticated operation also carries the C2 common status baseline and role/profile rules in §1.2; exact existing `503` code/reachability per operation remains for contract-owner reconciliation.

| Condition | HTTP/code to preserve or ratify |
|---|---|
| Auth missing/invalid | `401 authentication_required` / `401 invalid_session` |
| Wrong role/admin clinical access | `403 forbidden` / `403 admin_clinical_content_forbidden` |
| Unknown/unrelated/revoked doctor-scoped object | `404 assessment_not_found`, `assignment_not_found`, `document_not_found`, or `not_found`; never enumerate |
| Expected review state/version mismatch or competing winner | `409 review_conflict` |
| Illegal review-state transition | `409 review_transition_conflict` |
| Stale notification version | `409 version_conflict` |
| Matching replay fails live consent/assignment reauthorization | Inherited C2 replay denial: `403 consent_required` or `409 assignment_already_revoked`; no cached body is returned. Ordinary unknown/wrong-owner/unassigned object lookup remains non-enumerating `404`. |
| Follow-up already exists for `review_id` | `409 duplicate_follow_up` |
| DOC9 extraction pair differs from immutable binding | `409 extraction_version_conflict` |
| Same idempotency identity, changed payload | `409 idempotency_key_conflict` |
| Same actor/key but different operation/target | `409 idempotency_scope_conflict` |
| Invalid field/value | `422 validation_failed` or a newly ratified C3-specific validation code |
| Missing/stale inference result or ineligible review | Fail closed; candidate `409 review_transition_conflict` for D3 and `422 not_reviewed` for D4, subject to explicit error-catalogue ratification |
| Tampered DOC8 stored or bind-time bytes | `409 document_integrity_mismatch` before binary response |

All messages are static and contain no submitted content, account/object identifier, note, prescription, OCR text, score, secret, model detail or SQL exception. The exact new C3 catalogue and status assignments must be versioned and approved before contract freeze; existing C1/C2 meanings remain unchanged.

## 5. Owner decisions required before this can become a freeze

1. Confirm `contract_version` treatment and the formal pre-release amendment for the two existing review-state schemas; update React/Flutter generated contracts in a separate client-authorized workstream.
2. Ratify exact D3 reason-code values, rationale requirement/bounds, response projection and error behavior, including the distinct C0 conflict codes.
3. Ratify D4 note and educational-demo prescription language/schema bounds; no medication orders, diagnosis, or AI author.
4. Ratify M2 notification `type` values and synchronous local `DELIVERED` meaning; retain GET as read-only.
5. Approve H2/H3 union projections and DOC8 multi-binding behavior/route parameter choice.
6. Approve DOC9 note removal by explicit amendment, and approve the event-ID correlation design in `C3_SCHEMA_AND_TRANSACTION_DESIGN.md`.
7. Reconcile the API matrix's `{id}` placeholders and C3 OpenAPI/schema inventory without changing existing source files in CP02.

## 6. Source references

- [Accepted CP01-R1 readiness packet](../TERM1_C3_DOCTOR_WORKFLOW_READINESS_PACKET_20261201.md)
- [C0 architecture and contracts](../TERM1_C0_ARCHITECTURE_AND_CONTRACTS.md), especially §§4, 7.3–7.4, 8
- [Term 1 API integration matrix](../TERM1_API_INTEGRATION_MATRIX.md), D1–D4/M1–M3/H2–H3
- [C2 API/OCR contract](../TERM1_C2_API_AND_OCR_CONTRACT_SPEC_20261127.md), S1/S2/S3 and DOC8/DOC9
- [C2 schema/migration specification](../TERM1_C2_SCHEMA_AND_MIGRATION_SPEC_20261127.md), assessment and document-binding constraints
- [C2 shared-interface reconciliation](../TERM1_C2_SHARED_INTERFACE_RECONCILIATION_20261128.md)

**No tests or runtime operations were run for this candidate.**
