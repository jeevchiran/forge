"""Context builder: assembles final context from scored files."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

from forge.relevance.models import ContextBudget, ContextResult, FileCandidate
from forge.tokens.budget import select_files_for_budget
from forge.tokens.estimator import estimate_tokens, get_language_for_file

if TYPE_CHECKING:
    from forge.dependencies.graph import DependencyGraph
    from forge.relevance.tracker import RelevanceTracker


class ContextBuilder:
    """Assembles optimized context from the relevance tracker's scored files."""

    def __init__(
        self,
        workspace_root: str,
        tracker: RelevanceTracker,
        dep_graph: DependencyGraph,
    ):
        self.workspace_root = os.path.normpath(workspace_root)
        self.tracker = tracker
        self.dep_graph = dep_graph

    def build_context(
        self,
        budget: ContextBudget | None = None,
        include_content: bool = True,
    ) -> ContextResult:
        """Build the context by scoring all files and selecting within budget.

        Args:
            budget: Token budget configuration. Uses defaults if None.
            include_content: If True, load and include file contents.

        Returns:
            ContextResult with hot/warm/cold file lists and token stats.
        """
        if budget is None:
            budget = ContextBudget()

        # Recompute all scores
        self.tracker.recompute_all_scores()

        # Build candidates from tracked files
        candidates: list[FileCandidate] = []
        for file_state in self.tracker.get_all_files():
            if file_state.estimated_tokens <= 0:
                continue
            candidates.append(
                FileCandidate(
                    file_path=file_state.file_path,
                    relative_path=file_state.relative_path,
                    relevance_score=file_state.relevance_score,
                    estimated_tokens=file_state.estimated_tokens,
                    relevance_level=file_state.relevance_level,
                )
            )

        # Select files within budget
        result = select_files_for_budget(candidates, budget)

        # Load content for selected files
        if include_content:
            self._load_contents(result)

        return result

    def _load_contents(self, result: ContextResult) -> None:
        """Load file contents for selected files."""
        for file_entry in result.hot_files:
            file_entry["content"] = self._read_file(
                file_entry["path"],
                file_entry["inclusion"],
                file_entry.get("truncated_at_chars"),
            )

        for file_entry in result.warm_files:
            if file_entry["inclusion"] == "full":
                file_entry["content"] = self._read_file(
                    file_entry["path"], "full", None
                )
            else:
                file_entry["content"] = self._read_file_summary(file_entry["path"])

        for file_entry in result.cold_files:
            file_entry["content"] = self._read_file_summary(file_entry["path"])

    def _read_file(
        self,
        relative_path: str,
        inclusion: str,
        truncate_at_chars: int | None,
    ) -> str:
        """Read a file's content, optionally truncated."""
        abs_path = os.path.normpath(os.path.join(self.workspace_root, relative_path))
        try:
            with open(abs_path, "r", encoding="utf-8", errors="replace") as f:
                content = f.read()
        except OSError:
            return f"[Error reading file: {relative_path}]"

        if inclusion == "partial" and truncate_at_chars:
            if len(content) > truncate_at_chars:
                remaining_lines = content[truncate_at_chars:].count("\n")
                content = content[:truncate_at_chars] + f"\n... [truncated, ~{remaining_lines} more lines]"

        return content

    def _read_file_summary(self, relative_path: str) -> str:
        """Generate a brief summary of a file: header, signatures, exports."""
        abs_path = os.path.normpath(os.path.join(self.workspace_root, relative_path))
        try:
            with open(abs_path, "r", encoding="utf-8", errors="replace") as f:
                lines = f.readlines()
        except OSError:
            return f"[Error reading file: {relative_path}]"

        language = get_language_for_file(abs_path)
        summary_lines: list[str] = []

        if language == "python":
            summary_lines = self._summarize_python(lines)
        elif language in ("javascript", "typescript"):
            summary_lines = self._summarize_js(lines)
        elif language == "java":
            summary_lines = self._summarize_java(lines)
        else:
            # Generic: first 20 lines
            summary_lines = [line.rstrip() for line in lines[:20]]
            if len(lines) > 20:
                summary_lines.append(f"... [{len(lines) - 20} more lines]")

        return "\n".join(summary_lines)

    def _summarize_python(self, lines: list[str]) -> list[str]:
        """Extract Python file summary: docstring, class/function signatures."""
        summary: list[str] = []
        in_docstring = False
        docstring_count = 0

        for i, line in enumerate(lines):
            stripped = line.strip()

            # Include module-level docstring (first one only)
            if '"""' in stripped or "'''" in stripped:
                if not in_docstring and docstring_count == 0:
                    in_docstring = True
                    summary.append(line.rstrip())
                    if stripped.count('"""') >= 2 or stripped.count("'''") >= 2:
                        in_docstring = False
                        docstring_count += 1
                    continue
                elif in_docstring:
                    summary.append(line.rstrip())
                    in_docstring = False
                    docstring_count += 1
                    continue

            if in_docstring:
                summary.append(line.rstrip())
                continue

            # Include class and function definitions
            if stripped.startswith(("class ", "def ", "async def ")):
                summary.append(line.rstrip())
            # Include decorated definitions
            elif stripped.startswith("@"):
                summary.append(line.rstrip())
            # Include top-level assignments (constants)
            elif (
                "=" in stripped
                and not stripped.startswith((" ", "\t", "#"))
                and i < len(lines)
            ):
                # Only single-line assignments that look like constants
                name = stripped.split("=")[0].strip()
                if name.isupper() or name.startswith("__"):
                    summary.append(line.rstrip())

        if not summary:
            summary = [line.rstrip() for line in lines[:15]]
            if len(lines) > 15:
                summary.append(f"... [{len(lines) - 15} more lines]")

        return summary

    def _summarize_js(self, lines: list[str]) -> list[str]:
        """Extract JS/TS file summary: exports, function/class declarations."""
        summary: list[str] = []
        for line in lines:
            stripped = line.strip()
            if any(
                stripped.startswith(kw)
                for kw in (
                    "export ",
                    "export default",
                    "function ",
                    "class ",
                    "const ",
                    "interface ",
                    "type ",
                    "enum ",
                )
            ):
                summary.append(line.rstrip())
            elif stripped.startswith("import "):
                summary.append(line.rstrip())

        if not summary:
            summary = [line.rstrip() for line in lines[:15]]
            if len(lines) > 15:
                summary.append(f"... [{len(lines) - 15} more lines]")

        return summary

    def _summarize_java(self, lines: list[str]) -> list[str]:
        """Extract Java file summary: package, imports, class/method signatures."""
        summary: list[str] = []
        for line in lines:
            stripped = line.strip()
            if any(
                stripped.startswith(kw)
                for kw in ("package ", "import ", "public ", "private ", "protected ", "@")
            ):
                summary.append(line.rstrip())

        if not summary:
            summary = [line.rstrip() for line in lines[:15]]
            if len(lines) > 15:
                summary.append(f"... [{len(lines) - 15} more lines]")

        return summary
