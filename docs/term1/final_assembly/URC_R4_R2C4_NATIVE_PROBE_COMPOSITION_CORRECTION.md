# URC R4-R2C-4 — Final Native Probe Composition Correction

**Checkpoint** R4-R2C-4 · **Branch** `arena/4cda2423-cardioassist-ai`

| Pass | Entry | Code commit |
| --- | --- | --- |
| first — four composition defects | `eaec654` / tree `528907be` | `c175860` / tree `30b0ec57` |
| second — negative-control binding | `1692227b84419dc7fe3bd0cfd0630294c4746dc8` / tree `2914a18fd19a225254e2db25fcfb7d6943efe47f` | `c22052ad7e69720931c08ca007feb63deef38e76` / tree `0b21fcf7cf8a07ce8b6307643957a71e0217a8b5` |
| third — probe metadata | `264c6b05f11bf574a07400a9bce08ef3be809e1c` / tree `d86da55182f75f0ee977431bc0e0629d89583d52` | `832d42b0f509796f27be99e5e2a515336e405f30` / tree `3dbfb08472bdbe3368add1adbd1a44c33341e99d` |
| fourth — native group membership | `fc88abc73677a91da28455c86f6b56bb2e894738` / tree `f2b0b4529aaa05d491d0d00bd5d0fe013001d50b` | `a48bb22679f32d7e5c54d9183f3a3e37b8b8e92b` / tree `f119f72ced4b54c6a33bd988a3bb1abe9c0f66ac` |
| **fifth — custody descriptor transport (this revision)** | `ed76c346f35d4a4074d782dee28f3367c4a91405` / tree `ba5eec49577a67127e8ce1ecfb8562c1ec9d1f06` | `19b603344bbd4178214fd018821a8b797e6109f0` / tree `a6e371712a55d7ef441968c30c67beee8559642c` |

Each pass was forced by what the previous one could not do. The first corrected how the
probe *asks* its question. The second corrected *what it was pointed at*. The third
corrected *when it asks the operating system for the answer* — which the owner's native run
exposed by crashing on the negative control itself. The fourth is downstream of a probe that
now survives: with `CONTAINER_TRAVERSAL=PASS role=worker` established, Phase A could run far
enough to reach the identity section, and stopped there. The fifth is the first pass that is
not about the probe at all: membership resolved, Phase A reached the custody section, and the
descriptor itself turned out never to have been transported.

The probe passes are settled and are not reopened. `CONTAINER_TRAVERSAL=PASS role=worker` and
`TRAVERSAL_IS_NOT_AUTHORITY=ESTABLISHED` were reported by the owner and stand.

The container-policy reconciliation is accepted within its implementation scope. This
checkpoint does not reopen it. It corrects the composition of the one native control that
policy depends on: `probe_container_traversal.py`, invoked by Phase A.

That probe is the only evidence in the deployment that traverse rights are not authority.
It could not have produced that evidence. Each of the four defects below is silent on
POSIX, silent to a Python-level assertion, and — in the failure direction that matters — it
makes the probe **report success**. No architecture, no feature, no new capability.

---

## F01 — The negative control did not exist yet

**Defect.** Phase A passed `$Canonical.deployment_key_dir` to `--denied`. That directory is
constructed by **Phase B** (`phase-b-authorize.ps1:723`); Phase A never creates it. The
probe validates its arguments before impersonating, so a Phase A run stopped at
`resource_absent` — before a single assertion about the container.

A negative control is only a control if the resource is **there** and the denial happens
**now**. Pointing at a future artifact tests nothing, and would have looked like a refusal.

**Correction.** The denied target is `$ProbePayload`
(`$ProbeRoot\probe-payload.txt`), which Phase A creates at line 928 and ACLs at 953–955:
`READ_ONLY` for the worker, `NO_ACCESS` for every other role. It is disposable, it exists
before the probe runs, and its own DACL **is** the denial under test. No signing key and no
authority artifact is created early to manufacture a control.

Ordering is asserted, not assumed: definition at 928 precedes use at 1568. The same run now
also passes `--role worker`, since the probe requires it (F04).

---

## F02 — Directory handles were opened with the wrong semantics

**Defect.** `_create_file` called `CreateFileW(..., OPEN_EXISTING, 0, None)` for every
path, including directories. A directory **cannot** be opened without
`FILE_FLAG_BACKUP_SEMANTICS`; the call fails with `ERROR_ACCESS_DENIED` regardless of
permission.

The probe would then have "proved" that every role is denied mutation on every container
directory by measuring its own argument list. The failure mode is a **false pass**, which is
the worst kind here: `CONTAINER_WRITE` and `DESCENDANT_WRITE` are exactly the checks that
must be denied, so a manufactured denial satisfies them.

