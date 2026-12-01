# Native Windows synthetic custody procedure — NOT_RUN in Arena

The native helper is a test-only prototype, not approved operational artifact admission. Execute only on an isolated Windows NTFS workstation, with **fabricated synthetic temporary fixtures**, a non-admin account, and no historical bundle, real key, patient record or network share. Verify the exact candidate commit/tree and protected interpreter/source beforehand; use a clean virtual environment with reviewed research pins. In a PowerShell prompt at the reviewed repository root:

```powershell
$ErrorActionPreference = 'Stop'
git rev-parse HEAD
git rev-parse 'HEAD^{tree}'
git status --porcelain --untracked-files=all
& .\.venv-ai-worker\Scripts\python.exe -m pip check
if ($LASTEXITCODE -ne 0) { throw 'pip check failed' }
& .\.venv-ai-worker\Scripts\python.exe -m pytest -q -rs -W error tests/experiments/test_term1_windows_custody.py tests/experiments/test_term1_verified_byte_loader.py
if ($LASTEXITCODE -ne 0) { throw 'synthetic native custody tests failed' }
```

Compare commit/tree to the independently reviewed values, stop on untracked/modified source or any failing/skipped native test. Symbolic-link test requires Windows Developer Mode or a test account with symlink privilege; a skip is NOT a pass. The native tests create disposable synthetic files, protect their test DACL using the existing native helper, and check capture, digest tamper, a pre-existing write handle, and reparse refusal. Record sanitized aggregate results, OS/Python versions and exit code, not local paths, file contents or keys.

Before operational use, independent Windows reviewers must additionally test custodian/worker distinct accounts and effective DACLs, inherited ACEs, all ancestors and volumes, junctions/mount points/hard links, pre-existing writer/delete handles, concurrent parent replacement, file overwrite/delete attempts through separate processes at each boundary, and confirm stable acceptance/quarantine state while all files are locked. The current helper captures **one** file per invocation and releases handles before return; it does not pin an entire bundle or marker inventory. Its Windows code has not run in Arena. Passing these preliminary tests alone does not authorize real deserialization, certify source/interpreter security, establish historical producer versions, or replace HMAC/identity checks.

The independent review at `8a612e8` identifies this single-file helper as insufficient for bundle-wide custody: it does not prove NTFS volume and hard-link requirements, all file/ancestor identities, whole-inventory stability, acceptance/quarantine race closure, effective permissions of a separate worker/custodian, or ACL changes. The above commands remain only preliminary synthetic tests and must not be used to pass historical admission. Full bundle-wide implementation and independent native tests are outstanding.

## A1.1 bundle experiment — incomplete, NOT an admission boundary

On a clean, isolated, local NTFS Windows machine, using the exact reviewed candidate SHA/tree and a non-admin test account with reviewed pinned dependencies, run only fabricated temporary fixtures:

```powershell
$ErrorActionPreference = 'Stop'
git rev-parse HEAD
git rev-parse 'HEAD^{tree}'
git status --porcelain --untracked-files=all
& .\.venv-ai-worker\Scripts\python.exe -m pip check
if ($LASTEXITCODE -ne 0) { throw 'pip check failed' }
& .\.venv-ai-worker\Scripts\python.exe -m pytest -q -rs -W error tests/experiments/test_term1_windows_bundle_capture.py tests/experiments/test_term1_captured_bundle.py
if ($LASTEXITCODE -ne 0) { throw 'bundle experiment failed' }
```

Record OS, interpreter, SHA/tree, aggregate counts, reasons for any skips and exit codes, without paths, fixture contents or keys. The non-Windows refusal test intentionally skips on Windows; any native test skipped is NOT_RUN. A pass does not complete A1.1: the experimental multi-handle session cannot exclude existing directory child-create or security-descriptor handles, same-SID processes or privileged actors, and its path-based ACL checks do not establish effective access for a separate worker account or bind an immutable security descriptor. Its inventory checks observe only points in time. More adversarial cross-process tests, effective-token checks, security descriptor mutation prevention, handle-relative traversal, and independent review of the boundary are required. Do not use it on a historical bundle or connect it to deserialization, CLI admission or activation.
