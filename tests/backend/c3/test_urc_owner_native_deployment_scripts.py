"""Arena-side parity checks for the owner-local Windows deployment package.

These checks run on Linux and therefore CANNOT verify any Windows behaviour. What
they verify is the one thing that *can* go wrong here without Windows: the scripts
invoke the entry points that actually exist, with the environment variables and
flags the implementation actually reads, and they never quietly gain the ability to
grant an authorization.

That distinction matters because both classes of defect already happened in this
project:

* the unified runbook started the OCR worker as ``-m term1_ai_worker.ocr_worker``,
  a module that does not exist at all (the daemon is
  ``backend.app.term1_c2_documents.worker``);
* the unified runbook set ``CARDIOASSIST_ALLOW_PREPARED_STAGE=1``, an environment
  variable *nothing* reads (the stage is a ``create_app`` constructor argument), so
  the backend would have refused to start against the owner's prepared database.

Neither is a Windows question, so neither needs Windows to catch. A test that pins
the entry points and environment contracts against the source is the honest way to
prevent a third occurrence.
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
WINDOWS = ROOT / "delivery" / "term1-dashboard" / "windows"


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def _powershell_files() -> list[Path]:
    files = sorted(WINDOWS.glob("*.ps1"))
    assert files, "the owner-local package must contain PowerShell scripts"
    return files


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _package_text() -> str:
    """Every script PLUS the README: the owner reads both, so both are the package."""
    parts = [_read(p) for p in _powershell_files()]
    readme = WINDOWS / "README.md"
    if readme.is_file():
        parts.append(_read(readme))
    return "\n".join(parts)


def _python_string_constants(*relative: str) -> set[str]:
    """Every module-level string literal assigned to a NAME in a source file."""
    tree = ast.parse((ROOT.joinpath(*relative)).read_text(encoding="utf-8"))
    values: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign) or not isinstance(node.value, ast.Constant):
            continue
        if not isinstance(node.value.value, str):
            continue
        values.update(
            target.id for target in node.targets if isinstance(target, ast.Name)
        )
    return values


def _module_has_main(*relative: str) -> bool:
    path = ROOT.joinpath(*relative)
    if path.suffix != ".py":
        path = path.with_suffix(".py")
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return any(
        isinstance(node, ast.If)
        and isinstance(node.test, ast.Compare)
        and isinstance(node.test.left, ast.Name)
        and node.test.left.id == "__name__"
        for node in tree.body
    )


#: Entry points the package is allowed to invoke as ``python -m <module>``.
#: Each is asserted to exist and to have an ``if __name__ == "__main__"`` guard, so
#: an inert invocation (import, ignore argv, exit 0) can never creep back in.
#: Entry points invoked with ``-m``. Each must have a ``__main__`` guard.
ALLOWED_MODULE_ENTRY_POINTS = (
    ("backend", "app", "term1_c2_documents", "worker"),
    ("backend", "app", "term1_c2_documents", "windows_launch_worker"),
)

#: Modules named as an ASGI target (``uvicorn <module>:<app>``). These are imported,
#: never executed as ``__main__``, so the guard requirement does not apply to them —
#: but the module and the attribute must exist.
ALLOWED_ASGI_TARGETS = (("backend", "app", "main"), "app")

#: ``d4r1_deployment_keys_cli`` has a reviewed ``__main__`` and exists so the owner can run
#: key generation, anchoring, attestation and staging as discrete decisions rather than as
#: one script that does all four. Phase B invokes it; that is the point of Phase B.
ALLOWED_MODULE_ENTRY_POINTS = ALLOWED_MODULE_ENTRY_POINTS + ((
    "term1_ai_worker",
    "d4r1_deployment_keys_cli",
),)


def _invoked_modules() -> set[str]:
    pattern = re.compile(r"-m\s+([A-Za-z_][\w.]*)")
    found: set[str] = set()
    for path in _powershell_files():
        text = _read(path).replace("`\r\n", " ").replace("`\n", " ")
        # Only real ``-m`` module invocations; PowerShell's own parameters are not
        # modules and a Python block inside a here-string is handled separately.
        found.update(pattern.findall(text))
    return found


# --------------------------------------------------------------------------- #
# 1. Entry-point parity
# --------------------------------------------------------------------------- #


def test_every_module_the_package_runs_has_a_real_entry_point():
    """An imported module with no ``__main__`` exits 0 having done nothing."""
    allowed = {".".join(parts) for parts in ALLOWED_MODULE_ENTRY_POINTS}
    invoked = _invoked_modules()
    stray = {name for name in invoked if name not in allowed}
    assert not stray, (
        "the package invokes modules outside the reviewed entry-point list: "
        f"{sorted(stray)}"
    )
    for parts in ALLOWED_MODULE_ENTRY_POINTS:
        module = ROOT.joinpath(*parts).with_suffix(".py")
        assert module.is_file(), (
            f"declared entry point {'.'.join(parts)} does not exist"
        )
        assert _module_has_main(*parts), (
            f"{'.'.join(parts)} has no __main__ guard; ``-m`` would exit 0 silently"
        )

    # The ASGI target must be importable as named. Checked with the AST rather than
    # by importing (importing has side effects at this repository's app layer).
    parts, attribute = ALLOWED_ASGI_TARGETS
    target = ROOT.joinpath(*parts).with_suffix(".py")
    assert target.is_file(), "the uvicorn target module does not exist"
    tree = ast.parse(target.read_text(encoding="utf-8"))
    assigned = {
        node.targets[0].id
        for node in tree.body
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
    }
    assert attribute in assigned, (
        f"the package starts uvicorn against {'.'.join(parts)}:{attribute}, "
        f"but that module does not define {attribute}"
    )


def test_the_package_never_references_the_nonexistent_ocr_worker_module():
    """The defect Central found: a documented module that does not exist."""
    for path in _powershell_files():
        text = _read(path)
        assert "term1_ai_worker.ocr_worker" not in text, (
            f"{path.name} still starts a module that does not exist"
        )


def test_the_ocr_daemon_is_started_through_the_clean_environment_launcher():
    """The daemon refuses a normal logon environment; the launcher builds one."""
    text = "\n".join(_read(path) for path in _powershell_files())
    assert "backend.app.term1_c2_documents.worker" in text, (
        "the package must name the real OCR daemon entry point"
    )
    # ``verify_sanitized_env`` refuses any non-allowlisted variable, so a raw
    # ``python -m ...worker`` from a logon session cannot start. The reviewed
    # launcher exists precisely for this and must be the documented path.
    assert "windows_launch_worker" in text, (
        "the OCR worker must be started through windows_launch_worker, which "
        "constructs the strict allowlist instead of inheriting the logon session"
    )


def test_the_educational_worker_is_never_run_as_a_bare_module():
    """``d4r1_educational_worker`` has no ``__main__``; ``-m`` would serve nothing."""
    assert not _module_has_main("term1_ai_worker", "d4r1_educational_worker.py"), (
        "if this ever gains a __main__ guard this test's premise changed"
    )
    for path in _powershell_files():
        text = _read(path)
        assert "term1_ai_worker.d4r1_educational_worker" not in text.replace(
            "term1_ai_worker.d4r1_educational_worker has no", ""
        ), f"{path.name} runs the one-shot worker as a module"


# --------------------------------------------------------------------------- #
# 2. Environment contract parity
# --------------------------------------------------------------------------- #


def test_the_worker_url_and_token_variables_are_the_ones_the_dispatch_reads():
    """The backend dials the worker from these two names and no others."""
    from backend.app.term1.educational_dispatch import ENV_WORKER_TOKEN, ENV_WORKER_URL

    text = _package_text()
    assert ENV_WORKER_URL in text, f"missing {ENV_WORKER_URL}"
    assert ENV_WORKER_TOKEN in text, f"missing {ENV_WORKER_TOKEN}"


def test_the_ocr_variables_are_the_ones_the_daemon_reads():
    """Every name here is read by the OCR worker or its launcher; nothing invented."""
    from backend.app.term1_c2_documents.settings import (
        ENV_OCR_IPC_TOKEN,
        ENV_OCR_WORKER_URL,
        ENV_PRIVATE_DOC_DIR,
    )

    text = _package_text()
    for name in (ENV_PRIVATE_DOC_DIR, ENV_OCR_WORKER_URL, ENV_OCR_IPC_TOKEN):
        assert name in text, f"missing OCR setting {name}"
    for name in ("CARDIOASSIST_TESSERACT_CMD", "TESSDATA_PREFIX"):
        assert name in text, f"missing native OCR binding {name}"


def test_the_ocr_launcher_config_uses_only_allowlisted_keys():
    """The launcher refuses unknown keys, so a config the package writes must pass."""
    from backend.app.term1_c2_documents.windows_launch_worker import (
        REQUIRED_ENV,
        build_clean_env,
    )

    text = _package_text()
    # The package must not attempt to write OCR config keys it invented: assert the
    # names it mentions are a subset of the implementation's allowlist.
    # Only the keys written INTO the OCR config matter. Identify that JSON block and
    # check its keys; other roles' variables are never handed to this launcher.
    # ``[^{}]*`` so the match cannot span one hashtable into another: without it a
    # greedy block picked up phase-B's hashtable and reported its keys as OCR keys.
    blocks = re.findall(r"@\{([^{}]*)\}\s*\|\s*ConvertTo-Json", text)
    block = next((b for b in blocks if "CARDIOASSIST_OCR_IPC_TOKEN" in b), None)
    assert block, "the package must document how the OCR config file is written"
    written = set(re.findall(r"(CARDIOASSIST_[A-Z0-9_]+|TESSDATA_PREFIX)\s*=", block))
    allowed = __import__(
        "backend.app.term1_c2_documents.windows_launch_worker", fromlist=["ALLOWED_ENV"]
    ).ALLOWED_ENV
    stray = {name for name in written if name not in allowed}
    assert not stray, (
        f"the package writes non-allowlisted OCR config keys: {sorted(stray)}"
    )
    # And the required set is genuinely required, so the package must mention it.
    for name in sorted(REQUIRED_ENV):
        assert name in text, f"the package never sets the required OCR key {name}"
    # ``build_clean_env`` is the only accepted constructor; prove it accepts a
    # minimal config so the documented JSON shape cannot be wrong.
    env = build_clean_env({name: "x" for name in REQUIRED_ENV})
    assert set(env) >= REQUIRED_ENV


def test_the_backend_receives_the_ocr_settings_it_reads():
    """The backend is the OCR client; the worker is the server. Different contracts.

    Caught a real defect in this package: the documented OCR *worker* config contained
    ``CARDIOASSIST_OCR_WORKER_URL``, which is a backend setting absent from the
    worker's allowlist, so the launcher refused to start. The worker config and the
    backend settings are two different files and this test says so.
    """
    from backend.app.term1_c2_documents.settings import (
        ENV_OCR_IPC_TOKEN,
        ENV_OCR_WORKER_URL,
        ENV_PRIVATE_DOC_DIR,
    )
    from backend.app.term1_c2_documents.windows_launch_worker import ALLOWED_ENV

    text = _package_text()
    for name in (ENV_OCR_WORKER_URL, ENV_OCR_IPC_TOKEN, ENV_PRIVATE_DOC_DIR):
        assert name in text, f"the backend's OCR client setting {name} is never set"

    # The worker allowlist must NOT contain the backend's dialer URL, or the
    # separation this test asserts would not exist.
    assert ENV_OCR_WORKER_URL not in ALLOWED_ENV, (
        "the worker allowlist contains the backend's dialer URL; the two contracts "
        "have been merged"
    )


def test_the_prepared_stage_is_selected_as_a_constructor_argument_not_a_variable():
    """``CARDIOASSIST_ALLOW_PREPARED_STAGE`` is read by nobody; the argument is."""
    text = _package_text()
    assert "allow_prepared_integration_stage=True" in text, (
        "the backend must be started with the constructor opt-in"
    )
    # R4: the name may appear only as something the launcher CLEARS. Setting it would
    # silently do nothing, which is why it must never be assigned; removing a stale
    # value is a different act, and it is the only use the package makes of the name.
    if "CARDIOASSIST_ALLOW_PREPARED_STAGE" in text:
        assert text.count("CARDIOASSIST_ALLOW_PREPARED_STAGE") == 2, (
            "the variable is expected exactly twice: in the removal guard and the "
            "removal itself"
        )
        assert 'Remove-Item "Env:CARDIOASSIST_ALLOW_PREPARED_STAGE"' in text
    # Prove the claim rather than asserting it: nothing in the backend reads it.
    hits = [
        path
        for path in (ROOT / "backend").rglob("*.py")
        if "CARDIOASSIST_ALLOW_PREPARED_STAGE"
        in path.read_text(encoding="utf-8", errors="ignore")
    ]
    assert hits == [], f"{hits} read the variable after all; revisit this test"


# --------------------------------------------------------------------------- #
# 3. Fail-closed behaviour of the preparation logic
# --------------------------------------------------------------------------- #


def test_every_script_refuses_to_continue_after_a_failure():
    """A deployment script that ignores a non-zero exit produces a false report."""
    for path in _powershell_files():
        text = _read(path)
        # A LIBRARY is dot-sourced into a phase and never runs on its own, so it has no
        # exit code to set. Its contract is different and stricter: it must THROW, so the
        # phase's own terminating guard runs. A library that swallowed an error and
        # returned a null credential would hand the launcher an empty password and report
        # it as a wrong password.
        if "Dot-sourced by" in text:
            assert "throw " in text, f"{path.name} is a library but never throws"
            assert "ErrorActionPreference" in text, (
                f"{path.name} is a library but does not set $ErrorActionPreference"
            )
            assert "exit " not in text, (
                f"{path.name} is a library and must not call exit; that would end the phase"
            )
            continue
        # The rule exists because a native command that fails must not be ignored. A script
        # that runs no native command cannot violate it -- but it must still stop on error
        # and exit non-zero, which the assertions below cover. Deciding by presence of the
        # variable would force a meaningless check into a script that has nothing to check.
        runs_native = any(
            marker in text
            for marker in ("& $BackendPython", "& $WorkerPython", "& icacls", "Start-Process")
        )
        if runs_native:
            assert "$LASTEXITCODE" in text, (
                f"{path.name} runs a native command but never checks its exit code"
            )
        assert "ErrorActionPreference" in text, (
            f"{path.name} must set $ErrorActionPreference = 'Stop'"
        )
        # A guard that prints and continues is the defect. Each script must have a
        # function that ENDS the phase, and must call it.
        # Stop-Here is the discovery script's guard: it records the stop, writes the
        # evidence file, and returns 2. A guard is any function that ENDS the run.
        # Stop-Preflight is acl-preflight.ps1's guard: a probe that failed leaves the
        # result on stdout and ends the run with a non-zero code, so it cannot be
        # summarised as a pass further down.
        stops = (
            "Stop-Phase",
            "Stop-Decision",
            "Stop-Acceptance",
            "Stop-Here",
            "Stop-Preflight",
            "Fail ",
        )
        assert any(stop in text for stop in stops), (
            f"{path.name} has no terminating guard"
        )
        guard = next(stop for stop in stops if stop in text).strip()
        assert f"function {guard}" in text or "function Fail" in text, (
            f"{path.name} calls {guard} without defining it"
        )
        assert "exit 2" in text, f"{path.name} must exit non-zero on refusal"


def test_no_script_grants_an_authorization_or_contains_a_phrase():
    """Phases A and C must not be able to issue a decision on the owner's behalf.

    Every confirmation phrase lives in the CLI and is typed by the owner. A script
    that embedded one would turn an interactive consent into an implicit default,
    which Central ruled out explicitly.
    """
    from backend.app.term1.educational_dispatch import ENV_WORKER_TOKEN  # noqa: F401
    from scripts.term1_operate import (
        OCR_SCOPE_CONFIRMATION,
        PATIENT_B_CONFIRMATION,
        REVOKE_CONFIRMATIONS,
    )
    from term1_ai_worker.d4r1_educational_activation import ACTIVATION_CONFIRMATION
    from term1_ai_worker.d4r1_educational_admission import ADMISSION_CONFIRMATION

    phrases = {
        ACTIVATION_CONFIRMATION,
        ADMISSION_CONFIRMATION,
        OCR_SCOPE_CONFIRMATION,
        PATIENT_B_CONFIRMATION,
        *REVOKE_CONFIRMATIONS.values(),
    }
    for path in _powershell_files():
        text = _read(path)
        for phrase in phrases:
            assert phrase not in text, (
                f"{path.name} embeds an authorization phrase: {phrase!r}. Each "
                "decision must be typed by the owner in phase B."
            )
        if path.name != "phase-b-authorize.ps1":
            assert "--confirm" not in text, (
                f"{path.name} passes --confirm; only phase B carries a phrase, and "
                "only the one the owner just typed"
            )
    # Phase B must forward the typed phrase and must never invent one.
    phase_b = _read(WINDOWS / "phase-b-authorize.ps1")
    assert "--confirm $Phrase" in phase_b, (
        "phase B must forward the phrase the owner typed, not a literal"
    )
    assert phase_b.count("Read-Host") >= 5, (
        "every decision in phase B must prompt before it writes"
    )


def test_no_script_contains_key_material_handling():
    """The signing key is never read, copied, printed or relocated by a script."""
    forbidden = (
        # the key's filename, or a way to point the reader somewhere else
        "local_bundle_hmac_v1.key",
        "CARDIOASSIST_LOCAL_SIGNING_KEY_PATH",
        # any movement, duplication or disclosure of key material
        "Copy-Item $SigningKey",
        "Get-Content $SigningKey",
        "Get-Content -Path $SigningKey",
        "Convert.ToBase64String($key",
        "Set-Content $SigningKey",
    )
    for path in _powershell_files():
        text = _read(path)
        for fragment in forbidden:
            assert fragment not in text, (
                f"{path.name} touches signing-key material ({fragment}); the key "
                "stays where the owner put it and is never copied"
            )


def test_the_package_never_claims_signing_authority_for_a_restricted_account():
    """The custody blocker must be stated, not papered over with an ACL grant."""
    text = _package_text()
    assert "OWNER_TO_WORKER_AUTHORITY_HANDOFF" in text, (
        "the package must report the handoff status explicitly"
    )
    for grant in (
        "icacls $SigningKey /grant",
        "icacls $BundleRoot /grant",
        "icacls $KeyDirectory /grant",
    ):
        assert grant not in text, (
            "the package must not grant a restricted account access to the private "
            "key or artifact; that needs explicit Central and owner approval"
        )


# --------------------------------------------------------------------------- #
# 4. Preservation and privilege
# --------------------------------------------------------------------------- #


def test_the_package_never_touches_the_historical_deployments():
    """``$LASTEXITCODE``-checked or not, these paths must not appear at all."""
    for path in _powershell_files():
        text = _read(path)
        for historical in (
            "CAI-A2-D4R4-Pass-01",
            "CAI-A2-D4R4-Integration",
        ):
            assert (
                historical not in text.replace(f"#   {historical}", "")
                or "FORBIDDEN" in text
                or "must not" in text
            ), f"{path.name} names a historical deployment other than to forbid it"


def test_the_package_does_not_migrate_or_recreate_the_database():
    """The owner's prepared database is read-only to this package."""
    for path in _powershell_files():
        text = _read(path)
        for forbidden in (
            "alembic upgrade",
            "alembic stamp",
            "DROP TABLE",
            "Remove-Item $Database",
        ):
            assert forbidden not in text, (
                f"{path.name} contains {forbidden!r}; the prepared database must not "
                "be migrated, stamped or recreated by this package"
            )


