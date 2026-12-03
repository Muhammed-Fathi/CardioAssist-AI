# TERM1 A2 — V13-R3: the ACTUAL Windows execution contract

**Status:** BOUNDED CORRECTION PUBLISHED — owner execution still required
**Branch:** `arena/b7a7d9ec-cardioassist-ai`
**Base:** V13-R2 `8e1777efbfb2697064c4cfc67c53d5ffc93b5a5d` (tree `34769033ebab4daf6716ca44f51fbdc6477fffaf`)
**Date:** 2026-12-02

```
ACTUAL_NATIVE_WINDOWS_ACCEPTANCE = REQUIRES_OWNER_EXECUTION
REAL_A2                          = NOT_RUN
GENUINE_AUTHORITY_PROVISIONING   = NOT_AUTHORIZED
GENUINE_EVIDENCE_ISSUANCE        = NOT_AUTHORIZED
MERGE                            = HOLD
```

This correction repairs the **actual defect the owner's Windows execution observed**. It
does not redesign the architecture, does not expand the authorized scope, does not touch
the accepted V8 primitives, and does not re-run an unrelated full regression.

---

## 1. What actually happened on the owner's host

Both V13-R2 attempts are recorded verbatim in
`TERM1_A2_V13_R2_BOUNDED_CONTRACT_RECONCILIATION_20261202.md` §1:

| attempt | outcome |
| --- | --- |
| 1 | `split_windows_account_spec` refused the owner's account spec; ledger `BURNED @ spec_built`, `EXECUTED=False`, `HIGH_WATER=0` |
| 2 | the protected session **executed**; the run then died at `empirical_campaign.py:1284 → :348 → :260 → empirical_runner.py:1042 → :1199 _measured_custody → empirical_declaration.py:104 custody_from_session` with `DeclarationRefusal: execution_declaration_invalid`; `CAMPAIGN_EXIT_CODE=1`, `REPORT_EXISTS=False` |

The V13-R2 candidate therefore had three separate faults, and only the first was visible in
the packet:

1. **F01 — the consumer read a field the producer never publishes.** `custody_from_session`
   required `session["custody_class"]`. `execute_protected_stage_session` has never
   published that key: it publishes *measurements* (`stage_protection`,
   `resource_and_cleanup`, `report_transport`, `post_worker_custodian_verification`,
   `worker_execution`). The only thing that ever supplied `custody_class` was the **test
   double**, so the published "contract" had been verified against itself.
2. **F03 — the terminal decision was taken before the mandatory evidence existed.** The
   completion site's `finish()` ran in a `finally`, and the report identity, the measured
   custody and the execution declaration were built *after* it. A run whose declaration
   could never be built still committed its authorization.
3. **F04 — a failure left nothing behind.** `main` caught only `CampaignRefusal`; anything
   else escaped as a traceback, so the owner had no sanitized artifact to send.

---

## 2. F01 — native custody is derived, never labelled

**Changed:** `term1_ai_worker/empirical_declaration.py` (new adapter; the validator is
untouched).

`native_custody_measurement(session=...)` is a narrow empirical adapter over the accepted
producer's published blocks. `execute_protected_stage_session`, the V8 staging primitives
and the Windows security helpers are **not modified**.

The gate order, each step a refusal code of its own:

| # | requirement (all from the session's own measurements) | refusal code |
| --- | --- | --- |
| 1 | all nine `SESSION_CUSTODY_BLOCKS` present | `native_custody_blocks_absent` |
| 2 | `report_kind == "caller_staged_program"` | `native_custody_blocks_absent` |
| 3 | no simulation label in **either** label field | `native_custody_labelled_simulated` |
| 4 | the eight `stage_protection` clauses `is True` | `native_custody_stage_unprotected` |
| 5 | `custodian_and_worker_distinct_sids is True` | `native_custody_identity_not_distinct` |
| 6 | `pinned_handles_opened` int > 0 and `open_handles_remaining` int | `native_custody_handle_pinning_unmeasured` |
| 7 | transport source `protected_worker_io` on **both** the report transport and the contract's copy; `report_present`; raw bytes are `bytes`; **both claimed digests equal the locally recomputed one** | `native_custody_report_transport_unbound` |
| 8 | the five `post_worker_custodian_verification` clauses `is True` | `native_custody_post_check_unverified` |
| 9 | `created_suspended`, `job_bound`, `job_bound_before_resume`, `descendants_terminated_verified`, `active_job_processes_remaining == 0`, int `worker_pid` | `native_custody_worker_not_contained` |

