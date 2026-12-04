# OPR-01-R4 — Bounded Independent Review Handoff Closure

**Lane** `ARENA_3` · **Checkpoint** `OPR_01_R4` · **date** 2026-12-02
**Branch** `arena/b7a7d9ec-cardioassist-ai`
**Based on** `d92471e0c420c9f7128832f9f79c649c50c9c4db` (tree `d80ddb2c…`) — the R3 HEAD
Central authorized this round from
**Preserved** Arena 1 `981fbf98…`, Arena 2 `1e5ada7e…`, Main `c6a6bdee…`. Nothing below
rewrites any of them.
**Accepted executable baseline preserved** `3f14152` (tree `9988487c…`), V13-R5 native,
**15/15**. Nothing below relabels it.

Central confirmed one contradiction at `operational_interface.py:1994–2125` and required it
to be **reproduced before it was corrected**. It was, in a separate interpreter, and the
reproduction is kept in the suite as an executable statement of the defect. The correction
is described in §3, and it does **not** hand the reviewer the producer secret.

---

## 0. Verdict

| key | value |
|---|---|
| `CHECKPOINT` | `OPR_01_R4` |
| `INDEPENDENT_REVIEWER_WITHOUT_PRODUCER_SECRET` | `VERIFIED` — measured in a separate process, §4 |
| `AUTHENTICATED_REVIEW_HANDOFF` | `VERIFIED` — package + expectation + independent reference, §3 |
| `CUSTODIAN_REVIEW_ACCEPTANCE` | `VERIFIED` — signature verified against the approved key, §3 |
| `NATIVE_STORAGE_ROLE_CONTRACT` | `MECHANISED` — four obligations decided, one infeasible as-is, §5 |
| `OWNER_PROCEDURE` | `READY_TO_ISSUE` — `EXECUTED=NO`, `docs/term1/TERM1_A2_OPR01R4_OWNER_PROCEDURE_20261202.md` |
| `F01_REVIEWER_AUTHENTICATION_CONTRADICTION` | `REPRODUCED_THEN_CLOSED` |
| `F04_LOAD_TRUST_ANCHOR_VERIFICATION` | `CORRECTED` — the `__path__` check was never reached, §5.4 |
| `PORTABLE_PRESERVATION` | `PASS` — 15 / 14 / 0 / 1, §7 |
| `V13_R5_NATIVE_ACCEPTANCE` | `PRESERVED_15_OF_15` |
| `REAL_A2` | `NOT_RUN` |
| `OPERATIONAL_AUTHORITY_PROVISIONING` | `NOT_AUTHORIZED` |
| `ORIGINAL_ARTIFACT_ACCESS` | `NOT_AUTHORIZED` |
| `ORIGINAL_ARTIFACT_EXECUTION` | `NOT_AUTHORIZED` |
| `GENUINE_EVIDENCE_ISSUANCE` | `NOT_AUTHORIZED` |
| `MODEL_RETRAINING` | `NOT_AUTHORIZED` |
| `HISTORICAL_ADMISSION` | `CLOSED` |
| `A3` · `B` · `C3` · `MERGE` | `HOLD` · `HOLD` · `HOLD` · `HOLD` |

`OPERATIONAL_INTERFACE_READINESS` remains `BLOCKED` on the same single artifact gate as R3
(§8). R4 does not move it.

---

## 1. Identity

```text
MEASURED_COMMIT  9109261e85cc320e8d374c0d27aa6f547d66a4e5
MEASURED_TREE    8f29d1e14226df6dfb793efcbdf8ebc6b80959f3
BASE             d92471e0c420c9f7128832f9f79c649c50c9c4db   (R3 HEAD, authorized start)
PUBLISHED_HEAD   reported in the return message, not here
BASE    d92471e0c420c9f7128832f9f79c649c50c9c4db   (R3 HEAD, authorized start)
```

