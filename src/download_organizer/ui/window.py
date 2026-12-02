"""Desktop setup and read-only scan workflow."""

from __future__ import annotations

import logging
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from threading import Event
from typing import Any, Literal

from PySide6.QtCore import QStandardPaths, QThread, Qt, Slot
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QTableView,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..core.database import Repository
from ..core.preview import PreviewItem, ScanCancelled, save_preview_correction, scan_preview
from ..core.settings import FolderPreferences, Settings
from ..core.taxonomy import starter_taxonomy
from ..platforms.user_paths import UserPaths
from .correction_dialog import CorrectionDialog
from .preview_model import PreviewModel
from .suggestions_dialog import SuggestionsDialog

_JobKind = Literal[
    "setup", "approve", "scan", "refresh", "correct", "suggestions", "decide"
]
_FolderField = Literal["source_directory", "destination_directory"]
_LOG = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class _Setup:
    folders: FolderPreferences
    taxonomy: dict[str, list[str]]
    needs_confirmation: bool
    warning: str = ""


@dataclass(frozen=True, slots=True)
class _Suggestions:
    categories: list[dict[str, Any]]
    tags: list[dict[str, Any]]


_JobResult = _Setup | _Suggestions | list[PreviewItem] | dict[str, list[str]] | None


class _Job(QThread):
    def __init__(
        self, kind: _JobKind, work: Callable[[Event], _JobResult], parent: QWidget
    ) -> None:
        super().__init__(parent)
        self.kind = kind
        self.work = work
        self.cancel = Event()
        self.result: _JobResult = None
        self.error: str | None = None

    def run(self) -> None:
        try:
            self.result = self.work(self.cancel)
        except ScanCancelled:
            self.cancel.set()
        except Exception as error:
            _LOG.exception("Ordly background job failed")
            self.error = str(error) or type(error).__name__


def _label(text: str = "", *, heading: bool = False) -> QLabel:
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    if heading:
        font = label.font()
        font.setPointSizeF(max(font.pointSizeF(), 10) + 5)
        font.setBold(True)
        label.setFont(font)
    return label


