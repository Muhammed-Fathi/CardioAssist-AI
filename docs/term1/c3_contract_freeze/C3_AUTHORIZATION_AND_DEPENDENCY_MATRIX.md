# C3 Authorization and Dependency Matrix

**Checkpoint:** CP02 — documentation-only candidate<br>
**Status:** `C3=READINESS_ONLY`; no runtime authorization<br>
**Accepted readiness HEAD:** `409f1401065aba19e1ed5f0a6aa6731f472d9937`<br>
**C2 baseline:** `070aff26aaadf58757c10b2902f655d8feae26b7`<br>
**A1 branch snapshot:** `arena/86a17d3f-cardioassist-ai` at `cfc4a0b1c74a8aaf98187e6617879cb2d230dfba`, tree `51322b15c4f9a092246c2425ec83fb8249baaeb8`

This matrix records a source-verified A1 path snapshot and proposed per-operation authorization/dependency rules. The snapshot is not a semantic audit and can become stale. Re-fetch the current A1 branch HEAD and full path comparison before every future implementation grant. No A1-owned path may be edited by Arena 2.

## 1. Gate and sequencing snapshot

```text
C2_BASELINE=ACCEPTED@070aff26aaadf58757c10b2902f655d8feae26b7
A1=INCOMPLETE
A2=NOT_RUN
A3=NOT_AUTHORIZED
B=NOT_AUTHORIZED
C3=READINESS_ONLY
C4=NOT_STARTED
C5=NOT_STARTED
```

The candidate preserves the current documented delivery sequence:

```text
C2 accepted → A1 → A2 → A3 → B → C3 → C4 → C5
```

The recommendation to separately authorize disjoint non-inference C3 surfaces is **not** a sequence amendment and is not implementation authority. Keep the sequence above in effect until an explicit owner-approved amendment is recorded. Even after such an amendment, any C3 work requires a separate exact-scope/base implementation grant.

### A1/A2/A3/B dependency classes

| Class | C3 operations / behavior | Dependency and present blocker |
|---|---|---|
| Non-inference read surfaces | D1 active assignment list; H2 patient-owned history; H3 assignment-scoped history; DOC8 verified bound-byte download; DOC9 acknowledge-only; M1/M2/M3 inbox/read projections | Technically separable from model output, but current order still places C3 after B. Their contracts/design can be prepared now; runtime requires both any approved order amendment and a separate C3 grant. DOC9 still requires assignment/consent/binding checks. |
| Review-queue eligibility | D2 | A route can be read-only, but only a genuine `PENDING_REVIEW` assessment with a current verified result is eligible for review. Under revision-08 SAFE_SCOPE, expect an empty queue; never synthesize a successful row. |
| Inference-dependent writes | D3 review; D4 follow-up | A3 authorization and a genuine current inference result are necessary for positive behavior. `INFERENCE_UNAVAILABLE`, `INFERENCE_ABSTAINED`, `INFERENCE_ERROR`, absent/stale result, or non-`PENDING_REVIEW` state must fail closed with zero partial writes. |
| Patient-visible research output | Existing assessment S2 and any future history projection | B remains required. No score, probability, log-odds, explanation, artifact digest or internal diagnostic may appear before B, even if A3 succeeds. |
| Isolated tests | Unit/interface tests only where C0 expressly permits test doubles | A test double may validate a narrow deterministic boundary where C0 allows it. It is not a production result, A3 activation, owner-native evidence, positive C3 E2E evidence, or a substitute for actual Windows/hosted acceptance. |

No mock, direct SQL insert, local file, offline artifact or test fixture may be presented as a genuine runtime inference result. A1's current A1/A2/A3/B status remains exactly as above.

## 2. Per-operation authorization matrix (candidate)

Every request requires an active authenticated account/session, current role/profile consistency and the existing account status checks. Admin access to clinical content is `403 admin_clinical_content_forbidden`; other wrong roles are `403 forbidden`. Ordinary lookup of unknown, wrong-patient, unrelated-assignment and revoked-assignment objects uses the existing non-enumerating `404` behavior. For a matching durable replay, perform live reauthorization before returning any stored body; the inherited C2 replay rule specifies `403 consent_required` or `409 assignment_already_revoked`. This replay-only rule does not change ordinary object-lookup non-enumeration. No new global RBAC system is proposed.

