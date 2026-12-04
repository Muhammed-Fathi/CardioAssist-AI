# API endpoint matrix - Term 1 shell delivery

Generated from the document the backend actually serves at `GET /openapi.json`
(`delivery/term1-shell/openapi.json`) by
`scripts/generate_endpoint_matrix.py`. Regenerate after any contract change;
generation fails if an operation is served but unclassified, or classified but
no longer served.

- Operations: **45**
- Paths: **43**
- Contract title: CardioAssist AI — versioned AI–Backend API contract (v1)

`GET /openapi.json` requires no authentication. Every request body is
`application/json` unless the row says otherwise; `Authorization: Bearer <token>`
is required wherever the role is not `public`. `Idempotency-Key` is required
exactly when the served document declares the header for that operation
(column **Headers**), and a replay with the same key and same body returns the
stored response instead of repeating the effect.

## Availability legend

| Tag | Meaning |
| --- | --- |
| `LIVE` | works end to end |
| `LIVE-EMPTY` | works; documented empty state on a new database |
| `LIVE-NO-SCORE` | works and is fully verified, but by design produces no score |
| `BLOCKED-AI` | cannot proceed at all without real-model authority |
| `BLOCKED-OP` | requires the operator OCR worker subsystem |

`LIVE-NO-SCORE` and `BLOCKED-AI` are both consequences of the deliberate AI
barrier, not defects. See `LIMITATIONS_AND_PENDING_AI.md`.

### Header caveat (served-document quirk)

Some operations show `-` in **Headers** because the served document does not
declare the `Authorization` parameter for them (they are mounted by a later
route wrapper). They still require a bearer token: an unauthenticated call
returns `401 authentication_required` (a missing or malformed header) or
`401 invalid_session` (a token that is unknown, expired or revoked), and a
malformed path id is `400 malformed_request`. The rule for clients is simple — **send
`Authorization: Bearer <token>` on every `/v1` call except `POST /v1/auth/login`
and `POST /v1/patients/register`.** Treat the Headers column as authoritative
for `Idempotency-Key` only.

**Important:** `POST /v1/assessments` is `LIVE-NO-SCORE` — it returns `201` and
persists the snapshot, then reports `status: INFERENCE_UNAVAILABLE`,
`reason_code: real_ai_not_authorized`. The review, follow-up and
notification-read operations are `BLOCKED-AI`: they cannot complete while no
result row can exist.

## Operations

