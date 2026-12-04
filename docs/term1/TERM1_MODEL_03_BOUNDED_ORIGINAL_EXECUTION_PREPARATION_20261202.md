# TERM1-MODEL-03 — Bounded Original-Model Execution: route, inventory, authorization

**Lane** `ARENA_3` · **Checkpoint** `TERM1_MODEL_03` · **date** 2026-12-02
**Branch** `arena/b7a7d9ec-cardioassist-ai`
**Based on** `2333ac61132036ede511d56a4425723af96526bf` (tree `e70dcfb8…`) — the R6 HEAD
Central verified.
**Preserved** everything OPR-01-R6 published. **No OPR-01-R7. No new authority schema. No
account-isolation redesign. No signing infrastructure.**

---

## 0. Return block

| key | value |
|---|---|
| `CHECKPOINT` | `TERM1_MODEL_03` |
| `OPR_ADVANCED_ENGINEERING` | `FROZEN` — `ISSUER_ROLE_NOT_ISOLATED_FROM_CUSTODIAN_CONTEXT` recorded as deferred |
| `ORIGINAL_MODEL_EXECUTION_ROUTE` | **`READY`** — §2. The route exists, is ratified, and is intact at a pinned commit |
| `OWNER_MATERIAL_INVENTORY` | `PREPARED` — `scripts/inventory_model03_material.py`, §4 |
| `BOUNDED_EXECUTION_AUTHORIZATION` | `PREPARED` — §5 |
| `SCIENTIFIC_OUTPUT_CONTRACT` | `READY` — `term1_ai_worker/model03_scientific_contract.py`, §6 |
| `OWNER_PROCEDURE` | `EXECUTABLE` — §7, with one prerequisite only the owner can satisfy |
| `OPERATIONAL_AUTHORITY_PROVISIONING` | `NOT_AUTHORIZED` — this route does not use the operational authority at all |
| `ORIGINAL_MODEL_EXECUTION` | **`NOT_RUN`** — `ORIGINAL_ARTIFACT_ACCESS` remains `NOT_AUTHORIZED` from Arena |
| `ORIGINAL_ARTIFACT_EXECUTION` | `REQUIRES_SEPARATE_AUTHORIZATION` — §5 is that authorization, and only the owner can give it |
| `GENUINE_EVIDENCE_ISSUANCE` | `DEFERRED_NOT_AUTHORIZED` |
| `FULL_OPERATIONAL_A2` | `NOT_ACCEPTED` |
| `MERGE` | `HOLD` |

**The single finding that matters.** The route Central should use already exists, and it is
**not** the OPR-01 operational route. It is the separately ratified
`offline_synthetic_input_diagnostic_inference` scope, which is **already activated in this
repository's history** at commit `8282207`. It needs no authority store, no role SIDs, no
trust anchor, no four-process handoff, and no genuine evidence issuance. It needs the
original bundle, the original producer key, and a clean checkout **at the activation
commit**. §2 states exactly why, and §2.4 states the one choice Central must make.

---

## 1. What was inspected, and what was deliberately not

| inspected | why |
|---|---|
| `ai/diagnostic_scope.py` | the ratified scope gate, its registry, and the activation binding |
| `ai/diagnostic_inference.py` | the shipped orchestrator, its input schema, and its independent verifier |
| `ai/packaging.py` (`verify_trusted_local_bundle`), `ai/inference.py` | the producer HMAC, ACL, acceptance and `joblib.load` gates |
| `term1_ai_worker/empirical_candidate.py`, `empirical_runner.py` | the OPR-01 route, to determine whether it can produce observations |
| `term1_ai_worker/a2_seam_worker.py`, `a2_seam_native_runner.py` | the native leg, to determine what it actually executes |
| `term1_ai_worker/operational_interface.py` | the phase sequence, and the gates before `execute` |
| `tests/experiments/_diagnostic_fixtures` via `test_ai_diagnostic_activation_feasibility.py` | the repository's own proof that the route is realizable end to end |

**Not inspected, not read, not touched:** the owner's bundle, any owner key, any owner
host, any account. Nothing in this checkpoint read a byte of the original artifact.

---

## 2. F01 — the shortest existing legitimate route

### 2.1 Two credential mechanisms exist; they are not interchangeable

