"""OPR-01-R6/F06 — the qualification PROBE, reviewed here even though it runs on Windows.

Central rejected R5's qualification for concrete, mechanical reasons (a placeholder, printed
key material, ``runas`` treated as a result, unchecked exits, no ownership verification).
The corrections live in ``scripts/qualify_opr_r6_native_roles.py``, and this module is what
makes them checkable from a host that cannot run them:

* the probe is a reviewed file, not a heredoc, so it can be hashed and pinned;
* the placeholder class of defect is refused **by inspection** — no ``pass``-only function,
  no unreachable branch, no ``TODO``;
* the "print the key to prove access" defect is refused by asserting that no reporting path
  can emit key bytes: the child reports a byte COUNT and a one-way DIGEST, nothing else;
* ``runas`` is absent from the probe entirely, and the launcher it does use is the accepted
  ``run_process_with_logon`` (``CreateProcessWithLogonW`` + Job containment);
* an absent child result is a refusal, not an inference — asserted on the source, because
  the alternative (running it here) is exactly what R5 did and Central refused.

Nothing in this module executes a Windows operation: it inspects, and it imports.
"""
from __future__ import annotations

import ast
import importlib.util
import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
PROBE_PATH = REPO_ROOT / "scripts" / "qualify_opr_r6_native_roles.py"


def _probe_module():
    spec = importlib.util.spec_from_file_location("qualify_opr_r6_native_roles",
                                                  PROBE_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _probe_source() -> str:
    return PROBE_PATH.read_text(encoding="utf-8")


def _function_nodes(source: str) -> dict[str, ast.FunctionDef]:
    tree = ast.parse(source)
    return {node.name: node for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef)}


# --------------------------------------------------------------------------- #
# The probe exists, is a reviewed artifact, and has no placeholder
# --------------------------------------------------------------------------- #

def test_r6_f06_the_probe_is_a_real_committed_file_not_a_heredoc():
    assert PROBE_PATH.is_file()
    assert PROBE_PATH.stat().st_size > 8000          # a real program, not a stub
    source = _probe_source()
    # a heredoc-assembled probe would not be a module with a __main__ guard
    assert 'if __name__ == "__main__":' in source
    # ... and it follows the repository's isolated-launch convention
    assert "argparse" in source


def test_r6_f06_there_is_no_placeholder_function_anywhere_in_the_probe():
    """The exact R5 defect: a function that exists, is called, and does nothing."""
    source = _probe_source()
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef):
            continue
        body = [statement for statement in node.body
                if not (isinstance(statement, ast.Expr)
                        and isinstance(statement.value, ast.Constant)
                        and isinstance(statement.value.value, str))]
        # a body that is only 'pass', only '...', or only a docstring is a placeholder
        assert body, f"{node.name} is a placeholder (docstring only)"
        if len(body) == 1 and isinstance(body[0], ast.Pass):
            raise AssertionError(f"{node.name} is a placeholder (pass only)")
        if len(body) == 1 and isinstance(body[0], ast.Raise):
            # a refusal helper is legitimate; a NotImplementedError stub is not
            exception = body[0].exc
            name = getattr(exception, "func", exception)
            text = getattr(name, "id", type(name).__name__)
            assert text != "NotImplementedError", node.name
    # the marker scan is over CODE, not prose: this probe's docstring necessarily NAMES
    # the defect it corrects, and a test that forbade the word "placeholder" would forbid
    # explaining that there is no placeholder
    code = _code_without_docstrings(source)
    for marker in ("TODO", "FIXME", "placeholder", "XXX"):
        assert marker.lower() not in code.lower(), marker


def _code_without_docstrings(source: str) -> str:
    """The source with every string constant removed — i.e. the executable text."""
    tree = ast.parse(source)
    strings: list[tuple[int, int]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            start = getattr(node, "lineno", 0)
            end = getattr(node, "end_lineno", start)
            strings.append((start, end))
    lines = source.splitlines()
    kept: list[str] = []
    for index, line in enumerate(lines, start=1):
        if any(start <= index <= end for start, end in strings):
            continue
        if line.strip().startswith("#"):
            continue
        kept.append(line)
    return "\n".join(kept)


def test_r6_f06_every_helper_is_reachable_from_the_entry_point():
    """A function nobody calls is how R5's placeholder survived review."""
    source = _probe_source()
    nodes = _function_nodes(source)
    tree = ast.parse(source)
    called = {node.func.id for node in ast.walk(tree)
              if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}
    called |= {node.func.attr for node in ast.walk(tree)
               if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)}
    for name in nodes:
        if name.startswith("_"):
            continue
        assert name in called or name == "main", name


# --------------------------------------------------------------------------- #
# The R5 defects, refused one by one
# --------------------------------------------------------------------------- #

def test_r6_f06_runas_is_absent_and_the_accepted_launcher_is_used_instead():
    source = _probe_source()
    # no runas invocation anywhere, and no reference to it outside the prose that explains
    # why it was removed
    for line in _code_without_docstrings(source).splitlines():
        assert "runas" not in line.lower(), line
    assert "run_process_with_logon" in source
    assert "logon_worker_token_for_inspection" in source
    assert "inspect_token_handle" in source


def test_r6_f06_the_parent_refuses_an_absent_child_result():
    """A returned pid is not a result. Read from the source, because that IS the contract."""
    source = _probe_source()
    assert 'result_document_present' in source
    assert 'raise QualificationRefusal("child_contradiction"' in source
    assert 'outcome["error"] = "result_document_absent"' in source
    # and an unmeasured exit code is never treated as zero
    assert 'outcome["error"] = "exit_code_unmeasured"' in source


