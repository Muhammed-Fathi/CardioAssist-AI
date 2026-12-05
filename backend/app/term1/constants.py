"""Closed vocabularies for the Term 1 C1 identity/auth/enrollment stage.

Every enum in this module is closed: the database CHECK constraints, the
request schemas under ``shared/contracts/term1/`` and the service code all use
these values. Adding a value is a contract change, not a code tweak.
"""

from __future__ import annotations

# --- account lifecycle (P-22) -------------------------------------------------
ROLE_ADMIN = "admin"
ROLE_DOCTOR = "doctor"
ROLE_PATIENT = "patient"
ROLES = (ROLE_ADMIN, ROLE_DOCTOR, ROLE_PATIENT)

STATUS_ACTIVE = "ACTIVE"
STATUS_SUSPENDED = "SUSPENDED"
STATUS_DISABLED = "DISABLED"
ACCOUNT_STATUSES = (STATUS_ACTIVE, STATUS_SUSPENDED, STATUS_DISABLED)

# ACTIVE<->SUSPENDED are reversible, everything else terminates in DISABLED.
ALLOWED_STATUS_TRANSITIONS = {
    STATUS_ACTIVE: (STATUS_SUSPENDED, STATUS_DISABLED),
    STATUS_SUSPENDED: (STATUS_ACTIVE, STATUS_DISABLED),
    STATUS_DISABLED: (),
}

# --- password KDF (P-01/P-02) -------------------------------------------------
PASSWORD_ALG = "pbkdf2_hmac_sha256"
PASSWORD_KDF_VERSION = 1
PASSWORD_KDF_ITERATIONS = 600_000
PASSWORD_SALT_BYTES = 16
PASSWORD_KEY_BYTES = 32
PASSWORD_MIN_BYTES = 12
PASSWORD_MAX_BYTES = 128

# --- session lifetime (P-03/P-04) --------------------------------------------
SESSION_ABSOLUTE_SECONDS = 8 * 60 * 60
SESSION_IDLE_SECONDS = 30 * 60
SESSION_TOKEN_BYTES = 32
SESSION_KEY_ID = "session-v1"

# --- login rate limiting (P-06/P-24) -----------------------------------------
LOGIN_FAILURE_LIMIT = 5
LOGIN_WINDOW_SECONDS = 15 * 60
LOGIN_LOCK_SECONDS = 15 * 60
LOGIN_ATTEMPT_RETENTION_SECONDS = 24 * 60 * 60

# --- invitation lifecycle (P-07/P-08/P-24) -----------------------------------
INVITATION_TOKEN_BYTES = 32
INVITATION_TTL_DEFAULT_SECONDS = 24 * 60 * 60
INVITATION_TTL_MIN_SECONDS = 60 * 60
INVITATION_TTL_MAX_SECONDS = 72 * 60 * 60
INVITATION_MAX_ATTEMPTS = 5
INVITATION_ATTEMPT_RETENTION_SECONDS = 24 * 60 * 60

# Derived invitation status (never stored; computed from timestamps).
INVITATION_ACTIVE = "ACTIVE"
INVITATION_CONSUMED = "CONSUMED"
INVITATION_REVOKED = "REVOKED"
INVITATION_EXPIRED = "EXPIRED"

# --- identity binding (P-09/P-10/P-11) ---------------------------------------
DEMO_ID_PATTERN = r"^DEMO-ID-[0-9]{3,6}$"
DEMO_EMAIL_DOMAIN = "@cardioassist.local"

IDENTITY_MATCH_PURPOSE = "identity_match"
SUBJECT_CANONICAL_PURPOSE = "subject_canonical"
PEPPER_PURPOSE = "pepper_binding"
IDENTITY_PURPOSES = (IDENTITY_MATCH_PURPOSE, SUBJECT_CANONICAL_PURPOSE, PEPPER_PURPOSE)

IDENTITY_KEY_ALG = "hmac_sha256"

