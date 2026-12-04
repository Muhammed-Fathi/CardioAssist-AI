# Database schema - Term 1 shell delivery

Generated from the disposable demo database after `alembic upgrade head` by
`scripts/generate_schema_doc.py`. The document mirrors SQLite, not the ORM,
so it also captures triggers that migrations install.

- Migration head: **`20261202_10`**
- User tables: **35**
- Integrity triggers: **42**
- Explicit indexes: **43**

The frontend team does not write SQL, and no client may assume that these
row shapes are an API. Every client-visible shape is the JSON in
`openapi.json`; this document exists so that a backend developer can reason
about the state machine behind the API.

```bash
python delivery/term1-shell/scripts/setup_demo.py          # migrate a fresh DB
python delivery/term1-shell/scripts/generate_schema_doc.py # regenerate this file
```

## Table map

| Table | Purpose |
| --- | --- |
| `a3_activation_state` | Dormant A3 activation scaffold (activation-incapable). |
| `admin_bootstrap_record` | One-time bootstrap guard (the CLI/service refuses a second admin). |
| `assessment` | Immutable assessment snapshot pointer with review state. |
| `assessment_document` | Binding between an assessment and a document. |
| `assessment_review` | Doctor review decisions (append-only). |
| `assessment_snapshot` | Frozen panel/profile content referenced by an assessment. |
| `audit_event` | C1 security/business audit trail. |
| `consent_record` | Synthetic-demo consent, revocable per patient. |
| `doctor_patient_assignment` | The doctor <-> patient link both parties act on. |
| `doctor_profile` | Doctor identity that owns visits, invitations and assignments. |
| `document_acknowledgement` | Doctor acknowledgement of an exactly bound document. |
| `document_extraction` | OCR/text extraction versions for one document. |
| `document_inflight_operation` | Guards concurrent document operations. |
| `durable_idempotency` | Durable Idempotency-Key replay store. |
| `extraction_event` | Extraction lifecycle events. |
| `extraction_field` | Per-field extracted values awaiting patient confirmation. |
| `follow_up_message` | Educational, non-prescriptive doctor follow-ups. |
| `health_profile` | Immutable, versioned da_a2_resting_v1 panel values. |
| `identity_key_check` | Key-material fingerprint rows; a mismatch refuses startup. |
| `inference_attempt` | Inference attempt lifecycle; no attempt without an assessment. |
| `inference_result` | Result rows. Insert is blocked by tr_result_insert_forbidden. |
| `invitation_attempt` | Invitation creation idempotency/replay bookkeeping. |
| `invitation_redemption` | One row per consumed invitation. |
| `login_attempt` | Rate-limit and lockout bookkeeping. |
| `medical_document` | Uploaded synthetic demo documents and their state. |
| `monitoring_metric` | Legacy monitoring metrics. |
| `monitoring_observation` | Legacy monitoring observations (unchanged legacy path). |
| `notification_record` | Patient notifications with version CAS. |
| `patient_identity` | Blind canonical subject id; the raw identifier is never stored. |
| `patient_invitation` | Single-use invitation; only a hash of the access code is stored. |
| `patient_profile` | Patient account <-> identity <-> synthetic demo consent. |
| `session` | Bearer sessions; logout/refresh revoke rather than delete. |
| `user_account` | Accounts and roles (admin / doctor / patient). Passwords are PBKDF2 hashes. |
| `verified_visit` | Doctor attestation of a prior in-person visit. |
| `workflow_audit_event` | C3 workflow audit trail. |

## Columns

### `a3_activation_state`

Dormant A3 activation scaffold (activation-incapable).

| Column | Type | Not null | Default | Key |
| --- | --- | --- | --- | --- |
| `singleton` | INTEGER | yes | - | PK |
| `state` | VARCHAR(8) | yes | - |  |
| `grant_id` | VARCHAR(36) | no | - |  |
| `grant_sha256` | VARCHAR(64) | no | - |  |
| `revocation_epoch` | INTEGER | yes | `'0'` |  |
| `reviewed_commit` | VARCHAR(40) | no | - |  |
| `reviewed_tree` | VARCHAR(40) | no | - |  |
| `deployment_id` | VARCHAR(36) | no | - |  |
| `created_at` | VARCHAR(32) | yes | - |  |
| `updated_at` | VARCHAR(32) | yes | - |  |

### `admin_bootstrap_record`

One-time bootstrap guard (the CLI/service refuses a second admin).

| Column | Type | Not null | Default | Key |
| --- | --- | --- | --- | --- |
| `bootstrap_id` | VARCHAR(36) | yes | - | PK |
| `user_id` | VARCHAR(36) | yes | - |  |
| `email_norm` | VARCHAR(254) | yes | - |  |
| `bootstrapped_at` | VARCHAR(32) | yes | - |  |

Foreign keys:

- `user_id` -> `user_account.user_id` (on delete RESTRICT, on update NO ACTION)

### `assessment`

Immutable assessment snapshot pointer with review state.

| Column | Type | Not null | Default | Key |
| --- | --- | --- | --- | --- |
| `assessment_id` | VARCHAR(36) | yes | - | PK |
| `patient_id` | VARCHAR(36) | yes | - |  |
| `health_profile_id` | VARCHAR(36) | yes | - |  |
| `snapshot_id` | VARCHAR(36) | yes | - |  |
| `assignment_id` | VARCHAR(36) | yes | - |  |
| `consent_id` | VARCHAR(36) | yes | - |  |
| `reassessment_of_id` | VARCHAR(36) | no | - |  |
| `reassessment_reason` | VARCHAR(128) | no | - |  |
| `panel_id` | VARCHAR(64) | yes | - |  |
| `panel_version` | VARCHAR(16) | yes | - |  |
| `source_contract_version` | VARCHAR(32) | yes | - |  |
| `source_kind` | VARCHAR(48) | yes | - |  |
| `stage_complete` | BOOLEAN | yes | - |  |
| `status` | VARCHAR(36) | yes | - |  |
| `reason_code` | VARCHAR(64) | no | - |  |
| `active_attempt_id` | VARCHAR(36) | no | - |  |
| `current_generation` | INTEGER | yes | - |  |
| `current_result_id` | VARCHAR(36) | no | - |  |
| `review_state` | VARCHAR(32) | yes | - |  |
| `review_version` | INTEGER | yes | - |  |
| `created_at` | VARCHAR(32) | yes | - |  |
| `updated_at` | VARCHAR(32) | yes | - |  |
| `current_review_id` | VARCHAR(36) | no | - |  |

Foreign keys:

- `assessment_id` -> `assessment_review.assessment_id` (on delete RESTRICT, on update NO ACTION)
- `current_review_id` -> `assessment_review.review_id` (on delete RESTRICT, on update NO ACTION)
- `reassessment_of_id` -> `assessment.assessment_id` (on delete RESTRICT, on update NO ACTION)
- `consent_id` -> `consent_record.consent_id` (on delete RESTRICT, on update NO ACTION)
- `assignment_id` -> `doctor_patient_assignment.assignment_id` (on delete RESTRICT, on update NO ACTION)
- `snapshot_id` -> `assessment_snapshot.snapshot_id` (on delete RESTRICT, on update NO ACTION)
- `health_profile_id` -> `assessment_snapshot.health_profile_id` (on delete RESTRICT, on update NO ACTION)
- `patient_id` -> `assessment_snapshot.patient_id` (on delete RESTRICT, on update NO ACTION)
- `health_profile_id` -> `health_profile.health_profile_id` (on delete RESTRICT, on update NO ACTION)
- `patient_id` -> `health_profile.patient_id` (on delete RESTRICT, on update NO ACTION)
- `patient_id` -> `patient_profile.patient_id` (on delete RESTRICT, on update NO ACTION)

### `assessment_document`

Binding between an assessment and a document.

| Column | Type | Not null | Default | Key |
| --- | --- | --- | --- | --- |
| `binding_id` | VARCHAR(36) | yes | - | PK |
| `assessment_id` | VARCHAR(36) | yes | - |  |
| `patient_id` | VARCHAR(36) | yes | - |  |
| `document_id` | VARCHAR(36) | yes | - |  |
| `extraction_id` | VARCHAR(36) | no | - |  |
| `extraction_version` | INTEGER | no | - |  |
| `document_sha256_at_bind` | VARCHAR(64) | yes | - |  |
| `attachment_role` | VARCHAR(32) | yes | - |  |
| `created_at` | VARCHAR(32) | yes | - |  |

Foreign keys:

- `extraction_id` -> `document_extraction.extraction_id` (on delete RESTRICT, on update NO ACTION)
- `document_id` -> `document_extraction.document_id` (on delete RESTRICT, on update NO ACTION)
- `extraction_version` -> `document_extraction.extraction_version` (on delete RESTRICT, on update NO ACTION)
- `document_id` -> `medical_document.document_id` (on delete RESTRICT, on update NO ACTION)
- `patient_id` -> `medical_document.patient_id` (on delete RESTRICT, on update NO ACTION)
- `assessment_id` -> `assessment.assessment_id` (on delete RESTRICT, on update NO ACTION)
- `patient_id` -> `assessment.patient_id` (on delete RESTRICT, on update NO ACTION)

### `assessment_review`

Doctor review decisions (append-only).

| Column | Type | Not null | Default | Key |
| --- | --- | --- | --- | --- |
| `review_id` | VARCHAR(36) | yes | - | PK |
| `assessment_id` | VARCHAR(36) | yes | - |  |
| `assignment_id` | VARCHAR(36) | yes | - |  |
| `reviewer_user_id` | VARCHAR(36) | yes | - |  |
| `decision` | VARCHAR(32) | yes | - |  |
| `reason_code` | VARCHAR(64) | yes | - |  |
| `rationale` | VARCHAR(500) | yes | - |  |
| `idempotency_key_hash` | VARCHAR(64) | yes | - |  |
| `recorded_at` | VARCHAR(32) | yes | - |  |

Foreign keys:

- `reviewer_user_id` -> `user_account.user_id` (on delete RESTRICT, on update NO ACTION)
- `assessment_id` -> `assessment.assessment_id` (on delete RESTRICT, on update NO ACTION)
- `review_id` -> `assessment.current_review_id` (on delete RESTRICT, on update NO ACTION)
- `assessment_id` -> `assessment.assessment_id` (on delete RESTRICT, on update NO ACTION)
- `assignment_id` -> `assessment.assignment_id` (on delete RESTRICT, on update NO ACTION)

### `assessment_snapshot`

Frozen panel/profile content referenced by an assessment.

| Column | Type | Not null | Default | Key |
| --- | --- | --- | --- | --- |
| `snapshot_id` | VARCHAR(36) | yes | - | PK |
| `patient_id` | VARCHAR(36) | yes | - |  |
| `health_profile_id` | VARCHAR(36) | yes | - |  |
| `panel_id` | VARCHAR(64) | yes | - |  |
| `panel_version` | VARCHAR(16) | yes | - |  |
| `panel_contract_sha256` | VARCHAR(64) | yes | - |  |
| `schema_version` | VARCHAR(32) | yes | - |  |
| `schema_sha256` | VARCHAR(64) | yes | - |  |
| `source_contract_version` | VARCHAR(32) | yes | - |  |
| `source_kind` | VARCHAR(48) | yes | - |  |
| `snapshot_json` | JSON | yes | - |  |
| `snapshot_sha256` | VARCHAR(64) | yes | - |  |
| `created_at` | VARCHAR(32) | yes | - |  |

Foreign keys:

- `health_profile_id` -> `health_profile.health_profile_id` (on delete RESTRICT, on update NO ACTION)
- `patient_id` -> `health_profile.patient_id` (on delete RESTRICT, on update NO ACTION)
- `patient_id` -> `patient_profile.patient_id` (on delete RESTRICT, on update NO ACTION)

### `audit_event`

C1 security/business audit trail.

| Column | Type | Not null | Default | Key |
| --- | --- | --- | --- | --- |
| `audit_record_id` | VARCHAR(36) | yes | - | PK |
| `observation_record_id` | VARCHAR(36) | yes | - |  |
| `event_id` | VARCHAR(36) | yes | - |  |
| `event_type` | VARCHAR(64) | yes | - |  |
| `path` | VARCHAR(128) | yes | - |  |
| `request_id` | VARCHAR(36) | yes | - |  |
| `payload_sha256` | VARCHAR(64) | yes | - |  |
| `recorded_at` | VARCHAR(40) | yes | - |  |

Foreign keys:

- `observation_record_id` -> `monitoring_observation.record_id` (on delete RESTRICT, on update NO ACTION)

### `consent_record`

Synthetic-demo consent, revocable per patient.

| Column | Type | Not null | Default | Key |
| --- | --- | --- | --- | --- |
| `consent_id` | VARCHAR(36) | yes | - | PK |
| `patient_id` | VARCHAR(36) | yes | - |  |
| `kind` | VARCHAR(32) | yes | - |  |
| `scope` | VARCHAR(48) | yes | - |  |
| `acknowledged_at` | VARCHAR(32) | yes | - |  |
| `revoked_at` | VARCHAR(32) | no | - |  |
| `revoked_reason` | VARCHAR(64) | no | - |  |
| `contract_version` | VARCHAR(64) | yes | - |  |

Foreign keys:

- `patient_id` -> `patient_profile.patient_id` (on delete RESTRICT, on update NO ACTION)

### `doctor_patient_assignment`

The doctor <-> patient link both parties act on.

