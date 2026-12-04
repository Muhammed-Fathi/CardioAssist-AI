# OPR-01-R5 — Native Role-Custody Readiness

**Lane** `ARENA_3` · **Checkpoint** `OPR_01_R5` · **date** 2026-12-02
**Branch** `arena/b7a7d9ec-cardioassist-ai`
**Based on** `09e74a900b64d62bca003117721aae721d0ffe66` (tree `6a83cea5…`) — the R4 HEAD
Central verified and accepted
**Preserved** Arena 1 `981fbf98…`, Arena 2 `1e5ada7e…`, Main `c6a6bdee…`;
V13-R5 native acceptance `3f14152` **15/15**. Nothing below relabels any of them.

Central accepted the three-process handoff and asked for the **native** half: not "is the
architecture right" but "can the accepted access policy express the role model at all".
R5 answers that mechanically, and the answer is **no, not yet** — with an exact, minimal
proposal rather than a workaround.

---

## 0. Verdict

| key | value |
|---|---|
| `CHECKPOINT` | `OPR_01_R5` |
| `THREE_PROCESS_REVIEW_CONTRACT` | `PRESERVED` — 13 passed, re-run at this HEAD |
| `NATIVE_ROLE_CUSTODY_CONTRACT` | **`EXPLICIT_BLOCKER`** — §2; minimal design proposed, §2.4 |
| `INDEPENDENT_REFERENCE_PROCEDURE` | `PREPARED_NOT_RUN` — §3 |
| `OWNER_NATIVE_QUALIFICATION` | `PREPARED_NOT_RUN` — §4 |
| `OPERATIONAL_MATERIAL_INVENTORY` | `COMPLETE`, with explicit gaps — §5 |
| `FOCUSED_REGRESSIONS` | `PASS` — **196 passed, 1 skipped, 0 failed** |
| `PORTABLE_PRESERVATION` | `PASS` — 15 / 14 / 0 / 1, `REQUIRES_NATIVE_WINDOWS`=1 |
| `V13_R5_NATIVE_ACCEPTANCE` | `PRESERVED_15_OF_15` |
| `R4_REPRODUCTION_CLASSIFICATION` | `CLARIFIED` — §6 |
| `OWNER_BOOTSTRAP` | `CORRECTED` — `python.exe -I -B -c …`, §7 |
| `REAL_A2` | `NOT_RUN` |
| `OPERATIONAL_AUTHORITY_PROVISIONING` | `NOT_AUTHORIZED` |
| `ORIGINAL_ARTIFACT_ACCESS` | `NOT_AUTHORIZED` |
| `ORIGINAL_ARTIFACT_EXECUTION` | `NOT_AUTHORIZED` |
| `GENUINE_EVIDENCE_ISSUANCE` | `NOT_AUTHORIZED` |
| `A3` · `B` · `C3` · `MERGE` | `HOLD` · `HOLD` · `HOLD` · `HOLD` |

---

## 1. Identity, and the commit-accounting reconciliation

```text
MEASURED_COMMIT  8040a5d9f03345ddd8c5b68ab24c249bee5b8d0b
MEASURED_TREE    5236ccdcd0f02d8c8a607a20efda7092a0644d63
BASE (R4 HEAD)   09e74a900b64d62bca003117721aae721d0ffe66
```

As in R4, a document cannot contain the hash of the commit that writes it. The identity
above is the tree every §5/§6 measurement was taken on; the published HEAD is reported in
the return message and differs only by `docs/term1/` files.

**Commit accounting — reconciled, history unmodified.** Central's comparison reports **39**
commits ahead of R3 and R4's packet said **37**. Central is right and R4's number was
simply taken early: `git rev-list --count d92471e..09e74a9` = **39**, with **0** merges and
`--first-parent` also 39. R4's "37" was measured at commit `aed678e`, two commits before
the two that pinned and published the identity block (`1193fc5`, `09e74a9`). No history was
rewritten, rebased or squashed to make the number agree; the R4 packet's count was an
under-count of a linear history and is superseded here.

