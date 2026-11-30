# A3 dormant activation: concrete proposal and implementation authorization request

**Not implemented or authorized.** This freezes a proposal for independent review, not a grant. It does not change `tr_result_insert_forbidden`, existing migrations, startup, or any HTTP behavior. Separate approval is required before implementing even dormant activation and its trigger changes, and separate A3 is needed to use it. The activation proposal and IPC amendment must be reviewed together with the exact candidate tree before A2.

## Cryptographic envelope and custody (proposed)

Use Ed25519 (RFC 8032), with a 32-byte public key and 64-byte signature, base64url without padding, canonical encoding only. The signing key is generated offline by the owner in a dedicated hardware-backed or otherwise protected signing environment; never in the application, worker, Git, CI, logs or Arena. Pin its SHA-256 public-key fingerprint in a separately reviewed, root-owned deployment trust file outside Git, the bundle and database. The initial fingerprint is installed by an out-of-band two-person ceremony verifying the fingerprint independently on both sides; record the owner, reviewer, time and protected audit reference. Readers verify the trust file's exact owner/DACL, ancestors and no reparse points; key or trust-file change needs a separately reviewed out-of-band ceremony and revokes prior trust, never an HTTP or environment toggle. An attacker controlling the trusted owner or database-writer identity is outside this proposed boundary; reviewers must evaluate account separation and OS controls.

Each <=16 KiB UTF-8 file is strict JSON (duplicate keys, unknown keys, NaN and noncanonical representations forbidden). The outer object is exactly `{"payload": {...}, "key_id": "<64 lowercase hex>", "signature": "<canonical unpadded base64url>"}`. `key_id = SHA256(raw public key)` and signature covers the domain bytes followed by the payload serialized `sort_keys=True,separators=(',', ':'),ensure_ascii=False,allow_nan=False`, UTF-8. Verify length, key ID, signature and canonical UTC `YYYY-MM-DDTHH:MM:SSZ` before trusting fields; reject unknown signer. Signature authenticates the new decision, not historical producer facts.

Grant domain is ASCII `cardioassist.term1.a3.grant/v1` followed by one NUL byte. Payload exact fields: `schema_version` = `term1.a3.grant/v1`; `grant_id` canonical UUIDv4; `issued_at`, `not_before`, `expires_at`; `deployment_id` canonical UUIDv4; `reviewed_commit`, `reviewed_tree`, `baseline_commit` (40 lowercase hex); `bundle_dir_name`, `manifest_sha256`, `source_sha256`, `model_id`, `model_version`, `protocol_id`, `execution_profile`, `panel_id`, `panel_version`, `panel_contract_sha256` (exact accepted literals); `sibling_sha256s` (exact six filenames and authenticated lowercase digests); `allowed_source_kinds` (nonempty sorted unique closed set; OCR requires its distinct ratified exception); `revocation_epoch` (nonnegative integer); `a2_evidence_sha256` and `a2_review_id` (bounded printable ID). No wildcards. Grant is valid iff `not_before <= trusted_now < expires_at`, signature, nonrevocation, source authorization, A2 evidence and exact clean reviewed commit/tree/custody checks all pass. The process must resolve tree against the actual protected executable and installed dependencies, not user-supplied git text; uncommitted/ignored executable substitutions must be ruled out independently. Exact A2 evidence signature/custody and Windows trust strategy remain review gates.

Revocation domain is ASCII `cardioassist.term1.a3.revocation/v1` followed by NUL. Payload exact fields: `schema_version` = `term1.a3.revocation/v1`, `deployment_id`, `grant_id`, `revocation_id` UUIDv4, `revocation_epoch` (strictly greater than the active marker epoch), `issued_at`, and `reason_code` from `owner_revoked`, `compromise`, `superseded`. Verify the same trusted owner key and deployment binding, then materialize under `BEGIN IMMEDIATE`; that commit is the linearization point. Reject replay, rollback, ambiguous state and stale epoch. No proposed local file or signed epoch alone can prove that no newer revocation exists: the authority must define a continuously available trusted revocation source/freshness interval and trusted clock before enabling. Until then, fail closed; offline publication cannot safely claim instantaneous external revocation.

## Proposed state and exact SQL guard sketch

