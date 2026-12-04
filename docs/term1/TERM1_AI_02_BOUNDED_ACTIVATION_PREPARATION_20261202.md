# TERM1-AI-02 — Bounded Scientific Activation Preparation

- **Directive:** Central Engineering — *TERM1-AI-02: Bounded Scientific Activation Preparation*.
- **Checkpoint:** `TERM1_AI_02`. **Status:** `PREPARED_FOR_CENTRAL_REVIEW` — a preparation
  package only. It authorizes nothing, executes nothing, and changes no code.
- **Lane:** Arena 1 (`arena/7f525839-cardioassist-ai`). The software-team shell delivery
  proceeds independently in Arena 2; this package neither waits for nor blocks it.

## 0. Identities (verified at recovery, this session)

| Item | Value | Role |
|---|---|---|
| This branch | `arena/7f525839-cardioassist-ai` | Arena 1 engineering lane |
| Required / actual HEAD | `981fbf987a73c95fc13a1dae23d6d1c045dfbd1b` | recovery after environment reset: `git reset --hard origin/arena/7f525839-cardioassist-ai`; tree `f41c1fb0b7f7d91cce0b6a4772fae19233c5ffa1`; working tree clean |
| Arena 2 (read-only) | `arena/4cda2423-cardioassist-ai` @ `1e5ada7e1f120d38012c3315c570d804ec80b683` | unified integration candidate; **has already merged this branch** (`26f198b`, parents `18e4762`+`981fbf9`); adds the C3 doctor workflow, the operative `20261202_10` revision, the integrated verifier and the Windows script |
| Arena 3 (read-only) | `arena/b7a7d9ec-cardioassist-ai` @ `2333ac61132036ede511d56a4425723af96526bf` | OPR-01 empirical-execution engineering; **built directly on Arena 2's tip** (`git merge-base` = `1e5ada7e`; A2 is an ancestor of A3); preserves Arena 1 `981fbf9`, Arena 2 `1e5ada7e` and Main `c6a6bdee` |

Lineage fact that shapes everything below: on the **unified branch** (Arena 2) the migration
graph head is the operative C3 revision `20261202_10`; on **this branch** the head remains
`20261201_09` and `20261202_10`/`20261202_11` are both outside `versions/`. The prepared A3
delta `20261202_11` keeps one reviewed identity everywhere; only its parent-comment prose was
reconciled by Arena 2 (no DDL line changed).

**Governance (frozen, unchanged by this package):** `A2=NOT_RUN` · `A3=NOT_AUTHORIZED` ·
`B=NOT_AUTHORIZED` · `HISTORICAL_ADMISSION=CLOSED` · `HISTORICAL_PRODUCER_VERSIONS=UNPROVEN` ·
`ORIGINAL_MODEL_EXECUTION=NOT_RUN` · `LIVE_ACTIVATION=NOT_AUTHORIZED` · `GENUINE_EVIDENCE_ISSUANCE=NOT_AUTHORIZED`
(Arena 3 OPR-01-R6 verdict) · `MERGE=HOLD` · the operative unconditional publication barrier
`tr_result_insert_forbidden` is unchanged. Nothing here claims the original A2 acceptance
occurred; under every existing contract it has not.

---

## 1. Frozen scientific scope (restated, with code anchors)

One exact original Cleveland D-047 trained artifact. Reuse; no retraining, refitting,
recalibration, replacement dataset or synthetic-trained fallback anywhere.

| Item | Value | Pinned at (code) |
|---|---|---|
| Bundle | `cai_real_cleveland_d047_20261027T070610Z_deffa577` | `backend/app/term1_c2/proposed_response.py` `IDENTITY['bundle_dir_name']` |
| Model | `cai_real_da-a2_da_a2_resting_v1` v`0.2.0` | same `IDENTITY`; `term1_ai_worker/independent_checks.py:44` |
| Protocol / profile | `CAI-D047-CLEVELAND-EXPLORATORY-V1` / `CLEVELAND_D047_FROZEN_V1` | `IDENTITY` |
| Manifest / source digests | `089f931b…5d4a` / `a74b7efa…7c8` | `IDENTITY` (exact 64-hex) |
| Panel | `da_a2_resting_v1`, ordered inputs `age, sex, cp, trestbps, restecg` | `FIELDS` + panel contract digest `panel_contract_sha256` in the 37-key inventory |
| Preserved | original fitted preprocessing, original trained model, original calibration, existing same-model SHAP and LIME implementations, exact feature order/units/admissibility, research-only limitations | `RENAMED`/`LIMITATIONS` constants; validator pins `fit_scope='FULL_DEVELOPMENT_OOF_FINAL'`, `input_link='exact_raw_log_odds'`, `method='linear_shap_interventional'`, `model_family='l2_logistic_regression'` |

