# OPR-01 — Operational A2 Readiness Correction (F01–F07)

**Checkpoint** `OPR_01` · **date** 2026-12-02 · **branch** `arena/b7a7d9ec-cardioassist-ai`
**Start** `HEAD 01ff427ff9496a286dcc6235f8c4a13a6ced1b27` / tree `41ad64f8…` (clean)
**Accepted executable baseline preserved** `3f14152` (tree `9988487c…`), V13-R5 evidence
anchor. It is **not** relabelled: no V13-R5 number in this document is an OPR-01 result.

This checkpoint was authorized to change executable source. It does, and it adds three
focused regression modules. It provisions no authority, reads no original artifact,
runs no real A2, and issues no genuine evidence.

---

## 0. Verdict

| §14 key | value |
|---|---|
| `CHECKPOINT` | `OPR_01` |
| `V13_R5_ACTUAL_NATIVE_CAMPAIGN` | `ACCEPTED_15_OF_15` (preserved at `3f14152`, unchanged) |
| `F01` | `VERIFIED` — installation point built, negatives refused |
| `F02` | `VERIFIED` — schema + commitment + worker reconstruction reconciled |
| `F03` | `VERIFIED` — one canonical key encoding, 32 bytes recovered |
| `F04` | `VERIFIED` — genuine native entry identified and enforced |
| `F05` | `VERIFIED` — 11-phase chain proven by object identity |
| `F06` | `PREPARED` — nine-phase owner interface, gated |
| `F07_FOCUSED_REGRESSIONS` | `PASS` — 430 passed, 0 failed |
| `PORTABLE_PRESERVATION` | `PASS` (see §7 for the exact counters) |
| `ORIGINAL_OWNER_REPORT_PUBLICATION` | `PENDING_OWNER_TRANSFER` |
| `OPERATIONAL_CONTRACT_READINESS` | `ESTABLISHED` |
| `OPERATIONAL_AUTHORITY_PROVISIONING` | `NOT_AUTHORIZED` |
| `ORIGINAL_ARTIFACT_ACCESS` | `NOT_AUTHORIZED` |
| `REAL_A2` | `NOT_RUN` |
| `GENUINE_EVIDENCE_ISSUANCE` | `NOT_AUTHORIZED` |
| `A3` `B` `C3` `MERGE` | `HOLD` `HOLD` `HOLD` `HOLD` |

`VERIFIED` here means *the contract is correct and the refusals hold, proven on this
host*. It does **not** mean a native Windows observation exists; that is `N3` and it is
still `REQUIRES_NATIVE_WINDOWS`.

---

## 1. F01 — the operational boundary installation point

### The defect

`term1_ai_worker/empirical_candidate.py` declared `OPERATIONAL_BOUNDARY = None`, the
production gate read it, and **nothing in the tree ever assigned it**. The readiness
audit's proposed fix assigned that module global — which Central rejected, correctly: a
module attribute is a value any caller (or any `monkeypatch.setattr`) writes, so "the
boundary is installed" would have been a claim the process makes about itself.

### The correction

`empirical_authority.install_operational_boundary()` plus a private sealed ledger.
The rejected routes are not discouraged; they are **unexpressible**:

| rejected route | why it cannot be used now |
|---|---|
| direct dataclass authority | the installer's signature has **no** parameter that accepts an authority, a boundary, a mapping or a digest. It takes `root: Path`. |
| mapping of anchors | `root` is fed to the protected-file loader; there is no branch that reads anchors from an argument. |
| syntactically valid commitment | the loader requires the 64-hex value to be `sha256` of the canonical store **on disk**, re-derived at install time. |
| module-global assignment | `OPERATIONAL_BOUNDARY` **no longer exists**. `candidate.operational_boundary()` reads the ledger. |
| monkeypatch of a loader | the ledger is sealed to the live function objects at install; a swapped loader raises `operational_boundary_ledger_tampered` at the next read. |
| fabricated / test-only boundary | `install` refuses `test_only`, and refuses a target that disagrees with the store. |
| conflicting second install | same commitment → idempotent; different commitment → `operational_boundary_installation_conflict`. |
| failed install leaving a partial boundary | verification, target agreement, state-dir placement and digest re-derivation all run **before** the ledger is written. |

