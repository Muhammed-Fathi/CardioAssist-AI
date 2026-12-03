# Term-1 A2 — V10 Empirical Route Implementation and Owner-Local Runbook

**Date:** 2026-12-02
**Branch:** `arena/b7a7d9ec-cardioassist-ai`
**Base:** `8897855ac7b8d5b27053498b6d2bb948f3c93d43` (V9, tree `60fa27eb…`)
**Supersedes the preparation-only status of:** `TERM1_A2_EMPIRICAL_CANDIDATE_READINESS_20261203.md`

This packet reports an **executable implementation** and its **executed technical
verification**. It does not report a genuine run, a native Windows observation, a
provisioned authority, or issued genuine evidence. Those remain absent, and the
sections below say exactly where they stop and why.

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

## 3. F01–F04 closure evidence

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

## 4. Executed technical verification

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
| `test_term1_a2_empirical_implementation.py` (new, V10) | **40 passed** |
| `test_term1_a2_empirical_candidate.py` (V9, updated to the implemented API) | **12 passed** |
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
8. **No native Windows session executed** for this route.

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

### Phase 1 — offline authority provisioning (four separate roles)

4. Generate **four independent** Ed25519 key pairs, in four separately protected
   locations, with four separate custody arrangements:
   * producer HMAC key (the bundle producer's, already existing — do **not** regenerate);
   * execution-authorization key;
   * evidence-issuance key;
   * independent-review key.
   The route refuses if any two share material, so generate them separately on purpose.
5. Register the three **public** halves (execution authorization, evidence issuance,
   review) in the protected owner-local public-anchor store. The private halves never
   leave their custody locations.
6. Provision the operational boundary with real material
   (`empirical_candidate.provision_boundary(..., test_only=False)`), and only then set
   `OPERATIONAL_BOUNDARY`. This is the single act that makes the production entry
   reachable, and it must be done by the owner, offline, after review.
7. Prepare the protected consumption-state directory and the revocation list, and give
   the reviewer their own independent procedure document.

### Phase 2 — policy and eligibility determination

8. Decide the reference disposition (D6). If a reference digest is available and
   authenticated, use `AUTHENTICATED_MATCH` with that digest; otherwise use
   `NOT_AVAILABLE` **with a null digest**. Do not fabricate a reference to satisfy a
   schema.
9. Write the policy document with explicit UTC `not_before_utc` / `expires_at_utc` no
   more than 24 hours apart, `owner_id != reviewer_id`, the review anchor digest in
   `review_anchor_sha256`, and `deployment_id` of the session. Sign it with the
   **review** role key.
10. Have the independent reviewer sign the eligibility registry entry for exactly this
    artifact identity, bundle name, manifest digest, source digest, panel contract
    digest, policy digest and code/deployment identity. Sign it with the **review**
    role key.

### Phase 3 — pre-execution authorization

11. Sign the execution authorization with the **execution-authorization** key. It must
    carry: artifact identity, marker digest, all six sibling digests, commit, tree,
    deployment, owner and reviewer identities, high-water sequence, policy digest,
    empirical route and lane, and the required runtime pins.
12. Verify the signed grant against the boundary **before** reserving
    (`verify_execution_authorization`). A refusal here is the moment to stop.
13. Confirm the high-water sequence is greater than the recorded state, and that the
    authorization id is neither consumed, reserved nor revoked.

### Phase 4 — the single original-artifact verification

14. Run the custodian entry (`authorize_empirical_execution`) with the operational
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

## 10. Frozen state at the end of V10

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
