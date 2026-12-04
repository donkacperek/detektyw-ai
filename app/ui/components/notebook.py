"""Painted pieces of the detective's notebook: covers, the open spread, lined paper."""

from __future__ import annotations

from datetime import date

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.ui.images import draw_cover


COVER_COLORS = {
    "black": ("#1d1b1a", "Czarny"),
    "oxblood": ("#5b1a1d", "Bordowy"),
    "green": ("#1f3527", "Butelkowa zieleń"),
    "brown": ("#4a3221", "Brązowy"),
    "navy": ("#1b2538", "Granatowy"),
}

MONTHS = (
    "Styczeń", "Luty", "Marzec", "Kwiecień", "Maj", "Czerwiec",
    "Lipiec", "Sierpień", "Wrzesień", "Październik", "Listopad", "Grudzień",
)
MONTHS_GENITIVE = (
    "stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca",
    "lipca", "sierpnia", "września", "października", "listopada", "grudnia",
)
WEEKDAYS = ("poniedziałek", "wtorek", "środa", "czwartek", "piątek", "sobota", "niedziela")
WEEKDAY_SHORT = ("Pn", "Wt", "Śr", "Cz", "Pt", "So", "Nd")

PAGE_COLOR = QColor("#ece3cf")
RULE_COLOR = QColor(122, 142, 170, 70)
MARGIN_COLOR = QColor(176, 58, 52, 110)


def long_date(value: date) -> str:
    return f"{WEEKDAYS[value.weekday()].capitalize()}, {value.day} {MONTHS_GENITIVE[value.month - 1]} {value.year}"


def page_count_label(count: int) -> str:
    if count == 1:
        return "1 zapisana strona"
    if count % 10 in (2, 3, 4) and count % 100 not in (12, 13, 14):
        return f"{count} zapisane strony"
    return f"{count} zapisanych stron"


