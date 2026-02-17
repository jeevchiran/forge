"""Forge MCP server: the entry point that ties all subsystems together.

Provides MCP tools for Copilot and an HTTP event listener for the VS Code extension.
"""

from __future__ import annotations

import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

from mcp.server.fastmcp import FastMCP

from forge.config import EVENT_LISTENER_HOST
from forge.context.builder import ContextBuilder
from forge.context.formatter import format_context_as_dict, format_context_for_llm
from forge.dependencies.graph import DependencyGraph
from forge.persistence.store import ForgeStore
from forge.relevance.models import ContextBudget, FileEvent
from forge.relevance.tracker import RelevanceTracker
from forge.stacktrace.analyzer import StackTraceAnalyzer

# ---------------------------------------------------------------------------
# Global state (initialized in main)
# ---------------------------------------------------------------------------
workspace_root: str = ""
tracker: RelevanceTracker | None = None
dep_graph: DependencyGraph | None = None
analyzer: StackTraceAnalyzer | None = None
ctx_builder: ContextBuilder | None = None
store: ForgeStore | None = None

# ---------------------------------------------------------------------------
# MCP Server
# ---------------------------------------------------------------------------

mcp = FastMCP(
    name="Forge",
    instructions=(
        "Forge is an intelligent context manager that tracks which files "
        "in the workspace are most relevant to the user's current task. "
        "Call get_relevant_context before answering code questions to get "
        "focused, token-efficient file content. Call analyze_stacktrace "
        "when the user provides error logs or stack traces."
    ),
)


@mcp.tool()
def get_relevant_context(
    query: str = "",
    max_tokens: int = 0,
    include_content: bool = True,
) -> dict:
    """Get the most relevant files for the current task context.

    Call this before answering code questions to get focused,
    relevant file content instead of loading the entire workspace.

    Args:
        query: Optional description of what the user is working on.
        max_tokens: Override the default token budget. 0 = use default.
        include_content: If True, include file contents. If False,
                        return file paths and scores only.

    Returns:
        Structured context with hot, warm, and cold files,
        their content or summaries, and token usage info.
    """
    budget = ContextBudget()
    if max_tokens > 0:
        budget.max_tokens = max_tokens

    result = ctx_builder.build_context(budget=budget, include_content=include_content)
    return format_context_as_dict(result)


