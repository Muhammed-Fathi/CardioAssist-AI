# C3 CP02-R1 Final Design Dispositions

**Checkpoint:** CP02-R1 — focused, documentation-only disposition<br>
**Disposition status:** `CENTRAL ENGINEERING RECOMMENDATIONS — OWNER RATIFICATION PENDING; NO IMPLEMENTATION AUTHORIZED`<br>
**Branch:** `arena/4cda2423-cardioassist-ai`<br>
**Verified entry HEAD / tree:** `3f0ae36d9cbf696c68247526b50bddd102bbb60b` / `05cb20e864145b1f1cc1ecbc9ed9d9c1c1fb98a9`<br>
**Accepted CP01-R1 parent:** `409f1401065aba19e1ed5f0a6aa6731f472d9937`

This is one focused addendum to the CP02 design candidate. It records the seven R1 recommendations and proposed amendments; **none is a ratified served contract or implementation grant**. The existing CP02 five documents and accepted CP01-R1 packet remain unchanged. Where this addendum tightens an earlier CP02 proposal, it identifies the proposed correction without editing that document.

## 1. Refreshed A1 ownership and migration dependency

At entry, the active A1 branch was refreshed once from GitHub:

- Branch: `arena/86a17d3f-cardioassist-ai`
- HEAD: `0ccb4227853b8e41f4a3af6e40e9e7cf79fbd903`
- Tree: `3190a389c3abcdb2c58ef3bfac374bb0640f8da4`
- Compare: accepted C2 baseline `070aff26aaadf58757c10b2902f655d8feae26b7` → A1 HEAD; `ahead_by=28`, `behind_by=0`, **71 changed paths**.

All 71 paths in this snapshot are Arena 1-owned. Arena 2 must not edit, rename, delete, or reassign them. This is a path-ownership snapshot, not a semantic review or a promise about a later A1 head; refresh it again before any implementation grant.

```text
.gitignore
ai/inference.py
backend/app/term1_c2/__init__.py
backend/app/term1_c2/coalition_oracle.py
backend/app/term1_c2/dormant_preflight.py
backend/app/term1_c2/lime_evidence.py
backend/app/term1_c2/proposed_response.py
backend/app/term1_c2/verify_local_bundle.py
backend/app/term1_c2/worker.py
backend/app/term1_c2/worker_client.py
docs/term1/TERM1_A1_1_R1_BOUNDARY_STATUS.md
docs/term1/TERM1_A1_1_R2_NATIVE_SYNTHETIC_ACCEPTANCE.md
docs/term1/TERM1_A1_1_R2_WINDOWS_PROTECTED_STAGING_RUNBOOK.md
docs/term1/TERM1_A1_2_CONDITIONAL_HISTORICAL_BUNDLE_VERIFICATION.md
docs/term1/TERM1_A1_4_MIGRATION_DEPENDENCY_FORECAST.md
docs/term1/TERM1_A1_A3_ACTIVATION_AND_IPC_RECONCILIATION_PROPOSED.md
docs/term1/TERM1_A1_ACTIVATION_SIGNATURE_PROPOSAL.md
docs/term1/TERM1_A1_EMPIRICAL_A2_ALTERNATIVE_PROPOSED.md
docs/term1/TERM1_A1_EMPIRICAL_RATIFICATION_DRAFT.md
docs/term1/TERM1_A1_EXECUTION_CHECKPOINT.md
docs/term1/TERM1_A1_IPC_AMENDMENT_PROPOSED.md
docs/term1/TERM1_A1_OWNER_LOCAL_A2_WORKING_NOTES.md
docs/term1/TERM1_A1_PRODUCER_EVIDENCE_AMENDMENT_PROPOSED.md
docs/term1/TERM1_A1_R1_R4_SECURITY_DESIGN.md
docs/term1/TERM1_A1_R3_EXACT_ACTIVATION_PROPOSAL.md
docs/term1/TERM1_A1_WINDOWS_A2_CONDITIONAL_RUNBOOK.md
docs/term1/TERM1_A1_WINDOWS_SYNTHETIC_CUSTODY_TEST.md
scripts/verify_a1_1_windows_protected_staging.ps1
term1_ai_worker/__init__.py
term1_ai_worker/captured_bundle.py
term1_ai_worker/conditional_historical.py
term1_ai_worker/empirical_authorization.py
term1_ai_worker/empirical_compatibility.py
term1_ai_worker/independent_checks.py
term1_ai_worker/lime_wire.py
term1_ai_worker/manifest_evidence.py
term1_ai_worker/producer_compatibility.py
term1_ai_worker/scientific_wire.py
term1_ai_worker/staged_integrity.py
term1_ai_worker/strict_json.py
term1_ai_worker/synthetic_verification.py
term1_ai_worker/verified_bytes.py
term1_ai_worker/verify_local_bundle.py
term1_ai_worker/windows_bundle_capture.py
term1_ai_worker/windows_custody.py
term1_ai_worker/windows_protected_staging.py
term1_ai_worker/windows_stage_security.py
term1_ai_worker/windows_stage_worker_probe.py
tests/backend/c2/test_a1_disabled_api.py
tests/backend/c2/test_a1_synthetic_activation_sql.py
tests/backend/c2_core/test_a1_dormant_preflight.py
tests/backend/term1_c2/__init__.py
tests/backend/term1_c2/synthetic_a3_harness.py
tests/backend/term1_c2/test_coalition_oracle.py
tests/backend/term1_c2/test_disabled_worker.py
tests/backend/term1_c2/test_proposed_response.py
tests/backend/term1_c2/test_synthetic_a3.py
tests/backend/term1_c2/test_verify_launcher.py
tests/experiments/test_term1_admission_checkpoint.py
tests/experiments/test_term1_captured_bundle.py
tests/experiments/test_term1_conditional_historical.py
tests/experiments/test_term1_empirical_compatibility.py
tests/experiments/test_term1_independent_checks.py
tests/experiments/test_term1_lime_wire_policy.py
tests/experiments/test_term1_manifest_evidence.py
tests/experiments/test_term1_staged_integrity.py
tests/experiments/test_term1_verified_byte_loader.py
tests/experiments/test_term1_verified_bytes.py
tests/experiments/test_term1_windows_bundle_capture.py
tests/experiments/test_term1_windows_custody.py
tests/experiments/test_term1_windows_protected_staging.py
```