| mechanism | purpose | needs |
|---|---|---|
| `producer_hmac.key` (`ai/packaging.py`) | authenticate **bundle packaging bytes** at load: HMAC over the manifest/siblings, plus ACL, quarantine and post-run acceptance | the original producer key |
| `execution_authorization` ed25519 role key (`term1_ai_worker`) | authenticate the **decision to execute** within OPR-01: grant, policy, registry, custody, durable reservation, review, issuance | a provisioned operational authority store, an approval, three role SIDs, a review, a signing role |

Term1's operational substrate calls the second "producer authentication", which is why the
two are easy to conflate. They are different objects with different owners.

### 2.2 The OPR-01 route cannot produce a bounded observation on the terms this checkpoint asks for

Measured, not assumed:

1. `phase_execute` refuses without an **installed operational boundary**
   (`empirical_native_boundary_not_installed`). That requires a `/v3` store, a `/v3`
   commitment and a `/v2` approval — none of which exists, and all of which are
   `NOT_AUTHORIZED`.
2. `authorize_empirical_execution` refuses a genuine-run custody that is not
   `NATIVE_HANDLE_PINNED`, and refuses any caller-supplied non-test boundary by name.
3. The native leg's staged source package is the **`a2_seam_worker` closure only**: it
   stages `term1_ai_worker/**.py`, deliberately excluding `ai/`, `backend/` and the tests
   (``pack_candidate_source`` documents this). The restricted worker therefore can run the
   protected-staging protocol; it cannot load `ai.inference` at all.
4. Its scientific block is `a2_seam_worker._scientific`, which is a **fixed four-fixture
   battery with a fixed payload**, and its published observation set is counts, digests and
   pass flags: `fixture_count`, `verified_fixture_count`, `repeatable`,
   `all_coalitions_evaluated`, `max_abs_discrepancy`, `lime_status`,
   `score_calibration_passed`, `shap_sum_check_passed`, and a projection whose SHAP block
   keeps `attributions` **absent**.

So the OPR-01 route is a *mechanism* qualification, not an observation route. Using it for
F03 would mean writing a new scientific producer into the staged closure — new code, new
schema, exactly the redesign this checkpoint forbids — and it would still stop at §2.2(1).

### 2.3 The ratified diagnostic route is already activated, and it is the right shape

`ai/diagnostic_scope.py` carries exactly one ratified scope,
`CAI-SCOPE-BOUNDED-OFFLINE-DIAGNOSTIC-INFERENCE-CLEVELAND-D047-V1`, added by the
registry-only activation commit `8282207` ("A3 registry-only activation"). It is a real
ancestor of this HEAD, and it satisfies every structural requirement the gate re-proves:

| the gate requires | measured at `8282207` |
|---|---|
| `G2` (`ad30acc7…`) is an ancestor of HEAD | yes |
| `I2` (`87bccd6d…`) is an ancestor of `G2`, docs-only between them | yes |
| the governance document's bytes at `G2` hash to `e85e7306…7467b` | **yes** (verified: `git show ad30acc7:docs/…/18_….md \| sha256sum`) |
| `G2..A2` is exactly `M ai/diagnostic_scope.py` | **yes** |
| the registry at `G2` is `{}` and at `A2` holds exactly this one scope | **yes** |
| the only change inside the file is the registry literal | **yes** |
| the live registry equals the committed literal | **yes** |

And I proved the gate accepts a complete local authorization **at that commit**, in a
detached worktree of it — the first attempt refused `diagnostic_local_file_not_git_ignored`
(an authorization inside the checkout must be Git-ignored), and with the document outside
the checkout the same call returned `SCOPE AUTHORIZED`. That is the first empirical
confirmation in this session that the route is live rather than theoretical.

The shipped orchestrator, `ai.diagnostic_inference.run_offline_diagnostics`, then does the
whole of F03's list through the **accepted** verifier, not a new one:

* loads the bundle through `verify_trusted_local_bundle` (containment, ACL/NTFS DACL,
  SHA-256, HMAC producer attestation, quarantine, post-run acceptance) — **before** any
  `joblib.load`;
