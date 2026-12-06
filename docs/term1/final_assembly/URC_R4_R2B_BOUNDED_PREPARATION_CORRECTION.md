# URC R4-R2b — bounded correction of F01, F02, F03

**Status:** `READY_FOR_CENTRAL_REVIEW`
**Predecessor:** `f6703a9` (R4-R2, published)
**Windows native acceptance:** `OWNER_LOCAL_REQUIRED`
**Clinical use:** `NOT_AUTHORIZED` — **Merge:** `HOLD`

---

## 1. What this checkpoint is

Three defects, and nothing else. No redesign, no feature, no retraining, no reopening of
the accepted scientific, backend, explanation or dashboard components. The accepted
cross-phase contract, the asymmetric authentication design, the generated worker launcher,
the staged-path reconciliation and the child-listener implementation are **unchanged**.

The three defects shared a property worth naming before the fixes, because it is the reason
they survived the previous review: **each was invisible to an assertion of the form the
previous review used.** F01 was an ordering of *assignments* asserted as an ordering of
*resources*. F02 was a *mutation* question asserted as a *read* question. F03(d) was a
parameter asserted by its *declaration* rather than by its *presence in the command*.

---

## 2. F01 — Phase A execution order

### The defect, confirmed against the published tree

`git show f6703a9:.../phase-a-prepare.ps1`, read at:

| line | what happens |
|---|---|
| 764 | `New-Item -Path $ProbeRoot` — **read**, not yet assigned |
| 874–894 | `$Canonical.staging_root` etc. — **read**, not yet assigned |
| 929–936 | `$OpsRoot`, `$Canonical`, `$ProbeRoot` — assigned |

R4-R2 moved the probe section after provisioning. That was the correct fix for
*resource-before-probe*, and the move carried the three layout assignments downstream of
the sections that consume them. Under `Set-StrictMode -Version Latest` a read of an
unassigned variable is a terminating error, so Phase A could not start on any Windows
machine. It was a deterministic blocker, not a latent risk.

The assertion that was supposed to prevent it — *the probe resource exists before the probe
runs* — was satisfied. The property that broke was not about resources.

### The correction

A new **A0** block resolves `$OpsRoot` → `$Canonical` (via `--print-layout`) →
`$ProbeRoot` before the phase banner. The stale assignments are removed from the probe
section, which now prints only its preamble and points at A0.

Execution order, verified by locating the first invocation of each step in the committed
file:

| order | line | step |
|---|---|---|
| — | 138 | phase banner (prints only) |
| 1 | 129 | resolve the layout |
| 2 | 846 | create the protected resources |
| 3 | 859 | apply permissions |
| 4 | 1031 | construct the manifest |
| 5 | 1175 | run the probes |
| 6 | 1233 | issue the verdict |

### The test is assignment-before-use, not resource-before-probe

`test_no_deployment_script_reads_a_variable_before_assigning_it` runs over **every** shipped
script. It is calibrated by two synthetic controls in the same file: one reproduces the
defect shape (read in section 1, assign in section 3, with a plausible resource order) and
must be caught; the other is a correctly ordered script and must be clean. Without both, the
test would only prove that it does not crash.

**The analysis found three more live instances of the class**, none of which the previous
suite could see:

| script | variable | state at `f6703a9` |
|---|---|---|
| `phase-a-prepare.ps1` | `$DashboardPython` | read in the manifest, never declared |
| `phase-c-launch.ps1` | `$DashboardAccount` | read at 814, never declared |
| `owner-entry.ps1` | `$BackendPython` | used for every contract call, never assigned |

Each is now either a declared optional parameter or an explicit value. It also caught a
defect **I introduced during this work** — the tree-determination block placed after its
consumer — which is the clearest evidence the check is load-bearing rather than decorative.

---

## 3. F02 — Actual protected provisioning

Three conflations, each of which made "role-restricted" a statement the machine did not
honour.

### 3.1 Denying read is not denying mutation

