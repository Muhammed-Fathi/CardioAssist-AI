# OPR-01-R1 — Production Operational Interface Connectivity Correction (R01–R10)

**Lane** `ARENA_3` · **Checkpoint** `OPR_01_R1` · **date** 2026-12-02
**Branch** `arena/b7a7d9ec-cardioassist-ai`
**Supersedes** `TERM1_A2_OPR01_OPERATIONAL_READINESS_CORRECTION_20261202.md` (OPR-01,
`HEAD 9935690…` / tree `364c97f6…`), which remains the record of *that* checkpoint.
**Accepted executable baseline preserved** `3f14152` (tree `9988487c…`), V13-R5 native
evidence anchor. It is **not** relabelled: no V13-R5 number below is an OPR-01-R1 result.

Central accepted OPR-01's **source** corrections (F02/F03) and rejected the interface as
end-to-end executable. That rejection was correct: nine of the ten R-defects were real in
the published source. This checkpoint corrects them in executable code and separates,
explicitly, what is **proved by execution** from what is **proved only by construction**.

---

## 0. Verdict — the §14 keys Central asked for

| key | value |
|---|---|
| `LANE` | `ARENA_3` |
| `CHECKPOINT` | `OPR_01_R1` |
| `V13_R5_HISTORICAL_NATIVE_ACCEPTANCE` | `PRESERVED_15_OF_15` |
| `R01` | `VERIFIED` |
| `R02` | `VERIFIED` |
| `R03` | `VERIFIED` |
| `R04` | `VERIFIED` |
| `R05` | `VERIFIED` |
| `R06` | `VERIFIED` |
| `R07` | `VERIFIED` |
| `R08` | `VERIFIED` |
| `R09` | `VERIFIED` |
| `R10_CONNECTED_REGRESSIONS` | `PASS` — 492 passed, 0 failed (§7) |
| `PREEXISTING_FAILURES` | `RESOLVED` — the four `v13_corrective` failures (§8) |
| `PORTABLE_PRESERVATION` | `PASS` — `CONTROLS=15 PASSED=14 FAILED=0 NOT_CLAIMED=1 EXIT_CODE=0` |
| `OWNER_REPORT_PUBLICATION` | `PENDING_OWNER_TRANSFER` |
| `OPERATIONAL_INTERFACE_CONTRACT` | `READY` |
| `ACTUAL_OPERATIONAL_EXECUTION` | `NOT_RUN` |
| `REAL_A2` | `NOT_RUN` |
| `OPERATIONAL_AUTHORITY_PROVISIONING` | `NOT_AUTHORIZED` |
| `ORIGINAL_ARTIFACT_ACCESS` | `NOT_AUTHORIZED` |
| `ORIGINAL_ARTIFACT_EXECUTION` | `NOT_AUTHORIZED` |
| `GENUINE_EVIDENCE_ISSUANCE` | `NOT_AUTHORIZED` |
| `MODEL_RETRAINING` | `NOT_AUTHORIZED` |
| `HISTORICAL_ADMISSION` | `CLOSED` |
| `A3` · `B` · `C3` · `MERGE` | `HOLD` · `HOLD` · `HOLD` · `HOLD` |

`VERIFIED` means: **the defect is corrected in the published source, and the corrected
behaviour is exercised by a test that fails if the correction is reverted.** It does not
mean a native Windows observation exists — that is `N3`, still `REQUIRES_NATIVE_WINDOWS`.

---

## 1. The one thing this checkpoint may not do, and what it did instead

`install_operational_boundary` → `load_boundary_with_producer_key` →
`provision_boundary(test_only=False)` hard-wires operational authority to the **ratified
original artifact** (`empirical_candidate.ORIGINAL_ARTIFACT`) and replaces any caller
target with it. That is a correct target rule and was not touched.

Consequence, stated rather than engineered around: **the phase that needs artifact bytes
cannot complete here.** `authorize` authenticates a capture of the *ratified* artifact's
six siblings; reading those bytes is `ORIGINAL_ARTIFACT_ACCESS=NOT_AUTHORIZED`. There are
exactly three ways past that and two of them are prohibited:

| route | status |
|---|---|
| read the original artifact | **prohibited** (`ORIGINAL_ARTIFACT_ACCESS=NOT_AUTHORIZED`) |
| relax the target rule so a fabricated capture installs | **prohibited** (weakens a trust gate) |
| **exercise every artifact-independent obligation on the installed boundary, and record the artifact gate as an explicit blocker** | **done** |

So the R-tests split cleanly, and the packet says which is which:

* **Executed on the installed OPERATIONAL boundary** (`test_only=False`, produced by the
  real installer from real protected-format files): R01, R02, R04's dispatch, R05, R06,
  R07, R08, R09.
* **Blocked at the artifact gate, proved by refusal**: R03's *capture* authentication is
  proved on the fabrication path (real `authenticate_capture`, real producer HMAC, real six
  siblings); its *operational* call is proved to be the next statement after a capture read
  that cannot happen here. `authorize` therefore ends in
  `operational_interface_result_refused` / `artifact` — never in a success.

`OPERATIONAL_INTERFACE_CONTRACT=READY` describes the interface. It does not claim a run.

---

## 2. R01 — session state is not authority; a fresh process reaches the same authority

**Defect.** OPR-01 re-established "authority" by reading the session file: a phase entry
counted as authority, so the session JSON was the trust root.

**Correction.** Every phase that needs authority calls
`empirical_authority.load_operational_authority(root=…)` **in its own process** and then
`verify_against_trust_anchor` against the independently approved expectation. The session
is a *record* (R09) and cannot supply authority. `install` re-loads before installing.

**Proof (executed).**
`test_r01_authority_is_re_established_in_a_fresh_interpreter` starts a **new interpreter**
and shows (a) the same verified authority and the same commitment digest are reachable with
no session help, and (b) that process's `installed_operational_report()` is
`{"installed": False, "detail": "boundary_not_installed"}` — the per-process installation
is genuinely absent there, so an inherited session entry cannot be standing in for it.

## 3. R02 — the sanctioned trust path, and an independent expectation

**Defect.** OPR-01 verified the store against a commitment **derived from the same store**.
Two documents agreeing with each other prove only that someone wrote both.

**Correction.** `load_trust_anchor` reads a closed, versioned
(`term1.a2.operational-trust-anchor/v1`), 12-field approval record that is *not* derived
from the material it judges: the approved commitment digest, `commit`, `tree`,
`deployment_id`, the ten ratified identity keys, `owner_id`, `reviewer_id`, the approved
`state_dir` and `artifact_root`, `approved_at_utc`, `approval_basis`.
`verify_against_trust_anchor` compares field by field. `verify_running_source` measures the
**running** checkout (`git rev-parse HEAD` / `HEAD^{tree}`) and refuses a mismatch, and
refuses a **dirty** worktree — reviewed code means the reviewed bytes.

**Proof (executed).** Every half is independently necessary and names itself:
`commitment_not_approved`, `commit`, `tree`, `deployment_id`, `owner_id`, `reviewer_id`,
`artifact_identity`, `fields` (an extra or missing approval key), plus
`running_commit_not_approved` / `running_tree_not_approved` / `worktree_dirty` for the
running-source half. A self-consistent store with an unapproved commitment is refused.

## 4. R03 — `authorize` authenticates, it does not merely record

**Defect.** OPR-01 checked that three documents were non-empty and stored an id. That is
*document presence*; any string passed.

**Correction.** The phase runs the production gate order —
`authenticate_capture` → `validate_policy` → `verify_registry_entry` →
`authorize_empirical_execution` — and persists the **authenticated** policy, registry entry
and grant inline, each with its own digest, so a later phase hands back the document that
was authenticated rather than re-reading a file that may have changed. Decision time comes
from the clock (`_trusted_now_utc`), never from the caller. The capture is read only from
inside the approved `artifact_root`. Nothing is reserved and nothing executes:
`reserved=False`, `executed=False`, and the durable state is empty afterwards.

