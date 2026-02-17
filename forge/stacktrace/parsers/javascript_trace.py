"""Node.js / browser JavaScript stack trace parser."""

from __future__ import annotations

import re

from forge.relevance.models import StackFrame

# Node.js format:
#     at functionName (path/to/file.js:42:13)
#     at path/to/file.js:42:13
_JS_FRAME = re.compile(r"at\s+(?:(\S+)\s+\()?([^:)\s]+):(\d+):(\d+)\)?")


def parse_js_stacktrace(text: str) -> list[StackFrame]:
    """Parse JavaScript/Node.js stack trace text into stack frames."""
    frames: list[StackFrame] = []
    for match in _JS_FRAME.finditer(text):
        file_path = match.group(2)
        # Skip node internals and node_modules
        if file_path.startswith("node:") or "node_modules" in file_path:
            continue
        frames.append(
            StackFrame(
                file_path=file_path,
                line_number=int(match.group(3)),
                function_name=match.group(1),
                column_number=int(match.group(4)),
            )
        )
    return frames
