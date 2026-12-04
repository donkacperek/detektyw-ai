from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.services.accounts.profiles import (
    AccountError,
    NICKNAME_MAX,
    ProfileSummary,
    create_account,
    is_nickname_taken,
    list_accounts,
    log_in,
    normalize_nickname,
)
from app.services.accounts.progress import Leaderboard, get_leaderboard
from app.ui.components.atmosphere import AtmosphereSurface, CinematicHero
from app.ui.components.leaderboard_table import LeaderboardTable
from app.ui.worker import AsyncRunner


MAX_QUICK_ACCOUNTS = 6


class LoginPage(QWidget):
    """Start screen: type a nickname to play, or create a new account."""

    logged_in = Signal(object)

    def __init__(self, async_runner: AsyncRunner, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.async_runner = async_runner
        self._ready = False
        self._busy = False
        self._check_serial = 0
        # True once the typed nickname is known to belong to an existing account.
        self._taken = False

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.hero = CinematicHero("noir-typewriter.jpg", focus_x=0.7)
        hero_copy = QVBoxLayout(self.hero)
        hero_copy.setContentsMargins(56, 52, 56, 52)
        wordmark = QLabel("AI Detektyw")
        wordmark.setObjectName("wordmark")
        hero_copy.addWidget(wordmark)
        subtitle = QLabel("Biuro spraw niewyjaśnionych")
        subtitle.setObjectName("brandSubtitle")
        hero_copy.addWidget(subtitle)
        hero_copy.addStretch(1)
        greeting = QLabel("Kto dziś prowadzi\nśledztwo?")
        greeting.setObjectName("heroGreeting")
        hero_copy.addWidget(greeting)
        hero_copy.addSpacing(12)
        lead = QLabel(
            "Każdy detektyw ma własne konto: swoje sprawy, notatki, tablicę z czerwonymi "
            "sznurkami i rozmowy z postaciami. Postęp zapisuje się na tym komputerze."
        )
        lead.setObjectName("heroBody")
        lead.setWordWrap(True)
        lead.setMaximumWidth(520)
        hero_copy.addWidget(lead)
        root.addWidget(self.hero, 5)

        side = AtmosphereSurface()
        side.setObjectName("loginSide")
        side_layout = QVBoxLayout(side)
        side_layout.setContentsMargins(48, 52, 48, 40)
        side_layout.setSpacing(0)

        title = QLabel("Wejdź do biura")
        title.setObjectName("pageTitle")
        side_layout.addWidget(title)
        side_layout.addSpacing(6)
        hint = QLabel("Wpisz swój nick, aby wrócić do gry, albo załóż nowe konto.")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        side_layout.addWidget(hint)
        side_layout.addSpacing(22)

        self.nickname = QLineEdit()
        self.nickname.setObjectName("nicknameInput")
        self.nickname.setPlaceholderText("Imię lub nick detektywa")
        self.nickname.setMaxLength(NICKNAME_MAX + 8)
        self.nickname.setAccessibleName("Nick detektywa")
        self.nickname.textChanged.connect(self._nickname_changed)
        self.nickname.returnPressed.connect(self._log_in)
        side_layout.addWidget(self.nickname)
        side_layout.addSpacing(8)
        self.status = QLabel("Łączę z archiwum…")
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        self.status.setMinimumHeight(38)
        self.status.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        side_layout.addWidget(self.status)
        side_layout.addSpacing(6)

        actions = QHBoxLayout()
        actions.setSpacing(10)
        self.login_button = QPushButton("Graj jako ten detektyw")
        self.login_button.setObjectName("primaryButton")
        self.login_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.login_button.clicked.connect(self._log_in)
        actions.addWidget(self.login_button)
        self.create_button = QPushButton("Załóż nowe konto")
        self.create_button.setObjectName("secondaryButton")
        self.create_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.create_button.clicked.connect(self._create)
        actions.addWidget(self.create_button)
        actions.addStretch(1)
        side_layout.addLayout(actions)
        side_layout.addSpacing(30)

        accounts_title = QLabel("Zapisani detektywi")
        accounts_title.setObjectName("sectionLabel")
        side_layout.addWidget(accounts_title)
        side_layout.addSpacing(8)
        self.accounts_host = QFrame()
        self.accounts_host.setObjectName("plainSection")
        self.accounts_layout = QGridLayout(self.accounts_host)
        self.accounts_layout.setContentsMargins(0, 0, 0, 0)
        self.accounts_layout.setHorizontalSpacing(8)
        self.accounts_layout.setVerticalSpacing(8)
        side_layout.addWidget(self.accounts_host)
        side_layout.addSpacing(28)

        board_title = QLabel("Tabela wyników")
        board_title.setObjectName("sectionLabel")
        side_layout.addWidget(board_title)
        side_layout.addSpacing(4)
        board_caption = QLabel("Średni procent rozwiązania wszystkich spraw.")
        board_caption.setObjectName("panelCaption")
        side_layout.addWidget(board_caption)
        side_layout.addSpacing(8)
        self.leaderboard = LeaderboardTable(compact=True)
        side_layout.addWidget(self.leaderboard, 1)
        root.addWidget(side, 4)

        self._check_timer = QTimer(self)
        self._check_timer.setSingleShot(True)
        self._check_timer.setInterval(350)
        self._check_timer.timeout.connect(self._check_nickname)
        self._sync_buttons()

    # ----- state ------------------------------------------------------------
    def set_reduced_motion(self, enabled: bool) -> None:
        self.hero.set_reduced_motion(enabled)

    def set_database_ready(self, ready: bool, message: str = "") -> None:
        self._ready = ready
        if ready:
            self._set_status("Wpisz nick, aby zacząć.", "muted")
            self.reload()
        else:
            self._set_status(message or "Archiwum jest niedostępne.", "statusBad")
        self._sync_buttons()

    def reset(self) -> None:
        """Show the screen again after logging out."""
        self._busy = False
        self.nickname.clear()
        if self._ready:
            self._set_status("Wylogowano. Wpisz nick, aby zacząć.", "muted")
            self.reload()
        self._sync_buttons()
        self.nickname.setFocus()

    def reload(self) -> None:
        if not self._ready:
            return
        self.async_runner.submit(
            lambda: (list_accounts(), get_leaderboard()),
            self._show_accounts,
            lambda _error: self._set_status("Nie udało się odczytać listy kont.", "statusBad"),
        )

    def _show_accounts(self, result: tuple[list[ProfileSummary], Leaderboard]) -> None:
        accounts, leaderboard = result
        while self.accounts_layout.count():
            item = self.accounts_layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        if not accounts:
            empty = QLabel("Nikt jeszcze nie założył konta. Bądź pierwszy.")
            empty.setObjectName("emptyActivity")
            self.accounts_layout.addWidget(empty, 0, 0)
        for index, account in enumerate(accounts[:MAX_QUICK_ACCOUNTS]):
            button = QPushButton(account.nickname)
            button.setObjectName("accountChip")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setToolTip(f"Graj jako {account.nickname}")
            button.clicked.connect(lambda _checked=False, name=account.nickname: self._quick_login(name))
            self.accounts_layout.addWidget(button, index // 3, index % 3)
        if len(accounts) > MAX_QUICK_ACCOUNTS:
            more = QLabel(f"…i jeszcze {len(accounts) - MAX_QUICK_ACCOUNTS}. Wpisz nick powyżej.")
            more.setObjectName("panelCaption")
            self.accounts_layout.addWidget(more, 2, 0, 1, 3)
        self.leaderboard.set_rows(leaderboard.rows)

    # ----- nickname checks ---------------------------------------------------
    def _nickname_changed(self, _text: str) -> None:
        self._check_serial += 1
        self._taken = False
        self._sync_buttons()
        if not self._ready or self._busy:
            return
        try:
            normalize_nickname(self.nickname.text())
        except AccountError as error:
            self._set_status(error.user_message if self.nickname.text().strip() else
                             "Wpisz nick, aby zacząć.", "muted")
            self._check_timer.stop()
            return
        self._set_status("Sprawdzam nick…", "muted")
        self._check_timer.start()

    def _check_nickname(self) -> None:
        serial = self._check_serial
        text = self.nickname.text()
        self.async_runner.submit(
            lambda: is_nickname_taken(text),
            lambda taken: self._show_check(serial, taken),
            lambda _error: None,
        )

    def _show_check(self, serial: int, taken: bool) -> None:
        if serial != self._check_serial or self._busy:
            return
        self._taken = taken
        self._sync_buttons()
        if taken:
            self._set_status(
                "To konto już istnieje: kliknij „Graj jako ten detektyw”. "
                "Nowego konta o tym nicku nie można założyć.",
                "statusInfo",
            )
        else:
            self._set_status("Nick jest wolny: możesz założyć nowe konto.", "statusGood")

    # ----- actions -----------------------------------------------------------
    def _quick_login(self, nickname: str) -> None:
        self.nickname.setText(nickname)
        self._log_in()

    def _log_in(self) -> None:
        self._run(log_in, "Otwieram akta detektywa…")

    def _create(self) -> None:
        self._run(create_account, "Zakładam konto…")

    def _run(self, action, message: str) -> None:
        if not self._ready or self._busy:
            return
        text = self.nickname.text()
        try:
            normalize_nickname(text)
        except AccountError as error:
            self._set_status(error.user_message, "statusBad")
            return
        self._busy = True
        self._check_timer.stop()
        self._sync_buttons()
        self._set_status(message, "muted")
        self.async_runner.submit(lambda: action(text), self._done, self._failed)

    def _done(self, profile: ProfileSummary) -> None:
        self._busy = False
        self._sync_buttons()
        self.logged_in.emit(profile)

    def _failed(self, message: str) -> None:
        self._busy = False
        self._sync_buttons()
        readable = message if " " in message else "Nie udało się zalogować. Sprawdź połączenie z archiwum."
        self._set_status(readable, "statusBad")

    def _sync_buttons(self) -> None:
        has_text = bool(self.nickname.text().strip())
        enabled = self._ready and not self._busy and has_text
        self.login_button.setEnabled(enabled)
        # A nickname that already has an account cannot be registered again.
        self.create_button.setEnabled(enabled and not self._taken)
        self.create_button.setToolTip(
            "Ten nick jest zajęty." if self._taken else "Załóż nowe konto z tym nickiem."
        )
        self.nickname.setEnabled(self._ready and not self._busy)

    def _set_status(self, text: str, style: str) -> None:
        self.status.setText(text)
        self.status.setObjectName(style)
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)