# Domain separators (exact byte encodings; see docs/term1 architecture §3.4).
DOMAIN_IDENTITY_MATCH = "invitation-subject-match/v1"
DOMAIN_SUBJECT_CANONICAL = "term1-subject-canonical/v1"
DOMAIN_SUBJECT_LABEL = "term1-subject-label/v1"
DOMAIN_KEY_CHECK = "identity-key-check/v1"
DOMAIN_INVITATION_VERIFIER = "invitation-verifier/v1"
DOMAIN_SESSION_VERIFIER = "session-verifier/v1"
DOMAIN_RATE_BUCKET = "rate-bucket/v1"
DOMAIN_IDEMPOTENCY_KEY = "idempotency-key/v1"
DOMAIN_REQUEST_FINGERPRINT = "request-fingerprint/v1"
DOMAIN_SECRET_FINGERPRINT = "secret-fingerprint/v1"
DOMAIN_UNKNOWN_CODE_DIGEST = "unknown-invitation-code/v1"

# --- verified visit attestation (closed vocabulary) --------------------------
ATTESTATION_PRIOR_IN_PERSON = "PRIOR_IN_PERSON_VISIT_DEMO"
ATTESTATION_PRIOR_TELEHEALTH = "PRIOR_TELEHEALTH_VISIT_DEMO"
ATTESTATION_CODES = (ATTESTATION_PRIOR_IN_PERSON, ATTESTATION_PRIOR_TELEHEALTH)

# --- consent ------------------------------------------------------------------
CONSENT_KIND_SYNTHETIC_DEMO = "synthetic_demo"
CONSENT_SCOPE_PATIENT_WIDE = "patient_wide_synthetic_demo"
CONSENT_CONTRACT_VERSION = "term1-c1-v1"

# --- redemption flow ----------------------------------------------------------
REDEMPTION_FLOW_REGISTER = "register"
REDEMPTION_FLOW_LINK = "link"
REDEMPTION_FLOWS = (REDEMPTION_FLOW_REGISTER, REDEMPTION_FLOW_LINK)

# --- durable idempotency (P-17) ----------------------------------------------
IDEMPOTENCY_TTL_SECONDS = 24 * 60 * 60
REPLAY_SCOPE_USER = "user"
REPLAY_SCOPE_ANONYMOUS = "anonymous"
REPLAY_SCOPES = (REPLAY_SCOPE_USER, REPLAY_SCOPE_ANONYMOUS)

# Operation identity is the exact method + path template (never a raw URL).
OP_LOGIN = "POST /v1/auth/login"
OP_LOGOUT = "POST /v1/auth/logout"
OP_ME = "GET /v1/auth/me"
OP_REFRESH = "POST /v1/auth/refresh"
OP_PASSWORD = "POST /v1/me/password"
OP_SESSIONS = "GET /v1/me/sessions"
OP_SESSION_REVOKE = "DELETE /v1/me/sessions/{session_id}"
OP_ADMIN_DOCTORS = "POST /v1/admin/doctors"
OP_ADMIN_STATUS = "PATCH /v1/admin/accounts/{user_id}/status"
OP_VISIT_CREATE = "POST /v1/doctor/verified-visits"
OP_VISIT_GET = "GET /v1/doctor/verified-visits/{visit_id}"
OP_INVITATION_CREATE = "POST /v1/doctor/verified-visits/{visit_id}/invitations"
OP_INVITATION_REVOKE = "POST /v1/doctor/invitations/{invitation_id}/revoke"
OP_INVITATION_GET = "GET /v1/doctor/invitations/{invitation_id}"
OP_REGISTER = "POST /v1/patients/register"
OP_LINK = "POST /v1/patients/link"
OP_ASSIGNMENTS = "GET /v1/me/assignments"
OP_ASSIGNMENT_DOCTOR_REVOKE = "POST /v1/doctor/assignments/{assignment_id}/revoke"
OP_ASSIGNMENT_PATIENT_REVOKE = "POST /v1/me/assignments/{assignment_id}/revoke"
OP_CONSENT_REVOKE = "POST /v1/me/consent/synthetic-demo/revoke"
OP_HEALTH_PROFILE_GET = "GET /v1/me/health-profile"
OP_HEALTH_PROFILE_PATCH = "PATCH /v1/me/health-profile"
OP_ASSESSMENT_CREATE = "POST /v1/assessments"
OP_ASSESSMENT_GET = "GET /v1/assessments/{assessment_id}"
OP_ME_ASSESSMENTS = "GET /v1/me/assessments"
#: D5-D §5. The patient's own scientific read. Arm A (status-only) unless an
#: operator has separately granted Patient Display B for this deployment.
OP_ME_SCIENTIFIC_READ = "GET /v1/me/assessments/{assessment_id}/scientific-read"

