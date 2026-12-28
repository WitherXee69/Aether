from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QComboBox, QLabel, QSizePolicy, QWidget

from ui.painting import qc
from ui.styles import colors
from ui.styles.theme import font


class WrappedLabel(QLabel):
    """Word-wrapped label that keeps its minimum height in sync with its width."""

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setWordWrap(True)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)

    def _sync_height(self) -> None:
        width = self.width()
        if width <= 0:
            return
        needed = self.heightForWidth(width)
        if needed > 0 and self.minimumHeight() != needed:
            self.setMinimumHeight(needed)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._sync_height()

    def setText(self, text: str) -> None:  # noqa: N802
        super().setText(text)
        self.updateGeometry()
        self._sync_height()


def make_label(
    text: str,
    text_font=None,
    color: str | QColor = colors.TEXT_PRIMARY,
    *,
    object_name: str | None = None,
    wrap: bool = False,
) -> QLabel:
    """QLabel whose colour survives the global QSS (which colours QWidget)."""
    label = WrappedLabel(text) if wrap else QLabel(text)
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
        label._sync_height()
    label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
    return label


class FormCombo(QComboBox):
    """Styled combo box with the sakura chevron used across setup forms."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("formCombo")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def paintEvent(self, event) -> None:  # noqa: N802
        super().paintEvent(event)
        from ui.icons import paint_icon

        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        size = 12.0
        paint_icon(
            p,
            "chevron-down",
            QRectF(self.width() - 25.0, (self.height() - size) / 2.0, size, size),
            QColor(colors.SAKURA_SOFT),
            1.9,
        )
        p.end()


def populate_model_combo(combo: QComboBox, models: object, preferred: str = "") -> list[str]:
    """Replace a model dropdown's options while keeping the preferred selection."""
    options: list[str] = []
    if isinstance(models, (list, tuple)):
        for item in models:
            text = str(item or "").strip()
            if text and text not in options:
                options.append(text)
    current = str(preferred or "").strip()
    if current and current not in options:
        options.insert(0, current)
    combo.blockSignals(True)
    combo.clear()
    for option in options:
        combo.addItem(option, option)
    if options:
        index = combo.findData(current) if current else -1
        combo.setCurrentIndex(index if index >= 0 else 0)
    else:
        combo.setCurrentIndex(-1)
    combo.blockSignals(False)
    return options


def footnote(text: str) -> QLabel:
    return make_label(text, font(10.5, 500, spacing=0.2), qc(colors.TEXT_MUTED, 0.82))


def hairline() -> QWidget:
    line = QWidget()
    line.setFixedHeight(1)
    line.setStyleSheet("background: rgba(255, 150, 200, 0.22);")
    line.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
    return line
