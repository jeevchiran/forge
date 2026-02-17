"""Python traceback parser."""

from __future__ import annotations

import re

from forge.relevance.models import StackFrame

# Python traceback format:
#   File "path/to/file.py", line 42, in function_name
#     code line here
_PYTHON_FRAME = re.compile(
    r'File\s+"([^"]+)",\s+line\s+(\d+)(?:,\s+in\s+(\S+))?'
)


def parse_python_traceback(text: str) -> list[StackFrame]:
    """Parse Python traceback text into stack frames."""
    frames: list[StackFrame] = []
    for match in _PYTHON_FRAME.finditer(text):
        frames.append(
            StackFrame(
                file_path=match.group(1),
                line_number=int(match.group(2)),
                function_name=match.group(3),
            )
        )
    return frames
