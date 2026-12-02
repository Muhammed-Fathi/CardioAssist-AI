# Term 1 — Consolidated Delivery Package (2026-12-02)

- **Status:** `DELIVERED_FOR_OWNER_REVIEW` — executable candidates + corrected transaction model + this consolidated package. Not an audit; not a readiness report; nothing here authorizes anything.
- **Branch:** `arena/7f525839-cardioassist-ai` (environment-assigned; ≡ published lineage of `arena/86a17d3f-cardioassist-ai` at `fbc76df`). Published by fast-forward only.
- **Governance (frozen, unchanged):** `A2=NOT_RUN` · `A3=NOT_AUTHORIZED` · `B=NOT_AUTHORIZED` · `HISTORICAL_ADMISSION=CLOSED` · `HISTORICAL_MARKER_PROVENANCE=UNRESOLVED` · `HISTORICAL_PRODUCER_VERSIONS=UNPROVEN` · `HISTORICAL_REPRODUCIBILITY=UNPROVEN` · `G1=NOT_RATIFIED` · `G2=NOT_AUTHORIZED` · `CONTEMPORARY_ADMISSION=DESIGN_COMMISSIONED` (design only) · CA-R5 proposal-only.
- **Scientific scope (frozen):** real Cleveland D-047 bundle `cai_real_cleveland_d047_20261027T070610Z_deffa577`, model `cai_real_da-a2_da_a2_resting_v1` v`0.2.0`, panel `da_a2_resting_v1` v`1.0.0`; no retraining/refit/recalibration/new dataset; all demo patients/inputs/reports in this package are FABRICATED. No clinical claim anywhere.
- **Evidence classes:** this session's observed tests ran on Linux, Python 3.11.2 (`/tmp/venv-t1`), synthetic fabric + fabricated trained bundles only. Native Windows evidence for the new work requires the owner environment (§3). Mocked-runtime results are never native evidence (R3-01 labelling).

---

## 1. Deliverables index

| # | Deliverable | Artifact | Commit | Observed (Linux) |
|---|-------------|----------|--------|------------------|
| 1 | AI integration candidate (actual implementation) | `term1_ai_worker/integration_candidate.py` + `tests/experiments/test_term1_a1_5_integration_candidate.py` | `b7ef142` | 18 passed |
| 2 | Scientific response + persistence integration | same (TX-R2 `complete()` reuse; 37-key §5.3 mapping persisted atomically; digest cross-checks) | `b7ef142` | in 18 passed |
| 3 | Essential transaction corrections | `tests/backend/term1_c2/synthetic_publication_harness.py` (TX-R1+TX-R2) + `test_a1_4_synthetic_publication.py`; production mapping §7 | `b05df1b` | 133 passed (97 TX-R1 + 36 TX-R2); suite 182 + 30 subtests |
| 4 | Disabled contemporary-admission candidate | `term1_ai_worker/contemporary_admission_candidate.py` + `tests/experiments/test_term1_contemporary_admission_candidate.py`; amendments §8 | `ee889fa` | 17 passed |
| 5 | Observed focused tests | §2 + §3 (Windows procedure for the owner) | this doc | — |
| 6 | Consolidated Windows verification procedure | §3 | this doc | — |
| 7 | Owner-local A2 prerequisites + command candidate | §4 | this doc | — |
| 8 | A3/B activation + display prerequisites | §5 | this doc | — |
| 9 | C3 interface + migration handoff | §6 | this doc | — |
| 10 | Remote HEAD/tree + changed-file inventory | §9 (+ final delivery report) | this doc | — |
| 11 | Only genuine remaining blockers | §10 | this doc | — |
| 12 | Actual application integration candidate + real-app suite | `backend/app/term1/actual_integration.py` + `backend/migrations/candidates/` + `tests/experiments/test_term1_actual_application_integration.py`; §11.1–11.2 | package commit | 28 passed |
| 13 | Protected full-ML loading seam + suite | `term1_ai_worker/protected_loading_seam.py` + `tests/experiments/test_term1_protected_loading_seam.py`; §11.3 | package commit | 10 passed |

---

## 2. Observed focused tests (this session, Linux 3.11.2, `/tmp/venv-t1`)

Commands and results, in order of execution:

| Suite | Command | Result |
|-------|---------|--------|
| TX-R1+TX-R2 publication | `python -m pytest tests/backend/term1_c2/test_a1_4_synthetic_publication.py -q` | **133 passed** (97 TX-R1 + 36 TX-R2) |
| term1_c2 full | `python -m pytest tests/backend/term1_c2/ -q` | **182 passed + 30 subtests** |
| A1.5 integration candidate | `python -m pytest tests/experiments/test_term1_a1_5_integration_candidate.py -q` | **18 passed** |
| A1.5 contemporary candidate | `python -m pytest tests/experiments/test_term1_contemporary_admission_candidate.py -q` | **17 passed** |
| Combined (integration + term1_c2) | both paths in one run | **200 passed + 30 subtests** |

Accepted native suites were NOT rerun (A1.3=135, A1.4-R2=90, C0/C1/C2 remain as accepted; `tests/backend/c2` untouched by this session — the combined native re-run attempt failed only at collection on a missing `pdfminer` in the temp venv and was abandoned deliberately; no accepted evidence depends on it).

