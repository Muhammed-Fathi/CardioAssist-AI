# C3 Bounded Domain Implementation and Central Engineering Handoff

**Date:** 2026-12-01 (UTC)<br>
**Workstream:** C3 doctor/patient workflow domain package and isolated fabricated-fixture tests<br>
**Branch:** `arena/4cda2423-cardioassist-ai` (`active`)<br>
**Baseline:** `625ef92c85b580bef4a62014e03c5337fbfb7ef7` (CP01/CP02 design baseline)<br>
**Disposition:** bounded domain logic and tests implemented; **not a served API, migration, C3 acceptance, clinical activation, or release authorization**

## 1. Scope and non-claims

This handoff records the owner-authorized bounded implementation and isolated test package. Runtime code lives only in the new `backend/app/term1_c3_doctor_workflow/` package. It is deliberately **not imported by `backend.app.main`**, registers no routes, defines no ORM tables, and does not alter the current C1/C2 error catalogue, models, triggers, database verifier, OpenAPI, migrations, or client contracts.

`C3WorkflowService` contains executable workflow logic behind explicit `C3Backend`/`C3UnitOfWork` persistence ports. The test-only in-memory unit of work runs that same service code and models transactional commit/rollback, compare-and-set, uniqueness, replay, and authorization behavior. `C1IdempotencyGateway` also reuses and is tested against the actual existing `durable_idempotency` table in disposable revision-08 databases.

There is **no production SQL adapter or C3 schema** in this package. The port cannot be bound safely to the present database: revisions 01–08 retain `NOT_REVIEWED`/version 0 checks and the assessment update guard; C3 needs an approved review-pointer/schema delta and selected A1 parent. Thus the workflow is not routable or production-persistent yet, and positive fake-result tests are not owner-native result evidence. Central Engineering must provide the shared integration and one linear migration after the A1 boundary is settled.

No real patient data, operational result generator, real `inference_result` row, OCR/model/activation change, Streamlit substitute, production migration, clinical claim, or release authorization was introduced.

## 2. Implemented candidate operation inventory

The service methods implement the CP02-R1 candidate operations below. These paths and schemas remain **proposals**, not served or ratified contracts.

| ID | Candidate HTTP operation | Domain service method | Implemented boundary |
|---|---|---|---|
| D1 | `GET /v1/doctor/patients` | `list_doctor_patients` | Current active assignments of the exact doctor only; synthetic subject label only; signed pagination. |
| D2 | `GET /v1/doctor/assignments/{assignment_id}/assessments` | `list_review_queue` | Exact active assignment; `PENDING_REVIEW`, `NOT_REVIEWED`/0 and current verified-result proof required; empty list when proof is absent. No score/result projection. |
| S2 detail reuse | `GET /v1/assessments/{assessment_id}` (existing C2 path) | `get_doctor_assessment` helper | Exact active assigned doctor; requires the adapter to run C2's full immutable snapshot/binding verifier; redacted snapshot and accurate review state/version. This helper is not a new C3 HTTP operation. |
| D3 | `POST /v1/assessments/{assessment_id}/reviews` | `record_review` | Closed decision/reason pairing; expected-state/version CAS; one immutable review; accurate state/version projection; required system notice; metadata-only audit; C1 durable replay plus permanent row-key digest; live assignment/consent replay checks. |
| D4 | `POST /v1/assessments/{assessment_id}/follow-up` | `create_follow_up` | Exact current review, author, assignment, consent and current-result proof; one follow-up per review; closed educational-demo representation; atomic message/notice/audit/replay through the unit of work. |
| M1 | `GET /v1/me/messages` | `list_my_messages` | Patient-owned message projection; no unrelated assignment/consent gate. |
| M2 | `GET /v1/me/notifications` | `list_my_notifications` | Patient/recipient-only, redacted, side-effect-free projection. |
| M3 | `POST /v1/me/notifications/{notification_id}/read` | `mark_notification_read` | Recipient ownership, expected-version CAS, PENDING/DELIVERED→READ, terminal/read-time monotonicity, exact-version repeated READ idempotency, C1 replay. |
| H2 | `GET /v1/me/history` | `patient_history` | Patient-owned redacted history; remains available after assignment revocation; no score, rationale, internal event key, or audit detail. |
| H3 | `GET /v1/doctor/assignments/{assignment_id}/history` | `doctor_assignment_history` | Exact currently active assignment only; no historical grant or cross-assignment history; includes acknowledge metadata but no bytes. |
| DOC8 | `GET /v1/doctor/assignments/{assignment_id}/documents/{document_id}/content` | `get_original_document` | Exact active assignment and immutable binding; verifies stored size/SHA and every applicable bind-time SHA before returning any buffered bytes; no-store/nosniff response metadata. |
| DOC9 | `POST /v1/doctor/assignments/{assignment_id}/assessments/{assessment_id}/documents/{document_id}/acknowledge` | `acknowledge_bound_document` | Exact non-null binding and nullable-or-exact extraction pair; acknowledgement plus matching `DOCTOR_ACKNOWLEDGED` event, metadata audit, C1 replay and permanent business uniqueness in one unit of work. No note or verification claim. |

