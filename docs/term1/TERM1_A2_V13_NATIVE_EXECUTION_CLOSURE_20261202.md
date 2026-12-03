# Term-1 A2 — V13 Bounded Native Execution and Evidence Contract Closure

**Status:** `BOUNDED_CORRECTIVE_COMPLETE_PENDING_CENTRAL_REVIEW`
**Branch:** `arena/b7a7d9ec-cardioassist-ai`
**Base commit:** `af275592465c4453b99e81de525618e05c37b3c8` (tree `8b8771d983a748f4672089f10eddeca12b096557`, parent `4617ae2c`)
**Supersedes:** V12 §0A, §8A and §11 of `TERM1_A2_EMPIRICAL_IMPLEMENTATION_20261202.md` (retained there as history)

---

## 0. Central's disposition, and what this packet answers

| Central's finding | Disposition | This packet |
| --- | --- | --- |
| V12 publication | `VERIFIED` | §1 reproduces the published commit/tree before any edit |
| V12 component progress | `ACCEPTED_BOUNDED` | preserved, not rebuilt |
| V12 native campaign | `NOT_ACCEPTED` | F01: two modes, native refuses rather than substituting (§2) |
| V12 genuine issuance | `NOT_ACCEPTED` | F05/F06: contract rebuilt and authenticated field by field (§2, §6) |

This is a **bounded corrective**. It does not reopen D1–D10, does not change the
artifact, dataset, features, calibration, or SHAP/LIME policy, does not rebuild the
owner's runtime, and leaves A3, C3, B and the historical route dormant.

---

## 1. Start-identity verification, and one disclosure

Central required the start state to be `af275592465c4453b99e81de525618e05c37b3c8`.
The sandbox working copy arrived at the session base commit `1e5ada7e` with a dirty
worktree, so the published V12 was **not** on disk at start. It was recovered without
rewriting any published ref:

1. `origin/arena/b7a7d9ec-cardioassist-ai` = `af27559…` (V12 **is** published).
2. All 865 files of the worktree were compared byte-for-byte against tree `8b8771d9…`:
   **0 diffs, 0 extra files**. The local worktree already held exactly the V12 content.
3. Because the delta was pure movement of *tracked commits* (same bytes), the local
   branch was fast-forwarded with `git reset --hard af27559` — **no published branch was
   reset, rewritten or force-pushed**, and no file content changed.

Verified after recovery: `HEAD = af27559…`, `tree = 8b8771d9…`, `parent = 4617ae2c…`,
worktree clean, and the accepted V8 native evidence commit `10d7ca45…` intact
(tree `c3fb4d9e…`). Protected branches `981fbf9…` (Arena 1), `1e5ada7e…` (Arena 2 base)
and `c6a6bdee…` (Main) were not touched; `981fbf9…` is not present in this clone at all.

**Baseline reproduced before any V13 change:** 183 + 253 = **436 focused A2 tests pass**,
matching the V12 packet.

---

## 2. F01–F08, finding by finding

Each subsection states the V12 defect as Central named it, what changed, the refusal
codes it produces, and where the test lives. Nothing below is a description of an
intention: every claim is a code path plus a test that fails if the code path is removed.

### F01 — the campaign, in two modes, with no simulated substitution

**V12 defect.** One "campaign" that could only ever run the portable leg, while the native
observations it reported came from a substituted mapping. A native campaign request could
not be distinguished from a portable one.

**Closed by.** `term1_ai_worker/empirical_campaign.py` now has two **mutually exclusive**
modes, selected once from an explicit argument:

```
py -3.12 -m term1_ai_worker.empirical_campaign --mode portable --report campaign.json
py -3.12 -m term1_ai_worker.empirical_campaign --mode native   --report native.json
```

* `run_campaign(mode=...)` refuses an unknown mode (`campaign_mode_unknown`) and runs
  exactly one leg — there is no fallback branch anywhere.
