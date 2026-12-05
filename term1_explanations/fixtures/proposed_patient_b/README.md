# Proposed Patient B fixtures — not active

These two JSON files are richer **fabricated design/test artifacts** for
`term1_explanations/schema/patient_b_proposed.schema.json` only.

- `activation_status` is `PATIENT_DISPLAY_B_NOT_AUTHORIZED`.
- `fixture_status` is `SYNTHETIC_DESIGN_TEST_ARTIFACT`.
- `provenance.evidence_class` is `FABRICATED_FIXTURE`.
- The current renderer never loads this directory and no caller-controlled
  authorization flag can reach it.
- The examples contain no raw model scores, model/bundle identity, private
  artifact metadata, result/snapshot identifiers, personal risk bands,
  diagnostic thresholds, or personal-risk percentages.

The examples are for Central review and bilingual semantic-parity checks; they
are not patient responses and must not be promoted into Patient Display B.