**Correction.** `FILE_FLAG_BACKUP_SEMANTICS = 0x02000000` is supplied when `path.is_dir()`,
and 0 otherwise. `FILE_FLAG_OPEN_REPARSE_POINT = 0x00200000` is named as well, so that
following a junction out of the container is visibly a different question from traversing
into it.

---

## F03 — Every failed open counted as proof of denial

**Defect.** The old check was `if not opened`. Under that rule a mistyped path
(`ERROR_FILE_NOT_FOUND`), a stale handle, an invalid argument, and a sharing violation all
became "denied". `ERROR_SHARING_VIOLATION` is the clearest inversion: it means the request
was **authorized** and then conflicted with another open handle.

**Correction.** Classification is explicit.

| Error | Meaning | Classification |
| --- | --- | --- |
| 5 `ERROR_ACCESS_DENIED` | security check refused | `DENIED` |
| 1314 `ERROR_PRIVILEGE_NOT_HELD` | privilege the request needs is absent | `DENIED` |
| 2 `ERROR_FILE_NOT_FOUND` | resource absent | `INCONCLUSIVE:resource_absent` |
| 3 `ERROR_PATH_NOT_FOUND` | path absent | `INCONCLUSIVE:path_absent` |
| 32 `ERROR_SHARING_VIOLATION` | authorized, then conflicted | `INCONCLUSIVE:sharing_violation_not_a_denial` |
| 87 `ERROR_INVALID_PARAMETER` | probe asked wrongly | `INCONCLUSIVE:invalid_argument` |
| 6 `ERROR_INVALID_HANDLE` | handle invalid | `INCONCLUSIVE:invalid_handle` |
| anything else | not understood | `UNEXPECTED(winerr=N)` |

`_create_file` and `_list_directory` return `(outcome, error)` strings rather than a
boolean. Any `INCONCLUSIVE` or `UNEXPECTED` outcome sets `CONTAINER_TRAVERSAL=INCONCLUSIVE`
and exits **2**: a question that could not be answered is not a pass.

**Strengthened in the same breath.** Mutation denial was verified only on the
**fully-denied** target. That leaves the authorized descendant — the resource the role can
actually reach — unexamined. `DESCENDANT_{WRITE,APPEND,DELETE,WRITE_DAC}` are now checked
on the read-only descendant. Traversal that reaches a file must not be readable as
authority over it; that is the whole proposition.

---

## F04 — The evidence did not say which role it was about

**Defect.** A run tested the worker's account and its verdict read
`CONTAINER_TRAVERSAL=PASS` — indistinguishable from a statement about all four roles. One
account's result, recorded as though it settled four, is how a single-role control becomes a
deployment-wide claim that nobody tested.

**Correction.** `--role` is **required**. The subject is printed before any observation
(`PROBE_SUBJECT_ROLE`, `PROBE_SCOPE=single_account`), every observation line carries
`role=<role>`, every verdict carries it, and the JSON record carries `role`, `scope` and
`isolation_acceptance_claimed: False`. The pass line reads:

```
NATIVE_ISOLATION_ACCEPTANCE=NOT_CLAIMED role=<role> scope=single_account
```

Phase A no longer records a bare `PASS`. It records
`PASS for the WORKER account only (single-account control)` and writes
`NATIVE_ISOLATION_ACCEPTANCE = NOT_CLAIMED (worker-only; each role needs its own run)`.
The refusal message now names `INCONCLUSIVE` so the owner is not sent looking for a
`FAILURE` line that does not exist.

---

## F05 — The negative control was a resource the worker is granted READ_ONLY

**Defect.** The first pass replaced the non-existent Phase B key directory with
`$ProbePayload` (`$ProbeRoot\probe-payload.txt`). That file lives *inside* `$ProbeRoot`, and
`$ProbeRoot` is granted `READ_ONLY` to the worker — deliberately, because
`probe_worker_access.py` is invoked with `--bundle $ProbeRoot` and must be able to read it.

`Grant-RoleAccess` passes `(OI)(CI)` on directories, so the worker's `RX` on `$ProbeRoot` is
inheritable and reaches the payload. The traversal probe was therefore told to require
`TARGET_READ` **denial** on the one file this phase exists to prove the worker **can** read.

Two probes were pointed at each other's resources. No correct deployment could satisfy both,
and the failure would have read as a permissions defect rather than a composition defect —
which is why it survived a review of the first pass.

**Correction.** The negative control is now a **separate object in a separate subtree**:

| | Resource | Written by Phase A | Worker's effective access |
| --- | --- | --- | --- |
| reachable | `$Canonical.runtime_copy_python["worker"]` | `PROTECTED_EXECUTABLE` (`RX`) on the interpreter file | read/execute |
| denied | `$NegativeControl` = `$OpsRoot\negative-control\denied-control.txt` | explicit `NO_ACCESS` on `$NegativeControlRoot` | denied |

