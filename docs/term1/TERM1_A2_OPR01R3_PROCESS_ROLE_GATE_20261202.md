# OPR-01-R3 — Final Process and Role Connectivity Gate

**Lane** `ARENA_3` · **Checkpoint** `OPR_01_R3` · **date** 2026-12-02
**Branch** `arena/b7a7d9ec-cardioassist-ai`
**Based on** `8774493` — the R2 HEAD Central verified (tree prefix `36d32aae`)
**Accepted executable baseline preserved** `3f14152` (tree `9988487c…`), V13-R5 native
evidence anchor, **15/15**. Nothing below relabels it.

Central found four remaining contradictions in the R2 production source. All four were
real, and all four are corrected here in executable code. The fifth requirement — that
the connectivity be proved through the real dispatcher in separate processes — produced
the test suite this checkpoint is really about.

---

## 0. Verdict

| key | value |
|---|---|
| `CHECKPOINT` | `OPR_01_R3` |
| `V13_R5_NATIVE_ACCEPTANCE` | `PRESERVED_15_OF_15` |
| `F01_EXECUTION_CONTEXT_ORDER` | `VERIFIED` |
| `F02_REVIEW_ROLE_SEPARATION` | `VERIFIED` |
| `F03_ISSUANCE_VERIFICATION_LIFECYCLE` | `VERIFIED` |
| `F04_CONCURRENT_STATE_UPDATE` | `VERIFIED` |
| `F05_REAL_SUBPROCESS_CONNECTIVITY` | `VERIFIED` |
| `OWNER_CRYPTOGRAPHY_DEPENDENCY` | `PASS` — owner probe, not re-derived here |
| `PORTABLE_PRESERVATION` | `PASS` — 15 / 14 / 0 / 1, §6 |
| `OPERATIONAL_INTERFACE_READINESS` | `BLOCKED` on one named artifact gate, §7 |
| `ACTUAL_OPERATIONAL_EXECUTION` | `NOT_RUN` |
| `REAL_A2` | `NOT_RUN` |
| `OPERATIONAL_AUTHORITY_PROVISIONING` | `NOT_AUTHORIZED` |
| `ORIGINAL_ARTIFACT_ACCESS` | `NOT_AUTHORIZED` |
| `ORIGINAL_ARTIFACT_EXECUTION` | `NOT_AUTHORIZED` |
| `GENUINE_EVIDENCE_ISSUANCE` | `NOT_AUTHORIZED` |
| `MODEL_RETRAINING` | `NOT_AUTHORIZED` |
| `HISTORICAL_ADMISSION` | `CLOSED` |
| `A3` · `B` · `C3` · `MERGE` | `HOLD` · `HOLD` · `HOLD` · `HOLD` |

---

## 1. Identity

```text
HEAD    60054485e2df765202186f75ee67c870b6a210a7
TREE    d6438b22b41a13ea33390aed0e83a5286601cb48
PARENT  11de1b0fbfc5901aa138a2cbd5413eba32da283a
BASE    87744933095959f6db92fe02948f9b2136f1603f   (R2, verified by Central)
```

### Recovery note (§10 of the instruction)

This session began with the sandbox reset again: `HEAD` was back at `1e5ada7`, `/tmp/vr5`
was gone, and the working tree held only the pre-existing material. The published R2
lineage survived on the remote, so the recovery was: `git fetch origin
arena/b7a7d9ec-cardioassist-ai` → `git reset --mixed FETCH_HEAD` → confirmed
`HEAD 8774493` / `TREE 36d32aae` — **the tree prefix Central expected**, before any change
was made. No history was reconstructed from the base branch, and nothing was force-pushed.

---

## 2. F01 — execute authentication order

**Central's finding, confirmed in the R2 source.** `phase_execute` read
`session.facts("authorize")` at line ~1317, and `Session.facts` authenticates with
`operational_mac_key()`, which reads the key from the boundary installed **in this
process**. A fresh CLI process had no boundary yet, so its first act was to demand the key
that the later phase would have installed.

