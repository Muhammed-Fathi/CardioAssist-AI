# Term-1 A2 — V12 Connected Execution Contract Correction (supersedes V11 §8A)

**Date:** 2026-12-02
**Branch:** `arena/b7a7d9ec-cardioassist-ai`
**Base:** `4617ae2c16c03a97ba39077773d55019b13308b5` (V11, tree `10317d94…`)
**Supersedes:** V11 §8A, whose N1–N14 procedure was neither the V9 set nor executable
**Governance:** `V11_COMPONENT_IMPLEMENTATION=ACCEPTED_BOUNDED`,
`V11_CONNECTED_EXECUTION=NOT_ACCEPTED` → this packet answers the second clause only.

This packet reports an **executable implementation** and, for the first time, a
**connected portable execution that actually ran**: a real isolated subprocess over the
exact packaged source, its real report bytes consumed by the production consumer, its
intermediate record reviewed separately and sealed in the dedicated fabricated-test
domain. It does **not** report a genuine run, a native Windows observation, a provisioned
authority, or issued genuine evidence. Those remain absent, and the sections below say
exactly where they stop and why.

## 0A. V12 — the six connected-execution findings, and how each is closed

V11's components were accepted; the connected path was not. The defects Central named
were deterministic — each would have failed on the owner's host — and each is now closed
by code with a refusal that names itself, plus a test that fails if the guard is removed.

| Finding | V11 defect | V12 closure |
| --- | --- | --- |
| **F01** report transport | the connected leg could take the lossy diagnostic digest, and the process binding was compared against a session value the consumer itself supplied | `consume_worker_report(session=…)` delegates to the accepted `read_worker_report_from_session`: raw bytes only, digest bound, strict parse, and the report's **own** PID compared with the launched PID |
| **F02** source identity | the entry digest was computed over repository-relative names while the worker checks **staged** names, so verification was unmatchable; the digest map could be monkeypatched | one `build_candidate_source_package()` operation produces the bytes, the staged names and the digest map; the production spec and the real serialization are exercised; the staged subprocess authenticates its own program by digest |
| **F03** operational trust | `verify_protected_storage` called `evaluate_file_access_policy`, which **does not exist**, so Windows could only ever return `single_file_evaluator_unavailable`; the commitment travelled with the keys it vouched for | rebuilt on APIs that exist; the commitment moved to a separate protected manifest proved by the digest the spec names; a key swap **and** a matching recomputed commitment are both refused; off-Windows refuses honestly |
| **F04** issuance contract | ten named defects (A–J): caller-flag gate, self-continuity, partial sibling set, intermediate record, relabelling, optional revocation state, un-derived controls, exit-code-only cleanup, self-signed review, unsafe bindings | `empirical_issuance.py`: one final-schema builder, one format for signing and verification, every binding compared against an independent value, and a fabricated-test domain that is structurally unable to issue genuine evidence |
| **F05** connected test | none existed that ran the real staged program | `empirical_connected.py` + `a2_test_only_entry.py`: a real `python -I -P -B` subprocess with a foreign cwd, over the exact package, with the real consumer, and 22 tests including six substitution refusals |
| **F06** campaign | §8A listed operator steps that were neither the V9 set nor executable | one command, `python -m term1_ai_worker.empirical_campaign`, restoring the V9 identities: 13 expected refusals observed, N3 recorded as `REQUIRES_NATIVE_WINDOWS`, 0 failures |

Section 8A is now the executable campaign. The V11 text above remains as the record of
what V11 claimed, with the two claims V12 changed marked inline.

## 0. V11 — what Central asked for, and what changed

Central's V10 disposition was `V10_TECHNICAL_IMPLEMENTATION=ACCEPTED_BOUNDED` with
`NATIVE_EMPIRICAL_INTEGRATION=INCOMPLETE`, and — the operative sentence — **Central
does not accept that every remaining blocker is operational rather than engineering.**
Six engineering findings were named. All six are now closed in code; none was closed
by documentation.

| Finding | Was | Now |
| --- | --- | --- |
| **F01** actual isolated execution | `run_worker_leg` called `worker.run_worker(brief)` **in-process**; no staging, logon, Job Object or protected report transport | The empirical leg runs through the **accepted** `execute_protected_stage_session` via `build_empirical_launcher → build_a2_launcher → the accepted launcher`. There is **no second staging implementation**. The in-process path is retained but mechanically labelled `IN_PROCESS_TECHNICAL_ONLY` and cannot produce a genuine-eligible observation set. |
| **F02** spec transport | only `execution_authorization` + `scratch_root` crossed | **v2 spec** (`term1.a2.native-worker-spec/v2`) carries the signed policy, signed registry entry, signed execution authorization, the three public anchors **and** the anchor commitment. `v1` is byte-identical (17 keys) when no empirical block is present. Secrets — producer HMAC key, private authorization key, reviewer key, issuance secret — are **refused by name** on both encode and decode. |
| **F03** operational trust | `provision_boundary(test_only=False)` took caller-supplied material; a runbook line set a module global | New `term1_ai_worker/empirical_authority.py`: protected anchor **store** + a separate **commitment** file, native access-policy verification, exact target identity, verified owner/reviewer roles, and a worker-side check that re-derives the commitment. An operational boundary **cannot be constructed** without a commitment, and the worker trusts the commitment rather than the keys in the spec. |
| **F04** native observations | `processes_left=0` was derived from `root_removed and sys.platform == "win32"`; exit code from in-process success | Observations come from the accepted session's `resource_and_cleanup` / `worker_execution` and the accepted `ProcessContainmentResult`; `native_observations_from_session` + `require_native_observations` refuse on any missing value, non-integer exit code, non-zero job count/handles, or a fact the session and containment disagree about. The inferred zeros are **gone**, on every platform. |
| **F05** genuine issuance | unconditional refusing stub; runner signed its own review | Real `review_completed_run` (reviewer's key) and `issue_genuine_evidence` (issuer's key) are **separate phases** with separate authority; the execution phase holds no reviewer key and produces no envelope. Issuance is complete behind the operational gate and refuses before it. `register_verified_operational_root` accepts only a loader-verified `OperationalAuthority`, never a bare digest. |
| **F06** runbook | "generate four Ed25519 key pairs" | Corrected: the producer HMAC key **already exists and must not be regenerated**; four roles ≠ four identical algorithms; the per-role algorithm and custody are tabulated, and the owner is never told to patch a global. |