# --- workflow audit vocabulary (metadata only) -------------------------------
EVENT_ADMIN_BOOTSTRAPPED = "ADMIN_BOOTSTRAPPED"
EVENT_ACCOUNT_PROVISIONED = "ACCOUNT_PROVISIONED"
EVENT_ACCOUNT_STATUS_CHANGED = "ACCOUNT_STATUS_CHANGED"
EVENT_LOGIN_SUCCEEDED = "LOGIN_SUCCEEDED"
EVENT_LOGIN_FAILED = "LOGIN_FAILED"
EVENT_LOGOUT = "LOGOUT"
EVENT_SESSION_REFRESHED = "SESSION_REFRESHED"
EVENT_SESSION_REVOKED = "SESSION_REVOKED"
EVENT_PASSWORD_CHANGED = "PASSWORD_CHANGED"
EVENT_VISIT_ATTESTED = "VISIT_ATTESTED"
EVENT_INVITATION_ISSUED = "INVITATION_ISSUED"
EVENT_INVITATION_REVOKED = "INVITATION_REVOKED"
EVENT_INVITATION_ATTEMPT_FAILED = "INVITATION_ATTEMPT_FAILED"
EVENT_INVITATION_CONSUMED = "INVITATION_CONSUMED"
EVENT_PATIENT_REGISTERED = "PATIENT_REGISTERED"
EVENT_PATIENT_LINKED = "PATIENT_LINKED"
EVENT_ASSIGNMENT_REVOKED = "ASSIGNMENT_REVOKED"
EVENT_CONSENT_REVOKED = "CONSENT_REVOKED"
EVENT_IDEMPOTENT_REPLAY = "IDEMPOTENT_REPLAY"
EVENT_AUTHORIZATION_DENIED = "AUTHORIZATION_DENIED"
EVENT_IDENTITY_KEY_VERIFIED = "IDENTITY_KEY_VERIFIED"
EVENT_HEALTH_PROFILE_VERSION_CREATED = "HEALTH_PROFILE_VERSION_CREATED"
EVENT_ASSESSMENT_CREATED = "ASSESSMENT_CREATED"
EVENT_INFERENCE_ATTEMPT_TERMINATED = "INFERENCE_ATTEMPT_TERMINATED"
# A3-class actual-integration candidate event (backend.app.term1.
# actual_integration). Present in the vocabulary from this checkpoint; the
# event can only ever be recorded inside a transaction that already passed
# the persisted activation gate and the production publication barrier.
EVENT_INFERENCE_RESULT_PUBLISHED = "INFERENCE_RESULT_PUBLISHED"
WORKFLOW_EVENT_TYPES = (
    EVENT_ADMIN_BOOTSTRAPPED,
    EVENT_ACCOUNT_PROVISIONED,
    EVENT_ACCOUNT_STATUS_CHANGED,
    EVENT_LOGIN_SUCCEEDED,
    EVENT_LOGIN_FAILED,
    EVENT_LOGOUT,
    EVENT_SESSION_REFRESHED,
    EVENT_SESSION_REVOKED,
    EVENT_PASSWORD_CHANGED,
    EVENT_VISIT_ATTESTED,
    EVENT_INVITATION_ISSUED,
    EVENT_INVITATION_REVOKED,
    EVENT_INVITATION_ATTEMPT_FAILED,
    EVENT_INVITATION_CONSUMED,
    EVENT_PATIENT_REGISTERED,
    EVENT_PATIENT_LINKED,
    EVENT_ASSIGNMENT_REVOKED,
    EVENT_CONSENT_REVOKED,
    EVENT_IDEMPOTENT_REPLAY,
    EVENT_AUTHORIZATION_DENIED,
    EVENT_IDENTITY_KEY_VERIFIED,
    EVENT_HEALTH_PROFILE_VERSION_CREATED,
    EVENT_ASSESSMENT_CREATED,
    EVENT_INFERENCE_ATTEMPT_TERMINATED,
    EVENT_INFERENCE_RESULT_PUBLISHED,
    # C3 candidate labels (approved in the separate C3 integration patch).
    "C3_REVIEW_RECORDED",
    "C3_FOLLOW_UP_CREATED",
    "C3_NOTIFICATION_READ",
    "C3_DOCUMENT_ACKNOWLEDGED",
)

