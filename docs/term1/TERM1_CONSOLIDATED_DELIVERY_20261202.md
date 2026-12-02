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

One procedure covering everything this session changed: the TX-R2 fabric corrections, the A1.5 integration candidate, the A1.5 disabled contemporary-admission candidate, and their tests. Owner environment of record:

| Item | Value |
|------|-------|
| Checkout | `E:\CardioAssist-A1-Windows-4d1b7a8` |
| ML venv | `.venv-ai-worker` (inside the checkout) |
| Combined test venv | `E:\CardioAssist-A1-R2-Lab\a13r3-combined-20261202-061948-d965583d\venv` |
| Python | 3.12.9 (exact `CANDIDATE_PINS` runtime) |
| Disposable DBs | pytest `--basetemp` under a FRESH directory inside the Windows OS temp (`%TEMP%`); never the production DB |

### 3.1 Preflight (all must hold; stop on any failure)

```powershell
cd E:\CardioAssist-A1-Windows-4d1b7a8
git rev-parse HEAD            # must equal the delivery tip reported for this package
git status --short            # must be empty (clean tree)
E:\CardioAssist-A1-R2-Lab\a13r3-combined-20261202-061948-d965583d\venv\Scripts\python.exe --version   # must print Python 3.12.9
$bt = Join-Path $env:TEMP ("a15-verify-" + (Get-Date -Format "yyyyMMdd-HHmmss") + "-" + [guid]::NewGuid().ToString("N").Substring(0,8))
New-Item -ItemType Directory -Path $bt | Out-Null    # fresh pytest basetemp; disposable
```

### 3.2 Verification runs (exact order; record each result line)

```powershell
$py = "E:\CardioAssist-A1-R2-Lab\a13r3-combined-20261202-061948-d965583d\venv\Scripts\python.exe"

# 1. Corrected publication fabric (TX-R1 + TX-R2) — 133 expected
& $py -m pytest tests/backend/term1_c2/test_a1_4_synthetic_publication.py -q --basetemp="$bt\tx" 

# 2. Full term1_c2 suite (fabric consumers) — 182 passed + 30 subtests expected
& $py -m pytest tests/backend/term1_c2/ -q --basetemp="$bt\c2"

# 3. A1.5 integration candidate — 18 expected
& $py -m pytest tests/experiments/test_term1_a1_5_integration_candidate.py -q --basetemp="$bt\a15"

# 4. A1.5 disabled contemporary-admission candidate — 17 expected
& $py -m pytest tests/experiments/test_term1_contemporary_admission_candidate.py -q --basetemp="$bt\adm"

Remove-Item -Recurse -Force $bt    # disposable cleanup AFTER recording results
```

### 3.3 Standing rules for this procedure

- **Do NOT rerun accepted native suites** (A1.3 isolated IPC, A1.4-R2 dormant scaffold, C0/C1/C2, persistence). Their accepted results stand; this session did not touch their files.
- **No production database, no real artifact, no owner keys, no network.** Every database in these runs is a pytest-temp disposable SQLite file; every artifact is the fabricated trained synthetic package built in-test.
- **MOCKED-RUNTIME note (deliverable 4):** the contemporary-admission custody tests apply the accepted A1.2-R2 monkeypatch discipline (`empirical_compatibility.candidate_runtime` → exact pins). On the owner host the real runtime equals the exact pins, so the patch is an identity no-op; the native-runtime obligation is separately covered by the accepted `tests/experiments/test_term1_native_candidate_runtime.py` (not rerun here).
- Record verbatim: the four pytest summary lines, the HEAD sha, and the venv Python version. Any mismatch ⇒ fail closed, return to owner; nothing is auto-repaired.

---

## 4. Owner-local A2 prerequisites + command candidate

`A2=NOT_RUN` is the operative state. A2 for the real bundle requires ALL of the following; none exists yet, and this package grants none of them.

### 4.1 Prerequisites (checklist; each independently necessary)

