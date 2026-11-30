"""Verify legacy databases upgrade in place and failed upgrades roll back."""

import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from download_organizer.core import migrations
from download_organizer.core.database import Repository


class MigrationTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "v1.sqlite3"
        with sqlite3.connect(self.path) as connection:
            connection.executescript(migrations.INITIAL_SCHEMA)
            connection.executescript("""
                INSERT INTO app_meta VALUES('schema_version', '1');
                INSERT INTO categories(id, name, approved) VALUES(1, 'Media', 1), (2, 'Work', 1);
                INSERT INTO subcategories(id, category_id, name, approved)
                    VALUES(1, 1, 'Images', 1);
                INSERT INTO corrections(sha256, category_id) VALUES('hash', 1), ('hash', 1);
                INSERT INTO files(
                    id, source_path, current_path, status, category_id, subcategory_id
                )
                    VALUES(1, 'photo.jpg', 'photo.jpg', 'classified', 2, 1);
                INSERT INTO category_suggestions(category_name) VALUES('Hobbies');
            """)
        connection.close()

    def test_v1_upgrade_preserves_decisions_and_reviews_mismatched_files(self) -> None:
        with Repository(self.path) as repository:
            connection = repository.connection
            self.assertEqual(repository.find_correction("hash"), {
                "category": "Media", "subcategory": None,
            })
            self.assertEqual(connection.execute("SELECT id FROM corrections").fetchone()[0], 2)
            self.assertEqual(repository.pending_suggestions()[0]["category_name"], "Hobbies")
            item = repository.pending_review()[0]
            self.assertEqual(item["source_path"], "photo.jpg")
            self.assertIsNone(item["category"])
            self.assertIsNone(item["subcategory"])
            with self.assertRaises(sqlite3.IntegrityError), connection:
                connection.execute(
                    "UPDATE files SET category_id = 2, subcategory_id = 1 WHERE id = 1"
                )
            with self.assertRaises(sqlite3.IntegrityError), connection:
                connection.execute(
                    "INSERT INTO corrections(sha256, category_id) VALUES('hash', 1)"
                )

        with Repository(self.path) as repository:
            version = repository.connection.execute(
                "SELECT value FROM app_meta WHERE key = 'schema_version'"
            ).fetchone()[0]
            self.assertEqual(int(version), migrations.SCHEMA_VERSION)

    def test_failed_migration_rolls_back_schema_and_rows(self) -> None:
        create_initial, upgrade = migrations.MIGRATIONS

        def interrupted_upgrade(connection: sqlite3.Connection) -> None:
            upgrade(connection)
            raise sqlite3.OperationalError("simulated migration failure")

        with patch.object(migrations, "MIGRATIONS", (create_initial, interrupted_upgrade)):
            with self.assertRaisesRegex(sqlite3.OperationalError, "simulated migration failure"):
                Repository(self.path)

        connection = sqlite3.connect(self.path)
        self.addCleanup(connection.close)
        self.assertEqual(connection.execute("SELECT value FROM app_meta").fetchone()[0], "1")
        self.assertEqual(connection.execute("SELECT COUNT(*) FROM corrections").fetchone()[0], 2)
        self.assertEqual(connection.execute("SELECT status FROM files").fetchone()[0], "classified")
        self.assertIsNone(connection.execute(
            "SELECT 1 FROM sqlite_master WHERE name = 'tag_suggestions'"
        ).fetchone())