* **Native mode refuses on a host without the session.** `require_native_mode()` raises
  `native_mode_prerequisites_missing` with the missing items named. It never degrades to
  the portable leg and never reports native custody it did not have. On this Linux host
  the refusal fires with `platform_windows`, `native_session_available`,
  `account_pair_present`, `password_buffer_present`, `worker_account_is_domain_user`,
  `worker_python_present` all false.
* **Native mode reuses the V8 accepted infrastructure.** `_execute_native_leg()` calls
  `empirical_runner.run_native_empirical_verification`, which drives
  `execute_empirical_native_leg` → `build_empirical_launcher` → `build_a2_launcher` →
  the accepted `execute_protected_stage_session` (protected handles, restricted logon,
  Job Object, protected `worker_io`). No second staging implementation exists.
* **The prerequisite check is non-mutating.** `native_prerequisites()` reads attributes
  and the platform; it provisions nothing, logs on to nothing, writes no file and does
  not decrypt anything. Test: the directory listing before and after is identical.
* The report carries `modes_executed: [<one>]` and a per-mode `claim`
  (`TECHNICAL_ONLY_FABRICATED` vs `NATIVE_SESSION_FABRICATED_AUTHORITY`), so the reader
  can never confuse which leg produced it.

Tests: `test_f01_the_two_modes_are_declared_and_mutually_exclusive`,
`test_f01_native_mode_refuses_on_a_host_without_the_session`,
`test_f01_the_native_leg_is_the_one_orchestrator_not_a_portable_copy`,
`test_f01_the_prerequisite_check_is_non_mutating`.

### F02 — closed test-only entry selection

**V12 defect.** `build_a2_launcher` hard-coded `A2_ENTRY_RELATIVE_PATH` while the
orchestrator built a fabricated manifest, so the spec, the manifest, the staged inventory
and the executed program could disagree while every individual digest still checked.
`candidate_source_identity` always hashed the operational entry; the worker selected from
the manifest alone and never compared that with the spec.

**Closed by.** One **closed table**, `ENTRY_BY_SCHEMA_AND_MODE`:

| schema | authenticated manifest mode | program |
| --- | --- | --- |
| `v1` (accepted fabricated contract) | — | `A2_ENTRY_RELATIVE_PATH` — **unchanged from V8** |
| `v2` | `OPERATIONAL` | `A2_ENTRY_RELATIVE_PATH` |
| `v2` | `TEST_ONLY_FABRICATED` | `A2_TEST_ONLY_ENTRY_RELATIVE_PATH` |

`select_entry()` refuses any other combination (`candidate_source_entry_not_permitted`).
The choice is bound in three places and all three must agree before a process is created:

* the **manifest** names `candidate_source_entry`, and serialisation refuses a manifest
  that names the other domain's program;
* the **spec** carries `candidate_source_entry` (v2 only — v1 stays byte-identical at 17
  fields), and `build_operative_spec` takes the value *from the manifest* so there is one
  source;
* the **inventory** digest `candidate_source_sha256` is the digest of that entry
  (`candidate_source_identity(package, entry=...)`), and `require_bound_entry()` re-checks
  it against the staged map.

`_install_staged_candidate_source` now hashes **the running program**, not this module's
file. This was the concrete V12 failure: a fabricated leg declared the test-only entry's
digest but compared it against `a2_seam_native_runner.py`, so it could only "match" by
executing the operational program. Substitution is refused in **both directions** —
spec-vs-manifest (`spec_manifest_disagree`) and manifest-vs-spec
(`anchor_manifest_domain_mismatch` / `candidate_source_entry_mismatch`) — and the launcher
additionally refuses a caller whose `expected_entry` disagrees with the spec
(`caller_spec_disagree`).

Tests: `test_f02_*` (7 tests), including both substitution directions and the pinned
distinction between the operational and test-only digests.

### F03 — one shared orchestration, rejecting stale reservation artefacts

**V12 defect.** The portable leg and the native leg each carried their own copy of the
sequence; the native one passed the un-reserved route to `build_operative_spec`, so the
spec crossed without a reservation receipt and the staged worker refused every native leg
with `reservation_proof_missing`.