OUTCOME_SUCCESS = "SUCCESS"
OUTCOME_FAILED = "FAILED"
OUTCOME_DENIED = "DENIED"
OUTCOME_NOT_FOUND = "NOT_FOUND"
OUTCOME_CONFLICT = "CONFLICT"
OUTCOME_RATE_LIMITED = "RATE_LIMITED"
OUTCOMES = (
    OUTCOME_SUCCESS,
    OUTCOME_FAILED,
    OUTCOME_DENIED,
    OUTCOME_NOT_FOUND,
    OUTCOME_CONFLICT,
    OUTCOME_RATE_LIMITED,
)

# Stable audit subject types. ``unknown_invitation`` is the only subject type
# whose subject_id is NULL: an unresolvable access code has no resource id.
SUBJECT_USER_ACCOUNT = "user_account"
SUBJECT_DOCTOR_PROFILE = "doctor_profile"
SUBJECT_PATIENT_PROFILE = "patient_profile"
SUBJECT_SESSION = "session"
SUBJECT_VERIFIED_VISIT = "verified_visit"
SUBJECT_INVITATION = "patient_invitation"
SUBJECT_UNKNOWN_INVITATION = "unknown_invitation"
SUBJECT_ASSIGNMENT = "doctor_patient_assignment"
SUBJECT_CONSENT = "consent_record"
SUBJECT_IDENTITY_KEYS = "identity_key_check"
SUBJECT_HEALTH_PROFILE = "health_profile"
SUBJECT_ASSESSMENT = "assessment"
SUBJECT_INFERENCE_ATTEMPT = "inference_attempt"
AUDIT_SUBJECT_TYPES = (
    SUBJECT_USER_ACCOUNT,
    SUBJECT_DOCTOR_PROFILE,
    SUBJECT_PATIENT_PROFILE,
    SUBJECT_SESSION,
    SUBJECT_VERIFIED_VISIT,
    SUBJECT_INVITATION,
    SUBJECT_UNKNOWN_INVITATION,
    SUBJECT_ASSIGNMENT,
    SUBJECT_CONSENT,
    SUBJECT_IDENTITY_KEYS,
    SUBJECT_HEALTH_PROFILE,
    SUBJECT_ASSESSMENT,
    SUBJECT_INFERENCE_ATTEMPT,
    # C3 candidate subject types (same approved integration patch).
    "ASSESSMENT",
    "FOLLOW_UP_MESSAGE",
    "NOTIFICATION",
    "DOCUMENT_BINDING",
)

# --- fixed public labels -----------------------------------------------------
TEMP_PASSWORD_POLICY_ONE_TIME = "one_time_secret"
TEMP_PASSWORD_POLICIES = (TEMP_PASSWORD_POLICY_ONE_TIME,)
SUBJECT_LABEL_PREFIX = "DEMO-SUBJECT-"

# --- C2 domain vocabularies (closed; appended by the C2 core integrator) -----
# Assessment state machine (C0 §7.1-§7.3 / schema spec §3.3).
ASSESSMENT_DRAFT = "DRAFT"
ASSESSMENT_INPUT_VALIDATED = "INPUT_VALIDATED"
ASSESSMENT_INFERENCE_RUNNING = "INFERENCE_RUNNING"
ASSESSMENT_INFERENCE_SUCCEEDED = "INFERENCE_SUCCEEDED"
ASSESSMENT_PENDING_REVIEW = "PENDING_REVIEW"
ASSESSMENT_INFERENCE_ABSTAINED = "INFERENCE_ABSTAINED"
ASSESSMENT_INFERENCE_UNAVAILABLE = "INFERENCE_UNAVAILABLE"
ASSESSMENT_INFERENCE_ERROR = "INFERENCE_ERROR"
ASSESSMENT_STATUSES = (
    ASSESSMENT_DRAFT,
    ASSESSMENT_INPUT_VALIDATED,
    ASSESSMENT_INFERENCE_RUNNING,
    ASSESSMENT_INFERENCE_SUCCEEDED,
    ASSESSMENT_PENDING_REVIEW,
    ASSESSMENT_INFERENCE_ABSTAINED,
    ASSESSMENT_INFERENCE_UNAVAILABLE,
    ASSESSMENT_INFERENCE_ERROR,
)
TERMINAL_UNAVAILABLE_STATUSES = (
    ASSESSMENT_INFERENCE_ABSTAINED,
    ASSESSMENT_INFERENCE_UNAVAILABLE,
    ASSESSMENT_INFERENCE_ERROR,
)

