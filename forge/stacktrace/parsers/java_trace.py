"""Java/JVM stack trace parser."""

from __future__ import annotations

import re

from forge.relevance.models import StackFrame

# Java format:
#     at com.example.MyClass.method(MyClass.java:42)
_JAVA_FRAME = re.compile(r"at\s+([\w.$]+)\.([\w$<>]+)\(([^:]+):(\d+)\)")


def parse_java_stacktrace(text: str) -> list[StackFrame]:
    """Parse Java/JVM stack trace text into stack frames."""
    frames: list[StackFrame] = []
    for match in _JAVA_FRAME.finditer(text):
        class_path = match.group(1)
        method_name = match.group(2)
        file_name = match.group(3)
        line_number = int(match.group(4))

        # Skip JDK internals
        if class_path.startswith(("java.", "javax.", "sun.", "jdk.")):
            continue

        frames.append(
            StackFrame(
                file_path=file_name,
                line_number=line_number,
                function_name=f"{class_path}.{method_name}",
            )
        )
    return frames
