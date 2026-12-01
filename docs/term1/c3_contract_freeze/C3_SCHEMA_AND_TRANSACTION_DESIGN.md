# C3 Schema and Transaction Design

**Checkpoint:** CP02 — documentation-only design candidate<br>
**Status:** `PROVISIONAL — OWNER REVIEW REQUIRED; NO MIGRATION AUTHORIZED`<br>
**Accepted readiness HEAD:** `409f1401065aba19e1ed5f0a6aa6731f472d9937`<br>
**C2 baseline:** `070aff26aaadf58757c10b2902f655d8feae26b7`<br>
**A1 current remote head:** `cfc4a0b1c74a8aaf98187e6617879cb2d230dfba` (current path snapshot in the authorization matrix)

This is a proposed ERD, constraint set, transaction design and migration strategy. It authorizes **no** runtime/schema/migration work. Migration IDs and parent are intentionally unassigned until the A1 persistence boundary is known and the owner grants an exact implementation scope.

## 1. Design invariants

1. Assessment review state is authoritative on `assessment`; the canonical values are `NOT_REVIEWED`, `ACCEPTED`, `REJECTED`, `REASSESSMENT_REQUESTED`.
2. A review is append-only. Review CAS updates the assessment state/version exactly once. Reassessment inserts a new assessment with an immutable `reassessment_of_id` link; it never resets the old row.
3. `review_version` begins at `0`; the single legal review transition changes it to `1`. Every write compares both expected state and expected version in the SQL update predicate and checks that exactly one row changed.
4. A D3 review and D4 follow-up require a genuine, current, authorized result and the controlling eligibility state. A test double can be used only in an isolated test where C0 expressly permits it; it is not a durable result, positive A3 evidence, owner-native evidence, or accepted E2E evidence.
5. A1's durable activation/publication persistence boundary is unresolved; do not assume whether it requires DDL. If it requires DDL and both A1/C3 affect assessment/result pointers or triggers, C3 descends from the reviewed A1 persistence revision. Do not allocate a C3 revision ID or parent before that decision.
6. Revision 08 remains the accepted SAFE_SCOPE checkpoint: it continues to deny result insertion. A future, separately authorized A1 successor may replace that denial according to its reviewed publication contract. C3 must inherit the selected parent’s A1 result/trigger behavior; it must not reintroduce an unconditional result-insert prohibition at an activated successor or otherwise alter A1 semantics.
7. Notifications are local in-app records only; `GET` is read-only. No push/email/SMS, background delivery worker, external outbox, or unapproved daemon is introduced.
8. Audits contain metadata only. No rationale, note, prescription, OCR text, score, credential, model data or private artifact is copied into audit/log payloads.

## 2. Proposed entity relationship diagram

The C1/C2 entities below are inherited; this drawing shows only proposed C3 relationships and does not imply runtime existence.

```mermaid
erDiagram
    ASSESSMENT ||--o| ASSESSMENT_REVIEW : receives
    DOCTOR_PATIENT_ASSIGNMENT ||--o{ ASSESSMENT_REVIEW : scopes
    USER_ACCOUNT ||--o{ ASSESSMENT_REVIEW : reviewer
    ASSESSMENT_REVIEW ||--o| FOLLOW_UP_MESSAGE : permits_one
    ASSESSMENT ||--o| FOLLOW_UP_MESSAGE : has
    USER_ACCOUNT ||--o{ FOLLOW_UP_MESSAGE : doctor_author
    USER_ACCOUNT ||--o{ NOTIFICATION_RECORD : recipient
    FOLLOW_UP_MESSAGE ||--o| NOTIFICATION_RECORD : notifies
    ASSESSMENT ||--o{ ASSESSMENT_DOCUMENT : already_bound_in_C2
    ASSESSMENT_DOCUMENT ||--o| DOCUMENT_ACKNOWLEDGEMENT : acknowledged_once
    EXTRACTION_EVENT ||--o| DOCUMENT_ACKNOWLEDGEMENT : exact_event_link
    DOCTOR_PATIENT_ASSIGNMENT ||--o{ DOCUMENT_ACKNOWLEDGEMENT : scopes
    USER_ACCOUNT ||--o{ DOCUMENT_ACKNOWLEDGEMENT : doctor_actor
```