Windows-only and role separation are preserved: `verify_protected_storage` still refuses
off Windows, `owner != reviewer` is re-checked, and the three role keys must be distinct
material.

`tests/experiments/test_term1_a2_opr01_boundary_installation.py` — 15 tests. The
positive path runs the whole pipeline against faked native seams with TEST-ONLY keys
(labelled SIMULATION); the off-Windows refusal runs for real (ACTUAL EXECUTION).

---

## 2. F02 — the anchor-store schema contradiction

### The defect, exactly

`STORE_FIELDS` had **no** `commit` and **no** `tree`, while
`load_boundary_with_producer_key` called `_commit_of` / `_tree_of`, which read
`anchor_store.get("commit")` / `.get("tree")`. A store built to the declared schema could
therefore never reach the boundary constructor.

The contradiction was worse than the missing fields, and both halves are fixed:

1. the **commitment** digests the store, so adding `commit`/`tree` to the store alone
   would make every honest digest disagree with the worker's reconstruction;
2. `verify_anchor_commitment` rebuilt the body **without** `commit`/`tree`, so even a
   correct store's digest could not be reproduced at the worker.

### The correction, end to end

| link | before | after |
|---|---|---|
| store schema | 6 fixed + 3 key fields | `schema_version, domain, deployment_id, owner_id, reviewer_id, **commit, **tree**, artifact_identity`, 3 keys |
| commitment schema | same shape | carries `commit` and `tree` too |
| canonical serialization | unchanged | unchanged (one helper, both sides) |
| commitment digest | over the incomplete store | over the complete store |
| protected store loader | exact set of the old list | exact set of the new list **+ 40-hex `commit`/`tree` + closed 10-key identity** |
| boundary construction | read `.get("commit")` from a store that lacked it | reads a validated field |
| reviewed commit/tree binding | caller-supplied post-commitment | from the store, compared to the boundary at install |
| anchor manifest / transport | — | already carried `commit`/`tree`; now the digests agree |
| worker reconstruction | body missed `commit`/`tree` and looked for `artifact_identity` while the transport publishes `target_identity` | body is the store's **exact** field set; one accessor resolves the two names, and a disagreement between them is a refusal |
| issuance verification | inherited the mismatch | resolves through the same accessor |

Exact-field validation is **stricter**, not relaxed: `commit`/`tree` must be 40
lowercase hex, `artifact_identity` must be exactly the ten ratified keys with non-empty
string values, and `artifact_identity` is now taken from the single ratified
`empirical_authorization.IDENTITY_KEYS` rather than re-typed.

Schema versioning is explicit: both documents are `/v2`, and a `/v1` file is refused
with `superseded_schema` — never silently upgraded.

---

## 3. F03 — the public-key encoding contradiction

The loader required `HEX.fullmatch` (64 lowercase hex) and `public_keys()` then did
`base64.b64decode(...)`. That call **does not fail** on hex text: it silently returns 48
bytes of garbage for a 64-character hex string, so every downstream digest described a
key that never existed.

Now: one canonical representation (lowercase hex), validated at the loader **and** at
`public_keys()` (64 hex characters, `bytes.fromhex`, exact 32-byte result), so a value
that is not 32 bytes cannot leave the accessor. Bad encoding, wrong length and duplicate
role material are all refusals.

`test_f03_key_bytes_survive_store_serialisation_and_loader` proves the round trip with
TEST-ONLY keys: 32 bytes in → store text → loader → commitment → `public_keys()` → the
same 32 bytes, and `test_f02_a_consistent_store_reaches_the_boundary_constructor` carries
that identity through to a constructed boundary.

---

## 4. F04 — the correct genuine native entry

My previous plan named `run_empirical_verification` as the genuine route. **That was
wrong**, and Central's rejection was correct. Verified in source:

* `run_worker_leg` (175) calls `worker.run_worker(brief)` **in this process** — no
  restricted logon, no Job Object, no protected report transport;