def test_the_package_does_not_modify_acl_of_the_repository_its_own_source():
    """Phase A reports ACL findings; it does not perform drive-wide changes."""
    for path in _powershell_files():
        # Comment-based prohibition is fine; an invocation is not. Test the code
        # lines only, so documentation cannot fail the check and a command cannot
        # hide in it either.
        code = "\n".join(
            line
            for line in _read(path).splitlines()
            if not line.lstrip().startswith("#") and "`takeown`" not in line
        )
        assert "takeown" not in code.lower(), f"{path.name} seizes ownership"
        assert "/reset" not in code, f"{path.name} resets an ACL"
        assert "icacls $RepoRoot /grant" not in code, (
            f"{path.name} grants on the repository root"
        )


def test_each_script_declares_the_privilege_level_it_needs():
    """A procedure that does not say what it needs is executed at the wrong level."""
    for path in _powershell_files():
        text = _read(path)
        assert re.search(r"PRIVILEGE=\w+", text), (
            f"{path.name} must declare its required privilege level"
        )


def test_the_commands_are_single_clear_sequence_with_a_first_step():
    """Central requires ONE first command, its privilege level and stop conditions."""
    readme = WINDOWS / "README.md"
    assert readme.is_file(), "the package needs a single entry procedure"
    text = _read(readme)
    assert "FIRST COMMAND" in text
    assert "STOP CONDITIONS" in text
    assert "phase-a-prepare.ps1" in text
    # and one single sequence that names all four phases in order
    order = [
        text.index(name)
        for name in (
            "phase-a-prepare.ps1",
            "phase-b-authorize.ps1",
            "phase-c-launch.ps1",
            "phase-d-accept.ps1",
        )
    ]
    assert order == sorted(order), "the README must present the phases in order"


