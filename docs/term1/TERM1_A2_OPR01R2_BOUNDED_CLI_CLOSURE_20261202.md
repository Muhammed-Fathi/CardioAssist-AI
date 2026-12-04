# OPR-01-R2 — Bounded Production CLI Closure (F01–F07)

**Lane** `ARENA_3` · **Checkpoint** `OPR_01_R2` · **date** 2026-12-02
**Branch** `arena/b7a7d9ec-cardioassist-ai`
**Based on** `29768a6` — the published OPR-01-R1 tip
(`TERM1_A2_OPR01R1_OPERATIONAL_INTERFACE_CONNECTIVITY_20261202.md`)
**Accepted executable baseline preserved** `3f14152` (tree `9988487c…`), V13-R5 native
evidence anchor. Nothing below is a V13-R5 result and nothing below relabels one.

R1 left the operational interface correct but *not closed*: the phase functions were
right, the command line could still reach a substituted boundary, mirror a review under a
second identity, and trust an unkeyed digest over caller-readable JSON. R2 closes those
with code, and — where the artifact gate makes end-to-end execution impossible on this
host — says exactly which obligations are proved by execution and which are not proved at
all.

---

## 0. Verdict — the keys Central asked for

| key | value |
|---|---|
| `LANE` | `ARENA_3` |
| `CHECKPOINT` | `OPR_01_R2` |
| `V13_R5_HISTORICAL_NATIVE_ACCEPTANCE` | `PRESERVED_15_OF_15` |
| `F01_BOUNDARY_PER_PHASE` | `VERIFIED` |
| `F02_NO_PRODUCTION_SUBSTITUTE` | `VERIFIED` |
| `F03_APPROVED_STORAGE_AND_MEASURED_PINS` | `VERIFIED` |
| `F04_ONE_REVIEW_IDENTITY` | `VERIFIED` |
| `F05_CONTRACTS_DERIVED_FROM_PRODUCERS` | `VERIFIED` |
| `F06_KEYED_IDENTITIES_AND_PROTECTED_STORAGE` | `VERIFIED` |
| `F07_HONEST_LIMITS` | `STATED` |
| `FOCUSED_SUITE` | `PASS` — 84 passed, 0 failed (§7) |
| `CONNECTED_REGRESSIONS` | `PASS` — see §7b for the exact counters |
| `PORTABLE_PRESERVATION` | `PASS` — 15 controls, 14 passed, 0 failed, N3 not claimed (§9) |
| `OPERATIONAL_INTERFACE_CONTRACT` | `CLOSED_FOR_ARTIFACT_INDEPENDENT_OBLIGATIONS` |
| `ACTUAL_OPERATIONAL_EXECUTION` | `NOT_RUN` |
| `REAL_A2` | `NOT_RUN` |
| `OPERATIONAL_AUTHORITY_PROVISIONING` | `NOT_AUTHORIZED` |
| `ORIGINAL_ARTIFACT_ACCESS` | `NOT_AUTHORIZED` |
| `ORIGINAL_ARTIFACT_EXECUTION` | `NOT_AUTHORIZED` |
| `GENUINE_EVIDENCE_ISSUANCE` | `NOT_AUTHORIZED` |
| `MODEL_RETRAINING` | `NOT_AUTHORIZED` |
| `HISTORICAL_ADMISSION` | `CLOSED` |
| `A3` · `B` · `C3` · `MERGE` | `HOLD` · `HOLD` · `HOLD` · `HOLD` |

`VERIFIED` keeps R1's meaning and no more: **the defect is corrected in the published
source, and the corrected behaviour is exercised by a test that fails if the correction is
reverted.** No native Windows observation exists for any of it; that is `N3`,
`REQUIRES_NATIVE_WINDOWS`.

---

## 1. What changed, in one paragraph

`operational_interface.py` (+901/−…) now re-establishes the verified boundary **in each
phase's own process** instead of receiving it from `install`; has **no substituted
boundary and no code path to one**; gates every state read through the approved durable
directory; measures runtime pins at execution instead of reading them back from the ticket
they were checked against; keys the session, handoff and issuance identities with an HMAC
under the operational ledger key instead of an unkeyed SHA256; derives its closed record
and declaration field sets **from the producers that emit them** instead of from hand
lists; and takes an exclusive lock around every read-modify-write of a durable record.

---

## 2. F01 — one boundary per process, re-established, never inherited

`install` used to hand the boundary forward in the session; a later process trusted the
session's claim. A session file is a record a caller can write, so that was a transferred
authority, not a verified one.