The separate S2 detail helper reuses the existing C2 URL; it does not add a twelfth OpenAPI operation. No route wrapper currently calls any new method.

## 3. Design candidates exercised

CP02-R1 recommendations were implemented as candidates in the isolated package:

- Canonical review states are `NOT_REVIEWED → ACCEPTED | REJECTED | REASSESSMENT_REQUESTED`, with one terminal transition and version 0→1. D3 distinguishes stale `review_conflict` from ineligible/illegal `review_transition_conflict`.
- D3 reason codes are closed by decision; rationale is bounded and never returned in patient/history projections or placed in audit payloads.
- Follow-up content remains doctor-authored. `prescription_json` is `null` or exactly `{kind: EDUCATIONAL_DEMO, items: [...]}` with 1–3 unique values from the CP02-R1 closed educational vocabulary. No medication, diagnosis, dosage, order, generated copy, or unknown key is accepted.
- C1's existing actor/operation/target replay helper is wrapped by `C1IdempotencyGateway`; the proposed permanent business digest is domain-separated and never stores the raw key. Same-key replay reauthorizes assignment/consent or notification ownership before returning the stored body.
- D3 emits one deterministic `system_review_recorded` inbox item with a server-derived event key based on type, recipient user ID, and review ID; D3/D4 publish locally by PENDING→DELIVERED in the same unit of work. No network delivery, GET side effect, push, email, SMS, or worker is introduced.
- M3 implements only PENDING/DELIVERED→READ; stale versions conflict; READ is terminal; repeating READ at its current version preserves `read_at` and does not increment again.
- Cursors use the CP02-R1 54-character fixed-width candidate: timestamp DESC, rank ASC, UUID ASC; HMAC is bound to endpoint, actor, and canonical filter. Page size is not signed into the cursor.
- Patient self-reads do not require unrelated assignment or active consent. Doctor history, queue, review, follow-up, document read and acknowledgement use the exact active assignment; applicable writes and replays require active consent. Ordinary missing/wrong-owner doctor object lookup is non-enumerating.
- DOC8 requires the storage port to enforce the 5 MiB read cap while buffering, then checks stored length/SHA and every bind-time SHA before a response object can be returned. DOC9 only acknowledges the immutable binding; it does not upload, extract, confirm, or assert clinical verification.

Every `CurrentResultEvidence` instance in the C3 tests is labelled **FABRICATED TEST FIXTURE** and lives only under `tests/backend/c3/fixtures.py`. The fixture is held in memory, creates no `inference_result` row, and is not imported by the application. The operational package has no result generator. Under the current C2 SAFE_SCOPE schema, a missing real result yields an empty review queue and blocks D3/D4.

## 4. Focused evidence

All commands ran in the local Python 3.11.2 `.venv`; disposable SQLite databases were used where required. No owner database was migrated.

| Command/suite | Result |
|---|---|
| `.venv/bin/pytest -q tests/backend/c3` | **85 passed** (76 at first handoff; see §10 for the SQL, migration, OpenAPI and integration-patch extensions). Includes C3 workflow/domain, privacy, assignment/consent, CAS/version, replay, rollback, concurrency, DOC8/9, cursor/validation, C1 replay-table persistence, and explicit SAFE_SCOPE trigger-preservation checks. Positive D3/D4 paths use only the labelled in-memory fabricated fixture. |
| `.venv/bin/pytest -q tests/backend/c1` | **312 passed**. |
| `.venv/bin/pytest -q tests/backend/c2` | **234 passed, 14 skipped**. |
| `.venv/bin/pytest -q tests/backend/c2_core` | **80 passed**, including current composed OpenAPI and schema/preservation checks. |
| Focused preservation checks: C1 idempotency/auth/audit; C2 scope/binding/immutability/migration; C2-core OpenAPI/schema/integrity | **71 + 29 + 24 passed**. No existing C1/C2 path was modified by this contribution. |
| `.venv/bin/ruff check backend/app/term1_c3_doctor_workflow tests/backend/c3` | **All checks passed.** |
| `.venv/bin/python -m compileall -q backend/app/term1_c3_doctor_workflow tests/backend/c3` | Passed. |
| `.venv/bin/python -m alembic heads` | One existing head only: `20261128_08`. Read-only. |

