# P2 — C3 Review, Follow-up, and Notification Readiness

**Status: not implemented / not accepted.** This is an implementation readiness map only. The current C2 candidate contains C2 migrations `20261128_07` and `20261128_08`; the C3 migration `20261129_09` and C3 routes are specified in planning documents but are not present in the candidate source tree inspected at `edc410cd…`.

## Reuse and proposed C3 scope

Reuse existing authenticated `Term1Handler`/actor model, role and active-assignment authorization, audit helpers, transaction wrapper, idempotency implementation, assessment/snapshot/result projection, error envelope, canonical shared-contract composition, model definitions, and migration integrity checks. Discover exact source at the accepted base before coding; do not create a parallel auth, audit, notification, or persistence subsystem.

The controlling plans divide responsibilities as follows:

- **Doctor review queue and read:** enumerate only assessments bound to the doctor's active assignment; preserve assessment ownership and `404` non-disclosure for unrelated/revoked assignments. Return the currently authorized doctor projection, not a frontend-defined substitute.
- **Review action:** append-only review record and one authoritative `assessment.review_state`, changed with expected-state/version compare-and-swap. Allowed states and transitions are those frozen in current C0/C2 specs. A retry with the same actor/operation/target/idempotency tuple returns the original redacted public response; races and illegal transitions fail with the specified conflict errors.
- **Follow-up:** clinician-authored educational note and demo prescription/message only, subject to the exact current review eligibility and assignment rules. AI is never the author or prescriber. Keep message creation and notification/outbox creation atomic and idempotent; do not enable treatment advice or medication scheduling.
- **Patient inbox:** durable notifications with server-assigned public IDs and defined event identity; explicit unread/read lifecycle, actor ownership, idempotent repeat-read, no backward transition, and durable list/read projection. Reuse the existing notification contract if present; do not invent routes.
- **History:** preserve existing assessment and review lineage; restarts cannot erase committed reviews, messages or inbox items. No unauthorized cross-assignment access.

The baseline architecture additionally identifies `assessment_review`, `follow_up_message`, and `notification_record` as planned entities. C2 specs identify C3 migration `20261129_09` and keep `DOC8`, `DOC9`, and `document_acknowledgement` in that stage. These are source-of-truth requirements to reconcile, not permission to implement them here.

## Readiness gaps / prerequisites

1. Rebind to the latest accepted delivery base and prove the C2 prerequisite is merged/accepted; candidate commit `edc410cd…` has no reported check runs and is not C2 SAFE_SCOPE acceptance evidence.
2. Resolve the precise C2 status and C2→C3 boundary from the current branch/PR/review records; do not assume #149 is accepted. Its observed state is OPEN/DRAFT at a different head.
3. Re-read migration specs, API/OCR contracts, `TERM1_API_INTEGRATION_MATRIX.md`, C0 state machine, existing `idempotency.py`, `audit.py`, `tx.py`, `models.py`, authz helpers, error catalog, and tests. Record discrepancies before coding; no proposed contract supersedes the canonical contract.
4. Freeze one migration plan and endpoint matrix including request/response schema, roles, object-level access, state transition, idempotency, status codes, pagination, and no-store/redaction requirements. Preserve C1/legacy migrations and populated-database downgrade guards.
5. Define race, transaction rollback, duplicate request, replay-after-revocation, restart durability, IDOR, suspended-user, cross-doctor, rejection/no-follow-up, and read-state probes from the controlling acceptance matrix.
6. Obtain explicit stage authorization and independent review before runtime/contract/migration edits. Owner-local Windows and exact-head hosted CI evidence remain required by project policy; neither is supplied here.

## C3 exit evidence (future, not asserted)

- Approved exact base and accepted C2 dependency; reviewed additive migration and canonical contract diff.
- Tests demonstrate append-only review history, CAS concurrency, legal transition enforcement, correct assignment binding, idempotent follow-up, atomic notification/outbox, durable unread/read state, and no duplicated or unauthorized data.
- Negative security checks return the prescribed non-disclosing errors and leave no partial write.
- Upgrade/restart and legacy preservation checks pass on the exact candidate; owner-local Windows evidence is recorded honestly.
- Independent reviewer/owner approval is explicit. Until all applicable gates pass, status remains **NOT_STARTED/BLOCKED**, not complete.

## Out of scope

No C3 code, DDL, route, contract, frontend work, or modification to PR #149/#141. No email/SMS/cloud push, realtime chat, medication schedules, automated treatment recommendations, clinical risk alert, or patient-facing real score.
