"""R4-R2C-4: the custody descriptor, as a producer-consumer contract.

Phase A stopped on the owner's machine with four unclassified resources:

    BUNDLE_PARENT_ACL / BUNDLE_ACL / WORK_ROOT_ACL / DATABASE_ACL classification failed

Three defects produced that, and each one is separately reproduced here:

* the producer sent an ACE COLLECTION where the consumer expected the DESCRIPTOR --
  and the three collection sizes behaved three different ways, one of them a silent
  false PASS;
* raw JSON was carried on a native command line, where PowerShell 5.1 re-quotes it;
* the reader decoded the ACE header's ``AceSize`` as the ``AccessMask``, so every mask
  this tool ever reported was a byte count.

Most controls here are EXECUTED: ``classify_acl.py`` runs as a subprocess, and the
accepted MS-DTYP reader is driven with real ACL byte buffers. ``parsed`` controls examine
the PowerShell scripts, whose native behaviour remains ``OWNER_LOCAL_REQUIRED``.
"""

from __future__ import annotations

import json
import re
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
PACKAGE = ROOT / "delivery" / "term1-dashboard" / "windows"

sys.path.insert(0, str(PACKAGE))

import classify_acl  # noqa: E402
import describe_acl  # noqa: E402

OWNER = "S-1-5-21-1111-2222-3333-1001"
SYSTEM = "S-1-5-18"
ADMINS = "S-1-5-32-544"
EVERYONE = "S-1-1-0"


def _read(name: str) -> str:
    return (PACKAGE / name).read_text(encoding="utf-8")


def _code(name: str) -> str:
    """A script with its comments removed -- the correction quotes what it replaced."""
    text = re.sub(r"<#.*?#>", "", _read(name), flags=re.DOTALL)
    lines = []
    for line in text.splitlines():
        if line.lstrip().startswith("#"):
            continue
        if " #" in line:
            line = line.split(" #", 1)[0]
        lines.append(line)
    return "\n".join(lines)


def _classify_process(payload: bytes, *extra: str):
    return subprocess.run(
        [sys.executable, str(PACKAGE / "classify_acl.py"), *extra],
        input=payload,
        capture_output=True,
    )


def _descriptor(aces, *, present=True, is_null=False, owner=OWNER):
    return {
        "owner": owner,
        "protected": True,
        "dacl_present": present,
        "dacl_is_null": is_null,
        "aces": aces,
    }


def _ace(mask, sid, ace_type=0, flags=0):
    return {"type": ace_type, "flags": flags, "mask": mask, "sid": sid}


def _accepted_reader():
    return describe_acl._load_accepted_reader()


# --------------------------------------------------------------------------- #
# F01 -- the actual Phase A producer-consumer composition
# --------------------------------------------------------------------------- #

def test_phase_a_sends_the_descriptor_and_not_a_bare_ace_collection():
    """PARSED. The producer/consumer mismatch itself.

    Phase A sent ``$sd.aces`` -- an ACE collection -- while ``classify_acl.py`` read
    ``descriptor.get("aces")``. The types never agreed and nobody noticed, because the
    failure was reported as a generic "classification failed".
    """
    code = _code("phase-a-prepare.ps1")
    assert "acesJson" not in code, "Phase A still sends only the ACE collection"

    start = code.index("function Get-CustodyClass")
    end = code.index("\n}", start) + 2
    function = code[start:end]

    # The descriptor is not re-serialized into a sub-object anywhere in the custody path.
    assert "ConvertTo-Json" not in function, "the custody path still re-serializes a sub-object"

    # The WHOLE descriptor is piped in, and classify is called with no positional data.
    assert "$DescriptorJson | & $BackendPython" in function
    assert "& $BackendPython -I $ClassifyScript 2>&1" in function
    assert "$sd.owner" not in function, "the owner SID is still passed as an argument"


def test_phase_c_sends_the_descriptor_by_the_same_route():
    """PARSED. The Phase C call sites had the identical composition."""
    code = _code("phase-c-launch.ps1")
    assert "acesJson" not in code
    assert (
        '| & $BackendPython -I (Join-Path $PSScriptRoot "classify_acl.py") 2>&1' in code
    ), "a Phase C call site still passes the descriptor on the command line"


def test_the_consumer_reads_stdin_and_takes_no_arguments():
    """EXECUTED. The consumer side of that contract, enforced rather than assumed."""
    source = _read("classify_acl.py")
    assert "sys.stdin.buffer.read()" in source

    # An argument is refused outright: it is the transport that must not come back.
    refused = _classify_process(json.dumps(_descriptor([])).encode(), OWNER)
    assert refused.returncode == 2
    assert b"invalid_arguments" in refused.stdout