**Closed by.** `term1_ai_worker/empirical_ledger.py` declares the ONE ordered sequence,

```
reserved → authenticated → reserve_durable → recheck_liveness → reservation_proof →
reservation_binding → spec_built → leg_executed → report_consumed →
continuity_verified → cleanup_verified → record_built
```

and both `run_connected_execution` and `run_native_empirical_verification` walk it through
the same `CompletionSite`. Immediately after `state.reserve`, both legs call
`require_live_reservation()`, which **re-reads the durable state** and refuses a
caller-supplied artefact that the world has moved past:

* `authorization_consumed` — already spent;
* `authorization_revoked` — revoked;
* `authorization_not_reserved` — never reserved here;
* `high_water_not_ahead` — the mark has already moved past this position;

all as `empirical_reservation_stale`. The native leg carries the receipt and the
custodian's binding into the spec through `_ReservationRoute`, so the worker's structural
re-check has something real to check.

Tests: `test_f03_*` (5 tests), including all four staleness reasons and a source-level
assertion that neither leg owns a private copy of the sequence.

### F04 — the child PID observed by the parent, and an honest taxonomy

**V12 defect.** `subprocess.run` returned no child PID, so `_session_from_real_bytes`
filled `worker_pid` from **the child's own report** — the binding check compared a value
with itself and could not fail.

**Closed by.**

* `run_staged_worker_subprocess` uses `Popen`, records `process.pid` in the parent, and
  labels the observation `child_pid_observed_by = "parent_popen_handle"`.
* The transport and the session now carry the **parent's** PID; the child's claim is
  carried separately as `declared_pid`.
* `report_pid_binding()` compares the report's `worker_pid` and its
  `containment_self.reporting_process_id` against the parent's observation, refusing
  `a2_report_process_binding_mismatch` on either (`report_pid`, `containment_self_pid`,
  `no_parent_pid`).

**Observation taxonomy** (new, `OBSERVATION_CLASSES`): every reported fact is classified
`OBSERVED_HERE`, `OBSERVED_BY_PARENT`, `STRUCTURAL`, `NOT_OBSERVABLE_ON_HOST`,
`SIMULATED_SUBSTITUTE` or `ABSENT`. `require_no_simulation_in_evidence()` refuses a
genuine-eligible set containing any stand-in (`native_observation_simulated`). A kernel
fact this host cannot see is reported as `NOT_OBSERVABLE_ON_HOST` with value `None`, never
as `False` dressed up as a measurement.

Tests: `test_f04_*` (7 tests), including the counterfactual where a report names another
PID and must be refused.

### F05 — the genuine final-record contract

**V12 defect.** `record["test_only"] = ...` broke `EVIDENCE_KEYS`' exact-key parse, so
every fabricated record was unparseable — the genuine domain rejected it (correctly) and
the test domain was never actually validated against the schema it claims to use.
Completion time came from whenever issuance happened to be called, and reference
status/digest could be paired inconsistently.

**Closed by.**

* The record is now **exactly** the accepted closed set — 37 fields, no fabricated-only
  key. `test_f05_the_record_is_exactly_the_accepted_closed_schema` asserts
  `set(record) == set(EVIDENCE_KEYS)` and that an extra key is refused.
* The domain lives where it is authenticated: in the envelope **schema**, in the
  **bindings** inside the MAC, and in the `windows_custody_verified` record field. The
  test verifier reads `test_only` from the envelope's authenticated bindings, not from a
  grafted record field.
* **Shape validation without weakening the genuine parser.** The accepted
  `parse_empirical_evidence_record` requires the runtime to equal `CANDIDATE_PINS` — right
  for a genuine record, and unusable as the validator for a fabricated record on an
  unpinned host (where the mechanism must be exercisable). `validate_test_record_shape()`
  enforces everything else the accepted parser enforces about the document (closed key
  set, schema, booleans, fixed literals, version/sibling/identity key sets) and does not
  assert the pin claim. The genuine signing path re-validates **after** refusing a
  fabricated domain by bindings (`issuance_domain_is_fabricated`).
