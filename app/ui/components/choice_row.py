from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget


class ChoiceRow(QPushButton):
    """A selectable list row with a title line and a quieter detail line.

    Qt push buttons render all text in one style, so the two lines are labels laid
    over the button; they ignore the mouse so the whole row stays clickable.
    """

    def __init__(
        self,
        title: str,
        detail: str,
        *,
        object_name: str,
        height: int = 62,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName(object_name)
        self.setAccessibleName(f"{title}. {detail}")
        self.setToolTip(title)
        self.setFixedHeight(height)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 9, 12, 9)
        layout.setSpacing(2)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("choiceTitle")
        self.detail_label = QLabel(detail)
        self.detail_label.setObjectName("choiceDetail")
        for label in (self.title_label, self.detail_label):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            label.setTextFormat(Qt.TextFormat.PlainText)
            layout.addWidget(label)
        layout.addStretch(1)

    def set_selected(self, selected: bool) -> None:
        self.setProperty("selected", selected)
        for widget in (self, self.title_label, self.detail_label):
            widget.style().unpolish(widget)
            widget.style().polish(widget)