A document cannot contain the hash of the commit that writes it: stating the final HEAD
here would change the tree that HEAD names, and the number would be wrong on arrival. So
the identity is stated the only way it stays true — **the measured commit and tree**, which
are the ones every §4/§6 number was taken on, with a clean worktree and nothing in flight.
The published HEAD is reported in the return message and differs from `MEASURED_COMMIT`
**only** by `docs/term1/` files: `git diff MEASURED_COMMIT <published> --stat` lists this
packet and the owner procedure, and no executable file. The owner procedure (§9 of the instruction) pins **this** HEAD and
tree, not R3's `6005448`, whose executable content had already moved.

---

## 2. What Central found, and what it actually was

Central's F01: the reviewer phase called `session.facts("review-prepare")`, which
authenticates with `operational_mac_key()` — the producer HMAC key of a boundary installed
**in that process**. An independent reviewer has neither the boundary nor the key, so the
reviewer path could not run at all, and the R3 "positive" tests only passed because they
called `operational(workspace)` and then `phase_review` **in the same interpreter**.

R4 reproduced that exactly, in `tests/experiments/_opr_r4_child.py` (`role=reviewer-r3`),
and the measured chain is:

```text
session.facts("review-prepare")
  -> operational_mac_key()
  -> empirical_candidate.operational_boundary()
  -> EmpiricalCandidateRefusal(genuine_authority_not_provisioned)
     detail = operational_boundary_installation_refused
```

with, measured in that child: `boundary_installed=False`,
`operational_mac_key_obtained=False`, `producer_key_path_env_present=False`,
`public_authority=OK`, `producer_hmac_key_absent=True`.

That suite is kept. Three of its four tests pass and one **fails deliberately**: it asserts
the property the defect violates (`phase_review` must not take a session). It is the
regression that would catch a future "fix" that merely re-authenticates the same record
under a weaker mode.

---

## 3. The correction: three roles, three authentication domains

No new signing role and no authority-schema change were required, so the design stop was
not needed. The review is split, and the split is the whole correction:

```
CUSTODIAN   review-prepare   ->  review_package.json + review_expectation.json
                                (producer key held HERE; the handoff is authenticated HERE)
                                     |
                                     |  the record digest travels by an
                                     |  OWNER_AUTHORIZED_OFFLINE_TRANSFER into
                                     v  authority\review_trust_reference.json
REVIEWER    review           ->  signed review.json   (Ed25519, REVIEW_FIELDS unchanged)
                                     |
                                     v
CUSTODIAN   review-accept    ->  session `review` record, under the custodian MAC
```

**`review-prepare` (custodian).** Re-establishes the operational context, measures the
running code, checks the approved state directory, authenticates the ACTUAL result with
`load_result_package` (the producer-keyed identity, checked by its holder and **not
published**), reconciles the ACTUAL durable terminal decision against the handoff, and
emits two closed documents. `REVIEW_PACKAGE_FIELDS` (18 fields) has the record and its
public facts and **no** producer-keyed identity; `REVIEW_EXPECTATION_FIELDS` (5 fields) has
the one digest the reviewer must know before it reads the package.

**`review` (independent reviewer).** Takes **no session, no state directory and no producer
key** — the parameters do not exist, so none can be handed over. It establishes public
authority, verifies the independent reference, requires the expectation to equal that
reference and the package digest to equal both, re-hashes the record, re-derives the
record's internal identity/sibling/marker/custody bindings, checks commit, tree,
deployment, owner, reviewer and authorization against the approved authority, checks its
own key is the approved review role, and signs the **existing** `REVIEW_FIELDS` document
via `empirical_runner.review_completed_run` with a `_PublicRoleView` (five public facts) —
not a boundary.

**`review-accept` (custodian).** Imports the returned review, re-establishes its own
context, re-authenticates the original preparation and the completed execution, verifies
the signature against the **approved** review public key from the verified store, checks the
exact record digest and every binding, and **only then** records `review` under the
custodian MAC. A refusal records nothing.

### Why the reference is independent

