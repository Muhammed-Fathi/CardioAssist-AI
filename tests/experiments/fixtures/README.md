# Fixture provenance and usage restrictions

`owner_d2_sanitized_observation.json` is the GENUINE owner D2 offline
diagnostic observation (sanitized: synthetic inputs only, no patient data),
attached by Central Engineering on 2026-12-04 for the D3-R1 checkpoint and
committed once, for reproducibility of the compatibility verification. The
parsed JSON content is preserved exactly; git may normalize the attachment's
line endings (the compatibility tests consume parsed values, never raw bytes).

**Usage restriction (binding):** this file is read-only producer-shape
compatibility verification material for
`tests/experiments/test_term1_d3_actual_observation_compatibility.py` and
`term1_ai_worker.d3_scientific_adapter.verify_observation_compatibility`
ONLY. It must NEVER be used as a reusable application response, never fed to
`adapt_offline_observation`, never persisted as an inference_result row, and
never treated as operational evidence. Fixture-only mapping tests live in a
separate module and use fabricated material exclusively.