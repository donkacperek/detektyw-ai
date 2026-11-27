from __future__ import annotations

from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from app.services.cases.queries import CaseSummary, list_cases
from app.ui.components.case_artwork import CaseArtwork
from app.ui.worker import AsyncRunner


STATUS_LABELS = {
    "available": "Do podjęcia",
    "active": "W toku",
    "solved": "Rozwiązana",
    "archived": "W archiwum",
}


class CaseLibraryPage(QWidget):
    open_case = Signal(object)

    def __init__(self, async_runner: AsyncRunner, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.async_runner = async_runner
        self._loaded_cases: list[CaseSummary] = []
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(180)
        self._search_timer.timeout.connect(self._load)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(38, 24, 38, 28)
        layout.setSpacing(15)

        eyebrow = QLabel("WYDZIAŁ SPRAW NIEWYJAŚNIONYCH   /   REJESTR AKT")
        eyebrow.setObjectName("eyebrow")
        layout.addWidget(eyebrow)

        heading = QHBoxLayout()
        heading.setSpacing(22)
        title_column = QVBoxLayout()
        title_column.setSpacing(4)
        title = QLabel("Archiwum spraw")
        title.setObjectName("displayTitle")
        title_column.addWidget(title)
        subtitle = QLabel("Każda teczka kryje osobną historię. Otwórz akta i sprawdź, co naprawdę wydarzyło się tej nocy.")
        subtitle.setObjectName("muted")
        subtitle.setWordWrap(True)
        title_column.addWidget(subtitle)
        heading.addLayout(title_column, 1)

        controls = QVBoxLayout()
        controls.setSpacing(7)
        self.search = QLineEdit()
        self.search.setObjectName("archiveSearch")
        self.search.setPlaceholderText("Szukaj akt po tytule lub numerze…")
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(270)
        self.search.textChanged.connect(self.reload)
        controls.addWidget(self.search)
        self.status_filter = QComboBox()
        self.status_filter.addItem("Wszystkie sprawy", "all")
        for status, label in STATUS_LABELS.items():
            self.status_filter.addItem(label, status)
        self.status_filter.currentIndexChanged.connect(self._apply_filter)
        controls.addWidget(self.status_filter)
        heading.addLayout(controls)
        layout.addLayout(heading)

        bar = QHBoxLayout()
        self.result_label = QLabel("Wczytuję lokalne archiwum…")
        self.result_label.setObjectName("sectionLabel")
        bar.addWidget(self.result_label)
        bar.addStretch(1)
        local = QLabel("●  ZAPIS LOKALNY  ·  DOSTĘP OFFLINE")
        local.setObjectName("monoMeta")
        bar.addWidget(local)
        layout.addLayout(bar)

        scroll = QScrollArea()
        scroll.setObjectName("archiveScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.archive = QWidget()
        self.cards_layout = QGridLayout(self.archive)
        self.cards_layout.setContentsMargins(0, 2, 12, 16)
        self.cards_layout.setHorizontalSpacing(18)
        self.cards_layout.setVerticalSpacing(18)
        self.cards_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.cards_layout.setColumnStretch(0, 1)
        self.cards_layout.setColumnStretch(1, 1)
        scroll.setWidget(self.archive)
        layout.addWidget(scroll, 1)
        self.reload()

    def reload(self, _text: str = "") -> None:
        self._search_timer.start()

    def _load(self) -> None:
        query = self.search.text().strip()
        self.result_label.setText("ODCZYT AKT…")
        self.async_runner.submit(lambda: list_cases(query), self._show_cases, self._show_error)

    def _show_cases(self, cases: list[CaseSummary]) -> None:
        self._loaded_cases = cases
        self._apply_filter()

    def _apply_filter(self, _index: int = 0) -> None:
        self._clear_cards()
        chosen = self.status_filter.currentData()
        cases = [case for case in self._loaded_cases if chosen == "all" or case.status == chosen]
        self.result_label.setText(f"Znaleziono spraw: {len(cases)}")
        if not cases:
            self.cards_layout.addWidget(self._empty_state(), 0, 0, 1, 2)
            return
        if len(cases) == 1:
            self.cards_layout.addWidget(self._case_card(cases[0], featured=True), 0, 0, 1, 2)
            return
        for index, case in enumerate(cases):
            row, col = divmod(index, 2)
            self.cards_layout.addWidget(self._case_card(case, featured=False), row, col)
        self.archive.updateGeometry()

    def _case_card(self, case: CaseSummary, *, featured: bool) -> QFrame:
        card = QFrame()
        card.setObjectName("archiveCard")
        card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        card.setMinimumHeight(275 if featured else 335)
        card.setMaximumHeight(295 if featured else 355)
        card.setAccessibleName(f"Akta sprawy {case.case_code}: {case.title}")

        root = QHBoxLayout(card) if featured else QVBoxLayout(card)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        art_frame = QFrame()
        art_frame.setObjectName("archiveArtFrame")
        art = CaseArtwork(art_frame)
        art.setMinimumHeight(150 if featured else 165)
        if featured:
            art_frame.setMinimumWidth(300)
            art_frame.setMaximumWidth(370)
        art_layout = QVBoxLayout(art_frame)
        art_layout.setContentsMargins(0, 0, 0, 0)
        art_layout.addWidget(art)
        root.addWidget(art_frame, 0 if featured else 1)

        info = QWidget()
        info_layout = QVBoxLayout(info)
        info_layout.setContentsMargins(20, 17, 20, 16)
        info_layout.setSpacing(9)
        top = QHBoxLayout()
        code = QLabel(f"AKTA  /  {case.case_code}")
        code.setObjectName("monoMeta")
        top.addWidget(code)
        top.addStretch(1)
        status = QLabel(STATUS_LABELS.get(case.status, case.status).upper())
        status.setObjectName("caseStatus")
        status.setFixedHeight(26)
        status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        status.setProperty("caseStatus", case.status)
        top.addWidget(status, 0, Qt.AlignmentFlag.AlignVCenter)
        info_layout.addLayout(top)

        title = QLabel(case.title)
        title.setObjectName("archiveTitle")
        title.setWordWrap(True)
        info_layout.addWidget(title)
        synopsis = QLabel(case.synopsis)
        synopsis.setObjectName("archiveSynopsis")
        synopsis.setWordWrap(True)
        synopsis.setMaximumHeight(88 if featured else 58)
        info_layout.addWidget(synopsis)
        info_layout.addStretch(1)

        footer = QHBoxLayout()
        duration = f"{case.estimated_minutes} MIN" if case.estimated_minutes else "CZAS NIEZNANY"
        meta = QLabel(f"TRUDNOŚĆ  {case.difficulty}/5     ·     {duration}")
        meta.setObjectName("monoMeta")
        footer.addWidget(meta, 1)
        open_button = QPushButton("OTWÓRZ AKTA  →")
        open_button.setObjectName("archiveAction")
        open_button.setCursor(Qt.CursorShape.PointingHandCursor)
        open_button.clicked.connect(lambda _checked=False, case_id=case.id: self.open_case.emit(case_id))
        footer.addWidget(open_button, 0, Qt.AlignmentFlag.AlignRight)
        info_layout.addLayout(footer)
        root.addWidget(info, 1)
        return card

    @staticmethod
    def _empty_state() -> QFrame:
        state = QFrame()
        state.setObjectName("panel")
        state.setMinimumHeight(170)
        layout = QVBoxLayout(state)
        layout.setContentsMargins(26, 22, 26, 22)
        title = QLabel("Nie znaleziono takich akt")
        title.setObjectName("panelTitle")
        body = QLabel("Zmień filtr albo wpisz inne hasło, aby przeszukać lokalny rejestr.")
        body.setObjectName("muted")
        body.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(body)
        layout.addStretch(1)
        return state

    def _clear_cards(self) -> None:
        while self.cards_layout.count():
            item = self.cards_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def _show_error(self, error_type: str) -> None:
        self._clear_cards()
        self.result_label.setText("ARCHIWUM NIEDOSTĘPNE")
        error = QFrame()
        error.setObjectName("panel")
        inner = QVBoxLayout(error)
        inner.setContentsMargins(24, 20, 24, 20)
        title = QLabel("Nie można odczytać akt")
        title.setObjectName("panelTitle")
        detail = QLabel(f"{error_type}. Sprawdź połączenie z lokalnym PostgreSQL.")
        detail.setObjectName("muted")
        detail.setWordWrap(True)
        inner.addWidget(title)
        inner.addWidget(detail)
        self.cards_layout.addWidget(error, 0, 0)