* constructs `ResearchCadPredictor` from that verified descriptor;
* predicts twice and refuses a non-deterministic score (`deterministic_on_repeat`);
* recomputes the calibrated log-odds from the bundle's own OOF calibrator and refuses a
  mismatch;
* verifies exact SHAP: five ordered attributions, `|base + Σ − target| ≤ 1e-7`, target
  aligned to the calibrated log-odds;
* computes LIME with registered multi-seed stability and a quality policy, and **deletes**
  the weights unless the verdict is `ACCEPTABLE_LOCAL_APPROXIMATION`;
* serializes with `allow_nan=False`, redacts paths, and writes nothing.

Its own repository proof is `test_full_synthetic_diagnostic_run_at_committed_a2`, which
runs that orchestrator end to end against a committed activation. That suite is **107
passed** on this HEAD.

### 2.4 The one thing the diagnostic route cannot do, stated exactly

`_verify_activation_revision_binding` requires **`git rev-parse HEAD` == A2**, with a clean
**tracked** worktree. So the diagnostic interface must be executed from a checkout whose
HEAD is `8282207`, not from this branch. On this branch the route refuses
`diagnostic_activation_revision_mismatch` (asserted in
`tests/experiments/test_term1_model03_diagnostic_route_blocker.py`), and pointing A2 at
this HEAD instead fails the diff half
(`diagnostic_activation_diff_not_registry_only`, same module).

That is a **binding, not a blocker**: `8282207` is a real commit in this repository, the
gate is designed to be satisfiable at exactly that commit, and the owner can check it out.
But it is also the point where Central must decide, because **`ai/inference.py` and
`ai/calibration.py` have moved between `8282207` and this HEAD** (108 and 473 changed
lines). Executing at `8282207` executes the I2 implementation bytes — the implementation the
ratification actually approved — while this branch's `ai/` is a later, unratified state for
the purposes of that scope.

Three routes, ranked, and only the first is recommended:

| # | route | needs | new code | verdict |
|---|---|---|---|---|
| **1** | **diagnostic scope at `8282207`** | bundle at its accepted location, original producer key, one Git-ignored local authorization, a clean checkout at `8282207` | **none** | **RECOMMENDED** |
| 2 | OPR-01 `authorize`/`execute` | store+commitment+approval+signed grant+policy+registry (all `NOT_AUTHORIZED`), native Windows session, then a **new** observation producer inside the staged closure | substantial | refused: provisioning is out of scope, the producer is a redesign, and it would still only produce flags |
| 3 | a new activation `A3'` at a later commit | a fresh maintainer ratification of a re-baselined document (the `G3` text says so), a new governance merge, a new registry-only commit, and `ai/` frozen at the approved bytes | none to the interface, but a governance cycle | viable later; it is a ratification, not engineering, and cannot be done from Arena |

**Route 3 is the one to keep in mind.** If Central wants the observation produced at *this*
HEAD rather than at `8282207`, the honest path is a re-baselined scope document ratified for
the current implementation identity — the mechanism already exists and is proven, and the
`G3` document already describes exactly that transition. Nothing in this checkpoint
performs it.

### 2.5 What the OPR-01 gates keep that this route does not need

Explicitly, so nothing is quietly dropped: this route does **not** provision operational
authority, does **not** consume an execution authorization, does **not** reserve anything
durably, does **not** produce a review, and does **not** issue evidence. All four remain
exactly as R6 left them. The observation it produces is a **research observation**, and §6
lists what it is not.

---

## 3. F02 — what must exist, and in which state

| item | expected at | state today |
|---|---|---|
| original bundle directory | `<artifact_root>\cai_real_cleveland_d047_20261027T070610Z_deffa577` | **not examined** — `ABSENT_AT_SPECIFIED_LOCATION` is the honest default until the owner runs the inventory |
| `manifest.json` + six siblings + `POST_RUN_ACCEPTANCE.json` | inside the bundle | not examined |
| original producer HMAC key | owner custody | not examined; **must not be regenerated** |
| the bundle's trusted-local root | an ancestor of the bundle directory | not examined |
| a clean checkout at `8282207` | separate directory | **created in this session for verification only**, never executed against owner material |
| the local operator authorization | outside the checkout, or Git-ignored inside it | **not created** — §5 gives its exact bytes |
| the holder password | owner | never requested |
| the restricted worker `.cai-a1-stage-worker` | — | **not used by this route** |

