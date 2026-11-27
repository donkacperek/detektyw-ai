from __future__ import annotations

import random
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QImage,
    QLinearGradient,
    QPainter,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import QGraphicsPixmapItem, QGraphicsScene


IMAGE_DIR = Path(__file__).parent / "assets" / "images"


@lru_cache(maxsize=12)
def local_image(name: str) -> QImage:
    image = QImage(str(IMAGE_DIR / name))
    if image.isNull():
        raise FileNotFoundError(f"Brakuje lokalnego zasobu graficznego: {name}")
    return image


def cover_source(image: QImage, target: QRectF) -> QRectF:
    """Return a center crop that fills target without distorting the source."""
    target_ratio = target.width() / max(1.0, target.height())
    image_ratio = image.width() / max(1, image.height())
    if image_ratio > target_ratio:
        width = image.height() * target_ratio
        return QRectF((image.width() - width) / 2, 0, width, image.height())
    height = image.width() / target_ratio
    return QRectF(0, (image.height() - height) / 2, image.width(), height)


def draw_cover(
    painter: QPainter,
    name: str,
    target: QRectF,
    *,
    tint: QColor | None = None,
    corner_radius: float = 0,
) -> None:
    image = local_image(name)
    painter.save()
    if corner_radius:
        from PySide6.QtGui import QPainterPath

        clip = QPainterPath()
        clip.addRoundedRect(target, corner_radius, corner_radius)
        painter.setClipPath(clip)
    painter.drawImage(target, image, cover_source(image, target))
    if tint is not None:
        painter.fillRect(target, tint)
    painter.restore()


@lru_cache(maxsize=20)
def _cork_surface(width: int, height: int) -> QPixmap:
    width, height = max(1, width), max(1, height)
    source = local_image("cork-board.jpg")
    scaled = source.scaled(
        width,
        height,
        Qt.AspectRatioMode.KeepAspectRatioByExpanding,
        Qt.TransformationMode.SmoothTransformation,
    )
    x = max(0, (scaled.width() - width) // 2)
    y = max(0, (scaled.height() - height) // 2)
    cropped = scaled.copy(x, y, width, height)

    painter = QPainter(cropped)
    painter.fillRect(QRectF(0, 0, width, height), QColor(34, 23, 16, 76))

    light = QLinearGradient(0, 0, width, height)
    light.setColorAt(0, QColor(214, 175, 124, 42))
    light.setColorAt(0.48, QColor(81, 53, 35, 10))
    light.setColorAt(1, QColor(8, 7, 6, 52))
    painter.fillRect(QRectF(0, 0, width, height), light)

    vignette = QRadialGradient(width * 0.48, height * 0.42, max(width, height) * 0.8)
    vignette.setColorAt(0, QColor(255, 221, 170, 12))
    vignette.setColorAt(0.68, QColor(52, 31, 19, 10))
    vignette.setColorAt(1, QColor(12, 8, 6, 92))
    painter.fillRect(QRectF(0, 0, width, height), vignette)

    grain = QImage(96, 96, QImage.Format.Format_ARGB32_Premultiplied)
    grain.fill(Qt.GlobalColor.transparent)
    rng = random.Random(24)
    for gy in range(grain.height()):
        for gx in range(grain.width()):
            alpha = rng.randrange(4, 18)
            if rng.random() < 0.5:
                color = QColor(10, 7, 5, alpha)
            else:
                color = QColor(238, 211, 172, alpha)
            grain.setPixelColor(gx, gy, color)
    painter.drawTiledPixmap(QRectF(0, 0, width, height), QPixmap.fromImage(grain))
    painter.end()
    return QPixmap.fromImage(cropped)


def add_corkboard_surface(scene: QGraphicsScene, rect: QRectF) -> QGraphicsPixmapItem:
    """Install a fixed-coordinate cork photo with warm light and fine grain."""
    pixmap = scene.addPixmap(_cork_surface(round(rect.width()), round(rect.height())))
    pixmap.setPos(rect.topLeft())
    pixmap.setZValue(-10_000)
    pixmap.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
    return pixmap