**A1 / migration boundary:** `A1_1=ACCEPTED_SYNTHETIC_NATIVE`; `A1_2=CORRECTION_IN_PROGRESS`; A1 remains incomplete. Central Engineering has **not** accepted A1's proposed out-of-Alembic activation DDL. The recommendation is a reviewed dormant activation scaffold, followed by C3 in one linear Alembic history. Dormant schema presence must not authorize inference, create a result, or weaken revision-08 `SAFE_SCOPE`. A1's final migration design, revision ID and C3 parent remain pending. Do not reserve, author, or execute a migration; do not edit revisions 01–08 or create a second head. The C3 parent can be assigned only after the A1 owner and one migration owner settle the durable persistence boundary and the linear history.

## 2. Focused design dispositions

### R1-01 — Review state, compatibility, reason codes and D3 response

**Recommendation:** Retain exactly `NOT_REVIEWED → ACCEPTED | REJECTED | REASSESSMENT_REQUESTED`, one terminal review transition per assessment, explicit `expected_review_state` plus `expected_review_version` CAS, and distinct `409 review_conflict` versus `409 review_transition_conflict`. Recommend a documented **pre-release v1 response-schema amendment**, not unnecessary version proliferation, subject to React/Flutter receiving-client compatibility approval. Preserve S1's status-only creation response and existing optional `reassessment_of_id` / `reassessment_reason` request fields and pair rule (both absent/null together or both supplied together); reassessment creates a new assessment and never resets the old review/result. No `IN_REVIEW` or `CHANGED` aliases.

**Complete proposed closed `reason_code` vocabulary** (request field; owner ratification pending):

| D3 `decision` | Permitted `reason_code` values |
|---|---|
| `ACCEPTED` | `REVIEW_COMPLETE` |
| `REJECTED` | `OUT_OF_SCOPE`, `UNSUPPORTED_INPUT`, `DUPLICATE_OR_SUPERSEDED` |
| `REASSESSMENT_REQUESTED` | `INPUT_CLARIFICATION_REQUESTED`, `DOCUMENT_CLARIFICATION_REQUESTED`, `UPDATED_INFORMATION_REQUESTED` |

