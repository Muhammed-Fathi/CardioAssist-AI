# TERM1 A2 — V13-R5 FINAL NATIVE CAMPAIGN CLOSEOUT

**Status:** CLOSED — the fabricated native campaign is accepted within its declared scope
**Branch:** `arena/b7a7d9ec-cardioassist-ai`
**Accepted executable HEAD:** `3f141524935dfa8d321b21e7d32acdb9ded0d029`
**Accepted executable tree:** `9988487cc869244d5c32dc926168ed0eb87453b0`
**Date:** 2026-12-02

```
LANE=ARENA_3
CHECKPOINT=V13_R5_FINAL_NATIVE_ACCEPTANCE

ACTUAL_NATIVE_WINDOWS_CAMPAIGN=PASS
NATIVE_CAMPAIGN_CONTROLS=15_OF_15
FULL_NATIVE_CAMPAIGN_ACCEPTANCE=APPROVED_WITHIN_DECLARED_FABRICATED_SCOPE

N1_ACTUAL_OWNER_VERIFICATION=PASS
N3_ACTUAL_OWNER_VERIFICATION=PASS
OLD_OWNER_EVIDENCE=PRESERVED

ADDITIONAL_FABRICATED_CAMPAIGN_EXECUTION=NOT_REQUIRED

REAL_A2=NOT_RUN
OPERATIONAL_AUTHORITY_PROVISIONING=NOT_AUTHORIZED
GENUINE_EVIDENCE_ISSUANCE=NOT_AUTHORIZED

A3=HOLD  B=HOLD  C3=HOLD  MERGE=HOLD
```

This document is the closeout of the **fabricated** campaign. It is not, and must never be
read as, acceptance of operational A2, genuine evidence issuance, or clinical validity.

---

## 1. Accepted immutable executable identity

| item | value |
|---|---|
| repository | `github.com/Muhammed-Fathi/CardioAssist-AI` |
| branch | `arena/b7a7d9ec-cardioassist-ai` |
| accepted HEAD | `3f141524935dfa8d321b21e7d32acdb9ded0d029` |
| accepted tree | `9988487cc869244d5c32dc926168ed0eb87453b0` |
| parent | `99480971306079bd3c5624da8d07a2f39b98b3fd` (V13-R4) |
| candidate checkout (owner host) | `E:\CardioAssist-A2-V13R5-3f14152` |
| candidate identity at execution | `EXACT_MATCH` |
| worktree at execution | `CLEAN` |

Protected branch identities, re-verified by this session against the remote:

| branch | HEAD |
|---|---|
| Arena 1 `arena/7f525839-cardioassist-ai` | `981fbf987a73c95fc13a1dae23d6d1c045dfbd1b` |
| Arena 2 `arena/4cda2423-cardioassist-ai` | `1e5ada7e1f120d38012c3315c570d804ec80b683` |
| `main` | `c6a6bdee46a552a2b0d705a723c862ff8a95be4d` |

All three match Central's declarations; none was touched by this work.

---

## 2. Actual owner-host V13-R5 acceptance

Run on the owner's Windows host against the pinned runtime and the existing restricted
account. Values below are **owner-supplied and owner-observed**.

```text
CAMPAIGN_EXIT_CODE=0
REPORT_EXISTS=True
CONTROLS=15
PASSED=15
FAILED=0
NOT_CLAIMED=0
FULLY_PASSED=True

EXECUTED_PASS=4
EXECUTED_REFUSAL=11

PREVIOUS_EVIDENCE=7_OF_7_PASS
HISTORICAL_N1_STATE=PRESERVED
```

The previous V13-R4 result — `14_OF_15`, one failure (N1) — is **not** rewritten. It
remains the record of that execution. V13-R5 is a separate execution with a separate
result, and both are true of their own run.

---

## 3. Complete N0–N14 results

