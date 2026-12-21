from __future__ import annotations

from pathlib import Path
from string import Template

from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication

from . import colors

_STYLES_DIR = Path(__file__).resolve().parent

FONT_BODY = "Segoe UI"
FONT_DISPLAY = "Segoe UI"
FONT_MONO = "Consolas"

# QSS variable table. Keys are used as $name inside styles.qss.
_QSS_VARS = {
    "bg_main": colors.BG_MAIN,
    "bg_deep": colors.BG_DEEP,
    "bg_shell": colors.BG_SHELL,
    "bg_sidebar": colors.BG_SIDEBAR,
    "bg_secondary": colors.BG_SECONDARY,
    "bg_card": colors.BG_CARD,
    "sakura": colors.SAKURA,
    "sakura_soft": colors.SAKURA_SOFT,
    "sakura_deep": colors.SAKURA_DEEP,
    "cyber": colors.CYBER,
    "cyber_soft": colors.CYBER_SOFT,
    "violet": colors.VIOLET,
    "green": colors.GREEN,
    "amber": colors.AMBER,
    "red": colors.RED,
    "text_primary": colors.TEXT_PRIMARY,
    "text_secondary": colors.TEXT_SECONDARY,
    "text_muted": colors.TEXT_MUTED,
    "border": colors.BORDER,
    "border_soft": colors.BORDER_SOFT,
    "border_bright": colors.BORDER_BRIGHT,
}


def _first_available(candidates: list[str], fallback: str) -> str:
    families = set(QFontDatabase.families())
    for name in candidates:
        if name in families:
            return name
    return fallback


def init_fonts() -> None:
    """Pick the best available families once a QApplication exists."""
    global FONT_BODY, FONT_DISPLAY, FONT_MONO
    FONT_BODY = _first_available(
        ["Segoe UI Variable Text", "Segoe UI", "Inter", "Helvetica Neue", "Arial"], "Arial"
    )
    FONT_DISPLAY = _first_available(
        ["Bahnschrift", "Poppins", "Segoe UI Variable Display", "Segoe UI", "Inter"],
        FONT_BODY,
    )
    FONT_MONO = _first_available(
        ["Cascadia Mono", "Consolas", "JetBrains Mono", "Courier New"], "Courier New"
    )


def font(
    pixel_size: float,
    weight: int = 400,
    *,
    family: str | None = None,
    spacing: float = 0.0,
    italic: bool = False,
) -> QFont:
    """Build a pixel sized font with optional tracking."""
    f = QFont(family or FONT_BODY)
    f.setPixelSize(max(1, int(round(pixel_size))))
    f.setWeight(QFont.Weight(weight))
    f.setItalic(italic)
    if spacing:
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing)
    f.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    return f


def display_font(pixel_size: float, weight: int = 500, *, spacing: float = 0.0) -> QFont:
    """Font for large headings, using the display family selected at start-up."""
    return font(pixel_size, weight, family=FONT_DISPLAY, spacing=spacing)


def _build_palette() -> QPalette:
    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, QColor(colors.BG_MAIN))
    pal.setColor(QPalette.ColorRole.WindowText, QColor(colors.TEXT_PRIMARY))
    pal.setColor(QPalette.ColorRole.Base, QColor(colors.BG_SECONDARY))
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor(colors.BG_CARD))
    pal.setColor(QPalette.ColorRole.Text, QColor(colors.TEXT_PRIMARY))
    pal.setColor(QPalette.ColorRole.Button, QColor(colors.BG_CARD))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor(colors.TEXT_PRIMARY))
    pal.setColor(QPalette.ColorRole.Highlight, QColor(colors.SAKURA))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor(colors.BG_MAIN))
    pal.setColor(QPalette.ColorRole.ToolTipBase, QColor(colors.BG_SECONDARY))
    pal.setColor(QPalette.ColorRole.ToolTipText, QColor(colors.TEXT_PRIMARY))
    pal.setColor(QPalette.ColorRole.PlaceholderText, QColor(colors.TEXT_MUTED))
    return pal


def apply_theme(app: QApplication) -> None:
    init_fonts()
    app.setStyle("Fusion")
    app.setPalette(_build_palette())
    app.setFont(font(14))

    qss = (_STYLES_DIR / "styles.qss").read_text(encoding="utf-8")
    app.setStyleSheet(Template(qss).substitute(_QSS_VARS))
