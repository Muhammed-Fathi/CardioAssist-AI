"""TEST-ONLY fabricated empirical boundaries. NOT part of the production interface.

OPR-01-R2/F02 removed ``_substitute_test_boundary`` and ``_substitute_boundary`` from
``term1_ai_worker.operational_interface``: after an operational-boundary refusal the
production interface now refuses, with no fallback of any kind. The fabricated domain is
still a legitimate thing to exercise -- the review-signing, issuance-key-identity and
deterministic-verification obligations never touch artifact bytes -- but the code that
builds it belongs HERE, where it is imported only by tests, and where it cannot be
reached from ``interface.main``.

Why the change is a correction and not a relocation:

* in production, the helper turned a refusal into a *different* domain and continued,
  which is precisely the "fallback to test-only authority" Central rejected;
* a test that wants the fabricated domain now says so in code, by passing the object in.
  The command line has no argument that can ask for it, so an operator cannot.

The helper keeps the two guards the production version had, because they are properties
of the fabricated domain itself: it refuses to describe the ratified ORIGINAL artifact,
and it requires the operational install to have happened.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from term1_ai_worker import empirical_authority as authority
from term1_ai_worker import empirical_candidate as candidate
from term1_ai_worker import operational_interface as interface

#: The disclosure every report using the fabricated domain carries.
TEST_ONLY_BOUNDARY_SOURCE = (
    "SUBSTITUTION: test-only boundary over the approved store's role keys and the "
    "caller-supplied producer HMAC key. Used ONLY to reach obligations that do not "
    "touch artifact bytes (review signing, issuance key identity, deterministic "
    "verification), because the operational boundary is hard-wired to the ratified "
    "original artifact, whose bytes this checkpoint may not read. It can never "
    "authorize an execution: ``authorize`` and ``execute`` always use the installed "
    "operational boundary.")


def fabricated_boundary(*, root: Path, producer_hmac_key: bytes,
                        anchor: Mapping[str, Any]) -> Any:
    """Build the TEST-ONLY boundary over the approved store's role keys."""
    loaded = authority.load_operational_authority(root=Path(root))
    interface.verify_against_trust_anchor(authority=loaded, anchor=anchor)
    keys = {name: bytes.fromhex(loaded.anchor_store[name])
            for name, _role in authority.OPERATIONAL_PUBLIC_KEYS}
    identity = dict(anchor["artifact_identity"])
    if identity == dict(candidate.ORIGINAL_ARTIFACT):
        # never let the substitute describe the owner's artifact: if the approval named
        # the original, this helper refuses rather than standing in for authority over it
        raise interface.InterfaceRefusal(interface.REFUSAL_NOT_AUTHORIZED,
                                         "substitute_on_original_artifact")
    # the operational install still has to have happened: the substitute stands in for
    # WHERE the gate reads its role keys, not for the gate's existence
    authority.installed_operational_report()
    return candidate.provision_boundary(
        producer_hmac_key=bytes(producer_hmac_key),
        execution_authorization_public=keys["execution_authorization_public"],
        evidence_issuance_public=keys["evidence_issuance_public"],
        review_public=keys["review_public"],
        deployment_id=str(anchor["deployment_id"]),
        commit=str(anchor["commit"]), tree=str(anchor["tree"]),
        state_dir=Path(str(anchor["state_dir"])), owner_id=str(anchor["owner_id"]),
        reviewer_id=str(anchor["reviewer_id"]), test_only=True,
        target_identity=identity)


def fabricated_boundary_from_files(*, root: Path, producer_key_file: Path,
                                   anchor_file: Path) -> Any:
    """The CLI-shaped entry: same two observable guards, from the owner's own files."""
    anchor = json.loads(Path(anchor_file).read_text(encoding="utf-8"))
    material = Path(producer_key_file).read_bytes()
    if not 1 <= len(material) <= 4096:
        raise interface.InterfaceRefusal(interface.REFUSAL_PREREQUISITE,
                                         f"size:{Path(producer_key_file).name}")
    return fabricated_boundary(root=Path(root), producer_hmac_key=material,
                               anchor=anchor)