* **Completion time** is the run's own completed time, carried from the durable decision;
  a later issuance call cannot move it (`test_f05_the_completed_time_is_the_run_time_…`).
* **Reference status and digest travel together** from the authorized policy, proven for
  both `NOT_AVAILABLE` and `AUTHENTICATED_MATCH`.
* **The issuance key is not an authority commitment**: its `key_id` is its own digest
  prefix and is asserted different from `anchor_commitment_sha256`; a different key cannot
  verify the envelope nor reuse the key id.

Tests: `test_f05_*` (7 tests).

### F06 — an authenticated supplemental binding set

**V12 defect.** `sign_envelope` appended a `bindings` dictionary **outside** the HMAC, so
every supplemental fact — authorization, position, lane, custody, completion time,
reference status, controls — could be edited after signing and the envelope still
verified.

**Closed by.** A separate, versioned, MAC'd document rather than a widened `v1` envelope
(that accepted contract belongs to another component and stays closed):

* `SUPPLEMENTAL_SCHEMA = "term1.a2.empirical-supplemental-bindings/v1"` with its own MAC
  domain and attestation scheme;
* a **closed** 18-field set (`SUPPLEMENTAL_FIELDS`) covering every field the orchestrator
  relies on afterwards: authorization id, high-water position, completion
  decision/phase, start/completion times, lane, artifact origin, custody, test-only,
  entry path and digest, observation classes, parent-observed PID, reference status and
  digest, policy digest, review digest. A missing **or extra** field is refused.
* The document names the **digest of the exact envelope** it belongs to, and
  `bind_supplemental_bindings` verifies the envelope under its own contract **first**, so
  a supplemental document cannot be lifted from one run and attached to another.

Tests: `test_f06_*`, including `test_f06_a_single_tampered_field_breaks_the_supplemental_mac`
parametrized over **all 18 fields** (one at a time), the cross-run binding, the extra and
missing field cases, and the builder's closed-set refusal.

### F07 — N1–N14 made real

**V12 defects, one per control.** N1 and N14 raised their own refusals; N3 never ran; N5
was guarded by `hasattr` and silently did nothing; N8 called a private helper instead of
the issuance entry; N9/N10 accepted any exception; N11 counted a hand-raised refusal as
an executed one.

**Closed by.** Every control now declares its **exact** expected code in
`EXPECTED_CODES`, and `_expect_refusal` passes only on that code — an `AttributeError`, a
name error or a bare `Exception` is a failure (`test_f07_counterfactual_an_unrelated_exception_is_not_a_refusal`).

| # | Now observes | Code |
| --- | --- | --- |
| **N0** (new) | the declared leg actually executed and its custody matches its mode | positive observation |
| **N1** | the **staged worker program** is launched over a tampered manifest and refuses | `anchor_manifest_digest_mismatch` |
| **N2** | the sibling-set guard | `issuance_sibling_set_wrong` |
| **N3** | the Job Object kill-on-close, **native mode only**; `REQUIRES_NATIVE_WINDOWS` elsewhere | attributed by class |
| **N4** | quarantine fast path | `empirical_malformed` |
| **N5** | the worker's own single-use guard on a used trace (real second construction) **and** the record that admits two deserializations | `issuance_controls_incomplete` |
| **N6** | the strict warnings scope | `UserWarning` |
| **N7** | replay of a consumed authorization | `empirical_authorization_already_consumed` |
| **N8** | `issue_test_evidence`, the production issuance entry, with a revoked state | `empirical_authorization_revoked` |
| **N9** | the durable high-water counter | `empirical_high_water_regressed` |
| **N10** | a test envelope relabelled genuine, refused by the **domain** gate | `issuance_domain_is_fabricated` |
| **N11** | a **positive** observation of the downgrade (ticket vs worker report), not a raised stand-in | `OFF_PIN_DOWNGRADED` / `PINNED_HOST_DOWNGRADE_NOT_EXERCISABLE` |
| **N12** | simulated custody against the native controls | `simulated_custody_insufficient` |
| **N13** | incomplete cleanup at issuance | `issuance_cleanup_incomplete` |
| **N14** | the consumer's own projector `a2_seam_evidence.require_measured_only` | `structural_claim_as_measurement` |