| control | meaning | classification | result at V13-R5 |
|---|---|---|---|
| N0 | execution leg ran in the declared mode | `EXECUTED_PASS` | PASS |
| N1 | anchor-manifest tampering | `EXECUTED_PASS` | **PASS** (corrected; see §4) |
| N2 | sibling-set substitution | `EXECUTED_REFUSAL` | PASS (`issuance_sibling_set_wrong`) |
| N3 | direct Job-Object kill-on-close | `EXECUTED_PASS` | **PASS** (see §5) |
| N4 | quarantine refusal | `EXECUTED_REFUSAL` | PASS |
| N5 | second deserialization refusal | `EXECUTED_REFUSAL` | PASS |
| N6 | unexpected warning refusal | `EXECUTED_REFUSAL` | PASS |
| N7 | authorization replay | `EXECUTED_REFUSAL` | PASS |
| N8 | revocation between reservation and issuance | `EXECUTED_REFUSAL` | PASS |
| N9 | high-water regression | `EXECUTED_REFUSAL` | PASS |
| N10 | fabricated evidence refused for genuine use | `EXECUTED_REFUSAL` | PASS |
| N11 | off-pin runtime refusal | `EXECUTED_PASS` | PASS (`PINNED_HOST_DOWNGRADE_NOT_EXERCISABLE` — see §9.1) |
| N12 | simulated custody refused as native | `EXECUTED_REFUSAL` | PASS |
| N13 | surviving process / incomplete cleanup | `EXECUTED_REFUSAL` | PASS |
| N14 | structural claim as measured evidence | `EXECUTED_REFUSAL` | PASS |

`EXECUTED_PASS=4` (N0, N1, N3, N11) and `EXECUTED_REFUSAL=11` — the two counts sum to
fifteen and match the declared contract.

---

## 4. Actual N1 correction verification

N1 was the only V13-R4 failure. Its correction is verified by the owner's own reading of
the durable files after the campaign.

```text
N1_PASSED=True
N1_EXPECTED_REFUSAL=anchor_manifest_digest_mismatch
N1_REFUSAL_TRANSPORT=expected_refusal_observed
N1_REFUSAL_ACCEPTED=True
N1_REFUSAL_RAISED_BY=the production launcher gate

N1_WORK_EXISTS=True
N1_STATE_EXISTS=True
N1_LEDGER_EXISTS=True

N1_HIGH_WATER=0
N1_RESERVED_COUNT=0
N1_CONSUMED_COUNT=1

N1_DECISION=BURNED
N1_PHASE=spec_built
N1_EXECUTED=False
N1_EXECUTOR_RAN=False
N1_EVIDENCE_VALIDATED=False

N1_TERMINAL_STATE_CONSISTENT=True
N1_LEDGER_ENTRIES=1
POSITIVE_LEG_UNCHANGED_VERIFIED=True
```

### What each corrected defect now shows

**F01 — the workspace parent.** V13-R4 passed `root/"work"` without creating it, so the
accepted guard `verify_ntfs_volume_and_ancestors` (line 1641, `not p.exists()`) refused
with `invalid_workspace_parent_path` before the session was entered. The owner now reads
`N1_WORK_EXISTS=True`, and the guard ran its real NTFS, ACL, reparse, containment and
handle-pinning checks against that directory — it was satisfied, not bypassed.

**F02 — the authorization lifecycle.** V13-R4 left `HIGH_WATER=0 / RESERVED=1 /
CONSUMED=0` with no ledger at all. The owner now reads `CONSUMED_COUNT=1`,
`RESERVED_COUNT=0`, `N1_LEDGER_EXISTS=True`, `N1_LEDGER_ENTRIES=1`,
`N1_TERMINAL_STATE_CONSISTENT=True` — one durable terminal decision, BURNED, at
`<campaign_root>/n1/state/completion_ledger.json`, beside the consumption state it
describes. The nested `n1/n1` drift is gone.

**F03 — the refusal transport.** The expected code is
`anchor_manifest_digest_mismatch`, the transport status is `expected_refusal_observed`,
and it was raised by **the production launcher gate** — not by the campaign. The
campaign never raises this code; it reads it from the production channel.

### The statement N1 does and does not make

The launcher refusal occurred **before worker execution**. This is why
`N1_EXECUTED=False`, `N1_EXECUTOR_RAN=False`, `N1_PHASE=spec_built` are the honest
values, and why the independent authorization was correctly **burned without executing
the tampered artifact**.

