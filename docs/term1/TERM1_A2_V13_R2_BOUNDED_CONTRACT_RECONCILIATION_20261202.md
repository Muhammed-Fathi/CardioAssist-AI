# TERM1 / A2 — V13-R2 bounded contract reconciliation

**Subject:** the six R-series contradictions Central named in the V13-R2 instruction, corrected
in the production code and exercised with the production functions themselves.

**Status of every governance header (unchanged, and the reason the code is shaped as it is):**

```
REAL_A2                       = NOT_RUN
GENUINE_AUTHORITY_PROVISIONING = NOT_AUTHORIZED       (OPERATIONAL_BOUNDARY stays None)
GENUINE_EVIDENCE_ISSUANCE     = NOT_AUTHORIZED
HISTORICAL_ADMISSION          = CLOSED
A3 = NOT_AUTHORIZED   B = NOT_AUTHORIZED   C3 = NOT_ADDRESSED
MERGE                         = HOLD
clinical use                  = NOT AUTHORIZED        serving = RESEARCH_ONLY
```

Nothing in this packet issues genuine evidence, provisions genuine authority, admits a
historical record, activates A3/B/C3, or merges. The operational boundary is still
`None`; `GENUINE_*` paths are *complete and gated*, not *exercised*.

---

## 0. Identity of this packet

| Fact | Value |
| --- | --- |
| Parent commit (V13-R1, unchanged base) | `88d755fdb5fd11ccfabfca46ec1e4d49c1e0c4ba` |
| Parent tree | `b3b331c08d5e804e20384fcb801d31875516246f` |
| Parent's parent (V13-R1 content) | `45273b57b05e803b0cd956d59626a2453d84ad0d` |
| V13-R1 content commit | `103a555ba2020b8e8895d97cd207136390332bcd` |
| Branch | `arena/b7a7d9ec-cardioassist-ai` |
| **Content commit** (code + evidence, the commit this packet describes) | `b1c327fa809ca86e7a72c2223dc5fbe7703006aa` |
| Content tree | `f158e09de7deb7176e5bf14df0ed9cfd7590f4c2` |

