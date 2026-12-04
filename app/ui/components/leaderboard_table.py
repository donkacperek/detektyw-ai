from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QProgressBar,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.services.accounts.progress import LeaderboardRow


COLUMNS = ("Miejsce", "Detektyw", "Rozwiązanie sprawy", "Rozpoczęte", "Ostatnio")


def format_activity(value: datetime | None) -> str:
    if value is None:
        return "jeszcze nie grał"
    return value.astimezone().strftime("%d.%m.%Y %H:%M")


class LeaderboardTable(QTableWidget):
    """Read-only ranking of accounts; the logged-in player's row is marked."""

    def __init__(self, parent: QWidget | None = None, *, compact: bool = False) -> None:
        super().__init__(0, len(COLUMNS), parent)
        self.setObjectName("leaderboard")
        self.setHorizontalHeaderLabels(COLUMNS)
        self.verticalHeader().setVisible(False)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setShowGrid(False)
        self.setAlternatingRowColors(False)
        self.setWordWrap(False)
        self.verticalHeader().setDefaultSectionSize(44)
        header = self.horizontalHeader()
        header.setHighlightSections(False)
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.setColumnWidth(2, 180)
        if compact:
            self.setColumnHidden(3, True)
            self.setColumnHidden(4, True)

    def set_rows(self, rows: tuple[LeaderboardRow, ...]) -> None:
        self.setRowCount(len(rows))
        for index, row in enumerate(rows):
            name = f"{row.nickname}  (Ty)" if row.is_current else row.nickname
            cells = (
                f"{row.rank}.",
                name,
                None,
                f"{row.cases_started} z {row.cases_total}",
                format_activity(row.last_activity_at),
            )
            for column, text in enumerate(cells):
                if text is None:
                    continue
                item = QTableWidgetItem(text)
                item.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
                if row.is_current:
                    font = item.font()
                    font.setBold(True)
                    item.setFont(font)
                self.setItem(index, column, item)
            bar = QProgressBar()
            bar.setObjectName("scoreBar")
            bar.setRange(0, 100)
            bar.setValue(row.percent)
            bar.setFormat(f"{row.percent}%")
            bar.setTextVisible(True)
            bar.setProperty("current", "true" if row.is_current else "false")
            bar.setAccessibleName(f"{row.nickname}: {row.percent} procent")
            holder = QWidget()
            holder_layout = QVBoxLayout(holder)
            holder_layout.setContentsMargins(0, 0, 0, 0)
            holder_layout.addWidget(bar, 0, Qt.AlignmentFlag.AlignVCenter)
            self.setCellWidget(index, 2, holder)