`$NegativeControlRoot` is a new child of the private ops root, which Phase A already
restricted to owner / SYSTEM / Administrators with `/inheritance:r`. The phase does **not**
rely on that inheritance either: it writes an explicit `NO_ACCESS` ACE for **every**
restricted role, because the script's own `NO_ACCESS` branch states the rule — "we did not
grant it" is not "it is denied". Denying only the worker would have been a control shaped
around its caller.

`$ProbePayload` is **preserved unchanged**, including its `READ_ONLY` policy. The
worker-access probe still reads `$ProbeRoot` exactly as before.

**Why this is testable rather than merely re-asserted.** The controls no longer compare
substrings. They resolve the `--reachable` and `--denied` expressions the script actually
passes, read the worker's grants from the script and the paths from the deployment
contract's own `Layout`, and model effective access — deny wins, otherwise the nearest
granting ancestor-or-self — for the **same account** on both targets:

| Target | Model result | Probe requirement |
| --- | --- | --- |
| `--reachable` (`runtime_copy_python("worker")`) | `PROTECTED_EXECUTABLE` | `DESCENDANT_READ` must OPEN |
| `--denied`, new binding | `DENIED` | `TARGET_READ` must be denied |
| `--denied`, previous binding (`$ProbePayload`) | **`READ_ONLY`** | **cannot be satisfied** |

That third row is the defect, reproduced by the model rather than described in prose.

---

## F06 — The probe classified the resource under the identity it was testing

**The owner's evidence.** Seven of eight native observations succeeded: the restricted
worker logon, `DESCENDANT_READ` OPENED, and WRITE / APPEND / DELETE / WRITE_DAC and
container `FILE_LIST_DIRECTORY` all DENIED. That establishes the descendant access and
container-listing separation for the real worker account.

Then the probe stopped:

```
File "probe_container_traversal.py", line 178, in _create_file
    is_directory = path.is_dir()
PermissionError: [WinError 5] Access is denied
```

on `E:\CAI-URC-TraversalProbe-1692227-2481225ff669\owner-private.txt` — the negative
control. Probe exit 1. Database unchanged; checkout clean; no authorization or startup.

**Defect.** `_create_file` decided the `CreateFileW` flags by calling `path.is_dir()`.
Reading an object's attributes **is itself an access check**, so for a resource the account
may not touch, the metadata query raises `ERROR_ACCESS_DENIED` — the same code the probe
exists to observe. The query ran under the restricted token, on a deliberately inaccessible
object, *before* the operation under test. The probe was killed by the denial it was built
to classify, and the failure surfaced as a crash rather than a verdict.

It also silently narrowed the evidence: the crash happened on the first `TARGET_*` check, so
the run produced no verdict at all.

**Correction.** Types are resolved once, by the owner, before impersonation:

| Stage | Who | What happens |
| --- | --- | --- |
| `_resource_kinds` | owner, before logon | `exists()` + `is_dir()` for every container, reachable, denied and deny-listing resource |
| `main` | owner | prints `RESOURCE_KIND=<path>:<file\|directory>`; absent resource → `REFUSED=resource_absent` |
| `run` → `_checks` | restricted token | receives `kinds: dict[str, bool]` |
| `_create_file` | restricted token | `flags = FILE_FLAG_BACKUP_SEMANTICS if is_directory else 0` — **carried, never measured** |

The flag describes the **object**, and the object does not change between the owner's look
and the role's attempt, so the owner's answer is the truthful one as well as the permitted
one.

`_checks` resolves a missing type with a `RuntimeError`, not a fallback. Guessing "file"
would silently drop `FILE_FLAG_BACKUP_SEMANTICS` from every directory check; re-querying
would reinstate the crash; defaulting would let a composition defect look like a verdict.
Only `_resource_kinds` stats anything, and it runs before the restricted logon.

**What was deliberately not done.** `PermissionError` is not caught anywhere. The requested
native operation is still performed and its `winerror` still classified, so `DENIED`,
`INCONCLUSIVE:<why>` and `UNEXPECTED(winerr=N)` remain distinct. Swallowing the exception
would have produced a passing control that tested nothing — the failure mode this checkpoint
has been eliminating pass by pass.

**Testability seam, not a simulation.** The `CreateFileW` call is now `_native_open`, so a
control on this host can assert the exact flags the probe passes. Production still calls the
real kernel; nothing is stubbed outside a test.

---

## F07 — Group membership was read through a `$null` in StrictMode

**The owner's evidence — the probe is settled.** The corrected traversal probe completed:

```
CONTAINER_TRAVERSAL=PASS role=worker
TRAVERSAL_IS_NOT_AUTHORITY=ESTABLISHED
NATIVE_TRAVERSAL_RESUME=PASS
```

Scope: the worker account and disposable resources only. Three passes of probe correction
produced a probe that answers its question; this checkpoint does not reopen it.

**The new failure.** Phase A then ran on Windows PowerShell 5.1 and passed exact repository
identity, native parsing of all eight scripts, database integrity and SHA256, all three
runtime closures, Tesseract 5.4.0, elevation, and — importantly — resolution of all three
mandatory local accounts by fully qualified computer-name identity. It stopped at line 479:

```
PropertyNotFoundStrict: The property 'SID' cannot be found on this object.
```

```powershell
$members = Get-LocalGroupMember -Group $g.Name -ErrorAction SilentlyContinue
if ($members.SID.Value -contains $RoleSids[$role]) { $g.Name }
```

**Defect.** Under `Set-StrictMode -Version Latest`, `Get-LocalGroupMember` on a group with no
members outputs nothing, so `$members` is `$null` and `$null.SID` throws. Every stock Windows
install has empty groups, so the crash was not an edge case — it was the first empty group in
enumeration order.

Two further defects of the same shape sat behind it, unobserved because the run never got
past the first:

| Defect | Consequence |
| --- | --- |
| `-ErrorAction SilentlyContinue` | a denied or failed query returned nothing, which the code read as "not a member" — silently clearing a role that *is* privileged |
| `if ($memberOf -contains "Administrators")` | the display name is **localized**; on non-English Windows the blocker never fired |

The second is the dangerous one: the first is a crash a maintainer must fix, the second is a
silent false negative in a security check.

**Correction.** Membership is read once, per group, through `Get-GroupMemberSids`, which keeps
three outcomes distinct:

| Outcome | Value | Meaning |
| --- | --- | --- |
| empty group | `Ok = $true`, `Sids = @()` | a real answer: nobody is in it |
| members | `Ok = $true`, `Sids = @(...)` | every member's SID |
| query could not run | `Ok = $false` | **unknown**, never "nobody" |

`@(Get-LocalGroupMember … -ErrorAction Stop)` materializes the output, so an empty group is
an empty array and never `$null`. Each member is extracted explicitly with `$member.SID.Value`
under its own `try`, so singleton and multiple-member collections take the same path; a member
whose SID cannot be read collapses the whole answer to unknown, because a partial list that
happens to omit the role is exactly the false negative being removed.

`Administrators` is identified by the group's stable SID `S-1-5-32-544`, never its name.

**Fail-closed preserved.** An unreadable membership raises `group_membership_unreadable`; a
failed `Get-LocalGroup` raises `local_group_enumeration_failed`; an empty group list raises
`local_group_enumeration_empty`. All three stop the phase at `identity_membership`. None of
them clears a role.

**Also corrected: `provision-dashboard-account.ps1`.** Its `report` branch carried the same
one-liner under the same `Set-StrictMode`. The owner will run that script next, and the same
empty group would have stopped it identically. It now uses the same helper and the same SID
test, and reports `DASHBOARD_IDENTITY=UNKNOWN` rather than accepting an identity whose
membership it could not read. This is the same correction at a second call site, not a new
capability.

**Untouched.** No account is created, no password is set or changed, no ACL policy moves, and
the effective-token privilege and access checks downstream are byte-identical.

---

## F08 — The descriptor never survived the journey

**The owner's evidence.** Group membership is accepted on the real machine: the native parser
passes 8/8, all three mandatory identities resolve, and direct enumeration shows every role in
`Users` and none in `Administrators`. Phase A then stopped at custody classification with all
four resources unclassified and `PHASE_A_EXIT=2`. Preservation checks passed; Phase B and C
were not invoked.

Four resources failing identically is a composition problem, not four permission problems.
Three defects were stacked, and the middle one was a **false pass**.

### F01 — the producer sent the wrong object

Phase A sent the ACE *collection*; `classify_acl.py` read the *descriptor* that contains it.

```powershell
$acesJson = $sd.aces | ConvertTo-Json -Depth 4 -Compress          # a collection
$class = & $BackendPython classify_acl.py $acesJson $sd.owner
```
```python
descriptor = json.loads(argv[1])
descriptor.get("aces", [])                                        # expects a descriptor
```

The three collection shapes behaved three different ways, and only one of them was visibly
wrong. Reproduced against the entry revision:

| Producer sends | Consumer does | Result |
| --- | --- | --- |
| multiple ACEs | `list.get` → `AttributeError` | exit 1 — "classification failed" |
| exactly one ACE | parses as an object, `"aces"` absent → empty list | **exit 0, `PROTECTED`** |
| no ACEs | the same empty list | **exit 0, `PROTECTED`** |