`ASSESSMENT_REVIEW` is drawn as at most one review per assessment because the approved state machine has one initial transition; confirm this `UNIQUE(assessment_id)` candidate with the data/contract owner. The C2 `assessment_document` binding remains immutable and keyed by non-null `binding_id`.

## 3. Proposed C3 table contracts and constraints

All IDs are server-generated UUID strings; all times are UTC RFC3339 strings; all FKs use `ON DELETE RESTRICT`. The exact C2/A1 parent must be inspected before DDL is authored.

### 3.1 `assessment_review`

| Field | Candidate definition | Invariant |
|---|---|---|
| `review_id` | `String(36)`, primary key | Server-generated; returned as public review ID |
| `assessment_id` | `String(36)`, not null | FK to `assessment`; composite binding below |
| `assignment_id` | `String(36)`, not null | Composite FK `(assessment_id, assignment_id) → assessment(assessment_id, assignment_id)` |
| `reviewer_user_id` | `String(36)`, not null | FK to `user_account`; trigger/transaction proves active DOCTOR profile maps to the assigned `doctor_id` |
| `decision` | `String(32)`, not null | Closed enum: `ACCEPTED`, `REJECTED`, `REASSESSMENT_REQUESTED` |
| `reason_code` | `String(64)`, not null | Closed owner-approved vocabulary; vocabulary is not yet frozen |
| `rationale` | `String(500)`, not null in this candidate | Doctor-authored only; never copied to audit; patient projection requires explicit approval |
| `recorded_at` | `String(32)`, not null | UTC RFC3339 |

Candidate constraints: `UNIQUE(assessment_id)` (one authoritative decision per assessment), immutable update/delete triggers, and an insert-scope trigger proving the assessment’s assignment matches the review row. The transaction additionally verifies the reviewer’s active account/session and doctor-profile-to-assignment mapping. Keep replay identity solely in the existing `durable_idempotency` record, whose unique key includes replay scope, key hash, actor binding, operation and target; do not copy a bare key hash onto the review row.

### 3.2 `follow_up_message`

Candidate fields: `message_id` PK, `assessment_id`, `review_id`, `author_user_id`, bounded `body`, nullable strict-canonical `prescription_json`, and `created_at`. `review_id` is unique. Composite FKs bind `(review_id, assessment_id)` to the exact review and `(assessment_id, assignment_id)` through the review. The author must be an active doctor currently assigned to the exact assessment; the database/transaction refuses an AI/non-doctor author. Replay identity remains solely in the existing actor/operation/target-scoped `durable_idempotency` table.

Candidate limits (contract owner must approve): note/body `1..2000` Unicode characters; demo object `<=2048` canonical UTF-8 bytes, 1–3 items, label `1..80`, instruction `1..240`; no additional properties. No medication, drug, dosage, route, frequency, diagnosis, treatment order, or clinical advice. One follow-up per `review_id` is enforced both by transaction precondition and `UNIQUE(review_id)`.

### 3.3 `notification_record`

Candidate fields follow C0: `notification_id` PK, `recipient_user_id`, closed `type`, `delivery_state`, `version`, `created_at`, nullable `message_id`, nullable `system_event_key`, and nullable `read_at`. `notification_id` is the only public notification identifier. Enforce a strict source/type union: message-linked follow-up notices have non-null `message_id`, null `system_event_key`, and an owner-approved message type; system notices have null `message_id`, a closed `system_*` type, and a unique server-generated `system_event_key` derived from event type, recipient and source object. A follow-up message gets at most one notification (`UNIQUE(message_id)` when non-null). Store replay identity in the existing `durable_idempotency` table, not on the notification row.

Constraints:

- `delivery_state IN ('PENDING','DELIVERED','READ')`.
- `version >= 0`; creation starts at version `0`.
- `read_at IS NULL` unless state is `READ`; a read timestamp is set once and is immutable.
- Exactly one source is present: either a message-linked notification (`message_id NOT NULL`, `system_event_key IS NULL`) or a system notice (`message_id IS NULL`, `system_event_key NOT NULL`, `type` in the closed `system_*` enum). System keys are unique and deterministically derived from event type, recipient and source object.
- Notification identity, recipient, type, message/event reference and created time are immutable. Only the allowed state/version/read-time tuple can change.
- `READ` is terminal. The exact type enums and system-event key derivation require owner approval.