The C3 suite's database checks upgrade only temporary test databases through the existing revision-08 head. `tr_result_insert_forbidden` was asserted present and an attempted `INSERT INTO inference_result DEFAULT VALUES` was rejected with `inference_result_publication_not_authorized`; no trigger was disabled or bypassed. The 14 C2 skips remain reported as skips and are not promoted to passing evidence.

**Not tested and not claimed:** C3 SQL schema persistence, Alembic upgrade/downgrade, C3 route/OpenAPI composition, real A3 result eligibility, owner-native acceptance, React/Flutter compatibility, C4, or C5. These require the approvals and integration listed below.

## 5. Pre-release API/schema approvals still required

CP02-R1 remains a recommendation set. Before Central Engineering serves or persists this workflow, owners must ratify at least:

1. **API compatibility:** the four-state response schema and React/Flutter parser compatibility. Existing C2 schemas contain the unreconciled `IN_REVIEW`/`CHANGED` spellings; preserve C2 S1's status-only create response and existing reassessment request fields.
2. **D3 contract:** exact request/response fields; whether rationale is mandatory; the decision/reason enum; public reason-code projection; exact errors/statuses; and initial/replay response schemas.
3. **C0 error catalogue:** reconcile C0 §7.4's `version_conflict` use with the §8 catalogue omission. Ratify stale review vs illegal transition errors and the proposed use of existing `concurrency_conflict` for a second follow-up/duplicate DOC9 binding.
4. **Assessment persistence:** `current_review_id`, four-state/version checks, exact deferred review-pointer binding, review/assignment/reviewer linkage, and one approved replacement for the assessment review-update guard. Preserve all other selected-parent C1/C2/A1 invariants.
5. **C3 table and trigger inventory:** append-only review/follow-up/acknowledgement rows, exact notification source/recipient relationships, immutable binding/extraction correlation, CAS transitions, required parent composite keys, and all direct-SQL guards.
6. **Permanent idempotency:** C0 row-level digest/HMAC derivation and key lifecycle, post-TTL conflict semantics, same-key vs different-key business conflict, and DOC9 `target_ref=binding_id` amendment.
7. **DOC9 wire amendment:** explicitly remove the currently described optional note before implementing strict note-free request parsing; confirm manual binding is both extraction fields null; approve correlated event/ack atomicity and duplicate error mapping.
8. **Notification:** mandatory D3 system notice, type/event-key derivation, same-transaction local PENDING→DELIVERED meaning, legal transitions/read versions, and D3/D4 response fields. No external delivery is proposed.
9. **Authorization:** active-only assignment recommendation versus C0 §7.4's optional historical-grant text; per-operation consent rules and live replay behavior; preserve patient-owned inbox/history after assignment revocation.
10. **Projection/cursors:** exact H2/H3 union schemas, DOC8 multi-binding behavior, 96-character cursor cap, timestamp encoding, MAC/key rotation and strict error mapping.
11. **Migration:** Central Engineering/A1 and one migration owner must settle the selected A1 persistence parent, single linear Alembic head, exact revision ID, backup/populated-data rebuild/recovery proof, and accepted result/trigger semantics. No migration ID/parent is reserved here.
12. **Operation inventory/OpenAPI:** approve exactly the eleven candidate HTTP operations in §2 and update the composed allowlist/counts only at central integration.

The package-local `C3WorkflowError` contains candidate mappings only. No shared error vocabulary or served OpenAPI has changed.

## 6. Exact shared integration delta for Central Engineering

No shared path was modified by this package. The following is the isolated integration surface—not an instruction to change it without the corresponding approvals:

| Shared path | Proposed Central Engineering delta |
|---|---|
| `backend/app/main.py` | After schema/API approval, construct the C3 adapter from the existing `Term1Handler`, database, clock and document service; register exactly one C3 route registrar. Until then, do not import or mount this package. |
| `backend/app/term1/models.py` and new C3 model module | Add approved C3 ORM tables and map `Assessment.current_review_id`/reviewed state only after the selected parent and deferred-FK design are ratified. Keep existing models unchanged until then. |
| `backend/app/term1_c2_documents/models.py` | Reuse existing immutable `AssessmentDocument` and `ExtractionEvent`; add no duplicate document/binding/extraction store. DOC9 needs the approved acknowledgement model/event correlation. |
| `backend/app/term1/triggers.py` | Add approved C3 append-only/CAS/actor-scope guards; replace only the reviewed-state guard with the exact selected-parent-preserving definition. Preserve `tr_result_insert_forbidden` at revision 08 and do not change A1-owned activation/publication semantics. |
| `backend/app/storage/database.py`, `backend/migrations/env.py` | Register approved metadata and extend read-only schema/trigger verification. No startup DDL or repair. |
| `backend/migrations/versions/` | Central migration owner assigns one child revision and parent after A1's boundary decision; prove the populated SQLite rebuild/rollback path first. This package creates no migration and reserves no slot. Do not edit revisions 01–09. |
| `backend/app/term1/errors.py`, `backend/app/term1/constants.py`, `backend/app/term1/audit.py` | Ratify and merge C3 domain errors/event vocabulary into the existing closed C1/C2 catalogues and metadata-only audit writer. Reuse C1's transaction/idempotency helpers. |
| `backend/app/term1/c2_api.py` / C2 detail projection | Central integration must merge the accurate reviewed state/version into the existing doctor S2 projection; the existing path remains the path unless its owner approves a change. Do not add a duplicate detail route. |
| `backend/app/term1/openapi.py`, `shared/contracts/term1/`, `tests/backend/c2_core/test_c2_openapi.py`, related operation-count tests | Add the approved eleven candidate operations and strict response/error schemas; update explicit allowlists and compatibility tests. Current C1/C2 contracts remain unchanged in this package. |
| C1 auth, transactions, idempotency, assignment/consent helpers; C2 document service/storage | Bind ports to existing implementations; verify principal/session, exact assignment, active consent, immutable bindings, original byte digest, atomic DOC9 event/ack, metadata-only audit and live replay authorization. No second auth/replay/document subsystem. |

No A1-owned activation, admission, custody, publication, worker, model, artifact or test path was changed or merged. The refreshed A1 candidate remains outside this implementation; rerun the branch/path comparison at integration time.

## 7. File and ownership inventory

All changed paths are new files owned by this bounded C3 package; no existing/shared/Arena-1 path is edited.

**Runtime domain package**

- `backend/app/term1_c3_doctor_workflow/__init__.py` — package boundary; no app registration.
- `backend/app/term1_c3_doctor_workflow/constants.py` — closed candidate enums and local audit labels.
- `backend/app/term1_c3_doctor_workflow/errors.py` — private candidate error mapping, not merged into the served catalogue.
- `backend/app/term1_c3_doctor_workflow/types.py` — redacted domain records and opaque current-result proof.
- `backend/app/term1_c3_doctor_workflow/validation.py` — strict candidate request/value validation.
- `backend/app/term1_c3_doctor_workflow/pagination.py` — actor/filter-bound HMAC cursors and deterministic order.
- `backend/app/term1_c3_doctor_workflow/idempotency.py` — transaction-scoped adapter to the existing C1 replay helper plus proposed permanent digest.
- `backend/app/term1_c3_doctor_workflow/ports.py` — explicit backend/unit-of-work contract for the future central adapter.
- `backend/app/term1_c3_doctor_workflow/service.py` — D1–D4/M1–M3/H2–H3/DOC8–DOC9 workflow logic and projections.

**Test-only**

- `tests/backend/c3/__init__.py`, `conftest.py` — isolated namespace and disposable revision-08 DB fixture.
- `tests/backend/c3/fixtures.py` — clearly labelled fabricated in-memory result and workflow fixtures; no application import/result row.
- `tests/backend/c3/test_workflow.py` — workflow, rollback, CAS/concurrency, inbox/history, DOC8/9.
- `tests/backend/c3/test_authorization.py` — role/session/profile, assignment, consent, replay and patient-self scope.
- `tests/backend/c3/test_validation_pagination.py` — strict schema, closed vocabulary, cursor binding/order.
- `tests/backend/c3/test_persistence_boundary.py` — actual C1 durable replay persistence and revision-08 result-insert guard preservation only.

**Handoff**

- `docs/term1/c3_contract_freeze/C3_BOUNDED_IMPLEMENTATION_HANDOFF_20261201.md` — scope, evidence, approval list, integration delta and C4/C5 handoff.

## 8. C4/C5 receiving-team handoff

- **C4 React/Flutter:** wait for accepted Central Engineering integration and a frozen contract. Use existing C1 authentication/session and C2 assessment detail/snapshot/document foundations. Display the persisted C0 review state/version, never infer “reviewed” from a message; show an empty/unavailable queue when no genuine eligible result exists. Consume only the closed D3/D4/M1/M2/M3/H2/H3/DOC8/DOC9 projections and approved replay/error/cursor schemas. Do not display score, model diagnostics, OCR internals, or private rationale.
- **C5 Streamlit:** remains downstream of accepted C4 and is not implemented here. A future demo should consume the same accepted APIs, use fabricated fixtures only in isolated tests, and show pending/unavailable rather than fabricating a result. No Streamlit substitute or clinical demonstration is provided by this package.

