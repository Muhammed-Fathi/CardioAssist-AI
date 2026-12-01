# Central Engineering Coordination Packet — Term 1 C3 Doctor Workflow Readiness

**As of:** 2026-12-01 (UTC)<br>
**Checkpoint:** `CP01-R1 — documentation-only publication`<br>
**Status:** `READINESS_ONLY — NOT C3 IMPLEMENTATION AUTHORIZATION`<br>
**C2 baseline status:** `ACCEPTED` by Central Engineering for readiness at `070aff26aaadf58757c10b2902f655d8feae26b7`<br>
**Repository:** `Muhammed-Fathi/CardioAssist-AI`<br>
**Requested logical workstream:** `parallel/term1-c3-readiness`<br>
**Arena execution branch:** `arena/4cda2423-cardioassist-ai` (`active`)<br>
**Verified HEAD / accepted delivery baseline:** `070aff26aaadf58757c10b2902f655d8feae26b7`<br>
**Baseline tree:** `68d238dea2a1ad01adc1768e9f5c75029712a559`

> This CP01-R1 revision incorporates Central Engineering's explicit confirmation of the accepted C2 baseline. It authorizes publication of this readiness Markdown only. It authorizes no C3/C5 runtime work, schema or API contract change, test change, gate transition, merge, or clinical claim. Backend, migrations, shared contracts, existing tests, authorization/security policy, AI/OCR workers, model/data artifacts and clients remain untouched.

## 1. Executive determination

**C3 remains readiness-only: it is not authorized to implement or accept.** Central Engineering confirms the accepted C2 SAFE_SCOPE baseline is `070aff26aaadf58757c10b2902f655d8feae26b7`. That resolves the prior baseline-acceptance question for this checkpoint, but does not authorize runtime work or change A1/A2/A3/B. The checked runtime still has no C3 doctor queue, review-write, follow-up, inbox, history, DOC8 or DOC9 route/service implementation; no C3 migration or test namespace; and no reconciled C3 API/state/schema contract.

The main blockers are:

1. **A separate C3 implementation grant is absent.** CP01-R1 authorizes documentation publication only. No route, model, migration, contract, test or client work is authorized by acceptance of the C2 baseline.
2. **The accepted C2 database intentionally makes review writes impossible.** `assessment.review_state` is constrained to `NOT_REVIEWED`, `review_version` to `0`, and existing pointer/update guards prohibit changes. Assessment detail/list schemas expose the incomplete enum `NOT_REVIEWED`, `IN_REVIEW`, `CHANGED`, `ACCEPTED`; the controlling C3 design instead specifies `NOT_REVIEWED`, `ACCEPTED`, `REJECTED`, `REASSESSMENT_REQUESTED`. Reconciliation requires an explicit contract decision and a forward migration; do not modify accepted C2 contracts or migrations silently.
3. **A1/A2/A3/B remain gated.** The required snapshot is A1 incomplete, A2 not run, A3 and B not authorized. SAFE_SCOPE creates no inference-result row and does not reach review-eligible `PENDING_REVIEW`; do not fabricate a result or positive D3/D4 test.
4. **C3 contract decisions remain open:** review-state/API compatibility, CAS/version semantics, migration ordering, DOC9 note persistence, acknowledgement/event transactionality, idempotency/concurrency, and assignment/consent reauthorization require explicit disposition.
5. **C4 is not started.** It remains downstream of accepted C1–C3 evidence, an exact-SHA freeze, recorded A/B decisions, synthetic E2E, migration/restart/security regressions, hosted exact-head CI, owner-native Windows evidence, setup instructions and an evidence/blocker ledger.

### Required status snapshot

```text
C2_BASELINE=ACCEPTED@070aff26aaadf58757c10b2902f655d8feae26b7
A1=INCOMPLETE
A2=NOT_RUN
A3=NOT_AUTHORIZED
B=NOT_AUTHORIZED
C3=READINESS_ONLY
C4=NOT_STARTED
C5=NOT_STARTED
CLINICAL_DEPLOYMENT=NOT_CLAIMED
PRODUCTION_READINESS=NOT_CLAIMED
```

C2 baseline acceptance is not A1 completion, A2 evidence, A3/B authorization, C3 implementation authority, or C4/C5 acceptance. The separate C3 grant remains a future owner decision.

## 2. Verified repository, branch and baseline identity

| Item | Verified value |
|---|---|
| Repository | `Muhammed-Fathi/CardioAssist-AI`; `origin` is `https://github.com/Muhammed-Fathi/CardioAssist-AI.git` |
| Arena mapping | Requested `parallel/term1-c3-readiness` maps to assigned active branch `arena/4cda2423-cardioassist-ai` |
| Local branch before publication | `arena/4cda2423-cardioassist-ai` |
| Local HEAD / accepted baseline | `070aff26aaadf58757c10b2902f655d8feae26b7` |
| HEAD / baseline tree | `68d238dea2a1ad01adc1768e9f5c75029712a559` |
| Local ancestry check | `HEAD == accepted baseline`; `git merge-base HEAD 070aff26aaadf58757c10b2902f655d8feae26b7` returns that exact SHA |
| Baseline merge parents (GitHub API) | `5c96a2b9d5438b6600cf5eebebb70294fdeeadad` and `edc410cd176cbfd87ec05e7b66666c1576cf9919` |
| Delivery baseline | `delivery/term1-prototype` is the accepted baseline at the inspected checkpoint |
| Local clone | Shallow at the merge SHA; the raw commit object and GitHub API verified its two parent SHAs |
| Worktree before CP01-R1 commit | Only this readiness Markdown was untracked; no tracked changes or other untracked paths |
| Target remote branch before publication | `origin/arena/4cda2423-cardioassist-ai` had no advertised ref (`git ls-remote --heads` returned no row); the normal push will create that same branch |

The baseline identity and ancestry were checked locally and against GitHub's commit API. No branch switch or replacement branch was made. The requested publication is to the assigned branch only; no PR or merge is authorized.

## 3. PR and reference review

### Current GitHub PR state

