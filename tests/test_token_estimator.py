"""Tests for the token estimator."""

import os
import tempfile

from forge.tokens.estimator import (
    estimate_file_tokens,
    estimate_tokens,
    get_language_for_file,
)


def test_estimate_tokens_python():
    # 380 characters of Python -> ~100 tokens (ratio 3.8)
    code = "x" * 380
    result = estimate_tokens(code, language="python")
    assert result == 100


def test_estimate_tokens_javascript():
    # 350 characters of JS -> 100 tokens (ratio 3.5)
    code = "x" * 350
    result = estimate_tokens(code, language="javascript")
    assert result == 100


def test_estimate_tokens_default():
    code = "x" * 380
    result = estimate_tokens(code, language="default")
    assert result == 100


def test_estimate_tokens_empty():
    result = estimate_tokens("", language="python")
    assert result == 1  # Min 1


def test_estimate_file_tokens():
    with tempfile.NamedTemporaryFile(suffix=".py", mode="w", delete=False) as f:
        f.write("x" * 3800)  # 3800 chars -> ~1000 tokens
        f.flush()
        path = f.name

    try:
        tokens = estimate_file_tokens(path)
        assert 900 <= tokens <= 1100  # Allow some tolerance
    finally:
        os.unlink(path)


def test_estimate_file_tokens_nonexistent():
    tokens = estimate_file_tokens("/nonexistent/file.py")
    assert tokens == 0


def test_get_language_for_python():
    assert get_language_for_file("main.py") == "python"


def test_get_language_for_typescript():
    assert get_language_for_file("app.tsx") == "typescript"


def test_get_language_for_unknown():
    assert get_language_for_file("data.xyz") == "default"
