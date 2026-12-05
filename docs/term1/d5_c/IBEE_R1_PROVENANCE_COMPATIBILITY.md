# D5-C §7 — IBEE-R1 provenance compatibility: the exact finding

**Status: TRANSFER COMPLETE. Genuine-provenance classification is NOT reachable
from the actual D4 application execution, and this document states precisely why.**

Central's questions, answered directly:

| question | answer |
| --- | --- |
| Does the actual D4 application execution persist the material IBEE-R1's `trusted_educational_provenance` requires? | **NO** |
| Can a D3 execution receipt be reconstructed at read time? | **NO — and it must not be attempted** |
| Is a shape-checked receipt proof of execution? | **NO** |
| Is there a different authenticated provenance chain in D4? | **YES — a different one, with different scope** |
| What is the correct classification today? | `FABRICATED_FIXTURE` for fixture rendering; **withhold** otherwise |

---

## 1. What IBEE-R1 requires

`term1_explanations/provenance.py::trusted_educational_provenance` issues
`GENUINE_EDUCATIONAL_INFERENCE` only from a **D3 execution receipt** whose key set
is exactly:

```
schema_version, scope_id, activation_commit_sha, panel_id,
panel_contract_sha256, ordered_feature_names, normalized_inputs_sha256,
envelope_sha256, record_index, assessment_id, attempt_id, snapshot_id,
generation, snapshot_sha256
```

The function's own docstring is explicit: the caller "must call the existing D3
`verify_execution_receipt` in the trusted execution/result-read path before
calling this function" and it "cannot prove process provenance by itself."

## 2. What D4 actually persists

The D4 educational completion path is:

```
d4_educational_executor  -> executes, builds a receipt for its OWN result
d4_educational_completion.complete_educational
    -> build_stored_mapping(...)      # receipt used to BIND, then discarded
    -> actual_integration.complete_success(...)
```

`complete_success` receives the receipt-derived mapping in memory, verifies it,
and persists `InferenceResult`. Measured against the live model:

```
InferenceResult columns: 40
receipt/provenance/evidence columns: 0
```

The persisted row carries `manifest_sha256`, `source_sha256`, the six sibling
digests, `result_sha256` and the model identity — **no receipt row, no receipt
digest, no receipt column anywhere**. Searched the whole tree:

```
grep -rn "d3_execution_receipt\|execution_receipt\|verify_execution_receipt" backend/   -> 0 hits
```

`backend/app/` has never contained a receipt concept. The receipt exists only
inside a single worker completion call and does not survive it.

**Therefore: after the completion transaction commits, the material IBEE-R1
needs for `GENUINE_EDUCATIONAL_INFERENCE` is gone.** Any later read that wanted to
produce it would have to invent it.

## 3. Why reconstruction is refused

Three ways to "close" this gap, all rejected:

1. **Rebuild the receipt at read time** from the persisted row. The row lacks
   `activation_commit_sha`, `record_index`, `normalized_inputs_sha256`,
   `ordered_feature_names` and `scope_id`. Filling them from current state would
   produce a document that *describes an execution that may never have happened*.
   That is fabrication with a verifiable-looking shape.
2. **Synthesize a receipt at completion time now**, retroactively, for results
   already persisted. That reconstructs historical receipts, which Central
   explicitly prohibited.
3. **Treat a shape-checked receipt as proof.** `trusted_educational_provenance`
   validates the receipt's *shape and bindings*. A caller who can supply a
   correctly-shaped receipt satisfies it without any execution having occurred.
   The docstring says so; the code cannot do better. Shape is not evidence.

## 4. The authenticated chain D4 DOES have — and why it is not a substitute

D4 has a real, load-bearing authenticated boundary, but it answers a different
question.

`actual_integration._authenticated_identity_bound` requires an
`authenticated_identity` mapping with exactly:

```
bundle_dir_name, manifest_sha256, source_sha256, model_id, model_version,
protocol_id, execution_profile                  (+ six sibling digests)
```

Every value must equal the corresponding `stored_mapping` value, and the persisted
row carries those columns. So after completion the database does prove:

> "the artifact identity that produced this result is exactly this bundle, and its
> digests match what is stored."

It does **not** prove:

* that a model actually executed for *this* assessment (the mapping could have
  been assembled by an authorized component without execution);
* which activation revision ran;
* that the code that produced it was reviewed.

So it is **evidence of artifact identity, not evidence of execution**. Calling it
`GENUINE_EDUCATIONAL_INFERENCE` would overstate exactly what Central warned about.

## 5. The classification this repository can honestly emit

| situation | classification | presentation |
| --- | --- | --- |
| fixture data rendered through the engine (Arena, tests) | `FABRICATED_FIXTURE` | allowed, labelled fabricated |
| a persisted D4 result with no receipt | `UNVERIFIED_UPSTREAM_PROVENANCE` | **scientific presentation withheld** |
| owner-local run with a D3 receipt held in hand | `GENUINE_EDUCATIONAL_INFERENCE` | possible **only** if the receipt is supplied at that boundary |

The owner-local run can satisfy this, but only by handing the receipt across in
the same execution context — which requires the owner's D3 execution path, not a
reconstruction from the application database. Whether the owner's local executor
can supply it is an **owner-local question, not resolvable in Arena**, and no
original-model execution is claimed or performed here.

## 6. What was transferred and what was NOT changed

Transferred verbatim from `6ca8f60` with exact path-level provenance (see
`IBEE_R1_TRANSFER_MANIFEST.md`): the engine, schemas, fixtures, catalogues,
knowledge base, provenance module, testing helper, the proposed Patient B
artifacts, the documentation, and the focused tests.

**Not changed:** IBEE's internal engine logic, evidence classification, patient
presentation contract, or medical knowledge base. Central prohibited independent
correction of those, so the R1 package is imported as accepted and the adapter is
the only integration seam.

## 7. Contract consequence for the served endpoint

`explanation_adapter` must not assert genuineness from `source_kind` alone. A
synthetic input source establishes only that the *inputs* are synthetic — it says
nothing about whether a model ran. The adapter therefore:

* renders `FABRICATED_FIXTURE` for the demo path;
* refuses to present a scientific explanation for a result whose genuine
  provenance cannot be established, returning the fixed
  `explanation_unavailable` rather than an unverified claim.

The API response field that carries this must be named for what it is
(`evidence_class` / `provenance_status`), not for what Central's directive called
"evidence class" in the abstract, to avoid implying an execution claim.
