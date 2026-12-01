# Term 1 A1.2-R2 — Contemporary admission DESIGN for the one bounded historical bundle (design only; not executed; not ratified; not an authorization)

- **Status:** `CONTEMPORARY_ADMISSION=DESIGN_COMMISSIONED` — **design and independent design review only**. This document is the single commissioned design. It is not a grant, not an A2 procedure, not a merge, and not an authorization to access, copy, open, hash, deserialize or execute anything historical. **Historical artifact admission remains `CLOSED` in every environment; every production gate in `term1_ai_worker/verify_local_bundle.py` is unmodified and remains so.**
- **Date:** 2026-12-01 (UTC) · **Branch:** `arena/86a17d3f-cardioassist-ai` · **Stage:** A1.2-R2 of the Candidate-A checkpoint (A1.1 and A1.2 native synthetic scopes ACCEPTED; A2/A3/B not authorized)
- **Owner decision of record:** `TERM1_A1_2_R2_CONTEMPORARY_ADMISSION_OWNER_DECISION.md` §5 (`DESIGN_COMMISSIONED`, 2026-12-01; design-phase authorization only; every later consequence reserved to the owner)
- **A1.3-R1 design corrections (this revision):** incorporate the independent design review of 2026-12-01 — CA-F01 (marker authentication split, §5), CA-F02 (continuous-custody selection, §7), CA-F03 (Ed25519 authorities and an external high-water anchor, §8–§9), CA-F04 (exact schema reconciliation, §10), CA-F05 (runtime split and corrected gate sequence, §6, §12), CA-F06 (reuse map and amendment wording, §3, §13). The present-day direction is accepted in principle; this document is **not** ready for owner ratification until the owner acts on §15 and §17.
- **Governance:** `HISTORICAL_ADMISSION=CLOSED` · `HISTORICAL_MARKER_PROVENANCE=UNRESOLVED` · `HISTORICAL_PRODUCER_VERSIONS=UNPROVEN` · `HISTORICAL_REPRODUCIBILITY=UNPROVEN` · `A2=NOT_RUN` · `A3=NOT_AUTHORIZED` · `B=NOT_AUTHORIZED` · `C3=READINESS_ONLY`
- **One-file rule in this design:** **one** admission path, built **only** from existing reviewed components (§3). No parallel verification architecture. Narrowly reviewed integration seams (§3.1) are the only permitted extensions and each is a separate review.

---

## 0. Mandatory statement carried by every record produced under this design

> `historical provenance: UNRESOLVED`
>
> Everything any execution under this design can establish is a **present-day fact** about the captured bytes as they exist on the verification date. It establishes **nothing** about the 2026-10 production run that originally produced them: not producer identity, not producer version, not marker validity, not reproducibility, not clinical validity, not fitness for any use.

Any record, log line, verdict, README, notebook entry, commit message or publication that cannot carry this statement is out of scope of this design and must fail closed. A contemporary admission path that can emit a record without this statement fails its own acceptance review (binding property 5 of the owner decision).

## 1. Scope, non-goals, standing invariants

In scope (design only): the complete, ordered design for a future, separately granted **contemporary admission** of exactly one artifact — bundle directory `cai_real_cleveland_d047_20261027T070610Z_deffa577` — based solely on present-day, independently verifiable, authenticated evidence.

Out of scope, unconditionally, forever unless separately and explicitly granted by the owner:

- A3, B, any merge, any migration, any ORM change, any database connection, `inference_result` access, persistence, patient-visible display, clinical deployment claims.
- Historical marker provenance discovery (never reopened).
- Lifting any production gate in `verify_local_bundle.py` (`producer_compatibility_unproven`, `deserialization_custody_unproven`, `verified_byte_loader_not_implemented`).
- Creating, synthesizing, reconstructing or "recovering" the producer signing key, or any historical private key.
- Retraining, evaluation-on-new-data, substitution of the model, or any UCI-412/dataset work.

Standing invariants (restated because the design must fail closed on any of them):

1. `HISTORICAL_MARKER_PROVENANCE=UNRESOLVED` in this document, in every record it generates, and in every publication derived from it.
2. `HISTORICAL_PRODUCER_VERSIONS=UNPROVEN` · `HISTORICAL_REPRODUCIBILITY=UNPROVEN`.
3. No historical artifact is accessed and nothing historical is deserialized under the design-phase authorization. Execution — even a single dry-run — requires a further, explicit owner grant (§12).
4. Owner retains final ratification; Central Engineering is the independent reviewer; Arena/Arena 2 are not reviewers and not access points.
5. Linux-sandbox evidence (Python 3.11.2) is a separate evidence class from owner-native Windows evidence (Python 3.12.9) and never substitutes for it.
6. Warnings are errors **before** any deserialization scope is entered; the `InconsistentVersionWarning` tripwire is preserved.

## 2. The one artifact and its present-day identity binding

**Artifact under design (the only one):** directory `cai_real_cleveland_d047_20261027T070610Z_deffa577`, the D-047 Cleveland bundle: model `cai_real_da-a2_da_a2_resting_v1` v0.2.0 (L2 logistic regression); protocol `CAI-D047-CLEVELAND-EXPLORATORY-V1`; execution profile `CLEVELAND_D047_FROZEN_V1`; panel `da_a2_resting_v1` v1.0.0 (contract sha `c18ad4cd2cf08f6fefb2e340573760da7000bc1d8eb4ad38783b873c018e57b8`); features age/sex/cp/trestbps/restecg; serving `RESEARCH_ONLY`; `clinical_use_authorized=false`.