**What is still absent, and is genuinely operational:** no operational key material
exists in this tree, `OPERATIONAL_BOUNDARY` is `None`, and the anchor loader refuses
off Windows by construction. `REAL_A2=NOT_RUN`, `GENUINE_AUTHORITY_PROVISIONING=NOT_AUTHORIZED`,
`GENUINE_EVIDENCE_ISSUANCE=NOT_AUTHORIZED`.

---

## 1. What changed, in one paragraph

V9 *prepared* the contemporary empirical route and kept it closed: it declared the
conditions, refused at two gates, and left the mechanism unbuilt. V10 **builds the
mechanism**: strict field-specific policy validation, four separated Ed25519 trust
roles verified against a provisioned boundary object, a signed execution authorization
with eleven-part binding, signed-registry lane derivation, a durable single-use
reservation, a worker that re-verifies every signature itself, exactly one
deserialization of the authenticated bytes, the accepted scientific battery, measured
cleanup, a bounded intermediate evidence record, an independent review of the completed
record, and independent verification of that review. The complete path executes on
fabricated material — `45/45` harness controls pass — while the **production entry
still refuses the owner's artifact** because no operational authority exists.

---

## 2. D1–D10 crosswalk

| Decision | Where implemented | How it is enforced, not declared |
| --- | --- | --- |
| **D1** single signed authorization, one owner-local session, ≤24 h, explicit UTC bounds, consumed on first reserved use, expiry applies to A2 verification | `empirical_candidate.validate_policy` (`MAX_VALIDITY_SECONDS`), `verify_execution_authorization`, `LocalConsumptionState.reserve/complete` | The interval is **ordered and bounded by arithmetic** on parsed epoch seconds, not string comparison; `not_before < now < expires` is checked against a supplied clock; `reserve` happens **before** any byte is staged and `complete(executed=False)` **burns** on any failure. Expiry is checked on the grant, never on serving. |
| **D2** protected owner-local consumption/high-water, atomic reserve/complete/burn/replay, stated rollback limitation | `LocalConsumptionState` over the accepted `a2_seam_trust.ConsumptionState` | Reuses the accepted exclusive-lock state machine — no second implementation. `ROLLBACK_LIMITATION = NOT_PROOF_AGAINST_FULL_SYSTEM_RESTORE` is returned by `limitations()` and recorded in every report. Replay, revocation and high-water regressions have distinct refusal codes. |
| **D3** four separate trust roles; worker verifies against a trusted public anchor; never a caller-supplied public key; never manufactured identities | `EmpiricalTrustBoundary`, `provision_boundary`, `WorkerEmpiricalAnchors`, `role_digests()` | `provision_boundary` **refuses** when any two roles share key material. The boundary is an object, not a module-level registry; `OPERATIONAL_BOUNDARY is None`. The worker rebuilds only the public half (`worker_anchors_from_mapping`), holds no producer HMAC key, and verifies signatures itself. |
| **D4** protected owner-local revocation, atomic, checked before execution and immediately before issuance | `LocalConsumptionState.revoke/assert_not_revoked`, called in `run_empirical_verification` before reservation and in `verify_completed_run` | Revocation is re-read from disk at both boundaries. `REVOCATION_LIMITATION = REMOTE_REVOCATION_UNKNOWN_UNTIL_MATERIALIZED_LOCALLY` is recorded; this is not an online freshness service and does not claim to be. |
| **D5** exact binding of artifact, manifest, marker, all six siblings, commit, tree, deployment, authorization identity, owner+reviewer, high-water, policy digest, route, runtime | `verify_execution_authorization`, `require_grant_shape`, `authenticate_capture` | Every compared value is established **independently** of the grant: the policy digest from the validated policy, the runtime from a measurement, the marker and sibling digests from the captured bytes, commit/tree/deployment and owner/reviewer from the boundary object. The signature is verified **last**, over the bytes just cross-checked. |
| **D6** `NOT_AVAILABLE` ⇔ `reference_evidence_sha256 = null`; `AUTHENTICATED_MATCH` ⇔ authenticated digest + real comparison; never fabricate a reference | `validate_policy` reference block, `evaluate_reference` | The coupling is checked in both directions. A `NOT_AVAILABLE` policy carrying a digest is malformed; an `AUTHENTICATED_MATCH` with no digest or no matching comparison is refused. `evaluate_reference` returns `requirement_bypassed: False`. |
| **D7** marker digest accepted only through the independently authorized grant; `MARKER_PROVENANCE=UNRESOLVED`; never claim a producer signature; never regenerate the marker | `authenticate_capture` (digest measured from bytes), `verify_execution_authorization` (marker compared to that measurement), `_build_intermediate_record` | The grant carries the marker digest, the worker **measures** it from the staged bytes, and the two must agree. The produced record carries `marker_provenance: UNRESOLVED` as a fixed literal and `verify_completed_run` re-checks it. No code path writes, rewrites or regenerates a marker. |
| **D8** genuine evidence only from native, on-pin, restricted execution; Linux/simulated/off-pin stay technical-only | `run_empirical_verification` qualification, `custody_class()`, accepted `a2_seam_evidence` runtime gate | Qualification is `NATIVE_GENUINE` only when **all** of: on-pin measurement, `NATIVE_HANDLE_PINNED` custody, non-test boundary. Off Windows the custody is `SIMULATED_CAPTURE_BYTES` and the qualification is `OFF_PIN_TECHNICAL_ONLY`. The accepted evidence layer independently refuses with `evidence_runtime_not_native`. |
| **D9** three lanes distinct; historical admission CLOSED; original never relabelled synthetic; empirical PASS is compatibility for that artifact+runtime only | `resolve_worker_lane`, `empirical_worker_gate`, `derive_executable_lane`, `condition_report` | Synthetic bytes always resolve to the synthetic lane. Non-synthetic bytes derive `historical_artifact` from the bytes alone and that lane still refuses **first**. Only a complete signed-document set permits the empirical lane, and even then `artifact_origin`/`provenance` stay `HISTORICAL_ORIGIN` (`provenance_relabelled: False`). |
| **D10** lane derived from authenticated artifact identity + signed ratified registry entry + separately verified authorization + exact binding; worker verifies registry and authorization itself; never from a caller lane/boolean/attribute/spec registry | `verify_registry_entry`, `derive_executable_lane`, `empirical_worker_gate`, `evaluate_empirical_verification_eligibility` | The registry entry is signed by the **review** role — distinct from the **execution-authorization** role — and is verified against `boundary.review_public`, which is provisioned independently. `caller_lane` may only **agree**; a differing caller lane is refused rather than overridden. An unsigned or foreign-signed entry carried in the spec refuses. |