`establish_operational_boundary(root, anchor, producer_key_file, state_dir)` is now called
by `authorize`, `execute`, `issue` and `verify` **in the process that uses it**, and it
re-derives the boundary from the protected store, re-verifies the running source, and
checks the registered root's commitment against the approved anchor. The reviewer-only
phases (`review-prepare`, `review`) use `reopen_public_authority`, which establishes
exactly the public material those phases need and **never** receives the producer secret.

Proved by execution: `test_term1_a2_opr01r2_fresh_process.py` runs each phase in a **real
subprocess** via `python -m tests.experiments._opr_r2_child`, so "a fresh process reaches
the same authority with no session help" is an observation about a new interpreter, not an
in-process assertion. 11 tests.

## 3. F02 — the substitute is gone from production, and cannot be asked for

The R1 source contained `_substitute_test_boundary` / `_substitute_boundary` and a
`SUBSTITUTION:` fallback. Both are **removed** (grep count 0). An unavailable operational
boundary is now a refusal, in every phase.

The fabricated domain survives only in `tests/experiments/opr_test_boundary.py`, which
refuses to be constructed over the ratified identity
(`InterfaceRefusal("substitute_on_original_artifact")`), so it cannot stand in for the
owner's artifact even by accident. The CLI has no argument that can request it: the
production command line reaches `boundary=` only as `None`.

Proved by **source scan** as well as behaviour: the tests assert the production module
does not contain the names, does not expose them as attributes, and that no CLI option
mentions a test boundary. A name that is absent is the only proof a fallback is gone.

## 4. F03 — approved storage, and pins measured rather than remembered

* **The state directory** is `approved_state_dir`: resolved, reparse-free, and identical
  to the anchor's, checked **before the state is read, before a credential is acquired,
  and before anything can execute**. A second directory would be a second single-use gate
  — the same authorization usable twice.
* **Runtime pins** are measured in the executing process (`verification.measure_runtime()`)
  at execution time. R1 passed `ticket.runtime`, i.e. it compared the requirement against
  the record the requirement had been checked against — a comparison that reports
  `PINS_MATCH` on any host, including an off-pin one.
* **The running source** is re-verified in `execute`, `issue` and `verify`, not only in
  `authority`.
* **Key files** are protection-checked **before** their bytes are read. The order is
  measured, not assumed: a spy on `verify_protected_file` and on `Path.read_bytes` records
  `["verify:<file>", "read:<file>"]`; with no custodian the calls list is empty; with a
  failing verdict only the verify call appears.

## 5. F04 — one review identity, and it travels

R1 could mirror a review under a second identity because the review digest was computed
over a subset of fields and the identity was carried by a **filename convention**.
`canonical_review_digest` now digests exactly `REVIEW_FIELDS` and includes
`signature_b64`, so a re-signed document is a different document; the identity is carried
in the record between phases, not inferred from a path.

## 6. F05 — closed contracts DERIVED from their producers

This is the substantive finding of the checkpoint. R1's `RECORD_KEYS` was a hand-written
list and was **wrong in both directions**: it *required* four fields no producer emits and
*omitted ten fields the producer does emit*. A closed set that disagrees with reality is
either unsatisfiable or silently open.

R2 computes both closed sets from the real producers and asserts set equality, so the
matrix fails when **either** side moves. `test_term1_a2_opr01r2_contract_matrix.py` builds
each row by *calling* the producer — `_build_intermediate_record`,
`declaration.build_declaration`, and `runner.review_completed_run` with a real Ed25519 key
— then asserts equality with `interface.RECORD_KEYS`, `interface.DECLARATION_FIELDS` and
`evidence.REVIEW_FIELDS`. It also drives real `LocalConsumptionState` terminal-state
transitions and a keyed reservation proof. 7 tests.

`produced_intermediate_record()` = `_build_intermediate_record(...)` +
`native_observations` + `test_only_run` — the two fields the native orchestrator appends at
`record_built`.

## 7. F06 — keyed identities, and the session is storage, not a claim

> *"unkeyed SHA256 over caller-readable facts is not authentication."*

Correct, and it was the deepest R1 defect. An editor who can write a field can recompute an
unkeyed digest, so the digest detected corruption and authenticated nothing.

* `record_mac(key, domain, value)` builds every record identity. A keyed identity is not
  the plain digest, an edit changes it, and a **different key** produces a different
  identity for the same document.
* `Session` records carry `_authentication == "KEYED_OPERATIONAL_MAC"` and a 64-hex
  `_binding_mac`; `facts()` recomputes it and refuses `tampered:<phase>`.
* The session file, the handoff, the review document and the issuance document are
  **protected storage**, verified under the custodian the protected **store** establishes
  (`approved_custodian`) — never a principal the caller names.