---

## 2. F01 — the native reviewer key-custody contradiction (explicit blocker)

### 2.1 Central's reading is correct, and it is worse than "the key is in the wrong place"

`operational_interface.py:531–574` + `2085–2250`:

```python
_reviewer_key(reviewer_key_file, custodian=public["custodian_sid"])
  -> _read_key_file(path, custodian=custodian)
     -> verify_protected_file(path, custodian=custodian)
        -> authority.verify_protected_storage(path, custodian_sid=custodian, ...)
           -> _evaluate_store_dacl(..., owner_sid=custodian_sid)
              -> security.evaluate_stage_handle_dacl_policy(
                     snapshot, custodian_sid=custodian_sid,
                     worker_sid=NO_WORKER_ACCOUNT, allow_worker_read=False)
```

So moving the reviewer key outside the stage changes **nothing**: the judge is still the
custodian's SID, and the reviewer's file is still judged as if the custodian owned it.

### 2.2 Measured, with the accepted evaluator (not a stub)

`tests/experiments/test_term1_a2_opr01r5_access_matrix.py` — 8 tests, the real
`evaluate_stage_handle_dacl_policy`, synthetic descriptors only because this host has no
Windows ACLs:

| descriptor | judged by | decision |
|---|---|---|
| reviewer-owned key, reviewer ACE read+write, SYSTEM full | **custodian** SID | **REFUSED** `untrusted_stage_owner` |
| the same bytes | **reviewer** SID | **ACCEPTED** |
| issuer-owned key | **custodian** SID | **REFUSED** `untrusted_stage_owner` |
| the same bytes | **issuer** SID | **ACCEPTED** |
| reviewer key with the **custodian** also granted read | either | **REFUSED** `unauthorized_stage_principal` |
| reviewer key with the **worker** granted read | reviewer | **REFUSED** `unauthorized_stage_principal` |
| worker ACE carrying write | reviewer | **REFUSED** `worker_holds_forbidden_stage_mask` |
| store: custodian + SYSTEM + Administrators | custodian | **ACCEPTED** |
| store: any second principal, read **or** write | custodian | **REFUSED** `unauthorized_stage_principal` |
| store: unprotected (inherited) DACL | custodian | **REFUSED** `dacl_not_protected` |

Two of R4's inherited claims did **not** survive this: the evaluator **accepts** a
custodian that holds write, and it **cannot distinguish** a mutable file from an immutable
one (its inputs are `custodian_sid`/`worker_sid`/`is_directory`/`allow_worker_read` — there
is no object class and no role set). Both are recorded as findings in §2.5 rather than
quietly fixed.

### 2.3 Why this is a schema problem, not a coding problem

The descriptor a reviewer key **needs** is accepted under the reviewer's own identity. What
is missing is any approved place to record **which identity owns the reviewer's key**:

* `empirical_authority.STORE_FIELDS` is a **closed 11-field set**, and
  `canonical_store`/`COMMITMENT_FIELDS` cover it **in order**;
* `operational_interface.TRUST_ANCHOR_FIELDS` is a **closed 12-field set**.

`grep reviewer_sid` finds nothing in either. So the honest statement is:

> The reviewer cannot verify its own key because the approved authority does not say who
> the reviewer is, and the accepted evaluator refuses any principal it was not handed.

The **issuance** key inherits the identical contradiction — `phase_issue` and `phase_verify`
also call `_read_key_file(..., custodian=…)`. R5 states that explicitly, as Central
required, instead of leaving it implied.

### 2.4 Minimal design proposal (the stop §3 asks for)

1. **Store** — add `reviewer_sid` (and `issuer_sid`) to `STORE_FIELDS`, bump
   `ANCHOR_STORE_SCHEMA` → `/v3`, extend `COMMITMENT_FIELDS` identically so the commitment
   keeps covering the whole document. v2 stays **refused**, never silently upgraded — the
   existing supersession rule already handles v1 this way.