---

## 3. V10 F01–F04 closure evidence (retained; V11 additions in §0 and §4.0)

### F01 — policy validation (was `all(RATIFIED_POLICY.values())`)

The old truthiness test could never accept a correct policy (because a legitimate
`NOT_AVAILABLE` disposition carries `None`) and would have accepted a broken one.
`validate_policy` now checks, in order: exact key set **including the attestation**;
schema; every identifier's shape and path-likeness; `owner_id != reviewer_id`;
interval ordering **and** the 24 h bound by arithmetic; the reference/nullability
coupling; that the record **names** the anchor that attested it; and the Ed25519
attestation over the canonical payload.

Refusals demonstrated by tests: `empirical_policy_malformed` (missing/extra field,
non-null reference under `NOT_AVAILABLE`, absent digest under `AUTHENTICATED_MATCH`),
`empirical_policy_interval_exceeded` (unordered, > 24 h), `empirical_policy_expired`,
`empirical_policy_not_yet_valid`, `empirical_policy_conflict` (reviewer = owner),
`empirical_policy_unauthenticated` (unsigned, tampered bytes, unbound anchor),
`empirical_anchor_untrusted` (foreign key).

### F02 — real trust-anchor binding, not populated dictionaries

There is no module-level genuine-authority registry to populate. `provision_boundary`
validates role separation and freezes an `EmpiricalTrustBoundary`; `OPERATIONAL_BOUNDARY`
is `None`; `provision_genuine_authority` and `register_genuine_authority` refuse. A
caller-supplied `authorization_verified=True` has **no parameter to occupy** — a test
asserts that the name is absent from the gate's signature. A caller cannot pass an
anchor *mapping* where a boundary object is required (`empirical_anchor_untrusted`), and
a test-only boundary that targets the original identity is refused at construction.

### F03 — bounded empirical verification eligibility

`ai/diagnostic_scope.evaluate_empirical_verification_eligibility` is a sibling of
`validate_diagnostic_scope`, not a bypass:

* `RATIFIED_DIAGNOSTIC_INFERENCE_SCOPES` is not read, written or relaxed;
* `DIAGNOSTIC_ALLOWED_OPERATIONS` is unchanged, and a test asserts the empirical
  operation is **not** in it (and is not in `CLINICAL_AND_SERVING_OPERATIONS`);
* `clinical_use_authorized`, `serving_eligible`, `a3_authorized` and
  `inference_scope_activated` are **constants of the result type**, not fields;
* the route delegates signature/binding/lane decisions to the empirical candidate, so
  there is exactly one implementation;
* synthetic and historical admission behaviour is untouched, and the historical lane
  still refuses first in the worker.

### F04 — the executable mechanism

`empirical_runner.run_empirical_verification` performs: custodian authorization →
durable reservation → **the accepted worker** (`a2_seam_worker.run_worker`, entering
through the empirical gate) → single deserialization of the authenticated bytes →
accepted scientific battery → **measured** cleanup → bounded intermediate record →
independent review over the completed record → independent verification. There is no
second staging tree, no second inference path and no second evidence format: the
empirical lane and the synthetic lane share one execution path and one token type.

---

## 4. Executed technical verification (V11 re-run)

**Harness:** `CARDIOASSIST_A2_ENGINEERING_HARNESS=1 <runtime> -m term1_ai_worker.empirical_technical_harness --report PATH`
→ **46/46 controls pass, exit 0**, `OFF_PIN_TECHNICAL_ONLY`, `claim=TECHNICAL_ONLY_FABRICATED`.
The 45 V10 controls are retained and the F05 phase-separation control is added
(`technical_record_refused_by_genuine_review_phase`). `cleanup_verified=false` with
`processes_left`/`buffers_released` unobserved is preserved: the harness still refuses
to claim a native containment observation on a host that cannot make one.