| Operation | Actor and object scope | Active assignment | Consent policy candidate | Replay / response boundary |
|---|---|---|---|---|
| D1 `GET /doctor/patients` | DOCTOR; list caller's active assignment records only | Filter to assignments owned by caller with `revoked_at IS NULL` | No separate consent check for this read-only list; do not expose revoked records | No idempotency. Return synthetic patient label only. |
| D2 `GET /doctor/assignments/{assignment_id}/assessments` | DOCTOR; exact assignment in path | Must be owned and active; every assessment row's `assignment_id` must equal the path | No additional read consent gate proposed, consistent with C2 pure reads; owner may ratify an explicit different rule | No idempotency. Return only review-eligible status/state/version fields. |
| D3 `POST /assessments/{assessment_id}/reviews` | DOCTOR; assessment's immutable assignment and reviewer identity | Must be exact, owned and active at request and replay | Candidate requires current active synthetic-demo consent for this clinical write; exact owner ratification required | Existing durable idempotency; live actor/session/assignment/consent recheck before replay. `target_ref=assessment_id`. |
| D4 `POST /assessments/{assessment_id}/follow-up` | DOCTOR; exact assessment and `review_id` | Must be exact, owned and active; only the assigned doctor authors | Candidate requires current active consent at request and replay; exact owner ratification required | Existing durable idempotency; `target_ref=review_id`; no historical assignment grant; one follow-up per review. |
| M1 `GET /me/messages` | PATIENT; caller's own patient account and recipient messages only | **No assignment requirement** | No active-consent requirement for the patient's own retained inbox read | No idempotency. Never join by another patient's identifier. |
| M2 `GET /me/notifications` | PATIENT; only `recipient_user_id == caller.user_id` | **No assignment requirement** | No active-consent requirement for the patient's own retained inbox read | No idempotency. GET is side-effect-free. |
| M3 `POST /me/notifications/{notification_id}/read` | PATIENT; exact notification owned by caller | **No assignment requirement** | No active-consent requirement for a patient's own read-state update | Existing durable idempotency; target is notification ID; live user/session/ownership check on replay; CAS expected version. |
| H2 `GET /me/history` | PATIENT; all returned records belong to caller's patient profile | **No assignment requirement**, including after a doctor assignment is revoked | No active-consent requirement to read the patient's own immutable history | No idempotency. Redacted timeline; no pre-B score. |
| H3 `GET /doctor/assignments/{assignment_id}/history` | DOCTOR; exact assignment-scoped history | Must be owned and active; no access transfer from another/new assignment | No additional read consent gate proposed; consent policy on historic doctor reads remains owner-confirmed | No idempotency. Never grant access via historical assignment or same-patient role alone. |
| DOC8 `GET /doctor/assignments/{assignment_id}/documents/{document_id}/content` | DOCTOR; document must be bound to an assessment in the exact assignment | Must be owned and active at request | No separate consent gate proposed for this pure read; do not silently add one | No idempotency. Verify stored and bind-time SHA before headers/body. |
| DOC9 `POST /doctor/assignments/{assignment_id}/assessments/{assessment_id}/documents/{document_id}/acknowledge` | DOCTOR; exact assessment and non-null immutable `binding_id` | Must be owned and active at request and replay | Active consent and assignment are rechecked on DOC9 replay per the C2 cross-cutting contract; candidate also checks on initial write | Existing durable idempotency; `target_ref=binding_id`; exact event/ack actor and binding match; acknowledge-only. |

**Consent matrix status:** D1/D2/H2/H3/DOC8 are read-only candidates. C2 helpers explicitly avoid consent checks on pure reads (S2/S3); writes require active consent. C2 DOC9 replay explicitly rechecks active consent and assignment. D3/D4 C3 write consent requirements and H3 historical-read consent treatment must be confirmed in the owner-approved operation matrix before implementation. Until disposition, do not weaken existing checks or infer a broader patient-read restriction. A patient's own H2/M1/M2/M3 never requires an unrelated doctor assignment.

**Assignment rule:** No historical assignment grants are introduced or used. A new assignment does not inherit access to assessments, messages, notifications, documents, reviews or history bound to another assignment. Assignment revocation immediately removes the doctor's access; the patient retains their own history/inbox. D4 therefore requires a currently active exact assignment. This candidate intentionally does not carry forward C0 §7.4's optional historical-grant alternative; CE must resolve and record that boundary before implementation rather than silently enabling historical access.

## 3. Exact Arena 1 ownership snapshot — current A1 branch, 63 paths

Central Engineering's current A1 reference is **not** the older PR #150 57-path inventory recorded in CP01-R1. GitHub verification at this checkpoint:

- Remote branch: `arena/86a17d3f-cardioassist-ai`
- Remote HEAD: `cfc4a0b1c74a8aaf98187e6617879cb2d230dfba`
- Tree: `51322b15c4f9a092246c2425ec83fb8249baaeb8`
- Compare base: accepted C2 baseline `070aff26aaadf58757c10b2902f655d8feae26b7`
- Compare result: `ahead_by=25`, `behind_by=0`, **63 changed paths**
- The remote branch ref and commit/tree were independently checked with `git ls-remote` and the GitHub commit API. The complete path set below was fetched from GitHub compare `070aff…...cfc4a0…`; it is a path inventory, not a semantic re-audit.

