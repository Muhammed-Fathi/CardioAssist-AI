# Conditional owner-local Windows A2 runbook — NOT YET EXECUTABLE FOR ACCEPTANCE

A2 = NOT_RUN. The current producer gate always refuses and the existing loader reopens files after verification; secure exact-byte/TOCTOU handling and Windows source/interpreter custody are not established. The following PowerShell is executable as a **preflight refusal**, not an A2 acceptance procedure. Never run it in Arena or hosted CI with private data. Do not continue to private artifact access or deserialization until a later exact-tree A1 candidate has completed independent review, the producer evidence method is ratified and supported, trusted Windows process/ACL and exact-byte admission are independently validated, and owner-local A2 execution is separately authorized. No A3 or publication is implied.

## Preflight (owner's isolated Windows workstation)

Prepare a protected source checkout and `.venv-ai-worker` from the reviewed tree and trusted compatible distributions. Bundle, key and historical evidence stay outside the repository, remote systems, backups destined for upload and OCR account access. The owner and reviewer must check owner/SYSTEM-only DACLs (including all ancestors and inherited grants), reparse points, protected interpreter, package/source files, cwd and separate AI/OCR accounts; `icacls` output is local-sensitive and must not be copied to public review. No A2 run if any part is writable by another account or cannot be checked. Verify Git executable provenance, index, tracked **and untracked/ignored executable** files against the reviewed tree; `git status` alone does not prove source custody. A Windows native test and independent review must establish that the launcher's process replacement, handle inheritance and sanitized environment are safe.

In a local PowerShell session **after** those prerequisites, set `$ReviewedCommit` and `$ReviewedTree` to the independently reviewed and authorized exact values (not from this document). This block does not set private paths and deliberately stops with nonzero exit because required gates are currently closed:

```powershell
$ErrorActionPreference = 'Stop'
if (-not $ReviewedCommit -or -not $ReviewedTree) { throw 'Independent reviewed commit/tree required' }
$head = (git rev-parse HEAD).Trim()
$tree = (git rev-parse 'HEAD^{tree}').Trim()
if ($LASTEXITCODE -ne 0 -or $head -cne $ReviewedCommit -or $tree -cne $ReviewedTree) { throw 'Commit/tree mismatch' }
if (git status --porcelain --untracked-files=all) { throw 'Working tree not clean' }
& .\.venv-ai-worker\Scripts\python.exe -I -m pip check
if ($LASTEXITCODE -ne 0) { throw 'AI environment dependency check failed' }
throw 'STOP: producer-evidence, exact-byte admission and Windows launcher review not complete; A2 NOT_RUN'
```

## Later, only if prerequisites and execution authority are documented

Replace the STOP only in a separately reviewed runbook at the **same reviewed A2 tree**; do not change the reviewed executable. The owner privately supplies trusted absolute `CARDIOASSIST_LOCAL_TRUSTED_ROOT`, `CARDIOASSIST_LOCAL_BUNDLE_DIR`, `CARDIOASSIST_LOCAL_HMAC_KEY_PATH` and any later ratified evidence configuration in that local session. Never print paths, evidence, keys or environment and never add files to the bundle. Verify original evidence and direct independently authenticated same-producing-run binding without deserializing. A fresh signature or nested-CV report is not historical proof. Missing, tampered, conflicting or unbound evidence means `PRODUCER_COMPATIBILITY_UNPROVEN`; stop. No version may be inferred from current pins.

After reviewed implementation exists, the intended entry point is `& .\.venv-ai-worker\Scripts\python.exe -m backend.app.term1_c2.verify_local_bundle` with no arguments; capture `$LASTEXITCODE` immediately and only a reviewed sanitized report, without transcript of private commands/paths. This invocation is not authorized now and cannot produce valid A2 with today's closed evidence gate. A zero exit alone is not A2: an independent owner-local verifier must validate exact identity, authenticated six digests, producer versions, protected custody and fixed synthetic checks including calibration, grouped SHAP, LIME, repeatability, missingness and refusals, and record the exact commit/tree and sanitized results. Any failure, unexpected output or nonzero exit is NOT_RUN/failed as applicable, not evidence of model validity. No private outputs leave the owner workstation. Separate A3 and B grants remain mandatory.
