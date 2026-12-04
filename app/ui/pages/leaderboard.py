from __future__ import annotations

from uuid import UUID

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.services.accounts.progress import CaseProgress, Leaderboard, get_leaderboard
from app.ui.components.leaderboard_table import LeaderboardTable
from app.ui.worker import AsyncRunner


class LeaderboardPage(QWidget):
    """Ranking of all local accounts and the logged-in player's own progress."""

    def __init__(self, async_runner: AsyncRunner, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.async_runner = async_runner
        self._busy = False
        self._pending = False
        self._case_id: UUID | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(56, 40, 56, 32)
        root.setSpacing(0)

        heading = QHBoxLayout()
        titles = QVBoxLayout()
        titles.setSpacing(4)
        title = QLabel("Tabela wyników")
        title.setObjectName("pageTitle")
        titles.addWidget(title)
        self.caption = QLabel("Kto rozwiązał najwięcej. Wynik liczy się sam z postępu w śledztwie.")
        self.caption.setObjectName("muted")
        titles.addWidget(self.caption)
        heading.addLayout(titles, 1)
        self.case_filter = QComboBox()
        self.case_filter.setMinimumWidth(280)
        self.case_filter.setAccessibleName("Zakres tabeli wyników")
        self.case_filter.addItem("Wszystkie sprawy (średnia)", None)
        self.case_filter.currentIndexChanged.connect(self._filter_changed)
        heading.addWidget(self.case_filter, 0, Qt.AlignmentFlag.AlignBottom)
        root.addLayout(heading)
        root.addSpacing(22)

        body = QHBoxLayout()
        body.setSpacing(36)

        self.table = LeaderboardTable()
        body.addWidget(self.table, 5)

        mine = QFrame()
        mine.setObjectName("panel")
        mine.setMinimumWidth(320)
        mine_layout = QVBoxLayout(mine)
        mine_layout.setContentsMargins(24, 22, 24, 22)
        mine_layout.setSpacing(6)
        mine_title = QLabel("Twój postęp")
        mine_title.setObjectName("sectionLabel")
        mine_layout.addWidget(mine_title)
        how = QLabel(
            "Procent rośnie, gdy analizujesz kluczowe dowody, ujawniasz sprzeczności na "
            "przesłuchaniach, rozmawiasz z postaciami, łączysz dowody sznurkiem na tablicy "
            "i zapisujesz własne wnioski."
        )
        how.setObjectName("panelCaption")
        how.setWordWrap(True)
        mine_layout.addWidget(how)
        mine_layout.addSpacing(8)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.mine_host = QWidget()
        self.mine_layout = QVBoxLayout(self.mine_host)
        self.mine_layout.setContentsMargins(0, 0, 6, 0)
        self.mine_layout.setSpacing(4)
        self.mine_layout.addStretch(1)
        scroll.setWidget(self.mine_host)
        mine_layout.addWidget(scroll, 1)
        body.addWidget(mine, 3)
        root.addLayout(body, 1)

    def reload(self) -> None:
        if self._busy:
            self._pending = True
            return
        self._busy = True
        case_id = self._case_id
        self.async_runner.submit(lambda: get_leaderboard(case_id), self._show, self._failed)

    def _filter_changed(self, _index: int) -> None:
        self._case_id = self.case_filter.currentData()
        self.reload()

    def _failed(self, _message: str) -> None:
        self._busy = False
        self.caption.setText("Nie udało się odczytać wyników z lokalnego archiwum.")

    def _show(self, board: Leaderboard) -> None:
        self._busy = False
        if self._pending:
            self._pending = False
            self.reload()
            return
        self._sync_filter(board)
        self.table.set_rows(board.rows)
        if board.case_id is None:
            self.caption.setText(
                "Średni procent rozwiązania wszystkich spraw; nierozpoczęte liczą się jako 0%."
            )
        else:
            choice = next((case for case in board.cases if case.id == board.case_id), None)
            self.caption.setText(f"Procent rozwiązania sprawy {choice.code}." if choice else "")
        self._render_mine(board.my_progress)

    def _sync_filter(self, board: Leaderboard) -> None:
        wanted = [(None, "Wszystkie sprawy (średnia)")] + [
            (case.id, f"{case.code} · {case.title}") for case in board.cases
        ]
        current = [
            (self.case_filter.itemData(index), self.case_filter.itemText(index))
            for index in range(self.case_filter.count())
        ]
        if current == wanted:
            return
        self.case_filter.blockSignals(True)
        self.case_filter.clear()
        for data, text in wanted:
            self.case_filter.addItem(text, data)
        index = self.case_filter.findData(self._case_id) if self._case_id else 0
        self.case_filter.setCurrentIndex(max(0, index))
        self.case_filter.blockSignals(False)

    def _render_mine(self, cases: tuple[CaseProgress, ...]) -> None:
        while self.mine_layout.count() > 1:
            item = self.mine_layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        if not cases:
            empty = QLabel("Brak spraw w archiwum.")
            empty.setObjectName("emptyActivity")
            self.mine_layout.insertWidget(0, empty)
            return
        position = 0
        for case in cases:
            if self._case_id is not None and case.case_id != self._case_id:
                continue
            header = QLabel(f"{case.case_code} · {case.case_title}")
            header.setObjectName("ledgerTitle")
            header.setWordWrap(True)
            self.mine_layout.insertWidget(position, header)
            position += 1
            total = QProgressBar()
            total.setObjectName("scoreBar")
            total.setProperty("current", "true")
            total.setRange(0, 100)
            total.setValue(case.percent)
            total.setFormat(
                f"Raport złożony: {case.percent}/100 pkt"
                if case.report_score is not None
                else f"{case.percent}% rozwiązania"
                if case.started
                else "Śledztwo nierozpoczęte"
            )
            self.mine_layout.insertWidget(position, total)
            position += 1
            for part in () if case.report_score is not None else case.parts:
                row = QLabel(f"{part.label}: {part.done} z {part.total}  ·  waga {part.weight}%")
                row.setObjectName("panelCaption")
                row.setWordWrap(True)
                self.mine_layout.insertWidget(position, row)
                position += 1
            spacer = QFrame()
            spacer.setFixedHeight(14)
            self.mine_layout.insertWidget(position, spacer)
            position += 1
