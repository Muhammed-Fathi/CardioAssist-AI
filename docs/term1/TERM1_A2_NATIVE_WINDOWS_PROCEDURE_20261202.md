# Term-1 A2 — consolidated native Windows verification procedure (W-1…W-4)

**Status: PROCEDURE FOR REVIEW — NOT RUN, NOT AUTHORIZED.**
`A2=NOT_RUN` · `A3=B=NOT_AUTHORIZED` · `HISTORICAL_ADMISSION=CLOSED`.

Two parts, deliberately separated:

* **Part A — fabricated native verification.** Uses the synthetic fixtures and
  test-only signing authorities. This is what gets reviewed *before* any owner
  execution, and it is the only part that may run first.
* **Part B — actual owner-local empirical verification.** Blocked pending exact-tree
  review and a **separate** execution authorization. Nothing in Part A authorizes
  Part B.

Neither part accesses, modifies or deserializes the owner's original artifact, and
neither creates or replaces an owner signing key or touches the operational database.

---

## 0. What the sandbox could not establish

Every result in the session report was produced on Linux with Python 3.11.2. The
pinned runtime is Python 3.12.9, and native custody requires Windows. Therefore, as
implemented, an off-pin host **measures its runtime in the worker, marks the run
`OFF_PIN_TECHNICAL_ONLY`, and refuses to issue evidence**. That refusal is a
deliberate outcome, not a shortcut: it means no evidence can be produced except on
the exact native runtime.

## 1. Common prerequisites

| Item | Requirement |
|---|---|
| OS | Windows, NTFS, single volume, no reparse points on the trusted root |
| Python | **3.12.9** exactly; numpy 1.26.4, scipy 1.15.3, scikit-learn 1.6.1, joblib 1.4.2, threadpoolctl 3.6.0 |
| Accounts | custodian (owner) + unprivileged worker account; both already used by the accepted staging work |
| Code | checkout at the exact reviewed commit/tree; the runner must print `git rev-parse HEAD` and `HEAD^{tree}` and they must equal the grant's |
| Repo | outside any synchronized/backed-up folder for the state dir |
| Network | none required; no external API, no cloud inference |

## 2. W-1 — the connected lane on the pinned runtime

**Goal:** prove the mechanism on the exact interpreter, with `-W error`.

```powershell
py -3.12 -c "import sys,numpy,scipy,sklearn,joblib,threadpoolctl as t;print(sys.version.split()[0],numpy.__version__,scipy.__version__,sklearn.__version__,joblib.__version__,t.__version__)"
# expect: 3.12.9 1.26.4 1.15.3 1.6.1 1.4.2 3.6.0

git rev-parse HEAD ; git rev-parse "HEAD^{tree}"
py -3.12 -m pytest tests/experiments/test_term1_a2_seam_connected.py -q -W error
```

**Pass criteria:** exit code 0; the 5 issuance tests that skip off-pin **run and
pass**; `runtime.qualification == "PINS_MATCH"`; `technical_only == False`;
`evidence_class == "FABRICATED_TEST"`; `issuable_as_genuine == False`.

**Record:** exit code, pytest summary line, interpreter string, `HEAD`, tree, and the
worker's `runtime` block from the report.

## 3. W-2 — the same lane, unpatched

Repeat W-1 with no monkeypatching, no environment overrides and no `conftest`
changes. Any deviation invalidates the run: a mocked runtime is never native
evidence.

## 4. W-3 — native custody, two accounts

**Goal:** prove `custody == "NATIVE_HANDLE_PINNED"` from the actual capture boundary,
not from a declaration.

1. As custodian, place the fabricated bundle under the trusted root and apply the
   accepted private ACLs.
2. Run `a2_seam.capture_and_authenticate(..., native=True)` with a
   `PinnedArtifactIdentity` built from the reviewed records — **not** from the
   artifact. Confirm:
   * the accepted `WindowsBundleCapture` opens the bundle and pins handles;
   * `expected_manifest_sha256` and `expected_source_sha256` are the pinned 64-hex
     values (the empty-string path is a defect and must stay unreachable);
   * the returned snapshot reports `custody = NATIVE_HANDLE_PINNED`.
3. Negative controls, each of which must refuse:
   * a reparse point / symlink in the bundle;
   * a hard-linked bundle file;
   * a second volume or a non-NTFS path;
   * an ACL that lets the worker account modify the bytes;
   * a substituted marker, and an empty source pin (`pinned_identity_mismatch`).
4. Two-account continuity: the worker account cannot read the capture between
   capture and load; the worker exits non-zero if it tries.

## 5. W-4 — isolated worker leg on the connected loader

Run `a2_seam_connected.run_connected` with `native=True` so the worker is a real
child, and confirm from the measured report:

* `trace.deserializations == 1`, `trace.loader_invocations == 1`;
* `trace.unbound_descriptor_path_absent == True` (byte-only load);
* `authorization.verified_inside_worker == True` and the key id is the execution
  authority's, not the producer's;
* `runtime.measured_inside_worker == True`;
* identity + all six sibling digests equal to the parent's authenticated snapshot;
* `cleanup.worker_exit_code_zero == True`, `files_written == 0`,
  `processes_left == 0`, `database_opened == False`.

Then hand the worker leg to the accepted protected-staging components
(`execute_protected_stage_session` with the custodian/worker token snapshots and the
Job-Object containment) and confirm the same measurements inside that containment.
The connected path's process supervision is a `spawn` child today; the accepted
staging/Job-Object host is the intended production containment and its integration is
the remaining wiring step for W-4.

---

# Part B — actual owner-local empirical verification (BLOCKED)

Do not start. Required before it can begin, all of them:

1. Central review of this exact tree, including the four new modules.
2. Ratification of **D1–D9** as implemented (see the implementation package).
3. A genuine execution authorization signed by an independently configured
   authority — not a test key — bound to the exact commit/tree/deployment and the
   artifact's identity, source and six sibling digests, plus the marker digest.
4. A genuine review record from a reviewer that is not the owner.
5. Owner decision that the artifact's historical files may be read on that host.
6. A named custodian for the consumption state and an agreed backup policy, with the
   acknowledged limitation that a restorable local file cannot defeat a full-system
   rollback.
7. A stated revocation source and an agreed response if a key is compromised.

Only then may an owner-local run capture, authenticate and deserialize the original
bundle. A pass would be limited to the artifact, runtime and fixtures tested; it
would not prove historical producer versions, historical reproducibility, clinical
validity, A3 or B.
