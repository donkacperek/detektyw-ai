from __future__ import annotations

from dataclasses import replace
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from app.services.evidence.archive import EvidenceArchive, EvidenceArchiveItem, list_case_evidence, save_evidence_notes
from app.ui.worker import AsyncRunner


CATEGORY_LABELS = {
    "document": "Dokument",
    "object": "Przedmiot",
    "recording": "Nagranie",
    "testimony": "Zeznanie",
    "digital_trace": "Ślad cyfrowy",
    "photo": "Fotografia",
    "analysis": "Raport analityczny",
    "other": "Materiał",
}
STATUS_LABELS = {"unexamined": "Nieprzejrzany", "in_progress": "W analizie", "analyzed": "Przeanalizowany"}
CATEGORY_MARKS = {"document": "▤", "object": "◇", "recording": "▷", "testimony": "“ ”", "digital_trace": "▥", "photo": "▧", "analysis": "∴", "other": "＋"}


class EvidencePreviewDialog(QDialog):
    def __init__(self, item: EvidenceArchiveItem, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Podgląd dowodu {item.code}")
        self.setObjectName("evidencePreviewDialog")
        self.setMinimumSize(700, 480)
        self.item = item
        root = QVBoxLayout(self)
        root.setContentsMargins(30, 24, 30, 24)
        header = QHBoxLayout()
        code = QLabel(f"{item.code}  /  {CATEGORY_LABELS.get(item.category, item.category)}")
        code.setObjectName("monoMeta")
        header.addWidget(code)
        header.addStretch(1)
        close_button = QPushButton("ZAMKNIJ  ×")
        close_button.setObjectName("secondaryButton")
        close_button.clicked.connect(self.close)
        header.addWidget(close_button)
        root.addLayout(header)
        self.paper = QFrame()
        self.paper.setObjectName("evidenceSheet")
        paper_layout = QVBoxLayout(self.paper)
        paper_layout.setContentsMargins(36, 34, 36, 34)
        paper_layout.setSpacing(18)
        self.title = QLabel(item.name)
        self.title.setObjectName("evidenceInkTitle")
        self.title.setWordWrap(True)
        paper_layout.addWidget(self.title)
        self.description = QLabel(item.description)
        self.description.setObjectName("evidenceInk")
        self.description.setWordWrap(True)
        self.description.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        paper_layout.addWidget(self.description)
        metadata = QLabel(f"ŹRÓDŁO  /  {item.source}\nMIEJSCE  /  {item.location_name}\nZABEZPIECZONO  /  {item.found_at}")
        metadata.setObjectName("evidenceInkMeta")
        metadata.setWordWrap(True)
        paper_layout.addStretch(1)
        paper_layout.addWidget(metadata)
        root.addWidget(self.paper, 1)
        zoom_row = QHBoxLayout()
        zoom_row.addWidget(QLabel("POWIĘKSZENIE"))
        self.zoom = QSlider(Qt.Orientation.Horizontal)
        self.zoom.setRange(85, 145)
        self.zoom.setValue(100)
        self.zoom.setMaximumWidth(280)
        self.zoom.valueChanged.connect(self._set_zoom)
        zoom_row.addWidget(self.zoom)
        zoom_row.addStretch(1)
        root.addLayout(zoom_row)

    def _set_zoom(self, value: int) -> None:
        font = self.description.font()
        font.setPointSizeF(12 * value / 100)
        self.description.setFont(font)


class EvidenceArchivePage(QWidget):
    back_requested = Signal()
    deduction_requested = Signal(object)

    def __init__(self, async_runner: AsyncRunner, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.async_runner = async_runner
        self.case_id = None
        self._archive: EvidenceArchive | None = None
        self._selected: EvidenceArchiveItem | None = None
        self._busy = False
        self._preview_dialog: EvidencePreviewDialog | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(30, 19, 30, 20)
        root.setSpacing(12)
        header = QHBoxLayout()
        back = QPushButton("←  Wróć do akt sprawy")
        back.setObjectName("quietButton")
        back.clicked.connect(self.back_requested.emit)
        header.addWidget(back)
        header.addStretch(1)
        self.case_meta = QLabel("ARCHIWUM DOWODÓW")
        self.case_meta.setObjectName("monoMeta")
        header.addWidget(self.case_meta)
        root.addLayout(header)

        heading = QHBoxLayout()
        title_block = QVBoxLayout()
        eyebrow = QLabel("MATERIAŁ ZABEZPIECZONY  /  REJESTR I NOTATKI")
        eyebrow.setObjectName("eyebrow")
        title_block.addWidget(eyebrow)
        title = QLabel("Archiwum dowodów")
        title.setObjectName("displayTitle")
        title_block.addWidget(title)
        heading.addLayout(title_block, 1)
        self.deduction_button = QPushButton("OTWÓRZ TABLICĘ DEDUKCJI  →")
        self.deduction_button.setObjectName("secondaryButton")
        self.deduction_button.clicked.connect(self._open_deduction)
        heading.addWidget(self.deduction_button)
        root.addLayout(heading)

        self.count_label = QLabel("ODCZYT AKT…")
        self.count_label.setObjectName("sectionLabel")
        root.addWidget(self.count_label)

        body = QHBoxLayout()
        body.setSpacing(14)
        list_panel = QFrame()
        list_panel.setObjectName("panel")
        list_panel.setFixedWidth(350)
        list_layout = QVBoxLayout(list_panel)
        list_layout.setContentsMargins(12, 13, 12, 12)
        list_layout.setSpacing(8)
        self.category_filter = QComboBox()
        self.category_filter.addItem("Wszystkie materiały", "all")
        for key, label in CATEGORY_LABELS.items():
            self.category_filter.addItem(label, key)
        self.category_filter.currentIndexChanged.connect(self._render_list)
        list_layout.addWidget(self.category_filter)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.list_host = QWidget()
        self.list_layout = QVBoxLayout(self.list_host)
        self.list_layout.setContentsMargins(0, 2, 0, 2)
        self.list_layout.setSpacing(6)
        self.list_layout.addStretch(1)
        scroll.setWidget(self.list_host)
        list_layout.addWidget(scroll, 1)
        body.addWidget(list_panel)

        right = QVBoxLayout()
        right.setSpacing(10)
        self.sheet = QFrame()
        self.sheet.setObjectName("evidenceSheet")
        self.sheet.setMinimumHeight(310)
        sheet_layout = QVBoxLayout(self.sheet)
        sheet_layout.setContentsMargins(24, 20, 24, 20)
        sheet_layout.setSpacing(10)
        top = QHBoxLayout()
        self.mark = QLabel("▤")
        self.mark.setObjectName("evidenceMark")
        top.addWidget(self.mark)
        self.code_label = QLabel("WYBIERZ POZYCJĘ Z REJESTRU")
        self.code_label.setObjectName("evidenceInkMeta")
        top.addWidget(self.code_label, 1)
        self.preview_button = QPushButton("PODGLĄD  ⤢")
        self.preview_button.setObjectName("secondaryButton")
        self.preview_button.clicked.connect(self._show_preview)
        top.addWidget(self.preview_button)
        sheet_layout.addLayout(top)
        self.item_title = QLabel("Akta czekają na wybór dowodu")
        self.item_title.setObjectName("evidenceInkTitle")
        self.item_title.setWordWrap(True)
        sheet_layout.addWidget(self.item_title)
        self.description = QLabel("Wybierz materiał z listy, aby sprawdzić opis, pochodzenie, miejsce oraz powiązane osoby i zdarzenia.")
        self.description.setObjectName("evidenceInk")
        self.description.setWordWrap(True)
        sheet_layout.addWidget(self.description, 1)
        self.context = QLabel("")
        self.context.setObjectName("evidenceInkMeta")
        self.context.setWordWrap(True)
        sheet_layout.addWidget(self.context)
        right.addWidget(self.sheet, 1)

        notes_panel = QFrame()
        notes_panel.setObjectName("panel")
        notes_layout = QVBoxLayout(notes_panel)
        notes_layout.setContentsMargins(14, 12, 14, 12)
        note_header = QHBoxLayout()
        note_label = QLabel("NOTATKA DETEKTYWA")
        note_label.setObjectName("sectionLabel")
        note_header.addWidget(note_label)
        note_header.addStretch(1)
        self.status_combo = QComboBox()
        for key, label in STATUS_LABELS.items():
            self.status_combo.addItem(label, key)
        note_header.addWidget(self.status_combo)
        notes_layout.addLayout(note_header)
        self.notes_input = QPlainTextEdit()
        self.notes_input.setPlaceholderText("Zapisz własne obserwacje. Wskazówki rozwiązania pozostają ukryte…")
        self.notes_input.setMaximumHeight(88)
        notes_layout.addWidget(self.notes_input)
        save_row = QHBoxLayout()
        self.save_status = QLabel("Notatki są zapisywane w lokalnych aktach.")
        self.save_status.setObjectName("muted")
        save_row.addWidget(self.save_status, 1)
        self.save_button = QPushButton("ZAPISZ ADNOTACJĘ")
        self.save_button.setObjectName("primaryButton")
        self.save_button.clicked.connect(self._save_notes)
        save_row.addWidget(self.save_button)
        notes_layout.addLayout(save_row)
        right.addWidget(notes_panel)
        body.addLayout(right, 1)
        root.addLayout(body, 1)
        self._set_enabled(False)

    def open_case(self, case_id) -> None:
        self.case_id = case_id
        self._archive = None
        self._selected = None
        self.item_title.setText("Odczytuję materiały…")
        self.async_runner.submit(lambda: list_case_evidence(case_id), self._loaded, self._failed)

    def _loaded(self, archive: EvidenceArchive) -> None:
        self._archive = archive
        self.case_meta.setText(f"{archive.case_code}  /  {archive.case_title}")
        self.count_label.setText(f"{len(archive.items):02d} POZYCJI  ·  ADNOTACJE ZAPISYWANE LOKALNIE")
        self._render_list()
        if archive.items:
            self._select(archive.items[0])
        else:
            self.item_title.setText("Brak dowodów w tych aktach")
            self.description.setText("Materiały pojawią się tutaj po zabezpieczeniu dowodów w śledztwie.")
            self._set_enabled(False)

    def _render_list(self, _index: int = 0) -> None:
        while self.list_layout.count() > 1:
            item = self.list_layout.takeAt(0).widget()
            if item is not None:
                item.deleteLater()
        if self._archive is None:
            return
        chosen = self.category_filter.currentData()
        for evidence in self._archive.items:
            if chosen != "all" and evidence.category != chosen:
                continue
            button = QPushButton(f"{evidence.code}   /   {CATEGORY_LABELS.get(evidence.category, evidence.category)}\n{evidence.name}\n{STATUS_LABELS.get(evidence.analysis_status, evidence.analysis_status)}")
            button.setObjectName("evidenceChoice")
            button.setProperty("selected", evidence.id == (self._selected.id if self._selected else None))
            button.setMinimumHeight(74)
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _checked=False, value=evidence: self._select(value))
            self.list_layout.insertWidget(self.list_layout.count() - 1, button)

    def _select(self, item: EvidenceArchiveItem) -> None:
        self._selected = item
        mark = CATEGORY_MARKS.get(item.category, "＋")
        self.mark.setText(mark)
        self.code_label.setText(f"{item.code}  ·  {CATEGORY_LABELS.get(item.category, item.category).upper()}  ·  WAGA {item.importance}/5")
        self.item_title.setText(item.name)
        self.description.setText(item.description)
        people = ", ".join(item.related_people) or "Brak zapisanych powiązań"
        events = ", ".join(item.related_events) or "Brak zapisanych zdarzeń"
        self.context.setText(
            f"ŹRÓDŁO  /  {item.source}\nMIEJSCE  /  {item.location_name}     ·     ZABEZPIECZONO  /  {item.found_at}\n"
            f"OSOBY  /  {people}\nZDARZENIA  /  {events}"
        )
        self.notes_input.setPlainText(item.detective_notes)
        self.status_combo.setCurrentIndex(max(0, self.status_combo.findData(item.analysis_status)))
        self._set_enabled(True)
        self._render_list()

    def _set_enabled(self, enabled: bool) -> None:
        self.notes_input.setEnabled(enabled)
        self.status_combo.setEnabled(enabled)
        self.save_button.setEnabled(enabled)
        self.preview_button.setEnabled(enabled)

    def _save_notes(self) -> None:
        if self._selected is None or self._busy:
            return
        self._busy = True
        self.save_button.setEnabled(False)
        selected_id = self._selected.id
        text = self.notes_input.toPlainText()
        status = str(self.status_combo.currentData())
        self.async_runner.submit(
            lambda: save_evidence_notes(selected_id, text, status),
            lambda _result: self._saved(selected_id, text, status),
            self._failed,
        )

    def _saved(self, evidence_id, notes: str, status: str) -> None:
        self._busy = False
        self.save_button.setEnabled(True)
        self.save_status.setText("Zapisano w aktach lokalnych.")
        if self._archive is not None:
            items = tuple(
                replace(item, detective_notes=notes, analysis_status=status)
                if item.id == evidence_id else item
                for item in self._archive.items
            )
            self._archive = EvidenceArchive(self._archive.case_code, self._archive.case_title, items)
            self._selected = next(item for item in items if item.id == evidence_id)
            self._render_list()

    def _failed(self, error_type: str) -> None:
        self._busy = False
        self.save_button.setEnabled(self._selected is not None)
        self.save_status.setText(f"Nie zapisano notatki: {error_type}")
        self.save_status.setObjectName("statusBad")
        self.save_status.style().unpolish(self.save_status)
        self.save_status.style().polish(self.save_status)
        if self._archive is None:
            self.case_meta.setText("AKTA DOWODOWE NIEDOSTĘPNE")
            self.count_label.setText("NIE MOŻNA ODCZYTAĆ MATERIAŁÓW")
            self.item_title.setText("Archiwum jest chwilowo niedostępne")
            self.description.setText(
                f"{error_type}. Sprawdź połączenie z lokalnym PostgreSQL."
            )
            self._set_enabled(False)

    def _show_preview(self) -> None:
        if self._selected is None:
            return
        self._preview_dialog = EvidencePreviewDialog(self._selected, self)
        self._preview_dialog.showFullScreen()

    def _open_deduction(self) -> None:
        if self.case_id is not None:
            self.deduction_requested.emit(self.case_id)