The sequence is now exactly the one Central specified, and each step is gated on the step
before it:

| # | step | in `phase_execute` |
|---|---|---|
| 1 | protected authority + approved expectation | `load_trust_anchor`, `session.require_binding` |
| 2 | running source identity | `verify_running_source` |
| 3 | approved state-directory binding | `_approved_or_refuse` |
| 4 | operational context | `establish_operational_boundary` |
| 5 | authenticated session facts | `session.facts("authorize")` |
| 6 | durable single-use state | `LocalConsumptionState`, `CompletionLedger` |
| 7 | native credentials | `_resolve_native` (after every durable gate) |
| 8 | one orchestrator call | `run_native_empirical_verification` |

Proved three ways: a source-order assertion, a runtime spy recording
`["source", "state_dir", "boundary"]` before the facts are read, and a fresh subprocess
that gets **past authentication** and stops at the native credential boundary
(`native_password_unavailable`) — not at `mac_key_absent`, which was the R2 failure.

## 3. F02 — review role separation

This was the deepest finding, and Central was right that it was a contradiction rather
than a bug: the independent reviewer must not hold the producer HMAC key, yet the review
path needed that key to authenticate the handoff.

**Resolved by separating the flow, not the cryptography.** The existing accepted
mechanisms are unchanged — the same `REVIEW_FIELDS` document, the same Ed25519 review
anchor, the same `evidence.verify_review_record`, the same `canonical_review_digest`.

| step | side | holds | what it does |
|---|---|---|---|
| `review-prepare` | **custodian** | producer HMAC key | establishes the context, runs `load_result_package` (the keyed handoff check), emits a closed **REQUEST** and a closed **VERIFICATION** |
| `review` | **reviewer** | review private key only | reads those two documents, establishes **public authority only**, verifies the custodian's verification against the session, signs, and has the signature verified |

* The producer-keyed result identity is checked **once, by its holder**, in
  `review-prepare`. It is not delegated and not skipped.
* The verification binds the handoff with a `SESSION`-domain keyed MAC — the same
  construction under a different domain — so binding it does not publish the producer
  key's own receipt.
* The reviewer's route is `_PublicRoleView`: five approved public facts and nothing else.
  It is not `candidate.operational_boundary()`; a reviewer process cannot obtain the
  custodian's boundary and no longer needs to. It has no `producer_hmac_key`, and the
  reviewer asserts `producer_secret_held: False` in its report.
* `phase_review` has **no producer-key parameter at all**, and the dispatcher passes none
  to it.
* A substituted or forged verification is refused `verification_not_the_recorded_one`.
* A technical-only handoff is now refused **custodian-side**, before any reviewer sees it
  — earlier and stricter than R2.

## 4. F03 — issuance and verification lifecycle

**Central's finding, confirmed.** Both phases reopened *public* authority and then asked
for the *installed* boundary. A fresh issuance or verification process has neither, so
neither could run through the ordinary dispatcher.

Both now perform, in their own process: `verify_running_source` → `_approved_or_refuse` →
`establish_operational_boundary` (from the producer key, custodian custody) →
`reopen_public_authority` → `load_result_package`. The caller-supplied `boundary=`
parameter is gone from both phases, and **`main()` no longer accepts one at all** — the
last in-process substitute path is removed rather than merely unused.

`verify` also gained the distinction the review phases needed: `root` is the authority
store's directory, `source_root` is the reviewed code. Conflating them made
`verify_running_source` measure a temp directory, which is why several R2 phase calls now
take `source_root` explicitly.

## 5. F04 — the complete locked state update

**Central's finding, confirmed.** `Session.record` decided "already recorded?" against the
state the object had loaded, and took the lock only to write. Two processes could both
read, both modify, and sequentially replace — the second silently discarding the first.

The complete read-modify-write now happens under one lock:

* the latest protected state is re-read, re-validated and re-protection-checked **inside**
  the lock, immediately before replacement;