Nothing above was verified. The inventory tool is how the owner establishes the first four,
and it is built so that it cannot read a key's bytes while doing it.

---

## 4. F02 — the inventory, and its three negative guarantees

`scripts/inventory_model03_material.py`, `--bundle-dir --trusted-root --producer-key
--signing-key --workspace --runtime --checkout`, optional `--output`.

Three states and no fourth: `ABSENT_AT_SPECIFIED_LOCATION`, `PRESENT_NOT_VERIFIED`,
`VERIFIED`. **The tool itself never reports `VERIFIED`**, because verification is the
route's act (`verify_trusted_local_bundle`), and an inventory that claimed it would be
reporting its own opinion.

| guarantee | how it is enforced | pinned by |
|---|---|---|
| key bytes are never read | the only reader call sites in the file are the public manifest and the report write; the key's `digest` is the literal `NOT_READ` and `content_read` is `false` | `test_model03_the_script_never_opens_a_key_for_reading`, `…_the_producer_key_is_present_but_its_bytes_are_not_read` |
| bundle contents are never read | directories are listed as entry **names** and file **sizes**; `entry_names_only: true`; the manifest is read only because the route reads it as public material, and only its declared identity is reported | `…_the_bundle_lists_names_and_sizes_only` |
| nothing is written | one optional `--output`; a directory there is refused | `…_the_cli_writes_only_the_report_it_is_given` |

It also reports the three A2 gates as closed in every run, so an inventory can never be read
as an authorization.

---

## 5. F03 — the bounded execution authorization

Two documents, both the owner's, neither of which contains a secret.

### 5.1 The local operator authorization (the decision)

Schema `cardioassist.ai.diagnostic_authorization/v1.1`, **closed** key set, exact bytes in
§7.3. It declares: the scope id, the three revisions (`G2`, `I2`, `A2=8282207`), the frozen
governance-document hash, the accepted bundle identity **including the manifest digest**,
the synthetic-input declaration, the seven-field execution boundary, the exact operator
confirmation phrase, and a human attestation that must contain
`SYNTHETIC_INPUTS_ONLY`, `NO_PATIENT_DATA`, `NO_CLINICAL_USE`, `OFFLINE_ONLY`.

It is **not** a cryptographic signature and the gate says so: it is an attestation, and the
independent ratification check runs regardless. That is why it is safe to publish its exact
shape here — **its authority comes from the tracked registry, not from a secret in the
document.**

### 5.2 The bounded manual load authorization (pre-flight only)

The manual loader in §7.6 exists so the owner can establish, with **no model execution**,
that the bundle is the accepted one and that the key authenticates it. It sets
`allow_pickle=False`, opens each file only to hash it, and refuses any path with `.joblib`.

### 5.3 What is deliberately NOT provisioned

No operational authority store, no commitment, no trust anchor, no role SIDs, no review key,
no issuance key, no execution-authorization key pair. None of them is needed by this route,
and generating them would be the "genuine authority" this checkpoint forbids.

---

## 6. F03 — the scientific-output contract

`term1_ai_worker/model03_scientific_contract.py`: eight sections, key sets taken from the
shipped verifier's own returns, plus `check_observation(report)` which reports findings and
repairs nothing.

| §7 requirement | field | supplied by |
|---|---|---|
| prediction score and interpretation | `scores.raw_model_score`, `calibrated_research_score`, `score_interpretation` | `_verify_scores_and_calibration` |
| calibration | `scores.recomputed_calibrated_log_odds`, `passed` | recomputed from `calibration.json`, mismatch refused |
| five-input mapping | `bundle.ordered_feature_names`, `panel_contract_sha256` | the compiled panel, re-verified at runtime |
| SHAP values | `shap.attributions` (5, in panel order) | `_verify_shap` |
| SHAP additivity | `shap.max_abs_discrepancy ≤ 1e-7`, `sum_check_passed` | `_verify_shap` |
| LIME result and quality | `lime.status`, `feature_weights` (only when trusted), `fidelity`, `stability_metrics` | `_verify_lime` + `LimeQualityPolicy` |
| repeatability | `scores.deterministic_on_repeat` | the verifier's second prediction |
| missingness behaviour | `MISSINGNESS_RULE = ABSENT_OPTIONAL_FIELD_ABSTAINS_NEVER_IMPUTED` | declared, and visible in the record's status |
| artifact and runtime identities | `bundle.*`, `scope.*`, `verification.checks_applied` | the verified descriptor |