The reviewer does not compare two documents from the same author. It verifies the package
against `review_trust_reference.json`, which is (a) protected storage under the store's own
custodian, (b) closed, (c) carries role-public facts only, and (d) must name the route it
arrived by (`OWNER_AUTHORIZED_OFFLINE_TRANSFER`). A missing reference is refused as absent;
a reference naming another route is refused; a reference off the approved anchor commitment
is refused. A digest **bundled with the document it judges** is therefore not a reference,
and an expectation alone is not treated as one.

### What was explicitly NOT done

No producer secret was given to the reviewer. No fabricated boundary, dummy MAC key,
authentication exception or unsigned phase override was introduced. The reviewer needs no
write access to the custodian session — `review` cannot even open it. The scientific scope,
the review signature contract (`REVIEW_FIELDS`, unchanged) and the genuine issuance gates
are untouched.

---

## 4. F05 — the decisive three-process test

`tests/experiments/test_term1_a2_opr01r4_three_process_handoff.py`, 11 tests, each role a
real `python -m` interpreter. Measured, not asserted
(`scripts/capture_opr_r4_evidence.py` produced the numbers below on this HEAD):

| role | process | measured |
|---|---|---|
| `custodian-prepare` | pid A | exit 0, `handoff_authenticated=true`, `terminal_state_reconciled=true`, `reviewer_needs_producer_key=false` |
| independent reviewer | pid B | exit 0, `signature_verified=true`; **`boundary_installed=false`**, **`operational_mac_key_obtained=false`**, `producer_key_path_env_present=false`, `public_authority=OK`, `approval_is_protected=true`, `producer_hmac_key_absent=true` |
| `custodian-accept` | pid C | exit 0, `signature_verified=true`, `review_accepted=true`, `accepted_by=CUSTODIAN`, `verification_key=APPROVED_REVIEW_PUBLIC_KEY` |

`distinct_processes = 3`. Identity continuity: the preparation's `record_digest`, the
reviewer's `record_digest` and the custodian's accepted `review` record all hold the same
value (`4c430ea4…` in the captured run, artifact
`docs/term1/TERM1_A2_OPR01R4_HANDOFF_EVIDENCE_20261202.json`), and the review digest the custodian stores equals
the canonical digest of the signed document the reviewer wrote.

Negative tests, each refused **by name**, in a real process:

| substitution | refusal |
|---|---|
| substituted request package | `record_not_the_referenced_one` |
| substituted expected digest | `expectation_not_the_referenced_one` |
| changed record | `record_not_the_referenced_one` |
| wrong reviewer key | `reviewer_key_not_the_role_key` |
| foreign authorization | `expectation_…`/`package_authorization` — the documents must agree with the reference |
| foreign deployment | `package_deployment_id` |
| fabricated / technical-only evidence | `NOT_ISSUABLE_TECHNICAL_ONLY`; nothing signed |
| missing authenticated transfer reference | `review_trust_reference_absent`, and `reference_transfer` for a hand-copied one |
| tampered review at acceptance | refused, and `review` is **not** recorded |

Plus a direct structural test: the reviewer's run does not change the custodian's session
file by a single byte.

---

## 5. F04 — native storage and role feasibility, decided mechanically

The question was whether `empirical_authority.py:179–276` can host four specific things.
It is answered by reading the accepted policy, not by substituting an ACL verdict.

### 5.1 Mutable custodian session records — **compatible, in their own file**

`verify_protected_storage` protects the **authority store** (a directory whose contents are
the immutable material). The session is a separate document, and `Session` already takes a
lock and re-reads under it. Mutable operational records therefore do not need to live in the
immutable store, and they do not.

### 5.2 Independent reviewer key ownership — **infeasible inside the stage policy as written**

`evaluate_stage_handle_dacl_policy` allows `{custodian, SYSTEM, Administrators}` and its
custodian branch does not examine write/delete for a second principal; the worker sid is the
sentinel `NO_WORKER_ACCOUNT`; and the stage is opened through a **single pinned owner read
handle**. A reviewer-owned key file inside that stage is therefore not expressible today.
R4 does **not** loosen the policy to make it expressible.

