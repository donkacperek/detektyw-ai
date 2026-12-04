from __future__ import annotations

import json
from datetime import datetime
from uuid import UUID

from PySide6.QtCore import QSettings, Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from app.services.accounts.current import current_player
from app.services.cases.queries import (
    CaseSummary,
    DashboardNoteSummary,
    DashboardSummary,
    get_dashboard_summary,
    get_recent_cases,
    get_recent_dashboard_notes,
    list_cases,
)
from app.ui.components.atmosphere import CinematicHero
from app.ui.worker import AsyncRunner

WEEKDAYS = ("Poniedziałek", "Wtorek", "Środa", "Czwartek", "Piątek", "Sobota", "Niedziela")
MONTHS = (
    "stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca",
    "lipca", "sierpnia", "września", "października", "listopada", "grudnia",
)


def greeting(now: datetime, nickname: str | None = None) -> str:
    who = nickname or "detektywie"
    if now.hour >= 22 or now.hour < 5:
        return f"Późno już, {who}."
    if now.hour >= 18:
        return f"Dobry wieczór, {who}."
    return f"Dzień dobry, {who}."


def recent_cases_key() -> str:
    """QSettings key of recently opened cases, kept separately for each account."""
    player = current_player()
    owner = str(player.id) if player is not None else "guest"
    return f"activity/{owner}/recent-case-ids"


def office_date(now: datetime) -> str:
    return f"{WEEKDAYS[now.weekday()]}, {now.day} {MONTHS[now.month - 1]}, {now:%H:%M}"