# inference_attempt.state (no DRAFT/INPUT_VALIDATED/PENDING_REVIEW).
ATTEMPT_STATE_RUNNING = "INFERENCE_RUNNING"
ATTEMPT_STATE_SUCCEEDED = "INFERENCE_SUCCEEDED"
ATTEMPT_STATE_ABSTAINED = "INFERENCE_ABSTAINED"
ATTEMPT_STATE_UNAVAILABLE = "INFERENCE_UNAVAILABLE"
ATTEMPT_STATE_ERROR = "INFERENCE_ERROR"
ATTEMPT_STATES = (
    ATTEMPT_STATE_RUNNING,
    ATTEMPT_STATE_SUCCEEDED,
    ATTEMPT_STATE_ABSTAINED,
    ATTEMPT_STATE_UNAVAILABLE,
    ATTEMPT_STATE_ERROR,
)

# Closed terminal non-success reason codes (schema spec §3.3).
REASON_REAL_AI_NOT_AUTHORIZED = "real_ai_not_authorized"
REASON_AUTHORIZATION_WITHDRAWN = "authorization_withdrawn"
REASON_LEASE_EXPIRED = "lease_expired"
REASON_OPTIONAL_PANEL_FIELD_MISSING = "optional_panel_field_missing"
REASON_WORKER_ERROR = "worker_error"
REASON_MALFORMED_WORKER_RESPONSE = "malformed_worker_response"
REASON_ARTIFACT_INTEGRITY_FAILED = "artifact_integrity_failed"
REASON_CODES = (
    REASON_REAL_AI_NOT_AUTHORIZED,
    REASON_AUTHORIZATION_WITHDRAWN,
    REASON_LEASE_EXPIRED,
    REASON_OPTIONAL_PANEL_FIELD_MISSING,
    REASON_WORKER_ERROR,
    REASON_MALFORMED_WORKER_RESPONSE,
    REASON_ARTIFACT_INTEGRITY_FAILED,
)

# C3 review CAS projection (created by migration 07, advanced only by C3).
REVIEW_NOT_REVIEWED = "NOT_REVIEWED"
REVIEW_ACCEPTED = "ACCEPTED"
REVIEW_REJECTED = "REJECTED"
REVIEW_REASSESSMENT_REQUESTED = "REASSESSMENT_REQUESTED"
REVIEW_STATES = (
    REVIEW_NOT_REVIEWED,
    REVIEW_ACCEPTED,
    REVIEW_REJECTED,
    REVIEW_REASSESSMENT_REQUESTED,
)

# Server-assigned snapshot/assessment source vocabulary.
SOURCE_KIND_MANUAL = "synthetic_demo_patient_manual"
SOURCE_KIND_OCR_CONFIRMED = "synthetic_demo_ocr_confirmed"
SOURCE_KINDS = (SOURCE_KIND_MANUAL, SOURCE_KIND_OCR_CONFIRMED)
SOURCE_CONTRACT_VERSION = "term1.c2.intake/v1"

ATTACHMENT_ROLE_SUPPORTING_REPORT = "SUPPORTING_REPORT"
ATTACHMENT_ROLE_OCR_SOURCE_REPORT = "OCR_SOURCE_REPORT"
ATTACHMENT_ROLE_UNRELATED_LAB = "UNRELATED_LAB_ATTACHMENT"
ATTACHMENT_ROLES = (
    ATTACHMENT_ROLE_SUPPORTING_REPORT,
    ATTACHMENT_ROLE_OCR_SOURCE_REPORT,
    ATTACHMENT_ROLE_UNRELATED_LAB,
)

# Pinned DA-A2 resting panel contract (OQ-4; literals from ai.panels).
PANEL_ID = "da_a2_resting_v1"
PANEL_VERSION = "1.0.0"
PANEL_CONTRACT_SHA256 = (
    "c18ad4cd2cf08f6fefb2e340573760da7000bc1d8eb4ad38783b873c018e57b8"
)

# Frozen schema versions for the C2 canonical documents.
PROFILE_SCHEMA_VERSION = "term1.c2.profile/v1"
SNAPSHOT_SCHEMA_VERSION = "term1.c2.snapshot/v1"
RESULT_SCHEMA_VERSION = "term1.c2.result/v1"

