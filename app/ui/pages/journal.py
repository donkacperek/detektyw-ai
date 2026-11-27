from __future__ import annotations

from uuid import UUID

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QPlainTextEdit,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from app.services.cases.journal import (
    CaseJournal,
    JournalEntry,
    delete_journal_entry,
    list_case_journal,
    save_journal_entry,
)
from app.ui.components.paper_frame import PaperFrame
from app.ui.worker import AsyncRunner


TYPE_LABELS = {
    "note": "Notatka",
    "discovery": "Odkrycie",
    "contradiction": "Sprzeczność",
    "question": "Pytanie",
}


class JournalPage(QWidget):
    back_requested = Signal()

    def __init__(self, async_runner: AsyncRunner, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.async_runner = async_runner
        self.case_id: UUID | None = None
        self._journal: CaseJournal | None = None
        self._entries: tuple[JournalEntry, ...] = ()
        self._selected_id: UUID | None = None
        self._focus_id: UUID | None = None
        self._busy = False

        root = QVBoxLayout(self)
        root.setContentsMargins(34, 18, 34, 22)
        root.setSpacing(12)
        header = QHBoxLayout()
        back = QPushButton("←  Wróć do akt sprawy")
        back.setObjectName("quietButton")
        back.clicked.connect(self.back_requested.emit)
        header.addWidget(back)
        header.addStretch(1)
        self.case_meta = QLabel("DZIENNIK DETEKTYWA")
        self.case_meta.setObjectName("monoMeta")
        header.addWidget(self.case_meta)
        root.addLayout(header)

        heading = QHBoxLayout()
        titles = QVBoxLayout()
        eyebrow = QLabel("OSOBISTE ZAPISKI  /  PRZECHOWYWANE LOKALNIE")
        eyebrow.setObjectName("eyebrow")
        titles.addWidget(eyebrow)
        title = QLabel("Dziennik detektywa")
        title.setObjectName("displayTitle")
        titles.addWidget(title)
        heading.addLayout(titles, 1)
        self.new_button = QPushButton("NOWY WPIS")
        self.new_button.setObjectName("secondaryButton")
        self.new_button.clicked.connect(self._new_entry)
        heading.addWidget(self.new_button)
        root.addLayout(heading)

        self.status = QLabel("Zapiski pozostają na tym komputerze.")
        self.status.setObjectName("muted")
        root.addWidget(self.status)

        body = QHBoxLayout()
        body.setSpacing(14)
        list_frame = QFrame()
        list_frame.setObjectName("panel")
        list_frame.setFixedWidth(365)
        list_layout = QVBoxLayout(list_frame)
        list_layout.setContentsMargins(12, 12, 12, 12)
        list_title = QLabel("WPISY W AKTACH")
        list_title.setObjectName("sectionLabel")
        list_layout.addWidget(list_title)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.list_host = QWidget()
        self.list_layout = QVBoxLayout(self.list_host)
        self.list_layout.setContentsMargins(0, 3, 0, 3)
        self.list_layout.setSpacing(6)
        self.list_layout.addStretch(1)
        scroll.setWidget(self.list_host)
        list_layout.addWidget(scroll, 1)
        body.addWidget(list_frame)

        sheet = PaperFrame()
        sheet.setObjectName("journalSheet")
        edit = QVBoxLayout(sheet)
        edit.setContentsMargins(25, 22, 25, 20)
        edit.setSpacing(10)
        self.title_input = QLineEdit()
        self.title_input.setMaxLength(200)
        self.title_input.setPlaceholderText("Tytuł zapisku")
        edit.addWidget(self.title_input)
        meta = QHBoxLayout()
        self.type_combo = QComboBox()
        for key in ("note", "discovery", "contradiction", "question"):
            self.type_combo.addItem(TYPE_LABELS[key], key)
        meta.addWidget(self.type_combo)
        self.evidence_combo = QComboBox()
        self.evidence_combo.addItem("Bez powiązanego dowodu", None)
        meta.addWidget(self.evidence_combo, 1)
        edit.addLayout(meta)
        self.content_input = QPlainTextEdit()
        self.content_input.setPlaceholderText("Zapisz obserwację, pytanie albo sprzeczność. Oddziel fakty od własnych przypuszczeń…")
        self.content_input.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        edit.addWidget(self.content_input, 1)
        actions = QHBoxLayout()
        self.save_status = QLabel("Wybierz wpis albo utwórz nowy.")
        self.save_status.setObjectName("muted")
        actions.addWidget(self.save_status, 1)
        self.delete_button = QPushButton("USUŃ WPIS")
        self.delete_button.setObjectName("quietButton")
        self.delete_button.clicked.connect(self._delete_entry)
        actions.addWidget(self.delete_button)
        self.save_button = QPushButton("ZAPISZ W DZIENNIKU")
        self.save_button.setObjectName("primaryButton")
        self.save_button.clicked.connect(self._save_entry)
        actions.addWidget(self.save_button)
        edit.addLayout(actions)
        body.addWidget(sheet, 1)
        root.addLayout(body, 1)

        self.title_input.textChanged.connect(self._mark_unsaved)
        self.content_input.textChanged.connect(self._mark_unsaved)
        self.type_combo.currentIndexChanged.connect(self._mark_unsaved)
        self.evidence_combo.currentIndexChanged.connect(self._mark_unsaved)
        self._set_editing(False)

    def open_case(self, case_id: UUID) -> None:
        self.case_id = case_id
        self._selected_id = None
        self._focus_id = None
        self._busy = False
        self._set_editing(False)
        self.status.setText("Otwieram dziennik zapisany w lokalnych aktach…")
        self.async_runner.submit(
            lambda: list_case_journal(case_id),
            lambda journal: self._loaded(journal) if self.case_id == case_id else None,
            lambda error: self._failed(error) if self.case_id == case_id else None,
        )

    def _loaded(self, journal: CaseJournal) -> None:
        self._journal = journal
        self.case_id = journal.case_id
        self._entries = journal.entries
        self.case_meta.setText(f"{journal.case_code}  /  {journal.case_title}")
        self.status.setText(f"{len(journal.entries):02d} WPISÓW  ·  AKTA PRZECHOWYWANE NA TYM KOMPUTERZE")
        self.evidence_combo.clear()
        self.evidence_combo.addItem("Bez powiązanego dowodu", None)
        for evidence_id, code, name in journal.evidence:
            self.evidence_combo.addItem(f"{code}  ·  {name}", evidence_id)
        self._render_list()
        focused = next((item for item in self._entries if item.id == self._focus_id), None)
        self._focus_id = None
        if focused:
            self._select(focused)
        elif self._selected_id:
            selected = next((item for item in self._entries if item.id == self._selected_id), None)
            if selected:
                self._select(selected)
        elif self._entries:
            self._select(self._entries[0])
        else:
            self._new_entry()

    def _render_list(self) -> None:
        while self.list_layout.count() > 1:
            item = self.list_layout.takeAt(0).widget()
            if item is not None:
                item.deleteLater()
        if not self._entries:
            empty = QLabel("Dziennik jest pusty. Zapisz pierwszą obserwację.")
            empty.setObjectName("muted")
            empty.setWordWrap(True)
            self.list_layout.insertWidget(0, empty)
        for entry in self._entries:
            date = entry.created_at.astimezone().strftime("%d.%m.%Y  ·  %H:%M")
            button = QPushButton(
                f"{TYPE_LABELS.get(entry.note_type, 'Notatka').upper()}  /  {date}\n{entry.title}\n"
                f"{entry.content.replace(chr(10), ' ')[:100]}"
            )
            button.setObjectName("journalChoice")
            button.setProperty("selected", entry.id == self._selected_id)
            button.setMinimumHeight(82)
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _checked=False, value=entry: self._select(value))
            self.list_layout.insertWidget(self.list_layout.count() - 1, button)

    def _select(self, entry: JournalEntry) -> None:
        self._selected_id = entry.id
        self.title_input.setText(entry.title)
        self.content_input.setPlainText(entry.content)
        self.type_combo.setCurrentIndex(max(0, self.type_combo.findData(entry.note_type)))
        evidence_id = next(
            (value for value, code, _name in self._journal.evidence if code == entry.linked_evidence_code),
            None,
        ) if self._journal else None
        self.evidence_combo.setCurrentIndex(max(0, self.evidence_combo.findData(evidence_id)))
        self.save_status.setText(f"ZAPISANO  /  {entry.created_at.astimezone().strftime('%d.%m.%Y · %H:%M')}")
        self._set_editing(True)
        self._render_list()

    def _new_entry(self) -> None:
        self._selected_id = None
        self.title_input.clear()
        self.content_input.clear()
        self.type_combo.setCurrentIndex(0)
        self.evidence_combo.setCurrentIndex(0)
        self.save_status.setText("NOWY WPIS  /  ZAPISZ, ABY DODAĆ GO DO AKT")
        self._set_editing(self.case_id is not None)
        self._render_list()

    def _set_editing(self, enabled: bool) -> None:
        for widget in (self.title_input, self.type_combo, self.evidence_combo, self.content_input, self.save_button):
            widget.setEnabled(enabled and not self._busy)
        self.delete_button.setEnabled(enabled and self._selected_id is not None and not self._busy)
        self.new_button.setEnabled(self.case_id is not None and not self._busy)

    def _mark_unsaved(self, _value=None) -> None:
        if self.title_input.isEnabled() and not self._busy:
            self.save_status.setText("NIEZAPISANE ZMIANY")

    def _save_entry(self) -> None:
        if self.case_id is None or self._busy:
            return
        self._busy = True
        self._set_editing(True)
        case_id = self.case_id
        entry_id = self._selected_id
        title = self.title_input.text()
        content = self.content_input.toPlainText()
        note_type = str(self.type_combo.currentData())
        evidence_id = self.evidence_combo.currentData()
        self.async_runner.submit(
            lambda: save_journal_entry(
                case_id,
                title=title,
                note_type=note_type,
                content=content,
                evidence_id=evidence_id,
                entry_id=entry_id,
            ),
            lambda saved_id: self._saved(case_id, saved_id),
            lambda error: self._failed(error) if self.case_id == case_id else None,
        )

    def _saved(self, case_id: UUID, entry_id: UUID) -> None:
        if self.case_id != case_id:
            return
        self._busy = False
        self._focus_id = entry_id
        self._selected_id = entry_id
        self.save_status.setText("ZAPISANO W LOKALNYCH AKTACH")
        self._set_editing(True)
        self.async_runner.submit(lambda: list_case_journal(case_id), self._loaded, self._failed)

    def _delete_entry(self) -> None:
        if self.case_id is None or self._selected_id is None or self._busy:
            return
        answer = QMessageBox.question(
            self,
            "Usuń wpis z dziennika",
            "Usunąć ten wpis z lokalnych akt? Tej zmiany nie można cofnąć.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._busy = True
        self._set_editing(True)
        case_id, entry_id = self.case_id, self._selected_id
        self.async_runner.submit(
            lambda: delete_journal_entry(case_id, entry_id),
            lambda _result: self._deleted(case_id),
            lambda error: self._failed(error) if self.case_id == case_id else None,
        )

    def _deleted(self, case_id: UUID) -> None:
        if self.case_id != case_id:
            return
        self._busy = False
        self._selected_id = None
        self._focus_id = None
        self._new_entry()
        self.async_runner.submit(lambda: list_case_journal(case_id), self._loaded, self._failed)

    def _failed(self, error: str) -> None:
        self._busy = False
        self._set_editing(self.case_id is not None)
        self.save_status.setText(f"Nie udało się zapisać wpisu: {error}")
        self.save_status.setObjectName("statusBad")
        self.save_status.style().unpolish(self.save_status)
        self.save_status.style().polish(self.save_status)