class NotebookCover(QAbstractButton):
    """A leather notebook seen from above, with a spine and an elastic band."""

    def __init__(self, title: str, color: str, detail: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.title = title
        self.color = color
        self.detail = detail
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(92)
        self.setAccessibleName(f"Notes {title}. {detail}")
        self.setToolTip(title)

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return QSize(210, 92)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        lift = 0 if self.isChecked() else 3
        body = QRectF(self.rect()).adjusted(6, 4 + lift, -10, -8 + lift)

        # Page edges peeking out under the cover.
        pages = body.adjusted(4, 3, 5, 3)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#d9cfb8"))
        painter.drawRoundedRect(pages, 4, 4)
        painter.setPen(QPen(QColor(0, 0, 0, 50), 1))
        for offset in (1.5, 3.0):
            painter.drawLine(QPointF(pages.right() - offset, pages.top() + 4), QPointF(pages.right() - offset, pages.bottom() - 4))

        base = QColor(COVER_COLORS.get(self.color, COVER_COLORS["black"])[0])
        if self.underMouse() and not self.isChecked():
            base = base.lighter(118)
        gradient = QLinearGradient(body.topLeft(), body.bottomRight())
        gradient.setColorAt(0, base.lighter(135))
        gradient.setColorAt(0.5, base)
        gradient.setColorAt(1, base.darker(140))
        path = QPainterPath()
        path.addRoundedRect(body, 5, 5)
        painter.fillPath(path, gradient)
        painter.save()
        painter.setClipPath(path)
        painter.setOpacity(0.10)
        draw_cover(painter, "paper-texture.jpg", body)
        painter.restore()

        spine = QRectF(body.left(), body.top(), 14, body.height())
        painter.fillRect(spine, QColor(0, 0, 0, 70))
        painter.setPen(QPen(QColor(255, 255, 255, 25), 1))
        painter.drawLine(QPointF(spine.right(), body.top() + 2), QPointF(spine.right(), body.bottom() - 2))
        # Stitching along the edge of the cover.
        stitch = QPen(QColor(255, 240, 220, 55), 1, Qt.PenStyle.DashLine)
        painter.setPen(stitch)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(body.adjusted(18, 5, -5, -5), 3, 3)
        # Elastic band.
        band_x = body.right() - 18
        painter.fillRect(QRectF(band_x, body.top(), 5, body.height()), QColor(10, 10, 10, 170))

        painter.setPen(QColor("#efe4cf"))
        title_font = QFont("Special Elite", 13)
        painter.setFont(title_font)
        text_rect = body.adjusted(26, 12, -30, -30)
        title = painter.fontMetrics().elidedText(self.title, Qt.TextElideMode.ElideRight, int(text_rect.width()))
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop, title)
        painter.setPen(QColor(239, 228, 207, 150))
        painter.setFont(QFont("Courier Prime", 9))
        painter.drawText(body.adjusted(26, 0, -30, -10), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom, self.detail)

        if self.isChecked():
            painter.setPen(QPen(QColor("#c0262d"), 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(body.adjusted(-3, -3, 3, 3), 7, 7)
        if self.hasFocus():
            painter.setPen(QPen(QColor("#e25a52"), 1, Qt.PenStyle.DotLine))
            painter.drawRoundedRect(body.adjusted(-5, -5, 5, 5), 8, 8)


class ColorSwatch(QAbstractButton):
    def __init__(self, color: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.color = color
        self.setCheckable(True)
        self.setFixedSize(34, 34)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(COVER_COLORS[color][1])
        self.setAccessibleName(f"Okładka: {COVER_COLORS[color][1]}")

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(self.rect()).adjusted(4, 4, -4, -4)
        painter.setPen(QPen(QColor("#e25a52") if self.isChecked() else QColor("#3a3a3d"), 2))
        painter.setBrush(QColor(COVER_COLORS[self.color][0]))
        painter.drawRoundedRect(box, 4, 4)


class NotebookSpread(QFrame):
    """An open notebook: leather cover, two cream pages and wire binding."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.cover_color = "black"
        self.setObjectName("notebookSpread")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setMinimumSize(760, 520)

    def set_cover(self, color: str) -> None:
        self.cover_color = color
        self.update()

    def page_rects(self) -> tuple[QRectF, QRectF]:
        outer = QRectF(self.rect()).adjusted(4, 4, -4, -8)
        inner = outer.adjusted(14, 14, -14, -14)
        middle = inner.center().x()
        return (
            QRectF(inner.left(), inner.top(), middle - inner.left() - 12, inner.height()),
            QRectF(middle + 12, inner.top(), inner.right() - middle - 12, inner.height()),
        )

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        outer = QRectF(self.rect()).adjusted(4, 4, -4, -8)

        # Shadow on the desk.
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 120))
        painter.drawRoundedRect(outer.translated(0, 6), 12, 12)

        base = QColor(COVER_COLORS.get(self.cover_color, COVER_COLORS["black"])[0])
        cover = QLinearGradient(outer.topLeft(), outer.bottomRight())
        cover.setColorAt(0, base.lighter(130))
        cover.setColorAt(1, base.darker(150))
        cover_path = QPainterPath()
        cover_path.addRoundedRect(outer, 12, 12)
        painter.fillPath(cover_path, cover)

        left, right = self.page_rects()
        for index, page in enumerate((left, right)):
            # A few page edges stacked under each page.
            for depth in (3, 2, 1):
                edge = page.translated(-depth if index == 0 else depth, depth)
                painter.setBrush(QColor(200, 189, 165, 255 - depth * 40))
                painter.drawRoundedRect(edge, 3, 3)
            path = QPainterPath()
            path.addRoundedRect(page, 3, 3)
            painter.fillPath(path, PAGE_COLOR)
            painter.save()
            painter.setClipPath(path)
            painter.setOpacity(0.18)
            draw_cover(painter, "paper-texture.jpg", page)
            painter.setOpacity(1)
            # Shade towards the binding, like a real book bending into the spine.
            gutter = QLinearGradient(
                QPointF(page.right() if index == 0 else page.left(), 0),
                QPointF(page.right() - 60 if index == 0 else page.left() + 60, 0),
            )
            gutter.setColorAt(0, QColor(90, 70, 40, 70))
            gutter.setColorAt(1, QColor(90, 70, 40, 0))
            painter.fillPath(path, gutter)
            lamp = QRadialGradient(QPointF(page.left() + page.width() * 0.3, page.top()), page.height() * 1.1)
            lamp.setColorAt(0, QColor(255, 250, 235, 70))
            lamp.setColorAt(1, QColor(80, 60, 30, 40))
            painter.fillPath(path, lamp)
            painter.restore()

        # Wire binding.
        middle = (left.right() + right.left()) / 2
        ring_pen = QPen(QColor("#8b8378"), 2.2)
        top = left.top() + 26
        while top < left.bottom() - 18:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(40, 30, 20, 120))
            painter.drawEllipse(QPointF(left.right() - 7, top + 1), 3, 3)
            painter.drawEllipse(QPointF(right.left() + 7, top + 1), 3, 3)
            painter.setPen(ring_pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawArc(QRectF(middle - 14, top - 6, 28, 12), 0, 180 * 16)
            painter.setPen(QPen(QColor(255, 255, 255, 60), 1))
            painter.drawArc(QRectF(middle - 13, top - 5, 26, 10), 30 * 16, 120 * 16)
            top += 22


class LinedPageEdit(QPlainTextEdit):
    """A plain-text editor drawn on ruled notebook paper with a red margin."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("notebookText")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.setViewportMargins(0, 0, 0, 0)
        self.document().setDocumentMargin(2)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self.viewport())
        spacing = self.fontMetrics().lineSpacing()
        offset = self.contentOffset().y() + self.document().documentMargin()
        y = offset + spacing - 3
        height = self.viewport().height()
        painter.setPen(QPen(RULE_COLOR, 1))
        while y < height:
            if y > 0:
                painter.drawLine(QPointF(0, y), QPointF(self.viewport().width(), y))
            y += spacing
        painter.end()
        super().paintEvent(event)


class CalendarGrid(QWidget):
    """A month calendar written on the notebook's left page."""

    day_selected = Signal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        today = date.today()
        self.year, self.month = today.year, today.month
        self.selected = today
        self.marked: set[date] = set()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        head = QHBoxLayout()
        self.prev_button = QPushButton("‹")
        self.prev_button.setObjectName("calendarNav")
        self.prev_button.setAccessibleName("Poprzedni miesiąc")
        self.prev_button.clicked.connect(lambda: self.shift_month(-1))
        head.addWidget(self.prev_button)
        self.month_label = QLabel("")
        self.month_label.setObjectName("calendarMonth")
        self.month_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        head.addWidget(self.month_label, 1)
        self.next_button = QPushButton("›")
        self.next_button.setObjectName("calendarNav")
        self.next_button.setAccessibleName("Następny miesiąc")
        self.next_button.clicked.connect(lambda: self.shift_month(1))
        head.addWidget(self.next_button)
        layout.addLayout(head)

        self.grid = QGridLayout()
        self.grid.setHorizontalSpacing(2)
        self.grid.setVerticalSpacing(2)
        for column, name in enumerate(WEEKDAY_SHORT):
            label = QLabel(name)
            label.setObjectName("calendarWeekday")
            label.setProperty("weekend", column >= 5)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.grid.addWidget(label, 0, column)
        self.day_buttons: list[QPushButton] = []
        for index in range(42):
            button = QPushButton("")
            button.setObjectName("calendarDay")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setFixedSize(34, 34)
            button.clicked.connect(lambda _checked=False, position=index: self._clicked(position))
            self.grid.addWidget(button, 1 + index // 7, index % 7, Qt.AlignmentFlag.AlignCenter)
            self.day_buttons.append(button)
        layout.addLayout(self.grid)
        self._dates: list[date | None] = [None] * 42
        self.today_button = QPushButton("Dzisiaj")
        self.today_button.setObjectName("calendarToday")
        self.today_button.clicked.connect(self.go_today)
        layout.addWidget(self.today_button, 0, Qt.AlignmentFlag.AlignLeft)
        self.render()

    def set_marked(self, days: set[date]) -> None:
        self.marked = set(days)
        self.render()

    def select(self, value: date) -> None:
        self.selected = value
        self.year, self.month = value.year, value.month
        self.render()

    def go_today(self) -> None:
        self.select(date.today())
        self.day_selected.emit(self.selected)

    def shift_month(self, delta: int) -> None:
        month = self.month - 1 + delta
        self.year += month // 12
        self.month = month % 12 + 1
        self.render()

    def _clicked(self, position: int) -> None:
        value = self._dates[position]
        if value is None:
            return
        self.selected = value
        self.render()
        self.day_selected.emit(value)

    def render(self) -> None:
        self.month_label.setText(f"{MONTHS[self.month - 1]} {self.year}")
        first = date(self.year, self.month, 1)
        start = first.weekday()
        days_in_month = (date(self.year + self.month // 12, self.month % 12 + 1, 1) - first).days
        today = date.today()
        for index, button in enumerate(self.day_buttons):
            day = index - start + 1
            if 1 <= day <= days_in_month:
                value = date(self.year, self.month, day)
                self._dates[index] = value
                button.setText(str(day))
                button.setEnabled(True)
                button.setProperty("marked", value in self.marked)
                button.setProperty("selected", value == self.selected)
                button.setProperty("today", value == today)
                button.setProperty("weekend", value.weekday() >= 5)
                written = ", zapisana strona" if value in self.marked else ""
                button.setAccessibleName(f"{long_date(value)}{written}")
            else:
                self._dates[index] = None
                button.setText("")
                button.setEnabled(False)
                for name in ("marked", "selected", "today", "weekend"):
                    button.setProperty(name, False)
            button.style().unpolish(button)
            button.style().polish(button)
