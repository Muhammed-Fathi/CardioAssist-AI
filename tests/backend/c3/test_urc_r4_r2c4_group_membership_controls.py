"""R4-R2C-4: native Windows local group membership, checked as a decision table.

The owner's Phase A stopped at:

    PropertyNotFoundStrict: The property 'SID' cannot be found on this object.

on

    $members = Get-LocalGroupMember -Group $g.Name -ErrorAction SilentlyContinue
    if ($members.SID.Value -contains $RoleSids[$role]) { $g.Name }

Under ``Set-StrictMode -Version Latest`` that is what an EMPTY group looks like: the cmdlet
outputs nothing, ``$members`` is ``$null``, and ``$null.SID`` throws. The same one-liner had
two more defects that the run never reached -- ``SilentlyContinue`` made a FAILED query
indistinguishable from an empty group, and "Administrators" is a localized display name that
never matches on a non-English Windows.

These controls are FALSIFIERS: each is written so the pre-correction text fails it. They
assert on what the scripts DO -- comments are stripped first, because the correction's own
comments quote the code they replaced.

Evidence labels are honest: nothing here executes PowerShell. ``parsed`` means the script's
structure was examined; ``executed`` means a Python model of the tri-state contract ran. No
control here is a claim about native Windows behaviour, which remains
``OWNER_LOCAL_REQUIRED``.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PACKAGE = ROOT / "delivery" / "term1-dashboard" / "windows"

SCRIPTS = ("phase-a-prepare.ps1", "provision-dashboard-account.ps1")


def _read(name: str) -> str:
    return (PACKAGE / name).read_text(encoding="utf-8")


def _code(name: str) -> str:
    """A script with its comments removed.

    The correction quotes the construct it replaced inside its own comments, so a control
    that did not strip them would pass on the OLD script -- or, worse, fail on the new one.
    """
    text = re.sub(r"<#.*?#>", "", _read(name), flags=re.DOTALL)
    lines = []
    for line in text.splitlines():
        if line.lstrip().startswith("#"):
            continue
        if " #" in line:
            line = line.split(" #", 1)[0]
        lines.append(line)
    return "\n".join(lines)


def _member_helper(name: str) -> str:
    """The body of ``Get-GroupMemberSids`` from a script."""
    code = _code(name)
    assert "function Get-GroupMemberSids" in code, (
        f"{name} has no validated membership reader: the raw ``$members.SID.Value`` "
        "one-liner that crashed on an empty group is still in place"
    )
    start = code.index("function Get-GroupMemberSids")
    end = code.index("\n}", start) + 2
    return code[start:end]


# --------------------------------------------------------------------------- #
# The contract, modelled executably
# --------------------------------------------------------------------------- #

def _membership(members):
    """Model the tri-state answer the helper must produce.

    ``None`` here stands for "the query could not run"; an empty list is a real answer.
    """
    if members is None:
        return {"ok": False, "sids": [], "error": "query failed"}
    sids = []
    for member in members:
        if member is None:
            # A member without a readable SID makes the whole answer unknown: a partial
            # list that happens to omit the role is the false negative being removed.
            return {"ok": False, "sids": [], "error": "unreadable member SID"}
        sids.append(member)
    return {"ok": True, "sids": sids, "error": None}


def test_the_tri_state_distinguishes_an_empty_group_from_an_unanswered_query():
    """EXECUTED (model). The distinction the old one-liner destroyed.

    ``$null`` and ``@()`` both looked like "not a member", so a denied query silently
    cleared a role instead of stopping the phase.
    """
    role = "S-1-5-21-1-2-3-1001"

    empty = _membership([])
    assert empty["ok"] is True, "an empty group is a successful query"
    assert empty["sids"] == []
    assert role not in empty["sids"], "nobody is in an empty group"

    single = _membership(["S-1-5-21-1-2-3-2002"])
    assert single["ok"] is True
    assert role not in single["sids"], "a singleton must be inspected, not skipped"

    many = _membership(["S-1-5-21-9", role, "S-1-5-32-544"])
    assert many["ok"] is True
    assert role in many["sids"], "every member's SID must be considered"

    failed = _membership(None)
    assert failed["ok"] is False
    assert failed["sids"] == []
    assert failed["ok"] is not empty["ok"], "a failed query is NOT an empty group"

    partial = _membership(["S-1-5-21-9", None])
    assert partial["ok"] is False, "an unreadable member makes the answer unknown"


# --------------------------------------------------------------------------- #
# Empty, singleton and multiple members
# --------------------------------------------------------------------------- #

def test_an_empty_group_does_not_crash_and_is_not_treated_as_failure():
    """PARSED. The crash site. An empty group must be an EMPTY ARRAY, never $null, and the
    helper must return success for it rather than an unknown."""
    for script in SCRIPTS:
        code = _code(script)
        # The crashing expression is gone from the script entirely.
        assert "$members.SID.Value" not in code, (
            f"{script} still reads .SID off a collection that is $null for an empty group"
        )
        helper = _member_helper(script)
        # @() materializes the cmdlet output, which is what removes the $null case.
        assert "@(Get-LocalGroupMember" in helper, script
        # The empty-success path is explicit.
        assert "Ok = $true" in helper, script


def test_a_single_member_is_extracted_without_special_casing():
    """PARSED. A one-member group is a scalar in PowerShell; the old ``$members.SID``
    worked only by accident for that shape and not at all for the empty one."""
    for script in SCRIPTS:
        helper = _member_helper(script)
        assert "foreach ($member in $members)" in helper, script
        assert "$member.SID.Value" in helper, script


def test_multiple_members_are_all_considered():
    """PARSED. Membership must be a set test over every member's SID, not `[0]` or a
    first-match short circuit."""
    for script in SCRIPTS:
        code = _code(script)
        assert "$sids.Add($value)" in code, script
        assert "$result.Sids = $sids.ToArray()" in code, script
        assert "-contains $roleSid" in code or "-contains $existing.SID.Value" in code, script
        assert "[0]" not in code.split("function Get-GroupMemberSids")[1].split("\n}")[0], script


def test_an_unreadable_member_or_query_fails_closed():
    """PARSED. Neither an enumeration error nor an unreadable member may be reported as
    non-membership. Both must be recorded as unknown and stop the phase."""
    for script in SCRIPTS:
        code = _code(script)
        # No membership query is silenced anywhere in the script: an honoured error must
        # be visible, or it becomes evidence of non-membership.
        assert not re.search(
            r"Get-LocalGroupMember[^\n]*SilentlyContinue", code
        ), f"{script} still silences a membership query"
        helper = _member_helper(script)
        assert "SilentlyContinue" not in helper, script
        assert "-ErrorAction Stop" in helper, script
        # Failure returns Ok = $false rather than an empty list.
        assert "Ok = $false" in helper, script
        assert "$result.Error = $_.Exception.Message" in helper, script

    phase_a = _code("phase-a-prepare.ps1")
    # Unknown membership blocks the phase; it does not clear the role.
    assert '"group_membership_unreadable"' in phase_a
    assert '"local_group_enumeration_failed"' in phase_a
    # Both branches are non-membership-free: they never fall through to "not a member".
    assert "continue" in phase_a


def test_administrators_is_identified_by_its_stable_sid():
    """PARSED. "Administrators" is localized. On a German or French Windows the old
    containment test never matched, so the administrator blocker never fired."""
    for script in SCRIPTS:
        code = _code(script)
        assert '$AdministratorsSid = "S-1-5-32-544"' in code, script
        # The comparison is on the SID, never the display name.
        assert "-contains \"Administrators\"" not in code, script
        assert "$groupSid -eq $AdministratorsSid" in code, script


def test_the_administrator_blocker_still_stops_the_phase():
    """PARSED. The corrected detection must still be fatal -- a rewrite that only renamed
    the test would be a regression in the opposite direction."""
    phase_a = _code("phase-a-prepare.ps1")
    assert '"role_is_administrator"' in phase_a
    assert 'Stop-Phase "identity_membership"' in phase_a
    # And the dashboard report still refuses the identity.
    dashboard = _code("provision-dashboard-account.ps1")
    assert "DASHBOARD_IDENTITY=NOT_ACCEPTABLE" in dashboard
    assert "exit 2" in dashboard


def test_membership_is_established_before_the_phase_decides():
    """PARSED. Membership is checked after identity discovery and before the ops root is
    created, so a role that defeats isolation is refused before anything is provisioned."""
    code = _code("phase-a-prepare.ps1")
    helper = code.index("function Get-GroupMemberSids")
    membership = code.index("Get-GroupMemberSids -GroupName")
    stop = code.index('Stop-Phase "identity_membership"')
    # The provisioning commands moved into acl-provisioning.ps1 so the preflight can run
    # the same ones; the first ops-root provision is still the point that must come last.
    ops_root_acl = code.index("Set-PrivateResourceAcl -Path $OpsRoot")
    assert helper < membership < stop < ops_root_acl, (
        "membership must be decided before the ops root is provisioned"
    )
