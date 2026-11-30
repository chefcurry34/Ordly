"""Ordered, transactional SQLite schema migrations."""

import sqlite3

INITIAL_SCHEMA = """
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


def _create_initial_schema(connection: sqlite3.Connection) -> None:
    # executescript would commit the transaction before applying the schema.
    for statement in INITIAL_SCHEMA.split(";"):
        if statement.strip():
            connection.execute(statement)


def _enforce_taxonomy_and_add_tag_review(connection: sqlite3.Connection) -> None:
    connection.execute("""
        DELETE FROM corrections
        WHERE subcategory_id IS NULL AND id NOT IN (
            SELECT MAX(id) FROM corrections
            WHERE subcategory_id IS NULL GROUP BY sha256, category_id
        )
    """)
    connection.execute("""
        CREATE UNIQUE INDEX corrections_category_only_idx
        ON corrections(sha256, category_id) WHERE subcategory_id IS NULL
    """)
    connection.execute("""
        UPDATE files SET category_id = NULL, subcategory_id = NULL, confidence = NULL,
            status = 'review', reason = 'Review category assignment after database upgrade',
            updated_at = CURRENT_TIMESTAMP
        WHERE subcategory_id IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM subcategories s
            WHERE s.id = files.subcategory_id AND s.category_id = files.category_id
        )
    """)
    for table in ("files", "corrections"):
        for event, suffix in (
            ("INSERT", "insert"),
            ("UPDATE OF category_id, subcategory_id", "update"),
        ):
            connection.execute(f"""
                CREATE TRIGGER {table}_subcategory_{suffix}
                BEFORE {event} ON {table}
                WHEN NEW.subcategory_id IS NOT NULL AND NOT EXISTS (
                    SELECT 1 FROM subcategories
                    WHERE id = NEW.subcategory_id AND category_id = NEW.category_id
                )
                BEGIN
                    SELECT RAISE(ABORT, 'Subcategory must belong to its category');
                END
            """)
    connection.execute("""
        CREATE TRIGGER subcategories_preserve_parent
        BEFORE UPDATE OF category_id ON subcategories
        WHEN NEW.category_id != OLD.category_id AND (
            EXISTS (SELECT 1 FROM files WHERE subcategory_id = OLD.id)
            OR EXISTS (SELECT 1 FROM corrections WHERE subcategory_id = OLD.id)
        )
        BEGIN
            SELECT RAISE(ABORT, 'Subcategory with assignments cannot change category');
        END
    """)
    connection.execute("""
        CREATE TABLE tag_suggestions (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending'
                CHECK (status IN ('pending', 'approved', 'rejected')),
            rationale TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            decided_at TEXT
        )
    """)


MIGRATIONS = (_create_initial_schema, _enforce_taxonomy_and_add_tag_review)
SCHEMA_VERSION = len(MIGRATIONS)


def migrate(connection: sqlite3.Connection) -> None:
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        has_metadata = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'app_meta'"
        ).fetchone()
        row = connection.execute(
            "SELECT value FROM app_meta WHERE key = 'schema_version'"
        ).fetchone() if has_metadata else None
        version = int(row[0]) if row else 0
        if not 0 <= version <= SCHEMA_VERSION:
            raise RuntimeError(f"Unsupported database schema version: {version}")
        for next_version in range(version + 1, SCHEMA_VERSION + 1):
            MIGRATIONS[next_version - 1](connection)
            connection.execute(
                """INSERT INTO app_meta(key, value) VALUES('schema_version', ?)
                   ON CONFLICT(key) DO UPDATE SET value = excluded.value""",
                (str(next_version),),
            )