**Manifest identity literals (expected values an execution must reproduce; recorded in the reviewed documents, never re-derived by trusting the bundle alone):**

- `manifest_sha256` = `089f931be27be67606b9d2622beea54208976f1743a70909029619f50a6e5d4a`
- `source_sha256` = `a74b7efa387bc9d108d7d0115d831fe9b414b29ae7124f331b622b4efa0427c8`
- the six sibling digests pinned by the manifest's `files` table (model.joblib, preprocessing.json, calibration.json, shap_background.json, evaluation_summary.json, protocol.md), together with exact `size_bytes`, as recorded in the A1.2 capture/authentication implementations.

**Present-day authentication (exactly what "authentication" means here):**

1. The captured byte inventory of the six siblings + manifest + acceptance marker is hashed on the execution machine; every digest and size must equal the independently recorded expected values. Any mismatch ⇒ refuse (`artifact_identity_mismatch`), record, stop.
2. The manifest's authenticated identity — model id/version, protocol, execution profile, panel id/version/contract sha — is verified **before any loader is entered** (the `manifest_identity_mismatch` check in `term1_ai_worker/conditional_historical.py::evaluate_conditional`). Note: `term1_ai_worker/captured_bundle.py::verify_captured_bytes` performs byte authentication only; the identity check lives in `conditional_historical.py`, not in the capture verifier.
3. The exact runtime that may ever be present is `CANDIDATE_PINS` (defined in `term1_ai_worker/empirical_authorization.py`: Python 3.12.9 · numpy 1.26.4 · scipy 1.15.3 · scikit-learn 1.6.1 · joblib 1.4.2 · threadpoolctl 3.6.0 — six pinned distributions), measured via `term1_ai_worker/empirical_compatibility.py::candidate_runtime()` and enforced with exact dict equality by `term1_ai_worker/conditional_historical.py::exact_runtime_pins` — no inference, no fallback.
4. The directory name is binding: anything other than `cai_real_cleveland_d047_20261027T070610Z_deffa577` in the expected location is a refusal, not a warning.

None of this establishes anything about 2026-10. It establishes: **these exact bytes, authenticated today, under this custody, under these pins.** That is the entire evidentiary ceiling of this design.

## 3. Reuse map — existing reviewed components only (no parallel architecture)

| Design stage | Component (reviewed) | What it actually does |
|---|---|---|
| Byte capture (handle-pinned) | `term1_ai_worker/windows_bundle_capture.py` (A1.1-R2 accepted) | handle-pinned inventory capture; never reopens a path |
| Snapshot bounds | `term1_ai_worker/captured_bundle.py::snapshot_captured` (A1.2) | immutable-byte inventory; `MAX_FILE=64 MiB` / `MAX_TOTAL=128 MiB` caps; planted-sentinel fast path; unknown inventory refused |
| Manifest HMAC + sibling digests + marker **consistency** | `captured_bundle.py::verify_captured_bytes` (A1.2) | see §4 and §5 for what this does and does NOT authenticate |
| Manifest identity **before** load | `conditional_historical.py::evaluate_conditional` | `manifest_identity_mismatch` seam; `runtime_pin_mismatch` defense-in-depth revalidation after the measured runtime call |
| Exact runtime pins | `conditional_historical.py::exact_runtime_pins`; `CANDIDATE_PINS` in `empirical_authorization.py` (six pinned distributions); `empirical_compatibility.py::candidate_runtime` measures the candidate | exact dict equality; Linux 3.11.2 refused |
| Warnings-strict scope before loaders | `conditional_historical.py::warnings_strict_scope` | all warnings → errors incl. `InconsistentVersionWarning`, entered before any loader invocation |
| Source→stage byte-stable handoff | `staged_integrity.py::verify_source_and_stage` | exact-byte source↔stage comparison + marker digest pin; never reopens a path |
| Two-account NTFS protected custody | `windows_protected_staging.py`, `windows_custody.py`, `windows_stage_security.py`, `windows_stage_worker_probe.py` (A1.1-R2 accepted, unmodified) | two accounts, private ACLs, Job-Object containment, cleanup verification |
| Numerical oracle | `independent_checks.py::verify_numerics` | 32-coalition permutation Shapley cross-check; raw + calibrated log-odds; TOLERANCE 1e-7; background in-memory only |
| Fixture verification | `synthetic_verification.py::verify_fixed_synthetic_fixtures` | exact fixture inventory; missingness abstention; repeatability; registered LIME policy |
| LIME projection | `term1_ai_worker/lime_wire.py::project_lime` + `backend/app/term1_c2/lime_evidence.py` (`POLICY_SHA256 = 910e574f0a5a2abc68d0c5ccd37ff011d088ad787ba55bc2e00a4894d41f6e61`) | CERTIFIED only when every registered gate passes; otherwise WITHHELD_QUALITY_NOT_MET with zero weights projected |
| Scientific wire | `scientific_wire.py::project_scientific` | synthetic-result projection with its own structural/numeric self-check |
| Disabled IPC (synthetic only, A1.3) | `term1_ai_worker/synthetic_ipc_harness.py`, `synthetic_ipc_worker.py` | fabricated-artifact loopback execution; backend-side validation; NOT admission |
| Authorisation/evidence strict parsers (PROPOSED review contracts) | `empirical_authorization.py` | `term1.a2.empirical-authorization/v1` parser; `term1.a2.empirical-evidence/v1` parser; `build_empirical_evidence_record` is an UNCONDITIONAL refusal (`historical_evidence_issuance_closed`); envelope round-trip; expected-reference symmetric semantics |
| Production gates | `term1_ai_worker/verify_local_bundle.py` | unchanged; admission CLOSED |