The seven `LIMITATIONS` strings are exact-equality enforced by the wire validator — they are
part of the scientific contract, not prose (see §4).

---

## 2. Reuse inventory — the exact remaining A3 activation requirements

### 2.1 Components that are REUSED, not rebuilt (all inspected at `981fbf9`)

| Component | File | Role in activation | State |
|---|---|---|---|
| Lease/fence/generation lifecycle | `backend/app/term1/inference_lifecycle.py` (386 ln) | `begin_attempt`, fenced terminal writes, `recover_expired`; **deliberately contains no success-publication path** (A3 gate) | accepted, unchanged |
| Inference completion lifecycle | `backend/app/term1/actual_integration.py` | `complete_success`: integrity gates → 37-key inventory → atomic result→assessment→attempt ordering → `PENDING_REVIEW`/`NOT_REVIEWED`/0 landing → audit → precommit re-samples; identity-only C3-compatible receipt; `reconcile_completion` read-only uncertain-outcome classification | landed at `981fbf9`; merged into Arena 2 verbatim (docstring-only reconciliation; "A1 owns it" per Arena 2 §3 of its return) |
| Atomic completion mechanism + grant guard | `backend/migrations/candidates/20261202_11_a3_actual_integration_candidate.py` | `a3_publication_grant` singleton table + conditional `tr_result_insert_guard` (fully-pinned ACTIVE activation AND exactly-bound GRANTED grant); downgrade restores the byte-exact barrier and drops the grant table | prepared; OUTSIDE the graph; unauthorized; parent `20261202_10` is operative on the unified branch |
| Protected loading seam + A2 classifier | `term1_ai_worker/protected_loading_seam.py` | TEST_ONLY five-leg composition evidence; `evaluate_a2_preparation` VERIFY-ONLY readiness classifier (never issues/manufactures evidence; constants `UNPROVEN/CLOSED/CLOSED/NOT_RUN` in every verdict) | landed; 22 tests green |
| A1.5 end-to-end candidate | `term1_ai_worker/integration_candidate.py` (629 ln) | TEST-SIDE positive path on disposable synthetic fabric; worker/validator/completion wiring reference | landed; 18 tests green |
| Scientific wire + validator | `term1_ai_worker/scientific_wire.py` → `backend/app/term1_c2/proposed_response.py` `_validate` | worker result → wire document → exact 37-key stored mapping (`RESULT_STORED_KEYS`, `constants.py:378`) | accepted; mapping verified (§4.2) |
| Historical refusal route | `term1_ai_worker/verify_local_bundle.py` | real-bundle deserialization refusal (historical admission CLOSED) | unchanged, retained |
| Operative barrier | `tr_result_insert_forbidden` (revision `20261128_07`) | unconditional `inference_result` insert refusal on the migrated app DB | unchanged |
| C3 review CAS + admission | Arena 2 `term1_c3_doctor_workflow/completion.py` | `admit_completion` accepts the `PENDING_REVIEW` receipt as its READY path; review CAS owns `review_state`/`review_version`/`current_review_id` | operative on the unified branch; `PENDING_REVIEW ≠ reviewed` |

### 2.2 The exact remaining A3 activation requirements

Numbered, minimal, each with its dependency. None of these is engineering-new work; every one
is a decision, an issuance act, or a drop-in of an already-prepared, already-reviewed artifact.