| Column | Type | Not null | Default | Key |
| --- | --- | --- | --- | --- |
| `assignment_id` | VARCHAR(36) | yes | - | PK |
| `doctor_id` | VARCHAR(36) | yes | - |  |
| `patient_id` | VARCHAR(36) | yes | - |  |
| `assigned_at` | VARCHAR(32) | yes | - |  |
| `revoked_at` | VARCHAR(32) | no | - |  |
| `revoked_by_user_id` | VARCHAR(36) | no | - |  |
| `revoked_by_role` | VARCHAR(16) | no | - |  |
| `reason_code` | VARCHAR(64) | no | - |  |

Foreign keys:

- `revoked_by_user_id` -> `user_account.user_id` (on delete RESTRICT, on update NO ACTION)
- `patient_id` -> `patient_profile.patient_id` (on delete RESTRICT, on update NO ACTION)
- `doctor_id` -> `doctor_profile.doctor_id` (on delete RESTRICT, on update NO ACTION)

### `doctor_profile`

Doctor identity that owns visits, invitations and assignments.

| Column | Type | Not null | Default | Key |
| --- | --- | --- | --- | --- |
| `doctor_id` | VARCHAR(36) | yes | - | PK |
| `user_id` | VARCHAR(36) | yes | - |  |
| `display_name` | VARCHAR(128) | yes | - |  |
| `active` | BOOLEAN | yes | - |  |
| `created_at` | VARCHAR(32) | yes | - |  |

Foreign keys:

- `user_id` -> `user_account.user_id` (on delete RESTRICT, on update NO ACTION)

### `document_acknowledgement`

Doctor acknowledgement of an exactly bound document.

| Column | Type | Not null | Default | Key |
| --- | --- | --- | --- | --- |
| `acknowledgement_id` | VARCHAR(36) | yes | - | PK |
| `assignment_id` | VARCHAR(36) | yes | - |  |
| `assessment_id` | VARCHAR(36) | yes | - |  |
| `document_id` | VARCHAR(36) | yes | - |  |
| `binding_id` | VARCHAR(36) | yes | - |  |
| `extraction_id` | VARCHAR(36) | no | - |  |
| `extraction_version` | INTEGER | no | - |  |
| `extraction_event_id` | VARCHAR(36) | yes | - |  |
| `actor_user_id` | VARCHAR(36) | yes | - |  |
| `acknowledged_at` | VARCHAR(32) | yes | - |  |
| `idempotency_key_hash` | VARCHAR(64) | yes | - |  |

Foreign keys:

- `actor_user_id` -> `user_account.user_id` (on delete RESTRICT, on update NO ACTION)
- `extraction_event_id` -> `extraction_event.event_id` (on delete RESTRICT, on update NO ACTION)
- `extraction_id` -> `document_extraction.extraction_id` (on delete RESTRICT, on update NO ACTION)
- `document_id` -> `document_extraction.document_id` (on delete RESTRICT, on update NO ACTION)
- `extraction_version` -> `document_extraction.extraction_version` (on delete RESTRICT, on update NO ACTION)
- `assessment_id` -> `assessment_document.assessment_id` (on delete RESTRICT, on update NO ACTION)
- `binding_id` -> `assessment_document.binding_id` (on delete RESTRICT, on update NO ACTION)
- `assessment_id` -> `assessment.assessment_id` (on delete RESTRICT, on update NO ACTION)
- `assignment_id` -> `assessment.assignment_id` (on delete RESTRICT, on update NO ACTION)

### `document_extraction`

OCR/text extraction versions for one document.

| Column | Type | Not null | Default | Key |
| --- | --- | --- | --- | --- |
| `extraction_id` | VARCHAR(36) | yes | - | PK |
| `document_id` | VARCHAR(36) | yes | - |  |
| `extraction_version` | INTEGER | yes | - |  |
| `document_sha256` | VARCHAR(64) | yes | - |  |
| `extraction_mode` | VARCHAR(24) | yes | - |  |
| `template_id` | VARCHAR(64) | no | - |  |
| `template_version` | VARCHAR(16) | no | - |  |
| `engine_name` | VARCHAR(48) | yes | - |  |
| `engine_version` | VARCHAR(64) | yes | - |  |
| `extraction_status` | VARCHAR(32) | yes | - |  |
| `is_confirmed` | BOOLEAN | yes | - |  |
| `confirmed_values_sha256` | VARCHAR(64) | no | - |  |
| `extracted_text_bytes` | INTEGER | yes | - |  |
| `raw_text_sha256` | VARCHAR(64) | no | - |  |
| `raw_text_excerpt_json` | JSON | yes | - |  |
| `created_at` | VARCHAR(32) | yes | - |  |
| `confirmed_at` | VARCHAR(32) | no | - |  |
| `confirmed_envelope_json` | JSON | no | - |  |

Foreign keys:

- `document_id` -> `medical_document.document_id` (on delete RESTRICT, on update NO ACTION)

### `document_inflight_operation`

Guards concurrent document operations.

| Column | Type | Not null | Default | Key |
| --- | --- | --- | --- | --- |
| `inflight_id` | VARCHAR(36) | yes | - | PK |
| `replay_scope` | VARCHAR(16) | yes | - |  |
| `key_hash` | VARCHAR(64) | yes | - |  |
| `actor_binding` | VARCHAR(80) | yes | - |  |
| `operation` | VARCHAR(64) | yes | - |  |
| `target_ref` | VARCHAR(160) | yes | - |  |
| `request_fingerprint` | VARCHAR(64) | yes | - |  |
| `actor_user_id` | VARCHAR(36) | yes | - |  |
| `patient_id` | VARCHAR(36) | yes | - |  |
| `document_id` | VARCHAR(36) | yes | - |  |
| `state` | VARCHAR(16) | yes | - |  |
| `fence_token` | INTEGER | yes | - |  |
| `lease_owner` | VARCHAR(36) | yes | - |  |
| `lease_expires_at` | VARCHAR(32) | yes | - |  |
| `attempt_count` | INTEGER | yes | - |  |
| `failure_code` | VARCHAR(64) | no | - |  |
| `created_at` | VARCHAR(32) | yes | - |  |
| `updated_at` | VARCHAR(32) | yes | - |  |

Foreign keys:

- `document_id` -> `medical_document.document_id` (on delete RESTRICT, on update NO ACTION)
- `patient_id` -> `patient_profile.patient_id` (on delete RESTRICT, on update NO ACTION)
- `actor_user_id` -> `user_account.user_id` (on delete RESTRICT, on update NO ACTION)

### `durable_idempotency`

Durable Idempotency-Key replay store.

| Column | Type | Not null | Default | Key |
| --- | --- | --- | --- | --- |
| `replay_id` | VARCHAR(36) | yes | - | PK |
| `replay_scope` | VARCHAR(16) | yes | - |  |
| `key_hash` | VARCHAR(64) | yes | - |  |
| `actor_binding` | VARCHAR(96) | yes | - |  |
| `operation` | VARCHAR(96) | yes | - |  |
| `target_ref` | VARCHAR(64) | yes | - |  |
| `request_fingerprint` | VARCHAR(64) | yes | - |  |
| `secret_fingerprints_json` | JSON | yes | - |  |
| `response_public_json` | JSON | yes | - |  |
| `status_code` | INTEGER | yes | - |  |
| `created_at` | VARCHAR(32) | yes | - |  |
| `expires_at` | VARCHAR(32) | yes | - |  |
| `secret_disclosed` | BOOLEAN | yes | - |  |

### `extraction_event`

Extraction lifecycle events.

| Column | Type | Not null | Default | Key |
| --- | --- | --- | --- | --- |
| `event_id` | VARCHAR(36) | yes | - | PK |
| `document_id` | VARCHAR(36) | yes | - |  |
| `extraction_id` | VARCHAR(36) | no | - |  |
| `extraction_version` | INTEGER | no | - |  |
| `event_type` | VARCHAR(32) | yes | - |  |
| `actor_user_id` | VARCHAR(36) | yes | - |  |
| `actor_role` | VARCHAR(16) | yes | - |  |
| `field_diffs_json` | JSON | yes | - |  |
| `recorded_at` | VARCHAR(32) | yes | - |  |

Foreign keys:

- `actor_user_id` -> `user_account.user_id` (on delete RESTRICT, on update NO ACTION)
- `document_id` -> `medical_document.document_id` (on delete RESTRICT, on update NO ACTION)
- `extraction_id` -> `document_extraction.extraction_id` (on delete RESTRICT, on update NO ACTION)
- `document_id` -> `document_extraction.document_id` (on delete RESTRICT, on update NO ACTION)
- `extraction_version` -> `document_extraction.extraction_version` (on delete RESTRICT, on update NO ACTION)

### `extraction_field`

Per-field extracted values awaiting patient confirmation.

| Column | Type | Not null | Default | Key |
| --- | --- | --- | --- | --- |
| `field_record_id` | VARCHAR(36) | yes | - | PK |
| `extraction_id` | VARCHAR(36) | yes | - |  |
| `document_id` | VARCHAR(36) | yes | - |  |
| `field_name` | VARCHAR(64) | yes | - |  |
| `page_number` | INTEGER | yes | - |  |
| `region_json` | JSON | no | - |  |
| `raw_value_text` | VARCHAR(128) | no | - |  |
| `parsed_value_json` | JSON | no | - |  |
| `confirmed_value_json` | JSON | no | - |  |
| `unit` | VARCHAR(32) | no | - |  |
| `confidence` | FLOAT | no | - |  |
| `parse_status` | VARCHAR(32) | yes | - |  |
| `conflict_flag` | BOOLEAN | yes | - |  |
| `field_provenance` | VARCHAR(40) | yes | - |  |
| `confirmed_unit` | VARCHAR(32) | no | - |  |
| `missing_reason` | VARCHAR(32) | no | - |  |

Foreign keys:

- `document_id` -> `medical_document.document_id` (on delete RESTRICT, on update NO ACTION)
- `extraction_id` -> `document_extraction.extraction_id` (on delete RESTRICT, on update NO ACTION)
- `document_id` -> `document_extraction.document_id` (on delete RESTRICT, on update NO ACTION)

### `follow_up_message`

Educational, non-prescriptive doctor follow-ups.

| Column | Type | Not null | Default | Key |
| --- | --- | --- | --- | --- |
| `message_id` | VARCHAR(36) | yes | - | PK |
| `assessment_id` | VARCHAR(36) | yes | - |  |
| `assignment_id` | VARCHAR(36) | yes | - |  |
| `review_id` | VARCHAR(36) | yes | - |  |
| `author_user_id` | VARCHAR(36) | yes | - |  |
| `body` | VARCHAR(2000) | yes | - |  |
| `prescription_json` | JSON | no | - |  |
| `idempotency_key_hash` | VARCHAR(64) | yes | - |  |
| `created_at` | VARCHAR(32) | yes | - |  |

Foreign keys:

- `author_user_id` -> `user_account.user_id` (on delete RESTRICT, on update NO ACTION)
- `assessment_id` -> `assessment_review.assessment_id` (on delete RESTRICT, on update NO ACTION)
- `assignment_id` -> `assessment_review.assignment_id` (on delete RESTRICT, on update NO ACTION)
- `review_id` -> `assessment_review.review_id` (on delete RESTRICT, on update NO ACTION)

### `health_profile`

Immutable, versioned da_a2_resting_v1 panel values.

| Column | Type | Not null | Default | Key |
| --- | --- | --- | --- | --- |
| `health_profile_id` | VARCHAR(36) | yes | - | PK |
| `patient_id` | VARCHAR(36) | yes | - |  |
| `version_number` | INTEGER | yes | - |  |
| `status` | VARCHAR(24) | yes | - |  |
| `superseded_at` | VARCHAR(32) | no | - |  |
| `panel_id` | VARCHAR(64) | yes | - |  |
| `panel_version` | VARCHAR(16) | yes | - |  |
| `schema_version` | VARCHAR(32) | yes | - |  |
| `fields_json` | JSON | yes | - |  |
| `provenance_json` | JSON | yes | - |  |
| `profile_sha256` | VARCHAR(64) | yes | - |  |
| `actor_user_id` | VARCHAR(36) | yes | - |  |
| `created_at` | VARCHAR(32) | yes | - |  |

Foreign keys:

- `actor_user_id` -> `user_account.user_id` (on delete RESTRICT, on update NO ACTION)
- `patient_id` -> `patient_profile.patient_id` (on delete RESTRICT, on update NO ACTION)

### `identity_key_check`

Key-material fingerprint rows; a mismatch refuses startup.

| Column | Type | Not null | Default | Key |
| --- | --- | --- | --- | --- |
| `check_id` | VARCHAR(36) | yes | - | PK |
| `purpose` | VARCHAR(32) | yes | - |  |
| `key_id` | VARCHAR(64) | yes | - |  |
| `key_check_hash` | VARCHAR(64) | yes | - |  |
| `alg` | VARCHAR(32) | yes | - |  |
| `created_at` | VARCHAR(32) | yes | - |  |
| `activated_at` | VARCHAR(32) | yes | - |  |
| `retired_at` | VARCHAR(32) | no | - |  |

### `inference_attempt`

Inference attempt lifecycle; no attempt without an assessment.

| Column | Type | Not null | Default | Key |
| --- | --- | --- | --- | --- |
| `attempt_id` | VARCHAR(36) | yes | - | PK |
| `assessment_id` | VARCHAR(36) | yes | - |  |
| `generation` | INTEGER | yes | - |  |
| `attempt_idempotency_hash` | VARCHAR(64) | yes | - |  |
| `worker_id` | VARCHAR(64) | yes | - |  |
| `fence_token` | VARCHAR(64) | yes | - |  |
| `state` | VARCHAR(36) | yes | - |  |
| `reason_code` | VARCHAR(64) | no | - |  |
| `leased_at` | VARCHAR(32) | yes | - |  |
| `lease_until` | VARCHAR(32) | yes | - |  |
| `completed_at` | VARCHAR(32) | no | - |  |

