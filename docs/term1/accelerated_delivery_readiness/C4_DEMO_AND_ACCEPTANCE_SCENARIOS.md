# P3 — C4 Demo and Acceptance Scenarios

**Planning scenarios only; not executed.** A successful scripted walkthrough is not scientific validation, C2 acceptance, clinical readiness, or deployment permission.

## Demo environment rules

- Use only synthetic/fabricated records and project-approved fixtures. No real patient data, private dataset, protected model artifact, or inferred clinical claim.
- Start from a clean, exact accepted candidate; disclose SHA, platform, commands, test results, unresolved checks, and every unavailable gate. Do not claim a Windows result from Linux.
- Keep `MOCK_SYNTHETIC` behavior and research-only paths clearly labeled. The mock is not evidence of real-AI integration. There is no fabricated-score fallback if an authorized adapter is absent.
- Do not expose a patient score unless separately authorized by B and its exact contract projection; a blocked inference must visibly remain unavailable/status-only.

## Scenarios and expected outcomes

| ID | Scenario | Expected observable result | Current status |
|---|---|---|---|
| D0 | Baseline/preflight | Display exact commit, migration head, contract version, environment, gate states and known failures before demo. | Required, not run here. |
| D1 | Patient synthetic intake | Authenticated patient may read own profile (including after consent withdrawal as specified by H1a); profile mutation and assessment submission require active consent, and assessment submission also requires an active assignment. The snapshot is immutable and source-specific; invalid/missing fields reject. | C2 candidate exists; SAFE_SCOPE acceptance unconfirmed. |
| D2 | Inference unavailable | With no separately approved/verified/activated worker, assessment reaches the documented unavailable state, has zero result rows, and shows no fabricated score. | Expected fail-closed behavior; not executed by this checkpoint. |
| D3 | Authorized inference (conditional) | Only after A1/A2/A3 and relevant gates are independently recorded, approved synthetic input produces a provenance-bound real computation; patient view is still hidden unless B applies. | BLOCKED pending independent gates; do not stage a real run now. |
| D4 | Doctor review (future C3) | Only assigned active doctor sees queue/detail; a legal review appends history and updates the versioned state once. Competing/stale review fails without partial writes. | Not implemented/accepted. |
| D5 | Follow-up and inbox (future C3) | Eligible doctor-authored educational note/demo prescription and notification persist atomically; patient sees own item, read transition persists after restart. AI never authors/prescribes. | Not implemented/accepted. |
| D6 | Permission/IDOR negatives | Wrong role, wrong patient, unrelated/revoked assignment, suspended user, replay after permission withdrawal and stale identifiers fail non-disclosing; no leaked identifiers or partial writes. | Required future evidence; not run here. |
| D7 | Restart and migration | Upgrade only through declared migrations, restart, then verify approved history and notifications persist; confirm legacy tables/routes/behavior remain. | Required future evidence; not run here. |
| D8 | Frontend handoff smoke (future) | React/Flutter use the same frozen API, bearer auth and synthetic fixtures; no local mock silently substitutes for backend outcome; error/empty/loading states are explicit. | UI repos are placeholders; no implementation. |

## Acceptance checklist for a future C4 review

- [ ] C1/C2/C3 prerequisite decisions and stage statuses independently verified at exact SHA.
- [ ] Canonical OpenAPI/contract checks and migration upgrade/restart evidence recorded.
- [ ] Full synthetic path exercised only for capabilities actually accepted; every blocked path is labeled honestly.
- [ ] Role/assignment isolation, consent revocation, idempotency, audit secrecy, inference failure, stale-result suppression, rollback and durable notification probes pass.
- [ ] Existing legacy monitoring and prediction behavior is preserved; no unapproved surface was added.
- [ ] Exact-hosted checks and native Windows verification are recorded with command, SHA, result, environment and reviewer.
- [ ] React/Flutter handoff names exact operation/schema and error behavior; no undocumented API is assumed.
- [ ] Independent reviewer and owner acceptance recorded; no clinical-readiness, model validation, or deployment claim inferred.

## Stop / fail criteria

Stop if a score appears while the serving/display gate is absent; if mock output is labeled real; if an unavailable/failed request falls back to a score; if a snapshot is not source/panel bound; if unauthorized actors can read or mutate records; if a review/follow-up/notification transaction can partially commit; or if the team cannot identify the exact accepted base. Record BLOCKED/NOT_RUN rather than repairing scope during the demo.
