from __future__ import annotations

from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from app.services.cases.queries import CaseSummary, list_cases
from app.ui.components.case_board import CaseBoardView
from app.ui.components.cork_frame import CorkFrame
from app.ui.worker import AsyncRunner


STATUS_LABELS = {
    "available": "Do podjęcia",
    "active": "W toku",
    "solved": "Zamknięta",
    "archived": "Nierozwiązana",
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
        layout.setContentsMargins(30, 20, 30, 20)
        layout.setSpacing(12)

        heading = QHBoxLayout()
        heading.setSpacing(18)
        title_block = QVBoxLayout()
        title_block.setSpacing(1)
        eyebrow = QLabel("AKTA ŚLEDCZE   /   TABLICA SPRAW")
        eyebrow.setObjectName("eyebrow")
        title_block.addWidget(eyebrow)
        title = QLabel("Ściana spraw")
        title.setObjectName("displayTitle")
        title_block.addWidget(title)
        heading.addLayout(title_block, 1)

        controls = QHBoxLayout()
        controls.setSpacing(8)
        self.search = QLineEdit()
        self.search.setObjectName("archiveSearch")
        self.search.setPlaceholderText("Szukaj w aktach…")
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(220)
        self.search.textChanged.connect(self.reload)
        controls.addWidget(self.search)
        self.status_filter = QComboBox()
        self.status_filter.addItem("Wszystkie", "all")
        for status, label in STATUS_LABELS.items():
            self.status_filter.addItem(label, status)
        self.status_filter.currentIndexChanged.connect(self._apply_filter)
        controls.addWidget(self.status_filter)
        heading.addLayout(controls)
        layout.addLayout(heading)

        board_bar = QHBoxLayout()
        self.result_label = QLabel("ŁĄCZĘ Z LOKALNYM ARCHIWUM…")
        self.result_label.setObjectName("monoMeta")
        board_bar.addWidget(self.result_label)
        board_bar.addSpacing(10)
        self.hint = QLabel("PRZECIĄGNIJ AKTA  ·  PRAWY PRZYCISK: WARSTWA  ·  KÓŁKO: ZOOM  ·  PUSTE POLE: PRZESUŃ")
        self.hint.setObjectName("boardHint")
        board_bar.addWidget(self.hint, 1)
        self.zoom_label = QLabel("100%")
        self.zoom_label.setObjectName("monoMeta")
        self.zoom_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.zoom_label.setMinimumWidth(46)
        board_bar.addWidget(self.zoom_label)
        zoom_button = QPushButton("RESET ZOOM")
        zoom_button.setObjectName("secondaryButton")
        zoom_button.setCursor(Qt.CursorShape.PointingHandCursor)
        zoom_button.clicked.connect(self._reset_zoom)
        board_bar.addWidget(zoom_button)
        layout.addLayout(board_bar)

        self.board = CaseBoardView()
        self.board.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.board.case_opened.connect(self.open_case.emit)
        self.board.zoom_changed.connect(self.zoom_label.setText)
        self.board_frame = CorkFrame(self.board)
        layout.addWidget(self.board_frame, 1)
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
        chosen = self.status_filter.currentData()
        cases = [case for case in self._loaded_cases if chosen == "all" or case.status == chosen]
        self.result_label.setText(f"{len(cases):02d} AKT WIDOCZNYCH  ·  POSTĘP ZAPISYWANY LOKALNIE")
        self.board.populate(cases)
        if not cases:
            empty = self.board.board_scene.addText(
                "BRAK AKT W TEJ CZĘŚCI ARCHIWUM\nZmień wyszukiwanie lub filtr statusu.",
            )
            empty.setDefaultTextColor(Qt.GlobalColor.lightGray)
            empty.setPos(330, 270)
            self.result_label.setText("NIE ZNALEZIONO AKT")

    def _reset_zoom(self) -> None:
        self.board.reset_zoom()
        self.board.centerOn(self.board.board_scene.sceneRect().center())

    def _show_error(self, error_type: str) -> None:
        self._loaded_cases = []
        self.board.populate([])
        self.result_label.setText("ARCHIWUM NIEDOSTĘPNE")
        error = self.board.board_scene.addText(
            f"NIE MOŻNA ODCZYTAĆ AKT\n{error_type}\nSprawdź lokalny PostgreSQL.",
        )
        error.setDefaultTextColor(Qt.GlobalColor.lightGray)
        error.setPos(330, 270)