Success returns

```json
{"custody_class": "NATIVE_HANDLE_PINNED",
 "basis": "accepted_protected_session_measurement",
 "measured": {"stage_protection_clauses": 8, "pinned_handles_opened": …,
              "open_handles_remaining": …, "report_bytes_sha256": …,
              "worker_pid": …, "post_worker_clauses": 5}}
```

`custody_from_session` in **native** mode now ignores any `custody_class` label entirely
(a labelled session refuses), and in **portable** mode it keeps its own reader while
refusing a portable session that claims native custody
(`execution_custody_mode_contradiction`). A portable execution therefore stays ineligible
for native custody by construction, not by convention.

**Never consulted:** `sys.platform`, `execution_mode`, `test_only`, `status`. `status =
"PASS"` is a consequence of the session completing, not a measurement of custody.

---

## 3. F02 — the producer-consumer contract, for the real Windows session return

The fixture was the defect: `ProtectedSessionDouble` returned a dict with a
`custody_class` key that **no producer ever returns**. It has been replaced by the actual
caller-staged-program return, asserted against the producer's own source.

**Direct contract matrix** (`test_f02_every_session_field_the_consumers_read_is_a_producer_field`,
which reads the producer's return with `ast` and the four consumers' session reads the
same way):

| block | fields the consumers read | producer publishes it |
| --- | --- | --- |
| `status` / `workflow` / `report_kind` | `status`, `report_kind` | yes |
| `identity_separation` | `custodian_and_worker_distinct_sids` | yes |
| `stage_protection` | the 8 clause booleans + the 4 mask strings | yes |
| `worker_execution` | `exit_code`, `worker_pid`, `created_suspended`, `job_bound`, `job_bound_before_resume`, `descendants_terminated_verified`, `active_job_processes_remaining`, `report_present` | yes |
| `report_transport` | `source`, `report_present`, `report_bytes_sha256`, `report_file_name` | yes |
| `caller_program_report_contract` | `transport.source`, `transport.report_bytes_sha256` | yes |
| `caller_program_report_raw` | the authoritative bytes | yes |
| `post_worker_custodian_verification` | the 5 clause booleans | yes |
| `resource_and_cleanup` | `pinned_handles_opened`, `open_handles_remaining`, `run_root_removed_verified`, `cleanup_ok` | yes |
| `custody_class` | — | **no** (invented by the old double; no longer read) |
| `simulated_labels` | the portable leg's own label field | portable leg only |

The other N0–N14 consumers were audited for the same class of mismatch, not just the first
failing field:

* `empirical_evidence.measure_cleanup_from_session` and `_session_view` read with `.get()`
  and tolerate an absent block — verified against the producer's keys.
* `a2_seam_native_runner.native_observations_from_session` read **only**
  `session["simulated_labels"]`; the accepted producer's spelling is
  `simulated_session_observations`. Both spellings are now read (one reader,
  `empirical_declaration._simulation_labels`), so neither can bypass classification.
* the native leg's `simulated` field was hard-coded `{}`; it now reports the session's own
  labels from either field.
* `a2_seam_native_runner.observed_pid` reads `report_transport.worker_pid`, which the
  producer does publish.

**Proof obligations, all covered by named tests** (`test_f01_*`, `test_f02_*`):

| obligation | test |
| --- | --- |
| production-shaped complete measurements accepted | `test_f01_native_custody_is_derived_from_the_actual_producer_blocks` |
| missing custody prerequisites refused | `test_f01_the_exact_owner_failure_is_reproduced_and_refused_by_name` (17 mutations, each naming its code) |
| contradictory measurements refused | same test: tampered payload vs the claimed digest; transport source vs contract copy |
| simulated observations explicitly classified | `test_f02_either_simulation_label_field_blocks_a_native_declaration` |
| label fields cannot silently bypass classification | same test: both spellings, the observation taxonomy, `build_declaration`, and the portable helper |
| portable execution ineligible for native custody | `test_f01_custody_is_never_inferred_from_a_label_the_mode_or_the_platform` |

