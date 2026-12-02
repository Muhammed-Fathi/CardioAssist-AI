# A1.1-R1 custody boundary — incomplete

This is a blocker ledger, not a security boundary or operational runbook.
The two-dictionary verifier in `term1_ai_worker/staged_integrity.py` compares
synthetic captured source and staged bytes and checks an expected marker digest.
It does not create or seal a directory, read a token, determine pin provenance,
provide a handoff, or authorize deserialization. No current code implements the
requested trusted-custodian/protected-staging lifecycle. The older
`WindowsBundleCapture` is also only an experiment: sharing modes, path-based ACL
checks, and repeated inventories do not establish continuous custody. Neither
helper is connected to historical admission.

The intended trust boundary places the custodian and its protected code and
configuration inside the trusted computing base; administrator, SYSTEM, and a
malicious or compromised custodian are explicit exclusions, not protected
against. The worker must run under a distinct restricted identity. Merely naming
a different account or accepting a caller flag is not evidence of separation.

Remaining implementation and evidence blockers:

* Protected directory creation with an explicit security descriptor at creation,
  protected ancestors and files, handle-relative identity, native NTFS and alias
  checks, and cleanup after every failure; no pre-existing unsafe mutation handles.
* Token-bound effective-access checks (including groups, owner rights and DACL
  protection) against actual independently running worker and custodian tokens;
  handle-bound descriptor checks rather than trusting paths. Prevent child
  insertion, deletion, rename, descriptor mutation, and hostile replacement.
* Source bundle's full original governance and identity validation, authenticated
  exact-byte transfer and stage re-verification, continuous protection and a
  bounded handoff through loading. The marker is not signed by the producer;
  its digest must have independently established provenance and custody. The
  verifier here only checks consistency with a supplied value.
* Executable two-account, cross-process native test harness and complete owner
  procedure demonstrating allow/deny behavior, pre-existing mutation handles,
  hard links, reparses, replacement and cleanup. The existing single-account
  procedure is not a substitute. Native Windows tests in Arena are NOT_RUN.
* Independent security review and closure of historical producer-evidence and
  admission gates; no private bundle or key is accessed here.

Because no safe staging or two-account harness is yet implemented, running the
older procedure cannot complete this gate. Do not construct a private-artifact
or production handoff from these helpers. No claim is made that administrators,
SYSTEM, or a malicious custodian are excluded by ACLs.

## A1.1-R2 implementation update (`PENDING_OWNER_RUN` on native Windows)

A1.1-R2 adds the executable two-account Windows protected-staging modules
(`term1_ai_worker/windows_stage_security.py`,
`term1_ai_worker/windows_stage_worker_probe.py`,
`term1_ai_worker/windows_protected_staging.py`), the owner-local PowerShell
orchestrator (`scripts/verify_a1_1_windows_protected_staging.ps1`), and
`docs/term1/TERM1_A1_1_R2_WINDOWS_PROTECTED_STAGING_RUNBOOK.md`.

Status boundaries remain explicit:
- `A1_1_NATIVE_WINDOWS_VERIFICATION=PENDING_OWNER_RUN` (`NOT_RUN` in the Linux
  sandbox).
- Historical `POST_RUN_ACCEPTANCE.json` provenance remains `UNRESOLVED`
  (`SYNTHETIC_FIXTURE_ONLY_HISTORICAL_UNRESOLVED`).
- Historical artifact admission and real deserialization remain `CLOSED`.
- Custodian, protected code, local `Administrators`, and `SYSTEM` remain inside
  the TCB / excluded from the adversary model.