### 3.4 `document_acknowledgement` and exact event correlation

Retain the C2 proposal’s non-null binding identity and uniqueness; propose one additional event reference so acknowledgement/event correlation is durable and queryable:

| Field | Candidate definition | Invariant |
|---|---|---|
| `acknowledgement_id` | UUID string PK | Server-generated |
| `doctor_user_id` | FK `user_account.user_id`, not null | Must resolve to active DOCTOR assigned to the exact assessment |
| `assignment_id` | not null | Composite FK with assessment |
| `assessment_id` | not null | FK to assessment and exact bound document |
| `binding_id` | not null | Composite FK `(assessment_id,binding_id) → assessment_document`; non-null even when extraction fields are null |
| `extraction_event_id` | not null, unique FK to `extraction_event.event_id` | Proposed CP02 addition; one exact `DOCTOR_ACKNOWLEDGED` event per acknowledgement |
| `acknowledged_at` | UTC RFC3339, not null | Immutable server time |

Candidate uniqueness: `UNIQUE(assignment_id, assessment_id, binding_id)` and `UNIQUE(extraction_event_id)`. The event is created first in the same transaction with a server-generated event ID; the acknowledgement then references it. A C3 `BEFORE INSERT` guard and service invariant compare event type=`DOCTOR_ACKNOWLEDGED`, `actor_user_id=doctor_user_id`, `actor_role='DOCTOR'`, event document and extraction pair to the exact immutable binding. The acknowledgement's unique event FK plus binding ID is the durable event/binding correlation; do not add or alter a C2 event column. `field_diffs_json` is an empty, metadata-only object for this acknowledge-only event. For a manual binding, both `extraction_id` and `extraction_version` in `extraction_event` are `NULL`, satisfying the existing pair constraint; `binding_id` remains non-null in the acknowledgement. A second guard proves `(assessment_id, assignment_id, binding_id)` and doctor profile scope.

DOC9 idempotency `target_ref` is the non-null `binding_id`; fingerprint includes path IDs and the submitted binding/extraction pair. Duplicate acknowledgement is rejected by the unique binding key even when `extraction_id IS NULL`. The proposed event reference and guards are new C3 design, not a change to accepted migration 08 or the current contract; owner approval is still required.

## 4. Review and notification state machines

### 4.1 Assessment review

```text
assessment.review_state = NOT_REVIEWED, review_version = 0
   ├── D3 ACCEPTED ───────────────────────> ACCEPTED, review_version = 1
   ├── D3 REJECTED ───────────────────────> REJECTED, review_version = 1
   └── D3 REASSESSMENT_REQUESTED ─────────> REASSESSMENT_REQUESTED, version = 1
                                                │
                                                └─ new S1 assessment with reassessment_of_id;
                                                   old review/state/result remain unchanged
```

No terminal review state returns to `NOT_REVIEWED`; no second D3 transition is allowed on the same assessment. CAS compares both `expected_review_state` and `expected_review_version` while holding the write transaction. A changed expected pair or lost row-count CAS returns `409 review_conflict`; an illegal transition/eligibility condition returns `409 review_transition_conflict`. These codes remain distinct.

A positive review requires `status=PENDING_REVIEW`, a verified non-null `current_result_id`, matching current generation/snapshot/result, and active exact assignment. SAFE_SCOPE revision 08 has no result and does not produce `PENDING_REVIEW`; D3 must fail closed there. No test fixture or direct SQL row may be presented as a genuine result.

### 4.2 Notification lifecycle

```text
PENDING ── local in-app publication ──> DELIVERED
   │                                      │
   └──────────── patient M3 ─────────────┴──> READ (terminal)
```

Only these C0 transitions are allowed: `PENDING→DELIVERED`, `PENDING→READ`, `DELIVERED→READ`. Every transition compares `expected_version`; successful transition increments it exactly once. Repeating READ with the current version returns the original `read_at` and does not increment. Stale version returns `409 version_conflict`; no backward transition exists.