The enum is workflow-only, not a diagnosis, risk category, or clinical conclusion. Require exactly one decision-compatible code; do not accept free-form reason codes. The existing S1 `reassessment_reason` remains a separate field and is not replaced by this enum.

**Exact proposed D3 wire inventory:**

- Request: `contract_version`, `expected_review_state`, `expected_review_version`, `decision`, `reason_code`, `rationale` (doctor-authored, bounded to 500 characters; whether it is mandatory is an owner decision).
- Initial `201 Created` response: `contract_version`, `review_id`, `assessment_id`, `decision`, `reason_code`, `effective_state`, `review_version`, `recorded_at`. Do not return `rationale`, scores or research diagnostics.
- Exact replay response: return the stored `201` public fields plus `idempotent_replay: true`, after live reauthorization. The initial response omits that marker. Both strict response forms must be represented in the approved schema.

**Owner-only:** Approve the enum, rationale requirement, field-level schema, response amendment, and documented React/Flutter parser/rendering compatibility before release.

### R1-02 — Database-level review, follow-up and notification consistency

**Recommendation:** A valid assessment state/version pair alone must not authorize a transition. Add an explicit `assessment.current_review_id` pointer and two deferred composite foreign keys to represent the one-to-one relationship in both directions:

```text
assessment UNIQUE(assessment_id, current_review_id)
assessment_review UNIQUE(assessment_id, review_id)
assessment (assessment_id, current_review_id)
  → assessment_review (assessment_id, review_id) DEFERRABLE INITIALLY DEFERRED
assessment_review (assessment_id, review_id)
  → assessment (assessment_id, current_review_id) DEFERRABLE INITIALLY DEFERRED
```

Keep `UNIQUE(assessment_id)` on the review row. A review transaction inserts the immutable review, then updates `assessment.current_review_id`, `review_state`, and `review_version` under the expected-state/version CAS; commit succeeds only when the deferred pair agrees. Checks enforce `NOT_REVIEWED / version 0 / current_review_id NULL`, or one of the three decision states / version 1 / non-null matching review. The assessment update trigger also verifies that the row's decision, assessment, assignment and reviewer match the transition. Thus a direct SQL terminal-state update without its review row, or an orphan review row without the matching assessment pointer, fails the FK/trigger boundary when managed connections enforce `PRAGMA foreign_keys=ON`.

For exact composite bindings, retain the existing parent `UNIQUE(assessment_id, assignment_id)` and add the exact referenced parent keys: `assessment_review UNIQUE(assessment_id, review_id)` and `UNIQUE(assessment_id, assignment_id, review_id)`. Add `assignment_id` to the proposed follow-up row and bind `(assessment_id, assignment_id, review_id)` to that exact review. A follow-up insert guard checks that `author_user_id` is an active doctor mapped to the same exact assignment and reviewer; no reassignment or historical grant substitutes.

For C3 notification sources, propose explicit `assessment_id` and `review_id` references plus these exact source relationships: a follow-up notice binds `(message_id, assessment_id, review_id)` to one follow-up; a `system_review_recorded` notice binds `(assessment_id, review_id)` to one review. Add the required exact composite parent `UNIQUE` keys. A database trigger resolves `assessment.patient_id` through the existing patient/user profile mapping and requires `recipient_user_id` to be that assessment's patient. This prevents a message/review/assessment mismatch or a notification addressed to another patient. The added pointer/source fields and reciprocal FK strategy are proposed C3 schema amendments, not accepted schema changes.

**Read-state invariants:** `read_at IS NULL` exactly for `PENDING` and `DELIVERED`; `read_at IS NOT NULL` exactly for `READ`. Set it once on the transition to `READ`; never clear or rewrite it. Recommend `0 <= version <= 2` and the only state/version pairs `PENDING/0`, `DELIVERED/1`, `READ/1` (direct `PENDING→READ`) or `READ/2` (`DELIVERED→READ`). Every state transition CASes the expected version and increments exactly once; an idempotent repeated `READ` at the current version returns the same timestamp without increment. Stale version is `409 version_conflict`.

Preserve every selected-parent inference pointer, generation/fence, assignment, consent and security trigger. Replace only the specifically approved review guard; do not weaken the A1 parent or revision-08 `SAFE_SCOPE` behavior.

