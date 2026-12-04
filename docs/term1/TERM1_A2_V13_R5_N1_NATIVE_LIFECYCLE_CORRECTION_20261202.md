# TERM1 A2 — V13-R5: N1 native workspace and authorization-lifecycle correction

**Status:** BOUNDED CORRECTION — owner re-execution required for N1 acceptance
**Branch:** `arena/b7a7d9ec-cardioassist-ai`
**Base:** V13-R4 `99480971306079bd3c5624da8d07a2f39b98b3fd` (tree `c3b7c2bb929aadaee08aa957f8b87375e7ec9b5e`)
**Date:** 2026-12-02

```
ACTUAL_NATIVE_V13_R4              = 14_OF_15
ACTUAL_NATIVE_N3                  = OBSERVED_PASS_AT_V13_R4
ACTUAL_NATIVE_V13_R5_ACCEPTANCE   = REQUIRES_OWNER_EXECUTION
FULL_NATIVE_CAMPAIGN_ACCEPTANCE   = NOT_ESTABLISHED
OLD_OWNER_N1_STATE                = PRESERVED
OLD_OWNER_N1_EVIDENCE             = PRESERVED
REAL_A2                           = NOT_RUN
MERGE                             = HOLD
```

---

## 1. What the owner's V13-R4 execution established

For the first time, **all fifteen controls executed** on the actual Windows host:

| fact | value |
|---|---|
| controls / passed / failed / not_claimed | `15 / 14 / 1 / 0` |
| `CAMPAIGN_EXIT_CODE` | `1` |
| `fully_passed` | `false` |
| `PREVIOUS_EVIDENCE` | `5_OF_5` |
| `WORKTREE` | `UNCHANGED_CLEAN` |
| report | `…\native-v13r4-a481c06712e6.json`, SHA256 `A5D171D9…BD2` |

**N3 was an actual PASS** — `classification=EXECUTED_PASS`,
`observed=job_object_kill_on_close_observed`, `child_active_before_close=true`,
`child_exited_after_close=true`, `direct_termination_evidence=true`,
`measured_by=kernel_wait_after_job_handle_close`. The positive leg reported
`execution_mode=NATIVE_PROTECTED_SESSION`, `measured_custody=NATIVE_HANDLE_PINNED`,
`decision=COMMITTED`. That result is **not** re-derived, re-simulated or re-claimed here;
it is carried forward as recorded.

**The single failure was N1**, with `observed: "invalid_workspace_parent_path"` and an
empty detail. N11 reported `PINNED_HOST_DOWNGRADE_NOT_EXERCISABLE`, which is preserved
verbatim: no off-pin execution is claimed anywhere in this packet.

Two nulls in the owner's V13-R4 evidence stay null and are **not** turned into facts:
`job_kill_on_close_configured=null`, `containment_enforced=null`.

---

## 2. F01 — N1's workspace parent did not exist

### The defect

`_n1_tamper_manifest_fresh_session` handed `root / "work"` to
`native.execute_empirical_native_leg` and **never created it**. The accepted guard
`windows_stage_security.verify_ntfs_volume_and_ancestors` (line 1641) requires `p.exists()`
as its very first clause:

```python
p = Path(target_parent)
if (not p.is_absolute() or p.drive.startswith("\\\\") or ".." in p.parts
        or any(part.endswith((" ", ".")) for part in p.parts[1:])
        or not p.exists()):                      # <-- the clause N1 tripped
    raise ProtectedStagingError("invalid_workspace_parent_path", ...)
```

The owner's own inspection recorded `N1_ROOT_EXISTS=True`, `N1_WORK_EXISTS=False` — the
root N1 built was there, the workspace parent it pointed at was not.

This is also why **only N1 failed**: `empirical_runner.run_empirical_native_session` calls
`work.mkdir(parents=True, exist_ok=True)` for the positive leg, so the positive leg always
had a directory. N1 drove the native leg directly and skipped that step.

### The correction