### 3.1 Narrowly reviewed integration seams (the only permitted extensions)

Each extension below is a **separate, small, independently reviewed change** — never merged silently into this design, never a parallel architecture:

1. `term1_ai_worker/historical_loading_seam.py` (FUTURE) — the continuous-custody deserialization seam selected in §7.2. Scoped review only: no re-review of unchanged A1.1 components is required merely because this seam is added.
2. `term1_ai_worker/high_water_anchor.py` (FUTURE) — the external anti-rollback anchor client of §9.6. Scoped review.
3. `term1_ai_worker/contemporary_evidence.py` (FUTURE) — the `term1.contemporary-admission-evidence/v1` parser of §10.2. Scoped review; does not alter the v1 parser.

Any other extension, alternative route, "verified differently" mechanism or shadow loader is refused by default and would require full re-review from A1.1 onward.

## 4. Original producer authentication — precise statement and its limits

`verify_captured_bytes` performs **signed-manifest authentication** of the captured inventory: it verifies the producer HMAC (`hmac-sha256-local-producer-v1`) over the manifest core; the manifest's own digest must equal the independently recorded expected manifest digest; the six siblings are integrity-checked against the manifest's `files` table (exact `size_bytes`, exact lowercase SHA-256); the marker is parsed (not authenticated — see §5); quarantine/unknown inventory are refused.

Under this design:

1. The HMAC check is performed **only** if the owner-local producer key material already exists in owner custody from the 2026-10 production context, accessed **read-only**, inside the two-account boundary, never copied, logged, printed or echoed. No such key is ever created, reconstructed or substituted.
2. **If the producer key is not found in owner-local custody: refuse (`producer_key_not_in_owner_custody`). No substitute, no reconstruction, no new key, no test key. STOP and return to the owner.**
3. A passing HMAC establishes only: *the captured manifest is exactly the manifest authenticated by whatever entity held this key at capture time*. It does **not** establish who that entity was, when, or under what versions. Recorded verbatim as `producer_authentication: KEY_CUSTODY_MATCHES_CAPTURED_BYTES` — never as "producer verified".
4. HMAC failure ⇒ refuse (`producer_hmac_mismatch`), record, stop. No downgrade to "unverified but present".
5. Test-only HMAC keys used by the synthetic suite must never be usable here; the recorded key id is the recorded producer key id, never a fixture id.
6. **Sibling byte integrity** (§2.1, manifest files table) is a separate leg from **signed-manifest authentication** (this section): both must pass, but neither says anything historical beyond the bytes themselves.

## 5. Historical marker consistency — consistency is not provenance

The acceptance marker is **unsigned**. It is never rewritten, re-signed, repaired, replaced or edited. The four distinct marker-related facts, exactly:

| Fact | What it establishes | How |
|---|---|---|
| Signed-manifest authentication | manifest authenticity (§4) | `verify_captured_bytes` |
| Sibling byte integrity | the six siblings match the manifest's pinned digests/sizes | `verify_captured_bytes` files-table check |
| Marker consistency | the marker parses under the accepted schema (`bundle_acceptance/v1`; `accepted_for_loading is True`; directory-name binding; `expected_source_sha256` binding), AND the marker digest equals an independently reviewed expected digest (`expected_marker_sha256`) — never a digest learned from the marker itself; `require_quarantine_free` holds | marker parse + binding + `expected_marker_sha256` pin supplied from independently reviewed evidence |
| Independently witnessed present-day marker pinning | the owner witnessed, on this date, the marker digest and recorded it out-of-band BEFORE the execution begins (witness signature, timestamp, protected audit reference) | owner-side witness record; the design treats the pin as input, not as proof |
| Historical marker provenance | **UNRESOLVED** | never established by this design; recorded verbatim in every artifact |

Binding rules:

1. Any failed consistency leg refuses (`marker_consistency_failed` / `marker_pin_mismatch`, whichever fires) — record, stop.
2. Passing consistency proves only marker↔bytes internal consistency **as of today** plus a present-day witnessed pin. It does not prove the marker was produced by the 2026-10 run, that it is the original acceptance marker, or that any producer-side claim inside it is true. The pin authenticates bytes; it cannot resurrect history.
3. Every record emitted by any execution carries `marker_provenance: UNRESOLVED` as a required field; a missing field is a contract violation and a refusal.

## 6. Runtime and execution sequencing — the two runtimes, measured

Two distinct Python environments exist and are never interchangeable:

| Role | Environment | Content | Protection |
|---|---|---|---|
| Custody worker (staging, capture, account separation) | The accepted machine-wide embeddable Python at `C:\Program Files\CardioAssist-A1-Python3129\python.exe` (A1.1-R2 accepted boundary) | standard library only; **no NumPy/SciPy/scikit-learn/joblib** | two NTFS accounts, protected ACLs, Job Object, no network |
| ML execution runtime (load, compute, verify) | The full pinned `.venv-ai-worker` (Python **3.12.9**; numpy 1.26.4, scipy 1.15.3, scikit-learn 1.6.1, joblib 1.4.2, threadpoolctl 3.6.0) | the reviewed ML runtime | **same** two-account, Job-Object and no-network discipline; the venv tree is read-only to the unprivileged stage account from job start until cleanup is verified; `pip check` and `pip freeze` recorded verbatim |