| # | Method | Path | Role | Headers | Availability | Purpose |
| - | --- | --- | --- | --- | --- | --- |
| 1 | `PATCH` | `/v1/admin/accounts/{user_id}/status` | admin | `Authorization`, `Idempotency-Key` | `LIVE` | Enable/disable an account; last-admin protection applies. |
| 2 | `POST` | `/v1/admin/doctors` | admin | `Authorization`, `Idempotency-Key` | `LIVE` | Provision a doctor; returns a one-time temp_secret. |
| 3 | `POST` | `/v1/assessments` | patient | `Authorization`, `Idempotency-Key` | `LIVE-NO-SCORE` | Submit an immutable assessment snapshot from the active profile. |
| 4 | `GET` | `/v1/assessments/{assessment_id}` | patient (own) / doctor (assigned) | `Authorization` | `LIVE` | Role-projected assessment detail. |
| 5 | `POST` | `/v1/assessments/{assessment_id}/follow-up` | doctor (assigned) | `Idempotency-Key` | `BLOCKED-AI` | Create one educational, non-prescriptive follow-up after a review. |
| 6 | `POST` | `/v1/assessments/{assessment_id}/reviews` | doctor (assigned) | `Idempotency-Key` | `BLOCKED-AI` | Record one authorized review decision (CAS on review state). |
| 7 | `POST` | `/v1/auth/login` | public | - | `LIVE` | Email + password login; issues a one-time session token. |
| 8 | `POST` | `/v1/auth/logout` | authenticated | `Authorization` | `LIVE` | Revoke the presented session. |
| 9 | `GET` | `/v1/auth/me` | authenticated | `Authorization` | `LIVE` | Caller profile (never a token, verifier or hash). |
| 10 | `POST` | `/v1/auth/refresh` | authenticated | `Authorization` | `LIVE` | Atomically rotate the presented session. |
| 11 | `GET` | `/v1/doctor/assignments/{assignment_id}/assessments` | doctor (assigned) | - | `LIVE` | List assessments eligible for review on one assignment. |
| 12 | `POST` | `/v1/doctor/assignments/{assignment_id}/assessments/{assessment_id}/documents/{document_id}/acknowledge` | doctor (assigned) | `Idempotency-Key` | `BLOCKED-OP` | Acknowledge an exactly bound document. |
| 13 | `GET` | `/v1/doctor/assignments/{assignment_id}/documents/{document_id}/content` | doctor (assigned) | - | `BLOCKED-OP` | Download an authorized bound document. |
| 14 | `GET` | `/v1/doctor/assignments/{assignment_id}/history` | doctor (assigned) | - | `LIVE` | Longitudinal history for one active assignment. |
| 15 | `POST` | `/v1/doctor/assignments/{assignment_id}/revoke` | doctor (owner) | `Authorization`, `Idempotency-Key` | `LIVE` | Doctor revokes its own assignment. |
| 16 | `GET` | `/v1/doctor/invitations/{invitation_id}` | doctor (owner) | `Authorization` | `LIVE` | Read one invitation (never re-shows the code). |
| 17 | `POST` | `/v1/doctor/invitations/{invitation_id}/revoke` | doctor (owner) | `Authorization`, `Idempotency-Key` | `LIVE` | Revoke an invitation. |
| 18 | `GET` | `/v1/doctor/patients` | doctor | - | `LIVE` | List active assigned patients. |
| 19 | `POST` | `/v1/doctor/verified-visits` | doctor | `Authorization`, `Idempotency-Key` | `LIVE` | Attest a prior in-person visit for one synthetic identifier. |
| 20 | `GET` | `/v1/doctor/verified-visits/{visit_id}` | doctor (owner) | `Authorization` | `LIVE` | Read one verified visit. |
| 21 | `POST` | `/v1/doctor/verified-visits/{visit_id}/invitations` | doctor (owner) | `Authorization`, `Idempotency-Key` | `LIVE` | Issue a single-use patient invitation; access_code shown once. |
| 22 | `GET` | `/v1/me/assessments` | patient | `Authorization` | `LIVE-EMPTY` | Cursor-paginated status-only list of own assessments. |
| 23 | `GET` | `/v1/me/assignments` | patient | `Authorization` | `LIVE` | List the caller's active assignments (doctor label only). |
| 24 | `POST` | `/v1/me/assignments/{assignment_id}/revoke` | patient | `Authorization`, `Idempotency-Key` | `LIVE` | Patient revokes one own assignment. |
| 25 | `POST` | `/v1/me/consent/synthetic-demo/revoke` | patient | `Authorization`, `Idempotency-Key` | `LIVE` | Withdraw synthetic-demo consent. |
| 26 | `GET` | `/v1/me/documents` | patient | `Authorization` | `LIVE-EMPTY` | Cursor-paginated list of own documents. |
| 27 | `POST` | `/v1/me/documents` | patient | `Authorization`, `Idempotency-Key` | `BLOCKED-OP` | Upload a fabricated demo document (multipart). |
| 28 | `GET` | `/v1/me/documents/{document_id}` | patient | `Authorization` | `BLOCKED-OP` | Read one owned document's metadata. |
| 29 | `POST` | `/v1/me/documents/{document_id}/confirm` | patient | `Authorization`, `Idempotency-Key` | `BLOCKED-OP` | Patient confirms extracted values (optional edits). |
| 30 | `GET` | `/v1/me/documents/{document_id}/content` | patient | `Authorization` | `BLOCKED-OP` | Download the verified document bytes. |
| 31 | `POST` | `/v1/me/documents/{document_id}/extract` | patient | `Authorization`, `Idempotency-Key` | `BLOCKED-OP` | Run local extraction (PDF text / raster OCR) into a new version. |
| 32 | `GET` | `/v1/me/documents/{document_id}/extraction` | patient | `Authorization` | `BLOCKED-OP` | Read the latest extraction version. |
| 33 | `GET` | `/v1/me/health-profile` | patient | `Authorization` | `LIVE-EMPTY` | Read the active immutable profile version. |
| 34 | `PATCH` | `/v1/me/health-profile` | patient | `Authorization`, `Idempotency-Key` | `LIVE` | Manual-only merge into the active profile (superseding version). |
| 35 | `GET` | `/v1/me/history` | patient | - | `LIVE-EMPTY` | Own longitudinal history. |
| 36 | `GET` | `/v1/me/messages` | patient | - | `LIVE-EMPTY` | Own messages from doctors. |
| 37 | `GET` | `/v1/me/notifications` | patient | - | `LIVE-EMPTY` | Own notifications. |
| 38 | `POST` | `/v1/me/notifications/{notification_id}/read` | patient | `Idempotency-Key` | `BLOCKED-AI` | Mark an own notification read with version CAS. |
| 39 | `POST` | `/v1/me/password` | authenticated | `Authorization` | `LIVE` | Change password; revokes every other session. |
| 40 | `GET` | `/v1/me/sessions` | authenticated | `Authorization` | `LIVE` | List the caller's own sessions. |
| 41 | `DELETE` | `/v1/me/sessions/{session_id}` | authenticated | `Authorization` | `LIVE` | Revoke one own session (cross-account id -> 404). |
| 42 | `POST` | `/v1/monitoring/observations` | public | - | `LIVE` | Legacy monitoring write path (patient-entered values). |
| 43 | `POST` | `/v1/patients/link` | patient | `Authorization`, `Idempotency-Key` | `LIVE` | Attach an existing patient to another inviting doctor. |
| 44 | `POST` | `/v1/patients/register` | public (invitation code) | `Idempotency-Key` | `LIVE` | Anonymous atomic registration against a live invitation. |
| 45 | `POST` | `/v1/predictions/cad-tabular` | public | - | `LIVE` | Legacy cross-sectional prediction (MOCK_SYNTHETIC provider). |

