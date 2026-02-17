"""Tests for the relevance scoring algorithm."""

import time

from forge.relevance.models import FileState, RelevanceLevel
from forge.relevance.scorer import (
    classify_relevance,
    compute_relevance_score,
    time_decay,
)


def test_time_decay_at_zero_elapsed():
    now = time.time()
    # Event just happened — decay should be ~1.0
    result = time_decay(now, half_life=600, now=now)
    assert abs(result - 1.0) < 0.001


def test_time_decay_after_one_half_life():
    now = time.time()
    event_time = now - 600  # 600 seconds ago, half_life=600
    result = time_decay(event_time, half_life=600, now=now)
    assert abs(result - 0.5) < 0.01


def test_time_decay_after_two_half_lives():
    now = time.time()
    event_time = now - 1200  # Two half-lives
    result = time_decay(event_time, half_life=600, now=now)
    assert abs(result - 0.25) < 0.01


def test_time_decay_no_event():
    # event_time=0 means no event
    result = time_decay(0, half_life=600)
    assert result == 0.0


def test_score_freshly_edited_file():
    now = time.time()
    state = FileState(
        file_path="/test/file.py",
        relative_path="file.py",
        last_edited=now,
        edit_count=1,
    )
    score = compute_relevance_score(state, now=now)
    # edit weight=10, decay=1.0, freq=log1p(1)~0.693
    # Score should be around 6.93
    assert score > 5.0


def test_score_multiple_edits_higher():
    now = time.time()
    state_one_edit = FileState(
        file_path="/test/a.py",
        relative_path="a.py",
        last_edited=now,
        edit_count=1,
    )
    state_many_edits = FileState(
        file_path="/test/b.py",
        relative_path="b.py",
        last_edited=now,
        edit_count=10,
    )
    score_one = compute_relevance_score(state_one_edit, now=now)
    score_many = compute_relevance_score(state_many_edits, now=now)
    assert score_many > score_one


def test_score_decays_over_time():
    now = time.time()
    state = FileState(
        file_path="/test/file.py",
        relative_path="file.py",
        last_edited=now - 300,  # 5 minutes ago
        edit_count=1,
    )
    score_now = compute_relevance_score(state, now=now)
    score_later = compute_relevance_score(state, now=now + 600)
    assert score_now > score_later


def test_debug_boost_increases_score():
    now = time.time()
    state_no_debug = FileState(
        file_path="/test/a.py",
        relative_path="a.py",
        last_viewed=now,
        view_count=1,
    )
    state_with_debug = FileState(
        file_path="/test/b.py",
        relative_path="b.py",
        last_viewed=now,
        view_count=1,
        debug_boost=15.0,
        debug_boost_expires=now + 1200,
    )
    score_no = compute_relevance_score(state_no_debug, now=now)
    score_with = compute_relevance_score(state_with_debug, now=now)
    assert score_with > score_no


def test_debug_boost_expires():
    now = time.time()
    state = FileState(
        file_path="/test/file.py",
        relative_path="file.py",
        debug_boost=15.0,
        debug_boost_expires=now - 1,  # Already expired
    )
    score = compute_relevance_score(state, now=now)
    # With no other events and expired debug, score should just be dep bonus (0)
    assert score < 1.0


def test_pinned_file_stays_hot():
    now = time.time()
    state = FileState(
        file_path="/test/file.py",
        relative_path="file.py",
        pinned=True,
        # No recent activity
    )
    score = compute_relevance_score(state, now=now)
    assert score >= 15.0  # HOT_THRESHOLD


def test_dependency_bonus():
    now = time.time()
    state = FileState(
        file_path="/test/file.py",
        relative_path="file.py",
        imported_by=["a.py", "b.py", "c.py"],
        imports=["d.py"],
    )
    score = compute_relevance_score(state, now=now)
    # 3 * 1.5 + 1 * 0.5 = 5.0
    assert abs(score - 5.0) < 0.01


def test_classify_hot():
    assert classify_relevance(20.0) == RelevanceLevel.HOT


def test_classify_warm():
    assert classify_relevance(10.0) == RelevanceLevel.WARM


def test_classify_cold():
    assert classify_relevance(2.0) == RelevanceLevel.COLD


def test_classify_boundary_hot():
    assert classify_relevance(15.0) == RelevanceLevel.HOT


def test_classify_boundary_warm():
    assert classify_relevance(5.0) == RelevanceLevel.WARM