* Every read-modify-write takes an exclusive lock. `os.replace` alone is not a
  read-modify-write guarantee: two phases starting together both read, both modify, and the
  second silently discards the first — which is how a single-use record loses an entry. A
  held lock refuses with `REFUSAL_CONCURRENT`; an interrupted write leaves a named,
  detectable state rather than a merged one.

**The handoff ladder** — the R1 defect was that *moving* this file was enough.
Each rung is a different layer, and each must fail on its own:

| editor holds | result |
|---|---|
| the document file only | `detail == "result_digest"` |
| also rewrites the session's plain `result_sha256` | `detail == "tampered:execute"` (the session record's keyed MAC covers that digest) |
| also forces the session layer to agree | `detail == "result_identity"` — the layer R1 did not have |

**A defect found by this checkpoint's own test, and fixed here.** `Session.load()` gated
the protection check on `self.state` — the object's *previous* contents — and ran it
*after* `read_bytes`. In production every `load()` is on a fresh object, so the gate never
fired in a fresh process, which is exactly the process that matters: the session file is
edited between phases, by someone else. `load()` now establishes the protection verdict
**before reading the bytes**, on the **document on disk**; a bound session with no
protected store beside it is refused `REFUSAL_TRUST_ANCHOR`
/`session_without_protected_store`. This was not a test artefact — the failing test exposed
a real hole, and the fix made the suite *stronger*, not greener.

## 8. F07 — limits, stated plainly

These are properties R2 does **not** have, written down because a reader will assume them:

* **Not resistance to a compromised custodian.** The custodian owns the store, the key file
  and the session; if the custodian is hostile, the identities are theirs to mint.
* **Not rollback protection.** F06 makes an edit detectable; restoring an *older* valid
  durable state (consumption file, ledger) is not detected. The single-use gates are
  durable but not monotonic against a full rollback.
* **Not protection against arbitrary code execution in the same process.** The in-process
  seal is not a security boundary and is not described as one.
* **Not a native observation.** Portable mode, fabricated capture, substituted operating
  system — all labelled in the artifact, in the tests, and in the produced package
  (`operating_system_substitutions`).
* **Not an authorization to provision.** No operational, genuine or owner key was
  generated, read, copied or written; every key in the tests is a TEST literal created
  inside the test that uses it.

---

## 9. Results — exact counters

### 9a. Focused suite (the R2 closure set)

```text
pytest tests/experiments/test_term1_a2_opr01r2_fresh_process.py \
       tests/experiments/test_term1_a2_opr01r2_contract_matrix.py \
       tests/experiments/test_term1_a2_opr01r2_protected_storage.py \
       tests/experiments/test_term1_a2_opr01r1_connected_owner_cli.py \
       tests/experiments/test_term1_a2_opr01_owner_interface.py

84 passed, 0 failed          (~58 s)
```

Test counts: fresh-process 11 · contract matrix 7 · protected storage 9 · connected owner
CLI 45 · owner interface 12.

### 9b. Wider regression, and an honest note on its scope

`pytest tests/experiments` was run in full on a clean tree:

```text
8 failed, 2367 passed, 20 skipped, 35 errors    (16 min)
OPERATIONAL_INTERFACE_FAILURES = 0
```

The same eight selections fail on **R1's own commit `29768a6`**, in isolation, on this host
(verified by checking `29768a6` out and running exactly those node ids: `8 failed`). They
are pre-existing and outside this lane — `test_ai9_paired_synthetic`,
`test_offline_fixture_pack`, `test_research_evidence` (×2 plus 25 collection errors: the
sandbox lacks `alembic`), `test_rh04_issue132_environment_class` (×3),
`test_rh04_report_assembly` (10 collection errors), `test_term1_admission_checkpoint`.
None of those modules references the operational interface, the seam harness, or
`empirical_runner`. They are **not** claimed as passing here and are **not** fixed here.

R2's one genuine collateral was found and fixed: two tests in
`test_term1_a2_seam_connected.py` asserted the module-level `_GENUINE_ROOTS` registry was
**pristine**, which R2/F01 legitimately violates because each process now registers the
root it verified. The claim those tests make is "no fabrication was registered", so they
now snapshot/restore and assert on their own digest — a corrected premise, not a weakened
assertion. With that fix, `test_term1_a2_seam_connected.py` is 110 passed / 0 failed
alongside the connected owner CLI, in one process, in that order.

**A note on how this counter was obtained.** The first wide run reported 45 failures. It
was not a regression: the packet was being written while the suite ran, so the worktree was
dirty and `verify_running_source` refused every phase that re-verifies the running source
— which is F03 doing its job. The counter above is from a clean tree, committed first. The
gate is why "commit before every run" is a rule, not a habit.