2. **Approval** — add `reviewer_sid`/`issuer_sid` to `TRUST_ANCHOR_FIELDS`, bump
   `TRUST_ANCHOR_SCHEMA` → `/v2`, so an approval names the identities it approves.
3. **Interface** — `_reviewer_key` and the issuance reader take the **approved** SID for
   their own role; the custodian SID judges custodian material only. **No SID is ever taken
   from a caller** — the interface already derives the custodian from the store, and this
   keeps that rule for the other two roles.
4. **Unchanged** — `evaluate_stage_handle_dacl_policy`, `STORAGE_POLICY`,
   `verify_protected_storage`, the review signature contract, every genuine issuance gate.

Cost: two schema bumps, four field additions, three call-site changes. No new evaluator, no
new role, no loosened policy, no grant added merely to satisfy a check.

**Not done in R5**, because it is an authority-schema change and §3 says stop and propose.

### 2.5 Findings recorded, not fixed

| finding | consequence |
|---|---|
| the evaluator accepts a custodian holding **write** | `verify_protected_storage`'s docstring claims the store "is not writable by the account that reads it"; the evaluator does not enforce it. Anti-substitution on the store rests on the **commitment**, not on this ACL clause. |
| the evaluator cannot distinguish mutable from immutable | the session's protection is the exclusive-lock read-modify-write plus the MAC, **not** this policy. R4's "the session lives in its own file, so it is compatible" was a placement argument, and Central was right to reject it as a compatibility proof. |
| a shared transfer artifact is inexpressible | a DACL granting both custodian and reviewer is `unauthorized_stage_principal` under either identity, so `review_package`/`returned_review` move by an authorized copy between role-custody directories, not by a shared ACL. |

---

## 3. F03 — the independent reference

**Route declaration ≠ proof.** R5 changes three things and is explicit about the fourth.

### 3.1 The reference now binds the evidence, not a copied digest

`REVIEW_TRUST_REFERENCE_FIELDS` grew from 7 to **16**. Its content:
`record_digest`, `anchor_commitment_sha256`, `reviewer_id`, `authorization_id`,
`artifact_identity`, `deployment_id`, `reference_status`, `custody`, `completion_decision`,
`observation_classes`, `sibling_sha256s`, `marker_sha256` — plus `established_at_utc`,
`transfer`, `schema_version`, and `evidence_sha256`.

`evidence_sha256` is computed by **one** function (`review_evidence_digest`) over
`REVIEW_EVIDENCE_FIELDS` (12 fields, canonical JSON), and the reviewer **re-derives it from
the document it just read** — a reference whose stated digest was edited is refused
`reference_evidence_digest`. It is deliberately not the package digest.

### 3.2 Reconciliation against the authenticated record, field by field

The reviewer now refuses when the package or the **record inside it** disagrees with the
reference on any of: artifact identity, deployment, reference status, custody, terminal
decision, observation classes, sibling digests, marker. Each has its own refusal name
(`reference_artifact_identity`, `reference_deployment_id`, `reference_reference_status`,
`reference_custody`, `reference_completion_decision`, `reference_observation_classes`,
`reference_sibling_sha256s`, `reference_marker_sha256`, `reference_record_artifact_identity`,
`reference_record_custody`, `reference_record_siblings`, `reference_record_marker`).

### 3.3 The mandatory disposition — Central's specific question, answered

Central asked whether preparation really requires the mandatory **COMMITTED / consumed /
not reserved** disposition, or only agreement between two documents. It only required
agreement. Now it requires the disposition:

```python
if recorded_decision != ledger.COMMITTED:            -> completion_decision_not_committed
if decision.get("executed") is not True:             -> completion_not_recorded_executed
if disposition["still_reserved"]:                    -> authorization_still_reserved
if not disposition["consumed"]:                      -> authorization_not_consumed
```

`_terminal_state` reads the **durable** consumption state and ledger; nothing is restated.
Two documents agreeing on `BURNED` is a consistent description of a run that must never be
reviewed, and it is now refused. Verified in both directions: a burned run cannot be
prepared (`test_r5_f03_a_burned_run_cannot_be_prepared_for_review`, asserting **no package
was written**), and a committed run reports
`terminal_disposition=COMMITTED_EXECUTED_CONSUMED`.