Foreign keys:

- `assessment_id` -> `assessment.assessment_id` (on delete RESTRICT, on update NO ACTION)

### `inference_result`

Result rows. Insert is blocked by tr_result_insert_forbidden.

| Column | Type | Not null | Default | Key |
| --- | --- | --- | --- | --- |
| `result_id` | VARCHAR(36) | yes | - | PK |
| `assessment_id` | VARCHAR(36) | yes | - |  |
| `attempt_id` | VARCHAR(36) | yes | - |  |
| `generation` | INTEGER | yes | - |  |
| `snapshot_id` | VARCHAR(36) | yes | - |  |
| `snapshot_sha256` | VARCHAR(64) | yes | - |  |
| `schema_version` | VARCHAR(32) | yes | - |  |
| `panel_id` | VARCHAR(64) | yes | - |  |
| `panel_version` | VARCHAR(16) | yes | - |  |
| `panel_contract_sha256` | VARCHAR(64) | yes | - |  |
| `source_contract_version` | VARCHAR(32) | yes | - |  |
| `source_kind` | VARCHAR(48) | yes | - |  |
| `model_id` | VARCHAR(64) | yes | - |  |
| `model_version` | VARCHAR(32) | yes | - |  |
| `protocol_id` | VARCHAR(64) | yes | - |  |
| `execution_profile` | VARCHAR(48) | yes | - |  |
| `bundle_dir_name` | VARCHAR(128) | yes | - |  |
| `manifest_sha256` | VARCHAR(64) | yes | - |  |
| `source_sha256` | VARCHAR(64) | yes | - |  |
| `model_joblib_sha256` | VARCHAR(64) | yes | - |  |
| `preprocessing_json_sha256` | VARCHAR(64) | yes | - |  |
| `calibration_json_sha256` | VARCHAR(64) | yes | - |  |
| `shap_background_sha256` | VARCHAR(64) | yes | - |  |
| `evaluation_summary_sha256` | VARCHAR(64) | yes | - |  |
| `protocol_md_sha256` | VARCHAR(64) | yes | - |  |
| `serving_eligibility` | VARCHAR(32) | yes | - |  |
| `clinical_use_authorized` | BOOLEAN | yes | - |  |
| `raw_model_score` | FLOAT | yes | - |  |
| `raw_model_log_odds` | FLOAT | no | - |  |
| `calibrated_research_score` | FLOAT | yes | - |  |
| `calibrated_log_odds` | FLOAT | yes | - |  |
| `calibration_meta_json` | JSON | yes | - |  |
| `shap_json` | JSON | yes | - |  |
| `lime_status` | VARCHAR(32) | yes | - |  |
| `lime_json` | JSON | no | - |  |
| `lime_meta_json` | JSON | yes | - |  |
| `fold_dispersion_json` | JSON | yes | - |  |
| `limitations_json` | JSON | yes | - |  |
| `result_sha256` | VARCHAR(64) | yes | - |  |
| `published_at` | VARCHAR(32) | yes | - |  |

Foreign keys:

- `snapshot_id` -> `assessment_snapshot.snapshot_id` (on delete RESTRICT, on update NO ACTION)
- `assessment_id` -> `inference_attempt.assessment_id` (on delete RESTRICT, on update NO ACTION)
- `attempt_id` -> `inference_attempt.attempt_id` (on delete RESTRICT, on update NO ACTION)
- `generation` -> `inference_attempt.generation` (on delete RESTRICT, on update NO ACTION)
- `assessment_id` -> `assessment.assessment_id` (on delete RESTRICT, on update NO ACTION)
- `snapshot_id` -> `assessment.snapshot_id` (on delete RESTRICT, on update NO ACTION)

### `invitation_attempt`

Invitation creation idempotency/replay bookkeeping.

| Column | Type | Not null | Default | Key |
| --- | --- | --- | --- | --- |
| `attempt_id` | VARCHAR(36) | yes | - | PK |
| `invitation_id` | VARCHAR(36) | no | - |  |
| `bucket_key_hash` | VARCHAR(64) | yes | - |  |
| `outcome_code` | VARCHAR(32) | yes | - |  |
| `created_at` | VARCHAR(32) | yes | - |  |

Foreign keys:

- `invitation_id` -> `patient_invitation.invitation_id` (on delete RESTRICT, on update NO ACTION)

### `invitation_redemption`

One row per consumed invitation.

| Column | Type | Not null | Default | Key |
| --- | --- | --- | --- | --- |
| `redemption_id` | VARCHAR(36) | yes | - | PK |
| `invitation_id` | VARCHAR(36) | yes | - |  |
| `patient_id` | VARCHAR(36) | yes | - |  |
| `assignment_id` | VARCHAR(36) | yes | - |  |
| `redeemed_at` | VARCHAR(32) | yes | - |  |
| `flow` | VARCHAR(16) | yes | - |  |

Foreign keys:

- `assignment_id` -> `doctor_patient_assignment.assignment_id` (on delete RESTRICT, on update NO ACTION)
- `patient_id` -> `patient_profile.patient_id` (on delete RESTRICT, on update NO ACTION)
- `invitation_id` -> `patient_invitation.invitation_id` (on delete RESTRICT, on update NO ACTION)

### `login_attempt`

Rate-limit and lockout bookkeeping.

| Column | Type | Not null | Default | Key |
| --- | --- | --- | --- | --- |
| `attempt_id` | VARCHAR(36) | yes | - | PK |
| `bucket_kind` | VARCHAR(16) | yes | - |  |
| `bucket_key_hash` | VARCHAR(64) | yes | - |  |
| `outcome` | VARCHAR(16) | yes | - |  |
| `created_at` | VARCHAR(32) | yes | - |  |

### `medical_document`

Uploaded synthetic demo documents and their state.

| Column | Type | Not null | Default | Key |
| --- | --- | --- | --- | --- |
| `document_id` | VARCHAR(36) | yes | - | PK |
| `patient_id` | VARCHAR(36) | yes | - |  |
| `uploaded_by_user_id` | VARCHAR(36) | yes | - |  |
| `document_kind` | VARCHAR(48) | yes | - |  |
| `fixture_template_id` | VARCHAR(64) | yes | - |  |
| `fixture_file_sha256` | VARCHAR(64) | yes | - |  |
| `original_filename_sanitized` | VARCHAR(128) | yes | - |  |
| `declared_media_type` | VARCHAR(64) | yes | - |  |
| `byte_size` | INTEGER | yes | - |  |
| `page_count` | INTEGER | yes | - |  |
| `content_sha256` | VARCHAR(64) | no | - |  |
| `storage_key` | VARCHAR(160) | yes | - |  |
| `upload_status` | VARCHAR(24) | yes | - |  |
| `created_at` | VARCHAR(32) | yes | - |  |
| `pixel_width` | INTEGER | no | - |  |
| `pixel_height` | INTEGER | no | - |  |
| `staging_key` | VARCHAR(200) | no | - |  |
| `reclaim_at` | VARCHAR(32) | no | - |  |
| `validated_at` | VARCHAR(32) | no | - |  |

Foreign keys:

- `uploaded_by_user_id` -> `user_account.user_id` (on delete RESTRICT, on update NO ACTION)
- `patient_id` -> `patient_profile.patient_id` (on delete RESTRICT, on update NO ACTION)

### `monitoring_metric`

Legacy monitoring metrics.

| Column | Type | Not null | Default | Key |
| --- | --- | --- | --- | --- |
| `metric_record_id` | VARCHAR(36) | yes | - | PK |
| `observation_record_id` | VARCHAR(36) | yes | - |  |
| `ordinal` | INTEGER | yes | - |  |
| `metric_id` | VARCHAR(64) | yes | - |  |
| `value_json` | JSON | yes | - |  |
| `unit` | VARCHAR(32) | yes | - |  |
| `recorded_at` | VARCHAR(40) | no | - |  |
| `quality_note` | VARCHAR(200) | no | - |  |

Foreign keys:

- `observation_record_id` -> `monitoring_observation.record_id` (on delete RESTRICT, on update NO ACTION)

### `monitoring_observation`

Legacy monitoring observations (unchanged legacy path).

| Column | Type | Not null | Default | Key |
| --- | --- | --- | --- | --- |
| `record_id` | VARCHAR(36) | yes | - | PK |
| `observation_id` | VARCHAR(36) | yes | - |  |
| `request_id` | VARCHAR(36) | yes | - |  |
| `patient_ref` | VARCHAR(128) | yes | - |  |
| `consent_id` | VARCHAR(128) | yes | - |  |
| `observed_at` | VARCHAR(40) | yes | - |  |
| `source` | VARCHAR(32) | yes | - |  |
| `source_detail` | VARCHAR(200) | no | - |  |
| `recorded_at` | VARCHAR(40) | yes | - |  |

### `notification_record`

Patient notifications with version CAS.

| Column | Type | Not null | Default | Key |
| --- | --- | --- | --- | --- |
| `notification_id` | VARCHAR(36) | yes | - | PK |
| `recipient_user_id` | VARCHAR(36) | yes | - |  |
| `patient_id` | VARCHAR(36) | yes | - |  |
| `assessment_id` | VARCHAR(36) | yes | - |  |
| `review_id` | VARCHAR(36) | yes | - |  |
| `message_id` | VARCHAR(36) | no | - |  |
| `notification_type` | VARCHAR(48) | yes | - |  |
| `system_event_key` | VARCHAR(36) | no | - |  |
| `idempotency_key_hash` | VARCHAR(64) | yes | - |  |
| `delivery_state` | VARCHAR(16) | yes | - |  |
| `version` | INTEGER | yes | - |  |
| `created_at` | VARCHAR(32) | yes | - |  |
| `read_at` | VARCHAR(32) | no | - |  |

Foreign keys:

- `patient_id` -> `patient_profile.patient_id` (on delete RESTRICT, on update NO ACTION)
- `recipient_user_id` -> `user_account.user_id` (on delete RESTRICT, on update NO ACTION)
- `message_id` -> `follow_up_message.message_id` (on delete RESTRICT, on update NO ACTION)
- `assessment_id` -> `follow_up_message.assessment_id` (on delete RESTRICT, on update NO ACTION)
- `review_id` -> `follow_up_message.review_id` (on delete RESTRICT, on update NO ACTION)
- `assessment_id` -> `assessment_review.assessment_id` (on delete RESTRICT, on update NO ACTION)
- `review_id` -> `assessment_review.review_id` (on delete RESTRICT, on update NO ACTION)
- `assessment_id` -> `assessment.assessment_id` (on delete RESTRICT, on update NO ACTION)
- `patient_id` -> `assessment.patient_id` (on delete RESTRICT, on update NO ACTION)

### `patient_identity`

Blind canonical subject id; the raw identifier is never stored.

| Column | Type | Not null | Default | Key |
| --- | --- | --- | --- | --- |
| `identity_id` | VARCHAR(36) | yes | - | PK |
| `identifier_key_id` | VARCHAR(64) | yes | - |  |
| `identifier_hmac` | VARCHAR(64) | yes | - |  |
| `canonical_subject_id` | VARCHAR(64) | yes | - |  |
| `subject_label` | VARCHAR(32) | yes | - |  |
| `created_at` | VARCHAR(32) | yes | - |  |

### `patient_invitation`

Single-use invitation; only a hash of the access code is stored.

| Column | Type | Not null | Default | Key |
| --- | --- | --- | --- | --- |
| `invitation_id` | VARCHAR(36) | yes | - | PK |
| `visit_id` | VARCHAR(36) | yes | - |  |
| `issued_by_user_id` | VARCHAR(36) | yes | - |  |
| `token_verifier_sha256` | VARCHAR(64) | yes | - |  |
| `subject_identifier_hmac` | VARCHAR(64) | yes | - |  |
| `identifier_key_id` | VARCHAR(64) | yes | - |  |
| `issued_at` | VARCHAR(32) | yes | - |  |
| `expires_at` | VARCHAR(32) | yes | - |  |
| `consumed_at` | VARCHAR(32) | no | - |  |
| `revoked_at` | VARCHAR(32) | no | - |  |
| `attempt_count` | INTEGER | yes | - |  |
| `max_attempts` | INTEGER | yes | - |  |
| `revoked_reason` | VARCHAR(64) | no | - |  |

Foreign keys:

- `issued_by_user_id` -> `user_account.user_id` (on delete RESTRICT, on update NO ACTION)
- `visit_id` -> `verified_visit.visit_id` (on delete RESTRICT, on update NO ACTION)

### `patient_profile`

Patient account <-> identity <-> synthetic demo consent.

| Column | Type | Not null | Default | Key |
| --- | --- | --- | --- | --- |
| `patient_id` | VARCHAR(36) | yes | - | PK |
| `user_id` | VARCHAR(36) | yes | - |  |
| `patient_identity_id` | VARCHAR(36) | yes | - |  |
| `display_label` | VARCHAR(128) | yes | - |  |
| `created_at` | VARCHAR(32) | yes | - |  |

Foreign keys:

- `patient_identity_id` -> `patient_identity.identity_id` (on delete RESTRICT, on update NO ACTION)
- `user_id` -> `user_account.user_id` (on delete RESTRICT, on update NO ACTION)

### `session`

Bearer sessions; logout/refresh revoke rather than delete.

