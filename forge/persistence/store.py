"""SQLite-based persistence for file states and events."""

from __future__ import annotations

import json
import os
import sqlite3
import time

from forge.config import EVENT_PRUNE_AGE_SECONDS, MAX_PERSISTED_EVENTS
from forge.relevance.models import FileEvent, FileState, RelevanceLevel


class ForgeStore:
    """Persists file relevance state across sessions using SQLite.

    Database is stored at .forge/forge.db in the workspace root.
    """

    def __init__(self, workspace_root: str):
        db_dir = os.path.join(workspace_root, ".forge")
        os.makedirs(db_dir, exist_ok=True)
        self.db_path = os.path.join(db_dir, "forge.db")
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self._init_schema()

    def _init_schema(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS file_states (
                file_path TEXT PRIMARY KEY,
                state_json TEXT NOT NULL,
                updated_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                file_path TEXT NOT NULL,
                event_type TEXT NOT NULL,
                timestamp REAL NOT NULL,
                metadata_json TEXT
            );
            CREATE TABLE IF NOT EXISTS config (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_events_timestamp
                ON events(timestamp);
        """
        )
        self.conn.commit()

    def save_file_state(self, file_state: FileState) -> None:
        """Persist a file's state."""
        state_dict = {
            "file_path": file_state.file_path,
            "relative_path": file_state.relative_path,
            "last_edited": file_state.last_edited,
            "last_viewed": file_state.last_viewed,
            "last_saved": file_state.last_saved,
            "edit_count": file_state.edit_count,
            "view_count": file_state.view_count,
            "save_count": file_state.save_count,
            "imports": file_state.imports,
            "imported_by": file_state.imported_by,
            "debug_boost": file_state.debug_boost,
            "debug_boost_expires": file_state.debug_boost_expires,
            "language": file_state.language,
            "file_size_bytes": file_state.file_size_bytes,
            "estimated_tokens": file_state.estimated_tokens,
            "pinned": file_state.pinned,
        }
        self.conn.execute(
            "INSERT OR REPLACE INTO file_states (file_path, state_json, updated_at) VALUES (?, ?, ?)",
            (file_state.file_path, json.dumps(state_dict), time.time()),
        )
        self.conn.commit()

    def load_all_states(self) -> list[FileState]:
        """Load all file states from previous session."""
        cursor = self.conn.execute("SELECT state_json FROM file_states")
        states: list[FileState] = []
        for (state_json,) in cursor.fetchall():
            try:
                d = json.loads(state_json)
                state = FileState(
                    file_path=d["file_path"],
                    relative_path=d["relative_path"],
                    last_edited=d.get("last_edited", 0.0),
                    last_viewed=d.get("last_viewed", 0.0),
                    last_saved=d.get("last_saved", 0.0),
                    edit_count=d.get("edit_count", 0),
                    view_count=d.get("view_count", 0),
                    save_count=d.get("save_count", 0),
                    imports=d.get("imports", []),
                    imported_by=d.get("imported_by", []),
                    debug_boost=d.get("debug_boost", 0.0),
                    debug_boost_expires=d.get("debug_boost_expires", 0.0),
                    language=d.get("language", ""),
                    file_size_bytes=d.get("file_size_bytes", 0),
                    estimated_tokens=d.get("estimated_tokens", 0),
                    pinned=d.get("pinned", False),
                )
                states.append(state)
            except (json.JSONDecodeError, KeyError):
                continue
        return states

    def save_event(self, event: FileEvent) -> None:
        """Persist an event for replay on restart."""
        self.conn.execute(
            "INSERT INTO events (file_path, event_type, timestamp, metadata_json) VALUES (?, ?, ?, ?)",
            (
                event.file_path,
                event.event_type,
                event.timestamp,
                json.dumps(event.metadata) if event.metadata else None,
            ),
        )
        self.conn.commit()

    def load_recent_events(self, limit: int = MAX_PERSISTED_EVENTS) -> list[FileEvent]:
        """Load recent events for replay."""
        cursor = self.conn.execute(
            "SELECT file_path, event_type, timestamp, metadata_json FROM events ORDER BY timestamp DESC LIMIT ?",
            (limit,),
        )
        events: list[FileEvent] = []
        for file_path, event_type, timestamp, metadata_json in cursor.fetchall():
            metadata = json.loads(metadata_json) if metadata_json else {}
            events.append(
                FileEvent(
                    file_path=file_path,
                    event_type=event_type,
                    timestamp=timestamp,
                    metadata=metadata,
                )
            )
        # Return in chronological order
        events.reverse()
        return events

    def prune_old_events(self, max_age_seconds: float = EVENT_PRUNE_AGE_SECONDS) -> int:
        """Remove events older than max_age. Returns number of events pruned."""
        cutoff = time.time() - max_age_seconds
        cursor = self.conn.execute("DELETE FROM events WHERE timestamp < ?", (cutoff,))
        self.conn.commit()
        return cursor.rowcount

    def get_config(self, key: str, default: str = "") -> str:
        """Get a config value."""
        cursor = self.conn.execute("SELECT value FROM config WHERE key = ?", (key,))
        row = cursor.fetchone()
        return row[0] if row else default

    def set_config(self, key: str, value: str) -> None:
        """Set a config value."""
        self.conn.execute(
            "INSERT OR REPLACE INTO config (key, value) VALUES (?, ?)",
            (key, value),
        )
        self.conn.commit()

    def close(self) -> None:
        """Close the database connection."""
        self.conn.close()