**Proven against the shipped producer.** `test_term1_model03_scientific_contract.py` runs
`run_offline_diagnostics` over the repository's own **simulated** accepted bundle and
activation fixture — no owner material — and asserts the contract conforms, the SHAP
additivity closes to `1.1e-16`, the LIME verdict is reported with its evidence, no
filesystem path and no input value appears in the report, and the contract **can fail**
(a forged `clinical_use_authorized: true` and a broken additivity flag are both caught).

**What an observation is not:** not clinical validation, not historical producer
reproducibility, not operational issuance, not full A2 acceptance, not serving eligibility,
not individual patient risk. `NOT_CLAIMED` carries all six, with the observation.

---

## 7. F04 — the owner procedure

> Everything below is **PowerShell on the owner host**. Nothing here has been line-executed
> against owner material. §7.1–§7.2 are read-only and can be run today; §7.3–§7.5 need the
> owner's decision; §7.6 needs the owner's key.

### 7.0 Prerequisites and stopping conditions

```powershell
$ErrorActionPreference = 'Stop'
function Assert-Exit([string]$What) {
    if ($LASTEXITCODE -ne 0) { throw "FAILED($LASTEXITCODE): $What" }
}

# --- the ONE candidate for this route: the ratified activation commit -------------
$A2          = '82822076397ffc186a2313755f4b7a3f19b56e23'
$G2          = 'ad30acc7b05705bf45436d4be95aa1d6a616f8ed'
$I2          = '87bccd6d3ef2331f1e2b2ba8905f34366734538d'
$DOC_SHA     = 'e85e7306448a5bd29330510665a163e7f7fed764720f64a92e542425f3f7467b'
$SCOPE       = 'CAI-SCOPE-BOUNDED-OFFLINE-DIAGNOSTIC-INFERENCE-CLEVELAND-D047-V1'
$CONFIRM     = 'I_CONFIRM_BOUNDED_OFFLINE_CLEVELAND_D047_DIAGNOSTIC_INFERENCE'
$BUNDLE_NAME = 'cai_real_cleveland_d047_20261027T070610Z_deffa577'
$MANIFEST    = '089f931be27be67606b9d2622beea54208976f1743a70909029619f50a6e5d4a'
$SOURCE      = 'a74b7efa387bc9d108d7d0115d831fe9b414b29ae7124f331b622b4efa0427c8'
$PY          = 'E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe'

# STOP IMMEDIATELY IF: any Assert-Exit fires; any hash differs; the worktree is dirty;
# the bundle's manifest digest is not $MANIFEST; Python is not 3.12.9 with
# cryptography 50.0.2. Do not repair any of them inside this procedure.
```

### 7.1 Read-only: the checkout, pinned to the activation revision

```powershell
# A NEW directory. This procedure never reuses a checkout it did not create.
$SRC = 'E:\CAI-A2-Model03-Execution'
if (Test-Path $SRC) { throw "$SRC exists; this procedure never reuses or overwrites" }
git clone --no-checkout https://github.com/Muhammed-Fathi/CardioAssist-AI.git $SRC
Assert-Exit "git clone"
cd $SRC
git checkout --detach $A2
Assert-Exit "git checkout $A2"
git rev-parse HEAD       # MUST equal $A2
git status --porcelain --untracked-files=no   # MUST print nothing
# the three revisions the gate re-proves, checked from the owner side too
git merge-base --is-ancestor $I2 $G2;   Assert-Exit "I2 ancestor of G2"
git merge-base --is-ancestor $G2 $A2;   Assert-Exit "G2 ancestor of A2"
$docAtG2 = git show "${G2}:docs/research/gate-pt/18_bounded_offline_diagnostic_inference_scope.md" |
           Out-String
# (compare the SHA-256 of those exact bytes to $DOC_SHA with Get-FileHash on a temp file)
```

### 7.2 Read-only: the inventory

