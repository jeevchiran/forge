"""C# / .NET stack trace parser."""

from __future__ import annotations

import re

from forge.relevance.models import StackFrame

# C# format:
#    at Namespace.Class.Method(args) in C:\path\to\File.cs:line 42
#    at Namespace.Class.Method(args)
_CSHARP_FRAME_WITH_FILE = re.compile(
    r"at\s+([\w.<>]+)\([^)]*\)\s+in\s+(.+):line\s+(\d+)"
)
_CSHARP_FRAME_NO_FILE = re.compile(
    r"at\s+([\w.<>]+)\(([^)]*)\)"
)


def parse_csharp_stacktrace(text: str) -> list[StackFrame]:
    """Parse C# / .NET stack trace text into stack frames."""
    frames: list[StackFrame] = []

    for match in _CSHARP_FRAME_WITH_FILE.finditer(text):
        function_name = match.group(1)
        file_path = match.group(2).strip()
        line_number = int(match.group(3))

        # Skip framework internals
        if any(
            function_name.startswith(prefix)
            for prefix in ("System.", "Microsoft.", "Internal.")
        ):
            continue

        frames.append(
            StackFrame(
                file_path=file_path,
                line_number=line_number,
                function_name=function_name,
            )
        )

    return frames
