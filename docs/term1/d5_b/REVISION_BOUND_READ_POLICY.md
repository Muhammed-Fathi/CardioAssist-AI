# D5-A-R1 — the scientific-read authorization policy, and the running-revision boundary

**Status: read-boundary correction IMPLEMENTED; running-revision self-report is
DELIBERATELY ABSENT and documented here rather than implemented.**

---

## 1. The defect Central identified

`actual_integration.result_view` — the sole scientific producer, now serving
`GET /v1/doctor/assessments/{id}/scientific-read` — began with:

```python
if not _activation_active(session):
    return None
```

`_activation_active` delegates to `_activation_pinned_row`, which proves the
activation row is a fully pinned, exactly shaped, unrevoked, epoch-1 ACTIVE row.
That is a statement about **canonical pin shape**. It says nothing about the
durable publication grant.

`_publication_grant_bound` existed, but was called only from `complete_success`
(the **write** path), at lines 697 and 901. **The read path never called it.**

## 2. Why the write path could tolerate that and the read path could not

The write path treats ``None`` (grant table absent) as tolerable precisely because
the accepted operative head carries the unconditional
`tr_result_insert_forbidden` barrier: no result can be produced there at all.

The read path has no such barrier. `result_view` is reachable at the accepted
head — verified empirically on a genuinely migrated head database:

```
a3_activation_state present: True
a3_publication_grant present: False      <-- _publication_grant_bound -> None
tr_result_insert_forbidden present: True
tr_result_insert_guard present: False    (prepared stage only)
```

So a database carrying an ACTIVE row and a stale or absent grant would have served
a scientific result. "Grant table absent" must never be read as "authorized".

## 3. The correction

New `_read_publication_status(session, activation) -> str`, strictly fail-closed:

| value | meaning | servable |
| --- | --- | --- |
| `GRANT_BOUND` | grant row exists, non-revoked `GRANTED`, bound on every pin (grant id, grant sha, deployment, reviewed commit, reviewed tree, epoch) | **yes** |
| `GRANT_UNBOUND` | table exists but the row is absent, revoked, mismatched, or pinned to another deployment/revision | no |
| `GRANT_TABLES_ABSENT` | the grant table does not exist (the accepted operative head) | no |

`result_view` now begins:

```python
activation = _activation_pinned_row(session)
if activation is None:
    return None
if _read_publication_status(session, activation) != READ_GRANT_BOUND:
    return None
```

before any assessment, attempt or result is read. No second authorization store,
no new gate, no changed write path. `complete_success` is untouched.

**The tests are discriminating, not decorative.** Against the previous gate,
three tests fail:

```
test_real_published_result_is_WITHHELD_when_grant_is_revoked     FAILED
test_real_published_result_is_WITHHELD_when_grant_is_absent      FAILED
test_real_published_result_is_WITHHELD_on_revision_mismatch      FAILED
```

With the correction: 13/13 pass, over a genuinely persisted, digest-valid result
produced by the repository's accepted positive-path harness.

## 4. The running-revision boundary — ACTUAL STATUS

Central asked that the endpoint check "the applicable durable grant, deployment
and reviewed execution identity … without silently reusing an old revision-bound
grant under a new running revision."

| property | status |
| --- | --- |
| durable publication grant bound | **ENFORCED** (this correction) |
| deployment identity bound to the grant | **ENFORCED** (`deployment == activation.deployment_id`) |
| reviewed commit/tree bound to the grant | **ENFORCED** (`commit == activation.reviewed_commit`, `tree == activation.reviewed_tree`) |
| an old revision-bound grant reused under a new revision | **PREVENTED** — a grant pinned to revision A cannot bind an activation pinned to revision B; either pin moving yields `GRANT_UNBOUND` |
| the **process now running** IS the reviewed revision | **NOT ESTABLISHED — and deliberately not implemented** |

The last row is the honest gap. The repository has **no runtime-revision
self-report**: nothing in the application asserts "the code executing right now
came from commit X." Adding one would mean either

* an unauthenticated self-assertion (a caller- or deploy-supplied string), which
  is exactly the "arbitrary caller assertion" Central excludes elsewhere; or
* a build-time embed of the build's own revision, which is authentic only if the
  build platform is trusted to report it — a supply-chain property outside this
  checkpoint.

What *is* enforced is the part that matters operationally: the grant and the
activation row must agree on deployment and reviewed revision, and the grant is
re-read from the database on every call (never cached in process state). So a
stale grant cannot be silently reused after a revision transition — the
transition itself must write new pins, which is a reviewed, revision-bound
operation.

**Recommendation for Central:** if true runtime-revision attestation is required,
it needs a signed build manifest verified at startup and bound into
`_activation_pinned_row`. That is a new mechanism, so it is proposed here rather
than slipped into a read-boundary correction.

## 5. Test matrix (Central's requested cases)

`tests/backend/c3/test_d5_a_r1_read_boundary.py` — 13 tests:

| case | test |
| --- | --- |
| correct authorized doctor | `test_real_published_result_is_served_when_grant_is_bound` |
| wrong doctor / non-enumeration | `test_route_is_non_enumerating_for_an_unassigned_doctor` (D5-A suite) |
| patient access | `test_route_denies_a_patient_token` (D5-A suite) |
| revoked grant | `test_real_published_result_is_WITHHELD_when_grant_is_revoked` |
| mismatched activation/grant | `test_grant_bound_to_a_different_deployment_is_unbound` |
| mismatched reviewed revision | `test_real_published_result_is_WITHHELD_on_revision_mismatch` |
| default SAFE_SCOPE (grant absent) | `test_real_published_result_is_WITHHELD_when_grant_is_absent`, `test_absent_grant_table_is_not_authorization` |
| invalid persisted scientific digest | covered by `result_view`'s read-time digest recheck, asserted in `tests/experiments/test_term1_actual_application_integration.py` |
| patient display B | `PATIENT_DISPLAY_B=NOT_AUTHORIZED`; `render_patient_status` has no result parameter |

## 6. Historical educational-result access

If Central wants historical results served under different transition semantics
(e.g. after a revision change, results produced by the previous reviewed revision
remain doctor-readable), that must be an **explicit typed transition** — a
grant row that names both revisions and an approval record — not an implicit
bypass. **Not implemented. Documented for decision.**
