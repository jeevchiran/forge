"""Tiered greedy knapsack algorithm for file selection within a token budget."""

from __future__ import annotations

from forge.config import MIN_PARTIAL_TOKENS
from forge.relevance.models import ContextBudget, ContextResult, FileCandidate, RelevanceLevel


def select_files_for_budget(
    candidates: list[FileCandidate],
    budget: ContextBudget,
) -> ContextResult:
    """Select files to include within the token budget.

    Algorithm:
    1. Separate candidates into hot/warm/cold buckets
    2. Within each bucket, sort by value density (score / tokens)
    3. Fill each bucket's allocation greedily
    4. Redistribute unused budget to the next bucket
    5. For files that don't fully fit, include truncated content
    """
    hot = sorted(
        [c for c in candidates if c.relevance_level == RelevanceLevel.HOT],
        key=lambda c: c.relevance_score / max(c.estimated_tokens, 1),
        reverse=True,
    )
    warm = sorted(
        [c for c in candidates if c.relevance_level == RelevanceLevel.WARM],
        key=lambda c: c.relevance_score / max(c.estimated_tokens, 1),
        reverse=True,
    )
    cold = sorted(
        [c for c in candidates if c.relevance_level == RelevanceLevel.COLD],
        key=lambda c: c.relevance_score / max(c.estimated_tokens, 1),
        reverse=True,
    )

    hot_budget = budget.hot_budget
    warm_budget_base = budget.warm_budget
    cold_budget_base = budget.cold_budget

    # Fill hot bucket
    hot_selected, hot_used = _fill_bucket(hot, hot_budget, include_full=True)
    hot_leftover = hot_budget - hot_used

    # Redistribute unused hot budget to warm
    warm_budget = warm_budget_base + hot_leftover
    warm_selected, warm_used = _fill_bucket(warm, warm_budget, include_full=True)
    warm_leftover = warm_budget - warm_used

    # Redistribute unused warm budget to cold
    cold_budget = cold_budget_base + warm_leftover
    cold_selected, cold_used = _fill_bucket(cold, cold_budget, include_full=False)

    total_tokens = hot_used + warm_used + cold_used
    available = budget.available_tokens

    return ContextResult(
        hot_files=hot_selected,
        warm_files=warm_selected,
        cold_files=cold_selected,
        total_tokens=total_tokens,
        budget_used_pct=round(total_tokens / max(available, 1) * 100, 1),
        file_count=len(hot_selected) + len(warm_selected) + len(cold_selected),
    )


def _fill_bucket(
    candidates: list[FileCandidate],
    budget: int,
    include_full: bool,
) -> tuple[list[dict], int]:
    """Greedily fill a bucket with files up to the budget.

    Args:
        candidates: Sorted list of file candidates (by value density, descending).
        budget: Token budget for this bucket.
        include_full: If True, include full file content. If False, summaries only.

    Returns:
        Tuple of (selected file dicts, tokens used).
    """
    selected: list[dict] = []
    used = 0

    for candidate in candidates:
        if used >= budget:
            break

        remaining = budget - used

        if candidate.estimated_tokens <= remaining:
            # File fits entirely
            selected.append({
                "path": candidate.relative_path,
                "tokens": candidate.estimated_tokens,
                "score": round(candidate.relevance_score, 2),
                "inclusion": "full" if include_full else "summary",
            })
            used += candidate.estimated_tokens
        elif include_full and remaining > MIN_PARTIAL_TOKENS:
            # File doesn't fully fit, but include partial content
            selected.append({
                "path": candidate.relative_path,
                "tokens": remaining,
                "score": round(candidate.relevance_score, 2),
                "inclusion": "partial",
                "truncated_at_chars": int(remaining * 3.8),  # Approximate char limit
            })
            used += remaining
            break  # No more room after partial inclusion

    return selected, used