This packet is a documentation-only commit on top of the content commit, so it does not name
itself: a document inside a commit cannot name that commit without a self-referential digest
(that was V13-R1's last correction). The two machine-readable artifacts are bound to the
content commit by `docs/term1/evidence/TERM1_A2_V13R2_DIGEST_LIST_20261202.json`; this
narrative and that list are identified by the publishing commit/tree in the branch head.

---

## 1. R01 — genuine signing and verification contradicted each other

**What was wrong.** `empirical_issuance.sign_envelope` appended a `bindings` block beside the
accepted envelope (`envelope["bindings"] = bindings`). The accepted envelope is a CLOSED
format whose MAC covers exactly `{schema_version, payload, authorization_id}` — so every
appended binding was outside the MAC — and the genuine verifier refused exactly that shape.
Signing and verification therefore disagreed about the same bytes: the issuer produced a
document its own verifier would never accept, and eleven bindings were carried by nothing.

**What is true now.**

| Location | Statement |
| --- | --- |
| `term1_ai_worker/empirical_issuance.py:455` `sign_envelope` | returns the accepted four-key document (`attestation`, `authorization_id`, `payload`, `schema_version`); **nothing is appended** |
| `term1_ai_worker/empirical_issuance.py:594` `_verify_genuine` | refuses `unsigned_bindings_appended` by name, requires an independent expectation for **every** binding, re-reads the record's `runtime_versions` against the ticket's pins |
| `term1_ai_worker/empirical_issuance.py:575` `GENUINE_BINDING_AUTHENTICATION` | the published statement of *where each binding is authenticated*: `accepted_envelope_mac` (8), `accepted_record` (`runtime_versions`), `supplemental_mac` (`policy_digest`, `high_water_seq`), `expected_authority` (`test_only`) — 11 fields, none unchecked |
| `term1_ai_worker/empirical_issuance.py:126/151` | `build_supplemental_bindings` / `verify_supplemental_bindings`: the extra bindings ride in the **separate, versioned, individually MAC'd** supplemental document, which names the exact envelope digest |
| `term1_ai_worker/empirical_runner.py:2023` `verify_issued_genuine_evidence` | verifies BOTH documents, compares every supplemental fact and both `requires_supplemental` bindings against independently established values, and only then reports `verified` |

**Exercised with the production functions** (`tests/experiments/test_term1_a2_v13r1_connected_cli.py`,
`test_r01_the_genuine_envelope_signs_and_verifies_in_the_accepted_format` and three siblings):

* `sign_envelope` → `['attestation','authorization_id','payload','schema_version']`;
  `verify_envelope` → `verified True`, `domain genuine_accepted_contract`, `fields 11`,
  `requires_supplemental ['policy_digest','high_water_seq']`.
* the same document with a `bindings` block added → `issuance_envelope_malformed /
  unsigned_bindings_appended`, from **both** `verify_envelope` and
  `verify_issued_genuine_evidence`.
* supplemental: another envelope digest, an edited fact, and another key all refuse.
* the complete verifier refuses an absent supplemental document, a non-terminal state, a
  `BURNED` ledger and disagreeing identities.

The fixtures are segregated: fabricated authority domain, synthetic artifact origin, and
records built by the published `build_final_record`. **No genuine operational evidence
exists or was created.**

---

## 2. R02 — the native declaration was hard-coded

**What was wrong.** `run_native_empirical_verification` built the declaration with
`authority_domain=AUTHORITY_TEST_ONLY, artifact_origin=ORIGIN_SYNTHETIC` unconditionally, so
an operational native run was permanently classified as fabricated. Separately the result
published the declaration as `declaration` while `issue_genuine_evidence` read
`execution_declaration`, so the two halves of one contract could not meet.

**What is true now.**

| Location | Statement |
| --- | --- |
| `term1_ai_worker/empirical_runner.py:1124` `_declared_domain_and_origin` | derives BOTH facts from authenticated material: `authority_domain` from the frozen boundary's `test_only` (which the caller's entry flag must equal), `artifact_origin` from the artifact identity — `ORIGINAL_ARTIFACT` on **both** the ticket and the boundary target → `HISTORICAL_ORIGIN`, otherwise `SYNTHETIC_ORIGIN` |
| refusals | `empirical_native_entry_mode_mismatch`, `empirical_artifact_identity_absent`, `empirical_artifact_identity_discontinuous`, `empirical_domain_origin_contradiction`, `empirical_artifact_origin_unknown` |
| `term1_ai_worker/empirical_runner.py:1088` | the native result returns `declaration` and `execution_declaration` as the **same expression** — one object, two names, no copy that can drift |
| `term1_ai_worker/empirical_runner.py:1713` `execution_declaration_from_result` | the reconciliation itself, extracted so it can be called directly: neither name → `declaration_absent`; both names disagreeing → `empirical_declaration_inconsistent` |

**Why the artifact identity, not the registry's origin string.** `build_fabricated_route`
re-declares `artifact_origin = "HISTORICAL_ORIGIN"` because the accepted validator pins that
value for the lane — so the registry string is not a distinguishing fact (verified by direct
probe: a fabricated route reports `HISTORICAL_ORIGIN` while its `target_identity` is not the
original artifact). The property that actually separates the two domains is the artifact
identity.

**Exercised:** fabricated boundary + fabricated ticket → `('TEST_ONLY_FABRICATED',
'SYNTHETIC_ORIGIN')`; operational boundary + `ORIGINAL_ARTIFACT` ticket →
`('OPERATIONAL','HISTORICAL_ORIGIN')`; a mixed pair → `empirical_artifact_identity_discontinuous`;
a caller flag that disagrees with the boundary → `empirical_native_entry_mode_mismatch`. The
AST of the returned result is compared, so `declaration` and `execution_declaration` cannot
become two documents.

---