## 9. Stop condition

This package is ready for independent code/design review as a bounded domain/test contribution. Stop before served-contract integration, owner-database DDL/migration, A1 merge, model/result activation, C4/C5, release claims, or deployment. Central Engineering must first approve the contract/schema deltas, assign the shared integration/migration owners and selected parent, and explicitly accept the corresponding evidence.

## 10. Addendum — SQL adapter, migration candidate and integration patch (report-only evidence)

This addendum records the second bounded increment. It is **evidence**, not a served contract, an accepted migration, or an activation: nothing in this increment is imported by `backend.app.main`, registers a route in the real application, or creates an Alembic revision in `backend/migrations/versions`.

### 10.1 New package files (still candidate-only)

- `sqlalchemy_models.py` — ORM mapping for `assessment_review`, `follow_up_message`, `notification_record`, `document_acknowledgement`; additive to the shared metadata only when imported.
- `sqlalchemy_adapter.py` — `C3Backend`/`C3UnitOfWork` over the existing C1/C2 `Database`, `tx` helpers, audit writer, idempotency table and private blob store.
- `migration_candidate.py` — unassigned SQLite upgrade (`upgrade_sqlite`), trigger set and row/schema digests; **not** an Alembic revision.
- `api.py` / `openapi_candidate.py` / `integration_candidate.py` — route registration and OpenAPI merge that the real app does not call.
- `integration_patch.py` — the exact, idempotent four-file shared delta for Central Engineering (see §10.4).

### 10.2 Candidate migration behaviour (disposable databases only)

`upgrade_sqlite` accepts exactly one explicitly named accepted predecessor — local revision `20261128_08` by default, or A1's linear successor `20261201_09` when the caller passes `predecessor="20261201_09"` — and refuses anything else with the found revision in the message. It preserves every predecessor row/digest, leaves `alembic_version` untouched, adds the 13 C3 triggers plus the reviewed `tr_assessment_pointer_update` replacement, and re-asserts the unconditional `tr_result_insert_forbidden` barrier before and after. On an A1-parented database: upgrade ok, `a3_activation_state` still `(1, 'DISABLED')`, `PRAGMA integrity_check`/`foreign_key_check` ok, no `inference_result` row created.

### 10.3 ORM ⇄ migration parity (asserted, not assumed)

`tests/backend/c3/test_orm_migration_parity.py` compares the mapped metadata with the migrated schema column-by-column (type/nullability/PK), constraint-by-constraint and trigger-by-trigger for all four tables. The **only** permitted difference is the reciprocal `assessment_review (assessment_id, review_id) → assessment (assessment_id, current_review_id)` RESTRICT constraint: the shared `Assessment` mapping on this branch has no `current_review_id`, so the candidate declares that constraint conditionally. The test fails if the delta grows or shrinks. This is why application startup against a candidate-migrated database is **expected to refuse** (`remove_fk`/`remove_table`) until the shared mapping is patched — startup refusal is the correct fail-closed behaviour, not a defect.

### 10.4 Shared integration patch (coordination-gated, not applied)

`integration_patch.apply_shared_integration(root)` performs exactly four idempotent edits and `assert_shared_integration(root)` re-verifies them:

| Shared file | Edit | Why it is required at startup |
|---|---|---|
| `backend/app/term1/constants.py` | add the 4 C3 labels to `WORKFLOW_EVENT_TYPES`, the C3 subject types to `AUDIT_SUBJECT_TYPES` | `audit.record()` rejects unknown labels |
| `backend/app/term1/models.py` | `ck_assessment_review_state`, `ck_assessment_review_version`, `ux_assessment_id_current_review`, deferred `fk_assessment_current_review`, `Assessment.current_review_id` | otherwise `verify_schema` reports `remove_table`/`remove_column`/`remove_fk` |
| `backend/app/storage/database.py` | import the C3 metadata; `expected_triggers["tr_assessment_pointer_update"] = c3_pointer_update_trigger()` | otherwise the shared `assessment` table cannot resolve `assessment_review` (mapper configuration error) and the reviewed trigger is reported as modified |
| `backend/app/main.py` | import + `integrate_c3_candidate(app, handler=term1_handler)` **after** `app.openapi = compose_openapi(contracts)` | candidate OpenAPI paths must layer onto the composed document; registering before the renderer assignment silently drops them |