N8 required a real production fix: `issue_test_evidence` now accepts a consumption
`state` and re-reads revocation **at issue time**, as the genuine phase always did — V12's
test entry never consulted the state at all.

**Counterfactual guard tests** (the discipline Central asked for): removing the worker's
refusal makes N1 fail; replacing the projector with a permissive one makes N14 fail — in
both cases the campaign reports a real failure, which is what proves the control reads a
refusal rather than asserting one. Source-level tests also assert that no control raises
its own expected code and that the off-pin control raises nothing at all.

### F08 — one durable complete/burn point

**V12 defect.** The portable leg never called `state.complete` at all (the authorization
stayed RESERVED for ever); the native leg completed **before** continuity and cleanup, so
a failed continuity check left a committed authorization behind.

**Closed by.** `CompletionSite` (in `empirical_ledger.py`) is the single point. It is
constructed immediately after the reservation and `finish()` is called exactly once from
the `finally` that encloses **every** later step: proof, binding, spec, leg, report,
continuity, cleanup, record. It also refuses a `finish()` that claims `executed=True`
without having declared the whole sequence
(`incomplete_sequence:<furthest phase>` → BURN) and refuses a second `finish()` on the
same object.

`CompletionLedger` is the durable journal: one entry per authorization, atomic replace
under an exclusive lock, closed field set, **first decision wins** — a second completion
from a retry, an exception handler, a re-entered orchestrator or another process is
refused (`already_committed` / `already_burned`), so the consumption state can never be
talked into a different outcome after the fact.

**Ten failure scenarios**, one test each (`test_f08_each_failure_burns_once_…`),
injecting a failure at: reservation proof, reservation binding, spec serialisation,
staging materialisation, the subprocess leg, report consumption, PID binding, continuity,
cleanup measurement, and record construction. In all ten: the authorization is **consumed
and not reserved**, exactly **one** ledger entry exists, it is `BURNED`, `executed=False`,
and its `phase` is at or before the injected point — and a retry cannot rewrite it. The
success path commits exactly once at `record_built`.

---

## 3. Call-signature, return-shape and closed-schema re-check (before publication)

Independently verified, as Central requires before publication:

* `select_entry(*, schema_version, entry_mode) -> str` — pure, closed table.
* `require_bound_entry(*, entry, schema_version, inventory, declared_entry_sha256=None)`.
* `run_campaign(*, root=None, mode="portable") -> dict` — `mode` keyword-only.
* `run_connected_execution(*, route, state, workdir, python_exe, now_utc, simulation_overrides)`
  — **signature unchanged**; the completion data is new *return* keys (`completion`,
  `completion_ledger`, `pid_binding`), nothing removed.
* `run_native_empirical_verification(*, route, state, now_utc, workdir, custody, test_only)`
  — **signature unchanged**; new return keys `completion`, `completion_ledger`.
* `issue_test_evidence(*, completed, issuance_key, state=None, authorization_id=None)` —
  two **optional** additions; every existing call site still works.
* `build_a2_launcher(..., expected_entry=None)` / `build_empirical_launcher(..., expected_entry=None)`
  / `execute_empirical_native_leg(..., entry_relative_path=None)` — optional additions.
* Closed sets re-checked after the change: `EVIDENCE_KEYS` = 37 (unchanged, and the record
  now matches it exactly); v1 spec = **17** fields (unchanged, byte-identical);
  v2 spec = **20** fields (19 + `candidate_source_entry`); anchor manifest = **11** fields
  (10 + `candidate_source_entry`); `SUPPLEMENTAL_FIELDS` = **18** (closed);
  `BINDING_FIELDS` = **11** (unchanged).
* Authenticated-field re-check: the test envelope's MAC covers the whole core document
  including `bindings`; the supplemental MAC covers all 18 facts plus the envelope digest;
  the anchor commitment remains outside the spec (manifest only); no key material crosses
  in any document (asserted by scanning the serialised spec for `producer_hmac`,
  `private_key`, `issuance_key`, `PRIVATE KEY`).

