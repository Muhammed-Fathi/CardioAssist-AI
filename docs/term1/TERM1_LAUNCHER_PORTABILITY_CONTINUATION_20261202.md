# Term 1 — Native Launcher Test Portability Closure (final correction + bounded continuation)

- **Reviewed and owner-verified source:** `47b87c284962b5efa8c9d758815424b1816d43b9`,
  tree `720f1436bf75b9b394335eac90c2e50c38805310`.
- **This correction:** one test file plus this note. Production code is **byte-identical**
  (proof in §4).
- **Gate statuses unchanged:** `A2=NOT_RUN`, `A3=NOT_AUTHORIZED`, `B=NOT_AUTHORIZED`,
  historical admission `CLOSED`, C4 not accepted, `WINDOWS_VERIFICATION=HOLD` for the new HEAD.

---

## 1. The defect

`tests/backend/term1_c2/test_verify_launcher.py::test_no_arguments_and_minimal_environment`
anchored the repository root as `Path('/repo')` and then asserted the literal substring
`'/repo' in captured['args'][3]`.

The launcher builds that argument as
`"... sys.path.insert(0," + repr(str(root)) + ") ..."`. On native Windows the root is
`C:\...\CardioAssist-AI`, which renders (via `repr`) as `'C:\\...\\CardioAssist-AI'` — the literal
`/repo` never appears — so the assertion failed on Windows only, while the launcher itself was
correct. The test, not the product, was platform-dependent.

## 2. The correction (test only)

The assertion is now **structural**, over the generated bootstrap parsed with `ast`:

* exactly one `sys.path.insert(...)` call exists;
* its first argument is the constant `0`;
* its second argument is the constant **equal to `str(root)`** — no substring, no prefix match, no
  separator assumption;
* `runpy.run_module` targets exactly `term1_ai_worker.verify_local_bundle`.

Everything the original test asserted is preserved and several requirements are now asserted
explicitly rather than implied:

| Requirement | Assertion |
|---|---|
| exact isolated interpreter | `args[0] == args['executable'] == str(root/'.venv-ai-worker'/…/python)` |
| Python isolated mode | `args[1:3] == ['-I', '-c']`, `len(args) == 4` |
| no caller-controlled arguments | unchanged `main() == 2` test |
| exact worker module | AST `runpy.run_module` constant |
| minimal allowlisted environment | exact dict equality (secret dropped) |
| exclusion of backend secrets | new test with database URL, OCR token, pepper, AWS, OpenAI and generic backend secrets all dropped; `PATH`/`SYSTEMROOT`/trusted root kept |
| correct anchored working directory | new test: `os.chdir` called with the anchored root |

Portable coverage: the new parametrised test exercises **both** representations that matter —
on Windows `C:\repo`, `C:/repo` and a UNC share; on POSIX `/repo`, `/srv/cardio/repo` and a path
with a space — asserting the parsed constant equals `str(root)` and survives an `ast.unparse`
round-trip. This is what makes the class of defect detectable when the suite runs on Linux.

Replacement evidence (Linux, executed): on the Windows-style bootstrap
`sys.path.insert(0,'C:\\Users\\wifi\\CardioAssist-AI')` the old-style `'/repo' in bootstrap`
check returns **False**, while the new parse yields the constant
`'C:\\Users\\wifi\\CardioAssist-AI'` equal to `str(root)` — **True**.

## 3. Focused observed results (Linux, this environment)

| Selection | Result |
|---|---|
| `tests/backend/term1_c2/test_verify_launcher.py` | **6 passed, 3 subtests passed** |
| `tests/backend/term1_c2` (whole package) | **185 passed, 33 subtests passed** |
| `scripts/verify_term1_integrated.py` | **10/10 areas PASS** |

No full backend, no full-tree repetition. `ruff check` on the changed file: clean.

## 4. Production-source equivalence proof

The correction's diff touches exactly two paths:

```
tests/backend/term1_c2/test_verify_launcher.py
docs/term1/TERM1_LAUNCHER_PORTABILITY_CONTINUATION_20261202.md   (this note)
```

