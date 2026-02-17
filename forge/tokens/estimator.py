"""Character-based token estimation with per-language ratios."""

from __future__ import annotations

import os

from forge.config import CHARS_PER_TOKEN, EXTENSION_TO_LANGUAGE


def estimate_tokens(text: str, language: str = "default") -> int:
    """Estimate token count from character count.

    Uses a language-specific characters-per-token ratio.
    Accuracy: ~85-95% vs tiktoken for English code.
    """
    ratio = CHARS_PER_TOKEN.get(language, CHARS_PER_TOKEN["default"])
    return max(1, int(len(text) / ratio))


def estimate_file_tokens(file_path: str) -> int:
    """Estimate tokens for a file using file size, without reading content.

    Falls back to 0 if the file cannot be accessed.
    """
    try:
        size = os.path.getsize(file_path)
    except OSError:
        return 0

    ext = os.path.splitext(file_path)[1].lower()
    language = EXTENSION_TO_LANGUAGE.get(ext, "default")
    ratio = CHARS_PER_TOKEN.get(language, CHARS_PER_TOKEN["default"])

    return max(1, int(size / ratio))


def get_language_for_file(file_path: str) -> str:
    """Get the language identifier for a file based on its extension."""
    ext = os.path.splitext(file_path)[1].lower()
    return EXTENSION_TO_LANGUAGE.get(ext, "default")