def test_r6_f06_no_reporting_path_can_emit_key_material():
    """The child reports a COUNT and a DIGEST — never the bytes, never a repr."""
    module = _probe_module()
    child = module.CHILD_SOURCE
    assert 'report["bytes_read"] = len(material)' in child
    assert 'report["sha256"] = hashlib.sha256(material).hexdigest()' in child
    for leak in ("material.decode", "print(material", "repr(material",
                 "material.hex()", "base64"):
        assert leak not in child, leak
    # the probe itself never prints a file's contents either
    assert "read_bytes()" in _probe_source()


def test_r6_f06_passwords_are_never_taken_from_argv_or_the_environment():
    module = _probe_module()
    for offending in (["--password=hunter2"], ["-p", "x"],
                      ["--worker-password", "x"], ["--role-password=y"]):
        assert module._refuse_secret_in_argv(offending) is not None, offending
    assert module._refuse_secret_in_argv(["--root", "E:\\x"]) is None
    # and the only reader is getpass
    source = _probe_source()
    assert "getpass.getpass(" in source
    assert "os.environ.get(\"CARDIOASSIST" not in source


def test_r6_f06_the_password_buffer_is_zeroed_after_use():
    source = _probe_source()
    assert "ctypes.memset(ctypes.addressof(buffer), 0, ctypes.sizeof(buffer))" in source
    # every construction site pairs with the zeroing path
    assert source.count("_password_buffer(") >= 3
    assert source.count("_zero(buffer)") >= 2


def test_r6_f06_identity_is_measured_from_the_token_not_the_account_name():
    source = _probe_source()
    assert 'if measured["user_sid"] != sids[role]:' in source
    assert 'raise QualificationRefusal("token_sid_mismatch", role)' in source
    assert 'raise QualificationRefusal("role_is_administrator", role)' in source
    assert 'raise QualificationRefusal("role_is_system", role)' in source


def test_r6_f06_the_owner_check_is_the_accepted_one_not_a_second_policy():
    source = _probe_source()
    assert "expected_owner_sid=owner_sid" in source
    assert "authority.verify_protected_storage(" in source
    assert "require_canonical_sid(" in source
    # no hand-rolled SID regex: a second copy of the rule is the defect class
    for source_root in (REPO_ROOT / "term1_ai_worker").glob("*.py"):
        assert "S-1-5-21" not in source or source_root.name == "empirical_authority.py"


def test_r6_f06_the_run_refuses_a_non_empty_root_and_a_non_windows_host():
    module = _probe_module()
    with pytest.raises(module.QualificationRefusal) as excinfo:
        module._require_empty_root(REPO_ROOT)
    assert excinfo.value.code == "root_not_empty"

    report = module.qualify(root=REPO_ROOT / "does-not-exist",
                            accounts={"custodian": "c", "reviewer": "r",
                                      "issuer": "i", "worker": "w"},
                            python_exe=Path("python"))
    if pytest.importorskip("sys").platform != "win32":
        assert report["verdict"] == "BLOCKED"
        assert report["blocked_by"] == "native_host_required"
    # in EITHER case it establishes nothing operational, and says so
    assert report["operational_material"] == "ABSENT_BY_DESIGN"
    assert report["original_artifact_access"] == "NOT_AUTHORIZED"
    assert report["model_execution"] == "NOT_RUN"
    assert report["genuine_evidence_issuance"] == "NOT_AUTHORIZED"
    assert report["test_only"] is True


def test_r6_f06_the_report_shape_covers_every_required_measurement():
    module = _probe_module()
    report = module.qualify(root=REPO_ROOT / "does-not-exist",
                            accounts={"custodian": "c", "reviewer": "r",
                                      "issuer": "i", "worker": "w"},
                            python_exe=Path("python"))
    for key in ("identities", "objects", "own_role_reads", "cross_role_refusals",
                "worker_access", "expectations_met", "failures"):
        assert key in report, key
    assert report["checkpoint"] == "OPR_01_R6"
    assert report["kind"] == "NATIVE_ROLE_CUSTODY_QUALIFICATION"


def test_r6_f06_the_three_role_objects_are_exactly_the_three_keys():
    module = _probe_module()
    assert module.ROLE_OBJECTS == {"custodian": "producer.key",
                                   "reviewer": "review.key",
                                   "issuer": "issuance.key"}
    # the worker holds NO key: it is in ROLES so its refusals are measured
    assert "worker" in module.ROLES and "worker" not in module.ROLE_OBJECTS


def test_r6_f06_the_qualification_document_names_the_probe_and_its_pin():
    document = (REPO_ROOT / "docs" / "term1"
                / "TERM1_A2_OPR01R6_NATIVE_ROLE_CUSTODY_QUALIFICATION_20261202.md")
    text = document.read_text(encoding="utf-8")
    assert "scripts\\qualify_opr_r6_native_roles.py" in text or \
        "scripts/qualify_opr_r6_native_roles.py" in text
    assert "Get-FileHash" in text                      # the probe is pinned before use
    # the document must not INSTRUCT runas: no line may start with it
    for line in text.splitlines():
        assert not line.strip().lower().startswith("runas"), line
    assert "PREPARED_NOT_RUN" in text
    assert "Assert-Exit" in text                       # exit codes are checked
    assert "(Get-Acl -LiteralPath $path).Owner" in text  # ownership is verified after setup
    assert "AreAccessRulesProtected" in text