| # | Requirement | Depends on | Current status |
|---|---|---|---|
| R1 | Owner authorization for A3 (governance decision) | — | `NOT_AUTHORIZED` |
| R2 | Drop-in of delta `20261202_11` into `versions/` (parent `20261202_10` is operative on the unified branch; no renumbering needed there) | R1 | prepared, outside graph |
| R3 | Activation issuance: `a3_activation_state` singleton `DISABLED → ACTIVE` with the full pin set (canonical-uuid grant/deployment ids, 64-hex `grant_sha256`, 40-hex reviewed commit+tree, `revocation_epoch = REQUIRED_ACTIVATION_EPOCH = 1`) | R2 | row exists seeded `DISABLED` (A1 scaffold `20261201_09`) |
| R4 | Publication-grant issuance: singleton `GRANTED` row, `revoked_at NULL`, pins byte-equal to the activation pins, epoch match | R3 | table exists only after R2; no seed by design |
| R5 | Research admission of the original artifact for the educational route — the bounded contract of §3 (owner decision D-EDU-1) | — | **not ratified**; existing A2 contracts cannot accept it without genuine issuance (§3.2) |
| R6 | Original-model execution: ONE genuine protected native execution producing the real 37-key stored mapping + independently authenticated identity (bundle/manifest/source + six sibling digests) + measured runtime pins | R5 + owner native environment | `ORIGINAL_MODEL_EXECUTION=NOT_RUN`; Arena 3's compatible procedure exists (G0→G4 discipline of its V13-R5 plan; native qualification `PREPARED_NOT_RUN`) |
| R7 | Operational worker path replacing `disabled_stub` (which answers `503 real_ai_not_authorized`) — protected local custody, single-loader safe deserialization, reuse of `complete_success` unchanged | R5, R6 | seam is TEST_ONLY composition evidence; the operational equivalent is the owner-local native path |
| R8 | B decision for patient-visible display (separate; NOT a prerequisite of the doctor-side workflow) | — | `NOT_AUTHORIZED` |

Dependency shape: `R1→R2→R3→R4` is the persistence side (the barrier may only ever be replaced
by the grant-bound guard, never removed); `R5→R6→R7` is the scientific side. The two sides
meet at `complete_success`, which requires BOTH an active, grant-bound, epoch-1 activation
(R3/R4) AND a genuine stored mapping + authenticated identity (R6).

### 2.3 The dependency on original-model execution (explicit)

`complete_success` refuses `artifact_identity_not_bound` unless the caller supplies an
independently authenticated identity whose every field equals the stored mapping, and refuses
on any digest mismatch. Those values can only be genuine from an actual execution/verification
of the original artifact under local custody. Until R6 completes:

- the completion lifecycle is READY and verified — but only against fabricated development
  artifacts on disposable databases (mechanism evidence, never scientific evidence);
- no genuine result row, receipt or review can exist;
- the disabled worker's refusal (`real_ai_not_authorized`) remains the honest live state.

This is why `ORIGINAL_MODEL_EXECUTION=NOT_RUN` is a returned status, not an omission.

---

## 3. Bounded educational activation decision

### 3.1 The question

What is the minimum explicit owner-approved research admission and activation contract required
for this local synthetic-input prototype, given the directive's two binding constraints: do not
wait for production-grade multi-party evidence issuance, and do not claim the original A2
acceptance occurred?

### 3.2 Finding: the existing A2 evidence contracts CANNOT accept the bounded route

All three existing routes were inspected (this branch + both references):

1. **Producer-evidence route** (`contemporary_admission_candidate.py` +
   `conditional_historical.py` + accepted parser): requires genuine, independently verifiable
   producer evidence. Arena 3 OPR-01-R6 verdict: `GENUINE_EVIDENCE_ISSUANCE=NOT_AUTHORIZED`,
   `REAL_A2=NOT_RUN`. Unavailable. The seam classifier answers exactly this with
   `genuine_producer_evidence_unavailable`.
2. **Owner-ratified empirical-evidence route** (named `owner_ratified_empirical_evidence_route`
   in the seam constants; machinery built by Arena 3: `empirical_issuance/ledger/runner` +
   the nine-phase `operational_interface.py`): requires operational authority provisioning
   (G1), independent trust anchor (G2), artifact authorization (G3), genuine native execution
   (G4), evidence validation (G5) and independent review (G6) — the production-grade
   multi-party chain the directive says not to wait for. The classifier answers the
   unratified case with `empirical_route_requires_owner_ratification`.
3. **Historical route**: `HISTORICAL_ADMISSION=CLOSED`, provenance `UNRESOLVED`, producer
   versions `UNPROVEN`. Closed; not reopened here.

Therefore, per the directive, this package presents the precise minimal NEW educational
admission contract below plus the owner decisions it requires. It does not bypass any refusal:
every existing refusal stays exactly where it is until an owner decision changes the governed
state through the recorded decision path.

### 3.3 Mandatory safety requirements (non-negotiable in the bounded route)

