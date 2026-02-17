# Forge

Intelligent context manager for agentic coding tools. Forge dynamically tracks which files are relevant to your current task and serves only those files as context to AI assistants like GitHub Copilot, minimizing token usage and preventing context exhaustion.

## The Problem

When you use agentic coding tools (Copilot, Claude Code, Cursor), they often include too many irrelevant files in context. This leads to:

- **Token exhaustion** mid-task, breaking your workflow
- **Lower quality responses** from noise drowning out relevant code
- **Slower interactions** from bloated context windows
- **Higher cost** from wasted tokens on cold files

## How Forge Solves It

Forge uses a **hot/warm/cold file classification** system that adapts in real-time as you work:

| Level | What it means | Context inclusion |
|-------|--------------|-------------------|
| **Hot** | Files you're actively editing/viewing | Full content |
| **Warm** | Recently referenced, imported by hot files | Key sections & signatures |
| **Cold** | Rarely touched | File path + brief summary |

Files are scored using exponential time-decay weighted by interaction type (edits > saves > views). During debugging, files from stack traces get an immediate relevance boost and their dependency neighbors are promoted too.

## Architecture

```mermaid
graph TB
    subgraph VSCode["VS Code"]
        ext["Forge Extension<br/>(TypeScript)"]
        copilot["Copilot Agent Mode"]
        sidebar["Sidebar UI<br/>Hot / Warm / Cold"]
    end

    subgraph Backend["Forge Python Backend"]
        mcp_server["MCP Server<br/>(stdio)"]
        http_server["HTTP Event Listener<br/>(localhost)"]

        subgraph Core["Core Engine"]
            tracker["Relevance Tracker"]
            scorer["Scoring Engine<br/>Time-decay + Frequency"]
            budget["Budget Allocator<br/>Greedy Knapsack"]
        end

        subgraph Analysis["Analysis"]
            dep_graph["Dependency Graph<br/>Import Tracking"]
            st_parser["Stack Trace Parser<br/>8 Languages"]
        end

        subgraph Storage["Storage"]
            sqlite["SQLite<br/>Session Persistence"]
        end
    end

    ext -- "HTTP POST<br/>file events" --> http_server
    copilot -- "MCP stdio<br/>tool calls" --> mcp_server
    http_server --> tracker
    mcp_server --> tracker
    tracker --> scorer
    scorer --> budget
    mcp_server --> st_parser
    st_parser --> tracker
    tracker --> dep_graph
    budget --> mcp_server
    tracker --> sqlite
    ext --> sidebar
```

### Two Communication Channels

1. **Extension → Backend** (HTTP on localhost): The VS Code extension captures editor events (edits, saves, tab switches, diagnostics) and forwards them as fire-and-forget HTTP POSTs to the Python backend.

2. **Copilot → Backend** (MCP over stdio): Copilot calls Forge's MCP tools directly to get curated context. VS Code spawns the Python process via `.vscode/mcp.json`.

### Data Flow

```mermaid
sequenceDiagram
    participant User
    participant VSCode as VS Code Extension
    participant Backend as Forge Backend
    participant Copilot

    Note over User,Copilot: Normal Editing Flow
    User->>VSCode: Edit file.py
    VSCode->>Backend: POST /event {type: "edit", path: "file.py"}
    Backend->>Backend: Update score (time-decay + frequency)

    Note over User,Copilot: Asking Copilot a Question
    User->>Copilot: "How does the auth module work?"
    Copilot->>Backend: MCP: get_relevant_context()
    Backend->>Backend: Recompute scores → classify → knapsack select
    Backend->>Copilot: {hot: [full files], warm: [signatures], cold: [summaries]}
    Copilot->>User: Focused answer using relevant context

    Note over User,Copilot: Debugging Flow
    User->>Copilot: "Fix this error" + stack trace
    Copilot->>Backend: MCP: analyze_stacktrace(text)
    Backend->>Backend: Parse frames → resolve to workspace → boost files
    Backend->>Copilot: {analysis + boosted context}
    Copilot->>User: Debugging response with relevant files
```

## MCP Tools

| Tool | Description |
|------|-------------|
| `get_relevant_context` | Returns curated hot/warm/cold files within a token budget |
| `analyze_stacktrace` | Parses stack traces (8 languages + CloudWatch), boosts relevant files |
| `get_file_summary` | Returns a single file's relevance score, dependencies, and overview |
| `list_tracked_files` | Lists all tracked files filtered by relevance level |
| `pin_file` | Pins a file to always stay in hot context |
| `unpin_file` | Unpins a previously pinned file |
| `set_context_budget` | Configures token budget and tier allocation percentages |

## Stack Trace Support

Forge can parse stack traces from **8 languages** and CloudWatch JSON logs:

