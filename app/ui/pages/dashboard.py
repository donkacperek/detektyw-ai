from __future__ import annotations

import json
from uuid import UUID

from PySide6.QtCore import QSettings, Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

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
        self._has_loaded_state = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(34, 24, 34, 24)
        outer.setSpacing(16)

        masthead = QHBoxLayout()
        masthead.setSpacing(20)
        intro = QVBoxLayout()
        intro.setSpacing(2)
        eyebrow = QLabel("BIURKO DETEKTYWA  /  RAPORT DNIA")
        eyebrow.setObjectName("eyebrow")
        intro.addWidget(eyebrow)
        self.title = QLabel("Dobry wieczór, detektywie.")
        self.title.setObjectName("displayTitle")
        intro.addWidget(self.title)
        subtitle = QLabel("Każdy szczegół ma znaczenie. Wybierz, od czego dziś zaczniesz.")
        subtitle.setObjectName("muted")
        intro.addWidget(subtitle)
        masthead.addLayout(intro, 1)
        self.archive_summary = QLabel("ŁĄCZĘ Z ARCHIWUM…")
        self.archive_summary.setObjectName("deskSummary")
        self.archive_summary.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        masthead.addWidget(self.archive_summary)
        outer.addLayout(masthead)

        hero = QFrame()
        hero.setObjectName("deskHero")
        hero.setMinimumHeight(278)
        hero.setMaximumHeight(310)
        hero_layout = QHBoxLayout(hero)
        hero_layout.setContentsMargins(0, 0, 0, 0)
        hero_layout.setSpacing(0)

        copy_frame = QFrame()
        copy_frame.setObjectName("deskHeroCopy")
        copy = QVBoxLayout(copy_frame)
        copy.setContentsMargins(27, 24, 24, 23)
        copy.setSpacing(9)
        self.hero_label = QLabel("AKTA WYMAGAJĄCE UWAGI")
        self.hero_label.setObjectName("heroEyebrow")
        copy.addWidget(self.hero_label)
        self.active_text = QLabel("Otwieram lokalne archiwum…")
        self.active_text.setObjectName("heroTitle")
        self.active_text.setWordWrap(True)
        self.active_text.setMinimumWidth(310)
        copy.addWidget(self.active_text)
        self.active_detail = QLabel("Sprawdzam zapisane śledztwa na tym komputerze.")
        self.active_detail.setObjectName("heroBody")
        self.active_detail.setWordWrap(True)
        self.active_detail.setMaximumWidth(590)
        copy.addWidget(self.active_detail)
        self.hero_meta = QLabel("AKTA LOKALNE  ·  POSTĘP ZAPISYWANY AUTOMATYCZNIE")
        self.hero_meta.setObjectName("heroMeta")
        copy.addWidget(self.hero_meta)
        actions = QHBoxLayout()
        actions.setSpacing(9)
        self.open_button = QPushButton("WRÓĆ DO ŚLEDZTWA   →")
        self.open_button.setObjectName("primaryButton")
        self.open_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_button.clicked.connect(self._open_featured)
        actions.addWidget(self.open_button)
        archive_button = QPushButton("KARTOTEKA SPRAW")
        archive_button.setObjectName("secondaryButton")
        archive_button.setCursor(Qt.CursorShape.PointingHandCursor)
        archive_button.clicked.connect(self.open_cases.emit)
        actions.addWidget(archive_button)
        actions.addStretch(1)
        copy.addLayout(actions)
        copy.addStretch(1)
        hero_layout.addWidget(copy_frame, 6)

        art_frame = QFrame()
        art_frame.setObjectName("deskHeroArt")
        self.art = CaseArtwork(art_frame, image_name="noir-typewriter.jpg")
        self.art.setMinimumWidth(280)
        art_layout = QVBoxLayout(art_frame)
        art_layout.setContentsMargins(0, 0, 0, 0)
        art_layout.addWidget(self.art)
        hero_layout.addWidget(art_frame, 5)
        outer.addWidget(hero)

        activity = QHBoxLayout()
        activity.setSpacing(14)
        self.notes_panel, self.notes_layout = self._activity_panel(
            "OSTATNIE ADNOTACJE", "ZAPISANE PRZY DOWODACH"
        )
        self.recent_panel, self.recent_layout = self._activity_panel(
            "OSTATNIO OTWARTE", "TWOJE AKTA"
        )
        activity.addWidget(self.notes_panel, 1)
        activity.addWidget(self.recent_panel, 1)
        outer.addLayout(activity)
        outer.addStretch(1)
        self.reload()

    @staticmethod
    def _activity_panel(title: str, caption: str) -> tuple[QFrame, QVBoxLayout]:
        panel = QFrame()
        panel.setObjectName("activityPanel")
        panel.setMinimumHeight(168)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(18, 15, 18, 15)
        layout.setSpacing(9)
        heading = QHBoxLayout()
        title_label = QLabel(title)
        title_label.setObjectName("sectionLabel")
        heading.addWidget(title_label)
        heading.addStretch(1)
        caption_label = QLabel(caption)
        caption_label.setObjectName("panelCaption")
        heading.addWidget(caption_label)
        layout.addLayout(heading)
        rule = QFrame()
        rule.setObjectName("hairline")
        rule.setFixedHeight(1)
        layout.addWidget(rule)
        body = QVBoxLayout()
        body.setSpacing(6)
        layout.addLayout(body, 1)
        return panel, body

    def reload(self) -> None:
        if self._busy:
            return
        self._busy = True
        if not self._has_loaded_state:
            self.hero_label.setText("ODCZYT AKT")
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
        self._has_loaded_state = True
        summary, cases, notes, recent_cases = result
        self.archive_summary.setText(
            f"{summary.total_cases:02d} AKT  ·  {summary.active_cases:02d} W TOKU  ·  "
            f"{summary.available_cases:02d} DO PODJĘCIA"
        )
        self._render_activity(notes, recent_cases)
        self._featured_case = next((case for case in cases if case.status == "active"), None)
        if self._featured_case is not None:
            case = self._featured_case
            self.hero_label.setText("AKTYWNE ŚLEDZTWO  /  OSTATNIO PROWADZONE")
            self.active_text.setText(case.title)
            self.active_detail.setText(case.synopsis)
            duration = f"  ·  {case.estimated_minutes} MIN" if case.estimated_minutes else ""
            self.hero_meta.setText(
                f"AKTA  /  {case.case_code}  ·  POZIOM {case.difficulty}/5{duration}"
            )
            self.open_button.setText("KONTYNUUJ ŚLEDZTWO   →")
            self.open_button.setEnabled(True)
        else:
            self._featured_case = next(
                (case for case in cases if case.status == "available"), None
            )
            if self._featured_case is not None:
                case = self._featured_case
                self.hero_label.setText("PIERWSZE ŚLEDZTWO")
                self.active_text.setText("Wybierz sprawę i otwórz akta.")
                self.active_detail.setText(
                    "W archiwum czeka materiał do zbadania. Rozmowy, notatki i ustalenia "
                    "będą zapisywane lokalnie."
                )
                self.hero_meta.setText(
                    f"NAJNOWSZE AKTA  /  {case.case_code}  ·  "
                    f"POZIOM {case.difficulty}/5"
                )
                self.open_button.setText("OTWÓRZ PIERWSZE AKTA   →")
                self.open_button.setEnabled(True)
            else:
                self.hero_label.setText("ARCHIWUM DETEKTYWA")
                self.active_text.setText("Nie ma otwartego śledztwa.")
                self.active_detail.setText(
                    "Przejrzyj kartotekę, aby wybrać sprawę. Twoje postępy pozostają na tym komputerze."
                    if cases
                    else "Archiwum jest gotowe na pierwsze akta. Sprawy pojawią się tutaj po ich dodaniu."
                )
                self.hero_meta.setText(
                    f"{summary.solved_cases:02d} SPRAW ZAMKNIĘTYCH  ·  "
                    "LOKALNE ARCHIWUM ŚLEDCZE"
                )
                self.open_button.setText("PRZEGLĄDAJ KARTOTEKĘ   →")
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
            row_layout.setContentsMargins(10, 7, 10, 7)
            row_layout.setSpacing(2)
            title = QLabel(f"{note.evidence_code}  /  {note.evidence_name}")
            title.setObjectName("activityTitle")
            excerpt = QLabel(
                f"{note.case_code}  ·  {note.note.replace(chr(10), ' ')[:112]}"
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
            "active": "W TOKU",
            "available": "DO PODJĘCIA",
            "solved": "ZAMKNIĘTA",
            "archived": "W ARCHIWUM",
        }
        for case in cases[:3]:
            row = QPushButton(
                f"{case.case_code}     {case.title}     ·     "
                f"{status_labels.get(case.status, case.status.upper())}"
            )
            row.setObjectName("dashboardCaseRow")
            row.setCursor(Qt.CursorShape.PointingHandCursor)
            row.setMinimumHeight(36)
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
        self.archive_summary.setText("ARCHIWUM NIEDOSTĘPNE")
        self.hero_label.setText("NIE MOŻNA OTWORZYĆ AKT")
        self.active_text.setText("Lokalne archiwum jest niedostępne.")
        self.active_detail.setText(
            f"{error_type}. Sprawdź, czy PostgreSQL działa, i spróbuj ponownie."
        )
        self.hero_meta.setText("POŁĄCZENIE Z LOKALNĄ BAZĄ DANYCH")
        self.open_button.setText("OTWÓRZ KARTOTEKĘ SPRAW")
        self.open_button.setEnabled(False)
        self._render_activity([], [])