---

## 3. Consolidated Windows verification procedure (new affected work only)

One procedure covering everything this session changed: the TX-R2 fabric corrections, the A1.5 integration candidate, the A1.5 disabled contemporary-admission candidate, the actual-application integration candidate, the protected loading seam, and their tests. Owner environment of record:

| Item | Value |
|------|-------|
| Checkout | `E:\CardioAssist-A1-Windows-4d1b7a8` |
| ML venv | `.venv-ai-worker` (inside the checkout) |
| Combined test venv | `E:\CardioAssist-A1-R2-Lab\a13r3-combined-20261202-061948-d965583d\venv` |
| Python | 3.12.9 (exact `CANDIDATE_PINS` runtime) |
| Disposable DBs | pytest `--basetemp` under a FRESH directory inside the Windows OS temp (`%TEMP%`); never the production DB |

### 3.1 Preflight (all must hold; stop on any failure)

Pin the EXACT commit + tree before any run (fill from the delivery report; a mismatch fails closed):

```powershell
cd E:\CardioAssist-A1-Windows-4d1b7a8
git fetch origin
$expectedHead = "<EXACT-40-HEX-DELIVERY-TIP>"       # delivery report value
$expectedTree = "<EXACT-40-HEX-TREE-AT-TIP>"        # delivery report value
if ((git rev-parse HEAD) -ne $expectedHead) { Write-Output "HEAD-MISMATCH — STOP"; exit 1 }
if ((git rev-parse "HEAD^{tree}") -ne $expectedTree) { Write-Output "TREE-MISMATCH — STOP"; exit 1 }
git status --short            # must be empty (clean tree)
E:\CardioAssist-A1-R2-Lab\a13r3-combined-20261202-061948-d965583d\venv\Scripts\python.exe --version   # must print Python 3.12.9
$reports = Join-Path $env:TEMP ("term1-reports-" + (Get-Date -Format "yyyyMMdd-HHmmss"))
New-Item -ItemType Directory -Path $reports -Force | Out-Null   # preserved evidence
$bt = Join-Path $env:TEMP ("a15-verify-" + (Get-Date -Format "yyyyMMdd-HHmmss") + "-" + [guid]::NewGuid().ToString("N").Substring(0,8))
New-Item -ItemType Directory -Path $bt | Out-Null    # fresh pytest basetemp; disposable
```

### 3.2 Verification runs (exact order; record each result line)

```powershell
$py = "E:\CardioAssist-A1-R2-Lab\a13r3-combined-20261202-061948-d965583d\venv\Scripts\python.exe"

# 1. Corrected publication fabric (TX-R1 + TX-R2) — 133 expected
& $py -m pytest tests/backend/term1_c2/test_a1_4_synthetic_publication.py -q --basetemp="$bt\tx" --junitxml="$reports\tx.xml"
if ($LASTEXITCODE -ne 0) { Write-Output "TX-FABRIC-FAILED exit=$LASTEXITCODE" }

# 2. Full term1_c2 suite (fabric consumers) — 182 passed + 30 subtests expected
& $py -m pytest tests/backend/term1_c2/ -q --basetemp="$bt\c2" --junitxml="$reports\c2.xml"
if ($LASTEXITCODE -ne 0) { Write-Output "C2-SUITE-FAILED exit=$LASTEXITCODE" }

# 3. A1.5 integration candidate — 18 expected
& $py -m pytest tests/experiments/test_term1_a1_5_integration_candidate.py -q --basetemp="$bt\a15" --junitxml="$reports\a15.xml"
if ($LASTEXITCODE -ne 0) { Write-Output "A15-CANDIDATE-FAILED exit=$LASTEXITCODE" }

# 4. A1.5 disabled contemporary-admission candidate — 17 expected
& $py -m pytest tests/experiments/test_term1_contemporary_admission_candidate.py -q --basetemp="$bt\adm" --junitxml="$reports\adm.xml"
if ($LASTEXITCODE -ne 0) { Write-Output "CONTEMPORARY-CANDIDATE-FAILED exit=$LASTEXITCODE" }

# 5. Actual application integration (real app + real schema + REAL-IPC) — 28 expected
& $py -m pytest tests/experiments/test_term1_actual_application_integration.py -q --basetemp="$bt\act" --junitxml="$reports\act.xml"
if ($LASTEXITCODE -ne 0) { Write-Output "ACTUAL-INTEGRATION-FAILED exit=$LASTEXITCODE" }

# 6. Protected full-ML loading seam — 10 expected
& $py -m pytest tests/experiments/test_term1_protected_loading_seam.py -q --basetemp="$bt\seam" --junitxml="$reports\seam.xml"
if ($LASTEXITCODE -ne 0) { Write-Output "PROTECTED-LOADING-SEAM-FAILED exit=$LASTEXITCODE" }

# Reports are preserved: copy the full transcripts to a REPORTS directory
# OUTSIDE $bt BEFORE cleanup; never delete anything before the owner has
# the four-plus-two summary lines recorded.
New-Item -ItemType Directory -Path "$env:TEMP\term1-reports" -Force | Out-Null
Remove-Item -Recurse -Force $bt    # ONLY the disposable basetemp, AFTER recording results
```