Measured facts, not assumptions: preflight records `sys.executable`, `sys.version` and the resolved distributions (importlib.metadata) for the exact interpreter that will enter the deserialization scope; `exact_runtime_pins` runs on that measured output; any missing or mismatched distribution ⇒ STOP (`runtime_pin_mismatch`). The embeddable interpreter is never assumed to contain ML packages, and the full ML runtime is never assumed to be as isolated as the embeddable boundary — each is verified, independently, at job start.

## 7. Continuous protected custody through the actual deserialization boundary — selected design

### 7.1 Selection (CA-F02)

**The design selects option (a): continuous protected custody through the actual deserialization boundary.** Option (b) (call-time path verification, weaker attestation) from the prior revision is **withdrawn** and is not presented as an admissible route to A2 acceptance evidence. No private artifact access occurs now; this section defines the future, separately reviewed mechanism only.

### 7.2 The minimal seam to build later (scoped review, not built here)

`term1_ai_worker/historical_loading_seam.py` (future), invoked only inside the two-account Job-Object boundary:

1. **Precondition:** §2 authentication, §4 producer HMAC, §5 marker consistency, §6 runtime pins, §8 authorization (parsed, verified, non-revoked, unexpired) all pass; otherwise the seam is never entered.
2. The capture is opened **once** with an OS handle (no pathname string reaches any loader); the captured byte inventory lives in immutable buffers owned by the seam.
3. Deserialization (only the already-reviewed `joblib` pin) reads from those buffers under the warnings-strict scope; the same Job Object, the same two accounts, and the same private ACLs remain in force from job start through verification and until cleanup is verified.
4. Verification (fixtures, numerics, LIME policy, repeatability, missingness) executes inside the same boundary; buffers are released; staged and captured inventories are destroyed; the cleanup report (handles closed, processes exited, directories empty or removed, ACLs restored) is a required output — an unsigned aggregate, never a score.
5. The historical loader stays **CLOSED** in every other path. The seam is the only place deserialization may ever occur, and exists as reviewed source only after a separately granted implementation step (§12).
6. Any breach (handle duplication detected, ACL drift, descriptor mismatch, quarantine reappears, unexpected process) ⇒ refuse (`custody_breach`), abort the attempt, return to owner. No repair in flight.

`from_verified_synthetic_bytes` in `ai/inference.py` remains a **call-time path-authentication** seam for synthetic fixtures and is **not** custody; it is not used for any historical artifact and is not presented as such.

## 8. Two authorities, separated — Ed25519, not HMAC (CA-F03)

The producer HMAC (`hmac-sha256-local-producer-v1`) is preserved exactly as-is (§4). Future authorization and evidence authorities use **distinct Ed25519 signing authorities**, aligned with the existing activation-signature architecture (`TERM1_A1_ACTIVATION_SIGNATURE_PROPOSAL.md`: RFC 8032, 32-byte public keys, 64-byte signatures, `key_id = SHA256(raw public key)`, unpadded base64url, canonical JSON, domain separation with one NUL byte):

| Role | Authorizes | Domain prefix | Key |
|---|---|---|---|
| Authorization authority | `term1.a2.contemporary-authorization/v1` (or its ratified name) grants this exact execution of this exact artifact | `cardioassist.term1.contemporary.authorization/v1` NUL | Ed25519 keypair A |
| Evidence authority | the contemporary execution-derived evidence record MINTING (G4 only) | `cardioassist.term1.contemporary.evidence/v1` NUL | Ed25519 keypair E (separate key, separate custody, separate domain) |

Explicit rules:

1. **No HMAC is used for these roles.** An HMAC secret is symmetric: anyone who can verify can forge. Ed25519 signatures authenticate origin; verification never implies signing ability. Signature verification is never "decryption"; decryption is never involved.
2. No keypair is shared between roles. Any future shared-key proposal requires a written trust-implication justification approved by Central Engineering in advance; this design proposes none.
3. Canonical signed bytes = `domain_prefix || 0x00 || canonical_json(payload)` with `sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False`, UTF-8; duplicate keys, NaN and noncanonical encodings are unrepresentable to the verifier.
4. `key_id = SHA256(raw 32-byte public key)`; records carry `key_id`, never raw keys; the two `key_id`s are disjoint and recorded at provisioning time.
5. **Independent trusted public-key provisioning:** both public keys (and their fingerprints) are pinned in a separately reviewed, root-owned deployment trust file outside Git, outside the bundle, outside the database, installed by an out-of-band two-person ceremony that verifies both fingerprints independently on both sides; any change is a new out-of-band ceremony and revokes prior trust — never an HTTP, CLI or environment toggle. This design provisions nothing.
6. **Trusted time and expiry:** authorization payloads carry `issued_at`, `not_before`, `expires_at` (UTC `YYYY-MM-DDTHH:MM:SSZ`); validity requires `not_before <= trusted_now < expires_at`; trusted time comes from the owner-witnessed custody boundary (never from the request/response/network), and a missing or ambiguous trusted clock is a refusal, not a fallback.
7. Role domains, key ids and canonical signed bytes are fixed before provisioning; changing any of them revokes prior trust.

**A valid signature is never proof that an execution occurred.** Execution is established only by the execution report (§10) bound to the actual run and its verified cleanup — never by a signature over a caller-supplied dictionary.

## 9. Trusted provisioning, key lifecycle and the external high-water anchor (CA-F03)