* `run_empirical_verification` (206) completes with `state.complete(...)` directly
  instead of through `empirical_ledger.CompletionSite`, so there is no phase ledger and
  no mandatory-evidence-before-terminal-decision ordering.

The genuine entry is `run_native_empirical_verification` (851) with `a2_seam_native_runner`.
Three things were changed:

1. **One authorized entry.** `run_empirical_verification` now refuses an operational
   boundary by name (`empirical_in_process_leg_is_not_the_operational_route`) before any
   reservation, so a caller holding operational authority cannot reach the weaker
   completion path.
2. **The operational entry uses the installed boundary and no other.**
   `run_native_empirical_verification` requires `route.boundary is
   candidate.operational_boundary()`; a caller-built non-test `EmpiricalTrustBoundary`
   is refused with `empirical_native_boundary_not_installed`.
3. **The authorization seam no longer accepts a caller's operational boundary.**
   `authorize_empirical_execution` accepted any `EmpiricalTrustBoundary` that was not
   `test_only` (the 1355–1361 hole). A caller-supplied non-test boundary is now refused
   with `caller_supplied_operational_boundary`, and the boundary the ledger returns is
   identity-compared at the gate.

Custody is not inferred from strings, platform or flags: it travels from the
authenticated ticket (`_spec_custody`), and `_measured_custody` reads the session's
measurements.

---

## 5. F05 — route and evidence-chain connectivity

`test_term1_a2_opr01_chain_connectivity.py` drives the **real** orchestrator over a real
internally consistent fabricated route (`build_fabricated_route`, whose marker and six
siblings genuinely verify) with only the eight Windows-only native seams recorded. It
asserts the eleven phases are reached in the declared order and that each receives the
preceding phase's object:

* the leg is handed the spec and the manifest the spec phase built;
* continuity, the record and the declaration consume the report the leg **returned**,
  not a re-read of the route;
* the declaration consumes the exact report bytes, and the digest the result publishes
  is `sha256` of those bytes;
* one authorization request, one leg launch — no loop, no retry;
* when the leg cannot run, nothing downstream invents a result.

Segregated-material contract: a test-only route cannot produce an operational
declaration (`_declared_domain_and_origin` derives the domain from the boundary and
refuses both cross-domain contradictions), and the fabricated anchor commitment is a
derived value that is not the digest of any store.

Fabrication controls: a hand-built success dictionary issues nothing; the ledger's
decision is not a caller parameter; the fabricated commitment cannot satisfy
`verify_anchor_commitment`.

**No broader architectural gap was found in this scope** — the chain is connected; what
it lacks is operational authority, which is `NOT_AUTHORIZED`.

---

## 6. F06 — the owner operational interface

`term1_ai_worker/operational_interface.py` — one command, nine phases, one phase per
invocation:

```
readiness → authority → install → authorize → execute → review-prepare → review → issue → verify
```

| requirement | mechanism |
|---|---|
| distinct phases | `PHASES` is a closed tuple; each phase is a `phase_*` function with its own prerequisites |
| no secrets in argv | the accepted `password_on_command_line` check is reused **before parsing**, plus a named list of key/token options; exit 2, and the value is never echoed |
| no key generation | no `Ed25519PrivateKey`, no `generate`, no `urandom` in the module's compiled names; a missing key file is a refusal, never a reason to create one |
| no auto-authorization | `authorize` parses and records; it states `"executed": false` and starts nothing |
| no auto-execution | `execute` is a separate phase, requires `install` + `authorize`, and records **once** — a second invocation is `operational_interface_already_executed` |
| no retries | the interface owns no orchestrator; it calls the injected runner exactly once |
| no fabricated fallback | with no operational material every phase refuses; there is no test-material branch |
| no unsigned override | `issue` requires the `review` phase and a non-empty review document |
| no review bypass | the reviewer may not be the owner (checked before any key is read), and `review` signs only |
| fail closed on unknown input | unknown phase/flag → `argparse` usage error; extra key in a closed document → `operational_interface_input_not_extra…` refusal |
| owner edits no Python | every act is a subcommand; the state left behind is a session JSON this module wrote |

