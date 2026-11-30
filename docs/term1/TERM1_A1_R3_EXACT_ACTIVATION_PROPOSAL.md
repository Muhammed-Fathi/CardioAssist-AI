# R3: proposed exact activation state and trust protocol

**Design for review only; no implementation or A3 authority.** This proposal supplements `TERM1_A1_ACTIVATION_SIGNATURE_PROPOSAL.md`. The current unconditional trigger and all historical migrations remain unchanged. The following is the proposed design to authorize for implementation, not a deployed or independently approved security control.

## Trust, A2 evidence, time and freshness

Use the Ed25519 grant/revocation envelope and domain rules in the prior proposal. The protected trust anchor is a strict local JSON `{schema_version, owner_public_key, owner_key_id, reviewer_public_key, reviewer_key_id, deployment_id}` with schema `term1.a3.trust/v1`; public keys are canonical unpadded base64url of 32 bytes, key IDs are SHA-256 of raw public keys, deployment is canonical UUIDv4. Pin its digest and key fingerprints during a two-person, out-of-band owner/reviewer provisioning ceremony; verify protected ownership and full effective DACL and every ancestor at every access. Public keys are not secrets, but unauthorized substitution invalidates the system. Private signing keys never enter the app, AI/OCR worker, Git, CI or Arena. Two separate owner/reviewer identities independently inspect fingerprints and provisioning logs. Rotation requires offline ceremony, revocation and a freshly reviewed tree/deployment policy; no key update from HTTP/config alone.

The A2 evidence envelope is signed with the separately provisioned reviewer key, domain ASCII `cardioassist.term1.a2.evidence/v1` plus NUL and canonical payload JSON as in the grant. Closed payload keys: `schema_version`=`term1.a2.evidence/v1`, `evidence_id` UUIDv4, `reviewer_id` printable ASCII <=128, `completed_at` UTC, `deployment_id`, `reviewed_commit`, `reviewed_tree`, `bundle_dir_name`, `manifest_sha256`, `source_sha256`, exact `sibling_sha256s`, `panel_contract_sha256`, `producer_evidence_sha256`, `verification_report_sha256`, `verdict`=`PASS`. Digests are lowercase 64-hex and code IDs 40-hex. The grant's `a2_evidence_sha256` is SHA-256 of the exact canonical full signed evidence envelope, not a filename or assertion. Grant, A2 evidence, actual trusted local artifact and running clean protected code/tree/deployment must match on every shared field; the report and producer evidence digest refer to separately protected locally validated original evidence, not private contents transmitted to CI. A2 reviewer is distinct from owner, and verification does not itself grant A3. Canonical JSON duplicate/nonfinite/unknown-field rejection and fixed format apply to every envelope.

A freshness statement is a signed owner envelope, domain `cardioassist.term1.a3.freshness/v1` plus NUL. Closed payload: `schema_version`=`term1.a3.freshness/v1`, `deployment_id`, `grant_id`, `revocation_epoch`, `issued_at`, `expires_at`, `statement_id` UUIDv4, `status`=`NOT_REVOKED`. `issued_at < expires_at`, validity <=300 seconds, exact deployment/grant/epoch. Before activation and each publication, verify signature, freshness and `issued_at <= trusted_now < expires_at`; reject future timestamps, clock rollback and inability to establish time. The reviewer must approve the trusted time provider, maximum skew and a rollback-resistant high-water mark outside the DB controlled by a separate protected custodian. Without those components fail closed. Under `BEGIN IMMEDIATE` materialize only a verified same-epoch statement; persist its digest and deadline, and recheck before commit. Signed revocation with strictly higher epoch updates state and restores the unconditional barrier in the same transaction; its commit is the local revocation linearization point. An external revocation may be unknown for up to the freshness lifetime, and disconnect/expiry stops publication. A locally materialized revocation always wins over old freshness. Database backups/clock rollbacks cannot silently resurrect earlier grants; recovery requires checking a separately protected monotonic high-water record. This is a proposed bounded-offline policy, not instantaneous global revocation.

## Exact proposed state DDL and triggers

Create only during explicit, separately authorized offline activation, in the same transaction that replaces the original barrier. No startup, HTTP or normal Alembic upgrade invokes it. Exact proposed SQLite DDL:

```sql
CREATE TABLE a3_activation_state (
  singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
  state TEXT NOT NULL CHECK (state IN ('ACTIVE','REVOKED')),
  deployment_id TEXT NOT NULL CHECK (length(deployment_id) = 36),
  grant_id TEXT NOT NULL CHECK (length(grant_id) = 36),
  grant_sha256 TEXT NOT NULL CHECK (length(grant_sha256) = 64),
  a2_evidence_sha256 TEXT NOT NULL CHECK (length(a2_evidence_sha256) = 64),
  reviewed_commit TEXT NOT NULL CHECK (length(reviewed_commit) = 40),
  reviewed_tree TEXT NOT NULL CHECK (length(reviewed_tree) = 40),
  manifest_sha256 TEXT NOT NULL CHECK (length(manifest_sha256) = 64),
  source_sha256 TEXT NOT NULL CHECK (length(source_sha256) = 64),
  allowed_sources_json TEXT NOT NULL,
  sibling_sha256s_json TEXT NOT NULL,
  revocation_epoch INTEGER NOT NULL CHECK (revocation_epoch >= 0),
  freshness_sha256 TEXT NOT NULL CHECK (length(freshness_sha256) = 64),
  freshness_until TEXT NOT NULL,
  grant_expires_at TEXT NOT NULL
);
CREATE TRIGGER tr_a3_state_no_delete BEFORE DELETE ON a3_activation_state
BEGIN SELECT RAISE(ABORT, 'a3_state_delete_forbidden'); END;
CREATE TRIGGER tr_a3_state_guard BEFORE UPDATE ON a3_activation_state
WHEN NEW.singleton != OLD.singleton OR NEW.deployment_id != OLD.deployment_id
  OR NEW.grant_id != OLD.grant_id OR NEW.grant_sha256 != OLD.grant_sha256
  OR NEW.a2_evidence_sha256 != OLD.a2_evidence_sha256
  OR NEW.reviewed_commit != OLD.reviewed_commit OR NEW.reviewed_tree != OLD.reviewed_tree
  OR NEW.manifest_sha256 != OLD.manifest_sha256 OR NEW.source_sha256 != OLD.source_sha256
  OR NEW.allowed_sources_json != OLD.allowed_sources_json OR NEW.sibling_sha256s_json != OLD.sibling_sha256s_json
  OR NEW.grant_expires_at != OLD.grant_expires_at OR NEW.revocation_epoch < OLD.revocation_epoch
  OR OLD.state = 'REVOKED' OR (NEW.state = 'ACTIVE' AND NEW.revocation_epoch != OLD.revocation_epoch)
  OR (NEW.state = 'REVOKED' AND NEW.revocation_epoch <= OLD.revocation_epoch)
BEGIN SELECT RAISE(ABORT, 'a3_state_transition_forbidden'); END;
CREATE TRIGGER tr_result_insert_a3_guard BEFORE INSERT ON inference_result
BEGIN
  SELECT CASE WHEN NOT EXISTS (
    SELECT 1 FROM a3_activation_state g
    JOIN assessment s ON s.assessment_id = NEW.assessment_id
    JOIN inference_attempt a ON a.attempt_id = NEW.attempt_id
    JOIN assessment_snapshot snap ON snap.snapshot_id = s.snapshot_id
    WHERE g.singleton=1 AND g.state='ACTIVE'
      AND s.status='INFERENCE_RUNNING' AND s.active_attempt_id=a.attempt_id
      AND a.state='INFERENCE_RUNNING' AND a.assessment_id=s.assessment_id
      AND a.generation=s.current_generation AND NEW.generation=a.generation
      AND NEW.snapshot_id=s.snapshot_id AND NEW.snapshot_sha256=snap.snapshot_sha256
      AND NEW.manifest_sha256=g.manifest_sha256 AND NEW.source_sha256=g.source_sha256
      AND NEW.published_at < a.lease_until AND NEW.published_at < g.grant_expires_at
      AND NEW.published_at < g.freshness_until
  ) THEN RAISE(ABORT, 'inference_result_publication_not_authorized') END;
END;
```

The table constraints are defense in depth only: checks for canonical UUID, hex, JSON, signatures, freshness, approved source kind and model/panel/six artifact hashes are application requirements, not fully expressible in this guard. `published_at` is not a trusted clock and SQL alone is not authorization. No untrusted direct database writer may exist. All SQL, column names, schema relationships and interaction with accepted triggers must be independently exercised on synthetic populated databases before approval; do not deploy this DDL as-is.

## Schema states, transaction and recovery

* **Disabled:** exact baseline schema and every accepted trigger, unconditional `tr_result_insert_forbidden` present, no `a3_activation_state` or A3 triggers. Ordinary upgrades preserve it.
* **Active:** exact baseline schema except the one barrier is replaced by exactly `tr_result_insert_a3_guard`, plus exactly the table and state triggers above and one `ACTIVE` row matching verified grant. All pre-existing no-update/no-delete and transition triggers remain exact.
* **Revoked:** same table/state triggers, exactly one `REVOKED` row, no A3 result-insert guard, and the byte-for-byte accepted unconditional `tr_result_insert_forbidden` restored. Grant remains audit evidence; no reactivation of this database state is proposed.

Startup reads `sqlite_master` for complete object names/types/table associations and compares normalized token streams against versioned reviewed SQL (not substring checks), checks table columns, FKs, indexes, exact marker cardinality/state, foreign-key/integrity checks, signed evidence, trust/freshness/high-water and protected code/artifact identity. Any extra/missing/altered object, bad signature, mixed state or inability to verify means fail closed; startup has no repair/migration. Reviewers must freeze the tokenizer/normalizer and all baseline definitions against the actual accepted schema; no claim that current startup implements this.

Activation is an offline distinct privileged command: verify trust, signed grant/A2 evidence and protected exact tree, local filesystem and artifact; validate disabled schema; create and verify protected consistent backup; then `BEGIN IMMEDIATE`, revalidate prerequisites and current trusted time/freshness, create state table/guards, replace barrier, insert active row, validate full active schema, COMMIT. SQLite DDL and marker commit atomically. Publication must hold `BEGIN IMMEDIATE`, verify signed grant, evidence, trusted time/high-water and local freshness, authorized source, active consent/assignment, immutable snapshot and result digest, exact live attempt/generation/worker/fence and strict lease; insert result, update assessment pointer, terminalize attempt, commit, with no HTTP access to activation. A concurrent revocation obtains the same lock and updates marker/epoch and swaps back to the old barrier before commit. No completion after that commit can succeed.

A crash before commit leaves the prior state; a crash after commit leaves the next. Mixed/unknown schema means stop and investigate offline, never repair on startup. Preserve all populated tables and immutable result/audit rows. Destructive downgrade always refuses. An explicit owner-authorized restore may incur data loss and requires verified backup, fresh revocation/high-water and independent approval; it is not an automated downgrade. Synthetic acceptance tests must inject a crash at each statement and race revocation/lease/consent, verify all three exact states, detect extra/substituted SQL and preserve populated rows. Request explicit owner and independent reviewer authorization for dormant implementation only after they accept this specification and its open trust/time decisions; A3 remains separate.