class DashboardPage(QWidget):
    open_cases = Signal()
    open_case = Signal(object)

    def __init__(self, async_runner: AsyncRunner, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.async_runner = async_runner
        self._featured_case: CaseSummary | None = None
        self._busy = False
        self._reload_pending = False
        self._has_loaded_state = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.hero = CinematicHero("noir-typewriter.jpg", focus_x=0.74)
        self.hero.setMinimumHeight(430)
        copy = QVBoxLayout(self.hero)
        copy.setContentsMargins(56, 46, 56, 44)
        copy.setSpacing(0)
        self.date_line = QLabel("")
        self.date_line.setObjectName("heroDate")
        copy.addWidget(self.date_line)
        copy.addSpacing(6)
        self.title = QLabel("Dobry wieczór, detektywie.")
        self.title.setObjectName("heroGreeting")
        copy.addWidget(self.title)
        copy.addStretch(1)

        self.hero_label = QLabel("Akta wymagające uwagi")
        self.hero_label.setObjectName("heroEyebrow")
        copy.addWidget(self.hero_label)
        copy.addSpacing(8)
        self.active_text = QLabel("Otwieram lokalne archiwum…")
        self.active_text.setObjectName("heroTitle")
        self.active_text.setWordWrap(True)
        self.active_text.setMaximumWidth(640)
        copy.addWidget(self.active_text)
        copy.addSpacing(10)
        self.active_detail = QLabel("Sprawdzam zapisane śledztwa na tym komputerze.")
        self.active_detail.setObjectName("heroBody")
        self.active_detail.setWordWrap(True)
        self.active_detail.setMaximumWidth(540)
        copy.addWidget(self.active_detail)
        copy.addSpacing(10)
        self.hero_meta = QLabel("Postęp zapisuje się automatycznie.")
        self.hero_meta.setObjectName("heroMeta")
        copy.addWidget(self.hero_meta)
        copy.addSpacing(22)
        actions = QHBoxLayout()
        actions.setSpacing(10)
        self.open_button = QPushButton("Wróć do śledztwa")
        self.open_button.setObjectName("primaryButton")
        self.open_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_button.clicked.connect(self._open_featured)
        actions.addWidget(self.open_button)
        archive_button = QPushButton("Kartoteka spraw")
        archive_button.setObjectName("ghostButton")
        archive_button.setCursor(Qt.CursorShape.PointingHandCursor)
        archive_button.clicked.connect(self.open_cases.emit)
        actions.addWidget(archive_button)
        actions.addStretch(1)
        copy.addLayout(actions)
        outer.addWidget(self.hero, 5)

        desk = QWidget()
        desk_layout = QHBoxLayout(desk)
        desk_layout.setContentsMargins(56, 26, 56, 30)
        desk_layout.setSpacing(48)
        self.notes_panel, self.notes_layout = self._activity_panel(
            "Ostatnie adnotacje", "Notatki zapisane przy dowodach"
        )
        self.recent_panel, self.recent_layout = self._activity_panel(
            "Ostatnio otwarte", "Akta, do których wracałeś"
        )
        archive_panel, archive_layout = self._activity_panel("Archiwum", "Stan spraw na tym komputerze")
        self.archive_summary = QLabel("Łączę z archiwum…")
        self.archive_summary.setObjectName("archiveLedger")
        archive_layout.addWidget(self.archive_summary)
        archive_layout.addStretch(1)
        desk_layout.addWidget(self.notes_panel, 4)
        desk_layout.addWidget(self.recent_panel, 4)
        desk_layout.addWidget(archive_panel, 3)
        outer.addWidget(desk, 3)
        self.reload()

    def set_reduced_motion(self, enabled: bool) -> None:
        self.hero.set_reduced_motion(enabled)

    @staticmethod
    def _activity_panel(title: str, caption: str) -> tuple[QFrame, QVBoxLayout]:
        panel = QFrame()
        panel.setObjectName("activityColumn")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(2)
        title_label = QLabel(title)
        title_label.setObjectName("sectionLabel")
        layout.addWidget(title_label)
        caption_label = QLabel(caption)
        caption_label.setObjectName("panelCaption")
        layout.addWidget(caption_label)
        layout.addSpacing(10)
        body = QVBoxLayout()
        body.setSpacing(0)
        layout.addLayout(body)
        layout.addStretch(1)
        return panel, body

    def reload(self) -> None:
        if self._busy:
            # Re-read once the running load ends, e.g. after another player logs in.
            self._reload_pending = True
            return
        self._busy = True
        now = datetime.now()
        player = current_player()
        self.title.setText(greeting(now, player.nickname if player else None))
        self.date_line.setText(office_date(now))
        if not self._has_loaded_state:
            self.hero_label.setText("Odczyt akt")
            self.active_text.setText("Otwieram lokalne archiwum…")
        try:
            stored_ids = json.loads(QSettings().value(recent_cases_key(), "[]"))
            recent_ids = [UUID(value) for value in stored_ids if isinstance(value, str)]
        except (TypeError, ValueError):
            recent_ids = []
        self.async_runner.submit(
            lambda: (
                get_dashboard_summary(),
                list_cases(),
                get_recent_dashboard_notes(),
                get_recent_cases(case_ids=recent_ids),
            ),
            self._show_state,
            self._show_error,
        )

    def _show_state(
        self,
        result: tuple[
            DashboardSummary,
            list[CaseSummary],
            list[DashboardNoteSummary],
            list[CaseSummary],
        ],
    ) -> None:
        self._busy = False
        self._has_loaded_state = True
        if self._reload_pending:
            self._reload_pending = False
            self.reload()
            return
        summary, cases, notes, recent_cases = result
        self.archive_summary.setText(
            f"W toku: {summary.active_cases}\n"
            f"Do podjęcia: {summary.available_cases}\n"
            f"Zamknięte: {summary.solved_cases}\n"
            f"Wszystkie akta: {summary.total_cases}"
        )
        self._render_activity(notes, recent_cases)
        self._featured_case = next((case for case in cases if case.status == "active"), None)
        if self._featured_case is not None:
            case = self._featured_case
            self.hero_label.setText(f"Na biurku leży sprawa {case.case_code}")
            self.active_text.setText(case.title)
            self.active_detail.setText(case.synopsis)
            duration = f", około {case.estimated_minutes} minut" if case.estimated_minutes else ""
            self.hero_meta.setText(f"Trudność {case.difficulty} z 5{duration}.")
            self.open_button.setText("Kontynuuj śledztwo")
            self.open_button.setEnabled(True)
        else:
            self._featured_case = next(
                (case for case in cases if case.status == "available"), None
            )
            if self._featured_case is not None:
                case = self._featured_case
                self.hero_label.setText("Pierwsze śledztwo")
                self.active_text.setText("Wybierz sprawę i otwórz akta.")
                self.active_detail.setText(
                    "W archiwum czeka materiał do zbadania. Rozmowy, notatki i ustalenia "
                    "będą zapisywane lokalnie."
                )
                self.hero_meta.setText(
                    f"Najnowsze akta: {case.case_code}, trudność {case.difficulty} z 5."
                )
                self.open_button.setText("Otwórz pierwsze akta")
                self.open_button.setEnabled(True)
            else:
                self.hero_label.setText("Archiwum detektywa")
                self.active_text.setText("Nie ma otwartego śledztwa.")
                self.active_detail.setText(
                    "Przejrzyj kartotekę, aby wybrać sprawę. Twoje postępy pozostają na tym komputerze."
                    if cases
                    else "Archiwum jest gotowe na pierwsze akta. Sprawy pojawią się tutaj po ich dodaniu."
                )
                self.hero_meta.setText(f"Zamknięte sprawy: {summary.solved_cases}.")
                self.open_button.setText("Przeglądaj kartotekę")
                self.open_button.setEnabled(True)

    def _render_activity(
        self,
        notes: list[DashboardNoteSummary],
        cases: list[CaseSummary],
    ) -> None:
        self._clear_layout(self.notes_layout)
        self._clear_layout(self.recent_layout)
        if not notes:
            empty = QLabel(
                "Twoje adnotacje pojawią się tutaj po dodaniu notatki do dowodu."
            )
            empty.setObjectName("emptyActivity")
            empty.setWordWrap(True)
            self.notes_layout.addWidget(empty)
        for note in notes[:2]:
            row = QFrame()
            row.setObjectName("activityEntry")
            row_layout = QVBoxLayout(row)
            row_layout.setContentsMargins(0, 11, 0, 11)
            row_layout.setSpacing(3)
            title = QLabel(f"{note.evidence_name}  ({note.evidence_code})")
            title.setObjectName("activityTitle")
            excerpt = QLabel(
                note.note.replace(chr(10), " ")[:140]
            )
            excerpt.setObjectName("activityExcerpt")
            excerpt.setWordWrap(True)
            row_layout.addWidget(title)
            row_layout.addWidget(excerpt)
            self.notes_layout.addWidget(row)

        if not cases:
            empty = QLabel(
                "Otwórz sprawę z kartoteki. Ostatnio odwiedzone akta znajdziesz tutaj."
            )
            empty.setObjectName("emptyActivity")
            empty.setWordWrap(True)
            self.recent_layout.addWidget(empty)
        status_labels = {
            "active": "w toku",
            "available": "do podjęcia",
            "solved": "zamknięta",
            "archived": "w archiwum",
        }
        for case in cases[:3]:
            row = QPushButton(
                f"{case.title}      {case.case_code}, "
                f"{status_labels.get(case.status, case.status)}"
            )
            row.setObjectName("dashboardCaseRow")
            row.setCursor(Qt.CursorShape.PointingHandCursor)
            row.setMinimumHeight(44)
            row.clicked.connect(lambda _checked=False, case_id=case.id: self.open_case.emit(case_id))
            self.recent_layout.addWidget(row)

    @staticmethod
    def _clear_layout(layout: QVBoxLayout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def _open_featured(self) -> None:
        if self._featured_case is None:
            self.open_cases.emit()
        else:
            self.open_case.emit(self._featured_case.id)

    def _show_error(self, error_type: str) -> None:
        self._busy = False
        self._has_loaded_state = True
        if self._reload_pending:
            self._reload_pending = False
            self.reload()
            return
        self.archive_summary.setText("Archiwum niedostępne")
        self.hero_label.setText("Nie można otworzyć akt")
        self.active_text.setText("Lokalne archiwum jest niedostępne.")
        self.active_detail.setText(
            f"{error_type}. Sprawdź, czy PostgreSQL działa, i spróbuj ponownie."
        )
        self.hero_meta.setText("Brak połączenia z lokalną bazą danych.")
        self.open_button.setText("Otwórz kartotekę spraw")
        self.open_button.setEnabled(False)
        self._render_activity([], [])