`ConvertTo-Json` emits a bare object for a one-element array. So the commonest private
resource — owner, SYSTEM, Administrators, one ACE each — was reported private **without a
single ACE being examined**. The `AttributeError` was the lucky outcome; a singleton list is
the one that would have passed quietly.

### F02 — the transport could not carry it anyway

Raw JSON was passed as a native command-line argument. PowerShell 5.1 re-quotes arguments
handed to a native command, so embedded quotes and braces do not arrive intact. The descriptor
is now one JSON document on **stdin** and `classify_acl.py` accepts **no arguments at all** —
not "usually no arguments", but a refusal if any are supplied, so the fragile route cannot
creep back. Nothing is forced onto `$OutputEncoding` either: the document is SIDs, integers and
booleans, so it is ASCII by construction and both the 5.1 and 7.x defaults encode it
identically.

Refusals now print their causal code on **both** streams, and Phase A quotes it into the
blocker:

```
custody_classify_failed: DATABASE_ACL classification refused: null_dacl_grants_full_access
```

"Classification failed" was true and useless. The owner had four of them and no way to tell a
truncated descriptor from a null DACL from a broken pipe.

### F03 — the "mask" was a byte count

```python
ace_type, ace_flags, ace_mask = struct.unpack_from("<BBH", raw, offset)
```

`<BBH` reads `AceType`, `AceFlags`, `AceSize`. The access mask is a **32-bit** field at offset
4. Every mask this package ever reported was therefore an ACE byte length — `0x001F01FF`
arrived as `0x0024`. It is a plausible-looking number in the right field, which is why it
survived review.

Decoding now defers to the accepted reader, `ai.filesystem_security.parse_windows_acl_bytes`:
it reads the mask at offset 4, rejects malformed lengths, and refuses to promote an unsupported
ACE type into something benign. The module is loaded **by path** rather than through the `ai`
package, because `ai/__init__.py` imports the model stack and an ACL reader has no business
requiring numpy inside `-I`.

### Absent, null and empty DACLs are three different things

| State | `dacl_present` | `dacl_is_null` | Meaning | Verdict |
| --- | --- | --- | --- | --- |
| absent | `False` | — | no DACL: every caller allowed | **refused** |
| null | `True` | `True` | NULL DACL: every caller allowed | **refused** |
| empty | `True` | `False` | real DACL, no ACEs: denies everyone | `PROTECTED` |

A NULL DACL has no ACEs. Any rule of the form "no ACEs, so nothing to object to" calls it
private. Refusing it is the whole point of separating the states.

### The preflight

`custody_preflight.py` classifies the four resources read-only, on the owner's machine,
without running Phase A. It calls `describe_acl.describe` and
`classify_acl.classify_descriptor` — the same two functions the phase calls — so a preflight
verdict *is* the phase's verdict. It writes nothing: the only Win32 calls in its path are
`GetNamedSecurityInfoW` and `ConvertSidToStringSidW`.

**Also corrected: `phase-c-launch.ps1`.** Two call sites had the identical composition. Same
correction, same reason; the owner would have met it at launch.

**Untouched.** `ntfs_effective_access.py` (the classification policy), the traversal probe, the
historical strict-private verifier, `ai/filesystem_security.py`, `deployment_contract.py` and
every probe under `probes/` are byte-identical to the entry revision. No ACL was changed, no
account created, no key or model touched.

---

## Evidence

Two files changed, plus their controls. The probe's behaviour was executed, not inspected,
against stubbed `CreateFileW` / `FindFirstFileW`:

| Scenario | Result |
| --- | --- |
| Correct host | exit 0, full observation list, `NATIVE_ISOLATION_ACCEPTANCE=NOT_CLAIMED` |
| Every call returns `FILE_NOT_FOUND` | exit 2, `CONTAINER_TRAVERSAL=INCONCLUSIVE` |
| Descendant mutation allowed | exit 2, 4 `FAILURE=` lines |
| `ERROR_SHARING_VIOLATION` | exit 2, `INCONCLUSIVE` |
| `classify()` table, errors 5/1314/2/3/32/87/6/1/123 | `DENIED`/`DENIED`/5×`INCONCLUSIVE`/`UNEXPECTED`/`UNEXPECTED` |

`INCONCLUSIVE=` lines were counted against observations: 13 for 13. An earlier revision
printed and appended from the same helper, which duplicated every inconclusive record.

`test_urc_r4_r2c_native_preparation_controls.py` — **49 passed**. Seven controls are new or
rewritten for the first four defects, three for F05, and five for F06.