* a phase already recorded by another process is refused `already:<phase>`;
* a binding that changed under this object is refused `stale_binding`.

Proved with real processes and real objects, not a mock: one session object loads, a
second updates the file, and the first is refused; the completed phase survives intact and
still authenticates. A genuinely new phase from a stale object still lands, so the lock
is not merely obstruction.

**Not claimed:** rollback protection (restoring an older valid state file intact is not
detected) or resistance to a compromised custodian. The durable consumption state and
completion ledger remain the authoritative single-use mechanism, untouched.

## 6. F05 — the phase dependency matrix, executed

Every production phase, its protected inputs, live context, role key, product and next
consumer — and the refusal boundary on this host:

| phase | protected inputs | live context | role key | produces | next consumer | refusal here |
|---|---|---|---|---|---|---|
| `readiness` | store, commitment, anchor | none | none | report | operator | read-only, passes |
| `authority` | store, commitment, anchor | running source | none | session binding | `install` | passes |
| `install` | + producer key file | + MAC context | producer | keyed `install` record | `authorize` | passes |
| `authorize` | + capture inventory | + MAC context | producer | ticket, signed docs | `execute` | **artifact access** |
| `execute` | + approved state dir | + MAC context, OS session | producer | result package | `review-prepare` | native credential |
| `review-prepare` | + result handoff | + MAC context, source | producer | request + verification | `review` | passes (needs handoff) |
| `review` | request + verification | public authority only | review | signed review | `issue` | needs handoff |
| `issue` | + review document | + MAC context, source | producer + issuance | issued envelope | `verify` | **genuine gate** |
| `verify` | + issued document | + MAC context, source | producer + issuance | verification receipt | operator | needs envelope |

Executed through `python -m tests.experiments._opr_r2_child <phase>` — a **real separate
interpreter** running `interface.main()` per invocation. The suite fails if a phase
depends on an installation made only in a previous interpreter, because nothing is
prepared in-process.

Explicit positive artifact-independent tests (§5 of the instruction):
MAC context established before use (a fresh `install` writes a `KEYED_OPERATIONAL_MAC`
record); custodian-side preparation checks the handoff; reviewer-side verification without
the producer secret; real signature production **and** verification against the store's
review anchor; issuance input reconstruction (`_rebuild_ticket` from the handoff);
verification expectation reconstruction (`expected_facts`); concurrent session updates.
Only the Windows DACL/ancestry/restricted-logon seams are substituted, applied inside the
child, labelled, and unable to make a run native.

---

## 7. Results — exact counters

### 7a. Focused suites

```text
pytest test_term1_a2_opr01r3_process_role_gate.py \
       test_term1_a2_opr01r2_fresh_process.py \
       test_term1_a2_opr01r2_contract_matrix.py \
       test_term1_a2_opr01r2_protected_storage.py \
       test_term1_a2_opr01r1_connected_owner_cli.py \
       test_term1_a2_opr01_owner_interface.py \
       test_term1_a2_seam_connected.py

169 passed, 0 failed        (2 min 1 s)
```

Per suite: R3 process/role gate **20** · R2 fresh-process 11 · contract matrix 7 ·
protected storage 9 · connected owner CLI 45 · owner interface 12 · seam connected 65.

The R3 suite breaks down as F01 2, F02 5, F03 2, F04 3, F05 5, plus the positive chain 4.

### 7b. Wider regression — carried forward, and qualified

```text
pytest tests/experiments        (clean tree, 19 min 49 s)

8 failed, 2387 passed, 20 skipped, 35 errors
```

That is the R2 baseline (2367 passed / 8 failed / 20 skipped / 35 errors) **plus** the 20
new R3 tests, with the same eight failures and the same 35 collection errors. **The full
repository is not green and is not described as green.** Exact known-failure identities,
for later integration review:

```text
test_ai9_paired_synthetic.py::test_cli_exclusive_new_external_json_and_deterministic_content
test_offline_fixture_pack.py::test_golden_replay
test_research_evidence.py::test_not_requested_lime_is_not_claimed_as_computed
test_research_evidence.py::test_package_exports_and_module_execution_without_warning
test_rh04_issue132_environment_class.py::test_untrusted_environment_variables_are_never_echoed[env0]
test_rh04_issue132_environment_class.py::test_untrusted_environment_variables_are_never_echoed[env1]
test_rh04_issue132_environment_class.py::test_untrusted_environment_variables_are_never_echoed[env2]
test_term1_admission_checkpoint.py::test_full_pipeline_on_simulated_synthetic_bundle_only

ERRORS  test_research_evidence.py        25  (collection; `alembic` absent in this sandbox)
        test_rh04_report_assembly.py     10  (collection; same)
```

The eight were proved pre-existing by checking out `29768a6` (R1) and running exactly
those node ids: `8 failed`. `OPERATIONAL_INTERFACE_FAILURES = 0`.

### 7c. Portable preservation

```text
CONTROLS=15   PASSED=14   FAILED=0   NOT_CLAIMED=1
N3=REQUIRES_NATIVE_WINDOWS (observed: not_claimed)
fully_passed=False   (correct off Windows)
EXIT_CODE=0
```

Artifact: `docs/term1/TERM1_A2_OPR01R3_CAMPAIGN_PORTABLE_20261202.json`
bytes **15153**, sha256 **17803A25F88CD1D070B7965256FA547682A5A7252C09DC16044CA89BC5BF5F0A**

---

## 8. The one remaining blocker, stated exactly

`OPERATIONAL_INTERFACE_READINESS=BLOCKED`, on exactly one gate:

`install_operational_boundary` → `load_boundary_with_producer_key` →
`provision_boundary(test_only=False)` hard-wires operational authority to the **ratified
original artifact**. `authorize` authenticates a capture of that artifact's six siblings,
and reading those bytes is `ORIGINAL_ARTIFACT_ACCESS=NOT_AUTHORIZED`.

So the chain stops at `authorize`, and `execute`/`review`/`issue`/`verify` cannot complete
end-to-end here. This is a **named blocker, not a defect**: nothing in R3 changes the
target rule, relaxes an artifact gate, or lets a fabricated capture install. The three
routes and their status are unchanged from R2:

| route | status |
|---|---|
| read the original artifact | prohibited |
| relax the target rule so a fabricated capture installs | prohibited — weakens a trust gate |
| exercise every artifact-independent obligation on the installed boundary | **done** |

This is why the owner procedure below stops before execution: `authorize` needs the
owner's artifact bytes, and that is a separately authorized gate.

---

## 9. Owner procedure — the next separately authorized gate

Copy-paste, no source editing, no pseudocode. Run on the owner host. **This procedure
stops before execution**; review and issuance are later, separately authorized gates.

```powershell
# ---------------------------------------------------------------------------
# 0. Immutable candidate verification.  Stop if either value differs.
# ---------------------------------------------------------------------------
$EXPECTED_HEAD = "60054485e2df765202186f75ee67c870b6a210a7"
$EXPECTED_TREE = "d6438b22b41a13ea33390aed0e83a5286601cb48"

cd <the reviewed checkout>
git rev-parse HEAD                 # must equal $EXPECTED_HEAD
git rev-parse "HEAD^{tree}"        # must equal $EXPECTED_TREE
git status --porcelain             # MUST print nothing: a dirty tree is refused
                                   # by verify_running_source, by design

# ---------------------------------------------------------------------------
# 1. Existing standalone runtime bootstrap.  No rebuild, no install.
#    Central's probe: PYTHON=3.12.9, CRYPTOGRAPHY=50.0.2, ED25519_IMPORT=PASS.
# ---------------------------------------------------------------------------
$PY = "E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe"
& $PY -c "import sys, cryptography; print(sys.version); print(cryptography.__version__)"
& $PY -c "from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey; print('ED25519_IMPORT=PASS')"
# This proves the IMPORT works. It does NOT sign anything: no operational,
# review or issuance key is used by this step.

# ---------------------------------------------------------------------------
# 2. Read-only readiness.  Mutates nothing; refuses authorizations.
# ---------------------------------------------------------------------------
& $PY -m term1_ai_worker.operational_interface readiness `
     --root "E:\CAI-A2-Native-Work\authority" `
     --session "E:\CAI-A2-Native-Work\session.json" `
     --trust-anchor "E:\CAI-A2-Native-Work\trust_anchor.json"