The genuine issuance gate is untouched.

### 3.4 The operator procedure

`docs/term1/TERM1_A2_OPR01R5_INDEPENDENT_REFERENCE_PROCEDURE_20261202.md` — two-party
custody, five named steps, each naming the party, its custody and the artifact it handles.
The operator re-reads the approved commitment and artifact identity **from the approval**
and refuses a package that disagrees; `evidence_sha256` is computed with the accepted
function, never transcribed.

**Stated at its true strength:** this is a named custody chain with a two-source check on
the deciding digest — **not** cryptographic non-repudiation. Proving that the operator is a
different human, or that the channel was not read, is organizational. Non-repudiation would
need an approved signing role for the operator, which is the same schema stop as §2.

---

## 4. F04 / F02 — the native qualification (prepared, not run)

`docs/term1/TERM1_A2_OPR01R5_NATIVE_ROLE_CUSTODY_QUALIFICATION_20261202.md`.

It uses three **separate standard local accounts** (custodian, reviewer, issuer) plus the
existing restricted worker, all under a **new empty directory outside the repository**, and
calls `verify_protected_storage` / `evaluate_stage_handle_dacl_policy` on **real ACLs**.

It reads no original artifact, executes no model, generates no genuine authority, consumes
no authorization, issues no evidence, and refuses to run if its target directory already
exists. It **never** reuses the restricted model worker as the reviewer (Central's
prohibition), and it requires `cai-r5-*` to be non-administrators, because the store's
trusted-owner set is derived from the store's own owner and an Administrator identity
collapses two roles into one.

**Exact requirements needing approval:** creation of three standard local accounts. Without
that authorization the qualification is `BLOCKED` at step 2 — which is why the verdict is
`PREPARED_NOT_RUN` and the contract above is `EXPLICIT_BLOCKER` rather than "ready".

The document also flags a leftover placeholder in its own probe script for deletion before
use, rather than leaving it to be discovered during a run.

---

## 5. F05 — operational material inventory (complete, with gaps)

`docs/term1/TERM1_A2_OPR01R5_OPERATIONAL_MATERIAL_INVENTORY_20261202.md`. Nine groups:

| group | state |
|---|---|
| producer HMAC key, boundary | **ABSENT** / consumer `PRESENT_NOT_VERIFIED` |
| anchor store + commitment (v2, closed) | **ABSENT** — no interface command writes them, by design |
| approved trust anchor | **ABSENT** — must sit beside the store |
| execution authorization | **ABSENT** |
| ratified policy / registry / artifact bytes | constants **PRESENT**; sibling bytes **ABSENT — NOT AUTHORIZED** |
| reviewer + issuance key custody | **ABSENT**, and blocked by §2 |
| captured artifact inventory | **ABSENT — NOT AUTHORIZED** |
| consumption state + ledger | **ABSENT** (created by a run); disposition now **ENFORCED** |
| handoff documents (package, expectation, reference, review, issued) | **ABSENT** |

Nothing is assumed present, and nothing in the operational sense is `VERIFIED`.

---

## 6. F08 — the R4 reproduction suite, classified

Central asked for the "one test deliberately fails" statement to be made precise, and
refused to leave an intentionally failing current acceptance test without a governed
purpose. Both are done.

The suite now documents **three** kinds of "failing", in its own docstring:

1. **a baseline reproduction** — `reviewer-r3` performs R3's own first step and its refusal
   **is the finding**. The test **passes**, and fails if the reproduction ever stops
   reproducing (i.e. if `status` becomes `OK`);
2. **an expected refusal** — the honest answer is "no" (no MAC key, no boundary, no
   producer material in the package). Refusal is the pass condition, asserted by name;
