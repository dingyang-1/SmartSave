from __future__ import annotations

import sqlite3
import time
from pathlib import Path

from .models import Folder, Grant, GrantKind, Rule, SaveEvent

_SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS grants (id TEXT PRIMARY KEY, path TEXT NOT NULL, label TEXT NOT NULL, kind TEXT NOT NULL, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS folders (id TEXT PRIMARY KEY, grant_id TEXT NOT NULL REFERENCES grants(id) ON DELETE CASCADE, path TEXT NOT NULL, label TEXT NOT NULL, pinned INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS rules (id TEXT PRIMARY KEY, keyword TEXT NOT NULL, extension TEXT NOT NULL, folder_id TEXT NOT NULL REFERENCES folders(id) ON DELETE CASCADE, enabled INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY, request_id TEXT NOT NULL, filename TEXT NOT NULL, folder_id TEXT NOT NULL, state TEXT NOT NULL, created REAL NOT NULL);
CREATE INDEX IF NOT EXISTS events_folder_time ON events(folder_id, created DESC);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS operations (id TEXT PRIMARY KEY, source TEXT NOT NULL, target TEXT NOT NULL, source_hash TEXT NOT NULL, state TEXT NOT NULL, created REAL NOT NULL, undo_until REAL NOT NULL);
"""


class Database:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(path, timeout=15, isolation_level=None)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA journal_mode=WAL")
        self.connection.execute("PRAGMA busy_timeout=15000")
        self.connection.executescript(_SCHEMA)

    def close(self) -> None:
        self.connection.close()

    def add_grant(self, grant: Grant) -> None:
        self.connection.execute("INSERT OR REPLACE INTO grants VALUES (?, ?, ?, ?, ?)", (grant.id, str(grant.path), grant.label, grant.kind.value, time.time()))

    def grants(self) -> list[Grant]:
        rows = self.connection.execute("SELECT * FROM grants ORDER BY created").fetchall()
        return [Grant(row["id"], Path(row["path"]), row["label"], GrantKind(row["kind"])) for row in rows]

    def remove_grant(self, grant_id: str) -> None:
        self.connection.execute("DELETE FROM grants WHERE id=?", (grant_id,))

    def add_folder(self, folder: Folder) -> None:
        self.connection.execute("INSERT OR REPLACE INTO folders VALUES (?, ?, ?, ?, ?)", (folder.id, folder.grant_id, str(folder.path), folder.label, int(folder.pinned)))

    def folders(self) -> list[Folder]:
        rows = self.connection.execute("SELECT * FROM folders ORDER BY pinned DESC, path").fetchall()
        return [Folder(row["id"], row["grant_id"], Path(row["path"]), row["label"], bool(row["pinned"])) for row in rows]

    def pin(self, folder_id: str) -> None:
        self.connection.execute("UPDATE folders SET pinned=1-pinned WHERE id=?", (folder_id,))

    def add_rule(self, rule: Rule) -> None:
        self.connection.execute("INSERT OR REPLACE INTO rules VALUES (?, ?, ?, ?, ?)", (rule.id, rule.keyword, rule.extension, rule.folder_id, int(rule.enabled)))

    def rules(self) -> list[Rule]:
        rows = self.connection.execute("SELECT * FROM rules ORDER BY keyword").fetchall()
        return [Rule(row["id"], row["keyword"], row["extension"], row["folder_id"], bool(row["enabled"])) for row in rows]

    def record_save(self, event: SaveEvent) -> None:
        self.connection.execute("INSERT OR IGNORE INTO events VALUES (?, ?, ?, ?, ?, ?)", (event.event_id, event.request_id, event.filename, event.folder_id, event.state, event.created_at))

    def recent_folder_ids(self, limit: int = 20) -> list[str]:
        rows = self.connection.execute("SELECT folder_id FROM events WHERE state='saved' ORDER BY created DESC LIMIT ?", (limit,)).fetchall()
        return [row[0] for row in rows]

    def folder_save_count(self, folder_id: str, since: float) -> int:
        return int(self.connection.execute("SELECT COUNT(*) FROM events WHERE folder_id=? AND state='saved' AND created>=?", (folder_id, since)).fetchone()[0])

    def save_events(self) -> list[SaveEvent]:
        rows = self.connection.execute("SELECT * FROM events ORDER BY created").fetchall()
        return [SaveEvent(row["id"], row["request_id"], row["filename"], row["folder_id"], row["state"], row["created"]) for row in rows]

    def clear_learning(self) -> None:
        self.connection.execute("DELETE FROM events WHERE state='saved'")

    def close_context(self) -> None:
        self.connection.commit()
