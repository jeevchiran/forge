"""Python import extraction using the ast module."""

from __future__ import annotations

import ast


def extract_python_imports(source_code: str) -> list[str]:
    """Extract import specifiers from Python source using AST.

    Returns a list of module names (e.g., ['os.path', 'forge.config']).
    """
    try:
        tree = ast.parse(source_code)
    except SyntaxError:
        return []

    imports: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                imports.append(node.module)
    return imports