The F06 controls reproduce the owner's traceback rather than describing it: an
`_InaccessibleResource` whose `is_dir()` raises `PermissionError`, an assertion that the
corrected call touches **no** metadata and reaches `CreateFileW`, an assertion that the
carried type — not a stat — selects `FILE_FLAG_BACKUP_SEMANTICS`, an assertion that
`_resource_kinds` runs before `run(...)` in `main`, and an assertion that a resource whose
type was never validated raises instead of being guessed.

Against the entry revision `264c6b0` the same file gives **9 failed / 40 passed**: the five
F06 controls plus four whose stubs predate the `kinds` contract. Every failure is a contract
change this correction made deliberately; none is incidental.

The three F05 controls fail on the entry revision with the same value:

```
test_the_negative_control_is_a_separate_resource_from_the_probe_payload
test_the_negative_control_is_denied_and_sits_under_no_grant_to_the_worker
test_the_same_worker_can_read_the_reachable_target_and_not_the_control
  AssertionError: + READ_ONLY
```

`READ_ONLY` is the worker's access to the resource the probe was told to be denied. The
falsifier is the defect, not an incidental difference.

**Falsifier.** Against the entry revision `eaec654`'s probe and Phase A script, the same
file gives **9 failed / 34 passed**. Every one of the nine names a defect corrected here:

```
test_the_native_control_requires_mutation_to_be_DENIED
test_mutation_denial_is_checked_on_the_authorized_descendant_too
test_only_a_real_denial_counts_as_denial
test_an_inconclusive_result_is_not_a_pass
test_directory_handles_use_backup_semantics
test_the_evidence_names_the_role_it_tested
test_phase_a_tests_an_existing_disposable_negative_control
test_phase_a_does_not_claim_all_role_isolation_from_one_run
test_the_native_control_is_not_run_on_a_non_windows_host
```

The controls fail for the right reason: they fail on the old code and pass on the new one.

F07 adds `test_urc_r4_r2c4_group_membership_controls.py` — **8 passed** — covering an empty
group, a singleton, multiple members, administrator membership by SID, an unreadable member,
an unreadable query, and the ordering that decides membership before the ops root is created.
Against the entry revision `fc88abc` the same file gives **6 failed / 2 passed**: the two that
pass there are the tri-state model and the "the blocker is still fatal" regression guard,
neither of which is meant to falsify.

The failures name the defect rather than a missing token:

```
AssertionError: phase-a-prepare.ps1 still reads .SID off a collection that is $null for an empty group
AssertionError: phase-a-prepare.ps1 still silences a membership query
```

F08 adds `test_urc_r4_r2c4_custody_descriptor_transport.py` — **28 passed**. Most of them are
EXECUTED: `classify_acl.py` runs as a subprocess and the accepted MS-DTYP reader is driven with
real ACL byte buffers. Against the entry revision all 28 fail, and two of them are the defects
themselves rather than a changed interface:

```
AttributeError: module 'describe_acl' has no attribute '_load_accepted_reader'
AssertionError: Phase A still sends only the ACE collection
```

The pre-existing control `test_no_deployment_script_reads_a_variable_before_assigning_it`
caught a real regression in the first draft of this correction (`$OutputEncoding` read before
any assignment). Rather than weaken the control, the encoding handling was removed: the
descriptor is ASCII by construction, so forcing an encoding bought nothing.

**Directly affected suites only** — **331 passed, 8 skipped**. The skips are Windows-only
tests and are skipped at entry too. The suites: `test_urc_r4_r2c4_custody_descriptor_transport`,
`test_urc_r4_r2c4_group_membership_controls`, `test_urc_r4_procedure_composition`,
`test_urc_r4_windows_scripts`, `test_urc_owner_native_deployment_scripts`,
`test_urc_r4_r2_cross_phase_contract`, `test_urc_r4_r2c_native_preparation_controls`,
`test_urc_r4_restricted_worker`.

No full regression campaign was run.

---

## Preserved

`ai/filesystem_security.py`, `probes/check_ops_root_policy.py` and
`phase-a-prepare.ps1` are byte-identical to the second pass: the third pass moved only the
probe's internals. The negative-control binding from the second pass is intact —
`--denied $NegativeControl`, a resource the worker is explicitly denied — and the probe now
reaches it. The historical strict-private verifier, the original model, the original
HMAC key, the installed Git ACLs, the protected runtime arrangement and the operational
database separation are untouched. No Git ACE is granted; the only occurrence of
`Grant-RoleAccess` near Git in Phase A is the R2C-3 comment recording that it was removed.

No Windows-wide user right, group policy or historical ACL was modified. No mandatory
isolation control was disabled.

---

## Owner-native evidence received

Reported by the owner for the `eaec654` candidate. Recorded here as **received**; it was not
re-executed in this environment, and `WINDOWS_NATIVE_ACCEPTANCE` stays
`OWNER_LOCAL_REQUIRED`.