| # | Requirement | Mechanism that already enforces it |
|---|---|---|
| S1 | Authentic original artifact | `IDENTITY` pins + six sibling digests recomputed from bytes; `artifact_identity_not_bound` gate in `complete_success`; `independent_checks.py` model pins |
| S2 | Trusted local custody + safe deserialization | owner-machine local execution; single-loader invocation discipline (as in the accepted V9 fabricated campaign); protected local staging (Arena 3 `windows_protected_staging`, native qualification prepared) |
| S3 | Exact runtime compatibility | measured runtime pins vs the artifact's runtime manifest (`runtime_pin_mismatch` refusal exists in the seam classifier and the accepted environment-integrity mechanism) |
| S4 | Authorized research-only inference | owner decision D-EDU-1 gates it; `RESEARCH_ONLY` / `clinical_use_authorized=false` are hard constants in the wire identity and the 37-key rows |
| S5 | Actual same-model computation | original preprocessing/model/calibration reused; no surrogate; SHAP/LIME are same-model implementations (`linear_shap_interventional`, certified-LIME gate) |
| S6 | Fail-closed on invalid artifacts / unsupported inputs | admissibility + `optional_panel_field_missing` abstention; `INFERENCE_ABSTAINED`/`INFERENCE_ERROR` refusal reasons; digest mismatches refuse; no mock fallback anywhere |
| S7 | RBAC + database integrity | existing triggers (42-trigger reviewed inventory), review CAS, audit chain, grant-bound guard semantics; barrier replaced only by R2's grant-bound guard, never removed |
| S8 | Explicit research-only result labeling | the seven exact `LIMITATIONS` strings + serving-eligibility columns are contract-enforced in every stored row and projection |

### 3.4 Advanced operational issuance requirements (deferred; NOT needed for the bounded route)

Recorded here so the separation is explicit and nothing is silently dropped:
multi-party role-owned key custody (OPR-01-R6 schema `/v3` store, `/v3` commitment, `/v2`
approval, `/v2` reference); genuine evidence issuance + ledger + ticket chain; the three-process
review contract; independent trust-anchor provisioning (G2); native Windows qualification
campaigns (F06 probe `PREPARED_NOT_RUN`); independent reviewer acceptance (G6). These remain
the production-grade path (Arena 3's G0→G6 plan) and are **deferred engineering** for the
educational prototype — see §5.4.

### 3.5 The proposed minimal educational admission contract — `BERA-1` (proposal, NOT ratified)

**Bounded Educational Research Admission, contract v1.** Scope: exactly one artifact (the §1
identity), exactly the frozen panel `da_a2_resting_v1`, synthetic inputs only, execution on the
owner's own local machine, research-only, no patient data, no clinical use, no serving
eligibility beyond `RESEARCH_ONLY`.

Admission evidence (all locally verifiable; NO multi-party issuance required):

1. **Artifact identity proof** — bundle manifest/source digests and the six sibling digests
   recomputed from the bytes and equal to the authorized `IDENTITY` pins (S1).
2. **Runtime compatibility proof** — the measured interpreter/package pins of the execution
   environment equal the artifact's pinned runtime manifest (S3); any mismatch refuses with
   `runtime_pin_mismatch`.
3. **Custody proof** — single-loader deserialization under owner-local protected custody,
   recorded with the run (S2); the historical gate stays CLOSED — BERA-1 admits nothing
   historical.
4. **Scientific controls proof** — the run's outputs pass the EXISTING scientific validator
   unchanged (`proposed_response._validate`: 37 keys exact, sigmoid/calibration/SHAP-additivity
   /LIME-certification/fold-dispersion/limitations pins) (S5, S6, S8).
5. **Decision record** — the owner's D-EDU-1/D-EDU-2 decisions recorded by the owner, with the
   evidence class named `EDUCATIONAL_LOCAL_ADMISSION`.

Hard boundaries (what BERA-1 is NOT):

- It is **not** A2. `A2=NOT_RUN` stays; no artifact is ever relabeled as A2-accepted. BERA-1
  creates a separate, narrower, separately-revocable admission for the educational prototype.
- It issues no genuine multi-party evidence and claims none (`GENUINE_EVIDENCE_ISSUANCE` stays
  `NOT_AUTHORIZED`).
- It does not touch the barrier, the revision graph, the worker's refusal state, or the review
  CAS. Persistence of any result still requires R2–R4 exactly as prepared.
- It follows the already-proven registry-only activation pattern (Arena 3's
  `ai/diagnostic_scope.py`: a narrowly scoped operation whose trusted registry is EMPTY until a
  separate ratification and a registry-only activation — the same `G→A` discipline as the
  Cleveland D-047 pattern). BERA-1's registry entry is the owner decision record itself.
- Revocation: any S1–S8 failure, any owner revocation, or any scope drift (new artifact, new
  panel, real inputs) immediately returns the route to refused state; the A3 activation/grant
  rows are revocable by design (`revocation_epoch`).

### 3.6 Required owner decisions (exact proposals)

| Decision | Proposal | Unlocks | Does NOT unlock |
|---|---|---|---|
| **D-EDU-1** | Ratify `BERA-1` as the bounded educational research-admission contract for the one §1 artifact, synthetic inputs, owner-local, research-only | the admission evidence class; authorizes D-EDU-2 execution | A2 acceptance; clinical use; patient data; barrier/graph changes; any historical admission |
| **D-EDU-2** | Authorize ONE genuine protected native execution on the owner's machine under BERA-1 (one-attempt discipline; Arena 3's G0→G4 procedure is compatible; outputs validated by the existing validator, no new code) | genuine 37-key stored mapping + authenticated identity + scientific outputs (§4) | persistence (needs D-EDU-3); patient display (needs D-B-1); repeated/production issuance |
| **D-EDU-3** | Authorize A3 promotion: drop-in of `20261202_11` + activation/grant issuance (R2–R4) for the educational deployment, revocable, grant-bound guard replacing the unconditional barrier ONLY in the promoted schema | grant-bound result persistence under the prepared guard | removal of revocability; any bypass of the guard; merge |
| **D-B-1** | (pre-existing, separate) the patient-display decision — frozen B contract requires the patient educational result to be available in `PENDING_REVIEW` after B authorization | patient-visible educational projection | anything else; doctor workflow does NOT wait for it |