---

## 4. Executed evidence on this host (portable mode only)

Command actually run:

```
python -m term1_ai_worker.empirical_campaign --mode portable \
       --report docs/term1/evidence/TERM1_A2_V13_CAMPAIGN_PORTABLE_20261202.json
```

Actual result (the report file is in the tree; the digest is in the manifest):

```
campaign   TERM1-A2-EMPIRICAL-CAMPAIGN-V13     mode = portable
claim      TECHNICAL_ONLY_FABRICATED
counts     controls=15  passed=14  failed=0  not_claimed=1
classes    EXECUTED_PASS=3  EXECUTED_REFUSAL=11  REQUIRES_NATIVE_WINDOWS=1
leg        portable_staged_subprocess
           subprocess rc = 0
           staged program candidate_source/a2_test_only_entry.py
           flags [-I, -P, -B], cwd outside the repository
           child_pid observed_by = parent_popen_handle
           report bytes 4465, sha256 47cb7fe47b107dda…
           cleanup_verified = true
           custody = SIMULATED_CAPTURE_BYTES   (custody_native = false)
completion COMMITTED at record_built (one ledger entry)
```

**The native attempt, run on this host, refused:**

```
python -m term1_ai_worker.empirical_campaign --mode native
  → CampaignRefusal: native_mode_prerequisites_missing
    (platform_windows, native_session_available, account_pair_present,
     password_buffer_present, worker_account_is_domain_user, worker_python_present)
```

No native control was claimed. `N3` is `REQUIRES_NATIVE_WINDOWS` with `passed=false` and a
named reason; it is **not** counted as a pass anywhere.

---

## 5. Test results

| Suite | Result |
| --- | --- |
| `tests/experiments/ -k term1_a2` (focused A2) | **514 passed**, 0 failed |
| new file `test_term1_a2_v13_corrective.py` | **78 passed** (includes 18-field F06 tamper matrix, 10-scenario F08 matrix, two counterfactual guard tests) |
| `tests/experiments/ -k "term1 and not a2"` (wider Term-1) | 516 passed, 18 skipped, **1 failed** |
| Baseline before any V13 change (focused A2) | 436 passed |

The single wider-suite failure is
`test_term1_admission_checkpoint.py::test_full_pipeline_on_simulated_synthetic_bundle_only`.
It fails **identically on the pristine V12 tree** (verified by stashing every V13 change
and re-running it): it is an off-pin numeric-environment failure in an unrelated
admission path, not a V13 regression, and it is outside this bounded scope.

Test environment: Python 3.11.2 (off-pin; the pin is 3.12.9), numpy 2.4.6 / scipy 1.17.1 /
scikit-learn 1.9.1 / joblib / threadpoolctl as installed. **Nothing here is a pinned-runtime
observation**, which is why every quantitative claim in this packet is
`OFF_PIN_TECHNICAL_ONLY`.

---

## 6. Frozen state and governance

```
REAL_A2=NOT_RUN
GENUINE_AUTHORITY_PROVISIONING=NOT_AUTHORIZED
GENUINE_EVIDENCE_ISSUANCE=NOT_AUTHORIZED
HISTORICAL_ADMISSION=CLOSED
HISTORICAL_PROVENANCE=UNRESOLVED
HISTORICAL_PRODUCER_VERSIONS=UNPROVEN
HISTORICAL_REPRODUCIBILITY=UNPROVEN
LEGACY_EVIDENCE_ISSUANCE=CLOSED
A3=NOT_AUTHORIZED
C3=NOT_ADDRESSED
B=NOT_AUTHORIZED
MERGE=HOLD
CLINICAL_USE_AUTHORIZED=false
SERVING_ELIGIBILITY=RESEARCH_ONLY
OPERATIONAL_BOUNDARY=None
```

* The owner's original artifact was **not** accessed, staged, copied or deserialized.
  `O5` in the campaign report remains a named absence.
