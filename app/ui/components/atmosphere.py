"""Atmosphere for the investigation office: lamplight, film grain, rain on glass."""
from __future__ import annotations

import math
import random
from functools import lru_cache

from PySide6.QtCore import QElapsedTimer, QPointF, QRectF, QSettings, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import QFrame, QWidget

from app.ui.images import draw_cover

CANVAS = QColor("#0b0b0c")


@lru_cache(maxsize=1)
def film_grain() -> QPixmap:
    """A small tile of light and dark specks, tiled over dark surfaces."""
    grain = QImage(128, 128, QImage.Format.Format_ARGB32_Premultiplied)
    grain.fill(Qt.GlobalColor.transparent)
    rng = random.Random(1947)
    for y in range(grain.height()):
        for x in range(grain.width()):
            if rng.random() < 0.55:
                continue
            alpha = rng.randrange(3, 12)
            color = QColor(255, 244, 225, alpha) if rng.random() < 0.5 else QColor(0, 0, 0, alpha + 4)
            grain.setPixelColor(x, y, color)
    return QPixmap.fromImage(grain)


class AtmosphereSurface(QWidget):
    """The room behind every page: a lamp above, darkness at the edges, grain over all."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self._cache: QPixmap | None = None

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._cache = None
        super().resizeEvent(event)

    def _render(self) -> QPixmap:
        width, height = max(1, self.width()), max(1, self.height())
        pixmap = QPixmap(width, height)
        pixmap.fill(CANVAS)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        lamp = QRadialGradient(QPointF(width * 0.62, -height * 0.18), max(width, height) * 0.85)
        lamp.setColorAt(0, QColor(170, 22, 32, 46))
        lamp.setColorAt(0.45, QColor(90, 12, 18, 12))
        lamp.setColorAt(1, QColor(0, 0, 0, 0))
        painter.fillRect(pixmap.rect(), lamp)

        vignette = QRadialGradient(QPointF(width * 0.5, height * 0.45), max(width, height) * 0.78)
        vignette.setColorAt(0.55, QColor(0, 0, 0, 0))
        vignette.setColorAt(1, QColor(0, 0, 0, 120))
        painter.fillRect(pixmap.rect(), vignette)

        painter.drawTiledPixmap(QRectF(0, 0, width, height), film_grain())
        painter.end()
        return pixmap

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        del event
        if self._cache is None or self._cache.size() != self.size():
            self._cache = self._render()
        painter = QPainter(self)
        painter.drawPixmap(0, 0, self._cache)
        painter.end()


class _Drop:
    __slots__ = ("x", "y", "length", "speed", "alpha")

    def __init__(self, rng: random.Random) -> None:
        self.x = rng.random()
        self.y = rng.random()
        self.length = rng.uniform(10, 34)
        self.speed = rng.uniform(0.35, 0.85)
        self.alpha = rng.randrange(14, 46)


class CinematicHero(QFrame):
    """A full-bleed photograph seen through a rain-streaked window.

    The photograph is darkened towards the side where the copy sits, so text laid
    over it stays legible. Rain falls only while the hero is visible and the person
    has not asked for reduced motion.
    """

    def __init__(
        self,
        image_name: str,
        parent: QWidget | None = None,
        *,
        rain: bool = True,
        focus_x: float = 0.75,
        radius: float = 0.0,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("cinematicHero")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.image_name = image_name
        self.focus_x = focus_x
        self.radius = radius
        self._rain_enabled = rain
        self._reduced_motion = bool(QSettings().value("accessibility/reduce-motion", False, type=bool))
        rng = random.Random(7)
        self._drops = [_Drop(rng) for _ in range(150)]
        self._cache: QPixmap | None = None
        self._clock = QElapsedTimer()
        self._clock.start()
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self.update)

    def set_reduced_motion(self, enabled: bool) -> None:
        self._reduced_motion = enabled
        self._sync_timer()
        self.update()

    def _sync_timer(self) -> None:
        animate = self._rain_enabled and not self._reduced_motion and self.isVisible()
        if animate and not self._timer.isActive():
            self._timer.start()
        elif not animate and self._timer.isActive():
            self._timer.stop()

    def showEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().showEvent(event)
        self._sync_timer()

    def hideEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().hideEvent(event)
        self._sync_timer()

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._cache = None
        super().resizeEvent(event)

    def _render_backdrop(self) -> QPixmap:
        width, height = max(1, self.width()), max(1, self.height())
        pixmap = QPixmap(width, height)
        pixmap.fill(CANVAS)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bounds = QRectF(0, 0, width, height)
        if self.radius:
            clip = QPainterPath()
            clip.addRoundedRect(bounds, self.radius, self.radius)
            painter.setClipPath(clip)
        draw_cover(painter, self.image_name, bounds, tint=QColor(10, 6, 7, 90))

        # Shadow pooled on the copy side (left), light kept on the subject (right).
        side = QLinearGradient(0, 0, width, 0)
        side.setColorAt(0, QColor(9, 9, 10, 248))
        side.setColorAt(max(0.05, self.focus_x - 0.42), QColor(9, 9, 10, 205))
        side.setColorAt(min(0.95, self.focus_x), QColor(9, 9, 10, 30))
        side.setColorAt(1, QColor(9, 9, 10, 90))
        painter.fillRect(bounds, side)

        # Red neon from a sign outside the window, spilling over the subject.
        neon = QRadialGradient(QPointF(width * min(0.98, self.focus_x + 0.15), height * 0.05), max(width, height) * 0.55)
        neon.setColorAt(0, QColor(200, 24, 36, 70))
        neon.setColorAt(0.6, QColor(120, 10, 20, 18))
        neon.setColorAt(1, QColor(0, 0, 0, 0))
        painter.fillRect(bounds, neon)

        floor = QLinearGradient(0, 0, 0, height)
        floor.setColorAt(0, QColor(11, 11, 12, 110))
        floor.setColorAt(0.35, QColor(11, 11, 12, 0))
        floor.setColorAt(0.8, QColor(11, 11, 12, 60))
        floor.setColorAt(1, QColor(11, 11, 12, 255))
        painter.fillRect(bounds, floor)

        painter.drawTiledPixmap(bounds, film_grain())
        painter.end()
        return pixmap

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        del event
        if self._cache is None or self._cache.size() != self.size():
            self._cache = self._render_backdrop()
        painter = QPainter(self)
        painter.drawPixmap(0, 0, self._cache)
        if self._rain_enabled:
            self._paint_rain(painter)
        painter.end()

    def _paint_rain(self, painter: QPainter) -> None:
        width, height = self.width(), self.height()
        seconds = 0.0 if self._reduced_motion else self._clock.elapsed() / 1000.0
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        slant = 0.12
        for drop in self._drops:
            travel = (drop.y + seconds * drop.speed) % 1.0
            y = travel * (height + 60) - 40
            x = drop.x * (width + 80) - 40 + y * slant
            # Rain is visible against the lit window, barely over the dark copy side.
            visibility = min(1.0, max(0.12, (x / max(1, width) - 0.25) * 1.6))
            color = QColor(232, 214, 214, int(drop.alpha * visibility))
            painter.setPen(QPen(color, 1.0))
            painter.drawLine(QPointF(x, y), QPointF(x + drop.length * slant, y + drop.length))
        if not self._reduced_motion:
            # The neon sign outside buzzes and dims now and then.
            flicker = 0.5 + 0.5 * math.sin(seconds * 0.7) * math.sin(seconds * 2.3)
            glow = QRadialGradient(QPointF(width * self.focus_x, height * 0.2), width * 0.35)
            glow.setColorAt(0, QColor(230, 30, 44, int(14 + 16 * flicker)))
            glow.setColorAt(1, QColor(230, 30, 44, 0))
            painter.fillRect(QRectF(0, 0, width, height), glow)
