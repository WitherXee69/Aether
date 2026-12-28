from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QSizePolicy, QWidget

from .icon_definitions import (
    _CUSTOM,
    _ICONS,
    _OPENAI_PATH,
    _PYTHON_BOTTOM,
    _PYTHON_TOP,
    _paint_minecraft,
    _paint_ollama,
    _paint_openai,
    _paint_python,
    _paint_settings,
    _paint_sparkle,
    _paint_sparkles,
    _star4,
)
from .icon_svg import _TOKEN, _arc_to_cubics, _vec_angle, parse_svg_path


def paint_icon(
    painter: QPainter,
    name: str,
    rect: QRectF,
    color: str | QColor,
    stroke: float = 1.9,
) -> None:
    """Paint a named icon inside ``rect`` (square is recommended)."""
    size = min(rect.width(), rect.height())
    if size <= 0:
        return
    col = color if isinstance(color, QColor) else QColor(color)
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.translate(rect.x() + (rect.width() - size) / 2.0, rect.y() + (rect.height() - size) / 2.0)
    painter.scale(size / 24.0, size / 24.0)

    if name in _CUSTOM:
        if name == "settings":
            _paint_settings(painter, col, stroke)
        elif name == "sparkle":
            _paint_sparkle(painter, col, stroke)
        elif name == "sparkles":
            _paint_sparkles(painter, col, stroke)
        elif name == "ollama":
            _paint_ollama(painter, col, stroke)
        elif name == "openai":
            _paint_openai(painter, col, stroke)
        elif name == "python":
            _paint_python(painter, col, stroke)
        elif name == "minecraft":
            _paint_minecraft(painter, col, stroke)
        painter.restore()
        return

    pen = QPen(
        col,
        stroke,
        Qt.PenStyle.SolidLine,
        Qt.PenCapStyle.RoundCap,
        Qt.PenJoinStyle.RoundJoin,
    )
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    for op in _ICONS.get(name, []):
        kind = op[0]
        if kind == "path":
            painter.drawPath(parse_svg_path(op[1]))
        elif kind == "circle":
            painter.drawEllipse(QPointF(op[1], op[2]), op[3], op[3])
        elif kind == "dot":
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(col)
            painter.drawEllipse(QPointF(op[1], op[2]), op[3], op[3])
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
        elif kind == "line":
            painter.drawLine(QPointF(op[1], op[2]), QPointF(op[3], op[4]))

    painter.restore()


# ---------------------------------------------------------------------------
# Small widgets
# ---------------------------------------------------------------------------


class IconWidget(QWidget):
    """A lightweight widget that paints a single tinted icon."""

    def __init__(
        self,
        name: str,
        size: int = 20,
        color: str | QColor = "#91A4C3",
        stroke: float = 1.9,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._name = name
        self._color = QColor(color)
        self._stroke = stroke
        self.setFixedSize(QSize(size, size))
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def set_icon(self, name: str) -> None:
        if name != self._name:
            self._name = name
            self.update()

    def set_color(self, color: str | QColor) -> None:
        col = QColor(color)
        if col != self._color:
            self._color = col
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        paint_icon(p, self._name, QRectF(self.rect()), self._color, self._stroke)


class IconButton(QAbstractButton):
    """Round icon button with animated hover wash."""

    def __init__(
        self,
        name: str,
        size: int = 34,
        icon_size: int = 19,
        color: str | QColor = "#C29DB8",
        hover_color: str | QColor = "#FFE8F2",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._name = name
        self._icon_size = icon_size
        self._color = QColor(color)
        self._hover_color = QColor(hover_color)
        self._hover = 0.0
        self._pressed = False
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        from PySide6.QtCore import QVariantAnimation

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(140)
        self._anim.valueChanged.connect(self._on_hover_value)

    def _on_hover_value(self, value) -> None:
        self._hover = float(value)
        self.update()

    def _animate_to(self, target: float) -> None:
        from .motion import dur

        self._anim.stop()
        self._anim.setDuration(dur(150))
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(target)
        self._anim.start()

    def enterEvent(self, event) -> None:  # noqa: N802
        self._animate_to(1.0)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._animate_to(0.0)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._pressed = True
            self.update()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._pressed = False
        self.update()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self._hover > 0.01 or self._pressed:
            alpha = int((44 if self._pressed else 26) * self._hover)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 130, 188, alpha))
            p.drawRoundedRect(r, 10, 10)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(255, 170, 212, int(56 * self._hover)), 1))
            p.drawRoundedRect(r, 10, 10)

        color = QColor(
            int(self._color.red() + (self._hover_color.red() - self._color.red()) * self._hover),
            int(self._color.green() + (self._hover_color.green() - self._color.green()) * self._hover),
            int(self._color.blue() + (self._hover_color.blue() - self._color.blue()) * self._hover),
        )
        icon_rect = QRectF(0, 0, self._icon_size, self._icon_size)
        icon_rect.moveCenter(QRectF(self.rect()).center())
        paint_icon(p, self._name, icon_rect, color, 1.8)
