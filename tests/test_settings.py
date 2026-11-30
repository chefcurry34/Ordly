"""Tests for folder settings and the starter taxonomy resource."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from download_organizer.core.settings import FolderPreferences
from download_organizer.core.taxonomy import load_taxonomy, starter_taxonomy


class FolderPreferencesTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.path = self.root / "config" / "settings.json"

    def test_load_missing_and_round_trip_partial_folder_choices(self) -> None:
        self.assertEqual(FolderPreferences.load(self.path), FolderPreferences())
        source = self.root / "Source with spaces"
        FolderPreferences(source).save(self.path)
        self.assertEqual(FolderPreferences.load(self.path), FolderPreferences(source))
        preferences = FolderPreferences(source, self.root / "Organized")
        preferences.save(self.path)
        self.assertEqual(FolderPreferences.load(self.path), preferences)

    def test_failed_replacement_preserves_previous_settings(self) -> None:
        previous = FolderPreferences(self.root / "Downloads")
        previous.save(self.path)
        changed = FolderPreferences(self.root / "Other")
        with patch.object(Path, "replace", side_effect=OSError("simulated write failure")):
            with self.assertRaises(OSError):
                changed.save(self.path)
        self.assertEqual(FolderPreferences.load(self.path), previous)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_load_rejects_invalid_folders(self) -> None:
        self.path.parent.mkdir()
        self.path.write_text('{"source_directory": "relative"}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "absolute"):
            FolderPreferences.load(self.path)

    def test_desktop_starter_data_matches_checked_in_taxonomy(self) -> None:
        checked_in = Path(__file__).resolve().parents[1] / "config" / "taxonomy.json"
        self.assertEqual(starter_taxonomy(), load_taxonomy(checked_in))