# Actual-integration result vocabulary (backend.app.term1.actual_integration).
# Exact preserved research limitations; no generated or model-derived text.
# Mirrors the accepted scientific wire contract (term1_c2.proposed_response
# .LIMITATIONS) so a persisted result and a validated wire document always
# carry the identical limitation list.
RESULT_LIMITATIONS = (
    "RESEARCH_ONLY output: not approved for clinical diagnosis, triage, "
    "treatment, or patient self-assessment.",
    "Do NOT interpret calibrated_research_score as a clinically reliable "
    "individual CAD risk; formal Gate PT (P-1/P-3), external transportability "
    "validation, and clinician sign-off (P-4) remain required.",
    "SHAP attributions are NEVER additive in calibrated probability units: "
    "for l2_logistic_regression they sum to calibrated_log_odds = "
    "logit(calibrated_research_score); for constrained_random_forest they "
    "sum to uncalibrated raw_model_score.",
    "Outer-fold dispersion reports descriptive CV split sensitivity "
    "only—NOT validated patient-specific epistemic uncertainty or a coverage "
    "interval.",
    "Target construct is cross-sectional angiographic CAD presence in a "
    "referral cohort—NEVER a 30-day or future cardiovascular event horizon.",
    "Track B wearable/monitoring observations are not valid predictors for "
    "this model and are rejected.",
    "LIME weights are local weighted-linear surrogate approximations of the "
    "declared model output, NOT exact Shapley values: they satisfy no "
    "efficiency/local-accuracy guarantee, may differ from SHAP in magnitude "
    "and sign, and are never causal or clinical claims. Every LIME payload "
    "carries an explicit quality status; when it is not "
    "ACCEPTABLE_LOCAL_APPROXIMATION the weights must not be relied upon at "
    "all.",
)

# Exact persisted-column inventory of the §5.3 scientific stored mapping
# (validated wire mapping -> inference_result scientific columns): the 37
# keys produced by backend.app.term1_c2.proposed_response._validate. The wire
# document's result_sha256 is NOT part of the stored mapping — it is the
# sha256 digest OF it. Any absent, extra or mismatched key refuses the
# completion transaction.
RESULT_STORED_KEYS = frozenset(
    {
        "assessment_id",
        "snapshot_id",
        "snapshot_sha256",
        "attempt_id",
        "generation",
        "schema_version",
        "panel_id",
        "panel_version",
        "panel_contract_sha256",
        "source_contract_version",
        "source_kind",
        "model_id",
        "model_version",
        "protocol_id",
        "execution_profile",
        "bundle_dir_name",
        "manifest_sha256",
        "source_sha256",
        "model_joblib_sha256",
        "preprocessing_json_sha256",
        "calibration_json_sha256",
        "shap_background_sha256",
        "evaluation_summary_sha256",
        "protocol_md_sha256",
        "serving_eligibility",
        "clinical_use_authorized",
        "raw_model_score",
        "raw_model_log_odds",
        "calibrated_research_score",
        "calibrated_log_odds",
        "calibration_meta_json",
        "shap_json",
        "lime_status",
        "lime_json",
        "lime_meta_json",
        "fold_dispersion_json",
        "limitations_json",
    }
)

# P-16 lease/generation/fencing defaults (SAFE_SCOPE: no live worker exists).
LEASE_SECONDS = 300
WORKER_ID_DISABLED = "disabled_stub"
DISPATCH_KIND_ASSESSMENT_SUBMIT = "assessment_submit"

# S1 input modes (strict XOR, enforced by schema and Python).
INPUT_MODE_MANUAL = "manual"
INPUT_MODE_OCR_CONFIRMED = "ocr_confirmed"
INPUT_MODES = (INPUT_MODE_MANUAL, INPUT_MODE_OCR_CONFIRMED)

# Profile lifecycle status (immutable versioned rows).
HEALTH_PROFILE_DRAFT = "DRAFT"
HEALTH_PROFILE_COMPLETE = "COMPLETE"
HEALTH_PROFILE_SUPERSEDED = "SUPERSEDED"
HEALTH_PROFILE_STATUSES = (
    HEALTH_PROFILE_DRAFT,
    HEALTH_PROFILE_COMPLETE,
    HEALTH_PROFILE_SUPERSEDED,
)