**Native process exit codes are mandatory evidence.** Record, verbatim, each run's `$LASTEXITCODE` alongside its summary line; a non-zero exit code fails the procedure closed even if a partial pass is printed. The procedure must never auto-repair, retry silently, or continue past a failed preflight check.

### 3.3 Standing rules for this procedure

- **Do NOT rerun accepted native suites** (A1.3 isolated IPC, A1.4-R2 dormant scaffold, C0/C1/C2, persistence). Their accepted results stand; this session did not touch their files.
- **No production database, no real artifact, no owner keys, no network.** Every database in these runs is a pytest-temp disposable SQLite file; every artifact is the fabricated trained synthetic package built in-test.
- **MOCKED-RUNTIME note (deliverable 4):** the contemporary-admission custody tests apply the accepted A1.2-R2 monkeypatch discipline (`empirical_compatibility.candidate_runtime` → exact pins). On the owner host the real runtime equals the exact pins, so the patch is an identity no-op; the native-runtime obligation is separately covered by the accepted `tests/experiments/test_term1_native_candidate_runtime.py` (not rerun here).
- Record verbatim: the six pytest summary lines, the six JUnit XML files under `$reports` (preserved evidence — never deleted), every `$LASTEXITCODE`, the pinned HEAD + tree shas, and the venv Python version. Any mismatch ⇒ fail closed, return to owner; nothing is auto-repaired.
- **Cleanup discipline:** the ONLY recursive deletion this procedure performs is the fresh `$bt` pytest basetemp, AFTER all reports are preserved. Never delete anything else; never run broad recursive cleanup over the checkout, the venv, or `%TEMP%`.
- **No intermediate runs:** this is the single consolidated Windows verification pass for the owner — no repetitive intermediate Windows runs; each item above is run exactly once per procedure execution.

---

## 4. Owner-local A2 prerequisites + command candidate

`A2=NOT_RUN` is the operative state. A2 for the real bundle requires ALL of the following; none exists yet, and this package grants none of them.

### 4.1 Prerequisites (checklist; each independently necessary)

1. **Owner grant:** written `VERIFY-TERM1-A2-REAL-CLEVELAND-BUNDLE-V1` at the exact commit, in the established token form (text of record: `docs/term1/TERM1_C2_AUTHORIZATION_TOKENS_AND_LOCAL_EVIDENCE_20261127.md`). Until then A2 stays NOT_RUN.
2. **Owner-local custody:** the real bundle `cai_real_cleveland_d047_20261027T070610Z_deffa577` under owner-local two-account custody on the owner workstation — never in Arena, never in CI, never in a shared environment. Exact pins: manifest `089f931b…5d4a`, source `a74b7efa…7c8`, panel contract `c18ad4cd…57b8`.
3. **Producer key:** the 2026-10 producer HMAC key must exist in owner-local custody, read-only, inside the two-account boundary. If not found: refuse `producer_key_not_in_owner_custody`, STOP, return to owner. No substitute, no reconstruction, no new key, no test key (design §4).
4. **Exact runtime pins:** Python 3.12.9 + the five research pins (`CANDIDATE_PINS`) measured on the owner workstation; `runtime_pin_mismatch` refuses.
5. **Reviewed deserialization seam:** the verify-only CLI fails closed BEFORE any deserialization can be considered. Its exact refusal execution order (corrected 2026-12-02 per Central Engineering): operator path/key checks (`operator_path_invalid`, `signing_key_*`), bundle authentication, accepted-bundle identity and panel verification, then the UNCONDITIONAL `producer_compatibility_unproven` refusal raised inside `check_admission` (`_producer_evidence` is closed pending ratified evidence format and independent historic proof). Only downstream of that — unreachable in practice — sit `deserialization_custody_unproven` (inside `_construct_predictor`) and `verified_byte_loader_not_implemented`. The historical refusal route is preserved, not replaced. The byte-stable loader seam (design §7.2) requires its own scoped independent review BEFORE any A2 execution; the A1 protected-loading-seam candidate (`term1_ai_worker/protected_loading_seam.py`, §11) is the composition candidate for that review — it is NOT the review and opens nothing. This is a genuine blocker (§10 item 2), not a formality.
6. **Production gates unmodified:** the three refusals in `term1_ai_worker/verify_local_bundle.py` stay byte-exact (CA-ADM-05; asserted in the candidate suite).
7. **Labelling:** every A2 record/verdict carries `historical provenance: UNRESOLVED` verbatim and asserts only present-day facts (design §1 property 1; CA-ADM-02).

### 4.2 Command candidate (NOT executed; owner-local only; fails closed until §4.1.5 exists)

```powershell
# environment-of-record form (no CLI arguments are permitted — arguments fail closed):
$env:CARDIOASSIST_LOCAL_TRUSTED_ROOT = "<owner-local trusted root>"
$env:CARDIOASSIST_LOCAL_BUNDLE_DIR   = "<owner-local trusted root>\cai_real_cleveland_d047_20261027T070610Z_deffa577"
$env:CARDIOASSIST_LOCAL_HMAC_KEY_PATH = "<owner-local producer key path>"
& <owner venv>\Scripts\python.exe -m term1_ai_worker.verify_local_bundle
# expected today (environment configured per the record above, historical bundle):
#   {"status": "FAIL_CLOSED", "code": "producer_compatibility_unproven"}
# — the unconditional refusal inside check_admission fires BEFORE the
#   deserialization custody gate; with the environment UNSET the CLI refuses
#   earlier with {"status": "FAIL_CLOSED", "code": "operator_path_invalid"}.
# deserialization_custody_unproven / verified_byte_loader_not_implemented sit
# downstream of producer_compatibility_unproven and are unreachable today.
# the report (when the reviewed seam exists) is sanitized metadata-only; zero runtime persistence.
```

