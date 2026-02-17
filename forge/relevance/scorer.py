"""Relevance scoring algorithm with time decay and frequency weighting."""

from __future__ import annotations

import math
import time

from forge.config import (
    DEBUG_BOOST_DURATION,
    DECAY_HALF_LIFE,
    EVENT_WEIGHTS,
    HOT_THRESHOLD,
    IMPORTED_BY_BONUS,
    IMPORTS_BONUS,
    WARM_THRESHOLD,
)
from forge.relevance.models import FileState, RelevanceLevel

LN2 = 0.6931471805599453


def time_decay(event_time: float, half_life: float, now: float | None = None) -> float:
    """Exponential decay based on time elapsed since event.

    Returns a value in (0, 1] where 1 means the event just happened
    and 0.5 means one half-life has passed.
    """
    if event_time <= 0:
        return 0.0
    if now is None:
        now = time.time()
    elapsed = max(now - event_time, 0)
    return math.exp(-LN2 * elapsed / half_life)


def compute_relevance_score(file_state: FileState, now: float | None = None) -> float:
    """Compute composite relevance score for a file.

    Score = sum of (weight * decay * frequency_factor) for each event type
          + dependency_bonus
          + debug_boost (time-limited)

    Pinned files get a minimum score equal to HOT_THRESHOLD to stay hot.
    """
    if now is None:
        now = time.time()

    score = 0.0

    # Edit component
    if file_state.last_edited > 0:
        decay = time_decay(file_state.last_edited, DECAY_HALF_LIFE["edit"], now)
        freq = math.log1p(file_state.edit_count)
        score += EVENT_WEIGHTS["edit"] * decay * freq

    # Save component
    if file_state.last_saved > 0:
        decay = time_decay(file_state.last_saved, DECAY_HALF_LIFE["save"], now)
        freq = math.log1p(file_state.save_count)
        score += EVENT_WEIGHTS["save"] * decay * freq

    # View component
    if file_state.last_viewed > 0:
        decay = time_decay(file_state.last_viewed, DECAY_HALF_LIFE["view"], now)
        freq = math.log1p(file_state.view_count)
        score += EVENT_WEIGHTS["view"] * decay * freq

    # Dependency bonus
    dep_bonus = len(file_state.imported_by) * IMPORTED_BY_BONUS + len(file_state.imports) * IMPORTS_BONUS
    score += dep_bonus

    # Debug boost with linear decay
    if file_state.debug_boost > 0 and now < file_state.debug_boost_expires:
        remaining_ratio = (file_state.debug_boost_expires - now) / DEBUG_BOOST_DURATION
        score += file_state.debug_boost * max(remaining_ratio, 0)

    # Pinned files always stay hot
    if file_state.pinned:
        score = max(score, HOT_THRESHOLD)

    return score


def classify_relevance(
    score: float,
    hot_threshold: float = HOT_THRESHOLD,
    warm_threshold: float = WARM_THRESHOLD,
) -> RelevanceLevel:
    """Classify a file into hot/warm/cold based on its score."""
    if score >= hot_threshold:
        return RelevanceLevel.HOT
    elif score >= warm_threshold:
        return RelevanceLevel.WARM
    else:
        return RelevanceLevel.COLD