@mcp.tool()
def analyze_stacktrace(
    stacktrace_text: str = "",
    log_file_path: str = "",
    source_type: str = "auto",
) -> dict:
    """Analyze a stack trace or error log to identify relevant files.

    Provide EITHER stacktrace_text (pasted text) OR log_file_path
    (path to a log file). The tool will parse the stack trace,
    identify workspace files involved, and boost their relevance.

    Args:
        stacktrace_text: Raw stack trace or error log text.
        log_file_path: Path to a log file to analyze.
        source_type: Parser to use. "auto" tries all parsers.
            Options: "auto", "python", "javascript", "java", "csharp",
            "cpp", "go", "rust", "cloudwatch"

    Returns:
        Analysis results: frames found, files boosted, and
        the updated relevant context.
    """
    if log_file_path:
        abs_path = os.path.normpath(
            os.path.join(workspace_root, log_file_path)
            if not os.path.isabs(log_file_path)
            else log_file_path
        )
        try:
            with open(abs_path, "r", encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError as e:
            return {"error": f"Cannot read log file: {e}"}
    elif stacktrace_text:
        text = stacktrace_text
    else:
        return {"error": "Provide either stacktrace_text or log_file_path"}

    analysis = analyzer.analyze(text, source_type=source_type)

    # Return updated context along with analysis
    budget = ContextBudget()
    result = ctx_builder.build_context(budget=budget, include_content=True)
    context = format_context_as_dict(result)

    return {
        "analysis": analysis,
        "updated_context": context,
    }


@mcp.tool()
def get_file_summary(file_path: str) -> dict:
    """Get a summary of a specific file: relevance score, dependencies, overview.

    Args:
        file_path: Relative or absolute path to the file.

    Returns:
        File metadata, relevance info, imports, and content summary.
    """
    file_state = tracker.get_file(file_path)
    if not file_state:
        return {"error": f"File not tracked: {file_path}"}

    imports = dep_graph.get_imports(file_state.file_path)
    importers = dep_graph.get_importers(file_state.file_path)

    return {
        "file": file_state.relative_path,
        "relevance": {
            "score": round(file_state.relevance_score, 2),
            "level": file_state.relevance_level.value,
            "pinned": file_state.pinned,
        },
        "dependencies": {
            "imports": [os.path.relpath(p, workspace_root).replace("\\", "/") for p in imports],
            "imported_by": [os.path.relpath(p, workspace_root).replace("\\", "/") for p in importers],
        },
        "tokens": file_state.estimated_tokens,
        "last_edited": file_state.last_edited,
        "edit_count": file_state.edit_count,
    }


@mcp.tool()
def list_tracked_files(level: str = "all") -> dict:
    """List all tracked files and their relevance levels.

    Args:
        level: Filter by relevance level. Options: "all", "hot", "warm", "cold".

    Returns:
        List of tracked files with scores and levels.
    """
    from forge.relevance.models import RelevanceLevel

    tracker.recompute_all_scores()

    if level == "all":
        files = tracker.get_all_files()
    elif level == "hot":
        files = tracker.get_files_by_level(RelevanceLevel.HOT)
    elif level == "warm":
        files = tracker.get_files_by_level(RelevanceLevel.WARM)
    elif level == "cold":
        files = tracker.get_files_by_level(RelevanceLevel.COLD)
    else:
        return {"error": f"Unknown level: {level}. Use: all, hot, warm, cold"}

    return {
        "files": [
            {
                "path": f.relative_path,
                "score": round(f.relevance_score, 2),
                "level": f.relevance_level.value,
                "tokens": f.estimated_tokens,
                "pinned": f.pinned,
            }
            for f in files
        ],
        "count": len(files),
    }


@mcp.tool()
def pin_file(file_path: str) -> dict:
    """Pin a file to always be included as hot context.

    Useful for config files, constants, or key modules that
    should always be available to the LLM.

    Args:
        file_path: Relative path to the file to pin.
    """
    success = tracker.pin_file(file_path)
    if success:
        return {"status": "pinned", "file": file_path}
    return {"error": f"Could not pin file: {file_path} (file not found)"}


@mcp.tool()
def unpin_file(file_path: str) -> dict:
    """Unpin a previously pinned file.

    Args:
        file_path: Relative path to the file to unpin.
    """
    success = tracker.unpin_file(file_path)
    if success:
        return {"status": "unpinned", "file": file_path}
    return {"error": f"Could not unpin file: {file_path} (file not tracked)"}


@mcp.tool()
def set_context_budget(
    max_tokens: int = 120000,
    hot_pct: float = 0.6,
    warm_pct: float = 0.3,
    cold_pct: float = 0.1,
) -> dict:
    """Configure the token budget for context assembly.

    Args:
        max_tokens: Maximum tokens to include in context.
        hot_pct: Fraction of budget for hot files (0.0-1.0).
        warm_pct: Fraction of budget for warm files (0.0-1.0).
        cold_pct: Fraction of budget for cold files (0.0-1.0).

    Returns:
        The updated budget configuration.
    """
    # Validate
    total_pct = hot_pct + warm_pct + cold_pct
    if abs(total_pct - 1.0) > 0.01:
        return {"error": f"Percentages must sum to 1.0, got {total_pct}"}
    if max_tokens < 1000:
        return {"error": "max_tokens must be at least 1000"}

    # Store in config
    store.set_config("max_tokens", str(max_tokens))
    store.set_config("hot_pct", str(hot_pct))
    store.set_config("warm_pct", str(warm_pct))
    store.set_config("cold_pct", str(cold_pct))

    return {
        "status": "updated",
        "budget": {
            "max_tokens": max_tokens,
            "hot_pct": hot_pct,
            "warm_pct": warm_pct,
            "cold_pct": cold_pct,
        },
    }


# ---------------------------------------------------------------------------
# HTTP Event Listener (runs in background thread)
# ---------------------------------------------------------------------------

class _EventHandler(BaseHTTPRequestHandler):
    """Handles HTTP events from the VS Code extension."""

    def do_POST(self) -> None:
        if self.path == "/event":
            try:
                content_length = int(self.headers.get("Content-Length", 0))
                body = self.rfile.read(content_length)
                event_data = json.loads(body)

                file_path = event_data.get("filePath", "")
                event_type = event_data.get("eventType", "")

                if file_path and event_type:
                    # Handle special event types
                    if event_type == "stacktrace_paste":
                        text = event_data.get("metadata", {}).get("text", "")
                        if text:
                            analyzer.analyze(text)
                    elif event_type == "log_file_analyze":
                        try:
                            with open(file_path, "r", encoding="utf-8", errors="replace") as f:
                                text = f.read()
                            analyzer.analyze(text)
                        except OSError:
                            pass
                    elif event_type == "reparse_imports":
                        dep_graph.update_file(file_path)
                        # Update dependency info in tracker
                        imports = dep_graph.get_imports(file_path)
                        importers = dep_graph.get_importers(file_path)
                        tracker.update_dependencies(
                            file_path,
                            [os.path.relpath(p, workspace_root) for p in imports],
                            [os.path.relpath(p, workspace_root) for p in importers],
                        )
                    else:
                        event = FileEvent(
                            file_path=file_path,
                            event_type=event_type,
                            timestamp=event_data.get("timestamp", time.time()),
                            line_numbers=event_data.get("lineNumbers"),
                            metadata=event_data.get("metadata", {}),
                        )
                        tracker.record_event(event)

                        # Lazy dependency parsing on first interaction
                        if not dep_graph.is_parsed(file_path):
                            dep_graph.update_file(file_path)

                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"ok": true}')
            except Exception:
                self.send_response(400)
                self.end_headers()
        else:
            self.send_response(404)
            self.end_headers()

    def do_GET(self) -> None:
        if self.path == "/status":
            status = tracker.get_status_summary()
            body = json.dumps(status).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/health":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"status": "ok"}')
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format: str, *args: object) -> None:
        # Suppress HTTP access logs — they'd pollute MCP stdout
        pass


