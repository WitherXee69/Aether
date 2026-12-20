"""Small shared helpers for composite widgets."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QLabel, QWidget

from ui.painting import qc
from ui.styles import colors
from ui.styles.theme import font


def make_label(
    text: str,
    text_font=None,
    color: str | QColor = colors.TEXT_PRIMARY,
    *,
    object_name: str | None = None,
    wrap: bool = False,
) -> QLabel:
    """QLabel whose colour survives the global QSS (which colours QWidget)."""
    label = QLabel(text)
    if text_font is not None:
        label.setFont(text_font)
    c = qc(color) if not isinstance(color, str) else QColor(color)
    label.setStyleSheet(
        f"color: rgba({c.red()}, {c.green()}, {c.blue()}, {c.alpha()}); background: transparent;"
    )
    if object_name:
        label.setObjectName(object_name)
    if wrap:
        label.setWordWrap(True)
    label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
    return label


def footnote(text: str) -> QLabel:
    return make_label(text, font(10.5, 500, spacing=0.2), qc(colors.TEXT_MUTED, 0.82))


def hairline() -> QWidget:
    line = QWidget()
    line.setFixedHeight(1)
    line.setStyleSheet("background: rgba(52, 82, 122, 0.45);")
    line.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
    return line
