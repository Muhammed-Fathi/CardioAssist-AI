# C3 Decision Disposition Register

**Checkpoint:** CP02 — Central Engineering design-freeze candidate<br>
**Status:** `PROPOSED — INDEPENDENT OWNER DISPOSITION REQUIRED; NO IMPLEMENTATION AUTHORIZED`<br>
**Accepted readiness HEAD:** `409f1401065aba19e1ed5f0a6aa6731f472d9937`<br>
**C2 accepted baseline:** `070aff26aaadf58757c10b2902f655d8feae26b7`<br>
**Current A1 reference:** `arena/86a17d3f-cardioassist-ai` at `cfc4a0b1c74a8aaf98187e6617879cb2d230dfba`, tree `51322b15c4f9a092246c2425ec83fb8249baaeb8` (63 paths; refresh before any future grant)

## 1. Decision posture

This register carries forward all thirteen items `CE-C3-R1-01` through `CE-C3-R1-13` from the accepted CP01-R1 readiness packet and records a CP02 **recommended disposition** for each. These are design recommendations, not evidence that Central Engineering or a contract owner has ratified them. Each item remains **OPEN FOR OWNER DISPOSITION** unless its row explicitly identifies a baseline fact; no CP02 text changes a controlling contract, schema, migration, policy, stage gate, or authorization.

| Interpretation | Meaning |
|---|---|
| **Verified baseline fact** | Existing accepted source or exact remote snapshot; it is not a new decision or implementation grant. |
| **CP02 recommendation** | Proposed design to accept, revise, or reject through independent owner review. |
| **Owner decision pending** | Named decision still required before any affected implementation. No owner is assigned by this register. |
| **Separate implementation grant** | Required after design decisions; must name exact base, scope, owners, ownership boundary, migration parent, evidence, and reviewers. Readiness acceptance, publication, commit, or push cannot substitute for it. |

## 2. Thirteen Central Engineering dispositions

### CE-C3-R1-01 — Review-state vocabulary and response-schema compatibility

**Verified baseline:** The accepted C2 DB starts assessments at `NOT_REVIEWED` / version `0`; the current GET/list response schemas also contain legacy `IN_REVIEW` and `CHANGED`; C0's controlling C3 vocabulary is exactly `NOT_REVIEWED`, `ACCEPTED`, `REJECTED`, `REASSESSMENT_REQUESTED`.

**CP02 recommendation:** Before any release of a response that can carry the four-state vocabulary, make a documented, owner-approved pre-release amendment to the affected response schemas and compatibility note. The amendment must identify affected React and Flutter client versions, parsing/fallback behavior, rollout order, and backward-compatibility expectations. Preserve S1 assessment-creation semantics and response: creation remains status-only and starts `NOT_REVIEWED`/0. Do not add `IN_REVIEW`/`CHANGED` as runtime aliases or canonical states; do not silently change an accepted served schema.

**Owner decision pending:** Contract owner approves exact amendment/versioning and React/Flutter compatibility statement; API owner identifies affected projections. Existing schema files remain unchanged until separately authorized.

### CE-C3-R1-02 — Review expected state/version and conflict semantics

**CP02 recommendation:** D3 requires both `expected_review_state` and `expected_review_version` in its request. Canonical request validation and idempotency fingerprint include both. Under `BEGIN IMMEDIATE`, one SQL compare-and-set checks the persisted state and version, performs the legal transition, and increments the version exactly once. `409 review_conflict` means the expected state/version is stale or the CAS loses; `409 review_transition_conflict` means the requested decision/eligibility is not a legal transition. Keep these errors distinct. A replay returns the stored response only after live reauthorization.

**Owner decision pending:** Ratify exact request/response schemas, transition eligibility, error catalogue/status mapping and rowcount conflict behavior. Do not use last-write-wins or conflate the two conflict codes.

### CE-C3-R1-03 — Additive, data-preserving C3 schema migration

**CP02 recommendation:** If later authorized, create one forward C3 revision; never edit Alembic revisions 01–08. Preserve all accepted assessment rows, keys, FKs, indexes, unrelated C1/C2/A1 triggers, audit/replay data, and the initial `NOT_REVIEWED`/0 state. Replace only the explicitly approved review-state/version checks and update guard. Prove SQLite rebuild order and populated-data preservation before implementation. A populated C3 downgrade refuses destructive loss; an empty disposable downgrade restores the exact selected predecessor's schema/trigger definitions. `Database.verify_schema()` remains read-only and must verify ORM/DDL/trigger parity.