| Column | Type | Not null | Default | Key |
| --- | --- | --- | --- | --- |
| `session_id` | VARCHAR(36) | yes | - | PK |
| `user_id` | VARCHAR(36) | yes | - |  |
| `token_verifier_sha256` | VARCHAR(64) | yes | - |  |
| `session_key_id` | VARCHAR(64) | yes | - |  |
| `created_at` | VARCHAR(32) | yes | - |  |
| `expires_at` | VARCHAR(32) | yes | - |  |
| `last_seen_at` | VARCHAR(32) | yes | - |  |
| `revoked_at` | VARCHAR(32) | no | - |  |
| `revoked_reason` | VARCHAR(64) | no | - |  |

Foreign keys:

- `user_id` -> `user_account.user_id` (on delete RESTRICT, on update NO ACTION)

### `user_account`

Accounts and roles (admin / doctor / patient). Passwords are PBKDF2 hashes.

| Column | Type | Not null | Default | Key |
| --- | --- | --- | --- | --- |
| `user_id` | VARCHAR(36) | yes | - | PK |
| `email_norm` | VARCHAR(254) | yes | - |  |
| `role` | VARCHAR(16) | yes | - |  |
| `status` | VARCHAR(16) | yes | - |  |
| `password_alg` | VARCHAR(32) | yes | - |  |
| `password_version` | INTEGER | yes | - |  |
| `password_iterations` | INTEGER | yes | - |  |
| `password_salt_b64` | VARCHAR(64) | yes | - |  |
| `password_verifier_b64` | VARCHAR(64) | yes | - |  |
| `password_change_required` | BOOLEAN | yes | - |  |
| `status_reason_code` | VARCHAR(64) | no | - |  |
| `created_at` | VARCHAR(32) | yes | - |  |
| `password_changed_at` | VARCHAR(32) | no | - |  |
| `status_changed_at` | VARCHAR(32) | no | - |  |
| `last_login_at` | VARCHAR(32) | no | - |  |

### `verified_visit`

Doctor attestation of a prior in-person visit.

| Column | Type | Not null | Default | Key |
| --- | --- | --- | --- | --- |
| `visit_id` | VARCHAR(36) | yes | - | PK |
| `doctor_id` | VARCHAR(36) | yes | - |  |
| `visit_ref` | VARCHAR(128) | yes | - |  |
| `subject_identifier_hmac` | VARCHAR(64) | yes | - |  |
| `identifier_key_id` | VARCHAR(64) | yes | - |  |
| `subject_label` | VARCHAR(32) | yes | - |  |
| `asserted_visit_at` | VARCHAR(32) | yes | - |  |
| `attested_at` | VARCHAR(32) | yes | - |  |
| `attestation_code` | VARCHAR(64) | yes | - |  |
| `note_code` | VARCHAR(64) | no | - |  |

Foreign keys:

- `doctor_id` -> `doctor_profile.doctor_id` (on delete RESTRICT, on update NO ACTION)

### `workflow_audit_event`

C3 workflow audit trail.

| Column | Type | Not null | Default | Key |
| --- | --- | --- | --- | --- |
| `audit_id` | VARCHAR(36) | yes | - | PK |
| `event_type` | VARCHAR(48) | yes | - |  |
| `actor_user_id` | VARCHAR(36) | no | - |  |
| `subject_type` | VARCHAR(40) | yes | - |  |
| `subject_id` | VARCHAR(36) | no | - |  |
| `request_id` | VARCHAR(36) | no | - |  |
| `code` | VARCHAR(48) | no | - |  |
| `outcome` | VARCHAR(16) | yes | - |  |
| `payload_sha256` | VARCHAR(64) | yes | - |  |
| `recorded_at` | VARCHAR(32) | yes | - |  |

## Integrity triggers

Triggers are the enforcement layer: they are why the API can promise that
clinical rows are append-only and why a result row cannot be inserted while
real-model activation is unauthorized.