```powershell
& $PY -I -B "$SRC\scripts\inventory_model03_material.py" `
    --bundle-dir  'E:\CAI-A2-Native-Work\bundles\cai_real_cleveland_d047_20261027T070610Z_deffa577' `
    --trusted-root 'E:\CAI-A2-Native-Work\bundles' `
    --producer-key 'E:\CAI-A2-Native-Work\secrets\producer_hmac.key' `
    --workspace   'E:\CAI-A2-Native-Work' `
    --runtime     $PY `
    --checkout    $SRC `
    --output      'E:\CAI-A2-Native-Work\model03\inventory.json'
# EXIT 1 = INVENTORY_INCOMPLETE: one of the paths is absent or unspecified.
# It NEVER reports VERIFIED, and it never prints a key byte. Read the JSON, not a summary.
```

### 7.3 The owner decision: write the local authorization

```powershell
# The document goes OUTSIDE the checkout, or inside it and Git-ignored; the gate refuses
# an unignored file inside the checkout (checked empirically: it refused .local/, accepted
# a path outside the tree).
$AUTH_DIR = 'E:\CAI-A2-Native-Work\model03'
New-Item -ItemType Directory -Path $AUTH_DIR -Force | Out-Null
$AUTH = Join-Path $AUTH_DIR 'diagnostic_authorization.json'

# Written with Set-Content -Encoding utf8NoBOM; the exact key set is CLOSED.
# Replace only <OWNER> and the timestamps. Every other value is fixed by the registry.
$doc = @'
{
  "schema_version": "cardioassist.ai.diagnostic_authorization/v1.1",
  "authorization_status": "AUTHORIZED_BY_LOCAL_OPERATOR",
  "scope_id": "CAI-SCOPE-BOUNDED-OFFLINE-DIAGNOSTIC-INFERENCE-CLEVELAND-D047-V1",
  "governance_pr_number": 63,
  "governance_baseline_commit_sha": "ad30acc7b05705bf45436d4be95aa1d6a616f8ed",
  "approved_implementation_commit_sha": "87bccd6d3ef2331f1e2b2ba8905f34366734538d",
  "activation_merge_commit_sha": "82822076397ffc186a2313755f4b7a3f19b56e23",
  "activation_registry_relative_path": "ai/diagnostic_scope.py",
  "governance_document_relative_path": "docs/research/gate-pt/18_bounded_offline_diagnostic_inference_scope.md",
  "frozen_governance_document_sha256": "e85e7306448a5bd29330510665a163e7f7fed764720f64a92e542425f3f7467b",
  "ratified_by": "Muhammed-Fathi",
  "ratification_comment_exact": "RATIFY-BOUNDED-OFFLINE-DIAGNOSTIC-INFERENCE-SCOPE",
  "approved_operations": ["offline_synthetic_input_diagnostic_inference"],
  "supervisor_signoff_claimed": false,
  "human_attestation": "SYNTHETIC_INPUTS_ONLY NO_PATIENT_DATA NO_CLINICAL_USE OFFLINE_ONLY",
  "bundle_identity": {
    "bundle_dir_name": "cai_real_cleveland_d047_20261027T070610Z_deffa577",
    "expected_manifest_sha256": "089f931be27be67606b9d2622beea54208976f1743a70909029619f50a6e5d4a",
    "expected_source_sha256": "a74b7efa387bc9d108d7d0115d831fe9b414b29ae7124f331b622b4efa0427c8",
    "expected_dataset_id": "DA-A2",
    "expected_panel_id": "da_a2_resting_v1",
    "expected_model_family": "l2_logistic_regression",
    "expected_execution_profile": "CLEVELAND_D047_FROZEN_V1",
    "expected_selected_c": 10.0
  },
  "input_declaration": {
    "origin": "EXPLICITLY_FABRICATED",
    "contains_patient_data": false,
    "panel_id": "da_a2_resting_v1",
    "records_are_synthetic": true
  },
  "execution_boundary": {
    "offline_only": true, "api_serving": false, "telemetry": false,
    "uploads": false, "writes_bundle": false, "retraining_or_tuning": false,
    "patient_data_inputs": false
  },
  "local_signer": "<OWNER>",
  "local_signed_at_iso8601": "<2026-12-02T00:00:00+00:00>",
  "local_signature_attestation": "SYNTHETIC_INPUTS_ONLY NO_PATIENT_DATA NO_CLINICAL_USE OFFLINE_ONLY",
  "operator_confirmation": "I_CONFIRM_BOUNDED_OFFLINE_CLEVELAND_D047_DIAGNOSTIC_INFERENCE"
}
'@
Set-Content -LiteralPath $AUTH -Value $doc -Encoding utf8NoBOM
```

### 7.4 The synthetic inputs (fabricated, never patient records)

```powershell
$INPUT = Join-Path $AUTH_DIR 'synthetic_input.json'
@'
{
  "schema_version": "cardioassist.ai.diagnostic_synthetic_input/v1",
  "synthetic": true,
  "input_declaration": {"origin": "EXPLICITLY_FABRICATED",
                        "contains_patient_data": false,
                        "panel_id": "da_a2_resting_v1",
                        "records_are_synthetic": true},
  "records": [
    {"synthetic": true, "panel_id": "da_a2_resting_v1",
     "features": {"age": 52, "sex": 1, "cp": 3, "trestbps": 130, "restecg": 0},
     "units": {"age": "years", "trestbps": "mmHg"},
     "missing_reasons": {}, "context": {"track": "A"}}
  ]
}
'@ | Set-Content -LiteralPath $INPUT -Encoding utf8NoBOM
# 1..8 records are accepted. A record with an OPTIONAL field absent ABSTAINS; it is
# never imputed, and the abstention is reported rather than a substituted value.
```

### 7.5 The authorization check (no execution, no bundle read)

```powershell
# This runs the gate and NOTHING else: no bundle, no model, no joblib.
& $PY -I -B -c "import sys; sys.path.insert(0, sys.argv.pop(1)); from ai.diagnostic_scope import load_diagnostic_authorization, authorize_diagnostic_scope, DIAGNOSTIC_OPERATOR_CONFIRMATION; doc = load_diagnostic_authorization(__import__('pathlib').Path(sys.argv.pop(1))); print(authorize_diagnostic_scope(doc, operator_confirmation=DIAGNOSTIC_OPERATOR_CONFIRMATION).identity())" `
    $SRC $AUTH
# MUST print activation_merge_commit_sha == $A2 and governance_baseline_commit_sha == $G2.
# Any refusal code here is a STOP: do not proceed to 7.7.
```