**Owner-only:** Approve the cyclic deferred-FK feasibility, required parent uniqueness, trigger behavior, source columns and recipient mapping after the A1 migration parent is known. Prove it on a disposable populated predecessor; no migration is authored in this checkpoint.

### R1-03 — Permanent business uniqueness and durable idempotency

**Finding:** The CP02 schema candidate omitted row-level `idempotency_key_hash` fields that controlling C0 lists as `UNIQUE` on `assessment_review`, `follow_up_message`, and `notification_record`. The existing `durable_idempotency` table instead stores an actor/operation/target tuple and replay body for a 24-hour TTL; it does not alone prevent a second business action after expiry.

**Recommendation:** Restore all three C0 row-level hash fields; do not remove them. Keep `durable_idempotency` as the source of exact in-TTL response replay. To reconcile C0's per-row `UNIQUE` with the existing actor-scoped replay tuple without making identical raw keys collide across unrelated actors/targets, propose an explicitly ratified, domain-separated digest:

```text
idempotency_key_hash = HMAC(idempotency_pepper,
  "term1.c3.row-idempotency.v1" || canonical(
    replay_scope, existing_key_hash, actor_binding, operation, target_ref))
```

Store only this digest, never the raw header, payload, note, or response in the business row. This derivation is a proposed C0 amendment; owner approval must confirm the exact HMAC domain/key lifecycle and hash compatibility. Reuse the existing `durable_idempotency` helper and ordering: precheck the complete actor/operation/target identity before domain/object/consent reads; when a matching row exists, perform live assignment/consent reauthorization before returning its stored public body. Preserve the existing tuple, request fingerprint, replay redaction, and 24-hour TTL.

Permanent uniqueness then has two layers: the digest prevents re-execution of the same complete replay identity after its TTL row expires; domain constraints prevent a different key from duplicating the business effect (`UNIQUE(assessment_id)` review, `UNIQUE(review_id)` follow-up, unique message/system-event source, and DOC9 `UNIQUE(assignment_id, assessment_id, binding_id)`). `READ` is permanently monotonic and version-CASed. After TTL expiry, do **not** return an old body: a matching permanent digest is a consumed-key conflict (`409 idempotency_key_conflict`, proposed); a competing different key that hits a business unique/CAS constraint is the domain conflict (`409 review_conflict`, `409 concurrency_conflict`, or `409 version_conflict` as applicable). Within TTL, an identical tuple/fingerprint is the normal replay; changed payload is `409 idempotency_key_conflict`, and same actor/key on another operation/target is `409 idempotency_scope_conflict`. This distinguishes replay from a different-key race.

**DOC9 target amendment:** C2's current DOC9 contract says `target_ref=document_id`; CP02 proposed `target_ref=binding_id`. Recommend a documented pre-implementation amendment to `target_ref=binding_id`, because `binding_id` is the immutable, non-null, unique acknowledged object (including manual bindings). Keep the operation and path unchanged. Fingerprint all path IDs plus `binding_id` and the submitted extraction pair. This is an explicit proposed change; the current C2 contract is not edited here.

**Owner-only:** Ratify the C0 row-field/digest reconciliation, post-TTL error semantics, different-key domain errors, and DOC9 target-ref amendment. Do not silently drop row-level fields or imply the existing 24-hour replay row is permanent.

### R1-04 — DOC8 integrity and DOC9 event/acknowledgement boundary

**DOC8 recommendation:** Keep the exact existing URL `GET /v1/doctor/assignments/{assignment_id}/documents/{document_id}/content`; do not add an `assessment_id` path segment. Resolve the exact active assignment and every applicable binding for that document within it. Before any binary response headers/body, verify the stored `medical_document.content_sha256` and **all applicable exact-assignment** `assessment_document.document_sha256_at_bind` values. If no exact binding exists, use non-enumerating `404`; if stored or bind-time digests disagree, return `409 document_integrity_mismatch` with zero binary bytes. No C2 document/OCR behavior changes.

**DOC9 recommendation:** Remove the optional `note` by an explicit pre-implementation contract amendment; after that amendment, strict schema validation rejects an undeclared `note`. Keep acknowledge-only semantics, non-null `binding_id`, `UNIQUE(assignment_id, assessment_id, binding_id)`, immutable acknowledgement, exact extraction pair, and no clinical-verification claim. For manual binding, both `extraction_id` and `extraction_version` are `NULL`; `binding_id` remains non-null.