# Expect: mutations=none, authority_provisioning=NOT_AUTHORIZED,
#         original_artifact_access=NOT_AUTHORIZED, phases=[all nine]

# ---------------------------------------------------------------------------
# 3. Required authority material.  Every path below must already exist and be
#    protected storage owned by the owner.  Nothing here is created by a command.
# ---------------------------------------------------------------------------
#   E:\CAI-A2-Native-Work\authority\operational_anchor_store.json
#   E:\CAI-A2-Native-Work\authority\operational_anchor_commitment.json
#   E:\CAI-A2-Native-Work\trust_anchor.json
#   E:\CAI-A2-Native-Work\secrets\producer_hmac.key     (owner custody)
#   E:\CAI-A2-Native-Work\secrets\review_private.key    (REVIEWER custody, not owner)
#   E:\CAI-A2-Native-Work\secrets\issuance_private.key  (ISSUANCE custody)
#   E:\CAI-A2-Native-Work\consumption\                 (the APPROVED state dir)

# ---------------------------------------------------------------------------
# 4. Custodian role: authority, then install.  Two separate processes.
# ---------------------------------------------------------------------------
& $PY -m term1_ai_worker.operational_interface authority `
     --root "E:\CAI-A2-Native-Work\authority" `
     --session "E:\CAI-A2-Native-Work\session.json" `
     --trust-anchor "E:\CAI-A2-Native-Work\trust_anchor.json"
# Expect exit 0. A refusal here names its field (commit / tree / commitment / ...).

& $PY -m term1_ai_worker.operational_interface install `
     --root "E:\CAI-A2-Native-Work\authority" `
     --session "E:\CAI-A2-Native-Work\session.json" `
     --trust-anchor "E:\CAI-A2-Native-Work\trust_anchor.json" `
     --producer-key "E:\CAI-A2-Native-Work\secrets\producer_hmac.key" `
     --state-dir "E:\CAI-A2-Native-Work\consumption"
# Expect exit 0, installed=true, test_only=false.  This process's MAC context is
# built HERE; the next process builds its own again (F01).

# ---------------------------------------------------------------------------
# 5. Custodian role: authorize the ratified artifact.  THIS IS THE GATE.
#    It needs the artifact's six sibling bytes.  If ORIGINAL_ARTIFACT_ACCESS is
#    not separately authorized, STOP HERE.
# ---------------------------------------------------------------------------
& $PY -m term1_ai_worker.operational_interface authorize `
     --root "E:\CAI-A2-Native-Work\authority" `
     --session "E:\CAI-A2-Native-Work\session.json" `
     --trust-anchor "E:\CAI-A2-Native-Work\trust_anchor.json" `
     --authorization "E:\CAI-A2-Native-Work\authorization.json" `
     --captured-dir "E:\CAI-A2-Native-Work\captured" `
     --producer-key "E:\CAI-A2-Native-Work\secrets\producer_hmac.key" `
     --state-dir "E:\CAI-A2-Native-Work\consumption"
# Expect exit 0 with authorization_id + lane, or a refusal naming the failed gate.

# ---------------------------------------------------------------------------
# 6. EXPLICIT EXECUTION STOP.
# ---------------------------------------------------------------------------
#   *** DO NOT RUN `execute` IN THIS GATE. ***
#   `execute` launches the accepted native orchestrator against the ratified
#   artifact. It is `ORIGINAL_ARTIFACT_EXECUTION=NOT_AUTHORIZED` until a
#   separate authorization is issued, and it consumes the single-use grant.
#   When that gate opens, it is exactly ONE command, run once:
#
#   & $PY -m term1_ai_worker.operational_interface execute `
#        --root "E:\CAI-A2-Native-Work\authority" `
#        --session "E:\CAI-A2-Native-Work\session.json" `
#        --trust-anchor "E:\CAI-A2-Native-Work\trust_anchor.json" `
#        --captured-dir "E:\CAI-A2-Native-Work\captured" `
#        --producer-key "E:\CAI-A2-Native-Work\secrets\producer_hmac.key" `
#        --state-dir "E:\CAI-A2-Native-Work\consumption" `
#        --worker-python "E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe" `
#        --workspace "E:\CAI-A2-Native-Work" `
#        --worker-account ".\cai-a1-stage-worker"
#   The worker password is read from the console or one stdin line; it is
#   refused in argv and never written to the session.