**Proof (executed).** `authenticate_capture` accepts a real inventory and **refuses a
changed byte** (`empirical_capture_unauthenticated`) and a **foreign artifact**
(`empirical_artifact_foreign`); `_captured_inventory` refuses
`capture_outside_approved_root`; `_rebuild_ticket` builds a real
`EmpiricalExecutionTicket` and refuses a substituted one (`ticket_digest`) and a
test-boundary one (`ticket_test_only`). The operational capture authentication is the
documented blocker of §1.

## 5. R04 — the command reaches the accepted orchestrator

**Defect.** `execute` required a Python callable injected by the caller, so the CLI could
never reach execution, and the accepted orchestrator was never called.

**Correction.** `phase_execute` calls
`runner.run_native_empirical_verification(route=…, state=…, test_only=False,
custody=CUSTODY_NATIVE, pair=…, password_buffer=…)` itself. The single remaining seam is
`native` — the **operating-system session** (protected staging, restricted logon, Job
Object), which cannot exist off Windows; it is labelled
`SUBSTITUTED_OPERATING_SYSTEM_SESSION` in every test that supplies it and cannot change
the route's mode: `test_only=False` is asserted on the observed call.

The credential is acquired **after** every durable gate has passed (`_DeferredNative`), so
a refused attempt never prompts for a password.

**Proof (executed).** With the dispatch intercepted only to *observe* it:
`test_only is False`, `custody == "NATIVE_HANDLE_PINNED"`, the route is
`_ProductionRoute`, `route.boundary is candidate.operational_boundary()` (the installed
object), the `pair`/`password_buffer` are the session's, and the refusal that follows is the
orchestrator's own. Structurally: no `run=` parameter, no `run_worker_leg`, no
`run_empirical_verification` (the rejected in-process route).

## 6. R05 — a closed, digest-bound handoff

**Defect.** OPR-01 returned the orchestrator's object to nobody and had no durable,
verifiable carrier for the facts the later phases need.

**Correction.** `RESULT_SCHEMA = term1.a2.operational-result/v1`, a **closed** field set
written atomically next to the session and digest-bound:
`ticket`/`ticket_sha256`, `report_bytes_sha256`/`len` (bytes **not** carried),
`worker_report_identity`/siblings, `native_observations`/`observation_classes`,
`intermediate_record`/digest, the **closed** `execution_declaration`, `completion`, the
ledger entry and its digest, `terminal_state`, `reservation`, `cleanup`,
`cleanup_verified`, `review_inputs`, `test_only_run`, and
`operating_system_substitutions` — the substitution is **disclosed inside the artifact**.
Explicitly absent: the producer HMAC key, the password, any private key, any signature,
raw captured bytes, raw report bytes, and even the role public keys.

**Proof (executed).** The field set is asserted closed; every required fact is non-empty;
the record digest equals the canonical digest; the ledger entry says `COMMITTED` and the
terminal state says consumed. The serialized document is scanned for the forbidden names
and for the store's role-key material. A round trip re-opens and re-derives, and an edited
record (`result_record`), an edited ledger entry (`result_ledger`), a handoff for another
authority (`binding_mismatch`) and a declaration that is not the closed document
(`declaration_fields`) are each refused.

## 7. R06 — review continuity, a real key object, a verified signature

**Defect.** OPR-01's route object had no `.boundary`; the reviewer's key was handed over as
**bytes** where the production API wants a key object; and the record was digested with
plain `json.dumps` while the production reviewer signs the **canonical** digest.

**Correction.** `_ReviewRoute(boundary=…)`; `_reviewer_key` turns the owner's existing seed
file into an `Ed25519PrivateKey` (and nothing else in the module touches key material);
`phase_review_prepare` reports and writes the **canonical** digest; `phase_review` requires
the approved reviewer role, refuses the owner, requires the **approved role's** key by
`key_id`, signs through `runner.review_completed_run`, and then **verifies** the signature
with the accepted `evidence.verify_review_record` — over a genuine provenance minted from
the root registered in this process (`_register_genuine_root`, which re-derives the
commitment from the loaded authority before registering it).