| Trigger | Table | Effect (verbatim) |
| --- | --- | --- |
| `tr_assessment_document_insert_guard` | `assessment_document` | `CREATE TRIGGER tr_assessment_document_insert_guard BEFORE INSERT ON assessment_document FOR EACH ROW WHEN NOT EXISTS ( SELECT 1 FROM assessment a JOIN assessment_snapshot s ON s.snapshot_id = a.snapshot_id JOIN json_each(s.snapshot_json, '$.attached_documents') AS descriptor JOIN medical_document d ON d.document_id = NEW.document_id AND d.patient_id = NEW.patient_id WHERE a.assessment_id = NEW.assessment_id AND a.patient_id = NEW.patient_id AND a.status = 'INPUT_VALIDATED' AND a.reason_code IS NULL AND a.active_attempt_id IS NULL AND a.current_result_id IS NULL AND a.current_generation = 0 AND NOT EXISTS ( SELECT 1 FROM inference_attempt i WHERE i.assessment_id = a.assessment_id ) AND EXISTS ( SELECT 1 FROM doctor_patient_assignment p WHERE p.assignment_id = a.assignment_id AND p.patient_id = a.patient_id AND p.revoked_at IS NULL ) AND EXISTS ( SELECT 1 FROM consent_record c WHERE c.consent_id = a.consent_id AND c.patient_id = a.patient_id AND c.kind = 'synthetic_demo' AND c.scope = 'patient_wide_synthetic_demo' AND c.contract_version = 'term1-c1-v1' AND c.revoked_at IS NULL ) AND json_extract(descriptor.value, '$.binding_id') = NEW.binding_id AND json_extract(descriptor.value, '$.document_id') = NEW.document_id AND json_extract(descriptor.value, '$.document_sha256_at_bind') = NEW.document_sha256_at_bind AND json_extract(descriptor.value, '$.attachment_role') = NEW.attachment_role AND json_extract(descriptor.value, '$.extraction_id') IS NEW.extraction_id AND json_extract(descriptor.value, '$.extraction_version') IS NEW.extraction_version AND d.upload_status = 'STORED' AND d.content_sha256 = NEW.document_sha256_at_bind AND d.fixture_file_sha256 = d.content_sha256 AND ( (d.document_kind = 'RESTING_CARDIAC_DEMO_REPORT' AND NEW.attachment_role IN ('SUPPORTING_REPORT','OCR_SOURCE_REPORT')) OR (d.document_kind = 'UNRELATED_LAB_DEMO_REPORT' AND NEW.attachment_role = 'UNRELATED_LAB_ATTACHMENT') ) AND ( (NEW.attachment_role = 'OCR_SOURCE_REPORT' AND s.source_kind = 'synthetic_demo_ocr_confirmed' AND json_type(descriptor.value, '$.extraction_confirmed_at') = 'text' AND json_type(descriptor.value, '$.confirmed_values_sha256') = 'text' AND EXISTS ( SELECT 1 FROM document_extraction x WHERE x.extraction_id = NEW.extraction_id AND x.document_id = NEW.document_id AND x.extraction_version = NEW.extraction_version AND x.is_confirmed = 1 AND x.extraction_status = 'CONFIRMED_BY_PATIENT' AND x.template_id = 'CAI-DEMO-RESTING-CARDIAC-REPORT-V1' AND x.document_sha256 = NEW.document_sha256_at_bind AND x.confirmed_at = json_extract( descriptor.value, '$.extraction_confirmed_at' ) AND x.confirmed_values_sha256 = json_extract( descriptor.value, '$.confirmed_values_sha256' ) AND x.confirmed_envelope_json IS NOT NULL )) OR (NEW.attachment_role != 'OCR_SOURCE_REPORT' AND NEW.extraction_id IS NULL AND NEW.extraction_version IS NULL AND json_type(descriptor.value, '$.extraction_confirmed_at') = 'null' AND json_type(descriptor.value, '$.confirmed_values_sha256') = 'null') ) ) BEGIN SELECT RAISE(ABORT, 'assessment_document_insert_forbidden'); END` |
| `tr_assessment_document_no_delete` | `assessment_document` | `CREATE TRIGGER tr_assessment_document_no_delete BEFORE DELETE ON assessment_document BEGIN SELECT RAISE(ABORT, 'assessment_document_delete_forbidden'); END` |
| `tr_assessment_document_no_update` | `assessment_document` | `CREATE TRIGGER tr_assessment_document_no_update BEFORE UPDATE ON assessment_document BEGIN SELECT RAISE(ABORT, 'assessment_document_update_forbidden'); END` |
| `tr_assessment_no_delete` | `assessment` | `CREATE TRIGGER tr_assessment_no_delete BEFORE DELETE ON assessment FOR EACH ROW BEGIN SELECT RAISE(ABORT, 'assessment_delete_forbidden'); END` |
| `tr_assessment_pointer_insert` | `assessment` | `CREATE TRIGGER tr_assessment_pointer_insert BEFORE INSERT ON assessment FOR EACH ROW WHEN NEW.status NOT IN ('DRAFT','INPUT_VALIDATED') OR NEW.reason_code IS NOT NULL OR NEW.active_attempt_id IS NOT NULL OR NEW.current_result_id IS NOT NULL OR NEW.current_generation != 0 OR NEW.review_state != 'NOT_REVIEWED' OR NEW.review_version != 0 BEGIN SELECT RAISE(ABORT, 'assessment_pointer_invalid'); END` |
| `tr_assessment_pointer_update` | `assessment` | `CREATE TRIGGER tr_assessment_pointer_update BEFORE UPDATE ON assessment FOR EACH ROW WHEN NEW.assessment_id != OLD.assessment_id OR NEW.patient_id != OLD.patient_id OR NEW.health_profile_id != OLD.health_profile_id OR NEW.snapshot_id != OLD.snapshot_id OR NEW.assignment_id != OLD.assignment_id OR NEW.consent_id != OLD.consent_id OR NEW.reassessment_of_id IS NOT OLD.reassessment_of_id OR NEW.reassessment_reason IS NOT OLD.reassessment_reason OR NEW.panel_id != OLD.panel_id OR NEW.panel_version != OLD.panel_version OR NEW.source_contract_version != OLD.source_contract_version OR NEW.source_kind != OLD.source_kind OR NEW.stage_complete != OLD.stage_complete OR NEW.created_at IS NOT OLD.created_at OR NOT ( (NEW.review_state IS OLD.review_state AND NEW.review_version = OLD.review_version AND NEW.current_review_id IS OLD.current_review_id) OR (OLD.review_state = 'NOT_REVIEWED' AND OLD.review_version = 0 AND OLD.current_review_id IS NULL AND NEW.review_state IN ('ACCEPTED','REJECTED','REASSESSMENT_REQUESTED') AND NEW.review_version = 1 AND NEW.current_review_id IS NOT NULL AND EXISTS ( SELECT 1 FROM assessment_review r WHERE r.review_id = NEW.current_review_id AND r.assessment_id = NEW.assessment_id AND r.assignment_id = NEW.assignment_id AND r.decision = NEW.review_state )) ) OR NEW.current_generation < OLD.current_generation OR (NEW.active_attempt_id IS NOT NULL AND NOT EXISTS ( SELECT 1 FROM inference_attempt a WHERE a.attempt_id = NEW.active_attempt_id AND a.assessment_id = NEW.assessment_id AND a.generation = NEW.current_generation AND a.state = 'INFERENCE_RUNNING' )) OR (NEW.current_result_id IS NOT NULL AND NOT EXISTS ( SELECT 1 FROM inference_result r JOIN assessment_snapshot s ON s.snapshot_id = NEW.snapshot_id WHERE r.result_id = NEW.current_result_id AND r.assessment_id = NEW.assessment_id AND r.snapshot_id = NEW.snapshot_id AND r.generation = NEW.current_generation AND r.snapshot_sha256 = s.snapshot_sha256 AND r.attempt_id = ( SELECT a.attempt_id FROM inference_attempt a WHERE a.assessment_id = NEW.assessment_id AND a.generation = NEW.current_generation ) )) OR NOT ( (NEW.status = OLD.status AND NEW.reason_code IS OLD.reason_code AND NEW.active_attempt_id IS OLD.active_attempt_id AND NEW.current_generation = OLD.current_generation AND NEW.current_result_id IS OLD.current_result_id) OR (OLD.status = 'DRAFT' AND NEW.status = 'INPUT_VALIDATED' AND NEW.reason_code IS NULL AND NEW.active_attempt_id IS NULL AND NEW.current_generation = OLD.current_generation AND NEW.current_result_id IS NULL) OR (OLD.status = 'INPUT_VALIDATED' AND NEW.status = 'INFERENCE_RUNNING' AND NEW.reason_code IS NULL AND NEW.active_attempt_id IS NOT NULL AND NEW.current_generation = OLD.current_generation AND NEW.current_result_id IS NULL AND EXISTS ( SELECT 1 FROM doctor_patient_assignment a WHERE a.assignment_id = NEW.assignment_id AND a.patient_id = NEW.patient_id AND a.revoked_at IS NULL ) AND EXISTS ( SELECT 1 FROM consent_record c WHERE c.consent_id = NEW.consent_id AND c.patient_id = NEW.patient_id AND c.revoked_at IS NULL AND c.kind = 'synthetic_demo' AND c.scope = 'patient_wide_synthetic_demo' AND c.contract_version = 'term1-c1-v1' )) OR (OLD.status = 'INFERENCE_RUNNING' AND NEW.status = 'INFERENCE_SUCCEEDED' AND NEW.reason_code IS NULL AND OLD.active_attempt_id IS NOT NULL AND NEW.active_attempt_id IS NULL AND NEW.current_generation = OLD.current_generation AND NEW.current_result_id IS NOT NULL AND EXISTS ( SELECT 1 FROM inference_attempt a WHERE a.attempt_id = OLD.active_attempt_id AND a.assessment_id = OLD.assessment_id AND a.generation = OLD.current_generation AND a.state = 'INFERENCE_RUNNING' AND a.lease_until > NEW.updated_at ) AND EXISTS ( SELECT 1 FROM inference_result r JOIN assessment_snapshot s ON s.snapshot_id = NEW.snapshot_id WHERE r.result_id = NEW.current_result_id AND r.assessment_id = NEW.assessment_id AND r.attempt_id = OLD.active_attempt_id AND r.snapshot_id = NEW.snapshot_id AND r.generation = NEW.current_generation AND r.snapshot_sha256 = s.snapshot_sha256 AND r.schema_version = 'term1.c2.result/v1' AND r.panel_id = NEW.panel_id AND r.panel_version = NEW.panel_version AND r.panel_contract_sha256 = s.panel_contract_sha256 AND r.source_contract_version = NEW.source_contract_version AND r.source_kind = NEW.source_kind ) AND EXISTS ( SELECT 1 FROM doctor_patient_assignment a WHERE a.assignment_id = NEW.assignment_id AND a.patient_id = NEW.patient_id AND a.revoked_at IS NULL ) AND EXISTS ( SELECT 1 FROM consent_record c WHERE c.consent_id = NEW.consent_id AND c.patient_id = NEW.patient_id AND c.revoked_at IS NULL AND c.kind = 'synthetic_demo' AND c.scope = 'patient_wide_synthetic_demo' AND c.contract_version = 'term1-c1-v1' )) OR (OLD.status = 'INFERENCE_RUNNING' AND NEW.status IN ('INFERENCE_ABSTAINED','INFERENCE_UNAVAILABLE','INFERENCE_ERROR') AND OLD.active_attempt_id IS NOT NULL AND NEW.active_attempt_id IS NULL AND NEW.current_result_id IS NULL AND EXISTS ( SELECT 1 FROM inference_attempt a WHERE a.attempt_id = OLD.active_attempt_id AND a.assessment_id = OLD.assessment_id AND a.generation = OLD.current_generation AND a.state = 'INFERENCE_RUNNING' AND a.lease_until > NEW.updated_at ) AND NEW.current_generation = OLD.current_generation AND ( (NEW.status = 'INFERENCE_UNAVAILABLE' AND ((NEW.reason_code = 'real_ai_not_authorized' AND EXISTS ( SELECT 1 FROM doctor_patient_assignment a WHERE a.assignment_id = NEW.assignment_id AND a.patient_id = NEW.patient_id AND a.revoked_at IS NULL ) AND EXISTS ( SELECT 1 FROM consent_record c WHERE c.consent_id = NEW.consent_id AND c.patient_id = NEW.patient_id AND c.revoked_at IS NULL AND c.kind = 'synthetic_demo' AND c.scope = 'patient_wide_synthetic_demo' AND c.contract_version = 'term1-c1-v1' )) OR (NEW.reason_code = 'authorization_withdrawn' AND (NOT EXISTS ( SELECT 1 FROM doctor_patient_assignment a WHERE a.assignment_id = NEW.assignment_id AND a.patient_id = NEW.patient_id AND a.revoked_at IS NULL ) OR NOT EXISTS ( SELECT 1 FROM consent_record c WHERE c.consent_id = NEW.consent_id AND c.patient_id = NEW.patient_id AND c.revoked_at IS NULL AND c.kind = 'synthetic_demo' AND c.scope = 'patient_wide_synthetic_demo' AND c.contract_version = 'term1-c1-v1' )))) OR (NEW.status = 'INFERENCE_ABSTAINED' AND NEW.reason_code = 'optional_panel_field_missing' AND NEW.stage_complete = 0 AND EXISTS ( SELECT 1 FROM doctor_patient_assignment a WHERE a.assignment_id = NEW.assignment_id AND a.patient_id = NEW.patient_id AND a.revoked_at IS NULL ) AND EXISTS ( SELECT 1 FROM consent_record c WHERE c.consent_id = NEW.consent_id AND c.patient_id = NEW.patient_id AND c.revoked_at IS NULL AND c.kind = 'synthetic_demo' AND c.scope = 'patient_wide_synthetic_demo' AND c.contract_version = 'term1-c1-v1' )) OR (NEW.status = 'INFERENCE_ERROR' AND NEW.reason_code IN ('worker_error','malformed_worker_response', 'artifact_integrity_failed') AND EXISTS ( SELECT 1 FROM doctor_patient_assignment a WHERE a.assignment_id = NEW.assignment_id AND a.patient_id = NEW.patient_id AND a.revoked_at IS NULL ) AND EXISTS ( SELECT 1 FROM consent_record c WHERE c.consent_id = NEW.consent_id AND c.patient_id = NEW.patient_id AND c.revoked_at IS NULL AND c.kind = 'synthetic_demo' AND c.scope = 'patient_wide_synthetic_demo' AND c.contract_version = 'term1-c1-v1' )) ))) OR (OLD.status = 'INFERENCE_RUNNING' AND NEW.status IN ('INFERENCE_ERROR','INFERENCE_UNAVAILABLE') AND NEW.current_generation = OLD.current_generation + 1 AND OLD.active_attempt_id IS NOT NULL AND NEW.active_attempt_id IS NULL AND NEW.current_result_id IS NULL AND EXISTS ( SELECT 1 FROM inference_attempt a WHERE a.attempt_id = OLD.active_attempt_id AND a.assessment_id = OLD.assessment_id AND a.generation = OLD.current_generation AND a.state = 'INFERENCE_RUNNING' AND a.lease_until <= NEW.updated_at ) AND ((NEW.status = 'INFERENCE_ERROR' AND NEW.reason_code = 'lease_expired' AND EXISTS ( SELECT 1 FROM doctor_patient_assignment a WHERE a.assignment_id = NEW.assignment_id AND a.patient_id = NEW.patient_id AND a.revoked_at IS NULL ) AND EXISTS ( SELECT 1 FROM consent_record c WHERE c.consent_id = NEW.consent_id AND c.patient_id = NEW.patient_id AND c.revoked_at IS NULL AND c.kind = 'synthetic_demo' AND c.scope = 'patient_wide_synthetic_demo' AND c.contract_version = 'term1-c1-v1' )) OR (NEW.status = 'INFERENCE_UNAVAILABLE' AND NEW.reason_code = 'authorization_withdrawn' AND (NOT EXISTS ( SELECT 1 FROM doctor_patient_assignment a WHERE a.assignment_id = NEW.assignment_id AND a.patient_id = NEW.patient_id AND a.revoked_at IS NULL ) OR NOT EXISTS ( SELECT 1 FROM consent_record c WHERE c.consent_id = NEW.consent_id AND c.patient_id = NEW.patient_id AND c.revoked_at IS NULL AND c.kind = 'synthetic_demo' AND c.scope = 'patient_wide_synthetic_demo' AND c.contract_version = 'term1-c1-v1' ))))) OR (OLD.status = 'INFERENCE_SUCCEEDED' AND NEW.status = 'PENDING_REVIEW' AND NEW.reason_code IS NULL AND NEW.active_attempt_id IS NULL AND NEW.current_generation = OLD.current_generation AND NEW.current_result_id IS OLD.current_result_id AND NEW.current_result_id IS NOT NULL AND EXISTS ( SELECT 1 FROM inference_result r JOIN inference_attempt a ON a.assessment_id = r.assessment_id AND a.attempt_id = r.attempt_id AND a.generation = r.generation WHERE r.result_id = NEW.current_result_id AND r.assessment_id = NEW.assessment_id AND r.snapshot_id = NEW.snapshot_id AND r.generation = NEW.current_generation AND a.state = 'INFERENCE_SUCCEEDED' )) OR (OLD.status = 'INFERENCE_ERROR' AND NEW.status = 'INPUT_VALIDATED' AND NEW.reason_code IS NULL AND NEW.active_attempt_id IS NULL AND NEW.current_result_id IS NULL AND ((OLD.reason_code = 'lease_expired' AND NEW.current_generation = OLD.current_generation) OR (OLD.reason_code IN ('worker_error','malformed_worker_response', 'artifact_integrity_failed') AND NEW.current_generation = OLD.current_generation + 1)) AND EXISTS ( SELECT 1 FROM doctor_patient_assignment a WHERE a.assignment_id = NEW.assignment_id AND a.patient_id = NEW.patient_id AND a.revoked_at IS NULL ) AND EXISTS ( SELECT 1 FROM consent_record c WHERE c.consent_id = NEW.consent_id AND c.patient_id = NEW.patient_id AND c.revoked_at IS NULL AND c.kind = 'synthetic_demo' AND c.scope = 'patient_wide_synthetic_demo' AND c.contract_version = 'term1-c1-v1' ))) BEGIN SELECT RAISE(ABORT, 'assessment_pointer_update_forbidden'); END` |
| `tr_assessment_review_insert_guard` | `assessment_review` | `CREATE TRIGGER tr_assessment_review_insert_guard BEFORE INSERT ON assessment_review FOR EACH ROW WHEN NOT EXISTS ( SELECT 1 FROM assessment a JOIN doctor_patient_assignment ap ON ap.assignment_id = a.assignment_id AND ap.patient_id = a.patient_id JOIN doctor_profile dp ON dp.doctor_id = ap.doctor_id JOIN user_account du ON du.user_id = dp.user_id JOIN consent_record c ON c.consent_id = a.consent_id AND c.patient_id = a.patient_id JOIN inference_result r ON r.result_id = a.current_result_id JOIN inference_attempt it ON it.assessment_id = r.assessment_id AND it.attempt_id = r.attempt_id AND it.generation = r.generation JOIN assessment_snapshot sn ON sn.snapshot_id = a.snapshot_id WHERE a.assessment_id = NEW.assessment_id AND a.assignment_id = NEW.assignment_id AND a.status = 'PENDING_REVIEW' AND a.review_state = 'NOT_REVIEWED' AND a.review_version = 0 AND a.current_review_id IS NULL AND a.current_result_id IS NOT NULL AND ap.revoked_at IS NULL AND dp.active = 1 AND du.role = 'doctor' AND du.status = 'ACTIVE' AND du.user_id = NEW.reviewer_user_id AND c.revoked_at IS NULL AND c.kind = 'synthetic_demo' AND c.scope = 'patient_wide_synthetic_demo' AND c.contract_version = 'term1-c1-v1' AND r.assessment_id = a.assessment_id AND r.snapshot_id = a.snapshot_id AND r.snapshot_sha256 = sn.snapshot_sha256 AND r.generation = a.current_generation AND r.schema_version = 'term1.c2.result/v1' AND r.serving_eligibility = 'RESEARCH_ONLY' AND r.clinical_use_authorized = 0 AND it.state = 'INFERENCE_SUCCEEDED' AND it.completed_at IS NOT NULL AND ((NEW.decision = 'ACCEPTED' AND NEW.reason_code = 'REVIEW_COMPLETE') OR (NEW.decision = 'REJECTED' AND NEW.reason_code IN ('OUT_OF_SCOPE','UNSUPPORTED_INPUT','DUPLICATE_OR_SUPERSEDED')) OR (NEW.decision = 'REASSESSMENT_REQUESTED' AND NEW.reason_code IN ('INPUT_CLARIFICATION_REQUESTED','DOCUMENT_CLARIFICATION_REQUESTED', 'UPDATED_INFORMATION_REQUESTED'))) ) BEGIN SELECT RAISE(ABORT, 'assessment_review_insert_forbidden'); END` |
| `tr_assessment_review_no_delete` | `assessment_review` | `CREATE TRIGGER tr_assessment_review_no_delete BEFORE DELETE ON assessment_review FOR EACH ROW BEGIN SELECT RAISE(ABORT, 'assessment_review_delete_forbidden'); END` |
| `tr_assessment_review_no_update` | `assessment_review` | `CREATE TRIGGER tr_assessment_review_no_update BEFORE UPDATE ON assessment_review FOR EACH ROW BEGIN SELECT RAISE(ABORT, 'assessment_review_update_forbidden'); END` |
| `tr_assessment_scope_insert` | `assessment` | `CREATE TRIGGER tr_assessment_scope_insert BEFORE INSERT ON assessment FOR EACH ROW WHEN NOT EXISTS ( SELECT 1 FROM doctor_patient_assignment a WHERE a.assignment_id = NEW.assignment_id AND a.patient_id = NEW.patient_id AND a.revoked_at IS NULL ) OR NOT EXISTS ( SELECT 1 FROM consent_record c WHERE c.consent_id = NEW.consent_id AND c.patient_id = NEW.patient_id AND c.kind = 'synthetic_demo' AND c.scope = 'patient_wide_synthetic_demo' AND c.contract_version = 'term1-c1-v1' AND c.revoked_at IS NULL ) OR (NEW.reassessment_of_id IS NOT NULL AND NOT EXISTS ( SELECT 1 FROM assessment p WHERE p.assessment_id = NEW.reassessment_of_id AND p.patient_id = NEW.patient_id AND p.assignment_id = NEW.assignment_id )) OR NOT EXISTS ( SELECT 1 FROM assessment_snapshot s JOIN health_profile h ON h.health_profile_id = s.health_profile_id AND h.patient_id = s.patient_id WHERE s.snapshot_id = NEW.snapshot_id AND s.patient_id = NEW.patient_id AND s.health_profile_id = NEW.health_profile_id AND s.panel_id = NEW.panel_id AND s.panel_version = NEW.panel_version AND s.source_contract_version = NEW.source_contract_version AND s.source_kind = NEW.source_kind AND s.schema_version = 'term1.c2.snapshot/v1' AND s.schema_sha256 = json_extract(s.snapshot_json, '$.schema_sha256') AND s.source_contract_version = json_extract(s.snapshot_json, '$.source_contract_version') AND s.source_kind = json_extract(s.snapshot_json, '$.source_kind') AND json_extract(s.snapshot_json, '$.assessment_id') = NEW.assessment_id AND json_extract(s.snapshot_json, '$.patient_id') = NEW.patient_id AND json_extract(s.snapshot_json, '$.assignment_id') = NEW.assignment_id AND json_extract(s.snapshot_json, '$.consent_id') = NEW.consent_id AND json_extract(s.snapshot_json, '$.health_profile_id') = NEW.health_profile_id AND json_extract(s.snapshot_json, '$.panel.panel_id') = s.panel_id AND json_extract(s.snapshot_json, '$.panel.panel_version') = s.panel_version AND json_extract(s.snapshot_json, '$.panel.panel_contract_sha256') = s.panel_contract_sha256 AND json_extract(s.snapshot_json, '$.provenance.health_profile_id') = h.health_profile_id AND json_extract(s.snapshot_json, '$.provenance.health_profile_sha256') = h.profile_sha256 AND h.status = 'COMPLETE' AND h.superseded_at IS NULL AND json_type(s.snapshot_json, '$.attached_documents') = 'array' AND json_array_length(s.snapshot_json, '$.attached_documents') <= 5 AND ( SELECT COUNT(*) FROM json_each(s.snapshot_json, '$.attached_documents') ) = ( SELECT COUNT(DISTINCT json_extract(a.value, '$.document_id')) FROM json_each(s.snapshot_json, '$.attached_documents') AS a ) AND ( SELECT COUNT(*) FROM json_each(s.snapshot_json, '$.attached_documents') ) = ( SELECT COUNT(DISTINCT json_extract(a.value, '$.binding_id')) FROM json_each(s.snapshot_json, '$.attached_documents') AS a ) AND NOT EXISTS ( SELECT 1 FROM json_each(s.snapshot_json, '$.attached_documents') AS a WHERE a.type != 'object' OR (SELECT COUNT(*) FROM json_each(a.value)) != 8 OR json_type(a.value, '$.binding_id') IS NOT 'text' OR json_type(a.value, '$.document_id') IS NOT 'text' OR json_type(a.value, '$.attachment_role') IS NOT 'text' OR json_type(a.value, '$.extraction_id') IS NULL OR json_type(a.value, '$.extraction_version') IS NULL OR json_type(a.value, '$.document_sha256_at_bind') IS NOT 'text' OR json_type(a.value, '$.extraction_confirmed_at') IS NULL OR json_type(a.value, '$.confirmed_values_sha256') IS NULL OR COALESCE(json_extract(a.value, '$.attachment_role'), '') NOT IN ( 'SUPPORTING_REPORT', 'OCR_SOURCE_REPORT', 'UNRELATED_LAB_ATTACHMENT' ) OR length(json_extract(a.value, '$.document_sha256_at_bind')) != 64 OR json_extract(a.value, '$.document_sha256_at_bind') GLOB '*[^0-9a-f]*' OR NOT EXISTS ( SELECT 1 FROM medical_document d WHERE d.document_id = json_extract(a.value, '$.document_id') AND d.patient_id = NEW.patient_id AND d.upload_status = 'STORED' AND d.content_sha256 = json_extract(a.value, '$.document_sha256_at_bind') AND d.fixture_file_sha256 = d.content_sha256 AND ( (d.document_kind = 'RESTING_CARDIAC_DEMO_REPORT' AND json_extract(a.value, '$.attachment_role') IN ( 'SUPPORTING_REPORT', 'OCR_SOURCE_REPORT' )) OR (d.document_kind = 'UNRELATED_LAB_DEMO_REPORT' AND json_extract(a.value, '$.attachment_role') = 'UNRELATED_LAB_ATTACHMENT') ) ) OR ( json_extract(a.value, '$.attachment_role') = 'OCR_SOURCE_REPORT' AND ( json_extract(s.snapshot_json, '$.source_kind') != 'synthetic_demo_ocr_confirmed' OR json_type(a.value, '$.extraction_id') IS NOT 'text' OR json_type(a.value, '$.extraction_version') IS NOT 'integer' OR json_extract(a.value, '$.extraction_version') < 1 OR json_type(a.value, '$.extraction_confirmed_at') IS NOT 'text' OR json_type(a.value, '$.confirmed_values_sha256') IS NOT 'text' OR NOT EXISTS ( SELECT 1 FROM document_extraction x WHERE x.extraction_id = json_extract(a.value, '$.extraction_id') AND x.document_id = json_extract(a.value, '$.document_id') AND x.extraction_version = json_extract(a.value, '$.extraction_version') AND x.is_confirmed = 1 AND x.extraction_status = 'CONFIRMED_BY_PATIENT' AND x.template_id = 'CAI-DEMO-RESTING-CARDIAC-REPORT-V1' AND x.document_sha256 = json_extract( a.value, '$.document_sha256_at_bind' ) AND x.confirmed_at = json_extract( a.value, '$.extraction_confirmed_at' ) AND x.confirmed_values_sha256 = json_extract( a.value, '$.confirmed_values_sha256' ) AND x.confirmed_envelope_json IS NOT NULL ) ) ) OR ( json_extract(a.value, '$.attachment_role') != 'OCR_SOURCE_REPORT' AND ( json_type(a.value, '$.extraction_id') IS NOT 'null' OR json_type(a.value, '$.extraction_version') IS NOT 'null' OR json_type(a.value, '$.extraction_confirmed_at') IS NOT 'null' OR json_type(a.value, '$.confirmed_values_sha256') IS NOT 'null' ) ) ) ) OR ((NEW.reassessment_of_id IS NULL) != (NEW.reassessment_reason IS NULL)) BEGIN SELECT RAISE(ABORT, 'assessment_scope_invalid'); END` |
| `tr_attempt_associate_assessment` | `inference_attempt` | `CREATE TRIGGER tr_attempt_associate_assessment AFTER INSERT ON inference_attempt FOR EACH ROW BEGIN UPDATE assessment SET status = 'INFERENCE_RUNNING', active_attempt_id = NEW.attempt_id, updated_at = NEW.leased_at WHERE assessment_id = NEW.assessment_id; END` |
| `tr_attempt_insert_guard` | `inference_attempt` | `CREATE TRIGGER tr_attempt_insert_guard BEFORE INSERT ON inference_attempt FOR EACH ROW WHEN NEW.state != 'INFERENCE_RUNNING' OR NEW.reason_code IS NOT NULL OR NEW.completed_at IS NOT NULL OR NEW.worker_id != 'disabled_stub' OR NOT EXISTS ( SELECT 1 FROM assessment s JOIN doctor_patient_assignment a ON a.assignment_id = s.assignment_id AND a.patient_id = s.patient_id JOIN consent_record c ON c.consent_id = s.consent_id AND c.patient_id = s.patient_id WHERE s.assessment_id = NEW.assessment_id AND s.status = 'INPUT_VALIDATED' AND s.active_attempt_id IS NULL AND s.current_result_id IS NULL AND s.current_generation = NEW.generation AND a.revoked_at IS NULL AND c.revoked_at IS NULL AND c.kind = 'synthetic_demo' AND c.scope = 'patient_wide_synthetic_demo' AND c.contract_version = 'term1-c1-v1' ) OR NOT EXISTS ( SELECT 1 FROM assessment a JOIN assessment_snapshot s ON s.snapshot_id = a.snapshot_id WHERE a.assessment_id = NEW.assessment_id AND ( SELECT COUNT(*) FROM json_each(s.snapshot_json, '$.attached_documents') ) = ( SELECT COUNT(*) FROM assessment_document b WHERE b.assessment_id = a.assessment_id ) AND NOT EXISTS ( SELECT 1 FROM json_each(s.snapshot_json, '$.attached_documents') AS descriptor WHERE NOT EXISTS ( SELECT 1 FROM assessment_document b WHERE b.assessment_id = a.assessment_id AND b.patient_id = a.patient_id AND b.binding_id = json_extract(descriptor.value, '$.binding_id') AND b.document_id = json_extract(descriptor.value, '$.document_id') AND b.document_sha256_at_bind = json_extract( descriptor.value, '$.document_sha256_at_bind' ) AND b.attachment_role = json_extract( descriptor.value, '$.attachment_role' ) AND b.extraction_id IS json_extract( descriptor.value, '$.extraction_id' ) AND b.extraction_version IS json_extract( descriptor.value, '$.extraction_version' ) ) ) AND NOT EXISTS ( SELECT 1 FROM assessment_document b WHERE b.assessment_id = a.assessment_id AND b.patient_id = a.patient_id AND NOT EXISTS ( SELECT 1 FROM json_each(s.snapshot_json, '$.attached_documents') AS descriptor WHERE b.binding_id = json_extract(descriptor.value, '$.binding_id') AND b.document_id = json_extract(descriptor.value, '$.document_id') AND b.document_sha256_at_bind = json_extract( descriptor.value, '$.document_sha256_at_bind' ) AND b.attachment_role = json_extract( descriptor.value, '$.attachment_role' ) AND b.extraction_id IS json_extract( descriptor.value, '$.extraction_id' ) AND b.extraction_version IS json_extract( descriptor.value, '$.extraction_version' ) ) ) ) BEGIN SELECT RAISE(ABORT, 'inference_attempt_insert_forbidden'); END` |
| `tr_attempt_no_delete` | `inference_attempt` | `CREATE TRIGGER tr_attempt_no_delete BEFORE DELETE ON inference_attempt FOR EACH ROW BEGIN SELECT RAISE(ABORT, 'inference_attempt_delete_forbidden'); END` |
| `tr_attempt_transition_guard` | `inference_attempt` | `CREATE TRIGGER tr_attempt_transition_guard BEFORE UPDATE ON inference_attempt FOR EACH ROW WHEN OLD.state != 'INFERENCE_RUNNING' OR NEW.attempt_id != OLD.attempt_id OR NEW.assessment_id != OLD.assessment_id OR NEW.generation != OLD.generation OR NEW.attempt_idempotency_hash != OLD.attempt_idempotency_hash OR NEW.worker_id != OLD.worker_id OR NEW.fence_token != OLD.fence_token OR NEW.leased_at != OLD.leased_at OR NEW.lease_until != OLD.lease_until OR (NEW.state != 'INFERENCE_RUNNING' AND EXISTS ( SELECT 1 FROM assessment s WHERE s.active_attempt_id = OLD.attempt_id )) OR NEW.state = 'INFERENCE_RUNNING' OR NEW.completed_at IS NULL OR NEW.completed_at < OLD.leased_at OR NOT ( (NEW.state = 'INFERENCE_SUCCEEDED' AND NEW.reason_code IS NULL AND EXISTS ( SELECT 1 FROM assessment s JOIN inference_result r ON r.result_id = s.current_result_id WHERE s.assessment_id = OLD.assessment_id AND s.status IN ('INFERENCE_SUCCEEDED','PENDING_REVIEW') AND s.active_attempt_id IS NULL AND s.current_generation = OLD.generation AND NEW.completed_at < OLD.lease_until AND r.assessment_id = OLD.assessment_id AND r.attempt_id = OLD.attempt_id AND r.generation = OLD.generation AND r.snapshot_id = s.snapshot_id )) OR (NEW.state IN ('INFERENCE_ABSTAINED','INFERENCE_UNAVAILABLE','INFERENCE_ERROR') AND NEW.reason_code IS NOT NULL AND EXISTS ( SELECT 1 FROM assessment s WHERE s.assessment_id = OLD.assessment_id AND s.status = NEW.state AND s.reason_code = NEW.reason_code AND s.active_attempt_id IS NULL AND s.current_result_id IS NULL AND (NEW.state != 'INFERENCE_ABSTAINED' OR s.stage_complete = 0) AND ((s.current_generation = OLD.generation AND NEW.completed_at < OLD.lease_until) OR (s.current_generation = OLD.generation + 1 AND NEW.completed_at >= OLD.lease_until AND NEW.reason_code IN ('lease_expired','authorization_withdrawn') AND NEW.state IN ('INFERENCE_ERROR','INFERENCE_UNAVAILABLE'))) ) AND ((NEW.state = 'INFERENCE_ABSTAINED' AND NEW.reason_code = 'optional_panel_field_missing') OR (NEW.state = 'INFERENCE_UNAVAILABLE' AND NEW.reason_code IN ('real_ai_not_authorized','authorization_withdrawn')) OR (NEW.state = 'INFERENCE_ERROR' AND NEW.reason_code IN ('lease_expired','worker_error', 'malformed_worker_response', 'artifact_integrity_failed')))) ) BEGIN SELECT RAISE(ABORT, 'inference_attempt_update_forbidden'); END` |
| `tr_doc_ack_no_delete` | `document_acknowledgement` | `CREATE TRIGGER tr_doc_ack_no_delete BEFORE DELETE ON document_acknowledgement FOR EACH ROW BEGIN SELECT RAISE(ABORT, 'document_ack_delete_forbidden'); END` |
| `tr_doc_ack_no_update` | `document_acknowledgement` | `CREATE TRIGGER tr_doc_ack_no_update BEFORE UPDATE ON document_acknowledgement FOR EACH ROW BEGIN SELECT RAISE(ABORT, 'document_ack_update_forbidden'); END` |
| `tr_doc_ack_scope_guard` | `document_acknowledgement` | `CREATE TRIGGER tr_doc_ack_scope_guard BEFORE INSERT ON document_acknowledgement FOR EACH ROW WHEN NOT EXISTS ( SELECT 1 FROM assessment a JOIN doctor_patient_assignment ap ON ap.assignment_id = a.assignment_id AND ap.patient_id = a.patient_id JOIN doctor_profile dp ON dp.doctor_id = ap.doctor_id JOIN user_account du ON du.user_id = dp.user_id JOIN consent_record c ON c.consent_id = a.consent_id AND c.patient_id = a.patient_id JOIN assessment_document b ON b.assessment_id = a.assessment_id AND b.binding_id = NEW.binding_id JOIN medical_document md ON md.document_id = b.document_id AND md.patient_id = b.patient_id WHERE a.assessment_id = NEW.assessment_id AND a.assignment_id = NEW.assignment_id AND a.patient_id = b.patient_id AND b.document_id = NEW.document_id AND b.extraction_id IS NEW.extraction_id AND b.extraction_version IS NEW.extraction_version AND NEW.actor_user_id = dp.user_id AND dp.active = 1 AND du.role = 'doctor' AND du.status = 'ACTIVE' AND ap.revoked_at IS NULL AND c.revoked_at IS NULL AND c.kind = 'synthetic_demo' AND c.scope = 'patient_wide_synthetic_demo' AND c.contract_version = 'term1-c1-v1' AND md.upload_status = 'STORED' AND md.content_sha256 = b.document_sha256_at_bind ) BEGIN SELECT RAISE(ABORT, 'document_ack_scope_invalid'); END` |
| `tr_document_extraction_no_delete` | `document_extraction` | `CREATE TRIGGER tr_document_extraction_no_delete BEFORE DELETE ON document_extraction BEGIN SELECT RAISE(ABORT, 'document_extraction_delete_forbidden'); END` |
| `tr_extraction_confirmed_immutable` | `document_extraction` | `CREATE TRIGGER tr_extraction_confirmed_immutable BEFORE UPDATE ON document_extraction BEGIN SELECT RAISE(ABORT, 'extraction_confirmed_immutable') WHERE OLD.is_confirmed = 1; END` |
| `tr_extraction_event_ack_guard` | `extraction_event` | `CREATE TRIGGER tr_extraction_event_ack_guard BEFORE INSERT ON extraction_event FOR EACH ROW WHEN NEW.event_type = 'DOCTOR_ACKNOWLEDGED' AND NOT EXISTS ( SELECT 1 FROM document_acknowledgement da JOIN assessment_document b ON b.assessment_id = da.assessment_id AND b.binding_id = da.binding_id WHERE da.extraction_event_id = NEW.event_id AND da.actor_user_id = NEW.actor_user_id AND da.document_id = NEW.document_id AND da.extraction_id IS NEW.extraction_id AND da.extraction_version IS NEW.extraction_version AND da.acknowledged_at = NEW.recorded_at AND b.document_id = NEW.document_id AND b.extraction_id IS NEW.extraction_id AND b.extraction_version IS NEW.extraction_version AND NEW.actor_role = 'DOCTOR' AND NEW.field_diffs_json = '{}' ) BEGIN SELECT RAISE(ABORT, 'doctor_ack_event_unbound'); END` |
| `tr_extraction_event_no_delete` | `extraction_event` | `CREATE TRIGGER tr_extraction_event_no_delete BEFORE DELETE ON extraction_event BEGIN SELECT RAISE(ABORT, 'extraction_event_delete_forbidden'); END` |
| `tr_extraction_event_no_update` | `extraction_event` | `CREATE TRIGGER tr_extraction_event_no_update BEFORE UPDATE ON extraction_event BEGIN SELECT RAISE(ABORT, 'extraction_event_update_forbidden'); END` |
| `tr_extraction_field_insert_guard` | `extraction_field` | `CREATE TRIGGER tr_extraction_field_insert_guard BEFORE INSERT ON extraction_field BEGIN SELECT RAISE(ABORT, 'extraction_field_parent_confirmed') WHERE (SELECT is_confirmed FROM document_extraction WHERE extraction_id = NEW.extraction_id AND document_id = NEW.document_id) = 1; SELECT RAISE(ABORT, 'extraction_field_insert_confirmed_forbidden') WHERE NEW.confirmed_value_json IS NOT NULL OR NEW.confirmed_unit IS NOT NULL; SELECT RAISE(ABORT, 'extraction_field_insert_provenance_forbidden') WHERE NEW.field_provenance NOT IN ('OCR_EXTRACTED_UNCONFIRMED','UNRELATED_NON_MODEL_FIELD'); END` |
| `tr_extraction_field_no_delete` | `extraction_field` | `CREATE TRIGGER tr_extraction_field_no_delete BEFORE DELETE ON extraction_field BEGIN SELECT RAISE(ABORT, 'extraction_field_delete_forbidden'); END` |
| `tr_extraction_field_update_guard` | `extraction_field` | `CREATE TRIGGER tr_extraction_field_update_guard BEFORE UPDATE ON extraction_field BEGIN SELECT RAISE(ABORT, 'extraction_field_confirmed_immutable') WHERE (SELECT is_confirmed FROM document_extraction WHERE extraction_id = OLD.extraction_id AND document_id = OLD.document_id) = 1; SELECT RAISE(ABORT, 'extraction_field_evidence_immutable') WHERE OLD.field_record_id IS NOT NEW.field_record_id OR OLD.extraction_id IS NOT NEW.extraction_id OR OLD.document_id IS NOT NEW.document_id OR OLD.field_name IS NOT NEW.field_name OR OLD.page_number IS NOT NEW.page_number OR OLD.region_json IS NOT NEW.region_json OR OLD.raw_value_text IS NOT NEW.raw_value_text OR OLD.parsed_value_json IS NOT NEW.parsed_value_json OR OLD.unit IS NOT NEW.unit OR OLD.confidence IS NOT NEW.confidence OR OLD.parse_status IS NOT NEW.parse_status OR OLD.conflict_flag IS NOT NEW.conflict_flag; SELECT RAISE(ABORT, 'extraction_field_provenance_forbidden') WHERE NEW.field_provenance NOT IN ('OCR_EXTRACTED_PATIENT_CONFIRMED','PATIENT_ENTERED_FROM_OCR_DRAFT'); END` |
| `tr_follow_up_insert_guard` | `follow_up_message` | `CREATE TRIGGER tr_follow_up_insert_guard BEFORE INSERT ON follow_up_message FOR EACH ROW WHEN NOT EXISTS ( SELECT 1 FROM assessment_review rv JOIN assessment a ON a.assessment_id = rv.assessment_id JOIN doctor_patient_assignment ap ON ap.assignment_id = a.assignment_id AND ap.patient_id = a.patient_id JOIN doctor_profile dp ON dp.doctor_id = ap.doctor_id JOIN user_account du ON du.user_id = dp.user_id JOIN consent_record c ON c.consent_id = a.consent_id AND c.patient_id = a.patient_id JOIN inference_result r ON r.result_id = a.current_result_id JOIN inference_attempt it ON it.assessment_id = r.assessment_id AND it.attempt_id = r.attempt_id AND it.generation = r.generation JOIN assessment_snapshot sn ON sn.snapshot_id = a.snapshot_id WHERE rv.review_id = NEW.review_id AND rv.assessment_id = NEW.assessment_id AND rv.assignment_id = NEW.assignment_id AND rv.reviewer_user_id = NEW.author_user_id AND rv.decision IN ('ACCEPTED','REASSESSMENT_REQUESTED') AND a.current_review_id = rv.review_id AND a.review_state = rv.decision AND a.review_version = 1 AND a.status = 'PENDING_REVIEW' AND a.current_result_id IS NOT NULL AND ap.revoked_at IS NULL AND dp.active = 1 AND du.role = 'doctor' AND du.status = 'ACTIVE' AND c.revoked_at IS NULL AND c.kind = 'synthetic_demo' AND c.scope = 'patient_wide_synthetic_demo' AND c.contract_version = 'term1-c1-v1' AND r.assessment_id = a.assessment_id AND r.snapshot_id = a.snapshot_id AND r.snapshot_sha256 = sn.snapshot_sha256 AND r.generation = a.current_generation AND r.schema_version = 'term1.c2.result/v1' AND r.serving_eligibility = 'RESEARCH_ONLY' AND r.clinical_use_authorized = 0 AND it.state = 'INFERENCE_SUCCEEDED' AND it.completed_at IS NOT NULL AND (NEW.prescription_json IS NULL OR ( json_valid(NEW.prescription_json) AND json_type(NEW.prescription_json) = 'object' AND json_array_length(NEW.prescription_json, '$.items') BETWEEN 1 AND 3 AND json_type(NEW.prescription_json, '$.items') = 'array' AND json_extract(NEW.prescription_json, '$.kind') = 'EDUCATIONAL_DEMO' AND (SELECT COUNT(*) FROM json_each(NEW.prescription_json)) = 2 AND NOT EXISTS ( SELECT 1 FROM json_each(NEW.prescription_json, '$.items') item WHERE item.type != 'text' OR item.value NOT IN ( 'REVIEW_FABRICATED_REPORT','PRACTICE_INPUT_COMPLETENESS', 'DISCUSS_DEMO_LIMITATIONS','PREPARE_DEMO_FOLLOW_UP_QUESTIONS' ) ) AND (SELECT COUNT(DISTINCT item.value) FROM json_each(NEW.prescription_json, '$.items') item) = json_array_length(NEW.prescription_json, '$.items') )) ) BEGIN SELECT RAISE(ABORT, 'follow_up_insert_forbidden'); END` |
| `tr_follow_up_no_delete` | `follow_up_message` | `CREATE TRIGGER tr_follow_up_no_delete BEFORE DELETE ON follow_up_message FOR EACH ROW BEGIN SELECT RAISE(ABORT, 'follow_up_delete_forbidden'); END` |
| `tr_follow_up_no_update` | `follow_up_message` | `CREATE TRIGGER tr_follow_up_no_update BEFORE UPDATE ON follow_up_message FOR EACH ROW BEGIN SELECT RAISE(ABORT, 'follow_up_update_forbidden'); END` |
| `tr_health_profile_immutable_update` | `health_profile` | `CREATE TRIGGER tr_health_profile_immutable_update BEFORE UPDATE ON health_profile FOR EACH ROW WHEN OLD.superseded_at IS NOT NULL OR NEW.health_profile_id != OLD.health_profile_id OR NEW.patient_id != OLD.patient_id OR NEW.version_number != OLD.version_number OR NEW.panel_id != OLD.panel_id OR NEW.panel_version != OLD.panel_version OR NEW.schema_version != OLD.schema_version OR NEW.fields_json IS NOT OLD.fields_json OR NEW.provenance_json IS NOT OLD.provenance_json OR NEW.profile_sha256 != OLD.profile_sha256 OR NEW.actor_user_id != OLD.actor_user_id OR NEW.created_at != OLD.created_at OR NEW.status != 'SUPERSEDED' OR NEW.superseded_at IS NULL BEGIN SELECT RAISE(ABORT, 'health_profile_update_forbidden'); END` |
| `tr_health_profile_no_delete` | `health_profile` | `CREATE TRIGGER tr_health_profile_no_delete BEFORE DELETE ON health_profile FOR EACH ROW BEGIN SELECT RAISE(ABORT, 'health_profile_delete_forbidden'); END` |
| `tr_medical_document_immutable_identity` | `medical_document` | `CREATE TRIGGER tr_medical_document_immutable_identity BEFORE UPDATE ON medical_document BEGIN SELECT RAISE(ABORT, 'medical_document_identity_immutable') WHERE OLD.document_id IS NOT NEW.document_id OR OLD.patient_id IS NOT NEW.patient_id OR OLD.uploaded_by_user_id IS NOT NEW.uploaded_by_user_id OR OLD.document_kind IS NOT NEW.document_kind OR OLD.fixture_template_id IS NOT NEW.fixture_template_id OR OLD.fixture_file_sha256 IS NOT NEW.fixture_file_sha256 OR OLD.original_filename_sanitized IS NOT NEW.original_filename_sanitized OR OLD.declared_media_type IS NOT NEW.declared_media_type OR OLD.byte_size IS NOT NEW.byte_size OR OLD.storage_key IS NOT NEW.storage_key OR OLD.created_at IS NOT NEW.created_at; END` |
| `tr_medical_document_no_delete` | `medical_document` | `CREATE TRIGGER tr_medical_document_no_delete BEFORE DELETE ON medical_document BEGIN SELECT RAISE(ABORT, 'medical_document_delete_forbidden'); END` |
| `tr_medical_document_promotion_guard` | `medical_document` | `CREATE TRIGGER tr_medical_document_promotion_guard BEFORE UPDATE ON medical_document WHEN NEW.upload_status = 'STORED' AND OLD.upload_status != 'STORED' BEGIN SELECT RAISE(ABORT, 'medical_document_promotion_invalid') WHERE OLD.upload_status != 'PENDING_SCAN' OR NEW.content_sha256 IS NULL OR NEW.content_sha256 IS NOT NEW.fixture_file_sha256 OR NEW.validated_at IS NULL OR NEW.staging_key IS NOT NULL; END` |
| `tr_medical_document_stored_immutable` | `medical_document` | `CREATE TRIGGER tr_medical_document_stored_immutable BEFORE UPDATE ON medical_document WHEN OLD.upload_status = 'STORED' BEGIN SELECT RAISE(ABORT, 'medical_document_stored_immutable') WHERE OLD.content_sha256 IS NOT NEW.content_sha256 OR OLD.upload_status IS NOT NEW.upload_status OR OLD.page_count IS NOT NEW.page_count OR OLD.pixel_width IS NOT NEW.pixel_width OR OLD.pixel_height IS NOT NEW.pixel_height OR OLD.validated_at IS NOT NEW.validated_at; END` |
| `tr_notification_insert_guard` | `notification_record` | `CREATE TRIGGER tr_notification_insert_guard BEFORE INSERT ON notification_record FOR EACH ROW WHEN NEW.delivery_state != 'PENDING' OR NEW.version != 0 OR NEW.read_at IS NOT NULL OR NOT EXISTS ( SELECT 1 FROM assessment a JOIN patient_profile pp ON pp.patient_id = a.patient_id JOIN assessment_review rv ON rv.assessment_id = a.assessment_id AND rv.review_id = NEW.review_id JOIN user_account recipient ON recipient.user_id = NEW.recipient_user_id WHERE a.assessment_id = NEW.assessment_id AND a.patient_id = NEW.patient_id AND pp.user_id = NEW.recipient_user_id AND recipient.role = 'patient' AND recipient.status = 'ACTIVE' AND ((NEW.notification_type = 'system_review_recorded' AND NEW.message_id IS NULL AND NEW.system_event_key IS NOT NULL) OR (NEW.notification_type = 'FOLLOW_UP_AVAILABLE' AND NEW.message_id IS NOT NULL AND NEW.system_event_key IS NULL AND EXISTS ( SELECT 1 FROM follow_up_message fm WHERE fm.message_id = NEW.message_id AND fm.assessment_id = NEW.assessment_id AND fm.review_id = NEW.review_id AND fm.assignment_id = a.assignment_id ))) ) BEGIN SELECT RAISE(ABORT, 'notification_insert_invalid'); END` |
| `tr_notification_no_delete` | `notification_record` | `CREATE TRIGGER tr_notification_no_delete BEFORE DELETE ON notification_record FOR EACH ROW BEGIN SELECT RAISE(ABORT, 'notification_delete_forbidden'); END` |
| `tr_notification_transition_guard` | `notification_record` | `CREATE TRIGGER tr_notification_transition_guard BEFORE UPDATE ON notification_record FOR EACH ROW WHEN OLD.notification_id IS NOT NEW.notification_id OR OLD.recipient_user_id IS NOT NEW.recipient_user_id OR OLD.patient_id IS NOT NEW.patient_id OR OLD.assessment_id IS NOT NEW.assessment_id OR OLD.review_id IS NOT NEW.review_id OR OLD.message_id IS NOT NEW.message_id OR OLD.notification_type IS NOT NEW.notification_type OR OLD.system_event_key IS NOT NEW.system_event_key OR OLD.idempotency_key_hash IS NOT NEW.idempotency_key_hash OR OLD.created_at IS NOT NEW.created_at OR NOT ( (OLD.delivery_state = 'PENDING' AND OLD.version = 0 AND OLD.read_at IS NULL AND NEW.delivery_state = 'DELIVERED' AND NEW.version = 1 AND NEW.read_at IS NULL) OR (OLD.delivery_state = 'PENDING' AND OLD.version = 0 AND OLD.read_at IS NULL AND NEW.delivery_state = 'READ' AND NEW.version = 1 AND NEW.read_at IS NOT NULL AND NEW.read_at >= OLD.created_at) OR (OLD.delivery_state = 'DELIVERED' AND OLD.version = 1 AND OLD.read_at IS NULL AND NEW.delivery_state = 'READ' AND NEW.version = 2 AND NEW.read_at IS NOT NULL AND NEW.read_at >= OLD.created_at) ) BEGIN SELECT RAISE(ABORT, 'notification_transition_forbidden'); END` |
| `tr_result_insert_forbidden` | `inference_result` | `CREATE TRIGGER tr_result_insert_forbidden BEFORE INSERT ON inference_result FOR EACH ROW BEGIN SELECT RAISE(ABORT, 'inference_result_publication_not_authorized'); END` |
| `tr_result_no_delete` | `inference_result` | `CREATE TRIGGER tr_result_no_delete BEFORE DELETE ON inference_result FOR EACH ROW BEGIN SELECT RAISE(ABORT, 'inference_result_delete_forbidden'); END` |
| `tr_result_no_update` | `inference_result` | `CREATE TRIGGER tr_result_no_update BEFORE UPDATE ON inference_result FOR EACH ROW BEGIN SELECT RAISE(ABORT, 'inference_result_update_forbidden'); END` |
| `tr_snapshot_no_delete` | `assessment_snapshot` | `CREATE TRIGGER tr_snapshot_no_delete BEFORE DELETE ON assessment_snapshot FOR EACH ROW BEGIN SELECT RAISE(ABORT, 'assessment_snapshot_delete_forbidden'); END` |
| `tr_snapshot_no_update` | `assessment_snapshot` | `CREATE TRIGGER tr_snapshot_no_update BEFORE UPDATE ON assessment_snapshot FOR EACH ROW BEGIN SELECT RAISE(ABORT, 'assessment_snapshot_update_forbidden'); END` |