## 3. R03 — the reservation wrapper did not receive the actual ticket

**What was wrong.** `_ReservationRoute` accepted the ticket optionally and fell back to an
attribute on the route, i.e. a caller could set `route.ticket` (or rely on a default
authority/reservation position) instead of handing over the ticket the orchestrator
authenticated.

**What is true now.**

* `term1_ai_worker/empirical_runner.py:1216` — `_ReservationRoute(route, *, ticket, proof,
  binding)`: **keyword-only, no default**. A missing ticket, a non-int `high_water_seq`, a
  negative position, an absent receipt or an absent binding all refuse.
* `term1_ai_worker/empirical_runner.py:944` — the single call site passes the ticket step B
  authenticated, plus the receipt and binding it just minted from the durable state; nothing
  is read back off the route. `route.ticket = …` assignments: **zero** in the tree.
* N1's independent session (`empirical_campaign.py:676`) mints its OWN authorization, its own
  durable state and its own reservation, and never receives the positive run's staged
  directory (asserted by an AST walk over the function's parameters and calls).

**Exercised:** `test_r03_n1_tampers_an_independent_session_in_native_mode` and
`test_r03_n1_never_reuses_the_positive_run_artifact`; the tampered session is refused by
`anchor_manifest_digest_mismatch` from the production launcher gate / staged worker, with the
independent authorization read back as burned (see R06).

---

## 4. R04 — custody was inconsistent end to end

**What was wrong.** The custody class was re-derived at every hop (`getattr(route, "custody",
CUSTODY_SIMULATED)` in the continuity view, a constant in the connected snapshot view, a
defaulted argument in `build_operative_spec`), so a spec, a worker report and a continuity
snapshot could each describe a different custody without anyone noticing — and a run that
never established a custody silently got the simulated class.

**What is true now.** ONE authorized class, established by
`authorize_empirical_execution(custody=…)`, carried explicitly:

| Hop | Location | Fact |
| --- | --- | --- |
| authorization | `empirical_candidate.py:1284` | `EmpiricalExecutionTicket.custody: str = ""` — travels with the grant |
| spec | `empirical_runner.py:721` `_spec_custody` | the class is the **authorized** one; `absent` → `empirical_custody_absent`; disagreement with the ticket → `empirical_custody_contradiction`; operational boundary + simulated → `empirical_custody_contradiction` |
| spec build | `empirical_runner.py:959` | the class comes from the **ticket**, no fallback to the function's own argument |
| worker leg | `empirical_runner.py:772` `native_worker_leg(..., authorized_custody=…)` | the same class reaches the launcher and the report |
| continuity | `empirical_runner.py:1258` `_snapshot_view(..., custody)` | **no default parameter**; the previous `getattr(route, "custody", CUSTODY_SIMULATED)` fallback is gone |
| portable leg | `empirical_connected.py:463` | refuses a ticket whose custody is not `SIMULATED_CAPTURE_BYTES` (`connected_custody_not_simulated`) instead of assuming it |
| declaration | `empirical_runner.py:1040` | `measured_custody` is the session's own published class, cross-checked against the native observations; a simulated label in a native declaration refuses (`execution_simulation_in_native_declaration`) |

Native fabricated execution may establish **native custody** but never genuine authority
(the domain stays `TEST_ONLY_FABRICATED`, `genuine_eligible false`); a portable run can never
claim native custody. No report is relabelled after execution — the report's bytes are
bound and consumed, and the declaration is derived from what the session published.

---

## 5. R05 — the read-only probe contract

**What was wrong.** The documentation for the read-only probe promised
`prerequisites_satisfied: true` without a credential, while the implementation put
`password_buffer_present` inside the single `checks`/`missing` verdict and therefore always
reported `false`: an intentionally absent credential was counted as a failed structural
prerequisite, and the documented command could never produce the documented answer.

**What is true now.** `term1_ai_worker/empirical_native_context.py:259`
`probe_native_prerequisites` returns three **disjoint** stages:

* `structural`: `platform_windows`, `native_session_available`, `account_pair_present`,
  `worker_account_is_domain_user`, `worker_python_present`,
  `workspace_given_outside_repository`
* `runtime`: `runtime_pins_match` (measured from the named interpreter, never assumed)
* `credential`: `password_buffer_present`

with `structurally_ready`, `ready_except_credential`, `credential_requested: false`,
`stages`, `missing_by_stage`, `measured_runtime`, `required_pins`, and `mutations: "none"`.
`prerequisites_satisfied` keeps its precise meaning — *can the campaign run right now,
credential included* — and is the conjunction; it is the only verdict that mentions the
credential.

`empirical_campaign.main(--probe-only)` computes `next` from the staged verdicts and exits
`0` iff `ready_except_credential`, so the owner's documented invocation now answers "ready"
before typing a secret. Nothing is created: a `--report` whose parent does not exist is
reported as `parent_directory_absent`.

**Exercised both ways, with the real CLI:**

* qualified host (Windows-shaped doubles): exit `0`, `structurally_ready true`,
  `ready_except_credential true`, `stages.structural []`, `stages.runtime []`,
  `stages.credential ["password_buffer_present"]`, `prerequisites_satisfied false`,
  `credential_requested false`, `mutations "none"`.
* this Linux host: exit `1`, `structurally_ready false`, missing exactly
  `native_session_available`, `platform_windows`, `worker_python_present` (path absent),
  `runtime_pins_match`, plus the credential stage — and still `mutations "none"`.
* **Documentation corrected** in `TERM1_A2_V13_R1_EXECUTABLE_HANDOFF_20261202.md` §4.1 (which
  now states the real expectation and the exit code) and in
  `TERM1_A2_V13_NATIVE_EXECUTION_CLOSURE_20261202.md` §7 step 1 (which now uses the
  `--probe-only` invocation that emits the staged verdicts, instead of the bare
  `native_prerequisites()` snapshot it used to print).

---

## 6. R06 — terminal state and authority checks

Audit of `issue_genuine_evidence` / `verify_issued_genuine_evidence`. Each clause, and where
it now lives:

| Clause | Location | Behaviour |
| --- | --- | --- |
| Mandatory independently verified operational authority | `empirical_runner.py:1608` `_require_operational_boundary` → `candidate.operational_boundary()` | `REFUSAL_GENUINE_AUTHORITY_ABSENT` while `OPERATIONAL_BOUNDARY is None`; a test-only boundary refuses |
| Issuance key identity bound to the protected commitment | `empirical_runner.py:1628` `_verify_issuance_key_identity` | the identity is the **PUBLIC** key digest of the boundary's evidence-issuance role key, compared to the Ed25519 public key derived from the supplied seed; refusals `issuance_key_invalid`, `issuance_key_identity_unavailable`, `issuance_key_not_a_signing_key`, `issuance_key_identity_mismatch`. Recorded as `issuance_key_id` / `issuance_key_identity`, with the anchor commitment named |
| Mandatory durable completion ledger | `issue_genuine_evidence` | `queue is None` → `NOT_ISSUABLE_EXECUTION_NOT_COMMITTED / ledger_absent`; the decision must be `COMMITTED`, `executed is True`, the same `authorization_id`, and the same `high_water_seq` as the authorized ticket |
| Exact consumed authorization, no remaining reservation | same | `consumed is True` **and** `still_reserved is False`, both positively required; an authorization absent from BOTH sets refuses (`state_not_consumed`); an unreadable state refuses (`reservation_state_unreadable` / `consumed_state_unreadable`) |
| Mandatory revocation checks | same, first | `state is None` refuses; `state.assert_not_revoked(...)` runs **before** everything else |
| Complete reviewed-record continuity | same | `verify_review_record` over the independently signed review, `review["record_digest"]` equals the intermediate record digest, the review's sibling set equals the authorized sibling set |
| The separate N1 authorization reaches its terminal burn | `empirical_campaign.py:789` `_burn_independent_authorization` | `CompletionSite.finish(executed=False)` — the phase the site actually reached, never a hand-set one — and the result is re-read: `decision BURNED`, `consumed True`, `still_reserved False`, ledger digest, `atomicity NOT_CLAIMED` |
| Never claim transactional atomicity | `terminal_state.atomicity` | `NOT_CLAIMED`, `two_writes: ["completion_ledger.json","consumption_state.json"]` in every report |
| Caller defaults fail closed | `execution_declaration_from_result`, `_spec_custody`, `_verify_issuance_key_identity`, N10 relabelling control | absence and disagreement each have a named refusal; no path substitutes a value |

**A real defect found by writing the test:** the new identity check called `hmac.compare_digest`
without importing `hmac` in `empirical_runner` — a `NameError` on the issuance path that no
contract test had reached. Fixed (`import hmac`), and the test that found it is
`test_r06_the_issuance_key_must_be_the_authority_role_key`.

**N10, corrected.** A relabelled TEST envelope is now refused first by the
accepted-genuine verifier's `unsigned_bindings_appended` (the test document carries a
`bindings` block the genuine format never has), and then by `issuance_domain_mismatch` /
`issuance_domain_is_fabricated` on the same document with that block removed. The control
asserts **both**, and the campaign's expected-refusal set for N10 names all three — so
neither gate can regress unnoticed.