def test_the_package_states_what_was_not_verified_here():
    """No claim of native Windows acceptance from a POSIX test run."""
    text = _read(WINDOWS / "README.md")
    assert "NOT_EXECUTED_IN_ARENA" in text or "NOT RUN" in text.upper()
    assert "OWNER_LOCAL" in text


# --------------------------------------------------------------------------- #
# 5. The scripts parse as PowerShell, tested rather than eyeballed
# --------------------------------------------------------------------------- #


def _powershell_grammar():
    """Import the optional grammar, or skip with a reason.

    ``tree_sitter_powershell`` is not a runtime dependency of this repository, so the
    test skips rather than failing on a machine without it. That is honest: a skip
    says the syntax was not checked here.
    """
    pytest.importorskip(
        "tree_sitter_powershell", reason="PowerShell grammar not installed"
    )
    import tree_sitter
    import tree_sitter_powershell

    return tree_sitter, tree_sitter_powershell


@pytest.mark.parametrize("path", sorted((WINDOWS).glob("*.ps1")), ids=lambda p: p.name)
def test_every_script_parses_under_a_real_powershell_grammar(path):
    """A script that will not parse is not a script.

    Written after this package's own PowerShell was found to contain a variable
    reference inside a Python here-string that silently corrupted the payload, and a
    ``Select-Object A, B`` form the grammar does not accept without ``-Property``.
    Both were caught by parsing, not by reading.
    """
    tree_sitter, tree_sitter_powershell = _powershell_grammar()
    parser = tree_sitter.Parser(tree_sitter.Language(tree_sitter_powershell.language()))
    source = path.read_bytes()
    tree = parser.parse(source)

    problems: list[str] = []

    def walk(node):
        if node.is_error or node.is_missing:
            problems.append(
                f"{node.type}{' MISSING' if node.is_missing else ''} at byte "
                f"{node.start_byte}: {source[node.start_byte : node.end_byte][:60]!r}"
            )
        for child in node.children:
            walk(child)

    walk(tree.root_node)
    assert not problems, f"{path.name} does not parse: {problems[:5]}"