`_n1_workspace_parent()` creates `<campaign root>/n1/work` with
`mkdir(parents=True, exist_ok=True)` **before** the native call. Nothing in the guard was
weakened: the session still runs the real NTFS volume check, the real reparse-point walk
over every ancestor, the real `_assert_workspace_outside_repo` containment check and the
real handle pinning against this directory. What changed is that the path N1 offers now
exists, which is the guard's documented precondition.

`exist_ok=True` is deliberate: a retried N1 reuses the parent it made instead of failing
on its own earlier success. Freshness is unaffected — it is the nonce-named
`cai_a1_stage_*` run root the accepted session creates **inside** this parent, which the
session owns.

**Reproduced** (`test_t01_the_previous_implementation_fails_this_exact_assertion`): the
uncreated `root/"work"` is handed to the production `verify_ntfs_volume_and_ancestors`
with only the Win32 surface substituted, and it refuses with the owner's exact code.
**Fixed** (`test_t02_the_guard_still_passes_once_the_open_workspace_parent_exists`): the
same production function accepts the directory N1 now creates.

---

## 3. F02 — the authorization never reached a terminal decision

### The defect

`_burn_independent_authorization` was reached **only after** `_require_worker_refusal` had
validated the refusal. Any failure before that point — the workspace check, the spec
build, staging, the launch, the report check — skipped the terminal decision entirely.
That is exactly what the owner's state shows:

```
E:\CAI-A2-Native-Work\run-v13r4-a481c06712e6\n1\state\consumption_state.json
  SHA256 6390C1DCAEB5EB0CC353B83DE5FC29D57041F679534BD228343D59FC7135F082
  HIGH_WATER=0   RESERVED_COUNT=1   CONSUMED_COUNT=0
  completion_ledger.json at both inspected paths: EXISTS=False
```

A live reservation, spent, with no record of what spent it.

There was a second, independent defect in the same code: the ledger's directory. The
consumption state lives in `<campaign root>/n1/state` (`_campaign_state(root)` is
`root/"state"`), while the `CompletionSite` was given `root/"n1"`. Since `root` here is
itself `<campaign root>/n1`, the ledger was written at
`<campaign root>/n1/n1/completion_ledger.json` — one level deeper than the state it
describes, and absent from `n1/state/completion_ledger.json`, which is the path anyone
would inspect. **Documented location:** `<campaign root>/n1/state/completion_ledger.json`,
beside `<campaign root>/n1/state/consumption_state.json`.

### The correction

* The `CompletionSite` is constructed **immediately after** the reservation, and its
  `finish(executed=False, …)` runs from a single bounded `finally` that encloses the
  workspace creation, the spec, the tamper, the launch and the report validation. It runs
  on an intended refusal **and** on an unexpected failure.
* `_burn_independent_authorization` now takes the pre-built site instead of minting it, so
  there is no path on which a reservation exists without a decision site.
* The site's `state_dir` is `<campaign root>/n1/state` — the same directory as the
  consumption state — declared once as `N1_STATE_DIR_NAME` and reported to the operator as
  the constant `N1_LEDGER_PATH_NOTE`, never as an absolute path.
* The decision is **read back** from the durable ledger through a fresh handle
  (`_n1_terminal_from_ledger`): `decision`, `phase`, `reason`, `executed`,
  `executor_ran`, `evidence_validated`, `consumed`, `still_reserved`, `consistent`,
  `problems`, `ledger_entries`, `ledger_digest`. The call is not the evidence.
* A **second** terminal write is impossible and is proven so: `CompletionSite.finish`
  raises `already_burned` on the second call, and that is asserted.
* The **original failure is never replaced**. If the burn itself fails, the burn error is
  *attached* to the in-flight exception rather than raised from the `finally` — raising
  there would have hidden the real cause, which is the "misleading expected-refusal" trap
  in its other form.
* N1's state is **segregated** from the positive leg: a separate consumption state
  (`<campaign root>/n1/state`), a separate ledger, a separate high-water mark. The
  positive leg's position is snapshotted from `base/state` before N1 runs and compared
  afterwards.