---

## 5. A3 activation + B display prerequisites

### 5.1 A3 (activation) — prerequisite chain

1. A1 accepted states stand (A1.1/A1.2/A1.3/A1.4-dormant/A14-R2); A2 must be RUN and accepted first (§4).
2. **Owner grant:** written `ACTIVATE-TERM1-A3-REAL-CLEVELAND-LOCAL-DEMO-V1` binding A1 + A2 + the exact 40-hex commit, ratifying `RD-09-TERM1-EDU-DEMO-V1` and `EXC-TERM1-OCR-DEMO-V1` (token text of record: the 2026-11-27 Rev3 tokens doc).
3. **A3-class production work, each separately ratified (none exists; none authorized here):**
   - the production completion transaction implementing the full TX-R2 invariant set (§7) against the real schema;
   - replacement/removal of `tr_result_insert_forbidden` ONLY by a reviewed migration under an owner grant naming it (CA-ADM-05 freeze stands until then);
   - `a3_activation_state` `DISABLED→ACTIVE` reachable only via a ratified Ed25519 grant + fresh external high-water witness (migration `20261201_09` docstring; no endpoint/env/flag can move it today);
   - `source_kind` restricted to the two synthetic demo kinds; legacy `/v1/predictions/cad-tabular` remains `MOCK_SYNTHETIC`;
   - the scientific-payload digest anchor decision for production (`result_sha256` + strict column validation, vs an additive column — a reviewed A3-class schema decision; the production table already carries the full 37-key §5.3 column set, verified in migration `20261128_07` DDL).
4. **Publication barrier today:** production `inference_result` inserts refuse unconditionally (`inference_result_publication_not_authorized`); the A1.5 candidate has no bypass and needs none (its publication exists only on the disposable synthetic fabric). Asserted byte-exact in the candidate suite on a genuinely migrated disposable database.

### 5.2 B (patient-visible display) — prerequisites

1. A3 activation accepted first; **owner grant** `AUTHORIZE-TERM1-B-PATIENT-PROVISIONAL-SCORE-DISPLAY-V1` at the exact commit (token text of record).
2. Display gate: `GET /v1/assessments/{assessment_id}` only when `status=='PENDING_REVIEW'`; exact reviewed educational provisional notice.
3. Content limits (token text binding): `calibrated_research_score` on the [0,1] educational scale — NEVER a personal risk percentage, NEVER `exploratory_threshold`/above-threshold flags; grouped LinearSHAP; quality-certified LIME or `WITHHELD_QUALITY_NOT_MET`.
4. Until B is granted, the patient projection is STRICTLY status-only (`research_output=None`, no score/attribution/explanation field can appear — enforced by `assessments._patient_projection` and re-asserted by the A1.5 candidate suite). Doctor research output exists only over a current assignment and only from the digest-verified persisted payload.
5. C3 (Arena 2) owns the read API and review CAS; B display rides on that surface (§6).

---

## 6. C3 interface + migration handoff (Arena 2)

### 6.1 Ownership + history boundaries (binding)

- **Arena 2 owns C3** on `arena/4cda2423-cardioassist-ai`; its latest published HEAD is `cc4782f` ("feat: preserve bounded C3 workflow candidate") — Arena 2 is an active published lineage, NOT parked (corrected 2026-12-02 per Central Engineering; the earlier `625ef92c` reference was wrong). Its merge-base with this lineage is `070aff2`; its migrations end at `20261128_08` and it does NOT contain `20261201_09`. Do not describe Arena 2 as parked and do not request unilateral rebasing.
- **Shared migration dependency:** revision `20261201_09` (A1 dormant activation scaffold) is the declared shared dependency. One linear history: `20261128_07 → 20261128_08 → 20261201_09 → (C3 revisions revise 20261201_09)`. Shared-head reconciliation is coordinated by Central Engineering; Arena 2 rebases nothing unilaterally and this branch merges nothing from Arena 2; no forked revision numbers.
- C3 must NOT touch `tr_result_insert_forbidden` or the activation-scaffold invariants until activation is accepted and A3 is granted (forecast doc item 11 of record).
- **Do not merge Arena 2 into this branch, and do not merge this branch into Arena 2.** Central Engineering coordinates shared integration; C4 = integrated end-to-end acceptance; C5 Streamlit follows accepted C4; React/Flutter remain receiving-team responsibilities.

### 6.2 Stable result/read interface for C3 (frozen contract surface)