**Proof (executed).** The prepared digest equals both `_sha256(record)` and
`sha256(canonical_json(record))`; the written review has exactly `REVIEW_FIELDS`; the
accepted verifier accepts it and **refuses the same record under another key**; a wrong
key file is refused before signing (`reviewer_key_not_the_role_key`); a substituted record
is refused (`record_not_the_prepared_one`); a technical-only record is refused by the
production reviewer (`NOT_ISSUABLE_TECHNICAL_ONLY`); an unregistered root refuses
(`review_requires_verified_root`).

## 8. R07 — issuance receives real dependencies

**Defect.** OPR-01 passed `state=None` and `route=None`; the gate could never be satisfied
and the failure would have been a signature error, not a governance decision.

**Correction.** `phase_issue` reopens the **real** `LocalConsumptionState` and the **real**
`CompletionLedger`, rebuilds the authenticated ticket from the digest-bound handoff,
verifies the review document against the recorded review digest and against the record
digest, registers the verified root, and calls `runner.issue_genuine_evidence` with no
placeholder anywhere.

**Proof (executed).** With genuine, signed documents and the approved role keys, issuance
now passes key identity, review continuity, the `COMMITTED` ledger decision, the terminal
consumption state and the native PID, and refuses at the **declaration's own domain gate**:
`NOT_ISSUABLE_FABRICATED_DOMAIN` with `fabricated_authority_domain`. That is the honest
endpoint — the domain is fabricated because the authority this test can install is
test-only-by-construction. A wrong issuance key refuses **before** anything is signed
(`issuance_key_identity_mismatch`); a substituted review refuses
(`review_document_substituted`); a burned completion is refused as not-committed.

## 9. R08 — verification builds independent expectations

**Defect.** OPR-01 passed `expected=None`.

**Correction.** `phase_verify` builds `expected` with
`runner.expected_facts(boundary, ticket, state, queue, completion, execution, review_digest,
authorization_id, review_identity, review_siblings, …)` — from the live ledger and state,
the authenticated ticket and the review, **never** from the envelope under judgement — and
then calls `verify_issued_genuine_evidence(issued=…, issuance_key=…, expected=expected)`.

**Proof (executed).** The verifier's signature admits no caller-supplied expectation
(`{issued, issuance_key, expected}`); `expected_facts` requires every live source; a
document that is internally consistent but not expected is refused; `verify` refuses when
the issued document is absent or substituted.

## 10. R09 — the session record is a record, and single-use lives in the durable state

**Correction.** `SESSION_SCHEMA = …/v2`, closed 8-field document, **per-phase
`_binding_sha256`** over `(phase, session_id, anchor commitment, facts)`, single-write per
phase, a stale binding (another authority, changed approval) is refused, an `O_EXCL`
single-flight lock is taken, and every diagnostic is sanitized so no absolute path or
secret-bearing exception string is printed. The **authoritative** single-use gates are the
durable consumption state and the completion ledger, read fresh on every attempt.

**Proof (executed).** A hand-edited phase entry is detected (`tampered:<phase>`); a second
record of the same phase is refused; a v1 or open document is refused (`fields`); an
unknown phase is refused; a session bound to another commitment is refused
(`session_binding_stale`); a concurrent invocation is refused and the lock is released; a
secret-looking argv is refused **before** parsing and never echoed; diagnostics carry no
absolute path. Durably, a consumed authorization is refused on a **fresh session file**
(`authorization_consumed`).

## 11. R10 — the connected regression suite

`tests/experiments/test_term1_a2_opr01r1_connected_owner_cli.py` — **44 tests**. It is the
positive path OPR-01 lacked: production loaders, the production installer, the production
signing helpers, the accepted orchestrator, the accepted reviewer and verifier, the real
consumption state and the real completion ledger. Operating-system primitives only are
substituted, and each test that uses one says so.

