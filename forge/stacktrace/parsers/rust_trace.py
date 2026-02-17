"""Rust panic / backtrace parser."""

from __future__ import annotations

import re

from forge.relevance.models import StackFrame

# Rust backtrace format (RUST_BACKTRACE=1):
#    0: std::rt::lang_start_internal
#              at /rustc/.../library/std/src/rt.rs:148:20
#    1: my_crate::module::function
#              at ./src/main.rs:42:5
# Also: short format
#    0:     0x55a3b4 - my_crate::module::function
#                         at src/main.rs:42:5
_RUST_FRAME = re.compile(
    r"at\s+([^\s:]+\.rs):(\d+)(?::(\d+))?",
)

# Function name line (precedes the 'at' line)
_RUST_FUNC = re.compile(
    r"^\s*\d+:\s+(?:0x[\da-fA-F]+\s+-\s+)?(.+?)$",
    re.MULTILINE,
)


def parse_rust_stacktrace(text: str) -> list[StackFrame]:
    """Parse Rust panic / backtrace output into stack frames."""
    frames: list[StackFrame] = []

    # Collect function names
    func_names: list[str] = []
    for match in _RUST_FUNC.finditer(text):
        name = match.group(1).strip()
        if name and "::" in name:
            func_names.append(name)

    # Collect file:line entries
    for match in _RUST_FRAME.finditer(text):
        file_path = match.group(1)
        line_number = int(match.group(2))
        column = int(match.group(3)) if match.group(3) else None

        # Skip std library paths
        if "/rustc/" in file_path or file_path.startswith("/rustup/"):
            continue

        frames.append(
            StackFrame(
                file_path=file_path,
                line_number=line_number,
                column_number=column,
            )
        )

    # Try to match function names to frames
    for i, frame in enumerate(frames):
        if i < len(func_names):
            frame.function_name = func_names[i]

    return frames