The accepted `extraction_event` already has `actor_role` and `field_diffs_json`; retain both columns and its existing no-update/no-delete triggers. Recommend a non-null, unique, deferrable `document_acknowledgement.extraction_event_id` FK and this single-transaction **acknowledgement-first** order (this replaces the event-first sketch in the earlier CP02 candidate; the existing file remains unchanged):

1. Generate `event_id`; insert acknowledgement first, bound to the exact binding/assignment/assessment/doctor and referencing the not-yet-inserted event through `DEFERRABLE INITIALLY DEFERRED` FK.
2. Insert `DOCTOR_ACKNOWLEDGED` event with `actor_user_id=doctor_user_id`, `actor_role='DOCTOR'`, exact bound `document_id` and extraction pair, and empty metadata-only `field_diffs_json`.
3. A `BEFORE INSERT` guard on `DOCTOR_ACKNOWLEDGED` requires the matching acknowledgement already exists for that event ID and verifies actor, role, document, assignment, binding and exact extraction pair. A direct SQL event insert without its acknowledgement therefore aborts. The deferred FK requires the event to exist by commit; schema verification additionally checks FK enablement and absence of unmatched ack/event rows.
4. Append metadata-only audit and durable idempotency response; commit all four effects atomically or roll them all back.

Never alter the accepted extraction-event columns or immutability rules. This design also prevents a wrong actor/event pair and prevents a second acknowledgement even when extraction IDs are NULL.

**Owner-only:** Approve the note/target-ref amendments, deferred-FK ordering and trigger semantics, replay auth, and exact DOC8 response errors before implementation.

### R1-05 — Required D3 notification and lifecycle

The current API matrix includes notification in D3's atomic review effects. **Do not make it optional** absent an explicit API-matrix amendment. Recommend exactly one deterministic `system_review_recorded` notice for every successful D3 review, with `message_id=NULL`, a closed `system_*` type, and a unique server-derived `system_event_key` based on event type, recipient and review/source object. Enforce one notice per review independently of idempotency TTL.

Recommend exactly one `FOLLOW_UP_AVAILABLE` notification with non-null `message_id` per successful D4 follow-up; its assessment, review, message and recipient must match the same patient. D3/D4 review/message, notification, audit and durable idempotency effects commit together. Local-only inbox publication synchronously performs `PENDING→DELIVERED` before commit; `DELIVERED` means durably available in the local inbox, not external delivery. No push/email/SMS, external outbox, background worker or GET side effect. Keep only `PENDING→DELIVERED`, `PENDING→READ`, `DELIVERED→READ`; `READ` terminal, every transition version-CASed, and repeated read idempotent.

**Owner-only:** Ratify the system type/key derivation, same-transaction local publication semantics and exact D3/D4 response notification fields. Any removal of D3 notice requires an explicit owner-approved amendment.

### R1-06 — Authorization and closed educational-demo vocabulary

Require active authenticated actor/session/account and role checks. Doctor D1–D4/H3/DOC8/DOC9 operations use the exact active assignment; D3/D4/DOC9 writes and their replays recheck applicable active synthetic-demo consent and assignment. No historical assignment grants. Patient-owned H2/M1/M2/M3 are self/recipient scoped and do not require an unrelated doctor assignment; revoked doctor access does not remove the patient's own history/inbox. Preserve non-enumerating ordinary object lookup and live reauthorization before any replay body is returned. This active-only recommendation must be explicitly reconciled with C0 §7.4's optional historical-grant clause before implementation.

D4 remains doctor-authored and at most one follow-up per review. To keep its prescription-like demo object non-clinical without trusting free-text instructions, recommend this strict object (or `null`):

```json
{
  "kind": "EDUCATIONAL_DEMO",
  "items": [
    "REVIEW_FABRICATED_REPORT",
    "PRACTICE_INPUT_COMPLETENESS",
    "DISCUSS_DEMO_LIMITATIONS",
    "PREPARE_DEMO_FOLLOW_UP_QUESTIONS"
  ]
}
```

