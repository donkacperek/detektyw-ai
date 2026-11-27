from __future__ import annotations

import math
from copy import deepcopy
from uuid import UUID

from PySide6.QtCore import QPointF, QRectF, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsObject,
    QGraphicsPathItem,
    QGraphicsScene,
    QGraphicsView,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QPushButton,
    QStyleOptionGraphicsItem,
    QVBoxLayout,
    QWidget,
)

from app.services.investigations.board import BoardEvidence, DeductionBoard, open_deduction_board, save_deduction_layout
from app.ui.worker import AsyncRunner


CATEGORY_MARKS = {"document": "▤", "object": "◇", "recording": "▷", "testimony": "“ ”", "digital_trace": "▥", "photo": "▧", "analysis": "∴", "other": "＋"}


class DeductionEvidenceItem(QGraphicsObject):
    clicked = Signal(object)
    moved = Signal(str, float, float)
    W, H = 260.0, 184.0

    def __init__(self, item: BoardEvidence) -> None:
        super().__init__()
        self.evidence = item
        self._press: QPointF | None = None
        self.setFlags(
            QGraphicsObject.GraphicsItemFlag.ItemIsMovable
            | QGraphicsObject.GraphicsItemFlag.ItemIsSelectable
            | QGraphicsObject.GraphicsItemFlag.ItemSendsGeometryChanges
        )
        self.setAcceptHoverEvents(True)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setToolTip(f"{item.code} · {item.name}")

    def boundingRect(self):  # noqa: N802 - Qt override
        return QRectF(0, 0, self.W + 8, self.H + 8)

    def paint(self, painter: QPainter, option: QStyleOptionGraphicsItem, widget: QWidget | None = None) -> None:
        del option, widget
        rect = QRectF(2, 3, self.W, self.H)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(rect.translated(3, 5), QColor(0, 0, 0, 95))
        paper = QLinearGradient(rect.topLeft(), rect.bottomRight())
        paper.setColorAt(0, QColor("#e0d7c6"))
        paper.setColorAt(1, QColor("#cbc1af"))
        painter.setPen(QPen(QColor("#a99f8e"), 1))
        painter.setBrush(paper)
        painter.drawRect(rect)
        painter.setPen(QColor("#8f3531"))
        painter.setFont(QFont("DM Serif Display", 22))
        painter.drawText(QRectF(17, 12, 38, 31), Qt.AlignmentFlag.AlignLeft, CATEGORY_MARKS.get(self.evidence.category, "＋"))
        painter.setPen(QColor("#716a5e"))
        painter.setFont(QFont("Consolas", 8, QFont.Weight.Bold))
        painter.drawText(QRectF(57, 16, 185, 20), Qt.AlignmentFlag.AlignLeft, f"{self.evidence.code}  /  WAGA {self.evidence.importance}/5")
        painter.setPen(QColor("#2a2825"))
        painter.setFont(QFont("DM Serif Display", 13))
        painter.drawText(QRectF(17, 48, self.W - 34, 38), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap, self.evidence.name)
        painter.setPen(QColor("#5e594f"))
        painter.setFont(QFont("DM Sans", 8))
        painter.drawText(QRectF(17, 89, self.W - 34, 48), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap, self.evidence.description[:125])
        painter.setPen(QPen(QColor("#a59a87"), 1))
        painter.drawLine(QPointF(17, 146), QPointF(self.W - 12, 146))
        painter.setPen(QColor("#625a4d"))
        painter.setFont(QFont("Consolas", 7))
        painter.drawText(QRectF(17, 152, self.W - 34, 16), Qt.AlignmentFlag.AlignLeft, self.evidence.location_name.upper())
        if self.isSelected():
            painter.setPen(QPen(QColor("#9e3434"), 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(rect.adjusted(-2, -2, 2, 2))

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._press = event.scenePos()
        self.setCursor(Qt.CursorShape.ClosedHandCursor)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().mouseReleaseEvent(event)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        if self._press is not None and (event.scenePos() - self._press).manhattanLength() < 8:
            self.clicked.emit(self.evidence.id)
        self._press = None
        self.moved.emit(str(self.evidence.id), self.pos().x(), self.pos().y())


class DeductionNoteItem(QGraphicsObject):
    moved = Signal(int, float, float)
    W, H = 220.0, 152.0

    def __init__(self, index: int, title: str, body: str) -> None:
        super().__init__()
        self.index, self.title, self.body = index, title, body
        self._press: QPointF | None = None
        self.setFlags(QGraphicsObject.GraphicsItemFlag.ItemIsMovable | QGraphicsObject.GraphicsItemFlag.ItemSendsGeometryChanges)
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def boundingRect(self):  # noqa: N802 - Qt override
        return QRectF(0, 0, self.W + 4, self.H + 4)

    def paint(self, painter: QPainter, option: QStyleOptionGraphicsItem, widget: QWidget | None = None) -> None:
        del option, widget
        rect = QRectF(1, 3, self.W, self.H)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(rect.translated(2, 4), QColor(0, 0, 0, 90))
        painter.fillRect(rect, QColor("#e5d6a9"))
        painter.setPen(QPen(QColor("#c4b58d"), 1))
        painter.drawRect(rect)
        painter.setPen(QPen(QColor("#9e3434"), 1))
        painter.setBrush(QColor("#9e3434"))
        painter.drawEllipse(QPointF(self.W / 2, 6), 4, 4)
        painter.setPen(QColor("#635842"))
        painter.setFont(QFont("Consolas", 8, QFont.Weight.Bold))
        painter.drawText(QRectF(14, 15, self.W - 28, 18), Qt.AlignmentFlag.AlignLeft, self.title.upper()[:32])
        painter.setPen(QColor("#393329"))
        painter.setFont(QFont("DM Sans", 9))
        painter.drawText(QRectF(14, 41, self.W - 28, self.H - 52), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap, self.body[:300])

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._press = event.scenePos()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().mouseReleaseEvent(event)
        self.moved.emit(self.index, self.pos().x(), self.pos().y())
        self._press = None


class DeductionCanvas(QGraphicsView):
    zoom_changed = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        self.board_scene = QGraphicsScene()
        super().__init__(self.board_scene, parent)
        self.setObjectName("deductionCanvas")
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.BoundingRectViewportUpdate)
        self.setFrameShape(QFrame.Shape.NoFrame)

    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:  # noqa: N802 - Qt override
        painter.fillRect(rect, QColor("#45372c"))
        painter.setPen(Qt.PenStyle.NoPen)
        left, top = math.floor(rect.left() / 35) * 35, math.floor(rect.top() / 35) * 35
        for x in range(int(left), int(rect.right()) + 35, 35):
            for y in range(int(top), int(rect.bottom()) + 35, 35):
                seed = (x * 17 + y * 31) % 39
                painter.setBrush(QColor(24, 19, 16, 16 + seed))
                painter.drawEllipse(QPointF(x + seed % 8, y + (seed * 3) % 10), 1, 1)

    def wheelEvent(self, event) -> None:  # noqa: N802 - Qt override
        factor = 1.12 if event.angleDelta().y() > 0 else 1 / 1.12
        current = self.transform().m11()
        if 0.45 <= current * factor <= 1.65:
            self.scale(factor, factor)
            self.zoom_changed.emit(f"{round(current * factor * 100)}%")
        event.accept()


class DeductionBoardPage(QWidget):
    back_requested = Signal()
    evidence_requested = Signal(object)

    def __init__(self, async_runner: AsyncRunner, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.async_runner = async_runner
        self.case_id: UUID | None = None
        self.session_id: UUID | None = None
        self._data: DeductionBoard | None = None
        self._positions: dict[str, list[float]] = {}
        self._connections: list[dict[str, str]] = []
        self._notes: list[dict[str, object]] = []
        self._items: dict[str, DeductionEvidenceItem] = {}
        self._note_items: list[DeductionNoteItem] = []
        self._link_first: str | None = None
        self._link_mode = False
        self._save_busy = False
        self._dirty = False
        self._revision = 0
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(650)
        self._save_timer.timeout.connect(self._persist)

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 16, 28, 18)
        root.setSpacing(9)
        header = QHBoxLayout()
        back = QPushButton("←  Wróć do akt")
        back.setObjectName("quietButton")
        back.clicked.connect(self.back_requested.emit)
        header.addWidget(back)
        header.addStretch(1)
        self.case_meta = QLabel("TABLICA DEDUKCJI")
        self.case_meta.setObjectName("monoMeta")
        header.addWidget(self.case_meta)
        root.addLayout(header)

        title_row = QHBoxLayout()
        title_column = QVBoxLayout()
        eyebrow = QLabel("PRYWATNY TOK ROZUMOWANIA  /  UKŁAD ZAPISYWANY AUTOMATYCZNIE")
        eyebrow.setObjectName("eyebrow")
        title_column.addWidget(eyebrow)
        self.title = QLabel("Tablica dedukcji")
        self.title.setObjectName("displayTitle")
        title_column.addWidget(self.title)
        title_row.addLayout(title_column, 1)
        evidence_button = QPushButton("ARCHIWUM DOWODÓW")
        evidence_button.setObjectName("secondaryButton")
        evidence_button.clicked.connect(self._open_evidence)
        title_row.addWidget(evidence_button)
        root.addLayout(title_row)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(7)
        self.link_button = QPushButton("POŁĄCZ DWA DOWODY")
        self.link_button.setObjectName("secondaryButton")
        self.link_button.setCheckable(True)
        self.link_button.toggled.connect(self._set_link_mode)
        toolbar.addWidget(self.link_button)
        note_button = QPushButton("＋  DODAJ NOTATKĘ")
        note_button.setObjectName("secondaryButton")
        note_button.clicked.connect(self._add_note)
        toolbar.addWidget(note_button)
        toolbar.addStretch(1)
        self.help_label = QLabel("PRZESUŃ DOWODY  ·  ŁĄCZ WYBRANE PRZEZ SIEBIE  ·  KÓŁKO MYSZY: ZOOM")
        self.help_label.setObjectName("boardHint")
        toolbar.addWidget(self.help_label)
        self.zoom_label = QLabel("100%")
        self.zoom_label.setObjectName("monoMeta")
        toolbar.addWidget(self.zoom_label)
        reset = QPushButton("RESET ZOOM")
        reset.setObjectName("secondaryButton")
        reset.clicked.connect(self._reset_zoom)
        toolbar.addWidget(reset)
        root.addLayout(toolbar)

        self.canvas = DeductionCanvas()
        self.canvas.zoom_changed.connect(self.zoom_label.setText)
        root.addWidget(self.canvas, 1)
        self.save_label = QLabel("Notatki i układ zapisują się w lokalnych aktach.")
        self.save_label.setObjectName("muted")
        root.addWidget(self.save_label)

    def open_case(self, case_id: UUID) -> None:
        self.case_id = case_id
        self._data = None
        self.session_id = None
        self.title.setText("Otwieram tablicę…")
        self.async_runner.submit(lambda: open_deduction_board(case_id), self._loaded, self._failed)

    def _loaded(self, data: DeductionBoard) -> None:
        self._data = data
        self.session_id = data.session_id
        self.case_id = data.case_id
        self.case_meta.setText(f"{data.case_code}  /  {data.case_title}")
        self.title.setText("Tablica dedukcji")
        self._positions = {str(key): list(value) for key, value in (data.layout.get("positions", {}) or {}).items()}
        self._connections = [dict(item) for item in data.layout.get("connections", []) or []]
        self._notes = [dict(item) for item in data.layout.get("notes", []) or []]
        self._render_board(data.evidence)

    def _render_board(self, evidence: tuple[BoardEvidence, ...]) -> None:
        self.canvas.board_scene.clear()
        self._items.clear()
        self._note_items.clear()
        self._link_first = None
        self._link_mode = False
        self.link_button.setChecked(False)
        columns = 4
        rows = max(2, math.ceil((len(evidence) + len(self._notes)) / columns))
        self.canvas.board_scene.setSceneRect(0, 0, 390 * columns, 210 + rows * 290)
        for index, item in enumerate(evidence):
            graphics_item = DeductionEvidenceItem(item)
            self.canvas.board_scene.addItem(graphics_item)
            key = str(item.id)
            default = [55 + (index % columns) * 380, 138 + (index // columns) * 282]
            position = self._positions.get(key, default)
            graphics_item.setPos(float(position[0]), float(position[1]))
            graphics_item.clicked.connect(self._evidence_clicked)
            graphics_item.moved.connect(self._position_changed)
            self._items[key] = graphics_item
        for index, data in enumerate(self._notes):
            note = DeductionNoteItem(index, str(data.get("title", "NOTATKA")), str(data.get("body", "")))
            self.canvas.board_scene.addItem(note)
            note.setPos(float(data.get("x", 55 + index * 240)), float(data.get("y", 180)))
            note.moved.connect(self._note_moved)
            self._note_items.append(note)
        self._redraw_connections()

    def _evidence_clicked(self, evidence_id: UUID) -> None:
        key = str(evidence_id)
        if self._link_mode:
            if self._link_first is None:
                self._link_first = key
                self._items[key].setSelected(True)
                self.help_label.setText("WYBIERZ DRUGI DOWÓD, KTÓRY CHCESZ POŁĄCZYĆ")
                return
            first = self._link_first
            if first != key:
                pair = {"source": first, "target": key}
                reverse = {"source": key, "target": first}
                if pair not in self._connections and reverse not in self._connections:
                    self._connections.append(pair)
                    self._redraw_connections()
                    self._mark_dirty()
            self._items[first].setSelected(False)
            self._link_first = None
            self.help_label.setText("WYBIERZ PIERWSZY DOWÓD DO POŁĄCZENIA")
            return
        self.evidence_requested.emit(self.case_id)

    def _set_link_mode(self, enabled: bool) -> None:
        self._link_mode = enabled
        self._link_first = None
        self.help_label.setText("WYBIERZ PIERWSZY DOWÓD DO POŁĄCZENIA" if enabled else "PRZESUŃ DOWODY  ·  KÓŁKO MYSZY: ZOOM")

    def _redraw_connections(self) -> None:
        for item in self.canvas.board_scene.items():
            if isinstance(item, QGraphicsPathItem):
                self.canvas.board_scene.removeItem(item)
        for connection in self._connections:
            source = self._items.get(connection.get("source", ""))
            target = self._items.get(connection.get("target", ""))
            if source is None or target is None:
                continue
            start = source.mapToScene(QPointF(source.W / 2, source.H / 2))
            end = target.mapToScene(QPointF(target.W / 2, target.H / 2))
            path = QPainterPath(start)
            bend = (start.x() + end.x()) / 2
            path.cubicTo(QPointF(bend, start.y() - 35), QPointF(bend, end.y() + 35), end)
            line = self.canvas.board_scene.addPath(path, QPen(QColor("#9e3434"), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            line.setZValue(-2)

    def _position_changed(self, key: str, x: float, y: float) -> None:
        self._positions[key] = [round(x, 1), round(y, 1)]
        self._redraw_connections()
        self._mark_dirty()

    def _note_moved(self, index: int, x: float, y: float) -> None:
        if 0 <= index < len(self._notes):
            self._notes[index]["x"] = round(x, 1)
            self._notes[index]["y"] = round(y, 1)
            self._mark_dirty()

    def _add_note(self) -> None:
        body, accepted = QInputDialog.getMultiLineText(self, "Notatka detektywa", "Własna obserwacja")
        body = body.strip()
        if not accepted or not body:
            return
        index = len(self._notes)
        title = "OBSERWACJA WŁASNA"
        center = self.canvas.mapToScene(self.canvas.viewport().rect().center())
        note_data: dict[str, object] = {"title": title, "body": body[:3000], "x": center.x(), "y": center.y()}
        self._notes.append(note_data)
        note = DeductionNoteItem(index, title, body[:3000])
        self.canvas.board_scene.addItem(note)
        note.setPos(center)
        note.moved.connect(self._note_moved)
        self._note_items.append(note)
        self._mark_dirty()

    def _mark_dirty(self) -> None:
        self._revision += 1
        self._dirty = True
        self.save_label.setText("ZAPIS ZMIAN…")
        self._save_timer.start()

    def _persist(self) -> None:
        if not self._dirty or self.session_id is None or self._save_busy:
            return
        self._save_busy = True
        session_id = self.session_id
        revision = self._revision
        layout = deepcopy({"positions": self._positions, "connections": self._connections, "notes": self._notes})
        self.async_runner.submit(
            lambda: save_deduction_layout(session_id, layout),
            lambda _result: self._saved(revision),
            self._failed,
        )

    def _saved(self, revision: int) -> None:
        self._save_busy = False
        self._dirty = self._revision != revision
        if self._dirty:
            self.save_label.setText("ZAPIS ZMIAN…")
            self._save_timer.start()
        else:
            self.save_label.setText("UKŁAD, POŁĄCZENIA I NOTATKI ZAPISANE W LOKALNYCH AKTACH")

    def _failed(self, error: str) -> None:
        self._save_busy = False
        self.save_label.setText(f"Nie udało się zapisać tablicy: {error}")
        self.save_label.setObjectName("statusBad")
        self.save_label.style().unpolish(self.save_label)
        self.save_label.style().polish(self.save_label)
        if self._data is None:
            self.title.setText("Tablica jest niedostępna")
            self.help_label.setText(
                f"{error}. Sprawdź połączenie z lokalnym PostgreSQL."
            )

    def _reset_zoom(self) -> None:
        self.canvas.resetTransform()
        self.canvas.zoom_changed.emit("100%")
        if self._data is not None:
            self.canvas.centerOn(self.canvas.board_scene.sceneRect().center())

    def _open_evidence(self) -> None:
        if self.case_id is not None:
            self.evidence_requested.emit(self.case_id)
