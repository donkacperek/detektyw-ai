from __future__ import annotations

import json
from uuid import UUID

from PySide6.QtCore import QSettings, Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.services.cases.queries import (
    CaseSummary,
    DashboardNoteSummary,
    DashboardSummary,
    get_dashboard_summary,
    get_recent_cases,
    get_recent_dashboard_notes,
    list_cases,
)
from app.ui.components.case_artwork import CaseArtwork
from app.ui.worker import AsyncRunner


class DashboardPage(QWidget):
    open_cases = Signal()
    open_case = Signal(object)

    def __init__(self, async_runner: AsyncRunner, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.async_runner = async_runner
        self._featured_case: CaseSummary | None = None
        self._busy = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(38, 25, 38, 28)
        outer.setSpacing(15)

        eyebrow = QLabel("WYDZIAŁ SPRAW NIEWYJAŚNIONYCH   /   BIURKO DETEKTYWA")
        eyebrow.setObjectName("eyebrow")
        outer.addWidget(eyebrow)

        masthead = QHBoxLayout()
        masthead.setSpacing(14)
        intro = QVBoxLayout()
        intro.setSpacing(2)
        self.title = QLabel("Dobry wieczór, detektywie.")
        self.title.setObjectName("displayTitle")
        intro.addWidget(self.title)
        subtitle = QLabel("Sprawdź akta. Oddziel fakty od tego, co ktoś chce ukryć.")
        subtitle.setObjectName("muted")
        intro.addWidget(subtitle)
        masthead.addLayout(intro, 1)
        outer.addLayout(masthead)

        hero = QFrame()
        hero.setObjectName("heroPanel")
        hero.setMinimumHeight(282)
        hero.setMaximumHeight(322)
        hero_layout = QHBoxLayout(hero)
        hero_layout.setContentsMargins(0, 0, 0, 0)
        hero_layout.setSpacing(0)

        copy_frame = QFrame()
        copy_frame.setObjectName("heroCopy")
        copy = QVBoxLayout(copy_frame)
        copy.setContentsMargins(26, 23, 22, 23)
        copy.setSpacing(10)
        label = QLabel("AKTA WYMAGAJĄCE UWAGI")
        label.setObjectName("heroEyebrow")
        copy.addWidget(label)
        self.active_text = QLabel("Otwieram lokalne archiwum…")
        self.active_text.setObjectName("heroTitle")
        self.active_text.setWordWrap(True)
        copy.addWidget(self.active_text)
        self.active_detail = QLabel("Sprawdzam zapisane śledztwa na tym komputerze.")
        self.active_detail.setObjectName("heroBody")
        self.active_detail.setWordWrap(True)
        self.active_detail.setMaximumWidth(520)
        copy.addWidget(self.active_detail)
        self.hero_meta = QLabel("AKTA LOKALNE   ·   POSTĘP ZAPISYWANY AUTOMATYCZNIE")
        self.hero_meta.setObjectName("heroMeta")
        copy.addWidget(self.hero_meta)
        actions = QHBoxLayout()
        actions.setSpacing(10)
        self.open_button = QPushButton("WRÓĆ DO ŚLEDZTWA  →")
        self.open_button.setObjectName("primaryButton")
        self.open_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_button.clicked.connect(self._open_featured)
        actions.addWidget(self.open_button, 0)
        archive_button = QPushButton("PRZEJRZYJ ARCHIWUM")
        archive_button.setObjectName("secondaryButton")
        archive_button.setCursor(Qt.CursorShape.PointingHandCursor)
        archive_button.clicked.connect(self.open_cases.emit)
        actions.addWidget(archive_button, 0)
        actions.addStretch(1)
        copy.addLayout(actions)
        copy.addStretch(1)
        hero_layout.addWidget(copy_frame, 3)

        art_frame = QFrame()
        art_frame.setObjectName("heroArtFrame")
        self.art = CaseArtwork(art_frame, image_name="noir-typewriter.jpg")
        self.art.setMinimumWidth(275)
        art_layout = QVBoxLayout(art_frame)
        art_layout.setContentsMargins(0, 0, 0, 0)
        art_layout.addWidget(self.art)
        hero_layout.addWidget(art_frame, 2)
        outer.addWidget(hero)

        stats = QHBoxLayout()
        stats.setSpacing(11)
        self.total_card, self.total_value = self._stat_card("AKTA W ARCHIWUM", "Łączna liczba spraw")
        self.active_card, self.active_value = self._stat_card("W TOKU", "Aktywne śledztwa")
        self.available_card, self.available_value = self._stat_card("DO PODJĘCIA", "Sprawy gotowe do otwarcia")
        self.solved_card, self.solved_value = self._stat_card("ZAMKNIĘTE", "Rozwiązane śledztwa")
        for card in (self.total_card, self.active_card, self.available_card, self.solved_card):
            stats.addWidget(card)
        outer.addLayout(stats)

        activity = QHBoxLayout()
        activity.setSpacing(13)
        self.notes_panel, self.notes_layout = self._activity_panel("OSTATNIE ADNOTACJE")
        self.recent_panel, self.recent_layout = self._activity_panel("OSTATNIO OTWIERANE AKTA")
        activity.addWidget(self.notes_panel, 1)
        activity.addWidget(self.recent_panel, 1)
        outer.addLayout(activity)
        outer.addStretch(1)
        self.reload()

    @staticmethod
    def _activity_panel(title: str) -> tuple[QFrame, QVBoxLayout]:
        panel = QFrame()
        panel.setObjectName("panel")
        panel.setMinimumHeight(124)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(16, 11, 16, 12)
        layout.setSpacing(8)
        heading = QLabel(title)
        heading.setObjectName("eyebrow")
        layout.addWidget(heading)
        rule = QFrame()
        rule.setObjectName("hairline")
        rule.setFixedHeight(1)
        layout.addWidget(rule)
        body = QVBoxLayout()
        body.setSpacing(4)
        layout.addLayout(body, 1)
        return panel, body

    @staticmethod
    def _stat_card(kicker: str, caption: str) -> tuple[QFrame, QLabel]:
        card = QFrame()
        card.setObjectName("metricCard")
        card.setMinimumHeight(87)
        inner = QHBoxLayout(card)
        inner.setContentsMargins(17, 12, 17, 12)
        inner.setSpacing(14)
        value = QLabel("—")
        value.setObjectName("statValue")
        value.setMinimumWidth(38)
        copy = QVBoxLayout()
        copy.setSpacing(3)
        heading = QLabel(kicker)
        heading.setObjectName("sectionLabel")
        text = QLabel(caption)
        text.setObjectName("muted")
        text.setWordWrap(True)
        copy.addWidget(heading)
        copy.addWidget(text)
        inner.addWidget(value, 0, Qt.AlignmentFlag.AlignVCenter)
        inner.addLayout(copy, 1)
        return card, value

    def reload(self) -> None:
        if self._busy:
            return
        self._busy = True
        self.active_text.setText("Otwieram lokalne archiwum…")
        try:
            stored_ids = json.loads(QSettings().value("activity/recent-case-ids", "[]"))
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
        summary, cases, notes, recent_cases = result
        self.total_value.setText(str(summary.total_cases))
        self.active_value.setText(str(summary.active_cases))
        self.available_value.setText(str(summary.available_cases))
        self.solved_value.setText(str(summary.solved_cases))
        self._render_activity(notes, recent_cases)
        self._featured_case = next((case for case in cases if case.status == "active"), None)
        if self._featured_case:
            case = self._featured_case
            self.active_text.setText(case.title)
            self.active_detail.setText(case.synopsis)
            duration = f"  ·  {case.estimated_minutes} MIN" if case.estimated_minutes else ""
            self.hero_meta.setText(f"AKTA  /  {case.case_code}   ·   TRUDNOŚĆ {case.difficulty}/5{duration}")
            self.open_button.setText("KONTYNUUJ ŚLEDZTWO  →")
            self.open_button.setEnabled(True)
        else:
            self._featured_case = cases[0] if cases else None
            self.active_text.setText("Noc jeszcze nie zaczęła się układać.")
            self.active_detail.setText(
                "Wybierz pierwsze akta z archiwum. Rozmowy i zebrane fakty pozostaną zapisane lokalnie."
                if cases else "Archiwum jest puste. Nie ma jeszcze spraw do otwarcia."
            )
            self.hero_meta.setText("ARCHIWUM LOKALNE   ·   GOTOWE DO PRACY OFFLINE")
            self.open_button.setText("OTWÓRZ PIERWSZE AKTA  →")
            self.open_button.setEnabled(bool(self._featured_case))

    def _render_activity(
        self,
        notes: list[DashboardNoteSummary],
        cases: list[CaseSummary],
    ) -> None:
        self._clear_layout(self.notes_layout)
        self._clear_layout(self.recent_layout)
        if not notes:
            empty = QLabel("Brak własnych adnotacji. Dodaj pierwszą w archiwum dowodów.")
            empty.setObjectName("muted")
            empty.setWordWrap(True)
            self.notes_layout.addWidget(empty)
        for note in notes[:2]:
            title = QLabel(f"{note.evidence_code}  /  {note.evidence_name}")
            title.setObjectName("sectionLabel")
            self.notes_layout.addWidget(title)
            excerpt = QLabel(f"{note.case_code}  ·  {note.note.replace(chr(10), ' ')[:100]}")
            excerpt.setObjectName("muted")
            excerpt.setWordWrap(True)
            self.notes_layout.addWidget(excerpt)

        if not cases:
            empty = QLabel("Archiwum jest puste. Dodane akta pojawią się tutaj.")
            empty.setObjectName("muted")
            self.recent_layout.addWidget(empty)
        status_labels = {
            "active": "W TOKU",
            "available": "DO PODJĘCIA",
            "solved": "ZAMKNIĘTA",
            "archived": "W ARCHIWUM",
        }
        for case in cases[:2]:
            row = QPushButton(
                f"{case.title}\n{case.case_code}  ·  {status_labels.get(case.status, case.status.upper())}"
            )
            row.setObjectName("dashboardCaseRow")
            row.setCursor(Qt.CursorShape.PointingHandCursor)
            row.setMinimumHeight(34)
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
        self.active_text.setText("Archiwum jest chwilowo niedostępne.")
        self.active_detail.setText(f"{error_type}. Sprawdź, czy lokalny PostgreSQL jest uruchomiony.")
        self.open_button.setEnabled(False)
        self._render_activity([], [])