| Surface | Contract |
|---------|----------|
| Read API | `GET /v1/assessments/{assessment_id}`, `GET /v1/assessments` (`backend/app/term1/c2_api.py` + `assessments.py` projections). Patient projection: status-only until B. Doctor projection: research output only over a current assignment, rebuilt from the persisted digest-verified payload, always `RESEARCH_ONLY_NOT_INDIVIDUAL_CLINICAL_RISK` + `clinical_use_authorized=false`. Review CAS (`review_state`/`review_version`) is C3-owned. |
| Result row | production `inference_result` columns (migration `20261128_07`): 9 binding fields + 7 identity + 6 sibling digests + serving/clinical + 4 scores + calibration_meta/shap/lime_status/lime/lime_meta/fold_dispersion/limitations + `result_sha256` + `published_at`. Constraints: `ux_inference_result_attempt` (exactly-once per attempt), `generation>=0`, RESEARCH_ONLY + `clinical_use_authorized=false` CHECKs, FK chain to assessment/attempt/snapshot. |
| Wire | `term1.c2.result/v1`; `BINDING_FIELDS` echo set (13 keys); `result_sha256` = digest of the 12-key binding payload; scientific mapping = exact 37-key §5.3 inventory (`SCIENTIFIC_KEYS` derived from the single source of truth `proposed_response`). |
| Snapshot | `term1.c2.snapshot/v1`; `snapshot_sha256 = sha256(canonical(envelope))` via the real `assessments.snapshot_digest`; integrity verified on every read. |
| Lifecycle | attempt states; fence tokens (`new_fence_token`); generation bump exactly-once on expiry (`recover_expired`); lease 300 s; completion invariants = §7 set (the production completion contract C4 acceptance must exercise). |
| Identities | String(36) canonical UUIDs; panel `da_a2_resting_v1` v`1.0.0`; contracts `term1.c2.intake/v1`, `term1.c2.snapshot/v1`, `term1.c2.result/v1`. |

The A1.5 candidate (`integration_candidate.project_patient`/`project_doctor`, `read_result_row`) is the reference implementation of this read surface at candidate level; C3 owns the real API. The TX-R2 fabric (`synthetic_publication_harness`) is the reference completion-transaction contract; the production completion transaction (§7) must satisfy the same invariants under review.

---

## 7. Production transaction closure (TX-R1/TX-R2 → production mapping)

The synthetic fabric proves the corrected model; production publication remains BLOCKED (trigger unconditional). Closure = the work items below, each requiring its own ratification. Nothing here authorizes any of them.

| # | TX invariant | Synthetic proof | Production counterpart | Status |
|---|--------------|-----------------|------------------------|--------|
| 1 | Rollback protection for every post-BEGIN operation (TX-R2-01) | committed-flag finally; residue-free refusals | production completion transaction must wrap all post-BEGIN ops | MISSING — A3-class |
| 2 | Durable independently established high-water auth state (TX-R2-02) | `synthetic_high_water` anchor; independent-connection establishment; rollback refusal | durable auth anchor per migration `20261201_09` vocabulary + external witness (design §9.6) | MISSING — A3-class |
| 3 | Exact assessment/attempt/patient/snapshot/result binding | TX-R1 binding checks + `cross_patient_snapshot` | `_fenced`, `attempt_idempotency_hash`, FK chain exist in lifecycle; completion must enforce the full chain | PARTIAL (lifecycle exists; success path missing) |
| 4 | Strict validated result identity (TX-R2-03) | 37-key closed inventory; digest + binding cross-checks; all-or-none scientific triple | `result_sha256` column + accepted `proposed_response` validator exist; publication path missing | PARTIAL (validator accepted; path missing) |
| 5 | Live lease/generation/worker/fence/consent/assignment checks | in-lock reauthorization tests (consent withdrawn / assignment revoked inside lock refuse, zero residue) | `_authorization_is_active`, lease columns exist; consent/assignment recheck inside the completion transaction | PARTIAL — A3-class |
| 6 | Exactly-once completion | duplicate-completion refusal test | `ux_inference_result_attempt` DDL exists; transaction must be atomic | PARTIAL (DDL exists) |
| 7 | Atomic result/attempt/assessment/audit consistency | `verify_postconditions` (independent connection) | single-transaction completion + audit write | MISSING — A3-class |
| 8 | Fail-closed uncertain-outcome reconciliation | generalized `inspect_completion_state` (clean-pending / AMBIGUOUS classes) | reconciliation read path | MISSING — C3/C4 surface |
| 9 | Genuine independent-connection contention | independent-connection tests | `tx.py` BEGIN IMMEDIATE pattern exists | ADAPT at A3 |
| 10 | Real commit-refusal evidence + cleanup | `fail_commit` is honestly labelled PRECOMMIT injection (not a crash, not a commit refusal) | real crash/kill testing on owner infrastructure | OWNER-LOCAL |
| 11 | Misleading evidence labels fixed | TX-R1/R2 docstrings + honesty-phrase tests | production docs inherit the same discipline | DONE (fabric); inherited at A3 |
| 12 | Actual-application completion path against the real schema | actual_integration suite (§11.2): atomic success landing `INFERENCE_SUCCEEDED`, exactly-once, stale-fence refusal, in-lock consent revocation, non-finite fail-closed, REAL-IPC full chain on a genuinely migrated disposable DB | production publication still blocked by the operative barrier; activation gated on §5.1 | TEST_ONLY — A3-class production closure remains the blocker above |

