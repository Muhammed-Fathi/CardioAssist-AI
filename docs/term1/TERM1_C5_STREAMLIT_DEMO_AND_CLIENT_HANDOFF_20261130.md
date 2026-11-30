# Term 1 delivery addendum — C5 interactive Streamlit demonstration

Date: 2026-11-30 (Africa/Cairo)
Status: OWNER DIRECTION RECORDED IN CHAT — PLANNED, NOT IMPLEMENTED.
Accepted prototype baseline: `070aff26aaadf58757c10b2902f655d8feae26b7` (PR #149, C2 SAFE_SCOPE).
This addendum records the owner's requested delivery responsibility clarification and post-C4 demonstration. It is not an authorization token or an implementation/merge approval.

## Delivery responsibility

Our team delivers the reviewed FastAPI backend, existing AI research reuse and isolated AI/OCR workers, database and migrations, API/OpenAPI contracts, role/authorization behavior, sanitized examples, local setup and run instructions, tests, and integration handoff. React web and Flutter mobile production clients are the receiving frontend/application team's responsibility. Do not implement those clients in this workstream.

The existing accelerated delivery readiness reference at research branch `arena/31c38381-cardioassist-ai`, pinned commit `213445dcc73507cc8703f2a4a6f074b4e3544039`, remains a planning input. Its React/Flutter handoff is a contract and documentation deliverable, not an instruction to implement the clients.

## C5 — Interactive System Demonstration

Add a small local Streamlit GUI after accepted C4, as a demonstration and integration-validation client, independent of the external frontend team's progress. The GUI must exercise the actual accepted system, not a parallel mock application.

- Use the same frozen public backend APIs, authentication, roles, consent/assignment checks, idempotency and lifecycle as the real clients.
- Demonstrate distinct synthetic patient and doctor accounts, invitation/registration/login and consent, health profile, manual intake, approved fabricated report upload, genuine OCR draft review/correction/confirmation, assessment submission, authorized real Cleveland inference and calibrated educational research output, genuine grouped LinearSHAP and quality-checked or explicitly withheld LIME, doctor review of results and authorized original reports, acknowledgement, follow-up, notifications and history. Include both manual and OCR-confirmed routes only when authorized.
- Show persisted status and history after refresh/restart, and useful explicit unavailable, rejected, forbidden or withheld states. A research evidence view may display only accepted aggregate metrics and limitations, clearly distinct from per-assessment outputs.
- Use separate client dependencies (e.g., pinned Streamlit and an HTTP client; plotting library if needed), local-only execution and a documented launch sequence. No paid APIs, subscription or cloud deployment required.
- The GUI must never load private models, access signing keys, read/write the database directly, call internal AI/OCR IPC endpoints, bypass authentication, invent scores/explanations, expose hidden threshold flags, or duplicate business logic. No shared cached authenticated responses or cross-role session leakage. No credentials, private artifacts or real patient data in source, logs or CI.
- Keep the educational notice and projection restrictions enforced by the backend. Show genuine AI outputs only under A3 and applicable B authorization; do not express individual risk, diagnosis, triage or treatment advice.

## Sequence and completion evidence

Preserve C0/C1/C2 SAFE_SCOPE acceptance and current A1 -> independent A2 -> A3 -> B -> C3 -> C4 ordering. C5 is a later explicit owner-approved implementation checkpoint on the accepted C4 baseline. Do not start C5 now, delay A1/C3/C4 for GUI work, or silently waive any existing stage gate.

C5 acceptance requires a bounded independent review, exact-head tests with synthetic demo accounts, an end-to-end demonstration through actual APIs (both authorized intake paths), auth and role-denial checks, honest unavailable/withheld states, restart/persistence verification, no new backend/AI dependency leakage, and a reproducible local README/runbook. Test failures must remain visible; do not hardcode a green demo. If a required route or gate is missing, report the blocker rather than invent a substitute. No production or clinical readiness claim.

The existing Term 1 delivery amendment, C2 authorization and acceptance documents and approved later stage contracts take precedence. This addendum expands the final demo deliverable only and clarifies ownership; it neither modifies research scope nor activates any AI gate.
