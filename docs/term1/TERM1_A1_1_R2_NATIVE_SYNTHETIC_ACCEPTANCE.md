# Term 1 A1.1-R2 — Native Windows synthetic protected-staging ACCEPTANCE (durable record)

- **Record:** `A1_1_NATIVE_SYNTHETIC_STAGING=ACCEPTED`
- **Recorded:** 2026-12-01 (UTC) by Central Engineering, on evidence supplied by the owner
- **Repository:** `Muhammed-Fathi/CardioAssist-AI`
- **Execution branch:** `arena/86a17d3f-cardioassist-ai`
- **Accepted HEAD:** `cfc4a0b1c74a8aaf98187e6617879cb2d230dfba`
- **Accepted tree:** `51322b15c4f9a092246c2425ec83fb8249baaeb8`
- **Worktree at acceptance:** CLEAN (`git status --porcelain --untracked-files=all` empty)
- **Base:** `42b9b71` (accepted-gate history `…f3f76c3 → 42b9b71 → cfc4a0b`)
- **A1 overall:** `A1=INCOMPLETE` (unchanged)
- **Historical `POST_RUN_ACCEPTANCE.json` provenance:** `UNRESOLVED` (`SYNTHETIC_FIXTURE_ONLY_HISTORICAL_UNRESOLVED`) (unchanged)
- **Historical artifact admission / real deserialization:** `CLOSED` (unchanged; no code gate was modified)
- **A2:** `NOT_RUN` (unchanged) · **A3:** `NOT_AUTHORIZED` · **B:** `NOT_AUTHORIZED` · **C3:** `READINESS_ONLY`
- **No historical bundle, key or private evidence was accessed for this acceptance or for recording it.**

This record is **additive**. Historical failure records, corrective-intent notes, the A1.1-R1
boundary status ledger and all review-request documents are preserved verbatim; they describe the
state at the time they were written and are not rewritten by this acceptance. Where an older
document carries the now-superseded status field
`A1_1_NATIVE_WINDOWS_VERIFICATION=PENDING_OWNER_RUN`, this acceptance record is the controlling
update. `docs/term1/TERM1_A1_1_R2_WINDOWS_PROTECTED_STAGING_RUNBOOK.md` carries the same updated
status field in its header.

---

## 1. Scope of the acceptance

Acceptance is limited to the **A1.1-R2 native Windows two-account NTFS protected-staging gate for
fabricated synthetic fixtures**, executed by the owner on the isolated Windows workstation with the
reviewed custodian toolchain. It is not a clinical validation, not a historical artifact
verification, not an admission, not A2, not A3, not B, and not a merge authorization.

## 2. Owner-native evidence relied on by Central Engineering

- Windows 11, build **10.0.22621**; reviewer-local embeddable interpreter **Python 3.12.9** at
  `C:\Program Files\CardioAssist-A1-Python3129\python.exe`
- `pip check`: **PASS**
- native preflight: **PASS**
- full native wrapper: **exit 0**; **192 passed, 4 intentionally deselected (the four POSIX-only
  non-Windows refusal tests pinned by the F07 deselection expression), 0 failed, 0 skipped**,
  wall clock **61.07 s**
- vertical synthetic staging workflow: **PASS**
- integrated synthetic bundle staging workflow: **PASS**
- positive controls: **13/13 per workflow**
- mutation denials: **15/15 per workflow**
- adversarial checks: **8/8 PASS** with the exact expected refusal codes
- aggregate summary: **10/10 PASS**
- exact effective-access masks: **0x001200a9** (directory) / **0x00120089** (file)
- distinct non-admin worker identity (`.\cai-a1-stage-worker`), verified against the custodian;
  Job Object created and bound **before** resume; zero remaining active processes or open handles
- source bytes, staged bytes, inventory, sizes, digests and security descriptors unchanged;
  complete cleanup verified
- CLI report validation (`--validate-report-file`): **PASS**
- Sanitized report SHA-256:
  `80bbf8c221daf827731cc565b1c29ef86f58d0d6c94e3bc65afca23f75fd45f5`

Central Engineering independently reconstructed the Windows CRLF serialization of the console JSON
for the sanitized report and reproduced the digest exactly
(`80bbf8c2…f5fd45f5`); the object content, not merely a printed hash, matched.

## 3. What this acceptance does NOT establish

- Historical `POST_RUN_ACCEPTANCE.json` provenance remains `UNRESOLVED`.
- Historical artifact admission remains `CLOSED`; the production gates in
  `term1_ai_worker/verify_local_bundle.py` (`producer_compatibility_unproven`,
  `deserialization_custody_unproven`, `verified_byte_loader_not_implemented`) are unchanged.
- Oracle/deserialization of the historical bundle was never performed; A2 remains `NOT_RUN`.
- No real inference was activated; no patient-visible score display is authorized; no clinical
  deployment claim is made; no repository merge is authorized.
- The Linux sandbox results reported alongside any Windows run are separate evidence classes; a
  Linux pass is never a substitute for these native Windows results and vice versa.

## 4. Consequences

- `A1_1` moves to `ACCEPTED_SYNTHETIC_NATIVE` for the bounded synthetic scope above.
- A1.2 (conditional owner-local historical bundle verification architecture) is `IN_PROGRESS`.
- Historical admission, real deserialization and A2 execution remain blocked until the producer
  evidence method and/or the empirical compatibility route are ratified, independently reviewed,
  and separately executed by the owner. See
  `docs/term1/TERM1_A1_2_CONDITIONAL_HISTORICAL_BUNDLE_VERIFICATION.md`.