**The exact regression test for a session without `custody_class`** is
`test_f01_the_exact_owner_failure_is_reproduced_and_refused_by_name`: it takes the
production-shaped session, removes the convenience field, and requires
`custody_from_session(..., mode=NATIVE) == NATIVE_HANDLE_PINNED` — i.e. exactly the call
that killed the owner's attempt 2, now answered from measurements.

---

## 4. F03 — the completion decision cannot precede the mandatory evidence

**Changed:** `empirical_ledger.py`, `empirical_runner.py`, `empirical_connected.py`.

`PHASES` gained three phases after `record_built`:

```
report_identity_verified → custody_declared → execution_declaration_built
```

`MANDATORY_EVIDENCE_PHASES` is that tail, and `finish()` now commits only when

```
executed AND furthest == PHASES[-1] AND every mandatory evidence phase was reached
```

A run that executed but did not validate its evidence burns with
`reason = "mandatory_evidence_invalid:<missing phases>"` — named, so the burn says *which*
mandatory evidence was absent. In `run_native_empirical_verification` (and in the portable
connected leg) the report identity, the measured custody and the declaration are now built
**inside** the completion site, before `finish`.

The ledger entry separates the three claims that V13 conflated:

```json
{"decision": "BURNED",            // the AUTHORIZATION's terminal disposition
 "executor_ran": true,            // a process executed
 "evidence_validated": false,     // every mandatory evidence phase was reached
 "campaign_accepted": false,      // the whole campaign accepted it (never set here)
 "phase": "report_identity_verified",
 "reason": "mandatory_evidence_invalid:custody_declared,execution_declaration_built",
 "executed": false}
```

`executed` is retained for existing readers and means "the decision was a commit". Single-use
consumption is untouched, the terminal decision is written once, and no owner state file is
modified.

**The exact failure observed, and its terminal disposition**, is
`test_f03_a_failed_mandatory_declaration_burns_instead_of_committing`: the owner's session
shape (a session with no custody measurement) is handed to the **unpatched**
`native_custody_measurement`, which refuses `native_custody_blocks_absent`; the campaign's
leg propagates the refusal carrying its decision; the ledger holds exactly one entry —
`BURNED`, `executor_ran: true`, `evidence_validated: false`,
`phase: "report_identity_verified"` — and the authorization is consumed, not reserved.

---

## 5. F04 — a bounded, sanitized refusal report

**Changed:** `empirical_campaign.py` (`main`, `_failure_report`, `_sanitized_detail`,
`FAILURE_PHASES`, `FORBIDDEN_REPORT_FIELDS`, `FAILURE_CONTEXT`, `LAST_COMPLETION`).

`main` now converts **any** escaping failure into a refusal report, written to `--report`
and printed, with exit code **1** (never 0, and never 2/3, which mean "nothing was spent"):

| field | meaning |
| --- | --- |
| `status` / `claim` | `REFUSED` / `NOT_A_CLAIM` — a failure report can never look like success |
| `failure_phase` | one of the closed set `argument_parsing`, `prerequisite_check`, `credential_read`, `context_acquisition`, `campaign_run`, `report_write` |
| `refusal` | `{exception, code, detail}` — the exception **type** and the refusal code/detail reduced to `[A-Za-z0-9_:,.=[]/-]`, ≤120 chars; no traceback (`traceback_published: false`) |
| `worker_execution_observed` | from the ledger / the in-process decision, never inferred |
| `mandatory_evidence_validated` | same |
| `terminal_authorization_disposition` | `{state, phase, phase_index, executed, executor_ran, evidence_validated, reason, source}` — `durable_ledger` or `completion_site_in_process`, otherwise `UNKNOWN` |
| `evidence_decisive` | `false` — a refusal is a diagnostic artifact |
| `evidence_preserved` | `NOTHING_WAS_ISSUED` |
| `atomicity` | `NOT_CLAIMED` |
| `governance` | unchanged verdicts, `MERGE: HOLD` |

