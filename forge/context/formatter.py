"""Formats context output for LLM consumption."""

from __future__ import annotations

from forge.relevance.models import ContextResult


def format_context_for_llm(result: ContextResult) -> str:
    """Format a ContextResult into a structured text block for an LLM.

    Groups files by relevance tier with clear headers and separators.
    """
    sections: list[str] = []

    if result.hot_files:
        sections.append("## Hot Files (actively being worked on)\n")
        for f in result.hot_files:
            sections.append(_format_file_entry(f))

    if result.warm_files:
        sections.append("## Warm Files (recently referenced / related)\n")
        for f in result.warm_files:
            sections.append(_format_file_entry(f))

    if result.cold_files:
        sections.append("## Cold Files (summaries only)\n")
        for f in result.cold_files:
            sections.append(_format_file_entry(f))

    # Budget summary
    sections.append(
        f"\n---\nContext: {result.file_count} files, "
        f"{result.total_tokens:,} tokens ({result.budget_used_pct}% of budget)"
    )

    return "\n".join(sections)


def _format_file_entry(file_entry: dict) -> str:
    """Format a single file entry with path header and content."""
    path = file_entry["path"]
    inclusion = file_entry.get("inclusion", "summary")
    content = file_entry.get("content", "")

    header = f"### {path}"
    if inclusion == "partial":
        header += " (truncated)"
    elif inclusion == "summary":
        header += " (summary)"

    if content:
        return f"{header}\n```\n{content}\n```\n"
    else:
        return f"{header}\n[No content loaded]\n"


def format_context_as_dict(result: ContextResult) -> dict:
    """Format a ContextResult as a structured dictionary for MCP tool responses."""
    return {
        "context": {
            "hot_files": [
                {
                    "path": f["path"],
                    "tokens": f["tokens"],
                    "score": f["score"],
                    "inclusion": f["inclusion"],
                    "content": f.get("content", ""),
                }
                for f in result.hot_files
            ],
            "warm_files": [
                {
                    "path": f["path"],
                    "tokens": f["tokens"],
                    "score": f["score"],
                    "inclusion": f["inclusion"],
                    "content": f.get("content", ""),
                }
                for f in result.warm_files
            ],
            "cold_files": [
                {
                    "path": f["path"],
                    "tokens": f["tokens"],
                    "score": f["score"],
                    "inclusion": f["inclusion"],
                    "content": f.get("content", ""),
                }
                for f in result.cold_files
            ],
        },
        "stats": {
            "total_tokens": result.total_tokens,
            "budget_used_pct": result.budget_used_pct,
            "file_count": result.file_count,
            "hot_count": len(result.hot_files),
            "warm_count": len(result.warm_files),
            "cold_count": len(result.cold_files),
        },
    }