Stop conditions: if the owner declines D-EDU-1, the route stays blocked and no fabricated
substitute is ever presented as real. If D-EDU-2's execution fails any control, the run is
refused and recorded as failed — never repaired, never relabeled.

---

## 4. Scientific result preparation

### 4.1 The exact scientific outputs Arena 3 must produce (mapped to the persisted contract)

Every output below is already a field of the persisted 37-key scientific contract
(`RESULT_STORED_KEYS`) and is enforced by the existing validator — Arena 3's execution needs to
produce them, not invent them:

| Scientific output | Persisted fields | Existing enforcement (validator/contract) |
|---|---|---|
| Actual model score + declared scale | `raw_model_score`, `raw_model_log_odds`, `calibrated_research_score`, `calibrated_log_odds` | each in (0,1); `|sigmoid(log_odds) − score| ≤ 1e-9`; scales declared (`calibrated_log_odds`) |
| Calibration result | `calibration_meta_json` | `input_link='exact_raw_log_odds'`, `fit_scope='FULL_DEVELOPMENT_OOF_FINAL'`, `development_prevalence∈(0,1)`, `intercept + slope·raw_log_odds = calibrated_log_odds` within 1e-9 |
| Five-feature input mapping | snapshot binding + `panel_contract_sha256`, `panel_id/version`, `source_contract_version` | immutable snapshot digest recomputation; exact panel contract; ordered inputs `age, sex, cp, trestbps, restecg` (`FIELDS`) |
| Actual SHAP values + additivity | `shap_json` | `linear_shap_interventional` / `l2_logistic_regression` / faithful / non-synthetic; per-field attributions over exactly `FIELDS`; `base_value + Σ attributions = target` within 1e-9; reported `max_abs_discrepancy` matches the actual within 1e-12; scale declared `calibrated_log_odds` |
| Actual LIME result + quality verdict | `lime_status`, `lime_json`, `lime_meta_json` | `CERTIFIED` requires `ACCEPTABLE_LOCAL_APPROXIMATION` + certified evidence; otherwise weights must be withheld (`WITHHELD_QUALITY_NOT_MET`, null payload) — never published untrusted |
| Repeatability | `fold_dispersion_json` | `0 ≤ min ≤ mean ≤ max ≤ 1`, `0 ≤ std ≤ 0.5`; descriptive-CV-only semantics per LIMITATIONS |
| Missing-input refusal / abstention | attempt lifecycle + `reason_code` | `INFERENCE_ABSTAINED: optional_panel_field_missing`; fail-closed admissibility; no mock fallback |
| Artifact/model identity | `model_id`, `model_version`, `bundle_dir_name`, `manifest_sha256`, `source_sha256`, six sibling digests, `protocol_id`, `execution_profile` | independently authenticated identity gate (`artifact_identity_not_bound`); every field must equal the stored mapping |
| Scientific limitations | `limitations_json` | exact seven-string `LIMITATIONS` equality — no generated or model-derived text |