---

## 7. The six-finding closure matrix

| Finding | Contradiction removed | Production locations | Focused evidence |
| --- | --- | --- | --- |
| **R01** | signing appended what verification refused | `empirical_issuance.py:455, 575, 594, 126, 151`; `empirical_runner.py:2023` | 4 tests, `test_r01_*` (sign→verify parity, doctored refusal, supplemental MAC, complete verifier) |
| **R02** | declaration hard-coded; two names for one document | `empirical_runner.py:1124, 1087, 1713` | 2 tests, `test_r02_*` (AST equality of the two names; derivation on both domains) |
| **R03** | fallback authority/reservation position | `empirical_runner.py:1216, 943`; `empirical_campaign.py:676` | 2 tests, `test_r03_*` |
| **R04** | custody re-derived at every hop | `empirical_candidate.py:1284`; `empirical_runner.py:721, 853, 959, 1040, 1258`; `empirical_connected.py:463` | 2 tests, `test_r04_the_spec_custody_*`, `test_r04_a_portable_leg_*` + the existing R04 tests |
| **R05** | absent credential counted as a structural failure | `empirical_native_context.py:259`; `empirical_campaign.py:1226` | 2 tests, `test_r05_the_probe_reports_structural_readiness_without_a_credential`, `test_r05_a_missing_credential_is_never_a_structural_failure` |
| **R06** | optional ledger, unattested key, no terminal burn | `empirical_runner.py:1628, 1741, 2023`; `empirical_campaign.py:789, 1034` | 3 tests, `test_r06_*` |