`kind` is constant; `items` is 1–3 unique values from that closed enum; no additional properties, labels, or free-text instructions. Display text is server/client-owned educational copy, not generated by AI. No real medication, dosage, diagnosis, treatment order, clinical prescription or AI-authored follow-up. The separate bounded doctor-authored note remains subject to the D4 contract owner. No unrelated assignment or historical grant may authorize D4.

**Owner-only:** Ratify the consent matrix per operation, active-only treatment versus C0 historical-grant wording, patient self-read scope, author identity binding and closed educational vocabulary.

### R1-07 — Contract/error completeness, histories, cursors and OpenAPI inventory

The proposed future OpenAPI inventory is exactly:

| ID | Method and path |
|---|---|
| D1 | `GET /v1/doctor/patients` |
| D2 | `GET /v1/doctor/assignments/{assignment_id}/assessments` |
| D3 | `POST /v1/assessments/{assessment_id}/reviews` |
| D4 | `POST /v1/assessments/{assessment_id}/follow-up` |
| M1 | `GET /v1/me/messages` |
| M2 | `GET /v1/me/notifications` |
| M3 | `POST /v1/me/notifications/{notification_id}/read` |
| H2 | `GET /v1/me/history` |
| H3 | `GET /v1/doctor/assignments/{assignment_id}/history` |
| DOC8 | `GET /v1/doctor/assignments/{assignment_id}/documents/{document_id}/content` |
| DOC9 | `POST /v1/doctor/assignments/{assignment_id}/assessments/{assessment_id}/documents/{document_id}/acknowledge` |

**Exact proposed wire shapes and replay variants:** D3 uses the request and initial/replay response fields in R1-01. Retain candidate D4 request fields `contract_version,review_id,note,prescription_json` and `201` response fields `contract_version,message_id,notification_id,assessment_id,review_id,created_at`; `note` retains the candidate-required doctor-authored 1–2,000-character bound, subject to D4 owner ratification, while `prescription_json` follows the stricter closed vocabulary in R1-06. M3 request fields are `contract_version,expected_version`; `200` success fields are `contract_version,notification_id,delivery_state,version,read_at`. DOC9 request fields are `contract_version,binding_id,extraction_id,extraction_version` (the extraction pair is both null for a manual binding or exactly matches the immutable binding); its `200` success fields are `contract_version,acknowledgement_id,assignment_id,assessment_id,document_id,binding_id,extraction_id,extraction_version,acknowledged_at`. Each is strict with no undeclared properties. For D3/D4/M3/DOC9, initial success responses omit `idempotent_replay`; an authorized, identical in-TTL replay returns the stored status/body plus `idempotent_replay:true`, after live authorization. GETs are read-only and have no replay variant. Paginated JSON responses use `{contract_version,items,next_cursor}`; DOC8 returns only pre-header verified binary bytes.

Keep DOC8's path exactly as listed. This is a proposed inventory only; do not modify the served OpenAPI, current C2 schemas, or any existing contract in this checkpoint.

**History unions:** H2 is a redacted patient-owned union of (1) assessment: `assessment_id,status,review_state,created_at`; (2) review: `review_id,assessment_id,decision,recorded_at`; (3) message: `message_id,assessment_id,review_id,body,prescription_json,created_at,notification_id,delivery_state,notification_version,read_at`; (4) notification: `notification_id,type,message_id|null,delivery_state,version,created_at,read_at`. H3 is assignment-scoped and contains the same assessment/review/message metadata plus DOC9 acknowledgement metadata `acknowledgement_id,assessment_id,document_id,binding_id,acknowledged_at`. Neither history includes rationale, internal audit fields, OCR text, scores or model diagnostics; no record from another/revoked assignment is exposed to a doctor. Exact strict schemas require owner approval.

**Cursor proposal:** All cursor lists use `limit=1..100` (default 20), an opaque cursor of at most **96 ASCII characters**, and `next_cursor` string or `null`. Use stable `(event_time DESC, kind_rank ASC, resource_uuid ASC)` ordering; each single-type list uses its one fixed rank, while H2/H3 use `ASSIGNMENT=5`, `ASSESSMENT=10`, `REVIEW=20`, `MESSAGE=30`, `NOTIFICATION=40`, `ACKNOWLEDGEMENT=50`. `event_time` is the source row's UTC creation/recording/acknowledgement timestamp; UUID breaks remaining ties. Proposed fixed-width grammar: `v1.<unpadded-base64url(int64-be UTC epoch-microseconds || uint8 kind-rank || 16-byte UUID)>.<unpadded-base64url(first 12 bytes of HMAC-SHA-256)>` (54 ASCII characters). Define the MAC bytes as `HMAC-SHA-256(cursor_key, "term1.c3.cursor.v1" || endpoint || actor_binding || canonical_filter || payload)[0:12]`; `canonical_filter` includes the exact assignment for doctor history. It excludes `limit` so page size may change without changing scope. Reject malformed, non-canonical, altered, wrong-actor or wrong-assignment cursors as `400 malformed_request`, before returning rows. Owner must confirm timestamp precision, binary encoding, 96-character cap and key rotation policy.

