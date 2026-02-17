"""C/C++ stack trace parser.

Handles multiple common formats:
- GDB backtrace
- AddressSanitizer (ASAN) output
- Linux addr2line / backtrace_symbols output
"""

from __future__ import annotations

import re

from forge.relevance.models import StackFrame

# GDB backtrace format:
#   #0  function_name (args) at /path/to/file.cpp:42
#   #1  0x00007fff in function_name () at file.c:10
_GDB_FRAME = re.compile(
    r"#\d+\s+(?:0x[\da-fA-F]+\s+in\s+)?(\w+)\s*\([^)]*\)\s+at\s+([^:]+):(\d+)"
)

# ASAN format:
#     #0 0x55a3b4 in function_name /path/to/file.cpp:42:13
#     #1 0x55a3b4 in function_name /path/to/file.cpp:42
_ASAN_FRAME = re.compile(
    r"#\d+\s+0x[\da-fA-F]+\s+in\s+(\S+)\s+([^:\s]+):(\d+)"
)

# Generic format with file:line (common in many C/C++ error outputs):
#   /path/to/file.cpp:42: error: ...
#   file.c:42:13: warning: ...
_GENERIC_FILE_LINE = re.compile(
    r"([/\w.\-\\]+\.(?:c|cpp|cc|cxx|h|hpp|hxx)):(\d+)"
)


def parse_cpp_stacktrace(text: str) -> list[StackFrame]:
    """Parse C/C++ stack trace text into stack frames.

    Tries GDB format, ASAN format, then generic file:line patterns.
    """
    frames: list[StackFrame] = []
    seen: set[tuple[str, int]] = set()

    # Try GDB format first
    for match in _GDB_FRAME.finditer(text):
        file_path = match.group(2).strip()
        line_number = int(match.group(3))
        key = (file_path, line_number)
        if key not in seen:
            seen.add(key)
            frames.append(
                StackFrame(
                    file_path=file_path,
                    line_number=line_number,
                    function_name=match.group(1),
                )
            )

    # Try ASAN format
    for match in _ASAN_FRAME.finditer(text):
        file_path = match.group(2).strip()
        line_number = int(match.group(3))
        key = (file_path, line_number)
        if key not in seen:
            seen.add(key)
            frames.append(
                StackFrame(
                    file_path=file_path,
                    line_number=line_number,
                    function_name=match.group(1),
                )
            )

    # If no structured frames found, try generic file:line pattern
    if not frames:
        for match in _GENERIC_FILE_LINE.finditer(text):
            file_path = match.group(1).strip()
            line_number = int(match.group(2))
            key = (file_path, line_number)
            if key not in seen:
                seen.add(key)
                frames.append(
                    StackFrame(
                        file_path=file_path,
                        line_number=line_number,
                        confidence=0.7,  # Lower confidence for generic pattern
                    )
                )

    return frames
