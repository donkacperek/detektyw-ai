import json

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QCheckBox,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app.services.cases.bootstrap import initialize_local_data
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


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("AI DETEKTYW")
        self.setMinimumSize(1040, 700)
        self.resize(1480, 920)
        self.async_runner = AsyncRunner(self)
        self._database_is_ready = False
        self._build_layout()
        self.database_status.setText("BAZA  /  SPRAWDZAM")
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
        sidebar.setFixedWidth(246)
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(19, 23, 19, 18)
        sidebar_layout.setSpacing(8)

        brand_row = QHBoxLayout()
        brand_row.setSpacing(10)
        brand_mark = QLabel("A")
        brand_mark.setObjectName("brandMark")
        brand_row.addWidget(brand_mark, 0, Qt.AlignmentFlag.AlignTop)
        brand_copy = QVBoxLayout()
        brand_copy.setSpacing(2)
        wordmark = QLabel("AI DETEKTYW")
        wordmark.setObjectName("wordmark")
        subbrand = QLabel("BIURO ŚLEDCZE  /  01")
        subbrand.setObjectName("brandSubtitle")
        brand_copy.addWidget(wordmark)
        brand_copy.addWidget(subbrand)
        brand_row.addLayout(brand_copy, 1)
        sidebar_layout.addLayout(brand_row)
        sidebar_layout.addSpacing(37)

        nav_label = QLabel("PRACA DETEKTYWA")
        nav_label.setObjectName("sidebarEyebrow")
        sidebar_layout.addWidget(nav_label)
        self.nav_dashboard = self._nav_button("01     Przegląd")
        self.nav_cases = self._nav_button("02     Tablica spraw")
        self.nav_timeline = self._nav_button("03     Chronologia")
        self.nav_journal = self._nav_button("04     Dziennik")
        self.nav_ai = self._nav_button("05     Ustawienia AI")
        self.nav_timeline.setEnabled(False)
        self.nav_journal.setEnabled(False)
        for button in (self.nav_dashboard, self.nav_cases, self.nav_timeline, self.nav_journal, self.nav_ai):
            sidebar_layout.addWidget(button)
        sidebar_layout.addStretch(1)

        self.reduce_motion = QCheckBox("Ogranicz animacje")
        self.reduce_motion.setObjectName("reducedMotion")
        self.reduce_motion.setChecked(QSettings().value("accessibility/reduce-motion", False, type=bool))
        self.reduce_motion.toggled.connect(
            lambda enabled: QSettings().setValue("accessibility/reduce-motion", enabled)
        )
        sidebar_layout.addWidget(self.reduce_motion)

        rule = QFrame()
        rule.setObjectName("hairline")
        rule.setFixedHeight(1)
        sidebar_layout.addWidget(rule)
        sidebar_layout.addSpacing(10)
        local_tag = QLabel("AKTA  /  PRZECHOWYWANE LOKALNIE")
        local_tag.setObjectName("brandSubtitle")
        local_tag.setWordWrap(True)
        sidebar_layout.addWidget(local_tag)
        privacy = QLabel("Wcześniej zapisane sprawy możesz przeglądać także bez internetu.")
        privacy.setObjectName("sidebarNote")
        privacy.setWordWrap(True)
        sidebar_layout.addWidget(privacy)

        content = QWidget()
        content.setObjectName("contentArea")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)
        topbar = QFrame()
        topbar.setObjectName("topbar")
        topbar_layout = QHBoxLayout(topbar)
        topbar_layout.setContentsMargins(34, 10, 34, 10)
        self.page_name = QLabel("GABINET DETEKTYWA")
        self.page_name.setObjectName("eyebrow")
        topbar_layout.addWidget(self.page_name)
        topbar_layout.addStretch(1)
        topbar_meta = QLabel("ARCHIWUM ŚLEDCZE  ·  WERSJA LOKALNA")
        topbar_meta.setObjectName("monoMeta")
        topbar_layout.addWidget(topbar_meta)
        topbar_layout.addSpacing(15)
        self.database_status = QLabel("BAZA  /  SPRAWDZAM")
        self.database_status.setObjectName("connectionBadge")
        topbar_layout.addWidget(self.database_status)
        content_layout.addWidget(topbar)

        self.pages = QStackedWidget()
        self.pages.setObjectName("pages")
        self.current_case_id = None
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

        self.nav_dashboard.clicked.connect(lambda: self._show_page(0))
        self.nav_cases.clicked.connect(lambda: self._show_page(1))
        self.nav_timeline.clicked.connect(lambda: self._open_timeline(self.current_case_id) if self.current_case_id else None)
        self.nav_journal.clicked.connect(lambda: self._open_journal(self.current_case_id) if self.current_case_id else None)
        self.nav_ai.clicked.connect(lambda: self._show_page(3))
        root_layout.addWidget(sidebar)
        root_layout.addWidget(content, 1)
        self.setCentralWidget(root)
        self._show_page(0)

    @staticmethod
    def _nav_button(title: str) -> QPushButton:
        button = QPushButton(title)
        button.setObjectName("navButton")
        button.setCheckable(True)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setMinimumHeight(44)
        return button

    def _show_page(self, index: int) -> None:
        self.pages.setCurrentIndex(index)
        self.nav_dashboard.setChecked(index == 0)
        self.nav_cases.setChecked(index in (1, 2, 4, 5, 6))
        self.nav_timeline.setChecked(index == 7)
        self.nav_journal.setChecked(index == 8)
        self.nav_ai.setChecked(index == 3)
        self.nav_dashboard.setProperty("active", "true" if index == 0 else "false")
        self.nav_cases.setProperty("active", "true" if index in (1, 2, 4, 5, 6) else "false")
        self.nav_timeline.setProperty("active", "true" if index == 7 else "false")
        self.nav_journal.setProperty("active", "true" if index == 8 else "false")
        self.nav_ai.setProperty("active", "true" if index == 3 else "false")
        for button in (self.nav_dashboard, self.nav_cases, self.nav_timeline, self.nav_journal, self.nav_ai):
            button.style().unpolish(button)
            button.style().polish(button)
        self.page_name.setText((
            "GABINET DETEKTYWA" if index == 0 else
            "TABLICA SPRAW" if index == 1 else
            "AKTA SPRAWY" if index == 2 else
            "USTAWIENIA AI" if index == 3 else
            "PRZESŁUCHANIE" if index == 4 else
            "ARCHIWUM DOWODÓW" if index == 5 else
            "TABLICA DEDUKCJI" if index == 6 else
            "CHRONOLOGIA" if index == 7 else
            "DZIENNIK DETEKTYWA"
        ))
        if index == 0:
            self.dashboard.reload()
        elif index == 1:
            self.case_library.reload()
        elif index == 3 and self._database_is_ready:
            self.ai_settings.reload()

    def _open_case(self, case_id: object) -> None:
        self.current_case_id = case_id
        self.nav_timeline.setEnabled(True)
        self.nav_journal.setEnabled(True)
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

    def _open_interrogation(self, case_id: object, character_id: object, character_kind: str) -> None:
        self._show_page(4)
        self.interrogation.open_interview(case_id, character_id, character_kind)

    def _open_evidence(self, case_id: object) -> None:
        self._show_page(5)
        self.evidence_archive.open_case(case_id)

    def _open_deduction(self, case_id: object) -> None:
        self._show_page(6)
        self.deduction_board.open_case(case_id)

    def _open_timeline(self, case_id: object) -> None:
        self.current_case_id = case_id
        self.nav_timeline.setEnabled(True)
        self._show_page(7)
        self.timeline.open_case(case_id)

    def _open_journal(self, case_id: object) -> None:
        self.current_case_id = case_id
        self.nav_journal.setEnabled(True)
        self._show_page(8)
        self.journal.open_case(case_id)

    def _refresh_pages(self) -> None:
        self.dashboard.reload()
        self.case_library.reload()

    def _case_session_started(self) -> None:
        self._refresh_pages()
        if self.case_detail.case_id is not None:
            self.case_detail.show_case(self.case_detail.case_id)

    def _database_ready(self, database_name: str) -> None:
        self._database_is_ready = True
        self.database_status.setText("BAZA  /  GOTOWA")
        self.database_status.setToolTip(f"Lokalny PostgreSQL: {database_name}")
        self.database_status.setObjectName("statusGood")
        self.database_status.style().unpolish(self.database_status)
        self.database_status.style().polish(self.database_status)
        self._refresh_pages()
        if self.pages.currentIndex() == 3:
            self.ai_settings.reload()

    def _database_failed(self, error_type: str) -> None:
        self.database_status.setText("BAZA  /  OFFLINE")
        self.database_status.setToolTip(
            f"Nie udało się połączyć z lokalnym PostgreSQL ({error_type}). Sprawdź Docker Desktop."
        )
        self.database_status.setObjectName("statusBad")
        self.database_status.style().unpolish(self.database_status)
        self.database_status.style().polish(self.database_status)

    def closeEvent(self, event: QCloseEvent) -> None:
        self.async_runner.wait_for_done()
        super().closeEvent(event)