| Language | Format |
|----------|--------|
| Python | `File "path", line N, in func` |
| JavaScript | `at func (path:line:col)` |
| Java | `at pkg.Class.method(File.java:line)` |
| C# | `at Namespace.Class.Method() in path:line N` |
| C/C++ | GDB backtrace, AddressSanitizer (ASAN), compiler errors |
| Go | Goroutine panic traces |
| Rust | `RUST_BACKTRACE=1` output |
| CloudWatch | JSON logs with `stackTrace` arrays or embedded tracebacks |

Stack traces can be provided as:
- Pasted text in Copilot chat
- A log file path (`.log`, `.txt`, `.json`)
- AWS CloudWatch JSON exports

## Getting Started

### Prerequisites

- Python 3.10+
- VS Code with GitHub Copilot

### 1. Install Forge

```bash
cd forge
pip install -e .
```

This installs the `forge-context` package with its single dependency (`mcp`).

### 2. Add MCP Configuration to Your Project

Copy this into `.vscode/mcp.json` in your target project (create the file if it doesn't exist):

```json
{
  "servers": {
    "forge": {
      "type": "stdio",
      "command": "python",
      "args": ["-m", "forge", "${workspaceFolder}"]
    }
  }
}
```

This tells VS Code to spawn Forge as an MCP server when Copilot agent mode needs it.

### 3. (Optional) Install the VS Code Extension

The extension provides real-time event tracking and a sidebar UI. From the `vscode-extension/` directory:

```bash
cd vscode-extension
npm install
npm run compile
```

Then in VS Code: `Ctrl+Shift+P` → "Developer: Install Extension from Location..." → select the `vscode-extension/` folder.

Without the extension, Forge still works — it just won't track your editor activity in real-time. Copilot can still call all MCP tools directly.

### 4. (Optional) Add Copilot Instructions

Copy `.github/copilot-instructions.md` to your target project to tell Copilot how to use Forge tools. This file is automatically attached to all Copilot Chat requests.

### 5. Use It

1. Open your project in VS Code
2. Start editing files — Forge tracks your activity automatically
3. In Copilot agent mode, Forge's tools appear and Copilot calls `get_relevant_context` to get focused file context
4. When debugging, paste a stack trace or tell Copilot to analyze a log file — Forge boosts the relevant files

## Configuration

### Token Budget

Default: 120,000 tokens (suitable for most models). Configure via the `set_context_budget` MCP tool:

- **max_tokens**: Total token limit (default: 120,000)
- **hot_pct**: Fraction for hot files (default: 0.60)
- **warm_pct**: Fraction for warm files (default: 0.30)
- **cold_pct**: Fraction for cold files (default: 0.10)

### Scoring Parameters

Configured in `forge/config.py`:

| Parameter | Default | Description |
|-----------|---------|-------------|
| Edit weight | 10.0 | Highest signal — you're actively changing this file |
| Save weight | 8.0 | Strong signal — meaningful change committed |
| View weight | 3.0 | Passive interest — file was opened/viewed |
| Debug hit weight | 15.0 | Strongest — file appeared in a stack trace |
| Edit half-life | 600s | Edits decay to half-relevance in 10 minutes |
| Save half-life | 900s | Saves decay in 15 minutes |
| View half-life | 300s | Views decay in 5 minutes |
| Debug half-life | 1200s | Debug boosts decay in 20 minutes |

### Persistence

Forge stores state in `.forge/forge.db` (SQLite) inside your workspace. This directory is in `.gitignore` by default. State is restored across VS Code sessions with appropriate time decay applied.

## Project Structure

```
forge/
├── pyproject.toml
├── forge/
│   ├── server.py                  # MCP server + HTTP event listener
│   ├── config.py                  # Scoring parameters and defaults
│   ├── relevance/
│   │   ├── models.py              # FileState, FileEvent, ContextBudget
│   │   ├── tracker.py             # Central event recorder and state manager
│   │   └── scorer.py              # Time-decay scoring algorithm
│   ├── dependencies/
│   │   ├── graph.py               # Import relationship graph
│   │   └── parsers/               # Python (AST), JS/TS, Java, C/C++, C#, Go, Rust
│   ├── stacktrace/
│   │   ├── analyzer.py            # Multi-language stack trace orchestrator
│   │   └── parsers/               # 8 language parsers + CloudWatch JSON
│   ├── tokens/
│   │   ├── estimator.py           # Character-based token estimation
│   │   └── budget.py              # Greedy knapsack file selection
│   ├── context/
│   │   ├── builder.py             # Assembles tiered context
│   │   └── formatter.py           # Formats output for LLM consumption
│   └── persistence/
│       └── store.py               # SQLite persistence
├── tests/                         # 65 tests covering all components
└── vscode-extension/              # Thin TypeScript extension for event capture + sidebar
```

## Running Tests

```bash
pip install -e ".[dev]"
python -m pytest tests/ -v
```