Provisioning (future, owner-local, offline, operator-witnessed; **not authorized by this design**):

1. Two Ed25519 keypairs generated offline inside the protected custody directory; private keys never leave it; public keys fingerprinted and pinned per §8.5; no copies, no export, no network destinations, no removable media, no logs.
2. **Separate roles and domains from the A3 activation signature architecture** — authorization/evidence keys for this admission path are distinct from any A3 grant key; sharing is refused.
3. **High-water anchor — the independent component a digest-chained ledger cannot provide.** A locally stored ledger and its head can be rolled back together by restoring an older backup, and no ledger-internal check can detect that. Therefore this design requires an **external high-water anchor**: a monotone record of the highest revocation epoch ever issued, kept **outside** the execution host's restorable state. Acceptable mechanism classes (owner selects one in G2; CE reviews):
   - (i) owner-witnessed WORM/printout: each epoch advance is printed, signed by the owner, and countersigned by the reviewer; the printed digest is the anchor; restoration compares the database/ledger epoch against the witnessed printout; or
   - (ii) an external append-only transparency log/ledger service operated outside the execution domain, consulted read-only at startup and before any use of any authorization, with the anchor digest recorded in the execution record; or
   - (iii) a separate hardware-backed monotonic counter on the owner-witnessed custody workstation, verifiable only by the two-account boundary.
   Whatever class is chosen, the anchor must be (a) strictly append-only, (b) outside the restorable backup set, (c) verifiable without the private keys, and (d) consulted before any authorization is honored.
4. **Restoration rules:** any backup/snapshot restore is followed by an anchor consultation before any use; if the restored state's revocation epoch is below the anchor, the restored state is refused for authorization purposes (`high_water_rollback_detected`) — recovery is rollback-of-trust, never silent acceptance; an older backup can restore bytes but never resurrect revoked authorization.
5. **Atomicity and crash boundaries:** issuance/revocation updates the protected ledger inside one `BEGIN IMMEDIATE`; the anchor advance happens **after** local commit and **before** the new epoch is honored anywhere (write → fsync → anchor advance → honor); a crash anywhere before the anchor advance leaves the system at the previous epoch (fail closed); a crash after anchor advance but before local commit leaves the anchor ahead of the ledger — also fail closed; the owner resolves explicitly, never automatically. A record consumed out of order is a `ledger_fork_detected` refusal.
6. **Unavailable or rolled-back anchor ⇒ fail closed** (`high_water_anchor_unavailable`) for every authorization/evidence check; nothing executes, nothing is admitted.
7. **Rotation:** new keypair + new `key_id`; old keys sealed read-only (verify-only, never sign); rotation is a witnessed event with a recorded review-record digest; old public keys remain pinned for verification of pre-rotation records only.
8. **Emergency revocation:** owner-witnessed anchor advance to epoch N+1 with reason code `owner_revoked | compromise | superseded`; every check at epoch ≤ N refuses thereafter; revocation does not require the ledger to be healthy (this is why the anchor is independent).
9. **Trust assumptions, recorded verbatim:** (i) the two public keys pinned in the root-owned trust file are exactly the two keys the owner witnessed; (ii) the anchor mechanism (printout/log/counter) is outside the restorable backup set and outside the adversary model of a single-host compromise; (iii) the adversary may control either account but not both simultaneously at job start; (iv) CE review and owner ratification gate the seam code; none of these assumptions can be weakened by environment variables, config files or CLI flags.
10. No real key material is created, read, copied or accessed by this design. Provisioning is G2 of §12 only after G1.

## 10. Execution-derived, authenticated evidence — and the exact schema reconciliation (CA-F04)

### 10.1 What exists today (unchanged)

- `term1.a2.empirical-evidence/v1` (PROPOSED review contract, UNRATIFIED) is parsed by `empirical_authorization.parse_empirical_evidence_record`. It **requires** the twelve exact-`True` execution controls, a fixed historical literal set, verdict `PASS`, fixed provenance semantics, and carries **no** marker-provenance, execution-identity, authorization-digest or review-binding fields. It cannot express "contemporary present-day verification with provenance UNRESOLVED".
- `build_empirical_evidence_record` is an **unconditional refusal** (`historical_evidence_issuance_closed`) in the reviewed candidate. The current parser **cannot** accept a contemporary record; nothing in this design changes that.
- Test-only envelopes used by the A1.2 suite are test fixtures; they are labelled test-only and are never evidence.

### 10.2 What the design proposes (NEW, PROPOSED, UNRATIFIED; separate schema id; v1 untouched)

A new schema id `term1.contemporary-admission-evidence/v1` with the following exact differences from v1:

| Element | v1 (`term1.a2.empirical-evidence/v1`) | contemporary v1 |
|---|---|---|
| verdict | `PASS` only | `CONTEMPORARY_ADMISSION_VERIFIED \| REFUSED` + closed `reason_code` set (`custody_breach`, `authentication_failed`, `runtime_pin_mismatch`, `fixture_inventory_mismatch`, …) |
| provenance | fixed historical literal | single constant `PROVENANCE_UNRESOLVED = 'HISTORICAL_UNRESOLVED'`; exact-string equality enforced by the parser; no booleans, no flags, no presence-only checks |
| marker | not expressed | `marker_provenance: UNRESOLVED` required; missing/invalid ⇒ refusal |
| execution identity | not expressed | `execution { execution_id (UUIDv4), commit, tree, deployment_id, attempt_sha256 }` where `attempt_sha256 = SHA256(canonical({assessment_id, attempt_id, generation, fence_token, snapshot_sha256}))` — digests only, never raw ids |
| authorization binding | not expressed | `authorization_sha256 = SHA256(canonical(authorization_record))` required; absence/mismatch ⇒ refusal |
| review binding | not expressed | `review_record_sha256` required; absence ⇒ refusal |
| custody outcome | not expressed | `custody { custody_verdict, cleanup_verdict, breach_count (int == 0), job_object_closed (true) }` required |
| runtime evidence | not expressed | `runtime { pin_verdict, python (exact), distributions (exact) }` required |
| scientific outcomes | limited | `fixtures { exact_inventory_verdict, coalitions_evaluated (==32), max_abs_discrepancy (finite float ≥ 0), repeatable (true) }`, `lime { status ∈ {CERTIFIED, WITHHELD_QUALITY_NOT_MET}, policy_sha256 }` |
| size | ≤ 16,384 B | ≤ 16,384 B (unchanged bound) |
| content bans | paths/keys/rows/scores forbidden | identical bans |
| signature | HMAC envelope around record | Ed25519 signature by the evidence authority only — and **only after G4** (§12); the record signed at G3-time does not exist |
| parser | `parse_empirical_evidence_record` | NEW `term1_ai_worker/contemporary_evidence.py::parse_contemporary_evidence_record` (future, scoped review); closed key-set; exact types; canonical re-encoding equality; `PROVENANCE_UNRESOLVED` equality; custody/cleanup/breach invariants enforced; failure ⇒ refusal |

Encoding: the same strict canonical JSON used across the contracts (sort keys, minimal separators, `allow_nan=False`, UTF-8, duplicate keys unrepresentable). One internal representation of unresolved provenance exists — the constant `PROVENANCE_UNRESOLVED` — and no component accepts any other spelling.

**Versioning rules:** v1 stays byte-frozen and keeps its parser; the contemporary schema is additive under its own id; neither ratification implies the other; test-only envelopes remain test-only under both ids; no operational code path consumes either schema in A1.x; an unratified schema is never operationalized — a G4 decision is required for the contemporary schema and a separate G4-class decision for v1.

### 10.3 Issuance sequencing (resolving the prior G3/G4 inconsistency)

- **G3 (execution grant) produces NO signature and NO evidence record.** It produces an unsigned, clearly labelled `UNRATIFIED_ISSUANCE` aggregate: the exact preconditions log, the execution verdict inventory (fixtures, numerics, LIME, repeatability, custody, cleanup) and the mandatory `marker_provenance: UNRESOLVED` — bound to the actual execution and its verified cleanup. It is not admissible as admission evidence for anything.
- **G4 (issuance consequence authorization)** may authorize the evidence authority to mint `term1.contemporary-admission-evidence/v1` from the G3 execution transcript. Only after G4 does a signed record exist.
- **A retrospective signature over a caller-supplied report is not execution proof** and is unrepresentable to the G4 seam, which must reconstruct the evidence from the recorded execution transcript, not from any caller's copy.

## 11. Independent numerical checks, LIME policy, missingness, repeatability, refusals

Reused verbatim from A1.2 (see `TERM1_A1_2_CONDITIONAL_HISTORICAL_BUNDLE_VERIFICATION.md` §3):

1. **32-coalition SHAP oracle** (`independent_checks.verify_numerics`): exactly `coalitions_evaluated == 32`; TOLERANCE 1e-7; raw **and** calibrated log-odds checked; discrepancy reported as a non-negative finite float; background in-memory only.
2. **Exact fixture inventory** (`expected_fixture_inventory`): exactly two `VERIFIED` + two `ABSTAINED_OPTIONAL_FIELD_MISSING`, exact key sets, `repeatable is True`; any deviation ⇒ `fixture_inventory_mismatch`.
3. **Registered LIME policy only**: `POLICY_SHA256 = 910e574f0a5a2abc68d0c5ccd37ff011d088ad787ba55bc2e00a4894d41f6e61`; CERTIFIED only when every registered fidelity/stability gate passes; otherwise **WITHHELD_QUALITY_NOT_MET**, zero projected weights (never zeros-as-explanations).
4. **Missingness**: optional `trestbps`/`restecg` missing with recorded `missing_reasons` ⇒ `ABSTAINED_OPTIONAL_FIELD_MISSING`; absent/invalid reason ⇒ refusal. Missingness abstention happens **before** any predictor call (proven by the A1.3 isolated-worker abstention control).
5. **Repeatability**: double prediction; explanations and LIME state sha256 must match exactly; mismatch ⇒ refusal.
6. **Refusal controls** per parser/capture/pins/quarantine/identity/handoff/custody; unconditional refusals are never weakened, stubbed or "fixed" to let a run pass.

## 12. The future A2 procedure — exact sequence and gates (CA-F05 corrected)

Gates are owner acts; review gates are CE acts; each is fail-closed and ordered. **No step is authorized by this document.**