N1's PASS therefore means: *the production digest gate rejected a tampered anchor
manifest, and the authorization was durably disposed of exactly once.* It does **not**
mean a worker process ran and refused. See §9.3 for the provenance of the compatibility
fields that could otherwise be misread as a worker observation.

---

## 5. Actual N3 kernel verification

N3 reproduced its V13-R4 success as its own independent experiment:

```text
N3_CLASSIFICATION=EXECUTED_PASS
N3_OBSERVED=job_object_kill_on_close_observed

CHILD_ACTIVE_BEFORE_CLOSE=True
CHILD_EXITED_AFTER_CLOSE=True
DIRECT_TERMINATION_EVIDENCE=True

MEASURED_BY=kernel_wait_after_job_handle_close
```

No simulated kernel evidence is substituted. This is a live child inside a kill-on-close
Job Object, observed to die when the last job handle was closed, on the owner's kernel.

---

## 6. Positive execution-leg evidence

```text
EXECUTION_MODE=NATIVE_PROTECTED_SESSION
MEASURED_CUSTODY=NATIVE_HANDLE_PINNED

CREATED_SUSPENDED=True
JOB_BOUND_BEFORE_RESUME=True
DESCENDANTS_TERMINATED_VERIFIED=True

ACTIVE_JOB_PROCESSES_REMAINING=0
OPEN_HANDLES_REMAINING=0

CLEANUP_VERIFIED=True
RUN_ROOT_REMOVED_VERIFIED=True
SIMULATED_OBSERVATIONS=[]

CONTRACT_VALIDATED=True
MANDATORY_EXECUTION_LEG_EVIDENCE_VALIDATED=True

TERMINAL_DECISION=COMMITTED
TERMINAL_PHASE=execution_declaration_built
TERMINAL_STATE_CONSISTENT=True
CONSUMED=True
STILL_RESERVED=False

ATOMICITY=NOT_CLAIMED
```

Declaration, correct and unchanged in kind:

```text
AUTHORITY_DOMAIN=TEST_ONLY_FABRICATED
ARTIFACT_ORIGIN=SYNTHETIC_ORIGIN
GENUINE_ELIGIBLE=False
disqualifiers = ["fabricated_authority_domain", "synthetic_artifact_origin"]
```

The two disqualifiers are the reason this run can never be promoted: its authority domain
is fabricated and its artifact origin is synthetic. `genuine_eligible=False` is the
declaration refusing to be mistaken for an operational execution.

---

## 7. Authorization lifecycle evidence (both legs)

| | positive leg | N1 (independent) |
|---|---|---|
| state directory | `<campaign_root>/state` | `<campaign_root>/n1/state` |
| ledger | `<campaign_root>/state/completion_ledger.json` | `<campaign_root>/n1/state/completion_ledger.json` |
| terminal decision | `COMMITTED` | `BURNED` |
| phase | `execution_declaration_built` | `spec_built` |
| executed | `true` | `false` |
| consumed | `true` | `true` |
| still reserved | `false` | `false` |
| high-water | `1` | `0` (a burn does not advance it) |
| consistent | `true` | `true` |

The two stores are separate. N1's burn neither added an entry to the positive ledger nor
moved the positive high-water mark; `POSITIVE_LEG_UNCHANGED_VERIFIED=True` is the owner's
reading of that comparison, which the control performs against a snapshot taken before
N1 runs.

Owner-observed file identities:

| file | SHA256 |
|---|---|
| N1 `consumption_state.json` | `E7549EE4632C1C3F6A543DAE0A715D272C264024557EBD3E73BD5C945434554E` |
| N1 `completion_ledger.json` | `EC3629054E2B01720EB74AB06D3BFBE66571663AF101DC2AB7466BD051D9B3F7` |
| campaign report | `A58A34FEF95AE0674C8960304149FA516AFC1E66C8E9BCFFB14EEC9D316F4AFC` |
| worker report (4451 bytes) | `6c6817e66ebf02a8f42c2f120f5cc0c42edf5a9f474ea90ef979d9a648ca2db9` |

