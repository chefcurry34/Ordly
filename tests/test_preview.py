"""Tests for scan-only previews and filesystem boundaries."""

import hashlib
import tempfile
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import patch

from download_organizer.core.database import Repository
from download_organizer.core.preview import (
    PreviewItem,
    ScanCancelled,
    save_preview_correction,
    scan_preview,
)
from download_organizer.core.settings import Settings

TAXONOMY = Path(__file__).resolve().parents[1] / "config" / "taxonomy.json"


class PreviewTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name).resolve()
        self.source = root / "Downloads"
        self.destination = root / "Organized"
        self.source.mkdir()
        self.destination.mkdir()
        self.settings = Settings(self.source, self.destination)
        self.repository = Repository(root / "data" / "organizer.sqlite3")
        self.addCleanup(self.repository.close)
        self.repository.seed_taxonomy(self.repository.load_taxonomy(TAXONOMY))

    def scan(self) -> dict[str, PreviewItem]:
        return {
            item.source.name: item
            for item in scan_preview(self.settings, self.repository, settle_seconds=0)
        }

    def test_scan_previews_approved_types_and_leaves_files_untouched(self) -> None:
        contents = {
            "photo.JPG": b"image example",
            "notes.pdf": b"uncertain example",
            "pending.crdownload": b"partial example",
            ".hidden.png": b"hidden example",
        }
        for name, content in contents.items():
            (self.source / name).write_bytes(content)
        (self.source / "nested").mkdir()
        (self.source / "nested" / "skip.png").touch()

        items = self.scan()

        self.assertEqual(set(items), {"photo.JPG", "notes.pdf"})
        self.assertEqual(items["photo.JPG"].status, "ready")
        self.assertEqual(
            items["photo.JPG"].destination, self.destination / "Media" / "Images" / "photo.JPG"
        )
        self.assertEqual(items["notes.pdf"].status, "review")
        self.assertIsNone(items["notes.pdf"].destination)
        self.assertEqual(list(self.destination.iterdir()), [])
        for name, content in contents.items():
            self.assertEqual((self.source / name).read_bytes(), content)
        count = self.repository.connection.execute("SELECT COUNT(*) FROM files").fetchone()[0]
        self.assertEqual(count, 0)

    def test_saved_correction_takes_priority_over_extension(self) -> None:
        content = b"example data for a saved correction"
        (self.source / "renamed.jpg").write_bytes(content)
        self.repository.save_correction(hashlib.sha256(content).hexdigest(), "Personal", None)

        item = self.scan()["renamed.jpg"]

        self.assertEqual(item.destination, self.destination / "Personal" / "renamed.jpg")
        self.assertEqual(item.reason, "Matched a saved correction")

    def test_correct_review_item_and_reuse_for_identical_content(self) -> None:
        content = b"the same contents in two different files"
        (self.source / "notes.pdf").write_bytes(content)
        (self.source / "copy.jpg").write_bytes(content)
        item = self.scan()["notes.pdf"]
        self.assertEqual(item.status, "review")

        save_preview_correction(self.repository, self.source, item, "Learning", "Books")

        for name, updated in self.scan().items():
            self.assertEqual(updated.destination, self.destination / "Learning" / "Books" / name)
            self.assertEqual(updated.reason, "Matched a saved correction")
            self.assertEqual((self.source / name).read_bytes(), content)
        self.assertEqual(list(self.destination.iterdir()), [])

    def test_correction_rejects_stale_content_and_out_of_folder_paths(self) -> None:
        path = self.source / "notes.pdf"
        path.write_bytes(b"first")
        item = self.scan()[path.name]
        with self.assertRaisesRegex(ValueError, "outside the selected"):
            save_preview_correction(self.repository, self.destination, item, "Work", None)
        path.write_bytes(b"other")
        with self.assertRaisesRegex(ValueError, "changed since"):
            save_preview_correction(self.repository, self.source, item, "Work", None)
        for content in (b"first", b"other"):
            self.assertIsNone(self.repository.find_correction(hashlib.sha256(content).hexdigest()))

    def test_correction_rechecks_approval_when_saving(self) -> None:
        path = self.source / "notes.pdf"
        path.touch()
        item = self.scan()[path.name]
        with self.repository.connection:
            self.repository.connection.execute(
                "UPDATE categories SET approved = 0 WHERE name = ?", ("Learning",)
            )
        with self.assertRaisesRegex(ValueError, "approved category"):
            save_preview_correction(self.repository, self.source, item, "Learning", "Books")

    def test_file_updated_during_settling_has_no_destination(self) -> None:
        path = self.source / "still-writing.jpg"
        path.write_bytes(b"before")

        with patch(
            "download_organizer.core.preview.time.sleep",
            side_effect=lambda _: path.write_bytes(b"still updating"),
        ):
            item = self.scan()[path.name]

        self.assertEqual(item.status, "waiting")
        self.assertIsNone(item.destination)

    def test_cancel_while_waiting_for_files_to_settle(self) -> None:
        (self.source / "photo.jpg").touch()
        cancel = Event()
        with patch.object(cancel, "wait", return_value=True) as wait:
            with self.assertRaises(ScanCancelled):
                scan_preview(self.settings, self.repository, cancel=cancel)
        wait.assert_called_once_with(1.0)
        self.assertEqual(list(self.destination.iterdir()), [])

    def test_existing_target_routes_file_to_review(self) -> None:
        (self.source / "photo.jpg").write_bytes(b"source")
        target = self.destination / "Media" / "Images" / "photo.jpg"
        target.parent.mkdir(parents=True)
        target.write_bytes(b"existing")

        item = self.scan()["photo.jpg"]

        self.assertEqual(item.status, "review")
        self.assertEqual(item.destination, target)
        self.assertEqual(target.read_bytes(), b"existing")

    def test_preview_routes_case_equivalent_targets_to_review(self) -> None:
        (self.source / "Photo.jpg").touch()
        try:
            (self.source / "photo.JPG").touch(exist_ok=False)
        except FileExistsError:
            self.skipTest("Source filesystem already prevents case-equivalent filenames")

        items = self.scan()

        self.assertEqual(set(items), {"Photo.jpg", "photo.JPG"})
        self.assertTrue(all(item.status == "review" for item in items.values()))

    def test_extension_rule_cannot_use_an_unapproved_subcategory(self) -> None:
        (self.source / "photo.jpg").touch()
        with self.repository.connection:
            self.repository.connection.execute(
                "UPDATE subcategories SET approved = 0 WHERE name = ?", ("Images",)
            )

        item = self.scan()["photo.jpg"]

        self.assertEqual(item.status, "review")
        self.assertIsNone(item.destination)

    def test_source_links_are_skipped_and_destination_links_block_preview(self) -> None:
        outside = self.source.parent / "Outside"
        outside.mkdir()
        external_file = outside / "external.jpg"
        external_file.touch()
        try:
            (self.source / "link.jpg").symlink_to(external_file)
            (self.destination / "Media").symlink_to(outside, target_is_directory=True)
        except (NotImplementedError, OSError) as error:
            self.skipTest(f"Symbolic links unavailable: {error}")
        (self.source / "photo.jpg").touch()

        items = self.scan()

        self.assertNotIn("link.jpg", items)
        self.assertEqual(items["photo.jpg"].status, "review")
        self.assertFalse((outside / "Images").exists())
        self.settings = Settings(self.destination / "Media", self.source)
        with self.assertRaisesRegex(ValueError, "symbolic links"):
            self.scan()

    def test_settings_reject_automatic_movement(self) -> None:
        with self.assertRaisesRegex(ValueError, "dry-run only"):
            Settings(self.source, self.destination, dry_run=False)
