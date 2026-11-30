"""SQLite persistence for files, taxonomy approvals, corrections, and operations."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1


class Repository:
    """Own a connection to the local organizer database."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path).expanduser()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.path)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys = ON")
        self.connection.execute("PRAGMA journal_mode = WAL")
        self._initialize()

    def close(self) -> None:
        """Close the database connection."""
        self.connection.close()

    def __enter__(self) -> Repository:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def _initialize(self) -> None:
        self.connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS app_meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS categories (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL COLLATE NOCASE UNIQUE,
                approved INTEGER NOT NULL DEFAULT 0 CHECK (approved IN (0, 1)),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS subcategories (
                id INTEGER PRIMARY KEY,
                category_id INTEGER NOT NULL REFERENCES categories(id),
                name TEXT NOT NULL COLLATE NOCASE,
                approved INTEGER NOT NULL DEFAULT 0 CHECK (approved IN (0, 1)),
                UNIQUE(category_id, name)
            );
            CREATE TABLE IF NOT EXISTS category_suggestions (
                id INTEGER PRIMARY KEY,
                category_name TEXT NOT NULL,
                subcategory_name TEXT,
                status TEXT NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending', 'approved', 'rejected')),
                rationale TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                decided_at TEXT
            );
            CREATE TABLE IF NOT EXISTS files (
                id INTEGER PRIMARY KEY,
                source_path TEXT NOT NULL,
                current_path TEXT NOT NULL,
                sha256 TEXT,
                size_bytes INTEGER NOT NULL DEFAULT 0 CHECK(size_bytes >= 0),
                media_type TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'discovered'
                    CHECK (status IN ('discovered', 'classified', 'review', 'moving', 'organized', 'error')),
                category_id INTEGER REFERENCES categories(id),
                subcategory_id INTEGER REFERENCES subcategories(id),
                confidence REAL CHECK (confidence IS NULL OR confidence BETWEEN 0 AND 1),
                reason TEXT NOT NULL DEFAULT '',
                discovered_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS files_status_idx ON files(status, discovered_at);
            CREATE INDEX IF NOT EXISTS files_sha_idx ON files(sha256);
            CREATE TABLE IF NOT EXISTS tags (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL COLLATE NOCASE UNIQUE,
                approved INTEGER NOT NULL DEFAULT 0 CHECK (approved IN (0, 1))
            );
            CREATE TABLE IF NOT EXISTS file_tags (
                file_id INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
                tag_id INTEGER NOT NULL REFERENCES tags(id),
                PRIMARY KEY(file_id, tag_id)
            );
            CREATE TABLE IF NOT EXISTS corrections (
                id INTEGER PRIMARY KEY,
                sha256 TEXT NOT NULL,
                category_id INTEGER NOT NULL REFERENCES categories(id),
                subcategory_id INTEGER REFERENCES subcategories(id),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(sha256, category_id, subcategory_id)
            );
            CREATE INDEX IF NOT EXISTS corrections_sha_idx ON corrections(sha256);
            CREATE TABLE IF NOT EXISTS operations (
                id INTEGER PRIMARY KEY,
                file_id INTEGER NOT NULL REFERENCES files(id),
                source_path TEXT NOT NULL,
                destination_path TEXT NOT NULL,
                sha256 TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending', 'copying', 'copied', 'complete', 'needs_review', 'failed')),
                error TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS history (
                id INTEGER PRIMARY KEY,
                file_id INTEGER REFERENCES files(id),
                action TEXT NOT NULL,
                details TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        row = self.connection.execute(
            "SELECT value FROM app_meta WHERE key = 'schema_version'"
        ).fetchone()
        if row is None:
            self.connection.execute(
                "INSERT INTO app_meta(key, value) VALUES('schema_version', ?)",
                (str(SCHEMA_VERSION),),
            )
        elif int(row["value"]) != SCHEMA_VERSION:
            raise RuntimeError(f"Unsupported database schema version: {row['value']}")
        self.connection.commit()

    def seed_taxonomy(self, taxonomy: dict[str, list[str]]) -> None:
        """Insert bundled starter categories without overwriting user decisions."""
        with self.connection:
            for category_name, subcategory_names in taxonomy.items():
                self.connection.execute(
                    "INSERT OR IGNORE INTO categories(name, approved) VALUES(?, 1)",
                    (category_name,),
                )
                category_id = self.connection.execute(
                    "SELECT id FROM categories WHERE name = ?", (category_name,)
                ).fetchone()["id"]
                for subcategory_name in subcategory_names:
                    self.connection.execute(
                        """INSERT OR IGNORE INTO subcategories(category_id, name, approved)
                           VALUES(?, ?, 1)""",
                        (category_id, subcategory_name),
                    )

    def approved_taxonomy(self) -> dict[str, list[str]]:
        """Return only explicitly approved categories and subcategories."""
        result: dict[str, list[str]] = {}
        rows = self.connection.execute(
            """SELECT c.id, c.name, s.name AS subcategory
               FROM categories c LEFT JOIN subcategories s
                 ON s.category_id = c.id AND s.approved = 1
               WHERE c.approved = 1 ORDER BY c.name, s.name"""
        )
        for row in rows:
            result.setdefault(row["name"], [])
            if row["subcategory"] is not None:
                result[row["name"]].append(row["subcategory"])
        return result

    def suggest_category(
        self, category: str, subcategory: str | None = None, rationale: str = ""
    ) -> int:
        """Queue an AI suggestion; suggestions never become active implicitly."""
        cursor = self.connection.execute(
            """INSERT INTO category_suggestions(category_name, subcategory_name, rationale)
               VALUES(?, ?, ?)""",
            (category.strip(), subcategory.strip() if subcategory else None, rationale.strip()),
        )
        self.connection.commit()
        return int(cursor.lastrowid)

    def decide_suggestion(self, suggestion_id: int, *, approve: bool) -> None:
        """Record a human decision and activate the category only on approval."""
        suggestion = self.connection.execute(
            "SELECT * FROM category_suggestions WHERE id = ?", (suggestion_id,)
        ).fetchone()
        if suggestion is None:
            raise KeyError(f"Unknown suggestion: {suggestion_id}")
        if suggestion["status"] != "pending":
            raise ValueError("Suggestion has already been decided")
        with self.connection:
            if approve:
                self.connection.execute(
                    "INSERT OR IGNORE INTO categories(name, approved) VALUES(?, 1)",
                    (suggestion["category_name"],),
                )
                category = self.connection.execute(
                    "SELECT id FROM categories WHERE name = ?",
                    (suggestion["category_name"],),
                ).fetchone()
                self.connection.execute(
                    "UPDATE categories SET approved = 1 WHERE id = ?", (category["id"],)
                )
                if suggestion["subcategory_name"]:
                    self.connection.execute(
                        """INSERT OR IGNORE INTO subcategories(category_id, name, approved)
                           VALUES(?, ?, 1)""",
                        (category["id"], suggestion["subcategory_name"]),
                    )
                    self.connection.execute(
                        """UPDATE subcategories SET approved = 1
                           WHERE category_id = ? AND name = ?""",
                        (category["id"], suggestion["subcategory_name"]),
                    )
            self.connection.execute(
                """UPDATE category_suggestions
                   SET status = ?, decided_at = CURRENT_TIMESTAMP WHERE id = ?""",
                ("approved" if approve else "rejected", suggestion_id),
            )

    def pending_suggestions(self) -> list[dict[str, Any]]:
        """Return category suggestions waiting for a user's decision."""
        rows = self.connection.execute(
            """SELECT id, category_name, subcategory_name, rationale, created_at
               FROM category_suggestions WHERE status = 'pending' ORDER BY id"""
        )
        return [dict(row) for row in rows]

    def add_file(
        self,
        source_path: str,
        *,
        size_bytes: int,
        media_type: str = "",
        sha256: str | None = None,
    ) -> int:
        """Register a discovered file without classifying or moving it."""
        cursor = self.connection.execute(
            """INSERT INTO files(source_path, current_path, size_bytes, media_type, sha256)
               VALUES(?, ?, ?, ?, ?)""",
            (source_path, source_path, size_bytes, media_type, sha256),
        )
        self.connection.commit()
        return int(cursor.lastrowid)

    def save_correction(self, sha256: str, category: str, subcategory: str | None) -> None:
        """Save a user's classification for reuse on identical content."""
        category_row = self.connection.execute(
            "SELECT id FROM categories WHERE name = ? AND approved = 1", (category,)
        ).fetchone()
        if category_row is None:
            raise ValueError("Correction must use an approved category")
        subcategory_id = None
        if subcategory:
            subcategory_row = self.connection.execute(
                """SELECT id FROM subcategories
                   WHERE category_id = ? AND name = ? AND approved = 1""",
                (category_row["id"], subcategory),
            ).fetchone()
            if subcategory_row is None:
                raise ValueError("Correction must use an approved subcategory")
            subcategory_id = subcategory_row["id"]
        self.connection.execute(
            """INSERT OR REPLACE INTO corrections(sha256, category_id, subcategory_id)
               VALUES(?, ?, ?)""",
            (sha256, category_row["id"], subcategory_id),
        )
        self.connection.commit()

    def find_correction(self, sha256: str) -> dict[str, Any] | None:
        """Find a prior user decision for matching file content."""
        row = self.connection.execute(
            """SELECT c.name AS category, s.name AS subcategory
               FROM corrections x JOIN categories c ON c.id = x.category_id
               LEFT JOIN subcategories s ON s.id = x.subcategory_id
               WHERE x.sha256 = ? AND c.approved = 1""",
            (sha256,),
        ).fetchone()
        return dict(row) if row else None

    @staticmethod
    def load_taxonomy(path: Path | str) -> dict[str, list[str]]:
        """Load and validate the bundled starter taxonomy JSON."""
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(raw, dict) or not raw:
            raise ValueError("Taxonomy must be a non-empty object")
        for category, subcategories in raw.items():
            if not isinstance(category, str) or not category.strip():
                raise ValueError("Category names must be non-empty strings")
            if not isinstance(subcategories, list) or any(
                not isinstance(item, str) or not item.strip() for item in subcategories
            ):
                raise ValueError(f"Invalid subcategories for {category}")
        return raw