- **G0 — Independent design review.** CE reviews this document and the §13 amendments. Rejection ⇒ return to design. Until G0 passes, nothing else exists.
- **G1 — Design ratification.** Owner signs the ratification text (§14) at a named commit/tree. Not a G2/G3/G4 grant.
- **G2 — Provisioning authorization.** Owner authorizes the offline two-keypair Ed25519 provisioning + trust-file pinning + anchor selection (§8–§9). Provisioning is not execution.
- **G2.5 — Disabled candidate implementation and verification.** A separately reviewed implementation lands the §3.1 seams (`historical_loading_seam`, `high_water_anchor`, `contemporary_evidence` parser) exercised **only on fabricated synthetic artifacts** with the A1.3-style isolated IPC harness; the historical path remains closed throughout. CE independently verifies. This step exists so that the first historical execution ever attempted is not the first execution of the seam.
- **G3 — Exact owner-local execution authorization.** Owner grants, in writing: commit/tree, deployment id, owner + reviewer boundary identities, attempt budget (**one**), §7.2 seam in force, anchor class, trusted-clock source. Output: the **unsigned** G3 aggregate of §10.3 (never a signature).
- **G4 — Issuance/admission consequence authorization.** After independent CE review of the G3 record, the owner separately authorizes (or declines) minting the `term1.contemporary-admission-evidence/v1` record and any later consequence. Only G4 can open the contemporary issuance seam; `historical_evidence_issuance_closed` in `empirical_authorization.py` remains the default for the v1 path regardless.

**G3 sequence (fail-closed; one attempt; every step emits a record line):**

1. Preflight: `git fetch`; HEAD/tree/ancestry vs the granted commit; worktree clean; `pip check` and `pip freeze` verbatim on the full ML runtime; `sys.executable`/`sys.version`/distributions recorded; runtime pins exact equality; `python -V` recorded. Any deviation ⇒ STOP, `environment_mismatch`.
2. Handle-pinned capture; snapshot bounds (`MAX_FILE`/`MAX_TOTAL`, planted-sentinel fast path, unknown inventory refused). ⇒ STOP, `snapshot_rejected`.
3. Present-day authentication per §2 (digests+sizes exact; identity mapping match **before** loader; directory-name binding). ⇒ STOP, `authentication_refused`.
4. Producer HMAC per §4 (§4.2 if key absent). ⇒ STOP, refusal.
5. Marker consistency and witnessed pin per §5. ⇒ STOP, refusal.
6. Authorization verification per §8 (parse, boundary binding, anchor-fresh epoch check, review-record presence, symmetric expected-reference check, validity window). ⇒ STOP, refusal.
7. Two-account staged handoff per §7.2 (source↔stage byte-equal; custody counter 0). ⇒ STOP, `custody_breach`.
8. Warnings-strict scope entered; deserialization via the §7.2 seam only; scope exited. Any warning-as-error ⇒ STOP, `warning_under_deserialization`.
9. Fixture verification per §11 (oracle; exact inventory; LIME policy; missingness; repeatability). ⇒ STOP, verdict inventory mismatch.
10. The §10.3 unsigned aggregate is assembled by the pipeline from actual outcomes; it either carries `CONTEMPORARY_ADMISSION_VERIFIED` or `REFUSED` with closed reason code; it always carries `marker_provenance: UNRESOLVED`.
11. Cleanup verified: buffers released; captured/staged inventories destroyed; handles closed; processes gone; directories empty/removed; ACLs restored. `cleanup_verdict` must be `VERIFIED`.
12. Outputs: exactly the §10.3 aggregate plus the preconditions log. Nothing else is written anywhere; nothing is transmitted.

**Stop conditions voiding an attempt outright (no retry without a new G3):** custody breach; any digest/identity mismatch; any warning escaping the strict scope; missing producer key; anchor unavailable or rolled back; revocation found mid-attempt; unknown inventory; any step reaching network/DB/subprocess it was not granted; any output missing the §0 statement; any signature produced before G4.

## 13. Proposed policy amendments (exact texts; for independent review; NOT applied)

**CA-ADM-01 — verification-document status header.** Set the Status field of `docs/term1/TERM1_A1_2_CONDITIONAL_HISTORICAL_BUNDLE_VERIFICATION.md` to include:

> `… A contemporary admission DESIGN (`docs/term1/TERM1_A1_2_R2_CONTEMPORARY_ADMISSION_DESIGN.md`) is commissioned (owner, 2026-12-01, design phase only) and under independent design review; it authorizes nothing. `HISTORICAL_ADMISSION=CLOSED`; `HISTORICAL_MARKER_PROVENANCE=UNRESOLVED`.`

(The acceptance-side status line was already published additively; this completes the design pointer on review approval only.)

**CA-ADM-02 — mandatory UNRESOLVED clause for all contemporary records.** Add to `docs/term1/TERM1_A1_EMPIRICAL_RATIFICATION_DRAFT.md` (or its successor):

> Every contemporary admission or A2 procedure under this repository must carry `historical provenance: UNRESOLVED` and `marker_provenance: UNRESOLVED` verbatim; every contemporary evidence record must carry `provenance: HISTORICAL_UNRESOLVED` as the single `PROVENANCE_UNRESOLVED` constant. A record or verifier accepting any other spelling is structurally invalid and must be refused. No clause of this ratification may be read as establishing, implying or encoding historical producer identity, historical reproducibility, historical marker validity, clinical validity, A3, B or activation.

**CA-ADM-03 — issuance-seam reachability.** Add:

> Opening the historical evidence-issuance seam (`build_empirical_evidence_record`) or the contemporary issuance seam is a separate, explicit, owner-granted ratification (a G4-class decision each). Neither is implied by design review, design ratification, provisioning authorization, implementation of the disabled candidate, execution grant, execution success, or any signature validity. Until such a grant exists, `historical_evidence_issuance_closed` stands for v1 and the contemporary parser remains absent/unratified; any code path reaching either is a defect.

