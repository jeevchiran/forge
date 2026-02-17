"""AWS CloudWatch JSON log parser for extracting stack traces."""

from __future__ import annotations

import json

from forge.relevance.models import StackFrame
from forge.stacktrace.parsers.java_trace import parse_java_stacktrace
from forge.stacktrace.parsers.javascript_trace import parse_js_stacktrace
from forge.stacktrace.parsers.python_trace import parse_python_traceback


def parse_cloudwatch_log(text: str) -> list[StackFrame]:
    """Parse AWS CloudWatch JSON log entries for stack traces.

    Handles:
    - Lambda-style JSON with "stackTrace" array
    - JSON with "message" field containing embedded tracebacks
    - Line-delimited JSON (CloudWatch Logs Insights format)
    """
    frames: list[StackFrame] = []
    events = _parse_json_events(text)

    for event in events:
        # Lambda-style stackTrace array
        if "stackTrace" in event and isinstance(event["stackTrace"], list):
            trace_text = "\n".join(str(line) for line in event["stackTrace"])
            frames.extend(parse_python_traceback(trace_text))
            frames.extend(parse_js_stacktrace(trace_text))
            frames.extend(parse_java_stacktrace(trace_text))

        # Generic message field containing a traceback
        for key in ("message", "errorMessage", "msg", "log", "body"):
            if key in event and isinstance(event[key], str):
                message = event[key]
                frames.extend(parse_python_traceback(message))
                frames.extend(parse_js_stacktrace(message))
                frames.extend(parse_java_stacktrace(message))

    return frames


def _parse_json_events(text: str) -> list[dict]:
    """Try to parse text as JSON (single object, array, or line-delimited)."""
    text = text.strip()

    # Try as a single JSON object or array
    try:
        data = json.loads(text)
        if isinstance(data, list):
            return [e for e in data if isinstance(e, dict)]
        elif isinstance(data, dict):
            return [data]
    except json.JSONDecodeError:
        pass

    # Try line-by-line JSON
    events: list[dict] = []
    for line in text.split("\n"):
        line = line.strip()
        if not line or not line.startswith("{"):
            continue
        try:
            obj = json.loads(line)
            if isinstance(obj, dict):
                events.append(obj)
        except json.JSONDecodeError:
            continue

    return events