3. **a current failing regression** — there was exactly one. It is **no longer red**:
   * the live guard is now positive and closed:
     `test_r4_f01_the_reviewer_path_has_no_session_and_no_producer_key` asserts the
     reviewer phase's parameter set **exactly**, so re-adding a session, a state dir or a
     producer key fails with the name of the parameter that came back;
   * the inverted R3 control is **skipped with a named reason**, and its assertion is kept
     verbatim so the record of what R3 did stays executable rather than prose.

Result: `4 passed, 1 skipped` — and zero unexplained red.

---

## 7. F09 — owner bootstrap corrected

R4's procedure used `Push-Location $SOURCE` + a bare `python -m term1_ai_worker...`. That
trusts the working directory, PYTHONPATH and user site-packages to agree about which tree is
running. R5 replaces it, in `…R4_OWNER_PROCEDURE…md` (updated, since it is the live
procedure) with the established isolated form, and every one of the ten invocations goes
through it:

```powershell
$BOOT = 'import sys; sys.path.insert(0, sys.argv.pop(1)); from term1_ai_worker.operational_interface import main; raise SystemExit(main())'
function Phase { param([string[]]$PhaseArgs) & $PY -I -B -c $BOOT $SOURCE @PhaseArgs }
```

* `-I` — no `PYTHONPATH`, no user site, no cwd on `sys.path`; the checkout is injected as
  `argv[1]`, so the reviewed tree **is** the running source;
* `-B` — no bytecode written into the reviewed tree, so `git status` stays clean (a dirty
  tree is refused by `verify_running_source`);
* `$SOURCE` must be absolute, and the procedure throws if it is not;
* the operator needs **no source edits** — that was Central's explicit requirement.

Verified here on this host: `python -I -B -c "$BOOT" <checkout> --help` prints the full
parser from an unrelated working directory.

**Issued-output path contract** (Central's second point): `verify --input` is exactly
`issue --output`, bound to a single `$ISSUED` variable used by both calls, with the reason
stated — `verify` reconstructs its expectations from the envelope, so a copied or renamed
file is a different document.

Central's separate read-only owner readiness probe is **not** this qualification and is not
provisioning; R5 does not attempt it.

---

## 8. Verification scope

Only the affected focused suites were run. `tests/experiments` was **not** re-run in full.

| selection | result |
|---|---|
| focused set (10 modules: OPR-01 owner interface, R1, R2×2, R3, R4×2, **R5×2**, seam) | **196 passed, 1 skipped, 0 failed** (214 s) |
| R4 three-process contract alone | **13 passed** |
| R5 access matrix + role-custody feasibility (new) | **17 passed** |
| portable preservation | **15 / 14 / 0 / 1**, 15153 B, `EE5FE675…C2E8` |
| V13-R5 native acceptance | `PRESERVED_15_OF_15` — not re-run, not relabelled |
| wider qualification | **carried forward unchanged: 2402 passed, 8 failed, 20 skipped, 35 errors** |
| R5 evidence capture | 3 distinct pids, reviewer `boundary_installed=false`, `operational_mac_key_obtained=false`, `approval_is_protected=true` |

Artifacts: `…R5_HANDOFF_EVIDENCE_20261202.json` `2258D90E…46BFD`,
`…R5_CAMPAIGN_PORTABLE_20261202.json` `EE5FE675…C2E8`.

R5's +17 focused passes are the new matrix and feasibility modules; the skip is the named R3
control (§6). Nothing in the wider qualification was re-measured, and the full repository is
**not** green — it is not described as green.

---

## 9. What R5 did not do

* No authority-schema change (§2.4 proposes one; it is not applied).
* No new signing role, no loosened policy, no grant added to satisfy an evaluator.
* No policy evaluator replaced by an unconditional success verdict — every §2 decision is
  the real `evaluate_stage_handle_dacl_policy` acting on synthetic descriptors, and the
  synthetic part is named.
* No genuine key, no original artifact byte, no operational authorization, no evidence.
* No owner-host change from Arena; the qualification is a procedure, not a run.
* No broad operational-interface rewrite: the changes are one mandatory-disposition guard,
  one evidence-set binding, and one package field.

**Stop for Central review.**