| Check | Result |
| --- | --- |
| Windows PowerShell Desktop 5.1.22621.4249 | 8/8 scripts parsed |
| Backend runtime relocation | PASS — Python 3.11.9 |
| OCR runtime relocation | PASS — Python 3.11.9 |
| Worker runtime relocation | PASS — Python 3.12.9 |
| Requested dependency imports | PASS |
| Destination prefix / base_prefix confinement | PASS |
| Preserved database unchanged | PASS |
| Both checkouts clean | PASS |
| Native isolation acceptance | **not established** |

That preflight is why no runtime-relocation work appears in this revision. The one thing it
could not reach is the traversal control, because that control halts at a contradiction
before it produces a verdict — which is the defect F05 corrects.

---

## The owner's Phase A command

Checkout the code revision `19b603344bbd4178214fd018821a8b797e6109f0` / tree
`a6e371712a55d7ef441968c30c67beee8559642c` — e.g.
`E:\CardioAssist-URC-R2C4-19b6033`. Elevated PowerShell. Phase A authorizes nothing.

The account identities are now **fully qualified** (`$env:COMPUTERNAME\...`). The dot-prefixed
form was the identity that failed to resolve; `.\name` is a shorthand the token APIs do not
consistently accept.

`-BundleRoot` is corrected here to the **actual previously authenticated original artifact**.
The previous handoff pointed at a directory under the work root that was never the owner's
artifact.

```
$C = "E:\CardioAssist-URC-R2C4-19b6033\delivery\term1-dashboard\windows\phase-a-prepare.ps1"

& $C `
    -RepoRoot                "E:\CardioAssist-URC-R2C4-19b6033" `
    -WorkRoot                "E:\CAI-URC-Final-01" `
    -PreparedDatabase        "E:\CAI-URC-Final-01\urc.sqlite3" `
    -ExpectedDatabaseSha256  "355893F60960092DDCAA50388597E7714CE56A822A972608C1F690E280988C9C" `
    -ApprovedCommit          "19b603344bbd4178214fd018821a8b797e6109f0" `
    -ApprovedTree            "a6e371712a55d7ef441968c30c67beee8559642c" `
    -BackendPython           "E:\CardioAssist-Term1-Shell\.venv\Scripts\python.exe" `
    -OcrPython               "E:\CardioAssist-Term1-Prototype\.venv\Scripts\python.exe" `
    -WorkerPython            "E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe" `
    -BundleRoot              "E:\CardioAssist_AI_GitHub_Starter\data\experiments\cai_real_cleveland_d047_20261027T070610Z_deffa577" `
    -Tesseract               "C:\Program Files\Tesseract-OCR\tesseract.exe" `
    -BackendAccount          "$env:COMPUTERNAME\cai-backend" `
    -OcrAccount              "$env:COMPUTERNAME\cai-ocr" `
    -WorkerAccount           "$env:COMPUTERNAME\cai-a1-stage-worker" `
    -HmacKeyDir              "$env:LOCALAPPDATA\CardioAssistAI" `
    -HmacKeyFile             "$env:LOCALAPPDATA\CardioAssistAI\local_bundle_hmac_v1.key" `
    -PreparedStageApplied
```

Validated by the repository's own checker, not by inspection:

```
$ python delivery/term1-dashboard/windows/deployment_contract.py `
    --check-command phase-a-prepare.ps1 `
    --supplied "RepoRoot,WorkRoot,PreparedDatabase,ExpectedDatabaseSha256,ApprovedCommit,ApprovedTree,BackendPython,OcrPython,WorkerPython,BundleRoot,Tesseract,BackendAccount,OcrAccount,WorkerAccount,HmacKeyDir,HmacKeyFile,PreparedStageApplied" `
    --ops-root "E:\CAI-URC-Final-01" --repo-root "E:\CardioAssist-URC-R2C4-19b6033"
COMMAND_CONTRACT=PASS supplied=17 mandatory=12
```

`-DashboardAccount` remains deliberately omitted: the role is not provisioned, and its
absence is recorded as deferred rather than failed (R2C-2 F03).

**What to look for in the probe output.** `PROBE_SUBJECT_ROLE=worker`, 13 observation lines
each ending `role=worker`, then `CONTAINER_TRAVERSAL=PASS role=worker` and
`NATIVE_ISOLATION_ACCEPTANCE=NOT_CLAIMED`.

