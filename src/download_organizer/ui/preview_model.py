"""Model for displaying scan results without creating a widget for each cell."""

from html import escape

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QObject, Qt

from ..core.preview import PreviewItem

_HEADERS = ("File", "Status", "Proposed destination", "Reason")
_STATUS_LABELS = {"ready": "Proposed", "review": "Needs review", "waiting": "Still changing"}


class PreviewModel(QAbstractTableModel):
    def __init__(self, parent: QObject) -> None:
        super().__init__(parent)
        self.items: list[PreviewItem] = []

    def replace(self, items: list[PreviewItem]) -> None:
        self.beginResetModel()
        self.items = items
        self.endResetModel()

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.items)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(_HEADERS)

    def headerData(
        self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole
    ) -> str | None:
        if (
            orientation == Qt.Orientation.Horizontal
            and role == Qt.ItemDataRole.DisplayRole
            and 0 <= section < len(_HEADERS)
        ):
            return _HEADERS[section]
        return None

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> str | None:
        if not index.isValid() or role not in (
            Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole
        ):
            return None
        item = self.items[index.row()]
        values = (
            item.source.name,
            _STATUS_LABELS[item.status],
            str(item.destination) if item.destination is not None else "",
            item.reason,
        )
        if role == Qt.ItemDataRole.ToolTipRole:
            value = str(item.source) if index.column() == 0 else values[index.column()]
            return f"<qt>{escape(value)}</qt>" if value else None
        return values[index.column()]