* A refusal that is not the expected one — a missing workspace, a generic staging error,
  an unrelated exception, an arbitrary nonzero exit — **never** counts as N1 acceptance.
  `_n1_refusal_transport` names the shape (`exit_zero`, `unexpected_code`,
  `no_observable_code`, `expected_refusal_observed`) and only the last is accepted.

### The owner's failed reservation is untouched

The V13-R4 N1 reservation (`6390C1DC…F082`) is **historical defect evidence**. It was not
consumed, burned retroactively, reconciled, deleted, edited, reused, or given a
manufactured terminal decision. The corrected lifecycle is demonstrated on a **fresh
independent fabricated authorization**, which is what the campaign does every run.

---

## 4. F03 — the refusal transport, verified end to end

### Where the production refusal comes from

| location | role |
|---|---|
| `a2_seam_native_runner.worker_entry` (~L1160) | the **worker program** compares the staged manifest's SHA-256 with the digest the spec names (`hmac.compare_digest`) and raises `NativeRunnerRefusal("anchor_manifest_digest_mismatch")` |
| `a2_seam_native_runner.build_a2_launcher` `_launcher` (~L1366) | the **launcher** re-proves the staged manifest bytes against the spec's `anchor_manifest_sha256` before the worker is created and raises the same code |
| `windows_protected_staging.execute_protected_stage_session` (step 5–6) | an error raised inside the caller's staged program becomes `ProtectedStagingError("worker_process_nonzero_exit", …)` whose `diagnostics["failure_code"]` is that exact worker code |
| `empirical_campaign._n1_refusal_transport` | reads the code from those two production channels and accepts only the expected one |

### What the control now asserts

* The tampered manifest changes the serialized bytes, while `operative["anchor_manifest_sha256"]`
  keeps the untampered digest; the campaign refuses if the tamper failed to change the
  digest.
* The refusal is read from the transport the production mechanism actually used
  (`code_source`: `worker_report` or `launcher_diagnostics`), never reconstructed.
* A bare nonzero exit is **not** acceptance (`nonzero_exit_alone_is_not_acceptance: true`).
* The campaign module contains **no** `raise` of `anchor_manifest_digest_mismatch`
  (`test_t03_the_mismatch_is_raised_by_production_source_not_by_the_campaign`), so N1 can
  never be passed by raising its own expected code.

### Where N1 stops, stated exactly

On the native path the launcher's staged-digest gate refuses **before any worker process
is created**. The durable ledger therefore records the burn at phase `spec_built` with
`executor_ran: false`, which is the honest reading: the tampered manifest was rejected by
the production gate, and no worker executed. N1's PASS is a statement about the gate
rejecting a tampered anchor manifest — **not** a claim that a worker process ran and
refused.

---

## 5. F04 — the focused regressions (T01–T12)

`tests/experiments/test_term1_a2_v13r5_n1_native_lifecycle.py` — **26 tests**, driving the
real orchestration:

| test | asserts |
|---|---|
| T01 | the workspace parent exists **at the moment** the native entry is called, and lies inside the campaign root |
| T02 | the previous implementation fails this exact assertion (production guard, `invalid_workspace_parent_path`) and the guard still passes once the directory exists |
| T03 | the exact `anchor_manifest_digest_mismatch`; the code originates in production source; an unrelated failure is **not** accepted; a nonzero exit without a code is **not** accepted |
| T04 | BURNED / `consumed True` / `still_reserved False` from the durable ledger **and** the state file; the burn is recorded exactly once (a second `finish` raises `already_burned`) |
| T05 | an unexpected workspace **and** an unexpected staging failure each burn exactly once and preserve their **own** code; a failing burn cannot mask the original error |
| T06 | a report-validation failure burns and does **not** pass; the accepted session's `failure_code` **is** a production transport and is accepted when it carries the expected code |
| T07 | `n1/state/completion_ledger.json` beside `consumption_state.json`; the `n1/n1` drift is rejected **and reproduced** as the old defect |
| T08 | the positive leg's ledger and state are byte-identical before/after N1; standalone N1 claims nothing about a positive leg |
| T09 | the portable N1 still passes, and leaves one durable BURN |
| T10 | the connected native campaign keeps `15/15` with every distinct classification; a failing N1 is diagnosable and carries its burn into the report |
| T11 | the V13-R4 N3 production suite is still collected (≥20 tests) and N3's gate is unchanged |
| T12 | no forbidden field, no credential, no absolute path, no traceback in the N1 detail or the campaign report |

