"""Review pending category and tag suggestions."""

from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class SuggestionsDialog(QDialog):
    def __init__(
        self,
        categories: list[dict[str, Any]],
        tags: list[dict[str, Any]],
        parent: QWidget,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Review suggestions")
        self.resize(620, 420)
        self._decision: tuple[str, int, bool, str | None, str | None] | None = None

        layout = QVBoxLayout(self)
        self._items = QListWidget()
        self._items.setAccessibleName("Pending category and tag suggestions")
        for suggestion in categories:
            child = suggestion["subcategory_name"]
            name = suggestion["category_name"] + (f" / {child}" if child else "")
            self._add_item("Category", name, suggestion, "category")
        for suggestion in tags:
            self._add_item("Tag", suggestion["name"], suggestion, "tag")
        layout.addWidget(self._items, 1)

        actions = QHBoxLayout()
        self._approve = QPushButton("Approve")
        self._rename = QPushButton("Rename and approve…")
        self._reject = QPushButton("Reject")
        for button in (self._approve, self._rename, self._reject):
            button.setEnabled(False)
            actions.addWidget(button)
        actions.addStretch()
        layout.addLayout(actions)
        self._items.currentItemChanged.connect(self._selection_changed)
        self._approve.clicked.connect(lambda: self._finish(True, None, None))
        self._reject.clicked.connect(lambda: self._finish(False, None, None))
        self._rename.clicked.connect(self._rename_selected)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _add_item(
        self, kind: str, name: str, suggestion: dict[str, Any], key: str
    ) -> None:
        details = suggestion.get("rationale", "")
        item = QListWidgetItem(f"{kind}: {name}" + (f" — {details}" if details else ""))
        item.setData(Qt.ItemDataRole.UserRole, (key, suggestion))
        self._items.addItem(item)

    def _selection_changed(self, current: QListWidgetItem | None) -> None:
        enabled = current is not None
        self._approve.setEnabled(enabled)
        self._rename.setEnabled(enabled)
        self._reject.setEnabled(enabled)

    def _rename_selected(self) -> None:
        from PySide6.QtWidgets import QInputDialog

        current = self._items.currentItem()
        if current is None:
            return
        key, suggestion = current.data(Qt.ItemDataRole.UserRole)
        if key == "tag":
            value, accepted = QInputDialog.getText(
                self, "Rename tag", "Approved tag name:", text=suggestion["name"]
            )
            if accepted:
                self._finish(True, value, None)
            return
        category, accepted = QInputDialog.getText(
            self,
            "Rename category",
            "Approved category name:",
            text=suggestion["category_name"],
        )
        if not accepted:
            return
        child = suggestion["subcategory_name"]
        if child:
            child, accepted = QInputDialog.getText(
                self, "Rename subcategory", "Approved subcategory name:", text=child
            )
            if not accepted:
                return
        self._finish(True, category, child)

    def _finish(
        self, approve: bool, name: str | None, child: str | None
    ) -> None:
        current = self._items.currentItem()
        if current is None:
            return
        key, suggestion = current.data(Qt.ItemDataRole.UserRole)
        self._decision = (key, suggestion["id"], approve, name, child)
        self.accept()

    def decision(self) -> tuple[str, int, bool, str | None, str | None] | None:
        return self._decision