### `tr_result_insert_forbidden` - the AI barrier

This delivery keeps the barrier exactly as migrated: an unconditional
`BEFORE INSERT` trigger that aborts any `inference_result` insert. Real-model
activation is a separate track; nothing in this package disables, replaces or
conditions it. Consequence for client teams: no assessment can reach
`INFERENCE_SUCCEEDED`/`PENDING_REVIEW` here, so review, follow-up and
notification-read transitions are unreachable without the real-model track.

## Indexes

| Index | Table | Definition |
| --- | --- | --- |
| `ix_assessment_assignment_status` | `assessment` | CREATE INDEX ix_assessment_assignment_status ON assessment (assignment_id, status) |
| `ix_assessment_current_result` | `assessment` | CREATE INDEX ix_assessment_current_result ON assessment (current_result_id) |
| `ix_assessment_patient_created` | `assessment` | CREATE INDEX ix_assessment_patient_created ON assessment (patient_id, created_at) |
| `ix_assessment_review_assignment_recorded` | `assessment_review` | CREATE INDEX ix_assessment_review_assignment_recorded ON assessment_review(assignment_id, recorded_at) |
| `ix_audit_event_public_id` | `audit_event` | CREATE INDEX ix_audit_event_public_id ON audit_event (event_id) |
| `ix_audit_event_recorded_at` | `audit_event` | CREATE INDEX ix_audit_event_recorded_at ON audit_event (recorded_at) |
| `ix_consent_record_patient` | `consent_record` | CREATE INDEX ix_consent_record_patient ON consent_record (patient_id, acknowledged_at) |
| `ux_consent_record_active_patient` | `consent_record` | CREATE UNIQUE INDEX ux_consent_record_active_patient ON consent_record (patient_id) WHERE revoked_at IS NULL |
| `ix_doctor_patient_assignment_doctor_active` | `doctor_patient_assignment` | CREATE INDEX ix_doctor_patient_assignment_doctor_active ON doctor_patient_assignment (doctor_id, revoked_at) |
| `ix_doctor_patient_assignment_patient_active` | `doctor_patient_assignment` | CREATE INDEX ix_doctor_patient_assignment_patient_active ON doctor_patient_assignment (patient_id, revoked_at) |
| `ux_doctor_patient_assignment_active_pair` | `doctor_patient_assignment` | CREATE UNIQUE INDEX ux_doctor_patient_assignment_active_pair ON doctor_patient_assignment (doctor_id, patient_id) WHERE revoked_at IS NULL |
| `ix_doctor_profile_active` | `doctor_profile` | CREATE INDEX ix_doctor_profile_active ON doctor_profile (active) |
| `ix_doc_ack_assignment_time` | `document_acknowledgement` | CREATE INDEX ix_doc_ack_assignment_time ON document_acknowledgement(assignment_id, acknowledged_at) |
| `ix_durable_idempotency_actor` | `durable_idempotency` | CREATE INDEX ix_durable_idempotency_actor ON durable_idempotency (actor_binding, operation) |
| `ix_durable_idempotency_expiry` | `durable_idempotency` | CREATE INDEX ix_durable_idempotency_expiry ON durable_idempotency (expires_at) |
| `ix_follow_up_patient_scope` | `follow_up_message` | CREATE INDEX ix_follow_up_patient_scope ON follow_up_message(assessment_id, created_at) |
| `ux_health_profile_one_active` | `health_profile` | CREATE UNIQUE INDEX ux_health_profile_one_active ON health_profile (patient_id) WHERE superseded_at IS NULL |
| `ix_inference_attempt_assessment_state` | `inference_attempt` | CREATE INDEX ix_inference_attempt_assessment_state ON inference_attempt (assessment_id, state) |
| `ux_inference_attempt_one_active` | `inference_attempt` | CREATE UNIQUE INDEX ux_inference_attempt_one_active ON inference_attempt (assessment_id) WHERE state = 'INFERENCE_RUNNING' |
| `ix_invitation_attempt_bucket_time` | `invitation_attempt` | CREATE INDEX ix_invitation_attempt_bucket_time ON invitation_attempt (bucket_key_hash, created_at) |
| `ix_invitation_attempt_invitation_time` | `invitation_attempt` | CREATE INDEX ix_invitation_attempt_invitation_time ON invitation_attempt (invitation_id, created_at) |
| `ix_invitation_redemption_assignment` | `invitation_redemption` | CREATE INDEX ix_invitation_redemption_assignment ON invitation_redemption (assignment_id) |
| `ix_invitation_redemption_patient` | `invitation_redemption` | CREATE INDEX ix_invitation_redemption_patient ON invitation_redemption (patient_id, redeemed_at) |
| `ix_login_attempt_bucket_time` | `login_attempt` | CREATE INDEX ix_login_attempt_bucket_time ON login_attempt (bucket_key_hash, created_at) |
| `ix_login_attempt_time` | `login_attempt` | CREATE INDEX ix_login_attempt_time ON login_attempt (created_at) |
| `ix_monitoring_metric_metric_id` | `monitoring_metric` | CREATE INDEX ix_monitoring_metric_metric_id ON monitoring_metric (metric_id) |
| `ix_monitoring_metric_observation` | `monitoring_metric` | CREATE INDEX ix_monitoring_metric_observation ON monitoring_metric (observation_record_id) |
| `ix_monitoring_observation_patient_time` | `monitoring_observation` | CREATE INDEX ix_monitoring_observation_patient_time ON monitoring_observation (patient_ref, observed_at) |
| `ix_monitoring_observation_public_id` | `monitoring_observation` | CREATE INDEX ix_monitoring_observation_public_id ON monitoring_observation (observation_id) |
| `ix_notification_recipient_created` | `notification_record` | CREATE INDEX ix_notification_recipient_created ON notification_record(recipient_user_id, created_at) |
| `ix_patient_identity_key` | `patient_identity` | CREATE INDEX ix_patient_identity_key ON patient_identity (identifier_key_id) |
| `ix_patient_invitation_issued_by` | `patient_invitation` | CREATE INDEX ix_patient_invitation_issued_by ON patient_invitation (issued_by_user_id) |
| `ix_patient_invitation_subject` | `patient_invitation` | CREATE INDEX ix_patient_invitation_subject ON patient_invitation (identifier_key_id, subject_identifier_hmac) |
| `ix_patient_invitation_visit_expiry` | `patient_invitation` | CREATE INDEX ix_patient_invitation_visit_expiry ON patient_invitation (visit_id, expires_at) |
| `ix_session_user_expires` | `session` | CREATE INDEX ix_session_user_expires ON session (user_id, expires_at) |
| `ix_session_user_revoked` | `session` | CREATE INDEX ix_session_user_revoked ON session (user_id, revoked_at) |
| `ix_user_account_status_role` | `user_account` | CREATE INDEX ix_user_account_status_role ON user_account (status, role) |
| `ix_verified_visit_doctor_time` | `verified_visit` | CREATE INDEX ix_verified_visit_doctor_time ON verified_visit (doctor_id, attested_at) |
| `ix_verified_visit_subject` | `verified_visit` | CREATE INDEX ix_verified_visit_subject ON verified_visit (identifier_key_id, subject_identifier_hmac) |
| `ix_workflow_audit_actor_time` | `workflow_audit_event` | CREATE INDEX ix_workflow_audit_actor_time ON workflow_audit_event (actor_user_id, recorded_at) |
| `ix_workflow_audit_event_time` | `workflow_audit_event` | CREATE INDEX ix_workflow_audit_event_time ON workflow_audit_event (event_type, recorded_at) |
| `ix_workflow_audit_request` | `workflow_audit_event` | CREATE INDEX ix_workflow_audit_request ON workflow_audit_event (request_id) |
| `ix_workflow_audit_subject_time` | `workflow_audit_event` | CREATE INDEX ix_workflow_audit_subject_time ON workflow_audit_event (subject_type, subject_id, recorded_at) |

## Client-relevant invariants

- `health_profile` is immutable per version: a `PATCH` supersedes it with a new
  `version_number`; nothing is edited in place.
- `assessment` rows are effectively append-only (pointer triggers, no delete).
- `assessment_review` and `follow_up_message` are append-only.
- `patient_identity.canonical_subject_id` is keyed HMAC output; the raw
  synthetic identifier is never stored.
- `patient_invitation` stores only a hash of the access code, which is why the
  code is shown exactly once at issuance.
- `durable_idempotency` is what makes `Idempotency-Key` replay safe.