---

## 8. Runtime pins

Measured on the owner's host and accepted:

```text
Python         = 3.12.9
NumPy          = 1.26.4
SciPy          = 1.15.3
scikit-learn   = 1.6.1
Joblib         = 1.4.2
Threadpoolctl  = 3.6.0
```

Runtime: `E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe`
Restricted account: `.\cai-a1-stage-worker`
External workspace: `E:\CAI-A2-Native-Work`

The environment is preserved exactly: no runtime rebuild, no dependency change, no
account recreation, no credential reset, no machine rename.

---

## 9. Explicit residual qualifications

These are recorded, not resolved, and none of them reopens the accepted campaign.

### 9.1 — N11: no off-pin execution was performed

N11 reported `PINNED_HOST_DOWNGRADE_NOT_EXERCISABLE`. The **actual off-pin execution was
not performed** on the owner host, because the accepted runtime is on-pin and the control
will not manufacture a downgrade to demonstrate one. N11's PASS is a positive observation
of that non-exercisability under a pinned host — it is **not** an off-pin execution claim,
and this document makes none.

### 9.2 — two nulls on the positive leg stay null

The positive execution leg reported `job_kill_on_close_configured=null` and
`containment_enforced=null`. These are **unavailable measurements**, not zeros and not
successes. They must not be converted into direct measurements, and they are not.

### 9.3 — N3's evidence is actual, and distinct from those nulls

N3's independent kernel experiment is actual evidence about kill-on-close on this host
(§5). It remains **distinct** from the positive leg's two null fields, which are about a
different session and were never measured. The existence of N3's direct measurement does
not backfill the positive leg's nulls.

### 9.4 — the N1 lifecycle is closed, not universally guaranteed

The observed N1 lifecycle completed successfully: one reservation, one burn, one ledger
entry, consistent state. This establishes that the corrected path works for **this
execution**. It does not establish an absolute guarantee across every possible
interruption — a process kill between the ledger write and the state write is handled by
`reconcile_terminal_state`, but no claim is made that every conceivable failure mode has
been exercised.

### 9.5 — two source qualifications from the previous review, assessed

Central asked that these be assessed for reachability and relevance to operational A2
rather than discarded or treated as an automatic reopening. Both are real. Both live in
the **N1 control**, not in the operational path.

**(a) Exception-type resolution outside the enclosed completion attempt.**
`empirical_campaign._n1_tamper_manifest_fresh_session` resolves the accepted session's
error class on the line immediately **before** the `try:` that the `finally` (and
therefore the burn) encloses:

```python
site = ledger.CompletionSite(...)          # the decision site exists
staging_error = _accepted_staging_error()  # <-- outside the enclosed attempt
refusal_codes: dict = {}
failure = None
try:
    ...                                    # the burn's `finally` encloses from here
finally:
    burned = _burn_independent_authorization(site=site, ticket=ticket)
```

*Reachability.* `_accepted_staging_error()` is a bare `from ... import
windows_protected_staging` plus an attribute read. If that raised, the exception would
propagate **before** the `try`, so the N1 reservation would be left un-burned with no
ledger entry — the `6390C1DC…F082` shape. It is unreachable in practice: the same module
is imported moments earlier inside the enclosed attempt (`native._staging_module()`), so
a failure here would already have failed there, and on any host that can run the campaign
the module is present. It is nevertheless a genuine theoretical hole in the "exactly one
decision, whatever happens" claim.

*Relevance to operational A2.* **None.** This code exists only in the fabricated
campaign's control. The operational route uses
`empirical_runner.run_native_empirical_verification`, which resolves nothing outside its
enclosure (see `empirical_runner.py:917` — the site is built and the `try` follows
immediately), and `empirical_runner.py:925` initialises `reason = ""` so no fixed label
is involved.

*Proposed correction, NOT applied.* Move the resolution to module import time or inside
the `try` (and treat an unresolvable class as a burn reason). This would be a
three-line change in the campaign control only. It is **not** applied here because §9
forbids reopening the accepted campaign for it, and because it cannot change any accepted
result. Available for a Central-approved micro-correction if desired.

