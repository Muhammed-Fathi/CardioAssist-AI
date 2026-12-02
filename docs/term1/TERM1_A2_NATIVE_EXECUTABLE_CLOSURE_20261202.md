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
