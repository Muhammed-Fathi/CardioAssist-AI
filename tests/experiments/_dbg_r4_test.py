from tests.experiments.test_term1_a2_opr01r4_reproduce_reviewer_gap import (
    _child, _review_ready)
from tests.experiments.test_term1_a2_opr01r1_connected_owner_cli import (
    NOW, REPO, REVIEWER, workspace)  # noqa: F401


def test_dbg(workspace):
    prepared, _s = _review_ready(workspace, with_session=True)
    _code, out = _child("reviewer-r3", {
        "anchor": workspace.anchor_path, "root": workspace.root,
        "session": workspace.session, "package": prepared["request_path"],
        "expectation": prepared["verification_path"],
        "reviewer_key": workspace.reviewer_file, "reviewer_id": REVIEWER,
        "now_utc": NOW, "output": workspace.tmp / "r.json", "source_root": REPO,
        "traceback": True})
    print("\n=== CODE", out.get("code"), "DETAIL", out.get("detail"))
    import json as _j
    print("=== KEYS", sorted(out))
    print(out.get("traceback") or "NO-TRACEBACK")