Therefore `backend/app/term1_c2/verify_local_bundle.py`, every other production module, the
migrations, the models and every dataset are byte-identical to `47b87c2`. The integrated verifier's
`migration`, `parity`, `triggers`, `barrier`, `startup`, `routes`, `contracts` and `workflow` areas
re-pass on this tree, which is independent corroboration that nothing outside the test file moved.

## 5. Bounded native continuation (do **not** re-run the backend regression)

The owner already produced a 43-minute backend regression at `47b87c2`
(`1570 passed, 1 failed, 25 skipped, 30 subtests passed`, 2592.83 s). That evidence stays attributed
to `47b87c2` exactly as recorded — it is **not** re-run, not overwritten and not "aggregated" into a
fabricated green result. The single failure in it is the test this note replaces.

```powershell
cd <repo>
git fetch origin arena/4cda2423-cardioassist-ai
git checkout --detach origin/arena/4cda2423-cardioassist-ai
git rev-parse HEAD            # must equal the new ExpectedSha
git rev-parse 'HEAD^{tree}'   # must equal the new ExpectedTree
git status --porcelain -uno   # must be empty
# Scope gate: exactly the two documented paths changed since 47b87c2.
git diff --name-only 47b87c2 HEAD
```

1. **Identity and scope** — the three commands above; the diff must list only
   `tests/backend/term1_c2/test_verify_launcher.py` and this note.
2. **Retain the prior backend evidence** — copy (never move, never delete) the existing
   `TERM1UNIFIED-0f983ba11cb7` folder content, including its failed backend JUnit XML, into the
   archive; **do not** regenerate, edit or re-run it.
3. **Corrected launcher module** (JUnit XML, explicit exit-code gate):

   ```powershell
   <interpreter> -m pytest -q -ra --tb=short -p no:cacheprovider `
       --junitxml=<new-folder>\launcher.xml `
       tests/backend/term1_c2/test_verify_launcher.py
   ```

   Expected: **6 passed, 3 subtests passed, 0 failed**.
4. **Whole `term1_c2` package** (new coverage boundary for the changed file; it is 2 s, not 43 min):

   ```powershell
   <interpreter> -m pytest -q -ra --tb=short -p no:cacheprovider `
       --junitxml=<new-folder>\term1_c2.xml tests/backend/term1_c2
   ```

   Expected: **185 passed, 33 subtests passed**.
5. **Previously unexecuted integrated verification** (JSON + exit-code gate):

   ```powershell
   <interpreter> scripts/verify_term1_integrated.py --json <new-folder>\integrated.json
   ```

   Expected: **10/10 areas passed**.
6. **Record** the source-equivalence and test-replacement evidence in the new folder: the
   `git diff --name-only 47b87c2 HEAD` output, the new JUnit XML files, `integrated.json`, and a
   short note stating that the `47b87c2` backend result keeps its original attribution and that only
   `test_no_arguments_and_minimal_environment` was replaced.

The full launcher/backend run may be omitted only while `git diff 47b87c2 HEAD` stays inside the two
paths above. If any production file, dependency pin or test outside this file changes, the backend
selection must be re-run.

## 6. Residual observations (recorded, not acted on)

**Windows skips in the 43-minute run (25 total):**

| Count | Class |
|---|---|
| 12 | native Tesseract unavailable — **not claimed as executed in this run**; the previously accepted native OCR evidence stands as separate evidence |
| 8 | POSIX-only checks (not applicable on Windows by design) |
| 5 | standalone C3 invariants not applicable to the unified tree |

**SQLAlchemy metadata warning (residual compatibility qualification).** The
`assessment` ↔ `assessment_review` mutually dependent foreign keys produce
`SAWarning: Cannot correctly sort tables; there are unresolvable cycles between tables
"assessment, assessment_review"` from `compare_metadata` in `backend/app/storage/database.py`.
It is a **metadata-order warning only**: the migration, the trigger inventory and the schema parity
checks all pass. It is recorded here as a qualification and deliberately **left visible** — not
suppressed, filtered or ignored, and not acted on here: resolving it is a schema/metadata change
that is outside this assignment's scope and would require its own review.

## 7. Out of scope (unchanged)

No production code change, no new integration cycle, no full-tree repetition, no environment
change, no dataset or model change, no real artifact access, no A2 execution, no A3/B
authorization, no activation, no merge.