## Error codes and status transitions

| Method | Path | Request body | Responses (status -> error codes) | Status transitions |
| --- | --- | --- | --- | --- |
| `PATCH` | `/v1/admin/accounts/{user_id}/status` | application/json: `term1_admin_status_request.schema.json` | 200<br>400 (malformed_request, idempotency_key_required)<br>401 (authentication_required, invalid_session)<br>403 (forbidden, password_change_required)<br>404 (account_not_found)<br>409 (idempotency_key_conflict, idempotency_scope_conflict, account_status_conflict, last_administrator_protected, role_profile_mismatch, identity_key_material_mismatch, identity_key_replacement_unsupported)<br>422 (validation_failed)<br>500 (internal_error)<br>503 (identity_key_configuration_error) | account active <-> disabled |
| `POST` | `/v1/admin/doctors` | application/json: `term1_admin_doctors_request.schema.json` | 201<br>400 (malformed_request, idempotency_key_required)<br>401 (authentication_required, invalid_session)<br>403 (forbidden, password_change_required)<br>409 (idempotency_key_conflict, idempotency_scope_conflict, secret_not_redisclosable, account_registration_unavailable, role_profile_mismatch, identity_key_material_mismatch, identity_key_replacement_unsupported)<br>422 (validation_failed)<br>500 (internal_error)<br>503 (identity_key_configuration_error) | doctor account created; password_change_required=true |
| `POST` | `/v1/assessments` | application/json: `term1_assessment_create_request.schema.json` | 201<br>400 (malformed_request, idempotency_key_required)<br>401 (authentication_required, invalid_session)<br>403 (admin_clinical_content_forbidden, forbidden, password_change_required, consent_required, ocr_inference_not_authorized)<br>404 (assignment_not_found, health_profile_not_found, document_not_found, extraction_not_found, assessment_not_found)<br>409 (idempotency_key_conflict, idempotency_scope_conflict, assignment_already_revoked, role_profile_mismatch, health_profile_superseded, document_not_confirmed, document_integrity_mismatch, identity_key_material_mismatch, identity_key_replacement_unsupported, concurrency_conflict)<br>422 (validation_failed, prohibited_clinical_field, invalid_panel_input, missing_reason_mismatch, health_profile_incomplete, missing_mandatory_attachment, provenance_relabeling_forbidden)<br>500 (internal_error)<br>503 (identity_key_configuration_error, worker_unavailable) | assessment created -> INFERENCE_UNAVAILABLE (real_ai_not_authorized) |
| `GET` | `/v1/assessments/{assessment_id}` | - | 200<br>401 (authentication_required, invalid_session)<br>403 (admin_clinical_content_forbidden, forbidden, password_change_required)<br>404 (assessment_not_found)<br>409 (role_profile_mismatch)<br>500 (internal_error)<br>503 (identity_key_configuration_error) | none |
| `POST` | `/v1/assessments/{assessment_id}/follow-up` | application/json: `term1_c3_d4_request` | 201<br>400<br>401<br>403<br>404<br>409<br>422<br>500<br>503 | assessment -> follow-up recorded |
| `POST` | `/v1/assessments/{assessment_id}/reviews` | application/json: `term1_c3_d3_request` | 201<br>400<br>401<br>403<br>404<br>409<br>422<br>500<br>503 | NOT_REVIEWED -> ACCEPTED/REJECTED/REASSESSMENT_REQUESTED (requires a durable result row) |
| `POST` | `/v1/auth/login` | application/json: `term1_auth_login_request.schema.json` | 200<br>400 (malformed_request)<br>401 (invalid_credentials)<br>409 (identity_key_material_mismatch, identity_key_replacement_unsupported)<br>422 (validation_failed)<br>429 (rate_limited)<br>500 (internal_error)<br>503 (identity_key_configuration_error) | none (session created) |
| `POST` | `/v1/auth/logout` | - | 200<br>400 (malformed_request)<br>401 (authentication_required, invalid_session)<br>500 (internal_error)<br>503 (identity_key_configuration_error) | session -> revoked |
| `GET` | `/v1/auth/me` | - | 200<br>401 (authentication_required, invalid_session)<br>500 (internal_error)<br>503 (identity_key_configuration_error) | none |
| `POST` | `/v1/auth/refresh` | - | 200<br>400 (malformed_request)<br>401 (authentication_required, invalid_session)<br>403 (password_change_required)<br>500 (internal_error)<br>503 (identity_key_configuration_error) | session -> rotated |
| `GET` | `/v1/doctor/assignments/{assignment_id}/assessments` | - | 200<br>400<br>401<br>403<br>404<br>409<br>422<br>500<br>503 | none |
| `POST` | `/v1/doctor/assignments/{assignment_id}/assessments/{assessment_id}/documents/{document_id}/acknowledge` | application/json: `term1_c3_doc9_request` | 200<br>400<br>401<br>403<br>404<br>409<br>422<br>500<br>503 | document -> acknowledged |
| `GET` | `/v1/doctor/assignments/{assignment_id}/documents/{document_id}/content` | - | 200<br>400<br>401<br>403<br>404<br>409<br>422<br>500<br>503 | none |
| `GET` | `/v1/doctor/assignments/{assignment_id}/history` | - | 200<br>400<br>401<br>403<br>404<br>409<br>422<br>500<br>503 | none |
| `POST` | `/v1/doctor/assignments/{assignment_id}/revoke` | application/json: `term1_assignment_doctor_revoke_request.schema.json` | 200<br>400 (malformed_request, idempotency_key_required)<br>401 (authentication_required, invalid_session)<br>403 (forbidden, password_change_required, role_profile_mismatch)<br>404 (assignment_not_found)<br>409 (idempotency_key_conflict, idempotency_scope_conflict, assignment_already_revoked, identity_key_material_mismatch, identity_key_replacement_unsupported)<br>422 (validation_failed)<br>500 (internal_error)<br>503 (identity_key_configuration_error) | assignment -> revoked |
| `GET` | `/v1/doctor/invitations/{invitation_id}` | - | 200<br>401 (authentication_required, invalid_session)<br>403 (forbidden, password_change_required, role_profile_mismatch)<br>404 (invitation_not_found)<br>500 (internal_error)<br>503 (identity_key_configuration_error) | none |
| `POST` | `/v1/doctor/invitations/{invitation_id}/revoke` | application/json: `term1_invitation_revoke_request.schema.json` | 200<br>400 (malformed_request, idempotency_key_required)<br>401 (authentication_required, invalid_session)<br>403 (forbidden, password_change_required, role_profile_mismatch)<br>404 (invitation_not_found)<br>409 (idempotency_key_conflict, idempotency_scope_conflict, concurrency_conflict, role_profile_mismatch, identity_key_material_mismatch, identity_key_replacement_unsupported)<br>422 (validation_failed)<br>500 (internal_error)<br>503 (identity_key_configuration_error) | invitation -> revoked |
| `GET` | `/v1/doctor/patients` | - | 200<br>400<br>401<br>403<br>404<br>409<br>422<br>500<br>503 | none |
| `POST` | `/v1/doctor/verified-visits` | application/json: `term1_visit_create_request.schema.json` | 201<br>400 (malformed_request, idempotency_key_required)<br>401 (authentication_required, invalid_session)<br>403 (forbidden, password_change_required)<br>409 (idempotency_key_conflict, idempotency_scope_conflict, concurrency_conflict, role_profile_mismatch, identity_key_material_mismatch, identity_key_replacement_unsupported)<br>422 (validation_failed, invalid_attestation, invalid_demo_identifier)<br>500 (internal_error)<br>503 (identity_key_configuration_error) | visit created (attested) |
| `GET` | `/v1/doctor/verified-visits/{visit_id}` | - | 200<br>401 (authentication_required, invalid_session)<br>403 (forbidden, password_change_required, role_profile_mismatch)<br>404 (visit_not_found)<br>500 (internal_error)<br>503 (identity_key_configuration_error) | none |
| `POST` | `/v1/doctor/verified-visits/{visit_id}/invitations` | application/json: `term1_invitation_create_request.schema.json` | 201<br>400 (malformed_request, idempotency_key_required)<br>401 (authentication_required, invalid_session, invalid_invitation)<br>403 (forbidden, password_change_required, role_profile_mismatch)<br>404 (visit_not_found)<br>409 (idempotency_key_conflict, idempotency_scope_conflict, secret_not_redisclosable, invitation_already_active, identity_key_material_mismatch, identity_key_replacement_unsupported)<br>422 (validation_failed, invalid_demo_identifier)<br>500 (internal_error)<br>503 (identity_key_configuration_error) | invitation -> live |
| `GET` | `/v1/me/assessments` | - | 200<br>400 (malformed_request)<br>401 (authentication_required, invalid_session)<br>403 (admin_clinical_content_forbidden, forbidden, password_change_required)<br>409 (role_profile_mismatch)<br>500 (internal_error)<br>503 (identity_key_configuration_error) | none |
| `GET` | `/v1/me/assignments` | - | 200<br>401 (authentication_required, invalid_session)<br>403 (forbidden, password_change_required, role_profile_mismatch)<br>500 (internal_error)<br>503 (identity_key_configuration_error) | none |
| `POST` | `/v1/me/assignments/{assignment_id}/revoke` | application/json: `term1_assignment_patient_revoke_request.schema.json` | 200<br>400 (malformed_request, idempotency_key_required)<br>401 (authentication_required, invalid_session)<br>403 (forbidden, password_change_required, role_profile_mismatch)<br>404 (assignment_not_found)<br>409 (idempotency_key_conflict, idempotency_scope_conflict, assignment_already_revoked, identity_key_material_mismatch, identity_key_replacement_unsupported)<br>422 (validation_failed)<br>429 (rate_limited)<br>500 (internal_error)<br>503 (identity_key_configuration_error) | assignment -> revoked |
| `POST` | `/v1/me/consent/synthetic-demo/revoke` | application/json: `term1_consent_revoke_request.schema.json` | 200<br>400 (malformed_request, idempotency_key_required)<br>401 (authentication_required, invalid_session)<br>403 (forbidden, password_change_required, role_profile_mismatch)<br>404 (consent_not_found)<br>409 (idempotency_key_conflict, idempotency_scope_conflict, identity_key_material_mismatch, identity_key_replacement_unsupported)<br>422 (validation_failed)<br>500 (internal_error)<br>503 (identity_key_configuration_error) | consent -> revoked (gates further clinical writes) |
| `GET` | `/v1/me/documents` | - | 200<br>400 (idempotency_key_required, malformed_request)<br>401 (authentication_required, invalid_session)<br>403 (admin_clinical_content_forbidden, consent_required, forbidden, password_change_required)<br>409 (concurrency_conflict, idempotency_key_conflict, idempotency_scope_conflict)<br>422 (validation_failed)<br>500 (internal_error)<br>503 (identity_key_configuration_error, worker_unavailable) | none |
| `POST` | `/v1/me/documents` | multipart/form-data: `{"type": "object", "required": ["contract_version", "documen` | 201<br>400 (idempotency_key_required, malformed_request)<br>401 (authentication_required, invalid_session)<br>403 (admin_clinical_content_forbidden, consent_required, forbidden, password_change_required)<br>409 (concurrency_conflict, document_limit_reached, idempotency_key_conflict, idempotency_scope_conflict)<br>413 (payload_too_large)<br>415 (unsupported_media_type)<br>422 (active_pdf_content_rejected, invalid_document_content, validation_failed)<br>500 (internal_error)<br>503 (identity_key_configuration_error, worker_unavailable) | document -> PENDING_SCAN |
| `GET` | `/v1/me/documents/{document_id}` | - | 200<br>400 (idempotency_key_required, malformed_request)<br>401 (authentication_required, invalid_session)<br>403 (admin_clinical_content_forbidden, consent_required, forbidden, password_change_required)<br>404 (document_not_found)<br>409 (concurrency_conflict, idempotency_key_conflict, idempotency_scope_conflict)<br>422 (validation_failed)<br>500 (internal_error)<br>503 (identity_key_configuration_error, worker_unavailable) | none |
| `POST` | `/v1/me/documents/{document_id}/confirm` | application/json: `term1_document_confirm_request.schema.json` | 200<br>400 (idempotency_key_required, malformed_request)<br>401 (authentication_required, invalid_session)<br>403 (admin_clinical_content_forbidden, consent_required, forbidden, password_change_required)<br>404 (document_not_found, extraction_not_found)<br>409 (concurrency_conflict, extraction_already_confirmed, extraction_version_conflict, idempotency_key_conflict, idempotency_scope_conflict)<br>422 (invalid_panel_input, missing_reason_mismatch, prohibited_clinical_field, unsupported_template_for_intake, validation_failed)<br>500 (internal_error)<br>503 (identity_key_configuration_error, worker_unavailable) | EXTRACTED -> CONFIRMED |
| `GET` | `/v1/me/documents/{document_id}/content` | - | 200<br>401 (authentication_required, invalid_session)<br>403 (forbidden, admin_clinical_content_forbidden)<br>404 (document_not_found)<br>409 (document_integrity_mismatch)<br>500 (internal_error) | none |
| `POST` | `/v1/me/documents/{document_id}/extract` | - | 200<br>400 (idempotency_key_required, malformed_request)<br>401 (authentication_required, invalid_session)<br>403 (admin_clinical_content_forbidden, consent_required, forbidden, password_change_required)<br>404 (document_not_found)<br>409 (concurrency_conflict, document_integrity_mismatch, idempotency_key_conflict, idempotency_scope_conflict)<br>422 (active_pdf_content_rejected, invalid_document_content, validation_failed)<br>500 (internal_error)<br>503 (identity_key_configuration_error, worker_unavailable) | PENDING_SCAN -> EXTRACTED |
| `GET` | `/v1/me/documents/{document_id}/extraction` | - | 200<br>400 (idempotency_key_required, malformed_request)<br>401 (authentication_required, invalid_session)<br>403 (admin_clinical_content_forbidden, consent_required, forbidden, password_change_required)<br>404 (document_not_found, extraction_not_found)<br>409 (concurrency_conflict, idempotency_key_conflict, idempotency_scope_conflict)<br>422 (validation_failed)<br>500 (internal_error)<br>503 (identity_key_configuration_error, worker_unavailable) | none |
| `GET` | `/v1/me/health-profile` | - | 200<br>401 (authentication_required, invalid_session)<br>403 (admin_clinical_content_forbidden, forbidden, password_change_required)<br>404 (health_profile_not_found)<br>409 (role_profile_mismatch)<br>500 (internal_error)<br>503 (identity_key_configuration_error) | none |
| `PATCH` | `/v1/me/health-profile` | application/json: `term1_health_profile_patch_request.schema.json` | 200<br>400 (malformed_request, idempotency_key_required)<br>401 (authentication_required, invalid_session)<br>403 (admin_clinical_content_forbidden, forbidden, password_change_required, consent_required)<br>409 (idempotency_key_conflict, idempotency_scope_conflict, role_profile_mismatch, concurrency_conflict, identity_key_material_mismatch, identity_key_replacement_unsupported)<br>422 (validation_failed, prohibited_clinical_field, invalid_panel_input, missing_reason_mismatch)<br>500 (internal_error)<br>503 (identity_key_configuration_error) | version n -> n+1 (DRAFT -> COMPLETE when all fields present) |
| `GET` | `/v1/me/history` | - | 200<br>400<br>401<br>403<br>404<br>409<br>422<br>500<br>503 | none |
| `GET` | `/v1/me/messages` | - | 200<br>400<br>401<br>403<br>404<br>409<br>422<br>500<br>503 | none |
| `GET` | `/v1/me/notifications` | - | 200<br>400<br>401<br>403<br>404<br>409<br>422<br>500<br>503 | none |
| `POST` | `/v1/me/notifications/{notification_id}/read` | application/json: `term1_c3_m3_request` | 200<br>400<br>401<br>403<br>404<br>409<br>422<br>500<br>503 | notification unread -> read (no notification is produced without a completed review) |
| `POST` | `/v1/me/password` | application/json: `term1_me_password_request.schema.json` | 200<br>400 (malformed_request)<br>401 (authentication_required, invalid_session, invalid_credentials)<br>403 (password_change_required)<br>422 (validation_failed, password_policy_violation, password_unchanged)<br>429 (rate_limited)<br>500 (internal_error)<br>503 (identity_key_configuration_error) | password_change_required -> false; other sessions revoked |
| `GET` | `/v1/me/sessions` | - | 200<br>401 (authentication_required, invalid_session)<br>403 (password_change_required)<br>500 (internal_error)<br>503 (identity_key_configuration_error) | none |
| `DELETE` | `/v1/me/sessions/{session_id}` | - | 200<br>401 (authentication_required, invalid_session)<br>403 (password_change_required)<br>404 (not_found)<br>500 (internal_error)<br>503 (identity_key_configuration_error) | session -> revoked |
| `POST` | `/v1/monitoring/observations` | application/json: `monitoring_observation.request.schema.json` | 201<br>400<br>409<br>422<br>500 | observation stored |
| `POST` | `/v1/patients/link` | application/json: `term1_patient_link_request.schema.json` | 200<br>400 (malformed_request, idempotency_key_required)<br>401 (authentication_required, invalid_session, invalid_invitation)<br>403 (forbidden, password_change_required, identity_key_change_unsupported)<br>409 (idempotency_key_conflict, idempotency_scope_conflict, role_profile_mismatch, identity_key_material_mismatch, identity_key_replacement_unsupported)<br>422 (validation_failed, invalid_demo_identifier)<br>429 (rate_limited)<br>500 (internal_error)<br>503 (identity_key_configuration_error) | new assignment for the patient |
| `POST` | `/v1/patients/register` | application/json: `term1_patient_register_request.schema.json` | 201<br>400 (malformed_request, idempotency_key_required)<br>401 (invalid_invitation)<br>403 (forbidden, identity_key_change_unsupported)<br>409 (idempotency_key_conflict, idempotency_scope_conflict, secret_not_redisclosable, subject_identity_conflict, account_registration_unavailable, identity_key_material_mismatch, identity_key_replacement_unsupported)<br>422 (validation_failed, password_policy_violation, invalid_demo_identifier)<br>429 (rate_limited)<br>500 (internal_error)<br>503 (identity_key_configuration_error) | invitation -> consumed; patient account + assignment created |
| `POST` | `/v1/predictions/cad-tabular` | application/json: `cad_tabular_prediction.request.schema.json` | 200<br>400<br>409<br>422<br>500<br>503 | none |