**CA-ADM-04 — no parallel verification architecture (narrowed).** Add:

> Contemporary admission reuses, unmodified, the A1.1-R2 custody implementation and the A1.2-R2/R3/R4 verified components, extended only by the §3.1 seams, each under scoped review. A parallel verification path, alternative route, shadow capture or "verified differently" mechanism introduced outside this design is refused by default and requires full re-review from A1.1 onward. Unchanged A1.1 components require only scoped seam review — not re-review — when a §3.1 seam is added.

**CA-ADM-05 — production-gate freeze.** Reaffirm in `term1_ai_worker/verify_local_bundle.py`'s review notes: the three production refusals stay unmodified until an owner grant explicitly names them; removal in any other context is out of scope for A1.x.

## 14. Owner ratification text (the design itself — NOT a G2/G3/G4 grant)

Any owner choosing to ratify this design signs a text of exactly this shape (stored with the owner's decision record; never committed to this repository):

> I, the owner of CardioAssist-AI, having read `docs/term1/TERM1_A1_2_R2_CONTEMPORARY_ADMISSION_DESIGN.md` at commit `<commit>` tree `<tree>`, ratify it as the design of record for a possible future contemporary admission of `cai_real_cleveland_d047_20261027T070610Z_deffa577`.
> I ratify design content only. I do **not** grant provisioning, implementation, execution, evidence issuance, historical deserialization, A2, A3, B, any migration, any patient-visible display, any clinical claim, or any merge by this ratification.
> I acknowledge `historical provenance: UNRESOLVED`; `HISTORICAL_PRODUCER_VERSIONS=UNPROVEN`; `HISTORICAL_REPRODUCIBILITY=UNPROVEN`; `HISTORICAL_ADMISSION=CLOSED`; and that no present-day evidence can establish historical provenance.
> I retain final ratification and authorization over every later gate (G2, G2.5, G3, G4), each of which requires its own separate written grant.
> Reviewers of record: Central Engineering (independent design review). Historical marker provenance discovery is out of scope and not reopened by this ratification.

**Central Engineering sign-off for design review, when given, must be explicit, dated and name the reviewed commit/tree; silence is rejection, not approval.**

## 15. Open questions for the owner and Central Engineering (blocking ratification)

1. §9.3 anchor class: (i) witnessed WORM/printout, (ii) external append-only transparency log, or (iii) hardware monotonic counter? One selection, in writing.
2. §8.6 trusted-clock source and acceptable freshness interval for authorization validity at G3 time.
3. §9.2 separation: confirm the contemporary authorities are distinct from any A3 activation keypair.
4. CA-ADM-01…05: approve, amend, or reject — one decision each, in writing.
5. Contemporary schema (§10.2): ratify the proposed id/fields as-is, or direct amendments; and is v1 anticipated to be ratified at all, or is the contemporary record the terminal artifact?
6. §7.2 seam scope approval (the only deserialization location that may ever open, pending G2.5).
7. G4 disposition, in principle: is the owner willing ever to authorize minting `term1.contemporary-admission-evidence/v1` for this artifact, or should the unsigned G3 aggregate be the terminal artifact? (No operational effect now; avoids false expectations later.)
8. Confirmation that no clause above is to be read as schema ratification, A2 ratification, schema/admission authorization, or A3/B authorization of any kind.

## 16. Marker preservation statement (binding, verbatim)

`HISTORICAL_MARKER_PROVENANCE=UNRESOLVED` · `HISTORICAL_PRODUCER_VERSIONS=UNPROVEN` · `HISTORICAL_REPRODUCIBILITY=UNPROVEN` · `HISTORICAL_ADMISSION=CLOSED` · `SYNTHETIC_FIXTURE_ONLY_HISTORICAL_UNRESOLVED` · `historical provenance: UNRESOLVED`

Nothing in this design, citing it, reviewing it, or (hypothetically) ratifying it changes any of the above. Any drift in them is a defect.

## 17. Consolidated owner ratification proposal (single block; no approval inferable)

One decision per numbered item; each may be taken or declined independently. Signature of §14 alone does not decide any of these; a "yes" here still creates no operational effect without its own explicit grant:

1. **G1 (ratify design):** "I ratify `docs/term1/TERM1_A1_2_R2_CONTEMPORARY_ADMISSION_DESIGN.md` at `<resolved after CE acceptance of this revision>` as the design of record (design only)." ☐ Yes ☐ No ☐ Amended (amendments named)
2. **G2 (provisioning authorization):** "I authorize offline provisioning of the two Ed25519 contemporary authorities and the §8.5 trust file, and I select anchor class §9.3 ____." ☐ Yes ☐ No (not now)
3. **G2.5 (disabled-candidate implementation):** "I authorize a separately reviewed implementation PR limited to the §3.1 seams and fabricated-artifact verification." ☐ Yes ☐ No (not now)
4. **G3 (exact owner-local execution authorization):** not grantable yet; wording fixed at grant time per §12. Noted, not granted by this block.
5. **G4 (issuance/admission consequence):** not grantable yet; wording fixed at grant time per §12. Noted, not granted by this block.
6. **CA-ADM-01…05:** five individual decisions recorded with this block.
7. **Explicit non-grant reaffirmation:** "Nothing in this block authorizes historical artifact access, historical deserialization, private key provisioning outside G2's scope, A2, A3, B, migration, persistence, patient-visible display, clinical claim or merge."

*Central Engineering records this block only as received; it does not infer, pre-fill or default any item.*
