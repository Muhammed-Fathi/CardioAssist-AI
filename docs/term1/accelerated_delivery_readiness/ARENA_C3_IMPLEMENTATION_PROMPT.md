# Prepared Arena Prompt — C3 Review, Follow-up, and Notifications

> **Preparation artifact only. Not authorization to execute.** Rebind this prompt to the latest accepted base SHA before use. Do not code while the C2 SAFE_SCOPE prerequisite is unconfirmed.

## Exact prerequisites (all required)

1. Correctly mapped isolated Arena branch and latest accepted delivery base verified by exact SHA, branch identity, clean status and ancestry; no branch switching/reset workaround.
2. C2 SAFE_SCOPE, including required Windows/hosted evidence, independently accepted and merged into the base to which the work is explicitly authorized.
3. Owner authorization for this exact C3 slice plus independent reviewer approval of scope/readiness. Resolve any C3 schema/API conflicts in the controlling documents first.
4. Re-read branch-specific `AGENTS.md`, decision register, stage plan, C0 architecture/state machine, C2 design/API/schema specs, canonical OpenAPI, current code, tests and C1 closure evidence.
5. Confirm the authorized C3 boundary: additive migration/contract/source/tests only as expressly approved; verify `20261129_09` and `DOC8`/`DOC9`/acknowledgement placement against the accepted current spec. Never infer a route from this prompt.

## Work only after authorization

- Reuse existing Term 1 auth/actor, active-assignment authz, `Term1Handler`, audit, idempotency, transaction, model and response/error helpers. Do not add parallel account, audit, outbox, or notification architecture.
- Implement only frozen canonical operations and state rules. Review history is append-only with authoritative versioned state/CAS; follow-up remains doctor-authored and only eligible under accepted rules; notifications are durable, idempotent and transactionally tied to their source event.
- Preserve role/assignment isolation, generic non-disclosing behavior, no-store headers, replay scoping, consent rules, migration downgrade guards, legacy monitoring/prediction behavior, and restart durability.
- No AI-authored care, prescriptions, clinical advice, realtime chat, push/email/SMS, medication scheduling, new risk alerts, or frontend work unless separately scoped and authorized.
- Treat every error/race/replay as a no-partial-write case. Do not loosen the established C2 or C1 acceptance gates to meet schedule.

## Required future verification

Test assigned/unassigned/revoked/suspended actors; legal/illegal transitions; stale version and concurrent CAS; append-only history; duplicate idempotency and replay after revocation; follow-up eligibility/rejection; atomic message+notification rollback; IDOR non-disclosure; inbox ownership/read idempotence; restart durability; migration upgrade/downgrade guard; canonical contract and legacy invariance. Record exact SHA/commands/results and required hosted/native Windows checks. Obtain independent review and owner acceptance before claiming stage completion.

**This prompt grants no C3 implementation approval, migration/contract authorization, C2 acceptance, merge permission, or clinical status.**
