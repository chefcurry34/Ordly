"""SQLite persistence for files, taxonomy approvals, corrections, and operations."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, Literal

from .migrations import SCHEMA_VERSION as SCHEMA_VERSION
from .migrations import migrate
from .taxonomy import load_taxonomy, name_key, validate_name, validate_taxonomy

SuggestionKind = Literal["category", "tag"]
CLASSIFICATION_TRANSITIONS = {
    "discovered": {"classified", "review", "error"},
    "classified": {"classified", "review", "error"},
    "review": {"classified", "review", "error"},
    "error": {"classified", "review", "error"},
    "moving": set(),
    "organized": set(),
}


class Repository:
    """Own a connection to the local organizer database."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path).expanduser()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.path)
        self.connection.row_factory = sqlite3.Row
        self.connection.create_function("name_key", 1, name_key, deterministic=True)
        try:
            self.connection.execute("PRAGMA foreign_keys = ON")
            self.connection.execute("PRAGMA journal_mode = WAL")
            migrate(self.connection)
        except (sqlite3.Error, RuntimeError, ValueError):
            self.connection.close()
            raise

    def close(self) -> None:
        """Close the database connection."""
        self.connection.close()

    def __enter__(self) -> Repository:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def seed_taxonomy(self, taxonomy: dict[str, list[str]]) -> None:
        """Insert trusted starter categories without overwriting user decisions."""
        validated = validate_taxonomy(taxonomy)
        with self.connection:
            self.connection.execute("BEGIN IMMEDIATE")
            for category, children in validated.items():
                category_id = self._store_category(category, approve_existing=False)
                for child in children:
                    self._store_subcategory(category_id, child, approve_existing=False)

    def approved_taxonomy(self) -> dict[str, list[str]]:
        """Return explicitly approved categories and subcategories."""
        result: dict[str, list[str]] = {}
        rows = self.connection.execute(
            """SELECT c.name, s.name AS subcategory
               FROM categories c LEFT JOIN subcategories s
                 ON s.category_id = c.id AND s.approved = 1
               WHERE c.approved = 1 ORDER BY c.name, s.name"""
        )
        for row in rows:
            result.setdefault(row["name"], [])
            if row["subcategory"] is not None:
                result[row["name"]].append(row["subcategory"])
        return result

    def approved_tags(self) -> list[str]:
        return [row["name"] for row in self.connection.execute(
            "SELECT name FROM tags WHERE approved = 1 ORDER BY name"
        )]

    def suggest_category(
        self, category: str, subcategory: str | None = None, rationale: str = ""
    ) -> int:
        """Queue a category suggestion or return the matching pending suggestion."""
        name = self._suggested_name(category)
        child = self._suggested_name(subcategory) if subcategory is not None else None
        return self._suggest("category", name, child, rationale)

    def suggest_tag(self, name: str, rationale: str = "") -> int:
        """Queue a tag suggestion or return the matching pending suggestion."""
        return self._suggest("tag", self._suggested_name(name), None, rationale)

    @staticmethod
    def _suggested_name(value: object) -> str:
        return validate_name(value.strip() if isinstance(value, str) else value)

    def _suggest(
        self, kind: SuggestionKind, name: str, child: str | None, rationale: str
    ) -> int:
        if not isinstance(rationale, str) or len(rationale) > 2000:
            raise ValueError("Suggestion rationale must be text of at most 2000 characters")
        rationale = rationale.strip()
        with self.connection:
            self.connection.execute("BEGIN IMMEDIATE")
            if kind == "category":
                existing = self.connection.execute(
                    """SELECT id FROM category_suggestions
                       WHERE status = 'pending' AND name_key(category_name) = ?
                         AND name_key(COALESCE(subcategory_name, '')) = ?
                       ORDER BY id LIMIT 1""",
                    (name_key(name), name_key(child or "")),
                ).fetchone()
                if existing:
                    return existing["id"]
                cursor = self.connection.execute(
                    """INSERT INTO category_suggestions(category_name, subcategory_name, rationale)
                       VALUES(?, ?, ?)""",
                    (name, child, rationale),
                )
            else:
                existing = self.connection.execute(
                    """SELECT id FROM tag_suggestions
                       WHERE status = 'pending' AND name_key(name) = ?
                       ORDER BY id LIMIT 1""",
                    (name_key(name),),
                ).fetchone()
                if existing:
                    return existing["id"]
                cursor = self.connection.execute(
                    "INSERT INTO tag_suggestions(name, rationale) VALUES(?, ?)", (name, rationale)
                )
            return int(cursor.lastrowid)

    def decide_suggestion(
        self,
        suggestion_id: int,
        *,
        approve: bool,
        category_name: str | None = None,
        subcategory_name: str | None = None,
    ) -> None:
        """Record a human decision on a category suggestion."""
        self._decide(
            "category", suggestion_id, approve, category_name, subcategory_name
        )

    def decide_tag_suggestion(
        self, suggestion_id: int, *, approve: bool, name: str | None = None
    ) -> None:
        """Record a human decision on a tag suggestion."""
        self._decide("tag", suggestion_id, approve, name)

    def _decide(
        self,
        kind: SuggestionKind,
        suggestion_id: int,
        approve: bool,
        renamed_name: str | None = None,
        renamed_child: str | None = None,
    ) -> None:
        table = "category_suggestions" if kind == "category" else "tag_suggestions"
        with self.connection:
            self.connection.execute("BEGIN IMMEDIATE")
            suggestion = self.connection.execute(
                f"SELECT * FROM {table} WHERE id = ?", (suggestion_id,)
            ).fetchone()
            if suggestion is None:
                raise KeyError(f"Unknown suggestion: {suggestion_id}")
            if suggestion["status"] != "pending":
                raise ValueError("Suggestion has already been decided")
            if approve:
                if kind == "category":
                    category_id = self._store_category(
                        validate_name(
                            renamed_name
                            if renamed_name is not None
                            else suggestion["category_name"]
                        ),
                        approve_existing=True,
                    )
                    child = (
                        renamed_child
                        if renamed_child is not None
                        else suggestion["subcategory_name"]
                    )
                    if child is not None:
                        self._store_subcategory(
                            category_id, validate_name(child), approve_existing=True
                        )
                else:
                    name = validate_name(
                        renamed_name if renamed_name is not None else suggestion["name"]
                    )
                    existing = self.connection.execute(
                        "SELECT id FROM tags WHERE name_key(name) = ? ORDER BY id LIMIT 1",
                        (name_key(name),),
                    ).fetchone()
                    if existing:
                        self.connection.execute(
                            "UPDATE tags SET approved = 1 WHERE id = ?", (existing["id"],)
                        )
                    else:
                        self.connection.execute(
                            "INSERT INTO tags(name, approved) VALUES(?, 1)", (name,)
                        )
            self.connection.execute(
                f"""UPDATE {table} SET status = ?, decided_at = CURRENT_TIMESTAMP
                    WHERE id = ?""",
                ("approved" if approve else "rejected", suggestion_id),
            )

    def _store_category(self, name: str, *, approve_existing: bool) -> int:
        row = self.connection.execute(
            "SELECT id FROM categories WHERE name_key(name) = ? ORDER BY id LIMIT 1",
            (name_key(name),),
        ).fetchone()
        if row is None:
            cursor = self.connection.execute(
                "INSERT INTO categories(name, approved) VALUES(?, 1)", (name,)
            )
            return int(cursor.lastrowid)
        if approve_existing:
            self.connection.execute(
                "UPDATE categories SET approved = 1 WHERE id = ?", (row["id"],)
            )
        return row["id"]

    def _store_subcategory(self, category_id: int, name: str, *, approve_existing: bool) -> None:
        row = self.connection.execute(
            """SELECT id FROM subcategories WHERE category_id = ? AND name_key(name) = ?
               ORDER BY id LIMIT 1""",
            (category_id, name_key(name)),
        ).fetchone()
        if row is None:
            self.connection.execute(
                "INSERT INTO subcategories(category_id, name, approved) VALUES(?, ?, 1)",
                (category_id, name),
            )
        elif approve_existing:
            self.connection.execute(
                "UPDATE subcategories SET approved = 1 WHERE id = ?", (row["id"],)
            )

    def pending_suggestions(self) -> list[dict[str, Any]]:
        """Return category suggestions waiting for a user's decision."""
        rows = self.connection.execute(
            """SELECT id, category_name, subcategory_name, rationale, created_at
               FROM category_suggestions WHERE status = 'pending' ORDER BY id"""
        )
        return [dict(row) for row in rows]

    def pending_tag_suggestions(self) -> list[dict[str, Any]]:
        rows = self.connection.execute(
            """SELECT id, name, rationale, created_at FROM tag_suggestions
               WHERE status = 'pending' ORDER BY id"""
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
        with self.connection:
            cursor = self.connection.execute(
                """INSERT INTO files(source_path, current_path, size_bytes, media_type, sha256)
                   VALUES(?, ?, ?, ?, ?)""",
                (source_path, source_path, size_bytes, media_type, sha256),
            )
            return int(cursor.lastrowid)

    def record_classification(
        self,
        file_id: int,
        *,
        status: Literal["classified", "review", "error"],
        category: str | None = None,
        subcategory: str | None = None,
        confidence: float | None = None,
        reason: str = "",
    ) -> None:
        """Record a classification outcome using only approved taxonomy."""
        if status == "classified" and category is None:
            raise ValueError("Classified files require a category")
        if category is None and subcategory is not None:
            raise ValueError("A subcategory requires a category")
        if confidence is not None and not 0 <= confidence <= 1:
            raise ValueError("Confidence must be between 0 and 1")
        with self.connection:
            self.connection.execute("BEGIN IMMEDIATE")
            row = self.connection.execute(
                "SELECT status FROM files WHERE id = ?", (file_id,)
            ).fetchone()
            if row is None:
                raise KeyError(f"Unknown file: {file_id}")
            if status not in CLASSIFICATION_TRANSITIONS[row["status"]]:
                raise ValueError(f"Cannot transition from {row['status']} to {status}")
            category_id, child_id = (
                self._approved_assignment(category, subcategory)
                if category is not None else (None, None)
            )
            self.connection.execute(
                """UPDATE files SET status = ?, category_id = ?, subcategory_id = ?,
                          confidence = ?, reason = ?, updated_at = CURRENT_TIMESTAMP
                   WHERE id = ?""",
                (status, category_id, child_id, confidence, reason, file_id),
            )

    def pending_review(self) -> list[dict[str, Any]]:
        rows = self.connection.execute(
            """SELECT f.id, f.source_path, c.name AS category, s.name AS subcategory,
                      f.confidence, f.reason
               FROM files f LEFT JOIN categories c ON c.id = f.category_id
               LEFT JOIN subcategories s ON s.id = f.subcategory_id
               WHERE f.status = 'review' ORDER BY f.discovered_at, f.id"""
        )
        return [dict(row) for row in rows]

    def _approved_assignment(
        self, category: str, subcategory: str | None
    ) -> tuple[int, int | None]:
        category_row = self.connection.execute(
            """SELECT id, name FROM categories WHERE name_key(name) = ? AND approved = 1
               ORDER BY id LIMIT 1""",
            (name_key(validate_name(category)),),
        ).fetchone()
        if category_row is None:
            raise ValueError("Assignment must use an approved category")
        validate_name(category_row["name"])
        category_id = category_row["id"]
        if subcategory is None:
            return category_id, None
        subcategory_row = self.connection.execute(
            """SELECT id, name FROM subcategories
               WHERE category_id = ? AND name_key(name) = ? AND approved = 1
               ORDER BY id LIMIT 1""",
            (category_id, name_key(validate_name(subcategory))),
        ).fetchone()
        if subcategory_row is None:
            raise ValueError("Assignment must use an approved subcategory of its category")
        validate_name(subcategory_row["name"])
        return category_id, subcategory_row["id"]

    def save_correction(self, sha256: str, category: str, subcategory: str | None) -> None:
        """Save a user's classification for reuse on identical content."""
        with self.connection:
            self.connection.execute("BEGIN IMMEDIATE")
            category_id, subcategory_id = self._approved_assignment(category, subcategory)
            self.connection.execute(
                """INSERT OR REPLACE INTO corrections(sha256, category_id, subcategory_id)
                   VALUES(?, ?, ?)""",
                (sha256, category_id, subcategory_id),
            )

    def find_correction(self, sha256: str) -> dict[str, Any] | None:
        """Return the most recent valid, approved decision for matching content."""
        rows = self.connection.execute(
            """SELECT c.name AS category, s.name AS subcategory
               FROM corrections x JOIN categories c ON c.id = x.category_id
               LEFT JOIN subcategories s
                 ON s.id = x.subcategory_id AND s.category_id = c.id AND s.approved = 1
               WHERE x.sha256 = ? AND c.approved = 1
                 AND (x.subcategory_id IS NULL OR s.id IS NOT NULL)
               ORDER BY x.id DESC""",
            (sha256,),
        )
        for row in rows:
            try:
                validate_name(row["category"])
                if row["subcategory"] is not None:
                    validate_name(row["subcategory"])
            except ValueError:
                continue
            return dict(row)
        return None

    load_taxonomy = staticmethod(load_taxonomy)
