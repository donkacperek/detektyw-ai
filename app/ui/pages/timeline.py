from __future__ import annotations

from datetime import datetime
from uuid import UUID

from PySide6.QtCore import QDateTime, Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDateTimeEdit,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QPlainTextEdit,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.services.cases.timeline import (
    CaseTimeline,
    TimelineEntry,
    add_reconstruction_event,
    delete_reconstruction_event,
    get_case_timeline,
)
from app.ui.worker import AsyncRunner


class TimelineEventDialog(QDialog):
    def __init__(self, evidence: tuple[tuple[UUID, str, str], ...], parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Dodaj własną rekonstrukcję")
        self.setMinimumWidth(560)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(10)
        eyebrow = QLabel("WŁASNY WPIS  /  NIEZMODYFIKOWANE AKTA ŹRÓDŁOWE")
        eyebrow.setObjectName("eyebrow")
        layout.addWidget(eyebrow)
        self.title = QLineEdit()
        self.title.setMaxLength(200)
        self.title.setPlaceholderText("Tytuł zdarzenia")
        layout.addWidget(self.title)
        self.when = QDateTimeEdit()
        self.when.setDateTime(QDateTime.currentDateTime())
        self.when.setDisplayFormat("dd.MM.yyyy   HH:mm")
        self.when.setCalendarPopup(True)
        date_label = QLabel("CZAS ZDARZENIA")
        date_label.setObjectName("sectionLabel")
        layout.addWidget(date_label)
        layout.addWidget(self.when)
        self.evidence = QComboBox()
        self.evidence.addItem("Bez wskazanego źródła", None)
        for evidence_id, code, name in evidence:
            self.evidence.addItem(f"{code}  ·  {name}", evidence_id)
        layout.addWidget(self.evidence)
        self.description = QPlainTextEdit()
        self.description.setMaximumHeight(140)
        self.description.setPlaceholderText("Opisz swoją wersję zdarzenia i zaznacz, co pozostaje niepewne.")
        layout.addWidget(self.description)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Save)
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("ANULUJ")
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("DODAJ DO CHRONOLOGII")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