Closure statement: items 1/2/7/8 are the A3-class production work; item 10 is owner-local infrastructure evidence; items 3–6/9 are adaptations of accepted components. The publication barrier (`tr_result_insert_forbidden`) is replaced ONLY by a reviewed migration under an owner grant naming it (§5.1.3).

---

## 8. Disabled contemporary-admission candidate (summary)

- **Module:** `term1_ai_worker/contemporary_admission_candidate.py` — `STATE=DISABLED`, `OPERATIONAL_EFFECT=NONE`, test-side, never imported by any operational path (AST-asserted).
- **Reuses accepted components unmodified (CA-ADM-04):** A1.2-R2 conditional custody (`evaluate_conditional`, producer route, `synthetic_fixture`), A1.3 isolated-worker IPC via the authenticated capture boundary, coalition oracle (`permutation_shapley`) inside `verify_numerics`.
- **Gates:** explicit owner grant + independent review are REQUIRED structural inputs bound to this candidate and the exact artifact identity; even fully valid fabricated records refuse (`contemporary_admission_disabled`); `evaluate_issuance` refuses unconditionally (`issuance_seam_closed`, CA-ADM-03); the historical empirical v1 issuer is never called and stays closed.
- **Zero runtime persistence (A2 window):** no database import, no connection, no writes outside the caller's disposable artifact root; verdict carries `runtime_persistence=NONE` (file-set asserted in tests).
- **Labelling:** every emitted record carries `historical provenance: UNRESOLVED` + `marker_provenance: UNRESOLVED` verbatim and `HISTORICAL_UNRESOLVED` (CA-ADM-02; structural refusal otherwise).
- **Narrow policy amendments against the CA-R5 design of record — all PROPOSED_NOT_APPLIED, `waived=False`, separate written owner decision required (nothing silently waived):**

| ID | Subject |
|----|---------|
| CAND-AMEND-01 | Test-HMAC custody, not the ratified Ed25519 authorization/evidence authorities |
| CAND-AMEND-02 | No issuance of any kind; v1 issuer stays closed; success-only signed evidence NOT implemented |
| CAND-AMEND-03 | No witnessed review-acceptance sittings / witness book (CA-R5-01/02/03 machinery unimplemented) |
| CAND-AMEND-04 | No independent high-water anchor (§9.6 / FUTURE seam unimplemented) |
| CAND-AMEND-05 | Exact runtime pins; MOCKED-RUNTIME discipline on non-owner hosts; native verification owner-local |
| CAND-AMEND-06 | Fabricated producer record, not owner-custody producer evidence (`producer_key_not_in_owner_custody` stands) |
| CAND-AMEND-07 | Governance state unchanged; existence/synthetic testing ≠ issuance ≠ admission ≠ provisioning |

- **Observed:** 17 passed (Linux). CA-ADM dependencies: CA-ADM-02/03/04/05 (CA-ADM-01 is documentation-side).

---

## 9. Remote HEAD/tree + changed-file inventory

- **Recovery baseline:** local HEAD `fbc76df22667ff3cda6b811fd9af22cb8a0e02e6`, tree `cc0767859b800ede22449afa216731191ddd08dc` ≡ `origin/arena/86a17d3f-cardioassist-ai`; C2 baseline `070aff26` (50 commits behind at recovery).
- **Session commits (linear, on `arena/7f525839-cardioassist-ai`):**
  1. `b05df1b` — TX-R2 fabric corrections (durable high-water, rollback protection, scientific payload persistence, generalized reconciliation)
  2. `b7ef142` — A1.5 integration candidate (complete synthetic positive path) + harness fabric parameterization
  3. `ee889fa` — A1.5 disabled contemporary-admission candidate
  4. this document commit — consolidated delivery package
- **Changed-file inventory (`git diff --name-only fbc76df..HEAD` at push time):**

```
docs/term1/TERM1_CONSOLIDATED_DELIVERY_20261202.md   (this file)
term1_ai_worker/contemporary_admission_candidate.py  (new)
term1_ai_worker/integration_candidate.py             (new)
tests/backend/term1_c2/synthetic_publication_harness.py
tests/backend/term1_c2/test_a1_4_synthetic_publication.py
tests/experiments/test_term1_a1_5_integration_candidate.py  (new)
tests/experiments/test_term1_contemporary_admission_candidate.py  (new)
```

- **Publish:** fast-forward push of `arena/7f525839-cardioassist-ai` to origin. The exact post-push remote HEAD/tree shas are recorded in the delivery report (a document cannot contain its own commit sha); the readiness package remains referenced on `origin/arena/31c38381-cardioassist-ai` at `213445d` (`docs/term1/accelerated_delivery_readiness/`), historical planning reference only.
- **C5 addendum — CORRECTION (2026-12-02, Central Engineering):** the C5 addendum IS available on GitHub — branch `docs/term1-c5-streamlit-demo-scope`, commit `fca957a230b09624fdab122d3f8b65881ed8dde5`, path `docs/term1/TERM1_C5_STREAMLIT_DEMO_AND_CLIENT_HANDOFF_20261130.md` (31 lines, fetched and verified this session). The earlier "unrecoverable gap" claim was incorrect and is withdrawn. Content of record: C5 = a small local Streamlit demonstration GUI after accepted C4, exercising the actual accepted system through the frozen public APIs; the ordering A1 → independent A2 → A3 → B → C3 → C4 → C5 is preserved; the addendum is owner direction recorded as PLANNED, NOT IMPLEMENTED — it is not an authorization token and modifies no gate. It does not block this package.