A failure report carries no password, no key, no raw protected artifact, no reservation
secret and no path from inside the campaign root: a guard redacts the whole refusal if any
secret-shaped field name would appear, and `FORBIDDEN_REPORT_FIELDS` is asserted absent in
`test_f04_an_unhandled_failure_leaves_a_bounded_refusal_report`.

The same correction makes the **account specification** work without a machine rename:
`SAFE_ACCOUNT_LABEL_RE` accepted only ASCII in the DOMAIN half, so a host named in
non-ASCII characters could not write `MACHINE\worker`. The DOMAIN half (a lookup scope)
now accepts any non-separator character; the ACCOUNT half stays ASCII and the reserved-C2
and built-in-account guards are unchanged
(`test_f04_the_owner_account_specification_and_unicode_computer_name`).

---

## 6. §8 — the owner command

No machine rename, no account recreation, no credential reset, no runtime rebuild, no
modification of any previous campaign root. The new campaign root is fresh; the runtime is
the existing isolated standalone interpreter; the bootstrap is the proven explicit one.

```powershell
# 0. the worktree that carries this correction (read it, do not edit it)
Set-Location -LiteralPath "<the V13-R3 candidate worktree>"

$Runtime = "E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe"   # unchanged
$Repo    = (Get-Location).Path
$Root    = "E:\CAI-A2-Native-Work\v13r3-20261202a"                  # FRESH root
$Report  = "E:\CAI-A2-Native-Work\v13r3-native-campaign-20261202a.json"

# 1. read-only readiness: creates nothing, asks for no credential
& $Runtime -I -B -c "import sys; sys.path.insert(0,sys.argv.pop(1)); from term1_ai_worker.empirical_campaign import main; raise SystemExit(main())" $Repo --probe-only --worker-account ".\cai-a1-stage-worker" --worker-python $Runtime --workspace "E:\CAI-A2-Native-Work"

# 2. the fabricated native campaign (uses the PROVEN bootstrap, no `-m`)
& $Runtime -I -B -c "import sys; sys.path.insert(0,sys.argv.pop(1)); from term1_ai_worker.empirical_campaign import main; raise SystemExit(main())" $Repo --mode native --worker-account ".\cai-a1-stage-worker" --custodian "$env:USERDOMAIN\$env:USERNAME" --worker-python $Runtime --workspace "E:\CAI-A2-Native-Work" --root $Root --report $Report

# 3. keep the sanitized artifact, whatever the exit code
Write-Host "CAMPAIGN_EXIT_CODE=$LASTEXITCODE"
if (Test-Path -LiteralPath $Report) { Copy-Item -LiteralPath $Report -Destination "E:\CAI-A2-Native-Work\v13r3-report-copy.json" -Force }
```

Notes that are part of the contract:

* `.\cai-a1-stage-worker` is the owner's **existing** restricted account; the `.\` form is
  now accepted (F04) and the DOMAIN half may be the non-ASCII computer name.
* the credential is typed at the `getpass` prompt — non-echo, never argv, never the
  environment (both are refused by name). `--password-stdin` exists for unattended use.
* `$Root` must be a **new** directory. A failed native campaign has BURNED its
  authorization by design; re-run with a new `--root`, never by editing source or reusing
  an old root.
* `-I -B` with the explicit `sys.path` bootstrap is the proven invocation: `-m` requires a
  cwd on `sys.path`, which the isolated mode does not provide.

### What the success report must contain (all of them, or it is not a native run)

* `declaration.execution_mode == "NATIVE_PROTECTED_SESSION"`,
  `declaration.measured_custody == "NATIVE_HANDLE_PINNED"`,
  `declaration.genuine_eligible == false` with disqualifiers exactly
  `["fabricated_authority_domain", "synthetic_artifact_origin"]`;
* `execution.native_observations.observation_classes` with `created_suspended`,
  `job_bound_before_resume`, `descendants_terminated_verified`,
  `active_job_processes_remaining` all `OBSERVED_HERE` and no `SIMULATED_SUBSTITUTE`;
* `controls[N3].classification == "EXECUTED_PASS"`;
* `counts.not_claimed == 0`, `fully_passed == true`;
* `completion.decision == "COMMITTED"`, `executor_ran: true`, `evidence_validated: true`,
  `campaign_accepted: false`;