**Tests:** `tests/experiments/test_term1_a2_empirical_native_integration.py` — 43 new
tests, all passing. Full `tests/experiments/` run: **1932 passed, 20 skipped**, with
8 failures and 10 collection errors that reproduce **identically at the base commit
with the V11 changes stashed** (off-pin numpy/scipy on the host and a missing `alembic`
package) — not caused by this work.

### 4.0 Two defects the V11 tests found in the V11 code

Recorded because they are the reason the tests exist, and because both would have
produced a confident, wrong PASS on the owner's machine:

1. **The anchor commitment could never match.** The loader hashed the store as it reads
   it (base64 text); the worker hashed the keys as it receives them (raw bytes). An
   honest commitment would have been refused as a forgery on first real use. Fixed by
   one canonical form (`canonical_store` / `_normalise_key`) used by both sides.
2. **A relaxed fact preference.** `native_observations_from_session` read the job
   process count and kill-on-close flag from the containment result only, so a session
   block that said `1` while containment said `0` was silently ignored. Now one fact
   observed in two places must **agree**; a disagreement refuses
   `native_observation_conflict`, and silence from *both* sources refuses too.



Command:

```
CARDIOASSIST_A2_ENGINEERING_HARNESS=1 \
  python -m term1_ai_worker.empirical_technical_harness --report <path>
```

Result: **`45/45` controls passed, exit `0`**, claim `TECHNICAL_ONLY_FABRICATED`,
host `linux`, custody `SIMULATED_CAPTURE_BYTES`, qualification `OFF_PIN_TECHNICAL_ONLY`.

### 4.1 The positive run actually executed

| Observation | Value |
| --- | --- |
| lane | `contemporary_empirical` |
| artifact origin / provenance | `HISTORICAL_ORIGIN` (not relabelled) |
| deserializations | `1` |
| loader invocations | `1` |
| fixtures | `4` total / `2` verified / `2` abstained |
| SHAP coalitions | `32` |
| max abs discrepancy | `1.1102230246251565e-16` (tolerance `1e-9`) |
| additivity / calibration / SHAP-sum | all passed |
| LIME | `CERTIFIED` |
| repeatability | passed |
| serving eligibility | `RESEARCH_ONLY`, clinical `False` |
| reservation | reserved, high-water `1`, keyed receipt id present |
| review verified independently | `True` |
| independent verification checks | `16/16` |
| evidence domain | `term1.a2.fabricated-test-evidence/v1` (**not** the genuine domain) |
| cleanup | `files_written 0`, `persistent_files_remaining 0`, `exit 0` |

### 4.2 Cleanup, stated honestly

`cleanup_verified` is **`False`** on this host, and the reason is reported rather than
hidden: the only unmet observation is `processes_left`. A Windows Job Object is a
native containment primitive; off Windows there is no job to observe, so the value is
`None` — which fails the check instead of defaulting to a comfortable zero. What was
measured here: the disposable scratch root existed and was removed, files written during
the run, persistent remainder, buffer release, and the worker's exit status. What is
**structural**, not measured: `database_opened` (this path imports no database module).
What is **unavailable**: the native Job-Object observation.

### 4.3 Negative controls (20)

Policy tampering (`empirical_policy_malformed`); policy signature covering the reference
fields (`empirical_policy_unauthenticated`); foreign policy anchor
(`empirical_anchor_untrusted`); test boundary targeting the original artifact
(`genuine_authority_not_provisioned`); invalid authorization signature
(`empirical_signature_invalid`); wrong route (`empirical_lane_mismatch`); wrong lane
(`empirical_lane_not_authorized`); expiry (`empirical_policy_expired`); sibling digest
substitution (`empirical_authorization_binding_mismatch`); registry signed by the wrong
role (`empirical_registry_untrusted`); registry naming a foreign artifact
(`empirical_artifact_not_the_authorized_one`); registry naming a non-empirical lane
(`empirical_lane_not_authorized`); spec-carried unsigned registry
(`empirical_registry_untrusted`); replay (`empirical_authorization_already_consumed`);
revocation (`empirical_authorization_revoked`); missing review (`review_record_missing`);
off-pin runtime declared by the route; off-pin/unmeasured run refused by the accepted
evidence layer; genuine issuance closed for a fabricated run
(`genuine_authority_not_provisioned`); fabricated authority object refused.

### 4.4 Isolation controls (5)

The production entry refuses the **actual original identity** with
`genuine_authority_not_provisioned` without touching the owner's bundle; genuine
evidence issuance refuses; the owner-local runtime path is verified absent on this host;
the intermediate record produced by a fabricated run is **refused** by the genuine
`term1.a2.empirical-evidence/v1` parser (`empirical_evidence_malformed`); and the run's
evidence domain is the fabricated one with `technical_only: True`.

---

## 5. Test results

