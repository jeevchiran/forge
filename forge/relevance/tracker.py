"""RelevanceTracker: records events, manages file states, recomputes scores."""

from __future__ import annotations

import os
import threading
import time
from typing import TYPE_CHECKING

from forge.config import DEBUG_BOOST_DURATION, EVENT_WEIGHTS, EXTENSION_TO_LANGUAGE
from forge.relevance.models import FileEvent, FileState, RelevanceLevel
from forge.relevance.scorer import classify_relevance, compute_relevance_score
from forge.tokens.estimator import estimate_file_tokens

if TYPE_CHECKING:
    from forge.persistence.store import ForgeStore


class RelevanceTracker:
    """Central tracker that maintains relevance state for all workspace files."""

    def __init__(self, workspace_root: str, store: ForgeStore | None = None):
        self.workspace_root = os.path.normpath(workspace_root)
        self.store = store
        self._files: dict[str, FileState] = {}  # absolute path -> FileState
        self._lock = threading.Lock()

    def record_event(self, event: FileEvent) -> None:
        """Record a file interaction event and update the file's state."""
        with self._lock:
            abs_path = os.path.normpath(event.file_path)
            file_state = self._get_or_create(abs_path)

            if event.event_type == "edit":
                file_state.last_edited = event.timestamp
                file_state.edit_count += 1
            elif event.event_type == "save":
                file_state.last_saved = event.timestamp
                file_state.save_count += 1
            elif event.event_type == "view":
                file_state.last_viewed = event.timestamp
                file_state.view_count += 1
            elif event.event_type == "debug_hit":
                boost = EVENT_WEIGHTS.get("debug_hit", 15.0)
                file_state.debug_boost = boost
                file_state.debug_boost_expires = event.timestamp + DEBUG_BOOST_DURATION
            elif event.event_type == "error":
                # Errors give a moderate view-like boost
                file_state.last_viewed = max(file_state.last_viewed, event.timestamp)
                file_state.view_count += 1

            # Recompute score for this file immediately
            file_state.relevance_score = compute_relevance_score(file_state, event.timestamp)
            file_state.relevance_level = classify_relevance(file_state.relevance_score)

            # Persist event
            if self.store:
                self.store.save_event(event)

    def recompute_all_scores(self, now: float | None = None) -> None:
        """Recompute relevance scores for all tracked files."""
        if now is None:
            now = time.time()
        with self._lock:
            for file_state in self._files.values():
                file_state.relevance_score = compute_relevance_score(file_state, now)
                file_state.relevance_level = classify_relevance(file_state.relevance_score)

    def get_file(self, path: str) -> FileState | None:
        """Get the state of a specific file by absolute or relative path."""
        with self._lock:
            # Try absolute path first
            abs_path = os.path.normpath(path)
            if abs_path in self._files:
                return self._files[abs_path]
            # Try as relative path
            full_path = os.path.normpath(os.path.join(self.workspace_root, path))
            return self._files.get(full_path)

    def get_all_files(self) -> list[FileState]:
        """Get all tracked file states, sorted by relevance score descending."""
        with self._lock:
            files = list(self._files.values())
        files.sort(key=lambda f: f.relevance_score, reverse=True)
        return files

    def get_files_by_level(self, level: RelevanceLevel) -> list[FileState]:
        """Get tracked files filtered by relevance level."""
        return [f for f in self.get_all_files() if f.relevance_level == level]

    def pin_file(self, path: str) -> bool:
        """Pin a file so it always stays hot."""
        with self._lock:
            file_state = self._resolve_file(path)
            if file_state is None:
                # Create entry for the file
                abs_path = os.path.normpath(os.path.join(self.workspace_root, path))
                if not os.path.isfile(abs_path):
                    return False
                file_state = self._get_or_create(abs_path)
            file_state.pinned = True
            file_state.relevance_score = compute_relevance_score(file_state)
            file_state.relevance_level = classify_relevance(file_state.relevance_score)
            return True

    def unpin_file(self, path: str) -> bool:
        """Unpin a previously pinned file."""
        with self._lock:
            file_state = self._resolve_file(path)
            if file_state is None:
                return False
            file_state.pinned = False
            file_state.relevance_score = compute_relevance_score(file_state)
            file_state.relevance_level = classify_relevance(file_state.relevance_score)
            return True

    def update_dependencies(self, file_path: str, imports: list[str], imported_by: list[str]) -> None:
        """Update dependency information for a file."""
        with self._lock:
            abs_path = os.path.normpath(file_path)
            file_state = self._files.get(abs_path)
            if file_state:
                file_state.imports = imports
                file_state.imported_by = imported_by

    def get_status_summary(self) -> dict:
        """Get a summary of current state for the sidebar UI."""
        self.recompute_all_scores()
        files = self.get_all_files()

        hot_files = [f for f in files if f.relevance_level == RelevanceLevel.HOT]
        warm_files = [f for f in files if f.relevance_level == RelevanceLevel.WARM]
        cold_files = [f for f in files if f.relevance_level == RelevanceLevel.COLD]

        total_tokens = sum(f.estimated_tokens for f in files)

        return {
            "hot_count": len(hot_files),
            "warm_count": len(warm_files),
            "cold_count": len(cold_files),
            "total_tracked": len(files),
            "total_tokens": total_tokens,
            "files": [
                {
                    "relative_path": f.relative_path,
                    "score": round(f.relevance_score, 2),
                    "level": f.relevance_level.value,
                    "tokens": f.estimated_tokens,
                    "pinned": f.pinned,
                }
                for f in files[:50]  # Limit for UI performance
            ],
        }

    def restore_from_store(self) -> None:
        """Restore file states from persistence store."""
        if not self.store:
            return
        states = self.store.load_all_states()
        with self._lock:
            for state in states:
                abs_path = os.path.normpath(state.file_path)
                self._files[abs_path] = state
        self.recompute_all_scores()

    def save_to_store(self) -> None:
        """Persist all file states to the store."""
        if not self.store:
            return
        with self._lock:
            for file_state in self._files.values():
                self.store.save_file_state(file_state)

    def _get_or_create(self, abs_path: str) -> FileState:
        """Get existing file state or create a new one. Must hold _lock."""
        if abs_path in self._files:
            return self._files[abs_path]

        rel_path = os.path.relpath(abs_path, self.workspace_root).replace("\\", "/")
        ext = os.path.splitext(abs_path)[1].lower()
        language = EXTENSION_TO_LANGUAGE.get(ext, "")

        file_state = FileState(
            file_path=abs_path,
            relative_path=rel_path,
            language=language,
            estimated_tokens=estimate_file_tokens(abs_path),
        )

        try:
            file_state.file_size_bytes = os.path.getsize(abs_path)
        except OSError:
            pass

        self._files[abs_path] = file_state
        return file_state

    def _resolve_file(self, path: str) -> FileState | None:
        """Resolve a path (absolute or relative) to a FileState. Must hold _lock."""
        abs_path = os.path.normpath(path)
        if abs_path in self._files:
            return self._files[abs_path]
        full_path = os.path.normpath(os.path.join(self.workspace_root, path))
        return self._files.get(full_path)