Order matters and is asserted (`register_document_routes` → `app.openapi = compose_openapi` → `integrate_c3_candidate`). On the active branch the patch is **not** applied: `main.py`, `models.py`, `constants.py` and `database.py` are untouched, `tests/backend/c3/test_integration_patch.py` asserts that (`git grep` plus a composed-OpenAPI path check), and the served document stays at **32 paths / 0 C3 operations**. Applying the patch to a disposable tree makes the served document **43 paths / 11 `x-term1-stage: C3-CANDIDATE` operations**.

### 10.5 Composed-application evidence on a disposable A1-parented tree

An out-of-tree overlay (git-tracked files + candidate files + A1 revision `20261201_09`, test-only secrets and a local OCR worker) was built, patched, and booted with the real `create_app` + `TestClient`:

| Probe | Observed |
|---|---|
| startup + `verify_schema` | pass (only the known `sorted_tables` cycle warning for `assessment`/`assessment_review`) |
| mounted C3 routes | 17 (11 operations + S2 helper bindings) |
| D2 with no genuine result | `200 []` (SAFE_SCOPE) |
| D3 without an eligible result | `409 review_transition_conflict` |
| D3 with an isolated fabricated result | `201`, then same-key replay `201` + `idempotent_replay` |
| D4 → M1/M2 → M3 | `201` / `1` message / `['FOLLOW_UP_AVAILABLE', 'system_review_recorded']` / `200 READ v2` |
| H2 / H3 | identical ordered kinds `MESSAGE, NOTIFICATION, REVIEW, NOTIFICATION, ASSESSMENT` |
| DOC8 | `200 application/pdf`, 2138 bytes |
| audit rows | exactly `C3_FOLLOW_UP_CREATED`, `C3_NOTIFICATION_READ`, `C3_REVIEW_RECORDED` |
| result barrier | `tr_result_insert_forbidden` has no `WHEN` clause; no `inference_result` row written by C3 |
| served OpenAPI | `200`, 43 paths, 11 C3 operations |

This overlay is disposable scratch work outside the repository and is not part of the branch; it demonstrates that the candidate *can* be integrated, it does not integrate it.

### 10.6 Recipient-account regression

The C3 service resolves the notification recipient from the durable patient profile inside the write transaction and refuses when that account is not an active patient. `tests/backend/c3/test_routes_database.py::test_notification_recipient_must_be_an_active_patient_account` covers a suspended (session-revoking) recipient, a profile repointed at a non-patient account, and recovery after restoration: the two refusals answer `500 internal_error` with **no** follow-up, notification or C3 audit row, and the restored account produces exactly one row binding `recipient_user_id = patient_profile.user_id`.

### 10.7 Still not claimed

C3 is still not served, not migrated on any owner database, not activated, and not accepted. Central Engineering must still ratify the contract (§5), assign the migration owner and A1 parent, apply and review `integration_patch`, and separately approve A3 result eligibility. No clinical claim, release authorization, C4 or C5 work is implied by §10.

---

## 11. Addendum — A1 ⇄ C3 final integration compatibility (closed package)

Scope: the independent compatibility package Central Engineering requested against **A1 `c3c17051cd10948e6a95fba3e91108813b2e1b89`** (tree `c8400d19cbe78a5026069d291df3aa9c39ac065b`). It does not add C3 design, does not re-audit, does not activate anything, and does not touch the shared operational files on this branch. Everything below was re-run on a **fresh `git archive` of that exact A1 commit** (no in-place patched tree), so the results are reproducible from the published pointer alone.

### 11.1 The one interface decision this package makes explicit

A1's completion transaction terminates at `INFERENCE_SUCCEEDED`. `tr_assessment_review_insert_guard` (frozen A1/C2 schema) only admits an `assessment_review` row once the assessment is `PENDING_REVIEW`, and A1 deliberately does not perform that move.

**Ownership: C3 owns the owed `INFERENCE_SUCCEEDED → PENDING_REVIEW` transition.** It is executed as a **compare-and-set `UPDATE` inside the same transaction as the review insert** — guarded on `status = 'INFERENCE_SUCCEEDED'`, `current_result_id IS NOT NULL`, `active_attempt_id IS NULL`, `current_review_id IS NULL`, the expected review state and the expected review version. Consequences, all asserted:

- the barrier is **not** weakened: the move is a status transition on an existing row, never an `inference_result` insert, and `tr_result_insert_forbidden` remains the unconditional barrier;
- a review that fails at any later step (CAS, insert, notification, audit) rolls the status move back with it;
- A1 gains no new write; A1's own tests and invariants are unchanged;
- Central Engineering can instead take the transition if it prefers — the alternative is a single A1-side `UPDATE` at completion, and the compatibility suite asserts C3 tolerates **both** states (`INFERENCE_SUCCEEDED` and `PENDING_REVIEW`) in `_eligible_for_review`, `current_result_evidence()` and the review CAS. Only one writer may do it; today that writer is C3.