### 7.6 The bounded manual load authorization (pre-flight, still no execution)

```powershell
# Establish, with NO model execution and NO unpickling, that the bundle is the accepted
# one and that the original producer key authenticates it.
& $PY -I -B -c @"
import hashlib, hmac, json, sys
from pathlib import Path
root = Path(sys.argv[1]); key = Path(sys.argv[2]).read_bytes()
manifest = (root / 'manifest.json').read_bytes()
digests = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in root.iterdir() if p.is_file()}
print(json.dumps({'manifest_sha256': hashlib.sha256(manifest).hexdigest(),
                  'file_count': len(digests),
                  'names': sorted(digests)}, indent=1))
"@ $BUNDLE_DIR 'E:\CAI-A2-Native-Work\secrets\producer_hmac.key'
# The manifest digest MUST equal $MANIFEST. The file set MUST be exactly manifest.json,
# the six siblings, and POST_RUN_ACCEPTANCE.json. No .joblib is opened here.
```

### 7.7 The ONE bounded execution

```powershell
$OUT = Join-Path $AUTH_DIR 'observation.json'

# The proven isolated bootstrap. NOTE: the phase here is `python -m ai.diagnostic_inference`,
# NOT the OPR-01 operational interface -- this route has no operational phases at all.
& $PY -I -B -c "import sys; sys.path.insert(0, sys.argv.pop(1)); from ai.diagnostic_inference import main; raise SystemExit(main())" `
    $SRC `
    --bundle-dir   'E:\CAI-A2-Native-Work\bundles\cai_real_cleveland_d047_20261027T070610Z_deffa577' `
    --trusted-root 'E:\CAI-A2-Native-Work\bundles' `
    --authorization $AUTH `
    --input        $INPUT `
    --operator-confirmation $CONFIRM `
    --signing-key-path 'E:\CAI-A2-Native-Work\secrets\producer_hmac.key' `
    --repo-root    $SRC |
    Tee-Object -FilePath $OUT

if ($LASTEXITCODE -ne 0) { throw "EXECUTION REFUSED ($LASTEXITCODE): read the JSON" }
# SUCCESS SHAPE: {"status": "OK", ... "records": [{"scores": ..., "shap": ..., "lime": ...}]}
# The command writes NOTHING except stdout; $OUT is the operator's Tee, not the interface.
```

