# URC R4-R2B — Protected resource consumption closure

**Status:** `READY_FOR_CENTRAL_REVIEW`
**Predecessor:** `b86239e` / tree `c72da848` (verified by Central)
**Windows native acceptance:** `OWNER_LOCAL_REQUIRED` — **Clinical use:** `NOT_AUTHORIZED` — **Merge:** `HOLD`

---

## The shape of all four defects

They were not missing features. Each was a resource **described as protected while the
thing that consumed it was still the historical original**:

| # | described as | actually consumed |
|---|---|---|
| 1 | a protected source checkout | a tar archive with no `.git` |
| 2 | a protected runtime directory | the historical `BackendPython`/`OcrPython`/`WorkerPython` |
| 3 | an authoritative resource record | paths each phase reconstructed for itself |
| 4 | a pristine database | a database that authorized activation is supposed to change |

That is why none of them was visible from a layout check, an existence check, or a
permission check. The tests below are therefore **producer-consumer compatibility**: they
take what the producer writes and ask the consumer's own code what it does with it.

---

## 1. Protected source revision

### Why `git archive` could not work

`resolve_running_revision` (`d4r1_educational_activation.py`) and `_git_identity`
(`d4r1_deployment_keys_cli.py`) both resolve the running revision by executing `git`
**inside the source root**. An archive has no `.git`, so both fail — with
`revision_unavailable`, in a command the owner has already authorized, under the restricted
account where the error is hardest to read. An archive also cannot *prove* it is the
reviewed revision, which is the whole reason the copy exists.

### What replaces it

```
git clone --no-hardlinks --quiet --no-checkout file:///<RepoRoot> <ops>/code
git -C <ops>/code checkout --quiet --detach <Head>
```

* `--no-hardlinks` matters. A hard-linked clone shares object files with the owner's clone,
  so the DACL on the "protected" copy would not confine the bytes it appears to confine.
* `--detach` binds one commit. A branch checkout follows the branch and can land elsewhere.
* `--no-local` is deliberately **not** used: it re-packs the source and can write into it.

Identity is then verified with **the same three commands the consumers run** —
`rev-parse HEAD`, `rev-parse HEAD^{tree}`, `status --porcelain` — and the result is written
to `protected-source.json`, so later phases compare against a recorded value instead of
re-reading a working tree that may have been replaced.

Verified on this machine: a real clone reports the exact source HEAD and tree, an empty
`status --porcelain`, and still works after `chmod -R a-w` (which is what the role DACL
does). A directory with no `.git` makes `git rev-parse` fail — asserted as an executed
control, not assumed.

---

## 2. Actual runtime consumption

### Why copying a venv is not the operation

Three facts about Windows virtual environments decide this, and none of them is "did the
files arrive":

1. `Scripts\python.exe` is a **launcher**. It computes `sys.prefix` from its own location
   and finds its base through `pyvenv.cfg`.
2. `pyvenv.cfg` holds an **absolute** `home=`. A copy that keeps it executes the
   **historical** base interpreter — the copy exists, the layout check passes, and the
   process is not confined.
3. `Lib\site-packages` **is** relocatable: pure Python resolves by path, and compiled
   extensions are imported by package-relative name.

So the protected runtime is: the base runtime, plus the role's `site-packages`, plus a
**rewritten** `pyvenv.cfg` whose `home` is the protected base.

### The confinement check, and why `sys.prefix` is not it

`sys.prefix` is computed from the launcher's own location, so a copied launcher reports the
**copy's** path even when it is executing an entirely different installation. A check that
stops there passes on exactly the broken copy this item exists to catch.

`sys.base_prefix` is resolved from `pyvenv.cfg`'s `home`. It is the value that says whose
DLLs, stdlib and extension modules are actually loaded. **Both** are checked.

Because this decision is the security property of the item, it is a **pure function** over
the two values the destination interpreter reports, and it is tested exhaustively: the
refusal count varies with the inputs (`{0, 1, 2}`), a copy keeping the historical home is
refused, and a launcher pointing outside the destination is refused.

### The owner's two runtime shapes

| role | source | shape |
|---|---|---|
| backend | `E:\CardioAssist-Term1-Shell\.venv\Scripts\python.exe` | venv, 3.11.9 |
| OCR | `E:\CardioAssist-Term1-Prototype\.venv\Scripts\python.exe` | venv, 3.11.9 |
| worker | `E:\CAI-A2-Standalone-Runtime-4d8710b54e78\python.exe` | **standalone**, 3.12.9 |

