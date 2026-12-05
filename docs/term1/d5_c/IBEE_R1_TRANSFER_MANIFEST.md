# D5-C §7 — IBEE-R1 transfer manifest

Source commit: `6ca8f60e15049e4ee7b8e7069814940ec0eac166` (Arena 1, branch `arena/7f525839-cardioassist-ai`)
Source baseline: `694f42b1ab7ea02b44ecae9a29e90fba7b641c85`

Method: `git checkout <commit> -- <path>` per file. **No branch merge**, no
rebase, no independent rewrite of IBEE's engine, evidence classification,
patient presentation contract or medical knowledge base.

Verification: every file below was byte-compared against the source commit and
is `identical`. The `git diff` of `term1_explanations/`, `tests/term1_explanations/`
and `docs/term1/explanation_engine/` against `6ca8f60e` is empty.

| path | sha256 (first 16) | state |
|---|---|---|
| `docs/term1/explanation_engine/INTEGRATION_HANDOFF.md` | `e6ce87df3e328aa3` | identical |
| `docs/term1/explanation_engine/README.md` | `09eb692b0342f91d` | identical |
| `docs/term1/explanation_engine/SCIENTIFIC_CORRECTNESS_AND_LIMITATIONS.md` | `7367714bcba89feb` | identical |
| `term1_explanations/README.md` | `6fafa3dbe1494e66` | identical |
| `term1_explanations/__init__.py` | `c98d36447171d90d` | identical |
| `term1_explanations/engine.py` | `f18be126f7e2a1fb` | identical |
| `term1_explanations/fixtures/doctor_ar_eg.json` | `22a697b1c908ef46` | identical |
| `term1_explanations/fixtures/doctor_en.json` | `2722699a49d770b7` | identical |
| `term1_explanations/fixtures/patient_ar_eg.json` | `07b3de795e7d27f0` | identical |
| `term1_explanations/fixtures/patient_en.json` | `c0222e9ee48f5c7e` | identical |
| `term1_explanations/fixtures/presentation_input.json` | `7c1ecdfe4c7d16e1` | identical |
| `term1_explanations/fixtures/proposed_patient_b/README.md` | `ca2748cedcbbcbad` | identical |
| `term1_explanations/fixtures/proposed_patient_b/patient_b_proposed_ar_eg.json` | `a6043de723df3757` | identical |
| `term1_explanations/fixtures/proposed_patient_b/patient_b_proposed_en.json` | `ff759c6914dd161e` | identical |
| `term1_explanations/knowledge_base.json` | `837603df1dd54639` | identical |
| `term1_explanations/message_catalog.json` | `215480c1cb807319` | identical |
| `term1_explanations/provenance.py` | `016dfbd704886adc` | identical |
| `term1_explanations/schema/patient_b_proposed.schema.json` | `541bf4e01cdf6865` | identical |
| `term1_explanations/schema/presentation.schema.json` | `d3360eb1bec46b2c` | identical |
| `term1_explanations/testing.py` | `0100a3a83a1257e1` | identical |
| `tests/term1_explanations/test_engine.py` | `b4e59523d64b91b7` | identical |

**21 files transferred.**

## Not transferred

`term1_explanations/constants.py`, `errors.py`, `knowledge_base.py`, `messages.py`
and `schema/` files outside the delta are unchanged by R1 and were already
identical on this branch. Nothing outside the R1 delta was touched.

## Integration seam (this repository's own work, not IBEE's)

* `backend/app/term1/explanation_adapter.py` — passes an explicit evidence
  descriptor per R1's new contract, and mints none (`evidence_provenance()`
  returns `None`, takes no argument);
* `backend/app/term1_c3_doctor_workflow/service.py` — derives the served evidence
  class from that descriptor instead of assuming it.