**(b) The fixed burn-reason label.**
`_burn_independent_authorization` always calls
`site.finish(executed=False, reason="campaign_n1_anchor_manifest_tampered")`, so a burn
caused by an unexpected failure is still labelled as a tamper burn.

*Reachability.* Always — every N1 burn carries that reason, including the ones whose
cause was an infrastructure failure.

*Effect.* Cosmetic and confined to the diagnostic field: the `decision` (`BURNED`), the
`phase` (where it actually got to), and `executor_ran` / `evidence_validated` are all
accurate. Only the human-readable `reason` string is over-specific. The phase already
distinguishes causes (`spec_built` for a gate refusal versus `reservation_binding` for a
workspace failure).

*Relevance to operational A2.* **None**, for the same reason: the operational path never
sets a fixed reason — `run_native_empirical_verification` passes `reason=""` and lets
`CompletionSite` derive `execution_failed` or `mandatory_evidence_invalid:<phases>`
(`empirical_runner.py:925`, `empirical_ledger.py` `finish`).

*Proposed correction, NOT applied.* Thread the originating refusal code into the reason
(e.g. `f"campaign_n1_burned:{code}"`). Cosmetic; not applied for the same reason as (a).

### 9.6 — the completion decision does not certify campaign acceptance

The positive leg's `COMMITTED` decision is a statement about **that authorization**. It
does not certify overall campaign acceptance. Overall acceptance is established by the
complete N0–N14 report **and** Central's review of it, which is what this document
records. This separation is deliberate and is carried in the ledger itself as
`campaign_accepted: false`.

### 9.7 — N1 compatibility fields and producer provenance

The V13-R5 N1 detail carries `worker_exit_code=1` and `code_source=worker_report`.
**Neither is an observed worker process exit, and neither is a worker-generated refusal
report.** Both are produced by the `NativeRunnerRefusal` branch of
`_n1_tamper_manifest_fresh_session`, which constructs
`{"returncode": 1, "report": {"code": str(refusal.code)}}` from the **launcher gate's own
exception**:

- `returncode: 1` is a **literal** in the source (`empirical_campaign.py`, the
  `except native.NativeRunnerRefusal` branch) — no process was waited on;
- the `report` dict is **constructed** from `refusal.code`, not read from a file;
- because `report.code` is populated, `_n1_parse_worker_code` returns it first and
  `_n1_refusal_transport` consequently reports `code_source="worker_report"`.