Two lines carry the F05 evidence specifically: `DESCENDANT_READ=` must read `OPENED` on the
worker's interpreter, and the `TARGET_READ=` line must read `DENIED` on
`<ops root>\negative-control\denied-control.txt` — not on `...\staging\worker\probe\`. If
the denied target is still the probe payload, the wrong script is being run.

The F06 evidence comes *before* the password prompt: one `RESOURCE_KIND=` line per distinct
resource, each ending `:file` or `:directory`. Absence of those lines means the checked-out
probe predates this correction. A `REFUSED=resource_absent:` line is a refusal, never a
denial. Any line reading `INCONCLUSIVE:` is **not** a
denial and is **not** a pass — it means the control did not establish its claim, and the
phase will halt with `container_traversal_failed` rather than accept it.

---

## The read-only custody preflight

Run this first. It classifies the same four resources Phase A classifies, with the same code,
and changes nothing. Elevated PowerShell is not required; read-only on the four paths is.

```
$Checkout = "E:\CardioAssist-URC-R2C4-19b6033"
$Python   = "E:\CardioAssist-Term1-Shell\.venv\Scripts\python.exe"

& $Python -I "$Checkout\delivery\term1-dashboard\windows\custody_preflight.py" `
    --bundle-root "E:\CardioAssist_AI_GitHub_Starter\data\experiments\cai_real_cleveland_d047_20261027T070610Z_deffa577" `
    --work-root   "E:\CAI-URC-Final-01" `
    --database    "E:\CAI-URC-Final-01\urc.sqlite3"
```

Four `LABEL=` lines, then one summary line.

| Line | Meaning |
| --- | --- |
| `BUNDLE_ACL=PROTECTED …` | owner / SYSTEM / Administrators only — the expected answer |
| `BUNDLE_ACL=BROAD_READ …` | something broader may read it |
| `BUNDLE_ACL=BROAD_WRITE …` | something broader may write it |
| `BUNDLE_ACL=REFUSED reason=null_dacl_grants_full_access` | the DACL is NULL: **everyone** has full control |
| `BUNDLE_ACL=REFUSED reason=absent_dacl_grants_full_access` | no DACL at all: same meaning |
| `BUNDLE_ACL=REFUSED reason=malformed_dacl:…` | the bytes did not decode; nothing was concluded |
| `BUNDLE_ACL=UNREADABLE reason=get_security_info_failed:5` | the descriptor could not be read |
| `CUSTODY_PREFLIGHT=PASS` / `REFUSED` | every resource private / at least one not |

Every refusal carries a cause. `reason=` is the classifier's own code, which is also what Phase
A now quotes into its blocker — so a preflight and a phase run describe the same problem in the
same words.

`REFUSED reason=null_dacl_grants_full_access` on `WORK_ROOT_ACL` is a **decision for you**, not
a script defect: a NULL DACL on a work root means the deployment cannot claim custody of it, and
the preflight is telling you so before Phase A stops on it.

---

## Status

| Limit | Value |
| --- | --- |
| `WINDOWS_NATIVE_ACCEPTANCE` | `OWNER_LOCAL_REQUIRED` |
| `NATIVE_ISOLATION_ACCEPTANCE` | `NOT_CLAIMED` (worker-only control) |
| `NATIVE_NEGATIVE_CONTROL` | `INDEPENDENT` — separate subtree, explicit `NO_ACCESS` for every restricted role |
| `PROBE_RESOURCE_TYPE_SOURCE` | `OWNER_BEFORE_IMPERSONATION` (`_resource_kinds`) |
| `PROBE_METADATA_UNDER_RESTRICTED_TOKEN` | `NONE` |
| `GROUP_MEMBERSHIP_EMPTY_VS_UNKNOWN` | `DISTINCT` |
| `ADMINISTRATORS_IDENTITY` | `S-1-5-32-544` (never the localized name) |
| `ACCOUNT_PASSWORDS_MODIFIED` | `NO` |
| `WINDOWS_NATIVE_GROUP_MEMBERSHIP` | `PASS_OWNER_REPORTED` |
| `WINDOWS_NATIVE_CUSTODY_CLASSIFICATION` | `OWNER_LOCAL_REQUIRED` |
| `CUSTODY_DESCRIPTOR_TRANSPORT` | `STDIN` (no descriptor on any command line) |
| `ACE_ACCESS_MASK_WIDTH` | `32-bit` (accepted reader) |
| `WORKER_ACCESS_PROBE_RESOURCE` | `UNCHANGED` (`$ProbeRoot` / `$ProbePayload`) |
| `ORIGINAL_MODEL_MODIFIED` | `NO` |
| `ORIGINAL_KEY_REGENERATED` | `NO` |
| `OWNER_DATABASE_MODIFIED` | `NO` |
| `HISTORICAL_ACLS_MODIFIED` | `NO` |
| `CLINICAL_USE` | `NOT_AUTHORIZED` |
| `MERGE` | `HOLD` |

Publication is ordinary fast-forward from `1692227`. No force, no amend, no rebase of
published history. This checkpoint stops for Central review. The next step is native
execution on the owner's host, not further engineering.