Two OPR-01 refusal suites were **corrected, not weakened**, because the interface shape
changed (details in §13):

| file | change |
|---|---|
| `test_term1_a2_opr01_owner_interface.py` | the "no key material" scan now forbids key **generation** and pins the single function allowed to *load* an existing seed; "execute runs at most once" now asserts the closed-document refusal and adds a real one-attempt test; "no runner injected" now asserts the phase **calls** the production orchestrator; "issue without a review" follows the moved argument |

No assertion was deleted, skipped, xfailed or relaxed. Every correction makes the
expectation **match the corrected contract**, and each keeps a refusal assertion.

## 12. What is still blocked, and by what

| item | blocked by |
|---|---|
| `authorize` on the installed boundary | it authenticates a capture of the **ratified artifact's** six siblings; reading those bytes is `ORIGINAL_ARTIFACT_ACCESS=NOT_AUTHORIZED` |
| `execute` on the installed boundary | the same capture gate, and then the protected Windows session, which does not exist on this host |
| a committed genuine run | needs both of the above plus non-fabricated authority |
| genuine issuance | connected, and unreachable: it refuses at `NOT_ISSUABLE_FABRICATED_DOMAIN` |
| the owner's publication report | `PENDING_OWNER_TRANSFER` — no owner filesystem was accessed |

The owner's remaining acts, in order, on the Windows host: `readiness`, `authority`,
`install`, `authorize`, `execute`, `review-prepare`, `review`, `issue`, `verify` — nine
commands, no Python editing, no global assignment, no hand-built route objects.

## 13. The four pre-existing failures: stale expectations, not defects

`pytest tests/experiments/test_term1_a2_v13_corrective.py` failed four tests at the start
of this checkpoint. They were **stale expectations of a superseded contract**, and the
evidence is the accepted baseline itself:

* `git show 3f14152:term1_ai_worker/empirical_ledger.py` — the accepted 15/15 campaign's
  own tree already has **fifteen** phases, ending with three mandatory evidence phases
  (`report_identity_verified`, `custody_declared`, `execution_declaration_built`) after
  `record_built`;
* `b373cc0` is where `record_built` stopped being terminal; the four tests still encoded
  the pre-R3 **twelve**-phase contract.

The correction is in the tests, and it strengthens them: a `_reach_the_full_sequence(site)`
helper drives the real sequence to `ledger.PHASES[-1]`, and the assertions name
`ledger.MANDATORY_EVIDENCE_PHASES` rather than string literals. The premature-flag test now
asserts the burn **names** each missing mandatory phase
(`mandatory_evidence_invalid:report_identity_verified,custody_declared,execution_declaration_built`).
Nothing in `empirical_ledger` was changed to make them pass.
**Result: 78 passed, 0 failed.**

## 14. Portable preservation — exact counters

```text
$ python -m term1_ai_worker.empirical_campaign --report <path>     # portable mode

CONTROLS=15
PASSED=14
FAILED=0
NOT_CLAIMED=1
N3=REQUIRES_NATIVE_WINDOWS   (observed: not_claimed, why:
                              execution_mode_not_native,simulated_values_present)
EXIT_CODE=0
fully_passed=False           (correct: N3 is not claimable on this host)
```

Artifact published with this packet (portable mode only, no key material, no artifact
bytes):

```text
path   term1_ai_worker not touched; campaign report copied to
       docs/term1/TERM1_A2_OPR01R1_CAMPAIGN_PORTABLE_20261202.json
bytes  15153
sha256 8FBA63264FE5CEED6752359B6AB1336C7178A05497A5AC1E85CD1E25DE8366D8
```

`fully_passed=False` is the correct value and is not a regression: N3 requires a Windows
host. The profile is identical to OPR-01's.

## 15. Leak screening