### 4.2 Mapping verification — worker result → persisted 37-key contract (OBSERVED)

Chain (all existing code, inspected at `981fbf9`):
worker `scientific_wire.project_scientific(result, calibrator)` → wire document →
`proposed_response._validate` (exact key inventory, non-finite refusal, identity pins,
scientific controls of §4.1) → `actual_integration.complete_success` stored-mapping inventory
(37 keys exact; `sha256(canonical(stored_mapping))` = wire `result_sha256`) → `inference_result`
row. The wire's `result_sha256` is the digest OF the mapping and is not itself a stored key.

Focused tests run at this session's recovered identity `981fbf9` (disposable SQLite, fabricated
development artifacts only; `/tmp/venv-t1`, Python 3.11.2):

```
python -m pytest tests/experiments/test_term1_actual_application_integration.py \
                 tests/experiments/test_term1_protected_loading_seam.py -q
→ 64 passed   (42 real-app + 22 protected-loading-seam)
```

Mapping-specific cases inside that run: `test_stored_mapping_inventory_gates` (parametrized
absent/extra/mismatched-key mutations all refuse), `test_wire_validator_inventory_and_limitations_pinned`,
`test_completion_receipt_matches_c3_frozen_contract`, and the REAL-IPC end-to-end chain.
Cross-branch anchor: Arena 2's `scripts/verify_term1_integrated.py` covers the same
37-key result contract on the unified branch (its area 8 routes / area 9 contracts; 10/10
areas PASS at `1e5ada7e`).

These are mechanism verifications on fabricated material. **No test output in this package is
presented as real-model evidence** (§2.3); original execution is separately authorized by
D-EDU-2 and has not run.

### 4.3 Result-display requirements (patient / doctor) and the separate B decision

