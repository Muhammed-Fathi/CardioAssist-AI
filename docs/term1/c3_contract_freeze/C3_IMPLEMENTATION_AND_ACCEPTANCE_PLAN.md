# C3 Implementation and Acceptance Plan

**Checkpoint:** CP02 — plan only; runtime work not authorized<br>
**Status:** `C3=READINESS_ONLY`; plan is conditional, not a work order<br>
**Accepted readiness HEAD:** `409f1401065aba19e1ed5f0a6aa6731f472d9937`<br>
**C2 baseline:** `070aff26aaadf58757c10b2902f655d8feae26b7`<br>
**Current A1 path-reference head:** `cfc4a0b1c74a8aaf98187e6617879cb2d230dfba` (63 paths; refresh before any grant)

## 1. Non-authorization statement and status lock

This plan describes a possible later implementation only. CP02 authorizes no source change, migration, test implementation/execution, API publication, inference activation, data handling, or deployment. Readiness acceptance is not implementation authorization. Any future implementation needs a separate Central Engineering grant that names the exact scope, owners, base commit, A1 inventory, migration parent, evidence and rollback limits.

Preserve throughout this CP02 work:

```text
A1=INCOMPLETE
A2=NOT_RUN
A3=NOT_AUTHORIZED
B=NOT_AUTHORIZED
C3=READINESS_ONLY
C4=NOT_STARTED
C5=NOT_STARTED
```

Current delivery order remains `C2 → A1 → A2 → A3 → B → C3 → C4 → C5`. A recommendation for separately authorized disjoint non-inference work does not amend this order or grant implementation. C4 may start only after accepted C3; C5 only after accepted C4.

## 2. Preconditions before implementation can be considered

All items below require affirmative, recorded owner decisions; silence or readiness approval is not consent.

1. **Contract freeze:** approve all D1–D4, M1–M3, H2–H3 and DOC8–DOC9 details in `C3_CONTRACT_FREEZE_CANDIDATE.md`, plus the `IN_REVIEW`/`CHANGED` compatibility amendment to GET/list response schemas before first release.
2. **C0 compatibility:** explicitly preserve S1 status-only creation and React/Flutter read/write compatibility; document any additive pre-release schema change and cross-client rollout. Do not add runtime aliases `IN_REVIEW` or `CHANGED`.
3. **Sequence and inference:** decide whether to retain the existing sequence or approve a written order amendment for disjoint non-inference work. D3/D4 positive behavior remains blocked on A3 and genuine authorized current result; patient-visible research score remains blocked on B. No fabricated result or mock presented as native evidence.
4. **A1 boundary:** refresh active A1 branch ref, HEAD/tree and complete C2-baseline path comparison; confirm A1 status and exact persistence/publication boundary; confirm the 63-path set below is still current or replace it. Arena 1 continues owning A1 paths.
5. **Migration lineage:** one migration owner confirms single Alembic head, exact A1 parent (or no A1 DDL), result pointer/trigger semantics and one migration slot. Keep revisions 01–08 immutable; never reinstate SAFE_SCOPE's result-insert denial at a reviewed A1 successor.
6. **Data proof:** migration owner verifies pre-upgrade backup, populated A1/C2 fixtures, complete FK/trigger/ORM inventory, SQLite rebuild/recovery and downgrade refusal using the exact deployed SQLite/Alembic versions. No production migration until separately authorized.
7. **Shared ownership:** name one C3 API owner, one DOC8/DOC9 boundary owner, one shared integration owner and one migration owner. No competing edits to `main.py`, auth, idempotency, errors, audit, models, triggers, migrations, OpenAPI or verifier.
8. **Authorization policy:** ratify per-operation role, assignment, consent, replay and patient-self access in `C3_AUTHORIZATION_AND_DEPENDENCY_MATRIX.md`. Do not require unrelated active doctor assignment for patient-owned reads. Do not introduce historical assignment grants; explicitly reconcile the active-only C3 proposal with C0 §7.4 before implementation.
9. **DOC9 note:** recommend owner approval to remove the optional DOC9 note before first implementation; DOC9 remains acknowledge-only and rejects the undeclared note after amendment. Preserve exact `binding_id`, actor and event semantics.
10. **Notification semantics:** ratify local-only synchronous in-app `PENDING→DELIVERED` definition, three allowed transitions, version CAS, terminal READ and no GET side effects/background/external delivery.
11. **Evidence:** specify owner-native runtime/test environment and who accepts its evidence. C0-isolated test doubles are limited to expressly allowed tests; they do not count as A3, Windows custody, owner-native acceptance or genuine results.
12. **Status/sequence prerequisites:** A1 and A2/A3/B status must be reconciled to the controlling stage plan before C3 implementation begins. C4/C5 remain gated as above.
13. **Exact grant:** after prerequisites are resolved, issue a separate C3 implementation grant with pinned base/HEAD, refreshed A1 inventory, exact owned files, tests, environment, migration parent, rollback boundary and reviewers.