**Owner decision pending:** Migration owner approves exact affected tables/checks/triggers, SQLite rebuild method, backup/recovery procedure, schema-verifier delta, and downgrade stop conditions after the A1 parent is known. No migration file is assigned or authored in CP02.

### CE-C3-R1-04 — A1/C3 migration ordering and result-publication boundary

**Verified baseline:** Revision 08 is the accepted `SAFE_SCOPE` checkpoint; its result-insert denial is not the contract for a future separately authorized A1 persistence successor. The current A1 path snapshot is 63 paths and has no migration path at that snapshot, but this does not predict future A1 persistence work.

**CP02 recommendation:** Maintain one linear Alembic history. Before assigning any C3 revision ID or `down_revision`, coordinate with the A1 owner and single migration owner to freeze the durable activation/publication persistence boundary. Prefer A1 persistence first and C3 as its descendant if both affect assessment/result constraints or triggers. If A1 needs no DDL, the owner may confirm C3 as the next descendant of 08. Never create parallel heads or edit 01–08. At revision 08 preserve SAFE_SCOPE's result denial; at an authorized A1 successor preserve that successor's reviewed publication semantics and do not reimpose the 08 result-insert prohibition if it conflicts with the A1 contract.

**Owner decision pending:** A1 owner confirms whether persistence DDL exists; migration owner records the single exact parent/revision graph. `20261129_09_c3_clinical_workflow` is not reserved.

### CE-C3-R1-05 — DOC9 optional note

**CP02 recommendation:** Obtain owner approval for a documented pre-implementation amendment that removes the optional DOC9 `note` field. Keep DOC9 strictly acknowledge-only; after the amendment, strict validation rejects an undeclared note rather than discarding or persisting it implicitly. Do not put narrative in an audit/event payload. If the owner instead requires a note, stop and approve a versioned durable-field, privacy, retention, projection and migration design before any implementation.

**Owner decision pending:** DOC9 contract owner approves removal/amendment or returns a separately scoped persisted-note design. CP02 does not edit the existing DOC9 contract.

### CE-C3-R1-06 — DOC9 acknowledgement/event atomicity and identity

**CP02 recommendation:** One `BEGIN IMMEDIATE` transaction creates the immutable acknowledgement, one correlated immutable `DOCTOR_ACKNOWLEDGED` extraction event, metadata-only audit and durable idempotency record. Preserve non-null `binding_id` identity and uniqueness; bind the actor, assessment, assignment, document, event and extraction pair to the exact immutable binding. Manual bindings may have both extraction fields `NULL`; acknowledgement `binding_id` remains non-null. A unique binding key prevents duplicates even when extraction is null. Failure at any step rolls the whole unit back. DOC9 never mutates the binding or represents clinical verification.

**Owner decision pending:** Document owner and migration owner ratify event correlation fields/guards, uniqueness keys, response/replay shape and exact active-assignment/consent checks. No existing migration 08 or OCR behavior is changed.

### CE-C3-R1-07 — Durable idempotency, transaction locking and concurrent CAS

**CP02 recommendation:** Reuse the existing durable, actor/operation/target-bound idempotency helper; pair it with `BEGIN IMMEDIATE`, atomic review CAS, and database uniqueness for review, follow-up, acknowledgement and notification identities. Idempotency handles retries; CAS/uniqueness handles competing requests. Canonical fingerprints include expected state/version. Every replay checks current actor/session/account and the applicable current assignment/consent before returning a saved body. For a matching replay, preserve the inherited C2 reauthorization denial (`403 consent_required` or `409 assignment_already_revoked`) and never return the cached private body when authorization fails; ordinary unknown/wrong-owner/unassigned lookup remains non-enumerating `404`. No parallel idempotency subsystem or cached authorization is introduced.

**Owner decision pending:** Integration owner confirms existing helper extension points, TTL/identity scope and atomic write boundary. Error/result for duplicate different-key requests is frozen per operation. Replay after revocation returns no stored private payload.

### CE-C3-R1-08 — Per-operation authorization and reauthorization

**CP02 recommendation:** Approve an explicit D1–D4/M1–M3/H2–H3/DOC8–DOC9 authorization matrix. Retain authenticated actor/session/account and role checks; doctor operations stay bound to the exact active assignment and applicable consent checks; no historical assignment grants. Recheck live authorization on idempotent replay. Distinguish doctor assignment-scoped operations from patient-owned history and inbox: H2/M1/M2/M3 use the caller's own patient/recipient identity and do not require an unrelated active assignment. Preserve ordinary non-enumerating wrong-owner behavior (`404`); a matching replay follows the inherited C2 denial (`403 consent_required` or `409 assignment_already_revoked`) before any stored response. Do not broaden or weaken C1/C2 policy without an explicit owner amendment.