class PreviewWindow(QMainWindow):
    def __init__(self, paths: UserPaths) -> None:
        super().__init__()
        self._paths = paths
        self._folders = FolderPreferences()
        self._starter: dict[str, list[str]] | None = None
        self._approved_categories: dict[str, list[str]] = {}
        self._job: _Job | None = None
        self._closing = False

        self.setWindowTitle("Ordly")
        self.resize(1000, 680)
        self.setMinimumSize(700, 480)
        self._pages = QStackedWidget()
        self.setCentralWidget(self._pages)
        self._setup_page = self._build_setup()
        self._preview_page = self._build_preview()
        self._pages.addWidget(self._setup_page)
        self._pages.addWidget(self._preview_page)
        self._open_workspace()

    def _build_setup(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(12)
        layout.addWidget(_label("Set up Ordly", heading=True))
        self._setup_message = _label()
        layout.addWidget(self._setup_message)
        self._taxonomy = QTreeWidget()
        self._taxonomy.setHeaderLabel("Starter categories and subcategories")
        self._taxonomy.hide()
        layout.addWidget(self._taxonomy, 1)
        self._setup_status = _label()
        layout.addWidget(self._setup_status)
        self._setup_button = QPushButton("Use starter categories")
        self._setup_button.clicked.connect(self._continue_setup)
        self._setup_button.hide()
        layout.addWidget(self._setup_button, 0, Qt.AlignmentFlag.AlignRight)
        return page

    def _build_preview(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(12)
        layout.addWidget(_label("Scan preview", heading=True))
        layout.addWidget(_label(
            "Choose two folders to preview where files could go. "
            "Ordly leaves your files where they are."
        ))

        self._folder_panel = QWidget()
        form = QFormLayout(self._folder_panel)
        form.setContentsMargins(0, 0, 0, 0)
        self._source = self._folder_row(form, "Source folder", "source_directory")
        self._destination = self._folder_row(form, "Destination folder", "destination_directory")
        layout.addWidget(self._folder_panel)

        actions = QHBoxLayout()
        self._correct_button = QPushButton("Change category…")
        self._correct_button.setEnabled(False)
        self._correct_button.clicked.connect(self._correct_selection)
        actions.addWidget(self._correct_button)
        self._suggestions_button = QPushButton("Review category and tag suggestions…")
        self._suggestions_button.clicked.connect(self._review_suggestions)
        actions.addWidget(self._suggestions_button)
        actions.addStretch()
        self._cancel_button = QPushButton("Cancel scan")
        self._cancel_button.clicked.connect(self._cancel_scan)
        self._cancel_button.hide()
        actions.addWidget(self._cancel_button)
        self._scan_button = QPushButton("Scan files")
        self._scan_button.setEnabled(False)
        self._scan_button.clicked.connect(self._start_scan)
        actions.addWidget(self._scan_button)
        layout.addLayout(actions)

        self._progress = QProgressBar()
        self._progress.setRange(0, 0)
        self._progress.setTextVisible(False)
        self._progress.hide()
        layout.addWidget(self._progress)

        table = self._table = QTableView()
        table.setAccessibleName("Scan results")
        table.setAlternatingRowColors(True)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        table.verticalHeader().hide()
        self._model = PreviewModel(table)
        table.setModel(self._model)
        table.selectionModel().selectionChanged.connect(self._refresh_correction_button)
        header = table.horizontalHeader()
        header.setStretchLastSection(True)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.resizeSection(0, 170)
        header.resizeSection(2, 300)
        layout.addWidget(table, 1)
        self._status = _label()
        layout.addWidget(self._status)
        return page

    def _folder_row(self, form: QFormLayout, title: str, field: _FolderField) -> QLineEdit:
        row = QHBoxLayout()
        path = QLineEdit()
        path.setReadOnly(True)
        path.setPlaceholderText("Choose a folder")
        label = QLabel(title)
        label.setBuddy(path)
        row.addWidget(path, 1)
        button = QPushButton("Browse…")
        button.setAccessibleName(f"Browse for {title.lower()}")
        button.clicked.connect(lambda: self._select_folder(field, title))
        row.addWidget(button)
        form.addRow(label, row)
        return path

    def _start_job(self, kind: _JobKind, work: Callable[[Event], _JobResult]) -> None:
        job = _Job(kind, work, self)
        self._job = job
        job.finished.connect(self._job_finished)
        job.start()

    def _open_workspace(self) -> None:
        self._setup_message.setText("Opening your local workspace…")
        self._setup_status.clear()
        self._setup_button.hide()

        def open_workspace(_: Event) -> _Setup:
            with Repository(self._paths.database) as repository:
                approved = repository.approved_taxonomy()
            taxonomy = approved or starter_taxonomy()
            try:
                folders = FolderPreferences.load(self._paths.settings)
            except (OSError, ValueError) as error:
                warning = f"Could not load saved folders. {error}"
                return _Setup(FolderPreferences(), taxonomy, not approved, warning)
            return _Setup(folders, taxonomy, not approved)

        self._start_job("setup", open_workspace)

    @Slot()
    def _continue_setup(self) -> None:
        if self._starter is None:
            self._open_workspace()
            return

        taxonomy = self._starter
        self._setup_button.setEnabled(False)
        self._setup_status.setText("Saving your categories…")

        def approve(_: Event) -> dict[str, list[str]]:
            with Repository(self._paths.database) as repository:
                repository.seed_taxonomy(taxonomy)
                return repository.approved_taxonomy()

        self._start_job("approve", approve)

    def _show_setup(self, setup: _Setup) -> None:
        self._folders = setup.folders
        self._status.setText(setup.warning)
        if not setup.needs_confirmation:
            self._approved_categories = setup.taxonomy
            self._show_preview()
            return

        self._starter = setup.taxonomy
        self._setup_message.setText("Review the categories Ordly will use to propose destinations.")
        for category, children in self._starter.items():
            parent = QTreeWidgetItem(self._taxonomy, [category])
            for child in children:
                QTreeWidgetItem(parent, [child])
        self._taxonomy.show()
        self._setup_button.setText("Use starter categories")
        self._setup_button.setEnabled(True)
        self._setup_button.show()
        self._setup_button.setFocus()

    def _show_preview(self) -> None:
        if self._folders.source_directory is None:
            downloads = QStandardPaths.writableLocation(
                QStandardPaths.StandardLocation.DownloadLocation
            )
            if downloads:
                self._folders = replace(self._folders, source_directory=Path(downloads))
        self._refresh_folders()
        if not self._status.text():
            self._status.setText("Choose your folders, then select Scan files.")
        self._pages.setCurrentWidget(self._preview_page)

    def _select_folder(self, field: _FolderField, title: str) -> None:
        if self._job is not None:
            return
        current = getattr(self._folders, field)
        chosen = QFileDialog.getExistingDirectory(
            self, f"Choose {title.lower()}", str(current or "")
        )
        if not chosen:
            return
        self._folders = replace(self._folders, **{field: Path(chosen)})
        self._model.replace([])
        self._refresh_folders()
        try:
            self._folders.save(self._paths.settings)
        except OSError as error:
            self._status.setText(f"Could not save folder choices. {error}")
        else:
            self._status.setText("Choose your folders, then select Scan files.")

    def _refresh_folders(self) -> None:
        for field, folder in (
            (self._source, self._folders.source_directory),
            (self._destination, self._folders.destination_directory),
        ):
            field.setText(str(folder) if folder is not None else "")
        self._scan_button.setEnabled(
            self._job is None
            and self._folders.source_directory is not None
            and self._folders.destination_directory is not None
        )

    @Slot()
    def _start_scan(self) -> None:
        self._run_scan(after_correction=False)

    def _run_scan(self, *, after_correction: bool) -> None:
        source = self._folders.source_directory
        destination = self._folders.destination_directory
        if self._job is not None or source is None or destination is None:
            return
        try:
            settings = Settings(source, destination)
        except ValueError as error:
            self._status.setText(str(error))
            return

        def scan(cancel: Event) -> list[PreviewItem]:
            with Repository(self._paths.database) as repository:
                return scan_preview(settings, repository, cancel=cancel)

        self._model.replace([])
        self._status.setText(
            "Category saved. Refreshing preview…" if after_correction else "Scanning files…"
        )
        self._scan_button.setEnabled(False)
        self._cancel_button.setEnabled(True)
        self._cancel_button.show()
        self._progress.show()
        self._folder_panel.setEnabled(False)
        self._correct_button.setEnabled(False)
        self._start_job("refresh" if after_correction else "scan", scan)

    def _selected_item(self) -> PreviewItem | None:
        rows = self._table.selectionModel().selectedRows()
        return self._model.items[rows[0].row()] if rows else None

    @Slot()
    def _refresh_correction_button(self) -> None:
        selected = self._selected_item()
        self._correct_button.setEnabled(
            self._job is None
            and bool(self._approved_categories)
            and selected is not None
            and selected.sha256 is not None
        )

    @Slot()
    def _correct_selection(self) -> None:
        item = self._selected_item()
        source = self._folders.source_directory
        if self._job is not None or item is None or item.sha256 is None or source is None:
            return
        dialog = CorrectionDialog(item.source.name, self._approved_categories, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        category, subcategory = dialog.assignment()

        def correct(_: Event) -> None:
            with Repository(self._paths.database) as repository:
                save_preview_correction(repository, source, item, category, subcategory)

        self._status.setText("Verifying the file and saving your category…")
        self._folder_panel.setEnabled(False)
        self._scan_button.setEnabled(False)
        self._correct_button.setEnabled(False)
        self._progress.show()
        self._start_job("correct", correct)

    @Slot()
    def _review_suggestions(self) -> None:
        if self._job is not None:
            return

        def load(_: Event) -> _Suggestions:
            with Repository(self._paths.database) as repository:
                return _Suggestions(
                    repository.pending_suggestions(), repository.pending_tag_suggestions()
                )

        self._suggestions_button.setEnabled(False)
        self._progress.show()
        self._status.setText("Loading suggestions…")
        self._start_job("suggestions", load)

    @Slot()
    def _cancel_scan(self) -> None:
        if self._job is not None and self._job.kind in {"scan", "refresh"}:
            self._job.cancel.set()
            self._cancel_button.setEnabled(False)
            self._status.setText("Canceling scan…")

    @Slot()
    def _job_finished(self) -> None:
        job = self._job
        if job is None:
            return
        self._job = None
        job.deleteLater()
        if self._closing:
            self.close()
        elif job.kind in {"scan", "refresh"}:
            self._finish_scan(job)
        elif job.kind == "correct":
            if job.error:
                self._progress.hide()
                self._folder_panel.setEnabled(True)
                self._refresh_folders()
                self._refresh_correction_button()
                self._status.setText(f"Could not save the category. {job.error}")
            else:
                self._run_scan(after_correction=True)
        elif job.kind == "suggestions":
            self._progress.hide()
            self._suggestions_button.setEnabled(True)
            if job.error:
                self._status.setText(f"Could not load suggestions. {job.error}")
            elif isinstance(job.result, _Suggestions):
                self._show_suggestions(job.result)
        elif job.kind == "decide":
            self._progress.hide()
            self._suggestions_button.setEnabled(True)
            self._status.setText(
                "Suggestion decision saved."
                if job.error is None
                else f"Could not save the suggestion decision. {job.error}"
            )
        elif job.error:
            self._setup_message.setText("Ordly could not complete setup.")
            self._setup_status.setText(job.error)
            self._setup_button.setText("Try again")
            self._setup_button.setEnabled(True)
            self._setup_button.show()
        elif isinstance(job.result, _Setup):
            self._show_setup(job.result)
        elif isinstance(job.result, dict):
            self._approved_categories = job.result
            self._show_preview()

    def _show_suggestions(self, suggestions: _Suggestions) -> None:
        if not suggestions.categories and not suggestions.tags:
            self._status.setText("There are no pending category or tag suggestions.")
            return
        dialog = SuggestionsDialog(suggestions.categories, suggestions.tags, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            self._status.setText("Suggestion review closed.")
            return
        decision = dialog.decision()
        if decision is None:
            return
        kind, identifier, approve, name, child = decision

        def save(_: Event) -> None:
            with Repository(self._paths.database) as repository:
                if kind == "category":
                    repository.decide_suggestion(
                        identifier,
                        approve=approve,
                        category_name=name,
                        subcategory_name=child,
                    )
                else:
                    repository.decide_tag_suggestion(
                        identifier, approve=approve, name=name
                    )

        self._suggestions_button.setEnabled(False)
        self._progress.show()
        self._status.setText("Saving your suggestion decision…")
        self._start_job("decide", save)

    def _finish_scan(self, job: _Job) -> None:
        self._progress.hide()
        self._cancel_button.hide()
        self._folder_panel.setEnabled(True)
        self._refresh_folders()
        message = "Category saved. " if job.kind == "refresh" else ""
        if job.cancel.is_set():
            message += "Scan canceled."
        elif job.error:
            message += f"Scan could not be completed. {job.error}"
        elif not job.result:
            message += "No eligible files found in the source folder."
        elif isinstance(job.result, list):
            self._model.replace(job.result)
            counts = Counter(item.status for item in job.result)
            message += (
                f"{counts['ready']} proposed · {counts['review']} to review · "
                f"{counts['waiting']} still changing"
            )
        self._status.setText(message)

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._job is not None:
            self._closing = True
            self._cancel_scan()
            event.ignore()
        else:
            super().closeEvent(event)