---

## 8. Focused execution results (the published implementation as the test subject)

No replacement dictionaries and no patched production consumers: every test below calls the
published functions. Where a Windows kernel or the owner's runtime is unavailable, the
substitute is **labelled** (`SIMULATED_WINDOWS_OBSERVATION`) and is the accepted session's
observable contract, not a re-implementation of the logic under test.

```
tests/experiments/test_term1_a2_v13r1_connected_cli.py                39 passed
tests/experiments/test_term1_a2_empirical_issuance.py                 34 passed

tests/experiments/test_term1_a2_v13r1_connected_cli.py
+ test_term1_a2_empirical_connected_execution.py
+ test_term1_a2_empirical_native_integration.py
+ test_term1_a2_v13_corrective.py                                      186 passed

all five files together (one invocation)                              220 passed, 0 failed
```

The V13-R1 contract file grew from 26 to 39 tests; the 13 new ones are the R2 findings
(`test_r01_*` ×4, `test_r02_*` ×2, `test_r04_the_spec_custody_*`,
`test_r04_a_portable_leg_*`, `test_r05_the_probe_*`,
`test_r05_a_missing_credential_*`, `test_r06_*` ×3). No full regression campaign was run,
per the instruction.

### Portable preservation campaign (actual, as a subprocess)