# ---------------------------------------------------------------------------
# 7. Review, then issuance — LATER, SEPARATE gates.  Shown only so the split is
#    visible; do not run these in this gate.
# ---------------------------------------------------------------------------
#   custody:  review-prepare  --producer-key ... --output request.json
#                             --verification-output verification.json
#                             --source-root <checkout>
#   REVIEWER: review          --input request.json
#                             --verification-output verification.json
#                             --reviewer-key secrets\review_private.key
#                             --reviewer-id <approved reviewer> --output review.json
#                             (no producer key is accepted by this phase)
#   custody:  issue           --input review.json --issuance-key ...
#   verify:   verify          --input issued.json  --issuance-key ...
```

**Genuine remaining blocker, identified honestly:** step 5. `authorize` cannot complete
until the ratified artifact's sibling bytes may be read, and that is
`ORIGINAL_ARTIFACT_ACCESS=NOT_AUTHORIZED` in this checkpoint. Everything before it is
reachable and proved; everything after it is blocked by that one gate, not by the
interface.

---

## 10. Standing prohibitions (unchanged)

`OPERATIONAL_AUTHORITY_PROVISIONING=NOT_AUTHORIZED`;
`ORIGINAL_ARTIFACT_ACCESS=NOT_AUTHORIZED`;
`ORIGINAL_ARTIFACT_EXECUTION=NOT_AUTHORIZED`;
`GENUINE_EVIDENCE_ISSUANCE=NOT_AUTHORIZED`; `MODEL_RETRAINING=NOT_AUTHORIZED`;
`HISTORICAL_ADMISSION=CLOSED`; `A3=HOLD`; `B=HOLD`; `C3=HOLD`; `MERGE=HOLD`.

## 11. Honest statement of scope

* No operational, genuine, review or owner key was generated, read, copied or written.
  Every key in these tests is a TEST literal created inside the test that uses it.
* **No actual operational signing was performed on the owner host**, and none is claimed.
  Central's probe established that the cryptography *imports*; that is all it proves.
* The original artifact was **not** accessed. Its ratified identity constants are used
  because the installer's target rule names them.
* `ACTUAL_OPERATIONAL_EXECUTION=NOT_RUN`; `REAL_A2=NOT_RUN`;
  `GENUINE_EVIDENCE_ISSUANCE=NOT_AUTHORIZED`.
* Only Windows DACL/ancestry/restricted-logon operations are substituted. They are
  labelled in the child harness, in the tests, and in the produced artifact. Nothing here
  is described as a native observation.
* No fabricated-domain test is described as end-to-end operational execution, and no
  earlier refusal is presented as proof of a later phase's connectivity.
* The V13-R5 acceptance remains the record of its own execution at `3f14152`: report
  `A58A34FE…316F4AFC`, N1 state `E7549EE4…434554E`, N1 ledger `EC362905…51D9B3F7`.
  Nothing here re-derives, re-labels or reuses those values.

**Stop for Central review.**
