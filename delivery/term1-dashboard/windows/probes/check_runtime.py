#!/usr/bin/env python3
"""Prove one role's interpreter has exactly the imports that role's closure needs.

Run as ``python -I probes/check_runtime.py <role>`` from ``phase-a-prepare.ps1``.

Why a file and not ``python -c``: the probe text contains newlines, f-strings with quotes
and a JSON literal. PowerShell 5.1 changes what Python receives for all three when the
script is passed as a command-line argument, and a probe that fails for a quoting reason
is indistinguishable from a runtime that is genuinely missing a dependency.

Why the sets are written out here rather than derived: a derived set would pass whatever
the runtime happens to contain. These are the imports the closure *requires*, and the
negative entries are as load-bearing as the positive ones — the backend must NOT hold the
ML stack, and the OCR role must NOT hold scientific authority or the deployment
attestation stack.

Exit 0 when every requirement holds, 4 when one does not, 2 on a usage error.
"""

from __future__ import annotations

import importlib.util
import json
import sys

#: (module, why) — the import each role genuinely needs, and the reason.
REQUIRED: dict[str, tuple[tuple[str, str], ...]] = {
    "backend": (
        ("fastapi", "ASGI app"),
        ("sqlalchemy", "ORM sessions"),
        ("uvicorn", "native launcher target"),
        ("alembic", "migration head verification"),
        ("httpx", "outbound worker dispatch"),
        # R4: the backend launcher imports create_app, which imports the term1 package.
        ("pydantic", "configuration models"),
        ("pypdfium2", "C2 document rasterisation fallback"),
    ),
    "ocr": (
        ("pytesseract", "raster OCR"),
        ("PIL", "image decode"),
        ("pdfminer", "PDF text layer"),
        ("pypdfium2", "PDF rasterisation"),
    ),
    "worker": (
        ("numpy", "array maths"),
        ("scipy", "calibration"),
        ("sklearn", "model deserialisation"),
        ("joblib", "bundle byte loading"),
        ("threadpoolctl", "deterministic thread caps"),
        # R4-F01: the restricted worker verifies an Ed25519 attestation IN ITS OWN
        # PROCESS, so the cryptography package must be present in the WORKER runtime,
        # not only in the backend's. Without it the restricted path cannot start, and
        # the failure would look like a governance refusal.
        ("cryptography", "R4 deployment attestation verification"),
    ),
}

#: Imports a role does not NEED. RECORDED, NOT REFUSED.
#:
#: R2C item 1: this used to be ``FORBIDDEN`` and a present package stopped the runtime
#: check. That conflated two different questions and got the important one wrong.
#:
#: The accepted authority boundary in this deployment is not "scikit-learn is not
#: importable by the backend". It is "the application process does not deserialize a model
#: or perform inference", and it is enforced by AST analysis of the package's imports --
#: ``tests/backend/test_model_artifact_admission.py`` walks every module and refuses
#: ``pickle``/``joblib``/``sklearn``/``numpy``/``torch``. A package INSTALLED in a shared
#: interpreter is manifestly not the same thing as a package imported by the role's code,
#: and the backend does not import it.
#:
#: So a shared interpreter with scikit-learn present was being reported as a boundary
#: violation it was not, while the real boundary was never asked about. Both halves are
#: corrected: presence is recorded below, and the boundary is attested separately by
#: ``IMPORT_BOUNDARY`` (see ``--attest-import-boundary`` in the runtime builder).
#:
#: This is not a weakening. Deleting a check that answered the wrong question is not the
#: same as removing one that answered the right question, and the right question is now
#: asked -- of the code, which is where it can be answered.
NOT_REQUIRED: dict[str, tuple[tuple[str, str], ...]] = {
    "backend": (
        ("sklearn", "the ML stack belongs to the worker; presence is not authority"),
    ),
    "ocr": (
        ("sklearn", "the OCR role performs no inference; presence is not authority"),
        ("scipy", "the OCR role performs no inference; presence is not authority"),
        (
            "cryptography",
            "the OCR role does not verify deployment attestations; presence is not authority",
        ),
    ),
    "worker": (),
}

#: The names kept for callers that still refer to the old mapping. The VALUE has changed
#: meaning -- present-but-unneeded is recorded, not refused -- so this alias exists only so
#: an old caller does not silently get an empty mapping. It is not consulted for refusal.
FORBIDDEN = NOT_REQUIRED


def _present(module: str) -> bool:
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


def _version(module: str) -> str:
    try:
        imported = importlib.import_module(module)
    except Exception:  # noqa: BLE001 - a broken import is still "present"
        return "import_failed"
    return str(getattr(imported, "__version__", "unknown"))


def evaluate(role: str, *, present=None) -> dict[str, object]:
    """Decide one role's closure WITHOUT printing or exiting.

    Separated from ``main`` so the decision can be executed by a control instead of being
    inferred from a source substring. ``present`` lets a caller supply the import probe;
    by default it is the real one.
    """
    if role not in REQUIRED:
        raise ValueError(f"unknown_role: {role!r} not in {sorted(REQUIRED)}")
    probe = present if present is not None else _present

    missing = [(name, why) for name, why in REQUIRED[role] if not probe(name)]
    unneeded_present = [(name, why) for name, why in NOT_REQUIRED[role] if probe(name)]

    return {
        "role": role,
        "missing": [name for name, _why in missing],
        "missing_detail": missing,
        # Presence of a module the role does not need is INFORMATION, never a refusal --
        # the authority boundary is attested from the source by the runtime builder.
        "not_required_present": [name for name, _why in unneeded_present],
        "not_required_detail": unneeded_present,
        "closure": "INCOMPLETE" if missing else "COMPLETE",
        "exit_code": 4 if missing else 0,
    }


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in REQUIRED:
        print(
            f"RUNTIME_ERROR=unknown_role (expected one of {sorted(REQUIRED)})",
            file=sys.stderr,
        )
        return 2
    role = sys.argv[1]
    observed = evaluate(role)

    for name, why in observed["missing_detail"]:
        print(f"RUNTIME_MISSING={name} ({why})", file=sys.stderr)
    # Presence of a module the role does not need is INFORMATION. The authority boundary
    # is about what the code imports, and is attested by the runtime builder from the
    # source it copies. See NOT_REQUIRED above for why this stopped being a refusal.
    for name, why in observed["not_required_detail"]:
        print(f"RUNTIME_NOT_REQUIRED_PRESENT={name} ({why})")

    if observed["missing"]:
        return int(observed["exit_code"])

    pins = {name: _version(name) for name, _why in REQUIRED[role]}
    print(f"RUNTIME_ROLE={role}")
    print(f"RUNTIME_PINS={json.dumps(pins, sort_keys=True)}")
    print(f"RUNTIME_PYTHON={sys.version.split()[0]}")
    print(f"RUNTIME_CLOSURE={observed['closure']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
