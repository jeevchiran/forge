"""Stack trace analyzer: orchestrates parsing, file resolution, and relevance boosting."""

from __future__ import annotations

import os
import time
from typing import TYPE_CHECKING

from forge.relevance.models import FileEvent, StackFrame
from forge.stacktrace.parsers.cloudwatch_trace import parse_cloudwatch_log
from forge.stacktrace.parsers.cpp_trace import parse_cpp_stacktrace
from forge.stacktrace.parsers.csharp_trace import parse_csharp_stacktrace
from forge.stacktrace.parsers.go_trace import parse_go_stacktrace
from forge.stacktrace.parsers.java_trace import parse_java_stacktrace
from forge.stacktrace.parsers.javascript_trace import parse_js_stacktrace
from forge.stacktrace.parsers.python_trace import parse_python_traceback
from forge.stacktrace.parsers.rust_trace import parse_rust_stacktrace

if TYPE_CHECKING:
    from forge.dependencies.graph import DependencyGraph
    from forge.relevance.tracker import RelevanceTracker

# Parser registry: (name, parser_function)
_PARSERS = [
    ("python", parse_python_traceback),
    ("javascript", parse_js_stacktrace),
    ("java", parse_java_stacktrace),
    ("csharp", parse_csharp_stacktrace),
    ("cpp", parse_cpp_stacktrace),
    ("go", parse_go_stacktrace),
    ("rust", parse_rust_stacktrace),
    ("cloudwatch", parse_cloudwatch_log),
]


class StackTraceAnalyzer:
    """Orchestrates stack trace parsing across multiple formats.

    Workflow:
    1. Receive raw text (pasted, from log file, from CloudWatch JSON)
    2. Try all parsers (or a specific one), collect frames
    3. Resolve frame file paths to workspace files
    4. Boost those files in the relevance tracker
    """

    def __init__(
        self,
        workspace_root: str,
        tracker: RelevanceTracker,
        dep_graph: DependencyGraph,
    ):
        self.workspace_root = os.path.normpath(workspace_root)
        self.tracker = tracker
        self.dep_graph = dep_graph

        # Build a file index for resolution (basename -> list of absolute paths)
        self._file_index: dict[str, list[str]] = {}
        self._index_built = False

    def analyze(self, text: str, source_type: str = "auto") -> dict:
        """Analyze text for stack traces and boost relevant files.

        Args:
            text: Raw stack trace text or log content.
            source_type: Parser to use. "auto" tries all parsers.
                Options: "auto", "python", "javascript", "java", "csharp",
                "cpp", "go", "rust", "cloudwatch"

        Returns:
            Summary: frames found, files boosted, parser used, etc.
        """
        if not self._index_built:
            self._build_file_index()

        all_frames: list[StackFrame] = []

        if source_type == "auto":
            for parser_name, parser_fn in _PARSERS:
                try:
                    frames = parser_fn(text)
                    all_frames.extend(frames)
                except Exception:
                    continue
        else:
            parser_fn = dict(_PARSERS).get(source_type)
            if parser_fn:
                try:
                    all_frames = parser_fn(text)
                except Exception:
                    pass

        # Deduplicate frames by (file_path, line_number)
        seen: set[tuple[str, int]] = set()
        unique_frames: list[StackFrame] = []
        for frame in all_frames:
            key = (frame.file_path, frame.line_number)
            if key not in seen:
                seen.add(key)
                unique_frames.append(frame)

        # Resolve to workspace files and boost
        now = time.time()
        boosted_files: list[str] = []

        for frame in unique_frames:
            resolved = self._resolve_to_workspace(frame.file_path)
            if resolved:
                self.tracker.record_event(
                    FileEvent(
                        file_path=resolved,
                        event_type="debug_hit",
                        timestamp=now,
                        line_numbers=[frame.line_number],
                    )
                )
                boosted_files.append(
                    os.path.relpath(resolved, self.workspace_root).replace("\\", "/")
                )

                # Boost 1-hop dependency neighbors with a weaker signal
                neighbors = self.dep_graph.get_neighborhood(resolved, depth=1)
                for neighbor in neighbors:
                    self.tracker.record_event(
                        FileEvent(
                            file_path=neighbor,
                            event_type="view",
                            timestamp=now,
                        )
                    )

        return {
            "frames_found": len(unique_frames),
            "files_boosted": boosted_files,
            "source_type": source_type,
            "all_frames": [
                {
                    "file": f.file_path,
                    "line": f.line_number,
                    "function": f.function_name,
                }
                for f in unique_frames
            ],
        }

    def _resolve_to_workspace(self, trace_path: str) -> str | None:
        """Map a file path from a stack trace to a file in the workspace.

        Strategies (in order):
        1. Direct match (absolute path within workspace)
        2. Suffix match (try path suffixes against workspace files)
        3. Basename match (search workspace for file with same name)
        """
        # Normalize the trace path
        trace_path = trace_path.replace("\\", "/")

        # Strategy 1: Direct match (absolute path)
        normalized = os.path.normpath(trace_path)
        if os.path.isfile(normalized) and normalized.startswith(self.workspace_root):
            return normalized

        # Strategy 2: Try as relative path from workspace
        candidate = os.path.normpath(os.path.join(self.workspace_root, trace_path))
        if os.path.isfile(candidate):
            return candidate

        # Strategy 3: Suffix match — try increasingly shorter path suffixes
        parts = trace_path.replace("\\", "/").split("/")
        for i in range(len(parts)):
            suffix = os.path.join(*parts[i:])
            candidate = os.path.normpath(os.path.join(self.workspace_root, suffix))
            if os.path.isfile(candidate):
                return candidate

        # Strategy 4: Basename match via file index
        basename = os.path.basename(trace_path)
        matches = self._file_index.get(basename, [])
        if len(matches) == 1:
            return matches[0]
        elif len(matches) > 1:
            # Multiple matches — try to disambiguate using path parts
            for match in matches:
                if trace_path.replace("\\", "/") in match.replace("\\", "/"):
                    return match
            # Return first match as fallback
            return matches[0]

        return None

    def _build_file_index(self) -> None:
        """Build a basename -> [absolute_paths] index for the workspace.

        Only indexes common source file extensions to keep it fast.
        """
        source_extensions = {
            ".py", ".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx",
            ".java", ".go", ".rs", ".c", ".h", ".cpp", ".hpp", ".cc",
            ".cs", ".rb", ".php", ".swift", ".kt", ".scala",
        }

        for root, dirs, files in os.walk(self.workspace_root):
            # Skip hidden dirs, node_modules, __pycache__, .git, etc.
            dirs[:] = [
                d for d in dirs
                if not d.startswith(".") and d not in ("node_modules", "__pycache__", "venv", ".venv", "dist", "build")
            ]

            for fname in files:
                ext = os.path.splitext(fname)[1].lower()
                if ext in source_extensions:
                    abs_path = os.path.normpath(os.path.join(root, fname))
                    if fname not in self._file_index:
                        self._file_index[fname] = []
                    self._file_index[fname].append(abs_path)

        self._index_built = True