class TimelinePage(QWidget):
    back_requested = Signal()

    def __init__(self, async_runner: AsyncRunner, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.async_runner = async_runner
        self.case_id: UUID | None = None
        self._timeline: CaseTimeline | None = None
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
        self.case_meta = QLabel("CHRONOLOGIA AKT")
        self.case_meta.setObjectName("monoMeta")
        header.addWidget(self.case_meta)
        root.addLayout(header)

        title_row = QHBoxLayout()
        titles = QVBoxLayout()
        eyebrow = QLabel("CZAS ZDARZEŃ  /  DOWODY ŹRÓDŁOWE  /  WŁASNE REKONSTRUKCJE")
        eyebrow.setObjectName("eyebrow")
        titles.addWidget(eyebrow)
        title = QLabel("Chronologia")
        title.setObjectName("displayTitle")
        titles.addWidget(title)
        title_row.addLayout(titles, 1)
        self.add_button = QPushButton("DODAJ WŁASNE ZDARZENIE")
        self.add_button.setObjectName("secondaryButton")
        self.add_button.clicked.connect(self._add_event)
        title_row.addWidget(self.add_button)
        root.addLayout(title_row)

        self.status = QLabel("Oś czasu porządkuje materiały dostępne w aktach.")
        self.status.setObjectName("muted")
        root.addWidget(self.status)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.host = QWidget()
        self.entries_layout = QVBoxLayout(self.host)
        self.entries_layout.setContentsMargins(4, 4, 8, 4)
        self.entries_layout.setSpacing(9)
        self.entries_layout.addStretch(1)
        self.scroll.setWidget(self.host)
        root.addWidget(self.scroll, 1)

    def open_case(self, case_id: UUID) -> None:
        self.case_id = case_id
        self._timeline = None
        self.status.setText("Porządkuję materiały według czasu i źródeł…")
        self._busy = False
        self.add_button.setEnabled(True)
        self.async_runner.submit(
            lambda: get_case_timeline(case_id),
            lambda timeline: self._loaded(timeline) if self.case_id == case_id else None,
            lambda error: self._failed(error) if self.case_id == case_id else None,
        )

    def _loaded(self, timeline: CaseTimeline) -> None:
        self._timeline = timeline
        self.case_id = timeline.case_id
        self.case_meta.setText(f"{timeline.case_code}  /  {timeline.case_title}")
        self.status.setText(
            f"{len(timeline.entries):02d} POZYCJI  ·  DOWODY TO MATERIAŁY Z AKT, REKONSTRUKCJE SĄ TWOJE"
        )
        self._render_entries(timeline.entries)

    def _render_entries(self, entries: tuple[TimelineEntry, ...]) -> None:
        while self.entries_layout.count() > 1:
            item = self.entries_layout.takeAt(0).widget()
            if item is not None:
                item.deleteLater()
        if not entries:
            empty = QLabel("Brak materiałów z datą i własnych rekonstrukcji.")
            empty.setObjectName("muted")
            self.entries_layout.insertWidget(0, empty)
            return
        for entry in entries:
            self.entries_layout.insertWidget(self.entries_layout.count() - 1, self._entry_widget(entry))

    def _entry_widget(self, entry: TimelineEntry) -> QWidget:
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        time = QLabel(entry.occurred_at.astimezone().strftime("%d.%m.%Y\n%H:%M") if entry.occurred_at else "CZAS\nNIEZNANY")
        time.setObjectName("timelineTime")
        time.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight)
        time.setFixedWidth(94)
        layout.addWidget(time)
        axis = QVBoxLayout()
        axis.setContentsMargins(0, 5, 0, 0)
        marker = QFrame()
        marker.setObjectName("timelineMarkerOwn" if entry.kind == "reconstruction" else "timelineMarker")
        marker.setFixedSize(10, 10)
        axis.addWidget(marker, 0, Qt.AlignmentFlag.AlignHCenter)
        stem = QFrame()
        stem.setObjectName("timelineStem")
        axis.addWidget(stem, 1, Qt.AlignmentFlag.AlignHCenter)
        layout.addLayout(axis)

        card = QFrame()
        card.setObjectName("timelineEntry")
        content = QVBoxLayout(card)
        content.setContentsMargins(17, 13, 17, 13)
        content.setSpacing(6)
        top = QHBoxLayout()
        kind = QLabel("REKONSTRUKCJA DETEKTYWA" if entry.kind == "reconstruction" else "DOWÓD Z ARCHIWUM")
        kind.setObjectName("eyebrow")
        top.addWidget(kind)
        top.addStretch(1)
        if entry.kind == "reconstruction":
            delete = QPushButton("USUŃ WPIS")
            delete.setObjectName("quietButton")
            delete.clicked.connect(lambda _checked=False, value=entry.id: self._delete_event(value))
            top.addWidget(delete)
        content.addLayout(top)
        title = QLabel(entry.title)
        title.setObjectName("timelineTitle")
        title.setWordWrap(True)
        content.addWidget(title)
        description = QLabel(entry.description)
        description.setObjectName("timelineBody")
        description.setWordWrap(True)
        content.addWidget(description)
        metadata = [entry.location]
        if entry.evidence_codes:
            metadata.append("ŹRÓDŁA  /  " + ", ".join(entry.evidence_codes))
        if entry.kind == "reconstruction":
            metadata.append(f"PEWNOŚĆ  /  {round(entry.certainty * 100)}%")
        meta = QLabel("     ·     ".join(metadata))
        meta.setObjectName("monoMeta")
        meta.setWordWrap(True)
        content.addWidget(meta)
        layout.addWidget(card, 1)
        return row

    def _add_event(self) -> None:
        if self._timeline is None or self._busy:
            return
        dialog = TimelineEventDialog(self._timeline.evidence, self)
        if not dialog.exec():
            return
        self._busy = True
        self.add_button.setEnabled(False)
        case_id = self._timeline.case_id
        at = dialog.when.dateTime().toPython().astimezone()
        evidence_id = dialog.evidence.currentData()
        title = dialog.title.text()
        description = dialog.description.toPlainText()
        self.async_runner.submit(
            lambda: add_reconstruction_event(
                case_id,
                title=title,
                description=description,
                occurred_at=at,
                evidence_id=evidence_id,
            ),
            lambda _event_id: self._reload_after_change(),
            self._failed,
        )

    def _delete_event(self, event_id: UUID) -> None:
        if self.case_id is None or self._busy:
            return
        answer = QMessageBox.question(
            self,
            "Usuń własną rekonstrukcję",
            "Usunąć ten wpis z lokalnej chronologii?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._busy = True
        self.add_button.setEnabled(False)
        case_id = self.case_id
        self.async_runner.submit(
            lambda: delete_reconstruction_event(case_id, event_id),
            lambda _result: self._reload_after_change(),
            self._failed,
        )

    def _reload_after_change(self) -> None:
        self._busy = False
        self.add_button.setEnabled(True)
        if self.case_id is not None:
            case_id = self.case_id
            self.async_runner.submit(lambda: get_case_timeline(case_id), self._loaded, self._failed)

    def _failed(self, error: str) -> None:
        self._busy = False
        self.add_button.setEnabled(True)
        self.status.setText(f"Chronologia jest niedostępna: {error}")