### The tests are known to bite

Each correction was disabled in turn and the suite re-run:

| mutation | result |
|---|---|
| F01 — `_n1_workspace_parent` stops creating the directory | **T01 fails**: `the workspace parent did not exist at entry` |
| F02 — burn only after the refusal is validated | **6 fail** (T04 ×2, T05 ×2, T06 ×2) |
| F03 — accept any nonzero exit as the refusal | **T03 + T06 fail** |
| ledger — restore the nested `root/n1` location | **T07 ×2 fail** |

---

## 6. Focused verification (Linux — contract evidence only)

```
V13-R5 N1 lifecycle (new)                                   26 passed
V13-R1 connected CLI (.main(), end to end)                  49 passed
V13-R4 N3 production primitives                             23 passed
V13-R4 static analysis                                     27 passed
V13-R4 refusal diagnostics                                 12 passed
                                    focused total           137 passed

campaign / seam-connected / issuance / native-runner       193 passed
```

Static analysis (`tools/undefined_names.py`) over all **46** production modules: **0
findings**. `REACHABLE_MODULES` remains the 22 modules V13-R4 established.

These are Linux results. They are **contract evidence**: they show the production code
takes the right path, not that the owner's Windows host passes.

### Portable preservation campaign (the actual CLI)

```
python -m term1_ai_worker.empirical_campaign --mode portable \
       --root <campaign_root> --report <report_path>

EXIT_CODE = 0
counts    = {controls: 15, passed: 14, failed: 0, not_claimed: 1}
fully_passed = false        no_required_control_failed = true
N3        = REQUIRES_NATIVE_WINDOWS (not claimed, and says so)
report    = 15153 bytes
            SHA256 2fe76839304be47f8e731429fc0d234f78a371a112d145bf9d1020973f0f522a
```

Identical to V13-R4's portable campaign on every control (`15/14/0/1`, same
classifications, same observed codes, N3 not claimed, `OFF_PIN_DOWNGRADED`). Only N1's
detail gained fields — it now carries the refusal transport, the workspace facts, the
durable terminal decision and the positive-leg comparison.

Evidence artifacts:

* `docs/term1/evidence/TERM1_A2_V13R5_CAMPAIGN_PORTABLE_20261202.json`
  (15752 B, SHA256 `d37a6854c69e989aa5c70358c4a03e7986547ba65d858faf8e64f1601964a500`)
* `docs/term1/evidence/TERM1_A2_V13R5_CAMPAIGN_PORTABLE_SUMMARY_20261202.json`
  (3843 B, SHA256 `c3e944815006cddc6679d4e970868cf23b0e393d7a7db2d2cd2b9faa25f8476b`)

V13-R4's own evidence is preserved unchanged
(`TERM1_A2_V13R4_CAMPAIGN_PORTABLE_20261202.json`, SHA256 `3874B548…6058`).

---

## 7. Owner-supplied evidence anchors (immutable; not independently accessed)

This environment is Linux and did **not** access the owner's Windows filesystem. Every
hash and count below is owner-supplied and is reproduced here as an anchor only.

