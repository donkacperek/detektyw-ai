from __future__ import annotations

from uuid import UUID

from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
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
from app.ui.components.case_artwork import CaseArtwork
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

    def __init__(self, async_runner: AsyncRunner, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.async_runner = async_runner
        self.case_id: UUID | None = None
        self._busy = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(32, 18, 32, 20)
        outer.setSpacing(11)
        header = QHBoxLayout()
        self.back_button = QPushButton("←  Wróć do kartoteki")
        self.back_button.setObjectName("quietButton")
        self.back_button.clicked.connect(self.back_requested.emit)
        header.addWidget(self.back_button)
        header.addStretch(1)
        self.case_code = QLabel("AKTA / —")
        self.case_code.setObjectName("monoMeta")
        header.addWidget(self.case_code)
        outer.addLayout(header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.content_scroll = scroll
        host = QWidget()
        self.content = QVBoxLayout(host)
        self.content.setContentsMargins(0, 0, 12, 6)
        self.content.setSpacing(14)
        scroll.setWidget(host)
        outer.addWidget(scroll, 1)

        footer = QHBoxLayout()
        footer.addStretch(1)
        self.timeline_button = QPushButton("CHRONOLOGIA")
        self.timeline_button.setObjectName("secondaryButton")
        self.timeline_button.setEnabled(False)
        self.timeline_button.clicked.connect(self._open_timeline)
        footer.addWidget(self.timeline_button)
        self.journal_button = QPushButton("DZIENNIK")
        self.journal_button.setObjectName("secondaryButton")
        self.journal_button.setEnabled(False)
        self.journal_button.clicked.connect(self._open_journal)
        footer.addWidget(self.journal_button)
        self.evidence_button = QPushButton("ARCHIWUM DOWODÓW")
        self.evidence_button.setObjectName("secondaryButton")
        self.evidence_button.setEnabled(False)
        self.evidence_button.clicked.connect(self._open_evidence)
        footer.addWidget(self.evidence_button)
        self.deduction_button = QPushButton("TABLICA DEDUKCJI  ↗")
        self.deduction_button.setObjectName("secondaryButton")
        self.deduction_button.setEnabled(False)
        self.deduction_button.clicked.connect(self._open_deduction)
        footer.addWidget(self.deduction_button)
        self.start_button = QPushButton("Rozpocznij śledztwo")
        self.start_button.setObjectName("primaryButton")
        self.start_button.setMinimumWidth(220)
        self.start_button.clicked.connect(self._start)
        footer.addWidget(self.start_button)
        outer.addLayout(footer)
        self.heading = QLabel("Akta sprawy")
        self.status = QLabel("Wczytuję lokalne akta…")

    def show_case(self, case_id: UUID) -> None:
        self.case_id = case_id
        self._clear_content()
        self.case_code.setText("ODCZYT AKT…")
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
        self.heading.setText(case.title)
        self.case_code.setText(f"AKTA  /  {case.case_code}")
        duration = f"{case.estimated_minutes} MIN" if case.estimated_minutes else "CZAS NIEZNANY"
        hero = QFrame()
        hero.setObjectName("caseDossierHero")
        hero.setMinimumHeight(236)
        hero.setMaximumHeight(280)
        hero_layout = QHBoxLayout(hero)
        hero_layout.setContentsMargins(0, 0, 0, 0)
        hero_layout.setSpacing(0)
        copy = QVBoxLayout()
        copy.setContentsMargins(25, 20, 22, 19)
        copy.setSpacing(8)
        eyebrow = QLabel(f"AKTA ŚLEDCZE  /  {case.case_code}")
        eyebrow.setObjectName("heroEyebrow")
        copy.addWidget(eyebrow)
        status_text = {
            "available": "DO PODJĘCIA",
            "active": "W TOKU",
            "solved": "ZAMKNIĘTA",
            "archived": "W ARCHIWUM",
        }.get(case.status, case.status.upper())
        status = QLabel(status_text)
        status.setObjectName("dossierStatus")
        status.setProperty("caseStatus", case.status)
        copy.addWidget(status, 0, Qt.AlignmentFlag.AlignLeft)
        title = QLabel(case.title)
        title.setObjectName("heroTitle")
        title.setWordWrap(True)
        copy.addWidget(title)
        synopsis = QLabel(case.synopsis)
        synopsis.setObjectName("heroBody")
        synopsis.setWordWrap(True)
        copy.addWidget(synopsis, 1)
        hero_layout.addLayout(copy, 6)
        art_frame = QFrame()
        art_frame.setObjectName("heroArtFrame")
        art_frame.setMinimumWidth(250)
        art = CaseArtwork(art_frame, image_name="radio-studio.jpg", tint_alpha=150)
        art_layout = QVBoxLayout(art_frame)
        art_layout.setContentsMargins(0, 0, 0, 0)
        art_layout.addWidget(art)
        hero_layout.addWidget(art_frame, 5)
        self.content.addWidget(hero)

        facts = QFrame()
        facts.setObjectName("caseFacts")
        facts_layout = QHBoxLayout(facts)
        facts_layout.setContentsMargins(16, 11, 16, 11)
        facts_layout.setSpacing(0)
        first_location = details.locations[0].name if details.locations else "Nieustalone"
        self._add_fact(facts_layout, "LOKACJA W AKTACH", first_location)
        self._add_fact(facts_layout, "TRUDNOŚĆ", f"{case.difficulty} / 5")
        self._add_fact(facts_layout, "SZACOWANY CZAS", duration)
        self._add_fact(facts_layout, "DOWODY", f"{len(details.evidence):02d}")
        self._add_fact(facts_layout, "POSTACIE", f"{len(details.characters):02d}", last=True)
        self.content.addWidget(facts)

        self.content.addWidget(
            self._people_section(details.characters, case.id, details.session_is_active)
        )
        self.content.addWidget(self._location_section(details))
        self.content.addWidget(self._evidence_section(details))
        self.start_button.setEnabled(case.status not in {"solved", "archived"})
        self.evidence_button.setEnabled(True)
        self.deduction_button.setEnabled(True)
        self.timeline_button.setEnabled(True)
        self.journal_button.setEnabled(True)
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
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)
        header = QHBoxLayout()
        header.addWidget(self._section_heading("OSOBY W SPRAWIE"))
        header.addStretch(1)
        header.addWidget(self._meta(f"{len(people):02d} POSTACI"))
        layout.addLayout(header)
        if not people:
            empty = QLabel("Brak zapisanych postaci.")
            empty.setObjectName("muted")
            layout.addWidget(empty)
        for person in people:
            card = QFrame()
            card.setObjectName("detailCard")
            row = QHBoxLayout(card)
            row.setContentsMargins(13, 10, 12, 10)
            info = QVBoxLayout()
            info.setSpacing(3)
            role = QLabel(f"{person.kind.upper()}  ·  {person.occupation}")
            role.setObjectName("eyebrow")
            name = QLabel(person.name)
            name.setObjectName("caseTitle")
            bio = QLabel(person.biography)
            bio.setObjectName("muted")
            bio.setWordWrap(True)
            info.addWidget(role)
            info.addWidget(name)
            info.addWidget(bio)
            row.addLayout(info, 1)
            button = QPushButton("Przesłuchaj  →")
            button.setObjectName("secondaryButton")
            button.setEnabled(interrogations_enabled)
            if not interrogations_enabled:
                button.setToolTip("Najpierw rozpocznij lub wznów śledztwo.")
            button.clicked.connect(
                lambda _checked=False, character_id=person.id, kind=person.character_type: self.interrogate_requested.emit(
                    case_id, character_id, kind
                )
            )
            row.addWidget(button, 0, Qt.AlignmentFlag.AlignVCenter)
            layout.addWidget(card)
        return panel

    def _location_section(self, details: CaseDetails) -> QFrame:
        body = "\n\n".join(f"{item.name}\n{item.description}" for item in details.locations)
        return self._text_section("LOKACJE", len(details.locations), body or "Brak zapisanych lokacji.")

    def _evidence_section(self, details: CaseDetails) -> QFrame:
        rows = []
        for item in details.evidence:
            rows.append(f"{item.code}   ·   {item.name}   ·   {item.location_name}\n{item.description}")
        return self._text_section("ZABEZPIECZONE DOWODY", len(rows), "\n\n".join(rows) or "Nie odkryto jeszcze dowodów.")

    def _text_section(self, title: str, count: int, body: str) -> QFrame:
        panel = self._section_frame()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(9)
        header = QHBoxLayout()
        header.addWidget(self._section_heading(title))
        header.addStretch(1)
        header.addWidget(self._meta(f"{count:02d}"))
        content = QLabel(body)
        content.setObjectName("caseBody")
        content.setWordWrap(True)
        content.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        header_container = QWidget()
        header_container.setLayout(header)
        layout.addWidget(header_container)
        layout.addWidget(content)
        return panel

    @staticmethod
    def _add_fact(layout: QHBoxLayout, label_text: str, value_text: str, last: bool = False) -> None:
        cell = QVBoxLayout()
        cell.setSpacing(4)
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
        frame.setObjectName("panel")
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
        self.case_code.setText("AKTA NIEDOSTĘPNE")
        message = QLabel(f"{error_type}. Sprawdź połączenie z lokalnym PostgreSQL.")
        message.setObjectName("statusBad")
        message.setWordWrap(True)
        self.content.addWidget(message)
        self.start_button.setEnabled(False)
        self.evidence_button.setEnabled(False)
        self.deduction_button.setEnabled(False)
        self.timeline_button.setEnabled(False)
        self.journal_button.setEnabled(False)