```
$ python -m term1_ai_worker.empirical_campaign --mode portable --root <fresh> --report <json>
exit 0

counts           {controls 15, passed 14, failed 0, not_claimed 1}
classifications  {EXECUTED_PASS 3, EXECUTED_REFUSAL 11, REQUIRES_NATIVE_WINDOWS 1}
fully_passed     false          no_required_control_failed true
out_of_scope     [N3]           required_controls_unexecuted []
declaration      PORTABLE_STAGED / SIMULATED_CAPTURE_BYTES / genuine_eligible false
                 disqualifiers [fabricated_authority_domain, synthetic_artifact_origin,
                 portable_execution, simulated_custody, simulated_observations_present]
terminal_state   COMMITTED, consumed true, still_reserved false, consistent true,
                 reconciliation ALREADY_TERMINAL, atomicity NOT_CLAIMED
per control      N0 EXECUTED_PASS · N1 EXECUTED_PASS · N2 issuance_sibling_set_wrong ·
                 N3 REQUIRES_NATIVE_WINDOWS/not_claimed · N4 empirical_malformed ·
                 N5 issuance_controls_incomplete · N6 UserWarning ·
                 N7 empirical_authorization_already_consumed ·
                 N8 empirical_authorization_revoked · N9 empirical_high_water_regressed ·
                 N10 issuance_domain_is_fabricated · N11 EXECUTED_PASS ·
                 N12 simulated_custody_insufficient · N13 issuance_cleanup_incomplete ·
                 N14 structural_claim_as_measurement
```

Evidence: `docs/term1/evidence/TERM1_A2_V13R2_CAMPAIGN_PORTABLE_20261202.json`
(13 737 bytes, sha256 `8bf6cd921bc48b6fb0e88b7711944869e62fa07362ccb5ac0bbdbc8bf6b60eb4`).
**Preservation result:** identical control classifications and the same 15/14/0/1 counts as
the accepted V13-R1 run (`7d4f325d…`) — the R2 corrections changed no campaign outcome.

---

## 9. The four separate gates

| Gate | Status |
| --- | --- |
| **A — fabricated native campaign handoff readiness** | **READY.** The fabricated native campaign remains executable without genuine authority provisioning: no `OPERATIONAL_BOUNDARY` is required, the fabricated route builds, the spec/manifest/leg/continuity/cleanup/record chain runs, and the result is `genuine_eligible false` by construction. Exercised by the 39-test contract file on a Windows-shaped host. |
| **B — actual Windows execution status** | **NOT EXECUTED — NOT CLAIMED.** No Windows host exists here. §11 is the command; the required observations below are what would make it true. |
| **C — genuine issuance cryptographic contract readiness** | **READY (contract), NOT EXERCISED (authority).** Signing and verification are in one format, the supplemental MAC binds the extra bindings to one envelope, the issuance key identity is bound to the boundary's role key, and the terminal state is positively established. Exercised with segregated fabricated keys and records; the operational path still refuses at `_require_operational_boundary`. |
| **D — genuine operational authorization status** | **NOT PROVISIONED.** `OPERATIONAL_BOUNDARY is None`; `provision_genuine_authority` and `register_genuine_authority` refuse by design; `_VERIFIED_ROOTS` is empty and is not writable by a patched global. |

---

## 10. Preservation

Unchanged, verified by the campaign and by `git diff --name-only 88d755f..<head>`
(15 paths: the 6 production modules, 3 test files, 2 corrected documents, the packet
and 3 evidence artifacts — all enumerated in §12):

* Arena 1, Arena 2, `main`, the accepted V8 infrastructure, the original model bytes, the
  dataset, the five-feature order, the calibration, and the SHAP/LIME policies — **no file
  under those paths appears in the diff**.
