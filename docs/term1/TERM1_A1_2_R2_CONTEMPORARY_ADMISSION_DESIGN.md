# Term 1 A1.2-R2 — Contemporary admission DESIGN for the one bounded historical bundle (design only; not executed; not ratified; not an authorization)

- **Status:** `CONTEMPORARY_ADMISSION=DESIGN_COMMISSIONED` — **design and independent design review only**. This document is the single commissioned design. It is not a grant, not an A2 procedure, not a merge, and not an authorization to access, copy, open, hash, deserialize or execute anything historical. **Historical artifact admission remains `CLOSED` in every environment; every production gate in `term1_ai_worker/verify_local_bundle.py` is unmodified and remains so.**
- **Date:** 2026-12-01 (UTC) · **Branch:** `arena/86a17d3f-cardioassist-ai` · **Stage:** A1.2-R2 of the Candidate-A checkpoint (A1.1 and A1.2 native synthetic scopes ACCEPTED; A2/A3/B not authorized)
- **Owner decision of record:** `TERM1_A1_2_R2_CONTEMPORARY_ADMISSION_OWNER_DECISION.md` §5 (`DESIGN_COMMISSIONED`, 2026-12-01; design-phase authorization only; every later consequence reserved to the owner)
- **A1.3-R2 design corrections (this revision):** the direction is approved in principle (producer HMAC preserved; continuous protected custody through actual deserialization; distinct Ed25519 authorization and evidence authorities; independent high-water anchor; historical provenance UNRESOLVED). This revision applies the independent design review of 2026-12-01 — CA-R2-01 (execution transcript integrity in custody, §10.3–§10.4), CA-R2-02 (gate ordering reconciled to review → ratification → disabled implementation + fabricated verification with TEST KEYS ONLY → provisioning → execution → evidence review → issuance, §12, §17), CA-R2-03 (the one concrete high-water mechanism for this offline educational prototype: an owner/reviewer-witnessed append-only witness book with deployment/epoch/head binding, stale/ahead-of-witness refusals, revocation, crash-recovery, clock-rollback, freshness and backup-restoration rules, §9), CA-R2-04 (exact closed contracts — full key inventories, closed success/refusal variants, complete reason-code enumerations, exact artifact/marker/authorization/transcript/anchor bindings, canonical encoding, signature verification, a single internal unresolved-provenance representation, consistent limits and optional-reference semantics; no ellipses; a distinct verification-execution identity; empirical v1 retained as a separate unratified review artifact, §10.2–§10.6). This document is **not** ready for owner ratification until the owner acts on §15 and §17.
- **CA-R3 design corrections (this revision):** the direction is approved in principle (producer HMAC preserved; strong continuous custody; separate Ed25519 authorization and evidence authorities; separate contemporary and A3 keys; offline independently witnessed high-water anchor; disabled fabricated implementation before provisioning; historical provenance UNRESOLVED; historical producer versions and reproducibility UNPROVEN). This revision applies the Central Engineering corrections of 2026-12-01 — CA-R3-01 (execution-derived typed record committed into the witnessed transcript head; every signed value reconstructable; missing/repeated/skipped/reordered/contradictory success events refuse; §10.4A), CA-R3-02 (witness roles and feasibility — project owner/operator, a qualified human witness physically present where a countersignature is required, CE independent source/evidence review; ChatGPT/CE review is never in-person presence and never a countersignature; actionable witness protocol with fail-closed `witness_unavailable`; §9.0), CA-R3-03 (epoch/time/crash consistency — one authoritative monotonicity statement §9.7; a grant older than the current witnessed revocation floor refuses at every honoring point; trusted wall-clock vs monotonic execution time; the 24 h periodic-witness window is never a clock-rollback allowance; filesystem rename vs SQLite transaction distinguished; exact durable recovery states S0–S7 with fail-closed handling; §9.4, §9.7, §10.2, §12), CA-R3-04 (authorization vs evidence ordering — pre-execution `design_review_sha256` bound in the G4 grant, post-execution `evidence_review_sha256` bound only in the G6 evidence; the G4-pre witnessed read-only pinning sitting; REFUSED records are unsigned terminal records and never minted or admitted; historical empirical v1 issuer remains closed; §10.2, §10.6, §12, §15, §17). This document is **not** ready for owner ratification until the owner acts on §15 and §17, which now carry the corrected consolidated decision block.
- **CA-R4 design corrections (this revision):** the CA-R3 direction is accepted in principle. This revision applies the Central Engineering corrections of 2026-12-02 — CA-R4-01 (one exact deterministic projection from the authenticated execution-derived record into the G6 evidence record; six named input classes incl. the post-execution G5 review record as a REQUIRED verified reconstruction input; execution-derived values distinguished from post-execution issuance metadata; `evidence_id`/`evidence_review_sha256` cannot originate inside the earlier execution record; exact source-to-target mapping with mismatch refusal; one consistent runtime representation; exact fixture-inventory and limitations constants; §10.2, §10.4B), CA-R4-02 (internally consistent failure/cleanup sequencing — refusing stage, no subsequent scientific stage, mandatory attempted cleanup, actual cleanup outcome, explicit terminal refusal; ALL failed attempts remain unsigned terminal records; the signed contemporary evidence is SUCCESS-ONLY in this bounded prototype; Class-M minting REMOVED — proposed simplification, not an inferred owner ratification; §10.2, §10.4A, §10.6, §12, §15, §17), CA-R4-03 (witness entry sequence vs revocation epoch vs execution-start anchor vs completion witness entry vs current anchor at issuance; an append-only sequence advance by the completion entry never invalidates an otherwise valid grant — only a floor advance does; exact anchor-digest binding per field; forked-entry/rollback refusals; provenance constants committed into the execution record/transcript; no unattended authorization; §9.2, §9.7, §9.8, §10.2, §10.4A), CA-R4-04 (contract reachability and gate consistency — strict parsers and synthetic seams implementable and testable at G2; existence and synthetic testing are not issuance; historical issuance and operational admission remain unreachable; empirical v1 issuer unconditionally closed; three historical production refusals intact; §12, §13 CA-ADM-03). Final design ratification remains pending these narrow reconciliations; §15 and §17 carry the corrected consolidated decision block.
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
| Evidence authority | the contemporary execution-derived evidence record MINTING (G6 only) | `cardioassist.term1.contemporary.evidence/v1` NUL | Ed25519 keypair E (separate key, separate custody, separate domain) |

Explicit rules:

1. **No HMAC is used for these roles.** An HMAC secret is symmetric: anyone who can verify can forge. Ed25519 signatures authenticate origin; verification never implies signing ability. Signature verification is never "decryption"; decryption is never involved.
2. No keypair is shared between roles. Any future shared-key proposal requires a written trust-implication justification approved by Central Engineering in advance; this design proposes none.
3. Canonical signed bytes = `domain_prefix || 0x00 || canonical_json(payload)` with `sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False`, UTF-8; duplicate keys, NaN and noncanonical encodings are unrepresentable to the verifier.
4. `key_id = SHA256(raw 32-byte public key)`; records carry `key_id`, never raw keys; the two `key_id`s are disjoint and recorded at provisioning time.
5. **Independent trusted public-key provisioning:** both public keys (and their fingerprints) are pinned in a separately reviewed, root-owned deployment trust file outside Git, outside the bundle, outside the database, installed by an out-of-band two-person ceremony that verifies both fingerprints independently on both sides; any change is a new out-of-band ceremony and revokes prior trust — never an HTTP, CLI or environment toggle. This design provisions nothing.
6. **Trusted time and expiry:** authorization payloads carry `issued_at`, `not_before`, `expires_at` (UTC `YYYY-MM-DDTHH:MM:SSZ`); validity requires `not_before <= trusted_now < expires_at`; trusted time comes from the owner-witnessed custody boundary (never from the request/response/network), and a missing or ambiguous trusted clock is a refusal, not a fallback.
7. Role domains, key ids and canonical signed bytes are fixed before provisioning; changing any of them revokes prior trust.

**A valid signature is never proof that an execution occurred.** Execution is established only by the execution report (§10) bound to the actual run and its verified cleanup — never by a signature over a caller-supplied dictionary.

## 9. Trusted provisioning, key lifecycle and the high-water witness (CA-R2-03)

### 9.0 Roles, presence and feasibility (CA-R3-02)

Three roles exist, and they are never interchangeable:

1. **Project owner/operator** — custody of the deployment; schedules and makes the sittings happen; signs witness entries as owner; never countersigns an entry as reviewer.
2. **Qualified human witness** — a real, named adult other than the operator, **physically present in the room** at each point requiring a countersignature (genesis provisioning; rotation; emergency revocation; the periodic witness entry; the G4-pre pinning sitting; the G4 sitting; any repair ceremony). The witness must be able to read and understand the entry they countersign; presence is established by the ceremony itself, never by any software check. The witness is not required to be a cryptographer; the witness is required to be present and to refuse what they do not understand.
   - **Central Engineering review is not this role, and neither is ChatGPT.** CE performs independent source/evidence review (written verdicts on documents, code and transcripts). ChatGPT cannot attend, observe, witness, sign or countersign anything; no ceremony may treat a chat session, an API response or a document as a countersignature. CE's review verdict is evidence about the artifact; it is never presence, never custody and never an in-person act. Any reading of this document as "the reviewer countersigned remotely" is defective; the sitting refuses (`witness_unavailable`).
3. **Central Engineering (CE)** — independent source/evidence review; its verdicts gate G0/G2/G5; it holds no keys, appears in no ceremony, signs no witness entry, and is never a substitute for (2).

**Actionable witness protocol (each required sitting):**

1. The owner schedules the sitting with the named witness; both attend in person; no remote, proxy, phone, video or e-sign presence is accepted.
2. Before the sitting opens, the full entry fields (§9.2) are written out; both parties read them; any discrepancy refuses the sitting (`witness_entry_mismatch`).
3. The witnessed act executes exactly as scheduled — the §9.1 provisioning steps, the revocation, the G4-pre pinning sitting, or the G4 sequence — and nothing else. No additional steps ride along on a witness's presence.
4. Both parties sign the physical entry; each keeps a copy (photograph or scan) of the signed entry; `entry_sha256` is computed from the canonical encoding; the protected local state is advanced (or established) per the §9.4 crash-atomic procedure.
5. For a G4 sitting: the transcript head (§10.4, §10.4A) is computed inside the boundary and witnessed BEFORE teardown completes; `cleanup_verdict: VERIFIED` is recorded on the entry; both sign; everything is accounted for in the incident/completion log.
6. Repair ceremonies (S2/S6/S7, §9.4) follow the same discipline and are recorded as such.
7. **If the required witness is unavailable at any required point, the sitting does not happen.** Refuse with `witness_unavailable` (fail closed). No partial entries, no deferred signatures, no "we will countersign later", no proceeding on the operator's word. Reschedule or stop the checkpoint. G4 cannot be granted, executed or recovered without the witness present. A periodic-witness entry may cover at most the 24 h freshness gap before a sitting; it never covers for an absent witness at the sitting itself, and there is no path around this rule.
8. If the witness cannot remain for teardown/cleanup: the sitting aborts **before** deserialization; nothing is deserialized; the attempt (if any) ends `operator_aborted` (or `witness_unavailable`); cleanup is performed and verified by the operator and recorded; no transcript head is witnessed; nothing is emitted.