## 3. Proposed implementation checkpoints (each needs its own go/no-go)

| Checkpoint | Scope after grant | Required review gate |
|---|---|---|
| CP02 | Documentation candidate only: five new contract/schema/authorization/implementation/decision files | Independent review; no runtime authorization |
| CP03 | Contract amendment and shared interface freeze only, if expressly authorized | Owner approves exact error/state/schema compat and React/Flutter behavior; no runtime enablement |
| CP04 | Models, schema design-to-code mapping and one migration, if expressly authorized | A1 persistence parent, no 01–08 edits, populated-data/FK/trigger/ORM proof; migration owner signoff |
| CP05 | Pure non-inference reads and patient inbox/read state, only if sequence amended and separately granted | Per-operation auth, redaction, pagination, non-enumeration, CAS and endpoint allowlist tests |
| CP06 | DOC8/DOC9 boundary integration, only if separately granted | Exact bind/hash verification, acknowledge-only/event atomicity, null/manual-binding and replay checks |
| CP07 | D3/D4 integration, only after genuine A3 authorization and fresh inference result contract | Positive result is owner-native; assignment/consent, review CAS, one follow-up, patient notification, no research scores before B |
| CP08 | Full acceptance, migration rehearsal and evidence | All positive/negative/concurrency/preservation criteria below; independent reviewers; no C4/C5 side effects |

Checkpoint labels are planning identifiers only; they do not imply dates, authorization, automatic progression or pass status.

## 4. Contract-to-test acceptance matrix (future; not run)

### 4.1 Positive and projection checks

- D1 lists only current active assignments belonging to caller; deterministic pagination/order; no score or unauthorized PII.
- D2 includes only assessments eligible under the ratified genuine-result/current-generation predicate, scoped to the exact assignment; in SAFE_SCOPE, an empty result is valid. S1 remains status-only and unchanged.
- D3 with active assigned doctor, valid active consent, pending genuine current result and expected pair creates exactly one immutable review, advances state/version once, writes only approved metadata audit and returns exact approved projection.
- D4 for permitted accepted/reassessment review creates one bounded doctor-authored follow-up and one patient notification atomically; no AI-generated clinical advice.
- M1/M2 list caller-owned messages/notifications only, redacted, deterministic and side-effect-free. M3 transitions owned notification to READ once, increments version once and sets `read_at` once.
- H2 shows only patient's own redacted timeline, including retained records after assignment revocation; H3 shows only exact active doctor-assignment history.
- DOC8 returns bound bytes only after stored digest and bind-time digest verify; no partial response before verification.
- DOC9 creates one immutable acknowledgement plus exact correlated `DOCTOR_ACKNOWLEDGED` event, metadata-only audit and durable replay record in one transaction; manual binding has both extraction IDs NULL and non-null binding ID.
- React and Flutter clients parse the ratified states, error shapes, pagination, idempotent replay and conflict semantics; backward compatibility is exercised against the declared app versions.

### 4.2 Negative, authorization and privacy checks

- Wrong/missing role, inactive account/session, admin clinical access, another patient's notification/history and wrong doctor assignment receive the contract's forbidden/non-enumerating response without object disclosure.
- Revoked assignment or consent blocks applicable doctor writes and live idempotency replay; replay never bypasses current authorization. Ordinary wrong-owner/unassigned object lookup stays non-enumerating `404`; matching replay follows the inherited C2 reauthorization denial (`403 consent_required` / `409 assignment_already_revoked`) without returning the stored body.
- Patient-owned H2/M1/M2/M3 continue to work without unrelated active assignment; patient data remains unavailable to another account.
- D2/D3/D4 reject wrong assignment, stale/missing result, non-current generation/snapshot, unavailable/abstained/error state and review-state mismatch; never synthesize/repair a result.
- D3 stale expected pair returns exactly `409 review_conflict`; illegal transition returns exactly `409 review_transition_conflict`; both produce zero partial writes.
- D4 rejects rejected review, second follow-up, non-doctor/AI author, out-of-bound note/demo schema, undeclared clinical instructions and missing current result.
- DOC8 rejects unbound, mismatched assignment, missing, changed or digest-invalid content without disclosing bytes.
- DOC9 rejects optional note after the proposed pre-release amendment; rejects event/binding/actor mismatch, duplicate binding and altered extraction pair; no OCR, confirmation, upload or extraction side effect.
- M3 rejects stale expected version with the controlling `409 version_conflict`, other-recipient ID, illegal transition and attempts to leave READ; repeated READ is idempotent.
- No response, audit/log, notification, error detail, or React/Flutter projection leaks score, probability, log-odds, rationale, OCR content, artifact path/digest, or private inference fields before the corresponding gate.

### 4.3 Concurrency, idempotency and atomicity