### 11.2 Defects found by running against the real A1 tree, and their corrections

| # | Defect | Correction | Where |
|---|---|---|---|
| 1 | `assert_single_digest_protocol()` compared the **order** of the 37 stored-result keys (`a1_keys == c3_fields`). A1's `_stored_digest_view` is an `OrderedDict` in a different order, so two identical protocols were reported as different. | Compare field **names** (`sorted()`); order is not part of the canonical JSON contract. | `completion.py` |
| 2 | `record_review` response carried no `status`, so a caller could not observe the state it had just driven. | Added `"status": updated_assessment.status` and declared it in the D3 candidate schema (now `PENDING_REVIEW`). | `service.py`, `openapi_candidate.py` |
| 3 | `_eligible_for_review` required `current_generation >= 1`; the accepted C2 schema admits `>= 0` and A1's first attempt is generation **0**. | Relaxed to `< 0`; the stale workflow test case moved from `generation=0` to `generation=-1`. | `service.py`, `test_workflow.py` |
| 4 | `current_result_evidence()` required exactly `PENDING_REVIEW`, so a genuine A1-completed result was invisible to C3. | Accept `constants.DURABLE_RESULT_STATUSES` (`INFERENCE_SUCCEEDED`, `PENDING_REVIEW`). | `sqlalchemy_adapter.py` |
| 5 | C3 could never insert a review on a real A1 result: the frozen guard raised `assessment_review_insert_forbidden`. | §11.1 owed-transition CAS inside the review transaction. | `sqlalchemy_adapter.py` |
| 6 | The integration patch patched only **one** of A1's **two** `tr_attempt_insert_guard` inventory sites (duplicate text anchor), leaving one startup verifier expecting the old pointer trigger. | Anchor-based patching of **every** site plus `assert_shared_integration` failing unless `overrides == sites`. | `integration_patch.py` |
| 7 | A1's strict verifier refused the 13 additive C3 triggers as "extra". | `C3_TRIGGER_NAMES` (13 names, derived from the candidate's own `CREATE TRIGGER` statements) is subtracted from the extra-trigger set; nothing else is admitted. The barrier, the dormant-activation scaffold and every column/CHECK expectation stay strict. | `migration_candidate.py`, `integration_patch.py` |
| 8 | Two candidate refusals still named the literal pre-A1 head. | The candidate now reports the actual accepted predecessor (`20261128_08` **or** `20261201_09`) and refuses any other head. | `migration_candidate.py`, tests |

### 11.3 Result-writer / reader compatibility (confirmed)

The canonical 37-key stored result digest is A1's; **no second protocol was introduced**.

- `completion.assert_single_digest_protocol()` now proves the field-**name** inventory is identical (A1 `RESULT_STORED_KEYS` vs C3 `result_digest_fields()`) and that both use the same canonical JSON settings.
- `tests/backend/c3/test_a1_compatibility.py::test_c3_and_a1_agree_on_the_persisted_result_digest` recomputes the digest from the row A1 wrote and compares it with the digest C3 reads.
- The isolation suite proves C3 consumes a result produced by **A1's actual completion transaction** (`term1.actual_integration.complete_success`) on a disposable DB at `20261201_09` + candidate, not a fabricated row: eligibility, snapshot binding, attempt binding and scientific payload types are all read from A1's own row.
- Five tamper refusals (wrong result id, wrong digest, wrong status, wrong attempt, extra field) each leave **zero** C3 residue.
- Patient projection stays **status-only** until B authorization; C3 exposes no result payload.

### 11.4 Migration and shared integration (linear, no activation)

Chain: `… → 20261128_07 → 20261128_08` (C2, frozen) `→ 20261201_09` (A1 dormant scaffold — **do not** skip) `→` **C3 candidate** (unassigned, applied by `upgrade_sqlite(..., predecessor="20261201_09")`) `→` `20261202_10` (A3 candidate, **prepared, not applied, not authorized**).

- The C3 candidate is still **not** an Alembic revision: it writes no `alembic_version` row (verified: head stays `20261201_09`), refuses any head other than the one it was told to accept, preserves every predecessor row byte-for-byte, and re-asserts the unconditional `tr_result_insert_forbidden` before and after.
- A1's dormant revision `20261201_09` is a prerequisite, never a step to skip; A3's `20261202_10` remains prepared and unapplied. Ordering is linear and each step is independently verifiable.
- Applying the shared integration patch is idempotent: first apply `constants (2) / models (5) / database (2 sites, 2 patched) / main (import, register)`; second apply `constants () / models () / database (2 sites, 0 patched) / main ()`.