Screened over every file changed by this checkpoint plus the published campaign artifact:
no private key, no seed, no password, no producer HMAC key, no genuine IDS, no
`issuance_key` value, no original-artifact bytes or digests outside the published constants
that already exist in source. The three TEST seed bytes appear only inside the test file
that generates them; the runtime secret-bearing consumption state
(`consumption_state.json`) is **not** published, and the campaign artifact is the portable
report only. `signature_b64` appears only as a field *name* in schema definitions.

## 15b. Static checks

```text
$ python -m pyflakes term1_ai_worker/operational_interface.py \
      tests/experiments/test_term1_a2_opr01r1_connected_owner_cli.py \
      tests/experiments/test_term1_a2_opr01_owner_interface.py
(no output)   exit 0

$ python -m pyflakes tests/experiments/test_term1_a2_v13_corrective.py
543:5  local variable 'built' is assigned to but never used
973:33 undefined name 'Any'
1016:31 undefined name 'Any'
```

**All three are pre-existing at the published OPR-01 tree.** Running the same check on
`git show 9935690:tests/experiments/test_term1_a2_v13_corrective.py` reports the identical
three findings at lines 523/942/985 (shifted only by the ~20-line helper this checkpoint
inserted). They are dead locals and annotation-only `Any` references under
`from __future__ import annotations`; none is an undefined name at runtime. **No new
static finding was introduced**, and the corrected module itself is clean.

---

## 16. Dependency probe (owner host, copy-paste; nothing below was run here)

```powershell
E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe -c "import sys,platform;print(sys.version);print(platform.platform())"
E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe -c "import numpy,scipy,sklearn,joblib,threadpoolctl as t;print(numpy.__version__,scipy.__version__,sklearn.__version__,joblib.__version__,t.__version__)"
E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe -c "import cryptography;print(cryptography.__version__)"
E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe -c "import term1_ai_worker.operational_interface as i;print(i.SESSION_SCHEMA,i.TRUST_ANCHOR_SCHEMA,i.RESULT_SCHEMA)"
```

Expected, from the accepted runtime: Python 3.12.9; NumPy 1.26.4; SciPy 1.15.3;
scikit-learn 1.6.1; joblib 1.4.2; threadpoolctl 3.6.0; and the three schema strings
`…/session/v2`, `…/trust-anchor/v1`, `…/result/v1`.

## 17. Standing prohibitions (unchanged)

`OPERATIONAL_AUTHORITY_PROVISIONING=NOT_AUTHORIZED`;
`ORIGINAL_ARTIFACT_ACCESS=NOT_AUTHORIZED`;
`ORIGINAL_ARTIFACT_EXECUTION=NOT_AUTHORIZED`;
`GENUINE_EVIDENCE_ISSUANCE=NOT_AUTHORIZED`; `MODEL_RETRAINING=NOT_AUTHORIZED`;
`HISTORICAL_ADMISSION=CLOSED`; `A3=HOLD`; `B=HOLD`; `C3=HOLD`; `MERGE=HOLD`.

## 18. Honest statement of scope

* No operational, genuine or owner key was generated, read, copied or written. Every key
  in the new tests is a TEST literal created inside the test that uses it.
* The original artifact was not accessed; none of its bytes appear anywhere here. The
  ratified **identity constants** are used, because the installer's target rule names them.
* `ACTUAL_OPERATIONAL_EXECUTION=NOT_RUN`; `REAL_A2=NOT_RUN`;
  `GENUINE_EVIDENCE_ISSUANCE=NOT_AUTHORIZED`.
* The substituted operating system is **labelled in the code, in the tests, and inside the
  produced artifact** (`operating_system_substitutions`). Nothing here is described as a
  native observation, and an in-process seal is never described as protection against
  arbitrary code execution.
* The V13-R5 acceptance remains the record of its own execution at `3f14152`: report
  `A58A34FE…316F4AFC`, N1 state `E7549EE4…434554E`, N1 ledger `EC362905…51D9B3F7`. Nothing
  here re-derives, re-labels or reuses those values as an OPR-01-R1 result.