# --------------------------------------------------------------------------- #
# F01 -- empty, singleton and multiple ACE collections
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize(
    "aces, expected",
    [
        ([], "PROTECTED"),
        ([_ace(0x001F01FF, SYSTEM)], "PROTECTED"),
        ([_ace(0x001F01FF, OWNER), _ace(0x001F01FF, SYSTEM), _ace(0x001F01FF, ADMINS)], "PROTECTED"),
    ],
    ids=["empty", "singleton", "multiple"],
)
def test_every_collection_size_takes_one_code_path(aces, expected):
    """EXECUTED. The defect was shape-dependent: multiple ACEs crashed, one ACE silently
    passed. All three now reach the same decision."""
    completed = _classify_process(json.dumps(_descriptor(aces)).encode())
    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.decode().strip() == expected


@pytest.mark.parametrize("count", [0, 1, 3], ids=["empty", "singleton", "multiple"])
def test_a_bare_ace_collection_is_refused_in_every_shape(count):
    """EXECUTED. What the old producer actually sent, in all three shapes.

    On the entry revision the three shapes behaved three different ways, and two of the
    three were wrong in opposite directions:

        multiple ACEs -> AttributeError: 'list' object has no attribute 'get' -> exit 1
        ONE ACE       -> parsed as an object, "aces" absent, empty list -> PROTECTED
        no ACEs       -> the same silent PROTECTED

    So a resource carrying a single ACE -- the commonest private case -- was reported
    private without a single ACE having been examined. ``list.get`` raising was the
    *lucky* outcome.
    """
    payload = json.dumps([_ace(0x001F01FF, SYSTEM)] * count).encode()
    completed = _classify_process(payload)
    assert completed.returncode == 2, "a bare collection must never produce a verdict"
    assert completed.stdout.decode().strip() == "descriptor_is_not_an_object"


# --------------------------------------------------------------------------- #
# F02 -- transport independent of native argument quoting
# --------------------------------------------------------------------------- #

def test_the_descriptor_survives_characters_that_quoting_would_mangle():
    """EXECUTED. Braces, quotes and backslashes are exactly what a native command line
    destroys. On stdin they are just bytes."""
    descriptor = _descriptor([_ace(0x001F01FF, OWNER)])
    descriptor["note"] = 'a "quoted" {braced} \\ backslash value'
    completed = _classify_process(json.dumps(descriptor).encode())
    # The note is inert; the point is that the document parsed at all.
    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.decode().strip() == "PROTECTED"

    # And a non-ASCII payload is carried intact rather than transcoded away.
    non_ascii = _descriptor([_ace(0x001F01FF, OWNER)])
    non_ascii["note"] = "caf\u00e9 \u2014 owner-private"
    completed = _classify_process(json.dumps(non_ascii).encode("utf-8"))
    assert completed.returncode == 0, completed.stderr


# --------------------------------------------------------------------------- #
# F03 -- accurate, full-width ACE masks
# --------------------------------------------------------------------------- #

def test_ace_masks_are_the_32_bit_field_and_not_the_ace_size():
    """EXECUTED. ``<BBH`` reads AceType, AceFlags, AceSize. The mask is at offset 4.

    The old decoding used the third field, so ``0x001F01FF`` arrived as ``0x0024`` -- a
    byte count in the low sixteen bits, which looks like a mask and is not one.
    """
    from ai.filesystem_security import ParsedWindowsAce, build_windows_acl_bytes

    raw = build_windows_acl_bytes([ParsedWindowsAce(0, 0, 0x001F01FF, SYSTEM)])
    offset = 8

    misread = struct.unpack_from("<H", raw, offset + 2)[0]  # what the old code used
    assert misread != 0x001F01FF
    assert misread == 8 + len(describe_acl._load_accepted_reader().build_windows_binary_sid(SYSTEM))

    decoded = describe_acl.decode_aces(raw)
    assert decoded == [{"type": 0, "flags": 0, "mask": 0x001F01FF, "sid": SYSTEM}]


def test_a_full_width_mask_is_not_truncated():
    """EXECUTED. Every bit set, which a 16-bit read would collapse to 0xFFFF."""
    from ai.filesystem_security import ParsedWindowsAce, build_windows_acl_bytes

    raw = build_windows_acl_bytes([ParsedWindowsAce(0, 0, 0xFFFFFFFF, EVERYONE)])
    assert describe_acl.decode_aces(raw)[0]["mask"] == 0xFFFFFFFF

    # And the classifier sees a fully permissive ACE for Everyone.
    completed = _classify_process(
        json.dumps(_descriptor([_ace(0xFFFFFFFF, EVERYONE)])).encode()
    )
    assert completed.stdout.decode().strip() == "BROAD_WRITE"