**Integration instructions for Central Engineering** (in this order, on a disposable tree first):

1. `git archive` A1 `c3c17051cd10948e6a95fba3e91108813b2e1b89`.
2. Add `backend/app/term1_c3_doctor_workflow/` and `tests/backend/c3/` from this branch.
3. `python -c "from pathlib import Path; from backend.app.term1_c3_doctor_workflow.integration_patch import apply_shared_integration; print(apply_shared_integration(Path('.')))"` — expect `database_changed=(2, 2)`; run it twice to see `(2, 0)`.
4. `alembic upgrade head` (lands `20261201_09`), then `upgrade_sqlite(path, predecessor="20261201_09")`.
5. Boot the composed app: `verify_schema()` must pass. **Without** step 3 it must fail closed — verified: `RuntimeError … (differences: remove_constraint ux_assessment_id_current_review, remove_fk assessment, remove_column, remove_fk assessment_review)`.
6. Do **not** apply `20261202_10`; do **not** activate A1/A3.

### 11.5 Observed results (this package, re-run on the fresh extraction)

| Environment | Command | Result |
|---|---|---|
| this branch (standalone, no A1) | `pytest tests/backend/c3` | **85 passed, 11 skipped** (A1 compatibility suite skips by design: no `20261202_10` candidate) |
| fresh A1 `c3c1705` + this package | `pytest tests/backend/c3` | **86 passed, 10 skipped** |
| fresh A1 `c3c1705`, pre-integration tree | `pytest tests/backend/c3` | **95 passed, 1 skipped** — predecessor-preservation, ORM⇄migration parity and patch-apply tests all run here |
| lint | `ruff check tests/backend/c3 backend/app/term1_c3_doctor_workflow` | clean |

Skips are **deliberate precondition guards**, never silent passes: on the integrated tree the shared `Assessment` mapping carries C3's columns, so the shared ORM can no longer write *pre-C3* predecessor rows (the preservation evidence is produced on the pre-integration tree, where it runs unmodified and passes), and patch-apply/idempotency is replaced by `assert_shared_integration` on the already-integrated tree. Each skip message names exactly that.

### 11.6 Reproducible composed-application evidence (fresh `git archive` of A1 `c3c1705`)

| Probe | Observed |
|---|---|
| alembic head before candidate | `20261201_09` |
| candidate applied | `c3_tables = [assessment_review, document_acknowledgement, follow_up_message, notification_record]`; `result_barrier = tr_result_insert_forbidden` preserved byte-for-byte; `foreign_key_check` ok; head unchanged |
| candidate is not a revision | no `alembic_revision` table created; `alembic_version` still `20261201_09` |
| triggers | 42 total (predecessor + 13 C3 additive); barrier has no `WHEN` |
| served OpenAPI | `200`, **43 paths**, **11 C3 operations** |
| mounted `/v1` routes | **45** |
| unauthenticated D1 | `401`, `Cache-Control: no-store` |
| startup `verify_schema()` | **pass** on the candidate schema (only the known `assessment`⇄`assessment_review` `sorted_tables` cycle warning) |
| verifier inventory sites patched | **2 of 2** |
| unpatched comparison | startup **refuses** with the four schema differences (§11.4 step 5) |

### 11.7 Remaining blockers and owner decisions

1. **Shared-mapping ownership (Central Engineering).** On the integrated tree the shared `backend/app/term1/models.py` Assessment mapping carries C3's three columns, so pure C1/C2 code emits `current_review_id` against a database that has not yet had the candidate applied. This is inherent to integrating the mapping and the schema together; it means predecessor-preservation evidence must be produced **before** integration (as this package does) and that the mapping change and the candidate must land in the same release. Decision needed: confirm same-release coupling, or split the mapping change behind the revision.
2. **Migration identity/parent (Central Engineering).** The candidate still needs an accepted Alembic revision id, parent (`20261201_09`) and owner. It is deliberately unregistered.
3. **`INFERENCE_SUCCEEDED → PENDING_REVIEW` writer (Central Engineering vs C3).** C3 owns it today (§11.1) and tolerates both states; confirm the owner before A3's `20261202_10` lands.
4. **A3 result eligibility and A1 activation (A3/B owners).** Untouched and unimplied: no activation, no grant, no A3 revision applied, no B authorization inferred.

### 11.8 Final independent implementation status

The C3 candidate is **implementation-complete and compatibility-proven against the exact published A1 candidate**, on a disposable database only. It is still **not served** on this branch, **not migrated** on any owner database, **not activated**, and **not accepted**. Nothing here claims A2, A3 or B authorization. Published for Central Engineering integration and acceptance; work stops here.
