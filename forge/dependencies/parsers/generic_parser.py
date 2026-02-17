"""Generic/fallback import parser using heuristic patterns."""

from __future__ import annotations

import re

# Matches common import-like patterns across languages
_GENERIC_PATTERNS = [
    # Go: import "package" or import ( "package" )
    re.compile(r"""(?:^|\s)import\s+(?:\(\s*)?["']([^"']+)["']""", re.MULTILINE),
    # Rust: use crate::module or mod module
    re.compile(r"^(?:use|mod)\s+([\w:]+)", re.MULTILINE),
    # C/C++: #include "file.h" (local includes only, not system)
    re.compile(r'^#include\s+"([^"]+)"', re.MULTILINE),
    # C#: using Namespace.Something
    re.compile(r"^using\s+([\w.]+)\s*;", re.MULTILINE),
]


def extract_generic_imports(source_code: str) -> list[str]:
    """Extract import-like specifiers using heuristic patterns.

    This is a fallback parser for languages without dedicated parsers.
    Returns a list of import specifiers found.
    """
    imports: list[str] = []
    for pattern in _GENERIC_PATTERNS:
        for match in pattern.finditer(source_code):
            specifier = match.group(1)
            if specifier not in imports:
                imports.append(specifier)
    return imports