| item | SHA256 |
|---|---|
| V13-R2 attempt 1 — completion ledger | `FE2B4A50093F2AED0CC8F00F62A16260814D1E7EA5E254B0AE7765E5ADA1E455` |
| V13-R2 attempt 1 — consumption state | `5B2D20485160C55B9A770186517E0603FBA57E0E2D51290700B1C6730A3B905A` |
| V13-R2 attempt 2 — completion ledger | `F7425A10593AE563DE2D21390E754461BC7EB44E7479FB05F8F0280FB291A7D9` |
| V13-R2 attempt 2 — consumption state | `2D4881638461ACDDBE3D79319AEBCE8B10136A62A0D687A0B1AECBC564F2E959` |
| V13-R3 — campaign report | `E6431A0A871FD468C125B36BB46461A88C5591BC2A44E59DAD2865FC0444F572` |
| V13-R4 — campaign report | `A5D171D9264B742A30274EB7C7F48CA791BD8AA9E5214D89AAE74F6B9FB42BD2` |
| V13-R4 — failed N1 consumption state | `6390C1DCAEB5EB0CC353B83DE5FC29D57041F679534BD228343D59FC7135F082` |

The two V13-R2 attempts failed for reasons closed before V13-R3 and are carried forward
only as historical anchors; they are not re-litigated here.

---

## 8. Changed paths

| path | change |
|---|---|
| `term1_ai_worker/empirical_campaign.py` | F01 workspace creation; F02 completion site moved to the reservation and the ledger placed beside the state; F03 refusal transport; `_observed_pass` carries a burn into a failing control |
| `tests/experiments/test_term1_a2_v13r5_n1_native_lifecycle.py` | **new** — T01–T12, 26 tests |
| `docs/term1/TERM1_A2_V13_R5_N1_NATIVE_LIFECYCLE_CORRECTION_20261202.md` | **new** — this packet |
| `docs/term1/evidence/TERM1_A2_V13R5_CAMPAIGN_PORTABLE_20261202.json` | **new** — portable campaign report, sanitized |
| `docs/term1/evidence/TERM1_A2_V13R5_CAMPAIGN_PORTABLE_SUMMARY_20261202.json` | **new** — the summary the coordination packet quotes |

No other production module was modified. `windows_stage_security`,
`windows_protected_staging`, `a2_seam_native_runner`, `empirical_ledger`,
`empirical_runner`, `empirical_candidate` and `n3_kill_on_close` are **untouched**: the
guards, the ledger and the N3 primitives are exactly as V13-R4 published them.

---

## 9. Governance

Arena 1, Arena 2, `main`, the accepted V8 security invariants, the original model, the
dataset, the backend, the database and all previous evidence are untouched. No runtime
rebuild, no new dependency, no account recreation, no credential reset, no elevation, no
modification of an existing campaign root, no original-artifact execution, no genuine
authority provisioning, no genuine evidence issuance, no A3/B/C3 activation, no merge.

The credential reaches the campaign only through the non-echoing `getpass` prompt; it is
refused by name on argv and in the environment. The V13-R4 campaign root
(`E:\CAI-A2-Native-Work\run-v13r4-a481c06712e6`) and its report were **not** modified,
renamed, re-read for execution, or repaired.

---

## 10. The owner command (fresh candidate worktree, fresh root)

Same bootstrap, same standalone interpreter, same restricted account, same workspace. Only
the candidate worktree (a **new** one), the campaign root and the report are new.

```powershell
Set-Location -LiteralPath "<the V13-R5 candidate worktree>"          # NEW worktree
$Runtime = "E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe"   # unchanged
$Repo    = (Get-Location).Path
$Root    = "E:\CAI-A2-Native-Work\v13r5-20261202a"                  # FRESH root
$Report  = "E:\CAI-A2-Native-Work\v13r5-native-campaign-20261202a.json"

# 0. identity: this candidate must be the published commit, and the tree must be clean
git rev-parse HEAD
git rev-parse "HEAD^{tree}"
git status --porcelain          # must print nothing

# 1. read-only readiness: creates nothing, asks for no credential
& $Runtime -I -B -c "import sys; sys.path.insert(0,sys.argv.pop(1)); from term1_ai_worker.empirical_campaign import main; raise SystemExit(main())" $Repo --probe-only --worker-account ".\cai-a1-stage-worker" --worker-python $Runtime --workspace "E:\CAI-A2-Native-Work"

# 2. ONE native invocation of the fabricated campaign
& $Runtime -I -B -c "import sys; sys.path.insert(0,sys.argv.pop(1)); from term1_ai_worker.empirical_campaign import main; raise SystemExit(main())" $Repo --mode native --worker-account ".\cai-a1-stage-worker" --custodian "$env:USERDOMAIN\$env:USERNAME" --worker-python $Runtime --workspace "E:\CAI-A2-Native-Work" --root $Root --report $Report

# 3. keep the artifact whatever the exit code
Write-Host "CAMPAIGN_EXIT_CODE=$LASTEXITCODE"
if (Test-Path -LiteralPath $Report) { Get-FileHash -LiteralPath $Report -Algorithm SHA256 }
```