**D2 empty-result rule:** An active, owned assignment with no currently eligible genuine `PENDING_REVIEW` assessment returns `200` with `items=[]` and `next_cursor=null`; this is not `404`, `409`, or an inference error. Missing, unrelated or revoked assignment remains non-enumerating `404`. Under revision-08 `SAFE_SCOPE`, an empty queue is the expected result; never synthesize a review item.

**Proposed error/status mapping:** Retain the C2 common status baseline and codes where reachable: `401 authentication_required|invalid_session`; `403 forbidden|admin_clinical_content_forbidden|password_change_required` plus applicable `consent_required`; `409 role_profile_mismatch` when applicable; `500 internal_error`; and `503 identity_key_configuration_error`. `503 worker_unavailable` is not reachable unless a separately approved operation actually depends on a worker. Exact per-operation `503` reachability remains owner-pending. Ordinary missing/wrong-owner/unassigned objects use non-enumerating `404`. A matching replay is different: it reauthorizes live and preserves C2 `403 consent_required` / `409 assignment_already_revoked` before releasing any cached body. `422 validation_failed` covers semantically invalid fields; malformed/cursor requests use `400 malformed_request`.

| Operation | Additional proposed domain codes |
|---|---|
| D1 | `400 malformed_request`; `409 role_profile_mismatch` when applicable |
| D2 | `404 assignment_not_found`; `400 malformed_request`; `409 role_profile_mismatch` |
| D3 | `409 review_conflict` (stale CAS), `review_transition_conflict` (illegal transition/eligibility), `idempotency_key_conflict`, `idempotency_scope_conflict`; `422 validation_failed` |
| D4 | `409 review_transition_conflict`; propose existing C0 `409 concurrency_conflict` for a second follow-up under another key (amends candidate `duplicate_follow_up`); idempotency conflicts; `422 validation_failed` |
| M1/M2/H2 | `400 malformed_request`; `409 role_profile_mismatch` when applicable |
| M3 | `404 not_found`; `409 version_conflict`, idempotency conflicts; `422 validation_failed` |
| H3 | `404 assignment_not_found`; `400 malformed_request`; `409 role_profile_mismatch` |
| DOC8 | `404 assignment_not_found` / `document_not_found`; `409 document_integrity_mismatch` |
| DOC9 | `404` non-enumerating object codes; `409 extraction_version_conflict`; propose existing C0 `409 concurrency_conflict` for duplicate binding (amends candidate `document_acknowledgement_exists`); idempotency conflicts; replay-only `assignment_already_revoked` |

Declare applicable `503` responses per operation; do not invent a generic code. `worker_unavailable` is not reachable unless a separately approved operation actually depends on a worker. Use the existing closed C0/C1/C2 catalogue without changing meanings; C0 already designates `review_conflict` and `review_transition_conflict` for its versioned error catalogue, and `concurrency_conflict` is an existing C0 code. C0 §7.4 specifies `version_conflict`, but its §8 catalogue omits it; the owner must reconcile and version that code before M3 implementation. Initial success schemas omit `idempotent_replay`; an authorized same-key replay includes `idempotent_replay:true`. No React, Flutter or Streamlit code changes are authorized; receiving-client versions and parsing behavior must be documented/approved before release.

**Owner-only:** Ratify every per-operation code/status, replay schema, history projection, cursor wire format, and composed OpenAPI inventory. No existing API schema or served contract is modified here.

## 3. Final implementation-entry checklist and remaining blockers

Implementation remains blocked until each item is explicitly resolved and a separate exact-scope grant is issued:

