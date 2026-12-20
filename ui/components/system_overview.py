"""System Overview card: circular gauges and a placeholder activity graph."""

from __future__ import annotations

import math

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, QSize, Qt, QVariantAnimation
from PySide6.QtGui import (
    QBrush,
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget

from ui.motion import dur
from ui.painting import clamp, draw_dot, qc
from ui.styles import colors
from ui.styles.theme import font
from .card import CardHeader, CollapsibleCard
from .common import footnote

# Deterministic placeholder series (not real measurements).
_PLACEHOLDER_SERIES = [
    0.30, 0.36, 0.27, 0.44, 0.40, 0.55, 0.47, 0.50, 0.38, 0.43,
    0.60, 0.66, 0.53, 0.46, 0.37, 0.44, 0.57, 0.50, 0.62, 0.54,
    0.58, 0.66, 0.52, 0.48, 0.57, 0.64, 0.60, 0.68, 0.62, 0.71,
]


class RingGauge(QWidget):
    """Circular progress gauge with gradient arc, glow and animated value."""

    def __init__(
        self,
        value: float,
        label: str,
        palette: tuple[str, str, str],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._value = clamp(value)
        self._shown = 0.0
        self._label = label
        self._palette = tuple(QColor(c) for c in palette)
        self._compact = False
        self.setFixedSize(QSize(106, 106))

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(1000)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_anim)

    def set_compact(self, compact: bool) -> None:
        compact = bool(compact)
        if compact == self._compact:
            return
        self._compact = compact
        side = 90 if compact else 106
        self.setFixedSize(QSize(side, side))
        self.update()

    def _on_anim(self, value) -> None:
        self._shown = float(value)
        self.update()

    def _animate(self, start: float, end: float) -> None:
        self._anim.stop()
        ms = dur(1000)
        self._anim.setDuration(ms)
        if ms == 0:
            self._shown = end
            self.update()
            return
        self._anim.setStartValue(start)
        self._anim.setEndValue(end)
        self._anim.start()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if self._anim.state() != QVariantAnimation.State.Running and self._shown == 0.0:
            self._animate(0.0, self._value)

    def set_value(self, value: float, *, animate: bool = True) -> None:
        value = clamp(value)
        self._value = value
        if animate:
            self._animate(self._shown, value)
        else:
            self._shown = value
            self.update()

    def value(self) -> float:
        return self._value

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        compact = self._compact
        c = QPointF(w / 2.0, h / 2.0)
        radius = min(w, h) / 2.0 - (8.0 if compact else 10.0)
        thickness = 7.0 if compact else 8.0
        arc_rect = QRectF(c.x() - radius, c.y() - radius, radius * 2, radius * 2)

        # Inner vignette disc.
        disc = QRadialGradient(QPointF(c.x() - radius * 0.3, c.y() - radius * 0.35), radius * 1.55)
        disc.setColorAt(0.0, QColor(24, 40, 66, 150))
        disc.setColorAt(0.65, QColor(12, 21, 36, 110))
        disc.setColorAt(1.0, QColor(8, 14, 26, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(disc)
        p.drawEllipse(c, radius - thickness * 0.9, radius - thickness * 0.9)

        # Track.
        track = QPen(QColor(35, 58, 90, 150), thickness, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(track)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(arc_rect, 90 * 16, -360 * 16)

        shown = clamp(self._shown)
        if shown > 0.004:
            grad = QLinearGradient(c.x() - radius, c.y() - radius, c.x() + radius, c.y() + radius)
            grad.setColorAt(0.0, self._palette[0])
            grad.setColorAt(0.5, self._palette[1])
            grad.setColorAt(1.0, self._palette[2])

            sweep = -360.0 * shown
            # Soft glow underlay.
            glow_pen = QPen(
                QBrush(qc(self._palette[1], 0.22)),
                thickness + 8.0,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
            )
            p.setPen(glow_pen)
            p.drawArc(arc_rect, 90 * 16, int(sweep * 16))

            pen = QPen(QBrush(grad), thickness, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.drawArc(arc_rect, 90 * 16, int(sweep * 16))

            # Bright head at the end of the arc.
            angle = math.radians(90.0 + sweep)
            head = QPointF(c.x() + radius * math.cos(angle), c.y() - radius * math.sin(angle))
            draw_dot(p, head, 3.0 if compact else 3.4, qc(self._palette[0], 0.95), glow=0.9)

        # Labels.
        value_size = 21.0 if compact else 25.0
        value_y = c.y() - (21.0 if compact else 25.0)
        p.setFont(font(value_size, 700, spacing=-0.3))
        p.setPen(QColor("#F3F9FF"))
        p.drawText(
            QRectF(0, value_y, w, 30),
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
            f"{int(round(clamp(shown) * 100))}%",
        )
        p.setFont(font(9.5 if compact else 11, 600, spacing=0.9))
        p.setPen(QColor(colors.TEXT_SECONDARY))
        p.drawText(
            QRectF(0, c.y() + (7.0 if compact else 8.0), w, 18),
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
            self._label,
        )
        p.end()


class Sparkline(QWidget):
    """Small glowing area graph with a left-to-right reveal animation."""

    def __init__(self, data: list[float] | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._data = list(data or _PLACEHOLDER_SERIES)
        self._reveal = 0.0
        self._compact = False
        self.setFixedHeight(58)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(1050)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_anim)

    def set_compact(self, compact: bool) -> None:
        compact = bool(compact)
        if compact == self._compact:
            return
        self._compact = compact
        self.setFixedHeight(46 if compact else 58)
        self.update()

    def _on_anim(self, value) -> None:
        self._reveal = float(value)
        self.update()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._reveal = 0.0
        ms = dur(1050)
        if ms == 0:
            self._reveal = 1.0
            self.update()
            return
        if self._anim.state() != QVariantAnimation.State.Running:
            self._anim.stop()
            self._anim.setDuration(ms)
            self._anim.setStartValue(0.0)
            self._anim.setEndValue(1.0)
            self._anim.start()

    def set_data(self, data: list[float]) -> None:
        self._data = [clamp(v) for v in data] or [0.0]
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        compact = self._compact
        left, right = 3.0, w - 3.0
        top = 4.0 if compact else 6.0
        bottom = h - (5.0 if compact else 8.0)
        data = self._data
        if len(data) < 2:
            p.end()
            return

        high = max(data + [0.01])
        low = min(data)
        span = max(0.08, high - low)
        points: list[QPointF] = []
        for i, value in enumerate(data):
            x = left + (right - left) * i / (len(data) - 1)
            norm = (value - low) / span
            y = bottom - (norm * 0.82 + 0.08) * (bottom - top)
            points.append(QPointF(x, y))

        # Smooth curve through the sample points (quadratics via midpoints).
        line = QPainterPath()
        line.moveTo(points[0])
        for i in range(1, len(points) - 1):
            mid = QPointF((points[i].x() + points[i + 1].x()) / 2.0, (points[i].y() + points[i + 1].y()) / 2.0)
            line.quadTo(points[i], mid)
        line.lineTo(points[-1])

        area = QPainterPath(line)
        area.lineTo(points[-1].x(), bottom + 4)
        area.lineTo(points[0].x(), bottom + 4)
        area.closeSubpath()

        p.setClipRect(QRectF(0, 0, w * self._reveal + 1.0, h))

        # Baseline.
        base = QLinearGradient(left, 0, right, 0)
        base.setColorAt(0.0, QColor(70, 120, 170, 30))
        base.setColorAt(0.5, QColor(70, 130, 190, 70))
        base.setColorAt(1.0, QColor(110, 110, 220, 30))
        p.setPen(QPen(base, 1.0))
        p.drawLine(QPointF(left, bottom + 4), QPointF(right, bottom + 4))

        # Area fill.
        fill = QLinearGradient(0, top, 0, bottom + 4)
        fill.setColorAt(0.0, QColor(48, 170, 255, 92))
        fill.setColorAt(0.55, QColor(45, 110, 235, 34))
        fill.setColorAt(1.0, QColor(60, 80, 220, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fill)
        p.drawPath(area)

        # Line glow + line.
        line_grad = QLinearGradient(left, 0, right, 0)
        line_grad.setColorAt(0.0, QColor("#3DDBFF"))
        line_grad.setColorAt(0.5, QColor("#4E9BFF"))
        line_grad.setColorAt(1.0, QColor("#A67BFF"))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(
            QPen(
                QColor(60, 190, 255, 42),
                6.0,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
        )
        p.drawPath(line)
        p.setPen(
            QPen(
                QBrush(line_grad),
                2.0,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
        )
        p.drawPath(line)

        # Leading dot while revealed.
        last = points[-1]
        if self._reveal >= 0.995:
            draw_dot(p, last, 2.7 if compact else 3.0, QColor("#B9A2FF"), glow=0.9)
        p.end()


class SystemOverviewCard(CollapsibleCard):
    """CPU / RAM gauges with a placeholder activity graph."""

    def __init__(self, parent: QWidget | None = None) -> None:
        header = CardHeader("System Overview", icon="activity", icon_color=colors.CYAN)
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(16, 0, 16, 12)
        layout.setSpacing(4)
        self._body_layout = layout

        gauges = QHBoxLayout()
        gauges.setContentsMargins(0, 0, 0, 0)
        gauges.setSpacing(8)
        self._gauges_layout = gauges
        self.cpu_gauge = RingGauge(0.12, "CPU", ("#9BF1FF", "#2FD2FF", "#2E86FF"))
        self.ram_gauge = RingGauge(0.38, "RAM", ("#E0C6FF", "#A57BFF", "#5F7BFF"))
        gauges.addStretch(1)
        gauges.addWidget(self.cpu_gauge)
        gauges.addWidget(self.ram_gauge)
        gauges.addStretch(1)
        layout.addLayout(gauges)
        layout.addSpacing(2)

        self.sparkline = Sparkline()
        layout.addWidget(self.sparkline)

        note_row = QHBoxLayout()
        note_row.setContentsMargins(2, 0, 2, 0)
        note_row.addStretch(1)
        self._note = footnote("Demo values · not live system data")
        note_row.addWidget(self._note)
        layout.addLayout(note_row)

        super().__init__(header, body, parent)
        self.setToolTip("Demonstration values — not real system measurements")

    def set_compact(self, compact: bool) -> None:
        compact = bool(compact)
        self.header.set_compact(compact)
        self.cpu_gauge.set_compact(compact)
        self.ram_gauge.set_compact(compact)
        self.sparkline.set_compact(compact)
        if compact:
            self._body_layout.setContentsMargins(14, 0, 14, 10)
            self._body_layout.setSpacing(2)
            self._gauges_layout.setSpacing(6)
            self._note.setFont(font(9.5, 500, spacing=0.1))
        else:
            self._body_layout.setContentsMargins(16, 0, 16, 12)
            self._body_layout.setSpacing(4)
            self._gauges_layout.setSpacing(8)
            self._note.setFont(font(10.5, 500, spacing=0.2))
        self.refresh_geometry()

    def set_values(self, cpu: float, ram: float, *, animate: bool = True) -> None:
        """Update both gauges (values in the 0..1 range)."""
        self.cpu_gauge.set_value(cpu, animate=animate)
        self.ram_gauge.set_value(ram, animate=animate)