**Explicit non-claims:** no provisioning, ceremony or sitting occurs now; this section binds only if and when the owner grants G3/G4. No one is named, provisioned or bypassed here. There is no acceptable "reviewer unavailable ⇒ proceed" path.

Provisioning (future, owner-local, offline, operator-witnessed; **not authorized by this design**). This section replaces the multi-option anchor menu with ONE concrete, feasible mechanism for this offline educational prototype: a separately protected, owner/reviewer-witnessed append-only **witness book**. No online infrastructure is introduced. A new online transparency-log decision, if ever required, is a separate design review and is not authorized here.

### 9.1 Provisioning essentials

1. Two Ed25519 keypairs generated offline inside the protected custody directory; private keys never leave it; public keys fingerprinted and pinned per §8.5; no copies, no export, no network destinations, no removable media, no logs.
2. **Separate roles and domains from the A3 activation signature architecture** — authorization/evidence keys for this admission path are distinct from any A3 grant key; sharing is refused.
3. The deployment is identified by a server-pinned `deployment_id` (UUIDv4) chosen at provisioning; the witness book, both pinned key ids, the anchor entries and the agreements bind to exactly this deployment id. Cross-deployment replay is refused.
4. No real key material is created, read, copied or accessed by this design document. Provisioning is G3 of §12 only after G1 and G2.

### 9.2 The high-water witness — mechanism and binding

The witness book is an owner-and-reviewer-witnessed append-only ledger, maintained **outside** the restorable backup set and **outside** the single-host compromise model. For this educational prototype: a bound physical notebook under dual custody, or a WORM-printed log stored by each witness separately; entries are written and countersigned at witness time; photographs or scans are hashed (`entry_sha256`) as the machine-checkable witness record. Class (iii) hardware counters and online transparency logs are NOT selected for this prototype.