Error codes are the served document's own `x-error-codes` values for each
status. Error bodies have the shape
`{"contract_version": "v1", "error": {"code": "...", "message": "..."}}`
(see `REACT_INTEGRATION.md` for handling rules).

## Operations by availability

### `LIVE` (27)

Verified end to end by `scripts/http_smoke_test.py`:

- `/v1/admin/accounts/{user_id}/status`
- `/v1/admin/doctors`
- `/v1/assessments/{assessment_id}`
- `/v1/auth/login`
- `/v1/auth/logout`
- `/v1/auth/me`
- `/v1/auth/refresh`
- `/v1/doctor/assignments/{assignment_id}/assessments`
- `/v1/doctor/assignments/{assignment_id}/history`
- `/v1/doctor/assignments/{assignment_id}/revoke`
- `/v1/doctor/invitations/{invitation_id}`
- `/v1/doctor/invitations/{invitation_id}/revoke`
- `/v1/doctor/patients`
- `/v1/doctor/verified-visits`
- `/v1/doctor/verified-visits/{visit_id}`
- `/v1/doctor/verified-visits/{visit_id}/invitations`
- `/v1/me/assignments`
- `/v1/me/assignments/{assignment_id}/revoke`
- `/v1/me/consent/synthetic-demo/revoke`
- `/v1/me/health-profile`
- `/v1/me/password`
- `/v1/me/sessions`
- `/v1/me/sessions/{session_id}`
- `/v1/monitoring/observations`
- `/v1/patients/link`
- `/v1/patients/register`
- `/v1/predictions/cad-tabular`