---

## 7. F07 — focused verification

### What was run

```text
pytest  tests/experiments/test_term1_a2_opr01_boundary_installation.py
        tests/experiments/test_term1_a2_opr01_chain_connectivity.py
        tests/experiments/test_term1_a2_opr01_owner_interface.py
        tests/experiments/test_term1_a2_empirical_storage_policy.py
        tests/experiments/test_term1_a2_empirical_candidate.py
        tests/experiments/test_term1_a2_empirical_issuance.py
        tests/experiments/test_term1_a2_empirical_implementation.py
        tests/experiments/test_term1_a2_native_runner_interface.py
        tests/experiments/test_term1_a2_empirical_native_integration.py
        tests/experiments/test_term1_a2_seam_connected.py
        tests/experiments/test_term1_a2_empirical_connected_execution.py
        tests/experiments/test_term1_a2_empirical_campaign.py
        tests/experiments/test_term1_a2_v13r1_connected_cli.py

RESULT   430 passed, 0 failed   (278.6 s)
```

New modules: **15** (F01) + **9** (F05) + **16** (F06) = **40** new tests. Existing
authority / boundary / native-runner / issuance / review / V13-R5-connected suites are
in the run above and unchanged in behaviour.

### Portable preservation — exact counters

```text
$ python -m term1_ai_worker.empirical_campaign          # portable mode, default

CONTROLS=15
PASSED=14
FAILED=0
NOT_CLAIMED=1
N3=REQUIRES_NATIVE_WINDOWS   (observed: not_claimed, why:
                              execution_mode_not_native,simulated_values_present)
EXIT_CODE=0
fully_passed=False           (correct: N3 is not claimable on this host)
```

This is the expected profile Central specified, unchanged by OPR-01.

### Static checks

`pyflakes` over the four touched modules reports **two** findings, both pre-existing at
`01ff427` (unused `ledger` / `ev` imports inside `empirical_runner.issue_genuine_evidence`,
lines 1836 and 2103 after the edit; 1796/2063 before). No new undefined name, no new
unused symbol.

**No unrelated full regression was run.** The four failures in
`tests/experiments/test_term1_a2_v13_corrective.py` (`test_f03_the_ordered_phases…`,
`test_f08_success_commits_exactly_once`, `…premature_executed_flag…`,
`…second_process_cannot_re_decide`) reproduce identically at `01ff427` with this
worktree stashed; they are pre-existing and outside F07's enumerated scope. They are
reported here rather than quietly fixed, because fixing them is a ledger change, not an
OPR-01 correction.

The owner's Windows fabricated campaign was **not** repeated.

---

## 8. What is still blocked, and by what

| item | blocked by |
|---|---|
| a real install (`F01` end to end) | the native access-policy check exists only on Windows; off Windows the loader refuses before reading a store |
| a real A2 run | no operational authority: `OPERATIONAL_AUTHORITY_PROVISIONING=NOT_AUTHORIZED` |
| genuine issuance | requires an installed boundary **and** a registered verified root; both need the above |
| the owner's publication report | `PENDING_OWNER_TRANSFER` — this checkpoint did not access the owner's filesystem |

The remaining owner acts are exactly four commands, in order, on the Windows host:
`readiness`, `authority`, `install`, `authorize`. None of them exists as a one-liner any
more, and none of them requires editing Python.

---

## 9. Honest statement of scope

* No operational, genuine or owner key was generated, read, copied or written. All key
  material in the new tests is TEST-ONLY and created inside the test that uses it.
* The original artifact was not accessed, and none of its bytes appear anywhere here.
* `REAL_A2=NOT_RUN`; `GENUINE_EVIDENCE_ISSUANCE=NOT_AUTHORIZED`.
* The V13-R5 acceptance remains the accepted record of its own execution at `3f14152`:
  report `A58A34FE…316F4AFC`, N1 state `E7549EE4…434554E`, N1 ledger `EC362905…51D9B3F7`.
  Nothing in this checkpoint re-derives, re-labels or reuses those values as an OPR-01
  result.
* A3, B, C3 and merge remain **HOLD**.