* `terminal_state.ledger_decision == "COMMITTED"`, `consistent: true`,
  `atomicity: "NOT_CLAIMED"`.

### What a refusal report means

`status: "REFUSED"`, `claim: "NOT_A_CLAIM"`, `evidence_decisive: false`. It names the
failing phase, the stable refusal code, whether a worker executed, whether the mandatory
evidence validated, and the authorization's terminal disposition. **It is never evidence of
a run**, and it never claims one. Send it to Central as-is; it contains no secret.

---

## 7. §9 — focused verification actually run (Linux, contract evidence only)

| suite | result |
| --- | --- |
| `test_term1_a2_v13r1_connected_cli.py` (39 existing + 10 V13-R3) | **49 passed** |
| `test_term1_a2_empirical_campaign.py`, `test_term1_a2_empirical_connected_execution.py`, `test_term1_a2_empirical_issuance.py`, `test_term1_a2_native_runner_interface.py`, `test_term1_a2_seam_connected.py` | **216 passed** |
| `test_term1_windows_protected_staging.py` (the accepted V8 producer) | **146 passed, 5 skipped** |

No unrelated full regression was run. These are **contract** results on Linux: the Windows
kernel facts are provided by the labelled substitutes, so nothing here is evidence of
native acceptance. The failures that were observed before the correction are preserved in
§1 and are not rewritten.

---

## 7b. Changed paths

Production (7):

* `term1_ai_worker/empirical_declaration.py` — F01 (`SESSION_CUSTODY_BLOCKS`,
  `STAGE_PROTECTION_CUSTODY_CLAUSES`, `POST_WORKER_CUSTODY_CLAUSES`,
  `IDENTITY_CUSTODY_CLAUSES`, `SIMULATION_LABEL_FIELDS`, `CUSTODY_NATIVE_REFUSAL`, the
  eight `REFUSAL_CUSTODY_*` codes, `_simulation_labels`, `native_custody_measurement`,
  rewritten `custody_from_session`). `build_declaration` / `verify_declaration` unchanged.
* `term1_ai_worker/empirical_ledger.py` — F03 (three mandatory evidence phases,
  `MANDATORY_EVIDENCE_PHASES`, the commit condition, `executor_ran` /
  `evidence_validated` / `campaign_accepted` on the entry).
* `term1_ai_worker/empirical_runner.py` — F03 (evidence built inside the completion site;
  the decision is attached to a propagating refusal), F02 (`simulated` from both label
  fields).
* `term1_ai_worker/empirical_campaign.py` — F04 (`_failure_report`, `_sanitized_detail`,
  `FAILURE_PHASES`, `FORBIDDEN_REPORT_FIELDS`, `FAILURE_CONTEXT`, `LAST_COMPLETION`, the
  `main` refusal boundary), F03 (the leg's refusal carries its decision).
* `term1_ai_worker/empirical_connected.py` — F03 (portable leg's declaration inside the
  site), F02 (`_simulation_labels`).
* `term1_ai_worker/a2_seam_native_runner.py` — F02 (the observation taxonomy reads both
  label fields).
* `term1_ai_worker/windows_stage_security.py` — F04 (the DOMAIN half may be a non-ASCII
  computer name; the account guards are unchanged).

Tests (1): `tests/experiments/test_term1_a2_v13r1_connected_cli.py` — the fixture now
returns the real caller-staged-program contract, plus 10 V13-R3 tests (39 → 49).

Documentation (1): this packet.

No path under Arena 1, Arena 2, `main`, the accepted V8 primitives, the model, the dataset
or the backend appears in the diff.

---

## 8. §10/§11 — scope preserved

Arena 1, Arena 2, `main`, the accepted V8 guarantees, the model, the dataset, the
five-feature order, the backend, the database, the scientific scope and all earlier
evidence are **untouched**. No genuine provisioning, no original artifacts, no genuine
issuance, no A3/B/C3, no merge. No file of the owner's existing campaign roots was read or
written. The declaration validator was not weakened: no code path accepts a label, a mode,
a platform string or a passing `status` in place of a measurement.

```
ACTUAL_NATIVE_WINDOWS_ACCEPTANCE = REQUIRES_OWNER_EXECUTION
REAL_A2                          = NOT_RUN
MERGE                            = HOLD
```
