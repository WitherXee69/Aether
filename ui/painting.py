"""Low level QPainter helpers shared by Aether's custom widgets."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)


def qc(value: str | QColor, alpha: float = 1.0) -> QColor:
    """Build a QColor from a hex string or QColor and an optional opacity."""
    color = QColor(value) if isinstance(value, str) else QColor(value)
    if alpha < 1.0:
        color.setAlphaF(max(0.0, min(1.0, alpha * color.alphaF())))
    return color


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def ease_out(t: float) -> float:
    t = clamp(t)
    return 1.0 - (1.0 - t) ** 3


def rounded_path(rect: QRectF, radius: float) -> QPainterPath:
    path = QPainterPath()
    path.addRoundedRect(rect, radius, radius)
    return path


def left_rounded_path(rect: QRectF, radius: float) -> QPainterPath:
    """Rectangle with rounded corners only on the left side."""
    x, y, w, h = rect.x(), rect.y(), rect.width(), rect.height()
    r = min(radius, h / 2.0, w)
    path = QPainterPath()
    path.moveTo(x + w, y)
    path.lineTo(x + r, y)
    path.arcTo(QRectF(x, y, 2 * r, 2 * r), 90, 90)
    path.lineTo(x, y + h - r)
    path.arcTo(QRectF(x, y + h - 2 * r, 2 * r, 2 * r), 180, 90)
    path.lineTo(x + w, y + h)
    path.closeSubpath()
    return path


def draw_glow_path(
    painter: QPainter,
    path: QPainterPath,
    color: QColor,
    widths: tuple[float, ...] = (6.0, 3.5),
    alphas: tuple[int, ...] = (26, 52),
) -> None:
    """Stroke a path several times to fake a soft outer glow."""
    painter.save()
    painter.setBrush(Qt.BrushStyle.NoBrush)
    for width, alpha in zip(widths, alphas):
        c = QColor(color)
        c.setAlpha(int(color.alpha() * alpha / 255))
        painter.setPen(QPen(c, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.drawPath(path)
    painter.restore()


def draw_aether_mark(
    painter: QPainter,
    rect: QRectF,
    *,
    glow: bool = True,
    glow_strength: float = 1.0,
) -> None:
    """Paint the Aether emblem: two nested chevrons forming a stylised "A"."""
    s = min(rect.width(), rect.height())
    if s <= 1:
        return
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.translate(rect.x() + (rect.width() - s) / 2.0, rect.y() + (rect.height() - s) / 2.0)

    if glow:
        halo = QRadialGradient(QPointF(s * 0.5, s * 0.46), s * 0.62)
        halo.setColorAt(0.0, QColor(0, 200, 255, int(58 * glow_strength)))
        halo.setColorAt(0.55, QColor(46, 128, 255, int(22 * glow_strength)))
        halo.setColorAt(1.0, QColor(46, 128, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(halo)
        painter.drawEllipse(QPointF(s * 0.5, s * 0.46), s * 0.62, s * 0.62)

    outer = QPainterPath()
    outer.moveTo(s * 0.16, s * 0.84)
    outer.lineTo(s * 0.5, s * 0.12)
    outer.lineTo(s * 0.84, s * 0.84)

    inner = QPainterPath()
    inner.moveTo(s * 0.325, s * 0.84)
    inner.lineTo(s * 0.5, s * 0.49)
    inner.lineTo(s * 0.675, s * 0.84)

    if glow:
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for fraction, alpha in ((0.27, 18), (0.19, 36), (0.135, 66)):
            c = QColor(0, 190, 255, int(alpha * glow_strength))
            pen = QPen(c, s * fraction, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.drawPath(outer)
            painter.drawPath(inner)

    grad_outer = QLinearGradient(0, s * 0.1, 0, s * 0.86)
    grad_outer.setColorAt(0.0, QColor("#A6F3FF"))
    grad_outer.setColorAt(0.38, QColor("#2FD0FF"))
    grad_outer.setColorAt(1.0, QColor("#2F78FF"))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(
        QPen(grad_outer, s * 0.105, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    )
    painter.drawPath(outer)

    grad_inner = QLinearGradient(0, s * 0.48, 0, s * 0.86)
    grad_inner.setColorAt(0.0, QColor("#D9FAFF"))
    grad_inner.setColorAt(0.5, QColor("#63DAFF"))
    grad_inner.setColorAt(1.0, QColor("#3E8EFF"))
    painter.setPen(
        QPen(grad_inner, s * 0.085, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    )
    painter.drawPath(inner)

    # crossbar
    painter.setPen(
        QPen(QColor(168, 235, 255, 225), s * 0.06, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    )
    painter.drawLine(QPointF(s * 0.402, s * 0.705), QPointF(s * 0.598, s * 0.705))

    painter.restore()


def draw_dot(
    painter: QPainter,
    center: QPointF,
    radius: float,
    color: QColor,
    glow: float = 0.0,
) -> None:
    """Filled dot with an optional soft halo."""
    painter.save()
    painter.setPen(Qt.PenStyle.NoPen)
    if glow > 0:
        halo = QRadialGradient(center, radius * (2.6 + glow * 1.6))
        halo.setColorAt(0.0, qc(color, 0.55))
        halo.setColorAt(0.45, qc(color, 0.18))
        halo.setColorAt(1.0, qc(color, 0.0))
        painter.setBrush(halo)
        r = radius * (2.6 + glow * 1.6)
        painter.drawEllipse(center, r, r)
    painter.setBrush(color)
    painter.drawEllipse(center, radius, radius)
    painter.restore()