The owner's independent reading confirms the producer: `N1_REFUSAL_RAISED_BY=the
production launcher gate` and `N1_EXECUTOR_RAN=False`. The authoritative provenance is
that the code travelled on the launcher's own `NativeRunnerRefusal`, **before** worker
execution. `worker_report` in `code_source` is a label naming which channel in the
outcome mapping held the value; it must not be read as "a worker wrote a report".

This is recorded as an explicit qualification. It is **not** corrected here because the
accepted executable identity must be preserved, and because a change to the label cannot
alter any accepted result.

### 9.8 — technical-only, fabricated-domain evidence

All accepted evidence in this closeout is technical-only and fabricated-domain. It
supports no clinical claim, no serving-eligibility claim, no historical producer-version
claim, and no historical reproducibility claim. `serving_eligibility` remains
`RESEARCH_ONLY`; `HISTORICAL_ADMISSION` remains `CLOSED`.

---

## 10. Fabricated versus operational execution — held apart

| | this campaign | operational A2 |
|---|---|---|
| authority domain | `TEST_ONLY_FABRICATED` | operational (does not exist) |
| artifact origin | `SYNTHETIC_ORIGIN` | the owner's original bundle |
| genuine eligible | `false` | would be the point |
| boundary | fabricated, provisioned in-process | `OPERATIONAL_BOUNDARY is None` |
| workspace parent | nonce-named `cai_a1_stage_*` inside the campaign root | same mechanism |
| kernel containment | **real** | **real** |
| state | `REAL_A2=NOT_RUN` | `NOT_RUN` |

The machinery proven here is the same machinery operational A2 would use: the accepted
protected session, the Job Object containment, the pinned handles, the DACLs, the ledger.
What is fabricated is the **authority and the artifact**, not the containment. That is
precisely why this closeout is worth having, and precisely why it is not operational
acceptance.

---

## 11. Owner-supplied evidence hashes (immutable; not independently accessed)

This session runs on Linux and **did not access the owner's Windows filesystem**. Every
hash below is owner-supplied and is reproduced as an anchor only.

| item | SHA256 |
|---|---|
| V13-R5 campaign report | `A58A34FEF95AE0674C8960304149FA516AFC1E66C8E9BCFFB14EEC9D316F4AFC` |
| V13-R5 N1 consumption state | `E7549EE4632C1C3F6A543DAE0A715D272C264024557EBD3E73BD5C945434554E` |
| V13-R5 N1 completion ledger | `EC3629054E2B01720EB74AB06D3BFBE66571663AF101DC2AB7466BD051D9B3F7` |
| V13-R5 worker report (4451 B) | `6c6817e66ebf02a8f42c2f120f5cc0c42edf5a9f474ea90ef979d9a648ca2db9` |
| V13-R4 campaign report | `A5D171D9264B742A30274EB7C7F48CA791BD8AA9E5214D89AAE74F6B9FB42BD2` |
| V13-R4 failed N1 consumption state | `6390C1DCAEB5EB0CC353B83DE5FC29D57041F679534BD228343D59FC7135F082` |
| V13-R3 campaign report | `E6431A0A871FD468C125B36BB46461A88C5591BC2A44E59DAD2865FC0444F572` |
| V13-R2 attempt 1 — completion ledger | `FE2B4A50093F2AED0CC8F00F62A16260814D1E7EA5E254B0AE7765E5ADA1E455` |
| V13-R2 attempt 1 — consumption state | `5B2D20485160C55B9A770186517E0603FBA57E0E2D51290700B1C6730A3B905A` |
| V13-R2 attempt 2 — completion ledger | `F7425A10593AE563DE2D21390E754461BC7EB44E7479FB05F8F0280FB291A7D9` |
| V13-R2 attempt 2 — consumption state | `2D4881638461ACDDBE3D79319AEBCE8B10136A62A0D687A0B1AECBC564F2E959` |

Locations:

```
<campaign_root>/n1/state/consumption_state.json
<campaign_root>/n1/state/completion_ledger.json
```

with `<campaign_root>` = `E:\CAI-A2-Native-Work\run-v13r5-dadb07c53300` and the report at
`E:\CAI-A2-Native-Work\native-v13r5-dadb07c53300.json`.

### Preservation, stated precisely

The seven previously recorded owner evidence hashes all matched before and after the
V13-R5 execution. The **historical V13-R4 failed N1 state is unchanged** — it was not
modified, reconciled, consumed, burned, re-decided or replayed. No previous campaign root
was replayed. No earlier failure was retrospectively converted into a pass.

---

## 12. Publishing the original sanitized owner report

The owner's report is **not** in this repository, and it is not reconstructed here from
selected fields. Rebuilding a document from fields and presenting it as the report would
be a false byte identity claim, which is explicitly forbidden.

What this repository carries instead is the **owner-supplied evidence summary with
explicit provenance** (§11 and `TERM1_A2_V13R5_OWNER_EVIDENCE_SUMMARY_20261202.json`).

To publish the original sanitized bytes in a later authorized step, run on the owner host:

```powershell
$Report = "E:\CAI-A2-Native-Work\native-v13r5-dadb07c53300.json"

# 1. prove the bytes are the ones already recorded
Get-FileHash -LiteralPath $Report -Algorithm SHA256
#    must equal A58A34FEF95AE0674C8960304149FA516AFC1E66C8E9BCFFB14EEC9D316F4AFC

# 2. copy into the candidate checkout under a NEW, unambiguous filename
$Dest = "<candidate checkout>\docs\term1\evidence\TERM1_A2_V13R5_OWNER_NATIVE_REPORT_20261202.json"
Copy-Item -LiteralPath $Report -Destination $Dest

