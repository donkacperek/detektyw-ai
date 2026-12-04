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

from app.services.accounts.profiles import ProfileSummary, log_out
from app.services.cases.bootstrap import initialize_local_data
from app.ui.components.atmosphere import AtmosphereSurface
from app.ui.components.icons import icon
from app.ui.pages.ai_settings import AISettingsPage
from app.ui.pages.case_detail import CaseDetailPage
from app.ui.pages.case_library import CaseLibraryPage
from app.ui.pages.dashboard import DashboardPage, recent_cases_key
from app.ui.pages.deduction_board import DeductionBoardPage
from app.ui.pages.evidence_archive import EvidenceArchivePage
from app.ui.pages.interrogation import InterrogationPage
from app.ui.pages.case_report import CaseReportPage
from app.ui.pages.journal import JournalPage
from app.ui.pages.leaderboard import LeaderboardPage
from app.ui.pages.login import LoginPage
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
    9: "Tabela wyników",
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
        self.database_status.setText("Łączę z archiwum…")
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
        sidebar.setFixedWidth(240)
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(0, 26, 0, 18)
        sidebar_layout.setSpacing(2)

        brand_copy = QVBoxLayout()
        brand_copy.setContentsMargins(24, 0, 20, 0)
        brand_copy.setSpacing(0)
        wordmark = QLabel("AI Detektyw")
        wordmark.setObjectName("wordmark")
        subbrand = QLabel("Biuro spraw niewyjaśnionych")
        subbrand.setObjectName("brandSubtitle")
        brand_copy.addWidget(wordmark)
        brand_copy.addWidget(subbrand)
        sidebar_layout.addLayout(brand_copy)
        sidebar_layout.addSpacing(20)

        player_card = QFrame()
        player_card.setObjectName("playerCard")
        player_layout = QHBoxLayout(player_card)
        player_layout.setContentsMargins(12, 9, 10, 9)
        player_layout.setSpacing(8)
        player_copy = QVBoxLayout()
        player_copy.setSpacing(0)
        player_caption = QLabel("Zalogowany detektyw")
        player_caption.setObjectName("playerCaption")
        player_copy.addWidget(player_caption)
        self.player_name = QLabel("")
        self.player_name.setObjectName("playerName")
        player_copy.addWidget(self.player_name)
        player_layout.addLayout(player_copy, 1)
        self.logout_button = QPushButton("Wyloguj")
        self.logout_button.setObjectName("logoutButton")
        self.logout_button.setIcon(icon("logout", "#a39e99", 16))
        self.logout_button.setIconSize(QSize(14, 14))
        self.logout_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.logout_button.setToolTip("Wyloguj się i wróć do ekranu wyboru detektywa")
        self.logout_button.clicked.connect(self._log_out)
        player_layout.addWidget(self.logout_button, 0, Qt.AlignmentFlag.AlignVCenter)
        player_row = QHBoxLayout()
        player_row.setContentsMargins(16, 0, 16, 0)
        player_row.addWidget(player_card)
        sidebar_layout.addLayout(player_row)
        sidebar_layout.addSpacing(22)

        sidebar_layout.addWidget(self._group_label("Biurko"))
        self.nav_dashboard = self._nav_button("Gabinet", "home")
        self.nav_cases = self._nav_button("Kartoteka spraw", "archive")
        self.nav_detail = self._nav_button("Akta sprawy", "file")
        self.nav_ranking = self._nav_button("Tabela wyników", "ranking")
        self.nav_dashboard.clicked.connect(lambda: self._show_page(0))
        self.nav_cases.clicked.connect(lambda: self._show_page(1))
        self.nav_detail.clicked.connect(self._open_selected_case)
        self.nav_ranking.clicked.connect(lambda: self._show_page(9))
        for button in (self.nav_dashboard, self.nav_cases, self.nav_detail, self.nav_ranking):
            sidebar_layout.addWidget(button)

        sidebar_layout.addSpacing(22)
        sidebar_layout.addWidget(self._group_label("Śledztwo"))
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
        self.active_case_button = QPushButton("  Nie wybrano sprawy")
        self.active_case_button.setObjectName("activeCaseCard")
        self.active_case_button.setIcon(icon("file", "#e25a52", 17))
        self.active_case_button.setIconSize(QSize(18, 18))
        self.active_case_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.active_case_button.setToolTip("Otwórz ostatnio wybrane akta")
        self.active_case_button.clicked.connect(self._open_selected_case)
        case_card_row = QHBoxLayout()
        case_card_row.setContentsMargins(16, 0, 16, 10)
        case_card_row.addWidget(self.active_case_button)
        sidebar_layout.addLayout(case_card_row)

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

        footer = QVBoxLayout()
        footer.setContentsMargins(24, 10, 20, 0)
        footer.setSpacing(3)
        self.database_status = QLabel("Łączę z archiwum…")
        self.database_status.setObjectName("connectionBadge")
        footer.addWidget(self.database_status)
        local_tag = QLabel("Akta są zapisywane tylko na tym komputerze.")
        local_tag.setObjectName("localStorageNote")
        local_tag.setWordWrap(True)
        footer.addWidget(local_tag)
        footer_rule = QFrame()
        footer_rule.setObjectName("sidebarRule")
        footer_rule.setFixedHeight(1)
        sidebar_layout.addWidget(footer_rule)
        sidebar_layout.addLayout(footer)

        content = AtmosphereSurface()
        content.setObjectName("contentArea")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)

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
        self.leaderboard = LeaderboardPage(self.async_runner)
        self.case_report = CaseReportPage(self.async_runner)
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
        self.case_detail.report_requested.connect(self._open_report)
        self.case_report.back_requested.connect(self._back_to_case)
        self.case_report.report_filed.connect(self._refresh_pages)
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
            self.leaderboard,
            self.case_report,
        ):
            self.pages.addWidget(page)
        content_layout.addWidget(self.pages, 1)

        root_layout.addWidget(sidebar)
        root_layout.addWidget(content, 1)

        # The game opens on the login screen; the office appears after logging in.
        self.login_page = LoginPage(self.async_runner)
        self.login_page.logged_in.connect(self._logged_in)
        self.screens = QStackedWidget()
        self.screens.setObjectName("screens")
        self.screens.addWidget(self.login_page)
        self.screens.addWidget(root)
        self.setCentralWidget(self.screens)
        self.screens.setCurrentWidget(self.login_page)
        self._show_page(0)
        self.case_library.board.set_reduced_motion(self.reduce_motion.isChecked())
        self.login_page.set_reduced_motion(self.reduce_motion.isChecked())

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
        button.setMinimumHeight(40)
        button.setToolTip(title)
        return button

    def _show_page(self, index: int) -> None:
        self.pages.setCurrentIndex(index)

        button_pages = {
            self.nav_dashboard: 0,
            self.nav_cases: 1,
            self.nav_detail: 2,
            self.nav_ai: 3,
            self.nav_evidence: 5,
            self.nav_deduction: 6,
            self.nav_timeline: 7,
            self.nav_journal: 8,
            self.nav_ranking: 9,
        }
        for button, page in button_pages.items():
            active = index == page or (button is self.nav_detail and index in (4, 5, 6, 10))
            button.setChecked(active)
            button.setProperty("active", "true" if active else "false")
            button.setIcon(
                icon(
                    str(button.property("glyph")),
                    "#e25a52" if active else "#807b78",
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
        elif index == 9 and self._database_is_ready:
            self.leaderboard.reload()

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
        self.active_case_button.setText("  Ostatnie akta\n  Otwórz wybraną sprawę")
        self.active_case_button.setToolTip("Otwórz ostatnio wybrane akta")
        settings = QSettings()
        settings_key = recent_cases_key()
        try:
            recent = json.loads(settings.value(settings_key, "[]"))
        except (TypeError, ValueError):
            recent = []
        case_key = str(case_id)
        recent = [key for key in recent if isinstance(key, str) and key != case_key]
        settings.setValue(settings_key, json.dumps([case_key, *recent[:4]]))
        self._show_page(2)
        self.case_detail.show_case(case_id)

    def _case_context_updated(self, _case_id: object, case_code: str, title: str) -> None:
        self.active_case_button.setText(f"  {title}\n  Sprawa {case_code}")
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

    def _open_report(self, case_id: object) -> None:
        self.current_case_id = case_id
        self._show_page(10)
        self.case_report.open_case(case_id)

    def _back_to_case(self) -> None:
        self._show_page(2)
        if self.case_detail.case_id is not None:
            self.case_detail.show_case(self.case_detail.case_id)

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
            self.dashboard.set_reduced_motion(enabled)
        if hasattr(self, "login_page"):
            self.login_page.set_reduced_motion(enabled)

    def _refresh_pages(self) -> None:
        self.dashboard.reload()
        self.case_library.reload()
        if self.pages.currentIndex() == 9:
            self.leaderboard.reload()

    def _logged_in(self, profile: ProfileSummary) -> None:
        self.player_name.setText(profile.nickname)
        self.player_name.setToolTip(f"Grasz jako {profile.nickname}")
        self.setWindowTitle(f"AI DETEKTYW · {profile.nickname}")
        self._clear_case_context()
        self.screens.setCurrentIndex(1)
        self._show_page(0)
        self.case_library.reload()

    def _log_out(self) -> None:
        log_out()
        self._clear_case_context()
        self.player_name.setText("")
        self.setWindowTitle("AI DETEKTYW")
        self.screens.setCurrentWidget(self.login_page)
        self.login_page.reset()

    def _clear_case_context(self) -> None:
        """Forget the previous player's open case so nothing of theirs stays on screen."""
        self.current_case_id = None
        self.case_detail.case_id = None
        for button in (
            self.nav_detail,
            self.nav_evidence,
            self.nav_deduction,
            self.nav_timeline,
            self.nav_journal,
        ):
            button.setEnabled(button is self.nav_detail)
        self.active_case_button.setText("  Nie wybrano sprawy")
        self.active_case_button.setToolTip("Otwórz ostatnio wybrane akta")

    def _case_session_started(self) -> None:
        self._refresh_pages()
        if self.case_detail.case_id is not None:
            self.case_detail.show_case(self.case_detail.case_id)

    def _database_ready(self, database_name: str) -> None:
        self._database_is_ready = True
        self.database_status.setText("●  Archiwum gotowe")
        self.database_status.setToolTip(f"Lokalny PostgreSQL: {database_name}")
        self.database_status.setObjectName("statusGood")
        self.database_status.style().unpolish(self.database_status)
        self.database_status.style().polish(self.database_status)
        self._refresh_pages()
        if self.pages.currentIndex() == 3:
            self.ai_settings.reload()
        self.login_page.set_database_ready(True)

    def _database_failed(self, error_type: str) -> None:
        self.login_page.set_database_ready(
            False,
            "Nie udało się połączyć z lokalnym archiwum (PostgreSQL). "
            "Uruchom Docker Desktop i bazę, a potem otwórz grę ponownie.",
        )
        self.database_status.setText("●  Archiwum niedostępne")
        self.database_status.setToolTip(
            f"Nie udało się połączyć z lokalnym PostgreSQL ({error_type}). Sprawdź Docker Desktop."
        )
        self.database_status.setObjectName("statusBad")
        self.database_status.style().unpolish(self.database_status)
        self.database_status.style().polish(self.database_status)

    def closeEvent(self, event: QCloseEvent) -> None:
        self.async_runner.wait_for_done()
        super().closeEvent(event)