### `LIVE-EMPTY` (6)

Verified by the smoke test; the content is empty on a fresh database:

- `/v1/me/assessments`
- `/v1/me/documents`
- `/v1/me/health-profile`
- `/v1/me/history`
- `/v1/me/messages`
- `/v1/me/notifications`

### `LIVE-NO-SCORE` (1)

Verified by the smoke test: the submission is accepted and persisted, and the response explicitly reports that no score was produced:

- `/v1/assessments`

### `BLOCKED-AI` (3)

Reachable and validated, but cannot be completed without real-model authority. Do not build UI that implies these succeed:

- `/v1/assessments/{assessment_id}/follow-up`
- `/v1/assessments/{assessment_id}/reviews`
- `/v1/me/notifications/{notification_id}/read`

### `BLOCKED-OP` (8)

Need the operator OCR worker (`backend/app/term1_c2_documents/WINDOWS_OCR_WORKER_RUNBOOK.md`). Without it the service fails closed with `worker_unavailable`:

- `/v1/doctor/assignments/{assignment_id}/assessments/{assessment_id}/documents/{document_id}/acknowledge`
- `/v1/doctor/assignments/{assignment_id}/documents/{document_id}/content`
- `/v1/me/documents`
- `/v1/me/documents/{document_id}`
- `/v1/me/documents/{document_id}/confirm`
- `/v1/me/documents/{document_id}/content`
- `/v1/me/documents/{document_id}/extract`
- `/v1/me/documents/{document_id}/extraction`

