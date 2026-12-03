# Term-1 A2 — native executable closure (N01–N06)

**Status: CANDIDATE for Central Engineering review. NOT operational.**
`HISTORICAL_ADMISSION=CLOSED` · `HISTORICAL_PROVENANCE=UNRESOLVED` ·
`MARKER_PROVENANCE=UNRESOLVED` · `HISTORICAL_PRODUCER_VERSIONS=UNPROVEN` ·
`HISTORICAL_REPRODUCIBILITY=UNPROVEN` · `LEGACY_EVIDENCE_ISSUANCE=CLOSED` ·
`A2=NOT_RUN` · `A3=B=NOT_AUTHORIZED` · `CLINICAL_USE_AUTHORIZED=False` ·
`SERVING_ELIGIBILITY=RESEARCH_ONLY`.

Base: `9dd5d3de334df7aeda9b182ab9592e43dd952d09` (tree
`b824a677aa34617974cf723f2e9712e91b2a55a5`), the published C01–C06 gate.
This is a **bounded corrective continuation**, not a redesign. The connected
mechanism, the authorization reservation, the evidence-domain separation and the
review-signature work are **retained unchanged in intent**. Owner direction is
preserved: `D-A2-2 = OWNER_APPROVED_ENGINEERING_DIRECTION`,
`EMPIRICAL_ROUTE = SELECTED`. No route-selection question is reopened. No key was
provisioned, no grant issued, no real evidence produced, and the owner's bundle was
never read, copied or deserialized.

---

## 1. What Central found, and what was actually wrong

Central's disposition: publication and the 7-path inventory were verified; the
design was retained; **native execution was not authorized** because independent
source review found deterministic integration defects. Those defects were real,
and the first thing this gate did was confirm them mechanically rather than by
re-reading the source.

| # | Defect | Confirmation |
|---|---|---|
| N01 | runner called `capture_token_identity` / `capture_worker_token` | `grep` count **0** definitions in `windows_stage_security`; the four real APIs have 1 each |
| N02 | `json.dumps` could not complete on the worker spec | raw `bytes` in `execution_authorization`; the public key was never encoded |
| N03 | the A2 `worker_entry` was never launched | `execute_protected_stage_session` copies and runs `WORKER_PROBE_SOURCE_PATH` |
| N04 | custody was hard-coded | `"custody": "NATIVE_HANDLE_PINNED"` as a literal |
| N05 | identity was asserted | commit/tree configured as forty zeros |
| N06 | no single executable procedure | the legs existed separately |

The **root cause** of the N01/N03 misses is now addressed structurally, not
narratively: the gate's tests assert **runtime attribute existence** over the whole
runner file and **field existence** on every accepted dataclass it reads, and drive
the real entry points.

---

## 2. N01 — the real token APIs, real lifecycle

The invented names are gone; the runner uses only the four accepted APIs, in the
accepted order, with the accepted credential-buffer discipline:

```
security.inspect_current_process_token()                 -> custodian
security.logon_worker_token_for_inspection(d, u, pw_buf) -> handle
security.inspect_token_handle(handle)                    -> worker
security.evaluate_custodian_and_worker_tokens(custodian, worker)
security.close_win32_handle(handle)                      -> every exit path
```

`staging._resolve_worker_python_executable(handle, explicit_worker_python=…)`
resolves the worker interpreter **from the worker's own token**, from the accepted
protected-staging module (not the security module — this was itself an error the
new tests caught: the function lives in `windows_protected_staging`).

Handle closure is in the `except` branch of resolution **and** in the orchestrator's
`finally`, so refusals do not leak handles.

**Second half of N01.** The invented-API defect had a field-level twin that only
appears on live Windows: the token report read `self.custodian.account_name`, but
`TokenIdentitySnapshot` carries `account_name_local_only`. Fixed, and pinned by
`test_the_runner_reads_only_real_fields_of_accepted_objects`.

---

## 3. N02 — complete, bounded, strict serialization

`serialize_spec` / `deserialize_spec`:

* **every** byte field is base64-encoded, including
  `trust_anchors.execution_authorization` (the public key the worker verifies with);
* the anchor set is **closed** — `{execution_authorization, scratch_root}` — and no
  producer HMAC key, evidence-issuance key or review private key is ever placed in
  the spec, so `json.dumps` completes and secrets do not cross;
* bounded by `SPEC_MAX_BYTES = 192 MiB` and, more importantly, by the **accepted**
  `MAX_FILE = 64 MiB` / `MAX_TOTAL = 128 MiB` over the accepted `INVENTORY`
  (manifest + marker + six siblings); anything else is
  `spec_inventory_unexpected`, sizes are `spec_too_large`;
* strict parsing: exact key set, schema version, base64 validity, byte types;
* the runner **self-checks** the round-trip on the live spec and refuses with
  `spec_roundtrip_failed` **before** anything crosses to the worker account;
* the **worker re-applies** the same inventory bound on its own side of the boundary.

---

## 4. N03 — the real A2 worker, inside the accepted protected staging

`build_a2_launcher` wraps the **accepted** launcher rather than replacing it:

1. the accepted probe runs **first and unchanged** — same source path, same
   arguments, same security checks, same default behaviour;
2. only if it reports success does the A2 `worker_entry` run, with the spec written
   beside the probe as a separate `a2_worker_spec.json`;
3. the A2 leg is launched through `_contained_runner`, which calls the **accepted**
   `run_process_with_logon` — the same restricted logon, the same
   suspended-then-Job-assigned protocol, the same `JOB_OBJECT_LIMIT_KILL_ON_CLOSE`
   containment, the same `_build_clean_worker_env` and a bounded
   `A2_TIMEOUT_SECONDS = 900`. It is deliberately **not** a bare `subprocess.run`:
   an uncontained child would execute outside the Job Object the accepted staging
   depends on. (An earlier revision of this gate made exactly that mistake, and
   `test_the_a2_leg_runs_under_the_accepted_job_object_containment` now pins it.)
4. the worker's own exit status is fail-closed: `0` executed, `3` refused, `4`
   error — the parent refuses on any non-zero status **and** re-reads the report
   strictly (`read_a2_report`), so a refusal cannot be read as a success.

Inside the restricted account the worker performs, in order: authorization
verification, runtime measurement, the single byte-only deserialization, the
scientific verification, the refusal controls and its own continuity measurement.

---

## 5. N04 — custody and continuity measured, not declared

* the runner consumes the **authenticated snapshot** returned by
  `capture_and_authenticate`, not an earlier hand-read fixture mapping;
* continuity requires every bound identity key, all six sibling digests, the
  **accepted sibling names** (not merely a count — a renamed sibling is refused),
  the marker present in the captured inventory **and** its digest matching the
  bound marker digest, and a custody class from the accepted measured set;
* custody flows from the capture boundary into the continuity result, the issued
  envelope and the operator result; **no literal custody class exists in the
  runner**. A simulated capture reports `SIMULATED_CAPTURE_BYTES` and
  `custody_native: False`; the end-to-end orchestration test asserts exactly that.

---

## 6. N05 — actual code and authorization identity

* `measure_checkout_identity` reads the real `git rev-parse HEAD` and
  `HEAD^{tree}`, **refuses a dirty worktree** (`worktree_not_clean`), and computes
  the worker source sha256. Forty zeros are gone.
* `measure_python_identity` runs the account's interpreter, takes its self-reported
  pins, and refuses unless they equal `PINNED_RUNTIME`
  (`python 3.12.9` + the five dependency pins). Off-pin is `runtime_not_pinned`;
  the runner measures **before** any execution.
* the durable reservation happens **before** execution through
  `ConsumptionState.reserve(...)`, and the resulting proof is bound into the brief;
  the worker refuses a brief whose proof is missing or does not match the grant it
  verified (`reservation_proof_missing` / `reservation_proof_mismatch`).

---

## 7. N06 — one executable fabricated verification

`run_fabricated_native_verification` is a single procedure covering W-1…W-4:
checkout + runtime measurement; two-account token verification and policy;
fabricated package construction and fabricated-only gate; authenticated capture;
test-only grant signing; durable reservation; complete spec serialization with
self-check; the accepted probe plus the contained A2 execution; strict report
reading; continuity; evidence issuance into the **fabricated** domain; and token
release. Its result carries the measured checkout, runtime, token report, custody,
science summary, continuity, `fabricated: True`, `evidence_issuable_as_genuine:
False`, `historical_gate: "CLOSED"` and the envelope's classification (including
`derived_from.custody`, so a wrong custody claim cannot hide behind a domain name).

---

## 8. §3 remaining trust-boundary corrections

* `AuthorityProvenance` is not caller-constructible. The previous revision gated it
  on a **public string** `CONSTRUCTION_TOKEN`; `dataclasses.replace(fabricated,
  authority_root=GENUINE)` then minted the genuine domain. It is now sealed by a
  **per-issuance module-private sentinel registered against the exact authority
  root it was minted for**, so `replace` (which copies seal and root together)
  refuses, and so does a forged seal.
* `genuine()` requires a digest in `_GENUINE_ROOTS`, which is `frozenset()`;
  `register_genuine_root` raises `genuine_issuance_authority_not_provisioned`.
  Genuine issuance stays closed; the fabricated and genuine roots stay independent.