A standalone distribution has no `pyvenv.cfg` and resolves everything relative to its own
location. Treating it as a venv would refuse a perfectly good runtime; treating a venv as
standalone would copy a launcher and no base. Both are handled, and the standalone branch
copies from the interpreter's **own reported `sys.prefix`** rather than `source.parent` —
on POSIX those differ by one directory level, and using the wrong one produced a tree that
silently ran the system interpreter (this was caught while building it).

Versions are pinned to the owner's discovery. Imports are verified *by importing*;
forbidden imports are verified *by failing to import*; pins are read from the
**destination** interpreter. Nothing is installed, upgraded or resolved.

### Honest boundary

The copy mechanics are exercised here on a **standalone** shape, which is faithfully
reproducible. The **venv** copy path is refused on POSIX with
`posix_base_is_the_system_root`, because a POSIX venv's `home` is `/usr/bin` — the whole
system. The refusal is itself tested. Native execution of the venv copy is
`OWNER_LOCAL_REQUIRED`.

---

## 3. Single authoritative operational resource record

Phase A's verdict now carries: protected source and its head/tree, the three protected
interpreters, the operational database, the preserved source, role temp dirs, launcher /
staging / authority paths, and the worker token. It is validated against
`PREPARATION_RESOURCE_KEYS` **and** every resource that must exist by the end of Phase A is
checked for existence — a recorded path that is absent reads as provisioned, which is worse
than a missing key.

**Phase B** validates that record, refuses a protected source that is not a checkout at the
reviewed revision, and switches its own `$RepoRoot` / `$BackendPython` to the protected
values. **Phase C** reads its launch values from the readiness record and checks its
parameters *against* the record rather than trusting them.

### Preserved source vs operational database

The pristine hash is correct **exactly once**: before the deployment's database has been
authorized for use. After authorized activation the operational database is supposed to
change — that is what activation is for — so a pristine requirement applied to it makes
every later decision refuse a correct database. The previous gate compared the database
against its own pre-activation hash, which can only hold while nothing has been activated.

| object | question |
|---|---|
| preserved source | must always equal the approved SHA256 `355893F6…988C9C` |
| operational copy | must exist, and must **not be** the preserved source |

Both phases refuse that identity (`database_is_the_preserved_source` /
`operational_database_is_the_preserved_source`), because resolving both to one file is
exactly how an operational write would land on the owner's artifact.

---

## 4. Verification

| gate | result |
|---|---|
| cross-phase suite | **108** (was 98) |
| full `tests/backend/c3` on clean HEAD | **754 passed, 13 skipped, 0 failed** |
| `verify_term1_integrated.py` | **10/10 areas** |
| PowerShell parse (8 scripts) | all OK |
| assignment-before-use | clean |
| falsifying controls | **27/27 CAUGHT** — 7 R4-R2, 10 R4-R2b, 10 R2B |

The 10 new controls: `git archive` restored; protected-source identity not verified; the
manifest re-pointed at the historical interpreters; the runtime builder removed; the
confinement check gutted to ignore `base_prefix`; Phase B re-pointed at `--readiness`;
Phase C re-pointed at a hard-coded venv; a resource key dropped from the verdict; the
pristine hash reapplied to the activated database; the preserved-source identity check
disabled.

The 12 `test_urc_operational_commands` failures seen mid-work are the CLI's own
`REFUSED=working_tree_not_clean` guard and all pass post-commit.

### What is not claimed

No PowerShell ran. No Windows venv copy was executed. No kernel `AccessCheck` ran. The
confinement decision is tested as a function; the copy is `OWNER_LOCAL_REQUIRED`.

---

## 5. Genuine remaining native-only prerequisites

1. `phase-a-prepare.ps1` reaching `PREPARATION_VERDICT=PASS` — including the three
   protected runtimes building and verifying.
2. The `git clone` of the owner's checkout succeeding and the copy reporting
   `PROTECTED_SOURCE_HAS_GIT=True` at the reviewed revision.
3. Phase B's decisions accepting the resource record, and the preserved-vs-operational
   database distinction holding after the first authorized activation.
4. A real token-based `AccessCheck` for the `NO_ACCESS` rows (unchanged from R4-R2b).
