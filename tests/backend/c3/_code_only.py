"""Strip docstrings, comments and string literals from a Python source file.

Used by the R4 falsifying controls: an assertion that a restricted module never
touches the HMAC key must inspect *executable code*, not prose. The module has to
be able to explain what it deliberately omits, so a whole-file substring search
would forbid the documentation that makes the omission reviewable.
"""

from __future__ import annotations

import io
import tokenize
from pathlib import Path


def code_only(path: str | Path) -> str:
    """Return the source with comments, docstrings and string literals removed."""
    source = Path(path).read_text(encoding="utf-8")
    pieces: list[str] = []
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type in (
            tokenize.COMMENT,
            tokenize.STRING,
            tokenize.NL,
            tokenize.NEWLINE,
            tokenize.INDENT,
            tokenize.DEDENT,
        ):
            continue
        pieces.append(token.string)
    return " ".join(pieces)
