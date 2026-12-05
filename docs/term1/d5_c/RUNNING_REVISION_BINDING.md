# D5-C §6 — running-revision binding, and its exact limitations

**Status: IMPLEMENTED. The limitations below are real and accepted for the bounded
local deliverable; they are not hidden.**

---

## 1. The gap D5-A-R1 left open

D5-A-R1 made `result_view` refuse unless the durable publication grant is
cross-bound to the activation row on grant id, grant digest, deployment, reviewed
commit, reviewed tree and epoch.

That proves: *the grant names this reviewed revision.*

It does **not** prove: *the code executing now is that revision.*

A deployment could carry an ACTIVE activation and a matching grant written for
revision A, then run revision B's code — and the old rows would still agree with
each other. Central named this case explicitly.

## 2. The correction

`backend/app/term1/running_revision.py` resolves the identity of the checkout the
application is running from and compares it to the activation's pins.

`result_view` now requires `REVISION_BOUND` **in addition to** `READ_GRANT_BOUND`.

Deliberately **not** re-implemented: the module calls the resolver the accepted
educational worker already uses —

```
term1_ai_worker.d4r1_educational_activation.resolve_running_revision
```

which reads `git rev-parse HEAD`, `git rev-parse HEAD^{tree}` and **refuses a dirty
working tree**. Reusing it keeps one set of rules rather than two that can drift.
A test asserts the reuse and fails if a private git call is introduced.

## 3. Status values

| status | meaning | servable |
| --- | --- | --- |
| `REVISION_BOUND` | checkout HEAD/tree equal the activation pins exactly | **yes** |
| `REVISION_MISMATCH` | either pin differs | no |
| `REVISION_UNAVAILABLE` | no activation, dirty tree, absent checkout, or git error | no |

Fail-closed everywhere. `resolve_running_identity()` returns `None` rather than
raising, because every caller is a read boundary that must refuse rather than
crash.

## 4. The environment input is not authority

`CARDIOASSIST_RUNNING_REPO_ROOT` selects **which checkout to inspect**. It cannot
supply an identity: a hostile value points at a directory that either does not
exist (`REVISION_UNAVAILABLE`) or resolves to a different commit
(`REVISION_MISMATCH`). Both refuse. A test asserts this.

This matters because Central's standing constraint is that no environment-only
override may grant authority. Here it can only ever remove it.

## 5. LIMITATIONS — read before relying on this

1. **It verifies a checkout, not a build.** `git rev-parse` reports what the
   `.git` directory says. Code could be modified after the checkout and before
   execution, and this check would not see it. To close that, the process's own
   bytes would need to be hashed and bound — a build-attestation problem.

2. **It requires a git checkout.** A packaged or containerized deployment without
   `.git` reports `REVISION_UNAVAILABLE` and therefore never serves a scientific
   result. That is safe (fail-closed) but means this mechanism is specific to the
   bounded owner-local educational delivery, which is what Central asked for.

3. **It depends on `git` being on `PATH`** in the application's environment. If it
   is not, the answer is `REVISION_UNAVAILABLE` — again fail-closed.

4. **It is not build attestation.** Central explicitly ruled out a signed-build
   infrastructure project, and none was introduced. The difference is stated
   plainly rather than blurred: this establishes *the checkout the process can
   see*, not *the provenance of the running binary*.

5. **Concurrency:** the check runs per read inside the caller's transaction, and
   is never cached in process state, so a checkout changed mid-process is observed
   on the next call rather than served from a stale cache. It is not, however,
   atomic with the checkout itself — there is a theoretical window between the git
   call and the response. For a local single-operator deployment this is accepted.

## 6. What would close the remaining gap

A signed build manifest verified at startup, whose digest is bound into
`_activation_pinned_row` alongside the other pins. That is a new mechanism with
new key-management requirements, so it is **proposed, not attempted** here. It
would need Central's approval as its own change.

## 7. Tests

`tests/backend/c3/test_d5_a_r1_read_boundary.py`:

| test | asserts |
| --- | --- |
| `test_a_new_running_revision_with_an_old_activation_is_not_served` | the decisive case: grant and activation agree with each other, revision differs → withheld |
| `test_revision_mismatch_is_distinguished_from_grant_failure` | the refusal is the revision, not the grant (the grant still binds) |
| `test_an_unavailable_revision_is_not_served` | dirty/absent checkout fails closed |
| `test_a_commit_only_mismatch_is_not_served` | tree is pinned too; matching one is insufficient |
| `test_the_binding_reuses_the_reviewed_worker_resolver` | no competing git call is introduced |
| `test_a_hostile_repo_root_switch_cannot_grant_authority` | the env input can only remove authority |
