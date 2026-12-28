from __future__ import annotations

import math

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


def clear_translucent(painter: QPainter, rect: QRectF) -> None:
    """Erase a translucent widget surface to transparent before repainting."""
    painter.save()
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
    painter.fillRect(rect, QColor(0, 0, 0, 0))
    painter.restore()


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


def _astral_star_path(radius: float, waist: float = 0.26) -> QPainterPath:
    """Four-point sparkle with concave sides."""
    path = QPainterPath()
    path.moveTo(0.0, -radius)
    path.quadTo(waist * radius, -waist * radius, radius, 0.0)
    path.quadTo(waist * radius, waist * radius, 0.0, radius)
    path.quadTo(-waist * radius, waist * radius, -radius, 0.0)
    path.quadTo(-waist * radius, -waist * radius, 0.0, -radius)
    path.closeSubpath()
    return path


def draw_aether_mark(
    painter: QPainter,
    rect: QRectF,
    *,
    glow: bool = True,
    glow_strength: float = 1.0,
) -> None:
    """Paint the Aether sigil: a sakura-notched 'A' with an astral spark.

    The mark combines the app's initial with a sakura-petal notch at the apex,
    a glowing teal spark as the crossbar, and a tilted cyber orbit ring. Below
    ~30px it simplifies to just the sigil and spark so small badges stay crisp.
    """
    s = min(rect.width(), rect.height())
    if s <= 1:
        return
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.translate(
        rect.x() + (rect.width() - s) / 2.0 + s * 0.5,
        rect.y() + (rect.height() - s) / 2.0 + s * 0.5,
    )
    simple = s < 30.0

    if glow:
        halo = QRadialGradient(QPointF(0.0, -0.02 * s), s * 0.74)
        halo.setColorAt(0.0, QColor(255, 111, 174, int(100 * glow_strength)))
        halo.setColorAt(0.48, QColor(174, 88, 224, int(38 * glow_strength)))
        halo.setColorAt(1.0, QColor(110, 60, 200, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(halo)
        painter.drawEllipse(QPointF(0.0, 0.0), s * 0.74, s * 0.74)

    ring_rx, ring_ry = s * 0.475, s * 0.16
    tilt = -25.0
    if not simple:
        painter.save()
        painter.rotate(tilt)
        ring = QRectF(-ring_rx, -ring_ry, ring_rx * 2.0, ring_ry * 2.0)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(
            QPen(QColor(95, 231, 224, 102), max(1.0, s * 0.020), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        )
        painter.drawArc(ring, 20 * 16, 140 * 16)
        painter.restore()

    # ---- 'A' body with a sakura-petal notch at the apex ------------------
    body = QPainterPath()
    body.moveTo(0.0, -0.285 * s)
    body.quadTo(0.028 * s, -0.288 * s, 0.048 * s, -0.36 * s)
    body.cubicTo(0.085 * s, -0.20 * s, 0.20 * s, 0.08 * s, 0.30 * s, 0.345 * s)
    body.lineTo(0.195 * s, 0.345 * s)
    body.cubicTo(0.13 * s, 0.14 * s, 0.05 * s, -0.05 * s, 0.0, -0.175 * s)
    body.cubicTo(-0.05 * s, -0.05 * s, -0.13 * s, 0.14 * s, -0.195 * s, 0.345 * s)
    body.lineTo(-0.30 * s, 0.345 * s)
    body.cubicTo(-0.20 * s, 0.08 * s, -0.085 * s, -0.20 * s, -0.048 * s, -0.36 * s)
    body.quadTo(-0.028 * s, -0.288 * s, 0.0, -0.285 * s)
    body.closeSubpath()

    body_grad = QLinearGradient(0.0, -0.36 * s, 0.0, 0.36 * s)
    body_grad.setColorAt(0.0, QColor("#FFE4F2"))
    body_grad.setColorAt(0.26, QColor("#FF8DC5"))
    body_grad.setColorAt(0.58, QColor("#FA5AA2"))
    body_grad.setColorAt(0.82, QColor("#DA3E91"))
    body_grad.setColorAt(1.0, QColor("#9C46DC"))
    painter.setPen(
        QPen(
            QColor(255, 240, 248, 116),
            max(0.75, s * 0.013),
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
    )
    painter.setBrush(body_grad)
    painter.drawPath(body)

    if not simple:
        # Soft inner sheen along each leg.
        painter.setPen(
            QPen(QColor(255, 255, 255, 62), max(0.8, s * 0.018), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        )
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for side in (-1.0, 1.0):
            sheen = QPainterPath()
            sheen.moveTo(side * 0.035 * s, -0.30 * s)
            sheen.cubicTo(side * 0.095 * s, -0.11 * s, side * 0.165 * s, 0.10 * s, side * 0.245 * s, 0.30 * s)
            painter.drawPath(sheen)

    # ---- astral spark crossbar ------------------------------------------
    cy_star = 0.065 * s
    cut = _astral_star_path(s * 0.145, 0.26)
    cut.translate(0.0, cy_star)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#190A26"))
    painter.drawPath(cut)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor(95, 231, 224, 110), max(0.8, s * 0.015)))
    painter.drawPath(cut)

    inner = _astral_star_path(s * 0.075, 0.24)
    inner.translate(0.0, cy_star)
    spark = QRadialGradient(QPointF(-0.012 * s, cy_star - 0.012 * s), s * 0.115)
    spark.setColorAt(0.0, QColor("#FFFFFF"))
    spark.setColorAt(0.45, QColor("#BDFBF7"))
    spark.setColorAt(1.0, QColor("#35C6C2"))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(spark)
    painter.drawPath(inner)

    # ---- front orbit arc + satellite bead --------------------------------
    if not simple:
        painter.save()
        painter.rotate(tilt)
        ring = QRectF(-ring_rx, -ring_ry, ring_rx * 2.0, ring_ry * 2.0)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(
            QPen(QColor(95, 231, 224, 42), max(1.6, s * 0.050), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        )
        painter.drawArc(ring, 200 * 16, 140 * 16)
        painter.setPen(
            QPen(QColor(190, 251, 247, 236), max(1.0, s * 0.022), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        )
        painter.drawArc(ring, 200 * 16, 140 * 16)
        painter.restore()

        bx = math.cos(math.radians(-32.0)) * ring_rx
        by = math.sin(math.radians(-32.0)) * ring_ry
        rot = math.radians(tilt)
        gx = bx * math.cos(rot) - by * math.sin(rot)
        gy = bx * math.sin(rot) + by * math.cos(rot)
        br = s * 0.033
        bead = QRadialGradient(QPointF(gx, gy), br * 2.7)
        bead.setColorAt(0.0, QColor(255, 255, 255, 255))
        bead.setColorAt(0.38, QColor(120, 240, 235, 225))
        bead.setColorAt(1.0, QColor(95, 231, 224, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(bead)
        painter.drawEllipse(QPointF(gx, gy), br * 2.7, br * 2.7)
        painter.setBrush(QColor("#EEFFFD"))
        painter.drawEllipse(QPointF(gx, gy), br * 0.72, br * 0.72)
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