Remaining failures in that wide run are **pre-existing and outside this lane** (environment
or unrelated modules; none of those files reference the operational interface, the seam
harness, or `empirical_runner`): `test_ai9_paired_synthetic`,
`test_offline_fixture_pack`, `test_research_evidence` (needs `alembic`, absent from this
sandbox), `test_rh04_issue132_environment_class`, `test_rh04_report_assembly`,
`test_term1_admission_checkpoint`. They reproduce in isolation on this host and are not
claimed as passing.

### 9c. Portable preservation

```text
CONTROLS=15
PASSED=14
FAILED=0
NOT_CLAIMED=1     (N3=REQUIRES_NATIVE_WINDOWS: execution_mode_not_native,
                   simulated_values_present)
fully_passed=False   (correct: N3 is not claimable off Windows)
```

Artifact: `docs/term1/TERM1_A2_OPR01R2_CAMPAIGN_PORTABLE_20261202.json`
bytes `15155`, sha256 `D6E9DF8A9E45A83266C4E102478E7B887F8F640D514730B6AB996377336A97EC`.

The R1 artifact was 15153 B / `8FBA6326…`. The only differing leaves are the child pid and
the inner report digest/len that derive from it (`4465` vs `4469` bytes: the pid is embedded
in the portable report, and this host hands out 5-digit pids). **Re-running R1's own commit
`29768a6` on this host reproduces the R2 numbers**, so the difference is host vintage, not
a behavioural regression: same 15 controls, same classifications, same 14/0/1 profile.

---

## 10. What is still blocked, and by what

`install` → `load_boundary_with_producer_key` → `provision_boundary(test_only=False)`
hard-wires operational authority to the **ratified original artifact**. Reading those
bytes is `ORIGINAL_ARTIFACT_ACCESS=NOT_AUTHORIZED`. There are exactly three ways past that
and two are prohibited:

| route | status |
|---|---|
| read the original artifact | **prohibited** (`ORIGINAL_ARTIFACT_ACCESS=NOT_AUTHORIZED`) |
| relax the target rule so a fabricated capture installs | **prohibited** (weakening a trust gate) |
| exercise every artifact-independent obligation on the installed boundary, record the artifact gate as an explicit blocker | **done** |

So: `authorize` cannot complete here, therefore `execute`/`review`/`issue`/`verify` cannot
complete end-to-end here, therefore **`ACTUAL_OPERATIONAL_EXECUTION=NOT_RUN`**. That is a
blocker named, not a result claimed.

## 11. Not run — the honest list

* `ACTUAL_OPERATIONAL_EXECUTION` — `NOT_RUN` (§10)
* `REAL_A2` — `NOT_RUN`
* Any native Windows observation of protected storage, restricted logon, Job Objects or
  handle pinning — `REQUIRES_NATIVE_WINDOWS` (`N3`)
* Genuine evidence issuance, model retraining, historical admission — `NOT_AUTHORIZED` /
  `CLOSED`
* Rollback resistance and compromised-custodian resistance — not tested, not claimed

## 12. Standing prohibitions (unchanged)

`OPERATIONAL_AUTHORITY_PROVISIONING=NOT_AUTHORIZED`;
`ORIGINAL_ARTIFACT_ACCESS=NOT_AUTHORIZED`;
`ORIGINAL_ARTIFACT_EXECUTION=NOT_AUTHORIZED`;
`GENUINE_EVIDENCE_ISSUANCE=NOT_AUTHORIZED`; `MODEL_RETRAINING=NOT_AUTHORIZED`;
`HISTORICAL_ADMISSION=CLOSED`; `A3=HOLD`; `B=HOLD`; `C3=HOLD`; `MERGE=HOLD`.

## 13. Honest statement of scope

* No operational, genuine or owner key was generated, read, copied or written.
* The original artifact was **not** accessed; none of its bytes appear anywhere here. Its
  ratified **identity constants** are used, because the installer's target rule names them.
* `ACTUAL_OPERATIONAL_EXECUTION=NOT_RUN`; `REAL_A2=NOT_RUN`;
  `GENUINE_EVIDENCE_ISSUANCE=NOT_AUTHORIZED`.
* The substituted operating system is labelled in the code, in the tests, and inside the
  produced artifact. Nothing here is described as a native observation, and an in-process
  seal is never described as protection against arbitrary code execution.
* The V13-R5 acceptance remains the record of its own execution at `3f14152`: report
  `A58A34FE…316F4AFC`, N1 state `E7549EE4…434554E`, N1 ledger `EC362905…51D9B3F7`. Nothing
  here re-derives, re-labels or reuses those values.