The credential is typed at the non-echoing prompt. A failed campaign has BURNED its
authorization by design: re-run with a **new** `--root`.

### What the success report must contain

* `counts.not_claimed == 0`, `counts.failed == 0`, `fully_passed == true`;
* `controls[N1].passed == true`, with
  `detail.worker_refusal == "anchor_manifest_digest_mismatch"`,
  `detail.refusal_transport.status == "expected_refusal_observed"`,
  `detail.workspace_parent_created_before_entry == true`,
  `detail.workspace_parent_inside_campaign_root == true`;
* `controls[N1].detail.independent_terminal_state` with `decision == "BURNED"`,
  `consumed == true`, `still_reserved == false`, `consistent == true`,
  `ledger_path == "<campaign_root>/n1/state/completion_ledger.json"`;
* `controls[N1].detail.positive_leg_unchanged.verified == true` with
  `high_water_before == high_water_after`;
* `controls[N3].classification == "EXECUTED_PASS"` with
  `detail.direct_termination_evidence: true` (expected to reproduce V13-R4);
* `terminal_state.ledger_decision == "COMMITTED"`, `consistent: true`.

### What to inspect if N1 fails again

Two files, both inside the fresh campaign root:

```
<root>\n1\state\consumption_state.json     # must show the N1 id in "consumed",
                                           # and NOT in "reserved"
<root>\n1\state\completion_ledger.json     # must exist, with ONE entry: BURNED,
                                           # and a "phase" naming how far it got
```

If the ledger is present and the state shows the id consumed, the lifecycle worked and the
failure is about the refusal itself — `refusal_transport.status` says which shape. If the
ledger is absent again, report the `failure_phase`, `current_control` and
`refusal.diagnostic` from the refusal report; do **not** re-run against the same root.

---

## 11. What this packet does not claim

* It does not claim N1 passes on Windows. That is `REQUIRES_OWNER_EXECUTION`.
* It does not claim 15/15. The actual native result is `14_OF_15`.
* It does not re-derive, simulate or re-claim N3's actual native PASS, and it does not
  turn N11's `PINNED_HOST_DOWNGRADE_NOT_EXERCISABLE` into an off-pin execution claim.
* It does not treat `job_kill_on_close_configured=null` or `containment_enforced=null` as
  established facts.
* It does not claim this Linux environment accessed the owner's Windows filesystem.
* It does not claim N1 acceptance because an authorization was burned: the burn is a
  *consequence* of the control, and its shape (`BURNED`, `executor_ran: false`, phase
  `spec_built`) is reported rather than glossed.

```
ACTUAL_NATIVE_V13_R4              = 14_OF_15
ACTUAL_NATIVE_N3                  = OBSERVED_PASS_AT_V13_R4
ACTUAL_NATIVE_V13_R5_ACCEPTANCE   = REQUIRES_OWNER_EXECUTION
FULL_NATIVE_CAMPAIGN_ACCEPTANCE   = NOT_ESTABLISHED
OLD_OWNER_N1_STATE                = PRESERVED
OLD_OWNER_N1_EVIDENCE             = PRESERVED
REAL_A2 = NOT_RUN
MERGE   = HOLD
```