- [ ] API/contract owner ratifies the four-state pre-release v1 amendment, React/Flutter compatibility, D3 reason-code enum and exact request/response fields; preserve S1 status-only creation and existing reassessment fields.
- [ ] Schema owner ratifies the review-pointer/deferred-FK consistency design, exact composite parent uniqueness, explicit follow-up author/review/assessment/assignment linkage, notification recipient/source constraints, and full read-time/version checks.
- [ ] C0/API owners ratify row-level idempotency digest derivation, permanent post-TTL uniqueness/error behavior, same-key replay vs different-key business conflict, and the DOC9 `target_ref=document_id` → `binding_id` amendment.
- [ ] Document owner ratifies DOC9 note removal, acknowledgement-first deferred event FK, exact actor/document/binding/extraction correlation, direct-SQL event guard, audit metadata and all-or-nothing transaction; DOC8 digest checks and unchanged URL are frozen.
- [ ] Notification owner ratifies mandatory D3 system notice, D4 message notice, event-key/source semantics, local synchronous publication and CAS lifecycle; product owner ratifies the closed educational-demo vocabulary and note boundary.
- [ ] Security owner ratifies exact active-assignment/consent/replay behavior and patient self-history/inbox scope; no historical grants are introduced.
- [ ] A1 owner completes the migration-boundary decision. Central Engineering approves a dormant activation scaffold strategy and a single linear Alembic history; one migration owner identifies the exact A1 revision and then the C3 parent. Never edit revisions 01–08, reserve a revision now, use out-of-Alembic activation DDL, or weaken `SAFE_SCOPE`.
- [ ] Before any implementation grant, refresh the current A1 head/tree and full changed-path inventory; preserve all current A1-owned paths and assign one shared integration owner and one migration owner.
- [ ] Issue a distinct C3 grant naming exact base SHA, permitted paths, owners, migration parent, test/evidence requirements, rollback boundary and independent reviewers. Readiness/design acceptance alone grants nothing.

Until a separate owner decision changes them, preserve:

```text
A1_1=ACCEPTED_SYNTHETIC_NATIVE
A1_2=CORRECTION_IN_PROGRESS
A1=INCOMPLETE
A2=NOT_RUN
A3=NOT_AUTHORIZED
B=NOT_AUTHORIZED
C3=READINESS_ONLY
C4=NOT_STARTED
C5=NOT_STARTED
```

Positive D3/D4 evidence requires a genuine authorized A3 result; no test double, SQL insertion or fabricated result is owner-native acceptance evidence. Patient-visible research output remains B-gated. C4 may start only after accepted C3; C5 only after accepted C4.

## 4. References and publication boundary

- [Accepted CP01-R1 readiness packet](../TERM1_C3_DOCTOR_WORKFLOW_READINESS_PACKET_20261201.md)
- [Existing CP02 contract candidate](C3_CONTRACT_FREEZE_CANDIDATE.md)
- [Existing CP02 schema/transaction design](C3_SCHEMA_AND_TRANSACTION_DESIGN.md)
- [Existing CP02 authorization/dependency matrix](C3_AUTHORIZATION_AND_DEPENDENCY_MATRIX.md)
- [Existing CP02 implementation/acceptance plan](C3_IMPLEMENTATION_AND_ACCEPTANCE_PLAN.md)
- [Existing CP02 decision register](C3_DECISION_DISPOSITION_REGISTER.md)
- [C0 architecture and contracts](../TERM1_C0_ARCHITECTURE_AND_CONTRACTS.md)
- [Term 1 API integration matrix](../TERM1_API_INTEGRATION_MATRIX.md)
- [C2 API/OCR contract](../TERM1_C2_API_AND_OCR_CONTRACT_SPEC_20261127.md)
- [C2 schema/migration specification](../TERM1_C2_SCHEMA_AND_MIGRATION_SPEC_20261127.md)
- [Refreshed A1 comparison against the accepted C2 baseline](https://github.com/Muhammed-Fathi/CardioAssist-AI/compare/070aff26aaadf58757c10b2902f655d8feae26b7...0ccb4227853b8e41f4a3af6e40e9e7cf79fbd903)

This addendum changes no runtime, migration, existing contract, test, AI/OCR worker, client, security policy or accepted readiness file. It is not a migration reservation, implementation authorization, clinical claim, PR, or merge request. Stop after its publication for independent owner review.