def test_the_reader_is_the_accepted_one_not_another_parser():
    """PARSED. A second, incomplete Windows ACL parser is how this defect survived."""
    source = _read("describe_acl.py")
    assert "parse_windows_acl_bytes" in source
    assert 'unpack_from("<BBH"' not in source, "describe_acl decodes ACE headers by hand again"


# --------------------------------------------------------------------------- #
# Null, absent and malformed descriptors
# --------------------------------------------------------------------------- #

def test_a_null_or_absent_dacl_is_refused_not_classified():
    """EXECUTED. A NULL DACL grants Everyone full control.

    That is the opposite of private, and it has no ACEs -- so any code that reasons
    "no ACEs, therefore nothing to object to" reports it as PROTECTED.
    """
    null_dacl = _classify_process(json.dumps(_descriptor([], is_null=True)).encode())
    assert null_dacl.returncode == 2
    assert null_dacl.stdout.decode().strip() == "null_dacl_grants_full_access"

    absent = _classify_process(json.dumps(_descriptor([], present=False)).encode())
    assert absent.returncode == 2
    assert absent.stdout.decode().strip() == "absent_dacl_grants_full_access"

    # An EMPTY DACL is genuinely private: present, non-null, and denying everyone.
    empty = _classify_process(json.dumps(_descriptor([])).encode())
    assert empty.returncode == 0
    assert empty.stdout.decode().strip() == "PROTECTED"


@pytest.mark.parametrize(
    "descriptor, code",
    [
        ({"aces": []}, "descriptor_missing_owner"),
        ({"owner": OWNER, "aces": []}, "descriptor_missing_dacl_state"),
        ({"owner": OWNER, "dacl_present": True, "aces": []}, "descriptor_missing_dacl_state"),
        ({"owner": OWNER, "dacl_present": True, "dacl_is_null": False}, "descriptor_missing_ace_list"),
        (
            {
                "owner": OWNER,
                "dacl_present": True,
                "dacl_is_null": False,
                "aces": [_ace(0x1_0000_0000, OWNER)],
            },
            "descriptor_ace_mask_out_of_range",
        ),
        (
            {
                "owner": OWNER,
                "dacl_present": True,
                "dacl_is_null": False,
                "aces": [{"type": 0, "flags": 0, "mask": "0x1", "sid": OWNER}],
            },
            "descriptor_ace_mask_not_an_integer",
        ),
    ],
    ids=[
        "no-owner",
        "no-dacl-state",
        "no-null-flag",
        "no-ace-list",
        "mask-wider-than-32-bits",
        "mask-not-an-integer",
    ],
)
def test_a_descriptor_that_does_not_say_enough_is_refused(descriptor, code):
    """EXECUTED. Silence is never an answer. Each gap has its own name."""
    completed = _classify_process(json.dumps(descriptor).encode())
    assert completed.returncode == 2
    assert completed.stdout.decode().strip() == code


def test_garbage_and_unsupported_aces_do_not_become_a_passing_classification():
    """EXECUTED. Malformed JSON, truncated ACL bytes and an unsupported ACE type all end
    in a refusal -- never in PROTECTED."""
    assert _classify_process(b"{not json").returncode == 2
    assert _classify_process(b"").returncode == 2
    assert b"empty_descriptor" in _classify_process(b"  \n").stdout

    # An object ACE (type 5) is not decoded into something safe-looking: the accepted
    # reader marks it GENERIC_ALL with an unsupported principal, and the policy refuses it.
    ace = struct.pack("<BBHI", 5, 0, 8 + 8, 0x001F01FF) + bytes([1, 1, 0, 0, 0, 0, 0, 5])
    header = struct.pack("<BBHHH", 2, 0, 8 + len(ace), 1, 0)
    decoded = describe_acl.decode_aces(header + ace)
    assert decoded[0]["sid"] == "<UNSUPPORTED_ACE_TYPE>"
    refused = _classify_process(
        json.dumps(_descriptor([_ace(0x10000000, "<UNSUPPORTED_ACE_TYPE>")])).encode()
    )
    assert refused.returncode == 2
    assert refused.stdout.decode().strip() == "invalid_ace_sid"


# --------------------------------------------------------------------------- #
# Causal diagnostics
# --------------------------------------------------------------------------- #

