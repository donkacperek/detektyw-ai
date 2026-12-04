from __future__ import annotations

from uuid import UUID

from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.services.cases.queries import (
    CaseDetails,
    CharacterSummary,
    get_case_details,
    start_investigation,
)
from app.ui.components.atmosphere import CinematicHero
from app.ui.components.character_portrait import CharacterPortrait
from app.ui.worker import AsyncRunner


class CaseDetailPage(QWidget):
    back_requested = Signal()
    session_started = Signal()
    case_loaded = Signal(object, str, str)
    interrogate_requested = Signal(object, object, str)
    evidence_requested = Signal(object)
    deduction_requested = Signal(object)
    timeline_requested = Signal(object)
    journal_requested = Signal(object)
    report_requested = Signal(object)

    def __init__(self, async_runner: AsyncRunner, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.async_runner = async_runner
        self.case_id: UUID | None = None
        self._busy = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.content_scroll = scroll
        host = QWidget()
        host_layout = QVBoxLayout(host)
        host_layout.setContentsMargins(0, 0, 0, 0)
        host_layout.setSpacing(0)

        self.hero = CinematicHero("radio-studio.jpg", rain=False, focus_x=0.78)
        self.hero.setMinimumHeight(360)
        hero_copy = QVBoxLayout(self.hero)
        hero_copy.setContentsMargins(48, 22, 48, 34)
        hero_copy.setSpacing(0)
        header = QHBoxLayout()
        self.back_button = QPushButton("←  Kartoteka spraw")
        self.back_button.setObjectName("quietButton")
        self.back_button.clicked.connect(self.back_requested.emit)
        header.addWidget(self.back_button)
        header.addStretch(1)
        self.case_code = QLabel("")
        self.case_code.setObjectName("heroMeta")
        header.addWidget(self.case_code)
        hero_copy.addLayout(header)
        hero_copy.addStretch(1)
        self.hero_status = QLabel("")
        self.hero_status.setObjectName("dossierStatus")
        self.hero_status.setVisible(False)
        hero_copy.addWidget(self.hero_status, 0, Qt.AlignmentFlag.AlignLeft)
        hero_copy.addSpacing(12)
        self.hero_title = QLabel("Akta sprawy")
        self.hero_title.setObjectName("caseHeroTitle")
        self.hero_title.setWordWrap(True)
        self.hero_title.setMaximumWidth(760)
        hero_copy.addWidget(self.hero_title)
        hero_copy.addSpacing(12)
        self.hero_synopsis = QLabel("Wczytuję lokalne akta…")
        self.hero_synopsis.setObjectName("heroBody")
        self.hero_synopsis.setWordWrap(True)
        self.hero_synopsis.setMaximumWidth(600)
        hero_copy.addWidget(self.hero_synopsis)
        host_layout.addWidget(self.hero)

        body = QWidget()
        self.content = QVBoxLayout(body)
        self.content.setContentsMargins(48, 26, 48, 30)
        self.content.setSpacing(40)
        host_layout.addWidget(body, 1)
        scroll.setWidget(host)
        outer.addWidget(scroll, 1)

        action_bar = QFrame()
        action_bar.setObjectName("actionBar")
        footer = QHBoxLayout(action_bar)
        footer.setContentsMargins(48, 14, 48, 16)
        footer.setSpacing(8)
        tools = QLabel("Narzędzia śledztwa")
        tools.setObjectName("muted")
        footer.addWidget(tools)
        footer.addSpacing(8)
        self.timeline_button = QPushButton("Chronologia")
        self.timeline_button.setObjectName("secondaryButton")
        self.timeline_button.setEnabled(False)
        self.timeline_button.clicked.connect(self._open_timeline)
        footer.addWidget(self.timeline_button)
        self.journal_button = QPushButton("Dziennik")
        self.journal_button.setObjectName("secondaryButton")
        self.journal_button.setEnabled(False)
        self.journal_button.clicked.connect(self._open_journal)
        footer.addWidget(self.journal_button)
        self.evidence_button = QPushButton("Archiwum dowodów")
        self.evidence_button.setObjectName("secondaryButton")
        self.evidence_button.setEnabled(False)
        self.evidence_button.clicked.connect(self._open_evidence)
        footer.addWidget(self.evidence_button)
        self.deduction_button = QPushButton("Tablica dedukcji")
        self.deduction_button.setObjectName("secondaryButton")
        self.deduction_button.setEnabled(False)
        self.deduction_button.clicked.connect(self._open_deduction)
        footer.addWidget(self.deduction_button)
        footer.addStretch(1)
        self.report_button = QPushButton("Raport końcowy")
        self.report_button.setObjectName("reportButton")
        self.report_button.setToolTip("Wskaż sprawcę, dowody i przesłuchane osoby, aby zamknąć sprawę")
        self.report_button.setEnabled(False)
        self.report_button.clicked.connect(self._open_report)
        footer.addWidget(self.report_button)
        self.start_button = QPushButton("Rozpocznij śledztwo")
        self.start_button.setObjectName("primaryButton")
        self.start_button.setMinimumWidth(220)
        self.start_button.clicked.connect(self._start)
        footer.addWidget(self.start_button)
        outer.addWidget(action_bar)
        self.heading = self.hero_title
        self.status = QLabel("Wczytuję lokalne akta…")

    def show_case(self, case_id: UUID) -> None:
        self.case_id = case_id
        self._clear_content()
        self.case_code.setText("Odczyt akt…")
        self.start_button.setEnabled(False)
        self.evidence_button.setEnabled(False)
        self.deduction_button.setEnabled(False)
        self.timeline_button.setEnabled(False)
        self.journal_button.setEnabled(False)
        self.async_runner.submit(
            lambda: get_case_details(case_id),
            lambda details: self._show_details(case_id, details),
            self._show_error,
        )

    def _show_details(self, requested_id: UUID, details: CaseDetails) -> None:
        if requested_id != self.case_id:
            return
        self._clear_content()
        self.content_scroll.verticalScrollBar().setValue(0)
        case = details.summary
        self.hero_title.setText(case.title)
        self.hero_synopsis.setText(case.synopsis)
        self.case_code.setText(f"Sprawa {case.case_code}")
        duration = f"{case.estimated_minutes} min" if case.estimated_minutes else "Nieznany"
        self.hero_status.setText(
            {
                "available": "Do podjęcia",
                "active": "W toku",
                "solved": "Zamknięta",
                "archived": "W archiwum",
            }.get(case.status, case.status)
        )
        self.hero_status.setProperty("caseStatus", case.status)
        self.hero_status.style().unpolish(self.hero_status)
        self.hero_status.style().polish(self.hero_status)
        self.hero_status.setVisible(True)

        facts = QFrame()
        facts.setObjectName("factStrip")
        facts_layout = QHBoxLayout(facts)
        facts_layout.setContentsMargins(0, 0, 0, 0)
        facts_layout.setSpacing(0)
        first_location = details.locations[0].name if details.locations else "Nieustalone"
        self._add_fact(facts_layout, "Miejsce zdarzenia", first_location)
        self._add_fact(facts_layout, "Trudność", f"{case.difficulty} z 5")
        self._add_fact(facts_layout, "Szacowany czas", duration)
        self._add_fact(facts_layout, "Dowody", str(len(details.evidence)))
        self._add_fact(facts_layout, "Osoby", str(len(details.characters)), last=True)
        self.content.addWidget(facts)

        self.content.addWidget(
            self._people_section(details.characters, case.id, details.session_is_active)
        )
        self.content.addWidget(self._evidence_section(details))
        self.content.addWidget(self._location_section(details))
        self.start_button.setEnabled(case.status not in {"solved", "archived"})
        self.evidence_button.setEnabled(True)
        self.deduction_button.setEnabled(True)
        self.timeline_button.setEnabled(True)
        self.journal_button.setEnabled(True)
        self.report_button.setEnabled(case.status != "archived")
        self.report_button.setText(
            "Raport końcowy (złożony)" if case.status == "solved" else "Raport końcowy"
        )
        self.start_button.setText(
            "Kontynuuj śledztwo"
            if details.active_session_id is not None
            else "Rozpocznij śledztwo"
            if case.status not in {"solved", "archived"}
            else "Sprawa zamknięta"
        )
        self.case_loaded.emit(case.id, case.case_code, case.title)
        QTimer.singleShot(0, lambda: self.content_scroll.verticalScrollBar().setValue(0))

    def _people_section(
        self,
        people: tuple[CharacterSummary, ...],
        case_id: UUID,
        interrogations_enabled: bool,
    ) -> QFrame:
        panel = self._section_frame()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        layout.addLayout(self._section_header(
            "Osoby w sprawie",
            "Każda z nich ma powód, by coś przemilczeć."
            if interrogations_enabled
            else "Rozpocznij śledztwo, aby przesłuchiwać.",
        ))
        if not people:
            empty = QLabel("Brak zapisanych postaci.")
            empty.setObjectName("muted")
            layout.addWidget(empty)
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(16)
        for index, person in enumerate(people):
            card = QFrame()
            card.setObjectName("dossierCard")
            card.setMinimumHeight(206)
            row = QHBoxLayout(card)
            row.setContentsMargins(18, 18, 20, 18)
            row.setSpacing(18)
            portrait = CharacterPortrait(card)
            portrait.set_identity(person.name, person.character_type)
            portrait.setFixedSize(78, 100)
            row.addWidget(portrait, 0, Qt.AlignmentFlag.AlignTop)
            info = QVBoxLayout()
            info.setSpacing(4)
            name = QLabel(person.name)
            name.setObjectName("caseTitle")
            occupation = person.occupation[:1].lower() + person.occupation[1:]
            role = QLabel(f"{person.kind.capitalize()}, {occupation}")
            role.setObjectName("eyebrow")
            role.setWordWrap(True)
            bio = QLabel(person.biography)
            bio.setObjectName("muted")
            bio.setWordWrap(True)
            info.addWidget(name)
            info.addWidget(role)
            info.addSpacing(4)
            info.addWidget(bio)
            info.addStretch(1)
            button = QPushButton("Przesłuchaj")
            button.setObjectName("secondaryButton")
            button.setEnabled(interrogations_enabled)
            if not interrogations_enabled:
                button.setToolTip("Najpierw rozpocznij lub wznów śledztwo.")
            button.clicked.connect(
                lambda _checked=False, character_id=person.id, kind=person.character_type: self.interrogate_requested.emit(
                    case_id, character_id, kind
                )
            )
            info.addSpacing(8)
            info.addWidget(button, 0, Qt.AlignmentFlag.AlignLeft)
            row.addLayout(info, 1)
            grid.addWidget(card, index // 2, index % 2)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        layout.addLayout(grid)
        return panel

    def _location_section(self, details: CaseDetails) -> QFrame:
        rows = [(item.name, "", item.description) for item in details.locations]
        return self._ledger_section("Miejsca", "Gdzie to się wydarzyło.", rows, "Brak zapisanych miejsc.")

    def _evidence_section(self, details: CaseDetails) -> QFrame:
        rows = [(item.name, f"{item.code}, {item.location_name}", item.description) for item in details.evidence]
        return self._ledger_section(
            "Zabezpieczone dowody",
            f"Materiałów w aktach: {len(rows)}. Szczegóły i notatki w archiwum dowodów.",
            rows,
            "Nie odkryto jeszcze dowodów.",
        )

    def _ledger_section(
        self, title: str, caption: str, rows: list[tuple[str, str, str]], empty_text: str
    ) -> QFrame:
        panel = self._section_frame()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.addLayout(self._section_header(title, caption))
        if not rows:
            empty = QLabel(empty_text)
            empty.setObjectName("muted")
            layout.addWidget(empty)
        grid = QGridLayout()
        grid.setHorizontalSpacing(40)
        grid.setVerticalSpacing(0)
        for index, (name, meta, description) in enumerate(rows):
            entry = QFrame()
            entry.setObjectName("ledgerEntry")
            entry_layout = QVBoxLayout(entry)
            entry_layout.setContentsMargins(0, 14, 0, 14)
            entry_layout.setSpacing(3)
            name_label = QLabel(name)
            name_label.setObjectName("ledgerTitle")
            name_label.setWordWrap(True)
            entry_layout.addWidget(name_label)
            if meta:
                meta_label = QLabel(meta)
                meta_label.setObjectName("monoMeta")
                entry_layout.addWidget(meta_label)
            text = QLabel(description)
            text.setObjectName("caseBody")
            text.setWordWrap(True)
            text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            entry_layout.addWidget(text)
            entry_layout.addStretch(1)
            grid.addWidget(entry, index // 2, index % 2)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        layout.addLayout(grid)
        return panel

    def _section_header(self, title: str, caption: str) -> QVBoxLayout:
        header = QVBoxLayout()
        header.setSpacing(2)
        header.addWidget(self._section_heading(title))
        caption_label = QLabel(caption)
        caption_label.setObjectName("panelCaption")
        header.addWidget(caption_label)
        return header

    @staticmethod
    def _add_fact(layout: QHBoxLayout, label_text: str, value_text: str, last: bool = False) -> None:
        cell = QVBoxLayout()
        cell.setContentsMargins(0 if layout.count() == 0 else 20, 0, 20, 0)
        cell.setSpacing(5)
        label = QLabel(label_text)
        label.setObjectName("factLabel")
        value = QLabel(value_text)
        value.setObjectName("factValue")
        value.setWordWrap(True)
        cell.addWidget(label)
        cell.addWidget(value)
        layout.addLayout(cell, 1)
        if not last:
            divider = QFrame()
            divider.setObjectName("factDivider")
            divider.setFixedWidth(1)
            layout.addWidget(divider)

    @staticmethod
    def _section_frame() -> QFrame:
        frame = QFrame()
        frame.setObjectName("plainSection")
        return frame

    @staticmethod
    def _section_heading(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("sectionLabel")
        return label

    @staticmethod
    def _meta(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("monoMeta")
        return label

    def _clear_content(self) -> None:
        while self.content.count():
            item = self.content.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def _start(self) -> None:
        if self.case_id is None or self._busy:
            return
        self._busy = True
        case_id = self.case_id
        self.start_button.setEnabled(False)
        self.start_button.setText("Otwieram akta…")
        self.async_runner.submit(lambda: start_investigation(case_id), self._started, self._start_failed)

    def _open_evidence(self) -> None:
        if self.case_id is not None:
            self.evidence_requested.emit(self.case_id)

    def _open_deduction(self) -> None:
        if self.case_id is not None:
            self.deduction_requested.emit(self.case_id)

    def _open_timeline(self) -> None:
        if self.case_id is not None:
            self.timeline_requested.emit(self.case_id)

    def _open_journal(self) -> None:
        if self.case_id is not None:
            self.journal_requested.emit(self.case_id)

    def _open_report(self) -> None:
        if self.case_id is not None:
            self.report_requested.emit(self.case_id)

    def _started(self, _session_id: UUID) -> None:
        self._busy = False
        self.start_button.setEnabled(True)
        self.start_button.setText("Kontynuuj śledztwo")
        self.session_started.emit()

    def _start_failed(self, error_type: str) -> None:
        self._busy = False
        self.start_button.setEnabled(True)
        self.start_button.setText("Spróbuj ponownie")
        self._show_error(error_type)

    def _show_error(self, error_type: str) -> None:
        self._clear_content()
        self.case_code.setText("Akta niedostępne")
        self.hero_title.setText("Nie można otworzyć akt")
        self.hero_synopsis.setText("Sprawdź, czy lokalna baza danych działa, i spróbuj ponownie.")
        self.hero_status.setVisible(False)
        message = QLabel(f"{error_type}. Sprawdź połączenie z lokalnym PostgreSQL.")
        message.setObjectName("statusBad")
        message.setWordWrap(True)
        self.content.addWidget(message)
        self.start_button.setEnabled(False)
        self.evidence_button.setEnabled(False)
        self.deduction_button.setEnabled(False)
        self.timeline_button.setEnabled(False)
        self.report_button.setEnabled(False)
        self.journal_button.setEnabled(False)