---

## 10. Only genuine remaining blockers

1. **Windows native verification of the new work** (§3 procedure) — requires owner execution in the owner environment; the four pytest summary lines + HEAD + Python version are the evidence. (Register: B-04/B-15/B-16.)
2. **A2 execution prerequisites** (§4): owner grant, owner-local bundle custody, producer key custody (or `producer_key_not_in_owner_custody` refusal), and the reviewed byte-stable deserialization seam — the verify-only CLI fails closed at `deserialization_custody_unproven` until that seam receives its own scoped review. `A2=NOT_RUN` stands.
3. **A3 authorization + A3-class production work** (§5.1.3, §7 items 1/2/7/8): production completion transaction, trigger replacement migration, activation-state reachability, scientific-digest anchor decision — each separately ratified. `A3=NOT_AUTHORIZED` stands. (Register: B-02 narrowed — score requires A3.)
4. **B authorization** (§5.2): patient-visible display. `B=NOT_AUTHORIZED` stands; patient projection stays status-only (re-asserted for both post-completion states by the actual-application integration suite, §11.2).
5. **G1/G2** (§8): design not ratified; candidate stays DISABLED; no provisioning, no witness book, no anchors, no issuance.
6. **C3 coordination** (§6): Arena 2 active at its published HEAD `cc4782f`; shared migration dependency `20261201_09`; no merges in either direction; Central Engineering coordinates shared-head reconciliation.
7. **C5 addendum available** (§9, corrected 2026-12-02): branch `docs/term1-c5-streamlit-demo-scope` at `fca957a230b09624fdab122d3f8b65881ed8dde5`; the earlier "unrecoverable gap" claim was incorrect and is withdrawn; C5 follows accepted C4; no Term 1 dependency.

Permanent governance states (NOT pending, not blockers): `HISTORICAL_ADMISSION=CLOSED`; marker provenance `UNRESOLVED`; producer versions/reproducibility `UNPROVEN`; CA-R5 proposal-only.

---

## 10.1 ONE precise owner decision — minimum sufficient contemporary admission (package C of the directive)

The directive requires exactly ONE owner policy decision at this stage: whether the minimum sufficient contemporary admission path for a future A2 execution is the **producer-evidence route** of the A1.2-R2 conditional custody boundary. Everything below is that single decision; no other decision is requested, and none is presupposed.

**Decision question (single):** For the next authorized A2 execution of the real D-047 bundle, do you (the owner) adopt the **producer-evidence admission route** as the minimum sufficient contemporary admission path — i.e., admission of a contemporary bundle is sufficient when (a) the authenticated exact-byte capture + identity binding passes, (b) a producer-compatibility evidence record signed by a key INDEPENDENT of the bundle signing key verifies against the exact candidate pins, and (c) the runtime pins measure exactly on the execution host?

**Prerequisites if adopted (all currently true only as candidates):**
1. The reviewed byte-stable deserialization seam receives its own scoped independent review (§4.1.5) — the seam candidate `protected_loading_seam.py` is a composition candidate for that review, not the review.
2. The producer-evidence format is ratified (CA-R5 design decision; `producer_compatibility_unproven` stays until then).
3. The owner grant `VERIFY-TERM1-A2-REAL-CLEVELAND-BUNDLE-V1` names this route explicitly at the exact commit.
4. The owner producer key (2026-10) is in owner-local custody; if absent, `producer_key_not_in_owner_custody` refuses and the decision is re-opened.
5. Exact runtime pins measure on the execution host (owner Windows 3.12.9 environment).

**If NOT adopted:** the alternative is empirical-evidence admission (route `empirical` of the same boundary), which requires the six sibling-digest binding and the empirical authorization record — strictly heavier; it does not unblock anything the producer route does not, and it does not by itself reopen `historical_evidence_issuance_closed`.

**What this decision is NOT:** it is not A2 authorization, not A3, not B, not a ratification of G1/G2, not a change to `HISTORICAL_ADMISSION=CLOSED`, and not a waiver of any CA-ADM obligation. Governance states do not move until a separate written grant exists.

---

---

## 11. Actual application integration + protected loading seam (2026-12-02, package B of the directive)

This section documents the two new test-only work packages added on top of the delivery tip: the actual-application integration candidate (§11.1–11.2) and the protected full-ML loading seam (§11.3). Both are TEST_ONLY with `OPERATIONAL_EFFECT=NONE`; neither opens any governance gate; both reuse accepted components unmodified.

### 11.1 Actual application integration candidate