**Owner decision pending:** Security/contract owner ratifies each operation's active-assignment and consent rule, including D3/D4 writes and H3 historic reads; confirms the replay-only error mapping against ordinary `404` rules; and explicitly reconciles the active-only C3 recommendation with C0 §7.4's optional historical-grant alternative. Until then, no implementation assumes a new global consent policy or enables historical grants; existing controlling checks remain in force.

### CE-C3-R1-09 — Arena 1 ownership and shared integration boundary

**Verified source snapshot:** At this CP02 checkpoint, the active A1 reference is `arena/86a17d3f-cardioassist-ai` at `cfc4a0b1c74a8aaf98187e6617879cb2d230dfba` (tree `51322b15c4f9a092246c2425ec83fb8249baaeb8`), compared with accepted C2 baseline `070aff26aaadf58757c10b2902f655d8feae26b7`: 25 commits ahead, 0 behind, **63 changed paths**. The complete 63-path list is in [the authorization and dependency matrix](C3_AUTHORIZATION_AND_DEPENDENCY_MATRIX.md). This supersedes PR #150's historical 57-path list for current ownership; it does not constitute a semantic re-audit or future merge guarantee.

**CP02 recommendation:** Arena 1 retains sole ownership of all 63 paths and any new paths in its refreshed active comparison. Before any future C3 grant, re-fetch A1 HEAD/tree and complete path inventory. Assign one named shared integration owner and one migration owner; serialize any authorized shared-seam edits. No simultaneous edits to shared API/auth/idempotency/audit/model/trigger/OpenAPI/verifier/migration/test seams.

**Owner decision pending:** Central Engineering confirms the refreshed owner set and names the integrator/migration owner in the exact-scope grant. No A1 path is modified by CP02.

### CE-C3-R1-10 — Follow-up, notification, errors and served contract

**CP02 recommendation:** Freeze strict D4 educational follow-up and demo-prescription schemas, exact error/status mapping and OpenAPI inventory before implementation. Only one doctor-authored follow-up is permitted per review; no AI-generated clinical advice. Notification transitions are only `PENDING→DELIVERED`, `PENDING→READ`, and `DELIVERED→READ`; `READ` is terminal. Every transition uses version CAS; repeated READ is idempotent, and stale version returns the controlling `version_conflict`. GET remains side-effect-free. Define `DELIVERED` as deterministic local in-app availability only; no external messaging or unapproved background infrastructure. A bounded educational note and constrained demo-prescription object must exclude medication/dosage/treatment instructions and other clinical advice. Follow-up notifications use one message-linked source; system notices require `message_id=NULL`, a closed `system_*` type and a unique deterministic `system_event_key` derived from event type, recipient and source.

**Owner decision pending:** Ratify D4 field names/limits, demo item schema, notification type/system-event identity, local delivery semantics, M3 expected-version input shape, idempotency behavior, response projection and error catalogue. Do not add background recovery, push/email/SMS or external outbox by implication.

### CE-C3-R1-11 — A1/A2/A3/B dependencies and positive evidence

**CP02 recommendation:** Separate non-inference C3 surfaces from (a) inference-dependent D3/D4 review/follow-up and (b) B-gated patient-visible research output. Recommend only separately authorized, disjoint non-inference work as potentially separable; this does **not** change delivery order and does **not** grant implementation. Keep the existing sequence `C2 → A1 → A2 → A3 → B → C3 → C4 → C5` until the relevant owner explicitly approves a written amendment. A3 is required for genuine authorized inference-dependent review/follow-up. B remains required before patient-visible research scores. Never fabricate runtime results or present test doubles as owner-native acceptance evidence; C0 allows isolated doubles only where expressly permitted.

**Owner decision pending:** Central Engineering resolves any ordering amendment only in writing and separately grants any work. Stage owners confirm exact A3 result/persistence/positive-test gate and B projection boundary. All status values remain unchanged.

### CE-C3-R1-12 — C4/C5 downstream gates

**CP02 recommendation:** Keep `C4=NOT_STARTED`; C4 may begin only after accepted C3 and its controlling evidence/gates. Keep `C5=NOT_STARTED`; C5 may begin only after accepted C4 and its own separate authorization. Acceptance of this readiness packet or C3 design candidate advances neither stage. Preserve any additional stage-plan prerequisites, exact-head evidence and independent review requirements.