`NO_ACCESS` was provisioned as `/deny <sid>:(RX)`. That denies read and traverse and leaves
every write right in place, so a role could not read the artifact it was denied and could
still replace it. The evaluator compounded it by asking only `can_read`.

Corrections, in both directions:

* the deny ACE now carries the full protected-rights mask (`0x001F01FF`);
* `evaluate_access_mode(…, NO_ACCESS)` decides on `MUTATION_MASK`, and separately on
  `PERMISSION_MASK` (`WRITE_DAC` / `WRITE_OWNER`) — a holder that can re-permission an
  object can undo its own denial, so a mask that omits those rights is not a denial.

The falsifying control reprints the defect exactly: `(RX)` denied **plus** an inherited
`GENERIC_WRITE`, and asserts the verdict fails with `mutation_granted:0x40000000`.

### 3.2 Adding an ACE is not removing an inherited one

A role ACE on a directory under a parent that grants `BUILTIN\Users` Modify does not
restrict the directory. The verifier now reports `BROAD_GROUP_WRITE:<sid>:<mask>` across
runtime, temp, code, staging, probe and database objects, naming the principal rather than
saying "ACL wrong".

Note what the evaluator models, because it defeats a tempting argument: `S-1-1-0` (Everyone)
is in every token by construction, so an inherited allowance is visible to the role's own
evaluation. "That ACE is not for the role" is not available as a defence.

### 3.3 A protected runtime with a shared TEMP is decorative

A role whose process inherits a machine-wide `%TEMP%` writes outside the runtime that was
restricted. Each role now has its own temp, provisioned and recorded.

### 3.4 The provisioning is COPIES, not in-place ACL edits

This is the constraint that shapes the whole fix. The historical ACLs must not be rewritten,
**and** a directory under a broadly-writable parent cannot be made role-restricted in place.
Both are satisfied by provisioning new objects inside the private ops root:

| object | created as |
|---|---|
| per-role runtime + temp | new directories, `icacls /inheritance:r` |
| source checkout | `git archive` of the reviewed commit → `<ops>/code` |
| deployment database | byte copy of the prepared database → `<ops>/database/urc.sqlite3` |

Every one is created under a parent this deployment controls, so its DACL is composed here
and contains no broad-group entry. The originals keep their ACLs.

The manifest names the **copies**, because those are the objects the verifier evaluates. It
separately records the originals (`owner_repo_root`, `owner_prepared_database`,
`owner_database_sha256`) as unmodified inputs, so "we did not touch it" is a record rather
than an omission a reader must infer.

The historical interpreters are recorded as input pins and **not** re-ACLed. No runtime or
interpreter upgrade: the existing compatibility pins are untouched.

### 3.5 The pure ACE evaluator remains supplemental

No kernel effective-access claim is made here. `evaluate_access`, `evaluate_mutation` and
`evaluate_broad_groups` are a pure-Python evaluator of a DACL; they are not an `AccessCheck`
against a real token and this checkpoint does not present them as one.

---

## 4. F03 — Owner entry

**(a) The multi-line `python -c`.** Windows PowerShell 5.1 does not deliver a here-string to
a native executable as one argument, so the dependency probe died in the tokenizer and the
owner was told to rebuild a runtime that was fine. Replaced by a file written with
`UTF8Encoding($false)` — PS 5.1's `Set-Content -Encoding utf8` writes a BOM and python
rejects one — executed by path, removed in a `finally`.

**(b) `-WhatIfOnly` required the checkout it declines to create.** The contract is now
resolved from `PSScriptRoot` first, because that copy is certain to exist during a dry run;
the fresh checkout is preferred only when it exists. When the tree SHA is not yet knowable,
the command is still printed carrying `<REVIEWED_TREE>` and a line saying it will not run
until replaced. Printing no command is a worse outcome than printing one that names what to
confirm.

