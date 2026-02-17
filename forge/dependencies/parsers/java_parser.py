"""Java import extraction using regex."""

from __future__ import annotations

import re

_JAVA_IMPORT = re.compile(r"^import\s+(?:static\s+)?([\w.]+(?:\.\*)?)\s*;", re.MULTILINE)


def extract_java_imports(source_code: str) -> list[str]:
    """Extract import specifiers from Java source.

    Returns a list of fully-qualified class names (e.g., ['java.util.List', 'com.example.MyClass']).
    """
    return [m.group(1) for m in _JAVA_IMPORT.finditer(source_code)]