**Recommended deterministic delivery semantics:** D3/D4 insert a `PENDING` notification in the same `BEGIN IMMEDIATE` unit of work, then the in-process local-inbox publisher marks it `DELIVERED` before that transaction commits. `DELIVERED` means “durably available in this application's own notification inbox,” not push/email/SMS receipt. This removes network delivery, GET side effects, timers, background jobs, and an external outbox. If the local-inbox publication step fails, the entire business transaction rolls back. A persisted `PENDING` notification is not silently advanced by GET; recovery behavior, if ever needed, is an owner decision. This semantics is a candidate and must be ratified before implementation.

## 5. Transaction sequences (candidate)

All business effects use the existing `write_transaction`/SQLite `BEGIN IMMEDIATE` boundary. For each mutating operation, enter that boundary before durable-idempotency `precheck()`; run the precheck before any domain/object/consent query and retain the write lock through a first execution. This serializes same-key misses so a contender observes the committed replay row. Every matching replay rechecks current actor/session and operation-specific assignment/consent before returning a stored response.

### 5.1 D3 review

1. Validate method/path/body/header schema and actor; require active DOCTOR session/account. Build the existing durable idempotency identity `(user scope, key hash, actor_binding, operation, target_ref=assessment_id)` and canonical request fingerprint including expected state/version; this requires no domain-object query.
2. Enter `BEGIN IMMEDIATE` and call durable-idempotency `precheck()` before resolving the assessment, assignment, consent or any other domain object. A matching replay reauthorizes live assignment/consent before returning the exact stored public body; changed payload/operation/target conflicts. On a miss, retain the lock through execution.
3. Resolve assessment non-enumeratingly; verify active exact assignment; apply the ratified active-consent rule; check current status/result/generation/snapshot invariants.
4. Compare current `review_state`/`review_version` to expected values. If mismatch, return `409 review_conflict` without business writes. If state/eligibility/decision is illegal, return `409 review_transition_conflict` without business writes.
5. Insert exactly one immutable `assessment_review`. Execute an assessment update with both expected-state and expected-version predicates and `review_version = review_version + 1`; require rowcount `1`. A rowcount of `0` is a review conflict.
6. If the approved C0 event semantics require a patient notification, insert it and run the local-inbox `PENDING→DELIVERED` step in the same transaction. Do not disclose score before B.
7. Append metadata-only audit and durable idempotency response in the same transaction. Commit; any failure rolls back all review/state/notification/audit/idempotency writes.

### 5.2 D4 follow-up

1. Validate actor, path/body and idempotency identity; target the exact `review_id`; build the canonical request fingerprint without a domain lookup.
2. Enter `BEGIN IMMEDIATE` and call durable-idempotency `precheck()` before any review/assessment/assignment/consent query. A matching replay reauthorizes current actor/session, exact assignment and applicable consent before returning the stored body; on a miss, retain the lock.
3. Verify the review is for the path assessment, was authored by the assigned doctor, is `ACCEPTED` or `REASSESSMENT_REQUESTED`, and the assessment still has the current genuine result; require the active exact assignment and ratified consent.
4. Insert one `follow_up_message`; the unique review key is the second line of defense against concurrent or duplicate writes.
5. Insert exactly one patient notification, publish it locally using the synchronous delivery rule above, append metadata-only audit, and persist replay response. Commit all or roll back all.
6. `REJECTED`, missing/stale result, wrong review/recipient, revoked assignment/consent or duplicate follow-up leaves zero message/notification/audit/idempotency partial effects.

### 5.3 DOC9 acknowledgement

1. Validate active doctor session, idempotency header and body. Target is `binding_id`, not nullable `extraction_id`; build the canonical fingerprint without a domain lookup.
2. Enter `BEGIN IMMEDIATE` and run durable-idempotency `precheck()` before any assignment, consent, assessment, document or binding query. A matching replay performs current actor/session, assignment and consent checks required by the C2 DOC9 rule before any stored response is returned; on a miss, retain the lock.
3. Resolve the exact active assignment, assessment, document and immutable `assessment_document.binding_id`; apply the C2 DOC9 active consent and assignment checks.
4. Generate `event_id`, insert immutable `extraction_event` with `DOCTOR_ACKNOWLEDGED`, matching actor/document and exact extraction pair (both NULL for manual binding), then insert immutable acknowledgement referencing that `event_id` and non-null `binding_id`.
5. Enforce unique `(assignment_id, assessment_id, binding_id)` and unique event link; append metadata-only audit and durable idempotency result in the same transaction. Commit all or none.
6. A duplicate with another key returns the approved duplicate/conflict and creates no second event.