1. **Owner grant:** written `VERIFY-TERM1-A2-REAL-CLEVELAND-BUNDLE-V1` at the exact commit, in the established token form (text of record: `docs/term1/TERM1_C2_AUTHORIZATION_TOKENS_AND_LOCAL_EVIDENCE_20261127.md`). Until then A2 stays NOT_RUN.
2. **Owner-local custody:** the real bundle `cai_real_cleveland_d047_20261027T070610Z_deffa577` under owner-local two-account custody on the owner workstation — never in Arena, never in CI, never in a shared environment. Exact pins: manifest `089f931b…5d4a`, source `a74b7efa…7c8`, panel contract `c18ad4cd…57b8`.
3. **Producer key:** the 2026-10 producer HMAC key must exist in owner-local custody, read-only, inside the two-account boundary. If not found: refuse `producer_key_not_in_owner_custody`, STOP, return to owner. No substitute, no reconstruction, no new key, no test key (design §4).
4. **Exact runtime pins:** Python 3.12.9 + the five research pins (`CANDIDATE_PINS`) measured on the owner workstation; `runtime_pin_mismatch` refuses.
5. **Reviewed deserialization seam:** the verify-only CLI currently fails closed at `deserialization_custody_unproven` / `verified_byte_loader_not_implemented` — the byte-stable loader seam (design §7.2; §3.1 FUTURE `historical_loading_seam.py`) requires its own scoped independent review BEFORE any A2 execution. This is a genuine blocker (§10 item 2), not a formality.
6. **Production gates unmodified:** the three refusals in `term1_ai_worker/verify_local_bundle.py` stay byte-exact (CA-ADM-05; asserted in the candidate suite).
7. **Labelling:** every A2 record/verdict carries `historical provenance: UNRESOLVED` verbatim and asserts only present-day facts (design §1 property 1; CA-ADM-02).

### 4.2 Command candidate (NOT executed; owner-local only; fails closed until §4.1.5 exists)

```powershell
# environment-of-record form (no CLI arguments are permitted — arguments fail closed):
$env:CARDIOASSIST_LOCAL_TRUSTED_ROOT = "<owner-local trusted root>"
$env:CARDIOASSIST_LOCAL_BUNDLE_DIR   = "<owner-local trusted root>\cai_real_cleveland_d047_20261027T070610Z_deffa577"
$env:CARDIOASSIST_LOCAL_HMAC_KEY_PATH = "<owner-local producer key path>"
& <owner venv>\Scripts\python.exe -m term1_ai_worker.verify_local_bundle
# expected today: {"status": "FAIL_CLOSED", "code": "deserialization_custody_unproven"}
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

- **Arena 2 owns C3** on `arena/4cda2423-cardioassist-ai`, parked at `625ef92c`; its merge-base with this lineage is `070aff2`; its migrations end at `20261128_08` and it does NOT contain `20261201_09`.
- **Shared migration dependency:** revision `20261201_09` (A1 dormant activation scaffold) is the declared shared dependency. One linear history: `20261128_07 → 20261128_08 → 20261201_09 → (C3 revisions revise 20261201_09)`. Arena 2 must rebase its lineage onto `20261201_09`; no forked revision numbers.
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
- **Recorded gap:** the C5 addendum commit `fca957a2` / `TERM1_C5_STREAMLIT_DEMO_AND_CLIENT_HANDOFF_20261130.md` was found on NO remote ref and is unrecoverable from this lineage; it does not block this package (C5 Streamlit follows accepted C4 per the standing plan).

---

## 10. Only genuine remaining blockers

1. **Windows native verification of the new work** (§3 procedure) — requires owner execution in the owner environment; the four pytest summary lines + HEAD + Python version are the evidence. (Register: B-04/B-15/B-16.)
2. **A2 execution prerequisites** (§4): owner grant, owner-local bundle custody, producer key custody (or `producer_key_not_in_owner_custody` refusal), and the reviewed byte-stable deserialization seam — the verify-only CLI fails closed at `deserialization_custody_unproven` until that seam receives its own scoped review. `A2=NOT_RUN` stands.
3. **A3 authorization + A3-class production work** (§5.1.3, §7 items 1/2/7/8): production completion transaction, trigger replacement migration, activation-state reachability, scientific-digest anchor decision — each separately ratified. `A3=NOT_AUTHORIZED` stands. (Register: B-02 narrowed — score requires A3.)
4. **B authorization** (§5.2): patient-visible display. `B=NOT_AUTHORIZED` stands; patient projection stays status-only.
5. **G1/G2** (§8): design not ratified; candidate stays DISABLED; no provisioning, no witness book, no anchors, no issuance.
6. **C3 coordination** (§6): Arena 2 parked; shared migration dependency `20261201_09`; no merges in either direction; Central Engineering coordinates.
7. **C5 addendum unrecoverable** (§9): recorded gap; no Term 1 dependency.

Permanent governance states (NOT pending, not blockers): `HISTORICAL_ADMISSION=CLOSED`; marker provenance `UNRESOLVED`; producer versions/reproducibility `UNPROVEN`; CA-R5 proposal-only.