def _start_event_listener(port: int = 0) -> int:
    """Start an HTTP server for receiving VS Code extension events.

    Returns the actual port the server is listening on.
    """
    server = HTTPServer((EVENT_LISTENER_HOST, port), _EventHandler)
    actual_port = server.server_address[1]

    # Write port to a file so the extension knows where to connect
    port_file = os.path.join(workspace_root, ".forge", "port")
    os.makedirs(os.path.dirname(port_file), exist_ok=True)
    with open(port_file, "w") as f:
        f.write(str(actual_port))

    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return actual_port


# ---------------------------------------------------------------------------
# Periodic maintenance (save state, prune events)
# ---------------------------------------------------------------------------

def _periodic_maintenance() -> None:
    """Run periodic maintenance tasks in a background thread."""
    while True:
        time.sleep(60)  # Every 60 seconds
        try:
            tracker.save_to_store()
            store.prune_old_events()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    global workspace_root, tracker, dep_graph, analyzer, ctx_builder, store

    # Parse workspace root from command-line args
    if len(sys.argv) > 1:
        workspace_root = os.path.normpath(sys.argv[1])
    else:
        workspace_root = os.path.normpath(os.getcwd())

    # Initialize all components
    store = ForgeStore(workspace_root)
    tracker = RelevanceTracker(workspace_root, store)
    dep_graph = DependencyGraph(workspace_root)
    analyzer = StackTraceAnalyzer(workspace_root, tracker, dep_graph)
    ctx_builder = ContextBuilder(workspace_root, tracker, dep_graph)

    # Restore state from previous session
    tracker.restore_from_store()

    # Start HTTP event listener
    port = _start_event_listener()

    # Start periodic maintenance
    maintenance_thread = threading.Thread(target=_periodic_maintenance, daemon=True)
    maintenance_thread.start()

    # Run MCP server over stdio
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