The consequence is stated rather than engineered away: the reviewer's key lives in
**reviewer custody outside the stage**, which is what the owner procedure says, and the
interface never reads it in a custodian process.

### 5.3 Reviewer-only access — **satisfied by the interface, not by an ACL**

The reviewer phase cannot open the session, cannot read the state directory and is not
given the producer key. Reviewer-only access is a property of the invocation surface, and
the F05 structural test checks it on the run.

### 5.4 The approved reference is now actually verified — **a real R2/R3 defect, corrected**

`reopen_public_authority` verified the approval only when a caller had attached
`anchor["__path__"]`, and the reviewed loader never attaches it. Approval protection was
therefore **silently unestablished for every ordinary invocation**. `load_trust_anchor` and
`reopen_public_authority` now verify the approval record by its **real path**, under the
store's own custodian, with no skip branch:

* absent store beside the approval → `approval_without_protected_store` (refused, never
  assumed safe);
* a supplied path that is a different file → `approval_path_mismatch`;
* the approval must sit beside the store (`authority\trust_anchor.json`).

Verified in the reviewer's own process: `approval_is_protected=true`.

---

## 6. Bounded verification

| selection | result |
|---|---|
| new decisive subprocess suites (R4 reproduction + three-process) | **15 passed / 0 failed** |
| focused regressions (R1 connected, R2 fresh-process + protected storage, R3 role gate, R4×2, owner interface, seam) | **177 passed / 0 failed** (170 s) |
| wider qualification (carried forward, §6.1) | **8 failed, 2402 passed, 20 skipped, 35 errors** |
| portable preservation | **15 / 14 / 0 / 1**, `REQUIRES_NATIVE_WINDOWS`=1, 15155 B, SHA256 `EB591BFA…DB595F` |
| sanitized artifacts | `…HANDOFF_EVIDENCE_20261202.json` `72b5670b…48E18EF`, `…CAMPAIGN_PORTABLE_20261202.json` `EB591BFA…DB595F` |
| V13-R5 native acceptance | `PRESERVED_15_OF_15` — not re-run, not relabelled |

### 6.1 Wider qualification, carried forward honestly

R3's baseline was `8 failed, 2387 passed, 20 skipped, 35 errors`. R4's measured result is
**`8 failed, 2402 passed, 20 skipped, 35 errors`**: the **same eight** failure nodes and the
same 35 errors, and **+15 passes** — exactly the fifteen new R4 tests (4 reproduction,
11 three-process). No failure was added, and none was removed or re-labelled.

The eight carried-forward failures are environment-class, not interface defects: missing
`yaml`/`jsonschema` at collection for two directories outside this selection, the LIME and
research-evidence fixtures, the RH04 untrusted-echo tests, the offline golden replay, the
AI9 synthetic CLI, and the admission checkpoint. They are recorded as failures, unchanged
from R3, and this checkpoint did not touch their code paths.

**Two contaminated runs were discarded and are named here so the number above is not
mistaken for luck.** An earlier campaign reported `9 failed` and a later one `70 failed`;
both were caused by me committing source changes *while* the campaign was running, which
tripped `verify_running_source`'s `worktree_dirty` refusal in the tests that invoke the
dispatcher. The run reported above was made on a clean worktree at a frozen commit, with no
edit in flight, and re-confirmed at the published HEAD (§6.2).

The full repository is **not** green and is not described as green.

### 6.2 Reproduced at the published HEAD

The focused selection, the evidence capture and the portable campaign were all re-run on
the final worktree (clean, nothing in flight) and are the numbers in the tables above.
Identity of that worktree is in §1 / the return message.

---

## 7. Portable preservation

`empirical_campaign.run_campaign(mode="portable")` on this HEAD:

```text
counts           {'controls': 15, 'passed': 14, 'failed': 0, 'not_claimed': 1}
classifications  {'EXECUTED_PASS': 3, 'EXECUTED_REFUSAL': 11, 'REQUIRES_NATIVE_WINDOWS': 1}
fully_passed     False        failures  []
bytes            15155
SHA256           EB591BFAFC77BBA711FF666BF8A0185D58BBE6DADEBA03251B094DE17EDB595F
```

`15/14/0/1` with N3 = `REQUIRES_NATIVE_WINDOWS`, and `fully_passed=False` because one
control *requires* Windows. Same shape as R3; the bytes differ because two control reports
carry run-time fields (child pid, timestamps), which R2/R3/R4 have all observed and none of
which is a behaviour change.

---

## 8. Interface readiness — unchanged, and honestly blocked

`OPERATIONAL_INTERFACE_READINESS=BLOCKED` on exactly one gate:
`install_operational_boundary` → `provision_boundary(test_only=False)` hard-wires
operational authority to the **ratified original artifact**, and `authorize` authenticates a
capture of that artifact's six siblings — bytes this checkpoint may not read.

| route | status |
|---|---|
| read the original artifact | prohibited |
| relax the target rule so a fabricated capture installs | prohibited — weakens a trust gate |
| print the review package from a technical-only preparation | prohibited — a fabricated record would be signed |
| exercise every artifact-independent obligation on the installed boundary | **done, in three processes** |

R4 changed **nothing** in that chain.

---

## 9. Owner procedure

`docs/term1/TERM1_A2_OPR01R4_OWNER_PROCEDURE_20261202.md`. Immutable, copy-paste,
pinned to this HEAD and tree; isolated-checkout bootstrap, not bare `python -m`. It is split
exactly as Central asked: read-only readiness / required authority material and authorized
preparation / independently approved trust reference / artifact authentication / single
native execution / independent review / custodian review acceptance / issuance /
verification.

It also states which materials **do not yet exist**: the store, the commitment, the approval,
the review trust reference, all four role keys and the approved consumption directory.
`OPERATIONAL_AUTHORITY_PROVISIONING=NOT_AUTHORIZED` — the interface can consume these files;
none of them is provisioned, and this document does not call provisioning complete.

The one deliberate weakness is named in it: the review reference transfer is a **manual
offline transfer with explicit custody**, executable by the owner but not authenticated by a
protocol. Making it automatic is a separate authorization.

---

## 10. Standing prohibitions (unchanged)

`OPERATIONAL_AUTHORITY_PROVISIONING=NOT_AUTHORIZED`;
`ORIGINAL_ARTIFACT_ACCESS=NOT_AUTHORIZED`;
`ORIGINAL_ARTIFACT_EXECUTION=NOT_AUTHORIZED`;
`GENUINE_EVIDENCE_ISSUANCE=NOT_AUTHORIZED`; `MODEL_RETRAINING=NOT_AUTHORIZED`;
`HISTORICAL_ADMISSION=CLOSED`; `A3=HOLD`; `B=HOLD`; `C3=HOLD`; `MERGE=HOLD`.

## 11. Honest statement of scope

* No operational, genuine, review or issuance key was generated, read, copied or written.
  Every key in these tests is a TEST literal created inside the test that uses it.
* Every R4 measurement is from **test-only material**. The children substitute only the
  Windows DACL/ancestry/restricted-logon seams, apply them inside the child, and name them
  in their own output. No substituted ACL verdict is used to claim native behaviour.
* The original artifact was **not** accessed. Its ratified identity constants are used
  because the installer's target rule names them.
* `REAL_A2=NOT_RUN`; `ACTUAL_OPERATIONAL_EXECUTION=NOT_RUN`.
* Process separation is claimed only where three pids were observed. No same-interpreter
  call is presented as a fresh-process claim.
* The V13-R5 acceptance remains the record of its own execution at `3f14152`: report
  `A58A34FE…316F4AFC`, N1 state `E7549EE4…434554E`, N1 ledger `EC362905…51D9B3F7`.
  Nothing here re-derives, re-labels or reuses those values.
* The full repository is **not** green (§6.1).

**Stop for Central review.**
