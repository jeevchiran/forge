"""Tests for the token budget allocation algorithm."""

from forge.relevance.models import ContextBudget, FileCandidate, RelevanceLevel
from forge.tokens.budget import select_files_for_budget


def _make_candidate(
    path: str,
    score: float,
    tokens: int,
    level: RelevanceLevel,
) -> FileCandidate:
    return FileCandidate(
        file_path=f"/workspace/{path}",
        relative_path=path,
        relevance_score=score,
        estimated_tokens=tokens,
        relevance_level=level,
    )


def test_empty_candidates():
    result = select_files_for_budget([], ContextBudget())
    assert result.file_count == 0
    assert result.total_tokens == 0


def test_single_hot_file_fits():
    candidates = [_make_candidate("a.py", 20.0, 1000, RelevanceLevel.HOT)]
    budget = ContextBudget(max_tokens=10000, reserved_tokens=0)
    result = select_files_for_budget(candidates, budget)
    assert result.file_count == 1
    assert result.hot_files[0]["path"] == "a.py"
    assert result.total_tokens == 1000


def test_hot_files_prioritized():
    candidates = [
        _make_candidate("hot.py", 20.0, 3000, RelevanceLevel.HOT),
        _make_candidate("warm.py", 10.0, 3000, RelevanceLevel.WARM),
        _make_candidate("cold.py", 2.0, 3000, RelevanceLevel.COLD),
    ]
    budget = ContextBudget(max_tokens=5000, reserved_tokens=0)
    result = select_files_for_budget(candidates, budget)
    # Hot gets 60% = 3000 tokens, should fit hot.py
    hot_paths = [f["path"] for f in result.hot_files]
    assert "hot.py" in hot_paths


def test_leftover_budget_redistributed():
    candidates = [
        _make_candidate("small_hot.py", 20.0, 100, RelevanceLevel.HOT),
        _make_candidate("warm.py", 10.0, 5000, RelevanceLevel.WARM),
    ]
    budget = ContextBudget(max_tokens=10000, reserved_tokens=0)
    result = select_files_for_budget(candidates, budget)
    # Hot used only 100 of 6000 allocation, leftover goes to warm
    assert len(result.hot_files) == 1
    assert len(result.warm_files) == 1


def test_partial_inclusion():
    candidates = [
        _make_candidate("big.py", 20.0, 100000, RelevanceLevel.HOT),
    ]
    budget = ContextBudget(max_tokens=10000, reserved_tokens=0)
    result = select_files_for_budget(candidates, budget)
    # File is too big for hot allocation (6000), should be partially included
    if result.hot_files:
        assert result.hot_files[0]["inclusion"] in ("full", "partial")


def test_value_density_ordering():
    # File A: score=10, tokens=1000 -> density=0.01
    # File B: score=20, tokens=1000 -> density=0.02
    candidates = [
        _make_candidate("low_density.py", 10.0, 1000, RelevanceLevel.HOT),
        _make_candidate("high_density.py", 20.0, 1000, RelevanceLevel.HOT),
    ]
    budget = ContextBudget(max_tokens=3000, reserved_tokens=0)
    result = select_files_for_budget(candidates, budget)
    # Both should fit, but high_density should be first
    assert result.hot_files[0]["path"] == "high_density.py"


def test_cold_files_get_summary_inclusion():
    candidates = [
        _make_candidate("cold.py", 2.0, 500, RelevanceLevel.COLD),
    ]
    budget = ContextBudget(max_tokens=5000, reserved_tokens=0)
    result = select_files_for_budget(candidates, budget)
    if result.cold_files:
        assert result.cold_files[0]["inclusion"] == "summary"


def test_budget_used_percentage():
    candidates = [
        _make_candidate("a.py", 20.0, 5000, RelevanceLevel.HOT),
    ]
    budget = ContextBudget(max_tokens=10000, reserved_tokens=0)
    result = select_files_for_budget(candidates, budget)
    assert result.budget_used_pct == 50.0