* `test_only` is a derived property; there is no ratification flag to pass.
* `ReservationLock` no longer removes a lock on wall-clock age. Reclaim requires a
  **dead owner pid** (`_owner_is_dead()`), and the reclaim is reported.
* The **genuine classification branch was dead in two ways** and both were found by
  this gate's own tests: `NATIVE_ONLY_CONTROLS` was referenced but never defined
  (`NameError` on the genuine path only), and `genuine()` minted its seal against
  the fabricated root. Both are fixed. The branch is unreachable in production —
  which is exactly why it is now exercised with a throwaway registry entry: it
  classifies correctly, requires `windows_custody_verified`, and *still* refuses
  issuance with `genuine_issuance_authority_not_provisioned`.
* The duplicate-deserialization guard is not the whole battery: the worker still
  measures deserializations, loader invocations, pathname fallback and the full
  focus control set, and `issue_envelope` still refuses an incomplete control set.
* **Preserved limitation:** the full-system rollback limitation is unchanged. This
  gate does not claim rollback, does not claim genuine issuance, and does not claim
  native execution.

---

## 9. Verification actually performed

Focused executable tests only — **no** full experiments suite, **no** backend
admission suite, **no** broad mutation campaign.

```
tests/experiments/test_term1_a2_seam_connected.py
tests/experiments/test_term1_a2_native_runner_interface.py   (new, 27 tests)
tests/experiments/test_term1_a2_seam_single_path.py
tests/experiments/test_term1_a2_admission_candidate.py

194 passed   (python -W error)
```

The new lane is behavioural where it matters. Where Windows is unavailable the
OS-only operations are **explicit doubles** — token chain, handle resolution,
launcher containment, capture boundary — and the tests assert the arguments,
serialization, entry-point invocation and report handling that the real path would
use. They are **not** Windows execution, and are not reported as such.

Sixteen targeted mutations, one per defect, were each caught:

| mutation | caught by |
|---|---|
| N01a invented token API | 4 tests |
| N01b invented token field | 5 tests |
| N01c token verification skipped | 1 test |
| N01d token handles leaked | 1 test |
| N02a round-trip self-check removed | 1 test |
| N02b inventory bound removed | 1 test |
| N03a A2 runs after a failed probe | 1 test |
| N03b A2 uncontained | 1 test |
| N03c worker refusal ignored | 1 test |
| N04a custody hard-coded | 1 test |
| N04b sibling names unchecked | 1 test |
| N04c sibling digests unchecked | 1 test |
| N04d marker unchecked | 1 test |
| N05a forty-zero identity | 1 test |
| N05b runtime unmeasured | 1 test |
| N06 science skipped | 1 test |

Two survivors found during the campaign were **real gaps in the tests**, not in the
code, and were closed: the marker checks were unreachable through a real snapshot
(now exercised through an explicit snapshot double), and the inventory bound was
only reachable through a helper (now exercised on the run path).

---

## 10. What is still NOT done

* **No native Windows execution of W-1…W-4 has occurred.** Every native leg is
  unexecuted. The sandbox interpreter is 3.11.2, not the pinned 3.12.9, so this
  host is `OFF_PIN_TECHNICAL_ONLY` by construction.
* No A2 execution, no genuine authority provisioning, no genuine evidence, no
  historical admission, no merge, no A3/B activation, no retraining, no dataset,
  backend, database, C3 or Streamlit change.
* The operator command exists and is expected to fail closed on a non-Windows host
  with `windows_required` (exit 2).

**Prerequisites before a separately authorized real A2 run:** Central acceptance of
this tree; owner ratification of D1–D9; a genuine execution authority, issuance key
and review anchor provisioned off-artifact; a signed review from a non-owner;
`register_genuine_root` performed only by that provisioned step; a named custodian
and backup policy for `consumption_state.json`; and explicit owner authorization,
with exact pins, to read the original bundle.

---

# Addendum — B01–B04 corrective gate

**Status: CANDIDATE for Central Engineering review. NOT operational.**
Governance constants are unchanged and unchanged in meaning:
`HISTORICAL_ADMISSION=CLOSED`, `HISTORICAL_PROVENANCE=UNRESOLVED`,
`MARKER_PROVENANCE=UNRESOLVED`, `HISTORICAL_PRODUCER_VERSIONS=UNPROVEN`,
`HISTORICAL_REPRODUCIBILITY=UNPROVEN`, `LEGACY_EVIDENCE_ISSUANCE=CLOSED`,
`A2=NOT_RUN`, `A3=B=NOT_AUTHORIZED`, `CLINICAL_USE_AUTHORIZED=False`,
`SERVING_ELIGIBILITY=RESEARCH_ONLY`.

Central's finding was that the N01–N06 runner had a *procedure* but no *executable
path*: four deterministic interface blockers would have stopped any real run before
it produced a truthful result. B01–B04 remove those blockers inside the existing
connected mechanism. No new architecture, no competing candidate layer, no broad
mutation campaign, no repeated full regression.

## B01 — the fixture map is real

`execute_protected_stage_session` rejects `{}` with `invalid_fixture_map` before it
creates anything, so the previous call was a deterministic blocker. The A2 spec now
travels as a **staged fixture** (`{A2_SPEC_FILENAME: spec_bytes}`) through the
accepted write → seal → ACL → identity-pin lifecycle, and comes back through the
session's bounded `untrusted_report_validator` hook
(`caller_program_report["a2_report"]`).

`build_a2_launcher` **no longer writes the spec at all**. It resolves the staged file
through the accepted on-disk layout
(`<run_root>/trusted_stage_parent/<stage>/a2_worker_spec.json`), then requires that
it exists and is byte-identical to the serialized bytes, refusing with
`a2_spec_not_staged` / `a2_spec_bytes_mismatch`. The default probe path of the
accepted session is untouched — the caller-staged-program branch returns before it,
and `untrusted_report_validator` defaults to `None`.

## B02 — A2 containment is its own, measured, and retained

`build_a2_launcher` requires an explicit `runner` (`a2_launcher_runner_required`; no
silent fallback to `subprocess.run`), launches the A2 leg through the accepted
`run_process_with_logon` containment, and calls `_require_a2_containment`, which
refuses unless the A2 process itself reports: created suspended, job-bound,
**bound before resume**, kill-on-close configured, descendants terminated verified,
zero active job processes remaining, a report present, and exit code 0. It returns
the **A2** containment object; the probe's containment result is never substituted
(the interface test asserts A2's pid wins over the probe's).

**The exact reviewed candidate is what runs.** Under `python -I` neither the script
directory nor `PYTHONPATH` is importable, so the leg cannot be a `-c` program and
cannot be this checkout. The runner packs the reviewed **local import closure**
(71 modules + 4 frozen contract JSON files, ~2.2 MB total, source and contracts only
-- no data, no model, no key, no test file) and stages it with the spec. The child is
`<python> -I -P -B <stage>/candidate_source/a2_seam_native_runner.py --worker ...`;
the entry authenticates **every** staged module against the digest map in the spec
(`candidate_source_inventory_mismatch`, `candidate_source_sha256_mismatch`,
`candidate_source_sha256_absent`) before it puts the staged tree on `sys.path` and
imports it, and refuses any package root that is not inside the stage
(`candidate_source_outside_stage`). `-P` keeps the entry's own directory off the
path so nothing staged can shadow a stdlib or third-party module.

This was verified by actually running the staged tree in a foreign working directory
with `env={"PATH": ...}` and no repository importable: the real `worker_entry`
executes and reaches the **real** `a2_seam_worker` gates (it reports the worker's own
`worker_brief_malformed` for placeholder bundle bytes), a tampered module digest is
refused, and a declared digest for a different program is refused. That is the
mechanism behind the tests, not a source-string assertion.

## B03 — a trusted, execution-bound authorization lifecycle

The reservation proof was keyed over caller-known fields, so it proved nothing about
a *durable* reservation. It is now a keyed receipt: a custodian-only HMAC key lives in
the 0600 state file (never in the grant, the spec or the worker), and the receipt binds
`(authorization_id, high_water_seq, state_version, state_high_water, reserved[],
consumed[])` with a key id. A forged, moved, or cross-deployment receipt is refused
(`reservation_proof_mismatch`, `reservation_proof_wrong_authority`,
`reservation_not_durable`), and the worker re-verifies it with no authority key, so
it can check binding but never mint.

Lifecycle: `assert_live` (re-read from disk) immediately **before** execution →
execute → `complete(executed=...)` in `finally`. Completion **or permanent burn**:
`complete(executed=False)` spends the grant, and a spent grant can never be re-reserved
(`authorization_already_consumed`). `assert_not_revoked` runs again immediately before
issuance — deliberately *not* `assert_live`, because a legitimately committed grant
re-reads as consumed. Genuine authorities and historical execution stay disabled
(`register_genuine_root` is not called anywhere on this path).

Two real defects were found here and fixed: the state file was briefly published
zero-byte by `O_CREAT` (a rival process could read it as malformed — now the temp file
is created 0600, written, fsynced and atomically `os.replace`d, so no reader ever sees
a partial state), and the reservation lock is never released on wall-clock age while
its owner may be alive.

## B04 — cleanup and envelope are observations, and are verified