| Suite | Result |
| --- | --- |
| `test_term1_a2_empirical_native_integration.py` (new, V11: F01–F06) | **43 passed** |
| `test_term1_a2_empirical_implementation.py` (V10; 3 tests updated for V11 phase separation and the commitment requirement) | **41 passed** |
| `test_term1_a2_empirical_candidate.py` (V9, updated to the implemented API) | **12 passed** |
| full `tests/experiments/` (excl. the `alembic`-dependent module) | **1932 passed, 20 skipped, 8 failed, 10 errors — all pre-existing at base** |
| `test_term1_a2_seam_single_path.py`, `test_term1_a2_seam_connected.py`, `test_term1_a2_native_runner_interface.py`, `test_term1_conditional_historical.py` | **287 passed** |
| `test_term1_windows_protected_staging.py`, `test_term1_empirical_compatibility.py`, `test_term1_a2_admission_candidate.py` | **195 passed, 5 skipped** |
| `test_ai_diagnostic_scope.py`, `test_ai_diagnostic_inference.py`, `test_ai_diagnostic_activation_feasibility.py`, `test_ai_cli.py` | **200 passed** |
| `test_research_facade.py`, `test_research_routes.py`, `test_cleveland_d047_fidelity.py`, `test_uci412_demo.py`, `test_term1_admission_checkpoint.py` | **300 passed, 1 failed (pre-existing)** |

The one failure is `test_full_pipeline_on_simulated_synthetic_bundle_only`. It fails
**identically at base `8897855`** with `ai/diagnostic_scope.py` reverted
(`Refusal('producer_version_mismatch')`): the host runs numpy `2.4.6` / scipy `1.17.1`
against the pinned `1.26.4` / `1.15.3`. It is an off-pin host condition, not a V10
regression. Migrating `ai.panels` into the worker's packaged import surface is
deliberately **out of scope** — the owner-approved direction forbids both unrelated
redesign and any movement of scientific code into the worker.

---

## 6. Remaining native-only controls (unrun, unchanged)

`N1`–`N14` remain unrun. Specifically absent:

* a **direct** Job-Object kill-on-close observation (V8 reported it folded into
  `job_bound`; V10 does not infer it from a folded field, and `cleanup_verified` stays
  `False` rather than assuming it);
* native NTFS custody, restricted worker token, protected byte staging and measured
  cleanup on the pinned interpreter;
* the acceptance-marker lifecycle under a native custodian;
* revocation and replay control under real Windows controls;
* the reference-evidence disposition determined by the owner.

---

## 7. Exact operational blockers (closed, by design)

> **V11 note.** F01–F06 were engineering gaps and are closed in code above. What
> remains below is the operational set — and the runbook in §8/§8A is now the only
> route to it. Note that the loader **refuses off Windows by construction**
> (`operational_authority_requires_native_host`), so genuine authority cannot be
> established in Arena even accidentally.


1. **No genuine execution-authorization key.** `OPERATIONAL_BOUNDARY is None`;
   `provision_genuine_authority` refuses.
2. **No genuine evidence-issuance key.**
3. **No genuine review anchor, named reviewer or review procedure.** The review role is
   required to be independent and is verified cryptographically, but no real identity
   exists here and none may be invented.
4. **No owner producer HMAC key** — the original bundle's producer key is owner-local.
5. **No ratified empirical policy document**; `RATIFIED_POLICY == {}`.
6. **No signed eligibility registry entry** for the original artifact.
7. **Reference disposition undetermined** by the owner (`NOT_AVAILABLE` vs
   `AUTHENTICATED_MATCH`).
16. **No native Windows session executed** for this route.

Every one of these is an **owner-local provisioning step**, not missing engineering.

---

## 8. Consolidated owner-local operator runbook

Perform these on the owner's Windows machine, offline, against the existing qualified
runtime `E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe`. **Do not** send
passwords, private keys or signing secrets through any chat channel; all key material
stays on the owner's machine.

### Phase 0 — preparation (no key material yet)

1. Confirm the runtime is unmodified and still matches the V4 manifest (7163 files).
2. Confirm you are on a clean checkout of the reviewed commit and record `HEAD` and
   `git write-tree`.
3. Confirm the artifact directory, its manifest digest and its six sibling digests are
   the ones recorded in §"Original artifact identity" below.

### Phase 1 — offline authority provisioning (four separate roles, four algorithms)

> **Corrected in V11 (F06).** V10 said "generate four Ed25519 key pairs". That was
> wrong twice over. There are four **trust roles**, but they are not four identical
> keys, and one of them is not a key you generate at all.

