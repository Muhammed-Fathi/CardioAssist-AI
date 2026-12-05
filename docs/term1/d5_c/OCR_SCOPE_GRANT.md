# D5-C §5 — the prepared-stage OCR scope grant

**Status: PREPARED. NOT RATIFIED. `OCR_INFERENCE=NOT_AUTHORIZED` remains in force.**
No production migration was promoted.

---

## 1. What Central found, and what changed

Central's finding, reproduced exactly:

> the production `ocr_inference_decision` currently reads `ocr_scope_test_only`,
> while the same production module includes a writer capable of creating and
> ratifying that table.

Both were true. D5-C removes both:

| before | after |
| --- | --- |
| authority read from `ocr_scope_test_only` | authority read from the prepared table `a3_ocr_scope_grant` |
| the module contained `_bind_test_only_ocr_scope` (create + ratify) | the module contains **no writer at all** |
| test authority lived in the production module | test support lives in `tests/backend/c3/ocr_scope_support.py` |

A production authorization function must never be able to create its own
authority. A test asserts the production package contains **no** `CREATE TABLE`,
`INSERT INTO`, or old table reference in executable code.

## 2. The table (proposed migration `20261202_11` addition)

```sql
CREATE TABLE a3_ocr_scope_grant (
    singleton        INTEGER PRIMARY KEY CHECK (singleton = 1),
    scope_id         VARCHAR(48) NOT NULL,   -- must be EXC-TERM1-OCR-DEMO-V1
    state            VARCHAR(16) NOT NULL CHECK (state IN ('GRANTED','REVOKED')),
    grant_id         VARCHAR(36) NOT NULL,
    grant_sha256     CHAR(64)    NOT NULL,
    reviewed_commit  CHAR(40)    NOT NULL,
    reviewed_tree    CHAR(40)    NOT NULL,
    deployment_id    VARCHAR(36) NOT NULL,
    revocation_epoch INTEGER     NOT NULL,
    template_id      VARCHAR(64) NOT NULL,   -- CAI-DEMO-RESTING-CARDIAC-REPORT-V1
    panel_id         VARCHAR(32) NOT NULL,   -- da_a2_resting_v1
    panel_version    VARCHAR(16) NOT NULL,   -- 1.0.0
    source_kind      VARCHAR(40) NOT NULL,   -- synthetic_demo_ocr_confirmed
    created_at       VARCHAR(32) NOT NULL
);
-- No seed row. An empty table means refuse.
```

## 3. The binding rule

`ocr_inference_decision` returns `AUTHORIZED` only when **all** hold:

1. a durable, fully pinned ACTIVE activation row exists;
2. the publication grant is `READ_GRANT_BOUND` against it (A3);
3. a `GRANTED` `a3_ocr_scope_grant` row with `scope_id = EXC-TERM1-OCR-DEMO-V1`;
4. that row's `template_id`, `panel_id`, `panel_version` and `source_kind` are the
   exact approved values — no other template, panel or provenance;
5. that row cross-binds to the activation on **every** pin: `grant_id`,
   `grant_sha256`, `reviewed_commit`, `reviewed_tree`, `deployment_id`,
   `revocation_epoch`.

Condition 5 is what prevents an old revision-bound grant from being reused under a
new revision: an activation written for revision B cannot bind a scope row pinned
to revision A, and either pin moving yields refusal.

**Two independent conditions.** A3's publication grant authorizes *scientific
publication*; it does not, and must not implicitly, authorize *OCR-sourced intake*.
A fully bound A3 deployment without the scope row still refuses OCR.

## 4. What cannot grant the scope

| mechanism | can it grant? |
| --- | --- |
| request field | no — the function takes only narrowing identities |
| environment variable | no — the module reads no `os.environ` |
| settings attribute | no — asserted by test |
| API route | no — no such route exists |
| caller assertion | no — no `force`/`override`/`authorized` parameter |
| creating the table yourself | **no longer possible from production code** |

## 5. The decision codes

| code | meaning |
| --- | --- |
| `AUTHORIZED` | all five conditions above hold — the only permitting code |
| `NOT_AUTHORIZED_NO_PUBLICATION_GRANT` | A3 not bound (every real deployment today) |
| `NOT_AUTHORIZED_SCOPE_UNRATIFIED` | A3 bound, scope absent/revoked/mismatched |
| `NOT_AUTHORIZED_SCOPE_MISMATCH` | permitting decision narrowed by the request's declared binding |

`NOT_AUTHORIZED_SCOPE_MISMATCH` is **narrowing-only**: the request's identities can
turn a permitting decision into a refusal, never the reverse. A test asserts that
every combination of caller-supplied binding arguments still refuses on a database
where the scope is not granted.

## 6. Default SAFE_SCOPE is preserved

The table does not exist on any operative database, so:

* `ocr_inference_decision` returns `NOT_AUTHORIZED_SCOPE_UNRATIFIED` or
  `NOT_AUTHORIZED_NO_PUBLICATION_GRANT`;
* the served answer is the **identical** `403 ocr_inference_not_authorized`;
* ordering is unchanged: authorization is decided **before** the `ocr_source`
  payload is shape-checked, so the payload rules of an unauthorized feature cannot
  be probed.

Asserted by the pre-existing `test_s1_input_mode_xor_gates`,
`test_a1_disabled_api.py`, and the continuous harness stage 0.

## 7. Test-only support, isolated

`tests/backend/c3/ocr_scope_support.py` creates the candidate table and binds a row
against a **disposable** database. It is never imported by `backend/app`. A test
asserts the production package contains no writer, so this cannot drift back.

## 8. Remaining steps for Central

1. ratify `EXC-TERM1-OCR-DEMO-V1` (the decision text in
   `docs/term1/d5_b/OCR_AUTHORIZATION_SCOPE.md` §2);
2. approve adding `a3_ocr_scope_grant` to migration `20261202_11`;
3. run the genuine-OCR owner procedure for execution evidence;
4. then authorize a revision-bound scope grant for one reviewed revision.

Until 1–4 complete: `OCR_INFERENCE=NOT_AUTHORIZED`.