**(c) Commit and tree compared as an independent pair.** Both are read and both are
reported; the checkout's pair is compared against the values the script did not derive.

**(d) `-PreparedStageApplied` now in the actual command**, supplied only when a handoff was
observed, so it asserts what was seen rather than a default. The renderer emits it as a
switch — `-PreparedStageApplied "True"` binds as a positional string, leaves the switch
false and tells the phase the opposite of what was meant.

**(e) Pristine database checks are mandatory.** `ExpectedDatabaseSha256` is a mandatory
Phase A parameter, enforced before anything is copied; a mismatch stops the phase. The hash
is checked again after the copy, and an existing deployment database is never overwritten.

### Two latent test defects, both the same shape

While writing these tests, two of them could not see what they asserted about:

* `[A-Za-z]+` truncated `ExpectedDatabaseSha256` at `"Sha"`, so the parameter's absence was
  invisible to the test whose job was to catch it. A long name abutting `=` was a second
  trap in the same expression.
* `\(if\s*\(` matched the `(` inside `$(if (`, flagging valid PS 5.1 subexpressions. The
  distinction is the `$`: `$( )` evaluates a statement list, so `if` is legal inside it.

Both are fixed, and both are documented at the assertion so the next reader does not
re-introduce them.

---

## 5. Preservation

| item | state |
|---|---|
| `E:\CAI-URC-Final-01\urc.sqlite3` | read only, copied, never written |
| SHA256 `355893F6…988C9C` | mandatory parameter; verified before and after |
| original artifact | ACLs unchanged; no restricted role holds a right on it |
| original HMAC key | ACLs unchanged; no worker access |
| migration / recreation / overwrite / activation | none |

The deployment database is a **copy**. `test_no_phase_script_acl_edits_the_owner_database_or_clone`
fails the build if any `icacls` or `Grant-RoleAccess` line targets `$PreparedDatabase` or
`$RepoRoot` in any phase script, and the falsifying control re-adds exactly that line.

---

## 6. Verification

| gate | result |
|---|---|
| affected suites (10) | **312 passed, 7 skipped** |
| cross-phase suite | **84** (was 52) |
| full `tests/backend/c3` on clean HEAD | **731 passed, 13 skipped, 0 failed** |
| `verify_term1_integrated.py` | **10/10 areas** |
| PowerShell parse (7 scripts) | all OK |
| assignment-before-use (7 scripts) | clean |
| falsifying controls — R4-R2 | **7/7 CAUGHT** |
| falsifying controls — R4-R2b | **10/10 CAUGHT** |

The 10 new controls are: the original F01 shape; protected resources created before layout
resolution; the `(RX)` denial; a role ACE re-added to the owner's database; the manifest
pointing back at live objects; the hash gate made optional; `python -c` restored;
`-WhatIfOnly` made checkout-dependent again; `-PreparedStageApplied` dropped; the database
hash dropped from the printed command.

### What is NOT claimed

* No PowerShell executed here. Parse and static analysis only. Every native statement is
  `OWNER_LOCAL_REQUIRED`.
* No kernel `AccessCheck` ran. The evaluator is supplemental and is labelled as such.
* The tree-sitter grammar **accepts** `(if …)`, so `parse_all.py` cannot detect that class;
  the assertion rests on documented PS 5.1 behaviour and says so in the test.
* Clinical use is not authorized. Merging remains on hold.

---

## 7. Next

The next target is **actual owner-local execution**, not further documentation. The
remaining native-only items are the ones no amount of static analysis can settle:

1. `phase-a-prepare.ps1` runs to `PREPARATION_VERDICT=PASS` on the owner's machine.
2. The generated copies carry no broad-group write allowance — confirmed by the verifier's
   `BROAD_GROUP=` lines, and independently by `icacls` if the owner wishes.
3. A real token-based `AccessCheck` confirms the `NO_ACCESS` rows, since the pure evaluator
   cannot.
4. `-WhatIfOnly` produces a runnable command, and that command then runs.