4. Establish the four role keys. Roles are separate because a shared key couples two
   failure domains; the **algorithms differ**, and each is chosen for what the role has
   to do:

   | Role | Material | Algorithm | Why that algorithm | Action |
   |---|---|---|---|---|
   | **Producer** | bundle-producer authentication key | HMAC-SHA256 | the accepted producer already signs the bundle manifest with it; it is an authentication key, not an identity key | **already exists — do NOT regenerate, do NOT replace** |
   | **Execution authorization** | private/public | Ed25519 | signs a small, offline, single-use authorization record; needs a deterministic, compact signature | generate offline, key in owner custody |
   | **Evidence issuance** | private/public | Ed25519 | signs the final envelope; separate from the execution role so an execution compromise cannot issue | generate offline, key in **issuance** custody (not the owner's login session) |
   | **Independent review** | private/public | Ed25519 | signs the review record over a completed run; must be custodied by the **reviewer**, on a different machine | generated by the reviewer, never by the owner |

   The route refuses if any two roles share key material (`role_digests()`), and the
   producer key is deliberately **not** one of the three Ed25519 keys: it is the
   already-existing HMAC key and it never changes. Nothing in this phase requires you
   to invent a fourth key to match a slogan.

5. Register the three **public** halves (execution authorization, evidence issuance,
   review) in the protected owner-local **anchor store**
   (`operational_anchor_store.json`) under the operational authority root. The private
   halves never leave their custody locations. The three public keys are the *material*;
   they are not, by themselves, authority (step 6).

6. **Establish the independent anchor commitment** — this is the step V10 lacked.
   Compute `sha256(canonical(anchor_store))` and write it, together with the exact
   target artifact identity, the owner identity and the reviewer identity, into a
   **separate** protected file `operational_anchor_commitment.json` with
   `domain = "OPERATIONAL"`. The commitment is the independent statement; the keys are
   not. From this point the loader verifies both files against each other, and a store
   that does not hash to the commitment is refused whatever its keys look like.

7. **Load and verify** with `empirical_authority.load_operational_authority(root=...)`.
   That call performs, in order: native access-policy verification of both files (only
   the custodian SID may hold access), the operational-domain check, the commitment
   digest comparison, the exact target-identity comparison, owner/reviewer separation
   and the three-role key-separation check. **It returns the verified authority.**
   There is no flag to set and no module global to assign: the production entry asks
   `operational_boundary()` and refuses until a loader-verified boundary exists. If you
   find yourself editing source or assigning `OPERATIONAL_BOUNDARY`, stop — that is not
   provisioning, and it establishes nothing.

16. Install the boundary with `term1_ai_worker.operational_interface install`, or with
   `empirical_authority.install_operational_boundary(root=..., producer_hmac_key=...,
   state_dir=...)` (**OPR-01/F01**). Note the signature: it takes a **root path**, not an
   authority object, so a hand-built authority has nowhere to go; and it assigns no
   module global — the installed boundary lives in a private sealed ledger that
   `operational_boundary()` reads. The only value you pass from your own custody is the
   existing producer HMAC key; everything that decides *permission* comes from the
   verified store. There is **no `OPERATIONAL_BOUNDARY` to assign any more**.

15. Prepare the protected consumption-state directory and the revocation list, and give
   the reviewer their own independent procedure document. State the threat model as
   this tree states it: the commitment is **anti-substitution, not anti-compromise**,
   there is no remote freshness feed, and a full system restore can resurrect a
   consumed authorization.

### Phase 2 — policy and eligibility determination

16. Decide the reference disposition (D6). If a reference digest is available and
   authenticated, use `AUTHENTICATED_MATCH` with that digest; otherwise use
   `NOT_AVAILABLE` **with a null digest**. Do not fabricate a reference to satisfy a
   schema.
15. Write the policy document with explicit UTC `not_before_utc` / `expires_at_utc` no
   more than 24 hours apart, `owner_id != reviewer_id`, the review anchor digest in
   `review_anchor_sha256`, and `deployment_id` of the session. Sign it with the
   **review** role key.
16. Have the independent reviewer sign the eligibility registry entry for exactly this
    artifact identity, bundle name, manifest digest, source digest, panel contract
    digest, policy digest and code/deployment identity. Sign it with the **review**
    role key.

### Phase 3 — pre-execution authorization

15. Sign the execution authorization with the **execution-authorization** key. It must
    carry: artifact identity, marker digest, all six sibling digests, commit, tree,
    deployment, owner and reviewer identities, high-water sequence, policy digest,
    empirical route and lane, and the required runtime pins.
16. Verify the signed grant against the boundary **before** reserving
    (`verify_execution_authorization`). A refusal here is the moment to stop.
15. Confirm the high-water sequence is greater than the recorded state, and that the
    authorization id is neither consumed, reserved nor revoked.

### Phase 4 — the single original-artifact verification

16. Run the custodian entry (`authorize_empirical_execution`) with the operational
    boundary, native custody labelled `NATIVE_HANDLE_PINNED`, and the measured runtime.
    It must return a ticket; anything else means stop.
15. Reserve durably **before** staging any byte. Staging, logging and the worker launch
    follow the accepted V8 protected-session procedure unchanged.
16. Execute on the pinned interpreter under the restricted worker token inside a real
    Job Object. Record the **direct** Job-Object kill-on-close observation as its own
    value — do not infer it from `job_bound`.
17. Let the worker run the accepted scientific battery. Do not substitute fixtures,
    parameters or tolerances.

### Phase 5 — independent review and evidence

18. Measure cleanup from the session (`measure_cleanup_from_session`) and require
    `cleanup_verified` before proceeding. If the native observation is missing, the
    answer is "not verified", not "assume clean".
19. Build the bounded intermediate record. Note the signing order: the reviewer signs
    the **digest of the intermediate record**; the envelope is built **after** the
    review, over the reviewed record. Nothing signed earlier contains anything signed
    later, so there is no circular dependency.
20. The independent reviewer reviews the **completed observations** and signs the review
    record. No reviewer signature may exist before the results it attests.
21. Build the evidence envelope with the **evidence-issuance** key, and verify it with
    the accepted parser against all eight `expected_*` values.
22. Re-check revocation immediately before issuance.

### Phase 6 — stop and recovery conditions

Stop the whole attempt — and leave the authorization spent — if **any** of the
following occurs:

* a signature, anchor or binding check fails at any stage;
* the runtime is off-pin, or custody is not native;
* `cleanup_verified` is not `True`;
* more than one deserialization is observed;
* any refusal code appears where a PASS was expected.

Recovery: a failed attempt **burns** its reservation; issue a **new** authorization with
a **higher** high-water sequence. Never re-use, re-sign or "restore" a spent
authorization, and remember `NOT_PROOF_AGAINST_FULL_SYSTEM_RESTORE` — a restored
snapshot can resurrect a consumed id, which is a known limitation, not a permitted
recovery path. A revocation is local: it is unknown to this host until it is written
locally.

### Phase 7 — what may then be claimed

Only a compatibility statement for **this exact artifact, this exact runtime, this exact
session**. Not clinical validity, not serving eligibility, not reproducibility, not
historical producer versions, not historical admission — all of which remain
`NOT_ASSESSED` / `UNPROVEN` / `CLOSED`.

---

## 8A. N1–N14 — ONE executable campaign (V12/F06)

### 8A.1 The command

```
py -3.12 -m term1_ai_worker.empirical_campaign --report campaign.json
```

One command, one scratch root, one report. It runs on the **owner's host** without
provisioning anything and without touching the original artifact: the campaign builds a
fabricated route over the accepted synthetic bundle, a **test-only** trust boundary, and
the real staged worker subprocess. Exit code `0` means "no control failed"; a failure is
only ever *something that should have refused and did not*.

The V11 packet had this section wrong: it listed N1–N14 as a set of operator steps in
PowerShell, which is not what V9 defined and is not executable as a campaign. The
identities and meanings below are the **V9** ones, restored.

### 8A.2 The V9 identities and meanings (restored, authoritative)

| # | Control | Meaning | V12 class on this host |
| --- | --- | --- | --- |
| **N1** | anchor-manifest tampering | a manifest whose content was changed is refused by the SHA-256 the spec names, not by its own consistency | `EXECUTED_REFUSAL` → `anchor_manifest_digest_mismatch` |
| **N2** | sibling-set substitution | one substituted sibling digest cannot enter the record | `EXECUTED_REFUSAL` → `issuance_sibling_set_wrong` |
| **N3** | direct Job-Object kill-on-close | the kernel observation itself, on the owner's host | `REQUIRES_NATIVE_WINDOWS` — **NOT CLAIMED** |
| **N4** | quarantine refusal | a capture carrying the quarantine sentinel is refused before inventory | `EXECUTED_REFUSAL` → `empirical_malformed` |
| **N5** | second deserialization refusal | a report whose trace records two deserializations cannot issue | `EXECUTED_REFUSAL` → `issuance_controls_incomplete` |
| **N6** | unexpected warning refusal | a warning inside the strict scope is an error | `EXECUTED_REFUSAL` → `UserWarning` |
| **N7** | authorization replay | the same authorization cannot be reserved twice | `EXECUTED_REFUSAL` → `empirical_authorization_already_consumed` |
| **N8** | revocation between reservation and issuance | a revoked authorization fails the issue-time re-check | `EXECUTED_REFUSAL` → `empirical_authorization_revoked` |
| **N9** | high-water regression | the durable counter cannot go backwards | `EXECUTED_REFUSAL` → `empirical_high_water_regressed` |
| **N10** | fabricated evidence refused for genuine use | a test-domain envelope relabelled as genuine is refused | `EXECUTED_REFUSAL` → `issuance_binding_mismatch` |
| **N11** | off-pin runtime refusal | an off-pin measurement is never qualified as a pinned run | `EXECUTED_REFUSAL` → `off_pin_run_never_qualified_as_pinned` |
| **N12** | simulated custody refused as native | simulated custody cannot satisfy the native controls | `EXECUTED_REFUSAL` → `simulated_custody_insufficient` |
| **N13** | surviving process / incomplete cleanup | any incomplete cleanup clause blocks issuance | `EXECUTED_REFUSAL` → `issuance_cleanup_incomplete` |
| **N14** | structural claim refused as measured evidence | the no-database claim stays `STRUCTURAL`, never `measured` | `EXECUTED_REFUSAL` → `structural_claim_as_measurement` |

**A refusal is a success.** Thirteen controls end in their expected refusal; N3 is
recorded as not claimed rather than passed; none of them stops the campaign.

### 8A.3 Result on the Arena host (V12, actual execution)

```
controls=14  passed=13  failed=0  not_claimed=1
classifications: EXECUTED_REFUSAL=13  REQUIRES_NATIVE_WINDOWS=1
connected: subprocess rc=0, report 4466 bytes,
           staged program candidate_source/a2_test_only_entry.py,
           flags [-I, -P, -B], cwd outside the repository,
           cleanup_verified=true, custody=SIMULATED_CAPTURE_BYTES (not native)
```

`failed=0` is the only claim made. `N3` was **not** observed: the Job Object is a Windows
kernel facility and no fabricated route on this host can produce that observation.

### 8A.4 Operational-only prerequisites — named, never claimed

| # | Prerequisite | State |
| --- | --- | --- |
| **O1** | genuine Ed25519 execution-authorization key | does not exist in this tree and may not be created here |
| **O2** | evidence-issuance key and an independent review anchor | operational provisioning, `NOT_AUTHORIZED` |
| **O3** | the owner's real producer HMAC key | exists in the accepted bundle; **not** read, copied or regenerated |
| **O4** | native Windows Job Object + restricted logon observations (N3) | requires the owner's Windows host and the qualified runtime |
| **O5** | the single original-artifact execution | `REAL_A2=NOT_RUN`; the artifact was never accessed |
| **O6** | genuine evidence issuance and audit | `GENUINE_EVIDENCE_ISSUANCE=NOT_AUTHORIZED` |

### 8A.5 The native procedure that remains unexecuted

The owner-local native verification — key establishment, the anchor store with an
independent commitment, the boundary, the signing chain, the protected staging run and
the separate review — is **described in §8** and remains an **unexecuted procedure**. Two
things changed in V12 and are worth stating precisely:

* `verify_protected_storage` now uses **only APIs that exist** (`verify_ntfs_volume_and_ancestors`,
  `open_pinned_readonly_handle`, `inspect_handle_security_descriptor`,
  `evaluate_stage_handle_dacl_policy`, `close_win32_handle`). The V11 version called
  `evaluate_file_access_policy`, which **does not exist in this tree**, so on Windows it
  could only ever have returned `single_file_evaluator_unavailable`.
* Off Windows the loader still **refuses** (`operational_authority_requires_native_host`,
  detail `acl_unverifiable`). No Windows execution of the new loader has occurred. Its
  decision logic is exercised in `test_term1_a2_empirical_storage_policy.py` against a
  **simulated** native surface, and those tests are labelled as simulations.

**Host/admin limitations, declared rather than hidden:** the store policy is
anti-substitution, not anti-compromise. An administrator can rewrite both the store and
the commitment; a SYSTEM-level actor is outside the model entirely. The store's DACL is
required to be protected, to permit only the owner, `LocalSystem` and
`BUILTIN\Administrators`, and to grant the owner read without write. The worker account
is represented by the sentinel `S-1-0-0`, a SID that cannot appear in a real DACL, so a
legitimate administrative ACE cannot be mistaken for a worker ACE.

**Prohibitions that this procedure does not relax:** do not edit source to enable
authority; do not assign `OPERATIONAL_BOUNDARY`; do not set an environment variable to
mean "operational"; do not regenerate the producer key; do not run the reviewer's step
on the owner's machine.

---

## 9. Original artifact identity (preserved verbatim)

| Field | Value |
| --- | --- |
| bundle | `cai_real_cleveland_d047_20261027T070610Z_deffa577` |
| manifest sha256 | `089f931be27be67606b9d2622beea54208976f1743a70909029619f50a6e5d4a` |
| source sha256 | `a74b7efa387bc9d108d7d0115d831fe9b414b29ae7124f331b622b4efa0427c8` |
| panel contract sha256 | `c18ad4cd2cf08f6fefb2e340573760da7000bc1d8eb4ad38783b873c018e57b8` |
| model | `cai_real_da-a2_da_a2_resting_v1` / `0.2.0` |
| panel | `da_a2_resting_v1` / `1.0.0` |
| protocol | `CAI-D047-CLEVELAND-EXPLORATORY-V1` |
| profile | `CLEVELAND_D047_FROZEN_V1` |
| features | `age, sex, cp, trestbps, restecg` |

---

## 10. Frozen state at the end of V11

```
HISTORICAL_ADMISSION=CLOSED
HISTORICAL_PROVENANCE=UNRESOLVED
MARKER_PROVENANCE=UNRESOLVED
HISTORICAL_PRODUCER_VERSIONS=UNPROVEN
HISTORICAL_REPRODUCIBILITY=UNPROVEN
LEGACY_EVIDENCE_ISSUANCE=CLOSED
REAL_A2=NOT_RUN
GENUINE_AUTHORITY_PROVISIONING=NOT_AUTHORIZED
GENUINE_EVIDENCE_ISSUANCE=NOT_AUTHORIZED
A3=NOT_AUTHORIZED
B=NOT_AUTHORIZED
CLINICAL_USE_AUTHORIZED=False
SERVING_ELIGIBILITY=RESEARCH_ONLY
MERGE=HOLD
```

`REAL_A2=NOT_RUN`: the owner's artifact was not accessed, staged, deserialized or
verified. Every execution in this packet is fabricated and labelled
`TECHNICAL_ONLY_FABRICATED` / `OFF_PIN_TECHNICAL_ONLY`.

**V12 additions to this block, unchanged in force:**
`V12_CONNECTED_EXECUTION=COMPLETED_PORTABLE` (real subprocess, simulated custody),
`V12_NATIVE_OBSERVATION=ABSENT`, `V12_OPERATIONAL_PROVISIONING=NOT_AUTHORIZED`.

## 11. V11 status, stated in four separate claims

These are four different statements and Central should read them separately. Only the
first two are claims about this work; the last two are pending, and no amount of
engineering here changes them.

| Claim | Status | Basis |
| --- | --- | --- |
| **Engineering complete (F01–F06)** | **YES** | Every finding is closed by code with a named refusal and a test: accepted-session execution, v2 transport, commitment-based operational trust, real native observations, split issuance phases, one executable campaign. |
| **Connected portable execution** | **YES — and it actually ran** | A real `python -I -P -B` subprocess, cwd outside the repository, executing the staged test-only entry over the exact packaged source; 4,466 report bytes consumed by the production transport consumer; continuity, cleanup, intermediate record, separate review and test-domain envelope all verified. Custody is `SIMULATED_CAPTURE_BYTES`. |
| **F04 fabricated issuance domain** | **YES** | The complete final schema, signing and independent verification, 11/11 bindings compared, in a domain structurally unable to issue genuine evidence. |
| **F03 operational store policy** | **CODE COMPLETE, NATIVE EXECUTION ABSENT** | Real APIs only; off-Windows refusal executed; decision logic exercised against a **simulated** native surface; no Windows run has occurred. |
| **N1–N14 campaign** | **13 executed, 1 not claimable, 0 failed** | One command (§8A.1); 13 expected refusals observed; N3 is a Windows kernel observation and is recorded as `REQUIRES_NATIVE_WINDOWS`, not as a pass. |
| **Native verification** | **PENDING** | N3 and the protected-staging run have not happened. No Windows native observation exists for this route. `REAL_A2=NOT_RUN`. |
| **Operational authorization** | **PENDING** | No operational key material exists; `OPERATIONAL_BOUNDARY` is `None`; the anchor loader refuses off Windows. |

**No recommendation to provision.** Provisioning should not begin while a deterministic
engineering gap is open. As of this packet none is known to me — which is the statement
Central should test, not accept. What remains is: (a) the native-only observations
(N3 and the protected staging run), and (b) the owner's authorized provisioning, in that
order.