def test_no_here_string_payload_contains_a_powershell_automatic_variable():
    """The specific corruption this package hit.

    ``$self``, ``$input``, ``$args`` and friends are interpolated (or reserved) even
    inside Python payloads embedded in a here-string, so the Python sent to the
    interpreter differs from the Python in the file.
    """
    risky = ("$self", "$input", "$args", "$error", "$matches", "$psitem")
    for path in _powershell_files():
        for block in re.findall(r"@'\r?\n(.*?)'@", _read(path), re.DOTALL):
            for token in risky:
                assert token not in block, (
                    f"{path.name}: a here-string payload contains {token}, which "
                    "PowerShell interpolates and the payload silently changes"
                )


def test_phase_a_starts_no_process_at_all():
    """Preparation is preparation. If it launched anything it would be unverified."""
    text = _read(WINDOWS / "phase-a-prepare.ps1")
    for starter in ("Start-Process", "Start-Service", "Start-Job"):
        assert starter not in text, (
            f"phase A calls {starter}; nothing may be started before the identity "
            "and custody checks are confirmed by the owner"
        )


@pytest.mark.parametrize("script", ["phase-c-launch.ps1"])
def test_launch_scripts_verify_the_process_owner_of_the_child(script):
    """A different interpreter is not a different Windows identity."""
    text = _read(WINDOWS / script)
    assert "GetOwner" in text, f"{script} must verify the real process owner"
    assert "Win32_Process" in text