- Two connections submit D3 using identical and competing keys/expected pairs: one CAS success at most, one conflict; exactly one review and one allowed notification; no partial audit or durable idempotency entry on conflict.
- Two connections submit D4 for the same review: at most one message and one notification; second path is a documented duplicate/conflict; transaction rollback preserves no partial rows.
- Two connections acknowledge the same binding with different event IDs/keys: uniqueness permits one acknowledgement/event pair only. Injected failures between event, acknowledgement, audit and idempotency writes roll back the complete unit.
- M3 stale and matching-version concurrent reads are deterministic; one version increment, stable timestamp and documented idempotent repeated READ.
- Exact same idempotent request returns the stored public response only after live reauthorization; changed fingerprint, actor, operation or target conflicts; expired 24-hour entry follows the existing helper contract.
- Race assignment revocation/consent change against writes and replay; transaction serialization and live checks deny stale authority without leaking an object.

### 4.4 Migration, schema and preservation

- One Alembic head and exact selected parent; migration cannot run unless expected revision is current; no edits to revisions 01–08.
- Upgrade representative populated revision-08 data and the selected A1 successor separately; compare canonical hashes/row counts, all FK targets, indexes, checks and preserved trigger SQL.
- Verify revision-08 `SAFE_SCOPE` still rejects result insertion; verify the independently authorized A1 successor has its own publication behavior; verify C3 does not change either baseline except approved review constraints/triggers/new tables.
- Existing assessments remain `NOT_REVIEWED`/0; all prior patient/profile/snapshot/assignment/consent/attempt/result/document/extraction/audit/idempotency rows remain present and byte-equivalent where values are serialized.
- SQLite rebuild succeeds with FK enforcement and cyclic/self-referential dependents, fails closed on altered schema or digest mismatch, and survives injected interruption with predecessor intact.
- `Database.verify_schema()` checks exact ORM/DDL/trigger/head parity and remains read-only; corrupt/missing trigger, extra head, FK/integrity problem or metadata mismatch fails startup without repair.
- Downgrade with no C3 rows restores exact selected predecessor; downgrade with any C3 data or changed review state refuses before deletion; downgrade never crosses selected A1 parent.

### 4.5 Preservation and scope-lock tests

- CP01 accepted readiness packet stays byte-for-byte unchanged.
- Current A1 inventory is freshly fetched and none of its paths appear in the implementation diff; shared-file exceptions require explicit owner-granted exact scope.
- C0/C2 S1 creation behavior, existing error codes, consent/assignment checks, DOC binding immutability, audit/idempotency helpers and A1 activation/publication semantics remain unchanged outside the approved delta.
- No new background worker, external messaging integration, AI/OCR behavior, clinical advice, score exposure, test result persistence or readiness status change.
- C4/C5 directories/routes/jobs/tests remain untouched; C4 cannot begin until C3 accepted, and C5 until C4 accepted.

## 5. Evidence and completion rules

Every future run records exact commit/base, branch, Python/SQLite/Alembic versions, command, environment, test counts/failures, schema parent/head, database fixture source and output hashes. Redact credentials and private artifacts. Separate unit doubles, synthetic bundles, owner-native A3, owner-hosted integration, and production-like evidence; do not promote one category to another.

C3 implementation acceptance requires all contracted positive and negative cases, deterministic concurrency outcome, populated-data migration/rollback proof, reviewer signoff, refreshed A1 ownership comparison and a clean exact-scope diff. Failed/blocked evidence leaves the relevant stage incomplete; it does not alter A1/A2/A3/B/C3/C4/C5 status automatically.

## 6. Out of scope

- Any implementation, API publication, migration file/ID, schema/ORM edit or migration execution in CP02.
- Changes to A1-owned paths, OCR workers, inference activation, clinical model policy, test fixtures used as production output, security policy or accepted CP01 packet.
- External messaging or background delivery infrastructure; patient-visible research scores before B; clinical advice/prescriptions.
- Starting C4/C5 or changing any readiness/status/gate by implication.

## 7. Source references

- [Accepted CP01-R1 readiness packet](../TERM1_C3_DOCTOR_WORKFLOW_READINESS_PACKET_20261201.md)
- [Central Engineering C3 contract candidate](C3_CONTRACT_FREEZE_CANDIDATE.md)
- [Schema and transaction design](C3_SCHEMA_AND_TRANSACTION_DESIGN.md)
- [Authorization and dependency matrix](C3_AUTHORIZATION_AND_DEPENDENCY_MATRIX.md)
- [Decision disposition register](C3_DECISION_DISPOSITION_REGISTER.md)
- [C0 architecture/contracts](../TERM1_C0_ARCHITECTURE_AND_CONTRACTS.md)
- [C2 schema/migration specification](../TERM1_C2_SCHEMA_AND_MIGRATION_SPEC_20261127.md)
- [Stage execution plan](../TERM1_STAGE_EXECUTION_PLAN.md)

No tests or migration operations were run for this plan.
