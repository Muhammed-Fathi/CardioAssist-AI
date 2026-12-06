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

#: Imports each role must NOT have: holding them would grant authority it does not own.
FORBIDDEN: dict[str, tuple[tuple[str, str], ...]] = {
    "backend": (("sklearn", "the ML stack belongs to the worker runtime only"),),
    "ocr": (
        ("sklearn", "the OCR role holds no scientific authority"),
        ("scipy", "the OCR role holds no scientific authority"),
        ("cryptography", "the OCR role does not verify deployment attestations"),
    ),
    "worker": (),
}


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


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in REQUIRED:
        print(
            f"RUNTIME_ERROR=unknown_role (expected one of {sorted(REQUIRED)})",
            file=sys.stderr,
        )
        return 2
    role = sys.argv[1]

    missing = [(name, why) for name, why in REQUIRED[role] if not _present(name)]
    leaked = [(name, why) for name, why in FORBIDDEN[role] if _present(name)]

    for name, why in missing:
        print(f"RUNTIME_MISSING={name} ({why})", file=sys.stderr)
    for name, why in leaked:
        print(f"RUNTIME_FORBIDDEN_PRESENT={name} ({why})", file=sys.stderr)

    if missing or leaked:
        return 4

    pins = {name: _version(name) for name, _why in REQUIRED[role]}
    print(f"RUNTIME_ROLE={role}")
    print(f"RUNTIME_PINS={json.dumps(pins, sort_keys=True)}")
    print(f"RUNTIME_PYTHON={sys.version.split()[0]}")
    print("RUNTIME_CLOSURE=COMPLETE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
