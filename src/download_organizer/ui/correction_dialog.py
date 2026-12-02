"""Choose an approved category for content seen in the preview."""

from PySide6.QtCore import Qt, Slot
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)


class CorrectionDialog(QDialog):
    def __init__(
        self, filename: str, taxonomy: dict[str, list[str]], parent: QWidget
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Change category")
        self._taxonomy = taxonomy

        layout = QVBoxLayout(self)
        file_label = QLabel(filename)
        file_label.setTextFormat(Qt.TextFormat.PlainText)
        file_label.setWordWrap(True)
        layout.addWidget(file_label)
        description = QLabel("Ordly will use this choice for files with identical contents.")
        description.setWordWrap(True)
        layout.addWidget(description)

        form = QFormLayout()
        self._category = QComboBox()
        self._category.setPlaceholderText("Choose an approved category")
        self._category.addItems(sorted(taxonomy, key=str.casefold))
        self._category.setCurrentIndex(-1)
        self._category.currentIndexChanged.connect(self._update_subcategories)
        self._subcategory = QComboBox()
        form.addRow("&Category", self._category)
        form.addRow("&Subcategory", self._subcategory)
        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        self._buttons = buttons
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self._update_subcategories()

    @Slot()
    def _update_subcategories(self) -> None:
        category = self._category.currentText()
        children = self._taxonomy.get(category, [])
        self._subcategory.clear()
        self._subcategory.addItem("No subcategory")
        self._subcategory.addItems(sorted(children, key=str.casefold))
        self._subcategory.setEnabled(bool(children))
        self._buttons.button(QDialogButtonBox.StandardButton.Save).setEnabled(bool(category))

    def assignment(self) -> tuple[str, str | None]:
        child = self._subcategory.currentText() if self._subcategory.currentIndex() > 0 else None
        return self._category.currentText(), child