def test_the_refusal_code_is_visible_on_both_streams():
    """EXECUTED. "classification failed" is not a diagnosis.

    Phase A captures combined output into the blocker, so the code has to be in the
    stream for the operator to see which of the four resources failed and why.
    """
    completed = _classify_process(json.dumps(_descriptor([], is_null=True)).encode())
    assert completed.returncode == 2
    assert b"null_dacl_grants_full_access" in completed.stdout
    assert b"REFUSED=null_dacl_grants_full_access" in completed.stderr


def test_phase_a_quotes_the_classifier_refusal_into_its_blocker():
    """PARSED. The captured text has to reach the blocker, or the cause is lost again."""
    code = _code("phase-a-prepare.ps1")
    start = code.index("function Get-CustodyClass")
    function = code[start : code.index("\n}", start) + 2]
    assert '"custody_classify_failed"' in function
    assert "$Label classification refused: $Class" in function
    assert "2>&1" in function, "stderr is discarded, so a refusal loses its cause"


# --------------------------------------------------------------------------- #
# The classification itself is unchanged
# --------------------------------------------------------------------------- #

def test_protected_and_broadly_accessible_resources_still_classify_as_before():
    """EXECUTED. The correction is the transport and the mask width. The POLICY is not
    reopened, and these are the three answers Phase A acts on."""
    def verdict(aces):
        return _classify_process(json.dumps(_descriptor(aces)).encode()).stdout.decode().strip()

    # Owner, SYSTEM and Administrators only: private.
    assert verdict([_ace(0x001F01FF, OWNER), _ace(0x001F01FF, SYSTEM), _ace(0x001F01FF, ADMINS)]) == "PROTECTED"
    # Everyone may read.
    assert verdict([_ace(0x00120089, EVERYONE)]) == "BROAD_READ"
    # Authenticated Users may write: the case that must stop a phase.
    assert verdict([_ace(0x00120116, "S-1-5-11")]) == "BROAD_WRITE"


# --------------------------------------------------------------------------- #
# The standalone read-only preflight
# --------------------------------------------------------------------------- #

import custody_preflight  # noqa: E402


def test_the_preflight_classifies_with_the_same_functions_phase_a_uses(monkeypatch):
    """EXECUTED. A preflight that answers differently from the phase is worse than none.

    ``_report`` calls ``describe_acl.describe`` and ``classify_acl.classify_descriptor`` --
    the same two functions Phase A's describe/classify pair runs -- so there is no second
    decision procedure to drift.
    """
    monkeypatch.setattr(
        describe_acl, "describe", lambda path: _descriptor([_ace(0x001F01FF, OWNER)])
    )
    is_private, line = custody_preflight._report("BUNDLE_ACL", r"E:\some\bundle")
    assert is_private is True
    assert line.startswith("BUNDLE_ACL=PROTECTED")
    assert "dacl_present=True" in line and "dacl_is_null=False" in line


def test_the_preflight_reports_a_refusal_and_its_cause(monkeypatch):
    """EXECUTED. A null DACL is not "no ACEs to object to"."""
    monkeypatch.setattr(
        describe_acl, "describe", lambda path: _descriptor([], is_null=True)
    )
    is_private, line = custody_preflight._report("DATABASE_ACL", r"E:\db\urc.sqlite3")
    assert is_private is False
    assert "DATABASE_ACL=REFUSED" in line
    assert "null_dacl_grants_full_access" in line


def test_the_preflight_covers_exactly_the_four_phase_a_resources():
    """PARSED. Same four labels, same order, so the two reports are comparable."""
    source = _read("custody_preflight.py")
    for label in ("BUNDLE_PARENT_ACL", "BUNDLE_ACL", "WORK_ROOT_ACL", "DATABASE_ACL"):
        assert label in source
    phase_a = _code("phase-a-prepare.ps1")
    for label in ("BUNDLE_PARENT_ACL", "BUNDLE_ACL", "WORK_ROOT_ACL", "DATABASE_ACL"):
        assert f'-Label "{label}"' in phase_a
    # And it changes nothing: no writer enters this file.
    for writer in ("open(", "SetSecurityInfo", "icacls", "New-Item", "write_text"):
        assert writer not in source, f"the preflight is not read-only: {writer}"


@pytest.mark.skipif(sys.platform == "win32", reason="off-Windows behaviour")
def test_the_preflight_refuses_off_windows():
    """EXECUTED. Exit 3 is NOT_RUN -- neither a pass nor a failure."""
    assert custody_preflight.main(
        ["custody_preflight.py", "--bundle-root", "/tmp/b", "--work-root", "/tmp", "--database", "/tmp/d"]
    ) == 3
