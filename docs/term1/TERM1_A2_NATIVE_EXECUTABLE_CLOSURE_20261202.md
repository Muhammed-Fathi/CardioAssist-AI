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
