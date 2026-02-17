"""Go stack trace / panic parser."""

from __future__ import annotations

import re

from forge.relevance.models import StackFrame

# Go panic/goroutine stack trace format:
#   goroutine 1 [running]:
#   main.handler(...)
#       /app/main.go:42 +0x1a3
#   net/http.HandlerFunc.ServeHTTP(...)
#       /usr/local/go/src/net/http/server.go:2109 +0x43
_GO_FRAME = re.compile(
    r"^\t([^\s:]+):(\d+)\s",
    re.MULTILINE,
)

# Go also outputs function name on the line before
_GO_FUNC_LINE = re.compile(
    r"^([\w./]+)\([^)]*\)\s*$",
    re.MULTILINE,
)


def parse_go_stacktrace(text: str) -> list[StackFrame]:
    """Parse Go stack trace / panic output into stack frames."""
    frames: list[StackFrame] = []

    # Extract function names (appear on lines before the file:line)
    func_names: list[str] = []
    for match in _GO_FUNC_LINE.finditer(text):
        func_names.append(match.group(1))

    # Extract file:line entries
    for i, match in enumerate(_GO_FRAME.finditer(text)):
        file_path = match.group(1)
        line_number = int(match.group(2))

        # Skip Go stdlib
        if "/usr/local/go/src/" in file_path or file_path.startswith("runtime/"):
            continue

        function_name = func_names[i] if i < len(func_names) else None

        frames.append(
            StackFrame(
                file_path=file_path,
                line_number=line_number,
                function_name=function_name,
            )
        )

    return frames