Fixed cleanup literals are gone. `measure_cleanup_from_session` records what the
accepted session and the A2 report actually observed — files written, processes left,
buffers released, database opened, worker exit code, run-root removal — and unknown
observations are `None`, never a default that reads as clean. `cleanup_verified`
fails on any unknown and requires a zero worker exit; the runner refuses with
`cleanup_unverified` naming the offending measurements.

An envelope is issued **only** after measured, verified cleanup, and then verified:
`envelope_verification` must be
`{"verified": true, "issuable_as_genuine": false,
"refused_for_genuine_use": "evidence_not_issuable_as_genuine"}`. That refusal code is
the *expected* classification of fabricated evidence, not a failure; any other
verification outcome is fatal (`envelope_unverified`, `envelope_classified_genuine`).
The sanitized result reports runtime, scientific, authorization, containment and
cleanup observations as measured.

## Focused results

| lane | result |
|---|---|
| `test_term1_a2_native_runner_interface.py` | **45 passed** |
| `test_term1_a2_seam_connected.py` | **64 passed** |
| accepted staging suite | **146 passed, 5 skipped** |
| four A2 lanes + accepted staging, `-W error` | **358 passed, 5 skipped** |

12/12 B01–B04 mutations were re-introduced and caught by the interface lane
(empty fixture map; launcher-written spec; staged source not inventoried; module
digest unchecked; no containment clause; probe result substituted; checkout run
instead of the stage; failure that does not burn; no pre-execution revocation; receipt
MAC unkeyed; no authority binding; unverified cleanup; unverified envelope).

## Operator command (unchanged form, new flag)

```
py -3.12 -m term1_ai_worker.a2_seam_native_runner ^
  --workspace D:\cai_ws --custodian DOMAIN\cust --worker-account DOMAIN\wk ^
  --python C:\Python3129\python.exe
```

Expected on success: one sanitized JSON document on stdout with `status`, the
`runtime`/`science`/`authorization`/`containment`/`cleanup` blocks and
`envelope_verification` as above, exit `0`. Fail-closed: `windows_required` → exit 2
(non-Windows host, nothing executed); `REFUSED` with a code → exit 3;
`worker_arguments_absent` → exit 3. Required access: an elevated custodian logon, the
worker account's password entered at the prompt (never echoed, buffer zeroed in
`finally`), and write access under `--workspace`. No producer key, no evidence key, no
genuine authority and no bundle read are required for the fabricated leg.

## Implementation blockers, stated as blockers

* **No native Windows execution of W-1…W-4 has occurred.** Every native leg is
  unexecuted. This host is 3.11.2, not the pinned 3.12.9, so it is
  `OFF_PIN_TECHNICAL_ONLY` by construction; pinned-runtime measurement is unverified
  here and no pinned-runtime test is claimed.
* The staged-source leg is proven on this host (POSIX, `-I -P`, foreign cwd). On
  Windows it additionally depends on the accepted `_build_worker_launcher`
  working-directory behaviour, which this sandbox cannot exercise. The failure mode is
  bounded and honest: `candidate_source_unimportable` or `candidate_source_outside_stage`
  is reported as a refusal, never as success.
* The four source-contract JSONs are staged by a closed `CANDIDATE_DATA_PATHS`
  allowlist. A future module that reads new data at import time will refuse
  (`candidate_source_data_absent`) rather than silently run incomplete.
* No A2 execution, no genuine authority provisioning, no genuine evidence, no
  historical admission reopening, no merge, no A3/B.

---

# Addendum II — T01–T03 native staging contract repair

**Status: CANDIDATE for Central Engineering review. NOT operational.**
Governance constants unchanged: `HISTORICAL_ADMISSION=CLOSED`,
`HISTORICAL_PROVENANCE=UNRESOLVED`, `MARKER_PROVENANCE=UNRESOLVED`,
`HISTORICAL_PRODUCER_VERSIONS=UNPROVEN`, `HISTORICAL_REPRODUCIBILITY=UNPROVEN`,
`LEGACY_EVIDENCE_ISSUANCE=CLOSED`, `A2=NOT_RUN`, `A3=B=NOT_AUTHORIZED`,
`CLINICAL_USE_AUTHORIZED=False`, `SERVING_ELIGIBILITY=RESEARCH_ONLY`.

B01–B04 are **retained unchanged in intent**. T01–T03 remove the three remaining
integration mismatches between what the runner produces and what the accepted staging
lifecycle actually accepts. No redesign, no parallel isolation layer, no weakening of
an accepted check.

## T01 — nested packaged source versus the accepted flat inventory

The accepted contract is flat: it writes `stage_dir / fname` and compares
`set(os.listdir(stage_dir))` against `set(fixture_files)` — before the seal, and again
after the worker runs. A nested source map can never satisfy that, and the flat check
must not be widened.

Resolved by a **bounded extension**, not by relaxing the default:

* the flat map stays exactly as before — the runner passes only the reproducibly-named
  spec (`{a2_worker_spec.json: bytes}`), and `invalid_fixture_map` still refuses `{}`;
* the packaged source goes into **one** flat, safely-named fixture directory
  (`worker_stage/`) and is staged by the same lifecycle one level down:
  custodian-only creation → exclusive write → read-back → pin → identity / single-link /
  size / DACL / worker-effective-access check → seal on an open handle → pinned
  read-only re-open under a continuous share lock;
* every entry is validated before a byte is written: relative only, no `..`, no
  absolute or drive/UNC prefix, no empty segment, no dotfile-leading segment (a segment
  may start with `_`, because packages need `__init__.py`), each segment bounded;
  `_contained_tree_path` proves the resolved path cannot escape the tree
  (`tree_path_escapes_stage`);
* the tree is bounded (`MAX_STAGED_TREE_FILES = 256`,
  `MAX_STAGED_TREE_BYTES = 32 MiB`) and refused up front if it exceeds either;
* the inventory expectation becomes `set(fixture_files) | {worker_stage}` **only** when
  a tree is staged, so the flat path's expectation is byte-for-byte what it was;
* after the worker, `_verify_nested_tree_after_worker` re-walks the tree: complete file
  AND directory inventory, no link or reparse point, per-file identity, link count,
  size, bytes and DACL. Every deviation is a refusal
  (`staged_tree_inventory_changed`, `staged_tree_reparse_after_worker`,
  `staged_tree_file_identity_or_link_changed`, `staged_tree_bytes_modified`).
  Cleanup remains the accepted `safe_remove_disposable_tree` on the whole `run_root`.

An empty `__init__.py` is accepted as a package marker; any other empty file is
refused, so an empty file cannot be used to pad the inventory.

## T02 — the actual worker report transport

Two defects, both real:

1. the A2 launcher wrote its report to a plain workspace path, and
2. the launcher's runner returned a private namespace, discarding the report bytes,
   while the accepted session consumes `WorkerExecutionResult` — including
   `raw_report_bytes` and `report_present`.

Now: the launcher derives the report location from the tree the session itself built —
`<run_root>/worker_io/a2_worker_report.json`, inside the accepted `worker_io` directory
and its DACL. `_contained_runner` **returns the accepted `WorkerExecutionResult`**,
populated from `run_process_with_logon` plus the accepted bounded reader
(`_read_untrusted_report_bytes_bounded`) over that protected path. It refuses to run at
all if `worker_io`/`worker_io/scratch` are absent (`protected_worker_io_absent`) or if
the report path is not inside `worker_io` (`report_not_in_protected_worker_io`) —
it never creates a directory of its own. Failures are explained from the captured
bytes (`_refusal_code_from_bytes`), so no path outside the protected tree is read.