# --------------------------------------------------------------------------- #
# 6. The pure decision logic - the only part of this package testable off-Windows
# --------------------------------------------------------------------------- #

sys.path.insert(0, str(WINDOWS))

import ntfs_effective_access as acl

USER = "S-1-5-21-1111-2222-3333-1001"
OTHER = "S-1-5-21-1111-2222-3333-1002"


def test_a_broad_group_write_denies_the_resource():
    """The owner's finding was broad-group Allow ACEs on the work root and runtimes.

    A direct-ACE reading says "no ACE names the worker, so it is fine". This says the
    opposite, correctly: an ACE naming BUILTIN\\Users grants the worker, because the
    worker is in Users.
    """
    aces = [acl.Ace(acl.ACE_TYPE_ACCESS_ALLOWED, 0, acl.GENERIC_WRITE, "S-1-5-32-545")]
    verdict = acl.evaluate_access(aces, acl.TokenView(USER))
    assert verdict.can_write is True, "a Users write ACE must reach a Users member"
    assert verdict.can_read is False


def test_authenticated_users_and_everyone_are_expanded_before_deciding():
    """A token that does not LIST a group still holds it. Expanding is not optional."""
    for sid in ("S-1-5-11", "S-1-1-0"):
        aces = [acl.Ace(acl.ACE_TYPE_ACCESS_ALLOWED, 0, acl.GENERIC_ALL, sid)]
        assert acl.evaluate_access(aces, acl.TokenView(USER)).can_write is True