### 5.4 M3 notification read

1. Validate patient actor, path/body and idempotency identity (`target_ref=notification_id`) without a notification lookup.
2. Enter `BEGIN IMMEDIATE` and call durable-idempotency `precheck()` before ownership/domain lookup. A matching replay rechecks live actor/session and exact recipient ownership; patient identity remains self-scoped and requires no active doctor assignment or consent. On a miss, retain the lock.
3. Resolve the caller-owned notification non-enumeratingly. Compare `expected_version`; for PENDING/DELIVERED transition to READ, set `read_at` once, increment version once. For already READ with matching expected version, return stored state/time unchanged. A stale expected version is `409 version_conflict`.
4. Persist audit/idempotency atomically. A patient may not read or enumerate another patient's notification.

## 6. Provisional C3 migration design and parent ordering

### 6.1 Revision lineage

Accepted revision 08 remains an immutable historical checkpoint. A1's durable activation/publication persistence boundary is not yet confirmed; the current A1 branch has no migration path in its present 63-path comparison, which does not prove that no future DDL will be needed. Before assigning a C3 revision ID or parent, the A1 owner and migration owner must determine whether A1 persistence needs DDL and freeze its exact revision/parent if so.

**Preferred lineage if both modify assessment/result constraints or triggers:**

```text
... → 20261128_07 → 20261128_08 (accepted SAFE_SCOPE checkpoint)
   → [separately authorized A1 persistence/publication revision]
   → [one new C3 revision, exact ID and down_revision pending]
```

If A1 demonstrably needs no DDL, C3 may be the next descendant of 08. Do not assign a C3 revision ID, duplicate a head, or edit 01–08 now. At the 08 checkpoint, `tr_result_insert_forbidden` remains in force. At an explicitly authorized A1 successor, use the reviewed A1 trigger contract; C3 neither reinstates the 08 denial nor weakens the A1 publication contract.

### 6.2 Exact candidate assessment constraint changes

At the selected C3 parent, replace only the assessment review checks:

- `ck_assessment_review_state`: from the parent’s single-state check to `review_state IN ('NOT_REVIEWED','ACCEPTED','REJECTED','REASSESSMENT_REQUESTED')`.
- `ck_assessment_review_version`: from `review_version = 0` to a non-negative/version-state pairing. Candidate exact check: `NOT_REVIEWED AND version=0`, or any terminal review state and `version=1`; the owner must ratify this one-transition version model.
- Keep `tr_assessment_pointer_insert`’s initial-state invariant: new assessment starts `NOT_REVIEWED`, version `0`.
- Replace only the pointer-update guard condition that currently forbids every `review_state`/`review_version` change. Preserve all immutable identity/snapshot/assignment/consent/reassessment fields, current-generation fencing, status/result pointer rules inherited from the selected A1 parent, and only allow a legal state/version CAS. The service update must still match expected state/version.
- Preserve `ck_assessment_pointer`, `ck_assessment_reassessment_pair`, all existing FKs/unique constraints/indexes and all constraints/guards not explicitly changed by CE.

Do not invent a schema change to `assessment.status`, `current_result_id`, `active_attempt_id`, generation/fence logic or `inference_result` without a separately approved A1/C3 contract decision.

### 6.3 Trigger replacement inventory

The exact SQL in the selected parent migration and runtime verifier is authoritative. Candidate C3 delta:

| Trigger/inventory | C3 treatment |
|---|---|
| `tr_assessment_scope_insert` | Preserve exact selected-parent definition; still enforces patient/assignment/consent/reassessment scope |
| `tr_assessment_pointer_insert` | Preserve exact selected-parent definition; new rows still begin `NOT_REVIEWED`/0 and obey the A1 parent’s pointer rules |
| `tr_assessment_pointer_update` | Replace this definition only, to permit the single legal review CAS while retaining every unrelated pointer/status/generation/result invariant from the selected parent |
| `tr_assessment_no_delete` | Preserve exact selected-parent definition |
| `tr_attempt_insert_guard`, `tr_attempt_associate_assessment`, `tr_attempt_transition_guard`, `tr_attempt_no_delete` | Preserve exact selected A1-parent SQL and behavior |
| `tr_result_insert_forbidden`, `tr_result_no_update`, `tr_result_no_delete` | At revision 08, preserve SAFE_SCOPE definitions. At an authorized A1 successor, preserve that successor’s reviewed definitions; C3 must not override them back to 08 or alter them without authorization |
| `tr_health_profile_*`, `tr_snapshot_*`, `tr_extraction_event_*`, `tr_document_*` | Preserve exact selected-parent definitions |
| New C3 review/message/notification/DOC9 guards | Add explicit, inventoried triggers for append-only review/message/ack rows, legal notification transitions, actor/assignment scope and exact event/binding correlation |

Proposed new names (not yet reserved): `tr_assessment_review_no_update`, `tr_assessment_review_no_delete`, `tr_follow_up_message_no_update`, `tr_follow_up_message_no_delete`, `tr_notification_transition_guard`, `tr_notification_identity_immutable`, `tr_notification_no_delete`, `tr_doc_ack_doctor_scope`, `tr_doc_ack_event_binding`, `tr_doc_ack_no_update`, `tr_doc_ack_no_delete`. Final names and normalized SQL must be frozen by the migration owner.

### 6.4 SQLite table-rebuild order (provisional; must be proven before implementation)

`assessment` has FKs to patient/profile/snapshot/assignment/consent and a self-FK for reassessment; child tables such as snapshots, attempts, results, and document bindings reference it. It also participates in pointer/result cycles. A naive `ALTER TABLE`, `DROP TABLE`, or batch rebuild with foreign keys enabled may rewrite/break child references or fail. The candidate sequence is:

1. Require exact selected Alembic parent, single-head graph, writable backup, read-only `Database.verify_schema()` success, `PRAGMA integrity_check`, `PRAGMA foreign_key_check`, expected table/trigger inventory, and a transaction lock. Abort on any mismatch.
2. On the migration connection only, use an Alembic/SQLite strategy that has been proven to control FK enforcement **before** the migration transaction (SQLite ignores attempts to toggle `PRAGMA foreign_keys` mid-transaction). Do not use `create_all`, stamp, auto-repair, implicit reset, or application startup to change schema.
3. Retain exact parent DDL/trigger SQL in the revision. Drop only triggers that attach to the table being rebuilt and must be replaced; keep all unrelated trigger definitions available for exact recreation.
4. Create a temporary `assessment` replacement with every parent column, FK, PK, UNIQUE, index and CHECK preserved except the specifically approved review checks/guard; copy all rows verbatim. Existing revision-08 rows must remain `NOT_REVIEWED`/0. If the selected A1 parent changes this table, use its complete schema as the source—not revision 08.
5. Rebuild/rename the assessment table using the tested SQLite batch/table-swap order so all dependent FK declarations still resolve to final table name `assessment`. If the assessment/result/document FK cycle requires rebuilding dependent tables, do it as one reviewed dependency closure in child/parent order, copying every row exactly. No data transformation beyond the approved review checks.
6. Create C3 tables only after their FK parents exist: review → follow-up → notification; acknowledgement after `assessment_document` and the immutable `extraction_event` parent exist. Install exact preserved and new trigger SQL after all referenced tables exist.
7. Before commit, compare row counts and canonical row digests for every pre-existing table; run `PRAGMA foreign_key_check` and integrity checks. Roll back on any mismatch. Re-enable FK enforcement outside the transaction if required by the proven driver strategy; then run full startup verification against the finished database.
8. The migration owner must prove this exact sequence on a disposable, populated copy of the accepted predecessor and the A1 successor candidate, including interruption/rollback and restart. If the chosen SQLite/Alembic strategy cannot preserve all FK references and triggers atomically, stop and return the design; do not ship a guessed rebuild.