- **Module:** `backend/app/term1/actual_integration.py` — the REAL completion path against the REAL operational schema: live authorization (`require_clinical_patient`, `require_active_consent`, `require_clinical_doctor` where applicable), lease/generation/fence checks via `lifecycle.begin_attempt`, snapshot authentication via `assessments.build_snapshot_envelope` + `snapshot_digest`, the real worker request/response contract (`term1.c2.result/v1` wire validation through `backend/app/term1_c2/worker.py`), and the real scientific response validator (`proposed_response`). The success path lands `INFERENCE_SUCCEEDED` on the assessment, `SUCCEEDED` on the attempt, writes the `EVENT_INFERENCE_RESULT_PUBLISHED` audit event, and persists the exact 37-key scientific inventory through the existing `inference_result` model. The result view contract is `"term1.actual_integration.result/v1"`, serving `INFERENCE_SUCCEEDED` and (when activation is ACTIVE) `PENDING_REVIEW` with full binding re-verification and digest recheck on read; non-finite digest inputs fail closed (never coerced).
- **Refusals (fail-closed, no fallback):** `actual_integration_disabled` (403, module disabled), `actual_inference_not_available` (503, disabled worker client — the success transport is intentionally absent), `stale_attempt_fenced` (409). There is NO operational mock fallback and NO test-only bypass reachable from operational code (AST-asserted: no operational module imports the test suite or harnesses).
- **Atomicity:** the completion transaction follows the TX-R2 invariant set — BEGIN IMMEDIATE via `tx.write_transaction`, ordered flush, single commit, post-commit residue-free refusals, independent-connection verification.
- **Migration candidate:** `backend/migrations/candidates/20261202_10_a3_actual_integration_candidate.py` — NOT in the revision graph (deliberate; `verify_schema`'s head comparison would otherwise refuse every migrated database). It adds the `a3_publication_grant` table and the conditional `tr_result_insert_guard` (replacing the unconditional barrier ONLY when a ratified grant exists; refuses otherwise with `inference_result_publication_not_authorized`). Both directions of the guard were experimentally proven on disposable SQLite (commit-after-setup methodology — experiment #3 of record; earlier in-transaction experiments were invalid because sqlite3 rollback also undid uncommitted setup DML). The CURRENTLY OPERATIVE publication barrier (migration `20261128_07`, unconditional `tr_result_insert_forbidden`) is UNCHANGED.

### 11.2 Real-app test results (observed, Linux, `/tmp/venv-t1`)

| Suite | Command | Result |
|-------|---------|--------|
| Actual application integration | `python -m pytest tests/experiments/test_term1_actual_application_integration.py -q` | **28 passed** (27 fast + 1 REAL-IPC full chain, 6.65 s) |

Evidence classes in that suite: ACTUAL-APP (real operational modules on disposable SQLite) + SYNTHETIC-FABRIC (fabricated trained development package) + REAL-IPC (worker transport); explicitly NO mocked-runtime and no native-protected-custody tests (R3-01 distinction per the directive).

Coverage: exactly-once completion; duplicate-completion refusal; stale-fence refusal; in-lock consent-revocation refusal (zero residue); non-finite digest fail-closed; result-view gate matrix (activation OFF vs ACTIVE); patient projection STRICTLY status-only in both post-completion states; the real trigger `tr_assessment_pointer_update` admitted-transition conditions (attempt RUNNING + live lease + pre-bound result + NULL reason_code/active_attempt_id); publication-barrier double-gate behaviour on the candidate delta; REAL-IPC full chain against a genuinely migrated disposable database. All artifacts are the FABRICATED trained development package; all databases are pytest-temp disposable SQLite files.

### 11.3 Protected full-ML loading seam (package B)

- **Module:** `term1_ai_worker/protected_loading_seam.py` — `STATE=TEST_ONLY`, `OPERATIONAL_EFFECT=NONE`, `RUNTIME_PERSISTENCE=NONE`. Composes the accepted protected-custody boundary components unmodified; contains no configuration switch, reads no environment variable, exposes no CLI (AST-asserted).
- **Five legs, one run:** (1) authenticated exact-byte capture + identity cross-check against the independent capture binding (seven overlapping keys must match byte-exactly); (2) the accepted conditional custody evaluation on the producer route with a fabricated producer record signed by an INDEPENDENT evidence key (the signing-key-reuse refusal `evidence_key_not_independent` is enforced); (3) the REAL isolated worker IPC (`spawn_isolated_worker` / `post_inference_request` / `validate_worker_response`) across the authenticated bounded loopback channel; (4) the RECORDED closed gates — the historical leg still refuses `historical_loading_not_ratified` BEFORE any deserialization and the legacy historical evidence issuer still refuses `historical_evidence_issuance_closed`; (5) the cleanup proof (`worker_reaped`, single binding file confined to the caller's disposable artifact root).
- **Synthetic byte loader alone is NOT evidence:** the report constant `loader_alone_is_evidence=False` is structural; a completed run is labelled `VALIDATED_PENDING_REVIEW` for IPC and never claims admission.
- **Boundaries untouched:** `verify_local_bundle.py` is byte-untouched and stays closed (its unconditional `producer_compatibility_unproven` refusal precedes the downstream `deserialization_custody_unproven` gate — asserted in the seam suite). The owner's historical artifact and real key are NEVER accessed, copied, deserialized or requested; every artifact is the fabricated trained development package.
- **Observed:** **10 passed** (Linux, `tests/experiments/test_term1_protected_loading_seam.py`; custody legs MOCKED-RUNTIME per R3-01 discipline, IPC leg REAL). Combined with the actual-application suite and the two candidate suites in one run: 73 passed (28 + 10 + 17 + 18).