All 63 paths remain Arena 1-owned. Arena 2 must not modify them:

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
docs/term1/TERM1_A1_1_R2_WINDOWS_PROTECTED_STAGING_RUNBOOK.md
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
scripts/verify_a1_1_windows_protected_staging.ps1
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
term1_ai_worker/windows_protected_staging.py
term1_ai_worker/windows_stage_security.py
term1_ai_worker/windows_stage_worker_probe.py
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
tests/experiments/test_term1_windows_protected_staging.py
```

**Refresh rule:** re-fetch branch HEAD/tree and full compare path set before each authorization/implementation checkpoint. If any A1 path changes or the count/head changes, update the ownership record first. Do not use PR #150's earlier 57-path list as the current owner set.

## 4. Future file ownership and conflict boundary

| Workstream/owner | Proposed future ownership (only after grant) | Conflict guard |
|---|---|---|
| Arena 1 | All 63 A1 paths above, and any additional path in its refreshed active comparison | Arena 2 does not edit, rename, delete, or reassign an A1-owned file. |
| Arena 2 C3 domain owner | New modules under `backend/app/term1_c3/`; new C3 contract/schema modules under `shared/contracts/term1/`; new tests under `tests/backend/c3/` | No edits to existing C2 contract/schema files except a separately approved pre-release amendment; no new parallel auth/audit/idempotency system. |
| DOC8/DOC9 boundary owner | Narrow `backend/app/term1_c2_documents/api.py` and `backend/app/term1_c2_documents/service.py` extensions plus new DOC8/DOC9 tests | No OCR worker, fixture, storage policy, upload/extraction/confirmation, or C2 S1-binding changes. |
| Single migration owner | One C3 migration after exact A1 persistence parent is verified; `backend/app/term1/models.py`, `backend/app/term1/triggers.py`, migration/model parity | Revision ID/parent not assigned yet; never edit 01–08 or create a second head. |
| Single shared integration owner | `backend/app/main.py`; `backend/app/term1/{models.py,constants.py,errors.py,audit.py,openapi.py,triggers.py,assessments.py,c2_authz.py,idempotency.py}`; `backend/app/storage/database.py`; `backend/migrations/env.py`; route/schema/error inventories and head-pinned tests | One editor per shared seam after rechecking A1; preserve C1/C2/A1 semantics and operation allowlists. |
| Central Engineering | Approves sequence amendment (if any), exact migration parent, contract freeze, owner names, and a separate exact-scope C3 grant | CP02 documents create no authorization. |

The five CP02 files are documentation-only under `docs/term1/c3_contract_freeze/`; none of the 63 A1 paths is among them. No concurrent implementation or test edits occur in CP02.

## 5. Reauthorization and replay invariants

1. Each request validates live session/account status and correct role before any private object projection.
2. Doctor reads/writes must bind to the exact active `doctor_patient_assignment` stored on the assessment/document; checking only patient ID or doctor role is insufficient.
3. Patient self-read paths (H2/M1/M2/M3) are keyed to the authenticated patient's own profile/recipient and do not require an active assignment. Consent withdrawal does not erase or hide the patient's own retained history.
4. Consent checks are operation-specific. Existing C2 write/replay rules remain; DOC9 replay rechecks active consent and assignment. D3/D4 write consent and H3 historical-read consent must be explicitly ratified; do not silently remove a check or require an unrelated assignment for patient self-reads.
5. Idempotency is actor-, operation- and target-bound using the existing helper. Reauthorize account/session, exact assignment, and applicable consent before returning any stored response. No cached success survives revocation.
6. Wrong-owner, missing, unrelated-assignment or revoked-doctor objects remain non-enumerating; do not return “exists but revoked” where the controlling contract specifies `404`.
7. Audit/event payloads contain only approved metadata and hashes. No message text, rationale, demo prescription, OCR text, user token, score, or private model artifact is logged.

## 6. Source references and limits

- [Accepted CP01-R1 readiness packet](../TERM1_C3_DOCTOR_WORKFLOW_READINESS_PACKET_20261201.md)
- [C0 architecture](../TERM1_C0_ARCHITECTURE_AND_CONTRACTS.md), §§3.6, 7.3–7.4, 8
- [Term 1 API matrix](../TERM1_API_INTEGRATION_MATRIX.md)
- [Stage execution plan](../TERM1_STAGE_EXECUTION_PLAN.md)
- [C2 API/OCR contract](../TERM1_C2_API_AND_OCR_CONTRACT_SPEC_20261127.md)
- [C2 shared-interface reconciliation](../TERM1_C2_SHARED_INTERFACE_RECONCILIATION_20261128.md)
- [A1 reviewed head](https://github.com/Muhammed-Fathi/CardioAssist-AI/commit/cfc4a0b1c74a8aaf98187e6617879cb2d230dfba)
- [A1 compare against accepted C2 baseline](https://github.com/Muhammed-Fathi/CardioAssist-AI/compare/070aff26aaadf58757c10b2902f655d8feae26b7...cfc4a0b1c74a8aaf98187e6617879cb2d230dfba)

This is a path-snapshot and design artifact, not an A1 semantic review, clinical authorization, owner-native acceptance, or implementation grant. No tests or runtime operations were run for CP02.