| Surface | Until B | After B (D-B-1, separate) | Governing rule |
|---|---|---|---|
| Patient | strictly **status-only** (assessment status + reason code); the scientific projection is unreachable at the endpoint boundary | the patient educational result becomes available **in `PENDING_REVIEW`** while awaiting doctor review (frozen B contract, as reconciled in Arena 2's `actual_integration.py` docstrings) | `PENDING_REVIEW` is NOT a patient-visible release; B `NOT_AUTHORIZED` |
| Doctor (C3 workflow) | research output view: scores+declared scales, calibration meta, SHAP+additivity check, LIME verdict, fold dispersion, limitations, identity — every row carrying `RESEARCH_ONLY` / `clinical_use_authorized=false` | unchanged | review CAS consumes `NOT_REVIEWED`/0; `PENDING_REVIEW ≠ reviewed` |
| Audit | every completion writes the audit event in-transaction; reconcile is read-only | unchanged | uncertain outcomes are classified, never auto-repaired |

Display preparation gap statement: the doctor-side requirements are fully covered by existing
landed code (research projection + C3 workflow) — READY. The patient-side educational display
is an **explicit gap pending D-B-1** — nothing may be built for it before that decision.
Because one of the two required surfaces is explicitly unresolved, the returned token is
`B_DISPLAY_PREPARATION=EXPLICIT_GAP` (the gap is recorded here, §4.3, not hidden).

---

## 5. Handoff to Arena 2

### 5.1 Integration delta (apply ONLY after the corresponding Central/owner approval; no redesign required)

1. **After D-EDU-3 (A3 authorization):** copy the prepared
   `backend/migrations/candidates/20261202_11_a3_actual_integration_candidate.py` to
   `backend/migrations/versions/` as the drop-in (parent `20261202_10` is already the operative
   unified head — no renumbering, no DDL edit). Then: single head `20261202_11`; barrier
   `tr_result_insert_forbidden` replaced by `tr_result_insert_guard`; `a3_publication_grant`
   present and EMPTY; downgrade path re-verified on a disposable database.
2. **After R6 produces genuine outputs:** issuance act for R3/R4 (activation pin set + singleton
   GRANTED row, pins byte-equal, epoch 1) through the operational procedure — the grant table
   has no seed by design; the guard cross-binds activation and grant (non-null grant columns
   alone are never sufficient authorization).
3. **Worker switch-over point:** the `disabled_stub` refusal path is replaced only after
   BERA-1 admission (D-EDU-1) and a genuine execution (D-EDU-2); the replacement reuses
   `complete_success` and the receipt contract **unchanged**.
4. **Frozen — nothing in this delta touches:** API routes/OpenAPI, the frontend contract,
   `RESULT_STORED_KEYS` (37), the completion receipt (`contract_version "v1"`), the review CAS,
   the trigger inventory (42), `PENDING_REVIEW` semantics.
5. **Verification hook:** Arena 2's `scripts/verify_term1_integrated.py` areas 1–10 plus the §7
   Windows script pattern cover the drop-in; no new verifier is required by this package.

### 5.2 Source ownership matrix (exact, current at Arena 2 `1e5ada7e` / Arena 3 `2333ac6`)

| Area | Owner | Paths | Notes |
|---|---|---|---|
| Completion lifecycle + integrity gates | **Arena 1** | `backend/app/term1/actual_integration.py` | Arena 2 §3: "A1 owns it"; docstring reconciliation only |
| A3 delta candidate + guard | **Arena 1** (prepared) / Arena 2 (drop-in act) | `backend/migrations/candidates/20261202_11_*.py`, `candidates/README.md` | identity+parent frozen; promotion is an Arena 2 act under D-EDU-3 |
| Protected loading seam + A2 classifier | **Arena 1** | `term1_ai_worker/protected_loading_seam.py`, `tests/experiments/test_term1_protected_loading_seam.py` | TEST_ONLY evidence class |
| Admission/compatibility chain | **Arena 1** | `term1_ai_worker/{contemporary_admission_candidate,conditional_historical,producer_compatibility,empirical_authorization,empirical_compatibility,independent_checks}.py` + their suites | routes of §3.2 |
| Scientific wire + validator | **Arena 1** (validator) / shared | `term1_ai_worker/scientific_wire.py`, `backend/app/term1_c2/proposed_response.py`, `lime_evidence.py` | 37-key contract frozen |
| Real-app integration suite | **Arena 1** | `tests/experiments/test_term1_actual_application_integration.py` | Arena 2 reconciled only the graph test for its branch state |
| C2/C1 foundation (models, constants, triggers, lifecycle, assessments, audit, tx) | accepted C1/C2 baseline | `backend/app/term1/{models,constants,triggers,inference_lifecycle,assessments,audit,tx,...}.py` | C3-column adjustments on the unified branch are Arena 2's (`models.py +37`, `constants.py +10`) |
| Unified application composition | **Arena 2** | `backend/app/term1_c3_doctor_workflow/**`, `backend/app/main.py`, `api.py`, `openapi.py`, `backend/app/storage/{database,schema_triggers}.py`, `backend/migrations/{env.py,versions/20261202_10_c3_shared_workflow.py}` | C3 review CAS, 42-trigger inventory, transactional DDL |
| Integrated verification + Windows script | **Arena 2** | `scripts/verify_term1_integrated.py`, `scripts/verify_term1_unified_windows.ps1`, `tests/backend/c3/**` | 10/10 areas at `1e5ada7e` |
| Empirical execution machinery | **Arena 3** | `term1_ai_worker/{empirical_*,operational_interface,n3_kill_on_close}.py`, `ai/diagnostic_scope.py`, OPR-01 docs/campaigns + `tests/experiments/test_term1_a2_*` | G0→G6 production-grade route; deferred for BERA-1 |
| Windows custody/staging extensions | **Arena 1 originated / Arena 3 extended** | `term1_ai_worker/windows_{protected_staging,stage_security,stage_worker_probe}.py` | A3 branch carries +805/+338/+62 extensions; any reuse must flow through handoff, not silent overwrite |
| Ordering, decisions, merge authority | **Central Engineering** | — | Arena 2/Arena 3 branches are read-only here; no merge performed by this lane |

### 5.3 Blockers that ACTUALLY prevent the Term 1 educational workflow (only these)

| # | Blocker | Cleared by |
|---|---|---|
| BLK-1 | No authorized research-inference path: worker answers `503 real_ai_not_authorized` | D-EDU-1 (BERA-1 ratification) |
| BLK-2 | `ORIGINAL_MODEL_EXECUTION=NOT_RUN`: no genuine stored mapping/identity exists | D-EDU-2 + owner native environment (Arena 3 G0→G4-compatible procedure) |
| BLK-3 | Barrier unconditional; `20261202_11` outside the graph; no activation/grant rows | D-EDU-3 → R2→R3→R4 |
| BLK-4 | Patient-visible display closed | D-B-1 (separate; doctor workflow does NOT wait) |
| BLK-5 | Native Windows qualification `PREPARED_NOT_RUN`; owner-environment evidence unclassified | owner execution of the prepared procedure (Arena 2 §7 script / Arena 3 F06 probe) |

Explicitly NOT blockers (resolved or out of scope): migration ordering (C3 `20261202_10` is
operative on the unified branch), completion lifecycle (landed, merged, 42 tests), receipt
contract (frozen, C3-compatible), 37-key contract (verified on both branches), review CAS
(unchanged, `PENDING_REVIEW ≠ reviewed`), trigger inventory (42, reviewed).

### 5.4 Deferred-engineering section (advanced security enhancements — recorded, not scheduled)

Multi-party role-owned key custody and its schema evolution; genuine evidence issuance/ledger/
ticket chain; three-process review contract; independent trust-anchor provisioning; native
qualification campaigns; independent reviewer acceptance; any hardening beyond S1–S8. All of
these belong to the production-grade G0→G6 route (Arena 3) and are deliberately OUT of the
bounded educational route. Recording them here prevents scope drift in both directions: the
bounded route must not quietly require them, and they must not be quietly dropped.

---

## 6. Verification and publication (item 8)

- **Tests:** only the affected focused suites were run — the two activation-path suites at the
  recovered starting identity: **64 passed** (42 real-app + 22 seam), §4.2. No full historical
  regression campaign was run or is claimed. Arena 2's unified-branch numbers (4629 passed etc.)
  are its own observed evidence at `1e5ada7e`, cited as context, not re-verified here.
- **Environment:** `/tmp/venv-t1` rebuilt this session after the sandbox reset (Python 3.11.2,
  SQLAlchemy 2.1.9, numpy 2.4.6, scikit-learn 1.9.1) — NOT the owner's pinned runtime 3.12.9;
  Linux evidence class only, disposable SQLite databases, fabricated development artifacts.
- **Publication:** this package adds ONE new documentation file to
  `arena/7f525839-cardioassist-ai` (no code, no test, no migration change → zero shared-file
  conflict surface with Arena 2/Arena 3). Pushed fast-forward only; exact HEAD/tree in the
  return message.

## 7. Return (CHECKPOINT=TERM1_AI_02)

```
CHECKPOINT=TERM1_AI_02
SCIENTIFIC_CONTRACT=PRESERVED
EXISTING_ACTIVATION_REUSE=VERIFIED
A3_ACTIVATION_PREPARATION=READY
RESEARCH_ADMISSION_DECISION=PREPARED
B_DISPLAY_PREPARATION=EXPLICIT_GAP
ARENA2_INTEGRATION_DELTA=READY
ORIGINAL_MODEL_EXECUTION=NOT_RUN
LIVE_ACTIVATION=NOT_AUTHORIZED
MERGE=HOLD
```

Token notes: `EXISTING_ACTIVATION_REUSE=VERIFIED` — every component of §2.1 was inspected at
the recovered identity and is reusable unchanged; the activation blockers (§5.3) are decision
and execution states, not broken reuse. `A3_ACTIVATION_PREPARATION=READY` — requirements R1–R8
are exact and prepared; their explicit blockers are recorded in §5.3. `B_DISPLAY_PREPARATION=
EXPLICIT_GAP` — doctor side READY, patient side explicitly pending D-B-1 (§4.3).

Smallest remaining implementation steps (no new engineering beyond these):
1. Owner ratifies D-EDU-1 (BERA-1) — a decision record, no code.
2. Owner executes ONE genuine protected native run under D-EDU-2 via the existing procedure;
   outputs validated by the existing validator — no code.
3. Arena 2 applies §5.1 steps 1–3 after D-EDU-3 — copy the prepared delta, issuance act,
   worker switch-over reusing `complete_success` unchanged — no API/DB/frontend redesign.
4. Central re-runs the focused verification and the unified return.

## 8. Non-claims

This document does not claim: A2 acceptance (NOT_RUN); original-model execution (NOT_RUN);
activation (NOT_AUTHORIZED); any merge (HOLD); native/Windows evidence (Linux only); genuine
evidence issuance (NOT_AUTHORIZED); clinical validity of anything (RESEARCH_ONLY throughout).
It fabricates no evidence, reconstructs no historical artifact, accesses no owner key or
historical bundle, and reopens no closed gate.
