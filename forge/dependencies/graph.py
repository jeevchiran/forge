"""Dependency graph tracking import relationships between workspace files."""

from __future__ import annotations

import os
import threading
from collections import deque

from forge.dependencies.parsers.generic_parser import extract_generic_imports
from forge.dependencies.parsers.java_parser import extract_java_imports
from forge.dependencies.parsers.javascript_parser import extract_js_imports
from forge.dependencies.parsers.python_parser import extract_python_imports


class DependencyGraph:
    """Directed graph of file import relationships.

    Edge A -> B means "file A imports file B".
    Maintains both forward and reverse edges for efficient lookups.
    """

    def __init__(self, workspace_root: str):
        self.workspace_root = os.path.normpath(workspace_root)
        self._forward: dict[str, set[str]] = {}  # file -> files it imports
        self._reverse: dict[str, set[str]] = {}  # file -> files that import it
        self._parsed: set[str] = set()
        self._lock = threading.Lock()

    def update_file(self, file_path: str, source_code: str | None = None) -> list[str]:
        """Parse a file's imports and update the graph.

        If source_code is not provided, reads the file from disk.
        Returns the list of resolved workspace file paths this file imports.
        """
        abs_path = os.path.normpath(file_path)

        if source_code is None:
            try:
                with open(abs_path, "r", encoding="utf-8", errors="replace") as f:
                    source_code = f.read()
            except OSError:
                return []

        # Extract raw import specifiers
        raw_imports = self._extract_imports(abs_path, source_code)

        # Resolve to workspace file paths
        resolved: set[str] = set()
        for spec in raw_imports:
            resolved_path = self._resolve_import(abs_path, spec)
            if resolved_path:
                resolved.add(resolved_path)

        with self._lock:
            # Remove old forward edges
            old_imports = self._forward.get(abs_path, set())
            for old_imp in old_imports:
                if old_imp in self._reverse:
                    self._reverse[old_imp].discard(abs_path)

            # Set new forward edges
            self._forward[abs_path] = resolved

            # Add new reverse edges
            for imp in resolved:
                if imp not in self._reverse:
                    self._reverse[imp] = set()
                self._reverse[imp].add(abs_path)

            self._parsed.add(abs_path)

        return list(resolved)

    def get_imports(self, file_path: str) -> set[str]:
        """Get files imported by this file."""
        abs_path = os.path.normpath(file_path)
        with self._lock:
            return set(self._forward.get(abs_path, set()))

    def get_importers(self, file_path: str) -> set[str]:
        """Get files that import this file."""
        abs_path = os.path.normpath(file_path)
        with self._lock:
            return set(self._reverse.get(abs_path, set()))

    def get_neighborhood(self, file_path: str, depth: int = 2) -> set[str]:
        """Get all files within `depth` hops of a given file.

        BFS traversal in both directions (imports and importers).
        """
        abs_path = os.path.normpath(file_path)
        visited: set[str] = set()

        with self._lock:
            queue: deque[tuple[str, int]] = deque([(abs_path, 0)])
            while queue:
                current, d = queue.popleft()
                if current in visited or d > depth:
                    continue
                visited.add(current)

                neighbors = self._forward.get(current, set()) | self._reverse.get(current, set())
                for neighbor in neighbors:
                    if neighbor not in visited:
                        queue.append((neighbor, d + 1))

        visited.discard(abs_path)
        return visited

    def is_parsed(self, file_path: str) -> bool:
        """Check if a file has been parsed for imports."""
        return os.path.normpath(file_path) in self._parsed

    def _extract_imports(self, abs_path: str, source_code: str) -> list[str]:
        """Extract raw import specifiers based on file extension."""
        ext = os.path.splitext(abs_path)[1].lower()

        if ext == ".py":
            return extract_python_imports(source_code)
        elif ext in (".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx"):
            return extract_js_imports(source_code)
        elif ext == ".java":
            return extract_java_imports(source_code)
        else:
            return extract_generic_imports(source_code)

    def _resolve_import(self, source_file: str, import_spec: str) -> str | None:
        """Resolve an import specifier to a workspace file path.

        Returns None if the import is external (third-party package).
        """
        ext = os.path.splitext(source_file)[1].lower()

        if ext == ".py":
            return self._resolve_python_import(import_spec)
        elif ext in (".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx"):
            return self._resolve_js_import(source_file, import_spec)
        elif ext == ".java":
            return self._resolve_java_import(import_spec)
        else:
            return self._resolve_generic_import(source_file, import_spec)

    def _resolve_python_import(self, module_name: str) -> str | None:
        """Resolve a Python dotted module name to a workspace file path.

        Tries: module/as/path.py, then module/as/__init__.py
        """
        parts = module_name.split(".")

        # Try as a .py file
        rel_path = os.path.join(*parts) + ".py"
        abs_path = os.path.normpath(os.path.join(self.workspace_root, rel_path))
        if os.path.isfile(abs_path):
            return abs_path

        # Try as a package (__init__.py)
        rel_path = os.path.join(*parts, "__init__.py")
        abs_path = os.path.normpath(os.path.join(self.workspace_root, rel_path))
        if os.path.isfile(abs_path):
            return abs_path

        return None

    def _resolve_js_import(self, source_file: str, import_spec: str) -> str | None:
        """Resolve a JS/TS import specifier to a workspace file path.

        Only resolves relative imports (starting with './' or '../').
        Non-relative imports are assumed to be node_modules (external).
        """
        if not import_spec.startswith("."):
            return None

        source_dir = os.path.dirname(source_file)
        base_path = os.path.normpath(os.path.join(source_dir, import_spec))

        # Try direct match
        if os.path.isfile(base_path):
            return base_path

        # Try with extensions
        for ext in (".ts", ".tsx", ".js", ".jsx", ".mjs"):
            candidate = base_path + ext
            if os.path.isfile(candidate):
                return candidate

        # Try as directory with index file
        for index_name in ("index.ts", "index.tsx", "index.js", "index.jsx"):
            candidate = os.path.join(base_path, index_name)
            if os.path.isfile(candidate):
                return candidate

        return None

    def _resolve_java_import(self, import_spec: str) -> str | None:
        """Resolve a Java fully-qualified class name to a workspace file path.

        Converts com.example.MyClass to com/example/MyClass.java and
        searches common source directories (src/main/java, src, .).
        """
        if import_spec.endswith(".*"):
            return None  # Wildcard imports can't resolve to a single file

        parts = import_spec.split(".")
        rel_path = os.path.join(*parts) + ".java"

        # Search common Java source roots
        for prefix in ("src/main/java", "src", ""):
            candidate = os.path.normpath(os.path.join(self.workspace_root, prefix, rel_path))
            if os.path.isfile(candidate):
                return candidate

        return None

    def _resolve_generic_import(self, source_file: str, import_spec: str) -> str | None:
        """Resolve a generic import using basic heuristics.

        For C/C++ #include "file.h" — resolve relative to source file.
        For other patterns — try as a relative path from workspace root.
        """
        # Try relative to source file
        source_dir = os.path.dirname(source_file)
        candidate = os.path.normpath(os.path.join(source_dir, import_spec))
        if os.path.isfile(candidate):
            return candidate

        # Try relative to workspace root
        candidate = os.path.normpath(os.path.join(self.workspace_root, import_spec))
        if os.path.isfile(candidate):
            return candidate

        return None