A future separately approved pre-A2 implementation would include a singleton `a3_activation_state` with `singleton INTEGER PRIMARY KEY CHECK(singleton=1)`, `state TEXT NOT NULL CHECK(state IN ('DISABLED','ACTIVE','REVOKED'))`, `grant_id TEXT`, `grant_sha256 TEXT`, `revocation_epoch INTEGER NOT NULL`, `reviewed_commit TEXT`, `reviewed_tree TEXT`, `deployment_id TEXT`, and exact identity/source fields in the signed grant; add closed consistency checks. This is design, **not** complete executable DDL. The existing disabled state requires the exact existing `tr_result_insert_forbidden` and no active marker. A separately authorized atomic activation removes that specific trigger and adds the following proposed supplemental guard while preserving every other existing trigger and constraint:

```sql
CREATE TRIGGER tr_result_insert_a3_guard
BEFORE INSERT ON inference_result
FOR EACH ROW
BEGIN
  SELECT CASE WHEN NOT EXISTS (
    SELECT 1 FROM a3_activation_state g
    JOIN assessment s ON s.assessment_id = NEW.assessment_id
    JOIN inference_attempt a ON a.attempt_id = NEW.attempt_id
    JOIN assessment_snapshot snap ON snap.snapshot_id = s.snapshot_id
    WHERE g.singleton = 1 AND g.state = 'ACTIVE'
      AND s.status = 'INFERENCE_RUNNING' AND s.active_attempt_id = a.attempt_id
      AND a.state = 'INFERENCE_RUNNING' AND a.assessment_id = s.assessment_id
      AND a.generation = s.current_generation AND NEW.generation = a.generation
      AND NEW.snapshot_id = s.snapshot_id AND NEW.snapshot_sha256 = snap.snapshot_sha256
      AND NEW.published_at < a.lease_until
  ) THEN RAISE(ABORT, 'inference_result_publication_not_authorized') END;
END;
```

This guard is **not sufficient authorization**: SQLite cannot validate signatures, trusted time, external revocation freshness, cryptographic hashes or the caller's fence token from these columns. The application transaction must independently verify all of them, active assignment/consent, permitted source, complete snapshot and result digests, exact artifact identity and grant state while holding the write lock. Reviewers must complete and approve the precise table DDL and trigger guard(s), schema SQL normalization, authenticated privilege model, source constraints and time handling before implementation. Never deploy the sketch as-is. DB write access must be restricted to the trusted application/activation account; ordinary requests cannot issue SQL or change markers/triggers.

## Transaction and recovery

Explicit offline operator activation only: stop writers, verify trusted installation, clean exact reviewed commit/tree and A2 evidence, verify signed grant and nonrevocation/freshness, back up database with SQLite consistent-backup API and verify integrity/restore into a separate protected location. Validate exact disabled schema and all rows. Under one `BEGIN IMMEDIATE`, revalidate state and grant, create reviewed additive state/constraints, replace barrier with the exact finally approved guard, insert active marker, validate full resulting schema and commit. Failure/crash before commit rolls back the entire transition; no startup repair. Startup only validates exact disabled or exact approved active schema plus marker and grant; it never migrates. Normal Alembic upgrades and HTTP do not invoke the command. Publication transaction inserts result, updates assessment, terminalizes attempt; rechecks epoch, consent, assignment, exact tree/artifact/snapshot/digest and worker/fence/lease under that same write lock. A revocation transaction serializes with it, and completion after revocation commits must fail.

A populated database must never be rebuilt, dropped, truncated or silently restored. Refuse destructive downgrades. A separately authorized offline barrier-restoration operation may revoke first and atomically reinstate the original unconditional barrier while preserving every row, foreign key, immutable trigger and audit record, with startup recognizing an exact revoked schema. Restore from backup only by separately authorized offline recovery with a documented potential data-loss decision and independent integrity verification; never auto-restore or auto-repair mixed schema. Interrupted or mixed/unknown state refuses startup. Negative tests must cover crash at every step, signing/key/grant tampering, wrong tree/artifact/deployment/scope, expiry, revocation races, replay, fence/lease boundaries, normal startup/Alembic/HTTP cannot activate, populated DB preservation and downgrade refusal.

**Implementation authorization requested:** approve/modify this signature and custody scheme, revocation freshness and clock source, complete reviewed SQL/schema and activation entry point, Windows ownership/reparse verification, exact A2-evidence binding, and rollback/restore controls; then explicitly authorize dormant implementation on the A1 branch. This request is neither implementation authorization nor an A3 activation grant.