| PR | Current state at review | C3-relevant finding |
|---|---|---|
| [#149 — integrated C2 SAFE_SCOPE](https://github.com/Muhammed-Fathi/CardioAssist-AI/pull/149) | Merged 2026-11-30 into `delivery/term1-prototype`; head `edc410cd176cbfd87ec05e7b66666c1576cf9919`; merge/accepted baseline `070aff26aaadf58757c10b2902f655d8feae26b7`; 128 changed files | The merge and baseline are verified. Central Engineering explicitly confirms this baseline as accepted in CP01-R1; this supersedes the earlier packet's unresolved-baseline wording. Acceptance does not imply A1/A2/A3/B completion or C3 implementation authority. The C2 changes to `main.py`, Term 1 models/constants/triggers/OpenAPI, `Database.verify_schema`, `migrations/env.py`, migrations 07/08, shared C2 contracts and head-pinned tests are the shared integration surface C3 would eventually extend. |
| [#150 — Candidate A A1 execution checkpoint](https://github.com/Muhammed-Fathi/CardioAssist-AI/pull/150) | Open draft; base `070aff26aaadf58757c10b2902f655d8feae26b7`; head `a43c063bc8cbc48cc053dcd403a66e632ead5e61`; 57 files; updated `2026-12-01T02:48:13Z`; currently mergeable | GitHub's current path inventory is A1-focused: `ai/inference.py`, `backend/app/term1_c2/`, `term1_ai_worker/`, A1 documentation, A1/backend tests and experiments. It contains no `backend/migrations/**` path and does not currently touch the C3 proposed package, `main.py`, core `backend/app/term1/` integration files, `storage/database.py`, `migrations/env.py`, shared contracts or proposed `tests/backend/c3/`. This is an exact-head path observation only, not a semantic or future merge guarantee; re-fetch before assigning owners or integrating. The required checkpoint remains `A1=INCOMPLETE`; no A1/A2/A3/B status is advanced here. |
| [#151 — C5 Streamlit demonstration/client handoff](https://github.com/Muhammed-Fathi/CardioAssist-AI/pull/151) | Open draft; base `070aff26…`; head `fca957a230b09624fdab122d3f8b65881ed8dde5`; one added Markdown file | Documentation-only; it is not C3/C5 implementation authorization. Its proposed sequence is `A1 → A2 → A3 → B → C3 → C4`, and C5 is after accepted C4. This is relevant delivery direction but remains an open draft; it exposes a sequencing question because C0 separates A3 from B and B specifically governs patient score display. |

PR #150's latest owner checkpoint records `A1=INCOMPLETE`, `A2=NOT_RUN`, `A3=NOT_AUTHORIZED`, `B=NOT_AUTHORIZED`. Test summaries in PR comments are owner-reported checkpoints, not independently rerun evidence in this readiness review. No AI worker, model artifact, private data, or test suite was run or modified for this packet.

### Historical readiness reference — planning input only

Reference commit [`213445dcc73507cc8703f2a4a6f074b4e3544039`](https://github.com/Muhammed-Fathi/CardioAssist-AI/tree/213445dcc73507cc8703f2a4a6f074b4e3544039/docs/term1/accelerated_delivery_readiness) was reviewed through GitHub's Contents API. Relevant inputs included `C3_IMPLEMENTATION_READINESS.md`, `ARENA_C3_IMPLEMENTATION_PROMPT.md`, `C4_DEMO_AND_ACCEPTANCE_SCENARIOS.md`, `PARALLEL_EXECUTION_AND_DEPENDENCY_MATRIX.json`, `README.md`, and `ACCELERATED_DELIVERY_VERIFICATION.md`.

That package supports the same preparation-only posture: rebind to the latest accepted base; require C2 acceptance, an explicit C3 grant and a frozen migration/API boundary; reuse existing auth, audit, transaction, idempotency and model foundations; keep C4 synthetic and honest. Its branch/PR status snapshot is historical (for example, it describes #149 as open at `96e9354…`); it is **not** the current baseline, C2 acceptance evidence, or authorization. The reference commit was not added to this checkout and did not override current branch or PR facts.

## 4. C3 scope described by the controlling plans

The following are proposed C3 operations in [`TERM1_API_INTEGRATION_MATRIX.md`](TERM1_API_INTEGRATION_MATRIX.md), the C0 architecture, and the C2 API/OCR contract. They are not served routes in the current backend.

| ID | Proposed operation | Core responsibility / boundary |
|---|---|---|
| D1 | `GET /v1/doctor/patients` | Doctor's currently authorized patient/assignment list only |
| D2 | `GET /v1/doctor/assignments/{assignment_id}/assessments` | Queue scoped to that active assignment; eligible review states must be specified |
| D3 | `POST /v1/assessments/{id}/reviews` | Append-only decision plus authoritative review-state/version CAS, audit and any required notification; idempotent |
| D4 | `POST /v1/assessments/{id}/follow-up` | Doctor-authored educational note/demo prescription; atomic message + notification; idempotent and eligibility-gated |
| M1 | `GET /v1/me/messages` | Patient-only inbox projection |
| M2 | `GET /v1/me/notifications` | Patient-only durable notification list |
| M3 | `POST /v1/me/notifications/{id}/read` | Patient-owned read transition with version/idempotency semantics |
| H2 | `GET /v1/me/history` | Patient's own redacted longitudinal history |
| H3 | `GET /v1/doctor/assignments/{assignment_id}/history` | History limited to the specified active assignment |
| DOC8 | `GET /v1/doctor/assignments/{assignment_id}/documents/{document_id}/content` | Download only a report bound to an assessment in that assignment; verify stored and bind-time digests before headers/body |
| DOC9 | `POST /v1/doctor/assignments/{assignment_id}/assessments/{assessment_id}/documents/{document_id}/acknowledge` | Idempotent **acknowledge-only** action bound to a non-null `assessment_document.binding_id`; never assert clinical verification |

C0 §7.4 makes `assessment.review_state` authoritative: `NOT_REVIEWED → ACCEPTED | REJECTED | REASSESSMENT_REQUESTED`. Reviews are append-only and CAS on expected state/version; illegal transitions or stale writes conflict. A follow-up requires a current successful result and an eligible review (`ACCEPTED` or `REASSESSMENT_REQUESTED`); `REJECTED` blocks follow-up; the assigned doctor is the author; no follow-up is allowed twice for one review. AI cannot author a review, note or prescription.

The intended role boundary is assignment-based, not a global `patient.doctor_id`: admins have no clinical-content access; patients see only their own records; doctors are scoped to the exact active `doctor_patient_assignment` bound to the assessment. Wrong, unrelated or revoked object access must remain non-enumerating (normally the specified 404); wrong-role errors remain distinct. The patient's review/message projection must not reveal score or research diagnostics before B. A “Reviewed” label must accompany the actual authoritative decision.

Out of scope: real/clinical patient data, clinical deployment claims, AI-generated prescriptions/advice, new inference or OCR behavior, push/email/SMS, realtime chat, medication scheduling, threshold alerts, client implementation, or C5 GUI work.

## 5. Existing C3-relevant implementation and hard boundaries

### Present foundations to reuse

| Source | Verified current capability | C3 implication |
|---|---|---|
| [`backend/app/main.py`](../../backend/app/main.py), [`backend/app/term1/c2_api.py`](../../backend/app/term1/c2_api.py) | App registers C1 routes, C2 H1a/H1b/S1–S3 and DOC1–DOC7. The composed inventory is 34 operations / 32 paths. There is no C3 registrar. | Additive C3 registration must be explicit and covered by the operation allowlist; no route inference from a client prompt. |
| [`backend/app/term1/assessments.py`](../../backend/app/term1/assessments.py), [`backend/app/term1/c2_authz.py`](../../backend/app/term1/c2_authz.py) | Assessment projections already separate patient and assigned-doctor access; patient writes use patient/consent/assignment helpers. Doctor assessment reads check the exact doctor profile and assessment assignment, returning non-enumerating not-found for unrelated/revoked access. | Reuse the existing account/session/role and assignment model. C3 still needs an explicit reviewed doctor-operation scope, especially for replays and histories; do not create parallel RBAC. |
| [`backend/app/term1/tx.py`](../../backend/app/term1/tx.py) | `write_transaction` uses SQLite `BEGIN IMMEDIATE`, commits all business effects together, and rolls back on any failure. | Review/version changes, audit, idempotency, messages and notification rows must share the intended transaction. |
| [`backend/app/term1/idempotency.py`](../../backend/app/term1/idempotency.py), `backend/app/term1/c2_api.py` | Durable replay identity includes user scope, actor binding, operation and target; the helper supports live `on_replay` authorization. | Reuse the existing actor-bound mechanism for D3/D4/M3/DOC9; define exact operation/target/request fingerprints and live reauthorization per operation. |
| [`backend/app/term1/audit.py`](../../backend/app/term1/audit.py), [`backend/app/term1/constants.py`](../../backend/app/term1/constants.py) | Audit writes are transactional, metadata-only and restricted to closed event/subject vocabularies. | Extend the established vocabulary only after review. Never put note, prescription, raw report, score, secret or clinical narrative into an audit payload. Do not create a second audit subsystem. |
| [`backend/app/term1_c2_documents/models.py`](../../backend/app/term1_c2_documents/models.py), `backend/app/term1_c2_documents/service.py` | C2 provides immutable document/extraction/binding records; `assessment_document.binding_id` is non-null; binding resolution/persistence and verified-byte storage exist. The ORM and migration 08 already permit the C3-only `DOCTOR_ACKNOWLEDGED` event value, but C2 does not emit it. | DOC8/9 can extend the existing document boundary. Preserve patient-only DOC1–DOC7 semantics, the verified-byte path, binding identity and C2 event behavior; do not touch OCR workers or fixture allowlists. |
| [`backend/app/term1/constants.py`](../../backend/app/term1/constants.py) | Planned `REVIEW_*` constants include the four C0 review states. | Constants alone do not make state changes valid: ORM, migration and trigger constraints remain C2 SAFE_SCOPE-closed. |

### Current implementation is deliberately narrower than C3

- Migrations present are `20261017_01` through `20261126_06`, C2 `20261128_07`, and C2 documents `20261128_08`. There is no `20261129_09` revision or C3 model/table implementation.
- `Assessment` ORM/database constraints pin `review_state='NOT_REVIEWED'` and `review_version=0`; the C2 update guards reject review-state/version mutation. C2 creates assessments in that fixed state.
- Migration 07 has an unconditional inference-result insert denial in SAFE_SCOPE. Current manual submissions terminate `INFERENCE_UNAVAILABLE` / `real_ai_not_authorized`; they do not create a result row or a review-eligible `PENDING_REVIEW` assessment.
- `main.py` registers no D1–D4, M1–M3, H2/H3 or DOC8/DOC9 route. Current tests are under C1/C2/C2-core namespaces; no C3 suite exists.
- `backend/app/storage/database.py` verifies the current Alembic head, ORM/schema parity and the explicit C2/document trigger inventory. `backend/migrations/env.py` registers C1 and C2 document models, not C3 models.
- The current canonical contract source contains C1 and C2 modules only: `paths-*.yaml` and `c2-paths-*.yaml`; C2 assessment/document modules are `shared/contracts/term1/c2-paths-assessment.yaml` and `c2-paths-documents.yaml`. No C3 path/schema module or C3 error codes are present.
- [`tests/backend/c1/test_c1_migrations.py`](../../tests/backend/c1/test_c1_migrations.py) and [`tests/backend/c2_core/test_c2_schema.py`](../../tests/backend/c2_core/test_c2_schema.py) pin the current integrated head at `20261128_08`; the C1 migration test asserts the C3 review/message/notification tables are absent. These are preservation constraints, not tests to delete or weaken.

## 6. Dependencies, authorization and sequencing conflicts

| Dependency | Current evidence | Readiness consequence |
|---|---|---|
| C2 accepted base | Central Engineering confirms `070aff26aaadf58757c10b2902f655d8feae26b7` as the accepted baseline for CP01-R1. The accepted baseline is not an A1/A2/A3/B result or C3 grant. | Treat this exact SHA as the immutable readiness base. Re-verify any later A1 or implementation candidate's ancestry and required evidence; do not reopen or silently reinterpret the accepted baseline in this packet. |
| C3 grant | No C3 owner implementation grant exists in the reviewed current records. The user instruction for this checkpoint is readiness-only. | No C3 route/model/migration/contract/test edits in this workstream. A separate exact-scope owner authorization and independent review are required later. |
| A1/A2/A3 | PR #150 is an open A1 draft; its latest owner checkpoint says A1 incomplete and A2 not run. | No real inference activation or successful result can be assumed. No fabricated success/result may be used for C3 tests. |
| B | B is not authorized. C0 describes B as the patient score-display gate; PR #151's draft delivery order puts B before C3. | Central Engineering must decide if B is a hard stage-order prerequisite or only a patient-score projection gate. Until B, patient outputs remain status-only regardless of C3 implementation. |
| Review/follow-up eligibility | C0 §7.2/§7.4 requires a successful result and `PENDING_REVIEW` before review/follow-up. SAFE_SCOPE has no result rows and does not reach that state. | Positive D3/D4 cases require A3 authorization plus a genuine authorized inference result, or a formally approved scope amendment. Until then, test fail-closed rejection only; never seed a fake successful result. |
| C4 | `C4=NOT_STARTED`. The stage plan requires accepted C1–C3, exact-SHA freeze, A/B decisions, synthetic E2E, migration/restart/security regressions, hosted exact-head CI and owner-native Windows evidence. | No C4 rehearsal or acceptance is part of CP01-R1. Do not claim a complete journey before C3 and applicable gates/evidence; see decision CE-C3-R1-12. |
| C5 | PR #151 is a draft documentation addendum; it places C5 after accepted C4 and forbids GUI work now. | No C5 or React/Flutter client implementation in this task or as an implied C3 dependency. |

### Recommended gate interpretation for Central Engineering to confirm

The most conservative reading of the controlling materials is:

1. Preserve the CE-accepted C2 baseline at `070aff26aaadf58757c10b2902f655d8feae26b7`; before future implementation, re-verify the candidate's exact ancestry and applicable A1/A2/A3 evidence, then require a separate exact-scope C3 owner grant.
2. Do not accept D3/D4 as complete until a real, authorized A3 path can produce a genuine eligible assessment. If A3 remains closed, C3 may only demonstrate documented fail-closed behavior and any independently authorized non-inference surfaces; it is not full C3 acceptance.
3. Keep B closed and enforce no-score-before-B. The recommended distinction is that B gates patient-visible scores, while A3 gates positive D3/D4 inference-dependent tests; PR #151's draft sequence places B before C3, so CE/owner must explicitly ratify the order in CE-C3-R1-11. This packet does not override either source.
4. Preserve the exact A1/A2/A3/B status above. No test fixture, mock, direct SQL insert, status override or offline result may be presented as a successful inference.

## 7. Contract and schema decisions that must be frozen before implementation

These items are gaps or conflicts in the inspected design sources; they are not resolved by this packet.

1. **Review-state contract drift.** The C0 and C2 schema specifications define `NOT_REVIEWED`, `ACCEPTED`, `REJECTED`, `REASSESSMENT_REQUESTED`. `backend/app/term1/constants.py` has those four values. Current shared response schemas [`term1_assessment_get_response.schema.json`](../../shared/contracts/term1/schemas/term1_assessment_get_response.schema.json) and `term1_me_assessments_response.schema.json` instead enumerate `NOT_REVIEWED`, `IN_REVIEW`, `CHANGED`, `ACCEPTED`. Current DB constraints permit only `NOT_REVIEWED`. Freeze one canonical set and its versioned schema before changing runtime or DDL.
2. **Assessment migration mechanics.** A C3 migration must expand the current state/version checks and replace/extend the update guards while retaining C2 immutability and pointer invariants. Because the current schema uses CHECK constraints and SQLite triggers, the selected C3 revision needs an explicit, tested forward path (including any required SQLite batch/table rebuild) and a downgrade that restores the exact predecessor trigger definitions on an empty disposable database. Do not edit migrations 07/08.
3. **Review request/response and errors.** The API matrix gives D3/D4 outlines, not full request/response schemas. It uses shorthand `transition_conflict`, while C0 names `review_transition_conflict`. Current runtime/shared error catalogues have no C3 review/follow-up/notification codes. Freeze exact error-code/status mappings, rationale/reason-code vocabulary, field bounds, pagination and replay responses.
4. **Notification version and delivery semantics.** C0 specifies version-CAS transitions (`PENDING → DELIVERED`, `PENDING → READ`, `DELIVERED → READ`) and `409 version_conflict`; the M3 matrix shows an empty `{}` request and no explicit expected-version/ETag field. It also labels M2 a read-only list, without specifying what creates `DELIVERED`. Decide how the version is supplied and whether listing is side-effect-free; keep notifications in-app only, with no unapproved push/email/SMS or parallel outbox service.
5. **Follow-up schema and authorization.** Define the exact educational note/demo-prescription JSON schema, length/enum constraints, response projection and audit treatment. Confirm whether current consent is required for each doctor write/read/replay, and how assignment revocation affects historical review, messages and history. Use operation-specific live authorization; do not silently apply patient-write consent rules to all reads or weaken assignment revocation.
6. **DOC9 request/table mismatch.** The C2 API/OCR contract's proposed DOC9 body includes optional `note` (≤500 chars); the C3 `document_acknowledgement` table design lists only IDs and `acknowledged_at`. Decide whether `note` is removed/rejected, persisted in a specified immutable field, or represented as metadata without clinical narrative. DOC9 remains acknowledge-only. Its uniqueness must use non-null `assessment_document.binding_id`, so duplicate acknowledgements are rejected even when manual attachments have `NULL` extraction IDs.
7. **DOC9 consent/replay rule.** The C2 cross-cutting API text says DOC9 replay rechecks active consent and active assignment. C0 review/follow-up rules emphasize the active assignment or a separately recorded historical grant. Confirm the exact, operation-specific consent and assignment requirements for DOC8/DOC9 and for review/follow-up replays.
8. **C3 route/schema composition.** Current `backend/app/term1/openapi.py` composes C1 `paths-*.yaml` and C2 `c2-paths-*.yaml` modules and asserts explicit operation/schema inventories. Add a reviewed C3 module and extend the composer/allowlist intentionally; do not hand-add route objects without updating the canonical served contract and schema tests. Resolve path placeholder consistency (`{id}` versus `{assessment_id}`) while freezing D3/D4.
9. **Migration numbering and A1 ordering.** The older C0 §9 text calls C3 `_07`; accepted P-25 records and C2 specs place C2 at `20261128_07` + `20261128_08`. C3 `20261129_09` is only a proposed next revision if no A1 activation/persistence migration must precede it. The final revision ID and parent are unresolved until A1's durable schema needs and exact merge order are reviewed. Treat C0's `_07` as superseded historical planning; do not edit prior migrations, reserve a conflicting revision, or create a second Alembic head.

## 8. Proposed file ownership — only after the gates above

This is an ownership proposal for a future, separately authorized implementation; it creates no current edit permission. Exact package placement remains subject to Central Engineering approval. Current Arena 1 ownership is bound to PR #150's exact reviewed head and path inventory in CE-C3-R1-09 below; re-fetch that inventory immediately before any future integration.

| Owner | Proposed ownership after authorization | Guardrail |
|---|---|---|
| Central Engineering contract/implementation approver | Resolve the decision register, select the canonical C3 contract and migration chain, name one integrator, and issue any separate exact-base/scope C3 grant. | CP01-R1 approval/publication does not grant implementation authority. |
| Arena 1 / A1 owner | Retain exclusive ownership of all current PR #150 paths at head `a43c063bc8cbc48cc053dcd403a66e632ead5e61`, including A1 inference/worker code, A1 documentation and A1 tests; exact list is in CE-C3-R1-09. | C3 must not edit or reassign those paths. Any future A1 persistence migration or shared-file change requires a refreshed diff and explicit migration/integration sequencing. |
| C3 domain implementer (one owner) | New C3-only API/service modules (proposed `backend/app/term1_c3/`), new C3 operation path/schema modules under `shared/contracts/term1/`, and new `tests/backend/c3/`. | Do not rewrite existing C2 contracts silently; no parallel auth/audit/idempotency/notification subsystem; no simultaneous edits to shared integration files. |
| Document-boundary implementer (assigned explicitly) | Narrow DOC8/DOC9 extensions to `backend/app/term1_c2_documents/api.py` and `service.py`, plus dedicated DOC8/DOC9 tests. | No OCR worker, private storage policy, fixture, upload/extraction/confirmation or C2 S1-binding changes; preserve verified-byte-before-headers behavior. |
| Single migration owner | One additive C3 Alembic revision after the A1/C3 ordering decision; `20261129_09_c3_clinical_workflow.py` is provisional only if the chosen chain has no earlier A1 DDL. Owns ORM/migration parity, preserved-data proof and downgrade restoration. | One editor for the assessment rebuild/constraints/triggers; never edit migrations 01–08; no duplicate revision/head. |
| Core integration owner (single editor) | Shared seams: `backend/app/main.py`; `backend/app/term1/models.py`, `backend/app/term1/constants.py`, `backend/app/term1/errors.py`, `backend/app/term1/audit.py`, `backend/app/term1/openapi.py`, `backend/app/term1/triggers.py`, `backend/app/term1/assessments.py`, `backend/app/term1/c2_authz.py`, `backend/app/term1/idempotency.py`; `backend/app/storage/database.py`; `backend/migrations/env.py`; error/operation/schema inventories. | Sole editor of cross-cutting registration and verifier changes. Preserve all accepted C1/C2 behavior and the exact 34-operation pre-C3 baseline; serialize these edits after checking Arena 1's current head. |
| C3 test owner + integration owner | New C3 tests; only narrowly reviewed updates to `tests/backend/c1/test_c1_migrations.py` and `tests/backend/c2_core/test_c2_schema.py` to add a real revision-08 checkpoint and 08→selected-revision assertions. | Keep current C1/C2 data/security assertions. Never delete or weaken them to make a new head pass. |
| Protected paths | Arena 1's exact PR #150 path set; `ai/`, OCR workers, fixtures/private data, migrations 01–08, existing C1 authorization/security policy, client repositories and C5 GUI. | Excluded from CP01-R1 and from C3 unless a later explicit, exact-path owner grant says otherwise. |

Current PR #150 has no exact path overlap with the proposed new `term1_c3/`, C3 contract modules, `tests/backend/c3/`, C3 migration, `backend/app/main.py`, core Term 1 integration files, `storage/database.py` or `migrations/env.py`. That observation is not a semantic compatibility guarantee: keep the current A1 paths with Arena 1, and let one named integrator serialize any shared seam after rechecking both exact heads. No code paths are changed by CP01-R1.

## 9. Ordered implementation checkpoints (future, gated)

| Checkpoint | Work and exit evidence | Gate / stop condition |
|---|---|---|
| **0 — CP01-R1 independent review (current next checkpoint)** | Independently review the accepted `070aff…` baseline and each CE-C3-R1 decision; approve/revise recommendations; decide A1/A3/B and migration ordering; name one contract owner, one integrator and any future C3 owners. | **Documentation only.** C3 remains `READINESS_ONLY`; no runtime, contract, migration or test changes and no inferred implementation grant. |
| **1 — C3 contract and schema freeze (future, only after CP01-R1 disposition)** | Approve one D1–D4/M1–M3/H2–H3/DOC8–DOC9 inventory, versioned request/response schemas, role/assignment/consent rules, errors, CAS, idempotency/replay, pagination, redaction, audit, notification lifecycle, DOC9 note disposition and migration order. | No API, migration, model, service or test implementation until every applicable decision has a recorded owner disposition and a separate C3 grant. |
| **2 — Additive migration/model checkpoint** | After the A1-vs-C3 ordering decision, author exactly one new C3 revision with the selected parent (08 only if no A1 persistence/activation DDL is ordered before C3); preserve all accepted C2 rows, constraints and unrelated security triggers; extend read-only schema/trigger verification. Test the selected linear chain from 08, populated-C2 upgrade, metadata/DDL parity, FK/integrity checks and downgrade refusal/restoration. | `20261129_09_c3_clinical_workflow` is provisional, not reserved. Never edit 01–08, stamp/auto-repair, create a second Alembic head, or weaken SAFE_SCOPE result denial. Stop on any mismatch or data-loss risk. |
| **3 — Read-only C3 surfaces and DOC8** | Implement the approved patient/doctor lists, queues, histories and bound-document read. Reuse exact active-assignment checks and the existing verified-byte path; keep patients self-only and doctors assignment-bound. | D2 returns no review-eligible SAFE_SCOPE assessments; do not fabricate a queue item. DOC8 must verify both `content_sha256` and `document_sha256_at_bind` before response headers/body. |
| **4 — Review and DOC9 checkpoint** | Implement D3 as append-only review plus state/version CAS; implement DOC9 acknowledgement against the exact non-null binding; commit replay, audit and notification effects in the approved transaction boundary. | D3 positive/accepted-review test is blocked until a genuine authorized current result is possible. With gates closed, test only refusal/no-mutation for `INFERENCE_UNAVAILABLE` and other ineligible states. DOC9 remains acknowledge-only. |
| **5 — Follow-up, inbox and read state** | Implement D4 eligibility and doctor authorship; atomically create a message, associated notification, audit and idempotency row. Add M1/M2/M3 projections and the approved read/version transition. | A rejected review, missing/stale result, wrong assignment or duplicate follow-up must create no partial message/notification. No AI author, external delivery channel or unapproved outbox architecture. |
| **6 — Cross-stage verification** | Run new C3 positive/negative/concurrency tests, migration 09 tests, C1/C2 regressions, contract inventory/schema checks, restart and legacy preservation on the exact candidate; execute owner-native Windows and exact-head hosted checks. Report each result by exact SHA and platform. | No C3 acceptance from Linux-only or earlier-head results; no skip/failure/timeout hidden. No positive review/follow-up evidence unless the required inference gate is genuinely authorized and exercised. |
| **7 — C3 acceptance, then C4 planning** | Independent review and explicit owner acceptance of exact C3 head. Only then freeze the C4 input and run the accepted synthetic E2E and handoff checklist. | No automatic stage progression, main merge, C5, production-readiness or clinical claim. |

## 10. Acceptance-test plan for the authorized future stage

These are **planned tests, not tests run by this packet**. Every failure path must leave no partial write. The C3 implementation must not create or rely on fabricated successful inference results.

### Positive behavior

- **D1/D2/H2/H3:** synthetic patient/doctor data created through existing C1 flows; list and history results contain only the caller's own patient records or the exact active assignment. Stable cursors and redacted patient/doctor projections are schema-validated.
- **D3 review:** after a real authorized A3 result is available, an assigned active doctor submits one legal decision; one append-only review row and one expected-state/version increment commit; replay returns the original allowed response; the patient gets only the approved review/message projection. This case is explicitly **blocked today**.
- **D4 follow-up:** for a current eligible result and `ACCEPTED` or `REASSESSMENT_REQUESTED`, an assigned doctor authors the approved educational note/demo-prescription; exactly one message and its notification commit with audit/idempotency. This case is explicitly **blocked today**.
- **M1/M2/M3:** patient lists only their messages/notifications, marks an owned item read once, repeats the authorized request idempotently, and sees durable state after restart. A valid notification must originate from a legitimate C3 event under the approved contract.
- **DOC8/DOC9:** use an actual fabricated report uploaded through DOC1 and bound by normal C2 S1 SAFE_SCOPE. The assigned doctor can download the verified bound bytes and acknowledge that binding once; cover both manual bindings with null extraction IDs and extraction-linked bindings. No inference result is needed for these document operations.

### Negative/security behavior

- Patient attempts D1–D4/H3/DOC8/DOC9; doctor attempts patient-only M1–M3/H2; admin attempts any clinical content; unknown, wrong-patient, unassigned or revoked assignment/document/assessment; suspended/disabled actor; cross-assignment history. Preserve exact wrong-role versus non-enumerating 404 behavior.
- D2/D3/D4 reject `INFERENCE_UNAVAILABLE`, `INFERENCE_ABSTAINED`, `INFERENCE_ERROR`, absent/stale current result, illegal transition, `REJECTED` follow-up, wrong expected review state/version, wrong doctor and reassessment/linkage mismatch. Assert unchanged review/version and zero result/message/notification writes on rejection.
- Direct SQL attempts to mutate or delete review history, fabricate a review transition, reset the version, bind a reviewer to a different assignment, or create an AI/non-doctor author are rejected by constraints/triggers or the transaction layer.
- D4 duplicate-for-review and wrong recipient; patient response score/diagnostic leakage before B; audit/log payload contains no note, prescription, raw OCR, token or model internals.
- DOC8: wrong/unbound document, revoked assignment, tampered stored bytes, bind-time digest mismatch, oversized/unsafe file. Wrong-owner errors disclose no bytes; integrity mismatch is returned before any binary status/headers/body.
- DOC9: wrong assessment/assignment/binding; extraction ID/version not exactly equal to binding; stale version; duplicate acknowledgement (including `extraction_id IS NULL`). On every failure, no acknowledgement/event/replay row is committed.
- M3: wrong recipient/unknown ID, stale version, backward transition, repeated read, concurrent read and replay after authorization change; no other user's notification IDs or state are disclosed.

### Concurrency and transaction atomicity

- Two independent SQLite connections race D3 with the same expected state/version but different idempotency keys: exactly one review/state transition wins; the other returns the specified conflict and creates no duplicate review/notification. Repeat with the same key/request: one effect, one replay. Changed payload/operation/target under the same actor key conflicts.
- Two connections race D4 for the same `review_id`: one follow-up/message and one associated notification maximum, protected by transaction plus unique constraint; crash/failure injection between message, notification, audit and idempotency proves all-or-nothing rollback.
- Race DOC9 acknowledgement for one binding with identical and different keys: one durable acknowledgement/event, duplicate safe replay or the frozen conflict; null extraction does not bypass uniqueness.
- Race M3 reads/writes with the same and stale versions: one monotonic state, no reset from `READ`, no duplicate audit/idempotency effects beyond the contract.
- Revoke assignment/consent between initial request and replay or mutation; verify the operation-specific live reauthorization decision and zero unauthorized cached responses/effects.

### Migration, restart and preservation

- One Alembic head only; upgrade the accepted database through the CE-selected linear A1/C3 chain; `Database.verify_schema()` and `alembic check` agree with ORM metadata; exact trigger inventory is present; `PRAGMA foreign_key_check` and integrity checks are clean.
- Test 08 as an explicit historical checkpoint with no C3 tables, then upgrade `08 → C3` if there is no A1 DDL or `08 → A1 revision → C3` if the ordered A1 persistence migration is required. On an empty disposable DB, downgrade C3 to its exact selected predecessor and re-upgrade; any populated C3 database refuses destructive downgrade. Restore that predecessor's trigger SQL/tables exactly; never edit 01–08.
- Existing 01–08 tables/data, account/session/assignment/consent rules, C2 profiles/snapshots/bindings, SAFE_SCOPE `inference_result` insert denial, DOC1–DOC7, legacy monitoring/prediction routes and the 34-operation pre-C3 allowlist remain intact. The new C3 operations are added to the allowlist deliberately, not by relaxing it.
- Restart preserves reviews, messages, notifications, read state, DOC9 acknowledgements and in-TTL replay behavior. Full exact-head backend/contracts/audit checks and owner-native Windows results are recorded; inherited failures/skips remain visible.

## 11. C4 prerequisites and downstream boundary

`C4=NOT_STARTED`. C4 is a later acceptance stage, not part of CP01-R1 or C3 readiness. Before C4 can start, the controlling stage plan requires accepted C1–C3 stages, a frozen exact SHA, A/B decisions recorded, a full synthetic E2E, migration/restart/security regressions, hosted exact-head CI, owner-native Windows evidence, setup instructions and a complete blocker/evidence ledger. The historical C4 scenario document is planning-only; blocked/unavailable paths must remain explicit. No walkthrough constitutes scientific validation, clinical readiness or deployment evidence.

No C4 rehearsal or acceptance is performed or authorized by this publication. A future, separately authorized rehearsal must show unavailable paths honestly while A1/A2/A3/B remain gated; it cannot demonstrate a genuine model result, positive review or patient-visible score without the separate authorizations and exact-head evidence. No score may appear by fallback. PR #151 proposes a later C5 local Streamlit demo only after accepted C4; `C5=NOT_STARTED`, and no C5 or React/Flutter implementation is authorized here.

## 12. Dedicated Central Engineering decision register — CP01-R1

**Decision posture:** Central Engineering has confirmed the C2 baseline acceptance at `070aff26aaadf58757c10b2902f655d8feae26b7`; that is not an open item. The decisions below remain **OPEN — recommendations for independent CE/contract-owner disposition**, except where a controlling baseline fact is recorded. Alternatives and tests are prospective. This register changes no API contract, schema, migration, runtime, test or gate.

### CE-C3-R1-01 — Reconcile review-state contract across DB, API, projections and tests

**Status / question:** Open. The accepted database permits only `NOT_REVIEWED` / version `0`; current assessment detail/list schemas enumerate `NOT_REVIEWED`, `IN_REVIEW`, `CHANGED`, `ACCEPTED`; C0's controlling C3 design uses `NOT_REVIEWED`, `ACCEPTED`, `REJECTED`, `REASSESSMENT_REQUESTED`. Runtime projections and test expectations must align without making existing C2 data unreadable.

**Alternatives:** (A) Freeze the accepted C2 v1 schemas and add a versioned C3-compatible projection/schema for the four-state contract; any existing route that can emit a new state must receive an explicit, versioned schema amendment before it does. (B) Approve a formal compatibility amendment to the existing response schemas, documenting the state vocabulary change and release boundary. (C) Expand the canonical state machine to retain `IN_REVIEW`/`CHANGED` as states or aliases.

**Recommended choice:** Use the C0 four-state vocabulary as the only C3 review state machine; preserve accepted v1 schema artifacts until the contract owner explicitly selects A or B. Do not implement C by inference. No response may emit a value its served schema rejects, and no schema file is edited in CP01-R1.

**Rationale:** This honors the accepted C2 boundary, avoids silently breaking a published contract, and removes the known DB/schema/runtime mismatch before any review state can be persisted.

**Affected paths:** `backend/app/term1/constants.py`, `backend/app/term1/models.py`, `backend/app/term1/assessments.py`, `backend/app/term1/c2_api.py` (only if projection ownership is assigned there), new modules under `backend/app/term1_c3/`; `shared/contracts/term1/schemas/term1_assessment_get_response.schema.json`, `shared/contracts/term1/schemas/term1_me_assessments_response.schema.json`, and new/versioned C3 schemas under `shared/contracts/term1/schemas/`; `backend/app/term1/openapi.py`; `tests/backend/c2_core/test_c2_schema.py`, relevant C2 projection tests and new tests under `tests/backend/c3/`. Keep accepted migration 07/08 files unchanged.

**Future acceptance tests:** Validate exact enum parity among the selected schema version, runtime response model and DB state constraints; all four approved values round-trip in new C3 projections; old C2 rows at `NOT_REVIEWED` still read; invalid `IN_REVIEW`/`CHANGED` values are rejected unless separately ratified; schema and operation inventories include every selected projection.

### CE-C3-R1-02 — Define review state/version CAS semantics

**Status / question:** Open. Freeze how D3 expresses expected state/version, increments version, reports conflicts and binds a retry to the original request.

**Alternatives:** (A) Explicit JSON fields `expected_review_state` and `expected_review_version`. (B) An `If-Match`/ETag carrying both state and version. (C) Version-only or last-write-wins semantics without an expected-state condition.

**Recommended choice:** Choose A for the initial C3 contract: require both expected state and non-negative expected version; return the authoritative new state/version; reject stale state or version with the single approved conflict response. Keep ETag support as a future compatible option only if the contract owner wants it. Do not use last-write-wins.

**Rationale:** The current SQLite transaction and idempotency helper can compare explicit inputs deterministically; including both values in the request hash makes CAS and replay intent auditable.

**Affected paths:** New D3 request/response schemas under `shared/contracts/term1/schemas/` and D3 service under `backend/app/term1_c3/`; `backend/app/term1/models.py`, `backend/app/term1/assessments.py`, `backend/app/term1/tx.py`, `backend/app/term1/idempotency.py`, `backend/app/term1/errors.py`, `backend/app/term1/triggers.py`; selected C3 migration under `backend/migrations/versions/`; `backend/app/term1/openapi.py`; concurrency tests under `tests/backend/c3/`.

**Future acceptance tests:** Correct expected pair succeeds once and increments exactly once; stale state or version returns the approved conflict with no review/audit/notification partial writes; two independent connections racing the same version have one winner; replay of the exact same key/request returns the original response after authorization; changed request under the same key conflicts.

### CE-C3-R1-03 — Additive C3 migration preserving accepted C2 rows and unrelated triggers

**Status / question:** Open. SQLite CHECK constraints and pointer/update guards pin review state/version. The new schema must preserve every accepted C2 assessment and all unrelated security guards while allowing only the ratified review transition.

**Alternatives:** (A) Edit accepted migrations 07/08 or loosen their guards in place. (B) Add one forward C3 revision that performs an explicitly reviewed SQLite batch/table rebuild or equivalent data-preserving operation, changes only the necessary review-state constraint/guard, and recreates all other constraints/indexes/triggers exactly. (C) Store review state in a new parallel table and leave the C0 authoritative `assessment.review_state` unchanged.

**Recommended choice:** B. Use one additive revision after the finalized A1/C3 migration-order decision. Copy all existing assessment rows losslessly (`NOT_REVIEWED`, version `0`), preserve keys/FKs/indexes and every unrelated C1/C2 security trigger, and replace only the exact review-state/version prohibitions approved by CE. A populated C3 downgrade must refuse destructive loss; an empty disposable downgrade must restore the exact accepted C2 trigger/schema definitions. Never edit 07/08 or weaken SAFE_SCOPE inference-result denial.

**Rationale:** SQLite cannot safely alter the existing CHECK/pointer logic as if it were a native unconstrained column; a reviewed forward migration preserves immutable accepted history and avoids changing the accepted baseline.

**Affected paths:** One new file under `backend/migrations/versions/` (candidate `backend/migrations/versions/20261129_09_c3_clinical_workflow.py` only if selected ordering permits); `backend/app/term1/models.py`, `backend/app/term1/triggers.py`, `backend/app/storage/database.py`, `backend/migrations/env.py`; `tests/backend/c1/test_c1_migrations.py`, `tests/backend/c2_core/test_c2_schema.py`, and new tests under `tests/backend/c3/`. Migrations `20261128_07` and `20261128_08` are protected and must not be edited.

**Future acceptance tests:** Upgrade a populated accepted revision-08 DB and compare all old row values/counts/FKs; assert only the explicitly approved review guard differs while unrelated trigger SQL is unchanged; test direct SQL against append-only, assignment, pointer, SAFE_SCOPE and unrelated security triggers; `PRAGMA foreign_key_check` and integrity check clean; exactly one Alembic head; `alembic check`/ORM parity; empty selected-C3-revision downgrade/re-upgrade restores the exact selected predecessor definitions; populated C3 downgrade refuses loss.

### CE-C3-R1-04 — Order C3 migration against future A1 activation/persistence DDL

**Status / question:** Open. PR #150 at reviewed head `a43c063bc8cbc48cc053dcd403a66e632ead5e61` currently contains no `backend/migrations/**` path. A later A1 activation/persistence change may still add schema or alter assessment/result pointers; C3 cannot reserve a conflicting revision or assume this future path.

**Alternatives:** (A) C3 is the next revision after 08 (`09`), and a later A1 migration descends from C3. (B) Any required A1 activation/persistence migration descends from 08 first, and the C3 migration descends from that A1 revision. (C) Separate A1 and C3 Alembic heads/branches and reconcile later.

**Recommended choice:** Reject C. Before authoring either migration, have the A1 owner state whether A1 needs persistent DDL and have one migration integrator publish a single linear graph. If A1 persistence changes the authoritative assessment/result schema or triggers, sequence that A1 revision first and make C3 its descendant; if A1 needs no DDL, C3 may be the next revision after 08. Thus `20261129_09` is provisional, not reserved. No C3 migration is created now.

**Rationale:** One linear Alembic head makes upgrades, rollback policy and exact-head evidence reproducible; the A1 status is still incomplete, while A3 is unauthorized, so the future durable boundary cannot be assumed from the current PR path list.

**Affected paths:** Future A1-owned migration/model paths if approved; the single C3 migration under `backend/migrations/versions/`; `backend/migrations/env.py`; `backend/app/term1/models.py`; `backend/app/storage/database.py`; revision-pinning migration tests. Do not edit 07/08 or create parallel heads.

**Future acceptance tests:** Assert the selected `08 → [A1 revision if required] → C3 revision` graph has one head; upgrade from accepted 08 through the exact selected order; run each stage's migration tests and all C1/C2 regressions; verify no duplicate revision IDs, second head, schema drift, data loss or unauthorized change to inference-result denial.

### CE-C3-R1-05 — DOC9 optional note: persist it or explicitly amend the contract

**Status / question:** Open. The current DOC9 proposal accepts `note` up to 500 characters, while the proposed acknowledgement table has no note column. Silently dropping a supplied note is not acceptable.

**Alternatives:** (A) Explicitly amend/version the DOC9 request contract to remove `note`; strict schema rejects it. (B) Persist the note in a new immutable field with defined character/encoding bounds, privacy/retention, response projection and metadata-only audit rules. (C) Store it as unstructured event/audit metadata.

**Recommended choice:** A, preserving DOC9 as acknowledge-only and avoiding clinical narrative in an acknowledgement record. If the product owner requires the note, select B with a reviewed migration and explicit data-handling policy; reject C because event/audit metadata is not a substitute for a declared durable field. No existing C2/C3 contract document is silently edited by CP01-R1.

**Rationale:** The acknowledgement table and action are intentionally minimal; undocumented persistence or silent loss would make replay, audit and retention semantics ambiguous.

**Affected paths:** The DOC9 section of `docs/term1/TERM1_C2_API_AND_OCR_CONTRACT_SPEC_20261127.md` (only via a separate approved amendment), new/versioned DOC9 request schema under `shared/contracts/term1/schemas/`, `backend/app/term1_c2_documents/api.py`, `backend/app/term1_c2_documents/service.py`, selected C3 migration under `backend/migrations/versions/` if B is chosen, and DOC9 tests under `tests/backend/c3/`.

**Future acceptance tests:** Under A, missing/empty note follows the amended schema and any supplied `note` is rejected (never ignored); >500 characters is rejected before writes. Under B, note round-trips exactly within the bound, survives restart, cannot be updated/deleted, is excluded from audit/logs, and has tested retention/access control. Both paths verify idempotent replay does not create a second acknowledgement.

### CE-C3-R1-06 — Make DOC9 acknowledgement and extraction-event behavior atomic

**Status / question:** Open for implementation-level ratification. The current design calls for binding to non-null `assessment_document.binding_id`, writing an acknowledgement and appending `DOCTOR_ACKNOWLEDGED`; the exact all-or-nothing boundary and manual-binding representation must be explicit.

**Alternatives:** (A) Acknowledgement and event are separate commits or one is best-effort. (B) A single transaction writes the acknowledgement, immutable extraction event, metadata-only audit and durable idempotency record. (C) Acknowledgement only, with no extraction event, requiring an explicit contract amendment.

**Recommended choice:** B, reusing `BEGIN IMMEDIATE`. Resolve the exact immutable binding first; write the acknowledgement against that `binding_id`; append one `DOCTOR_ACKNOWLEDGED` event using the bound extraction ID/version pair, or both NULL for a manual binding; commit audit/idempotency in the same transaction. Never mutate the document, extraction or binding, and never characterize the event as clinical verification. Preserve existing extraction-event immutability.

**Rationale:** The event type is already in the accepted C2 enum but is C3-only/not emitted; the acknowledgement table's non-null binding key prevents SQLite NULL uniqueness bypasses. Atomicity prevents an event without an acknowledgement or an acknowledgement without its required event.

**Affected paths:** `backend/app/term1_c2_documents/api.py`, `backend/app/term1_c2_documents/service.py`, `backend/app/term1_c2_documents/models.py`, `backend/app/term1_c2_documents/constants.py`, new C3 acknowledgement model/migration, `backend/app/term1/tx.py`, `backend/app/term1/idempotency.py`, `backend/app/term1/audit.py`, and DOC9 transaction/event tests. Do not change accepted migration 08 or OCR behavior.

**Future acceptance tests:** Successful OCR-linked and manual (NULL extraction pair) acknowledgements create exactly one matching durable acknowledgement and event; mismatch/unbound/revoked/duplicate requests create neither; injected failure after either insert rolls back both plus audit/idempotency; direct update/delete of acknowledgement/event is denied; restart preserves both; response and event do not claim clinical verification.

### CE-C3-R1-07 — Combine durable idempotency with concurrent review CAS

**Status / question:** Open. Define same-key replay, changed-payload conflict, different-key concurrent writes and append-only review uniqueness as one contract.

**Alternatives:** (A) Durable idempotency only, without database/state CAS. (B) CAS/unique constraints only, without request replay identity. (C) Reuse the existing actor-bound durable idempotency helper together with CAS, transaction locking and database uniqueness.

**Recommended choice:** C. Reuse existing idempotency; do not create a second subsystem. Scope keys to actor, operation and target; fingerprint the canonical request including expected state/version; reauthorize on replay; perform review row, state/version CAS, audit and required notification effects in the approved transaction. Different keys racing one expected version yield one winner only.

**Rationale:** Idempotency answers retry identity; CAS answers competing state transitions. Neither alone provides both correctness properties.

**Affected paths:** `backend/app/term1/idempotency.py` and `backend/app/term1/tx.py` (extend only if explicitly assigned), new C3 service/models under `backend/app/term1_c3/`, selected C3 migration under `backend/migrations/versions/`, `backend/app/term1/audit.py`, `backend/app/term1/openapi.py`, error catalogues and concurrency tests under `tests/backend/c3/`.

**Future acceptance tests:** Same actor/key/operation/target/request replays the original response after live authorization; same key with changed payload/operation/target conflicts; two connections with distinct keys and identical expected state/version produce one append-only review/version increment and one conflict with no duplicate notification; forced rollback leaves no partial review/audit/idempotency effect; repeated concurrency run preserves one winner.

### CE-C3-R1-08 — Reauthorize live assignment and consent on reads, writes and replay

**Status / question:** Open. Freeze an operation-by-operation policy for active assignment, current consent, session/account status, historical access and replay; current C2 text explicitly requires DOC9 replay to check active consent and assignment.

**Alternatives:** (A) Require current consent for every doctor read/write/replay. (B) Require a live exact active assignment for every patient-bound doctor operation and current consent only for operations whose approved contract requires it. (C) Permit historical grants or cached authorization on reads/replays after revocation.

**Recommended choice:** B, with a written D1–D4/M/H/DOC8/DOC9 authorization matrix. Every request and replay checks active actor/session and the exact active assignment; DOC9 replay also rechecks both current consent and assignment as specified by the C2 cross-cutting contract. Do not broaden C2 patient-write consent rules to every doctor read without approval. For any operation whose consent rule is unresolved, fail closed until CE records the rule; do not use cached positive authorization or historical assignment by default.

**Rationale:** This preserves assignment revocation and non-enumerating object access without silently inventing a global consent rule for reads.

**Affected paths:** `backend/app/term1/c2_authz.py`, `backend/app/term1/assessments.py`, `backend/app/term1/idempotency.py` replay hook, new C3 authorization/service modules under `backend/app/term1_c3/`, `backend/app/term1_c2_documents/service.py` for DOC8/DOC9 only, and endpoint-specific tests under `tests/backend/c1/`, `tests/backend/c2/` and `tests/backend/c3/`. Do not weaken accepted C1/C2 policies.

**Future acceptance tests:** Wrong/revoked assignment is denied without object enumeration; revoke assignment/consent between first request and replay and verify operation-specific reauthorization; DOC9 replay after consent or assignment revocation is denied with no cached payload/effect; operations explicitly not consent-gated remain covered by their approved matrix; all failures create zero writes.

### CE-C3-R1-09 — Exact ownership and conflict boundary with Arena 1 / PR #150

**Status / question:** Open for future implementation ownership; current PR #150 path set is source-verified at head `a43c063bc8cbc48cc053dcd403a66e632ead5e61` (open draft, base `070aff…`, 57 paths, updated 2026-12-01T02:48:13Z). It currently has no migration path and no direct path overlap with the proposed new C3 package, C3 contracts/tests, or the listed shared integration seams. This is not a future merge guarantee.

**Alternatives:** (A) Let A1 and C3 implementers edit shared seams concurrently. (B) Keep the exact current A1 change set with Arena 1; assign disjoint C3-only paths after authorization; one named integrator serializes any shared integration file after rechecking exact heads. (C) Do not begin C3 code until A1 is integrated and its shared surface is stable.

**Recommended choice:** B now; require C before any future shared-seam edits. Arena 1 remains sole owner of its current PR #150 changes. C3 ownership stays as the §8 proposal; no simultaneous edits to `main.py`, core `term1` files, OpenAPI/schema inventory, DB verifier, Alembic environment, or head-pinning tests. Refresh PR #150's head and complete changed-file inventory at the start of any implementation checkpoint.

**Rationale:** Current path disjointness enables planning but not safe concurrent changes to registration, model, migration or test seams. A single integration owner prevents conflicting ownership and accidental weakening of A1/C1/C2 gates.

**Affected paths:** Exact current Arena 1 / PR #150 path set at the reviewed head (all remain Arena 1-owned):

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
term1_ai_worker/__init__.py
term1_ai_worker/captured_bundle.py
term1_ai_worker/empirical_compatibility.py
term1_ai_worker/independent_checks.py
term1_ai_worker/lime_wire.py
term1_ai_worker/manifest_evidence.py
term1_ai_worker/scientific_wire.py
term1_ai_worker/staged_integrity.py
term1_ai_worker/synthetic_verification.py
term1_ai_worker/verified_bytes.py
term1_ai_worker/verify_local_bundle.py
term1_ai_worker/windows_bundle_capture.py
term1_ai_worker/windows_custody.py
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
tests/experiments/test_term1_empirical_compatibility.py
tests/experiments/test_term1_independent_checks.py
tests/experiments/test_term1_lime_wire_policy.py
tests/experiments/test_term1_manifest_evidence.py
tests/experiments/test_term1_staged_integrity.py
tests/experiments/test_term1_verified_byte_loader.py
tests/experiments/test_term1_verified_bytes.py
tests/experiments/test_term1_windows_bundle_capture.py
tests/experiments/test_term1_windows_custody.py
```

**Future acceptance tests:** At implementation start, re-fetch PR #150 metadata and all file paths and compare its exact head with this snapshot; ownership review confirms no Arena 1 path is changed without its owner; only one integrator owns each shared seam; verify proposed C3 files do not change A1/C1/C2 contracts or tests outside the approved list; run A1 and C1/C2 regression suites on the final combined SHA.

### CE-C3-R1-10 — Freeze follow-up, notifications, errors and OpenAPI composition

**Status / question:** Open. D4 body/prescription schema, notification `DELIVERED` source and M3 expected-version input, error/status mapping, pagination/path names and C3 operation/schema inventory are not fully reconciled. C0 specifies notification version-CAS; the current M3 outline is `{}` and M2 is read-only.

**Alternatives:** (A) Infer payloads and state changes from shorthand matrix rows. (B) Freeze strict, versioned D4/M1–M3 schemas and error catalogue, specify whether `DELIVERED` is generated only by a legitimate in-app C3 event, and require explicit CAS input for M3; keep GET side-effect-free. (C) Let GET transition `PENDING` to `DELIVERED` or add an unapproved external outbox/channel.

**Recommended choice:** B. No GET side effects, external push/email/SMS, or implicit version changes. Specify the exact delivery source, expected version (request field or approved ETag), D4 bounds, idempotency, response redaction, error codes/statuses and operation inventory before implementation. Preserve the no-score-before-B gate in patient projections.

**Rationale:** Strict contracts and a read-only list prevent unreviewed state changes, disclosure and duplicate notifications; reusing current OpenAPI allowlists keeps served contract and route inventory aligned.

**Affected paths:** New C3 schema/path modules under `shared/contracts/term1/`, `backend/app/term1/openapi.py`, `backend/app/term1/errors.py`, `backend/app/term1/constants.py`, new C3 service modules under `backend/app/term1_c3/`, and operation/schema/negative/concurrency tests under `tests/backend/c3/`. Existing C1/C2 contract files stay unchanged unless an explicit versioned amendment is approved.

**Future acceptance tests:** Strict schema rejects unknown/oversized D4/M3 fields; GET leaves notification rows/version unchanged; only an approved event creates a valid in-app notification; M3 stale version returns the approved conflict and cannot move `READ` backward; wrong-recipient IDs do not enumerate; error catalogue, OpenAPI allowlist, route inventory and served schemas match exactly; patient responses reveal no score before B.

### CE-C3-R1-11 — A3/B dependency and permitted C3 positive tests

**Status / question:** Open. `A1=INCOMPLETE`, `A2=NOT_RUN`, `A3=NOT_AUTHORIZED`, `B=NOT_AUTHORIZED`. C0 requires a genuine successful current result before positive D3/D4 review/follow-up behavior; C0 treats B as the patient-score projection gate, while PR #151's draft delivery sequence places B before C3.

**Alternatives:** (A) Require A3 and B before any C3 implementation or acceptance. (B) Permit separately authorized non-inference C3 work while those gates remain closed; require a genuine authorized A3 result for positive D3/D4 acceptance, and require B before any patient-visible score only. (C) Use fixtures, direct SQL, mocks or an offline result to demonstrate positive review/follow-up despite closed gates.

**Recommended choice:** B as the conservative reading of the C0 clinical boundary, but require CE/owner to ratify the ordering conflict with PR #151 before any implementation grant. Keep the exact statuses unchanged; option C is prohibited. If CE determines B is a hard sequencing prerequisite, record that explicitly and hold all C3 work accordingly.

**Rationale:** Separating workflow implementation from positive inference evidence preserves non-inference C3 surfaces without faking the review path, and honors B's stated score-projection role without overriding the competing delivery-plan sequence.

**Affected paths:** `docs/term1/TERM1_STAGE_EXECUTION_PLAN.md`, `docs/term1/TERM1_C0_ARCHITECTURE_AND_CONTRACTS.md`, C3 schemas/services/tests, `backend/app/term1/assessments.py`, patient response projections, and future C4 evidence documents/tests. No such path is changed by this readiness packet.

**Future acceptance tests:** With A3 closed, create no inference-result row and verify D2/D3/D4 remain unavailable or fail closed without mutation; never use a fixture/direct SQL/mock as a successful result. After a separately authorized A3 and genuine result, run the positive D3/D4 tests on the exact authorized path. While B is closed, assert patient response projections reveal no score or research diagnostics; only after a separately recorded B decision may the approved score projection be tested.

### CE-C3-R1-12 — C4 start gate and evidence prerequisites

**Status / question:** `C4=NOT_STARTED`; open only as a future stage-order decision. No C4 rehearsal or acceptance is part of CP01-R1.

**Alternatives:** (A) Start C4 before C3 acceptance and label gaps. (B) Run a blocked/unavailable rehearsal only, with no acceptance claim. (C) Start C4 only after accepted C1–C3, exact-SHA freeze, A/B decisions and all required verification evidence.

**Recommended choice:** C for C4 start/acceptance; keep C4 not started now. Any separately authorized documentation rehearsal before that must be explicitly scoped as non-acceptance and show every unavailable path honestly. C4 requires synthetic E2E, migration/restart/security regressions, exact-head hosted CI, owner-native Windows results, setup instructions, and a complete evidence/blocker ledger.

**Rationale:** A happy-path demonstration with missing stage evidence could be mistaken for acceptance or clinical validation; the status must not advance by presentation alone.

**Affected paths:** Future C4 stage plan/scenario/evidence documents and C4 verification tests only after its gate; no C4 files or code are changed in CP01-R1. Keep C5/GUI paths out of scope until accepted C4 and a separate grant.

**Future acceptance tests:** All required C1–C3 and A/B decisions are recorded at exact SHAs; synthetic end-to-end journey exercises all authorized paths and labels blocked paths; migration/restart/security and C1/C2 regressions pass; hosted checks and native Windows evidence match the frozen SHA; no clinical or production-readiness claim is inferred.

### CE-C3-R1-13 — Keep implementation authorization separate from readiness publication

**Status / question:** C3 remains `READINESS_ONLY`; an implementation grant is intentionally not issued by this checkpoint.

**Alternatives:** (A) Infer C3 implementation authority from this packet's publication. (B) Issue a separate exact-scope grant now. (C) Wait for independent Central Engineering review and dispositions of the contract, migration, A1 ordering and ownership decisions, then issue a separate exact-base/scope grant if approved.

**Recommended choice:** C. Stop after publication for independent CE review. No code, contracts, migrations, tests, gate changes, new branch, PR or merge are authorized by CP01-R1.

**Rationale:** Readiness documentation records options and recommended choices; it does not silently resolve them or substitute for explicit implementation authority.

**Affected paths:** This readiness Markdown only for CP01-R1. Future grant must name exact branch/base, permitted paths, owner(s), A1 integration boundary, gates and acceptance evidence before any other path changes.

**Acceptance checks for this checkpoint:** `git status`/commit inventory contains only this Markdown document; content/link/whitespace/privacy checks pass; published commit is on the assigned branch and descends directly from the accepted baseline; no runtime test or migration is run. These are publication checks, not C3 acceptance tests.

## 13. Recommended next checkpoint

**CP01-R1 ends at publication. Stop for independent Central Engineering review of this packet and its decision register.** No implementation work is authorized while that review is pending.

The next checkpoint should record, in the Central Engineering decision log, an explicit disposition for each `CE-C3-R1-*` item: approved choice or requested revision, accountable contract/migration/integration owner, and any required exact-base C3 grant. It should also confirm the A1/C3 migration sequence and preserve the status snapshot in §1. C2 baseline acceptance is already confirmed; do not reopen it as a proxy for A1/A2/A3/B or C3 authorization.

If the register is returned for edits, make only a separately authorized documentation revision. Any future implementation grant must be a distinct decision naming the exact branch/base, authorized scope and paths, owners, A1 conflict boundary, gate status and acceptance evidence. Do not infer a grant from packet approval, commit or push.

## 14. Review provenance and limits

### Local controlling sources reviewed

- `TERM1_STAGE_EXECUTION_PLAN.md`, `TERM1_STAGE_PROGRESS.md`, `TERM1_C0_ARCHITECTURE_AND_CONTRACTS.md`, `TERM1_API_INTEGRATION_MATRIX.md`, `TERM1_DECISION_REGISTER.md`.
- `TERM1_C2_API_AND_OCR_CONTRACT_SPEC_20261127.md`, `TERM1_C2_SCHEMA_AND_MIGRATION_SPEC_20261127.md`, `TERM1_C2_AUTHORIZATION_TOKENS_AND_LOCAL_EVIDENCE_20261127.md`, `TERM1_C2_IMPLEMENTATION_DEPENDENCY_MAP.md`, `TERM1_C2_SHARED_INTERFACE_RECONCILIATION_20261128.md`, `TERM1_C2_FINAL_INTEGRATION_DESIGN_AND_READINESS_20261127.md`.
- Current code paths directly inspected include `backend/app/main.py`, Term 1 C2 API/authz/assessment/models/constants/triggers/OpenAPI/transaction/idempotency/audit code, `backend/app/storage/database.py`, `backend/migrations/env.py`, C2 document API/service/models, C2 migrations, shared C2 contracts and current C1/C2 schema/migration tests.
- Repository `AGENTS.md` and `docs/DECISIONS.md` were checked for governance context; Term 1-specific stage/decision records and the direct user instruction govern this readiness checkpoint.

### Evidence classification and limits

- **Source-verified:** active branch/HEAD/tree/merge-base/worktree inventory; raw baseline commit parents and tree; target remote ref absence before publication; current PR #150 metadata and complete 57-path inventory at its exact head; current C3-relevant routes, migration/test inventory, review-state constraints and reusable transaction/idempotency/audit/authz/document-binding behavior.
- **Central Engineering-confirmed:** the accepted C2 readiness baseline is exactly `070aff26aaadf58757c10b2902f655d8feae26b7`; the four readiness defects in the CP01-R1 instruction are recorded as confirmed facts, not a grant to change C2.
- **Status supplied for this checkpoint:** `A1=INCOMPLETE`, `A2=NOT_RUN`, `A3=NOT_AUTHORIZED`, `B=NOT_AUTHORIZED`, `C3=READINESS_ONLY`, `C4=NOT_STARTED`, `C5=NOT_STARTED`.
- **Design-only:** C0/C2 C3 endpoint/state/schema requirements and the historical reference package. They are planning inputs, not implemented or accepted C3 behavior. The choices in §12 are recommendations pending independent disposition, not silent resolutions.
- **Owner-reported:** PR comments' test/platform summaries. This review did not rerun the C2 or A1 suites, owner Windows tests, raster OCR or restricted-account checks.
- **Search boundary:** targeted source review covered current backend/API/migration/test paths relevant to C3 and PR #150's changed-path inventory. It is not a claim that every repository file or every line of the 128-file C2 PR or 57-file A1 PR was semantically re-audited.
- **Actions not taken:** no backend/runtime, database migration, API contract, AI/OCR, existing test, authorization/security policy, client or production-configuration changes; no tests or migration commands; no PR or merge action; no clinical deployment or production-readiness claim. The only committed/pushed change for CP01-R1 is this readiness Markdown.

---

**Packet conclusion:** C3 remains **READINESS_ONLY — NOT AUTHORIZED TO IMPLEMENT OR ACCEPT**. Central Engineering has confirmed the C2 baseline; A1/A2/A3/B remain at the statuses in §1. The immediate next checkpoint is independent CE review and disposition of the §12 decision register. No C3 code, contract, migration or test work may begin without a separate exact-scope owner grant.

**Repository references:** [C0 architecture](TERM1_C0_ARCHITECTURE_AND_CONTRACTS.md) · [API matrix](TERM1_API_INTEGRATION_MATRIX.md) · [C2 API/OCR contract](TERM1_C2_API_AND_OCR_CONTRACT_SPEC_20261127.md) · [C2 schema/migration spec](TERM1_C2_SCHEMA_AND_MIGRATION_SPEC_20261127.md) · [shared-interface reconciliation](TERM1_C2_SHARED_INTERFACE_RECONCILIATION_20261128.md) · [decision register](TERM1_DECISION_REGISTER.md) · [stage execution plan](TERM1_STAGE_EXECUTION_PLAN.md)