The A2 process still supplies its **own** report and its **own** `containment_self`;
the custodian never synthesizes either. The session's `caller_staged_program` return now
also carries `worker_execution` (the accepted result's fields), `report_transport`
(source, name, presence, length, digest) and `staged_tree` — each reported only when it
was actually measured.

## T03 — reservation evidence qualification

The worker holds no authority key, so its receipt check **cannot** authenticate the
MAC. It is now labelled for what it is everywhere: a structural, state-bound consistency
check (`reservation_receipt_structural_only: true`,
`reservation_receipt_mac_authenticated_here: false`). The worker's `controls` no longer
contains any "authenticated" control — it could neither honestly pass nor meaningfully
fail one — and an assertion records that its keyless view reports
`receipt_authenticated is False`.

The custodian now does the cryptographic work, **before any process is launched**:

* `verify_reservation_proof(..., authority_key=<custodian key>)` → the MAC is
  authenticated (`reservation_not_authenticated` otherwise);
* `assert_live(...)` plus a membership check in `reserved()` →
  the reservation is durably live (`reservation_not_live` otherwise);
* `ConsumptionState.reservation_binding(...)` — **one shared builder**, used by both the
  native runner and the connected lane — commits to the exact validated reservation by
  `(authorization_id, high_water_seq, receipt_key_id, state_version, sha256(receipt mac),
  sha256(canonical receipt material))`.

That binding travels **inside the protected spec**. The worker re-derives every field
from the receipt it actually received and refuses any substitution, re-key or replay
(`reservation_binding_missing`, `reservation_binding_mismatch`). The connected lane
(`a2_seam_connected.py`) now performs the same authentication and live-reservation proof
before it spawns its worker, so the two production paths cannot drift.

Genuine execution and issuance remain closed; the receipt key never leaves the 0600
state file.

## Focused results

| lane | result |
|---|---|
| `test_term1_a2_native_runner_interface.py` | **56 passed** |
| `test_term1_a2_seam_connected.py` | **65 passed** |
| accepted staging suite | **146 passed, 5 skipped** (unchanged) |
| all five A2/staging lanes, `-W error` | **370 passed, 5 skipped** |

20/20 T01–T03 mutations were re-introduced and caught: source not staged nested; empty
`__init__.py` refused; post-worker file inventory skipped; post-worker directory
inventory skipped; tree bytes not re-verified; reparse point accepted; report written
outside `worker_io`; private namespace instead of `WorkerExecutionResult`; any report
path accepted; custodian MAC not authenticated (native **and** connected); live
reservation not proven (native **and** connected); binding not carried; binding MAC
commitment ignored; absent binding accepted; plus the B01–B04 set re-checked.

Two defects were found by these tests and fixed rather than papered over: an added
worker control that asserted MAC authentication (impossible for the worker, and it
blocked every valid run), and an empty `__init__.py` being refused by the staging layer
while the packer legitimately emits two.

## Fabricated Windows operator command

The pinned environment is unchanged; no new flag is introduced by T01–T03.

```
py -3.12 -m term1_ai_worker.a2_seam_native_runner ^
  --workspace D:\cai_ws --custodian DOMAIN\cust --worker-account DOMAIN\wk ^
  --python C:\Python3129\python.exe
```

What it does, in order: verifies both identities and the pinned interpreter; captures
the fabricated bundle under handle pinning; reserves the grant, then **authenticates the
receipt MAC and proves the reservation live**; stages the spec as a flat fixture and the
reviewed candidate as a nested tree; runs the accepted probe; runs the A2 leg through
`run_process_with_logon` writing only into `worker_io`; requires A2's own containment and
report; verifies continuity; measures cleanup; completes or burns the reservation; issues
and then verifies the fabricated envelope.

Expected on success: one sanitized JSON document on stdout, exit `0`, with `runtime`,
`science`, `authorization` (`receipt_authenticated: true`,
`committed_after_success: true`), `containment` (`enforced: true`, `a2` clauses) and
`envelope_verification == {"verified": true, "issuable_as_genuine": false,
"refused_for_genuine_use": "evidence_not_issuable_as_genuine"}`. Fail-closed: exit `2`
with `windows_required` on a non-Windows host (nothing executed); exit `3` with a bounded
`code` for any refusal (`protected_worker_io_absent`,
`report_not_in_protected_worker_io`, `reservation_not_authenticated`,
`reservation_not_live`, `staged_tree_*`, `a2_containment_*`, `cleanup_unverified`,
`envelope_unverified`). Required access: an elevated custodian logon, the worker
password at the prompt, and NTFS write access under `--workspace`. No producer key,
evidence key, genuine authority or bundle read is required for the fabricated leg.

## Windows-only observations versus implementation defects

Remaining **observations that only a Windows host can settle** (not defects known to
exist — no code path is missing for them):

* W-1…W-4 native legs are unexecuted; this host is 3.11.2, not the pinned 3.12.9, so it
  is `OFF_PIN_TECHNICAL_ONLY` and no pinned-runtime result is claimed.
* The real `run_process_with_logon` containment, the `worker_io` DACL, and the NTFS
  handle-bound SD/seal/AccessCheck behaviour of nested directories can only be exercised
  on Windows. Their POSIX-side logic (inventory, containment checks, refusals) is covered
  here; the Win32 calls themselves are not.
* The accepted `_build_worker_launcher` working-directory behaviour inside the nested
  tree is unverified on this host. Its failure mode is bounded and honest
  (`candidate_source_unimportable` / `candidate_source_outside_stage`), never success.

**No unresolved implementation defect is being reported as an unexecuted Windows test.**
The three that Central raised (T01 flat/nested inventory, T02 report transport and return
type, T03 receipt authentication and binding) are closed in code and covered by focused
tests that fail if the fix is removed.

No A2 execution, no genuine authority or evidence, no historical admission reopening, no
model/dataset/science change, no backend/database/C3/Streamlit change, no merge, no A3/B.

---

# Addendum III — minimal native staging execution fix (F01–F03)

Central's review of the T01–T03 publication identified three deterministic blockers that
would each stop the *first* native fabricated run in a different way. They are corrected
here, on the same implementation, with no redesign and no new candidate layer. The
T01–T03 closure, B01–B04, and every accepted A1.1-R2 behaviour are retained unchanged.

## F01 — the nested staging root was never created

`_stage_nested_tree` passed `tree_root = stage_dir / "worker_stage"` and then created only
its *descendants*. The accepted `create_fresh_protected_directory` uses `CreateDirectoryW`,
which does not create missing parents, and refuses to reuse a pre-existing directory — so
the first descendant creation failed with `create_protected_directory_failed` and the
nested path could never execute.

Correction: the root is created **first**, by that *same* accepted lifecycle call, then
pinned immediately with the established volume serial, and its DACL is proven
custodian-only (`allow_worker_read=False`) before any descendant exists — otherwise
`staged_tree_root_dacl_invalid`. The root handle stays pinned for the whole session, so
the object the stage was built on is the object the worker ran against. Each *descendant*
directory's identity is captured from the very handle its seal is applied on, so pre-seal
and post-seal identity are provably the same object
(`staged_tree_dir_identity_changed`). `root_file_id_tuple`, `root_volume_serial` and
`directory_identities` are recorded in the stage record, and every one of them is
re-checked after the worker runs. Nothing recursive was added: a missing parent remains a
refusal, and an existing root is refused rather than reused.

## F02 — the preliminary probe rejected the nested inventory

The A2 launcher runs the unchanged accepted probe first. That probe required
`set(os.listdir(stage_dir))` to equal exactly the flat fixture set, which a staged package
can never satisfy, so the A2 leg was unreachable.

Correction: the probe now computes its expectation through one function,
`expected_stage_inventory(expected_files, declared)`, which returns **exactly** the flat
keys when nothing is declared — the accepted default is byte-identical by construction.
A caller that stages a package declares the one safe top-level name
(`expected_extra_stage_dirs: ["worker_stage"]`), and the staging session writes that key
**only when a tree was actually staged**. The declaration is strictly validated
(`invalid_extra_stage_entries`): a single segment, no separator or traversal, no dotfile,
no duplicate, at most four names. It widens the *inventory* comparison only: the permitted
read verification still iterates the flat expected files, the comparison remains exact
equality, and no permitted read, control, or denial probe is skipped or substituted.

## F03 — post-worker verification passed an impossible volume

`_verify_nested_tree_after_worker` pinned every file with
`expected_volume_serial=None`; the accepted `open_pinned_readonly_handle` compares the
serial unconditionally, so it refused with `unsafe_pinned_handle_type_or_reparse` and every
valid NTFS file was rejected.

Correction: `vol_serial` is a required keyword argument, threaded from the independently
established workspace-volume serial through the **entire** nested lifecycle — the root
re-pin, every directory re-pin, every file pin. Same-volume enforcement is therefore
strict and never optional: a foreign or absent serial is still refused on the root, on a
directory, and on a file. The result records `volume_serial_verified`,
`directory_identities_verified` and the per-directory identities actually verified.

## Focused results

| lane | result |
|---|---|
| `test_term1_a2_native_runner_interface.py` | **65 passed** (was 56) |
| `test_term1_a2_seam_connected.py` | **65 passed** |
| `test_term1_a2_seam_single_path.py` | **60 passed** |
| `test_term1_a2_admission_candidate.py` | **43 passed** |
| accepted staging suite | **146 passed, 5 skipped** |
| all five A2/staging lanes, `-W error` | **379 passed, 5 skipped** |

Nine tests were added, each decisive for one blocker, and none of them can pass if its fix
is removed. The F01/F03 stage harness drives the **real** `_stage_nested_tree` through an
explicit NTFS boundary double that reproduces the accepted refusals — non-recursive
`CreateDirectoryW`, refuse-reuse, wrong-type/reparse/wrong-volume refusal, `link_count != 1`
refusal — and never creates a missing parent recursively or ignores an inventory or volume
mismatch.

Six mutations were re-introduced against the focused set and all six were caught:

| mutation | caught by |
|---|---|
| F01 root not created | 3 failed |
| F01 root not pinned / DACL unchecked | 2 failed |
| F03 `expected_volume_serial=None` | 2 failed |
| F03 directory identity check removed | 1 failed |
| F02 declared entry ignored | 2 failed |
| F02 entry validation weakened | 1 failed |

## Windows fabricated verification command (unchanged form)

Run from an elevated prompt in the repository root, with the **existing Python 3.12.9**
interpreter that owns the pinned dependency set:

```
py -3.12 -m term1_ai_worker.a2_seam_native_runner ^
  --workspace D:\cai_ws --custodian DOMAIN\cust --worker-account DOMAIN\wk ^
  --python C:\Python3129\python.exe
```

Preflight, in order:

1. `C:\Python3129\python.exe --version` reports exactly `Python 3.12.9`.
2. `--workspace D:\cai_ws` is on an **NTFS** volume, exists, and is outside the repository
   and outside `%USERPROFILE%`; `worker_io` and its `scratch` are writable by the custodian
   only, and absent or empty beforehand (a leftover stage is refused).
3. `DOMAIN\cust` and `DOMAIN\wk` are distinct, real accounts; the worker is a non-admin,
   non-SYSTEM standard user with logon rights and no dangerous privileges; their SIDs must
   differ from each other and from the reserved C2 service accounts.
4. The pinned runtime and dependency set are present in that interpreter; off-pin is
   reported as `OFF_PIN_TECHNICAL_ONLY`, never as a pass.
5. The worker password is typed at the prompt (never an argument, never an environment
   variable). No producer key, evidence key or genuine authority is required for the
   fabricated leg.

Exit `0` = fabricated run completed with the sanitized report; exit `2` =
`windows_required` (nothing executed); exit `3` = bounded refusal code. On a non-Windows
host the run is `OFF_PIN_TECHNICAL_ONLY`.

## Remaining deterministic implementation blockers

**None in code.** The three deterministic blockers Central identified are closed and each
is pinned by a test that fails if the fix is undone. What remains is execution evidence
that only a Windows host can produce — and that is an observation, not a known defect:

* **W-1…W-5** native legs remain unexecuted; this host is Python 3.11.2, so no
  pinned-runtime result is claimed.
* The real `run_process_with_logon` containment, the NTFS nested-directory seal and
  handle-bound `AccessCheck`, and `_build_worker_launcher`'s working directory inside the
  nested tree are exercised only on Windows. Their POSIX-side logic, refusals and volume
  propagation are covered here; the Win32 calls themselves are not.
* Every one of the above fails **closed** with a bounded refusal code, never with a
  substituted success.

Next engineering step is owner-local fabricated native execution (W-1…W-5) in the pinned
3.12.9 environment. No A2 execution, no genuine authority provisioning, no owner artifact
access, no historical admission reopening, no model/dataset/backend/database change, no
A3/B activation, no merge. Governance is unchanged:
`HISTORICAL_ADMISSION=CLOSED`, `HISTORICAL_PROVENANCE=UNRESOLVED`,
`MARKER_PROVENANCE=UNRESOLVED`, `HISTORICAL_PRODUCER_VERSIONS=UNPROVEN`,
`HISTORICAL_REPRODUCIBILITY=UNPROVEN`, `LEGACY_EVIDENCE_ISSUANCE=CLOSED`, `A2=NOT_RUN`,
`A3=B=NOT_AUTHORIZED`, `CLINICAL_USE_AUTHORIZED=False`,
`SERVING_ELIGIBILITY=RESEARCH_ONLY`.

---

# Addendum IV — minimal root DACL closure

Central's review of `6ce4141` found one remaining deterministic F01 defect, in the root
lifecycle only. F02 and F03 are retained exactly as published. Nothing else changed.

## The defect

`_stage_nested_tree` created the tree root custodian-only, pinned it, and verified
`allow_worker_read=False` — and then never sealed it. The accepted
`evaluate_stage_handle_dacl_policy` requires the worker to hold real `FILE_LIST_DIRECTORY`
and `FILE_TRAVERSE` on any directory checked with `allow_worker_read=True`, and
`_verify_nested_tree_after_worker` checks the root exactly that way. The root therefore
failed its own required post-worker policy, and the previous focused test wrongly asserted
that the root's *final* DACL stays custodian-only.

## The correction (one lifecycle, four steps)

1. **Create custodian-only** — unchanged: `create_fresh_protected_directory(tree_root,
   custodian_only_dir_sddl)`, pinned immediately on the established volume serial, and
   `allow_worker_read=False` proven on that handle.
2. **Retain identity and continuous handle protection** — the creation handle stays pinned
   in `pinned_handles` for the whole session, so the object the stage was built on is the
   object the worker ran against.
3. **Seal the root after population, on its handle** — the *same* accepted handle-bound
   transition the parent stage directory uses: open the root with `allow_write_dac=True`,
   `apply_sddl_to_handle(root_seal_handle, sealed_dir_sddl)`, and open the read-only pin
   *before* releasing the `WRITE_DAC` handle so the `FILE_SHARE_READ` lock is continuous
   across the transition.
4. **Verify the sealed root** — identity equal across the seal
   (`staged_tree_root_identity_changed`), the accepted policy with `allow_worker_read=True`
   (`staged_tree_root_dacl_invalid` on the policy's own code), and the worker's actual
   effective access (`staged_tree_root_access_check_failed`). Post-worker root identity and
   DACL verification are unchanged and still run.

The stage record now carries `root_created_custodian_only`,
`root_sealed_read_only_verified` and `root_worker_access_read_only_verified` next to
`root_file_id_tuple`, `root_volume_serial` and `directory_identities`.

No ACL or volume check was relaxed: the root is now checked against *both* policies, each
on a handle bound to the root object. No layer was added — the seal is the accepted
`apply_sddl_to_handle` on the accepted `open_pinned_readonly_handle(..., allow_write_dac=True)`.

## Focused evidence

The F01/F03 harness now uses the **accepted SDDL builders verbatim**
(`build_custodian_only_sddl`, `build_sealed_stage_directory_sddl`,
`build_sealed_stage_file_sddl`) with realistic SIDs, and its NTFS boundary double returns a
handle-bound descriptor built from whatever DACL the lifecycle last applied to that object.
The **real** `evaluate_stage_handle_dacl_policy` and
`evaluate_effective_worker_mask` decide every question; only the kernel `AccessCheck` is
stood in for, evaluated against the descriptor's actual DACL. The two policies are proven
separately:

* creation descriptor → `allow_worker_read=False` **passes**; the same descriptor with
  `allow_worker_read=True` **fails** (`worker_missing_required_read_bits`);
* sealed descriptor → `allow_worker_read=True` **passes**, the worker's mask really carries
  `FILE_LIST_DIRECTORY | FILE_TRAVERSE`, `evaluate_effective_worker_mask` passes, and the
  same descriptor can never satisfy the creation policy.

A separate test pins the seal itself: a root whose identity changes *only after its own
seal* is refused at the seal (`staged_tree_root_identity_changed`, "while it was sealed"),
and a worker that cannot actually traverse the sealed root is refused with
`staged_tree_root_access_check_failed`.

| lane | result |
|---|---|
| `test_term1_a2_native_runner_interface.py` (`-W error`) | **66 passed** |
| accepted staging suite (`-W error`) | **146 passed, 5 skipped** |

Four mutations of this correction were re-introduced and all four were caught:

| mutation | caught by |
|---|---|
| root never sealed | 4 failed |
| root "sealed" with the custodian-only DACL | 4 failed |
| sealed-root worker AccessCheck dropped | 1 failed |
| root identity across the seal unchecked | 1 failed |

pyflakes: only the six pre-existing findings, none introduced here.

## Native verification command (unchanged)

```
py -3.12 -m term1_ai_worker.a2_seam_native_runner ^
  --workspace D:\cai_ws --custodian DOMAIN\cust --worker-account DOMAIN\wk ^
  --python C:\Python3129\python.exe
```

Preflight unchanged: `C:\Python3129\python.exe --version` = exactly `3.12.9`; NTFS
workspace outside the repository and `%USERPROFILE%`, with custodian-only `worker_io` and
`scratch`; distinct, real custodian/worker accounts (worker non-admin, non-SYSTEM, no
dangerous privileges, not a reserved C2 account); worker password at the prompt only. Exit
`0` = fabricated run completed; `2` = `windows_required`; `3` = bounded refusal code. On a
non-Windows host the run is `OFF_PIN_TECHNICAL_ONLY`.

## Remaining blockers

**No deterministic implementation blocker remains in code.** The root now completes the
full accepted lifecycle, and each step of it is pinned by a test that fails when removed.
What remains is Windows-only execution evidence, not a known defect: the native legs are
still unexecuted on this host (3.11.2), so no pinned-runtime result is claimed, and the real
`apply_sddl_to_handle`/`AccessCheck` behaviour on NTFS nested directories — including this
root seal — is only exercised natively. Every such path fails closed with a bounded code.

No A2 execution, no genuine artifact access, no authority provisioning, no historical
admission reopening, no model/dataset/backend/database change, no A3/B activation, no merge.
Governance unchanged: `HISTORICAL_ADMISSION=CLOSED`, `HISTORICAL_PROVENANCE=UNRESOLVED`,
`MARKER_PROVENANCE=UNRESOLVED`, `HISTORICAL_PRODUCER_VERSIONS=UNPROVEN`,
`HISTORICAL_REPRODUCIBILITY=UNPROVEN`, `LEGACY_EVIDENCE_ISSUANCE=CLOSED`, `A2=NOT_RUN`,
`A3=B=NOT_AUTHORIZED`, `CLINICAL_USE_AUTHORIZED=False`,
`SERVING_ELIGIBILITY=RESEARCH_ONLY`.

---

# Addendum V — native V5 observed filename contract failure

The owner-local native run qualified the restricted runtime
(`RESTRICTED_WORKER_RUNTIME=PASS`, `WORKER_TOKEN_POLICY=PASS`,
`WORKER_READ_EXECUTE=PASS`, `V4_RUNTIME_MANIFEST_MATCH=7163`,
`CHECKOUT_VERIFICATION=PASS`; Python 3.12.9, numpy 1.26.4, scipy 1.15.3,
scikit_learn 1.6.1, joblib 1.4.2, threadpoolctl 3.6.0, cryptography 50.0.2, standalone
runtime `E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe`) and then reached protected
nested source staging, where it stopped at:

```
a2_seam_native_runner.py:975  execute_protected_stage_session
windows_protected_staging.py:1226  _stage_nested_tree
windows_protected_staging.py:661   write_exclusive_protected_file
windows_stage_security.py:1799     ProtectedStagingError: unsafe_stage_filename
RUNNER_EXIT_CODE=1  FABRICATED_NATIVE_VERIFICATION=NOT_PASSED  REAL_A2=NOT_RUN
```

Evidence and workspace are preserved (`…\TERM1-A2-FABRICATED-V5-5efcb84091a9`,
`E:\CAI-A2-Fabricated-V5-5efcb84091a9`). Nothing was rebuilt, installed, re-ACLed or
re-accounted.

## Confirmed cause (source level, not inferred from the traceback)

`_validate_tree_relative_path` admitted a leading underscore, so `__init__.py` was a legal
packed-source segment, while the writer's basename gate required an alphanumeric lead
unless the basename was an accepted artifact name. The inventory contract and the
file-writing contract disagreed. **The traceback does not identify which entry was refused
first, and no such claim is made here.**

## Complete affected inventory

`pack_candidate_source` on the exact reviewed checkout yields **75 files in 11
directories**; 8 entries are refused by the accepted flat policy and **all 8 are
`__init__.py` package markers**:

| relative entry | flat policy | source-package policy |
|---|---|---|
| `ai/__init__.py` | refused | admitted |
| `backend/app/__init__.py` | refused | admitted |
| `backend/app/term1_c2/__init__.py` | refused | admitted |
| `research/audit/__init__.py` | refused | admitted |
| `research/experiments/__init__.py` | refused | admitted |
| `research/intake/__init__.py` | refused | admitted |
| `research/uci412/__init__.py` | refused | admitted |
| `term1_ai_worker/__init__.py` | refused | admitted |

Total: 75 entries, 2 277 377 bytes, 11 directories, sorted-relative-path digest
`f0f8a991cd5c3141ede282104417a4addca6d1db439b6113bff7663a477e2b17`; flat-policy
refusals **8**, source-package refusals **0**. Two entries are legitimately empty
(`backend/app/term1_c2/__init__.py`, `term1_ai_worker/__init__.py`). The accepted flat
fixtures (`synthetic_manifest.json`, `synthetic_notes.md`, `synthetic_payload.bin`), the
probe script, and both `worker_io` artifacts are unchanged and pass both policies.

## Minimal correction — one filename contract, two scoped contexts

* **One definition.** `STAGE_SOURCE_PACKAGE_SEGMENT_RE` in `windows_stage_security` is now
  the *same object* the nested inventory uses (`_TREE_SEGMENT_RE` in
  `windows_protected_staging`), so the rule that ACCEPTS an inventory entry and the rule
  that WRITES it cannot drift apart again.
* **One authority.** `is_accepted_stage_basename(name, source_package=False)` is the single
  filename gate. `source_package=False` is the accepted artifact policy, unchanged: a
  single component, an alphanumeric lead, 2..128 characters of `[A-Za-z0-9._-]`, no
  trailing dot or space, no Windows reserved device name.
  `source_package=True` additionally admits a leading underscore, bounded by the nested
  inventory's own 1..64 segment rule — nothing wider.
* **One writer, one extra caller.** `write_exclusive_source_package_file` and the accepted
  `write_exclusive_protected_file` are thin wrappers over the same
  `_write_exclusive_protected_file`; they differ only in the basename flag. Explicit
  creation ACL, exclusive `CREATE_NEW` with zero sharing, volume/reparse/link verification,
  `FlushFileBuffers`, handle-bound seal, and the post-write identity/size/link check are all
  inside the shared implementation, so the nested path cannot skip any of them. Only
  `_stage_nested_tree` calls the source-package wrapper; the accepted flat session still
  calls `write_exclusive_protected_file` and nothing else.
* **Check before staging.** `_require_nested_fixture_map` now runs the whole inventory
  through `stage_filename_refusals(..., source_package=True)` before a single directory is
  created. A refusal is `unsafe_source_package_filename` with sanitized diagnostics
  (`refused_relative_filenames`, relative-only, capped at 16, plus `refused_count`) — no
  absolute path, no drive letter, no account name.

No containment, reparse-point, volume, ACL, exclusive-creation, hardlink, identity or
byte-verification control was relaxed; the `unsafe_stage_filename` code and message for the
accepted flat path are byte-identical.

**Adjacent writer preconditions inspected:** file count 75 ≤ `MAX_STAGED_TREE_FILES` (256);
total 2 277 377 ≤ `MAX_STAGED_TREE_BYTES` (32 MiB); longest relative entry 62 ≤ 512;
longest basename 30 ≤ 64; no trailing dot/space, no reserved device name, no colon, no
backslash, no dotfile; all keys unique; every directory segment valid; empty content only
in `*/__init__.py`; the creation SDDL is the accepted custodian-only file DACL and the seal
SDDL the accepted sealed-file DACL, both valid for the accepted validators. **No further
deterministic mismatch was found** in the writer path for the actual packed inventory.

## Focused results

| lane | result |
|---|---|
| `test_term1_a2_native_runner_interface.py` (`-W error`) | **71 passed** (was 66) |
| accepted staging suite (`-W error`) | **146 passed, 5 skipped** |
| connected + single-path + admission + accepted staging (`-W error`) | **314 passed, 5 skipped** |

Five tests added, all against the **real** policy functions and the real packed inventory
(no double that accepts any basename):

1. every actual packed filename passes the writer policy (and the 8 markers that the flat
   policy refuses are exactly the `__init__.py` set);
2. `__init__.py` is admitted only through the nested source-package writer, and that writer
   differs from the accepted one in the gate alone;
3. empty package markers still work, unsafe components and Windows reserved names are
   refused in **both** contexts, and the 64-segment bound holds in both policies;
4. the accepted flat artifact policy is unchanged, and only the nested block uses the new
   writer;
5. a refused inventory names the exact relative filename, before any directory is created,
   with sanitized diagnostics.

Mutations (targeted, 6) all caught: source-package gate collapsed to the flat gate (4 failed);
nested tree reverted to the flat writer (1); pre-flight audit removed (2); reserved device
names admitted (2); inventory segment rule diverging again (3); source-package bound widened
to the old 127 (1). pyflakes: only the seven pre-existing findings.

## Addendum VI — V6: the closure the worker actually needs

### The failure, reproduced off-pin

The first V6 owner-local run reached the restricted A2 worker and was refused with
`a2_worker_failed` / `ERROR:ModuleNotFoundError`, leaving no diagnostic. Running the same
staged entry with `python -I -P -B` from a working directory outside the repository,
against the V5 packer, reproduced it exactly:

```
exit 4
{"code":"ModuleNotFoundError",
 "detail":"ModuleNotFoundError: No module named 'backend.app.term1_c2.worker_client'"}
```

So the cause was never a custody or Windows-capture defect: **the staged source closure was
incomplete**. The V5 packer walked a fixed, hand-maintained surface. Three of the worker's
real imports were invisible to it, each for a different reason:

* `term1_ai_worker/scientific_wire.py` and `lime_wire.py` import
  `backend.app.term1_c2.{proposed_response,worker,lime_evidence}` at module level;
* `term1_ai_worker/independent_checks.py` imports
  `backend.app.term1_c2.coalition_oracle`;
* `from pkg import name` was read as an alias, so a **submodule** imported that way was
  never enqueued (the defect Central named in the illustrative report — real, but not the
  one that produced this failure).

`backend/app/term1_c2/proposed_response.py` then imports `.worker_client`. That module
**is present and intact at this HEAD** (`backend/app/term1_c2/worker_client.py`, tracked,
`BINDING_FIELDS`/`RESPONSE_CAP`/`assert_response_binding` resolve in a plain in-repo
import) — it was simply never staged, because the V5 packer staged **no `backend` module at
all**. The missing name in the failure is therefore the *absence of the file from the stage*,
not a defect in the source tree: no backend source change is needed or made.

### What the walker now does

`pack_candidate_source` computes the closure instead of listing it:

* roots are the worker entry (`a2_seam_native_runner.py`), the worker itself
  (`a2_seam_worker.py`) and `term1_ai_worker/__init__.py`, plus the reviewed data contract;
* every `ast.walk` node counts, including imports inside functions and `if TYPE_CHECKING`
  blocks, because a deferred import fails exactly like a top-level one inside the stage;
* relative imports resolve against the containing package (`base = package[:len-package_level+1]`,
  with `__init__.py` treated as its own package), and climbing above the reviewed roots is
  refused as `candidate_source_bad_relative_import`;
* an alias is staged only when it names a real local module — a symbol such as
  `from .x import CONSTANT` is never enqueued, and an absent module is refused as
  `candidate_source_module_absent` instead of being skipped;
* ancestor `__init__.py` files are enqueued, so a staged package is always importable;
* bounds still apply: `8 MiB` and `128` files, checked before anything is written.

The walker is restricted to the trees the worker may legitimately reach. `backend` is
reached directly by the accepted wire validators, which is why those modules are included;
the two `research` packages are the accepted schema/contract carriers.

**The test tree is excluded by policy.** Its only reference is
`term1_ai_worker/synthetic_ipc_harness.py` importing `tests.experiments.diagnostic_fixtures`
for the custodian-side fixture builders (`_train_package`). Those run in the *custodian's*
process; shipping test code into a worker account would be wrong as well as pointless, and
the isolated run proves the worker never imports it. Should a worker path ever need one,
the refusal above surfaces it as `missing_module` rather than a mystery.

### Revised packaged inventory — 79 files, 2 509 144 bytes

`ai/` 23 · `backend/` 7 (`app/__init__` + `term1_c2/{__init__, coalition_oracle,
lime_evidence, proposed_response, worker, worker_client}`) · `research/` 27 (23 modules +
4 JSON/contract files) · `term1_ai_worker/` 22 · `tests/` **0** (excluded by policy).
Flat digest `cff8dc5156352c390960309abca3c29b761d1f6503bd2156bfa374d6620860c9` over
`path:sha256` lines in sorted order.

The V5 hand-maintained surface was 75 files; the closure adds the reachable backend
modules and the reachable `research` modules with their contract files, and drops the
three test-tree files the prototype packer briefly carried.

### Decisive isolated result (OFF_PIN_TECHNICAL_ONLY)

The real staged program — unmodified, byte-for-byte, no mock of the worker, the science,
the deserialization or the import system — was executed as:

```
python -I -P -B <stage>/candidate_source/a2_seam_native_runner.py     --worker --spec-file <stage>/a2_worker_spec.json --report-file <work>/report.json
```

with the working directory a temporary root **outside** the repository, no `PYTHONPATH`,
no `PYTHONHOME`, and `-P` keeping even the entry's own directory off `sys.path`.

```
exit 0
status OK
authorization.verified_inside_worker = true, reservation_binding_verified = true,
  reservation_receipt_structural_only = true (the keyless worker cannot MAC it, by design)
continuity: identity_matches = true, siblings_match = true, manifest_matches = true
controls: single_deserialization = true, single_loader_invocation = true, all other
  accepted controls true
science: all_coalitions_evaluated = 32, fixture_count = 4,
  verified_fixture_count = 2, abstained_fixture_count = 2, other_fixture_count = 0,
  repeatable = true, additivity_passed = true,
  max_abs_discrepancy = 1.11e-16, shap_sum_check_passed = true,
  score_calibration_passed = true, lime_status = CERTIFIED,
  calibrated_research_score = 0.618095484324217,
  serving_eligibility = RESEARCH_ONLY, clinical_use_authorized = false,
  approved_for_serving = false
refusal_controls: measured_in_worker = true, duplicate_refused = true
runtime: measured inside the worker — python 3.11.2, numpy 2.4.6, scipy 1.17.1,
  scikit-learn 1.6.1, joblib 1.6.0; pins_match = false,
  qualification = OFF_PIN_TECHNICAL_ONLY, technical_only = true
```

This is a **technical** result on a non-pinned host. It is not acceptance, not evidence
issuance, and not a statement about any real artifact: custody was simulated
(`SIMULATED_CAPTURE_BYTES`), the fixture is fabricated, and `pins_match=false` is reported
rather than hidden.

### Diagnostic control

Removing one required packaged submodule (`term1_ai_worker/independent_checks.py`) from
**both** the staged tree and the reviewed digest map — so every remaining file still
authenticates and inventory checks pass — yields:

```
exit 4
{"status":"ERROR","code":"missing_module",
 "module":"term1_ai_worker.independent_checks",
 "detail":"<path> cannot import name 'independent_checks' from 'term1_ai_worker' <path>"}
```

Never `OK`. The name is bounded to a dotted identifier (`[A-Za-z_][A-Za-z0-9_.]{0,119}`),
paths are scrubbed to `<path>`, and no artifact byte or traceback is exposed. The custodian
refusal path now preserves it: `_refusal_code_from_bytes` still returns
`ERROR:missing_module`, `_refusal_detail_from_bytes` returns
`module=term1_ai_worker.independent_checks; …`, and `NativeRunnerRefusal.diagnostics`
carries `worker_detail` to the operator instead of discarding it. The same classification
covers `ImportError: cannot import name 'X' from 'Y'` (a missing **submodule**), matched
anchored so an arbitrary message can never be mined for a name.

### Focused tests

`tests/experiments/test_term1_a2_native_runner_interface.py`: **75 passed** (`-W error`),
four of them new:

1. the packaged set is the worker's actual local import closure — re-walking every packed
   module finds nothing unpacked, every required shape is present, the test tree is empty,
   and the only test-tree references are the custodian-side fixture builders;
2. the isolated subprocess runs the real fabricated worker and reaches `status OK` with the
   science, continuity, single-deserialization and refusal controls measured;
3. removing a required packaged submodule is a bounded, named refusal — never success;
4. `ModuleNotFoundError.name` / `cannot import name` diagnostics are identifier-bounded and
   path-free, and arbitrary messages are never mined.

Accepted staging lane re-run: **146 passed, 5 skipped**. Single-path + connected lanes:
**125 passed**. pyflakes: the new code is clean; only the pre-existing findings remain.

### Remaining limitations

Unchanged and by design, all fail closed off Windows: real `run_process_with_logon`
containment, NTFS nested-directory and root DACL sealing with `AccessCheck`, the worker
launcher's nested-tree working directory, and the Windows-only runtime manifest. The
closure is a *static* superset bounded by `8 MiB`/`128` files; a future deferred import that
escapes every `ast` node the walker can see would still be caught only at run time — which
is exactly why the `missing_module` diagnostic, not the walker, is the backstop.

The `ModuleNotFoundError` that the owner's V6 run reported is resolved by this change: the
four reachable `backend/app/term1_c2` modules are now staged and authenticate. A fresh
owner-local run on the pinned runtime is the remaining step, and it is the owner's.


## Addendum VII — V7: the report that was never lost, and the exit code nobody wrote

### What the owner's V7 run actually hit

V7 got past the import closure and reached the custodian's post-execution continuity
verification:

```
{"status":"REFUSED","code":"capture_continuity_failed",
 "detail":"sibling_sha256s,sibling_names"}
RUNNER_EXIT_CODE=3
```

Both defects behind that refusal are deterministic producer/consumer schema mismatches,
and both were confirmed independently by Central from the published source.

### V7-F01 — the report crossed the boundary twice, and the consumer used the wrong copy

`windows_protected_staging` publishes two different things:

| field | what it is |
| --- | --- |
| `caller_program_report_raw` | the exact bytes the worker wrote into the protected `worker_io` directory |
| `caller_program_report` | `_bounded_diagnostics(validated_probe)` — an allowlisted DIGEST for operator logs |

The runner read `.get("a2_report")` out of the **diagnostic digest**. That sanitizer is
bounded and deliberately lossy for its original purpose: mapping keys must match
`[a-z0-9_]{1,48}` — so `model.joblib` and `preprocessing.json` cannot survive — floats are
dropped, and collections truncate at 32 entries. Six sibling filenames and every
scientific measurement were gone *before* continuity was evaluated. The capture was
never wrong; the consumer read a summary instead of the evidence.

The correction keeps the two roles strictly apart:

* the sanitizer is **unchanged** — not weakened, not widened, not repurposed. It stays
  lossy by design, and the producer now says so in
  `CALLER_PROGRAM_DIAGNOSTIC_ONLY = "diagnostic_publication_lossy"` and
  `CALLER_PROGRAM_REPORT_CONTRACT`;
* the session additionally publishes `caller_program_report_contract`, naming the
  authoritative field and carrying the **transport commitment** (length, sha256,
  `worker_pid`, `exit_code`) for the exact bytes;
* `read_worker_report_from_session` consumes the raw bytes, binds them to that
  commitment and to the launched process, and parses them with the real strict parser
  (`read_a2_report` → `_require_strict_report`). It refuses
  `a2_report_transport_absent`, `a2_report_transport_mismatch`,
  `a2_report_contract_mismatch` and `a2_report_process_binding_mismatch`; nothing it
  consumes comes from the diagnostic copy.

`verify_capture_continuity` was **not** weakened, and no missing worker digest is
reconstructed from the custodian snapshot.

### V7-F02 — the cleanup measurement searched two fields the success path never writes

`measure_cleanup_from_session` looked for the exit status in
`worker_report["runtime"]["exit_code_zero"]` and
`session["resource_and_cleanup"]["worker_exit_code_zero"]`. The successful native session
writes neither: the measured status lives at `session["worker_execution"]["exit_code"]`,
built from the accepted `run_process_with_logon` result, and is now also mirrored in
`worker_exit_status`. Correcting F01 alone would therefore have produced a deterministic
`cleanup_unverified` next.

The source is stated once (`SESSION_EXIT_STATUS_FIELDS`) and read by
`_measured_exit_code`, which requires an **actual integer** from the measured result:
`bool`, `float`, `str` and `None` are rejected, and two published mirrors that disagree
are a defect (`source = "conflict"`), not an observation. There is no synthetic PASS
default anywhere — `_cleanup_ok` no longer supplies one either.

The disposable/persistent distinction is now explicit, because conflating it is what made
a clean run look dirty:

* `files_written` — disposable files the run wrote into its own scratch/`worker_io`,
  supposed to be gone after cleanup; clean value `0` **after** the root was verified
  removed;
* `persistent_files_remaining` — files that survive cleanup; measured from the root being
  gone, never inferred from worker status.

`worker status == EXECUTED` still contributes nothing on its own.

### §4 — mandatory complete post-worker integration verification

The post-worker path is now **one production function**, `consume_worker_session`:
transport → control consistency → continuity → cleanup → revocation → record → signing →
independent verification → sanitized operator result. The native runner calls it; the
verification calls the same function. There is no second pipeline.

`_require_controls_consistent` is new and closes a real hole found while writing the
negative controls: `build_evidence_record` folds the worker's **self-declared** `controls`
mapping into the record, so a report claiming `discrepancy_within_tolerance: true` while
its `science` block held no finite in-tolerance float would have been issued as if the
measurement existed. The consumer now re-runs the worker's own `scientific_controls` over
the transported blocks and refuses any disagreement
(`a2_report_controls_inconsistent`); a measured float in tolerance is the only thing that
can satisfy that control.

The verification starts from a **real isolated fabricated worker execution** (`python -I
-P -B`, cwd outside the repository, staged closure, no mock of the worker, the science,
the deserialization or the imports) and then drives its actual report bytes through the
whole path. Only Windows-only OS observations are doubled (handle pinning custody, ACLs,
Job Object), and their schema is taken from `windows_protected_staging` itself —
`_v7_session_from_transport` builds the block from the producer's own field names and the
producer's own sanitizer, not from fields invented to satisfy the consumer.

```
transport bound: True                     sha256 8432503280e211bc…
continuity: verified, siblings 6, custody SIMULATED_CAPTURE_BYTES, custody_native False
siblings transported: calibration.json, evaluation_summary.json, model.joblib,
                      preprocessing.json, protocol.md, shap_background.json
exit source: worker_execution.exit_code   | cleanup verified: True
science: 4 fixtures (2 verified, 2 abstained), 32 coalitions,
         max_abs_discrepancy 1.1102230246251565e-16 (float), LIME CERTIFIED
envelope: verified True, issuable_as_genuine False,
          refused_for_genuine_use evidence_not_issuable_as_genuine
evidence class FABRICATED_TEST | historical gate CLOSED
```

Because this host is off-pin, **issuance itself must still refuse** with
`evidence_runtime_not_pinned`, and the test asserts exactly that. The full path is then
also exercised with the single thing the pinned Windows host would change — the measured
runtime block — and the test asserts that the science, the six sibling digests, the
identity and the controls are byte-identical to what the real worker computed.

### §5 — negative controls, all refused

| control | refusal |
| --- | --- |
| one sibling absent | `capture_continuity_failed` / `sibling_sha256s,sibling_names` |
| one sibling digest changed | `capture_continuity_failed` / `sibling_sha256s` |
| report bytes changed (and commitment unchanged) | `a2_report_transport_mismatch` / `report_bytes_len` |
| transport digest changed | `a2_report_transport_mismatch` / `report_bytes_sha256` |
| diagnostic copy offered as evidence | `a2_report_transport_absent` |
| session claims its diagnostic copy is not lossy | `a2_report_contract_mismatch` |
| transport committed to another pid | `a2_report_process_binding_mismatch` / `worker_pid` |
| report or self-report names another pid | `…/ report_pid`, `…/ reporting_process_id` |
| discrepancy missing / outside tolerance / int / NaN | `a2_report_controls_inconsistent`, then `…:discrepancy_within_tolerance` |
| exit code missing, nonzero, `True`, `"0"`, `0.0`, mirrored disagreement | `cleanup_unverified` / `worker_exit_code_zero` |
| cleanup block absent | `cleanup_unverified` |
| disposable root survived | `cleanup_unverified` / `files_written,persistent_files_remaining` |
| job process alive / handles open | `cleanup_unverified` / `processes_left`, `buffers_released` |
| relabelled fabricated envelope | `evidence_envelope_tampered` |
| flipped signature domain | `evidence_envelope_tampered` |
| honest fabricated envelope presented for genuine use | `evidence_not_issuable_as_genuine` |
| wrong issuance key | `evidence_issuance_key_invalid` |
| genuine provenance requested | `genuine_issuance_authority_not_provisioned` |

The diagnostic sanitizer is asserted to stay bounded and lossy: dotted keys dropped,
floats dropped, SIDs removed, long/non-allowlisted strings dropped, 32-entry truncation
intact — and the producer's declaration of its own lossiness is part of the test.

### Focused tests

`tests/experiments/test_term1_a2_native_runner_interface.py`: **85 passed** (`-W error`),
ten of them new for V7. Affected lanes re-run together: **356 passed, 5 skipped**. The
three session doubles that previously asserted the *broken* schema were corrected to the
shape the real producer writes; they had been encoding the defect.

### Remaining native-only limitations

Unchanged and by design, all fail closed off Windows: real `run_process_with_logon`
containment, NTFS nested-directory and root DACL sealing with `AccessCheck`, the worker
launcher's nested-tree working directory, the Windows-only runtime manifest, and the
handle-pinning capture custody class. The evidence path is verified end to end here, but
native custody (`NATIVE_HANDLE_PINNED`) and a pinned runtime can only be observed on the
owner's qualified host — which is also the only place the fabricated envelope could ever
be issued. `A2` remains `NOT_RUN`; nothing here provisions authority.


## Addendum VIII — V8 owner-local acceptance (sanitized)

Central accepted the fabricated native positive path on the V7 correction:

```
FABRICATED_NATIVE_POSITIVE_PATH=ACCEPTED
RESTRICTED_WORKER_RUNTIME=ACCEPTED
V8_NATIVE_EXECUTION=PASS
FABRICATED_EVIDENCE_VERIFICATION=PASS
RUNNER_EXIT_CODE=0
```

| Fact | Value |
| --- | --- |
| Reviewed checkout / tree | exact, unmodified |
| V4 runtime manifest | all 7163 files matched |
| Interpreter | Python 3.12.9; all five research pins matched |
| Custody | native handle-pinned |
| Siblings | six identities and digests matched |
| Report transport | protected bytes, commitment verified |
| Scientific controls | 15 passed |
| Deserialization | single, single loader invocation |
| Coalitions | all 32 evaluated |
| Fixtures | 4: 2 verified, 2 abstained |
| `max_abs_discrepancy` | 1.1102230246251565e-16 |
| LIME | CERTIFIED |
| Repeatability | verified |
| Job processes / pinned handles remaining | 0 / 0 |
| Disposable root | verified removed |
| Envelope | verified, refused for genuine use |
| Historical gate | CLOSED |

Owner evidence directory `C:\Users\wifi\AppData\Local\TERM1-A2-FABRICATED-V8-32ad97ab7058`
and the fabricated workspaces are preserved unmodified. The positive campaign was **not**
re-run for this record: the acceptance above is Central's, and re-running it would add no
information.

Two qualifications carried forward, unchanged:

* **kill-on-close** is not a separately measured field of the accepted
  `WorkerExecutionResult`; it is a conjunct of `job_bound` and is reported as *folded*,
  never as measured. A direct measurement is a required native negative control before
  genuine issuance.
* **`database_opened`** is a STRUCTURAL claim (`STRUCTURAL_NO_DATABASE_IMPORT`), not a
  measurement; the emitted cleanup block now labels measured and structural claims
  separately so the difference cannot be blurred.

The original-artifact preparation that follows is described in
`TERM1_A2_EMPIRICAL_CANDIDATE_READINESS_20261203.md`, which also carries the consolidated
D1–D10 decision packet. Nothing there is ratified.


## Next owner-local run

Reuse the already qualified V4 standalone runtime
(`E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe`) and a **fresh** fabricated
workspace:

```
"E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe" -m term1_ai_worker.a2_seam_native_runner ^
  --workspace E:\CAI-A2-Fabricated-V8-<nonce> --custodian DOMAIN\cust --worker-account DOMAIN\wk ^
  --python E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe
```

No environment rebuild, package installation, account change or ACL change is required.
Exit `0` = fabricated run completed; `2` = `windows_required`; `3` = bounded refusal.
V6/V7 refusals now carry an operator diagnostic: `capture_continuity_failed` names the
exact continuity clause(s), `a2_worker_failed` carries `worker_detail`, and a cleanup
refusal names the failed observation(s). Use a **fresh** fabricated workspace; the V5/V6/V7
evidence and workspaces stay untouched.

No genuine artifact access, no real A2 execution, no authority provisioning, no model or
dataset change, no backend/database change, no A3/B activation, no merge. Governance
unchanged: `HISTORICAL_ADMISSION=CLOSED`, `HISTORICAL_PROVENANCE=UNRESOLVED`,
`MARKER_PROVENANCE=UNRESOLVED`, `HISTORICAL_PRODUCER_VERSIONS=UNPROVEN`,
`HISTORICAL_REPRODUCIBILITY=UNPROVEN`, `LEGACY_EVIDENCE_ISSUANCE=CLOSED`, `A2=NOT_RUN`,
`A3=B=NOT_AUTHORIZED`, `CLINICAL_USE_AUTHORIZED=False`,
`SERVING_ELIGIBILITY=RESEARCH_ONLY`.