Every entry records, exactly: a strictly increasing `epoch` (uint ≥ 1); `deployment_id` (must equal the pinned deployment or the entry is refused); `revocation_epoch_floor` (the UNIQUE binding value an authorization's `revocation_epoch`/`high_water_deployment_epoch` must equal to be honored after this entry — non-decreasing; for `owner_revoked`/`compromise` entries it strictly exceeds the prior floor); `previous_entry_sha256` (64 lowercase hex, or 64 zeros for the genesis entry); `issued_at` (UTC `YYYY-MM-DDTHH:MM:SSZ`); `reason_code` from the closed set `provisioned | owner_revoked | compromise | superseded | periodic_witness | execution_witnessed`; `owner_signature_ref` and `reviewer_signature_ref` (bounded printable references, pattern `^[a-z0-9_.-]{1,64}$`, to the signatures on the physical entry); `entry_sha256` = SHA256 over the canonical encoding of the entry without `entry_sha256` itself.

**Deployment/epoch/head binding.** The protected local state file (`high_water_state`) holds `{deployment_id, entry_sequence, entry_sha256, revocation_epoch_floor}` for the latest witnessed entry. (`entry_sequence` is the book's ordinal, previously written `epoch`; see §9.8. The local state carries the floor it was advanced under so equality can be checked without re-reading the book.) The custody seam verifies on EVERY authorization honoring (never bypassed): (a) the witness book is physically present and legible (checked by the owner in the ceremony session — the seam itself cannot verify physical presence and any automation claiming it is out of scope); (b) `local.entry_sequence == witness_current.entry_sequence`; (c) `local.entry_sha256 == witness_current.entry_sha256`; (d) the authorization-bound `revocation_epoch` AND `high_water_deployment_epoch` EQUAL `witness_current.revocation_epoch_floor` exactly; (e) `local` and the witness agree on `deployment_id`; (f) `local.revocation_epoch_floor == witness_current.revocation_epoch_floor`. Ahead-of-witness (`local.entry_sequence > witness_current.entry_sequence`) ⇒ `high_water_ahead_of_witness` refuse; behind witness (`<`) ⇒ `witness_behind_ledger`/`restore_below_high_water` refuse; equal sequence with different digest ⇒ `high_water_rollback_detected` refuse; equality mismatch in digest ⇒ `high_water_rollback_detected` refuse; authorization bound to any other floor ⇒ `revocation_epoch_stale` refuse. The authoritative monotonicity statement is §9.7.

**A grant older than the current witnessed revocation floor must refuse.** The honoring condition is EXACT EQUALITY, not ≥: at G3 time and at every honoring point, the grant's `revocation_epoch` and `high_water_deployment_epoch` MUST both equal the `revocation_epoch_floor` of the latest legible witness entry, AND the protected local state MUST equal that entry exactly (`{deployment_id, epoch, entry_sha256}`). If the witnessed floor has advanced past the grant's bound epoch for ANY reason (any intervening revocation entry, any superseded entry), execution is REFUSED with `revocation_epoch_stale`, regardless of what the local ledger claims. The witness book — not the local ledger — is the independently established source of the current revocation epoch. This is the exact property a digest-chained ledger cannot provide by itself: full-ledger restoration is undetectable locally, but cannot fabricate a higher witnessed epoch than the physical witness record. The authoritative monotonicity statement is §9.7; it supersedes any weaker or conflicting phrasing elsewhere in this document.

### 9.3 Rotation and key lifecycle

New keypair + new `key_id` for rotation; old keys sealed verify-only; rotation is a witnessed ceremony with a recorded review-record digest; old public keys remain pinned solely to verify pre-rotation records. Emergency revocation: owner + reviewer witness a new entry with strictly greater `revocation_epoch_floor` and reason_code; the protected local state is advanced in the same ceremony; EVERY authorization at epoch < the new floor refuses thereafter; revocation does not depend on the health of any local ledger.

### 9.4 Crash recovery and atomic boundaries (exact durable states; filesystem vs database distinguished)

**Filesystem vs SQLite — they are different resources and neither substitutes for the other.** The protected local state is a single file updated by write-temp-file + fsync + `rename(2)` + fsync-of-directory. That rename is atomic **for that one file only**; it provides NO atomicity across (physical witness book, local state file), and it is unrelated to any database transaction. In particular, a `rename()` issued while some unrelated `BEGIN IMMEDIATE` SQLite transaction happens to be open on another resource is NOT cross-resource atomicity, and this design never claims it is. The high-water state is deliberately NOT a SQLite row for exactly this reason. Durability of the (physical book ↔ local state) pair is achieved exclusively by (i) the fixed ordering below, (ii) fail-closed reconciliation at every honoring point, and (iii) witnessed repair — never by any single atomic primitive.

**Fixed order.** (1) physical witness entry written and countersigned; (2) `entry_sha256` computed and the protected local state advanced by the file-atomic sequence above; (3) only then is the new epoch honored anywhere. No honoring precedes (2).

**Exact durable recovery states (all fail-closed; repair only via witnessed ceremony; never automatic; every occurrence recorded in the incident/completion log):**

| State | Condition | Handling |
|---|---|---|
| S0 | local state file ABSENT; witness book legible with genesis entry | `high_water_anchor_unavailable`; nothing honored; re-establish the local state ONLY by a witnessed repair ceremony copying the CURRENT witnessed `{deployment_id, epoch, entry_sha256}` — never reconstructed by inference |
| S1 | local == current witnessed entry exactly (epoch and `entry_sha256`) | ordinary operation |
| S2 | local BEHIND the witnessed entry (lower epoch, or equal epoch with absent/different digest) | `witness_behind_ledger` / `restore_below_high_water`; nothing honored; repair ONLY by witnessed repair ceremony re-baselining local to the witnessed current entry |
| S3 | local AHEAD of the witnessed entry (higher epoch, or unwitnessed entry) | `high_water_ahead_of_witness`; nothing honored; indicates restored/forged local state or an unwitnessed act; witnessed incident procedure; local is NEVER adopted over the book |
| S4 | EQUAL epoch, different `entry_sha256` | `high_water_rollback_detected`; nothing honored; witnessed incident procedure |
| S5 | witness book ABSENT or ILLEGIBLE at any required sitting/honoring point | sitting does not happen; `witness_unavailable`; nothing honored; reschedule or stop |
| S6 | crash BETWEEN (1) and (2) of the fixed order — witness strictly ahead of local by the un-advanced entry | `witness_behind_ledger` until the witnessed repair ceremony advances local to the witnessed current entry; never automatic |
| S7 | crash DURING a G4 sitting before the head is witnessed | the attempt is TERMINAL (`operator_aborted` / `execution_cleanup_binding_missing`); cleanup is performed and verified by the operator and recorded; NO transcript head is witnessed; NOTHING is emitted; any re-attempt requires a fresh G4 grant |

**Revocation crash cases.** Crash before (2) of an emergency revocation: the pre-revocation floor still governs; the owner must re-run the ceremony; no gap is silently tolerated because honoring always compares the CURRENT witnessed book at the sitting. Crash after (2) before any honoring: new floor governs; correct. A revocation never spans a live execution (executions are witnessed sittings).

**Clock rollback — trusted wall-clock vs monotonic execution time.** Two different clocks exist and must never be conflated:

1. **Trusted wall-clock time** is the ONLY clock that can validate timestamps, validity windows and witness ordering. It derives from the witnessed ceremony time (both witnesses record the same wall-clock time and sign it on the entry) corroborated — never replaced — by the machine clock recorded at job start in the witnesses' presence. A drift exceeding a bounded window (24 h for this prototype) voids the sitting and requires re-witness. No network time is ever consulted.
2. **Monotonic execution time** (`time.monotonic()`-class, unspecified epoch) may be used ONLY to measure durations inside a single process (e.g., bounding how long a sitting step may take). It is never persisted into any record, never compared across processes, never used to establish ordering between entries, and never a source of `issued_at`.

Witness entries must carry strictly increasing `issued_at` within a deployment's chain (equal only for a documented re-witness of the same epoch, which never advances `entry_sha256`-bound state). A later entry with `issued_at` earlier than a prior entry, or a machine clock at job start reading earlier than the previous witnessed `issued_at` beyond the bounded window, is refused `witness_time_regression`. **The 24 h periodic-witness freshness window bounds how stale the witnessed evidence may be at the start of a sitting; it is NEVER an allowance for clock rollback, for backdating entries, or for honoring anything dated before the last witnessed entry.** A periodic-witness entry refreshes freshness; it does not rewind time.

**Freshness.** For the offline prototype, an authorization is "fresh" only if the governing witness entry was created for THIS deployment during the current ceremony session (same sitting, both witnesses present) or a periodic-witness entry within 24 h precedes the session. The 24 h window measures the AGE of the witnessed evidence; it does not permit the machine clock to sit earlier than the last witnessed `issued_at`, does not excuse witnesses from recording and signing the same ceremony time, and does not extend validity beyond `expires_at`. There is no standing unattended freshness. Any attempt to run "through the deployment window" without the witnesses present is unavailable by construction.

**Backup restoration.** A backup/snapshot restores bytes only; it cannot raise `local.epoch` above the witness book. On any restore, before anything is honored: compare restored `local.state` against the witnessed current entry — equal `{epoch, entry_sha256}` required; anything lower ⇒ `restore_below_high_water` refuse; equal epoch with different head ⇒ `high_water_rollback_detected` refuse. Restoration NEVER re-honors authorization and NEVER restores trust; it can only re-establish bytes consistent with the witnessed high-water. Mixed/unknown state refuses startup (A1.4 fail-closed rules, unchanged).

### 9.5 Trust assumptions (recorded verbatim)

1. The witness book is physically outside the restorable backup set and outside single-host compromise.
2. The two witnesses do not collude to forge ceremony entries; if collusion is in scope, no mechanism in this design can help and the deployment refuses everything.
3. The witness book is legible at verification time; illegibility or ambiguity refuses (fail closed), never guessed.
4. The pinned `deployment_id`, both `key_id`s and the root-owned trust file are exactly as installed by the §8.5 ceremony.
5. This is an offline educational-prototype mechanism. Any requirement for unattended freshness, remote attestation or online verification is a separate design (new online dependency), requires its own CE review, and is unauthorized here.
6. A valid Ed25519 signature is never proof an execution occurred; execution is established only by the transcript in §10.3–§10.4 bound to the witnessed head and the verified cleanup.

### 9.6 Relationship to A3

The A3 activation-signature proposal remains a separate document and a separate authority; nothing in this section grants, implies or enables A3. The two families share only the Ed25519 primitives and the pinning ceremony discipline, never keys, ids, domains or trust files.

### 9.7 Authoritative monotonicity statement (normative; supersedes any weaker phrasing elsewhere)

1. **Entry sequence chain.** Witness `entry_sequence` values (the book ordinals, historically written `epoch`) are integers strictly increasing by 1 from the genesis entry (sequence 1). No gaps, no duplicates, no decreases. A violation ⇒ `witness_time_regression` or `high_water_rollback_detected` as applicable; nothing honored. The sequence is NOT a revocation signal — it advances on every legitimately witnessed entry, including `execution_witnessed` completion entries.
2. **Revocation floor.** Each entry carries `revocation_epoch_floor`, non-decreasing across the chain; it strictly increases ONLY on `owner_revoked`/`compromise` entries. The floor NEVER decreases. Backups, restores, re-witnessings and repairs can observe a floor; none can lower one.
3. **Local state equality.** The protected local state is honored ONLY while it EQUALS the current witnessed entry exactly: `local.deployment_id == book.deployment_id`, `local.entry_sequence == book.entry_sequence`, `local.entry_sha256 == book.entry_sha256`, `local.revocation_epoch_floor == book.revocation_epoch_floor`, AND `book.revocation_epoch_floor` equals the floor the honored grant was issued under. Equality everywhere; there is no "close enough", no "at least", no grace margin. (A completion `execution_witnessed` entry written during a sitting advances `entry_sequence` and re-baselines the local state through the fixed order of §9.4; that advance alone never invalidates honoring — see item 9.)
4. **Grant honoring (the only condition that ever opens execution).** A contemporary-admission grant is honored iff ALL of: (a) (3), evaluated at the honoring point; (b) `grant.revocation_epoch == grant.high_water_deployment_epoch == book.revocation_epoch_floor`; (c) the book is legible and `entry_sequence >= 1`; (d) `not_before <= trusted_now < expires_at`; (e) the floor matches the floor in force when the grant was issued. Honoring NEVER compares `entry_sequence` values across time — an append-only advance of the book (including the completion entry written during this very sitting) does not trip any refusal. Any intervening entry of ANY reason_code RAISING THE FLOOR refuses the grant with `revocation_epoch_stale`. A grant is therefore bound to the floor at its issuance and dies with the first later revocation.
5. **Evidence binding.** In the minted evidence (if ever minted under G6), `anchor_entry_sha256` names the COMPLETION witness entry written at the G4 sitting (reason_code `execution_witnessed`) — not the pre-execution entry; `anchor_epoch` EQUALS that entry's `revocation_epoch_floor`, which EQUALS `grant.high_water_deployment_epoch`, which EQUALS the floor. Three-way FLOOR equality; any ≥/≤ anywhere in this chain is a defect. `entry_sequence` does not appear in the evidence as a success signal and never invalidates it.
6. **Head witnessed before teardown.** For any sitting, the transcript head is computed inside the boundary and witnessed (§9.0 protocol step 5) BEFORE teardown completes; an unwitnessed head is not evidence for anything.
7. **No resurrection.** No path — restore, re-witness, repair, re-grant, re-ratify — ever honors an authorization beneath the CURRENT witnessed floor or beneath the current witnessed head/digest. Restoration re-establishes bytes; it never restores trust.
8. **Single writer.** Only the two physically present ceremony participants ever advance the physical book, and only the ordered repair ceremonies (§9.4) ever re-baseline the local state. Any other advance is S3/S4 and refuses.
9. **Sequence advance vs revocation (CA-R4-03).** An append-only advance of `entry_sequence` by any legally witnessed entry — including the `execution_witnessed` completion entry — is expected and never by itself invalidates a grant, an execution or evidence. ONLY an advance of `revocation_epoch_floor` invalidates a grant (`revocation_epoch_stale`). An entry whose `previous_entry_sha256` does not equal the immediately preceding legible entry's digest, or two entries sharing one `entry_sequence`, is a FORK: refuse `witness_behind_ledger`/`high_water_rollback_detected`, nothing honored, witnessed incident procedure. Incorrect transcript bindings refuse `transcript_substitution_refused`. Rollback in any form refuses. There is no unattended authorization under this physical-witness mechanism.

### 9.8 Witness entry sequence vs revocation epoch — separated exactly (CA-R4-03)

Five distinct concepts, never conflated:

1. **Witness entry sequence number** (`entry_sequence`, uint ≥ 1) — the physical book's ordinal. Strictly increasing by 1 per entry. Advances on EVERY witnessed entry, including `execution_witnessed` completion entries. It carries no revocation semantics and is never compared across time for honoring.
2. **Revocation epoch / revocation floor** (`revocation_epoch_floor`, uint ≥ 0) — the ONLY epoch a grant is bound to. Non-decreasing; strictly increases solely on `owner_revoked`/`compromise` entries. Genesis sets it to 0; grants minted after genesis carry `revocation_epoch >= 0` matching the floor in force.
3. **Execution-start anchor entry** (`E_s`) — the witnessed state in force when the boundary is entered: the execution-derived record's `anchor` object binds `{deployment_id, entry_sequence, entry_sha256, revocation_epoch_floor}` of the local state at that moment (pre-sitting).
4. **Execution-completion witness entry** (`E_c`, reason_code `execution_witnessed`) — written at the G4 sitting BEFORE teardown completes; advances `entry_sequence` by exactly one over the immediately preceding legible entry; `previous_entry_sha256` MUST equal that entry's digest; records `{authorization_sha256, execution_record_sha256, verification_execution_id, deployment_id, cleanup_verdict}`; carries the SAME `revocation_epoch_floor` as `E_s` unless a floor advance intervened — and an interleaved floor advance during the sitting is a mid-attempt revocation ⇒ the attempt is terminal (`revocation_epoch_stale`), no head is witnessed.
5. **Current anchor at evidence issuance** — at G6 the book may have legally advanced beyond `E_c` (other ceremonies). The evidence NEVER binds the then-current book; it binds `E_c` exactly (`anchor_entry_sha256` = digest of `E_c`'s canonical bytes without its own `entry_sha256` field; `anchor_epoch` = `E_c.revocation_epoch_floor`). A legal append-only advance elsewhere in the chain between E_c and G6 is expected and changes nothing for this evidence.

**Exact anchor-digest binding per field (normative):**

| Field | Binds | Verified by |
|---|---|---|
| authorization `revocation_epoch` / `high_water_deployment_epoch` | the floor in force at grant issuance == floor required at honoring | boundary at every honoring point (§9.2, §9.7 item 4) |
| record `anchor` `{deployment_id, entry_sequence, entry_sha256, revocation_epoch_floor}` | `E_s` — the witnessed state at boundary entry | G5/G6 reconstruction (§10.4B): re-parsed, digest recomputed, must equal the stored local state at execution start |
| completion entry `E_c` `previous_entry_sha256` | the immediately preceding legible entry's digest | witnesses at signing; G5 re-verification |
| evidence `anchor_entry_sha256` | `E_c` | G6 reconstruction (§10.4B): recomputed, must equal the witnessed binding |
| evidence `anchor_epoch` | `E_c.revocation_epoch_floor` == authorization `high_water_deployment_epoch` | G6 reconstruction: three-way floor equality |
| evidence `transcript_head_sha256` | the witnessed head binding `E_c` | G6 reconstruction: recomputed events + record digest |

**Refusals (normative):** stale or revoked grant (floor advanced) ⇒ `revocation_epoch_stale`; forked witness entries (shared sequence or broken `previous_entry_sha256` chain) ⇒ `witness_behind_ledger` / `high_water_rollback_detected`; incorrect transcript binding ⇒ `transcript_substitution_refused`; any rollback ⇒ refuse. **The completion entry advancing the sequence by one is the expected normal case and is never a refusal.** No unattended authorization exists under this mechanism; every sitting requires the qualified human witness physically present (§9.0).

**Committed provenance constants.** The execution-derived record (§10.4A) commits, as constants, `marker_provenance: "UNRESOLVED"` and `provenance: "HISTORICAL_UNRESOLVED"`, so the provenance claim is part of the witnessed execution material itself — committed to the head — and is never supplied later.

## 10. Execution-derived, authenticated evidence — and the exact schema reconciliation (CA-F04)

### 10.1 What exists today (unchanged)

- `term1.a2.empirical-evidence/v1` (PROPOSED review contract, UNRATIFIED) is parsed by `empirical_authorization.parse_empirical_evidence_record`. It **requires** the twelve exact-`True` execution controls, a fixed historical literal set, verdict `PASS`, fixed provenance semantics, and carries **no** marker-provenance, execution-identity, authorization-digest or review-binding fields. It cannot express "contemporary present-day verification with provenance UNRESOLVED".
- `build_empirical_evidence_record` is an **unconditional refusal** (`historical_evidence_issuance_closed`) in the reviewed candidate. The current parser **cannot** accept a contemporary record; nothing in this design changes that.
- Test-only envelopes used by the A1.2 suite are test fixtures; they are labelled test-only and are never evidence.

### 10.2 What the design proposes (NEW, PROPOSED, UNRATIFIED; separate schema ids; v1 untouched)

Two new schema ids, both PROPOSED and UNRATIFIED. The authorization schema is needed at G4/G6 time; the evidence schema at G6 (§12). Both are constructed as full closed contracts. No ellipses appear anywhere below; an invented or unknown key refuses parsing. Both parsers (future, G2-scoped) share the canonical-encoding and strict-parse rules in §10.5. The empirical v1 schema remains a separate, unratified review artifact (§10.1); neither artifact accepts the other's id.

**`term1.contemporary-admission-authorization/v1`** — signed by the AUTHORIZATION authority (key A); domain `cardioassist.term1.contemporary.authorization/v1` + one NUL; envelope `{"payload":{...},"key_id":"<64 lowercase hex>","signature":"<86-char base64url, unpadded>"}`.

`payload` exact key inventory and types (all required; no others; 64-hex = lowercase SHA-256; UUIDv4 canonical text):

| Key | Type / rule |
|---|---|
| `schema_version` | constant `term1.contemporary-admission-authorization/v1` |
| `authorization_id` | UUIDv4 |
| `deployment_id` | UUIDv4 — must equal the provisioned deployment (§9.2) |
| `issued_at`, `not_before`, `expires_at` | UTC `YYYY-MM-DDTHH:MM:SSZ` (regex `^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$`) |
| `commit`, `tree`, `baseline_commit` | 40 lowercase hex |
| `bundle_dir_name` | constant `cai_real_cleveland_d047_20261027T070610Z_deffa577` |
| `manifest_sha256` | constant `089f931be27be67606b9d2622beea54208976f1743a70909029619f50a6e5d4a` |
| `source_sha256` | constant `a74b7efa387bc9d108d7d0115d831fe9b414b29ae7124f331b622b4efa0427c8` |
| `marker_sha256` | caller-supplied at grant time from the independently witnessed §5 pin (never a default) |
| `model_id` | constant `cai_real_da-a2_da_a2_resting_v1` |
| `model_version` | constant `0.2.0` |
| `protocol_id` | constant `CAI-D047-CLEVELAND-EXPLORATORY-V1` |
| `execution_profile` | constant `CLEVELAND_D047_FROZEN_V1` |
| `panel_id` | constant `da_a2_resting_v1` |
| `panel_version` | constant `1.0.0` |
| `panel_contract_sha256` | constant `c18ad4cd2cf08f6fefb2e340573760da7000bc1d8eb4ad38783b873c018e57b8` |
| `sibling_sha256s` | object with exactly the six keys `model.joblib`, `preprocessing.json`, `calibration.json`, `shap_background.json`, `evaluation_summary.json`, `protocol.md`, each 64-hex equality against independently recorded values (§2) |
| `allowed_source_kinds` | array, 1..4 items, sorted unique, each drawn from the closed set `["SYNTHETIC_CONFIRMED", "SYNTHETIC_UNVALIDATED", "HISTORICAL_D047_CLEVELAND"]`; this artifact's grant pins exactly `["HISTORICAL_D047_CLEVELAND"]` |
| `revocation_epoch` | integer ≥ 0 — the epoch the grant was issued under |
| `high_water_deployment_epoch` | integer — MUST equal `revocation_epoch` AND the witnessed floor for the deployment at honoring time (§9.2, §9.7); any intervening revocation refuses `revocation_epoch_stale` |
| `required_anchor` | constant `owner_reviewer_witnessed_witness_book_v1` |
| `transcript_domain` | constant `cardioassist.term1.contemporary.transcript/v1` |
| `verification_execution_id` | UUIDv4 — the owner-local VERIFICATION run identity for G4/G6; NOT any assessment/attempt/snapshot/completion identifier of any kind (those remain DB identifiers, §10.3) |
| `design_review_sha256` | 64-hex digest of the CE pre-execution review record this grant is bound to (the G0/G2 verdicts on this document and the disabled candidate; required; supplied at grant time). The post-execution CE evidence review is NOT referenced here and CANNOT be — it does not exist at grant time. |
| `pinning_record_sha256` | 64-hex digest of the witnessed read-only pinning record produced by the G4-pre sitting (§12); the grant cannot be honored without it; mismatch ⇒ `pinning_record_mismatch` |
| `evidence_purpose` | constant `CONTEMPORARY_ADMISSION_VERIFICATION` |
| `marker_provenance` | constant `UNRESOLVED` |
| `provenance` | constant `HISTORICAL_UNRESOLVED` (the single internal unresolved-provenance representation; §10.5) |

Issuance metadata (NOT execution-derived, minted only at G6): `evidence_id` (fresh UUIDv4) and `evidence_review_sha256` (digest of the CE G5 review record of this attempt) exist ONLY from issuance onward; neither ever appears inside the execution-derived record. Payload size ≤ 16,384 bytes; strict parse (duplicate keys, unknown keys, NaN/Infinity refused); canonical re-encoding equality required. Validity window: `not_before <= trusted_now < expires_at`. Any expired, not-yet-valid, revoked (witnessed floor ≠ `revocation_epoch`, §9.7), anchor-unavailable, digest-mismatched, design-review-binding-mismatched or pinning-record-mismatched authorization refuses.

**`term1.contemporary-admission-evidence/v1`** — signed by the EVIDENCE authority (key E); domain `cardioassist.term1.contemporary.evidence/v1` + one NUL; envelope as above. Emitted ONLY at G6.

`payload` exact key inventory and types:

| Key | Type / rule |
|---|---|
| `schema_version` | constant `term1.contemporary-admission-evidence/v1` |
| `evidence_id` | UUIDv4 |
| `verification_execution_id` | UUIDv4 — MUST equal the authorization's `verification_execution_id` |
| `deployment_id` | UUIDv4 — MUST equal the authorization's `deployment_id` |
| `authorization_sha256` | 64-hex — SHA256 of the exact canonical authorization envelope; mismatch ⇒ refusal |
| `transcript_head_sha256` | 64-hex — recomputed per §10.4; substituted transcript ⇒ refusal |
| `transcript_event_count` | integer ≥ 1 — exact number of chained events |
| `anchor_entry_sha256` | 64-hex — the COMPLETION witness entry `E_c` (reason_code `execution_witnessed`) written at the G4 sitting (§9.8); never the pre-execution entry, never the then-current book |
| `anchor_epoch` | integer — MUST equal the authorization's `high_water_deployment_epoch` and the governing witness entry's epoch (equality, not a floor, §9.7) |
| `execution_record_sha256` | 64-hex — SHA256 of the canonical execution-derived record committed into the witnessed head (§10.4A); mismatch ⇒ `execution_record_mismatch` |
| `cleanup_verdict` | constant `VERIFIED` (absent/other ⇒ the record cannot exist) |
| `breach_count` | integer, constant `0` |
| `job_object_closed` | boolean, constant `true` |
| `runtime` | object exactly: `{python: "3.12.9", distribution: {numpy: "1.26.4", scipy: "1.15.3", scikit_learn: "1.6.1", joblib: "1.4.2", threadpoolctl: "3.6.0"}, pin_verdict: "PASS"}` — ONE shared representation, byte-equal to the execution-derived record's `runtime` (§10.4A, §10.4B); never a re-rendered or reformatted variant |
| `fixtures` | object exactly: `{exact_inventory_verdict: "PASS", coalitions_evaluated: 32, max_abs_discrepancy: finite float in [0, 1e-7], repeatable: true, missingness_verdict: "PASS"}` — for this artifact the inventory is exactly two `VERIFIED` outcomes (each exactly `{status, coalitions_evaluated: 32, max_abs_discrepancy, repeatable: true, lime_status}`) and two `ABSTAINED_OPTIONAL_FIELD_MISSING` outcomes (each exactly `{status}`); see `term1_ai_worker/conditional_historical.py: expected_fixture_inventory` (§11). The record's values must be byte-equal; anything else refuses |
| `lime` | object exactly: `{status: one of CERTIFIED \| WITHHELD_QUALITY_NOT_MET, policy_sha256: "910e574f0a5a2abc68d0c5ccd37ff011d088ad787ba55bc2e00a4894d41f6e61"}` — byte-equal to the record's `lime` |
| `decision` | object exactly: `{verdict: CONTEMPORARY_ADMISSION_VERIFIED, reason_code: null}` — the signed evidence has EXACTLY ONE closed variant (success-only, CA-R4-02). No REFUSED variant exists in this candidate |
| `evidence_review_sha256` | 64-hex — digest of the CE **post-execution** evidence-review record of this exact attempt (G5); REQUIRED; the evidence cannot be minted before that review exists (§12 G6). Mismatch or absence ⇒ `evidence_review_binding_mismatch` |
| `marker_provenance` | constant `UNRESOLVED` |
| `provenance` | constant `HISTORICAL_UNRESOLVED` |
| `limitations` | array of EXACTLY the seven A1.2 constants, verbatim (byte-exact strings from `backend/app/term1_c2/proposed_response.py: LIMITATIONS`): `RESEARCH_ONLY output: not approved for clinical diagnosis, triage, treatment, or patient self-assessment.` · `Do NOT interpret calibrated_research_score as a clinically reliable individual CAD risk; formal Gate PT (P-1/P-3), external transportability validation, and clinician sign-off (P-4) remain required.` · `SHAP attributions are NEVER additive in calibrated probability units: for l2_logistic_regression they sum to calibrated_log_odds = logit(calibrated_research_score); for constrained_random_forest they sum to uncalibrated raw_model_score.` · `Outer-fold dispersion reports descriptive CV split sensitivity only—NOT validated patient-specific epistemic uncertainty or a coverage interval.` · `Target construct is cross-sectional angiographic CAD presence in a referral cohort—NEVER a 30-day or future cardiovascular event horizon.` · `Track B wearable/monitoring observations are not valid predictors for this model and are rejected.` · `LIME weights are local weighted-linear surrogate approximations of the declared model output, NOT exact Shapley values: they satisfy no efficiency/local-accuracy guarantee, may differ from SHAP in magnitude and sign, and are never causal or clinical claims. Every LIME payload carries an explicit quality status; when it is not ACCEPTABLE_LOCAL_APPROXIMATION the weights must not be relied upon at all.` |

Closed reason-code set (used by the execution-derived record and the transcript; the signed success-only evidence NEVER carries one). All lowercase snake_case; no other value exists. Codes used at the sitting/procedure stage but never in records — `witness_unavailable`, `witness_entry_mismatch`, `high_water_ahead_of_witness` — are recorded on the witness book and in the incident/completion log only:

`custody_breach` · `expected_artifact_binding_mismatch` · `design_review_binding_mismatch` · `pinning_record_mismatch` · `execution_record_mismatch` · `evidence_review_binding_mismatch` · `capture_authentication_failed` · `producer_key_not_in_owner_custody` · `producer_hmac_mismatch` · `marker_consistency_failed` · `marker_pin_mismatch` · `runtime_pin_mismatch` · `warnings_strict_refusal` · `fixture_inventory_mismatch` · `numeric_oracle_mismatch` · `lime_policy_mismatch` · `repeatability_mismatch` · `authorization_revoked` · `authorization_stale` · `authorization_expired` · `authorization_not_yet_valid` · `high_water_anchor_unavailable` · `high_water_rollback_detected` · `restore_below_high_water` · `witness_behind_ledger` · `witness_time_regression` · `revocation_epoch_stale` · `transcript_substitution_refused` · `transcript_head_witness_missing` · `execution_cleanup_binding_missing` · `environment_mismatch` · `operator_aborted`

Closed single variant: `{verdict: CONTEMPORARY_ADMISSION_VERIFIED, reason_code: null}`, and every fixtures/runtime/lime/cleanup invariant above is satisfied. There is NO refusal variant in the signed evidence. EVERY failed attempt is an unsigned terminal record (§10.6); complete refusal and cleanup evidence is retained unsigned. The signed contemporary evidence is success-only in this bounded prototype (CA-R4-02 — proposed design simplification; the owner may decline it only by explicitly requesting a signed refusal variant in §15/§17, which re-opens this section).

Bindings, proven once at G6 and never re-derived heuristically: `authorization_sha256` ↔ the exact stored G4 grant; `transcript_head_sha256` ↔ the witnessed head of the actual G5-verified transcript; `execution_record_sha256` ↔ the canonical record committed into that head; `anchor_entry_sha256` ↔ the witness book entry written at the G4 sitting that binds head ↔ authorization ↔ execution identity ↔ cleanup; `verification_execution_id`, `deployment_id` ↔ the authorization; `cleanup_verdict: VERIFIED` and `breach_count: 0` from the sealed cleanup report — an execution whose cleanup did not verify cannot mint. EVERY `runtime`, `fixtures`, `lime` and `decision` value in the evidence MUST be byte-equal to the corresponding value in the reconstructed execution-derived record (§10.4A); the signer never copies a caller-supplied value. The `evidence_review_sha256` MUST name the CE G5 evidence-review record of exactly this attempt. The record is ≤ 16,384 bytes; identical bans (paths, keys, rows, raw ids, raw predictions, scores) as v1.

### 10.3 Identifier semantics (normative)

`verification_execution_id` identifies exactly one owner-local verification execution (one attempt, one witnessed G4 sitting). It is NOT an assessment id, attempt id, snapshot id, fence or any database identifier, and never crosses into one. `attempt_sha256`-style bindings are deliberately absent from this design's contracts.

### 10.4 Execution transcript integrity (CA-R2-01)

G4/G6 never sign a caller-provided report, and an unsigned aggregate is never evidence. The bridge is the witnessed, chained transcript created by the actual execution itself.

1. **Chained events.** The executor seam appends one event per §12 step to `transcript.json` inside the two-account boundary. Event: strict JSON, keys exactly `{seq: integer ≥ 1 equal to line number, step, verdict, detail}`, `step` from the closed set `preflight | capture | authentication | producer_hmac | marker_pin | authorization | custody_handoff | warnings_strict_entry | deserialization | warnings_strict_exit | fixtures | numeric_oracle | lime | repeatability | cleanup | complete`, `verdict` from `{PASS, REFUSED}`, `detail` ≤ 256 printable ASCII (no paths, keys, ids, scores). The transcript is ≤ 1 MiB, canonical re-encoded on validation, stored in protected custody.
2. **Transcript head.** `transcript_head_sha256 = SHA256("cardioassist.term1.contemporary.transcript/v1" || 0x00 || canonical({authorization_sha256, deployment_id, verification_execution_id, events: [digest(event_1), …, digest(event_n)], execution_record_sha256}))` where `digest(event)` is the SHA-256 of the event's canonical bytes and `execution_record_sha256` is the digest of the §10.4A record.
3. **Witnessing at G4 (execution) completion.** Before teardown completes: the owner and the witness compute or verify `transcript_head_sha256` IN the boundary, write it on the witness book together with `{authorization_sha256, execution_record_sha256, verification_execution_id, deployment_id, cleanup_verdict}` — the witness entry binds head ↔ execution record ↔ authorization ↔ execution identity ↔ cleanup. An execution whose cleanup verdict is not `VERIFIED` does not get its head witnessed and can never proceed to G5/G6.
4. **G6 verification (before any signature exists).** The evidence seam (G2-scoped module, reviewed in G2, under CE re-verification at G5): re-captures `transcript.json` from protected custody with handle-pinning; recomputes every event digest and `transcript_head_sha256`; requires JSON equality between (recomputed events, recomputed head) and the witnessed triple-binding; requires `authorization_sha256` from the recomputation to equal the G4 grant; any substitution, truncation, reordering, insertion, replay or cleanup mismatch refuses `transcript_substitution_refused` (or `execution_cleanup_binding_missing`). Only after this check does the evidence authority sign — and the signed record embeds the RECOMPUTED head, never the caller's.
5. **Refusals.** `transcript_substitution_refused` (any mismatch above), `transcript_head_witness_missing` (no governing witness entry binds this head), `authorization_*` (the recomputed binding differs), `operator_aborted`.
6. **No reopening of historical issuance.** `empirical_authorization.build_empirical_evidence_record` remains an unconditional refusal in every version of this design; the contemporary path shares no code with it.

### 10.4A The witnessed execution-derived record (CA-R3-01)

The witnessed transcript head (§10.4) commits to an exact typed, bounded **execution-derived record**. This record is the ONLY source from which any later signed payload may be constructed; retrospective caller-supplied PASS values are never signed.

**Identity and placement.** `term1.contemporary-admission-execution-record/v1` (internal; NEVER emitted, never signed by any authority; ≤ 16,384 bytes; canonical encoding per §10.5). It is written inside the two-account boundary as the factual outcome of the actual run, and its digest is committed into the head:

`transcript_head_sha256 = SHA256("cardioassist.term1.contemporary.transcript/v1" || 0x00 || canonical({authorization_sha256, deployment_id, verification_execution_id, events: [digest(event_1), …, digest(event_n)], execution_record_sha256}))`

where `execution_record_sha256 = SHA256(canonical(execution_record))`. The §10.4 head definition is superseded by this one; both parties witness THIS head at the G4 sitting.

**Exact key inventory and types** (all required; no others; 64-hex = lowercase SHA-256; UUIDv4 canonical text; finite floats only):

| Key | Type / rule |
|---|---|
| `schema_version` | constant `term1.contemporary-admission-execution-record/v1` |
| `authorization_sha256` | 64-hex — digest of the exact G4 grant honored by this run |
| `verification_execution_id` | UUIDv4 — equals the authorization's |
| `deployment_id` | UUIDv4 — equals the authorization's |
| `artifact_binding` | object exactly: `{bundle_dir_name, manifest_sha256, source_sha256, marker_sha256, panel_contract_sha256, sibling_sha256s}` — the ACTUAL values observed at the present-day authentication and marker checks; mismatch with the grant ⇒ this record carries `outcome.verdict: REFUSED`, never an override |
| `runtime` | object exactly: `{python, distribution: {numpy, scipy, scikit_learn, joblib, threadpoolctl}, pin_verdict}` — the ACTUAL measured runtime from the preflight records (`sys.version`, `pip freeze`); never the assumed pin |
| `fixtures` | object exactly: `{exact_inventory_verdict: PASS \| REFUSED, coalitions_evaluated: integer 0..32, max_abs_discrepancy: finite float \| null, repeatable: true \| false \| null, missingness_verdict: PASS \| REFUSED}` — the ACTUAL oracle results. `null` marks a field not yet evaluated at the point of refusal; it is never a pass. Optional-field abstention is the expected verified state for this artifact (§11) and yields `PASS` |
| `lime` | object exactly: `{status: CERTIFIED \| WITHHELD_QUALITY_NOT_MET \| NOT_REACHED, policy_sha256}` — the ACTUAL registered-policy outcome |
| `custody` | object exactly: `{handoff_byte_equal: true \| false \| null, custody_counter: integer ≥ 0 \| null}` — the ACTUAL two-account handoff facts |
| `cleanup` | object exactly: `{verdict: VERIFIED \| REFUSED, breach_count: integer ≥ 0, job_object_closed: boolean, inventories_destroyed: boolean, buffers_released: boolean, processes_gone: boolean, directories_removed: boolean, acls_restored: boolean}` — the ACTUAL sealed cleanup facts |
| `anchor` | object exactly: `{deployment_id, entry_sequence: integer ≥ 1, entry_sha256: 64-hex, revocation_epoch_floor: integer ≥ 0}` — the witnessed state `E_s` in force at boundary entry (pre-sitting); the completion entry `E_c` written at the sitting records this head and binds this record by digest and advances `entry_sequence` only (§9.8) |
| `outcome` | object exactly: `{verdict: CONTEMPORARY_ADMISSION_VERIFIED \| REFUSED, reason_code: null \| one closed code from §10.2}` — corresponds to the evidence `decision` object |
| `marker_provenance` | constant `UNRESOLVED` |
| `provenance` | constant `HISTORICAL_UNRESOLVED` |
| `limitations` | array of EXACTLY the seven A1.2 constants, verbatim (§10.2) |

**Prohibitions (binding):** the record NEVER contains raw patient rows, feature vectors, raw predictions, private keys, paths outside the two-account boundary, environment dumps or free-text logs — only the bounded verdicts, counts and digests above. `max_abs_discrepancy` is a single scalar in [0, ∞); `coalitions_evaluated` an integer.

**Ordered-event rules (the missing/repeated/skipped/reordered/contradictory refusals).** For the VERIFIED outcome the event chain MUST be exactly, in order, with every verdict PASS:

`preflight → capture → authentication → producer_hmac → marker_pin → authorization → custody_handoff → warnings_strict_entry → deserialization → warnings_strict_exit → fixtures → numeric_oracle → lime → repeatability → cleanup → complete`

A REFUSED attempt MUST be EXACTLY this shape: the mandatory prefix up to AND INCLUDING the event at which the refusal occurred (that event carries `verdict: REFUSED`, every prior event PASS), then the `cleanup` event (mandatory attempted cleanup; `verdict: VERIFIED` or `verdict: REFUSED` reflecting the ACTUAL outcome of the cleanup attempt), then a terminal `complete` event with `verdict: REFUSED`. (a) No scientific stage AFTER the refusing stage may carry PASS or may run at all — once refusing, no `fixtures`/`numeric_oracle`/`lime`/`repeatability` success events follow. (b) Cleanup is ALWAYS attempted once the boundary has been entered and is ALWAYS recorded, even (trivially `VERIFIED`) for refusals before custody_handoff. (c) The terminal `complete` REFUSED event is explicit; absence of any terminal event, or a REFUSED chain lacking the cleanup event, refuses `transcript_substitution_refused`. (d) A REFUSED chain can never become a VERIFIED outcome by any later action, repair or re-review — correction requires a new G4 sitting. ANY other shape refuses:

- **missing** event anywhere in the mandatory prefix ⇒ `transcript_substitution_refused`;
- **repeated** step ⇒ `transcript_substitution_refused`;
- **skipped** stage (e.g., `deserialization` absent while `fixtures` present) ⇒ `transcript_substitution_refused`;
- **reordered** events (seq ≠ line number, or step ≠ the positional step for a VERIFIED chain) ⇒ `transcript_substitution_refused`;
- **contradictory** success (e.g., a `complete: PASS` event in any REFUSED chain; `cleanup.verdict: REFUSED` with `complete: PASS`; `outcome.verdict: VERIFIED` with `fixtures.exact_inventory_verdict: REFUSED`; `outcome.verdict: VERIFIED` with `cleanup.verdict ≠ VERIFIED`; any PASS-verdict scientific event after a REFUSED event; any event REFUSED before the stage bound to a VERIFIED outcome) ⇒ `transcript_substitution_refused`;
- **on any refusal**: `outcome.reason_code` is exactly one closed code; the signed evidence (success-only) can only be built from a VERIFIED chain (§10.6).

**Reconstruction rule (the only evidence path).** At G5/G6, CE re-derives the evidence payload EXCLUSIVELY from: (1) the re-parsed `transcript.json` (strict §10.5 rules; `seq` = line number); (2) the recomputed event digests and recomputed head; (3) the re-parsed execution-derived record and its recomputed digest; (4) the witnessed G4-sitting entry and the pre-sitting anchor entry; (5) the re-parsed authorization envelope. Any payload field not byte-equal to a value reconstructed this way refuses. A field the reconstruction cannot produce (because it was absent, repeated, skipped, reordered or contradictory) refuses. No artifact, message, ticket, chat, log line or oral statement is an input to reconstruction.

**Refusal reason reachability.** A reason code is reachable only from the stage that owns it (e.g., `numeric_oracle_mismatch` from `numeric_oracle`; `lime_policy_mismatch` from `lime`; `authorization_*` from `authorization`). A transcript claiming a code from a stage that did not run refuses `transcript_substitution_refused`.

### 10.4B Deterministic projection into the evidence record (CA-R4-01)

The signed evidence is a deterministic projection of six named input classes. NO field comes from anywhere else. Any mismatch refuses BEFORE the evidence authority signs; the signer never re-derives heuristically and never accepts a caller-supplied value.

**Input classes (all six required; each re-parsed under §10.5 strict rules; each digest recomputed):**

1. **Authorization envelope** — the exact stored G4 grant (key A signature verification; canonical re-encoding; boundary binding; floor equality per §9.7).
2. **Execution-derived record** — `term1.contemporary-admission-execution-record/v1` (§10.4A); digest recomputed; internal invariants re-checked (ordered-event rules, cleanup seal, outcome consistency).
3. **Ordered transcript** — `transcript.json`; events re-parsed; `seq` = line number; chain verified; head recomputed per §10.4.
4. **Pre-execution witness records** — the execution-start witnessed state `E_s`: the local high-water state in force at boundary entry and its governing book entry (digest recomputed from the legible book).
5. **Completion witness record** `E_c` — the `execution_witnessed` entry written at the G4 sitting before teardown; digest recomputed; `previous_entry_sha256` chain checked.
6. **Post-execution G5 review record** — the CE evidence-review record of THIS attempt. It is a REQUIRED, VERIFIED RECONSTRUCTION INPUT, not an arbitrary caller-supplied digest: it must (i) strict-parse as the closed G5 review object `{schema_version: "term1.contemporary-evidence-review/v1", verification_execution_id, authorization_sha256, transcript_head_sha256, execution_record_sha256, disposition: "VERIFIED-REVIEWED", reviewer_record_ref}`; (ii) bind the exact recomputed head/record/authorization digests of this attempt; (iii) carry disposition `VERIFIED-REVIEWED` — any other disposition refuses minting. (The record is an unsigned CE verdict document; CE holds no keys — its verification is digestic and disposition-structural, never a signature claim.) A missing, mismatched, malformed or non-`VERIFIED-REVIEWED` review record refuses `evidence_review_binding_mismatch`.

**Post-execution issuance metadata (exists ONLY at G6; never execution-derived):** `evidence_id` (fresh UUIDv4 minted at issuance — it cannot originate inside the earlier execution record, which is fixed at execution time) and `evidence_review_sha256` (SHA-256 of the canonical G5 review record supplied at issuance — equally impossible to originate inside the execution record). No other field is issuance metadata.

**Exact source-to-target field mapping (reject mismatches):**

| Evidence key | Exact source |
|---|---|
| `schema_version` | constant |
| `evidence_id` | issuance metadata — fresh UUIDv4 at G6 (never from the record/transcript) |
| `verification_execution_id` | record.`verification_execution_id` — must equal authorization's |
| `deployment_id` | record.`deployment_id` — must equal authorization's |
| `authorization_sha256` | SHA-256(canonical authorization envelope) |
| `transcript_head_sha256` | recomputed head (events + record digest) — must equal the head `E_c` bound |
| `execution_record_sha256` | SHA-256(canonical record) |
| `transcript_event_count` | exact count of re-parsed chained events |
| `anchor_entry_sha256` | digest of `E_c` (the `execution_witnessed` completion entry) — §9.8 |
| `anchor_epoch` | `E_c.revocation_epoch_floor` — must equal authorization `high_water_deployment_epoch` (three-way floor equality) |
| `cleanup_verdict`, `breach_count`, `job_object_closed` | record.`cleanup` — `cleanup_verdict` must be `VERIFIED`, `breach_count` 0, `job_object_closed` true |
| `runtime` | record.`runtime` EXACTLY (one shared representation; byte-equal canonical compare) |
| `fixtures` | record.`fixtures` projected onto the closed VERIFIED-variant constants (`exact_inventory_verdict` PASS, `coalitions_evaluated` == 32, `max_abs_discrepancy` finite ∈ [0, 1e-7], `repeatable` true, `missingness_verdict` PASS); any other value refuses |
| `lime` | record.`lime` EXACTLY |
| `decision` | constant `{verdict: CONTEMPORARY_ADMISSION_VERIFIED, reason_code: null}` |
| `evidence_review_sha256` | issuance metadata — SHA-256(canonical G5 review record); verified per input class 6 (never from the execution record) |
| `marker_provenance`, `provenance` | constants `UNRESOLVED` / `HISTORICAL_UNRESOLVED` — must equal the record's committed constants |
| `limitations` | the exact seven constants (§10.2), byte-equal |

**Execution-derived vs issuance metadata.** Everything except `evidence_id` and `evidence_review_sha256` is execution-derived (directly from inputs 1–6). Those two exist only from the moment of issuance; an evidence payload carrying an `evidence_id` or `evidence_review_sha256` that re-appears anywhere in the transcript, record, witness entries or authorization refuses.

**Byte-equality and refusal.** `runtime`, `fixtures` and `lime` are compared by canonical byte equality against the reconstructed record values; `cleanup_*` likewise; `limitations` by exact array equality; `decision` is fixed. Any deviation — including reformatting, re-serialization drift, a `NOT_REACHED` state surviving into a VERIFIED-projection path, an extra key — refuses (`execution_record_mismatch` for record↔projection mismatch, `transcript_substitution_refused` for transcript mismatch, `evidence_review_binding_mismatch` for a bad G5 input, `authorization_*` for a bad grant). The evidence record ≤ 16,384 bytes; identical bans (paths, keys, rows, raw ids, raw predictions, scores) as v1.

### 10.5 Canonical encoding, strict parsing and the single unresolved-provenance representation

Canonical bytes = UTF-8 of `json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)`. Strict parse: duplicate keys refused (object_pairs_hook), non-finite constants refused (parse_constant), unknown keys refused, trailing data refused. One representation of unresolved provenance exists: the constant `PROVENANCE_UNRESOLVED = "HISTORICAL_UNRESOLVED"`, required by the authorization, the evidence and the transcript chain. No component accepts any other spelling, any boolean, any presence-only flag or any local default. `marker_provenance` analogously pins `"UNRESOLVED"`.

Optional/reference evidence (`design_review_sha256`, `evidence_review_sha256`, witness references) are corroborating only: they must match the authorization/witness/review records; they never self-validate, never widen a failure into a pass, and may not contain secrets, paths, keys, rows, raw identifiers or scores.

**Limits reconciliation.** Authorization envelope ≤ 16,384 B; evidence record ≤ 16,384 B; transcript ≤ 1 MiB with events ≤ 64 KiB each; witness book is physical. Parsers enforce size before parsing; oversize refuses parse, never truncated-parse.

### 10.6 Failure semantics — all failed attempts are unsigned terminal records (normative; CA-R4-02)

Refusals divide into two classes; the boundary between them is absolute. **There is no signed refusal artifact in this candidate.** The proposed signed contemporary evidence is SUCCESS-ONLY.

- **Class U — never reached execution.** Anything occurring before a boundary entry exists: G4-pre pinning refusal, grant refusal at honoring, boundary mismatch, preconditions failure, witness unavailable, abort before custody. These end as witness-book entries and incident-log lines only. Unsigned, never evidence, never admitted.
- **Class T — failed inside a witnessed G4 attempt.** Warnings-strict escape, fixture/oracle/LIME/repeatability failure, authorization revocation discovered mid-sitting, cleanup failure. Per §10.4A the chain closes with: refusing stage (REFUSED) → mandatory attempted `cleanup` (actual outcome VERIFIED or REFUSED) → terminal `complete` (REFUSED). Complete refusal and cleanup evidence is RETAINED unsigned (transcript, record, cleanup report, preconditions log). IF cleanup verified `VERIFIED`, the head is witnessed on the book (reason_code `execution_witnessed`, verdict of the outcome recorded on the entry); the attempt then exists as a witnessed, unsigned, refused terminal artifact. If cleanup did NOT verify, no head is witnessed; the attempt is terminal with NO witnessed binding.
- **Class M — REMOVED.** Signed refusal minting (previously defined with a Class-M prerequisite list) is removed from this candidate entirely (CA-R4-02 — Central Engineering recommends all failed attempts remain unsigned terminal records). A signed refusal artifact would require an explicit owner request, a new schema/decision review and a separate ratification; it does not exist here, and its absence must never be worked around.

`custody_breach`, `operator_aborted` and `witness_unavailable` never produce any record beyond the unsigned artifacts above. A refused attempt can NEVER be reclassified, repaired or re-reviewed into a success; correction requires a fresh G4 sitting and a fresh review chain. A G5 disposition of `REFUSED-REVIEWED` ends the attempt as an unsigned terminal artifact; `REJECTED` likewise. There is no path from any of the above to a signed `term1.contemporary-admission-evidence/v1` record.

Versioning: `term1.contemporary-*-evidence/v1` and `-authorization/v1` are additive under their own ids; neither ratification implies the other; v1 empirical is untouched; test-only envelopes stay test-only; an unratified schema is never operationalized — G6 is the gate for any evidence minting (success-only), and granting it is not implied by ratification of this design. **The empirical v1 issuer (`build_empirical_evidence_record`) remains an unconditional refusal (`historical_evidence_issuance_closed`) under every clause of this document, in every environment, permanently; no contemporary path replaces, wraps, extends or shares code with it.** Parser and synthetic-test existence is never issuance and never opens either seam (§12 G2, §13 CA-ADM-03).

## 11. Independent numerical checks, LIME policy, missingness, repeatability, refusals

Reused verbatim from A1.2 (see `TERM1_A1_2_CONDITIONAL_HISTORICAL_BUNDLE_VERIFICATION.md` §3):

1. **32-coalition SHAP oracle** (`independent_checks.verify_numerics`): exactly `coalitions_evaluated == 32`; TOLERANCE 1e-7; raw **and** calibrated log-odds checked; discrepancy reported as a non-negative finite float; background in-memory only.
2. **Exact fixture inventory** (`expected_fixture_inventory`): exactly two `VERIFIED` + two `ABSTAINED_OPTIONAL_FIELD_MISSING`, exact key sets, `repeatable is True`; any deviation ⇒ `fixture_inventory_mismatch`.
3. **Registered LIME policy only**: `POLICY_SHA256 = 910e574f0a5a2abc68d0c5ccd37ff011d088ad787ba55bc2e00a4894d41f6e61`; CERTIFIED only when every registered fidelity/stability gate passes; otherwise **WITHHELD_QUALITY_NOT_MET**, zero projected weights (never zeros-as-explanations).
4. **Missingness**: optional `trestbps`/`restecg` missing with recorded `missing_reasons` ⇒ `ABSTAINED_OPTIONAL_FIELD_MISSING`; absent/invalid reason ⇒ refusal. Missingness abstention happens **before** any predictor call (proven by the A1.3 isolated-worker abstention control).
5. **Repeatability**: double prediction; explanations and LIME state sha256 must match exactly; mismatch ⇒ refusal.
6. **Refusal controls** per parser/capture/pins/quarantine/identity/handoff/custody; unconditional refusals are never weakened, stubbed or "fixed" to let a run pass.

## 12. The future A2 procedure — exact sequence and gates (CA-R2-02 reconciled)

Gates are owner acts; review gates are CE acts; each is fail-closed, strictly ordered, and none is authorized by this document. The disabled implementation is reviewable **before any real key is created** (G2 precedes G3; G3 is provisioning and happens only after the fabricated candidate passes).

- **G0 — Independent design review.** CE reviews this document and the §13 amendments. Rejection ⇒ return to design. Until G0 passes, nothing else exists.
- **G1 — Owner design ratification.** Owner signs the ratification text (§14) at a named commit/tree. Not a provisioning, implementation, execution or issuance grant.
- **G2 — Disabled-candidate implementation and independent fabricated-artifact verification.** A separately reviewed implementation lands the §3.1 seams (`historical_loading_seam`, `contemporary_evidence` parser, witness/anchor client) exercised **only on fabricated synthetic artifacts** and **only with test keys** (generated, used and destroyed inside the implementation harness; never provisioned keys), using the A1.3-style isolated IPC harness. The historical path remains closed throughout; the operational worker/backend remain disabled; no real key material exists yet. CE independently verifies the fabricated-candidate evidence. G2 exists so the first historical execution is not the first execution of the seam; it also freezes the exact-seam source that G3 provisions against.
- **G3 — Real provisioning authorization.** Only after G2 verification passes: owner authorizes offline two-keypair Ed25519 provisioning (§8–§9): key generation, §8.5 trust-file pinning ceremony, deployment-id selection, witness-book genesis entry, private custody verification. Provisioning is not execution; provisioning creates no admissible evidence.
- **G4-pre — Witnessed read-only pinning sitting (before any grant exists).** A separate witnessed sitting at which the owner, the witness and the operator — NO deserialization, NO copy, NO open-for-write — re-observe the artifact read-only at its pinned location and record: directory name, byte sizes and SHA-256 digests of the artifact, all six siblings, the marker and the protocol/panel digests, each against the independently witnessed §5 pin; plus `pinning_record_verdict` (`MATCH` or `MISMATCH`) and `pinning_record_sha256` (digest of the canonical pinning record, bounded printable ASCII, no paths retained). A `MISMATCH` refuses the sitting and no G4 grant may be signed. This gate exists so the final G4 grant can bind an OBSERVED pinning record rather than an asserted one; the pinning record it produces is the digest the grant must carry (`pinning_record_sha256`). This is a BOUNDED READ-ONLY OBSERVATION ONLY — it is not execution, not capture, not deserialization, not admission — and it does NOT occur now, is NOT authorized by this design, and does NOT open any historical content.
- **G4 — Exact owner-local execution authorization.** Owner grants, in writing: commit/tree, `deployment_id`, owner + reviewer boundary identities, attempt budget (**one**), trusted-clock source, the `pinning_record_sha256` from the G4-pre sitting, the `design_review_sha256` of the CE pre-execution review record, witness for the sitting. The execution runs the ordered sequence below with test-produced code only; the first historical deserialization ever attempted happens here, exactly once, under witness. Output: nothing signed; the chained transcript, the execution-derived record and their witnessed `transcript_head_sha256` (§10.4/§10.4A) plus the cleanup report and preconditions log.
- **G5 — Independent evidence review.** CE re-verifies the G4 attempt end-to-end against the witness book and the chained transcript (recompute events, recompute the execution-derived record digest, recompute head, compare all three to the witnessed binding; audit preconditions/cleanup). The G5 verdict is recorded as a CE evidence-review record whose digest is `evidence_review_sha256` — this digest is bound into the G6 evidence record and NOWHERE else, and the evidence can never be minted before this review exists. Review failure ⇒ the attempt is terminal (`REFUSED-REVIEWED` or `REJECTED`), an unsigned terminal artifact under §10.6; the witness floor is not raised; nothing is issued; design revision required before any new grant.
- **G6 — Issuance/admission consequence authorization.** After G5 passes, the owner separately authorizes (or declines) minting `term1.contemporary-admission-evidence/v1` from the RECOMPUTED transcript and RECOMPUTED execution-derived record (§10.4A), bound to `evidence_review_sha256` — and separately any later admission/activation consequence, which is never implied. Only G6 can open the contemporary issuance seam; `historical_evidence_issuance_closed` in `empirical_authorization.py` remains the default for the v1 path regardless. Absent G6, the unsigned chained transcript + witness entries are the terminal artifacts and nothing is admissible for anything. A failed attempt has no G6 path at all; only a `VERIFIED-REVIEWED` attempt may mint, and G6 mints exactly the §10.2 success-only variant.

**G4 sequence (fail-closed; one attempt; every step emits a transcript event, §10.4):**

1. Preflight: `git fetch`; HEAD/tree/ancestry vs the granted commit; worktree clean; `pip check` and `pip freeze` verbatim on the full ML runtime; `sys.executable`/`sys.version`/distributions recorded; runtime pins exact equality; `python -V` recorded. Any deviation ⇒ STOP, `environment_mismatch`.
2. Handle-pinned capture; snapshot bounds (`MAX_FILE`/`MAX_TOTAL`, planted-sentinel fast path, unknown inventory refused). ⇒ STOP, `capture_authentication_failed`.
3. Present-day authentication per §2 (digests+sizes exact; identity mapping match **before** loader; directory-name binding). ⇒ STOP, `expected_artifact_binding_mismatch`.
4. Producer HMAC per §4 (§4.2 if key absent). ⇒ STOP, refusal (`producer_key_not_in_owner_custody` / `producer_hmac_mismatch`).
5. Marker consistency and witnessed pin per §5. ⇒ STOP, refusal (`marker_consistency_failed` / `marker_pin_mismatch`).
6. Authorization verification per §8–§9: parse; boundary binding; witness-book/head binding; EXACT epoch/head equality per §9.7 — `grant.revocation_epoch == grant.high_water_deployment_epoch == witnessed floor`, local state == current witnessed entry; any intervening revocation ⇒ `revocation_epoch_stale`; the 24 h freshness window never excuses an advanced floor; `verification_execution_id` match; `design_review_sha256` match; `pinning_record_sha256` match; validity window against the witnessed trusted clock. ⇒ STOP, refusal (`authorization_*` / `revocation_epoch_stale` / `high_water_*` / `design_review_binding_mismatch` / `pinning_record_mismatch`).
7. Two-account staged handoff per §7.2 (source↔stage byte-equal; custody counter 0). ⇒ STOP, `custody_breach`.
8. Warnings-strict scope entered; deserialization via the §7.2 seam only; scope exited. Any warning-as-error ⇒ STOP, `warnings_strict_refusal`.
9. Fixture verification per §11 (oracle; exact inventory; LIME policy; missingness; repeatability). ⇒ STOP, `fixture_inventory_mismatch` / `numeric_oracle_mismatch` / `lime_policy_mismatch` / `repeatability_mismatch`.
10. The chained transcript and the execution-derived record (§10.4, §10.4A) are assembled by the pipeline from ACTUAL measured outcomes; the pipeline NEVER emits a signature; the record's digest (and its committed provenance constants, §9.8) is committed into the head; the events either chain to a witnessed head with `cleanup_verdict: VERIFIED` or the attempt is refused with the matching closed reason code. No value in either artifact is supplied by the caller.
11. Cleanup verified: buffers released; captured/staged inventories destroyed; handles closed; processes gone; directories empty/removed; ACLs restored. `cleanup_verdict` must be `VERIFIED`; otherwise no witness entry, no G5, no G6.
12. Witnessing: owner + witness compute the head (which now commits to the execution-derived record) inside the boundary per §10.4/§10.4A and record it on the witness book together with the authorization digest, the execution record digest, execution id, deployment id and cleanup verdict. Outputs: the protected `transcript.json`, the protected execution-derived record, the cleanup report, the preconditions log, the witness entry. Nothing else is written anywhere; nothing is transmitted.

**Stop conditions voiding an attempt outright (no retry without a new G4):** custody breach; any digest/identity mismatch; any warning escaping the strict scope; missing producer key; G4-pre pinning mismatch (no grant may be signed thereafter); witness book unavailable, behind or regressed; floor advance found mid-attempt (witnessed floor raised during the sitting ⇒ refuse `revocation_epoch_stale`; the grant dies, immediately and permanently, for this sitting); unknown inventory; any step reaching network/DB/subprocess it was not granted; any output missing the §0 statement; any signature produced before G6.

## 13. Proposed policy amendments (exact texts; for independent review; NOT applied)

**CA-ADM-01 — verification-document status header.** Set the Status field of `docs/term1/TERM1_A1_2_CONDITIONAL_HISTORICAL_BUNDLE_VERIFICATION.md` to include:

> `… A contemporary admission DESIGN (`docs/term1/TERM1_A1_2_R2_CONTEMPORARY_ADMISSION_DESIGN.md`) is commissioned (owner, 2026-12-01, design phase only) and under independent design review; it authorizes nothing. `HISTORICAL_ADMISSION=CLOSED`; `HISTORICAL_MARKER_PROVENANCE=UNRESOLVED`.`

(The acceptance-side status line was already published additively; this completes the design pointer on review approval only.)

**CA-ADM-02 — mandatory UNRESOLVED clause for all contemporary records.** Add to `docs/term1/TERM1_A1_EMPIRICAL_RATIFICATION_DRAFT.md` (or its successor):

> Every contemporary admission or A2 procedure under this repository must carry `historical provenance: UNRESOLVED` and `marker_provenance: UNRESOLVED` verbatim; every contemporary evidence record must carry `provenance: HISTORICAL_UNRESOLVED` as the single `PROVENANCE_UNRESOLVED` constant. A record or verifier accepting any other spelling is structurally invalid and must be refused. No clause of this ratification may be read as establishing, implying or encoding historical producer identity, historical reproducibility, historical marker validity, clinical validity, A3, B or activation.

**CA-ADM-03 — issuance-seam reachability (CA-R4-04 reconciled).** Add:

> Opening the historical evidence-issuance seam (`build_empirical_evidence_record`) or the contemporary issuance seam is a separate, explicit, owner-granted ratification (a G6/ESC-class decision each). Neither is implied by design review, design ratification, provisioning authorization, implementation of the disabled candidate, execution grant, execution success, or any signature validity. The strict contemporary parsers and the synthetic verification seams MAY be implemented and tested at G2 (fabricated artifacts, test keys only); parser existence and synthetic testing are NOT issuance and NOT operational admission. Historical issuance remains unreachable in every environment (`historical_evidence_issuance_closed` stands for v1, unconditionally and permanently). Operational admission remains unreachable: every production gate in `term1_ai_worker/verify_local_bundle.py` stays unmodified until an explicit owner grant names them. Any code path reaching historical issuance or operational admission without a named grant is a defect.

**CA-ADM-04 — no parallel verification architecture (narrowed).** Add:

> Contemporary admission reuses, unmodified, the A1.1-R2 custody implementation and the A1.2-R2/R3/R4 verified components, extended only by the §3.1 seams, each under scoped review. A parallel verification path, alternative route, shadow capture or "verified differently" mechanism introduced outside this design is refused by default and requires full re-review from A1.1 onward. Unchanged A1.1 components require only scoped seam review — not re-review — when a §3.1 seam is added.

**CA-ADM-05 — production-gate freeze.** Reaffirm in `term1_ai_worker/verify_local_bundle.py`'s review notes: the three production refusals stay unmodified until an owner grant explicitly names them; removal in any other context is out of scope for A1.x.

## 14. Owner ratification text (the design itself — NOT a G2–G6 grant)

Any owner choosing to ratify this design signs a text of exactly this shape (stored with the owner's decision record; never committed to this repository):

> I, the owner of CardioAssist-AI, having read `docs/term1/TERM1_A1_2_R2_CONTEMPORARY_ADMISSION_DESIGN.md` at commit `<commit>` tree `<tree>`, ratify it as the design of record for a possible future contemporary admission of `cai_real_cleveland_d047_20261027T070610Z_deffa577`.
> I ratify design content only. I do **not** grant provisioning, implementation, execution, evidence issuance, historical deserialization, A2, A3, B, any migration, any patient-visible display, any clinical claim, or any merge by this ratification.
> I acknowledge `historical provenance: UNRESOLVED`; `HISTORICAL_PRODUCER_VERSIONS=UNPROVEN`; `HISTORICAL_REPRODUCIBILITY=UNPROVEN`; `HISTORICAL_ADMISSION=CLOSED`; and that no present-day evidence can establish historical provenance.
> I retain final ratification and authorization over every later gate (G2, G3, G4, G5, G6), each of which requires its own separate written grant.
> Reviewers of record: Central Engineering (independent design review). Historical marker provenance discovery is out of scope and not reopened by this ratification.

**Central Engineering sign-off for design review, when given, must be explicit, dated and name the reviewed commit/tree; silence is rejection, not approval.**

## 15. Open questions for the owner and Central Engineering (blocking ratification)

1. §9.0 (CA-R3-02): confirm the three-role model (owner/operator; a qualified human witness physically present at every countersigned point; CE independent source/evidence review that is never presence and never a countersignature) and the fail-closed `witness_unavailable` rule, or name specific amendments. No ceremony proceeds without the witness physically present.
2. §9.2/§9.7/§10.2 (CA-R3-03): confirm the exact-equality honoring semantics (`grant.revocation_epoch == grant.high_water_deployment_epoch == witnessed floor == local state`), the strict entry-sequence chain monotonicity, `issued_at` non-decreasing rule, the wall-clock vs monotonic execution time split, the 24 h freshness-as-age-only rule, and the §9.4 S0–S7 durable recovery states — or name specific amendments.
3. §9.4: confirm the single-file fact discipline (temp-write + fsync + rename + dir-fsync; deliberately not a SQLite row; filesystem rename is NEVER cross-resource atomicity and is never described as such).
4. §9.7/§10.2/§9.8 (CA-R4-03): confirm the entry-sequence vs revocation-floor separation — an append-only `entry_sequence` advance (including the completion `execution_witnessed` entry) never invalidates honoring; only a `revocation_epoch_floor` advance does; the five-concept binding table; provenance constants committed into the record; fork/rollback refusals — or name specific amendments.
5. §10.4B (CA-R4-01): confirm the six named reconstruction input classes (authorization envelope; execution-derived record; ordered transcript; pre-execution `E_s` witness records; completion witness record `E_c`; post-execution G5 review record — required and verified, never caller-supplied), the exact source-to-target mapping, and that `evidence_id` and `evidence_review_sha256` exist only at issuance.
6. §10.2/§12 (CA-R3-04, CA-R4-01): confirm the authorization binds `design_review_sha256` (pre-execution CE review) and `pinning_record_sha256` (G4-pre sitting), and the G6 evidence binds `evidence_review_sha256` (post-execution CE review) and `execution_record_sha256` — i.e., no evidence record may be required to exist before the execution it reviews, and no grant may be required to exist after the fact it authorizes.
7. §12 (CA-R3-04): confirm the G4-pre witnessed read-only pinning sitting as a mandatory pre-grant gate — bounded read-only observation, no deserialization, no copy, no open-for-write — or reject it (a rejection means no G4 grant can ever bind an observed pin; the consequence must then be stated explicitly).
8. §10.6 (CA-R4-02): confirm the SUCCESS-ONLY simplification — every failed attempt remains an unsigned terminal record (complete refusal/cleanup evidence retained); there is no signed refusal variant in this candidate; `operator_aborted`, `witness_unavailable` and `custody_breach` never produce any signed artifact. Declining requires explicitly requesting a signed refusal variant and re-opening §10.2/§10.4A/§10.4B/§10.6 review.
9. §10.4A (CA-R3-01, CA-R4-02): confirm the execution-derived record as the sole reconstruction source, the commit of its digest into the witnessed head, the missing/repeated/skipped/reordered/contradictory refusal rules, and the mandatory attempted-cleanup-then-explicit-terminal-refusal failure sequence.
10. CA-ADM-01…05: approve, amend, or reject — one decision each, in writing.
11. Contemporary schemas (§10.2, §10.4A, §10.4B): ratify the proposed ids/fields as-is (including `design_review_sha256`, `pinning_record_sha256`, `execution_record_sha256`, `evidence_review_sha256`, success-only `decision`), or direct amendments; and is v1 anticipated to be ratified at all, or is the contemporary record the terminal artifact?
12. §7.2 seam scope approval (the only deserialization location that may ever open, pending G2's fabricated-artifact verification).
13. G6 disposition, in principle: is the owner willing ever to authorize minting `term1.contemporary-admission-evidence/v1` (success-only) for this artifact, or should the unsigned chained transcript plus witness entry be the terminal artifact? (No operational effect now; avoids false expectations later.)
14. Confirmation that no clause above is to be read as schema ratification, A2 ratification, schema/admission authorization, or A3/B authorization of any kind.

## 16. Marker preservation statement (binding, verbatim)

`HISTORICAL_MARKER_PROVENANCE=UNRESOLVED` · `HISTORICAL_PRODUCER_VERSIONS=UNPROVEN` · `HISTORICAL_REPRODUCIBILITY=UNPROVEN` · `HISTORICAL_ADMISSION=CLOSED` · `SYNTHETIC_FIXTURE_ONLY_HISTORICAL_UNRESOLVED` · `historical provenance: UNRESOLVED`

Nothing in this design, citing it, reviewing it, or (hypothetically) ratifying it changes any of the above. Any drift in them is a defect.

## 17. Consolidated owner ratification proposal (single block; no approval inferable)

One decision per numbered item; each may be taken or declined independently. Signature of §14 alone does not decide any of these; a "yes" here still creates no operational effect without its own explicit grant. Central Engineering records this block only as received; it does not infer, pre-fill or default any item.

**Finding completion map (this revision closed):** CA-R3-01/CA-R4-01 → §10.4A, §10.4B (execution-derived record; deterministic total projection; reconstructed-only signed values) · CA-R3-02 → §9.0 (three roles; witness protocol) · CA-R3-03/CA-R4-03 → §9.2, §9.7, §9.8 (sequence vs floor separated; exact-equality monotonicity; committed provenance constants) · CA-R3-04/CA-R4-01 → §10.2, §10.4B, §12, §13 (pre-execution `design_review_sha256` / post-execution `evidence_review_sha256`; G4-pre pinning sitting; refusal path closed) · CA-R4-02 → §10.4A, §10.6, §12 (internally consistent failure/cleanup sequencing; success-only signed evidence; all failed attempts unsigned terminal records) · CA-R4-04 → §12 G2, §13 CA-ADM-03 (parsers/synthetic seams testable pre-G6; historical issuance and operational admission unreachable; v1 issuer unconditionally closed; three production refusals intact).

1. **G1 (ratify design):** "I ratify `docs/term1/TERM1_A1_2_R2_CONTEMPORARY_ADMISSION_DESIGN.md` at `<resolved after CE acceptance of this revision>` as the design of record (design only), including the CA-R2, CA-R3 and CA-R4 corrections (execution-derived witness-head record; deterministic six-input projection; witness role model; sequence/floor epoch separation; success-only signed evidence; authorization-vs-evidence ordering; v1 issuer closed)." ☐ Yes ☐ No ☐ Amended (amendments named)
2. **G2 (disabled-candidate implementation with test keys only):** "I authorize a separately reviewed implementation PR limited to the §3.1 seams and fabricated-artifact verification with test keys only (no real key material)." ☐ Yes ☐ No (not now)
3. **G3 (real provisioning authorization):** "I authorize offline provisioning of the two Ed25519 contemporary authorities, the §8.5 trust-file ceremony, the deployment-id selection and the witness-book genesis entry — only after G2 verification passes." ☐ Yes ☐ No (not now)
4. **G4-pre (witnessed read-only pinning sitting):** "I authorize, in principle, a witnessed read-only pinning sitting before any G4 grant may be signed (read-only observation; no deserialization; no copy; no open-for-write). Its timing, participants and record format are fixed at grant time." ☐ Yes ☐ No ☐ Amended (amendments named)
5. **G4 (exact owner-local execution authorization):** not grantable yet; wording fixed at grant time per §12 (attempt budget one; trusted-clock source; `pinning_record_sha256` binding; `design_review_sha256` binding; witness present). Noted, not granted by this block.
6. **G5 (independent evidence review):** not grantable yet; wording fixed at review time; its record's digest (`evidence_review_sha256`) is bound into G6 only. Noted, not granted by this block.
7. **G6 (issuance/admission consequence):** not grantable yet; wording fixed at grant time per §12; noted, not granted by this block. In principle (advisory only), the owner may indicate a preference for the unsigned chained transcript + witness entry as the terminal artifact, or willingness to consider minting `term1.contemporary-admission-evidence/v1` (success-only) later — recorded as preference, creating no grant.
8. **CA-ADM-01 (verification-document status header):** ☐ Approve ☐ Amend (named) ☐ Reject
9. **CA-ADM-02 (mandatory UNRESOLVED clause for all contemporary records):** ☐ Approve ☐ Amend (named) ☐ Reject
10. **CA-ADM-03 (issuance-seam reachability; parsers testable at G2; historical issuance and operational admission unreachable; G6-class ratification each):** ☐ Approve ☐ Amend (named) ☐ Reject
11. **CA-ADM-04 (no parallel verification architecture; narrowly reviewed §3.1 extensions):** ☐ Approve ☐ Amend (named) ☐ Reject
12. **CA-ADM-05 (production-gate freeze reaffirmed until explicit owner grant names the three refusals):** ☐ Approve ☐ Amend (named) ☐ Reject
13. **CA-R4-02 success-only simplification:** "I confirm every failed attempt remains an unsigned terminal record and the signed evidence is success-only; I do not request a signed refusal variant." ☐ Yes ☐ No — if No, name the refusal-variant requirements for a separate review.
14. **CA-R4-03 witness/epoch separation:** "I confirm the entry-sequence vs revocation-floor separation and the per-field anchor binding table in §9.8." ☐ Yes ☐ No ☐ Amended (amendments named)
15. **Explicit non-grant reaffirmation:** "Nothing in this block authorizes historical artifact access, historical deserialization, private-key provisioning outside the G3 sentence above, the G4-pre sitting itself (which requires its own written grant naming commit/tree and the witness), A2, A3, B, migration, persistence, patient-visible display, clinical claim or merge. The historical D-047 identity validator is unaffected; no sealed artifact behavior changes; `HISTORICAL_ADMISSION=CLOSED` stands in every environment."

*Central Engineering records this block only as received; it does not infer, pre-fill or default any item. No item executed, provisioned, witnessed or minted as a consequence of this document.*
