from pathlib import Path

from PySide6.QtGui import QFontDatabase

from app.ui.styles.tokens import (
    COLORS,
    DISPLAY_FONT_FAMILY,
    FONT_FAMILY,
    FONT_SIZE,
    MONO_FONT_FAMILY,
    TYPEWRITER_FONT_FAMILY,
)


_REGISTERED_FONT_IDS: list[int] = []


def register_app_fonts() -> None:
    if _REGISTERED_FONT_IDS:
        return
    font_dir = Path(__file__).parents[1] / "assets" / "fonts"
    for filename in (
        "DMSans-Variable.ttf",
        "DMSerifDisplay-Regular.ttf",
        "CourierPrime-Regular.ttf",
        "SpecialElite-Regular.ttf",
    ):
        font_id = QFontDatabase.addApplicationFont(str(font_dir / filename))
        if font_id < 0:
            raise RuntimeError(f"Nie udało się załadować kroju pisma aplikacji: {filename}")
        _REGISTERED_FONT_IDS.append(font_id)


def load_dark_theme() -> str:
    stylesheet = Path(__file__).with_name("dark.qss").read_text(encoding="utf-8")
    replacements = {
        "@BORDER_STRONG@": COLORS["border_strong"],
        "@ACCENT_INK@": COLORS["accent_ink"],
        "@OXBLOOD@": COLORS["oxblood"],
        "@CANVAS@": COLORS["canvas"],
        "@SIDEBAR@": COLORS["sidebar"],
        "@SURFACE@": COLORS["surface"],
        "@SURFACE_HOVER@": COLORS["surface_hover"],
        "@BORDER@": COLORS["border"],
        "@TEXT@": COLORS["text"],
        "@MUTED@": COLORS["muted"],
        "@SUBTLE@": COLORS["subtle"],
        "@ACCENT@": COLORS["accent"],
        "@ACCENT_HOVER@": COLORS["accent_hover"],
        "@ACCENT_PRESSED@": COLORS["accent_pressed"],
        "@SUCCESS@": COLORS["success"],
        "@WARNING@": COLORS["warning"],
        "@FOCUS@": COLORS["focus"],
        "@PAPER@": COLORS["paper"],
        "@PAPER_TEXT@": COLORS["paper_text"],
        "@PAPER_MUTED@": COLORS["paper_muted"],
        "@NIGHT@": COLORS["night"],
        "@NIGHT_RAISED@": COLORS["night_raised"],
        "@NIGHT_BORDER@": COLORS["night_border"],
        "@HERO_TEXT@": COLORS["hero_text"],
        "@HERO_MUTED@": COLORS["hero_muted"],
        "@FONT@": FONT_FAMILY,
        "@DISPLAY_FONT@": DISPLAY_FONT_FAMILY,
        "@MONO_FONT@": MONO_FONT_FAMILY,
        "@TYPEWRITER_FONT@": TYPEWRITER_FONT_FAMILY,
        "@SMALL@": str(FONT_SIZE["small"]),
        "@BODY@": str(FONT_SIZE["body"]),
        "@LARGE@": str(FONT_SIZE["large"]),
        "@TITLE@": str(FONT_SIZE["title"]),
        "@DISPLAY@": str(FONT_SIZE["display"]),
    }
    for token, value in replacements.items():
        stylesheet = stylesheet.replace(token, value)
    return stylesheet
