"""Offscreen verification of the desktop workflow when PySide6 is installed."""

from __future__ import annotations

import importlib.util
import tempfile
import time
import unittest
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import patch

from download_organizer.core.database import Repository
from download_organizer.core.settings import FolderPreferences

if TYPE_CHECKING:
    from download_organizer.ui.window import PreviewWindow

HAS_DESKTOP = all(importlib.util.find_spec(module) for module in ("PySide6", "platformdirs"))


@unittest.skipUnless(HAS_DESKTOP, "PySide6 and platformdirs are required for desktop smoke tests")
class DesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication(["ordly-tests", "-platform", "offscreen"])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self) -> None:
        from download_organizer.platforms.user_paths import UserPaths
        from download_organizer.ui.window import PreviewWindow

        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name).resolve()
        self.paths = UserPaths(root / "config", root / "data", root / "state", root / "logs")
        self.source = root / "Downloads"
        self.destination = root / "Organized"
        self.source.mkdir()
        self.destination.mkdir()
        self.window = PreviewWindow(self.paths)
        self.window.show()
        self.addCleanup(self.close_window, self.window)

    def close_window(self, window: PreviewWindow) -> None:
        from PySide6.QtCore import QCoreApplication, QEvent

        window.close()
        self.wait_for(lambda: not window.isVisible())
        window.deleteLater()
        QCoreApplication.sendPostedEvents(window, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def wait_for(self, predicate: Callable[[], bool]) -> None:
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            self.app.processEvents()
            if predicate():
                return
            time.sleep(0.01)
        self.fail("Desktop workflow did not reach the expected state")

    def test_first_run_consent_scan_and_restore_folders(self) -> None:
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QDialogButtonBox, QPushButton

        from download_organizer.ui.correction_dialog import CorrectionDialog
        from download_organizer.ui.window import PreviewWindow

        self.wait_for(lambda: self.window._setup_button.isVisible())
        with Repository(self.paths.database) as repository:
            self.assertEqual(repository.approved_taxonomy(), {})
        self.assertGreater(self.window._taxonomy.topLevelItemCount(), 0)
        self.window._setup_button.click()
        self.wait_for(lambda: self.window._preview_page.isVisible())

        (self.source / "photo.jpg").write_bytes(b"example")
        (self.source / "notes.pdf").write_bytes(b"example")
        with patch(
            "download_organizer.ui.window.QFileDialog.getExistingDirectory",
            side_effect=[str(self.source), str(self.destination)],
        ):
            for title in ("Browse for source folder", "Browse for destination folder"):
                button = next(
                    item for item in self.window.findChildren(QPushButton)
                    if item.accessibleName() == title
                )
                button.click()

        self.window._scan_button.click()
        self.assertTrue(self.window._cancel_button.isVisible())
        self.window._cancel_button.click()
        self.wait_for(lambda: self.window._status.text() == "Scan canceled.")
        self.assertEqual(self.window._model.rowCount(), 0)

        self.window._scan_button.click()
        self.wait_for(lambda: self.window._model.rowCount() == 2)
        self.assertEqual(
            self.window._model.items[1].destination,
            self.destination / "Media" / "Images" / "photo.jpg",
        )
        self.window._table.selectRow(0)
        self.assertTrue(self.window._correct_button.isEnabled())

        def choose_books() -> None:
            dialog = self.window.findChild(CorrectionDialog)
            dialog._category.setCurrentText("Learning")
            dialog._subcategory.setCurrentText("Books")
            dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Save).click()

        QTimer.singleShot(0, choose_books)
        self.window._correct_button.click()
        self.wait_for(
            lambda: self.window._model.rowCount() == 2
            and self.window._status.text().startswith("Category saved.")
        )
        for item in self.window._model.items:
            self.assertEqual(
                item.destination, self.destination / "Learning" / "Books" / item.source.name
            )
        self.assertEqual(list(self.destination.iterdir()), [])
        self.assertEqual((self.source / "photo.jpg").read_bytes(), b"example")
        self.assertEqual(
            FolderPreferences.load(self.paths.settings),
            FolderPreferences(self.source, self.destination),
        )
        reopened = PreviewWindow(self.paths)
        reopened.show()
        self.addCleanup(self.close_window, reopened)
        self.wait_for(lambda: reopened._preview_page.isVisible())
        self.assertEqual(reopened._source.text(), str(self.source))
        self.assertEqual(reopened._destination.text(), str(self.destination))

    def test_suggestion_review_approves_from_the_desktop(self) -> None:
        from PySide6.QtCore import QTimer

        from download_organizer.ui.suggestions_dialog import SuggestionsDialog

        self.wait_for(lambda: self.window._setup_button.isVisible())
        self.window._setup_button.click()
        self.wait_for(lambda: self.window._preview_page.isVisible())
        with Repository(self.paths.database) as repository:
            repository.suggest_tag("Receipts")

        def approve() -> None:
            dialog = self.window.findChild(SuggestionsDialog)
            if dialog is None:
                QTimer.singleShot(10, approve)
                return
            dialog._items.setCurrentRow(0)
            dialog._approve.click()

        QTimer.singleShot(0, approve)
        self.window._suggestions_button.click()
        self.wait_for(lambda: self.window._status.text() == "Suggestion decision saved.")
        with Repository(self.paths.database) as repository:
            self.assertEqual(repository.approved_tags(), ["Receipts"])