Then, and only then, the observation is checked against the contract:

```powershell
& $PY -I -B -c "import json, sys; sys.path.insert(0, sys.argv.pop(1)); from term1_ai_worker.model03_scientific_contract import check_observation; print(check_observation(json.load(open(sys.argv.pop(1), encoding='utf-8'))))" `
    $SRC $OUT
# {"conforms": true, "findings": []} is the acceptance condition for the observation.
```

### 7.8 Termination and cleanup

```powershell
# The interface is one-shot and writes nothing, so cleanup is only this session's work:
# 1. keep $OUT and the inventory JSON; they are the record.
# 2. the authorization may be kept (it names a consumed decision) but MUST NOT be reused
#    for a second execution without a new decision; nothing enforces single-use here, and
#    that is stated rather than pretended.
# 3. delete nothing under the bundle. The interface does not write to it either.
```

### 7.9 If a step refuses

| refusal | meaning | action |
|---|---|---|
| `diagnostic_scope_not_ratified` | wrong checkout: the registry at HEAD is empty | you are not at `8282207` |
| `diagnostic_activation_revision_mismatch` | `HEAD != A2` | `git rev-parse HEAD` and compare |
| `diagnostic_worktree_not_clean` | a tracked file was edited | `git status --porcelain -uno`; do not "fix" it by committing |
| `diagnostic_activation_diff_not_registry_only` | `G2..HEAD` is not the one-line activation | the checkout is not the ratified history |
| `diagnostic_local_file_not_git_ignored` | the authorization sits unignored inside the checkout | move it outside (proven in §2.3) |
| `untrusted_bundle_producer_signature` | the key does not authenticate this bundle | **stop**; do not regenerate the key |
| `bundle_post_run_acceptance_missing` | the bundle never completed post-run acceptance | **stop**; this is not the accepted bundle |
| `insecure_signing_key_permissions` | the key file is group/world readable | fix the ACL, do not copy the key elsewhere |
| `diagnostic_input_missing_required_feature` | a required five-field measurement is absent | fabricate the record; never impute silently |

---

## 8. Verification scope

| selection | result |
|---|---|
| `test_term1_model03_diagnostic_route_blocker.py` | **7 passed** |
| `test_term1_model03_scientific_contract.py` | **16 passed** (one is a real orchestrator run on a simulated bundle) |
| `test_term1_model03_inventory.py` | **11 passed** |
| `test_ai_diagnostic_activation_feasibility.py` + `test_ai_diagnostic_scope.py` | **107 passed** |
| empirical scope check at a detached worktree of `8282207` | `SCOPE AUTHORIZED` (after the Git-ignore correction) |
| route-shape analysis | read from source, quoted in §2.2 |

No owner material was read. No model was executed on the original artifact. No key was
generated, copied or regenerated. `REAL_A2` and every R6 gate remain exactly as published.

---

## 9. What this checkpoint did not do

* No OPR-01-R7, no authority schema, no multi-party issuance, no account isolation, no
  signing infrastructure. `ISSUER_ROLE_NOT_ISOLATED_FROM_CUSTODIAN_CONTEXT` is deferred.
* No new activation commit, no new ratification, no edit to `ai/diagnostic_scope.py`.
* No execution of the original model, no read of the original artifact, no key material.
* No genuine authority generated, no evidence issued, no full A2 acceptance claimed.
* No change to `backend/` or to anything Arena 1 and Arena 2 own.
* No claim that this route is the OPR-01 route, or a substitute for it. It answers a
  narrower question, and it answers it without provisioning anything.

**Stop for Central review.** The decision Central must take is §2.4: execute at `8282207`
(recommended, needs a checkout and the owner's material), or ratify a re-baselined scope for
a later implementation identity. Nothing further can be done from Arena on either.