**Owner decision pending:** Stage owner confirms the exact evidence checklist when C4 is considered. No C4/C5 rehearsal, implementation, acceptance or path changes occur in CP02.

### CE-C3-R1-13 — Readiness is separate from implementation authorization

**Verified status:** C3 remains `READINESS_ONLY`; CP01-R1 acceptance is publication of a readiness packet, not an implementation grant.

**CP02 recommendation:** Stop for independent Central Engineering review after publishing this five-document design candidate. Only after all applicable decisions and blockers are resolved may CE issue a distinct implementation grant naming exact branch/base SHA, authorized file scope, accountable owners, refreshed A1 inventory, sequence/gates, migration parent, acceptance evidence and reviewers. No implementation may be inferred from comments, publication, commit, push, or acceptance of the candidate.

**Owner decision pending:** Independent CE accepts, returns, or amends each recommendation; names accountable owners; separately decides whether and when to grant implementation. CP02 requests no PR or merge and changes no runtime status.

## 3. Remaining owner decisions before any implementation grant

The following checklist consolidates prerequisites; it does not create new requirements beyond the dispositions above.

- [ ] Ratify the documented four-state pre-release response-schema amendment and React/Flutter compatibility/rollout; preserve S1 status-only creation; no `IN_REVIEW`/`CHANGED` aliases.
- [ ] Freeze D3 expected state/version, exact transition, atomic CAS and distinct `409 review_conflict` / `409 review_transition_conflict` behavior.
- [ ] Name migration owner; freeze A1 persistence boundary and single Alembic parent; approve the exact SQLite rebuild/trigger/ORM/verifier and safe downgrade/refusal design. Never edit 01–08.
- [ ] Approve DOC9 note removal before implementation (or separately authorize a durable alternative); ratify event correlation, non-null binding identity, uniqueness, manual NULL-pair handling and one-transaction audit/idempotency boundary.
- [ ] Ratify live actor/session/account, assignment, applicable consent, non-enumeration and replay rules per operation; preserve patient-owned self-history/inbox without unrelated assignment.
- [ ] Name one shared integration owner; refresh the complete A1 path inventory; confirm Arena 1 ownership before granting any overlapping/shared seam.
- [ ] Freeze D4 bounded educational and demo-prescription schemas; notification lifecycle/local delivery, M3 expected version, error catalogue and OpenAPI inventory.
- [ ] Resolve sequence amendment, if any, in writing without changing current order by implication; confirm A3 genuine-result and B patient-visible research-score gates.
- [ ] Preserve `A1=INCOMPLETE`, `A2=NOT_RUN`, `A3=NOT_AUTHORIZED`, `B=NOT_AUTHORIZED`, `C3=READINESS_ONLY`, `C4=NOT_STARTED`, `C5=NOT_STARTED` until separately accepted owner evidence changes a status.
- [ ] Issue a separate exact-scope implementation grant only after the above and independent review. Grant must specify base SHA, owners, files, tests/evidence, migration parent, rollback boundary, A1 conflict boundary and reviewer(s).

## 4. References

- [CP01-R1 accepted readiness packet and source CE-C3-R1 register](../TERM1_C3_DOCTOR_WORKFLOW_READINESS_PACKET_20261201.md)
- [C3 contract-freeze candidate](C3_CONTRACT_FREEZE_CANDIDATE.md)
- [C3 schema and transaction design](C3_SCHEMA_AND_TRANSACTION_DESIGN.md)
- [C3 authorization and dependency matrix, including complete A1 inventory](C3_AUTHORIZATION_AND_DEPENDENCY_MATRIX.md)
- [C3 implementation and acceptance plan](C3_IMPLEMENTATION_AND_ACCEPTANCE_PLAN.md)
- [C0 architecture and contracts](../TERM1_C0_ARCHITECTURE_AND_CONTRACTS.md)
- [C2 schema and migration specification](../TERM1_C2_SCHEMA_AND_MIGRATION_SPEC_20261127.md)
- [Term 1 API integration matrix](../TERM1_API_INTEGRATION_MATRIX.md)
- [Term 1 stage execution plan](../TERM1_STAGE_EXECUTION_PLAN.md)

**No runtime, migration, API-contract, test, AI/OCR, client, security-policy or accepted-packet changes are authorized. No tests or migrations were run in CP02.**
