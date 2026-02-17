"""Core data models for the relevance tracking system."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class RelevanceLevel(Enum):
    HOT = "hot"
    WARM = "warm"
    COLD = "cold"
    EXCLUDED = "excluded"


@dataclass
class FileEvent:
    """A single interaction event with a file."""

    file_path: str
    event_type: str  # "edit", "save", "view", "close", "debug_hit", "error"
    timestamp: float
    line_numbers: Optional[list[int]] = None
    metadata: dict = field(default_factory=dict)


@dataclass
class FileState:
    """Tracked state for a single file in the project."""

    file_path: str
    relative_path: str

    # Timestamps of most recent events
    last_edited: float = 0.0
    last_viewed: float = 0.0
    last_saved: float = 0.0

    # Event counters for the session
    edit_count: int = 0
    view_count: int = 0
    save_count: int = 0

    # Dependency graph connections (relative paths)
    imports: list[str] = field(default_factory=list)
    imported_by: list[str] = field(default_factory=list)

    # Debug / stack trace boost
    debug_boost: float = 0.0
    debug_boost_expires: float = 0.0

    # Computed fields
    relevance_score: float = 0.0
    relevance_level: RelevanceLevel = RelevanceLevel.COLD
    estimated_tokens: int = 0

    # File metadata
    language: str = ""
    file_size_bytes: int = 0

    # Pinning
    pinned: bool = False


@dataclass
class ContextBudget:
    """Configurable token budget for context assembly."""

    max_tokens: int = 120_000
    reserved_tokens: int = 10_000
    hot_allocation_pct: float = 0.60
    warm_allocation_pct: float = 0.30
    cold_allocation_pct: float = 0.10

    @property
    def available_tokens(self) -> int:
        return self.max_tokens - self.reserved_tokens

    @property
    def hot_budget(self) -> int:
        return int(self.available_tokens * self.hot_allocation_pct)

    @property
    def warm_budget(self) -> int:
        return int(self.available_tokens * self.warm_allocation_pct)

    @property
    def cold_budget(self) -> int:
        return int(self.available_tokens * self.cold_allocation_pct)


@dataclass
class FileCandidate:
    """A file being considered for inclusion in the context."""

    file_path: str
    relative_path: str
    relevance_score: float
    estimated_tokens: int
    relevance_level: RelevanceLevel
    content: str = ""
    summary: str = ""


@dataclass
class ContextResult:
    """The assembled context to return to the LLM."""

    hot_files: list[dict] = field(default_factory=list)
    warm_files: list[dict] = field(default_factory=list)
    cold_files: list[dict] = field(default_factory=list)
    total_tokens: int = 0
    budget_used_pct: float = 0.0
    file_count: int = 0
    metadata: dict = field(default_factory=dict)


@dataclass
class StackFrame:
    """A single frame extracted from a stack trace."""

    file_path: str
    line_number: int
    function_name: Optional[str] = None
    column_number: Optional[int] = None
    code_context: Optional[str] = None
    confidence: float = 1.0