* no retraining, no environment rebuild, no original-artifact access (`REAL_A2=NOT_RUN`), no
  backend or database change, no genuine authority provisioning, no genuine evidence
  issuance, no A3/B/C3 activation, **no merge**.
* D1–D10 unchanged. The exit-code contract (0/1/2/3) unchanged and re-verified above.

---

## 11. Final PowerShell commands (exact, for the owner's host, to be run after Central accepts)

`E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe` and the workspace parent
`E:\CAI-A2-Native-Work` are the real paths carried forward from the accepted V8/V13 packets.
Run from the Session 40 candidate worktree.

### 11.1 Read-only readiness (no credential, creates nothing)

```powershell
Set-Location -LiteralPath "<the Session 40 candidate worktree>"
& "E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe" -m term1_ai_worker.empirical_campaign --probe-only --worker-account "CAI-A2-Worker\cai-a2-worker" --worker-python "E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe" --workspace "E:\CAI-A2-Native-Work"
```

Expect: `"mutations": "none"`, `"credential_requested": false`,
`"structurally_ready": true`, `"ready_except_credential": true`,
`"stages": {"structural": [], "runtime": [], "credential": ["password_buffer_present"]}`,
`"prerequisites_satisfied": false`, **exit 0**. A non-empty `structural` or `runtime` stage
is the only "not ready" answer, and it names exactly what to fix; nothing was created and no
authorization was spent.

### 11.2 The fabricated native campaign (no genuine authority required)

```powershell
& "E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe" -m term1_ai_worker.empirical_campaign --mode native --worker-account "CAI-A2-Worker\cai-a2-worker" --custodian "$env:USERDOMAIN\$env:USERNAME" --worker-python "E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe" --workspace "E:\CAI-A2-Native-Work" --root "E:\CAI-A2-Native-Work\run-20261202" --report "E:\CAI-A2-Native-Work\native-campaign-20261202.json"
```

The credential is typed at the console prompt (`getpass`), or piped on stdin with
`--password-stdin` in an unattended shell. It is refused as an argument and refused as an
environment variable, by name.

Required in that report, all of them or it is not a native run:

* `declaration.execution_mode == "NATIVE_PROTECTED_SESSION"`;
* `declaration.measured_custody == "NATIVE_HANDLE_PINNED"`;
* `declaration.genuine_eligible == false` with disqualifiers exactly
  `["fabricated_authority_domain", "synthetic_artifact_origin"]`;
* `execution.native_observations.observation_classes` with `created_suspended`,
  `job_bound_before_resume`, `descendants_terminated_verified`,
  `active_job_processes_remaining` all `OBSERVED_HERE`, and no `SIMULATED_SUBSTITUTE`;
* `controls[N3].classification == "EXECUTED_PASS"` with
  `detail.direct_termination_evidence: true`;
* `counts.not_claimed == 0` and `fully_passed == true`;
* `terminal_state.ledger_decision == "COMMITTED"`, `consistent: true`,
  `atomicity: "NOT_CLAIMED"`.

**Stop and report to Central — do not retry —** if `fully_passed` is false, any control is
`REQUIRES_NATIVE_WINDOWS`, a control failed, the probe reports `platform_windows: false` or
`native_session_available: false`, or the exit code is 2/3. A failed native campaign has
BURNED its authorization by design; re-run with a new `--root`, never by editing source,
constructing routes, regenerating keys, or regenerating anything under the old root.

### 11.3 Focused suites (optional, if Central wants the numbers re-produced)

```powershell
& "E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe" -m pytest tests\experiments\test_term1_a2_v13r1_connected_cli.py tests\experiments\test_term1_a2_empirical_issuance.py tests\experiments\test_term1_a2_empirical_connected_execution.py tests\experiments\test_term1_a2_empirical_native_integration.py tests\experiments\test_term1_a2_v13_corrective.py -q
```

Expected on the owner's host: the same tests pass, and the Windows-only ones stop needing
their labelled substitutes.

