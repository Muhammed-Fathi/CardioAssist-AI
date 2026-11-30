# P4 — React / Flutter Integration Handoff

**Handoff planning only. No frontend implementation is included or authorized here.** Existing `frontend/clinician-web/README.md` and `frontend/patient-mobile/README.md` describe placeholders; React is a slide proposal and Flutter is pending team confirmation/access assessment.

## Shared client boundary

- Treat the backend's canonical `/v1` specification and modular shared contracts as the sole API source. Do not implement routes from old slide diagrams or proposed master-plan lists without verifying they exist in the current contract.
- Use relative `/v1/...` requests for browser development through the configured same-origin proxy; do not hard-code `localhost` in browser code. Owner-configured CORS is not implied.
- Use `Authorization: Bearer <session>` as specified by C0. Browser clients must follow the accepted storage/security design; Flutter must use platform secure storage. Tokens are secrets: never log, persist in analytics, include in URL/query strings, or put in idempotency records.
- Preserve backend response envelopes, status codes, `Cache-Control: no-store`, role projection, generic/non-disclosing errors, server pagination, and idempotency-key behavior. Client-side checks do not replace server authorization.
- Present unavailable inference distinctly from a score. Never synthesize or cache a fabricated score, infer a result from a failure, or label mock output as real AI. Patient-facing research output is blocked until separate B authorization and contract conditions are met.

## Suggested screen-to-operation mapping (confirm against accepted API at implementation time)

| Client task | Contract basis | UI requirements |
|---|---|---|
| Login/session/logout | `paths-auth.yaml`; C0 auth contract | Explicit expired/revoked session state; clear local secret on logout; no token echo. |
| Patient enrollment/profile/consent | `paths-enrollment.yaml`, `paths-patient.yaml`, C2 `c2-paths-assessment.yaml` | Generic invitation failure; consent status; profile validation from schema; preserve assignment selection if multiple active links. |
| Assessment create/detail/list | C2 assessment paths and schemas | Show status-only projection unless exact authorization allows more; distinguish unavailable/abstained/error; display provenance/limitations only as the contract permits. |
| Doctor work queue/review | C3 is planned, not currently implemented in candidate | Do not stub an endpoint. Wait for accepted route/schema/state transitions; show stale conflict and refresh workflow. |
| Follow-up/inbox/read | C3 is planned, not currently implemented in candidate | Do not infer notification routes; support server-defined unread/read transitions and durable fetch. |
| Document upload/OCR, if retained | C2 `c2-paths-documents.yaml` and C2 docs | Synthetic fixture only, patient-confirmed values required; OCR draft is not clinician-confirmed evidence or automatically valid model input. |

## Accessibility and error behavior

Provide loading, empty, retryable network failure, unauthorized, consent-required, validation, conflict/stale-version, unavailable-inference, and server-error states. Preserve keyboard/screen-reader navigation, labels/units from the frozen schema, and non-color-only status cues. Do not expose private diagnostics or present a prediction as diagnosis, triage, treatment, or clinician action.

## Handoff packet required before coding

1. Exact accepted backend SHA and canonical OpenAPI artifact/digest.
2. Confirmed operation allowlist with request/response schema refs, roles, error codes, idempotency and pagination semantics.
3. Owner-confirmed framework/repository/team access, supported target platforms, build instructions and version policy.
4. Token storage and logout/session-expiry design reviewed for each platform.
5. Synthetic-only fixtures and demo account provisioning procedure; no credentials committed.
6. Accessibility review plan, API contract tests, client tests, and parity checklist.
7. Product owner and independent security/reviewer approval.

This checkpoint does not choose React/Flutter architecture, introduce client contracts, or authorize a client repository or feature implementation.