# 3. prove the copy is byte-identical to the source
$a = (Get-FileHash -LiteralPath $Report -Algorithm SHA256).Hash
$b = (Get-FileHash -LiteralPath $Dest   -Algorithm SHA256).Hash
if ($a -ne $b) { throw "COPY_DID_NOT_REPRODUCE_THE_HASH" }

# 4. inspect for anything that must not be published (paths, account names)
Select-String -LiteralPath $Dest -Pattern 'E:\\|C:\\|cai-a1-stage-worker|password'
```

If step 4 returns anything, **stop** and report it: the campaign report is designed to be
path-free and secret-free, so a hit is a real finding rather than an expected one.

Commit that single file on this branch with a documentation-only commit, and record its
hash in the next checkpoint. Until then this closeout's status is
`ORIGINAL_OWNER_REPORT_PUBLICATION=PENDING_OWNER_TRANSFER`.

---

## 13. Changed paths in this checkpoint

Documentation only. The accepted executable source is **byte-identical** to
`3f14152`. This is proven at the subtree level, which is stronger than a file diff:

| subtree | tree hash at `3f14152` | tree hash at the documentation HEAD |
|---|---|---|
| `term1_ai_worker/` | `b540ccd91014311e11739bc28c02022b30f03f58` | `b540ccd91014311e11739bc28c02022b30f03f58` |
| `tests/` | `56d8899e1b20fb6605e1f4ceb5b5ee18076ebb65` | `56d8899e1b20fb6605e1f4ceb5b5ee18076ebb65` |

The full-tree diff between the accepted executable commit and this documentation commit
contains exactly four added paths, all under `docs/`:

| path | change |
|---|---|
| `docs/term1/TERM1_A2_V13_R5_FINAL_CAMPAIGN_CLOSEOUT_20261202.md` | **new** — this document |
| `docs/term1/TERM1_A2_V13_R5_OPERATIONAL_A2_READINESS_AUDIT_20261202.md` | **new** — deliverable B |
| `docs/term1/TERM1_A2_V13_R5_NEXT_OPERATIONAL_EXECUTION_PLAN_20261202.md` | **new** — deliverable C |
| `docs/term1/evidence/TERM1_A2_V13R5_OWNER_EVIDENCE_SUMMARY_20261202.json` | **new** — owner-supplied anchors with provenance |

---

## 14. Governance

```
FULL_NATIVE_CAMPAIGN_ACCEPTANCE        = APPROVED_WITHIN_DECLARED_FABRICATED_SCOPE
ACTUAL_NATIVE_WINDOWS_CAMPAIGN         = PASS
ADDITIONAL_FABRICATED_CAMPAIGN_EXECUTION = NOT_REQUIRED
V13_R6_CAMPAIGN_REWORK                 = NOT_REQUIRED

REAL_A2                                = NOT_RUN
OPERATIONAL_AUTHORITY_PROVISIONING     = NOT_AUTHORIZED
ORIGINAL_ARTIFACT_ACCESS               = NOT_AUTHORIZED
ORIGINAL_ARTIFACT_EXECUTION            = NOT_AUTHORIZED
GENUINE_EVIDENCE_ISSUANCE              = NOT_AUTHORIZED

HISTORICAL_ADMISSION                   = CLOSED
A3_ACTIVATION                          = NOT_AUTHORIZED
B_ACTIVATION                           = NOT_AUTHORIZED
C3_ACTIVATION                          = NOT_AUTHORIZED
MERGE                                  = HOLD
```

No operational key was generated. No private key material was accessed. No password,
private key, original model byte or raw sensitive artifact was written into this
repository or into any message. No retraining, no scientific-scope expansion, no backend,
database, React or Flutter change.

---

## 15. One-line summary

The fabricated native campaign passed 15 of 15 on the owner's actual Windows host with the
accepted executable identity, N1's two defects are proven corrected by the owner's own
reading of the durable ledger, N3's kernel evidence is actual, every earlier failure and
hash is preserved as recorded, and nothing about this result is operational A2
acceptance.