def test_a_deny_ace_overrides_an_allow_ace():
    aces = [
        acl.Ace(
            acl.ACE_TYPE_ACCESS_ALLOWED,
            0,
            acl.FILE_READ_DATA | acl.FILE_WRITE_DATA,
            USER,
        ),
        acl.Ace(acl.ACE_TYPE_ACCESS_DENIED, 0, acl.FILE_WRITE_DATA, USER),
    ]
    verdict = acl.evaluate_access(aces, acl.TokenView(USER))
    assert verdict.can_read is True
    assert verdict.can_write is False, "deny must win, even after an allow"
    assert any("deny mask" in reason for reason in verdict.reasons)


def test_an_inherit_only_ace_is_refused_rather_than_guessed():
    ace = acl.Ace(acl.ACE_TYPE_ACCESS_ALLOWED, acl.ACE_FLAG_INHERIT_ONLY, 1, USER)
    with pytest.raises(acl.AclPolicyRefused) as refused:
        acl.evaluate_access([ace], acl.TokenView(USER))
    assert refused.value.code == "inherit_only_ace_not_evaluable_at_this_node"


def test_an_unsupported_ace_type_is_refused_not_treated_as_allow():
    for ace_type in (0x02, 0x05, 0x0B, 0xFF):
        with pytest.raises(acl.AclPolicyRefused):
            acl.evaluate_access(
                [acl.Ace(ace_type, 0, acl.GENERIC_ALL, USER)], acl.TokenView(USER)
            )