This sequence is a design proposal, not migration code or an approved migration recipe. The exact connection/transaction boundary, SQLite version behavior and possible dependent-table rebuild are explicit pre-implementation owner checks.

### 6.5 Downgrade/refusal policy

A C3 downgrade is permitted only on a disposable database with **no C3 rows** and no assessment whose review state/version differs from its selected predecessor values. Otherwise raise a clear `RuntimeError` before dropping any data. Downgrade removes C3 child tables/triggers in reverse FK order, rebuilds `assessment` to the exact selected predecessor definition, restores that predecessor’s exact `tr_assessment_pointer_update` SQL and any changed verifier inventory, and verifies FK/integrity/trigger parity. A C3 downgrade stops at its A1 parent; it never silently downgrades or deletes A1 persistence. Populated A1/C2 data remains intact.

## 7. ORM and `Database.verify_schema()` parity

The future integration owner updates SQLAlchemy metadata and `backend/migrations/env.py` once, with one editor for shared integration seams. `Database.verify_schema()` remains read-only. It must verify:

- one exact Alembic head and metadata/DDL parity for every C1/C2/A1/C3 column, length, nullability, PK/FK, CHECK, UNIQUE/index;
- `PRAGMA foreign_keys=ON`, `PRAGMA integrity_check`, `PRAGMA foreign_key_check`;
- the exact normalized SQL and presence of the full selected-parent trigger inventory plus C3 additions;
- exactly the approved replacement to `tr_assessment_pointer_update`; all unrelated A1/C1/C2 trigger definitions unchanged;
- the revision-08 test checkpoint still has SAFE_SCOPE result denial, no C3 tables and frozen initial review state, while the separate authorized A1 successor is tested against its own publication contract.

No startup schema repair, migration stamping, trigger auto-installation, silent DDL, or alteration of migrations 01–08 is permitted.

## 8. Future schema/transaction acceptance tests (not run)

- Upgrade populated revision 08 and the selected A1 successor independently; preserve every pre-existing row, FK, index, trigger and digest except the expressly approved C3 delta.
- Verify `assessment_review` assignment/reviewer binding; append-only update/delete refusal; exactly one review row/state transition per assessment; reassessment creates a fresh row and preserves old review/result.
- Two independent SQLite connections race D3 with the same expected state/version: one success and one `review_conflict`; no duplicate review, notification or partial audit/idempotency.
- Two connections race D4 for one `review_id`: one message/notification at most; unique constraint and atomic rollback both hold.
- DOC9 event/ack pair matches actor, document, exact binding and extraction pair; manual binding has both extraction fields NULL; duplicate binding acknowledgement is prevented independently of extraction ID; injected failures after event or acknowledgement roll back both.
- Notification transitions cover all three allowed edges, prohibit any move from READ, increment version once, preserve `read_at`, and return `version_conflict` on stale version.
- Startup `Database.verify_schema()` fails closed on altered/missing trigger, metadata mismatch, wrong head or FK/integrity error and never repairs the database.
- Empty C3 downgrade/re-upgrade restores exact selected predecessor; populated C3 downgrade refuses destructive loss; no downgrade crosses A1 boundary.

## 9. Source references

- [Accepted CP01-R1 readiness packet](../TERM1_C3_DOCTOR_WORKFLOW_READINESS_PACKET_20261201.md)
- [C0 architecture and contracts](../TERM1_C0_ARCHITECTURE_AND_CONTRACTS.md), §§4–5 and 7.3–7.4
- [C2 schema and migration specification](../TERM1_C2_SCHEMA_AND_MIGRATION_SPEC_20261127.md), especially §2.2, §4.3–4.4
- [C2 shared-interface reconciliation](../TERM1_C2_SHARED_INTERFACE_RECONCILIATION_20261128.md)
- [C2 migration 07](../../../backend/migrations/versions/20261128_07_c2_clinical_intake_inference.py)
- [C2 trigger definitions](../../../backend/app/term1/triggers.py)
- [Database startup verifier](../../../backend/app/storage/database.py)
- [C2 document models](../../../backend/app/term1_c2_documents/models.py)

**No tests, SQLite commands, ORM edits or migration commands were run for CP02.**