* No key was provisioned, installed, exposed, regenerated or read. `O1`–`O3` and `O6`
  remain named absences. The producer HMAC key that exists in the accepted bundle was
  never read.
* No dataset, feature, calibration, SHAP or LIME artefact changed. No backend, database,
  migration or frontend file changed. Nothing was retrained.
* A3 and B were not activated; the historical route remains closed and its gate
  untouched (`test_v9_the_historical_gate_and_governance_are_unchanged` still passes).

---

## 7. The owner-local native procedure (to be run **after** Central acceptance)

This is the §13 handoff. **Do not execute it before Central accepts this packet.** It is
listed here so the review can see exactly what remains, and what it is expected to
produce; nothing in it has been run.

```
# 0. the owner's standalone runtime, unchanged
E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe --version   # expect 3.12.9

# 1. prerequisites only -- non-mutating, safe to run at any time, asks for no
#    credential. V13-R2: run it through the campaign's own --probe-only entry (the
#    staged verdicts below are only emitted there), NOT through native_prerequisites().
cd <the Session 40 candidate worktree>
& "E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe" -m term1_ai_worker.empirical_campaign --probe-only --worker-account "CAI-A2-Worker\cai-a2-worker" --worker-python "E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe" --workspace "E:\CAI-A2-Native-Work"
# expect: mutations "none", structurally_ready true, ready_except_credential true,
#         stages.credential ["password_buffer_present"], prerequisites_satisfied false,
#         exit 0. A non-empty stages.structural or stages.runtime is the only
#         "not ready" answer; the credential is requested by the campaign, not here.

# 2. the native campaign, AFTER the boundary, the anchor commitment and the
#    restricted worker account exist (owner-authorised provisioning, Phase 1 of §8)
E:\...\python.exe -m term1_ai_worker.empirical_campaign --mode native ^
                  --report E:\...\v13-native-campaign.json
```

Expected on the owner's host: the same 14 controls, with **N3 executed as a genuine
observation** (`EXECUTED_PASS`, `job_kill_on_close_configured=true`,
`active_job_processes_remaining=0`, observed by the accepted protected session), custody
`NATIVE_HANDLE_PINNED`, and `simulated_observations` empty. If any of those is not what
comes back, the correct reading is that the native leg did not run — not that it passed.

This procedure does **not** authorize the original-artifact execution (`REAL_A2`), which
remains `NOT_RUN` and requires its own authorization.

---

## 8. Status, in four separate claims

| Claim | Status | Basis |
| --- | --- | --- |
| **V13 engineering complete (F01–F08)** | **YES** | Every finding closed by code with a named refusal and a test that fails when the guard is removed: two modes with no substitution, a closed entry table bound in three documents, one shared ordered orchestration with stale-reservation refusal, parent-observed PID with an honest observation taxonomy, a closed-schema record with the domain moved into authenticated places, an 18-field authenticated supplemental contract, all 14 controls on their exact production entries and codes, and one durable completion point across ten failure scenarios. |
| **Portable execution on this host** | **YES — and it ran** | Real `-I -P -B` subprocess of the staged test-only entry, cwd outside the repository, 4,465 report bytes consumed by the production transport consumer, parent-observed PID, continuity, measured cleanup, record, separate review, test-domain envelope and a verified supplemental document. Custody `SIMULATED_CAPTURE_BYTES`; one `COMMITTED` ledger entry. |
| **Native Windows execution** | **NO — not attempted, and refused** | `--mode native` refuses on this host with every prerequisite named. No Job Object observation exists for this route on this host. `N3` is `REQUIRES_NATIVE_WINDOWS`, `passed=false`. The V8 native evidence (`10d7ca45…`) is reused as infrastructure, not as a new observation. |
| **Genuine authority / issuance** | **NO — unchanged and closed** | `OPERATIONAL_BOUNDARY is None`; no key material exists in this tree; `issue_genuine_evidence` still refuses at the operational gate; `REAL_A2=NOT_RUN`; `MERGE=HOLD`. |