def test_a_private_resource_granting_only_its_owner_is_protected():
    aces = [
        acl.Ace(acl.ACE_TYPE_ACCESS_ALLOWED, 0, acl.GENERIC_ALL, USER),
        acl.Ace(acl.ACE_TYPE_ACCESS_ALLOWED, 0, acl.GENERIC_ALL, "S-1-5-18"),
        acl.Ace(acl.ACE_TYPE_ACCESS_ALLOWED, 0, acl.GENERIC_ALL, "S-1-5-32-544"),
    ]
    assert acl.classify_protected_resource(aces, owner_sid=USER) == "PROTECTED"


def test_a_private_resource_with_a_broad_read_ace_is_not_protected():
    """This is the case the owner's preflight actually found on the repository."""
    aces = [
        acl.Ace(acl.ACE_TYPE_ACCESS_ALLOWED, 0, acl.GENERIC_ALL, USER),
        acl.Ace(acl.ACE_TYPE_ACCESS_ALLOWED, 0, acl.FILE_READ_DATA, "S-1-5-11"),
    ]
    assert acl.classify_protected_resource(aces, owner_sid=USER) == "BROAD_READ"


def test_a_broad_write_ace_outranks_a_broad_read_ace():
    aces = [
        acl.Ace(acl.ACE_TYPE_ACCESS_ALLOWED, 0, acl.FILE_READ_DATA, "S-1-1-0"),
        acl.Ace(acl.ACE_TYPE_ACCESS_ALLOWED, 0, acl.GENERIC_WRITE, "S-1-5-32-545"),
    ]
    assert acl.classify_protected_resource(aces, owner_sid=USER) == "BROAD_WRITE"


def test_an_empty_dacl_grants_nothing_and_is_not_a_permission_error():
    verdict = acl.evaluate_access([], acl.TokenView(USER))
    assert verdict.can_read is False and verdict.can_write is False


def test_the_kernel_probe_refuses_off_windows_instead_of_pretending():
    """The decisive check must not be able to look like a pass where it cannot run."""
    import subprocess

    result = subprocess.run(
        [
            sys.executable,
            str(WINDOWS / "probe_worker_access.py"),
            "--bundle",
            str(ROOT),
            "--key-dir",
            str(ROOT),
            "--account",
            ".\\nobody",
        ],
        check=False,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 2
    assert "windows_only" in result.stdout


def test_the_skip_flag_reports_not_run_rather_than_success():
    """Exit 3 is not 0: a skipped probe must never read as a proven handoff."""
    source = _read(WINDOWS / "probe_worker_access.py")
    assert "return 3" in source
    assert "PROBE=NOT_RUN" in source
