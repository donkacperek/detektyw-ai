from __future__ import annotations

import json

from PySide6.QtCore import QSettings, QSize, Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app.services.cases.bootstrap import initialize_local_data
from app.ui.components.icons import icon
from app.ui.pages.ai_settings import AISettingsPage
from app.ui.pages.case_detail import CaseDetailPage
from app.ui.pages.case_library import CaseLibraryPage
from app.ui.pages.dashboard import DashboardPage
from app.ui.pages.deduction_board import DeductionBoardPage
from app.ui.pages.evidence_archive import EvidenceArchivePage
from app.ui.pages.interrogation import InterrogationPage
from app.ui.pages.journal import JournalPage
from app.ui.pages.timeline import TimelinePage
from app.ui.worker import AsyncRunner


PAGE_NAMES = {
    0: "Gabinet",
    1: "Kartoteka spraw",
    2: "Akta sprawy",
    3: "Ustawienia AI",
    4: "Przesłuchanie",
    5: "Archiwum dowodów",
    6: "Tablica dedukcji",
    7: "Chronologia",
    8: "Dziennik detektywa",
}


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("AI DETEKTYW")
        self.setMinimumSize(1040, 700)
        self.resize(1480, 920)
        self.async_runner = AsyncRunner(self)
        self._database_is_ready = False
        self.current_case_id = None
        self._build_layout()
        self.database_status.setText("ARCHIWUM  ·  SPRAWDZAM")
        self.database_status.setToolTip("Łączę z lokalnym PostgreSQL.")
        self.async_runner.submit(
            initialize_local_data, self._database_ready, self._database_failed
        )

    def _build_layout(self) -> None:
        root = QWidget()
        root.setObjectName("appRoot")
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(238)
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(17, 20, 17, 15)
        sidebar_layout.setSpacing(7)

        brand_row = QHBoxLayout()
        brand_row.setSpacing(11)
        brand_mark = QLabel("A")
        brand_mark.setObjectName("brandMark")
        brand_row.addWidget(brand_mark, 0, Qt.AlignmentFlag.AlignTop)
        brand_copy = QVBoxLayout()
        brand_copy.setSpacing(1)
        wordmark = QLabel("AI DETEKTYW")
        wordmark.setObjectName("wordmark")
        subbrand = QLabel("BIURO ŚLEDCZE  /  LOKALNIE")
        subbrand.setObjectName("brandSubtitle")
        brand_copy.addWidget(wordmark)
        brand_copy.addWidget(subbrand)
        brand_row.addLayout(brand_copy, 1)
        sidebar_layout.addLayout(brand_row)
        sidebar_layout.addSpacing(24)

        sidebar_layout.addWidget(self._group_label("BIURKO"))
        self.nav_dashboard = self._nav_button("Gabinet", "home")
        self.nav_cases = self._nav_button("Kartoteka spraw", "archive")
        self.nav_detail = self._nav_button("Akta sprawy", "file")
        self.nav_dashboard.clicked.connect(lambda: self._show_page(0))
        self.nav_cases.clicked.connect(lambda: self._show_page(1))
        self.nav_detail.clicked.connect(self._open_selected_case)
        for button in (self.nav_dashboard, self.nav_cases, self.nav_detail):
            sidebar_layout.addWidget(button)

        sidebar_layout.addSpacing(15)
        sidebar_layout.addWidget(self._group_label("NARZĘDZIA ŚLEDCZE"))
        self.nav_evidence = self._nav_button("Archiwum dowodów", "evidence")
        self.nav_deduction = self._nav_button("Tablica dedukcji", "board")
        self.nav_timeline = self._nav_button("Chronologia", "timeline")
        self.nav_journal = self._nav_button("Dziennik", "journal")
        self.nav_evidence.clicked.connect(self._open_selected_evidence)
        self.nav_deduction.clicked.connect(self._open_selected_deduction)
        self.nav_timeline.clicked.connect(self._open_selected_timeline)
        self.nav_journal.clicked.connect(self._open_selected_journal)
        for button in (
            self.nav_evidence,
            self.nav_deduction,
            self.nav_timeline,
            self.nav_journal,
        ):
            button.setEnabled(False)
            sidebar_layout.addWidget(button)

        sidebar_layout.addStretch(1)
        self.active_case_button = QPushButton("Wybierz akta w kartotece")
        self.active_case_button.setObjectName("activeCaseCard")
        self.active_case_button.setIcon(icon("file", "#c2a77b", 17))
        self.active_case_button.setIconSize(QSize(18, 18))
        self.active_case_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.active_case_button.setToolTip("Otwórz ostatnio wybrane akta")
        self.active_case_button.clicked.connect(self._open_selected_case)
        sidebar_layout.addWidget(self.active_case_button)

        self.nav_ai = self._nav_button("Ustawienia AI", "settings")
        self.nav_ai.clicked.connect(lambda: self._show_page(3))
        sidebar_layout.addWidget(self.nav_ai)

        self.reduce_motion = QCheckBox("Ogranicz animacje")
        self.reduce_motion.setObjectName("reducedMotion")
        self.reduce_motion.setChecked(
            QSettings().value("accessibility/reduce-motion", False, type=bool)
        )
        self.reduce_motion.toggled.connect(self._set_reduced_motion)
        sidebar_layout.addWidget(self.reduce_motion)

        local_tag = QLabel("●  AKTA PRZECHOWYWANE NA TYM KOMPUTERZE")
        local_tag.setObjectName("localStorageNote")
        local_tag.setWordWrap(True)
        sidebar_layout.addWidget(local_tag)

        content = QWidget()
        content.setObjectName("contentArea")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)
        topbar = QFrame()
        topbar.setObjectName("topbar")
        topbar.setFixedHeight(58)
        topbar_layout = QHBoxLayout(topbar)
        topbar_layout.setContentsMargins(29, 0, 28, 0)
        self.page_name = QLabel("GABINET")
        self.page_name.setObjectName("eyebrow")
        topbar_layout.addWidget(self.page_name)
        topbar_layout.addStretch(1)
        topbar_meta = QLabel("WYDZIAŁ SPRAW NIEWYJAŚNIONYCH")
        topbar_meta.setObjectName("monoMeta")
        topbar_layout.addWidget(topbar_meta)
        topbar_layout.addSpacing(18)
        self.database_status = QLabel("ARCHIWUM  ·  SPRAWDZAM")
        self.database_status.setObjectName("connectionBadge")
        topbar_layout.addWidget(self.database_status)
        content_layout.addWidget(topbar)

        self.pages = QStackedWidget()
        self.pages.setObjectName("pages")
        self.dashboard = DashboardPage(self.async_runner)
        self.case_library = CaseLibraryPage(self.async_runner)
        self.case_detail = CaseDetailPage(self.async_runner)
        self.ai_settings = AISettingsPage(self.async_runner)
        self.interrogation = InterrogationPage(self.async_runner)
        self.evidence_archive = EvidenceArchivePage(self.async_runner)
        self.deduction_board = DeductionBoardPage(self.async_runner)
        self.timeline = TimelinePage(self.async_runner)
        self.journal = JournalPage(self.async_runner)
        self.dashboard.open_cases.connect(lambda: self._show_page(1))
        self.dashboard.open_case.connect(self._open_case)
        self.case_library.open_case.connect(self._open_case)
        self.case_detail.back_requested.connect(lambda: self._show_page(1))
        self.case_detail.case_loaded.connect(self._case_context_updated)
        self.case_detail.session_started.connect(self._case_session_started)
        self.case_detail.interrogate_requested.connect(self._open_interrogation)
        self.case_detail.evidence_requested.connect(self._open_evidence)
        self.case_detail.deduction_requested.connect(self._open_deduction)
        self.case_detail.timeline_requested.connect(self._open_timeline)
        self.case_detail.journal_requested.connect(self._open_journal)
        self.interrogation.back_requested.connect(lambda: self._show_page(2))
        self.interrogation.turn_saved.connect(self._refresh_pages)
        self.evidence_archive.back_requested.connect(lambda: self._show_page(2))
        self.evidence_archive.deduction_requested.connect(self._open_deduction)
        self.deduction_board.back_requested.connect(lambda: self._show_page(2))
        self.deduction_board.evidence_requested.connect(self._open_evidence)
        self.timeline.back_requested.connect(lambda: self._show_page(2))
        self.journal.back_requested.connect(lambda: self._show_page(2))
        for page in (
            self.dashboard,
            self.case_library,
            self.case_detail,
            self.ai_settings,
            self.interrogation,
            self.evidence_archive,
            self.deduction_board,
            self.timeline,
            self.journal,
        ):
            self.pages.addWidget(page)
        content_layout.addWidget(self.pages, 1)

        root_layout.addWidget(sidebar)
        root_layout.addWidget(content, 1)
        self.setCentralWidget(root)
        self._show_page(0)
        self.case_library.board.set_reduced_motion(self.reduce_motion.isChecked())

    @staticmethod
    def _group_label(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("sidebarEyebrow")
        return label

    @staticmethod
    def _nav_button(title: str, icon_name: str) -> QPushButton:
        button = QPushButton(title)
        button.setObjectName("navButton")
        button.setProperty("glyph", icon_name)
        button.setIcon(icon(icon_name))
        button.setIconSize(QSize(18, 18))
        button.setCheckable(True)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setMinimumHeight(42)
        button.setToolTip(title)
        return button

    def _show_page(self, index: int) -> None:
        self.pages.setCurrentIndex(index)
        self.page_name.setText(PAGE_NAMES[index].upper())
        button_pages = {
            self.nav_dashboard: 0,
            self.nav_cases: 1,
            self.nav_detail: 2,
            self.nav_ai: 3,
            self.nav_evidence: 5,
            self.nav_deduction: 6,
            self.nav_timeline: 7,
            self.nav_journal: 8,
        }
        for button, page in button_pages.items():
            active = index == page or (button is self.nav_detail and index in (4, 5, 6))
            button.setChecked(active)
            button.setProperty("active", "true" if active else "false")
            button.setIcon(
                icon(
                    str(button.property("glyph")),
                    "#d2b988" if active else "#aaa397",
                )
            )
            button.style().unpolish(button)
            button.style().polish(button)
        if index == 0:
            self.dashboard.reload()
        elif index == 1:
            self.case_library.reload()
        elif index == 3 and self._database_is_ready:
            self.ai_settings.reload()

    def _open_selected_case(self) -> None:
        if self.current_case_id is None:
            self._show_page(1)
        elif self.case_detail.case_id != self.current_case_id:
            self._open_case(self.current_case_id)
        else:
            self._show_page(2)

    def _open_case(self, case_id: object) -> None:
        self.current_case_id = case_id
        for button in (
            self.nav_detail,
            self.nav_evidence,
            self.nav_deduction,
            self.nav_timeline,
            self.nav_journal,
        ):
            button.setEnabled(True)
        self.active_case_button.setText("  OSTATNIE AKTA\n  Otwórz wybraną sprawę")
        self.active_case_button.setToolTip("Otwórz ostatnio wybrane akta")
        settings = QSettings()
        try:
            recent = json.loads(settings.value("activity/recent-case-ids", "[]"))
        except (TypeError, ValueError):
            recent = []
        case_key = str(case_id)
        recent = [key for key in recent if isinstance(key, str) and key != case_key]
        settings.setValue("activity/recent-case-ids", json.dumps([case_key, *recent[:4]]))
        self._show_page(2)
        self.case_detail.show_case(case_id)

    def _case_context_updated(self, _case_id: object, case_code: str, title: str) -> None:
        self.active_case_button.setText(f"  {case_code}  /  AKTA\n  {title}")
        self.active_case_button.setToolTip(f"Otwórz akta {case_code}: {title}")

    def _open_interrogation(self, case_id: object, character_id: object, character_kind: str) -> None:
        self._show_page(4)
        self.interrogation.open_interview(case_id, character_id, character_kind)

    def _open_evidence(self, case_id: object) -> None:
        self.current_case_id = case_id
        self._show_page(5)
        self.evidence_archive.open_case(case_id)

    def _open_deduction(self, case_id: object) -> None:
        self.current_case_id = case_id
        self._show_page(6)
        self.deduction_board.open_case(case_id)

    def _open_timeline(self, case_id: object) -> None:
        self.current_case_id = case_id
        self._show_page(7)
        self.timeline.open_case(case_id)

    def _open_journal(self, case_id: object) -> None:
        self.current_case_id = case_id
        self._show_page(8)
        self.journal.open_case(case_id)

    def _open_selected_evidence(self) -> None:
        if self.current_case_id is None:
            self._show_page(1)
        else:
            self._open_evidence(self.current_case_id)

    def _open_selected_deduction(self) -> None:
        if self.current_case_id is None:
            self._show_page(1)
        else:
            self._open_deduction(self.current_case_id)

    def _open_selected_timeline(self) -> None:
        if self.current_case_id is None:
            self._show_page(1)
        else:
            self._open_timeline(self.current_case_id)

    def _open_selected_journal(self) -> None:
        if self.current_case_id is None:
            self._show_page(1)
        else:
            self._open_journal(self.current_case_id)

    def _set_reduced_motion(self, enabled: bool) -> None:
        QSettings().setValue("accessibility/reduce-motion", enabled)
        if hasattr(self, "case_library"):
            self.case_library.board.set_reduced_motion(enabled)

    def _refresh_pages(self) -> None:
        self.dashboard.reload()
        self.case_library.reload()

    def _case_session_started(self) -> None:
        self._refresh_pages()
        if self.case_detail.case_id is not None:
            self.case_detail.show_case(self.case_detail.case_id)

    def _database_ready(self, database_name: str) -> None:
        self._database_is_ready = True
        self.database_status.setText("ARCHIWUM  ·  GOTOWE")
        self.database_status.setToolTip(f"Lokalny PostgreSQL: {database_name}")
        self.database_status.setObjectName("statusGood")
        self.database_status.style().unpolish(self.database_status)
        self.database_status.style().polish(self.database_status)
        self._refresh_pages()
        if self.pages.currentIndex() == 3:
            self.ai_settings.reload()

    def _database_failed(self, error_type: str) -> None:
        self.database_status.setText("ARCHIWUM  ·  OFFLINE")
        self.database_status.setToolTip(
            f"Nie udało się połączyć z lokalnym PostgreSQL ({error_type}). Sprawdź Docker Desktop."
        )
        self.database_status.setObjectName("statusBad")
        self.database_status.style().unpolish(self.database_status)
        self.database_status.style().polish(self.database_status)

    def closeEvent(self, event: QCloseEvent) -> None:
        self.async_runner.wait_for_done()
        super().closeEvent(event)