---

## 12. Changed paths

Modified (production, 6):

* `term1_ai_worker/empirical_issuance.py` — R01 (accepted envelope unchanged, nothing
  appended, `GENUINE_BINDING_AUTHENTICATION`, `_verify_genuine` rewritten)
* `term1_ai_worker/empirical_runner.py` — R01/R02/R03/R04/R06 (`_verify_issuance_key_identity`,
  `execution_declaration_from_result`, `_declared_domain_and_origin`, `_spec_custody`,
  `_ReservationRoute` ticket required, `_snapshot_view` no default, mandatory ledger and
  positive terminal state, `import hmac`)
* `term1_ai_worker/empirical_candidate.py` — R04 (`EmpiricalExecutionTicket.custody`)
* `term1_ai_worker/empirical_native_context.py` — R05 (staged readiness probe)
* `term1_ai_worker/empirical_campaign.py` — R05 (staged verdict + staged refusal), R06 (N1
  terminal burn), N10 corrected, N1 custody from the ticket
* `term1_ai_worker/empirical_connected.py` — R04 (portable snapshot view bound to the ticket)

Modified (tests, 3):

* `tests/experiments/test_term1_a2_v13r1_connected_cli.py` — 13 new R2 tests (26 → 39)
* `tests/experiments/test_term1_a2_empirical_native_integration.py` — passes the authorized
  custody at the two spec builders that had relied on the removed default
* `tests/experiments/test_term1_a2_v13_corrective.py` — same, at two builders

Modified (documentation, 2):

* `docs/term1/TERM1_A2_V13_R1_EXECUTABLE_HANDOFF_20261202.md` — §4.1 expectation corrected
  (R05)
* `docs/term1/TERM1_A2_V13_NATIVE_EXECUTION_CLOSURE_20261202.md` — §7 step 1 uses the staged
  probe (R05)

New (4):

* `docs/term1/TERM1_A2_V13_R2_BOUNDED_CONTRACT_RECONCILIATION_20261202.md` (this file)
* `docs/term1/evidence/TERM1_A2_V13R2_CAMPAIGN_PORTABLE_20261202.json`
* `docs/term1/evidence/TERM1_A2_V13R2_CONNECTED_CLI_SIMULATED_20261202.json`
* `docs/term1/evidence/TERM1_A2_V13R2_DIGEST_LIST_20261202.json`

---

## 13. Remaining limitations (stated, not papered over)

1. **Native Windows execution: NOT EXECUTED.** No Windows host. Gate B stays open; §11.2 is
   the command and the observation list.
2. **Genuine issuance: contract complete, authority absent.** Every genuine path was exercised
   with segregated fabricated keys and records; the operational path refuses at
   `_require_operational_boundary` because `OPERATIONAL_BOUNDARY is None`. Gate D is not
   provisioned and this packet does not provision it.
3. **Transactional atomicity: NOT CLAIMED, everywhere.** The completion ledger and the
   consumption state are two writes; the reconciliation that reads them back is
   deterministic and reports `ALREADY_TERMINAL`, and every report says `NOT_CLAIMED`.
4. **The identity check is Ed25519-specific by construction.** `_verify_issuance_key_identity`
   derives a public key from the supplied seed; a non-seed key refuses by name
   (`issuance_key_not_a_signing_key`) rather than being accepted unverified.
5. **Windows-facing substitutes.** The protected session, the token verification, the
   standalone runtime's pins and the N3 kernel surface are substituted on this host, each
   labelled `SIMULATED_WINDOWS_OBSERVATION`; the worker program itself is a real subprocess
   and its report is the bytes it really wrote.
6. **The owner's original artifact was never accessed** (`REAL_A2=NOT_RUN`), and no
   historical admission was made.

---

**Stopping for Central Engineering review.** Nothing further will be executed from this
packet: gate B requires the owner's Windows host, and gates C/D require provisioning that is
`NOT_AUTHORIZED`. `MERGE=HOLD`.
