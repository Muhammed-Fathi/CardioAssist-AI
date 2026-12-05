# D5-B01 — the precise proposed `EXC-TERM1-OCR-DEMO-V1` decision

**Status: PROPOSED FOR OWNER/central RATIFICATION. `OCR_INFERENCE=NOT_AUTHORIZED`.**
Nothing in this document is enabled by D5-B. The default refusal is intact and is
proven intact by tests.

---

## 1. What D5-B actually built

`backend/app/term1/ocr_inference_authorization.py` — a single decision point that
replaces the former bare `raise` at `assessments.py` with an auditable gate:

```python
def ocr_inference_decision(session: Session) -> str:
    activation = actual_integration._activation_pinned_row(session)
    if activation is None or _read_publication_status(...) != READ_GRANT_BOUND:
        return OCR_NOT_AUTHORIZED_NO_PUBLICATION_GRANT
    if not _ocr_scope_ratified(session):
        return OCR_NOT_AUTHORIZED_SCOPE_UNRATIFIED
    return OCR_AUTHORIZED
```

Its only parameter is the session. It reads **no** environment variable, no
settings attribute, no request field and no caller assertion — each of those is a
way to flip operational authority without a reviewed code change, which Central
excluded. `PERMITTING_DECISIONS == {OCR_AUTHORIZED}`.

**Two independent conditions must both hold.** This is the central safety
property: A3's publication grant authorizes *scientific publication*; it does not,
and must not implicitly, authorize *OCR-sourced intake*.

Because condition 2 has no production writer, **every real deployment returns
`NOT_AUTHORIZED`** and the served answer is the identical
`403 ocr_inference_not_authorized`. Proven by
`tests/backend/c3/test_d5_b01_ocr_authorization.py` (11 tests) and by the
existing HTTP-level refusal tests, which were re-run unchanged.

## 2. The proposed decision text

> **`EXC-TERM1-OCR-DEMO-V1` — narrow authorization for synthetic educational
> OCR-sourced inference.**
>
> For the single template `CAI-DEMO-RESTING-CARDIAC-REPORT-V1` and the single
> five-feature panel `da_a2_resting_v1` (`age`, `sex`, `cp`, `trestbps`,
> `restecg`), and only for fabricated demo reports already admissible under the
> C2 SAFE_SCOPE document manifest, a synthetic-demo patient intake that
> references a **patient-confirmed** extraction may produce an assessment with
> `source_kind = "synthetic_demo_ocr_confirmed"`, subject to every existing
> gate: durable A3 activation, a cross-bound publication grant, the pinned
> reviewed revision, `RESEARCH_ONLY` serving eligibility,
> `clinical_use_authorized = False`, and the educational-worker execution path
> unchanged.
>
> The authorization:
> * does **not** extend to real patient documents, other templates, other panels;
> * does **not** confer clinical validity, does **not** enable patient display B,
>   and does **not** relax any scientific, isolation or durability gate;
> * does **not** authorize the owner's original model to run in Arena;
> * lapses on grant revocation or on any revision/deployment mismatch.

## 3. Required revision-bound grant changes

The existing `a3_publication_grant` schema cannot express this scope: it is a
singleton with no scope column, and it is *absent* at the accepted operative head.
The minimal addition — deliberately **not implemented**, only proposed — is:

| change | detail |
| --- | --- |
| new table | `a3_ocr_scope_grant` (singleton row), columns: `singleton`, `state` (`GRANTED`/`REVOKED`), `scope_id`, `grant_id`, `grant_sha256`, `deployment_id`, `reviewed_commit`, `reviewed_tree`, `epoch`, `created_at`, `revoked_at` |
| binding rule | the row must cross-bind to the SAME activation row on `grant_id`, `grant_sha256`, `deployment_id`, `reviewed_commit`, `reviewed_tree` and `epoch` — identical pins to the publication grant |
| revision rule | a new running revision **requires a new grant row**; an old revision-bound OCR grant must never be reused (the same rule D5-A-R1 enforces for reads) |
| default | empty table, no seed row, therefore refuses |
| writer | a reviewed operator procedure only. No API route, no CLI flag, no environment variable writes it |

`_ocr_scope_ratified()` already reads exactly this shape via
`ocr_scope_test_only`; promoting it to a reviewed table is the whole production
delta, and the decision function does not change.

## 4. Why `ocr_scope_test_only` cannot become authority

* it is created only by `_bind_test_only_ocr_scope`, which no production path
  references — asserted by
  `test_test_only_binding_is_unreachable_from_production_code`, which scans all of
  `backend/app` for references and requires the only hit to be the definition
  itself;
* `ocr_inference_decision` has no parameter that selects it;
* on any real deployment the table does not exist, so `has_table` is false.

## 5. What remains for the owner

1. Ratify the decision text in §2.
2. Approve the `a3_ocr_scope_grant` addition in §3.
3. Run the owner-local genuine-OCR runbook (`GENUINE_OCR_OWNER_RUNBOOK.md`) to
   produce the confirmation/provenance evidence.
4. Only then authorize a revision-bound OCR grant for one reviewed revision.

Until all four complete: `OCR_INFERENCE=NOT_AUTHORIZED`.
